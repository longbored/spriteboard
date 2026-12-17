"""Bowser's fireballs (his boss room): they fall in turn on every other floor tile,
the hero's own clear, burn a while and vanish in a puff; he stands and looks up."""

import random

from ...scene import GROUND_Y, W
from ..common import frames
from ..settings import Frames, Setting
from .base import Enemy

FLAME_STEP = 32  # px on from one to the next, wrapping round the room (SMW: X + $20)
FLAME_ROOM = 256  # px wide, the room they sweep across (one screen)


class BowserFlames(Enemy):
    BEHAVIORS = ("flames",)
    FRAMES = (Frames("vanish", "a flame burning out", need=True, many=True),)
    SETTINGS = (
        Setting("fall", 50.0, "px/s", "down, falling (not checked against the game)"),
        Setting("every", 32, "frames", "between one starting to fall and the next"),
        Setting("count", 12, "", "how many he drops (the game: one every 32 frames for 384)"),
        Setting(
            "sway",
            2,
            "px",
            "it zigzags either side as it falls (the game: its speed across flips every 4 frames)",
        ),
        Setting("burn", 128, "frames", "each burns on the floor"),
        Setting("puff", 31, "frames", "its puff of smoke as it goes out (all 4 frames of it)"),
    )

    def response(self, hero):
        if self.state == "flames":
            return "watch"  # raining down either side of him: stand still
        return super().response(hero)

    def start(self):
        self.state, self.timer = "flames", 0.0  # (where they fall: drop_flames)
        self.flames = []  # [x, start delay]

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """They come down 32 px apart on the floor tiles: he stands in a 16 px gap between two."""
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        # the room's left edge on the panel
        room_x = -scene.stage.x
        if scene.director.flame_start is None:
            scene.director.flame_start = 16 * random.randrange(FLAME_ROOM // 16)
        gap = [
            px
            for px in range(-4, W - 11)
            if (px - room_x - scene.director.flame_start - 16) % FLAME_STEP == 0
        ]
        spot = min(gap, key=lambda px: abs(px - hero.x))
        if abs(hero.x - spot) > 0.5:
            scene.director.step_aside(kind, float(spot))
            return None
        scene.director.pending = None
        e = cls(kind, frames, False, room_x, 1, "flames", tune=scene.tune)
        e.drop_flames(room_x, scene.director.flame_start)
        scene.director.flame_start = None
        return e

    def act(self, dt):
        if self.state == "flames":
            self.timer += dt

    def drop_flames(self, room_x, start):
        """As in the game: the first lands on a floor tile `start` px across the room (a
        multiple of 16), each next one 32 px on, wrapping round the room, one every 32
        frames. room_x: where the room's left edge is on the panel."""
        drops = []
        for k in range(self.setting("count")):
            fx = room_x + (start + FLAME_STEP * k) % FLAME_ROOM
            if -16 < fx < W:
                drops.append([fx, k * (self.setting("every") / 60)])
        first = min(d for _, d in drops)
        self.flames = [[fx, d - first + 0.3] for fx, d in drops]  # (timed from the first in view)

    def flame_at(self, delay):
        """Where one is: (lift, frame), or None once it's gone."""
        t = self.timer - delay
        start = float(GROUND_Y + 4)
        speed, burn = self.setting("fall"), self.setting("burn") / 60
        fall = start / speed
        if t < 0:
            return start + 1, None  # not dropped yet (off the top)
        if t < fall + burn:
            loop = self.frames["walk"]
            return max(start - speed * t, 0.0), loop[int(self.anim / frames(4)) % len(loop)]
        puff = self.frames["vanish"]
        i = int((t - fall - burn) / (self.setting("puff") / 60 / 4))
        return (0.0, puff[i]) if i < len(puff) else None

    @property
    def falling(self):
        """Some are still coming down."""
        if self.state != "flames":
            return None
        return any(self.timer - d < (GROUND_Y + 4) / self.setting("fall") for _, d in self.flames)

    @property
    def in_view(self):
        """Any flame at least 4 px on the panel (it is only where the room starts)."""
        if self.state != "flames":
            return super().in_view
        for fx, d in self.flames:
            at = self.flame_at(d)
            if at and at[1] and 4 - at[1].w < fx < W - 4 and GROUND_Y - at[0] >= 4:
                return True
        return False

    @property
    def gone(self):
        if self.state == "flames":
            return all(self.flame_at(d) is None for _, d in self.flames)
        return super().gone

    def draw(self, img):
        if self.state != "flames":
            return super().draw(img)
        for fx, d in self.flames:
            at = self.flame_at(d)
            if at and at[1]:
                lift, f = at
                im = f.get()
                if lift > 0:  # zigzagging as it falls
                    ph = ((self.timer - d) / 0.25) % 1.0
                    fx += self.setting("sway") * (4 * abs(ph - 0.5) - 1)
                img.paste(im, (int(fx), round(GROUND_Y - lift - f.h)), im)
