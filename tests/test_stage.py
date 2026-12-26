"""What a scene says about itself: its water, and where the map's things are on the panel."""

import math

import pytest

from spriteboard.mario.stage import Stage


def stage(**facts):
    return Stage("a level", x=100, top=200, lo=0, hi=48, image=None, sky=(0, 0, 0), **facts)


@pytest.mark.parametrize(
    ("water", "seabed", "wading", "top"),
    [
        ({}, False, False, None),
        ({"underwater": True}, True, False, math.inf),
        ({"underwater": True, "surface": 8}, False, True, 17.0),
        ({"underwater": True, "waterfall": True}, False, True, math.inf),
    ],
)
def test_the_water(water, seabed, wading, top):
    s = stage(**water)
    assert (s.seabed, s.wading, s.water_top) == (seabed, wading, top)


def test_ice_is_the_whole_floor_or_stretches_of_it():
    assert not stage().icy_at(10)
    assert stage(ice=True).icy_at(10)
    assert [stage(ice=[(8, 16)]).icy_at(x) for x in (7, 8, 16)] == [False, True, False]


def test_the_floor_ends_where_his_walk_stops_short():
    assert stage().ground == (-math.inf, math.inf)
    short = stage()
    short.hi = 30
    assert short.ground[0] == -math.inf and short.ground[1] < 64


def test_with_a_drop_on_one_side_it_comes_from_the_floor():
    short = stage()
    short.hi = 30
    assert short.from_left(8) and short.from_left(40)


def test_the_maps_pipes_are_found_on_the_panel():
    s = stage(
        pipes=[[80, 224], [130, 224], [140, 208], [400, 224]]
    )  # off the left edge, in view, higher up, far
    assert s.pipes_in_view() == [(30, 32)]
    assert s.free_pipes(hero_x=30) == []
    assert s.free_pipes(hero_x=0) == [(30, 32)]
    assert s.spot_by_a_pipe(hero_x=30, gap=5) == 9
    assert s.spot_by_a_pipe(hero_x=30, gap=5, stand=(-4, 8)) is None


def test_a_net_right_across_comes_first():
    s = stage(nets=[[90, 130, 220, 40], [90, 170, 220, 40]])
    assert s.net() == (-10, 70, 4, 44)
    assert stage(nets=[[110, 130, 220, 40]]).net() is None, "none reaches a side"


def test_a_grinder_rides_the_lowest_line_going_right_across():
    lines = [[90, 170, 205], [90, 170, 208], [90, 170, 215], [120, 170, 209]]  # in the floor, short
    assert stage(lines=lines).grinder_lift() == 1
    assert stage(lines=lines[2:]).grinder_lift() is None


def test_he_leaves_only_by_what_is_at_his_floor():
    s = stage(exits=[["door", 110, 224], ["boss_door", 120, 224], ["pipe", 130, 160]])
    assert s.exits_in_view() == [("door", 10, 16), ("door", 20, 32)]
