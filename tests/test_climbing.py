"""Him on a scene that's all net: which side he's on, his punch through it, and the swivel door.
No pictures: he and the Koopas are plain blocks, only for their sizes."""

import random
from datetime import datetime, timedelta

import pytest
from blank import NOTHING, WALKER, blank_theme, block

from spriteboard.mario import cast
from spriteboard.mario import scene as scenes
from spriteboard.mario.climbing import (
    DOOR_HALF,
    DOOR_OFF,
    DOOR_UNDER,
    PUNCH_ACROSS,
    PUNCH_UP,
    STOMP_ACROSS,
    STOMP_DOWN,
    FenceHero,
    NetHero,
)
from spriteboard.mario.enemies.passers import Climber
from spriteboard.mario.stage import FENCE_LOW, Stage
from spriteboard.mario.theme import EnemyKind, in_colors_of
from spriteboard.mario.touch import touching
from spriteboard.scene import GROUND_Y, H, W
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05
NOON = datetime(2026, 1, 1, 12, 0)
NET = [-40, 110, 60, 100]  # past every side of the panel
DOOR = (12, -12, [block(40)] * 9)
KOOPA = EnemyKind(
    {"walk": [block(32)] * 2, "behind": [block(32)] * 2, "_spec": {"speed": 14}}, {}, False, "climb"
)


@pytest.fixture
def board(monkeypatch):
    """board(doors): a MarioScene of two scenes that are all net, where net Koopas come."""
    random.seed(4)

    def make(doors=(DOOR,), nets=(NET,)):
        theme = blank_theme({"a": 1}, nets=list(nets), net_doors=list(doors))
        theme.enemy_kinds = {"a": KOOPA}
        sides = {"away": [block(20)] * 2, "towards": [block(20)] * 2}
        punches = {side: block(20) for side in sides}
        look = Look(stand=block(20), climb=sides, climb_punch=punches, climb_turn=[block(20)] * 5)
        theme.cast_of = lambda game: [look]
        monkeypatch.setattr(scenes, "Theme", lambda *a, **k: theme)
        return scenes.MarioScene([])

    return make


def run(board, start, seconds):
    for n in range(1, round(seconds / DT) + 1):
        now = start + timedelta(seconds=n * DT)
        cast.update(board, DT, now)
        yield now


def stand(hero, x, far_side=False):
    hero.x, hero.lift, hero.state, hero.timer, hero.far_side = x, 0.0, "idle", 9.0, far_side


def send_one(board, wanted):
    """One that comes as wanted(it): its side of the net, and what he'll do, are by chance."""
    for _ in range(200):
        board.enemy = None
        board.director.send("a")
        if wanted(board.enemy):
            return board.enemy
    raise AssertionError("none came like that")


def test_a_net_that_fills_the_scene_is_climbed():
    def climb(*net):
        return Stage("a", 100, 200, 0, 48, image=NOTHING, sky=(0, 0, 0), nets=[list(net)]).climb

    assert climb(90, 170, 240, 60) == (-10, 70, -16, 44)
    assert climb(101, 170, 240, 60) is None
    assert climb(90, 162, 240, 60) is None
    assert climb(90, 170, 230, 60) is None, "its bottom's in view"
    assert climb(90, 170, 240, 39) is None, "its top is"


def test_he_stays_on_the_net_in_view_till_he_climbs_off(board):
    board = board()
    board.piece_seconds = 60
    assert isinstance(board.hero, NetHero)
    hero, seen = board.hero, set()
    for _ in run(board, NOON, 600):
        if board.hero is not hero:
            break
        seen.add(hero.state)
        if hero.state not in ("enter", "exit"):
            assert 0 <= hero.x <= W - 16
            assert GROUND_Y - H <= hero.lift <= GROUND_Y - 20
    assert board.hero is not hero and {"enter", "idle", "walk", "exit"} <= seen


def test_the_minute_turns_over_on_a_punch_and_nothing_touches_him(board):
    board = board()
    board.piece_seconds = 10**9
    was, turned, swung = None, [], 0
    for now in run(board, NOON + timedelta(seconds=5), 10 * 60):
        if was is not None and board.shown.minute != was:
            turned.append(now.second + now.microsecond / 1e6)
        was = board.shown.minute
        swung += board.hero.state == "swing"
        assert not touching(board)
    assert len(turned) == 10 and all(s < 0.5 for s in turned)
    assert swung


@pytest.mark.parametrize("far_side", [False, True])
def test_a_punch_goes_through_to_the_other_side(board, far_side):
    board = board(doors=())
    board.auto = False
    stand(board.hero, 24.0, far_side)
    koopa = send_one(board, lambda e: e.behind != far_side)
    for _ in run(board, NOON, 8):
        if koopa.state == "fall":
            break
    hero, (lo, hi) = board.hero, PUNCH_ACROSS[board.hero.side]
    assert koopa.popped and board.clock_pos and hero.state == "punch"
    assert lo <= koopa.x - hero.x <= hi and PUNCH_UP[0] <= koopa.lift - hero.lift <= PUNCH_UP[1]
    assert koopa.vy > 0, "up, and away"


@pytest.mark.parametrize("far_side", [False, True])
def test_one_on_his_side_he_stomps(board, far_side):
    board = board(doors=())
    board.auto = False
    stand(board.hero, 24.0, far_side)
    koopa = send_one(board, lambda e: e.behind == far_side)
    for _ in run(board, NOON, 8):
        if koopa.state == "fall":
            break
        assert not touching(board)
    hero = board.hero
    assert koopa.popped and board.clock_pos and hero.state == "idle" and hero.far_side == far_side
    assert STOMP_DOWN[0] <= koopa.lift + koopa.height - hero.lift <= STOMP_DOWN[1]
    assert abs(koopa.x - hero.x) <= STOMP_ACROSS
    assert koopa.vy <= 0, "straight down"


def test_only_what_climbs_can_be_sent(board):
    board = board()
    board.theme.enemy_kinds["b"] = WALKER
    board.auto = False
    stand(board.hero, 24.0)
    board.director.send("b")
    assert isinstance(board.enemy, Climber)
    assert not board.director.oneup_here


@pytest.mark.parametrize("far_side", [False, True])
def test_one_on_his_side_sends_him_round_the_door(board, far_side):
    board = board()
    board.auto = False
    stand(board.hero, 32 - 8 - 8.0, far_side)
    koopa = send_one(board, lambda e: e.by_the_door)
    steps, xs = [], []
    for _ in run(board, NOON, 8):
        if board.hero.state == "swing":
            steps.append(board.hero.door_turn)
            xs.append(board.hero.mid)
        if koopa.state == "fall":
            break
    assert board.hero.far_side != far_side and koopa.popped
    top = steps.index(max(steps))
    assert max(steps) >= 7 and steps[:top] == sorted(steps[:top])
    assert steps[top:] == sorted(steps[top:], reverse=True)
    assert xs[0] < 32 < xs[-1] and xs[-1] - 32 == pytest.approx(8, abs=1.5)


def test_he_swings_a_door_only_from_by_its_middle(board):
    hero = board().hero
    for off in range(-24, 25):
        stand(hero, 32 + off - 8.0)
        assert hero.can_swing == (DOOR_OFF <= abs(off) <= DOOR_HALF)
    assert board(doors=[(44, -12, DOOR[2])]).hero.door is None, "half off the panel"
    assert board(doors=[(12, 20, DOOR[2])]).hero.door is None, "below it"


def test_he_goes_only_the_ways_the_net_does(board):
    assert set(board().hero.open_ways) == {"left", "right", "up", "down"}
    assert set(board(nets=[[0, W, H, H]]).hero.open_ways) == {"left", "right", "down"}


def test_a_swivel_doors_steps_take_the_scenes_colors():
    step, scene = block(8), block(32)
    step.image.paste((200, 0, 0, 255), (0, 0, 16, 8))
    scene.image.paste((200, 0, 90, 255), (0, 0, 16, 32))
    out = in_colors_of(scene.image, 0, -4, [step, Sprite(step.image.copy())])
    assert [s.image.getpixel((3, 3))[:3] for s in out] == [(200, 0, 90)] * 2


@pytest.mark.parametrize("far_side", [False, True])
@pytest.mark.parametrize("off", [-24, -13, -11, -3, 0, 3, 11, 13, 24])
def test_a_punch_by_the_doors_middle_swings_it_too(board, far_side, off):
    hero = board().hero
    stand(hero, 32 + off - 8.0, far_side)
    hero.lift = hero.door[1] - 11
    hero._punch(1)
    for _ in range(60):
        hero.update(DT, None, False)
        if hero.state == "idle":
            break
    swung = abs(off) < DOOR_HALF
    assert (hero.far_side != far_side) == swung
    assert hero.mid == pytest.approx(32 + (-off if swung else off), abs=0.1)


def test_a_punch_over_or_under_the_door_leaves_it(board):
    hero = board().hero
    stand(hero, 28.0)
    for under in range(-10, 40):
        hero.lift = hero.door[1] - under
        assert hero._door_here == (DOOR_UNDER[0] < under < DOOR_UNDER[1])


# --- a net behind a floor ---

FENCE = [-40, 110, GROUND_Y - 7, 100]  # its bottom 6 px over the floor


def test_a_net_behind_the_floor_is_got_on_where_it_goes_right_across():
    def fence(*net):
        return Stage("a", 0, 0, 0, 48, image=NOTHING, sky=(0, 0, 0), nets=[list(net)]).fence

    assert fence(*FENCE) == (-40, 110, 6, 106)
    assert fence(-40, 40, GROUND_Y - 7, 100) is None
    assert fence(-40, 110, GROUND_Y - 20, 100) is None, "over his head"
    assert fence(*NET) is None, "no floor"


def test_he_gets_on_and_off_a_net_behind_the_floor(board):
    board = board(doors=(), nets=[FENCE])
    board.piece_seconds = 10**9
    hero, punched, times = board.hero, 0, 0
    assert isinstance(hero, FenceHero) and not hero.on_net
    on = False
    for now in run(board, NOON + timedelta(seconds=5), 30 * 60):
        e = board.enemy
        times += hero.on_net and not on
        on = hero.on_net
        assert not hero.far_side
        if on and hero.state in ("idle", "punch"):
            assert FENCE_LOW - 2 <= hero.lift <= FENCE_LOW + 2
        if e and e.popped:
            punched += not getattr(e, "seen", False)
            e.seen = True
            assert e.behind
        if now.second >= 57:
            assert not on, "down for the minute"
        assert not touching(board)
    assert times > 10 and punched > 5


def test_he_gets_down_for_what_walks(board):
    board = board(doors=(), nets=[FENCE])
    board.theme.enemy_kinds["b"] = WALKER
    board.hero.settle()
    board.hero.climb_on()
    board.director.timer = 99
    for _ in run(board, NOON, 4):
        pass
    assert board.hero.on_net
    board.director.send("b")
    assert board.enemy is None and board.director.pending == "b"
    for _ in run(board, NOON + timedelta(seconds=4), 5):
        if board.enemy:
            break
    assert board.enemy.kind == "b" and not board.hero.on_net and board.hero.lift == 0
