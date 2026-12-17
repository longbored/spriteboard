"""The studio saves one thing inside big JSON files: the rest must stay as it was."""

import json

import game_editor
import level_editor
import pytest
import scene_picker
import sprite_picker
import tuning_editor

from spriteboard import sheets


def changed_lines(before, after):
    """(lines only in before, lines only in after), wherever they are."""
    a, b = before.splitlines(), after.splitlines()
    return [x for x in a if x not in set(b)], [x for x in b if x not in set(a)]


# --- level_editor.set_path: the text edit under most saves ---


def test_set_path_changes_only_its_value():
    text = '{\n "a": {"x": 1,   "y": [1, 2]},\n "b": "keep  {this} \\"as\\" it is"\n}\n'
    out = level_editor.set_path(text, ["a", "y"], "[3]")
    assert out == text.replace("[1, 2]", "[3]")


@pytest.mark.parametrize("text", ["{}", "{}\n", '{"a": {}}', '{\n "a": {\n  "z": 1\n }\n}\n'])
def test_set_path_adds_what_is_missing(text):
    out = json.loads(level_editor.set_path(text, ["a", "b", "c"], '"new"'))
    assert out["a"].pop("b") == {"c": "new"}
    assert out["a"] == json.loads(text).get("a", {})


def test_set_path_is_not_fooled_by_braces_in_strings():
    text = '{"about": "a } and a { and a \\" quote", "games": {"SMW": {"name": "x"}}}'
    out = json.loads(level_editor.set_path(text, ["games", "SMW", "name"], '"y"'))
    assert out == {"about": 'a } and a { and a " quote', "games": {"SMW": {"name": "y"}}}


# --- the layouts ---


def test_mario_json_is_in_the_layout_the_studio_writes(repo):
    """Else the first save from the studio would rewrite lines nobody changed."""
    text = scene_picker.THEME.read_text()
    assert scene_picker.dump(json.loads(text)) == text


# --- an enemy ---


def test_saving_an_enemy_leaves_the_others_alone(repo):
    text = sprite_picker.THEME.read_text()
    theme = json.loads(text)
    spec = {**theme["enemies"]["smw_rex"], "speed": 12.34}
    out = sprite_picker._replace_enemy(text, "smw_rex", spec, new=False)
    theme["enemies"]["smw_rex"] = spec
    assert json.loads(out) == theme
    gone, new = changed_lines(text, out)
    assert len(gone) <= 2 and any("12.34" in line for line in new) and len(new) <= 3


def test_a_new_enemy_goes_at_the_end(repo):
    text = sprite_picker.THEME.read_text()
    spec = {"sheet": "smw/enemies/rex", "size": [16, 16], "frames": {"walk": [[0, 0]]}}
    out = json.loads(sprite_picker._replace_enemy(text, "smw_new_one", spec, new=True))
    assert list(out["enemies"])[-1] == "smw_new_one"
    assert out["enemies"].pop("smw_new_one") == spec
    assert out == json.loads(text)


def test_a_new_enemy_cannot_take_a_name(repo):
    with pytest.raises(ValueError, match="already"):
        sprite_picker._replace_enemy(sprite_picker.THEME.read_text(), "smw_rex", {}, new=True)


def test_a_file_that_would_not_load_is_never_written(tmp_path):
    f = tmp_path / "theme.json"
    f.write_text('{"good": 1}')
    with pytest.raises(ValueError):
        sprite_picker._write(f, '{"broken": ')
    assert f.read_text() == '{"good": 1}'


# --- your own sprites, over the repo's ---


def test_your_sprite_keeps_only_what_differs(repo):
    theirs = {"sheet": "smw/x", "size": [16, 16], "speed": 7}
    yours = {"sheet": "smw/x", "size": [16, 20]}
    diff = sheets.sprite_diff(theirs, yours)
    assert diff == {"size": [16, 20], "speed": None}
    assert sheets.sprite_diff(theirs, dict(theirs)) is None


def test_your_sprite_is_read_over_the_repos_and_can_go_back(repo):
    before = sheets.load_theme(sprite_picker.THEME)["enemies"]
    sheets.set_sprite("smw_rex", {"speed": 12.34})
    now = sheets.load_theme(sprite_picker.THEME)["enemies"]
    assert now["smw_rex"] == {**before["smw_rex"], "speed": 12.34}
    sprite_picker.revert({"key": "smw_rex"})
    assert sheets.load_theme(sprite_picker.THEME)["enemies"] == before


# --- a game's details, worlds and groups ---


def game_as_the_page_has_it(game, to):
    spec = game_editor.LevelCatalog().games[game]
    groups = {
        gid: {
            "name": g.get("name", gid),
            "indoor": bool(g.get("indoor")),
            "about": g.get("about", ""),
            "enemies": g.get("enemies", {}),
        }
        for gid, g in spec["groups"].items()
    }
    details = {k: spec.get(k, "") for k in game_editor.DETAILS}
    return {"game": game, "to": to, "worlds": spec["worlds"], "groups": groups, **details}


@pytest.mark.parametrize("game", ["SMB1", "SMB3", "SMW"])
def test_saving_a_game_unchanged_changes_nothing(repo, game):
    before = json.loads(game_editor.EXAMPLE.read_text())
    game_editor.save(game_as_the_page_has_it(game, "repo"))
    assert json.loads(game_editor.EXAMPLE.read_text()) == before


def test_renaming_a_game_for_yourself_leaves_the_repos_file(repo):
    before = game_editor.EXAMPLE.read_text()
    req = game_as_the_page_has_it("SMW", "mine")
    game_editor.save({**req, "name": "My Mario World"})
    assert game_editor.EXAMPLE.read_text() == before
    assert json.loads(game_editor.LOCAL.read_text())["games"]["SMW"]["name"] == "My Mario World"


def test_a_level_in_use_cannot_be_taken_out(repo):
    req = game_as_the_page_has_it("SMW", "repo")
    before = game_editor.EXAMPLE.read_text()
    with pytest.raises(ValueError, match="can't be taken out"):
        game_editor.save({**req, "worlds": []})
    assert game_editor.EXAMPLE.read_text() == before


def test_naming_a_sheet_touches_only_that_sheet(repo):
    before = json.loads(level_editor.EXAMPLE.read_text())
    sheet = next(iter(before["games"]["SMW"]["sheets"]))
    level_editor.save_name({"sheet": sheet, "name": "A new name", "to": "repo"})
    after = json.loads(level_editor.EXAMPLE.read_text())
    assert after["games"]["SMW"]["sheets"][sheet]["name"] == "A new name"
    before["games"]["SMW"]["sheets"][sheet]["name"] = "A new name"
    assert after == before


# --- a game's tuning ---


def test_tuning_goes_to_your_file_and_back(repo):
    theme = tuning_editor.THEME.read_text()
    tuning_editor.save({"game": "SMW", "name": "WALK_SPEED", "value": 18})
    yours = tuning_editor.g.TUNING_LOCAL
    assert json.loads(yours.read_text())["SMW"] == {"WALK_SPEED": 18}
    tuning_editor.save({"game": "SMW", "name": "WALK_SPEED", "value": None})
    assert "SMW" not in json.loads(yours.read_text())
    assert tuning_editor.THEME.read_text() == theme


def test_tuning_the_repo_and_undoing_it_restores_the_file(repo):
    theme = tuning_editor.THEME.read_text()
    tuning_editor.save({"game": "SMB3", "name": "WALK_SPEED", "value": 18, "to": "repo"})
    assert json.loads(tuning_editor.THEME.read_text())["games"]["SMB3"]["tuning"]
    tuning_editor.save({"game": "SMB3", "name": "WALK_SPEED", "value": None, "to": "repo"})
    assert tuning_editor.THEME.read_text() == theme


@pytest.mark.parametrize("value", ["fast", True, [1, 2]])
def test_tuning_takes_only_the_right_shape(repo, value):
    with pytest.raises(ValueError):
        tuning_editor.save({"game": "SMW", "name": "WALK_SPEED", "value": value})


# --- a level's scenes ---


def as_the_page_sends_it(level):
    """A level's scenes as the picker sends them: all four numbers, then each one's settings."""
    out = []
    for piece in level["pieces"]:
        numbers = [v for v in piece if not isinstance(v, dict)]
        opts = dict(piece[-1]) if isinstance(piece[-1], dict) else {}
        if opts.pop("waterfall", False):
            opts["water"] = "waterfall"
        elif "surface" in opts:
            opts["water"] = "wading"
        elif opts.pop("underwater", level.get("underwater")):
            opts["water"] = "underwater"
        if level.get("slippery"):
            opts["ice"] = True
        opts.setdefault("outlines", level.get("outlines", "black"))
        out.append([*(numbers if len(numbers) == 4 else [*numbers, level["top"]]), opts])
    return {
        "game": level.get("game", "SMB1"),
        "sheet": level["sheet"],
        "sky": level.get("sky"),
        "pieces": out,
    }


def in_full(theme):
    """The theme with every scene's top written out (a save may pick another as the level's)."""
    for level in theme["levels"]:
        top = level.pop("top")
        level["pieces"] = [
            [*p[:3], p[3] if len(p) > 3 and not isinstance(p[3], dict) else top]
            + ([p[-1]] if isinstance(p[-1], dict) else [])
            for p in level["pieces"]
        ]
    return theme


def test_saving_every_level_unchanged_changes_nothing(repo):
    theme = json.loads(scene_picker.THEME.read_text())
    for level in theme["levels"]:
        scene_picker.save(as_the_page_sends_it(level))
    assert in_full(json.loads(scene_picker.THEME.read_text())) == in_full(theme)


def test_moving_one_scene_changes_only_its_level(repo):
    theme = json.loads(scene_picker.THEME.read_text())
    level = next(lv for lv in theme["levels"] if lv["name"] == "SMB1 2-1")
    req = as_the_page_sends_it(level)
    req["pieces"][0][0] += 16
    scene_picker.save(req)
    level["pieces"][0][0] += 16
    assert in_full(json.loads(scene_picker.THEME.read_text())) == in_full(theme)


def test_a_new_level_starts_with_enemies(repo):
    sheet = "smb3/stages/a-new-one"
    scene_picker.save({"game": "SMB3", "sheet": sheet, "sky": [0, 0, 0], "pieces": [[0, 0, 48, 9]]})
    new = json.loads(scene_picker.THEME.read_text())["levels"][-1]
    assert new["sheet"] == sheet and new["enemies"]
