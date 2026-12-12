"""SMB3's Boss Bass (3-8; OBJ_BIGBERTHA, prg002 ObjNorm_BigBertha): the giant fish that
swims along under the water after Mario and leaps out at him, mouth open, to swallow him.

The water is just below the panel: it swims there unseen, and only its leaps show, up
from the bottom edge across the panel. Its swimming and its leap are the game's, frame
by frame (each game frame is dodge.GAME_FRAME s here, as for what the Bros throw):

- Swimming, it speeds up towards him 4/16 px a frame each frame, to 3 px a frame, and
  swims on past him till it's 64 px beyond, then turns back.
- Coming at him, it leaps once its left edge is 32-36 px off his: up at 40/16 px a frame,
  pulled down 2/16 px a frame each frame (25 px up), at half the speed across it was swimming. Its mouth opens and shuts every 8 frames.
- Back down past its swimming depth, it splashes in, its fin showing 6 frames, and swims
  on, picking up speed again. Missed, it's back at him from the other side 93 frames
  (2.2 s here) after it leapt: on past him, slowing, turning and speeding up again.

He gets out of its way (a hop over it, or a step or a run clear: dodge.py), or times a
jump to come down on its head as it comes up under him. Stomped, it flips over and
drops back into the water, and it's back 255 frames (about 6 s) after that (SMB3: its
timer, $FF). (In the game, nothing stops a stomp on it.)

It stays about, chasing him, for 20-28 s (the panel's: in the game it's there the whole
level), and swims off at the next moment it's under the water or swimming. The scene
winds it down the same way before the minute change and when he's leaving the scene.
"""
import random

from ...scene import GROUND_Y, H, W
from ..common import frames, pull, rising
from ..dodge import GAME_FRAME, HORIZON, STEP
from ..settings import PANEL, Frames, Setting
from .base import Enemy

SURFACE = -(H - GROUND_Y)   # the water's surface, as a lift: the panel's bottom edge
LOCK = 0.8                  # s before it leaps it sets on where he is then (dodge.ACT_WITHIN: about as soon
                            # as he does anything about it), so his getting out of the way doesn't move it


def gf(n):
    """Seconds here of n of the game's frames."""
    return n * GAME_FRAME


class Lunge:
    """Its way from here on (for dodge.first_hit): (x, lift) a STEP apart; box(t) is its
    body t s from now, or None past what's worked out."""

    def __init__(self, points, w, h):
        self.points, self.w, self.h = points, w, h

    def at(self, t=0.0):
        f = t / STEP
        i = int(f)
        if i >= len(self.points) - 1:
            return None
        (x0, l0), (x1, l1) = self.points[i], self.points[i + 1]
        u = f - i
        return x0 + (x1 - x0) * u, l0 + (l1 - l0) * u

    def box(self, t=0.0):
        p = self.at(t)
        # (1 px in from each side of its 24 px frame: its art)
        return None if p is None else (p[0] + 1, p[1], self.w - 2, self.h)


class BossBass(Enemy):
    """SMB3's Boss Bass: swims after him under the water, unseen below the panel, and
    leaps out at him, mouth open."""
    BEHAVIORS = ("bass",)
    FRAMES = (
        Frames("walk", "swimming, mouth shut (its fin flapping); its first frame sets its size", need=True, many=True),
        Frames("open", "leaping, mouth open (its fin flapping), turned in turn", need=True, many=True),
    )
    DIFFERS = (
        "The water is just below the panel, so it swims there unseen; only its leaps show, up from "
        "the bottom edge. Its distances across are the game's (as a hammer's are), so it leaps from "
        "the game's 32 px off him and comes down 60 px on, faster across than he runs.",
        "It stays about 20-28 s, then swims off (and before the minute change, and when he's leaving "
        "the scene); in the game it chases him the length of the level.",
    )
    SETTINGS = (
        Setting("swim_speed", 0x30, "1/16 px a frame", "its top speed across, swimming after him (the game's "
                "distances, here slowed only as time is)"),
        Setting("accel", 4, "1/16 px a frame", "it speeds up by, each frame, towards him"),
        Setting("past", 64, "px", "how far past him it swims before it turns back (SMB3: 16 of its 4 px steps)"),
        Setting("lunge", 36, "px", "how far its left edge is off his when it leaps, coming at him (SMB3: within "
                "its 8th 4 px step from his right, its 9th from his left)"),
        Setting("leap", 0x28, "1/16 px a frame", "up, as it leaps"),
        Setting("gravity", 2, "1/16 px a frame", "pulling it down, each frame, in a leap"),
        Setting("depth", 6, "px", "below the surface its top is, swimming (SMB3: Y 154, the splash at 147)"),
        Setting("splash", 13, "px", "below the surface its top is when it's back in (SMB3: Y 160)"),
        Setting("fin", 6, "frames", "back in the water, its fin showing, before it speeds up again (SMB3: "
                "its splash frames, 4 and 5)"),
        Setting("mouth", 8, "frames", "its mouth opens or shuts, every"),
        Setting("start", 64, "px", "how far from him it comes in, under the water (SMB3: 64 px, the side he "
                "was going)"),
        Setting("stay", (20, 28), "s", "about before it swims off (in the game it's there the whole level; the "
                "panel's minute change needs it gone)", game=PANEL),
        Setting("respawn", 255, "frames", "how long after it's dropped back in till it's back (SMB3: its timer, $FF)"),
        Setting("stomp_share", 0.35, "", "of its leaps he comes down on its head (the rest he gets out of the way of)",
                game=PANEL),
    )
    star_hits = False     # (under the water, the star doesn't reach it)
    ducked_under = False
    keep_away = 0         # (dodge: nothing to keep his distance from; only its leaps)

    def start(self):
        self.state = "swim"
        self.flips = True
        self.vx, self.vy = 0.0, 0.0
        self.lift = self._swim_lift
        self.t = 0.0                 # s into its leap
        self.about = 0.0             # s it's been about (the "stay" setting)
        self.stay = random.uniform(*self.setting("stay"))
        self.plan = self._roll()
        self.hero = None             # (the scene keeps it up to date)
        self.aim_x = None            # where he was when it set on leaping at him

    def _roll(self):
        return "stomp" if random.random() < self.setting("stomp_share") else "dodge"

    @classmethod
    def arrive(cls, scene, kind, frames_, faces_left, behavior):
        """Under the water, 64 px off him (the game's), either side, coming his way."""
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        d = random.choice((-1, 1))
        x = hero.x + d * cls.setting_in(frames_, scene.tune, "start")
        return cls(kind, frames_, faces_left, x, -d, behavior, tune=scene.tune)

    # --- its motion, the game's (also worked out ahead for the hero: threats) ---------------
    @property
    def _swim_lift(self):
        return SURFACE - self.setting("depth") - self.height

    def _speeds(self):
        """Its swimming speeds, px/s and px/s/s (the game's distances, at GAME_FRAME a frame)."""
        top = self.setting("swim_speed") / 16 / GAME_FRAME
        accel = self.setting("accel") / 16 / GAME_FRAME / GAME_FRAME
        return top, accel

    def _step(self, s, dt, hx):
        """s (its state: [mode, x, lift, vx, vy, dir, t]) dt s on, with him at hx."""
        mode, x, lift, vx, vy, d, t = s
        top, accel = self._speeds()
        if mode == "swim" and t < 0:
            # (just back in, its fin showing: on at its speed, nothing more yet)
            t = min(t + dt, 0.0)
            x += vx * dt
        elif mode == "swim":
            # towards its way, no faster than its top speed
            if vx * d < top:
                vx = max(-top, min(top, vx + d * accel * dt))
            x0 = x
            x += vx * dt
            off = x - hx
            if off * d > self.setting("past"):
                d = -d                                   # past him: back it comes
            at = -d * self.setting("lunge")              # (its side of him: the way it's coming from)
            if (x0 - hx - at) * d < 0 <= (off - at) * d:
                # (reached it, coming at him): it leaps, at half its speed across
                mode, vx, vy, t = "leap", vx / 2, rising(self.setting("leap")), 0.0
        elif mode == "leap":
            t += dt
            x += vx * dt
            g = pull(self.setting("gravity"))
            lift += (vy - g * dt / 2) * dt              # (exactly: its leap is the game's 25 px)
            vy -= g * dt
            if vy < 0 and lift + self.height < SURFACE - self.setting("splash"):
                # back in: its fin shows a while before it speeds up again (not here: it's below the panel)
                mode, lift, vy, t = "swim", self._swim_lift, 0.0, -gf(self.setting("fin"))
        return [mode, x, lift, vx, vy, d, t]

    def _state(self):
        return [self.state, self.x, self.lift, self.vx, self.vy, self.dir_to, self.t]

    def _hero_x(self):
        """Where it's going by: where he was when it set its mind on leaping at him (once
        it's that near: LOCK), else where he stands (where he took off from, in a jump)."""
        if self.aim_x is not None:
            return self.aim_x
        if self.hero is None:
            return self.x
        return self.hero.ground_x if self.hero.state == "jump" else self.hero.x

    def threats(self):
        """Its way over the next HORIZON s, him standing where he is: what he's to keep off."""
        if self.state not in ("swim", "leap") or self.hero is None:
            return []
        s, hx, pts = self._state(), self._hero_x(), []
        leapt = s[0] == "leap"
        for _ in range(int(HORIZON / STEP) + 2):
            pts.append((s[1], s[2]))
            was = s[0]
            s = self._step(s, STEP, hx)
            leapt = leapt or s[0] == "leap"
            if was == "leap" and s[0] == "swim":
                break                                    # (back in: its next leap is another matter)
        return [Lunge(pts, self.frames["walk"][0].w, self.height)] if leapt else []

    def act(self, dt):
        if self.state not in ("swim", "leap"):
            return
        hx = self._hero_x()
        if self.state == "swim" and self.aim_x is None:
            # set on leaping at him (it will within LOCK s): from here on, at where he is now
            s = self._state()
            for _ in range(int(LOCK / STEP) + 1):
                s = self._step(s, STEP, hx)
                if s[0] == "leap":
                    self.aim_x = hx
                    break
        was = self.state
        self.state, self.x, self.lift, self.vx, self.vy, self.dir_to, self.t = self._step(self._state(), dt, hx)
        if was == "leap" and self.state == "swim":
            self.plan = self._roll()
            self.aim_x = None
        if self.vx:
            self.dir = 1 if self.vx > 0 else -1

    def update(self, dt):
        # (its own motion only: act; the base class's x += v dt would move it twice)
        self.anim += dt
        self.about += dt
        if self.state == "fall":
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            if self.lift < SURFACE - self.height - 1:      # (down out of sight: under the water)
                self.state, self.vy, self.timer = "under", 0.0, 0.0
            return
        if self.state == "under":
            self.timer += dt
            if self.timer >= gf(self.setting("respawn")):
                self._come_back()
            return
        self.act(dt)

    def _come_back(self):
        """Back under the water, 64 px off him on the side he's facing, coming his way."""
        self.state = "swim"
        self.x = self.hero_x + self.setting("start") * self.hero_dir
        self.dir_to = -self.hero_dir
        self.vx, self.vy = 0.0, 0.0
        self.lift = self._swim_lift
        self.aim_x = None
        self.plan = self._roll()

    def __init__(self, kind, frames_, faces_left, x, direction, behavior="bass", tune=None):
        self.dir_to = direction                          # its way (the game's Var5), not where it's facing
        super().__init__(kind, frames_, faces_left, x, direction, behavior, tune)

    @property
    def v(self):
        return self.vx if self.state in ("swim", "leap") else 0.0

    @property
    def steer_onto(self):
        return False      # (the hero's jump onto it is his own: Hero._fish_jump)

    @property
    def leaping(self):
        return self.state == "leap"

    @property
    def gone(self):
        # (only between its leaps and falls: under the water or swimming, once wound down or past its stay)
        if self.state in ("swim", "under"):
            return self.wind_down or self.about >= self.stay
        return False

    @property
    def on_screen(self):
        return self.lift + self.height > SURFACE and -self.frame.w < self.x < W

    @property
    def in_view(self):
        return self.on_screen

    def response(self, hero):
        if self.state in ("swim", "leap"):
            return "meet_lunge"
        return None

    def stomp(self):
        self.state, self.vy, self.vx = "fall", 0.0, 0.0     # flipped over, and down into the water

    @property
    def frame(self):
        if self.state == "leap":
            seq = self.frames["open"]
            return seq[int(self.t / frames(self.setting("mouth"))) % len(seq)]
        if self.state == "fall":
            return self.frames["walk"][0]
        return super().frame
