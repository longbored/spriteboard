"""Enemies that come up out of the floor and go back down: a Rocky Wrench out of its
hatch in an airship's deck, and Wendy or Lemmy (or a puppet) out of a pipe."""

import random

from ...scene import GROUND_Y, W
from ..common import HERO_W, KICK_GAP, SAFE_GAP, STAND_MAX, STAND_MIN, frames, slowed
from ..settings import PANEL, Frames, Setting
from .base import SKIP, Enemy

WRENCH_LIFT = 2  # the wrench cell's bottom edge above the ground (its art sits 4 px up)


class Thrown:
    """What's thrown and goes on along the ground at a steady pace (dodge.first_hit asks
    where it is t s from now): a box w by h, bottom at lift, from x going at vx."""

    def __init__(self, x, vx, lift, w, h):
        self.x, self.vx, self.lift, self.w, self.h = x, vx, lift, w, h

    def box(self, t=0.0):
        x = self.x + self.vx * t
        return None if not -8 < x < W else (x, self.lift, self.w, self.h)


class RisesUp(Enemy):
    """Up out of the floor (only what's above it shows), and back down once stomped."""

    star_hits = False  # (the star doesn't reach it down there)
    SETTINGS = (
        Setting(
            "pop", 0.4, "s", "it takes to come up out of the floor (not checked against the game)"
        ),
    )

    @property
    def pop_time(self):
        return self.setting("pop")

    def start(self):
        self.state, self.timer, self.lift = "rise", 0.0, -float(self.height)

    def _shown(self, im):
        if self.lift < 0:
            # coming up out of (or going down into) the floor: only what's above it shows
            keep = im.height - round(-self.lift)
            return None if keep <= 0 else im.crop((0, 0, im.width, keep))
        return im

    @property
    def gone(self):
        if self.state == "hide":
            return self.timer >= self.pop_time
        if self.state != "walk":
            return False
        return super().gone


class RockyWrench(RisesUp):
    """A Rocky Wrench (SMB3): up out of the hatch in the airship's deck, aims, throws a
    spinning wrench along the ground (the hero hops it), then ducks back down its hatch
    and goes once the wrench is gone (SMB3: he stays down 64 frames, then pops up again)."""

    BEHAVIORS = ("wrench",)
    FRAMES = (
        Frames("duck", "ducking into its hatch", need=True, many=False),
        Frames("aim", "aiming", need=True, many=False),
        Frames("throw", "throwing: one pose, or its steps", need=True),
        Frames("wrench", "the wrench, spinning", need=True, many=True),
    )
    WATCHED = ("rise", "aim", "throw", "down")
    SETTINGS = (
        Setting(
            "pop",
            frames(22),
            "s",
            "it takes to come up out of the deck (SMB3: 1 px every 2 frames)",
        ),
        Setting("aim", 32, "frames", "it aims before it throws"),
        Setting("throw", 32, "frames", "it holds its throwing pose"),
        Setting(
            "duck", 16, "frames", "it ducks back down its hatch after a throw (SMB3: 1 px a frame)"
        ),
        Setting(
            "hide",
            64,
            "frames",
            "it stays down its hatch after a throw, before it goes (SMB3: 64 frames)",
        ),
        Setting("wrench_speed", slowed(60), "px/s", "its wrench, across"),
    )

    @property
    def wrench_speed(self):
        return self.setting("wrench_speed")

    @property
    def duck_time(self):
        return frames(self.setting("duck"))

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Up out of a hatch in the deck, a little way from the hero, facing him."""
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        hx = hero.x
        spots = [
            x
            for x in (hx - random.uniform(26, 38), hx + random.uniform(26, 38))
            if 0 <= x <= W - 16
        ]
        # (mid-panel, no hatch far enough off: he steps over to a side first)
        if not spots:
            scene.director.step_aside(kind, W - 16 if hx + 8 > W / 2 else 0)
            return None
        x = random.choice(spots)
        return cls(kind, frames, faces_left, x, 1 if hx > x else -1, "wrench", tune=scene.tune)

    def act(self, dt):
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / self.pop_time, 0.0)
            if self.timer >= self.pop_time:
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= frames(self.setting("aim")):
            self.state, self.timer = "throw", 0.0
            hand = self.x + (-4 if self.dir < 0 else 12)
            self.wrench = [hand, self.dir, 0.0]
        elif self.state == "throw" and self.timer >= frames(self.setting("throw")):
            # (the wrench is off on its own now)
            self.state, self.timer = "down", 0.0
        elif self.state == "down":
            self.lift = -self.height * min(self.timer / self.duck_time, 1.0)
        elif self.state == "hide":
            self.lift = -self.height * self.timer / self.pop_time
        if self.wrench:
            w = self.wrench
            w[0] += w[1] * self.wrench_speed * dt
            w[2] += dt
            if not -8 < w[0] < W:
                self.wrench = None

    @property
    def gone(self):
        if self.wrench:
            return False  # (it's still flying)
        if self.state == "down":
            return self.timer >= self.duck_time + frames(self.setting("hide"))
        return super().gone

    @property
    def wrench_threat(self):
        """The wrench as something to dodge (dodge.first_hit): along the ground, its art's
        bottom at lift 6 (4 px up its cell), 8 px tall and wide; None if there's none."""
        if not self.wrench:
            return None
        x, d, _ = self.wrench
        return Thrown(x, d * self.wrench_speed, WRENCH_LIFT + 4, 8, 8)

    def response(self, hero):
        if self.wrench and self.state == "down":
            # ducked, its wrench still coming
            return "watch_it"
        return super().response(hero)

    def stomp(self):
        self.state, self.timer, self.still = "hide", 0.0, False  # back down its hatch

    @property
    def frame(self):
        if self.state in ("down", "hide") or (
            self.state == "rise" and self.timer < self.pop_time / 2
        ):
            return self.frames["duck"]
        if self.state == "aim":
            return self.frames["aim"]
        if self.state == "throw":
            throw = self.frames["throw"]  # one pose, or the throw's steps over its hold
            if isinstance(throw, list):
                step = int(self.timer / frames(self.setting("throw")) * len(throw))
                return throw[min(step, len(throw) - 1)]
            return throw
        return self.frames["walk"][0]

    def _draw_front(self, img):
        if self.wrench:
            wx, wd, age = self.wrench
            spin = self.frames["wrench"]
            w = spin[int(age / 0.08) % len(spin)]
            wim = w.get(wd > 0)
            img.paste(wim, (int(wx), GROUND_Y - WRENCH_LIFT - w.h), wim)


class Koopaling(RisesUp):
    """Wendy or Lemmy (SMW), or a puppet of one: up out of a pipe the hero isn't on,
    taunts him a while (or, if he's coming for her, waits to be stomped: `plan`) and
    goes back down; stomped, she shows she's hit and drops back in."""

    BEHAVIORS = ("pipe",)
    FRAMES = (
        Frames("hit", "hit, before dropping back down", many=True),
        Frames(
            "taunt_*",
            "a taunt (taunt_a, taunt_b...): one picked at random each time she comes up",
            many=True,
        ),
    )
    FLAGS = (
        Setting(
            "side_on",
            (),
            "groups",
            "taunts the sheet draws side-on, facing left: they turn to face him",
            options=("taunt_",),
        ),
    )
    DIFFERS = (
        "She goes down with one stomp.",
        "She plays her taunt over for as long as she's up; in the game she plays it once (64 "
        "frames) and goes back down.",
    )
    # Each taunt as the game plays it (SMWDisX DATA_03CD37, one row a taunt): 16 steps of
    # `taunt_anim` frames (64 frames), each the frame of the taunt's group to show, in the
    # order they're shown (the game counts its timer down through the row). Most hold their
    # first pose a while, do their business, and hold again; looped, the holds join up.
    # The sheet's Taunt A-G as the game's rows 0-5 and 7 (its row 6 isn't on the sheet).
    TAUNT_STEPS = {
        "taunt_a": (0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0),
        "taunt_b": (0, 0, 0, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 0, 0, 0),
        "taunt_c": (0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0),
        "taunt_d": (0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0),
        "taunt_e": (0, 0, 0, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0),
        "taunt_f": (1, 1, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0),
        "taunt_g": (1, 1, 1, 1, 0, 1, 2, 1, 0, 1, 2, 1, 0, 0, 0, 0),
    }
    SETTINGS = (
        Setting(
            "up",
            2.5,
            "s",
            "she's up out of the pipe before going back down (twice that if he's coming for her)",
            game=PANEL,
        ),
        Setting(
            "hit_time",
            frames(80),
            "s",
            "she shows she's hit before dropping back in (a puppet: 31 frames)",
        ),
        Setting(
            "hit_step",
            0,
            "frames",
            "each of her hit frames, once, the last held (a puppet: 8, SMW's "
            "squashing it in steps); 0 spreads them over hit_time",
        ),
        Setting(
            "taunt_anim",
            4,
            "frames",
            "a step of a taunt (TAUNT_STEPS: most poses are held several steps)",
        ),
    )

    def response(self, hero):
        if self.state != "walk":
            return "watch_facing"  # coming up, taunting him, hit or going back down
        return super().response(hero)

    def start(self):
        self.taunt = None  # her taunt, while she's up
        super().start()
        self.plan = random.choice(("stomp", "wait"))  # what the hero does about her

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Up out of a pipe he isn't on at all."""
        if scene.hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        pipes = scene.stage.free_pipes(scene.hero.x)
        if not pipes:
            # he's on (or by) every pipe in view: step over to leave one clear, then she comes
            spot = scene.stage.spot_by_a_pipe(scene.hero.x, 5)
            if spot is None:
                scene.director.try_later()
                return None
            scene.director.step_aside(kind, spot)
            return None
        x, w = random.choice(pipes)
        return cls(
            kind,
            frames,
            False,
            x + w / 2 - frames["walk"][0].w / 2,
            cls._toward(scene, x + w / 2),
            "pipe",
            tune=scene.tune,
        )

    @classmethod
    def sync_rank(cls, behavior):
        return 2

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """Up out of a pipe a jump away from him, in time to be stomped on the minute."""
        hero = scene.hero
        pipes = scene.stage.free_pipes(scene.hero.x, near=(4, SAFE_GAP + 6))
        if not pipes:
            # Step over to a jump away from a pipe first (or, with none, the clock catches up).
            spot = scene.stage.spot_by_a_pipe(scene.hero.x, 10)
            if spot is None:
                return SKIP
            if hero.state == "idle":
                hero.step_to(spot)
            return None
        if (
            left
            > cls.setting_in(frames, scene.tune, "pop")
            + hero.contact_time(frames["walk"][0].h)
            + 0.6
            or hero.state != "idle"
        ):
            return None
        x, w = random.choice(pipes)
        e = cls(
            kind,
            frames,
            False,
            x + w / 2 - frames["walk"][0].w / 2,
            cls._toward(scene, x + w / 2),
            "pipe",
            tune=scene.tune,
        )
        e.plan = "stomp"
        return e

    def act(self, dt):
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / self.pop_time, 0.0)
            if self.timer >= self.pop_time:
                taunts = [k for k in self.frames if k.startswith("taunt_")]
                self.taunt = random.choice(taunts) if taunts else None
                self.timer = 0.0
                if self.plan == "stomp":
                    # the hero comes for her
                    self.state, self.still, self.walked = "walk", True, 999.0
                else:
                    self.state = "taunt"
        elif self.state in ("taunt", "walk") and self.timer >= self.setting("up") * (
            2 if self.state == "walk" else 1
        ):
            self.state, self.timer, self.still = "hide", 0.0, False
        elif self.state == "hit" and self.timer >= self.setting("hit_time"):
            self.state, self.timer = "hide", 0.0
        elif self.state == "hide":
            # (SMW: down twice as fast as up)
            self.lift = -self.height * min(self.timer / (self.pop_time / 2), 1.0)

    def stomp(self):
        self.state, self.timer, self.still = "hit", 0.0, False  # hit, then back down the pipe

    def _bounce_off(self, hero):
        """Off her and down clear of her hit pose, which is wider than she stands (else
        he'd come down inside it): the side he came from, if there's room."""
        if hero.away is not None:
            return
        hit = self.frames.get("hit") or [self.frame]
        mid, half = self.x + self.frames["walk"][0].w / 2, max(f.w for f in hit) / 2 + KICK_GAP
        sides = [mid + half, mid - half - HERO_W]
        if hero.ground_x + HERO_W / 2 < mid:
            sides.reverse()
        hero.away = next((x for x in sides if STAND_MIN <= x <= STAND_MAX), sides[0])

    @staticmethod
    def _toward(scene, x):
        """Which way she faces, up out of a pipe at x: toward him."""
        return 1 if scene.hero.x + 8 > x else -1

    def _flipped(self):
        # Most of her frames face out of the screen and are drawn as they are; the
        # side-on taunts ("side_on": the sheet draws them facing left) turn to face him.
        return (
            self.taunt in self.spec.get("side_on", ())
            and self.state in ("taunt", "walk")
            and self.dir > 0
        )

    @property
    def frame(self):
        if self.hit and "hit" in self.frames:
            hit = self.frames["hit"]
            step = (
                frames(self.setting("hit_step"))
                if self.setting("hit_step")
                else self.setting("hit_time") / len(hit)
            )
            return (
                hit[min(int(self.timer / step), len(hit) - 1)] if self.state == "hit" else hit[-1]
            )
        if self.taunt and self.state in ("taunt", "walk"):
            seq = self.frames[self.taunt]
            # (from the start of her taunt)
            k = int(self.timer / frames(self.setting("taunt_anim")))
            steps = self.TAUNT_STEPS.get(self.taunt)
            return seq[(steps[k % len(steps)] if steps else k) % len(seq)]
        return self.frames["walk"][0]
