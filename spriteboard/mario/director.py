"""Who comes in, and when: enemies from the scene's mix, a 1-up or star now and then, and one
timed to each minute change."""

import random

from ..clock import advance, seconds_until
from ..scene import WIDER, W, clamp
from .enemies import SKIP, enemy_class, make_enemy
from .enemies.base import own_tune

# The board's schedule, not game physics. Reserve the approach to each minute for
# one timed arrival. The display's separate deadline is clock.max_delay.
MOVE_ON_CLEAR = 30  # s before the minute: don't start leaving the scene after this
CLIMB_CLEAR = 12  # s before the quiet spell needed to start climbing
SYNC_QUIET = 15  # s before the minute on a 64 px scene: no more ordinary enemies
SYNC_HOLD = 7  # s before the minute on a 64 px scene: stop wandering and wait
SYNC_MARGIN = 0.1  # aim this far after the change, so it never lands early
CATCH = 10  # px from a 1-up when the hero has it


def quiet_for(scene):
    """Seconds reserved for the timed arrival. A wider panel needs the extra walk."""
    speed = scene.tune.ENEMY_SPEED
    if getattr(scene, "enemies_wet", False):
        speed *= scene.tune.WATER_PACE
    extra = WIDER / max(speed, 0.1) + WIDER / (2 * max(scene.hero.tune.WALK_SPEED, 0.1))
    return SYNC_QUIET + extra


def hold_for(scene):
    """When he stops wandering. The same slack as on 64 px, after the longer quiet spell."""
    return SYNC_HOLD + quiet_for(scene) - SYNC_QUIET


class Director:
    """Sends things in to a MarioScene (as its `enemy`). The class brings itself in
    (Enemy.arrive), or says why it can't yet: `hold`, `step_aside`, `try_later`."""

    def __init__(self, scene):
        self.scene, self.theme = scene, scene.theme
        self.every = self.theme.enemy_every  # s between enemies, (least, most)
        self.synced = None  # the minute change an enemy has been sent in for
        # where Bowser's fireballs start (kept while he steps over to a gap)
        self.flame_start = None
        self.chuck_plan = None  # kept while the hero steps over for it

    def start_stage(self):
        # a level can have groups that never meet: one is picked per scene (two Koopalings)
        groups = self.scene.level.one_of
        mine = random.choice(groups) if groups else []
        self.left_out = {k for g in groups if g is not mine for k in g}
        self.star_given = False
        self.timer = random.uniform(5, 10)
        self.pending = None
        self._put_in_place()

    def _put_in_place(self):
        """What never comes in but may be there as he walks on (a Ninji), as often as its share
        of the mix."""
        weights = self.weights
        here = {k: w for k, w in weights.items() if self._cls(k).IN_PLACE}
        if (
            here
            and self.scene.auto
            and random.random() < sum(here.values()) / sum(weights.values())
        ):
            kind = _pick(here)
            if not self.too_long(kind):
                self.send(kind)

    # --- what an enemy's class can ask as it comes in ------------------------------------

    def hold(self, kind):
        self.pending = kind

    def step_aside(self, kind, spot):
        hero = self.scene.hero
        if WIDER:
            spot = clamp(spot, hero.stand_min, hero.stand_max)
        hero.step_to(spot)
        self.pending = kind

    def try_later(self):
        self.timer = 1.0

    # --- when ----------------------------------------------------------------------------

    def rest(self):
        self.timer = random.uniform(*self.every)

    def count_down(self, dt):
        self.timer -= dt
        if self.scene.hero.star > 0:
            self.timer = min(self.timer, 1.5)
        if self.timer <= 0:
            self.send()

    @property
    def clearing(self):
        """Something done with is still walking off: nothing new comes in till it's gone (with
        the star, he's after it)."""
        return self.scene.hero.star <= 0 and any(
            -o.frame.w < o.x < W for o in self.scene.walking_off
        )

    @property
    def quiet(self):
        return quiet_for(self.scene)

    def too_long(self, kind):
        """Whether it would still be about when the quiet spell before the minute starts."""
        return self._takes(kind) > self.scene.to_change - quiet_for(self.scene)

    def _takes(self, kind):
        enemy = self.theme.enemy_kinds[kind]
        return enemy.cls.takes(enemy.spec, own_tune(self.scene, enemy.frames))

    # --- who -----------------------------------------------------------------------------

    @property
    def weights(self):
        stage = self.scene.stage
        mix = stage.chaos_enemies if getattr(self.scene, "chaos", False) else stage.enemies
        return {k: w for k, w in mix.items() if k not in self.left_out}

    def send(self, kind=None):
        """Send in this kind, or one picked from the scene's mix (or a 1-up, or the star)."""
        weights = {k: w for k, w in self.weights.items() if not self._cls(k).IN_PLACE}
        hero = self.scene.hero
        if kind is None and hero.on_net:
            weights = self._for_now({k: w for k, w in weights.items() if self._cls(k).on_net})
        elif kind is None:
            if self.oneup_here and random.random() < self.scene.oneup["chance"]:
                self.send_oneup()
                return
            weights = self._for_now(weights)
            if self._star_comes(weights):
                self._send_star()
                return
        if kind is None and not weights:
            self.try_later()
            return
        kind = kind or _pick(weights)
        if not self._can_come(kind):
            others = {k: w for k, w in weights.items() if self._can_come(k)}
            if not others:
                self.try_later()
                return
            kind = _pick(others)
        if hero.on_net and not self._cls(kind).on_net:
            hero.climb_down()
            self.hold(kind)
            return
        frames, faces_left, behavior = self.frames_of(kind)
        enemy = enemy_class(behavior, frames).arrive(self.scene, kind, frames, faces_left, behavior)
        if enemy is not None:
            self.scene.enemy = enemy
            self.pending = None

    def _can_come(self, kind):
        """(where it's all net, only what climbs, whatever the studio's Live tab sends)"""
        cls = self._cls(kind)
        return cls.available(self.scene) and (cls.on_net or not self.scene.stage.climb)

    def _for_now(self, weights):
        """The mix, less what would still be about in the quiet spell before the minute (a red
        Paratroopa's three stomps, a slow swimmer's way across; if all would, the quickest),
        and with the star only what it kills."""
        fits = {k: w for k, w in weights.items() if not self.too_long(k)}
        if weights and not fits:
            quickest = min(self._takes(k) for k in weights)
            fits = {k: w for k, w in weights.items() if self._takes(k) == quickest}
        if self.scene.hero.star > 0:
            return {k: w for k, w in fits.items() if self._star_kills(k)} or fits
        return fits

    def _star_kills(self, kind):
        enemy = self.theme.enemy_kinds[kind]
        return enemy.cls.STAR_HITS and not enemy.spec.get("star_proof")

    def _cls(self, kind):
        return self.theme.enemy_kinds[kind].cls

    def frames_of(self, kind):
        """(frames, faces_left, behavior) of this kind as it's drawn here: in the level's indoor
        colors indoors, with teal outlines where the scene says so."""
        stage, level = self.scene.stage, self.scene.level
        frames, variants, faces_left, behavior = self.theme.enemy_kinds[kind]
        if stage.outlines == "teal" and "teal" in variants:
            frames = variants["teal"]
        elif stage.indoor:
            frames = variants.get(level.indoor_colors, variants.get("underground", frames))
        puff = self.theme.puffs.get(level.game)
        if puff and "poof" not in frames:
            frames = dict(frames, poof=[step[0] for step in puff])
        return frames, faces_left, behavior

    # --- the 1-up and the star -----------------------------------------------------------

    @property
    def oneup_here(self):
        """Not in the water, unless it has underwater colors and this is all under water (the
        seabed, not wading or a waterfall)."""
        one, stage = self.scene.oneup, self.scene.stage
        if one is None or stage.climb:
            return False
        if not self.scene.underwater:
            return True
        return "underwater" in one["looks"] and stage.seabed and not stage.floating

    def send_oneup(self, d=None):
        x = self.scene.hero.x
        if d is None:
            d = 1 if x > W / 2 else -1 if x < 20 else random.choice((-1, 1))
        self._send_item("oneup", self.scene.oneup["frames"], d, "item")

    def _star_comes(self, weights):
        """Whether it's the star this time: one a scene at most, on dry land, with time for it
        before the minute and something on foot for him to run into."""
        scene, star = self.scene, self.theme.stars.get(self.scene.level.game)
        return bool(
            star
            and not scene.underwater
            and not self.star_given
            and scene.hero.star <= 0
            and random.random() < star["chance"]
            and scene.to_change > quiet_for(scene) + scene.tune.STAR_TIME + 10
            and any(self._star_kills(k) and not self._cls(k).LONG for k in weights)
        )

    def _send_star(self):
        star = self.theme.stars[self.scene.level.game]
        self._send_item("star", star["frames"], 1 if self.scene.hero.x > W / 2 else -1, "star")
        self.star_given = True

    def _send_item(self, kind, frames, d, behavior):
        x = -16 if d > 0 else W
        self.scene.enemy = make_enemy(kind, frames, False, x, d, behavior, tune=self.scene.tune)

    # --- the minute change ---------------------------------------------------------------

    def send_for_minute(self, now, change):
        """Send in the enemy for the minute change, once it's time to (asked every frame till then).
        On the hour it's a 1-up instead, caught right as the hour changes."""
        left = seconds_until(now, change) + SYNC_MARGIN
        on_the_hour = change.minute == 0 and self.oneup_here
        sent = self._oneup_on_time(left) if on_the_hour else self._enemy_on_time(left)
        if sent is None:
            return
        self.synced = change
        if sent is not SKIP:
            self.scene.enemy.sync_at = advance(change, SYNC_MARGIN)

    def _oneup_on_time(self, left):
        """The 1-up, for him to have `left` s from now; None if it's too soon to send it."""
        x = self.scene.hero.x
        sides = [(1, x + 16), (-1, W - x)]  # (the way it would come, how far to him)
        ok = [side for side in sides if side[1] >= CATCH + 12] or sides
        d, dist = min(ok, key=lambda side: side[1])
        if left > (dist - CATCH) / self.scene.tune.ITEM_SPEED:
            return None
        self.send_oneup(d)
        return self.scene.enemy

    def _enemy_on_time(self, left):
        """None if too soon, SKIP if nothing here can be timed (the clock catches up late
        instead)."""
        kind = self._kind_to_time()
        if kind is None:
            return SKIP
        frames, faces_left, behavior = self.frames_of(kind)
        enemy = enemy_class(behavior, frames).arrive_on_time(
            self.scene, kind, frames, faces_left, behavior, left
        )
        if enemy is not None and enemy is not SKIP:
            self.scene.enemy = enemy
        return enemy

    def _kind_to_time(self):
        """sync_rank: a walker if the level has any, else a red Paratroopa, a pipe Koopaling,
        leaping Cheep-Cheeps, a Bullet Bill, a swimmer."""
        ranked = {}
        for k, w in self.weights.items():
            if self._spiky(k) and not self.scene.hero.can("spin"):
                continue  # landing on one hurts him where he can't spin-jump (SMB3)
            rank = self._cls(k).sync_rank(self.theme.enemy_kinds[k].behavior)
            if self.scene.stage.climb:
                rank = 0
            if rank is not None:
                ranked.setdefault(rank, {})[k] = w
        if not ranked:
            return None
        kinds = ranked[min(ranked)]
        if min(ranked) == 0:
            # not a Spiny if there's anything else: timed to the minute, he can't first back off to
            # make room for coming down off its back
            kinds = {k: w for k, w in kinds.items() if not self._spiky(k)} or kinds
        return _pick(kinds)

    def _spiky(self, kind):
        return self.theme.enemy_kinds[kind].spec.get("spiky")


def _pick(weights):
    return random.choices(list(weights), list(weights.values()))[0]
