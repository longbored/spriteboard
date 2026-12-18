"""Enemies that throw things over the hero's head, which he ducks: Magikoopa's magic
and a Chuck's baseballs (or footballs, or none: a Chuck can clap or look round)."""

import random

from ...scene import GROUND_Y, WIDER, W, clamp
from ..common import SAFE_GAP, arc, edge_gap, fit_height, frames, game_rise, slowed
from ..planners import plan_football
from ..settings import PANEL, Frames, Setting
from .base import PUFF_FRAME, THROWING, Enemy

# Magikoopa's magic (SMW): a circle, a diamond and a triangle circling a common middle
# (16 steps to a turn, a step every 2 frames), all one color, red, green, yellow,
# blue, a color every 4 frames. The sheet has every step in every color ("magic":
# color by color, 16 steps each, cut tight; the shot's "at": where each step's cut
# sits in the 24 px square around the middle). Cast close to him, it passes with its
# lowest point just over his ducked head (the top of its turn is off the top of the
# panel), and he ducks. Cast from the far end of the panel, it's aimed at the floor
# just short of him and comes down at it; it bursts in a puff of smoke where it hits
# (SMW: the magic vanishes on touching anything solid), never touching him. (Across at
# the game's speed, slowed; down at whatever keeps it on its line.)
MAGIC_BOX = 24
MAGIC_ART = (-13, 11)  # px across from its middle its drawing reaches, either way
MAGIC_FAR = 20  # px apart at least, to cast it at the floor
MAGIC_BURST = -4  # the bottom of its square when it hits the floor (its lowest shapes on it)
MAGIC_CLEAR = 2  # px short of him it bursts


class Magikoopa(Enemy):
    """Magikoopa: fades in a little way off, aims, throws his magic, then waits to be
    stomped or fades out (`plan`)."""

    BEHAVIORS = ("magikoopa",)
    FRAMES = (
        Frames("appear", "fading in", need=True, many=True),
        Frames("aim", "aiming his wand", need=True, many=True),
        Frames("throw", "throwing", need=True),
        Frames("smoke", "puffs where his magic hits (else the board's smoke)", many=True),
    )
    WATCHED = ("appear", "aim", "throw", "vanish")
    shot_span = 12
    SETTINGS = (
        *THROWING,
        Setting("appear", 0.8, "s", "he takes to fade in (half that to fade out)", game=PANEL),
        Setting("wait", 3.0, "s", "he waits to be stomped before fading away", game=PANEL),
    )

    def _draw_shot(self, img, sx, slift, sd, age):
        steps, at = self.frames[self.spec["shot"]["frames"]], self.spec["shot"]["at"]
        step, color = int(age / frames(2)) % 16, int(age / frames(4)) % 4
        f, (dx, dy) = steps[color * 16 + step], at[step]
        im = f.get()
        img.paste(
            im, (round(sx - MAGIC_BOX / 2 + dx), round(GROUND_Y - slift - MAGIC_BOX + dy)), im
        )

    def _draw_front(self, img):
        smoke = self.frames.get("smoke")
        for bx, age in self.bursts:
            f = smoke[min(int(age / PUFF_FRAME), len(smoke) - 1)]
            im = f.get()
            img.paste(im, (round(bx - f.w / 2), GROUND_Y - f.h), im)

    def start(self):
        self.state, self.timer = "appear", 0.0
        self.plan = random.choice(("stomp", "vanish"))  # what becomes of him
        # casting at the floor short of him (from far off)
        self.low = False
        self.drop = 0.0  # ...px down a px across, to hit it there
        # puffs of smoke where it hit the floor: [x, age]
        self.bursts = []

    def _throw(self):
        super()._throw()
        if self.low and self.hero_x is not None:
            # aimed so its nearest drawn edge comes down MAGIC_CLEAR short of his
            hand, start = self.shots[-1][0], self.shots[-1][1]
            if self.dir < 0:
                target = self.hero_x + 15 + MAGIC_CLEAR - MAGIC_ART[0]
            else:
                target = self.hero_x + 1 - MAGIC_CLEAR - MAGIC_ART[1]
            self.drop = (start - MAGIC_BURST) / max(abs(hand - target), 1.0)

    def shot_hits(self, sx, slift, hx, hlift, hh):
        # (any of its drawing: the square its shapes circle in)
        return (
            sx + MAGIC_ART[0] < hx + 14
            and sx + MAGIC_ART[1] > hx + 2
            and slift < hlift + hh
            and slift + MAGIC_BOX > hlift
        )

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Fades in a little way off, facing him."""
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        hx, w = hero.x, frames["walk"][0].w
        # from the far end of the panel (casting at his feet), now and then, if he's over at the other
        far = float(W - w) if hx + 8 < W / 2 else 0.0
        if edge_gap(hx, far, w) >= MAGIC_FAR and random.random() < 0.5:
            e = cls(
                kind, frames, faces_left, far, 1 if hx > far else -1, "magikoopa", tune=scene.tune
            )
            e.low = True
            return e
        spots = [
            x
            for x in (
                hx - SAFE_GAP - w - random.uniform(0, 6),
                hx + 16 + SAFE_GAP + random.uniform(0, 6),
            )
            if 0 <= x <= W - w
        ]
        if not spots:  # step over to one side first, then he comes
            scene.director.step_aside(kind, W - 16 if hx + 8 > W / 2 else 0)
            return None
        x = random.choice(spots)
        return cls(kind, frames, faces_left, x, 1 if hx > x else -1, "magikoopa", tune=scene.tune)

    def act(self, dt):
        self.timer += dt
        for b in self.bursts:
            b[1] += dt
        self.bursts = [
            b for b in self.bursts if b[1] < PUFF_FRAME * len(self.frames.get("smoke", ()))
        ]
        if self.low:
            speed = self.spec["shot"]["speed"]
            for sh in self.shots:
                sh[1] -= self.drop * speed * dt
                if sh[1] <= MAGIC_BURST:  # it hits the floor: gone in a puff
                    self.bursts.append([sh[0], 0.0])
            self.shots = [sh for sh in self.shots if sh[1] > MAGIC_BURST]
        if self.state == "appear" and self.timer >= self.setting("appear"):
            self.state, self.timer = "aim", 0.0
        elif self.state == "aim" and self.timer >= self.setting("aim_hold"):
            self.state, self.timer = "throw", 0.0
            self._throw()
        elif self.state == "throw" and self.timer >= self.setting("throw_hold"):
            self.timer = 0.0
            if self.plan == "stomp":
                # the hero comes for him
                self.state, self.still, self.walked = "walk", True, 999.0
            else:
                self.state = "vanish"
        elif self.state == "walk" and self.timer >= self.setting("wait"):
            self.state, self.timer, self.still = "vanish", 0.0, False

    def stomp(self):
        self.state, self.vy, self.flips, self.still = "fall", 0.0, True, False

    # With the star he runs at him from the moment he starts fading in. The game only lets
    # him be touched once he's all there (SMW: SubSprSpr_MarioSpr runs in his aiming state,
    # CODE_01BE6E, not while he fades in or out), and then the star knocks him flipped and
    # falling, as any other (a cape spin's the same); caught before he casts, no magic.
    def star_prey(self, current=True):
        if not current:
            return False
        return self.on_screen and self.state in ("appear", "aim", "throw", "walk")

    @property
    def star_touchable(self):
        return self.state in ("aim", "throw", "walk")

    @property
    def gone(self):
        if self.shots or self.bursts or self.state in ("drop", "appear", "aim", "windup", "throw"):
            return False
        if self.state == "vanish":
            return self.timer >= self.setting("appear") / 2
        return self.state == "fall" and self.lift < self.lift0 - 1

    @property
    def frame(self):
        if self.state in ("appear", "vanish"):
            seq = self.frames["appear"]
            f = min(
                self.timer
                / (
                    self.setting("appear") if self.state == "appear" else self.setting("appear") / 2
                ),
                1.0,
            )
            f = f if self.state == "appear" else 1 - f  # (SMW: fades out in half the time)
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

    BEHAVIORS = ("chuck",)
    FRAMES = (
        Frames("run", "charging on and off", many=True),
        Frames("hold", "pitching: holding the ball", many=False),
        Frames("windup", "pitching: winding up", many=False),
        Frames("throw", "pitching: throwing", many=False),
        Frames("hold_r", "holding the ball, facing the other way", many=False),
        Frames("windup_r", "winding up, facing the other way", many=False),
        Frames("throw_r", "throwing, facing the other way", many=False),
        Frames("clap", "hopping and clapping: crouched, in the air, clapping", many=True),
        Frames("punt", "punting: set, then kicking", many=True),
        Frames("look", "looking round, his head sweeping one way and back", many=True),
        Frames("football", "the football", many=True),
        Frames("kick_star", "the star where his foot meets the football", many=True),
    )
    WATCHED = ("appear", "aim", "windup", "throw", "leave", "clap", "punt", "kick", "look")
    # Clappin' Chuck: little hops, and now and then a high one, clapping at the top (the
    # game: when Mario's well above him). Puntin' Chuck: kicks a football that bounces
    # clean over the hero. Lookout Chuck: stands looking round.
    SETTINGS = (
        *THROWING,
        Setting("speed", slowed(90), "px/s", "charging in, and back off"),
        Setting("windup", 0.25, "s", "he winds up before pitching", game=PANEL),
        Setting("clap_every", 32, "frames", "from one little hop to the next"),
        Setting("clap_hop", game_rise(0x10, 3), "px", "a little hop"),
        Setting(
            "clap_jump",
            game_rise(0x40, 3),
            "px",
            "his high hop, clapping (as high as keeps him on the panel)",
        ),
        Setting("clap_rounds", (2, 3), "", "times he hops twice then claps", game=PANEL),
        Setting("punt_every", frames(128), "s", "between kicks"),
        Setting("punt_kick", 0.35, "s", "in his kick pose", game=PANEL),
        Setting("punts", (1, 2), "", "footballs he kicks", game=PANEL),
        Setting("look_sweep", frames(44), "s", "for his head to go across"),
        Setting("look_time", (frames(64), frames(127)), "s", "he stands looking round"),
    )

    def start(self):
        self.state, self.timer = "appear", 0.0
        self.plan = random.choice(("stomp", "vanish"))  # (the scene picks his plan)
        self.balls = []  # footballs: [age, path]
        self.clapping = False

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Charging in from off the side further from him, to stop at its edge."""
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        scene.director.pending = None
        hx, w = hero.x, frames["walk"][0].w
        left = scene.stage.from_left(hx)
        if (hx if left else W - 16 - hx) < w + SAFE_GAP:
            # step over towards the other side first, then he comes
            scene.director.step_aside(kind, W - 16 if left else 0)
            return None
        x, d = (-float(w), 1) if left else (float(W), -1)
        e = cls(kind, frames, False, x, d, "chuck", tune=scene.tune)
        e.target_x = 0.0 if left else float(W - w)
        # pitching, hopping and clapping, punting footballs, or just looking round;
        # punting only with the hero over at the far edge, for the ball to clear him
        e.plan = scene.director.chuck_plan or random.choice(("pitch", "clap", "pass", "lookout"))
        scene.director.chuck_plan = None
        far = W - 16 if left else 0
        if WIDER:  # (or as near it as he can get)
            far = clamp(far, hero.stand_min, hero.stand_max)
        if e.plan == "pass" and abs(hx - far) > 1:
            scene.director.chuck_plan = "pass"
            scene.director.step_aside(kind, float(far))
            return None
        return e

    @property
    def v(self):
        if self.state == "appear":
            return self.dir * self.setting("speed")  # charging in
        if self.state == "leave":
            return -self.dir * self.setting("speed")  # turned round, charging off the way he came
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
            if (self.x - self.target_x) * self.dir >= 0:  # in: he stops, and does his thing
                self.x, self.timer = self.target_x, 0.0
                self.state = {"clap": "clap", "pass": "punt", "lookout": "look"}.get(
                    self.plan, "aim"
                )
                self.rounds = random.randint(*self.setting("clap_rounds"))
                self.punts = random.randint(*self.setting("punts"))
                self.look_for = random.uniform(*self.setting("look_time"))
        elif self.state == "clap":
            # a round: two little hops, then a high one with a clap at the top
            high, every, clap_hop = (
                fit_height(self.setting("clap_jump"), self.height),
                self.setting("clap_every") / 60,
                self.setting("clap_hop"),
            )
            hop, jump = self.hop_time(clap_hop), self.hop_time(high)
            rnd = 2 * every + jump
            k, u = divmod(self.timer, rnd)
            if u < 2 * every:
                g = u % every
                self.lift, self.clapping = (clap_hop * arc(g / hop) if g < hop else 0.0), False
            else:
                f = (u - 2 * every) / jump
                self.lift, self.clapping = high * arc(f), f > 0.4
            if k >= self.rounds:
                self.state, self.timer, self.lift = "leave", 0.0, 0.0
        elif self.state == "punt":
            if self.timer >= self.setting("punt_every"):
                self.state, self.timer = "kick", 0.0
                self._punt()
        elif self.state == "kick":
            if self.timer >= self.setting("punt_kick"):
                self.punts -= 1
                self.state, self.timer = ("punt" if self.punts > 0 else "leave"), 0.0
        elif self.state == "look":
            if self.timer >= self.look_for:
                self.state, self.timer = "leave", 0.0
        elif self.state == "aim" and self.timer >= self.setting("aim_hold"):
            self.state, self.timer = "windup", 0.0
        elif self.state == "windup" and self.timer >= self.setting("windup"):
            self.state, self.timer = "throw", 0.0
            self._throw()
        elif self.state == "throw" and self.timer >= self.setting("throw_hold"):
            self.timer = 0.0
            count = self.spec["shot"].get("count", 1)
            # (SMW: 2, 4, 5 or 6 a volley, by where it's placed)
            if isinstance(count, list):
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
            # (SMW: charging, a step every 2 frames)
            return run[int(self.anim / frames(2)) % len(run)]
        if self.state == "clap" and "clap" in self.frames:
            return self.frames["clap"][2 if self.clapping else 1 if self.lift > 0.5 else 0]
        if self.state in ("punt", "kick") and "punt" in self.frames:
            return self.frames["punt"][1 if self.state == "kick" else 0]
        if self.state == "look" and "look" in self.frames:
            look = self.frames["look"]  # his head sweeping one way and back
            f = (self.timer / self.setting("look_sweep")) % 2
            f = f if f < 1 else 2 - f
            return look[min(int(f * len(look)), len(look) - 1)]
        side = "_r" if self.dir > 0 else ""
        pose = {"windup": "windup", "throw": "throw"}.get(self.state, "hold")
        return self.frames[pose + side][0]

    def _draw_behind(self, img):
        for age, (path, _) in self.balls:
            # a football, tumbling end over end as it bounces along
            ball = self.frames["football"]
            bx, blift = path(age)
            bim = ball.get(int(age / 0.15) % 2 == 1)
            img.paste(bim, (round(bx), round(GROUND_Y - blift - ball.h)), bim)
        if self.state == "kick" and self.timer < 0.15 and "kick_star" in self.frames:
            ks = self.frames["kick_star"]
            kim = ks.get()
            fx = self.x + (self.frames["walk"][0].w - 6 if self.dir > 0 else -10)
            img.paste(kim, (round(fx), GROUND_Y - ks.h - 2), kim)

    def _flipped(self):
        # the sheet has him both ways, but not running (facing left)
        if self.state == "leave" and "run" in self.frames:
            return -self.dir > 0  # off the way he came
        if self.state in ("appear", "punt", "kick") and "run" in self.frames:
            # (charging in, or punting, facing him: those face left)
            return self.dir > 0
        return False
