"""SMB3's winged Goombas: the Paragoomba (three little hops and a big one, then a rest) and
the Bomber Paragoomba, whose Micro-Goombas stick to him till he shakes them off."""

import math
import random

from PIL import Image

from ...scene import GROUND_Y, W
from ..common import (
    FPS,
    SAFE_GAP,
    SLOWDOWN,
    art_height,
    edge_gap,
    frames,
    game_rise,
    hop_height,
    rising,
    slowed,
)
from ..dodge import GAME_FRAME, Body
from ..settings import PANEL, Frames, Setting
from .base import Enemy, on_floor, own_tune


def gf(n):
    return n * GAME_FRAME


COMMITTED = 1.5  # s a Paragoomba rests on at least, while the hero's on his way to it
WING_ROW = (2, 7)  # px down its 16-px wing sprite where the art starts: up ($CD), down ($CF)


class WingedMixin:
    """Draws its wings (separate sprites behind the body) on a beat apart from its walk: SMB3
    counts up a wing count (Var3), showing them up ($CD) while bit 3 is set, else down ($CF)."""

    FRAMES = (Frames("wing", "its wings, flapping (drawn behind it): up, down", many=True),)
    flap = 0.0  # the game's Var3

    def _flap(self, dt, pace):
        """`pace` is counts per game frame (SMB3: 1, 2 or 3)."""
        self.flap += pace * dt * FPS

    def _draw_wings(self, img):
        if not self.wings or "wing" not in self.frames:
            return
        wing = self.frames["wing"]
        i = 0 if int(self.flap) & 8 else 1  # bit 3 set: up
        i = min(i, len(wing) - 1)
        f = wing[i]
        # the game's wing sprites: 10 px above the body
        top = self.top_y - 10 + WING_ROW[i]
        w = self.frame.w
        # 2 px out from the body's sides, the left one H-flipped
        for side, dx in ((-1, -2), (1, w - 6)):
            im = f.get(side < 0)
            img.paste(im, (round(self.x + dx), round(top)), im)


class ParaGoomba(WingedMixin, Enemy):
    """A red Paragoomba (SMB3). He goes for it while it rests on the ground; the first stomp
    takes its wings, and it walks on as a Goomba."""

    BEHAVIORS = ("paragoomba",)
    ON_FOOT = True
    LONG = True
    SETTINGS = (
        Setting("anim", 8, "frames", "a step of its walk"),
        Setting(
            "little_hop",
            game_rise(0x10, 2),
            "px",
            "a little hop (SMB3: 1 px a frame up, its gravity lightened to 2/16)",
        ),
        Setting(
            "big_hop", game_rise(0x30, 2), "px", "its big hop (as high as keeps it on the panel)"
        ),
        Setting("rest", 80, "frames", "on the ground between rounds of hops"),
        Setting(
            "gravity", 2, "1/16 px a frame", "pulling it down (a Goomba's 3, less its wings' 1)"
        ),
    )
    DIFFERS = (
        "It doesn't start a round of hops that would bring it down near the hero, nor while he's "
        "coming for it: it rests on (ambling, and stopping short of him).",
    )

    def start(self):
        self.wings = True
        self.hop_n, self.hop_t, self.hop_h = 0, None, 0.0
        self.rest = gf(self.setting("rest")) * random.uniform(0.3, 0.6)
        self.walked = 999.0
        self.hero = None

    @property
    def g(self):
        from ..common import pull

        return pull(self.setting("gravity"))

    def _hop_len(self, h):
        return 2 * math.sqrt(2 * h / self.g)

    def act(self, dt):
        if self.state != "walk":
            return
        if self.hero_x is not None and self.hop_t is None:
            self._face_hero()
        if not self.wings:
            return
        if self.hop_t is not None:
            self.hop_t += dt
            total = self._hop_len(self.hop_h)
            # wings (prg004 ObjNorm_ParaGoomba): 1 a frame, 3 rising on its big hop
            self._flap(dt, 3 if self.hop_n == 3 and self.hop_t < total / 2 else 1)
            t = self.hop_t
            self.lift = max(0.0, math.sqrt(2 * self.hop_h * self.g) * t - self.g * t * t / 2)
            if t >= total:
                self.lift, self.hop_t = 0.0, None
                self.hop_n += 1
                if self.hop_n < 4:
                    self._hop()
                else:
                    # the game sets the count to 0 after the big hop: wings down, still
                    self.hop_n, self.rest, self.flap = 0, gf(self.setting("rest")), 0.0
            return
        self.rest -= dt
        h = self.hero
        busy = h is not None and (h.airborne or h.state == "hunt")
        if busy:
            self.rest = max(self.rest, COMMITTED)  # never hops while he's coming for it
        if self.rest <= 0:
            # where a round (3 little hops and a big one, at its walk) would bring it down
            reach = self.tune.ENEMY_SPEED * (
                3 * self._hop_len(self._little()) + self._hop_len(self._big())
            )
            ahead = self.x + self.dir * reach
            near = self.hero_x is not None and edge_gap(self.hero_x, ahead, self.frame.w) < SAFE_GAP
            if near:
                self.rest = gf(self.setting("rest"))  # rests on, for him to come for it
            else:
                self._hop()

    def _little(self):
        return hop_height(self, self.setting("little_hop"))

    def _big(self):
        return hop_height(self, self.setting("big_hop"))

    def _hop(self):
        self.hop_t = 0.0
        self.hop_h = self._big() if self.hop_n == 3 else self._little()

    @property
    def v(self):
        if (
            self.state == "walk"
            and self.wings
            and self.hop_t is None
            and self.rest > 0
            and self.hop_n == 0
        ):
            if (
                self.hero_x is not None
                and edge_gap(self.hero_x, self.x, self.frame.w) < SAFE_GAP + 2
                and self.on_screen
                and on_floor(self.floor, self.hero_x + 8)
            ):
                return 0.0
            return self.tune.ENEMY_SPEED * self.dir * 0.5  # ambling
        return super().v

    def response(self, hero):
        if self.state == "walk" and self.on_screen:
            if not self.wings:
                return "go_for"
            if (
                self.hop_t is None
                and self.lift == 0
                and self.rest > hero.contact_time(self.height) + 0.4
            ):
                return "go_for"
            return "dodge"
        return super().response(hero)

    def threats(self):
        h = self.height + (self.hop_h if self.hop_t is not None else 0)
        return [Body(self.x, 0.0, self.frame.w, h, self.v, 2)]

    @property
    def keep_away(self):
        return SAFE_GAP

    def stomp(self):
        if self.wings:
            self.wings, self.lift, self.hop_t = False, 0.0, None
            return
        super().stomp()

    def mind_the_edge(self):
        """Its middle over a drop: it falls, as a walker does."""
        if self.dropping or self.lift != 0 or self.state != "walk":
            return
        mid = self.x + self.frames["walk"][0].w / 2
        if not on_floor(self.floor, mid):
            self.dropping, self.vy = True, 0.0

    def stomped_by(self, hero):
        if not self.wings:
            return super().stomped_by(hero)
        self.stomp()
        hero.rebound = False
        side = 1 if hero.ground_x > self.x else -1
        self.dir = -side
        gap = hero.takeoff_gap(self.height, self.frame.w, self.tune.ENEMY_SPEED) + 2
        hero.away = self.x + self.frame.w + gap if side > 0 else self.x - 16 - gap
        return "now"

    def draw(self, img):
        self._draw_wings(img)  # behind its body, as in the game
        super().draw(img)


class Bomber(WingedMixin, Enemy):
    """A tan Bomber Paragoomba (SMB3): flies over him dropping a Micro-Goomba (SObj_Microgoomba)
    every 32 frames for 128. One that lands on him sticks till enough little hops shake it
    off; ones that miss fall through the floor. He can't jump properly with any on him."""

    BEHAVIORS = ("bomber",)
    FRAMES = (Frames("micro", "the Micro-Goombas it drops", many=True),)
    LONG = True
    SETTINGS = (
        Setting("anim", 8, "frames", "a step of its walk (flapping)"),
        Setting("speed", slowed(30), "px/s", "flying across (SMB3: 1/2 px a frame)"),
        Setting(
            "lift",
            17,
            "px",
            "how high it flies (the game: 56 px over him; half of it off the top here)",
            game=56,
        ),
        Setting("drop_every", 32, "frames", "between Micro-Goombas"),
        Setting("drops", 4, "", "Micro-Goombas it drops (SMB3: for 128 frames)"),
        Setting(
            "fall",
            17.0,
            "px/s up",
            "a Micro-Goomba's fastest fall, drifting down (it gets there in 16 frames)",
            game=rising(0x10),
            why="the game's falls the 56 px from the Bomber to him in about 64 frames, one "
            "sway; from only 17 px up here, at the game's speed it would land before it had swayed at all",
        ),
        Setting(
            "sway",
            8,
            "px",
            "a Micro-Goomba's sway from side to side as it falls (each way and back in 64 "
            "frames: SMB3 speeds it up 1/16 px a frame each frame to 1 px a frame, then back)",
            game=16 * SLOWDOWN,
            why="the game's 16 px, slowed as speeds across are, is under 4 px: hardly a "
            "sway on the panel",
        ),
        Setting(
            "hold",
            (3, 5),
            "",
            "little hops it takes to shake off a Micro-Goomba (SMB3: it loosens a "
            "notch a frame he presses a button, tightens one every 16, up to 5)",
            game=PANEL,
        ),
    )
    ducked_under = False

    def start(self):
        self.wings = True
        self.state, self.lift = "fly", self.setting("lift")
        self.speed = self.setting("speed")
        # [state, x, lift, vx, vy, age, hold, sway dir, slot]: "fall", "stuck", "off"
        self.micros = []
        self.dropped, self.next_drop = 0, 0.0
        self.landed_lift = 0.0
        self.hero = None

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        d = 1 if scene.stage.from_left(hero.x) else -1
        x = -16.0 if d > 0 else float(W)
        e = cls(kind, frames, faces_left, x, d, behavior, tune=own_tune(scene, frames))
        e.hero = hero
        e.lift = max(e.lift, art_height(hero.look.stand) + 1)  # over a taller hero (SMW's)
        return e

    def response(self, hero):
        # his hops would take his head up into it while it's over him: they wait till it's by
        if (
            any(m[0] == "stuck" for m in self.micros)
            and edge_gap(hero.x, self.x, self.frame.w) >= 2
        ):
            return "shake_off"
        return "watch_facing"

    @property
    def stuck(self):
        return sum(1 for m in self.micros if m[0] == "stuck")

    def act(self, dt):
        self.walked = 0.0
        hx = self.hero_x
        dropping = self.dropped < self.setting("drops") and hx is not None and abs(self.x - hx) < 20
        # wings (prg004): 3 a frame flying over, 2 while it drops Micro-Goombas
        self._flap(dt, 2 if dropping else 3)
        if dropping:
            self.next_drop -= dt
            if self.next_drop <= 0:
                self.micros.append(
                    [
                        "fall",
                        self.x + 4,
                        self.lift,
                        0.0,
                        0.0,
                        0.0,
                        random.randint(*self.setting("hold")),
                        1,
                        self.dropped,
                    ]
                )
                self.dropped += 1
                self.next_drop = gf(self.setting("drop_every"))
        landed = self._hero_landed()
        fall = self.setting("fall")
        # sway: speed across ramps 0 to `top` to -`top` and back (SMB3: 1/16 px a frame each
        # frame, to 1 px a frame) in 64 frames; `top` makes it `sway` px from side to side
        top = 4 * self.setting("sway") / gf(64)
        accel = 4 * top / gf(64)
        for m in self.micros:
            m[5] += dt
            if m[0] == "fall":
                m[4] = max(m[4] - fall / gf(16) * dt, -fall)
                m[2] += m[4] * dt
                m[3] += m[7] * accel * dt
                if abs(m[3]) >= top:
                    m[3], m[7] = math.copysign(top, m[3]), -m[7]
                m[1] += m[3] * dt
                if (
                    hx is not None
                    and m[1] < hx + 13
                    and m[1] + 8 > hx + 3
                    and m[2] > -2
                    and self.hero_lift < m[2] + 8
                    and m[2] < self.hero_lift + self.hero_h
                ):
                    m[0] = "stuck"
                # missing him, it falls on through the floor, as in the game
            elif m[0] == "stuck":
                if landed:
                    m[6] -= 1
                    if m[6] <= 0:
                        # shaken off: it pops up and falls away (SMB3: 2 px a frame up,
                        # 1/2 px a frame either way)
                        m[1], m[2] = self._orbit(m)
                        m[0], m[4] = "off", rising(0x20)
                        m[3] = slowed(30) * random.choice((-1, 1))
            elif m[0] == "off":
                m[4] -= self.gravity * dt
                m[1] += m[3] * dt
                m[2] += m[4] * dt
        self.micros = [m for m in self.micros if -10 < m[1] < W + 2 and m[2] > -12]

    def _hero_landed(self):
        on = self.hero_lift <= 0
        landed = on and self.landed_lift > 0
        self.landed_lift = self.hero_lift
        return landed

    def _orbit(self, m):
        """Where a stuck one swarms (SMB3): across him from 3 px off his back edge to 12 px in
        in 32 frames, and down 15 px from his head in 128, by its age since dropped."""
        n = int(m[5] / gf(1))

        def tri(k):
            return k if k < 16 else 31 - k  # 0..15..0

        down = tri((n >> 2) & 31) * min(1.0, max(self.hero_h - 8, 0) / 15)
        return self.hero_x - 3 + tri(n & 31), self.hero_lift + self.hero_h - down - 8

    @property
    def gone(self):
        if self.micros:
            return False
        return self.x < -self.frame.w - 1 or self.x > W + 1

    @property
    def in_view(self):
        return self.on_screen or bool(self.micros)

    def stomp(self):
        pass

    def _in_front(self, m):
        """A stuck one is in front of him by turns, every 16 frames, each out of step with the
        one dropped before (SMB3 Microgoomba_Draw, prg007:4473-4491). Others are behind."""
        return m[0] == "stuck" and bool((m[8] * 16 ^ int(m[5] / gf(1))) & 16)

    def draw(self, img):
        self._draw_wings(img)  # behind its body, as in the game
        super().draw(img)
        self._draw_micros(img, False)

    def draw_over_hero(self, img):
        self._draw_micros(img, True)

    def _draw_micros(self, img, front):
        micro = self.frames.get("micro")
        if micro is None:
            return
        for m in self.micros:
            if self._in_front(m) != front:
                continue
            x, lift = self._orbit(m) if m[0] == "stuck" else (m[1], m[2])
            seq = micro if isinstance(micro, list) else [micro]
            f = seq[int(m[5] / frames(8)) % len(seq)]
            # SMB3: mirrored every 8 frames, its walk
            im = f.get(int(m[5] / frames(8)) % 2 == 1)
            if m[0] == "off":
                im = im.transpose(Image.FLIP_TOP_BOTTOM)  # as in the game
            img.paste(im, (round(x), round(GROUND_Y - lift - f.h)), im)
