"""SMW's Mega Mole (he rides it or runs away) and Porcupuffer: tall enemies he doesn't stomp."""

import math
import random

from ...scene import GROUND_Y, H, W
from .. import dice
from ..common import SLOWDOWN, art_height, edge_gap, slowed
from ..settings import PANEL, Setting
from .base import Enemy, own_tune


class MegaMole(Enemy):
    """A Mega Mole (SMW sprite BF; bank_03 MegaMole): a stomp does nothing, he stands on its
    back and is carried. With room over it he rides it off or walks over it; else he runs."""

    BEHAVIORS = ("megamole",)
    ON_FOOT = True  # with the star, he runs into it
    runs_from = True  # (unless he rides it)
    SETTINGS = (
        Setting("speed", slowed(60), "px/s", "across, walking"),
        Setting("anim", 4, "frames", "a step of its walk"),
        Setting(
            "near",
            (8, 16),
            "px",
            "how near he lets it come before he runs away (on ice, sooner by what it gains on him "
            "as he gets going)",
            game=PANEL,
        ),
        Setting(
            "rides",
            0.7,
            "",
            "the chance he jumps onto it, where there's room over it (a panel 64 px tall), rather than "
            "run away",
            game=PANEL,
        ),
        Setting(
            "over",
            0.5,
            "",
            "once he's on it, the chance he walks over it and down off its far end, rather than "
            "ride it off to the next scene",
            game=PANEL,
        ),
    )
    DIFFERS = (
        "He jumps onto it only on a panel 64 px tall: on one 32 px tall it fills the panel, and he'd "
        "be off the top.",
        "Unless he walks over it, it ends the scene: he's off to the next one, on its back or running from it.",
    )
    ridden = False
    carries_off = True  # ridden, it's off the side with him, to the next scene

    def start(self):
        self.speed = self.setting("speed")
        self.near = random.uniform(*self.setting("near"))
        self.plan = "stomp"  # he times his jump to land on it, as on a Bullet Bill

    @classmethod
    def takes(cls, spec, tune):
        return 8.0

    @classmethod
    def available(cls, scene):
        """Only where the floor goes right across."""
        return scene.stage.ground == (-math.inf, math.inf)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        w, h = frames["walk"][0].w, frames["walk"][0].h
        d = 1 if scene.stage.from_left(hero.x) else -1  # from the side away from him
        x = -float(w) if d > 0 else float(W)
        e = cls(kind, frames, faces_left, x, d, behavior, tune=own_tune(scene, frames))
        room = GROUND_Y - h >= art_height(hero.look.stand) + 2
        e.rideable = room and dice.chance("rides it", e.setting("rides"))
        e.walked_over = e.rideable and dice.chance("walks over it", e.setting("over"))
        return e

    def response(self, hero):
        if self.state != "walk" or not self.on_screen:
            return None
        return "time_jump" if self.rideable else "run_away"

    @property
    def nears(self):
        if self.hero_x is None:
            return False
        near = self.near + (self._ice_gain() if self.hero.slippery else 0)
        return edge_gap(self.hero_x, self.x, self.frame.w) < near

    def _ice_gain(self):
        """px it gains on him on ice, as he skids round and slowly gets up to speed."""
        tune = self.tune
        return self.speed * tune.SKID_TIME + self.speed**2 / (2 * tune.ICE_ACCEL)

    # --- carrying him (riding.Ride) ---

    @property
    def LANDED(self):
        then = "he walks over it, off its far end" if self.walked_over else "it carries him off"
        return f"Lands on the Mega Mole's back: it does it no harm, and {then}"

    @property
    def carries(self):
        return self.state == "walk" and self.ridden

    def mount(self):
        self.ridden = True

    def release(self):
        self.ridden = False

    def stomp(self):
        """Nothing: it walks on."""

    def touch_ok(self, hero):
        return super().touch_ok(hero) or hero.state in ("ride", "unride")


# Porcupuffer (SMW sprite C3; bank_03 PorcuPuffer): bobs at the top of the water (1/4 px a
# frame), and every 4 frames gets 1/16 px a frame faster toward Mario, up to 1 px a frame.
# So it swims on past him, slows, and comes back. It always faces him, and never leaps.
PUFF_TOP = 60.0  # px/s at most, in the game
PUFF_ACCEL = 60 * 60 / 64  # px/s/s, in the game
PUFF_H = 32  # px tall


class Porcupuffer(Enemy):
    """Chases him back and forth at the top of the water under his ledge; only its spines show."""

    BEHAVIORS = ("porcupuffer",)
    WATCHED = ("chase",)
    STAR_HITS = False  # down in the water, under his ledge
    SETTINGS = (
        Setting("speed", slowed(PUFF_TOP), "px/s", "its top speed across"),
        Setting("anim", 4, "frames", "a wag of its tail"),
        Setting("passes", (2, 3), "", "times it goes past him before it swims off", game=PANEL),
        Setting(
            "under",
            1,
            "px",
            "at least this far under his feet its top spine is",
            game=-1,
            why="in the game its top spine is level with the ledge it's under: here it would be "
            "over his shoes",
        ),
    )
    DIFFERS = (
        "It goes past him 2 or 3 times and swims off; in the game it keeps after him.",
        "It comes only where the water's top is just below the panel (Yoshi's Island 4): no "
        "other scene has any water under his feet.",
    )

    def start(self):
        self.state, self.vx = "chase", self.dir * self.setting("speed")
        self.left = random.randint(*self.setting("passes"))
        self.side = -self.dir  # which side of him it is
        self.way = self.dir  # which way it's making for

    @staticmethod
    def top_here(scene):
        """px of its top spine over the ground (its middle at the water's top), or None."""
        water = scene.stage.overlay
        if not water or "tide" in water:
            return None
        top = GROUND_Y - (scene._overlay_row(water) - PUFF_H / 2)
        return top if -(H - GROUND_Y) + 3 <= top <= 4 else None

    @classmethod
    def available(cls, scene):
        return cls.top_here(scene) is not None

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        scene.director.pending = None
        d = random.choice((-1, 1))
        x = -float(frames["walk"][0].w) if d > 0 else float(W)
        e = cls(kind, frames, faces_left, x, d, behavior, tune=own_tune(scene, frames))
        e.lift = min(cls.top_here(scene), -e.setting("under")) - e.height
        return e

    def response(self, hero):
        return "watch_facing" if self.state == "chase" else None

    @property
    def v(self):
        return self.vx if self.state == "chase" else 0.0

    def act(self, dt):
        if self.state != "chase" or self.hero_x is None:
            return
        off = self.hero_x + 8 - (self.x + self.frame.w / 2)
        side = 1 if off < 0 else -1
        if side != self.side:  # gone past him
            self.side, self.left = side, self.left - 1
        if self.left > 0 and not self.wind_down:
            self.way = -side
            self.dir = -side  # it faces him, even swimming on past
        else:
            self.dir = self.way
        top = self.setting("speed")
        # slowed by the square, so it goes as far past him as the game's does
        self.vx += self.way * PUFF_ACCEL * SLOWDOWN**2 * dt
        self.vx = max(-top, min(top, self.vx))

    @property
    def gone(self):
        leaving = self.left <= 0 or self.wind_down
        return leaving and (self.x < -self.frame.w - 1 if self.way < 0 else self.x > W + 1)

    def stomp(self):
        """He can't: it's under the ledge."""

    def touch_ok(self, hero):
        return self.state == "chase" and hero.lift >= 0  # he's on the ledge over it
