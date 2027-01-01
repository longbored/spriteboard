"""What the enemies that throw things for him to dodge share (the Bros, Spike, the Buster Beetle,
Ptooie, Dino-Torch).

What they throw flies along paths worked out from the game (dodge.Missile); nothing is thrown
that he has no way out of (dodge.dodgeable). With the star, what he runs into puffs away
(the game's own puff, "games" -> "SMB3" -> "puff"), as does what's in the air once its thrower
is knocked out. Times go by the game's frames, GAME_FRAME s each.
"""

from PIL import ImageOps

from ...scene import GROUND_Y, W
from .. import dice
from ..common import (
    SAFE_GAP,
    art_height,
    frames,
)
from ..dodge import (
    GAME_FRAME,
    Body,
    dodgeable,
)
from ..settings import PANEL, Frames, Setting
from .base import PUFF_FRAME, Enemy, hold_if_busy, on_floor, own_tune

# s a Bro holds a throw for want of a way out before it stops throwing
REFUSED_LIMIT = 3.0


class Thrower(Enemy):
    """What the throwers share: what they've thrown (`missiles`), the hero's dodging of
    it, and a body that hurts him."""

    BEHAVIORS = ()
    FRAMES = (Frames("poof", "the puff it leaves, gone (else the game's own puff)", many=True),)
    LONG = True
    PLANS = ("stomp", "leave")  # done, it waits to be stomped, or walks off
    ON_FOOT = True
    come_under = False  # what it throws goes over him close to it: he comes in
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
        self.plan = dice.pick("plan", self.PLANS)
        self.state, self.timer = "enter", 0.0
        self.hero = None

    # --- for the hero ------------------------------------------------------------------
    def threats(self):
        """What would hurt him from here on: what it threw, and itself."""
        out = list(self.missiles)
        if self.state not in ("fall", "squished", "puff"):
            out.append(self._body())
        return out

    def hazards(self):
        """What would hurt him if he touched it now: (x, lift, w, h) each."""
        out = [m.box() for m in self.missiles if m.at() is not None]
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
            # a shot still on this panel but already past him is no reason to wait
            return "dodge" if self.shots_coming(hero) else ("go_for" if self.on_screen else "dodge")
        return None

    def shots_coming(self, hero):
        """Whether something it threw is still to pass him (it can still be on the panel after
        that)."""
        for m in self.missiles:
            p, q = m.at(), m.at(GAME_FRAME)
            if p is None:
                continue
            going = 1 if (q[0] if q else p[0]) >= p[0] else -1
            if going > 0 and p[0] <= hero.x + 14:
                return True
            if going < 0 and p[0] + m.w >= hero.x + 2:
                return True
        return False

    @property
    def in_view(self):
        return self.on_screen or any(
            m.at() is not None and -m.w < m.at()[0] < W for m in self.missiles
        )

    def can_throw(self, m):
        """Whether to let this one go now: he's on the floor, with a way out of it and the rest."""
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
        keep = []
        for m in self.missiles:
            p = m.at()
            if p is not None and (touching is None or touching(*m.box())):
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
            if int(age / frames(8)) % 2:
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
        if self.dropping:
            return self.lift < self.lift0 - 1
        return False

    def mind_the_edge(self):
        """On foot over a gap: it falls, as a walker does."""
        if (
            self.dropping
            or self.lift != 0
            or self.state not in ("enter", "pace", "walk", "leave", "aim", "throw", "juggle")
        ):
            return
        mid = self.x + self.frame.w / 2
        if not on_floor(self.floor, mid):
            self.dropping, self.vy = True, 0.0

    def stomp(self):
        # not squashed (the game's OA2_NOSHELLORSQUASH): killed, flipped over and off the bottom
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
        return f.get(m.flip)

    @classmethod
    def from_far_side(cls, scene, kind, frames, faces_left, behavior, room):
        """One walking on from the side further from him (he steps over first if there's
        no `room` px between him and that side)."""
        hero = scene.hero
        if hold_if_busy(scene, kind):
            return None
        w = frames["walk"][0].w
        left = scene.stage.from_left(hero.x)
        stands = hero.stand_stretches()
        widest = (
            max(stands, key=lambda s: s[1] - s[0]) if stands else (hero.stand_min, hero.stand_max)
        )
        if (
            hero.stand_max - hero.stand_min < room
            and widest[1] - widest[0] > hero.stand_max - hero.stand_min
        ):
            far = widest[1] if left else widest[0]
            scene.director.step_aside(kind, float(far))
            return None
        far = hero.far_stand(left)
        gap = hero.x - hero.stand_min if left else hero.stand_max - hero.x
        room = min(room, hero.stand_max - hero.stand_min)
        if gap < room:
            scene.director.step_aside(kind, float(far))
            return None
        scene.director.pending = None
        x, d = (-float(w), 1) if left else (float(W), -1)
        e = cls(kind, frames, faces_left, x, d, behavior, tune=own_tune(scene, frames))
        e.hero = hero
        return e

    @classmethod
    def takes(cls, spec, tune):
        return 14.0


class ThrowsThenWalks(Thrower):
    """One that's done throwing after a while and walks at him, to be stomped (Spike, the Buster
    Beetle)."""

    @property
    def gone(self):
        if self.state in ("enter", "aim", "throw") or self.missiles:
            return False
        return super().gone or (
            self.state == "walk" and (self.x < -self.frame.w - 1 or self.x > W + 1)
        )
