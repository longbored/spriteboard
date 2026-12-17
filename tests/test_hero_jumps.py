"""Setting off on a jump: onto something, over it, or across to a spot. Nothing of one is left
over in the next."""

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
