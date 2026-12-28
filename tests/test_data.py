"""The data files agree with each other and with the code: a typo in one is caught here."""

import json

import pytest

from spriteboard.catalog import game_of
from spriteboard.mario import games
from spriteboard.mario.enemies import BY_BEHAVIOR, enemy_class
from spriteboard.mario.enemies.base import Enemy
from spriteboard.mario.levels import LevelCatalog
from spriteboard.mario.scene_sets import parse_key, stored_sets
from spriteboard.mario.settings import settings_of
from spriteboard.sheets import MANIFEST, MAP_EXAMPLE, SPRITES_DIR

THEME = json.loads((SPRITES_DIR / "mario.json").read_text())
SCENES = json.loads((SPRITES_DIR / "scenes.json").read_text())
CHARACTERS = json.loads(MANIFEST.read_text())
SHEETS = json.loads(MAP_EXAMPLE.read_text())["sheets"]
ENEMIES = {k: v for k, v in THEME["enemies"].items() if not k.startswith("_")}
CATALOG = LevelCatalog()
# what an entry says about its pictures and itself, rather than a setting of its class
ABOUT_IT = {
    "sheet", "size", "faces", "frames", "behavior", "family", "transparent", "recolor", "shot",
    "castle", "underground", "underwater", "teal",
}  # fmt: skip


def the_class(spec):
    frames = {**dict.fromkeys(spec["frames"]), "_spec": spec}
    return enemy_class(spec.get("behavior", "walk"), frames)


@pytest.mark.parametrize("name", ENEMIES)
def test_an_enemy_is_one_the_code_knows(name):
    spec = ENEMIES[name]
    assert spec.get("behavior", "walk") in BY_BEHAVIOR
    assert issubclass(the_class(spec), Enemy)
    assert spec["sheet"] in SHEETS
    assert name.startswith(game_of(spec["sheet"]).lower() + "_")
    assert spec["frames"].get("walk"), "how it looks coming in"
    own = {k for k in spec if not k.startswith("_")}
    unknown = own - ABOUT_IT - set(settings_of(the_class(spec)))
    assert not unknown, f"settings {the_class(spec).__name__} doesn't have"


def named_in_mixes():
    for level in THEME["levels"]:
        mixes = [level, *(p[-1] for p in level["pieces"] if isinstance(p[-1], dict))]
        for mix in mixes:
            for kind in (*mix.get("enemies", {}), *mix.get("no_enemies", ())):
                yield level["name"], kind
    for game, spec in CATALOG.games.items():
        for gid, group in spec["groups"].items():
            for kind in group.get("enemies", {}):
                yield f"{game} group {gid}", kind


def test_every_enemy_a_level_or_group_names_exists():
    assert [(where, kind) for where, kind in named_in_mixes() if kind not in ENEMIES] == []


def test_every_level_is_in_the_catalog_with_its_map():
    for level in THEME["levels"]:
        game = level.get("game", "SMB1")
        assert level["sheet"] in SHEETS, level["name"]
        assert CATALOG.levels[CATALOG.level_id(level)][0] == game, level["name"]


def test_every_scene_has_been_built():
    """tools/build_scenes.py was run after the last change to a level's scenes."""
    wanted = {
        (
            level["name"],
            p[0],
            p[3] if len(p) > 3 and not isinstance(p[3], dict) else level["top"],
            parse_key(size),
        )
        for size, levels in stored_sets(THEME).items()
        for level in levels
        for p in level["pieces"]
    }
    built = {(s["level"], s["x"], s["top"], tuple(s["pick"])) for s in SCENES["scenes"]}
    assert wanted == built


def test_every_scene_has_the_rows_over_it():
    """(for a taller panel: its grid starts "above" rows over its "top")"""
    for s in SCENES["scenes"]:
        where = s["level"], s["x"], s["top"]
        assert 0 <= s["above"] <= min(96, s["top"]), where
        assert 0 <= s["dy"] - s["above"] < 16, where
        assert len(s["grid"]) == -(-(s["dy"] + s["pick"][1]) // 16), where
        clear, ends = s["floor"]  # how far the 64 px scene's floor goes on to the right
        assert 0 <= clear <= (64 if ends is None else ends) <= 64, where


def test_every_character_has_its_sheet_and_a_standing_frame():
    for name, spec in CHARACTERS.items():
        if not name.startswith("_"):
            assert spec["sheet"] in SHEETS, name
            assert "stand" in spec["frames"], name


def test_every_tuned_value_is_explained_and_real():
    for about in games.ABOUT:
        assert any(hasattr(t, about.name) for t in games.TUNINGS.values()), about.name
        assert about.group in games.GROUPS, about.name


def test_the_moves_tab_can_read_where_a_number_comes_from():
    """It shows the comment beside each value in games.py (why that table is laid out by hand)."""
    notes = games.notes("SMW")
    assert "SMW: Mario walks 75 px/s" in notes["WALK_SPEED"]
    assert "for a taller one" in notes["CLEARANCE"], "a comment carried on under its line"
