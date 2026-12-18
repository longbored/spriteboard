"""The base enemy: everything most enemies share.

An enemy walks on from a side (or is put somewhere by its class's own entrance),
moves each frame (`update`), is drawn (`draw`), and is dealt with: stomped
(`stomp`), spin-jumped into a puff (`poof`), kicked (`kick`) or run into with
the star (`star_hit`). `gone` says when the scene can let it go.

What a plain walker does is here, along with what several kinds share: a Koopa's
shell and the Koopa that slides out of it, a Galoomba flipped on its back, a
Rex squashed small, falling away, a puff of smoke, and following a planned path.
Anything one kind does on its own lives in that kind's class, which overrides the
hooks below:

    start()          its first state, as it comes in
    act(dt)          its own doings each frame (before thrown things move)
    _draw_behind()   what it draws before its body (thrown things, bits flying)
    _body_frame()    the frame for its body, if not `frame`
    _flipped()       whether its body is mirrored
    _shown(im)       what of its body shows (coming up out of the floor)
    _draw_front()    what it draws over its body
    draw_over_hero() what it draws over the hero (drawn after him)
"""

import math
import random

from PIL import ImageOps

from ...scene import GROUND_Y, WIDER, H, W
from ..common import (
    KICK_GAP,
    KICK_REACH,
    air_time,
    art_height,
    edge_gap,
    fit_height,
    frames,
    launch,
)
from ..games import tuning
from ..settings import PANEL, Frames, Setting, Tune, value

# Things thrown over the hero's head (a Dry Bones' bone, Magikoopa's magic, a
# Chuck's baseballs) fly level, SHOT_LIFT px up: clear of him ducked, not standing,
# so he ducks as they pass.
SHOT_LIFT = 16
# a spinning shot, per step (SMW: a bone's counter goes 1.5 a frame, a step every 8)
SHOT_FRAME = frames(16 / 3)
BOOM_FRAME = frames(2)  # a Bob-omb's explosion, per frame (SMW: its stars move every 2 frames)
BOOM_TIME = frames(64)  # ...and how long it goes on
PUFF_FRAME = frames(8)  # the puff of smoke a spin jump leaves, per frame (SMW: 8)

SKIP = "skip"  # arrive_on_time: it can't be timed to the minute here

# The settings of something that stops to throw (a Dry Bones, Magikoopa, a Chuck)
THROWING = (
    Setting("aim_hold", 0.5, "s", "it holds its aim before it throws", game=PANEL),
    Setting("throw_hold", 0.3, "s", "it holds its throwing pose", game=PANEL),
)


def spots_a_way_off(hx, w, lo, hi):
    """Where something w wide can come up lo..hi px from the hero (either side, all of
    it in view), every 2 px."""
    spots = []
    for d in (-1, 1):
        for gap in range(lo, hi + 1, 2):
            x = hx + 16 + gap if d > 0 else hx - gap - w
            if 0 <= x <= W - w:
                spots.append(float(x))
    return spots


def arrive_a_way_off(cls, scene, kind, frames, faces_left, behavior, gap):
    """One appearing gap (lo, hi) px from the hero, facing him (a Monty Mole coming up
    out of the ground, a Swooper hanging at the top); with no room for it either side,
    he steps over to one first."""
    hero = scene.hero
    if hero.state != "idle":
        scene.director.hold(kind)
        return None
    hx, w = hero.x, frames["walk"][0].w
    x0, x1 = scene.stage.ground
    spots = [x for x in spots_a_way_off(hx, w, *gap) if x0 <= x + w / 2 <= x1]  # (over the floor)
    if not spots:
        scene.director.step_aside(kind, W - 16 if hx + 8 > W / 2 else 0)
        return None
    scene.director.pending = None
    x = random.choice(spots)
    return cls(kind, frames, faces_left, x, 1 if hx > x else -1, behavior, tune=scene.tune)


class Enemy:
    """What every enemy shares (and the 1-up and the star). Its subclasses are the kinds."""

    # he's wading (Scene._keep_up), so his jumps are lower: things hop no higher than on a 32 px panel
    shallow = False
    # the water's surface, px over the ground line, on a floating level (SMB3 3-8): the scene keeps
    # it up to date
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
            "swims",
            False,
            "flag",
            "it swims: it only comes where all the scene is water (a seabed), and nothing else does there (a level group's pool is cut to fit)",
        ),
    )
    # Its settings (settings.py): each class adds its own; its theme entry can override any.
    SETTINGS = (
        Setting(
            "anim", Tune("WALK_FRAME"), "frames", "a step of its walk (or its flying, swimming...)"
        ),
    )
    # its states the hero stands and watches (hopping anything it throws along the ground)
    WATCHED = ()
    rolls_on = False  # stomped, it rolls on under him (a Grinder: he bounces off high)
    # it bounces clean over him (a Paratroopa): he doesn't duck or turn, just looks up
    hops_over = False
    star_hits = True  # with the star, he runs into it
    ducked_under = True  # passing low over him, he ducks under it
    passes_behind = False  # it goes by behind him, out of his way (a net Koopa behind the fence)
    # drawn before the stage, so its fence's mesh covers it (a net Koopa on the far side)
    behind_scenery = False
    wrench_speed = 0.0  # px/s of what it throws along the ground for him to hop (wrench_threat)
    naked = None  # a Koopa out of its shell (shells.Koopa)
    small = False  # a Rex squashed small (shells.Rex)
    upside = False  # a Galoomba on its back (shells.Galoomba)
    # a red Paratroopa hovering: [where it stops, height, time there] (fliers.Paratroopa)
    hover = None
    # the stretch of the panel with floor (the scene keeps it up to date)
    floor = (-math.inf, math.inf)
    dropping = False  # gone over the edge of the floor, falling (walkers.Walker.mind_the_edge)
    turns_in = math.inf  # s till it next changes how it's walking (a Bro pacing: bros.Bro)
    # the scene's about to want it gone (the minute change's quiet spell, or the hero leaving the
    # scene): one that would stay on goes
    wind_down = False
    # something he can land on and ride (a low Para-Beetle: passers.Beetle; a Mega Mole:
    # giants.MegaMole), not stomp
    rideable = False
    carries_off = False  # ...and always off the panel, to the next scene
    walked_over = False  # ...or he walks along it instead, and down off its far end

    def __init__(self, kind, frames, faces_left, x, direction, behavior="walk", tune=None):
        self.kind, self.frames, self.faces_left = kind, frames, faces_left
        self.tune = tune or tuning("SMW")  # its game's tuning (games.py)
        self.x, self.dir = float(x), direction
        self.state, self.timer, self.anim = "walk", 0.0, 0.0
        self.height = frames["walk"][0].h
        self.walked = 0.0
        self.depth = random.uniform(20, 48)  # how far it comes in before the hero goes for it
        self.lift = 0.0  # bottom edge, px above the ground line
        self.sync_at = None  # the minute change this one is timed to, if it is
        self.late = False  # ...and it's not where it should be by now (the scene says)
        # ...s till he takes off for it (the scene says; None: not walking at him)
        self.t_off = None
        self.popped = False
        self.hit = False  # stomped at least once (a Rex takes two)
        self.clock_after = False  # pop the clock once its puff of smoke clears
        self.lift0 = -(H - GROUND_Y) - self.height  # just below the panel
        self.flips = False  # stomped fish flip over as they fall
        # a walker that stays put (Rocky Wrench, once up)
        self.still = False
        # Rocky Wrench's thrown wrench: [x, direction, age]
        self.wrench = None
        self.spec = frames.get("_spec", {})  # the rest of its entry in the theme
        # thrown things in flight: [x, lift, dir, age]
        self.shots = []
        self.count = 0  # shots thrown so far
        # how tall the hero is (the scene keeps it up to date)
        self.hero_h = 20
        # where the hero is (the scene keeps it up to date)
        self.hero_x = None
        self.hero_dir = 1  # ...and which way he faces
        self.hero_lift = 0.0  # ...and how far off the ground he is
        # a Cheep-Cheep out of its bubble, flopping
        self.flop = False
        # a kicked Bob-omb: so it lands at the far end
        self.throw_vx = None
        self.speed = None  # px/s, if not its state's usual
        self.path_frame = None
        # px/s across as it falls away (hit by a star)
        self.fall_vx = 0.0
        # in water (the scene keeps it up to date)
        self.water = False
        # on ice (the scene keeps it up to date)
        self.slippery = False
        self.start()

    def start(self):
        """Its first state (once the shared attributes are set)."""

    # --- coming in -------------------------------------------------------------
    # The director picks a kind from the level's mix, then asks its class to bring one
    # in (`arrive`); before a minute change it asks the class of the kind it picked
    # to bring one in timed to land on the minute (`arrive_on_time`).

    @classmethod
    def available(cls, scene):
        """Whether one can come in this scene at all (a Grinder needs its line in view)."""
        return True

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """One coming in now: on from either side, but not right on top of the hero.
        Returns it, or None if it isn't coming yet (the class has told the scene why:
        `scene.director`'s `hold`, `step_aside` or `try_later`)."""
        hero = scene.hero
        left = random.random() < 0.5
        if left and hero.x < 20:
            left = False
        elif not left and hero.x > W - 36:
            left = True
        x0, x1 = scene.stage.ground
        # (on a wider panel, with a drop well inside it, nothing comes at him from over that)
        if (cls.ON_FOOT or WIDER) and (x0 > -math.inf) != (x1 < math.inf):
            # on foot, only from the side with floor (the other's a drop), and not on top of him
            left = x1 < math.inf
            if (hero.x < 20) if left else (hero.x > W - 36):
                # (on a belt, that bit further: it carries him back as he gets there)
                more = 8.0 if WIDER and scene.stage.belt else 0.0
                scene.director.step_aside(kind, 20.0 + more if left else W - 36.0 - more)
                return None
        scene.director.pending = None
        x, d = (-16, 1) if left else (W, -1)
        return cls(kind, frames, faces_left, x, d, behavior, tune=scene.tune)

    @classmethod
    def sync_rank(cls, behavior):
        """Whether it can be timed to land on the minute, and how much the scene would
        rather send it (0 first); None if it can't."""
        return None

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """One coming in timed for the hero to land on it `left` s from now: it, None
        if it's too soon to send it (ask again next frame), or SKIP if it can't be
        timed here (the clock catches up late instead)."""
        return SKIP

    def follow(self, path, seconds):
        """Pass by along a planned path (x, lift) = path(t) for `seconds`."""
        self.state, self.t, self.path, self.path_end = "path", 0.0, path, seconds
        self.x, self.lift = path(0.0)[:2]

    @property
    def gravity(self):
        """px/s/s down (a third as much in water, as in the game)."""
        return self.tune.WATER_GRAVITY if self.water else self.tune.GRAVITY

    def hop_time(self, height):
        """Seconds of a hop of its own `height` px up and back down."""
        return air_time(height, self.gravity)

    def fall(self, vy, dt):
        """vy after dt s more of falling (never faster than the game lets things fall)."""
        cap = self.tune.WATER_FALL_CAP if self.water else self.tune.FALL_CAP
        return max(vy - self.gravity * dt, -cap)

    @property
    def pace(self):
        """What its speeds across are multiplied by: 3/4 in water (SMW: anything in
        water that moves under gravity, so a walker or a shell, not a Bullet Bill)."""
        return self.tune.WATER_PACE if self.water else 1.0

    @property
    def v(self):
        if self.still:
            return 0.0
        if self.state == "fly" and self.speed:
            return self.speed * self.dir
        if self.state == "walk" and self.speed:
            return self.speed * self.pace * self.dir
        if self.state == "fly":
            return self.tune.BULLET_SPEED * self.dir
        return (
            {
                "walk": self.tune.ENEMY_SPEED,
                "rebuilt": self.tune.ENEMY_SPEED,
                "slide": self.tune.SHELL_SPEED,
                "item": self.tune.ITEM_SPEED,
            }.get(self.state, 0.0)
            * self.pace
            * self.dir
        )

    @property
    def step_time(self):
        """Seconds per step of its walk (or its flying, swimming...)."""
        return frames(self.setting("anim"))

    def setting(self, key):
        """One of its settings (settings.py): its theme entry's, or the default."""
        return value(type(self), self.spec, self.tune, key)

    @classmethod
    def setting_in(cls, frames, tune, key):
        """One of the settings of an enemy of this class with these frames (its theme
        entry under "_spec"), in this game: for one that isn't made yet."""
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
        """Whether any of what it draws is on the panel (for the checks): itself, or
        for one that's only the source of what it draws, those (Bowser's fireballs)."""
        return self.on_screen

    @property
    def noticed(self):
        """Whether the hero has seen it (and turns to it) as it passes by."""
        return True

    def response(self, hero):
        """What the hero does about it now: the name of one of his ways of dealing with
        things (Responses.<name>), or None for nothing (he wanders, waits or heads off)."""
        if self.dropping:
            return None  # over the edge: nothing to do about it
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
        return None

    @property
    def wrench_threat(self):
        """Something it threw along the ground that he hops over (a Rocky Wrench's wrench),
        as a box for dodge.first_hit (box(t): where it is t s from now); None if there's none."""
        return None

    @property
    def falling(self):
        """Whether things it drops are still coming down for him to look up at
        (Bowser's fireballs); None if it drops nothing."""
        return None

    # --- what the hero asks of it --------------------------------------------
    # it walks (with the star, the scene sends only these, for him to run into)
    ON_FOOT = False
    # it never comes in: it's there already as he walks on, or not at all (Director.start_stage)
    IN_PLACE = False
    LONG = False  # it takes a while to see off (a red Paratroopa's three stomps)

    @classmethod
    def takes(cls, spec, tune):
        """About how many s it's around for, where that's known before it comes: the
        scene sends nothing that would still be about when the quiet spell before the
        minute starts. LONG ones take 10."""
        return 10.0 if cls.LONG else 0.0

    @property
    def spin_jump(self):
        """Whether he spin-jumps onto it: "always" (off a Spiny's back), "maybe" (now
        and then: what it leaves is a puff of smoke), or None."""
        if self.spec.get("spiky"):
            return "always"
        return "maybe" if "puff" in self.frames else None

    def star_prey(self, current=True):
        """With the star, whether he'd run into it now (the enemy he's dealing with, or,
        not current, one he's done with that's walking off)."""
        if self.dropping:
            return False
        if current:
            return self.state in ("walk", "shell") and self.on_screen and self.star_hits
        return self.state == "walk" and self.on_screen

    @property
    def blast(self):
        """Where it'll hurt him when it goes off, (x0, x1) across the panel, while it's lit
        (a Bob-omb); None if it doesn't go off."""
        return None

    @property
    def star_touchable(self):
        """With the star, whether running into it now knocks it out (else he waits at its side)."""
        return True

    @property
    def steer_onto(self):
        """Whether he steers his jump to come down on it as it moves (a Bullet Bill, a
        shell kicked back at him)."""
        return self.state in ("fly", "slide")

    @property
    def rebound_on(self):
        """Whether, stomped, it's there to come straight back down on (a Rex, squashed)."""
        return False

    @property
    def heap(self):
        """Whether it's lying in a heap he bounced off, to land beside (a Dry Bones)."""
        return False

    @property
    def done(self):
        """Whether it's done with and walks off, harmless (a Dry Bones back up)."""
        return False

    @property
    def pops_low(self):
        """Whether the clock comes up out of it from under the hero's feet (a Cheep-Cheep
        that leapt into them, flipping over as it falls)."""
        return self.state == "fall" and self.flips

    def act(self, dt):
        """Its own doings each frame. A walker has none."""

    def update(self, dt):
        self.anim += dt
        self.x += self.v * dt
        if self.state in ("walk", "fly"):
            self.walked += abs(self.v) * dt
        self.act(dt)
        self.mind_the_edge()
        if self.dropping:
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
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
        if self.state == "thrown":  # a kicked Galoomba, arcing away
            self.x += (
                self.throw_vx
                if self.throw_vx is not None
                else self.dir * self.setting("throw_speed")
            ) * dt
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
                self.dir = p[3]  # it turns round on the way

    def mind_the_edge(self):
        """At the edge of the floor (walkers.Walker: over it, or back). Most don't walk."""

    def _throw(self):
        """Let fly one shot from its hand, towards the hero."""
        w = self.frames["walk"][0].w
        hand = self.x + (w if self.dir > 0 else 0)
        self.shots.append([hand, self.spec["shot"].get("lift", SHOT_LIFT), self.dir, 0.0])
        self.count += 1

    def _face_hero(self, band=0):
        """Turn to face him; with a band, not while he's within that many px of level
        with it (so it doesn't flip back and forth with him right over it)."""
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
        if self.state == "fly":  # gone once past the far side
            return self.x > W + 1 if self.dir > 0 else self.x < -self.frame.w - 1
        return self.x < -self.frame.w - 1 or self.x > W + 1

    def stomp(self):
        if self.spec.get("stomped") == "fall":
            # knocked out: over and down off the bottom (SMW: a Monty Mole, a Swooper; it just drops)
            self.state, self.vy, self.flips, self.still, self.speed = "fall", 0.0, True, False, None
            return
        if self.spec.get("spiky"):
            return  # it walks on regardless
        if self.state in ("leap", "fly"):
            self.state, self.vy = "fall", 0.0  # drops away (a fish flips over first)
        else:
            self._stomped()

    def _stomped(self):
        """What a stomp does to it (on foot): squashed flat. (A Koopa, a Galoomba, a Rex,
        a shell: shells.py.)"""
        self.state, self.timer = "squished", self.tune.SQUISH_TIME

    def stomped_by(self, hero):
        """Landed on by the hero: what it does (a stomp, or a spin jump's puff of smoke)
        and where he bounces to. Returns when the clock comes out of it: "now",
        "after" (once its smoke clears), or "walks_off" (now, and it walks on, done
        with: a Spiny)."""
        if self.spec.get("spiky"):
            hero.away = hero.behind(self)  # off its back and down behind it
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
        """Where the hero comes down after stomping it."""
        if self.state == "shell" and hero.away is None:
            # A Buzzy Beetle's shell, a flipped Galoomba: the game bounces him off at
            # 3 px a frame, as off anything; down just beside it, the side he came from.
            side = 1 if hero.ground_x > self.x else -1
            hero.away = self.x + self.frame.w + KICK_GAP if side > 0 else self.x - 16 - KICK_GAP
        elif self.state == "fall" and hero.away is None:
            # knocked away: the same bounce, straight up and down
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
        """Spin-jumped on: gone in a puff of smoke."""
        self.state, self.timer = "puff", 0.0

    def kick_reach(self, hero):
        """Whether he's near enough to kick it: within his kick's reach of its side (for a 16 px
        shell, KICK_REACH between their x's; a wider one, a knocked Mechakoopa, from its own edge,
        so he doesn't walk into it to get there)."""
        return edge_gap(hero.x, self.x, self.frame.w) <= KICK_REACH - 16

    def kicked_by(self, hero):
        """Kicked by the hero: away from him."""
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
        return walk[int(self.anim / self.step_time) % len(walk)]

    def _draw_path_extras(self, img):
        """Along a planned path: the ones following it, Z's, a trail of bubbles."""
        if self.state == "path" and self.spec.get("followers"):
            # the ones behind it, along the same path
            # (a Blooper's babies: their own frames, smaller, along its middle)
            seq = self.frames.get("kid") or self.frames["walk"]
            for k in range(1, self.spec["followers"] + 1):
                x, lift = self.path(max(self.t - k * self.spec["lag"], 0.0))[:2]
                f = seq[int((self.anim + k * 0.3) / self.step_time) % len(seq)]
                im = f.get((self.dir > 0) if self.faces_left else (self.dir < 0))
                img.paste(
                    im,
                    (int(x + (self.frames["walk"][0].w - f.w) / 2), round(GROUND_Y - lift - f.h)),
                    im,
                )
        if self.state == "path" and "zs" in self.frames and self.path_frame in (0, 1):
            # a Rip Van Fish asleep: its Z's, one after another, drifting up
            zs = self.frames["zs"]
            ph = (self.t / frames(32)) % len(zs)  # (SMW: each size for 32 frames)
            z = zs[int(ph)]
            # over its head
            zx = self.x + (self.frame.w - 6 if self.dir > 0 else -2) + (ph % 1) * 2 * self.dir
            img.paste(z.get(), (int(zx), round(self.top_y - z.h - 1 - (ph % 1) * 3)), z.get())
        if self.state == "path" and "trail" in self.frames:
            # bubbles streaming from its tail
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
        """Whether a shot of its at sx, slift px up, would hurt the hero at hx, hlift
        px up, hh tall (his drawn part, 2 px in from each side of his frame)."""
        f = self.frames[self.spec["shot"]["frames"]][0]
        return (
            sx - f.w / 2 < hx + 14
            and sx + f.w / 2 > hx + 2
            and slift < hlift + hh
            and slift + art_height(f) > hlift
        )

    def _draw_shot(self, img, sx, slift, sd, age):
        """One thing it threw, centered across on sx, its bottom slift px up: spinning."""
        spin = self.frames[self.spec["shot"]["frames"]]
        f = spin[int(age / SHOT_FRAME) % len(spin)]
        im = f.get(sd > 0)
        img.paste(im, (int(sx - f.w / 2), round(GROUND_Y - slift - f.h)), im)

    def draw(self, img):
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
        """What it draws in front of the hero, after him (its own body's drawn before him)."""

    def body(self):
        """Its body as drawn: (image, x, y), or None if none of it shows."""
        frame = self._body_frame()
        im = frame.get(self._flipped())
        if self.state == "fall" and self.flips:
            im = ImageOps.flip(im)
        im = self._shown(im)
        return None if im is None else (im, int(self.x) + self._body_dx(frame), round(self.top_y))

    def _body_dx(self, frame):
        """px right of x a frame's drawn: other widths (a heap of bones) stay centered
        under where its walk was."""
        return (self.frames["walk"][0].w - frame.w) // 2

    # States it can touch him in harmlessly: knocked out and falling away, squashed,
    # gone in a puff of smoke, blown up, thrown off (touch.py doesn't count them)
    HARMLESS = ("fall", "squished", "puff", "boom", "thrown")

    def touch_ok(self, hero):
        """Whether it touching him now is as it should be (it's harmless, or behind, or a 1-up he's
        taking: the scene collects it when it touches him)."""
        return (
            self.state in self.HARMLESS
            or self.state == "item"
            or self.done
            or self.passes_behind
            or self.behind_scenery
        )
