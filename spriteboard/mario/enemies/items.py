"""Things the hero catches rather than stomps: the 1-up mushroom and the star."""
from ...scene import W
from ..common import air_time, arc, fit_height, frames
from .base import Enemy


class OneUp(Enemy):
    """A 1-up mushroom sliding along the ground."""
    BEHAVIOURS = ("item",)

    def response(self, hero):
        return "fetch" if self.state == "item" else super().response(hero)

    def start(self):
        self.state = "item"


class Star(Enemy):
    """The star (SMW), bouncing in."""
    BEHAVIOURS = ("star",)

    def response(self, hero):
        return "meet_star" if self.state == "star" else super().response(hero)

    def start(self):
        self.state, self.t = "star", 0.0

    def act(self, dt):
        if self.state == "star":
            self.t += dt
            self.x += self.dir * self.tune.STAR_VX * dt
            high = fit_height(self.tune.STAR_HOP, self.height)
            period = air_time(high, self.tune.HOP_GRAVITY)
            self.lift = high * arc((self.t % period) / period)

    @property
    def frame(self):
        if self.state == "star":
            walk = self.frames["walk"]
            return walk[int(self.anim / frames(2)) % len(walk)]   # (SMW: its colours change every 2 frames)
        return super().frame

    @property
    def gone(self):
        if self.state == "star":
            return self.x < -17 or self.x > W + 1
        return super().gone
