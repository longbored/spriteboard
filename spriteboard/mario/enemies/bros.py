"""Enemies on foot that throw things the hero dodges (SMB3): the Hammer, Boomerang and
Fire Bros, Spike and his spike balls, the Buster Beetle and its ice block, and the
walking Ptooie juggling its spike ball.

What they throw flies along paths worked out frame by frame from the game
(dodge.Missile), and the hero gets out of its way (Responses.dodge: he ducks, steps aside
or hops, whichever keeps him clear of all of it). Nothing is thrown that he has no way
out of: before each throw it asks (dodge.dodgeable), and holds it if not.

A Bro walks on from the side away from him and does its thing a while (`plan`): then
it either walks back off ("leave": he lets it go), or stops throwing, its things all
landed, for him to stomp ("stomp"). Spike and the Buster Beetle throw, then come at
him to be stomped. A Ptooie can't be stomped (its ball's over its head): it walks on,
juggles a while, and walks back off, and he keeps clear of it.

With the star he runs into any of them: a Bro, Spike or the Buster Beetle is knocked
over and away, as by the star in the game, and the Ptooie vanishes in a puff of smoke
(SMB3: a Piranha Plant's "poof" death). Whatever they've thrown that he runs into
puffs away too, as the game's star does to a hammer or a spike ball, and what's still
in the air once its thrower is knocked out puffs away then (the game's flies on).
The puff is the game's own ("games" → "SMB3" → "puff"), which the scene hands its
enemies as their "poof".

Their own times go by the game's frames, each GAME_FRAME s here (as what they throw
does), so a hammer's flight and the time between hammers keep the game's proportions.
"""

import math
import random

from PIL import ImageOps

from ...scene import ABOVE, GROUND_Y, WIDER, W
from ..common import (
    SAFE_GAP,
    art_height,
    edge_gap,
    frames,
    game_rise,
    hop_height,
    slowed,
)
from ..dodge import ACROSS, GAME_FRAME, Body, Missile, dodgeable, simulate, to_panel
from ..settings import PANEL, Frames, Setting
from .base import PUFF_FRAME, Enemy

LEAST_LEDGE = 48  # px of floor he must have for one of them to come on, with a drop beside it


def gf(n):
    """Seconds here of n of the game's frames (for what's timed with what it throws)."""
    return n * GAME_FRAME


class Thrower(Enemy):
    """What the throwers share: what they've thrown (`missiles`), the hero's dodging of
    it, and a body that hurts him."""

    BEHAVIORS = ()
    FRAMES = (Frames("poof", "the puff it leaves, gone (else the game's own puff)", many=True),)
    LONG = True
    star_hits = True
    ON_FOOT = True  # (with the star, the scene sends them too, for him to run into)
    SETTINGS = (
        Setting(
            "keep_away", SAFE_GAP, "px", "the hero keeps at least this far from it", game=PANEL
        ),
    )
    DIFFERS = (
        "It throws only what the hero can get out of the way of (he ducks, steps aside "
        "or hops), and holds its throw otherwise.",
    )

    def start(self):
        self.missiles = []
        # what it threw that's puffed away: [x, lift (its middle), age]
        self.puffs = []
        self.plan = random.choice(("stomp", "leave"))
        self.state, self.timer, self.clock = "enter", 0.0, 0.0
        self.home = self.x
        self.hero = None  # (the scene keeps it up to date)

    # --- for the hero ------------------------------------------------------------------
    def threats(self):
        """What would hurt him from here on: what it threw, and itself."""
        out = [m for m in self.missiles if m.hurts]
        if self.state not in ("fall", "squished", "puff"):
            out.append(self._body())
        return out

    def hazards(self):
        """What would hurt him if he touched it, now (for the checks): (x, lift, w, h) each."""
        out = [m.box() for m in self.missiles if m.hurts and m.at() is not None]
        if self.state not in ("fall", "squished", "puff", "walk"):
            out.append((self.x + 1, self.lift, self.frame.w - 2, self.height))
        return out

    def _body(self):
        """Itself, as somewhere he's not to be: where it is, moving as it is."""
        return Body(self.x, self.lift, self.frame.w, self.height, self.v, 1)

    @property
    def keep_away(self):
        return self.setting("keep_away")

    def response(self, hero):
        if self.state in ("enter", "pace", "throw", "aim", "leave", "juggle"):
            return "dodge"
        if self.state == "walk":
            return "dodge" if self.missiles else ("go_for" if self.on_screen else "dodge")
        return None

    @property
    def in_view(self):
        return self.on_screen or any(
            m.at() is not None and -m.w < m.at()[0] < W for m in self.missiles
        )

    def can_throw(self, m):
        """Whether to let this one go now: he's on the floor, and has a way out of it and
        everything else of ours."""
        h = self.hero
        if h is None or h.airborne or h.state not in ("idle", "watch", "walk", "hunt"):
            return False
        return dodgeable(h, [*self.threats(), m])

    # --- moving -----------------------------------------------------------------------
    def update(self, dt):
        for m in self.missiles:
            m.age += dt
        self.missiles = [m for m in self.missiles if not m.done and self._keep(m)]
        h = self.hero
        if h is not None and h.star > 0:
            # with the star, what he runs into puffs away
            tall = art_height(h.look.stand)
            self._puff_missiles(
                lambda x, lift, w, hh: (
                    x < h.x + 14 and x + w > h.x + 2 and lift < h.lift + tall and lift + hh > h.lift
                )
            )
        for p in self.puffs:
            p[2] += dt
        self.puffs = [p for p in self.puffs if p[2] < self._puff_time()]
        super().update(dt)

    # --- the star ---------------------------------------------------------------------
    def star_prey(self, current=True):
        # with the star he runs into it whatever it's doing, once it's in view
        if not current:
            return super().star_prey(current)
        return (
            self.star_hits
            and self.on_screen
            and self.state not in ("fall", "squished", "puff", "thrown")
        )

    def star_hit(self, direction):
        self._puff_missiles()
        super().star_hit(direction)

    def _puff_time(self):
        return PUFF_FRAME * len(self.frames.get("poof", ()))

    def _puff_missiles(self, touching=None):
        """What it's thrown (all of it, or what `touching` says of its box) puffs away."""
        keep = []
        for m in self.missiles:
            p = m.at()
            if p is not None and m.hurts and (touching is None or touching(*m.box())):
                if "poof" in self.frames:
                    self.puffs.append([p[0] + m.w / 2, p[1] + m.h / 2, 0.0])
            else:
                keep.append(m)
        self.missiles = keep

    def _draw_puffs(self, img):
        poof = self.frames.get("poof")
        for x, lift, age in self.puffs if poof else ():
            f = poof[min(int(age / PUFF_FRAME), len(poof) - 1)]
            im = f.get()
            if int(age / frames(8)) % 2:  # (SMB3: flipping upside down every 8 frames)
                im = ImageOps.flip(im)
            img.paste(im, (round(x - f.w / 2), round(GROUND_Y - lift - f.h / 2)), im)

    def _keep(self, m):
        p = m.at()
        return p is not None and -m.w - 8 < p[0] < W + 8 and p[1] > -(m.h + 8)

    @property
    def gone(self):
        if self.missiles or self.puffs:
            return False
        if self.state == "puff":
            return self.timer >= self._puff_time()
        if self.state in ("fall", "squished", "thrown"):
            return super().gone
        if self.state == "leave":
            return self.x < -self.frame.w - 1 or self.x > W + 1
        return False

    def stomp(self):
        self.missiles = [m for m in self.missiles if m.hurts]
        self.state, self.vy, self.flips, self.still, self.speed = "fall", 0.0, True, False, None

    def _bounce_off(self, hero):
        hero.away = hero.x

    def _draw_behind(self, img):
        self._draw_puffs(img)
        for m in self.missiles:
            p = m.at()
            if p is None:
                continue
            seq = self.frames[m.name]
            f = seq[int(m.age / m.anim) % len(seq)] if isinstance(seq, list) else seq
            im = self._missile_image(m, f)
            img.paste(
                im, (round(p[0] + (m.w - f.w) / 2), round(GROUND_Y - p[1] - (m.h + f.h) / 2)), im
            )

    def _missile_image(self, m, f):
        """What it threw, as drawn now (f, its frame)."""
        return f.get(m.flip)

    @classmethod
    def from_far_side(cls, scene, kind, frames, faces_left, behavior, room):
        """One walking on from the side further from him (he steps over first if there
        isn't `room` px between him and that side)."""
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        w = frames["walk"][0].w
        left = scene.stage.from_left(hero.x)
        if WIDER:  # (as much as there is, if there's a drop)
            most = hero.stand_max if left else W - 16 - hero.stand_min
            if most < LEAST_LEDGE:  # a ledge too short for the two of them
                scene.director.try_later()
                return None
            room = min(room, most)
        if (hero.x if left else W - 16 - hero.x) < room:
            scene.director.step_aside(kind, W - 16 if left else 0)
            return None
        scene.director.pending = None
        x, d = (-float(w), 1) if left else (float(W), -1)
        e = cls(kind, frames, faces_left, x, d, behavior, tune=scene.tune)
        e.home = x
        e.hero = hero
        return e

    @classmethod
    def takes(cls, spec, tune):
        return 14.0


# s a Bro holds a throw for want of a way out of it before it stops throwing (so it's not held
# forever)
REFUSED_LIMIT = 3.0


class Bro(Thrower):
    """A Hammer, Boomerang or Fire Bro (SMB3): walks on a way, then paces back and forth
    throwing, now and then hopping; then walks back off, or stops for him to stomp."""

    BEHAVIORS = ("hammer_bro", "boomerang_bro", "fire_bro")
    FRAMES = (
        Frames("throw", "throwing: its steps", many=True),
        Frames("hammer", "a Hammer Bro's hammer, in his hand and thrown", many=True),
        Frames("boomerang", "a Boomerang Bro's boomerang, spinning", many=True),
        Frames("fireball", "a Fire Bro's fireball", many=True),
    )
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
        "A Boomerang Bro throws every 128 walking frames on average, evenly; in the game "
        "it's every 64, then 192, walking frames.",
        "A Fire Bro stands still 48 frames to spit, always; in the game it's 48 or 80.",
        "Hammers and boomerangs go the game's distances across, not a third of them as "
        "everything else here does (so there's room under a hammer close to him, and a "
        "boomerang turns round off the panel).",
        "A Fire Bro's fireballs bounce on off the panel's side (the game's go till they "
        "hit a wall).",
    )

    def _keep(self, m):
        # a boomerang off the side is still on its way back (it turns round off the panel)
        if m.name == "boomerang":
            return not m.done
        return super()._keep(m)

    def start(self):
        super().start()
        self.throws = random.randint(*self.setting("throws"))
        self.next_throw = gf(self.setting("throw_every")) * random.uniform(0.5, 1.0)
        self.next_hop = gf(random.uniform(*self.setting("hop_every")))
        self.hop_t = None
        self.holding = 0.0  # s left in its throwing pose
        self.queued = 0  # throws still to let go (a Fire Bro's two)
        self.walk_t = 0.0
        self.pace_dir = 1
        self.stand = self.x
        self.face_t = random.uniform(0.0, gf(16))  # (a Boomerang Bro turns to him every 16 frames)
        self.refused = 0.0  # s its throw has been held for want of a way out
        # which step of its walk it's on (kept while it stands)
        self.leg = 0

    def __init__(self, kind, frames, faces_left, x, direction, behavior="hammer_bro", tune=None):
        self.behavior = behavior
        super().__init__(kind, frames, faces_left, x, direction, behavior, tune)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        room = 16 + min(cls.setting_in(frames, scene.tune, "in")) + 18
        e = cls.from_far_side(scene, kind, frames, faces_left, behavior, room)
        if e is not None:
            e.stand = (
                random.uniform(*e.setting("in"))
                if e.dir > 0
                else W - e.frame.w - random.uniform(*e.setting("in"))
            )
        return e

    @property
    def v(self):
        if self.state == "enter":
            return self.dir * self.setting("pace_speed") * 1.5
        if self.state == "leave":
            return -self.dir * self.setting("pace_speed") * 1.5
        if self.state in ("pace", "walk") and self.walking and not self.spitting:
            return self.pace_dir * self.setting("pace_speed")
        return 0.0

    @property
    def walking(self):
        """Pacing, it walks for pace_frames, then (a Boomerang Bro) stands a moment."""
        period = gf(self.setting("pace_frames"))
        if self.behavior == "boomerang_bro":
            return (self.walk_t % (period + gf(16))) >= gf(16)
        return True

    @property
    def spitting(self):
        """A Fire Bro stood still while it spits its two fireballs (32 frames apart), and the gap."""
        return self.behavior == "fire_bro" and self.holding > 0

    def act(self, dt):
        self.timer += dt
        if self.hero is not None:
            self._face(dt)
        if self.state == "enter":
            if 0 <= self.x <= W - self.frame.w:
                self.next_throw -= dt  # (in view: its first throw's time runs from here)
            if (self.x - self.stand) * self.dir >= 0:
                self.state, self.timer = "pace", 0.0
        elif self.state in ("pace", "walk"):
            # (a Fire Bro's pacing waits while it spits, as the game's)
            if not self.spitting:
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
                self.state, self.timer = "leave", 0.0  # (not while he's on his way to it)
        self._hop(dt)

    def _face(self, dt):
        """Turns to him: a Boomerang Bro only every 16 game frames (the game's), the rest every frame."""
        if self.behavior != "boomerang_bro":
            self._face_hero()
            return
        self.face_t -= dt
        if self.face_t <= 0:
            self.face_t += gf(16)
            self._face_hero()

    def _body(self):
        # anywhere it might pace to (it turns round as it goes), and as high as it hops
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
        """How high a jump onto it has to be clear of: on a taller panel, where it hops as high as
        in the game, the top of the hop it's in."""
        if ABOVE and self.hop_t is not None and self.state in ("pace", "walk"):
            return self.height + hop_height(self, self.setting("hop"))
        return self.lift + self.height

    @property
    def turns_in(self):
        """Seconds till its pacing next changes its walk (it turns, or a Boomerang Bro stops
        or sets off again): for him not to jump at it just before it does."""
        if self.state not in ("pace", "walk"):
            return math.inf
        period = gf(self.setting("pace_frames"))
        stop = gf(16) if self.behavior == "boomerang_bro" else 0.0
        r = self.walk_t % (period + stop)
        return stop - r if r < stop else period + stop - r

    def _pace(self, dt):
        period = gf(self.setting("pace_frames"))
        before = self.walk_t
        self.walk_t += dt
        span = period + (gf(16) if self.behavior == "boomerang_bro" else 0.0)
        if int(self.walk_t / span) != int(before / span):
            self.pace_dir = -self.pace_dir
        # (never off the panel, nor too near him)
        w = self.frame.w
        if self.x < 0 or self.x > W - w:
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
        """Whether its throw timer runs on now: a Boomerang Bro's only while it walks (the game
        counts its walking frames alone, its throw pose included); the rest's not while holding."""
        if self.behavior == "boomerang_bro":
            return self.walking
        return self.holding <= 0

    def _throwing(self, dt):
        if self._counts():
            self.next_throw -= dt
        if self.holding > 0:
            self.holding -= dt
            if self.holding <= 0:
                m = self._missile()
                if self.can_throw(m):
                    self.missiles.append(m)
                    self.throws -= 1
                    self.queued -= 1
                    self.refused = 0.0
                    if self.queued > 0:
                        self.holding = gf(32)  # (a Fire Bro: the second fireball)
                else:
                    self.refused += 0.05
                    # (held too long: its throws are done, as if all landed)
                    if self.refused > REFUSED_LIMIT:
                        self.throws, self.queued, self.holding = 0, 0, 0.0
                    else:
                        self.holding = 0.05  # (not yet: he has no way out of it)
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
            self.queued = 2 if self.behavior == "fire_bro" else 1
            self.holding = gf(self.setting("hold"))

    def _missile(self):
        """What it lets go of, from its hand, towards him."""
        d, w = self.dir, self.frame.w
        if self.behavior == "boomerang_bro":
            x, top = self._boomerang_held()
            # (its 12 by 10 middle)
            return boomerang(x + 2, self.lift + self.height + top - 16 + 3, d)
        if self.behavior == "fire_bro":
            return fireball(self.x + (w - 4 if d > 0 else -4), self.lift + 12, d)
        return hammer(self.x + (w - 8 if d > 0 else -8), self.lift + self.height - 6, d)

    def kick(self, direction):
        pass

    @property
    def frame(self):
        if self.state in ("fall",):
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
        walk = self.frames["walk"]
        # (its legs stay where they were while it stands: a Boomerang Bro's stop)
        if self.v != 0:
            self.leg = int(self.anim / self.step_time) % len(walk)
        return walk[min(self.leg, len(walk) - 1)]

    def _boomerang_held(self):
        """Where a Boomerang Bro holds its boomerang, raised behind it before it throws: the
        game's (PRG007 Hammer_XOff / Hammer_YOff), 8 px back across and its top 3 px under
        the top of the Bro's 32 px: (x of its 16 px frame, px its top is over the Bro's)."""
        return self.x - 8 * self.dir, 32 - 3 - self.height

    def _draw_front(self, img):
        if self.behavior == "boomerang_bro" and self.holding > 0 and "boomerang" in self.frames:
            # the boomerang in its hand, raised behind it, while it holds it (as the game draws it)
            f = self.frames["boomerang"][0]
            im = f.get(self.dir > 0)
            x, top = self._boomerang_held()
            img.paste(im, (round(x), round(self.top_y - top)), im)
        # the hammer in its hand, raised, while it holds it
        if self.behavior == "hammer_bro" and self.holding > 0 and "hammer" in self.frames:
            f = self.frames["hammer"][0]
            im = f.get(self.dir > 0)
            hx = self.x + (self.frame.w - 6 if self.dir > 0 else -f.w + 6)
            img.paste(im, (round(hx), round(self.top_y - f.h + 6)), im)


def hammer(x, lift, d):
    """A Hammer Bro's hammer (SMB3): up at 3 px a frame, pulled down 2/16 a frame, across
    at 18/16, spinning, on down through the floor. It goes the game's distance across, not
    a third of it as everything else does, so it comes down 50-odd px out from his hand,
    well over the head of anyone close to him (as a player stands, to be under it): mostly
    off the panel, and up 36 px, off the top of it."""
    pts = simulate(0, 0, 0x12 * d, 0x30, 2, 140, cap=0x6E)
    return Missile(to_panel(pts, x, lift, 1), 12, 12, "hammer", frames(4), flip=d > 0)


def boomerang(x, lift, d):
    """A Boomerang Bro's boomerang (SMB3): out at 2 px a frame for 64 frames, then
    turning back at 1/16 a frame; up at 22/16, slowing 1/16 every other frame till it's
    coming down at 18/16, then levelling out, 10 px under where it set off: let go of from
    its hand, just over small Mario's head, it comes back through his middle. It goes the
    game's distance across, not a third of it as everything else does, so it turns round
    well off the panel and comes back past him quickly enough to hop. Back to its hand
    (caught), or off the side."""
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
    # caught again once it's back where it set off
    for i in range(70, len(panel)):
        if (panel[i][0] - x) * d <= 0:
            panel = panel[: i + 1]
            break
    return Missile(panel, 12, 10, "boomerang", frames(4), flip=d > 0)


def fireball(x, lift, d):
    """A Fire Bro's fireball (SMB3): spat down at 2 px a frame and across at 2 (towards him).
    Each frame it moves, then is pulled down 4/16 a frame while it rises or falls under 3 px
    a frame, 2/16 after that (110/16 a frame at most). Into the floor, it's put 3 px up and
    bounces up at 44/16, 16.5 px more (a peak of 17 to 19.5 px), on and on (the game's goes
    till it hits a wall)."""
    sx, sy, vx, vy = 0.0, lift * 16.0, 0x20 * d, -0x20  # 1/16 px; up is +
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


# Spike's ball flies this high off the floor: clear of small Mario's head by a px (the game: 14,
# which its hit boxes let pass over him; small Mario can't duck)
BALL_LIFT = 16
# His pull, by the frames left of it (the game's timer, 58 down), as the game's tables
# (PRG002 Spike_Frames, by timer / 4, and Spike_XOff / Spike_YOff, by timer / 2): his
# frame (2 and 3 his "pull" frames, head back; 4 his "throw" frame, upright, the ball
# held over his head) and where the ball is, px across (towards his back) and up from
# behind his head (at 0 it's hidden behind him).
SPIKE_FRAMES = (4, 4, 4, 4, 4, 2, 2, 3, 3, 3, 3, 2, 2, 2, 2)
SPIKE_XOFF = (0, 2, 3, 2, 1) + (0,) * 25
SPIKE_YOFF = (0, 12, 12, 12, 12, 12, 12, 14, 16, 17, 18, 18, 17, 16, 14, 12, 10, 7, 4, 1) + (
    0,
) * 10


class Spike(Thrower):
    """Spike (SMB3): walks on, stops a way off, brings a spike ball up out of his mouth
    over his head (58 frames) and throws it, level, at him; a ball or two, then he comes
    at him to be stomped."""

    BEHAVIORS = ("spike",)
    FRAMES = (
        Frames("pull", "bringing the spike ball up out of his mouth", many=True),
        Frames("throw", "throwing it", many=True),
        Frames("ball", "the spike ball", need=True, many=True),
    )
    SETTINGS = (
        *Thrower.SETTINGS,
        Setting("speed", slowed(30), "px/s", "walking (SMB3: 1/2 px a frame)"),
        Setting(
            "pull",
            58,
            "frames",
            "bringing the ball up over his head (the game's sequence of frames, "
            "and of the ball's rise, plays over it)",
        ),
        Setting("ball_speed", 0x20, "1/16 px a frame", "the ball, thrown (here slowed)"),
        Setting("throws", (1, 2), "", "balls he throws before coming for him", game=PANEL),
        Setting("gap", (20, 32), "px", "how far off him he stops to throw", game=PANEL),
    )
    DIFFERS = (
        *Thrower.DIFFERS,
        "He stays stopped between his throws; in the game he walks on between them "
        "(after his last he does here too).",
        "His ball flies 2 px higher than the game's, to clear small Mario's head (a "
        "bigger hero ducks it).",
    )

    def start(self):
        super().start()
        self.throws = random.randint(*self.setting("throws"))
        self.gap = random.uniform(*self.setting("gap"))
        self.pull_t = None

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        return cls.from_far_side(scene, kind, frames, faces_left, behavior, 40)

    @property
    def v(self):
        if self.state in ("enter", "walk") and not (
            self.state == "enter" and self.pull_t is not None
        ):
            return self.dir * self.setting("speed")
        return 0.0

    def act(self, dt):
        if self.hero is not None and self.state in ("enter", "walk", "aim"):
            self._face_hero(band=2)
        if self.state == "enter" and self.hero is not None and self.on_screen and self.x == self.x:
            w = self.frame.w
            if edge_gap(self.hero.x, self.x, w) <= self.gap and 0 <= self.x <= W - w:
                self.state, self.pull_t = "aim", 0.0
        elif self.state == "aim":
            self.pull_t += dt
            if self.pull_t >= gf(self.setting("pull")):
                m = self._ball()
                if self.can_throw(m):
                    self.missiles.append(m)
                    self.throws -= 1
                    if self.throws > 0:
                        self.state, self.timer, self.pull_t = "throw", 0.0, None
                    else:
                        # as the game's: he walks on as soon as it's gone
                        self.state, self.pull_t, self.walked = "walk", None, 999.0
                else:
                    # holds it up till he can get out of its way (as the game's, with its timer at 2)
                    self.pull_t = gf(self.setting("pull") - 2)
        elif self.state == "throw":
            self.timer += dt
            if self.timer >= gf(8):
                self.state, self.pull_t = "aim", 0.0

    def _ball(self):
        f = self.frames["ball"][0]
        x = self.x + (self.frame.w / 2) - f.w / 2
        speed = self.setting("ball_speed") * self.dir
        pts = [(x + speed / 16 * ACROSS * n, BALL_LIFT) for n in range(400)]
        return Missile(pts, f.w - 2, f.h - 2, "ball", frames(4))

    def _timer(self):
        """The game's timer for his pull: its frames left (58 at the start)."""
        pull = self.setting("pull")
        return max(0, min(round(pull - self.pull_t / GAME_FRAME), pull))

    @property
    def frame(self):
        if self.state == "aim":
            n = SPIKE_FRAMES[min(self._timer() >> 2, len(SPIKE_FRAMES) - 1)]
            if n == 4 and "throw" in self.frames:
                return self.frames["throw"][0]
            pull = self.frames.get("pull")
            if n in (2, 3) and pull:
                return pull[min(n - 2, len(pull) - 1)]
            return self.frames["walk"][0]
        if self.state == "throw":
            return self.frames["walk"][0]  # (between throws: stood, as he lets go)
        return super().frame

    def _draw_behind(self, img):
        super()._draw_behind(img)
        if self.state == "aim":
            # the ball, up from behind his head (as the game's, drawn behind him)
            i = min(self._timer() >> 1, len(SPIKE_YOFF) - 1)
            if SPIKE_YOFF[i]:
                f = self.frames["ball"][0]
                im = f.get()
                x = self.x + (self.frame.w - f.w) / 2 - self.dir * SPIKE_XOFF[i]
                img.paste(im, (round(x), round(self.top_y + 1 - SPIKE_YOFF[i])), im)

    @property
    def gone(self):
        if self.state in ("enter", "aim", "throw") or self.missiles:
            return False
        return super().gone or (
            self.state == "walk" and (self.x < -self.frame.w - 1 or self.x > W + 1)
        )

    def stomp(self):
        # not squashed (the game's OA2_NOSHELLORSQUASH): killed, flipped over and off the bottom
        self.missiles = [m for m in self.missiles if m.hurts]
        self.state, self.vy, self.flips, self.still, self.speed = "fall", 0.0, True, False, None


LAND_SHORT = 6  # px short of the hero a Buster Beetle's block comes down
# The thrown block's colors (its own: palette 2's green and white) in each of the four sprite
# palettes it flashes through, as the sheet has them: 0 Mario's, 1 a Cheep Cheep's, 2 its own,
# 3 the Buster Beetle's (black stays black in all four).
_GREEN, _WHITE = (92, 228, 48), (255, 255, 255)
BLOCK_PALETTES = (
    {_GREEN: (181, 49, 32), _WHITE: (255, 204, 197)},
    {_GREEN: (181, 49, 32), _WHITE: (255, 255, 255)},
    {},
    {_GREEN: (234, 158, 34), _WHITE: (255, 204, 197)},
)


class BusterBeetle(Thrower):
    """A Buster Beetle (SMB3): runs on holding an ice block over its head, stops a way
    off, and throws it at him: it arcs down and slides along the floor, and he hops it.
    Then it comes at him to be stomped."""

    BEHAVIORS = ("buster",)
    FRAMES = (
        Frames("block", "the ice block, held overhead and thrown", need=True, many=False),
        Frames("throw", "throwing it", many=True),
    )
    SETTINGS = (
        *Thrower.SETTINGS,
        Setting(
            "speed",
            slowed(60),
            "px/s",
            "running (SMB3: 1 px a frame, on before it throws and after)",
        ),
        Setting(
            "aim",
            10,
            "frames",
            "it holds the block, stood facing him, before it throws (SMB3: its "
            "timer set to 27, the throw at 17)",
        ),
        Setting(
            "after",
            16,
            "frames",
            "it stands, arms down, thrown, before it runs on (SMB3: the rest of that timer, 16 frames: bros.py's Buster)",
        ),
    )
    DIFFERS = (
        *Thrower.DIFFERS,
        "It stops to throw where its block comes down just short of the hero, who's "
        "stepped over to the far edge for it.",
        "It comes on already holding its block (the game: it picks one up off the floor).",
        "Stomped while it holds its block, the block goes with it (not checked against the game).",
    )

    def start(self):
        super().start()
        self.carrying = True

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """On from the far side, with him over at the other edge: thrown from just in from
        its side, its block comes down short of him (the game's throw goes ~37 px here)."""
        hero = scene.hero
        if hero.state == "idle":
            far = hero.stand_max if scene.stage.from_left(hero.x) else hero.stand_min
            if abs(hero.x - far) > 0.5:
                scene.director.step_aside(kind, float(far))
                return None
        return cls.from_far_side(scene, kind, frames, faces_left, behavior, 40)

    def _ready(self):
        """Whether it's in far enough to throw: its block will come down LAND_SHORT px short
        of him (so it slides at him, for him to hop), as far in as that allows."""
        land = next((x for x, lift in self._block().points if lift <= 0), None)
        if land is None:
            return False
        f = self.frames["block"]
        if self.dir > 0:
            return land + f.w >= self.hero.x + 2 - LAND_SHORT or self.x >= 0
        return land <= self.hero.x + 14 + LAND_SHORT or self.x <= W - self.frame.w

    @property
    def v(self):
        if self.state in ("enter", "walk"):
            return self.dir * self.setting("speed")
        return 0.0

    def act(self, dt):
        if self.state != "squished":
            self.timer += dt
        if self.hero is not None and self.state in ("enter", "walk", "aim"):
            self._face_hero(band=2)
        if self.state == "enter" and self.hero is not None:
            if self._ready():
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= gf(self.setting("aim")):
            m = self._block()
            if self.can_throw(m):
                self.missiles.append(m)
                self.carrying = False
                self.state, self.timer = "throw", 0.0
        elif self.state == "throw" and self.timer >= gf(self.setting("after")):
            self.state, self.walked = "walk", 999.0  # (walks on as soon as it's thrown it)

    def _block(self):
        """The ice block: from over its head, out at 3 px a frame and up at 3, falling as
        things do (3/16 a frame), then sliding along the floor at a kicked shell's 3 px a
        frame."""
        f = self.frames["block"]
        d = self.dir
        x0 = self.x + (self.frame.w - f.w) / 2
        pts = simulate(0, self.height, 0x30 * d, 0x30, 3, 400, cap=0x40, floor=0, bounce=0)
        return Missile(to_panel(pts, x0, pts[0][1]), f.w - 4, f.h - 2, "block", 1.0)

    @property
    def frame(self):
        # holding the block up over its head while it carries it; arms down (walk's first
        # frame) from the throw on (the game: its frame drops to 0 on the frame it lets go)
        if self.state in ("aim", "throw") and self.carrying and "throw" in self.frames:
            return self.frames["throw"][0]
        if self.state == "throw":
            return self.frames["walk"][0]
        return super().frame

    def _missile_image(self, m, f):
        # thrown, the block flashes through the four sprite palettes, one every 2 frames (the
        # game's: its color cycle set from the frame counter / 2)
        k = int(m.age / gf(2)) % len(BLOCK_PALETTES)
        key = (k, m.flip)
        cache = self.__dict__.setdefault("_block_ims", {})
        if key not in cache:
            swap = BLOCK_PALETTES[k]
            im = f.get(m.flip).copy()
            im.putdata([swap.get(p[:3], p[:3]) + p[3:] if p[3] else p for p in im.getdata()])
            cache[key] = im
        return cache[key]

    def _draw_front(self, img):
        if self.carrying and self.state not in ("fall", "squished"):
            f = self.frames["block"]
            im = f.get()
            # (its bottom at its head: the game's Y - 16)
            img.paste(im, (round(self.x + (self.frame.w - f.w) / 2), round(self.top_y - f.h)), im)

    def threats(self):
        out = super().threats()
        if self.carrying:
            f = self.frames["block"]
            out.append(
                Body(self.x + (self.frame.w - f.w) / 2, self.lift + self.height, f.w, f.h, self.v)
            )
        return out

    @property
    def gone(self):
        if self.state in ("enter", "aim", "throw") or self.missiles:
            return False
        return super().gone or (
            self.state == "walk" and (self.x < -self.frame.w - 1 or self.x > W + 1)
        )

    def stomp(self):
        # not squashed (the game's OA2_NOSHELLORSQUASH): killed, flipped over and off the bottom,
        # as Spike is (its block with it, out of its hands)
        self.carrying = False
        self.missiles = [m for m in self.missiles if m.hurts]
        self.state, self.vy, self.flips, self.still, self.speed = "fall", 0.0, True, False, None


HEAD_OVER = 3  # px a Ptooie's head comes down over its leaves (over the tip in their middle)
# its ball's height over its head, drawn this much of the game's (up to 120 px)
BALL_SHOWN = 0.3


class Ptooie(Thrower):
    """A walking Ptooie (SMB3): a Piranha Plant on its leaves, walking (its sprite flipping
    back and forth every 8 frames), blowing its spike ball up and catching it on its
    breath: now and then a big blow, way up (off the top of the panel), or a short one.
    It walks on, pacing back and forth as it blows (SMB3's turns about every 32 frames
    for 128, then walks on 128: prg002:3027-3035), a while, and back off; he keeps clear
    (it can't be stomped)."""

    BEHAVIORS = ("ptooie",)
    FRAMES = (
        Frames("head", "its head: mouth shut, then open", need=True, many=True),
        Frames("ball", "the spike ball it blows, spinning", need=True, many=True),
    )
    DIFFERS = (
        "Its head is drawn 3 px down over its leaves, and its ball goes up 0.3 as high as the "
        "game's (so a short blow shows, and a big one goes off the top).",
        "Its pacing is kept to its own bit of the panel (from its side to `roam` px past where it "
        "stopped, and clear of him): it turns back there too, as the game's does at a wall.",
    )
    LONG = False
    star_hits = True
    SETTINGS = (
        *Thrower.SETTINGS,
        Setting("speed", slowed(30), "px/s", "walking (SMB3: 1/2 px a frame)"),
        Setting("about", (4.0, 7.0), "s", "it's about before walking back off", game=PANEL),
        Setting("in", (4, 20), "px", "how far in it walks", game=PANEL),
        Setting("roam", 10, "px", "how far on past there it paces, blowing", game=PANEL),
    )
    # The ball's height over its head, a step every 8 frames (SMB3's Patooie_BallYDelta):
    # a big blow goes up 120 px and back, a short one 24.
    BALL_DELTA = (0, -1, -2, -3, -3, -3, -2, -1, 0, 1, 2, 3, 3, 3, 2, 1, 0, -1, -1, -1, 0, 1, 1, 1)

    def start(self):
        super().start()
        self.ball = 12.0
        self.blow = 0  # the game's Var6
        self.ticks = 0.0
        self.about = random.uniform(*self.setting("about"))
        self.stop = None
        self.stroll = 0  # which way it's pacing, blowing: 1 right, -1 left
        self.entropy = random.randrange(256)  # (the game's Entropy_BySlot)
        leaves = self.frame.image.getbbox() or (0, 0, 0, self.frame.h)
        # (empty rows under its leaves: drawn on the floor)
        self.below = self.frame.h - leaves[3]
        self.height = leaves[3] - leaves[1] + self.frames["head"][0].h - HEAD_OVER

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        e = cls.from_far_side(scene, kind, frames, faces_left, behavior, 44)
        if e is not None:
            inn = random.uniform(*e.setting("in"))
            e.stop = inn if e.dir > 0 else W - e.frame.w - inn
        return e

    def response(self, hero):
        return None if self.state == "puff" else "dodge"

    def star_hit(self, direction):
        # (SMB3: a Piranha Plant dies in a puff of smoke, its ball and all)
        if "poof" in self.frames:
            self._puff_missiles()
            self.state, self.timer = "puff", 0.0
        else:
            super().star_hit(direction)

    @property
    def v(self):
        if self.state == "enter":
            return self.dir * self.setting("speed")
        if self.state == "leave":
            return -self.dir * self.setting("speed")
        if self.state == "juggle":
            return self.stroll * self.setting("speed")
        return 0.0

    def _pace_range(self):
        """Where it paces: from its own side of the panel to `roam` px past where it
        stopped, and never nearer him than he keeps from it."""
        w = self.frame.w
        gap = self.setting("keep_away") + 2
        if self.dir > 0:  # (came in from the left; he's to the right)
            hi = self.stop + self.setting("roam")
            if self.hero_x is not None:
                hi = min(hi, self.hero_x - gap - w)
            return 0.0, min(hi, W - w)
        lo = self.stop - self.setting("roam")
        if self.hero_x is not None:
            lo = max(lo, self.hero_x + 16 + gap)
        return max(lo, 0.0), W - w

    def act(self, dt):
        if self.state == "puff":
            return  # (its timer goes on in update)
        self.timer += dt
        if self.state == "enter" and (self.x - self.stop) * self.dir >= 0:
            self.state, self.timer, self.stroll = "juggle", 0.0, self.dir
        elif self.state == "juggle" and self.timer >= self.about and self.ball <= 13:
            self.state = "leave"
        if self.state == "juggle":
            lo, hi = self._pace_range()
            if (self.x >= hi and self.stroll > 0) or (self.x <= lo and self.stroll < 0):
                self.stroll = -self.stroll  # (turning back, as at a wall)
        # its ball, a game frame at a time
        self.ticks += dt / GAME_FRAME
        while self.ticks >= 1:
            self.ticks -= 1
            self._tick()

    def _tick(self):
        self.frame_n = getattr(self, "frame_n", 0) + 1
        # (SMB3: it turns when its count, plus its slot's, & %10011111 is 0: every 32
        # frames for 128, then not for 128)
        if self.state == "juggle" and (self.frame_n + self.entropy) & 0x9F == 0:
            lo, hi = self._pace_range()
            if not (
                (self.x >= hi - 1 and self.stroll < 0) or (self.x <= lo + 1 and self.stroll > 0)
            ):
                self.stroll = -self.stroll  # (not back out at an end it just turned at)
        if self.blow and self.frame_n % 2 == 0:
            self.blow -= 1
        if self.blow & 0x3F == 0:
            self.blow = 0xBF if random.random() < 0.5 else 0x5F
        i = (self.blow & 0x7C) >> 2
        if i < len(self.BALL_DELTA):
            self.ball = max(12.0, self.ball + self.BALL_DELTA[i])

    @property
    def mouth_open(self):
        v = self.blow
        return bool(((v << 1) ^ v) & ((v & 0xC0) >> 2))

    def threats(self):
        if self.state == "puff":
            return []
        f = self.frames["ball"][0]
        return [
            Body(self.x, 0.0, self.frame.w, self.height, self.v, 2),
            Body(self.x + (self.frame.w - f.w) / 2, self.height + self._ball_up(), f.w, f.h),
        ]

    def _ball_up(self):
        """px its ball's bottom is over its head (drawn)."""
        return 1 + (self.ball - 12) * BALL_SHOWN

    @property
    def frame(self):
        if self.state == "puff":
            poof = self.frames["poof"]
            return poof[min(int(self.timer / PUFF_FRAME), len(poof) - 1)]
        return self.frames["walk"][0]

    @property
    def top_y(self):
        if self.state == "puff":  # (the puff where the plant was, its middle)
            return GROUND_Y - self.lift - (self.height + self.frame.h) / 2
        return GROUND_Y - self.lift - self.frame.h + getattr(self, "below", 0)

    def _shown(self, im):
        if self.state == "puff" and int(self.timer / frames(2)) % 2:
            # (SMB3's poof death: upside down every 2 frames)
            return ImageOps.flip(im)
        return im

    def _flipped(self):
        # its leaves, stepping: always, on the ground (SMB3's never stops walking: it flips
        # with the frame count every 8 frames, prg002:3037; ours stands to blow, stepping on)
        return self.state != "puff" and int(self.anim / frames(8)) % 2 == 1

    def _draw_front(self, img):
        if self.state == "puff":
            return
        head = self.frames["head"][1 if self.mouth_open else 0]
        top = GROUND_Y - self.lift - self.height
        him = head.get(self._flipped())
        img.paste(him, (int(self.x), round(top)), him)
        f = self.frames["ball"][int(self.anim / frames(4)) % len(self.frames["ball"])]
        y = top - self._ball_up() - f.h
        if y > -f.h:
            im = f.get()
            img.paste(im, (round(self.x + (self.frame.w - f.w) / 2), round(y)), im)

    @property
    def gone(self):
        if self.state == "puff":
            return self.timer >= self._puff_time()
        return self.state == "leave" and (self.x < -self.frame.w - 1 or self.x > W + 1)

    def stomp(self):
        pass

    @property
    def in_view(self):
        return self.on_screen
