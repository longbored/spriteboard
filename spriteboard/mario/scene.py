"""The Mario theme's scene: the levels, the water, the clock on a stomp, and a frame of each."""

import random

from .. import font
from ..clock import advance, displayed_time
from ..scene import GROUND_Y, WIDER, H, Scene, W
from . import cast as cast_mod
from . import floating, paint, tide
from .climbing import FenceHero, NetHero
from .common import FEET, HERO_W, art_height
from .director import Director
from .donuts import DonutLifts
from .games import tuning
from .hero import Hero
from .playlist import Playlist
from .scene_sets import stretches_of
from .theme import THEME_FILE, Theme

CLOCK_RISE = 12.0  # px/s as the clock floats up out of a stomped enemy
CLOCK_RISE_FAST = 45.0  # out of a fish under his feet, so it doesn't sit on him


class MarioScene(Scene):
    def __init__(
        self,
        cast,
        theme_file=THEME_FILE,
        playlist_file=None,
        games=None,
        level_files=None,
        chaos=False,
        **kw,
    ):
        """playlist_file: where to keep the run through the scenes. chaos: each scene's hero, and
        each enemy, from any of the games. The rest: what to load (theme.Theme). NotEnough if the
        sheets don't make up a scene."""
        super().__init__(**kw)
        self.chaos = chaos
        self.theme = Theme(cast, theme_file, games, level_files)
        self.levels = self.theme.levels
        self.piece_seconds = self.theme.piece_seconds
        self.director = Director(self)
        self.to_change = 60.0
        self.fade, self.fading_in = 0.0, False
        self.popups = []
        self.walking_off = []
        self.bubbles = []
        self.bubble_timer = 1.0
        self.playlist = Playlist(self.levels, self.theme.shuffle, playlist_file)
        self.hero_from = None  # chaos: the game the hero comes from, if not the scene's
        self.hero_pin = None  # chaos: the game the next scene's hero comes from (the tour's)
        self.auto = True  # False (the demo): no enemies arrive and he never leaves
        self.level_i, self.stage_i = self.playlist.first()
        self.heading = 1
        self.clock_pos = None
        self.shown = None  # the time on the clock (it turns over on a stomp)
        self.float_t = 0.0
        self.float_rise = "under"
        self._start_stage()

    @property
    def level(self):
        return self.levels[self.level_i]

    @property
    def stage(self):
        return self.level.stages[self.stage_i]

    @property
    def tune(self):
        """The scene's game's tuning: its water, belts, lifts and star."""
        return tuning(self.level.game)

    @property
    def hero_game(self):
        """The game the hero comes from: the scene's, unless chaos picked another (hero_from)."""
        return self.hero_from or self.level.game

    def _start_stage(self):
        self.on_piece = 0.0
        if self.chaos:
            self.hero_from = self.hero_pin or random.choice(self.theme.games_here)
        stage, game = self.stage, self.hero_game
        looks = self.theme.cast_of(game)
        if stage.climb:
            looks = [look for look in looks if look.climb]
            if not looks:  # no one from his game climbs: the scene's own game's hero
                game = self.level.game
                looks = [look for look in self.theme.cast_of(game) if look.climb]
        weights = [
            self.theme.cast_weights[i] if i < len(self.theme.cast_weights) else 1
            for i in range(len(looks))
        ]
        star = getattr(getattr(self, "hero", None), "star", 0.0)
        stretches = stretches_of(list(stage.walk)) if stage.walk else [(stage.lo, stage.hi)]
        outer_lo, outer_hi = stretches[0][0], stretches[-1][1]
        if WIDER and (outer_lo > 0) != (outer_hi < W - HERO_W):
            # a wide panel has room for a pit or pipe he'd have to cross: on from the clear side
            self.heading = 1 if outer_lo <= 0 else -1
        # a gap in the floor is a drop: he comes on to one stretch, and can jump to another
        stage.lo, stage.hi = stretches[0] if self.heading > 0 else stretches[-1]
        look = random.choices(looks, weights)[0]
        own = tuning(game)
        if stage.climb:
            self.hero = NetHero(look, stage, self.heading, own)
        elif stage.fence and look.climb:
            self.hero = FenceHero(look, stage, self.heading, own)
        else:
            self.hero = Hero(look, stage.lo, stage.hi, self.heading, own, stretches=stretches)
        self.hero.game = game
        last = stretches[-1][1]
        end = stage.floor_end
        if end is None and last < stage.pick_w - HERO_W:
            end = last + FEET[1]  # the floor ends under his front foot
        self.hero.floor_end = end if end is not None and end < W else None
        self.hero.star = star
        if stage.floating:
            self._next_rise()
            self.float_t = random.uniform(0, floating.duration(self._rise))
        water = stage.overlay
        self.hero.water_top = self._floating_top() if stage.floating or water else stage.water_top
        # SMW's layer-3 water pushes him the way it drifts
        if water:
            self.hero.current = water["drift"] * self.tune.CURRENT_SPEED
        self.hero.waterfall = stage.waterfall
        self.hero.ice = stage.ice
        self.hero.belt = stage.belt * self.tune.BELT_SPEED
        self.hero.donuts = DonutLifts(self.hero, stage.donuts, self.tune)
        self.enemy = None
        self.walking_off = []
        game_digits = self.level.game.lower()
        self.digits = game_digits if game_digits in font.HUD else None
        self.director.start_stage()

    def _next_stage(self):
        self.heading = self.hero.exit_dir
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
        """On a floating level, whether the water is in view now."""
        if self.stage.floating:
            return self.water_row < H
        return self.stage.underwater

    @property
    def water_row(self):
        """A floating level's surface as a panel row (negative: above the panel, H or more: below
        it)."""
        if not self.stage.floating:
            return None
        # its own limits, on the map: the panel's top row is the scene's top
        if self.stage.tide:
            return floating.row(
                self._rise,
                self.float_t,
                self.stage.view_top - floating.SURFACE_BASE,
            )
        return floating.row(self._rise, self.float_t)

    @property
    def _rise(self):
        """PosV a game frame."""
        if self.stage.tide:
            return floating.rise_between(*self.stage.tide)
        return floating.rise_to(
            floating.peak_row(self.float_rise, art_height(self.hero.look.stand))
        )

    def _next_rise(self):
        """A tide always goes between its limits."""
        if not self.stage.tide:
            self.float_rise = random.choices(list(floating.RISES), list(floating.RISES.values()))[0]

    def _overlay_row(self, water):
        """The panel row of an SMW water overlay's top (its wave row: the game's swimmable
        surface, SMWDisX bank_00.asm:4219, bank_05.asm:1925). Negative: above the panel."""
        off = (
            tide.offset(water["offset"], *water["tide"], self.on_piece)
            if "tide" in water
            else water["offset"]
        )
        return water["y0"] + off - self.stage.view_top

    def _floating_top(self):
        """Hero.water_top on a floating level or under an SMW overlay: None when the surface is
        below the floor (he's dry)."""
        water = self.stage.overlay
        row = self._overlay_row(water) if water else self.water_row
        # at the blocks' top edge: under his feet
        return float(GROUND_Y - row) if row < GROUND_Y - 1 else None

    def _surface_row(self):
        """None: no water in view."""
        if self.stage.floating:
            return self.water_row if self.underwater else None
        water = self.stage.overlay
        # SMW's: the splash where he goes in; it's not the scene's "underwater"
        if water:
            row = self._overlay_row(water)
            return row if row < GROUND_Y - 1 else None
        return self.stage.surface if self.underwater else None

    @property
    def enemies_wet(self):
        """Whether things on the floor here are in the water (SMB3: not in a waterfall)."""
        return bool(self.underwater) and not self.stage.waterfall

    def use_enemy(self, kind, spec):
        """This enemy as this entry has it (the studio's replay of one being edited)."""
        self.theme.use_enemy(kind, spec)

    def fresh_run(self):
        """A run that goes the same way every time (the studio's replay, tools/impact.py)."""
        self.enemy, self.director.pending, self.walking_off = None, None, []
        self.t, self.popups, self.bubbles, self.bubble_timer = 0.0, [], [], 1.0
        self.clock_pos = None
        self.reset_clock()
        self.on_piece = 0.0
        if self.stage.floating:
            self.float_t, self.float_rise = 0.0, "under"

    def goto(self, level_i, stage_i):
        self.level_i, self.stage_i = level_i, stage_i
        self._start_stage()
        first = self.theme.cast_of(self.hero.game)[0]
        if first.climb or not self.hero.on_net:
            self.hero.look = first
        self.hero.settle()

    def _clock_pop(self, now):
        self.shown = now
        e = self.enemy
        h = e.frame.h
        tw, th = self._clock_size(self._clock_text(now))
        if e.pops_low:
            self.clock_pos = [e.x + 8 - tw / 2, float(H - th - 1)]
            self.clock_rise = CLOCK_RISE_FAST
        else:
            self.clock_pos = [e.x + 8 - tw / 2, min(e.top_y + (h - th) / 2, GROUND_Y - th - 1)]
            self.clock_rise = CLOCK_RISE

    def reset_clock(self):
        """A preview seek invalidates both the digits and any timed arrival."""
        self.shown = self.director.synced = None
        if self.enemy is not None:
            self.enemy.sync_at = None

    def _read_time(self, now):
        """The next minute's deadline, independent of the time still on display."""
        self.to_change = 60 - now.second - now.microsecond / 1e6
        self.shown = displayed_time(now, self.shown, self.clock_max_delay) if self.auto else now
        return advance(now, self.to_change)

    def _update_cast(self, dt, now):
        cast_mod.update(self, dt, now)

    def _bring_one_in(self, dt, now, change, syncing, leaving):
        cast_mod.bring_one_in(self, dt, now, change, syncing, leaving)

    def _act_on(self, event, now):
        cast_mod.act_on(self, event, now)

    def _let_walk_off(self):
        cast_mod.let_walk_off(self)

    def render(self, now, dt):
        self.t += dt
        self._update_cast(dt, now)
        return paint.draw(self, now)
