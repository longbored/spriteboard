#!/usr/bin/env python3
"""Demo / test runs for the Mario theme, separate from the everyday loop.

  python demo.py scenes              # every scene in turn, numbered in the top-right corner
  python demo.py characters          # every enemy (in each colouring) getting dealt with

Scene numbers follow the order of the levels and pieces in mario.json, and are
printed as they come up (number, level, x on the map), so "scene 37" can be
found again later. While it runs, type into the terminal (each followed by Enter):

  (just Enter)  next              b   back
  a number      jump to it        p   pause / resume auto-advance
  n             night / day       d   dusk, then dawn, then day again
  q             quit

Paused in the characters demo, the same enemy keeps arriving the way it does
in the everyday loop: a new one every enemy_every seconds (from mario.json)
after the last is dealt with.

On the Pi, stop the sprite board first (the two can't share the panel):

  sudo systemctl stop spriteboard
  sudo /home/pi/mlb-led-scoreboard/venv/bin/python3 ~/spriteboard/demo.py scenes
  sudo systemctl start spriteboard

--sheet out.png writes every scene into one image instead (no panel needed).
"""
import argparse
import queue
import random
import sys
import threading
import time
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

from main import HERE, load_config, make_matrix
from spriteboard import astro, font
from spriteboard.mario import MarioScene
from spriteboard.scene import W, H
from spriteboard.sheets import load_cast
from spriteboard.weather import Weather

FPS = 20
LAT, LON = 40.7128, -74.0060


def label(img, text, colour=(255, 255, 255)):
    """Text in the top-right corner, outlined so it reads on any background."""
    font.draw_tiny(img, text, W - 1 - font.tiny_width(text), 1, colour, outline=(0, 0, 0))


def scenes_list(scene):
    return [(li, pi) for li, lv in enumerate(scene.levels) for pi in range(len(lv["pieces"]))]


def describe(scene, n, li, pi, theme_levels):
    lv = theme_levels[li]
    x, *_rest = lv["pieces"][pi]
    extra = []
    if scene.levels[li]["night"]:
        extra.append("night only")
    if scene.levels[li]["pieces"][pi][4]:
        extra.append("underwater")
    elif scene.levels[li]["pieces"][pi][3]:
        extra.append("indoor")
    return f"scene {n:2d}: {lv['name']}, x={x}" + (f" ({', '.join(extra)})" if extra else "")


def character_tests(scene):
    """(level, piece, enemy kind, colours) for each enemy in each colouring."""
    tests, seen = [], set()
    for li, lv in enumerate(scene.levels):
        for pi, piece in enumerate(lv["pieces"]):
            indoor, underwater = piece[3], piece[4]
            look = lv["indoor"] if indoor else "outdoors"
            for kind in lv["enemies"]:
                variants = scene.enemy_kinds[kind][1]
                colours = look if indoor and (look in variants or "underground" in variants) else "outdoors"
                if (kind, colours) not in seen:
                    seen.add((kind, colours))
                    tests.append((li, pi, kind, colours))
    if scene.oneup:
        tests.append((0, 0, "oneup", "outdoors"))
    return tests


def keyboard(q):
    for line in sys.stdin:
        q.put(line.strip().lower())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["scenes", "characters"])
    ap.add_argument("--seconds", type=float, default=8, help="time on each scene (scenes mode)")
    ap.add_argument("--start", type=int, default=1, help="scene or test number to start at")
    ap.add_argument("--sheet", help="write all scenes into this PNG instead of showing them")
    ap.add_argument("--index", help="with --sheet: also write which level and piece each cell is, as JSON")
    ap.add_argument("--config", default=str(HERE / "config.json"))
    args = ap.parse_args()

    import json
    from pathlib import Path
    cfg = load_config(Path(args.config))
    tz = ZoneInfo(cfg.get("timezone", "America/Denver"))
    cast = load_cast()
    scene = MarioScene(cast=[cast[n] for n in ("smb1_mario", "smb1_luigi") if n in cast],
                       lat=LAT, lon=LON, awake=(dtime(7), dtime(21)),
                       lights_out=dtime(22, 30))
    scene.auto = False
    theme_levels = json.loads((HERE / "spriteboard/sprites/mario.json").read_text())["levels"]
    weather = Weather("clear", 10, 1.0, 50.0)
    noon = datetime.now(tz).replace(hour=12, minute=0)
    step = 1 / FPS

    if args.mode == "scenes":
        items = scenes_list(scene)
    else:
        items = character_tests(scene)

    if args.sheet:
        cols = 6
        rows = (len(items) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * 200, rows * 112), (50, 50, 50))
        d = ImageDraw.Draw(sheet)
        for n, item in enumerate(items, 1):
            li, pi = item[0], item[1]
            scene.goto(li, pi)
            for _ in range(10):
                img = scene.render(noon, weather, step)
            label(img, str(n))
            X, Y = ((n - 1) % cols) * 200, ((n - 1) // cols) * 112
            sheet.paste(img.resize((192, 96), Image.NEAREST), (X, Y + 14))
            text = describe(scene, n, li, pi, theme_levels).split(": ", 1)[1]
            d.text((X, Y + 1), f"{n}: {text}"[:32], fill=(255, 255, 0))
        sheet.save(args.sheet)
        if args.index and args.mode == "scenes":
            cells = [{"n": n, "level": theme_levels[li]["name"], "sheet": theme_levels[li]["sheet"],
                      "game": theme_levels[li].get("game", "SMB1"), "piece": pi,
                      "label": describe(scene, n, li, pi, theme_levels).split(": ", 1)[1],
                      "box": [((n - 1) % cols) * 200, ((n - 1) // cols) * 112 + 14, 192, 96]}
                     for n, (li, pi) in enumerate(items, 1)]
            Path(args.index).write_text(json.dumps(cells))
        print(f"wrote {args.sheet} ({len(items)} {args.mode})")
        return

    keys = queue.Queue()
    if sys.stdin.isatty():
        threading.Thread(target=keyboard, args=(keys,), daemon=True).start()
    matrix = make_matrix(cfg)
    canvas = matrix.CreateFrameCanvas()
    i, paused = max(0, min(args.start - 1, len(items) - 1)), False
    next_enemy = None          # when the next one arrives, while paused on a character test

    def show(i):
        li, pi = items[i][0], items[i][1]
        scene.goto(li, pi)
        if args.mode == "scenes":
            print(describe(scene, i + 1, li, pi, theme_levels), flush=True)
        else:
            kind, colours = items[i][2], items[i][3]
            print(f"test {i + 1:2d}: {kind} ({colours}) on {theme_levels[li]['name']}", flush=True)
            scene._spawn_oneup() if kind == "oneup" else scene._spawn(kind)
        return time.monotonic()

    # Lighting: the scene is drawn at a time of day that gives it (today's sun times here).
    lighting = "day"

    def lit_time():
        now = datetime.now(tz)
        _, rise, set_, _ = astro.day_window(now, LAT, LON)
        at = {"day": now.replace(hour=12, minute=0), "dusk": set_ + timedelta(minutes=10),
              "dawn": rise - timedelta(minutes=15), "night": set_ + timedelta(minutes=90)}[lighting]
        return at.replace(second=now.second, microsecond=now.microsecond)

    started = show(i)
    while True:
        frame_start = time.monotonic()
        try:
            key = keys.get_nowait()
        except queue.Empty:
            key = None
        jump = None
        if key == "q":
            break
        elif key == "p":
            paused = not paused
            next_enemy = None
            print("paused" if paused else "resumed", flush=True)
        elif key in ("n", "d"):
            if key == "n":
                lighting = "day" if lighting == "night" else "night"
            else:
                lighting = {"dusk": "dawn", "dawn": "day"}.get(lighting, "dusk")
            print(f"lighting: {lighting}", flush=True)
        elif key == "b":
            jump = (i - 1) % len(items)
        elif key == "":
            jump = (i + 1) % len(items)
        elif key and key.isdigit():
            jump = max(0, min(int(key) - 1, len(items) - 1))

        elapsed = frame_start - started
        if jump is None and not paused:
            if args.mode == "scenes" and elapsed > args.seconds:
                jump = (i + 1) % len(items)
            elif args.mode == "characters":
                done = scene.enemy is None and not scene.hero.busy and elapsed > 2
                if done or elapsed > 20:
                    time.sleep(0.8)
                    jump = (i + 1) % len(items)
        if jump is not None:
            i = jump
            next_enemy = None
            started = show(i)
        elif paused and args.mode == "characters" and scene.enemy is None and not scene.hero.busy:
            # Another of the same, on the everyday loop's timing.
            if next_enemy is None:
                next_enemy = frame_start + random.uniform(*scene.enemy_every)
            elif frame_start >= next_enemy:
                scene._spawn_oneup() if items[i][2] == "oneup" else scene._spawn(items[i][2])
                if scene.enemy:            # (a Cheep-Cheep waits until the hero stands still)
                    next_enemy = None

        img = scene.render(lit_time(), weather, step)
        label(img, str(i + 1))
        canvas.SetImage(img)
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(max(0.0, step - (time.monotonic() - frame_start)))


if __name__ == "__main__":
    main()
