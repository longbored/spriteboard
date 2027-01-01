"""Finding SMW's stage tiles on its sheets: exactly (SMWTiles.find), in slightly other colors
(near), or in quarters."""

import numpy as np

from spriteboard.sheets import find_sheet, open_sheet, sheet_ids, sheet_map
from tools.building.pieces import codes, distance, pack, unpack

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
