"""A map's marks on its level (doors, pipes, nets, lines): edited in the Sheets tab and
saved by areas.save_marks, in the shapes the board reads, as text: only that level's mark keys change.
The Scenes tab draws them read only, and its save leaves them as they are."""

import difflib
import json
import os
import subprocess
import sys

import pytest

from studio.tabs import areas, scenes
from studio.tabs.files import set_member
from tests.test_file_edits import as_the_page_sends_it


def level_named(name):
    return next(lv for lv in json.loads(scenes.THEME.read_text())["levels"] if lv["name"] == name)


def marks_of(level):
    return areas.level_marks(level)


def save_with(name, marks):
    areas.save_marks({"sheet": level_named(name)["sheet"], "marks": marks})
    return level_named(name)


def changed_lines(before, after):
    """[("-" or "+", line)]: what a diff of the two texts adds and takes out."""
    return [
        (d[0], d[1:])
        for d in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0)
        if d[0] in "+-" and not d.startswith(("+++", "---"))
    ]


# (the maps' own are in marks.json: these levels are given some more)
WITH_MARKS = {
    "SMW #4 Ludwig's Castle (3/3)": {"nets": [[37, 113, 1002, 52]], "net_doors": [[48, 960]]},
    "SMW #6 Wendy's Castle (1/3)": {"lines": [[368, 1039, 367], [8, 90, 300]]},
    "SMW #1 Iggy's Castle (1/2)": {"nets": [[1396, 1787, 378, 148]]},
}


@pytest.fixture
def marked(repo):
    for name, marks in WITH_MARKS.items():
        save_with(name, marks)
    return repo


def test_saving_the_marks_as_they_are_leaves_the_file_byte_for_byte(marked):
    before = scenes.THEME.read_text()
    for level in json.loads(before)["levels"]:
        if "sheet" in level:
            out = areas.save_marks({"sheet": level["sheet"], "marks": marks_of(level)})
            assert out["changed"] == [], level["name"]
            assert scenes.THEME.read_text() == before, level["name"]


def test_the_levels_with_marks_have_them(marked):
    # (so the test above says something)
    for name in WITH_MARKS:
        assert any(marks_of(level_named(name)).values()), name


def test_the_scenes_tab_leaves_the_marks_as_they_are(marked):
    before = scenes.THEME.read_text()
    for name in WITH_MARKS:
        level = level_named(name)
        scenes.save(as_the_page_sends_it(level))
        scenes.save({**as_the_page_sends_it(level), "marks": {"exits": [], "nets": []}})
        assert marks_of(level_named(name)) == marks_of(level)
    assert scenes.THEME.read_text() == before


def without_marks(text, sheet):
    """The file's text with the level's mark keys cut out of it: what a marks save mustn't change."""
    for key in areas.MARK_KEYS:
        for obj in reversed(areas.level_objects(text, sheet)):
            text = set_member(text, obj, key, None)
    return text


def test_a_door_and_a_pipe_are_added(repo):
    name = "SMW Donut Secret House (1/3)"
    before = scenes.THEME.read_text()
    exits = [["boss_door", 1248, 256], ["pipe", 64, 320.0]]
    level = save_with(name, {"exits": exits})
    assert level["exits"] == [["boss_door", 1248, 256], ["pipe", 64, 320]]
    assert all(isinstance(v, int) for e in level["exits"] for v in e[1:])
    after = scenes.THEME.read_text()
    assert without_marks(before, level["sheet"]) == without_marks(after, level["sheet"])


def test_marks_change_only_their_own_lines_in_the_file(marked):
    # a diff of the file: whatever differs is in the level's mark keys; no other line moved
    before = scenes.THEME.read_text()
    name = "SMW #1 Iggy's Castle (1/2)"
    nets = marks_of(level_named(name))["nets"]
    assert nets
    save_with(name, {"nets": [[a + 8, b + 16, y, tall - 8] for a, b, y, tall in nets]})
    after = scenes.THEME.read_text()
    sheet = level_named(name)["sheet"]
    assert without_marks(before, sheet) == without_marks(after, sheet)
    lines = changed_lines(before, after)
    assert lines and len(lines) <= 4 * len(nets) * 3, lines
    assert json.loads(after)["levels"][0] == json.loads(before)["levels"][0]


def test_a_mark_key_the_level_lacks_is_added_and_taken_out_again(repo):
    name = "SMW Donut Secret House (3/3)"
    before = scenes.THEME.read_text()
    assert not any(marks_of(level_named(name)).values())
    save_with(name, {"nets": [[40, 120, 400, 64]], "lines": [[8, 90, 300]]})
    added = scenes.THEME.read_text()
    assert level_named(name)["nets"] == [[40, 120, 400, 64]]
    assert level_named(name)["lines"] == [[8, 90, 300]]
    # (only additions, and the comma the line above them takes)
    gone = [line for sign, line in changed_lines(before, added) if sign == "-"]
    assert all(line.strip() == "]" for line in gone) and len(gone) <= 1, gone
    save_with(name, {"nets": [], "lines": []})
    assert scenes.THEME.read_text() == before


def test_the_other_levels_and_keys_are_left_alone(repo):
    before = json.loads(scenes.THEME.read_text())
    name = "SMW Donut Secret House (1/3)"
    save_with(name, {"exits": [["door", 1248, 256]]})
    after = json.loads(scenes.THEME.read_text())
    skip = ("levels", "scenes_by_size")
    assert {k: v for k, v in before.items() if k not in skip} == {
        k: v for k, v in after.items() if k not in skip
    }
    # the map's marks go to every size set that has it; nothing else in any set moves
    sets = [("levels", before["levels"], after["levels"])]
    sets += [
        (key, before["scenes_by_size"][key], after["scenes_by_size"][key])
        for key in before.get("scenes_by_size") or {}
    ]
    for key, old_levels, new_levels in sets:
        for a, b in zip(old_levels, new_levels, strict=True):
            if a["name"] == name:
                a = {**a, "exits": [["door", 1248, 256]]}
            assert a == b, key


def test_a_bad_exit_kind_is_refused(repo):
    with pytest.raises(ValueError, match="door or a pipe"):
        save_with("SMW Donut Secret House (1/3)", {"exits": [["window", 1, 256]]})


def test_a_map_without_a_level_is_refused_with_why(repo):
    before = scenes.THEME.read_text()
    with pytest.raises(ValueError, match="Scenes tab"):
        areas.save_marks({"sheet": "smw/stages/not-picked-yet", "marks": {"nets": [[0, 8, 8, 8]]}})
    assert scenes.THEME.read_text() == before


def test_a_net_is_added_with_its_ends_in_order(marked):
    name = "SMW #1 Iggy's Castle (1/2)"
    nets = marks_of(level_named(name))["nets"] + [[300, 200, 380, 48]]
    assert save_with(name, {"nets": nets})["nets"][-1] == [200, 300, 380, 48]


def test_a_line_moves_and_goes(marked):
    name = "SMW #6 Wendy's Castle (1/3)"
    assert save_with(name, {"lines": [[1040, 370, 360]]})["lines"] == [[370, 1040, 360]]
    assert "lines" not in save_with(name, {"lines": []})


def test_a_track_is_saved_a_line_long_and_read_back(repo):
    name = "SMW #6 Wendy's Castle (1/3)"
    before = scenes.THEME.read_text()
    track = [[740, 340], [780, 340, 1], [780, 367, 1], [840, 367]]
    assert save_with(name, {"lines": [track]})["lines"] == [track]
    text = scenes.THEME.read_text()
    assert "[780, 340, 1]" in text
    level = level_named(name)
    assert areas.save_marks({"sheet": level["sheet"], "marks": marks_of(level)})["changed"] == []
    scenes.save(as_the_page_sends_it(level))
    assert scenes.THEME.read_text() == text, "the Scenes tab leaves it be"
    save_with(name, {"lines": []})
    assert scenes.THEME.read_text() == before


def test_removing_every_mark_leaves_the_key_out(marked):
    name = "SMW #1 Iggy's Castle (1/2)"
    level = save_with(name, {key: [] for key in areas.MARK_KEYS})
    assert not any(key in level for key in areas.MARK_KEYS)


def test_the_sheets_tab_is_given_each_levels_marks(marked):
    name = "SMW #6 Wendy's Castle (1/3)"
    level = level_named(name)
    state = areas.areas_state(level["sheet"])
    assert state["levels"][0]["marks"] == marks_of(level)
    assert state["levels"][0]["marks"]["lines"] == level["lines"]
    assert state["marks"] == marks_of(level)


def test_the_sheets_tab_is_given_the_maps_own_marks(repo):
    state = areas.areas_state("smw/stages/donut-secret-house-1-3")
    assert state["known"] == {
        "exits": [["door", 1232, 256]],
        "nets": [],
        "net_doors": [],
        "lines": [],
    }
    doors = [e for e in areas.areas_state("smb3/stages/4-6")["known"]["exits"] if e[0] == "door"]
    assert doors == [
        ["door", 672, 416],
        ["door", 672, 864],
        ["door", 1664, 352],
        ["door", 1664, 800],
    ]


def test_a_scene_keeps_what_is_turned_off_in_it(repo):
    level = level_named("SMW Donut Secret House (1/3)")
    x, lo, hi = level["pieces"][0][:3]
    off = {"water": "none", "off": {"exits": [["door", 1232, 256.0]], "nets": []}}
    req = {"game": "SMW", "sheet": level["sheet"], "pieces": [[x, lo, hi, level["top"], off]]}
    assert scenes.save(req)["level"]["pieces"][0][4]["off"] == {"exits": [["door", 1232, 256]]}


def test_the_donut_lifts_are_found_on_the_map(repo):
    # (a scene cut from a made-up level: its tile at the floor row is a donut tile)
    theme = json.loads(scenes.THEME.read_text())
    tile = [7, 7]
    theme["games"]["SMB3"]["donut_tiles"] = [tile]
    scenes.THEME.write_text(json.dumps(theme))
    row = [None] * 5
    row[1] = tile
    grid = [[None] * 5, [None] * 5, row]  # (row 2, dy 7: its top is the floor's, panel y 25)
    sc = {"level": "Made-up", "x": 160, "top": 40, "dx": 0, "dy": 7, "grid": grid}
    (scenes.SPRITES_DIR / "scenes.json").write_text(json.dumps({"scenes": [sc]}))
    scenes._DONUTS.clear()
    assert scenes.donut_marks("Made-up") == [[176, 192, 65]]
    assert scenes.donut_marks("Another") == []


def test_marks_are_written_to_every_size_set_that_has_the_map(repo):
    sheet = "smb3/stages/1-1"
    before = json.loads(scenes.THEME.read_text())
    assert any(lv.get("sheet") == sheet for lv in before["levels"])
    assert any(lv.get("sheet") == sheet for lv in before["scenes_by_size"]["64x64"])
    areas.save_marks({"sheet": sheet, "marks": {"exits": [["door", 100, 200]]}})
    after = json.loads(scenes.THEME.read_text())
    for levels in (after["levels"], after["scenes_by_size"]["64x64"]):
        level = next(lv for lv in levels if lv.get("sheet") == sheet)
        assert level["exits"] == [["door", 100, 200]]


def test_a_larger_panel_can_mark_a_map_whose_scenes_are_only_64x32(repo):
    # Size is read at import, so the 64x64 studio is its own process. 4-6's 64x64 scenes are taken out.
    root = scenes.THEME.parents[2]
    env = {
        **os.environ,
        "SPRITEBOARD_PANEL": "64x64",
        "PYTHONPATH": os.pathsep.join([str(root), str(root / "tools")]),
    }
    script = """
import json
from studio.tabs import areas, scenes
sheet = "smb3/stages/4-6"
theme = json.loads(scenes.THEME.read_text())
theme["scenes_by_size"]["64x64"] = [
    lv for lv in theme["scenes_by_size"]["64x64"] if lv.get("sheet") != sheet
]
scenes.THEME.write_text(json.dumps(theme, indent=4) + "\\n")
state = areas.areas_state(sheet)
assert state["levels"] == []
assert state["marks"]["exits"] == []
assert ["door", 672, 416] in state["known"]["exits"]
out = areas.save_marks({"sheet": sheet, "marks": {"exits": [["pipe", 608, 352]]}})
assert out["ok"] and out["marks"]["exits"] == [["pipe", 608, 352]]
theme = json.loads(scenes.THEME.read_text())
level = next(lv for lv in theme["levels"] if lv["sheet"] == sheet)
assert level["exits"] == [["pipe", 608, 352]]
scenes.save({"game": "SMB3", "sheet": sheet, "sky": [179, 243, 204],
             "pieces": [[656, 0, 48, 392]]})
theme = json.loads(scenes.THEME.read_text())
added = next(lv for lv in theme["scenes_by_size"]["64x64"] if lv["sheet"] == sheet)
assert added["exits"] == [["pipe", 608, 352]]
"""
    subprocess.run([sys.executable, "-c", script], cwd=root, env=env, check=True)
