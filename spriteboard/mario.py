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
24px Koopa) the hero goes partly off the top for a moment. A taller hero (SMW's
22px Mario) jumps less high over its head, so as little as can be goes off.
"""
import json
import logging
import math
import random
from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageOps

from .scene import GROUND_Y, SKY, Scene, W, H, clamp
from .sheets import SPRITES_DIR, _cut, load_cast
from .sprites import Sprite

log = logging.getLogger(__name__)

THEME_FILE = SPRITES_DIR / "mario.json"
SCENES_FILE = SPRITES_DIR / "scenes.json"     # the scenes as tiles (tools/build_scenes.py)
TILE_CLEAR = (148, 148, 255)                  # see-through pixels on the tileset

# The 1-1 daytime sky is one flat blue; use it for our day sky too.
MARIO_SKY = dict(SKY, day=((92, 148, 252), (92, 148, 252)))

CLEARANCE = 7         # how far above an enemy's head the jump peaks (for a 16px hero; less
                      # for a taller one, so less of him goes off the top: hero.clearance)
BOUNCE_TIME = 0.45
KICK_GAP = 2          # px beside a stomped shell he comes down at (then steps up and kicks it)
SKID_TIME = 0.2
SQUISH_TIME = 0.6
WALK_SPEED = 14.0     # (SMW: Mario walks 75 px/s, 2.5 times a Goomba's 30; walkers here go 7)
HUNT_SPEED = 18.0
ENEMY_SPEED = 7.0
SHELL_SPEED = 40.0     # (SMW: 172 px/s, 5.75 times a walker's 30; walkers here go 7)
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
SAFE_GAP = 14         # px the hero keeps between himself and an enemy he'd be hurt by
                      # (he takes off for a stomp from here, and steers in over it)
JUMP_VX = 80.0        # px/s at most he steers across in a jump (he goes up first, then over:
                      # only once his feet are past its middle does he move in over it)
KICK_POSE = 0.25      # s he holds his kick pose (SMW)
KICK_FX = 0.15        # s the burst shows where his foot meets it (SMW)
DUST_EVERY = 0.1      # s between puffs of dust as he skids (SMW)
DUST_FRAME = 0.07     # s per frame of each puff, shrinking away
# Leaving by a door or down a pipe (SMW), in a scene that has one ("exits" on the level):
# down a pipe he sinks out of sight facing out of the screen (SMW: 1 px a frame for 32
# frames), then the screen fades to black (SMW: 15 steps, one every 2 frames) and back in
# as he walks on in the next scene; at a door he just stops, and it fades.
EXIT_CHANCE = 0.6     # how often he leaves by one, when there's one in view
PIPE_SINK = 30.0      # px/s
DOOR_HOLD = 0.25      # s he stands at the door before it goes dark
FADE_TIME = 0.5       # s to black, and back
# Running (SMW): off the panel at the end of a scene, and after enemies with the star
RUN_SPEED = 25.0      # px/s (SMW: 135 against his walk's 75)
RUN_FRAME = 0.6       # times his walk's frame time
# Swimming (SMW, under water): strokes instead of steps, and slower
# Under water (SMW) he stands and walks on the seabed, slowly (30 px/s against 75 on
# land), and now and then swims a stretch instead, a little faster (60 px/s)
DRIFT_SCALE = 7 / 30  # a background layer's drift, slowed like everything else (SMW's 15 px/s fish: 3.5)
SEABED_SLOW = 0.4     # times his speed, walking on the seabed
SWIM_SLOW = 0.8       # ...swimming
SWIM_TRIP = 0.4       # how often a stroll of his is a swim instead
SWIM_FRAME = 0.18     # s per frame of a stroke (3 frames)
# Each stroke lifts him off the seabed and he sinks back (SMW: a stroke sets his speed to
# 24/16 px a frame up, water slows it by 1/32 px a frame each frame, and he sinks at up to
# 16/16): a quick rise that eases off, then a steady sink. Here only a few px of it.
SWIM_KICK = 12.0      # px/s up off a stroke
SWIM_DRAG = 24.0      # px/s/s it eases off by (so a stroke lifts him SWIM_KICK**2 / 2 / SWIM_DRAG: 3 px)
SWIM_SINK = 8.0       # px/s at most as he sinks back
SWIM_TREAD = 2.5      # times slower his strokes treading water
# Ice (SMW's slippery levels): he picks up speed slowly, his feet going twice as fast
# as his progress, and slides on when he stops
ICE_SLOW = 0.75
ICE_ACCEL = 10.0      # px/s/s as he gets going
ICE_FRICTION = 9.0    # px/s/s as he slides to a stop
ICE_STEPS = 0.55      # times his walk's frame time
# A Galoomba (SMW) stomped flips upside down and kicks its feet in place; the
# hero kicks it and it flies off in an arc (not sliding, like a shell). Or he
# spin-jumps on it and it's gone in a puff of smoke.
SPIN_CHANCE = 0.4     # how often he spin-jumps one rather than stomping it
SPIN_FRAME = 0.045    # s per quarter turn of a spin jump (the game: 2 frames)
HEAP_GAP = 3          # px clear of a Dry Bones' heap he comes down off it
BACK_BOUNCE = 12      # px up as he bounces off a Spiny's back (or a heap of bones) to behind it
SPIN_DROP = 0.25      # s to drop to the ground through something he's spin-jumped
THROW_V = (60.0, 70.0)  # px/s across and up as a kicked Galoomba flies off
# Wendy (or a puppet of her) rises out of a pipe the hero isn't on (Wendy's
# castle), taunts him for a while (a puppet just stands there) and goes back
# down, unless he stomps her first. A Zigzag Lava Bubble bounces through at 45
# degrees, off the floor and back up.
PIPE_UP = 2.5         # s up out of the pipe before going back down
PIPE_HIT = 1.2        # s showing she's hit before dropping back in (SMW: 80 frames)
TAUNT_FRAME = 0.15    # s per frame of a taunt
ZIGZAG_SPEED = 14.0   # px/s across and up or down (SMW: 60, twice a walker's speed)
ZIGZAG_TOP = 44       # where it bounces back down, px over the ground (off the top)
# More SMW enemies. Things thrown over the hero's head (a Dry Bones' bone,
# Magikoopa's magic, a Chuck's baseballs) fly level, SHOT_LIFT px up: clear of
# him ducked, not standing, so he ducks as they pass.
SHOT_LIFT = 16
SHOT_FRAME = 0.08     # s per frame of a spinning shot
AIM_HOLD = 0.5        # s a thrower holds its aim
THROW_HOLD = 0.3      # s it holds the throwing pose
APPEAR_TIME = 0.8     # s Magikoopa takes to fade in (and out)
MAGI_WAIT = 3.0       # s he waits to be stomped before fading away
CHUCK_STEP = 0.5      # s a Chuck takes to step in from the edge
# A Swooper (SMW) hangs at the top, dives at the hero levelling out low (the game: its
# fall slows to nothing in 128 frames while it picks up 60 px/s across), then flies on
# at him like a Bullet Bill: stomped, or jumped clean over.
SWOOP_HANG = (0.8, 1.8)  # s it hangs first
SWOOP_TIME = 0.9      # s of the dive
SWOOP_LIFT = 1.0      # px over the ground it flies on at
SWOOP_SPEED = 14.0    # px/s (SMW: 60)
SWOOP_FLAP = 0.067    # s a wing frame (SMW: every 4 frames)
# A Monty Mole (SMW) shakes the dirt (32 frames, its two mound frames every 16), bursts
# out (the game's four brick bits fly) in a hop, then runs at the hero (SMW: up to 90 px/s).
MOLE_DIRT = 0.55
MOLE_DIRT_FRAME = 0.27
MOLE_POP = (0.6, 12)  # the hop out: seconds, px high
MOLE_SPEED = 21.0
MOLE_GAP = (26, 36)   # px from him it comes up at
CHUCK_RUN = 21.0      # px/s as he charges in and back off (SMW: a charging Chuck's 90)
# Clappin' Chuck: little hops (SMW: up at 1/16 px a frame x16, one every 32 frames), and
# now and then a high one, clapping at the top (SMW: x64, when Mario's well above him)
CLAP_HOP = (0.5, 3)
CLAP_JUMP = (0.8, 8)  # (only so high: he all but fills the panel)
CLAP_ROUNDS = (2, 3)  # hops then a clap, this many times
# Puntin' Chuck: kicks a football (SMW: one every 128 frames) that bounces clean over the hero
PUNT_EVERY = 1.6      # s between kicks
PUNT_KICK = 0.35      # s in his kick pose
PUNT_COUNT = (1, 2)
BALL_SPEED = 30.0     # px/s across (SMW: 90, a third more than a charging Chuck)
# Lookout Chuck: stands looking round (SMW: his head sweeps across in 44 frames, for 64-127)
LOOK_SWEEP = 0.9      # s for his head to go across
LOOK_TIME = (1.8, 3.0)
WINDUP_HOLD = 0.25    # s a Chuck winds up
NAKED_SLIDE = 0.9     # s a shell-less Koopa slides out of its shell, slowing to a stop
NAKED_SLIDE_SPEED = 60.0  # (out from under the hero, clear of him) px/s at first
NAKED_DAZE = 1.4      # s it then sits dazed (SMW: 127 frames; a blue one only 32)
CATCH_HOLD = 0.5      # s a blue shell-less Koopa holds a shell it's caught under its foot (SMW: 32 frames)
KICK_BACK = 0.35      # s it shows its kick as it sends the shell back
NAKED_HOP = (0.35, 5)  # s and px high: its hop as it comes round (and into its shell)
NAKED_BACK = 0.7      # how often it walks back to its shell (else off)
BOOM_FRAME = 0.04     # s per frame of a Bob-omb's explosion
BOOM_LOOPS = 2
GRINDER_SPEED = 95.0  # px/s along its line: quick enough to jump clean over
THWIMP_HOP = (0.55, 20)  # s and px high, per hop
SUPER_GLIDE = 18.0    # px/s for a Super Koopa flying in level with the hero (one over his head flies faster)
# A Rip Van Fish (SMW, under water) swims in, settles on the seabed SAFE_GAP
# from the hero, dozes a while (its Z's rising) and swims back off.
DOZE_SPEED = 14.0     # px/s as it swims in (slowing to a stop) (SMW: 60, twice a walker's)
DOZE_TIME = (3.0, 5.0)
# The star (SMW): bounces in, and once the hero has it he flashes and runs into
# whatever's about, which flips over and falls away (SMW: 17 s of it).
STAR_TIME = 15.0
STAR_VX = 14.0        # px/s across (SMW: 60)
STAR_BOUNCE = (0.9, 18)  # s and px high per bounce (SMW: 56/16 px a frame up off each landing)
STAR_RUN = 24.0       # px/s he runs at enemies with it
STAR_FLASH = 0.05     # s per colour as he flashes (slower in its last STAR_TAIL s)
STAR_TAIL = 2.0
# Bowser's fireballs (his boss room) fall in turn on every other tile, the
# hero's own clear, burn a while and vanish in a puff; he stands and looks up.
FLAME_FALL = 50.0     # px/s
FLAME_GAP = 32 / 60   # s between one starting to fall and the next (SMW: one every 32 frames)
FLAME_STEP = 32       # px on from one to the next, wrapping round the room (SMW: X + $20)
FLAME_ROOM = 256      # px wide, the room they sweep across (one screen)
FLAME_COUNT = 12      # how many he drops (SMW: one every 32 frames for 384 frames)
FLAME_SWAY = 2        # px it zigzags either side as it falls (SMW: its X speed flips every 4 frames)
FLAME_BURN = 128 / 60  # s each burns on the floor (SMW: $80 frames)
FLAME_PUFF = 31 / 60 / 4  # s per frame of its puff (SMW: $1F frames for the 4 of it)
# A Rex (SMW) takes two stomps: the first squashes it (SHRINK_TIME in between)
# into a small Rex that walks on faster; the second flattens it.
SHRINK_TIME = 0.25
SMALL_SPEED = 2.0     # times ENEMY_SPEED, for a squashed Rex (SMW: 60 px/s against 30)
PUFF_FRAME = 0.1      # s per frame of the puff of smoke
# A red Paratroopa (SMW) flies in low and hovers short of the hero: three stomps
# (wings off, out of its shell, the shell kicked after it), or the star.
PARA_SPEED = 14.0     # px/s (SMW: up to 60, slowing and speeding as it turns)
PARA_HOVER = 6.0      # s it hovers before flying off again, if he doesn't come for it

# The clock only turns over to a new minute when the hero lands on something
# right as the minute changes. Before each minute no new enemies come for a
# while, then one is sent in so the hero, waiting for it, lands on it on time.
SYNC_QUIET = 15       # s before the minute: no more ordinary enemies
SYNC_HOLD = 7         # s before: the hero stops wandering and waits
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


def _hue_shift(im, by):
    """An RGBA image with its hues turned by `by` (of 256)."""
    h, s, v = im.convert("RGB").convert("HSV").split()
    out = Image.merge("HSV", (h.point(lambda x: (x + by) % 256), s, v)).convert("RGB")
    out.putalpha(im.getchannel("A"))
    return out


def arc(f):
    """A jump's height, as a share of its peak, f of the way through it: a
    parabola, as in the game (a constant pull of gravity), not a sine."""
    f = min(max(f, 0.0), 1.0)
    return 4 * f * (1 - f)


def contact_f(height, peak):
    """How far through a jump peaking at `peak` px he comes down to `height` px."""
    return (1 + math.sqrt(max(0.0, 1 - height / peak))) / 2


def contact_time(height, clearance=CLEARANCE):
    """Seconds from take-off until the hero lands on something `height` px tall."""
    return contact_f(height, height + clearance) * jump_time(height)


def art_height(sprite):
    """How tall the drawn part of a frame is, from its bottom row up."""
    box = sprite.image.getbbox()
    return sprite.h - box[1] if box else 0


def edge_gap(hx, ex, ew):
    """px between the hero (16 wide at hx) and something ew wide at ex; < 0 if they overlap."""
    return max(ex - (hx + 16), hx - (ex + ew))


def minute_of(t):
    return (t.year, t.month, t.day, t.hour, t.minute)


def _visible(x, lift, h, w=16):
    return -w < x < W and -(H - GROUND_Y) - h < lift < GROUND_Y


def _touches(x, lift, h, hx, clear=CLEAR, w=16, hh=16):
    """Would a w-by-h sprite at (x, lift) come within `clear` px of the hero
    (hh tall) at hx?"""
    return (x < hx + 16 + clear and x + w > hx - clear
            and lift < hh + clear and lift + h > -clear)


def _check(path, h, hx, t_max=6.0, step=0.02, clear=CLEAR, w=16, hh=16):
    """Seconds until the path has left the panel for good (it may go off the top
    and come back), or None if it touches the hero (hh tall) or never shows."""
    t, last_seen = 0.0, None
    while t < t_max:
        x, lift = path(t)[:2]
        if _touches(x, lift, h, hx, clear, w, hh):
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


def plan_swim(hx, h, speed=None, bob=0.0):
    """A Cheep-Cheep swimming straight across the seabed, as in the game, just
    over the hero's head: its belly 1 px above him. With only 8 rows above his
    head, its lower half shows. Returns (path, seconds, direction) or None."""
    d = random.choice((-1, 1))
    x0 = -16.0 if d > 0 else float(W)
    speed = speed or random.uniform(9, 13)
    lift = 16 + 1 + bob
    phase = random.uniform(0, 6.3)

    def path(t):
        # (a Blurp drifts gently up and down as it goes: SMW speeds it up and down by 1/16 px a frame every 4)
        return x0 + d * speed * t, lift + bob * math.sin(phase + t * 3.5)
    end = _check(path, h, hx, t_max=(W + 32) / speed + 1, clear=1)
    return (path, end, d) if end else None


def plan_doze(hx, h, w, hh):
    """A Rip Van Fish (w wide) swimming in from a side, slowing to a stop on the
    seabed SAFE_GAP from the hero, dozing, then turning round and swimming back
    off. The path gives (x, lift, frame, dir): frames 0-1 asleep, 2-3 swimming.
    Returns (path, seconds, direction) or None."""
    sides = []
    for d in (1, -1):
        spot = hx - SAFE_GAP - w if d > 0 else hx + 16 + SAFE_GAP
        if -w / 2 <= spot <= W - w / 2:
            sides.append((d, spot))
    if not sides:
        return None
    d, spot = random.choice(sides)
    x0 = -float(w) if d > 0 else float(W)
    t_in = 2 * abs(spot - x0) / DOZE_SPEED
    doze = random.uniform(*DOZE_TIME)
    lift0 = 6.0

    def path(t):
        if t < t_in:                                   # swimming in, slowing, sinking
            f = t / t_in
            return x0 + (spot - x0) * (1 - (1 - f) ** 2), lift0 * (1 - f) ** 2, 2 + int(t / 0.2) % 2, d
        if t < t_in + doze:                            # asleep on the seabed
            return spot, 0.0, int((t - t_in) / 0.6) % 2, d
        u = t - t_in - doze                            # awake: round and off, picking up speed
        return spot - d * (DOZE_SPEED * 0.4 * u + 6 * u * u), min(4.0, 6 * u), 2 + int(u / 0.12) % 2, -d
    t_out = 0.5
    while -w < path(t_in + doze + t_out)[0] < W:
        t_out += 0.1
    end = t_in + doze + t_out
    return (path, end, d) if _check(path, h, hx, t_max=end + 0.1, w=w, hh=hh) else None


def plan_football(x0, d, hx, hh):
    """A football kicked from x0 (its left edge) going d-wards: one big bounce centred
    over the hero (at hx, hh tall), its bottom clear of his head all the while it's
    over him, then low bounces on off the panel. Returns (path, seconds); path(t) = (x, lift)."""
    hx = W / 2 - 8 if hx is None else hx
    a, b = x0, 2 * hx - x0                            # symmetric about him
    half = abs(b - a) / 2
    f = max(0.08, 0.5 - (16 + CLEAR) / (2 * half))    # where over it the ball first reaches him
    hops = [(a, b, (hh + CLEAR) / (4 * f * (1 - f)))]
    x = b
    while -16 < x < W:
        nxt = x + d * random.uniform(14, 22)
        hops.append((x, nxt, random.uniform(4, 8)))
        x = nxt
    times, t = [], 0.0
    for p, q, _ in hops:
        dur = abs(q - p) / BALL_SPEED
        times.append((t, t + dur))
        t += dur

    def path(t, hops=hops, times=times):
        for (p, q, hgt), (t0, t1) in zip(hops, times):
            if t <= t1:
                g = (t - t0) / (t1 - t0)
                return p + (q - p) * g, hgt * 4 * g * (1 - g)
        return hops[-1][1], 0.0
    return path, t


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


def plan_hops(hx, h, d=None, w=16, hh=16):
    """A Paratroopa (w wide) bouncing in from a side, clean over the hero (hh
    tall, ducking if he can) in one of its (all alike) bounces, and off the
    other side. Returns (path, seconds, direction) or None."""
    d = d or hop_side(hx)
    length, dur, height = BOUNCE
    # long enough that where it's over any of him, it's clear of his head
    span = (w + 16) / 2 + CLEAR                      # centre to centre, while over him
    need = (hh + CLEAR) / height                     # 4f(1-f) at least this there
    if need < 1:
        f_edge = (1 - math.sqrt(1 - need)) / 2
        length = max(length, span / (0.5 - f_edge))
    over = hx + 8 - w / 2 - d * length / 2           # the bounce centred on him starts here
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
    end = _check(path, h, hx, t_max=n * dur + 0.1, w=w, hh=hh)
    return (path, end, d) if end else None


def plan_zigzag(hx, h, hh):
    """A Zigzag Lava Bubble in from a side, going at 45 degrees, bouncing off the
    floor and back up (and down again from off the top), clear of the hero
    (hh tall). Returns (path, seconds, direction) or None."""
    for _ in range(40):
        d = random.choice((1, -1))
        x0 = -16.0 if d > 0 else float(W)
        lift0, down = random.uniform(4, ZIGZAG_TOP - 4), random.choice((True, False))

        def path(t, x0=x0, d=d, lift0=lift0, down=down):
            y = lift0 + (-1 if down else 1) * ZIGZAG_SPEED * t
            span = 2 * ZIGZAG_TOP
            y %= span
            return x0 + d * ZIGZAG_SPEED * t, (y if y <= ZIGZAG_TOP else span - y)
        end = _check(path, h, hx, t_max=(W + 32) / ZIGZAG_SPEED + 0.5, hh=hh)
        if end:
            return path, end, d
    return None


def plan_overhead(hx, h, w, low, speed, bob=0.0, after=0.0, accel=0.0, tail=0):
    """Something floating or zooming straight across just over the hero's head
    (low: his height ducked), bobbing bob px. after: s more for ones following
    it along the same path. accel: px/s/s it picks up speed by (Torpedo Ted,
    from speed at first). tail: px of something trailing behind it (Torpedo
    Ted's bubbles), still to go by once it's off. Returns (path, seconds,
    direction) or None."""
    d = random.choice((1, -1))
    x0 = -float(w) if d > 0 else float(W)
    lift0, phase = low + 2 + bob, random.uniform(0, 6.3)

    def path(t):
        return x0 + d * (speed * t + accel * t * t / 2), lift0 + bob * math.sin(phase + t * 2.2)
    span = W + w + 8 + tail
    t_max = span / speed if not accel else (-speed + math.sqrt(speed * speed + 2 * accel * span)) / accel
    end = _check(path, h, hx, t_max=t_max + 0.05, clear=1, w=w, hh=low)
    if end and tail:
        end = t_max              # (it's past, but its trail is still going by)
    return (path, end + after, d) if end else None


def plan_bubble(hx, h, w, speed, bob=0.0):
    """A bubble floating in high from a side and popping short of the hero, so
    what's in it lands SAFE_GAP px clear of him. Returns (path, seconds, direction) or None."""
    for d in random.sample((1, -1), 2):
        x0 = -float(w) if d > 0 else float(W)
        fish = hx - SAFE_GAP - 16 - 4 if d > 0 else hx + 16 + SAFE_GAP + 4   # where what's in it lands
        if not 0 <= fish <= W - 16:
            continue
        pop = fish - (w - 16) / 2
        t_pop = (pop - x0) / (d * speed)
        if t_pop < 1.0:
            continue
        lift0, phase = 14 + bob, random.uniform(0, 6.3)

        def path(t, x0=x0, d=d, lift0=lift0, phase=phase):
            return x0 + d * speed * t, lift0 + bob * math.sin(phase + t * 2.2)
        return path, t_pop, d
    return None


def plan_thwimp(hx, h, low):
    """A Thwimp hopping in from a side, landing short of the hero, pausing, and
    mostly hopping back out the way it came (now and then on, clean over him).
    Returns (path, seconds, direction) or None."""
    dur, height = THWIMP_HOP
    for d in random.sample((1, -1), 2):
        x0 = -16.0 if d > 0 else float(W)
        lo, hi = (2, hx - SAFE_GAP - 16) if d > 0 else (hx + 16 + SAFE_GAP, W - 18)
        if hi < lo:
            continue
        x1 = random.uniform(lo, hi)
        segs = []                                    # (start, end, from x, to x, height)

        def hops(xa, xb, hgt, n=None):
            n = n or max(1, math.ceil(abs(xb - xa) / 36))
            t = segs[-1][1] if segs else 0.0
            for i in range(n):
                a, b = xa + (xb - xa) * i / n, xa + (xb - xa) * (i + 1) / n
                segs.append((t, t + dur, a, b, hgt))
                t += dur

        def pause(x, p):
            t = segs[-1][1]
            segs.append((t, t + p, x, x, 0))
        hops(x0, x1, height)
        pause(x1, random.uniform(0.6, 1.5))
        landing = list(segs)
        if random.random() < 0.2:                    # on, over him, and off the far side
            hops(x1, W + 2 if d > 0 else -18.0, low + CLEAR + 18, n=2)
        else:
            hops(x1, x0, height)

        def path(t, segs=segs):
            for t0, t1, a, b, hgt in segs:
                if t <= t1:
                    f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
                    return a + (b - a) * f, hgt * 4 * f * (1 - f)
            return segs[-1][3], 0.0
        end = _check(path, h, hx, t_max=segs[-1][1] + 0.1, hh=low)
        if not end and len(segs) > len(landing):     # couldn't clear him: back the way it came
            del segs[len(landing):]
            hops(x1, x0, height)
            end = _check(path, h, hx, t_max=segs[-1][1] + 0.1, hh=low)
        if end:
            return path, segs[-1][1], d
    return None


def plan_fly(hx, h, w):
    """A red Paratroopa (SMW) flying in low from a side, bobbing as it goes,
    turning back SAFE_GAP px short of the hero and flying off the way it came;
    never below the ground. Returns (path, seconds, direction) or None; the path
    also gives which way it's facing."""
    for d in random.sample((1, -1), 2):
        x0 = -float(w) if d > 0 else float(W)
        stop = hx - SAFE_GAP - w if d > 0 else hx + 16 + SAFE_GAP     # its left edge there
        if not -w / 2 < stop < W - w / 2:
            continue                                   # the hero's too near that side
        speed, wait = random.uniform(14, 18), random.uniform(1.2, 2.2)
        arrive = abs(stop - x0) / speed
        base, phase = random.uniform(4, 6), random.uniform(0, 6.3)

        def path(t, x0=x0, d=d, stop=stop, speed=speed, wait=wait, arrive=arrive, base=base, phase=phase):
            bob = base + 3 * math.sin(phase + t * 2.2)
            if t < arrive:
                return x0 + d * speed * t, bob, None, d
            if t < arrive + wait:
                return stop, bob, None, d
            return stop - d * speed * (t - arrive - wait), bob, None, -d
        end = _check(path, h, hx, t_max=2 * arrive + wait + 1, w=w)
        if end:
            return path, end, d
    return None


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
        self.spin = False          # this jump is a spin jump (SMW, onto a Galoomba)
        self.swimming = False      # under water (SMW): strokes, not steps
        self.slippery = False      # on ice (SMW): slow to get going, slides to a stop
        self.vx = 0.0              # px/s across (on ice, where it carries over)
        self.moved = False         # walked this frame
        self.stroke = 0.0          # how far through a swimming stroke (0-1)
        self.trip = False          # under water: this stroll is a swim, not a walk on the seabed
        self.exits = []            # doors and pipes in view he can leave by: [(kind, x, width)]
        self.exit_to = None        # ...the one he's going for: (kind, x, width)
        self.sink = 0.0            # px he's gone down a pipe
        self.exit_t = 0.0          # s he's stood at the door
        self.bob, self.bob_v = 0.0, 0.0   # px off the seabed as he swims, and px/s up
        self.rebound = False       # bounce straight back onto it (a Rex, squashed by the first stomp)
        self.kick_t = 0.0          # s left of his kick pose
        self.away = None           # where he bounces back to, off a Dry Bones' heap
        self.ducking = False       # crouched, as something passes over his head
        self.looking = False       # looking up at something well over his head
        self.high_bounce = False   # bouncing off a Grinder
        self.spin_drop = False     # dropping through what a spin jump just killed
        self.ground_x = 0.0        # where he took off from, in a jump
        self.star = 0.0            # s of star power left
        self.dust = []             # puffs of dust from a skid: [x, age]
        self.dust_t = 0.0
        self.prey = None           # what he's just run into with it
        self.extra_clear = 0       # px higher this jump goes (onto a Grinder)
        self.others = []           # enemies still about but done with (a Dry Bones walking off): keep clear

    def pick_spin(self, enemy):
        """Whether to spin-jump onto this one (a Galoomba or Rex, now and then)."""
        self.spin = bool(self.look.spin) and (
            enemy.spec.get("spiky") or ("puff" in enemy.frames and not enemy.always_kick and not enemy.wingless
                                        and random.random() < SPIN_CHANCE))

    @property
    def clearance(self):
        """How far over an enemy's head he jumps: less the taller he is (SMW's
        22px Mario), as each extra px of him is a px more off the top."""
        return max(1, CLEARANCE - (self.look.stand.h - 16))

    def _prey(self, enemy):
        """With the star: the nearest thing about on foot for him to run into."""
        cands = [o for o in self.others if o.state in ("walk", "rebuilt") and o.on_screen]
        if (enemy and enemy.state in ("walk", "shell", "crumble", "rebuilt") and enemy.on_screen
                and enemy.kind_behaviour not in ("pipe", "wrench")):
            cands.append(enemy)
        return min(cands, key=lambda e: abs(e.x + e.frame.w / 2 - self.x - 8), default=None)

    def _shots_coming(self, e):
        """Something e threw (a bone, magic) is still to pass over him (or just has)."""
        mid = self.x + 8
        return any((mid - sx) * sd > -14 and -12 < sx < W + 12 for sx, slift, sd, age in e.shots)

    @staticmethod
    def _behind(e):
        """Where he'd come down behind a walker he's jumped over (SAFE_GAP clear of its back)."""
        return e.x - 16 - SAFE_GAP if e.dir > 0 else e.x + e.frame.w + SAFE_GAP

    def _blocked(self):
        """Something he's done with but mustn't touch is just ahead (a Dry Bones walking off)."""
        return any(0 <= edge_gap(self.x, o.x, o.frame.w) < SAFE_GAP and (o.x - self.x) * self.dir > 0
                   for o in self.others)

    @property
    def airborne(self):
        return self.state in ("jump", "bounce", "bump")

    @property
    def busy(self):
        """Dealing with an enemy (or walking on/off), so no new enemy yet."""
        return self.state not in ("walk", "idle")

    def face(self, d, skid=True):
        if self.ducking and not self.airborne:
            return                          # ducked, he stays as he is till it's past
        if d != self.dir:
            self.dir = d
            if skid and self.look.skid and not self.swimming:   # (never in water: SMW skids only on land)
                self.skid = SKID_TIME

    @property
    def stroking(self):
        """Under water and swimming (on and off the panel, or a stroll that's a swim),
        rather than standing or walking on the seabed."""
        return self.swimming and (self.state in ("enter", "exit") or (self.state == "walk" and self.trip))

    def walk(self, dt, speed):
        if self.swimming:
            speed *= SWIM_SLOW if self.stroking else SEABED_SLOW
        if self.slippery:
            # slow to pick up speed (and to turn round), however hard his feet are going
            speed *= ICE_SLOW
            target = self.dir * speed
            self.vx += clamp(target - self.vx, -ICE_ACCEL * dt, ICE_ACCEL * dt)
        else:
            self.vx = self.dir * speed
        self.x += self.vx * dt
        self.moved = True

    @property
    def sliding(self):
        """On ice, carried on after he's stopped walking."""
        return self.slippery and not self.moved and abs(self.vx) > 1 and not self.airborne

    def _swim(self, dt, enemy):
        """Under water: a stroke at the start of each swim cycle lifts him a few px off the
        seabed, and he sinks back; not while something's passing over (he stays down)."""
        if not self.swimming or self.airborne:
            self.bob = self.bob_v = 0.0
            return
        moving = self.moved or self.state in ("enter", "exit", "shift")
        if not self.stroking:
            # standing or walking on the seabed: down he settles, no strokes
            self.bob_v = min(self.bob_v - SWIM_DRAG * dt, -SWIM_SINK) if self.bob > 0 else 0.0
            self.bob = max(0.0, self.bob + self.bob_v * dt)
            self.lift = self.bob
            return
        before = self.stroke
        self.stroke = (self.stroke + dt / (3 * SWIM_FRAME * (1 if moving else SWIM_TREAD))) % 1.0
        overhead = self.ducking or (enemy is not None and (
            (enemy.state == "path" and enemy.lift < 32 and edge_gap(self.x, enemy.x, enemy.frame.w) < 24)
            or enemy.shots))
        if self.stroke < before and not overhead and self.bob < 0.5:
            self.bob_v = SWIM_KICK                  # a stroke (back near the seabed): up off it
        self.bob_v = max(self.bob_v - SWIM_DRAG * dt, -SWIM_SINK)
        if overhead:
            self.bob_v = min(self.bob_v, -SWIM_SINK)    # (straight back down)
        self.bob = max(0.0, self.bob + self.bob_v * dt)
        if self.bob == 0.0:
            self.bob_v = max(self.bob_v, 0.0)
        self.lift = self.bob

    def _slide(self, dt, enemy):
        """On ice, when he isn't walking he slides on, slowing (but not into anything)."""
        if not self.slippery or self.airborne:
            self.vx = 0.0 if not self.moved else self.vx
            return
        if self.moved:
            return
        near = enemy is not None and enemy.on_screen and edge_gap(self.x, enemy.x, enemy.frame.w) < SAFE_GAP + 10
        if near:
            self.vx = 0.0                   # (he digs his heels in with something close)
            return
        step = ICE_FRICTION * dt
        self.vx = 0.0 if abs(self.vx) <= step else self.vx - math.copysign(step, self.vx)
        self.x += self.vx * dt

    def update(self, dt, enemy, leaving):
        """Advance; returns 'stomp' or 'kick' when the hero does that to the enemy."""
        if self.state != "jump":
            self.ground_x = self.x      # (so, in a jump, where he took off)
        self.moved = False
        self.anim += dt
        self.timer -= dt
        self.kick_t = max(0.0, self.kick_t - dt)
        self.star = max(0.0, self.star - dt)
        # puffs of dust kicked up from his feet as he skids round (SMW)
        for d in self.dust:
            d[1] += dt
        self.dust = [d for d in self.dust if d[1] < DUST_FRAME * max(len(self.look.dust), 1)]
        self.dust_t -= dt
        if self.skid > 0 and not self.airborne and self.look.dust and self.dust_t <= 0:
            self.dust.append([self.x + 8 - self.dir * 5, 0.0])
            self.dust_t = DUST_EVERY
        self.ducking = self._overhead(enemy)        # (even mid-skid)
        self.looking = not self.ducking and self._look_up(enemy)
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
            if not self._blocked():
                self.walk(dt, RUN_SPEED if self.look.run else WALK_SPEED)    # off at a run
        elif self.state == "to_exit":
            # over to the middle of the door, or of the pipe's mouth
            kind, ex, ew = self.exit_to
            gap = ex + ew / 2 - 8 - self.x
            if abs(gap) <= 0.6:
                self.x, self.state, self.exit_t, self.sink = ex + ew / 2 - 8, kind, 0.0, 0.0
            else:
                self.face(1 if gap > 0 else -1)
                self.walk(dt, WALK_SPEED)
                if abs(ex + ew / 2 - 8 - self.x) > abs(gap):
                    self.x = ex + ew / 2 - 8         # (don't overshoot)
        elif self.state == "pipe":
            self.sink = min(self.sink + PIPE_SINK * dt, art_height(self.look.pipe or self.look.stand) + 2)
        elif self.state == "door":
            self.exit_t += dt               # (looking up at it: up opens a door)
        elif self.state == "shift":                 # stepping over to make room for a hopper
            gap = self.shift_to - self.x
            if abs(gap) <= 0.5:
                self.state, self.timer, self.x = "idle", 0.6, self.shift_to   # right on the spot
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
            elif enemy and enemy.state == "star":
                # The star bouncing in: go and meet it (or, coming his way, wait for it).
                gap = enemy.x - self.x
                self.face(1 if gap > 0 else -1, skid=False)
                if abs(gap) < 12 and enemy.lift < art_height(self.look.stand):
                    event, self.state = "star", "idle"
                elif gap * enemy.dir < 0 and abs(gap) < 30:
                    self.state = "watch"
                else:
                    self.state = "hunt"
                    self.walk(dt, WALK_SPEED)
            elif self.star > 0 and self._prey(enemy):
                # With the star: run straight into it, and it's done for.
                prey = self._prey(enemy)
                self.face(1 if prey.x + prey.frame.w / 2 > self.x + 8 else -1, skid=False)
                if edge_gap(self.x, prey.x, prey.frame.w) < -2:
                    event, self.prey, self.state = "starkill", prey, "hunt"
                else:
                    self.state = "hunt"
                    self.walk(dt, STAR_RUN)
            elif enemy and enemy.sync_at and not enemy.popped and enemy.state == "walk":
                # Timed to the minute: wait for it; the scene says when to jump.
                self.state = "watch"
                self.face(1 if enemy.x > self.x else -1)
            elif enemy and enemy.state == "slide" and (enemy.x + 8 - (self.x + 8)) * enemy.dir < 0:
                # A shell kicked back at him (by a blue Koopa): time a stomp onto it, which stops it.
                gap = abs(enemy.x - self.x)
                self.face(1 if enemy.x > self.x else -1, skid=False)
                self.state = "watch"
                if gap <= abs(enemy.v) * contact_time(enemy.height, self.clearance) + 10:
                    self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, enemy.height, False
                    self.spin = False
            elif enemy and enemy.state == "fly":
                # A Bullet Bill: stand and time a jump onto it, or clean over it.
                # (Or a Grinder rolling along its line: spin-bounce off it, or jump clean over.)
                bullet = enemy
                speed, w = abs(bullet.v), bullet.frame.w
                gap = abs(bullet.x + w / 2 - (self.x + 8))
                coming = (bullet.x + w / 2 - (self.x + 8)) * bullet.dir < 0
                self.face(1 if bullet.x > self.x else -1, skid=False)
                self.state = "watch"
                top = bullet.lift + bullet.height
                grinder = bullet.kind_behaviour == "grinder"
                if coming and bullet.plan == "stomp":
                    extra = 11 if grinder else 0       # well up, so it rolls in under him, not into him
                    contact = contact_time(top, self.clearance + extra)
                    if gap <= speed * contact:
                        self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, top, False
                        self.spin, self.extra_clear = grinder and bool(self.look.spin), extra
                else:
                    over = max(HURDLE_H, top + 12) if grinder else HURDLE_H
                    if coming and gap <= speed * jump_time(over) / 2:
                        # Take off so it passes under us at the top of the jump.
                        self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, over, True
            elif enemy and enemy.state == "flames":
                # Bowser's fireballs raining down either side of him: stand still till they've gone.
                self.state = "watch"
            elif enemy and enemy.kind_behaviour == "pipe" and enemy.state != "walk":
                # Wendy coming up out of her pipe, taunting him, hit or going back down: watch.
                self.state = "watch"
                self.face(1 if enemy.x + enemy.frame.w / 2 > self.x + 8 else -1, skid=False)
            elif enemy and enemy.state in ("rise", "aim", "throw", "wait", "appear", "vanish", "windup", "leave", "drop",
                                           "clap", "punt", "kick", "look", "hang", "swoop", "emerge", "popout"):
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
                if enemy.kind_behaviour == "hop":
                    pass                    # a Paratroopa bouncing over: he just looks up at it
                elif enemy.kind_behaviour != "float" or enemy.path_frame == 1:
                    self.face(1 if enemy.x > self.x else -1)
            elif enemy and enemy.state == "crumble":
                # Step back from the heap of bones so it can get up and go.
                gap = enemy.x - self.x
                if (edge_gap(self.x, enemy.x, enemy.frame.w) < SAFE_GAP + 4
                        and -4 < self.x - (1 if gap > 0 else -1) < W - 12):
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
            elif walking and walking.spec.get("spiky") and edge_gap(self.x, walking.x, walking.frame.w) <= SAFE_GAP + 2 \
                    and not -4 <= self._behind(walking) <= W - 12 and -4 < self.x - (1 if walking.x > self.x else -1) < W - 12:
                # A Spiny: back off till there's room behind it to come down after the spin jump.
                self.state = "hunt"
                self.face(-1 if walking.x > self.x else 1, skid=False)
                self.walk(dt, WALK_SPEED)
            elif walking and self._shots_coming(walking):
                # A bone or magic still on its way over him: wait (ducked) till it's past before
                # going for the one who threw it, backing off if it comes too close meanwhile.
                gap = walking.x - self.x
                away = -1 if gap > 0 else 1
                if (edge_gap(self.x, walking.x, walking.frame.w) < SAFE_GAP - 2 and not walking.still
                        and not self.ducking and -4 < self.x + away < W - 12):
                    self.state = "hunt"
                    self.face(away, skid=False)
                    self.walk(dt, WALK_SPEED)
                else:
                    self.state = "watch"
                    self.face(-away, skid=False)
            elif walking:
                gap = walking.x - self.x
                self.face(1 if gap > 0 else -1)
                if edge_gap(self.x, walking.x, walking.frame.w) <= SAFE_GAP:
                    self.state, self.air_t, self.jump_h, self.hurdle = "jump", 0.0, walking.lift + walking.height, False
                    self.pick_spin(walking)
                elif walking.walked < walking.depth:
                    self.state = "watch"      # let it come in a way first
                else:
                    self.state = "hunt"
                    self.walk(dt, HUNT_SPEED)
            elif shell and shell.naked and shell.naked["state"] in ("catch", "kick"):
                self.state = "watch"                    # a blue Koopa's got it under its foot
                self.face(1 if shell.x > self.x else -1, skid=False)
            elif shell and shell.naked and shell.naked["state"] != "dead" and (
                    not shell.kick_plan
                    or (abs(shell.x - self.x) > 17 and edge_gap(self.x, shell.naked["x"], 16) < SAFE_GAP
                        and (shell.naked["x"] - shell.x) * (self.x - shell.x) > 0)):   # (on his side of it)
                # The Koopa that came out of it: let it get back in (or, if it's near, keep clear of it).
                n = shell.naked
                self.face(1 if n["x"] > self.x else -1, skid=False)
                near = edge_gap(self.x, n["x"], 16) < SAFE_GAP
                if not near and n["state"] in ("back", "hop_in") and edge_gap(self.x, shell.x, 16) < SAFE_GAP:
                    n = {"x": shell.x}      # it'll be a whole Koopa there: clear of the shell, too
                    near = True
                room = -4 < self.x - (1 if n["x"] > self.x else -1) < W - 12
                if near and room:
                    self.state = "hunt"
                    self.face(-1 if n["x"] > self.x else 1, skid=False)
                    self.walk(dt, WALK_SPEED)
                elif near and abs(shell.x - self.x) <= 17:
                    # backed up against the edge: kick the shell at it after all
                    event = "kick"
                    self.state, self.timer, self.kick_t = "idle", random.uniform(1.5, 3), KICK_POSE
                else:
                    self.state = "watch"
            elif shell:
                gap = shell.x - self.x
                self.state = "kick"
                self.face(1 if gap > 0 else -1)
                if abs(gap) <= 17:
                    event = "kick"
                    self.state, self.timer = "idle", random.uniform(1.5, 3)
                    self.kick_t = KICK_POSE
                else:
                    self.walk(dt, WALK_SPEED)
            elif self.hold:
                self.state = "idle"
            elif self.state in ("watch", "hunt", "kick"):
                self.state, self.timer = "idle", random.uniform(0.5, 1.5)
            elif leaving and self.exits and random.random() < EXIT_CHANCE:
                # By a door or down a pipe; the next scene he walks on from either side.
                self.exit_to = random.choice(self.exits)
                self.state, self.exit_dir = "to_exit", random.choice((-1, 1))
            elif leaving:
                # Off by the nearer side, mostly; the next scene he walks on from the other.
                near = 1 if self.x + 8 > W / 2 else -1
                side = near if random.random() < 0.75 else -near
                if any((o.x - self.x) * side > 0 for o in self.others):
                    side = -side                    # not off after a Dry Bones walking that way
                self.state, self.exit_dir = "exit", side
            elif self.state == "walk":
                if self._blocked():
                    self.face(-self.dir)            # not into a Dry Bones walking off
                self.walk(dt, WALK_SPEED)
                if self.x < self.lo or self.x > self.hi:
                    self.x = clamp(self.x, self.lo, self.hi)
                    self.face(-self.dir)
                if self.timer <= 0:
                    self.state, self.timer = "idle", random.uniform(1, 4)
            elif self.timer <= 0:
                self.state, self.timer = "walk", random.uniform(2, 6)
                self.trip = self.swimming and random.random() < SWIM_TRIP   # (under water: swim it)
                if random.random() < 0.5:
                    self.face(-self.dir)
        elif self.state == "jump":
            h = self.jump_h
            peak, total = h + self.clearance + self.extra_clear, jump_time(h)
            self.air_t += dt
            f = self.air_t / total
            self.lift = peak * arc(f)
            # Steer so we come down on its head.
            land_f = contact_f(h, peak)
            t_left = max(land_f * total - self.air_t, 0.05)
            target = walking or (enemy if enemy and enemy.state in ("fly", "slide") and not self.hurdle else None)
            if self.hurdle:
                vx = 0.0                            # straight up and down; it goes under us
            elif target and f < 0.5 and self.lift < target.lift + target.height / 2:
                vx = 0.0                            # up first: not into its side
            elif target:
                aim = target.x + (target.frame.w - 16) / 2 + target.v * t_left   # over its middle
                vx = clamp((aim - self.x) / t_left, -JUMP_VX, JUMP_VX)
            else:
                vx = self.dir * WALK_SPEED
            self.x += vx * dt
            near = (target and not self.hurdle and abs(target.x + (target.frame.w - 16) / 2 - self.x) < 11
                    and abs(target.lift + target.height - h) < 5)
            if near and f >= land_f:
                self.state, self.air_t, self.lift = "bounce", 0.0, h
                event = "stomp"
            elif f >= 1:
                self.state, self.lift, self.timer, self.extra_clear = "idle", 0.0, 0.5, 0
        elif self.state == "bump":
            self.air_t += dt
            f = min(self.air_t / BUMP_TIME, 1.0)
            self.lift = BUMP_HEIGHT * math.sin(math.pi * f)
            if f >= 1:
                self.state, self.lift, self.timer = "idle", 0.0, random.uniform(1, 2)
        elif self.state == "bounce" and self.rebound and enemy and enemy.small and enemy.state in ("shrink", "walk"):
            # Off a Rex's head and straight back down on its squashed self.
            self.air_t += dt
            f = min(self.air_t / BOUNCE_TIME, 1.0)
            low = enemy.height
            self.lift = (1 - f) * self.jump_h + f * low + (self.clearance + 1) * arc(f)
            t_left = max(BOUNCE_TIME - self.air_t, 0.05)
            aim = enemy.x + enemy.v * t_left
            self.x += clamp((aim - self.x) / t_left, -40, 40) * dt
            if f >= 1:
                self.state, self.air_t, self.jump_h, self.lift, self.rebound = "bounce", 0.0, low, low, False
                event = "stomp"
        elif self.state == "bounce" and self.spin_drop:
            # A spin jump goes right through what it kills, with hardly a bounce
            # (the game gives him 1/2 px a frame up): he just drops to the ground.
            self.air_t += dt
            f = min(self.air_t / SPIN_DROP, 1.0)
            self.lift = self.jump_h * (1 - f * f)
            if f >= 1:
                self.state, self.lift, self.timer, self.spin_drop = "idle", 0.0, random.uniform(0.8, 2), False
        elif self.state == "bounce":
            self.air_t += dt
            f = min(self.air_t / (BOUNCE_TIME * (1.6 if self.high_bounce else 1)), 1.0)
            if self.high_bounce:                     # off a Grinder: up while it rolls on under, then down
                self.lift = (self.jump_h + 6 * math.sin(math.pi * f / 0.5) if f < 0.5
                             else self.jump_h * (1 - ((f - 0.5) / 0.5) ** 2))
            else:
                # (higher off a Spiny's back or a Dry Bones' heap, to clear it on the way behind it:
                # the game bounces him off at 3 px a frame)
                rise = BACK_BOUNCE if self.away is not None else self.clearance + 1
                self.lift = (1 - f) * self.jump_h + rise * arc(f)
            if enemy and enemy.state == "crumble" and self.away is None:
                # Off a Dry Bones' heap and down just beside it, on the roomier side (as close as
                # off anything else); he steps back clear of it while it lies there.
                left = enemy.x - HEAP_GAP - 16
                right = enemy.x + enemy.frame.w + HEAP_GAP
                self.away = left if left + 4 > W - 12 - right else right
            if self.away is not None:               # (or off a Spiny's back, to behind it)
                to = clamp(self.away, -4, W - 12)
                t_left = max(BOUNCE_TIME - self.air_t, 0.05)
                self.x += clamp((to - self.x) / t_left, -JUMP_VX, JUMP_VX) * dt
            else:
                self.walk(dt, 6)
            if f >= 1:
                self.state, self.lift, self.timer, self.away = "idle", 0.0, random.uniform(0.8, 2), None
                self.high_bounce = False
        self._slide(dt, enemy)
        self._swim(dt, enemy)
        if self.state not in ("enter", "exit"):
            self.x = clamp(self.x, -4, W - 12)
        self.ducking = self._overhead(enemy)
        self.looking = not self.ducking and self._look_up(enemy)
        return event

    def _look_up(self, enemy):
        """Something well over his head to watch: Bowser's fireballs coming down,
        or a hopper or flier passing high over him."""
        if not self.look.look_up or self.airborne or not enemy:
            return False
        if enemy.state == "flames":
            return enemy.falling
        if enemy.state != "path":
            return False
        if enemy.kind_behaviour == "hop":            # a Paratroopa: all the while it's coming over him
            return edge_gap(self.x, enemy.x, enemy.frame.w) < 10 and enemy.lift >= art_height(self.look.stand) + 2
        return (edge_gap(self.x, enemy.x, enemy.frame.w) < 6
                and art_height(self.look.stand) + 2 <= enemy.lift < art_height(self.look.stand) + 30)

    @property
    def low(self):
        """How tall he can make himself for something to pass over: crouched if he can."""
        return art_height(self.look.duck or self.look.stand)

    def _overhead(self, enemy):
        """Something passing by is right over him, low enough to touch his head
        standing but not crouched: duck (if he can)."""
        look = self.look
        if not look.duck or self.airborne or not enemy:
            return False
        low, high = art_height(look.duck), art_height(look.stand) + 2
        for sx, slift, sd, age in enemy.shots:      # a bone, magic or a baseball coming over
            if edge_gap(self.x, sx - 6, 12) < 4 and low <= slift < high:
                return True
        if enemy.state != "path" or enemy.kind_behaviour == "hop":   # (its hops clear him standing)
            return False
        if enemy.spec.get("followers"):            # Boo Buddies: any of them
            lifts = [enemy.path(enemy.t - k * enemy.spec["lag"])[:2] for k in range(enemy.spec["followers"] + 1)]
            return any(edge_gap(self.x, x, enemy.frame.w) < 4 and low <= lift < high for x, lift in lifts)
        return edge_gap(self.x, enemy.x, enemy.frame.w) < 4 and low <= enemy.lift < high

    @property
    def offstage(self):
        return self.state == "exit" and (self.x > W + 1 if self.exit_dir > 0 else self.x < -17)

    @property
    def gone_in(self):
        """All the way down the pipe, or at the door long enough: the screen can go dark."""
        if self.state == "pipe":
            return self.sink >= art_height(self.look.pipe or self.look.stand) + 2
        return self.state == "door" and self.exit_t >= DOOR_HOLD

    def draw(self, img, light):
        look = self.look
        if not self.airborne:
            self.spin = False
        if self.state == "pipe":
            # facing out of the screen, sinking into the pipe (only what's above its mouth shows)
            frame = look.pipe or look.stand
            im = frame.get(False, light)
            keep = frame.h - round(self.sink)
            if keep > 0:
                im = im.crop((0, 0, frame.w, keep))
                img.paste(im, (int(self.x), GROUND_Y - frame.h + round(self.sink)), im)
            return
        if self.ducking:
            frame = look.duck
        elif self.looking or (self.state == "door" and look.look_up):
            frame = look.look_up
        elif self.kick_t > 0 and look.kick and not self.airborne:
            frame = look.kick
        elif self.airborne and self.spin:
            frame = look.spin[int(self.anim / SPIN_FRAME) % len(look.spin)]
        elif self.airborne and look.jump:
            frame = look.jump
        elif self.skid > 0 and look.skid:
            frame = look.skid
        elif self.swimming and look.swim and (self.stroking or self.bob > 0):
            # strokes, faster as he goes along, slower treading water
            # the stroke's frames, in step with the lift each stroke gives him
            frame = look.swim[min(int(self.stroke * len(look.swim)), len(look.swim) - 1)]
        elif look.run and (self.state == "exit" or (self.state == "hunt" and self.star > 0)):
            frame = look.run[int(self.anim / (look.walk_frame_time * RUN_FRAME)) % len(look.run)]
        elif self.sliding:
            frame = look.skid if (self.vx > 0) != (self.dir > 0) and look.skid else look.stand
        elif self.state in ("walk", "hunt", "kick", "enter", "exit", "shift", "to_exit") and look.walk:
            # (on ice his feet race; on the seabed they plod: SMW steps every 8 frames at that
            # pace against 6 at a walk)
            ft = look.walk_frame_time * (ICE_STEPS if self.slippery else 1.35 if self.swimming else 1)
            frame = look.walk[int(self.anim / ft) % len(look.walk)]
        else:
            frame = look.stand
        im = frame.get(self.dir < 0, light)
        for dx, age in self.dust:
            d = look.dust[min(int(age / DUST_FRAME), len(look.dust) - 1)]
            dim = d.get(False, light)
            img.paste(dim, (round(dx - d.w / 2), GROUND_Y - 2 - d.h // 2), dim)
        if self.star > 0:
            # flashing through the colours with the star (more slowly as it runs out)
            k = int(self.anim / (STAR_FLASH if self.star > STAR_TAIL else STAR_FLASH * 3)) % 4
            if k:
                im = _hue_shift(im, k * 64)
        img.paste(im, (int(self.x), GROUND_Y - frame.h - round(self.lift)), im)
        if look.kick_fx and self.kick_t > KICK_POSE - KICK_FX and not self.airborne:
            # the burst where his foot meets it, on the side he's kicking
            fx = look.kick_fx[0 if self.dir > 0 else -1]
            fim = fx.get(False, light)
            img.paste(fim, (round(self.x + 8 + self.dir * 11 - fx.w / 2), GROUND_Y - 6 - fx.h // 2), fim)


class MarioScene(Scene):
    SKY_PALETTE = MARIO_SKY

    def __init__(self, cast, theme_file=THEME_FILE, playlist_file=None, games=None, **kw):
        """playlist_file: where to keep the shuffled run through the scenes, so a
        restart carries on with it instead of starting a fresh shuffle.
        games: only these games' levels (["SMW"]); all of them if None."""
        super().__init__(cast=cast, **kw)
        self.base_clock_size = self.clock_size
        theme = json.loads(theme_file.read_text())
        if games:
            theme["levels"] = [lv for lv in theme["levels"] if lv.get("game", "SMB1") in games] or theme["levels"]
        folder = theme_file.parent
        sheets = {}

        def sheet(name):
            if name not in sheets:
                sheets[name] = Image.open(folder / name).convert("RGBA")
            return sheets[name]

        smoke = []                       # SMW's puff of smoke, for a spin-jumped Galoomba
        if "smoke" in theme:
            spec = theme["smoke"]
            smoke = [_cut(sheet(spec["sheet"]), o, spec["size"], spec.get("transparent")) for o in spec["frames"]]
        self.enemy_kinds = {}
        for kind, spec in theme["enemies"].items():
            src, size, key = sheet(spec["sheet"]), spec["size"], spec.get("transparent")

            def cut_frames(origins_by_name):
                return {name: ([_cut(src, o, size, key) for o in origins]
                               if isinstance(origins[0], list) else _cut(src, origins, size, key))
                        for name, origins in origins_by_name.items()}
            def finish(frames):
                if spec.get("stomped") == "flip":   # a Galoomba: on its back once stomped
                    frames["flipped"] = frames.get("knocked") or [     # (a Mechakoopa: knocked flat, key turning)
                        Sprite.from_image(f.image.transpose(Image.FLIP_TOP_BOTTOM)) for f in frames["walk"]]
                if (spec.get("stomped") in ("flip", "shrink") or spec.get("spin")) and smoke:
                    frames["puff"] = smoke          # what a spin jump leaves of it
                # the rest of its entry the enemy itself needs
                frames["_spec"] = {k: v for k, v in spec.items()
                                   if k in ("explodes", "spiky", "shot", "speed", "bob", "followers", "lag", "daze", "accel", "catches", "wingless", "stomped")}
                return frames
            frames = finish(cut_frames(spec["frames"]))
            # its colours indoors (SMB1's underground Goombas...): the same enemy otherwise
            variants = {v: finish(cut_frames(spec[v])) for v in ("underground", "castle") if v in spec}
            self.enemy_kinds[kind] = (frames, variants, spec.get("faces") == "left",
                                      spec.get("behaviour", "walk"))

        built, self.drifts = {}, {}
        scenes_file = theme_file.parent / SCENES_FILE.name
        if scenes_file.exists():                     # scenes built from the tileset
            data = json.loads(scenes_file.read_text())
            for sc in data["scenes"]:
                key = (sc["level"], sc["x"], sc["top"])
                if "image" in sc:                    # cut whole, with its own background (SMW)
                    atlas = sheet(sc["image"])
                    cut = lambda xy: atlas.crop((xy[0], xy[1], xy[0] + W, xy[1] + H))
                    built[key] = (cut(sc["fg"]), sc["underwater"], sc["background"] == "black",
                                  ([Sprite.from_image(cut(b)) for b in sc["bg"]], sc.get("fps", 0)),
                                  ([Sprite.from_image(cut(f)) for f in sc["fg_steps"]], sc["fg_fps"])
                                  if "fg_steps" in sc else None)
                    if "drift" in sc:            # a layer drifting across in front (SMW's fish)
                        band = Image.new("RGBA", (W * len(sc["drift"]), H))
                        for i, xy in enumerate(sc["drift"]):
                            band.paste(cut(xy), (i * W, 0))
                        self.drifts[key] = (Sprite.from_image(band), sc["drift_speed"] * DRIFT_SCALE)
                    continue
                tiles = sheet(sc.get("tileset") or data["tileset"])
                built[key] = (self._from_tiles(tiles, sc, sheet), sc["underwater"], sc["background"] == "black",
                              None, None)

        self.levels = []
        for level in theme["levels"]:
            night = level.get("night", False)           # black sky drawn into the scene
            pieces = []
            for x, lo, hi, *row in level["pieces"]:
                top = row[0] if row else level["top"]
                if (level["name"], x, top) in built:
                    # indoors = a black background (underground, castle), not just no sky
                    # in view (a big hill can fill a scene)
                    img, underwater, dark, backdrop, steps = built[(level["name"], x, top)]
                    indoor = (dark or underwater) and not night
                else:                                   # no tiles for it: cut from the level map
                    if not (folder / level["sheet"]).exists():
                        # a scene saved since the last build, and its map isn't here (the Pi
                        # doesn't get the stage maps): leave it out till the scenes are rebuilt
                        log.warning("no built scene or map for %s at %d, %d: skipped", level.get("name"), x, top)
                        continue
                    src, sky = sheet(level["sheet"]), tuple(level["sky"])
                    img = src.crop((x, top, x + W, top + H))
                    data = [(0, 0, 0, 0) if p[:3] == sky else p for p in img.getdata()]
                    img.putdata(data)
                    underwater = sum(p[:3] == WATER for p in data) > W * H // 4
                    indoor = all(p[3] for p in data) and not night
                    backdrop = steps = None
                # backdrop: (frames, fps) of a background layer between the sky and the scene (SMW);
                # steps: (frames, fps) of the scene itself when its tiles animate (SMW ?-blocks, coins...)
                pieces.append((Sprite.from_image(img), lo, hi, indoor, underwater, (level.get("name", ""), x, top),
                               backdrop, steps))
            if not pieces:
                continue
            self.levels.append({"name": level.get("name", ""), "pieces": pieces,
                                "game": level.get("game", "SMB1"),
                                # a level can keep its own day sky (SMB3's desert levels)
                                "palette": (dict(SKY, day=(tuple(level["day_sky"]),) * 2)
                                            if "day_sky" in level else None),
                                "enemies": level.get("enemies", {"goomba": 1}),
                                "pipes": level.get("pipes", []),          # Wendy's castle
                                "grinder_line": level.get("grinder_line"),
                                "one_of": level.get("one_of"),
                                "exits": level.get("exits", []),          # doors and pipes he can leave by
                                "slippery": level.get("slippery", False),   # ice (SMW)
                                "indoor": level.get("indoor", "underground"),
                                "night": level.get("night", False)})

        def oneup(spec):
            src, key = sheet(spec["sheet"]), spec.get("transparent")
            return {"frames": {"walk": [_cut(src, spec["frame"], spec["size"], key)]},
                    "label": _cut(src, spec["label"], None, key),
                    "chance": spec.get("chance", 0.05)}
        # the 1-up mushroom: the theme's, or a game's own ("games": {"SMW": {"oneup": ...}})
        self.oneups = {None: oneup(theme["oneup"]) if "oneup" in theme else None}
        for game, spec in theme.get("games", {}).items():
            if "oneup" in spec:
                self.oneups[game] = oneup(dict(theme.get("oneup", {}), **spec["oneup"]))
        # the star, for a game that has one ("games": {"SMW": {"star": ...}})
        self.starmen = {}
        for game, spec in theme.get("games", {}).items():
            if "star" in spec:
                st = spec["star"]
                src = sheet(st["sheet"])
                self.starmen[game] = {"frames": {"walk": [_cut(src, o, st["size"], st.get("transparent"))
                                                        for o in st["frames"]]},
                                    "chance": st.get("chance", 0.05)}
        self.to_change = 60.0        # s till the next minute change
        self.fade, self.fading_in = 0.0, False   # to black, leaving by a door or pipe
        self.popups = []             # "1UP"s floating up: [sprite, x, y, seconds left]
        self.walking_off = []            # Dry Bones back on their feet, walking off (harmless now)
        self.bubbles = []            # underwater: air from the hero, [x, y, age]
        self.bubble_timer = 1.0
        self.bubble = None
        self.game_bubbles = {}       # a game's own bubble ("games": {"SMW": {"bubble": ...}})
        if "bubble" in theme:
            spec = theme["bubble"]
            self.bubble = _cut(sheet(spec["sheet"]), spec["frame"], None, spec.get("transparent"))
        for game, gspec in theme.get("games", {}).items():
            if "bubble" in gspec:
                spec = gspec["bubble"]
                self.game_bubbles[game] = _cut(sheet(spec["sheet"]), spec["frame"], None, spec.get("transparent"))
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
        star = getattr(getattr(self, "hero", None), "star", 0.0)    # what's left of a star carries on
        self.hero = Hero(random.choices(looks, weights)[0], lo, hi, self.heading)
        self.hero.star = star
        self.hero.swimming = bool(self.level["pieces"][self.piece_i][4] and self.hero.look.swim)
        self.hero.slippery = bool(self.level.get("slippery"))
        palette = self.level["palette"] or self.palettes.get(game, MARIO_SKY)
        if palette is not self.SKY_PALETTE:            # this game's own day sky
            self.SKY_PALETTE, self._sky_cache = palette, (None, None)
        self.enemy = None
        self.walking_off = []
        self.star_given = False
        # SMW's own HUD digits for the clock in an SMW scene
        self.clock_size = "smw" if self.level.get("game") == "SMW" else self.base_clock_size
        # A level can have groups that never meet: one is picked for the scene (Wendy or Lemmy)
        groups = self.level.get("one_of") or []
        mine = random.choice(groups) if groups else []
        self.left_out = {k for g in groups if g is not mine for k in g}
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
    def oneup(self):
        """This level's game's 1-up mushroom (and its "1UP"), or None."""
        return self.oneups.get(self.level.get("game", "SMB1"), self.oneups[None])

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

    def _paratroopa_plan(self, frames):
        """Where a red Paratroopa comes in from and hovers: (direction, stop) with all of it
        in view, SAFE_GAP short of him; None if neither side has room."""
        hx, w = self.hero.x, frames["walk"][0].w
        sides = [(d, hx - SAFE_GAP - w + 1 if d > 0 else hx + 16 + SAFE_GAP - 1) for d in (1, -1)]
        sides = [(d, stop) for d, stop in sides if 0 <= stop <= W - w]
        return random.choice(sides) if sides else None

    def _paratroopa(self, kind, frames, faces_left, d, stop):
        """A red Paratroopa flying in from the d side to hover at stop."""
        w = frames["walk"][0].w
        e = Enemy(kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "fly")
        e.state, e.speed = "walk", PARA_SPEED
        e.hover = [stop, random.uniform(3, 5), 0.0]
        e.lift = e.hover[1]
        wf, _, wl, _ = self.enemy_kinds[frames["_spec"]["wingless"]]
        e.wingless = (wf, wl)
        return e

    def _exits_in_view(self):
        """The level's doors and pipes ([kind, x, width] on the stage) all in this scene."""
        px = self.level["pieces"][self.piece_i][5][1]
        return [(kind, x - px, w) for kind, x, w in self.level.get("exits", []) if 0 <= x - px and x - px + w <= W]

    @property
    def _clearing(self):
        """Something done with is still walking off (a Dry Bones back on its feet, a
        Spiny): nothing new comes in till it's gone (with the star, he's after it)."""
        return self.hero.star <= 0 and any(-o.frame.w < o.x < W for o in self.walking_off)

    @property
    def weights(self):
        """This scene's enemy mix: the level's, less any group left out of it."""
        return {k: w for k, w in self.level["enemies"].items() if k not in getattr(self, "left_out", ())}

    def _spawn(self, kind=None):
        weights = self.weights
        if (kind is None and self.oneup and not self.underwater
                and random.random() < self.oneup["chance"]):
            self._spawn_oneup()
            return
        star = self.starmen.get(self.level.get("game", "SMB1"))
        if kind is None and self.to_change < SYNC_QUIET + 10:
            # nothing that takes a while to see off (a red Paratroopa's three stomps) just before
            # the quiet spell ahead of the minute
            weights = {k: wt for k, wt in weights.items()
                       if not self.enemy_kinds[k][0]["_spec"].get("wingless")} or weights
        if kind is None and self.hero.star > 0:
            # with the star: only things on foot, for him to run into
            walkers = {k: wt for k, wt in weights.items()
                       if self.enemy_kinds[k][3] in ("walk", "bones")
                       or self.enemy_kinds[k][0]["_spec"].get("wingless")}
            weights = walkers or weights
        if (kind is None and star and not self.underwater and not self.star_given and self.hero.star <= 0
                and random.random() < star["chance"]
                and self.to_change > SYNC_QUIET + STAR_TIME + 10
                and any(self.enemy_kinds[k][3] in ("walk", "bones") for k in weights)):
            # the star, bouncing in from the side he's not at
            d = 1 if self.hero.x > W / 2 else -1
            self.enemy = Enemy("star", star["frames"], False, -16 if d > 0 else W, d, "star")
            self.star_given = True                       # (one a scene at most)
            return
        if not weights:
            return
        kind = kind or random.choices(list(weights), list(weights.values()))[0]
        frames, variants, faces_left, behaviour = self.enemy_kinds[kind]
        if self.indoor:
            frames = variants.get(self.level["indoor"], variants.get("underground", frames))
        if behaviour == "grinder" and self._grinder_lift() is None:
            # no line for it in this scene: something else
            others = {k: w for k, w in weights.items() if self.enemy_kinds[k][3] != "grinder"}
            if not others:
                self.enemy_timer = 1.0
                return
            kind = random.choices(list(others), list(others.values()))[0]
            frames, variants, faces_left, behaviour = self.enemy_kinds[kind]
        if behaviour in ("leap", "arc", "hop", "swim", "doze", "flame", "float", "blooper", "fly", "zigzag",
                         "overhead", "bubble", "thwimp") and not frames["_spec"].get("wingless"):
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
                # A bounce clean over him standing, wherever he is: he just looks up as it goes over.
                d = hop_side(self.hero.x)
                plan = plan_hops(self.hero.x, h, d, frames["walk"][0].w, art_height(self.hero.look.stand))
            elif behaviour == "doze":
                plan = plan_doze(self.hero.x, h, frames["walk"][0].w, art_height(self.hero.look.stand))
            elif behaviour == "swim":
                plan = plan_swim(self.hero.x, h, frames["_spec"].get("speed"), frames["_spec"].get("bob", 0))
            elif behaviour == "flame":
                plan = plan_flame(self.hero.x, h, frames["walk"][0].w)
            elif behaviour == "float":
                plan = plan_boo(self.hero.x, self.hero.dir)
                if plan is None:                       # his back's to a wall: turn round first
                    self.hero.face(-self.hero.dir, skid=False)
                    plan = plan_boo(self.hero.x, self.hero.dir)
            elif behaviour == "blooper":
                plan = plan_blooper(self.hero.x, h)
            elif behaviour == "fly":
                plan = plan_fly(self.hero.x, h, frames["walk"][0].w)
            elif behaviour == "zigzag":
                plan = plan_zigzag(self.hero.x, h, self.hero.low)
            elif behaviour == "overhead":
                sp = frames["_spec"]
                trail = frames.get("trail")
                plan = plan_overhead(self.hero.x, h, frames["walk"][0].w, self.hero.low, sp.get("speed", 12),
                                     sp.get("bob", 0), sp.get("followers", 0) * sp.get("lag", 0),
                                     sp.get("accel", 0), 2 * trail[0].w + 2 if trail else 0)
            elif behaviour == "bubble":
                sp = frames["_spec"]
                plan = plan_bubble(self.hero.x, h, frames["walk"][0].w, sp.get("speed", 9), sp.get("bob", 0))
            elif behaviour == "thwimp":
                plan = plan_thwimp(self.hero.x, h, self.hero.low)
            else:
                plan = plan_arc(self.hero.x, h)
            if plan is None and behaviour in ("bubble", "thwimp", "doze", "fly"):
                # These need room to one side of him (to land, settle or pop short of him):
                # standing mid-panel, he steps over towards the nearer side first.
                spot = 38.0 if self.hero.x + 8 > W / 2 else 10.0
                if abs(self.hero.x - spot) > 0.5:
                    self.hero.state, self.hero.shift_to = "shift", spot
                    self.pending = kind
                    return
            if plan is None:
                self.enemy_timer = 1.0
                return
            path, seconds, d = plan
            self.enemy = Enemy(kind, frames, faces_left, 0, d, behaviour)
            self.enemy.follow(path, seconds)
            return
        if behaviour == "fly" and frames["_spec"].get("wingless") in self.enemy_kinds:
            # A red Paratroopa: flies in low from the side with room and hovers SAFE_GAP short of him.
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            plan = self._paratroopa_plan(frames)
            if plan is None:                             # step over towards a side first
                self.hero.state, self.hero.shift_to = "shift", (38.0 if self.hero.x + 8 > W / 2 else 10.0)
                self.pending = kind
                return
            self.enemy = self._paratroopa(kind, frames, faces_left, *plan)
            return
        if behaviour == "superkoopa":
            # Flying in, either just over his head (he ducks) or level with him (he jumps on it).
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            sp, w = frames["_spec"], frames["walk"][0].w
            if random.random() < 0.5:
                plan = plan_overhead(self.hero.x, frames["walk"][0].h, w, self.hero.low, sp.get("speed", 34), sp.get("bob", 0))
                if plan:
                    path, seconds, d = plan
                    self.enemy = Enemy(kind, frames, faces_left, 0, d, "superkoopa")
                    self.enemy.follow(path, seconds)
                    return
            # level with him, gliding in slowly enough for him to hop up and come down on it
            d = random.choice((1, -1))
            e = Enemy(kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "superkoopa")
            e.speed, e.lift, e.flips = SUPER_GLIDE, 3.0, True
            self.enemy = e
            return
        if behaviour in ("swoop", "mole"):
            # A Swooper hanging at the top a way off, or a Monty Mole coming up out of the
            # ground a way off: both then come straight at him.
            if self.hero.state != "idle":
                self.pending = kind
                return
            hx, w = self.hero.x, frames["walk"][0].w
            lo, hi = (24, 40) if behaviour == "swoop" else MOLE_GAP
            spots = []
            for d in (-1, 1):
                for gap in range(lo, hi + 1, 2):
                    x = hx + 16 + gap if d > 0 else hx - gap - w
                    if 0 <= x <= W - w:
                        spots.append(float(x))
            if not spots:
                self.hero.state, self.hero.shift_to = "shift", (W - 16 if hx + 8 > W / 2 else 0)
                self.pending = kind
                return
            self.pending = None
            x = random.choice(spots)
            e = Enemy(kind, frames, faces_left, x, 1 if hx > x else -1, behaviour)
            if behaviour == "swoop":
                e.lift = float(GROUND_Y - frames["hang"].h)     # hanging from the top
            self.enemy = e
            return
        if behaviour == "flames":
            if self.hero.state != "idle":
                self.pending = kind
                return
            # They come down 32 px apart on the floor tiles: he stands in a 16 px gap between two.
            room_x = -self.level["pieces"][self.piece_i][5][1]          # the room's left edge on the panel
            if getattr(self, "flame_start", None) is None:
                self.flame_start = 16 * random.randrange(FLAME_ROOM // 16)
            gap = [px for px in range(-4, W - 11)
                   if (px - room_x - self.flame_start - 16) % FLAME_STEP == 0]
            spot = min(gap, key=lambda px: abs(px - self.hero.x))
            if abs(self.hero.x - spot) > 0.5:
                self.hero.state, self.hero.shift_to = "shift", float(spot)
                self.pending = kind
                return
            self.pending = None
            self.enemy = Enemy(kind, frames, False, room_x, 1, "flames")
            self.enemy.drop_flames(room_x, self.flame_start)
            self.flame_start = None
            return
        if behaviour in ("magikoopa", "chuck", "grinder"):
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            hx, w = self.hero.x, frames["walk"][0].w
            if behaviour == "magikoopa":
                # fades in a little way off, facing him
                spots = [x for x in (hx - SAFE_GAP - w - random.uniform(0, 6), hx + 16 + SAFE_GAP + random.uniform(0, 6))
                         if 0 <= x <= W - w]
                if not spots:                       # step over to one side first, then he comes
                    self.hero.state, self.hero.shift_to = "shift", (W - 16 if hx + 8 > W / 2 else 0)
                    self.pending = kind
                    return
                x = random.choice(spots)
                self.enemy = Enemy(kind, frames, faces_left, x, 1 if hx > x else -1, "magikoopa")
            elif behaviour == "chuck":
                # steps in at the edge further from him
                left = hx + 8 > W / 2
                if (hx if left else W - 16 - hx) < w + SAFE_GAP:
                    # step over towards the other side first, then he comes
                    self.hero.state, self.hero.shift_to = "shift", (W - 16 if left else 0)
                    self.pending = kind
                    return
                # charging in from off the side, to stop at its edge
                x, d = (-float(w), 1) if left else (float(W), -1)
                self.enemy = Enemy(kind, frames, False, x, d, "chuck")
                self.enemy.target_x = 0.0 if left else float(W - w)
                # pitching, hopping and clapping, punting footballs, or just looking round;
                # punting only with the hero over at the far edge, for the ball to clear him
                self.enemy.plan = getattr(self, "chuck_plan", None) or random.choice(("pitch", "clap", "pass", "lookout"))
                self.chuck_plan = None
                far = W - 16 if left else 0
                if self.enemy.plan == "pass" and abs(hx - far) > 1:
                    self.enemy, self.chuck_plan, self.pending = None, "pass", kind
                    self.hero.state, self.hero.shift_to = "shift", float(far)
            else:                                    # a Grinder along its line, in from a side
                # (starting well off the side, so he has time to see it coming and time his jump)
                d = random.choice((1, -1))
                lead = GRINDER_SPEED * 0.8
                self.enemy = Enemy(kind, frames, faces_left, -w - lead if d > 0 else W + lead, d, "grinder")
                self.enemy.lift = self._grinder_lift()
            return
        if behaviour == "pipe":
            # Up out of a pipe he isn't on at all.
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            pipes = self._free_pipes()
            if not pipes:
                # he's on (or by) every pipe in view: step over to leave one clear, then she comes
                spot = self._clear_of_a_pipe()
                if spot is None:
                    self.enemy_timer = 1.0
                    return
                self.hero.state, self.hero.shift_to = "shift", spot
                self.pending = kind
                return
            x, w = random.choice(pipes)
            self.enemy = Enemy(kind, frames, False, x + w / 2 - frames["walk"][0].w / 2, 1, "pipe")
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

    def _free_pipes(self, near=None):
        """The pipes in view, at least half of each (this piece's window: [x,
        width]), the hero isn't on at all (4 px clear of him); with near=(lo,
        hi), only those lo..hi px from him."""
        px = self.level["pieces"][self.piece_i][5][1]
        out = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            gap = edge_gap(self.hero.x, x, w)
            if 0 <= x + w / 2 <= W and gap >= 4 and (near is None or near[0] <= gap <= near[1]):
                out.append((x, w))
        return out

    def _grinder_lift(self):
        """Where a Grinder's bottom is, px over the ground, riding the level's line
        guide ("grinder_line": [x0, x1, y] on the stage) in this scene; None if
        the line isn't in it."""
        line = self.level.get("grinder_line")
        if not line:
            return None
        _, px, top = self.level["pieces"][self.piece_i][5]
        x0, x1, y = line
        if x1 < px + 8 or x0 > px + W - 8 or not top <= y < top + GROUND_Y:
            return None
        return GROUND_Y - (y - top) - 16

    def _clear_of_a_pipe(self):
        """Where the hero could stand, nearest him, 4 px clear of some pipe in view."""
        px = self.level["pieces"][self.piece_i][5][1]
        spots = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            if 0 <= x + w / 2 <= W:
                spots += [s for s in (x - 16 - 5, x + w + 5) if -4 <= s <= W - 12]
        return min(spots, key=lambda s: abs(s - self.hero.x)) if spots else None

    def _pipe_spot(self):
        """Where the hero could stand, nearest him, a short jump from a pipe in view."""
        px = self.level["pieces"][self.piece_i][5][1]
        spots = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            if 0 <= x + w / 2 <= W:
                spots += [s for s in (x - 16 - 10, x + w + 10) if -4 <= s <= W - 12]
        return min(spots, key=lambda s: abs(s - self.hero.x)) if spots else None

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
        weights = self.weights
        for wanted in ("walk", "fly", "pipe", "leap", "bullet", "swim"):
            kinds = {k: w for k, w in weights.items()
                     if self.enemy_kinds[k][3] in ((wanted, "bones") if wanted == "walk" else (wanted,))}
            if wanted == "fly":                     # a red Paratroopa: stomped as it hovers
                kinds = {k: w for k, w in kinds.items() if self.enemy_kinds[k][0]["_spec"].get("wingless")}
            if wanted == "walk":
                # not a Spiny, if there's anything else: timed to the minute, he can't first back
                # off to make room behind it for coming down off its back
                kinds = {k: w for k, w in kinds.items() if not self.enemy_kinds[k][0]["_spec"].get("spiky")} or kinds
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
        hx, h, ew = self.hero.x, frames["walk"][0].h, frames["walk"][0].w
        left = (change - now).total_seconds() + SYNC_MARGIN    # until it should land
        if behaviour == "walk":
            # From whichever side makes for a short, sure approach. He takes off
            # SAFE_GAP px short of it (left edge to left edge: that plus its width,
            # or his).
            takeoff = lambda side: SAFE_GAP + (ew if side < 0 else 16)
            sides = [(-1, hx + ew), (1, W - hx)]               # (side, left edges apart at spawn)
            # (and where he can get over its middle to come down on it: a wide one, a Mechakoopa,
            # coming from near him would be stomped half off the panel)
            reach = lambda side: (hx + 16 + SAFE_GAP + (ew - 16) / 2 <= W - 12 if side > 0
                                  else hx - SAFE_GAP - ew / 2 - 8 >= -4)
            ok = [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10 and reach(sd[0])] or \
                 [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10] or sides
            # not in by the side something's still walking off at
            leaving_by = {o.dir for o in self.walking_off if -o.frame.w < o.x < W}
            ok = [sd for sd in ok if sd[0] not in leaving_by] or ok
            side, dist = min(ok, key=lambda sd: sd[1])
            if frames["_spec"].get("spiky"):
                # A Spiny (a level with nothing else): he comes down off its back behind it, so it
                # comes all the way across from the far side, with him over at the near edge first.
                edge = -4.0 if hx + 8 < W / 2 else W - 12.0
                if abs(hx - edge) > 0.5:
                    if self.hero.state == "idle":
                        self.hero.state, self.hero.shift_to = "shift", edge
                    return False
                side, dist = (1, W - hx) if edge < 0 else (-1, hx + ew)
            lead = contact_time(h, self.hero.clearance) + (dist - takeoff(side)) / frames["_spec"].get("speed", ENEMY_SPEED)
            if left > lead:
                return False
            x, d = (-float(ew), 1) if side < 0 else (float(W), -1)     # (all of it off the side)
            self.enemy = Enemy(kind, frames, faces_left, x, d, real)
        elif behaviour == "fly":
            # A red Paratroopa flying in to hover short of him, there in time for him to come
            # down on it on the minute (that first stomp, taking its wings, turns the clock).
            if self.hero.state != "idle":
                return False
            plan = self._paratroopa_plan(frames)
            if plan is None:
                self.hero.state, self.hero.shift_to = "shift", (38.0 if hx + 8 > W / 2 else 10.0)
                return False
            d, stop = plan
            x0 = -float(ew) if d > 0 else float(W)
            if left > abs(stop - x0) / PARA_SPEED + 1.5:
                return False
            self.enemy = self._paratroopa(kind, frames, faces_left, d, stop)
        elif behaviour == "pipe":
            # Up out of a pipe a jump away from him, in time to be stomped on the minute.
            pipes = self._free_pipes(near=(4, SAFE_GAP + 6))
            if not pipes:
                # Step over to a jump away from a pipe first (or, with none, the clock catches up).
                spot = self._pipe_spot()
                if spot is None:
                    return True
                if self.hero.state == "idle":
                    self.hero.state, self.hero.shift_to = "shift", spot
                return False
            if left > POP_TIME + contact_time(h, self.hero.clearance) + 0.6 or self.hero.state != "idle":
                return False
            x, w = random.choice(pipes)
            self.enemy = Enemy(kind, frames, False, x + w / 2 - ew / 2, 1, "pipe")
            self.enemy.plan = "stomp"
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
        to_change = self.to_change = (change - now).total_seconds()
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
            self.enemy.hero_x, self.enemy.hero_dir = self.hero.x, self.hero.dir
            self.enemy.hero_h = art_height(self.hero.look.stand)
            self.enemy.update(dt)
            if self.enemy.gone:
                if self.enemy.state == "puff" and self.enemy.clock_after:
                    self._clock_pop(now)
                self.enemy = None
                self.enemy_timer = random.uniform(*self.enemy_every)
        elif self.pending and self.hero.state == "idle" and not syncing and not self._clearing:
            if (to_change < SYNC_QUIET + 10 and self.pending in self.enemy_kinds
                    and self.enemy_kinds[self.pending][0]["_spec"].get("wingless")):
                self.pending = None              # (too near the minute now for its three stomps)
            else:
                self._spawn(self.pending)
        elif syncing:
            if not self.hero.busy and self._send_for_minute(now, change):
                self.synced = change
        elif self.auto and not leaving and not self.hero.busy and not self._clearing:
            self.enemy_timer -= dt
            if self.hero.star > 0:
                self.enemy_timer = min(self.enemy_timer, 1.5)    # the star's no fun with nothing to run into
            if self.enemy_timer <= 0:
                self._spawn()
        e = self.enemy
        if e and e.sync_at and not e.popped:
            until = (e.sync_at - now).total_seconds()
            if (e.state == "walk" and self.hero.state == "watch" and (e.still or not e.hover)
                    and until <= contact_time(e.lift + e.height, self.hero.clearance)):
                self.hero.state, self.hero.air_t = "jump", 0.0       # timed to land on the minute
                self.hero.jump_h, self.hero.hurdle = e.lift + e.height, False
                self.hero.pick_spin(e)
            elif e.state == "path" and until <= 0:
                e.popped = True                                     # the seabed: it drops the time
                self._clock_pop(now)
        self.hero.others = self.walking_off
        self.hero.exits = self._exits_in_view()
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
            self.hero.extra_clear = 0
            first = not self.enemy.hit              # a Rex's second stomp doesn't pop the clock again
            self.enemy.popped = self.enemy.hit = True
            e = self.enemy
            if e.spec.get("spiky"):
                # off its back and down behind it; it walks on, done with
                self.hero.away = self.hero._behind(e)
                if first:
                    self._clock_pop(now)
                self.walking_off.append(e)
                self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
            elif e.kind_behaviour == "grinder":
                self.hero.high_bounce = True         # it rolls on under him
                if first:
                    self._clock_pop(now)
            elif self.hero.spin and "puff" in self.enemy.frames:
                self.hero.spin_drop = True
                self.enemy.poof()                    # the clock comes out as the smoke clears...
                if first and e.sync_at:
                    self._clock_pop(now)             # ...unless it's timed to the minute: right on it
                else:
                    self.enemy.clock_after = first
            else:
                had_wings = self.enemy.wingless is not None
                self.enemy.stomp()
                self.hero.rebound = self.enemy.state == "shrink"   # a Rex: down again on its small self
                if had_wings:
                    # its wings off, it drops and walks on at him: he bounces back the way he came
                    side = 1 if self.hero.ground_x > e.x else -1
                    e.dir = side
                    self.hero.away = e.x + e.frame.w + SAFE_GAP if side > 0 else e.x - 16 - SAFE_GAP
                n = e.naked
                if n and n["state"] == "slide":
                    # Out of its shell it slides on, away from him; he bounces back the way he
                    # came, clear of the shell for when the Koopa comes back to it.
                    side = 1 if self.hero.ground_x > e.x else -1
                    n["dir"] = -side
                    self.hero.away = e.x + 16 + SAFE_GAP if side > 0 else e.x - 16 - SAFE_GAP
                elif e.state == "shell" and self.hero.away is None:
                    # A Buzzy Beetle's shell, a flipped Galoomba: the game bounces him off at
                    # 3 px a frame, as off anything; down just beside it, the side he came from.
                    side = 1 if self.hero.ground_x > e.x else -1
                    self.hero.away = e.x + e.frame.w + KICK_GAP if side > 0 else e.x - 16 - KICK_GAP
                elif e.state == "fall" and self.hero.away is None:
                    self.hero.away = self.hero.x         # knocked away: the same bounce, straight up and down
                if first:
                    self._clock_pop(now)
        elif event == "star":
            # his for a while, but over well before the next minute's enemy comes
            self.hero.star = max(3.0, min(STAR_TIME, self.to_change - SYNC_QUIET - 1))
            self.enemy, self.enemy_timer = None, 1.0
        elif event == "starkill":
            p = self.hero.prey
            first = not p.hit
            p.hit = p.popped = True
            p.star_hit(1 if p.x > self.hero.x else -1)
            if p is self.enemy and first:
                self._clock_pop(now)
        elif event == "kick":
            e = self.enemy
            if e.naked and e.naked["state"] != "dead":
                e.kick(1 if e.naked["x"] > e.x else -1)    # at the Koopa that came out of it
            else:
                e.kick(1 if e.x > self.hero.x else -1)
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
                tall = art_height(hero.look.stand)
                mouth_x = hero.x + (12 if hero.dir > 0 else 3)
                mouth_y = GROUND_Y - tall - round(hero.lift) + round(tall * 0.4)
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
        elif self.hero.gone_in:
            # down a pipe or through a door: the screen goes dark, then on to the next scene
            self.fade = min(1.0, self.fade + dt / FADE_TIME)
            if self.fade >= 1.0:
                self._next_piece()
                self.fading_in = True
        elif self.fading_in:
            self.fade = max(0.0, self.fade - dt / FADE_TIME)
            self.fading_in = self.fade > 0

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

        piece, *_, backdrop, steps = self.level["pieces"][self.piece_i]
        indoor = self.indoor
        if indoor:
            light = 1.0            # underground, castles and underwater look the same at any hour
        if backdrop:
            frames, fps = backdrop
            im = frames[int(self.t * fps) % len(frames)].get(False, light)
            img.paste(im, (0, 0), im)
        if steps:
            frames, fps = steps
            piece = frames[int(self.t * fps) % len(frames)]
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
        bubble = self.game_bubbles.get(self.level.get("game", "SMB1"), self.bubble)
        if bubble:
            im = bubble.get(False, light)
            for bx, by, age in self.bubbles:
                x = round(bx + 0.8 * math.sin(age * 5) - im.width / 2)
                img.paste(im, (x, round(by - im.height / 2)), im)
        drift = self.drifts.get(self.level["pieces"][self.piece_i][5])
        if drift:                    # (in front of everything, as the game draws its fish)
            band, speed = drift
            im = band.get(False, light)
            x = -(int(self.t * -speed) % im.width) if speed < 0 else int(self.t * speed) % im.width - im.width
            img.paste(im, (x, 0), im)
            img.paste(im, (x + im.width, 0), im)
        self._update_precip(dt, weather)
        if not indoor:
            self._draw_precip(img, light)
            if weather.kind == "fog":
                self._draw_fog(img, light)
            if weather.kind == "storm":
                self._lightning(img, dt)
        if self.fade > 0:                       # going dark (the clock stays)
            img = Image.blend(img, Image.new("RGB", (W, H)), self.fade)
        pos = self.clock_pos and (int(self.clock_pos[0]), int(self.clock_pos[1]))
        shown = self.shown or now
        self._draw_clock(img, now.replace(hour=shown.hour, minute=shown.minute), sky, pos)
        return img
