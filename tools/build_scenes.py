#!/usr/bin/env python3
"""Rebuild spriteboard/sprites/scenes.json: every Mario-theme scene as a grid of tiles from its
game's tileset sheet, so the board needs no level maps.

Run on your computer after changing the scenes in mario.json (the level maps must be in each
game's Stages/ folder; the Pi doesn't need them):

    .venv/bin/python tools/build_scenes.py

It builds the levels whose sheets are here and leaves the others' scenes as they are. Each tile
is found on its game's tileset by pattern (which pixels share a color), since maps and
tilesets come from different emulator palettes: SMB1 lists the sheet's cells; SMB3 searches the
sheet with an FFT over which pixels match their right and lower neighbors; SMW (tools/smw.py)
looks tiles up exactly (SMWTiles).

A scene is picked as 64x32, but every scene is built with up to 96 rows above "top" for a taller
panel (fewer at the top of the map, of an SMB1 map's 240 px band or under an SMB3 map's gray: over
that is another room).
Everything about the scene (background, underwater, which colors stand for which) is told from
the 32 rows picked only. Over them a tile on no sheet is redrawn or cut from the map in SMB3
and SMW, and left empty in SMB1.
"""

import json
import os
import sys
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import smw
from PIL import Image

from spriteboard.mario import levels as maps
from spriteboard.mario.levels import FILLER, LevelCatalog, is_water, moving_offset, tide_limits
from spriteboard.mario.scene_sets import foot_top
from spriteboard.sheets import (
    BUILT,
    find_sheet,
    open_sheet,
    sheet_ids,
    sheet_map,
    sheet_path,
    sprites_dir,
    use_config,
)

HERE = Path(__file__).resolve().parent.parent
SPRITES = HERE / "spriteboard" / "sprites"
W, H = 64, 32  # a scene as it's picked
ABOVE = 96  # rows built over it, for a taller panel
WIDE = W + 64  # width built, for a wider panel
CELL = (WIDE, ABOVE + H)  # a background's window in SMW_ATLAS
PICK = (W, H)


def use_pick(w, h):
    """Build this set at its own size. A 64x32 pick still keeps 64 px more to the right and 96
    rows over it; a larger pick is the window itself."""
    global W, H, ABOVE, WIDE, CELL, PICK
    W, H = int(w), int(h)
    PICK = (W, H)
    ABOVE = 0 if H >= 128 else 128 - H
    WIDE = W if W >= 128 else W + (128 - W)
    CELL = (WIDE, ABOVE + H)


ACROSS = 8  # windows to a row
BAND = 240  # SMB1 maps stack bands this tall, each a room of its own
WATER = (32, 56, 236)  # SMB1 maps' underwater blue

GAMES = {
    "SMB1": {
        "tileset": "smb1/tilesets/tileset",
        "method": "cells",
        "sheet": [(0, 41, 140), (12, 69, 176)],
        "clear": (148, 148, 255),
    },
    "SMB3": {
        "tileset": "smb3/tilesets/stage-tiles",
        "method": "search",
        "sheet": [(153, 153, 153), (196, 196, 196)],  # the sheet's grays, around the tile columns
        "see_through": (224, 163, 216),
        "extra": "smb3/built/scene-tiles",
    },
}


def save(img, sheet, **kw):
    path = sheet_path(sheet)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, **kw)


LEVELS = LevelCatalog()


def piece_facts(level, x, row):
    """A scene's own settings (5th item of mario.json's [x, lo, hi, top, {...}]), else its area's,
    else its level's."""
    top = row[0] if row else level["top"]
    # (its area is the one at its foot, as the board has it)
    return LEVELS.facts(level, x, foot_top(top, H), row[1] if len(row) > 1 else {})


def rows_above(top, band=0):
    """Rows over a scene's "top", at most ABOVE: down to the top of its map or of its `band`."""
    return min(ABOVE, top - band)


def floor_on(a, x, top, lo, hi, nothing):
    """How a scene's floor goes on right of its 64 px (a: the map's colors; nothing: the sky's):
    [px that look like the floor he walks on, with nothing new standing on it; px till it ends
    (a drop), or None if it doesn't]."""
    floor, body = a[top + 25 : top + H], a[top + 9 : top + 25]
    walked = range(x + lo + 2, min(x + hi + 14, a.shape[1]))
    floors, bodies = {floor[:, c].tobytes() for c in walked}, {body[:, c].tobytes() for c in walked}
    empty = np.isin(floor, nothing)
    clear, gone = [], []
    for c in range(x + W, x + WIDE):
        if c >= a.shape[1]:
            clear.append(False)
            gone.append(True)
            continue
        gone.append(empty[:, c].sum() >= 5)
        free = body[:, c].tobytes() in bodies or np.isin(body[:, c], nothing).all()
        clear.append(not gone[-1] and free and floor[:, c].tobytes() in floors)
    # a pixel or two unlike is a seam or a blade of grass; half of 8 is something
    n = WIDE - W
    stop = next(
        (i for i in range(n) if clear[i : i + 8].count(False) * 2 >= len(clear[i : i + 8])), n
    )
    ends = next((i for i in range(n - 7) if all(gone[i : i + 8])), None)
    return [stop if ends is None else min(stop, ends), ends]


def water_from(m_img, level, row, top, above, gy0, sky):
    """The first map tile row over a scene to draw as it is: gy0, but over one on the sea's
    bottom (under water, no sky in its own 32 rows) the first under the surface. Rows over that
    are plain water."""
    says = {**level, **(row[1] if len(row) > 1 else {})}
    if (
        says.get("surface") is not None
        or says.get("waterfall")
        or (m_img[top : top + H] == sky).any()
    ):
        return gy0
    with_sky = [
        ty
        for ty in range(gy0, top - 15, 16)
        if (m_img[max(ty, top - above) : ty + 16] == sky).any()
    ]
    return max(with_sky) + 16 if with_sky else gy0


def erased(level, x, top):
    """A level's "erase" boxes, from the scene's top left corner."""
    return [
        [x0 - x, y0 - top, x1 - x, y1 - top]
        for x0, y0, x1, y1 in level.get("erase", [])
        if x0 < x + WIDE and x1 >= x and y0 < top + H and y1 >= top
    ]


def bg_span(level, facts, bg):
    """smw.window's span: the area's rect if it sets its own background, else the map's size."""
    area = facts["area"]
    if area and area.get("background"):
        _, y0, w, h = area["rect"]
        return smw.tall_span(bg, y0, w, h, area.get("bg_repeat"))
    have = LEVELS.sheets.get(level["sheet"]) or {}
    if not have.get("size"):
        return None
    return smw.tall_span(bg, 0, *have["size"], have.get("bg_repeat"))


def layer_window(arr, x, y, w, h, dx=0, dy=0):
    """A moving part's pixels (arr: its RGBA image, on its map's coordinates, drawn dx, dy over the
    map) at map x..x+w, y..y+h: transparent where the image doesn't reach."""
    out = np.zeros((h, w, 4), np.uint8)
    sx, sy = x - dx, y - dy
    x0, y0, x1, y1 = max(0, sx), max(0, sy), min(arr.shape[1], sx + w), min(arr.shape[0], sy + h)
    if x1 > x0 and y1 > y0:
        out[y0 - sy : y1 - sy, x0 - sx : x1 - sx] = arr[y0:y1, x0:x1]
    return out


def water_column(arr):
    """(RGBA pixels, y0) of a water overlay's repeating 16 px column. The image stores see-through
    water as a checkerboard; each 2x2, aligned as the image is, becomes one color at half alpha."""
    assert (arr[:, :-16] == arr[:, 16:]).all(), "the water doesn't repeat every 16 px"
    y0 = int(np.nonzero(arr[..., 3].any(axis=1))[0].min()) // 2 * 2
    col = arr[y0:, :16].copy()
    out = col.copy()
    for y in range(0, col.shape[0] - 1, 2):
        for x in range(0, 16, 2):
            blk = col[y : y + 2, x : x + 2]
            a = blk[..., 3] > 0
            if a.sum() == 2 and a[0, 0] == a[1, 1]:
                out[y : y + 2, x : x + 2, :3] = blk[a][:, :3].mean(axis=0).round().astype(np.uint8)
                out[y : y + 2, x : x + 2, 3] = 128
    return out, y0


def piece_moving(level, row):
    """(sheet ID, layer, dx, dy) of a scene's moving part; None if none or the board draws it
    (water:
    piece_water)."""
    part = LEVELS.moving_part(level["sheet"])
    off = (
        moving_offset(part, row[1] if len(row) > 1 else {}) if part and not is_water(part) else None
    )
    if off is None:
        return None
    return (
        part["sheet"],
        part.get("layer", "behind"),
        off if part.get("axis") == "x" else 0,
        off if part.get("axis") == "y" else 0,
    )


def piece_water(level, row):
    """(part, offset at the start, tide [upper, lower] or None) of a scene's water overlay, or
    None."""
    part = LEVELS.moving_part(level["sheet"])
    if not part or not is_water(part):
        return None
    opts = row[1] if len(row) > 1 else {}
    off = moving_offset(part, opts)
    if off is None:
        return None
    tide = tide_limits(part, opts)
    if tide:
        off = max(tide[0], min(tide[1], off))
    return part, off, tide


def piece_underwater(level, x, row):
    return piece_facts(level, x, row)["underwater"]


def rgb(img):
    return np.asarray(img.convert("RGB"), dtype=np.int64)


def codes(a):
    return (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]


def pack(c):
    return (c[0] << 16) | (c[1] << 8) | c[2]


def unpack(v):
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255]


def distance(a, b):
    return sum(abs(x - y) for x, y in zip(unpack(a), unpack(b), strict=False))


class Cells:
    def __init__(self, ts, game):
        bg = np.zeros(ts.shape[:2], dtype=bool)
        for color in game["sheet"]:
            bg |= np.all(ts == color, axis=2)
        bg = np.pad(bg, 1, constant_values=True)
        h, w = bg.shape
        self.cands = []
        for y in range(1, h - 16):
            for x in range(1, w - 16):
                if (
                    bg[y - 1, x : x + 16].all()
                    and bg[y : y + 16, x - 1].all()
                    and not bg[y : y + 16, x : x + 16].any()
                ):
                    self.cands.append(((x - 1, y - 1), codes(ts[y - 1 : y + 15, x - 1 : x + 15])))
        self.clear = pack(game["clear"])

    def find(self, m, bg):
        hits = []
        for xy, cc in self.cands:
            mapping, ok = {}, True
            for col in np.unique(cc):
                vals = np.unique(m[cc == col])
                if len(vals) != 1 or (col == self.clear and vals[0] != bg):
                    ok = False
                    break
                mapping[int(col)] = int(vals[0])
            if ok:
                hits.append((xy, mapping))
        if not hits and (m == bg).mean() < 0.75:
            near = self.nearest(m, bg)
            if near:
                print(
                    f"    (a map tile off by {near[2]} px from the nearest cell; using it)",
                    file=sys.stderr,
                )
                hits = [near[:2]]
        return hits

    def nearest(self, m, bg, limit=16):
        """For a tile with no exact match (a map glitch): the cell it differs from in the fewest
        pixels, if at most `limit`."""
        best = None
        for xy, cc in self.cands:
            errors, mapping = 0, {}
            for col in np.unique(cc):
                vals = m[cc == col]
                if col == self.clear:
                    errors += int((vals != bg).sum())
                    mapping[int(col)] = int(bg)
                else:
                    uniq, counts = np.unique(vals, return_counts=True)
                    errors += int(len(vals) - counts.max())
                    mapping[int(col)] = int(uniq[counts.argmax()])
            if best is None or errors < best[2]:
                best = (xy, mapping, errors)
        return best if best and best[2] <= limit else None


class Search:
    def __init__(self, ts, game):
        self.T = codes(ts)
        self.Hs, self.Ws = self.T.shape
        self.pink = pack(game["see_through"])
        th, tv = self._edges(self.T)
        # an edge touching pink says nothing: the backdrop may not match the tile there
        pink = self.T == self.pink
        th[pink[:, :-1] | pink[:, 1:]] = 0
        tv[pink[:-1] | pink[1:]] = 0
        self.FH = np.fft.rfft2(th, s=self.T.shape)
        self.FV = np.fft.rfft2(tv, s=self.T.shape)
        sheet = np.zeros(self.T.shape, dtype=bool)
        for color in game["sheet"]:
            sheet |= self.T == pack(color)

        # per window (top-left y, x): the edges that must match, and whether it's usable (off
        # the sheet's grays, not all pink)
        def win(a, h, w):
            return self._windows(self._sums(a), h, w)

        self.need = win(th != 0, 16, 15) + win(tv != 0, 15, 16)
        self.usable = (win(sheet, 16, 16) == 0) & (win(~pink & ~sheet, 16, 16) > 0)

    @staticmethod
    def _sums(a):
        return np.cumsum(np.cumsum(np.pad(a, ((1, 0), (1, 0))), 0), 1)

    def _windows(self, s, h, w):
        """Every (Hs-15) x (Ws-15) window's count (top-left y, x) of an h x w box."""
        n, m = self.Hs - 15, self.Ws - 15
        return s[h : h + n, w : w + m] - s[0:n, w : w + m] - s[h : h + n, 0:m] + s[0:n, 0:m]

    @staticmethod
    def _edges(a):
        return (
            np.where(a[:, :-1] == a[:, 1:], 1.0, -1.0),
            np.where(a[:-1, :] == a[1:, :], 1.0, -1.0),
        )

    def find(self, m, bg):
        H, W_ = self.Hs, self.Ws
        th, tv = self._edges(m)
        kh = np.zeros((H, W_))
        kh[:16, :15] = th[::-1, ::-1]
        kv = np.zeros((H, W_))
        kv[:15, :16] = tv[::-1, ::-1]
        ch = np.fft.irfft2(self.FH * np.fft.rfft2(kh), s=(H, W_))
        cv = np.fft.irfft2(self.FV * np.fft.rfft2(kv), s=(H, W_))
        # a window with top-left (y, x) ends at (y+15, x+14) across and (y+14, x+15) down
        total = (
            ch[15:H, 14 : W_ - 1][: H - 15, : W_ - 15] + cv[14 : H - 1, 15:W_][: H - 15, : W_ - 15]
        )
        hits = []
        # every edge that must match does, on a usable window
        for y, x in zip(*np.nonzero((total > self.need - 0.5) & self.usable), strict=False):
            y, x = int(y), int(x)
            w = self.T[y : y + 16, x : x + 16]
            see = w == self.pink
            under = set(m[see].tolist())
            if len(under) > 1:
                continue
            pairs = set(zip(w[~see].tolist(), m[~see].tolist(), strict=False))
            if not (len({a for a, _ in pairs}) == len(pairs) == len({b for _, b in pairs})):
                continue
            if under:
                backdrop = under.pop()
                # any backdrop but the scene's may not be a tile color; it's drawn as one of its own
                if backdrop != bg and backdrop in {b for _, b in pairs}:
                    continue
                pairs.add((self.pink, backdrop))
            hits.append(((x, y), dict(pairs)))
        return hits


SMW_ATLAS = "smw/built/scenes"
SMW_EXTRA = "smw/built/scene-tiles"  # stage tiles on none of SMW_SHEETS
# the water overlays' columns, side by side (see water_column)
SMW_WATER = "smw/built/scene-water"
_MISC = "smw/misc/"
# Where stage tiles are looked for: every tileset sheet (in file order, so a tile on two comes
# from the same one), then the loose foreground tiles, pipes and objects.
SMW_SHEETS = sorted(sheet_ids("smw/tilesets/"), key=lambda s: str(sheet_map()[s])) + [
    _MISC + n
    for n in (
        "foreground-tiles-static",
        "foreground-tiles-animated",
        "pipes",
        "objects-static",
        "objects-animated",
        "ball-bar-stretch-blocks",
        "lava-flow",
    )
]
# Sheets whose see-through isn't magenta: the pipes sheet's is the dark red round its pipes
SMW_SEE_THROUGH = {_MISC + "pipes": [(128, 16, 8)]}
_WEIGHTS = np.random.default_rng(1).integers(1, 2**63, size=(16, 16), dtype=np.uint64) | np.uint64(
    1
)


def smw_codes(img, see_through=()):
    """An SMW sheet or stage as packed colors, -1 where it's see-through: its clear pixels, the
    sheets' magenta (they use a few shades of it), or any of `see_through` (the sheet's own,
    SMW_SEE_THROUGH)."""
    a = np.asarray(img.convert("RGBA")).astype(np.int64)
    c = codes(a)
    clear = (a[..., 3] == 0) | ((a[..., 0] >= 248) & (a[..., 1] == 0) & (a[..., 2] >= 248))
    for color in see_through:
        clear |= c == pack(color)
    c[clear] = -1
    return c


def tile_hash(t):
    return int((t.astype(np.uint64) * _WEIGHTS).sum(dtype=np.uint64))


# Colors a sheet uses both as see-through round its tiles and in them, so only near() takes
# them for see-through
SMW_LOOSE = {"smw/tilesets/switch-palace-bonus-game-tileset": [(255, 128, 255)]}
# how far (|dr|+|dg|+|db|) a sheet color may be from the stage's, for a tile with no exact match
SMW_NEAR = 96
SMW_ODD = 2


class SMWTiles:
    """Every 16x16 spot on SMW_SHEETS, by a hash of its pixels, for exact lookups; and, for a tile
    on none of them, the spots that are it in slightly other colors (near)."""

    def __init__(self):
        self.sheets, self.rgb, self.loose, self.real = [], {}, {}, {}
        # (a sheet that isn't here: its tiles are cut from the maps)
        for name in filter(find_sheet, SMW_SHEETS):
            img = open_sheet(name)
            c = smw_codes(img, SMW_SEE_THROUGH.get(name, ()))
            raw = np.asarray(img.convert("RGB")).astype(np.int64)
            H_, W_ = c.shape
            u, h = c.astype(np.uint64), np.zeros((H_ - 15, W_ - 15), np.uint64)
            for i, j in np.ndindex(16, 16):
                h += u[i : i + H_ - 15, j : j + W_ - 15] * _WEIGHTS[i, j]
            h = h.ravel()
            order = np.argsort(h, kind="stable")
            self.sheets.append((name, c, codes(raw), W_ - 15, h[order], order))
            self.rgb[name] = raw
            colors, counts = np.unique(codes(raw), return_counts=True)
            loose = [int(colors[counts.argmax()])] + [pack(v) for v in SMW_LOOSE.get(name, ())]
            self.loose[name] = (c == -1) | np.isin(codes(raw), loose)
            sums = np.cumsum(np.cumsum(np.pad(~self.loose[name], ((1, 0), (1, 0))), 0), 1)
            self.real[name] = sums[16:, 16:] - sums[:-16, 16:] - sums[16:, :-16] + sums[:-16, :-16]

    def find(self, t):
        """{sheet: [x, y, see-through colors there, {}, []]} for the spots that are this tile (-1:
        see-through)."""
        key, hits = np.uint64(tile_hash(t)), {}
        for name, c, raw, w, hs, order in self.sheets:
            i = int(np.searchsorted(hs, key))
            while i < len(hs) and hs[i] == key:
                y, x = divmod(int(order[i]), w)
                if (c[y : y + 16, x : x + 16] == t).all():
                    clear = sorted(set(raw[y : y + 16, x : x + 16][t == -1].tolist()))
                    hits[name] = [x, y, clear, {}, []]
                    break
                i += 1
        return hits

    def near(self, t):
        """{sheet: [x, y, see-through colors, {sheet color: stage color}, odd pixels]} for spots
        that are this tile once some colors are swapped: each of the spot's colors stands for
        one of the tile's, at most SMW_NEAR off (an emulator's shade), but for up to SMW_ODD odd
        pixels ([x, y, [r, g, b, a]], set as on the stage: a used block's highlight one pixel
        longer). What's nothing on the sheet (see-through, plain background, SMW_LOOSE) may
        stand for the tile's see-through or for one color, its backdrop (a Bonus Game ?-block
        sits 3 px down the stage's grid, over the stage's tan), at most half the tile. The best
        spot on each sheet: fewest odd pixels, then fewest colors swapped, then nearest."""
        want = np.stack([(t >> 16) & 255, (t >> 8) & 255, t & 255], -1)
        opaque = int((t != -1).sum())
        flat = t.ravel()
        # the tile's opaque pixels first: they rule out the most spots
        pixels = sorted(np.ndindex(16, 16), key=lambda p: t[p] == -1)
        hits = {}
        for name, _c, raw, _w, *_ in self.sheets:
            rgb, loose = self.rgb[name], self.loose[name]
            # only spots with real pixels for at least half the tile (the backdrop is the rest)
            cy, cx = np.nonzero(self.real[name] * 2 >= opaque)
            odd = np.zeros(len(cy), int)
            for i, j in pixels:
                keep = loose[cy + i, cx + j]
                if t[i, j] != -1:
                    keep = keep | (np.abs(rgb[cy + i, cx + j] - want[i, j]).sum(-1) <= SMW_NEAR)
                odd += ~keep
                ok = odd <= SMW_ODD
                cy, cx, odd = cy[ok], cx[ok], odd[ok]
                if not len(cy):
                    break
            best = None
            for y, x in zip(cy.tolist(), cx.tolist(), strict=False):
                src, free = (
                    raw[y : y + 16, x : x + 16].ravel(),
                    loose[y : y + 16, x : x + 16].ravel(),
                )
                if free.all():
                    continue  # nothing of the tile's own
                # what each of the spot's colors stands for: most of its pixels on the stage
                mapping = {}
                for a in set(src.tolist()):
                    vals, counts = np.unique(flat[src == a], return_counts=True)
                    mapping[a] = int(vals[counts.argmax()])
                nothing = set(src[free].tolist())
                if any(b == -1 and a not in nothing for a, b in mapping.items()):
                    continue
                if any(
                    b != -1 and a not in nothing and distance(a, b) > SMW_NEAR
                    for a, b in mapping.items()
                ):
                    continue
                backdrop = {
                    b
                    for a, b in mapping.items()
                    if b != -1 and a in nothing and distance(a, b) > SMW_NEAR
                }
                if len(backdrop) > 1 or (
                    backdrop and 2 * int((t == next(iter(backdrop))).sum()) > opaque
                ):
                    continue
                drawn = np.array([mapping[a] for a in src.tolist()])
                fix = [
                    [
                        int(n % 16),
                        int(n // 16),
                        [0, 0, 0, 0] if flat[n] == -1 else [*unpack(int(flat[n])), 255],
                    ]
                    for n in np.nonzero(drawn != flat)[0]
                ]
                if len(fix) > SMW_ODD:
                    continue
                swap = {a: b for a, b in mapping.items() if b != -1 and a != b}
                cost = (len(fix), len(swap), sum(distance(a, b) for a, b in swap.items()))
                if best is None or cost < best[0]:
                    best = (
                        cost,
                        [x, y, sorted(a for a, b in mapping.items() if b == -1), swap, fix],
                    )
            if best:
                hits[name] = best[1]
        return hits

    def quarters(self, t):
        """For a tile on no sheet whole: [[dx, dy, {sheet: [x, y, see-through colors]}], ...], a
        spot for each 8x8 quarter that isn't clear (the midway goal's post, from the animated
        sheet's 8x8 pieces); None if any quarter is on no sheet."""
        out = []
        for dy, dx in ((0, 0), (0, 8), (8, 0), (8, 8)):
            q = t[dy : dy + 8, dx : dx + 8]
            if (q == -1).all():
                continue
            hits = {}
            for name, c, raw, *_ in self.sheets:
                cy, cx = np.nonzero(np.ones((c.shape[0] - 7, c.shape[1] - 7), bool))
                for i, j in sorted(np.ndindex(8, 8), key=lambda p: q[p] == -1):
                    keep = c[cy + i, cx + j] == q[i, j]
                    cy, cx = cy[keep], cx[keep]
                    if not len(cy):
                        break
                if len(cy):
                    y, x = int(cy[0]), int(cx[0])
                    hits[name] = [x, y, sorted(set(raw[y : y + 8, x : x + 8][q == -1].tolist()))]
            if not hits:
                return None
            out.append([dx, dy, hits])
        return out


def spot_of(n):
    return [n % ACROSS * WIDE, n // ACROSS * (ABOVE + H)]


def build_smw(theme):
    """SMW scenes: each one's stage window as a grid of sheet tiles (SMWTiles; the rest cut into
    SMW_EXTRA), and its background window(s) in SMW_ATLAS (a CELL each: the scene's own 64x32 at its
    bottom left, and what's right of it and over it)."""
    bgs, cells, scenes, sheets, found = smw.backgrounds(), [], [], {}, {}
    tiles = np.asarray(open_sheet(smw.TILES).convert("RGB"))
    lookup, looked, extra = SMWTiles(), {}, {}
    n_tiles = n_sheet = n_swapped = n_fill = n_quarters = 0

    def sheet(name):
        if name not in sheets:
            sheets[name] = smw.stage_image(name, open_sheet(name)).convert("RGBA")
        return sheets[name]

    layers = {}

    def layer(name):
        if name not in layers:
            layers[name] = np.asarray(sheet(name))
        return layers[name]

    waters = {}

    def water(part):
        if part["sheet"] not in waters:
            col, y0 = water_column(np.asarray(sheet(part["sheet"])))
            waters[part["sheet"]] = ([16 * len(waters), col.shape[0], y0], col)
        return waters[part["sheet"]][0]

    def bg_window(bg, frame, bx, by, fill, behind=None):
        _x, _y, w, h = frame
        panel = smw.panel(sheet(bg["sheet"]), bg, frame)
        out = Image.new("RGBA", CELL)
        for oy in range(-((by - ABOVE) % h), ABOVE + H, h):
            for ox in range(-bx, WIDE, w):
                out.paste(panel, (ox, oy))
        a = np.array(out)
        a[np.all(a[..., :3] == smw.PLACEHOLDER, axis=2)] = (*fill, 255)
        if behind is not None:
            shown = behind[..., 3] > 0
            a[shown] = behind[shown]
        return Image.fromarray(a)

    def band_of(bg, top):
        x, y, w, h = bgs[bg]["frames"][0]
        panel = sheet(bgs[bg]["sheet"]).crop((x, y, x + w, y + h))
        band = Image.new("RGBA", (w, ABOVE + H))
        for oy in range(-((top - ABOVE) % h), ABOVE + H, h):
            band.paste(panel, (0, oy))
        a = np.array(band)
        a[np.all(a[..., :3] == smw.PLACEHOLDER, axis=2)] = 0
        return Image.fromarray(a) if a[ABOVE:, :, 3].any() else None

    for level in theme["levels"]:
        if level.get("game") != "SMW":
            continue
        use_pick(*(level.get("_pick") or (64, 32)))
        stage = sheet(level["sheet"])
        st = smw_codes(stage)
        st = np.pad(st, ((0, 16), (0, 16)), constant_values=-1)
        st_rgba = np.pad(np.asarray(stage), ((0, 16), (0, 16), (0, 0)))
        # the level's stage tiles on the stage's 16 px grid; a tile on several sheets comes
        # from the sheet most of them are on
        grids, votes = [], {}
        for x, _lo, _hi, *row in level["pieces"]:
            top = row[0] if row else level["top"]
            gx0, gy0 = x // 16 * 16, (top - rows_above(top)) // 16 * 16
            grid = []
            for ty in range(gy0, top + H, 16):
                line = []
                for tx in range(gx0, min(x + WIDE, st.shape[1] - 16), 16):
                    t = st[ty : ty + 16, tx : tx + 16]
                    if (t == -1).all():
                        line.append(None)
                        continue
                    k = t.tobytes()
                    if k not in looked:
                        # whole on a sheet; else one flat color (the Bonus Game's tan sky);
                        # else in slightly other colors; else in quarters
                        hits = lookup.find(t)
                        if hits:
                            looked[k] = ("sheet", hits)
                        elif (t == t[0, 0]).all():
                            looked[k] = ("fill", unpack(int(t[0, 0])))
                        else:
                            hits = lookup.near(t)
                            looked[k] = (
                                ("sheet", hits) if hits else ("quarters", lookup.quarters(t))
                            )
                    if (
                        looked[k][0] == "sheet" and ty + 16 > top and tx < x + W
                    ):  # what's round it has no say
                        for name in looked[k][1]:
                            votes[name] = votes.get(name, 0) + 1
                    line.append((k, tx, ty))
                grid.append(line)
            grids.append((gx0, gy0, grid))
        rank = {name: (-votes.get(name, 0), i) for i, name in enumerate(SMW_SHEETS)}

        def spot(hits, rank=rank):
            name = min(hits, key=rank.get)
            x, y, clear, *more = hits[name]
            out = {"sheet": name, "clear": " ".join("{},{},{}".format(*unpack(c)) for c in clear)}
            if more and more[0]:
                out["swap"] = {
                    "{},{},{}".format(*unpack(a)): unpack(b) for a, b in sorted(more[0].items())
                }
            if more and more[1]:
                out["fix"] = more[1]
            return [x, y, out]

        def cell(item, st_rgba=st_rgba):
            nonlocal n_tiles, n_sheet, n_swapped, n_fill, n_quarters
            if item is None:
                return None
            k, tx, ty = item
            n_tiles += 1
            kind, found_ = looked[k]
            if kind == "sheet" and found_:
                n_sheet += 1
                out = spot(found_)
                n_swapped += "swap" in out[2] or "fix" in out[2]
                return out
            if kind == "fill":
                n_fill += 1
                return {"fill": found_}
            if kind == "quarters" and found_:
                n_sheet += 1
                n_quarters += 1
                return {"parts": [[dx, dy, *spot(hits)] for dx, dy, hits in found_]}
            if k not in extra:
                extra[k] = (len(extra), st_rgba[ty : ty + 16, tx : tx + 16])
            return [16 * extra[k][0], 0, {"sheet": SMW_EXTRA}]

        for (x, lo, hi, *row), (gx0, gy0, grid) in zip(level["pieces"], grids, strict=False):
            top = row[0] if row else level["top"]
            if level["sheet"] not in found:
                found[level["sheet"]] = smw.find_tiles(np.asarray(stage), tiles)
            anims = [
                [ax - x, ay - top, name]
                for ax, ay, name in found[level["sheet"]]
                if ax - x < WIDE
                and ay - top < H
                and ax - x + smw.TILE_ANIMS[name][0][2] > 0
                and ay - top + smw.TILE_ANIMS[name][0][3] > -rows_above(top)
            ]
            facts = piece_facts(level, x, row)
            bg = bgs[facts["background"] or "S00"]
            span = bg_span(level, facts, bg)
            bx, by = smw.window(
                {"sheet": level["sheet"], "bg_shift": facts["bg_shift"] or [0, 0]}, x, top, bg, span
            )
            moving = piece_moving(level, row)
            behind = front = None
            if moving:
                if moving[1] == "behind":
                    behind = layer_window(
                        layer(moving[0]), x, top - ABOVE, *CELL, moving[2], moving[3]
                    )
                else:
                    front = (layer(moving[0]), moving[2], moving[3])
            refs = []
            for im in [bg_window(bg, f, bx, by, tuple(facts["sky"]), behind) for f in bg["frames"]]:
                refs.append(spot_of(len(cells)))
                cells.append(im)

            # a tile on the scene's "tileset" (the sheet most of its own tiles are on, not those
            # over it) doesn't name it
            def put(item, front=front, cell=cell, st_rgba=st_rgba):
                if item is None or front is None:
                    return cell(item)
                _, tx, ty = item
                over = layer_window(front[0], tx, ty, 16, 16, front[1], front[2])
                if not over[..., 3].any():
                    return cell(item)
                tile = st_rgba[ty : ty + 16, tx : tx + 16].copy()
                tile[over[..., 3] > 0] = over[over[..., 3] > 0]
                key = tile.tobytes()
                if key not in extra:
                    extra[key] = (len(extra), tile)
                return [16 * extra[key][0], 0, {"sheet": SMW_EXTRA}]

            grid = [[put(item) for item in line] for line in grid]
            own = [line[: -((gx0 - x - W) // 16)] for line in grid[(top - gy0) // 16 :]]
            used = [c[2]["sheet"] for line in own for c in line if isinstance(c, list)]
            main = max(SMW_SHEETS, key=used.count)
            for c in (
                c for line in grid for c in line if isinstance(c, list) and c[2]["sheet"] == main
            ):
                del c[2]["sheet"]
                if not c[2]:
                    c.pop()
            wet = piece_water(level, row)
            scenes.append(
                {
                    "level": level["name"],
                    "image": SMW_ATLAS,
                    "x": x,
                    "top": top,
                    "above": rows_above(top),
                    "cell": list(CELL),
                    "floor": floor_on(st, x, top, lo, hi, [-1]),
                    "tileset": main,
                    "dx": x - gx0,
                    "dy": top - gy0,
                    "grid": grid,
                    "bg": refs,
                    "fps": bg["fps"],
                    "bg_at": [bx, by],
                    "background": "black",
                    "underwater": bool(facts["underwater"]),
                    "pick": list(PICK),
                }
            )
            if wet:
                part, off, tide = wet
                ax, rows, y0 = water(part)
                scenes[-1]["water"] = {
                    "image": SMW_WATER,
                    "x": ax,
                    "rows": rows,
                    "y0": y0,
                    "offset": off,
                    "drift": part["drift"],
                    **({"tide": tide} if tide else {}),
                }
            front = smw.front_layer(level["sheet"])
            if smw.see_through(level["sheet"]):
                scenes[-1]["see_through"] = True
            if front:
                band = band_of(front["id"], top)
                if band is not None:
                    refs = []
                    for c in range(0, band.width, WIDE):
                        refs.append(spot_of(len(cells)))
                        cells.append(band.crop((c, 0, c + WIDE, ABOVE + H)))
                    scenes[-1].update(drift=refs, drift_speed=-smw.FISH_DRIFT)
                    if front["adds"]:
                        scenes[-1]["drift_adds"] = True
            if anims:
                scenes[-1].update(anims=anims, fg_fps=smw.TILE_FPS)
    if cells:
        rows = (len(cells) + ACROSS - 1) // ACROSS
        atlas = Image.new("RGBA", (ACROSS * WIDE, rows * (ABOVE + H)))
        for i, im in enumerate(cells):
            atlas.paste(im, tuple(spot_of(i)))
        save(atlas, SMW_ATLAS, optimize=True)
        if waters:
            out = Image.new("RGBA", (16 * len(waters), max(c.shape[0] for _, c in waters.values())))
            for at, col in waters.values():
                out.paste(Image.fromarray(col), (at[0], 0))
            save(out, SMW_WATER, optimize=True)
        else:
            sheet_path(SMW_WATER).unlink(missing_ok=True)
        if extra:
            out = Image.new("RGBA", (16 * len(extra), 16))
            for i, a in extra.values():
                out.paste(Image.fromarray(a), (16 * i, 0))
            save(out, SMW_EXTRA, optimize=True)
        else:
            sheet_path(SMW_EXTRA).unlink(missing_ok=True)
        whole = sum(
            all(
                not isinstance(c, list)
                or (c[2] if len(c) > 2 else {}).get("sheet", sc["tileset"]) != SMW_EXTRA
                for line in sc["grid"]
                for c in line
            )
            for sc in scenes
        )
        print(
            f"SMW: {len(scenes)} scenes; {n_sheet} of {n_tiles} stage tiles from the tileset sheets "
            f"({n_swapped} with colors swapped or pixels set, {n_quarters} in 8x8 quarters), "
            f"{n_fill} plain color, "
            f"{len(extra)} distinct tiles cut from the stages into {SMW_EXTRA}; "
            f"{whole} scenes all from sheets; backgrounds in {SMW_ATLAS}; "
            f"{len(waters)} water overlays in {SMW_WATER}"
        )
    return scenes


FINDERS = {}


def _look(key):
    game_name, raw, bg = key
    return FINDERS[game_name].find(np.frombuffer(raw, dtype=np.int64).reshape(16, 16), bg)


def look_for(cache, finders):
    """Fill in where on its tileset each of `cache`'s tiles is, on every core but two."""
    FINDERS.update(finders)
    with get_context("fork").Pool(max(1, (os.cpu_count() or 1) - 2)) as pool:
        for key, hits in zip(cache, pool.map(_look, cache, chunksize=8), strict=True):
            cache[key] = hits


def lacks(level):
    game = level.get("game", "SMB1")
    if game == "SMW":
        part = LEVELS.moving_part(level["sheet"])
        need = [smw.TILES, smw.STILL, smw.ANIMATED, *([part["sheet"]] if part else [])]
    else:
        need = [GAMES[game]["tileset"]]
    return [s for s in [*need, level["sheet"]] if not find_sheet(s)]


def kept(old, levels, building):
    """The scenes built before (old) of the levels that can't be built now. If their game is being
    built, the sheets made here are made again without their tiles: a scene that shows one in its
    own 64x32 goes, and one that has it only over or right of that loses the tile."""
    games = {lv["name"]: lv.get("game", "SMB1") for lv in levels}
    redone = {games[name] for name in building}
    still = []
    for s in old:
        if s["level"] not in games or s["level"] in building:
            continue
        if games[s["level"]] in redone:
            s = without_built(s)
        if s:
            still.append(s)
    return still


def without_built(scene):
    """The scene with no tile from a sheet made here, or None if the window it's picked by shows one."""
    dx, dy = scene.get("dx", 0), scene.get("dy", 0)
    pick_w = (scene.get("pick") or (64, 32))[0]
    grid = [list(row) for row in scene["grid"]]
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell and any(f'"{b}"' in json.dumps(cell) for b in BUILT):
                if c * 16 < dx + pick_w and (r + 1) * 16 > dy:
                    return None
                row[c] = None
    scene = {**scene, "grid": grid}
    return None if any(f'"{b}"' in json.dumps(scene) for b in BUILT) else scene


def main():
    use_config()
    theme = json.loads((SPRITES / "mario.json").read_text())
    from spriteboard.mario.scene_sets import all_levels

    levels = all_levels(theme)
    here = [lv for lv in levels if not lacks(lv)]
    theme["levels"] = [lv for lv in here if not LEVELS.redrawn(lv)]
    building = {lv["name"] for lv in theme["levels"]}
    if not building:
        sys.exit(
            f"no level has its map and its game's tilesets in {sprites_dir()}: nothing to build "
            "(tools/sheets.py status says what's missing)"
        )
    out_file = SPRITES / "scenes.json"
    old = json.loads(out_file.read_text())["scenes"] if out_file.exists() else []
    still = kept(old, levels, building)
    redrawn = [lv["name"] for lv in here if lv["name"] not in building]
    if redrawn:
        print(
            f"{len(redrawn)} levels left as they were, as their maps here are other drawings than "
            f"the ones their scenes are from: {', '.join(redrawn)}"
        )
    if len(here) < len(levels):
        missing_sheets = sorted({s for lv in levels for s in lacks(lv)})
        print(
            f"{len(levels) - len(here)} levels not built, for want of {len(missing_sheets)} sheets "
            f"({', '.join(missing_sheets[:4])}{', ...' if len(missing_sheets) > 4 else ''}); "
            f"{len(still)} of their scenes kept as they were"
        )
    finders = {}
    tiles, cache, missing = [], {}, 0
    seen = []  # every scene's every tile: (key, whether it's in its own 64x32, where it is)
    picked = {}  # tiles in some scene's own 32 rows (a dict, for order)
    missing_above = {}

    for level in theme["levels"]:
        game_name = level.get("game", "SMB1")
        use_pick(*(level.get("_pick") or (64, 32)))
        if game_name == "SMW":
            continue
        game = GAMES[game_name]
        if game_name not in finders:
            ts = rgb(open_sheet(game["tileset"]))
            finders[game_name] = (Cells if game["method"] == "cells" else Search)(ts, game)
            print(f"{game_name}: tileset loaded")
        picture = open_sheet(level["sheet"]).convert("RGB")
        whole = rgb(picture)
        wide = whole.shape[1]
        filler = (whole == FILLER).all(axis=2) if game_name == "SMB3" else None
        plain_map = whole

        # "erase": map boxes [x0, y0, x1, y1] (inclusive) whose black outline pixels become sky,
        # for things a 32-row window would cut off (palm trunks without fronds read as black
        # poles). The scene is told from what's left, but its tiles are whole: the board erases
        # the boxes where it doesn't show the rows over them.
        def under(sky, plain_map=plain_map, filler=filler, wide=wide, level=level):
            """(the map with this sky where there's no room, that with the boxes erased)"""
            whole = plain_map.copy()
            if filler is not None:
                whole[filler] = sky
            whole = np.pad(whole, ((0, 0), (0, 16), (0, 0)))
            whole[:, wide:] = sky
            m_img = whole.copy()
            for x0, y0, x1, y1 in level.get("erase", []):
                box = m_img[y0 : y1 + 1, x0 : x1 + 1]
                box[box.sum(axis=2) == 0] = sky
            return whole, m_img

        drawn = {}  # by sky: the map's own, or an area's
        for x, lo, hi, *row in level["pieces"]:
            color = tuple(piece_facts(level, x, row)["sky"])
            if color not in drawn:
                drawn[color] = under(color)
            (whole, m_img), sky = drawn[color], pack(color)
            top = row[0] if row else level["top"]
            band = top // BAND * BAND if game_name == "SMB1" else 0
            above = rows_above(top, band)
            if game_name == "SMB3":
                above = maps.rows_above(picture, x, top, above)
            window = codes(m_img[top : top + H, x : x + W])
            # The background: sky if any shows; black if that's what fills the scene
            # (underground, castle, night); otherwise covered up (a big hill). Black wins over
            # a sprinkling of sky-colored pixels (SMB3 1-5's cave), and an "underwater" scene
            # is drawn whole (its water is opaque, not sky).
            values, counts = np.unique(window, return_counts=True)
            n_sky, n_black = int((window == sky).sum()), int((window == 0).sum())
            mostly_black = values[counts.argmax()] == 0 and n_sky * 4 < n_black
            bg = sky if (n_sky or values[counts.argmax()] != 0) and not mostly_black else 0
            wet = piece_underwater(level, x, row)
            if wet:
                bg = 0
            gx0, gy0 = x // 16 * 16, band + (top - above - band) // 16 * 16
            first = (
                water_from(codes(m_img[:, x : x + W]), level, row, top, above, gy0, sky)
                if wet
                else gy0
            )
            grid = []
            for over, ty in ((ty < first, max(ty, first)) for ty in range(gy0, top + H, 16)):
                line = []
                across = range(gx0, min(x + WIDE, wide), 16)
                row_of = [codes(whole[ty : ty + 16, tx : tx + 16]) for tx in across]
                if over:
                    plain = [mt for mt in row_of if (mt == mt[0, 0]).all()]
                    row_of = [plain[0] if plain else mt for mt in row_of]
                for tx, mt in zip(across, row_of, strict=True):
                    # a tile the erasing changes has no say, like what's round the scene
                    own = (
                        not over
                        and ty + 16 > top
                        and tx < x + W
                        and (mt == codes(m_img[ty : ty + 16, tx : tx + 16])).all()
                    )
                    if (mt == bg).all():
                        line.append(None)
                        continue
                    key = (game_name, mt.tobytes(), bg)
                    cache[key] = None
                    if own:
                        picked[key] = True
                    seen.append((key, own, level["name"], x, tx, ty))
                    line.append(key)
                grid.append(line)
            underwater = (
                wet
                if wet is not None
                else (sky != pack(WATER) and bool((window == pack(WATER)).sum() > W * H // 4))
            )
            floor = floor_on(
                codes(m_img[:, :wide]), x, top, lo, hi, [sky] if bg == sky else [sky, 0]
            )
            tiles.append(
                (
                    (
                        game_name,
                        level["name"],
                        x,
                        top,
                        above,
                        x - gx0,
                        top - gy0,
                        bg,
                        underwater,
                        floor,
                        PICK,
                    ),
                    erased(level, x, top),
                    grid,
                )
            )

    look_for(cache, finders)
    said = set()
    for key, own, name, x, tx, ty in seen:
        if cache[key]:
            continue
        if not own:
            missing_above.setdefault(key, f"{name} x={x} ({tx},{ty})")
        elif "extra" not in GAMES[key[0]]:
            missing += 1
            if key not in said:
                said.add(key)
                print(
                    f"  {name} x={x}: map tile ({tx},{ty}) left empty "
                    f"(not on the tileset; likely a label drawn on the map)",
                    file=sys.stderr,
                )

    # Each game's palette: which tileset color each map color is, voted on by the closest
    # matches (trusted only where the two colors are alike).
    def learn(keys):
        votes = {}
        for key in keys:
            game_name, _, bg = key
            if not cache[key]:
                continue
            best = min(
                cache[key], key=lambda h: sum(distance(c, v) for c, v in h[1].items() if v != bg)
            )
            for c, v in best[1].items():
                if v != bg and distance(c, v) < 120:
                    votes.setdefault(game_name, {}).setdefault(v, {}).setdefault(c, 0)
                    votes[game_name][v][c] += 1
        return {g: {v: max(cs, key=cs.get) for v, cs in vs.items()} for g, vs in votes.items()}

    learned = learn(picked)
    # what's only over a scene says only what colors seen nowhere else are, and only to itself
    more = learn(k for k in cache if k not in picked)
    learned_above = {g: {**more.get(g, {}), **learned.get(g, {})} for g in {*more, *learned}}

    # Tiles the sheet couldn't give: redrawn from the map in the sheet's colors.
    extras = {}
    for key in [*picked, *(k for k in cache if k not in picked)]:  # the scenes' own first
        game_name, raw, bg = key
        if cache[key] or "extra" not in GAMES[game_name]:
            continue
        known = (learned if key in picked else learned_above).get(game_name, {})
        m = np.frombuffer(raw, dtype=np.int64).reshape(16, 16)
        pixels = [
            (0, 0, 0, 0) if v == bg else (*unpack(known.get(int(v), int(v))), 255)
            for v in m.ravel()
        ]
        extras.setdefault(game_name, []).append((key, pixels))
    extra_at = {}
    for game_name, items in extras.items():
        sheet = Image.new("RGBA", (16 * len(items), 16))
        for i, (key, pixels) in enumerate(items):
            tile = Image.new("RGBA", (16, 16))
            tile.putdata(pixels)
            sheet.paste(tile, (16 * i, 0))
            extra_at[key] = [16 * i, 0, {"sheet": GAMES[game_name]["extra"]}]
        save(sheet, GAMES[game_name]["extra"])
        print(
            f"{game_name}: {len(items)} tiles redrawn from the map into {GAMES[game_name]['extra']}"
        )

    def cell(key):
        """The spot needing the fewest colors changed (the right palette, if the sheet has it): [x,
        y], plus {"swap": {...}, "clear": "r,g,b r,g,b..."} if needed."""
        game_name, _, bg = key
        if key in extra_at:
            return extra_at[key]
        known = (learned if key in picked else learned_above).get(game_name, {})

        def changes(h):
            return {
                c: known[v] for c, v in h[1].items() if v != bg and v in known and known[v] != c
            }

        def cost(h):
            return sum(distance(c, v) for c, v in h[1].items() if v != bg)

        (x, y), mapping = min(cache[key], key=lambda h: (len(changes(h)), cost(h)))
        extra = {}
        swap = changes(((x, y), mapping))
        if swap:
            extra["swap"] = {"{},{},{}".format(*unpack(c)): unpack(v) for c, v in swap.items()}
        if GAMES[game_name]["method"] == "search":
            clear = sorted(
                (c for c, v in mapping.items() if v == bg),
                key=lambda c: c != pack(GAMES[game_name]["see_through"]),
            )
            if clear:
                extra["clear"] = " ".join("{},{},{}".format(*unpack(c)) for c in clear)
        return [x, y, extra] if extra else [x, y]

    scenes = []
    for (game_name, name, x, top, above, dx, dy, bg, underwater, floor, pick), boxes, grid in tiles:
        scenes.append(
            {
                "level": name,
                "tileset": GAMES[game_name]["tileset"],
                "x": x,
                "top": top,
                "above": above,
                "floor": floor,
                "dx": dx,
                "dy": dy,
                "background": "black" if bg == 0 else "sky",
                "underwater": underwater,
                "pick": list(pick),
                **({"erase": boxes} if boxes else {}),
                "grid": [
                    [cell(k) if k and (cache[k] or k in extra_at) else None for k in line]
                    for line in grid
                ],
            }
        )
    scenes += build_smw(theme) if any(lv.get("game") == "SMW" for lv in theme["levels"]) else []
    if still:  # in the order they'd be built in
        order = {lv["name"]: (lv.get("game") == "SMW", i) for i, lv in enumerate(levels)}
        scenes = sorted(scenes + still, key=lambda s: order[s["level"]])
    out = {
        "_comment": "Generated by tools/build_scenes.py from the level maps; don't edit by hand.",
        "tile_anims": {
            "sheet": smw.TILES,
            "key": list(smw.TILE_KEY),
            "steps": smw.TILE_STEPS,
            "frames": smw.TILE_ANIMS,
        },
        "scenes": scenes,
    }
    out_file.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{len(scenes)} scenes, {len(cache)} distinct tiles, {missing} tiles without a match")
    for (game_name, *_), where in missing_above.items():
        done = "redrawn from the map" if "extra" in GAMES[game_name] else "left empty"
        print(f"  only over {where}: on no sheet, {done}")


if __name__ == "__main__":
    main()
