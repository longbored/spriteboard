"""Make SMW's own Luigi: in Super Mario World, Luigi is Mario drawn with a
different 10-colour palette. This swaps Mario's colours for Luigi's on the SMW
Mario sheet and writes the Luigi sheet beside it, so smw_luigi (characters.json)
uses Mario's frames as they are.

    .venv/bin/python tools/smw_luigi.py

The two palettes come from the game's shared palette block (Lunar Magic's
SMW_Shared.smwpal, entries 276-285 and 286-295; the next two sets are Fire
Mario and Fire Luigi), as 5-bit colours times 8, matching the ripped sheet.
"""
from pathlib import Path

import numpy as np
from PIL import Image

SPRITES = Path(__file__).resolve().parent.parent / "spriteboard" / "sprites"
FOLDER = SPRITES / "SMW" / "Playable Characters"
MARIO = FOLDER / "SNES - Super Mario World - Playable Characters - Mario.png"
LUIGI = FOLDER / "SNES - Super Mario World - Playable Characters - Luigi (SMW palette).png"

MARIO_PAL = [(248, 208, 192), (232, 0, 176), (80, 0, 0), (248, 64, 112), (32, 48, 136),
             (64, 128, 152), (128, 216, 200), (176, 40, 96), (248, 112, 104), (248, 248, 0)]
LUIGI_PAL = [(248, 200, 152), (232, 0, 176), (0, 80, 32), (0, 248, 120), (56, 0, 120),
             (112, 40, 248), (152, 104, 248), (0, 192, 88), (248, 144, 40), (248, 248, 0)]


def main():
    im = Image.open(MARIO).convert("RGBA")
    a = np.asarray(im)
    out = a.copy()
    for m, l in zip(MARIO_PAL, LUIGI_PAL):
        out[(a[..., :3] == m).all(2), :3] = l
    Image.fromarray(out).save(LUIGI, optimize=True)
    print(f"wrote {LUIGI.relative_to(SPRITES)}")


if __name__ == "__main__":
    main()
