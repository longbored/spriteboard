"""A frame of him in each state he's not free to act in: that it goes as it should and ends with
him on the floor. His frames are blank blocks, only for their size."""

import random
from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario.games import tuning
from spriteboard.mario.hero import ON_FOOT, Hero
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05


def block(h=16):
    return Sprite(Image.new("RGBA", (16, h), "white"))


def him(state, game="SMW", **facts):
    look = Look(stand=block(), walk=[block()], spin=[block()], swim=[block()])
    hero = Hero(look, 0, 48, tune=tuning(game))
    vars(hero).update({"x": 20.0, "state": state, "timer": 100.0} | facts)
    return hero


def play(hero, enemy=None, seconds=5):
    """Till he's standing: (what he did, how high he got)."""
    did, top = [], hero.lift
    for _ in range(round(seconds / DT)):
        event = hero.update(DT, enemy, False)
        did += [event] if event else []
        top = max(top, hero.lift)
        if hero.state == "idle":
            assert hero.lift == 0
            return did, top
    raise AssertionError(f"still in {hero.state}")


def squashed(x, height=8, **facts):
    base = {
        "carried": 0.0,
        "state": "squish",
        "on_screen": True,
        "v": 0.0,
        "dir": 1,
        "lift": 0,
        "shots": [],
    }
    base |= {"heap": False, "rebound_on": False, "falling": None, "steer_onto": False}
    return SimpleNamespace(x=x, height=height, frame=block(height), **(base | facts))


@pytest.fixture(autouse=True)
def seeded():
    random.seed(2)


def test_every_state_has_something_he_does():
    """The states named in the code, all of them."""
    doing = set(Hero._DOING) | set(ON_FOOT)
    assert {"enter", "exit", "to_exit", "pipe", "door", "shift", "ride", "unride"} <= doing
    assert all(s in doing for s in ("jump", "bounce", "bump", "sink"))
    assert not set(Hero._DOING) & set(ON_FOOT)


def test_he_walks_on_to_his_spot():
    hero = him("enter", x=-16.0, enter_to=15.0)
    play(hero)
    assert hero.x == pytest.approx(15, abs=1)


@pytest.mark.parametrize("way", [1, -1])
def test_he_runs_off_the_side_he_picked(way):
    hero = him("exit", exit_dir=way)
    for _ in range(100):
        hero.update(DT, None, False)
        if hero.offstage:
            break
    assert hero.offstage
    assert (hero.x > 60) == (way > 0)


def test_he_wont_run_into_what_hes_done_with():
    ahead = SimpleNamespace(x=40, frame=block())
    hero = him("exit", exit_dir=1, others=[ahead])
    for _ in range(40):
        hero.update(DT, None, False)
    assert hero.x + 16 <= 40


@pytest.mark.parametrize("to", [4, 20, 33])
def test_he_steps_over_to_make_room(to):
    hero = him("idle")
    hero.step_to(to)
    play(hero)
    assert hero.x == to


def test_he_only_steps_as_far_as_he_can_stand():
    hero = him("idle")
    hero.step_to(hero.stand_max + 20)
    play(hero)
    assert hero.state == "idle"
    assert hero.x == hero.stand_max


def test_he_stands_just_past_his_clear_walk():
    hero = him("idle")
    hero.hi = 36
    hero.floor_end = 48
    assert hero.stand_max == 40
    hero.floor_end = None
    assert hero.stand_max == 40


def test_a_bump_is_a_little_hop():
    hero = him("bump")
    assert play(hero)[1] == pytest.approx(hero.tune.BUMP_HEIGHT, abs=1)
    assert hero.x == 20


def test_straight_up_off_it_and_down():
    hero = him("bounce", lift=8, jump_h=8)
    did, top = play(hero, squashed(20))
    assert (did, top > 8) == ([], True)
    assert hero.x == pytest.approx(20, abs=6)


@pytest.mark.parametrize("to", [2, 44])
def test_clear_of_it_where_hes_to_get_to(to):
    hero = him("bounce", lift=16, jump_h=16, away=to)
    play(hero, squashed(20))
    assert hero.x == pytest.approx(to, abs=1)
    assert (hero.away, hero.away_time) == (None, None)


@pytest.mark.parametrize(("x", "side"), [(6, 1), (40, -1)])
def test_off_a_heap_of_bones_to_the_roomier_side(x, side):
    hero = him("bounce", x=float(x), lift=8, jump_h=8)
    play(hero, squashed(x, heap=True, state="heap"))
    assert (hero.x - x) * side >= 16


def test_off_a_rex_he_comes_straight_back_down_on_it():
    hero = him("bounce", lift=24, jump_h=24, rebound=True)
    did, _ = play(hero, squashed(26, height=16, rebound_on=True))
    assert did == ["stomp"]
    assert not hero.rebound


def test_a_spin_jump_drops_through():
    hero = him("bounce", lift=16, jump_h=16, spin_drop=True, spin=True)
    assert play(hero) == ([], 16)
    assert (hero.spin_drop, hero.spin) == (False, False)


def test_high_off_a_grinder():
    hero = him("bounce", lift=10, jump_h=10, high_bounce=True)
    _, top = play(hero)
    assert top == pytest.approx(10 + hero.tune.HIGH_BOUNCE[1], abs=2)
    assert not hero.high_bounce


@pytest.mark.parametrize("facts", [{}, {"spin_drop": True}, {"high_bounce": True}, {"away": 40}])
def test_in_a_wade_he_sinks_in_from_the_surface(facts):
    hero = him("bounce", "SMB3", lift=16, jump_h=16, water_top=24.0, **facts)
    seen = set()
    for _ in range(200):
        hero.update(DT, None, False)
        seen.add(hero.state)
        if hero.state == "idle":
            break
    assert seen == {"bounce", "sink", "idle"}
    assert not (hero.spin_drop or hero.high_bounce or hero.away)


def test_a_skid_holds_him_where_he_is():
    hero = him("walk", skid=0.2)
    hero.update(DT, None, False)
    assert (hero.x, hero.skid) == (20, pytest.approx(0.15))
    flier = squashed(50, state="fly", sync_at=None, response=lambda h: "watch")
    hero.update(DT, flier, False)
    assert (hero.skid, hero.state) == (0, "watch")  # (no time for one)


def test_what_he_jumped_at_is_gone_and_he_comes_down():
    hero = him("idle", dir=1)
    hero.jump_onto(16)
    did, top = play(hero)
    assert did == []
    assert top > 16
    assert 20 < hero.x < 48  # (on the way he was going)
