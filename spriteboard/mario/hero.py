"""The hero (Mario or Luigi): how he moves. What he does about each enemy is responses.py's."""

import math
import random

from ..scene import GROUND_Y, W, clamp
from . import dice
from .common import (
    FEET,
    HERO_MID,
    HERO_W,
    KICK_GAP,
    LAND_ON,
    SAFE_GAP,
    STAND_MAX,
    STAND_MIN,
    air_time,
    arc,
    art_height,
    edge_gap,
    flight,
)
from .dodge import run_distance
from .donuts import DonutLifts
from .games import tuning
from .jumps import Jump, SwimJump, WadingJump, WaterfallJump
from .responses import Responses
from .riding import Ride

EXIT_CHANCE = 0.6  # how often he leaves by a door or pipe, when one is in view
SPIN_CHANCE = 0.4  # how often he spin-jumps a Galoomba or Rex rather than stomping it
HEAP_GAP = 3  # px clear of a Dry Bones' heap he comes down off it
# px of water over the point that counts him in it, at least (less is only a ripple on a hop that
# grazes the surface: he stays dry, or in, rather than flicker)
SKIM = 2.0
# SMW's current (SMWDisX bank_00.asm:10636-10675), in px a frame of tune.CURRENT_SPEED: what pushes
# him left in the water standing still, and when walking or swimming
CURRENT_IDLE = (0.5, 1.0)
CURRENT_MOVING = (0.25, 0.5)
# on the floor and free to act: what he does is up to the enemy, and a belt carries him
ON_FOOT = ("walk", "idle", "watch", "hunt", "kick", "carry")


class Hero:
    """Mario (or whoever's in the cast) on the current piece."""

    on_net = False  # climbing a scene that's all net (climbing.NetHero)
    far_side = False  # ...on the far side of it
    may_climb = False  # there's a net behind him, and time to get on it (the scene says)
    door_turn = None  # ...swinging round on a swivel door

    # The studio's replay sets this to a list of {"text", "refs"} (None: not kept); refs are
    # ["tune", NAME] or ["setting", key].
    notes = None

    def note(self, text, *refs):
        if self.notes is not None:
            self.notes.append({"text": text, "refs": [list(r) for r in refs if r]})

    def __init__(self, look, lo, hi, heading=1, tune=None, stretches=None):
        """heading: which way he's walking as he comes on (1: in from the left). tune: his game's
        tuning (games.py). stretches: every walk stretch; a gap between them is a drop he can jump."""
        self.tune = tune or tuning("SMW")
        self.game = None  # the game he comes from (the scene says)
        self.look, self.lo, self.hi = look, lo, hi
        self.stretches = list(stretches) if stretches else [(lo, hi)]
        self.gap_hop = False  # in the air across a gap, onto another stretch
        self.strolling = False  # crossing a gap for a walk (for nothing that's come in)
        self.gap_land = False  # just down from a gap hop, walking in off the overhang
        self.exit_hop = False  # that hop is on his way out: he goes on leaving once he's down
        self.floor_end = None  # where the floor ends, if his walk stops short of the panel
        self.x, self.dir = (-16.0 if heading > 0 else float(W)), heading
        self.exit_dir = 1
        self.state, self.timer, self.anim = "enter", 0.0, 0.0
        self.enter_to = (lo + hi) / 2 if hi - lo < 12 else random.uniform(lo + 6, hi - 6)
        self.skid = 0.0
        self.air_t = self.lift = 0.0
        self.jump_h = 16  # height of whatever he's jumping onto
        self.hurdle = False  # jumping over something rather than onto it
        # px/s he drifts across in a hop out of the way of something thrown
        self.hop_vx = 0.0
        self.hop_lo, self.hop_hi = lo, hi  # kept to this stretch
        self.hold = False  # stand and wait (for the enemy timed to the minute)
        self.hurry = False  # the minute's coming: no waiting about on what's here
        self.spin = False  # this jump is a spin jump (SMW, onto a Galoomba)
        # px over the ground of the water's surface (math.inf: under water from top to bottom), or
        # None: dry
        self.water_top = None
        self.waterfall = False  # pouring down on him (SMB3 4-1)
        # True (all of it), [(x0, x1), ...] (the stretches that are), or None
        self.ice = None
        # px/s it carries him across (negative: left), or 0
        self.belt = 0.0
        # SMW: px/s it pushes him at 1 px a frame of it (negative: left)
        self.current = 0.0
        # he was in the water last frame (it takes him in at his head, keeps him to his middle)
        self.soaked = False
        self.sink_v = 0.0  # px/s down, sinking back to the floor after landing in the water
        self.splashes = []  # [x, age, pick]
        self._wet = None  # whether he was in the water last frame (for the splash)
        # his look, and how far up him the game checks for water: his middle, his head
        self._wet_at = (None, 0.0, 0.0)
        self.vx = 0.0  # px/s across (on ice, where it carries over)
        self.moved = False  # walked this frame
        self.running = False  # at a run (or picking up speed to it): his run pose
        self.stroke = 0.0  # how far through a swimming stroke (0-1)
        self.trip = False  # under water: this stroll is a swim, not a walk on the seabed
        self.shift_to = None
        self.exits = []  # doors and pipes in view he can leave by: [(kind, x, width)]
        self.exit_to = None  # the one he's going for
        self.sink = 0.0  # px he's gone down a pipe
        self.exit_t = 0.0  # s he's stood at the door
        self.bob, self.bob_v = 0.0, 0.0  # px off the seabed as he swims, and px/s up
        # bounce straight back onto it (a Rex, squashed by the first stomp)
        self.rebound = False
        self.kick_t = 0.0  # s left of his kick pose
        self.away = None  # where he bounces back to, off a Dry Bones' heap
        self.leap = None  # ...or an x off the panel, his bounce taking him to the next scene
        self.away_time = None  # how long that bounce takes
        self.low_rise = None  # px: a bounce kept this low, so he stays on the panel
        self.ducking = False
        self.looking = False
        self.high_bounce = False  # bouncing off a Grinder
        self.spin_drop = False  # dropping through what a spin jump just killed
        self.ground_x = 0.0  # where he took off from, in a jump
        self.star = 0.0  # s of star power left
        self.dust = []  # puffs of dust from a skid: [x, age]
        self.dust_t = 0.0
        self.extra_clear = 0  # px higher this jump goes (onto a Grinder)
        # enemies still about but done with (a Dry Bones walking off): keep clear
        self.others = []
        self.donuts = DonutLifts(self)
        self.responses = Responses(self)
        self.bass_jump = None
        self.ride = None
        # the scene may end now: he can ride one off the panel
        self.ride_off = False

    def settle(self):
        """Standing in the scene already, rather than walking on."""
        self.x, self.state, self.timer = self.enter_to, "idle", 2.0

    def walk_on(self):
        self.x = -16.0 if self.dir > 0 else float(W)
        self.state, self.timer, self.anim = "enter", 0.0, 0.0
        self.skid = self.lift = self.vx = 0.0

    def pick_spin(self, enemy):
        """Whether to spin-jump onto this one (a Galoomba or Rex, now and then)."""
        how = enemy.spin_jump
        self.spin = (
            self.can("spin")
            and (how == "always" or (how == "maybe" and dice.chance("spin jump", SPIN_CHANCE)))
            and not self.swimming
        )

    @property
    def clearance(self):
        """How far over an enemy's head he jumps: less the taller he is (SMW's 22px Mario), but
        never less than HEAD_CLEAR."""
        return max(self.tune.HEAD_CLEAR, self.tune.CLEARANCE - (self.look.stand.h - 16))

    def can(self, move):
        """Whether his game has this move (its tuning's MOVES) and his sheet has the frames."""
        if move == "run":
            # his run is his walk's frames, faster: the arms-out frames need the P-meter full, which
            # takes over 140 px at a run, more than the panel
            return move in self.tune.MOVES and bool(self.look.walk)
        return move in self.tune.MOVES and bool(getattr(self.look, move, None))

    @property
    def mid(self):
        return self.x + HERO_MID

    # --- the water and the ice -------------------------------------------------------

    def _wet_points(self):
        if self._wet_at[0] is not self.look:
            tall = art_height(self.look.stand)
            self._wet_at = (self.look, tall * self.tune.WET_AT, tall * self.tune.WET_HEAD)
        return self._wet_at

    @property
    def wet_at(self):
        """How far up him the game looks for water, to keep him in it (SMB3: 12 px up a 16 px
        Mario; SMW's: his middle)."""
        return self._wet_points()[1]

    @property
    def head_at(self):
        """To take him in (SMW: his head; SMB3: the same point)."""
        return self._wet_points()[2]

    def _deep(self, at):
        """How far off the floor he is when the water's surface is at `at` px up him: the water's
        depth over that point of him on the floor (0 if it isn't, or only by a ripple, SKIM)."""
        depth = self.water_top - at
        return depth if depth >= SKIM else 0.0

    @property
    def in_at(self):
        """How far off the floor the water takes him in, rising or coming down (math.inf under
        water from top to bottom; None if dry)."""
        if self.water_top is None:
            return None
        return self._deep(self.head_at)

    @property
    def out_at(self):
        """How far off the floor he's out of the water, once in it (math.inf under water; None if
        dry)."""
        if self.water_top is None:
            return None
        return max(self._deep(self.wet_at), self.in_at)

    @property
    def in_water(self):
        """In the water: over his head, or (SMW) over his middle and he was in it already. A hop
        that peaks only a little over the surface (SKIM) doesn't come out of it; a jump out of
        it (head clear) leaves it from then on."""
        if self.water_top is None:
            return False
        if self.lift < self.in_at:
            return True
        if self.state == "jump" and self.soaked and self._wades(self.peak):
            return False
        return (self.soaked and self.lift < self.out_at) or self._skims()

    def _skims(self):
        """In a jump from the water that only grazes its surface: he stays in the water
        throughout."""
        if self.state != "jump" or not self.soaked:
            return False
        return not self._wades(self.peak)

    @property
    def swimming(self):
        """In the water now (and he has the frames to swim): strokes, not steps."""
        return self.in_water and self.can("swim")

    @property
    def wading(self):
        """The water's up to his chest on this scene: in it on the floor, out of it in a jump."""
        return self.water_top is not None and self.water_top != math.inf and self.can("swim")

    @property
    def poured_on(self):
        return self.waterfall and self.in_water

    @property
    def slippery(self):
        if self.ice is None or self.ice is True:
            return bool(self.ice)
        return any(x0 <= self.mid < x1 for x0, x1 in self.ice)

    # --- his jumps -------------------------------------------------------------------

    def jump_of(self, peak):
        """His jump from the floor here that peaks `peak` px up (a wade or waterfall changes it)."""
        if self._wades(peak):
            return WadingJump(peak, self.tune, self.in_at)
        if self.waterfall:
            return WaterfallJump(peak, self.tune)
        if self.water_top == math.inf and self.can("swim"):
            return SwimJump(peak, self.tune)
        return Jump(peak, self.tune)

    @property
    def peak(self):
        return self.jump_h + self.clearance + self.extra_clear

    def _wades(self, peak):
        """Whether a jump `peak` px up takes him out of the water he's wading in."""
        return self.wading and peak > self.in_at + SKIM

    def contact_time(self, height, clearance=None):
        clearance = self.clearance if clearance is None else clearance
        return self.jump_of(height + clearance).land_time(height)

    @property
    def top_speed(self):
        """His top speed across in the air: his run (the game keeps his speed from the ground),
        or his swimming speed in the water (and wading: he set off at that)."""
        if self.swimming or self.wading:
            return self.tune.WALK_SPEED * self.tune.SWIM_SLOW
        return self.tune.RUN_SPEED

    def takeoff_gap(self, h, w, approach):
        """How far off (edge to edge) he takes off to come down on something h tall and w wide
        coming at him at `approach` px/s: over its middle at his top speed, but never into its
        side before he's up over its head."""
        return self.takeoff(h, w, approach)[0]

    def takeoff(self, h, w, approach):
        """(gap, over_middle, clear_of_side, closing speed, s till he's past its top going up, s
        till he's down on it)"""
        peak = h + self.clearance
        closing = self.top_speed + approach
        jump = self.jump_of(peak)
        t_up, t_down = jump.rise_time(h), jump.land_time(h)
        over_middle = closing * t_down - (w + HERO_W) / 2
        clear_of_side = closing * t_up
        return (
            max(over_middle, clear_of_side, 1.0),
            over_middle,
            clear_of_side,
            closing,
            t_up,
            t_down,
        )

    def in_reach(self, e, slack=1.0):
        return (
            edge_gap(self.x, e.x, e.frame.w)
            <= self.takeoff_gap(e.lift + e.height, e.frame.w, self.approach(e)) + slack
        )

    def approach(self, e):
        """How fast it's coming at him, on average while he'd be up jumping onto it."""
        top = e.lift + e.height
        t = self.jump_of(top + self.clearance).land_time(top)
        return -e.v_over(t) * (1 if e.x > self.x else -1)

    def run_from(self, e):
        """How far (px) he's got t s from now running from something: setting off at his walk
        and picking up speed to his run (if he runs)."""
        walk = self.tune.WALK_SPEED
        if self.swimming:
            # in water walk() slows him, the most on the floor
            slow = min(self.tune.SEABED_SLOW, self.tune.SWIM_SLOW)
            v = (self.tune.RUN_SPEED if self.can("run") else walk) * slow
            return lambda t: v * t
        if self.slippery:
            # on ice he gets going from a standstill, as walk() has it
            top = (self.tune.RUN_SPEED if self.can("run") else walk) * self.tune.ICE_SLOW
            a = self.tune.ICE_ACCEL
            t1 = top / a
            return lambda t: a * t * t / 2 if t < t1 else top * (t - t1 / 2)
        return run_distance(self, walk) if self.can("run") else (lambda t: walk * t)

    @staticmethod
    def behind(e):
        """Where he comes down behind a walker he's bounced off the back of (a Spiny): just clear
        of its back."""
        return e.x - HERO_W - KICK_GAP if e.dir > 0 else e.x + e.frame.w + KICK_GAP

    def _blocked(self):
        """Something he's done with but mustn't touch is just ahead (a Dry Bones walking off)."""
        return any(
            0 <= edge_gap(self.x, o.x, o.frame.w) < SAFE_GAP and (o.x - self.x) * self.dir > 0
            for o in self.others
        )

    @property
    def stand_min(self):
        """How far left he can be: some of him off the panel's side, or past his walk if it's
        floor there; not out over a drop."""
        return STAND_MIN if self.lo <= 0 else self.lo + STAND_MIN

    @property
    def stand_max(self):
        """How far right he can be: just past his clear walk, some of him off this panel's side,
        or short of a drop."""
        most = min(STAND_MAX, self.hi - STAND_MIN)
        if self.floor_end is None or self.hi != self.stretches[-1][1]:
            return most
        return min(most, self.floor_end - HERO_W + 8)

    @property
    def stand_span(self):
        """The stretch of the floor he can stand on, (lo, hi): this scene's, short of the panel's
        sides."""
        return max(self.lo, self.stand_min), min(self.hi, self.stand_max)

    def stretch_at(self, x):
        """The walk stretch whose floor is under x, or None over a gap."""
        last = self.stretches[-1][1]
        for lo, hi in self.stretches:
            left = lo if lo > 0 else float("-inf")
            if self.floor_end is not None and hi == last:
                right = self.floor_end
            elif hi < W - HERO_W:
                right = hi + HERO_W
            else:
                right = float("inf")
            if left <= x <= right:
                return (lo, hi)
        return None

    def stretch_stand(self, lo, hi):
        """Where he can stand on one walk stretch, (stand_min, stand_max), hanging 4 px over a drop."""
        stand_lo = STAND_MIN if lo <= 0 else lo + STAND_MIN
        most = min(STAND_MAX, hi - STAND_MIN)
        if self.floor_end is not None and hi == self.stretches[-1][1]:
            most = min(most, self.floor_end - HERO_W + 8)
        return stand_lo, most

    def stand_stretches(self):
        """Stand bounds of every stretch he can reach, walking or jumping a gap."""
        return [self.stretch_stand(lo, hi) for lo, hi in self.reachable()]

    def reachable(self):
        """Walk stretches he can get to from the one he's on. Under water he stays on this one."""
        here = (self.lo, self.hi)
        if here not in self.stretches:
            return [here]
        if self.swimming or (self.in_water and not self.wading):
            return [here]
        found = {here}
        changed = True
        while changed:
            changed = False
            for a, b in zip(self.stretches, self.stretches[1:], strict=False):
                if (a in found) != (b in found) and self._can_jump(a, b):
                    found.add(a)
                    found.add(b)
                    changed = True
        return [s for s in self.stretches if s in found]

    def _hop_fits(self, dist):
        peak = self._hop_peak(dist)
        return peak <= self.max_hop and self.top_speed * self.jump_of(peak).time + 0.5 >= dist

    def _foot_land(self, stretch, from_left):
        """The nearest x on `stretch` where a foot is still on its floor."""
        lo, hi = stretch
        if from_left:
            return max(STAND_MIN, lo - FEET[1])
        return min(STAND_MAX, hi + HERO_W - FEET[0])

    def _jump_land(self, left, right, from_left=True):
        """Where he comes down on the far stretch: its stand edge, or nearer the gap if that hop
        would go off the top of the panel."""
        takeoff = self.stretch_stand(*left)[1] if from_left else self.stretch_stand(*right)[0]
        stand = self.stretch_stand(*right)[0] if from_left else self.stretch_stand(*left)[1]
        if self._hop_fits(abs(stand - takeoff)):
            return stand
        foot = self._foot_land(right if from_left else left, from_left)
        return foot if self._hop_fits(abs(foot - takeoff)) else None

    def _can_jump(self, left, right):
        """Whether a hop from one stretch's overhang to the other's covers the gap."""
        return self._jump_land(left, right, True) is not None

    @property
    def max_hop(self):
        """The highest hop that keeps half of him on the panel."""
        return max(8.0, GROUND_Y - art_height(self.look.stand) / 2)

    def _hop_peak(self, dist):
        """How high a hop across `dist` px goes, at his run."""
        total = max(abs(dist) / self.top_speed, self.jump_of(8).time)
        return self.tune.JUMP_GRAVITY * (total / 2) ** 2 / 2

    def _stand_toward(self, spot):
        """The nearest place he can stand on a stretch he can reach."""
        spots = [min(max(spot, lo), hi) for lo, hi in self.stand_stretches() if lo <= hi]
        return (
            min(spots, key=lambda x: abs(x - spot))
            if spots
            else clamp(spot, self.stand_min, self.stand_max)
        )

    def _on_stretch(self, x):
        return self.stand_min - 0.5 <= x <= self.stand_max + 0.5

    def _settle_stretch(self):
        """After a gap hop, the stretch he came down on."""
        for lo, hi in self.stretches:
            if self.x + FEET[1] >= lo and self.x + FEET[0] <= hi + HERO_W:
                self.lo, self.hi = lo, hi
                return

    def aside_spot(self):
        """Where he steps to leave a side clear: 10 px in from the nearer end of where he can
        stand. On a 64 px panel that's about 10 or 38. On a split floor, the widest stretch he
        can reach."""
        lo, hi = max(self.stand_stretches(), key=lambda s: s[1] - s[0])
        return hi - 10.0 if self.x + 8 > (lo + hi) / 2 else lo + 10.0

    def far_stand(self, from_left):
        """Where he stands to leave the coming side clear: the far end of where he can stand."""
        return self.stand_max if from_left else self.stand_min

    def walk_span(self):
        """...and what of it he can walk to from where he is: short of any donut lift that's gone or
        falling."""
        return self.donuts.within(*self.stand_span)

    @property
    def hop_span(self):
        """The stretch he's kept to as he drifts in a hop, (lo, hi): where he can stand, or where
        he is if outside it."""
        lo, hi = self.stand_span
        return min(lo, self.x), max(hi, self.x)

    def _take_off(self, up, over, vx=0.0, span=None, extra=0, spin=False):
        self.state, self.air_t = "jump", 0.0
        self.jump_h, self.hurdle = up, over
        self.hop_vx = vx
        self.hop_lo, self.hop_hi = span or self.hop_span
        self.extra_clear, self.spin = extra, spin

    def jump_onto(self, top, extra=0, spin=False):
        """Jump onto something whose top is `top` px up. extra: px higher than he'd go over its
        head."""
        self._take_off(top, False, extra=extra, spin=spin)

    def jump_over(self, up, vx=0.0):
        """Jump clean over something `up` px up (and his clearance), straight up and down or
        drifting across at vx px/s."""
        self._take_off(up, True, vx)

    def drift(self, up, dx):
        return dx / self.jump_of(up + self.clearance).time

    def hop_to(self, target, up):
        """Hop over to target in one jump, at his run or slower if the hop can be short (at least
        `up` px up)."""
        dist = target - self.x
        total = max(abs(dist) / self.top_speed, self.jump_of(up).time)
        peak = self.tune.JUMP_GRAVITY * (total / 2) ** 2 / 2
        if dist:
            self.face(1 if dist > 0 else -1, skid=False)
        # a low hop, just as high as gets him across at his run: under his clearance over an enemy
        extra = peak - self.clearance
        span = (self.stand_min, self.stand_max)
        if not self._on_stretch(target):
            span = (min(self.x, target), max(self.x, target))
            self.gap_hop = True
        self._take_off(0.0, True, dist / total, span, extra)

    def step_to(self, spot):
        """Walk to `spot`, or hop a gap to a stretch he can reach."""
        self.strolling = False
        self.state, self.shift_to = "shift", self._stand_toward(spot)

    @property
    def airborne(self):
        return self.state in ("jump", "bounce", "bump", "sink", "unride")

    @property
    def busy(self):
        return self.state not in ("walk", "idle")

    def face(self, d, skid=True):
        if self.ducking and not self.airborne:
            return
        if self.donuts.to is not None and not self.airborne:
            return
        if d != self.dir:
            self.dir = d
            if skid and self.can("skid") and not self.swimming:
                self.skid = self.tune.SKID_TIME

    @property
    def stroking(self):
        """Under water and swimming (on and off the panel, or a stroll that's a swim), rather than
        standing or walking on the seabed."""
        return self.swimming and (
            self.state in ("enter", "exit") or (self.state == "walk" and self.trip)
        )

    def walk(self, dt, speed):
        if self.swimming:
            speed *= self.tune.SWIM_SLOW if self.stroking else self.tune.SEABED_SLOW
        if (
            self.state in ("walk", "enter", "idle", "hunt")
            and not self.airborne
            and self.donuts.at(self.x)
            and self.can("run")
        ):
            # over donut lifts, at a run: his walk takes longer to cross one than the 32 frames it
            # holds him
            speed, self.running = max(speed, self.donuts.speed), True
        if self.slippery:
            speed *= self.tune.ICE_SLOW
            target = self.dir * speed
            self.vx += clamp(target - self.vx, -self.tune.ICE_ACCEL * dt, self.tune.ICE_ACCEL * dt)
        else:
            self.vx = self.dir * speed
        self.x += self.vx * dt
        self.moved = True

    @property
    def sliding(self):
        return self.slippery and not self.moved and abs(self.vx) > 1 and not self.airborne

    def _turn_at_edge(self):
        """On ice, turns him round while his braking distance (v²/2a) still stops him short of lo or
        hi."""
        if not self.slippery or self.vx * self.dir < 0:
            return
        gap = (self.hi - self.x) if self.dir > 0 else (self.x - self.lo)
        if gap <= self.vx * self.vx / (2 * self.tune.ICE_ACCEL):
            self.face(-self.dir)

    def _held_to_floor(self):
        if not self.slippery or self.state not in ON_FOOT or not self.vx:
            return
        edge = self.hi if self.vx > 0 else self.lo
        if (self.x - edge) * self.vx >= 0:
            self.x, self.vx = edge, 0.0

    def _carried(self, walking=False):
        """px/s the floor's belt and the water's current (SMW's) carry him (negative: left)."""
        on_floor = not self.airborne and self.state in ON_FOOT
        v = self.belt if on_floor else 0.0
        if self.current and self.in_water and (on_floor or self.state == "sink"):
            v += (
                self.current
                * (CURRENT_MOVING if walking else CURRENT_IDLE)[self.lift > 0.5 or self.stroking]
            )
        return v

    def _belt_heels(self, enemy):
        """Carried by a belt or the current towards something close: he digs his heels in (as on
        ice) rather than be carried into it. On a belt he holds his ground while anything passes by
        too: its way past him is planned from where he stood."""
        if self.belt and enemy is not None and enemy.state == "path":
            return True
        carried = self._carried(self.moved)
        if not carried or enemy is None or not enemy.on_screen:
            return False
        ahead = (enemy.x + enemy.frame.w / 2 - self.mid) * carried > 0
        return ahead and edge_gap(self.x, enemy.x, enemy.frame.w) < SAFE_GAP

    def belt_drift(self, t, x=None, walking=False):
        """How far (px, across) a belt (or SMW's water: a current) carries him standing on the floor
        for t s, from x (default: where he is; walking: a walk or swim in the current, not
        standing): none off a belt or out of the water or in the air, and held at the floor's ends,
        as on ice."""
        v = self._carried(walking)
        if not v:
            return 0.0
        x = self.x if x is None else x
        lo, hi = self.walk_span()
        to = x + v * t
        to = max(to, min(lo, x)) if v < 0 else min(to, max(hi, x))
        return to - x

    def _splash(self, dt):
        for splash in self.splashes:
            splash[1] += dt
        self.splashes = [
            splash for splash in self.splashes if splash[1] < 6 * self.tune.SPLASH_FRAME
        ]
        wet = self.in_water if self.wading else None
        if wet is not None and self._wet is not None and wet != self._wet:
            self.splashes.append([self.mid, 0.0, random.random()])
        self._wet = wet

    def _into_water(self):
        self.state, self.air_t, self.lift, self.sink_v = "sink", 0.0, self.in_at, 0.0

    def _dropped_in(self):
        """Wading, coming down off something into the water: into it he goes (True), or not yet."""
        if self.wading and self.lift < self.in_at <= self.jump_h:
            self._into_water()
            return True
        return False

    def _swim(self, dt, enemy):
        """Under water: a stroke at the start of each swim cycle lifts him a few px off the
        seabed and he sinks back."""
        if not self.swimming or self.airborne:
            self.bob = self.bob_v = 0.0
            return
        moving = self.moved or self.state in ("enter", "exit", "shift")
        drag, sink = self.tune.SWIM_DRAG, self.tune.SWIM_SINK
        if self.waterfall:
            drag, sink = (
                drag * (1 + self.tune.WATERFALL_PULL / self.tune.WADE_DRAG),
                sink * self.tune.WATERFALL_SINK,
            )
        if not self.stroking:
            self.bob_v = min(self.bob_v - drag * dt, -sink) if self.bob > 0 else 0.0
            self.bob = max(0.0, self.bob + self.bob_v * dt)
            self.lift = self.bob
            return
        before = self.stroke
        self.stroke = (
            self.stroke + dt / (3 * self.tune.SWIM_FRAME * (1 if moving else self.tune.SWIM_TREAD))
        ) % 1.0
        overhead = self.ducking or (
            enemy is not None
            and (
                (
                    enemy.state == "path"
                    and enemy.lift < 32
                    and edge_gap(self.x, enemy.x, enemy.frame.w) < 24
                )
                or enemy.shots
            )
        )
        if self.stroke < before and not overhead and self.bob < 0.5:
            self.bob_v = self.tune.SWIM_KICK
        self.bob_v = max(self.bob_v - drag * dt, -sink)
        if overhead:
            self.bob_v = min(self.bob_v, -sink)
        self.bob = max(0.0, self.bob + self.bob_v * dt)
        if self.wading and self.bob > self.in_at - 1:
            # wading, a stroke goes no higher than his head's clear of the water: the game caps it
            # there, SMW's at 1/4 px a frame up
            self.bob, self.bob_v = max(self.in_at - 1, 0.0), min(self.bob_v, 0.0)
        if self.bob == 0.0:
            self.bob_v = max(self.bob_v, 0.0)
        self.lift = self.bob

    def _heels_in(self, enemy):
        near = (
            enemy is not None
            and enemy.on_screen
            and edge_gap(self.x, enemy.x, enemy.frame.w) < SAFE_GAP + 10
        )
        if near:
            self.vx = 0.0
        return near

    def _skid_ice(self, dt, enemy):
        """On ice, a skid is him sliding on through the turn, braking as he goes (not frozen)."""
        if not self._heels_in(enemy):
            step = self.tune.ICE_ACCEL * dt
            self.vx = 0.0 if abs(self.vx) <= step else self.vx - math.copysign(step, self.vx)
            self.x += self.vx * dt
        self._held_to_floor()

    def _slide(self, dt, enemy):
        if not self.slippery or self.airborne:
            self.vx = 0.0 if not self.moved else self.vx
            return
        if self.moved:
            return
        if self._heels_in(enemy):
            return
        step = self.tune.ICE_FRICTION * dt
        self.vx = 0.0 if abs(self.vx) <= step else self.vx - math.copysign(step, self.vx)
        self.x += self.vx * dt
        self._held_to_floor()

    # --- a frame of him --------------------------------------------------------------

    def update(self, dt, enemy, leaving):
        """Advance a frame; returns 'stomp', 'kick', 'star', 'starkill' or None."""
        if self.state != "jump":
            self.ground_x = self.x
            self.bass_jump = None
        self.moved = False
        self.running = False
        self._count_down(dt)
        x_was = self.x
        self.donuts.count(dt, enemy)
        self._look_about(enemy)
        if enemy and enemy.state == "fly":
            self.skid = 0.0
        if self.skid > 0 and not self.airborne:
            self.skid -= dt
            if self.slippery:
                self._skid_ice(dt, enemy)
            # turning on the spot: a belt doesn't carry him meanwhile, or he'd be into what he's
            # turned to kick
            return None
        if self.state in ON_FOOT:
            event = self._on_foot(dt, enemy, leaving)
        else:
            event = self._DOING[self.state](self, dt, enemy)
            if self.state == "shift":
                self.donuts.step_off(dt, enemy, (self.x, self.skid), event)
        if self.state == "sink":
            self.air_t += dt
        if self.state not in ON_FOOT and self.state != "shift":
            self.donuts.to = None
        self._slide(dt, enemy)
        self._swim(dt, enemy)
        self._splash(dt)
        self.soaked = self.in_water
        if not self._belt_heels(enemy):
            self.x += self.belt_drift(dt, walking=self.moved)
        self.donuts.keep_off_holes(x_was)
        riding_off = self.state == "ride" and self.ride.off_panel
        if (
            self.state not in ("enter", "exit")
            and not riding_off
            and self.leap is None
            and not (self.gap_hop and self.airborne)
            and not self.gap_land
        ):
            self.x = clamp(self.x, self.stand_min, self.stand_max)
        self._look_about(enemy)
        if event in (None, "stomp") and self.responses.star_touch(enemy, airborne=event is None):
            event = "starkill"  # (leap_into; or come down on it, which the star kills first)
        if not self.airborne:
            self.spin = False
        return event

    def _count_down(self, dt):
        self.anim += dt
        self.timer -= dt
        self.kick_t = max(0.0, self.kick_t - dt)
        self.star = max(0.0, self.star - dt)
        for d in self.dust:
            d[1] += dt
        self.dust = [
            d for d in self.dust if d[1] < self.tune.DUST_FRAME * max(len(self.look.dust), 1)
        ]
        self.dust_t -= dt
        if self.skid > 0 and not self.airborne and self.can("dust") and self.dust_t <= 0:
            self.dust.append([self.mid - self.dir * 5, 0.0])
            self.dust_t = self.tune.DUST_EVERY

    def _look_about(self, enemy):
        self.ducking = self.responses.ducks_under(enemy)
        self.looking = not self.ducking and self.responses.looks_up_at(enemy)

    def _land(self, rest):
        self.state, self.lift, self.timer = "idle", 0.0, rest
        if self.gap_hop:
            self.gap_hop = False
            self._settle_stretch()
            if self.exit_hop:
                self.exit_hop, self.shift_to, self.state = False, None, "exit"
                return
            if not self._on_stretch(self.x):
                # came down with a foot on the stretch, hanging over the gap: walk in
                self.gap_land = True
                if self.shift_to is None:
                    self.shift_to = clamp(self.x, self.stand_min, self.stand_max)
        if self.shift_to is not None and abs(self.x - self.shift_to) > 0.5:
            self.state = "shift"

    def _steer(self, dt, to, t_left):
        self.x += clamp((to - self.x) / t_left, -self.top_speed, self.top_speed) * dt

    # What he does in each state he's not free to act in; each returns "stomp" if he comes down on
    # the enemy.

    def _on_foot(self, dt, enemy, leaving):
        before = self.x, self.skid
        event = self.responses.act(dt, enemy, leaving)
        self.donuts.step_off(dt, enemy, before, event)
        return event

    def _enter(self, dt, enemy):
        self.walk(dt, self.tune.WALK_SPEED)
        if (self.x - self.enter_to) * self.dir >= 0:
            self.state, self.timer = "idle", random.uniform(0.5, 2)

    def _exit(self, dt, enemy):
        self.face(self.exit_dir)
        d = self.exit_dir
        nxt = self._next_stretch(d)
        edge = self.stand_max if d > 0 else self.stand_min
        if nxt is not None and (edge - self.x) * d <= 0.5:
            here = (self.lo, self.hi)
            left, right = (here, nxt) if d > 0 else (nxt, here)
            self.exit_hop = True
            self.hop_to(self._jump_land(left, right, d > 0), 8)
            return
        if not self._blocked():
            self.walk(dt, self.tune.RUN_SPEED if self.can("run") else self.tune.WALK_SPEED)
            if nxt is not None and (self.x - edge) * d > 0:
                self.x = edge  # a gap he can jump: he sets off from its edge

    def _to_exit(self, dt, enemy):
        kind, ex, ew = self.exit_to
        to = ex + ew / 2 - 8
        gap = to - self.x
        if abs(gap) <= 0.6:
            self.x, self.exit_t, self.sink = to, 0.0, 0.0
            self.state = "pipe" if kind == "pipe" else "door"
            return
        self.face(1 if gap > 0 else -1)
        self.walk(dt, self.tune.WALK_SPEED)
        if abs(to - self.x) > abs(gap):
            self.x = to

    def _down_pipe(self, dt, enemy):
        self.sink = min(self.sink + self.tune.PIPE_SINK * dt, self._pipe_depth)

    def _at_door(self, dt, enemy):
        self.exit_t += dt

    def _shift(self, dt, enemy):
        if self.strolling and enemy is not None and self._on_stretch(self.x):
            self.state, self.timer, self.shift_to = "idle", 0.6, None
            self.strolling = self.gap_land = False
            return
        self.shift_to = self._stand_toward(self.shift_to)
        if not self._on_stretch(self.shift_to):
            # a gap is a drop: walk to this stretch's edge, then hop to the next
            edge = self.stand_max if self.shift_to > self.x else self.stand_min
            if abs(self.x - edge) > 0.5:
                self.face(1 if edge > self.x else -1)
                self.x += clamp(
                    edge - self.x, -self.tune.WALK_SPEED * dt, self.tune.WALK_SPEED * dt
                )
                return
            nxt = self._next_stretch(1 if self.shift_to > self.x else -1)
            if nxt is None:
                self.state, self.timer, self.shift_to = "idle", 0.6, None
                self.gap_land = False
                return
            from_left = self.shift_to > self.x
            left, right = ((self.lo, self.hi), nxt) if from_left else (nxt, (self.lo, self.hi))
            land = self._jump_land(left, right, from_left)
            if land is None:
                self.state, self.timer, self.shift_to = "idle", 0.6, None
                self.gap_land = False
                return
            self.hop_to(land, 8)
            return
        gap = self.shift_to - self.x
        if abs(gap) <= 0.5:
            self.state, self.timer, self.x, self.shift_to = "idle", 0.6, self.shift_to, None
            self.gap_land = False
        else:
            self.face(1 if gap > 0 else -1)
            speed = self.tune.WALK_SPEED
            if not self.airborne and self.donuts.at(self.x) and self.can("run"):
                speed = max(speed, self.donuts.speed)
                self.running = True
            self.x += clamp(gap, -speed * dt, speed * dt)

    def _nearer(self, stretch, x):
        """Whether he can stand nearer x on that stretch than on this one."""
        lo, hi = self.stretch_stand(*stretch)
        return abs(clamp(x, lo, hi) - x) < abs(clamp(x, self.stand_min, self.stand_max) - x)

    def _next_stretch(self, direction):
        """The next walk stretch that way, if he can jump the gap to it."""
        here = (self.lo, self.hi)
        if here not in self.stretches:
            return None
        i = self.stretches.index(here)
        j = i + direction
        if not 0 <= j < len(self.stretches):
            return None
        a, b = (here, self.stretches[j]) if direction > 0 else (self.stretches[j], here)
        return self.stretches[j] if self._can_jump(a, b) else None

    def _ride(self, dt, enemy):
        if self.ride.over and enemy is not None and enemy.carries:
            self.ride.cross(dt, enemy)
        else:
            self.ride.carry(enemy)

    def _unride(self, dt, enemy):
        self.ride.come_down(dt)

    def _bump(self, dt, enemy):
        self.air_t += dt
        f = min(self.air_t / self.tune.jump_time(self.tune.BUMP_HEIGHT), 1.0)
        self.lift = self.tune.BUMP_HEIGHT * arc(f)
        if f >= 1:
            self._land(random.uniform(1, 2))

    def _jump(self, dt, enemy):
        if self.bass_jump is not None:
            return self.bass_jump.update(self, dt, enemy)
        jump = self.jump_of(self.peak)
        target, h = None, self.jump_h
        if enemy and not self.hurdle:
            on_foot = enemy.state == "walk" and enemy.on_screen
            target = enemy if on_foot or enemy.steer_onto else None
        if target:
            h = min(h, target.lift + target.height)
        self.air_t += dt
        self.lift = jump.lift_at(self.air_t)
        land_t = jump.land_time(h)
        if target:
            self._steer_onto(target, dt, max(land_t - self.air_t, 0.05))
        elif self.hurdle:
            self.x += self.hop_vx * dt
            if self.hop_vx:
                self.x = clamp(self.x, self.hop_lo, self.hop_hi)
            if self.gap_hop and self._lands_into(enemy):
                self.kick_t = self.tune.KICK_POSE
                return "kick"
        else:
            self.x += self.dir * min(self.tune.WALK_SPEED, self.top_speed) * dt
        if target and self.air_t >= land_t and self._over(target, h):
            if target.rideable:
                self.ride = Ride(self, target)
                return None
            if self.gap_hop:  # over a gap onto it: he's on its stretch of the floor now
                self.gap_hop = False
                self._settle_stretch()
            self.bounce_from(h)
            return "stomp"
        if jump.back_in_water(self.air_t) and not (target and h < self.in_at):
            # back down to the surface: it stops him there (on something under the surface, in deep
            # water, he sinks onto it still in the jump)
            self._into_water()
            self.extra_clear = 0
        elif self.air_t >= jump.time:
            self._land(0.5)
            self.extra_clear = 0
        return None

    def _lands_into(self, enemy):
        """Coming down over a gap into the side of a shell he's after: that kicks it."""
        return (
            enemy is not None
            and enemy.state == "shell"
            and enemy.response(self) == "kick_shell"
            and edge_gap(self.x, enemy.x, enemy.frame.w) <= 0
            and self.lift < enemy.lift + enemy.frame.h
        )

    def _steer_onto(self, target, dt, t_left):
        top = self.top_speed
        aim = target.x + (target.frame.w - HERO_W) / 2 + target.v_over(t_left) * t_left
        vx = clamp((aim - self.x) / t_left, -top, top)
        if self.lift < target.lift + target.height and (target.x - self.x) * vx > 0:
            room = edge_gap(self.x, target.x + target.v * dt, target.frame.w)
            vx = math.copysign(min(abs(vx), max(room, 0.0) / dt), vx)
        self.x += vx * dt

    def _over(self, target, h):
        """Whether he's down on it, h px up, with his feet at least LAND_ON px onto its top (in
        the game any of him on it counts)."""
        return (
            edge_gap(self.x, target.x, target.frame.w) <= -LAND_ON
            and abs(target.lift + target.height - h) < 5
        )

    def bounce_from(self, h):
        self.state, self.air_t, self.lift, self.jump_h = "bounce", 0.0, h, h
        self.low_rise = None
        self.extra_clear = 0

    def _bounce(self, dt, enemy):
        self.air_t += dt
        if self.rebound and enemy and enemy.rebound_on:
            return self._bounce_back(dt, enemy)
        if self.spin_drop:
            return self._drop_through()
        return self._bounce_off(dt, enemy)

    def _bounce_back(self, dt, enemy):
        low, rise = enemy.height, min(self.tune.BOUNCE_RISE, self.clearance + 1)
        dur = self.tune.bounce_time(rise, self.jump_h - low)
        f = min(self.air_t / dur, 1.0)
        self.lift = self.jump_h + flight(f * dur, rise, self.tune.LET_GO)
        t_left = max(dur - self.air_t, 0.05)
        self._steer(dt, enemy.x + enemy.v * t_left, t_left)
        if f < 1:
            return None
        self.bounce_from(low)
        self.rebound = False
        return "stomp"

    def _drop_through(self):
        """A spin jump goes right through what it kills, with hardly a bounce (the game gives him
        1/2 px a frame up): he just drops to the ground."""
        f = min(self.air_t / max(self.tune.bounce_time(0, self.jump_h), 0.05), 1.0)
        self.lift = self.jump_h * (1 - f * f)
        if self._dropped_in():
            self.spin_drop = False
        elif f >= 1:
            self._land(random.uniform(0.8, 2))
            self.spin_drop = False

    def _bounce_off(self, dt, enemy):
        """Up off it and down: where he was, or, with somewhere to get clear to (`away`), there."""
        if enemy and enemy.heap and self.away is None:
            left = enemy.x - HEAP_GAP - HERO_W
            right = enemy.x + enemy.frame.w + HEAP_GAP
            self.away = left if left + 4 > self.stand_max - right else right
            if self.belt:  # where it's carried away from him
                self.away = left if self.belt > 0 else right
        if self.away is not None and enemy:
            self.away += enemy.carried
        rise, pull, natural = self._bounce_flight()
        dur = natural
        if self.away is not None:
            # off to one side: as long as getting there at his top speed takes (he never goes faster
            # than his run)
            to = self.away
            if self.leap is None:
                if not self.gap_hop and not self._on_stretch(to):
                    # no room for it here: over the gap to the next stretch, if there's one that way
                    nxt = self._next_stretch(1 if to > self.x else -1)
                    if nxt is not None and self._nearer(nxt, to):
                        self.gap_hop = True
                        self.away = to = clamp(to, *self.stretch_stand(*nxt))
                if not self.gap_hop:
                    to = clamp(to, self.stand_min, self.stand_max)
            if self.away_time is None:
                # (off the panel, one bounce however far: any slower and a shell catches him up)
                far = 0.0 if self.leap is not None else abs(to - self.x) / self.top_speed
                self.away_time = max(dur, far)
            dur = self.away_time
        f = min(self.air_t / dur, 1.0)
        if self.high_bounce:
            high = self.tune.HIGH_BOUNCE[1]
            self.lift = (
                self.jump_h + high * math.sin(math.pi * f / 0.5)
                if f < 0.5
                else self.jump_h * (1 - ((f - 0.5) / 0.5) ** 2)
            )
        else:
            self.lift = self.jump_h + flight(f * natural, rise, pull)
        if self.leap is not None:
            self.x += (to - self.x) * min(dt / max(dur - self.air_t + dt, dt), 1.0)
        elif self.away is not None:
            self._steer(dt, to, max(dur - self.air_t, 0.05))
        else:
            self.walk(dt, 6)
        if self._dropped_in():
            self.away_time, self.high_bounce, self.leap = None, False, None
        elif f >= 1:
            leap, self.leap = self.leap, None
            self._land(random.uniform(0.8, 2))
            self.away = self.away_time = None
            if leap is not None:  # down off the side of the panel: he's gone
                self.state, self.exit_dir = "exit", 1 if leap > W / 2 else -1
            self.high_bounce = False

    def _bounce_flight(self):
        """How his bounce goes: (px up it takes him, the pull on him, s till he's down)."""
        # the game's height off a Spiny's back or a Dry Bones' heap, to clear it on the way behind
        # it; straight up and down, only as high as his jump peaked
        rise = (
            self.tune.BOUNCE_RISE
            if self.away is not None
            else min(self.tune.BOUNCE_RISE, self.clearance + 1)
        )
        if self.low_rise is not None:
            rise = min(rise, self.low_rise)
        if self.poured_on:
            pull = self.tune.WADE_DRAG + self.tune.WATERFALL_PULL
            rise = min(rise, self.tune.WADE_RISE**2 / (2 * pull))
            return rise, pull, air_time(rise, pull, self.jump_h)
        if self.high_bounce:
            return rise, self.tune.LET_GO, self.tune.HIGH_BOUNCE[0]
        return rise, self.tune.LET_GO, self.tune.bounce_time(rise, self.jump_h)

    def _sink(self, dt, enemy):
        self.sink_v = min(self.sink_v + self.tune.WADE_SINK * dt, self.tune.WADE_SINK_CAP)
        self.lift = max(0.0, self.lift - self.sink_v * dt)
        if self.away is not None:
            self._steer(dt, clamp(self.away, self.stand_min, self.stand_max), max(dt, 1e-6))
        if self.lift <= 0:
            self._land(random.uniform(0.8, 2))
            self.away, self.sink_v = None, 0.0

    _DOING = {
        "enter": _enter,
        "exit": _exit,
        "to_exit": _to_exit,
        "pipe": _down_pipe,
        "door": _at_door,
        "shift": _shift,
        "jump": _jump,
        "ride": _ride,
        "unride": _unride,
        "bump": _bump,
        "bounce": _bounce,
        "sink": _sink,
    }

    # --- nothing to do about an enemy ------------------------------------------------

    def get_on(self, dt, leaving):
        """Nothing to do about an enemy: wait (for the minute), wander, or head off."""
        if self.hold:
            self.state = "idle"
        elif self.state in ("watch", "hunt", "kick", "carry"):
            self.state, self.timer = "idle", random.uniform(0.5, 1.5)
        elif leaving and self.exits and random.random() < EXIT_CHANCE:
            self.exit_to = random.choice(self.exits)
            self.state, self.exit_dir = "to_exit", random.choice((-1, 1))
        elif leaving:
            near = 1 if self.mid > W / 2 else -1
            side = near if random.random() < 0.75 else -near
            if any((o.x - self.x) * side > 0 for o in self.others):
                side = -side
            reach = self.reachable()  # (he hops the gaps on his way out)
            drop_left, drop_right = reach[0][0] > 0, reach[-1][1] < W - HERO_W
            if drop_left != drop_right:
                side = -1 if drop_right else 1
            self.state, self.exit_dir = "exit", side
        elif self.state == "walk":
            if self._blocked():
                self.face(-self.dir)
            self._turn_at_edge()
            self.walk(dt, self.tune.WALK_SPEED)
            inward = 1 if self.x < self.lo else -1 if self.x > self.hi else 0
            if inward and inward != self.dir:
                self.face(inward)
                if self.slippery:
                    self.vx = 0.0
            # no way to go either way: he stands, rather than turn on the spot
            if self.timer <= 0 or self._blocked():
                self.state, self.timer = "idle", random.uniform(1, 4)
        elif self.timer <= 0:
            self._stroll()

    def _stroll(self):
        """Off for a walk: on this stretch of the floor, or over a gap to another he can reach, the
        longer it is the more often. On one too short to walk, he looks about."""
        here, on = (self.lo, self.hi), self.reachable()
        to = here
        if len(on) > 1 and not self.others and not self.hurry:
            to = random.choices(on, [hi - lo + HERO_W for lo, hi in on])[0]
        if to != here:
            self.step_to(random.uniform(*self.stretch_stand(*to)))
            self.strolling = True
            return
        turn = random.random() < 0.5
        if self.hi - self.lo < HERO_W:
            self.timer = random.uniform(1, 4)
        else:
            self.state, self.timer = "walk", random.uniform(2, 6)
            self.trip = self.swimming and random.random() < self.tune.SWIM_TRIP
        if turn:
            self.face(-self.dir)

    @property
    def low(self):
        """How tall he can make himself for something to pass over: crouched if he can."""
        return art_height(self.look.duck if self.can("duck") else self.look.stand)

    @property
    def offstage(self):
        if self.state == "ride" and self.ride.off_panel:
            return self.lift > GROUND_Y + 1 or self.x > W + 1 or self.x < -17
        return self.state == "exit" and (self.x > W + 1 if self.exit_dir > 0 else self.x < -17)

    @property
    def _pipe_depth(self):
        return art_height(self.look.pipe or self.look.stand) + 2

    @property
    def gone_in(self):
        if self.state == "pipe":
            return self.sink >= self._pipe_depth
        if self.state != "door":
            return False
        wait = self.tune.DOOR_HOLD
        if self.at_ghost_door:
            wait += 3 * self.tune.GHOST_DOOR_STEP + self.tune.GHOST_DOOR_OPEN
        return self.exit_t >= wait

    @property
    def at_ghost_door(self):
        return bool(self.exit_to) and self.exit_to[0] == "ghost_door"

    @property
    def door_step(self):
        """How far the ghost house's doors he's at have opened for him: 0 (shut) to 3."""
        if self.state != "door" or not self.at_ghost_door:
            return 0
        opening = (self.exit_t - self.tune.DOOR_HOLD) / self.tune.GHOST_DOOR_STEP
        return int(min(max(opening + 1, 0), 3))
