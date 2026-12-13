"""The studio's Sheets tab, the places on a map: each stage image's areas (rectangles
saying which level, part, group and facts a scene there has) and the game's level
catalog (spriteboard/mario/levels.py has the shape and how a scene takes its facts).

Saved to levels.json (yours, not committed: "to": "mine", the default) or to the repo's
levels.example.json ("to": "repo"). Neither file is re-dumped: only the "sheets" (or a
game's "worlds") is written, as text, in the layout the files already have, so the rest
(their comments, the groups' lines) stays as it is.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import smw  # noqa: E402
from spriteboard.catalog import game_of  # noqa: E402
from spriteboard.mario.levels import EXAMPLE, FACTS, LOCAL, LevelCatalog, image_size  # noqa: E402

THEME = ROOT / "spriteboard" / "sprites" / "mario.json"
TOGGLES = ("underwater", "slippery", "night", "indoor")      # an area's true / false facts
AREA_KEYS = ("rect", "level", "part", "group", *FACTS)       # in the order they're written


def target(to):
    """The file a save goes to: levels.json ("mine") or levels.example.json ("repo")."""
    if to not in ("mine", "repo"):
        raise ValueError('save "to" is "mine" (levels.json) or "repo"')
    return LOCAL if to == "mine" else EXAMPLE


# --- editing the files as text -----------------------------------------------------------

def _string_end(t, i):
    """The index after the string that starts at t[i]."""
    i += 1
    while t[i] != '"':
        i += 2 if t[i] == "\\" else 1
    return i + 1


def _skip(t, i):
    """The index after the JSON value that starts at t[i]."""
    if t[i] == '"':
        return _string_end(t, i)
    if t[i] in "{[":
        depth = 0
        while True:
            c = t[i]
            if c == '"':
                i = _string_end(t, i)
                continue
            depth += c in "{[" and 1 or c in "}]" and -1 or 0
            i += 1
            if depth == 0:
                return i
    while t[i] not in ",}] \n\t\r":
        i += 1
    return i


def _members(t, start):
    """[(key, value start, value end)] of the object that starts at t[start], and the
    index of its closing brace."""
    out, i = [], start + 1
    while True:
        while t[i] in " \n\t\r,":
            i += 1
        if t[i] == "}":
            return out, i
        k_end = _string_end(t, i)
        key = json.loads(t[i:k_end])
        i = k_end
        while t[i] in " \n\t\r:":
            i += 1
        end = _skip(t, i)
        out.append((key, i, end))
        i = end


def _wrapped(keys, value, depth):
    """The member "k1": {"k2": {... "kn": value}} (the layout of the files, a space deeper each time)."""
    pad = " " * (depth + 1)
    if len(keys) == 1:
        return f'{pad}"{keys[0]}": {value}'
    return f'{pad}"{keys[0]}": {{\n{_wrapped(keys[1:], value, depth + 1)}\n{pad}}}'


def set_path(text, path, value):
    """The file's text with the value at path (["games", "SMW", "sheets"]) set to `value`
    (JSON text), added where it isn't there. Nothing else in the text changes."""
    obj, depth = text.index("{"), 0
    for n, key in enumerate(path):
        members, close = _members(text, obj)
        found = next((m for m in members if m[0] == key), None)
        if found is None:
            member = _wrapped(path[n:], value, depth)
            if members:
                at = members[-1][2]
                return text[:at] + ",\n" + member + text[at:]
            return text[:obj + 1] + "\n" + member + "\n" + " " * depth + text[close:]
        if n == len(path) - 1:
            return text[:found[1]] + value + text[found[2]:]
        obj, depth = found[1], depth + 1
    return text


def _area_line(area):
    return json.dumps({k: area[k] for k in AREA_KEYS if k in area})


def render_sheets(sheets):
    """The "sheets" value, as the files have it: a sheet to a line, its areas a line each."""
    def natural(s):
        return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", s)]
    rows = []
    for sid in sorted(sheets, key=natural):
        areas = sheets[sid].get("areas", [])
        head = f'    {json.dumps(sid)}: {{"size": {json.dumps(sheets[sid]["size"])}, "areas": ['
        lines = ",\n".join("     " + _area_line(a) for a in areas)
        rows.append(head + ("\n" + lines if areas else "") + "]}")
    return "{\n" + ",\n".join(rows) + "\n   }" if rows else "{}"


def render_worlds(worlds):
    """A game's "worlds" value, as levels.example.json has it."""
    rows = []
    for w in worlds:
        levels = ",\n".join("     " + json.dumps(lv) for lv in w["levels"])
        rows.append(f'    {{"name": {json.dumps(w["name"])}, "levels": [\n{levels}]}}')
    return "[\n" + ",\n".join(rows) + "\n   ]"


def _read(path):
    return Path(path).read_text() if Path(path).exists() else "{}\n"


def _own_sheets(path, game):
    """What a file says under games / game / sheets, as it is."""
    return json.loads(_read(path)).get("games", {}).get(game, {}).get("sheets", {})


# --- the Sheets tab's data ---------------------------------------------------------------

def catalog_state(game, cat=None):
    """The game's levels and groups, for the tab's menus: {"levels": [{"id", "name", "group",
    "world"}], "groups": {id: {"name", "indoor"}}, "worlds": [names]}."""
    cat = cat or LevelCatalog()
    spec = cat.games.get(game, {"groups": {}, "worlds": []})
    return {"levels": [dict(lv, world=w["name"]) for w in spec["worlds"] for lv in w["levels"]],
            "groups": {g: {"name": v.get("name", g), "indoor": bool(v.get("indoor"))} for g, v in spec["groups"].items()},
            "worlds": [w["name"] for w in spec["worlds"]]}


def mario_levels(sheet):
    """The entries of mario.json for this image: [{"name", "level", "group", the facts, "scenes"}]."""
    out = []
    for lv in json.loads(THEME.read_text())["levels"]:
        if lv.get("sheet") != sheet:
            continue
        scenes = [{"x": x, "top": row[0] if row else lv["top"], "lo": lo, "hi": hi,
                   "opts": sorted(row[1]) if len(row) > 1 else []} for x, lo, hi, *row in lv["pieces"]]
        out.append({"name": lv.get("name"), "level": lv.get("level"), "group": lv.get("group"), "scenes": scenes,
                    **{k: lv[k] for k in (*FACTS, "outlines") if k in lv}})
    return out


def areas_state(sheet):
    """Everything the tab shows of an image: its areas as saved (and where), its real size,
    the entries of mario.json for it (with their scenes), and the game's catalog."""
    game = game_of(sheet)
    cat = LevelCatalog()
    have = cat.sheets.get(sheet) or {}
    size = image_size(sheet)
    out = {"id": sheet, "game": game, "size": list(size) if size else None, "saved_size": have.get("size"),
           "from": have.get("from"), "areas": have.get("areas", []),
           "mismatch": bool(size and have.get("size") and tuple(have["size"]) != size),
           "levels": mario_levels(sheet), "catalog": catalog_state(game, cat)}
    if game == "SMW":
        info = smw.LEVELS.get(sheet, {})
        out["smw"] = {"backgrounds": smw.backgrounds(), "skies": smw.SKIES, "placeholder": smw.PLACEHOLDER,
                      "bg_y": info.get("bg_y", 0)}
    return out


def _fact_key(areas):
    """What a rebuild of the scenes would see in some areas: where, and the facts the build uses."""
    return sorted(json.dumps([a["rect"], a.get("background"), a.get("sky"), a.get("bg_shift"), a.get("underwater")])
                  for a in areas)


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
    sheets = _own_sheets(path, game)
    other = _own_sheets(EXAMPLE if to == "mine" else LOCAL, game)
    note = ""
    if not areas and (to == "repo" or sheet not in _own_sheets(EXAMPLE, game)):
        sheets.pop(sheet, None)                 # (nothing to say, and nothing to take back)
    elif to == "mine" and areas == _own_sheets(EXAMPLE, game).get(sheet, {}).get("areas") and \
            list(size) == _own_sheets(EXAMPLE, game).get(sheet, {}).get("size"):
        sheets.pop(sheet, None)                 # (the same as the repo's: nothing of yours)
    else:
        sheets[sheet] = {"size": list(size), "areas": areas}
    if to == "repo" and sheet in other:
        note = "Your levels.json has areas for this image too, and they're read over these."
    path.write_text(set_path(_read(path), ["games", game, "sheets"], render_sheets(sheets)))
    after = LevelCatalog().areas(sheet)
    return {"ok": True, "areas": after, "note": note, "rebuild": _fact_key(before) != _fact_key(after)}


def save_levels(req):
    """Save changes to a game's levels: {"game", "levels": [{"id", "name", "group", "world"}], "to"}:
    each one is added, or changes the catalog's level of that id (its name, group, world)."""
    game, to, changes = req["game"], req.get("to", "mine"), req["levels"]
    path = target(to)
    cat = LevelCatalog()
    groups = cat.games.get(game, {"groups": {}})["groups"]
    for c in changes:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", c.get("id", "")) or not c.get("name", "").strip() or not c.get("world", "").strip():
            raise ValueError("a level needs an id (lowercase letters, digits, dashes), a name and a world")
        if c.get("group") and c["group"] not in groups:
            raise ValueError(f"no {game} group {c['group']!r}")
        if c["id"] in cat.levels and cat.levels[c["id"]][0] != game:
            raise ValueError(f"{c['id']} is a level of another game")
    own = json.loads(_read(path)).get("games", {}).get(game, {}).get("worlds", [])
    worlds = own
    for c in changes:
        new = {"id": c["id"], "name": c["name"].strip()}
        if c.get("group"):
            new["group"] = c["group"]
        elif to == "mine" and cat.levels.get(c["id"], (None, {}))[1].get("group"):
            new["group"] = None                 # (yours takes its group off: the merge reads null that way)
        home = next((w for w in worlds if any(lv["id"] == c["id"] for lv in w["levels"])), None)
        if home is not None and home["name"] == c["world"]:      # (changed where it is)
            home["levels"] = [new if lv["id"] == c["id"] else lv for lv in home["levels"]]
            continue
        if home is not None:                    # (moved to another world: last in it)
            home["levels"] = [lv for lv in home["levels"] if lv["id"] != c["id"]]
        world = next((w for w in worlds if w["name"] == c["world"]), None)
        if world is None:
            world = {"name": c["world"], "levels": []}
            worlds.append(world)
        world["levels"].append(new)
    if to == "mine":                            # (yours holds only what differs from the repo's)
        base = {lv["id"]: (w["name"], lv) for w in _example_worlds(game) for lv in w["levels"]}
        for w in worlds:                        # (what's now the same as the repo's isn't kept)
            w["levels"] = [lv for lv in w["levels"] if base.get(lv["id"]) != (w["name"], lv)]
        worlds = [w for w in worlds if w["levels"]]
    path.write_text(set_path(_read(path), ["games", game, "worlds"], render_worlds(worlds)))
    return {"ok": True, "catalog": catalog_state(game)}


def _example_worlds(game):
    return json.loads(EXAMPLE.read_text()).get("games", {}).get(game, {}).get("worlds", [])
