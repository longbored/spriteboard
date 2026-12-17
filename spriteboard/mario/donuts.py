"""Donut lifts (SMB3): which he's on and for how long, falling and coming back, and how he
keeps off ones about to fall.

A lift he's been on for tune.DONUT_TIME without a break (stepping or hopping off starts that
again) falls, in the game, and here: always, whatever's about. He steps off them as he goes, at
a run, onto ones he isn't on (or the floor, walking about), however he's standing. Where there's
no floor, only lifts, he keeps them up without pacing from one to the next: runs to one well
along, a little hop where he is, or, penned in between gone ones, a running jump over one (as
high as SMB3's full jump: off the top of the panel for a moment). Of those he gets on, LET_GO of
them (and only with nothing about: `quiet`) he lets fall: he stays on till it starts to, and
hops off as it does. A lift that's fallen is gone: he never stands over it, nor walks onto it (he
turns back at its edge, or jumps over it), and no enemy comes till it's back, DONUT_BACK later,
once he's off that spot."""

import math
import random
from dataclasses import dataclass

from ..scene import H, clamp
from .common import FEET, SAFE_GAP, edge_gap

# s to spare: he steps off one in time to be off it this long before tune.DONUT_TIME (a skid
# he's in the middle of, 0.2 s, and the panel's frames)
SPARE = 0.25
STEP = 20  # px at most he has to step, to be off the ones he's on (from straddling two)
FRESH = 0.25  # ...onto ones he's been on less than this of DONUT_TIME (or off them)
# px still clear of a walker timed to the minute, when he takes off for it, he'll step off one
# towards
NEAR = 3
LET_GO = 0.15  # chance one he gets on is one he lets fall (when nothing's about: `quiet`)
HOP_UP = 8  # px up at least a hop off one goes (higher only as far as needs to get him across)
# px up at most a running jump over a gone one goes (SMB3's full jump, A held: 70.7 px; off the
# top of the panel for a moment), so how far across one gets him
LEAP_UP = 70
# px of his walk at least, with only lifts in it, he keeps to; less, and he jumps over a gone one
# to more room (or the floor) when he can
ROOM = 40
STILL = 0.3  # chance, on lifts with no floor to go to, he hops where he is to keep one up
FAR = 24  # px along at least he runs to, on lifts with no floor (not the next one over)
PAUSE = 0.2  # s he's on one before he moves on, on lifts with no floor


@dataclass
class Lift:
    """One donut lift, in the floor from x0 to x1 with its top at y."""

    x0: int
    x1: int
    y: int
    on: float = 0.0  # s he's been on it, this time (0 off it)
    let_go: bool = False  # he's to stay on it and let it fall (rolled as he gets on it)
    drop: float | None = None  # px it's down so far, while it falls
    speed: float = 0.0  # ...px/s down
    gone: float | None = None  # s since it fell below the panel (it's back at DONUT_BACK)

    @property
    def out(self):
        """It's falling or gone."""
        return self.drop is not None or self.gone is not None

    @property
    def span(self):
        """The stretch of his x (a <= x < b) where his feet are over it."""
        return self.x0 - (FEET[1] - 1), self.x1 - FEET[0]

    def under(self, x):
        """Whether his feet are on it (or over it), standing at x."""
        return int(x) + FEET[0] < self.x1 and int(x) + FEET[1] > self.x0  # (where he's drawn)

    def start_to_fall(self):
        self.let_go, self.on = False, 0.0
        self.drop = self.speed = 0.0

    def fall(self, dt, tune, x):
        """Falling as SMB3's do (2/16 px a frame more each frame, at most $41/16 a frame), till
        it's below the panel: then gone, and back once DONUT_BACK s are up and he (at x) is off
        that spot (the game never brings one back: this is the panel's own)."""
        if self.drop is not None:
            self.speed = min(self.speed + tune.DONUT_GRAVITY * dt, tune.DONUT_FALL_CAP)
            self.drop += self.speed * dt
            if self.y + self.drop >= H:
                self.drop, self.gone = None, 0.0
        if self.gone is not None:
            self.gone += dt
            a, b = self.span
            if self.gone >= tune.DONUT_BACK and not a <= x < b:
                self.gone = None


def clear_of(enemy, x):
    """Whether a spot at x is clear of what's coming (SAFE_GAP from an enemy on the panel)."""
    return (
        enemy is None
        or not enemy.on_screen
        or enemy.done
        or edge_gap(x, enemy.x, enemy.frame.w) >= SAFE_GAP
    )


def timed(enemy):
    """Whether it's a walker timed to the minute, still to be stomped."""
    return (
        enemy is not None
        and enemy.sync_at is not None
        and not enemy.popped
        and enemy.state == "walk"
    )


def keep_from(enemy, gap):
    """px he keeps from it, stepping off a lift: gap; or, from a walker timed to the minute, only
    what it'll close before he takes off for it, and NEAR more (so he steps towards it, to meet
    it on time, rather than away, and later still)."""
    if timed(enemy) and enemy.t_off is not None:
        return min(gap, abs(enemy.v) * enemy.t_off + NEAR)
    return gap


class DonutLifts:
    """The donut lifts in the floor he's on (often none), and what he does about them."""

    def __init__(self, hero, places=()):
        """places: [(x0, x1, y of its top), ...] on the panel, as Stage.donuts has them."""
        self.hero = hero
        self.lifts = [Lift(*place) for place in places]
        # nothing's about, or coming (the scene says each frame): he may let one fall
        self.quiet = False
        self.to = None  # where he's stepping to, to get off the one he's been on
        self.hops = 0  # little hops where he is in a row, on lifts with no floor
        self.hop_next = False  # ...he's to hop next there, once he's stood a moment

    # --- what's where ----------------------------------------------------------------

    def at(self, x):
        """The lifts his feet are on, standing at x."""
        return [d for d in self.lifts if d.under(x)]

    @property
    def out(self):
        """One is falling or gone: nothing new comes in till it's back."""
        return any(d.out for d in self.lifts)

    def over_hole(self, x):
        """Whether standing at x, his feet are over one that's gone or falling."""
        return any(a <= x < b for a, b in self._holes())

    def within(self, lo, hi):
        """What of lo to hi he can walk to from where he is: short of any that's gone or falling
        (he turns back at its edge)."""
        x = self.hero.x
        for a, b in self._holes():
            if b <= x:
                lo = max(lo, b)
            elif a > x:
                hi = min(hi, a)
        return lo, hi

    def _holes(self):
        """The stretches of x where his feet are over one that's gone or falling."""
        return [d.span for d in self.lifts if d.out]

    def _worn(self, x):
        """Whether, standing at x, he'd be on one he's been on for long."""
        return any(d.on >= FRESH * self.hero.tune.DONUT_TIME for d in self.at(x))

    @property
    def _longest(self):
        """s he's been on the one he's been on longest."""
        return max((d.on for d in self.lifts), default=0.0)

    def _walk_spots(self):
        """The spots (whole px) in his walk, from where he is."""
        lo, hi = self.hero.walk_span()
        return range(math.ceil(lo), math.floor(hi) + 1)

    def _floor_spots(self):
        """...where his feet are on no lift."""
        return [x for x in self._walk_spots() if not self.at(x)]

    @property
    def speed(self):
        """How fast he steps from one to the next: at a run (32 frames of the game's is less than
        his walk takes to get off one), walking about, waiting for an enemy or going to meet it;
        at a walk lining up a kick (a run there throws the shell's timing out)."""
        h = self.hero
        if h.can("run") and h.state in ("walk", "enter", "idle", "watch", "hunt"):
            return h.tune.RUN_SPEED
        return h.tune.WALK_SPEED

    # --- how long he's been on them, and falling -------------------------------------

    def count(self, dt, enemy=None):
        """Count how long he's been on each (none in the air), let go of those he's to let fall,
        and fall the ones that have started."""
        h = self.hero
        on = self.at(h.x) if not h.airborne and h.lift <= 0 else []
        for d in self.lifts:
            d.fall(dt, h.tune, h.x)
            if not d.under(h.x) or not on:
                d.on, d.let_go = 0.0, False
                continue
            if d.on == 0.0:
                # (just got on it, with nothing about: once he has, he sees it through)
                d.let_go = self.quiet and random.random() < LET_GO
            d.on += dt
        if h.state not in ("idle", "walk"):
            for d in self.lifts:
                d.let_go = False  # (something come: none is let go)
        # One falls once he's been on it DONUT_TIME, as the game's do, whatever's about: one he's
        # let go of, or one he didn't get off in time.
        ripe = next((d for d in on if d.on >= h.tune.DONUT_TIME), None)
        if ripe:
            self._drop_from(ripe, enemy)

    def _drop_from(self, lift, enemy):
        """It starts to fall, and he hops off as it does: onto the floor beside it, or, with
        nowhere there, a running jump over to the nearest spot he can stand."""
        h, meant = self.hero, lift.let_go
        lift.start_to_fall()
        target = self._beside(lift, enemy)
        if target is None:
            target = self._across(enemy, fresh=False)
        if target is None:
            target = self._nearest_clear(h.x)  # (nowhere in a jump's reach)
        h._note(
            (
                "Lets this donut lift fall: nothing's about, and as its 32 frames on him run out "
                if meant
                else "This donut lift's 32 frames on him are up: "
            )
            + "it starts to fall, so he hops off",
            ("tune", "DONUT_TIME"),
            ("tune", "DONUT_GRAVITY"),
        )
        self._hop(target)

    def keep_off_holes(self, was):
        """On foot, he's never over one that's gone or falling: he turns back to where he was,
        or, if he's come down over one, goes to the nearest spot clear of it."""
        h = self.hero
        if (
            h.airborne
            or h.state in ("enter", "exit", "to_exit", "pipe", "door")
            or not self.over_hole(h.x)
        ):
            return
        if not self.over_hole(was):
            h.x, h.dir = was, -h.dir
        else:
            h.x = self._nearest_clear(h.x)

    # --- keeping off ones about to fall ----------------------------------------------

    def step_off(self, dt, enemy, before, event):
        """On one too long: step over onto ones he's hardly been on (or off them), in place of
        whatever he'd have done this frame (before: where he was, and his skid), unless he's
        jumped or stomped. One he's to let fall, he stays on till it starts to."""
        h = self.hero
        if not self.lifts or h.airborne or h.ducking or event:
            self.to = None
            return
        on = self.at(h.x)
        if not on:
            self.hop_next = False
        if on and all(d.let_go for d in on):
            self.to = None  # (stood still on it: it falls, and he hops off)
            h.state, h.timer = "idle", max(h.timer, 0.3)
            h.x, h.skid = before
            return
        if on and self._last_hop(enemy):
            self._hop_here(
                before,
                "Waiting on donut lifts: a little hop where he is, timed so this one's count "
                "starts again late enough to last till he takes off for the minute",
            )
            return
        if on and h.state == "idle" and self.to is None:
            floor = self._floor_spots()
            # stopped on one with nothing to do: over onto the floor to stand
            if floor:
                self.to = min(floor, key=lambda x: (abs(x - h.x), random.random()))
        if self.to is not None:
            if abs(self.to - h.x) <= 0.5 and not self.over_hole(self.to):
                h.x, self.to = self.to, None  # (there: right on it, feet and all)
                return
            lo, hi = h.walk_span()
            if not lo <= self.to <= hi or self.over_hole(self.to):
                self.to = None  # (a lift between them has gone since: he picks again)
        if self.to is None:
            if self._walking_off():
                return
            self._pick(enemy, before)
            if self.to is None:
                return
        h.x, h.skid = before  # (not where he was walking to, nor turning round)
        gap = self.to - h.x
        if abs(gap) <= 0.5:
            h.x, self.to = self.to, None
            return
        h.dir = 1 if gap > 0 else -1
        h.x += clamp(gap, -self.speed * dt, self.speed * dt)
        h.running = self.speed > h.tune.WALK_SPEED
        h.moved = True

    def _walking_off(self):
        """Walking across: on over the lift to the floor beyond, if he's there before it falls
        (a 16 px lift takes him longer than SPARE leaves: 8-Bowser's Castle)."""
        h = self.hero
        if h.state != "walk":
            return False
        ahead = [abs(x - h.x) for x in self._floor_spots() if (x - h.x) * h.dir > 0]
        return bool(ahead) and min(ahead) / self.speed < h.tune.DONUT_TIME - self._longest - 0.05

    def _pick(self, enemy, before):
        """Where to step to (self.to), if it's time he did; or he hops, where he is or over a
        gone one."""
        h = self.hero
        left = h.tune.DONUT_TIME - SPARE - self._longest
        if timed(enemy) and enemy.t_off is not None and 0 < enemy.t_off < left + SPARE / 2:
            return  # (he'll have taken off for its stomp, on the minute, before it drops)
        ahead = self._ahead(enemy, left)
        if ahead is not None:
            if abs(ahead - h.x) / self.speed + 0.1 >= left:
                self.to = ahead
            return
        if left > STEP / self.speed:
            return
        if not self._floor_spots():
            if h.state in ("walk", "idle"):
                self._lifts_only(enemy, before)
                return
            if h.state in ("watch", "hunt") and random.random() < 0.5 and self._hop_safe(enemy):
                self._hop_here(
                    before,
                    "Waiting on donut lifts: a little hop where he is, so this one's count "
                    "starts again",
                )
                return
        self.to = self._nearest_fresh(enemy, left * self.speed)
        if self.to is None:
            # (none he can walk to: across a gone one, if he must)
            spot = self._across(enemy)
            if spot is not None:
                self._hop(spot)

    def _lifts_only(self, enemy, before):
        """Walking about with only lifts in his walk, no floor: he keeps them up without pacing
        from one to the next. A little hop where he is (off it, its count starts again, as
        players do), a run to one well along, or, with little room, a running jump over a gone
        one to the floor or more lifts. He picks as he gets on; a hop waits PAUSE first."""
        h = self.hero
        if not self.hop_next:
            lo, hi = h.walk_span()
            r = random.random()
            if hi - lo < ROOM:
                over = self._across(enemy, floor=True) or self._across(enemy, outside=(lo, hi))
                if over is not None and r > STILL:
                    h._note(
                        "Little room on the donut lifts between the gone ones: a running jump "
                        "over to more",
                        ("tune", "RUN_SPEED"),
                    )
                    h.x, h.skid = before
                    self._hop(over)
                    return
            if r > STILL or self.hops >= 2:
                far = [
                    x
                    for x in self._walk_spots()
                    if abs(x - h.x) >= FAR
                    and not self._worn(x)
                    and clear_of(enemy, x)
                    and self._run_ok(x)
                ]
                if far:
                    self.to, self.hops = random.choice(far), 0
                    return
            self.hop_next = True
        if self._longest < PAUSE:
            h.x, h.skid = before  # (stands a moment first)
            return
        self.hop_next = False
        self.hops += 1
        self._hop_here(
            before,
            "Only donut lifts underfoot: a little hop where he is, so this one's count "
            "starts again",
        )

    def _last_hop(self, enemy):
        """Waiting on lifts for a walker timed to the minute, in the last hop's time before he
        takes off for it: whether to hop where he is now. Yes if the one he's on won't last till
        then, and a hop now still lands before (its count starts again as he lands, so it then
        lasts: he never has one fall under him as he should be taking off)."""
        h = self.hero
        if not timed(enemy) or enemy.t_off is None or h.state not in ("watch", "hunt"):
            return False
        hop = h.jump_of(HOP_UP).time
        last = h.tune.DONUT_TIME - SPARE / 2  # (s on one it's sure to last)
        if not hop + 0.05 < enemy.t_off < hop + last:
            return False
        if self._longest + enemy.t_off < last:
            return False  # (this one lasts)
        return edge_gap(h.x, enemy.x, enemy.frame.w) > abs(enemy.v) * hop + 2

    def _hop_safe(self, enemy):
        """Whether a little hop where he is is safe while he waits: what's coming is well off,
        and (timed to the minute) not about to need him to take off for it."""
        if enemy is None or not enemy.on_screen or enemy.done:
            return True
        h = self.hero
        if enemy.t_off is not None and enemy.t_off < h.jump_of(HOP_UP).time + 0.3:
            return False
        return edge_gap(h.x, enemy.x, enemy.frame.w) > SAFE_GAP + 8

    def _run_ok(self, x):
        """Whether a run over to x keeps every lift up: off the ones he's on in time, and on the
        one he stops on (from where his feet get onto it) a while short of its time (a hop where
        he is, there, starts it again)."""
        here, time = self.hero.x, self.hero.tune.DONUT_TIME
        v, d = self.speed, 1 if x > here else -1
        for lift in self.lifts:
            a, b = lift.span
            if lift.on > 0:  # (on it now)
                if a <= x < b or ((b - here) if d > 0 else (here - a)) / v > time - lift.on - 0.05:
                    return False
            elif a <= x < b and ((x - a) if d > 0 else (b - x)) / v > time - 0.15:
                return False
        return True

    # --- where to --------------------------------------------------------------------

    def _ahead(self, enemy, left):
        """Waiting to time a stomp to the minute: the nearest fresh spot over towards it (so it's
        still in reach when he has to jump), if he can get there in time and it's clear of it;
        None otherwise (he steps off wherever's nearest)."""
        h = self.hero
        if not timed(enemy) or not self._worn(h.x):
            return None
        toward = 1 if enemy.x > h.x else -1
        lo, hi = h.walk_span()
        keep = keep_from(enemy, SAFE_GAP + 4)
        end = math.floor(hi) if toward > 0 else math.ceil(lo)
        for x in range(round(h.x), end + toward, toward):
            if abs(x - h.x) > left * self.speed or edge_gap(x, enemy.x, enemy.frame.w) < keep:
                return None
            if not self._worn(x) and not self.over_hole(x):
                return x
        return None

    def _nearest_fresh(self, enemy, reach):
        """The nearest spot he can walk to where his feet are on no lift he's been on for long (on
        fresh ones, or the floor); clear of what's coming, if there's one within reach px."""
        h = self.hero
        spots = sorted(
            (x for x in self._walk_spots() if not self._worn(x) and not self.over_hole(x)),
            key=lambda x: (abs(x - h.x), random.random()),
        )
        if h.state in ("walk", "idle"):
            floor = [x for x in spots if not self.at(x) and abs(x - h.x) <= reach]
            # (the floor, not the next lift, to pace back and forth on)
            spots = floor or spots
        if h.state in ("hunt", "kick") and enemy is not None:
            # (hunting it across lifts with no floor, or going to kick a shell: on towards it, not
            # back the way he came, or he steps to and fro between two lifts, never getting there)
            toward = 1 if enemy.x > h.x else -1
            spots = [x for x in spots if (x - h.x) * toward > 0] or spots
        if enemy is not None and enemy.on_screen and not enemy.done and h.state != "kick":
            # (clear of it, but not of a shell he's going to kick: back off that, and he never
            # gets to it, his walk to it taking him onto a lift: 8-Bowser's Castle)
            keep = keep_from(enemy, SAFE_GAP)
            clear = [
                x
                for x in spots
                if edge_gap(x, enemy.x, enemy.frame.w) >= keep and abs(x - h.x) <= reach
            ]
            spots = clear or spots
        return spots[0] if spots else None

    def _beside(self, lift, enemy):
        """Where he hops off one as it starts to fall: the nearer spot just off either side of
        it, that's floor (in his walk), not over one that's gone and clear of what's coming;
        None if neither is."""
        h = self.hero
        lo, hi = h.stand_span
        spots = [
            x
            for x in (lift.x1 - 3, lift.x0 - 13)
            if lo <= x <= hi and not self.over_hole(x) and clear_of(enemy, x)
        ]
        return min(spots, key=lambda x: abs(x - h.x), default=None)

    def _across(self, enemy, fresh=True, floor=False, outside=None):
        """Where to jump to, off one he can't walk off (every spot he can walk to is on one he's
        been on for long), over a gone one: the nearest clear of what's coming (and, fresh, of
        lifts he's been on for long; floor, of any lift; outside, of the stretch (lo, hi)), within
        a running jump's reach; None if none is."""
        h = self.hero
        lo, hi = h.stand_span
        reach = h.top_speed * h.jump_of(LEAP_UP).time  # (px across, as high as LEAP_UP)
        spots = [
            x
            for x in range(math.ceil(lo), math.floor(hi) + 1)
            if abs(x - h.x) <= reach
            and not self.over_hole(x)
            and not (fresh and self._worn(x))
            and not (floor and self.at(x))
            and clear_of(enemy, x)
            and not (outside and outside[0] <= x <= outside[1])
        ]
        return min(spots, key=lambda x: abs(x - h.x), default=None)

    def _nearest_clear(self, x):
        """The nearest spot to x he can stand on, clear of any that's gone or falling."""
        lo, hi = self.hero.stand_span
        for k in range(129):
            for c in (x - k / 2, x + k / 2):
                if lo <= c <= hi and not self.over_hole(c):
                    return c
        return x

    # --- hops ------------------------------------------------------------------------

    def _hop(self, target):
        """Hop over to target, over any lift that's gone or falling."""
        self.hero.hop_to(target, HOP_UP)
        self.to = None

    def _hop_here(self, before, why):
        """A little hop where he was (before: that, and his skid), so the count starts again."""
        self.hero._note(why, ("tune", "DONUT_TIME"))
        self.hero.x, self.hero.skid = before
        self._hop(self.hero.x)
