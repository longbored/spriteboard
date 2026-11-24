#!/usr/bin/env python3
"""Rebuild spriteboard/sprites/scenes.json: every Mario-theme scene as a grid of
tiles from the tileset sheet, so the board needs no level maps.

Run on the Mac after changing the scenes in mario.json (the level maps must be in
spriteboard/sprites/ for this; the Pi doesn't need them):

    .venv/bin/python tools/build_scenes.py

Each scene is cut from its level map, split along the level's 16 px tile grid,
and each tile is matched to a cell of the tileset by its pattern (which pixels
share a colour). The maps and the tileset come from different emulator
palettes, so colours aren't compared exactly; when a pattern appears in several
palettes (overworld, underground, castle...), the closest colours win.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
SPRITES = HERE / "spriteboard" / "sprites"
TILESET = "NES - Super Mario Bros. - Miscellaneous - Tileset.png"
SHEET_BGS = [(0, 41, 140), (12, 69, 176)]   # the sheet's own backgrounds, between cells
                                            # (the Mushrooms and Snow sections use the second)
CLEAR = (148, 148, 255)        # see-through pixels in the tileset's cells
SKY = (92, 148, 252)           # the level maps' daytime sky
WATER = (32, 56, 236)          # and their underwater blue
W, H = 64, 32


def rgb(img):
    return np.asarray(img.convert("RGB"), dtype=np.int32)


def cells(ts):
    """Top-left corners of the tileset's 16x16 cells: blocks with no sheet
    background inside, and sheet background just above and to the left."""
    bg = np.zeros(ts.shape[:2], dtype=bool)
    for colour in SHEET_BGS:
        bg |= np.all(ts == colour, axis=2)
    bg = np.pad(bg, 1, constant_values=True)                  # the edge counts as background
    h, w = bg.shape
    found = []
    for y in range(1, h - 16):
        for x in range(1, w - 16):
            if bg[y - 1, x:x + 16].all() and bg[y:y + 16, x - 1].all() and not bg[y:y + 16, x:x + 16].any():
                found.append((x - 1, y - 1))
    return found


def codes(tile):
    """Colours as small integers (24-bit packed)."""
    return (tile[..., 0] << 16) | (tile[..., 1] << 8) | tile[..., 2]


def pack(c):
    return (c[0] << 16) | (c[1] << 8) | c[2]


def match(mtile, bg, cands):
    """Tileset cells drawing this map tile: every tileset colour must stand for
    one map colour (and its see-through colour for the map's background).
    Returns [((x, y), cost, {tileset colour: map colour})], cheapest first."""
    m = codes(mtile)
    hits = []
    for (x, y), c, cc in cands:
        ok, cost, mapping = True, 0, {}
        for col in np.unique(cc):
            vals = np.unique(m[cc == col])
            if len(vals) != 1:
                ok = False
                break
            v = int(vals[0])
            mapping[int(col)] = v
            if col == pack(CLEAR):
                if v != pack(bg):
                    ok = False
                    break
                continue
            a = np.array([(col >> 16) & 255, (col >> 8) & 255, col & 255])
            b = np.array([(v >> 16) & 255, (v >> 8) & 255, v & 255])
            cost += int(np.abs(a - b).sum()) * int((cc == col).sum())
        if ok:
            hits.append(((x, y), cost, mapping))
    return sorted(hits, key=lambda h: h[1])


def nearest(mtile, bg, cands, limit=16):
    """For a tile with no exact match (a glitch or a label drawn on the map): the
    cell it differs from in the fewest pixels, if that's at most `limit`."""
    m = codes(mtile)
    best = None
    for (x, y), c, cc in cands:
        errors, mapping = 0, {}
        for col in np.unique(cc):
            vals = m[cc == col]
            if col == pack(CLEAR):
                errors += int((vals != pack(bg)).sum())
            else:
                uniq, counts = np.unique(vals, return_counts=True)
                errors += int(len(vals) - counts.max())
                mapping[int(col)] = int(uniq[counts.argmax()])
        if best is None or errors < best[1]:
            best = ((x, y), errors, mapping)
    return best if best and best[1] <= limit else None


def main():
    theme = json.loads((SPRITES / "mario.json").read_text())
    ts = rgb(Image.open(SPRITES / TILESET))
    cand = []
    for x, y in cells(ts):
        c = ts[y:y + 16, x:x + 16]
        cand.append(((x, y), c, codes(c)))
    print(f"{len(cand)} tileset cells")
    palette = {tuple(p) for _, c, _ in cand for p in c.reshape(-1, 3).tolist()} - {CLEAR}
    palette = np.array(sorted(palette))

    def in_palette(v):
        """The tileset colour nearest a map colour."""
        rgbv = np.array([(v >> 16) & 255, (v >> 8) & 255, v & 255])
        return [int(c) for c in palette[np.abs(palette - rgbv).sum(axis=1).argmin()]]


    # Pass 1: every scene tile and the cells that could draw it.
    tiles, cache, missing = [], {}, 0
    for level in theme["levels"]:
        m = rgb(Image.open(SPRITES / level["sheet"]))
        for x, lo, hi, *row in level["pieces"]:
            top = row[0] if row else level["top"]
            band = top // 240 * 240
            window = m[top:top + H, x:x + W]
            bg = SKY if np.all(window == SKY, axis=2).any() else (0, 0, 0)
            gx0, gy0 = x // 16 * 16, band + (top - band) // 16 * 16
            grid = []
            for ty in range(gy0, top + H, 16):
                line = []
                for tx in range(gx0, x + W, 16):
                    mt = m[ty:ty + 16, tx:tx + 16]
                    if np.all(mt == bg, axis=2).all():
                        line.append(None)
                        continue
                    key = (codes(mt).tobytes(), bg)
                    if key not in cache:
                        hits = match(mt, bg, cand)
                        if not hits and np.all(mt == bg, axis=2).mean() < 0.75:
                            near = nearest(mt, bg, cand)
                            if near:
                                hits = [near]
                                print(f"  {level['name']} x={x}: map tile ({tx},{ty}) is off by "
                                      f"{near[1]} px from the nearest tile; using it", file=sys.stderr)
                        if not hits:
                            print(f"  {level['name']} x={x}: map tile ({tx},{ty}) left empty "
                                  f"(nothing on the tileset; likely a label drawn on the map)", file=sys.stderr)
                        cache[key] = hits
                    line.append(key if cache[key] else None)
                    missing += not cache[key]
                grid.append(line)
            underwater = bool(np.all(window == WATER, axis=2).sum() > W * H // 4)
            tiles.append((level["name"], x, top, x - gx0, top - gy0, bg, underwater, grid))

    # Which tileset colour each map colour is, voted on by the cheapest matches.
    votes = {}
    for hits in cache.values():
        if hits:
            for col, v in hits[0][2].items():
                close = sum(abs(((col >> k) & 255) - ((v >> k) & 255)) for k in (16, 8, 0)) < 120
                if col != pack(CLEAR) and close:       # only trust it if the colours are alike
                    votes.setdefault(v, {}).setdefault(col, 0)
                    votes[v][col] += 1
    learned = {v: max(cols, key=cols.get) for v, cols in votes.items()}

    def want(v):
        if v in learned:
            rgbv = learned[v]
            return [(rgbv >> 16) & 255, (rgbv >> 8) & 255, rgbv & 255]
        return in_palette(v)

    def cell(hits):
        """The cell needing the fewest colours changed (the right palette, if the
        tileset has it): [x, y], plus {tileset colour: colour to draw} if any."""
        def changes(h):
            return {"%d,%d,%d" % ((c >> 16) & 255, (c >> 8) & 255, c & 255): want(v)
                    for c, v in h[2].items() if c != pack(CLEAR)
                    and want(v) != [(c >> 16) & 255, (c >> 8) & 255, c & 255]}
        best = min(hits, key=lambda h: (len(changes(h)), h[1]))
        swap = changes(best)
        return [*best[0], swap] if swap else list(best[0])

    # Pass 2: write them out.
    scenes = []
    for name, x, top, dx, dy, bg, underwater, grid in tiles:
        scenes.append({"level": name, "x": x, "top": top, "dx": dx, "dy": dy,
                       "background": "sky" if bg == SKY else "black", "underwater": underwater,
                       "grid": [[cell(cache[k]) if k else None for k in line] for line in grid]})
    out = {"_comment": "Generated by tools/build_scenes.py from the level maps; don't edit by hand.",
           "tileset": TILESET, "scenes": scenes}
    (SPRITES / "scenes.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{len(scenes)} scenes, {len(cache)} distinct tiles, {missing} tiles without a match")


if __name__ == "__main__":
    main()
