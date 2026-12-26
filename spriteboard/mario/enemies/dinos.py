"""SMW's Dino-Rhino (a stomp turns it into a Dino-Torch, as a Rex shrinks) and the Dino-Torch,
which stops to breathe fire ahead or up.

Game (SMWDisX bank_03 DinoMainSubRt; bank_01 CODE_01A979 for the stomp): a Rhino walks 1/2 px a
frame, a Torch 1 px. A breath is 255 frames: no flame for 48 (its mouth open from 16), it grows a
size each 8 frames to 4, stays 136, shrinks the same way, and is out 24 frames before the Torch
walks on.

The flame ahead is 46 px long, most of the panel, so a Torch breathes it only from where it
can't reach the hero; otherwise it breathes up. He dodges it as a dodge.Missile.
"""

import random

from ...scene import GROUND_Y, W
from .. import dice
from ..common import edge_gap, slowed
from ..dodge import GAME_FRAME, Missile
from ..settings import PANEL, Frames, Setting
from .base import own_tune
from .bros import REFUSED_LIMIT, Thrower, gf
from .shells import Rex

# flame size (0: none, 1-4: its frames) per 8 frames of a breath (DinoFlameTable)
FLAME_SIZES = (0,) * 6 + (1, 2, 3) + (4,) * 17 + (3, 2, 1) + (0,) * 3
MOUTH_FIRST, MOUTH_LAST = 16, 248  # ...and its mouth is open from, and till
FLAME_FIRST, FLAME_LAST = 48, 232  # frames into a breath the flame shows from, and till
SIDE_IN = 10  # px into the body (from its back) the flame ahead starts
UP_IN = 8  # px down into the body the flame up starts
ASK_AGAIN = 0.2  # s it walks on before asking again, where he'd have no way out of a breath
FLICKER = 4  # frames each of the flame's two looks shows


class DinoRhino(Rex):
    """Stomped, it's a Dino-Torch (its "shrink" and "small" frames are the Torch's)."""

    BEHAVIORS = ("dinorhino",)
    DIFFERS = (
        "Stomped, its Dino-Torch is squashed at once, as he bounces back down on it (a Rex's "
        "way); in the game the Torch it becomes stops and breathes fire.",
    )
    FLAGS = (
        Setting(
            "faces_small",
            "right",
            "choice",
            "which way the sheet draws its small (Dino-Torch) frames",
            options=("left", "right"),
        ),
    )

    def _flipped(self):
        if self.small and self.state not in ("fall", "puff"):
            left = self.setting("faces_small") == "left"
            return (self.dir > 0) if left else (self.dir < 0)
        return super()._flipped()


class DinoTorch(Thrower):
    """Walks on, stops to breathe fire (ahead or up), maybe again, then comes at him to be
    stomped. It's always walking or breathing, never standing idle."""

    BEHAVIORS = ("dinotorch",)
    PLANS = ("stomp",)
    FRAMES = (
        Frames("fire_breathe_side", "breathing fire ahead", need=True, many=False),
        Frames("fire_breathe_up", "breathing fire up", need=True, many=False),
        Frames("fire_side_a", "the flame ahead, its 4 sizes, small to full", need=True, many=True),
        Frames("fire_side_b", "...its other look (it flickers between the two)", many=True),
        Frames("fire_up_a", "the flame up, its 4 sizes, small to full", need=True, many=True),
        Frames("fire_up_b", "...its other look (it flickers between the two)", many=True),
    )
    SETTINGS = (
        *Thrower.SETTINGS,
        Setting("speed", slowed(60), "px/s", "walking (SMW: 1 px a frame)"),
        Setting("breath", 255, "frames", "a breath of fire, from stopping to walking on"),
        Setting("rest", 64, "frames", "it walks between two breaths"),
        Setting("breaths", (1, 2), "", "how many times it breathes fire", game=PANEL),
        Setting("gap", (20, 32), "px", "how far off him it stops to breathe up", game=PANEL),
        Setting("ahead", 0.5, "", "the chance it breathes ahead, where it can", game=PANEL),
    )
    DIFFERS = (
        "It breathes fire ahead only from where the flame can't reach him (in the game it "
        "breathes wherever it is); otherwise it breathes up.",
        "It stops to breathe once or twice, then comes at him; in the game it goes on "
        "breathing every 64 frames, and turns to face him every 64 frames.",
        "Between breaths it turns back short of him and of the panel's edges.",
    )

    def start(self):
        super().start()
        self.breaths = random.randint(*self.setting("breaths"))
        self.refused = 0.0  # s it's walked on for want of a way out for him
        self.way = "up"  # arrive may make the first one "side"
        self.breath_t = None  # s into a breath
        self.gap = random.uniform(*self.setting("gap"))

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        ahead = dice.chance(
            "breathes ahead", cls.setting_in(frames, own_tune(scene, frames), "ahead")
        )
        # ahead: it comes from the far edge, so he must be at the other end of where he can stand
        room = scene.hero.stand_max - scene.hero.stand_min if ahead else 40
        e = cls.from_far_side(scene, kind, frames, faces_left, behavior, room)
        if e is not None and ahead:
            e.way = "side"
        return e

    # --- moving -----------------------------------------------------------------------
    @property
    def v(self):
        if self.state in ("enter", "walk", "rest") and not self.still:
            return self.dir * self.setting("speed")
        return 0.0

    def act(self, dt):
        if self.hero is not None and self.state in ("enter", "walk"):
            self._face_hero(band=2)
        if self.state == "enter" and self.hero is not None:
            self._maybe_stop()
        elif self.state == "breathe":
            self.breath_t += dt
            if self.breath_t >= gf(self.setting("breath")):
                self.breaths -= 1
                self.breath_t = None
                if self.breaths > 0:
                    self.state, self.timer, self.way = "rest", 0.0, "up"
                else:
                    self._go_at_him()
        elif self.state == "rest":
            self.timer += dt
            self._pace()
            if self.timer >= gf(self.setting("rest")):
                self._breathe()

    def _maybe_stop(self):
        """Coming in: stop to breathe, from where this breath can be let go."""
        w = self.frames["walk"][0].w
        if self.way == "side":
            if -w / 2 <= self.x <= W - w / 2:
                if self.can_throw(self._flame("side")):
                    self._breathe()
                elif 0 <= self.x <= W - w:
                    self.way = "up"  # all in, and still too near him
            return
        if edge_gap(self.hero.x, self.x, w) <= self.gap and 0 <= self.x <= W - w:
            self._breathe()

    def _pace(self):
        """Between breaths: on the way it's facing, turning back where there's no more room."""
        if not self._room(self.dir):
            if self._room(-self.dir):
                self.dir = -self.dir
            else:
                self._go_at_him()

    def _room(self, way):
        """Whether it can walk on that way: on the panel, and not up against him."""
        w = self.frames["walk"][0].w
        if not (self.x > 0 if way < 0 else self.x < W - w):
            return False
        toward = (self.hero.x > self.x) == (way > 0)
        return not toward or edge_gap(self.hero.x, self.x, w) > self.keep_away

    def _breathe(self):
        m = self._flame(self.way)
        was = self.state
        self.state, self.breath_t = "breathe", 0.0  # standing still, as he looks for a way out
        if self.can_throw(m):
            self.refused = 0.0
            self.missiles.append(m)
            return
        if was != "rest":
            self.refused = 0.0
        self.refused += ASK_AGAIN
        self.state, self.timer = "rest", gf(self.setting("rest")) - ASK_AGAIN
        if self.refused > REFUSED_LIMIT:
            self._go_at_him()

    def _go_at_him(self):
        self.state, self.walked = "walk", 999.0

    # --- the flame --------------------------------------------------------------------
    def _flame(self, way):
        """The flame as a Missile: its whole box from when it shows till it's out."""
        full = self.frames[f"fire_{way}_a"][-1]
        x, lift, w, h = self._flame_box(way, full)
        off = (-1000.0, 0.0)
        pts = [off] * FLAME_FIRST + [(x + 1, lift + 1)] * (FLAME_LAST - FLAME_FIRST) + [off]
        return Missile(pts, w - 2, h - 2, f"fire_{way}_a", GAME_FRAME * FLICKER)

    def _flame_box(self, way, f):
        """(x, lift, w, h) of flame frame f against the body."""
        bw, bh = self.frames["walk"][0].w, self.frames["walk"][0].h
        if way == "side":
            x = self.x + SIDE_IN if self.dir > 0 else self.x + bw - SIDE_IN - f.w
            return x, max(bh - 1 - f.h, 0), f.w, f.h
        return self.x + (bw - f.w) / 2, bh - UP_IN, f.w, f.h

    def _keep(self, m):
        return True  # off the panel before it shows, but kept till it's out

    def _flame_frame(self):
        if self.state != "breathe":
            return None
        n = int(self.breath_t / GAME_FRAME)
        size = FLAME_SIZES[min(n // 8, len(FLAME_SIZES) - 1)]
        if not size:
            return None
        looks = [self.frames[f"fire_{self.way}_a"]]
        if f"fire_{self.way}_b" in self.frames:
            looks.append(self.frames[f"fire_{self.way}_b"])
        seq = looks[(n // FLICKER) % len(looks)]
        return seq[min(size, len(seq)) - 1]

    def _draw_behind(self, img):
        self._draw_puffs(img)
        f = self._flame_frame()
        if f is None:
            return
        x, lift, _w, _h = self._flame_box(self.way, f)
        im = f.get(self.dir < 0)
        img.paste(im, (round(x), round(GROUND_Y - lift - f.h)), im)

    # --- being stomped ------------------------------------------------------------------
    def stomp(self):
        self.missiles = []
        self.state, self.timer, self.still = "squished", self.tune.SQUISH_TIME, True

    @property
    def frame(self):
        if self.state == "breathe":
            n = int(self.breath_t / GAME_FRAME)
            if not MOUTH_FIRST <= n < MOUTH_LAST:
                return self.frames["walk"][0]
            return self.frames[f"fire_breathe_{self.way}"]
        return super().frame

    def response(self, hero):
        if self.state in ("breathe", "rest"):
            return "dodge"
        if self.state == "walk":
            coming = False
            for m in self.missiles:
                p, q = m.at(), m.at(GAME_FRAME)
                if p is None:
                    continue
                going = 1 if (q[0] if q else p[0]) >= p[0] else -1
                if going > 0 and p[0] <= hero.x + 14:
                    coming = True
                if going < 0 and p[0] + m.w >= hero.x + 2:
                    coming = True
            return "go_for" if self.on_screen and not coming else "dodge"
        return super().response(hero)

    @property
    def gone(self):
        if self.state in ("enter", "breathe", "rest"):
            return False
        if self.state == "walk":
            return self.x < -self.frame.w - 1 or self.x > W + 1
        return super().gone

    @classmethod
    def takes(cls, spec, tune):
        return 18.0
