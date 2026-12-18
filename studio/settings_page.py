"""The studio's Settings page (the gear): config.json and .env, deploying to the Pi and
restarting the board, through tools/site_settings.py; and who may change anything in the studio
(refused): this machine, or one on its network with the studio token, from the studio's own
page."""

import json
import logging
import re
import threading
from pathlib import Path

from main import HERE
from spriteboard.catalog import Catalog
from spriteboard.sheets import MANIFEST, cast_names

log = logging.getLogger("studio")
MAX_BODY = 1 << 20
ACTIONS = {  # what the page can run, by the studio's mode
    "dev": {"deploy": "deploy", "restart": "restart_remote", "status": "status_remote"},
    "pi": {"restart": "restart_local", "status": "status_local"},
}


def _characters():
    try:
        return Catalog(MANIFEST.parent).names(kind="character") if MANIFEST.exists() else []
    except Exception:  # (a broken manifest: no list, nothing else lost)
        return []


def _shown(path):
    try:
        return str(path.resolve().relative_to(HERE))
    except ValueError:
        return str(path)


class SettingsPage:
    """config_path, env_path: the files it reads and writes. mock: its commands are only said.
    site_settings: tools/site_settings.py."""

    def __init__(self, site_settings, config_path=None, env_path=None, mock=False):
        self.site = site_settings
        self.config_path = Path(config_path or HERE / "config.json")
        self.env_path = Path(env_path or site_settings.ENV_FILE)
        self.mock = mock
        self.running = threading.Lock()  # one deploy or restart at a time

    def state(self, client_ip, headers, listening):
        """What's set, where it's from, and whether this browser may change it."""
        site = self.site
        env = site.read_env(self.env_path)
        can, why, where = site.access(client_ip, headers, env)
        names = _characters()
        return {
            "can": can,
            "why": why,
            "where": where,
            "token_set": bool(env.get("STUDIO_TOKEN")),
            "mode": site.mode(env),
            "detected": site.detected_mode(),
            "set_mode": env.get("SPRITEBOARD_MODE", "auto") or "auto",
            "mock": self.mock,
            "config_file": _shown(self.config_path),
            "env_file": _shown(self.env_path),
            "env_exists": self.env_path.exists(),
            "config_exists": self.config_path.exists(),
            "env": site.env_settings(self.env_path),
            "board": site.board_settings(self.config_path),
            "choices": {
                "games": list(site.GAMES),
                "corners": list(site.CORNERS),
                "gpio_mappings": list(site.GPIO_MAPPINGS),
                "characters": [n for n in names if n.startswith("smb1_")],
                "timezones": sorted(site.available_timezones()),
            },
            "listening": listening,
        }

    def refused(self, client_ip, headers):
        """Why this request may not change anything, as (status, answer), or None if it may: it
        must come from the studio's own page (its header, and no other site's Origin), with this
        machine's name as the Host, and from this machine or, with the studio token, one on its
        network. Every change of every tab is asked this first."""
        site = self.site
        can, why, _ = site.access(client_ip, headers, site.read_env(self.env_path))
        if not site.request_ok(headers):
            return 403, {"ok": False, "error": "that didn't come from the studio's own page"}
        if not can:
            return 403, {"ok": False, "error": f"Not allowed: {why}."}
        return None

    def post(self, path, client_ip, headers, read, board, listening):
        """A change from the page (path: /api/settings/save or /run): (status, answer). read():
        the request's body, read only once it's allowed. board: the studio's, to set up again
        with new settings. listening: the address the studio's on."""
        refused = self.refused(client_ip, headers)
        if refused:
            return refused
        env = self.site.read_env(self.env_path)
        _, _, where = self.site.access(client_ip, headers, env)
        try:
            req = json.loads(read(MAX_BODY) or b"{}")
        except ValueError:
            return 400, {"ok": False, "error": "not JSON"}
        if path == "/api/settings/save":
            return self._save(req, where == "local", (client_ip, headers, listening), board)
        return self._run(req, env)

    def _run(self, req, env):
        site, action = self.site, req.get("action")
        mode = site.mode(env)
        if action not in ACTIONS[mode]:
            return 400, {
                "ok": False,
                "error": f"there's no {action!r} here (the studio is in {mode} mode)",
            }
        try:
            argvs = site.commands(
                ACTIONS[mode][action],
                env,
                self.config_path,
                dry_run=bool(req.get("dry_run")),
                config_too=bool(req.get("config_too")),
            )
            if action == "deploy" and req.get("restart") and not req.get("dry_run"):
                argvs += site.commands("restart_remote", env)
        except ValueError as err:
            return 400, {"ok": False, "error": str(err)}
        if not self.running.acquire(blocking=False):
            return 409, {"ok": False, "error": "another deploy or restart is still going"}
        try:
            log.info("settings: %s (%s)%s", action, mode, " [mock]" if self.mock else "")
            steps = site.run(argvs, mock=self.mock)
        finally:
            self.running.release()
        ok = all(st["code"] == 0 for st in steps) and len(steps) == len(argvs)
        return 200, {"ok": ok or action == "status", "steps": steps, "mock": self.mock}

    def _save(self, req, local, asked, board):
        site, out = self.site, {}
        try:
            changes, now = {}, site.read_env(self.env_path)
            for key, value in (req.get("env") or {}).items():
                if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    raise ValueError(f"{key}: not a setting")
                if site.is_secret(key) and value == "":
                    continue  # a secret left blank stays as it was
                value = site.check_env(key, value)
                if key in site.LOCAL_ONLY and value != now.get(key, "") and not local:
                    raise ValueError(
                        f"{key}: only this machine can change it (it runs a command on the Pi)"
                    )
                if value != now.get(key, "") and not (
                    value == "auto" and key == "SPRITEBOARD_MODE" and key not in now
                ):
                    changes[key] = value  # (only what changed: the rest stays as written)
            for key in req.get("clear") or []:  # secrets the page asked to unset
                if key in now:
                    changes[key] = None
            if "board" in req:
                names = (
                    Catalog(MANIFEST.parent).names(kind="character") if MANIFEST.exists() else []
                )
                new = dict(req["board"], cast=cast_names(req["board"].get("cast") or []))
                site.save_board(self.config_path, new, names)
                out["board_saved"] = True
            if changes:
                if not self.env_path.exists() and site.ENV_EXAMPLE.exists():
                    # its comments, to start
                    self.env_path.write_text(site.ENV_EXAMPLE.read_text())
                site.write_env(changes, self.env_path)
                out["env_saved"] = sorted(changes)
        except (KeyError, ValueError, TypeError) as err:
            return 400, {"ok": False, "error": str(err)}
        if out.get("board_saved"):
            with board.lock:  # the studio's board, with the new settings
                board.use_config(self.config_path)
        return 200, dict(self.state(*asked), ok=True, **out)
