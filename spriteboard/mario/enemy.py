"""The enemies (and the 1-up and the star): what each does, how it's drawn, what a
stomp does to it."""
import math
import random

from PIL import ImageOps

from ..scene import GROUND_Y, H, W
from .common import *  # noqa: F401,F403
from .planners import plan_football


class Enemy:
    """Walks on from a side; or, with behaviour "leap", jumps up from below."""

    def __init__(self, kind, frames, faces_left, x, direction, behaviour="walk"):
        self.kind, self.frames, self.faces_left = kind, frames, faces_left
        self.x, self.dir = float(x), direction
        self.state, self.timer, self.anim = "walk", 0.0, 0.0
        self.height = frames["walk"][0].h
        self.walked = 0.0
        self.depth = random.uniform(20, 48)   # how far it comes in before the hero goes for it
        self.lift = 0.0                       # bottom edge, px above the ground line
        self.sync_at = None        # the minute change this one is timed to, if it is
        self.popped = False
        self.hit = False                      # stomped at least once (a Rex takes two)
        self.clock_after = False              # pop the clock once its puff of smoke clears
        self.lift0 = -(H - GROUND_Y) - self.height            # just below the panel
        self.flips = behaviour == "leap"                      # stomped fish flip over as they fall
        self.upside = False                                   # a stomped Galoomba, on its back
        self.small = False                                    # a Rex stomped once: squashed, faster
        self.bones = behaviour == "bones"                     # Dry Bones: falls apart, then gets up again
        self.kind_behaviour = behaviour
        self.still = False                                    # a walker that stays put (Rocky Wrench, once up)
        self.wrench = None                                    # Rocky Wrench's thrown wrench: [x, direction, age]
        if behaviour == "wrench":
            self.state, self.timer, self.lift = "rise", 0.0, -float(self.height)
        self.taunt = None                                     # Wendy's taunt, while she's up
        if behaviour == "pipe":
            self.state, self.timer, self.lift = "rise", 0.0, -float(self.height)
            self.plan = random.choice(("stomp", "wait"))      # what the hero does about her
        self.spec = frames.get("_spec", {})                   # the rest of its entry in the theme
        self.shots = []                                       # thrown things in flight: [x, lift, dir, age]
        self.balls = []                                       # a Puntin' Chuck's footballs: [age, path]
        self.hero_h = 20                                      # how tall the hero is (the scene keeps it up to date)
        self.clapping = False
        self.thrown_shot = False                              # a Dry Bones that's thrown its bone
        self.count = 0                                        # shots thrown so far
        self.hero_x = None                                    # where the hero is (the scene keeps it up to date)
        self.hero_dir = 1                                     # ...and which way he faces
        self.naked = None                                     # a shell-less Koopa out of its shell
        self.reentered = False                                # ...that's been back in it once
        self.kick_plan = True                                 # ...whether the hero kicks its shell at it
        self.flop = False                                     # a Cheep-Cheep out of its bubble, flopping
        self.throw_vx = None                                  # a kicked Bob-omb: so it lands at the far end
        self.speed = None                                     # a "fly" one's px/s, if not a Bullet Bill's
        if behaviour in ("walk", "bullet") and "speed" in self.spec:
            self.speed = self.spec["speed"]                   # a fast walker (SMW's blue and yellow Koopas, Bob-ombs)
        if behaviour in ("magikoopa", "chuck"):
            self.state, self.timer = "appear", 0.0
            self.plan = random.choice(("stomp", "vanish"))    # (Magikoopa) what becomes of him
        self.flames = []                                      # Bowser's fireballs: [x, start delay]
        if behaviour == "flames":
            self.state, self.timer = "flames", 0.0          # (where they fall: drop_flames)
        if behaviour == "grinder":
            self.state, self.speed = "fly", GRINDER_SPEED
            self.plan = random.choice(("stomp", "over"))      # spin-bounce off it, or jump clean over
        self.path_frame = None
        if behaviour == "leap":
            self.state, self.t = "leap", 0.0
            self.lift = self.lift0
        if behaviour == "item":
            self.state = "item"                               # a 1-up: caught, not stomped
        if behaviour == "star":
            self.state, self.t = "star", 0.0                  # the star, bouncing in: caught
        self.fall_vx = 0.0                                    # px/s across as it falls away (hit by a star)
        self.wingless = None                                  # a red Paratroopa: (frames, faces_left) of it without wings
        self.hover = None                                     # ...hovering: [where it stops, height, time there]
        self.always_kick = False                              # ...once it's lost its wings: shell kicked at it
        self.chunks = []                                      # a Monty Mole's bits of dirt: [x, lift, vx, vy]
        if behaviour == "swoop":
            self.state, self.timer = "hang", random.uniform(*SWOOP_HANG)
        if behaviour == "mole":
            self.state, self.timer = "emerge", MOLE_DIRT
        if behaviour == "bullet":
            self.state = "fly"
            self.plan = random.choice(("stomp", "over"))      # what the hero will do about it

    def follow(self, path, seconds):
        """Pass by along a planned path (x, lift) = path(t) for `seconds`."""
        self.state, self.t, self.path, self.path_end = "path", 0.0, path, seconds
        self.x, self.lift = path(0.0)[:2]

    @property
    def v(self):
        if self.still:
            return 0.0
        if self.small and self.state == "walk":
            return ENEMY_SPEED * SMALL_SPEED * self.dir
        if self.state in ("fly", "walk") and self.speed:
            return self.speed * self.dir
        if self.state == "appear" and self.kind_behaviour == "chuck":
            return self.dir * CHUCK_RUN                 # charging in
        if self.state == "leave" and self.kind_behaviour == "chuck":
            return -self.dir * CHUCK_RUN                # turned round, charging off the way he came
        return {"walk": ENEMY_SPEED, "rebuilt": ENEMY_SPEED, "slide": SHELL_SPEED, "fly": BULLET_SPEED, "item": ITEM_SPEED}.get(self.state, 0.0) * self.dir

    @property
    def top_y(self):
        return GROUND_Y - self.lift - self.frame.h

    @property
    def on_screen(self):
        """At least 4 px of it in view."""
        return 4 - self.frame.w < self.x < W - 4

    def update(self, dt):
        self.anim += dt
        self.x += self.v * dt
        if self.state in ("walk", "fly"):
            self.walked += abs(self.v) * dt
        if self.kind_behaviour == "wrench":
            self._update_wrench(dt)
        if self.kind_behaviour == "pipe":
            self._update_pipe(dt)
        if self.kind_behaviour in ("magikoopa", "chuck"):
            self._update_thrower(dt)
        if self.bones and "shot" in self.spec:
            self._update_bone_thrower(dt)
        for sh in self.shots:
            sh[0] += sh[2] * self.spec["shot"]["speed"] * dt
            sh[3] += dt
        for b in self.balls:
            b[0] += dt
        self.balls = [b for b in self.balls if b[0] < b[1][1]]
        self.shots = [sh for sh in self.shots if -12 < sh[0] < W + 12]
        if self.naked:
            self._update_naked(dt)
        if self.state in ("boom", "flames"):
            self.timer += dt
        if self.kind_behaviour == "bubble" and self.state == "path" and self.t + dt >= self.path_end:
            # the bubble pops: the fish drops out
            w = self.frames["walk"][0].w
            self.state, self.flop, self.vy = "drop", True, 0.0
            self.x += (w - 16) / 2
            self.lift += 8
        if self.kind_behaviour == "swoop":
            self._update_swoop(dt)
        if self.kind_behaviour == "mole":
            self._update_mole(dt)
        if self.state == "drop":
            self.vy -= GRAVITY * dt
            self.lift += self.vy * dt
            if self.lift <= 0:
                self.lift, self.state = 0.0, "shell"     # flopping on the ground, to be kicked
        if self.state in ("squished", "crumble"):
            self.timer -= dt
        if self.state == "crumble" and self.timer <= 0:
            self.state = "rebuilt"            # back on its feet, and off it goes
        if self.state == "leap":
            self.t += dt
            self.lift = self.lift0 + LEAP_SPEED * self.t
        if self.state == "fall":
            self.vy -= GRAVITY * dt
            self.lift += self.vy * dt
            self.x += self.fall_vx * dt
        if self.hover and self.state == "walk":
            stop, base, held = self.hover
            if not self.still and (self.x - stop) * self.dir >= 0:
                self.x, self.still = stop, True               # there: it hovers, bobbing, short of him
                self.walked = 999.0                           # (and he comes for it)
            if self.still:
                self.hover[2] += dt
                if self.hover[2] > PARA_HOVER and not self.sync_at:   # (not jumped on: off it flies again)
                    self.still, self.dir, self.hover = False, -self.dir, None
            if self.hover:
                self.lift = base + math.sin(self.anim * 3) * (0.5 if self.still else 1.5)
        if self.state == "star":
            self.t += dt
            self.x += self.dir * STAR_VX * dt
            period, high = STAR_BOUNCE
            self.lift = high * arc((self.t % period) / period)
        if self.state == "thrown":                  # a kicked Galoomba, arcing away
            self.x += (self.throw_vx if self.throw_vx is not None else self.dir * THROW_V[0]) * dt
            self.vy -= GRAVITY * dt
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

    def _punt(self):
        """A Puntin' Chuck's football: off his foot, bouncing (higher over the hero, to clear
        him) and on off the far side."""
        w = self.frames["walk"][0].w
        x0 = self.x + (w - 4 if self.dir > 0 else -12)
        self.balls.append([0.0, plan_football(x0, self.dir, self.hero_x, self.hero_h)])

    def _throw(self):
        """Let fly one shot from its hand, towards the hero."""
        w = self.frames["walk"][0].w
        hand = self.x + (w if self.dir > 0 else 0)
        self.shots.append([hand, self.spec["shot"].get("lift", SHOT_LIFT), self.dir, 0.0])
        self.count += 1

    def _face_hero(self):
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1

    def _update_thrower(self, dt):
        """Magikoopa: fade in, aim, throw, then wait to be stomped or fade out.
        Chuck: step in from the edge, wind up and throw a few, step back out."""
        self.timer += dt
        chuck = self.kind_behaviour == "chuck"
        if chuck and self.state == "appear":
            if (self.x - self.target_x) * self.dir >= 0:     # in: he stops, and does his thing
                self.x, self.timer = self.target_x, 0.0
                self.state = {"clap": "clap", "pass": "punt", "lookout": "look"}.get(self.plan, "aim")
                self.rounds = random.randint(*CLAP_ROUNDS)
                self.punts = random.randint(*PUNT_COUNT)
                self.look_for = random.uniform(*LOOK_TIME)
        elif chuck and self.state == "clap":
            # a round: two little hops, then a high one with a clap at the top
            rnd = 2 * CLAP_HOP[0] + CLAP_JUMP[0]
            k, u = divmod(self.timer, rnd)
            if u < 2 * CLAP_HOP[0]:
                self.lift, self.clapping = CLAP_HOP[1] * arc((u % CLAP_HOP[0]) / CLAP_HOP[0]), False
            else:
                f = (u - 2 * CLAP_HOP[0]) / CLAP_JUMP[0]
                self.lift, self.clapping = CLAP_JUMP[1] * arc(f), f > 0.4
            if k >= self.rounds:
                self.state, self.timer, self.lift = "leave", 0.0, 0.0
        elif chuck and self.state == "punt":
            if self.timer >= PUNT_EVERY:
                self.state, self.timer = "kick", 0.0
                self._punt()
        elif chuck and self.state == "kick":
            if self.timer >= PUNT_KICK:
                self.punts -= 1
                self.state, self.timer = ("punt" if self.punts > 0 else "leave"), 0.0
        elif chuck and self.state == "look":
            if self.timer >= self.look_for:
                self.state, self.timer = "leave", 0.0
        elif self.state == "appear" and self.timer >= APPEAR_TIME:
            self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= AIM_HOLD:
            self.state, self.timer = ("windup" if chuck else "throw"), 0.0
            if not chuck:
                self._throw()
        elif self.state == "windup" and self.timer >= WINDUP_HOLD:
            self.state, self.timer = "throw", 0.0
            self._throw()
        elif self.state == "throw" and self.timer >= THROW_HOLD:
            self.timer = 0.0
            if chuck:
                count = self.spec["shot"].get("count", 1)
                if isinstance(count, list):             # (SMW: 2, 4, 5 or 6 a volley, by where it's placed)
                    count = self.volley = getattr(self, "volley", None) or random.choice(count)
                self.state = "aim" if self.count < count else "leave"
            elif self.plan == "stomp":
                self.state, self.still, self.walked = "walk", True, 999.0    # the hero comes for him
            else:
                self.state = "vanish"
        elif self.state == "walk" and self.kind_behaviour == "magikoopa" and self.timer >= MAGI_WAIT:
            self.state, self.timer, self.still = "vanish", 0.0, False

    def _update_bone_thrower(self, dt):
        """A Dry Bones that, now and then, stops a way off from the hero to throw a bone."""
        if self.state == "walk" and not self.thrown_shot and not self.sync_at and self.on_screen and self.walked > 12 \
                and self.hero_x is not None and edge_gap(self.hero_x, self.x, self.frames["walk"][0].w) > SAFE_GAP + 8:
            self.thrown_shot = True
            if random.random() < self.spec["shot"].get("chance", 1):
                self._face_hero()
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim":
            self.timer += dt
            if self.timer >= AIM_HOLD:
                self.state, self.timer = "throw", 0.0
                self._throw()
        elif self.state == "throw":
            self.timer += dt
            if self.timer >= THROW_HOLD:
                self.state = "walk"

    def _update_naked(self, dt):
        """A Koopa knocked out of its shell: slides out (behind the hero), then walks back and
        hops in (it's a whole Koopa again) or walks off; a kicked shell knocks it out."""
        n = self.naked
        n["t"] += dt
        speed = self.speed or ENEMY_SPEED
        if n["state"] == "slide":
            # (SMW: out at 4 px a frame, slowing by 1/8 px a frame each frame to a stop)
            f = min(n["t"] / NAKED_SLIDE, 1.0)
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
            f = min(n["t"] / NAKED_HOP[0], 1.0)
            n["x"] = n["from"] + (self.x - n["from"]) * f
            n["lift"] = NAKED_HOP[1] * arc(f)
            if f >= 1:
                # in it, and off it goes again as a whole Koopa, facing him (as in the game)
                toward = n["dir"] if self.hero_x is None else (1 if self.hero_x > self.x else -1)
                self.state, self.dir, self.naked, self.reentered = "walk", toward, None, True
                return
        elif n["state"] == "away":
            n["x"] += n["dir"] * speed * dt
        if n["state"] in ("back", "away") and n.get("hop"):
            f = n["t"] / NAKED_HOP[0]
            n["lift"] = NAKED_HOP[1] * arc(f)
            if f >= 1:
                n["hop"], n["lift"] = False, 0.0
        elif n["state"] == "dead":
            n["x"] += n["dir"] * ENEMY_SPEED * 2 * dt    # (SMW: 60 px/s the shell's way)
            n["vy"] -= GRAVITY * dt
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
            n["state"], n["vy"], n["lift"], n["dir"] = "dead", FALL_POP + 20, 0.0, self.dir
        if n["state"] in ("away", "back") and not -18 < n["x"] < W + 2:
            self.naked = None

    def _update_pipe(self, dt):
        """Wendy: up out of the pipe, taunt (or, if he's coming for her, wait to
        be stomped), back down; or hit, and back down."""
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / POP_TIME, 0.0)
            if self.timer >= POP_TIME:
                taunts = [k for k in self.frames if k.startswith("taunt_")]
                self.taunt = random.choice(taunts) if taunts else None
                self.timer = 0.0
                if self.plan == "stomp":
                    self.state, self.still, self.walked = "walk", True, 999.0   # the hero comes for her
                else:
                    self.state = "taunt"
        elif self.state in ("taunt", "walk") and self.timer >= PIPE_UP * (2 if self.state == "walk" else 1):
            self.state, self.timer, self.still = "hide", 0.0, False
        elif self.state == "hit" and self.timer >= PIPE_HIT:
            self.state, self.timer = "hide", 0.0
        elif self.state == "hide":
            self.lift = -self.height * min(self.timer / (POP_TIME / 2), 1.0)   # (SMW: down twice as fast as up)

    def _update_wrench(self, dt):
        """Rocky Wrench: up out of the hatch, aim, throw, wait to be stomped."""
        self.timer += dt
        if self.state == "rise":
            self.lift = min(-self.height + self.height * self.timer / POP_TIME, 0.0)
            if self.timer >= POP_TIME:
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= AIM_TIME:
            self.state, self.timer = "throw", 0.0
            hand = self.x + (-4 if self.dir < 0 else 12)
            self.wrench = [hand, self.dir, 0.0]
        elif self.state == "throw" and self.timer >= THROW_TIME:
            self.state, self.timer = "wait", 0.0
        elif self.state == "wait" and self.wrench is None:
            self.state, self.still, self.walked = "walk", True, 999.0   # the hero comes for it now
        elif self.state == "hide":
            self.lift = -self.height * self.timer / POP_TIME
        if self.wrench:
            w = self.wrench
            w[0] += w[1] * WRENCH_SPEED * dt
            w[2] += dt
            if not -8 < w[0] < W:
                self.wrench = None

    @property
    def wrench_box(self):
        """The flying wrench's left edge and its art's (bottom, top) above the ground."""
        if not self.wrench:
            return None
        return self.wrench[0], WRENCH_LIFT + 4, WRENCH_LIFT + 12

    def drop_flames(self, room_x, start):
        """Bowser's fireballs, as in the game: the first lands on a floor tile `start` px
        across the room (a multiple of 16), each next one 32 px on, wrapping round the
        room, one every 32 frames. room_x: where the room's left edge is on the panel."""
        drops = []
        for k in range(FLAME_COUNT):
            fx = room_x + (start + FLAME_STEP * k) % FLAME_ROOM
            if -16 < fx < W:
                drops.append([fx, k * FLAME_GAP])
        first = min(d for _, d in drops)
        self.flames = [[fx, d - first + 0.3] for fx, d in drops]   # (timed from the first in view)

    def flame_at(self, delay):
        """Where one of Bowser's fireballs is: (lift, frame), or None once it's gone."""
        t = self.timer - delay
        start = float(GROUND_Y + 4)
        fall = start / FLAME_FALL
        if t < 0:
            return start + 1, None                  # not dropped yet (off the top)
        if t < fall + FLAME_BURN:
            loop = self.frames["walk"]
            return max(start - FLAME_FALL * t, 0.0), loop[int(self.anim / 0.08) % len(loop)]
        puff = self.frames["vanish"]
        i = int((t - fall - FLAME_BURN) / FLAME_PUFF)
        return (0.0, puff[i]) if i < len(puff) else None

    @property
    def falling(self):
        """Some of Bowser's fireballs are still coming down."""
        return any(self.timer - d < (GROUND_Y + 4) / FLAME_FALL for _, d in self.flames)

    @property
    def gone(self):
        if self.state == "flames":
            return all(self.flame_at(d) is None for _, d in self.flames)
        if self.shots or self.naked or self.balls:
            return False
        if self.state == "boom":
            return self.timer >= BOOM_FRAME * len(self.frames["boom"]) * BOOM_LOOPS
        if self.state in ("drop", "appear", "aim", "windup", "throw"):
            return False
        if self.kind_behaviour == "magikoopa":
            if self.state == "vanish":
                return self.timer >= APPEAR_TIME / 2
            if self.state != "fall":
                return False
        if self.kind_behaviour == "chuck":
            return self.state == "leave" and (self.x < -self.frame.w - 1 or self.x > W + 1)
        if self.state == "squished":
            return self.timer <= 0
        if self.state == "hide":
            return self.timer >= POP_TIME
        if self.kind_behaviour in ("wrench", "pipe") and self.state != "walk":
            return False
        if self.state == "leap":
            return self.t > 2       # (it always meets the hero's feet well before this)
        if self.state == "fall":
            return self.lift < self.lift0 - 1
        if self.state == "thrown":
            return self.lift < self.lift0 - 1 or self.x < -17 or self.x > W + 1
        if self.state == "puff":
            return self.timer >= PUFF_FRAME * len(self.frames["puff"])
        if self.state == "path":
            return self.t >= self.path_end
        if self.state == "star":
            return self.x < -17 or self.x > W + 1
        if self.state == "fly":                       # gone once past the far side
            return self.x > W + 1 if self.dir > 0 else self.x < -self.frame.w - 1
        return self.x < -self.frame.w - 1 or self.x > W + 1

    def _update_swoop(self, dt):
        if self.state == "hang":
            self.timer -= dt
            if self.timer <= 0:
                self.state, self.t, self.lift0 = "swoop", 0.0, self.lift
        elif self.state == "swoop":
            self.t += dt
            f = min(self.t / SWOOP_TIME, 1.0)
            # its fall slowing to nothing, while it speeds up across to full in the first half
            self.lift = SWOOP_LIFT + (self.lift0 - SWOOP_LIFT) * (1 - f) ** 2
            self.x += self.dir * SWOOP_SPEED * min(f / 0.5, 1.0) * dt
            if f >= 1:
                self.state, self.speed = "fly", SWOOP_SPEED
                self.plan = random.choice(("stomp", "over"))

    def _update_mole(self, dt):
        for c in self.chunks:
            c[0] += c[2] * dt
            c[3] -= GRAVITY * dt
            c[1] += c[3] * dt
        self.chunks = [c for c in self.chunks if c[1] > -8]
        if self.state == "emerge":
            self.timer -= dt
            if self.timer <= 0:
                # out it bursts, bits of dirt flying, facing him
                self.state, self.t = "popout", 0.0
                cx = self.x + 4
                self.chunks = [[cx + ox, 4.0 + oy, vx, vy] for ox, oy, vx, vy in
                               ((-2, 4, -12, 60), (6, 4, 12, 60), (-2, 0, -10, 35), (6, 0, 10, 35))]
                if self.hero_x is not None:
                    self.dir = 1 if self.hero_x > self.x else -1
        elif self.state == "popout":
            self.t += dt
            dur, high = MOLE_POP
            f = min(self.t / dur, 1.0)
            self.lift = high * arc(f)
            if f >= 1:
                self.state, self.lift, self.speed, self.walked = "walk", 0.0, MOLE_SPEED, 999.0

    def stomp(self):
        if self.spec.get("stomped") == "fall":
            # knocked out: over and down off the bottom (SMW: a Monty Mole, a Swooper)
            self.state, self.vy, self.flips, self.still, self.speed = "fall", FALL_POP, True, False, None
            return
        if self.wingless:
            self.lose_wings()
            return
        if self.kind_behaviour == "grinder" or self.spec.get("spiky"):
            return                                   # it rolls (walks) on regardless
        if self.kind_behaviour in ("magikoopa", "superkoopa"):
            self.state, self.vy, self.flips, self.still = "fall", FALL_POP, True, False
            return
        if "naked_walk" in self.frames and self.state == "walk":
            # out of its shell it slides, away from the hero
            away = self.hero_dir                     # on, away from him (he bounces back the way he came)
            self.state = "shell"
            self.naked = {"x": self.x, "dir": away, "state": "slide", "t": 0.0, "lift": 0.0, "vy": 0.0}
            self.kick_plan = self.always_kick or random.random() < 0.5   # does the hero kick its shell at it?
            return
        if self.state in ("leap", "fly"):
            self.state, self.vy = "fall", FALL_POP   # drops away (a fish flips over first)
        elif self.bones:
            self.state, self.timer = "crumble", BONES_TIME
        elif self.kind_behaviour == "wrench":
            self.state, self.timer, self.still = "hide", 0.0, False    # back down its hatch
        elif self.kind_behaviour == "pipe":
            self.state, self.timer, self.still = "hit", 0.0, False     # hit, then back down the pipe
        elif "small" in self.frames and not self.small:
            # a Rex: squashed down to its small self, which walks on
            self.state, self.timer, self.small = "shrink", SHRINK_TIME, True
            self.height = self.frames["small"][0].h
        elif "flipped" in self.frames:
            self.state, self.upside = "shell", True          # on its back, to be kicked like a shell
        elif "shell" in self.frames:
            self.state = "shell"
        else:
            self.state, self.timer = "squished", SQUISH_TIME

    def lose_wings(self):
        """A red Paratroopa stomped: its wings gone, it drops to the ground a red Koopa,
        and walks on at him (the next stomp knocks it out of its shell, which he kicks after it)."""
        frames, faces_left = self.wingless
        self.frames, self.faces_left, self.wingless, self.hover = frames, faces_left, None, None
        self.kind_behaviour, self.speed, self.still, self.lift = "walk", None, False, 0.0
        self.height = frames["walk"][0].h
        self.walked = 999.0
        self.always_kick = True
        if self.hero_x is not None:
            self.dir = 1 if self.hero_x > self.x else -1

    def star_hit(self, direction):
        """Run into by the hero with the star: flipped over, up and away off the bottom."""
        self.star_shell = self.state == "shell" and "shell" in self.frames   # (an empty shell falls as one)
        self.state, self.vy, self.flips, self.still = "fall", FALL_POP + 30, True, False
        self.fall_vx, self.naked, self.small = direction * ENEMY_SPEED * 2, None, False

    def poof(self):
        """Spin-jumped on: gone in a puff of smoke."""
        self.state, self.timer = "puff", 0.0

    def kick(self, direction):
        if self.upside or self.flop:
            self.state, self.dir, self.vy = "thrown", direction, THROW_V[1]
            if self.spec.get("explodes"):
                # so it comes down at the far end of the panel, well away from him
                land = W - 8 if direction > 0 else -8
                self.throw_vx = direction * max(abs(land - self.x), 20) / (2 * THROW_V[1] / GRAVITY)
        else:
            self.state, self.dir = "slide", direction

    @property
    def frame(self):
        if self.state == "boom":
            boom = self.frames["boom"]
            return boom[int(self.timer / BOOM_FRAME) % len(boom)]
        if self.flop:
            flop = self.frames["flop"]
            return flop[int(self.anim / 0.12) % len(flop)]
        if self.kind_behaviour == "magikoopa":
            if self.state in ("appear", "vanish"):
                seq = self.frames["appear"]
                f = min(self.timer / (APPEAR_TIME if self.state == "appear" else APPEAR_TIME / 2), 1.0)
                f = f if self.state == "appear" else 1 - f   # (SMW: fades out in half the time)
                return seq[min(int(f * len(seq)), len(seq) - 1)]
            if self.state == "aim":
                aim = self.frames["aim"]
                return aim[int(self.anim / 0.15) % len(aim)]
            if self.state == "throw":
                return self.frames["throw"][0]
            return self.frames["walk"][0]
        if self.state == "star":
            walk = self.frames["walk"]
            return walk[int(self.anim / 0.06) % len(walk)]
        if self.kind_behaviour == "swoop" and self.state in ("hang", "swoop", "fly"):
            if self.state == "hang":
                return self.frames["hang"]
            walk = self.frames["walk"]
            return walk[int(self.anim / SWOOP_FLAP) % len(walk)]
        if self.kind_behaviour == "mole":
            if self.state == "emerge":
                dirt = self.frames["dirt"]
                return dirt[int(self.anim / MOLE_DIRT_FRAME) % len(dirt)]
            if self.state == "popout":
                return self.frames["out"]
            if self.state == "walk":
                walk = self.frames["walk"]
                return walk[int(self.anim / 0.1) % len(walk)]
        if self.state == "fall" and getattr(self, "star_shell", False):
            return self.frames["shell"]
        if self.kind_behaviour == "chuck":
            if self.state in ("appear", "leave") and "run" in self.frames:
                run = self.frames["run"]
                return run[int(self.anim / 0.1) % len(run)]
            if self.state == "clap" and "clap" in self.frames:
                return self.frames["clap"][2 if self.clapping else 1 if self.lift > 0.5 else 0]
            if self.state in ("punt", "kick") and "punt" in self.frames:
                return self.frames["punt"][1 if self.state == "kick" else 0]
            if self.state == "look" and "look" in self.frames:
                look = self.frames["look"]                  # his head sweeping one way and back
                f = (self.timer / LOOK_SWEEP) % 2
                f = f if f < 1 else 2 - f
                return look[min(int(f * len(look)), len(look) - 1)]
            side = "_r" if self.dir > 0 else ""
            pose = {"windup": "windup", "throw": "throw"}.get(self.state, "hold")
            return self.frames[pose + side][0]
        if self.bones and self.state in ("aim", "throw"):
            return self.frames[self.state]
        if self.state == "slide" and "spin" in self.frames:
            spin = self.frames["spin"]
            return spin[int(self.anim / 0.06) % len(spin)]
        if self.state == "squished":
            return self.frames["squished"]
        if self.state == "puff":
            puff = self.frames["puff"]
            return puff[min(int(self.timer / PUFF_FRAME), len(puff) - 1)]
        if self.state == "shrink":
            return self.frames["shrink"]
        if self.small:
            small = self.frames["small"]
            return small[int(self.anim / 0.12) % len(small)]
        if self.upside:                             # still trying to walk, feet in the air
            flipped = self.frames["flipped"]
            return flipped[int(self.anim / 0.15) % len(flipped)]
        if self.state in ("shell", "slide"):
            return self.frames["shell"]
        if self.kind_behaviour == "pipe":
            if self.hit and "hit" in self.frames:
                hit = self.frames["hit"]
                return hit[min(int(self.timer / (PIPE_HIT / len(hit))), len(hit) - 1)] \
                    if self.state == "hit" else hit[-1]
            if self.taunt and self.state in ("taunt", "walk"):
                seq = self.frames[self.taunt]
                return seq[int(self.anim / TAUNT_FRAME) % len(seq)]
            return self.frames["walk"][0]
        if self.kind_behaviour == "wrench":
            if self.state == "hide" or (self.state == "rise" and self.timer < POP_TIME / 2):
                return self.frames["duck"]
            if self.state == "aim":
                return self.frames["aim"]
            if self.state == "throw":
                return self.frames["throw"]
            return self.frames["walk"][0]
        if self.state == "crumble":
            # falling apart, a heap of bones, a shake, and pulling itself together
            t = BONES_TIME - self.timer
            if t < 0.25 or self.timer < 0.25:
                return self.frames["collapse"]
            if self.timer < 1.25:
                shake = self.frames["shake"]
                return shake[int(self.timer / 0.12) % len(shake)]
            return self.frames["pile"]
        walk = self.frames["walk"]
        if self.path_frame is not None:
            return walk[self.path_frame % len(walk)]
        return walk[int(self.anim / 0.2) % len(walk)]

    def draw(self, img, light):
        if self.state == "flames":
            for fx, d in self.flames:
                at = self.flame_at(d)
                if at and at[1]:
                    lift, f = at
                    im = f.get(False, light)
                    if lift > 0:                        # zigzagging as it falls
                        ph = ((self.timer - d) / 0.25) % 1.0
                        fx += FLAME_SWAY * (4 * abs(ph - 0.5) - 1)
                    img.paste(im, (int(fx), round(GROUND_Y - lift - f.h)), im)
            return
        if self.state == "path" and self.spec.get("followers"):
            # the ones behind it, along the same path
            for k in range(1, self.spec["followers"] + 1):
                x, lift = self.path(self.t - k * self.spec["lag"])[:2]
                walk = self.frames["walk"]
                f = walk[int((self.anim + k * 0.3) / 0.2) % len(walk)]
                im = f.get((self.dir > 0) if self.faces_left else (self.dir < 0), light)
                img.paste(im, (int(x), round(GROUND_Y - lift - f.h)), im)
        if self.state == "path" and "zs" in self.frames and self.path_frame in (0, 1):
            # a Rip Van Fish asleep: its Z's, one after another, drifting up
            zs = self.frames["zs"]
            ph = (self.t / 0.4) % len(zs)
            z = zs[int(ph)]
            zx = self.x + (self.frame.w - 6 if self.dir > 0 else -2) + (ph % 1) * 2 * self.dir   # over its head
            img.paste(z.get(False, light), (int(zx), round(self.top_y - z.h - 1 - (ph % 1) * 3)), z.get(False, light))
        if self.state == "path" and "trail" in self.frames:
            # bubbles streaming from its tail
            trail = self.frames["trail"]
            for k in range(2):
                t = trail[(int(self.anim / 0.08) + k) % len(trail)]
                tx = self.x + (self.frames["walk"][0].w + k * t.w if self.dir < 0 else -(k + 1) * t.w)
                im = t.get(self.dir > 0, light)
                img.paste(im, (int(tx), round(self.top_y + (self.frame.h - t.h) / 2)), im)
        for cx, clift, cvx, _ in self.chunks:
            # a Monty Mole's dirt flying
            ch = self.frames["chunk"]
            cim = ch.get(cvx < 0, light)
            img.paste(cim, (round(cx), round(GROUND_Y - clift - ch.h)), cim)
        for age, (path, _) in self.balls:
            # a football, tumbling end over end as it bounces along
            ball = self.frames["football"]
            bx, blift = path(age)
            bim = ball.get(int(age / 0.15) % 2 == 1, light)
            img.paste(bim, (round(bx), round(GROUND_Y - blift - ball.h)), bim)
        if self.state == "kick" and self.timer < 0.15 and "kick_star" in self.frames:
            ks = self.frames["kick_star"]
            kim = ks.get(False, light)
            fx = self.x + (self.frames["walk"][0].w - 6 if self.dir > 0 else -10)
            img.paste(kim, (round(fx), GROUND_Y - ks.h - 2), kim)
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
            f = seq[int(n["t"] / 0.15) % len(seq)]
            im = f.get(n["dir"] > 0 if self.faces_left else n["dir"] < 0, light)
            if n["state"] == "dead":
                im = ImageOps.flip(im)
            img.paste(im, (int(n["x"] + (16 - f.w) / 2), round(GROUND_Y - n["lift"] - f.h)), im)
        frame = self.frame
        if self.kind_behaviour == "zigzag" and self.state == "path" and "down" in self.frames \
                and self.path(self.t + 0.05)[1] < self.path(self.t)[1]:
            # its rounded end leads: the sheet has a row going up-left and one going down-left
            walk = self.frames["walk"]
            frame = self.frames["down"][walk.index(frame) if frame in walk else 0]
        flip = (self.dir > 0) if self.faces_left else (self.dir < 0)
        if self.kind_behaviour == "chuck":
            flip = False                             # the sheet has him both ways...
            if self.state == "leave" and "run" in self.frames:
                flip = -self.dir > 0                 # ...but not running (facing left), off the way he came
            elif self.state in ("appear", "punt", "kick") and "run" in self.frames:
                flip = self.dir > 0                  # (charging in, or punting, facing him: those face left)
        im = frame.get(flip, light)
        if self.state == "fall" and self.flips:
            im = ImageOps.flip(im)
        # wider frames (a heap of bones) stay centred under where the body was
        dx = (self.frames["walk"][0].w - frame.w) // 2
        if self.kind_behaviour in ("wrench", "pipe") and self.lift < 0:
            # coming up out of (or going down into) the deck: only what's above it shows
            keep = im.height - round(-self.lift)
            if keep <= 0:
                im = None
            else:
                im = im.crop((0, 0, im.width, keep))
        if im is not None:
            img.paste(im, (int(self.x) + dx, round(self.top_y)), im)
        if self.wrench:
            wx, wd, age = self.wrench
            spin = self.frames["wrench"]
            w = spin[int(age / 0.08) % len(spin)]
            wim = w.get(wd > 0, light)
            img.paste(wim, (int(wx), GROUND_Y - WRENCH_LIFT - w.h), wim)
