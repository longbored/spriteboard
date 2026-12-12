#!/usr/bin/env python3
"""Sprite Board Studio: a local web app for watching and steering the board.

    .venv/bin/python studio.py                  # then open http://localhost:8890
    .venv/bin/python studio.py --config config.preview.json

The Live tab shows the panel as the Pi draws it, with controls to pause, step,
slow down or fast-forward, jump to any scene, send in an enemy, and set the
time. The Scenes tab is the scene picker
(tools/scene_picker.py, served here under /scenes/); what it saves and builds
shows in Live when you go back to it. The Sprites tab places each character's
and enemy's frames on its sheet (tools/sprite_picker.py), and can send what
you're working on into Live to watch it. The Sheets tab says which of your files is
which sheet, and the Moves tab tunes how each game moves (tools/tuning_editor.py).
The home page (/) has a card for each, and a small panel playing.

The engine only runs when the page asks for frames: the page asks for a short
batch at a time and plays them out on its own clock, so the picture keeps the
board's real pace whatever the connection does, and pausing the page pauses
the board. Each frame is a fixed step of game time (1/20 s, the panel's rate).
"""
import argparse
import base64
import json
import logging
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from main import HERE, load_config, local_zone
from spriteboard.mario import THEME_FILE, MarioScene
from spriteboard.mario.games import TUNING_LOCAL
from spriteboard.mario.scene import NotEnough
from spriteboard.scene import W, H
from spriteboard.catalog import Catalog
from spriteboard.sheets import (MANIFEST, MAP_EXAMPLE, MAP_LOCAL, SPRITES_LOCAL, cast_names, find_sheet, load_cast, load_theme,
                                sheet_path, sprites_dir, use_sheets)

sys.path.insert(0, str(HERE / "tools"))
import scene_picker as picker  # noqa: E402
import sheet_mapper  # noqa: E402
import site_settings  # noqa: E402
import sprite_picker  # noqa: E402
import stages  # noqa: E402
import tuning_editor  # noqa: E402

PAGE_DIR = HERE / "studio"
PORT = 8890
FPS = 20
STEP = 1 / FPS
MAX_BATCH = 40           # frames in one answer
MAX_SKIP = 16            # game steps per frame sent (fast-forward)
GAMES = ("SMB1", "SMB3", "SMW")
log = logging.getLogger("studio")


class Board:
    """One running board: the scene and its simulated clock. Every
    method is called with the lock held."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.tz = local_zone(cfg.get("timezone"))
        self.games = [g for g in (cfg.get("games") or GAMES)]
        self.now = datetime.now(self.tz)
        self.clock_rate = 1.0        # sim seconds of clock per second of game time (main.py's --speed)
        self.gen = 0                 # bumped on every change, so the page drops frames drawn before it
        self.frame_no = 0
        self._build()

    @staticmethod
    def _files_stamp():
        """When the theme's files last changed (the picker saves mario.json; a build
        rewrites scenes.json and the scene sheets; the Sheets tab saves sheets.json)."""
        folder = THEME_FILE.parent
        built = [sheet_path(s) for s in ("smw/built/scenes", "smw/built/scene-tiles", "smb3/built/scene-tiles")]
        files = list(folder.glob("*.json")) + [f for f in built if f is not None and f.exists()]
        files += [f for f in (MAP_EXAMPLE, MAP_LOCAL, SPRITES_LOCAL, TUNING_LOCAL) if f.exists()]
        return tuple(sorted((f.name, f.stat().st_mtime) for f in files))

    def _build(self):
        self.stamp = self._files_stamp()
        self.theme = load_theme(THEME_FILE)
        clock_cfg = self.cfg.get("clock", {})
        looks = load_cast()
        names = cast_names(self.cfg.get("cast") or [n for n in ("smb1_mario", "smb1_luigi") if n in looks])
        names = [n for n in names if n in looks]
        self.scene_list = []         # (level, piece, label, x, tags), by game, world, level, then x
        try:
            self.scene = MarioScene(
                cast=[looks[n] for n in names], games=self.games, playlist_file=None,
                clock_size=clock_cfg.get("size", "small"), clock_corner=clock_cfg.get("corner", "top-left"))
            self.lacking = None
        except NotEnough as e:       # (the Sheets tab still works, to find the rest)
            self.scene, self.lacking = None, f"{e} (looked in {sprites_dir()})"
            return
        for li, lv in enumerate(self.scene.levels):
            for pi, piece in enumerate(lv["pieces"]):
                x = piece[5][1]                       # (its key: level, x, top)
                floor = piece[9]
                water = ("waterfall" if floor["waterfall"] else "wading" if floor["surface"] is not None
                         else "underwater")
                ice = floor["ice"] and ("ice" if floor["ice"] is True
                                        else "ice " + " ".join(f"{a}-{b}" for a, b in floor["ice"]))
                tags = [t for t, on in (("night", lv["night"]), (water, piece[4]), (ice, ice),
                                        ("teal outlines", floor["outlines"] == "teal"),
                                        ("indoor", piece[3] and not piece[4] and lv["game"] != "SMW")) if on]
                label = f"{lv['name'] or '?'}, x={x}"
                self.scene_list.append((li, pi, label + (f" ({', '.join(tags)})" if tags else ""), x, tags))
        order = {g: i for i, g in enumerate(GAMES)}
        # each level's world and place in it, as the Scenes tab lists them (stages.py)
        # every stage of each game, as the Scenes tab lists them (the Live list shows the same)
        self.stage_at, self.stages = {}, {}
        for game in self.games:
            self.stages[game] = []
            for n, (sheet, folder, title) in enumerate(stages.stages_in_order(game)):
                self.stage_at[sheet] = (n, stages.world(game, folder), sheet)
                self.stages[game].append({"key": sheet, "world": stages.world(game, folder),
                                          "name": stages.level_name(game, title)[len(game) + 1:],
                                          "title": f"{folder} - {title}"})
        sheet_of = {(lv.get("game", "SMB1"), lv.get("name", "")): lv.get("sheet") for lv in self.theme.get("levels", [])}
        self.level_stage = [self.stage_at.get(sheet_of.get((lv["game"], lv["name"])), (len(self.stage_at), "Other", None))
                            for lv in self.scene.levels]

        def natural(text):
            return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", text)]

        def key(item):
            li, pi = item[:2]
            lv = self.scene.levels[li]
            return (order.get(lv["game"], len(order)), self.level_stage[li][0], natural(lv["name"] or ""),
                    lv["pieces"][pi][5][1])
        self.scene_list.sort(key=key)

    def replay(self, req):
        """The Sprites tab's replay of an enemy being edited (sprite_picker.replay), in a
        scene of its own, made the first time and again when the theme's files change."""
        if getattr(self, "replay_scene", None) is None or self.replay_stamp != self._files_stamp():
            self.replay_stamp = self._files_stamp()
            looks = load_cast()
            names = [n for n in cast_names(self.cfg.get("cast") or ["smb1_mario"]) if n in looks]
            clock_cfg = self.cfg.get("clock", {})
            self.replay_scene = MarioScene(cast=[looks[n] for n in names], playlist_file=None,
                                           clock_size=clock_cfg.get("size", "small"),
                                           clock_corner=clock_cfg.get("corner", "top-left"))
        return sprite_picker.replay(self.replay_scene, req)

    # --- frames ---------------------------------------------------------------------

    def frames(self, n, skip):
        out = []
        if self.scene is None:
            return out
        for _ in range(n):
            for _ in range(skip):
                self.now += timedelta(seconds=STEP * self.clock_rate)
                img = self.scene.render(self.now, STEP)
                self.frame_no += 1
            out.append({"px": base64.b64encode(img.tobytes()).decode("ascii"), "info": self.info()})
        return out

    def scene_index(self):
        s = self.scene
        return next((i for i, (li, pi, *_) in enumerate(self.scene_list)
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
            "floor": self.floor_text(),
        }

    def floor_text(self):
        """What's underfoot and round him in this scene: water and ice (and the
        enemies' teal outlines, in SMB3's dark areas, and whether it has its own mix)."""
        s, h = self.scene, self.scene.hero
        parts = []
        if h.waterfall:
            parts.append("in a waterfall")
        elif h.water_top not in (None, float("inf")):
            parts.append(f"wading (the water from row {s.floor['surface']} down)")
        elif h.water_top is not None:
            parts.append("under water")
        if h.ice is True:
            parts.append("ice")
        elif h.ice:
            parts.append("ice at x " + ", ".join(f"{a}-{b}" for a, b in h.ice))
        if s.floor["outlines"] == "teal":
            parts.append("enemies outlined in teal (a dark area)")
        if s.floor["enemies"] != s.level["enemies"]:
            parts.append("its own enemies (not the level's)")
        return "; ".join(parts)

    # --- controls -------------------------------------------------------------------

    def state(self):
        s = self.scene
        if s is None:
            return {"gen": self.gen, "lacking": self.lacking, "games": self.games, "all_games": list(GAMES),
                    "scenes": [], "scene_games": [], "scene_list": [], "note": ""}
        return {
            "gen": self.gen,
            "games": self.games, "all_games": list(GAMES),
            "scenes": [label for _, _, label, *_ in self.scene_list],
            "scene_games": [s.levels[li]["game"] for li, *_ in self.scene_list],
            "stages": self.stages,
            # for the Live page's list: by game, then level, then where in it
            "scene_list": [{"game": s.levels[li]["game"], "level": s.levels[li]["name"] or "?", "x": x, "tags": tags,
                            "world": self.level_stage[li][1], "stage": self.level_stage[li][2]}
                           for li, _, _, x, tags in self.scene_list],
            "enemies": sorted(s.weights) + (["oneup"] if s.oneup else []),
            "all_enemies": sorted(s.enemy_kinds),
            "characters": Catalog().names(kind="character"),
            "auto": s.auto,
            "time": self.now.strftime("%Y-%m-%dT%H:%M:%S"),
            "clock_rate": self.clock_rate,
            "info": self.info(),
            "note": getattr(self, "note", ""),
        }

    def control(self, c):
        s = self.scene
        act = c.get("action")
        self.note = ""
        if s is None:                                # not enough sheets: only a reload can help
            if act not in ("reload", "games"):
                raise ValueError(self.lacking)
            if act == "games":
                self.games = [g for g in c.get("games", []) if g in GAMES] or self.games
            elif self._files_stamp() == self.stamp:
                return False
            self._build()
            self.gen += 1
            return True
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
            if self.scene is None:
                self.gen += 1
                return True
            spot = next((i for i, (li, pi, *_) in enumerate(self.scene_list)
                         if self.scene.levels[li]["pieces"][pi][5] == where), None)
            if spot is not None:
                li, pi = self.scene_list[spot][:2]
                self.scene.goto(li, pi)
            self.note = "scenes reloaded"
        elif act == "goto":
            i = int(c["scene"]) % len(self.scene_list)
            li, pi = self.scene_list[i][:2]
            s.goto(li, pi)
        elif act == "next_scene":
            i = self.scene_index() or 0
            li, pi = self.scene_list[(i + int(c.get("by", 1))) % len(self.scene_list)][:2]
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
        elif act == "clock_rate":
            self.clock_rate = max(0.0, min(float(c["rate"]), 600.0))
        else:
            raise ValueError(f"unknown action {act!r}")
        self.gen += 1
        return True


class Impact:
    """The one "what would it change?" running (tools/impact.py), in a process of its
    own, as it changes the tuning while it runs; a new one stops the last."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc, self.id, self.state = None, 0, {}

    def start(self, change):
        if "tune" in change:
            t = change["tune"]
            if t.get("value") is not None:
                t["value"] = tuning_editor._checked(t["game"], t["name"], t["value"])
        elif "enemy" in change:
            sprite_picker._check("enemy", change["enemy"]["name"], change["enemy"]["spec"])
        else:
            raise ValueError("a change is a game's value (tune) or an enemy's entry (enemy)")
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            self.id += 1
            self.state = {"id": self.id, "done": 0, "of": 0, "report": None, "error": None}
            self.proc = subprocess.Popen([sys.executable, str(HERE / "tools" / "impact.py")],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         text=True, env={**os.environ, "PYTHONHASHSEED": "0"})
            threading.Thread(target=self._follow, args=(self.proc, self.id, json.dumps(change)), daemon=True).start()
            return self.id

    def _follow(self, proc, my, change):
        try:
            proc.stdin.write(change)
            proc.stdin.close()
        except OSError:
            pass
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                if self.id == my:
                    self.state.update(msg)
        err = proc.stderr.read().strip().splitlines()
        proc.wait()
        with self.lock:
            if self.id == my and self.state.get("report") is None:
                self.state["error"] = err[-1] if err else "it stopped"

    def get(self):
        with self.lock:
            return dict(self.state)


class Handler(SimpleHTTPRequestHandler):
    board: Board = None
    impact = Impact()
    config_path: Path = HERE / "config.json"        # what the Settings page reads and writes
    env_path: Path = site_settings.ENV_FILE
    mock_commands = False                           # the Settings page's commands only said, not run
    running = threading.Lock()                      # one deploy or restart at a time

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

    def _png(self, path):
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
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

    def _settings(self):
        """The Settings page: what's set, where it's from, and whether this browser may change it."""
        env = site_settings.read_env(self.env_path)
        can, why, where = site_settings.access(self.client_address[0], self.headers, env)
        detected = site_settings.detected_mode()
        mode = site_settings.mode(env)
        try:
            names = Catalog(MANIFEST.parent).names(kind="character") if MANIFEST.exists() else []
        except Exception:                           # (a broken manifest: no list, nothing else lost)
            names = []
        return {
            "can": can, "why": why, "where": where, "token_set": bool(env.get("STUDIO_TOKEN")),
            "mode": mode, "detected": detected, "set_mode": env.get("SPRITEBOARD_MODE", "auto") or "auto",
            "mock": self.mock_commands, "config_file": self._shown(self.config_path), "env_file": self._shown(self.env_path),
            "env_exists": self.env_path.exists(), "config_exists": self.config_path.exists(),
            "env": site_settings.env_settings(self.env_path), "board": site_settings.board_settings(self.config_path),
            "choices": {"games": list(site_settings.GAMES), "corners": list(site_settings.CORNERS),
                        "gpio_mappings": list(site_settings.GPIO_MAPPINGS),
                        "characters": [n for n in names if n.startswith("smb1_")],
                        "timezones": sorted(site_settings.available_timezones())},
            "listening": self.server.server_address[0],
        }

    @staticmethod
    def _shown(path):
        try:
            return str(path.resolve().relative_to(HERE))
        except ValueError:
            return str(path)

    def _settings_post(self, path):
        env = site_settings.read_env(self.env_path)
        can, why, _ = site_settings.access(self.client_address[0], self.headers, env)
        if not site_settings.request_ok(self.headers):
            return self._json({"ok": False, "error": "that didn't come from the studio's own page"}, 403)
        if not can:
            return self._json({"ok": False, "error": f"Not allowed: {why}."}, 403)
        try:
            req = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1 << 20)) or b"{}")
        except ValueError:
            return self._json({"ok": False, "error": "not JSON"}, 400)
        if path == "/api/settings/save":
            return self._settings_save(req)
        action = req.get("action")
        mode = site_settings.mode(env)
        actions = {"dev": {"deploy": "deploy", "restart": "restart_remote", "status": "status_remote"},
                   "pi": {"restart": "restart_local", "status": "status_local"}}[mode]
        if action not in actions:
            return self._json({"ok": False, "error": f"there's no {action!r} here (the studio is in {mode} mode)"}, 400)
        try:
            argvs = site_settings.commands(actions[action], env, self.config_path,
                                           dry_run=bool(req.get("dry_run")), config_too=bool(req.get("config_too")))
            if action == "deploy" and req.get("restart") and not req.get("dry_run"):
                argvs += site_settings.commands("restart_remote", env)
        except ValueError as err:
            return self._json({"ok": False, "error": str(err)}, 400)
        if not self.running.acquire(blocking=False):
            return self._json({"ok": False, "error": "another deploy or restart is still going"}, 409)
        try:
            log.info("settings: %s (%s)%s", action, mode, " [mock]" if self.mock_commands else "")
            steps = site_settings.run(argvs, mock=self.mock_commands)
        finally:
            self.running.release()
        return self._json({"ok": all(st["code"] == 0 for st in steps) and len(steps) == len(argvs) or
                           action == "status", "steps": steps, "mock": self.mock_commands})

    def _settings_save(self, req):
        out = {}
        try:
            changes, now = {}, site_settings.read_env(self.env_path)
            for key, value in (req.get("env") or {}).items():
                if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    raise ValueError(f"{key}: not a setting")
                if site_settings.is_secret(key) and value == "":
                    continue                        # a secret left blank stays as it was
                value = site_settings.check_env(key, value)
                if value != now.get(key, "") and not (value == "auto" and key == "SPRITEBOARD_MODE" and key not in now):
                    changes[key] = value            # (only what changed: the rest stays as written)
            for key in req.get("clear") or []:      # secrets the page asked to unset
                if key in now:
                    changes[key] = None
            if "board" in req:
                names = Catalog(MANIFEST.parent).names(kind="character") if MANIFEST.exists() else []
                board = dict(req["board"], cast=cast_names(req["board"].get("cast") or []))
                site_settings.save_board(self.config_path, board, names)
                out["board_saved"] = True
            if changes:
                if not self.env_path.exists() and site_settings.ENV_EXAMPLE.exists():
                    self.env_path.write_text(site_settings.ENV_EXAMPLE.read_text())   # its comments, to start
                site_settings.write_env(changes, self.env_path)
                out["env_saved"] = sorted(changes)
        except (KeyError, ValueError, TypeError) as err:
            return self._json({"ok": False, "error": str(err)}, 400)
        if out.get("board_saved"):
            b = self.board
            with b.lock:                            # the studio's board, with the new settings
                b.cfg = load_config(self.config_path)
                use_sheets(b.cfg.get("sprites_dir"))
                b.tz, b.games = local_zone(b.cfg.get("timezone")), list(b.cfg.get("games") or GAMES)
                b.now = datetime.now(b.tz)
                b.stamp = None                      # (so the reload builds it over again)
                b.control({"action": "reload"})
        return self._json(dict(self._settings(), ok=True, **out))

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        b = self.board
        if url.path == "/scenes" or url.path.startswith("/scenes/"):
            return self._picker("do_GET")
        if url.path.startswith("/sheets/"):              # a sprite sheet, for the Sprites tab
            found = find_sheet(unquote(url.path[len("/sheets/"):]))      # (by its ID)
            if found is None:
                return self.send_error(404)
            return self._png(found)
        if url.path == "/api/sprites":
            return self._json(sprite_picker.state())
        if url.path == "/api/sheets":
            return self._json(sheet_mapper.state())
        if url.path == "/api/impact":
            return self._json(self.impact.get())
        if url.path == "/api/settings":
            return self._json(self._settings())
        if url.path == "/api/games":
            with b.lock:                                 # (it reads the tuning over again)
                return self._json(tuning_editor.state())
        if url.path == "/api/sheets/detail":
            return self._json(sheet_mapper.detail(q.get("id", [""])[0]))
        if url.path == "/api/sheets/file":                # any PNG in sprites_dir, by its path there
            found = sheet_mapper.file_path(q.get("path", [""])[0])
            if found is None:
                return self.send_error(404)
            return self._png(found)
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
        if urlparse(self.path).path in ("/api/settings/save", "/api/settings/run"):
            return self._settings_post(urlparse(self.path).path)
        if urlparse(self.path).path.startswith("/scenes/"):
            return self._picker("do_POST")
        if urlparse(self.path).path in ("/api/sheets/choose", "/api/sheets/auto"):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                out = (sheet_mapper.choose(req) if urlparse(self.path).path.endswith("/choose")
                       else sheet_mapper.auto())
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
            with self.board.lock:                       # the board, with the sheets as they are now
                self.board.control({"action": "reload"})
            return self._json(out)
        if urlparse(self.path).path == "/api/impact":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                return self._json({"ok": True, "id": self.impact.start(req)})
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
        if urlparse(self.path).path == "/api/games/save":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                out = tuning_editor.save(req)
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
            with self.board.lock:                       # the board, tuned as saved
                self.board.control({"action": "reload"})
            return self._json(out)
        if urlparse(self.path).path == "/api/sprites/replay":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                with self.board.lock:                   # (the replay's scene shares the random numbers)
                    return self._json(self.board.replay(req))
            except (KeyError, ValueError, TypeError, NotEnough) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
        if urlparse(self.path).path in ("/api/sprites/save", "/api/sprites/settings", "/api/sprites/revert"):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if urlparse(self.path).path.endswith("/settings"):
                    return self._json(sprite_picker.settings(req))
                if urlparse(self.path).path.endswith("/revert"):
                    return self._json(sprite_picker.revert(req))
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
    ap.add_argument("--env", type=Path, default=site_settings.ENV_FILE, help="the .env the Settings page reads and writes")
    ap.add_argument("--mock-commands", action="store_true",
                    help="the Settings page says what it would deploy or restart, and runs nothing")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = load_config(args.config)
    use_sheets(cfg.get("sprites_dir"))      # where the sprite sheets are, if not in spriteboard/sprites
    Handler.board = Board(cfg)
    Handler.config_path, Handler.env_path, Handler.mock_commands = args.config, args.env, args.mock_commands
    if Handler.board.lacking:
        log.warning("%s: the Sheets tab says which file is which", Handler.board.lacking)
    server = Server((args.host, args.port), Handler)
    log.info("studio on http://%s:%d", "localhost" if args.host == "127.0.0.1" else args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("studio stopped")
    finally:
        server.server_close()


class Server(ThreadingHTTPServer):
    """The studio's server, quiet about a browser hanging up mid-request (a reload, a
    page change, a tab closed, an idle connection dropped): nothing's wrong then."""
    daemon_threads = True        # (Ctrl-C needn't wait on a page's open requests)

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    main()
