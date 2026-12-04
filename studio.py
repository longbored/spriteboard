#!/usr/bin/env python3
"""Sprite board studio: a local web app for watching and steering the board.

    .venv/bin/python studio.py                  # then open http://localhost:8890
    .venv/bin/python studio.py --config config.preview.json

The Live tab shows the panel as the Pi draws it, with controls to pause, step,
slow down or fast-forward, jump to any scene, send in an enemy, and set the
time, lighting and weather. The Scenes tab is the scene picker
(tools/scene_picker.py, served here under /scenes/); what it saves and builds
shows in Live when you go back to it. The Sprites tab places each character's
and enemy's frames on its sheet (tools/sprite_picker.py), and can send what
you're working on into Live to watch it.

The engine only runs when the page asks for frames: the page asks for a short
batch at a time and plays them out on its own clock, so the picture keeps the
board's real pace whatever the connection does, and pausing the page pauses
the board. Each frame is a fixed step of game time (1/20 s, the panel's rate).
"""
import argparse
import base64
import json
import logging
import sys
import threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from main import HERE, hhmm, load_config
from spriteboard import astro
from spriteboard.mario import THEME_FILE, MarioScene
from spriteboard.scene import W, H
from spriteboard.catalog import Catalog
from spriteboard.sheets import cast_names, load_cast
from spriteboard.weather import KINDS, Weather

sys.path.insert(0, str(HERE / "tools"))
import scene_picker as picker  # noqa: E402
import sprite_picker  # noqa: E402

PAGE_DIR = HERE / "studio"
PORT = 8890
FPS = 20
STEP = 1 / FPS
MAX_BATCH = 40           # frames in one answer
MAX_SKIP = 16            # game steps per frame sent (fast-forward)
GAMES = ("SMB1", "SMB3", "SMW")
log = logging.getLogger("studio")


class Board:
    """One running board: the scene, its simulated clock and weather. Every
    method is called with the lock held."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.tz = ZoneInfo(cfg.get("timezone", "America/Denver"))
        loc = cfg.get("location", {})
        self.lat, self.lon = loc.get("lat", 40.7128), loc.get("lon", -74.0060)
        self.games = [g for g in (cfg.get("games") or GAMES)]
        self.now = datetime.now(self.tz)
        self.clock_rate = 1.0        # sim seconds of clock per second of game time (main.py's --speed)
        self.weather = Weather("clear", 10, 1.0, 50.0)
        self.gen = 0                 # bumped on every change, so the page drops frames drawn before it
        self.frame_no = 0
        self._build()

    @staticmethod
    def _files_stamp():
        """When the theme's files last changed (the picker saves mario.json; a build
        rewrites scenes.json and the scene sheets)."""
        folder = THEME_FILE.parent
        files = list(folder.glob("*.json")) + list(folder.glob("*/scenes.png")) + list(folder.glob("*/scene-tiles.png"))
        return tuple(sorted((f.name, f.stat().st_mtime) for f in files))

    def _build(self):
        self.stamp = self._files_stamp()
        self.theme = json.loads(THEME_FILE.read_text())
        clock_cfg = self.cfg.get("clock", {})
        awake = self.cfg.get("awake", ["07:00", "21:00"])
        looks = load_cast()
        names = cast_names(self.cfg.get("cast") or [n for n in ("smb1_mario", "smb1_luigi") if n in looks])
        self.scene = MarioScene(
            cast=[looks[n] for n in names], games=self.games, playlist_file=None,
            clock_size=clock_cfg.get("size", "small"), clock_corner=clock_cfg.get("corner", "top-left"),
            lat=self.lat, lon=self.lon, awake=(hhmm(awake[0]), hhmm(awake[1])),
            lights_out=hhmm(self.cfg.get("lights_out", "22:30")))
        levels = [lv for lv in self.theme["levels"] if lv.get("game", "SMB1") in self.games] or self.theme["levels"]
        self.scene_list = []         # (level, piece, label), in mario.json's order, as demo.py numbers them
        for li, lv in enumerate(self.scene.levels):
            for pi, piece in enumerate(lv["pieces"]):
                x = levels[li]["pieces"][pi][0]
                tags = [t for t, on in (("night", lv["night"]), ("underwater", piece[4]),
                                        ("indoor", piece[3] and not piece[4] and lv["game"] != "SMW")) if on]
                label = f"{lv['name'] or levels[li].get('sheet', '?')}, x={x}"
                self.scene_list.append((li, pi, label + (f" ({', '.join(tags)})" if tags else "")))

    # --- frames ---------------------------------------------------------------------

    def frames(self, n, skip):
        out = []
        for _ in range(n):
            for _ in range(skip):
                self.now += timedelta(seconds=STEP * self.clock_rate)
                img = self.scene.render(self.now, self.weather, STEP, STEP * self.clock_rate)
                self.frame_no += 1
            out.append({"px": base64.b64encode(img.tobytes()).decode("ascii"), "info": self.info()})
        return out

    def scene_index(self):
        s = self.scene
        return next((i for i, (li, pi, _) in enumerate(self.scene_list)
                     if (li, pi) == (s.level_i, s.piece_i)), None)

    def info(self):
        s, h, e = self.scene, self.scene.hero, self.scene.enemy
        game = s.level["game"]
        cast = self.theme.get("games", {}).get(game, {}).get("cast") or []
        looks = s.casts.get(game) or []
        who = cast[looks.index(h.look)] if h.look in looks and looks.index(h.look) < len(cast) else ""
        sent = getattr(self, "sent_hero", None)
        if not who and sent and sent[0] is h.look:
            who = sent[1]
        shown = s.shown or self.now
        return {
            "frame": self.frame_no,
            "time": self.now.strftime("%Y-%m-%d %H:%M:%S"),
            "shown": shown.strftime("%H:%M"),
            "scene": self.scene_index(),
            "game": game,
            "hero": who, "hero_state": h.state,
            "enemy": e.kind if e else None, "enemy_state": e.state if e else None,
            "to_minute": round(s.to_change, 1),
            "on_scene": round(s.on_piece, 1),
            "leaves_after": s.piece_seconds,
            "night": s.is_night,
            "own_sky": bool(s.indoor),      # no weather or time of day here (indoors, or SMW's own sky)
            "snow_cover": round(s.snow_cover, 2),
        }

    # --- controls -------------------------------------------------------------------

    def state(self):
        s = self.scene
        return {
            "gen": self.gen,
            "games": self.games, "all_games": list(GAMES),
            "scenes": [label for _, _, label in self.scene_list],
            "enemies": sorted(s.weights) + (["oneup"] if s.oneup else []),
            "all_enemies": sorted(s.enemy_kinds),
            "auto": s.auto,
            "time": self.now.strftime("%Y-%m-%dT%H:%M:%S"),
            "clock_rate": self.clock_rate,
            "weather": {"kind": self.weather.kind, "clouds": self.weather.clouds,
                        "intensity": self.weather.intensity},
            "weather_kinds": list(KINDS),
            "snow_cover": s.snow_cover,
            "info": self.info(),
            "note": getattr(self, "note", ""),
        }

    def control(self, c):
        s = self.scene
        act = c.get("action")
        self.note = ""
        if act == "send":                            # any sprite by name: a character walks, an enemy comes in
            entry = Catalog().get(c.get("name"))
            if entry is None:
                raise ValueError(f"no sprite called {c.get('name')!r}")
            act = "hero" if entry.kind == "character" else "spawn"
            c = {"action": act, "name": entry.name, "kind": entry.name}
        if act == "games":
            games = [g for g in c.get("games", []) if g in GAMES]
            if games and games != self.games:
                self.games = games
                self._build()
        elif act == "reload":
            if self._files_stamp() == self.stamp:
                return False                        # nothing changed: carry on as we were
            where = self.scene.level["pieces"][self.scene.piece_i][5]
            self._build()
            spot = next((i for i, (li, pi, _) in enumerate(self.scene_list)
                         if self.scene.levels[li]["pieces"][pi][5] == where), None)
            if spot is not None:
                li, pi, _ = self.scene_list[spot]
                self.scene.goto(li, pi)
            self.note = "scenes reloaded"
        elif act == "goto":
            i = int(c["scene"]) % len(self.scene_list)
            li, pi, _ = self.scene_list[i]
            s.goto(li, pi)
        elif act == "next_scene":
            i = self.scene_index() or 0
            li, pi, _ = self.scene_list[(i + int(c.get("by", 1))) % len(self.scene_list)]
            s.goto(li, pi)
        elif act == "leave":
            s.on_piece = s.piece_seconds + 1      # he heads off once clear of a minute change
        elif act == "spawn":
            kind = c.get("kind")
            if s.enemy is not None:
                self.note = f"{s.enemy.kind} is still on: send it once that's dealt with"
            else:
                s.pending = None
                if kind == "oneup":
                    s._spawn_oneup()
                elif kind in s.enemy_kinds:
                    s._spawn(kind)
                if s.enemy is not None:
                    self.note = f"{s.enemy.kind} on its way" + ("" if s.enemy.kind == kind else f" ({kind} can't come here)")
                elif s.pending:
                    self.note = f"{kind} comes once he's standing still"
                else:
                    self.note = f"{kind} can't come in right now"
        elif act == "hero":
            entry = Catalog().get(c.get("name"))
            if entry is None or entry.kind != "character":
                raise ValueError(f"no character {c.get('name')!r}")
            look = Catalog().look(entry.name)
            s.hero.look = look
            self.sent_hero = (look, c["name"])          # (for the readout: he's not in this game's cast)
            self.note = f"{c['name']} walks this scene"
        elif act == "auto":
            s.auto = bool(c.get("on"))
        elif act == "time":
            if c.get("now"):
                self.now = datetime.now(self.tz)
            else:
                self.now = datetime.fromisoformat(c["time"]).replace(tzinfo=self.tz)
            s.shown = None                          # the clock shows the new time at once
        elif act == "lighting":
            _, rise, set_, _ = astro.day_window(self.now, self.lat, self.lon)
            at = {"day": self.now.replace(hour=12, minute=0, second=0),
                  "dusk": set_ + timedelta(minutes=10), "dawn": rise - timedelta(minutes=15),
                  "night": set_ + timedelta(minutes=90)}[c["at"]]
            self.now, s.shown = at, None
        elif act == "clock_rate":
            self.clock_rate = max(0.0, min(float(c["rate"]), 600.0))
        elif act == "weather":
            w = self.weather
            kind = c.get("kind", w.kind)
            self.weather = Weather(kind if kind in KINDS else w.kind, int(c.get("clouds", w.clouds)),
                                   float(c.get("intensity", w.intensity)), w.temp)
        elif act == "snow_cover":
            s.snow_cover = max(0.0, min(float(c["value"]), 1.0))
            s.snowman = s.snow_cover >= 0.95
        else:
            raise ValueError(f"unknown action {act!r}")
        self.gen += 1
        return True


class Handler(SimpleHTTPRequestHandler):
    board: Board = None

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(PAGE_DIR), **kw)

    def log_message(self, fmt, *args):
        if "/api/frames" not in self.path:
            log.debug(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _picker(self, method):
        """The scene picker's own handlers, with /scenes stripped off the path."""
        if self.path in ("/scenes", "/scenes?"):
            self.send_response(301)
            self.send_header("Location", "/scenes/")
            self.end_headers()
            return
        self.path = self.path[len("/scenes"):]
        getattr(picker.Handler, method)(self)

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        b = self.board
        if url.path == "/scenes" or url.path.startswith("/scenes/"):
            return self._picker("do_GET")
        if url.path.startswith("/sheets/"):              # a sprite sheet, for the Sprites tab
            self.path = "/sprites/" + self.path[len("/sheets/"):]
            return picker.Handler.do_GET(self)
        if url.path == "/api/sprites":
            return self._json(sprite_picker.state())
        if url.path == "/api/state":
            with b.lock:
                return self._json(b.state())
        if url.path == "/api/frames":
            n = max(1, min(int(q.get("n", ["10"])[0]), MAX_BATCH))
            skip = max(1, min(int(q.get("skip", ["1"])[0]), MAX_SKIP))
            with b.lock:
                gen = b.gen
                return self._json({"gen": gen, "w": W, "h": H, "fps": FPS, "frames": b.frames(n, skip)})
        if url.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path.startswith("/scenes/"):
            return self._picker("do_POST")
        if urlparse(self.path).path in ("/api/sprites/save", "/api/sprites/settings"):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if urlparse(self.path).path.endswith("/settings"):
                    return self._json(sprite_picker.settings(req))
                return self._json(sprite_picker.save(req))
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
        if urlparse(self.path).path != "/api/control":
            return self._json({"error": "not found"}, 404)
        c = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        b = self.board
        with b.lock:
            try:
                changed = b.control(c)
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"error": str(err)}, 400)
            return self._json(dict(b.state(), changed=changed))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to open it to the network")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    Handler.board = Board(load_config(args.config))
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    log.info("studio on http://%s:%d", "localhost" if args.host == "127.0.0.1" else args.host, args.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
