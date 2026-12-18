"""The hero (Mario or Luigi): how he moves. What he does about each enemy is responses.py's."""

import math
import random

from ..scene import GROUND_Y, WIDER, W, clamp
from .common import (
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
from .donuts import DonutLifts
from .games import tuning
from .jumps import Jump, WadingJump, WaterfallJump
from .responses import Responses
from .riding import Ride

# How he goes about things on the panel (his moves themselves are his game's tuning: games.py)
EXIT_CHANCE = 0.6  # how often he leaves by a door or pipe, when there's one in view
SPIN_CHANCE = 0.4  # how often he spin-jumps a Galoomba or Rex rather than stomping it
HEAP_GAP = 3  # px clear of a Dry Bones' heap he comes down off it
# px of water over the point that counts him in it, at least (less is only a ripple on a hop that
# grazes the surface: he stays dry, or in, rather than flicker in and out of it)
SKIM = 2.0
# SMW's current (SMWDisX bank_00.asm:10636-10675), in px a frame of tune.CURRENT_SPEED: what pushes him left in the water,
# standing still (on the floor, swimming) and what a walk or swim in it is changed by
CURRENT_IDLE = (0.5, 1.0)
CURRENT_MOVING = (0.25, 0.5)
# on the floor and free to act (not entering, leaving by a door or pipe, or stepping over): what
# he does is up to the enemy, and a belt carries him
ON_FOOT = ("walk", "idle", "watch", "hunt", "kick")


class Hero:
    """Mario (or whoever's in the cast) on the current piece."""

    # What he decides and why, with the numbers, as it happens: the studio's replay sets
    # this to a list and shows it (None: not kept). Each is {"text", "refs"}, refs being
    # what's behind it: ["tune", NAME] (his game's, games.py) or ["setting", key] (the
    # enemy's own).
    notes = None

    def note(self, text, *refs):
        if self.notes is not None:
            self.notes.append({"text": text, "refs": [list(r) for r in refs if r]})

    def __init__(self, look, lo, hi, heading=1, tune=None):
        """heading: which way he's walking as he comes on (1: in from the left).
        tune: his game's tuning (games.py)."""
        self.tune = tune or tuning("SMW")
        self.look, self.lo, self.hi = look, lo, hi
        self.floor_end = (
            None  # on a wider panel: where a drop is, right of his walk (Stage.floor_end)
        )
        self.x, self.dir = (-16.0 if heading > 0 else float(W)), heading
        self.exit_dir = 1
        self.state, self.timer, self.anim = "enter", 0.0, 0.0
        self.enter_to = random.uniform(lo + 6, hi - 6)
        self.skid = 0.0
        self.air_t = self.lift = 0.0
        self.jump_h = 16  # height of whatever we're jumping onto
        self.hurdle = False  # jumping over something rather than onto it
        # px/s he drifts across in a hop out of the way of something thrown
        self.hop_vx = 0.0
        self.hop_lo, self.hop_hi = lo, hi  # ...kept to this stretch
        self.hold = False  # stand and wait (for the enemy timed to the minute)
        self.hurry = False  # the minute's coming: no waiting about on what's here
        self.spin = False  # this jump is a spin jump (SMW, onto a Galoomba)
        # the water on this scene: px over the ground of its surface (math.inf: under water from top
        # to bottom), or None: dry
        self.water_top = None
        self.waterfall = False  # ...pouring down on him (SMB3 4-1)
        # the ice underfoot: True (all of it), [(x0, x1), ...] (the stretches of the panel that
        # are), or None
        self.ice = None
        # a conveyor belt underfoot: px/s it carries him across (negative: left), or 0
        self.belt = 0.0
        # the water's current (SMW): px/s it pushes him at 1 px a frame of it (negative: left), or 0
        self.current = 0.0
        # he was in the water last frame (it takes him in at his head, keeps him to his middle)
        self.soaked = False
        self.sink_v = 0.0  # px/s down, sinking back to the floor after landing in the water
        self.splashes = []  # going in or out of the water's surface: [x, age, pick]
        self._wet = None  # whether he was in the water last frame (for the splash)
        # (his look, how far up him the game checks for water: his middle, his head)
        self._wet_at = (None, 0.0, 0.0)
        self.vx = 0.0  # px/s across (on ice, where it carries over)
        self.moved = False  # walked this frame
        self.running = False  # ...at a run (or picking up speed to it): his run pose
        self.stroke = 0.0  # how far through a swimming stroke (0-1)
        self.trip = False  # under water: this stroll is a swim, not a walk on the seabed
        self.shift_to = None  # where he's stepping over to, to make room for what's coming
        self.exits = []  # doors and pipes in view he can leave by: [(kind, x, width)]
        self.exit_to = None  # ...the one he's going for: (kind, x, width)
        self.sink = 0.0  # px he's gone down a pipe
        self.exit_t = 0.0  # s he's stood at the door
        self.bob, self.bob_v = 0.0, 0.0  # px off the seabed as he swims, and px/s up
        # bounce straight back onto it (a Rex, squashed by the first stomp)
        self.rebound = False
        self.kick_t = 0.0  # s left of his kick pose
        self.away = None  # where he bounces back to, off a Dry Bones' heap
        self.away_time = None  # ...and how long that bounce takes
        self.ducking = False  # crouched, as something passes over his head
        self.looking = False  # looking up at something well over his head
        self.high_bounce = False  # bouncing off a Grinder
        self.spin_drop = False  # dropping through what a spin jump just killed
        self.ground_x = 0.0  # where he took off from, in a jump
        self.star = 0.0  # s of star power left
        self.dust = []  # puffs of dust from a skid: [x, age]
        self.dust_t = 0.0
        self.extra_clear = 0  # px higher this jump goes (onto a Grinder)
        # enemies still about but done with (a Dry Bones walking off): keep clear
        self.others = []
        self.donuts = DonutLifts(self)  # the donut lifts in the floor (SMB3), if any
        self.responses = Responses(self)  # what he does about an enemy
        self.bass_jump = None  # a jump onto a Boss Bass's head as it leaps, while he's in one
        self.ride = None  # his ride on a Para-Beetle, while he's on one (or hopping off it)
        # the scene may end now: he can ride one off the panel (set by the scene)
        self.ride_off = False

    def walk_on(self):
        """On again from the side he came from, as at the start of a scene."""
        self.x = -16.0 if self.dir > 0 else float(W)
        self.state, self.timer, self.anim = "enter", 0.0, 0.0
        self.skid = self.lift = self.vx = 0.0

    def pick_spin(self, enemy):
        """Whether to spin-jump onto this one (a Galoomba or Rex, now and then)."""
        how = enemy.spin_jump
        self.spin = (
            self.can("spin")
            and (how == "always" or (how == "maybe" and random.random() < SPIN_CHANCE))
            and not self.swimming
        )  # (under water any button's a stroke: no spin jump)

    @property
    def clearance(self):
        """How far over an enemy's head he jumps: less the taller he is (SMW's
        22px Mario), as each extra px of him is a px more off the top, but never
        less than HEAD_CLEAR (to be over it long enough to come in over it)."""
        return max(self.tune.HEAD_CLEAR, self.tune.CLEARANCE - (self.look.stand.h - 16))

    def can(self, move):
        """Whether he makes this move: his game has it (its tuning's MOVES) and his
        sheet has the frames for it."""
        if move == "run":
            # (his run is his walk's frames, faster: the arms-out frames only come at full
            # power, the P-meter full, which takes over 140 px at a run, more than the panel)
            return move in self.tune.MOVES and bool(self.look.walk)
        return move in self.tune.MOVES and bool(getattr(self.look, move, None))

    @property
    def mid(self):
        """His middle, across."""
        return self.x + HERO_MID

    # --- the water and the ice -------------------------------------------------------

    def _wet_points(self):
        if self._wet_at[0] is not self.look:
            tall = art_height(self.look.stand)
            self._wet_at = (self.look, tall * self.tune.WET_AT, tall * self.tune.WET_HEAD)
        return self._wet_at

    @property
    def wet_at(self):
        """How far up him the game looks for water, to keep him in it (SMB3: 12 px up a 16 px Mario; SMW's: his middle)."""
        return self._wet_points()[1]

    @property
    def head_at(self):
        """...and to take him in (SMW: his head; SMB3's the same point)."""
        return self._wet_points()[2]

    def _deep(self, at):
        """How far off the floor he is when the water's surface is at `at` px up him: the water's depth over that
        point of him on the floor (0 if it isn't, or only by a ripple, SKIM)."""
        depth = self.water_top - at
        return depth if depth >= SKIM else 0.0

    @property
    def in_at(self):
        """How far off the floor he's in the water's reach, rising or coming down (math.inf under water from top
        to bottom; None if dry): the water takes him in when it's over his head, SMW's (SMB3's one point)."""
        if self.water_top is None:
            return None
        return self._deep(self.head_at)

    @property
    def out_at(self):
        """How far off the floor he's out of the water, once in it (math.inf under water; None if dry)."""
        if self.water_top is None:
            return None
        return max(self._deep(self.wet_at), self.in_at)

    @property
    def in_water(self):
        """In the water: it's over his head, or (SMW) it's over his middle and he was in it already. A hop that
        peaks only a little over the surface (SKIM) doesn't come out of it. A jump out of it (head clear, up and
        jump) leaves it from then on: it's the head's coming out that sets him free, not his middle's."""
        if self.water_top is None:
            return False
        if self.lift < self.in_at:
            return True
        if self.state == "jump" and self.soaked and self._wades(self.peak):
            return False
        return (self.soaked and self.lift < self.out_at) or self._skims()

    def _skims(self):
        """In a jump from the water that only grazes its surface: he stays in the water throughout."""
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
        """In a waterfall now."""
        return self.waterfall and self.in_water

    @property
    def slippery(self):
        """On ice: all the floor's, or the stretch under his middle is."""
        if self.ice is None or self.ice is True:
            return bool(self.ice)
        return any(x0 <= self.mid < x1 for x0, x1 in self.ice)

    # --- his jumps -------------------------------------------------------------------

    def jump_of(self, peak):
        """His jump from the floor here that peaks `peak` px up (jumps.py): in a wade or a
        waterfall the water has its say."""
        if self._wades(peak):
            return WadingJump(peak, self.tune, self.in_at)
        if self.waterfall:
            return WaterfallJump(peak, self.tune)
        return Jump(peak, self.tune)

    @property
    def peak(self):
        """How high the jump he's in goes."""
        return self.jump_h + self.clearance + self.extra_clear

    def _wades(self, peak):
        """Whether a jump `peak` px up takes him out of the water he's wading in."""
        return self.wading and peak > self.in_at + SKIM

    def contact_time(self, height, clearance=None):
        """Seconds from take-off until he lands on something `height` px tall."""
        clearance = self.clearance if clearance is None else clearance
        return self.jump_of(height + clearance).land_time(height)

    @property
    def top_speed(self):
        """His top speed across in the air: his run (the game keeps his speed from the
        ground; he's coming at it at a run), or his swimming speed in the water (out of
        it too, wading: he set off from it at that)."""
        if self.swimming or self.wading:
            return self.tune.WALK_SPEED * self.tune.SWIM_SLOW
        return self.tune.RUN_SPEED

    def takeoff_gap(self, h, w, approach):
        """How far off (edge to edge) he takes off to come down on something h tall and
        w wide that's coming at him at `approach` px/s: so that, at his top speed, he
        lands over its middle, but never so close that he'd be into its side before
        he's up over its head."""
        return self.takeoff(h, w, approach)[0]

    def takeoff(self, h, w, approach):
        """takeoff_gap, and what goes into it: (gap, over_middle, clear_of_side,
        closing speed, s till he's past its top going up, s till he's down on it)."""
        peak = h + self.clearance
        closing = self.top_speed + approach
        jump = self.jump_of(peak)
        # past its head going up, and coming down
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
        """Near enough to take off for it now."""
        return (
            edge_gap(self.x, e.x, e.frame.w)
            <= self.takeoff_gap(e.lift + e.height, e.frame.w, self.approach(e)) + slack
        )

    def approach(self, e):
        """px/s it's coming at him (less than 0: going away)."""
        return -e.v * (1 if e.x > self.x else -1)

    @staticmethod
    def behind(e):
        """Where he comes down behind a walker he's bounced off the back of (a Spiny):
        just clear of its back, as beside a shell; it walks on away from him."""
        return e.x - HERO_W - KICK_GAP if e.dir > 0 else e.x + e.frame.w + KICK_GAP

    def _blocked(self):
        """Something he's done with but mustn't touch is just ahead (a Dry Bones walking off)."""
        return any(
            0 <= edge_gap(self.x, o.x, o.frame.w) < SAFE_GAP and (o.x - self.x) * self.dir > 0
            for o in self.others
        )

    @property
    def stand_min(self):
        """How far left he can be, whatever he's doing about an enemy: some of him off the panel's
        side, or past his walk, if it's floor there; on a wider panel, not out over a drop."""
        return STAND_MIN if not WIDER or self.lo <= 0 else self.lo + STAND_MIN

    @property
    def stand_max(self):
        """...and how far right."""
        return STAND_MAX if not WIDER or self.floor_end is None else self.floor_end - HERO_W + 8

    @property
    def stand_span(self):
        """The stretch of the floor he can stand on, (lo, hi): this scene's, short of the panel's
        sides."""
        return max(self.lo, self.stand_min), min(self.hi, self.stand_max)

    def walk_span(self):
        """...and what of it he can walk to from where he is: short of any donut lift that's gone
        or falling."""
        return self.donuts.within(*self.stand_span)

    @property
    def hop_span(self):
        """The stretch he's kept to as he drifts in a hop, (lo, hi): where he can stand, or where
        he is if that's outside it."""
        lo, hi = self.stand_span
        return min(lo, self.x), max(hi, self.x)

    def _take_off(self, up, over, vx=0.0, span=None, extra=0, spin=False):
        """Into a jump, of either kind: all there is to one, so none is left over from the last."""
        self.state, self.air_t = "jump", 0.0
        self.jump_h, self.hurdle = up, over
        self.hop_vx = vx
        self.hop_lo, self.hop_hi = span or self.hop_span
        self.extra_clear, self.spin = extra, spin

    def jump_onto(self, top, extra=0, spin=False):
        """Jump onto something whose top is `top` px up: he steers over it in the air, and comes
        down on its head. extra: px higher than he'd go over its head."""
        self._take_off(top, False, extra=extra, spin=spin)

    def jump_over(self, up, vx=0.0):
        """Jump clean over something, `up` px up (and his clearance): straight up and down, or
        drifting across at vx px/s."""
        self._take_off(up, True, vx)

    def drift(self, up, dx):
        """px/s across that takes him dx px over a jump_over `up` px up."""
        return dx / self.jump_of(up + self.clearance).time

    def hop_to(self, target, up):
        """Hop over to target, drifting across in one jump: at his run, or slower if the hop can be
        short (at least `up` px up). Over anything that's between, in or out of his walk."""
        dist = target - self.x
        total = max(abs(dist) / self.top_speed, self.jump_of(up).time)
        # (so its time is total)
        peak = self.tune.JUMP_GRAVITY * (total / 2) ** 2 / 2
        if dist:
            self.face(1 if dist > 0 else -1, skid=False)
        # (a low hop, just as high as gets him across at his run: under his clearance over an enemy)
        extra = peak - self.clearance
        self._take_off(0.0, True, dist / total, (self.stand_min, self.stand_max), extra)

    def step_to(self, spot):
        """Step over to spot (to make room for what's coming), then stand there."""
        self.state, self.shift_to = "shift", spot

    @property
    def airborne(self):
        return self.state in ("jump", "bounce", "bump", "sink", "unride")

    @property
    def busy(self):
        """Dealing with an enemy (or walking on/off), so no new enemy yet."""
        return self.state not in ("walk", "idle")

    def face(self, d, skid=True):
        if self.ducking and not self.airborne:
            return  # ducked, he stays as he is till it's past
        if self.donuts.to is not None and not self.airborne:
            return  # stepping off a donut lift: that way till he's off it
        if d != self.dir:
            self.dir = d
            # (never in water: SMW skids only on land)
            if skid and self.can("skid") and not self.swimming:
                self.skid = self.tune.SKID_TIME

    @property
    def stroking(self):
        """Under water and swimming (on and off the panel, or a stroll that's a swim),
        rather than standing or walking on the seabed."""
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
            # over donut lifts, at a run: his walk takes longer to cross one than the 32
            # frames it holds him (as a player, he doesn't dawdle on them)
            speed, self.running = max(speed, self.donuts.speed), True
        if self.slippery:
            # slow to pick up speed (and to turn round), however hard his feet are going
            speed *= self.tune.ICE_SLOW
            target = self.dir * speed
            self.vx += clamp(target - self.vx, -self.tune.ICE_ACCEL * dt, self.tune.ICE_ACCEL * dt)
        else:
            self.vx = self.dir * speed
        self.x += self.vx * dt
        self.moved = True

    @property
    def sliding(self):
        """On ice, carried on after he's stopped walking."""
        return self.slippery and not self.moved and abs(self.vx) > 1 and not self.airborne

    def _turn_at_edge(self):
        """On ice, turns him round while his braking distance (v²/2a) still stops him short of lo or hi."""
        if not self.slippery or self.vx * self.dir < 0:
            return
        gap = (self.hi - self.x) if self.dir > 0 else (self.x - self.lo)
        if gap <= self.vx * self.vx / (2 * self.tune.ICE_ACCEL):
            self.face(-self.dir)

    def _held_to_floor(self):
        """On ice, on the floor's own ends (lo, hi): carried out to one, he stops there."""
        if not self.slippery or self.state not in ON_FOOT or not self.vx:
            return
        edge = self.hi if self.vx > 0 else self.lo
        if (self.x - edge) * self.vx >= 0:
            self.x, self.vx = edge, 0.0

    def _carried(self, walking=False):
        """px/s the floor's belt and the water's current carry him (negative: left): the belt standing on the floor,
        the current in the water (SMW's), on the floor or afloat, a walk or swim in it changed by less than standing."""
        on_floor = not self.airborne and self.state in ON_FOOT
        v = self.belt if on_floor else 0.0
        if self.current and self.in_water and (on_floor or self.state == "sink"):
            v += (
                self.current
                * (CURRENT_MOVING if walking else CURRENT_IDLE)[self.lift > 0.5 or self.stroking]
            )
        return v

    def _belt_heels(self, enemy):
        """Carried by a belt or the current, with something close just ahead of him in the way it carries him: he
        digs his heels in (as on ice: _heels_in), rather than be carried into it."""
        carried = self._carried(self.moved)
        if not carried or enemy is None or not enemy.on_screen:
            return False
        ahead = (enemy.x + enemy.frame.w / 2 - self.mid) * carried > 0
        return ahead and edge_gap(self.x, enemy.x, enemy.frame.w) < SAFE_GAP

    def belt_drift(self, t, x=None, walking=False):
        """How far (px, across) a belt (or SMW's water: a current) carries him standing on the floor for t s, from x
        (default: where he is; walking: a walk or swim in the current, not standing): none off a belt or out of
        the water or in the air, and held at the floor's ends, as on ice."""
        v = self._carried(walking)
        if not v:
            return 0.0
        x = self.x if x is None else x
        lo, hi = self.walk_span()
        to = x + v * t
        # (a man already past the end is not pulled back to it)
        to = max(to, min(lo, x)) if v < 0 else min(to, max(hi, x))
        return to - x

    def _splash(self, dt):
        """Wading, a splash where he goes into or out of the water's surface (SMB3)."""
        for splash in self.splashes:
            splash[1] += dt
        self.splashes = [
            splash for splash in self.splashes if splash[1] < 6 * self.tune.SPLASH_FRAME
        ]
        wet = self.in_water if self.wading else None
        if wet is not None and self._wet is not None and wet != self._wet:
            # (which of each pair of its frames)
            self.splashes.append([self.mid, 0.0, random.random()])
        self._wet = wet

    def _into_water(self):
        """Come down into the water's surface (wading): it stops him there (SMB3), and he sinks."""
        self.state, self.air_t, self.lift, self.sink_v = "sink", 0.0, self.in_at, 0.0

    def _dropped_in(self):
        """Wading, coming down off something into the water: into it he goes (True), or not yet."""
        if self.wading and self.lift < self.in_at <= self.jump_h:
            self._into_water()
            return True
        return False

    def _swim(self, dt, enemy):
        """Under water: a stroke at the start of each swim cycle lifts him a few px off the
        seabed, and he sinks back; not while something's passing over (he stays down)."""
        if not self.swimming or self.airborne:
            self.bob = self.bob_v = 0.0
            return
        moving = self.moved or self.state in ("enter", "exit", "shift")
        drag, sink = self.tune.SWIM_DRAG, self.tune.SWIM_SINK
        if self.waterfall:  # (pushed down harder: SWIM_DRAG is the water's 1/16 a frame)
            drag, sink = (
                drag * (1 + self.tune.WATERFALL_PULL / self.tune.WADE_DRAG),
                sink * self.tune.WATERFALL_SINK,
            )
        if not self.stroking:
            # standing or walking on the seabed: down he settles, no strokes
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
            # a stroke (back near the seabed): up off it
            self.bob_v = self.tune.SWIM_KICK
        self.bob_v = max(self.bob_v - drag * dt, -sink)
        if overhead:
            self.bob_v = min(self.bob_v, -sink)  # (straight back down)
        self.bob = max(0.0, self.bob + self.bob_v * dt)
        if self.wading and self.bob > self.in_at - 1:
            # (wading, a stroke goes no higher than his head's clear of the water: the game caps it there, SMW's
            # at 1/4 px a frame up; SMB3's the one point)
            self.bob, self.bob_v = max(self.in_at - 1, 0.0), min(self.bob_v, 0.0)
        if self.bob == 0.0:
            self.bob_v = max(self.bob_v, 0.0)
        self.lift = self.bob

    def _heels_in(self, enemy):
        """On ice, with something close: he digs his heels in and stops."""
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
        """On ice, when he isn't walking he slides on, slowing (but not into anything)."""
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
        """Advance; returns what he does to the enemy, if he does: 'stomp', 'kick', 'star' or
        'starkill'."""
        if self.state != "jump":
            self.ground_x = self.x  # (so, in a jump, where he took off)
            self.bass_jump = None
        self.moved = False
        self.running = False
        self._count_down(dt)
        x_was = self.x
        self.donuts.count(dt, enemy)  # (even mid-skid)
        self._look_about(enemy)  # (even mid-skid)
        if enemy and enemy.state == "fly":
            self.skid = 0.0  # no time for a skid with a Bullet Bill coming
        if self.skid > 0 and not self.airborne:
            self.skid -= dt
            if self.slippery:
                self._skid_ice(dt, enemy)
            # (turning on the spot: a belt doesn't carry him meanwhile, or he'd be into what he's
            # turned to kick, as he kicks it)
            return None
        if self.state in ON_FOOT:
            event = self._on_foot(dt, enemy, leaving)
        else:
            event = self._DOING[self.state](self, dt, enemy)
        if self.state == "sink":
            self.air_t += dt
        if self.state not in ON_FOOT:
            self.donuts.to = None
        self._slide(dt, enemy)
        self._swim(dt, enemy)
        self._splash(dt)
        self.soaked = self.in_water
        if not self._belt_heels(enemy):
            # (a conveyor belt, SMB3 6-F3, or SMW's current: carried along)
            self.x += self.belt_drift(dt, walking=self.moved)
        # (on foot, never over a donut lift that's gone or falling)
        self.donuts.keep_off_holes(x_was)
        riding_off = self.state == "ride" and self.ride.off_panel
        if self.state not in ("enter", "exit") and not riding_off:
            self.x = clamp(self.x, self.stand_min, self.stand_max)
        self._look_about(enemy)
        if not self.airborne:
            self.spin = False  # (a spin jump's over)
        return event

    def _count_down(self, dt):
        """What runs out by itself, whatever he's doing."""
        self.anim += dt
        self.timer -= dt
        self.kick_t = max(0.0, self.kick_t - dt)
        self.star = max(0.0, self.star - dt)
        # puffs of dust kicked up from his feet as he skids round (SMW)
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
        """Ducked under what's passing over him, or looking up at it."""
        self.ducking = self.responses.ducks_under(enemy)
        self.looking = not self.ducking and self.responses.looks_up_at(enemy)

    def _land(self, rest):
        """Down on the floor: he stands there for `rest` s."""
        self.state, self.lift, self.timer = "idle", 0.0, rest

    def _steer(self, dt, to, t_left):
        """In the air: across to `to`, there in t_left s if that's no faster than his top speed."""
        self.x += clamp((to - self.x) / t_left, -self.top_speed, self.top_speed) * dt

    # What he does in each state he's not free to act in (ON_FOOT: _on_foot), a frame of it. Each
    # returns "stomp" if he comes down on the enemy.

    def _on_foot(self, dt, enemy, leaving):
        """On the floor and free to act: he deals with the enemy, or gets on."""
        before = self.x, self.skid
        event = self.responses.act(dt, enemy, leaving)
        self.donuts.step_off(dt, enemy, before, event)
        return event

    def _enter(self, dt, enemy):
        """Walking on, to a spot picked as he came."""
        self.walk(dt, self.tune.WALK_SPEED)
        if (self.x - self.enter_to) * self.dir >= 0:
            self.state, self.timer = "idle", random.uniform(0.5, 2)

    def _exit(self, dt, enemy):
        """Off by a side, at a run."""
        self.face(self.exit_dir)
        if not self._blocked():
            self.walk(dt, self.tune.RUN_SPEED if self.can("run") else self.tune.WALK_SPEED)

    def _to_exit(self, dt, enemy):
        """Over to the middle of the door, or of the pipe's mouth."""
        kind, ex, ew = self.exit_to
        to = ex + ew / 2 - 8
        gap = to - self.x
        if abs(gap) <= 0.6:
            self.x, self.state, self.exit_t, self.sink = to, kind, 0.0, 0.0
            return
        self.face(1 if gap > 0 else -1)
        self.walk(dt, self.tune.WALK_SPEED)
        if abs(to - self.x) > abs(gap):
            self.x = to  # (don't overshoot)

    def _down_pipe(self, dt, enemy):
        """Going down it, till he's all in (gone_in)."""
        self.sink = min(self.sink + self.tune.PIPE_SINK * dt, self._pipe_depth)

    def _at_door(self, dt, enemy):
        """Looking up at it: up opens a door."""
        self.exit_t += dt

    def _shift(self, dt, enemy):
        """Stepping over to make room for what's coming (step_to)."""
        gap = self.shift_to - self.x
        if abs(gap) <= 0.5:
            self.state, self.timer, self.x = "idle", 0.6, self.shift_to  # right on the spot
        else:
            self.face(1 if gap > 0 else -1)
            self.x += clamp(gap, -self.tune.WALK_SPEED * dt, self.tune.WALK_SPEED * dt)

    def _ride(self, dt, enemy):
        if self.ride.over and enemy is not None and enemy.carries:
            self.ride.cross(dt, enemy)
        else:
            self.ride.carry(enemy)

    def _unride(self, dt, enemy):
        self.ride.come_down(dt)

    def _bump(self, dt, enemy):
        """A little hop on the spot: something's come up into the soles of his feet."""
        self.air_t += dt
        f = min(self.air_t / self.tune.jump_time(self.tune.BUMP_HEIGHT), 1.0)
        self.lift = self.tune.BUMP_HEIGHT * arc(f)
        if f >= 1:
            self._land(random.uniform(1, 2))

    def _jump(self, dt, enemy):
        """In a jump, over something or onto it (_take_off)."""
        if self.bass_jump is not None:
            return self.bass_jump.update(self, dt, enemy)
        jump = self.jump_of(self.peak)
        target, h = None, self.jump_h
        if enemy and not self.hurdle:
            on_foot = enemy.state == "walk" and enemy.on_screen
            target = enemy if on_foot or enemy.steer_onto else None
        if target:
            # (taken off at it mid-hop: down onto its head where it is now, not where it was)
            h = min(h, target.lift + target.height)
        self.air_t += dt
        self.lift = jump.lift_at(self.air_t)
        land_t = jump.land_time(h)
        if target:
            self._steer_onto(target, dt, max(land_t - self.air_t, 0.05))
        elif self.hurdle:
            # straight up and down (or drifting, a dodge); it goes under us
            self.x += self.hop_vx * dt
            if self.hop_vx:
                self.x = clamp(self.x, self.hop_lo, self.hop_hi)  # (down on the floor)
        else:
            self.x += self.dir * min(self.tune.WALK_SPEED, self.top_speed) * dt
        if target and self.air_t >= land_t and self._over(target, h):
            if target.rideable:
                self.ride = Ride(self, target)  # (he rides it, it's not stomped)
                return None
            self.bounce_from(h)
            return "stomp"
        if jump.back_in_water(self.air_t) and not (target and h < self.in_at):
            # back down to the surface: it stops him there (coming down on something under
            # the surface, deep water, he sinks onto it still in the jump: WadingJump has it)
            self._into_water()
            self.extra_clear = 0
        elif self.air_t >= jump.time:
            self._land(0.5)
            self.extra_clear = 0
        return None

    def _steer_onto(self, target, dt, t_left):
        """In a jump onto it, down on its head t_left s from now: across to over its middle."""
        top = self.top_speed
        aim = target.x + (target.frame.w - HERO_W) / 2 + target.v * t_left
        vx = clamp((aim - self.x) / t_left, -top, top)
        if self.lift < target.lift + target.height and (target.x - self.x) * vx > 0:
            # not up over its head yet: no further than its side
            room = edge_gap(self.x, target.x + target.v * dt, target.frame.w)
            vx = math.copysign(min(abs(vx), max(room, 0.0) / dt), vx)
        self.x += vx * dt

    def _over(self, target, h):
        """Whether he's down on it, h px up, with his feet at least LAND_ON px onto its top (as in
        the game, any of him on it counts; he aims for its middle)."""
        return (
            edge_gap(self.x, target.x, target.frame.w) <= -LAND_ON
            and abs(target.lift + target.height - h) < 5
        )

    def bounce_from(self, h):
        """Into a bounce, off something h px up."""
        self.state, self.air_t, self.lift, self.jump_h = "bounce", 0.0, h, h
        self.extra_clear = 0

    def _bounce(self, dt, enemy):
        """Off what he's come down on."""
        self.air_t += dt
        if self.rebound and enemy and enemy.rebound_on:
            return self._bounce_back(dt, enemy)
        if self.spin_drop:
            return self._drop_through()
        return self._bounce_off(dt, enemy)

    def _bounce_back(self, dt, enemy):
        """Off a Rex's head and straight back down on its squashed self."""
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
            # Off a Dry Bones' heap and down just beside it, on the roomier side (as close as
            # off anything else); he steps back clear of it while it lies there.
            left = enemy.x - HEAP_GAP - HERO_W
            right = enemy.x + enemy.frame.w + HEAP_GAP
            self.away = left if left + 4 > self.stand_max - right else right
        rise, pull, natural = self._bounce_flight()
        dur = natural
        if self.away is not None:
            # off to one side: as long as getting there at his top speed takes (a
            # longer way floats him, the panel's: he never goes faster than his run)
            to = clamp(self.away, self.stand_min, self.stand_max)
            if self.away_time is None:
                self.away_time = max(dur, abs(to - self.x) / self.top_speed)
            dur = self.away_time
        f = min(self.air_t / dur, 1.0)
        if self.high_bounce:
            # off a Grinder: up while it rolls on under, then down
            high = self.tune.HIGH_BOUNCE[1]
            self.lift = (
                self.jump_h + high * math.sin(math.pi * f / 0.5)
                if f < 0.5
                else self.jump_h * (1 - ((f - 0.5) / 0.5) ** 2)
            )
        else:
            self.lift = self.jump_h + flight(f * natural, rise, pull)
        if self.away is not None:  # (or off a Spiny's back, to behind it)
            self._steer(dt, to, max(dur - self.air_t, 0.05))
        else:
            self.walk(dt, 6)
        if self._dropped_in():
            # (it stops him dead: no further across, unless he's to get clear of something)
            self.away_time, self.high_bounce = None, False
        elif f >= 1:
            self._land(random.uniform(0.8, 2))
            self.away = self.away_time = None
            self.high_bounce = False

    def _bounce_flight(self):
        """How his bounce goes: (px up it takes him, the pull on him, s till he's down)."""
        # (the game's height off a Spiny's back or a Dry Bones' heap, to clear it on the
        # way behind it; straight up and down, only as high as his jump peaked)
        rise = (
            self.tune.BOUNCE_RISE
            if self.away is not None
            else min(self.tune.BOUNCE_RISE, self.clearance + 1)
        )
        if self.poured_on:
            # (in a waterfall: no higher than a stroke gets him against it, and pulled down by it)
            pull = self.tune.WADE_DRAG + self.tune.WATERFALL_PULL
            rise = min(rise, self.tune.WADE_RISE**2 / (2 * pull))
            return rise, pull, air_time(rise, pull, self.jump_h)
        if self.high_bounce:
            return rise, self.tune.LET_GO, self.tune.HIGH_BOUNCE[0]
        return rise, self.tune.LET_GO, self.tune.bounce_time(rise, self.jump_h)

    def _sink(self, dt, enemy):
        """Landed in the water (wading): from a standstill at its surface, he sinks back to the
        floor."""
        self.sink_v = min(self.sink_v + self.tune.WADE_SINK * dt, self.tune.WADE_SINK_CAP)
        self.lift = max(0.0, self.lift - self.sink_v * dt)
        if self.away is not None:  # (still to get clear of what he bounced off)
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
        elif self.state in ("watch", "hunt", "kick"):
            self.state, self.timer = "idle", random.uniform(0.5, 1.5)
        elif leaving and self.exits and random.random() < EXIT_CHANCE:
            # By a door or down a pipe; the next scene he walks on from either side.
            self.exit_to = random.choice(self.exits)
            self.state, self.exit_dir = "to_exit", random.choice((-1, 1))
        elif leaving:
            # Off by the nearer side, mostly; the next scene he walks on from the other.
            near = 1 if self.mid > W / 2 else -1
            side = near if random.random() < 0.75 else -near
            if any((o.x - self.x) * side > 0 for o in self.others):
                side = -side  # not off after a Dry Bones walking that way
            drop_left, drop_right = self.lo > 0, self.hi < W - HERO_W
            if drop_left != drop_right:
                side = -1 if drop_right else 1  # the floor ends short of one side: off by the other
            self.state, self.exit_dir = "exit", side
        elif self.state == "walk":
            if self._blocked():
                self.face(-self.dir)  # not into a Dry Bones walking off
            self._turn_at_edge()
            self.walk(dt, self.tune.WALK_SPEED)
            out = max(self.lo - self.x, self.x - self.hi)
            if WIDER and out > 4:
                self.face(1 if self.x < self.lo else -1)  # (far out after something: he walks back)
            elif out > 0:
                self.x = clamp(self.x, self.lo, self.hi)
                self.face(-self.dir)
                if self.slippery:
                    self.vx = 0.0  # (stopped at the edge: not carried back out over it)
            if self.timer <= 0:
                self.state, self.timer = "idle", random.uniform(1, 4)
        elif self.timer <= 0:
            self.state, self.timer = "walk", random.uniform(2, 6)
            # (under water: swim it)
            self.trip = self.swimming and random.random() < self.tune.SWIM_TRIP
            if random.random() < 0.5:
                self.face(-self.dir)

    @property
    def low(self):
        """How tall he can make himself for something to pass over: crouched if he can."""
        return art_height(self.look.duck if self.can("duck") else self.look.stand)

    @property
    def offstage(self):
        if self.state == "ride" and self.ride.off_panel:  # carried off on it
            return self.lift > GROUND_Y + 1 or self.x > W + 1 or self.x < -17
        return self.state == "exit" and (self.x > W + 1 if self.exit_dir > 0 else self.x < -17)

    @property
    def _pipe_depth(self):
        """px down a pipe he's all in it."""
        return art_height(self.look.pipe or self.look.stand) + 2

    @property
    def gone_in(self):
        """All the way down the pipe, or at the door long enough: the screen can go dark."""
        if self.state == "pipe":
            return self.sink >= self._pipe_depth
        return self.state == "door" and self.exit_t >= self.tune.DOOR_HOLD
