"""Drawing a scene from its tiles (scenes.json, made by tools/build_scenes.py), and a floating
level's water. Pictures are as big as this run's panel (scene.W, H): the 64x32 it was picked by
at the bottom left, the WIDER columns right of it, and the ABOVE rows over it all. Where the map
has fewer (the scene's "above"), the rest is clear or black, as its background is."""

from PIL import Image, ImageChops

from ..panel import LEAST_H, LEAST_W
from ..scene import ABOVE, GROUND_Y, H, W
from ..sheets import _cut
from ..sprites import Sprite, keyed_pixels, pixels
from .common import SLOWDOWN, frames

TILE_CLEAR = (148, 148, 255)  # see-through pixels on the tileset
# SMW's 15 px/s fish: 3.5; its water's 60 px/s: 14
DRIFT_SCALE = SLOWDOWN
# SMB3's falling water (4-1): one 8x8 tile, its waves rolling down 2 px a step, 4 steps, a step
# every 8 frames (the background tiles swap banks: PRG030 PT2_Anim, $60 $62 $64 $66). The tile
# as the bank-$60 step has it; a map's cut has it at any step.
SMB3_FALLING_WATER = (
    "33332233",
    "23322223",
    "22223322",
    "32233332",
    "33333333",
    "33333333",
    "33333333",
    "33333333",
)
SMB3_WATER_STEPS = 4
# SMB3's floating water (3-8): WATER_ROWS rows from the surface down
WATER_ROWS = 3 * H
WATER_BLUE, WATER_GREEN = (66, 64, 255), (92, 228, 48)


def scene_art(sc, data, sheet, donut_tiles):
    """{"image", "underwater", "dark"} and, if it has them, "steps", "backdrop", "drift", "overlay",
    "donuts", as Stage has them. MissingSheet if a sheet it needs isn't here."""
    return _art(sc, data, sheet, donut_tiles)


def _art(sc, data, sheet, donut_tiles):
    if "image" in sc:  # SMW: over its own background, cut whole
        atlas = sheet(sc["image"])
        # a cell of the atlas: the scene's own 64x32 at its bottom left, and round it
        cw, ch = sc.get("cell") or (LEAST_W, 2 * LEAST_H if "above" in sc else LEAST_H)
        over = ch - LEAST_H

        def cut(xy, w=W):
            x, y = xy[0], xy[1] + over
            out = Image.new("RGBA", (w, H))
            up = min(ABOVE, over)
            out.paste(atlas.crop((x, y - up, x + min(w, cw), y + LEAST_H)), (0, ABOVE - up))
            return out

        fg = from_tiles(sheet(sc["tileset"]), sc, sheet, black=False, see_through=())
        steps = animate(fg, sc["anims"], data["tile_anims"], sheet) if "anims" in sc else None
        art = {
            "image": steps[0] if steps else fg,
            "underwater": sc["underwater"],
            "dark": sc["background"] == "black",
            "see_through": sc.get("see_through", False),
            "backdrop": ([Sprite.from_image(cut(b)) for b in sc["bg"]], sc.get("fps", 0)),
        }
        if steps:
            art["steps"] = ([Sprite.from_image(f) for f in steps], sc["fg_fps"])
        if "drift" in sc:
            band = Image.new("RGBA", (cw * len(sc["drift"]), H))
            for i, xy in enumerate(sc["drift"]):
                band.paste(cut(xy, cw), (i * cw, 0))
            art["drift"] = (Sprite.from_image(band), sc["drift_speed"] * DRIFT_SCALE)
            art["drift_adds"] = sc.get("drift_adds", False)
        if "water" in sc:
            w = sc["water"]
            col = sheet(w["image"]).crop((w["x"], 0, w["x"] + 16, w["rows"]))
            wide = Image.new("RGBA", (W + 16, w["rows"] + 8))
            for x in range(0, W + 16, 16):
                wide.paste(col, (x, 0))
                for y in range(w["rows"], w["rows"] + 8):
                    wide.paste(col.crop((0, w["rows"] - 1, 16, w["rows"])), (x, y))
            art["overlay"] = {**w, "wide": wide}
        return art
    tiles = sheet(sc.get("tileset") or data["tileset"])
    img = from_tiles(tiles, sc, sheet)
    steps = None
    if sc["level"].startswith("SMB3"):
        later = [from_tiles(tiles, sc, sheet, water_step=k) for k in range(1, SMB3_WATER_STEPS)]
        if any(f.tobytes() != img.tobytes() for f in later):
            steps = ([Sprite.from_image(f) for f in [img, *later]], 1 / frames(8))
    return {
        "image": img,
        "underwater": sc["underwater"],
        "dark": sc["background"] == "black",
        "steps": steps,
        "donuts": donut_lifts(sc, donut_tiles),
    }


def from_tiles(tiles, sc, sheet, black=None, see_through=(TILE_CLEAR,), water_step=0):
    """A cell is [x, y] or [x, y, {...}] on the tileset (or the "sheet" it names), 16x16; or (SMW)
    {"fill": [r, g, b]}, or {"parts": [[dx, dy, x, y, {...}], ...]}, 8x8 pieces. black: see-through
    pixels drawn black, not clear (default: the scene's background is black); see_through: the
    see-through colors of a cell that doesn't say. water_step: SMB3's falling water (any 8x8 of a
    cell that's that tile) that many steps on."""
    rows, cols = len(sc["grid"]), len(sc["grid"][0])
    black = sc["background"] == "black" if black is None else black
    default_clear = set(see_through)

    def cut(x, y, size, extra):
        swap = {tuple(map(int, k.split(","))): tuple(v) for k, v in extra.get("swap", {}).items()}
        # "clear": space-separated ("224,163,216 255,204,197")
        clear = (
            {tuple(map(int, c.split(","))) for c in extra["clear"].split()}
            if "clear" in extra
            else default_clear
        )
        source = sheet(extra["sheet"]) if "sheet" in extra else tiles
        tile = source.crop((x, y, x + size, y + size)).convert("RGBA")
        tile.putdata(
            [
                (0, 0, 0, 255 if black else 0)
                if p[:3] in clear
                else (*swap.get(p[:3], p[:3]), p[3])
                for p in pixels(tile)
            ]
        )
        for px, py, color in extra.get("fix", []):
            tile.putpixel((px, py), tuple(color))
        if water_step:
            for qy in range(0, size, 8):
                for qx in range(0, size, 8):
                    q = tile.crop((qx, qy, qx + 8, qy + 8))
                    if _falling_water(q):
                        rows = [q.crop((0, y, 8, y + 1)) for y in range(8)]
                        for y in range(8):
                            tile.paste(rows[(y - 2 * water_step) % 8], (qx, qy + y))
        return tile

    nothing = (0, 0, 0, 255 if black else 0)
    above = min(ABOVE, sc.get("above", 0))
    y0, y1 = sc["dy"] - above, sc["dy"] + LEAST_H
    big = Image.new("RGBA", (cols * 16, rows * 16), nothing)
    for r, line in enumerate(sc["grid"]):
        if (r + 1) * 16 <= y0:
            continue
        for c, cell in enumerate(line):
            if not cell:
                continue
            at = (c * 16, r * 16)
            if isinstance(cell, dict) and "fill" in cell:
                big.paste((*cell["fill"], 255), (*at, at[0] + 16, at[1] + 16))
            elif isinstance(cell, dict):
                for dx, dy, x, y, *extra in cell["parts"]:
                    big.paste(cut(x, y, 8, extra[0] if extra else {}), (at[0] + dx, at[1] + dy))
            else:
                big.paste(cut(cell[0], cell[1], 16, cell[2] if len(cell) > 2 else {}), at)
    out = Image.new("RGBA", (W, H), nothing)
    out.paste(big.crop((sc["dx"], y0, sc["dx"] + W, y1)), (0, ABOVE - above))
    if not ABOVE:  # what the panel's top cuts off: a palm's trunk with no fronds
        for x0, y0, x1, y1 in sc.get("erase", []):
            for x in range(max(x0, 0), min(x1 + 1, W)):
                for y in range(max(y0, 0), min(y1 + 1, H)):
                    if out.getpixel((x, y)) == (0, 0, 0, 255):
                        out.putpixel((x, y), nothing)
    return out


def donut_lifts(sc, tiles):
    """[(x0, x1, y), ...]: the stretches of the panel where the floor is donut lifts (cells of
    `tiles`), and the top row of the tile, in the row he stands on."""
    out = []
    for r, line in enumerate(sc["grid"]):
        y = r * 16 - sc["dy"] + ABOVE
        if not GROUND_Y - 2 <= y <= GROUND_Y:
            continue
        for c, cell in enumerate(line):
            if (
                isinstance(cell, list)
                and tuple(cell[:2]) in tiles
                and "sheet" not in (cell[2] if len(cell) > 2 else {})
            ):
                x0 = c * 16 - sc["dx"]
                # the 64 px scene's own lifts; a wider panel repeats that flooring
                if not -16 < x0 < LEAST_W:
                    continue
                x = x0
                while x < W:
                    if x + 16 > 0:
                        out.append((x, x + 16, y))
                    x += LEAST_W
    return out


def animate(img, anims, table, sheet):
    """anims [[x, y, name], ...] from the scene's "top" (over it, y is negative), each cycling
    through table["frames"][name] ([x, y, w, h] on table["sheet"], table["key"] see-through).
    None if the panel shows none."""
    anims = [
        (x, y + ABOVE, name)
        for x, y, name in anims
        if x < W and y + ABOVE + table["frames"][name][0][3] > 0
    ]
    if not anims:
        return None
    src, key = sheet(table["sheet"]).convert("RGB"), tuple(table["key"])
    cuts = {}
    for name in {a[2] for a in anims}:
        frames = []
        for fx, fy, w, h in table["frames"][name]:
            f = src.crop((fx, fy, fx + w, fy + h)).convert("RGBA")
            f.putdata(keyed_pixels(f, {key}))
            frames.append(f)
        ever = frames[0].getchannel("A")
        for f in frames[1:]:
            ever = ImageChops.lighter(ever, f.getchannel("A"))
        cuts[name] = (frames, ever)
    steps = []
    for step in range(table["steps"]):
        im = img.copy()
        for x, y, name in anims:
            frames, ever = cuts[name]
            f = frames[step % len(frames)]
            im.paste(Image.new("RGBA", f.size, (0, 0, 0, 0)), (x, y), ever)
            im.paste(f, (x, y), f)
        steps.append(im)
    return steps


def water_band(spec, src):
    """(steps, seconds a step): each step a band W + 16 px wide (to start anywhere on the blocks'
    16 px grid) and WATER_ROWS deep, row 0 the top of the wave blocks. spec: the theme's
    "floating_water", cut from src; with none, one step of flat blue under a green line."""
    width = W + 16
    if spec is None:
        band = Image.new("RGBA", (width, WATER_ROWS), (*WATER_BLUE, 255))
        for x in range(width):
            band.putpixel((x, 0), (*WATER_GREEN, 255))
        return [band], 1.0
    body = _cut(src, spec["body"], (16, 16), None).get()
    steps = []
    for xy in spec["wave"]:
        wave = _cut(src, xy, (16, 16), spec["transparent"]).get()
        band = Image.new("RGBA", (width, WATER_ROWS))
        for x in range(0, width, 16):
            band.paste(wave, (x, 0))
            for y in range(16, WATER_ROWS, 16):
                band.paste(body, (x, y))
        steps.append(band)
    return steps, frames(spec.get("step", 8))


def _falling_water(q):
    """Whether an 8x8 piece is SMB3's falling water (at any step: its two colors, in the tile's
    pattern rolled any way down)."""
    px = pixels(q)
    if len(set(px)) != 2:
        return False
    first = {}
    norm = "".join(str(first.setdefault(p, len(first))) for p in px)
    for r in range(8):
        rows = SMB3_FALLING_WATER[-r:] + SMB3_FALLING_WATER[:-r] if r else SMB3_FALLING_WATER
        flat = "".join(rows)
        m = {}
        if norm == "".join(str(m.setdefault(c, len(m))) for c in flat):
            return True
    return False
