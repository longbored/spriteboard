"""The hero (Mario or Luigi): how he moves, and what he does about each enemy."""

import math
import random

from ..scene import GROUND_Y, H, W, clamp
from .common import (
    HERO_MID,
    HERO_W,
    KICK_GAP,
    KICK_REACH,
    SAFE_GAP,
    STAND_MAX,
    STAND_MIN,
    _hue_shift,
    air_time,
    arc,
    art_height,
    contact_f,
    edge_gap,
    flight,
)
from .dodge import (
    ACT_WITHIN,
    HOPS,
    LATER,
    RUN_SHARE,
    STEP,
    choose,
    delayed,
    first_hit,
    plans,
    run_distance,
)
from .games import tuning
from .settings import settings_of

# How he goes about things on the panel (his moves themselves are his game's tuning: games.py)
HURDLE_H = 30  # how high (plus CLEARANCE) the hero jumps to clear one
EXIT_CHANCE = 0.6  # how often he leaves by a door or pipe, when there's one in view
SPIN_CHANCE = 0.4  # how often he spin-jumps a Galoomba or Rex rather than stomping it
LAND_ON = 5  # px at least of his feet on something for a stomp to count
HEAP_GAP = 3  # px clear of a Dry Bones' heap he comes down off it
BLAST_CLEAR = 3  # px more he keeps out of a lit Bob-omb's blast than its reach
# px: he hops off a Para-Beetle before his head would be this near the panel's top
RIDE_HEAD = 2
RIDE_HOP = 2  # px up he hops off one (back the way it's come, to the floor)
# px from a side of the panel he's carried to, riding one: he hops off before that
RIDE_SIDE = 14
# s to spare: he steps off a donut lift in time to be off it this long before tune.DONUT_TIME (a
# skid he's in the middle of, 0.2 s, and the panel's frames)
DONUT_SPARE = 0.25
DONUT_STEP = 20  # px at most he has to step, to be off the ones he's on (from straddling two)
DONUT_FRESH = 0.25  # ...onto ones he's been on less than this of DONUT_TIME (or off them)
# px still clear of a walker timed to the minute, when he takes off for it, he'll step off one
# towards
DONUT_NEAR = 3
# chance a donut lift he gets on is one he lets fall (when nothing's about: Hero.donut_quiet)
DONUT_DROP = 0.15
# px up at least a hop off a donut lift goes (higher only as far as needs to get him across)
DONUT_HOP_UP = 8
# px up at most a running jump over a gone donut lift goes (SMB3's full jump, A held: 70.7 px; off
# the top of the panel for a moment), so how far across one gets him
DONUT_LEAP_UP = 70
# px of his walk at least, with only donut lifts in it, he keeps to; less, and he jumps over a gone
# one to more room (or the floor) when he can
DONUT_ROOM = 40
# chance, on donut lifts with no floor to go to, he hops where he is to keep one up
DONUT_STILL = 0.3
# px along at least he runs to, on donut lifts with no floor (not the next one over)
DONUT_FAR = 24
DONUT_PAUSE = 0.2  # s he's on one before he moves on, on donut lifts with no floor
# what of his 16 px frame stands on the floor (4 px of it is blank either side)
FEET = (4, 12)
# px of water over the point that counts him in it, at least (less is only a ripple on a hop that
# grazes the surface: he stays dry, or in, rather than flicker in and out of it)
SKIM = 2.0
# SMW's current (SMWDisX bank_00.asm:10636-10675), in px a frame of tune.CURRENT_SPEED: what pushes him left in the water,
# standing still (on the floor, swimming) and what a walk or swim in it is changed by
CURRENT_IDLE = (0.5, 1.0)
CURRENT_MOVING = (0.25, 0.5)
# on the floor, where a belt carries him (not entering, leaving by a door or pipe, or stepping over)
BELT_STATES = ("walk", "idle", "watch", "hunt", "kick")

# How each way of dealing with an enemy (Hero._<way>, from its `response`) reads in the
# studio's replay; one missing reads as its docstring's first sentence
WAYS = {
    "go_for": "It's on foot: he lets it come in a way, then heads for it and jumps on it",
    "time_jump": "It's flying at him: he stands and times a jump onto it, or clean over it",
    "stop_shell": "Its shell's coming back at him: he times a stomp onto it, to stop it",
    "kick_shell": "A shell: he goes and kicks it",
    "watch_it": "He stands and watches it",
    "watch_pass": "It's passing by: he stands still and watches it go",
    "watch_catch": "He waits while it catches the shell",
    "let_back_in": "The Koopa out of its shell: he lets it get back in (or, if it's near, keeps clear of it)",
    "dodge": "It throws things at him: he keeps his distance, and gets out of their way",
    "minute": "It's timed to the minute: he waits for it, and the scene says when to jump, "
    "so he lands on it as the minute changes",
    "run_into": "He has the star: he runs into it",
    "meet_lunge": "A Boss Bass leaping out of the water at him: he gets out of its way, or times a jump to come "
    "down on its head",
    "flee_bass": "The water's up and a Boss Bass is swimming at him from the side to swallow him: he hops over it, "
    "or up out of the water (swimming, he can't stomp it)",
}


class Hero:
    """Mario (or whoever's in the cast) on the current piece."""

    # What he decides and why, with the numbers, as it happens: the studio's replay sets
    # this to a list and shows it (None: not kept). Each is {"text", "refs"}, refs being
    # what's behind it: ["tune", NAME] (his game's, games.py) or ["setting", key] (the
    # enemy's own).
    notes = None
    way = None  # (the way he's dealing with it, last said)

    def _note(self, text, *refs):
        if self.notes is not None:
            self.notes.append({"text": text, "refs": [list(r) for r in refs if r]})

    @staticmethod
    def _speed_ref(e):
        """The enemy's own setting for its speed, if it has one."""
        keys = settings_of(type(e))
        return next(
            (("setting", k) for k in ("speed", "fly_speed", "walk_speed") if k in keys), None
        )

    def _say_way(self, way):
        """A note when the way he's dealing with it changes."""
        if way == self.way:
            return
        self.way = way
        text = WAYS.get(way)
        if text is None and way:
            doc = (getattr(type(self), "_" + way).__doc__ or way).strip()
            text = " ".join(doc.split("\n\n")[0].split()).split(". ")[0].rstrip(".")
        if text:
            self._note(text)

    def __init__(self, look, lo, hi, heading=1, tune=None):
        """heading: which way he's walking as he comes on (1: in from the left).
        tune: his game's tuning (games.py)."""
        self.tune = tune or tuning("SMW")
        self.look, self.lo, self.hi = look, lo, hi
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
        self.hunt_run = False  # heading for an enemy at a run, this time
        self.hunt_v = 0.0  # ...at this speed now (px/s)
        self.stroke = 0.0  # how far through a swimming stroke (0-1)
        self.trip = False  # under water: this stroll is a swim, not a walk on the seabed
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
        self.prey = None  # what he's just run into with it
        self.extra_clear = 0  # px higher this jump goes (onto a Grinder)
        # enemies still about but done with (a Dry Bones walking off): keep clear
        self.others = []
        self.donuts = []  # donut lifts in the floor (SMB3): [(x0, x1), ...] on the panel
        self.donut_t = []  # ...s he's been on each, this time (0 off it)
        self.donut_most = 0.0  # the longest he's been on one, this scene (for the checks)
        # lifts that fell under him he didn't mean to let go (for the checks)
        self.donut_missed = 0
        self.donut_stuck = 0  # ...with nowhere to hop off to (for the checks)
        self.donut_to = None  # where he's stepping to, to get off the one he's been on
        # ...little hops where he is in a row, on donut lifts with no floor
        self.donut_hops = 0
        self.donut_next = None  # ...what he's to do next there ("hop"), once he's stood a moment
        # nothing's about, or coming (the scene says each frame): he may let one fall
        self.donut_quiet = False
        # ...per lift: he's to stay on it and let it fall (rolled as he gets on it)
        self.donut_plan = []
        self.donut_fall = []  # ...per lift: None, or [px down, px/s down] while it falls
        # ...per lift: None, or s since it fell below the panel (it's back at DONUT_BACK)
        self.donut_gone = []
        self.dodge_to = None  # where he's stepping to, out of the way of something thrown
        self.dodge_run = False  # ...running there (picking up speed from his walk)
        self.dodge_v = 0.0  # ...at this speed now (px/s)
        self.dodge_duck = False  # ducking under something thrown (this frame)
        # Micro-Goombas stuck to him (a Bomber Paragoomba's): no proper jumps
        self.stuck = 0
        # a jump onto a Boss Bass's head as it leaps: {"peak", "land"} (s from take-off)
        self.fish_jump = None
        self.ride_dx = 0.0  # riding a Para-Beetle: where he is on its top, from its x
        # hopping off one: its top when he left it, and how long the hop takes
        self.unride_top = self.unride_t = 0.0
        self.unride_from = None  # ...the one he's leaving (till he's clear of its side)
        # the scene may end now: he can ride a Para-Beetle off the panel (set by the scene)
        self.ride_off = False
        # ...and he's past where he'd hop off: on it, off the top or a side, to the next scene
        self.riding_off = False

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
        if (
            self.state == "jump"
            and self.soaked
            and self._wades(self.jump_h + self.clearance + self.extra_clear)
        ):
            return False
        return (self.soaked and self.lift < self.out_at) or self._skims()

    def _skims(self):
        """In a jump from the water that only grazes its surface: he stays in the water throughout."""
        if self.state != "jump" or not self.soaked:
            return False
        return not self._wades(self.jump_h + self.clearance + self.extra_clear)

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
    # Dry, or under water from top to bottom, a jump is one parabola (games.py). Wading, it
    # goes in parts: a stroke up out of the water (`a` s), up into the air and back down to
    # the surface (`b` s each way), and sinking back to the floor from a standstill (`d` s).
    # In a waterfall he swims up against it a stroke at a time, each from a standstill (a
    # stroke rises only so far against it), then it pours him back down.

    def _gravity(self):
        """His jumps' pull down."""
        return self.tune.JUMP_GRAVITY

    @staticmethod
    def _fall_time(depth, g, cap):
        """Seconds to fall `depth` px from a standstill under g, no faster than cap."""
        reach = cap * cap / (2 * g)  # how far before he's at his fastest
        if depth <= reach:
            return math.sqrt(2 * max(depth, 0.0) / g)
        return cap / g + (depth - reach) / cap

    @staticmethod
    def _fallen(t, g, cap):
        """px fallen t s from a standstill under g, no faster than cap."""
        t_cap = cap / g
        return g * t * t / 2 if t <= t_cap else cap * t_cap / 2 + cap * (t - t_cap)

    def _sink_time(self, depth):
        """Seconds to sink `depth` px from a standstill (wading)."""
        return self._fall_time(depth, self.tune.WADE_SINK, self.tune.WADE_SINK_CAP)

    def _sunk(self, t):
        """px sunk t s after landing in the water (wading)."""
        return self._fallen(t, self.tune.WADE_SINK, self.tune.WADE_SINK_CAP)

    def _pour(self):
        """(pull, fastest) of the waterfall bringing him down: the water's sink and its push."""
        return (
            self.tune.WADE_SINK + self.tune.WATERFALL_PULL,
            self.tune.WADE_SINK_CAP * self.tune.WATERFALL_SINK,
        )

    def _stroke_time(self, height):
        """Seconds for the stroke off the floor to come up `height` px (wading)."""
        v, g = self.tune.WADE_RISE, self.tune.WADE_DRAG
        disc = v * v - 2 * g * height
        return (v - math.sqrt(disc)) / g if disc > 0 else 2 * height / v

    def _wade_top(self, peak):
        """How high a wading jump peaking `peak` px up gets: it jumps out of the water at its surface at no more
        than the game's speed (JUMP_OUT), then the air's pull (his jumps') takes over."""
        return min(peak, self.in_at + self.tune.JUMP_OUT**2 / (2 * self._gravity()))

    def _wade_parts(self, peak):
        """A wading jump peaking `peak` px up: (stroke up till his head's clear, air one way, sinking back), in s."""
        s = self.in_at
        top = self._wade_top(peak)
        return self._stroke_time(s), math.sqrt(2 * (top - s) / self._gravity()), self._sink_time(s)

    def _wades(self, peak):
        return self.wading and peak > self.in_at + SKIM

    def _climb(self, peak):
        """A jump in a waterfall, up to `peak` px: its strokes, [(when, from how high, speed
        up)], each from a standstill (SMB3: -$20, slowed 1/16 a frame by the water and 1.5/16
        by the fall), the last only as hard as gets him to the top; and when he's there."""
        v, g = self.tune.WADE_RISE, self.tune.WADE_DRAG + self.tune.WATERFALL_PULL
        step = v * v / (2 * g)  # how high a stroke gets him against it
        strokes, t, lift = [], 0.0, 0.0
        while lift < peak - 1e-6:
            h = min(step, peak - lift)
            v0 = math.sqrt(2 * g * h)
            strokes.append((t, lift, v0))
            t, lift = t + v0 / g, lift + h
        return strokes, t

    def jump_time(self, peak):
        """Seconds a jump peaking `peak` px up takes, from take-off till he's back on the floor."""
        if self._wades(peak):
            a, b, d = self._wade_parts(peak)
            return a + 2 * b + d
        if self.waterfall:
            return self._climb(peak)[1] + self._fall_time(peak, *self._pour())
        return self.tune.jump_time(peak)

    def peak_time(self, peak):
        """Seconds from take-off to the top of a jump peaking `peak` px up."""
        if self._wades(peak):
            a, b, _ = self._wade_parts(peak)
            return a + b
        if self.waterfall:
            return self._climb(peak)[1]
        return self.jump_time(peak) / 2

    def _rise_time(self, height, peak):
        """Seconds from take-off till he's `height` px up, going up."""
        if self._wades(peak):
            s = self.in_at
            if height <= s:
                return self._stroke_time(height)
            a, b, _ = self._wade_parts(peak)
            return a + b - math.sqrt(2 * max(self._wade_top(peak) - height, 0.0) / self._gravity())
        if self.waterfall:
            g = self.tune.WADE_DRAG + self.tune.WATERFALL_PULL
            for t0, lift0, v0 in reversed(self._climb(peak)[0]):
                if height >= lift0:
                    return t0 + (v0 - math.sqrt(max(0.0, v0 * v0 - 2 * g * (height - lift0)))) / g
            return 0.0
        return (1 - math.sqrt(max(0.0, 1 - height / peak))) / 2 * self.jump_time(peak)

    def _land_time(self, height, peak):
        """Seconds from take-off till he comes down to `height` px up."""
        if self._wades(peak):
            s = self.in_at
            a, b, _ = self._wade_parts(peak)
            if height >= s:
                return (
                    a + b + math.sqrt(2 * max(self._wade_top(peak) - height, 0.0) / self._gravity())
                )
            return a + 2 * b + self._sink_time(s - height)
        if self.waterfall:
            return self._climb(peak)[1] + self._fall_time(peak - height, *self._pour())
        return contact_f(height, peak) * self.jump_time(peak)

    def contact_time(self, height, clearance=None):
        """Seconds from take-off until he lands on something `height` px tall."""
        clearance = self.clearance if clearance is None else clearance
        if not (self.wading or self.waterfall):
            return self.tune.contact_time(height, clearance)
        return self._land_time(height, height + clearance)

    def _jump_lift(self, t, peak):
        """How high he is t s into a jump peaking `peak` px up."""
        if self._wades(peak):
            s = self.in_at
            a, b, _ = self._wade_parts(peak)
            if t < a:
                v, g = self.tune.WADE_RISE, self.tune.WADE_DRAG
                return min(v * t - g * t * t / 2, s)
            if t < a + 2 * b:
                return s + flight(t - a, self._wade_top(peak) - s, self._gravity())
            return max(0.0, s - self._sunk(t - a - 2 * b))
        if self.waterfall:
            strokes, top = self._climb(peak)
            if t >= top:
                return max(0.0, peak - self._fallen(t - top, *self._pour()))
            g = self.tune.WADE_DRAG + self.tune.WATERFALL_PULL
            t0, lift0, v0 = next(st for st in reversed(strokes) if st[0] <= t)
            return lift0 + v0 * (t - t0) - g * (t - t0) ** 2 / 2
        return peak * arc(t / self.jump_time(peak))

    def _stroke_age(self):
        """In a jump: seconds since his last stroke (under water each push up is one)."""
        if self.waterfall and self.state == "jump":
            peak = self.jump_h + self.clearance + self.extra_clear
            strokes, top = self._climb(peak)
            if self.air_t < top:
                return self.air_t - next(st for st in reversed(strokes) if st[0] <= self.air_t)[0]
        return self.air_t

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
        return self._takeoff(h, w, approach)[0]

    def _takeoff(self, h, w, approach):
        """takeoff_gap, and what goes into it: (gap, over_middle, clear_of_side,
        closing speed, s till he's past its top going up, s till he's down on it)."""
        peak = h + self.clearance
        closing = self.top_speed + approach
        if self.wading or self.waterfall:
            t_up, t_down = self._rise_time(h, peak), self._land_time(h, peak)
        else:
            total = self.tune.jump_time(peak)
            root = math.sqrt(max(0.0, 1 - h / peak))
            # past its head going up, and coming down
            t_up, t_down = (1 - root) / 2 * total, (1 + root) / 2 * total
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
            <= self.takeoff_gap(e.lift + e.height, e.frame.w, self._approach(e)) + slack
        )

    def _approach(self, e):
        """px/s it's coming at him (less than 0: going away)."""
        return -e.v * (1 if e.x > self.x else -1)

    def _prey(self, enemy):
        """With the star: the nearest thing about on foot for him to run into."""
        cands = [o for o in self.others if o.star_prey(current=False)]
        if enemy and enemy.star_prey():
            cands.append(enemy)
        return min(cands, key=lambda e: abs(e.x + e.frame.w / 2 - self.x - 8), default=None)

    def _shots_coming(self, e):
        """Something e threw (a bone, magic) is still to pass over him (or just has)."""
        mid = self.mid
        return any((mid - sx) * sd > -14 and -12 < sx < W + 12 for sx, slift, sd, age in e.shots)

    @staticmethod
    def _behind(e):
        """Where he comes down behind a walker he's bounced off the back of (a Spiny):
        just clear of its back, as beside a shell; it walks on away from him."""
        return e.x - HERO_W - KICK_GAP if e.dir > 0 else e.x + e.frame.w + KICK_GAP

    def _blocked(self):
        """Something he's done with but mustn't touch is just ahead (a Dry Bones walking off)."""
        return any(
            0 <= edge_gap(self.x, o.x, o.frame.w) < SAFE_GAP and (o.x - self.x) * self.dir > 0
            for o in self.others
        )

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
        if self.donut_to is not None and not self.airborne:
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
            self.donuts
            and self.state in ("walk", "enter", "idle", "hunt")
            and not self.airborne
            and self._donuts_at(self.x)
            and self.can("run")
        ):
            # over donut lifts, at a run: his walk takes longer to cross one than the 32
            # frames it holds him (as a player, he doesn't dawdle on them)
            speed, self.running = max(speed, self._donut_speed), True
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
        if (
            not self.slippery
            or self.state not in ("walk", "idle", "watch", "hunt", "kick")
            or not self.vx
        ):
            return
        edge = self.hi if self.vx > 0 else self.lo
        if (self.x - edge) * self.vx >= 0:
            self.x, self.vx = edge, 0.0

    def _carried(self, walking=False):
        """px/s the floor's belt and the water's current carry him (negative: left): the belt standing on the floor,
        the current in the water (SMW's), on the floor or afloat, a walk or swim in it changed by less than standing."""
        on_floor = not self.airborne and self.state in BELT_STATES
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
        lo, hi = self._walk_span()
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

    def update(self, dt, enemy, leaving):
        """Advance; returns 'stomp' or 'kick' when the hero does that to the enemy."""
        if self.state != "jump":
            self.ground_x = self.x  # (so, in a jump, where he took off)
            self.fish_jump = None
        self.moved = False
        self.running = False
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
        x_was = self.x
        self._on_donuts(dt, enemy)  # (even mid-skid)
        self.ducking = self._overhead(enemy)  # (even mid-skid)
        self.looking = not self.ducking and self._look_up(enemy)
        if enemy and enemy.state == "fly":
            self.skid = 0.0  # no time for a skid with a Bullet Bill coming
        if self.skid > 0 and not self.airborne:
            self.skid -= dt
            if self.slippery:
                self._skid_ice(dt, enemy)
            # (turning on the spot: a belt doesn't carry him meanwhile, or he'd be into what he's
            # turned to kick, as he kicks it)
            return None
        walking = enemy if enemy and enemy.state == "walk" and enemy.on_screen else None
        event = None

        if self.state == "enter":
            self.walk(dt, self.tune.WALK_SPEED)
            if (self.x - self.enter_to) * self.dir >= 0:
                self.state, self.timer = "idle", random.uniform(0.5, 2)
        elif self.state == "exit":
            self.face(self.exit_dir)
            if not self._blocked():
                # off at a run
                self.walk(dt, self.tune.RUN_SPEED if self.can("run") else self.tune.WALK_SPEED)
        elif self.state == "to_exit":
            # over to the middle of the door, or of the pipe's mouth
            kind, ex, ew = self.exit_to
            gap = ex + ew / 2 - 8 - self.x
            if abs(gap) <= 0.6:
                self.x, self.state, self.exit_t, self.sink = ex + ew / 2 - 8, kind, 0.0, 0.0
            else:
                self.face(1 if gap > 0 else -1)
                self.walk(dt, self.tune.WALK_SPEED)
                if abs(ex + ew / 2 - 8 - self.x) > abs(gap):
                    self.x = ex + ew / 2 - 8  # (don't overshoot)
        elif self.state == "pipe":
            self.sink = min(
                self.sink + self.tune.PIPE_SINK * dt,
                art_height(self.look.pipe or self.look.stand) + 2,
            )
        elif self.state == "door":
            self.exit_t += dt  # (looking up at it: up opens a door)
        elif self.state == "shift":  # stepping over to make room for a hopper
            gap = self.shift_to - self.x
            if abs(gap) <= 0.5:
                self.state, self.timer, self.x = "idle", 0.6, self.shift_to  # right on the spot
            else:
                self.face(1 if gap > 0 else -1)
                self.x += clamp(gap, -self.tune.WALK_SPEED * dt, self.tune.WALK_SPEED * dt)
        elif self.state in ("walk", "idle", "watch", "hunt", "kick"):
            before = self.x, self.skid
            event = self._deal_with(dt, enemy, leaving)
            self._off_donut(dt, enemy, before, event)
        elif self.state == "jump" and self.fish_jump is not None:
            event = self._fish_jump(dt, enemy)
        elif self.state == "jump":
            h = self.jump_h
            peak = h + self.clearance + self.extra_clear
            target = walking or (enemy if enemy and enemy.steer_onto and not self.hurdle else None)
            if target and not self.hurdle:
                # (taken off at it mid-hop: down onto its head where it is now, not where it was)
                h = min(h, target.lift + target.height)
            self.air_t += dt
            if self.wading or self.waterfall:
                total = self.jump_time(peak)
                self.lift = self._jump_lift(self.air_t, peak)
                f, land_f = self.air_t / total, self._land_time(h, peak) / total
            else:
                total = self.tune.jump_time(peak)
                f = self.air_t / total
                self.lift = peak * arc(f)
                land_f = contact_f(h, peak)
            # Steer so we come down on its head.
            t_left = max(land_f * total - self.air_t, 0.05)
            top = self.top_speed
            if self.hurdle:
                # straight up and down (or drifting, a dodge); it goes under us
                vx = self.hop_vx
            elif target:
                # over its middle
                aim = target.x + (target.frame.w - HERO_W) / 2 + target.v * t_left
                vx = clamp((aim - self.x) / t_left, -top, top)
                if self.lift < target.lift + target.height:
                    # not up over its head yet: no further than its side
                    room = edge_gap(self.x, target.x + target.v * dt, target.frame.w)
                    if (target.x - self.x) * vx > 0:
                        vx = math.copysign(min(abs(vx), max(room, 0.0) / dt), vx)
            else:
                vx = self.dir * min(self.tune.WALK_SPEED, top)
            self.x += vx * dt
            if self.hurdle and self.hop_vx:
                # (a dodge's drift: down on the floor)
                self.x = clamp(self.x, self.hop_lo, self.hop_hi)
            # down on it with his feet at least LAND_ON px onto its top (as in the game, any
            # of him on it counts; he aims for its middle)
            near = (
                target
                and not self.hurdle
                and edge_gap(self.x, target.x, target.frame.w) <= -LAND_ON
                and abs(target.lift + target.height - h) < 5
            )
            if near and f >= land_f and target.rideable:
                self._mount(target)  # (a Para-Beetle: he rides it, it's not stomped)
            elif near and f >= land_f:
                self.state, self.air_t, self.lift, self.jump_h = "bounce", 0.0, h, h
                event = "stomp"
            elif (
                self._wades(peak)
                and self.air_t >= total - self._wade_parts(peak)[2]
                and not (target and h < self.in_at)
            ):
                # back down to the surface: it stops him there (coming down on something under
                # the surface, deep water, he sinks onto it still in the jump: _jump_lift has it)
                self._into_water()
                self.extra_clear = 0
            elif f >= 1:
                self.state, self.lift, self.timer, self.extra_clear = "idle", 0.0, 0.5, 0
        elif self.state == "ride":
            self._ride(dt, enemy)
        elif self.state == "unride":
            self._unride(dt)
        elif self.state == "bump":
            self.air_t += dt
            f = min(self.air_t / self.tune.jump_time(self.tune.BUMP_HEIGHT), 1.0)
            self.lift = self.tune.BUMP_HEIGHT * arc(f)
            if f >= 1:
                self.state, self.lift, self.timer = "idle", 0.0, random.uniform(1, 2)
        elif self.state == "bounce" and self.rebound and enemy and enemy.rebound_on:
            # Off a Rex's head and straight back down on its squashed self.
            self.air_t += dt
            low, rise = enemy.height, min(self.tune.BOUNCE_RISE, self.clearance + 1)
            dur = self.tune.bounce_time(rise, self.jump_h - low)
            f = min(self.air_t / dur, 1.0)
            self.lift = self.jump_h + flight(f * dur, rise, self.tune.LET_GO)
            t_left = max(dur - self.air_t, 0.05)
            aim = enemy.x + enemy.v * t_left
            self.x += clamp((aim - self.x) / t_left, -self.top_speed, self.top_speed) * dt
            if f >= 1:
                self.state, self.air_t, self.jump_h, self.lift, self.rebound = (
                    "bounce",
                    0.0,
                    low,
                    low,
                    False,
                )
                event = "stomp"
        elif self.state == "bounce" and self.spin_drop:
            # A spin jump goes right through what it kills, with hardly a bounce
            # (the game gives him 1/2 px a frame up): he just drops to the ground.
            self.air_t += dt
            f = min(self.air_t / max(self.tune.bounce_time(0, self.jump_h), 0.05), 1.0)
            self.lift = self.jump_h * (1 - f * f)
            if self._dropped_in():
                self.spin_drop = False
            elif f >= 1:
                self.state, self.lift, self.timer, self.spin_drop = (
                    "idle",
                    0.0,
                    random.uniform(0.8, 2),
                    False,
                )
        elif self.state == "bounce":
            self.air_t += dt
            if enemy and enemy.heap and self.away is None:
                # Off a Dry Bones' heap and down just beside it, on the roomier side (as close as
                # off anything else); he steps back clear of it while it lies there.
                left = enemy.x - HEAP_GAP - HERO_W
                right = enemy.x + enemy.frame.w + HEAP_GAP
                self.away = left if left + 4 > STAND_MAX - right else right
            # (the game's height off a Spiny's back or a Dry Bones' heap, to clear it on the
            # way behind it; straight up and down, only as high as his jump peaked)
            rise = (
                self.tune.BOUNCE_RISE
                if self.away is not None
                else min(self.tune.BOUNCE_RISE, self.clearance + 1)
            )
            pull = self.tune.LET_GO
            if self.poured_on:
                # (in a waterfall: no higher than a stroke gets him against it, and pulled down by it)
                pull = self.tune.WADE_DRAG + self.tune.WATERFALL_PULL
                rise = min(rise, self.tune.WADE_RISE**2 / (2 * pull))
                natural = air_time(rise, pull, self.jump_h)
            elif self.high_bounce:
                natural = self.tune.HIGH_BOUNCE[0]
            else:
                natural = self.tune.bounce_time(rise, self.jump_h)
            dur = natural
            if self.away is not None:
                # off to one side: as long as getting there at his top speed takes (a
                # longer way floats him, the panel's: he never goes faster than his run)
                if self.away_time is None:
                    self.away_time = max(
                        dur, abs(clamp(self.away, STAND_MIN, STAND_MAX) - self.x) / self.top_speed
                    )
                dur = self.away_time
            f = min(self.air_t / dur, 1.0)
            # off a Grinder: up while it rolls on under, then down
            if self.high_bounce:
                high = self.tune.HIGH_BOUNCE[1]
                self.lift = (
                    self.jump_h + high * math.sin(math.pi * f / 0.5)
                    if f < 0.5
                    else self.jump_h * (1 - ((f - 0.5) / 0.5) ** 2)
                )
            else:
                self.lift = self.jump_h + flight(f * natural, rise, pull)
            if self.away is not None:  # (or off a Spiny's back, to behind it)
                to = clamp(self.away, STAND_MIN, STAND_MAX)
                t_left = max(dur - self.air_t, 0.05)
                self.x += clamp((to - self.x) / t_left, -self.top_speed, self.top_speed) * dt
            else:
                self.walk(dt, 6)
            if self._dropped_in():
                # (it stops him dead: no further across, unless he's to get clear of something)
                self.away_time, self.high_bounce = None, False
            elif f >= 1:
                self.state, self.lift, self.timer, self.away = (
                    "idle",
                    0.0,
                    random.uniform(0.8, 2),
                    None,
                )
                self.away_time = None
                self.high_bounce = False
        elif self.state == "sink":
            # Landed in the water (wading): from a standstill at its surface, he sinks back to the floor.
            self.sink_v = min(self.sink_v + self.tune.WADE_SINK * dt, self.tune.WADE_SINK_CAP)
            self.lift = max(0.0, self.lift - self.sink_v * dt)
            if self.away is not None:  # (still to get clear of what he bounced off)
                to = clamp(self.away, STAND_MIN, STAND_MAX)
                self.x += clamp((to - self.x) / max(dt, 1e-6), -self.top_speed, self.top_speed) * dt
            if self.lift <= 0:
                self.state, self.timer, self.away, self.sink_v = (
                    "idle",
                    random.uniform(0.8, 2),
                    None,
                    0.0,
                )
        if self.state == "sink":
            self.air_t += dt
        if self.state not in ("walk", "idle", "watch", "hunt", "kick"):
            self.donut_to = None
        self._slide(dt, enemy)
        self._swim(dt, enemy)
        self._splash(dt)
        self.soaked = self.in_water
        if not self._belt_heels(enemy):
            # (a conveyor belt, SMB3 6-F3, or SMW's current: carried along)
            self.x += self.belt_drift(dt, walking=self.moved)
        # (on foot, never over a donut lift that's gone or falling)
        self._keep_off_holes(x_was)
        if self.state not in ("enter", "exit"):
            self.x = clamp(self.x, STAND_MIN, STAND_MAX)
        self.ducking = self._overhead(enemy)
        self.looking = not self.ducking and self._look_up(enemy)
        return event

    # --- donut lifts ------------------------------------------------------------------
    # SMB3: a lift he's been on for tune.DONUT_TIME without a break (stepping or hopping off
    # starts that again) falls, in the game, and here: always, whatever's about. He steps off
    # them as he goes, at a run, onto ones he isn't on (or the floor, walking about), however
    # he's standing. Where there's no floor, only lifts, he keeps them up without pacing from
    # one to the next: runs to one well along, a little hop where he is, or, penned in between
    # gone ones, a running jump over one (as high as SMB3's full jump: off the top of the panel
    # for a moment). Of those he gets on, DONUT_DROP of them (and only with nothing about:
    # donut_quiet) he lets fall: he stays on till it starts to, and hops off as it does. A
    # lift that's fallen is gone: he never stands over it, nor walks onto it (he turns back at
    # its edge, or jumps over it), and no enemy comes till it's back, DONUT_BACK later, once
    # he's off that spot.

    def _donuts_at(self, x):
        """The donut lifts his feet are on, standing at x."""
        f0, f1 = int(x) + FEET[0], int(x) + FEET[1]  # (where he's drawn)
        return [i for i, (x0, x1, _) in enumerate(self.donuts) if f0 < x1 and f1 > x0]

    @property
    def donut_out(self):
        """A donut lift is falling or gone: nothing new comes in till it's back."""
        return any(
            self.lift_drop(i) is not None or self.lift_gone(i) is not None
            for i in range(len(self.donuts))
        )

    def lift_drop(self, i):
        """How far (px) donut lift i is down so far, if it's falling, else None."""
        f = self.donut_fall[i] if i < len(self.donut_fall) else None
        return f[0] if f else None

    def lift_gone(self, i):
        """How long (s) donut lift i has been gone, if it has (None: there, or falling)."""
        return self.donut_gone[i] if i < len(self.donut_gone) else None

    def _size_donuts(self):
        """The state of each donut lift in this piece, sized to them."""
        n = len(self.donuts)
        if len(self.donut_t) != n:
            self.donut_t = [0.0] * n
            self.donut_plan = [False] * n
            self.donut_fall = [None] * n
            self.donut_gone = [None] * n

    def _on_donuts(self, dt, enemy=None):
        """Count how long he's been on each donut lift (none in the air), let go of those
        he's to let fall, and fall the ones that have started."""
        if not self.donuts:
            return
        self._size_donuts()
        on = self._donuts_at(self.x) if not self.airborne and self.lift <= 0 else []
        self._fall_donuts(dt)
        for i in range(len(self.donuts)):
            if i not in on:
                self.donut_t[i], self.donut_plan[i] = 0.0, False
                continue
            # (just got on it, with nothing about: once he
            if self.donut_t[i] == 0.0:
                # has, he sees it through)
                self.donut_plan[i] = self.donut_quiet and random.random() < DONUT_DROP
            self.donut_t[i] += dt
        self.donut_most = max(self.donut_most, max(self.donut_t, default=0.0))
        if self.state not in ("idle", "walk"):
            self.donut_plan = [False] * len(self.donuts)  # (something come: none is let go)
        # A lift falls once he's been on it DONUT_TIME, as the game's do, whatever's about:
        # one he's let go of (a plan), or one he didn't get off in time. He hops off as it
        # starts: onto the floor beside it, or, with nowhere there, a running jump over to
        # the nearest spot he can stand.
        ripe = [i for i in on if self.donut_t[i] >= self.tune.DONUT_TIME]
        if ripe and not self.airborne:
            i = ripe[0]
            planned = self.donut_plan[i]
            self.donut_missed += not planned
            self.donut_plan[i], self.donut_t[i] = False, 0.0
            # it starts to fall now, and he hops off as it does
            self.donut_fall[i] = [0.0, 0.0]
            target = self._drop_target(i, enemy)
            if target is None:
                target = self._cross_spot(enemy, fresh=False)
            if target is None:
                # (nowhere in a jump's reach: for the checks)
                self.donut_stuck += 1
                target = self._nearest_clear(self.x)
            self._note(
                (
                    "Lets this donut lift fall: nothing's about, and as its 32 frames on him run out "
                    if planned
                    else "This donut lift's 32 frames on him are up: "
                )
                + "it starts to fall, so he hops off",
                ("tune", "DONUT_TIME"),
                ("tune", "DONUT_GRAVITY"),
            )
            self._hop_to(target)

    @property
    def _donut_speed(self):
        """How fast he steps from one donut lift to the next: at a run (32 frames of the
        game's is less than his walk takes to get off one), walking about, waiting for an
        enemy or going to meet it; at a walk lining up a kick (a run there throws the shell's
        timing out)."""
        if self.can("run") and self.state in ("walk", "enter", "idle", "watch", "hunt"):
            return self.tune.RUN_SPEED
        return self.tune.WALK_SPEED

    def _off_donut(self, dt, enemy, before, event):
        """On a donut lift too long: step over onto ones he's hardly been on (or off them),
        in place of whatever he'd have done this frame (before: where he was, and his skid),
        unless he's jumped or stomped. One he's to let fall, he stays on till it starts to."""
        if not self.donuts or self.airborne or self.ducking or event:
            self.donut_to = None
            return
        on = self._donuts_at(self.x)
        if not on:
            self.donut_next = None
        if on and all(self.donut_plan[i] for i in on):
            self.donut_to = None  # (stood still on it: it falls, and he hops off)
            self.state, self.timer = "idle", max(self.timer, 0.3)
            self.x, self.skid = before
            return
        if on and self._last_hop(enemy):
            self._note(
                "Waiting on donut lifts: a little hop where he is, timed so this one's count "
                "starts again late enough to last till he takes off for the minute",
                ("tune", "DONUT_TIME"),
            )
            self.x, self.skid = before
            self._hop_to(self.x)
            return
        if on and self.state == "idle" and self.donut_to is None:
            floor = self._floor_spots()
            # stopped on one with nothing to do: over onto the floor to stand
            if floor:
                self.donut_to = min(floor, key=lambda x: (abs(x - self.x), random.random()))
        if self.donut_to is not None:
            lo, hi = self._walk_span()
            if abs(self.donut_to - self.x) <= 0.5 and not self._over_hole(self.donut_to):
                self.x, self.donut_to = self.donut_to, None  # (there: right on it, feet and all)
                return
            if not lo <= self.donut_to <= hi or self._over_hole(self.donut_to):
                # (a lift between them has gone since: he picks again)
                self.donut_to = None
        if self.donut_to is None and self.state == "walk":
            # walking across: on over the lift to the floor beyond, if he's there before it falls
            # (a 16 px lift takes him longer than DONUT_SPARE leaves: 8-Bowser's Castle)
            ahead = [x for x in self._floor_spots() if (x - self.x) * self.dir > 0]
            if ahead:
                near = min(ahead, key=lambda x: abs(x - self.x))
                if (
                    abs(near - self.x) / self._donut_speed
                    < self.tune.DONUT_TIME - max(self.donut_t, default=0.0) - 0.05
                ):
                    return
        if self.donut_to is None:
            left = self.tune.DONUT_TIME - DONUT_SPARE - max(self.donut_t, default=0.0)
            if (
                enemy is not None
                and enemy.sync_at is not None
                and not enemy.popped
                and enemy.state == "walk"
                and enemy.t_off is not None
                and 0 < enemy.t_off < left + DONUT_SPARE / 2
            ):
                # (he'll have taken off for its stomp, on the minute, before it drops)
                return
            ahead = self._donut_ahead(enemy, left)
            if ahead is not None:
                if abs(ahead - self.x) / self._donut_speed + 0.1 < left:
                    return
                self.donut_to = ahead
            else:
                if left > DONUT_STEP / self._donut_speed:
                    return
                if (
                    self.state in ("walk", "idle")
                    and not self._floor_spots()
                    and self._lifts_only(enemy, before)
                ):
                    return
                if (
                    self.state in ("watch", "hunt")
                    and not self._floor_spots()
                    and random.random() < 0.5
                    and self._hop_safe(enemy)
                ):
                    self._note(
                        "Waiting on donut lifts: a little hop where he is, so this one's count "
                        "starts again",
                        ("tune", "DONUT_TIME"),
                    )
                    self.x, self.skid = before
                    self._hop_to(self.x)
                    return
                if self.donut_to is None:
                    self.donut_to = self._donut_spot(enemy, left * self._donut_speed)
                if self.donut_to is None:
                    # (none he can walk to: across a gone one, if he must)
                    spot = self._cross_spot(enemy)
                    if spot is not None:
                        self._hop_to(spot)
                    return
        self.x, self.skid = before  # (not where he was walking to, nor turning round)
        gap = self.donut_to - self.x
        if abs(gap) <= 0.5:
            self.x, self.donut_to = self.donut_to, None
            return
        self.dir = 1 if gap > 0 else -1
        self.x += clamp(gap, -self._donut_speed * dt, self._donut_speed * dt)
        self.running = self._donut_speed > self.tune.WALK_SPEED
        self.moved = True

    def _donut_ahead(self, enemy, left):
        """Waiting to time a stomp to the minute: the nearest fresh spot over towards it
        (so it's still in reach when he has to jump), if he can get there in time and
        it's clear of it; None otherwise (he steps off wherever's nearest)."""
        if enemy is None or enemy.sync_at is None or enemy.popped or enemy.state != "walk":
            return None
        long = {i for i, t in enumerate(self.donut_t) if t >= DONUT_FRESH * self.tune.DONUT_TIME}
        if not long & set(self._donuts_at(self.x)):
            return None
        toward = 1 if enemy.x > self.x else -1
        lo, hi = self._walk_span()
        here = round(self.x)
        keep = self._donut_keep(enemy, SAFE_GAP + 4)
        for x in range(here, (math.floor(hi) if toward > 0 else math.ceil(lo)) + toward, toward):
            if (
                abs(x - self.x) > left * self._donut_speed
                or edge_gap(x, enemy.x, enemy.frame.w) < keep
            ):
                return None
            if not long & set(self._donuts_at(x)) and not self._over_hole(x):
                return x
        return None

    def _donut_spot(self, enemy, reach):
        """The nearest spot where his feet are on no donut lift he's been on for long (on
        fresh ones, or the floor); clear of what's coming, if there's one within reach px."""
        long = {i for i, t in enumerate(self.donut_t) if t >= DONUT_FRESH * self.tune.DONUT_TIME}
        # (where he can walk to from here)
        lo, hi = self._walk_span()
        spots = sorted(
            (
                x
                for x in range(math.ceil(lo), math.floor(hi) + 1)
                if not long & set(self._donuts_at(x)) and not self._over_hole(x)
            ),
            key=lambda x: (abs(x - self.x), random.random()),
        )
        if self.state in ("walk", "idle"):
            floor = [x for x in spots if not self._donuts_at(x) and abs(x - self.x) <= reach]
            # (the floor, not the next lift, to pace back and forth on)
            spots = floor or spots
        if self.state in ("hunt", "kick") and enemy is not None:
            # (hunting it across lifts with no floor, or going to kick a shell: on towards it, not
            # back the way he came, or he steps to and fro between two lifts, never getting there)
            toward = 1 if enemy.x > self.x else -1
            spots = [x for x in spots if (x - self.x) * toward > 0] or spots
        if enemy is not None and enemy.on_screen and not enemy.done and self.state != "kick":
            # (clear of it, but not of a shell he's going to kick: back off that, and he never
            # gets to it, his walk to it taking him onto a lift: 8-Bowser's Castle)
            keep = self._donut_keep(enemy, SAFE_GAP)
            clear = [
                x
                for x in spots
                if edge_gap(x, enemy.x, enemy.frame.w) >= keep and abs(x - self.x) <= reach
            ]
            spots = clear or spots
        return spots[0] if spots else None

    def _lifts_only(self, enemy, before):
        """Walking about with only donut lifts in his walk, no floor: he keeps them up without
        pacing from one to the next. A little hop where he is (off it, its count starts again,
        as players do), a run to one well along, or, with little room, a running jump over a
        gone one to the floor or more lifts. True if he's jumped (else he may have somewhere
        to run to: donut_to). He picks as he gets on; a hop waits DONUT_PAUSE first."""
        if self.donut_next is None:
            lo, hi = self._walk_span()
            r = random.random()
            if hi - lo < DONUT_ROOM:
                out = self._cross_spot(enemy, floor=True) or self._cross_spot(
                    enemy, outside=(lo, hi)
                )
                if out is not None and r > DONUT_STILL:
                    self._note(
                        "Little room on the donut lifts between the gone ones: a running jump "
                        "over to more",
                        ("tune", "RUN_SPEED"),
                    )
                    self.x, self.skid = before
                    self._hop_to(out)
                    return True
            if r > DONUT_STILL or self.donut_hops >= 2:
                long = {
                    i for i, t in enumerate(self.donut_t) if t >= DONUT_FRESH * self.tune.DONUT_TIME
                }
                far = [
                    x
                    for x in range(math.ceil(lo), math.floor(hi) + 1)
                    if abs(x - self.x) >= DONUT_FAR
                    and not long & set(self._donuts_at(x))
                    and self._clear_of(enemy, x)
                    and self._run_ok(x)
                ]
                if far:
                    self.donut_to, self.donut_hops = random.choice(far), 0
                    return False
            self.donut_next = "hop"
        if max(self.donut_t) < DONUT_PAUSE:
            self.x, self.skid = before  # (stands a moment first)
            return True
        self.donut_next = None
        self._note(
            "Only donut lifts underfoot: a little hop where he is, so this one's count "
            "starts again",
            ("tune", "DONUT_TIME"),
        )
        self.donut_hops += 1
        self.x, self.skid = before
        self._hop_to(self.x)
        return True

    def _last_hop(self, enemy):
        """Waiting on donut lifts for a walker timed to the minute, in the last hop's time before
        he takes off for it: whether to hop where he is now. Yes if the lift he's on won't last
        till then, and a hop now still lands before (its count starts again as he lands, so
        it then lasts: he never has one fall under him as he should be taking off)."""
        if (
            enemy is None
            or enemy.sync_at is None
            or enemy.popped
            or enemy.state != "walk"
            or enemy.t_off is None
            or self.state not in ("watch", "hunt")
        ):
            return False
        hop = self.jump_time(DONUT_HOP_UP)
        last = self.tune.DONUT_TIME - DONUT_SPARE / 2  # (s on a lift it's sure to last)
        if not hop + 0.05 < enemy.t_off < hop + last:
            return False
        if max(self.donut_t, default=0.0) + enemy.t_off < last:
            return False  # (this one lasts)
        return edge_gap(self.x, enemy.x, enemy.frame.w) > abs(enemy.v) * hop + 2

    def _hop_safe(self, enemy):
        """Whether a little hop where he is is safe while he waits: what's coming is well off,
        and (timed to the minute) not about to need him to take off for it."""
        if enemy is None or not enemy.on_screen or enemy.done:
            return True
        if enemy.t_off is not None and enemy.t_off < self.jump_time(DONUT_HOP_UP) + 0.3:
            return False
        return edge_gap(self.x, enemy.x, enemy.frame.w) > SAFE_GAP + 8

    def _run_ok(self, x):
        """Whether a run over to x keeps every donut lift up: off the ones he's on in time, and
        on the one he stops on (from where his feet get onto it) a while short of its time (a
        hop where he is, there, starts it again)."""
        v, d = self._donut_speed, 1 if x > self.x else -1
        for i, t in enumerate(self.donut_t):
            a, b = self._span(i)
            if t > 0:  # (on it now)
                if (
                    a <= x < b
                    or ((b - self.x) if d > 0 else (self.x - a)) / v
                    > self.tune.DONUT_TIME - t - 0.05
                ):
                    return False
            elif a <= x < b and ((x - a) if d > 0 else (b - x)) / v > self.tune.DONUT_TIME - 0.15:
                return False
        return True

    def _floor_spots(self):
        """The spots in his walk (from where he is) where his feet are on no donut lift."""
        lo, hi = self._walk_span()
        return [x for x in range(math.ceil(lo), math.floor(hi) + 1) if not self._donuts_at(x)]

    def _donut_keep(self, enemy, gap):
        """px he keeps from it, stepping off a donut lift: gap; or, from a walker timed to the
        minute, only what it'll close before he takes off for it, and DONUT_NEAR more (so he
        steps towards it, to meet it on time, rather than away, and later still)."""
        if (
            enemy.sync_at is not None
            and not enemy.popped
            and enemy.state == "walk"
            and enemy.t_off is not None
        ):
            return min(gap, abs(enemy.v) * enemy.t_off + DONUT_NEAR)
        return gap

    def _span(self, i):
        """The stretch of his x (a <= x < b) where his feet are over donut lift i."""
        x0, x1, _ = self.donuts[i]
        return x0 - (FEET[1] - 1), x1 - FEET[0]

    def _holes(self):
        """The stretches of x where his feet are over a donut lift that's gone or falling."""
        return [
            self._span(i)
            for i in range(len(self.donuts))
            if self.lift_drop(i) is not None or self.lift_gone(i) is not None
        ]

    def _over_hole(self, x):
        """Whether standing at x, his feet are over a donut lift that's gone or falling."""
        return any(a <= x < b for a, b in self._holes())

    def _walk_span(self):
        """The stretch of the floor he can walk on from where he is, (lo, hi): where he wanders,
        short of any donut lift that's gone or falling (he turns back at its edge)."""
        lo, hi = max(self.lo, STAND_MIN), min(self.hi, STAND_MAX)
        for a, b in self._holes():
            if b <= self.x:
                lo = max(lo, b)
            elif a > self.x:
                hi = min(hi, a)
        return lo, hi

    def _fall_donuts(self, dt):
        """Donut lifts falling as SMB3's do (2/16 px a frame more each frame, at most $41/16 a
        frame), till they're below the panel: then gone, and back once DONUT_BACK s are up and
        he's off that spot (the game never brings one back: this is the panel's own)."""
        for i, f in enumerate(self.donut_fall):
            if f is None:
                continue
            f[1] = min(f[1] + self.tune.DONUT_GRAVITY * dt, self.tune.DONUT_FALL_CAP)
            f[0] += f[1] * dt
            if self.donuts[i][2] + f[0] >= H:
                self.donut_fall[i], self.donut_gone[i] = None, 0.0
        for i, g in enumerate(self.donut_gone):
            if g is None:
                continue
            g += dt
            a, b = self._span(i)
            if g >= self.tune.DONUT_BACK and not a <= self.x < b:
                g = None
            self.donut_gone[i] = g

    def _drop_target(self, i, enemy=None):
        """Where he hops off donut lift i as it starts to fall: the nearer spot just off either
        side of it, that's floor (in his walk), not over one that's gone and clear of what's
        coming; None if neither is."""
        x0, x1, _ = self.donuts[i]
        lo, hi = max(self.lo, STAND_MIN), min(self.hi, STAND_MAX)
        spots = [
            t
            for t in (x1 - 3, x0 - 13)
            if lo <= t <= hi and not self._over_hole(t) and self._clear_of(enemy, t)
        ]
        return min(spots, key=lambda t: abs(t - self.x), default=None)

    def _hop_to(self, target):
        """Hop over to target, drifting across in one jump (a hurdle, as his dodges' hops are):
        at his run, or slower if the hop can be short. Over any lift that's gone or falling."""
        dist = target - self.x
        total = max(abs(dist) / self.top_speed, self.jump_time(DONUT_HOP_UP))
        # (so jump_time(peak) is total)
        peak = self.tune.JUMP_GRAVITY * (total / 2) ** 2 / 2
        if dist:
            self.face(1 if dist > 0 else -1, skid=False)
        self.state, self.air_t, self.hurdle = "jump", 0.0, True
        self.jump_h, self.hop_vx = 0.0, dist / total
        self.hop_lo, self.hop_hi = STAND_MIN, STAND_MAX
        # (a low hop, just as high as gets him across at his run: under his clearance over an enemy)
        self.spin, self.extra_clear, self.donut_to = False, peak - self.clearance, None

    def _clear_of(self, enemy, x):
        """Whether a spot at x is clear of what's coming (SAFE_GAP from an enemy on the panel)."""
        return (
            enemy is None
            or not enemy.on_screen
            or enemy.done
            or edge_gap(x, enemy.x, enemy.frame.w) >= SAFE_GAP
        )

    @property
    def _leap_reach(self):
        """px across a running jump gets him, at most (as high as DONUT_LEAP_UP)."""
        return self.top_speed * self.jump_time(DONUT_LEAP_UP)

    def _cross_spot(self, enemy, fresh=True, floor=False, outside=None):
        """Where to jump to, off a donut lift he can't walk off (every spot he can walk to is on
        one he's been on for long), over a gone one: the nearest clear of what's coming (and,
        fresh, of lifts he's been on for long; floor, of any lift), within a running jump's
        reach; None if none is."""
        long = (
            {i for i, t in enumerate(self.donut_t) if t >= DONUT_FRESH * self.tune.DONUT_TIME}
            if fresh
            else set()
        )
        lo, hi = max(self.lo, STAND_MIN), min(self.hi, STAND_MAX)
        reach = self._leap_reach
        spots = [
            x
            for x in range(math.ceil(lo), math.floor(hi) + 1)
            if abs(x - self.x) <= reach
            and not self._over_hole(x)
            and not long & set(self._donuts_at(x))
            and not (floor and self._donuts_at(x))
            and self._clear_of(enemy, x)
            and not (outside and outside[0] <= x <= outside[1])
        ]
        return min(spots, key=lambda x: abs(x - self.x), default=None)

    def _nearest_clear(self, x):
        """The nearest spot to x he can stand on, clear of any donut lift that's gone or falling."""
        lo, hi = max(self.lo, STAND_MIN), min(self.hi, STAND_MAX)
        for k in range(129):
            for c in (x - k / 2, x + k / 2):
                if lo <= c <= hi and not self._over_hole(c):
                    return c
        return x

    def _keep_off_holes(self, was):
        """On foot, he's never over a donut lift that's gone or falling: he turns back to where
        he was, or, if he's come down over one, goes to the nearest spot clear of it."""
        if (
            self.airborne
            or self.state in ("enter", "exit", "to_exit", "pipe", "door")
            or not self._over_hole(self.x)
        ):
            return
        if not self._over_hole(was):
            self.x, self.dir = was, -self.dir
        else:
            self.x = self._nearest_clear(self.x)

    # --- dealing with the enemy ------------------------------------------------------
    # On the ground and free to act, he asks the enemy what to do about it
    # (enemy.response) and does it: each of these returns 'stomp', 'kick', 'star',
    # 'starkill' or None, as update does.

    def _deal_with(self, dt, enemy, leaving):
        todo = enemy.response(self) if enemy else None
        if todo not in ("dodge", "meet_lunge", "flee_bass"):
            self.dodge_to, self.dodge_run = None, False
        if self.notes is not None:
            if todo in ("fetch", "meet_star"):
                self._say_way(todo)
            elif self.star > 0 and self._prey(enemy):
                self._say_way("run_into")
            elif enemy and enemy.sync_at and not enemy.popped and enemy.state == "walk":
                self._say_way("minute")
            else:
                self._say_way(todo)
        if todo in ("fetch", "meet_star"):
            return getattr(self, "_" + todo)(dt, enemy)
        if self.star > 0 and self._prey(enemy):
            return self._run_into(dt, enemy)
        if enemy and enemy.sync_at and not enemy.popped and enemy.state == "walk":
            # Timed to the minute: wait for it; the scene says when to jump. (Something
            # staying put out of his reach, or running late (it won't be in reach when he
            # has to take off), he goes to meet, just till it's on time.)
            toward = 1 if enemy.x > self.x else -1
            self.face(toward)
            if (
                (enemy.still and not self.in_reach(enemy)) or enemy.late
            ) and STAND_MIN < self.x + toward < STAND_MAX:
                self.state = "hunt"
                self.walk(dt, self.tune.WALK_SPEED)
            else:
                self.state = "watch"
            return None
        if todo:
            return getattr(self, "_" + todo)(dt, enemy)
        self._get_on(dt, leaving)
        return None

    def _fetch(self, dt, enemy):
        """A 1-up: go and get it (or, timed to the hour, wait for it to arrive)."""
        self.face(1 if enemy.x > self.x else -1)
        if self.hold or enemy.sync_at:
            self.state = "watch"
        else:
            self.state = "hunt"
            self.walk(dt, self.tune.WALK_SPEED)

    def _meet_star(self, dt, enemy):
        """The star bouncing in: go and meet it (or, coming his way, wait for it)."""
        gap = enemy.x - self.x
        self.face(1 if gap > 0 else -1, skid=False)
        if abs(gap) < 12 and enemy.lift < art_height(self.look.stand):
            self.state = "idle"
            return "star"
        if gap * enemy.dir < 0 and abs(gap) < 30:
            self.state = "watch"
        else:
            self.state = "hunt"
            self.walk(dt, self.tune.WALK_SPEED)

    def _run_into(self, dt, enemy):
        """With the star: run straight into it, and it's done for."""
        prey = self._prey(enemy)
        self.face(1 if prey.x + prey.frame.w / 2 > self.mid else -1, skid=False)
        if edge_gap(self.x, prey.x, prey.frame.w) < -2:
            if not prey.star_touchable:  # (Magikoopa fading in: not there to touch yet)
                self.state = "watch"
                return None
            self.prey, self.state = prey, "hunt"
            return "starkill"
        self.state = "hunt"
        self.walk(dt, self.tune.STAR_RUN)

    def _side_clear(self, top, w, speed, extra=0):
        """How far off (middle to middle) something w wide, its top `top` px up, coming
        at him at `speed` must still be when he takes off to come down on it, so it's
        not into his side before he's up over its head. (He steers onto it from there:
        Enemy.steer_onto.) A slow one (a Swooper) needs him off well before it gets
        to him; a fast one (a Bullet Bill) gets under him in the time anyway."""
        return (w + HERO_W) / 2 + speed * self._rise_time(top, top + self.clearance + extra) + 1

    def _note_onto(self, gap, speed, contact, side, top, w, extra, e, slack=0):
        """Why he's taken off now to come down on something coming at him."""
        if self.notes is None:
            return
        refs = (self._speed_ref(e), ("tune", "JUMP_GRAVITY"), ("tune", "CLEARANCE"))
        t_up = self._rise_time(top, top + self.clearance + extra)
        if speed * contact + slack >= side:
            self._note(
                f"Takes off: it's {gap:.0f} px off (middle to middle), and coming at {speed:.0f} px/s it "
                f"covers that in the {contact:.2f} s his jump takes to come down on its top, "
                f"{top:.0f} px up",
                *refs,
            )
        else:
            self._note(
                f"Takes off: it's {gap:.0f} px off (middle to middle). At {speed:.0f} px/s it's slow, so he "
                f"goes while it's still clear of his side: {(w + HERO_W) / 2:.0f} px for half of it and half "
                f"of him, and {speed * t_up:.0f} px more for the {t_up:.2f} s till he's up over its head. He "
                f"steers in onto it in the air",
                *refs,
            )

    def _passes_under(self, top, over, w, speed):
        """Whether something w wide, its top `top` px up, coming at `speed`, gets all the
        way under him while a jump `over` px up has him up over it."""
        peak = over + self.clearance
        if top >= peak:
            return False
        above = self._land_time(top, peak) - self._rise_time(top, peak)
        return speed * above >= w + HERO_W

    def _stop_shell(self, dt, enemy):
        """A shell kicked back at him (by a blue Koopa): time a stomp onto it, which stops it."""
        gap = abs(enemy.x - self.x)
        self.face(1 if enemy.x > self.x else -1, skid=False)
        self.state = "watch"
        speed = abs(enemy.v)
        contact = self.contact_time(enemy.height)
        side = self._side_clear(enemy.height, enemy.frame.w, speed)
        if gap <= max(speed * contact + 10, side):
            self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, enemy.height, False
            self.spin = False
            self._note_onto(
                gap, speed, contact, side, enemy.height, enemy.frame.w, 0, enemy, slack=10
            )

    def _time_jump(self, dt, bullet):
        """A Bullet Bill: stand and time a jump onto it, or clean over it. (Or a Grinder
        rolling along its line: spin-bounce off it, or jump clean over.)"""
        speed, w = abs(bullet.v), bullet.frame.w
        gap = abs(bullet.x + w / 2 - self.mid)
        coming = (bullet.x + w / 2 - self.mid) * bullet.dir < 0
        self.face(1 if bullet.x > self.x else -1, skid=False)
        self.state = "watch"
        top = bullet.lift + bullet.height
        grinder = bullet.rolls_on
        over = max(HURDLE_H, top + 12) if grinder else HURDLE_H
        plan = bullet.plan
        if plan != "stomp" and not self._passes_under(top, over, w, speed):
            plan = "stomp"  # too slow to get under him in a jump (a Swooper)
        if coming and plan == "stomp":
            extra = 11 if grinder else 0  # well up, so it rolls in under him, not into him
            contact = self.contact_time(top, self.clearance + extra)
            side = self._side_clear(top, w, speed, extra)
            if gap <= max(speed * contact, side):
                self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, top, False
                self.spin, self.extra_clear = grinder and self.can("spin"), extra
                if plan != bullet.plan:
                    self._note(
                        f"It was to be jumped clean over, but at {speed:.0f} px/s it would take "
                        f"{(w + HERO_W) / speed:.1f} s to pass under him, longer than any jump keeps him "
                        f"up: he stomps it instead",
                        self._speed_ref(bullet),
                        ("tune", "JUMP_GRAVITY"),
                    )
                self._note_onto(gap, speed, contact, side, top, w, extra, bullet)
        else:
            if coming and gap <= speed * self.peak_time(over + self.clearance):
                # Take off so it passes under us at the top of the jump.
                self.state, self.air_t, self.jump_h, self.hurdle, self.hop_vx = (
                    "jump",
                    0.0,
                    over,
                    True,
                    0.0,
                )
                self._note(
                    f"Jumps clean over it: it's {gap:.0f} px off (middle to middle), and at {speed:.0f} px/s "
                    f"it gets under him in the {self.peak_time(over + self.clearance):.2f} s his jump, "
                    f"{over + self.clearance:.0f} px up, takes to peak",
                    self._speed_ref(bullet),
                    ("tune", "JUMP_GRAVITY"),
                    ("tune", "CLEARANCE"),
                )

    def _mount(self, beetle):
        """Landed on a Para-Beetle: he rides it, held on its top and carried across with it (SMB3
        prg005.asm:3586-3595). Its dip starts under him (Beetle.mount)."""
        self.state, self.air_t = "ride", 0.0
        self.lift = beetle.lift + beetle.height
        self.ride_dx = self.x - beetle.x
        self.spin, self.extra_clear, self.riding_off = False, 0, False
        beetle.mount()
        self._note(
            "Lands on the Para-Beetle: it dips under him, then climbs, carrying him across; he hops "
            "off before its top gets to the panel's"
        )

    def _ride(self, dt, enemy):
        """On a Para-Beetle: carried on its top as it dips and climbs (the game has it climb as long as
        he's on). If the scene may end (ride_off), he rides it on, off the top of the panel or a side, and
        the next scene comes on (offstage). Else he hops off before his head is at the panel's top
        (RIDE_HEAD) or he's carried to a side (RIDE_SIDE), or once it's gone."""
        if enemy is None or enemy.state != "path" or not enemy.ridden:
            return self._hop_off(enemy)
        self.x = enemy.x + self.ride_dx
        self.lift = enemy.lift + enemy.height
        if (
            self.lift + art_height(self.look.stand) + RIDE_HEAD >= GROUND_Y
            or self.mid < RIDE_SIDE
            or self.mid > W - RIDE_SIDE
        ):
            if self.ride_off or self.riding_off:
                self.riding_off, self.exit_dir = True, enemy.dir  # (on from the other side next)
            else:
                self._hop_off(enemy)

    def _hop_off(self, enemy):
        """Off the top of a Para-Beetle: a small hop back the way it's come, as it goes on past him
        (the panel's speeds don't get him clear of its side in one drop, so he keeps on back from it
        once down, till he is: Hero._unride). Within his walk, never over a gap."""
        back = -enemy.dir if enemy is not None else -self.dir
        if enemy is not None:
            enemy.release()
        self.state, self.air_t, self.unride_top = "unride", 0.0, self.lift
        self.unride_t = air_time(RIDE_HOP, self.tune.JUMP_GRAVITY, self.lift)
        self.unride_from = enemy
        self.hop_vx = back * (self.tune.RUN_SPEED if self.can("run") else self.tune.WALK_SPEED)
        self.hop_lo, self.hop_hi = self._walk_span()

    def _unride(self, dt):
        """Hopping off a Para-Beetle: down onto the floor, then on back from it at the same pace till
        he's clear of its side (or it's gone). Touching it while he does is no harm (Beetle.touch_ok)."""
        self.air_t += dt
        self.x = clamp(self.x + self.hop_vx * dt, self.hop_lo, self.hop_hi)
        self.lift = max(0.0, self.unride_top + flight(self.air_t, RIDE_HOP, self.tune.JUMP_GRAVITY))
        b = self.unride_from
        clear = b is None or b.gone or edge_gap(self.x, b.x, b.frame.w) >= 0
        if self.air_t >= self.unride_t and clear:
            self.state, self.lift, self.timer, self.hop_vx, self.unride_from = (
                "idle",
                0.0,
                random.uniform(0.5, 1.5),
                0.0,
                None,
            )

    def _watch(self, dt, enemy):
        """Stand still till it's done (Bowser's fireballs raining down either side of him)."""
        self.state = "watch"

    def _watch_facing(self, dt, enemy):
        """Watch it, facing its middle (Wendy coming up out of her pipe, taunting him...)."""
        self.state = "watch"
        self.face(1 if enemy.x + enemy.frame.w / 2 > self.mid else -1, skid=False)

    def _watch_it(self, dt, enemy):
        """Watch it do its thing, and hop what it throws along the ground (a Rocky
        Wrench's wrench): the lowest hop that's clear of it all the way over, straight up
        or on at his walk towards it (the time it's under him, his feet above it)."""
        zone = enemy.blast
        if zone is not None:
            # a lit Bob-omb: out of reach of its blast first (his body, 2..14 px of him, clear of it)
            lo, hi = max(self.lo, STAND_MIN), min(self.hi, STAND_MAX)
            spots = [
                x for x in (zone[0] - 14 - BLAST_CLEAR, zone[1] - 2 + BLAST_CLEAR) if lo <= x <= hi
            ]
            if self.x + 14 + BLAST_CLEAR > zone[0] and self.x + 2 - BLAST_CLEAR < zone[1]:
                to = (
                    min(spots, key=lambda x: abs(x - self.x))
                    if spots
                    else (
                        lo
                        if abs(lo - (zone[0] + zone[1]) / 2) > abs(hi - (zone[0] + zone[1]) / 2)
                        else hi
                    )
                )
                if abs(to - self.x) > 0.5:
                    self.state = "hunt"
                    self.face(1 if to > self.x else -1, skid=False)
                    self.walk(dt, self.tune.RUN_SPEED if self.can("run") else self.tune.WALK_SPEED)
                    return
        self.state = "watch"
        self.face(1 if enemy.x > self.x else -1, skid=False)
        thrown = enemy.wrench_threat
        if thrown is None:
            return
        threats, stand = [thrown], art_height(self.look.stand)
        if first_hit(lambda t: (self.x, 0.0, stand), threats) > ACT_WITHIN:
            return  # (it won't reach him standing, or not yet)
        lo, hi = min(max(self.lo, STAND_MIN), self.x), max(min(self.hi, STAND_MAX), self.x)
        toward = -1 if thrown.vx > 0 else 1  # (the way it's coming)
        hops = []
        for over in HOPS:
            peak = over + self.clearance
            total = self.jump_time(peak)
            for d in (0, toward):
                dx = d * self.tune.WALK_SPEED * total
                if not lo <= self.x + dx <= hi:
                    continue
                hops.append(
                    (
                        (over, d),
                        lambda t, peak=peak, total=total, dx=dx: (
                            self.x + dx * min(t / total, 1.0),
                            self._jump_lift(t, peak) if t < total else 0.0,
                            stand,
                        ),
                    )
                )

        def clears(how, wait=0.0):
            return first_hit(delayed(how, wait, self.x, stand), threats) == math.inf

        ok = [
            o
            for o in sorted(hops, key=lambda o: (o[0][0], o[0][1] != 0))
            if any(clears(o[1], w) for w in (0.0, *LATER))
        ]
        if not ok:
            # no way clear: the longest
            (over, d), _ = max(hops, key=lambda o: first_hit(o[1], threats))
        else:
            # the lowest that clears it, given time: now, or wait for it
            (over, d), how = ok[0]
            if not clears(how):
                return
        self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, over, True
        self.hop_vx = d * self.tune.WALK_SPEED
        self.hop_lo, self.hop_hi = lo, hi
        self.spin, self.extra_clear = False, 0
        way = "straight up" if not d else "on at his walk, towards it"
        self._note(
            f"Hops what it threw: {over:.0f} px up, {way}, so his feet clear it as it passes under him",
            ("tune", "JUMP_GRAVITY"),
        )

    def _watch_pass(self, dt, enemy):
        """Something passing by: stand still and watch it go (turning to it once he's
        noticed it: a Boo creeping up behind him, only once it's there)."""
        self.state = "watch"
        if enemy.hops_over:
            pass  # a Paratroopa bouncing over: he just looks up at it
        elif enemy.noticed:
            self.face(1 if enemy.x > self.x else -1)

    def _step_back(self, dt, enemy):
        """Step back from the heap of bones so it can get up and go."""
        gap = enemy.x - self.x
        if (
            edge_gap(self.x, enemy.x, enemy.frame.w) < SAFE_GAP + 4
            and STAND_MIN < self.x - (1 if gap > 0 else -1) < STAND_MAX
        ):
            self.state = "hunt"
            self.face(-1 if gap > 0 else 1, skid=False)
            self.walk(dt, self.tune.WALK_SPEED)
        else:
            self.state = "watch"
            self.face(1 if gap > 0 else -1, skid=False)

    def _bump(self, dt, leaping):
        """Stand still; it comes up into the soles of his feet and that's that."""
        self.state = "watch"
        if leaping.lift + leaping.height >= self.lift and abs(leaping.x - self.x) < 10:
            self.state, self.air_t = "bump", 0.0
            return "stomp"

    def _clear_spiny(self, dt, spiny):
        """A Spiny, with no spin jump (SMB3): as it comes in, he hops clean over it, taking
        the lowest hop that's clear of it now (drifting over it if he must, as a run
        does); until then, or if none is, he lets it by (dodge.py)."""
        threats = spiny.threats()
        if first_hit(lambda t: (self.x, 0.0, art_height(self.look.stand)), threats) == math.inf:
            # (it won't reach him standing where he is: let it by)
            return self._dodge(dt, spiny)
        clear = [
            (name, how)
            for name, how in plans(self)
            if name[0] == "hop" and first_hit(how, threats) == math.inf
        ]
        if not clear:
            return self._dodge(dt, spiny)
        (_, over, dx), _ = min(clear, key=lambda o: (o[0][1], abs(o[0][2])))
        self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, over, True
        self.hop_vx = dx / self.jump_time(over + self.clearance)  # (its drift, over the hop)
        self.hop_lo = min(max(self.lo, STAND_MIN), self.x)
        self.hop_hi = max(min(self.hi, STAND_MAX), self.x)
        self.spin, self.extra_clear = False, 0
        self._note(
            f"Hops {over:.0f} px, drifting {abs(dx)} px {'towards' if dx * (1 if spiny.x > self.x else -1) > 0 else 'away from'} "
            f"it: a Spiny can't be landed on without a spin jump, so he hops clean over it",
            ("tune", "JUMP_GRAVITY"),
        )

    def _go_for(self, dt, walking):
        """Something on foot: let it come in a way, head for it, and jump on it from SAFE_GAP."""
        if walking.spec.get("spiky") and not self.can("spin"):
            # (SMB3: no spin jump, and landing on a Spiny hurts him: he hops clean over it, or lets it by)
            return self._clear_spiny(dt, walking)
        if (
            walking.spec.get("spiky")
            and edge_gap(self.x, walking.x, walking.frame.w) <= SAFE_GAP + 2
            and not STAND_MIN <= self._behind(walking) <= STAND_MAX
            and STAND_MIN < self.x - (1 if walking.x > self.x else -1) < STAND_MAX
        ):
            # A Spiny: back off till there's room behind it to come down after the spin jump.
            self.state = "hunt"
            self.face(-1 if walking.x > self.x else 1, skid=False)
            self.walk(dt, self.tune.WALK_SPEED)
        elif self._shots_coming(walking):
            # A bone or magic still on its way over him: wait (ducked) till it's past before
            # going for the one who threw it, backing off if it comes too close meanwhile.
            gap = walking.x - self.x
            away = -1 if gap > 0 else 1
            if (
                edge_gap(self.x, walking.x, walking.frame.w) < SAFE_GAP - 2
                and not walking.still
                and not self.ducking
                and STAND_MIN < self.x + away < STAND_MAX
            ):
                self.state = "hunt"
                self.face(away, skid=False)
                self.walk(dt, self.tune.WALK_SPEED)
            else:
                self.state = "watch"
                self.face(-away, skid=False)
        else:
            gap = walking.x - self.x
            self.face(1 if gap > 0 else -1)
            edge = edge_gap(self.x, walking.x, walking.frame.w)
            # (a hopper's: as high as it hops)
            h = getattr(walking, "top_max", walking.lift + walking.height)
            if (
                edge <= self.takeoff_gap(h, walking.frame.w, self._approach(walking))
                and walking.turns_in < self._takeoff(h, walking.frame.w, self._approach(walking))[5]
            ):
                # it turns before he'd be down on it: he lets it turn first
                self.state = "watch"
            elif edge <= self.takeoff_gap(h, walking.frame.w, self._approach(walking)):
                self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, h, False
                self.pick_spin(walking)
                self._note_takeoff(edge, walking)
            elif walking.walked < walking.depth:
                self.state = "watch"  # let it come in a way first
            else:
                if self.state != "hunt":
                    # off for it: at a walk, or (as often as players do) at a run
                    self.hunt_run = self.can("run") and random.random() < RUN_SHARE
                    self.hunt_v = self.tune.HUNT_SPEED
                self.state = "hunt"
                if self.hunt_run:
                    self.hunt_v = min(self.hunt_v + self.tune.RUN_ACCEL * dt, self.tune.RUN_SPEED)
                    self.running = True
                self.walk(dt, self.hunt_v if self.hunt_run else self.tune.HUNT_SPEED)

    def _note_takeoff(self, edge, e, timed=None):
        """Why he's taken off for something on foot from here."""
        if self.notes is None:
            return
        # (a hopper's: as high as it hops)
        h = getattr(e, "top_max", e.lift + e.height)
        _gap, middle, side, closing, t_up, t_down = self._takeoff(h, e.frame.w, self._approach(e))
        approach = self._approach(e)
        comes = (
            f"his run ({self.top_speed:.0f} px/s) and its walk at him ({approach:.0f} px/s)"
            if approach > 0.5
            else f"his run ({self.top_speed:.0f} px/s) less its walk away ({-approach:.0f} px/s)"
            if approach < -0.5
            else f"his run ({self.top_speed:.0f} px/s)"
        )
        if middle >= side:
            why = (
                f"{comes} close {closing:.0f} px/s between them, which in the {t_down:.2f} s till he's down on "
                f"its top, {h:.0f} px up, brings him in over its middle"
            )
        else:
            why = (
                f"no nearer, as {comes} close {closing:.0f} px/s between them, which would have him into its "
                f"side in the {t_up:.2f} s before he's up over its head"
            )
        first = timed or f"Takes off {edge:.0f} px from it (edge to edge)"
        self._note(
            f"{first}: {why}",
            ("tune", "RUN_SPEED"),
            self._speed_ref(e),
            ("tune", "JUMP_GRAVITY"),
            ("tune", "CLEARANCE"),
        )

    def _dodge(self, dt, enemy, still=False):
        """Something throwing things at him (a Hammer Bro, Spike...): keep his distance from
        it, and get out of the way of what it throws (dodge.py: duck, step aside or hop,
        whichever keeps him clear of all of it, as late as still works)."""
        threats = enemy.threats()
        away = -1 if enemy.x + enemy.frame.w / 2 > self.mid else 1
        stand = art_height(self.look.stand)
        walk = self.tune.WALK_SPEED
        if self.dodge_to is not None:
            # stepping (or running) aside: on till he's there, while that still keeps him clear
            to, x0 = self.dodge_to, self.x
            d = 1 if to > x0 else -1
            if self.dodge_run:
                gone = run_distance(self, self.dodge_v)
                speed = min(self.dodge_v + self.tune.RUN_ACCEL * dt, self.tune.RUN_SPEED)
            else:
                gone, speed = (lambda t: walk * t), walk
            if (
                abs(to - x0) > 0.5
                and first_hit(lambda t: (x0 + d * min(gone(t), abs(to - x0)), 0.0, stand), threats)
                == math.inf
            ):
                self.state, self.dir, self.dodge_v = "hunt", d, speed
                self.running = self.dodge_run
                self.x += clamp(to - x0, -speed * dt, speed * dt)
                self.moved = True
                return None
            self.dodge_to, self.dodge_run = None, False
        pick = choose(
            self, threats, away, edge_gap(self.x, enemy.x, enemy.frame.w) < enemy.keep_away, still
        )
        if pick is None:
            # nothing on its way to him: keep his distance from it, facing it
            if (
                enemy.on_screen
                and edge_gap(self.x, enemy.x, enemy.frame.w) < enemy.keep_away
                and STAND_MIN < self.x + away < STAND_MAX
                and first_hit(lambda t: (self.x + away * walk * t, 0.0, stand), threats, 0.4)
                == math.inf
            ):
                self.state, self.dir = "hunt", away
                self.walk(dt, walk)
            else:
                self.state = "watch"
                self.face(-away, skid=False)
            return None
        if pick == "duck":
            self.state, self.dodge_duck = "watch", True
        elif pick[0] in ("step", "run"):
            to = self.dodge_to = pick[1]
            self.dodge_run, self.dodge_v = pick[0] == "run", walk
            self.state, self.dir = "hunt", 1 if to > self.x else -1
            self.x += clamp(to - self.x, -walk * dt, walk * dt)
            self.moved = True
        else:  # a hop, straight up or drifting; it goes under him
            self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, pick[1], True
            # (its drift, over the hop)
            self.hop_vx = pick[2] / self.jump_time(pick[1] + self.clearance)
            self.hop_lo = min(max(self.lo, STAND_MIN), self.x)
            self.hop_hi = max(min(self.hi, STAND_MAX), self.x)
            self.spin, self.extra_clear = False, 0
            way = (
                "straight up"
                if not pick[2]
                else f"drifting {abs(pick[2])} px {'away from' if pick[2] * away > 0 else 'towards'} it"
            )
            self._note(
                f"Hops {pick[1]:.0f} px, {way}: of standing, ducking, stepping either way or hopping, only a "
                f"hop keeps everything it threw off him",
                ("tune", "JUMP_GRAVITY"),
            )
        return None

    # --- a Boss Bass (SMB3 3-8) --------------------------------------------------------
    # px up he'd jump to come down on a Boss Bass's head (no higher: on the panel)
    FISH_PEAKS = (20, 24, 30, 36)
    # px up its head is at least, out of the water, when he comes down on it
    FISH_UP = 6

    def _meet_lunge(self, dt, fish):
        """A Boss Bass, swimming after him under the water and leaping out at him: he
        watches for it; as it comes, he jumps so as to come down on its head (as often as
        its stomp_share), or else gets out of its way (dodge.py: a hop over it, a step or
        a run clear), whichever keeps it off him."""
        self.state = "watch"
        if self.dodge_to is None:
            self.face(1 if fish.x + fish.frame.w / 2 > self.mid else -1, skid=False)
        threats = fish.threats()
        if not threats:
            return None
        stand = art_height(self.look.stand)
        if self.dodge_to is None and first_hit(lambda t: (self.x, 0.0, stand), threats) == math.inf:
            return None  # (it won't reach him where he is)
        if fish.plan == "stomp" and self.dodge_to is None:
            plan = self._fish_stomp(threats[0])
            if plan is not None:
                peak, land = plan
                self.state, self.air_t, self.hurdle, self.spin, self.extra_clear = (
                    "jump",
                    0.0,
                    False,
                    False,
                    0,
                )
                self.fish_jump = {"peak": peak, "land": land}
                self._note(
                    f"Jumps {peak:.0f} px up, to come down on its head {land:.2f} s from now, as it "
                    f"comes up under him",
                    ("tune", "JUMP_GRAVITY"),
                    ("setting", "leap"),
                )
                return None
            if first_hit(lambda t: (self.x, 0.0, stand), threats) > ACT_WITHIN:
                return None  # (a jump onto it may yet work out: wait)
        return self._dodge(dt, fish)

    def _flee_bass(self, dt, fish):
        """The water's up and a Boss Bass is swimming at him from the side, low:
        he gets out of its way (dodge.py: a hop straight up over it, up out of the water if
        it's just over his head), as late as still works. (Only straight up: where it turns
        back depends on where he is, so its way, worked out with him where he is, holds.)"""
        return self._dodge(dt, fish, still=True)

    def _fish_aim(self, lunge, x, t, land):
        """His speed across t s into a jump onto a Boss Bass, landing `land` s after take-off:
        towards over its middle where it'll be then (no faster than his run)."""
        left = max(land - t, 0.05)
        p = lunge.at(max(land - t, 0.0))
        if p is None:
            return 0.0
        aim = p[0] + (lunge.w - HERO_W) / 2
        return clamp((aim - x) / left, -self.top_speed, self.top_speed)

    def _fish_stomp(self, lunge):
        """A jump from here, now, that comes down on the Boss Bass's head (its way: lunge)
        without it touching him first: (peak, s till he's on it), or None."""
        stand = art_height(self.look.stand)
        ok = []
        for peak in self.FISH_PEAKS:
            total = self.tune.jump_time(peak)
            x, t = self.x, 0.0
            # where his way down first meets its head
            land = None
            k = 1
            while k * STEP <= total:
                tt = k * STEP
                p = lunge.at(tt)
                if p is None:
                    break
                top = p[1] + lunge.h
                if tt > total / 2 and top >= self.FISH_UP and peak * arc(tt / total) <= top:
                    land = tt
                    break
                k += 1
            if land is None:
                continue
            # steering there: never into it before he's on its head
            good, t = True, 0.0
            while t < land - STEP / 2:
                t += STEP
                x = clamp(x + self._fish_aim(lunge, x, t, land) * STEP, STAND_MIN, STAND_MAX)
                box = lunge.box(t)
                if box is None:
                    break
                bx, bl, bw, bh = box
                lift = peak * arc(t / total)
                if (
                    t < land - STEP / 2
                    and bx < x + HERO_W - 2
                    and bx + bw > x + 2
                    and bl < lift + stand
                    and bl + bh > lift
                ):
                    good = False
                    break
            box = lunge.box(land)
            if good and box is not None and edge_gap(x, box[0], box[2]) <= -LAND_ON:
                ok.append((peak, land))
        return random.choice(ok) if ok else None

    def _fish_jump(self, dt, fish):
        """In a jump onto a Boss Bass: steer over its head; down on it, that's a stomp."""
        peak, land = self.fish_jump["peak"], self.fish_jump["land"]
        total = self.tune.jump_time(peak)
        self.air_t += dt
        self.lift = peak * arc(self.air_t / total)
        threats = fish.threats() if fish is not None and fish.state in ("swim", "leap") else []
        if threats:
            self.x = clamp(
                self.x + self._fish_aim(threats[0], self.x, self.air_t, land) * dt,
                STAND_MIN,
                STAND_MAX,
            )
        if fish is not None and fish.leaping and self.air_t > total / 2:
            top = fish.lift + fish.height
            if self.lift <= top and edge_gap(self.x, fish.x, fish.frame.w) <= -LAND_ON:
                self.state, self.air_t, self.lift, self.jump_h = "bounce", 0.0, top, top
                self.fish_jump = None
                return "stomp"
        if self.air_t >= total:
            self.state, self.lift, self.timer, self.fish_jump = "idle", 0.0, 0.5, None
        return None

    def _shake_off(self, dt, enemy):
        """Micro-Goombas stuck to him: little hops, over and over, till they drop off."""
        self.state, self.air_t = "bump", 0.0

    def _watch_catch(self, dt, shell):
        """A blue Koopa's got the shell under its foot: watch."""
        self.state = "watch"
        self.face(1 if shell.x > self.x else -1, skid=False)

    def _let_back_in(self, dt, shell):
        """The Koopa that came out of the shell: let it get back in (or, if it's near,
        keep clear of it)."""
        x, doing = shell.koopa
        self.face(1 if x > self.x else -1, skid=False)
        near = edge_gap(self.x, x, 16) < SAFE_GAP
        if not near and doing in ("back", "hop_in") and edge_gap(self.x, shell.x, 16) < SAFE_GAP:
            x, near = shell.x, True  # it'll be a whole Koopa there: clear of the shell, too
        room = STAND_MIN < self.x - (1 if x > self.x else -1) < STAND_MAX
        if near and room:
            self.state = "hunt"
            self.face(-1 if x > self.x else 1, skid=False)
            self.walk(dt, self.tune.WALK_SPEED)
        elif near and abs(shell.x - self.x) <= KICK_REACH:
            # backed up against the edge: kick the shell at it after all
            self.state, self.timer, self.kick_t = (
                "idle",
                random.uniform(1.5, 3),
                self.tune.KICK_POSE,
            )
            return "kick"
        else:
            self.state = "watch"

    def _kick_shell(self, dt, shell):
        """A shell (or a flipped Galoomba): kick it."""
        gap = shell.x - self.x
        self.state = "kick"
        self.face(1 if gap > 0 else -1)
        if shell.kick_reach(self):
            self.state, self.timer = "idle", random.uniform(1.5, 3)
            self.kick_t = self.tune.KICK_POSE
            self._note("Kicks it: it's up against him", ("tune", "KICK_POSE"))
            return "kick"
        if abs(gap) > KICK_REACH or shell.lift <= 0:
            # (close, under something hopping: he waits for it)
            self.walk(dt, self.tune.WALK_SPEED)

    def _get_on(self, dt, leaving):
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
            if self.x < self.lo or self.x > self.hi:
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

    def _look_up(self, enemy):
        """Something well over his head to watch: Bowser's fireballs coming down,
        or a hopper or flier passing high over him."""
        if not self.can("look_up") or self.airborne or not enemy:
            return False
        if enemy.falling is not None:
            return enemy.falling
        if enemy.state != "path":
            return False
        # a Paratroopa: all the while it's coming over him
        if enemy.hops_over:
            return (
                edge_gap(self.x, enemy.x, enemy.frame.w) < 10
                and enemy.lift >= art_height(self.look.stand) + 2
            )
        return (
            edge_gap(self.x, enemy.x, enemy.frame.w) < 6
            and art_height(self.look.stand) + 2 <= enemy.lift < art_height(self.look.stand) + 30
        )

    @property
    def low(self):
        """How tall he can make himself for something to pass over: crouched if he can."""
        return art_height(self.look.duck if self.can("duck") else self.look.stand)

    def _overhead(self, enemy):
        """Something passing by is right over him, low enough to touch his head
        standing but not crouched: duck (if he can)."""
        look = self.look
        if self.dodge_duck:
            self.dodge_duck = False
            if self.can("duck") and not self.airborne:
                return True
        if not self.can("duck") or self.airborne or not enemy:
            return False
        low, high = art_height(look.duck), art_height(look.stand) + 2
        for sx, slift, _sd, _age in enemy.shots:  # a bone, magic or a baseball coming over
            if (
                edge_gap(self.x, sx - enemy.shot_span, 2 * enemy.shot_span) < 4
                and low <= slift < high
            ):
                return True
        # (its hops clear him standing)
        if enemy.state != "path" or enemy.hops_over or not enemy.ducked_under:
            return False
        if enemy.spec.get("followers"):  # Boo Buddies: any of them
            lifts = [
                enemy.path(enemy.t - k * enemy.spec["lag"])[:2]
                for k in range(enemy.spec["followers"] + 1)
            ]
            return any(
                edge_gap(self.x, x, enemy.frame.w) < 4 and low <= lift < high for x, lift in lifts
            )
        return edge_gap(self.x, enemy.x, enemy.frame.w) < 4 and low <= enemy.lift < high

    @property
    def offstage(self):
        if self.state == "ride" and self.riding_off:  # carried off on a Para-Beetle
            return self.lift > GROUND_Y + 1 or self.x > W + 1 or self.x < -17
        return self.state == "exit" and (self.x > W + 1 if self.exit_dir > 0 else self.x < -17)

    @property
    def gone_in(self):
        """All the way down the pipe, or at the door long enough: the screen can go dark."""
        if self.state == "pipe":
            return self.sink >= art_height(self.look.pipe or self.look.stand) + 2
        return self.state == "door" and self.exit_t >= self.tune.DOOR_HOLD

    def draw(self, img):
        if not self.airborne:
            self.spin = False
        if self.state == "pipe":
            body = self.body()
            if body:
                img.paste(body[0], body[1:], body[0])
            return
        frame = self._pose()
        im = frame.get(self.dir < 0)
        look = self.look
        for dx, age in self.dust:
            d = look.dust[min(int(age / self.tune.DUST_FRAME), len(look.dust) - 1)]
            dim = d.get()
            img.paste(dim, (round(dx - d.w / 2), GROUND_Y - 2 - d.h // 2), dim)
        if self.star > 0:
            # flashing through the colors with the star (more slowly as it runs out)
            k = (
                int(
                    self.anim
                    / (
                        self.tune.STAR_FLASH
                        if self.star > self.tune.STAR_TAIL
                        else self.tune.STAR_FLASH_TAIL
                    )
                )
                % 4
            )
            if k:
                im = _hue_shift(im, k * 64)
        img.paste(im, (int(self.x), GROUND_Y - frame.h - round(self.lift)), im)
        if (
            look.kick_fx
            and self.kick_t > self.tune.KICK_POSE - self.tune.KICK_FX
            and not self.airborne
        ):
            # the burst where his foot meets it, on the side he's kicking
            fx = look.kick_fx[0 if self.dir > 0 else -1]
            fim = fx.get()
            img.paste(
                fim, (round(self.mid + self.dir * 11 - fx.w / 2), GROUND_Y - 6 - fx.h // 2), fim
            )

    def body(self):
        """Him as drawn: (image, x, y), or None if none of him shows."""
        if self.state == "pipe":
            # facing out of the screen, sinking into the pipe (only what's above its mouth shows)
            frame = self.look.pipe or self.look.stand
            keep = frame.h - round(self.sink)
            if keep <= 0:
                return None
            return (
                frame.get().crop((0, 0, frame.w, keep)),
                int(self.x),
                GROUND_Y - frame.h + round(self.sink),
            )
        frame = self._pose()
        return frame.get(self.dir < 0), int(self.x), GROUND_Y - frame.h - round(self.lift)

    def _pose(self):
        """The frame of him to draw now."""
        look = self.look
        if self.ducking:
            frame = look.duck
        elif self.looking or (self.state == "door" and self.can("look_up")):
            frame = look.look_up
        elif self.kick_t > 0 and self.can("kick") and not self.airborne:
            frame = look.kick
        elif self.state == "sink" and look.swim:
            # sinking back to the floor, treading water
            frame = look.swim[
                int(self.air_t / (self.tune.SWIM_FRAME * self.tune.SWIM_TREAD)) % len(look.swim)
            ]
        elif self.airborne and self.swimming and look.swim:
            # under water, up off the seabed (or off a head) is a stroke, from its first
            # frame as he leaves: no jump
            frame = look.swim[
                min(int(self._stroke_age() / self.tune.SWIM_FRAME), len(look.swim) - 1)
            ]
        elif self.airborne and self.spin:
            frame = look.spin[int(self.anim / self.tune.SPIN_FRAME) % len(look.spin)]
        elif self.airborne and look.jump:
            frame = look.jump
        elif self.skid > 0 and self.can("skid"):
            frame = look.skid
        elif self.swimming and look.swim and (self.stroking or self.bob > 0):
            # strokes, faster as he goes along, slower treading water
            # the stroke's frames, in step with the lift each stroke gives him
            frame = look.swim[min(int(self.stroke * len(look.swim)), len(look.swim) - 1)]
        elif self.can("run") and (
            self.state == "exit" or self.running or (self.state == "hunt" and self.star > 0)
        ):
            # his walk's frames, at his run's faster step (SMB1: 3 frames a step to his walk's
            # 5; SMB3: 2 to 4. The arms-out frames need the P-meter full: SMB3's at $37,
            # SMW's at $2F, faster than his run's $28 and $24; never on the panel)
            frame = look.walk[int(self.anim / self.tune.RUN_STEP) % len(look.walk)]
        elif self.sliding:
            frame = (
                look.skid if (self.vx > 0) != (self.dir > 0) and self.can("skid") else look.stand
            )
        elif (
            self.state in ("walk", "hunt", "kick", "enter", "exit", "shift", "to_exit")
            or self.donut_to is not None
        ) and look.walk:
            # (SMW: on ice his feet race; on the seabed, at 30 px/s, they step every 8
            # frames against 6 at a walk)
            ft = (
                self.tune.ICE_FRAME
                if self.slippery
                else self.tune.SEABED_FRAME
                if self.swimming
                else self.tune.WALK_STEP
            )
            frame = look.walk[int(self.anim / ft) % len(look.walk)]
        else:
            frame = look.stand
        return frame
