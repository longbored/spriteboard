#!/usr/bin/env python3
"""Rebuild spriteboard/sprites/scenes.json: every Mario-theme scene as a grid of
tiles from its game's tileset sheet, so the board needs no level maps.

Run on the Mac after changing the scenes in mario.json (the level maps must be in
each game's Stages/ folder for this; the Pi doesn't need them):

    .venv/bin/python tools/build_scenes.py

Each scene is cut from its level map, split along the level's 16 px tile grid,
and each tile is found on its game's tileset by its pattern (which pixels share
a colour). The maps and the tilesets come from different emulator palettes, so
colours aren't compared exactly; when a pattern appears in several palettes
(overworld, underground, castle...), the closest colours win.

The two tilesets are laid out differently:
- SMB1's has tidy 16x16 cells on a plain background, so the tool lists the cells.
- SMB3's packs tiles into columns with notes between them, so the tool searches
  the whole sheet: it compares, for every pixel, whether it matches the pixel to
  its right and the one below (that doesn't change with the palette), using an
  FFT to try every position at once, then checks each hit properly. The sheet's
  pink is see-through, as on the NES: it shows the backdrop, one flat colour,
  which may be one of the tile's own colours too (black outlines on a black
  backdrop); where it's the scene's background, the pink is cleared (and so is
  any colour of the tile that's the background on the map).

SMW is different (see tools/smw.py): its stages are foreground only, over a
separate background. Its scenes are cut straight from the stage and the
background (every frame, if it's animated) into SMW/scenes.png.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import smw  # noqa: E402

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
SPRITES = HERE / "spriteboard" / "sprites"
W, H = 64, 32
WATER = (32, 56, 236)          # SMB1 maps' underwater blue

GAMES = {
    "SMB1": {
        "tileset": "SMB1/Tilesets/NES - Super Mario Bros. - Tilesets - Tileset.png",
        "method": "cells",
        # the sheet's own backgrounds, between cells (Mushrooms and Snow use the second)
        "sheet": [(0, 41, 140), (12, 69, 176)],
        "clear": (148, 148, 255),          # see-through pixels in its cells
    },
    "SMB3": {
        "tileset": "SMB3/Tilesets/NES - Super Mario Bros. 3 - Tilesets - Stage Tiles.png",
        "method": "search",
        "sheet": [(153, 153, 153), (196, 196, 196)],   # the sheet's greys, around the tile columns
        "see_through": (224, 163, 216),                # its pink: the backdrop shows there
        # Tiles the sheet can't give exactly (it draws coloured frames over some of
        # its tiles' edges) are redrawn from the map in the sheet's palette, here:
        "extra": "SMB3/scene-tiles.png",
    },
}


def piece_underwater(level, row):
    """A scene's "underwater": its own (a 5th item {"underwater": ...} in mario.json's
    [x, lo, hi, top, {...}]), else its level's; None if neither says."""
    opts = row[1] if len(row) > 1 else {}
    return opts.get("underwater", level.get("underwater"))


def rgb(img):
    return np.asarray(img.convert("RGB"), dtype=np.int64)


def codes(a):
    """Colours as integers (24-bit packed)."""
    return (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]


def pack(c):
    return (c[0] << 16) | (c[1] << 8) | c[2]


def unpack(v):
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255]


def distance(a, b):
    return sum(abs(x - y) for x, y in zip(unpack(a), unpack(b)))


class Cells:
    """SMB1: the tileset's 16x16 cells, each with sheet background above and left."""

    def __init__(self, ts, game):
        bg = np.zeros(ts.shape[:2], dtype=bool)
        for colour in game["sheet"]:
            bg |= np.all(ts == colour, axis=2)
        bg = np.pad(bg, 1, constant_values=True)              # the edge counts as background
        h, w = bg.shape
        self.cands = []
        for y in range(1, h - 16):
            for x in range(1, w - 16):
                if bg[y - 1, x:x + 16].all() and bg[y:y + 16, x - 1].all() and not bg[y:y + 16, x:x + 16].any():
                    self.cands.append(((x - 1, y - 1), codes(ts[y - 1:y + 15, x - 1:x + 15])))
        self.clear = pack(game["clear"])

    def find(self, m, bg):
        """[((x, y), {tileset colour: map colour})] for cells that draw this tile."""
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
                print(f"    (a map tile off by {near[2]} px from the nearest cell; using it)", file=sys.stderr)
                hits = [near[:2]]
        return hits

    def nearest(self, m, bg, limit=16):
        """For a tile with no exact match (a glitch on the map): the cell it differs
        from in the fewest pixels, if that's at most `limit`."""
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
    """SMB3: any 16x16 spot on the sheet whose pattern matches (see the docstring)."""

    def __init__(self, ts, game):
        self.T = codes(ts)
        self.Hs, self.Ws = self.T.shape
        self.pink = pack(game["see_through"])
        th, tv = self._edges(self.T)
        # an edge touching pink says nothing (the backdrop may or may not match the tile there)
        pink = self.T == self.pink
        th[pink[:, :-1] | pink[:, 1:]] = 0
        tv[pink[:-1] | pink[1:]] = 0
        self.FH = np.fft.rfft2(th, s=self.T.shape)
        self.FV = np.fft.rfft2(tv, s=self.T.shape)
        sheet = np.zeros(self.T.shape, dtype=bool)
        for colour in game["sheet"]:
            sheet |= self.T == pack(colour)
        # per window (top-left y, x): the edges that must match, and whether it's usable
        # (on the sheet, off its greys, not all pink)
        win = lambda a, h, w: self._windows(self._sums(a), h, w)
        self.need = win(th != 0, 16, 15) + win(tv != 0, 15, 16)
        self.usable = (win(sheet, 16, 16) == 0) & (win(~pink & ~sheet, 16, 16) > 0)

    @staticmethod
    def _sums(a):
        return np.cumsum(np.cumsum(np.pad(a, ((1, 0), (1, 0))), 0), 1)

    def _windows(self, s, h, w):
        """Every (Hs-15) x (Ws-15) window's count (top-left y, x) of an h x w box."""
        n, m = self.Hs - 15, self.Ws - 15
        return s[h:h + n, w:w + m] - s[0:n, w:w + m] - s[h:h + n, 0:m] + s[0:n, 0:m]

    @staticmethod
    def _edges(a):
        return (np.where(a[:, :-1] == a[:, 1:], 1.0, -1.0),
                np.where(a[:-1, :] == a[1:, :], 1.0, -1.0))

    def find(self, m, bg):
        H, W_ = self.Hs, self.Ws
        th, tv = self._edges(m)
        kh = np.zeros((H, W_)); kh[:16, :15] = th[::-1, ::-1]
        kv = np.zeros((H, W_)); kv[:15, :16] = tv[::-1, ::-1]
        ch = np.fft.irfft2(self.FH * np.fft.rfft2(kh), s=(H, W_))
        cv = np.fft.irfft2(self.FV * np.fft.rfft2(kv), s=(H, W_))
        # a window with top-left (y, x) ends at (y+15, x+14) across and (y+14, x+15) down
        total = ch[15:H, 14:W_ - 1][:H - 15, :W_ - 15] + cv[14:H - 1, 15:W_][:H - 15, :W_ - 15]
        hits = []
        # every edge that must match does (pink's edges aside), on a usable window
        for y, x in zip(*np.nonzero((total > self.need - 0.5) & self.usable)):
            y, x = int(y), int(x)
            w = self.T[y:y + 16, x:x + 16]
            see = w == self.pink
            under = set(m[see].tolist())
            if len(under) > 1:
                continue                                       # the backdrop is one flat colour
            pairs = set(zip(w[~see].tolist(), m[~see].tolist()))
            if not (len({a for a, _ in pairs}) == len(pairs) == len({b for _, b in pairs})):
                continue
            if under:
                backdrop = under.pop()
                # the scene's background may also be a colour of the tile; any other
                # backdrop is drawn as a colour of its own (the pink swapped for it)
                if backdrop != bg and backdrop in {b for _, b in pairs}:
                    continue
                pairs.add((self.pink, backdrop))
            hits.append(((x, y), dict(pairs)))
        return hits


SMW_ATLAS = "SMW/scenes.png"


def build_smw(theme):
    """SMW scenes: each one's stage window and background window(s) side by side
    in SMW_ATLAS (64x32 each, 16 to a row)."""
    bgs, cells, scenes, sheets, found = smw.backgrounds(), [], [], {}, {}
    tiles = np.asarray(Image.open(SPRITES / smw.TILES).convert("RGB"))

    def sheet(name):
        if name not in sheets:
            sheets[name] = Image.open(SPRITES / name).convert("RGBA")
        return sheets[name]

    def bg_window(frame, bx, by, fill):
        """64x32 of a background panel from (bx, by), wrapping around across and
        down; its placeholder sky see-through, or filled with `fill` (indoors)."""
        x, y, w, h = frame
        panel = sheet(bgs_sheet).crop((x, y, x + w, y + h))
        out = Image.new("RGBA", (W, H))
        for oy in range(-by, H, h):
            for ox in range(-bx, W, w):
                out.paste(panel, (ox, oy))
        a = np.array(out)
        a[np.all(a[..., :3] == smw.PLACEHOLDER, axis=2)] = (*fill, 255) if fill else 0
        return Image.fromarray(a)

    def fish_band(top):
        """The fish layer's 512x32 band at stage rows top..top+32 (it repeats every
        512 down, lying on the level), or None if no fish are in it."""
        x, y, w, h = bgs[smw.FISH]["frames"][0]
        panel = sheet(bgs[smw.FISH]["sheet"]).crop((x, y, x + w, y + h))
        band = Image.new("RGBA", (w, H))
        for oy in range(-(top % h), H, h):
            band.paste(panel, (0, oy))
        a = np.array(band)
        a[np.all(a[..., :3] == smw.PLACEHOLDER, axis=2)] = 0
        return Image.fromarray(a) if a[..., 3].any() else None

    for level in theme["levels"]:
        if level.get("game") != "SMW":
            continue
        stage = sheet(level["sheet"])
        bg = bgs[level.get("background", "S00")]
        bgs_sheet = bg["sheet"]
        for x, lo, hi, *row in level["pieces"]:
            top = row[0] if row else level["top"]
            fg = stage.crop((x, top, x + W, top + H))
            if level["sheet"] not in found:
                found[level["sheet"]] = smw.find_tiles(np.asarray(stage), tiles)
            # the stage's ?-blocks, coins... cycling, when there are any in view
            steps = smw.animate(np.asarray(fg), (x, top), found[level["sheet"]], tiles)
            fgs = [Image.fromarray(a) for a in steps] if steps else [fg]
            bx, by = smw.window(level, x, top, bg)
            fill = tuple(level["sky"]) if bg["indoor"] else None
            frames = [bg_window(f, bx, by, fill) for f in bg["frames"]]
            refs = []
            for im in fgs + frames:
                refs.append([len(cells) % 16 * W, len(cells) // 16 * H])
                cells.append(im)
            scenes.append({"level": level["name"], "image": SMW_ATLAS, "x": x, "top": top,
                           "fg": refs[0],
                           "bg": refs[len(fgs):], "fps": bg["fps"], "bg_at": [bx, by],
                           "background": "black" if bg["indoor"] else "sky",
                           "underwater": bool(piece_underwater(level, row))})
            if smw.fish_layer(level["sheet"]):
                band = fish_band(top)
                if band is not None:     # the fish across the whole layer, 8 cells wide
                    refs = []
                    for c in range(band.width // W):
                        refs.append([len(cells) % 16 * W, len(cells) // 16 * H])
                        cells.append(band.crop((c * W, 0, c * W + W, H)))
                    scenes[-1].update(drift=refs, drift_speed=-smw.FISH_DRIFT)
            if steps:                    # "fg" is its first step
                scenes[-1].update(fg_steps=refs[:len(fgs)], fg_fps=smw.TILE_FPS)
    if cells:
        atlas = Image.new("RGBA", (16 * W, (len(cells) + 15) // 16 * H))
        for i, im in enumerate(cells):
            atlas.paste(im, (i % 16 * W, i // 16 * H))
        atlas.save(SPRITES / SMW_ATLAS, optimize=True)
        print(f"SMW: {len(scenes)} scenes cut into {SMW_ATLAS}")
    return scenes


def main():
    theme = json.loads((SPRITES / "mario.json").read_text())
    finders = {}
    tiles, cache, missing = [], {}, 0

    # Pass 1: every scene tile and the tileset spots that could draw it.
    for level in theme["levels"]:
        game_name = level.get("game", "SMB1")
        if game_name == "SMW":
            continue                                    # cut whole, below
        game = GAMES[game_name]
        if game_name not in finders:
            ts = rgb(Image.open(SPRITES / game["tileset"]))
            finders[game_name] = (Cells if game["method"] == "cells" else Search)(ts, game)
            print(f"{game_name}: tileset loaded")
        finder = finders[game_name]
        m_img = rgb(Image.open(SPRITES / level["sheet"])).copy()
        sky = pack(level["sky"])
        # "erase": map boxes [x0, y0, x1, y1] (inclusive) whose black outline pixels
        # become sky, for things a 32-row window would cut off (palm trunks without
        # their fronds read as bare black poles).
        for x0, y0, x1, y1 in level.get("erase", []):
            box = m_img[y0:y1 + 1, x0:x1 + 1]
            box[box.sum(axis=2) == 0] = level["sky"]
        for x, lo, hi, *row in level["pieces"]:
            top = row[0] if row else level["top"]
            band = top // 240 * 240 if game_name == "SMB1" else 0   # SMB1 maps stack 240 px bands
            window = codes(m_img[top:top + H, x:x + W])
            # The background: sky if any shows; black if that's what fills the scene
            # (underground, castle, night); otherwise it's just covered up (a big hill).
            # Black wins over a sprinkling of sky-coloured pixels (SMB3 1-5's cave has
            # sky-coloured dots and floor), and an "underwater" scene is drawn whole
            # (its water is opaque, not sky the time of day can change).
            values, counts = np.unique(window, return_counts=True)
            n_sky, n_black = int((window == sky).sum()), int((window == 0).sum())
            mostly_black = values[counts.argmax()] == 0 and n_sky * 4 < n_black
            bg = sky if (n_sky or values[counts.argmax()] != 0) and not mostly_black else 0
            wet = piece_underwater(level, row)
            if wet:
                bg = 0
            gx0, gy0 = x // 16 * 16, band + (top - band) // 16 * 16
            grid = []
            for ty in range(gy0, top + H, 16):
                line = []
                for tx in range(gx0, x + W, 16):
                    mt = codes(m_img[ty:ty + 16, tx:tx + 16])
                    if (mt == bg).all():
                        line.append(None)
                        continue
                    key = (game_name, mt.tobytes(), bg)
                    if key not in cache:
                        cache[key] = finder.find(mt, bg)
                        if not cache[key] and "extra" not in game:
                            print(f"  {level['name']} x={x}: map tile ({tx},{ty}) left empty "
                                  f"(not on the tileset; likely a label drawn on the map)", file=sys.stderr)
                    missing += not cache[key] and "extra" not in game
                    line.append(key if cache[key] or "extra" in game else None)
                grid.append(line)
            # (a level whose sky is that same blue, like the SMB3 2 airship, is just sky)
            underwater = wet if wet is not None else (sky != pack(WATER) and bool((window == pack(WATER)).sum() > W * H // 4))
            tiles.append((game_name, level["name"], x, top, x - gx0, top - gy0, bg, underwater, grid))

    # Each game's palette: which tileset colour each map colour is, voted on by
    # the closest matches (only trusted where the two colours are alike).
    learned = {}
    for (game_name, _, bg), hits in cache.items():
        if not hits:
            continue
        best = min(hits, key=lambda h: sum(distance(c, v) for c, v in h[1].items() if v != bg))
        for c, v in best[1].items():
            if v != bg and distance(c, v) < 120:
                learned.setdefault(game_name, {}).setdefault(v, {}).setdefault(c, 0)
                learned[game_name][v][c] += 1
    learned = {g: {v: max(cs, key=cs.get) for v, cs in vs.items()} for g, vs in learned.items()}

    # Tiles the sheet couldn't give: redrawn from the map in the sheet's colours.
    extras = {}
    for key, hits in cache.items():
        game_name, raw, bg = key
        if hits or "extra" not in GAMES[game_name]:
            continue
        known = learned.get(game_name, {})
        m = np.frombuffer(raw, dtype=np.int64).reshape(16, 16)
        pixels = [(0, 0, 0, 0) if v == bg else (*unpack(known.get(int(v), int(v))), 255) for v in m.ravel()]
        extras.setdefault(game_name, []).append((key, pixels))
    extra_at = {}
    for game_name, items in extras.items():
        sheet = Image.new("RGBA", (16 * len(items), 16))
        for i, (key, pixels) in enumerate(items):
            tile = Image.new("RGBA", (16, 16))
            tile.putdata(pixels)
            sheet.paste(tile, (16 * i, 0))
            extra_at[key] = [16 * i, 0, {"sheet": GAMES[game_name]["extra"]}]
        sheet.save(SPRITES / GAMES[game_name]["extra"])
        print(f"{game_name}: {len(items)} tiles redrawn from the map into {GAMES[game_name]['extra']}")

    def cell(key):
        """The spot needing the fewest colours changed (the right palette, if the
        sheet has it): [x, y], plus {"swap": {...}, "clear": "r,g,b r,g,b..."} if needed."""
        game_name, _, bg = key
        if key in extra_at:
            return extra_at[key]
        known = learned.get(game_name, {})

        def changes(h):
            return {c: known[v] for c, v in h[1].items() if v != bg and v in known and known[v] != c}

        def cost(h):
            return sum(distance(c, v) for c, v in h[1].items() if v != bg)
        (x, y), mapping = min(cache[key], key=lambda h: (len(changes(h)), cost(h)))
        extra = {}
        swap = changes(((x, y), mapping))
        if swap:
            extra["swap"] = {"%d,%d,%d" % tuple(unpack(c)): unpack(v) for c, v in swap.items()}
        if GAMES[game_name]["method"] == "search":
            # the see-through pink first, else a colour of the tile that's the background
            # every colour that's the background there (pink first), space-separated
            clear = sorted((c for c, v in mapping.items() if v == bg),
                           key=lambda c: c != pack(GAMES[game_name]["see_through"]))
            if clear:
                extra["clear"] = " ".join("%d,%d,%d" % tuple(unpack(c)) for c in clear)
        return [x, y, extra] if extra else [x, y]

    # Pass 2: write them out.
    scenes = []
    for game_name, name, x, top, dx, dy, bg, underwater, grid in tiles:
        scenes.append({"level": name, "tileset": GAMES[game_name]["tileset"],
                       "x": x, "top": top, "dx": dx, "dy": dy,
                       "background": "black" if bg == 0 else "sky", "underwater": underwater,
                       "grid": [[cell(k) if k else None for k in line] for line in grid]})
    scenes += build_smw(theme)
    out = {"_comment": "Generated by tools/build_scenes.py from the level maps; don't edit by hand.",
           "scenes": scenes}
    (SPRITES / "scenes.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{len(scenes)} scenes, {len(cache)} distinct tiles, {missing} tiles without a match")


if __name__ == "__main__":
    main()
