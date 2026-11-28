"""The base enemy: everything most enemies share.

An enemy walks on from a side (or is put somewhere by its class's own entrance),
moves each frame (`update`), is drawn (`draw`), and is dealt with: stomped
(`stomp`), spin-jumped into a puff (`poof`), kicked (`kick`) or run into with
the star (`star_hit`). `gone` says when the scene can let it go.

What a plain walker does is here, along with what several kinds share: a Koopa's
shell and the Koopa that slides out of it, a Galoomba flipped on its back, a
Rex squashed small, falling away, a puff of smoke, and following a planned path.
Anything one kind does on its own lives in that kind's class, which overrides the
hooks below:

    start()          its first state, as it comes in
    act(dt)          its own doings each frame (before thrown things move)
    _draw_behind()   what it draws before its body (thrown things, bits flying)
    _body_frame()    the frame for its body, if not `frame`
    _flipped()       whether its body is mirrored
    _shown(im)       what of its body shows (coming up out of the floor)
    _draw_front()    what it draws over its body
"""
import random

from PIL import ImageOps

from ...scene import GROUND_Y, H, W
from ..common import KICK_GAP, arc, fit_height, frames, game_rise, launch, slowed
from ..games import tuning

# Things thrown over the hero's head (a Dry Bones' bone, Magikoopa's magic, a
# Chuck's baseballs) fly level, SHOT_LIFT px up: clear of him ducked, not standing,
# so he ducks as they pass.
SHOT_LIFT = 16
SHOT_FRAME = frames(16 / 3)  # a spinning shot, per step (SMW: a bone's counter goes 1.5 a frame, a step every 8)
AIM_HOLD = 0.5        # s a thrower holds its aim
THROW_HOLD = 0.3      # s it holds the throwing pose
# A Koopa out of its shell (SMW)
# It slides out of its shell, slowing to a stop (SMW: out at 4 px a frame, slowing by
# 2/16 px a frame each frame: 32 frames; on ice by 1/16, so twice as long)
NAKED_SLIDE = 32 / 60  # s
NAKED_SLIDE_SPEED = slowed(240)  # 56: at first, out from under the hero
NAKED_DAZE = 1.4      # s it then sits dazed (SMW: 127 frames; a blue one only 32)
CATCH_HOLD = 0.5      # s a blue shell-less Koopa holds a shell it's caught under its foot (SMW: 32 frames)
KICK_BACK = 0.35      # s it shows its kick as it sends the shell back
NAKED_HOP = game_rise(0x20, 3)  # 10.7 px: its hop as it comes round, and into its shell (SMW: 2 px a frame up)
NAKED_BACK = 0.7      # how often it walks back to its shell (else off)
BOOM_FRAME = frames(2)  # a Bob-omb's explosion, per frame (SMW: its stars move every 2 frames)
BOOM_TIME = frames(64)  # ...and how long it goes on
# A Rex (SMW) takes two stomps: the first squashes it (SHRINK_TIME in between)
# into a small Rex that walks on faster; the second flattens it.
SHRINK_TIME = 0.25
SMALL_SPEED = 2.0     # times ENEMY_SPEED, for a squashed Rex (SMW: 60 px/s against 30)
PUFF_FRAME = frames(8)  # the puff of smoke a spin jump leaves, per frame (SMW: 8)
# Walking and the like (SMW: most step every 8 frames; theme "anim" for others)
WALK_FRAME = 8        # game frames per step
SMALL_FRAME = frames(4)    # a squashed Rex's quicker steps
SHELL_FRAME = frames(4)    # a kicked shell spinning
NAKED_FRAME = frames(8)    # a Koopa out of its shell

SKIP = "skip"        # arrive_on_time: it can't be timed to the minute here


def spots_a_way_off(hx, w, lo, hi):
    """Where something w wide can come up lo..hi px from the hero (either side, all of
    it in view), every 2 px."""
    spots = []
    for d in (-1, 1):
        for gap in range(lo, hi + 1, 2):
            x = hx + 16 + gap if d > 0 else hx - gap - w
            if 0 <= x <= W - w:
                spots.append(float(x))
    return spots


def arrive_a_way_off(cls, scene, kind, frames, faces_left, behaviour, gap):
    """One appearing gap (lo, hi) px from the hero, facing him (a Monty Mole coming up
    out of the ground, a Swooper hanging at the top); with no room for it either side,
    he steps over to one first."""
    hero = scene.hero
    if hero.state != "idle":
        scene.hold(kind)
        return None
    hx, w = hero.x, frames["walk"][0].w
    spots = spots_a_way_off(hx, w, *gap)
    if not spots:
        scene.step_aside(kind, W - 16 if hx + 8 > W / 2 else 0)
        return None
    scene.pending = None
    x = random.choice(spots)
    return cls(kind, frames, faces_left, x, 1 if hx > x else -1, behaviour, tune=scene.tune)


class Enemy:
    """What every enemy shares (and the 1-up and the star). Its subclasses are the kinds."""
    WATCHED = ()          # its states the hero stands and watches (hopping anything it throws along the ground)
    rolls_on = False      # stomped, it rolls on under him (a Grinder: he bounces off high)
    hops_over = False     # it bounces clean over him (a Paratroopa): he doesn't duck or turn, just looks up
    star_hits = True      # with the star, he runs into it
    wrench_speed = 0.0    # px/s of what it throws along the ground for him to hop (wrench_box)

    def __init__(self, kind, frames, faces_left, x, direction, behaviour="walk", tune=None):
        self.kind, self.frames, self.faces_left = kind, frames, faces_left
        self.tune = tune or tuning("SMW")      # its game's tuning (games.py)
        self.x, self.dir = float(x), direction
        self.state, self.timer, self.anim = "walk", 0.0, 0.0
        self.height = frames["walk"][0].h
        self.walked = 0.0
        self.depth = random.uniform(20, 48)   # how far it comes in before the hero goes for it
        self.lift = 0.0                       # bottom edge, px above the ground line
        self.sync_at = None        # the minute change this one is timed to, if it is
        self.late = False          # ...and it's not where it should be by now (the scene says)
        self.popped = False
        self.hit = False                      # stomped at least once (a Rex takes two)
        self.clock_after = False              # pop the clock once its puff of smoke clears
        self.lift0 = -(H - GROUND_Y) - self.height            # just below the panel
        self.flips = False                                    # stomped fish flip over as they fall
        self.upside = False                                   # a stomped Galoomba, on its back
        self.small = False                                    # a Rex stomped once: squashed, faster
        self.kind_behaviour = behaviour
        self.still = False                                    # a walker that stays put (Rocky Wrench, once up)
        self.wrench = None                                    # Rocky Wrench's thrown wrench: [x, direction, age]
        self.spec = frames.get("_spec", {})                   # the rest of its entry in the theme
        self.shots = []                                       # thrown things in flight: [x, lift, dir, age]
        self.count = 0                                        # shots thrown so far
        self.hero_h = 20                                     # how tall the hero is (the scene keeps it up to date)
        self.hero_x = None                                    # where the hero is (the scene keeps it up to date)
        self.hero_dir = 1                                     # ...and which way he faces
        self.naked = None                                     # a shell-less Koopa out of its shell
        self.reentered = False                                # ...that's been back in it once
        self.kick_plan = True                                 # ...whether the hero kicks its shell at it
        self.flop = False                                     # a Cheep-Cheep out of its bubble, flopping
        self.throw_vx = None                                  # a kicked Bob-omb: so it lands at the far end
        self.speed = None                                     # px/s, if not its state's usual
        self.path_frame = None
        self.fall_vx = 0.0                                    # px/s across as it falls away (hit by a star)
        self.wingless = None                                  # a red Paratroopa: (frames, faces_left) of it without wings
        self.hover = None                                     # ...hovering: [where it stops, height, time there]
        self.water = False                                    # in water (the scene keeps it up to date)
        self.slippery = False                                 # on ice (the scene keeps it up to date)
        self.always_kick = False                              # ...once it's lost its wings: shell kicked at it
        self.start()

    def start(self):
        """Its first state (once the shared attributes are set)."""

    # --- coming in -------------------------------------------------------------
    # The scene picks a kind from the level's mix, then asks its class to bring one
    # in (`arrive`); before a minute change it asks the class of the kind it picked
    # to bring one in timed to land on the minute (`arrive_on_time`).

    @classmethod
    def available(cls, scene):
        """Whether one can come in this scene at all (a Grinder needs its line in view)."""
        return True

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """One coming in now: on from either side, but not right on top of the hero.
        Returns it, or None if it isn't coming yet (the class has told the scene why:
        `scene.hold`, `scene.step_aside`, `scene.try_later`)."""
        hero = scene.hero
        left = random.random() < 0.5
        if left and hero.x < 20:
            left = False
        elif not left and hero.x > W - 36:
            left = True
        x, d = (-16, 1) if left else (W, -1)
        return cls(kind, frames, faces_left, x, d, behaviour, tune=scene.tune)

    @classmethod
    def sync_rank(cls, behaviour):
        """Whether it can be timed to land on the minute, and how much the scene would
        rather send it (0 first); None if it can't."""
        return None

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        """One coming in timed for the hero to land on it `left` s from now: it, None
        if it's too soon to send it (ask again next frame), or SKIP if it can't be
        timed here (the clock catches up late instead)."""
        return SKIP

    def follow(self, path, seconds):
        """Pass by along a planned path (x, lift) = path(t) for `seconds`."""
        self.state, self.t, self.path, self.path_end = "path", 0.0, path, seconds
        self.x, self.lift = path(0.0)[:2]

    @property
    def gravity(self):
        """px/s/s down (a third as much in water, as in the game)."""
        return self.tune.WATER_GRAVITY if self.water else self.tune.GRAVITY

    def fall(self, vy, dt):
        """vy after dt s more of falling (never faster than the game lets things fall)."""
        cap = self.tune.WATER_FALL_CAP if self.water else self.tune.FALL_CAP
        return max(vy - self.gravity * dt, -cap)

    @property
    def pace(self):
        """What its speeds across are multiplied by: 3/4 in water (SMW: anything in
        water that moves under gravity, so a walker or a shell, not a Bullet Bill)."""
        return self.tune.WATER_PACE if self.water else 1.0

    @property
    def v(self):
        if self.still:
            return 0.0
        if self.small and self.state == "walk":
            return self.tune.ENEMY_SPEED * SMALL_SPEED * self.pace * self.dir
        if self.state == "fly" and self.speed:
            return self.speed * self.dir
        if self.state == "walk" and self.speed:
            return self.speed * self.pace * self.dir
        if self.state == "fly":
            return self.tune.BULLET_SPEED * self.dir
        return {"walk": self.tune.ENEMY_SPEED, "rebuilt": self.tune.ENEMY_SPEED, "slide": self.tune.SHELL_SPEED,
                "item": self.tune.ITEM_SPEED}.get(self.state, 0.0) * self.pace * self.dir

    @property
    def step_time(self):
        """Seconds per step of its walk (or its flying, swimming...)."""
        return frames(self.spec.get("anim", WALK_FRAME))

    @property
    def top_y(self):
        return GROUND_Y - self.lift - self.frame.h

    @property
    def on_screen(self):
        """At least 4 px of it in view."""
        return 4 - self.frame.w < self.x < W - 4

    @property
    def noticed(self):
        """Whether the hero has seen it (and turns to it) as it passes by."""
        return True

    def response(self, hero):
        """What the hero does about it now: the name of one of his ways of dealing with
        things (Hero._<name>), or None for nothing (he wanders, waits or heads off)."""
        if self.state == "slide":                  # a shell kicked back at him (by a blue Koopa)
            return "stop_shell" if (self.x + 8 - (hero.x + 8)) * self.dir < 0 else None
        if self.state == "fly":
            return "time_jump"
        if self.state in self.WATCHED:
            return "watch_it"
        if self.state == "path":
            return "watch_pass"
        if self.state == "walk" and self.on_screen:
            return "go_for"
        if self.state == "shell":
            return "kick_shell"
        return None

    @property
    def wrench_box(self):
        """Something it threw that he hops over (a Rocky Wrench's wrench): its left
        edge and its art's (bottom, top) above the ground; None if there's none."""
        return None

    @property
    def falling(self):
        """Things are coming down that he watches (Bowser's fireballs)."""
        return False

    def act(self, dt):
        """Its own doings each frame. A walker has none."""

    def update(self, dt):
        self.anim += dt
        self.x += self.v * dt
        if self.state in ("walk", "fly"):
            self.walked += abs(self.v) * dt
        self.act(dt)
        for sh in self.shots:
            sh[0] += sh[2] * self.spec["shot"]["speed"] * dt
            sh[3] += dt
        self.shots = [sh for sh in self.shots if -12 < sh[0] < W + 12]
        if self.naked:
            self._update_naked(dt)
        if self.state == "boom":
            self.timer += dt
        if self.state == "squished":
            self.timer -= dt
        if self.state == "fall":
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            self.x += self.fall_vx * dt
        if self.state == "thrown":                  # a kicked Galoomba, arcing away
            self.x += (self.throw_vx if self.throw_vx is not None else self.dir * self.tune.THROW_SPEED) * dt
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            if self.spec.get("explodes") and self.lift <= 0 and self.vy < 0:
                self.state, self.timer, self.lift = "boom", 0.0, -28.0    # a Bob-omb lands, and goes off
        if self.state == "puff":
            self.timer += dt
        if self.state == "shrink":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "walk"                 # on again, small and quicker
        if self.state == "path":
            self.t += dt
            p = self.path(self.t)
            self.x, self.lift = p[:2]
            self.path_frame = p[2] if len(p) > 2 else None
            if len(p) > 3:
                self.dir = p[3]                     # it turns round on the way

    def _throw(self):
        """Let fly one shot from its hand, towards the hero."""
        w = self.frames["walk"][0].w
        hand = self.x + (w if self.dir > 0 else 0)
        self.shots.append([hand, self.spec["shot"].get("lift", SHOT_LIFT), self.dir, 0.0])
        self.count += 1

    def _face_hero(self):
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1

    def _update_naked(self, dt):
        """A Koopa knocked out of its shell: slides out (behind the hero), then walks back and
        hops in (it's a whole Koopa again) or walks off; a kicked shell knocks it out."""
        n = self.naked
        n["t"] += dt
        speed = (self.speed or self.tune.ENEMY_SPEED) * self.pace
        if n["state"] == "slide":
            f = min(n["t"] / (NAKED_SLIDE * (2 if self.slippery else 1)), 1.0)
            n["x"] += n["dir"] * NAKED_SLIDE_SPEED * (1 - f) * dt
            # (it stops short of the edge, in view; never pulled back past where it started)
            if n["dir"] > 0:
                n["x"] = min(n["x"], max(W - 12.0, n.setdefault("x0", self.x)))
            else:
                n["x"] = max(n["x"], min(-4.0, n.setdefault("x0", self.x)))
            if f >= 1:
                n["state"], n["t"] = "dazed", 0.0
        elif n["state"] == "dazed":
            if n["t"] >= NAKED_DAZE * self.spec.get("daze", 1):     # a blue one comes to quicker
                n["state"] = "back" if not self.reentered and random.random() < NAKED_BACK else "away"
                n["t"], n["hop"] = 0.0, self.spec.get("daze", 1) == 1   # it hops as it comes round (not a blue one)
                if n["state"] == "back" and self.state == "shell":
                    n["dir"] = 1 if self.x > n["x"] else -1
        elif n["state"] == "back":
            if self.state == "shell":
                n["dir"] = 1 if self.x > n["x"] else -1
                if abs(n["x"] - self.x) < 10:
                    n["state"], n["t"], n["from"] = "hop_in", 0.0, n["x"]   # it jumps into its shell
                else:
                    n["x"] += n["dir"] * speed * dt
            else:
                n["x"] += n["dir"] * speed * dt
        elif n["state"] == "hop_in":
            f = min(n["t"] / self.tune.jump_time(NAKED_HOP), 1.0)
            n["x"] = n["from"] + (self.x - n["from"]) * f
            n["lift"] = NAKED_HOP * arc(f)
            if f >= 1:
                # in it, and off it goes again as a whole Koopa, facing him (as in the game)
                toward = n["dir"] if self.hero_x is None else (1 if self.hero_x > self.x else -1)
                self.state, self.dir, self.naked, self.reentered = "walk", toward, None, True
                return
        elif n["state"] == "away":
            n["x"] += n["dir"] * speed * dt
        if n["state"] in ("back", "away") and n.get("hop"):
            f = n["t"] / self.tune.jump_time(NAKED_HOP)
            n["lift"] = NAKED_HOP * arc(f)
            if f >= 1:
                n["hop"], n["lift"] = False, 0.0
        elif n["state"] == "dead":
            n["x"] += n["dir"] * self.tune.KNOCK_SPEED * dt
            n["vy"] = self.fall(n["vy"], dt)
            n["lift"] += n["vy"] * dt
            if n["lift"] < -(H - GROUND_Y) - 16:
                self.naked = None
                return
        if (self.spec.get("catches") and self.state == "slide" and not n.get("caught")
                and n["state"] in ("dazed", "back", "away") and (n["x"] - self.x) * self.dir > 0
                and abs(n["x"] - self.x) < 18):
            # A blue one stops the shell coming at it under its foot, then kicks it back
            n["state"], n["t"], n["caught"], n["lift"], n["hop"] = "catch", 0.0, True, 0.0, False
            n["dir"] = -self.dir
            self.state, self.x = "shell", n["x"] - self.dir * 14
            return
        if n["state"] == "catch" and n["t"] >= CATCH_HOLD:
            n["state"], n["t"] = "kick", 0.0
            self.state, self.dir = "slide", n["dir"]       # back the way it came, at him
        elif n["state"] == "kick" and n["t"] >= KICK_BACK:
            n["state"], n["t"], n["dir"] = "away", 0.0, -n["dir"]   # and off it goes the other way
        if self.state == "slide" and n["state"] not in ("dead", "catch", "kick") and abs(n["x"] - self.x) < 14:
            # knocked out by its own shell: flipped over, up and off the bottom, carried along the shell's way
            n["state"], n["vy"], n["lift"], n["dir"] = "dead", launch(fit_height(self.tune.KNOCK_RISE, self.height), self.gravity), 0.0, self.dir
        if n["state"] in ("away", "back") and not -18 < n["x"] < W + 2:
            self.naked = None

    @property
    def gone(self):
        if self.shots or self.naked:
            return False
        if self.state == "boom":
            return self.timer >= BOOM_TIME
        if self.state in ("drop", "appear", "aim", "windup", "throw"):
            return False
        if self.state == "squished":
            return self.timer <= 0
        if self.state == "fall":
            return self.lift < self.lift0 - 1
        if self.state == "thrown":
            return self.lift < self.lift0 - 1 or self.x < -17 or self.x > W + 1
        if self.state == "puff":
            return self.timer >= PUFF_FRAME * len(self.frames["puff"])
        if self.state == "path":
            return self.t >= self.path_end
        if self.state == "fly":                       # gone once past the far side
            return self.x > W + 1 if self.dir > 0 else self.x < -self.frame.w - 1
        return self.x < -self.frame.w - 1 or self.x > W + 1

    def stomp(self):
        if self.spec.get("stomped") == "fall":
            # knocked out: over and down off the bottom (SMW: a Monty Mole, a Swooper; it just drops)
            self.state, self.vy, self.flips, self.still, self.speed = "fall", 0.0, True, False, None
            return
        if self.spec.get("spiky"):
            return                                   # it walks on regardless
        if "naked_walk" in self.frames and self.state == "walk":
            # out of its shell it slides, away from the hero
            away = self.hero_dir                     # on, away from him (he bounces back the way he came)
            self.state = "shell"
            self.naked = {"x": self.x, "dir": away, "state": "slide", "t": 0.0, "lift": 0.0, "vy": 0.0}
            self.kick_plan = self.always_kick or random.random() < 0.5   # does the hero kick its shell at it?
            return
        if self.state in ("leap", "fly"):
            self.state, self.vy = "fall", 0.0   # drops away (a fish flips over first)
        elif "small" in self.frames and not self.small:
            # a Rex: squashed down to its small self, which walks on
            self.state, self.timer, self.small = "shrink", SHRINK_TIME, True
            self.height = self.frames["small"][0].h
        elif "flipped" in self.frames:
            self.state, self.upside = "shell", True          # on its back, to be kicked like a shell
        elif "shell" in self.frames:
            self.state = "shell"
        else:
            self.state, self.timer = "squished", self.tune.SQUISH_TIME

    def stomped_by(self, hero):
        """Landed on by the hero: what it does (a stomp, or a spin jump's puff of smoke)
        and where he bounces to. Returns when the clock comes out of it: "now",
        "after" (once its smoke clears), or "walks_off" (now, and it walks on, done
        with: a Spiny)."""
        if self.spec.get("spiky"):
            hero.away = hero._behind(self)          # off its back and down behind it
            return "walks_off"
        if hero.spin and "puff" in self.frames:
            hero.spin_drop = True
            self.poof()
            return "now" if self.sync_at else "after"   # (timed to the minute: right on it)
        self.stomp()
        hero.rebound = self.state == "shrink"      # a Rex: down again on its small self
        n = self.naked
        if n and n["state"] == "slide":
            # Out of its shell it slides on, away from him; he bounces back the way he
            # came, down just beside the shell (he steps back if the Koopa comes back to it).
            side = 1 if hero.ground_x > self.x else -1
            n["dir"] = -side
            hero.away = self.x + 16 + KICK_GAP if side > 0 else self.x - 16 - KICK_GAP
        elif self.state == "shell" and hero.away is None:
            # A Buzzy Beetle's shell, a flipped Galoomba: the game bounces him off at
            # 3 px a frame, as off anything; down just beside it, the side he came from.
            side = 1 if hero.ground_x > self.x else -1
            hero.away = self.x + self.frame.w + KICK_GAP if side > 0 else self.x - 16 - KICK_GAP
        elif self.state == "fall" and hero.away is None:
            hero.away = hero.x                      # knocked away: the same bounce, straight up and down
        return "now"

    def star_hit(self, direction):
        """Run into by the hero with the star: flipped over, up and away off the bottom."""
        self.star_shell = self.state == "shell" and "shell" in self.frames   # (an empty shell falls as one)
        self.state, self.vy, self.flips, self.still = "fall", launch(fit_height(self.tune.KNOCK_RISE, self.height, self.lift), self.gravity), True, False
        self.fall_vx, self.naked, self.small = direction * self.tune.KNOCK_SPEED, None, False

    def poof(self):
        """Spin-jumped on: gone in a puff of smoke."""
        self.state, self.timer = "puff", 0.0

    def kicked_by(self, hero):
        """Kicked by the hero: at the Koopa that came out of it if that's about, else
        away from him."""
        if self.naked and self.naked["state"] != "dead":
            self.kick(1 if self.naked["x"] > self.x else -1)
        else:
            self.kick(1 if self.x > hero.x else -1)

    def kick(self, direction):
        if self.upside or self.flop:
            self.state, self.dir, self.vy = "thrown", direction, launch(self.tune.THROW_RISE, self.gravity)
            if self.spec.get("explodes"):
                # so it comes down at the far end of the panel, well away from him
                land = W - 8 if direction > 0 else -8
                self.throw_vx = direction * max(abs(land - self.x), 20) / (2 * self.vy / self.gravity)
        else:
            self.state, self.dir = "slide", direction

    @property
    def frame(self):
        if self.state == "boom":
            boom = self.frames["boom"]
            return boom[int(self.timer / BOOM_FRAME) % len(boom)]
        if self.state == "fall" and getattr(self, "star_shell", False):
            return self.frames["shell"]
        if self.state == "slide" and "spin" in self.frames:
            spin = self.frames["spin"]
            return spin[int(self.anim / SHELL_FRAME) % len(spin)]
        if self.state == "squished":
            return self.frames["squished"]
        if self.state == "puff":
            puff = self.frames["puff"]
            return puff[min(int(self.timer / PUFF_FRAME), len(puff) - 1)]
        if self.state == "shrink":
            return self.frames["shrink"]
        if self.small:
            small = self.frames["small"]
            return small[int(self.anim / SMALL_FRAME) % len(small)]
        if self.upside:                             # still trying to walk, feet in the air
            flipped = self.frames["flipped"]
            return flipped[int(self.anim / self.step_time) % len(flipped)]
        if self.state in ("shell", "slide"):
            return self.frames["shell"]
        walk = self.frames["walk"]
        if self.path_frame is not None:
            return walk[self.path_frame % len(walk)]
        return walk[int(self.anim / self.step_time) % len(walk)]

    def _draw_path_extras(self, img, light):
        """Along a planned path: the ones following it, Z's, a trail of bubbles."""
        if self.state == "path" and self.spec.get("followers"):
            # the ones behind it, along the same path
            for k in range(1, self.spec["followers"] + 1):
                x, lift = self.path(self.t - k * self.spec["lag"])[:2]
                walk = self.frames["walk"]
                f = walk[int((self.anim + k * 0.3) / self.step_time) % len(walk)]
                im = f.get((self.dir > 0) if self.faces_left else (self.dir < 0), light)
                img.paste(im, (int(x), round(GROUND_Y - lift - f.h)), im)
        if self.state == "path" and "zs" in self.frames and self.path_frame in (0, 1):
            # a Rip Van Fish asleep: its Z's, one after another, drifting up
            zs = self.frames["zs"]
            ph = (self.t / frames(32)) % len(zs)     # (SMW: each size for 32 frames)
            z = zs[int(ph)]
            zx = self.x + (self.frame.w - 6 if self.dir > 0 else -2) + (ph % 1) * 2 * self.dir   # over its head
            img.paste(z.get(False, light), (int(zx), round(self.top_y - z.h - 1 - (ph % 1) * 3)), z.get(False, light))
        if self.state == "path" and "trail" in self.frames:
            # bubbles streaming from its tail
            trail = self.frames["trail"]
            for k in range(2):
                t = trail[(int(self.anim / frames(4)) + k) % len(trail)]   # (SMW: 4 frames a puff)
                tx = self.x + (self.frames["walk"][0].w + k * t.w if self.dir < 0 else -(k + 1) * t.w)
                im = t.get(self.dir > 0, light)
                img.paste(im, (int(tx), round(self.top_y + (self.frame.h - t.h) / 2)), im)

    def _draw_behind(self, img, light):
        """What it draws before its body (and before its thrown things)."""

    def _body_frame(self):
        return self.frame

    def _flipped(self):
        return (self.dir > 0) if self.faces_left else (self.dir < 0)

    def _shown(self, im):
        """What of its body shows: all of it."""
        return im

    def _draw_front(self, img, light):
        """What it draws over its body."""

    def draw(self, img, light):
        self._draw_path_extras(img, light)
        self._draw_behind(img, light)
        for sx, slift, sd, age in self.shots:
            spin = self.frames[self.spec["shot"]["frames"]]
            f = spin[int(age / SHOT_FRAME) % len(spin)]
            im = f.get(sd > 0, light)
            img.paste(im, (int(sx - f.w / 2), round(GROUND_Y - slift - f.h)), im)
        if self.naked:
            n = self.naked
            if n["state"] == "slide" and "naked_skid" in self.frames:
                seq = [self.frames["naked_skid"]]     # lying flat as it slides out
            elif n["state"] in ("catch", "kick") and "naked_kick" in self.frames:
                seq = [self.frames["naked_kick"]] if n["state"] == "kick" else self.frames["naked_walk"][:1]
            elif n["state"] in ("slide", "dazed", "dead"):
                seq = self.frames["naked_slide"]      # sitting, dazed
            else:
                seq = self.frames["naked_walk"]
            f = seq[int(n["t"] / NAKED_FRAME) % len(seq)]
            im = f.get(n["dir"] > 0 if self.faces_left else n["dir"] < 0, light)
            if n["state"] == "dead":
                im = ImageOps.flip(im)
            img.paste(im, (int(n["x"] + (16 - f.w) / 2), round(GROUND_Y - n["lift"] - f.h)), im)
        frame = self._body_frame()
        im = frame.get(self._flipped(), light)
        if self.state == "fall" and self.flips:
            im = ImageOps.flip(im)
        # wider frames (a heap of bones) stay centred under where the body was
        dx = (self.frames["walk"][0].w - frame.w) // 2
        im = self._shown(im)
        if im is not None:
            img.paste(im, (int(self.x) + dx, round(self.top_y)), im)
        self._draw_front(img, light)
