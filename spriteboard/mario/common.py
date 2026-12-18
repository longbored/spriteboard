"""What every part of the Mario theme shares: how far the hero keeps from things, and
the geometry helpers (jump arcs, gaps, what touches what). Each game's own tuning
(speeds, jumps, gravity...) is in games.py; what one kind of enemy uses is with it."""

import math

from ..scene import ABOVE, GROUND_Y, H, W

# Speeds across: the game's px/s, all slowed alike for the 64 px panel, so everything
# keeps the game's proportions (a walker's 30 px/s is 7 here, Mario's walk 17.5).
SLOWDOWN = 7 / 30
# Up and down: heights aren't scaled (the sprites are full size), and every jump in the
# game is far taller than the panel, so heights are the panel's (each one says so).
# Up and down, everything moves at the game's speed slowed by UP_SLOWDOWN (the 4th
# root of SLOWDOWN, 0.695), and so falls under the game's gravity slowed by its square
# (AIR_SLOWDOWN, 0.483): over the game's heights, things stay in the air 1.44 times as
# long as in the game, and arcs come out half as wide as the game's rather than 4.3
# times narrower. One choice, the same for everything.
UP_SLOWDOWN = SLOWDOWN**0.25
AIR_SLOWDOWN = UP_SLOWDOWN**2
FPS = 60  # the game's frames a second


# Animation: each runs at the game's own rate (in its frames, FPS a second), but
# never quicker than the panel draws (PANEL_FRAME: it draws 20 frames a second).
PANEL_FRAME = 1 / 20


def frames(n):
    """Seconds an animation frame shows that the game shows for n of its frames."""
    return max(n / FPS, PANEL_FRAME)


def steps(n):
    """Seconds each step of a walk shows that the game shows for n of its frames, held
    for a whole number of the panel's frames (rounded up: never quicker than the
    game). A step that isn't (SMB1's 5 frames is 1 2/3 of the panel's) beats against
    the panel's 20 a second and comes out 2, 2, 1 frames: a hitch in his stride."""
    return math.ceil(n / FPS / PANEL_FRAME - 1e-9) * PANEL_FRAME


def slowed(game_px_s):
    """A speed across from the game (px/s at 60 frames a second), slowed for the panel."""
    return game_px_s * SLOWDOWN


def rising(per_frame, per_px=16):
    """A speed up or down from the game in px/s on the panel. SMW and SMB3 count it in
    1/16 px a frame (per_px 16); SMB1 in whole px (per_px 1)."""
    return per_frame / per_px * FPS * UP_SLOWDOWN


def pull(per_frame, per_px=16):
    """Gravity from the game, added to the speed down each frame, in px/s/s on the
    panel. SMW and SMB3 count it in 1/16 px a frame (per_px 16); SMB1 in 1/256."""
    return per_frame / per_px * FPS * FPS * AIR_SLOWDOWN


def game_rise(speed, per_frame, speed_px=16, per_px=16):
    """How high (px) something launched at `speed` up rises in the game under gravity
    `per_frame` (SMW and SMB3: both in 1/16 px a frame; SMB1: speed in whole px,
    speed_px 1, gravity in 1/256, per_px 256)."""
    return (speed / speed_px) ** 2 / (2 * per_frame / per_px)


# Heights: the game's where they fit; where not, only as high as leaves at least
# the bottom half of the thing on the panel. One rule for every jump, hop and bounce
# that has a height in the game; those planned around the hero (his own jumps,
# things passing over him) take what they need instead, and say so.


def fit_height(game_h, sprite_h, lift=0.0):
    """A height (px) from the game, for something sprite_h tall going up from `lift`
    px off the ground: the game's, or as high as keeps its bottom half on the panel."""
    return max(0.0, min(game_h, GROUND_Y - sprite_h / 2 - lift))


def hop_height(e, game_h):
    """fit_height for a hop an enemy on foot makes, that he has to clear to stomp it: where he's
    wading, no higher than on a 32 px tall panel."""
    high = fit_height(game_h, e.height)
    return min(high, max(0.0, GROUND_Y - ABOVE - e.height / 2)) if e.shallow else high


def launch(height, gravity):
    """The speed up (px/s) that rises `height` px under `gravity`."""
    return math.sqrt(2 * max(height, 0.0) * gravity)


def air_time(height, gravity, drop=0.0):
    """Seconds up `height` px and back down past where it started by `drop` px."""
    return math.sqrt(2 * max(height, 0.0) / gravity) + math.sqrt(
        2 * max(height + drop, 0.0) / gravity
    )


def flight(t, height, gravity):
    """Height (px, from where it started) t s into a throw up that rises `height` px."""
    return launch(height, gravity) * t - gravity * t * t / 2


# The hero: x is his frame's left edge; his frame is HERO_W wide, with HERO_MID its
# middle. He can stand as far out as STAND_MIN..STAND_MAX (4 px of his frame off
# either side is blank), and kicks a shell whose left edge is within KICK_REACH of his.
HERO_W = 16
HERO_MID = 8
STAND_MIN, STAND_MAX = -4, W - 12
# what of his 16 px frame stands on the floor (4 px of it is blank either side)
FEET = (4, 12)
LAND_ON = 5  # px at least of his feet on something for a stomp to count
KICK_REACH = 17
# px beside a stomped shell the hero comes down at (then steps up and kicks it)
KICK_GAP = 2
CLEAR = 3  # px kept between a passer-by and the hero
# px the hero keeps between himself and an enemy he'd be hurt by (where things that pass by or stop
# short of him stay clear of him; he takes off for a stomp from hero.takeoff_gap)
SAFE_GAP = 14


def arc(f):
    """A jump's height, as a share of its peak, f of the way through it: a
    parabola, as in the game (a constant pull of gravity), not a sine."""
    f = min(max(f, 0.0), 1.0)
    return 4 * f * (1 - f)


def contact_f(height, peak):
    """How far through a jump peaking at `peak` px he comes down to `height` px."""
    return (1 + math.sqrt(max(0.0, 1 - height / peak))) / 2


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
    return x < hx + 16 + clear and x + w > hx - clear and lift < hh + clear and lift + h > -clear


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


def timed(enemy):
    """Whether it's a walker timed to the minute, still to be stomped."""
    return (
        enemy is not None
        and enemy.sync_at is not None
        and not enemy.popped
        and enemy.state == "walk"
    )
