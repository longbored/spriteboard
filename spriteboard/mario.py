"""The 'mario' theme: the hero walks through pieces of levels, stomping enemies.

A non-interactive loop. Each level's flat sky colour is made transparent so the
shared sky (day/night, sun, moon, stars, clouds) shows behind it, and the
weather and clock work as in the cottage scene.

The loop: the hero walks in from one side and wanders. Every so often an enemy
walks on from either side. The hero watches it come in a way, then heads for
it, jumps and lands on it: a Goomba flattens; a Koopa drops into its shell,
which the hero then kicks off the screen. Instead of a score, the clock pops
up out of the stomped enemy, floats to the top of the panel and stays there
until the next stomp. After a few minutes on a piece the
hero walks off one edge (mostly the nearer) and the next piece starts, with him walking on from the other edge: pieces from every
level are shuffled together (or, with "order": "levels", played level by level). Each piece goes to a
member of the cast picked at random ("cast_weights": Mario more often than Luigi).

A piece with no sky in it (underground, castle) is "indoors": no weather is
drawn over it, and enemies use the level's indoor colours ("indoor":
"underground" by default, or "castle") if the theme gives them.

The panel is only 32 rows, with 7 of ground: to land on a 16px Goomba (or a
24px Koopa) the hero goes partly off the top for a moment.
"""
import json
import math
import random
from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageOps

from .scene import GROUND_Y, SKY, Scene, W, H, clamp
from .sheets import SPRITES_DIR, _cut, load_cast
from .sprites import Sprite

THEME_FILE = SPRITES_DIR / "mario.json"
SCENES_FILE = SPRITES_DIR / "scenes.json"     # the scenes as tiles (tools/build_scenes.py)
TILE_CLEAR = (148, 148, 255)                  # see-through pixels on the tileset

# The 1-1 daytime sky is one flat blue; use it for our day sky too.
MARIO_SKY = dict(SKY, day=((92, 148, 252), (92, 148, 252)))

CLEARANCE = 7         # how far above an enemy's head the jump peaks
BOUNCE_TIME = 0.45
SKID_TIME = 0.2
SQUISH_TIME = 0.6
WALK_SPEED = 8.0
HUNT_SPEED = 10.0
ENEMY_SPEED = 7.0
SHELL_SPEED = 70.0
CLOCK_RISE = 12.0     # px/s as the clock floats up out of a stomped enemy
CLOCK_RISE_FAST = 45.0  # ...out of a fish under the hero's feet, so it doesn't sit on him
WATER = (32, 56, 236)  # underwater background on the maps

# A leaping Cheep-Cheep shoots straight up from below the panel at LEAP_SPEED
# px/s into the soles of the hero's feet, which bumps him up BUMP_HEIGHT px for
# BUMP_TIME s; the fish flips over and drops away.
LEAP_SPEED = 90.0
BUMP_HEIGHT = 4
BUMP_TIME = 0.3
FALL_POP = 25.0       # px/s upward as a flipped fish starts to fall
BULLET_SPEED = 70.0   # a Bullet Bill flies straight across at ground height
# A Rocky Wrench pops up out of a hatch in the airship's deck, throws a
# spinning wrench along at chest height, which the hero hops over, and then
# just sits there until the hero stomps it back down its hatch.
POP_TIME = 0.4        # s to come up out of the deck (and to go back down)
AIM_TIME = 0.7        # s before it throws
THROW_TIME = 0.35     # s it holds the throwing pose
WRENCH_SPEED = 40.0
WRENCH_LIFT = 2       # the wrench cell's bottom edge above the ground (its art sits 4 px up)
BOO_GAP = 6           # px between a Boo and the hero's back when he turns round
BOO_FREEZE = 1.5      # s it hides its face before floating off
BONES_TIME = 4.5      # s a stomped Dry Bones lies in a heap before it gets up
HURDLE_H = 30         # how high (plus CLEARANCE) the hero jumps to clear one

# The clock only turns over to a new minute when the hero lands on something
# right as the minute changes. Before each minute no new enemies come for a
# while, then one is sent in so the hero, waiting for it, lands on it on time.
SYNC_QUIET = 15       # s before the minute: no more ordinary enemies
SYNC_HOLD = 7         # s before: the hero stops wandering and waits
SYNC_GAP = 14         # px between him and it when he jumps
SYNC_LATE = 6         # s after the minute: show it anyway if nothing was stomped
SYNC_MARGIN = 0.1     # aim this far after the change, so it never lands early
BULLET_SYNC_LATE = 0.3  # ...and further for a bullet, as the hero times that jump himself

ITEM_SPEED = 30.0     # a 1-up mushroom sliding along the ground
CATCH = 10            # px apart when the hero has it
LABEL_RISE = 12.0     # px/s for the "1UP" that floats up from it
BUBBLE_RISE = 14.0    # px/s for an air bubble rising underwater
GRAVITY = 160.0


# Fliers and hoppers that pass by without being stomped (behaviour "arc" or
# "hop"); their whole path is planned up front so it never touches the hero.
ARC_GRAVITY = 60.0
CLEAR = 3             # px kept between a passer-by and the hero
BOUNCE = (48, 1.1, 51)       # a Paratroopa's bounce: length px, seconds, height px (mostly off the top)


def jump_time(height):
    return 0.45 + height * 0.016


def contact_time(height):
    """Seconds from take-off until the hero lands on something `height` px tall."""
    return (1 - math.asin(height / (height + CLEARANCE)) / math.pi) * jump_time(height)


def minute_of(t):
    return (t.year, t.month, t.day, t.hour, t.minute)


def _visible(x, lift, h, w=16):
    return -w < x < W and -(H - GROUND_Y) - h < lift < GROUND_Y


def _touches(x, lift, h, hx, clear=CLEAR, w=16):
    """Would a w-by-h sprite at (x, lift) come within `clear` px of the hero at hx?"""
    return (x < hx + 16 + clear and x + w > hx - clear
            and lift < 16 + clear and lift + h > -clear)


def _check(path, h, hx, t_max=6.0, step=0.02, clear=CLEAR, w=16):
    """Seconds until the path has left the panel for good (it may go off the top
    and come back), or None if it touches the hero or never shows."""
    t, last_seen = 0.0, None
    while t < t_max:
        x, lift = path(t)[:2]
        if _touches(x, lift, h, hx, clear, w):
            return None
        if _visible(x, lift, h, w):
            last_seen = t
        t += step
    return None if last_seen is None else last_seen + step


def plan_arc(hx, h):
    """A Cheep-Cheep flying past: up from under the bridge and away, or down and in
    from above or a side. Returns (path, seconds, direction) or None."""
    for _ in range(60):
        if random.random() < 0.5:                      # up and away
            x0 = random.uniform(-8, W - 8)
            d = 1 if x0 > hx else -1
            vx, lift0, vy0 = d * random.uniform(8, 28), -(H - GROUND_Y) - h, random.uniform(55, 85)
        elif random.random() < 0.5:                    # down and in, from above
            x0 = random.uniform(-8, W - 8)
            vx = random.choice((-1, 1)) * random.uniform(8, 25)
            lift0, vy0 = float(GROUND_Y), random.uniform(-5, 15)
        else:                                          # down and in, from a side
            d = random.choice((-1, 1))
            x0 = -16.0 if d > 0 else float(W)
            vx, lift0, vy0 = d * random.uniform(15, 30), random.uniform(12, 24), random.uniform(5, 25)

        def path(t, x0=x0, vx=vx, lift0=lift0, vy0=vy0):
            return x0 + vx * t, lift0 + vy0 * t - ARC_GRAVITY * t * t / 2
        end = _check(path, h, hx)
        if end and end > 0.4:
            return path, end, (1 if vx > 0 else -1)
    return None


def plan_swim(hx, h):
    """A Cheep-Cheep swimming straight across the seabed, as in the game, just
    over the hero's head: its belly 1 px above him. With only 8 rows above his
    head, its lower half shows. Returns (path, seconds, direction) or None."""
    d = random.choice((-1, 1))
    x0 = -16.0 if d > 0 else float(W)
    speed = random.uniform(9, 13)
    lift = 16 + 1

    def path(t):
        return x0 + d * speed * t, lift
    end = _check(path, h, hx, t_max=(W + 32) / speed + 1, clear=1)
    return (path, end, d) if end else None


def plan_flame(hx, h, w):
    """One of Bowser's flames roaring in from the right, passing just over the
    hero's head (at least 1 px clear, so nearly all of it shows) and off the left. Returns (path, seconds, direction) or None."""
    speed = random.uniform(90, 110)
    lift = 16 + 1.6 + random.uniform(0, 1)           # its bottom edge, just above his head

    def path(t):
        return W - speed * t, lift + 0.6 * math.sin(t * 9)   # a slight flicker up and down
    end = _check(path, h, hx, t_max=(W + w) / speed + 0.5, clear=1, w=w)
    return (path, end, -1) if end else None


def plan_boo(hx, hero_dir):
    """A Boo creeping up behind the hero, as in the game: it drifts in from the
    side he has his back to until it's right behind him; he turns round, it
    covers its face and freezes, then floats up and away off the top.
    Returns (path, seconds, direction) or None if there's no room behind him;
    the path also gives the frame (0 chasing, 1 hiding)."""
    behind = -hero_dir
    x0 = -16.0 if behind < 0 else float(W)
    stop = hx + behind * (16 + BOO_GAP)              # where it ends up, just behind him
    if abs(stop - x0) < 12:
        return None
    speed = random.uniform(9, 12)
    arrive = abs(stop - x0) / speed
    d = 1 if stop > x0 else -1
    lift0 = random.uniform(4, 8)

    def path(t):
        bob = 1.5 * math.sin(t * 2.5)
        if t < arrive:
            return x0 + d * speed * t, lift0 + bob, 0
        t2 = t - arrive
        if t2 < BOO_FREEZE:
            return stop, lift0 + bob, 1
        t3 = t2 - BOO_FREEZE                            # away up, still hiding its face
        return stop - d * 6 * t3, lift0 + 1.5 * math.sin(t * 2.5) + 14 * t3 + 6 * t3 * t3, 1
    end = _check(path, 16, hx, t_max=arrive + BOO_FREEZE + 6)
    return (path, end, d) if end else None


def plan_blooper(hx, h):
    """A Blooper pulsing in from a side as in the game, each pulse a quick push
    with its tentacles out and a slow sink all bunched up. It comes up to the
    hero, bobs in front of him a few times, then pulses up and away off the top.
    Returns (path, seconds, direction) or None; the path also gives the frame
    (0 out, 1 bunched)."""
    push, sink = 0.3, 0.8
    cycle = push + sink
    for _ in range(40):
        d = random.choice((-1, 1))
        x0 = -16.0 if d > 0 else float(W)
        stop = hx - d * (16 + 6)                     # just in front of him
        if (stop - x0) * d < 8:
            continue
        lift0 = random.uniform(2, 6)
        moves = []                                    # (along, up, down) for each pulse
        n_in = math.ceil((stop - x0) * d / 9)
        moves += [((stop - x0) * d / n_in, 5, 5)] * n_in
        moves += [(0, 5, 5)] * random.randint(2, 3)
        moves += [(-6, 10, 3)] * 6

        def path(t, x0=x0, d=d, lift0=lift0, moves=moves):
            n, f = divmod(t, cycle)
            n = int(n)
            x, lift = x0, lift0
            for along, up, down in moves[:n]:
                x, lift = x + d * along, lift + up - down
            along, up, down = moves[min(n, len(moves) - 1)]
            if f < push:                              # ease out: fast, then slowing
                g = math.sin(f / push * math.pi / 2)
                return x + d * along * g, lift + up * g, 0
            return x + d * along, lift + up - down * (f - push) / sink, 1
        end = _check(path, h, hx, t_max=len(moves) * cycle)
        if end:
            return path, end, d
    return None


def hop_side(hx):
    """Which way a Paratroopa should travel past a hero at hx."""
    return random.choice((-1, 1))


def hop_spot(d):
    """Where the hero stands so the Paratroopa's bounces land just either side of him."""
    return W / 2 - 8


def plan_hops(hx, h, d=None):
    """A Paratroopa bouncing in from a side, clean over the hero in one of its
    (all alike) bounces, and off the other side. Returns (path, seconds, direction) or None."""
    d = d or hop_side(hx)
    length, dur, height = BOUNCE
    over = hx - d * length / 2                       # the bounce that's centred on the hero starts here
    k = 0
    while -16 < over - d * length * k < W:           # first bounce starts off-screen
        k += 1
    x0 = over - d * length * k
    n = k + 1
    while -16 < x0 + d * length * n < W:             # last one ends off-screen
        n += 1

    def path(t):
        i = min(int(t / dur), n - 1)
        f = min(t / dur - i, 1.0)
        return x0 + d * length * (i + f), height * 4 * f * (1 - f)
    end = _check(path, h, hx, t_max=n * dur + 0.1)
    return (path, end, d) if end else None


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
        self.lift0 = -(H - GROUND_Y) - self.height            # just below the panel
        self.flips = behaviour == "leap"                      # stomped fish flip over as they fall
        self.bones = behaviour == "bones"                     # Dry Bones: falls apart, then gets up again
        self.kind_behaviour = behaviour
        self.still = False                                    # a walker that stays put (Rocky Wrench, once up)
        self.wrench = None                                    # Rocky Wrench's thrown wrench: [x, direction, age]
        if behaviour == "wrench":
            self.state, self.timer, self.lift = "rise", 0.0, -float(self.height)
        self.path_frame = None
        if behaviour == "leap":
            self.state, self.t = "leap", 0.0
            self.lift = self.lift0
        if behaviour == "item":
            self.state = "item"                               # a 1-up: caught, not stomped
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
        return {"walk": ENEMY_SPEED, "rebuilt": ENEMY_SPEED, "slide": SHELL_SPEED, "fly": BULLET_SPEED, "item": ITEM_SPEED}.get(self.state, 0.0) * self.dir

    @property
    def top_y(self):
        return GROUND_Y - self.lift - self.frame.h

    @property
    def on_screen(self):
        return -12 < self.x < W - 4

    def update(self, dt):
        self.anim += dt
        self.x += self.v * dt
        if self.state in ("walk", "fly"):
            self.walked += abs(self.v) * dt
        if self.kind_behaviour == "wrench":
            self._update_wrench(dt)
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
        if self.state == "path":
            self.t += dt
            p = self.path(self.t)
            self.x, self.lift = p[:2]
            self.path_frame = p[2] if len(p) > 2 else None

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

    @property
    def gone(self):
        if self.state == "squished":
            return self.timer <= 0
        if self.state == "hide":
            return self.timer >= POP_TIME
        if self.kind_behaviour == "wrench" and self.state != "walk":
            return False
        if self.state == "leap":
            return self.t > 2       # (it always meets the hero's feet well before this)
        if self.state == "fall":
            return self.lift < self.lift0 - 1
        if self.state == "path":
            return self.t >= self.path_end
        return self.x < -17 or self.x > W + 1

    def stomp(self):
        if self.state in ("leap", "fly"):
            self.state, self.vy = "fall", FALL_POP   # drops away (a fish flips over first)
        elif self.bones:
            self.state, self.timer = "crumble", BONES_TIME
        elif self.kind_behaviour == "wrench":
            self.state, self.timer, self.still = "hide", 0.0, False    # back down its hatch
        elif "shell" in self.frames:
            self.state = "shell"
        else:
            self.state, self.timer = "squished", SQUISH_TIME

    def kick(self, direction):
        self.state, self.dir = "slide", direction

    @property
    def frame(self):
        if self.state == "squished":
            return self.frames["squished"]
        if self.state in ("shell", "slide"):
            return self.frames["shell"]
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
        frame = self.frame
        flip = (self.dir > 0) if self.faces_left else (self.dir < 0)
        im = frame.get(flip, light)
        if self.state == "fall" and self.flips:
            im = ImageOps.flip(im)
        # wider frames (a heap of bones) stay centred under where the body was
        dx = (self.frames["walk"][0].w - frame.w) // 2
        if self.kind_behaviour == "wrench" and self.lift < 0:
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



class Hero:
    """Mario (or whoever's in the cast) on the current piece."""

    def __init__(self, look, lo, hi, heading=1):
        """heading: which way he's walking as he comes on (1: in from the left)."""
        self.look, self.lo, self.hi = look, lo, hi
        self.x, self.dir = (-16.0 if heading > 0 else float(W)), heading
        self.exit_dir = 1
        self.state, self.timer, self.anim = "enter", 0.0, 0.0
        self.enter_to = random.uniform(lo + 6, hi - 6)
        self.skid = 0.0
        self.air_t = self.lift = 0.0
        self.jump_h = 16           # height of whatever we're jumping onto
        self.hurdle = False        # jumping over something rather than onto it
        self.hold = False          # stand and wait (for the enemy timed to the minute)

    @property
    def airborne(self):
        return self.state in ("jump", "bounce", "bump")

    @property
    def busy(self):
        """Dealing with an enemy (or walking on/off), so no new enemy yet."""
        return self.state not in ("walk", "idle")

    def face(self, d, skid=True):
        if d != self.dir:
            self.dir = d
            if skid and self.look.skid:
                self.skid = SKID_TIME

    def walk(self, dt, speed):
        self.x += self.dir * speed * dt

    def update(self, dt, enemy, leaving):
        """Advance; returns 'stomp' or 'kick' when the hero does that to the enemy."""
        self.anim += dt
        self.timer -= dt
        if enemy and enemy.state == "fly":
            self.skid = 0.0                 # no time for a skid with a Bullet Bill coming
        if self.skid > 0 and not self.airborne:
            self.skid -= dt
            return None
        walking = enemy if enemy and enemy.state == "walk" and enemy.on_screen else None
        leaping = enemy if enemy and enemy.state == "leap" else None
        shell = enemy if enemy and enemy.state == "shell" else None
        event = None

        if self.state == "enter":
            self.walk(dt, WALK_SPEED)
            if (self.x - self.enter_to) * self.dir >= 0:
                self.state, self.timer = "idle", random.uniform(0.5, 2)
        elif self.state == "exit":
            self.face(self.exit_dir)
            self.walk(dt, WALK_SPEED)
        elif self.state == "shift":                 # stepping over to make room for a hopper
            gap = self.shift_to - self.x
            if abs(gap) <= 0.5:
                self.state, self.timer = "idle", 0.6
            else:
                self.face(1 if gap > 0 else -1)
                self.x += clamp(gap, -WALK_SPEED * dt, WALK_SPEED * dt)
        elif self.state in ("walk", "idle", "watch", "hunt", "kick"):
            if enemy and enemy.state == "item":
                # A 1-up: go and get it (or, timed to the hour, wait for it to arrive).
                self.face(1 if enemy.x > self.x else -1)
                if self.hold or enemy.sync_at:
                    self.state = "watch"
                else:
                    self.state = "hunt"
                    self.walk(dt, WALK_SPEED)
            elif enemy and enemy.sync_at and enemy.state == "walk":
                # Timed to the minute: wait for it; the scene says when to jump.
                self.state = "watch"
                self.face(1 if enemy.x > self.x else -1)
            elif enemy and enemy.state == "fly":
                # A Bullet Bill: stand and time a jump onto it, or clean over it.
                bullet = enemy
                gap = abs(bullet.x - self.x)
                coming = (bullet.x - self.x) * bullet.dir < 0
                self.face(1 if bullet.x > self.x else -1, skid=False)
                self.state = "watch"
                if coming and bullet.plan == "stomp":
                    h = bullet.height
                    contact = (1 - math.asin(h / (h + CLEARANCE)) / math.pi) * jump_time(h)
                    if gap <= BULLET_SPEED * contact:
                        self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, h, False
                elif coming and gap <= BULLET_SPEED * jump_time(HURDLE_H) / 2:
                    # Take off so it passes under us at the top of the jump.
                    self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, HURDLE_H, True
            elif enemy and enemy.state in ("rise", "aim", "throw", "wait"):
                # A Rocky Wrench up out of its hatch: watch it, and hop its wrench.
                self.state = "watch"
                self.face(1 if enemy.x > self.x else -1, skid=False)
                box = enemy.wrench_box
                if box:
                    gap = (self.x + 8) - (box[0] + 4)
                    coming = gap * enemy.wrench[1] > 0
                    if coming and abs(gap) <= WRENCH_SPEED * jump_time(HURDLE_H) / 2 + 2:
                        self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, HURDLE_H, True
            elif enemy and enemy.state == "path":
                # Something passing by: stand still and watch it go (a Boo
                # creeping up behind him, only once it's there: he turns round).
                self.state = "watch"
                if enemy.kind_behaviour != "float" or enemy.path_frame == 1:
                    self.face(1 if enemy.x > self.x else -1)
            elif enemy and enemy.state == "crumble":
                # Step back from the heap of bones so it can get up and go.
                gap = enemy.x - self.x
                if abs(gap) < 24 and -4 < self.x - (1 if gap > 0 else -1) < W - 12:
                    self.state = "hunt"
                    self.face(-1 if gap > 0 else 1, skid=False)
                    self.walk(dt, WALK_SPEED)
                else:
                    self.state = "watch"
                    self.face(1 if gap > 0 else -1, skid=False)
            elif leaping:
                # Stand still; it comes up into the soles of our feet and that's that.
                self.state = "watch"
                if leaping.lift + leaping.height >= self.lift and abs(leaping.x - self.x) < 10:
                    self.state, self.air_t = "bump", 0.0
                    event = "stomp"
            elif walking:
                gap = walking.x - self.x
                self.face(1 if gap > 0 else -1)
                if abs(gap) <= 26:
                    self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, walking.height, False
                elif walking.walked < walking.depth:
                    self.state = "watch"      # let it come in a way first
                else:
                    self.state = "hunt"
                    self.walk(dt, HUNT_SPEED)
            elif shell:
                gap = shell.x - self.x
                self.state = "kick"
                self.face(1 if gap > 0 else -1)
                if abs(gap) <= 15:
                    event = "kick"
                    self.state, self.timer = "idle", random.uniform(1.5, 3)
                else:
                    self.walk(dt, WALK_SPEED)
            elif self.hold:
                self.state = "idle"
            elif self.state in ("watch", "hunt", "kick"):
                self.state, self.timer = "idle", random.uniform(0.5, 1.5)
            elif leaving:
                # Off by the nearer side, mostly; the next scene he walks on from the other.
                near = 1 if self.x + 8 > W / 2 else -1
                self.state, self.exit_dir = "exit", (near if random.random() < 0.75 else -near)
            elif self.state == "walk":
                self.walk(dt, WALK_SPEED)
                if self.x < self.lo or self.x > self.hi:
                    self.x = clamp(self.x, self.lo, self.hi)
                    self.face(-self.dir)
                if self.timer <= 0:
                    self.state, self.timer = "idle", random.uniform(1, 4)
            elif self.timer <= 0:
                self.state, self.timer = "walk", random.uniform(2, 6)
                if random.random() < 0.5:
                    self.face(-self.dir)
        elif self.state == "jump":
            h = self.jump_h
            peak, total = h + CLEARANCE, jump_time(h)
            self.air_t += dt
            f = self.air_t / total
            self.lift = peak * math.sin(math.pi * min(f, 1.0))
            # Steer so we come down on its head.
            contact_f = 1 - math.asin(h / peak) / math.pi
            t_left = max(contact_f * total - self.air_t, 0.05)
            target = walking or (enemy if enemy and enemy.state == "fly" and not self.hurdle else None)
            if self.hurdle:
                vx = 0.0                            # straight up and down; it goes under us
            elif target:
                aim = target.x + target.v * t_left
                vx = clamp((aim - self.x) / t_left, -40, 40)
            else:
                vx = self.dir * WALK_SPEED
            self.x += vx * dt
            near = (target and not self.hurdle and abs(target.x - self.x) < 11
                    and abs(target.lift + target.height - h) < 5)
            if near and f >= contact_f:
                self.state, self.air_t, self.lift = "bounce", 0.0, h
                event = "stomp"
            elif f >= 1:
                self.state, self.lift, self.timer = "idle", 0.0, 0.5
        elif self.state == "bump":
            self.air_t += dt
            f = min(self.air_t / BUMP_TIME, 1.0)
            self.lift = BUMP_HEIGHT * math.sin(math.pi * f)
            if f >= 1:
                self.state, self.lift, self.timer = "idle", 0.0, random.uniform(1, 2)
        elif self.state == "bounce":
            self.air_t += dt
            f = min(self.air_t / BOUNCE_TIME, 1.0)
            self.lift = (1 - f) * self.jump_h + 8 * math.sin(math.pi * f)
            self.walk(dt, 6)
            if f >= 1:
                self.state, self.lift, self.timer = "idle", 0.0, random.uniform(0.8, 2)
        if self.state not in ("enter", "exit"):
            self.x = clamp(self.x, -4, W - 12)
        return event

    @property
    def offstage(self):
        return self.state == "exit" and (self.x > W + 1 if self.exit_dir > 0 else self.x < -17)

    def draw(self, img, light):
        look = self.look
        if self.airborne and look.jump:
            frame = look.jump
        elif self.skid > 0 and look.skid:
            frame = look.skid
        elif self.state in ("walk", "hunt", "kick", "enter", "exit", "shift") and look.walk:
            frame = look.walk[int(self.anim / look.walk_frame_time) % len(look.walk)]
        else:
            frame = look.stand
        im = frame.get(self.dir < 0, light)
        img.paste(im, (int(self.x), GROUND_Y - frame.h - round(self.lift)), im)


class MarioScene(Scene):
    SKY_PALETTE = MARIO_SKY

    def __init__(self, cast, theme_file=THEME_FILE, playlist_file=None, **kw):
        """playlist_file: where to keep the shuffled run through the scenes, so a
        restart carries on with it instead of starting a fresh shuffle."""
        super().__init__(cast=cast, **kw)
        theme = json.loads(theme_file.read_text())
        folder = theme_file.parent
        sheets = {}

        def sheet(name):
            if name not in sheets:
                sheets[name] = Image.open(folder / name).convert("RGBA")
            return sheets[name]

        self.enemy_kinds = {}
        for kind, spec in theme["enemies"].items():
            src, size, key = sheet(spec["sheet"]), spec["size"], spec.get("transparent")

            def cut_frames(origins_by_name):
                return {name: ([_cut(src, o, size, key) for o in origins]
                               if isinstance(origins[0], list) else _cut(src, origins, size, key))
                        for name, origins in origins_by_name.items()}
            frames = cut_frames(spec["frames"])
            variants = {v: cut_frames(spec[v]) for v in ("underground", "castle") if v in spec}
            self.enemy_kinds[kind] = (frames, variants, spec.get("faces") == "left",
                                      spec.get("behaviour", "walk"))

        built = {}
        scenes_file = theme_file.parent / SCENES_FILE.name
        if scenes_file.exists():                     # scenes built from the tileset
            data = json.loads(scenes_file.read_text())
            for sc in data["scenes"]:
                tiles = sheet(sc.get("tileset") or data["tileset"])
                built[(sc["level"], sc["x"], sc["top"])] = (self._from_tiles(tiles, sc, sheet), sc["underwater"],
                                                             sc["background"] == "black")

        self.levels = []
        for level in theme["levels"]:
            night = level.get("night", False)           # black sky drawn into the scene
            pieces = []
            for x, lo, hi, *row in level["pieces"]:
                top = row[0] if row else level["top"]
                if (level["name"], x, top) in built:
                    # indoors = a black background (underground, castle), not just no sky
                    # in view (a big hill can fill a scene)
                    img, underwater, dark = built[(level["name"], x, top)]
                    data = list(img.getdata())
                    indoor = (dark or underwater) and not night
                else:                                   # no tiles for it: cut from the level map
                    src, sky = sheet(level["sheet"]), tuple(level["sky"])
                    img = src.crop((x, top, x + W, top + H))
                    data = [(0, 0, 0, 0) if p[:3] == sky else p for p in img.getdata()]
                    img.putdata(data)
                    underwater = sum(p[:3] == WATER for p in data) > W * H // 4
                    indoor = all(p[3] for p in data) and not night
                pieces.append((Sprite.from_image(img), lo, hi, indoor, underwater, (level.get("name", ""), x, top)))
            self.levels.append({"name": level.get("name", ""), "pieces": pieces,
                                "game": level.get("game", "SMB1"),
                                # a level can keep its own day sky (SMB3's desert levels)
                                "palette": (dict(SKY, day=(tuple(level["day_sky"]),) * 2)
                                            if "day_sky" in level else None),
                                "enemies": level.get("enemies", {"goomba": 1}),
                                "indoor": level.get("indoor", "underground"),
                                "night": level.get("night", False)})

        self.oneup = None
        if "oneup" in theme:
            spec = theme["oneup"]
            src, key = sheet(spec["sheet"]), spec.get("transparent")
            self.oneup = {"frames": {"walk": [_cut(src, spec["frame"], spec["size"], key)]},
                          "label": _cut(src, spec["label"], None, key),
                          "chance": spec.get("chance", 0.05)}
        self.popups = []             # "1UP"s floating up: [sprite, x, y, seconds left]
        self.walking_off = []            # Dry Bones back on their feet, walking off (harmless now)
        self.bubbles = []            # underwater: air from the hero, [x, y, age]
        self.bubble_timer = 1.0
        self.bubble = None
        if "bubble" in theme:
            spec = theme["bubble"]
            self.bubble = _cut(sheet(spec["sheet"]), spec["frame"], None, spec.get("transparent"))
        self.piece_seconds = theme.get("piece_minutes", 3) * 60
        self.enemy_every = theme.get("enemy_every", [15, 45])
        # Each game (SMB1, SMB3...) has its own day sky and its own Mario and Luigi.
        # SMB1's cast is the one passed in (the config's "cast"); others are named
        # in "games" and come from characters.json.
        games = theme.get("games", {"SMB1": {}})
        all_looks = load_cast(theme_file.parent / "characters.json")
        self.casts, self.palettes = {}, {}
        for game, spec in games.items():
            names = spec.get("cast")
            self.casts[game] = [all_looks[n] for n in names if n in all_looks] if names else cast
            day = tuple(spec["sky"]) if "sky" in spec else MARIO_SKY["day"][0]
            self.palettes[game] = dict(SKY, day=(day, day))
        self.looks = cast
        self.shuffle = theme.get("order", "shuffle") == "shuffle"
        # how often each member of a cast walks a scene, by place in the cast (Mario first)
        self.cast_weights = theme.get("cast_weights", [1])
        self.playlist_file = playlist_file
        self.playlist, self.seen = self._load_playlist()
        self.is_night = False        # night-sky levels only join the shuffle after dark
        self.auto = True             # False (the demo): no enemies arrive and the hero never leaves
        self.level_i = self.piece_i = self.turn = 0
        self.heading = 1             # which way the hero walked off the last scene, so on to this one
        if self.shuffle:
            self.level_i, self.piece_i = self._from_playlist()
        self.clock_pos = None       # None: the corner; else [x, y] while it floats up
        self.shown = None           # the time on the clock (it turns over on a stomp)
        self.synced = None          # the minute change an enemy has been sent in for
        self._start_piece()

    @staticmethod
    def _from_tiles(tiles, sc, sheet):
        """A 64x32 scene put together from tileset cells (see tools/build_scenes.py)."""
        rows, cols = len(sc["grid"]), len(sc["grid"][0])
        black = sc["background"] == "black"
        big = Image.new("RGBA", (cols * 16, rows * 16), (0, 0, 0, 255 if black else 0))
        for r, line in enumerate(sc["grid"]):
            for c, cell in enumerate(line):
                if cell:
                    x, y = cell[:2]
                    extra = cell[2] if len(cell) > 2 else {}
                    swap = {tuple(map(int, k.split(","))): tuple(v)
                            for k, v in extra.get("swap", {}).items()}
                    see_through = tuple(map(int, extra["clear"].split(","))) if "clear" in extra else TILE_CLEAR
                    source = sheet(extra["sheet"]) if "sheet" in extra else tiles     # (a redrawn tile)
                    tile = source.crop((x, y, x + 16, y + 16))
                    clear = [(0, 0, 0, 255 if black else 0) if p[:3] == see_through
                             else (*swap.get(p[:3], p[:3]), p[3]) for p in tile.getdata()]
                    tile.putdata(clear)
                    big.paste(tile, (c * 16, r * 16))
        return big.crop((sc["dx"], sc["dy"], sc["dx"] + W, sc["dy"] + H))

    @property
    def level(self):
        return self.levels[self.level_i]

    def _start_piece(self):
        _, lo, hi, *_ = self.level["pieces"][self.piece_i]
        game = self.level["game"]
        looks = self.casts.get(game) or self.looks
        weights = [self.cast_weights[i] if i < len(self.cast_weights) else 1 for i in range(len(looks))]
        self.hero = Hero(random.choices(looks, weights)[0], lo, hi, self.heading)
        palette = self.level["palette"] or self.palettes.get(game, MARIO_SKY)
        if palette is not self.SKY_PALETTE:            # this game's own day sky
            self.SKY_PALETTE, self._sky_cache = palette, (None, None)
        self.enemy = None
        self.walking_off = []
        self.enemy_timer = random.uniform(5, 10)
        self.on_piece = 0.0
        self.pending = None          # a hopper waiting for the hero to make room

    def _scene_keys(self):
        return {lv["pieces"][pi][5]: (li, pi) for li, lv in enumerate(self.levels)
                for pi in range(len(lv["pieces"]))}

    def _load_playlist(self):
        """The saved run through the scenes, as (level, piece) pairs: those still
        to come and those seen. Scenes added since are slipped in among those to come."""
        if not self.playlist_file:
            return [], set()
        keys = self._scene_keys()
        try:
            saved = json.loads(Path(self.playlist_file).read_text())
            left = [keys[tuple(k)] for k in saved["left"] if tuple(k) in keys]
            seen = {keys[tuple(k)] for k in saved["seen"] if tuple(k) in keys}
        except (OSError, ValueError, KeyError, TypeError):
            return [], set()
        for new in set(keys.values()) - set(left) - seen:
            left.insert(random.randint(0, len(left)), new)
        return left, seen

    def _save_playlist(self):
        if not self.playlist_file:
            return
        key = lambda lp: self.levels[lp[0]]["pieces"][lp[1]][5]
        path = Path(self.playlist_file)
        tmp = path.with_name(path.name + ".tmp")
        try:
            tmp.write_text(json.dumps({"left": [key(lp) for lp in self.playlist],
                                       "seen": [key(lp) for lp in self.seen]}))
            tmp.replace(path)
        except OSError:
            pass                                      # only means a restart reshuffles

    def _from_playlist(self):
        """The next scene from a shuffled run through every level's scenes: none
        comes round again until all the others that can be shown now have been.

        Scenes from night-sky levels wait in the run until after dark; if only
        they are left in the daytime, the rest start their next run."""
        def ok(lp):
            return self.is_night or not self.levels[lp[0]]["night"]
        if not any(ok(lp) for lp in self.playlist):
            every = [(li, pi) for li, lv in enumerate(self.levels) for pi in range(len(lv["pieces"]))]
            again = [lp for lp in every if lp not in self.playlist]
            random.shuffle(again)
            # no scene twice in a row across runs
            eligible = [i for i, lp in enumerate(again) if ok(lp)]
            if len(eligible) > 1 and again[eligible[-1]] == (self.level_i, self.piece_i):
                i, j = eligible[-1], eligible[0]
                again[i], again[j] = again[j], again[i]
            self.playlist = again + self.playlist      # drawn from the end: what was left goes first
            self.seen = set()                           # a new run (night scenes still to come aren't in it)
        i = max(i for i, lp in enumerate(self.playlist) if ok(lp))
        lp = self.playlist.pop(i)
        self.seen.add(lp)
        self._save_playlist()
        return lp

    def _next_piece(self):
        self.turn += 1
        self.heading = self.hero.exit_dir      # off the left, so on from the right (and vice versa)
        if self.shuffle:
            self.level_i, self.piece_i = self._from_playlist()
        else:
            self.piece_i += 1
            if self.piece_i >= len(self.level["pieces"]):
                self.piece_i = 0
                self.level_i = (self.level_i + 1) % len(self.levels)
        self._start_piece()

    @property
    def indoor(self):
        return self.level["pieces"][self.piece_i][3]

    @property
    def underwater(self):
        return self.level["pieces"][self.piece_i][4]

    def goto(self, level_i, piece_i):
        """Show this piece now, with the hero already on it (for the demo)."""
        self.level_i, self.piece_i = level_i, piece_i
        self._start_piece()
        self.hero.look = (self.casts.get(self.level["game"]) or self.looks)[0]   # always Mario here
        self.hero.x, self.hero.state, self.hero.timer = self.hero.enter_to, "idle", 2.0

    def _spawn_oneup(self, d=None):
        """A 1-up mushroom sliding in from a side (not where the hero is standing)."""
        if d is None:
            d = 1 if self.hero.x > W / 2 else -1 if self.hero.x < 20 else random.choice((-1, 1))
        x = -16 if d > 0 else W
        self.enemy = Enemy("oneup", self.oneup["frames"], False, x, d, "item")

    def _spawn(self, kind=None):
        weights = self.level["enemies"]
        if (kind is None and self.oneup and not self.underwater
                and random.random() < self.oneup["chance"]):
            self._spawn_oneup()
            return
        if not weights:
            return
        kind = kind or random.choices(list(weights), list(weights.values()))[0]
        frames, variants, faces_left, behaviour = self.enemy_kinds[kind]
        if self.indoor:
            frames = variants.get(self.level["indoor"], variants.get("underground", frames))
        if behaviour in ("leap", "arc", "hop", "swim", "flame", "float", "blooper"):
            # These all happen around the hero, so only while he's standing still.
            if self.hero.state != "idle":
                self.pending = kind               # it comes once he stops
                return
            self.pending = None
            if behaviour == "leap":
                self.enemy = Enemy(kind, frames, faces_left, self.hero.x, random.choice((-1, 1)), "leap")
                return
            h = frames["walk"][0].h
            if behaviour == "hop":
                d = hop_side(self.hero.x)
                spot = hop_spot(d)
                if abs(self.hero.x - spot) > 0.5:      # step over first, then it comes
                    self.hero.state, self.hero.shift_to = "shift", spot
                    self.pending = kind
                    return
                self.pending = None
                plan = plan_hops(self.hero.x, h, d)
            elif behaviour == "swim":
                plan = plan_swim(self.hero.x, h)
            elif behaviour == "flame":
                plan = plan_flame(self.hero.x, h, frames["walk"][0].w)
            elif behaviour == "float":
                plan = plan_boo(self.hero.x, self.hero.dir)
                if plan is None:                       # his back's to a wall: turn round first
                    self.hero.face(-self.hero.dir, skid=False)
                    plan = plan_boo(self.hero.x, self.hero.dir)
            elif behaviour == "blooper":
                plan = plan_blooper(self.hero.x, h)
            else:
                plan = plan_arc(self.hero.x, h)
            if plan is None:
                self.enemy_timer = 1.0
                return
            path, seconds, d = plan
            self.enemy = Enemy(kind, frames, faces_left, 0, d, behaviour)
            self.enemy.follow(path, seconds)
            return
        if behaviour == "wrench":
            # Up out of a hatch in the deck, a little way from the hero, facing him.
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            hx = self.hero.x
            spots = [x for x in (hx - random.uniform(26, 38), hx + random.uniform(26, 38)) if 0 <= x <= W - 16]
            if not spots:
                self.enemy_timer = 1.0
                return
            x = random.choice(spots)
            self.enemy = Enemy(kind, frames, faces_left, x, 1 if hx > x else -1, "wrench")
            return
        # Either side, but not right on top of the hero.
        left = random.random() < 0.5
        if left and self.hero.x < 20:
            left = False
        elif not left and self.hero.x > W - 36:
            left = True
        x, d = (-16, 1) if left else (W, -1)
        self.enemy = Enemy(kind, frames, faces_left, x, d, behaviour)

    def _clock_pop(self, now):
        """The clock pops up out of the enemy just stomped, showing the time now."""
        self.shown = now
        e = self.enemy
        h = e.frame.h
        tw, th = self._clock_size(self._clock_text(now))
        if e.state == "fall" and e.flips:   # a Cheep-Cheep, right under the hero's feet
            self.clock_pos = [e.x + 8 - tw / 2, float(H - th - 1)]
            self.clock_rise = CLOCK_RISE_FAST
        else:
            self.clock_pos = [e.x + 8 - tw / 2, min(e.top_y + (h - th) / 2, GROUND_Y - th - 1)]
            self.clock_rise = CLOCK_RISE

    def _update_clock(self, dt, now):
        if not self.clock_pos:
            return
        tw, _ = self._clock_size(self._clock_text(now))
        self.clock_pos[0] = clamp(self.clock_pos[0], 1, W - 1 - tw)
        self.clock_pos[1] = max(self.clock_pos[1] - self.clock_rise * dt, 1.0)

    def _sync_kind(self):
        """What to send in for the minute change: a walker if the level has any,
        else its leaping Cheep-Cheeps, else (an airship) a cannonball or Bullet
        Bill, else (the seabed) a swimmer."""
        weights = self.level["enemies"]
        for wanted in ("walk", "leap", "bullet", "swim"):
            kinds = {k: w for k, w in weights.items()
                     if self.enemy_kinds[k][3] in ((wanted, "bones") if wanted == "walk" else (wanted,))}
            if kinds:
                return random.choices(list(kinds), list(kinds.values()))[0], wanted
        return None, None

    def _send_for_minute(self, now, change):
        """Send in the enemy for the minute change, if it's time; True once sent.
        On the hour it's a 1-up instead, caught right as the hour changes."""
        if change.minute == 0 and self.oneup and not self.underwater:
            hx = self.hero.x
            sides = [(-1, hx + 16), (1, W - hx)]
            ok = [sd for sd in sides if sd[1] >= CATCH + 12] or sides
            side, dist = min(ok, key=lambda sd: sd[1])
            left = (change - now).total_seconds() + SYNC_MARGIN
            if left > (dist - CATCH) / ITEM_SPEED:
                return False
            self._spawn_oneup(1 if side < 0 else -1)
            self.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)
            return True
        kind, behaviour = self._sync_kind()
        if kind is None:
            return True
        frames, variants, faces_left, real = self.enemy_kinds[kind]
        if self.indoor:
            frames = variants.get(self.level["indoor"], variants.get("underground", frames))
        hx, h = self.hero.x, frames["walk"][0].h
        left = (change - now).total_seconds() + SYNC_MARGIN    # until it should land
        if behaviour == "walk":
            # From whichever side makes for a short, sure approach.
            sides = [(-1, hx + 16), (1, W - hx)]               # (side, distance at spawn)
            ok = [sd for sd in sides if sd[1] >= SYNC_GAP + 10] or sides
            side, dist = min(ok, key=lambda sd: sd[1])
            lead = contact_time(h) + (dist - SYNC_GAP) / ENEMY_SPEED
            if left > lead:
                return False
            x, d = (-16, 1) if side < 0 else (W, -1)
            self.enemy = Enemy(kind, frames, faces_left, x, d, real)
        elif behaviour == "bullet":
            # The hero stomps it as it reaches him: it comes from the far side so
            # he has time to turn, and lands a little after the change.
            side = -1 if hx > W / 2 else 1
            dist = hx + 16 if side < 0 else W - hx
            if left + BULLET_SYNC_LATE > dist / BULLET_SPEED or self.hero.state != "idle":
                return False
            x, d = (-16, 1) if side < 0 else (W, -1)
            self.enemy = Enemy(kind, frames, faces_left, x, d, "bullet")
            self.enemy.plan = "stomp"
        elif behaviour == "leap":
            # Send it a little early, from further below, so it still reaches his
            # feet right on the minute: it covers (H - GROUND_Y) px on screen.
            if left > 0.5 or self.hero.state != "idle":
                return False
            self.enemy = Enemy(kind, frames, faces_left, hx, random.choice((-1, 1)), "leap")
            self.enemy.t = (H - GROUND_Y) / LEAP_SPEED - left     # negative: still out of sight
        else:                                                   # swim: over his head on the minute
            d = random.choice((-1, 1))
            x0 = -16.0 if d > 0 else float(W)
            speed = 11.0
            lead = abs(hx - x0) / speed
            if left > lead:
                return False
            lift = 16 + 1
            start = left

            def path(t, x0=x0 + d * speed * (lead - start), d=d):
                return x0 + d * speed * t, lift
            self.enemy = Enemy(kind, frames, faces_left, 0, d)
            self.enemy.follow(path, (W + 32) / speed)
        self.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)
        return True

    def _update_cast(self, dt, now):
        self.on_piece += dt
        change = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        to_change = (change - now).total_seconds()
        # The clock turns over when something is stomped on the minute; if that
        # somehow didn't happen, it catches up a few seconds late rather than stay wrong.
        if (self.shown is None or not self.auto
                or (minute_of(self.shown) != minute_of(now) and now.second >= SYNC_LATE)):
            self.shown = now
        syncing = self.auto and to_change < SYNC_QUIET and self.synced != change
        self.hero.hold = self.auto and (
            (syncing and to_change < SYNC_HOLD)
            or (self.enemy is not None and self.enemy.sync_at is not None and not self.enemy.popped))
        # Walk off to the next scene only well clear of a minute change.
        leaving = self.auto and self.on_piece > self.piece_seconds and to_change > 30
        for e in self.walking_off:
            e.update(dt)
        self.walking_off = [e for e in self.walking_off if not e.gone]
        if self.enemy and self.enemy.state == "rebuilt":
            # Walks off away from the hero, and no longer holds up the next enemy.
            self.enemy.dir = 1 if self.enemy.x > self.hero.x else -1
            self.walking_off.append(self.enemy)
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
        if self.enemy:
            self.enemy.update(dt)
            if self.enemy.gone:
                self.enemy = None
                self.enemy_timer = random.uniform(*self.enemy_every)
        elif self.pending and self.hero.state == "idle" and not syncing:
            self._spawn(self.pending)
        elif syncing:
            if not self.hero.busy and self._send_for_minute(now, change):
                self.synced = change
        elif self.auto and not leaving and not self.hero.busy:
            self.enemy_timer -= dt
            if self.enemy_timer <= 0:
                self._spawn()
        e = self.enemy
        if e and e.sync_at and not e.popped:
            until = (e.sync_at - now).total_seconds()
            if e.state == "walk" and self.hero.state == "watch" and until <= contact_time(e.height):
                self.hero.state, self.hero.air_t = "jump", 0.0       # timed to land on the minute
                self.hero.jump_h, self.hero.hurdle = e.height, False
            elif e.state == "path" and until <= 0:
                e.popped = True                                     # the seabed: it drops the time
                self._clock_pop(now)
        event = self.hero.update(dt, self.enemy, leaving and not self.enemy)
        e = self.enemy
        if e and e.state == "item" and abs(e.x - self.hero.x) < CATCH and self.hero.lift < 6:
            label = self.oneup["label"]
            self.popups.append([label, e.x + 8 - label.w / 2, GROUND_Y - 16 - label.h - 2, 1.0])
            if e.sync_at:
                self._clock_pop(now)                     # the new hour comes with it
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
            event = None
        if event == "stomp":
            self.enemy.popped = True
            self.enemy.stomp()
            self._clock_pop(now)
        elif event == "kick":
            self.enemy.kick(1 if self.enemy.x > self.hero.x else -1)
        self._update_clock(dt, now)
        for p in self.popups:
            p[2] -= LABEL_RISE * dt
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]
        self._update_bubbles(dt)

    def _update_bubbles(self, dt):
        """Underwater, now and then a bubble rises from the hero's mouth."""
        if self.underwater and self.bubble and self.hero.state not in ("enter", "exit"):
            self.bubble_timer -= dt
            if self.bubble_timer <= 0:
                hero = self.hero
                mouth_x = hero.x + (12 if hero.dir > 0 else 3)
                mouth_y = GROUND_Y - 16 - round(hero.lift) + 6
                self.bubbles.append([mouth_x, float(mouth_y), 0.0])
                self.bubble_timer = random.uniform(1.8, 3.2)
        for b in self.bubbles:
            b[1] -= BUBBLE_RISE * dt
            b[2] += dt
        self.bubbles = [b for b in self.bubbles if b[1] > -2]
        if not self.underwater:
            self.bubbles = []
        if self.hero.offstage:
            self._next_piece()

    def render(self, now, weather, dt, sim_dt=None):
        sim_dt = dt if sim_dt is None else sim_dt
        self.t += dt
        sky = self._sky(now)
        self.is_night = sky.phase != "day"
        wet = weather.kind in ("rain", "storm")
        overcast = clamp(weather.clouds / 100 * 0.6 + (0.25 if wet or weather.kind == "snow" else 0))
        light = sky.light * (1 - 0.2 * overcast)

        img = Image.new("RGB", (W, H))
        self._draw_sky(img, sky, overcast)
        self._draw_stars(img, sky, overcast)
        self._draw_body(img, sky, overcast)
        self._update_clouds(dt, weather)
        self._draw_clouds(img, sky, overcast)
        self._update_snow_cover(sim_dt, weather)

        piece, indoor = self.level["pieces"][self.piece_i][0], self.indoor
        if indoor:
            light = 1.0            # underground, castles and underwater look the same at any hour
        im = piece.get(False, light)
        img.paste(im, (0, 0), im)
        if self.snow_cover > 0.3 and not indoor:
            self._frost(img, 0, 0, im, light)

        self._update_cast(dt, now)
        for e in self.walking_off:
            e.draw(img, light)
        if self.enemy:
            self.enemy.draw(img, light)
        self.hero.draw(img, light)
        for label, x, y, _ in self.popups:
            im = label.get(False, light)
            img.paste(im, (int(x), int(y)), im)
        if self.bubble:
            im = self.bubble.get(False, light)
            for bx, by, age in self.bubbles:
                x = round(bx + 0.8 * math.sin(age * 5) - im.width / 2)
                img.paste(im, (x, round(by - im.height / 2)), im)
        self._update_precip(dt, weather)
        if not indoor:
            self._draw_precip(img, light)
            if weather.kind == "fog":
                self._draw_fog(img, light)
            if weather.kind == "storm":
                self._lightning(img, dt)
        pos = self.clock_pos and (int(self.clock_pos[0]), int(self.clock_pos[1]))
        shown = self.shown or now
        self._draw_clock(img, now.replace(hour=shown.hour, minute=shown.minute), sky, pos)
        return img
