"""Enemies that come up out of the floor and go back down: a Rocky Wrench out of its
hatch in an airship's deck, and a Koopaling (or its puppet) out of a pipe."""

import random

from ...scene import GROUND_Y, W
from .. import dice
from ..common import HERO_W, KICK_GAP, SAFE_GAP, frames, slowed
from ..settings import PANEL, Frames, Setting
from .base import SKIP, Enemy, own_tune, spots_a_way_off, step_to_a_spot

HIT_FRAME = 4  # frames each of a Koopaling's hit frames shows (SMWDisX CODE_03CE2F)
WRENCH_LIFT = 2  # px of the wrench cell's bottom above the ground (its art sits 4 px up)


class Thrown:
    """A thrown box w by h, bottom at lift, from x going at vx (dodge.first_hit asks box(t))."""

    def __init__(self, x, vx, lift, w, h):
        self.x, self.vx, self.lift, self.w, self.h = x, vx, lift, w, h

    def box(self, t=0.0):
        x = self.x + self.vx * t
        return None if not -8 < x < W else (x, self.lift, self.w, self.h)


class RisesUp(Enemy):
    """Up out of the floor (only what's above it shows), and back down once stomped."""

    STAR_HITS = False  # the star doesn't reach it down there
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
            # only what's above the floor shows
            keep = im.height - round(-self.lift)
            return None if keep <= 0 else im.crop((0, 0, im.width, keep))
        return im

    @property
    def gone(self):
        if self.state == "hide":
            return self.timer >= self.pop_time
        if self.state not in ("walk", "fall"):  # (fall: the star)
            return False
        return super().gone


class RockyWrench(RisesUp):
    """A Rocky Wrench (SMB3): up out of a deck hatch, aims, throws a spinning wrench along the
    ground (the hero hops it), then ducks down and goes once the wrench is gone."""

    BEHAVIORS = ("wrench",)
    STAR_HITS = True  # up out of its hatch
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
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        hx = hero.x
        x0, x1 = scene.stage.ground

        def spots_from(at):
            # 26 to 38 px from him, left edge to left edge
            return [x for x in spots_a_way_off(at, 16, 10, 22) if x0 <= x + 8 <= x1]

        spots = spots_from(hx)
        # mid-panel, no hatch far enough off: he steps to a side first
        if not spots:
            step_to_a_spot(scene, kind, lambda at: bool(spots_from(at)))
            return None
        x = random.choice(spots)
        return cls(
            kind, frames, faces_left, x, 1 if hx > x else -1, "wrench", tune=own_tune(scene, frames)
        )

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
            return False  # still flying
        if self.state == "down":
            return self.timer >= self.duck_time + frames(self.setting("hide"))
        return super().gone

    @property
    def wrench_threat(self):
        """The wrench as a Thrown (art bottom at lift 6, 8 px square), or None."""
        if not self.wrench:
            return None
        x, d, _ = self.wrench
        return Thrown(x, d * self.wrench_speed, WRENCH_LIFT + 4, 8, 8)

    def response(self, hero):
        if self.wrench and self.state == "down":
            return "watch_it"
        return super().response(hero)

    def stomp(self):
        self.state, self.timer, self.still = "hide", 0.0, False

    @property
    def frame(self):
        if self.state in ("down", "hide") or (
            self.state == "rise" and self.timer < self.pop_time / 2
        ):
            return self.frames["duck"]
        if self.state == "aim":
            return self.frames["aim"]
        if self.state == "throw":
            throw = self.frames["throw"]  # one pose, or steps over its hold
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
    """A Koopaling (SMW) or its puppet: up out of a pipe, taunts or waits to be stomped
    (`plan`), and goes back down; stomped, it shows it's hit and drops in."""

    BEHAVIORS = ("pipe",)
    FRAMES = (
        Frames("hit", "hit, before dropping back down", many=True),
        Frames(
            "taunt_*",
            "a taunt (taunt_a, taunt_b...): one picked at random each time it comes up",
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
        "It goes down with one stomp.",
        "It plays its taunt over for as long as it's up; in the game it plays it once (64 "
        "frames) and goes back down.",
    )
    # Each taunt as the game plays it (SMWDisX DATA_03CD37, one row a taunt): 16 steps of
    # `taunt_anim` frames (64), each the frame of the taunt's group to show, in the order
    # shown (the game counts its timer down through the row). Its rows are the sheet's
    # taunts B, F, A, C, E, H, D and G.
    TAUNT_STEPS = {
        "taunt_a": (0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0),
        "taunt_b": (0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0),
        "taunt_c": (0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0),
        "taunt_d": (0, 0, 0, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0),
        "taunt_e": (0, 0, 0, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0),
        "taunt_f": (0, 0, 0, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 0, 0, 0),
        "taunt_g": (1, 1, 1, 1, 0, 1, 2, 1, 0, 1, 2, 1, 0, 0, 0, 0),
        "taunt_h": (1, 1, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0),
    }
    SETTINGS = (
        Setting(
            "up",
            2.5,
            "s",
            "it's up out of the pipe before going back down (twice that if he's coming for it)",
            game=PANEL,
        ),
        Setting(
            "hit_time",
            frames(80),
            "s",
            "it shows it's hit before dropping back in (a puppet: 31 frames)",
        ),
        Setting(
            "hit_step",
            0,
            "frames",
            "each of its hit frames, once, the last held (a puppet: 8, SMW's "
            "squashing it in steps); 0 shows them over and over, 4 frames each",
        ),
        Setting(
            "hit_up",
            None,
            "px",
            "of it over the pipe's mouth while it's hit, the rest hidden behind the pipe "
            "(none: all its hit frames show)",
            game=PANEL,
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
            return "watch_facing"
        return super().response(hero)

    def start(self):
        self.taunt = None  # while it's up
        super().start()
        self.plan = dice.pick("plan", ("stomp", "wait"))  # what the hero does about it

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        if scene.hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        pipes = scene.stage.free_pipes(scene.hero.x)
        if not pipes:
            # he's on or by every pipe in view: he steps over to leave one clear
            spot = scene.stage.spot_by_a_pipe(
                scene.hero.x, 5, (scene.hero.stand_min, scene.hero.stand_max)
            )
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
            tune=own_tune(scene, frames),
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
            # step to a jump away from a pipe first (with none, the clock catches up)
            spot = scene.stage.spot_by_a_pipe(
                scene.hero.x, 10, (scene.hero.stand_min, scene.hero.stand_max)
            )
            if spot is None:
                return SKIP
            if hero.state == "idle":
                hero.step_to(spot)
            return None
        if (
            left
            > cls.setting_in(frames, own_tune(scene, frames), "pop")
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
            tune=own_tune(scene, frames),
        )
        e.plan = "stomp"
        return e

    def act(self, dt):
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / self.pop_time, 0.0)
            if self.timer >= self.pop_time:
                taunts = [k for k in self.frames if k.startswith("taunt_")]
                self.taunt = dice.pick("taunt", taunts) if taunts else None
                self.timer = 0.0
                if self.plan == "stomp":
                    self.state, self.still, self.walked = "walk", True, 999.0
                else:
                    self.state = "taunt"
        elif self.state in ("taunt", "walk") and self.timer >= self.setting("up") * (
            2 if self.state == "walk" else 1
        ):
            self.state, self.timer, self.still = "hide", 0.0, False
        elif self.state == "hit":
            self.lift = -float(self._hidden)
            if self.timer >= self.setting("hit_time"):
                self.state, self.timer = "hide", 0.0
        elif self.state == "hide":
            # SMW: down twice as fast as up
            down = min(self.timer / (self.pop_time / 2), 1.0)
            self.lift = -self._hidden - (self.height if not self._hidden else self.hit_up) * down

    @property
    def hit_up(self):
        return self.setting("hit_up")

    @property
    def _hidden(self):
        """px of its hit frame behind the pipe."""
        return self.frame.h - self.hit_up if self.hit and self.hit_up else 0

    def stomp(self):
        self.state, self.timer, self.still = "hit", 0.0, False

    def _bounce_off(self, hero):
        """He lands clear of its hit pose, wider than it stands: the side he came from if room."""
        if hero.away is not None:
            return
        hit = self.frames.get("hit") or [self.frame]
        mid, half = self.x + self.frames["walk"][0].w / 2, max(f.w for f in hit) / 2 + KICK_GAP
        sides = [mid + half, mid - half - HERO_W]
        if hero.ground_x + HERO_W / 2 < mid:
            sides.reverse()
        hero.away = next((x for x in sides if hero.stand_min <= x <= hero.stand_max), sides[0])

    @staticmethod
    def _toward(scene, x):
        """Toward him."""
        return 1 if scene.hero.x + 8 > x else -1

    def _flipped(self):
        # Most frames face out of the screen; only the "side_on" taunts turn to face him.
        return (
            self.taunt in self.spec.get("side_on", ())
            and self.state in ("taunt", "walk")
            and self.dir > 0
        )

    @property
    def frame(self):
        """Its body, for his jumps and stomps: its walk frame, whatever width its taunt's frames
        are (the game's is the same box throughout); once hit, its hit frame."""
        if self.hit:
            return self._body_frame()
        return self.frames["walk"][0]

    @property
    def top_y(self):
        return GROUND_Y - self.lift - self._body_frame().h  # (drawn: the frame it shows)

    def _body_frame(self):
        if self.hit and "hit" in self.frames:
            hit = self.frames["hit"]
            if self.state != "hit":
                return hit[-1]
            once = self.setting("hit_step")
            k = int(self.timer / frames(once or HIT_FRAME))
            return hit[min(k, len(hit) - 1) if once else k % len(hit)]
        if self.taunt and self.state in ("taunt", "walk"):
            seq = self.frames[self.taunt]
            k = int(self.timer / frames(self.setting("taunt_anim")))
            steps = self.TAUNT_STEPS.get(self.taunt)
            return seq[(steps[k % len(steps)] if steps else k) % len(seq)]
        return self.frames["walk"][0]
