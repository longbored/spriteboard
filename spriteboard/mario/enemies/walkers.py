"""Things on foot coming at the hero to be stomped: plain walkers (Goombas, Koopas,
Rexes, Spinies...), the Dry Bones that falls apart (and throws bones), and the
Monty Mole that bursts out of the ground."""
import random

from ...scene import GROUND_Y, W
from ..common import arc, edge_gap, fit_height, frames, game_rise, launch, SAFE_GAP, slowed
from .base import AIM_HOLD, THROW_HOLD, Enemy, arrive_a_way_off

# A Monty Mole (SMW) shakes the dirt (32 frames, its two mound frames every 16), bursts
# out (the game's four brick bits fly) in a hop, then runs at the hero (SMW: up to 90 px/s).
MOLE_DIRT = 0.55
MOLE_DIRT_FRAME = frames(16)
MOLE_POP = game_rise(0x50, 3)   # 67 px, its hop out (SMW: 5 px a frame up; fit_height keeps it on the panel)
MOLE_DIRT_UP = (11, 4)  # px the bits of dirt fly up: the upper pair, the lower pair (the panel's)
MOLE_SPEED = slowed(90)   # 21
MOLE_GAP = (26, 36)   # px from him it comes up at


class Walker(Enemy):
    """A walker (Goomba, Koopa, Rex, Spiny...): on from a side, across, and off. What a
    stomp does to it comes from its frames and theme entry (a shell, flipped, squashed
    small, or spiky: not at all)."""
    BEHAVIOURS = ("walk",)
    ON_FOOT = True

    def start(self):
        if "speed" in self.spec:
            self.speed = self.spec["speed"]                   # a fast walker (SMW's blue and yellow Koopas, Bob-ombs)

    @classmethod
    def sync_rank(cls, behaviour):
        return 0                                  # the first choice for the minute

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behaviour, left):
        # From whichever side makes for a short, sure approach. He takes off
        # takeoff_gap px short of it (left edge to left edge: that plus its width,
        # or his), from where his run speed in the air lands him on it.
        hero = scene.hero
        hx, h, ew = hero.x, frames["walk"][0].h, frames["walk"][0].w
        speed = frames["_spec"].get("speed", scene.tune.ENEMY_SPEED) * (scene.tune.WATER_PACE if scene.underwater else 1)
        gap = hero.takeoff_gap(h, ew, speed)
        takeoff = lambda side: gap + (ew if side < 0 else 16)
        sides = [(-1, hx + ew), (1, W - hx)]               # (side, left edges apart at spawn)
        # (and where he can get over its middle to come down on it: a wide one, a Mechakoopa,
        # coming from near him would be stomped half off the panel)
        reach = lambda side: (hx + 16 + SAFE_GAP + (ew - 16) / 2 <= W - 12 if side > 0
                              else hx - SAFE_GAP - ew / 2 - 8 >= -4)
        ok = [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10 and reach(sd[0])] or \
             [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10] or sides
        # not in by the side something's still walking off at
        leaving_by = {o.dir for o in scene.walking_off if -o.frame.w < o.x < W}
        ok = [sd for sd in ok if sd[0] not in leaving_by] or ok
        side, dist = min(ok, key=lambda sd: sd[1])
        if frames["_spec"].get("spiky"):
            # A Spiny (a level with nothing else): he comes down off its back behind it, so it
            # comes all the way across from the far side, with him over at the near edge first.
            edge = -4.0 if hx + 8 < W / 2 else W - 12.0
            if abs(hx - edge) > 0.5:
                if hero.state == "idle":
                    hero.step_to(edge)
                return None
            if hero.state == "idle":
                hero.timer = max(hero.timer, 0.5)    # there: he waits for it, not off wandering
            side, dist = (1, W - hx) if edge < 0 else (-1, hx + ew)
        lead = scene.tune.contact_time(h, hero.clearance) + (dist - takeoff(side)) / speed
        if left > lead:
            return None
        x, d = (-float(ew), 1) if side < 0 else (float(W), -1)     # (all of it off the side)
        return cls(kind, frames, faces_left, x, d, behaviour, tune=scene.tune)


class DryBones(Walker):
    """A Dry Bones: stomped, it falls into a heap of bones, shakes, and gets up again
    (then walks off, harmless). Now and then one stops to throw a bone."""
    BEHAVIOURS = ("bones",)
    WATCHED = ("aim", "throw")

    def response(self, hero):
        if self.state == "crumble":
            return "step_back"                     # from the heap, so it can get up and go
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
        self.thrown_shot = False                              # it's thrown its bone

    def act(self, dt):
        if "shot" in self.spec:
            self._update_bone_thrower(dt)
        if self.state == "crumble":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "rebuilt"            # back on its feet, and off it goes

    def _update_bone_thrower(self, dt):
        """Now and then, it stops a way off from the hero to throw a bone."""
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

    def stomp(self):
        self.state, self.timer = "crumble", self.tune.BONES_TIME

    @property
    def frame(self):
        if self.state in ("aim", "throw"):
            return self.frames[self.state]
        if self.state == "crumble":
            # falling apart, a heap of bones, a shake, and pulling itself together
            t = self.tune.BONES_TIME - self.timer
            if t < 0.25 or self.timer < 0.25:
                return self.frames["collapse"]
            if self.timer < 1.25:
                shake = self.frames["shake"]
                return shake[int(self.timer / 0.12) % len(shake)]
            return self.frames["pile"]
        return super().frame


# A Bony Beetle (SMW): a Dry Bones that doesn't throw, but every 512 frames stops for
# 160: it stands 48, puts its spikes up over 8, holds them up 96 (it can't be stomped
# then: he waits), and takes them down over 8. Stomped otherwise, it falls apart.
BEETLE_EVERY = frames(512)
BEETLE_SPIKES = (48, 8, 96, 8)     # game frames: standing, spikes going up, up, coming down


class BonyBeetle(DryBones):
    """A Bony Beetle: walks like a Dry Bones; now and then stops and puts its spikes up."""
    BEHAVIOURS = ("bonybeetle",)
    WATCHED = ("spiky",)

    def start(self):
        super().start()
        self.spike_in = random.uniform(1.0, BEETLE_EVERY)   # s till it next puts its spikes up

    def act(self, dt):
        super().act(dt)
        if self.state == "walk" and not self.still:
            self.spike_in -= dt
            # (only well away from him, and never one timed to the minute)
            if (self.spike_in <= 0 and not self.sync_at and self.on_screen and self.hero_x is not None
                    and edge_gap(self.hero_x, self.x, self.frames["walk"][0].w) > SAFE_GAP + 10):
                self.state, self.timer = "spiky", 0.0
        elif self.state == "spiky":
            self.timer += dt
            if self.timer >= frames(sum(BEETLE_SPIKES)):
                self.state, self.spike_in = "walk", BEETLE_EVERY

    @property
    def frame(self):
        if self.state == "spiky":
            f, (stand, rise, up, _) = self.timer * 60, BEETLE_SPIKES
            if f < stand:
                return self.frames["walk"][0]
            return self.frames["spikes"][1 if stand + rise <= f < stand + rise + up else 0]
        return super().frame


class MontyMole(Enemy):
    """A Monty Mole (SMW) shakes the dirt, bursts out (bits of dirt flying) in a hop,
    then runs at the hero."""
    BEHAVIOURS = ("mole",)
    WATCHED = ("emerge", "popout")

    def start(self):
        self.state, self.timer = "emerge", MOLE_DIRT
        self.chunks = []                                      # bits of dirt: [x, lift, vx, vy]

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behaviour):
        """Up out of the ground a way off from him, facing him."""
        return arrive_a_way_off(cls, scene, kind, frames, faces_left, behaviour, MOLE_GAP)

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
                self.chunks = [[cx + ox, 4.0 + oy, vx, vy] for ox, oy, vx, vy in
                               ((-2, 4, -12, upper), (6, 4, 12, upper), (-2, 0, -10, lower), (6, 0, 10, lower))]
                if self.hero_x is not None:
                    self.dir = 1 if self.hero_x > self.x else -1
        elif self.state == "popout":
            self.t += dt
            high = fit_height(MOLE_POP, self.height)
            f = min(self.t / self.hop_time(high), 1.0)
            self.lift = high * arc(f)
            if f >= 1:
                self.state, self.lift, self.speed, self.walked = "walk", 0.0, MOLE_SPEED, 999.0

    @property
    def frame(self):
        if self.state == "emerge":
            dirt = self.frames["dirt"]
            return dirt[int(self.anim / MOLE_DIRT_FRAME) % len(dirt)]
        if self.state == "popout":
            return self.frames["out"]
        if self.state == "walk":
            walk = self.frames["walk"]
            return walk[int(self.anim / frames(4)) % len(walk)]     # (SMW: running, a step every 4 frames)
        return super().frame

    def _draw_behind(self, img, light):
        for cx, clift, cvx, _ in self.chunks:
            # its dirt flying
            ch = self.frames["chunk"]
            cim = ch.get(cvx < 0, light)
            img.paste(cim, (round(cx), round(GROUND_Y - clift - ch.h)), cim)

