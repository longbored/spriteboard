"""Who the director sends in, and when. No pictures: what's sent in here has only a size."""

import random
from collections import Counter
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario.director import SYNC_QUIET, Director
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.mario.stage import Level, Stage
from spriteboard.mario.theme import EnemyKind
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

NOON = datetime(2026, 1, 1, 12, 0)


SIZE = Sprite(Image.new("RGBA", (16, 16), "white"))


def hero(game, spins=True):
    """A hero standing still."""
    look = Look(stand=SIZE, walk=[SIZE], spin=[SIZE] if spins else [])
    one = Hero(look, 0, 48, tune=tuning(game))
    one.x, one.state, one.timer = 24.0, "idle", 2.0
    return one


def kind(behavior="walk", **spec):
    return EnemyKind({"walk": [SIZE, SIZE], "_spec": spec}, {}, True, behavior)


GOOMBA, SPINY = kind(), kind(spiky=True)


@pytest.fixture
def board():
    """board(mix, kinds, ...): a scene with a director, as MarioScene has them."""
    random.seed(1)

    def make(mix, kinds, stars=None, oneup=None, one_of=(), game="SMW", **facts):
        stage = Stage("a level", 0, 0, 0, 48, image=None, sky=(0, 0, 0), enemies=mix, **facts)
        scene = SimpleNamespace(
            theme=SimpleNamespace(
                enemy_kinds=kinds, enemy_every=[15, 45], stars=stars or {}, puffs={}
            ),
            level=Level("a level", game=game, sheet="", stages=[stage], one_of=list(one_of)),
            stage=stage,
            tune=tuning(game),
            hero=hero(game),
            enemy=None,
            walking_off=[],
            oneup=oneup,
            underwater=stage.underwater,
            enemies_wet=stage.underwater,
            to_change=60.0,
            auto=True,
        )
        scene.director = Director(scene)
        scene.director.start_stage()
        return scene

    return make


def sent(scene, times=200):
    """What comes, over this many."""
    came = Counter()
    for _ in range(times):
        scene.enemy = None
        scene.director.send()
        came[scene.enemy and scene.enemy.kind] += 1
    return came


def test_the_mix_says_how_often(board):
    came = sent(board({"a": 9, "b": 1}, {"a": GOOMBA, "b": GOOMBA}))
    assert set(came) == {"a", "b"} and came["a"] > 5 * came["b"]


def test_groups_that_never_meet(board):
    kinds = dict.fromkeys("abcd", GOOMBA)
    for _ in range(20):
        scene = board(dict.fromkeys("abcd", 1), kinds, one_of=[["a", "b"], ["c"]])
        assert set(scene.director.weights) in ({"a", "b", "d"}, {"c", "d"})


def test_nobody_to_send_is_no_crash(board):
    scene = board({}, {})
    assert sent(scene, 3) == {None: 3}
    assert scene.director.timer == 1.0, "asked again in a second, not every frame"


def test_it_comes_when_the_time_is_up(board):
    scene = board({"a": 1}, {"a": GOOMBA})
    scene.director.timer = 1.0
    scene.director.count_down(0.6)
    assert scene.enemy is None
    scene.director.count_down(0.6)
    assert scene.enemy.kind == "a"


def test_one_that_waits_for_him_to_stand_still(board):
    scene = board({}, {})
    scene.director.hold("a")
    assert scene.director.pending == "a" and scene.hero.state == "idle"
    scene.director.step_aside("a", 40.0)
    assert scene.director.pending == "a" and scene.hero.shift_to == 40.0


def test_the_star_comes_once_a_scene_with_time_for_it(board):
    star = {"SMW": {"frames": GOOMBA.frames, "chance": 1.0}}
    scene = board({"a": 1}, {"a": GOOMBA}, stars=star)
    scene.to_change = SYNC_QUIET + 5
    assert sent(scene, 5) == {"a": 5}, "too near the minute"
    scene.to_change = 59.0
    assert sent(scene, 5) == {"star": 1, "a": 4}


def test_no_oneup_in_water_it_has_no_colors_for(board):
    oneup = {"frames": GOOMBA.frames, "chance": 1.0, "looks": {}}
    assert sent(board({"a": 1}, {"a": GOOMBA}, oneup=oneup), 5) == {"oneup": 5}
    wet = board({"a": 1}, {"a": GOOMBA}, oneup=oneup, underwater=True)
    assert sent(wet, 5) == {"a": 5}
    oneup["looks"] = {"underwater": {}}
    assert sent(wet, 5) == {"oneup": 5}


def send_for(scene, change):
    """Ask each frame up to this minute change; when it was sent, s before it."""
    now = change - timedelta(seconds=SYNC_QUIET)
    while now < change and scene.director.synced != change:
        scene.director.send_for_minute(now, change)
        now += timedelta(seconds=1 / 60)
    return (change - now).total_seconds()


def test_the_minute_gets_something_to_land_on_in_time(board):
    scene = board({"a": 1}, {"a": GOOMBA})
    change = NOON + timedelta(minutes=5)
    before = send_for(scene, change)
    assert scene.enemy.kind == "a" and 0 < before < SYNC_QUIET
    assert 0 < (scene.enemy.sync_at - change).total_seconds() < 0.5


def test_a_spiny_for_the_minute_only_if_it_must_and_he_can(board):
    kinds = {"spiny": SPINY, "a": GOOMBA}
    change = NOON + timedelta(minutes=5)
    for _ in range(20):
        scene = board({"spiny": 50, "a": 1}, kinds)
        send_for(scene, change)
        assert scene.enemy.kind == "a"
    alone = board({"spiny": 1}, kinds)
    alone.hero.x = -4.0  # (at the edge, where he goes first to make room for it)
    send_for(alone, change)
    assert alone.enemy.kind == "spiny"
    alone = board({"spiny": 1}, kinds)
    alone.hero = hero("SMW", spins=False)
    alone.hero.x = -4.0
    send_for(alone, change)
    assert alone.enemy is None and alone.director.synced == change, "the clock catches up late"


def test_the_hour_gets_a_oneup(board):
    oneup = {"frames": GOOMBA.frames, "chance": 0.0, "looks": {}}
    scene = board({"a": 1}, {"a": GOOMBA}, oneup=oneup)
    before = send_for(scene, NOON)
    assert scene.enemy.kind == "oneup" and 0 < before < SYNC_QUIET
    assert scene.enemy.sync_at > NOON
