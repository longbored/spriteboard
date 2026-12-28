"""A scene-independent matrix: floors, fixtures, who can come, and the clock on a bare stage."""

import pytest
from blank import blank_theme

from spriteboard.mario.enemies.base import on_floor
from spriteboard.mario.enemies.fliers import Grinder
from spriteboard.mario.enemies.giants import MegaMole
from spriteboard.mario.enemies.passers import Climber
from spriteboard.mario.enemies.stretch import Stretch
from spriteboard.mario.enemies.walkers import LilSparky
from spriteboard.mario.stage import Stage
from spriteboard.scene import W


def stage(**facts):
    return Stage("a level", 0, 0, 0, W - 16, image=None, sky=(0, 0, 0), pick_w=W, **facts)


def scene_of(st):
    return type("S", (), {"stage": st, "hero": type("H", (), {"tune": None})()})()


# --- floors ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("facts", "icy", "wading", "seabed"),
    [
        ({}, False, False, False),
        ({"ice": True}, True, False, False),
        ({"ice": [(8, 24)]}, True, False, False),
        ({"underwater": True}, False, False, True),
        ({"underwater": True, "surface": 8}, False, True, False),
        ({"underwater": True, "waterfall": True}, False, True, False),
        ({"belt": 1}, False, False, False),
        ({"donuts": [(16, 32, 25)]}, False, False, False),
    ],
)
def test_floor_kinds(facts, icy, wading, seabed):
    s = stage(**facts)
    if facts.get("ice") == [(8, 24)]:
        assert s.icy_at(10) and not s.icy_at(0)
    else:
        assert s.icy_at(10) is icy
    assert s.wading is wading
    assert s.seabed is seabed


def test_a_drop_ends_the_floor():
    s = stage()
    s.hi = 20
    assert s.ground[1] < W
    assert s.from_left(8)


def test_a_gap_is_a_drop_between_stretches():
    s = stage(walk=(0, 16, 32, 64, 80, 96, 112))
    s.lo, s.hi = 0, 32
    assert s.stretches() == [(0, 32), (64, 112)]
    assert s.floor_under(20)[1] < 64
    assert s.floor_under(50) == (50, 50)
    assert s.floor_under(80)[0] > 32
    assert on_floor(s.floor_under(20), 20)
    assert not on_floor(s.floor_under(50), 50)


def test_ice_stretch_is_only_that_stretch():
    s = stage(ice=[(16, 32)])
    assert [s.icy_at(x) for x in (15, 16, 31, 32)] == [False, True, True, False]


# --- fixtures -------------------------------------------------------------------------------


def test_a_pipe_at_the_floor_is_in_view():
    s = stage(pipes=[[16, 25]])
    s.top = 0
    assert s.pipes_in_view()


def test_a_full_net_is_a_climb():
    s = stage(nets=[[0, W, 31, 32]])
    s.top = 0
    s.pick_h = 32
    assert s.climb is not None


def test_a_grinder_needs_a_line_across():
    assert stage().grinder_lift() is None
    s = stage(lines=[[0, W, 10]])
    s.x = 0
    assert s.lines == [[0, W, 10]]


# --- who can come ---------------------------------------------------------------------------


def test_full_floor_enemies_need_floor_across():
    open_floor = scene_of(stage())
    short = stage()
    short.hi = 20
    short.pick_w = W
    assert LilSparky.available(open_floor)
    assert MegaMole.available(open_floor)
    assert not LilSparky.available(scene_of(short))
    assert not MegaMole.available(scene_of(short))


def test_stretch_wants_floor_across_and_no_belt():
    assert Stretch.available(scene_of(stage()))
    assert not Stretch.available(scene_of(stage(belt=1)))
    short = stage()
    short.hi = 20
    assert not Stretch.available(scene_of(short))


def test_a_climber_needs_a_net():
    assert not Climber.available(scene_of(stage()))
    s = stage(nets=[[0, W, 31, 32]])
    s.top = 0
    assert Climber.available(scene_of(s))


def test_a_grinder_needs_its_line():
    assert not Grinder.available(scene_of(stage()))


def test_swimmers_only_on_a_seabed():
    assert not stage().seabed
    assert stage(underwater=True).seabed


# --- blank board ----------------------------------------------------------------------------


def test_a_blank_board_loads_each_floor(monkeypatch):
    import spriteboard.mario.scene as scenes

    for facts in ({}, {"ice": True}, {"underwater": True}, {"belt": -1}, {"donuts": [(0, 16, 25)]}):
        theme = blank_theme({"a": 1}, scenes=1, **facts)
        monkeypatch.setattr(scenes, "Theme", lambda *a, theme=theme, **k: theme)
        board = scenes.MarioScene([])
        assert board.stage is not None
        if facts.get("ice"):
            assert board.hero.slippery or board.stage.ice
        if facts.get("underwater"):
            assert board.stage.underwater
        if facts.get("belt"):
            assert board.stage.belt == facts["belt"]
