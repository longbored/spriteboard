"""Donut lifts: how long he's on one, falling and coming back, and that he keeps off ones that
are out. His frames here are plain blocks, only for their size."""

import random

import pytest
from PIL import Image

from spriteboard.mario.donuts import DonutLifts
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.scene import H
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05  # the panel's 20 frames a second
TOP = 25  # the floor's top
ONE = [(24, 40, TOP)]  # one lift, with floor either side
ALL = [(x, x + 16, TOP) for x in range(0, 64, 16)]  # nothing but lifts


def block():
    return Sprite(Image.new("RGBA", (16, 16), "white"))


def standing(places, x, state="idle"):
    hero = Hero(Look(stand=block(), walk=[block(), block()]), 0, 48, tune=tuning("SMB3"))
    hero.donuts = DonutLifts(hero, places)
    hero.x, hero.state, hero.timer = x, state, 100.0
    return hero


def run(hero, seconds):
    for _ in range(round(seconds / DT)):
        hero.update(DT, None, False)
        yield


@pytest.fixture(autouse=True)
def seeded():
    random.seed(3)


@pytest.fixture
def let_go(monkeypatch):
    """He lets every one fall he gets on, with nothing about."""
    monkeypatch.setattr("spriteboard.mario.donuts.LET_GO", 1.0)


@pytest.mark.parametrize(
    ("x", "on"),
    [(12, []), (13, [0]), (24, [0]), (28, [0]), (29, [0, 1]), (35, [0, 1]), (36, [1]), (52, [])],
)
def test_his_feet_not_his_frame_are_on_it(x, on):
    lifts = DonutLifts(None, [(24, 40, TOP), (40, 56, TOP)])
    assert lifts.at(x) == [lifts.lifts[i] for i in on]


@pytest.mark.parametrize("x", range(0, 49))
def test_its_span_is_where_his_feet_are_on_it(x):
    lift = DonutLifts(None, ONE).lifts[0]
    a, b = lift.span
    assert lift.under(x) == (a <= x < b)


def test_the_count_starts_again_once_hes_off_it():
    hero = standing(ONE, 24)
    lift = hero.donuts.lifts[0]
    hero.donuts.count(0.3, None)
    assert lift.on == pytest.approx(0.3)
    hero.x = 0
    hero.donuts.count(DT, None)
    assert lift.on == 0


def test_none_is_counted_in_the_air():
    hero = standing(ONE, 24, "jump")
    hero.donuts.count(0.3, None)
    assert hero.donuts.lifts[0].on == 0


def test_stood_on_one_he_steps_off_before_it_falls():
    hero = standing(ONE, 24)
    for _ in run(hero, 3):
        assert not hero.donuts.out
    assert not hero.donuts.at(hero.x)
    assert not hero.airborne


def test_one_hes_on_too_long_falls_and_he_hops_off():
    hero = standing(ONE, 24)
    hero.donuts.lifts[0].on = hero.tune.DONUT_TIME  # (whatever kept him on it)
    hero.donuts.count(DT, None)
    assert hero.donuts.lifts[0].drop == 0
    assert hero.airborne
    for _ in run(hero, 1):
        assert hero.airborne or not hero.donuts.over_hole(hero.x)
    assert not hero.airborne


def test_one_he_lets_go_falls_goes_and_comes_back(let_go):
    hero = standing(ONE, 24)
    hero.donuts.quiet = True
    lift = hero.donuts.lifts[0]
    waited = next(i for i, _ in enumerate(run(hero, 3), 1) if lift.out) * DT
    assert waited == pytest.approx(hero.tune.DONUT_TIME, abs=2 * DT)
    was = 0
    while lift.drop is not None:
        assert lift.drop >= was
        was = lift.drop
        next(run(hero, DT))
    assert lift.y + was + 8 >= H  # (nearly off the panel, the frame before it's gone)
    away = next(i for i, _ in enumerate(run(hero, 10), 1) if not lift.out) * DT
    assert away == pytest.approx(hero.tune.DONUT_BACK, abs=2 * DT)


def test_with_something_about_he_lets_none_go(let_go):
    hero = standing(ONE, 24)
    hero.donuts.quiet = False
    for _ in run(hero, 3):
        assert not hero.donuts.out


def test_it_doesnt_come_back_with_him_over_it():
    hero = standing(ONE, 24, "jump")
    lift = hero.donuts.lifts[0]
    lift.gone = hero.tune.DONUT_BACK + 1
    hero.donuts.count(DT, None)
    assert lift.out
    hero.x = 0
    hero.donuts.count(DT, None)
    assert not lift.out


@pytest.mark.parametrize(("x", "span"), [(4, (0, 13)), (44, (36, 48))])
def test_his_walk_stops_at_a_gone_one(x, span):
    hero = standing(ONE, x)
    assert hero.walk_span() == (0, 48)
    hero.donuts.lifts[0].gone = 0.0
    assert hero.walk_span() == span


def test_on_foot_he_turns_back_at_a_gone_one():
    hero = standing(ONE, 14, "walk")
    hero.donuts.lifts[0].gone = 0.0
    hero.donuts.keep_off_holes(12)
    assert (hero.x, hero.dir) == (12, -1)


def test_come_down_over_a_gone_one_he_goes_to_its_nearer_side():
    hero = standing(ONE, 30)
    hero.donuts.lifts[0].gone = 0.0
    hero.donuts.keep_off_holes(30)
    assert hero.x == 36


def test_shifting_across_lifts_he_keeps_every_one_up():
    hero = standing(ALL, 8)
    hero.step_to(48)
    for _ in run(hero, 8):
        assert not hero.donuts.out
        if hero.state == "idle" and abs(hero.x - 48) <= 0.5:
            break
    else:
        raise AssertionError(f"still in {hero.state} at {hero.x}")
    assert not hero.donuts.out


@pytest.mark.parametrize("seed", range(5))
def test_with_no_floor_he_keeps_every_lift_up(seed):
    random.seed(seed)
    hero = standing(ALL, 20)
    hops = 0
    for _ in run(hero, 60):
        assert not hero.donuts.out
        hops += hero.state == "jump" and hero.air_t == 0
    assert hops  # (hopping where he is, now and then)


@pytest.mark.parametrize("seed", range(5))
def test_letting_them_go_hes_never_stood_over_a_gap(seed, let_go):
    random.seed(seed)
    hero = standing(ALL, 20)
    hero.donuts.quiet = True
    fell = 0
    for _ in run(hero, 60):
        fell += any(d.drop == 0 for d in hero.donuts.lifts)
        assert hero.airborne or not hero.donuts.over_hole(hero.x)
    assert fell


def test_with_no_lifts_hes_free_to_stand_anywhere():
    hero = standing([], 24)
    assert hero.walk_span() == hero.stand_span
    for _ in run(hero, 3):
        assert (hero.x, hero.donuts.out) == (24, False)
