"""Mixing the games: the hero and each enemy keep their own game's moves and speeds, whatever
game the scene is from."""

import random
from types import SimpleNamespace

import pytest
from blank import WALKER, blank_theme, block

from spriteboard.mario import scene as scenes
from spriteboard.mario.director import Director
from spriteboard.mario.enemies.base import own_tune
from spriteboard.mario.enemies.smb3_throwers import BALL_LIFT, Spike
from spriteboard.mario.enemies.troopas import SweepingTroopa
from spriteboard.mario.games import tuning
from spriteboard.mario.planners import plan_bubble
from spriteboard.mario.stage import Stage
from spriteboard.mario.theme import EnemyKind, Theme
from spriteboard.sheets import Look


@pytest.fixture
def board(monkeypatch):
    random.seed(4)
    monkeypatch.setattr(scenes, "Theme", lambda *a, **k: blank_theme())
    return scenes.MarioScene([])


def test_the_hero_keeps_his_own_game(board):
    assert board.hero.tune is tuning("SMW") and board.hero.game == "SMW"
    board.hero_from = "SMB1"
    board.goto(0, 1)
    assert board.hero.tune is tuning("SMB1") and board.hero.game == "SMB1"
    assert board.tune is tuning("SMW")  # the scene's own: its water, belts, lifts and star


def test_an_enemy_keeps_its_own_game():
    scene = SimpleNamespace(tune=tuning("SMW"))
    assert own_tune(scene, {"_game": "SMB3"}) is tuning("SMB3")
    assert own_tune(scene, {}) is tuning("SMW")  # (the 1-up and the star: the scene's)


@pytest.mark.parametrize("tall, lift", [(15, BALL_LIFT), (16, BALL_LIFT + 1), (20, BALL_LIFT)])
def test_a_spike_ball_clears_a_small_heros_head(tall, lift):
    """SMB3's Mario is 15 px; SMB1's 16 (it goes a px higher); SMW's is big and ducks it."""
    stand = block(22)
    stand.image.paste((0, 0, 0, 0), (0, 0, 16, 22 - tall))
    frames = {"walk": [block()], "ball": [block(12)], "_spec": {}}
    e = Spike("a", frames, False, 10.0, 1, tune=tuning("SMB3"))
    e.hero = SimpleNamespace(look=Look(stand=stand, walk=[stand]))
    assert e._ball().points[0][1] == lift


def test_he_aims_for_where_a_sweeping_paratroopa_will_be():
    frames = {"walk": [block()], "_spec": {}}
    e = SweepingTroopa("a", frames, False, 30.0, 1, tune=tuning("SMB3"))
    period = e.setting("period")
    e.t = 0.0  # in the middle of its sweep, going right
    assert e.v == 0.0 and e.v_over(0.5) > 0  # it sweeps itself: its speed is for his aim
    assert e.v_over(period / 2) == pytest.approx(0.0, abs=1e-9)  # out and back
    e.t = period / 4 - 0.01  # about to turn at its right end
    assert e.v_over(0.5) < 0
    assert e.top_max == e.height + e.setting("bob")  # he jumps for the top of its bob


def chaos_board(monkeypatch, games, chaos=True):
    theme = blank_theme()
    theme.games_here = games
    monkeypatch.setattr(scenes, "Theme", lambda *a, **k: theme)
    return scenes.MarioScene([], chaos=chaos)


def test_with_chaos_each_scenes_hero_can_come_from_any_game(monkeypatch):
    random.seed(1)
    board = chaos_board(monkeypatch, ["SMB1", "SMB3", "SMW"])
    seen = set()
    for _ in range(30):
        board.goto(0, 1)
        assert board.hero.tune is tuning(board.hero.game)
        assert board.tune is tuning("SMW")  # the scene stays its own game's
        seen.add(board.hero.game)
    assert seen == {"SMB1", "SMB3", "SMW"}


def test_without_chaos_the_hero_is_the_scenes(monkeypatch):
    random.seed(1)
    board = chaos_board(monkeypatch, ["SMB1", "SMB3", "SMW"], chaos=False)
    for _ in range(10):
        board.goto(0, 1)
        assert board.hero.game == "SMW"


def test_with_chaos_the_enemies_come_from_the_mix(monkeypatch):
    board = chaos_board(monkeypatch, ["SMW"])
    stage = board.stage
    stage.enemies, stage.chaos_enemies = {"a": 1}, {"b": 1}
    assert Director.weights.fget(SimpleNamespace(scene=board, left_out=set())) == {"b": 1}
    board.chaos = False
    assert Director.weights.fget(SimpleNamespace(scene=board, left_out=set())) == {"a": 1}


def mixing_theme(**facts):
    """A Theme with an SMW scene (its own mix: w) and SMB1's enemies: b on foot, n on a net,
    s swimming."""
    theme = object.__new__(Theme)
    theme.levels = blank_theme({"w": 1}, scenes=1, **facts).levels
    theme.games_here = ["SMB1", "SMW"]
    climber = {"walk": [block()], "_spec": {}}
    theme.enemy_kinds = {
        "w": WALKER,
        "b": WALKER,
        "n": EnemyKind(climber, {}, False, "climb"),
        "s": WALKER,
    }
    theme.catalog = {
        k: SimpleNamespace(game="SMW" if k == "w" else "SMB1") for k in theme.enemy_kinds
    }
    theme.level_catalog = SimpleNamespace(
        games={"SMB1": {"groups": {"g": None}}, "SMW": {"groups": {"h": None}}},
        pool=lambda game, gid: {"b": 2, "n": 1, "s": 1} if game == "SMB1" else {"w": 5},
    )
    theme._swims = lambda kind: kind == "s"
    theme._mix_games()
    return theme.levels[0].stages[0]


def test_with_chaos_each_game_is_as_likely():
    """On foot: SMW's own, and SMB1's on foot (not what climbs or swims), as likely."""
    assert mixing_theme().chaos_enemies == {"w": 1, "b": 1}


def test_with_chaos_a_seabed_gets_what_swims():
    assert mixing_theme(underwater=True).chaos_enemies == {"w": 1, "s": 1}


def test_with_chaos_a_net_gets_what_climbs(monkeypatch):
    monkeypatch.setattr(Stage, "climb", (0, 64, 0, 32))  # a net fills the scene
    assert mixing_theme().chaos_enemies == {"w": 1, "n": 1}


@pytest.mark.parametrize("tall", [15, 16, 20])
def test_a_bubble_floats_at_his_head(tall):
    """It pops against him: over a hero shorter than SMW's Mario, it'd go over him."""
    random.seed(2)
    path, seconds, _ = plan_bubble(30.0, 32, 30.0, 2, 8.0, top=tall)
    lifts = [path(t / 10)[1] for t in range(int(seconds * 10))]
    assert max(lifts) < tall


def test_a_bubble_lands_the_fish_on_the_floor():
    random.seed(1)
    assert plan_bubble(16.0, 32, 30.0, 2, 8.0, floor=(-float("inf"), 40.0)) is None
    plan = plan_bubble(8.0, 32, 30.0, 2, 8.0, floor=(-float("inf"), 48.0))
    assert plan is not None


def test_the_tour_can_pin_the_heros_game(monkeypatch):
    """A way that came up for one game's hero is tried again with his game's hero."""
    random.seed(1)
    board = chaos_board(monkeypatch, ["SMB1", "SMB3", "SMW"])
    board.hero_pin = "SMB3"
    for _ in range(10):
        board.goto(0, 1)
        assert board.hero.game == "SMB3"
