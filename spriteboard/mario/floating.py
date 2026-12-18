"""SMB3's floating level (3-8): the screen rises and falls over a water band fixed to the screen.

From the game (PRG/prg009.asm, AutoScroll_Floating, lines 5854-5890), with PosV (px, 8-bit
fraction), VVel (signed, 1/16 px a frame) and Var (0 or 1):
- It starts at PosV 239, VVel 0, Var 0.
- Every game frame PosV += VVel / 16.
- Every 8th game frame VVel += (-1, +1)[Var], clamped to -4..+4.
- Then, if int(PosV) == (148, 234)[Var], Var ^= 1.
So PosV stays within 145..239 and one cycle is 816 game frames (about 19.6 s at
dodge.GAME_FRAME s a frame). The water's surface is at PosV + 160 on the level map.

Each rise goes to one of RISES, picked at random: its turning point (the 148) moved so the water
stops at that height. "under" is the game's own rise, over his head and the panel (46 px under
the blocks). A scene can instead say "tide": [upper, lower] (mario.json), the map y of the
surface at its highest and lowest (the game's own range is 305..399): the low turning point
moves with the lower limit as the high one does with the upper (rise_between)."""

import functools
import math

from ..scene import ABOVE, GROUND_Y
from .dodge import GAME_FRAME

SURFACE_BASE = 160  # the surface on the level map is PosV + 160
START_POS = 239
ACCEL = (-1, 1)  # VVel's change every 8th game frame, by Var
LIMIT = (148, 234)  # the PosV at which Var flips, by Var
CYCLE_FRAMES = 816
CYCLE_TIME = CYCLE_FRAMES * GAME_FRAME  # s
# the PosV whose surface is the panel's row 0 (3-8's lower scene: map top 328 = PosV 168 + 160;
# its floor's blocks, map 353, are row 25)
PANEL_TOP = 168 - ABOVE
# px it goes on past its turning point while it slows
OVERSHOOT = 3
# px past the low turning point where the water rests (a cycle starts and ends so)
LOW_OVER = START_POS - LIMIT[1]
# least px between a tide's limits
MIN_SWEEP = 24
# where each rise stops (the top of the wave blocks, a panel row), and how often: "feet", just
# under his feet; "head", over his head with the waves still in view; "under", the game's
RISES = {"feet": 2, "head": 2, "under": 1}
HEAD_CLEAR = 5  # px of water over his head, at "head"


@functools.cache
def cycle(limit=LIMIT[0], low=LIMIT[1]):
    """PosV (px) at the end of each game frame of one rise and fall, turning at `limit` (the game's
    148) and at `low` (the game's 234). The fraction is kept in 1/256 px. It starts at rest LOW_OVER
    under `low` and ends back there at rest, if it does (else it goes on for 10 cycles' frames)."""
    start = low + LOW_OVER
    pos, vel, var = start * 256, 0, 0
    out = []
    for frame in range(10 * CYCLE_FRAMES):
        pos += vel * 16
        if frame % 8 == 0:
            vel = max(-4, min(4, vel + ACCEL[var]))
        if pos // 256 == (limit, low)[var]:
            var ^= 1
        out.append(pos / 256)
        if var == 0 and vel == 0 and pos == start * 256 and (frame + 1) % 8 == 0:
            break
    return tuple(out)


@functools.cache
def rise_to_pos(target, low=LIMIT[1]):
    """The rise whose water stops at PosV `target` (or just under it: the game's 8-frame steps stop
    it only every other px)."""
    limits = range(max(target, 1), min(target + 2 * OVERSHOOT + 2, low - 1))
    return min(
        (cycle(lim, low) for lim in limits),
        key=lambda c: (len(c) >= 10 * CYCLE_FRAMES, abs(math.floor(min(c)) - target), -min(c)),
        default=cycle(LIMIT[0], low),
    )


def rise_to(row):
    """The rise (as cycle) that stops with its surface at this panel row (3-8's lower scene)."""
    return rise_to_pos(max(row + PANEL_TOP, 100))


def rise_between(upper, lower):
    """The rise and fall of a scene's "tide": [upper, lower], map y of the surface at its highest
    and lowest."""
    lower = max(lower, upper + MIN_SWEEP)
    return rise_to_pos(upper - SURFACE_BASE, lower - SURFACE_BASE - LOW_OVER)


def peak_row(rise, hero_h):
    """The panel row a rise ("feet", "head" or "under") stops at, for a hero hero_h tall."""
    if rise == "feet":
        return GROUND_Y - 1
    if rise == "head":
        return max(GROUND_Y - hero_h - HEAD_CLEAR, 1)
    return math.floor(min(cycle())) - PANEL_TOP


def row(rise, t, panel_top=PANEL_TOP):
    """The surface's panel row (whole rows, as the game scrolls), t s into a rise. panel_top: the
    PosV whose surface is row 0."""
    return math.floor(rise[min(int(t / GAME_FRAME), len(rise) - 1)]) - panel_top


def duration(rise):
    return len(rise) * GAME_FRAME


def check():
    """The cycle as the game has it: 816 frames, PosV from 145 to 239, back at 239; a rise to a row
    stops at that row; and a rise between two limits goes between them."""
    c = cycle()
    assert len(c) == CYCLE_FRAMES, len(c)
    assert min(c) == 145 and max(c) == 239, (min(c), max(c))
    assert c[-1] == START_POS, c[-1]
    assert min(c) == LIMIT[0] - OVERSHOOT
    for r in (24, 5, -10):
        assert 0 <= math.floor(min(rise_to(r))) - PANEL_TOP - r <= 1, (r, min(rise_to(r)))
    for upper, lower in ((305, 399), (330, 380), (353, 394), (300, 420)):  # map y
        c = rise_between(upper, lower)
        assert len(c) < 10 * CYCLE_FRAMES, (upper, lower, len(c))
        assert c[-1] == lower - SURFACE_BASE and max(c) == lower - SURFACE_BASE, (
            upper,
            lower,
            max(c),
            c[-1],
        )
        assert 0 <= math.floor(min(c)) + SURFACE_BASE - upper <= 1, (upper, lower, min(c))


if __name__ == "__main__":
    check()
    c = cycle()
    print(f"{len(c)} game frames, PosV {min(c):g}..{max(c):g}, {CYCLE_TIME:.2f} s a cycle")
    for name in RISES:
        r = rise_to(peak_row(name, 15))
        print(f"{name}: to row {peak_row(name, 15)}, {duration(r):.1f} s")
    r = rise_between(330, 390)
    print(f"tide [330, 390]: {duration(r):.1f} s")
