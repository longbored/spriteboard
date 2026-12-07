"""Scene picker: a small local web tool for choosing a level's 64x32 scenes by
dragging boxes over its map.

    .venv/bin/python tools/scene_picker.py        # then open http://localhost:8765

It reads and writes spriteboard/sprites/mario.json (only the "pieces", "top",
"sky", "day_sky" and "underwater" of the level being saved, and for SMW its
"background" and "bg_shift", adding the level if it's new) and can run
tools/build_scenes.py afterwards. SMB1, SMB3 and SMW maps.

Underwater and keeping the level's own sky are set per scene. Where all of a
level's scenes agree, the level says it ("underwater": true, "day_sky"); where
they don't, a scene that differs says so after its top: [x, lo, hi, top,
{"underwater": true}] or {"own_sky": false}.
"""
import base64
import io
import json
import re
import subprocess
import sys
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import smw  # noqa: E402
import stages  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "spriteboard" / "sprites"
THEME = SPRITES / "mario.json"
PAGE = Path(__file__).with_name("scene_picker.html")
PORT = 8765

GAMES = ("SMB1", "SMB3", "SMW")
DEFAULT_ENEMIES = {"SMB1": {"smb1_goomba": 3, "smb1_koopa": 1, "smb1_beetle": 0.5},
                   "SMB3": {"smb3_goomba": 3, "smb3_koopa": 1}}  # SMW: smw.default_enemies(), per level


def dump(theme):
    """mario.json's own layout: 4-space indent, number lists on one line."""
    text = json.dumps(theme, indent=4)
    text = re.sub(r"\[\s*([-0-9.,\s]+?)\s*\]",
                  lambda m: "[" + ", ".join(v.strip() for v in m.group(1).split(",")) + "]", text)
    # a scene with its own settings, [x, lo, hi, top, {...}], on one line too
    text = re.sub(r"\[\s*([-0-9,\s]+?),\s*\{\s*([^{}\[\]]*?)\s*\}\s*\]",
                  lambda m: "[" + ", ".join(v.strip() for v in m.group(1).split(",")) + ", {"
                  + ", ".join(v.strip() for v in m.group(2).split(",")) + "}]", text)
    return text + "\n"


def state():
    theme = json.loads(THEME.read_text())
    out = {"games": {}, "characters": {}}
    chars = json.loads((SPRITES / "characters.json").read_text())
    for game in GAMES:
        levels = {l["sheet"]: l for l in theme["levels"] if l.get("game", "SMB1") == game}
        maps = []
        for sheet, world, title in stages.stage_files(SPRITES, game):
            m = {"sheet": sheet, "title": f"{world} - {title}", "name": stages.level_name(game, title),
                 "level": levels.get(sheet)}
            if game == "SMW":                # its maps are foreground only: a background and sky go behind
                m.update({"background": smw.default_background(world, title, sheet),
                          "sky": smw.default_sky(sheet), "number": smw.LEVELS.get(sheet, {}).get("level"),
                          "bg_y": smw.LEVELS.get(sheet, {}).get("bg_y", 0)})
            maps.append(m)
        cast = theme["games"][game]["cast"][0]
        out["games"][game] = {"maps": maps, "sky": theme["games"][game]["sky"], "hero": cast}
        out["characters"][cast] = chars[cast]
    out["smw"] = {"backgrounds": smw.backgrounds(), "skies": smw.SKIES, "placeholder": smw.PLACEHOLDER,
                  "tiles": {"sheet": smw.TILES, "key": smw.TILE_KEY, "fps": smw.TILE_FPS, "anims": smw.TILE_ANIMS}}
    return out


_TILES = {}


def stage_tiles(sheet):
    """[[x, y, name], ...]: where the stage's ?-blocks, coins... are (smw.find_tiles)."""
    if sheet not in _TILES:
        f = (SPRITES / sheet).resolve()
        if SPRITES not in f.parents or not f.is_file():
            return []
        import numpy as np
        from PIL import Image
        tiles = np.asarray(Image.open(SPRITES / smw.TILES).convert("RGB"))
        _TILES[sheet] = smw.find_tiles(np.asarray(Image.open(f).convert("RGBA")), tiles)
    return _TILES[sheet]


def save(req):
    theme = json.loads(THEME.read_text())
    game, sheet = req["game"], req["sheet"]
    # [x, lo, hi, top, {"underwater": bool, "own_sky": bool}] (the settings: else the level's)
    flags = lambda p, k: bool(p[4].get(k)) if len(p) > 4 else bool(req.get(k))
    wet = [flags(p, "underwater") for p in req["pieces"]]
    own = [flags(p, "own_sky") for p in req["pieces"]]
    pieces = [[int(x), int(lo), int(hi), int(top)] for x, lo, hi, top, *_ in req["pieces"]]
    levels = theme["levels"]
    i = next((i for i, l in enumerate(levels) if l["sheet"] == sheet), None)
    if not pieces:
        if i is not None:
            del levels[i]
        THEME.write_text(dump(theme))
        return {"ok": True, "removed": i is not None}
    # The most common top becomes the level's; the rest keep their own as a 4th number.
    tops = [p[3] for p in pieces]
    top = max(set(tops), key=tops.count)
    rows = []
    for p, w, o in zip(pieces, wet, own):
        opts = {}
        if any(wet) and not all(wet) and w:
            opts["underwater"] = True                 # the level isn't, this scene is
        if any(own) and not all(own) and not o:
            opts["own_sky"] = False                   # the level keeps its sky, this scene doesn't
        rows.append(p + [opts] if opts else p if p[3] != top else p[:3])
    if i is None:
        level = {"name": req.get("name") or stages.level_name(game, Path(sheet).stem.split(" Stages - ", 1)[-1]), "sheet": sheet}
        if game != "SMB1":                         # SMB1 is the default
            level["game"] = game
        levels.append(level)
    else:
        level = levels[i]
    level["sky"] = [int(c) for c in req["sky"]]
    level["top"] = top
    level["pieces"] = rows
    level.setdefault("enemies", smw.default_enemies(sheet, any(wet)) if game == "SMW"
                     else dict(DEFAULT_ENEMIES.get(game, {})))
    if all(wet):
        level["underwater"] = True
    else:
        level.pop("underwater", None)
    if game == "SMW" and smw.slippery(sheet):
        level["slippery"] = True             # an ice level: Mario slides
    if game == "SMW":
        level["background"] = req["background"]
        shift = [int(v) for v in req.get("bg_shift", [0, 0])]
        if any(shift):
            level["bg_shift"] = shift
        else:
            level.pop("bg_shift", None)
    if any(own):
        level["day_sky"] = level["sky"]
    else:
        level.pop("day_sky", None)
    THEME.write_text(dump(theme))
    return {"ok": True, "level": level}


def build():
    run = subprocess.run([sys.executable, str(ROOT / "tools" / "build_scenes.py")],
                         cwd=ROOT, capture_output=True, text=True, timeout=600)
    return {"ok": run.returncode == 0, "output": (run.stdout + run.stderr)[-4000:]}


def scenes():
    """Every built scene as the panel draws it (demo.py's contact sheet, cut up)."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        png, idx = Path(tmp) / "all.png", Path(tmp) / "all.json"
        run = subprocess.run([sys.executable, str(ROOT / "demo.py"), "scenes", "--sheet", str(png),
                              "--index", str(idx)], cwd=ROOT, capture_output=True, text=True, timeout=600)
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
        elif path == "/api/state":
            self._json(state())
        elif path == "/api/scenes":
            self._json(scenes())
        elif path == "/api/tiles":                  # an SMW stage's animated tiles
            self._json(stage_tiles(parse_qs(urlparse(self.path).query).get("sheet", [""])[0]))
        elif path.startswith("/sprites/"):
            f = (SPRITES / path[len("/sprites/"):]).resolve()
            if SPRITES not in f.parents or not f.is_file() or f.suffix != ".png":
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
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if path == "/api/save":
                self._json(save(req))
            elif path == "/api/build":
                self._json(build())
            else:
                self.send_error(404)
        except Exception as e:                     # shown in the page
            self._json({"ok": False, "error": repr(e)}, 500)


if __name__ == "__main__":
    print(f"Scene picker on http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
