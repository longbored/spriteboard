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


def test_the_maps_pipes_are_found_on_the_panel():
    s = stage(pipes=[[90, 16], [130, 32], [400, 32]])  # off the left edge, in view, far away
    assert s.pipes_in_view() == [(30, 32)]
    assert s.free_pipes(hero_x=30) == []
    assert s.free_pipes(hero_x=0) == [(30, 32)]
    assert s.spot_by_a_pipe(hero_x=30, gap=5) == 9


def test_a_net_right_across_comes_first():
    s = stage(nets=[[90, 130, 220], [90, 170, 220]])
    assert s.net() == (-10, 70, 4)
    assert stage(nets=[[110, 130, 220]]).net() is None, "none reaches a side"
