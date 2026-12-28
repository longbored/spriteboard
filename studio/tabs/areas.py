"""The studio's Sheets tab, the places on a map: each stage image's areas and the game's level
catalog (docs/DATA.md has the shape), plus an SMW map's own background, sky and
nudge (its entry under "sheets") and a stage map's marks.

Saved to games.json (yours, not committed: "to": "mine", the default) or the repo's
games.example.json ("to": "repo"). Neither file is re-dumped: only the "sheets" (or a game's
"worlds") is written, as text, so the file's comments stay. save_marks changes only the mark
keys of the map's level entries in mario.json, as text.
"""

import json
import re

import smw

from spriteboard.catalog import game_of
from spriteboard.mario.levels import (
    EXAMPLE,
    FACTS,
    LOCAL,
    MAP_FACTS,
    MOTION_KEYS,
    SKIES,
    SMW_SKY,
    LevelCatalog,
    image_colors,
    image_size,
    known_marks,
)
from spriteboard.mario.scene_sets import piece_parts, piece_walk, size_key
from spriteboard.mario.stage import EXITS
from spriteboard.mario.tracks import is_loop, is_track
from spriteboard.panel import LEAST_H, LEAST_W
from spriteboard.scene import H, W
from studio.tabs.files import (
    THEME,
    dump,
    level_objects,
    own_sheets,
    read,
    set_member,
    set_path,
    target,
    write,
)

TOGGLES = ("underwater", "slippery", "night", "indoor")  # an area's true / false facts
AREA_KEYS = ("rect", "level", "part", "group", *FACTS)  # in the order they're written
SHEET_KEYS = ("level", "name", "role", "size", *MAP_FACTS, "motion", "in_front")


def _area_line(area):
    return json.dumps({k: area[k] for k in AREA_KEYS if k in area})


def _motion_text(motion):
    pad = " " * 7
    keys = [k for k in MOTION_KEYS if k in motion]
    plain = [
        f"{json.dumps(k)}: {json.dumps(motion[k], ensure_ascii=False)}"
        for k in keys
        if k not in ("path", "about")
    ]
    lines = [", ".join(plain)]
    if "path" in motion:
        pts = [json.dumps(p) for p in motion["path"]]
        rows = [", ".join(pts[i : i + 6]) for i in range(0, len(pts), 6)]
        lines.append('"path": [' + (",\n" + pad + " ").join(rows) + "]")
    if "about" in motion:
        lines.append(f'"about": {json.dumps(motion["about"], ensure_ascii=False)}')
    return "{" + (",\n" + pad).join(lines) + "}"


def render_sheets(sheets):
    """The "sheets" value, as the files have it: a sheet to a line, its areas a line each."""

    def natural(s):
        return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", s)]

    rows = []
    for sid in sorted(sheets, key=natural):
        have = sheets[sid]
        keys = [k for k in SHEET_KEYS if k in have] + [
            k for k in have if k not in SHEET_KEYS and k not in ("areas", "from")
        ]
        parts = [
            f'"motion": {_motion_text(have[k])}'
            if k == "motion"
            else f"{json.dumps(k)}: {json.dumps(have[k], ensure_ascii=False)}"
            for k in keys
        ]
        if "areas" not in have:  # yours, saying only the image's own facts
            rows.append(f"    {json.dumps(sid)}: {{{', '.join(parts)}}}")
            continue
        head = f'    {json.dumps(sid)}: {{{"".join(p + ", " for p in parts)}"areas": ['
        lines = ",\n".join("     " + _area_line(a) for a in have["areas"])
        rows.append(head + ("\n" + lines if have["areas"] else "") + "]}")
    return "{\n" + ",\n".join(rows) + "\n   }" if rows else "{}"


def render_worlds(worlds):
    rows = []
    for w in worlds:
        levels = ",\n".join("     " + json.dumps(lv) for lv in w["levels"])
        rows.append(f'    {{"name": {json.dumps(w["name"])}, "levels": [\n{levels}]}}')
    return "[\n" + ",\n".join(rows) + "\n   ]"


# --- the Sheets tab's data ---------------------------------------------------------------


def catalog_state(game, cat=None):
    cat = cat or LevelCatalog()
    spec = cat.games.get(game, {"groups": {}, "worlds": []})
    return {
        "levels": [dict(lv, world=w["name"]) for w in spec["worlds"] for lv in w["levels"]],
        "groups": {
            g: {"name": v.get("name", g), "indoor": bool(v.get("indoor"))}
            for g, v in spec["groups"].items()
        },
        "worlds": [w["name"] for w in spec["worlds"]],
    }


def mario_levels(sheet, cat=None):
    """The entries of mario.json for this image: [{"name", "level", "group", the facts, "scenes"}]
    (its level: its own, else the catalog's for the image)."""
    cat = cat or LevelCatalog()
    out = []
    theme = json.loads(THEME.read_text())
    levels = (
        theme.get("levels") or []
        if (W, H) == (LEAST_W, LEAST_H)
        else (theme.get("scenes_by_size") or {}).get(size_key(W, H)) or []
    )
    for lv in levels:
        if lv.get("sheet") != sheet:
            continue
        scenes = []
        for piece in lv["pieces"]:
            x, _lo, _hi, top, opts = piece_parts(piece, lv["top"])
            walk = piece_walk(piece, W, lv["top"])
            scenes.append(
                {
                    "x": x,
                    "top": top,
                    "lo": walk[0],
                    "hi": walk[-1],
                    "walk": walk,
                    "opts": sorted(opts),
                }
            )
        out.append(
            {
                "name": lv.get("name"),
                "level": cat.level_id(lv),
                "group": lv.get("group"),
                "scenes": scenes,
                "marks": level_marks(lv),
                **{k: lv[k] for k in (*FACTS, "outlines") if k in lv},
            }
        )
    return out


def areas_state(sheet):
    """Everything the tab shows of an image: its areas as saved (and where), its real size, the
    entries of mario.json for it (with their scenes), and the game's catalog."""
    game = game_of(sheet)
    cat = LevelCatalog()
    have = cat.sheets.get(sheet) or {}
    size = image_size(sheet)
    out = {
        "id": sheet,
        "game": game,
        "size": list(size) if size else None,
        "saved_size": have.get("size"),
        "from": have.get("from"),
        "areas": have.get("areas", []),
        "role": have.get("role"),
        "name": have.get("name", ""),
        "mismatch": bool(size and have.get("size") and tuple(have["size"]) != size),
        "levels": mario_levels(sheet, cat),
        "catalog": catalog_state(game, cat),
        "known": {**level_marks({}), **known_marks().get(sheet, {})},
        "marks": sheet_marks(json.loads(THEME.read_text()), sheet),
    }
    if game == "SMW":
        info = smw.LEVELS.get(sheet, {})
        out["smw"] = {
            "backgrounds": smw.backgrounds(),
            "skies": smw.SKIES,
            "placeholder": smw.PLACEHOLDER,
            "bg_y": info.get("bg_y", 0),
            "front": smw.front_layer(sheet),
        }
    if game == "SMW" or (game in SKIES and "/stages/" in sheet and have.get("role") != "moving"):
        out["map"] = map_facts(sheet, cat)
    return out


def map_facts(sheet, cat=None):
    """An SMW map's {"background", "sky", "bg_shift" (or None), "bg_repeat" (true or None)} as
    the board resolves them: the catalog's entry, else its mario.json level's, else S00 on
    SMW's blue. An SMB1 or SMB3 map's {"sky"}, None till it's given one."""
    cat = cat or LevelCatalog()
    if game_of(sheet) != "SMW":
        return {"sky": cat.map_facts(sheet).get("sky")}
    have, old = cat.map_facts(sheet), next(iter(mario_levels(sheet, cat)), {})
    out = {
        key: have[key] if key in have else old.get(key, default)
        for key, default in (
            ("background", "S00"),
            ("sky", list(SMW_SKY)),
            ("bg_shift", None),
            ("bg_repeat", None),
        )
    }
    out["bg_repeat"] = True if out["bg_repeat"] else None
    return out


def _fact_key(areas):
    """What a rebuild of the scenes would see in some areas: where, and the facts the build uses."""
    return sorted(
        json.dumps(
            [
                a["rect"],
                a.get("background"),
                a.get("sky"),
                a.get("bg_shift"),
                a.get("bg_repeat"),
                a.get("underwater"),
            ]
        )
        for a in areas
    )


def clean_sky(sky):
    sky = [max(0, min(255, int(c))) for c in sky]
    if len(sky) != 3:
        raise ValueError("a sky is three numbers")
    return sky


def first_sky(sheet, sky):
    """Give a map its sky, in the repo's catalog, if it has none yet (its first scenes picked)."""
    if LevelCatalog().map_facts(sheet).get("sky"):
        return
    game = game_of(sheet)
    sheets = own_sheets(EXAMPLE, game)
    sheets[sheet] = {**sheets.get(sheet, {}), "sky": clean_sky(sky)}
    write(EXAMPLE, set_path(read(EXAMPLE), ["games", game, "sheets"], render_sheets(sheets)))


def _clean(area, cat, game, size):
    """An area as the files keep it: its rect inside the image, known level and group, only the
    facts that are set (true or false; the rest inherit)."""
    x, y, w, h = (int(v) for v in area["rect"])
    if size:
        x0, y0 = max(0, x), max(0, y)
        w, h = min(x + w, size[0]) - x0, min(y + h, size[1]) - y0
        x, y = x0, y0
    if w < 1 or h < 1:
        raise ValueError("an area is outside the image")
    out = {"rect": [x, y, w, h]}
    spec = cat.games.get(game, {"groups": {}})
    if area.get("level"):
        if cat.levels.get(area["level"], (None,))[0] != game:
            raise ValueError(f"no {game} level {area['level']!r} in the catalog")
        out["level"] = area["level"]
    if area.get("part"):
        out["part"] = str(area["part"]).strip()
    if area.get("group"):
        if area["group"] not in spec["groups"]:
            raise ValueError(f"no {game} group {area['group']!r} in the catalog")
        out["group"] = area["group"]
    for key in TOGGLES:
        if isinstance(area.get(key), bool):
            out[key] = area[key]
    if area.get("sky"):
        out["sky"] = clean_sky(area["sky"])
    if game == "SMW":
        if area.get("background"):
            if area["background"] not in smw.backgrounds():
                raise ValueError(f"no background {area['background']!r}")
            out["background"] = area["background"]
        if area.get("bg_shift"):
            out["bg_shift"] = [int(c) for c in area["bg_shift"]][:2]
        if area.get("bg_repeat") is True and out.get("background"):
            out["bg_repeat"] = True
    return out


def save_areas(req):
    """Save an image's areas: {"sheet", "areas": [...], "to": "mine" or "repo"}. The image's size is
    recorded with them."""
    sheet, to = req["sheet"], req.get("to", "mine")
    path = target(to)
    game = game_of(sheet)
    size = image_size(sheet) or (tuple(req["size"]) if req.get("size") else None)
    if size is None:
        raise ValueError(f"{sheet} isn't here to take its size from")
    cat = LevelCatalog()
    areas = [_clean(a, cat, game, size) for a in req.get("areas", [])]
    before = cat.areas(sheet)
    sheets = own_sheets(path, game)
    other = own_sheets(EXAMPLE if to == "mine" else LOCAL, game)
    mine = sheets.get(sheet, {})
    keep = {k: mine[k] for k in SHEET_KEYS if k in mine and k != "size"}
    example = own_sheets(EXAMPLE, game).get(sheet, {})
    note = ""
    if (
        to == "mine"
        and areas == example.get("areas", [])
        and (not example or list(size) == example.get("size"))
    ):
        new = keep
    elif to == "repo" and not areas and not keep:
        new = None
    else:
        new = {**keep, "size": list(size), "areas": areas}
    if new:
        sheets[sheet] = new
    else:
        sheets.pop(sheet, None)
    if to == "repo" and sheet in other and "areas" in other[sheet]:
        note = "Your games.json has areas for this image too, and they're read over these."
    path.write_text(set_path(read(path), ["games", game, "sheets"], render_sheets(sheets)))
    after = LevelCatalog().areas(sheet)
    return {
        "ok": True,
        "areas": after,
        "note": note,
        "rebuild": _fact_key(before) != _fact_key(after),
    }


def save_map(req):
    """Save what's behind a map: {"sheet", "sky", "to"}, and SMW's "background", "bg_shift" and
    "bg_repeat"."""
    sheet, to = req["sheet"], req.get("to", "mine")
    path = target(to)
    game = game_of(sheet)
    if game not in SKIES:
        raise ValueError(f"{sheet!r} is no game's map")
    cat = LevelCatalog()
    if (cat.sheets.get(sheet) or {}).get("role") == "moving":
        raise ValueError("a moving part of a level has no background of its own")
    background = req.get("background") or "S00"
    if background not in smw.backgrounds():
        raise ValueError(f"no background {background!r}")
    sky = clean_sky(req["sky"])
    if game != "SMW" and image_size(sheet) and tuple(sky) not in image_colors(sheet):
        raise ValueError(f"no pixel of this map is {', '.join(map(str, sky))}: pick its open sky")
    shift = [int(c) for c in req["bg_shift"]][:2] if req.get("bg_shift") else None
    if shift and (len(shift) != 2 or shift == [0, 0]):
        shift = None
    repeat = True if req.get("bg_repeat") else None
    before = map_facts(sheet, cat)
    sheets = own_sheets(path, game)
    example = own_sheets(EXAMPLE, game).get(sheet, {})
    entry = dict(sheets.get(sheet) or {})
    size = image_size(sheet)
    if not entry and to == "repo":
        entry = {"size": list(size), "areas": []} if size else {}
    for key, value in (
        ("background", background),
        ("sky", sky),
        ("bg_shift", shift),
        ("bg_repeat", repeat),
    ):
        if game != "SMW" and key != "sky":
            continue
        theirs = example.get(key)
        if to == "mine" and (value == theirs or (value is None and not theirs)):
            entry.pop(key, None)
        elif to == "mine" and value is None:
            entry[key] = [0, 0] if key == "bg_shift" else False  # the repo has it, you don't
        elif value is None:
            entry.pop(key, None)
        else:
            entry[key] = value
    if entry:
        sheets[sheet] = entry
    else:
        sheets.pop(sheet, None)
    text = set_path(read(path), ["games", game, "sheets"], render_sheets(sheets))
    json.loads(text)
    path.write_text(text)
    after = map_facts(sheet, LevelCatalog())
    other = own_sheets(EXAMPLE if to == "mine" else LOCAL, game).get(sheet, {})
    note = (
        "Your games.json has its own for this image too, and it's read over these."
        if to == "repo" and any(k in other for k in MAP_FACTS)
        else ""
    )
    return {"ok": True, "rebuild": before != after, "map": after, "note": note}


def save_name(req):
    sheet, to = req["sheet"], req.get("to", "mine")
    path = target(to)
    game = game_of(sheet)
    if game == "other":
        raise ValueError(f"{sheet!r} is no game's sheet")
    name = " ".join(str(req.get("name") or "").split())
    sheets = own_sheets(path, game)
    theirs = own_sheets(EXAMPLE, game).get(sheet, {}).get("name")
    entry = dict(sheets.get(sheet) or {})
    if not name or (to == "mine" and name == theirs):
        entry.pop("name", None)
    else:
        entry["name"] = name
    if entry:
        sheets[sheet] = entry
    else:
        sheets.pop(sheet, None)
    text = set_path(read(path), ["games", game, "sheets"], render_sheets(sheets))
    json.loads(text)
    path.write_text(text)
    return {"ok": True, "name": (LevelCatalog().sheets.get(sheet) or {}).get("name", "")}


KINDS = ("slide", "tide", "still")


def clean_motion(motion, cat, sheet):
    """A moving part's "motion" as the files keep it (levels.py), or ValueError: its map ("of": a
    stage map of this game, the part's own size), "kind", "layer", for a part that moves its "axis"
    and "range" [min, max] (min <= max) with "start" inside it, an optional "path" ([[camera x,
    offset], ...], by camera x), an optional "drift" (px a game frame its texture slides across, a
    front part's) and its "about"."""
    game = game_of(sheet)
    of = motion.get("of")
    if (
        of not in cat.sheets
        or game_of(of) != game
        or (cat.sheets[of].get("role") == "moving")
        or of == sheet
    ):
        raise ValueError(f"{of!r} isn't a map of {game}")
    out = {"of": of}
    kind = motion.get("kind")
    if kind not in KINDS:
        raise ValueError('kind is "slide", "tide" or "still"')
    out["kind"] = kind
    if motion.get("layer") not in ("behind", "front"):
        raise ValueError('layer is "behind" or "front"')
    out["layer"] = motion["layer"]
    if kind != "still":
        if motion.get("axis") not in ("x", "y"):
            raise ValueError('axis is "x" or "y"')
        out["axis"] = motion["axis"]
        try:
            lo, hi = (int(v) for v in motion["range"])
            start = int(motion.get("start", 0))
        except (KeyError, TypeError, ValueError):
            raise ValueError("range is two numbers, and start a number") from None
        if lo > hi:
            raise ValueError("the range's smallest offset is more than its largest")
        if not lo <= start <= hi:
            raise ValueError("start is outside the range")
        out["range"], out["start"] = [lo, hi], start
        if motion.get("path"):
            try:
                path = [[int(a), int(b)] for a, b in motion["path"]]
            except (TypeError, ValueError):
                raise ValueError("path is a list of [camera x, offset]") from None
            if sorted(p[0] for p in path) != [p[0] for p in path] or len(
                {p[0] for p in path}
            ) != len(path):
                raise ValueError("path goes by camera x, each once, in order")
            out["path"] = path
    if motion.get("drift") not in (None, "", 0):
        try:
            drift = float(motion["drift"])
        except (TypeError, ValueError):
            raise ValueError("drift is a number of px a game frame (-1: left)") from None
        out["drift"] = int(drift) if drift == int(drift) else drift
    out["about"] = " ".join(str(motion.get("about") or "").split())
    if not out["about"]:
        out.pop("about")
    return out


def save_motion(req):
    sheet, to = req["sheet"], req.get("to", "mine")
    path = target(to)
    game = game_of(sheet)
    cat = LevelCatalog()
    if (cat.sheets.get(sheet) or {}).get("role") != "moving":
        raise ValueError(f"{sheet!r} isn't a moving part of a level")
    motion = clean_motion(req["motion"], cat, sheet)
    before = (cat.sheets[sheet] or {}).get("motion")
    sheets = own_sheets(path, game)
    example = own_sheets(EXAMPLE, game).get(sheet, {})
    entry = dict(sheets.get(sheet) or {})
    if not entry and to == "repo":
        size = image_size(sheet)
        entry = {"role": "moving", "size": list(size), "areas": []} if size else {"role": "moving"}
    if to == "mine" and motion == example.get("motion"):
        entry.pop("motion", None)
    else:
        entry["motion"] = motion
    if entry:
        sheets[sheet] = entry
    else:
        sheets.pop(sheet, None)
    text = set_path(read(path), ["games", game, "sheets"], render_sheets(sheets))
    json.loads(text)
    path.write_text(text)
    after = (LevelCatalog().sheets.get(sheet) or {}).get("motion")
    other = own_sheets(EXAMPLE if to == "mine" else LOCAL, game).get(sheet, {})
    note = (
        "Your games.json has its own motion for this part too, and it's read over this."
        if to == "repo" and "motion" in other
        else ""
    )
    return {"ok": True, "rebuild": before != after, "motion": after, "note": note}


def sheet_levels(cat=None):
    """{sheet ID: the catalog level its whole image is}: its entry in mario.json's "level", else the
    catalog's for the sheet (an image mario.json doesn't list)."""
    cat = cat or LevelCatalog()
    out = {sid: have["level"] for sid, have in cat.sheets.items() if have.get("level")}
    for lv in json.loads(THEME.read_text())["levels"]:
        lid = cat.level_id(lv)
        if lid:
            out[lv["sheet"]] = lid
    return out


# A level's marks on its map (the whole level's, in map px; the scene's x is taken off in Stage):
# added to the map's own (marks.json):
#   exits     [[kind, x, y], ...]      doors and pipes: kind one of EXITS; its left, and the floor
#                                      he leaves from
#   nets      [[x0, x1, y, tall], ...] fences to climb; y the mesh's bottom row
#   net_doors [[x, y], ...]            the swivel doors in them, each one's top left
#   lines     [[x0, x1, y], ...]       guides a Grinder or Fuzzy rides; or, of any shape, the points
#                                      one goes through, [[x, y], [x, y, 1], ...] (1: a rounded corner)
MARK_KEYS = ("exits", "nets", "net_doors", "lines")


def clean_marks(marks):
    """The page's marks as mario.json keeps them, whole numbers, a key only for the ones that were
    sent."""
    out = {key: [] for key in MARK_KEYS if key in marks}
    for kind, x, y in marks.get("exits", ()):
        if kind not in EXITS:
            raise ValueError(f"an exit is a door or a pipe, not {kind!r}")
        out["exits"].append([kind, int(x), int(y)])
    for a, b, y, tall in marks.get("nets", ()):
        a, b = sorted((int(a), int(b)))
        out["nets"].append([a, b, int(y), max(1, int(tall))])
    for x, y in marks.get("net_doors", ()):
        out["net_doors"].append([int(x), int(y)])
    for line in marks.get("lines", ()):
        if is_track(line):
            out["lines"].append(clean_track(line))
            continue
        a, b, y = line
        out["lines"].append([*sorted((int(a), int(b))), int(y)])
    return out


def clean_track(points):
    """A track's points, whole numbers, less any on top of the one before; rounded only where there's
    a corner (not at its ends, but where a loop starts)."""
    out = []
    for x, y, *bent in points:
        if not out or [int(x), int(y)] != out[-1][:2]:
            out.append([int(x), int(y), *([1] if bent and bent[0] else [])])
    if len(out) < 2:
        raise ValueError("a track needs at least two points")
    out[0], out[-1] = out[0] if is_loop(out) else out[0][:2], out[-1][:2]
    return out


def level_marks(level):
    return {key: level.get(key, []) for key in MARK_KEYS}


def sheet_entries(theme, sheet):
    """Every mario.json level for this map: the 64×32 set, then each scenes_by_size set."""
    out = [lv for lv in theme.get("levels") or [] if lv.get("sheet") == sheet]
    for levels in (theme.get("scenes_by_size") or {}).values():
        out.extend(lv for lv in levels or [] if lv.get("sheet") == sheet)
    return out


def sheet_marks(theme, sheet):
    """The marks added to this map, or None if it has no scenes in any size set. Prefer an
    entry that already has some: a later size's new level may not have copied them yet."""
    entries = sheet_entries(theme, sheet)
    if not entries:
        return None
    for lv in entries:
        marks = level_marks(lv)
        if any(marks.values()):
            return marks
    return level_marks(entries[0])


def _member_text(key, value, pad=12):
    """A level's member `key` as mario.json lays it out (dump: number lists on a line), its value's
    lines indented as that level's members are (pad spaces)."""
    body = dump({key: value}).splitlines()[1:-1]
    first = body[0].split(": ", 1)[1]
    lines = [first]
    for line in body[1:]:
        n = len(line) - len(line.lstrip(" "))
        lines.append(" " * (pad + n - 4) + line.lstrip(" "))
    return "\n".join(lines)


def _level_pad(text, obj):
    """How far a level object's members are indented."""
    line = text.rfind("\n", 0, obj) + 1
    return obj - line + 4


def save_marks(req):
    """Save a map's marks (clean_marks), {"sheet", "marks": {...}}: only the keys that differ. Written
    to every size set that has this map. A map with no level entry in mario.json has none to keep
    them with: pick its scenes first (Scenes tab)."""
    sheet = req["sheet"]
    text = THEME.read_text()
    if not level_objects(text, sheet):
        raise ValueError(
            "this map has no scenes yet: pick some for it in the Scenes tab, then its marks can be saved"
        )
    theme = json.loads(text)
    new = clean_marks(req["marks"])
    entries = sheet_entries(theme, sheet)
    changed = [k for k in MARK_KEYS if k in new and any(lv.get(k, []) != new[k] for lv in entries)]
    for key in changed:
        for obj in reversed(level_objects(text, sheet)):
            value = _member_text(key, new[key], _level_pad(text, obj)) if new[key] else None
            text = set_member(text, obj, key, value)
    if changed:
        write(THEME, text)
    theme = json.loads(text)
    return {"ok": True, "marks": sheet_marks(theme, sheet), "changed": changed}
