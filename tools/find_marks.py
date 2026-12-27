"""Finds every door, pipe, net and line guide on the levels' maps, and writes them to
spriteboard/sprites/marks.json, which is in the repo: run it again only if a map is redrawn or a
new one added (a map that isn't here keeps what it has).

  .venv/bin/python tools/find_marks.py

A tile is known by the pattern of its pixels, whatever its colors: each pixel as the place of its
color in the order the colors turn up, hashed."""

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spriteboard.catalog import game_of
from spriteboard.mario.levels import KNOWN_MARKS, known_marks
from spriteboard.sheets import find_sheet, open_sheet, sheet_ids, use_config

CELL = 16
# what's looked at of each, from its top left: the part its background can't show through
LOOK = {"door": (0, 16, 16, 16), "boss_door": (0, 16, 32, 32), "pipe": (1, 1, 30, 14)}
TALL = {"door": 32, "boss_door": 48, "pipe": 0}  # px down to its floor (a pipe's is its mouth)
KNOWN = {
    "SMB1": {"pipe": "f5d44f69a772"},
    "SMB3": {"pipe": "2884da0a0e67"},
    "SMW": {"door": "ec3a7094561b", "boss_door": "b2c960b06ed5", "pipe": "5043b29c94d3"},
}
# SMB3's doors are plain boxes, 16 x 32, in its level's color
SMB3_DOORS = ((86, 29, 0), (102, 102, 102), (234, 158, 34), (108, 7, 0))
# where Wendy and Lemmy come up out of the pipes: he can't leave by those
BOSS_PIPES = ("smw/stages/6-wendys-castle-3-3", "smw/stages/3-lemmys-castle-4-4")

# SMW's nets: their mesh, an 8 x 8 tile of it at a time, and the swivel doors in them
MESH = 8
NET_DOOR = 48
LEAST_LINE = 64  # px: a shorter line crosses no panel

# a ghost house's front doors: sprites in the game, so its map has only the dark doorway
GHOST_DOORS = {"smw/stages/ghost-house-entrance": [184, 400]}

ABOUT = "What's on the maps, found by tools/find_marks.py. docs/DATA.md has the format."


def pattern(pixels):
    _, first, place = np.unique(pixels.ravel(), return_index=True, return_inverse=True)
    order = np.argsort(np.argsort(first))[place]
    return hashlib.md5(order.astype(np.uint8).tobytes(), usedforsecurity=False).hexdigest()[:12]


def _under_pipe(flat, x, y, known):
    """Whether there's more pipe above a pipe's rim: then it's the bottom of one."""
    if y < CELL:
        return False
    above = flat[y - CELL + 1 : y - 1, x + 1 : x + 31]
    striped = (above == above[0]).all() and (above[0] != above[0, 0]).any()
    return striped or pattern(above) == known


def find(game, rgba):
    """[[kind, x, y], ...] on a map's pixels, from its left."""
    c = rgba.astype(np.uint32)
    flat = np.where(c[..., 3] > 0, (c[..., 0] << 16 | c[..., 1] << 8 | c[..., 2]) + 1, 0)
    high, wide = flat.shape
    out = []
    for kind, known in KNOWN[game].items():
        dx, dy, w, h = LOOK[kind]
        for y in range(0, high - dy - h + 1, CELL):
            for x in range(0, wide - dx - w + 1, CELL):
                look = flat[y + dy : y + dy + h, x + dx : x + dx + w]
                if (look[h // 2] == look[h // 2, 0]).all() or pattern(look) != known:
                    continue
                if kind != "pipe" or not _under_pipe(flat, x, y, known):
                    out.append([kind, x, y + TALL[kind]])
    if game == "SMB3":
        out += _plain_doors(flat)
        out += _black_doors(flat)
    return sorted(out, key=lambda e: e[1:])


def _plain_doors(flat):
    high, wide = flat.shape
    for r, g, b in SMB3_DOORS:
        same = flat == (r << 16 | g << 8 | b) + 1
        for y in range(0, high - 31, CELL):
            for x in range(0, wide - 15, CELL):
                if not (same[y, x] and same[y : y + 32, x : x + 16].all()):
                    continue
                # not part of something bigger in that color
                beside = [same[y : y + 32, s] for s in (x - 1, x + 16) if 0 <= s < wide]
                if not any(side.all() for side in beside):
                    yield ["door", x, y + 32]


def _black_doors(flat):
    """SMB3's Giant Land doors: a 16 x 32 black box in a wall, standing on the floor."""
    high, wide = flat.shape
    for y in range(CELL, high - 32, CELL):
        for x in range(CELL, wide - 15 - CELL, CELL):
            if not (flat[y : y + 32, x : x + 16] == 1).all():
                continue
            beside = [flat[y : y + 32, x - 1], flat[y : y + 32, x + 16]]
            if any((side == 1).all() or (side == 1).mean() > 0.25 for side in beside):
                continue
            if not (flat[y + 32, x : x + 16] == 1).all():
                continue
            if (flat[y - 1, x : x + 16] == 1).all():
                continue
            yield ["door", x, y + 32]


def find_nets(rgba):
    """(nets, net doors) on an SMW map. Nets are [[x0, x1, y of the bottom row, how tall], ...],
    the mesh and half its frame: the biggest boxes that fit in each, overlapping where one isn't
    a plain box. Doors are [[x, y], ...], each one's top left."""
    black = (rgba[..., :3] == 0).all(-1) & (rgba[..., 3] > 0)
    clear = rgba[..., 3] == 0
    high, wide = (n // MESH for n in black.shape)
    mesh = np.zeros((high, wide), bool)
    for r in range(high):
        for c in range(wide):
            box = np.s_[r * MESH : (r + 1) * MESH, c * MESH : (c + 1) * MESH]
            mesh[r, c] = _is_mesh(black[box], clear[box])
    doors = []
    for r, c in zip(*np.nonzero(mesh), strict=True):
        # a door's own mesh is 4 x 4 in a frame a tile thick: nothing but frame round it
        ring = mesh[max(r - 1, 0) : r + 5, max(c - 1, 0) : c + 5]
        if r and c and mesh[r : r + 4, c : c + 4].all() and ring.sum() == 16:
            beyond = mesh[max(r - 2, 0) : r + 6, max(c - 2, 0) : c + 6]
            if beyond.sum() > 16:
                doors.append([int(c - 1) * MESH, int(r - 1) * MESH])
    for x, y in doors:
        mesh[y // MESH : (y + NET_DOOR) // MESH, x // MESH : (x + NET_DOOR) // MESH] = True
    nets = [
        [x0 * MESH - 4, x1 * MESH + 3, y1 * MESH + 2, (y1 - y0) * MESH + 4]
        for x0, x1, y0, y1 in _biggest_boxes(mesh)
    ]
    return nets, doors


def _is_mesh(black, clear):
    """Black diagonals crossing, the background showing between them."""
    if not (black | clear).all() or not 16 <= black.sum() <= 36:
        return False
    # every row and column crosses a strand or two, never a frame's solid edge
    return all(1 <= n <= 5 for n in (*black.sum(0), *black.sum(1)))


def _biggest_boxes(mask):
    """Every box of set cells that no bigger one holds, [(x0, x1, y0, y1), ...], ends past the
    last."""
    high, wide = mask.shape
    boxes = set()
    for top in range(high):
        run = np.ones(wide, bool)
        for bottom in range(top, high):
            run &= mask[bottom]
            if not run.any():
                break
            edges = np.flatnonzero(np.diff(np.r_[0, run.astype(int), 0]))
            for x0, x1 in zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True):
                up = top > 0 and mask[top - 1, x0:x1].all()
                down = bottom + 1 < high and mask[bottom + 1, x0:x1].all()
                if not up and not down:
                    boxes.add((x0, x1, top, bottom + 1))
    return sorted(boxes)


def find_lines(rgba):
    """[[x0, x1, y], ...]: the level stretches of an SMW map's line guides, dotted (a Grinder's)
    or solid (a Fuzzy's, or a platform's): a row of black, or black and white by turns, with
    nothing above it or below."""
    clear = rgba[..., 3] == 0
    black = (rgba[..., :3] == 0).all(-1) & ~clear
    white = (rgba[..., :3] >= 232).all(-1) & ~clear
    out = []
    for y in range(1, rgba.shape[0] - 1):
        alone = clear[y - 1] & clear[y + 1]
        for on in (
            black[y] & alone,
            (black[y] & np.roll(white[y], 1) | white[y] & np.roll(black[y], 1)) & alone,
        ):
            edges = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            for x0, x1 in zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True):
                if x1 - x0 >= LEAST_LINE:
                    out.append([x0, x1 - 1, y])
    return sorted(out)


def on_map(sheet):
    """(sheet, what's on it), or (sheet, None) if its map isn't here."""
    if find_sheet(sheet) is None:
        return sheet, None
    game, rgba = game_of(sheet), np.asarray(open_sheet(sheet).convert("RGBA"))
    exits = find(game, rgba)
    if sheet in BOSS_PIPES:
        exits = [["boss_pipe" if k == "pipe" else k, x, y] for k, x, y in exits]
    if sheet in GHOST_DOORS:
        exits.append(["ghost_door", *GHOST_DOORS[sheet]])
    nets, net_doors = find_nets(rgba) if game == "SMW" else ([], [])
    lines = find_lines(rgba) if game == "SMW" else []
    found = {"exits": exits, "nets": nets, "net_doors": net_doors, "lines": lines}
    return sheet, {kind: marks for kind, marks in found.items() if marks}


def main():
    use_config()
    old = known_marks()
    maps = [s for s in sheet_ids() if "/stages/" in s]
    with ProcessPoolExecutor(6) as pool:
        found = dict(pool.map(on_map, maps, chunksize=8))
    rows = {s: old.get(s, {}) if got is None else got for s, got in found.items()}
    lines = [f"  {json.dumps(s)}: {json.dumps(got)}" for s, got in rows.items() if got]
    KNOWN_MARKS.write_text(
        "{\n  " + f'"_comment": {json.dumps(ABOUT)},\n' + ",\n".join(lines) + "\n}\n"
    )
    for kind in ("exits", "nets", "net_doors", "lines"):
        counts = [len(got[kind]) for got in rows.values() if kind in got]
        print(f"{kind}: {sum(counts)} on {len(counts)} maps")


if __name__ == "__main__":
    main()
