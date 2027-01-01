"""The LED panel's size, and how much of a level a scene on it shows.

A scene is 64 px across and 32 to 64 down, 4 x 2 to 4 x 4 of a level's blocks: a taller display
shows more of the level above it. With the config's "scale" at 2, each pixel is 2x2 LEDs, where
there's room for a scene that way, so a 128x128 display is a 64x64 scene twice as big. What a
display has over that is black, round the scene (on_panel). Each side is 32, 64, 96 or 128 LEDs
(SIDES), and the width at least a scene's 64 (wrong()).

The size is fixed while a program runs: SPRITEBOARD_PANEL ("64x64", or "128x128@2" at scale 2),
which main.py, demo.py and studio.py set from the config's "panel" before they load anything
else (use_config); without it, 64x32, which the checks and tests always use.
"""

import json
import logging
import os
import re
import sys
from contextlib import suppress
from pathlib import Path

from .config import ROOT

log = logging.getLogger("spriteboard")

VAR = "SPRITEBOARD_PANEL"
LEAST_W, LEAST_H = 64, 32  # px of the smallest scene
MOST_W, MOST_H = 64, 64  # ...and of the biggest
ROWS, COLS = 32, 64  # one panel's, when the config doesn't say
SIDES = (32, 64, 96, 128)  # LEDs a side can be
SCALES = (1, 2)  # LEDs a pixel of the game can be, across and down
SIZE = re.compile(r"\s*(\d+)\s*x\s*(\d+)\s*(?:@\s*(\d+)\s*)?")


def size_of(panel):
    """The whole display's (width, height) in LEDs, from the config's "panel": each panel's
    cols x rows, chained and in parallel, and what its pixel_mapper makes of that
    (rpi-rgb-led-matrix's U-mapper folds a chain in two; Rotate:90 stands it up)."""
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
    """The scene's (width, height) a w x h display shows at this scale."""
    return (
        max(LEAST_W, min(w // scale, MOST_W)),
        max(LEAST_H, min(h // scale, MOST_H)),
    )


def _here():
    return SIZE.fullmatch(os.environ.get(VAR, ""))


def current():
    found = _here()
    return (int(found[1]), int(found[2])) if found else (COLS, ROWS)


def scale():
    found = _here()
    return max(1, int(found[3] or 1)) if found else 1


def use_config(path):
    """Take the display's size from this config file, for this run: call it before importing
    anything else of spriteboard's. One already in the environment stays."""
    path = Path(path)
    if VAR in os.environ or not path.exists():
        return
    try:
        have = json.loads(path.read_text()).get("panel") or {}
        (w, h), by = size_of(have), int(have.get("scale") or 1)
    except (ValueError, TypeError, AttributeError):
        return  # a broken config: whoever reads it next says so
    why = wrong(w, h, by)
    if why:  # edited by hand: said, but the board's not left dark for it
        print(f"{path}: panel: {why}", file=sys.stderr)
        by = 1
    os.environ[VAR] = f"{w}x{h}" + (f"@{by}" if by > 1 else "")


def from_args(config, argv=None):
    """A program's panel, before it loads anything else: its --panel 64x64, else its
    --config's, else the config file at `config`."""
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


def make_matrix(cfg):
    """The display itself, set up as the config says: the panel, or the emulator."""
    try:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions
    except ImportError as e:
        try:
            from RGBMatrixEmulator import RGBMatrix, RGBMatrixOptions
        except ImportError:
            sys.exit(f"no panel driver ({e}), and no emulator either: see docs/SETUP.md")
        log.info("no panel driver (%s): showing it in the emulator", e)
    have = cfg.get("panel", {})
    o = RGBMatrixOptions()
    o.rows, o.cols = int(have.get("rows") or ROWS), int(have.get("cols") or COLS)
    o.chain_length = int(have.get("chain_length") or 1)
    o.parallel = int(have.get("parallel") or 1)
    if have.get("pixel_mapper"):
        o.pixel_mapper_config = have["pixel_mapper"]
    o.hardware_mapping = have.get("gpio_mapping", "adafruit-hat")
    o.gpio_slowdown = have.get("gpio_slowdown", 4)
    o.brightness = have.get("brightness", 60)
    if hasattr(o, "drop_priv_user"):  # (the emulator has none)
        # once set up, the driver gives up root for this user, "daemon" if not said: it has to be
        # one who can write .playlist.json here
        with suppress(KeyError):  # (an owner with no name on this machine)
            o.drop_priv_user = ROOT.owner()
    return RGBMatrix(options=o)
