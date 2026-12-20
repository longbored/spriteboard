"""A conveyor belt, and what's on it besides him."""

import random
from types import SimpleNamespace

import pytest
from blank import block

from spriteboard.mario.enemies import make_enemy
from spriteboard.mario.games import tuning

DT = 0.05
TUNE = tuning("SMB3")
BELT = TUNE.BELT_SPEED
SHELLED = {"walk": [block(), block()], "shell": block(), "_spec": {}}
BONES = {
    "walk": [block(), block()],
    "collapse": block(),
    "pile": block(),
    "shake": [block()],
    "_spec": {},
}


def on_belt(belt, d=-1, state="walk", frames=SHELLED, behavior="walk", hero_x=None):
    e = make_enemy("a", frames, True, 24, d, behavior, tune=TUNE)
    e.belt, e.state, e.hero_x, e.timer = belt, state, hero_x, 9.0
    return e


def across(e, seconds=0.5):
    x = e.x
    for _ in range(round(seconds / DT)):
        e.update(DT)
    return (e.x - x) / seconds


@pytest.mark.parametrize("belt", [-BELT, BELT])
def test_a_walker_is_carried_with_it_and_steps_faster_against_it(belt):
    walk, way = TUNE.ENEMY_SPEED, 1 if belt > 0 else -1
    along, against = on_belt(belt, way), on_belt(belt, -way)
    assert across(along) == pytest.approx(way * (walk + BELT))
    assert across(against) == pytest.approx(-way * walk)
    assert against.step_time < along.step_time == on_belt(0.0).step_time


def test_a_lying_shell_is_carried_and_a_kicked_one_isnt():
    assert across(on_belt(-BELT, state="shell")) == pytest.approx(-BELT)
    assert across(on_belt(0.0, state="shell")) == 0
    for d in (-1, 1):
        assert across(on_belt(-BELT, d, state="slide")) == pytest.approx(d * TUNE.SHELL_SPEED)


def test_a_heap_of_bones_is_carried_no_further_than_him():
    heap = on_belt(-BELT, state="crumble", frames=BONES, behavior="bones", hero_x=0.0)
    across(heap, 2)
    assert 16 <= heap.x - heap.hero_x <= 20


def test_he_comes_down_off_a_shell_on_the_side_its_carried_from():
    random.seed(1)
    for belt, side in ((-BELT, 1), (BELT, -1)):
        shell = on_belt(belt, state="shell")
        hero = SimpleNamespace(away=None, ground_x=shell.x - side * 20)
        shell._bounce_off(hero)
        assert (hero.away - shell.x) * side > 0
