"""What every part of the Mario theme shares: how far the hero keeps from things, and the
geometry helpers (jump arcs, gaps, what touches what)."""

import math

from ..scene import ABOVE, GROUND_Y, H, W

# Speeds across: the game's px/s, all slowed alike for the 64 px panel (a walker's 30 px/s is 7
# here).
SLOWDOWN = 7 / 30
# Heights aren't scaled (the sprites are full size). Up and down, everything moves at the game's
# speed slowed by UP_SLOWDOWN (the 4th root of SLOWDOWN, 0.695), and so falls under the game's
# gravity slowed by its square (AIR_SLOWDOWN, 0.483): things stay in the air 1.44 times as long
# as in the game, and arcs come out half as wide rather than 4.3 times narrower.
UP_SLOWDOWN = SLOWDOWN**0.25
AIR_SLOWDOWN = UP_SLOWDOWN**2
FPS = 60  # the game's frames a second


# Animations run at the game's rate, never quicker than the panel draws (20 a second).
PANEL_FRAME = 1 / 20


def frames(n):
    """Seconds an animation frame shows that the game shows for n of its frames."""
    return max(n / FPS, PANEL_FRAME)


def steps(n):
    """Seconds each step of a walk shows that the game shows for n of its frames, held for a whole
    number of the panel's frames (rounded up). Otherwise SMB1's 5 frames (1 2/3 of the panel's)
    would come out 2, 2, 1 frames: a hitch in his stride."""
    return math.ceil(n / FPS / PANEL_FRAME - 1e-9) * PANEL_FRAME


def slowed(game_px_s):
    """A speed across from the game (px/s at 60 frames a second), slowed for the panel."""
    return game_px_s * SLOWDOWN


def rising(per_frame, per_px=16):
    """A speed up or down from the game in px/s. SMW and SMB3 count it in 1/16 px a frame (per_px
    16); SMB1 in whole px."""
    return per_frame / per_px * FPS * UP_SLOWDOWN


def pull(per_frame, per_px=16):
    """Gravity from the game in px/s/s. SMW and SMB3 count it in 1/16 px a frame (per_px 16); SMB1
    in 1/256."""
    return per_frame / per_px * FPS * FPS * AIR_SLOWDOWN


def game_rise(speed, per_frame, speed_px=16, per_px=16):
    """How high (px) something launched at `speed` up rises in the game under gravity `per_frame`
    (SMB1: speed_px 1, per_px 256)."""
    return (speed / speed_px) ** 2 / (2 * per_frame / per_px)


# Heights: the game's where they fit, else as high as keeps the bottom half of the thing on the
# panel. Things planned around the hero take what they need instead.


def fit_height(game_h, sprite_h, lift=0.0):
    """The game's height for something sprite_h tall going up from `lift` px, or as high as keeps
    its bottom half on the panel."""
    return max(0.0, min(game_h, GROUND_Y - sprite_h / 2 - lift))


def hop_height(e, game_h):
    """fit_height for a hop he has to clear to stomp: wading, no higher than on a 32 px panel."""
    high = fit_height(game_h, e.height)
    return min(high, max(0.0, GROUND_Y - ABOVE - e.height / 2)) if e.shallow else high


def launch(height, gravity):
    return math.sqrt(2 * max(height, 0.0) * gravity)


def air_time(height, gravity, drop=0.0):
    """Seconds up `height` px and back down past where it started by `drop` px."""
    return math.sqrt(2 * max(height, 0.0) / gravity) + math.sqrt(
        2 * max(height + drop, 0.0) / gravity
    )


def flight(t, height, gravity):
    """Height (px, from where it started) t s into a throw up that rises `height` px."""
    return launch(height, gravity) * t - gravity * t * t / 2


# The hero: x is his frame's left edge. He stands within STAND_MIN..STAND_MAX (4 px of his frame
# off either side is blank), and kicks a shell whose left edge is within KICK_REACH of his.
HERO_W = 16
HERO_MID = 8
STAND_MIN, STAND_MAX = -4, W - 12
FEET = (4, 12)
LAND_ON = 5  # px at least of his feet on something for a stomp to count
KICK_REACH = 17
# px from his x to what he's holding, the same as he turns round with it, and how far it is off the
# ground (SMWDisX DATA_019F5B, SMB3 prg000 ObjectHoldXOff: the same in both)
HOLD_OUT, HOLD_TURNING, HOLD_UP = 11, 4, 1
# px beside a stomped shell he comes down at, then steps up and kicks it
KICK_GAP = 2
CLEAR = 3  # px kept between a passer-by and the hero
# px the hero keeps from an enemy that would hurt him (he takes off for a stomp from
# hero.takeoff_gap)
SAFE_GAP = 14


def arc(f):
    """A jump's height as a share of its peak, f of the way through: a parabola (constant gravity),
    not a sine."""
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


def in_view_at(x, lift, h, w=16):
    return -w < x < W and -(H - GROUND_Y) - h < lift < GROUND_Y


def path_touches(x, lift, h, hx, clear=CLEAR, w=16, hh=16):
    """Would a w-by-h sprite at (x, lift) come within `clear` px of the hero (hh tall) at hx?"""
    return x < hx + 16 + clear and x + w > hx - clear and lift < hh + clear and lift + h > -clear


def check_path(path, h, hx, t_max=6.0, step=0.02, clear=CLEAR, w=16, hh=16):
    """Seconds until the path has left the panel for good (it may come back from off the top), or
    None if it touches the hero or never shows."""
    t, last_seen = 0.0, None
    while t < t_max:
        x, lift = path(t)[:2]
        if path_touches(x, lift, h, hx, clear, w, hh):
            return None
        if in_view_at(x, lift, h, w):
            last_seen = t
        t += step
    return None if last_seen is None else last_seen + step


def timed(enemy):
    return (
        enemy is not None
        and enemy.sync_at is not None
        and not enemy.popped
        and enemy.state == "walk"
    )
