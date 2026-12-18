"""Things that pass by along a path planned never to touch the hero (Cheep-Cheeps,
Paratroopa hops, Boos, Bloopers, Thwimps...), and the leaping Cheep-Cheep that
comes up into his feet."""

import math
import random

from PIL import ImageOps

from ...scene import GROUND_Y, REACH, WIDER, H, W
from ..common import (
    SLOWDOWN,
    _check,
    _touches,
    art_height,
    edge_gap,
    fit_height,
    frames,
    game_rise,
    launch,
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
from .base import SKIP, Enemy


class Passer(Enemy):
    """Passes by along a planned path (`follow`, from the planners), and is gone at its end.
    These all happen around the hero, so only while he's standing still."""

    BEHAVIORS = ()
    ROOMY = False  # it needs room to one side of him (to land, settle, turn back)

    @classmethod
    def plan(cls, scene, frames, behavior):
        """Its path past the hero: (path, seconds, direction), or None."""
        return None

    @classmethod
    def set(cls, frames, scene, key):
        """One of its settings, for planning its path."""
        return cls.setting_in(frames, scene.tune, key)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)  # it comes once he stops
            return None
        scene.director.pending = None
        plan = cls.plan(scene, frames, behavior)
        if plan is None and cls.ROOMY:
            # standing mid-panel, he steps over towards the nearer side first
            spot = 38.0 if hero.x + 8 > W / 2 else 10.0
            if abs(hero.x - spot) > 0.5:
                scene.director.step_aside(kind, spot)
                return None
        if plan is None:
            scene.director.try_later()
            return None
        path, seconds, d = plan
        e = cls(kind, frames, faces_left, 0, d, behavior, tune=scene.tune)
        e.follow(path, seconds)
        return e


class Arc(Passer):
    """A Cheep-Cheep flying past, up out of the water in an arc, over him."""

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
    def sync_rank(cls, behavior):
        return 5  # (the seabed: nothing else to stomp)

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

        e = cls(kind, frames, faces_left, 0, d, behavior, tune=scene.tune)
        e.follow(path, (W + 32) / speed)
        return e


class Beetle(Swimmer):
    """A Para-Beetle (SMB3, prg005.asm:3457-3632): flies straight across. Low, its top RIDE_TOP px
    up, the hero hops onto it and rides it (riding.Ride): landing on it is no stomp, and it's
    never timed to the minute. Landed on, it dips under him (DIP, then climbs at CLIMB, carrying him
    across): the game's dip is 4.1 px in its frames, here about 4 px, with the panel's slowed speeds
    and gravity as elsewhere. He hops off before his head is at the panel's top (or, the scene done,
    rides it off the panel: Ride.carry), and it flies on: its climb eases off by PULL once he's off it
    (prg005.asm:3622-3632), so it rises a few px more and flies on level there. High, it passes over
    his head, as a Swimmer does."""

    BEHAVIORS = ("beetle",)
    FLAGS = (Setting("swims", False, "flag", "it flies: it comes anywhere but a seabed"),)
    RIDE_SHARE = 0.8  # how often it comes low (one he can ride), not high over his head
    # px of his walk he needs behind him to hop off backwards, clear of it (Ride.hop_off)
    RIDE_ROOM = 26
    RIDE_TOP = 6  # px its top is up, low: his feet on it, his head still on the panel
    # px/s down as it dips (SMB3: its YVel is $0C, 12/16 px a frame; $14 for big Mario)
    DIP = rising(12)
    PULL = pull(1)  # px/s/s it loses of that (SMB3: 1/16 px a frame, each frame)
    # px/s up at most, climbing with him on (SMB3: -16/16 px a frame for small Mario)
    CLIMB = rising(16)
    rideable = False  # (set when it's planned low)
    ridden = False  # with him on it
    LANDED = (
        "Lands on the Para-Beetle: it dips under him, then climbs, carrying him across; he hops "
        "off before its top gets to the panel's"
    )
    rode = False  # he's ridden it (once: after that it just passes)
    sink = 0.0  # px it's dipped (negative: above its level)
    sink_v = 0.0  # px/s down

    @classmethod
    def plan(cls, scene, frames, behavior):
        if random.random() < cls.RIDE_SHARE:
            lo, hi = scene.hero.walk_span()
            hx = scene.hero.x
            # across him from the side he has room behind him on: he hops off the way it's come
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
    def sync_rank(cls, behavior):
        # (it can't be stomped: nothing to time the minute on)
        return None

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        return SKIP

    def follow(self, path, seconds):
        super().follow(path, seconds)
        self.rideable = self.lift + self.height <= self.RIDE_TOP + 1
        # (the hero's timing: he lands on it, as on a Bullet Bill)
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
            return "time_jump"  # (he times a jump onto it: Responses.time_jump)
        return super().response(hero)

    @property
    def carries(self):
        return self.state == "path" and self.ridden

    def mount(self):
        """Landed on: it starts to dip under him, from its level."""
        self.ridden, self.rode, self.sink_v = True, True, self.DIP

    def release(self):
        self.ridden = False

    def act(self, dt):
        if self.ridden:
            self.sink_v = max(self.sink_v - self.PULL * dt, -self.CLIMB)
            self.sink += self.sink_v * dt
        else:
            # let go (or never ridden): its climb eases off to nothing, and it flies on level from there
            step = self.PULL * dt
            self.sink_v = (
                min(self.sink_v + step, 0.0) if self.sink_v < 0 else max(self.sink_v - step, 0.0)
            )
            self.sink += self.sink_v * dt

    def touch_ok(self, hero):
        # (hopping off its top, he drops past its side before he's clear: that's leaving it, as landing is)
        return super().touch_ok(hero) or hero.state == "unride"

    def update(self, dt):
        super().update(dt)  # (its path, and act: the dip)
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
        # its path's frames: 0-1 asleep (its "sleep"), 2-3 swimming (its "walk")
        if self.state == "path" and self.path_frame is not None:
            seq = self.frames["sleep"] if self.path_frame < 2 else self.frames["walk"]
            return seq[self.path_frame % 2 % len(seq)]
        return super().frame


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
    """A Blooper pulsing in, bobbing in front of him, and away; with babies (SMB3's
    Blooper with kids), they trail after it along the way it's come."""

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
    TRAIL_TIME = 12.0  # s at most its babies take to follow it off, once its own path's done

    @classmethod
    def plan(cls, scene, frames, behavior):
        return plan_blooper(scene.hero.x, frames["walk"][0].h)

    @classmethod
    def sync_rank(cls, behavior):
        # (the seabed, as a swimmer: 3-1 has only Bloopers)
        return 5

    @classmethod
    def takes(cls, spec, tune):
        # (in, its bobs, away; its babies after: measured)
        return 19.0 if spec.get("followers") else 13.0

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """In front of him on the minute, bobbing: it drops the time there. Sent as late as
        its pulses in (9 px each, plan_blooper's) and one bob leave it."""
        x0 = -16.0 if scene.hero.x + 8 > W / 2 else float(W)
        reach = math.ceil((abs(scene.hero.x - x0) - 22) / 9) * 1.2 + 1.2
        if left > reach:
            return None
        hero = scene.hero
        if hero.state != "idle":  # it comes to him standing: he stops where he is
            if hero.state == "walk":
                hero.step_to(round(hero.x))
            return SKIP if left <= 0 else None
        e = cls.arrive(scene, kind, frames, faces_left, behavior)
        return SKIP if e is None and left <= 0 else e

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        # With babies trailing after it: where it's been, so clear of him too (they're
        # smaller), and it's not gone till the last one is off the panel.
        e = super().arrive(scene, kind, frames, faces_left, behavior)
        if e is not None and e.spec.get("followers"):
            e.own_end = e.path_end
            e.path_end += cls.TRAIL_TIME
            # (single file back the way it's coming, off the panel, to follow it in)
            back = -1 if e.path(0.5)[0] > e.x else 1
            e.crumbs = [
                (e.x + back * e.setting("spacing") * k, e.lift)
                for k in range(e.spec["followers"] + 1, -1, -1)
            ]
        return e

    def update(self, dt):
        super().update(dt)
        # The trail of where it's been: a point each time it's gone `spacing` px from the
        # last (SMB3 keeps a point every frame; but this one bobs in place a while, where a
        # trail by the frame would bring them all in on top of it: by the way it's come,
        # they wait behind it till it moves on, and follow it just where it went).
        if self.state == "path" and self.spec.get("followers"):
            x, lift = self.crumbs[-1]
            if math.hypot(self.x - x, self.lift - lift) >= self.setting("spacing") / 2:
                self.crumbs.append((self.x, self.lift))
                del self.crumbs[: -4 * (self.spec["followers"] + 2)]

    def kids(self):
        """Where each baby is ((x, lift, facing) of its middle line), the nearest first:
        `spacing` px apart back along the trail from where it is now."""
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

    def _draw_path_extras(self, img):
        if self.state != "path" or not self.spec.get("followers"):
            return super()._draw_path_extras(img)
        seq = self.frames.get("kid") or self.frames["walk"]
        w = self.frames["walk"][0].w
        for k, (x, lift, d) in enumerate(self.kids(), 1):
            f = seq[int((self.anim + k * 0.3) / self.step_time) % len(seq)]
            im = f.get((d > 0) if self.faces_left else (d < 0))
            img.paste(im, (int(x + (w - f.w) / 2), round(GROUND_Y - lift - f.h)), im)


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


class BigBubble(Passer):
    """A big green bubble (SMW's ghost houses): drifts across toward him on its slow
    wave, coming down over his head (he ducks under it) and back up."""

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
    """A wavy Eerie (SMW): down on the floor, up over his head (he ducks), and down
    again the other side."""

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
    """A Fire Snake (SMW's hopping flame, sprite 1D) hopping in short of the hero and
    mostly back out, as a Thwimp does; where it lands it leaves a small flame
    ("small_walk"), which burns a while and dies down. It can't be stomped."""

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
        self.flames = []  # [x, s since it was left]
        self.landed = True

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
        return  # (it can't be)

    @property
    def gone(self):
        return not self.flames and super().gone


# A Thwomp (SMW, sprite 26; SMWDisX bank_01): it hangs, looks once he's within 64 px
# and falls once he's within about 40, speeding up by 1/4 px a frame each frame to 4 px
# a frame; it stays down 64 frames (the screen shakes 24), then rises at 1 px a frame.
THWOMP_FALL = (0.25, 4.0)  # px a game frame: speeding up each frame by, and at most
THWOMP_DOWN = 64  # game frames it stays down
THWOMP_RISE = 1.0  # px a game frame


def thwomp_path(x, hang, look):
    """[(x, lift, face)] a game frame: down into view at its rising speed to `hang` px up,
    still, looking at him for `look` frames ("look"), then angry ("fall") down to the
    ground, a while there, and up out of view. face: the group it shows, None its own."""
    top = GROUND_Y + 1  # (its bottom above the panel)
    out, lift = [], float(top)
    while lift > hang:
        lift = max(lift - THWOMP_RISE, hang)
        out.append((x, lift, None))
    out += [(x, hang, None)] * 10 + [(x, hang, "look")] * look
    v = 0.0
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
    """A Thwomp (SMW) comes down into view beside the hero, glares, and slams down short
    of him; after a while it rises back out of sight."""

    BEHAVIORS = ("thwomp",)
    ROOMY = True
    FRAMES = (
        Frames("walk", "its calm face: hanging, and rising again", need=True, many=False),
        Frames("look", "looking at him, about to fall (without it: its calm face)", many=False),
        Frames("fall", "angry, falling and landed (without it: its calm face)", many=False),
    )
    SETTINGS = (
        Setting(
            "hang",
            8,
            "px",
            "how far up it hangs (its bottom), before it falls (on a 32 px tall panel: as much higher as it's taller)",
            game=PANEL,
        ),
        Setting("gap", (4, 10), "px", "how far off him it comes down", game=PANEL),
        Setting("look", 24, "frames", "it looks at him this long before it falls", game=PANEL),
    )
    DIFFERS = (
        "It comes down into view, to where it hangs, at its rising speed; in the game it's "
        "there all along, falls only once he's near, and the screen shakes as it lands.",
    )

    @classmethod
    def plan(cls, scene, frames, behavior):
        hx, w = scene.hero.x, frames["walk"][0].w
        gap = random.uniform(*cls.set(frames, scene, "gap"))
        spots = [x for x in (hx - gap - w, hx + 16 + gap) if 0 <= x <= W - w]
        if not spots:
            return None
        x = random.choice(spots)
        gf = 1 / (60 * SLOWDOWN)
        hang = cls.set(frames, scene, "hang") + REACH  # (as near the top on a taller panel)
        pts = thwomp_path(x, hang, cls.set(frames, scene, "look"))

        def path(t):
            return pts[min(int(t / gf), len(pts) - 1)]

        return path, len(pts) * gf, 1 if x > hx else -1

    @property
    def frame(self):
        if self.state == "path" and self.path_frame in self.frames:
            return self.frames[self.path_frame]
        return self.frames["walk"][0]


# A Fishbone (SMW, castle water): swims in spurts, speeding up for 48 frames (by 1/16
# px a frame every other frame, to 1 px a frame), then easing off for 48 (by 1/16 every
# 4); its tail wags (a frame every 2) as it speeds up, and now and then it blinks.
def fishbone_path(x0, d, lift, seconds):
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
        steps = fishbone_path(x0, d, lift, 30)
        end = (
            next((n for n, (x, _) in enumerate(steps) if not -w - 1 < x < W + 1), len(steps) - 1)
            / 60
        )

        def path(t):
            x, f = steps[min(int(t * 60), len(steps) - 1)]
            return x, lift, f

        return (
            (path, end, d)
            if _check(path, frames["walk"][0].h, hx, t_max=end, clear=1, w=w)
            else None
        )

    @classmethod
    def sync_rank(cls, behavior):
        return None

    @property
    def frame(self):
        if self.state == "path" and self.path_frame is not None and self.path_frame >= 2:
            return self.frames["blink"][self.path_frame - 2]
        return super().frame


# The Fishin' Boo (SMW): it chases Mario, speeding up toward him by 1/16 px a frame per
# frame, to 2 px a frame, so it overshoots and swings back and forth over him. Only its
# flame shows here, on its line (the Boo, 71 px above it, is off the top): it comes in,
# swings over him a while (he ducks), and is reeled up out of sight (the panel's).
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
            if _check(path, h, hero.x, t_max=end, clear=1, w=w, hh=hero.low)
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


# Net Koopas (SMW, Iggy's and Ludwig's Castles): they climb across the fence, at 1/2 px
# a frame (a red one; a green one at 1). In front of it they face away, and climb by
# over his head (he ducks: only their legs show, the panel being so low); behind it
# they face out, and climb by lower down, behind him, the mesh drawn over them. Where
# a fence stops short, it climbs off its end and swings round it side-on (its
# climb_turn frame) to the other side, then climbs back, at any height on the mesh.
class Climber(Passer):
    """A net Koopa climbing across the fence, in front (facing away: over his head,
    he ducks) or behind it (facing out, behind him), only on a fence in the scene.
    The game turns it round once the middle of its body (its side check, 16 px down
    its 32) would leave the mesh, so it hangs at most half below the fence's edge:
    where that edge is over his head (Ludwig's), it comes down that far, short of
    him ducked, and he ducks whichever side it's on. Where the fence stops short of
    the far side, it climbs off its end, swings round it to the fence's other side
    and climbs back out."""

    BEHAVIORS = ("climb",)
    FRAMES = (
        Frames("behind", "climbing on the far side of the fence, facing out", need=True, many=True),
        Frames("climb_turn", "turning round on the fence, its arms back to it", many=False),
    )
    SETTINGS = (
        Setting(
            "speed", slowed(30), "px/s", "climbing across (SMW's green one: 60 px/s in the game)"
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
        return scene.stage.net() is not None

    def start(self):
        super().start()
        self.start_behind, self.turn_at, self.overhead = False, None, False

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
        return self.behind and self.path_frame != 2  # (round the end it's clear of the mesh)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        behind = random.random() < 0.5
        e = super().arrive(scene, kind, frames, faces_left, "climb_behind" if behind else behavior)
        if e is not None:
            e.start_behind, e.turn_at = behind, getattr(e.path, "turn_at", None)
            e.overhead = cls._overhead_fence(scene)
        return e

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero = scene.hero
        h, w = frames["walk"][0].h, frames["walk"][0].w
        speed = cls.set(frames, scene, "speed")
        net = scene.stage.net()
        if net is None:
            return None
        left, right, lift = net
        if cls._overhead_fence(scene):  # half below its edge, short of him ducked
            lift = max(hero.low + 2, lift - h // 2)
        if left <= 0 and right >= W - 1:  # a fence right across
            if behavior == "climb_behind":  # its feet on the bottom of the mesh (or under it)
                d = random.choice((1, -1))
                x0 = -float(w) if d > 0 else float(W)
                return (lambda t: (x0 + d * speed * t, float(lift))), (W + w) / speed, d
            return plan_overhead(hero.x, h, w, max(hero.low, lift - 2), speed, high=False)
        # a fence from one side only: in from that side, to its end and back
        d = 1 if left <= 0 else -1
        x0 = -float(w) if d > 0 else float(W)
        turn_x = float(right + 1) if d > 0 else float(left - w)  # just off its end
        reach = abs(turn_x - x0)
        # he's below where it goes: the fence, and its whole width past the end, round which it swings
        lo, hi = (left, right + 1 + w) if d > 0 else (left - w, right + 1)
        under = edge_gap(hero.x, lo, hi - lo) < 4
        # any height on the mesh, from its bottom row up to where only its legs and shell show
        y = float(random.randint(lift, max(lift, GROUND_Y - cls.set(frames, scene, "shows"))))
        y = max(float(hero.low + 2), y) if under else y
        arrive = reach / speed
        hold = cls.set(frames, scene, "turn") / 60 if "climb_turn" in frames else 0.0

        def path(t):
            if t < arrive:
                return x0 + d * speed * t, y, None, d
            if t < arrive + hold:  # side-on, round the fence's end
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
            return self.frames["climb_turn"]  # (its arms back to the fence it came along)
        if self.behind:
            seq = self.frames["behind"]
            return seq[int(self.anim / self.step_time) % len(seq)]
        return super().frame


class Hopper(Passer):
    """A Paratroopa bouncing clean over the hero standing, wherever he is: he just looks
    up as it goes over."""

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
        d = hop_side(hx)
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
        """As any passer; but where its bounces would come down over a drop whichever way
        it went, he steps over first to the nearest spot they don't."""
        hero = scene.hero
        if (
            hero.state == "idle"
            and scene.stage.ground != (-math.inf, math.inf)
            and cls.plan(scene, frames, behavior) is None
        ):
            spots = [
                x
                for x in range(int(hero.lo), int(hero.hi) + 1, 2)
                if cls.plan(scene, frames, behavior, float(x))
            ]
            if spots:
                scene.director.step_aside(kind, float(min(spots, key=lambda x: abs(x - hero.x))))
                return None
        return super().arrive(scene, kind, frames, faces_left, behavior)


class Boo(Passer):
    """A Boo creeping up behind the hero: he turns round only once it's there, and it
    hides its face."""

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
        # it glides: one chasing face all the way in (no walk cycle), its "hide" face once he looks
        if self.state == "path" and self.path_frame == 1 and "hide" in self.frames:
            return self.frames["hide"]
        if self.state == "path":
            return self.frames["walk"][0]
        return super().frame

    @classmethod
    def plan(cls, scene, frames, behavior):
        hero, s = scene.hero, (lambda key: cls.set(frames, scene, key))
        plan = plan_boo(hero.x, hero.dir, s("speed"), s("gap"), s("freeze"))
        if plan is None:  # his back's to a wall: turn round first
            hero.face(-hero.dir, skid=False)
            plan = plan_boo(hero.x, hero.dir, s("speed"), s("gap"), s("freeze"))
        return plan

    @classmethod
    def sync_rank(cls, behavior):
        return 6  # (a ghost house: nothing else to time)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """One creeping up behind him to be there, hiding its face as he turns, right on
        the minute: it drops the time as it does."""
        hero, speed, gap = (
            scene.hero,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "gap"),
        )
        if hero.state != "idle":
            return None

        def creep(facing):  # seconds to get in behind him, facing that way
            behind = -facing
            x0 = -16.0 if behind < 0 else float(W)
            dist = abs(hero.x + behind * (16 + gap) - x0)
            return dist / speed if dist >= 12 else None

        t = creep(hero.dir)
        if t is None:
            t = creep(-hero.dir)  # (plan turns him round first)
        if t is None or left > t:
            return None
        plan = cls.plan(scene, frames, behavior)
        if plan is None:
            return SKIP
        path, seconds, d = plan
        e = cls(kind, frames, faces_left, 0, d, behavior, tune=scene.tune)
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
            # the sheet has a row going up-left and one going down-left
            walk = self.frames["walk"]
            frame = self.frames["down"][walk.index(frame) if frame in walk else 0]
        return frame


# A bubble with a Cheep-Cheep in it (SMW): it floats in and pops when it touches
# the hero (or after its timer runs out: 255 counts, one every 2 frames, flashing for
# the last 96). The fish drops out and flops about on the ground (each time it lands it
# hops again, a random way, and now and then flips over), till he kicks it away.
# 3.5-17.5 px/s across, a hop
FLOP_SPEEDS = [slowed(abs(v) * 60 / 16) for v in (0x08, 0x10, 0x04, 0x14)]
FLOP_HOPS = [game_rise(v, 3) for v in (0x20, 0x18, 0x30, 0x28)]  # 11, 6, 24, 17 px up
KICKED_UP = game_rise(0x20, 3)  # 11 px: kicked, it's knocked up and away, upside down


class Bubble(Passer):
    """A bubble floating in (SMW) with a Cheep-Cheep in it: it pops when it touches the
    hero, and the fish drops out and flops about till he kicks it away."""

    BEHAVIORS = ("bubble",)
    FRAMES = (
        Frames("flop", "the fish out of its bubble, flopping on the floor", need=True, many=True),
    )
    WATCHED = ("drop",)  # (the fish dropping out)
    ducked_under = False  # (he lets it come to him)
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
        return plan_bubble(
            scene.hero.x,
            frames["walk"][0].w,
            cls.set(frames, scene, "speed"),
            cls.set(frames, scene, "bob"),
            cls.set(frames, scene, "life") / 60,
            scene.stage.ground,
        )

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        e = super().arrive(scene, kind, frames, faces_left, behavior)
        if e is not None and WIDER:  # (not out over a drop, where he can't get to it)
            x0, x1 = scene.stage.ground
            e.flops_in = (max(0.0, x0), min(W, x1) - 16.0)
        return e

    def start(self):
        super().start()
        self.flop_t, self.hop_vx, self.upside_down = 0.0, 0.0, False
        self.flops_in = (0.0, W - 16.0)  # how far across the fish gets

    def response(self, hero):
        if self.state == "shell" and self.flop_t < self.setting("watch"):
            return "watch_it"  # it flops about a while first
        return super().response(hero)

    def _touching_hero(self):
        """Its bubble against the hero (as tall as he stands)."""
        if self.hero_x is None:
            return False
        f = self.frames["walk"][0]
        return _touches(self.x, self.lift - self.hero_lift, f.h, self.hero_x, 0, f.w, self.hero_h)

    def _pop(self):
        """The bubble pops: the fish drops out."""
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
                self.lift, self.state, self.vy = 0.0, "shell", 0.0  # on the ground, flopping
        elif self.state == "shell":
            self.flop_t += dt
            if self.lift <= 0 and self.vy <= 0:
                self._hop()
            self.x += self.hop_vx * dt
            lo, hi = self.flops_in
            if not lo <= self.x <= hi:  # (off a wall it turns back, as in the game)
                self.x, self.hop_vx = min(max(self.x, lo), hi), -self.hop_vx
            self.vy = self.fall(self.vy, dt)
            self.lift = max(self.lift + self.vy * dt, 0.0)

    def _hop(self):
        """Landed: up again, a random way (never into him), now and then flipping over."""
        self.vy = launch(fit_height(random.choice(FLOP_HOPS), 16), self.gravity)
        vx = random.choice(FLOP_SPEEDS) * random.choice((-1, 1))
        if self.hero_x is not None:
            land = self.x + vx * self.hop_time(self.vy**2 / (2 * self.gravity))
            if abs(land - self.hero_x) < 18 or (land - self.hero_x) * (self.x - self.hero_x) < 0:
                vx = -vx  # (that'd take it into him: the other way)
        self.hop_vx = vx
        if random.random() < 0.5:
            self.upside_down = not self.upside_down
        if random.random() < 0.5:
            self.dir = 1 if vx > 0 else -1

    def _body_dx(self, frame):
        # Out of its bubble, x is the fish's own (_pop moved it to the bubble's middle)
        return 0 if self.flop else super()._body_dx(frame)

    def kick_reach(self, hero):
        # The flopping fish: only once it's really against him (their art touching), as
        # in the game, where it's kicked by running into it; not from a step off, or
        # while it's hopping over his head.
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
        if hero.dir < 0:  # (his art faces right)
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
            return None  # (flashing before it pops by itself)
        if self.state == "shell" and self.upside_down:
            return ImageOps.flip(im)
        return im


class Leaper(Enemy):
    """A Cheep-Cheep leaping straight up from below the panel into the soles of the
    hero's feet (at the game's leap out of the water, under gravity; straight up and
    under him is the panel's); it flips over and drops away."""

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
        if scene.hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        return cls(
            kind,
            frames,
            faces_left,
            scene.hero.x,
            random.choice((-1, 1)),
            behavior,
            tune=scene.tune,
        )

    @classmethod
    def sync_rank(cls, behavior):
        return 3

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # Send it a little early, from further below, so it still reaches his
        # feet right on the minute: it covers (H - GROUND_Y) px on screen.
        if left > 0.5 or scene.hero.state != "idle":
            return None
        e = cls(
            kind, frames, faces_left, scene.hero.x, random.choice((-1, 1)), "leap", tune=scene.tune
        )
        e.t = e.reach_time(H - GROUND_Y) - left  # negative: still out of sight
        return e

    def reach_time(self, rise):
        """Seconds into its leap until it has come up `rise` px."""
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
            return self.t > 2  # (it always meets the hero's feet well before this)
        return super().gone
