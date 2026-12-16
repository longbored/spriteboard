"""The studio's Sheets tab: which file is which sprite sheet.

Every sheet the board can use has an ID ("smw/characters/mario"), and an image or none:
sheets.example.json holds this repo's associations, and sheets.json (yours) is read over
them (a null there: no image for that sheet). This lists every sheet with what it's for and
whether its image is here, gives the boxes the board cuts from it (to see an image lines
up), and saves your choices. Which image is which is picked in the image browser
(game_editor.py), not guessed from names.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import level_editor  # noqa: E402
import stages  # noqa: E402
from sheets import Uses, pages, unlocks  # noqa: E402
from spriteboard.catalog import GAMES, game_of  # noqa: E402
from spriteboard.mario.levels import LevelCatalog  # noqa: E402
from spriteboard.sheets import (
    BUILT,
    MAP_EXAMPLE,
    SPRITES_DIR,
    find_sheet,
    load_characters,
    load_theme,  # noqa: E402
    set_sheet,
    sheet_map,
    sprites_dir,
)

KINDS = {
    "characters": "Characters",
    "enemies": "Enemies & bosses",
    "misc": "Miscellaneous",
    "tilesets": "Tilesets",
    "stages": "Stage maps",
    "backgrounds": "Backgrounds",
    "npcs": "Other characters",
    "overworld": "Overworld",
    "built": "Built here",
}
MAX_BOXES = 80


def state():
    u = Uses()
    example = json.loads(MAP_EXAMPLE.read_text())["sheets"] if MAP_EXAMPLE.exists() else {}
    mapped = sheet_map()
    cat = LevelCatalog()
    level_of = level_editor.sheet_levels(cat)
    # (a stage image's label: its own name, else the one stages.py works out)
    labels = {}
    for game in GAMES:
        tree = stages.level_tree(game, level_of, cat)
        for im in [i for lv in tree["levels"] for i in lv["images"]] + tree["other"]:
            labels[im["sheet"]] = im["label"]
    sheets = []
    part_of = {}  # (a map's moving part, if it has one: {map sheet: part sheet})
    for sid, have in sorted(cat.sheets.items()):
        if have.get("role") == "moving" and (have.get("motion") or {}).get("of"):
            part_of.setdefault(have["motion"]["of"], sid)
    for sid in sorted(set(example) | set(mapped)):
        game, kind = game_of(sid), sid.split("/")[1]
        sheets.append(
            {
                "id": sid,
                "game": game,
                "kind": kind,
                "name": (cat.sheets.get(sid) or {}).get("name", ""),
                "label": (cat.sheets.get(sid) or {}).get("name")
                or labels.get(sid)
                or sid.split("/", 2)[-1],
                "file": mapped.get(sid),
                "here": bool(find_sheet(sid)),
                "uses": unlocks(u.uses.get(sid, [])),
                "n": len(u.uses.get(sid, [])),
                "built": BUILT.get(sid),
                "level": level_of.get(sid),
                "role": cat.role(sid),
                "areas": len(cat.areas(sid)),
                # a moving part's motion (and the sky of the map it moves over), a map's part
                "motion": (cat.sheets.get(sid) or {}).get("motion"),
                "part": part_of.get(sid),
                "of_sky": level_editor.map_facts(sid, cat)["sky"] if sid in part_of else None,
            }
        )
    have = {
        "level": any(u.level_here(n) for n in u.levels),
        "hero": any(find_sheet(s) for s in u.heroes.values()),
        "enemy": any(find_sheet(s) for s in u.enemies.values()),
    }
    worlds = {
        g: [
            {
                "name": w["name"],
                "levels": [{"id": lv["id"], "name": lv["name"]} for lv in w["levels"]],
            }
            for w in spec["worlds"]
        ]
        for g, spec in cat.games.items()
    }
    return {
        "sheets": sheets,
        "kinds": KINDS,
        "games": list(GAMES),
        "pages": pages(),
        "have": have,
        "worlds": worlds,
        "dir": str(sprites_dir()),
        "default_dir": sprites_dir() == SPRITES_DIR,
    }


def boxes(sid):
    """[[x, y, w, h], ...]: what the board cuts from this sheet (sprites' frames, a
    level's scenes), to draw over a file and see it lines up."""
    out = []

    def origins(v, size):
        if isinstance(v, list) and v and all(isinstance(n, int) for n in v) and len(v) in (2, 4):
            if len(v) == 4:
                out.append(v)
            elif size:
                out.append([v[0], v[1], *size])
        elif isinstance(v, list):
            for x in v:
                origins(x, size)
        elif isinstance(v, dict):
            for x in v.values():
                origins(x, size)

    def walk(obj):
        if isinstance(obj, dict):
            if obj.get("sheet") == sid:
                size = obj.get("size")
                for key in ("frames", "frame", "label", "underground", "castle"):
                    if key in obj:
                        origins(obj[key], size)
                for x, lo, hi, *row in obj.get("pieces", []):
                    out.append(
                        [
                            x,
                            row[0] if row and isinstance(row[0], int) else obj.get("top", 0),
                            64,
                            32,
                        ]
                    )
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(load_theme(SPRITES_DIR / "mario.json"))  # (with your sprites.json over them)
    walk(load_characters(SPRITES_DIR / "characters.json"))
    return out[:MAX_BOXES]


def detail(sid):
    return {"id": sid, "boxes": boxes(sid), "page": pages().get(game_of(sid))}


def file_path(rel):
    """A file under sprites_dir by its path there, or None (never outside it)."""
    root = sprites_dir().resolve()
    p = (root / rel).resolve()
    return p if root in p.parents and p.is_file() and p.suffix.lower() == ".png" else None


def choose(req):
    """Which image is this sheet: {"id", "file"} (a path in sprites_dir), or "file": null
    for none (sheets.json says null if sheets.example.json names one, else the entry goes)."""
    sid, name = req["id"], req.get("file")
    if sid not in sheet_map() and not (
        MAP_EXAMPLE.exists() and sid in json.loads(MAP_EXAMPLE.read_text())["sheets"]
    ):
        raise ValueError(f"no sheet {sid!r}")
    if name is not None and file_path(name) is None:
        raise ValueError(f"no file {name!r} in {sprites_dir()}")
    set_sheet(sid, name)
    return {"ok": True}
