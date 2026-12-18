"""The scene picker's marks on a level's map (doors, pipes, nets, the Grinder's line): saved with
the level, in the shapes the board reads, and nothing else changes."""

import json

import pytest

from studio.tabs import scenes
from tests.test_file_edits import as_the_page_sends_it


def level_named(name):
    return next(lv for lv in json.loads(scenes.THEME.read_text())["levels"] if lv["name"] == name)


def marks_of(level):
    return {
        "exits": level.get("exits", []),
        "pipes": level.get("pipes", []),
        "nets": level.get("nets", []),
        "grinder_line": level.get("grinder_line"),
    }


def save_with(name, marks):
    req = as_the_page_sends_it(level_named(name))
    req["marks"] = marks
    scenes.save(req)
    return level_named(name)


WITH_MARKS = [
    "SMW Donut Secret House (1/3)",
    "SMW #6 Wendy's Castle (3/3)",
    "SMW #6 Wendy's Castle (1/3)",
    "SMW #1 Iggy's Castle (1/2)",
]


def test_saving_the_marks_as_they_are_leaves_the_file_byte_for_byte(repo):
    before = scenes.THEME.read_text()
    theme = json.loads(before)
    names = []
    for level in theme["levels"]:
        # (a level whose scenes tie on their most common top gets the other as its "top": the
        # picker's own, nothing to do with marks, so only the levels a save alone leaves be)
        scenes.save(as_the_page_sends_it(level))
        stable = scenes.THEME.read_text() == before
        scenes.THEME.write_text(before)
        if stable:
            names.append(level["name"])
            req = as_the_page_sends_it(level)
            req["marks"] = marks_of(level)
            scenes.save(req)
            assert scenes.THEME.read_text() == before, level["name"]
    assert set(WITH_MARKS) <= set(names)


def test_the_levels_with_marks_have_them(repo):
    # (so the test above says something)
    for name in WITH_MARKS:
        assert any(marks_of(level_named(name)).values()), name


def test_a_save_without_marks_keeps_the_levels_own(repo):
    before = scenes.THEME.read_text()
    for name in WITH_MARKS:
        scenes.save(as_the_page_sends_it(level_named(name)))
    assert scenes.THEME.read_text() == before


def test_a_door_moves_and_a_pipe_exit_is_added(repo):
    name = "SMW Donut Secret House (1/3)"
    exits = [["door", 1248, 16], ["pipe", 64, 32.0]]
    level = save_with(name, {"exits": exits})
    assert level["exits"] == [["door", 1248, 16], ["pipe", 64, 32]]
    assert all(isinstance(v, int) for e in level["exits"] for v in e[1:])


def test_a_bad_exit_kind_is_refused(repo):
    with pytest.raises(ValueError, match="door or a pipe"):
        save_with("SMW Donut Secret House (1/3)", {"exits": [["window", 1, 16]]})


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


def test_marks_leave_the_other_levels_and_keys_alone(repo):
    before = json.loads(scenes.THEME.read_text())
    name = "SMW Donut Secret House (1/3)"
    save_with(name, {"exits": [["door", 1248, 16]]})
    after = json.loads(scenes.THEME.read_text())
    for a, b in zip(before["levels"], after["levels"], strict=True):
        if a["name"] == name:
            a = {**a, "exits": [["door", 1248, 16]]}
        assert a == b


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
