"""How he's drawn: which of his frames shows, and where. It only looks at him (a Hero)."""

from PIL import Image

from ..scene import GROUND_Y


def draw(hero, img):
    """Him, and what goes with him: the dust of a skid, the star's colors, a kick's burst."""
    drawn = body(hero)
    if drawn is None:
        return
    im, x, y = drawn
    if hero.state == "pipe":
        img.paste(im, (x, y), im)
        return
    look = hero.look
    for dx, age in hero.dust:
        d = look.dust[min(int(age / hero.tune.DUST_FRAME), len(look.dust) - 1)]
        dim = d.get()
        img.paste(dim, (round(dx - d.w / 2), GROUND_Y - 2 - d.h // 2), dim)
    if hero.star > 0:
        # flashing through the colors with the star (more slowly as it runs out)
        tune = hero.tune
        step = tune.STAR_FLASH if hero.star > tune.STAR_TAIL else tune.STAR_FLASH_TAIL
        k = int(hero.anim / step) % 4
        if k:
            im = _hue_shift(im, k * 64)
    img.paste(im, (x, y), im)
    if look.kick_fx and hero.kick_t > hero.tune.KICK_POSE - hero.tune.KICK_FX and not hero.airborne:
        # the burst where his foot meets it, on the side he's kicking
        fx = look.kick_fx[0 if hero.dir > 0 else -1]
        fim = fx.get()
        img.paste(fim, (round(hero.mid + hero.dir * 11 - fx.w / 2), GROUND_Y - 6 - fx.h // 2), fim)


def body(hero):
    """Him as drawn: (image, x, y), or None if none of him shows."""
    if hero.state == "pipe":
        # facing out of the screen, sinking into the pipe (only what's above its mouth shows)
        frame = hero.look.pipe or hero.look.stand
        keep = frame.h - round(hero.sink)
        if keep <= 0:
            return None
        return (
            frame.get().crop((0, 0, frame.w, keep)),
            int(hero.x),
            GROUND_Y - frame.h + round(hero.sink),
        )
    frame = frame_of(hero)
    return frame.get(hero.dir < 0), int(hero.x), GROUND_Y - frame.h - round(hero.lift)


def frame_of(hero):
    """The frame of him to draw now."""
    look = hero.look
    if hero.ducking:
        return look.duck
    if hero.looking or (hero.state == "door" and hero.can("look_up")):
        return look.look_up
    if hero.kick_t > 0 and hero.can("kick") and not hero.airborne:
        return look.kick
    if hero.state == "sink" and look.swim:
        # sinking back to the floor, treading water
        return look.swim[
            int(hero.air_t / (hero.tune.SWIM_FRAME * hero.tune.SWIM_TREAD)) % len(look.swim)
        ]
    if hero.airborne and hero.swimming and look.swim:
        # under water, up off the seabed (or off a head) is a stroke, from its first
        # frame as he leaves: no jump
        stroke_age = (
            hero.jump_of(hero.peak).stroke_age(hero.air_t) if hero.state == "jump" else hero.air_t
        )
        return look.swim[min(int(stroke_age / hero.tune.SWIM_FRAME), len(look.swim) - 1)]
    if hero.airborne and hero.spin:
        return look.spin[int(hero.anim / hero.tune.SPIN_FRAME) % len(look.spin)]
    if hero.airborne and look.jump:
        return look.jump
    if hero.skid > 0 and hero.can("skid"):
        return look.skid
    if hero.swimming and look.swim and (hero.stroking or hero.bob > 0):
        # strokes, faster as he goes along, slower treading water: its frames in step with the
        # lift each stroke gives him
        return look.swim[min(int(hero.stroke * len(look.swim)), len(look.swim) - 1)]
    if hero.can("run") and (
        hero.state == "exit" or hero.running or (hero.state == "hunt" and hero.star > 0)
    ):
        # his walk's frames, at his run's faster step (SMB1: 3 frames a step to his walk's
        # 5; SMB3: 2 to 4. The arms-out frames need the P-meter full: SMB3's at $37,
        # SMW's at $2F, faster than his run's $28 and $24; never on the panel)
        return look.walk[int(hero.anim / hero.tune.RUN_STEP) % len(look.walk)]
    if hero.sliding:
        return look.skid if (hero.vx > 0) != (hero.dir > 0) and hero.can("skid") else look.stand
    if (
        hero.state in ("walk", "hunt", "kick", "enter", "exit", "shift", "to_exit")
        or hero.donuts.to is not None
        or (hero.ride is not None and hero.ride.crossing)
    ) and look.walk:
        # (SMW: on ice his feet race; on the seabed, at 30 px/s, they step every 8
        # frames against 6 at a walk)
        ft = (
            hero.tune.ICE_FRAME
            if hero.slippery
            else hero.tune.SEABED_FRAME
            if hero.swimming
            else hero.tune.WALK_STEP
        )
        return look.walk[int(hero.anim / ft) % len(look.walk)]
    return look.stand


def _hue_shift(im, by):
    """An RGBA image with its hues turned by `by` (of 256)."""
    h, s, v = im.convert("RGB").convert("HSV").split()
    out = Image.merge("HSV", (h.point(lambda x: (x + by) % 256), s, v)).convert("RGB")
    out.putalpha(im.getchannel("A"))
    return out
