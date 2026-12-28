"""Line guides of any shape: where a scene can use one, and how he gets by what rides it."""

import math
from types import SimpleNamespace

import pytest

from spriteboard.mario.enemies.fliers import Fuzzy, Grinder
from spriteboard.mario.games import tuning
from spriteboard.mario.jumps import Jump
from spriteboard.mario.stage import Stage
from spriteboard.mario.theme import Theme
from spriteboard.mario.tracks import LAST, Ride, along, outline, spot_to_wait, way_past
from spriteboard.scene import GROUND_Y, W
from studio.tabs import areas

LOW, HIGH = GROUND_Y - 17, GROUND_Y - 17 - 30


def stage(*tracks, hi=48, **facts):
    s = Stage("a level", x=100, top=200, lo=0, hi=hi, image=None, sky=(0, 0, 0), **facts)
    s.lines = [[[x + s.x, y + s.view_top, *bent] for x, y, *bent in t] for t in tracks]
    return s


class Him(SimpleNamespace):
    clearance = 8

    def can(self, move):
        return move in self.moves

    def jump_of(self, peak):
        return Jump(peak, self.tune)


def him(x=24, moves=("spin", "duck")):
    look = SimpleNamespace(
        stand=SimpleNamespace(h=20, art_h=20), duck=SimpleNamespace(h=14, art_h=14)
    )
    return Him(x=x, look=look, tune=tuning("SMW"), moves=moves, stand_span=(4, 44))


@pytest.fixture(autouse=True)
def _heights(monkeypatch):
    monkeypatch.setattr("spriteboard.mario.tracks.art_height", lambda s: s.h)


def test_a_rounded_corner_stays_between_its_sides():
    pts = outline([[0, 0], [40, 0, 1], [40, 40]])
    assert pts[0] == (0, 0) and pts[-1] == (40, 40)
    # a quarter circle, 40 px round (0, 40)
    assert all(abs(math.dist(p, (0, 40)) - 40) < 0.01 for p in pts)


def test_two_rounded_corners_share_the_side_between_them():
    pts = outline([[0, 0], [40, 0, 1], [40, 40, 1], [80, 40]])
    assert any(math.dist(p, (40, 20)) < 0.01 for p in pts)


def test_a_sharp_corner_is_gone_through():
    assert outline([[0, 0], [20, 20], [40, 0]]) == [(0, 0), (20, 20), (40, 0)]
    assert along([(0, 0), (3, 0)]) == [(0, 0), (2, 0), (3, 0)]


def test_a_track_right_across_goes_both_ways():
    ways = stage([[-40, LOW], [W + 40, LOW]]).rides(16)
    assert len(ways) == 2 and ways[0] == ways[1][::-1]


def test_one_that_ends_at_the_edge_is_led_out_of_view():
    (way, _) = stage([[0, LOW], [W, LOW]]).rides(16)
    assert way[0][0] == -16 and way[-1][0] == W + 16


@pytest.mark.parametrize(
    "track",
    [
        [[-40, LOW], [W // 2, LOW]],  # it stops inside
        [[-40, LOW], [W // 2, GROUND_Y + 4], [W + 40, LOW]],  # into the floor
        [[W + 100, LOW], [W + 300, LOW]],  # somewhere else
    ],
)
def test_no_use_to_the_scene(track):
    s = stage(track)
    assert s.rides(16) == []
    assert not Grinder.available(SimpleNamespace(stage=s))


def test_a_loop_can_be_rounded_where_it_starts():
    loop = [[0, 0, 1], [40, 0, 1], [40, 40, 1], [0, 40, 1], [0, 0]]
    pts = outline(loop)  # a circle, 20 px round its middle
    assert pts[0] == pts[-1]
    assert all(abs(math.dist(p, (20, 20)) - 20) < 0.01 for p in pts)
    assert areas.clean_marks({"lines": [loop]})["lines"] == [loop]


def test_a_loop_is_ridden_where_it_is_in_view():
    top, right = LOW - 6, W + 15  # (one of Forest Fortress's: nearly out of view at its right)
    loop = [[0, top], [right, top], [right, LOW], [0, LOW], [0, top]]
    s = stage(loop)
    s.top = 200
    ways = s.rides(16)
    assert ways and all(way[0][0] > W and way[-1][0] > W for way in ways)
    assert stage([[16, top], [40, top], [40, LOW], [16, LOW], [16, top]]).rides(8) == []


def test_a_fuzzy_goes_where_a_grinder_wont_fit():
    s = SimpleNamespace(stage=stage([[-40, GROUND_Y - 9], [W + 40, GROUND_Y - 9]]))
    assert Fuzzy.available(s) and not Grinder.available(s)


def test_tracks_are_not_level_lines():
    s = stage([[-40, LOW], [W + 40, LOW]])
    assert s.grinder_lift() is None


def clear(hero, ride, way):
    """Whether he's out of its way all through the ride, hopping when he said he would."""
    for n in range(int(ride.seconds * 60)):
        t = n / 60
        lift, tall = 0.0, 20
        for t0, what, up in way:
            if what == "duck" and t0 <= t <= up:
                tall = 14
            elif what == "over":
                jump = hero.jump_of(up + hero.clearance)
                if t0 <= t <= t0 + jump.time:
                    lift = jump.lift_at(t - t0)
        x, low = ride.at(t)
        beside = x < hero.x + 16 and x + ride.w > hero.x
        if beside and low < lift + tall and low + ride.h > lift:
            return False
    return True


@pytest.mark.parametrize("size", [16, 32])
@pytest.mark.parametrize(
    "track",
    [
        [[-40, LOW], [W + 40, LOW]],
        [[-40, LOW], [W // 2, LOW - 10], [W + 40, LOW]],
        [[-40, HIGH], [W + 40, HIGH]],
        [[-40, HIGH], [W // 2, HIGH, 1], [W // 2, LOW, 1], [W + 40, LOW]],
    ],
)
def test_his_way_past_is_clear_of_it(track, size):
    for points in stage(track).rides(size / 2):
        ride = Ride(points, 40, size, size)
        for x in range(4, 45, 8):
            hero = him(x)
            way = way_past(hero, ride)
            assert way is None or clear(hero, ride, way), (x, way)


def test_he_hops_a_low_one_and_stands_under_a_high_one():
    low, high = ([[-40, y], [W + 40, y]] for y in (LOW, GROUND_Y - 60))
    ride = Ride(stage(low).rides(8)[0], 40, 16, 16)
    assert [what for _, what, _ in way_past(him(), ride)] == ["over"]
    over = Ride([(-40, GROUND_Y - 60), (W + 40, GROUND_Y - 60)], 40, 16, 16)
    assert way_past(him(), over) == [], high


def test_he_spins_off_one_only_if_he_can():
    ride = Ride(stage([[-40, LOW], [W + 40, LOW]]).rides(16)[0], 95, 32, 32)
    assert way_past(him(), ride, bounce=True)[0][1] == "bounce"
    assert way_past(him(moves=()), ride, bounce=True)[0][1] == "over"
    assert way_past(him(), ride, bounce=LAST)[0][1] == "over"


def test_with_no_way_past_there_is_no_spot():
    # back and forth over all the floor, low, faster than he can hop it
    points = [(x, LOW) for x in [-40, *[W, 0] * 12, W + 40]]
    ride = Ride(points, 400, 32, 32)
    assert way_past(him(), ride) is None
    assert spot_to_wait(him(), ride) is None


def test_a_saved_track_is_tidied():
    marks = {"lines": [[[8.0, 8, 1], [8, 8], [40, 8, True], [40, 40, 0], [80, 40, 1]], [90, 8, 3]]}
    assert areas.clean_marks(marks)["lines"] == [
        [[8, 8], [40, 8, 1], [40, 40], [80, 40]],
        [8, 90, 3],
    ]
    with pytest.raises(ValueError, match="two points"):
        areas.clean_marks({"lines": [[[8, 8], [8, 8]]]})


def riders_of(line, **facts):
    """What the theme adds to a scene's mix for its line."""
    kinds = {
        k: SimpleNamespace(cls=c) for k, c in (("saw", Grinder), ("fuzz", Fuzzy), ("a", object))
    }
    theme = SimpleNamespace(
        enemy_kinds=kinds, catalog=dict.fromkeys(kinds, SimpleNamespace(game="SMW"))
    )
    s = stage(**facts)
    s.lines, s.enemies = [line], dict(facts.get("enemies", {"a": 3}))
    Theme._send_riders(theme, s, "SMW")
    return s.enemies


ACROSS = [90, 180, 200 + LOW]


def test_a_scene_with_a_line_gets_what_rides_it():
    track = [[60, ACROSS[2]], [220, ACROSS[2]]]
    for line in (ACROSS, track):
        assert riders_of(line) == {"a": 3, "saw": 1, "fuzz": 1}
        assert riders_of(line, held=["saw"]) == {"a": 3, "fuzz": 1}
        assert riders_of(line, enemies={"saw": 2}) == {"saw": 2}, "it lists its own"
        assert riders_of(line, underwater=True) == {"a": 3}
    assert riders_of([120, 180, ACROSS[2]]) == {"a": 3}, "not right across"
