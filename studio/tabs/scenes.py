"""The studio's Scenes tab, the scene picker: choosing a level's 64x32 scenes by dragging boxes
over its map (its page: web/scenes.html). It also runs on its own:

    .venv/bin/python tools/scene_picker.py        # then open http://localhost:8765

It reads and writes spriteboard/sprites/mario.json (only the "pieces", "top",
"sky" (not SMW's), "underwater" and "slippery" of the level being saved, and the marks the page
sends: "exits", "pipes", "nets" and "grinder_line", adding the level if it's new) and can run tools/build_scenes.py afterwards. SMB1, SMB3 and SMW maps. An SMW
map's background, sky and nudge belong to its image: they're set in the studio's Sheets tab
(the image's entry in games.example.json or games.json, and per place on it: its areas), so
a save here never writes them; a map without them is drawn on SMW's blue sky and S00.

The water and the ice are set per scene. Where all of a level's scenes agree, the
level says it ("underwater": true, "slippery": true); where they don't, a scene
that differs says so after its top: [x, lo, hi, top, {...}] with "underwater":
true, "surface": 8 (wading: the water starts at that panel row, 0 at the top),
"waterfall": true, "ice": true, or "ice": [[32, 64]] (ice only on those
stretches of the panel, x from 0 to 64). SMB3's dark areas give their enemies teal
outlines: "outlines": "teal", the same way (the level's, or a scene's own).
A scene on a map that has a moving part (games.example.json: the part's "motion") can say where it has
it, "moving": a number (its offset along the part's axis, px) or false (left out); without it the part
is where the game starts it. Only the built image shows it (tools/build_scenes.py), except SMW's water overlays,
which the board draws itself, drifting; for a part that is a "tide" (Mondo 1-2's water) a scene can also say
"tide": [upper, lower] (offsets in the part's range: the water rises and falls between them). A scene of
a level with "floating": true (SMB3 3-8) can say "tide": [upper, lower] too, the map y of the water's surface at its
highest and lowest (floating.py); without it the water rises to random heights.
A scene's own "group" (of look-alike levels: games.example.json; a place on the map says
it in the Sheets tab instead), "enemies" (added to its group's pool: the fish in a level's
water room) and "no_enemies" (held back), set in mario.json, are kept as they are.
"""

import base64
import io
import json
import subprocess
import sys
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import site_settings  # (tools/: these three)
import smw
import stages

from spriteboard.mario.levels import SMW_SKY, LevelCatalog
from spriteboard.sheets import find_sheet, open_sheet
from studio.tabs import areas
from studio.tabs.files import ROOT, SPRITES, THEME, dump

PAGE = ROOT / "studio" / "web" / "scenes.html"
PORT = 8765

GAMES = ("SMB1", "SMB3", "SMW")
DEFAULT_ENEMIES = {
    "SMB1": {"smb1_goomba": 3, "smb1_koopa": 1, "smb1_beetle": 0.5},
    # SMW: smw.default_enemies(), per level
    "SMB3": {"smb3_goomba": 3, "smb3_koopa": 1},
}

# what the page has controls for, of a scene's own settings; the rest goes back as it came
EDITED = ("water", "underwater", "surface", "waterfall", "ice", "outlines", "moving", "tide")


def state():
    theme = json.loads(THEME.read_text())
    out = {"games": {}, "characters": {}}
    chars = json.loads((SPRITES / "characters.json").read_text())
    cat = LevelCatalog()
    level_of = areas.sheet_levels(cat)
    for game in GAMES:
        levels = {lv["sheet"]: lv for lv in theme["levels"] if lv.get("game", "SMB1") == game}
        maps = []
        # (a map's world: its catalog level's, in the Games tab's order)
        worlds = stages.world_names(game, cat)
        for sheet, folder, title in stages.stages_in_order(game, level_of, cat):
            m = {
                "sheet": sheet,
                "title": f"{folder} - {title}",
                "name": stages.level_name(game, title),
                "world": worlds.get(level_of.get(sheet), "Other maps"),
                "level": levels.get(sheet),
            }
            # its maps are foreground only: a background and sky go behind
            if game == "SMW":
                # (the image's own, else an older mario.json entry's, else the Lunar Magic table's or a guess by the
                # folder's world name (smw.py's _WORLD: it only seeds a default, the catalog's worlds aren't used))
                have, old = cat.map_facts(sheet), levels.get(sheet) or {}
                m.update(
                    {
                        "background": have.get("background")
                        or old.get("background")
                        or smw.default_background(folder, title, sheet),
                        "sky": have.get("sky")
                        or old.get("sky")
                        or smw.default_sky(sheet)
                        or list(SMW_SKY),
                        "bg_shift": have.get("bg_shift") or old.get("bg_shift") or [0, 0],
                        "number": smw.LEVELS.get(sheet, {}).get("level"),
                        "bg_repeat": bool(have.get("bg_repeat")),
                        "bg_y": smw.LEVELS.get(sheet, {}).get("bg_y", 0),
                        "slippery": smw.slippery(sheet),
                    }
                )
                # (its moving part, if the map has one: its motion, and what it's called)
                part = cat.moving_part(sheet)
                if part:
                    m["moving"] = {
                        **part,
                        "name": (cat.sheets[part["sheet"]] or {}).get("name")
                        or part["sheet"].rsplit("/", 1)[-1],
                    }
            maps.append(m)
        cast = theme["games"][game]["cast"][0]
        # (the maps by catalog level, as the Sheets tab lists them: the Scenes list's shape)
        out["games"][game] = {
            "maps": maps,
            "hero": cast,
            "tree": stages.level_tree(game, level_of, cat),
        }
        out["characters"][cast] = chars[cast]
    out["smw"] = {
        "backgrounds": smw.backgrounds(),
        "skies": smw.SKIES,
        "placeholder": smw.PLACEHOLDER,
        "tiles": {
            "sheet": smw.TILES,
            "key": smw.TILE_KEY,
            "fps": smw.TILE_FPS,
            "anims": smw.TILE_ANIMS,
        },
    }
    return out


_TILES = {}


def stage_tiles(sheet):
    """[[x, y, name], ...]: where the stage's ?-blocks, coins... are (smw.find_tiles)."""
    if sheet not in _TILES:
        if find_sheet(sheet) is None or find_sheet(smw.TILES) is None:
            return []
        import numpy as np

        tiles = np.asarray(open_sheet(smw.TILES).convert("RGB"))
        _TILES[sheet] = smw.find_tiles(np.asarray(open_sheet(sheet).convert("RGBA")), tiles)
    return _TILES[sheet]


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


def apply_marks(level, marks):
    """Sets the level's marks to `marks` (clean_marks'); one that's empty is left out. A key whose
    value is already what was sent is left as it is."""
    for key, value in marks.items():
        if value == level.get(key, None if key == "grinder_line" else []):
            continue
        if value:
            level[key] = value
        else:
            level.pop(key, None)


_DONUTS = {}


def donut_marks(level_name):
    """Where the build found SMB3 donut lifts in a level's scenes, on its map: [[x0, x1, y of the
    top], ...] (from scenes.json, the last build; none if it hasn't been built). Read only: the
    lifts come from the tiles ("games" > "donut_tiles" in mario.json)."""
    from spriteboard.mario.tiles import donut_lifts

    f = SPRITES / "scenes.json"
    if not f.exists():
        return []
    theme = json.loads(THEME.read_text())
    tiles = {tuple(c) for e in theme["games"].values() for c in e.get("donut_tiles", [])}
    if not tiles:
        return []
    stamp = (f.stat().st_mtime_ns, sorted(tiles))
    if _DONUTS.get("stamp") != stamp:
        _DONUTS.update(stamp=stamp, data=json.loads(f.read_text())["scenes"])
    found = set()
    for sc in _DONUTS["data"]:
        if sc["level"] == level_name:
            for x0, x1, y in donut_lifts(sc, tiles):
                found.add((sc["x"] + x0, sc["x"] + x1, sc["top"] + y))
    return [list(t) for t in sorted(found)]


def save(req):
    theme = json.loads(THEME.read_text())
    game, sheet = req["game"], req["sheet"]
    # [x, lo, hi, top, {"water": "none" | "underwater" | "wading" | "waterfall", "surface": rows,
    #  "ice": true | [[x0, x1], ...] | null, "outlines": "black" | "teal", "group", "enemies": {...}, "no_enemies": [...]}]: each scene's own
    opts_in = [p[4] if len(p) > 4 else {} for p in req["pieces"]]
    water = [o.get("water", "none") for o in opts_in]
    wet = [w != "none" for w in water]
    ice = [o.get("ice") or None for o in opts_in]
    ice = [True if v is True else [[int(a), int(b)] for a, b in v] if v else None for v in ice]
    teal = [o.get("outlines") == "teal" for o in opts_in]
    pieces = [[int(x), int(lo), int(hi), int(top)] for x, lo, hi, top, *_ in req["pieces"]]
    levels = theme["levels"]
    i = next((i for i, lv in enumerate(levels) if lv["sheet"] == sheet), None)
    # (wading in an underwater level: still one of its scenes, with the water's surface in view)
    was_wet = i is not None and levels[i].get("underwater")
    sunk = [w == "underwater" or (w == "wading" and bool(was_wet)) for w in water]
    if not pieces:
        if i is not None:
            del levels[i]
        THEME.write_text(dump(theme))
        return {"ok": True, "removed": i is not None}
    # The most common top becomes the level's; the rest keep their own as a 4th number.
    tops = [p[3] for p in pieces]
    top = max(set(tops), key=tops.count)
    rows = []
    part = LevelCatalog().moving_part(sheet) if game == "SMW" else None
    floating = bool(i is not None and levels[i].get("floating"))
    all_ice = all(v is True for v in ice)
    for p, o, w, sk, v, tl in zip(pieces, opts_in, water, sunk, ice, teal, strict=False):
        opts = {}
        if any(sunk) and not all(sunk) and sk:
            opts["underwater"] = True  # the level isn't, this scene is
        if w == "wading":
            opts["surface"] = max(1, min(int(o.get("surface", 8)), 24))
        elif w == "waterfall":
            opts["waterfall"] = True
        if v and not all_ice:
            # the level isn't icy, this scene (or part of it) is
            opts["ice"] = v
        if tl and not all(teal):
            opts["outlines"] = "teal"  # a dark area in a level that isn't all dark
        if o.get("moving") is False or (
            isinstance(o.get("moving"), (int, float)) and not isinstance(o.get("moving"), bool)
        ):
            # (its moving part's offset, or left out)
            opts["moving"] = o["moving"] if o["moving"] is False else round(o["moving"])
        tide = o.get("tide")
        if (
            isinstance(tide, list)
            and len(tide) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in tide)
            and (floating or (part and part.get("kind") == "tide"))
        ):
            tide = sorted(round(v) for v in tide)
            if part and not floating:
                lo, hi = part.get("range", tide)
                tide = [max(min(lo, hi), min(max(lo, hi), v)) for v in tide]
            if tide[0] < tide[1]:
                # (its water rises and falls between these: a tide part's offsets, or a floating
                # level's map y)
                opts["tide"] = tide
        for key, value in o.items():
            if key not in EDITED and value:
                # its own group, enemies added and held back, props, belt... (set in mario.json), kept
                opts[key] = value
        rows.append([*p, opts] if opts else p if p[3] != top else p[:3])
    if i is None:
        level = {
            "name": req.get("name")
            or stages.level_name(game, Path(sheet).stem.split(" Stages - ", 1)[-1]),
            "sheet": sheet,
        }
        if game != "SMB1":  # SMB1 is the default
            level["game"] = game
        # (one that's already here has its group's pool, and any of its own over it)
        level["enemies"] = (
            smw.default_enemies(sheet, any(wet))
            if game == "SMW"
            else dict(DEFAULT_ENEMIES.get(game, {}))
        )
        levels.append(level)
    else:
        level = levels[i]
    # (SMW's sky, background and nudge are its image's: the Sheets tab's)
    if game != "SMW":
        level["sky"] = [int(c) for c in req["sky"]]
    level["top"] = top
    level["pieces"] = rows
    if all(sunk):
        level["underwater"] = True
    else:
        level.pop("underwater", None)
    if all(teal):
        level["outlines"] = "teal"  # SMB3: a dark area, the enemies outlined in teal
    else:
        level.pop("outlines", None)
    if all_ice:
        level["slippery"] = True  # an ice level: Mario slides
    else:
        level.pop("slippery", None)
    if isinstance(req.get("marks"), dict):
        apply_marks(level, clean_marks(req["marks"]))
    level.pop("day_sky", None)  # (the level's sky is always drawn now)
    for k in ("surface", "waterfall", "ice"):
        level.pop(k, None)  # (each scene says its own)
    THEME.write_text(dump(theme))
    return {"ok": True, "level": level}


MOCK = False  # the studio's --mock-commands: Build scenes says what it would run


def build():
    if MOCK:
        return {"ok": True, "output": "(not run: the studio was started with --mock-commands)"}
    run = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_scenes.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    return {"ok": run.returncode == 0, "output": (run.stdout + run.stderr)[-4000:]}


def scenes():
    """Every built scene as the panel draws it (demo.py's contact sheet, cut up)."""
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        png, idx = Path(tmp) / "all.png", Path(tmp) / "all.json"
        run = subprocess.run(
            [
                sys.executable,
                str(ROOT / "demo.py"),
                "scenes",
                "--sheet",
                str(png),
                "--index",
                str(idx),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=600,
        )
        if run.returncode:
            return {"ok": False, "error": (run.stdout + run.stderr)[-4000:]}
        sheet = Image.open(png)
        cells = json.loads(idx.read_text())
        for c in cells:
            x, y, w, h = c.pop("box")
            buf = io.BytesIO()
            sheet.crop((x, y, x + w, y + h)).save(buf, "PNG")
            c["png"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return {"ok": True, "scenes": cells}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path in (
            "/base.css",
            "/scene-list.js",
            "/requests.js",
        ):  # the studio's look and scene list, which the page shares
            body = (PAGE.parent / path[1:]).read_bytes()
            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/css; charset=utf-8"
                if path.endswith(".css")
                else "text/javascript; charset=utf-8",
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/state":
            self._json(state())
        elif path == "/api/scenes":
            self._json(scenes())
        elif path == "/api/donuts":  # an SMB3 level's donut lifts, found by the last build
            self._json(donut_marks(parse_qs(urlparse(self.path).query).get("name", [""])[0]))
        elif path == "/api/tiles":  # an SMW stage's animated tiles
            self._json(stage_tiles(parse_qs(urlparse(self.path).query).get("sheet", [""])[0]))
        elif path.startswith("/sprites/"):  # a sheet, by its ID
            f = find_sheet(path[len("/sprites/") :])
            if f is None:
                return self.send_error(404)
            body = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        if not site_settings.request_ok(self.headers) or not site_settings.host_ok(
            self.headers.get("Host")
        ):  # (the studio asks more of its own: SettingsPage.refused)
            return self._json(
                {"ok": False, "error": "that didn't come from the picker's own page"}, 403
            )
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if path == "/api/save":
                self._json(save(req))
            elif path == "/api/build":
                self._json(build())
            else:
                self.send_error(404)
        except Exception as e:  # shown in the page
            self._json({"ok": False, "error": repr(e)}, 500)


def main():
    print(f"Scene picker on http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
