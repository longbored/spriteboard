"""The LED panel's size, and how much of a level a scene on it shows.

Scenes are picked as 64x32 of a level's map, 4 x 2 of its blocks, and their bottom left corner
stays put: a bigger display shows more of the level to the right of that and above it, a pixel of
the game to an LED, up to 128x128 (8 x 8 blocks). Or, with the config's "scale" at 2, each pixel
of the game is 2x2 LEDs, where there's room for a scene that way:

    64x32     the scene as it's picked       128x64    8 x 4 blocks; at scale 2, 4 x 2
    96x96     6 x 6 blocks                   128x128   8 x 8 blocks; at scale 2, 4 x 4

Each side is 32, 64, 96 or 128 LEDs (SIDES), and the width at least a scene's 64 (wrong()).

The size is fixed while a program runs. It's SPRITEBOARD_PANEL ("64x64", or "128x128@2" at scale
2), which main.py, demo.py and studio.py set from the config's "panel" before they load anything
else (use_config); without it, 64x32, which the checks and tests always use.
"""

import json
import os
import re
import sys
from pathlib import Path

VAR = "SPRITEBOARD_PANEL"
LEAST_W, LEAST_H = 64, 32  # px of a scene as it's picked
MOST_W, MOST_H = (
    128,
    128,
)  # ...and the most the built scenes have of the map (tools/build_scenes.py)
ROWS, COLS = 32, 64  # one panel's, when the config doesn't say
SIDES = (32, 64, 96, 128)  # LEDs a side can be: one panel's, and the whole display's
SCALES = (1, 2)  # LEDs a pixel of the game can be, across and down
SIZE = re.compile(r"\s*(\d+)\s*x\s*(\d+)\s*(?:@\s*(\d+)\s*)?")


def size_of(panel):
    """The whole display's (width, height) in LEDs, from the config's "panel": each panel's
    cols x rows, how many are chained, how many chains, and what its pixel_mapper makes of
    that (rpi-rgb-led-matrix's U-mapper folds a chain in two; Rotate:90 stands it up)."""
    w = int(panel.get("cols") or COLS) * int(panel.get("chain_length") or 1)
    h = int(panel.get("rows") or ROWS) * int(panel.get("parallel") or 1)
    for mapper in str(panel.get("pixel_mapper") or "").split(";"):
        name, _, arg = mapper.strip().partition(":")
        if name.lower() == "u-mapper":
            w, h = w // 2, h * 2
        elif name.lower() == "v-mapper":
            each, n = int(panel.get("cols") or COLS), int(panel.get("chain_length") or 1)
            w, h = each, int(panel.get("rows") or ROWS) * n
        elif name.lower() == "rotate" and arg.strip() in ("90", "270", "-90"):
            w, h = h, w
    return w, h


def wrong(w, h, scale=1):
    """Why a display can't be w x h at this scale, or None if it can."""
    if w not in SIDES or h not in SIDES:
        return f"{w} x {h}: each side has to be {', '.join(map(str, SIDES[:-1]))} or {SIDES[-1]}"
    if w < LEAST_W:
        return f"{w} x {h} is too narrow: a scene is {LEAST_W} across"
    if scale not in SCALES:
        return f"a pixel is {' or '.join(map(str, SCALES))} LEDs across"
    if w < LEAST_W * scale or h < LEAST_H * scale:
        return (
            f"{w} x {h} has no room for a scene with each pixel {scale} x {scale} LEDs: "
            f"that takes {LEAST_W * scale} x {LEAST_H * scale}"
        )
    return None


def fit(w, h, scale=1):
    """How much of a level a w x h display shows at this scale: the scene's (width, height)."""
    return (
        max(LEAST_W, min(w // scale, MOST_W)),
        max(LEAST_H, min(h // scale, MOST_H)),
    )


def _here():
    return SIZE.fullmatch(os.environ.get(VAR, ""))


def current():
    """This run's display, (width, height)."""
    found = _here()
    return (int(found[1]), int(found[2])) if found else (COLS, ROWS)


def scale():
    """How many LEDs across each pixel of the game is, this run."""
    found = _here()
    return max(1, int(found[3] or 1)) if found else 1


def use_config(path):
    """Take the display's size from this config (a file's path), for this run. Before anything
    of spriteboard's but this is imported. One already in the environment stays."""
    path = Path(path)
    if VAR in os.environ or not path.exists():
        return
    try:
        have = json.loads(path.read_text()).get("panel") or {}
        (w, h), by = size_of(have), int(have.get("scale") or 1)
    except (ValueError, TypeError, AttributeError):
        return  # (a broken config: whoever reads it next says so)
    why = wrong(w, h, by)
    if why:  # (edited by hand: said, but the board's not left dark for it)
        print(f"{path}: panel: {why}", file=sys.stderr)
        by = 1
    os.environ[VAR] = f"{w}x{h}" + (f"@{by}" if by > 1 else "")


def from_args(config, argv=None):
    """A program's panel, before it loads anything else: its --panel 64x64, else its --config's
    (else this one's: a file's path)."""
    argv = list(sys.argv[1:] if argv is None else argv)

    def given(name):
        for i, arg in enumerate(argv):
            if arg == name and i + 1 < len(argv):
                return argv[i + 1]
            if arg.startswith(name + "="):
                return arg.split("=", 1)[1]
        return None

    if given("--panel"):
        size = SIZE.fullmatch(given("--panel"))
        why = (
            wrong(int(size[1]), int(size[2]), int(size[3] or 1))
            if size
            else "a size is like 64x64, or 128x64@2 for pixels of 2 x 2 LEDs"
        )
        if why:
            sys.exit(f"--panel {given('--panel')}: {why}")
        os.environ[VAR] = given("--panel")
    use_config(given("--config") or config)


def on_panel(img, size=None, by=None):
    """A scene's picture as the whole display shows it: scaled, in the middle, black round it."""
    from PIL import Image

    w, h = size or current()
    if (w, h) == img.size:
        return img
    by = by or scale()
    big = img.resize((img.width * by, img.height * by), Image.NEAREST) if by > 1 else img
    if big.size == (w, h):
        return big
    out = Image.new("RGB", (w, h))
    out.paste(big, ((w - big.width) // 2, (h - big.height) // 2))
    return out
