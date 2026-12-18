#!/usr/bin/env python3
"""Sprite board: Mario level scenes and a clock for an LED panel (64x32, or bigger).

On the Pi this drives the panel through rpi-rgb-led-matrix. Anywhere else it
falls back to RGBMatrixEmulator (see emulator_config.json; the browser adapter
serves the panel at http://localhost:8888).

Preview examples:
  python main.py --time 11:58                      # the clock from 11:58
  python main.py --snapshot out.png --time 12:00
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from spriteboard import panel

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":  # (the display's size, before anything takes it: panel.py)
    panel.from_args(HERE / "config.json")

from spriteboard.mario import MarioScene
from spriteboard.mario.theme import NotEnough
from spriteboard.scene import ClockScene
from spriteboard.sheets import cast_names, load_cast, sprites_dir, use_sheets

log = logging.getLogger("spriteboard")


def load_config(path):
    return json.loads(path.read_text()) if path.exists() else {}


def local_zone(name=None):
    """The config's timezone, else this machine's own (TZ, then /etc/localtime), so
    the clock keeps daylight saving time; a fixed offset only if neither names one."""
    for zone in (name, os.environ.get("TZ", "").lstrip(":")):
        if zone:
            try:
                return ZoneInfo(zone)
            except (ValueError, OSError):
                log.warning("timezone %r isn't one: using this machine's", zone)
    link = os.path.realpath("/etc/localtime")
    if "zoneinfo/" in link:
        try:
            return ZoneInfo(link.split("zoneinfo/", 1)[1])
        except (ValueError, OSError):
            pass
    return datetime.now().astimezone().tzinfo


def make_matrix(cfg):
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
    o.rows, o.cols = int(have.get("rows") or panel.ROWS), int(have.get("cols") or panel.COLS)
    o.chain_length = int(have.get("chain_length") or 1)
    o.parallel = int(have.get("parallel") or 1)
    if have.get("pixel_mapper"):
        o.pixel_mapper_config = have["pixel_mapper"]
    o.hardware_mapping = have.get("gpio_mapping", "adafruit-hat")
    o.gpio_slowdown = have.get("gpio_slowdown", 4)
    o.brightness = have.get("brightness", 60)
    return RGBMatrix(options=o)


class Clock:
    """Real local time, or a simulated one starting at --time and running --speed x."""

    def __init__(self, tz, start=None, date=None, speed=1.0):
        self.tz, self.speed = tz, speed
        real = datetime.now(tz)
        if start or date:
            d = datetime.strptime(date, "%Y-%m-%d").date() if date else real.date()
            t = datetime.strptime(start, "%H:%M").time() if start else real.time()
            self.origin = datetime.combine(d, t, tz)
        else:
            self.origin = real
        self.live = not (start or date) and speed == 1.0
        self.t0 = time.monotonic()

    def now(self):
        if self.live:  # follow the system clock (it may be corrected by NTP after boot)
            return datetime.now(self.tz)
        return self.origin + timedelta(seconds=(time.monotonic() - self.t0) * self.speed)


def hhmm(s):
    return datetime.strptime(s, "%H:%M").time()


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    ap.add_argument("--panel", help="the display's size, e.g. 64x64 (default: the config's)")
    ap.add_argument("--time", help="start the clock at HH:MM (preview)")
    ap.add_argument("--date", help="pretend it's YYYY-MM-DD (preview)")
    ap.add_argument("--speed", type=float, default=1.0, help="clock speed multiplier (preview)")
    ap.add_argument("--cast", help="comma-separated characters, e.g. smb1_mario,smb1_luigi")
    ap.add_argument("--fps", type=float, default=20)
    ap.add_argument("--snapshot", type=Path, help="write one frame as a PNG (x10) and exit")
    ap.add_argument("--warmup", type=float, default=8, help="seconds simulated before a snapshot")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    cfg = load_config(args.config)
    tz = local_zone(cfg.get("timezone"))
    # where the sprite sheets are, if not in spriteboard/sprites
    use_sheets(cfg.get("sprites_dir"))
    looks = load_cast()
    wanted = cast_names(args.cast.split(",") if args.cast else cfg.get("cast") or list(looks))
    names = [n for n in wanted if n in looks]
    if len(names) < len(wanted):
        log.info(
            "no sheet for %s: left out of the cast", ", ".join(n for n in wanted if n not in looks)
        )
    log.info("cast: %s", ", ".join(names) or "none")
    log.info("games: %s", ", ".join(cfg["games"]) if cfg.get("games") else "all")
    clock_cfg = cfg.get("clock", {})
    clock_kw = {
        "clock_size": clock_cfg.get("size", "small"),
        "clock_corner": clock_cfg.get("corner", "top-left"),
    }
    try:
        scene = MarioScene(
            cast=[looks[n] for n in names],
            playlist_file=HERE / ".playlist.json",
            games=cfg.get("games"),
            **clock_kw,
        )
        log.info("%d level(s), %d enemies", len(scene.levels), len(scene.theme.enemy_kinds))
    except NotEnough as e:
        log.warning("%s (looked in %s): showing just the clock", e, sprites_dir())
        scene = ClockScene(**clock_kw)

    clock = Clock(tz, args.time, args.date, args.speed)
    step = 1 / args.fps

    if args.snapshot:
        now = clock.origin
        frames = int(args.warmup * args.fps)
        for _ in range(frames):
            img = scene.render(now, step)
        img = panel.on_panel(scene.render(now, step))
        img.resize((img.width * 10, img.height * 10), resample=0).save(args.snapshot)
        print(f"wrote {args.snapshot}")
        return

    dark = [hhmm(t) for t in cfg["dark"]] if cfg.get("dark") else None

    def is_dark(t):
        if not dark:
            return False
        start, end = dark
        return start <= t < end if start < end else (t >= start or t < end)

    matrix = make_matrix(cfg)
    canvas = matrix.CreateFrameCanvas()
    last_real = time.monotonic()
    while True:
        real, now = time.monotonic(), clock.now()
        dt = min(real - last_real, 0.25)
        last_real = real
        img = scene.render(now, dt)
        if is_dark(now.time()):
            canvas.Clear()
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(1)
            continue
        canvas.SetImage(panel.on_panel(img, (matrix.width, matrix.height)))
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(max(0.0, step - (time.monotonic() - real)))


if __name__ == "__main__":
    main()
