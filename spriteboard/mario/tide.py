"""SMW's tide (Mondo 1-2's water overlay): the water rises and falls between a high and a low
tide, as the game moves it, on a scene whose piece says "tide": [upper, lower] (offsets of the
part's image, px down from where it is drawn at rest; levels.py tide_limits).

From the game (SMWDisX bank_05.asm, CODE_05C494, lines 5496-5623), with Y (the layer's
vertical position, px, 8-bit fraction; the water is higher as Y grows: the image's offset is
160 - Y), a speed (signed, 1/16 px a game frame) and a direction (up or down):
- Every 4th game frame the speed steps by 1 toward the direction's top speed, 4 (0.25 px a
  frame, after a 16-frame ramp). With the speed at 0 it waits first: its timer counts down
  once every 4th frame from 75 (300 game frames, 5 s), and is set to 75 again at each step.
- Each game frame, if Y is the limit of the direction it's going (the high or the low
  tide's), the direction flips, so the speed ramps down to 0 (it goes on about 2 px past the
  limit), waits, and ramps up the other way. Then Y += speed / 16.
- The game's own limits are Y 160 (the image's offset 0) and 48 (112), and it starts at 112
  (offset 48) going up. Its first wait is a timer RAM never set; here it's the usual 5 s.

Each game frame takes dodge.GAME_FRAME s on the panel (slowed like all up and down): a whole
sweep between the game's limits is 448 frames and a whole cycle about 1500 (a little over 36 s).
"""
import functools

from .dodge import GAME_FRAME

TOP_Y = 160                       # Y of the image's offset 0 (the game's high tide)
STEP_EVERY = 4                    # game frames between steps of the speed
TOP_SPEED = 4                     # 1/16 px a game frame
WAIT_TICKS = 0x4B                 # steps of the timer, one every STEP_EVERY frames, at each end


@functools.lru_cache(maxsize=None)
def cycle(start, upper, lower):
    """(lead, loop): the image's offset (whole px, as the game scrolls it) at the end of each game
    frame, from a start at offset `start` (the water at rest, about to rise), then a loop that goes on
    for ever once the first rise is over. upper < lower: the offsets of the high and low tide."""
    limits = (TOP_Y - lower, TOP_Y - upper)        # (Y of the low tide, Y of the high), by direction (0 down, 1 up)
    pos, speed, way, timer = (TOP_Y - start) * 256, 0, 1, WAIT_TICKS
    seen, out = {}, []
    frame = 0
    while True:
        key = (pos, speed, way, timer, frame % STEP_EVERY)
        if key in seen:
            lead = seen[key]
            return tuple(out[:lead]), tuple(out[lead:])
        seen[key] = len(out)
        moving = True
        if frame % STEP_EVERY == 0:
            if speed == 0:
                timer = (timer - 1) % 256
                moving = timer == 0
            if moving:
                if speed != (TOP_SPEED if way else -TOP_SPEED):
                    speed += 1 if way else -1
                timer = WAIT_TICKS
        if moving:
            if pos // 256 == limits[way]:
                way ^= 1
            pos += speed * 16
        out.append(TOP_Y - pos // 256)
        frame += 1


def offset(start, upper, lower, t):
    """The image's offset t s on, from a start at `start`."""
    lead, loop = cycle(start, upper, lower)
    i = int(t / GAME_FRAME)
    return lead[i] if i < len(lead) else loop[(i - len(lead)) % len(loop)]


def check():
    """The game's tide: Mondo's, offsets 0..112 (to a couple of px past, as it overshoots), up first, waiting
    five seconds at each end, a cycle of about 1500 frames."""
    lead, loop = cycle(48, 0, 112)
    both = lead + loop
    assert lead[0] == 48 and -3 <= min(both) <= 0 and 112 <= max(both) <= 115, (min(both), max(both))
    assert 1450 <= len(loop) <= 1650, len(loop)
    waits = sorted(len(g) for g in _runs(loop) if len(g) > 100)       # (still for 5 s at each end)
    assert len(waits) == 2 and all(300 <= w <= 330 for w in waits), waits


def _runs(seq):
    """Runs of the same value, as lists."""
    import itertools
    return [list(g) for _, g in itertools.groupby(seq)]


if __name__ == "__main__":
    check()
    lead, loop = cycle(48, 0, 112)
    print(f"{len(lead)} game frames to the first turn, then {len(loop)} a cycle ({len(loop) * GAME_FRAME:.1f} s); "
          f"offsets {min(lead + loop)}..{max(lead + loop)}")
