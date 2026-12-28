"""SMB3's Paratroopas: green hopping, red bobbing, green sweeping. A stomp takes the wing and
leaves a shell (shells.Shelled) that wakes as a Koopa. The wing is a separate sprite over a
Koopa's body (the giant green one's is in its body's sprite)."""

import math
import random

from ...scene import ABOVE, REACH, W
from ..common import SLOWDOWN, UP_SLOWDOWN, edge_gap, frames, game_rise, hop_height, pull, slowed
from ..settings import PANEL, Frames, Setting
from .base import SKIP, on_floor, over_floor, own_tune, step_to_a_spot
from .goombas import WingedMixin
from .shells import Shelled

# px below its body's top its wing is, up and down: on the back of its shell, as the giant one's
# (whose winged frames have it drawn on)
ONE_WING_ROW = (8, 13)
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
        top = self.top_y + ONE_WING_ROW[i]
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
    """SMB3's red Paratroopa (OBJ_FLYINGREDPARATROOPA, $6F): flies in from a side, then hangs
    a way off, swinging up and down with no gravity (prg004:3939-3985) on the game's ramp,
    hold and period (352 frames), but `swing` px rather than the game's 112, from the floor
    up. In the game it never moves across: the camera brings it on. Stomped, a red shell."""

    BEHAVIORS = ("troopa_fly",)
    LONG = True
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
        Setting(
            "fly_speed",
            slowed(60),
            "px/s",
            "coming on from a side (the game: none; the camera brings it into view)",
            game=PANEL,
        ),
    )
    DIFFERS = (
        "Up and down in a few px, not 112: its ramp and hold and its period are the game's.",
        "It flies on from a side, then hangs: in the game it stays put, and the camera brings it into view.",
    )

    def start(self):
        super().start()
        self.wings = True
        self.still = False
        self.speed = self.setting("fly_speed")
        self.t = random.uniform(0, self.setting("period"))
        self.lift = self._swing_at(self.t)

    @classmethod
    def hang_plan(cls, scene, frames, hx=None):
        """(direction, stop): where it comes in from and hangs, as far short of him as he takes
        off from; None if neither side has room. hx: a stand to plan from, else where he is."""
        hero = scene.hero
        hx = hero.x if hx is None else hx
        w = frames["walk"][0].w
        swing = cls.setting_in(frames, own_tune(scene, frames), "swing")
        if ABOVE:
            swing += REACH * SWING_MORE
        gap = hero.takeoff_gap(frames["walk"][0].h + swing, w, 0.0)
        sides = [(d, hx - gap - w if d > 0 else hx + 16 + gap) for d in (1, -1)]
        here = hero.stretch_at(hx + 8)
        sides = [
            (d, stop)
            for d, stop in sides
            if 0 <= stop <= W - w
            and over_floor(scene, stop, w)
            and (here is None or hero.stretch_at(stop + w / 2) == here)
        ]
        return random.choice(sides) if sides else None

    @classmethod
    def flying_in(cls, scene, kind, frames, faces_left, behavior, d, stop):
        w = frames["walk"][0].w
        e = cls(
            kind,
            frames,
            faces_left,
            -float(w) if d > 0 else float(W),
            d,
            behavior,
            tune=own_tune(scene, frames),
        )
        e.hover = [stop]
        return e

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        plan = cls.hang_plan(scene, frames)
        if plan is None:  # step to a stand where a hang fits over the floor
            step_to_a_spot(scene, kind, lambda x: cls.hang_plan(scene, frames, x) is not None)
            return None
        return cls.flying_in(scene, kind, frames, faces_left, behavior, *plan)

    @classmethod
    def sync_rank(cls, behavior):
        return 1  # after the walkers, which are in every level

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # Flying in to hang short of him, there in time for him to come down on it on the minute.
        hero = scene.hero
        if hero.state != "idle":
            return None
        plan = cls.hang_plan(scene, frames)
        if plan is None:
            if not step_to_a_spot(
                scene,
                kind,
                lambda x: cls.hang_plan(scene, frames, x) is not None,
                on_time=True,
            ):
                return SKIP
            return None
        d, stop = plan
        x0 = -float(frames["walk"][0].w) if d > 0 else float(W)
        speed = cls.setting_in(frames, own_tune(scene, frames), "fly_speed")
        if left > abs(stop - x0) / max(speed, 0.1) + 1.5:
            return None
        return cls.flying_in(scene, kind, frames, faces_left, behavior, d, stop)

    @classmethod
    def takes(cls, spec, tune):
        # flying on, hanging, and the stomps that see it off
        speed = spec.get("fly_speed", slowed(60))
        return 12.0 + W / max(speed, 0.1)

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

    def mind_the_edge(self):
        """Airborne while it has its wing: it doesn't walk off a drop."""
        if self.wings:
            return
        super().mind_the_edge()

    def act(self, dt):
        super().act(dt)
        if self.state != "walk" or not self.wings:
            return
        self.t += dt
        self.lift = self._swing_at(self.t)
        if self.hover and not self.still and (self.x - self.hover[0]) * self.dir >= 0:
            self.x, self.still = self.hover[0], True
            self.walked = 999.0  # there: it hangs, and he comes for it

    def _stomped(self):
        self.wings, self.still, self.lift, self.hover, self.speed = False, False, 0.0, None, None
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
        if self.state != "walk" or self.dropping:
            return
        self.hop_t += dt
        if self.hop_t >= self._hop_len():
            self.hop_t -= self._hop_len()  # it lands and hops straight off again
            if not on_floor(self.floor, self.x + self.frame.w / 2):  # ...or comes down in a gap
                self.lift, self.dropping = 0.0, True
                self.vy = -math.sqrt(2 * self._hop_h() * self.g)
                return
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
    """SMB3's green flying Paratroopa (OBJ_FLYINGGREENPARATROOPA, $80): flies in from a side,
    then sweeps side to side 112 px in the game (prg004:3865-3937: speed ramps 1/16 px a
    frame every 4 frames to 1 px a frame, holds 48, reverses: 352 frames there and back),
    with a 4 px bob every 64 frames. In the game it is already sweeping; the camera brings
    it on. The 64 px panel can't hold that: here the 112 px is slowed like its speeds across
    (about 26 px), in the game's 352 frames, and the bob is slowed like rises are."""

    BEHAVIORS = ("troopa_sweep",)
    LONG = True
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
        Setting(
            "fly_speed",
            slowed(60),
            "px/s",
            "coming on from a side (the game: none; the camera brings it into view)",
            game=PANEL,
        ),
    )
    DIFFERS = (
        "Its sweep is about 26 px across, not 112, in the game's time (so at its speed, slowed): the panel is 64 px wide.",
        "It flies on from a side, then sweeps: in the game it is already sweeping, and the camera brings it into view.",
    )

    def start(self):
        super().start()
        self.wings = True
        self.still = True  # it sweeps itself, not by its speed across
        self.walked = 0.0  # he waits till the sweep is in place
        self.cx = self.cx_to = self.x
        self.t = random.uniform(0, self.setting("period"))
        self._place()

    @classmethod
    def sweep_plan(cls, scene, frames, hx=None):
        """(direction, cx): where it comes in from and the middle of its sweep; None if
        neither side has room. hx: a stand to plan from, else where he is."""
        hero = scene.hero
        at = (hero.stand_min, hero.stand_max)
        if hx is None:
            hx = hero.x
        else:
            at = next((s for s in hero.stand_stretches() if s[0] <= hx <= s[1]), at)
        w, half = frames["walk"][0].w, cls.setting_in(frames, own_tune(scene, frames), "sweep") / 2
        lo, hi = max(at[0], 0) + half, min(at[1], W - w) - half
        if lo > hi:
            return None
        near = cls.setting_in(frames, own_tune(scene, frames), "gap")[0]
        all_cx = [lo + 2 * n for n in range(int((hi - lo) / 2) + 1)]
        spots = [cx for cx in all_cx if edge_gap(hx, cx - w / 2, w) >= near]
        if not spots and all_cx:
            far = max(edge_gap(hx, cx - w / 2, w) for cx in all_cx)
            spots = [cx for cx in all_cx if edge_gap(hx, cx - w / 2, w) == far]
        if not spots:
            return None
        cx = random.choice(spots)
        # in from the outer side, so it doesn't fly through him
        return (-1 if cx > hx + 8 else 1), cx

    @classmethod
    def flying_in(cls, scene, kind, frames, faces_left, behavior, d, cx):
        w = frames["walk"][0].w
        e = cls(
            kind,
            frames,
            faces_left,
            -float(w) if d > 0 else float(W),
            d,
            behavior,
            tune=own_tune(scene, frames),
        )
        e.cx_to = cx
        e.x = -float(w) if d > 0 else float(W)
        # keep the body where it spawned; the sweep is around cx, which then slides on
        e.cx = e.x - e.setting("sweep") / 2 * math.sin(2 * math.pi * e.t / e.setting("period"))
        e._place()
        return e

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        plan = cls.sweep_plan(scene, frames)
        if plan is None:  # step to a stretch with room for its sweep
            step_to_a_spot(scene, kind, lambda x: cls.sweep_plan(scene, frames, x) is not None)
            return None
        return cls.flying_in(scene, kind, frames, faces_left, behavior, *plan)

    @classmethod
    def sync_rank(cls, behavior):
        return 1

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        hero = scene.hero
        if hero.state != "idle":
            return None
        plan = cls.sweep_plan(scene, frames)
        if plan is None:
            if not step_to_a_spot(
                scene,
                kind,
                lambda x: cls.sweep_plan(scene, frames, x) is not None,
                on_time=True,
            ):
                return SKIP
            return None
        d, cx = plan
        speed = cls.setting_in(frames, own_tune(scene, frames), "fly_speed")
        half = cls.setting_in(frames, own_tune(scene, frames), "sweep") / 2
        dist = abs(cx - (-half if d > 0 else W + half))
        if left > dist / max(speed, 0.1) + 1.5:
            return None
        return cls.flying_in(scene, kind, frames, faces_left, behavior, d, cx)

    @classmethod
    def takes(cls, spec, tune):
        speed = spec.get("fly_speed", slowed(60))
        return 12.0 + (W + spec.get("sweep", 112 * SLOWDOWN)) / max(speed, 0.1)

    @property
    def top_max(self):
        """Its top at the top of its bob: what a jump onto it has to clear."""
        if self.state == "walk" and self.wings:
            return self.height + self.setting("bob")
        return self.lift + self.height

    def mind_the_edge(self):
        """Airborne while it has its wing: it doesn't walk off a drop."""
        if self.wings:
            return
        super().mind_the_edge()

    def v_over(self, t):
        if self.state != "walk" or not self.wings or t <= 0:
            return super().v_over(t)
        return (self._x_at(t) - self._x_at(0.0)) / t

    def _cx_at(self, t):
        if self.cx == self.cx_to:
            return self.cx
        step = self.setting("fly_speed") * t
        if abs(self.cx_to - self.cx) <= step:
            return self.cx_to
        return self.cx + (step if self.cx_to > self.cx else -step)

    def _x_at(self, t):
        return self._cx_at(t) + self.setting("sweep") / 2 * math.sin(
            2 * math.pi * (self.t + t) / self.setting("period")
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
        if self.state == "walk" and self.wings:
            self.t += dt
            self.cx = self._cx_at(dt)
            self._place()
            if self.cx == self.cx_to:
                self.walked = 999.0  # there: he comes for it

    def _stomped(self):
        self.wings, self.still, self.lift = False, False, 0.0
        super()._stomped()
