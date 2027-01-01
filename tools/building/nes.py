"""SMB1's and SMB3's scenes: each map tile found on its game's tileset by pattern (which pixels
share a color), since maps and tilesets come from different emulator palettes. SMB1 lists the
sheet's cells (Cells); SMB3 searches the sheet with an FFT over which pixels match their right and
lower neighbors (Search)."""

import os
import sys
from dataclasses import dataclass
from multiprocessing import get_context

import numpy as np
from PIL import Image

from spriteboard.mario import levels as maps
from spriteboard.mario.levels import FILLER
from spriteboard.sheets import open_sheet
from tools.building.pieces import (
    Pick,
    codes,
    color_key,
    distance,
    pack,
    pieces_of,
    rgb,
    save,
    unpack,
)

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


def water_from(m_img, piece, above, gy0, sky):
    """The first map tile row over a scene to draw as it is: gy0, but over one on the sea's
    bottom (under water, no sky in its own rows) the first under the surface. Rows over that
    are plain water."""
    says, top = {**piece.level, **piece.says}, piece.top
    if (
        says.get("surface") is not None
        or says.get("waterfall")
        or (m_img[top : top + piece.pick.h] == sky).any()
    ):
        return gy0
    with_sky = [
        ty
        for ty in range(gy0, top - 15, 16)
        if (m_img[max(ty, top - above) : ty + 16] == sky).any()
    ]
    return max(with_sky) + 16 if with_sky else gy0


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


@dataclass
class Draft:
    """A scene with its tiles not looked up yet: `grid` has their keys (None: background)."""

    game: str
    level: str
    pick: Pick
    x: int
    top: int
    above: int
    dx: int
    dy: int
    bg: int
    underwater: bool
    erase: list
    grid: list


class Map:
    """A level's map, by the sky it's drawn with (its own, or an area's)."""

    def __init__(self, level, game):
        self.level = level
        self.picture = open_sheet(level["sheet"]).convert("RGB")
        self.plain = rgb(self.picture)
        self.wide = self.plain.shape[1]
        self.filler = (self.plain == FILLER).all(axis=2) if game == "SMB3" else None
        self.drawn = {}

    def under(self, sky):
        """(the map with this sky where there's no room, that with the "erase" boxes erased).

        "erase": map boxes [x0, y0, x1, y1] (inclusive) whose black outline pixels become sky, for
        things a 32-row window would cut off (palm trunks without fronds read as black poles). The
        scene is told from what's left, but its tiles are whole: the board erases the boxes where
        it doesn't show the rows over them."""
        if sky not in self.drawn:
            whole = self.plain.copy()
            if self.filler is not None:
                whole[self.filler] = sky
            whole = np.pad(whole, ((0, 0), (0, 16), (0, 0)))
            whole[:, self.wide :] = sky
            erased = whole.copy()
            for x0, y0, x1, y1 in self.level.get("erase", []):
                box = erased[y0 : y1 + 1, x0 : x1 + 1]
                box[box.sum(axis=2) == 0] = sky
            self.drawn[sky] = whole, erased
        return self.drawn[sky]


def background_of(window, sky):
    """A scene's background: sky if any shows; black if that's what fills the scene (underground,
    castle, night); otherwise covered up (a big hill). Black wins over a sprinkling of sky-colored
    pixels (SMB3 1-5's cave)."""
    values, counts = np.unique(window, return_counts=True)
    n_sky, n_black = int((window == sky).sum()), int((window == 0).sum())
    most = values[counts.argmax()]
    mostly_black = most == 0 and n_sky * 4 < n_black
    return sky if (n_sky or most != 0) and not mostly_black else 0


class NESScenes:
    """SMB1's and SMB3's scenes: `add` each level, then `find` every tile at once, then `scenes`."""

    def __init__(self):
        self.finders = {}
        self.drafts = []
        # every distinct tile, (game, pixels, background): where on its tileset it is
        self.cache = {}
        self.seen = []  # every scene's every tile: (key, whether it's in its own rows, where it is)
        self.picked = {}  # tiles in some scene's own rows (a dict, for order)
        self.extra_at = {}  # tiles the tileset hasn't got: their spots on the sheet made here
        self.missing = 0
        self.missing_above = {}
        self.learned, self.learned_above = {}, {}

    # --- reading the maps -----------------------------------------------------------------

    def add(self, level):
        name = level.get("game", "SMB1")
        game = GAMES[name]
        if name not in self.finders:
            tileset = rgb(open_sheet(game["tileset"]))
            self.finders[name] = (Cells if game["method"] == "cells" else Search)(tileset, game)
            print(f"{name}: tileset loaded")
        level_map = Map(level, name)
        for piece in pieces_of(level):
            self.drafts.append(self._draft(name, level_map, piece))

    def _draft(self, game, level_map, piece):
        x, top, w, h = piece.x, piece.top, piece.pick.w, piece.pick.h
        facts = piece.facts
        color, wet = tuple(facts["sky"]), facts["underwater"]
        (whole, erased), sky = level_map.under(color), pack(color)
        band = top // BAND * BAND if game == "SMB1" else 0
        above = piece.pick.rows_above(top, band)
        if game == "SMB3":
            above = maps.rows_above(level_map.picture, x, top, above)
        window = codes(erased[top : top + h, x : x + w])
        # (an "underwater" scene is drawn whole: its water is opaque, not sky)
        bg = 0 if wet else background_of(window, sky)
        gx0, gy0 = x // 16 * 16, band + (top - above - band) // 16 * 16
        first = water_from(codes(erased[:, x : x + w]), piece, above, gy0, sky) if wet else gy0
        across = range(gx0, min(x + w, level_map.wide), 16)
        grid = []
        for ty in range(gy0, top + h, 16):
            over, ty = ty < first, max(ty, first)
            tiles = [codes(whole[ty : ty + 16, tx : tx + 16]) for tx in across]
            if over:
                plain = [t for t in tiles if (t == t[0, 0]).all()]
                tiles = [plain[0] if plain else t for t in tiles]
            line = []
            for tx, tile in zip(across, tiles, strict=True):
                if (tile == bg).all():
                    line.append(None)
                    continue
                # a tile the erasing changes has no say, like what's round the scene
                own = (
                    not over
                    and ty + 16 > top
                    and tx < x + w
                    and (tile == codes(erased[ty : ty + 16, tx : tx + 16])).all()
                )
                key = (game, tile.tobytes(), bg)
                self.cache[key] = None
                if own:
                    self.picked[key] = True
                self.seen.append((key, own, piece.level["name"], x, tx, ty))
                line.append(key)
            grid.append(line)
        underwater = (
            wet
            if wet is not None
            else (sky != pack(WATER) and bool((window == pack(WATER)).sum() > w * h // 4))
        )
        return Draft(
            game=game,
            level=piece.level["name"],
            pick=piece.pick,
            x=x,
            top=top,
            above=above,
            dx=x - gx0,
            dy=top - gy0,
            bg=bg,
            underwater=underwater,
            erase=piece.erased,
            grid=grid,
        )

    # --- finding the tiles ----------------------------------------------------------------

    def find(self):
        """Where every tile is on its tileset; those on none are redrawn from the map (SMB3)."""
        look_for(self.cache, self.finders)
        self._note_missing()
        self.learned = self._learn(self.picked)
        # what's only over a scene says only what colors seen nowhere else are, and only to itself
        more = self._learn(k for k in self.cache if k not in self.picked)
        self.learned_above = {
            g: {**more.get(g, {}), **self.learned.get(g, {})} for g in {*more, *self.learned}
        }
        self._redraw_missing()

    def _note_missing(self):
        said = set()
        for key, own, name, x, tx, ty in self.seen:
            if self.cache[key]:
                continue
            if not own:
                self.missing_above.setdefault(key, f"{name} x={x} ({tx},{ty})")
            elif "extra" not in GAMES[key[0]]:
                self.missing += 1
                if key not in said:
                    said.add(key)
                    print(
                        f"  {name} x={x}: map tile ({tx},{ty}) left empty "
                        f"(not on the tileset; likely a label drawn on the map)",
                        file=sys.stderr,
                    )

    def _learn(self, keys):
        """Each game's palette, {game: {map color: tileset color}}: voted on by the closest matches
        (trusted only where the two colors are alike)."""
        votes = {}
        for key in keys:
            game, _, bg = key
            if not self.cache[key]:
                continue
            _spot, mapping = min(self.cache[key], key=lambda hit: self._off_by(hit, bg))
            for c, v in mapping.items():
                if v != bg and distance(c, v) < 120:
                    votes.setdefault(game, {}).setdefault(v, {}).setdefault(c, 0)
                    votes[game][v][c] += 1
        return {g: {v: max(cs, key=cs.get) for v, cs in vs.items()} for g, vs in votes.items()}

    @staticmethod
    def _off_by(hit, bg):
        """How far a match's colors are from the map's, all told."""
        return sum(distance(c, v) for c, v in hit[1].items() if v != bg)

    def _known(self, key):
        """The palette to go by for this tile."""
        return (self.learned if key in self.picked else self.learned_above).get(key[0], {})

    def _redraw_missing(self):
        """Tiles the tileset couldn't give: redrawn from the map in the tileset's colors."""
        extras = {}
        for key in [*self.picked, *(k for k in self.cache if k not in self.picked)]:
            game, raw, bg = key
            if self.cache[key] or "extra" not in GAMES[game]:
                continue
            known = self._known(key)
            pixels = [
                (0, 0, 0, 0) if v == bg else (*unpack(known.get(int(v), int(v))), 255)
                for v in np.frombuffer(raw, dtype=np.int64)
            ]
            extras.setdefault(game, []).append((key, pixels))
        for game, items in extras.items():
            name = GAMES[game]["extra"]
            sheet = Image.new("RGBA", (16 * len(items), 16))
            for i, (key, pixels) in enumerate(items):
                tile = Image.new("RGBA", (16, 16))
                tile.putdata(pixels)
                sheet.paste(tile, (16 * i, 0))
                self.extra_at[key] = [16 * i, 0, {"sheet": name}]
            save(sheet, name)
            print(f"{game}: {len(items)} tiles redrawn from the map into {name}")

    # --- the scenes -----------------------------------------------------------------------

    def _cell(self, key):
        """The spot needing the fewest colors changed (the right palette, if the sheet has it): [x,
        y], plus {"swap": {...}, "clear": "r,g,b r,g,b..."} if needed; None if there's none."""
        if key in self.extra_at:
            return self.extra_at[key]
        if not key or not self.cache[key]:
            return None
        game, _, bg = key
        known = self._known(key)

        def changes(hit):
            return {
                c: known[v] for c, v in hit[1].items() if v != bg and v in known and known[v] != c
            }

        hit = min(self.cache[key], key=lambda h: (len(changes(h)), self._off_by(h, bg)))
        (x, y), mapping = hit
        extra = {}
        swap = changes(hit)
        if swap:
            extra["swap"] = {color_key(c): unpack(v) for c, v in swap.items()}
        if GAMES[game]["method"] == "search":
            clear = sorted(
                (c for c, v in mapping.items() if v == bg),
                key=lambda c: c != pack(GAMES[game]["see_through"]),
            )
            if clear:
                extra["clear"] = " ".join(color_key(c) for c in clear)
        return [x, y, extra] if extra else [x, y]

    def scenes(self):
        return [
            {
                "level": d.level,
                "tileset": GAMES[d.game]["tileset"],
                "x": d.x,
                "top": d.top,
                "above": d.above,
                "dx": d.dx,
                "dy": d.dy,
                "background": "black" if d.bg == 0 else "sky",
                "underwater": d.underwater,
                "pick": [d.pick.w, d.pick.h],
                **({"erase": d.erase} if d.erase else {}),
                "grid": [[self._cell(key) for key in line] for line in d.grid],
            }
            for d in self.drafts
        ]

    def report_above(self):
        """The tiles on no sheet that are only over a scene."""
        for (game, *_), where in self.missing_above.items():
            done = "redrawn from the map" if "extra" in GAMES[game] else "left empty"
            print(f"  only over {where}: on no sheet, {done}")
