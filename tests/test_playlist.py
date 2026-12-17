"""Which scene comes next, and what a restart remembers of it."""

import json
from itertools import pairwise

import pytest

from spriteboard.mario.playlist import Playlist
from spriteboard.mario.stage import Level, Stage


def level(name, count):
    stages = [
        Stage(name, x=64 * i, top=0, lo=0, hi=48, image=None, sky=(0, 0, 0)) for i in range(count)
    ]
    return Level(name, game="SMB1", sheet=name, stages=stages)


LEVELS = [level("1-1", 3), level("1-2", 1), level("1-3", 2)]
ALL = [(0, 0), (0, 1), (0, 2), (1, 0), (2, 0), (2, 1)]


def run(playlist, count, here=None):
    """The next scenes, from the first if here isn't given."""
    scenes = []
    while len(scenes) < count:
        here = playlist.next(here) if here else playlist.first()
        scenes.append(here)
    return scenes


def test_in_order_goes_round_the_levels():
    assert run(Playlist(LEVELS, shuffle=False), 8) == [*ALL, (0, 0), (0, 1)]


def test_in_order_carries_on_from_where_the_studio_put_him():
    assert Playlist(LEVELS, shuffle=False).next((1, 0)) == (2, 0)


def test_shuffled_shows_them_all_before_any_again_and_none_twice_in_a_row():
    for _ in range(50):
        scenes = run(Playlist(LEVELS), 18)
        assert [sorted(scenes[i : i + 6]) for i in (0, 6, 12)] == [ALL] * 3
        assert all(a != b for a, b in pairwise(scenes))


def test_one_scene_alone_comes_again():
    assert run(Playlist([level("1-1", 1)]), 3) == [(0, 0)] * 3


def test_a_restart_carries_on(tmp_path):
    file = tmp_path / "playlist.json"
    before = run(Playlist(LEVELS, file=file), 4)
    after = run(Playlist(LEVELS, file=file), 2)
    assert sorted(before + after) == ALL
    assert [f.name for f in tmp_path.iterdir()] == ["playlist.json"]


def test_a_restart_with_other_levels(tmp_path):
    """1-2 gone and a new one in front, so every place in the list is another: what was seen
    stays seen, and the new scenes are among those to come."""
    file = tmp_path / "playlist.json"
    names = [LEVELS[li].stages[si].key for li, si in run(Playlist(LEVELS, file=file), 4)]
    now = [level("new", 2), LEVELS[0], LEVELS[2]]
    to_come = {s.key for lv in now for s in lv.stages} - set(names)
    scenes = run(Playlist(now, file=file), len(to_come))
    assert {now[li].stages[si].key for li, si in scenes} == to_come


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"left": 3, "seen": []}', '{"left": [["1-1"'])
def test_a_spoiled_file_is_a_fresh_start(tmp_path, text):
    file = tmp_path / "playlist.json"
    file.write_text(text)
    assert sorted(run(Playlist(LEVELS, file=file), 6)) == ALL
    assert json.loads(file.read_text())["left"] == []


def test_a_folder_it_cant_write_to_only_forgets(tmp_path):
    assert sorted(run(Playlist(LEVELS, file=tmp_path / "gone" / "playlist.json"), 6)) == ALL
