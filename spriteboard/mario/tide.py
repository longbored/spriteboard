"""SMW's tide (Mondo 1-2's water overlay), on a scene that says "tide": [upper, lower] (offsets
of the part's image, px down from where it is drawn at rest).

From the game (SMWDisX bank_05.asm, CODE_05C494, lines 5496-5623), with Y (the layer's vertical
position, px, 8-bit fraction; the image's offset is 160 - Y), a speed (signed, 1/16 px a game
frame) and a direction (up or down):
- Every 4th game frame the speed steps by 1 toward the direction's top speed, 4. With the speed
  at 0 it waits first: its timer counts down once every 4th frame from 75 (5 s), and is set to
  75 again at each step.
- Each game frame, if Y is the limit of the direction it's going, the direction flips, so the
  speed ramps down to 0 (about 2 px past the limit), waits, and ramps up the other way. Then
  Y += speed / 16.
- The game's own limits are offsets 0 and 112, and it starts at 48 going up. Its first wait is
  a timer RAM never set; here it's the usual 5 s.
A whole cycle between the game's limits is about 1500 game frames."""

import functools

from .dodge import GAME_FRAME

TOP_Y = 160  # Y of the image's offset 0
STEP_EVERY = 4  # game frames between steps of the speed
TOP_SPEED = 4  # 1/16 px a game frame
WAIT_TICKS = 0x4B  # timer steps at each end


@functools.cache
def cycle(start, upper, lower):
    """(lead, loop): the image's offset (whole px) at the end of each game frame, from a start at
    offset `start` (at rest, about to rise), then a loop that goes on for ever. upper < lower."""
    # by direction (0 down, 1 up)
    limits = (TOP_Y - lower, TOP_Y - upper)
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
    lead, loop = cycle(start, upper, lower)
    i = int(t / GAME_FRAME)
    return lead[i] if i < len(lead) else loop[(i - len(lead)) % len(loop)]


def check():
    """The game's tide: offsets 0..112 (a couple of px past), up first, waiting 5 s at each end."""
    lead, loop = cycle(48, 0, 112)
    both = lead + loop
    assert lead[0] == 48 and -3 <= min(both) <= 0 and 112 <= max(both) <= 115, (
        min(both),
        max(both),
    )
    assert 1450 <= len(loop) <= 1650, len(loop)
    waits = sorted(len(g) for g in _runs(loop) if len(g) > 100)
    assert len(waits) == 2 and all(300 <= w <= 330 for w in waits), waits


def _runs(seq):
    import itertools

    return [list(g) for _, g in itertools.groupby(seq)]


if __name__ == "__main__":
    check()
    lead, loop = cycle(48, 0, 112)
    print(
        f"{len(lead)} game frames to the first turn, then {len(loop)} a cycle ({len(loop) * GAME_FRAME:.1f} s); "
        f"offsets {min(lead + loop)}..{max(lead + loop)}"
    )
