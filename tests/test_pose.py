"""Which of his frames shows, and leaving by a pipe or a door (which few scenes have). His
frames here are plain blocks, told apart by which they are."""

import math

import pytest
from PIL import Image

from spriteboard.mario import pose
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.scene import GROUND_Y, H, W
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite

TALL = 16


def block():
    return Sprite(Image.new("RGBA", (16, TALL), "white"))


@pytest.fixture
def hero():
    single = {k: block() for k in ("stand", "skid", "jump", "kick", "duck", "look_up", "pipe")}
    several = {k: [block(), block()] for k in ("walk", "spin", "swim")}
    one = Hero(Look(**single, **several), 0, 48, tune=tuning("SMW"))
    one.x, one.state, one.timer = 20.0, "idle", 100.0
    return one


def drawn(hero):
    """The panel with only him on it: the rows he shows on."""
    img = Image.new("RGB", (W, H))
    pose.draw(hero, img)
    box = img.getbbox()
    return box and (box[1], box[3])


@pytest.mark.parametrize(
    ("facts", "frame"),
    [
        ({}, "stand"),
        ({"ducking": True, "kick_t": 1.0}, "duck"),
        ({"looking": True}, "look_up"),
        ({"state": "door"}, "look_up"),
        ({"kick_t": 1.0}, "kick"),
        ({"state": "bounce", "kick_t": 1.0}, "jump"),
        ({"skid": 0.1, "state": "walk"}, "skid"),
        ({"ice": True, "vx": -20.0}, "skid"),  # sliding on backwards
        ({"ice": True, "vx": 20.0}, "stand"),
    ],
)
def test_the_frame_for_what_hes_doing(hero, facts, frame):
    vars(hero).update(facts)
    assert pose.frame_of(hero) is getattr(hero.look, frame)


@pytest.mark.parametrize(
    ("facts", "frames"),
    [
        ({"state": "walk"}, "walk"),
        ({"state": "exit"}, "walk"),
        ({"state": "bounce", "spin": True}, "spin"),
        ({"state": "bounce", "spin": True, "water_top": math.inf}, "swim"),
        ({"state": "enter", "water_top": math.inf}, "swim"),
    ],
)
def test_the_frames_for_what_hes_doing(hero, facts, frames):
    vars(hero).update(facts)
    assert pose.frame_of(hero) in getattr(hero.look, frames)


def test_a_spin_is_over_once_hes_down(hero):
    hero.state, hero.spin, hero.jump_h = "bounce", True, 8.0
    for _ in range(100):
        hero.update(0.05, None, False)
    assert not hero.airborne and not hero.spin


def test_he_stands_on_the_ground(hero):
    assert drawn(hero) == (GROUND_Y - TALL, GROUND_Y)


def leave_by(hero, kind):
    """Send him to leave by this, 16 px to his right; yields after each step till he's gone."""
    hero.exit_to, hero.state = (kind, 36, 16), "to_exit"
    for _ in range(400):
        hero.update(0.02, None, False)
        yield
        if hero.gone_in:
            return
    pytest.fail("he never went in")


def test_leaving_by_a_pipe(hero):
    """Over to its middle, then down into it, only what's above its mouth showing."""
    tops = []
    for _ in leave_by(hero, "pipe"):
        if hero.state == "pipe":
            assert hero.x == 36
            rows = drawn(hero)
            assert rows is None or rows[1] == GROUND_Y, "nothing shows below the pipe's mouth"
            tops.append(rows[0] if rows else GROUND_Y)
    assert tops == sorted(tops) and tops[0] <= GROUND_Y - TALL + 1 and tops[-1] == GROUND_Y
    assert pose.body(hero) is None and not hero.offstage


def test_leaving_by_a_door(hero):
    """He stands at it a moment, looking up, all of him showing."""
    for _ in leave_by(hero, "door"):
        pass
    assert hero.state == "door" and hero.x == 36
    assert pose.frame_of(hero) is hero.look.look_up and drawn(hero) == (GROUND_Y - TALL, GROUND_Y)


def test_a_ghost_houses_doors_open_for_him(hero):
    """He looks up at them till they start to open, a step at a time, then goes in."""
    steps = []
    for _ in leave_by(hero, "ghost_door"):
        if hero.state == "door":
            steps.append(hero.door_step)
            up = pose.frame_of(hero) is hero.look.look_up
            assert up == (hero.door_step == 0)
    assert steps == sorted(steps) and set(steps) == {0, 1, 2, 3}
