"""Drawing a Mario scene: the sky, the tiles, who's on them, the water, and the clock."""

import math

from PIL import Image, ImageChops

from ..scene import GROUND_Y, H, W
from . import pose
from .climbing import DOOR
from .common import FPS, HERO_W, PANEL_FRAME, art_height, frames
from .tiles import DRIFT_SCALE


def draw(scene, now):
    """The scene as it stands, after the frame has moved."""
    stage = scene.stage
    img = Image.new("RGB", (W, H), stage.sky)
    if stage.backdrop:
        pics, fps = stage.backdrop
        im = pics[int(scene.t * fps) % len(pics)].get()
        img.paste(im, (0, 0), im)
    cast = [*scene.walking_off, *([scene.enemy] if scene.enemy else [])]
    for e in cast:
        if e.behind_scenery:
            e.draw(img)
    if scene.hero.far_side:
        pose.draw(scene.hero, img)
    piece = stage.image
    if stage.steps:
        pics, fps = stage.steps
        piece = pics[int(scene.t * fps) % len(pics)]
    im = piece.get()
    # donut lifts gone or falling show the sky in their cells; a falling one is drawn below its
    # cell, as the game's falls
    gaps = [((d.x0, d.y, d.x1, d.y + 16), d.drop) for d in scene.hero.donuts.lifts if d.out]
    falling = [(box, im.crop(box), drop) for box, drop in gaps if drop is not None]
    if gaps:
        im = im.copy()
        for box, _ in gaps:
            im.paste((0, 0, 0, 255 if scene.stage.dark else 0), box)
    swinging = _swinging_door(scene)
    if swinging:
        x, y, door = swinging
        im = im.copy()
        im.paste((0, 0, 0, 0), (x, y, x + DOOR, y + DOOR))
        im.paste(door, (x, y), door)
    shaking = [d for d in scene.hero.donuts.lifts if d.on > 0]
    behind = img.copy() if shaking else None
    img.paste(im, (0, 0), im)
    if shaking and int(scene.t / PANEL_FRAME) % 2:
        # a donut lift he's on shakes (SMB3: 1 px to the left every other frame)
        for d in shaking:
            box = (max(d.x0, 0), d.y, min(d.x1, W), min(d.y + 16, H))
            img.paste(behind.crop(box), box[:2])
            tile = im.crop(box)
            img.paste(tile, (box[0] - 1, d.y), tile)
    for box, tile, drop in falling:
        img.paste(tile, (box[0], box[1] + round(drop)), tile)
    _draw_ghost_doors(scene, img)
    _paint_water(scene, img)

    for e in cast:
        if not e.behind_scenery:
            if stage.see_through:
                see_through(e, img)
            else:
                e.draw(img)
    if not scene.hero.far_side:
        pose.draw(scene.hero, img)
    for e in cast:
        e.draw_over_hero(img)
    for box in stage.in_front:
        near = im.crop(box)
        img.paste(near, box[:2], near)
    _draw_water_fx(scene, img)
    shake = next((e.shake for e in cast if e.shake), 0)
    if shake:
        img.paste(img.copy(), (0, shake))
    for label, x, y, _ in scene.popups:
        pic = label.get()
        img.paste(pic, (int(x), int(y)), pic)
    bubble = scene.theme.bubble(scene.level.game)
    if bubble:
        pic = bubble.get()
        for bx, by, age in scene.bubbles:
            x = round(bx + 0.8 * math.sin(age * 5) - pic.width / 2)
            img.paste(pic, (x, round(by - pic.height / 2)), pic)
    water = stage.overlay
    if water:
        _paint_overlay(scene, img, water)
    drift = stage.drift
    if drift:
        band, speed = drift
        pic = band.get()
        if stage.drift_start is None:  # wherever it's got to by now
            gone = int(scene.t * speed)
        else:
            gone = stage.drift_start - stage.x + int(scene.on_piece * speed)
        x = gone % pic.width - pic.width
        over = Image.new("RGB", img.size) if stage.drift_adds else img
        over.paste(pic, (x, 0), pic)
        over.paste(pic, (x + pic.width, 0), pic)
        if stage.drift_adds:
            img = ImageChops.add(img, over)
    if scene.fade > 0:
        img = Image.blend(img, Image.new("RGB", (W, H)), scene.fade)
    pos = scene.clock_pos and (int(scene.clock_pos[0]), int(scene.clock_pos[1]))
    shown = scene.shown or now
    scene._draw_clock(img, now.replace(hour=shown.hour, minute=shown.minute), pos)
    return img


def see_through(enemy, img):
    """Half its colors over what's behind it, as SMW draws ghosts in its dimmest rooms."""
    drawn = img.copy()
    enemy.draw(drawn)
    where = ImageChops.difference(drawn, img).convert("L").point(lambda v: 255 if v else 0)
    half = Image.blend(Image.new("RGB", img.size), drawn, 0.5)
    img.paste(ImageChops.add(img, half), (0, 0), where)


def _draw_water_fx(scene, img):
    """SMB3 waterfall spray: 5-8 px down from 16 over his head, bobbing every 2 frames."""
    game, hero = scene.level.game, scene.hero
    surface = scene._surface_row()
    steps = scene.theme.splashes.get(game)
    if steps and surface is not None:
        for x, age, pick in hero.splashes:
            step = steps[min(int(age / scene.tune.SPLASH_FRAME), len(steps) - 1)]
            fr = step[min(int(pick * len(step)), len(step) - 1)]
            im = fr.get()
            img.paste(im, (round(x - fr.w / 2), surface + 2 - fr.h), im)
    spray = scene.theme.sprays.get(game)
    if spray and hero.poured_on and hero.state not in ("pipe", "door"):
        fr = spray[int(scene.t / scene.tune.SPRAY_FRAME) % len(spray)][0]
        head = GROUND_Y - art_height(hero.look.stand) - round(hero.lift)
        bob = 5 + int(scene.t / frames(2)) % 4
        im = fr.get()
        img.paste(im, (int(hero.x) + (HERO_W - fr.w) // 2, head - 16 + bob), im)


def _swinging_door(scene):
    """(x, y, picture) of the swivel door he's going round on, or None."""
    step = scene.hero.door_turn
    if step is None:
        return None
    at = scene.hero.door[0]
    x, y, steps = next(d for d in scene.stage.net_doors if d[0] + DOOR / 2 == at)
    return x, y, steps[step].get()


def _draw_ghost_doors(scene, img):
    steps = scene.theme.ghost_doors.get(scene.level.game)
    if not steps:
        return
    for x, y in scene.stage.ghost_doors:
        at = x - scene.stage.x
        his = scene.hero.exit_to == ("ghost_door", at, 32)
        im = steps[scene.hero.door_step if his else 0].get()
        # (the doors are the middle 32 px of their picture)
        img.paste(im, (at - (im.width - 32) // 2, y - scene.stage.view_top - im.height), im)


def _paint_water(scene, img):
    """A floating level's water band, over the scenery and floor, under the sprites (SMB3
    3-8). Its body is opaque; only the row of waves shows what's behind."""
    row = scene.water_row
    if row is None or row >= H:
        return
    top = max(row, 0)
    steps, step = scene.theme.water_band(scene.level.game)
    band = steps[int(scene.t / step) % len(steps)]
    x0 = -(scene.stage.x % 16)
    im = band.crop((-x0, top - row, W - x0, H - row))
    img.paste(im, (0, top), im)


def _paint_overlay(scene, img, water):
    """An SMW water overlay (scenes.json "water") in front of everything, drifting by its
    "drift" (px a game frame, slowed like the fish's)."""
    shift = int(scene.t * -water["drift"] * FPS * DRIFT_SCALE)
    phase = (scene.stage.x + shift) % 16
    im = water["wide"].crop((phase, 0, phase + W, water["wide"].height))
    img.paste(im, (0, scene._overlay_row(water)), im)
