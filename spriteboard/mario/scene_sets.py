"""Which scenes a run uses: a set for this panel's size, the lower rows of a taller set, or
the 64x32 levels. Walk is the 16 px tiles he may stand on."""

from ..panel import LEAST_H, LEAST_W

HERO_W = 16
TILE = 16


def size_key(w, h):
    return f"{int(w)}x{int(h)}"


def parse_key(key):
    w, h = str(key).lower().split("x")
    return int(w), int(h)


def stored_sets(data):
    """{"64x32": levels, ...}: the repo's levels, then any scenes_by_size."""
    out = {size_key(LEAST_W, LEAST_H): data.get("levels") or []}
    for key, levels in (data.get("scenes_by_size") or {}).items():
        out[size_key(*parse_key(key))] = levels
    return out


def foot_top(top, pick_h):
    """The map row 32 px up from a scene's foot: its "top", were it picked on a 32 px panel. The
    board measures every scene from there, whatever size it was picked at."""
    return top + pick_h - LEAST_H


def from_foot(sc):
    """A built scene (scenes.json) measured from its foot_top, as a 64x32 one is: what's higher in
    a taller pick is rows "above" it."""
    down = foot_top(0, (sc.get("pick") or (LEAST_W, LEAST_H))[1])
    if not down:
        return sc
    out = {**sc, "pick": [sc["pick"][0], LEAST_H]}
    for key in ("top", "dy", "above"):
        if key in sc:
            out[key] = sc[key] + down
    if "anims" in sc:
        out["anims"] = [[x, y - down, name] for x, y, name in sc["anims"]]
    if "erase" in sc:
        out["erase"] = [[x0, y0 - down, x1, y1 - down] for x0, y0, x1, y1 in sc["erase"]]
    return out


def levels_for(data, h):
    """(levels, pick_h, larger) for a scene h px tall. larger: the height of the taller set they're
    cropped from, which its built scenes are kept by, else None."""
    sets = {
        ph: levels
        for (pw, ph), levels in ((parse_key(k), v) for k, v in stored_sets(data).items())
        if pw == LEAST_W and levels
    }
    if h in sets:
        return sets[h], h, None
    taller = min((ph for ph in sets if ph > h), default=None)
    if taller:
        return [crop_level(lv, taller, h) for lv in sets[taller]], h, taller
    return data.get("levels") or [], LEAST_H, None


def crop_level(level, pick_h, h):
    """The same level with each piece's lower h rows; what's placed by the panel's rows moves up
    with them."""
    cut = pick_h - h
    out = dict(level)
    if "top" in out:
        out["top"] = out["top"] + cut
    if out.get("surface") is not None:
        out["surface"] = out["surface"] - cut
    out["pieces"] = [
        crop_piece(piece, level.get("top", 0), pick_h, h) for piece in level.get("pieces") or []
    ]
    return out


def walk_hi(w):
    """The rightmost left-edge he can stand on: his 16 px stay on the panel."""
    return int(w) - HERO_W


def snap_tile(v, w):
    """A walk value on the 16 px grid, inside this panel."""
    hi = walk_hi(w)
    return max(0, min(hi, int(round(float(v) / TILE) * TILE)))


def piece_parts(piece, level_top=0):
    """(x, lo, hi, top, opts) of a mario.json piece."""
    x, lo, hi, *row = piece
    if row and isinstance(row[0], dict):
        return x, lo, hi, level_top, dict(row[0])
    top = row[0] if row else level_top
    opts = dict(row[1]) if len(row) > 1 and isinstance(row[1], dict) else {}
    return x, lo, hi, top, opts


def tiles_of(lo, hi, w, walk=None):
    """Left-edge positions he may stand on, each a multiple of 16. walk: those tiles, if the
    floor has a gap; else every tile from lo to hi."""
    hi_max = walk_hi(w)
    if walk:
        tiles = sorted({snap_tile(v, w) for v in walk if isinstance(v, (int, float))})
        tiles = [t for t in tiles if 0 <= t <= hi_max]
        if tiles:
            return tiles
    lo, hi = snap_tile(lo, w), snap_tile(hi, w)
    if hi < lo:
        hi = lo
    return list(range(lo, hi + 1, TILE))


def piece_walk(piece, w, level_top=0):
    """The walk tiles of a piece, on a panel w px wide."""
    _x, lo, hi, _top, opts = piece_parts(piece, level_top)
    return tiles_of(lo, hi, w, opts.get("walk"))


def stretches_of(tiles):
    """[(lo, hi), ...]: each contiguous run of walk tiles, as left-edge bounds."""
    if not tiles:
        return []
    out, start, prev = [], tiles[0], tiles[0]
    for t in tiles[1:]:
        if t == prev + TILE:
            prev = t
            continue
        out.append((start, prev))
        start = prev = t
    out.append((start, prev))
    return out


def walk_gap(tiles):
    """The walk list to store, or None if the tiles are one stretch (lo/hi are enough)."""
    if not tiles:
        return None
    return None if tiles == list(range(tiles[0], tiles[-1] + 1, TILE)) else list(tiles)


def with_walk(opts, tiles):
    """opts with "walk" set only when the floor has a gap."""
    opts = dict(opts)
    gap = walk_gap(tiles)
    if gap:
        opts["walk"] = gap
    else:
        opts.pop("walk", None)
    return opts


def crop_piece(piece, level_top, pick_h, h):
    """The piece's lower h rows."""
    x, lo, hi, top, opts = piece_parts(piece, level_top)
    cut = pick_h - h
    if opts.get("surface") is not None:
        opts["surface"] = opts["surface"] - cut
    if opts.get("props"):
        opts["props"] = [[name, px, py - cut] for name, px, py in opts["props"]]
    return [x, lo, hi, top + cut, opts] if opts else [x, lo, hi, top + cut]


def all_levels(data):
    """Every stored set's levels, for the build."""
    seen, out = set(), []
    for key, levels in stored_sets(data).items():
        for lv in levels:
            mark = (key, lv.get("sheet"), lv.get("name"))
            if mark not in seen:
                seen.add(mark)
                out.append({**lv, "_pick": list(parse_key(key))})
    return out
