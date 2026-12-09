"""SMB3's winged Goombas: the Paragoomba hopping at the hero (three little hops and a big
one, then a rest), and the Bomber Paragoomba flying over him dropping Micro-Goombas
that stick to him, so he can't jump properly till he's shaken them off with lots of
little hops."""
import math
import random

from ...scene import GROUND_Y, W
from ..common import SAFE_GAP, edge_gap, fit_height, frames, game_rise, slowed
from ..dodge import GAME_FRAME, Body
from ..settings import PANEL, Frames, Setting
from .base import Enemy


def gf(n):
    return n * GAME_FRAME


COMMITTED = 1.5       # s a Paragoomba rests on at least, while the hero's on his way to it


class WingedMixin:
    """Draws its wings (separate sprites in the game), flapping fast in the air and slowly
    on the ground."""
    FRAMES = (
        Frames("wing", "its wings, flapping (drawn over it)", many=True),
    )

    def _draw_wings(self, img, flap):
        if not self.wings or "wing" not in self.frames:
            return
        wing = self.frames["wing"]
        f = wing[int(self.anim / flap) % len(wing)]
        top = self.top_y - f.h + 6
        w = self.frame.w
        for side, dx in ((-1, -3), (1, w - 5)):
            im = f.get(side > 0)
            img.paste(im, (round(self.x + dx), round(top)), im)


class ParaGoomba(WingedMixin, Enemy):
    """A Paragoomba (SMB3, red): walks at him, hopping three little hops and a big one,
    then walking a while on the ground. On the ground and resting, he goes for it: the
    first stomp takes its wings (and turns the clock), and it walks on at him, a Goomba,
    to be stomped flat."""
    BEHAVIORS = ("paragoomba",)
    LONG = True
    SETTINGS = (
        Setting("anim", 8, "frames", "a step of its walk"),
        Setting("little_hop", game_rise(0x10, 2), "px", "a little hop (SMB3: 1 px a frame up, its gravity "
                "lightened to 2/16)"),
        Setting("big_hop", game_rise(0x30, 2), "px", "its big hop (as high as keeps it on the panel)"),
        Setting("rest", 80, "frames", "on the ground between rounds of hops"),
        Setting("gravity", 2, "1/16 px a frame", "pulling it down (a Goomba's 3, less its wings' 1)"),
    )
    DIFFERS = ("It doesn't start a round of hops that would bring it down near the hero, nor while he's "
               "coming for it: it rests on (ambling, and stopping short of him).",)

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
            t = self.hop_t
            self.lift = max(0.0, math.sqrt(2 * self.hop_h * self.g) * t - self.g * t * t / 2)
            if t >= total:
                self.lift, self.hop_t = 0.0, None
                self.hop_n += 1
                if self.hop_n < 4:
                    self._hop()
                else:
                    self.hop_n, self.rest = 0, gf(self.setting("rest"))
            return
        self.rest -= dt
        h = self.hero
        busy = h is not None and (h.airborne or h.state == "hunt")
        if busy:
            self.rest = max(self.rest, COMMITTED)        # (never hops while he's coming for it)
        if self.rest <= 0:
            # where a round would bring it down: (3 little hops and a big one, at its walk)
            reach = self.tune.ENEMY_SPEED * (3 * self._hop_len(self._little()) + self._hop_len(self._big()))
            ahead = self.x + self.dir * reach
            near = self.hero_x is not None and edge_gap(self.hero_x, ahead, self.frame.w) < SAFE_GAP
            if near:
                self.rest = gf(self.setting("rest"))     # (it rests on, for him to come for it)
            else:
                self._hop()

    def _little(self):
        return fit_height(self.setting("little_hop"), self.height)

    def _big(self):
        return fit_height(self.setting("big_hop"), self.height)

    def _hop(self):
        self.hop_t = 0.0
        self.hop_h = self._big() if self.hop_n == 3 else self._little()

    @property
    def v(self):
        if self.state == "walk" and self.wings and self.hop_t is None and self.rest > 0 and self.hop_n == 0:
            if self.hero_x is not None and edge_gap(self.hero_x, self.x, self.frame.w) < SAFE_GAP + 2 and self.on_screen:
                return 0.0
            return self.tune.ENEMY_SPEED * self.dir * 0.5      # (resting: ambling)
        return super().v

    def response(self, hero):
        if self.state == "walk" and self.on_screen:
            if not self.wings:
                return "go_for"
            if self.hop_t is None and self.lift == 0 and self.rest > hero.contact_time(self.height) + 0.4:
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
        super().draw(img)
        self._draw_wings(img, frames(4) if self.hop_t is not None else frames(16))


class Bomber(WingedMixin, Enemy):
    """A Bomber Paragoomba (SMB3, tan): flies in high (half off the top), over the hero,
    dropping a Micro-Goomba every 32 frames for 128; then off the far side. Micro-Goombas
    drift down; one that lands on him sticks (circling him) till he's done enough little
    hops to shake it off; ones that miss walk off. He can't jump properly with any on
    him, so he stays put till they're gone."""
    BEHAVIORS = ("bomber",)
    FRAMES = (
        Frames("micro", "the Micro-Goombas it drops", many=True),
    )
    LONG = True
    SETTINGS = (
        Setting("anim", 8, "frames", "a step of its walk (flapping)"),
        Setting("speed", slowed(30), "px/s", "flying across (SMB3: 1/2 px a frame)"),
        Setting("lift", 17, "px", "how high it flies (the game: 56 px over him; half of it off the top here)",
                game=56),
        Setting("drop_every", 32, "frames", "between Micro-Goombas"),
        Setting("drops", 4, "", "Micro-Goombas it drops (SMB3: for 128 frames)"),
        Setting("fall", 0x10, "1/16 px a frame", "a Micro-Goomba's fastest fall, drifting down"),
        Setting("hold", (3, 5), "", "little hops it takes to shake off a Micro-Goomba (SMB3: it loosens a "
                "notch a frame he presses a button, tightens one every 16, up to 5)", game=PANEL),
    )
    star_hits = False
    ducked_under = False

    def start(self):
        self.wings = True
        self.state, self.lift = "fly", self.setting("lift")
        self.speed = self.setting("speed")
        self.micros = []        # [state, x, lift, vx, vy, age, hold, phase]: "fall", "stuck", "walk", "off"
        self.dropped, self.next_drop = 0, 0.0
        self.landed_lift = 0.0
        self.hero = None

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        d = 1 if hero.x + 8 > W / 2 else -1
        x = -16.0 if d > 0 else float(W)
        e = cls(kind, frames, faces_left, x, d, behavior, tune=scene.tune)
        e.hero = hero
        return e

    def response(self, hero):
        # (his hops would take his head up into it while it's over him: they wait till it's by)
        if any(m[0] == "stuck" for m in self.micros) and edge_gap(hero.x, self.x, self.frame.w) >= 2:
            return "shake_off"
        return "watch_facing"

    @property
    def stuck(self):
        return sum(1 for m in self.micros if m[0] == "stuck")

    def act(self, dt):
        self.walked = 0.0
        hx = self.hero_x
        # drops while over him (or near): every drop_every frames
        if self.dropped < self.setting("drops") and hx is not None and abs(self.x - hx) < 20:
            self.next_drop -= dt
            if self.next_drop <= 0:
                phase = self.dropped * 3 % 7                  # each its own angle around him, same every run
                self.micros.append(["fall", self.x + 4, self.lift, 0.0, 0.0, 0.0, random.randint(*self.setting("hold")), phase])
                self.dropped += 1
                self.next_drop = gf(self.setting("drop_every"))
        landed = self._hero_landed()
        fall = self.setting("fall") / 16 * 60 * 0.695
        for m in self.micros:
            m[5] += dt
            if m[0] == "fall":
                m[4] = max(m[4] - self.gravity * 0.3 * dt, -fall)
                m[2] += m[4] * dt
                m[1] += math.sin(m[5] * 4) * 6 * dt          # drifting from side to side
                if hx is not None and m[1] < hx + 13 and m[1] + 8 > hx + 3 and m[2] < self.hero_lift + self.hero_h:
                    m[0] = "stuck"
                elif m[2] <= 0:
                    m[0], m[2] = "walk", 0.0
                    m[3] = self.tune.ENEMY_SPEED * (1 if hx is None or m[1] > hx + 4 else -1)
            elif m[0] == "stuck":
                if landed:
                    m[6] -= 1
                    if m[6] <= 0:                                 # shaken off: it flops away
                        m[0], m[4] = "off", 60.0
                        m[3] = 8 * random.choice((-1, 1))
                        m[1], m[2] = self._orbit(m)
            elif m[0] == "walk":
                m[1] += m[3] * dt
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
        """Where a stuck one is, circling him."""
        a = m[5] * 5 + m[7]
        return self.hero_x + 4 + math.cos(a) * 7, self.hero_lift + 4 + math.sin(a) * 5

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

    def draw(self, img):
        super().draw(img)
        self._draw_wings(img, frames(4))
        micro = self.frames.get("micro")
        if micro is None:
            return
        for m in self.micros:
            x, lift = self._orbit(m) if m[0] == "stuck" else (m[1], m[2])
            seq = micro if isinstance(micro, list) else [micro]
            f = seq[int(m[5] / frames(8)) % len(seq)]
            im = f.get(m[3] > 0)
            img.paste(im, (round(x), round(GROUND_Y - lift - f.h)), im)
