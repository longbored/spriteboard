"""Make SMW's puff of smoke (what an enemy turns into when Mario spin-jumps on
it). None of the ripped sheets have it, so this draws it from the game's own
sprite graphics, Lunar Magic's GFX00.bin: tiles 0x60-0x67 are the puff's four
16x16 frames, from a full cloud down to a few specks, all one colour, drawn
white as in the game. Writes them side by side to SMW/Miscellaneous.

    .venv/bin/python tools/smw_smoke.py "/path/to/SMW Lunar Magic Data/Graphics/GFX00.bin"
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = (Path(__file__).resolve().parent.parent / "spriteboard" / "sprites" / "SMW" / "Miscellaneous"
       / "SNES - Super Mario World - Miscellaneous - Smoke Puff.png")
FRAMES = (0x60, 0x62, 0x64, 0x66)   # each the top-left tile of a 16x16: n, n+1 over n+16, n+17
WHITE = (248, 248, 248)


def tiles(data):
    """SNES 4 bits-per-pixel 8x8 tiles: (n, 8, 8) colour numbers."""
    d = np.frombuffer(data, np.uint8).reshape(-1, 32)
    out = np.zeros((len(d), 8, 8), np.uint8)
    for p in range(4):                       # planes 0-1 interleaved in bytes 0-15, 2-3 in 16-31
        rows = d[:, (p // 2) * 16 + p % 2:(p // 2) * 16 + 16:2]
        out |= np.unpackbits(rows[:, :, None], axis=2) << p
    return out


def main(gfx):
    t = tiles(Path(gfx).read_bytes())
    out = np.zeros((16, 16 * len(FRAMES), 4), np.uint8)
    for i, n in enumerate(FRAMES):
        big = np.block([[t[n], t[n + 1]], [t[n + 16], t[n + 17]]])
        out[:, i * 16:(i + 1) * 16][big > 0] = (*WHITE, 255)
    Image.fromarray(out).save(OUT, optimize=True)
    print(f"wrote {OUT.name}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
