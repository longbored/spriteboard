"""Fliers: Bullet Bills, the Grinder and Fuzzy, Super Koopas, Swoopers, the hovering Paratroopa."""

import math
import random

from ...scene import H, W
from .. import dice
from ..common import HERO_W, frames, slowed
from ..planners import plan_overhead
from ..settings import PANEL, Frames, Setting, Tune
from ..tracks import LAST, LONGEST, Ride, spot_to_wait, way_past
from .base import SKIP, Enemy, over_floor, own_tune, step_to_a_spot
from .shells import Koopa

# s later than the minute a Bullet Bill aims to land (he times that jump himself)
BULLET_SYNC_LATE = 0.3


class Bullet(Enemy):
    """A Bullet Bill (or cannonball) straight across at ground height; he stomps or jumps it."""

    BEHAVIORS = ("bullet",)
    SETTINGS = (Setting("speed", Tune("BULLET_SPEED"), "px/s", "across"),)

    def start(self):
        self.speed = self.setting("speed")
        self.state = "fly"
        self.plan = dice.pick("plan", ("stomp", "over"))

    @classmethod
    def sync_rank(cls, behavior):
        return 4  # an airship: nothing on foot

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # It comes from the far side so he has time to turn, and he lands a little after the change.
        hx = scene.hero.x
        side = -1 if hx > W / 2 else 1
        dist = hx + 16 if side < 0 else W - hx
        if (
            left + BULLET_SYNC_LATE
            > dist / cls.setting_in(frames, own_tune(scene, frames), "speed")
            or scene.hero.state != "idle"
        ):
            return None
        x, d = (-16, 1) if side < 0 else (W, -1)
        e = cls(kind, frames, faces_left, x, d, "bullet", tune=own_tune(scene, frames))
        e.plan = "stomp"
        return e


class Grinder(Enemy):
    """A Grinder (SMW) rolling along its line guide: he spin-bounces off it or jumps over. On a
    track that climbs, drops or turns (tracks.py) how he gets by is settled before it sets off."""

    BEHAVIORS = ("grinder",)
    rolls_on = True
    ACROSS = 32  # px, about
    BOUNCES = True  # he can spin-jump off it
    way = None  # what he does about it on a track, in turn (tracks.way_past)
    met = False  # he's on his way to spin off it
    SETTINGS = (
        Setting(
            "speed",
            95.0,
            "px/s",
            "along its line",
            game=slowed(90),
            why="quick, so he can jump clean over it",
        ),
    )

    def start(self):
        self.state, self.speed = "fly", self.setting("speed")
        self.plan = dice.pick("plan", ("stomp", "over"))

    @classmethod
    def available(cls, scene):
        return scene.stage.grinder_lift() is not None or bool(scene.stage.rides(cls.ACROSS / 2))

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Starts well off the side, so he has time to see it and time his jump."""
        if scene.hero.state != "idle":
            scene.director.hold(kind)
            return None
        tracks = scene.stage.rides(cls.ACROSS / 2)
        if tracks and (scene.stage.grinder_lift() is None or random.random() < 0.5):
            return cls._on_track(scene, kind, frames, faces_left, tracks)
        scene.director.pending = None
        w = frames["walk"][0].w
        d = random.choice((1, -1))
        lead = cls.setting_in(frames, own_tune(scene, frames), "speed") * 0.8
        e = cls(
            kind,
            frames,
            faces_left,
            -w - lead if d > 0 else W + lead,
            d,
            "grinder",
            tune=own_tune(scene, frames),
        )
        e.lift = scene.stage.grinder_lift() + (32 - frames["walk"][0].h) / 2  # (its middle on it)
        return e

    @classmethod
    def _on_track(cls, scene, kind, frames, faces_left, tracks):
        """Along one of the scene's tracks that he can get by from where he is; else, once he's
        over at a place he could from; and if there's no such place, not at all."""
        hero, tune, size = scene.hero, own_tune(scene, frames), frames["walk"][0]
        speed = cls.setting_in(frames, tune, "speed")
        rides = [Ride(points, speed, size.w, size.h) for points in tracks]
        rides = [ride for ride in rides if ride.seconds <= LONGEST]
        random.shuffle(rides)
        bounce = cls.BOUNCES and (dice.pick("plan", ("stomp", "over")) == "stomp" or LAST)
        for ride in rides:
            way = way_past(hero, ride, bounce)
            if way is None:
                continue
            scene.director.pending = None
            e = cls(kind, frames, faces_left, 0, 1, "grinder", tune=tune)
            e.follow(ride.path, ride.seconds)
            e.dir = 1 if e.x + size.w / 2 < W / 2 else -1  # (till it's on its way: ride.path)
            e.way = way
            return e
        scene.director.pending = None
        for ride in rides:
            spot = spot_to_wait(hero, ride, bounce)
            if spot is not None:
                scene.director.step_aside(kind, spot)
                return None
        scene.director.try_later()
        return None

    def response(self, hero):
        return "past_track" if self.way is not None else super().response(hero)

    @property
    def steer_onto(self):
        return super().steer_onto or self.met

    def v_over(self, t):
        if self.state != "path":
            return super().v_over(t)
        return (self.path(self.t + t)[0] - self.x) / t

    def stomp(self):
        return

    def stomped_by(self, hero):
        hero.high_bounce = True
        self.met = False
        return "now"


class Fuzzy(Grinder):
    """A Fuzzy (SMW sprite 68): a Grinder he can't bounce off, so he jumps over it."""

    BEHAVIORS = ("fuzzy",)
    ACROSS = 16
    BOUNCES = False
    DIFFERS = (
        "It goes along its line at a Grinder's speed (the game's line-guide speed isn't known here).",
    )

    def start(self):
        super().start()
        self.plan = "over"


TAKE_OFF = 30  # px off him a running Super Koopa takes off at


LEVEL_ROOM = (
    24  # px of ground a Super Koopa flying in level with him needs between him and the edge
)


class SuperKoopa(Enemy):
    """A Super Koopa (SMW): flies in over his head (he ducks) or level with him (stomped, it
    drops away). With take-off frames it may run along the ground first (sprite 73): he stomps
    it, or it takes off short of him. One with a "prize" (a feather) is never stomped."""

    BEHAVIORS = ("superkoopa",)
    FRAMES = (
        Frames("fly", "flying (without them: its walk frames)", many=True),
        Frames("take_off", "taking off, after a run along the ground", many=True),
    )
    FLAGS = (
        Setting(
            "prize",
            False,
            "flag",
            "stomped, it'd leave him a power-up (SMW's flashing cape, a feather), which he doesn't "
            "take here: so he never stomps it, and it always passes over or takes off",
        ),
    )
    SETTINGS = (
        Setting("speed", slowed(90), "px/s", "flying in, over his head or level with him"),
        Setting("bob", 0, "px", "up and down as it flies over his head"),
        Setting("run", slowed(90), "px/s", "running along the ground before it takes off"),
        Setting(
            "runs",
            0.35,
            "",
            "the chance one with take-off frames comes running along the ground",
            game=PANEL,
        ),
        Setting("climb", 1.3, "", "px it climbs for each px across, taking off", game=PANEL),
    )
    DIFFERS = (
        "The flashing-caped one runs at most till it's level with him; in the game it runs "
        "48 frames, whatever's ahead.",
        "One with a prize always gets away: in the game, stomped, it drops a feather.",
    )
    WATCHED = ("run",)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        w, speed = frames["walk"][0].w, cls.setting_in(frames, own_tune(scene, frames), "speed")
        d = (
            1 if scene.stage.from_left(hero.x) else -1
        )  # from the floor, else the side away from him
        x0, x1 = scene.stage.ground
        left_edge = 0.0 if x0 == -math.inf else max(0.0, x0)
        right_edge = float(W) if x1 == math.inf else min(float(W), x1)
        room = hero.x - left_edge if d > 0 else right_edge - (hero.x + 16)  # ground to run on
        runs = cls.setting_in(frames, own_tune(scene, frames), "runs")
        prize = cls.setting_in(frames, own_tune(scene, frames), "prize")
        if "take_off" in frames and room >= TAKE_OFF + 12 and dice.chance("runs in", runs):
            e = cls(
                kind,
                frames,
                faces_left,
                -float(w) if d > 0 else float(W),
                d,
                "superkoopa",
                tune=own_tune(scene, frames),
            )
            e.speed = cls.setting_in(frames, own_tune(scene, frames), "run")
            e.flips = True
            if prize or dice.chance("takes off before him", 0.5):
                e.state = "run"  # takes off before it reaches him
            return e
        if prize or dice.chance("over his head", 0.5):
            plan = plan_overhead(
                hero.x,
                frames["walk"][0].h,
                w,
                hero.low,
                speed,
                cls.setting_in(frames, own_tune(scene, frames), "bob"),
            )
            if plan:
                path, seconds, d = plan
                e = cls(kind, frames, faces_left, 0, d, "superkoopa", tune=own_tune(scene, frames))
                e.follow(path, seconds)
                return e
        if prize:
            scene.director.try_later()
            return None
        # level with him, slow enough for him to hop up and come down on it; from a side with room
        # to see it coming
        sides = [
            side
            for side in (1, -1)
            if (hero.x - left_edge if side > 0 else right_edge - (hero.x + 16)) >= LEVEL_ROOM
        ]
        d = random.choice(sides or [d])
        e = cls(
            kind,
            frames,
            faces_left,
            -float(w) if d > 0 else float(W),
            d,
            "superkoopa",
            tune=own_tune(scene, frames),
        )
        e.speed, e.lift, e.flips = speed, 3.0, True
        return e

    @property
    def running(self):
        return self.lift == 0 and self.state in ("walk", "run")

    @property
    def v(self):
        if self.state == "run":
            return self.dir * self.speed
        return super().v

    def act(self, dt):
        if self.state == "run" and self.hero_x is not None:
            w = self.frames["walk"][0].w
            gap = (self.hero_x - (self.x + w)) if self.dir > 0 else (self.x - (self.hero_x + 16))
            if gap < TAKE_OFF:
                self._take_off()

    def _take_off(self):
        x0, d, speed, climb = self.x, self.dir, self.speed, self.setting("climb")
        top = H + 4  # off the top of the panel

        def path(t):
            across = speed * t
            return x0 + d * across, min(climb * across, top), None

        self.follow(path, top / (climb * speed))
        self.rising = True

    def response(self, hero):
        if self.state == "path" and getattr(self, "rising", False):
            return "watch_it"
        return super().response(hero)

    @property
    def frame(self):
        if self.state in ("squished", "puff", "boom"):
            return super().frame
        n = int(self.anim / self.step_time)
        if self.running:
            walk = self.frames["walk"]
            return walk[n % len(walk)]
        if getattr(self, "rising", False) and "take_off" in self.frames:
            seq = self.frames["take_off"]
            return seq[n % len(seq)]
        fly = self.frames.get("fly") or self.frames["walk"]
        if self.path_frame is not None:
            return fly[self.path_frame % len(fly)]
        return fly[n % len(fly)]

    def stomp(self):
        # SMW: it just drops
        self.state, self.vy, self.flips, self.still = "fall", 0.0, True, False


class Swooper(Enemy):
    """A Swooper (SMW): dives in from out of view overhead, levels out low, then flies on like a
    Bullet Bill."""

    BEHAVIORS = ("swoop",)
    WATCHED = ("swoop",)
    SETTINGS = (
        Setting("gap", (10, 24), "px", "from him it levels out", game=PANEL),
        Setting("swoop_time", frames(128), "s", "its dive"),
        Setting("drop", 132, "px", "down its dive brings it"),
        Setting("speed", slowed(60), "px/s", "across, once it's levelled out"),
        Setting("low", 1.0, "px", "over the ground it flies on at", game=PANEL),
        Setting("anim", 4, "frames", "a flap of its wings"),
    )
    DIFFERS = (
        "It's already diving as it comes into view: where it hangs in the game, waiting for him, "
        "is far over the top of the panel.",
    )

    def start(self):
        self.state, self.t = "swoop", 0.0
        self.lift = self.setting("low") + self.setting("drop")

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        near, far = cls.setting_in(frames, own_tune(scene, frames), "gap")
        w = frames["walk"][0].w
        room = {1: hero.x - w, -1: W - hero.x - HERO_W - w}  # {way it's going: px beside him}
        way = random.choice([d for d, r in room.items() if r >= near - w / 2] or [1])
        gap = random.uniform(near, max(near, min(far, room[way])))
        level = hero.x - gap - w if way > 0 else hero.x + HERO_W + gap
        # (up to its speed in the first half of its dive)
        across = cls.setting_in(frames, own_tune(scene, frames), "speed") * 0.75
        x = level - way * across * cls.setting_in(frames, own_tune(scene, frames), "swoop_time")
        return cls(kind, frames, faces_left, x, way, behavior, tune=own_tune(scene, frames))

    def act(self, dt):
        if self.state == "swoop":
            self.t += dt
            f = min(self.t / self.setting("swoop_time"), 1.0)
            # its fall slows to nothing while it speeds up across, to full in the first half
            self.lift = self.setting("low") + self.setting("drop") * (1 - f) ** 2
            self.x += self.dir * self.setting("speed") * min(f / 0.5, 1.0) * dt
            if f >= 1:
                self.state, self.speed = "fly", self.setting("speed")
                self.plan = dice.pick("plan", ("stomp", "over"))

    @property
    def gone(self):
        return self.state != "swoop" and super().gone

    @property
    def frame(self):
        if self.state in ("swoop", "fly"):
            walk = self.frames["walk"]
            return walk[int(self.anim / self.step_time) % len(walk)]
        return super().frame


class Paratroopa(Koopa):
    """A red Paratroopa (SMW): flies in low and hovers short of the hero. Three stomps: wings
    off (a red Koopa), out of its shell, the shell kicked."""

    BEHAVIORS = ("hover",)
    FLAGS = (
        Setting("wingless", None, "enemy", "what it is once a stomp takes its wings (a red Koopa)"),
    )
    LONG = True
    wingless = None  # (frames, faces_left) of it without its wings
    spin_jump = None
    SETTINGS = (
        Setting(
            "fly_speed",
            slowed(60),
            "px/s",
            "flying in (the game: up to this, slowing and speeding as it turns)",
        ),
        Setting(
            "hover_time",
            6.0,
            "s",
            "it hovers before flying off again, if he doesn't come for it",
            game=PANEL,
        ),
    )

    @staticmethod
    def hover_plan(scene, frames, hx=None):
        """(direction, stop): where it comes in from and hovers, as far short of him as he takes
        off from; None if neither side has room. hx: a stand to plan from, else where he is."""
        hero = scene.hero
        hx = hero.x if hx is None else hx
        w = frames["walk"][0].w
        gap = hero.takeoff_gap(frames["walk"][0].h + 5, w, 0.0)  # it hovers 3-5 px up
        sides = [(d, hx - gap - w if d > 0 else hx + 16 + gap) for d in (1, -1)]
        here = hero.stretch_at(hx + 8)
        sides = [
            (d, stop)
            for d, stop in sides
            if 0 <= stop <= W - w
            and over_floor(scene, stop, w)
            and (here is None or hero.stretch_at(stop + w / 2) == here)
        ]
        return random.choice(sides) if sides else None

    @classmethod
    def flying_in(cls, scene, kind, frames, faces_left, d, stop):
        w = frames["walk"][0].w
        e = cls(
            kind,
            frames,
            faces_left,
            -float(w) if d > 0 else float(W),
            d,
            "hover",
            tune=own_tune(scene, frames),
        )
        e.state, e.speed = "walk", cls.setting_in(frames, own_tune(scene, frames), "fly_speed")
        e.hover = [stop, random.uniform(3, 5), 0.0]
        e.lift = e.hover[1]
        wf, wl, _ = scene.director.frames_of(frames["_spec"]["wingless"])
        e.wingless = (wf, wl)
        return e

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        plan = cls.hover_plan(scene, frames)
        if plan is None:  # step to a stand where a hover fits over the floor
            step_to_a_spot(scene, kind, lambda x: cls.hover_plan(scene, frames, x) is not None)
            return None
        return cls.flying_in(scene, kind, frames, faces_left, *plan)

    @classmethod
    def sync_rank(cls, behavior):
        return 1

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # There in time for him to come down on it on the minute (that first stomp, taking its
        # wings, turns the clock).
        hero = scene.hero
        if hero.state != "idle":
            return None
        plan = cls.hover_plan(scene, frames)
        if plan is None:
            if not step_to_a_spot(
                scene,
                kind,
                lambda x: cls.hover_plan(scene, frames, x) is not None,
                on_time=True,
            ):
                return SKIP
            return None
        d, stop = plan
        x0 = -float(frames["walk"][0].w) if d > 0 else float(W)
        if (
            left
            > abs(stop - x0) / cls.setting_in(frames, own_tune(scene, frames), "fly_speed") + 1.5
        ):
            return None
        return cls.flying_in(scene, kind, frames, faces_left, d, stop)

    def act(self, dt):
        if self.hover and self.state == "walk":
            stop, base, _held = self.hover
            if not self.still and (self.x - stop) * self.dir >= 0:
                self.x, self.still = stop, True
                self.walked = 999.0  # and he comes for it
            if self.still:
                self.hover[2] += dt
                # not jumped on: off it flies again
                if self.hover[2] > self.setting("hover_time") and not self.sync_at:
                    self.still, self.dir, self.hover = False, -self.dir, None
            if self.hover:
                self.lift = base + math.sin(self.anim * 3) * (0.5 if self.still else 1.5)

    def stomp(self):
        if self.wingless:
            self.lose_wings()
            return
        super().stomp()

    def stomped_by(self, hero):
        if not self.wingless:
            return super().stomped_by(hero)
        # he bounces back the way he came
        self.lose_wings()
        hero.rebound = False
        side = 1 if hero.ground_x > self.x else -1
        self.dir = side
        # lands just far enough off to take off again for it as it comes at him
        gap = hero.takeoff_gap(self.height, self.frame.w, self.tune.ENEMY_SPEED) + 2
        hero.away = self.x + self.frame.w + gap if side > 0 else self.x - 16 - gap
        return "now"

    def lose_wings(self):
        """Drops to the ground as a red Koopa and walks on at him."""
        frames, faces_left = self.wingless
        self.frames, self.faces_left, self.wingless, self.hover = frames, faces_left, None, None
        self.speed, self.still, self.lift = None, False, 0.0
        self.height = frames["walk"][0].h
        self.walked = 999.0
        self.always_kick = True
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1
