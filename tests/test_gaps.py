"""Floors with gaps: how he gets about on them, and what goes over their edges."""

import itertools
import math
from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario.enemies.bros import BoomerangBro
from spriteboard.mario.enemies.shells import Shelled
from spriteboard.mario.enemies.troopas import HoppingTroopa
from spriteboard.mario.enemies.walkers import Ninji, Walker
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.mario.stage import Stage
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 1 / 30
BLOCK = Sprite(Image.new("RGBA", (16, 16), "white"))
FLOORS = [(-math.inf, 16), (32, math.inf)]  # one tile's gap


def hero(*stretches):
    one = Hero(Look(stand=BLOCK, walk=[BLOCK]), *stretches[0], tune=tuning("SMB3"))
    one.stretches = list(stretches)
    one.x, one.state, one.timer = float(stretches[0][0]), "idle", 0.0
    return one


def enemy(cls, x, state="walk", **frames):
    one = cls("one", {"walk": [BLOCK], "shell": BLOCK, **frames}, True, x, 1, tune=tuning("SMB3"))
    one.state, one.floors = state, FLOORS
    return one


def step(one):
    mid = one.x + 8
    one.floor = next((f for f in one.floors if f[0] <= mid <= f[1]), (mid, mid))
    one.update(DT)


def test_a_tile_of_floor_is_all_of_it():
    s = Stage("a", x=0, top=0, lo=0, hi=0, image=None, sky=(0, 0, 0), walk=(0, 32))
    assert s.floors() == [(-math.inf, 16), (32, 48)]
    assert s.floor_under(33) == (32, 48) and s.floor_under(47) == (32, 48)
    assert s.floor_under(24) == (24, 24)


def test_on_a_single_tile_he_does_not_turn_on_the_spot():
    one, turns, was = hero((16, 16)), 0, 1
    for _ in range(30 * 60):
        one.update(DT, None, False)
        turns, was = turns + (one.dir != was), one.dir
        assert one.x == 16
    assert turns < 45


def test_he_strolls_over_the_gaps():
    one, on = hero((0, 0), (32, 32)), set()
    for _ in range(30 * 60):
        one.update(DT, None, False)
        on.add((one.lo, one.hi))
    assert on == {(0, 0), (32, 32)}


def test_a_walker_goes_over_the_edge_at_its_middle():
    one = enemy(Walker, 0.0)
    while not one.dropping:
        step(one)
    assert one.x + 8 == pytest.approx(17, abs=1)
    while one.lift > -7:
        step(one)
    assert one.x >= 14  # clear of the floor's side


def test_a_kicked_shell_rattles_down_a_gap():
    one, ways = enemy(Shelled, 0.0, "slide"), []
    while not one.gone:
        step(one)
        ways.append(one.dir)
        if one.lift < -8:
            assert 14 <= one.x <= 18
    assert sum(a != b for a, b in itertools.pairwise(ways)) >= 3


def test_a_hopping_koopa_comes_down_in_a_gap():
    one = enemy(HoppingTroopa, 12.0)
    one.still = True
    for _ in range(30 * 5):
        step(one)
    assert one.dropping and one.lift < -16


def test_its_wing_is_on_its_shell():
    tall = Sprite(Image.new("RGBA", (16, 27), (0, 255, 0, 255)))
    wing = [Sprite(Image.new("RGBA", (8, h), (255, 0, 0, 255))) for h in (13, 9)]
    one = enemy(HoppingTroopa, 20.0, walk=[tall], wing=wing)
    for one.anim in (0.0, 0.07):
        img = Image.new("RGBA", (64, 200))
        one.lift = -40.0
        one.draw(img)
        body = round(one.top_y)
        red = [y for y in range(200) for x in range(64) if img.getpixel((x, y)) == (255, 0, 0, 255)]
        assert red and min(red) >= body + 8 and max(red) < body + 27


def test_he_hops_the_gap_to_kick_a_shell():
    one, shell = hero((0, 0), (32, 32)), enemy(Shelled, 34.0, "shell")
    one.timer = 9.0
    for _ in range(30 * 5):
        if one.update(DT, shell, False) == "kick":
            break
    else:
        raise AssertionError("never kicked it")
    assert one.x > 8


def test_it_comes_in_by_the_side_with_floor_wherever_he_is():
    # (the last block he's on has a drop either side; only the panel's left has floor)
    stage = Stage("a", x=0, top=0, lo=32, hi=32, image=None, sky=(0, 0, 0), walk=(0, 32))
    told = []
    him = SimpleNamespace(x=28.0, stand_min=28, stand_max=36)
    director = SimpleNamespace(pending=None, step_aside=lambda *a: told.append(a))
    scene = SimpleNamespace(hero=him, stage=stage, director=director, tune=tuning("SMB3"))
    frames = {"walk": [BLOCK], "shell": BLOCK, "_spec": {}}
    for _ in range(20):
        assert Walker.arrive(scene, "one", frames, True, "walk").dir == 1
    assert not told


@pytest.mark.parametrize(
    "stretch, way, then", [((0, 16), "go_for", "walk"), ((0, 48), "dodge", "pace")]
)
def test_he_goes_for_a_bro_that_leaves_him_no_room(stretch, way, then):
    one = hero(stretch)
    one.lo, one.hi = stretch
    one.x = float(one.stand_max)
    bro = BoomerangBro(
        "bro", {"walk": [BLOCK]}, True, -8.0, 1, "boomerang_bro", tune=tuning("SMB3")
    )
    bro.hero, bro.stand = one, 2.0
    assert bro.response(one) == way
    bro.x = bro.stand
    bro.act(DT)
    assert bro.state == then


def spiny(x, direction=1):
    one = enemy(Walker, x)
    one.dir, one.spec = direction, {**one.spec, "spiky": True}
    mid = x + 8
    one.floor = next(f for f in FLOORS if f[0] <= mid <= f[1])
    return one


def test_he_hops_a_gap_and_lets_a_spiny_walk_into_it():
    one, foe = hero((0, 16), (48, 48)), spiny(-11.0)
    one.x, foe.floors, foe.floor = 20.0, [(-math.inf, 32), (48, math.inf)], (-math.inf, 32)
    for _ in range(30 * 8):
        one.update(DT, foe, False)
        step(foe)
        clear = one.x >= foe.x + 16 or foe.lift < -16
        assert clear, "it touched him"
        if foe.dropping:
            break
    assert foe.dropping and one.x >= 44


def test_he_stays_put_for_a_spiny_that_falls_short_of_him():
    one, foe = hero((0, 0), (32, 48)), spiny(-10.0)
    one.lo, one.hi, one.x = 32, 48, 44.0
    while not foe.dropping:
        one.update(DT, foe, False)
        assert one.x == 44 and not one.airborne
        step(foe)


@pytest.mark.parametrize("heading, ground", [(1, (-math.inf, 48)), (-1, (16, math.inf))])
def test_a_ninji_fits_on_three_tiles_of_floor(heading, ground):
    lo = 0 if heading > 0 else 16
    one = hero((lo, lo + 32))
    one.dir, one.state = heading, "enter"
    scene = SimpleNamespace(
        hero=one,
        tune=tuning("SMW"),
        stage=SimpleNamespace(ground=ground),
        director=SimpleNamespace(pending="ninji", try_later=lambda: None),
    )
    for _ in range(20):
        foe = Ninji.arrive(scene, "ninji", {"walk": [BLOCK], "_spec": {}}, True, "ninji")
        assert foe is not None
        assert max(ground[0], 0) <= foe.x <= min(ground[1], 64) - 16
        assert one.stand_min <= one.enter_to <= one.stand_max
        assert abs(one.enter_to - foe.x) - 16 >= 18 - 1e-6
