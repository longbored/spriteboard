"""Setting off on a jump: onto something, over it, or across to a spot. Nothing of one is left
over in the next."""

import math

import pytest
from PIL import Image

from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05
JUMP = ("state", "air_t", "jump_h", "hurdle", "hop_vx", "hop_lo", "hop_hi", "extra_clear", "spin")


@pytest.fixture
def hero():
    """One standing on the floor, his frames blank blocks."""
    stand = Sprite(Image.new("RGBA", (16, 16), "white"))
    one = Hero(Look(stand=stand, walk=[stand]), 0, 48, tune=tuning("SMW"))
    one.x, one.state, one.timer = 20.0, "idle", 100.0
    return one


def ways(hero):
    return {
        "onto": lambda: hero.jump_onto(16),
        "over": lambda: hero.jump_over(20),
        "drifting": lambda: hero.jump_over(20, 5.0),
        "across": lambda: hero.hop_to(hero.x + 10, 8),
    }


@pytest.mark.parametrize("last", ["onto", "over", "drifting", "across", "high", "spun"])
@pytest.mark.parametrize("way", ["onto", "over", "drifting", "across"])
def test_a_jump_is_the_same_whatever_the_last_one_was(hero, way, last):
    go = ways(hero)
    go[way]()
    fresh = [getattr(hero, k) for k in JUMP]
    (go | {"high": lambda: hero.jump_onto(30, 11), "spun": lambda: hero.jump_onto(9, spin=True)})[
        last
    ]()
    hero.state = "idle"
    go[way]()
    assert [getattr(hero, k) for k in JUMP] == fresh


def down(hero):
    """Till he's down; how high he got."""
    top = 0.0
    for _ in range(100):
        hero.update(DT, None, False)
        top = max(top, hero.lift)
        if not hero.airborne:
            return top
    raise AssertionError("still up")


def test_over_something_he_goes_straight_up_and_down(hero):
    hero.jump_over(20)
    assert down(hero) == pytest.approx(20 + hero.clearance, abs=1.5)
    assert hero.x == 20


@pytest.mark.parametrize("dx", [-12, 9])
def test_drifting_he_comes_down_where_he_meant_to(hero, dx):
    hero.jump_over(20, hero.drift(20, dx))
    down(hero)
    assert hero.x == pytest.approx(20 + dx, abs=1)


@pytest.mark.parametrize("to", [4, 18, 41])
def test_across_he_comes_down_on_the_spot(hero, to):
    hero.hop_to(to, 8)
    down(hero)
    assert hero.x == pytest.approx(to, abs=hero.top_speed * DT)


def test_a_drift_keeps_him_on_the_floor(hero):
    hero.hi = 24
    hero.jump_over(20, hero.drift(20, 15))
    down(hero)
    assert hero.x == 24


def test_he_jumps_a_gap_to_the_next_stretch(hero):
    hero.stretches = [(0, 16), (48, 48)]
    hero.lo, hero.hi = 0, 16
    hero.x = 8.0
    hero.step_to(48)
    for _ in range(200):
        hero.update(DT, None, False)
        if (hero.lo, hero.hi) == (48, 48) and abs(hero.x - 48) < 1:
            break
    else:
        raise AssertionError(f"still at {hero.x} in {hero.state}")
    assert (hero.lo, hero.hi) == (48, 48)
    assert hero.x == pytest.approx(48, abs=1)


def test_under_water_he_stays_on_his_stretch(hero):
    hero.stretches = [(0, 16), (48, 48)]
    hero.lo, hero.hi = 0, 16
    hero.x = 8.0
    hero.water_top = math.inf
    hero.step_to(48)
    assert hero.shift_to <= hero.stand_max


@pytest.mark.parametrize("way", [1, -1])
def test_he_hops_the_gaps_on_his_way_out(hero, way):
    hero.stretches = [(0, 0), (24, 24), (48, 48)]
    hero.lo = hero.hi = 24
    hero.x, hero.state, hero.exit_dir = 24.0, "exit", way
    hops, was = 0, False
    for _ in range(400):
        hero.update(DT, None, True)
        hops += hero.gap_hop and not was
        was = hero.gap_hop
        if hero.offstage:
            break
        if not hero.airborne and 0 < hero.x < 48:  # (off the panel's side is floor)
            assert any(lo - 12 <= hero.x <= hi + 12 for lo, hi in hero.stretches), hero.x
    assert hero.offstage and hero.exit_dir == way
    assert hops == 1


def test_he_leaves_by_a_side_he_can_get_to(hero):
    # floor only at the left side, and a gap on the way there
    hero.stretches = [(0, 0), (24, 24)]
    hero.lo = hero.hi = 24
    hero.x = 24.0
    hero.update(DT, None, True)
    assert (hero.state, hero.exit_dir) == ("exit", -1)
