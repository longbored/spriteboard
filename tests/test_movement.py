"""The movement math: the games' numbers on the panel, and paths that keep clear of Mario."""

import itertools
import random

import pytest

from spriteboard.mario import common, dodge, floating, planners, tide
from spriteboard.mario.games import tuning
from spriteboard.scene import W

GAMES = ("SMB1", "SMB3", "SMW")


# --- the games' numbers on the panel ---


def test_everything_slows_by_the_same_amount():
    """Mario's walk (75) and a Goomba's (30) keep the game's proportions."""
    assert common.slowed(30) == pytest.approx(7)
    assert common.slowed(75) / common.slowed(30) == pytest.approx(75 / 30)


def test_a_launch_reaches_its_height():
    g = common.pull(6)
    for height in (1, 14, 40):
        t = common.launch(height, g) / g
        assert common.flight(t, height, g) == pytest.approx(height)
        assert common.air_time(height, g) == pytest.approx(2 * t)


def test_slowing_a_jump_does_not_change_its_height():
    """Speed up and gravity are slowed to match, so it rises as high as in the game."""
    up, gravity = common.rising(0x50), common.pull(6)
    assert up**2 / (2 * gravity) == pytest.approx(common.game_rise(0x50, 6))


def test_nothing_goes_mostly_off_the_top():
    assert common.fit_height(12, 16) == 12
    assert common.fit_height(200, 16) == common.GROUND_Y - 8
    assert common.fit_height(200, 16, lift=100) == 0


def test_animation_is_never_quicker_than_the_panel():
    assert common.frames(1) == common.PANEL_FRAME
    for n in range(1, 20):
        held = common.steps(n) / common.PANEL_FRAME
        assert held == pytest.approx(round(held)) and common.steps(n) >= n / common.FPS


@pytest.mark.parametrize("game", GAMES)
def test_he_lands_on_the_way_down(game):
    tune = tuning(game)
    for height in (8, 16, 24):
        jump = tune.jump_time(height + tune.CLEARANCE)
        assert jump / 2 < tune.contact_time(height) < jump


# --- the water ---


def test_the_rising_water_keeps_the_games_time():
    floating.check()
    tide.check()


# --- things thrown ---


def test_a_throw_falls_under_gravity_to_its_cap():
    path = dodge.simulate(0, 0, 16, 32, 4, 60, cap=64)
    assert path[:2] == [(0, 0), (1.0, 1.75)]
    falls = [a[1] - b[1] for a, b in itertools.pairwise(path)]
    assert max(falls) == 4.0


def test_a_fireball_never_goes_through_the_floor():
    path = dodge.simulate(0, 20, 16, 0, 4, 200, floor=0, bounce=48)
    assert min(y for _, y in path) == 0
    assert max(y for _, y in path[60:]) > 10


# --- paths planned around him ---

# a planner, with numbers like the board gives it, and how tall he is while it passes
PLANS = {
    "arc": (lambda hx: planners.plan_arc(hx, 16, common.pull(3), (12, 25)), 16, 16),
    "swim": (lambda hx: planners.plan_swim(hx, 16, 7.0, bob=1.0), 16, 16),
    "doze": (lambda hx: planners.plan_doze(hx, 16, 16, 16, 9.0, (1, 2)), 16, 16),
    "zigzag": (lambda hx: planners.plan_zigzag(hx, 16, 16, 14.0, 40), 16, 16),
    "overhead": (lambda hx: planners.plan_overhead(hx, 16, 16, 10, 12.0, bob=2.0), 16, 10),
    "speeding up": (
        lambda hx: planners.plan_overhead(hx, 16, 16, 10, 4.0, accel=8.0, top=30.0),
        16,
        10,
    ),
    "big bubble": (lambda hx: planners.plan_big_bubble(hx, 32, 32, 10, 14.0), 32, 10),
    "wave": (lambda hx: planners.plan_wave(hx, 16, 16, 10, 14.0, 96), 16, 10),
    "thwimp": (lambda hx: planners.plan_thwimp(hx, 16, 10, (16, 30)), 16, 10),
    "fly": (lambda hx: planners.plan_fly(hx, 24, 16, 8.0), 16, 16),
}


@pytest.mark.parametrize("name", PLANS)
def test_a_planned_path_never_touches_him_and_leaves(name):
    plan, w, his_height = PLANS[name]
    random.seed(1)
    found = 0
    for hx in range(common.STAND_MIN, common.STAND_MAX + 1, 4):
        for _ in range(20):
            got = plan(hx)
            if got is None:
                continue
            found += 1
            path, seconds, _direction = got
            for i in range(int(seconds * 60)):
                x, lift = path(i / 60)[:2]
                over_him = x < hx + 16 and x + w > hx
                assert not (over_him and lift < his_height), f"at {hx}, {i / 60:.2f} s in"
            x, lift = path(seconds + 0.1)[:2]
            assert x <= -w + 2 or x >= W - 2 or lift >= common.GROUND_Y - 1 or lift < -10
    assert found > 20
