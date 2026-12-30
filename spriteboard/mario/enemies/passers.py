"""Things that pass by along a path planned never to touch the hero (Cheep-Cheeps, Boos,
Bloopers, Thwimps...), and the leaping Cheep-Cheep that comes up into his feet."""

import math
import random

from PIL import ImageOps

from ...scene import ABOVE, GROUND_Y, H, W
from .. import dice
from ..climbing import KOOPA_CHANCE
from ..common import (
    FPS,
    PANEL_FRAME,
    SLOWDOWN,
    UP_SLOWDOWN,
    art_height,
    check_path,
    edge_gap,
    fit_height,
    frames,
    game_rise,
    launch,
    path_touches,
    pull,
    rising,
    slowed,
)
from ..planners import (
    hop_side,
    pass_at,
    plan_arc,
    plan_beetle,
    plan_big_bubble,
    plan_blooper,
    plan_blooper_push,
    plan_boo,
    plan_bubble,
    plan_doze,
    plan_flame,
    plan_fly,
    plan_hops,
    plan_overhead,
    plan_swim,
    plan_thwimp,
    plan_wave,
    plan_zigzag,
)
from ..settings import PANEL, Frames, Setting, Tune, value
from .base import SKIP, Enemy, hold_if_busy, own_tune, stand_spots, step_to_a_spot


class Passer(Enemy):
    """Passes by along a planned path (`follow`, from the planners), and is gone at its end.
    They come only while he's standing still."""

    BEHAVIORS = ()
    ROOMY = False  # it needs room to one side of him (to land, settle, turn back)

    @classmethod
    def plan(cls, scene, frames, behavior):
        return None

    @classmethod
    def set(cls, frames, scene, key):
        return cls.setting_in(frames, own_tune(scene, frames), key)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hold_if_busy(scene, kind):
            return None
        scene.director.pending = None
        plan = cls.plan(scene, frames, behavior)
        if plan is None and cls.ROOMY:

            def works(at):
                was = hero.x
                hero.x = at
                try:
                    return cls.plan(scene, frames, behavior) is not None
                finally:
                    hero.x = was

            step_to_a_spot(scene, kind, works)
            return None
        if plan is None:
            scene.director.try_later()
            return None
        path, seconds, d = plan
        e = cls(kind, frames, faces_left, 0, d, behavior, tune=own_tune(scene, frames))
        e.follow(path, seconds)
        return e


class Arc(Passer):
    """A Cheep-Cheep flying past, up from below the panel in an arc, over him."""

    BEHAVIORS = ("arc",)
    SETTINGS = (
        Setting("speed", Tune("ARC_SPEED"), "px/s", "across"),
        Setting(
            "gravity",
            Tune("FISH_GRAVITY"),
            "px/s/s",
            "pulling it down (its own, lighter than other things')",
        ),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_arc(
            scene.hero.x,
            frames["walk"][0].h,
            cls.set(frames, scene, "gravity"),
            cls.set(frames, scene, "speed"),
        )


class Swimmer(Passer):
    """A Cheep-Cheep or Blurp swimming past over his head."""

    BEHAVIORS = ("swim",)
    SETTINGS = (
        Setting("speed", Tune("SWIM_SPEED"), "px/s", "across"),
        Setting("bob", 0, "px", "up and down as it swims"),
        Setting(
            "speed_left",
            None,
            "px/s",
            "leftwards, where that isn't its speed (SMB3's Spike Cheep: twice "
            "as fast on the screen as rightwards)",
        ),
    )
    FLAGS = (
        Setting(
            "swims", True, "flag", "it swims: it only comes where all the scene is water (a seabed)"
        ),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_swim(
            scene.hero.x,
            frames["walk"][0].h,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "bob"),
            cls.set(frames, scene, "speed_left"),
        )

    @classmethod
    def sync_rank(cls):
        return 5

    @classmethod
    def takes(cls, spec, tune):
        # across (SMB1's green Cheep-Cheep: 27 s)
        return (W + 32) / value(cls, spec, tune, "speed")

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """A swimmer over his head on the minute: it drops the time as it passes."""
        hx = scene.hero.x
        d = random.choice((-1, 1))
        x0 = -16.0 if d > 0 else float(W)
        speed = (d < 0 and cls.set(frames, scene, "speed_left")) or cls.set(frames, scene, "speed")
        lead = abs(hx - x0) / speed
        if left > lead:
            return None
        lift = 16 + 1
        start = left

        def path(t, x0=x0 + d * speed * (lead - start), d=d):
            return x0 + d * speed * t, lift

        e = cls(kind, frames, faces_left, 0, d, behavior, tune=own_tune(scene, frames))
        e.follow(path, (W + 32) / speed)
        return e


class Beetle(Swimmer):
    """A Para-Beetle (SMB3, prg005.asm:3457-3632): low, the hero hops onto it and rides it
    (riding.Ride); it dips under him (the game's dip is 4.1 px in its frames, here about 4).
    Once he's off, its climb eases off by PULL (prg005.asm:3622-3632). High, it's a Swimmer."""

    BEHAVIORS = ("beetle",)
    FLAGS = (Setting("swims", False, "flag", "it flies: it comes anywhere but a seabed"),)
    RIDE_SHARE = 0.8
    # px of his walk he needs behind him to hop off backwards, clear of it (Ride.hop_off)
    RIDE_ROOM = 26
    RIDE_TOP = 6
    # px/s down as it dips (SMB3: its YVel is $0C, 12/16 px a frame; $14 for big Mario)
    DIP = rising(12)
    PULL = pull(1)  # px/s/s DIP loses (SMB3: 1/16 px a frame, each frame)
    # px/s up at most, climbing with him on (SMB3: -16/16 px a frame for small Mario)
    CLIMB = rising(16)
    ridden = False
    LANDED = (
        "Lands on the Para-Beetle: it dips under him, then climbs, carrying him across; he hops "
        "off before its top gets to the panel's"
    )
    rode = False
    sink = 0.0
    sink_v = 0.0

    @classmethod
    def plan(cls, scene, frames, behavior):
        if dice.chance("rides it", cls.RIDE_SHARE):
            lo, hi = scene.hero.walk_span()
            hx = scene.hero.x
            # across him from the side he has room behind him on (he hops off the way it came)
            ds = [d for d, room in ((1, hx - lo), (-1, hi - hx)) if room >= cls.RIDE_ROOM]
            if ds:
                return plan_beetle(
                    frames["walk"][0].h,
                    cls.set(frames, scene, "speed"),
                    cls.RIDE_TOP,
                    random.choice(ds),
                )
        return super().plan(scene, frames, behavior)

    @classmethod
    def sync_rank(cls):
        return None

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        return SKIP

    def follow(self, path, seconds):
        super().follow(path, seconds)
        self.rideable = self.lift + self.height <= self.RIDE_TOP + 1
        self.plan = "stomp"

    @property
    def steer_onto(self):
        return (self.rideable and self.state == "path") or super().steer_onto

    @property
    def v(self):
        if self.state == "path" and self.rideable:
            return self.setting("speed") * self.dir
        return super().v

    def response(self, hero):
        if self.state == "path" and self.rideable and not self.rode:
            return "time_jump"
        return super().response(hero)

    @property
    def carries(self):
        return self.state == "path" and self.ridden

    def mount(self):
        """Landed on: it starts to dip under him."""
        self.ridden, self.rode, self.sink_v = True, True, self.DIP

    def release(self):
        self.ridden = False

    def act(self, dt):
        if self.ridden:
            self.sink_v = max(self.sink_v - self.PULL * dt, -self.CLIMB)
            self.sink += self.sink_v * dt
        else:
            step = self.PULL * dt
            self.sink_v = (
                min(self.sink_v + step, 0.0) if self.sink_v < 0 else max(self.sink_v - step, 0.0)
            )
            self.sink += self.sink_v * dt

    def touch_ok(self, hero):
        # (hopping off its top, he drops past its side before he's clear: that's leaving it)
        return super().touch_ok(hero) or hero.state == "unride"

    def update(self, dt):
        super().update(dt)
        if self.state == "path":
            self.lift -= self.sink


class Dozer(Passer):
    """A Rip Van Fish: swims in, dozes on the seabed a way off, swims off."""

    BEHAVIORS = ("doze",)
    FRAMES = (
        Frames("sleep", "dozing on the seabed", need=True, many=True),
        Frames("zs", "its Z's drifting up while it dozes", many=True),
    )
    ROOMY = True
    FLAGS = (
        Setting(
            "swims", True, "flag", "it swims: it only comes where all the scene is water (a seabed)"
        ),
    )
    SETTINGS = (
        Setting("speed", slowed(60), "px/s", "swimming in (slowing to a stop on the seabed)"),
        Setting("doze", (3.0, 5.0), "s", "it dozes on the seabed", game=PANEL),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        h, w = frames["walk"][0].h, frames["walk"][0].w
        return plan_doze(
            scene.hero.x,
            h,
            w,
            art_height(scene.hero.look.stand),
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "doze"),
        )

    @property
    def frame(self):
        # its path's frames: 0-1 asleep ("sleep"), 2-3 swimming ("walk")
        if self.state == "path" and self.path_frame is not None:
            seq = self.frames["sleep"] if self.path_frame < 2 else self.frames["walk"]
            return seq[self.path_frame % 2 % len(seq)]
        return super().frame

    def _draw_behind(self, img):
        if self.state != "path" or "zs" not in self.frames or self.path_frame not in (0, 1):
            return
        # asleep: its Z's drifting up over its head
        zs = self.frames["zs"]
        ph = (self.t / frames(32)) % len(zs)  # (SMW: each size for 32 frames)
        z = zs[int(ph)]
        zx = self.x + (self.frame.w - 6 if self.dir > 0 else -2) + (ph % 1) * 2 * self.dir
        img.paste(z.get(), (int(zx), round(self.top_y - z.h - 1 - (ph % 1) * 3)), z.get())


class Flame(Passer):
    """One of Bowser's flames (SMB1) roaring past over his head."""

    BEHAVIORS = ("flame",)
    SETTINGS = (Setting("speed", Tune("FLAME_SPEED"), "px/s", "across"),)

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_flame(
            scene.hero.x, frames["walk"][0].h, frames["walk"][0].w, cls.set(frames, scene, "speed")
        )


class Blooper(Passer):
    """A Blooper pulsing in, bobbing in front of him, and away; babies trail after it."""

    BEHAVIORS = ("blooper",)
    FRAMES = (
        Frames(
            "kid",
            "its babies following it (with followers set; else smaller copies aren't drawn, its walk is)",
            many=True,
        ),
    )
    FLAGS = (
        Setting(
            "swims", True, "flag", "it swims: it only comes where all the scene is water (a seabed)"
        ),
        Setting(
            "followers",
            0,
            "",
            "babies trailing after it along the way it's come (SMB3's Blooper with kids: 4)",
        ),
        Setting(
            "spacing",
            12,
            "px",
            "between each baby and the one ahead, along that way (SMB3: 8 frames of it "
            "apart, by the trail of where it's been it keeps; a pulse there goes about 12 px in that)",
        ),
    )
    TRAIL_TIME = 12.0

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_blooper(scene.hero.x, frames["walk"][0].h)

    @classmethod
    def sync_rank(cls):
        return 5

    @classmethod
    def takes(cls, spec, tune):
        # (measured: in, its bobs, away; its babies after)
        return 19.0 if spec.get("followers") else 13.0

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """In front of him on the minute, bobbing. Sent from the far side, as late as that path
        still lasts past the minute."""
        hero = scene.hero
        d = 1 if hero.x + 8 > W / 2 else -1
        plan = plan_blooper(hero.x, frames["walk"][0].h, d) or plan_blooper(
            hero.x, frames["walk"][0].h, -d
        )
        if plan is None:
            return SKIP if left <= 0 else None
        path, end, d = plan
        if left > end:
            return None
        if hero.state != "idle":
            if hero.state == "walk":
                hero.step_to(round(hero.x))
            return SKIP if left <= 0 else None
        e = cls(kind, frames, faces_left, 0, d, behavior, tune=own_tune(scene, frames))
        e.follow(path, end)
        return e

    def follow(self, path, seconds):
        super().follow(path, seconds)
        if self.spec.get("followers"):
            # with babies, it's not gone till the last one is off the panel
            self.own_end = self.path_end
            self.path_end += self.TRAIL_TIME
            back = -1 if self.path(0.5)[0] > self.x else 1
            self.crumbs = [
                (self.x + back * self.setting("spacing") * k, self.lift)
                for k in range(self.spec["followers"] + 1, -1, -1)
            ]

    def update(self, dt):
        super().update(dt)
        # The trail of where it's been: a point each time it's gone `spacing` px (SMB3 keeps
        # one every frame, but this one bobs in place, which would bring them all in on top).
        if self.state == "path" and self.spec.get("followers"):
            x, lift = self.crumbs[-1]
            if math.hypot(self.x - x, self.lift - lift) >= self.setting("spacing") / 2:
                self.crumbs.append((self.x, self.lift))
                del self.crumbs[: -4 * (self.spec["followers"] + 2)]

    def kids(self):
        """Where each baby is, (x, lift, facing) of its middle line, the nearest first:
        `spacing` px apart back along the trail."""
        pts = [(self.x, self.lift), *self.crumbs[::-1]]
        out, gap = [], self.setting("spacing")
        for k in range(1, self.spec["followers"] + 1):
            want, i, x, lift = k * gap, 0, *pts[0]
            while i + 1 < len(pts):
                (ax, al), (bx, bl) = pts[i], pts[i + 1]
                seg = math.hypot(bx - ax, bl - al)
                if seg >= want and seg > 0:
                    x, lift = ax + (bx - ax) * want / seg, al + (bl - al) * want / seg
                    break
                want -= seg
                i += 1
                x, lift = bx, bl
            ahead = pts[i][0] - x
            out.append((x, lift, (1 if ahead > 0 else -1) if abs(ahead) > 0.01 else self.dir))
        return out

    @property
    def gone(self):
        if self.state == "path" and self.spec.get("followers") and self.t >= self.own_end:
            w = self.frames["walk"][0].w
            return self.t >= self.path_end or all(
                not (-w < x < W and -16 < lift < H) for x, lift, _ in self.kids()
            )
        return super().gone

    def path_parts(self):
        """Itself, and its babies along its trail."""
        kids = self.kids() if self.spec.get("followers") else ()
        return [*super().path_parts(), *((x, lift) for x, lift, _ in kids)]

    def _draw_behind(self, img):
        if self.state != "path" or not self.spec.get("followers"):
            return
        seq = self.frames.get("kid") or self.frames["walk"]
        w = self.frames["walk"][0].w
        for k, (x, lift, d) in enumerate(self.kids(), 1):
            f = seq[int((self.anim + k * 0.3) / self.step_time) % len(seq)]
            im = f.get((d > 0) if self.faces_left else (d < 0))
            img.paste(im, (int(x + (w - f.w) / 2), round(GROUND_Y - lift - f.h)), im)


class PushingBlooper(Passer):
    """SMB1's Blooper: pushes up and across, sinks straight down, and so on up to him; then over
    his head and off the top. In the water he can't stomp it."""

    BEHAVIORS = ("blooper_push",)
    FLAGS = (
        Setting(
            "swims", True, "flag", "it swims: it only comes where all the scene is water (a seabed)"
        ),
    )
    # smbdis MoveBloober, ProcSwimmingB: BlooperMoveSpeed goes 1, 2, 1 px a frame, 8 frames each, up
    # and across alike; then down 1/2 px a frame till EnemyIntervalTimer has run from 2 to 0 and it's
    # no higher than just over his head. EnemyGfxHandler bunches it up while that timer is 1, so
    # it's out of the bunch that it pushes. (With him far below, it'd open again and go on down
    # first: there's no room for that here.) The times are the game's, slowed as anything going up
    # and down, and as measured by running its code: 63 frames from push to push.
    SLOWED = "Slowed as everything that goes up and down is."
    SETTINGS = (
        Setting(
            "rise",
            32,
            "px",
            "up on the full push that takes it away; those before are half as long and high, or as "
            "high as keeps two thirds of it on the panel",
        ),
        Setting(
            "across",
            slowed(32),
            "px",
            "across on each push",
            game=32,
            why="Slowed as everything across is, so it steps up to him instead of crossing in two.",
        ),
        Setting("push", 24 / FPS / UP_SLOWDOWN, "s", "a full push", game=24 / FPS, why=SLOWED),
        Setting(
            "sink",
            14 / FPS / UP_SLOWDOWN,
            "s",
            "sinking after a push with its tentacles still out",
            game=14 / FPS,
            why=SLOWED,
        ),
        Setting(
            "bunch",
            21 / FPS / UP_SLOWDOWN,
            "s",
            "then sinking bunched up",
            game=21 / FPS,
            why=SLOWED,
        ),
        Setting(
            "wait",
            4 / FPS / UP_SLOWDOWN,
            "s",
            "open again, still, before the next push",
            game=4 / FPS,
            why=SLOWED,
        ),
    )

    @classmethod
    def _plan(cls, scene, frames, d=None):
        numbers = {s.key: cls.set(frames, scene, s.key) for s in cls.SETTINGS}
        hero = scene.hero
        return plan_blooper_push(
            hero.x, frames["walk"][0].h, art_height(hero.look.stand), d=d, **numbers
        )

    @classmethod
    def plan(cls, scene, frames, behavior):
        plan = cls._plan(scene, frames)
        return plan and plan[:3]

    @classmethod
    def sync_rank(cls):
        return 5

    @classmethod
    def takes(cls, spec, tune):
        return 9.5 if ABOVE else 8.0  # (the longest, measured: up to him from the far side)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """Beside him on the minute, bunching up; then it's away."""
        hero = scene.hero
        plan = cls._plan(scene, frames, 1 if hero.x + 8 > W / 2 else -1)
        if plan is None:
            return SKIP if left <= 0 else None
        path, end, d, beside = plan
        if left > beside:
            return None
        if hero.state != "idle":
            if hero.state == "walk":
                hero.step_to(round(hero.x))
            return SKIP if left <= 0 else None
        e = cls(kind, frames, faces_left, 0, d, behavior, tune=own_tune(scene, frames))
        e.follow(path, end)
        return e


class Flier(Passer):
    """A red Paratroopa flying in low, turning back short of him."""

    BEHAVIORS = ("fly",)
    ROOMY = True
    SETTINGS = (
        Setting(
            "speed",
            slowed(60),
            "px/s",
            "flying in (the game: up to this, slowing and speeding as it turns)",
        ),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_fly(
            scene.hero.x, frames["walk"][0].h, frames["walk"][0].w, cls.set(frames, scene, "speed")
        )


class Overhead(Passer):
    """Something floating or zooming by just over his head (he ducks)."""

    BEHAVIORS = ("overhead",)
    FRAMES = (Frames("trail", "bubbles streaming from its tail (a Torpedo Ted)", many=True),)
    SETTINGS = (
        Setting("speed", Tune("BUBBLE_SPEED"), "px/s", "across"),
        Setting("bob", 0, "px", "up and down as it goes"),
        Setting("followers", 0, "", "more of it following along the same path (Boo Buddies)"),
        Setting("lag", 0, "s", "between each follower and the one ahead"),
        Setting(
            "each",
            0,
            "",
            "frames of its walk each of them keeps to, the next one the next few (0: all of them)",
        ),
        Setting("accel", 0, "px/s/s", "speeding up across (Torpedo Ted)"),
        Setting("top", None, "px/s", "as fast as it speeds up to (none: no limit)"),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero, s = scene.hero, (lambda key: cls.set(frames, scene, key))
        h, w = frames["walk"][0].h, frames["walk"][0].w
        trail = frames.get("trail")
        return plan_overhead(
            hero.x,
            h,
            w,
            hero.low,
            s("speed"),
            s("bob"),
            s("followers") * s("lag"),
            s("accel"),
            2 * trail[0].w + 2 if trail else 0,
            s("top"),
        )

    def path_parts(self):
        n, lag = self.setting("followers"), self.setting("lag")
        return (
            [self.path(self.t - k * lag)[:2] for k in range(n + 1)] if n else super().path_parts()
        )

    def _draw_behind(self, img):
        if self.state != "path":
            return
        w = self.frames["walk"][0].w
        for k in range(1, self.setting("followers") + 1):
            x, lift = self.path(max(self.t - k * self.setting("lag"), 0.0))[:2]
            own = self._own_frames(self.frames["walk"], k)
            f = own[int((self.anim + k * 0.3) / self.step_time) % len(own)]
            im = f.get(self._flipped())
            img.paste(im, (int(x + (w - f.w) / 2), round(GROUND_Y - lift - f.h)), im)
        trail = self.frames.get("trail", ())
        for k in range(2 if trail else 0):
            t = trail[(int(self.anim / frames(4)) + k) % len(trail)]  # (SMW: 4 frames a puff)
            tx = self.x + (w + k * t.w if self.dir < 0 else -(k + 1) * t.w)
            im = t.get(self.dir > 0)
            img.paste(im, (int(tx), round(self.top_y + (self.frame.h - t.h) / 2)), im)


class BigBubble(Passer):
    """A big green bubble (SMW's ghost houses): drifts toward him on its slow wave."""

    BEHAVIORS = ("big_bubble",)
    DIFFERS = (
        "Its wave is timed so its low point comes right over him (the game's lows fall where "
        "they will). Only its bottom shows: it's twice as tall as the panel.",
    )
    SETTINGS = (
        Setting("speed", slowed(60), "px/s", "across, toward him (the game: 1 px a frame)"),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero, f = scene.hero, frames["walk"][0]
        return plan_big_bubble(hero.x, f.h, f.w, hero.low, cls.set(frames, scene, "speed"))


class Wave(Passer):
    """A wavy Eerie (SMW): down on the floor, up over his head, down again."""

    BEHAVIORS = ("wave",)
    SETTINGS = (
        Setting("speed", Tune("BUBBLE_SPEED"), "px/s", "across"),
        Setting("wave", 96, "px", "from one crest of its wave to the next", game=PANEL),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero, f = scene.hero, frames["walk"][0]
        return plan_wave(
            hero.x,
            f.h,
            f.w,
            hero.low,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "wave"),
        )


class Thwimp(Passer):
    """A Thwimp hopping in, and mostly back out."""

    BEHAVIORS = ("thwimp",)
    ROOMY = True
    SETTINGS = (
        Setting(
            "hop",
            (36, 96),
            "px",
            "each hop: across, and high (as high as keeps it on the panel)",
            game=(8, 96),
            why="at the game's speed slowed it would hop only 8 px at a time",
        ),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_thwimp(
            scene.hero.x, frames["walk"][0].h, scene.hero.low, cls.set(frames, scene, "hop")
        )


class FireSnake(Thwimp):
    """A Fire Snake (SMW, sprite 1D): hops as a Thwimp does, leaving a small flame where it
    lands. Can't be stomped."""

    BEHAVIORS = ("firesnake",)
    FRAMES = (Frames("small_walk", "the small flame it leaves where it lands", many=True),)
    SETTINGS = (
        Setting("burns", 2.5, "s", "each small flame burns", game=PANEL),
        Setting("flicker", 0.8, "s", "...the last of it flickering out", game=PANEL),
    )
    DIFFERS = (
        "It hops in and out as a Thwimp does; in the game it hops at him, turning to him "
        "one hop in four, and each small flame lasts 255 frames.",
    )

    def start(self):
        super().start()
        self.flames = []

    def update(self, dt):
        was = self.lift
        super().update(dt)
        for f in self.flames:
            f[1] += dt
        self.flames = [f for f in self.flames if f[1] < self.setting("burns")]
        if self.state == "path" and self.lift <= 0.01 < was and "small_walk" in self.frames:
            self.flames.append([self.x + (self.frame.w - self.frames["small_walk"][0].w) / 2, 0.0])

    def _draw_behind(self, img):
        super()._draw_behind(img)
        if not self.flames:
            return
        seq, burns, flicker = (
            self.frames["small_walk"],
            self.setting("burns"),
            self.setting("flicker"),
        )
        for x, age in self.flames:
            if age > burns - flicker and int(age * 15) % 2:
                continue
            f = seq[int(age / 0.1) % len(seq)]
            im = f.get(False)
            img.paste(im, (round(x), GROUND_Y - f.h), im)

    def stomp(self):
        return

    @property
    def gone(self):
        return not self.flames and super().gone


# A Thwomp (SMW, sprite 26; SMWDisX bank_01), at the game's full speed: a slam is all it is.
THWOMP_FALL = (0.25, 4.0)  # px a game frame: speeding up each frame by, and at most
THWOMP_DOWN = 64  # game frames it stays down
THWOMP_RISE = 1.0  # px a game frame
THWOMP_SHAKE = (-2, 0, 2, 0)  # px down the screen goes, in turn, as it lands...
THWOMP_SHAKES = 24  # ...for this many game frames


def thwomp_path(x, over):
    """[(x, lift, face)] a game frame: down from `over` px out of view to the ground, a while
    there, and up out of view. face: the frame group it shows, None its own."""
    top = GROUND_Y + 1
    out, lift, v = [], float(top + over), 0.0
    while lift > 0:
        v = min(v + THWOMP_FALL[0], THWOMP_FALL[1])
        lift = max(lift - v, 0.0)
        out.append((x, lift, "fall"))
    out += [(x, 0.0, "fall")] * THWOMP_DOWN
    while lift < top:
        lift += THWOMP_RISE
        out.append((x, lift, None))
    return out


class Thwomp(Passer):
    """A Thwomp (SMW) slams down short of the hero, shaking the screen, then goes back up."""

    BEHAVIORS = ("thwomp",)
    ROOMY = True
    FRAMES = (
        Frames("walk", "its calm face, rising again", need=True, many=False),
        Frames("look", "looking at him, about to fall (it does that out of view)", many=False),
        Frames("fall", "angry, falling and landed (without it: its calm face)", many=False),
    )
    SETTINGS = (
        Setting(
            "over",
            16,
            "px",
            "how far out of view it falls from: the more, the faster it comes in",
            game=PANEL,
        ),
        Setting("gap", (4, 10), "px", "how far off him it comes down", game=PANEL),
    )
    DIFFERS = (
        "It hangs out of view, and goes back up there; in the game it falls once he's near.",
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hx, w = scene.hero.x, frames["walk"][0].w
        gap = random.uniform(*cls.set(frames, scene, "gap"))
        spots = [x for x in (hx - gap - w, hx + 16 + gap) if 0 <= x <= W - w]
        if not spots:
            return None
        x = random.choice(spots)
        pts = thwomp_path(x, cls.set(frames, scene, "over"))

        def path(t):
            return pts[min(int(t * FPS), len(pts) - 1)]

        path.lands = next(n for n, p in enumerate(pts) if p[1] == 0) / FPS
        return path, len(pts) / FPS, 1 if x > hx else -1

    @property
    def shake(self):
        since = self.t - self.path.lands if self.state == "path" else -1
        if not 0 <= since < THWOMP_SHAKES / FPS:
            return 0
        return THWOMP_SHAKE[int(since / PANEL_FRAME) % len(THWOMP_SHAKE)]

    @property
    def frame(self):
        if self.state == "path" and self.path_frame in self.frames:
            return self.frames[self.path_frame]
        return self.frames["walk"][0]


# A Fishbone (SMW, castle water): swims in spurts, speeding up for 48 frames (by 1/16
# px a frame every other frame, to 1 px a frame), then easing off for 48 (by 1/16 every
# 4); its tail wags (a frame every 2) as it speeds up, and now and then it blinks.
def fishbone_path(x0, d, seconds):
    """[(x, frame)] a game frame, its spurts slowed like every speed across."""
    out, x, v, t, speeding, blink = [], x0, 0, 0, True, 0
    for n in range(int(seconds * 60)):
        if speeding:
            if n % 2 and v < 16:
                v += 1
        elif n % 4 == 0 and v > 0:
            v -= 1
        t += 1
        if t >= 48:
            speeding, t = not speeding, 0
        if n % 128 == 0 and random.random() < 0.5:
            blink = 12
        blink = max(blink - 1, 0)
        x += d * v / 16 * SLOWDOWN
        f = (n // 2) % 2 if speeding else 0
        out.append((x, f + (2 if blink else 0)))
    return out


class Fishbone(Swimmer):
    """A Fishbone swimming past over his head in spurts."""

    BEHAVIORS = ("fishbone",)
    FRAMES = (Frames("blink", "blinking, between spurts", need=True, many=True),)

    @classmethod
    def plan(cls, scene, frames, behavior):
        hx, w = scene.hero.x, frames["walk"][0].w
        d = random.choice((-1, 1))
        x0 = -float(w) if d > 0 else float(W)
        lift = pass_at(16 + 1, frames["walk"][0].h)
        steps = fishbone_path(x0, d, 30)
        end = (
            next((n for n, (x, _) in enumerate(steps) if not -w - 1 < x < W + 1), len(steps) - 1)
            / 60
        )

        def path(t):
            x, f = steps[min(int(t * 60), len(steps) - 1)]
            return x, lift, f

        return (
            (path, end, d)
            if check_path(path, frames["walk"][0].h, hx, t_max=end, clear=1, w=w)
            else None
        )

    @classmethod
    def sync_rank(cls):
        return None

    @property
    def frame(self):
        if self.state == "path" and self.path_frame is not None and self.path_frame >= 2:
            return self.frames["blink"][self.path_frame - 2]
        return super().frame


# The Fishin' Boo (SMW): it chases Mario, speeding up toward him by 1/16 px a frame per
# frame, to 2 px a frame, so it overshoots and swings back and forth over him. Only its
# flame shows here (the Boo, 71 px above it, is off the top).
class FishinBoo(Passer):
    """The Fishin' Boo's flame on its line, swinging over the hero."""

    BEHAVIORS = ("fishin",)
    FRAMES = (Frames("line", "its fishing line, the flame hanging from it", need=True),)
    DIFFERS = (
        "Only its flame shows, on its line (the Boo is off the top), and after a while it's reeled "
        "up out of sight.",
    )
    SETTINGS = (
        Setting("accel", slowed(225), "px/s/s", "speeding up toward him"),
        Setting("speed", slowed(120), "px/s", "at most, across"),
        Setting(
            "dance", (5.0, 8.0), "s", "it swings about over him before it's reeled up", game=PANEL
        ),
        Setting("reel", 30.0, "px/s", "up, as it's reeled in", game=PANEL),
        Setting("anim", 4, "frames", "a frame of the flame"),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero = scene.hero
        w, h = frames["walk"][0].w, frames["walk"][0].h
        mid = hero.x + 8
        d = random.choice((-1, 1))
        top, accel, reel = (
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "accel"),
            cls.set(frames, scene, "reel"),
        )
        x, v = (-float(w) if d > 0 else float(W)), d * top
        low, dance = hero.low + 2, random.uniform(*cls.set(frames, scene, "dance"))
        steps, dt, t = [], 1 / 60, 0.0
        while True:
            toward = 1 if mid > x + w / 2 else -1
            v = max(-top, min(top, v + toward * accel * dt))
            x += v * dt
            lift = low + (reel * (t - dance) if t > dance else 0.0)
            steps.append((x, lift))
            t += dt
            if lift > GROUND_Y + 2 or t > 30:
                break
        end = len(steps) / 60

        def path(t):
            sx, sl = steps[min(int(t * 60), len(steps) - 1)]
            return sx, sl

        return (
            (path, end, d)
            if check_path(path, h, hero.x, t_max=end, clear=1, w=w, hh=hero.low)
            else None
        )

    @property
    def frame(self):
        walk = self.frames["walk"]
        return walk[int(self.anim / self.step_time) % len(walk)]

    def _draw_behind(self, img):
        if self.state != "path":
            return
        line = self.frames["line"]
        im = line.get()
        x, y = round(self.x + self.frame.w / 2), round(self.top_y)
        while y > 0:
            img.paste(im, (x, y - line.h), im)
            y -= line.h


class Climber(Passer):
    """A net Koopa climbing across the fence, in front (over his head) or behind it. The
    game turns it round once the middle of its body (its side check, 16 px down its 32)
    would leave the mesh, so it hangs at most half below the fence's edge. Where the fence
    stops short, it climbs off its end, swings round side-on (climb_turn) and climbs back."""

    BEHAVIORS = ("climb",)
    on_net = True
    FRAMES = (
        Frames("behind", "climbing on the far side of the fence, facing out", need=True, many=True),
        Frames("climb_turn", "turning round on the fence, its arms back to it", many=False),
    )
    SETTINGS = (
        Setting(
            "speed", slowed(30), "px/s", "climbing across (SMW's red one: 60 px/s in the game)"
        ),
        Setting("turn", 24, "frames", "it hangs side-on past a fence's end"),
        Setting(
            "shows",
            12,
            "px",
            "of it at least in view, at its highest past a fence's end",
            game=PANEL,
        ),
    )

    @classmethod
    def available(cls, scene):
        return scene.stage.climb is not None or scene.stage.net() is not None

    def start(self):
        super().start()
        self.start_behind, self.turn_at, self.overhead = False, None, False
        self.by_the_door = False  # he gets away from it round a swivel door

    @property
    def behind(self):
        turned = self.turn_at is not None and getattr(self, "t", 0.0) >= self.turn_at
        return self.start_behind != turned

    @property
    def ducked_under(self):
        return self.overhead or not self.behind

    @property
    def passes_behind(self):
        return self.behind

    @property
    def behind_scenery(self):
        return self.behind and self.path_frame != 2

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        if scene.hero.on_net:
            return cls._on_his_net(scene, kind, frames, faces_left, behavior)
        if scene.hero.may_climb and dice.chance("climbs on to meet it", KOOPA_CHANCE):
            scene.hero.climb_on()
            scene.director.hold(kind)
            return None
        behind = dice.chance("behind the fence", 0.5)
        e = super().arrive(scene, kind, frames, faces_left, "climb_behind" if behind else behavior)
        if e is not None:
            e.start_behind, e.turn_at = behind, getattr(e.path, "turn_at", None)
            e.overhead = cls._overhead_fence(scene)
        return e

    @classmethod
    def _on_his_net(cls, scene, kind, frames, faces_left, behavior, timed=False):
        """Where he climbs too: right across, on the other side of the net from him, to be punched,
        or on his own: low enough for him to be at its head, to stomp it."""
        hero, w = scene.hero, frames["walk"][0].w
        if hero.busy:
            scene.director.hold(kind)
            return None
        stage, h = scene.stage, frames["walk"][0].h
        left, right, *_ = stage.climb or stage.fence
        if stage.climb:
            lowest, highest = GROUND_Y - H, -3
        else:
            lowest = max(1, hero.up_down[0] - h // 2)
            highest = min(hero.up_down[1] + 18, GROUND_Y - 12)
        # from the side he's further from, if the net goes on off the panel there
        ways = [d for d, there in ((1, left <= 0), (-1, right >= W - 1)) if there]
        d = max(ways, key=lambda d: hero.mid if d > 0 else W - hero.mid)
        x0, lift = (-float(w) if d > 0 else float(W)), random.randint(lowest, highest)
        same = dice.chance("his side of the net", 0.5)
        high = hero.up_down[1] + 13 - h
        if not stage.climb and high < lowest:
            same = False  # (no room over the floor to be at its head)
        if same:
            lift = random.randint(min(lowest, high - 2), high)
        lift = float(lift)
        speed = cls.set(frames, scene, "speed")
        e = cls(kind, frames, faces_left, x0, d, behavior, tune=own_tune(scene, frames))
        e.by_the_door = same and not timed and hero.can_swing and dice.chance("by the door", 0.5)
        e.start_behind = hero.far_side if same else not hero.far_side
        e.follow(lambda t: (x0 + d * speed * t, lift), (W + w) / speed)
        scene.director.pending = None
        return e

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        if not scene.stage.climb:
            return super().arrive_on_time(scene, kind, frames, faces_left, behavior, left)
        w = frames["walk"][0].w
        if left > (W + w) / 2 / cls.set(frames, scene, "speed"):
            return None
        return cls._on_his_net(scene, kind, frames, faces_left, behavior, timed=True)

    def stomped_by(self, hero):
        """Off it: punched from the other side, up and away from him; stomped, straight down."""
        self.star_hit(1 if self.x > hero.x else -1)
        if self.behind == hero.far_side:
            self.vy = self.fall_vx = 0.0
        return "now"

    @property
    def pops_low(self):
        return False

    def touch_ok(self, hero):
        if hero.on_net and (hero.far_side != self.behind or hero.over(self)):
            return True
        return super().touch_ok(hero)

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero = scene.hero
        h, w = frames["walk"][0].h, frames["walk"][0].w
        speed = cls.set(frames, scene, "speed")
        net = scene.stage.net()
        if net is None:
            return None
        left, right, lift, top = net
        if cls._overhead_fence(scene):
            lift = max(hero.low + 2, lift - h // 2)
        if left <= 0 and right >= W - 1:
            if behavior == "climb_behind":
                d = random.choice((1, -1))
                x0 = -float(w) if d > 0 else float(W)
                return (lambda t: (x0 + d * speed * t, float(lift))), (W + w) / speed, d
            return plan_overhead(hero.x, h, w, max(hero.low, lift - 2), speed, high=False)
        d = 1 if left <= 0 else -1
        x0 = -float(w) if d > 0 else float(W)
        turn_x = float(right + 1) if d > 0 else float(left - w)
        reach = abs(turn_x - x0)
        # whether he's below where it goes: the fence, and its width past the end
        lo, hi = (left, right + 1 + w) if d > 0 else (left - w, right + 1)
        under = edge_gap(hero.x, lo, hi - lo) < 4
        highest = min(GROUND_Y - cls.set(frames, scene, "shows"), top - h // 2)
        y = float(random.randint(lift, max(lift, highest)))
        y = max(float(hero.low + 2), y) if under else y
        arrive = reach / speed
        hold = cls.set(frames, scene, "turn") / 60 if "climb_turn" in frames else 0.0

        def path(t):
            if t < arrive:
                return x0 + d * speed * t, y, None, d
            if t < arrive + hold:
                return turn_x, y, 2, d
            return turn_x - d * speed * (t - arrive - hold), y, None, -d

        path.turn_at = arrive + hold
        return path, 2 * arrive + hold, d

    @staticmethod
    def _overhead_fence(scene):
        """The fence's edge is over his head (he's under it, not in front of it)."""
        net = scene.stage.net()
        return net is not None and net[2] >= art_height(scene.hero.look.stand)

    @property
    def frame(self):
        if self.path_frame == 2:
            return self.frames["climb_turn"]
        if self.behind:
            seq = self.frames["behind"]
            return seq[int(self.anim / self.step_time) % len(seq)]
        return super().frame


class Hopper(Passer):
    """A Paratroopa bouncing clean over the hero standing: he just looks up."""

    BEHAVIORS = ("hop",)
    hops_over = True
    SETTINGS = (
        Setting("bounce", Tune("HOP_BOUNCE"), "px", "each bounce: long, and high"),
        Setting("gravity", Tune("HOP_GRAVITY"), "px/s/s", "pulling it down"),
    )

    @classmethod
    def plan(cls, scene, frames, behavior, hx=None):
        hero = scene.hero
        hx = hero.x if hx is None else hx
        d = hop_side()
        # (the other way, if one lands over a drop)
        ways = (d,) if scene.stage.ground == (-math.inf, math.inf) else (d, -d)
        for way in ways:
            plan = plan_hops(
                hx,
                frames["walk"][0].h,
                cls.set(frames, scene, "gravity"),
                cls.set(frames, scene, "bounce"),
                way,
                frames["walk"][0].w,
                art_height(hero.look.stand),
                scene.stage.ground,
            )
            if plan:
                return plan
        return None

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """As any passer; but where its bounces would land over a drop either way, he steps
        over first to the nearest spot they don't."""
        hero = scene.hero
        if (
            hero.state == "idle"
            and scene.stage.ground != (-math.inf, math.inf)
            and cls.plan(scene, frames, behavior) is None
        ):
            spots = [x for x in stand_spots(hero) if cls.plan(scene, frames, behavior, x)]
            if spots:
                scene.director.step_aside(kind, float(min(spots, key=lambda x: abs(x - hero.x))))
                return None
        return super().arrive(scene, kind, frames, faces_left, behavior)


class Boo(Passer):
    """A Boo creeping up behind the hero: he turns round only once it's there, and it hides
    its face."""

    BEHAVIORS = ("float",)
    FRAMES = (Frames("hide", "hiding its face, once he turns round", many=False),)
    SETTINGS = (
        Setting(
            "speed", Tune("BOO_SPEED"), "px/s", "creeping up behind him (the game: up to this)"
        ),
        Setting("gap", 6, "px", "between it and his back when he turns round", game=PANEL),
        Setting("freeze", 1.5, "s", "it hides its face before floating off", game=PANEL),
    )

    @property
    def noticed(self):
        return self.path_frame == 1

    @property
    def frame(self):
        if self.state == "path" and self.path_frame == 1 and "hide" in self.frames:
            return self.frames["hide"]
        if self.state == "path":
            return self.frames["walk"][0]
        return super().frame

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero, s = scene.hero, (lambda key: cls.set(frames, scene, key))
        plan = plan_boo(hero.x, hero.dir, s("speed"), s("gap"), s("freeze"))
        if plan is None:
            hero.face(-hero.dir, skid=False)
            plan = plan_boo(hero.x, hero.dir, s("speed"), s("gap"), s("freeze"))
        return plan

    @classmethod
    def sync_rank(cls):
        return 6

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """One creeping up behind him, hiding its face as he turns, right on the minute."""
        hero, speed, gap = (
            scene.hero,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "gap"),
        )
        if hero.state != "idle":
            return None

        def creep(facing):
            behind = -facing
            x0 = -16.0 if behind < 0 else float(W)
            dist = abs(hero.x + behind * (16 + gap) - x0)
            return dist / speed if dist >= 12 else None

        t = creep(hero.dir)
        if t is None:
            t = creep(-hero.dir)
        if t is None or left > t:
            return None
        plan = cls.plan(scene, frames, behavior)
        if plan is None:
            return SKIP
        path, seconds, d = plan
        e = cls(kind, frames, faces_left, 0, d, behavior, tune=own_tune(scene, frames))
        e.follow(path, seconds)
        return e


class Zigzag(Passer):
    """A Zigzag Lava Bubble (SMW): its rounded end leads, at 45 degrees."""

    BEHAVIORS = ("zigzag",)
    FRAMES = (
        Frames(
            "down", "going down, its rounded end leading: a frame for each walk frame", many=True
        ),
    )
    SETTINGS = (
        Setting("speed", slowed(60), "px/s", "across, and up or down at the same"),
        Setting(
            "top",
            44,
            "px",
            "over the ground it bounces back down at (off the top of the panel)",
            game=PANEL,
        ),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_zigzag(
            scene.hero.x,
            frames["walk"][0].h,
            scene.hero.low,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "top"),
        )

    def _body_frame(self):
        frame = self.frame
        if (
            self.state == "path"
            and "down" in self.frames
            and self.path(self.t + 0.05)[1] < self.path(self.t)[1]
        ):
            # (the sheet has a row going up-left and one going down-left)
            walk = self.frames["walk"]
            frame = self.frames["down"][walk.index(frame) if frame in walk else 0]
        return frame


# A bubble with a Cheep-Cheep in it (SMW): it pops when it touches the hero, or after its
# timer runs out (255 counts, one every 2 frames, flashing for the last 96). The fish flops
# 3.5-17.5 px/s across, a hop
FLOP_SPEEDS = [slowed(abs(v) * 60 / 16) for v in (0x08, 0x10, 0x04, 0x14)]
FLOP_HOPS = [game_rise(v, 3) for v in (0x20, 0x18, 0x30, 0x28)]  # 11, 6, 24, 17 px up
KICKED_UP = game_rise(0x20, 3)


class Bubble(Passer):
    """A bubble (SMW) with a Cheep-Cheep in it: it pops, and the fish flops till he kicks it."""

    BEHAVIORS = ("bubble",)
    FRAMES = (
        Frames("flop", "the fish out of its bubble, flopping on the floor", need=True, many=True),
    )
    ROOMY = True
    WATCHED = ("drop",)
    ducked_under = False
    SETTINGS = (
        Setting("speed", Tune("BUBBLE_SPEED"), "px/s", "across"),
        Setting(
            "bob",
            2,
            "px",
            "up and down as it floats",
            game=18,
            why="the game's would take it into him",
        ),
        Setting("life", 510, "frames", "before it pops by itself (255 counts, one every 2 frames)"),
        Setting("flash", 192, "frames", "it flashes for the last of its life"),
        Setting("watch", 1.5, "s", "he watches the fish flop before kicking it", game=PANEL),
        Setting("flop_anim", 8, "frames", "a frame of the fish flopping"),
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero = scene.hero
        w = frames["walk"][0].w
        plan = plan_bubble(
            hero.x,
            w,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "bob"),
            cls.set(frames, scene, "life") / 60,
            scene.stage.ground,
            art_height(hero.look.stand),
        )
        if plan is None:
            return None
        _path, _seconds, d = plan
        fish = hero.x - w + (w - 16) / 2 if d > 0 else hero.x + 16 + (w - 16) / 2
        if not hero.stand_min <= fish <= hero.stand_max:
            return None
        return plan

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        e = super().arrive(scene, kind, frames, faces_left, behavior)
        if e is not None:
            x0, x1 = scene.stage.ground
            lo = max(scene.hero.stand_min, 0.0 if x0 == -math.inf else x0)
            hi = min(scene.hero.stand_max, (W if x1 == math.inf else x1) - 16.0)
            e.flops_in = (lo, hi)
        return e

    def start(self):
        super().start()
        self.flop_t, self.hop_vx, self.upside_down = 0.0, 0.0, False
        self.flops_in = (0.0, W - 16.0)

    def response(self, hero):
        if self.state == "shell" and self.flop_t < self.setting("watch"):
            return "watch_it"
        return super().response(hero)

    def _touching_hero(self):
        if self.hero_x is None:
            return False
        f = self.frames["walk"][0]
        return path_touches(
            self.x, self.lift - self.hero_lift, f.h, self.hero_x, 0, f.w, self.hero_h
        )

    def _pop(self):
        w = self.frames["walk"][0].w
        self.state, self.flop, self.vy = "drop", True, 0.0
        self.x += (w - 16) / 2
        self.lift += 8

    def act(self, dt):
        if self.state == "path" and (self._touching_hero() or self.t + dt >= self.path_end):
            self._pop()
        if self.state == "drop":
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            if self.lift <= 0:
                self.lift, self.state, self.vy = 0.0, "shell", 0.0
        elif self.state == "shell":
            self.flop_t += dt
            if self.lift <= 0 and self.vy <= 0:
                self._hop()
            self.x += self.hop_vx * dt
            lo, hi = self.flops_in
            if not lo <= self.x <= hi:
                self.x, self.hop_vx = min(max(self.x, lo), hi), -self.hop_vx
            self.vy = self.fall(self.vy, dt)
            self.lift = max(self.lift + self.vy * dt, 0.0)

    def _hop(self):
        self.vy = launch(fit_height(random.choice(FLOP_HOPS), 16), self.gravity)
        vx = random.choice(FLOP_SPEEDS) * random.choice((-1, 1))
        if self.hero_x is not None:
            hop = self.hop_time(self.vy**2 / (2 * self.gravity))
            land = self.x + vx * hop
            toward_him = (vx > 0) == (self.hero_x > self.x)
            if (
                abs(land - self.hero_x) < 18
                or (land - self.hero_x) * (self.x - self.hero_x) < 0
                or (toward_him and min(abs(self.x - self.hero_x), abs(land - self.hero_x)) < 32)
            ):
                vx = -vx
            lo, hi = self.flops_in
            if not lo <= self.x + vx * hop <= hi:
                vx = 0.0  # against the wall: hop in place rather than back into him
        self.hop_vx = vx
        if random.random() < 0.5:
            self.upside_down = not self.upside_down
        if random.random() < 0.5:
            self.dir = 1 if vx > 0 else -1

    def _body_dx(self, frame):
        return 0 if self.flop else super()._body_dx(frame)

    def kick_reach(self, hero):
        # The flopping fish: only once it's really against him (their art touching), as in the
        # game, where it's kicked by running into it; not from a step off, or while it's
        # hopping over his head.
        if self.state != "shell":
            return super().kick_reach(hero)
        fish = self.frame.image.getbbox()
        him = hero.look.stand.image.getbbox()
        if not fish or not him:
            return False
        fl, fr = fish[0], fish[2]
        if self._flipped():
            fl, fr = self.frame.w - fr, self.frame.w - fl
        hl, hr = him[0], him[2]
        if hero.dir < 0:
            hl, hr = hero.look.stand.w - hr, hero.look.stand.w - hl
        apart = max(self.x + fl - (hero.x + hr), hero.x + hl - (self.x + fr))
        return apart <= 0 and self.lift - hero.lift < art_height(hero.look.stand)

    def kick(self, direction):
        # (SMW: kicked, it's knocked out: up at 2 px a frame and 1 across, upside down)
        self.state, self.flips, self.still = "fall", True, False
        self.vy = launch(fit_height(KICKED_UP, 16), self.gravity)
        self.fall_vx, self.upside_down = direction * self.tune.KNOCK_SPEED, False

    @property
    def frame(self):
        if self.flop and self.state != "boom":
            flop = self.frames["flop"]
            return flop[int(self.anim / frames(self.setting("flop_anim"))) % len(flop)]
        return super().frame

    def _shown(self, im):
        if (
            self.state == "path"
            and self.path_end - self.t < self.setting("flash") / 60
            and int((self.path_end - self.t) / frames(4)) % 2
        ):
            return None
        if self.state == "shell" and self.upside_down:
            return ImageOps.flip(im)
        return im


class Leaper(Enemy):
    """A Cheep-Cheep leaping straight up into the soles of the hero's feet (at the game's
    leap speed, under gravity); it flips over and drops away."""

    BEHAVIORS = ("leap",)
    DIFFERS = (
        "It comes straight up under his feet, at the game's speed and gravity (the game's leaps "
        "from the water toward Mario).",
    )
    SETTINGS = (Setting("speed", Tune("LEAP_SPEED"), "px/s up", "up, as it leaps"),)

    def start(self):
        self.flips = True
        self.state, self.t = "leap", 0.0
        self.lift = self.lift0

    def response(self, hero):
        return "bump" if self.state == "leap" else super().response(hero)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        if hold_if_busy(scene, kind):
            return None
        scene.director.pending = None
        return cls(
            kind,
            frames,
            faces_left,
            scene.hero.x,
            random.choice((-1, 1)),
            behavior,
            tune=own_tune(scene, frames),
        )

    @classmethod
    def sync_rank(cls):
        return 3

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # Sent early, from further below, to reach his feet right on the minute (it covers
        # (H - GROUND_Y) px on screen).
        if left > 0.5 or scene.hero.state != "idle":
            return None
        e = cls(
            kind,
            frames,
            faces_left,
            scene.hero.x,
            random.choice((-1, 1)),
            "leap",
            tune=own_tune(scene, frames),
        )
        e.t = e.reach_time(H - GROUND_Y) - left
        return e

    def reach_time(self, rise):
        v, g = self.setting("speed"), self.gravity
        return (v - math.sqrt(max(v * v - 2 * g * rise, 0.0))) / g

    def act(self, dt):
        if self.state == "leap":
            self.t += dt
            t = max(self.t, 0.0)
            self.lift = (
                self.lift0
                + self.setting("speed") * self.t
                - (self.gravity * t * t / 2 if self.t > 0 else 0.0)
            )

    @property
    def gone(self):
        if self.state == "leap":
            return self.t > 2
        return super().gone
