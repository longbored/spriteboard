#!/usr/bin/env python3
"""Demo / test runs for the Mario theme, separate from the everyday loop.

  python demo.py scenes              # every scene in turn, numbered in the top-right corner
  python demo.py characters          # every enemy (in each coloring) getting dealt with

Scene numbers follow the order of the levels and pieces in mario.json, and are
printed as they come up (number, level, x on the map), so "scene 37" can be
found again later. While it runs, type into the terminal (each followed by Enter):

  (just Enter)  next              b   back
  a number      jump to it        p   pause / resume auto-advance
  q             quit

Paused in the characters demo, the same enemy keeps arriving the way it does
in the everyday loop: a new one every enemy_every seconds (from mario.json)
after the last is dealt with.

On the Pi, stop the sprite board first (the two can't share the panel):

  sudo systemctl stop spriteboard
  sudo ~/spriteboard/.venv/bin/python demo.py scenes      # (from ~/spriteboard; root, for the panel)
  sudo systemctl start spriteboard

--sheet out.png writes every scene into one image instead (no panel needed).
"""

import argparse
import queue
import random
import sys
import threading
import time
from datetime import datetime

from PIL import Image, ImageDraw

from main import HERE, load_config, local_zone, make_matrix
from spriteboard import font, panel

if __name__ == "__main__":  # (the display's size, before anything takes it: panel.py)
    panel.from_args(HERE / "config.json")

from spriteboard.mario import MarioScene
from spriteboard.mario.theme import NotEnough
from spriteboard.scene import H, W
from spriteboard.sheets import load_cast, sprites_dir, use_config

FPS = 20


def label(img, text, color=(255, 255, 255)):
    """Text in the top-right corner, outlined so it reads on any background."""
    font.draw_tiny(img, text, W - 1 - font.tiny_width(text), 1, color, outline=(0, 0, 0))


def scenes_list(scene):
    return [(li, pi) for li, lv in enumerate(scene.levels) for pi in range(len(lv.stages))]


def describe(scene, li, pi):
    """A scene in a few words: its level, where it is on the map, and what's special about it."""
    level = scene.levels[li]
    stage = level.stages[pi]
    extra = []
    if stage.night:
        extra.append("night")
    if stage.waterfall:
        extra.append("waterfall")
    elif stage.surface is not None:
        extra.append("wading")
    elif stage.underwater:
        extra.append("underwater")
    elif stage.indoor:
        extra.append("indoor")
    if stage.ice:
        extra.append("ice")
    if stage.outlines == "teal":
        extra.append("teal outlines")
    if stage.enemies != level.enemies:
        extra.append("own enemies")
    return f"{level.name}, x={stage.x}" + (f" ({', '.join(extra)})" if extra else "")


def character_tests(scene):
    """(level, piece, enemy kind, colors) for each enemy in each coloring."""
    tests, seen = [], set()
    for li, lv in enumerate(scene.levels):
        for pi, stage in enumerate(lv.stages):
            look = lv.indoor_colors if stage.indoor else "outdoors"
            for kind in stage.enemies:
                variants = scene.theme.enemy_kinds[kind].variants
                colors = (
                    "teal"
                    if stage.outlines == "teal" and "teal" in variants
                    else look
                    if stage.indoor and (look in variants or "underground" in variants)
                    else "outdoors"
                )
                if (kind, colors) not in seen:
                    seen.add((kind, colors))
                    tests.append((li, pi, kind, colors))
    if scene.oneup:
        tests.append((0, 0, "oneup", "outdoors"))
    return tests


def keyboard(q):
    for line in sys.stdin:
        q.put(line.strip().lower())


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("mode", choices=["scenes", "characters"])
    ap.add_argument("--seconds", type=float, default=8, help="time on each scene (scenes mode)")
    ap.add_argument("--start", type=int, default=1, help="scene or test number to start at")
    ap.add_argument("--sheet", help="write all scenes into this PNG instead of showing them")
    ap.add_argument(
        "--index", help="with --sheet: also write which level and piece each cell is, as JSON"
    )
    ap.add_argument("--config", default=str(HERE / "config.json"))
    ap.add_argument("--panel", help="the display's size, e.g. 64x64 (default: the config's)")
    args = ap.parse_args()

    import json
    from pathlib import Path

    cfg = load_config(Path(args.config))
    tz = local_zone(cfg.get("timezone"))
    use_config(args.config)  # (where the sprite sheets are)
    cast = load_cast()
    try:
        scene = MarioScene(cast=[cast[n] for n in ("smb1_mario", "smb1_luigi") if n in cast])
    except NotEnough as e:
        sys.exit(f"{e} (looked in {sprites_dir()}): see docs/SHEETS.md")
    scene.auto = False
    noon = datetime.now(tz).replace(hour=12, minute=0)
    step = 1 / FPS

    items = scenes_list(scene) if args.mode == "scenes" else character_tests(scene)

    if args.sheet:
        cols = 6
        rows = (len(items) + cols - 1) // cols
        cell = 3 * H + 16  # (its picture at 3x, under a line of text)
        sheet = Image.new("RGB", (cols * 200, rows * cell), (50, 50, 50))
        d = ImageDraw.Draw(sheet)
        for n, item in enumerate(items, 1):
            li, pi = item[0], item[1]
            scene.goto(li, pi)
            for _ in range(10):
                img = scene.render(noon, step)
            label(img, str(n))
            X, Y = ((n - 1) % cols) * 200, ((n - 1) // cols) * cell
            sheet.paste(img.resize((192, 3 * H), Image.NEAREST), (X, Y + 14))
            text = describe(scene, li, pi)
            d.text((X, Y + 1), f"{n}: {text}"[:32], fill=(255, 255, 0))
        sheet.save(args.sheet)
        if args.index and args.mode == "scenes":
            cells = [
                {
                    "n": n,
                    "level": scene.levels[li].name,
                    "sheet": scene.levels[li].sheet,
                    "game": scene.levels[li].game,
                    "piece": pi,
                    "label": describe(scene, li, pi),
                    "box": [((n - 1) % cols) * 200, ((n - 1) // cols) * cell + 14, 192, 3 * H],
                }
                for n, (li, pi) in enumerate(items, 1)
            ]
            Path(args.index).write_text(json.dumps(cells))
        print(f"wrote {args.sheet} ({len(items)} {args.mode})")
        return

    keys = queue.Queue()
    if sys.stdin.isatty():
        threading.Thread(target=keyboard, args=(keys,), daemon=True).start()
    matrix = make_matrix(cfg)
    canvas = matrix.CreateFrameCanvas()
    i, paused = max(0, min(args.start - 1, len(items) - 1)), False
    next_enemy = None  # when the next one arrives, while paused on a character test

    def show(i):
        li, pi = items[i][0], items[i][1]
        scene.goto(li, pi)
        if args.mode == "scenes":
            print(f"scene {i + 1:2d}: {describe(scene, li, pi)}", flush=True)
        else:
            kind, colors = items[i][2], items[i][3]
            print(f"test {i + 1:2d}: {kind} ({colors}) on {scene.levels[li].name}", flush=True)
            scene.director.send_oneup() if kind == "oneup" else scene.director.send(kind)
        return time.monotonic()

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
                next_enemy = frame_start + random.uniform(*scene.director.every)
            elif frame_start >= next_enemy:
                scene.director.send_oneup() if items[i][2] == "oneup" else scene.director.send(
                    items[i][2]
                )
                if scene.enemy:  # (a Cheep-Cheep waits until the hero stands still)
                    next_enemy = None

        img = scene.render(datetime.now(tz), step)
        label(img, str(i + 1))
        canvas.SetImage(panel.on_panel(img, (matrix.width, matrix.height)))
        canvas = matrix.SwapOnVSync(canvas)
        time.sleep(max(0.0, step - (time.monotonic() - frame_start)))


if __name__ == "__main__":
    main()
