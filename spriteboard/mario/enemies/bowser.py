"""Bowser's fireballs (his boss room): they fall in turn on every other floor tile,
the hero's own clear, burn a while and vanish in a puff; he stands and looks up."""
import random

from ...scene import GROUND_Y, W
from ..common import frames
from .base import Enemy

FLAME_FALL = 50.0     # px/s
FLAME_GAP = 32 / 60   # s between one starting to fall and the next (SMW: one every 32 frames)
FLAME_STEP = 32       # px on from one to the next, wrapping round the room (SMW: X + $20)
FLAME_ROOM = 256      # px wide, the room they sweep across (one screen)
FLAME_COUNT = 12      # how many he drops (SMW: one every 32 frames for 384 frames)
FLAME_SWAY = 2        # px it zigzags either side as it falls (SMW: its X speed flips every 4 frames)
FLAME_BURN = 128 / 60  # s each burns on the floor (SMW: $80 frames)
FLAME_PUFF = 31 / 60 / 4  # s per frame of its puff (SMW: $1F frames for the 4 of it)


class BowserFlames(Enemy):
    BEHAVIOURS = ("flames",)

    def response(self, hero):
        if self.state == "flames":
            return "watch"                         # raining down either side of him: stand still
        return super().response(hero)

    def start(self):
        self.state, self.timer = "flames", 0.0          # (where they fall: drop_flames)
        self.flames = []                                # [x, start delay]

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """They come down 32 px apart on the floor tiles: he stands in a 16 px gap between two."""
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        room_x = -scene.level["pieces"][scene.piece_i][5][1]          # the room's left edge on the panel
        if scene.flame_start is None:
            scene.flame_start = 16 * random.randrange(FLAME_ROOM // 16)
        gap = [px for px in range(-4, W - 11)
               if (px - room_x - scene.flame_start - 16) % FLAME_STEP == 0]
        spot = min(gap, key=lambda px: abs(px - hero.x))
        if abs(hero.x - spot) > 0.5:
            scene.step_aside(kind, float(spot))
            return None
        scene.pending = None
        e = cls(kind, frames, False, room_x, 1, "flames", tune=scene.tune)
        e.drop_flames(room_x, scene.flame_start)
        scene.flame_start = None
        return e

    def act(self, dt):
        if self.state == "flames":
            self.timer += dt

    def drop_flames(self, room_x, start):
        """As in the game: the first lands on a floor tile `start` px across the room (a
        multiple of 16), each next one 32 px on, wrapping round the room, one every 32
        frames. room_x: where the room's left edge is on the panel."""
        drops = []
        for k in range(FLAME_COUNT):
            fx = room_x + (start + FLAME_STEP * k) % FLAME_ROOM
            if -16 < fx < W:
                drops.append([fx, k * FLAME_GAP])
        first = min(d for _, d in drops)
        self.flames = [[fx, d - first + 0.3] for fx, d in drops]   # (timed from the first in view)

    def flame_at(self, delay):
        """Where one is: (lift, frame), or None once it's gone."""
        t = self.timer - delay
        start = float(GROUND_Y + 4)
        fall = start / FLAME_FALL
        if t < 0:
            return start + 1, None                  # not dropped yet (off the top)
        if t < fall + FLAME_BURN:
            loop = self.frames["walk"]
            return max(start - FLAME_FALL * t, 0.0), loop[int(self.anim / frames(4)) % len(loop)]
        puff = self.frames["vanish"]
        i = int((t - fall - FLAME_BURN) / FLAME_PUFF)
        return (0.0, puff[i]) if i < len(puff) else None

    @property
    def falling(self):
        """Some are still coming down."""
        if self.state != "flames":
            return None
        return any(self.timer - d < (GROUND_Y + 4) / FLAME_FALL for _, d in self.flames)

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

    def draw(self, img, light):
        if self.state != "flames":
            return super().draw(img, light)
        for fx, d in self.flames:
            at = self.flame_at(d)
            if at and at[1]:
                lift, f = at
                im = f.get(False, light)
                if lift > 0:                        # zigzagging as it falls
                    ph = ((self.timer - d) / 0.25) % 1.0
                    fx += FLAME_SWAY * (4 * abs(ph - 0.5) - 1)
                img.paste(im, (int(fx), round(GROUND_Y - lift - f.h)), im)
