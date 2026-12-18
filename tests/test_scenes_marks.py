"""A map's marks on its level (doors, pipes, nets, the Grinder's line): edited in the Sheets tab and
saved by areas.save_marks, in the shapes the board reads, as text: only that level's mark keys change.
The Scenes tab draws them read only, and its save leaves them as they are."""

import difflib
import json

import pytest

from studio.tabs import areas, scenes
from studio.tabs.files import level_object, set_member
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


WITH_MARKS = [
    "SMW Donut Secret House (1/3)",
    "SMW #6 Wendy's Castle (3/3)",
    "SMW #6 Wendy's Castle (1/3)",
    "SMW #1 Iggy's Castle (1/2)",
]


def test_saving_the_marks_as_they_are_leaves_the_file_byte_for_byte(repo):
    before = scenes.THEME.read_text()
    for level in json.loads(before)["levels"]:
        if "sheet" in level:
            out = areas.save_marks({"sheet": level["sheet"], "marks": marks_of(level)})
            assert out["changed"] == [], level["name"]
            assert scenes.THEME.read_text() == before, level["name"]


def test_the_levels_with_marks_have_them(repo):
    # (so the test above says something)
    for name in WITH_MARKS:
        assert any(marks_of(level_named(name)).values()), name


def test_the_scenes_tab_leaves_the_marks_as_they_are(repo):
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
        text = set_member(text, level_object(text, sheet), key, None)
    return text


def test_a_door_moves_and_a_pipe_exit_is_added(repo):
    name = "SMW Donut Secret House (1/3)"
    before = scenes.THEME.read_text()
    exits = [["door", 1248, 16], ["pipe", 64, 32.0]]
    level = save_with(name, {"exits": exits})
    assert level["exits"] == [["door", 1248, 16], ["pipe", 64, 32]]
    assert all(isinstance(v, int) for e in level["exits"] for v in e[1:])
    after = scenes.THEME.read_text()
    assert without_marks(before, level["sheet"]) == without_marks(after, level["sheet"])
    assert "1232" in {line.strip().rstrip(",") for _, line in changed_lines(before, after)}


def test_marks_change_only_their_own_lines_in_the_file(repo):
    # a diff of the file: whatever differs is in the level's mark keys; no other line moved
    before = scenes.THEME.read_text()
    name = "SMW #1 Iggy's Castle (1/2)"
    nets = marks_of(level_named(name))["nets"]
    assert nets
    save_with(name, {"nets": [[a + 8, b + 16, y] for a, b, y in nets]})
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
    save_with(name, {"nets": [[40, 120, 400]], "grinder_line": [8, 90, 300]})
    added = scenes.THEME.read_text()
    assert level_named(name)["nets"] == [[40, 120, 400]]
    assert level_named(name)["grinder_line"] == [8, 90, 300]
    # (only additions, and the comma the line above them takes)
    gone = [line for sign, line in changed_lines(before, added) if sign == "-"]
    assert len(gone) == 1 and gone[0].rstrip().endswith("]"), gone
    save_with(name, {"nets": [], "grinder_line": None})
    assert scenes.THEME.read_text() == before


def test_the_other_levels_and_keys_are_left_alone(repo):
    before = json.loads(scenes.THEME.read_text())
    name = "SMW Donut Secret House (1/3)"
    save_with(name, {"exits": [["door", 1248, 16]]})
    after = json.loads(scenes.THEME.read_text())
    assert {k: v for k, v in before.items() if k != "levels"} == {
        k: v for k, v in after.items() if k != "levels"
    }
    for a, b in zip(before["levels"], after["levels"], strict=True):
        if a["name"] == name:
            a = {**a, "exits": [["door", 1248, 16]]}
        assert a == b


def test_a_bad_exit_kind_is_refused(repo):
    with pytest.raises(ValueError, match="door or a pipe"):
        save_with("SMW Donut Secret House (1/3)", {"exits": [["window", 1, 16]]})


def test_a_map_without_a_level_is_refused_with_why(repo):
    before = scenes.THEME.read_text()
    with pytest.raises(ValueError, match="Scenes tab"):
        areas.save_marks({"sheet": "smw/stages/not-picked-yet", "marks": {"nets": [[0, 8, 8]]}})
    assert scenes.THEME.read_text() == before


def test_pipes_are_x_and_width(repo):
    name = "SMW #3 Lemmy's Castle (4/4)"
    assert save_with(name, {"pipes": [[16, 32], [48, 32]]})["pipes"] == [[16, 32], [48, 32]]


def test_a_net_is_added_with_its_ends_in_order(repo):
    name = "SMW #1 Iggy's Castle (1/2)"
    nets = marks_of(level_named(name))["nets"] + [[300, 200, 380]]
    assert save_with(name, {"nets": nets})["nets"][-1] == [200, 300, 380]


def test_the_grinder_line_moves_and_goes(repo):
    name = "SMW #6 Wendy's Castle (1/3)"
    assert save_with(name, {"grinder_line": [370, 1040, 360]})["grinder_line"] == [370, 1040, 360]
    assert "grinder_line" not in save_with(name, {"grinder_line": None})


def test_removing_every_mark_leaves_the_key_out(repo):
    name = "SMW Valley Ghost House (2/3)"
    level = save_with(name, {"exits": [], "pipes": [], "nets": [], "grinder_line": None})
    assert not any(k in level for k in ("exits", "pipes", "nets", "grinder_line"))


def test_the_sheets_tab_is_given_each_levels_marks(repo):
    name = "SMW #6 Wendy's Castle (1/3)"
    level = level_named(name)
    state = areas.areas_state(level["sheet"])
    assert state["levels"][0]["marks"] == marks_of(level)
    assert state["levels"][0]["marks"]["grinder_line"] == level["grinder_line"]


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
    (scenes.SPRITES / "scenes.json").write_text(json.dumps({"scenes": [sc]}))
    scenes._DONUTS.clear()
    assert scenes.donut_marks("Made-up") == [[176, 192, 65]]
    assert scenes.donut_marks("Another") == []
