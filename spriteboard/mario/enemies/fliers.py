"""Things that fly at the hero to be stomped or jumped over: Bullet Bills, the
Grinder, Super Koopas, Swoopers, and the red Paratroopa that hovers short of him."""

import math
import random

from ...scene import GROUND_Y, H, W
from ..common import frames, slowed
from ..planners import plan_overhead
from ..settings import PANEL, Frames, Setting, Tune
from .base import Enemy, arrive_a_way_off
from .shells import Koopa

# s later than the minute a Bullet Bill aims to land (he times that jump himself)
BULLET_SYNC_LATE = 0.3


class Bullet(Enemy):
    """A Bullet Bill (or cannonball): straight across at ground height; the hero
    stomps it or jumps clean over it (`plan`)."""

    BEHAVIORS = ("bullet",)
    SETTINGS = (Setting("speed", Tune("BULLET_SPEED"), "px/s", "across"),)

    def start(self):
        self.speed = self.setting("speed")
        self.state = "fly"
        self.plan = random.choice(("stomp", "over"))  # what the hero will do about it

    @classmethod
    def sync_rank(cls, behavior):
        return 4  # (an airship: nothing on foot)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # The hero stomps it as it reaches him: it comes from the far side so
        # he has time to turn, and lands a little after the change.
        hx = scene.hero.x
        side = -1 if hx > W / 2 else 1
        dist = hx + 16 if side < 0 else W - hx
        if (
            left + BULLET_SYNC_LATE > dist / cls.setting_in(frames, scene.tune, "speed")
            or scene.hero.state != "idle"
        ):
            return None
        x, d = (-16, 1) if side < 0 else (W, -1)
        e = cls(kind, frames, faces_left, x, d, "bullet", tune=scene.tune)
        e.plan = "stomp"
        return e


class Grinder(Enemy):
    """A Grinder (SMW) rolling along its line guide: the hero spin-bounces off it or
    jumps clean over; a stomp doesn't stop it."""

    BEHAVIORS = ("grinder",)
    rolls_on = True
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
        self.plan = random.choice(("stomp", "over"))  # spin-bounce off it, or jump clean over

    @classmethod
    def available(cls, scene):
        return scene.stage.grinder_lift() is not None  # its line is in this scene

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Along its line, in from a side (starting well off the side, so he has time to
        see it coming and time his jump)."""
        if scene.hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        w = frames["walk"][0].w
        d = random.choice((1, -1))
        lead = cls.setting_in(frames, scene.tune, "speed") * 0.8
        e = cls(
            kind,
            frames,
            faces_left,
            -w - lead if d > 0 else W + lead,
            d,
            "grinder",
            tune=scene.tune,
        )
        e.lift = scene.stage.grinder_lift()
        return e

    def stomp(self):
        return  # it rolls on regardless

    def stomped_by(self, hero):
        hero.high_bounce = True  # it rolls on under him
        return "now"


class Fuzzy(Grinder):
    """A Fuzzy (SMW, sprite 68) running along a line guide, as a Grinder does; it can't be
    bounced off, even spinning (it's no good to jump on), so he jumps clean over it."""

    BEHAVIORS = ("fuzzy",)
    DIFFERS = (
        "It goes along its line at a Grinder's speed (the game's line-guide speed isn't known here).",
    )

    def start(self):
        super().start()
        self.plan = "over"


TAKE_OFF = 30  # px off him a running Super Koopa takes off at, to clear his head


class SuperKoopa(Enemy):
    """A Super Koopa (SMW) flying in, over his head (he ducks) or level with him
    (stomped: it drops away). One with take-off frames may come running along the
    ground first (SMW's flashing-caped one, sprite 73): he stomps it as it runs, or it
    takes off before it reaches him and climbs away over his head. Stomped, one with a
    "feather" frame lets go of a feather that sways down."""

    BEHAVIORS = ("superkoopa",)
    FRAMES = (
        Frames("fly", "flying (without them: its walk frames)", many=True),
        Frames("take_off", "taking off, after a run along the ground", many=True),
        Frames("feather", "the feather it lets go of when stomped, swaying down", many=None),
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
    )
    WATCHED = ("run",)

    def start(self):
        self.feather = None  # [x, lift, s since it let go]

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        w, speed = frames["walk"][0].w, cls.setting_in(frames, scene.tune, "speed")
        d = 1 if hero.x > W / 2 else -1  # (running in: from the side away from him)
        room = hero.x if d > 0 else W - (hero.x + 16)  # ...with this much ground to run on
        runs = cls.setting_in(frames, scene.tune, "runs")
        if "take_off" in frames and room >= TAKE_OFF + 12 and random.random() < runs:
            e = cls(
                kind,
                frames,
                faces_left,
                -float(w) if d > 0 else float(W),
                d,
                "superkoopa",
                tune=scene.tune,
            )
            e.speed = cls.setting_in(frames, scene.tune, "run")
            e.flips = True
            if random.random() < 0.5:
                e.state = "run"  # ...to take off before it reaches him
            return e
        if random.random() < 0.5:
            plan = plan_overhead(
                hero.x,
                frames["walk"][0].h,
                w,
                hero.low,
                speed,
                cls.setting_in(frames, scene.tune, "bob"),
            )
            if plan:
                path, seconds, d = plan
                e = cls(kind, frames, faces_left, 0, d, "superkoopa", tune=scene.tune)
                e.follow(path, seconds)
                return e
        # level with him, gliding in slowly enough for him to hop up and come down on it
        d = random.choice((1, -1))
        e = cls(
            kind,
            frames,
            faces_left,
            -float(w) if d > 0 else float(W),
            d,
            "superkoopa",
            tune=scene.tune,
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
        if self.feather is not None:
            self.feather[2] += dt

    def _take_off(self):
        x0, d, speed, climb = self.x, self.dir, self.speed, self.setting("climb")
        top = H + 4  # (off the top of the panel)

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
        # (SMW: it just drops)
        self.state, self.vy, self.flips, self.still = "fall", 0.0, True, False
        if "feather" in self.frames:
            self.feather = [self.x + (self.frame.w - 16) / 2, self.lift + self.frame.h, 0.0]

    # --- the feather it lets go of (SMW: the flashing-caped one's) --------------------
    def _feather_at(self):
        x, lift, t = self.feather
        return x + 10 * math.sin(t * 2.6), lift - 14 * t, math.cos(t * 2.6) > 0

    def _draw_front(self, img):
        super()._draw_front(img)
        if self.feather is None:
            return
        f = self.frames["feather"]
        f = f[int(self.feather[2] / 0.25) % len(f)] if isinstance(f, list) else f
        x, lift, right = self._feather_at()
        im = f.get(right)
        img.paste(im, (round(x), round(GROUND_Y - lift - f.h)), im)

    @property
    def gone(self):
        if self.feather is not None and self._feather_at()[1] > -16:
            return False
        return super().gone


class Swooper(Enemy):
    """A Swooper (SMW) hangs at the top, dives at the hero levelling out low, then
    flies on at him like a Bullet Bill."""

    BEHAVIORS = ("swoop",)
    FRAMES = (Frames("hang", "hanging at the top, before it dives", need=True, many=False),)
    WATCHED = ("hang", "swoop")
    # It hangs at the top, dives at the hero levelling out low (its fall slowing to
    # nothing while it picks up speed across), then flies on at him like a Bullet Bill:
    # stomped, or jumped clean over.
    SETTINGS = (
        Setting("gap", (24, 40), "px", "from him it hangs", game=PANEL),
        Setting("hang", (0.8, 1.8), "s", "it hangs at the top first", game=PANEL),
        Setting("swoop_time", frames(128), "s", "its dive"),
        Setting("speed", slowed(60), "px/s", "across, once it's levelled out"),
        Setting("low", 1.0, "px", "over the ground it flies on at", game=PANEL),
        Setting("anim", 4, "frames", "a flap of its wings"),
    )

    def start(self):
        self.state, self.timer = "hang", random.uniform(*self.setting("hang"))

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Hanging from the top a way off from him."""
        e = arrive_a_way_off(
            cls,
            scene,
            kind,
            frames,
            faces_left,
            behavior,
            cls.setting_in(frames, scene.tune, "gap"),
        )
        if e:
            e.lift = float(GROUND_Y - frames["hang"].h)
        return e

    def act(self, dt):
        if self.state == "hang":
            self.timer -= dt
            if self.timer <= 0:
                self.state, self.t, self.lift0 = "swoop", 0.0, self.lift
        elif self.state == "swoop":
            self.t += dt
            f = min(self.t / self.setting("swoop_time"), 1.0)
            # its fall slowing to nothing, while it speeds up across to full in the first half
            low = self.setting("low")
            self.lift = low + (self.lift0 - low) * (1 - f) ** 2
            self.x += self.dir * self.setting("speed") * min(f / 0.5, 1.0) * dt
            if f >= 1:
                self.state, self.speed = "fly", self.setting("speed")
                self.plan = random.choice(("stomp", "over"))

    @property
    def frame(self):
        if self.state in ("hang", "swoop", "fly"):
            if self.state == "hang":
                return self.frames["hang"]
            walk = self.frames["walk"]
            return walk[int(self.anim / self.step_time) % len(walk)]
        return super().frame


class Paratroopa(Koopa):
    """A red Paratroopa (SMW): flies in low and hovers short of the hero. Three stomps:
    its wings off (a red Koopa, walking at him), out of its shell, the shell kicked
    after it."""

    BEHAVIORS = ("hover",)
    FLAGS = (
        Setting("wingless", None, "enemy", "what it is once a stomp takes its wings (a red Koopa)"),
    )
    LONG = True
    wingless = None  # (frames, faces_left) of it without its wings, while it has them
    spin_jump = None
    # Three stomps (wings off, out of its shell, the shell kicked after it), or the star.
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
    def hover_plan(hero, frames):
        """Where it comes in from and hovers: (direction, stop) with all of it in view,
        as far short of him as he takes off from to come down on it; None if neither
        side has room."""
        hx, w = hero.x, frames["walk"][0].w
        gap = hero.takeoff_gap(frames["walk"][0].h + 5, w, 0.0)  # (it hovers 3-5 px up)
        sides = [(d, hx - gap - w if d > 0 else hx + 16 + gap) for d in (1, -1)]
        sides = [(d, stop) for d, stop in sides if 0 <= stop <= W - w]
        return random.choice(sides) if sides else None

    @classmethod
    def flying_in(cls, scene, kind, frames, faces_left, d, stop):
        """One flying in from the d side to hover at stop."""
        w = frames["walk"][0].w
        e = cls(
            kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "hover", tune=scene.tune
        )
        e.state, e.speed = "walk", cls.setting_in(frames, scene.tune, "fly_speed")
        e.hover = [stop, random.uniform(3, 5), 0.0]
        e.lift = e.hover[1]
        wf, wl, _ = scene.director.frames_of(frames["_spec"]["wingless"])
        e.wingless = (wf, wl)
        return e

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """In low from the side with room, to hover SAFE_GAP short of him."""
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        plan = cls.hover_plan(hero, frames)
        if plan is None:  # step over towards a side first
            scene.director.step_aside(kind, 38.0 if hero.x + 8 > W / 2 else 10.0)
            return None
        return cls.flying_in(scene, kind, frames, faces_left, *plan)

    @classmethod
    def sync_rank(cls, behavior):
        return 1

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # Flying in to hover short of him, there in time for him to come down on it on
        # the minute (that first stomp, taking its wings, turns the clock).
        hero = scene.hero
        if hero.state != "idle":
            return None
        plan = cls.hover_plan(hero, frames)
        if plan is None:
            hero.step_to(38.0 if hero.x + 8 > W / 2 else 10.0)
            return None
        d, stop = plan
        x0 = -float(frames["walk"][0].w) if d > 0 else float(W)
        if left > abs(stop - x0) / cls.setting_in(frames, scene.tune, "fly_speed") + 1.5:
            return None
        return cls.flying_in(scene, kind, frames, faces_left, d, stop)

    def act(self, dt):
        if self.hover and self.state == "walk":
            stop, base, _held = self.hover
            if not self.still and (self.x - stop) * self.dir >= 0:
                # there: it hovers, bobbing, short of him
                self.x, self.still = stop, True
                self.walked = 999.0  # (and he comes for it)
            if self.still:
                self.hover[2] += dt
                # (not jumped on: off it flies again)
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
        # its wings off, it drops and walks on at him: he bounces back the way he came
        self.lose_wings()
        hero.rebound = False
        side = 1 if hero.ground_x > self.x else -1
        self.dir = side
        # (down just far enough off to take off again for it as it comes at him)
        gap = hero.takeoff_gap(self.height, self.frame.w, self.tune.ENEMY_SPEED) + 2
        hero.away = self.x + self.frame.w + gap if side > 0 else self.x - 16 - gap
        return "now"

    def lose_wings(self):
        """Its wings gone, it drops to the ground a red Koopa, and walks on at him (the
        next stomp knocks it out of its shell, which he kicks after it)."""
        frames, faces_left = self.wingless
        self.frames, self.faces_left, self.wingless, self.hover = frames, faces_left, None, None
        self.speed, self.still, self.lift = None, False, 0.0
        self.height = frames["walk"][0].h
        self.walked = 999.0
        self.always_kick = True
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1
