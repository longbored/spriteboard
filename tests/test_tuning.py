"""Moves, Sprites, previews and the running board must agree about each value."""

import json

import pytest
from impact import _layers

from spriteboard.mario import games
from spriteboard.mario.settings import PANEL
from studio.tabs import moves


def row(name):
    return next(v["per"] for v in moves.state()["values"] if v["name"] == name)


def test_every_registered_difference_has_a_control_and_reason():
    names = {v.name for v in games.ABOUT}
    for game, t in games.TUNINGS.items():
        for name, note in t.DEVIATIONS.items():
            assert name in names and note.reason.strip()
            assert note.reference == PANEL or note.reference != games.code_value(game, name)


def test_inherited_value_can_have_its_own_game_reference(repo):
    bullets = row("BULLET_SPEED")
    assert not bullets["SMB1"]["own"]
    assert bullets["SMB1"]["game"] == bullets["SMB3"]["game"] == 21
    assert bullets["SMB1"]["reference_game"] == "SMB1"
    assert bullets["SMW"]["game"] == 28
    assert all(p["why"] for p in bullets.values())
    assert row("DONUT_BACK")["SMB3"]["game"] == PANEL
    assert row("SWIM_FRAME")["SMB3"]["reference_game"] == "SMW"


def test_overrides_do_not_rewrite_the_reference_or_change_the_board_on_read(repo):
    games.use_overrides({}, {"SMW": {"ENEMY_SPEED": 19}})
    tune = games.tuning("SMB1")
    assert tune.ENEMY_SPEED == 19 and tune.game_value("ENEMY_SPEED") == 7
    moves.save({"game": "SMW", "name": "ENEMY_SPEED", "value": 9})
    setting = row("ENEMY_SPEED")["SMB1"]
    assert setting["value"] == 9 and setting["code"] == 7 and setting["game"] is None
    assert tune.ENEMY_SPEED == 19


@pytest.mark.parametrize("layer", ["mine", "repo"])
@pytest.mark.parametrize("value", [None, 18])
def test_preview_changes_only_the_file_that_will_be_saved(repo, layer, value):
    key = {"game": "SMB1", "name": "ENEMY_SPEED"}
    moves.save({**key, "to": "repo", "value": 10})
    moves.save({**key, "value": 12})
    change = {**key, "to": layer, "value": value}
    theme = json.loads(moves.THEME.read_text())
    before, after = _layers({"tune": change}, theme)
    games.use_overrides(*before)
    assert games.tuning("SMB1").ENEMY_SPEED == 12
    games.use_overrides(*after)
    moves.save(change)
    saved = row("ENEMY_SPEED")["SMB1"]
    assert saved["value"] == games.tuning("SMB1").ENEMY_SPEED
    assert saved["value"] == (12 if layer == "repo" else value or 10)


def test_reset_follows_the_parent_override_instead_of_the_code(repo):
    moves.save({"game": "SMW", "name": "ENEMY_SPEED", "value": 9})
    moves.save({"game": "SMB1", "name": "ENEMY_SPEED", "value": 11})
    assert row("ENEMY_SPEED")["SMB1"]["reset"] == 9


@pytest.mark.parametrize(
    "change",
    [
        {"to": "typo", "value": 1},
        {"name": "DONUT_BACK", "value": None},
        {"name": "CARRY_CHANCE", "value": 1.1},
        {"name": "CARRY_WAY", "value": [True, 5]},
        {"name": "CARRY_WAY", "value": [15, 5]},
        {"name": "WALK_STEP", "value": 0},
        {"name": "JUMP_GRAVITY", "value": 0},
        {"name": "SWIM_FRAME", "value": -1},
        {"value": float("inf")},
        {"value": float("nan")},
        {},  # a missing value is not a reset
    ],
)
def test_invalid_edits_never_touch_either_file(repo, change):
    theme = moves.THEME.read_bytes()
    with pytest.raises((ValueError, KeyError)):
        moves.save({"game": "SMW", "name": "WALK_SPEED", **change})
    assert not games.TUNING_LOCAL.exists()
    assert moves.THEME.read_bytes() == theme


def test_zero_is_valid_for_chances_and_belt_speed():
    for name in ("CARRY_CHANCE", "BELT_SPEED"):
        assert moves._checked("SMW", name, 0) == 0
