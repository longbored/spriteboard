"""The Hammer, Boomerang and Fire Bros (SMB3), and what each throws."""

import math
import random

from ...scene import ABOVE, W
from ..common import (
    edge_gap,
    frames,
    game_rise,
    hop_height,
    slowed,
)
from ..dodge import (
    ACROSS,
    Body,
    Missile,
    gf,
    simulate,
    to_panel,
)
from ..settings import PANEL, Frames, Setting
from .base import own_tune
from .thrower import REFUSED_LIMIT, Thrower


class Bro(Thrower):
    """What the Hammer, Boomerang and Fire Bros (SMB3) share: pacing back and forth throwing, now
    and then hopping; then walking back off, or stopping for him to stomp. Each says what it
    throws (`_missile`)."""

    STANDS = 0  # frames it stands still at each end of its pacing
    LOOKS_EVERY = 0  # frames between its turns to face him (0: it always does)
    SHOTS = 1  # things it throws at a time
    planted = False  # it's standing still to throw
    FRAMES = (Frames("throw", "throwing: its steps", many=True),)
    SETTINGS = (
        *Thrower.SETTINGS,
        Setting(
            "keep_away",
            22,
            "px",
            "the hero keeps at least this far from it (closer, he'd be under "
            "its hops; a hammer's over his head till 50-odd px out)",
            game=PANEL,
        ),
        Setting(
            "pace_speed",
            slowed(6 / 16 * 60),
            "px/s",
            "pacing back and forth (Hammer Bro: 6/16 px a frame; Boomerang and Fire Bros: 8/16)",
        ),
        Setting(
            "pace_frames",
            64,
            "frames",
            "each way it paces (Fire Bro: 48, the walk and the wait after it, at one speed)",
        ),
        Setting(
            "in",
            (0, 4),
            "px",
            "how far in from its edge it stops (it walks in from off the panel)",
            game=PANEL,
        ),
        Setting(
            "throws",
            (3, 6),
            "",
            "things it throws before it walks off or waits to be stomped",
            game=PANEL,
        ),
        Setting(
            "throw_every",
            37,
            "frames",
            "between throws (Hammer Bro: one every 32 frames in 36.6 "
            "on average; Boomerang Bro: 128 walking frames; Fire Bro: 160, two fireballs)",
        ),
        Setting(
            "hold",
            15,
            "frames",
            "in its throwing pose before it lets go (Hammer and Boomerang Bros: 15)",
        ),
        Setting("hop_every", (192, 255), "frames", "between hops"),
        Setting("hop", game_rise(0x30, 3), "px", "a hop (as high as keeps it on the panel)"),
        Setting(
            "wait",
            3.0,
            "s",
            "it waits to be stomped, done throwing, before walking off",
            game=PANEL,
        ),
    )
    DIFFERS = (
        *Thrower.DIFFERS,
        "It walks on from off the panel's edge (in the game it's already in the level).",
        "If it has held a throw 3 s for want of a way out, it throws no more (the game "
        "never holds one).",
    )

    def start(self):
        super().start()
        self.throws = random.randint(*self.setting("throws"))
        self.next_throw = gf(self.setting("throw_every")) * random.uniform(0.5, 1.0)
        self.next_hop = gf(random.uniform(*self.setting("hop_every")))
        self.hop_t = None
        self.holding = 0.0
        self.queued = 0
        self.walk_t = 0.0
        self.pace_dir = 1
        self.stand = self.x
        self.face_t = random.uniform(0.0, gf(self.LOOKS_EVERY))
        self.refused = 0.0
        self.leg = 0

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        room = 16 + min(cls.setting_in(frames, own_tune(scene, frames), "in")) + 18
        e = cls.from_far_side(scene, kind, frames, faces_left, behavior, room)
        if e is not None:
            right = W if scene.stage.ground[1] == math.inf else scene.stage.ground[1]
            e.stand = (
                random.uniform(*e.setting("in"))
                if e.dir > 0
                else right - e.frame.w - random.uniform(*e.setting("in"))
            )
        return e

    @property
    def v(self):
        if self.state == "enter":
            return self.dir * self.setting("pace_speed") * 1.5
        if self.state == "leave":
            return -self.dir * self.setting("pace_speed") * 1.5
        if self.state in ("pace", "walk") and self.walking and not self.planted:
            return self.pace_dir * self.setting("pace_speed")
        return 0.0

    def response(self, hero):
        if self.steer_onto:
            return "go_for"
        return super().response(hero)

    @property
    def steer_onto(self):
        """He goes for it as it comes in, if where it'd stand leaves him no room to dodge."""
        return super().steer_onto or (
            self.state == "enter" and self.on_screen and self.crowds_him()
        )

    def crowds_him(self):
        """Whether he can't get keep_away px from where it'll stand, however far he backs off."""
        h, w = self.hero, self.frame.w
        if h is None:
            return False
        far = h.stand_max if self.dir > 0 else h.stand_min
        return edge_gap(far, self.stand, w) < self.keep_away

    @property
    def walking(self):
        """Pacing, it stands for STANDS frames, then walks for pace_frames."""
        return self.walk_t % self._leg_time >= gf(self.STANDS)

    @property
    def _leg_time(self):
        """Seconds each way it paces, standing included."""
        return gf(self.setting("pace_frames")) + gf(self.STANDS)

    def act(self, dt):
        self.timer += dt
        if self.hero is not None:
            self._face(dt)
        if self.state == "enter":
            if 0 <= self.x <= W - self.frame.w:
                self.next_throw -= dt
            if (self.x - self.stand) * self.dir >= 0:
                self.state, self.timer = "pace", 0.0
                if self.crowds_him():  # it throws nothing: he's going for it
                    self.state, self.walked = "walk", 999.0
        elif self.state in ("pace", "walk"):
            if not self.planted:
                self._pace(dt)
            if self.state == "pace":
                self._throwing(dt)
            elif (
                self.state == "walk"
                and self.timer > self.setting("wait")
                and not self.hit
                and not (
                    self.hero is not None and (self.hero.airborne or self.hero.state == "hunt")
                )
            ):
                self.state, self.timer = "leave", 0.0
        self._hop(dt)

    def _step(self):
        """Moving, the leg it's on (stopped, it stays on the last). `frame` keeps it up to date, but
        not in its throwing pose, so it's also done as a throw ends."""
        if self.v != 0:
            self.leg = int(self.anim / self.step_time) % len(self.frames["walk"])

    def _face(self, dt):
        self.face_t -= dt
        if self.face_t <= 0:
            self.face_t += gf(self.LOOKS_EVERY)
            self._face_hero()

    def _body(self):
        # anywhere it might pace to, and as high as it hops
        if self.state not in ("pace", "walk"):
            return super()._body()
        span = self.setting("pace_speed") * gf(self.setting("pace_frames"))
        return Body(
            self.x - span,
            0.0,
            self.frame.w + 2 * span,
            self.height + hop_height(self, self.setting("hop")),
            0.0,
            1,
        )

    @property
    def top_max(self):
        """How high a jump onto it must clear: on a taller panel, where it hops as high as in
        the game, the top of the hop it's in."""
        if ABOVE and self.hop_t is not None and self.state in ("pace", "walk"):
            return self.height + hop_height(self, self.setting("hop"))
        return self.lift + self.height

    @property
    def turns_in(self):
        """Seconds till it next turns, stops or sets off (so he doesn't jump at it just before)."""
        if self.state not in ("pace", "walk"):
            return math.inf
        stop = gf(self.STANDS)
        r = self.walk_t % self._leg_time
        return stop - r if r < stop else self._leg_time - r

    def _pace(self, dt):
        before = self.walk_t
        self.walk_t += dt
        if int(self.walk_t / self._leg_time) != int(before / self._leg_time):
            self.pace_dir = -self.pace_dir
        w = self.frame.w
        x0, x1 = self.floor
        lo = 0.0 if x0 == -math.inf else max(0.0, float(x0))
        hi = float(W - w) if x1 == math.inf else min(float(W - w), x1 - w)
        if self.hero_x is not None and self.state == "pace":
            gap = self.keep_away
            if self.pace_dir > 0:
                hi = min(hi, self.hero_x - gap - w)
            else:
                lo = max(lo, self.hero_x + 16 + gap)
        if lo <= hi and (self.x < lo or self.x > hi):
            self.x = min(max(self.x, lo), hi)
            self.pace_dir = 1 if self.x <= lo else -1
        elif self.x < 0 or self.x > W - w:
            self.x = min(max(self.x, 0.0), float(W - w))
            self.pace_dir = 1 if self.x <= 0 else -1

    def _hop(self, dt):
        if self.state not in ("pace", "walk"):
            return
        if self.hop_t is None:
            self.next_hop -= dt
            if (
                self.next_hop <= 0
                and self.holding <= 0
                and (self.hero is None or not self.hero.airborne)
            ):
                self.hop_t, self.next_hop = 0.0, gf(random.uniform(*self.setting("hop_every")))
        else:
            h = hop_height(self, self.setting("hop"))
            g = self.gravity
            total = 2 * math.sqrt(2 * h / g)
            self.hop_t += dt
            t = self.hop_t
            self.lift = max(0.0, math.sqrt(2 * h * g) * t - g * t * t / 2)
            if t >= total:
                self.hop_t, self.lift = None, 0.0

    def _counts(self):
        """Whether its throw timer runs on now: not while it holds a throw."""
        return self.holding <= 0

    def _throwing(self, dt):
        if self._counts():
            self.next_throw -= dt
        if self.holding > 0:
            self.holding -= dt
            if self.holding <= 0:
                self._step()
                m = self._missile()
                if self.can_throw(m):
                    self.missiles.append(m)
                    self.throws -= 1
                    self.queued -= 1
                    self.refused = 0.0
                    if self.queued > 0:
                        self.holding = gf(32)
                else:
                    self.refused += 0.05
                    if self.refused > REFUSED_LIMIT:
                        self.throws, self.queued, self.holding = 0, 0, 0.0
                    else:
                        self.holding = 0.05
            return
        if self.throws <= 0:
            if not self.missiles:
                if self.plan == "stomp":
                    self.state, self.timer, self.walked = "walk", 0.0, 999.0
                else:
                    self.state, self.timer = "leave", 0.0
            return
        if self.next_throw <= 0 and self.hop_t is None and self.walking:
            self.next_throw = gf(self.setting("throw_every"))
            self.queued = self.SHOTS
            self.holding = gf(self.setting("hold"))

    def _missile(self):
        """What it throws next, as it leaves its hand."""
        raise NotImplementedError

    def kick(self, direction):
        pass

    @property
    def frame(self):
        if self.state == "fall":
            return self.frames["walk"][0]
        if self.holding > 0 and "throw" in self.frames:
            throw = self.frames["throw"]
            if not isinstance(throw, list):
                return throw
            return throw[
                max(
                    0,
                    min(int((gf(self.setting("hold")) - self.holding) / frames(8)), len(throw) - 1),
                )
            ]
        self._step()
        walk = self.frames["walk"]
        return walk[min(self.leg, len(walk) - 1)]


class HammerBro(Bro):
    """A Hammer Bro: throws its hammers high, over the head of anyone close to it."""

    BEHAVIORS = ("hammer_bro",)
    FRAMES = (Frames("hammer", "its hammer, in its hand and thrown", many=True),)
    SETTINGS = (
        *(s for s in Bro.SETTINGS if s.key != "keep_away"),
        Setting(
            "keep_away",
            10,
            "px",
            "the hero keeps at least this far from it, and comes in to about this far: its hammers "
            "go over his head there",
            game=PANEL,
        ),
        Setting(
            "across",
            0.75,
            "",
            "how far its hammers go, of SMB3's distance: as far as still comes down on the panel",
            game=1,
        ),
        Setting("hand", 6, "px", "how far back from its front edge the hammer it holds reaches"),
    )
    DIFFERS = (
        "Its hammers go most of the game's distance across, not a third of it as everything else "
        "here does (so there's room under one close to him).",
    )

    @property
    def come_under(self):
        return self.state == "pace"

    def _missile(self):
        d, w = self.dir, self.frame.w
        x = self.x + (w - 8 if d > 0 else -8) - d * (self.setting("hand") - 6)
        return hammer(x, self.lift + self.height - 6, d, self.setting("across"))

    def _draw_front(self, img):
        if self.holding > 0 and "hammer" in self.frames:
            f = self.frames["hammer"][0]
            im = f.get(self.dir > 0)
            hand = self.setting("hand")
            x = self.x + (self.frame.w - hand if self.dir > 0 else hand - f.w)
            img.paste(im, (round(x), round(self.top_y - f.h + 6)), im)


class BoomerangBro(Bro):
    """A Boomerang Bro: stands a moment each time it turns, and its boomerang comes back."""

    BEHAVIORS = ("boomerang_bro",)
    STANDS = 16
    LOOKS_EVERY = 16
    FRAMES = (Frames("boomerang", "its boomerang, spinning", many=True),)
    DIFFERS = (
        "It throws every 128 walking frames on average, evenly; in the game it's every 64, then "
        "192, walking frames.",
        "Its boomerangs go the game's distance across, not a third of it as everything else here "
        "does (so one turns round off the panel).",
    )

    def _keep(self, m):
        return not m.done  # (off the side, it's still on its way back)

    def _counts(self):
        """Only while it walks: the game counts its walking frames alone, its throw pose included."""
        return self.walking

    def _held(self):
        """Where it holds its boomerang before it throws: the game's (PRG007 Hammer_XOff /
        Hammer_YOff), 8 px back across and its top 3 px under the top of the Bro's 32 px:
        (x of its 16 px frame, px its top is over the Bro's)."""
        return self.x - 8 * self.dir, 32 - 3 - self.height

    def _missile(self):
        x, top = self._held()
        return boomerang(x + 2, self.lift + self.height + top - 16 + 3, self.dir)

    def _draw_front(self, img):
        if self.holding > 0 and "boomerang" in self.frames:
            im = self.frames["boomerang"][0].get(self.dir > 0)
            x, top = self._held()
            img.paste(im, (round(x), round(self.top_y - top)), im)


class FireBro(Bro):
    """A Fire Bro: stands still to spit two fireballs, 32 frames apart."""

    BEHAVIORS = ("fire_bro",)
    SHOTS = 2
    FRAMES = (Frames("fireball", "its fireball", many=True),)
    DIFFERS = (
        "It stands still 48 frames to spit, always; in the game it's 48 or 80.",
        "Its fireballs bounce on off the panel's side (the game's go till they hit a wall).",
    )

    @property
    def planted(self):
        return self.holding > 0

    def _missile(self):
        d, w = self.dir, self.frame.w
        return fireball(self.x + (w - 4 if d > 0 else -4), self.lift + 12, d)


def hammer(x, lift, d, across):
    """A Hammer Bro's hammer (SMB3): up at 3 px a frame, pulled down 2/16 a frame, across
    at 18/16, `across` of that here (not a third, as everything else), so it comes down 40 to
    50 px out, well over the head of anyone close to him."""
    pts = simulate(0, 0, 0x12 * d, 0x30, 2, 140, cap=0x6E)
    return Missile(to_panel(pts, x, lift, across), 12, 12, "hammer", frames(4), flip=d > 0)


def boomerang(x, lift, d):
    """A Boomerang Bro's boomerang (SMB3): out at 2 px a frame for 64 frames, then
    turning back at 1/16 a frame; up at 22/16, slowing 1/16 every other frame till it's
    coming down at 18/16, then levelling out, 10 px under where it set off: it comes back
    through small Mario's middle. It goes the game's distance across, not a third of it, so
    it turns round well off the panel. Ends back at its hand (caught), or off the side."""
    state = {"phase": 0}

    def accel(n, vx, vy):
        if n >= 64 and abs(vx - (-0x20 * d)) > 0:
            vx -= d
        if n % 2 == 0:
            if state["phase"] == 0:
                vy -= 1
                if vy <= -0x12:
                    state["phase"] = 1
            elif state["phase"] == 1:
                vy = min(vy + 1, 0)
                if vy == 0:
                    state["phase"] = 2
        return vx, vy

    pts = simulate(0, 0, 0x20 * d, 0x16, 0, 360, accel=accel)
    panel = to_panel(pts, x, lift, 1)
    for i in range(70, len(panel)):
        if (panel[i][0] - x) * d <= 0:
            panel = panel[: i + 1]
            break
    return Missile(panel, 12, 10, "boomerang", frames(4), flip=d > 0)


def fireball(x, lift, d):
    """A Fire Bro's fireball (SMB3): spat down at 2 px a frame and across at 2. Each frame it
    moves, then is pulled down 4/16 a frame while it rises or falls under 3 px a frame, 2/16
    after that (110/16 at most). Into the floor, it's put 3 px up and bounces up at 44/16."""
    sx, sy, vx, vy = 0.0, lift * 16.0, 0x20 * d, -0x20
    pts = []
    for _ in range(300):
        pts.append((sx / 16, sy / 16))
        sx, sy = sx + vx, sy + vy
        if vy > -0x6E:
            vy -= 2
        if vy > -0x30:
            vy -= 2
        if sy < 0:
            sy, vy = sy + 3 * 16, 0x2C
    panel = [(x + (px - pts[0][0]) * ACROSS, py) for px, py in pts]
    return Missile(panel, 7, 7, "fireball", frames(4), flip=d > 0)
