"""A Dino-Torch: walking or breathing fire the whole time, till he stomps it."""

import random

from blank import block

from spriteboard.mario.enemies import make_enemy
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.scene import W
from spriteboard.sheets import Look

DT = 0.05
TUNE = tuning("SMW")
FLAMES = [block() for _ in range(4)]
FRAMES = {
    "walk": [block(), block()],
    "squished": block(8),
    "fire_breathe_side": block(),
    "fire_breathe_up": block(),
    "fire_side_a": FLAMES,
    "fire_up_a": FLAMES,
    "_spec": {},
}


def meet(seed, way):
    """(the Torch, him): it's walking on from the left, and he's over to the right."""
    random.seed(seed)
    look = Look(stand=block(), walk=[block()], duck=block(12), jump=block())
    hero = Hero(look, 0, W - 16, tune=TUNE)
    hero.settle()
    hero.x = W - 16.0
    e = make_enemy("t", FRAMES, False, -16.0, 1, "dinotorch", tune=TUNE)
    e.hero, e.way = hero, way
    return e, hero


def test_its_never_idle_and_never_walks_off():
    for seed in range(20):
        e, hero = meet(seed, ("side", "up")[seed % 2])
        breaths = 0
        for _ in range(round(30 / DT)):
            was, x = e.state, e.x
            e.hero_x, e.hero_lift = hero.x, hero.lift
            e.update(DT)
            hero.update(DT, e, False)
            if e.state == "walk":
                break  # coming at him, to be stomped
            breaths += e.state == "breathe" != was
            assert was == "breathe" or e.state == "breathe" or e.x != x, (seed, e.state)
            assert not e.gone
        assert e.state == "walk" and breaths >= 1, (seed, e.state)


def test_it_comes_at_him_rather_than_wait_for_a_way_out():
    e, _ = meet(0, "up")
    e.can_throw = lambda m: False
    for _ in range(round(15 / DT)):
        x = e.x
        e.hero_x = e.hero.x
        e.update(DT)
        assert e.x != x
        if e.state == "walk":
            return
    raise AssertionError("it never came at him")
