"""Enemies that come up out of the floor and go back down: a Rocky Wrench out of its
hatch in an airship's deck, and Wendy or Lemmy (or a puppet) out of a pipe."""
import random

from ...scene import GROUND_Y, W
from ..common import *  # noqa: F401,F403
from .base import Enemy


class RisesUp(Enemy):
    """Up out of the floor (only what's above it shows), and back down once stomped."""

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
            return self.timer >= POP_TIME
        if self.state != "walk":
            return False
        return super().gone


class RockyWrench(RisesUp):
    """A Rocky Wrench (SMB3): up out of the hatch, aims, throws a spinning wrench along
    at chest height (the hero hops it), then waits to be stomped back down."""
    BEHAVIOURS = ("wrench",)

    def act(self, dt):
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / POP_TIME, 0.0)
            if self.timer >= POP_TIME:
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
            self.lift = -self.height * self.timer / POP_TIME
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
        if self.state == "hide" or (self.state == "rise" and self.timer < POP_TIME / 2):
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

    def start(self):
        self.taunt = None                                     # her taunt, while she's up
        super().start()
        self.plan = random.choice(("stomp", "wait"))      # what the hero does about her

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
