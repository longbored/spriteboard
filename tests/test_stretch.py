"""A Stretch: up out of the floor, at him, under, and up again."""

import random
from types import SimpleNamespace

import pytest
from blank import block

from spriteboard.mario.common import art_height
from spriteboard.mario.enemies import make_enemy
from spriteboard.mario.enemies.stretch import PARTS, Stretch
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.scene import W
from spriteboard.sheets import Look

DT = 0.05
TUNE = tuning("SMB3")
FRAMES = {"walk": [block() for _ in range(4)], "_spec": {}}


def stretch(x=0.0, d=1, hero_x=40.0):
    e = make_enemy("s", FRAMES, True, x, d, "stretch", tune=TUNE)
    e.hero_x = hero_x
    return e


@pytest.mark.parametrize("hero_x", range(0, W - 15, 4))
def test_it_comes_up_again_and_again_clear_of_him_and_towards_him(hero_x):
    e, parts = stretch(hero_x=float(hero_x)), []
    for _ in range(round(40 / DT)):
        was = e.state
        e.update(DT)
        if e.state != was:
            parts.append(e.state)
            if e.state == "rise":
                assert min(abs(e.x - hero_x), 99) >= 16 + e.setting("clear") - 1
                assert (hero_x - e.x) * e.dir > 0
        if e.gone:
            break
    assert parts == [*(["glide", "sink", "under", "rise"] * 3)[:-1], "away"]


def test_nothing_of_it_shows_or_hurts_under_the_floor():
    e = stretch()
    e.state = "under"
    assert e.body() is None and e.threats()[0].box(0) is None


def test_it_foresees_where_itll_be():
    e = stretch()
    for n in range(1, round((PARTS["rise"] + PARTS["glide"]) / DT)):
        e.update(DT)
        assert stretch().threats()[0].box(n * DT)[0] == pytest.approx(e.x, abs=1.5)


def test_it_never_touches_him():
    look = Look(stand=block(), walk=[block()], duck=block(12), jump=block())
    for seed in range(30):
        random.seed(seed)
        hero = Hero(look, 0, 48, tune=TUNE)
        hero.settle()
        hero.x = random.uniform(0, 48)
        e = stretch(0.0 if hero.x > 30 else 48.0, 1 if hero.x > 30 else -1)
        while not e.gone:
            e.hero_x, e.hero_lift = hero.x, hero.lift
            e.update(DT)
            hero.update(DT, e, False)
            if e.body() and hero.lift < art_height(block()) - 4:
                assert abs(hero.x - e.x) > 11, (seed, hero.state, e.state)


def test_it_wants_a_floor_right_across_that_doesnt_move():
    def here(ground=(-float("inf"), float("inf")), belt=0):
        return Stretch.available(SimpleNamespace(stage=SimpleNamespace(ground=ground, belt=belt)))

    assert here() and not here(belt=-1) and not here(ground=(8, float("inf")))


def test_its_foot_is_in_the_floor():
    assert stretch().lift == -4  # its outline meets the floor's line, a row under the floor's top
