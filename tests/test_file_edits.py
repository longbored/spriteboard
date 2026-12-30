"""The studio saves one thing inside big JSON files: the rest must stay as it was."""

import json

import pytest

from spriteboard import sheets
from spriteboard.mario.levels import LevelCatalog
from spriteboard.mario.scene_sets import stored_sets
from studio.tabs import areas, files, games, moves, scenes, sprites


def changed_lines(before, after):
    a, b = before.splitlines(), after.splitlines()
    return [x for x in a if x not in set(b)], [x for x in b if x not in set(a)]


# --- files.set_path: the text edit under most saves ---


def test_set_path_changes_only_its_value():
    text = '{\n "a": {"x": 1,   "y": [1, 2]},\n "b": "keep  {this} \\"as\\" it is"\n}\n'
    out = files.set_path(text, ["a", "y"], "[3]")
    assert out == text.replace("[1, 2]", "[3]")


@pytest.mark.parametrize("text", ["{}", "{}\n", '{"a": {}}', '{\n "a": {\n  "z": 1\n }\n}\n'])
def test_set_path_adds_what_is_missing(text):
    out = json.loads(files.set_path(text, ["a", "b", "c"], '"new"'))
    assert out["a"].pop("b") == {"c": "new"}
    assert out["a"] == json.loads(text).get("a", {})


def test_set_path_is_not_fooled_by_braces_in_strings():
    text = '{"about": "a } and a { and a \\" quote", "games": {"SMW": {"name": "x"}}}'
    out = json.loads(files.set_path(text, ["games", "SMW", "name"], '"y"'))
    assert out == {"about": 'a } and a { and a " quote', "games": {"SMW": {"name": "y"}}}


# --- the layouts ---


def test_mario_json_is_in_the_layout_the_studio_writes(repo):
    """Else the first save from the studio would rewrite lines nobody changed."""
    text = scenes.THEME.read_text()
    assert files.dump(json.loads(text)) == text


# --- an enemy ---


def test_saving_an_enemy_leaves_the_others_alone(repo):
    text = sprites.THEME.read_text()
    theme = json.loads(text)
    spec = {**theme["enemies"]["smw_rex"], "speed": 12.34}
    out = sprites._replace_enemy(text, "smw_rex", spec, new=False)
    theme["enemies"]["smw_rex"] = spec
    assert json.loads(out) == theme
    gone, new = changed_lines(text, out)
    assert len(gone) <= 2 and any("12.34" in line for line in new) and len(new) <= 3


def test_a_new_enemy_goes_at_the_end(repo):
    text = sprites.THEME.read_text()
    spec = {"sheet": "smw/enemies/rex", "size": [16, 16], "frames": {"walk": [[0, 0]]}}
    out = json.loads(sprites._replace_enemy(text, "smw_new_one", spec, new=True))
    assert list(out["enemies"])[-1] == "smw_new_one"
    assert out["enemies"].pop("smw_new_one") == spec
    assert out == json.loads(text)


def test_a_new_enemy_cannot_take_a_name(repo):
    with pytest.raises(ValueError, match="already"):
        sprites._replace_enemy(sprites.THEME.read_text(), "smw_rex", {}, new=True)


def test_a_file_that_would_not_load_is_never_written(tmp_path):
    f = tmp_path / "theme.json"
    f.write_text('{"good": 1}')
    with pytest.raises(ValueError):
        files.write(f, '{"broken": ')
    assert f.read_text() == '{"good": 1}'


# --- your own sprites, over the repo's ---


def test_your_sprite_keeps_only_what_differs(repo):
    theirs = {"sheet": "smw/x", "size": [16, 16], "speed": 7}
    yours = {"sheet": "smw/x", "size": [16, 20]}
    diff = sheets.sprite_diff(theirs, yours)
    assert diff == {"size": [16, 20], "speed": None}
    assert sheets.sprite_diff(theirs, dict(theirs)) is None


def test_your_sprite_is_read_over_the_repos_and_can_go_back(repo):
    before = sheets.load_theme(sprites.THEME)["enemies"]
    sheets.set_sprite("smw_rex", {"speed": 12.34})
    now = sheets.load_theme(sprites.THEME)["enemies"]
    assert now["smw_rex"] == {**before["smw_rex"], "speed": 12.34}
    sprites.revert({"key": "smw_rex"})
    assert sheets.load_theme(sprites.THEME)["enemies"] == before


# --- a game's details, worlds and groups ---


def game_as_the_page_has_it(game, to):
    spec = games.LevelCatalog().games[game]
    groups = {
        gid: {
            "name": g.get("name", gid),
            "indoor": bool(g.get("indoor")),
            "about": g.get("about", ""),
            "enemies": g.get("enemies", {}),
        }
        for gid, g in spec["groups"].items()
    }
    details = {k: spec.get(k, "") for k in games.DETAILS}
    return {"game": game, "to": to, "worlds": spec["worlds"], "groups": groups, **details}


@pytest.mark.parametrize("game", ["SMB1", "SMB3", "SMW"])
def test_saving_a_game_unchanged_changes_nothing(repo, game):
    before = json.loads(games.EXAMPLE.read_text())
    games.save(game_as_the_page_has_it(game, "repo"))
    assert json.loads(games.EXAMPLE.read_text()) == before


def test_renaming_a_game_for_yourself_leaves_the_repos_file(repo):
    before = games.EXAMPLE.read_text()
    req = game_as_the_page_has_it("SMW", "mine")
    games.save({**req, "name": "My Mario World"})
    assert games.EXAMPLE.read_text() == before
    assert json.loads(games.LOCAL.read_text())["games"]["SMW"]["name"] == "My Mario World"


def test_a_level_in_use_cannot_be_taken_out(repo):
    req = game_as_the_page_has_it("SMW", "repo")
    before = games.EXAMPLE.read_text()
    with pytest.raises(ValueError, match="can't be taken out"):
        games.save({**req, "worlds": []})
    assert games.EXAMPLE.read_text() == before


def test_naming_a_sheet_touches_only_that_sheet(repo):
    before = json.loads(areas.EXAMPLE.read_text())
    sheet = next(iter(before["games"]["SMW"]["sheets"]))
    areas.save_name({"sheet": sheet, "name": "A new name", "to": "repo"})
    after = json.loads(areas.EXAMPLE.read_text())
    assert after["games"]["SMW"]["sheets"][sheet]["name"] == "A new name"
    before["games"]["SMW"]["sheets"][sheet]["name"] = "A new name"
    assert after == before


# --- a game's tuning ---


def test_tuning_goes_to_your_file_and_back(repo):
    theme = moves.THEME.read_text()
    moves.save({"game": "SMW", "name": "WALK_SPEED", "value": 18})
    yours = moves.g.TUNING_LOCAL
    assert json.loads(yours.read_text())["SMW"] == {"WALK_SPEED": 18}
    moves.save({"game": "SMW", "name": "WALK_SPEED", "value": None})
    assert "SMW" not in json.loads(yours.read_text())
    assert moves.THEME.read_text() == theme


def test_tuning_the_repo_and_undoing_it_restores_the_file(repo):
    theme = moves.THEME.read_text()
    moves.save({"game": "SMB3", "name": "WALK_SPEED", "value": 18, "to": "repo"})
    assert json.loads(moves.THEME.read_text())["games"]["SMB3"]["tuning"]
    moves.save({"game": "SMB3", "name": "WALK_SPEED", "value": None, "to": "repo"})
    assert moves.THEME.read_text() == theme


@pytest.mark.parametrize("value", ["fast", True, [1, 2]])
def test_tuning_takes_only_the_right_shape(repo, value):
    with pytest.raises(ValueError):
        moves.save({"game": "SMW", "name": "WALK_SPEED", "value": value})


# --- a level's scenes ---


def in_water(cat, level, numbers):
    top = numbers[3] if len(numbers) == 4 else level["top"]
    area = cat.area_at(level["sheet"], numbers[0], top) or {}
    return area.get("underwater", level.get("underwater"))


def as_the_page_sends_it(level):
    """A level's scenes as the picker sends them: all four numbers, then each one's settings."""
    out, cat = [], LevelCatalog()
    for piece in level["pieces"]:
        numbers = [v for v in piece if not isinstance(v, dict)]
        opts = dict(piece[-1]) if isinstance(piece[-1], dict) else {}
        if opts.pop("waterfall", False):
            opts["water"] = "waterfall"
        elif "surface" in opts:
            opts["water"] = "wading"
        elif opts.pop("underwater", in_water(cat, level, numbers)):
            opts["water"] = "underwater"
        if level.get("slippery"):
            opts["ice"] = True
        opts.setdefault("outlines", level.get("outlines", "black"))
        out.append([*(numbers if len(numbers) == 4 else [*numbers, level["top"]]), opts])
    return {
        "game": level.get("game", "SMB1"),
        "sheet": level["sheet"],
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
    theme = json.loads(scenes.THEME.read_text())
    for level in theme["levels"]:
        scenes.save(as_the_page_sends_it(level))
    assert in_full(json.loads(scenes.THEME.read_text())) == in_full(theme)


def test_moving_one_scene_changes_only_its_level(repo):
    theme = json.loads(scenes.THEME.read_text())
    level = next(lv for lv in theme["levels"] if lv["name"] == "SMB1 2-1")
    req = as_the_page_sends_it(level)
    req["pieces"][0][0] += 16
    scenes.save(req)
    level["pieces"][0][0] += 16
    assert in_full(json.loads(scenes.THEME.read_text())) == in_full(theme)


def test_a_scene_can_be_dry_in_an_area_under_water(repo):
    sheet = "smb3/stages/3-9"
    theme = json.loads(scenes.THEME.read_text())
    rect = next(a["rect"] for a in LevelCatalog().areas(sheet) if a.get("underwater"))
    x, top = rect[0] // 16 * 16 + 64, rect[1] + 32
    theme["levels"] = [lv for lv in theme["levels"] if lv["sheet"] != sheet]
    scenes.THEME.write_text(json.dumps(theme))

    def save(water):
        piece = [x, 0, 48, top, {"water": water}]
        scenes.save({"game": "SMB3", "sheet": sheet, "sky": [0, 0, 0], "pieces": [piece]})
        level = json.loads(scenes.THEME.read_text())["levels"][-1]
        return level, level["pieces"][0]

    level, piece = save("underwater")
    assert "underwater" not in level and not isinstance(piece[-1], dict)  # (its area says so)
    level, piece = save("none")
    assert "underwater" not in level and piece[-1] == {"underwater": False}


@pytest.mark.parametrize("count", [1, 2])
def test_a_scene_can_be_under_water_in_a_dry_area(repo, monkeypatch, count):
    sheet = "smb3/stages/3-9"
    dry = [{"rect": [0, 0, 4000, 4000], "underwater": False}]
    monkeypatch.setattr(LevelCatalog, "areas", lambda self, _sheet: dry)
    pieces = [[64 * n, 0, 48, 100, {"water": "underwater"}] for n in range(count)]
    scenes.save({"game": "SMB3", "sheet": sheet, "sky": [0, 0, 0], "pieces": pieces})
    level = next(
        lv for lv in json.loads(scenes.THEME.read_text())["levels"] if lv["sheet"] == sheet
    )
    for piece in level["pieces"]:
        opts = piece[-1] if isinstance(piece[-1], dict) else {}
        assert LevelCatalog().facts(level, piece[0], level["top"], opts)["underwater"]


def test_the_page_knows_which_maps_are_under_water():
    cat = LevelCatalog()

    def water(sheet, level):
        return scenes.map_water(cat, sheet, level)

    wet = water("smw/stages/forest-of-illusion-2", "smw-forest-of-illusion-2")
    assert wet == {"group": True, "areas": []}
    dry = water("smw/stages/forest-of-illusion-1", "smw-forest-of-illusion-1")
    assert not dry["group"]
    assert any(wet and said for _, wet, said in water("smb3/stages/3-9", None)["areas"])


def test_a_new_level_starts_with_enemies(repo):
    sheet = "smb3/stages/a-new-one"
    scenes.save({"game": "SMB3", "sheet": sheet, "sky": [0, 0, 0], "pieces": [[0, 0, 48, 9]]})
    new = json.loads(scenes.THEME.read_text())["levels"][-1]
    assert new["sheet"] == sheet and new["enemies"]


def test_saving_a_gap_writes_the_walk_tiles(repo):
    sheet = "smb3/stages/a-gap"
    scenes.save(
        {
            "game": "SMB3",
            "sheet": sheet,
            "sky": [0, 0, 0],
            "pieces": [[0, 0, 48, 9, {"walk": [0, 16, 48]}]],
        }
    )
    piece = json.loads(scenes.THEME.read_text())["levels"][-1]["pieces"][0]
    assert piece[1:3] == [0, 48]
    assert piece[-1]["walk"] == [0, 16, 48]


def test_saving_snaps_walk_to_the_tile_grid(repo):
    sheet = "smb3/stages/a-snap"
    scenes.save({"game": "SMB3", "sheet": sheet, "sky": [0, 0, 0], "pieces": [[0, 0, 36, 9]]})
    piece = json.loads(scenes.THEME.read_text())["levels"][-1]["pieces"][0]
    assert piece[1:3] == [0, 32]


def test_a_sprite_needs_a_name_after_its_game():
    spec = {"sheet": "smw/enemies/rex-blargg-dino-rhino", "size": [16, 16], "frames": {}}
    with pytest.raises(ValueError, match="after smw_"):
        sprites.check_entry("enemy", "smw_", spec)


def test_a_scenes_mist_is_placed_and_let_go(repo):
    def ship():
        theme = json.loads(scenes.THEME.read_text())
        return next(lv for lv in theme["levels"] if lv["name"] == "SMW Sunken Ghost Ship (1/3)")

    def save(drift):
        page = as_the_page_sends_it(ship())
        page["pieces"][0][4]["drift"] = drift
        assert scenes.save(page)["ok"]
        return ship()["pieces"][0]

    assert save(600)[-1] == {"drift": 88}  # (it repeats every 512 px)
    assert save(0)[-1] == {"drift": 0}
    assert not isinstance(save(None)[-1], dict)


def test_only_a_map_with_something_in_front_keeps_its_place(repo):
    theme = json.loads(scenes.THEME.read_text())
    level = next(lv for lv in theme["levels"] if lv["name"] == "SMW Donut Plains 1")
    page = as_the_page_sends_it(level)
    page["pieces"][0][4]["drift"] = 40
    scenes.save(page)
    after = json.loads(scenes.THEME.read_text())["levels"]
    level = next(lv for lv in after if lv["name"] == "SMW Donut Plains 1")
    assert '"drift"' not in json.dumps(level)


def test_a_maps_sky_is_its_sheets(repo):
    """Every size's scenes share it: a level has none, and a save keeps the one the map has."""
    theme = json.loads(scenes.THEME.read_text())
    entries = [lv for _size, levels in stored_sets(theme).items() for lv in levels]
    assert not any("sky" in lv for lv in entries)
    cat = LevelCatalog()
    assert all(cat.map_facts(lv["sheet"]).get("sky") for lv in entries if lv.get("game") != "SMW")

    def sky(sheet):
        return LevelCatalog().map_facts(sheet).get("sky")

    was = sky("smb3/stages/1-1")
    scenes.save(
        {"game": "SMB3", "sheet": "smb3/stages/1-1", "sky": [9, 9, 9], "pieces": [[0, 0, 48, 9]]}
    )
    assert sky("smb3/stages/1-1") == was
    new = {"game": "SMB3", "sheet": "smb3/stages/a-new-one", "pieces": [[0, 0, 48, 9]]}
    scenes.save({**new, "sky": [1, 2, 3]})
    scenes.save({**new, "sky": [4, 5, 6]})
    assert sky("smb3/stages/a-new-one") == [1, 2, 3]


def test_a_sky_is_picked_for_a_map_or_an_area(repo, monkeypatch):
    sheet = "smb3/stages/3-1"
    monkeypatch.setattr(areas, "image_size", lambda s: (640, 480))
    monkeypatch.setattr(areas, "image_colors", lambda s: {(1, 2, 3)})
    out = areas.save_map({"sheet": sheet, "sky": [1, 2, 3], "to": "mine"})
    assert out["rebuild"] and out["map"] == {"sky": [1, 2, 3]}
    with pytest.raises(ValueError, match="no pixel"):
        areas.save_map({"sheet": sheet, "sky": [9, 9, 9], "to": "mine"})
    room = {"rect": [0, 0, 64, 64], "sky": [4, 5, 6]}
    areas.save_areas({"sheet": sheet, "areas": [room], "to": "mine"})
    level = {"sheet": sheet, "game": "SMB3"}
    assert LevelCatalog().facts(level, 0, 0)["sky"] == [4, 5, 6]
    assert LevelCatalog().facts(level, 300, 300)["sky"] == [1, 2, 3]
