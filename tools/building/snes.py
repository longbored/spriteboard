"""SMW's scenes: each one's stage window as a grid of sheet tiles (snes_tiles.SMWTiles; the rest
cut into SMW_EXTRA), and its background window(s) in SMW_ATLAS (a cell each: the scene's own window
at its foot, and what's over it)."""

from collections import Counter

import numpy as np
from PIL import Image

from spriteboard.mario.levels import is_water, moving_offset, tide_limits
from spriteboard.sheets import open_sheet, sheet_path
from tools import smw
from tools.building.pieces import LEVELS, Pick, color_key, pieces_of, save, unpack
from tools.building.snes_tiles import SMW_SHEETS, SMWTiles, smw_codes

SMW_ATLAS = "smw/built/scenes"
SMW_EXTRA = "smw/built/scene-tiles"  # stage tiles on none of SMW_SHEETS
# the water overlays' columns, side by side (see water_column)
SMW_WATER = "smw/built/scene-water"
ACROSS = 8  # windows to a row of SMW_ATLAS
CELL_W, CELL_H = Pick().cell  # (whatever size its scene is picked at)


def bg_span(piece, area, bg):
    """smw.window's span: the area's rect if it sets its own background, else the map's size."""
    if area and area.get("background"):
        _, y0, w, h = area["rect"]
        return smw.tall_span(bg, y0, w, h, area.get("bg_repeat"))
    have = LEVELS.sheets.get(piece.level["sheet"]) or {}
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


def moving_part(piece):
    """(sheet ID, layer, dx, dy) of a scene's moving part; None if none or the board draws it
    (water: water_part)."""
    part = LEVELS.moving_part(piece.level["sheet"])
    off = moving_offset(part, piece.says) if part and not is_water(part) else None
    if off is None:
        return None
    return (
        part["sheet"],
        part.get("layer", "behind"),
        off if part.get("axis") == "x" else 0,
        off if part.get("axis") == "y" else 0,
    )


def water_part(piece):
    """(part, offset at the start, tide [upper, lower] or None) of a scene's water overlay, or
    None."""
    part = LEVELS.moving_part(piece.level["sheet"])
    if not part or not is_water(part):
        return None
    off = moving_offset(part, piece.says)
    if off is None:
        return None
    tide = tide_limits(part, piece.says)
    if tide:
        off = max(tide[0], min(tide[1], off))
    return part, off, tide


def spot_of(n):
    """Where SMW_ATLAS has its nth cell."""
    return [n % ACROSS * CELL_W, n // ACROSS * CELL_H]


def sheet_cells(grid):
    """The cells of a grid that are a spot on a sheet: [x, y, {...}]."""
    return [c for line in grid for c in line if isinstance(c, list)]


class Stage:
    """A level's stage: its picture, as packed colors too, both padded to whole tiles."""

    def __init__(self, image):
        self.image = np.asarray(image)
        self.codes = np.pad(smw_codes(image), ((0, 16), (0, 16)), constant_values=-1)
        self.rgba = np.pad(self.image, ((0, 16), (0, 16), (0, 0)))
        self.wide = self.image.shape[1]


class SMWScenes:
    """SMW's scenes: `add` each level, then `save` the sheets they're drawn from."""

    def __init__(self):
        self.scenes = []
        self.backgrounds = smw.backgrounds()
        self.lookup = SMWTiles()
        self.animated = np.asarray(open_sheet(smw.TILES).convert("RGB"))
        self.looked = {}  # a tile's pixels: (how it was found, what was)
        self.cells = []  # SMW_ATLAS's windows
        self.extra = {}  # SMW_EXTRA's tiles, by their pixels: (which, its picture)
        self.waters = {}  # SMW_WATER's columns, by sheet: ([x, rows, y0], its picture)
        self.sheets = {}
        self.count = Counter()

    def sheet(self, name):
        if name not in self.sheets:
            self.sheets[name] = smw.stage_image(name, open_sheet(name)).convert("RGBA")
        return self.sheets[name]

    def add(self, level):
        stage = Stage(self.sheet(level["sheet"]))
        anims = smw.find_tiles(stage.image, self.animated)
        pieces = pieces_of(level)
        grids = [self._read(stage, piece) for piece in pieces]
        rank = self._rank(pieces, grids)
        for piece, grid in zip(pieces, grids, strict=True):
            self.scenes.append(self._scene(stage, piece, grid, rank, anims))

    # --- the stage's tiles ----------------------------------------------------------------

    def _read(self, stage, piece):
        """The scene's tiles on the stage's 16 px grid, each looked up: (its pixels, x, y) or None
        where it's clear."""
        gx0, gy0 = self._corner(piece)
        grid = []
        for ty in range(gy0, piece.top + piece.pick.h, 16):
            line = []
            for tx in range(gx0, min(piece.x + piece.pick.w, stage.wide), 16):
                tile = stage.codes[ty : ty + 16, tx : tx + 16]
                if (tile == -1).all():
                    line.append(None)
                    continue
                key = tile.tobytes()
                if key not in self.looked:
                    self.looked[key] = self._look_up(tile)
                line.append((key, tx, ty))
            grid.append(line)
        return grid

    @staticmethod
    def _corner(piece):
        """The top left of its tiles, with those over it."""
        return piece.x // 16 * 16, (piece.top - piece.pick.rows_above(piece.top)) // 16 * 16

    def _look_up(self, tile):
        """Whole on a sheet; else one flat color (the Bonus Game's tan sky); else in slightly other
        colors; else in quarters."""
        hits = self.lookup.find(tile)
        if hits:
            return "sheet", hits
        if (tile == tile[0, 0]).all():
            return "fill", unpack(int(tile[0, 0]))
        hits = self.lookup.near(tile)
        return ("sheet", hits) if hits else ("quarters", self.lookup.quarters(tile))

    def _rank(self, pieces, grids):
        """{sheet: its rank}: a tile on several sheets comes from the one most of the level's are on
        (what's round a scene has no say)."""
        votes = Counter()
        for piece, grid in zip(pieces, grids, strict=True):
            for key, tx, ty in (t for line in grid for t in line if t):
                kind, found = self.looked[key]
                if kind == "sheet" and ty + 16 > piece.top and tx < piece.x + piece.pick.w:
                    votes.update(found.keys())
        return {name: (-votes[name], i) for i, name in enumerate(SMW_SHEETS)}

    @staticmethod
    def _spot(hits, rank):
        name = min(hits, key=rank.get)
        x, y, clear, *more = hits[name]
        out = {"sheet": name, "clear": " ".join(color_key(c) for c in clear)}
        swap, fix = more or ({}, [])
        if swap:
            out["swap"] = {color_key(a): unpack(b) for a, b in sorted(swap.items())}
        if fix:
            out["fix"] = fix
        return [x, y, out]

    def _cell(self, stage, item, rank, front):
        """A tile as scenes.json has it. front: the moving part drawn over the stage (its picture,
        dx, dy), or None: where it covers a tile, the two are cut as one."""
        if item is None:
            return None
        key, tx, ty = item
        if front is not None:
            over = layer_window(front[0], tx, ty, 16, 16, front[1], front[2])
            shown = over[..., 3] > 0
            if shown.any():
                tile = stage.rgba[ty : ty + 16, tx : tx + 16].copy()
                tile[shown] = over[shown]
                return self._cut(tile.tobytes(), tile)
        self.count["tiles"] += 1
        kind, found = self.looked[key]
        if kind == "sheet":
            out = self._spot(found, rank)
            self.count["sheet"] += 1
            self.count["swapped"] += "swap" in out[2] or "fix" in out[2]
            return out
        if kind == "fill":
            self.count["fill"] += 1
            return {"fill": found}
        if found:
            self.count["sheet"] += 1
            self.count["quarters"] += 1
            return {"parts": [[dx, dy, *self._spot(hits, rank)] for dx, dy, hits in found]}
        return self._cut(key, stage.rgba[ty : ty + 16, tx : tx + 16])

    def _cut(self, key, tile):
        """A tile on no sheet, cut from the stage into SMW_EXTRA."""
        if key not in self.extra:
            self.extra[key] = (len(self.extra), tile)
        return [16 * self.extra[key][0], 0, {"sheet": SMW_EXTRA}]

    # --- what's behind and in front of it -------------------------------------------------

    def _atlas(self, images):
        """Their spots in SMW_ATLAS, added to it."""
        spots = []
        for im in images:
            spots.append(spot_of(len(self.cells)))
            self.cells.append(im)
        return spots

    def _bg_window(self, piece, bg, frame, at, sky, behind):
        """One frame of the scene's background, with the moving part `behind` the stage (pixels, or
        None) on it."""
        _x, _y, w, h = frame
        (bx, by), cell = at, piece.pick.cell
        panel = smw.panel(self.sheet(bg["sheet"]), bg, frame)
        out = Image.new("RGBA", cell)
        for oy in range(-((by - piece.pick.above) % h), cell[1], h):
            for ox in range(-bx, cell[0], w):
                out.paste(panel, (ox, oy))
        a = np.array(out)
        a[np.all(a[..., :3] == smw.PLACEHOLDER, axis=2)] = (*sky, 255)
        if behind is not None:
            shown = behind[..., 3] > 0
            a[shown] = behind[shown]
        return Image.fromarray(a)

    def _front_band(self, piece, bg):
        """The rows of a background that drift in front of the scene (the fish, the mist), all the way
        across, in windows; [] if there's nothing on the scene's own."""
        x, y, w, h = bg["frames"][0]
        panel = self.sheet(bg["sheet"]).crop((x, y, x + w, y + h))
        cell_w, cell_h = piece.pick.cell
        above = piece.pick.above
        band = Image.new("RGBA", (w, cell_h))
        for oy in range(-((piece.top - above) % h), cell_h, h):
            band.paste(panel, (0, oy))
        a = np.array(band)
        a[np.all(a[..., :3] == smw.PLACEHOLDER, axis=2)] = 0
        if not a[above:, :, 3].any():
            return []
        band = Image.fromarray(a)
        return [band.crop((c, 0, c + cell_w, cell_h)) for c in range(0, w, cell_w)]

    def _water(self, part):
        """[x, rows, y0] of a water overlay's column in SMW_WATER."""
        name = part["sheet"]
        if name not in self.waters:
            col, y0 = water_column(np.asarray(self.sheet(name)))
            self.waters[name] = ([16 * len(self.waters), col.shape[0], y0], col)
        return self.waters[name][0]

    # --- a scene --------------------------------------------------------------------------

    def _scene(self, stage, piece, grid, rank, anims):
        x, top, pick, sheet = piece.x, piece.top, piece.pick, piece.level["sheet"]
        gx0, gy0 = self._corner(piece)
        above, facts = pick.rows_above(top), piece.facts
        bg = self.backgrounds[facts["background"] or "S00"]
        at = smw.window(
            {"sheet": sheet, "bg_shift": facts["bg_shift"] or [0, 0]},
            x,
            top,
            bg,
            bg_span(piece, facts["area"], bg),
        )
        behind = front = None
        moving = moving_part(piece)
        if moving:
            name, layer, dx, dy = moving
            picture = np.asarray(self.sheet(name))
            if layer == "behind":
                behind = layer_window(picture, x, top - pick.above, *pick.cell, dx, dy)
            else:
                front = (picture, dx, dy)
        refs = self._atlas(
            self._bg_window(piece, bg, f, at, facts["sky"], behind) for f in bg["frames"]
        )
        grid = [[self._cell(stage, item, rank, front) for item in line] for line in grid]
        tileset = self._name_tileset(grid, own=(top - gy0) // 16, wide=-((gx0 - x - pick.w) // 16))
        scene = {
            "level": piece.level["name"],
            "image": SMW_ATLAS,
            "x": x,
            "top": top,
            "above": above,
            "cell": list(pick.cell),
            "tileset": tileset,
            "dx": x - gx0,
            "dy": top - gy0,
            "grid": grid,
            "bg": refs,
            "fps": bg["fps"],
            "bg_at": at,
            "background": "black",
            "underwater": bool(facts["underwater"]),
            "pick": [pick.w, pick.h],
        }
        wet = water_part(piece)
        if wet:
            part, off, tide = wet
            wx, rows, y0 = self._water(part)
            scene["water"] = {
                "image": SMW_WATER,
                "x": wx,
                "rows": rows,
                "y0": y0,
                "offset": off,
                "drift": part["drift"],
                **({"tide": tide} if tide else {}),
            }
        if smw.see_through(sheet):
            scene["see_through"] = True
        over = smw.front_layer(sheet)
        band = self._front_band(piece, self.backgrounds[over["id"]]) if over else []
        if band:
            scene.update(drift=self._atlas(band), drift_speed=-smw.FISH_DRIFT)
            if over["adds"]:
                scene["drift_adds"] = True
        shown = [
            [ax - x, ay - top, name]
            for ax, ay, name in anims
            if self._in_view(smw.TILE_ANIMS[name][0], ax - x, ay - top, above, pick)
        ]
        if shown:
            scene.update(anims=shown, fg_fps=smw.TILE_FPS)
        return scene

    @staticmethod
    def _in_view(frame, x, y, above, pick):
        _, _, w, h = frame
        return -w < x < pick.w and -above - h < y < pick.h

    @staticmethod
    def _name_tileset(grid, own, wide):
        """The sheet most of the scene's own tiles are on (from row `own` down, `wide` across: not
        those over it), taken off the cells that are on it."""
        used = Counter(c[2]["sheet"] for c in sheet_cells(line[:wide] for line in grid[own:]))
        main = max(SMW_SHEETS, key=lambda name: used[name])
        for c in sheet_cells(grid):
            if c[2]["sheet"] == main:
                del c[2]["sheet"]
                if not c[2]:
                    c.pop()
        return main

    # --- the sheets made here -------------------------------------------------------------

    def save(self):
        if not self.cells:
            return
        rows = (len(self.cells) + ACROSS - 1) // ACROSS
        atlas = Image.new("RGBA", (ACROSS * CELL_W, rows * CELL_H))
        for i, im in enumerate(self.cells):
            atlas.paste(im, tuple(spot_of(i)))
        save(atlas, SMW_ATLAS, optimize=True)
        self._save_strip(SMW_WATER, [col for _, col in self.waters.values()])
        self._save_strip(SMW_EXTRA, [tile for _, tile in self.extra.values()])
        whole = sum(
            all(
                (c[2] if len(c) > 2 else {}).get("sheet", sc["tileset"]) != SMW_EXTRA
                for c in sheet_cells(sc["grid"])
            )
            for sc in self.scenes
        )
        n = self.count
        print(
            f"SMW: {len(self.scenes)} scenes; {n['sheet']} of {n['tiles']} stage tiles from the "
            f"tileset sheets ({n['swapped']} with colors swapped or pixels set, {n['quarters']} in "
            f"8x8 quarters), {n['fill']} plain color, "
            f"{len(self.extra)} distinct tiles cut from the stages into {SMW_EXTRA}; "
            f"{whole} scenes all from sheets; backgrounds in {SMW_ATLAS}; "
            f"{len(self.waters)} water overlays in {SMW_WATER}"
        )

    @staticmethod
    def _save_strip(name, columns):
        """A sheet of 16 px columns side by side; none, and there's no sheet."""
        if not columns:
            sheet_path(name).unlink(missing_ok=True)
            return
        out = Image.new("RGBA", (16 * len(columns), max(c.shape[0] for c in columns)))
        for i, col in enumerate(columns):
            out.paste(Image.fromarray(col), (16 * i, 0))
        save(out, name, optimize=True)
