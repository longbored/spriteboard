"""The LED panel's size, and how the scene fits it.

A scene is always 64 px wide: that's what the scenes were picked for (how far he can walk,
where the floor ends). It's drawn at the biggest whole scale that fits, and any height left
over shows more of the level above it, up to 64 px of it:

    64x32     the scene as it is            128x64    the same, each pixel 2x2
    64x64     32 px more to see above       128x128   the tall one, each pixel 2x2

Each side is 32, 64, 96 or 128 LEDs (SIDES), and the width at least a scene's 64 (wrong()).
What still doesn't fill the panel (a 128x32's sides) is black round it.

The size is fixed while a program runs. It's SPRITEBOARD_PANEL ("64x64"), which main.py,
demo.py and studio.py set from the config's "panel" before they load anything else
(use_config); without it, 64x32, which the checks and tests always use.
"""

import json
import os
import re
import sys
from pathlib import Path

VAR = "SPRITEBOARD_PANEL"
VIEW_W, LEAST_H, MOST_H = 64, 32, 64  # px of the scene: its width, and its height's limits
ROWS, COLS = 32, 64  # one panel's, when the config doesn't say
SIDES = (32, 64, 96, 128)  # LEDs a side can be: one panel's, and the whole display's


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


def wrong(w, h):
    """Why a display can't be w x h, or None if it can."""
    if w not in SIDES or h not in SIDES:
        return f"{w} x {h}: each side has to be {', '.join(map(str, SIDES[:-1]))} or {SIDES[-1]}"
    if w < VIEW_W:
        return f"{w} x {h} is too narrow: a scene is {VIEW_W} across"
    return None


def fit(w, h):
    """How the scene fits a w x h display: (the scene's height, the scale it's drawn at)."""
    scale = max(1, min(w // VIEW_W, h // LEAST_H))
    return max(LEAST_H, min(h // scale, MOST_H)), scale


def current():
    """This run's display, (width, height)."""
    found = re.fullmatch(r"\s*(\d+)\s*x\s*(\d+)\s*", os.environ.get(VAR, ""))
    return (int(found[1]), int(found[2])) if found else (COLS, ROWS)


def use_config(path):
    """Take the display's size from this config (a file's path), for this run. Before anything
    of spriteboard's but this is imported. One already in the environment stays."""
    path = Path(path)
    if VAR in os.environ or not path.exists():
        return
    try:
        w, h = size_of(json.loads(path.read_text()).get("panel") or {})
    except (ValueError, TypeError, AttributeError):
        return  # (a broken config: whoever reads it next says so)
    if wrong(w, h):  # (edited by hand: said, but the board's not left dark for it)
        print(f"{path}: panel: {wrong(w, h)}", file=sys.stderr)
    os.environ[VAR] = f"{w}x{h}"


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
        size = re.fullmatch(r"(\d+)x(\d+)", given("--panel"))
        why = wrong(int(size[1]), int(size[2])) if size else "a size is like 64x64"
        if why:
            sys.exit(f"--panel {given('--panel')}: {why}")
        os.environ[VAR] = given("--panel")
    use_config(given("--config") or config)


def on_panel(img, size=None):
    """A scene's picture as the whole display shows it: scaled, in the middle, black round it."""
    from PIL import Image

    w, h = size or current()
    if (w, h) == img.size:
        return img
    _, scale = fit(w, h)
    big = img.resize((img.width * scale, img.height * scale), Image.NEAREST) if scale > 1 else img
    if big.size == (w, h):
        return big
    out = Image.new("RGB", (w, h))
    out.paste(big, ((w - big.width) // 2, (h - big.height) // 2))
    return out
