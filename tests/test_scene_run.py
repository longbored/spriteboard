"""The board as it runs: the minute, what a stomp does to the clock, and moving on. Its scenes
here are two bare floors, and who's in them is a plain block, only for its size."""

import random
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario import scene as scenes
from spriteboard.mario.enemies.items import OneUp, Star
from spriteboard.mario.stage import Level, Stage
from spriteboard.mario.theme import EnemyKind
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05
NOON = datetime(2026, 1, 1, 12, 0)


def block(h=16):
    return Sprite(Image.new("RGBA", (16, h), "white"))


WALKER = EnemyKind(
    {"walk": [block(), block()], "squished": block(8), "_spec": {}}, {}, True, "walk"
)


@pytest.fixture
def board(monkeypatch):
    """board(mix): a MarioScene of two scenes with this mix, him standing in the first."""
    random.seed(4)

    def make(mix=None, **facts):
        stages = [
            Stage("a level", i, 0, 0, 48, image=None, sky=(0, 0, 0), enemies=mix or {}, **facts)
            for i in range(2)
        ]
        look = Look(stand=block(), walk=[block()], spin=[block()])
        theme = SimpleNamespace(
            levels=[Level("a level", game="SMW", sheet="", stages=stages, one_of=[])],
            piece_seconds=180,
            shuffle=False,
            cast_weights=[1],
            cast_of=lambda game: [look],
            oneup_for=lambda game, where: {"label": block(8), "looks": {}, "chance": 0},
            bubble=lambda game: None,
            enemy_kinds={"a": WALKER},
            enemy_every=[15, 45],
            stars={},
            puffs={},
        )
        monkeypatch.setattr(scenes, "Theme", lambda *a, **k: theme)
        board = scenes.MarioScene([])
        board.hero.x, board.hero.state, board.hero.timer = 24.0, "idle", 2.0
        return board

    return make


def run(board, start, seconds):
    """A frame at a time from `start`: the time, each frame."""
    for n in range(1, round(seconds / DT) + 1):
        now = start + timedelta(seconds=n * DT)
        board._update_cast(DT, now)
        yield now


def put(board, x=40, of=None, **facts):
    """This enemy, on the floor at x."""
    enemy = (of or WALKER.cls)("a", WALKER.frames, True, x, -1)
    vars(enemy).update(facts)
    board.enemy = enemy
    return enemy


# --- the minute ---


def test_he_stomps_one_as_the_minute_changes(board):
    board = board({"a": 1})
    was, turned = None, []
    for now in run(board, NOON + timedelta(seconds=5), 5 * 60):
        if was is not None and board.shown.minute != was:
            turned.append(now.second + now.microsecond / 1e6)
        was = board.shown.minute
    assert len(turned) == 5
    assert all(s < 0.5 for s in turned)  # (by a stomp: SYNC_LATE is when it would catch up)


def test_with_nobody_to_stomp_the_clock_catches_up(board):
    board = board()
    for now in run(board, NOON + timedelta(seconds=50), 20):
        late = now.minute == 1 and now.second >= scenes.SYNC_LATE
        assert board.shown.minute == (1 if late else 0)


def test_he_stands_and_waits_for_the_minutes_enemy(board):
    board = board({"a": 1})
    for _ in run(board, NOON + timedelta(seconds=58), 1):
        assert board.hero.hold
    board.auto = False
    next(run(board, NOON + timedelta(seconds=58), 1))
    assert not board.hero.hold


# --- what he did ---


def test_a_stomp_brings_the_clock_up_out_of_it_once(board):
    board = board()
    enemy = put(board)
    board._act_on("stomp", NOON)
    assert (enemy.hit, enemy.popped, board.shown) == (True, True, NOON)
    assert board.clock_pos
    put(board, hit=True)  # (a Rex, stomped again)
    board._act_on("stomp", NOON + timedelta(minutes=1))
    assert board.shown == NOON


@pytest.mark.parametrize(
    ("says", "popped", "stays"), [("after", False, True), ("walks_off", True, False)]
)
def test_what_it_says_of_the_clock(board, says, popped, stays):
    board = board()
    enemy = put(board, stomped_by=lambda hero: says)
    board._act_on("stomp", NOON)
    assert bool(board.clock_pos) == popped
    assert enemy.clock_after == (says == "after")
    assert (board.enemy is enemy) == stays
    assert (enemy in board.walking_off) == (not stays)


@pytest.mark.parametrize("to_change", [58, 40, 22, 10])
def test_the_star_is_over_before_the_minutes_enemy_comes(board, to_change):
    board = board()
    put(board, of=Star)
    board.to_change = to_change
    board._act_on("star", NOON)
    assert board.enemy is None
    over = to_change - board.hero.star
    assert board.hero.star == 3 or over > scenes.SYNC_QUIET  # (3 s of it at least)


@pytest.mark.parametrize("walking_off", [False, True])
def test_run_into_with_the_star(board, walking_off):
    board = board()
    prey = put(board)
    if walking_off:
        board.walking_off, board.enemy = [prey], None
    board.hero.responses.prey = prey
    board._act_on("starkill", NOON)
    assert prey.hit
    assert bool(board.clock_pos) == (not walking_off)


@pytest.mark.parametrize("on_the_hour", [False, True])
def test_he_gets_the_1up(board, on_the_hour):
    board = board()
    put(board, x=27, of=OneUp, sync_at=NOON if on_the_hour else None)
    next(run(board, NOON, 1))
    assert board.enemy is None
    assert len(board.popups) == 1
    assert bool(board.clock_pos) == on_the_hour
    for _ in run(board, NOON, 1.1):
        pass
    assert board.popups == []


# --- who comes in, and moving on ---


def test_one_thats_done_with_walks_off_and_goes(board):
    board = board()
    enemy = put(board, x=50, hit=True)
    board._let_walk_off()
    assert (board.enemy, board.walking_off) == (None, [enemy])
    enemy.dir = 1
    for _ in run(board, NOON, 10):
        pass
    assert board.walking_off == []


def test_the_one_waiting_for_him_comes_when_hes_still(board):
    board = board({"a": 1})
    board.director.pending = "a"
    board.hero.state = "walk"
    board._bring_one_in(DT, NOON, NOON, False, False)
    assert board.enemy is None
    board.hero.state = "idle"
    board._bring_one_in(DT, NOON, NOON, False, False)
    assert board.enemy.kind == "a"


def test_nobody_comes_while_a_donut_lift_is_out(board):
    board = board({"a": 1}, donuts=[(24, 40, 25)])
    board.director.pending = "a"
    board.hero.donuts.lifts[0].gone = 0.0
    board._bring_one_in(DT, NOON, NOON, False, False)
    assert board.enemy is None


@pytest.mark.parametrize(("second", "leaves"), [(5, True), (40, False)])
def test_he_moves_on_only_well_before_the_minute(board, second, leaves):
    board = board()
    board.on_piece = 1000.0
    hero, came_back = board.hero, False
    for _ in run(board, NOON + timedelta(seconds=second), 10):
        came_back |= board.hero is not hero
    assert came_back == leaves
    assert board.stage_i == (1 if leaves else 0)


def test_through_a_door_the_screen_goes_dark_and_comes_back(board):
    board = board()
    hero = board.hero
    hero.state = "door"
    seen = []
    for _ in run(board, NOON, 5):
        seen.append(board.fade)
    assert max(seen) >= 1
    assert seen[-1] == 0
    assert board.hero is not hero
