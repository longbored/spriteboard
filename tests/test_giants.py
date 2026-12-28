"""The enemies he doesn't stomp: he runs from a Mega Mole or rides it off, a Porcupuffer chases
him and swims off, and a Super Koopa with a prize always gets away. Their frames are blank."""

import random
from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario.enemies import make_enemy
from spriteboard.mario.enemies.fliers import SuperKoopa
from spriteboard.mario.enemies.giants import Porcupuffer
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.scene import GROUND_Y
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

DT = 0.05


def block(w=16, h=16):
    return Sprite(Image.new("RGBA", (w, h), "white"))


def him(x):
    hero = Hero(Look(stand=block(), walk=[block()], skid=block()), 0, 48, tune=tuning("SMW"))
    vars(hero).update(x=float(x), state="idle", timer=100.0)
    return hero


def giant(behavior, x, way=-1):
    return make_enemy(
        behavior, {"walk": [block(32, 32)], "_spec": {}}, True, x, way, behavior, tuning("SMW")
    )


def together(hero, enemy, seconds=20):
    for _ in range(round(seconds / DT)):
        enemy.hero_x, enemy.hero = hero.x, hero
        enemy.update(DT)
        hero.update(DT, enemy, False)
        yield


@pytest.mark.parametrize(("x", "way"), [(64, -1), (-32, 1)])
def test_he_runs_from_a_mega_mole(x, way):
    hero, mole = him(24), giant("megamole", x, way)
    for _ in together(hero, mole):
        assert not mole.x < hero.x + 16 < mole.x + 32 or hero.x + 16 <= mole.x
        if hero.offstage:
            break
    assert hero.offstage and hero.exit_dir == way


@pytest.mark.parametrize(("x", "way"), [(64, -1), (-32, 1)])
@pytest.mark.parametrize("seed", range(5))
def test_he_sets_off_sooner_on_ice(x, way, seed):
    random.seed(seed)
    hero, mole = him(24), giant("megamole", x, way)
    hero.ice = True
    for _ in together(hero, mole):
        assert mole.x >= hero.x + 16 or mole.x + 32 <= hero.x
        if hero.offstage:
            break
    assert hero.offstage and hero.exit_dir == way


def test_he_rides_a_mega_mole_off():
    hero, mole = him(12), giant("megamole", 64)
    mole.rideable = True
    states = set()
    for _ in together(hero, mole):
        states.add(hero.state)
        if hero.offstage:
            break
    assert {"jump", "ride"} <= states and "bounce" not in states
    assert hero.offstage and mole.state == "walk"


@pytest.mark.parametrize(("x", "at", "way"), [(64, 12, -1), (-32, 36, 1)])
def test_he_walks_over_a_mega_mole(x, at, way):
    hero, mole = him(at), giant("megamole", x, way)
    mole.rideable = mole.walked_over = True
    walked = 0
    for _ in together(hero, mole):
        assert not hero.offstage
        walked += hero.state == "ride"
        if walked and hero.state == "ride":
            assert hero.lift == 32 and hero.dir == -way
        if mole.gone:
            break
    assert walked > 10 and mole.gone and hero.lift == 0
    assert 0 <= hero.x <= 48


def test_a_porcupuffer_goes_past_him_and_back_then_off():
    hero, fish = him(24), giant("porcupuffer", 64)
    fish.lift, fish.left = -33.0, 2
    sides = []
    for _ in together(hero, fish, 60):
        assert abs(fish.v) <= fish.setting("speed") + 1e-6
        if not sides or sides[-1] != fish.side:
            sides.append(fish.side)
        if fish.gone:
            break
    assert fish.gone and len(sides) == 3
    assert hero.state == "watch"


def test_a_porcupuffer_needs_water_just_below():
    def scene(row, **water):
        stage = SimpleNamespace(overlay=water or None)
        return SimpleNamespace(stage=stage, _overlay_row=lambda w: row)

    assert Porcupuffer.available(scene(40, drift=1))
    assert not Porcupuffer.available(scene(40))
    assert not Porcupuffer.available(scene(40, tide=[0, 9]))
    assert not Porcupuffer.available(scene(24, drift=1))
    assert not Porcupuffer.available(scene(300, drift=1))


def test_a_super_koopa_with_a_prize_gets_away():
    frames = {k: [block(23)] for k in ("walk", "take_off", "fly")} | {"_spec": {"prize": True}}
    ways = set()
    for n in range(60):
        random.seed(n)
        hero = him(random.choice((0, 24, 48)))
        director = SimpleNamespace(hold=None, pending=None, try_later=lambda: None)
        scene = SimpleNamespace(
            hero=hero,
            director=director,
            tune=tuning("SMW"),
            stage=SimpleNamespace(from_left=lambda x: x > 32, ground=(-float("inf"), float("inf"))),
        )
        koopa = SuperKoopa.arrive(scene, "k", frames, True, "superkoopa")
        ways.add(koopa and koopa.state)
    assert ways <= {"run", "path", None} and {"run", "path"} <= ways


def test_a_thwomp_slams_down_and_goes_back_up():
    faces = {"walk": [block(24, 32)], "look": block(24, 32), "fall": block(24, 32), "_spec": {}}
    hero = him(0)
    cls = type(make_enemy("thwomp", faces, True, 0, 1, "thwomp", tuning("SMW")))
    scene = SimpleNamespace(hero=hero, tune=tuning("SMW"))
    path, seconds, way = cls.plan(scene, faces, "thwomp")
    e = cls("thwomp", faces, True, 0, way, "thwomp", tune=tuning("SMW"))
    e.follow(path, seconds)
    seen, falling, shakes = [], 0, set()
    while not e.gone:
        e.update(DT)
        falling += 0 < e.lift < GROUND_Y and e.path_frame == "fall"
        shakes.add(e.shake)
        assert not e.shake or e.lift == 0
        name = next(k for k, f in faces.items() if e.frame is f or f == [e.frame])
        if seen[-1:] != [name]:
            seen.append(name)
    assert seen == ["fall", "walk"]
    assert 0 < falling * DT < 0.25 and seconds < 2.5
    assert shakes == {-2, 0, 2}
