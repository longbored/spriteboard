"""How a few enemies come on: from a side, from below, from above."""

import random

from test_director import board, kind  # noqa: F401

from spriteboard.mario import common, planners
from spriteboard.scene import GROUND_Y, H, W

DT = 0.05


def send(board, mix, kinds, game, hx=24.0, **facts):  # noqa: F811
    scene = board(mix, kinds, game=game, **facts)
    scene.hero.x, scene.hero.state, scene.hero.timer = hx, "idle", 2.0
    scene.director.send(next(iter(mix)))
    return scene


def test_a_green_flying_paratroopa_comes_on_from_a_side(board):  # noqa: F811
    scene = send(board, {"green": 1}, {"green": kind("troopa_sweep")}, "SMB3", hx=8.0)
    e = scene.enemy
    assert e is not None
    assert e.x < 0 or e.x >= W
    start = e.x
    for _ in range(12):
        e.update(DT)
    assert e.x != start
    for _ in range(400):
        e.update(DT)
        if e.cx == e.cx_to:
            break
    assert e.cx == e.cx_to
    assert 0 <= e.cx <= W
    swept = {round(e.x, 1)}
    for _ in range(80):
        e.update(DT)
        swept.add(round(e.x, 1))
    assert max(swept) - min(swept) > 4


def test_a_blooper_timed_from_a_side_starts_off_that_side():
    random.seed(1)
    path, seconds, d = planners.plan_blooper(20, 16, -1)
    assert d == -1
    assert path(0.0)[0] == W
    assert seconds > 1


def test_a_flying_cheep_starts_below_the_panel():
    random.seed(1)
    path, _seconds, _d = planners.plan_arc(24, 16, common.pull(3), (12, 25))
    _x, lift = path(0.0)
    assert lift <= -(H - GROUND_Y) - 16


def test_a_mechakoopa_drops_from_above_then_walks(board):  # noqa: F811
    scene = send(board, {"mecha": 1}, {"mecha": kind("mecha", stomped="flip")}, "SMW", hx=32.0)
    e = scene.enemy
    assert e is not None
    assert e.lift >= GROUND_Y - 1
    assert e.dropping
    for _ in range(80):
        e.update(DT)
        if not e.dropping:
            break
    assert not e.dropping and e.lift == 0
    x = e.x
    for _ in range(10):
        e.update(DT)
    assert e.x != x


def test_a_parachuter_comes_in_where_the_floor_is_short(board):  # noqa: F811
    para = kind("parachute")
    para.frames["parachute"] = [para.frames["walk"][0]] * 8
    scene = board({"para": 1}, {"para": para})
    scene.stage.hi = scene.hero.hi = 36
    scene.hero.x, scene.hero.state, scene.hero.timer = 15.5, "idle", 2.0
    scene.director.send("para")
    for _ in range(120):
        if scene.enemy is not None:
            break
        scene.hero.update(DT, None, False)
        if scene.director.pending and scene.hero.state == "idle":
            scene.director.send(scene.director.pending)
    e = scene.enemy
    assert e is not None
    assert e.state == "float"
    assert 0 <= e.x <= W - e.frame.w


def test_a_bubble_comes_in_where_the_floor_is_short(board):  # noqa: F811
    bubble = kind("bubble")
    bubble.frames["flop"] = [bubble.frames["walk"][0]] * 2
    scene = board({"bubble": 1}, {"bubble": bubble})
    scene.stage.hi = scene.hero.hi = 36
    scene.hero.x, scene.hero.state, scene.hero.timer = 15.5, "idle", 2.0
    scene.director.send("bubble")
    for _ in range(120):
        if scene.enemy is not None:
            break
        scene.hero.update(DT, None, False)
        if scene.director.pending and scene.hero.state == "idle":
            scene.director.send(scene.director.pending)
    e = scene.enemy
    assert e is not None
    assert e.state == "path"
