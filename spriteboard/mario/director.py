"""Who comes in, and when: an enemy from the scene's mix every so often, a 1-up or a star
now and then, and one timed to each minute change."""

import random
from datetime import timedelta

from ..scene import WIDER, W, clamp
from .enemies import SKIP, enemy_class, make_enemy

# The clock only turns over to a new minute when the hero lands on something
# right as the minute changes. Before each minute no new enemies come for a
# while, then one is sent in so the hero, waiting for it, lands on it on time.
SYNC_QUIET = 15  # s before the minute: no more ordinary enemies
SYNC_MARGIN = 0.1  # aim this far after the change, so it never lands early
CATCH = 10  # px from a 1-up when the hero has it


class Director:
    """Sends things in to a MarioScene (as its `enemy`). It picks the kind; the kind's class
    brings itself in (Enemy.arrive), or says why it can't yet: `hold`, `step_aside`, `try_later`."""

    def __init__(self, scene):
        self.scene, self.theme = scene, scene.theme
        self.every = self.theme.enemy_every  # s from one to the next, (least, most)
        self.synced = None  # the minute change an enemy has been sent in for
        # where Bowser's fireballs start (kept while he steps over to a gap)
        self.flame_start = None
        self.chuck_plan = None  # a Chuck's plan, kept while the hero steps over for it

    def start_stage(self):
        """A new scene."""
        # A level can have groups that never meet: one is picked for the scene (Wendy or Lemmy)
        groups = self.scene.level.one_of
        mine = random.choice(groups) if groups else []
        self.left_out = {k for g in groups if g is not mine for k in g}
        self.star_given = False
        self.timer = random.uniform(5, 10)  # s till the next
        self.pending = None  # a kind waiting for the hero to stand still, or make room
        self._put_in_place()

    def _put_in_place(self):
        """What never comes in but may be there as he walks on (a Ninji): as often as its share of
        the mix, with time to see it off before the minute."""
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
        """It comes once the hero is standing still."""
        self.pending = kind

    def step_aside(self, kind, spot):
        """The hero steps over to spot to make room for it, then it comes."""
        hero = self.scene.hero
        if WIDER:
            spot = clamp(spot, hero.stand_min, hero.stand_max)
        hero.step_to(spot)
        self.pending = kind

    def try_later(self):
        """No room for it now: something (maybe it) in a second."""
        self.timer = 1.0

    # --- when ----------------------------------------------------------------------------

    def rest(self):
        """That one's dealt with: a while till the next."""
        self.timer = random.uniform(*self.every)

    def count_down(self, dt):
        """Nothing's on: the next one, when it's time."""
        self.timer -= dt
        if self.scene.hero.star > 0:
            # the star's no fun with nothing to run into
            self.timer = min(self.timer, 1.5)
        if self.timer <= 0:
            self.send()

    @property
    def clearing(self):
        """Something done with is still walking off (a Dry Bones back on its feet, a
        Spiny): nothing new comes in till it's gone (with the star, he's after it)."""
        return self.scene.hero.star <= 0 and any(
            -o.frame.w < o.x < W for o in self.scene.walking_off
        )

    def too_long(self, kind):
        """Whether it would still be about when the quiet spell before the minute starts."""
        return self._takes(kind) > self.scene.to_change - SYNC_QUIET

    def _takes(self, kind):
        enemy = self.theme.enemy_kinds[kind]
        return enemy.cls.takes(enemy.spec, self.scene.tune)

    # --- who -----------------------------------------------------------------------------

    @property
    def weights(self):
        """This scene's enemy mix, less any group left out of it."""
        return {k: w for k, w in self.scene.stage.enemies.items() if k not in self.left_out}

    def send(self, kind=None):
        """Send in this kind, or one picked from the scene's mix (or a 1-up, or the star)."""
        weights = {k: w for k, w in self.weights.items() if not self._cls(k).IN_PLACE}
        if kind is None:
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
        if not self._cls(kind).available(self.scene):
            # it can't come in this scene (no line for a Grinder): something else
            others = {k: w for k, w in weights.items() if self._cls(k).available(self.scene)}
            if not others:
                self.try_later()
                return
            kind = _pick(others)
        frames, faces_left, behavior = self.frames_of(kind)
        enemy = enemy_class(behavior, frames).arrive(self.scene, kind, frames, faces_left, behavior)
        if enemy is not None:
            self.scene.enemy = enemy
            self.pending = None  # (it's here: nothing's waiting on him any more)

    def _for_now(self, weights):
        """The mix, less what doesn't suit: nothing that takes a while to see off (a red
        Paratroopa's three stomps, a slow swimmer's way across) that would still be about in
        the quiet spell ahead of the minute (if nothing's that quick, the quickest), and with
        the star only things on foot, for him to run into."""
        fits = {k: w for k, w in weights.items() if not self.too_long(k)}
        if weights and not fits:
            quickest = min(self._takes(k) for k in weights)
            fits = {k: w for k, w in weights.items() if self._takes(k) == quickest}
        if self.scene.hero.star > 0:
            return {k: w for k, w in fits.items() if self._cls(k).ON_FOOT} or fits
        return fits

    def _cls(self, kind):
        return self.theme.enemy_kinds[kind].cls

    def frames_of(self, kind):
        """(frames, faces_left, behavior) of this kind as it's drawn here: in the
        level's indoor colors indoors, with teal outlines where the scene says so."""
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
        """Whether a 1-up can come in here: not in the water, unless it has colors for
        under water and this is all under water (the seabed, not wading or a waterfall)."""
        one, stage = self.scene.oneup, self.scene.stage
        if one is None:
            return False
        if not self.scene.underwater:
            return True
        return "underwater" in one["looks"] and stage.seabed and not stage.floating

    def send_oneup(self, d=None):
        """A 1-up mushroom sliding in from a side (not where the hero is standing)."""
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
            and scene.to_change > SYNC_QUIET + scene.tune.STAR_TIME + 10
            and any(self._cls(k).ON_FOOT and not self._cls(k).LONG for k in weights)
        )

    def _send_star(self):
        """The star, bouncing in from the side he's not at."""
        star = self.theme.stars[self.scene.level.game]
        self._send_item("star", star["frames"], 1 if self.scene.hero.x > W / 2 else -1, "star")
        self.star_given = True

    def _send_item(self, kind, frames, d, behavior):
        x = -16 if d > 0 else W
        self.scene.enemy = make_enemy(kind, frames, False, x, d, behavior, tune=self.scene.tune)

    # --- the minute change ---------------------------------------------------------------

    def send_for_minute(self, now, change):
        """Send in the enemy for the minute change, once it's time to (asked every frame till
        then). On the hour it's a 1-up instead, caught right as the hour changes."""
        left = (change - now).total_seconds() + SYNC_MARGIN  # until it should land
        on_the_hour = change.minute == 0 and self.oneup_here
        sent = self._oneup_on_time(left) if on_the_hour else self._enemy_on_time(left)
        if sent is None:
            return
        self.synced = change
        if sent is not SKIP:
            self.scene.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)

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
        """An enemy for him to land on `left` s from now; None if it's too soon to send it,
        SKIP if nothing here can be timed (the clock catches up late instead)."""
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
        """What to send in for the minute change: the kind its class would most rather
        time (sync_rank: a walker if the level has any, else a red Paratroopa, a pipe
        Koopaling, its leaping Cheep-Cheeps, a Bullet Bill, a swimmer), or None."""
        ranked = {}
        for k, w in self.weights.items():
            if self._spiky(k) and not self.scene.hero.can("spin"):
                continue  # (landing on one hurts him, where he can't spin-jump: SMB3)
            rank = self._cls(k).sync_rank(self.theme.enemy_kinds[k].behavior)
            if rank is not None:
                ranked.setdefault(rank, {})[k] = w
        if not ranked:
            return None
        kinds = ranked[min(ranked)]
        if min(ranked) == 0:
            # not a Spiny, if there's anything else: timed to the minute, he can't first back
            # off to make room behind it for coming down off its back
            kinds = {k: w for k, w in kinds.items() if not self._spiky(k)} or kinds
        return _pick(kinds)

    def _spiky(self, kind):
        return self.theme.enemy_kinds[kind].spec.get("spiky")


def _pick(weights):
    """One of {kind: how often}."""
    return random.choices(list(weights), list(weights.values()))[0]
