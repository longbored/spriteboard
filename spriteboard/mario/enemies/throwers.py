"""Enemies that throw things over the hero's head, which he ducks: Magikoopa's magic
and a Chuck's baseballs (or footballs, or none: a Chuck can clap or look round)."""
import random

from ...scene import GROUND_Y, W
from ..common import arc, fit_height, frames, game_rise, SAFE_GAP, slowed
from ..planners import plan_football
from .base import AIM_HOLD, THROW_HOLD, Enemy

APPEAR_TIME = 0.8     # s Magikoopa takes to fade in (and out)
MAGI_WAIT = 3.0       # s he waits to be stomped before fading away
CHUCK_RUN = slowed(90)    # 21: charging in and back off
# Clappin' Chuck: little hops, one every 32 frames (SMW: 1 px a frame up), and now
# and then a high one, clapping at the top (SMW: 4 px a frame up, when Mario's well above him)
CLAP_EVERY = 32 / 60  # s from one little hop to the next
CLAP_HOP = game_rise(0x10, 3)    # 2.7 px
CLAP_JUMP = game_rise(0x40, 3)   # 43 px (fit_height: he all but fills the panel, so only a little)
CLAP_ROUNDS = (2, 3)  # hops then a clap, this many times
# Puntin' Chuck: kicks a football (SMW: one every 128 frames) that bounces clean over the hero
PUNT_EVERY = 1.6      # s between kicks
PUNT_KICK = 0.35      # s in his kick pose
PUNT_COUNT = (1, 2)
# Lookout Chuck: stands looking round (SMW: his head sweeps across in 44 frames, for 64-127)
LOOK_SWEEP = 0.9      # s for his head to go across
LOOK_TIME = (1.8, 3.0)
WINDUP_HOLD = 0.25    # s a Chuck winds up


class Magikoopa(Enemy):
    """Magikoopa: fades in a little way off, aims, throws his magic, then waits to be
    stomped or fades out (`plan`)."""
    BEHAVIOURS = ("magikoopa",)
    WATCHED = ("appear", "aim", "throw", "vanish")

    def start(self):
        self.state, self.timer = "appear", 0.0
        self.plan = random.choice(("stomp", "vanish"))    # what becomes of him

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Fades in a little way off, facing him."""
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        hx, w = hero.x, frames["walk"][0].w
        spots = [x for x in (hx - SAFE_GAP - w - random.uniform(0, 6), hx + 16 + SAFE_GAP + random.uniform(0, 6))
                 if 0 <= x <= W - w]
        if not spots:                       # step over to one side first, then he comes
            scene.step_aside(kind, W - 16 if hx + 8 > W / 2 else 0)
            return None
        x = random.choice(spots)
        return cls(kind, frames, faces_left, x, 1 if hx > x else -1, "magikoopa", tune=scene.tune)

    def act(self, dt):
        self.timer += dt
        if self.state == "appear" and self.timer >= APPEAR_TIME:
            self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= AIM_HOLD:
            self.state, self.timer = "throw", 0.0
            self._throw()
        elif self.state == "throw" and self.timer >= THROW_HOLD:
            self.timer = 0.0
            if self.plan == "stomp":
                self.state, self.still, self.walked = "walk", True, 999.0    # the hero comes for him
            else:
                self.state = "vanish"
        elif self.state == "walk" and self.timer >= MAGI_WAIT:
            self.state, self.timer, self.still = "vanish", 0.0, False

    def stomp(self):
        self.state, self.vy, self.flips, self.still = "fall", 0.0, True, False

    @property
    def gone(self):
        if self.shots or self.state in ("drop", "appear", "aim", "windup", "throw"):
            return False
        if self.state == "vanish":
            return self.timer >= APPEAR_TIME / 2
        return self.state == "fall" and self.lift < self.lift0 - 1

    @property
    def frame(self):
        if self.state in ("appear", "vanish"):
            seq = self.frames["appear"]
            f = min(self.timer / (APPEAR_TIME if self.state == "appear" else APPEAR_TIME / 2), 1.0)
            f = f if self.state == "appear" else 1 - f   # (SMW: fades out in half the time)
            return seq[min(int(f * len(seq)), len(seq) - 1)]
        if self.state == "aim":
            aim = self.frames["aim"]
            return aim[int(self.anim / frames(8)) % len(aim)]
        if self.state == "throw":
            return self.frames["throw"][0]
        return self.frames["walk"][0]


class Chuck(Enemy):
    """A Chuck (SMW): charges in from off the side to its edge, does his thing (`plan`:
    pitching baseballs, hopping and clapping, punting footballs over the hero, or
    looking round), then charges back off the way he came."""
    BEHAVIOURS = ("chuck",)
    WATCHED = ("appear", "aim", "windup", "throw", "leave", "clap", "punt", "kick", "look")

    def start(self):
        self.state, self.timer = "appear", 0.0
        self.plan = random.choice(("stomp", "vanish"))    # (the scene picks his plan)
        self.balls = []                                       # footballs: [age, path]
        self.clapping = False

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Charging in from off the side further from him, to stop at its edge."""
        hero = scene.hero
        if hero.state != "idle":
            scene.hold(kind)
            return None
        scene.pending = None
        hx, w = hero.x, frames["walk"][0].w
        left = hx + 8 > W / 2
        if (hx if left else W - 16 - hx) < w + SAFE_GAP:
            # step over towards the other side first, then he comes
            scene.step_aside(kind, W - 16 if left else 0)
            return None
        x, d = (-float(w), 1) if left else (float(W), -1)
        e = cls(kind, frames, False, x, d, "chuck", tune=scene.tune)
        e.target_x = 0.0 if left else float(W - w)
        # pitching, hopping and clapping, punting footballs, or just looking round;
        # punting only with the hero over at the far edge, for the ball to clear him
        e.plan = scene.chuck_plan or random.choice(("pitch", "clap", "pass", "lookout"))
        scene.chuck_plan = None
        far = W - 16 if left else 0
        if e.plan == "pass" and abs(hx - far) > 1:
            scene.chuck_plan = "pass"
            scene.step_aside(kind, float(far))
            return None
        return e

    @property
    def v(self):
        if self.state == "appear":
            return self.dir * CHUCK_RUN                 # charging in
        if self.state == "leave":
            return -self.dir * CHUCK_RUN                # turned round, charging off the way he came
        return super().v

    def _punt(self):
        """A football: off his foot, bouncing (higher over the hero, to clear him) and
        on off the far side."""
        w = self.frames["walk"][0].w
        x0 = self.x + (w - 4 if self.dir > 0 else -12)
        self.balls.append([0.0, plan_football(x0, self.dir, self.hero_x, self.hero_h)])

    def act(self, dt):
        self.timer += dt
        if self.state == "appear":
            if (self.x - self.target_x) * self.dir >= 0:     # in: he stops, and does his thing
                self.x, self.timer = self.target_x, 0.0
                self.state = {"clap": "clap", "pass": "punt", "lookout": "look"}.get(self.plan, "aim")
                self.rounds = random.randint(*CLAP_ROUNDS)
                self.punts = random.randint(*PUNT_COUNT)
                self.look_for = random.uniform(*LOOK_TIME)
        elif self.state == "clap":
            # a round: two little hops, then a high one with a clap at the top
            high = fit_height(CLAP_JUMP, self.height)
            hop, jump = self.tune.jump_time(CLAP_HOP), self.tune.jump_time(high)
            rnd = 2 * CLAP_EVERY + jump
            k, u = divmod(self.timer, rnd)
            if u < 2 * CLAP_EVERY:
                g = u % CLAP_EVERY
                self.lift, self.clapping = (CLAP_HOP * arc(g / hop) if g < hop else 0.0), False
            else:
                f = (u - 2 * CLAP_EVERY) / jump
                self.lift, self.clapping = high * arc(f), f > 0.4
            if k >= self.rounds:
                self.state, self.timer, self.lift = "leave", 0.0, 0.0
        elif self.state == "punt":
            if self.timer >= PUNT_EVERY:
                self.state, self.timer = "kick", 0.0
                self._punt()
        elif self.state == "kick":
            if self.timer >= PUNT_KICK:
                self.punts -= 1
                self.state, self.timer = ("punt" if self.punts > 0 else "leave"), 0.0
        elif self.state == "look":
            if self.timer >= self.look_for:
                self.state, self.timer = "leave", 0.0
        elif self.state == "aim" and self.timer >= AIM_HOLD:
            self.state, self.timer = "windup", 0.0
        elif self.state == "windup" and self.timer >= WINDUP_HOLD:
            self.state, self.timer = "throw", 0.0
            self._throw()
        elif self.state == "throw" and self.timer >= THROW_HOLD:
            self.timer = 0.0
            count = self.spec["shot"].get("count", 1)
            if isinstance(count, list):             # (SMW: 2, 4, 5 or 6 a volley, by where it's placed)
                count = self.volley = getattr(self, "volley", None) or random.choice(count)
            self.state = "aim" if self.count < count else "leave"
        for b in self.balls:
            b[0] += dt
        self.balls = [b for b in self.balls if b[0] < b[1][1]]

    @property
    def gone(self):
        if self.shots or self.balls:
            return False
        return self.state == "leave" and (self.x < -self.frame.w - 1 or self.x > W + 1)

    @property
    def frame(self):
        if self.state in ("appear", "leave") and "run" in self.frames:
            run = self.frames["run"]
            return run[int(self.anim / frames(2)) % len(run)]     # (SMW: charging, a step every 2 frames)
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

    def _draw_behind(self, img, light):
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

    def _flipped(self):
        # the sheet has him both ways, but not running (facing left)
        if self.state == "leave" and "run" in self.frames:
            return -self.dir > 0                 # off the way he came
        if self.state in ("appear", "punt", "kick") and "run" in self.frames:
            return self.dir > 0                  # (charging in, or punting, facing him: those face left)
        return False
