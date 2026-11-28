"""Things that pass by along a path planned never to touch the hero (Cheep-Cheeps,
Paratroopa hops, Boos, Bloopers, Thwimps...), and the leaping Cheep-Cheep that
comes up into his feet."""
from ..common import *  # noqa: F401,F403
from .base import Enemy


class Passer(Enemy):
    """Passes by along a planned path (`follow`, from the planners), and is gone at its end."""
    BEHAVIOURS = ("arc", "hop", "swim", "doze", "flame", "float", "blooper", "fly", "overhead", "thwimp")

    def start(self):
        pass


class Zigzag(Passer):
    """A Zigzag Lava Bubble (SMW): its rounded end leads, at 45 degrees."""
    BEHAVIOURS = ("zigzag",)

    def _body_frame(self):
        frame = self.frame
        if self.state == "path" and "down" in self.frames \
                and self.path(self.t + 0.05)[1] < self.path(self.t)[1]:
            # the sheet has a row going up-left and one going down-left
            walk = self.frames["walk"]
            frame = self.frames["down"][walk.index(frame) if frame in walk else 0]
        return frame


class Bubble(Passer):
    """A bubble floating in (SMW): it pops short of the hero and the Cheep-Cheep in it
    drops out, flopping on the ground to be kicked."""
    BEHAVIOURS = ("bubble",)

    def act(self, dt):
        if self.state == "path" and self.t + dt >= self.path_end:
            # the bubble pops: the fish drops out
            w = self.frames["walk"][0].w
            self.state, self.flop, self.vy = "drop", True, 0.0
            self.x += (w - 16) / 2
            self.lift += 8
        if self.state == "drop":
            self.vy -= GRAVITY * dt
            self.lift += self.vy * dt
            if self.lift <= 0:
                self.lift, self.state = 0.0, "shell"     # flopping on the ground, to be kicked

    @property
    def frame(self):
        if self.flop and self.state != "boom":
            flop = self.frames["flop"]
            return flop[int(self.anim / 0.12) % len(flop)]
        return super().frame


class Leaper(Enemy):
    """A Cheep-Cheep leaping straight up from below the panel into the soles of the
    hero's feet; it flips over and drops away."""
    BEHAVIOURS = ("leap",)

    def start(self):
        self.flips = True
        self.state, self.t = "leap", 0.0
        self.lift = self.lift0

    def act(self, dt):
        if self.state == "leap":
            self.t += dt
            self.lift = self.lift0 + LEAP_SPEED * self.t

    @property
    def gone(self):
        if self.state == "leap":
            return self.t > 2       # (it always meets the hero's feet well before this)
        return super().gone
