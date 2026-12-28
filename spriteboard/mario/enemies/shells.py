"""Walkers a stomp changes rather than squashes: Shelled (Buzzy Beetle, Koopa), Koopa (SMW,
slides out of its shell), Galoomba (and Bob-omb), and Rex. The factory picks one from the
theme entry: "shell" frames, "naked_walk" frames, "stomped": "flip" or "shrink"."""

import math
import random

from PIL import Image, ImageOps

from ...scene import GROUND_Y, H, W
from .. import dice
from ..common import (
    FPS,
    KICK_GAP,
    KICK_REACH,
    PANEL_FRAME,
    SAFE_GAP,
    SLOWDOWN,
    arc,
    edge_gap,
    fit_height,
    frames,
    game_rise,
    launch,
    rising,
    slowed,
)
from ..settings import PANEL, Frames, Setting, Tune
from .base import SKIP, arrive_a_way_off, on_floor, own_tune
from .walkers import Walker


class Shelled(Walker):
    """Stomped, it's a shell he kicks away. With a "wake" (SMB3's Koopas) it walks again."""

    FRAMES = (
        Frames(
            "shell",
            "its shell once stomped, lying still till he kicks it (with this group, a walker goes into its shell)",
            many=False,
        ),
        Frames("spin", "its shell spinning as it slides, kicked", many=True),
        Frames(
            "feet",
            "its left foot, poking out from under the shell as it's about to wake (SMB3; "
            "mirrored for the right)",
            many=False,
        ),
    )
    SETTINGS = (
        Setting(
            "wake",
            None,
            "frames",
            "a shell wakes this many frames after its stomp, a walker again, walking at him "
            "(SMB3: 414, the last 96 shaking); none: it stays a shell till kicked",
        ),
        Setting("shake", 96, "frames", "the last of those, when it shakes (SMB3: 96)"),
    )
    can_hold = True
    wake_left = None  # s till a shell wakes (None: it doesn't, or isn't one)

    def start(self):
        super().start()
        self.wake_left = None

    def _stomped(self):
        self.state = "shell"
        wake, shake = self.setting("wake"), self.setting("shake")
        # the game's timer: from $FF down to $60 a tick every 2 frames (318 frames), then a
        # tick a frame for the last $60 (prg000:C997), the shake, and at 0 it's up
        self.wake_left = None if wake is None else frames(wake - shake) + frames(shake)

    def act(self, dt):
        if self.state == "shell" and self.wake_left is not None:
            self.wake_left -= dt
            if self.wake_left <= 0:
                self._wake()

    @property
    def holds_for(self):
        return math.inf if self.wake_left is None else self.wake_left

    def _wake(self):
        """Faces him as it wakes (ObjectHeld_WakeUpDir, prg000:3431)."""
        self.wake_left, self.state = None, "walk"
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1

    def _shaking(self):
        """Drawn 1 px left on the game's frames where its wake timer's low bits are 2, 4 or 6
        (prg000:2267 sets Timer4 to Timer3 & 7 below $60, and D59F's LSR of 2, 4 or 6 leaves
        a 0 in carry for the SBC to take a px off)."""
        if (
            self.state != "shell"
            or self.wake_left is None
            or self.wake_left > frames(self.setting("shake"))
        ):
            return False
        return round(self.wake_left * FPS) & 7 in (2, 4, 6)

    def _body_dx(self, frame):
        return super()._body_dx(frame) - (1 if self._shaking() else 0)

    # The feet flicker faster as it nears waking: by its timer's 16s, the bit that shows
    # them (prg000:2143 PRG000_CAF1); none from $50 to $40, as $40-$4F lack bit 4.
    FEET_BITS = (0b10, 0b10, 0b100, 0b1000, 0b10000)

    def _feet_out(self):
        """Under $50 of its timer, when the bit for its 16s is set (PRG000_CBB4, prg000:2328)."""
        if self.state != "shell" or self.wake_left is None or "feet" not in self.frames:
            return False
        t = round(self.wake_left * FPS)
        return t < 0x50 and bool(t & self.FEET_BITS[t >> 4])

    def _draw_behind(self, img):
        """Feet: sprites after the shell's, so behind it, 3 px out each side (SUB/ADD #$03), at
        its bottom (+10, the foot in its 8x16 tile [I])."""
        super()._draw_behind(img)
        if not self._feet_out():
            return
        frame = self.frame
        x, y = int(self.x) + self._body_dx(frame), round(self.top_y) + frame.h
        foot = self.frames["feet"]
        left, right = foot.get(False), foot.get(True)
        img.paste(left, (x - 3, y - left.height), left)
        img.paste(right, (x + frame.w + 3 - right.width, y - right.height), right)

    def kick_reach(self, hero):
        """KICK_REACH from its left edge for a 16 px shell, more by a wider one's extra width, so
        he kicks it from beside it, not inside it."""
        return abs(self.x - hero.x) <= KICK_REACH + max(self.frame.w - 16, 0)

    def kick(self, direction):
        self.wake_left = None  # it slides, not wakes
        self.state, self.dir = "slide", direction

    @property
    def frame(self):
        if self.state == "fall" and getattr(self, "star_shell", False):
            return self.frames["shell"]
        if self.state == "slide" and "spin" in self.frames:
            spin = self.frames["spin"]
            return spin[int(self.anim / self.tune.SHELL_FRAME) % len(spin)]
        if self.state in ("shell", "held", "slide"):
            return self.frames["shell"]
        return super().frame


# A disco shell (SMW: a yellow Koopa back in a shell; bank_01 CODE_01965C, CODE_0198A9): it turns
# to face him every 32 frames, speeding up by 2/16 px a frame each frame to 2 px a frame, its
# palette changing every other frame. A stomp only bounces him off it (CODE_01A947), and fire
# and the cape can't hurt it; the star can.
DISCO_TOP = slowed(2 * FPS)
DISCO_ACCEL = slowed(2 / 16 * FPS * FPS)
DISCO_TURN = 32 / FPS
DISCO_HUES = (0, 90, 180, 270)
# The panel is too short for his usual jump over it: px over its top he jumps, and bounces
DISCO_OVER, DISCO_RISE = 2, 3
DISCO_ROOM = 30  # px (left edge to left edge) he needs from it as he lands, to time his next stomp  # (the game goes through all its sprite palettes)


def _hue_turned(im, degrees):
    """im with every color's hue turned `degrees` round the color wheel."""
    h, s, v = im.convert("RGB").convert("HSV").split()
    h = h.point(lambda x: (x + round(degrees * 256 / 360)) % 256)
    out = Image.merge("HSV", (h, s, v)).convert("RGBA")
    out.putalpha(im.getchannel("A"))
    return out


class Koopa(Shelled):
    """A Koopa (SMW): stomped, it slides out of its shell, sits dazed, then walks back and hops
    in or walks off; a kicked shell knocks it out. A blue one catches a shell and kicks it back;
    a yellow one makes its shell a flashing one that chases him."""

    FRAMES = (
        Frames(
            "naked_walk",
            "out of its shell, walking back to it or off (with this group, a walker is a Koopa that slides out of its shell)",
            many=True,
        ),
        Frames("naked_slide", "out of its shell, sitting dazed", many=True),
        Frames("naked_skid", "lying flat as it slides out of its shell", many=False),
        Frames("naked_kick", "kicking a shell back (SMW's blue Koopa)", many=False),
    )

    @property
    def can_hold(self):
        return not self.naked  # (else it's in the way, or coming back for it)

    # the hero always kicks its shell at it (a red Paratroopa's, once it's a Koopa)
    always_kick = False
    # SMW: it slides out at 4 px a frame, slowing by 2/16 px a frame each frame (32 frames;
    # on ice 1/16, twice as long).
    SETTINGS = (
        Setting(
            "slide_time", 32, "frames", "out of its shell, sliding to a stop (twice as long on ice)"
        ),
        Setting(
            "slide_speed", slowed(240), "px/s", "out of its shell, at first (out from under him)"
        ),
        Setting("daze", frames(127), "s", "it sits dazed (SMW's blue one: 32 frames)"),
        Setting("hop", game_rise(0x20, 3), "px", "its hop as it comes round, and into its shell"),
        Setting("go_back", 0.7, "chance", "it walks back to its shell (else off)", game=PANEL),
        Setting("naked_anim", 8, "frames", "a step of it out of its shell"),
        Setting(
            "catches",
            False,
            "flag",
            "it catches a shell coming at it under its foot and kicks it back (SMW's blue one)",
        ),
        Setting("catch_hold", frames(32), "s", "it holds a shell it's caught"),
        Setting("kick_back", 0.35, "s", "it shows its kick as it sends a shell back", game=PANEL),
        Setting(
            "disco",
            False,
            "flag",
            "back in, it makes its shell a flashing one that chases him, which a stomp only "
            "bounces him off (SMW's yellow one)",
        ),
        Setting(
            "disco_bounces",
            2,
            "bounces",
            "he bounces off a flashing shell this many times, then runs from it, off the panel",
            game=PANEL,
        ),
    )

    def response(self, hero):
        if self.state == "disco":
            return "bounce_disco"
        n = self.naked
        if self.state == "shell" and n:
            if n["state"] in ("catch", "kick"):
                return "watch_catch"  # a blue Koopa's got it under its foot
            if (
                n["state"] != "dead"
                and not hero.hurry
                and (
                    not self.kick_plan
                    or (
                        abs(self.x - hero.x) > KICK_REACH
                        and edge_gap(hero.x, n["x"], 16) < SAFE_GAP
                        and (n["x"] - self.x) * (hero.x - self.x) > 0
                    )
                )
            ):  # on his side of it
                return "let_back_in"
        return super().response(hero)

    @property
    def koopa(self):
        """(x, state) of the Koopa out of its shell, or None."""
        return (self.naked["x"], self.naked["state"]) if self.naked else None

    @property
    def spin_jump(self):
        return None if self.always_kick else super().spin_jump

    def start(self):
        super().start()
        self.naked = None  # the Koopa out of its shell: a dict of where it is and what it's doing
        self.reentered = False  # it's been back in once
        self.kick_plan = True  # whether the hero kicks its shell at it
        self.disco_v = self.disco_t = 0.0  # a flashing shell's speed (px/s, right), and age
        self.bounced = 0  # times he's bounced off it, flashing
        self._hued = {}

    @property
    def v(self):
        return self.disco_v if self.state == "disco" else super().v

    @property
    def steer_onto(self):
        return self.state == "disco" or super().steer_onto

    @property
    def rebound_on(self):
        return self.state == "disco"

    @property
    def jump_over_top(self):
        return DISCO_OVER if self.state == "disco" else None

    def _turn_back(self, direction):
        super()._turn_back(direction)
        self.disco_v = abs(self.disco_v) * direction

    def stomp(self):
        if self.state != "disco":  # (it only bounces him off)
            super().stomp()

    def act(self, dt):
        if self.state != "disco":
            super().act(dt)
            return
        before, self.disco_t = self.disco_t, self.disco_t + dt
        if int(self.disco_t / DISCO_TURN) != int(before / DISCO_TURN):
            self._face_hero()
        to = self.dir * DISCO_TOP
        step = DISCO_ACCEL * dt
        self.disco_v = (
            min(self.disco_v + step, to) if self.disco_v < to else max(self.disco_v - step, to)
        )

    def _stomped(self):
        if "naked_walk" in self.frames and self.state == "walk":
            away = self.hero_dir
            self.state = "shell"
            self.naked = {
                "x": self.x,
                "dir": away,
                "state": "slide",
                "t": 0.0,
                "lift": 0.0,
                "vy": 0.0,
            }
            self.kick_plan = self.always_kick or dice.chance("kicks the shell at it", 0.5)
            return
        super()._stomped()

    def _chasing(self, path):
        """Flashing: (t, its x, his x) every game frame from now, him going by path(t) (his x t s
        from now), it turning for him when it next would, every DISCO_TURN s."""
        x, v, t, dt = self.x, self.disco_v, 0.0, 1 / FPS
        age, d = self.disco_t, self.dir
        while True:
            t += dt
            hx = path(t)
            if int((age + t) / DISCO_TURN) != int((age + t - dt) / DISCO_TURN):
                d = 1 if hx > x else -1
            to = d * DISCO_TOP
            v = min(v + DISCO_ACCEL * dt, to) if v < to else max(v - DISCO_ACCEL * dt, to)
            x += v * dt
            yield t, x, hx

    def catches(self, path):
        """Whether, flashing, it would catch him going by path(t) before he's off the panel."""
        for t, x, hx in self._chasing(path):
            if not -17 < hx < W + 1:
                return False
            if abs(hx - x) < 16 or t > 5:
                return True

    def disco_x(self, when, hx):
        """Where it'll be `when` s from now, flashing, him at hx."""
        for t, x, _ in self._chasing(lambda t: hx):
            if t >= when:
                return x

    def _bounce_off(self, hero):
        if self.state == "disco":
            # it's gone on under him: he comes down behind it; or, if it'd be back at him by then
            # (it turns for him as he bounces), on it again
            hero.away, hero.low_rise = hero.behind(self), DISCO_RISE
            self.bounced += 1
            land = min(max(hero.away, hero.stand_min), hero.stand_max)
            dur = max(hero._bounce_flight()[2], abs(land - hero.x) / hero.top_speed)
            if self.bounced >= self.setting("disco_bounces"):
                # he'll land and run on, away from it: if it can't catch him, that's that
                side, run = 1 if land > self.x else -1, hero.run_from(self)
                if not self.catches(lambda t: land if t < dur else land + side * run(t - dur)):
                    return
                # on ice or wading it may always outrun him: this bounce takes him off the panel
                slow = hero.slippery or hero.wading
                if slow and self.bounced > self.setting("disco_bounces"):
                    # one quick hop off the side it's heading away from, to the next scene
                    hero.away = hero.leap = -18.0 if self.disco_v > 0 else W + 2.0
                    hero.rebound = None
                    return
            if abs(self.disco_x(dur, land) - land) < DISCO_ROOM:
                hero.away, hero.rebound = None, True
            return
        n = self.naked
        if n and n["state"] == "slide":
            # it slides on away from him; he lands just beside the shell, the way he came
            side = 1 if hero.ground_x > self.x else -1
            n["dir"] = -side
            hero.away = self.x + 16 + KICK_GAP if side > 0 else self.x - 16 - KICK_GAP
            return
        super()._bounce_off(hero)

    def kicked_by(self, hero):
        """At the Koopa if it's on the far side of the shell from him, else away from him (at one
        behind him, it would go through him)."""
        n = self.naked
        if n and n["state"] != "dead" and (n["x"] - self.x) * (self.x - hero.x) > 0:
            self.kick(1 if n["x"] > self.x else -1)
        else:
            super().kicked_by(hero)

    def star_hit(self, direction):
        disco = self.state == "disco"
        super().star_hit(direction)
        self.naked, self.star_shell = None, self.star_shell or disco

    def update(self, dt):
        super().update(dt)
        if self.naked:
            self._update_naked(dt)

    def _update_naked(self, dt):
        """The Koopa out of its shell."""
        n = self.naked
        n["t"] += dt
        speed = (self.speed or self.tune.ENEMY_SPEED) * self.pace
        if n["state"] == "slide":
            f = min(n["t"] / (self.setting("slide_time") / 60 * (2 if self.slippery else 1)), 1.0)
            n["x"] += n["dir"] * self.setting("slide_speed") * (1 - f) * dt
            # it stops short of the edge, in view; never pulled back past where it started
            if n["dir"] > 0:
                n["x"] = min(n["x"], max(W - 12.0, n.setdefault("x0", self.x)))
            else:
                n["x"] = max(n["x"], min(-4.0, n.setdefault("x0", self.x)))
            if f >= 1:
                n["state"], n["t"] = "dazed", 0.0
        elif n["state"] == "dazed":
            if n["t"] >= self.setting("daze"):
                n["state"] = (
                    "back"
                    if not self.reentered
                    and dice.chance("back in its shell", self.setting("go_back"))
                    else "away"
                )
                # a blue one doesn't hop
                n["t"], n["hop"] = 0.0, not self.setting("catches")
                if n["state"] == "back" and self.state == "shell":
                    n["dir"] = 1 if self.x > n["x"] else -1
        elif n["state"] == "back":
            if self.state == "shell":
                n["dir"] = 1 if self.x > n["x"] else -1
                if abs(n["x"] - self.x) < 10:
                    n["state"], n["t"], n["from"] = "hop_in", 0.0, n["x"]
                else:
                    n["x"] += n["dir"] * speed * dt
            else:
                n["x"] += n["dir"] * speed * dt
        elif n["state"] == "hop_in":
            f = min(n["t"] / self.hop_time(self.setting("hop")), 1.0)
            n["x"] = n["from"] + (self.x - n["from"]) * f
            n["lift"] = self.setting("hop") * arc(f)
            if f >= 1:
                # as in the game, it walks off facing him
                toward = n["dir"] if self.hero_x is None else (1 if self.hero_x > self.x else -1)
                self.state, self.dir, self.naked, self.reentered = "walk", toward, None, True
                if self.setting("disco"):
                    self.state, self.disco_v, self.disco_t = "disco", 0.0, 0.0
                    self.height = self.frames["shell"].h  # (no longer a standing Koopa)
                return
        elif n["state"] == "away":
            n["x"] += n["dir"] * speed * dt
        if n["state"] in ("back", "away") and n.get("hop"):
            f = n["t"] / self.hop_time(self.setting("hop"))
            n["lift"] = self.setting("hop") * arc(f)
            if f >= 1:
                n["hop"], n["lift"] = False, 0.0
        elif n["state"] == "dead":
            n["x"] += n["dir"] * self.tune.KNOCK_SPEED * dt
            n["vy"] = self.fall(n["vy"], dt)
            n["lift"] += n["vy"] * dt
            if n["lift"] < -(H - GROUND_Y) - 16:
                self.naked = None
                return
        if (
            self.setting("catches")
            and self.state == "slide"
            and not n.get("caught")
            and n["state"] in ("dazed", "back", "away")
            and (n["x"] - self.x) * self.dir > 0
            and abs(n["x"] - self.x) < 18
        ):
            # a blue one stops the shell under its foot, then kicks it back
            n["state"], n["t"], n["caught"], n["lift"], n["hop"] = "catch", 0.0, True, 0.0, False
            n["dir"] = -self.dir
            # 14 px short of it, never back the way the shell came
            stop = n["x"] - self.dir * 14
            self.state, self.x = "shell", max(self.x, stop) if self.dir > 0 else min(self.x, stop)
            return
        if n["state"] == "catch" and n["t"] >= self.setting("catch_hold"):
            n["state"], n["t"] = "kick", 0.0
            self.state, self.dir = "slide", n["dir"]  # back the way it came
        elif n["state"] == "kick" and n["t"] >= self.setting("kick_back"):
            n["state"], n["t"], n["dir"] = "away", 0.0, -n["dir"]
        if (
            self.state == "slide"
            and n["state"] not in ("dead", "catch", "kick")
            and abs(n["x"] - self.x) < 14
        ):
            # knocked out by its own shell: flips, goes up and off the bottom, the shell's way
            n["state"], n["vy"], n["lift"], n["dir"] = (
                "dead",
                launch(fit_height(self.tune.KNOCK_RISE, self.height), self.gravity),
                0.0,
                self.dir,
            )
        if n["state"] in ("away", "back") and not -18 < n["x"] < W + 2:
            self.naked = None

    @property
    def gone(self):
        return not self.naked and super().gone

    @property
    def frame(self):
        if self.state == "disco":
            spin = self.frames.get("spin") or [self.frames["shell"]]
            return spin[int(self.anim / self.tune.SHELL_FRAME) % len(spin)]
        return super().frame

    def _shown(self, im):
        im = super()._shown(im)
        if im is None or self.state != "disco":
            return im
        hue = DISCO_HUES[int(self.disco_t / frames(2)) % len(DISCO_HUES)]
        if not hue:
            return im
        key = (id(im), hue)
        if key not in self._hued:
            self._hued[key] = _hue_turned(im, hue)
        return self._hued[key]

    def _draw_behind(self, img):
        super()._draw_behind(img)
        if not self.naked:
            return
        n = self.naked
        if n["state"] == "slide" and "naked_skid" in self.frames:
            seq = [self.frames["naked_skid"]]
        elif n["state"] in ("catch", "kick") and "naked_kick" in self.frames:
            seq = (
                [self.frames["naked_kick"]]
                if n["state"] == "kick"
                else self.frames["naked_walk"][:1]
            )
        elif n["state"] in ("slide", "dazed", "dead"):
            seq = self.frames["naked_slide"]
        else:
            seq = self.frames["naked_walk"]
        f = seq[int(n["t"] / frames(self.setting("naked_anim"))) % len(seq)]
        im = f.get(n["dir"] > 0 if self.faces_left else n["dir"] < 0)
        if n["state"] == "dead":
            im = ImageOps.flip(im)
        img.paste(im, (int(n["x"] + (16 - f.w) / 2), round(GROUND_Y - n["lift"] - f.h)), im)


class Flipped(Walker):
    """Stomped, it's flipped on its back (a Galoomba, a Bob-omb)."""

    FRAMES = (
        Frames(
            "knocked",
            "on its back once stomped, if the sheet draws it so (a Mechakoopa, its key turning); else its walk frames upside down",
            many=True,
        ),
    )
    FLAGS = (
        Setting(
            "explodes",
            False,
            "flag",
            "a Bob-omb: stomped, its fuse is lit, and kicked away, it goes off",
        ),
    )

    def start(self):
        super().start()
        self.upside = False  # on its back

    def _stomped(self):
        self.state, self.upside = "shell", True  # on its back, kicked like a shell

    @property
    def frame(self):
        if self.upside and self.state != "boom":
            flipped = self.frames["flipped"]
            return flipped[int(self.anim / self.step_time) % len(flipped)]
        return super().frame


class Galoomba(Flipped):
    """A Galoomba (SMW): stomped, it's flipped on its back and kicked away in an arc."""

    can_hold = True
    DIFFERS = ("Kicked, it arcs away rather than sliding along the ground like a shell.",)
    SETTINGS = (
        Setting("throw_speed", Tune("THROW_SPEED"), "px/s", "kicked, across as it arcs away"),
        Setting("throw_rise", Tune("THROW_RISE"), "px", "kicked, how high it arcs"),
    )

    def kick(self, direction):
        self.throw(direction)


class MechaKoopa(Galoomba):
    """A Mechakoopa (SMW): Bowser throws it from the clown car (sprite $A2, bank_03:6192-6236,
    Y speed $C0). It drops from above a way off him, lands, then walks."""

    BEHAVIORS = ("mecha",)
    DIFFERS = (
        "Kicked, it arcs away rather than sliding along the ground like a shell.",
        "It drops from above, then walks: in the game Bowser throws it from the clown car.",
    )

    def start(self):
        super().start()
        self.still = True

    def act(self, dt):
        # down, unless there's a gap under it: it falls on
        over = on_floor(self.floor, self.x + self.frames["walk"][0].w / 2)
        if self.dropping and self.lift <= 0 and over:
            self.lift, self.dropping, self.vy, self.still = 0.0, False, 0.0, False

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        hx, w = hero.x, frames["walk"][0].w
        spots = [float(x) for x in range(0, int(W - w) + 1, 2) if edge_gap(hx, x, w) >= 4]
        if not spots:
            scene.director.step_aside(kind, hero.aside_spot())
            return None
        scene.director.pending = None
        return cls._dropped(scene, kind, frames, faces_left, behavior, random.choice(spots))

    @classmethod
    def _dropped(cls, scene, kind, frames, faces_left, behavior, x):
        d = 1 if scene.hero.x > x else -1
        e = cls(kind, frames, faces_left, x, d, behavior, tune=own_tune(scene, frames))
        e.lift, e.dropping, e.vy = float(GROUND_Y), True, 0.0
        return e

    def _fall_time(self):
        """Seconds till it's down, dropped from where it is."""
        t, lift, vy, dt = 0.0, self.lift, 0.0, 1 / 60
        while lift > 0:
            vy = self.fall(vy, dt)
            lift += vy * dt
            t += dt
        return t

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # Down as near him as leaves it a short walk to where he takes off for it, on the minute.
        hero = scene.hero
        if hero.state != "idle":
            return None
        hx, w = hero.x, frames["walk"][0].w
        here = scene.stage.floor_under(hx + 8)
        spots = [
            float(x)
            for x in range(0, int(W - w) + 1, 2)
            if edge_gap(hx, x, w) >= 4 and on_floor(here, x + w / 2)
        ]
        if not spots:
            # no room either side of him: he steps over first
            if left <= 0:
                return SKIP
            hero.step_to(hero.aside_spot())
            return None
        speed = cls.setting_in(frames, own_tune(scene, frames), "speed")
        h = frames["walk"][0].h
        reach = hero.takeoff_gap(h, w, speed)
        far = [x for x in spots if edge_gap(hx, x, w) >= reach + 4]
        x = (
            min(far, key=lambda x: edge_gap(hx, x, w))
            if far
            else max(spots, key=lambda x: edge_gap(hx, x, w))
        )
        e = cls._dropped(scene, kind, frames, faces_left, behavior, x)
        walk = max(edge_gap(hx, x, w) - reach, 0.0) / max(speed, 0.1)
        return e if left <= e._fall_time() + walk + hero.contact_time(h) else None


# A Bob-omb (SMW): stomped, its fuse is lit (its stun timer, as in the game) and goes on
# burning once kicked; it goes off wherever it is (the explosion: 64 frames, BOOM_TIME).
# In the fuse's last frames the game changes its palette every frame; the sheet has one
# other ("Blinking"), so it swaps between the two at the panel's rate. (Left walking, the
# game's lights its own after 255 frames; here he always deals with it first.)


class BobOmb(Flipped):
    """Its stomp lights its fuse; kicked, it slides off the panel and goes off just out of view, its
    stars flying back in."""

    FRAMES = (
        Frames("flash", "its fuse about to go, flashing", many=True),
        Frames("boom", "going off", many=True),
    )
    WATCHED = ("lying", "boom")
    DIFFERS = (
        "Kicked, it stops just past the edge of the panel, so its stars show when it goes off; in the "
        "game it slides on till its fuse is out or it hits something.",
        "One left walking would light its own fuse in the game; here he always deals with it first.",
    )
    SETTINGS = (
        Setting("fuse", 255, "frames", "stomped, till it goes off"),
        Setting("flash", 64, "frames", "it flashes for the last of its fuse"),
        Setting("past", (0, 6), "px", "past the edge of the panel it stops, kicked", game=PANEL),
    )

    def start(self):
        super().start()
        self.fuse = None  # s left to burn
        self.rest = None  # where it stops, kicked

    def _stomped(self):
        super()._stomped()
        self.fuse = frames(self.setting("fuse"))

    # The explosion's reach (SMW clipping $11, bank_03.asm SprClippingDispX/Width: 24 px out
    # from the Bob-omb's 16 px each way, 64 px across, and as far up and down; it hurts him for
    # the middle half second, bank_02.asm ExplodeBombSubRt).
    BLAST_REACH = 24

    @property
    def blast(self):
        if self.fuse is None or self.state not in ("slide", "lying", "boom"):
            return None
        x = self.rest if self.state == "slide" else self.x
        return x - self.BLAST_REACH, x + 16 + self.BLAST_REACH

    def kick(self, direction):
        super().kick(direction)
        past = random.uniform(*self.setting("past"))
        self.rest = W + past if direction > 0 else -self.frame.w - past

    def response(self, hero):
        # (a lit one sliding off: he keeps out of its blast)
        return "watch_it" if self.state == "slide" else super().response(hero)

    @property
    def gone(self):
        return self.state not in ("slide", "lying") and super().gone

    def act(self, dt):
        super().act(dt)
        if self.state == "slide" and (self.x - self.rest) * self.dir >= 0:
            self.state, self.x = "lying", self.rest
        if self.fuse is not None and self.state != "boom":
            self.fuse -= dt
            if self.fuse <= 0:
                self.state, self.timer, self.lift = "boom", 0.0, self.lift - 28.0

    @property
    def frame(self):
        f = super().frame
        if (
            self.fuse is not None
            and 0 < self.fuse < frames(self.setting("flash"))
            and self.state != "boom"
            and "flash" in self.frames
            and int(self.fuse / PANEL_FRAME) % 2
        ):
            for plain, flash in (("flipped", "flash_flipped"), ("walk", "flash")):
                seq = self.frames.get(plain) or []
                if f in seq and flash in self.frames:
                    return self.frames[flash][seq.index(f) % len(self.frames[flash])]
        return f


# Parachuting (SMW's Para-Goomba and Para-Bomb): it floats down 1 px every 2 frames, swinging
# (a step every 2 frames, across at up to 14/16 px a frame, slowed).
PARA_SWING = (0, 2, 4, 6, 8, 10, 12, 14, 14, 12, 10, 8, 6, 4, 2, 0)  # 1/16 px a frame across


class Parachuting:
    """Floats down on its parachute, then walks at him: mixed into what it is once it lands."""

    FRAMES = (
        Frames("parachute", "floating down under its parachute, swinging", need=True, many=True),
    )
    SETTINGS = (
        Setting("fall", rising(8), "px/s up", "down, on its parachute"),
        Setting("gap", (24, 40), "px", "from him it comes down", game=PANEL),
    )

    @classmethod
    def sync_rank(cls, behavior):
        return None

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
        if e is not None:
            e.state, e.lift, e.swing_t = "float", float(GROUND_Y), 0.0
        return e

    def act(self, dt):
        if self.state == "float":
            self.swing_t += dt
            n = int(self.swing_t * 30)  # a step every 2 frames
            p, back = n % 16, (n // 16) % 2
            vx = PARA_SWING[p] / 16 * 60 * SLOWDOWN * (-1 if back else 1)
            self.x += vx * dt
            self.lift -= self.setting("fall") * dt
            if self.lift <= 0:
                self.state, self.lift, self.walked = "walk", 0.0, 999.0
                self._face_hero()
            return
        super().act(dt)

    def _flipped(self):
        # the swing's frames lean one way to the other: mirrored, it'd lean against its drift
        return False if self.state == "float" else super()._flipped()

    @property
    def frame(self):
        if self.state == "float":
            n = int(self.swing_t * 30)
            p = n % 16 if (n // 16) % 2 == 0 else 15 - n % 16
            return self.frames["parachute"][p // 2]
        return super().frame


class ParaGaloomba(Parachuting, Galoomba):
    BEHAVIORS = ("parachute",)
    WATCHED = ("float",)


class ParaBobOmb(Parachuting, BobOmb):
    BEHAVIORS = ("parachute",)
    WATCHED = ("float", "lying", "boom")


class Rex(Walker):
    """A Rex (SMW): the first stomp squashes it small and quicker; the second flattens it."""

    FRAMES = (
        Frames("shrink", "squashed by the first stomp", need=True, many=False),
        Frames("small", "small, walking on quicker after the first stomp", need=True, many=True),
    )
    SETTINGS = (
        Setting(
            "shrink_time",
            0.25,
            "s",
            "squashing small, between its first stomp and walking on",
            game=PANEL,
        ),
        Setting(
            "small_speed", 2.0, "x", "a walker's speed, squashed (the game: 60 px/s against 30)"
        ),
        Setting("small_anim", 4, "frames", "a step of it squashed"),
    )

    def start(self):
        super().start()
        self.small = False  # stomped once

    def _stomped(self):
        if not self.small:
            self.state, self.timer, self.small = "shrink", self.setting("shrink_time"), True
            self.height = self.frames["small"][0].h
        else:
            super()._stomped()

    def _bounce_off(self, hero):
        hero.rebound = self.state == "shrink"  # down again on its small self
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
            return self.tune.ENEMY_SPEED * self.setting("small_speed") * self.pace * self.dir
        return super().v

    def act(self, dt):
        super().act(dt)
        if self.state == "shrink":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "walk"

    @property
    def frame(self):
        if self.state == "shrink":
            return self.frames["shrink"]
        if self.small and self.state not in ("squished", "puff", "fall"):
            small = self.frames["small"]
            return small[int(self.anim / frames(self.setting("small_anim"))) % len(small)]
        return super().frame
