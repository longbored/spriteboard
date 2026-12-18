"""SMW's dinosaurs: the Dino-Rhino, which a stomp turns into a Dino-Torch, and the Dino-Torch
that stops to breathe fire, ahead or straight up.

From the game (SMWDisX bank_03, DinoMainSubRt; bank_01, the stomp at CODE_01A979):
- A Dino-Rhino walks at 1/2 px a frame; a stomp turns it into a Dino-Torch where it is, which
  walks at 1 px a frame. Here that's the Rex's way (shells.Rex: squashed small, walking on
  twice as fast), with the Torch's frames for its small self.
- A Dino-Torch walks at 1 px a frame and, every so often, stops and breathes fire for 255
  frames, ahead or up at random: no flame for 48 frames, then it grows a size each 8
  frames to its full length (4 sizes), stays 136 frames, shrinks the same way, and it's
  out 24 frames before the Torch walks on. A stomp squashes it.

The game's flame ahead is 46 px long, most of the panel: a Torch breathes it only from
where it can't reach the hero (coming in at the panel's edge with him over at the far
side); otherwise it breathes up. He keeps out of the flame's way as out of anything
thrown (dodge.Missile: the flame's whole box, from when it shows till it's out).
"""

import random

from ...scene import GROUND_Y, W
from ..common import edge_gap, slowed
from ..dodge import GAME_FRAME, Missile
from ..settings import PANEL, Frames, Setting
from .bros import Thrower, gf
from .shells import Rex

# the flame's size (0: none, 1-4: its frames) each 8 frames of a breath (DinoFlameTable)
FLAME_SIZES = (0,) * 6 + (1, 2, 3) + (4,) * 17 + (3, 2, 1) + (0,) * 3
FLAME_FIRST, FLAME_LAST = 48, 232  # frames into a breath its flame shows from, and till
SIDE_IN = 10  # px into the body (from its back) the flame ahead starts
UP_IN = 8  # px down into the body the flame up starts
FLICKER = 4  # frames each of the flame's two looks shows


class DinoRhino(Rex):
    """A Dino-Rhino: stomped, it's a Dino-Torch (its "shrink" and "small" frames: the
    Torch's), walking on twice as fast; stomped again, it's squashed. The Torch's frames
    face the other way to the Rhino's on the sheet ("faces_small")."""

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
    """A Dino-Torch: walks on from the side away from him, stops and breathes fire (ahead,
    or up), maybe again, then comes at him to be stomped or walks back off."""

    BEHAVIORS = ("dinotorch",)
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
        Setting("rest", 64, "frames", "between two breaths (SMW: it walks on that long)"),
        Setting("breaths", (1, 2), "", "how many times it breathes fire", game=PANEL),
        Setting("gap", (20, 32), "px", "how far off him it stops to breathe up", game=PANEL),
        Setting("ahead", 0.5, "", "the chance it breathes ahead, where it can", game=PANEL),
    )
    DIFFERS = (
        "It breathes fire ahead only from where the flame can't reach him (in the game it "
        "breathes wherever it is); otherwise it breathes up.",
        "It stops to breathe once or twice, then comes at him or walks off; in the game it "
        "walks on for 64 frames between breaths, and turns to face him every 64 frames.",
    )

    def start(self):
        super().start()
        self.breaths = random.randint(*self.setting("breaths"))
        self.way = "up"  # (arrive may make the first one "side")
        self.breath_t = None  # s into a breath
        self.gap = random.uniform(*self.setting("gap"))

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        ahead = random.random() < cls.setting_in(frames, scene.tune, "ahead")
        # ahead: from the far edge, so he must be over at the other one (his left at W - 16)
        e = cls.from_far_side(scene, kind, frames, faces_left, behavior, W - 16 if ahead else 40)
        if e is not None and ahead:
            e.way = "side"
        return e

    # --- moving -----------------------------------------------------------------------
    @property
    def v(self):
        if self.state in ("enter", "walk", "leave") and not self.still:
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
                    self._done_breathing()
        elif self.state == "rest":
            self.timer += dt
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
                    self.way = "up"  # (all of it in, and still too near him)
            return
        if edge_gap(self.hero.x, self.x, w) <= self.gap and 0 <= self.x <= W - w:
            self._breathe()

    def _breathe(self):
        m = self._flame(self.way)
        if self.can_throw(m):
            self.state, self.breath_t = "breathe", 0.0
            self.missiles.append(m)
        else:
            self.state, self.timer = "rest", gf(self.setting("rest")) - 0.2  # (asks again soon)

    def _done_breathing(self):
        if self.plan == "stomp":
            self.state, self.walked = "walk", 999.0
        else:
            self.state = "leave"
            self.dir = -1 if self.x + self.frame.w / 2 < W / 2 else 1

    # --- the flame --------------------------------------------------------------------
    def _flame(self, way):
        """The flame of a breath starting now, as something to keep out of: its whole box,
        from when it shows till it's out (off the panel before and after)."""
        full = self.frames[f"fire_{way}_a"][-1]
        x, lift, w, h = self._flame_box(way, full)
        off = (-1000.0, 0.0)
        pts = [off] * FLAME_FIRST + [(x + 1, lift + 1)] * (FLAME_LAST - FLAME_FIRST) + [off]
        return Missile(pts, w - 2, h - 2, f"fire_{way}_a", GAME_FRAME * FLICKER)

    def _flame_box(self, way, f):
        """(x, lift, w, h) of a flame frame f, against the body where it is now."""
        bw, bh = self.frames["walk"][0].w, self.frames["walk"][0].h
        if way == "side":
            x = self.x + SIDE_IN if self.dir > 0 else self.x + bw - SIDE_IN - f.w
            return x, max(bh - 1 - f.h, 0), f.w, f.h
        return self.x + (bw - f.w) / 2, bh - UP_IN, f.w, f.h

    def _keep(self, m):
        return True  # (off the panel before it shows: kept till it's out)

    def _flame_frame(self):
        """The flame's frame now, or None."""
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
            if n < FLAME_FIRST - 8 or n >= FLAME_LAST + 8:
                return self.frames["walk"][0]
            return self.frames[f"fire_breathe_{self.way}"]
        if self.state == "rest":
            return self.frames["walk"][0]
        return super().frame

    def response(self, hero):
        if self.state in ("breathe", "rest"):
            return "dodge"
        if self.state == "walk":
            return "go_for" if self.on_screen and not self.missiles else "dodge"
        return super().response(hero)

    @property
    def gone(self):
        if self.state in ("enter", "breathe", "rest"):
            return False
        if self.state in ("walk", "leave"):
            return self.x < -self.frame.w - 1 or self.x > W + 1
        return super().gone

    @classmethod
    def takes(cls, spec, tune):
        return 18.0
