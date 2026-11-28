"""What every part of the Mario theme shares: the tuning (speeds, timings, sizes,
mostly from the SMW disassembly, slowed for the panel) and the geometry helpers
(jump arcs, gaps, what touches what)."""
import math

from PIL import Image

from ..scene import GROUND_Y, H, W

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
