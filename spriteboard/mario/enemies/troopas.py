"""SMB3's Koopa Troopas with wings (Paratroopas): the green one that hops along, the red one
that bobs in the air a way off, and the green one that sweeps across. Each has one wing,
on its back: a separate sprite in the game, over a Koopa's body (the giant green one's
wing is in its body's sprite). A stomp takes the wing and leaves a shell of the same
color, which wakes (shells.Shelled) and walks at him as a Koopa."""

import math
import random

from ...scene import ABOVE, REACH
from ..common import SLOWDOWN, UP_SLOWDOWN, frames, game_rise, hop_height, pull
from ..settings import PANEL, Frames, Setting
from .base import arrive_a_way_off
from .goombas import WingedMixin
from .shells import Shelled

# px down its wing sprite where each frame starts: up (sheet y 86), down (sheet y 91)
ONE_WING_ROW = (0, 5)
GAME_SWING = 176  # frames of a red flier's half swing (SMB3: 64 up, 48 held, 64 down: 112 px)


class OneWing(WingedMixin):
    """Draws its one wing, on its back (opposite the way it faces), its top 8 px above the
    body's top; flapping every 4 frames in the air, every 8 on the ground."""

    def draw(self, img):
        super().draw(img)
        self._draw_wings(img, frames(8) if self.state == "walk" and self.lift == 0 else frames(4))

    def _draw_wings(self, img, flap):
        if not self.wings or "wing" not in self.frames:
            return
        wing = self.frames["wing"]
        i = int(self.anim / flap) % len(wing)
        f = wing[i]
        # (8 px above its body's top, as the game's; but a 27 px body fills most of the panel, so
        # the wing's top is held on the panel: it overlies the back of its head then)
        top = max(self.top_y - 8 + ONE_WING_ROW[i], 0)
        if self.dir > 0:  # facing right: the wing is on its left side
            img.paste(f.get(True), (round(self.x - 2), round(top)), f.get(True))
        else:  # facing left: on its right side
            img.paste(f.get(False), (round(self.x + self.frame.w - 6), round(top)), f.get(False))


def flier_swing(tau):
    """How far (0..1) a red flier has risen `tau` game frames into a half swing (SMB3: its
    YVel goes up 1/16 px a frame every 4 frames, to 1 px a frame, held 48 frames, and back
    down the same: 112 px, prg004:3939-3985). The ramps are a square: 64 frames to full speed."""
    tau = min(max(tau, 0.0), float(GAME_SWING))
    if tau <= 64:
        d = tau * tau / 128
    elif tau <= 112:
        d = 32 + (tau - 64)
    else:
        r = tau - 112
        d = 80 + r - r * r / 128
    return d / 112


# px more it swings for each the panel's taller than 32: its body and wing are still on it, at the top
SWING_MORE = 5 / 8


class FlyingTroopa(OneWing, Shelled):
    """SMB3's red Paratroopa (OBJ_FLYINGREDPARATROOPA, $6F): hangs in the air a way off from
    him, going up and down with no gravity (prg004:3939-3985), its game's ramp and hold and
    period (352 frames). The game swings it 112 px, which is more than the panel: here
    `swing` px, from the floor up (a body's 27 px fills the panel's 32, so only a few px
    above the floor are left for it). Stomped, it's a red shell that drops to the floor,
    which wakes and walks at him."""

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
        self.still = True  # it hangs in one place, swinging up and down
        # (and he comes for it, as for a Paratroopa hovering)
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
            cls.setting_in(frames, scene.tune, "gap"),
        )

    @classmethod
    def sync_rank(cls, behavior):
        return 1  # (after the walkers, which are in every level)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # (it hangs there, and he takes off for it when it's in reach: as Walker's, timed)
        return cls.arrive(scene, kind, frames, faces_left, behavior)

    @property
    def swing(self):
        """px up and down: on a taller panel, most of the height that's over it (not where he's
        wading, as he can't jump as high)."""
        return self.setting("swing") + (0 if self.shallow else REACH * SWING_MORE)

    @property
    def top_max(self):
        """As high as its top gets while he'd be in the air: what a jump onto it has to clear."""
        if not ABOVE or self.state != "walk" or not self.wings:
            return self.lift + self.height
        return self.height + max(self._swing_at(self.t + n / 10) for n in range(11))

    def _swing_at(self, t):
        """Its lift (px) t s into its swing: up from the floor and back, the game's shape."""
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
    """SMB3's green Paratroopa (OBJ_PARATROOPAGREENHOP, $6E): hops along at a walk, one hop
    after another (prg004:4109-4131: each landing it's sent up 3 px a frame, with gravity
    2/16 px a frame: 36 px high and 48 frames a hop; here as high as keeps its bottom half
    on the panel). Stomped, its wing goes and it's a green shell, which wakes as a Koopa."""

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
        # (in water, as the walkers' fall: the water's share of the land's gravity)
        return pull(self.setting("gravity")) * self.gravity / self.tune.GRAVITY

    def _hop_h(self):
        return hop_height(self, self.setting("hop"))

    def _hop_len(self):
        return 2 * math.sqrt(2 * self._hop_h() / self.g)

    @property
    def top_max(self):
        # (its top as high as its hop takes it: what a jump onto it has to be clear of, as it rises)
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
    """SMB3's green Paratroopa that flies (OBJ_FLYINGGREENPARATROOPA, $80): sweeps from side
    to side, 112 px across in the game (prg004:3865-3937: its speed ramps 1/16 px a frame every
    4 frames to 1 px a frame one way, holds 48 frames, ramps to the other way and holds: 352
    frames there and back), with a 4 px bob every 64 frames. The panel's 64 px can't hold that:
    here it sweeps the game's 112 px slowed as its speeds across are (about 26 px), in the game's
    352 frames (so at its speed, slowed), and bobs 4 px on its own beat, slowed as rises are.
    Stomped, it's a green shell."""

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
        self.still = True  # (it sweeps itself, not by its speed across)
        self.walked = 999.0  # (and he comes for it)
        self.cx = self.x
        self.t = random.uniform(0, self.setting("period"))
        self._place()

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        return arrive_a_way_off(
            cls,
            scene,
            kind,
            frames,
            faces_left,
            behavior,
            cls.setting_in(frames, scene.tune, "gap"),
        )

    @classmethod
    def sync_rank(cls, behavior):
        return 1

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        return cls.arrive(scene, kind, frames, faces_left, behavior)

    def _place(self):
        ph = 2 * math.pi * self.t / self.setting("period")
        self.x = self.cx + self.setting("sweep") / 2 * math.sin(ph)
        self.lift = (
            self.setting("bob")
            / 2
            * (1 - math.cos(2 * math.pi * self.t / self.setting("bob_period")))
        )
        self.dir = 1 if math.cos(ph) > 0 else -1  # (it turns round at each end of its sweep)

    def act(self, dt):
        super().act(dt)
        if self.state == "walk":
            self.t += dt
            self._place()

    def _stomped(self):
        self.wings, self.still, self.lift = False, False, 0.0
        super()._stomped()
