"""SMB3's Paratroopas: green hopping, red bobbing, green sweeping. A stomp takes the wing and
leaves a shell (shells.Shelled) that wakes as a Koopa. The wing is a separate sprite over a
Koopa's body (the giant green one's is in its body's sprite)."""

import math
import random

from ...scene import ABOVE, REACH, W
from ..common import SLOWDOWN, UP_SLOWDOWN, frames, game_rise, hop_height, pull
from ..settings import PANEL, Frames, Setting
from .base import arrive_a_way_off, own_tune
from .goombas import WingedMixin
from .shells import Shelled

# px down its wing sprite where each frame starts: up (sheet y 86), down (sheet y 91)
ONE_WING_ROW = (0, 5)
GAME_SWING = 176  # frames of a red flier's half swing (SMB3: 64 up, 48 held, 64 down: 112 px)


class OneWing(WingedMixin):
    """Draws its one wing, on its back; flaps every 4 frames in the air, every 8 on the ground."""

    def draw(self, img):
        super().draw(img)
        self._draw_wings(img, frames(8) if self.state == "walk" and self.lift == 0 else frames(4))

    def _draw_wings(self, img, flap):
        if not self.wings or "wing" not in self.frames:
            return
        wing = self.frames["wing"]
        i = int(self.anim / flap) % len(wing)
        f = wing[i]
        # 8 px above the body's top, as the game's; held on the panel for a 27 px body, where
        # it overlies the back of its head
        top = max(self.top_y - 8 + ONE_WING_ROW[i], 0)
        if self.dir > 0:  # facing right: the wing is on its left side
            img.paste(f.get(True), (round(self.x - 2), round(top)), f.get(True))
        else:  # facing left: on its right side
            img.paste(f.get(False), (round(self.x + self.frame.w - 6), round(top)), f.get(False))


def flier_swing(tau):
    """How far (0..1) a red flier has risen `tau` game frames into a half swing (SMB3: YVel
    up 1/16 px a frame every 4 frames to 1 px a frame, held 48, and back down: 112 px,
    prg004:3939-3985). Each ramp takes 64 frames."""
    tau = min(max(tau, 0.0), float(GAME_SWING))
    if tau <= 64:
        d = tau * tau / 128
    elif tau <= 112:
        d = 32 + (tau - 64)
    else:
        r = tau - 112
        d = 80 + r - r * r / 128
    return d / 112


# px more it swings per px the panel is taller than 32
SWING_MORE = 5 / 8


class FlyingTroopa(OneWing, Shelled):
    """SMB3's red Paratroopa (OBJ_FLYINGREDPARATROOPA, $6F): hangs a way off, swinging up and
    down with no gravity (prg004:3939-3985) on the game's ramp, hold and period (352 frames),
    but `swing` px rather than the game's 112, from the floor up. Stomped, a red shell."""

    BEHAVIORS = ("troopa_fly",)
    SETTINGS = (
        Setting(
            "swing",
            4,
            "px",
            "up and down, peak to peak (the game: 112, more than the panel)",
            game=112,
            why="a body's 27 px fills most of the 32 px panel: there's only a few px of it to fly up into",
        ),
        Setting("period", frames(352), "s", "up and down and back (SMB3: 352 frames)"),
        Setting("gap", (24, 40), "px", "from him it hangs", game=PANEL),
    )
    DIFFERS = (
        "Up and down in a few px, not 112: its ramp and hold and its period are the game's.",
    )

    def start(self):
        super().start()
        self.wings = True
        self.still = True  # it hangs in one place
        # he comes for it, as for a Paratroopa hovering
        self.walked = 999.0
        self.t = random.uniform(0, self.setting("period"))
        self.lift = self._swing_at(self.t)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        return arrive_a_way_off(
            cls,
            scene,
            kind,
            frames,
            faces_left,
            behavior,
            cls.setting_in(frames, own_tune(scene, frames), "gap"),
        )

    @classmethod
    def sync_rank(cls, behavior):
        return 1  # after the walkers, which are in every level

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # it hangs there, and he takes off for it when it's in reach: as Walker's, timed
        return cls.arrive(scene, kind, frames, faces_left, behavior)

    @property
    def swing(self):
        """px up and down: on a taller panel, most of the height over it (not while wading)."""
        return self.setting("swing") + (0 if self.shallow else REACH * SWING_MORE)

    @property
    def top_max(self):
        """Its top at its highest: what a jump onto it has to clear."""
        if not ABOVE or self.state != "walk" or not self.wings:
            return self.lift + self.height
        return self.height + max(self._swing_at(self.t + n / 10) for n in range(11))

    def _swing_at(self, t):
        """Its lift (px) t s into its swing."""
        g = t / self.setting("period") * 352.0  # game frames
        half = int(g // GAME_SWING)
        up = flier_swing(g - half * GAME_SWING)
        return self.swing * (up if half % 2 == 0 else 1 - up)

    def act(self, dt):
        super().act(dt)
        if self.state == "walk":
            self.t += dt
            self.lift = self._swing_at(self.t)

    def _stomped(self):
        self.wings, self.still, self.lift = False, False, 0.0
        super()._stomped()


class HoppingTroopa(OneWing, Shelled):
    """SMB3's green Paratroopa (OBJ_PARATROOPAGREENHOP, $6E): hops along at a walk (prg004:
    4109-4131: each landing it's sent up 3 px a frame, gravity 2/16 px a frame: 36 px high,
    48 frames a hop; here as high as keeps its bottom half on the panel)."""

    BEHAVIORS = ("troopa_hop",)
    FRAMES = (
        Frames(
            "winged",
            "its walk with its wing, for the giant one (its wing is in its body's sprite)",
            many=True,
        ),
    )
    SETTINGS = (
        Setting(
            "hop",
            game_rise(0x30, 2),
            "px",
            "each hop up (SMB3: 3 px a frame up, its gravity 2/16 px a frame: "
            "36 px; as high as keeps it on the panel)",
        ),
        Setting(
            "gravity", 2, "1/16 px a frame", "pulling it down as it hops (SMB3: 2/16 px a frame)"
        ),
    )

    def start(self):
        super().start()
        self.wings = True
        self.hop_t = 0.0

    @property
    def g(self):
        # in water, the water's share of the land's gravity, as the walkers' fall
        return pull(self.setting("gravity")) * self.gravity / self.tune.GRAVITY

    def _hop_h(self):
        return hop_height(self, self.setting("hop"))

    def _hop_len(self):
        return 2 * math.sqrt(2 * self._hop_h() / self.g)

    @property
    def top_max(self):
        # its top at the height of its hop
        if self.state == "walk" and self.wings:
            return self.height + self._hop_h()
        return self.lift + self.height

    def act(self, dt):
        super().act(dt)
        if self.state != "walk":
            return
        self.hop_t += dt
        if self.hop_t >= self._hop_len():
            self.hop_t -= self._hop_len()  # it lands and hops straight off again
        t, g = self.hop_t, self.g
        self.lift = max(0.0, math.sqrt(2 * self._hop_h() * g) * t - g * t * t / 2)

    def _body_frame(self):
        if self.state == "walk" and self.wings and "winged" in self.frames:
            seq = self.frames["winged"]
            return seq[int(self.anim / self.step_time) % len(seq)]
        return super()._body_frame()

    def _stomped(self):
        self.wings, self.lift, self.hop_t = False, 0.0, 0.0
        super()._stomped()


class SweepingTroopa(OneWing, Shelled):
    """SMB3's green flying Paratroopa (OBJ_FLYINGGREENPARATROOPA, $80): sweeps side to side
    112 px in the game (prg004:3865-3937: speed ramps 1/16 px a frame every 4 frames to
    1 px a frame, holds 48, reverses: 352 frames there and back), with a 4 px bob every 64
    frames. The 64 px panel can't hold that: here the 112 px is slowed like its speeds across
    (about 26 px), in the game's 352 frames, and the bob is slowed like rises are."""

    BEHAVIORS = ("troopa_sweep",)
    SETTINGS = (
        Setting(
            "sweep",
            112 * SLOWDOWN,
            "px",
            "side to side, across (the game: 112 px, slowed as speeds across are)",
            game=112,
        ),
        Setting("bob", 4, "px", "up and down as it sweeps (the game: 4 px)"),
        Setting(
            "period",
            frames(352),
            "s",
            "a sweep there and back (the game: 352 frames; its sweep's slowed, so its speed is)",
        ),
        Setting(
            "bob_period",
            frames(64) / UP_SLOWDOWN,
            "s",
            "a bob up and back down (the game: 64 frames, slowed as rises are)",
            game=frames(64),
        ),
        Setting("gap", (24, 40), "px", "from him it sweeps by", game=PANEL),
    )
    DIFFERS = (
        "Its sweep is about 26 px across, not 112, in the game's time (so at its speed, slowed): the panel is 64 px wide.",
    )

    def start(self):
        super().start()
        self.wings = True
        self.still = True  # it sweeps itself, not by its speed across
        self.walked = 999.0  # and he comes for it
        self.cx = self.x
        self.t = random.uniform(0, self.setting("period"))
        self._place()

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        e = arrive_a_way_off(
            cls,
            scene,
            kind,
            frames,
            faces_left,
            behavior,
            cls.setting_in(frames, own_tune(scene, frames), "gap"),
        )
        if e is not None:  # all of its sweep where he can get over it
            h, half = scene.hero, e.setting("sweep") / 2
            lo, hi = max(h.stand_min, 0) + half, min(h.stand_max, W - e.frame.w) - half
            e.cx = min(max(e.cx, lo), hi) if lo <= hi else (lo + hi) / 2
            e._place()
        return e

    @classmethod
    def sync_rank(cls, behavior):
        return 1

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        return cls.arrive(scene, kind, frames, faces_left, behavior)

    @property
    def top_max(self):
        """Its top at the top of its bob: what a jump onto it has to clear."""
        if self.state == "walk" and self.wings:
            return self.height + self.setting("bob")
        return self.lift + self.height

    def v_over(self, t):
        if self.state != "walk" or not self.wings or t <= 0:
            return super().v_over(t)
        return (self._x_at(self.t + t) - self._x_at(self.t)) / t

    def _x_at(self, t):
        return self.cx + self.setting("sweep") / 2 * math.sin(
            2 * math.pi * t / self.setting("period")
        )

    def _place(self):
        ph = 2 * math.pi * self.t / self.setting("period")
        self.x = self.cx + self.setting("sweep") / 2 * math.sin(ph)
        self.lift = (
            self.setting("bob")
            / 2
            * (1 - math.cos(2 * math.pi * self.t / self.setting("bob_period")))
        )
        self.dir = 1 if math.cos(ph) > 0 else -1  # it turns round at each end

    def act(self, dt):
        super().act(dt)
        if self.state == "walk":
            self.t += dt
            self._place()

    def _stomped(self):
        self.wings, self.still, self.lift = False, False, 0.0
        super()._stomped()
