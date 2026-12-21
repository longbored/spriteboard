"""A Stretch (SMB3, sprite $31): a Boo that comes up out of the floor and glides along it."""

from ...scene import W
from ..common import FPS, edge_gap, slowed
from ..settings import PANEL, Frames, Setting
from .base import Enemy, arrive_a_way_off, own_tune

# s each part takes (prg002 Stretch_TimerByIntState), one after the other and round again
PARTS = {"rise": 32 / FPS, "glide": 128 / FPS, "sink": 24 / FPS, "under": 32 / FPS}
STEP = 8 / FPS  # s each of its frames shows as it rises or sinks
RISING, SINKING = (0, 1, 2, 3), (2, 1, 0)
GLIDING = 2
FLOOR = 4  # px of its foot in the floor: its outline runs into the floor's black line


class Stretch(Enemy):
    """A Stretch (SMB3): up out of the floor a way off, glides at him, sinks, and comes up
    again. He can't stomp it: he keeps out of its way, or hops it."""

    BEHAVIORS = ("stretch",)
    FRAMES = (
        Frames(
            "walk",
            "coming up out of the floor: a bump, a bigger one, its face (as it glides), and up at its full height",
            need=True,
            many=True,
        ),
    )
    SETTINGS = (
        Setting("speed", slowed(60), "px/s", "gliding along the floor"),
        Setting("gap", (18, 34), "px", "how far off him it first comes up", game=PANEL),
        Setting("clear", 14, "px", "off him at least, to come up again", game=PANEL),
        Setting("times", 3, "", "it comes up before it's gone", game=PANEL),
    )
    DIFFERS = (
        "It heads for him each time it comes up, and goes after a few; in the game it heads for "
        "him only at first, then up and down its stretch of floor for good.",
    )
    keep_away = 0

    @classmethod
    def available(cls, scene):
        x0, x1 = scene.stage.ground
        return x0 <= 0 and x1 >= W and not scene.stage.belt

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        gap = cls.setting_in(frames, own_tune(scene, frames), "gap")
        return arrive_a_way_off(cls, scene, kind, frames, faces_left, behavior, gap)

    @classmethod
    def takes(cls, spec, tune):
        return sum(PARTS.values())  # (once up and down: it goes then if the scene wants it gone)

    def start(self):
        self.state, self.part_t, self.ups = "rise", 0.0, 1
        self.lift = -float(FLOOR)

    @property
    def v(self):
        return self.dir * self.setting("speed") if self.state in ("glide", "under") else 0.0

    def act(self, dt):
        if self.state not in PARTS:
            return
        self.part_t += dt
        if self.state == "under":
            self.x = min(max(self.x, -8.0), W - 8.0)  # (half out of view, if he's mid-panel)
        if self.part_t < PARTS[self.state]:
            return
        if self.state == "under":
            if self.ups >= self.setting("times") or self.wind_down:
                self.state = "away"
                return
            if edge_gap(self.hero_x, self.x, 16) < self.setting("clear"):
                # on under the floor till it's clear of him, whichever way has the room
                self.dir = -1 if self.hero_x >= W / 2 - 8 else 1
                return
            self.ups += 1
            self._face_hero()
        order = list(PARTS)
        self.state = order[(order.index(self.state) + 1) % len(order)]
        self.part_t = 0.0

    @property
    def gone(self):
        return self.state == "away" or (super().gone and self.state not in PARTS)

    def response(self, hero):
        return "dodge" if self.state in PARTS else None

    def threats(self):
        return [Ahead(self)]

    def stomp(self):
        return

    @property
    def frame(self):
        walk = self.frames["walk"]
        if self.state in ("rise", "sink"):
            steps = RISING if self.state == "rise" else SINKING
            return walk[steps[min(int(self.part_t / STEP), len(steps) - 1)]]
        return walk[GLIDING]

    def _shown(self, im):
        return None if self.state in ("under", "away") else im


class Ahead:
    """Where it'll be, for his dodge: it glides on, then is gone under the floor."""

    def __init__(self, e):
        self.e = e
        self.vx = e.dir * e.setting("speed")

    def box(self, t=0.0):
        e = self.e
        if e.state not in ("rise", "glide", "sink"):
            return None
        glided = t
        if e.state == "rise":
            glided = t - (PARTS["rise"] - e.part_t)
        left = PARTS["glide"] - (e.part_t if e.state == "glide" else 0.0)
        if e.state == "sink":
            glided, left = t, 0.0
        sinking = PARTS["sink"] - (e.part_t if e.state == "sink" else 0.0)
        if glided > left + sinking:
            return None
        return e.x + self.vx * min(max(glided, 0.0), left), 0.0, 16.0, 16.0 - FLOOR
