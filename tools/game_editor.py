"""The studio's Games tab: everything about a game in one place.

A game's details (its name, its images folder inside sprites_dir, its page on The
Spriters Resource), its worlds and levels in order, its groups of look-alike levels (with
their pools of enemies), its enemies and heroes (read from mario.json and characters.json,
not edited here), and a browser of its images folder with what each image is for.

The catalog is games.example.json (this repo's) with games.json (yours, not committed)
read over it (spriteboard/mario/levels.py has the shape). Saving goes to either, as text:
level_editor.py's helpers write only the parts that changed, in the layout the files have.
Yours holds only what differs from the repo's, except the worlds: once you reorder or
remove a level they're all in your file, with "arranged": true.

Images aren't required. What the board hopes for is what the catalog and the sheet maps
name; a sheet ID has an image or it hasn't (sheets.example.json is the repo's associations,
sheets.json yours over them). An image can be given to a sheet ID (as the Sheets tab does) or
be the map of a level that has none, which makes a new sheet ID and records the level in the
catalog; and some stage images are moving parts of a level ("role": "moving" in the catalog).
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import level_editor  # noqa: E402
import sheet_mapper  # noqa: E402
from level_editor import _own_sheets, _read, render_sheets, render_worlds, set_path, target  # noqa: E402
from sheets import Uses, pages, unlocks  # noqa: E402
from spriteboard.catalog import Catalog, game_of, prefix  # noqa: E402
from spriteboard.mario.levels import DETAILS, EXAMPLE, LOCAL, SMW_SKY, LevelCatalog, image_size  # noqa: E402
from spriteboard.sheets import SPRITES_DIR, local_map, set_sheet, sheet_map, sprites_dir  # noqa: E402

THEME = ROOT / "spriteboard" / "sprites" / "mario.json"
GROUP_KEYS = ("name", "indoor", "about", "enemies")
ID = re.compile(r"[a-z0-9][a-z0-9-]*")


# --- the game's page ---------------------------------------------------------------------


def _frame(spec):
    """A picture of an entry for the page: {"sheet", "box": [x, y, w, h], "transparent"} (its
    first frame), or None."""
    frames = spec.get("frames") or {}
    if not isinstance(frames, dict) or not spec.get("sheet"):
        return None
    f = frames.get("stand") or frames.get("walk") or next(iter(frames.values()), None)
    while isinstance(f, list) and f and isinstance(f[0], list):
        f = f[0]
    if not isinstance(f, list) or len(f) not in (2, 4):
        return None
    size = spec.get("size") or [16, 16]
    return {
        "sheet": spec["sheet"],
        "box": f if len(f) == 4 else [f[0], f[1], *size],
        "transparent": spec.get("transparent"),
    }


def _people(game, cat, kind):
    """The game's enemies or heroes: [{"name", "short", "frame"}], by name."""
    return [
        {"name": e.name, "short": e.short, "frame": _frame(e.spec)}
        for e in sorted(Catalog(SPRITES_DIR).entries(), key=lambda e: e.name)
        if e.game == game and e.kind == kind
    ]


def mario_entries():
    return json.loads(THEME.read_text())["levels"]


def level_users(game, cat=None):
    """{level id: ["what uses it", ...]}: the entries of mario.json that are it, the images the
    catalog says are it, and the areas on any image that are it."""
    cat = cat or LevelCatalog()
    out = {}
    for lv in mario_entries():
        lid = cat.level_id(lv)
        if lid:
            out.setdefault(lid, []).append(f"{lv['name']} in mario.json")
    for sid, have in cat.sheets.items():
        if have.get("level") and game_of(sid) == game:
            out.setdefault(have["level"], []).append(f"the image {sid}")
        for a in have.get("areas", []):
            if a.get("level"):
                out.setdefault(a["level"], []).append(f"an area of {sid}")
    return out


def group_users(game, cat=None, worlds=None):
    """{group id: ["what uses it", ...]}: the levels (the saved ones, or these worlds), mario.json
    entries and areas of the game."""
    cat = cat or LevelCatalog()
    out = {}
    for w in worlds if worlds is not None else cat.games.get(game, {"worlds": []})["worlds"]:
        for lv in w["levels"]:
            if lv.get("group"):
                out.setdefault(lv["group"], []).append(f"level {lv['name']}")
    for lv in mario_entries():
        if lv.get("group") and game_of(lv["sheet"]) == game:
            out.setdefault(lv["group"], []).append(f"{lv['name']} in mario.json")
    for sid, have in cat.sheets.items():
        for a in have.get("areas", []):
            if a.get("group") and game_of(sid) == game:
                out.setdefault(a["group"], []).append(f"an area of {sid}")
    return out


def state(game):
    """The Games tab's data for one game."""
    cat = LevelCatalog()
    spec = cat.games.get(game)
    if spec is None:
        raise ValueError(f"no game {game!r}")
    level_of = level_editor.sheet_levels(cat)
    images = {}
    for sid, lid in level_of.items():
        images.setdefault(lid, []).append(sid)
    users = level_users(game, cat)
    gusers = group_users(game, cat)
    enemies = _people(game, cat, "enemy")
    pools = {
        e["name"]: [gid for gid, g in spec["groups"].items() if e["name"] in g.get("enemies", {})]
        for e in enemies
    }
    adds = {}
    for lv in mario_entries():
        for k in lv.get("enemies", {}):
            adds.setdefault(k, []).append(lv["name"])
    for e in enemies:
        e["groups"], e["levels"] = pools[e["name"]], adds.get(e["name"], [])
    root, folder = sprites_dir(), spec.get("images") or ""
    return {
        "game": game,
        "name": spec.get("name", game),
        "images": folder,
        "page": spec.get("page") or pages().get(game, ""),
        "folder_here": bool(folder) and _folder(folder) is not None,
        "dir": str(root),
        "worlds": [
            {
                "name": w["name"],
                "levels": [
                    {
                        "id": lv["id"],
                        "name": lv["name"],
                        "group": lv.get("group") or "",
                        "images": images.get(lv["id"], []),
                        "users": sorted(set(users.get(lv["id"], []))),
                    }
                    for lv in w["levels"]
                ],
            }
            for w in spec["worlds"]
        ],
        "groups": {
            gid: {
                "name": g.get("name", gid),
                "indoor": bool(g.get("indoor")),
                "about": g.get("about", ""),
                "enemies": g.get("enemies", {}),
                "users": sorted(set(gusers.get(gid, []))),
            }
            for gid, g in spec["groups"].items()
        },
        "enemies": enemies,
        "heroes": _people(game, cat, "character"),
        "prefix": prefix(game),
        "sheets": [
            s
            for s in (sheet_mapper.state()["sheets"])
            if s["game"] == game and s["kind"] != "built"
        ],
    }


# --- saving ------------------------------------------------------------------------------


def render_groups(groups):
    """The "groups" value, as the files have it: a group a line or three (its name and
    indoor, its about, its enemies). A group that is None is written null (yours takes one out)."""
    rows = []
    for gid, g in groups.items():
        if g is None:
            rows.append(f"    {json.dumps(gid)}: null")
            continue
        first = ", ".join(
            f"{json.dumps(k)}: {json.dumps(g[k], ensure_ascii=False)}"
            for k in ("name", "indoor")
            if k in g
        )
        rest = [
            f"{json.dumps(k)}: {json.dumps(g[k], ensure_ascii=False)}"
            for k in ("about", "enemies")
            if k in g
        ]
        body = ",\n     ".join(([first] if first else []) + rest)
        rows.append(f"    {json.dumps(gid)}: {{{body}}}")
    return "{\n" + ",\n".join(rows) + "\n   }" if rows else "{}"


def _raw(path, game):
    return json.loads(_read(path)).get("games", {}).get(game, {})


def _clean_worlds(req, game, cat):
    worlds, seen, names = [], set(), set()
    groups = req["groups"]
    for w in req["worlds"]:
        name = str(w.get("name", "")).strip()
        if not name or name in names:
            raise ValueError("every world needs its own name")
        names.add(name)
        levels = []
        for lv in w.get("levels", []):
            lid, lname = str(lv.get("id", "")), str(lv.get("name", "")).strip()
            if not ID.fullmatch(lid) or not lname:
                raise ValueError(
                    "a level needs an id (lowercase letters, digits, dashes) and a name"
                )
            if lid in seen:
                raise ValueError(f"two levels are {lid}")
            if lid in cat.levels and cat.levels[lid][0] != game:
                raise ValueError(f"{lid} is a level of another game")
            seen.add(lid)
            new = {"id": lid, "name": lname}
            if lv.get("group"):
                if lv["group"] not in groups:
                    raise ValueError(f"no group {lv['group']!r} (level {lname})")
                new["group"] = lv["group"]
            levels.append(new)
        worlds.append({"name": name, "levels": levels})
    return worlds, seen


def _clean_groups(req, game):
    out = {}
    for gid, g in req["groups"].items():
        name = str(g.get("name", "")).strip()
        if not ID.fullmatch(gid) or not name:
            raise ValueError("a group needs an id (lowercase letters, digits, dashes) and a name")
        pool = {}
        for k, w in (g.get("enemies") or {}).items():
            if not k.startswith(prefix(game)):
                raise ValueError(f"{k} isn't an enemy of {game}")
            if not isinstance(w, (int, float)) or isinstance(w, bool) or w <= 0:
                raise ValueError(f"{k} in {name}: how often needs a number above 0")
            pool[k] = w
        out[gid] = {
            "name": name,
            "indoor": bool(g.get("indoor")),
            "about": str(g.get("about", "")).strip(),
            "enemies": pool,
        }
    return out


def _structure(worlds):
    return [(w["name"], [lv["id"] for lv in w["levels"]]) for w in worlds]


def save(req):
    """Save a game as the page has it: {"game", "to", "name", "images", "page", "worlds": [{"name",
    "levels": [{"id", "name", "group"}]}], "groups": {id: {"name", "indoor", "about", "enemies"}}}.
    A level that mario.json or an image or area uses can't be taken out, nor a group any of them uses."""
    game, to = req["game"], req.get("to", "mine")
    path = target(to)
    cat = LevelCatalog()
    if game not in cat.games:
        raise ValueError(f"no game {game!r}")
    groups = _clean_groups(req, game)
    worlds, ids = _clean_worlds({**req, "groups": groups}, game, cat)
    spec = cat.games[game]
    gone = [lv for w in spec["worlds"] for lv in w["levels"] if lv["id"] not in ids]
    users = level_users(game, cat)
    for lv in gone:
        if users.get(lv["id"]):
            raise ValueError(
                f"{lv['name']} can't be taken out: it's used by "
                + ", ".join(sorted(set(users[lv["id"]]))[:4])
            )
    used = group_users(game, cat, worlds)
    for gid in spec["groups"]:
        if gid not in groups and used.get(gid):
            raise ValueError(
                f"the group {spec['groups'][gid].get('name', gid)} can't be taken out: it's used by "
                + ", ".join(sorted(set(used[gid]))[:4])
            )
    example, own = _raw(EXAMPLE, game), _raw(path, game)
    text = _read(path)
    # its details
    for key in DETAILS:
        value = str(req.get(key) or "").strip()
        if to == "repo" or value != example.get(key, "") or key in own:
            if value or key in own:
                text = set_path(text, ["games", game, key], json.dumps(value, ensure_ascii=False))
    # its groups
    if to == "repo":
        text = set_path(text, ["games", game, "groups"], render_groups(groups))
    else:
        base = example.get("groups", {})
        diff = {}
        for gid, g in groups.items():
            have = base.get(gid)
            diff[gid] = (
                g
                if have is None
                else {
                    k: g[k] for k in GROUP_KEYS if g[k] != have.get(k, "" if k == "about" else None)
                }
            )
            if have is not None and not diff[gid]:
                del diff[gid]
        for gid in base:
            if gid not in groups:
                diff[gid] = None
        if diff or "groups" in own:
            text = set_path(text, ["games", game, "groups"], render_groups(diff))
    # its worlds
    if to == "repo":
        text = set_path(text, ["games", game, "worlds"], render_worlds(worlds))
    elif _structure(worlds) == _structure(
        example.get("worlds", [])
    ):  # (the same worlds and order: only what differs)
        base = {lv["id"]: lv for w in example.get("worlds", []) for lv in w["levels"]}
        diff = []
        for w in worlds:
            levels = []
            for lv in w["levels"]:
                if lv != base[lv["id"]]:
                    levels.append(
                        lv
                        if lv.get("group") or not base[lv["id"]].get("group")
                        else {**lv, "group": None}
                    )
            if levels:
                diff.append({"name": w["name"], "levels": levels})
        if diff or "worlds" in own:
            text = set_path(text, ["games", game, "worlds"], render_worlds(diff))
        if own.get("arranged"):
            text = set_path(text, ["games", game, "arranged"], "false")
    else:  # (arranged your way: all of them)
        text = set_path(text, ["games", game, "worlds"], render_worlds(worlds))
        text = set_path(text, ["games", game, "arranged"], "true")
    if path.exists() or text != _read(path):  # (nothing to say: no file made for it)
        path.write_text(text)
    note = ""
    if to == "repo" and _raw(LOCAL, game):
        note = "Your games.json has this game too, and it's read over the repo's."
    return {"ok": True, "note": note, "state": state(game)}


# --- the images ---------------------------------------------------------------------------


def _folder(folder):
    """The game's images folder as a path inside sprites_dir, or None (not there, or outside it)."""
    root = sprites_dir().resolve()
    p = (root / folder).resolve()
    return p if p.is_dir() and (p == root or root in p.parents) else None


def _natural(s):
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in re.split(r"(\d+)", s)]


def _files_of():
    """{absolute path: [sheet IDs]} the maps give each file."""
    root = sprites_dir()
    out = {}
    for sid, f in sheet_map().items():
        out.setdefault(str((root / Path(f).expanduser()).resolve()), []).append(sid)
    return out


def images(game):
    """The PNGs in the game's images folder (all of sprites_dir if it has none set or it isn't
    there): {"files": [path in sprites_dir], "used": {path: [sheet IDs]}}."""
    folder = LevelCatalog().games.get(game, {}).get("images") or ""
    root = sprites_dir().resolve()
    base = _folder(folder) if folder else None
    whole = base is None
    base = base or root
    files = (
        sorted(
            (
                p.relative_to(root).as_posix()
                for p in base.rglob("*.png")
                if not p.name.startswith(".")
            ),
            key=_natural,
        )
        if base.is_dir()
        else []
    )
    mapped = _files_of()
    return {
        "dir": str(sprites_dir()),
        "folder": folder,
        "whole": whole,
        "files": files,
        "used": {
            f: mapped[str((root / f).resolve())]
            for f in files
            if str((root / f).resolve()) in mapped
        },
    }


def image_info(path):
    """What an image is for: its size, and each sheet ID that points at it (what that sheet is for,
    its level(s), its areas, its "name" within its level (if it has one), and its role: "moving" for a moving part of its level)."""
    found = sheet_mapper.file_path(path)
    if found is None:
        raise ValueError(f"no image {path!r} in {sprites_dir()}")
    from PIL import Image

    with Image.open(found) as im:
        size = list(im.size)
    cat, u = LevelCatalog(), Uses()
    primary = level_editor.sheet_levels(cat)

    def level(lid):
        game, lv = cat.levels.get(lid, (None, None))
        return {"id": lid, "name": lv["name"] if lv else lid, "game": game}

    sheets = []
    for sid in _files_of().get(str(found.resolve()), []):
        have = cat.sheets.get(sid) or {}
        levels = ([primary[sid]] if sid in primary else []) + [
            a["level"] for a in have.get("areas", []) if a.get("level")
        ]
        sheets.append(
            {
                "id": sid,
                "game": game_of(sid),
                "kind": sid.split("/")[1],
                "name": have.get("name", ""),
                "uses": unlocks(u.uses.get(sid, [])),
                "n": len(u.uses.get(sid, [])),
                "role": have.get("role"),
                "areas": len(have.get("areas", [])),
                "levels": [level(lid) for lid in dict.fromkeys(levels)],
                "primary": primary.get(sid),
            }
        )
    return {"path": path, "size": size, "sheets": sheets}


def _new_sheet_id(game, level):
    taken, base = sheet_map(), f"{game.lower()}/stages/{level}"
    sid, n = base, 1
    while sid in taken or sid in _example_ids():
        n += 1
        sid = f"{base}-{n}"
    return sid


def _example_ids():
    m = sheet_mapper.MAP_EXAMPLE
    return set(json.loads(m.read_text())["sheets"]) if m.exists() else set()


def associate(req):
    """Give an image a place: {"path", "sheet": an existing sheet ID} (sheets.json says it's that
    sheet's file), or {"path", "level": a catalog level id, "to"} (a new sheet ID, "smb3/stages/<level>",
    for the image as that level's map: sheets.json for the file, the catalog for the level)."""
    path = req["path"]
    if sheet_mapper.file_path(path) is None:
        raise ValueError(f"no image {path!r} in {sprites_dir()}")
    if req.get("sheet"):
        return sheet_mapper.choose({"id": req["sheet"], "file": path}) | {"sheet": req["sheet"]}
    cat = LevelCatalog()
    game, _ = cat.levels.get(req.get("level"), (None, None))
    if game is None:
        raise ValueError(f"no level {req.get('level')!r} in the catalog")
    sid = _new_sheet_id(game, req["level"])
    file = target(req.get("to", "mine"))
    set_sheet(sid, path)
    size = image_size(sid)
    sheets = _own_sheets(file, game)
    sheets[sid] = {"level": req["level"], "size": list(size), "areas": []}
    # (a map of SMW is see-through: it gets a background and sky to start)
    if game == "SMW":
        sheets[sid] = {
            "level": req["level"],
            "size": list(size),
            "background": "S00",
            "sky": list(SMW_SKY),
            "areas": [],
        }
    file.write_text(set_path(_read(file), ["games", game, "sheets"], render_sheets(sheets)))
    return {"ok": True, "sheet": sid}


def unassociate(req):
    """Take the image off a sheet: {"sheet"}, which then has none (sheets.json says null for one
    sheets.example.json names). A sheet made here for an image (not in sheets.example.json) goes
    altogether, with its entry in the catalog."""
    sid = req["sheet"]
    if sid in _example_ids() or sid not in local_map():
        return sheet_mapper.choose({"id": sid, "file": None}) | {"sheet": sid}
    game = game_of(sid)
    have = LevelCatalog().sheets.get(sid) or {}
    if have.get("areas"):
        raise ValueError(f"{sid} has areas drawn on it: take them off in the Sheets tab first")
    sheet_mapper.choose({"id": sid, "file": None})
    for file in (LOCAL, EXAMPLE):
        sheets = _own_sheets(file, game)
        if sid in sheets:
            del sheets[sid]
            file.write_text(set_path(_read(file), ["games", game, "sheets"], render_sheets(sheets)))
    return {"ok": True, "sheet": sid}
