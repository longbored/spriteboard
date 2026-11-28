"""Things that fly at the hero to be stomped or jumped over: Bullet Bills, the
Grinder, Super Koopas, Swoopers, and the red Paratroopa that hovers short of him."""
import math
import random

from ...scene import GROUND_Y, W
from ..common import slowed
from ..planners import plan_overhead
from .shells import Koopa
from .base import Enemy, arrive_a_way_off

# A Swooper (SMW) hangs at the top, dives at the hero levelling out low (the game: its
# fall slows to nothing in 128 frames while it picks up 60 px/s across), then flies on
# at him like a Bullet Bill: stomped, or jumped clean over.
SWOOP_HANG = (0.8, 1.8)  # s it hangs first
SWOOP_TIME = 0.9      # s of the dive
SWOOP_LIFT = 1.0      # px over the ground it flies on at
SWOOP_SPEED = slowed(60)  # 14
SWOOP_FLAP = 0.067    # s a wing frame (SMW: every 4 frames)
GRINDER_SPEED = 95.0  # px/s along its line (SMW: 1.5 px a frame, 21 slowed: here quick enough to jump clean over)
SUPER_SPEED = slowed(90)  # 21: a Super Koopa flying in, level with him or over his head (SMW: 1.5 px a frame)
# A red Paratroopa (SMW) flies in low and hovers short of the hero: three stomps
# (wings off, out of its shell, the shell kicked after it), or the star.
PARA_SPEED = slowed(60)   # 14 (SMW: up to 60, slowing and speeding as it turns)
PARA_HOVER = 6.0      # s it hovers before flying off again, if he doesn't come for it
BULLET_SYNC_LATE = 0.3  # s later than the minute a Bullet Bill aims to land (he times that jump himself)


class Bullet(Enemy):
    """A Bullet Bill (or cannonball): straight across at ground height; the hero
    stomps it or jumps clean over it (`plan`)."""
    BEHAVIOURS = ("bullet",)

    def start(self):
        if "speed" in self.spec:
            self.speed = self.spec["speed"]
        self.state = "fly"
        self.plan = random.choice(("stomp", "over"))      # what the hero will do about it

    @classmethod
    def sync_rank(cls, behaviour):
        return 4                                  # (an airship: nothing on foot)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        # The hero stomps it as it reaches him: it comes from the far side so
        # he has time to turn, and lands a little after the change.
        hx = scene.hero.x
        side = -1 if hx > W / 2 else 1
        dist = hx + 16 if side < 0 else W - hx
        if left + BULLET_SYNC_LATE > dist / scene.tune.BULLET_SPEED or scene.hero.state != "idle":
            return None
        x, d = (-16, 1) if side < 0 else (W, -1)
        e = cls(kind, frames, faces_left, x, d, "bullet", tune=scene.tune)
        e.plan = "stomp"
        return e


class Grinder(Enemy):
    """A Grinder (SMW) rolling along its line guide: the hero spin-bounces off it or
    jumps clean over; a stomp doesn't stop it."""
    BEHAVIOURS = ("grinder",)
    rolls_on = True

    def start(self):
        self.state, self.speed = "fly", GRINDER_SPEED
        self.plan = random.choice(("stomp", "over"))      # spin-bounce off it, or jump clean over

    @classmethod
    def available(cls, scene):
        return scene._grinder_lift() is not None          # its line is in this scene

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Along its line, in from a side (starting well off the side, so he has time to
        see it coming and time his jump)."""
        if scene.hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        w = frames["walk"][0].w
        d = random.choice((1, -1))
        lead = GRINDER_SPEED * 0.8
        e = cls(kind, frames, faces_left, -w - lead if d > 0 else W + lead, d, "grinder", tune=scene.tune)
        e.lift = scene._grinder_lift()
        return e

    def stomp(self):
        return                                   # it rolls on regardless

    def stomped_by(self, hero):
        hero.high_bounce = True                  # it rolls on under him
        return "now"


class SuperKoopa(Enemy):
    """A Super Koopa (SMW) flying in, over his head (he ducks) or level with him
    (stomped: it drops away)."""
    BEHAVIOURS = ("superkoopa",)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        sp, w = frames["_spec"], frames["walk"][0].w
        if random.random() < 0.5:
            plan = plan_overhead(hero.x, frames["walk"][0].h, w, hero.low, sp.get("speed", SUPER_SPEED), sp.get("bob", 0))
            if plan:
                path, seconds, d = plan
                e = cls(kind, frames, faces_left, 0, d, "superkoopa", tune=scene.tune)
                e.follow(path, seconds)
                return e
        # level with him, gliding in slowly enough for him to hop up and come down on it
        d = random.choice((1, -1))
        e = cls(kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "superkoopa", tune=scene.tune)
        e.speed, e.lift, e.flips = sp.get("speed", SUPER_SPEED), 3.0, True
        return e

    def stomp(self):
        self.state, self.vy, self.flips, self.still = "fall", 0.0, True, False     # (SMW: it just drops)


class Swooper(Enemy):
    """A Swooper (SMW) hangs at the top, dives at the hero levelling out low, then
    flies on at him like a Bullet Bill."""
    BEHAVIOURS = ("swoop",)
    WATCHED = ("hang", "swoop")

    def start(self):
        self.state, self.timer = "hang", random.uniform(*SWOOP_HANG)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Hanging from the top a way off from him."""
        e = arrive_a_way_off(cls, scene, kind, frames, faces_left, behaviour, (24, 40))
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
            f = min(self.t / SWOOP_TIME, 1.0)
            # its fall slowing to nothing, while it speeds up across to full in the first half
            self.lift = SWOOP_LIFT + (self.lift0 - SWOOP_LIFT) * (1 - f) ** 2
            self.x += self.dir * SWOOP_SPEED * min(f / 0.5, 1.0) * dt
            if f >= 1:
                self.state, self.speed = "fly", SWOOP_SPEED
                self.plan = random.choice(("stomp", "over"))

    @property
    def frame(self):
        if self.state in ("hang", "swoop", "fly"):
            if self.state == "hang":
                return self.frames["hang"]
            walk = self.frames["walk"]
            return walk[int(self.anim / SWOOP_FLAP) % len(walk)]
        return super().frame


class Paratroopa(Koopa):
    """A red Paratroopa (SMW): flies in low and hovers short of the hero. Three stomps:
    its wings off (a red Koopa, walking at him), out of its shell, the shell kicked
    after it."""
    BEHAVIOURS = ("hover",)
    LONG = True
    wingless = None       # (frames, faces_left) of it without its wings, while it has them
    spin_jump = None

    @staticmethod
    def hover_plan(hero, frames):
        """Where it comes in from and hovers: (direction, stop) with all of it in view,
        as far short of him as he takes off from to come down on it; None if neither
        side has room."""
        hx, w = hero.x, frames["walk"][0].w
        gap = hero.takeoff_gap(frames["walk"][0].h + 5, w, 0.0)    # (it hovers 3-5 px up)
        sides = [(d, hx - gap - w if d > 0 else hx + 16 + gap) for d in (1, -1)]
        sides = [(d, stop) for d, stop in sides if 0 <= stop <= W - w]
        return random.choice(sides) if sides else None

    @classmethod
    def flying_in(cls, scene, kind, frames, faces_left, d, stop):
        """One flying in from the d side to hover at stop."""
        w = frames["walk"][0].w
        e = cls(kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "hover", tune=scene.tune)
        e.state, e.speed = "walk", PARA_SPEED
        e.hover = [stop, random.uniform(3, 5), 0.0]
        e.lift = e.hover[1]
        wf, _, wl, _ = scene.enemy_kinds[frames["_spec"]["wingless"]]
        e.wingless = (wf, wl)
        return e

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """In low from the side with room, to hover SAFE_GAP short of him."""
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        plan = cls.hover_plan(hero, frames)
        if plan is None:                             # step over towards a side first
            scene.step_aside(kind, 38.0 if hero.x + 8 > W / 2 else 10.0)
            return None
        return cls.flying_in(scene, kind, frames, faces_left, *plan)

    @classmethod
    def sync_rank(cls, behaviour):
        return 1

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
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
        if left > abs(stop - x0) / PARA_SPEED + 1.5:
            return None
        return cls.flying_in(scene, kind, frames, faces_left, d, stop)

    def act(self, dt):
        if self.hover and self.state == "walk":
            stop, base, held = self.hover
            if not self.still and (self.x - stop) * self.dir >= 0:
                self.x, self.still = stop, True               # there: it hovers, bobbing, short of him
                self.walked = 999.0                           # (and he comes for it)
            if self.still:
                self.hover[2] += dt
                if self.hover[2] > PARA_HOVER and not self.sync_at:   # (not jumped on: off it flies again)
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
