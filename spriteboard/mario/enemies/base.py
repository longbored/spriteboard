"""The base enemy: a plain walker, plus what several kinds share (falling away, a puff of
smoke, following a planned path). A kind overrides the hooks documented below: `start`,
`act`, `_draw_behind`, `_body_frame` (the frame for its body, if not `frame`), `_flipped`
(whether its body is mirrored), `_shown`, `_draw_front`, `draw_over_hero`.
"""

import math
import random

from PIL import ImageOps

from ...scene import GROUND_Y, H, W
from ..common import (
    HOLD_OUT,
    HOLD_TURNING,
    HOLD_UP,
    KICK_GAP,
    KICK_REACH,
    SLOWDOWN,
    STAND_MAX,
    STAND_MIN,
    UP_SLOWDOWN,
    air_time,
    art_height,
    edge_gap,
    fit_height,
    frames,
    launch,
)
from ..games import tuning
from ..settings import PANEL, Frames, Setting, Tune, value

# Thrown things (a bone, Magikoopa's magic, a Chuck's baseballs) fly level SHOT_LIFT px up:
# clear of him ducked, not standing, so he ducks as they pass.
SHOT_LIFT = 16
# per step (SMW: a bone's counter goes 1.5 a frame, a step every 8)
SHOT_FRAME = frames(16 / 3)
BOOM_FRAME = frames(2)  # a Bob-omb's explosion, per frame (SMW: its stars move every 2 frames)
BOOM_TIME = frames(64)
PUFF_FRAME = frames(8)  # a spin jump's puff of smoke (SMW: 8)

# The floor's sides are solid to what falls past them: it's kept to the gap (all but SIDE_IN px, as
# the games' own checks let it into a wall), moved clear at SIDE_PUSH px/s at least, and turned
# back by a side it runs into. A shell between two of them rattles: the panel slows things across
# more than down, so from there on it goes across at the rate it falls.
SIDE_IN = 2
SIDE_PUSH = 40.0
RATTLE = UP_SLOWDOWN / SLOWDOWN

BELT_GAP = 3  # px off him what's lying on a conveyor belt stops

SKIP = "skip"  # arrive_on_time: it can't be timed to the minute here

THROWING = (
    Setting("aim_hold", 0.5, "s", "it holds its aim before it throws", game=PANEL),
    Setting("throw_hold", 0.3, "s", "it holds its throwing pose", game=PANEL),
)


def on_floor(floor, mid):
    """Whether `mid` is on this floor interval. A gap is a point, and is a drop."""
    x0, x1 = floor
    return x0 < x1 and x0 <= mid <= x1


def over_floor(scene, x, w):
    """Whether something at x, w wide, has its middle over this scene's floor."""
    return on_floor(scene.stage.floor_under(x + w / 2), x + w / 2)


def stand_spots(hero):
    """Where he can stand on this scene and panel, every 2 px, including stretches he can jump to."""
    spots = []
    for lo, hi in hero.stand_stretches():
        spots.extend(float(x) for x in range(math.ceil(lo), math.floor(hi) + 1, 2))
    return spots


def step_to_a_spot(scene, kind, works, on_time=False):
    """Step to the nearest stand where `works(hx)` is true. False if nowhere on this panel."""
    hero = scene.hero
    spots = [x for x in stand_spots(hero) if works(x)]
    if not spots:
        if not on_time:
            scene.director.try_later()
        return False
    spot = min(spots, key=lambda x: abs(x - hero.x))
    if on_time:
        hero.step_to(spot)
    else:
        scene.director.step_aside(kind, spot)
    return True


def spots_a_way_off(hx, w, lo, hi):
    """Where something w wide can come up lo..hi px from the hero (either side, all of it in view),
    every 2 px."""
    spots = []
    for d in (-1, 1):
        for gap in range(lo, hi + 1, 2):
            x = hx + 16 + gap if d > 0 else hx - gap - w
            if 0 <= x <= W - w:
                spots.append(float(x))
    return spots


def own_tune(scene, frames):
    """Its own game's tuning (frames: its, with "_game"), wherever it is; else the scene's."""
    game = frames.get("_game")
    return tuning(game) if game else scene.tune


def arrive_a_way_off(cls, scene, kind, frames, faces_left, behavior, gap):
    """One appearing gap (lo, hi) px from the hero, facing him; with no room either side,
    he steps over first."""
    hero = scene.hero
    if hero.state != "idle":
        scene.director.hold(kind)
        return None
    hx, w = hero.x, frames["walk"][0].w

    def spots_from(at):
        return [x for x in spots_a_way_off(at, w, *gap) if over_floor(scene, x, w)]

    spots = spots_from(hx)
    if not spots:
        step_to_a_spot(scene, kind, lambda at: bool(spots_from(at)))
        return None
    scene.director.pending = None
    x = random.choice(spots)
    return cls(
        kind, frames, faces_left, x, 1 if hx > x else -1, behavior, tune=own_tune(scene, frames)
    )


class Enemy:
    """What every enemy shares (and the 1-up and the star). Its subclasses are the kinds."""

    # he's wading (cast.keep_up), so jumps are lower: no higher than on a 32 px panel
    shallow = False
    # the water's surface, px over the ground line, on a floating level (SMB3 3-8)
    surface = None
    FRAMES = (
        Frames(
            "walk",
            "moving (walking, flying, swimming...), in a loop; its first frame is how it looks coming in, and sets its size",
            need=True,
            many=True,
        ),
        Frames(
            "squished",
            "flattened by a stomp (a Goomba); without it, a stomp does what its other groups and settings say",
            many=False,
        ),
    )
    FLAGS = (
        Setting(
            "spin",
            False,
            "flag",
            "now and then he spin-jumps onto it, and it goes up in a puff of smoke (one that's flipped or shrinks on a stomp does anyway)",
        ),
        Setting(
            "stomped",
            None,
            "choice",
            "what a stomp does, if not what its frames say: fall, knocked out and dropped off the bottom (SMW's Monty Mole, Swooper)",
            options=("fall",),
        ),
        Setting(
            "star_proof",
            False,
            "flag",
            "the star can't hurt it: he lets it be (SMW's Dry Bones, Mega Mole, Magikoopa, "
            "Koopa Kids, Grinder and Fuzzy)",
        ),
        Setting(
            "swims",
            False,
            "flag",
            "it swims: it only comes where all the scene is water (a seabed), and nothing else does there (a level group's pool is cut to fit)",
        ),
    )
    SETTINGS = (
        Setting(
            "anim", Tune("WALK_FRAME"), "frames", "a step of its walk (or its flying, swimming...)"
        ),
    )
    # states the hero stands and watches (hopping anything it throws along the ground)
    WATCHED = ()
    # ...and those it stays put in on the floor, unless that's a conveyor belt
    LIES = ("shell", "squished", "crumble", "aim", "throw")
    rolls_on = False
    # it bounces clean over him (a Paratroopa): he doesn't duck or turn, just looks up
    hops_over = False
    STAR_HITS = True  # the star could reach it (not down a pipe, or under water)
    DEAD = ("fall", "squished", "puff", "boom", "thrown", "held")  # states it's done for in
    handled = False  # he's stepping up to it to pick it up, or has
    over_hero = False  # drawn in front of him (held, as he turns round)
    can_hold = False  # stomped, he can pick it up and carry it (shells.py)...
    holds_for = math.inf  # ...for this many s, before it wakes
    ducked_under = True
    passes_behind = False
    # drawn before the stage, so its fence's mesh covers it (a net Koopa on the far side)
    behind_scenery = False
    wrench_speed = 0.0
    naked = None  # shells.Koopa
    small = False  # shells.Rex
    upside = False  # shells.Galoomba
    # a red Paratroopa hovering: [where it stops, height, time there] (fliers.Paratroopa)
    hover = None
    # the stretch of the panel with floor (the scene keeps it up to date)
    floor = (-math.inf, math.inf)
    floors = ()  # ...and every stretch of it, where there are gaps
    rattles = False  # falling between two sides of the floor, it's hit one
    shake = 0  # px down everything on the panel is, but the clock (a Thwomp landing)
    carried = 0.0  # px that moved it this frame, lying on it
    belt = 0.0  # px/s the floor moves (negative: left), where it's a conveyor belt
    dropping = False  # gone over the edge of the floor, falling (walkers.Walker.mind_the_edge)
    turns_in = math.inf
    # the scene's about to want it gone (the minute change's quiet spell, or the hero leaving):
    # one that would stay on goes
    wind_down = False
    # something he can land on and ride, not stomp (passers.Beetle, giants.MegaMole)
    rideable = False
    carries_off = False
    walked_over = False

    def __init__(self, kind, frames, faces_left, x, direction, behavior="walk", tune=None):
        self.kind, self.frames, self.faces_left = kind, frames, faces_left
        self.tune = tune or tuning("SMW")
        self.x, self.dir = float(x), direction
        self.state, self.timer, self.anim = "walk", 0.0, 0.0
        self.height = frames["walk"][0].h
        self.walked = 0.0
        self.depth = random.uniform(20, 48)  # how far it comes in before the hero goes for it
        self.lift = 0.0  # bottom edge, px above the ground line
        self.sync_at = None  # the minute change this one is timed to, if it is
        self.late = False  # not where it should be by now (the scene says)
        # s till he takes off for it (the scene says; None: not walking at him)
        self.t_off = None
        self.popped = False
        self.hit = False  # stomped at least once (a Rex takes two)
        self.clock_after = False  # pop the clock once its puff of smoke clears
        self.lift0 = -(H - GROUND_Y) - self.height
        self.flips = False  # stomped fish flip over as they fall
        self.still = False
        self.wrench = None  # Rocky Wrench's thrown wrench: [x, direction, age]
        self.spec = frames.get("_spec", {})
        self.shots = []  # thrown things in flight: [x, lift, dir, age]
        self.count = 0
        # the scene keeps these up to date: the hero's height, x, direction, lift
        self.hero_h = 20
        self.hero_x = None
        self.hero_dir = 1
        self.hero_lift = 0.0
        self.flop = False
        self.speed = None  # px/s, if not its state's usual
        self.path_frame = None
        self.fall_vx = 0.0
        self.water = False
        self.slippery = False
        self.start()

    def start(self):
        """Its first state (once the shared attributes are set)."""

    # --- coming in -------------------------------------------------------------

    @classmethod
    def available(cls, scene):
        """Whether one can come in this scene at all (a Grinder needs its line in view)."""
        return True

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """One coming in now, from either side but not on top of the hero. None if it isn't
        coming yet (the class has told `scene.director`: `hold`, `step_aside` or `try_later`)."""
        hero = scene.hero
        left = random.random() < 0.5
        near_left, near_right = hero.stand_min + 24, hero.stand_max - 24
        if left and hero.x < near_left:
            left = False
        elif not left and hero.x > near_right:
            left = True
        x0, x1 = scene.stage.ground
        if x0 > -math.inf and x1 < math.inf:
            # his stretch has a drop either side: whichever side of the panel has floor
            floors = scene.stage.floors()
            x0, x1 = floors[0][0], floors[-1][1]
            near_left, near_right = STAND_MIN + 24, STAND_MAX - 24
        if cls.ON_FOOT and (x0 > -math.inf) != (x1 < math.inf):
            left = x1 < math.inf
            if (hero.x < near_left) if left else (hero.x > near_right):
                scene.director.step_aside(kind, near_left if left else near_right)
                return None
        scene.director.pending = None
        x, d = (-16, 1) if left else (W, -1)
        return cls(kind, frames, faces_left, x, d, behavior, tune=own_tune(scene, frames))

    @classmethod
    def sync_rank(cls, behavior):
        """How much the scene would rather send it timed to the minute (0 first); None if
        it can't be."""
        return None

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """One timed for the hero to land on it `left` s from now; None if it's too soon
        (ask again next frame); SKIP if it can't be timed here (the clock comes late)."""
        return SKIP

    def follow(self, path, seconds):
        """Pass by along a planned path, (x, lift) = path(t), for `seconds`."""
        self.state, self.t, self.path, self.path_end = "path", 0.0, path, seconds
        self.x, self.lift = path(0.0)[:2]

    @property
    def gravity(self):
        """px/s/s down (a third as much in water, as in the game)."""
        return self.tune.WATER_GRAVITY if self.water else self.tune.GRAVITY

    def hop_time(self, height):
        return air_time(height, self.gravity)

    def fall(self, vy, dt):
        """vy after dt s more of falling (never faster than the game lets things fall)."""
        cap = self.tune.WATER_FALL_CAP if self.water else self.tune.FALL_CAP
        return max(vy - self.gravity * dt, -cap)

    @property
    def pace(self):
        """Multiplier on its speeds across: 3/4 in water (SMW: anything that moves under
        gravity, so a walker or a shell, not a Bullet Bill)."""
        return self.tune.WATER_PACE if self.water else 1.0

    def v_over(self, t):
        """Its speed across, on average over the next t s (one that sweeps: SweepingTroopa)."""
        return self.v

    @property
    def v(self):
        if self.still:
            return 0.0
        if self.state == "fly" and self.speed:
            return self.speed * self.dir
        if self.state == "walk" and self.speed:
            return self.on_belt(self.speed * self.pace * self.dir)
        if self.state == "fly":
            return self.tune.BULLET_SPEED * self.dir
        v = (
            {
                "walk": self.tune.ENEMY_SPEED,
                "rebuilt": self.tune.ENEMY_SPEED,
                "slide": self.tune.SHELL_SPEED * (RATTLE if self.rattles else 1),
                "item": self.tune.ITEM_SPEED,
            }.get(self.state, 0.0)
            * self.pace
            * self.dir
        )
        return self.on_belt(v) if self.state in ("walk", "rebuilt") else v

    def on_belt(self, v):
        """Its walk at v px/s on a conveyor belt: carried along with it, and as fast as ever against
        it, its feet going twice as fast (SMB3's Dry Bones; nothing else there minds a belt)."""
        return v + self.belt if v * self.belt > 0 and self.lift == 0 else v

    @property
    def against_belt(self):
        return self.belt * self.dir < 0 and self.state in ("walk", "rebuilt")

    def _lie_on_belt(self, dt):
        """Carried along by it, till it's up against him."""
        self.carried = 0.0
        if not self.belt or self.state not in self.LIES or self.lift != 0:
            return
        x = self.x + self.belt * dt
        if self.hero_x is not None and self.hero_lift < 1:
            near = edge_gap(self.hero_x, x, self.frame.w)
            if near < BELT_GAP and near < edge_gap(self.hero_x, self.x, self.frame.w):
                return
        self.x, self.carried = x, x - self.x

    @property
    def step_time(self):
        return frames(self.setting("anim") * (0.5 if self.against_belt else 1))

    def setting(self, key):
        return value(type(self), self.spec, self.tune, key)

    @classmethod
    def setting_in(cls, frames, tune, key):
        """One of the settings of an enemy of this class with these frames (its theme entry under
        "_spec"), in this game: for one that isn't made yet."""
        return value(cls, frames.get("_spec", {}), tune, key)

    @property
    def top_y(self):
        return GROUND_Y - self.lift - self.frame.h

    @property
    def on_screen(self):
        """At least 4 px of it in view."""
        return 4 - self.frame.w < self.x < W - 4

    @property
    def in_view(self):
        """Whether any of what it draws is on the panel (Bowser: his fireballs)."""
        return self.on_screen

    @property
    def noticed(self):
        """Whether the hero has seen it (and turns to it) as it passes by."""
        return True

    def response(self, hero):
        """What the hero does about it now: a Responses method name, or None (he wanders,
        waits or heads off)."""
        if self.dropping:
            return None
        if self.state == "slide":  # a shell kicked back at him (by a blue Koopa)
            return "stop_shell" if (self.x + 8 - (hero.x + 8)) * self.dir < 0 else None
        if self.state == "fly":
            return "time_jump"
        if self.state in self.WATCHED:
            return "watch_it"
        if self.state == "path":
            return "watch_pass"
        if self.state == "walk" and self.on_screen:
            return "go_for"
        if self.state == "shell":
            return "kick_shell"
        if self.state == "held":
            return "carry"
        return None

    @property
    def wrench_threat(self):
        """Something it threw along the ground that he hops over (a Rocky Wrench's wrench),
        as a box(t) for dodge.first_hit (where it is t s from now); None if none."""
        return None

    @property
    def falling(self):
        """Whether things it drops are still coming down (Bowser's fireballs); None if none."""
        return None

    # --- what the hero asks of it --------------------------------------------
    # it walks (with the star, the scene sends only these)
    ON_FOOT = False
    on_net = False  # it climbs nets: all that comes where a scene is net and no floor
    runs_from = False  # there's no beating it: he runs off a side away from it
    # it never comes in: it's there already as he walks on, or not at all (Director.start_stage)
    IN_PLACE = False
    LONG = False

    @classmethod
    def takes(cls, spec, tune):
        """About how many s it's around for, if known before it comes (nothing is sent that
        would still be about when the minute's quiet spell starts). LONG ones take 10."""
        return 10.0 if cls.LONG else 0.0

    @property
    def spin_jump(self):
        """ "always" (off a Spiny's back), "maybe" (now and then, leaving a puff), or None."""
        if self.spec.get("spiky"):
            return "always"
        return "maybe" if "puff" in self.frames else None

    @property
    def star_hits(self):
        """Whether the star kills it."""
        return self.STAR_HITS and not self.setting("star_proof")

    def star_target(self):
        """With the star, whether he'd leap or run into it wherever it is (in the air, passing
        by): it's in view and not done for (star_prey: on the ground, he just runs into it)."""
        return (
            self.star_hits
            and not self.dropping
            and self.state not in self.DEAD
            and bool(self.in_view)
            and self.star_box(0.0) is not None
        )

    def star_box(self, t):
        """Where it'll be t s from now, (x, lift, w, h), for him to meet it with the star; None if
        it's not to be touched then (gone, down a pipe)."""
        f = self.frame
        if self.state == "path":
            if self.t + t > self.path_end:
                return None
            x, lift = self.path(self.t + t)[:2]
            return x, lift, f.w, f.h
        return self.x + self.v * t, self.lift, f.w, self.height

    def star_prey(self, current=True):
        """With the star, whether he'd run into it now (`current`: the one he's dealing with;
        else one he's done with that's walking off)."""
        if self.dropping:
            return False
        if current:
            return self.state in ("walk", "shell") and self.on_screen and self.star_hits
        return self.state == "walk" and self.on_screen

    @property
    def blast(self):
        """Where it hurts him when it goes off, (x0, x1), while lit (a Bob-omb); else None."""
        return None

    @property
    def star_touchable(self):
        """With the star, whether running into it knocks it out (else he waits)."""
        return True

    @property
    def steer_onto(self):
        """Whether he steers his jump to come down on it."""
        return self.state in ("fly", "slide")

    @property
    def jump_over_top(self):
        """px over its top he jumps to stomp it, if not as far as over any head (a flashing
        shell, kept low)."""
        return None

    @property
    def rebound_on(self):
        """Whether, stomped, he can come straight back down on it (a squashed Rex)."""
        return False

    @property
    def heap(self):
        """Whether it's a heap to land beside (a Dry Bones)."""
        return False

    @property
    def done(self):
        """Whether it's done with and walks off, harmless."""
        return False

    @property
    def pops_low(self):
        """Whether the clock comes up from under his feet (a leaping Cheep-Cheep)."""
        return self.state == "fall" and self.flips

    def act(self, dt):
        """Its own doings each frame, before thrown things move. A walker has none."""

    def update(self, dt):
        self.anim += dt
        self.x += self.v * dt
        if self.state in ("walk", "fly"):
            self.walked += abs(self.v) * dt
        self._lie_on_belt(dt)
        self.act(dt)
        self.mind_the_edge()
        if self.dropping:
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            self._off_the_sides(dt)
        for sh in self.shots:
            sh[0] += sh[2] * self.spec["shot"]["speed"] * dt
            sh[3] += dt
        self.shots = [sh for sh in self.shots if -12 < sh[0] < W + 12]
        if self.state == "boom":
            self.timer += dt
        if self.state == "squished":
            self.timer -= dt
        if self.state == "fall":
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            self.x += self.fall_vx * dt
        if self.state == "thrown":
            self.x += self.dir * self.setting("throw_speed") * dt
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
        if self.state == "puff":
            self.timer += dt
        if self.state == "path":
            self.t += dt
            p = self.path(self.t)
            self.x, self.lift = p[:2]
            self.path_frame = p[2] if len(p) > 2 else None
            if len(p) > 3:
                self.dir = p[3]

    def mind_the_edge(self):
        """At the edge of the floor: over it, or back (walkers.Walker). Most don't walk."""

    def _off_the_sides(self, dt):
        """Falling past the floor: its sides are solid."""
        w = self.frame.w
        mid = self.x + w / 2
        if self.lift >= 0 or any(x0 < mid < x1 for x0, x1 in self.floors):
            return
        lo = max((x1 for _, x1 in self.floors if x1 <= mid), default=-math.inf) - SIDE_IN
        hi = min((x0 for x0, _ in self.floors if x0 >= mid), default=math.inf) - w + SIDE_IN
        if lo > hi:  # wider than the gap
            lo = hi = (lo + hi) / 2
        if lo <= self.x <= hi:
            return
        inward, push = (1 if self.x < lo else -1), max(SIDE_PUSH, abs(self.v)) * dt
        self.x = min(self.x + push, lo) if inward > 0 else max(self.x - push, hi)
        if self.v * inward < 0:
            self._turn_back(inward)
            self.rattles = True

    def _turn_back(self, direction):
        """Sent the other way by a wall."""
        self.dir = direction

    def _throw(self):
        w = self.frames["walk"][0].w
        hand = self.x + (w if self.dir > 0 else 0)
        self.shots.append([hand, self.spec["shot"].get("lift", SHOT_LIFT), self.dir, 0.0])
        self.count += 1

    def _face_hero(self, band=0):
        """Turn to face him, but not while he's within `band` px of it (no flipping back
        and forth with him right over it)."""
        if self.hero_x is not None and abs(self.hero_x - self.x) > band:
            self.dir = 1 if self.hero_x > self.x else -1

    @property
    def gone(self):
        if self.shots:
            return False
        if self.dropping:
            return self.lift < self.lift0 - 1
        if self.state == "boom":
            return self.timer >= BOOM_TIME
        if self.state in ("drop", "appear", "aim", "windup", "throw"):
            return False
        if self.state == "squished":
            return self.timer <= 0
        if self.state == "fall":
            return self.lift < self.lift0 - 1
        if self.state == "thrown":
            return self.lift < self.lift0 - 1 or self.x < -17 or self.x > W + 1
        if self.state == "puff":
            return self.timer >= PUFF_FRAME * len(self.frames["puff"])
        if self.state == "path":
            return self.t >= self.path_end
        if self.state == "fly":
            return self.x > W + 1 if self.dir > 0 else self.x < -self.frame.w - 1
        return self.x < -self.frame.w - 1 or self.x > W + 1

    def stomp(self):
        if self.spec.get("stomped") == "fall":
            # knocked out: over and down off the bottom (SMW: a Monty Mole, a Swooper)
            self.state, self.vy, self.flips, self.still, self.speed = "fall", 0.0, True, False, None
            return
        if self.spec.get("spiky"):
            return
        if self.state in ("leap", "fly"):
            self.state, self.vy = "fall", 0.0
        else:
            self._stomped()

    def _stomped(self):
        """What a stomp does to it on foot: squashed flat (shells.py overrides)."""
        self.state, self.timer = "squished", self.tune.SQUISH_TIME

    def stomped_by(self, hero):
        """Landed on by the hero. Returns when the clock comes out of it: "now", "after"
        (once its smoke clears), or "walks_off" (now, and it walks on, done with: a Spiny)."""
        if self.spec.get("spiky"):
            hero.away = hero.behind(self)
            return "walks_off"
        if hero.spin and "puff" in self.frames:
            hero.spin_drop = True
            self.poof()
            return "now" if self.sync_at else "after"  # (timed to the minute: right on it)
        self.stomp()
        hero.rebound = False
        self._bounce_off(hero)
        return "now"

    def _bounce_off(self, hero):
        if self.state == "shell" and hero.away is None:
            # (the game bounces him off at 3 px a frame, as off anything) down beside it, the
            # side he came from
            # (on a conveyor belt, where it's carried away from him)
            side = 1 if hero.ground_x > self.x else -1
            if self.belt:
                side = -1 if self.belt > 0 else 1
            hero.away = self.x + self.frame.w + KICK_GAP if side > 0 else self.x - 16 - KICK_GAP
        elif self.state == "fall" and hero.away is None:
            hero.away = hero.x

    def star_hit(self, direction):
        """Run into by the hero with the star: flipped over, up and away off the bottom."""
        # (an empty shell falls as one)
        self.star_shell = self.state == "shell" and "shell" in self.frames
        self.state, self.vy, self.flips, self.still = (
            "fall",
            launch(fit_height(self.tune.KNOCK_RISE, self.height, self.lift), self.gravity),
            True,
            False,
        )
        self.fall_vx = direction * self.tune.KNOCK_SPEED

    def poof(self):
        self.state, self.timer = "puff", 0.0

    def kick_reach(self, hero):
        """Whether he's within his kick's reach (a 16 px shell: KICK_REACH between their x's;
        a wider one, a knocked Mechakoopa, from its own edge)."""
        return edge_gap(hero.x, self.x, self.frame.w) <= KICK_REACH - 16

    def held_by(self, hero, turning):
        """In his hands, ahead of him or, as he turns round with it, between him and us."""
        self.state, self.over_hero = "held", turning
        self.x = hero.x + hero.dir * (HOLD_TURNING if turning else HOLD_OUT)
        self.lift = hero.lift + HOLD_UP

    def kicked_by(self, hero):
        self.kick(1 if self.x > hero.x else -1)

    def kick(self, direction):
        """Kicked: it slides away (a shell)."""
        self.state, self.dir = "slide", direction

    def throw(self, direction):
        """Kicked up and away in an arc (a Galoomba on its back, a flopping fish)."""
        self.state, self.dir, self.vy = (
            "thrown",
            direction,
            launch(self.setting("throw_rise"), self.gravity),
        )

    @property
    def frame(self):
        if self.state == "boom":
            boom = self.frames["boom"]
            return boom[int(self.timer / BOOM_FRAME) % len(boom)]
        if self.state == "squished":
            return self.frames["squished"]
        if self.state == "puff":
            puff = self.frames["puff"]
            return puff[min(int(self.timer / PUFF_FRAME), len(puff) - 1)]
        walk = self.frames["walk"]
        if self.path_frame is not None:
            return walk[self.path_frame % len(walk)]
        walk = self._own_frames(walk, 0)
        return walk[int(self.anim / self.step_time) % len(walk)]

    def _own_frames(self, seq, k):
        """Those of `seq` that the one k behind the first keeps to (its "each" setting)."""
        n = self.spec.get("each")
        return seq[k * n :][:n] or seq if n else seq

    def _draw_path_extras(self, img):
        if self.state == "path" and self.spec.get("followers"):
            # (a Blooper's babies: their own frames, smaller, along its middle)
            seq = self.frames.get("kid") or self.frames["walk"]
            for k in range(1, self.spec["followers"] + 1):
                x, lift = self.path(max(self.t - k * self.spec["lag"], 0.0))[:2]
                own = self._own_frames(seq, k)
                f = own[int((self.anim + k * 0.3) / self.step_time) % len(own)]
                im = f.get((self.dir > 0) if self.faces_left else (self.dir < 0))
                img.paste(
                    im,
                    (int(x + (self.frames["walk"][0].w - f.w) / 2), round(GROUND_Y - lift - f.h)),
                    im,
                )
        if self.state == "path" and "zs" in self.frames and self.path_frame in (0, 1):
            # a Rip Van Fish asleep: its Z's drifting up over its head
            zs = self.frames["zs"]
            ph = (self.t / frames(32)) % len(zs)  # (SMW: each size for 32 frames)
            z = zs[int(ph)]
            zx = self.x + (self.frame.w - 6 if self.dir > 0 else -2) + (ph % 1) * 2 * self.dir
            img.paste(z.get(), (int(zx), round(self.top_y - z.h - 1 - (ph % 1) * 3)), z.get())
        if self.state == "path" and "trail" in self.frames:
            trail = self.frames["trail"]
            for k in range(2):
                t = trail[(int(self.anim / frames(4)) + k) % len(trail)]  # (SMW: 4 frames a puff)
                tx = self.x + (
                    self.frames["walk"][0].w + k * t.w if self.dir < 0 else -(k + 1) * t.w
                )
                im = t.get(self.dir > 0)
                img.paste(im, (int(tx), round(self.top_y + (self.frame.h - t.h) / 2)), im)

    def _draw_behind(self, img):
        """What it draws before its body (and before its thrown things)."""

    def _body_frame(self):
        return self.frame

    def _flipped(self):
        return (self.dir > 0) if self.faces_left else (self.dir < 0)

    def _shown(self, im):
        """What of its body shows: all of it."""
        return im

    def _draw_front(self, img):
        """What it draws over its body."""

    shot_span = 6  # px either side of its middle a shot reaches across

    def shot_hits(self, sx, slift, hx, hlift, hh):
        """Whether a shot at sx, slift px up would hurt the hero at hx, hlift px up, hh tall
        (his drawn part, 2 px in from each side of his frame)."""
        f = self.frames[self.spec["shot"]["frames"]][0]
        return (
            sx - f.w / 2 < hx + 14
            and sx + f.w / 2 > hx + 2
            and slift < hlift + hh
            and slift + art_height(f) > hlift
        )

    def _draw_shot(self, img, sx, slift, sd, age):
        spin = self.frames[self.spec["shot"]["frames"]]
        f = spin[int(age / SHOT_FRAME) % len(spin)]
        im = f.get(sd > 0)
        img.paste(im, (int(sx - f.w / 2), round(GROUND_Y - slift - f.h)), im)

    def draw(self, img):
        if self.state != "held" or not self.over_hero:
            self._draw(img)

    def _draw(self, img):
        self._draw_path_extras(img)
        self._draw_behind(img)
        for sx, slift, sd, age in self.shots:
            self._draw_shot(img, sx, slift, sd, age)
        body = self.body()
        if body is not None:
            im, x, y = body
            img.paste(im, (x, y), im)
        self._draw_front(img)

    def draw_over_hero(self, img):
        """What it draws in front of the hero, after him."""
        if self.state == "held" and self.over_hero:
            self._draw(img)

    def body(self):
        """Its body as drawn: (image, x, y), or None if none of it shows."""
        frame = self._body_frame()
        im = frame.get(self._flipped())
        if self.state == "fall" and self.flips:
            im = ImageOps.flip(im)
        im = self._shown(im)
        return None if im is None else (im, int(self.x) + self._body_dx(frame), round(self.top_y))

    def _body_dx(self, frame):
        """px right of x a frame's drawn: other widths (a heap of bones) stay centered under where
        its walk was."""
        return (self.frames["walk"][0].w - frame.w) // 2

    # states it can touch him in harmlessly (touch.py doesn't count them)
    HARMLESS = ("fall", "squished", "puff", "boom", "thrown", "held")

    def touch_ok(self, hero):
        """Whether it touching him is as it should be: harmless, behind, in his hands, or a 1-up."""
        return (
            self.state in self.HARMLESS
            or (self.handled and self.state in ("shell", "slide"))
            or self.state == "item"
            or self.done
            or self.passes_behind
            or self.behind_scenery
        )
