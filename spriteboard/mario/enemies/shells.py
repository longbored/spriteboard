"""Walkers a stomp changes rather than squashes: a shell to kick (a Buzzy Beetle, a
masked Koopa), a Koopa that slides out of its shell (SMW), a Galoomba (or Bob-omb,
or Mechakoopa) flipped on its back, and a Rex squashed small. The factory picks one
from the theme entry: "shell" frames, "naked_walk" frames, "stomped": "flip" or
"shrink"."""
import random

from PIL import ImageOps

from ...scene import GROUND_Y, H, W
from ..common import KICK_GAP, KICK_REACH, SAFE_GAP, SLOWDOWN, arc, edge_gap, fit_height, frames, game_rise, launch, rising, slowed
from .base import arrive_a_way_off
from .walkers import Walker

# A Koopa out of its shell (SMW). It slides out of its shell, slowing to a stop (SMW:
# out at 4 px a frame, slowing by 2/16 px a frame each frame: 32 frames; on ice by
# 1/16, so twice as long).
NAKED_SLIDE = 32 / 60  # s
NAKED_SLIDE_SPEED = slowed(240)  # 56: at first, out from under the hero
NAKED_DAZE = 1.4      # s it then sits dazed (SMW: 127 frames; a blue one only 32)
CATCH_HOLD = 0.5      # s a blue shell-less Koopa holds a shell it's caught under its foot (SMW: 32 frames)
KICK_BACK = 0.35      # s it shows its kick as it sends the shell back
NAKED_HOP = game_rise(0x20, 3)  # 10.7 px: its hop as it comes round, and into its shell (SMW: 2 px a frame up)
NAKED_BACK = 0.7      # how often it walks back to its shell (else off)
NAKED_FRAME = frames(8)    # a Koopa out of its shell, per frame
# A Rex (SMW) takes two stomps: the first squashes it (SHRINK_TIME in between)
# into a small Rex that walks on faster; the second flattens it.
SHRINK_TIME = 0.25
SMALL_SPEED = 2.0     # times ENEMY_SPEED, for a squashed Rex (SMW: 60 px/s against 30)
SMALL_FRAME = frames(4)    # a squashed Rex's quicker steps


class Shelled(Walker):
    """Stomped, it's a shell (a Buzzy Beetle, a masked Koopa) that he kicks away."""

    def _stomped(self):
        self.state = "shell"

    def kick(self, direction):
        self.state, self.dir = "slide", direction

    @property
    def frame(self):
        if self.state == "fall" and getattr(self, "star_shell", False):
            return self.frames["shell"]
        if self.state == "slide" and "spin" in self.frames:
            spin = self.frames["spin"]
            return spin[int(self.anim / self.tune.SHELL_FRAME) % len(spin)]
        if self.state in ("shell", "slide"):
            return self.frames["shell"]
        return super().frame


class Koopa(Shelled):
    """A Koopa (SMW): stomped, it slides out of its shell, sits dazed, then walks back
    and hops in (a whole Koopa again) or walks off; a kicked shell knocks it out. A
    blue one catches a shell coming at it and kicks it back."""

    always_kick = False   # the hero always kicks its shell at it (a red Paratroopa's, once it's a Koopa)

    def response(self, hero):
        n = self.naked
        if self.state == "shell" and n:
            if n["state"] in ("catch", "kick"):
                return "watch_catch"                # a blue Koopa's got it under its foot
            if n["state"] != "dead" and not hero.hurry and (
                    not self.kick_plan
                    or (abs(self.x - hero.x) > KICK_REACH and edge_gap(hero.x, n["x"], 16) < SAFE_GAP
                        and (n["x"] - self.x) * (hero.x - self.x) > 0)):   # (on his side of it)
                return "let_back_in"                 # the Koopa that came out of it
        return super().response(hero)

    @property
    def koopa(self):
        """The Koopa out of its shell: (x, what it's doing), or None."""
        return (self.naked["x"], self.naked["state"]) if self.naked else None

    @property
    def spin_jump(self):
        return None if self.always_kick else super().spin_jump

    def start(self):
        super().start()
        self.naked = None                                     # out of its shell: where it is and what it's doing
        self.reentered = False                                # ...that's been back in it once
        self.kick_plan = True                                 # ...whether the hero kicks its shell at it

    def _stomped(self):
        if "naked_walk" in self.frames and self.state == "walk":
            # out of its shell it slides, away from the hero
            away = self.hero_dir                     # on, away from him (he bounces back the way he came)
            self.state = "shell"
            self.naked = {"x": self.x, "dir": away, "state": "slide", "t": 0.0, "lift": 0.0, "vy": 0.0}
            self.kick_plan = self.always_kick or random.random() < 0.5   # does the hero kick its shell at it?
            return
        super()._stomped()

    def _bounce_off(self, hero):
        n = self.naked
        if n and n["state"] == "slide":
            # Out of its shell it slides on, away from him; he bounces back the way he
            # came, down just beside the shell (he steps back if the Koopa comes back to it).
            side = 1 if hero.ground_x > self.x else -1
            n["dir"] = -side
            hero.away = self.x + 16 + KICK_GAP if side > 0 else self.x - 16 - KICK_GAP
            return
        super()._bounce_off(hero)

    def kicked_by(self, hero):
        """At the Koopa that came out of it if that's about, else away from him."""
        if self.naked and self.naked["state"] != "dead":
            self.kick(1 if self.naked["x"] > self.x else -1)
        else:
            super().kicked_by(hero)

    def star_hit(self, direction):
        super().star_hit(direction)
        self.naked = None

    def update(self, dt):
        super().update(dt)
        if self.naked:
            self._update_naked(dt)

    def _update_naked(self, dt):
        """Out of its shell: slides out (behind the hero), then walks back and hops in
        (it's a whole Koopa again) or walks off; a kicked shell knocks it out."""
        n = self.naked
        n["t"] += dt
        speed = (self.speed or self.tune.ENEMY_SPEED) * self.pace
        if n["state"] == "slide":
            f = min(n["t"] / (NAKED_SLIDE * (2 if self.slippery else 1)), 1.0)
            n["x"] += n["dir"] * NAKED_SLIDE_SPEED * (1 - f) * dt
            # (it stops short of the edge, in view; never pulled back past where it started)
            if n["dir"] > 0:
                n["x"] = min(n["x"], max(W - 12.0, n.setdefault("x0", self.x)))
            else:
                n["x"] = max(n["x"], min(-4.0, n.setdefault("x0", self.x)))
            if f >= 1:
                n["state"], n["t"] = "dazed", 0.0
        elif n["state"] == "dazed":
            if n["t"] >= NAKED_DAZE * self.spec.get("daze", 1):     # a blue one comes to quicker
                n["state"] = "back" if not self.reentered and random.random() < NAKED_BACK else "away"
                n["t"], n["hop"] = 0.0, self.spec.get("daze", 1) == 1   # it hops as it comes round (not a blue one)
                if n["state"] == "back" and self.state == "shell":
                    n["dir"] = 1 if self.x > n["x"] else -1
        elif n["state"] == "back":
            if self.state == "shell":
                n["dir"] = 1 if self.x > n["x"] else -1
                if abs(n["x"] - self.x) < 10:
                    n["state"], n["t"], n["from"] = "hop_in", 0.0, n["x"]   # it jumps into its shell
                else:
                    n["x"] += n["dir"] * speed * dt
            else:
                n["x"] += n["dir"] * speed * dt
        elif n["state"] == "hop_in":
            f = min(n["t"] / self.hop_time(NAKED_HOP), 1.0)
            n["x"] = n["from"] + (self.x - n["from"]) * f
            n["lift"] = NAKED_HOP * arc(f)
            if f >= 1:
                # in it, and off it goes again as a whole Koopa, facing him (as in the game)
                toward = n["dir"] if self.hero_x is None else (1 if self.hero_x > self.x else -1)
                self.state, self.dir, self.naked, self.reentered = "walk", toward, None, True
                return
        elif n["state"] == "away":
            n["x"] += n["dir"] * speed * dt
        if n["state"] in ("back", "away") and n.get("hop"):
            f = n["t"] / self.hop_time(NAKED_HOP)
            n["lift"] = NAKED_HOP * arc(f)
            if f >= 1:
                n["hop"], n["lift"] = False, 0.0
        elif n["state"] == "dead":
            n["x"] += n["dir"] * self.tune.KNOCK_SPEED * dt
            n["vy"] = self.fall(n["vy"], dt)
            n["lift"] += n["vy"] * dt
            if n["lift"] < -(H - GROUND_Y) - 16:
                self.naked = None
                return
        if (self.spec.get("catches") and self.state == "slide" and not n.get("caught")
                and n["state"] in ("dazed", "back", "away") and (n["x"] - self.x) * self.dir > 0
                and abs(n["x"] - self.x) < 18):
            # A blue one stops the shell coming at it under its foot, then kicks it back
            n["state"], n["t"], n["caught"], n["lift"], n["hop"] = "catch", 0.0, True, 0.0, False
            n["dir"] = -self.dir
            self.state, self.x = "shell", n["x"] - self.dir * 14
            return
        if n["state"] == "catch" and n["t"] >= CATCH_HOLD:
            n["state"], n["t"] = "kick", 0.0
            self.state, self.dir = "slide", n["dir"]       # back the way it came, at him
        elif n["state"] == "kick" and n["t"] >= KICK_BACK:
            n["state"], n["t"], n["dir"] = "away", 0.0, -n["dir"]   # and off it goes the other way
        if self.state == "slide" and n["state"] not in ("dead", "catch", "kick") and abs(n["x"] - self.x) < 14:
            # knocked out by its own shell: flipped over, up and off the bottom, carried along the shell's way
            n["state"], n["vy"], n["lift"], n["dir"] = "dead", launch(fit_height(self.tune.KNOCK_RISE, self.height), self.gravity), 0.0, self.dir
        if n["state"] in ("away", "back") and not -18 < n["x"] < W + 2:
            self.naked = None

    @property
    def gone(self):
        return not self.naked and super().gone

    def _draw_behind(self, img, light):
        super()._draw_behind(img, light)
        if not self.naked:
            return
        n = self.naked
        if n["state"] == "slide" and "naked_skid" in self.frames:
            seq = [self.frames["naked_skid"]]     # lying flat as it slides out
        elif n["state"] in ("catch", "kick") and "naked_kick" in self.frames:
            seq = [self.frames["naked_kick"]] if n["state"] == "kick" else self.frames["naked_walk"][:1]
        elif n["state"] in ("slide", "dazed", "dead"):
            seq = self.frames["naked_slide"]      # sitting, dazed
        else:
            seq = self.frames["naked_walk"]
        f = seq[int(n["t"] / NAKED_FRAME) % len(seq)]
        im = f.get(n["dir"] > 0 if self.faces_left else n["dir"] < 0, light)
        if n["state"] == "dead":
            im = ImageOps.flip(im)
        img.paste(im, (int(n["x"] + (16 - f.w) / 2), round(GROUND_Y - n["lift"] - f.h)), im)


class Galoomba(Walker):
    """A Galoomba (SMW), a Bob-omb, a Mechakoopa: stomped, it's flipped on its back,
    feet kicking, and he kicks it away in an arc."""

    def start(self):
        super().start()
        self.upside = False                                   # on its back
        self.throw_vx = None                                  # a kicked Bob-omb: so it lands at the far end

    def _stomped(self):
        self.state, self.upside = "shell", True          # on its back, to be kicked like a shell

    def kick(self, direction):
        self.throw(direction)

    @property
    def frame(self):
        if self.upside and self.state != "boom":       # still trying to walk, feet in the air
            flipped = self.frames["flipped"]
            return flipped[int(self.anim / self.step_time) % len(flipped)]
        return super().frame


# A Bob-omb (SMW): stomped, its fuse is lit (255 frames); kicked, it goes on burning,
# and it goes off wherever it is when the fuse runs out (the explosion: 64 frames,
# BOOM_TIME). (A Bob-omb left walking lights its own after 255 frames in the game;
# here he always deals with it first.)
BOMB_FUSE = frames(255)


class BobOmb(Galoomba):
    """A Bob-omb: as a Galoomba, but stomped, its fuse is lit. He kicks it away to the
    far end of the panel, where it lies kicking its feet till it goes off."""
    WATCHED = ("lying", "boom")

    def start(self):
        super().start()
        self.fuse = None                                      # s left to burn, once lit

    def _stomped(self):
        super()._stomped()
        self.fuse = BOMB_FUSE

    def kick(self, direction):
        super().kick(direction)
        # so it comes down at the far end of the panel, well away from him
        land = W - 16.0 if direction > 0 else 0.0           # (all of it in view: it lies there a while)
        self.throw_vx = direction * abs(land - self.x) / (2 * self.vy / self.gravity)

    def act(self, dt):
        super().act(dt)
        if self.state == "thrown" and self.lift <= 0 and self.vy < 0:
            self.state, self.lift, self.vy = "lying", 0.0, 0.0      # down, on its back, still burning
        if self.fuse is not None and self.state != "boom":
            self.fuse -= dt
            if self.fuse <= 0:
                self.state, self.timer, self.lift = "boom", 0.0, self.lift - 28.0    # it goes off


# Parachuting (SMW's Para-Goomba and Para-Bomb): it floats down, 1 px every 2 frames,
# swinging (its swing goes 0..15 and back, a step every 2 frames; across at up to 14/16
# px a frame, slowed), a way off from the hero; landed, it's a Galoomba or a Bob-omb.
PARA_FALL = rising(8)                       # 21 px/s down
PARA_SWING = (0, 2, 4, 6, 8, 10, 12, 14, 14, 12, 10, 8, 6, 4, 2, 0)   # 1/16 px a frame across
PARA_GAP = (24, 40)                         # px from him it comes down


class Parachuting:
    """Floats down on its parachute, swinging, then walks at him (mixed into the class
    of what it is once it lands)."""

    @classmethod
    def sync_rank(cls, behaviour):
        return None

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        e = arrive_a_way_off(cls, scene, kind, frames, faces_left, behaviour, PARA_GAP)
        if e is not None:
            e.state, e.lift, e.swing_t = "float", float(GROUND_Y), 0.0
        return e

    def act(self, dt):
        if self.state == "float":
            self.swing_t += dt
            n = int(self.swing_t * 30)               # a swing step every 2 frames
            p, back = n % 16, (n // 16) % 2
            vx = PARA_SWING[p] / 16 * 60 * SLOWDOWN * (-1 if back else 1)
            self.x += vx * dt
            self.lift -= PARA_FALL * dt
            if self.lift <= 0:
                # down: off with the parachute, and at him
                self.state, self.lift, self.walked = "walk", 0.0, 999.0
                self._face_hero()
            return
        super().act(dt)

    @property
    def frame(self):
        if self.state == "float":
            n = int(self.swing_t * 30)
            p = n % 16 if (n // 16) % 2 == 0 else 15 - n % 16
            return self.frames["parachute"][p // 2]
        return super().frame


class ParaGaloomba(Parachuting, Galoomba):
    BEHAVIOURS = ("parachute",)
    WATCHED = ("float",)


class ParaBobOmb(Parachuting, BobOmb):
    BEHAVIOURS = ("parachute",)
    WATCHED = ("float", "lying", "boom")


class Rex(Walker):
    """A Rex (SMW): the first stomp squashes it small, and it walks on quicker; the
    second flattens it."""

    def start(self):
        super().start()
        self.small = False                                    # stomped once: squashed, faster

    def _stomped(self):
        if not self.small:
            self.state, self.timer, self.small = "shrink", SHRINK_TIME, True
            self.height = self.frames["small"][0].h
        else:
            super()._stomped()

    def _bounce_off(self, hero):
        hero.rebound = self.state == "shrink"      # down again on its small self
        super()._bounce_off(hero)

    @property
    def rebound_on(self):
        return self.small and self.state in ("shrink", "walk")

    def star_hit(self, direction):
        super().star_hit(direction)
        self.small = False

    @property
    def v(self):
        if self.small and self.state == "walk" and not self.still:
            return self.tune.ENEMY_SPEED * SMALL_SPEED * self.pace * self.dir
        return super().v

    def act(self, dt):
        super().act(dt)
        if self.state == "shrink":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "walk"                 # on again, small and quicker

    @property
    def frame(self):
        if self.state == "shrink":
            return self.frames["shrink"]
        if self.small and self.state not in ("squished", "puff", "fall"):
            small = self.frames["small"]
            return small[int(self.anim / SMALL_FRAME) % len(small)]
        return super().frame
