"""How a few enemies come on: from a side, from below, from above."""

import itertools
import random

import pytest
from PIL import Image
from test_director import board, kind  # noqa: F401

from spriteboard.mario import common, planners
from spriteboard.mario.enemies.passers import PushingBlooper
from spriteboard.scene import GROUND_Y, H, W
from spriteboard.sprites import Sprite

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


def push_path(hx=24, hh=16, d=None, seed=1):
    random.seed(seed)
    numbers = {s.key: s.default for s in PushingBlooper.SETTINGS}
    return numbers, planners.plan_blooper_push(hx, 24, hh, d=d, **numbers)


def test_smb1s_blooper_starts_off_its_side():
    for d, x0 in ((1, -16), (-1, W)):
        _, (path, _seconds, way, _beside) = push_path(d=d)
        assert way == d
        assert path(0.0)[0] == x0


def test_smb1s_blooper_sinks_straight_bunches_up_and_pushes_out_of_it():
    numbers, (path, _seconds, _d, _beside) = push_path()
    push, sink, bunch = numbers["push"] / 2, numbers["sink"], numbers["bunch"]
    cycle = push + sink + bunch + numbers["wait"]
    for n in range(3):
        at = [path(n * cycle + f) for f in (0, push, push + sink, push + sink + bunch, cycle)]
        assert abs(at[1][0] - at[0][0]) > 3 and at[1][1] > at[0][1]  # up and across
        assert at[1][0] == at[2][0] == at[3][0] == pytest.approx(at[4][0])  # then straight down
        assert at[3][1] == pytest.approx(at[0][1]) == pytest.approx(at[4][1])
        for k in range(200):
            f = cycle * k / 200
            assert path(n * cycle + f)[2] == (push + sink <= f < push + sink + bunch)


def test_smb1s_blooper_pushes_twice_as_fast_in_the_middle():
    numbers, (path, _seconds, _d, _beside) = push_path()
    third = numbers["push"] / 2 / 3
    lifts = [path(k * third)[1] for k in range(4)]
    first, middle, last = (b - a for a, b in itertools.pairwise(lifts))
    assert middle == pytest.approx(2 * first) == pytest.approx(2 * last)


def test_smb1s_blooper_never_jumps_or_touches_him_or_the_floor():
    for hh in (16, 22):
        for hx in range(common.STAND_MIN, common.STAND_MAX + 1, 4):
            for seed in range(4):
                _, plan = push_path(hx, hh, seed=seed)
                assert plan is not None, (hx, hh)
                path, seconds, _d, beside = plan
                assert 0 < beside < seconds <= PushingBlooper.takes({}, None) + 0.5
                was = None
                for k in range(int(seconds / 0.02)):
                    x, lift, frame = path(k * 0.02)
                    assert lift >= 1
                    assert not common.path_touches(x, lift, (24, 16)[frame], hx, clear=0, hh=hh)
                    now = x, lift - 3 * frame
                    if was:
                        assert abs(now[0] - was[0]) < 1 and abs(now[1] - was[1]) < 2
                    was = now
                assert path(seconds)[1] >= GROUND_Y  # clear off the top, tentacles and all
                out = [path(k * 0.02)[1] >= GROUND_Y for k in range(int(seconds / 0.02))]
                assert out == sorted(out)  # and once out, it doesn't dip back in


def test_smb1s_blooper_is_beside_him_on_the_minute(board):  # noqa: F811
    mix, kinds = {"blooper": 1}, {"blooper": kind("blooper_push")}
    scene = board(mix, kinds, game="SMB1")
    scene.hero.x, scene.hero.state = 24.0, "idle"
    kinds["blooper"].frames["walk"] = [
        Sprite(Image.new("RGBA", (16, h), "white")) for h in (24, 16)
    ]
    frames, faces_left, behavior = scene.director.frames_of("blooper")
    left, e = 15.0, None
    while e is None:
        e = PushingBlooper.arrive_on_time(scene, "blooper", frames, faces_left, behavior, left)
        left -= DT
    assert left > 0
    e.update(left)
    assert e.on_screen and not e.gone
    assert 0 < common.edge_gap(scene.hero.x, e.x, 16) < 12


def test_smb3s_blooper_still_goes_its_own_way():
    random.seed(1)
    path, _seconds, _d = planners.plan_blooper(20, 16, -1)
    # (as it went before SMB1's came)
    for t, at in ((1.0, (56.667, 5.943, 1)), (4.0, (42.0, 8.027, 0)), (7.0, (48.0, 12.277, 1))):
        assert path(t) == pytest.approx(at, abs=0.001)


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
