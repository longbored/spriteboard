"""Things that pass by along a path planned never to touch the hero (Cheep-Cheeps,
Paratroopa hops, Boos, Bloopers, Thwimps...), and the leaping Cheep-Cheep that
comes up into his feet."""
import math
import random

from ...scene import GROUND_Y, H, W
from ..common import art_height, frames
from ..planners import (
    BOO_GAP,
    hop_side, plan_arc, plan_blooper, plan_boo, plan_bubble, plan_doze, plan_flame, plan_fly,
    plan_hops, plan_overhead, plan_swim, plan_thwimp, plan_zigzag)
from .base import SKIP, Enemy
from .fliers import PARA_SPEED


class Passer(Enemy):
    """Passes by along a planned path (`follow`, from the planners), and is gone at its end.
    These all happen around the hero, so only while he's standing still."""
    BEHAVIOURS = ("arc",)
    ROOMY = False         # it needs room to one side of him (to land, settle, turn back)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        """Its path past the hero: (path, seconds, direction), or None. A Cheep-Cheep
        flying past."""
        return plan_arc(scene.hero.x, frames["walk"][0].h, scene.tune.FISH_GRAVITY, scene.tune.ARC_SPEED)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)                      # it comes once he stops
            return None
        scene.pending = None
        plan = cls.plan(scene, frames, behaviour)
        if plan is None and cls.ROOMY:
            # standing mid-panel, he steps over towards the nearer side first
            spot = 38.0 if hero.x + 8 > W / 2 else 10.0
            if abs(hero.x - spot) > 0.5:
                scene.step_aside(kind, spot)
                return None
        if plan is None:
            scene.try_later()
            return None
        path, seconds, d = plan
        e = cls(kind, frames, faces_left, 0, d, behaviour, tune=scene.tune)
        e.follow(path, seconds)
        return e


class Swimmer(Passer):
    """A Cheep-Cheep or Blurp swimming past over his head."""
    BEHAVIOURS = ("swim",)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        sp = frames["_spec"]
        return plan_swim(scene.hero.x, frames["walk"][0].h, sp.get("speed", scene.tune.SWIM_SPEED), sp.get("bob", 0))

    @classmethod
    def sync_rank(cls, behaviour):
        return 5                                   # (the seabed: nothing else to stomp)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        """A swimmer over his head on the minute: it drops the time as it passes."""
        hx = scene.hero.x
        d = random.choice((-1, 1))
        x0 = -16.0 if d > 0 else float(W)
        speed = frames["_spec"].get("speed", scene.tune.SWIM_SPEED)
        lead = abs(hx - x0) / speed
        if left > lead:
            return None
        lift = 16 + 1
        start = left

        def path(t, x0=x0 + d * speed * (lead - start), d=d):
            return x0 + d * speed * t, lift
        e = cls(kind, frames, faces_left, 0, d, behaviour, tune=scene.tune)
        e.follow(path, (W + 32) / speed)
        return e


class Dozer(Passer):
    """A Rip Van Fish: swims in, dozes on the seabed a way off, swims off."""
    BEHAVIOURS = ("doze",)
    ROOMY = True

    @classmethod
    def plan(cls, scene, frames, behaviour):
        h, w = frames["walk"][0].h, frames["walk"][0].w
        return plan_doze(scene.hero.x, h, w, art_height(scene.hero.look.stand))


class Flame(Passer):
    """One of Bowser's flames (SMB1) roaring past over his head."""
    BEHAVIOURS = ("flame",)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        return plan_flame(scene.hero.x, frames["walk"][0].h, frames["walk"][0].w, scene.tune.FLAME_SPEED)


class Blooper(Passer):
    """A Blooper pulsing in, bobbing in front of him, and away."""
    BEHAVIOURS = ("blooper",)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        return plan_blooper(scene.hero.x, frames["walk"][0].h)


class Flier(Passer):
    """A red Paratroopa flying in low, turning back short of him."""
    BEHAVIOURS = ("fly",)
    ROOMY = True

    @classmethod
    def plan(cls, scene, frames, behaviour):
        return plan_fly(scene.hero.x, frames["walk"][0].h, frames["walk"][0].w, PARA_SPEED)


class Overhead(Passer):
    """Something floating or zooming by just over his head (he ducks)."""
    BEHAVIOURS = ("overhead",)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        hero, sp = scene.hero, frames["_spec"]
        h, w = frames["walk"][0].h, frames["walk"][0].w
        trail = frames.get("trail")
        return plan_overhead(hero.x, h, w, hero.low, sp.get("speed", scene.tune.BUBBLE_SPEED),
                             sp.get("bob", 0), sp.get("followers", 0) * sp.get("lag", 0),
                             sp.get("accel", 0), 2 * trail[0].w + 2 if trail else 0, sp.get("top"))


class Thwimp(Passer):
    """A Thwimp hopping in, and mostly back out."""
    BEHAVIOURS = ("thwimp",)
    ROOMY = True

    @classmethod
    def plan(cls, scene, frames, behaviour):
        return plan_thwimp(scene.hero.x, frames["walk"][0].h, scene.hero.low)


class Hopper(Passer):
    """A Paratroopa bouncing clean over the hero standing, wherever he is: he just looks
    up as it goes over."""
    BEHAVIOURS = ("hop",)
    hops_over = True

    @classmethod
    def plan(cls, scene, frames, behaviour):
        hero = scene.hero
        d = hop_side(hero.x)
        return plan_hops(hero.x, frames["walk"][0].h, scene.tune.HOP_GRAVITY, scene.tune.HOP_BOUNCE, d, frames["walk"][0].w, art_height(hero.look.stand))


class Boo(Passer):
    """A Boo creeping up behind the hero: he turns round only once it's there, and it
    hides its face."""
    BEHAVIOURS = ("float",)

    @property
    def noticed(self):
        return self.path_frame == 1

    @classmethod
    def plan(cls, scene, frames, behaviour):
        hero = scene.hero
        plan = plan_boo(hero.x, hero.dir, scene.tune.BOO_SPEED)
        if plan is None:                       # his back's to a wall: turn round first
            hero.face(-hero.dir, skid=False)
            plan = plan_boo(hero.x, hero.dir, scene.tune.BOO_SPEED)
        return plan

    @classmethod
    def sync_rank(cls, behaviour):
        return 6                                   # (a ghost house: nothing else to time)

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        """One creeping up behind him to be there, hiding its face as he turns, right on
        the minute: it drops the time as it does."""
        hero, speed = scene.hero, scene.tune.BOO_SPEED
        if hero.state != "idle":
            return None

        def creep(facing):                     # seconds to get in behind him, facing that way
            behind = -facing
            x0 = -16.0 if behind < 0 else float(W)
            dist = abs(hero.x + behind * (16 + BOO_GAP) - x0)
            return dist / speed if dist >= 12 else None
        t = creep(hero.dir)
        if t is None:
            t = creep(-hero.dir)               # (plan turns him round first)
        if t is None or left > t:
            return None
        plan = cls.plan(scene, frames, behaviour)
        if plan is None:
            return SKIP
        path, seconds, d = plan
        e = cls(kind, frames, faces_left, 0, d, behaviour, tune=scene.tune)
        e.follow(path, seconds)
        return e


class Zigzag(Passer):
    """A Zigzag Lava Bubble (SMW): its rounded end leads, at 45 degrees."""
    BEHAVIOURS = ("zigzag",)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        return plan_zigzag(scene.hero.x, frames["walk"][0].h, scene.hero.low)

    def _body_frame(self):
        frame = self.frame
        if self.state == "path" and "down" in self.frames \
                and self.path(self.t + 0.05)[1] < self.path(self.t)[1]:
            # the sheet has a row going up-left and one going down-left
            walk = self.frames["walk"]
            frame = self.frames["down"][walk.index(frame) if frame in walk else 0]
        return frame


class Bubble(Passer):
    """A bubble floating in (SMW): it pops short of the hero and the Cheep-Cheep in it
    drops out, flopping on the ground to be kicked."""
    BEHAVIOURS = ("bubble",)
    ROOMY = True                              # (it pops short of him, on one side)
    WATCHED = ("drop",)                       # (the fish dropping out)

    @classmethod
    def plan(cls, scene, frames, behaviour):
        sp = frames["_spec"]
        return plan_bubble(scene.hero.x, frames["walk"][0].h, frames["walk"][0].w, sp.get("speed", scene.tune.BUBBLE_SPEED), sp.get("bob", 0))

    def act(self, dt):
        if self.state == "path" and self.t + dt >= self.path_end:
            # the bubble pops: the fish drops out
            w = self.frames["walk"][0].w
            self.state, self.flop, self.vy = "drop", True, 0.0
            self.x += (w - 16) / 2
            self.lift += 8
        if self.state == "drop":
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            if self.lift <= 0:
                self.lift, self.state = 0.0, "shell"     # flopping on the ground, to be kicked

    def kick(self, direction):
        self.throw(direction)                      # a flopping fish: up and away

    @property
    def frame(self):
        if self.flop and self.state != "boom":
            flop = self.frames["flop"]
            return flop[int(self.anim / frames(8)) % len(flop)]
        return super().frame


class Leaper(Enemy):
    """A Cheep-Cheep leaping straight up from below the panel into the soles of the
    hero's feet (at the game's leap out of the water, under gravity; straight up and
    under him is the panel's); it flips over and drops away."""
    BEHAVIOURS = ("leap",)

    def start(self):
        self.flips = True
        self.state, self.t = "leap", 0.0
        self.lift = self.lift0

    def response(self, hero):
        return "bump" if self.state == "leap" else super().response(hero)

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        if scene.hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        return cls(kind, frames, faces_left, scene.hero.x, random.choice((-1, 1)), behaviour, tune=scene.tune)

    @classmethod
    def sync_rank(cls, behaviour):
        return 3

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        # Send it a little early, from further below, so it still reaches his
        # feet right on the minute: it covers (H - GROUND_Y) px on screen.
        if left > 0.5 or scene.hero.state != "idle":
            return None
        e = cls(kind, frames, faces_left, scene.hero.x, random.choice((-1, 1)), "leap", tune=scene.tune)
        e.t = e.reach_time(H - GROUND_Y) - left     # negative: still out of sight
        return e

    def reach_time(self, rise):
        """Seconds into its leap until it has come up `rise` px."""
        v, g = self.tune.LEAP_SPEED, self.gravity
        return (v - math.sqrt(max(v * v - 2 * g * rise, 0.0))) / g

    def act(self, dt):
        if self.state == "leap":
            self.t += dt
            t = max(self.t, 0.0)
            self.lift = self.lift0 + self.tune.LEAP_SPEED * self.t - (self.gravity * t * t / 2 if self.t > 0 else 0.0)

    @property
    def gone(self):
        if self.state == "leap":
            return self.t > 2       # (it always meets the hero's feet well before this)
        return super().gone
