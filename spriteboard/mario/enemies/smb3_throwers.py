"""SMB3's other enemies on foot that throw things: Spike, the Buster Beetle and the walking Ptooie."""

import math
import random

from PIL import ImageOps

from ...scene import GROUND_Y, W
from ...sprites import pixels
from ..common import (
    art_height,
    edge_gap,
    frames,
    slowed,
)
from ..dodge import (
    ACROSS,
    BODY_AHEAD,
    GAME_FRAME,
    HOPS,
    Body,
    Missile,
    gf,
    simulate,
    to_panel,
)
from ..settings import PANEL, Frames, Setting
from .base import PUFF_FRAME
from .thrower import Thrower, ThrowsThenWalks

# Spike's ball flies this high off the floor: clear of small Mario's head by a px (the game: 14,
# which its hit boxes let pass over him; small Mario can't duck)
BALL_LIFT = 16
# His pull, by the frames left of it (the game's timer, 58 down): the game's tables (PRG002
# Spike_Frames, by timer / 4, and Spike_XOff / Spike_YOff, by timer / 2). Frames: 2 and 3 his
# "pull" frames, head back; 4 his "throw" frame, upright. Ball: px across (towards his back)
# and up from behind his head (at 0 it's hidden behind him).
SPIKE_FRAMES = (4, 4, 4, 4, 4, 2, 2, 3, 3, 3, 3, 2, 2, 2, 2)
SPIKE_XOFF = (0, 2, 3, 2, 1) + (0,) * 25
SPIKE_YOFF = (0, 12, 12, 12, 12, 12, 12, 14, 16, 17, 18, 18, 17, 16, 14, 12, 10, 7, 4, 1) + (
    0,
) * 10


class Spike(ThrowsThenWalks):
    """Spike (SMB3): stops a way off, brings a spike ball up out of his mouth (58 frames) and
    throws it, level; a ball or two, then comes at him to be stomped."""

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
        "His ball flies just over small Mario's head: 2 px higher than the game's (3 over "
        "SMB1's Mario, a px taller); a bigger hero ducks it.",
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
        if self.state == "enter" and self.hero is not None and self.on_screen:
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
                        self.state, self.pull_t, self.walked = "walk", None, 999.0
                else:
                    # holds it up till he can get out of its way (the game's: timer back to 2)
                    self.pull_t = gf(self.setting("pull") - 2)
        elif self.state == "throw":
            self.timer += dt
            if self.timer >= gf(8):
                self.state, self.pull_t = "aim", 0.0

    def _ball(self):
        f = self.frames["ball"][0]
        x = self.x + (self.frame.w / 2) - f.w / 2
        speed = self.setting("ball_speed") * self.dir
        # just over a small hero's head (SMB1's is a px taller than SMB3's); a big one ducks it
        stand = art_height(self.hero.look.stand) if self.hero else BALL_LIFT - 1
        lift = stand + 1 if stand < BALL_LIFT + 2 else BALL_LIFT
        pts = [(x + speed / 16 * ACROSS * n, lift) for n in range(400)]
        return Missile(pts, f.w - 2, f.h - 2, "ball", frames(4))

    def _timer(self):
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
            return self.frames["walk"][0]
        return super().frame

    def _body(self):
        if self.state != "walk":
            return super()._body()
        # done throwing, it walks at him for good: as far as it gets while he's up in his highest
        # hop (a floaty one, SMB1's, is up longer)
        h = self.hero
        up = h.jump_of(max(HOPS) + h.clearance).time if h else BODY_AHEAD
        return Body(self.x, self.lift, self.frame.w, self.height, self.v, 1, max(up, BODY_AHEAD))

    def _draw_behind(self, img):
        super()._draw_behind(img)
        if self.state == "aim":
            i = min(self._timer() >> 1, len(SPIKE_YOFF) - 1)
            if SPIKE_YOFF[i]:
                f = self.frames["ball"][0]
                im = f.get()
                x = self.x + (self.frame.w - f.w) / 2 - self.dir * SPIKE_XOFF[i]
                img.paste(im, (round(x), round(self.top_y + 1 - SPIKE_YOFF[i])), im)


LAND_SHORT = 6
# The thrown block's green and white in each of the four sprite palettes it flashes through,
# as the sheet has them: 0 Mario's, 1 a Cheep Cheep's, 2 its own, 3 the Buster Beetle's.
_GREEN, _WHITE = (92, 228, 48), (255, 255, 255)
BLOCK_PALETTES = (
    {_GREEN: (181, 49, 32), _WHITE: (255, 204, 197)},
    {_GREEN: (181, 49, 32), _WHITE: (255, 255, 255)},
    {},
    {_GREEN: (234, 158, 34), _WHITE: (255, 204, 197)},
)


class BusterBeetle(ThrowsThenWalks):
    """A Buster Beetle (SMB3): throws an ice block that arcs down and slides along the floor
    for him to hop, then comes at him to be stomped."""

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
        """On from the far side, with him over at the other edge: its block comes down short
        of him (the game's throw goes ~37 px here)."""
        hero = scene.hero
        if hero.state == "idle":
            far = hero.stand_max if scene.stage.from_left(hero.x) else hero.stand_min
            if abs(hero.x - far) > 0.5:
                scene.director.step_aside(kind, float(far))
                return None
        return cls.from_far_side(scene, kind, frames, faces_left, behavior, 40)

    def _ready(self):
        """Whether it's in far enough to throw: its block will come down LAND_SHORT px short of him
        (so it slides at him, for him to hop), as far in as that allows."""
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
            self.state, self.walked = "walk", 999.0

    def _block(self):
        """The ice block: from over its head, out at 3 px a frame and up at 3, falling as things do
        (3/16 a frame), then sliding along the floor at a kicked shell's 3 px a frame."""
        f = self.frames["block"]
        d = self.dir
        x0 = self.x + (self.frame.w - f.w) / 2
        pts = simulate(0, self.height, 0x30 * d, 0x30, 3, 400, cap=0x40, floor=0, bounce=0)
        return Missile(to_panel(pts, x0, pts[0][1]), f.w - 4, f.h - 2, "block", 1.0)

    @property
    def frame(self):
        if self.state in ("aim", "throw") and self.carrying and "throw" in self.frames:
            return self.frames["throw"][0]
        if self.state == "throw":
            return self.frames["walk"][0]
        return super().frame

    def _missile_image(self, m, f):
        # thrown, the block flashes through the four palettes, one every 2 frames (the game's
        # color cycle, from the frame counter / 2)
        k = int(m.age / gf(2)) % len(BLOCK_PALETTES)
        key = (k, m.flip)
        cache = self.__dict__.setdefault("_block_ims", {})
        if key not in cache:
            swap = BLOCK_PALETTES[k]
            im = f.get(m.flip).copy()
            im.putdata([swap.get(p[:3], p[:3]) + p[3:] if p[3] else p for p in pixels(im)])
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

    def stomp(self):
        self.carrying = False
        super().stomp()


# its ball's height over its head, drawn this much of the game's (up to 120 px)
BALL_SHOWN = 0.3


class Ptooie(Thrower):
    """A walking Ptooie (SMB3): a Piranha Plant on its leaves, blowing its spike ball up and
    catching it: a big blow goes off the top of the panel, a short one doesn't. It paces as
    it blows (SMB3's turns about every 32 frames for 128, then walks on 128: prg002:3027-3035).
    It can't be stomped, so he keeps clear."""

    BEHAVIORS = ("ptooie",)
    FRAMES = (
        Frames("head", "its head: mouth shut, then open", need=True, many=True),
        Frames("ball", "the spike ball it blows, spinning", need=True, many=True),
    )
    DIFFERS = (
        "Its ball goes up 0.3 as high as the game's. A 64x32 panel ends just over its head, so only a "
        "taller one shows it.",
        "Its pacing is kept to its own bit of the panel (from its side to `roam` px past where it "
        "stopped, and clear of him): it turns back there too, as the game's does at a wall.",
    )
    LONG = False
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

    frame_n = 0  # game frames it's been about
    below = 0  # px of clear rows under its leaves, as they're drawn

    def start(self):
        super().start()
        self.ball = 12.0
        self.blow = 0
        self.ticks = 0.0
        self.about = random.uniform(*self.setting("about"))
        self.stop = None
        self.stroll = 0
        self.entropy = random.randrange(256)  # (the game's Entropy_BySlot)
        leaves = self.frame.image.getbbox() or (0, 0, 0, self.frame.h)
        self.below = self.frame.h - leaves[3]
        self.height = leaves[3] - leaves[1] + self.frames["head"][0].h

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        e = cls.from_far_side(scene, kind, frames, faces_left, behavior, 44)
        if e is not None:
            inn = random.uniform(*e.setting("in"))
            right = W if scene.stage.ground[1] == math.inf else scene.stage.ground[1]
            e.stop = inn if e.dir > 0 else right - e.frame.w - inn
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
        """Where it paces: from its own side of the panel to `roam` px past where it stopped,
        never nearer him than he keeps from it."""
        w = self.frame.w
        gap = self.setting("keep_away") + 2
        if self.dir > 0:
            hi = self.stop + self.setting("roam")
            if self.hero_x is not None:
                hi = min(hi, self.hero_x - gap - w)
            x0, x1 = self.floor
            right = W if x1 == math.inf else x1
            return (0.0 if x0 == -math.inf else max(0.0, x0)), min(hi, right - w)
        lo = self.stop - self.setting("roam")
        if self.hero_x is not None:
            lo = max(lo, self.hero_x + 16 + gap)
        x0, x1 = self.floor
        right = W if x1 == math.inf else x1
        return max(lo, 0.0 if x0 == -math.inf else x0), right - w

    def act(self, dt):
        if self.state == "puff":
            return
        self.timer += dt
        if self.state == "enter" and (self.x - self.stop) * self.dir >= 0:
            self.state, self.timer, self.stroll = "juggle", 0.0, self.dir
        elif self.state == "juggle" and self.timer >= self.about and self.ball <= 13:
            self.state = "leave"
        if self.state == "juggle":
            lo, hi = self._pace_range()
            if (self.x >= hi and self.stroll > 0) or (self.x <= lo and self.stroll < 0):
                self.stroll = -self.stroll
        self.ticks += dt / GAME_FRAME
        while self.ticks >= 1:
            self.ticks -= 1
            self._tick()

    def _tick(self):
        self.frame_n += 1
        # (SMB3: it turns when its count, plus its slot's, & %10011111 is 0)
        if self.state == "juggle" and (self.frame_n + self.entropy) & 0x9F == 0:
            lo, hi = self._pace_range()
            if not (
                (self.x >= hi - 1 and self.stroll < 0) or (self.x <= lo + 1 and self.stroll > 0)
            ):
                self.stroll = -self.stroll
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
        return 1 + (self.ball - 12) * BALL_SHOWN

    @property
    def frame(self):
        if self.state == "puff":
            poof = self.frames["poof"]
            return poof[min(int(self.timer / PUFF_FRAME), len(poof) - 1)]
        return self.frames["walk"][0]

    @property
    def top_y(self):
        if self.state == "puff":
            return GROUND_Y - self.lift - (self.height + self.frame.h) / 2
        return GROUND_Y - self.lift - self.frame.h + self.below

    def _shown(self, im):
        if self.state == "puff" and int(self.timer / frames(2)) % 2:
            # (SMB3's poof death: upside down every 2 frames)
            return ImageOps.flip(im)
        return im

    def _flipped(self):
        # its leaves, stepping (SMB3: flips with the frame count every 8 frames, prg002:3037; it
        # never stops walking, but ours stands to blow, stepping on)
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
