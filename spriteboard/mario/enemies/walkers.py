"""Things on foot coming at the hero to be stomped: plain walkers (Goombas, Koopas,
Rexes, Spinies...), the Dry Bones that falls apart (and throws bones), and the
Monty Mole that bursts out of the ground."""

import math
import random

from ...scene import GROUND_Y, W
from ..common import (
    SAFE_GAP,
    arc,
    edge_gap,
    fit_height,
    frames,
    game_rise,
    launch,
    slowed,
)
from ..dodge import GAME_FRAME, Body
from ..settings import PANEL, Frames, Setting, Tune
from .base import SKIP, THROWING, Enemy, arrive_a_way_off

MOLE_DIRT_UP = (11, 4)  # px the bits of dirt fly up: the upper pair, the lower pair (the panel's)


class OnFoot(Body):
    """Something on foot coming at him: where it is, walking on at its speed for as long as
    the dodge looks ahead (a Body only goes on that long for ones that stop soon)."""

    def box(self, t=0.0):
        return self.x + self.vx * t, self.lift, self.w, self.h


class Walker(Enemy):
    """A walker (Goomba, Koopa, Rex, Spiny...): on from a side, across, and off. What a
    stomp does to it comes from its frames and theme entry (a shell, flipped, squashed
    small, or spiky: not at all)."""

    BEHAVIORS = ("walk",)
    FLAGS = (
        Setting(
            "stomped",
            None,
            "choice",
            "what a stomp does, if not what its frames say (squished flat, or into its shell if it has a shell group): knocked out and dropped (fall), flipped on its back (flip, a Galoomba), or squashed small (shrink, a Rex)",
            options=("fall", "flip", "shrink"),
        ),
        Setting(
            "spiky",
            False,
            "flag",
            "it can't be stomped (a Spiny): he spin-jumps off it, or waits for it to pass",
        ),
        Setting(
            "edges",
            "walk_off",
            "choice",
            "at the end of the floor (a drop past it): walks off and falls, or "
            "turns back (a red Koopa, in every game)",
            options=("walk_off", "turn"),
        ),
    )
    ON_FOOT = True
    DIFFERS = (
        "Its feet step at the game's rate while it goes about 4.3 times slower, so it takes smaller steps.",
    )
    SETTINGS = (
        Setting(
            "speed",
            Tune("ENEMY_SPEED"),
            "px/s",
            "across, walking (SMW's blue and yellow Koopas and its "
            "Bob-ombs are quicker: 45 px/s in the game)",
        ),
    )

    def start(self):
        self.speed = self.setting("speed")

    # (for the hero's dodge, when he can't spin-jump a Spiny: he hops it, or lets it by)
    keep_away = SAFE_GAP

    def threats(self):
        return [OnFoot(self.x, self.lift, self.frame.w, self.height, self.v)]

    def mind_the_edge(self):
        """Walking (or a shell sliding) past the end of the floor, its middle over the
        drop: over it goes, falling (as in the game), or a red Koopa turns back."""
        if (
            self.dropping
            or self.still
            or self.lift != 0
            or self.state not in ("walk", "slide", "rebuilt")
        ):
            return
        x0, x1 = self.floor
        w = self.frames["walk"][0].w
        mid = self.x + w / 2
        if x0 <= mid <= x1:
            return
        if self.state == "walk" and self.setting("edges") == "turn":
            self.dir = 1 if mid < x0 else -1
            self.x = (x0 if mid < x0 else x1) - w / 2
        else:
            self.dropping, self.vy = True, 0.0

    @classmethod
    def sync_rank(cls, behavior):
        return 0  # the first choice for the minute

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        # From whichever side makes for a short, sure approach. He takes off
        # takeoff_gap px short of it (left edge to left edge: that plus its width,
        # or his), from where his run speed in the air lands him on it.
        hero = scene.hero
        hx, h, ew = hero.x, frames["walk"][0].h, frames["walk"][0].w
        speed = cls.setting_in(frames, scene.tune, "speed") * (
            scene.tune.WATER_PACE if scene.enemies_wet else 1
        )
        gap = hero.takeoff_gap(h, ew, speed)

        def takeoff(side):
            return gap + (ew if side < 0 else 16)

        sides = [(-1, hx + ew), (1, W - hx)]  # (side, left edges apart at spawn)
        # (only from a side with floor: the other's a drop)
        x0, x1 = scene.stage.ground
        floored = [sd for sd in sides if (x0 == -math.inf if sd[0] < 0 else x1 == math.inf)]
        if floored and len(floored) < len(sides):
            sd = floored[0]
            if sd[1] < takeoff(sd[0]) + 10:
                # too near that side for it to come in and be landed on: he goes over
                # towards the drop first (as far as his walk goes)
                if hero.state == "idle":
                    hero.step_to(float(hero.hi if sd[0] < 0 else hero.lo))
                return None
        sides = floored or sides

        # (and where he can get over its middle to come down on it: a wide one, a Mechakoopa,
        # coming from near him would be stomped half off the panel)
        def reach(side):
            return (
                hx + 16 + SAFE_GAP + (ew - 16) / 2 <= W - 12
                if side > 0
                else hx - SAFE_GAP - ew / 2 - 8 >= -4
            )

        ok = (
            [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10 and reach(sd[0])]
            or [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10]
            or sides
        )
        # not in by the side something's still walking off at
        leaving_by = {o.dir for o in scene.walking_off if -o.frame.w < o.x < W}
        ok = [sd for sd in ok if sd[0] not in leaving_by] or ok
        side, dist = min(ok, key=lambda sd: sd[1])
        if frames["_spec"].get("spiky"):
            # A Spiny (a level with nothing else): he comes down off its back behind it, so it
            # comes all the way across from the far side, with him over at the near edge first.
            if x0 > -math.inf or x1 < math.inf:
                # (not with a drop at one side: the clock comes late)
                return SKIP
            edge = -4.0 if hx + 8 < W / 2 else W - 12.0
            if abs(hx - edge) > 0.5:
                if hero.state == "idle":
                    hero.step_to(edge)
                return None
            if hero.state == "idle":
                hero.timer = max(hero.timer, 0.5)  # there: he waits for it, not off wandering
            side, dist = (1, W - hx) if edge < 0 else (-1, hx + ew)
        lead = hero.contact_time(h) + (dist - takeoff(side)) / speed
        if left > lead:
            return None
        x, d = (-float(ew), 1) if side < 0 else (float(W), -1)  # (all of it off the side)
        return cls(kind, frames, faces_left, x, d, behavior, tune=scene.tune)


class DryBones(Walker):
    """A Dry Bones: stomped, it falls into a heap of bones, shakes, and gets up again
    (then walks off, harmless). Now and then one stops to throw a bone."""

    BEHAVIORS = ("bones",)
    FRAMES = (
        Frames("aim", "about to throw a bone", many=False),
        Frames("throw", "throwing it", many=False),
        Frames("collapse", "falling into a heap of bones, stomped", many=False),
        Frames("shake", "the heap shaking, about to get up", many=True),
        Frames("pile", "a heap of bones", many=False),
    )
    WATCHED = ("aim", "throw")
    SETTINGS = (
        *THROWING,
        Setting(
            "heap_time", Tune("BONES_TIME"), "s", "it lies in a heap, shakes and gets up again"
        ),
    )

    def response(self, hero):
        if self.state == "crumble":
            return "step_back"  # from the heap, so it can get up and go
        return super().response(hero)

    def star_prey(self, current=True):
        if current and self.state in ("crumble", "rebuilt") and self.on_screen and self.star_hits:
            return True
        if not current and self.state == "rebuilt" and self.on_screen:
            return True
        return super().star_prey(current)

    @property
    def heap(self):
        return self.state == "crumble"

    @property
    def done(self):
        return self.state == "rebuilt"

    def start(self):
        self.thrown_shot = False  # it's thrown its bone

    def act(self, dt):
        if "shot" in self.spec:
            self._update_bone_thrower(dt)
        if self.state == "crumble":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "rebuilt"  # back on its feet, and off it goes

    def _update_bone_thrower(self, dt):
        """Now and then, it stops a way off from the hero to throw a bone."""
        if (
            self.state == "walk"
            and not self.thrown_shot
            and not self.sync_at
            and self.on_screen
            and self.walked > 12
            and self.hero_x is not None
            and edge_gap(self.hero_x, self.x, self.frames["walk"][0].w) > SAFE_GAP + 8
        ):
            self.thrown_shot = True
            if random.random() < self.spec["shot"].get("chance", 1):
                self._face_hero()
                self.state, self.timer = "aim", 0.0
        elif self.state == "aim":
            self.timer += dt
            if self.timer >= self.setting("aim_hold"):
                self.state, self.timer = "throw", 0.0
                self._throw()
        elif self.state == "throw":
            self.timer += dt
            if self.timer >= self.setting("throw_hold"):
                self.state = "walk"

    def stomp(self):
        self.state, self.timer = "crumble", self.setting("heap_time")

    @property
    def frame(self):
        if self.state in ("aim", "throw"):
            return self.frames[self.state]
        if self.state == "crumble":
            # falling apart, a heap of bones, a shake, and pulling itself together
            t = self.setting("heap_time") - self.timer
            if t < 0.25 or self.timer < 0.25:
                return self.frames["collapse"]
            if self.timer < 1.25:
                shake = self.frames["shake"]
                return shake[int(self.timer / 0.12) % len(shake)]
            return self.frames["pile"]
        return super().frame


class BonyBeetle(DryBones):
    """A Bony Beetle (SMW): walks like a Dry Bones, but doesn't throw; every so often it
    stops, stands, puts its spikes up (it can't be stomped then: he waits), and takes
    them down. Stomped otherwise, it falls apart."""

    BEHAVIORS = ("bonybeetle",)
    FRAMES = (
        Frames(
            "spikes",
            "standing still with its spikes: going up, then up (it can't be stomped then)",
            need=True,
            many=True,
        ),
    )
    WATCHED = ("spiky",)
    SETTINGS = (
        Setting(
            "spike_every",
            512,
            "frames",
            "walking, between one time it stops for its spikes and the next",
        ),
        Setting(
            "spikes",
            (48, 8, 96, 8),
            "frames",
            "stopped: standing, spikes going up, up, coming down",
        ),
    )

    def start(self):
        super().start()
        # s till it next puts its spikes up
        self.spike_in = random.uniform(1.0, frames(self.setting("spike_every")))

    def act(self, dt):
        super().act(dt)
        if self.state == "walk" and not self.still:
            self.spike_in -= dt
            # (only well away from him, and never one timed to the minute)
            if (
                self.spike_in <= 0
                and not self.sync_at
                and self.on_screen
                and self.hero_x is not None
                and edge_gap(self.hero_x, self.x, self.frames["walk"][0].w) > SAFE_GAP + 10
            ):
                self.state, self.timer = "spiky", 0.0
        elif self.state == "spiky":
            self.timer += dt
            if self.timer >= frames(sum(self.setting("spikes"))):
                self.state, self.spike_in = "walk", frames(self.setting("spike_every"))

    @property
    def frame(self):
        if self.state == "spiky":
            f, (stand, rise, up, _) = self.timer * 60, self.setting("spikes")
            if f < stand:
                return self.frames["walk"][0]
            return self.frames["spikes"][1 if stand + rise <= f < stand + rise + up else 0]
        return super().frame


class MontyMole(Enemy):
    """A Monty Mole (SMW) shakes the dirt, bursts out (bits of dirt flying) in a hop,
    then runs at the hero. It comes out of the ground (the game's ground kind: a
    mound of dirt shaking) or out of a wall (its ledge kind: a clod of dirt shaking
    a way up, which it leaps out of and down)."""

    BEHAVIORS = ("mole",)
    FRAMES = (
        Frames("dirt", "the mound of dirt shaking before it bursts out of the ground", many=True),
        Frames("out", "bursting out, in its hop", many=False),
        Frames("chunk", "bits of dirt flying as it bursts out", many=True),
        Frames(
            "wall",
            "the clod of dirt shaking before it bursts out of a wall (with this group it comes out of walls too)",
            many=True,
        ),
        Frames("wall_chunk", "bits flying from the wall (else its chunk)", many=True),
    )
    DIFFERS = ("Only the game's chasing kind; the one that hops along without chasing isn't used.",)
    WATCHED = ("emerge", "popout")
    SETTINGS = (
        Setting("gap", (26, 36), "px", "from him it comes up at", game=PANEL),
        Setting("dirt_time", frames(32), "s", "the dirt shakes before it bursts out"),
        Setting("dirt_anim", 16, "frames", "a frame of the dirt shaking"),
        Setting("pop", game_rise(0x50, 3), "px", "its hop out (as high as keeps it on the panel)"),
        Setting(
            "speed",
            slowed(90),
            "px/s",
            "running at him (the game's chasing kind, at its top speed)",
        ),
        Setting("anim", 4, "frames", "a step of its run"),
        Setting(
            "wall",
            0.6,
            "",
            "of the time it comes out of a wall (the levels it's in: 21 ledge ones to 14 in the ground)",
        ),
        Setting("wall_lift", (4, 6), "px", "the clod in the wall, up off the ground", game=PANEL),
        Setting(
            "wall_pop",
            4,
            "px",
            "its leap out of the wall, up before it drops (as high as keeps it on the panel)",
            game=PANEL,
        ),
    )

    def start(self):
        self.state, self.timer = "emerge", self.setting("dirt_time")
        self.chunks = []  # bits of dirt: [x, lift, vx, vy]
        self.wall = "wall" in self.frames and random.random() < self.setting("wall")
        if self.wall:
            lo, hi = self.setting("wall_lift")
            self.lift = float(random.randint(int(lo), int(hi)))

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        """Up out of the ground a way off from him, facing him."""
        return arrive_a_way_off(
            cls,
            scene,
            kind,
            frames,
            faces_left,
            behavior,
            cls.setting_in(frames, scene.tune, "gap"),
        )

    def act(self, dt):
        for c in self.chunks:
            c[0] += c[2] * dt
            c[3] = self.fall(c[3], dt)
            c[1] += c[3] * dt
        self.chunks = [c for c in self.chunks if c[1] > -8]
        if self.state == "emerge":
            self.timer -= dt
            if self.timer <= 0:
                # out it bursts, bits of dirt flying, facing him
                self.state, self.t = "popout", 0.0
                cx = self.x + 4
                upper, lower = (launch(up, self.gravity) for up in MOLE_DIRT_UP)
                if self.wall:
                    # out of the clod: its bits burst from where it was, and it leaps down
                    self.vy = launch(
                        fit_height(self.setting("wall_pop"), self.height, self.lift), self.gravity
                    )
                    upper, lower = upper, upper * 0.6
                self.chunks = [
                    [cx + ox, self.lift + (8.0 if self.wall else 4.0) + oy, vx, vy]
                    for ox, oy, vx, vy in (
                        (-2, 4, -12, upper),
                        (6, 4, 12, upper),
                        (-2, 0, -10, lower),
                        (6, 0, 10, lower),
                    )
                ]
                if self.hero_x is not None:
                    self.dir = 1 if self.hero_x > self.x else -1
        elif self.state == "popout" and self.wall:
            self.vy = self.fall(self.vy, dt)
            self.lift += self.vy * dt
            if self.lift <= 0 and self.vy < 0:
                self.state, self.lift, self.vy, self.speed, self.walked = (
                    "walk",
                    0.0,
                    0.0,
                    self.setting("speed"),
                    999.0,
                )
        elif self.state == "popout":
            self.t += dt
            high = fit_height(self.setting("pop"), self.height)
            f = min(self.t / self.hop_time(high), 1.0)
            self.lift = high * arc(f)
            if f >= 1:
                self.state, self.lift, self.speed, self.walked = (
                    "walk",
                    0.0,
                    self.setting("speed"),
                    999.0,
                )

    @property
    def frame(self):
        if self.state == "emerge":
            dirt = self.frames["wall" if self.wall else "dirt"]
            return dirt[int(self.anim / frames(self.setting("dirt_anim"))) % len(dirt)]
        if self.state == "popout":
            return self.frames["out"]
        if self.state == "walk":
            walk = self.frames["walk"]
            return walk[int(self.anim / self.step_time) % len(walk)]
        return super().frame

    def _draw_behind(self, img):
        for cx, clift, cvx, _ in self.chunks:
            # its dirt flying
            ch = self.frames["wall_chunk" if self.wall and "wall_chunk" in self.frames else "chunk"]
            cim = ch.get(cvx < 0)
            img.paste(cim, (round(cx), round(GROUND_Y - clift - ch.h)), cim)


class LilSparky(Enemy):
    """A Lil Sparky (SMW, sprite A5) crawling along the floor at him and on past; it
    can't be stomped, so he hops it as it comes (as a Rocky Wrench's wrench)."""

    BEHAVIORS = ("sparky",)
    WATCHED = ("crawl",)
    SETTINGS = (
        Setting(
            "speed",
            30.0,
            "px/s",
            "along the floor",
            game=slowed(60),
            why="at the game's 1 px a frame slowed, it's under him longer than any hop keeps him up",
        ),
    )
    DIFFERS = (
        "It comes along the floor only where the floor goes right across; in the game it "
        "follows the floor's edges round, down walls and under ledges.",
    )

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        if scene.stage.ground != (-math.inf, math.inf):
            scene.director.try_later()  # (no floor right across: it'd go down a gap)
            return None
        scene.director.pending = None
        w = frames["walk"][0].w
        d = 1 if hero.x + 8 > W / 2 else -1  # (from the side away from him)
        return cls(
            kind, frames, faces_left, -float(w) if d > 0 else float(W), d, behavior, tune=scene.tune
        )

    def start(self):
        self.state = "crawl"

    @property
    def v(self):
        return self.dir * self.setting("speed") if self.state == "crawl" else 0.0

    @property
    def wrench_threat(self):
        from .risers import Thrown

        f = self.frame
        x0, y0, x1, y1 = f.image.getbbox() or (0, 0, f.w, f.h)  # (its art, not its cell)
        if self._flipped():
            x0, x1 = f.w - x1, f.w - x0  # (drawn mirrored)
        return Thrown(self.x + x0, self.v, float(f.h - y1), x1 - x0, y1 - y0)

    def stomp(self):
        return  # (it can't be)


# A Ninji's hops (SMW, sprite 51; SMWDisX NinjiSpeedY): up at 48, 64, 80 and 48/16 px a
# frame in turn, under the sprites' gravity, waiting 96 frames on the ground between.
NINJI_HOPS = (0x30, 0x40, 0x50, 0x30)


class Ninji(Enemy):
    """A Ninji (SMW) hopping in from the side, then hopping in place a little way off him
    while he watches; between hops he stomps it, and it drops away."""

    BEHAVIORS = ("ninji",)
    WATCHED = ("enter", "hop")
    SETTINGS = (
        Setting("wait", 96, "frames", "on the ground between hops"),
        Setting("step", 12, "px", "across each hop as it comes in", game=PANEL),
        Setting("rest", 0.35, "s", "between its hops coming in", game=PANEL),
        Setting(
            "hops", (1, 2), "", "how many times it hops in place before he goes for it", game=PANEL
        ),
        Setting("gap", (18, 28), "px", "how far off him it stops", game=PANEL),
    )
    DIFFERS = (
        "It hops in from the side, a little way across each hop; in the game it hops in "
        "place where it is, and never moves across.",
        "Each hop goes only as high as keeps it on the panel.",
    )

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        hero = scene.hero
        if hero.state != "idle":
            scene.director.hold(kind)
            return None
        w = frames["walk"][0].w
        d = 1 if hero.x + 8 > W / 2 else -1  # (from the side away from him)
        room = hero.x if d > 0 else W - (hero.x + 16)
        x0, x1 = scene.stage.ground
        if x0 > -w or x1 < W + w:
            scene.director.try_later()  # (a gap it'd hop into)
            return None
        if room < 18 + w:
            scene.director.step_aside(kind, 4.0 if d < 0 else W - 20.0)  # (room for it first)
            return None
        scene.director.pending = None
        return cls(
            kind, frames, faces_left, -float(w) if d > 0 else float(W), d, behavior, tune=scene.tune
        )

    def start(self):
        self.state, self.still = "enter", True
        self.gap = random.uniform(*self.setting("gap"))
        self.hops_left = random.randint(*self.setting("hops"))
        self.n = 0  # hops so far (which of NINJI_HOPS is next)
        self.air = None  # (s into this hop, its height, its length in s)
        self.timer = 0.0

    def _hop(self):
        g = self.tune.GRAVITY
        h = fit_height(game_rise(NINJI_HOPS[self.n % len(NINJI_HOPS)], 3), self.height)
        self.n += 1
        self.air = [0.0, h, 2 * launch(h, g) / g]

    @property
    def v(self):
        if self.state == "enter" and self.air is not None:
            return self.dir * self.setting("step") / self.air[2]
        return 0.0

    def act(self, dt):
        if self.state not in ("enter", "hop"):
            return
        if self.air is not None:
            self.air[0] += dt
            t, h, T = self.air
            if t < T:
                self.lift = max(
                    0.0, launch(h, self.tune.GRAVITY) * t - self.tune.GRAVITY * t * t / 2
                )
                return
            self.lift, self.air, self.timer = 0.0, None, 0.0
            if self.state == "enter" and self.hero_x is not None:
                w = self.frames["walk"][0].w
                on = 0 <= self.x <= W - w  # (all of it on the panel)
                if on and edge_gap(self.hero_x, self.x, w) <= self.gap + self.setting("step"):
                    self.state = "hop"
            elif self.state == "hop":
                self.hops_left -= 1
                if self.hops_left <= 0:
                    self.state, self.walked = "walk", 999.0  # (waits there: he goes for it)
            return
        self.timer += dt
        wait = self.setting("rest") if self.state == "enter" else self.setting("wait") * GAME_FRAME
        if self.timer >= wait:
            self._hop()

    @property
    def frame(self):
        if self.state in ("squished", "puff", "boom"):
            return super().frame
        walk = self.frames["walk"]
        rising = self.air is not None and self.air[0] < self.air[2] / 2
        return walk[0] if rising or len(walk) < 2 else walk[1]

    def stomp(self):
        self.state, self.vy, self.flips, self.still, self.air = "fall", 0.0, True, False, None
