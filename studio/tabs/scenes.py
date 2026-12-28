"""The studio's Scenes tab, the scene picker: choosing a level's scenes at this panel's size by dragging boxes
over its map (its page: web/scenes.html). It also runs on its own:

    .venv/bin/python tools/scene_picker.py        # then open http://localhost:8765

It reads and writes spriteboard/sprites/mario.json (only the "pieces", "top",
"underwater" and "slippery" of the level being saved, adding the level if it's new) and can run
tools/build_scenes.py afterwards. SMB1, SMB3 and SMW maps. The level's marks (doors, pipes, nets,
lines) are drawn, with SMB3's donut lifts, and a scene can turn one off; the Sheets tab edits them, and
a save here leaves them as they are. An SMW map's background, sky and nudge belong to its image
(Sheets tab), so a save here never writes them. Per-scene settings (water, ice, "moving",
"tide", "outlines"...) are in docs/DATA.md; where all of a level's scenes agree the level says
it, else a differing scene says so after its top: [x, lo, hi, top, {...}]. A scene's own
"group", "enemies" and "no_enemies" set in mario.json are kept as they are.
"""

import base64
import io
import json
import subprocess
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import site_settings  # tools/
import smw
import stages

from spriteboard.mario.levels import SMW_SKY, LevelCatalog, known_marks
from spriteboard.mario.scene_sets import foot_top, from_foot, size_key, tiles_of, with_walk
from spriteboard.panel import LEAST_H, LEAST_W
from spriteboard.scene import H, W
from spriteboard.sheets import find_sheet, open_sheet
from studio.tabs import areas
from studio.tabs.files import ROOT, SPRITES, THEME, dump

PAGE = ROOT / "studio" / "web" / "scenes.html"
PORT = 8765
CONFIG = ROOT / "config.json"  # the studio's --config, once it runs
BUILDING = threading.Lock()  # one build at a time

GAMES = ("SMB1", "SMB3", "SMW")
DEFAULT_ENEMIES = {
    "SMB1": {"smb1_goomba": 3, "smb1_koopa": 1, "smb1_beetle": 0.5},
    # SMW: smw.default_enemies(), per level
    "SMB3": {"smb3_goomba": 3, "smb3_koopa": 1},
}

# what the page has controls for, of a scene's own settings; the rest goes back as it came
EDITED = (
    "water",
    "underwater",
    "surface",
    "waterfall",
    "ice",
    "outlines",
    "moving",
    "tide",
    "drift",
    "off",
    "walk",
)


def current_levels(theme, write=False):
    """The levels this panel's picker edits: the 64x32 set, or scenes_by_size for this size."""
    if (W, H) == (LEAST_W, LEAST_H):
        return theme.setdefault("levels", []) if write else theme.get("levels") or []
    sets = theme.setdefault("scenes_by_size", {}) if write else theme.get("scenes_by_size") or {}
    key = size_key(W, H)
    if write:
        return sets.setdefault(key, [])
    return sets.get(key) or []


def map_water(cat, sheet, lid):
    """Where a map is under water, for a new scene's: {"group": whether its level is in the water
    group, "areas": [[rect, true / false / null, whether the area itself says so], ...]}."""
    level = {"sheet": sheet, **({"level": lid} if lid else {})}
    group = cat.group_id(level) == "water"
    return {
        "group": group,
        "areas": [
            [
                a["rect"],
                a.get("underwater", cat.group_id(level, None, a) == "water" or None),
                "underwater" in a,
            ]
            for a in cat.areas(sheet)
        ],
    }


def state():
    theme = json.loads(THEME.read_text())
    out = {
        "games": {},
        "characters": {},
        "panel": {"w": W, "h": H},
        "scene_sizes": bool(site_settings.board_settings(CONFIG).get("scene_sizes")),
    }
    chars = json.loads((SPRITES / "characters.json").read_text())
    cat = LevelCatalog()
    level_of, known = areas.sheet_levels(cat), known_marks()
    for game in GAMES:
        levels = {lv["sheet"]: lv for lv in current_levels(theme) if lv.get("game", "SMB1") == game}
        maps = []
        # a map's world: its catalog level's, in the Games tab's order
        worlds = stages.world_names(game, cat)
        for sheet, folder, title in stages.stages_in_order(game, level_of, cat):
            m = {
                "sheet": sheet,
                "title": f"{folder} - {title}",
                "name": stages.level_name(game, title),
                "world": worlds.get(level_of.get(sheet), "Other maps"),
                "level": levels.get(sheet),
                "sky": cat.map_facts(sheet).get("sky"),
                "marks": {**areas.level_marks({}), **known.get(sheet, {})},
                "added": areas.sheet_marks(theme, sheet) or areas.level_marks({}),
                "water": map_water(cat, sheet, level_of.get(sheet)),
            }
            # its maps are foreground only: a background and sky go behind
            if game == "SMW":
                # the image's own, else the mario.json entry's, else the Lunar Magic table's, or
                # a guess by the folder's world name (smw.py's _WORLD)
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
                # the fish or mist drifting in front of it, if any
                front = smw.front_layer(sheet)
                if front:
                    m["front"] = {**front, "name": "Mist" if front["adds"] else "Fish"}
                # its moving part, if the map has one
                part = cat.moving_part(sheet)
                if part:
                    m["moving"] = {
                        **part,
                        "name": (cat.sheets[part["sheet"]] or {}).get("name")
                        or part["sheet"].rsplit("/", 1)[-1],
                    }
            maps.append(m)
        cast = theme["games"][game]["cast"][0]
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


_DONUTS = {}


def donut_marks(level_name):
    """Where the last build found SMB3 donut lifts on a level's map: [[x0, x1, y of the top],
    ...]; none if not built. They come from the tiles ("games" > "donut_tiles" in mario.json)."""
    from spriteboard.mario.tiles import donut_lifts
    from spriteboard.scene import ABOVE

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
            sc = from_foot(sc)
            for x0, x1, y in donut_lifts(sc, tiles):
                found.add((sc["x"] + x0, sc["x"] + x1, sc["top"] - ABOVE + y))
    return [list(t) for t in sorted(found)]


def save(req):
    theme = json.loads(THEME.read_text())
    game, sheet = req["game"], req["sheet"]
    # [x, lo, hi, top, {"water": "none" | "underwater" | "wading" | "waterfall", "surface": rows,
    #  "ice": true | [[x0, x1], ...] | null, "outlines": "black" | "teal", "group", "enemies":
    #  {...}, "no_enemies": [...]}]: each scene's own
    opts_in = [p[4] if len(p) > 4 else {} for p in req["pieces"]]
    water = [o.get("water", "none") for o in opts_in]
    wet = [w != "none" for w in water]
    ice = [o.get("ice") or None for o in opts_in]
    ice = [True if v is True else [[int(a), int(b)] for a, b in v] if v else None for v in ice]
    teal = [o.get("outlines") == "teal" for o in opts_in]
    tiles = [
        tiles_of(lo, hi, W, o.get("walk"))
        for (_x, lo, hi, _top, *_), o in zip(req["pieces"], opts_in, strict=False)
    ]
    pieces = [
        [int(x), walk[0], walk[-1], int(top)]
        for (x, _lo, _hi, top, *_), walk in zip(req["pieces"], tiles, strict=False)
    ]
    levels = current_levels(theme, write=True)
    i = next((i for i, lv in enumerate(levels) if lv["sheet"] == sheet), None)
    # wading in an underwater level is still one of its scenes, with the surface in view
    was_wet = i is not None and levels[i].get("underwater")
    sunk = [w == "underwater" or (w == "wading" and bool(was_wet)) for w in water]
    # ...and one its area on the map puts under water needn't say so; one in an area that's dry
    # must, as the area's goes over the level's
    cat = LevelCatalog()
    by_area = [
        (cat.area_at(sheet, x, foot_top(t, H)) or {}).get("underwater") for x, _lo, _hi, t in pieces
    ]
    if not pieces:
        if i is not None:
            del levels[i]
        THEME.write_text(dump(theme))
        return {"ok": True, "removed": i is not None}
    # The most common top becomes the level's; the rest keep their own as a 4th number.
    tops = [p[3] for p in pieces]
    top = max(set(tops), key=tops.count)
    rows = []
    part = cat.moving_part(sheet) if game == "SMW" else None
    front = smw.front_layer(sheet) if game == "SMW" else None
    floating = bool(i is not None and levels[i].get("floating"))
    all_ice = all(v is True for v in ice)
    for p, o, w, sk, said, v, tl, walk in zip(
        pieces, opts_in, water, sunk, by_area, ice, teal, tiles, strict=False
    ):
        opts = {}
        if sk and not said and (said is False or not all(sunk)):
            opts["underwater"] = True  # the level (or its area) isn't, this scene is
        elif w == "none" and said:
            opts["underwater"] = False  # its area is, this scene isn't
        if w == "wading":
            opts["surface"] = max(1, min(int(o.get("surface", 8)), max(1, H - 8)))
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
                # a tide part's offsets, or a floating level's map y
                opts["tide"] = tide
        drift = o.get("drift")
        if isinstance(drift, (int, float)) and not isinstance(drift, bool) and front:
            opts["drift"] = round(drift) % smw.backgrounds()[front["id"]]["frames"][0][2]
        # the doors, pipes, nets and lines he and they don't use here
        off = {k: marks for k, marks in areas.clean_marks(o.get("off") or {}).items() if marks}
        if off:
            opts["off"] = off
        for key, value in o.items():
            if key not in EDITED and value:
                # group, enemies, no_enemies, props, belt... are set in mario.json: kept
                opts[key] = value
        opts = with_walk(opts, walk)
        rows.append([*p, opts] if opts else p if p[3] != top else p[:3])
    if i is None:
        level = {
            "name": req.get("name")
            or stages.level_name(game, Path(sheet).stem.split(" Stages - ", 1)[-1]),
            "sheet": sheet,
        }
        if game != "SMB1":  # SMB1 is the default
            level["game"] = game
        # marks belong to the map: a new size's level starts with any another size already has
        others = areas.sheet_entries(theme, sheet)
        src = next((lv for lv in others if any(k in lv for k in areas.MARK_KEYS)), None)
        if src:
            for key in areas.MARK_KEYS:
                if key in src:
                    level[key] = src[key]
        # one that's already here has its group's pool, and any of its own over it
        level["enemies"] = (
            smw.default_enemies(sheet, any(wet))
            if game == "SMW"
            else dict(DEFAULT_ENEMIES.get(game, {}))
        )
        levels.append(level)
    else:
        level = levels[i]
    # the sky (and SMW's background and nudge) are the image's: the Sheets tab's. A map with none
    # yet starts with the page's guess
    if game != "SMW" and req.get("sky"):
        areas.first_sky(sheet, req["sky"])
    level["top"] = top
    level["pieces"] = rows
    if all(sunk) and (was_wet or not all(by_area)):
        level["underwater"] = True
    else:
        level.pop("underwater", None)
    if all(teal):
        level["outlines"] = "teal"
    else:
        level.pop("outlines", None)
    if all_ice:
        level["slippery"] = True
    else:
        level.pop("slippery", None)
    level.pop("day_sky", None)
    for k in ("surface", "waterfall", "ice"):
        level.pop(k, None)  # each scene says its own
    THEME.write_text(dump(theme))
    return {"ok": True, "level": level}


MOCK = False  # the studio's --mock-commands: Build scenes says what it would run


def build():
    if MOCK:
        return {"ok": True, "output": "(not run: the studio was started with --mock-commands)"}
    with BUILDING:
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
            "/marks.js",
            "/requests.js",
        ):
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
        elif path == "/panel.js":
            says = f"window.PANEL = {{w:{W},h:{H},display:[{W},{H}],scale:1}};\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(says)))
            self.end_headers()
            self.wfile.write(says)
        elif path == "/api/state":
            self._json(state())
        elif path == "/api/scenes":
            self._json(scenes())
        elif path == "/api/donuts":
            self._json(donut_marks(parse_qs(urlparse(self.path).query).get("name", [""])[0]))
        elif path == "/api/tiles":
            self._json(stage_tiles(parse_qs(urlparse(self.path).query).get("sheet", [""])[0]))
        elif path.startswith("/sprites/"):
            sheet = path[len("/sprites/") :]
            f = find_sheet(sheet)
            if f is None:
                return self.send_error(404)
            body = smw.stage_png(sheet, f)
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
        ):  # the studio asks more of its own: SettingsPage.refused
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
        except Exception as e:
            self._json({"ok": False, "error": repr(e)}, 500)


def main():
    print(f"Scene picker on http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
