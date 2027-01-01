"""What he does about an enemy: the usual ways, and the ones that seldom come up on the board.
His frames and theirs are plain blocks, only for their size."""

import ast
import random
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario import enemies, responses
from spriteboard.mario.bass_jump import BassJump
from spriteboard.mario.dodge import Missile
from spriteboard.mario.enemies.base import Enemy
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.mario.responses import Responses
from spriteboard.mario.riding import Ride
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05


def block(h=16):
    return Sprite(Image.new("RGBA", (16, h), "white"))


def standing(x=20.0, game="SMW"):
    """Him standing at x, with every frame he'd need."""
    look = Look(stand=block(), walk=[block()], spin=[block()], duck=block(8), look_up=block())
    hero = Hero(look, 0, 48, tune=tuning(game))
    hero.x, hero.state, hero.timer = float(x), "idle", 100.0
    hero.notes = []
    return hero


def walker(x, direction=-1, of=Enemy, **facts):
    enemy = of("a", {"walk": [block(), block()], "_spec": {}}, True, x, direction)
    vars(enemy).update(facts)
    return enemy


def play(hero, enemy, seconds=10):
    """Both, a frame at a time, till he does something to it: what, and whether he was ever into
    it before that."""
    touched = False
    for _ in range(round(seconds / DT)):
        enemy.update(DT)
        event = hero.update(DT, enemy, False)
        if event:
            return event, touched
        touched |= hero.lift < enemy.height - 5 and abs(hero.x - enemy.x) < 12
    return None, touched


@pytest.fixture(autouse=True)
def seeded():
    random.seed(5)


def names_in(value):
    """What `return value` may give back: either side of an if, where it's one."""
    if isinstance(value, ast.IfExp):
        yield from names_in(value.body)
        yield from names_in(value.orelse)
    elif isinstance(value, ast.Constant) and isinstance(value.value, str):
        yield value.value


def answers():
    """Every name an enemy's `response` gives back."""
    for file in Path(enemies.__file__).parent.glob("*.py"):
        for method in ast.walk(ast.parse(file.read_text())):
            if isinstance(method, ast.FunctionDef) and method.name == "response":
                for back in ast.walk(method):
                    if isinstance(back, ast.Return):
                        yield from names_in(back.value)


def test_he_has_a_way_for_every_answer():
    names = set(answers())
    assert {"go_for", "kick_shell", "dodge"} <= names
    assert not [n for n in names if not callable(getattr(Responses, n, None))]


def test_every_way_worded_for_the_replay_is_one():
    assert not [w for w in responses.WAYS if w != "minute" and not hasattr(Responses, w)]


@pytest.mark.parametrize("game", ["SMB1", "SMB3", "SMW"])
@pytest.mark.parametrize(("x", "direction"), [(64, -1), (-16, 1)])
def test_he_goes_for_a_walker_and_stomps_it(game, x, direction):
    hero = standing(24, game)
    assert play(hero, walker(x, direction)) == ("stomp", False)
    assert hero.state == "bounce"


def test_timed_to_the_minute_he_waits():
    hero, enemy = standing(), walker(60, sync_at=object())
    hero.responses.act(DT, enemy, False)
    assert (hero.state, hero.x, hero.dir) == ("watch", 20, 1)
    enemy.late = True
    hero.responses.act(DT, enemy, False)
    assert hero.state == "hunt"
    assert hero.x > 20


def test_he_says_which_way_once():
    hero, enemy = standing(), walker(44)
    for _ in range(3):
        hero.responses.act(DT, enemy, False)
    assert [n["text"] for n in hero.notes] == [responses.WAYS["go_for"]]


@pytest.mark.parametrize(("gap", "state"), [(5, "hunt"), (25, "watch")])
def test_a_shot_still_in_the_air_he_waits_or_backs_off(gap, state):
    hero = standing()
    enemy = walker(20 + 16 + gap, shots=[[50.0, 10, -1, 0.0]])
    hero.responses.go_for(DT, enemy)
    assert hero.state == state
    assert (hero.x < 20) == (state == "hunt")


def thrown(x, lift, vx, seconds=2):
    return Missile([(x + vx * f / 60, lift) for f in range(round(60 * seconds))], 8, 8, "bone")


def test_ducking_is_what_keeps_him_clear():
    hero = standing()
    # (over his head ducked, not standing; a wall of them, that no hop or step clears)
    threats = [thrown(30, lift, -40) for lift in range(9, 60, 8)]
    thrower = SimpleNamespace(
        x=50, frame=block(), threats=lambda: threats, keep_away=10, on_screen=True, shots=[],
        state="walk", hops_over=False, ducked_under=False,
    )  # fmt: skip
    hero.responses.dodge(DT, thrower)
    assert hero.state == "watch"
    assert hero.responses.ducks_under(thrower)
    assert not hero.responses.ducks_under(thrower)  # (only while he says so)


@pytest.mark.parametrize(
    "lobs, low_shot, comes", ((True, False, True), (False, False, False), (True, True, False))
)
def test_he_comes_in_under_a_hammer_bros_lob_unless_something_is_in_the_way(lobs, low_shot, comes):
    hero = standing()
    threats = [thrown(38, 0, 0)] if low_shot else []
    bro = SimpleNamespace(
        x=62, frame=block(), threats=lambda: threats, keep_away=10, on_screen=True, come_under=lobs
    )
    for _ in range(round(2 / DT)):
        hero.responses.dodge(DT, bro)
    gap = 62 - (hero.x + 16)
    assert gap >= 10
    assert (gap <= 14) == comes


def test_with_the_star_he_runs_into_it_once_its_there():
    hero, enemy = standing(), walker(22)
    hero.star = 5.0
    there = SimpleNamespace(
        x=22, frame=block(), star_touchable=False, star_prey=lambda current=True: True
    )
    assert hero.responses.run_into(DT, there) is None
    assert hero.state == "watch"
    assert hero.responses.run_into(DT, enemy) == "starkill"
    assert hero.responses.prey is enemy


def passing_over(lift):
    """One flying by from the right, `lift` px up, the way a Cheep or Boo passes (a path)."""
    e = walker(70.0)
    e.follow(lambda t: (70.0 - 40 * t, lift), 3.0)
    return e


@pytest.mark.parametrize("lift", (0, 12, 24))
def test_with_the_star_he_meets_one_passing_by_in_the_air(lift):
    hero, e = standing(), passing_over(lift)
    hero.star = 5.0
    for _ in range(round(3 / DT)):
        e.hero_x = hero.x
        e.update(DT)
        if hero.update(DT, e, False) == "starkill":
            assert hero.responses.prey is e
            return
    raise AssertionError(f"never got it, {lift} px up")


def test_with_the_star_he_lets_be_what_it_cant_hurt():
    hero, e = standing(), passing_over(12)
    e.spec["star_proof"] = True
    hero.star = 5.0
    assert not e.star_target()
    for _ in range(round(3 / DT)):
        e.update(DT)
        assert hero.update(DT, e, False) != "starkill"


def beetle(**facts):
    one = {"x": 18.0, "lift": -8, "height": 14, "dir": 1, "state": "path", "carries": True}
    one |= {"LANDED": "Lands on it", "carries_off": False, "walked_over": False}
    one |= {"frame": block(14), "gone": False, "mount": lambda: None, "release": lambda: None}
    return SimpleNamespace(**(one | facts))


def ride_down(hero):
    for _ in range(100):
        hero.update(DT, None, False)
        if hero.state == "idle":
            return
    raise AssertionError("never down")


def test_he_is_carried_on_a_beetles_back():
    hero, under = standing(), beetle()
    hero.ride = Ride(hero, under)
    under.x, under.lift = 25.0, -10
    hero.ride.carry(under)
    assert (hero.state, hero.x, hero.lift) == ("ride", 27, 4)


def test_its_gone_from_under_him_and_he_comes_down():
    hero = standing()
    hero.ride = Ride(hero, beetle())
    hero.ride.carry(None)
    assert hero.state == "unride"
    ride_down(hero)
    assert hero.lift == 0


@pytest.mark.parametrize("may_leave", [True, False])
def test_at_the_side_he_hops_off_or_rides_on(may_leave):
    hero, under = standing(), beetle()
    hero.ride = Ride(hero, under)
    hero.ride_off = may_leave
    under.x = 50.0
    hero.ride.carry(under)
    assert hero.state == ("ride" if may_leave else "unride")
    under.x = 70.0
    if may_leave:
        hero.ride.carry(under)
    assert hero.offstage == may_leave


class Leap(Missile):
    """A Boss Bass's way: up out of the water and down again, from x, at vx px/s."""

    def __init__(self, x, vx=0, top=20, seconds=1.2):
        n = round(60 * seconds)
        path = [(x + vx * f / 60, top * 4 * (f / n) * (1 - f / n) - 10) for f in range(n)]
        super().__init__(path, 16, 16, "bass")


def test_he_comes_down_on_a_leaping_basss_head():
    hero, leap = standing(20), Leap(48, -20)
    jump = BassJump.find(hero, leap)
    jump.start(hero)
    fish = SimpleNamespace(
        x=0, height=16, frame=block(), state="leap", leaping=True, threats=lambda: [leap]
    )
    for _ in range(round(jump.land / DT) + 2):
        leap.age += DT
        fish.x, fish.lift = leap.at()
        if jump.update(hero, DT, fish):
            assert (hero.state, hero.bass_jump) == ("bounce", None)
            assert leap.age == pytest.approx(jump.land, abs=2 * DT)
            return
    raise AssertionError("missed it")


def test_a_bass_too_far_off_is_no_jump():
    assert BassJump.find(standing(0), Leap(60)) is None


def test_its_gone_mid_jump_and_he_comes_down():
    hero = standing()
    BassJump(24, 0.5).start(hero)
    for _ in range(60):
        hero.update(DT, None, False)
        if hero.state != "jump":
            break
    assert (hero.state, hero.lift, hero.bass_jump) == ("idle", 0, None)
