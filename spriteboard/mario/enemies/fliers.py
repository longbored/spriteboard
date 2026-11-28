"""Things that fly at the hero to be stomped or jumped over: Bullet Bills, the
Grinder, Super Koopas, Swoopers, and the red Paratroopa that hovers short of him."""
import math
import random

from ..common import *  # noqa: F401,F403
from .base import Enemy


class Bullet(Enemy):
    """A Bullet Bill (or cannonball): straight across at ground height; the hero
    stomps it or jumps clean over it (`plan`)."""
    BEHAVIOURS = ("bullet",)

    def start(self):
        if "speed" in self.spec:
            self.speed = self.spec["speed"]
        self.state = "fly"
        self.plan = random.choice(("stomp", "over"))      # what the hero will do about it


class Grinder(Enemy):
    """A Grinder (SMW) rolling along its line guide: the hero spin-bounces off it or
    jumps clean over; a stomp doesn't stop it."""
    BEHAVIOURS = ("grinder",)

    def start(self):
        self.state, self.speed = "fly", GRINDER_SPEED
        self.plan = random.choice(("stomp", "over"))      # spin-bounce off it, or jump clean over

    def stomp(self):
        return                                   # it rolls on regardless


class SuperKoopa(Enemy):
    """A Super Koopa (SMW) flying in, over his head (he ducks) or level with him
    (stomped: it drops away)."""
    BEHAVIOURS = ("superkoopa",)

    def start(self):
        pass

    def stomp(self):
        self.state, self.vy, self.flips, self.still = "fall", FALL_POP, True, False


class Swooper(Enemy):
    """A Swooper (SMW) hangs at the top, dives at the hero levelling out low, then
    flies on at him like a Bullet Bill."""
    BEHAVIOURS = ("swoop",)

    def start(self):
        self.state, self.timer = "hang", random.uniform(*SWOOP_HANG)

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


class Paratroopa(Enemy):
    """A red Paratroopa (SMW): flies in low and hovers short of the hero. Three stomps:
    its wings off (a red Koopa, walking at him), out of its shell, the shell kicked
    after it."""

    def start(self):
        pass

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

    def lose_wings(self):
        """Its wings gone, it drops to the ground a red Koopa, and walks on at him (the
        next stomp knocks it out of its shell, which he kicks after it)."""
        frames, faces_left = self.wingless
        self.frames, self.faces_left, self.wingless, self.hover = frames, faces_left, None, None
        self.kind_behaviour, self.speed, self.still, self.lift = "walk", None, False, 0.0
        self.height = frames["walk"][0].h
        self.walked = 999.0
        self.always_kick = True
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1
