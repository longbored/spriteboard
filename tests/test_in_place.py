"""A Ninji never comes in: it's there, hopping in place, as he walks on, or not at all."""

import random

import pytest
from test_director import GOOMBA, board, kind, sent  # noqa: F401

NINJI = kind("ninji")


@pytest.fixture
def castle(board):  # noqa: F811
    def make(mix, to_change=60.0, **facts):
        scene = board(mix, {"ninji": NINJI, "a": GOOMBA}, **facts)
        scene.to_change, scene.enemy = to_change, None
        scene.hero.walk_on()
        return scene

    return make


def starts(scene, times=300):
    """What's there as the scene starts, over this many."""
    there = []
    for _ in range(times):
        scene.enemy = None
        scene.hero.walk_on()
        scene.director.start_stage()
        there.append(scene.enemy)
    return there


def test_its_share_of_the_scenes_has_one(castle):
    there = starts(castle({"ninji": 1, "a": 2}))
    assert {e.kind for e in there if e} == {"ninji"}
    assert 70 < sum(e is not None for e in there) < 130


def test_it_never_comes_in_later(castle):
    assert set(sent(castle({"ninji": 1, "a": 1}))) == {"a"}
    assert sent(castle({"ninji": 1}), 5) == {None: 5}


def test_not_with_the_minute_too_near(castle):
    assert not any(starts(castle({"ninji": 1}, to_change=20.0)))


@pytest.mark.parametrize("heading", [1, -1])
def test_he_stops_short_of_it_on_the_floor(castle, heading):
    scene = castle({"ninji": 1})
    scene.hero.dir = heading
    for _ in range(50):
        e = starts(scene, 1)[0]
        gap = e.x - scene.hero.enter_to - 16 if heading > 0 else scene.hero.enter_to - e.x - 16
        assert 18 <= round(gap, 6) <= 28 and 0 <= e.x <= 48 and 0 <= scene.hero.enter_to <= 48
        assert e.dir == -heading


def test_it_stays_where_it_is(castle):
    scene = castle({"ninji": 1})
    e = next(filter(None, starts(scene)))
    x, e.hero, highest = e.x, scene.hero, 0
    scene.hero.state = "idle"
    random.seed(2)
    for _ in range(600):
        e.act(1 / 60)
        highest = max(highest, e.lift)
    assert e.x == x and highest > 8 and e.state == "walk" and e.lift == 0


def test_sent_by_hand_he_walks_on_to_it(castle):
    scene = castle({"a": 1})
    scene.hero.state, scene.hero.x = "idle", 24.0
    scene.director.send("ninji")
    assert scene.enemy.kind == "ninji" and scene.hero.state == "enter" and scene.hero.x == -16
