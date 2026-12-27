"""A frame of who's on a Mario scene: the water, the enemies, the hero, the minute, and moving on."""

import math
import random

from ..clock import seconds_until
from ..scene import GROUND_Y, W, clamp
from . import floating
from .common import art_height
from .director import CATCH, CLIMB_CLEAR, MOVE_ON_CLEAR, hold_for, quiet_for

# s to black and back, leaving by a door or pipe (SMW: 15 steps, one every 2 frames)
FADE_TIME = 0.5
RIDE_OFF = 1 / 3  # of a scene's time before he may ride a Para-Beetle off it
LABEL_RISE = 12.0  # px/s for the "1UP" that floats up from a 1-up
BUBBLE_RISE = 14.0  # px/s for an air bubble rising underwater


def update(scene, dt, now):
    scene.on_piece += dt
    _update_rise(scene, dt)
    change = scene._read_time(now)
    syncing = scene.auto and scene.to_change < quiet_for(scene) and scene.director.synced != change
    time_up = up_for(scene, scene.piece_seconds)
    leaving = time_up and not scene.hero.donuts.out
    _tell_hero(scene, syncing, leaving)
    _update_walking_off(scene, dt)
    if scene.enemy:
        _update_enemy(scene, dt, now, wind_down=syncing or time_up)
    else:
        bring_one_in(scene, dt, now, change, syncing, leaving)
    _time_the_stomp(scene, now)
    event = _update_hero(scene, dt, leaving)
    if not _caught_item(scene, now):
        act_on(scene, event, now)
    _update_clock(scene, dt, now)
    _update_popups(scene, dt)
    _update_bubbles(scene, dt)
    _move_on(scene, dt)


def up_for(scene, seconds):
    """Whether this scene's been up that long, with the minute change well off: time he might be
    on his way to the next."""
    return scene.auto and scene.on_piece > seconds and scene.to_change > MOVE_ON_CLEAR


def keep_up(scene, e):
    """Tell an enemy whether it's in the water and on ice, where it is now, and where the floor
    ends."""
    e.floor = scene.stage.floor_under(e.x + e.frame.w / 2)
    e.belt = scene.hero.belt
    e.shallow = scene.hero.wading
    row = scene.water_row
    if row is None:
        top = scene.hero.water_top
        e.water = scene.enemies_wet and (
            top is None or top == math.inf or e.lift + e.height / 2 < top
        )
    else:
        e.surface = GROUND_Y - row
        e.water = scene.enemies_wet and e.lift + e.height / 2 < e.surface
    e.slippery = scene.stage.icy_at(e.x + e.frame.w / 2)


def bring_one_in(scene, dt, now, change, syncing, leaving):
    """Nothing's on: the one that's been waiting for him to stand still, the minute's, or the
    next when its time's up."""
    director, hero = scene.director, scene.hero
    if hero.donuts.out:
        return
    if director.pending and hero.state == "idle" and not syncing and not director.clearing:
        if (
            scene.auto
            and director.pending in scene.theme.enemy_kinds
            and director.too_long(director.pending)
        ):
            # too near the minute now for its three stomps (not with the board's own enemies
            # off, as on a tour)
            director.pending = None
        else:
            director.send(director.pending)
    elif hero.busy:
        return
    elif syncing:
        director.send_for_minute(now, change)
    elif scene.auto and not leaving and not director.clearing:
        director.count_down(dt)
    if scene.enemy:
        scene.enemy.belt = hero.belt


def act_on(scene, event, now):
    if event == "stomp":
        _stomped(scene, now)
    elif event == "star":
        scene.hero.star = max(
            3.0, min(scene.tune.STAR_TIME, scene.to_change - quiet_for(scene) - 1)
        )
        scene.enemy = None
        scene.director.try_later()
    elif event == "starkill":
        _star_killed(scene, now)
    elif event == "kick":
        scene.enemy.kicked_by(scene.hero)


def let_walk_off(scene):
    scene.walking_off.append(scene.enemy)
    _enemy_gone(scene)


def _update_rise(scene, dt):
    if not scene.stage.floating:
        return
    scene.float_t += dt
    if scene.float_t >= floating.duration(scene._rise):
        scene.float_t -= floating.duration(scene._rise)
        scene._next_rise()


def _update_clock(scene, dt, now):
    if not scene.clock_pos:
        return
    tw, _ = scene._clock_size(scene._clock_text(scene.shown or now))
    scene.clock_pos[0] = clamp(scene.clock_pos[0], 1, W - 1 - tw)
    scene.clock_pos[1] = max(scene.clock_pos[1] - scene.clock_rise * dt, 1.0)


def _tell_hero(scene, syncing, leaving):
    hero, e = scene.hero, scene.enemy
    hero.hurry = syncing
    # a Para-Beetle ridden up to the panel's top: on off it to the next scene; else he hops off
    hero.ride_off = up_for(scene, scene.piece_seconds * RIDE_OFF)
    hero.hold = scene.auto and (
        (syncing and scene.to_change < hold_for(scene))
        or (e is not None and e.sync_at is not None and not e.popped)
    )
    hero.donuts.quiet = _donut_quiet(scene, syncing, leaving)
    hero.may_climb = (
        scene.auto
        and scene.stage.fence is not None
        and bool(hero.look.climb)
        and e is None
        and not (leaving or scene.walking_off or scene.director.pending)
        and hero.star <= 0
        and scene.to_change > quiet_for(scene) + CLIMB_CLEAR
    )


def _update_walking_off(scene, dt):
    """What he's done with, on its way off; and the enemy joins it once he's done with that."""
    for e in scene.walking_off:
        keep_up(scene, e)
        e.update(dt)
    scene.walking_off = [e for e in scene.walking_off if not e.gone]
    if scene.enemy and scene.enemy.done:
        scene.enemy.dir = 1 if scene.enemy.x > scene.hero.x else -1
        let_walk_off(scene)


def _enemy_gone(scene):
    scene.enemy = None
    scene.director.rest()


def _update_enemy(scene, dt, now, wind_down):
    """wind_down: it's to be off soon."""
    e, hero = scene.enemy, scene.hero
    e.hero_x, e.hero_dir, e.hero_lift = hero.x, hero.dir, hero.lift
    e.hero_h = art_height(hero.look.stand)
    e.hero = hero
    e.wind_down = wind_down
    keep_up(scene, e)
    e.update(dt)
    if e.gone:
        if e.state == "puff" and e.clock_after:
            scene._clock_pop(now)
        _enemy_gone(scene)


def _time_the_stomp(scene, now):
    """The enemy that's timed to the minute (or a 1-up to the hour): he takes off so as to land
    on it as it changes."""
    e = scene.enemy
    scene.hero.until = None
    if not (e and e.sync_at and not e.popped):
        return
    until = seconds_until(now, e.sync_at)
    if scene.hero.on_net:
        scene.hero.until = until
        return
    scene.hero.responses.time_stomp(e, until)
    if e.state == "path" and until <= 0:
        e.popped = True  # the seabed: it drops the time
        scene._clock_pop(now)


def _update_hero(scene, dt, leaving):
    hero = scene.hero
    hero.others = scene.walking_off
    hero.exits = scene.stage.exits_in_view()
    if (scene.stage.floating or scene.stage.overlay) and not hero.airborne:
        # the water's surface now (in a jump, where it was as he set off: he goes the way he
        # worked out)
        hero.water_top = scene._floating_top()
    event = hero.update(dt, scene.enemy, leaving and not scene.enemy)
    scene.stage.lo, scene.stage.hi = hero.lo, hero.hi
    return event


def _caught_item(scene, now):
    e = scene.enemy
    if not (e and e.state == "item" and abs(e.x - scene.hero.x) < CATCH and scene.hero.lift < 6):
        return False
    label = scene.oneup["label"]
    scene.popups.append([label, e.x + 8 - label.w / 2, GROUND_Y - 16 - label.h - 2, 1.0])
    if e.sync_at:
        scene._clock_pop(now)
    _enemy_gone(scene)
    return True


def _stomped(scene, now):
    e = scene.enemy
    first = not e.hit  # a Rex's second stomp doesn't pop the clock again
    e.popped = e.hit = True
    clock = e.stomped_by(scene.hero)
    if scene.hero.notes is not None and not scene.hero.on_net:
        _note_stomp(scene, e)
    if clock == "after":
        e.clock_after = first
    elif first:
        scene._clock_pop(now)
    if clock == "walks_off":
        let_walk_off(scene)


def _star_killed(scene, now):
    prey = scene.hero.responses.prey
    first = not prey.hit
    prey.hit = prey.popped = True
    prey.star_hit(1 if prey.x > scene.hero.x else -1)
    if prey is scene.enemy and first:
        scene._clock_pop(now)


def _update_popups(scene, dt):
    for p in scene.popups:
        p[2] -= LABEL_RISE * dt
        p[3] -= dt
    scene.popups = [p for p in scene.popups if p[3] > 0]


def _donut_quiet(scene, syncing, leaving):
    """Whether he may let a donut lift fall (DonutLifts.quiet): nothing's about or coming,
    and the minute change is far enough off."""
    if not scene.stage.donuts:
        return False
    cut = scene.tune.DONUT_TIME + scene.tune.DONUT_BACK + 2
    return (
        scene.auto
        and not syncing
        and not leaving
        and scene.enemy is None
        and not scene.walking_off
        and scene.director.pending is None
        and scene.hero.star <= 0
        and scene.director.timer > cut
        and scene.to_change > quiet_for(scene) + cut
        and scene.hero.state in ("idle", "walk")
    )


def _note_stomp(scene, e):
    """For the studio's replay: what a stomp did to it, and to him (Hero.notes)."""
    h, t = scene.hero, scene.tune
    if e.state == "fall":
        how = (
            'knocked out, it drops away (its "stomped" setting)'
            if e.spec.get("stomped") == "fall"
            else "it drops away"
        )
        h.note(
            f"Stomped: {how}, falling at the game's {t.GRAVITY:.0f} px/s/s",
            ("setting", "stomped") if e.spec.get("stomped") else None,
            ("tune", "GRAVITY"),
        )
    elif e.state == "squished":
        h.note(f"Stomped flat: it's gone after {t.SQUISH_TIME} s", ("tune", "SQUISH_TIME"))
    elif e.state == "puff":
        h.note("Spin-jumped on: gone in a puff of smoke")
    else:
        h.note(f"Stomped: now it's {e.state}")
    if h.spin_drop:
        return
    rise = t.BOUNCE_RISE if h.away is not None else min(t.BOUNCE_RISE, h.clearance + 1)
    h.note(
        f"He bounces {rise:.0f} px up off it{' and down beside it' if h.away is not None else ''}, "
        f"jump let go ({t.LET_GO:.0f} px/s/s)",
        ("tune", "BOUNCE_RISE"),
        ("tune", "LET_GO"),
    )


def _update_bubbles(scene, dt):
    hero = scene.hero
    surface = scene._surface_row()
    if (
        scene.underwater
        and scene.theme.bubble(scene.level.game)
        and hero.state not in ("enter", "exit")
        and not hero.waterfall
    ):  # a waterfall has its spray instead (SMB3)
        scene.bubble_timer -= dt
        if scene.bubble_timer <= 0:
            tall = art_height(hero.look.stand)
            mouth_x = hero.x + (12 if hero.dir > 0 else 3)
            mouth_y = GROUND_Y - tall - round(hero.lift) + round(tall * 0.4)
            if surface is None or mouth_y > surface + 1:
                scene.bubbles.append([mouth_x, float(mouth_y), 0.0])
            scene.bubble_timer = random.uniform(1.8, 3.2)
    for b in scene.bubbles:
        b[1] -= BUBBLE_RISE * dt
        b[2] += dt
    scene.bubbles = [b for b in scene.bubbles if b[1] > (-2 if surface is None else surface + 1)]
    if not scene.underwater:
        scene.bubbles = []


def _move_on(scene, dt):
    if scene.hero.offstage:
        scene._next_stage()
    elif scene.hero.gone_in:
        scene.fade = min(1.0, scene.fade + dt / FADE_TIME)
        if scene.fade >= 1.0:
            scene._next_stage()
            scene.fading_in = True
    elif scene.fading_in:
        scene.fade = max(0.0, scene.fade - dt / FADE_TIME)
        scene.fading_in = scene.fade > 0
