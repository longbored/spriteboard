"""What every part of the Mario theme shares: how far the hero keeps from things, and
the geometry helpers (jump arcs, gaps, what touches what). Each game's own tuning
(speeds, jumps, gravity...) is in games.py; what one kind of enemy uses is with it."""
import math

from PIL import Image

from ..scene import GROUND_Y, H, W

# Speeds across: the game's px/s, all slowed alike for the 64 px panel, so everything
# keeps the game's proportions (a walker's 30 px/s is 7 here, Mario's walk 17.5).
# Heights aren't scaled (the sprites are full size), so up-and-down speeds aren't either.
SLOWDOWN = 7 / 30


def slowed(game_px_s):
    """A speed across from the game (px/s at 60 frames a second), slowed for the panel."""
    return game_px_s * 7 / 30


KICK_GAP = 2          # px beside a stomped shell the hero comes down at (then steps up and kicks it)
CLEAR = 3             # px kept between a passer-by and the hero
SAFE_GAP = 14         # px the hero keeps between himself and an enemy he'd be hurt by
                      # (he takes off for a stomp from here, and steers in over it)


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
