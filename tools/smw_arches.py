"""Make the "Arches" animated background (A17) whole. On the ripped sheet its
row isn't four frames like the others: it's the arches, then the wall torches'
two flame frames on their own, then the sheet's credit box. This draws each
flame frame over the arches and writes the two frames side by side, which
smw.py uses for A17.

    .venv/bin/python tools/smw_arches.py
"""
from pathlib import Path

import numpy as np
from PIL import Image

FOLDER = Path(__file__).resolve().parent.parent / "spriteboard" / "sprites" / "SMW" / "Backgrounds"
SHEET = FOLDER / "SNES - Super Mario World - Backgrounds - Backgrounds (Animated).png"
OUT = FOLDER / "SNES - Super Mario World - Backgrounds - Arches (lit).png"
ROW, ARCHES, FLAMES = 7528, 8, (522, 1036)   # panel top, arches' left edge, flame frames' left edges
W, H = 512, 432
PLACEHOLDER = (0, 132, 132)


def main():
    im = np.asarray(Image.open(SHEET).convert("RGB"))
    arches = im[ROW:ROW + H, ARCHES:ARCHES + W]
    out = np.zeros((H, W * len(FLAMES), 3), np.uint8)
    for i, x in enumerate(FLAMES):
        flame = im[ROW:ROW + H, x:x + W]
        out[:, i * W:(i + 1) * W] = np.where((flame == PLACEHOLDER).all(2, keepdims=True), arches, flame)
    Image.fromarray(out).save(OUT, optimize=True)
    print(f"wrote {OUT.name}")


if __name__ == "__main__":
    main()
