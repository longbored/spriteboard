"""The Mario theme's scene: the levels and their scenes, sending enemies in, the
minute sync, and moving on from scene to scene."""

import json
import logging
import math
import random
from datetime import timedelta
from pathlib import Path

from PIL import Image

from .. import font
from ..scene import GROUND_Y, H, Scene, W, clamp
from . import floating, tide
from .common import (
    FPS,
    HERO_W,
    PANEL_FRAME,
    art_height,
    edge_gap,
    frames,
    minute_of,
)
from .enemies import SKIP, enemy_class, make_enemy
from .games import tuning
from .hero import Hero
from .theme import THEME_FILE, Theme
from .tiles import DRIFT_SCALE

log = logging.getLogger(__name__)

CLOCK_RISE = 12.0  # px/s as the clock floats up out of a stomped enemy
CLOCK_RISE_FAST = 45.0  # ...out of a fish under the hero's feet, so it doesn't sit on him
# s to black, and back, leaving by a door or pipe (SMW: 15 steps, one every 2 frames)
FADE_TIME = 0.5
# The clock only turns over to a new minute when the hero lands on something
# right as the minute changes. Before each minute no new enemies come for a
# while, then one is sent in so the hero, waiting for it, lands on it on time.
SYNC_QUIET = 15  # s before the minute: no more ordinary enemies
SYNC_HOLD = 7  # s before: the hero stops wandering and waits
SYNC_LATE = 6  # s after the minute: show it anyway if nothing was stomped
RIDE_OFF = 1 / 3  # of a scene's time before he may ride a Para-Beetle off it, to the next
SYNC_MARGIN = 0.1  # aim this far after the change, so it never lands early
CATCH = 10  # px apart when the hero has it
LABEL_RISE = 12.0  # px/s for the "1UP" that floats up from it
BUBBLE_RISE = 14.0  # px/s for an air bubble rising underwater


class MarioScene(Scene):
    def __init__(
        self, cast, theme_file=THEME_FILE, playlist_file=None, games=None, level_files=None, **kw
    ):
        """playlist_file: where to keep the shuffled run through the scenes, so a
        restart carries on with it instead of starting a fresh shuffle.
        The rest: what to load (theme.Theme). NotEnough if the sheets here don't make up a scene."""
        super().__init__(**kw)
        self.base_clock_size = self.clock_size
        self.theme = Theme(cast, theme_file, games, level_files)
        self.levels = self.theme.levels
        # (the tools set their own pace)
        self.piece_seconds, self.enemy_every = self.theme.piece_seconds, self.theme.enemy_every
        self.to_change = 60.0  # s till the next minute change
        self.fade, self.fading_in = 0.0, False  # to black, leaving by a door or pipe
        self.popups = []  # "1UP"s floating up: [sprite, x, y, seconds left]
        self.walking_off = []  # Dry Bones back on their feet, walking off (harmless now)
        self.bubbles = []  # underwater: air from the hero, [x, y, age]
        self.bubble_timer = 1.0
        self.playlist_file = playlist_file
        self.playlist, self.seen = self._load_playlist()
        self.auto = True  # False (the demo): no enemies arrive and the hero never leaves
        self.level_i = self.stage_i = self.turn = 0
        # which way the hero walked off the last scene, so on to this one
        self.heading = 1
        if self.theme.shuffle:
            self.level_i, self.stage_i = self._from_playlist()
        self.clock_pos = None  # None: the corner; else [x, y] while it floats up
        self.shown = None  # the time on the clock (it turns over on a stomp)
        self.synced = None  # the minute change an enemy has been sent in for
        # where Bowser's fireballs start (kept while he steps over to a gap)
        self.flame_start = None
        self.chuck_plan = None  # a Chuck's plan, kept while the hero steps over for it
        # a floating level: how far into this rise and fall the water is (s, floating.py)
        self.float_t = 0.0
        self.float_rise = "under"  # and how high this one goes (floating.RISES)
        self._start_piece()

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

    def _start_piece(self):
        stage, game = self.stage, self.level.game
        looks = self.theme.cast_of(game)
        weights = [
            self.theme.cast_weights[i] if i < len(self.theme.cast_weights) else 1
            for i in range(len(looks))
        ]
        # what's left of a star carries on
        star = getattr(getattr(self, "hero", None), "star", 0.0)
        self.hero = Hero(
            random.choices(looks, weights)[0], stage.lo, stage.hi, self.heading, self.tune
        )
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
        self.hero.donuts = list(stage.donuts)
        self.enemy = None
        self.walking_off = []
        self.star_given = False
        # the game's own digits for the clock (SMW's HUD, SMB1's and SMB3's font)
        game_digits = self.level.game.lower()
        self.clock_size = game_digits if game_digits in font.HUD else self.base_clock_size
        # A level can have groups that never meet: one is picked for the scene (Wendy or Lemmy)
        groups = self.level.one_of
        mine = random.choice(groups) if groups else []
        self.left_out = {k for g in groups if g is not mine for k in g}
        self.enemy_timer = random.uniform(5, 10)
        self.on_piece = 0.0
        self.pending = None  # a hopper waiting for the hero to make room

    def _scene_keys(self):
        return {
            stage.key: (li, pi)
            for li, lv in enumerate(self.levels)
            for pi, stage in enumerate(lv.stages)
        }

    def _load_playlist(self):
        """The saved run through the scenes, as (level, piece) pairs: those still
        to come and those seen. Scenes added since are slipped in among those to come."""
        if not self.playlist_file:
            return [], set()
        keys = self._scene_keys()
        try:
            saved = json.loads(Path(self.playlist_file).read_text())
            left = [keys[tuple(k)] for k in saved["left"] if tuple(k) in keys]
            seen = {keys[tuple(k)] for k in saved["seen"] if tuple(k) in keys}
        except (OSError, ValueError, KeyError, TypeError):
            return [], set()
        for new in set(keys.values()) - set(left) - seen:
            left.insert(random.randint(0, len(left)), new)
        return left, seen

    def _save_playlist(self):
        if not self.playlist_file:
            return

        def key(lp):
            return self.levels[lp[0]].stages[lp[1]].key

        path = Path(self.playlist_file)
        tmp = path.with_name(path.name + ".tmp")
        try:
            tmp.write_text(
                json.dumps(
                    {
                        "left": [key(lp) for lp in self.playlist],
                        "seen": [key(lp) for lp in self.seen],
                    }
                )
            )
            tmp.replace(path)
        except OSError:
            pass  # only means a restart reshuffles

    def _from_playlist(self):
        """The next scene from a shuffled run through every level's scenes: none
        comes round again until all the others have been."""
        if not self.playlist:
            every = [(li, pi) for li, lv in enumerate(self.levels) for pi in range(len(lv.stages))]
            random.shuffle(every)
            # no scene twice in a row across runs
            if len(every) > 1 and every[-1] == (self.level_i, self.stage_i):
                every[-1], every[0] = every[0], every[-1]
            self.playlist = every  # drawn from the end
            self.seen = set()  # a new run
        lp = self.playlist.pop()
        self.seen.add(lp)
        self._save_playlist()
        return lp

    def _next_piece(self):
        self.turn += 1
        self.heading = self.hero.exit_dir  # off the left, so on from the right (and vice versa)
        if self.theme.shuffle:
            self.level_i, self.stage_i = self._from_playlist()
        else:
            self.stage_i += 1
            if self.stage_i >= len(self.level.stages):
                self.stage_i = 0
                self.level_i = (self.level_i + 1) % len(self.levels)
        self._start_piece()

    @property
    def oneup(self):
        """This level's game's 1-up mushroom (and its "1UP"), or None: in the scene's colors
        (underground, castle or under water) where its sheet has them."""
        where = "underwater" if self.underwater else "underground" if self.stage.indoor else None
        return self.theme.oneup_for(self.level.game, where)

    @property
    def oneup_here(self):
        """Whether a 1-up can come in here: not in the water, unless it has colors for
        under water and this is all under water (the seabed, not wading or a waterfall)."""
        one = self.oneup
        if one is None:
            return False
        if not self.underwater:
            return True
        return "underwater" in one["looks"] and self.stage.seabed and not self.stage.floating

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
                self.stage.top - floating.SURFACE_BASE,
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
        return water["y0"] + off - self.stage.top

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
        self.enemy, self.pending, self.walking_off = None, None, []
        self.t, self.popups, self.bubbles, self.bubble_timer = 0.0, [], [], 1.0
        self.clock_pos = self.shown = None
        self.on_piece = 0.0
        if self.stage.floating:
            # (the water at rest, the game's rise next)
            self.float_t, self.float_rise = 0.0, "under"

    def goto(self, level_i, stage_i):
        """Show this piece now, with the hero already on it (for the demo)."""
        self.level_i, self.stage_i = level_i, stage_i
        self._start_piece()
        self.hero.look = self.theme.cast_of(self.level.game)[0]  # always Mario here
        self.hero.x, self.hero.state, self.hero.timer = self.hero.enter_to, "idle", 2.0

    def _spawn_oneup(self, d=None):
        """A 1-up mushroom sliding in from a side (not where the hero is standing)."""
        if d is None:
            d = 1 if self.hero.x > W / 2 else -1 if self.hero.x < 20 else random.choice((-1, 1))
        x = -16 if d > 0 else W
        self.enemy = make_enemy("oneup", self.oneup["frames"], False, x, d, "item", tune=self.tune)

    # --- what an enemy's class can ask of the scene as it comes in -------------------

    def hold(self, kind):
        """It comes once the hero is standing still."""
        self.pending = kind

    def step_aside(self, kind, spot):
        """The hero steps over to spot to make room for it, then it comes."""
        self.hero.step_to(spot)
        self.pending = kind

    def try_later(self):
        """No room for it now: something (maybe it) in a second."""
        self.enemy_timer = 1.0

    @property
    def _clearing(self):
        """Something done with is still walking off (a Dry Bones back on its feet, a
        Spiny): nothing new comes in till it's gone (with the star, he's after it)."""
        return self.hero.star <= 0 and any(-o.frame.w < o.x < W for o in self.walking_off)

    @property
    def weights(self):
        """This scene's enemy mix, less any group left out of it."""
        return {
            k: w for k, w in self.stage.enemies.items() if k not in getattr(self, "left_out", ())
        }

    def _spawn(self, kind=None):
        weights = self.weights
        if kind is None and self.oneup_here and random.random() < self.oneup["chance"]:
            self._spawn_oneup()
            return
        star = self.theme.stars.get(self.level.game)
        if kind is None:
            # nothing that takes a while to see off (a red Paratroopa's three stomps, a slow
            # swimmer's way across) that would still be about in the quiet spell ahead of the
            # minute; if nothing's that quick, the quickest
            fits = {k: wt for k, wt in weights.items() if not self._too_long(k)}
            if not fits:
                quickest = min(self._takes(k) for k in weights)
                fits = {k: wt for k, wt in weights.items() if self._takes(k) == quickest}
            weights = fits
        if kind is None and self.hero.star > 0:
            # with the star: only things on foot, for him to run into
            walkers = {k: wt for k, wt in weights.items() if self._class_of(k).ON_FOOT}
            weights = walkers or weights
        if (
            kind is None
            and star
            and not self.underwater
            and not self.star_given
            and self.hero.star <= 0
            and random.random() < star["chance"]
            and self.to_change > SYNC_QUIET + self.tune.STAR_TIME + 10
            and any(self._class_of(k).ON_FOOT and not self._class_of(k).LONG for k in weights)
        ):
            # the star, bouncing in from the side he's not at
            d = 1 if self.hero.x > W / 2 else -1
            self.enemy = make_enemy(
                "star", star["frames"], False, -16 if d > 0 else W, d, "star", tune=self.tune
            )
            self.star_given = True  # (one a scene at most)
            return
        if not weights:
            return
        kind = kind or random.choices(list(weights), list(weights.values()))[0]
        frames, faces_left, behavior = self.frames_of(kind)
        cls = enemy_class(behavior, frames)
        if not cls.available(self):
            # it can't come in this scene (no line for a Grinder): something else
            others = {k: w for k, w in weights.items() if self._class_of(k).available(self)}
            if not others:
                self.enemy_timer = 1.0
                return
            kind = random.choices(list(others), list(others.values()))[0]
            frames, faces_left, behavior = self.frames_of(kind)
            cls = enemy_class(behavior, frames)
        e = cls.arrive(self, kind, frames, faces_left, behavior)
        if e is not None:
            self.enemy = e
            self.pending = None  # (it's here: nothing's waiting on him any more)

    def frames_of(self, kind):
        """(frames, faces_left, behavior) of this kind as it's drawn here: in the
        level's indoor colors indoors, with teal outlines where the scene says so."""
        frames, variants, faces_left, behavior = self.theme.enemy_kinds[kind]
        if self.stage.outlines == "teal" and "teal" in variants:
            frames = variants["teal"]
        elif self.stage.indoor:
            frames = variants.get(self.level.indoor_colors, variants.get("underground", frames))
        puff = self.theme.puffs.get(self.level.game)
        if puff and "poof" not in frames:
            frames = dict(frames, poof=[step[0] for step in puff])
        return frames, faces_left, behavior

    def _class_of(self, kind):
        return self.theme.enemy_kinds[kind].cls

    def _takes(self, kind):
        return self._class_of(kind).takes(self.theme.enemy_kinds[kind].spec, self.tune)

    def _too_long(self, kind):
        """Whether it would still be about when the quiet spell before the minute starts."""
        return self._takes(kind) > self.to_change - SYNC_QUIET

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

    def _sync_kind(self):
        """What to send in for the minute change: the kind its class would most rather
        time (sync_rank: a walker if the level has any, else a red Paratroopa, a pipe
        Koopaling, its leaping Cheep-Cheeps, a Bullet Bill, a swimmer), or None."""
        ranked = {}
        for k, w in self.weights.items():
            if self.theme.enemy_kinds[k].spec.get("spiky") and not self.hero.can("spin"):
                continue  # (landing on one hurts him, where he can't spin-jump: SMB3)
            rank = self._class_of(k).sync_rank(self.theme.enemy_kinds[k].behavior)
            if rank is not None:
                ranked.setdefault(rank, {})[k] = w
        if not ranked:
            return None
        kinds = ranked[min(ranked)]
        if min(ranked) == 0:
            # not a Spiny, if there's anything else: timed to the minute, he can't first back
            # off to make room behind it for coming down off its back
            kinds = {
                k: w for k, w in kinds.items() if not self.theme.enemy_kinds[k].spec.get("spiky")
            } or kinds
        return random.choices(list(kinds), list(kinds.values()))[0]

    def _send_for_minute(self, now, change):
        """Send in the enemy for the minute change, if it's time; True once sent (or if
        nothing can be timed to it). On the hour it's a 1-up instead, caught right as
        the hour changes."""
        if change.minute == 0 and self.oneup_here:
            hx = self.hero.x
            sides = [(-1, hx + 16), (1, W - hx)]
            ok = [sd for sd in sides if sd[1] >= CATCH + 12] or sides
            side, dist = min(ok, key=lambda sd: sd[1])
            left = (change - now).total_seconds() + SYNC_MARGIN
            if left > (dist - CATCH) / self.tune.ITEM_SPEED:
                return False
            self._spawn_oneup(1 if side < 0 else -1)
            self.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)
            return True
        kind = self._sync_kind()
        if kind is None:
            return True
        frames, faces_left, behavior = self.frames_of(kind)
        left = (change - now).total_seconds() + SYNC_MARGIN  # until it should land
        e = enemy_class(behavior, frames).arrive_on_time(
            self, kind, frames, faces_left, behavior, left
        )
        if e is SKIP:
            return True
        if e is None:
            return False
        self.enemy = e
        e.sync_at = change + timedelta(seconds=SYNC_MARGIN)
        return True

    def _update_cast(self, dt, now):
        self.on_piece += dt
        if self.stage.floating:
            self.float_t += dt
            if self.float_t >= floating.duration(self._rise):  # back at rest: the next rise
                self.float_t -= floating.duration(self._rise)
                self._next_rise()
        change = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        to_change = self.to_change = (change - now).total_seconds()
        # The clock turns over when something is stomped on the minute; if that
        # somehow didn't happen, it catches up a few seconds late rather than stay wrong.
        if (
            self.shown is None
            or not self.auto
            or (minute_of(self.shown) != minute_of(now) and now.second >= SYNC_LATE)
        ):
            self.shown = now
        syncing = self.auto and to_change < SYNC_QUIET and self.synced != change
        self.hero.hurry = syncing
        # a Para-Beetle ridden up to the panel's top: on off it to the next scene, once this one's been
        # up a while (RIDE_OFF of its time) and well clear of the minute (else he hops off it)
        self.hero.ride_off = (
            self.auto and self.on_piece > self.piece_seconds * RIDE_OFF and to_change > 30
        )
        self.hero.hold = self.auto and (
            (syncing and to_change < SYNC_HOLD)
            or (self.enemy is not None and self.enemy.sync_at is not None and not self.enemy.popped)
        )
        # Walk off to the next scene only well clear of a minute change.
        leaving = (
            self.auto
            and self.on_piece > self.piece_seconds
            and to_change > 30
            and not self.hero.donut_out
        )
        self.hero.donut_quiet = self._donut_quiet(syncing, leaving)
        for e in self.walking_off:
            self._keep_up(e)
            e.update(dt)
        self.walking_off = [e for e in self.walking_off if not e.gone]
        if self.enemy and self.enemy.done:
            # Walks off away from the hero, and no longer holds up the next enemy.
            self.enemy.dir = 1 if self.enemy.x > self.hero.x else -1
            self.walking_off.append(self.enemy)
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
        if self.enemy:
            self.enemy.hero_x, self.enemy.hero_dir, self.enemy.hero_lift = (
                self.hero.x,
                self.hero.dir,
                self.hero.lift,
            )
            self.enemy.wind_down = syncing or (
                self.auto and self.on_piece > self.piece_seconds and to_change > 30
            )
            self.enemy.hero_h = art_height(self.hero.look.stand)
            self.enemy.hero = self.hero
            self._keep_up(self.enemy)
            self.enemy.update(dt)
            if self.enemy.gone:
                if self.enemy.state == "puff" and self.enemy.clock_after:
                    self._clock_pop(now)
                self.enemy = None
                self.enemy_timer = random.uniform(*self.enemy_every)
        elif (
            self.pending
            and self.hero.state == "idle"
            and not syncing
            and not self._clearing
            and not self.hero.donut_out
        ):
            if (
                self.auto
                and self.pending in self.theme.enemy_kinds
                and self._too_long(self.pending)
            ):
                # (too near the minute now for its three stomps; with the board's own enemies off,
                # as on a tour, no minute to keep clear)
                self.pending = None
            else:
                self._spawn(self.pending)
        elif (
            syncing and not self.hero.donut_out
        ):  # (a donut lift that's gone: nothing till it's back)
            if not self.hero.busy and self._send_for_minute(now, change):
                self.synced = change
        elif (
            self.auto
            and not leaving
            and not self.hero.busy
            and not self._clearing
            and not self.hero.donut_out
        ):
            self.enemy_timer -= dt
            if self.hero.star > 0:
                # the star's no fun with nothing to run into
                self.enemy_timer = min(self.enemy_timer, 1.5)
            if self.enemy_timer <= 0:
                self._spawn()
        e = self.enemy
        if e and e.sync_at and not e.popped:
            until = (e.sync_at - now).total_seconds()
            # late: by the time he has to take off, it won't be near enough (he goes to meet it)
            e.late, e.t_off = False, None
            if e.state == "walk" and not e.still:
                t_off = e.t_off = max(until - self.hero.contact_time(e.lift + e.height), 0.0)
                # (on a belt he's carried along meanwhile, standing: Hero.belt_drift)
                e.late = edge_gap(
                    self.hero.x + self.hero.belt_drift(t_off), e.x + e.v * t_off, e.frame.w
                ) > (
                    self.hero.takeoff_gap(e.lift + e.height, e.frame.w, self.hero._approach(e)) + 1
                )
            if (
                e.state == "walk"
                and self.hero.state == "watch"
                and (e.still or not e.hover)
                and until <= self.hero.contact_time(e.lift + e.height)
                # (if it's late, he waits for it to come to him)
                and self.hero.in_reach(e)
            ):
                self.hero.state, self.hero.air_t = "jump", 0.0  # timed to land on the minute
                self.hero.jump_h, self.hero.hurdle = e.lift + e.height, False
                self.hero.pick_spin(e)
                self.hero._note_takeoff(
                    edge_gap(self.hero.x, e.x, e.frame.w),
                    e,
                    timed=f"Timed to the minute: takes off {until:.2f} s before it changes, "
                    f"the time his jump takes to come down on it",
                )
            elif e.state == "path" and until <= 0:
                e.popped = True  # the seabed: it drops the time
                self._clock_pop(now)
        self.hero.others = self.walking_off
        self.hero.exits = self.stage.exits_in_view()
        if (self.stage.floating or self.stage.overlay) and not self.hero.airborne:
            # the water's surface where it is this frame (in a jump, where it was as he set off:
            # the way he worked out to go is the way he goes, the water rising or not)
            self.hero.water_top = self._floating_top()
        event = self.hero.update(dt, self.enemy, leaving and not self.enemy)
        e = self.enemy
        if e and e.state == "item" and abs(e.x - self.hero.x) < CATCH and self.hero.lift < 6:
            label = self.oneup["label"]
            self.popups.append([label, e.x + 8 - label.w / 2, GROUND_Y - 16 - label.h - 2, 1.0])
            if e.sync_at:
                self._clock_pop(now)  # the new hour comes with it
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
            event = None
        if event == "stomp":
            self.hero.extra_clear = 0
            e = self.enemy
            # a Rex's second stomp doesn't pop the clock again
            first = not e.hit
            e.popped = e.hit = True
            clock = e.stomped_by(self.hero)  # what it does, and where he bounces
            if self.hero.notes is not None:
                self._note_stomp(e)
            if clock == "after":
                e.clock_after = first  # the clock comes out as its smoke clears
            elif first:
                self._clock_pop(now)
            if clock == "walks_off":
                self.walking_off.append(e)  # (a Spiny: on it walks, done with)
                self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
        elif event == "star":
            # his for a while, but over well before the next minute's enemy comes
            self.hero.star = max(3.0, min(self.tune.STAR_TIME, self.to_change - SYNC_QUIET - 1))
            self.enemy, self.enemy_timer = None, 1.0
        elif event == "starkill":
            p = self.hero.prey
            first = not p.hit
            p.hit = p.popped = True
            p.star_hit(1 if p.x > self.hero.x else -1)
            if p is self.enemy and first:
                self._clock_pop(now)
        elif event == "kick":
            self.enemy.kicked_by(self.hero)
        self._update_clock(dt, now)
        for p in self.popups:
            p[2] -= LABEL_RISE * dt
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]
        self._update_bubbles(dt)

    def _donut_quiet(self, syncing, leaving):
        """Whether he may let a donut lift fall (Hero.donut_quiet): nothing's about or coming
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
            and self.pending is None
            and self.hero.star <= 0
            and self.enemy_timer > cut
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
            h._note(
                f"Stomped: {how}, falling at the game's {t.GRAVITY:.0f} px/s/s",
                ("setting", "stomped") if e.spec.get("stomped") else None,
                ("tune", "GRAVITY"),
            )
        elif e.state == "squished":
            h._note(f"Stomped flat: it's gone after {t.SQUISH_TIME} s", ("tune", "SQUISH_TIME"))
        elif e.state == "puff":
            h._note("Spin-jumped on: gone in a puff of smoke")
        else:
            h._note(f"Stomped: now it's {e.state}")
        if h.spin_drop:
            return
        rise = t.BOUNCE_RISE if h.away is not None else min(t.BOUNCE_RISE, h.clearance + 1)
        h._note(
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
        if self.hero.offstage:
            self._next_piece()
        elif self.hero.gone_in:
            # down a pipe or through a door: the screen goes dark, then on to the next scene
            self.fade = min(1.0, self.fade + dt / FADE_TIME)
            if self.fade >= 1.0:
                self._next_piece()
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
        gaps = [
            ((x0, y, x1, y + 16), self.hero.lift_drop(i))
            for i, (x0, x1, y) in enumerate(self.stage.donuts)
            if self.hero.lift_drop(i) is not None or self.hero.lift_gone(i) is not None
        ]
        falling = [(box, im.crop(box), drop) for box, drop in gaps if drop is not None]
        if gaps:
            im = im.copy()
            for box, _ in gaps:
                im.paste((0, 0, 0, 255 if self.stage.dark else 0), box)
        shaking = [d for d, t in zip(self.stage.donuts, self.hero.donut_t, strict=False) if t > 0]
        behind = img.copy() if shaking else None
        img.paste(im, (0, 0), im)
        if shaking and int(self.t / PANEL_FRAME) % 2:
            # a donut lift he's on shakes (SMB3: 1 px to the left every other frame)
            for x0, x1, y in shaking:
                box = (max(x0, 0), y, min(x1, W), min(y + 16, H))
                img.paste(behind.crop(box), box[:2])
                tile = im.crop(box)
                img.paste(tile, (box[0] - 1, y), tile)
        for box, tile, drop in falling:
            img.paste(tile, (box[0], box[1] + round(drop)), tile)
        self._paint_water(img)

        for e in cast:
            if not e.behind_scenery:
                e.draw(img)
        self.hero.draw(img)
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
