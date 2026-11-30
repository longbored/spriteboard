"""The sprite scene: a cottage under the mountains, with weather, day and night.

`Scene.render(now, weather, dt)` advances the animation by dt real seconds and
returns a 64x32 RGB image. `now` is the (possibly simulated) local time, which
drives the sky, sun, moon and when the wanderer is out.
"""
import math
import random
from datetime import datetime, time as dtime, timedelta

from PIL import Image, ImageDraw

from . import astro, font, sprites as S
from .sheets import Look
from .weather import Weather

W, H = 64, 32
GROUND_Y = 25            # first ground row; sprites stand on row 24
HOUSE_X = 42
HOUSE_Y = GROUND_Y - 12
TREE_XS = (2, 57)
SNOWMAN_X = 30

SKY = {  # (top colour, horizon colour)
    "night": ((2, 3, 16), (12, 14, 40)),
    "dawn": ((48, 40, 110), (240, 130, 80)),
    "day": ((36, 104, 226), (140, 200, 255)),
    "dusk": ((50, 26, 96), (240, 96, 48)),
}
LIGHT = {"night": 0.45, "dawn": 0.8, "day": 1.0, "dusk": 0.75}
CLOUD_TINT = {
    "night": ((40, 40, 70), 0.75),
    "dawn": ((250, 160, 140), 0.35),
    "day": ((255, 255, 255), 0.0),
    "dusk": ((240, 120, 110), 0.4),
}
WINDOW_DARK = (54, 84, 130)
WINDOW_LIT = (255, 200, 80)
HOLIDAY_COLOURS = [(255, 40, 40), (40, 220, 60), (60, 120, 255), (255, 200, 30)]


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def scale(c, f):
    return tuple(int(v * f) for v in c)


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def _ridge(peaks, floor):
    """Mountain heights per column from (x, height, slope) peaks."""
    return [max([floor] + [h - abs(x - px) * s for px, h, s in peaks]) for x in range(W)]


# The Wasatch-ish skyline behind the cottage, and lower foothills in front.
FAR_RIDGE = _ridge([(4, 9, 0.8), (17, 13, 0.9), (28, 10, 0.7), (37, 14, 1.0),
                    (50, 11, 0.8), (61, 12, 0.9)], 4)
NEAR_RIDGE = _ridge([(10, 5, 0.4), (30, 4, 0.35), (52, 5, 0.45)], 2)
SNOWLINE = 11


class Sky:
    """Where the day is: named phase, blended colours and how bright things are."""

    def __init__(self, now, lat, lon, palette=SKY):
        SKY = palette
        prev_set, rise, set_, next_rise = astro.day_window(now, lat, lon)
        m = timedelta(minutes=1)
        keys = [
            (prev_set + 60 * m, "night"),
            (rise - 50 * m, "night"), (rise - 15 * m, "dawn"), (rise + 40 * m, "day"),
            (set_ - 40 * m, "day"), (set_ + 10 * m, "dusk"), (set_ + 55 * m, "night"),
            (next_rise - 50 * m, "night"),
        ]
        self.phase, self.top, self.horizon, self.light = "night", *SKY["night"], LIGHT["night"]
        for (t0, k0), (t1, k1) in zip(keys, keys[1:]):
            if t0 <= now <= t1:
                f = (now - t0) / (t1 - t0)
                self.phase = k0 if f < 0.5 else k1
                self.top = mix(SKY[k0][0], SKY[k1][0], f)
                self.horizon = mix(SKY[k0][1], SKY[k1][1], f)
                self.light = LIGHT[k0] + (LIGHT[k1] - LIGHT[k0]) * f
                break
        self.stars = clamp((0.72 - self.light) / 0.22)
        # Sun or moon: position along an arc from horizon to horizon.
        if rise <= now <= set_:
            self.body, self.arc = "sun", (now - rise) / (set_ - rise)
        else:
            start, end = (prev_set, rise) if now < rise else (set_, next_rise)
            self.body, self.arc = "moon", (now - start) / (end - start)
        self.moon_phase = astro.moon_phase(now)


class Walker:
    """Something that moves along the ground, bounded to [lo, hi]."""

    def __init__(self, x, lo, hi):
        self.x, self.lo, self.hi = float(x), lo, hi
        self.dir = random.choice((-1, 1))
        self.state, self.timer, self.anim = "idle", random.uniform(0.5, 2), 0.0

    def step(self, dt, speed):
        """Move; returns True if we hit an edge and turned around."""
        self.x += self.dir * speed * dt
        if self.x < self.lo or self.x > self.hi:
            self.x = clamp(self.x, self.lo, self.hi)
            self.dir *= -1
            return True
        return False


# The original kid in the red beanie, used when there's no sprite sheet cast.
DEFAULT_LOOK = Look(stand=S.WANDERER_STAND, walk=[S.WANDERER_STEP, S.WANDERER_STAND],
                    walk_frame_time=0.15, speed=6.0, umbrella=True)

SKID_TIME = 0.2
HOP_TIME = 0.55


class Wanderer(Walker):
    """A character who walks around by day and goes into the cottage at night."""

    def __init__(self, look: Look, x=20, delay=0):
        super().__init__(x, 0, W - look.stand.w)
        self.look, self.delay = look, delay   # delay: minutes later than the others
        self.state = "walk"
        self.skid = self.hop = 0.0
        self.door = HOUSE_X + S.HOUSE_DOOR_X + 1 - look.stand.w // 2

    def _turn(self):
        if self.look.skid:
            self.skid = SKID_TIME

    def update(self, dt, awake):
        self.anim += dt
        self.timer -= dt
        if self.skid > 0:
            self.skid -= dt
            return
        if self.hop > 0:
            self.hop -= dt
        if not awake and self.state not in ("home", "inside"):
            self.state = "home"
        if awake and self.state == "inside":
            self.state, self.x, self.dir, self.timer = "walk", self.door, -1, random.uniform(3, 6)
        speed = self.look.speed
        if self.state == "home":
            if abs(self.x - self.door) < 1:
                self.state = "inside"
            else:
                d = 1 if self.door > self.x else -1
                if d != self.dir:
                    self.dir = d
                    self._turn()
                self.step(dt, speed)
        elif self.state == "walk":
            if self.step(dt, speed):
                self._turn()
            if self.look.jump and self.hop <= 0 and random.random() < dt * 0.1:
                self.hop = HOP_TIME
            if self.timer <= 0:
                self.state, self.timer = "idle", random.uniform(1, 4)
        elif self.state == "idle" and self.timer <= 0:
            self.state, self.timer = "walk", random.uniform(2, 7)
            if random.random() < 0.5:
                self.dir *= -1
                self._turn()

    def draw(self, img, light, raining):
        if self.state == "inside":
            return
        look = self.look
        lift = 0
        if self.hop > 0:
            frame = look.jump
            lift = round(4 * math.sin(math.pi * (1 - self.hop / HOP_TIME)))
        elif self.skid > 0:
            frame = look.skid
        elif self.state in ("walk", "home") and look.walk:
            frame = look.walk[int(self.anim / look.walk_frame_time) % len(look.walk)]
        else:
            frame = look.stand
        x, y = int(self.x), GROUND_Y - frame.h - lift
        flip = self.dir < 0
        im = frame.get(flip, light)
        img.paste(im, (x, y), im)
        if raining and look.umbrella:
            u = S.UMBRELLA.get(flip, light)
            img.paste(u, (x - 1, y - 3), u)


class Cat(Walker):
    SPEED = 4.0

    def __init__(self):
        super().__init__(8, 0, W - 10)

    def update(self, dt, night):
        self.anim += dt
        self.timer -= dt
        if self.state == "walk":
            self.step(dt, self.SPEED)
        if self.timer > 0:
            return
        if night:
            choices = [("sleep", 20, 60), ("sit", 3, 8), ("walk", 1, 3)]
            weights = [6, 2, 1]
        else:
            choices = [("walk", 2, 5), ("sit", 3, 8), ("sleep", 10, 25)]
            weights = [5, 4, 1]
        self.state, lo, hi = random.choices(choices, weights)[0]
        self.timer = random.uniform(lo, hi)
        if self.state == "walk" and random.random() < 0.4:
            self.dir *= -1

    def draw(self, img, light):
        if self.state == "walk":
            frame = S.CAT_WALK_B if int(self.anim / 0.2) % 2 else S.CAT_WALK_A
        else:
            frame = S.CAT_SLEEP if self.state == "sleep" else S.CAT_SIT
        im = frame.get(self.dir < 0, light)
        img.paste(im, (int(self.x), GROUND_Y - frame.h), im)


class Slime(Walker):
    def __init__(self):
        super().__init__(34, 0, W - 7)
        self.hop_from = self.x

    def update(self, dt):
        self.timer -= dt
        if self.state == "jump":
            self.x = self.hop_from + self.dir * 5 * clamp(1 - self.timer / 0.45)
            if self.x < self.lo or self.x > self.hi:
                self.x = clamp(self.x, self.lo, self.hi)
        if self.timer > 0:
            return
        if self.state == "idle":
            self.state, self.timer = "crouch", 0.15
        elif self.state == "crouch":
            if self.x <= self.lo + 1:
                self.dir = 1
            elif self.x >= self.hi - 1:
                self.dir = -1
            elif random.random() < 0.25:
                self.dir *= -1
            self.state, self.timer, self.hop_from = "jump", 0.45, self.x
        elif self.state == "jump":
            self.state, self.timer = "land", 0.12
        else:
            self.state, self.timer = "idle", random.uniform(0.4, 2.0)

    def draw(self, img, light):
        lift = 0
        if self.state == "jump":
            f = clamp(1 - self.timer / 0.45)
            lift = round(4 * math.sin(math.pi * f))
            frame = S.SLIME_JUMP
        elif self.state in ("crouch", "land"):
            frame = S.SLIME_SQUASH
        else:
            frame = S.SLIME_REST
        # Slimes glow a little in the dark.
        im = frame.get(self.dir < 0, max(light, 0.75))
        img.paste(im, (int(self.x), GROUND_Y - frame.h - lift), im)


class Scene:
    SKY_PALETTE = SKY

    def __init__(self, lat=40.7128, lon=-74.0060, awake=(dtime(7, 0), dtime(21, 0)),
                 lights_out=dtime(22, 30), cast=None, clock_size="small",
                 clock_corner="top-left"):
        self.lat, self.lon = lat, lon
        self.clock_size, self.clock_corner = clock_size, clock_corner
        self.awake_hours, self.lights_out = awake, lights_out
        looks = cast or [DEFAULT_LOOK]
        # Spread the cast out, and stagger when each comes out / goes in (6 min apart).
        self.cast = [Wanderer(look, x=12 + i * 22, delay=i * 6) for i, look in enumerate(looks)]
        self.cat, self.slime = Cat(), Slime()
        rnd = random.Random(42)
        self.stars = [(rnd.randrange(W), rnd.randrange(0, 15), rnd.uniform(0, 6.28),
                       rnd.uniform(1, 3)) for _ in range(22)]
        self.clouds = [self._new_cloud(rnd.uniform(-12, W)) for _ in range(3)]
        self.rain, self.snow, self.smoke, self.zs = [], [], [], []
        self.flier = None
        self.flier_timer = 5.0
        self.flash = 0.0
        self.snow_cover = 0.0
        self.snowman = False
        self.t = 0.0
        self._sky_cache = (None, None)
        self._house = S.house(WINDOW_DARK)
        self.speckles = [(rnd.randrange(W), rnd.randrange(GROUND_Y + 2, H)) for _ in range(30)]

    # --- helpers -------------------------------------------------------------
    @staticmethod
    def _new_cloud(x):
        sprite = random.choice((S.CLOUD_BIG, S.CLOUD_SMALL))
        return {"x": x, "y": random.randint(0, 10), "v": random.uniform(0.4, 1.4),
                "sprite": sprite}

    def _sky(self, now):
        key = now.replace(second=0, microsecond=0)
        if self._sky_cache[0] != key:
            self._sky_cache = (key, Sky(now, self.lat, self.lon, self.SKY_PALETTE))
        return self._sky_cache[1]

    def _is_awake(self, now, delay=0):
        start, end = self.awake_hours
        t = (now - timedelta(minutes=delay)).time()
        return start <= t < end

    def _everyone_home(self):
        return all(w.state == "inside" for w in self.cast)

    # --- main entry ----------------------------------------------------------
    def render(self, now: datetime, weather: Weather, dt: float, sim_dt: float = None):
        sim_dt = dt if sim_dt is None else sim_dt
        self.t += dt
        sky = self._sky(now)
        wet = weather.kind in ("rain", "storm")
        overcast = clamp(weather.clouds / 100 * 0.6 + (0.25 if wet or weather.kind == "snow" else 0))
        light = sky.light * (1 - 0.2 * overcast)

        img = Image.new("RGB", (W, H))
        self._draw_sky(img, sky, overcast)
        self._draw_stars(img, sky, overcast)
        self._draw_body(img, sky, overcast)
        self._update_clouds(dt, weather)
        self._draw_clouds(img, sky, overcast)
        self._draw_mountains(img, sky, light)
        self._update_snow_cover(sim_dt, weather)
        self._draw_scenery(img, now, light)
        self._update_flier(dt, sky, weather)

        for w in self.cast:
            w.update(dt, self._is_awake(now, w.delay))
        self.cat.update(dt, night=sky.phase == "night")
        self.slime.update(dt)
        self.cat.draw(img, light)
        self.slime.draw(img, light)
        for w in self.cast:
            w.draw(img, light, raining=wet or (weather.kind == "snow" and weather.intensity > 1))
        if self.flier:
            f = self.flier
            frames = (S.BAT_A, S.BAT_B) if f["bat"] else (S.BIRD_A, S.BIRD_B)
            im = frames[int(self.t / 0.2) % 2].get(f["v"] < 0, max(light, 0.6))
            img.paste(im, (int(f["x"]), int(f["y"])), im)

        self._draw_ground(img, light)
        self._update_precip(dt, weather)
        self._draw_precip(img, light)
        if weather.kind == "fog":
            self._draw_fog(img, light)
        if weather.kind == "storm":
            self._lightning(img, dt)
        self._draw_clock(img, now, sky)
        return img

    # --- layers --------------------------------------------------------------
    def _draw_sky(self, img, sky, overcast):
        grey = scale((130, 134, 145), sky.light)
        top, hor = mix(sky.top, grey, overcast * 0.7), mix(sky.horizon, grey, overcast * 0.7)
        d = ImageDraw.Draw(img)
        for y in range(GROUND_Y):
            d.line([(0, y), (W - 1, y)], fill=mix(top, hor, (y / (GROUND_Y - 1)) ** 1.4))
        # Below the ground line too, for scenes with open sky there (bridges, clouds).
        d.rectangle([(0, GROUND_Y), (W - 1, H - 1)], fill=hor)

    def _draw_stars(self, img, sky, overcast):
        vis = sky.stars * (1 - overcast)
        if vis <= 0.02:
            return
        px = img.load()
        for x, y, phase, speed in self.stars:
            b = vis * (0.55 + 0.45 * math.sin(self.t * speed + phase))
            px[x, y] = mix(px[x, y], (255, 250, 220), b)

    def _draw_body(self, img, sky, overcast):
        cx = -3 + sky.arc * (W + 6)
        cy = 22 - 13 * math.sin(math.pi * sky.arc)
        px = img.load()
        if sky.body == "sun":
            col = mix((255, 236, 120), (255, 150, 60), clamp(1 - math.sin(math.pi * sky.arc) * 2.5))
            col = mix(col, px[0, 0], overcast * 0.6)
            r = 2.1
        else:
            col = (230, 230, 210)
            r = 2.6
        for y in range(int(cy - 3), int(cy + 4)):
            for x in range(int(cx - 3), int(cx + 4)):
                if not (0 <= x < W and 0 <= y < GROUND_Y):
                    continue
                dx, dy = (x + 0.5 - cx) / r, (y + 0.5 - cy) / r
                if dx * dx + dy * dy > 1:
                    continue
                if sky.body == "sun" or astro.moon_lit(sky.moon_phase, dx, dy):
                    px[x, y] = col
                else:
                    px[x, y] = mix(px[x, y], (60, 60, 80), 0.3)

    def _update_clouds(self, dt, weather):
        target = round(weather.clouds / 100 * 6)
        if weather.kind in ("rain", "snow", "storm"):
            target = max(target, 6)
        for c in self.clouds:
            c["x"] += c["v"] * dt
        self.clouds = [c for c in self.clouds if c["x"] < W]
        if len(self.clouds) < target and random.random() < dt * 0.5:
            self.clouds.append(self._new_cloud(-12))

    def _draw_clouds(self, img, sky, overcast):
        tint, amount = CLOUD_TINT[sky.phase]
        if overcast > 0.5:
            tint, amount = mix(tint, (110, 114, 124), 0.6), max(amount, 0.55)
        amount = round(amount, 1)
        for c in self.clouds:
            im = S.tinted(c["sprite"], tint, amount)
            img.paste(im, (int(c["x"]), c["y"]), im)

    def _draw_mountains(self, img, sky, light):
        d = ImageDraw.Draw(img)
        far = mix(scale((96, 104, 150), light), sky.horizon, 0.35)
        near = scale((44, 74, 66), light)
        cap = scale((235, 240, 255), max(light, 0.55))
        for x in range(W):
            h = FAR_RIDGE[x]
            top = round(GROUND_Y - h)
            d.line([(x, top), (x, GROUND_Y - 1)], fill=far)
            if h > SNOWLINE:  # caps grow downward toward the snowline
                d.line([(x, top), (x, top + round(h - SNOWLINE))], fill=cap)
            top = round(GROUND_Y - NEAR_RIDGE[x])
            d.line([(x, top), (x, GROUND_Y - 1)], fill=near)

    def _draw_scenery(self, img, now, light):
        home = self._everyone_home()
        # Lights on in the evening once the wanderer is home, off at lights-out.
        lit = home and self.awake_hours[1] <= now.time() < self.lights_out
        im = self._house.get(False, light)
        # The window isn't dimmed with the rest of the house.
        im = im.copy()
        im.putpixel(S.HOUSE_WINDOW, (*(WINDOW_LIT if lit else scale(WINDOW_DARK, light)), 255))
        img.paste(im, (HOUSE_X, HOUSE_Y), im)
        if lit and light < 0.8:  # a soft glow under the window
            px = img.load()
            gx, gy = HOUSE_X + S.HOUSE_WINDOW[0], HOUSE_Y + S.HOUSE_WINDOW[1]
            for dx, dy in ((-1, 2), (0, 2), (1, 2)):
                px[gx + dx, gy + dy] = mix(px[gx + dx, gy + dy], WINDOW_LIT, 0.35)

        # Holiday lights along the eaves, late November through December.
        if (now.month == 12) or (now.month == 11 and now.day >= 25):
            px = img.load()
            step = int(self.t / 0.6)
            for i, x in enumerate(range(HOUSE_X + 1, HOUSE_X + 14, 2)):
                col = HOLIDAY_COLOURS[(i + step) % len(HOLIDAY_COLOURS)]
                px[x, HOUSE_Y + 6] = col

        for tx in TREE_XS:
            tree = S.PINE.get(False, light)
            img.paste(tree, (tx, GROUND_Y - S.PINE.h), tree)
            if self.snow_cover > 0.3:
                self._frost(img, tx, GROUND_Y - S.PINE.h, tree, light)

        # Chimney smoke while someone's home or it's cold out.
        if home or self.snow_cover > 0.3:
            if random.random() < 0.06:
                cx, cy = S.HOUSE_CHIMNEY
                self.smoke.append([HOUSE_X + cx + random.random(), HOUSE_Y + cy - 1, 0.0])
        px = img.load()
        for p in self.smoke:
            p[0] += 0.04 + 0.02 * math.sin(p[2] * 3)
            p[1] -= 0.08
            p[2] += 0.05
            x, y = int(p[0]), int(p[1])
            if 0 <= x < W and 0 <= y < H:
                px[x, y] = mix(px[x, y], scale((170, 170, 180), max(light, 0.5)), 0.6 * (1 - p[2] / 4))
        self.smoke = [p for p in self.smoke if p[2] < 4]

        # Z's drift up from the window once the lights are out.
        if home and not lit and random.random() < 0.012:
            self.zs.append([HOUSE_X + S.HOUSE_WINDOW[0], HOUSE_Y + 4.0])
        for z in self.zs:
            z[1] -= 0.06
            z[0] += 0.02
            im = S.ZZZ.get(False, 0.7)
            img.paste(im, (int(z[0]), int(z[1])), im)
        self.zs = [z for z in self.zs if z[1] > HOUSE_Y - 8]

        if self.snowman:
            sm = S.SNOWMAN.get(False, max(light, 0.6))
            img.paste(sm, (SNOWMAN_X, GROUND_Y - S.SNOWMAN.h), sm)

    def _frost(self, img, x0, y0, sprite_img, light):
        """Dust the top edge of a sprite with snow."""
        px = img.load()
        alpha = sprite_img.getchannel("A").load()
        w, h = sprite_img.size
        snow = scale((235, 240, 255), max(light, 0.55))
        for x in range(w):
            for y in range(h):
                if alpha[x, y]:
                    if (x + y) % 2 == 0 or self.snow_cover > 0.7:
                        if 0 <= x0 + x < W:
                            px[x0 + x, y0 + y] = snow
                    break

    def _draw_ground(self, img, light):
        d = ImageDraw.Draw(img)
        s = self.snow_cover
        snow = scale((230, 236, 252), max(light, 0.55))
        d.line([(0, GROUND_Y), (W - 1, GROUND_Y)], fill=mix(scale((70, 180, 70), light), snow, s))
        d.line([(0, GROUND_Y + 1), (W - 1, GROUND_Y + 1)],
               fill=mix(scale((40, 120, 50), light), snow, clamp(s * 1.5 - 0.5)))
        d.rectangle([(0, GROUND_Y + 2), (W - 1, H - 1)], fill=scale((104, 66, 38), light))
        px = img.load()
        for x, y in self.speckles:
            px[x, y] = scale((72, 44, 26), light)
        # Grass tufts on the top row when there's no snow.
        if s < 0.5:
            for x in range(1, W, 5):
                px[x, GROUND_Y - 1] = mix(px[x, GROUND_Y - 1], scale((70, 180, 70), light), 0.8)

    def _update_snow_cover(self, sim_dt, weather):
        if weather.kind == "snow":
            self.snow_cover = clamp(self.snow_cover + sim_dt / 900 * weather.intensity)
        else:
            melt = 3600 if (weather.temp is None or weather.temp < 34) else 1200
            self.snow_cover = clamp(self.snow_cover - sim_dt / melt)
        if self.snow_cover >= 0.95:
            self.snowman = True
        elif self.snow_cover < 0.3:
            self.snowman = False

    def _update_flier(self, dt, sky, weather):
        if self.flier:
            f = self.flier
            f["x"] += f["v"] * dt
            f["y"] += math.sin(self.t * 3) * 0.05
            if f["x"] < -8 or f["x"] > W + 1:
                self.flier = None
            return
        self.flier_timer -= dt
        if self.flier_timer > 0:
            return
        self.flier_timer = random.uniform(8, 25)
        if weather.kind in ("rain", "storm", "snow"):
            return
        bat = sky.phase in ("night", "dusk")
        if bat and random.random() < 0.5:
            return
        v = random.choice((-1, 1)) * random.uniform(8, 13)
        self.flier = {"x": -7.0 if v > 0 else float(W), "y": random.uniform(9, 15),
                      "v": v, "bat": bat}

    def _update_precip(self, dt, weather):
        if weather.kind in ("rain", "storm"):
            for _ in range(int(dt * 45 * weather.intensity + random.random())):
                self.rain.append([random.uniform(0, W + 8), -1.0])
        if weather.kind == "snow":
            for _ in range(int(dt * 14 * weather.intensity + random.random())):
                self.snow.append([random.uniform(0, W), -1.0, random.uniform(0, 6.28),
                                  random.uniform(3, 6)])
        for r in self.rain:
            r[0] -= 8 * dt
            r[1] += 34 * dt
        for s in self.snow:
            s[1] += s[3] * dt
            s[0] += math.sin(self.t * 1.5 + s[2]) * 4 * dt
        self.rain = [r for r in self.rain if r[1] < GROUND_Y]
        self.snow = [s for s in self.snow if s[1] < GROUND_Y + 1]

    def _draw_precip(self, img, light):
        px = img.load()
        rain = scale((130, 160, 255), max(light, 0.6))
        for x, y in self.rain:
            for k in (0, 1):
                xi, yi = int(x + k * 0.25), int(y - k)
                if 0 <= xi < W and 0 <= yi < H:
                    px[xi, yi] = mix(px[xi, yi], rain, 0.85 - 0.4 * k)
        flake = scale((255, 255, 255), max(light, 0.65))
        for x, y, _, _ in self.snow:
            xi, yi = int(x), int(y)
            if 0 <= xi < W and 0 <= yi < H:
                px[xi, yi] = flake

    def _draw_fog(self, img, light):
        if not hasattr(self, "_fog_mask"):
            self._fog_mask = Image.new("L", (W, H))
            d = ImageDraw.Draw(self._fog_mask)
            for y in range(H):
                d.line([(0, y), (W - 1, y)], fill=int(150 * clamp((y - 8) / 18)))
        img.paste(Image.new("RGB", (W, H), scale((150, 152, 160), max(light, 0.5))),
                  (0, 0), self._fog_mask)

    def _lightning(self, img, dt):
        if self.flash <= 0 and random.random() < dt * 0.08:
            self.flash = 0.25
        if self.flash > 0:
            self.flash -= dt
            # Two quick pulses.
            if self.flash > 0.17 or 0.04 < self.flash < 0.1:
                white = Image.new("RGB", (W, H), (235, 235, 255))
                img.paste(Image.blend(img, white, 0.65), (0, 0))

    def _clock_text(self, now):
        hour = now.hour % 12 or 12
        colon = ":" if now.second % 2 == 0 else " "
        return f"{hour}{colon}{now.minute:02d}"

    def _clock_size(self, text):
        """(width, height) of the clock text."""
        if self.clock_size == "large":
            return font.text_width(text), font.HEIGHT
        if self.clock_size in font.HUD:
            _, h, outlined = font.HUD[self.clock_size]
            bare = 0 if outlined else 2     # (sized as if outlined: see _draw_clock)
            return font.hud_width(self.clock_size, text) - bare, h - bare
        return font.tiny_width(text), font.TINY_HEIGHT

    def _draw_clock(self, img, now, sky, pos=None):
        """The clock in its corner, or with its top-left at pos."""
        text = self._clock_text(now)
        colour = (220, 150, 60) if sky.phase == "night" else (255, 236, 190)
        colour = font.HUD_WHITE.get(self.clock_size, colour)     # (a game's own digits: its white)
        tw, th = self._clock_size(text)
        if pos:
            x, y = pos
        else:
            corner = self.clock_corner
            x = {"left": 1, "right": W - 1 - tw, "center": (W - tw) // 2}[corner.split("-")[-1]]
            y = 1 if corner.startswith("top") else H - 1 - th
        if self.clock_size in font.HUD:
            draw = lambda *a, **k: font.draw_hud(self.clock_size, *a, **k)
            if not font.HUD[self.clock_size][2]:
                # digits with no outline (SMB1's) fill the box the outlined ones'
                # outlines reach, so they line up with them in the corner
                x, y = x - 1, y - 1
        else:
            draw = {"large": font.draw_text}.get(self.clock_size, font.draw_tiny)
        draw(img, text, x, y, colour, outline=(0, 0, 0))
