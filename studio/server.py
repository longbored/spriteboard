"""The studio's server: what it answers to each tab, by address (GETS and CHANGES). (studio.py
starts it.)"""

import argparse
import io
import json
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from PIL import Image

from spriteboard import panel
from spriteboard.config import CONFIG, ROOT, load_config
from spriteboard.mario.theme import NotEnough
from spriteboard.scene import H, W
from spriteboard.sheets import find_sheet, use_sheets
from studio import listing
from studio.board import FPS, Board
from studio.impact import Impact
from studio.settings_page import MAX_BODY, SettingsPage
from studio.tabs import areas, games, moves, scenes, sheets, sprites
from tools import site_settings, smw

PAGE_DIR = ROOT / "studio" / "web"
PORT = 8890
MAX_BATCH = 40  # frames in one answer
MAX_SKIP = 16  # game steps per frame sent (fast-forward)
BAD = (KeyError, ValueError, TypeError)  # a request that won't do: said back to the page
log = logging.getLogger("studio")

_thumbs = {}


def _cli_panel():
    return any(a == "--panel" or str(a).startswith("--panel=") for a in sys.argv)


def panel_changed(config_path):
    """Whether config.json's display size is not the one this process started with."""
    if _cli_panel():
        return False
    try:
        cfg = json.loads(Path(config_path).read_text()).get("panel") or {}
        want = (*panel.size_of(cfg), int(cfg.get("scale") or 1))
    except (OSError, ValueError, TypeError, AttributeError):
        return False
    return want != (*panel.current(), panel.scale())


def restart_studio():
    """Replace this process so it reads the new panel size. Size is fixed at import. Not till a
    deploy or a scene build is done; and no other starts meanwhile."""
    Handler.settings.running.acquire()
    scenes.BUILDING.acquire()
    time.sleep(0.25)  # (for the last answer to get out)
    os.environ.pop(panel.VAR, None)
    os.execv(sys.executable, [sys.executable, *sys.argv])


def _thumb(path, size):
    """A PNG of the image no bigger than size (a box), for the image browser's lists."""
    key = (str(path), path.stat().st_mtime, size)
    if key not in _thumbs:
        if len(_thumbs) > 2000:
            _thumbs.clear()
        with Image.open(path) as im:
            im = im.convert("RGBA")
            im.thumbnail((size, size), Image.NEAREST if max(im.size) <= size else Image.BILINEAR)
            buf = io.BytesIO()
            im.save(buf, "PNG")
        _thumbs[key] = buf.getvalue()
    return _thumbs[key]


@dataclass(frozen=True)
class Change:
    """A tab's change: its request goes to work(req) (a tab's own code), whose answer goes back.
    reload: the board takes up what was saved. locked: it uses the board (its lock held)."""

    work: object
    reload: bool = False
    locked: bool = False
    bad: tuple = BAD


class Handler(SimpleHTTPRequestHandler):
    timeout = 30  # s: a connection that stops halfway is dropped
    board: Board = None
    impact = Impact()
    settings = SettingsPage(site_settings)
    restart_on_resize = False
    restarting = False  # restart_studio is on its way, or waiting for a deploy or build

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(PAGE_DIR), **kw)

    def log_message(self, fmt, *args):
        if "/api/frames" not in self.path:
            log.debug(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    # --- answers --------------------------------------------------------------------

    def _json(self, obj, code=200):
        self._send(json.dumps(obj).encode(), "application/json", code)

    def _png(self, body):
        """A PNG: its bytes, a file, a PIL image, or None (404)."""
        if body is None:
            return self.send_error(404)
        if isinstance(body, Path):
            body = body.read_bytes()
        elif isinstance(body, Image.Image):
            buf = io.BytesIO()
            body.save(buf, "PNG")
            body = buf.getvalue()
        self._send(body, "image/png")

    def _send(self, body, kind, code=200):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read(self, most=None):
        n = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(n if most is None else min(n, most))

    # --- GET ------------------------------------------------------------------------

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/scenes" or url.path.startswith("/scenes/"):
            return self._picker("do_GET")
        if url.path.startswith("/sheets/"):  # a sprite sheet, by its ID
            sheet = unquote(url.path[len("/sheets/") :])
            path = find_sheet(sheet)
            return self._png(path and smw.stage_png(sheet, path))
        answer = GETS.get(url.path)
        if answer is not None:
            return answer(self, q)
        if url.path == "/":
            self.path = "/index.html"
        return super().do_GET()  # a file of web/

    def _picker(self, method):
        """The scene picker's own handlers, with /scenes stripped off the path."""
        if self.path in ("/scenes", "/scenes?"):
            self.send_response(301)
            self.send_header("Location", "/scenes/")
            self.end_headers()
            return
        self.path = self.path[len("/scenes") :]
        getattr(scenes.Handler, method)(self)

    def _with_board(self, ask):
        with self.board.lock:
            body = json.dumps(ask(self.board)).encode()
        self._send(body, "application/json")

    def _frames(self, q):
        n = max(1, min(int(q.get("n", "10")), MAX_BATCH))
        skip = max(1, min(int(q.get("skip", "1")), MAX_SKIP))
        with self.board.lock:
            gen = self.board.gen
            frames = self.board.frames(n, skip)
        return self._json({"gen": gen, "w": W, "h": H, "fps": FPS, "frames": frames})

    def _panel(self, q):
        """The scene's size, and the display's, for the pages that draw them: a script, run
        before theirs."""
        w, h = panel.current()
        says = json.dumps(
            {
                "w": W,
                "h": H,
                "display": [w, h],
                "scale": panel.scale(),
                "restarting": Handler.restarting,
            }
        )
        return self._send(f"window.PANEL = {says};\n".encode(), "text/javascript")

    def _sprites(self, q):
        state = sprites.state()
        b = self.board
        with b.lock:
            if b.scene is not None:
                levels = listing.level_mixes(b.scene)
                state.update(used_in=listing.enemy_uses(levels), oneups=listing.oneups(b.scene))
        return self._json(state)

    def _oneup(self, q):
        """A 1-up's frame in a place, or its "1UP" label."""
        with self.board.lock:
            img = listing.oneup_image(
                self.board.scene,
                q.get("game", ""),
                q.get("part", "frame"),
                q.get("where", "overground"),
            )
        return self._png(img)

    def _areas(self, q):
        """A stage's areas, its scenes and the game's levels."""
        sheet = q.get("id", "")
        if not sheet.startswith(("smb1/", "smb3/", "smw/")):
            return self._json({"error": "not a sheet"}, 400)
        state = areas.areas_state(sheet)
        state["add_marks"] = site_settings.board_settings(self.settings.config_path)["add_marks"]
        return self._json(state)

    def _image(self, q):
        """Any PNG in sprites_dir, by its path there; thumb: a small one, for the image browser."""
        found = sheets.file_path(q.get("path", ""))
        if found is not None and q.get("thumb", "").isdigit():
            return self._png(_thumb(found, min(int(q["thumb"]), 512)))
        return self._png(found)

    def _settings(self, q):
        return self._json(
            self.settings.state(self.client_address[0], self.headers, self.server.server_address[0])
        )

    # --- POST -----------------------------------------------------------------------

    def do_POST(self):
        path = urlparse(self.path).path
        refused = self.settings.refused(self.client_address[0], self.headers)
        if refused:  # (every change: see SettingsPage.refused)
            # (read and dropped: closed on an unread body, the browser gets an error, not the reason)
            self._read(MAX_BODY)
            return self._json(refused[1], refused[0])
        if path in ("/api/settings/save", "/api/settings/run"):
            code, out = self.settings.post(
                path,
                self.client_address[0],
                self.headers,
                self._read,
                self.board,
                self.server.server_address[0],
            )
            self._json(out, code)
            if (
                path == "/api/settings/save"
                and code == 200
                and out.get("board_saved")
                and Handler.restart_on_resize
                and panel_changed(self.settings.config_path)
            ):
                Handler.restarting = True
                threading.Thread(target=restart_studio, daemon=True).start()
            return
        if path.startswith("/scenes/"):
            return self._picker("do_POST")
        if path == "/api/control":
            return self._control()
        change = CHANGES.get(path)
        if change is None:
            return self._json({"error": "not found"}, 404)
        try:
            req = json.loads(self._read() or b"{}")
            if change.locked:
                with self.board.lock:
                    out = change.work(self, req)
            else:
                out = change.work(self, req)
        except change.bad as err:
            return self._json({"ok": False, "error": str(err)}, 400)
        if change.reload:
            with self.board.lock:  # the board, with what was saved
                self.board.control({"action": "reload"})
        return self._json(out)

    def _control(self):
        b = self.board
        try:
            req = json.loads(self._read() or b"{}")  # before the lock: it may be slow to come
            with b.lock:
                changed = b.control(req)
                out = dict(b.state(), changed=changed)
        except BAD as err:
            return self._json({"error": str(err)}, 400)
        return self._json(out)


def _games_tab(ask):
    """The Games tab's: ask(the query), or why it can't."""

    def answer(handler, q):
        try:
            return handler._json(ask(q))
        except ValueError as err:
            return handler._json({"error": str(err)}, 400)

    return answer


def _tab(work):
    """A tab's own function of the request, as a Change's work."""
    return lambda handler, req: work(req)


GETS = {
    "/api/state": lambda h, q: h._with_board(Board.state),
    "/api/tour": lambda h, q: h._with_board(Board.tour_state),
    "/api/frames": Handler._frames,
    "/api/settings": Handler._settings,
    "/panel.js": Handler._panel,
    # the Sprites tab
    "/api/sprites": Handler._sprites,
    "/api/oneup": Handler._oneup,
    "/api/impact": lambda h, q: h._json(h.impact.get()),
    # the Sheets tab
    "/api/sheets": lambda h, q: h._json(sheets.state()),
    "/api/sheets/detail": lambda h, q: h._json(sheets.detail(q.get("id", ""))),
    "/api/sheets/areas": Handler._areas,
    "/api/sheets/file": Handler._image,
    # the Games tab
    "/api/catalog": _games_tab(lambda q: games.state(q.get("game", "SMB1"))),
    "/api/images": _games_tab(lambda q: games.images(q.get("game", "SMB1"))),
    "/api/images/info": _games_tab(lambda q: games.image_info(q.get("path", ""))),
    # the Moves tab (it reads the tuning over again)
    "/api/games": lambda h, q: h._with_board(lambda b: moves.state()),
}

CHANGES = {
    # the Sheets tab
    "/api/sheets/choose": Change(_tab(sheets.choose), reload=True),
    "/api/sheets/areas/save": Change(_tab(areas.save_areas), reload=True),
    "/api/sheets/marks/save": Change(_tab(areas.save_marks), reload=True),
    "/api/sheets/map/save": Change(_tab(areas.save_map), reload=True),
    "/api/sheets/name/save": Change(_tab(areas.save_name), reload=True),
    "/api/sheets/motion/save": Change(_tab(areas.save_motion), reload=True),
    # the Games tab
    "/api/catalog/save": Change(_tab(games.save), reload=True),
    "/api/images/associate": Change(_tab(games.associate), reload=True),
    "/api/images/unassociate": Change(_tab(games.unassociate), reload=True),
    # the Moves tab
    "/api/games/save": Change(_tab(moves.save), reload=True),
    # the Sprites tab
    "/api/sprites/save": Change(_tab(sprites.save)),
    "/api/sprites/settings": Change(_tab(sprites.settings)),
    "/api/sprites/revert": Change(_tab(sprites.revert)),
    "/api/impact": Change(lambda h, req: {"ok": True, "id": h.impact.start(req)}),
    # the replay's scene shares the random numbers
    "/api/sprites/replay": Change(
        lambda h, req: h.board.replay(req), locked=True, bad=(*BAD, NotEnough)
    ),
}


class Server(ThreadingHTTPServer):
    """The studio's server, quiet about a browser hanging up mid-request (a reload, a
    page change, a tab closed, an idle connection dropped): nothing's wrong then."""

    daemon_threads = True  # Ctrl-C needn't wait on a page's open requests

    def handle_error(self, request, client_address):
        if isinstance(
            sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)
        ):
            return
        super().handle_error(request, client_address)


def main(about=__doc__):
    ap = argparse.ArgumentParser(
        description=about, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--panel", help="the display's size, e.g. 64x64 (default: the config's)")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to open it to the network")
    ap.add_argument(
        "--env",
        type=Path,
        default=site_settings.ENV_FILE,
        help="the .env the Settings page reads and writes",
    )
    ap.add_argument(
        "--mock-commands",
        action="store_true",
        help="the Settings page's deploy and restart, and the Scenes tab's build, are only said",
    )
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = load_config(args.config)
    use_sheets(cfg.get("sprites_dir"))
    Handler.board = Board(cfg)
    Handler.settings = SettingsPage(site_settings, args.config, args.env, mock=args.mock_commands)
    Handler.restart_on_resize = True
    scenes.MOCK = args.mock_commands
    scenes.CONFIG = args.config
    if Handler.board.lacking:
        log.warning("%s: the Sheets tab says which file is which", Handler.board.lacking)
    server = Server((args.host, args.port), Handler)
    log.info(
        "studio on http://%s:%d", "localhost" if args.host == "127.0.0.1" else args.host, args.port
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("studio stopped")
    finally:
        server.server_close()
