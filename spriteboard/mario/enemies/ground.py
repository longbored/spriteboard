"""Walkers with more to them: the Dry Bones that falls apart (and throws bones), and
the Monty Mole that bursts out of the ground."""
import random

from ...scene import GROUND_Y
from ..common import *  # noqa: F401,F403
from .base import Enemy


class DryBones(Enemy):
    """A Dry Bones: stomped, it falls into a heap of bones, shakes, and gets up again
    (then walks off, harmless). Now and then one stops to throw a bone."""
    BEHAVIOURS = ("bones",)

    def start(self):
        self.thrown_shot = False                              # it's thrown its bone

    def act(self, dt):
        if "shot" in self.spec:
            self._update_bone_thrower(dt)
        if self.state == "crumble":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "rebuilt"            # back on its feet, and off it goes

    def _update_bone_thrower(self, dt):
        """Now and then, it stops a way off from the hero to throw a bone."""
        if self.state == "walk" and not self.thrown_shot and not self.sync_at and self.on_screen and self.walked > 12 \
                and self.hero_x is not None and edge_gap(self.hero_x, self.x, self.frames["walk"][0].w) > SAFE_GAP + 8:
            self.thrown_shot = True
            if random.random() < self.spec["shot"].get("chance", 1):
                self._face_hero()
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim":
            self.timer += dt
            if self.timer >= AIM_HOLD:
                self.state, self.timer = "throw", 0.0
                self._throw()
        elif self.state == "throw":
            self.timer += dt
            if self.timer >= THROW_HOLD:
                self.state = "walk"

    def stomp(self):
        self.state, self.timer = "crumble", BONES_TIME

    @property
    def frame(self):
        if self.state in ("aim", "throw"):
            return self.frames[self.state]
        if self.state == "crumble":
            # falling apart, a heap of bones, a shake, and pulling itself together
            t = BONES_TIME - self.timer
            if t < 0.25 or self.timer < 0.25:
                return self.frames["collapse"]
            if self.timer < 1.25:
                shake = self.frames["shake"]
                return shake[int(self.timer / 0.12) % len(shake)]
            return self.frames["pile"]
        return super().frame


class MontyMole(Enemy):
    """A Monty Mole (SMW) shakes the dirt, bursts out (bits of dirt flying) in a hop,
    then runs at the hero."""
    BEHAVIOURS = ("mole",)

    def start(self):
        self.state, self.timer = "emerge", MOLE_DIRT
        self.chunks = []                                      # bits of dirt: [x, lift, vx, vy]

    def act(self, dt):
        for c in self.chunks:
            c[0] += c[2] * dt
            c[3] -= GRAVITY * dt
            c[1] += c[3] * dt
        self.chunks = [c for c in self.chunks if c[1] > -8]
        if self.state == "emerge":
            self.timer -= dt
            if self.timer <= 0:
                # out it bursts, bits of dirt flying, facing him
                self.state, self.t = "popout", 0.0
                cx = self.x + 4
                self.chunks = [[cx + ox, 4.0 + oy, vx, vy] for ox, oy, vx, vy in
                               ((-2, 4, -12, 60), (6, 4, 12, 60), (-2, 0, -10, 35), (6, 0, 10, 35))]
                if self.hero_x is not None:
                    self.dir = 1 if self.hero_x > self.x else -1
        elif self.state == "popout":
            self.t += dt
            dur, high = MOLE_POP
            f = min(self.t / dur, 1.0)
            self.lift = high * arc(f)
            if f >= 1:
                self.state, self.lift, self.speed, self.walked = "walk", 0.0, MOLE_SPEED, 999.0

    @property
    def frame(self):
        if self.state == "emerge":
            dirt = self.frames["dirt"]
            return dirt[int(self.anim / MOLE_DIRT_FRAME) % len(dirt)]
        if self.state == "popout":
            return self.frames["out"]
        if self.state == "walk":
            walk = self.frames["walk"]
            return walk[int(self.anim / 0.1) % len(walk)]
        return super().frame

    def _draw_behind(self, img, light):
        for cx, clift, cvx, _ in self.chunks:
            # its dirt flying
            ch = self.frames["chunk"]
            cim = ch.get(cvx < 0, light)
            img.paste(cim, (round(cx), round(GROUND_Y - clift - ch.h)), cim)
