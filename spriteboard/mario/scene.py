"""The Mario theme's scene: the levels and their scenes, sending enemies in, the
minute sync, and moving on from scene to scene."""

import logging
import math
import random
from datetime import timedelta

from PIL import Image

from .. import font
from ..scene import GROUND_Y, WIDER, H, Scene, W, clamp
from . import floating, pose, tide
from .common import (
    FPS,
    HERO_W,
    PANEL_FRAME,
    art_height,
    frames,
    minute_of,
)
from .director import CATCH, SYNC_QUIET, Director
from .donuts import DonutLifts
from .games import tuning
from .hero import Hero
from .playlist import Playlist
from .theme import THEME_FILE, Theme
from .tiles import DRIFT_SCALE

log = logging.getLogger(__name__)

CLOCK_RISE = 12.0  # px/s as the clock floats up out of a stomped enemy
CLOCK_RISE_FAST = 45.0  # ...out of a fish under the hero's feet, so it doesn't sit on him
# s to black, and back, leaving by a door or pipe (SMW: 15 steps, one every 2 frames)
FADE_TIME = 0.5
# around a minute change (director.py)
SYNC_HOLD = 7  # s before: the hero stops wandering and waits
MOVE_ON_CLEAR = 30  # s before it at least, for him to move on to the next scene
SYNC_LATE = 6  # s after the minute: show it anyway if nothing was stomped
RIDE_OFF = 1 / 3  # of a scene's time before he may ride a Para-Beetle off it, to the next
LABEL_RISE = 12.0  # px/s for the "1UP" that floats up from a 1-up
BUBBLE_RISE = 14.0  # px/s for an air bubble rising underwater


class MarioScene(Scene):
    def __init__(
        self, cast, theme_file=THEME_FILE, playlist_file=None, games=None, level_files=None, **kw
    ):
        """playlist_file: where to keep the run through the scenes (playlist.Playlist).
        The rest: what to load (theme.Theme). NotEnough if the sheets here don't make up a scene."""
        super().__init__(**kw)
        self.base_clock_size = self.clock_size
        self.theme = Theme(cast, theme_file, games, level_files)
        self.levels = self.theme.levels
        self.piece_seconds = self.theme.piece_seconds  # (the tools set their own)
        self.director = Director(self)
        self.to_change = 60.0  # s till the next minute change
        self.fade, self.fading_in = 0.0, False  # to black, leaving by a door or pipe
        self.popups = []  # "1UP"s floating up: [sprite, x, y, seconds left]
        self.walking_off = []  # Dry Bones back on their feet, walking off (harmless now)
        self.bubbles = []  # underwater: air from the hero, [x, y, age]
        self.bubble_timer = 1.0
        self.playlist = Playlist(self.levels, self.theme.shuffle, playlist_file)
        self.auto = True  # False (the demo): no enemies arrive and the hero never leaves
        self.level_i, self.stage_i = self.playlist.first()
        # which way the hero walked off the last scene, so on to this one
        self.heading = 1
        self.clock_pos = None  # None: the corner; else [x, y] while it floats up
        self.shown = None  # the time on the clock (it turns over on a stomp)
        # a floating level: how far into this rise and fall the water is (s, floating.py)
        self.float_t = 0.0
        self.float_rise = "under"  # and how high this one goes (floating.RISES)
        self._start_stage()

    @property
    def level(self):
        return self.levels[self.level_i]

    @property
    def stage(self):
        """The scene he's in (stage.py)."""
        return self.level.stages[self.stage_i]

    @property
    def tune(self):
        """This level's game's tuning (games.py)."""
        return tuning(self.level.game)

    def _start_stage(self):
        self.on_piece = 0.0  # s in this scene (first: a tide goes by it)
        stage, game = self.stage, self.level.game
        looks = self.theme.cast_of(game)
        weights = [
            self.theme.cast_weights[i] if i < len(self.theme.cast_weights) else 1
            for i in range(len(looks))
        ]
        # what's left of a star carries on
        star = getattr(getattr(self, "hero", None), "star", 0.0)
        if WIDER and (stage.lo > 0) != (stage.hi < W - HERO_W):
            # (a wide panel has room for a pit or a pipe he'd have to cross: on from the clear side)
            self.heading = 1 if stage.lo <= 0 else -1
        self.hero = Hero(
            random.choices(looks, weights)[0], stage.lo, stage.hi, self.heading, self.tune
        )
        self.hero.floor_end = stage.ground[1] if stage.ground[1] < W else None
        self.hero.star = star
        if stage.floating:  # the water somewhere in a rise, at random
            self._next_rise()
            self.float_t = random.uniform(0, floating.duration(self._rise))
        water = stage.overlay
        self.hero.water_top = self._floating_top() if stage.floating or water else stage.water_top
        # (SMW's layer-3 water pushes him the way it drifts: tune.CURRENT_SPEED)
        if water:
            self.hero.current = water["drift"] * self.tune.CURRENT_SPEED
        self.hero.waterfall = stage.waterfall
        self.hero.ice = stage.ice
        self.hero.belt = stage.belt * self.tune.BELT_SPEED  # px/s across: negative is left
        self.hero.donuts = DonutLifts(self.hero, stage.donuts)
        self.enemy = None
        self.walking_off = []
        # the game's own digits for the clock (SMW's HUD, SMB1's and SMB3's font)
        game_digits = self.level.game.lower()
        self.clock_size = game_digits if game_digits in font.HUD else self.base_clock_size
        self.director.start_stage()

    def _next_stage(self):
        self.heading = self.hero.exit_dir  # off the left, so on from the right (and vice versa)
        self.level_i, self.stage_i = self.playlist.next((self.level_i, self.stage_i))
        self._start_stage()

    @property
    def oneup(self):
        """This level's game's 1-up mushroom (and its "1UP"), or None: in the scene's colors
        (underground, castle or under water) where its sheet has them."""
        where = "underwater" if self.underwater else "underground" if self.stage.indoor else None
        return self.theme.oneup_for(self.level.game, where)

    @property
    def underwater(self):
        """Water at the floor: under water, wading or in a waterfall. On a floating level,
        whether the water is in view now (its surface above the panel's foot)."""
        if self.stage.floating:
            return self.water_row < H
        return self.stage.underwater

    @property
    def water_row(self):
        """A floating level's water: the panel row of its surface now (negative: above the
        panel, H or more: below it). None if the level isn't floating."""
        if not self.stage.floating:
            return None
        # (its own limits, on the map: the panel's top row is the scene's top)
        if self.stage.tide:
            return floating.row(
                self._rise,
                self.float_t,
                self.stage.view_top - floating.SURFACE_BASE,
            )
        return floating.row(self._rise, self.float_t)

    @property
    def _rise(self):
        """This rise and fall of a floating level's water: PosV a game frame (floating.py)."""
        if self.stage.tide:
            return floating.rise_between(*self.stage.tide)
        return floating.rise_to(
            floating.peak_row(self.float_rise, art_height(self.hero.look.stand))
        )

    def _next_rise(self):
        """How high the water goes next: to his feet, over his head, or over everything
        (floating.RISES: over everything half as often). A scene with a tide always goes between its limits."""
        if not self.stage.tide:
            self.float_rise = random.choices(list(floating.RISES), list(floating.RISES.values()))[0]

    def _overlay_row(self, water):
        """The panel row of an SMW water overlay's top now (the top of its wave row: the game's swimmable
        surface, SMWDisX bank_00.asm:4219, bank_05.asm:1925), at its offset down from where the map has it at
        rest: the scene's, or the tide's now. Negative: above the panel."""
        off = (
            tide.offset(water["offset"], *water["tide"], self.on_piece)
            if "tide" in water
            else water["offset"]
        )
        return water["y0"] + off - self.stage.view_top

    def _floating_top(self):
        """Hero.water_top on a floating level or under an SMW water overlay: px over the ground of the surface
        now, or None when it's below the floor (he's dry)."""
        water = self.stage.overlay
        row = self._overlay_row(water) if water else self.water_row
        # (at the blocks' top edge: under his feet)
        return float(GROUND_Y - row) if row < GROUND_Y - 1 else None

    def _surface_row(self):
        """The panel row of the water's surface where the hero and the enemies are: the
        scene's "surface", or a floating level's water now. None: no water in view."""
        if self.stage.floating:
            return self.water_row if self.underwater else None
        water = self.stage.overlay
        # (SMW's: the splash where he goes in; the water's no scene's "underwater")
        if water:
            row = self._overlay_row(water)
            return row if row < GROUND_Y - 1 else None
        return self.stage.surface if self.underwater else None

    @property
    def enemies_wet(self):
        """Whether things on the floor here are in the water (SMB3: not in a waterfall)."""
        return bool(self.underwater) and not self.stage.waterfall

    def _keep_up(self, e):
        """Tell an enemy whether it's in the water and on ice, where it is now, and where
        the floor ends."""
        e.floor = self.stage.ground
        e.shallow = self.hero.wading
        row = self.water_row
        if row is None:
            top = self.hero.water_top
            e.water = self.enemies_wet and (
                top is None or top == math.inf or e.lift + e.height / 2 < top
            )
        else:  # a floating level: the surface now, px over the ground
            e.surface = GROUND_Y - row
            e.water = self.enemies_wet and e.lift + e.height / 2 < e.surface
        e.slippery = self.stage.icy_at(e.x + e.frame.w / 2)

    def use_enemy(self, kind, spec):
        """This enemy as this entry has it (the studio's replay of one being edited)."""
        self.theme.use_enemy(kind, spec)

    def fresh_run(self):
        """Nothing left of what went before (an enemy, the clock floating up, bubbles):
        as the scene is when it's made, after goto, for a run that's to go the same way
        every time it starts there (the studio's replay, tools/impact.py)."""
        self.enemy, self.director.pending, self.walking_off = None, None, []
        self.t, self.popups, self.bubbles, self.bubble_timer = 0.0, [], [], 1.0
        self.clock_pos = self.shown = None
        self.on_piece = 0.0
        if self.stage.floating:
            # (the water at rest, the game's rise next)
            self.float_t, self.float_rise = 0.0, "under"

    def goto(self, level_i, stage_i):
        """Show this piece now, with the hero already on it (for the demo)."""
        self.level_i, self.stage_i = level_i, stage_i
        self._start_stage()
        self.hero.look = self.theme.cast_of(self.level.game)[0]  # always Mario here
        self.hero.x, self.hero.state, self.hero.timer = self.hero.enter_to, "idle", 2.0

    def _clock_pop(self, now):
        """The clock pops up out of the enemy just stomped, showing the time now."""
        self.shown = now
        e = self.enemy
        h = e.frame.h
        tw, th = self._clock_size(self._clock_text(now))
        if e.pops_low:  # a Cheep-Cheep, right under the hero's feet
            self.clock_pos = [e.x + 8 - tw / 2, float(H - th - 1)]
            self.clock_rise = CLOCK_RISE_FAST
        else:
            self.clock_pos = [e.x + 8 - tw / 2, min(e.top_y + (h - th) / 2, GROUND_Y - th - 1)]
            self.clock_rise = CLOCK_RISE

    def _update_clock(self, dt, now):
        if not self.clock_pos:
            return
        tw, _ = self._clock_size(self._clock_text(now))
        self.clock_pos[0] = clamp(self.clock_pos[0], 1, W - 1 - tw)
        self.clock_pos[1] = max(self.clock_pos[1] - self.clock_rise * dt, 1.0)

    # --- a frame of what's on ---------------------------------------------------------

    def _update_cast(self, dt, now):
        """Everything that moves, a frame on."""
        self.on_piece += dt
        self._update_rise(dt)
        change = self._read_time(now)
        # (just before the minute, nothing but the enemy that's timed to it)
        syncing = self.auto and self.to_change < SYNC_QUIET and self.director.synced != change
        time_up = self._up_for(self.piece_seconds)
        leaving = time_up and not self.hero.donuts.out
        self._tell_hero(syncing, leaving)
        self._update_walking_off(dt)
        if self.enemy:
            self._update_enemy(dt, now, wind_down=syncing or time_up)
        else:
            self._bring_one_in(dt, now, change, syncing, leaving)
        self._time_the_stomp(now)
        event = self._update_hero(dt, leaving)
        if not self._caught_item(now):
            self._act_on(event, now)
        self._update_clock(dt, now)
        self._update_popups(dt)
        self._update_bubbles(dt)
        self._move_on(dt)

    def _update_rise(self, dt):
        """A floating level's water: on through this rise and fall of it, and into the next."""
        if not self.stage.floating:
            return
        self.float_t += dt
        if self.float_t >= floating.duration(self._rise):  # back at rest: the next rise
            self.float_t -= floating.duration(self._rise)
            self._next_rise()

    def _read_time(self, now):
        """How long till the minute changes (to_change), and when that is. The clock turns over
        when something is stomped on the minute; if that somehow didn't happen, it catches up a
        few seconds late rather than stay wrong."""
        change = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        self.to_change = (change - now).total_seconds()
        if (
            self.shown is None
            or not self.auto
            or (minute_of(self.shown) != minute_of(now) and now.second >= SYNC_LATE)
        ):
            self.shown = now
        return change

    def _up_for(self, seconds):
        """Whether this scene's been up that long, with the minute change well off: time he might
        be on his way to the next."""
        return self.auto and self.on_piece > seconds and self.to_change > MOVE_ON_CLEAR

    def _tell_hero(self, syncing, leaving):
        """What he's to know of the time, before he does anything."""
        hero, e = self.hero, self.enemy
        hero.hurry = syncing
        # (a Para-Beetle ridden up to the panel's top: on off it to the next scene; else he hops off)
        hero.ride_off = self._up_for(self.piece_seconds * RIDE_OFF)
        hero.hold = self.auto and (
            (syncing and self.to_change < SYNC_HOLD)
            or (e is not None and e.sync_at is not None and not e.popped)
        )
        hero.donuts.quiet = self._donut_quiet(syncing, leaving)

    def _update_walking_off(self, dt):
        """What he's done with, on its way off; and the enemy joins it once he's done with that."""
        for e in self.walking_off:
            self._keep_up(e)
            e.update(dt)
        self.walking_off = [e for e in self.walking_off if not e.gone]
        if self.enemy and self.enemy.done:
            # away from the hero, and it no longer holds up the next enemy
            self.enemy.dir = 1 if self.enemy.x > self.hero.x else -1
            self._let_walk_off()

    def _enemy_gone(self):
        """No enemy now: a rest till the next."""
        self.enemy = None
        self.director.rest()

    def _let_walk_off(self):
        """The enemy's done with: on it walks, harmless."""
        self.walking_off.append(self.enemy)
        self._enemy_gone()

    def _update_enemy(self, dt, now, wind_down):
        """The enemy, a frame on, knowing where he is. wind_down: it's to be off soon."""
        e, hero = self.enemy, self.hero
        e.hero_x, e.hero_dir, e.hero_lift = hero.x, hero.dir, hero.lift
        e.hero_h = art_height(hero.look.stand)
        e.hero = hero
        e.wind_down = wind_down
        self._keep_up(e)
        e.update(dt)
        if e.gone:
            if e.state == "puff" and e.clock_after:
                self._clock_pop(now)
            self._enemy_gone()

    def _bring_one_in(self, dt, now, change, syncing, leaving):
        """Nothing's on: the one that's been waiting for him to stand still, the minute's, or the
        next when its time's up."""
        director, hero = self.director, self.hero
        if hero.donuts.out:
            return  # (a donut lift that's gone: nothing till it's back)
        if director.pending and hero.state == "idle" and not syncing and not director.clearing:
            if (
                self.auto
                and director.pending in self.theme.enemy_kinds
                and director.too_long(director.pending)
            ):
                # (too near the minute now for its three stomps; with the board's own enemies off,
                # as on a tour, no minute to keep clear)
                director.pending = None
            else:
                director.send(director.pending)
        elif hero.busy:
            return
        elif syncing:
            director.send_for_minute(now, change)
        elif self.auto and not leaving and not director.clearing:
            director.count_down(dt)

    def _time_the_stomp(self, now):
        """The enemy that's timed to the minute (or a 1-up to the hour): he takes off so as to land
        on it as it changes."""
        e = self.enemy
        if not (e and e.sync_at and not e.popped):
            return
        until = (e.sync_at - now).total_seconds()
        self.hero.responses.time_stomp(e, until)
        if e.state == "path" and until <= 0:
            e.popped = True  # the seabed: it drops the time
            self._clock_pop(now)

    def _update_hero(self, dt, leaving):
        """Him, a frame on; what he did to the enemy."""
        hero = self.hero
        hero.others = self.walking_off
        hero.exits = self.stage.exits_in_view()
        if (self.stage.floating or self.stage.overlay) and not hero.airborne:
            # the water's surface where it is this frame (in a jump, where it was as he set off:
            # the way he worked out to go is the way he goes, the water rising or not)
            hero.water_top = self._floating_top()
        return hero.update(dt, self.enemy, leaving and not self.enemy)

    # --- what he did -------------------------------------------------------------------

    def _caught_item(self, now):
        """Whether he's got to the 1-up: it's his, and its "1UP" floats up."""
        e = self.enemy
        if not (e and e.state == "item" and abs(e.x - self.hero.x) < CATCH and self.hero.lift < 6):
            return False
        label = self.oneup["label"]
        self.popups.append([label, e.x + 8 - label.w / 2, GROUND_Y - 16 - label.h - 2, 1.0])
        if e.sync_at:
            self._clock_pop(now)  # the new hour comes with it
        self._enemy_gone()
        return True

    def _act_on(self, event, now):
        """What comes of what he did to the enemy (Hero.update's answer)."""
        if event == "stomp":
            self._stomped(now)
        elif event == "star":
            # his for a while, but over well before the next minute's enemy comes
            self.hero.star = max(3.0, min(self.tune.STAR_TIME, self.to_change - SYNC_QUIET - 1))
            self.enemy = None
            self.director.try_later()  # (something to run into)
        elif event == "starkill":
            self._star_killed(now)
        elif event == "kick":
            self.enemy.kicked_by(self.hero)

    def _stomped(self, now):
        """He's come down on it: what that does to it, and the clock comes up out of it."""
        e = self.enemy
        first = not e.hit  # (a Rex's second stomp doesn't pop the clock again)
        e.popped = e.hit = True
        clock = e.stomped_by(self.hero)  # what it does, and where he bounces
        if self.hero.notes is not None:
            self._note_stomp(e)
        if clock == "after":
            e.clock_after = first  # the clock comes out as its smoke clears
        elif first:
            self._clock_pop(now)
        if clock == "walks_off":
            self._let_walk_off()  # (a Spiny)

    def _star_killed(self, now):
        """He's run into something with the star."""
        prey = self.hero.responses.prey
        first = not prey.hit
        prey.hit = prey.popped = True
        prey.star_hit(1 if prey.x > self.hero.x else -1)
        if prey is self.enemy and first:
            self._clock_pop(now)

    def _update_popups(self, dt):
        """The "1UP"s floating up."""
        for p in self.popups:
            p[2] -= LABEL_RISE * dt
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]

    def _donut_quiet(self, syncing, leaving):
        """Whether he may let a donut lift fall (DonutLifts.quiet): nothing's about or coming
        (no enemy, none waiting or walking off, no star, its timer not due for as long as the
        lift is down), and the minute change is far enough off that the lift is back first."""
        if not self.stage.donuts:
            return False
        # down, gone and back, and a margin
        cut = self.tune.DONUT_TIME + self.tune.DONUT_BACK + 2
        return (
            self.auto
            and not syncing
            and not leaving
            and self.enemy is None
            and not self.walking_off
            and self.director.pending is None
            and self.hero.star <= 0
            and self.director.timer > cut
            and self.to_change > SYNC_QUIET + cut
            and self.hero.state in ("idle", "walk")
        )

    def _note_stomp(self, e):
        """For the studio's replay: what a stomp did to it, and to him (Hero.notes)."""
        h, t = self.hero, self.tune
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

    def _update_bubbles(self, dt):
        """Underwater, now and then a bubble rises from the hero's mouth."""
        hero = self.hero
        surface = self._surface_row()
        if (
            self.underwater
            and self.theme.bubble(self.level.game)
            and hero.state not in ("enter", "exit")
            and not hero.waterfall
        ):  # (a waterfall has its spray instead: SMB3)
            self.bubble_timer -= dt
            if self.bubble_timer <= 0:
                tall = art_height(hero.look.stand)
                mouth_x = hero.x + (12 if hero.dir > 0 else 3)
                mouth_y = GROUND_Y - tall - round(hero.lift) + round(tall * 0.4)
                # (wading: only with his mouth under)
                if surface is None or mouth_y > surface + 1:
                    self.bubbles.append([mouth_x, float(mouth_y), 0.0])
                self.bubble_timer = random.uniform(1.8, 3.2)
        for b in self.bubbles:
            b[1] -= BUBBLE_RISE * dt
            b[2] += dt
        self.bubbles = [b for b in self.bubbles if b[1] > (-2 if surface is None else surface + 1)]
        if not self.underwater:
            self.bubbles = []

    def _move_on(self, dt):
        """Once he's off the panel, or in at a door or pipe, on to the next scene."""
        if self.hero.offstage:
            self._next_stage()
        elif self.hero.gone_in:
            # down a pipe or through a door: the screen goes dark, then on to the next scene
            self.fade = min(1.0, self.fade + dt / FADE_TIME)
            if self.fade >= 1.0:
                self._next_stage()
                self.fading_in = True
        elif self.fading_in:
            self.fade = max(0.0, self.fade - dt / FADE_TIME)
            self.fading_in = self.fade > 0

    def _draw_water_fx(self, img):
        """The splash where he goes in or out of the water's surface (wading), and a waterfall's
        spray on his head (SMB3: 5-8 px down from 16 over his head, bobbing every 2 frames)."""
        game, hero = self.level.game, self.hero
        surface = self._surface_row()
        steps = self.theme.splashes.get(game)
        if steps and surface is not None:
            for x, age, pick in hero.splashes:
                step = steps[min(int(age / self.tune.SPLASH_FRAME), len(steps) - 1)]
                fr = step[min(int(pick * len(step)), len(step) - 1)]
                im = fr.get()
                img.paste(im, (round(x - fr.w / 2), surface + 2 - fr.h), im)
        spray = self.theme.sprays.get(game)
        if spray and hero.poured_on and hero.state not in ("pipe", "door"):
            fr = spray[int(self.t / self.tune.SPRAY_FRAME) % len(spray)][0]
            head = GROUND_Y - art_height(hero.look.stand) - round(hero.lift)
            bob = 5 + int(self.t / frames(2)) % 4
            im = fr.get()
            img.paste(im, (int(hero.x) + (HERO_W - fr.w) // 2, head - 16 + bob), im)

    def _paint_water(self, img):
        """A floating level's water band, from its surface down to the panel's foot: over the
        scenery and its floor (the blocks sink into it), under the sprites (SMB3 3-8). Its body is
        opaque; only the row of waves shows what's behind, above the wave. Nothing while the
        surface is below the panel."""
        row = self.water_row
        if row is None or row >= H:
            return
        top = max(row, 0)
        steps, step = self.theme.water_band(self.level.game)
        band = steps[int(self.t / step) % len(steps)]
        # (the blocks on the map's 16 px grid)
        x0 = -(self.stage.x % 16)
        im = band.crop((-x0, top - row, W - x0, H - row))
        img.paste(im, (0, top), im)

    def _paint_overlay(self, img, water):
        """An SMW water overlay (scenes.json "water") in front of everything: its 16 px column tiled across,
        drifting by its "drift" (px a game frame, slowed like the fish's), at its offset down from where the map has
        it at rest: the scene's, or the tide's now."""
        shift = int(self.t * -water["drift"] * FPS * DRIFT_SCALE)
        phase = (self.stage.x + shift) % 16
        im = water["wide"].crop((phase, 0, phase + W, water["wide"].height))
        img.paste(im, (0, self._overlay_row(water)), im)

    def render(self, now, dt):
        """The next frame, dt seconds on, with the clock showing `now`."""
        self.t += dt
        stage = self.stage
        img = Image.new("RGB", (W, H), stage.sky)  # the level's own sky, as the game draws it
        if stage.backdrop:
            frames, fps = stage.backdrop
            im = frames[int(self.t * fps) % len(frames)].get()
            img.paste(im, (0, 0), im)
        self._update_cast(dt, now)
        cast = [*self.walking_off, *([self.enemy] if self.enemy else [])]
        for e in cast:
            if e.behind_scenery:  # (a net Koopa on the fence's far side: the mesh over it)
                e.draw(img)
        piece = stage.image
        if stage.steps:
            frames, fps = stage.steps
            piece = frames[int(self.t * fps) % len(frames)]
        im = piece.get()
        # donut lifts gone or falling: their cells show the sky (what's behind), and one
        # falling is drawn below its cell, as the game's falls
        gaps = [((d.x0, d.y, d.x1, d.y + 16), d.drop) for d in self.hero.donuts.lifts if d.out]
        falling = [(box, im.crop(box), drop) for box, drop in gaps if drop is not None]
        if gaps:
            im = im.copy()
            for box, _ in gaps:
                im.paste((0, 0, 0, 255 if self.stage.dark else 0), box)
        shaking = [d for d in self.hero.donuts.lifts if d.on > 0]
        behind = img.copy() if shaking else None
        img.paste(im, (0, 0), im)
        if shaking and int(self.t / PANEL_FRAME) % 2:
            # a donut lift he's on shakes (SMB3: 1 px to the left every other frame)
            for d in shaking:
                box = (max(d.x0, 0), d.y, min(d.x1, W), min(d.y + 16, H))
                img.paste(behind.crop(box), box[:2])
                tile = im.crop(box)
                img.paste(tile, (box[0] - 1, d.y), tile)
        for box, tile, drop in falling:
            img.paste(tile, (box[0], box[1] + round(drop)), tile)
        self._paint_water(img)

        for e in cast:
            if not e.behind_scenery:
                e.draw(img)
        pose.draw(self.hero, img)
        for e in cast:
            e.draw_over_hero(img)
        self._draw_water_fx(img)
        for label, x, y, _ in self.popups:
            im = label.get()
            img.paste(im, (int(x), int(y)), im)
        bubble = self.theme.bubble(self.level.game)
        if bubble:
            im = bubble.get()
            for bx, by, age in self.bubbles:
                x = round(bx + 0.8 * math.sin(age * 5) - im.width / 2)
                img.paste(im, (x, round(by - im.height / 2)), im)
        water = stage.overlay
        if water:  # (in front of everything, as the game draws its layer 3)
            self._paint_overlay(img, water)
        drift = stage.drift
        if drift:  # (in front of everything, as the game draws its fish)
            band, speed = drift
            im = band.get()
            x = (
                -(int(self.t * -speed) % im.width)
                if speed < 0
                else int(self.t * speed) % im.width - im.width
            )
            img.paste(im, (x, 0), im)
            img.paste(im, (x + im.width, 0), im)
        if self.fade > 0:  # going dark (the clock stays)
            img = Image.blend(img, Image.new("RGB", (W, H)), self.fade)
        pos = self.clock_pos and (int(self.clock_pos[0]), int(self.clock_pos[1]))
        shown = self.shown or now
        self._draw_clock(img, now.replace(hour=shown.hour, minute=shown.minute), pos)
        return img
