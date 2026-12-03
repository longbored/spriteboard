"""Enemies that come up out of the floor and go back down: a Rocky Wrench out of its
hatch in an airship's deck, and Wendy or Lemmy (or a puppet) out of a pipe."""
import random

from ...scene import GROUND_Y, W
from ..common import SAFE_GAP, frames, slowed
from .base import SKIP, Enemy

# A Rocky Wrench pops up out of a hatch in the airship's deck, throws a
# spinning wrench along at chest height, which the hero hops over, and then
# just sits there until the hero stomps it back down its hatch.
POP_TIME = 0.4           # s to come up out of a pipe (a Koopaling; not checked against SMW)
WRENCH_POP = frames(22)  # a Rocky Wrench up out of the deck (SMB3: 1 px every 2 frames)
AIM_TIME = frames(32)    # before it throws (SMB3: 32 frames)
THROW_TIME = frames(32)  # it holds the throwing pose (SMB3: 32 frames)
WRENCH_SPEED = slowed(60)    # 14 (SMB3: 1 px a frame)
WRENCH_LIFT = 2       # the wrench cell's bottom edge above the ground (its art sits 4 px up)
# Wendy (or a puppet of her) rises out of a pipe the hero isn't on (Wendy's
# castle), taunts him for a while (a puppet just stands there) and goes back
# down, unless he stomps her first.
PIPE_UP = 2.5         # s up out of the pipe before going back down
PIPE_HIT = 1.2        # s showing she's hit before dropping back in (SMW: 80 frames)
TAUNT_FRAME = frames(4)    # a taunt, per frame (SMW: 4 frames each)


class RisesUp(Enemy):
    """Up out of the floor (only what's above it shows), and back down once stomped."""
    pop_time = POP_TIME   # s to come up out of the floor
    star_hits = False     # (the star doesn't reach it down there)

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
    """A Rocky Wrench (SMB3): up out of the hatch, aims, throws a spinning wrench along
    at chest height (the hero hops it), then waits to be stomped back down."""
    BEHAVIOURS = ("wrench",)
    WATCHED = ("rise", "aim", "throw", "wait")
    pop_time = WRENCH_POP
    wrench_speed = WRENCH_SPEED

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Up out of a hatch in the deck, a little way from the hero, facing him."""
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        hx = hero.x
        spots = [x for x in (hx - random.uniform(26, 38), hx + random.uniform(26, 38)) if 0 <= x <= W - 16]
        if not spots:                       # (mid-panel, no hatch far enough off: he steps over to a side first)
            scene.step_aside(kind, W - 16 if hx + 8 > W / 2 else 0)
            return None
        x = random.choice(spots)
        return cls(kind, frames, faces_left, x, 1 if hx > x else -1, "wrench", tune=scene.tune)

    def act(self, dt):
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / self.pop_time, 0.0)
            if self.timer >= self.pop_time:
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= AIM_TIME:
            self.state, self.timer = "throw", 0.0
            hand = self.x + (-4 if self.dir < 0 else 12)
            self.wrench = [hand, self.dir, 0.0]
        elif self.state == "throw" and self.timer >= THROW_TIME:
            self.state, self.timer = "wait", 0.0
        elif self.state == "wait" and self.wrench is None:
            self.state, self.still, self.walked = "walk", True, 999.0   # the hero comes for it now
        elif self.state == "hide":
            self.lift = -self.height * self.timer / self.pop_time
        if self.wrench:
            w = self.wrench
            w[0] += w[1] * WRENCH_SPEED * dt
            w[2] += dt
            if not -8 < w[0] < W:
                self.wrench = None

    @property
    def wrench_box(self):
        if not self.wrench:
            return None
        return self.wrench[0], WRENCH_LIFT + 4, WRENCH_LIFT + 12

    def stomp(self):
        self.state, self.timer, self.still = "hide", 0.0, False    # back down its hatch

    @property
    def frame(self):
        if self.state == "hide" or (self.state == "rise" and self.timer < self.pop_time / 2):
            return self.frames["duck"]
        if self.state == "aim":
            return self.frames["aim"]
        if self.state == "throw":
            return self.frames["throw"]
        return self.frames["walk"][0]

    def _draw_front(self, img, light):
        if self.wrench:
            wx, wd, age = self.wrench
            spin = self.frames["wrench"]
            w = spin[int(age / 0.08) % len(spin)]
            wim = w.get(wd > 0, light)
            img.paste(wim, (int(wx), GROUND_Y - WRENCH_LIFT - w.h), wim)


class Koopaling(RisesUp):
    """Wendy or Lemmy (SMW), or a puppet of one: up out of a pipe the hero isn't on,
    taunts him a while (or, if he's coming for her, waits to be stomped: `plan`) and
    goes back down; stomped, she shows she's hit and drops back in."""
    BEHAVIOURS = ("pipe",)

    def response(self, hero):
        if self.state != "walk":
            return "watch_facing"                  # coming up, taunting him, hit or going back down
        return super().response(hero)

    def start(self):
        self.taunt = None                                     # her taunt, while she's up
        super().start()
        self.plan = random.choice(("stomp", "wait"))      # what the hero does about her

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Up out of a pipe he isn't on at all."""
        if scene.hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        pipes = scene._free_pipes()
        if not pipes:
            # he's on (or by) every pipe in view: step over to leave one clear, then she comes
            spot = scene._clear_of_a_pipe()
            if spot is None:
                scene.try_later()
                return None
            scene.step_aside(kind, spot)
            return None
        x, w = random.choice(pipes)
        return cls(kind, frames, False, x + w / 2 - frames["walk"][0].w / 2, cls._toward(scene, x + w / 2), "pipe",
                   tune=scene.tune)

    @classmethod
    def sync_rank(cls, behaviour):
        return 2

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        """Up out of a pipe a jump away from him, in time to be stomped on the minute."""
        hero = scene.hero
        pipes = scene._free_pipes(near=(4, SAFE_GAP + 6))
        if not pipes:
            # Step over to a jump away from a pipe first (or, with none, the clock catches up).
            spot = scene._pipe_spot()
            if spot is None:
                return SKIP
            if hero.state == "idle":
                hero.step_to(spot)
            return None
        if left > POP_TIME + scene.tune.contact_time(frames["walk"][0].h, hero.clearance) + 0.6 or hero.state != "idle":
            return None
        x, w = random.choice(pipes)
        e = cls(kind, frames, False, x + w / 2 - frames["walk"][0].w / 2, cls._toward(scene, x + w / 2), "pipe",
                tune=scene.tune)
        e.plan = "stomp"
        return e

    def act(self, dt):
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / POP_TIME, 0.0)
            if self.timer >= POP_TIME:
                taunts = [k for k in self.frames if k.startswith("taunt_")]
                self.taunt = random.choice(taunts) if taunts else None
                self.timer = 0.0
                if self.plan == "stomp":
                    self.state, self.still, self.walked = "walk", True, 999.0   # the hero comes for her
                else:
                    self.state = "taunt"
        elif self.state in ("taunt", "walk") and self.timer >= PIPE_UP * (2 if self.state == "walk" else 1):
            self.state, self.timer, self.still = "hide", 0.0, False
        elif self.state == "hit" and self.timer >= PIPE_HIT:
            self.state, self.timer = "hide", 0.0
        elif self.state == "hide":
            self.lift = -self.height * min(self.timer / (POP_TIME / 2), 1.0)   # (SMW: down twice as fast as up)

    def stomp(self):
        self.state, self.timer, self.still = "hit", 0.0, False     # hit, then back down the pipe

    @staticmethod
    def _toward(scene, x):
        """Which way she faces, up out of a pipe at x: toward him."""
        return 1 if scene.hero.x + 8 > x else -1

    def _flipped(self):
        # Most of her frames face out of the screen and are drawn as they are; the
        # side-on taunts ("side_on": the sheet draws them facing left) turn to face him.
        return self.taunt in self.spec.get("side_on", ()) and self.state in ("taunt", "walk") and self.dir > 0

    @property
    def frame(self):
        if self.hit and "hit" in self.frames:
            hit = self.frames["hit"]
            return hit[min(int(self.timer / (PIPE_HIT / len(hit))), len(hit) - 1)] \
                if self.state == "hit" else hit[-1]
        if self.taunt and self.state in ("taunt", "walk"):
            seq = self.frames[self.taunt]
            return seq[int(self.anim / TAUNT_FRAME) % len(seq)]
        return self.frames["walk"][0]
