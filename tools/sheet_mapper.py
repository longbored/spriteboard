"""The studio's Sheets tab: which file is which sprite sheet.

Every sheet the board can use has an ID ("smw/characters/mario"); sheets.json says
which of your files is which (over sheets.example.json, this repo's own names). This
lists every sheet with what it's for and whether it's here, ranks the files in your
sprites_dir by how well their names fit a sheet, gives the boxes the board cuts from
it (to see a file lines up), and saves your choices.
"""
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sheets import PAGES, Uses, unlocks  # noqa: E402
from spriteboard.catalog import GAMES, game_of  # noqa: E402
from spriteboard.sheets import (BUILT, MAP_EXAMPLE, SPRITES_DIR, find_sheet, load_characters, load_theme,  # noqa: E402
                                local_map, set_sheet, sheet_map, sprites_dir)

KINDS = {"characters": "Characters", "enemies": "Enemies & bosses", "misc": "Miscellaneous", "tilesets": "Tilesets",
         "stages": "Stage maps", "backgrounds": "Backgrounds", "npcs": "Other characters", "overworld": "Overworld",
         "built": "Built here"}
SURE, AHEAD = 0.75, 0.2     # auto-match: a name this good, this far ahead of the next
MAX_BOXES = 80


def words(text):
    return [w for w in re.split(r"[^a-z0-9]+", text.lower().replace("'", "")) if w]


def files():
    """Every PNG under sprites_dir, relative to it."""
    root = sprites_dir()
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*.png")) if root.is_dir() else []


def state():
    u = Uses()
    example = json.loads(MAP_EXAMPLE.read_text())["sheets"] if MAP_EXAMPLE.exists() else {}
    mapped = sheet_map()
    local = local_map()
    sheets = []
    for sid in sorted(set(example) | set(mapped)):
        game, kind = game_of(sid), sid.split("/")[1]
        sheets.append({"id": sid, "game": game, "kind": kind, "name": sid.split("/", 2)[-1],
                       "file": mapped.get(sid), "here": bool(find_sheet(sid)), "yours": sid in local,
                       "uses": unlocks(u.uses.get(sid, [])), "n": len(u.uses.get(sid, [])),
                       "built": BUILT.get(sid)})
    have = {"level": any(u.level_here(n) for n in u.levels),
            "hero": any(find_sheet(s) for s in u.heroes.values()),
            "enemy": any(find_sheet(s) for s in u.enemies.values())}
    return {"sheets": sheets, "kinds": KINDS, "games": list(GAMES), "pages": PAGES, "have": have,
            "dir": str(sprites_dir()), "default_dir": sprites_dir() == SPRITES_DIR, "files": files()}


TITLES = [("super mario bros 3", "SMB3"), ("super mario world", "SMW"), ("super mario bros", "SMB1")]
TAGS = {"smb3": "SMB3", "smw": "SMW", "snes": "SMW", "smb1": "SMB1", "smb": "SMB1", "nes": None}


def game_in(name):
    """(the game a file's name or folder says, or None; its words without the game's)."""
    text = " " + " ".join(words(name)) + " "
    game = None
    for title, g in TITLES:
        if f" {title} " in text:
            game = game or g
            text = text.replace(f" {title} ", " ")
    rest = []
    for w in text.split():
        if w in TAGS:
            game = game or TAGS[w]
        else:
            rest.append(w)
    return game, rest


def score(sid, name):
    """How well a file's name fits a sheet, 0-1: the sheet's name's words in the file's
    (not counting the game's title: "Super Mario World" isn't Mario), the game, and how
    alike the two read. A file another game's name is on counts half."""
    game = game_of(sid)
    want = words(sid.split("/", 2)[-1])
    if not want:
        return 0.0
    said, have = game_in(name)
    own = game_in(Path(name).stem.split(" - ")[-1])[1]    # its own name, after any "game - kind - "

    def hit(pool):
        return sum(any(w == h or (len(w) >= 3 and len(h) >= 3 and (w in h or h in w)) for h in pool)
                   for w in want) / len(want)
    stem = " ".join(game_in(Path(name).stem)[1])
    alike = max(difflib.SequenceMatcher(None, " ".join(want), stem).ratio(),
                difflib.SequenceMatcher(None, " ".join(want), " ".join(own)).ratio())
    hit = max(hit(own), 0.8 * hit(have))
    fit = 0.6 * hit + 0.25 * alike + (0.15 if said == game else 0.075 if said is None else 0)
    return round(fit if said in (None, game) else fit / 2, 3)


def ranked(sid, pool=None, n=12):
    pool = files() if pool is None else pool
    return sorted(((score(sid, f), f) for f in pool), reverse=True)[:n]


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
                    out.append([x, row[0] if row and isinstance(row[0], int) else obj.get("top", 0), 64, 32])
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
    walk(load_theme(SPRITES_DIR / "mario.json"))             # (with your sprites.json over them)
    walk(load_characters(SPRITES_DIR / "characters.json"))
    return out[:MAX_BOXES]


def detail(sid):
    return {"id": sid, "boxes": boxes(sid), "candidates": [{"file": f, "score": s} for s, f in ranked(sid)],
            "page": PAGES.get(game_of(sid))}


def file_path(rel):
    """A file under sprites_dir by its path there, or None (never outside it)."""
    root = sprites_dir().resolve()
    p = (root / rel).resolve()
    return p if root in p.parents and p.is_file() and p.suffix.lower() == ".png" else None


def choose(req):
    """Which file is this sheet: {"id", "file"} (a path in sprites_dir), or "file": null
    to go back to the suggested one."""
    sid, name = req["id"], req.get("file")
    if sid not in sheet_map() and not (MAP_EXAMPLE.exists() and sid in json.loads(MAP_EXAMPLE.read_text())["sheets"]):
        raise ValueError(f"no sheet {sid!r}")
    if name is not None and file_path(name) is None:
        raise ValueError(f"no file {name!r} in {sprites_dir()}")
    set_sheet(sid, name)
    return {"ok": True}


def auto():
    """Every sheet the board uses that isn't here, given the file whose name fits it
    best, where that's a sure fit well ahead of the next and no other sheet has it."""
    u = Uses()
    pool = files()
    taken = {v for v in sheet_map().values()}
    done = []
    for sid in sorted(u.uses, key=lambda s: -len(u.uses[s])):
        if find_sheet(sid) or sid in BUILT:
            continue
        best = ranked(sid, [f for f in pool if f not in taken], 2)
        if best and best[0][0] >= SURE and (len(best) < 2 or best[0][0] - best[1][0] >= AHEAD):
            set_sheet(sid, best[0][1])
            taken.add(best[0][1])
            done.append({"id": sid, "file": best[0][1]})
    return {"ok": True, "matched": done}
