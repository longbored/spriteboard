"""The studio's Sheets tab, the places on a map: each stage image's areas (rectangles
saying which level, part, group and facts a scene there has) and the game's level
catalog (spriteboard/mario/levels.py has the shape and how a scene takes its facts). An SMW
map's own background, sky and nudge belong to its image: keys of its entry under "sheets"
(save_map), saved where the areas are.

Saved to games.json (yours, not committed: "to": "mine", the default) or to the repo's
games.example.json ("to": "repo"). Neither file is re-dumped: only the "sheets" (or a
game's "worlds") is written, as text, in the layout the files already have, so the rest
(their comments, the groups' lines) stays as it is.

A stage map's marks (doors, pipe exits, pipes, nets and the Grinder's line) are edited here too,
over the same map. They belong to the map's level entry in spriteboard/sprites/mario.json (the one
whose "sheet" it is, kept by the Scenes tab): save_marks changes only that entry's mark keys, as
text, and nothing else in the file.
"""

import json
import re

import smw  # (tools/smw.py)

from spriteboard.catalog import game_of
from spriteboard.mario.levels import (
    EXAMPLE,
    FACTS,
    LOCAL,
    MAP_FACTS,
    MOTION_KEYS,
    SMW_SKY,
    LevelCatalog,
    image_size,
)
from studio.tabs.files import (
    THEME,
    dump,
    level_object,
    own_sheets,
    read,
    set_member,
    set_path,
    target,
    write,
)

TOGGLES = ("underwater", "slippery", "night", "indoor")  # an area's true / false facts
AREA_KEYS = ("rect", "level", "part", "group", *FACTS)  # in the order they're written
# an image's entry, before its areas, in the order they're written
SHEET_KEYS = ("level", "name", "role", "size", *MAP_FACTS, "motion")


def _area_line(area):
    return json.dumps({k: area[k] for k in AREA_KEYS if k in area})


def _motion_text(motion):
    """A moving part's "motion" as text: its numbers on a line, its "path" (a few points to a line)
    and its "about" on lines of their own."""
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
        if "areas" not in have:  # (yours, saying only the image's own facts)
            rows.append(f"    {json.dumps(sid)}: {{{', '.join(parts)}}}")
            continue
        head = f'    {json.dumps(sid)}: {{{"".join(p + ", " for p in parts)}"areas": ['
        lines = ",\n".join("     " + _area_line(a) for a in have["areas"])
        rows.append(head + ("\n" + lines if have["areas"] else "") + "]}")
    return "{\n" + ",\n".join(rows) + "\n   }" if rows else "{}"


def render_worlds(worlds):
    """A game's "worlds" value, as games.example.json has it."""
    rows = []
    for w in worlds:
        levels = ",\n".join("     " + json.dumps(lv) for lv in w["levels"])
        rows.append(f'    {{"name": {json.dumps(w["name"])}, "levels": [\n{levels}]}}')
    return "[\n" + ",\n".join(rows) + "\n   ]"


# --- the Sheets tab's data ---------------------------------------------------------------


def catalog_state(game, cat=None):
    """The game's levels and groups, for the tab's menus: {"levels": [{"id", "name", "group",
    "world"}], "groups": {id: {"name", "indoor"}}, "worlds": [names]}."""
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
    for lv in json.loads(THEME.read_text())["levels"]:
        if lv.get("sheet") != sheet:
            continue
        scenes = [
            {
                "x": x,
                "top": row[0] if row else lv["top"],
                "lo": lo,
                "hi": hi,
                "opts": sorted(row[1]) if len(row) > 1 else [],
            }
            for x, lo, hi, *row in lv["pieces"]
        ]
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
    """Everything the tab shows of an image: its areas as saved (and where), its real size,
    the entries of mario.json for it (with their scenes), and the game's catalog."""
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
    }
    if game == "SMW":
        info = smw.LEVELS.get(sheet, {})
        out["smw"] = {
            "backgrounds": smw.backgrounds(),
            "skies": smw.SKIES,
            "placeholder": smw.PLACEHOLDER,
            "bg_y": info.get("bg_y", 0),
        }
        out["map"] = map_facts(sheet, cat)
    return out


def map_facts(sheet, cat=None):
    """An SMW map's own {"background", "sky", "bg_shift" (or None), "bg_repeat" (true or None)} as the board resolves them:
    the image's entry in the catalog, else its mario.json level's (older files), else S00 on
    SMW's blue."""
    cat = cat or LevelCatalog()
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


def _clean(area, cat, game, size):
    """An area as the files keep it: its rect inside the image, known level and group, only
    the facts that are set (true or false; the rest inherit)."""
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
    if game == "SMW":
        if area.get("background"):
            if area["background"] not in smw.backgrounds():
                raise ValueError(f"no background {area['background']!r}")
            out["background"] = area["background"]
        if area.get("sky"):
            out["sky"] = [int(c) for c in area["sky"]][:3]
        if area.get("bg_shift"):
            out["bg_shift"] = [int(c) for c in area["bg_shift"]][:2]
        if area.get("bg_repeat") is True and out.get("background"):
            # (only an area with a background of its own: else the map's rule holds)
            out["bg_repeat"] = True
    return out


def save_areas(req):
    """Save an image's areas: {"sheet", "areas": [...], "to": "mine" or "repo"}. The image's
    size is recorded with them. Returns {"ok", "areas", "rebuild" (the built scenes are out of
    date: a background, sky, shift or water changed), "note"}."""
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
    # (the image's own facts: not the areas' to drop)
    keep = {k: mine[k] for k in SHEET_KEYS if k in mine and k != "size"}
    example = own_sheets(EXAMPLE, game).get(sheet, {})
    note = ""
    if (
        to == "mine"
        and areas == example.get("areas", [])
        and (not example or list(size) == example.get("size"))
    ):
        # (the areas are the repo's: nothing of yours to say about them)
        new = keep
    elif to == "repo" and not areas and not keep:
        new = None  # (nothing to say, and nothing to take back)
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
    """Save an SMW map's own background, sky and nudge, the image's entry under "sheets" in
    games.json ("to": "mine", the default) or games.example.json ("repo"):
    {"sheet", "background" (id), "sky" [r, g, b], "bg_shift" [across, down] or null, "bg_repeat" true or null, "to"}. Only the
    "sheets" is rewritten, as text. In yours only what differs from the repo's is kept. Returns {"ok",
    "rebuild" (they changed: the built scenes bake them), "map" (as the board has them now)}."""
    sheet, to = req["sheet"], req.get("to", "mine")
    path = target(to)
    game = game_of(sheet)
    if game != "SMW":
        raise ValueError("only an SMW map has a background")
    cat = LevelCatalog()
    if (cat.sheets.get(sheet) or {}).get("role") == "moving":
        raise ValueError("a moving part of a level has no background of its own")
    background = req.get("background") or "S00"
    if background not in smw.backgrounds():
        raise ValueError(f"no background {background!r}")
    sky = [max(0, min(255, int(c))) for c in req["sky"]][:3]
    if len(sky) != 3:
        raise ValueError("a sky is three numbers")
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
        theirs = example.get(key)
        if to == "mine" and (value == theirs or (value is None and not theirs)):
            entry.pop(key, None)  # (the repo says the same: nothing of yours)
        elif to == "mine" and value is None:
            entry[key] = [0, 0] if key == "bg_shift" else False  # (the repo has it, you don't)
        elif value is None:
            entry.pop(key, None)
        else:
            entry[key] = value
    if entry:
        sheets[sheet] = entry
    else:
        sheets.pop(sheet, None)
    text = set_path(read(path), ["games", game, "sheets"], render_sheets(sheets))
    json.loads(text)  # (still valid)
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
    """Save a sheet's name (a stage image's short label within its level: '(1/3)', 'Sub area'; any other
    sheet's display name: 'Mario & Luigi'), the "name" of its entry under "sheets" in games.json ("to": "mine", the default) or games.example.json ("repo"):
    {"sheet", "name", "to"}. An empty name takes the key out. In yours, a name that's the repo's own
    is not kept. Only the "sheets" is rewritten, as text. Returns {"ok", "name" (as the board has it now)}."""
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
    json.loads(text)  # (still valid)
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
    # (a front part's texture sliding across: px a game frame)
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
    """Save a moving part's motion (clean_motion), the "motion" of its entry under "sheets" in
    games.json ("to": "mine", the default) or games.example.json ("repo"): {"sheet", "motion", "to"}.
    In yours it's kept only if it differs from the repo's. Only the "sheets" is rewritten, as text.
    Returns {"ok", "rebuild" (the built scenes show it: out of date), "motion" (as the board has it now)}."""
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
        entry.pop("motion", None)  # (the repo says the same: nothing of yours)
    else:
        entry["motion"] = motion
    if entry:
        sheets[sheet] = entry
    else:
        sheets.pop(sheet, None)
    text = set_path(read(path), ["games", game, "sheets"], render_sheets(sheets))
    json.loads(text)  # (still valid)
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
    """{sheet ID: the catalog level its whole image is}: its entry in mario.json's "level",
    else the catalog's for the sheet (an image mario.json doesn't list)."""
    cat = cat or LevelCatalog()
    out = {sid: have["level"] for sid, have in cat.sheets.items() if have.get("level")}
    for lv in json.loads(THEME.read_text())["levels"]:
        lid = cat.level_id(lv)
        if lid:
            out[lv["sheet"]] = lid
    return out


# A level's marks on its map (the whole level's, in map px; the scene's x is taken off in Stage):
#   exits        [[kind, x, width], ...]  kind "door" or "pipe"; x the left of its mouth; at the floor
#   pipes        [[x, width], ...]        Wendy's and Lemmy's pipes
#   nets         [[x0, x1, y], ...]       fences to climb; y the mesh's bottom row
#   grinder_line [x0, x1, y]              the line a Grinder rides
EXIT_KINDS = ("door", "pipe")


def clean_marks(marks):
    """The page's marks as mario.json keeps them: {"exits": [...], "pipes": [...], "nets": [...],
    "grinder_line": [x0, x1, y] or None}, whole numbers, a key only for the ones that were sent."""
    out = {}
    if "exits" in marks:
        out["exits"] = []
        for kind, x, w in marks["exits"]:
            if kind not in EXIT_KINDS:
                raise ValueError(f"an exit is a door or a pipe, not {kind!r}")
            out["exits"].append([kind, int(x), max(1, int(w))])
    if "pipes" in marks:
        out["pipes"] = [[int(x), max(1, int(w))] for x, w in marks["pipes"]]
    if "nets" in marks:
        out["nets"] = [
            [min(int(a), int(b)), max(int(a), int(b)), int(y)] for a, b, y in marks["nets"]
        ]
    if "grinder_line" in marks:
        line = marks["grinder_line"]
        out["grinder_line"] = None
        if line:
            a, b, y = (int(v) for v in line)
            out["grinder_line"] = [min(a, b), max(a, b), y]
    return out


MARK_KEYS = ("exits", "pipes", "nets", "grinder_line")


def level_marks(level):
    """A level entry's marks as the page has them: all four keys, [] or None where it has none."""
    return {
        "exits": level.get("exits", []),
        "pipes": level.get("pipes", []),
        "nets": level.get("nets", []),
        "grinder_line": level.get("grinder_line"),
    }


def _member_text(key, value):
    """A level's member `key` as mario.json lays it out (dump: number lists on a line), its
    value's lines indented as a level's members are (3 deep)."""
    body = dump({key: value}).splitlines()[1:-1]
    first = body[0].split(": ", 1)[1]
    return "\n".join([first, *("        " + line for line in body[1:])])


def save_marks(req):
    """Save a map's marks (clean_marks), {"sheet", "marks": {"exits", "pipes", "nets",
    "grinder_line"}}, into the map's level entry of mario.json: only those keys of that entry, as
    text, and only the ones that differ (an empty one is taken out); the rest of the file is as
    it was. A map with no entry there has no level to keep them with: its scenes are picked first
    (the Scenes tab). Returns {"ok", "marks" (as saved), "changed" (the keys written)}."""
    sheet = req["sheet"]
    text = THEME.read_text()
    obj = level_object(text, sheet)
    if obj is None:
        raise ValueError(
            "this map has no scenes yet: pick some for it in the Scenes tab, then its marks can be saved"
        )
    level = next(lv for lv in json.loads(text)["levels"] if lv.get("sheet") == sheet)
    new = clean_marks(req["marks"])
    old = level_marks(level)
    changed = [k for k in MARK_KEYS if k in new and new[k] != old[k]]
    for key in changed:
        text = set_member(text, obj, key, _member_text(key, new[key]) if new[key] else None)
        obj = level_object(text, sheet)  # (an edit moves what follows it)
    if changed:
        write(THEME, text)  # (which checks it still loads)
    after = next(lv for lv in json.loads(text)["levels"] if lv.get("sheet") == sheet)
    return {"ok": True, "marks": level_marks(after), "changed": changed}
