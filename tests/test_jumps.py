"""How his jumps go: in the air, up out of a wade, against a waterfall, and swimming up."""

import math
from itertools import pairwise

import pytest
from PIL import Image

from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.mario.jumps import Jump, SwimJump, WadingJump, WaterfallJump
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

SMB3 = tuning("SMB3")
JUMPS = [
    Jump(30, SMB3),
    WadingJump(30, SMB3, surface=9),
    WadingJump(60, SMB3, surface=9),  # (higher than it can jump out of the water)
    WaterfallJump(30, SMB3),
    SwimJump(30, tuning("SMW")),
]
every_kind = pytest.mark.parametrize(
    "jump", JUMPS, ids=["dry", "wading", "capped", "waterfall", "swim"]
)


def at(jump, steps=200):
    """(when, how high) all through it."""
    return [(jump.time * k / steps, jump.lift_at(jump.time * k / steps)) for k in range(steps + 1)]


@every_kind
def test_up_from_the_floor_and_back_to_it(jump):
    path = at(jump)
    assert path[0][1] == pytest.approx(0, abs=0.01) and path[-1][1] == pytest.approx(0, abs=0.01)
    top = jump.lift_at(jump.peak_time)
    assert top == pytest.approx(max(lift for _, lift in path), abs=0.1)
    assert 0 < top <= jump.peak + 1e-6


@every_kind
def test_it_never_jerks(jump):
    """Where one part of a jump ends is where the next starts."""
    path = at(jump, 2000)
    fastest = 400 * jump.time / 2000  # px in a step
    assert all(abs(b - a) < fastest for (_, a), (_, b) in pairwise(path))


@every_kind
def test_when_he_is_at_a_height_is_where_he_is_then(jump):
    """What he's told before he takes off is what happens: else he'd miss what he jumps on."""
    for height in (4, 9, 12, 16):
        up, down = jump.rise_time(height), jump.land_time(height)
        assert 0 < up < jump.peak_time < down < jump.time
        assert jump.lift_at(up) == pytest.approx(height, abs=0.01)
        assert jump.lift_at(down) == pytest.approx(height, abs=0.01)


def test_a_wade_is_slower_and_stops_at_the_surface():
    jump = WadingJump(30, SMB3, surface=9)
    assert jump.time > Jump(30, SMB3).time
    back = jump.time - jump.sink
    assert not jump.back_in_water(back - 0.01) and jump.back_in_water(back + 0.01)
    assert jump.lift_at(back) == pytest.approx(9, abs=0.01)
    assert not Jump(30, SMB3).back_in_water(10)


def test_a_waterfall_is_climbed_a_stroke_at_a_time():
    jump = WaterfallJump(30, SMB3)
    assert len(jump.strokes) > 1
    for when, _, _ in jump.strokes:
        assert jump.stroke_age(when + 0.01) == pytest.approx(0.01)


def test_under_water_he_swims_up_a_stroke_at_a_time():
    """No jump: strokes as long as a stroke's frames, slower up than a jump, and he sinks back."""
    smw = tuning("SMW")
    swim = SwimJump(30, smw)
    assert len(swim.strokes) > 2
    for (t0, _, _), (t1, _, _) in pairwise(swim.strokes[:-1]):
        assert t1 - t0 == pytest.approx(3 * smw.SWIM_FRAME)
    assert swim.peak_time > 2 * Jump(30, smw).peak_time


@pytest.mark.parametrize(
    ("water", "waterfall", "peak", "kind"),
    [
        (None, False, 30, Jump),
        (math.inf, False, 30, SwimJump),
        (math.inf, True, 30, WaterfallJump),
        (24.0, False, 30, WadingJump),
        (24.0, False, 6, Jump),  # never out of the water
    ],
)
def test_the_water_says_which_kind_it_is(water, waterfall, peak, kind):
    frame = Sprite(Image.new("RGBA", (16, 16), "white"))
    hero = Hero(Look(stand=frame, swim=[frame]), 0, 48, tune=SMB3)
    hero.water_top, hero.waterfall = water, waterfall
    assert type(hero.jump_of(peak)) is kind
