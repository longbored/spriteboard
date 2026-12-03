#!/usr/bin/env python3
"""Sprite board: an off-season sprite scene and clock for a 64x32 LED panel.

On the Pi this drives the panel through rpi-rgb-led-matrix. Anywhere else it
falls back to RGBMatrixEmulator (see emulator_config.json; the browser adapter
serves the panel at http://localhost:8888).

Preview examples:
  python main.py --time 17:05 --speed 60           # watch sunset in a minute
  python main.py --time 23:00 --weather snow       # a snowy night
  python main.py --snapshot out.png --time 12:00 --weather rain
"""
import argparse
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from spriteboard.scene import DEFAULT_LOOK, Scene, W, H
from spriteboard.sheets import cast_names, load_cast
from spriteboard.weather import KINDS, FixedWeather, Weather, WeatherFeed

HERE = Path(__file__).resolve().parent
log = logging.getLogger("spriteboard")


def load_config(path):
    cfg = json.loads(path.read_text()) if path.exists() else {}
    w = dict(cfg.get("weather", {}))
    borrowed = cfg.get("scoreboard_config")
    if borrowed and Path(borrowed).exists():  # reuse the MLB scoreboard's weather key
        sb = json.loads(Path(borrowed).read_text()).get("weather", {})
        w.setdefault("apikey", sb.get("apikey"))
        w.setdefault("location", sb.get("location"))
        w.setdefault("imperial", not sb.get("metric_units", False))
    cfg["weather"] = w
    return cfg


def make_matrix(cfg):
    try:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions
    except ImportError:
        from RGBMatrixEmulator import RGBMatrix, RGBMatrixOptions
    panel = cfg.get("panel", {})
    o = RGBMatrixOptions()
    o.rows, o.cols = H, W
    o.hardware_mapping = panel.get("gpio_mapping", "adafruit-hat")
    o.gpio_slowdown = panel.get("gpio_slowdown", 4)
    o.brightness = panel.get("brightness", 60)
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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    ap.add_argument("--time", help="start the clock at HH:MM (preview)")
    ap.add_argument("--date", help="pretend it's YYYY-MM-DD (preview)")
    ap.add_argument("--speed", type=float, default=1.0, help="clock speed multiplier (preview)")
    ap.add_argument("--weather", choices=KINDS, help="fixed weather instead of the live feed")
    ap.add_argument("--clouds", type=int, help="cloud cover %% with --weather")
    ap.add_argument("--intensity", type=float, default=1.0, help="rain/snow strength with --weather")
    ap.add_argument("--snow-cover", type=float, help="start with this much snow on the ground (0-1)")
    ap.add_argument("--theme", choices=("mario", "cottage"), help="which scene to show")
    ap.add_argument("--cast", help="comma-separated characters, e.g. smb1_mario,smb1_luigi or wanderer")
    ap.add_argument("--fps", type=float, default=20)
    ap.add_argument("--snapshot", type=Path, help="write one frame as a PNG (x10) and exit")
    ap.add_argument("--warmup", type=float, default=8, help="seconds simulated before a snapshot")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    cfg = load_config(args.config)
    tz = ZoneInfo(cfg.get("timezone", "America/Denver"))
    loc = cfg.get("location", {})
    awake = cfg.get("awake", ["07:00", "21:00"])
    looks = {"wanderer": DEFAULT_LOOK, **load_cast()}
    names = cast_names(args.cast.split(",") if args.cast else cfg.get("cast") or [n for n in looks if n != "wanderer"] or ["wanderer"])
    log.info("cast: %s", ", ".join(names))
    from spriteboard.mario import THEME_FILE, MarioScene
    theme = args.theme or cfg.get("theme") or ("mario" if THEME_FILE.exists() else "cottage")
    log.info("theme: %s%s", theme, f" ({', '.join(cfg['games'])} only)" if cfg.get("games") else "")
    scene_cls = MarioScene if theme == "mario" else Scene
    clock_cfg = cfg.get("clock", {})
    extra = ({"playlist_file": HERE / ".playlist.json", "games": cfg.get("games")}
             if scene_cls is MarioScene else {})
    scene = scene_cls(cast=[looks[n] for n in names], **extra,
                  clock_size=clock_cfg.get("size", "small"),
                  clock_corner=clock_cfg.get("corner", "top-left"),
                  lat=loc.get("lat", 40.7128), lon=loc.get("lon", -74.0060),
                  awake=(hhmm(awake[0]), hhmm(awake[1])),
                  lights_out=hhmm(cfg.get("lights_out", "22:30")))
    if args.snow_cover is not None:
        scene.snow_cover = args.snow_cover
        scene.snowman = args.snow_cover >= 0.95

    w = cfg["weather"]
    if args.weather:
        clouds = args.clouds if args.clouds is not None else {"clear": 10, "clouds": 60, "fog": 50}.get(args.weather, 90)
        feed = FixedWeather(Weather(args.weather, clouds, args.intensity, 30.0))
    elif w.get("apikey") and w.get("location"):
        feed = WeatherFeed(w["apikey"], w["location"], w.get("imperial", True))
    else:
        log.info("no weather key configured; showing clear skies")
        feed = FixedWeather(Weather())

    clock = Clock(tz, args.time, args.date, args.speed)
    step = 1 / args.fps

    if args.snapshot:
        now = clock.origin
        frames = int(args.warmup * args.fps)
        for _ in range(frames):
            img = scene.render(now, feed.current, step)
        img = scene.render(now, feed.current, step)
        img.resize((W * 10, H * 10), resample=0).save(args.snapshot)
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
    last_real, last_sim = time.monotonic(), clock.now()
    while True:
        real, now = time.monotonic(), clock.now()
        dt = min(real - last_real, 0.25)
        sim_dt = (now - last_sim).total_seconds()
        last_real, last_sim = real, now
        img = scene.render(now, feed.current, dt, sim_dt)
        if is_dark(now.time()):
            canvas.Clear()
            canvas = matrix.SwapOnVSync(canvas)
            time.sleep(1)
            continue
        canvas.SetImage(img)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(max(0.0, step - (time.monotonic() - real)))


if __name__ == "__main__":
    main()
