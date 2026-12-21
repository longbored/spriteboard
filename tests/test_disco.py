"""A yellow Koopa back in its shell (SMW): a flashing shell that chases him, which a stomp only
bounces him off."""

import random

import pytest
from blank import block

from spriteboard.mario.enemies.shells import DISCO_TOP, DISCO_TURN, Koopa
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.sheets import Look

SMW = tuning("SMW")
DT = 1 / 30


def disco(x, direction, **spec):
    frames = {k: [block()] for k in ("walk", "spin", "naked_walk", "naked_slide")}
    e = Koopa(
        "a", frames | {"shell": block(), "_spec": {"disco": True} | spec}, False, x, 1, tune=SMW
    )
    e.state, e.dir, e.reentered = "disco", direction, True
    return e


def test_a_yellow_koopa_back_in_makes_it_flash():
    e = disco(30.0, 1)
    e.state, e.reentered, e.hero_x = "shell", False, 10.0
    e.naked = {"x": 30.0, "dir": 1, "state": "hop_in", "t": 99.0, "from": 30.0, "lift": 0.0}
    e.update(DT)
    assert e.state == "disco" and e.naked is None and e.dir == -1


def test_it_turns_back_for_him_and_speeds_up():
    e = disco(40.0, 1)
    e.hero_x = 10.0
    for _ in range(round(DISCO_TURN / DT) - 2):
        e.update(DT)
    assert e.v == pytest.approx(DISCO_TOP)  # (up to its top speed by then)
    for _ in range(4):
        e.update(DT)
    assert e.dir == -1 and e.v < DISCO_TOP  # every 32 frames it faces him


def bounced_off(e):
    hero = Hero(Look(stand=block(), walk=[block()], jump=block()), 0, 48, tune=SMW)
    hero.x = e.x
    assert e.stomped_by(hero) == "now"
    assert e.state == "disco" and e.bounced == 1
    return hero


def test_a_stomp_only_bounces_him_off_it():
    e = disco(30.0, 1)
    e.disco_v = DISCO_TOP  # speeding on, its next turn a while off
    hero = bounced_off(e)
    assert hero.away < e.x and not hero.rebound  # he comes down behind it


def test_if_it_would_be_back_at_him_he_bounces_on_it_again():
    e = disco(30.0, 1)
    e.disco_v, e.disco_t = DISCO_TOP, DISCO_TURN - 0.01  # about to turn back
    hero = bounced_off(e)
    assert hero.away is None and hero.rebound and e.rebound_on


def test_he_bounces_off_it_twice_then_runs_from_it():
    random.seed(1)
    e = disco(0.0, 1)
    hero = Hero(Look(stand=block(), walk=[block()], jump=block()), 0, 48, tune=SMW)
    hero.x, hero.state, hero.timer = 40.0, "idle", 100.0
    for _ in range(30 * 10):
        e.hero_x = hero.x
        e.update(DT)
        event = hero.update(DT, e, False)
        if event == "stomp":
            e.stomped_by(hero)
        # never into his side: only under him when he's up over it
        if abs(e.x - hero.x) < 14:
            assert hero.lift >= e.height - 2 or hero.state == "bounce"
        if hero.state == "exit":
            break
    assert hero.state == "exit" and e.bounced == e.setting("disco_bounces") == 2
    assert e.state == "disco"
    assert hero.exit_dir == (1 if hero.x > e.x else -1)  # away from it


def test_the_star_knocks_it_out_as_a_shell():
    e = disco(30.0, 1)
    e.star_hit(1)
    assert e.state == "fall" and e.frame is e.frames["shell"]
