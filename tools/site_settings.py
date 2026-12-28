"""The studio's Settings page: this install's own settings, where the code reads them,
and the two things it can do with them.

- The board's settings are config.json (or the studio's --config): the timezone,
  where the sprite sheets are, which games and characters, the clock, the dark hours
  and the panel's driver flags. Saving keeps every key it doesn't know.
- Where the board runs is .env (KEY=value lines; .env.example has them all): the
  Pi's host, user and folder to deploy to, the service's name, and the studio's
  access token. Saving keeps comments, order and unknown keys. A secret (a key
  named like TOKEN, PASSWORD, SECRET or KEY) never goes back to the browser: only
  whether it's set, and it changes only when a new value is typed.

Run where you work (the studio on your computer), it deploys to the Pi (rsync) and
restarts the board's service there (ssh). Run on the Pi itself, it restarts the
service there and shows its status and log. Which one is worked out (a Raspberry Pi
says so in /proc/device-tree/model) and can be set (SPRITEBOARD_MODE).

Every command is a fixed list of arguments, run without a shell; the values that go
in it (host, user, folder, service) are checked first. The one exception is
DEPLOY_AFTER, a command of your own that the Pi's shell runs after copying; only
this machine (not another on the network, token or not) can change it. Restarting needs root:
`sudo -n` only, so it fails rather than asks for a password (docs/SETUP.md has a
sudoers rule for just that one command).

Also a command line, for deploying from a terminal with the same settings:

    .venv/bin/python tools/site_settings.py deploy [--dry-run] [--config-too] [--restart]
"""

import hmac
import ipaddress
import json
import os
import re
import shlex
import socket
import subprocess
import sys
from pathlib import Path
from zoneinfo import available_timezones

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from spriteboard import panel
from spriteboard.clock import DEFAULT_HOURS, DEFAULT_MAX_DELAY, clock_options

ENV_FILE = HERE / ".env"
ENV_EXAMPLE = HERE / ".env.example"
GAMES = ("SMB1", "SMB3", "SMW")
GPIO_MAPPINGS = (
    "regular",
    "adafruit-hat",
    "adafruit-hat-pwm",
    "regular-pi1",
    "classic",
    "classic-pi1",
    "compute-module",
)
# what deploying leaves out: this machine's own files, and what the board doesn't need
EXCLUDES = (
    ".venv",
    "__pycache__",
    ".git",
    ".claude",
    ".DS_Store",
    ".env",
    ".env.tmp",
    "emulator_config.json",
    "/*.png",
    "Stages/",
    "Backgrounds/",
    "Overworld/",
    "NPCs/",
    "config.json",
    ".playlist.json*",
    ".pytest_cache",
    ".ruff_cache",
    ".golden*.json",
)

DEFAULTS = {
    "clock": {"hours": DEFAULT_HOURS, "max_delay": DEFAULT_MAX_DELAY},
    "panel": {"gpio_mapping": "adafruit-hat", "gpio_slowdown": 4, "brightness": 60},
}
# the display's size (spriteboard/panel.py), in "panel" too, but written only where it isn't this
SIZE = {
    "cols": panel.COLS,
    "rows": panel.ROWS,
    "chain_length": 1,
    "parallel": 1,
    "pixel_mapper": "",
    "scale": 1,
}
SIZE_LIMITS = {"chain_length": (1, 8), "parallel": (1, 3)}
MAPPER_RE = re.compile(r"^[A-Za-z0-9:;,_ -]{0,100}$")

# .env's keys: (what it is, default, check)
HOST_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$|^\[?[0-9A-Fa-f:.]+\]?$"
)
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
PATH_RE = re.compile(r"^(?!.*(^|/)\.\.(/|$))[A-Za-z0-9._/~+-]{1,200}$")
SERVICE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9@._-]{0,99}$")
ENV_KEYS = {
    "SPRITEBOARD_MODE": (
        "Where the studio runs: auto, dev (your computer: it deploys to the Pi) or pi (on the Pi)",
        "auto",
    ),
    "PI_HOST": ("The Pi's host name or address", ""),
    "PI_USER": ("The user to log in to the Pi as", ""),
    "PI_PATH": ("The board's folder on the Pi (from that user's home, or absolute)", "spriteboard"),
    "PI_SSH_HOST_KEY_ALIAS": (
        "Optional: the name the Pi's SSH host key is known by, if not PI_HOST",
        "",
    ),
    "SERVICE_NAME": ("The board's systemd service", "spriteboard"),
    "DEPLOY_EXCLUDE": (
        "Optional: more for deploying to leave out, as rsync patterns, separated by commas",
        "",
    ),
    "DEPLOY_AFTER": (
        "Optional: a command to run on the Pi, in its folder, after copying (before the restart)."
        " Only this machine can change it",
        "",
    ),
    "STUDIO_TOKEN": (
        "Optional: lets other machines on your network change settings (12+ characters)",
        "",
    ),
}
LOCAL_ONLY = ("DEPLOY_AFTER",)  # .env keys only this machine may change
SECRET_RE = re.compile(r"TOKEN|PASSWORD|PASSWD|SECRET|KEY(?!_ALIAS)", re.I)


def is_secret(key):
    return bool(SECRET_RE.search(key))


# --- .env, read and written as lines -------------------------------------------------


def read_env(path=None):
    path = path or ENV_FILE
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
            if m:
                v = m.group(2).strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                out[m.group(1)] = v
    return out


def replace_text(path, text):
    """Write beside the file, then rename, so a crash leaves the old file intact."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def write_env(changes, path=None):
    """Sets each key in changes (None removes it), keeping every other line."""
    path = path or ENV_FILE
    lines = path.read_text().splitlines() if path.exists() else []
    done = set()
    for i, line in enumerate(lines):
        m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if m and m.group(1) in changes:
            k = m.group(1)
            lines[i] = None if changes[k] is None else f"{k}={quote(changes[k])}"
            done.add(k)
    lines = [ln for ln in lines if ln is not None]
    for k, v in changes.items():
        if k not in done and v is not None:
            lines.append(f"{k}={quote(v)}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    # there may be a token in it: this user's only, from the start
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write("\n".join(lines) + "\n")
    if path.exists() and not any(is_secret(k) and v for k, v in read_env(tmp).items()):
        os.chmod(tmp, path.stat().st_mode & 0o777)
    tmp.replace(path)


def quote(v):
    return (
        v
        if re.fullmatch(r"[A-Za-z0-9._/~+@:-]*", v)
        else '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    )


def env_settings(path=None):
    """.env as the page shows it: every known key, then any other, a secret only as set or not."""
    env = read_env(path)
    out = []
    for k in list(ENV_KEYS) + [k for k in env if k not in ENV_KEYS]:
        what, default = ENV_KEYS.get(k, ("(not one the studio knows: kept as it is)", ""))
        item = {"key": k, "what": what, "default": default, "known": k in ENV_KEYS}
        if is_secret(k):
            item.update(secret=True, set=bool(env.get(k)))
        else:
            item["value"] = env.get(k, "")
        out.append(item)
    return out


def check_env(key, value):
    value = value.strip()
    if "\n" in value or "\r" in value:
        raise ValueError(f"{key}: one line only")
    if key.startswith("DEPLOY_") and len(value) > 500:
        raise ValueError(f"{key}: 500 characters at most")
    if value == "":
        return value
    checks = {
        "SPRITEBOARD_MODE": lambda v: v in ("auto", "dev", "pi"),
        "PI_HOST": HOST_RE.fullmatch,
        "PI_SSH_HOST_KEY_ALIAS": HOST_RE.fullmatch,
        "PI_USER": USER_RE.fullmatch,
        "PI_PATH": PATH_RE.fullmatch,
        "SERVICE_NAME": SERVICE_RE.fullmatch,
        "STUDIO_TOKEN": lambda v: len(v) >= 12 and not re.search(r"\s", v),
    }
    if key in checks and not checks[key](value):
        hints = {
            "SPRITEBOARD_MODE": "auto, dev or pi",
            "PI_HOST": "a host name or IP address",
            "PI_SSH_HOST_KEY_ALIAS": "a host name",
            "PI_USER": "a user name (lowercase letters, digits, _ and -)",
            "PI_PATH": "a folder: letters, digits, . _ - ~ / (no ..)",
            "SERVICE_NAME": "a systemd unit name",
            "STUDIO_TOKEN": "at least 12 characters, no spaces",
        }
        raise ValueError(f"{key}: that isn't {hints[key]}")
    return value


# --- config.json -------------------------------------------------------------------------


def board_settings(config_path):
    cfg = json.loads(config_path.read_text()) if config_path.exists() else {}
    have = cfg.get("panel", {})
    return {
        "timezone": cfg.get("timezone", ""),
        "sprites_dir": cfg.get("sprites_dir", ""),
        "games": cfg.get("games") or list(GAMES),
        "cast": cfg.get("cast") or [],
        "chaos": bool(cfg.get("chaos")),
        **clock_options(cfg),
        "dark": cfg.get("dark") or [],
        "add_marks": bool(cfg.get("studio", {}).get("add_marks")),
        "scene_sizes": bool(cfg.get("studio", {}).get("scene_sizes")),
        "gpio_mapping": have.get("gpio_mapping", "adafruit-hat"),
        "gpio_slowdown": have.get("gpio_slowdown", 4),
        "brightness": have.get("brightness", 60),
        **{k: have.get(k) or default for k, default in SIZE.items()},
    }


def panel_size(new, have):
    """The display's size from the page, checked, as "panel" has it: only what isn't the usual
    or is there already. A page that doesn't say leaves it as it is."""
    size = {k: new.get(k, have.get(k) or default) for k, default in SIZE.items()}
    for k in ("cols", "rows"):
        size[k] = int(size[k])
        if size[k] not in panel.SIDES:
            raise ValueError(f"panel: one's {k} are {', '.join(map(str, panel.SIDES))}")
    for k, (least, most) in SIZE_LIMITS.items():
        size[k] = int(size[k])
        if not least <= size[k] <= most:
            raise ValueError(f"panel: its {k.replace('_', ' ')} is {least} to {most}")
    size["pixel_mapper"] = str(size["pixel_mapper"]).strip()
    if not MAPPER_RE.match(size["pixel_mapper"]):
        raise ValueError(
            "panel: the arrangement is a pixel mapper's name, like U-mapper or Rotate:90"
        )
    size["scale"] = int(size["scale"])
    why = panel.wrong(*panel.size_of(size), size["scale"])
    if why:
        raise ValueError(f"panel: in all, {why}")
    return {k: v for k, v in size.items() if v != SIZE[k] or k in have}


def save_board(config_path, new, characters=()):
    """Checks the page's values and writes them into config.json, keeping other keys."""
    cfg = json.loads(config_path.read_text()) if config_path.exists() else {}
    tz = str(new.get("timezone", "")).strip()
    if tz and tz not in available_timezones():
        raise ValueError(f"timezone: {tz!r} isn't one (e.g. Europe/London, America/New_York)")
    sprites = str(new.get("sprites_dir", "")).strip()
    if "\n" in sprites or len(sprites) > 300:
        raise ValueError("sprites folder: one line, a path")
    games = [g for g in new.get("games", []) if g in GAMES]
    if not games:
        raise ValueError("games: at least one")
    cast = [c.strip() for c in new.get("cast", []) if c.strip()]
    unknown = [c for c in cast if characters and c not in characters]
    if unknown:
        raise ValueError(f"cast: no character called {', '.join(unknown)}")
    clock = {
        "hours": new.get("clock_hours"),
        "max_delay": new.get(
            "clock_max_delay", cfg.get("clock", {}).get("max_delay", DEFAULT_MAX_DELAY)
        ),
    }
    clock_options({"clock": clock})
    dark = new.get("dark") or []
    if dark and (
        len(dark) != 2 or not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in dark)
    ):
        raise ValueError("dark hours: from and to, as HH:MM")
    if new.get("gpio_mapping") not in GPIO_MAPPINGS:
        raise ValueError("GPIO mapping: one of " + ", ".join(GPIO_MAPPINGS))
    slow, bright = int(new.get("gpio_slowdown", 4)), int(new.get("brightness", 60))
    if not 0 <= slow <= 5 or not 1 <= bright <= 100:
        raise ValueError("GPIO slowdown is 0 to 5, brightness 1 to 100")
    for k, v in (("timezone", tz), ("sprites_dir", sprites), ("cast", cast), ("dark", dark)):
        if v:
            cfg[k] = v
        else:
            cfg.pop(k, None)
    if new.get("chaos"):
        cfg["chaos"] = True
    else:
        cfg.pop("chaos", None)
    studio = dict(cfg.get("studio") or {})
    for flag in ("add_marks", "scene_sizes"):
        if new.get(flag):
            studio[flag] = True
        else:
            studio.pop(flag, None)
    if studio:
        cfg["studio"] = studio
    else:
        cfg.pop("studio", None)
    if games != list(GAMES) or "games" in cfg:  # no "games" means all of them
        cfg["games"] = games
    # the clock and the panel: written when they're there already or differ from the default
    for k, values, default in (
        ("clock", clock, DEFAULTS["clock"]),
        (
            "panel",
            {
                "gpio_mapping": new["gpio_mapping"],
                "gpio_slowdown": slow,
                "brightness": bright,
                **panel_size(new, cfg.get("panel", {})),
            },
            DEFAULTS["panel"],
        ),
    ):
        if k in cfg or values != default:
            cfg[k] = {**cfg.get(k, {}), **values}
    replace_text(config_path, json.dumps(cfg, indent=4) + "\n")
    return cfg


# --- where it runs, and who may change it -----------------------------------------------


def detected_mode():
    model = Path("/proc/device-tree/model")
    try:
        return (
            "pi"
            if model.exists() and "raspberry pi" in model.read_text(errors="ignore").lower()
            else "dev"
        )
    except OSError:
        return "dev"


def mode(env):
    m = env.get("SPRITEBOARD_MODE", "auto")
    return m if m in ("dev", "pi") else detected_mode()


def host_ok(host_header):
    """The Host the browser asked for is this machine (an address, or its own name),
    not some other name pointed at it."""
    h = (host_header or "").strip().lower()
    host = h[1 : h.index("]")] if h.startswith("[") and "]" in h else h.rsplit(":", 1)[0]
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    me = socket.gethostname().lower().split(".")[0]
    return host in ("localhost", me, me + ".local", me + ".lan") or host.endswith(".localhost")


def access(client_ip, headers, env):
    """(may it change things, why): this machine always; another on the network only with
    the token; anywhere else never. Changes also need the studio's own request header
    (which a page on another site can't send) and this machine's name as the Host."""
    ip = ipaddress.ip_address(client_ip.split("%")[0])
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    token = env.get("STUDIO_TOKEN", "")
    if not host_ok(headers.get("Host")):
        return False, "the page was opened by a name that isn't this machine's", "other"
    if ip.is_loopback:
        return True, "you're on this machine", "local"
    if ip.is_private or ip.is_link_local:
        if not token:
            return (
                False,
                "you're on another machine on the network: set a studio token here (on this machine) to allow it",
                "lan",
            )
        given = headers.get("X-Studio-Token", "")
        if given and hmac.compare_digest(given, token):
            return True, "you're on another machine on the network, with the studio token", "lan"
        return (
            False,
            "you're on another machine on the network: enter the studio token to change things",
            "lan",
        )
    return False, "you're not on this machine or its network", "other"


def request_ok(headers):
    """A change came from the studio's own page: its header, and no other site's Origin."""
    if headers.get("X-Studio-Request") != "1":
        return False
    origin = headers.get("Origin")
    if origin:
        return origin.split("://", 1)[-1].rstrip("/") == headers.get("Host", "")
    return True


# --- the commands ------------------------------------------------------------------------


def deploy_excludes(env):
    """What deploying leaves out: EXCLUDES, then .env's own (DEPLOY_EXCLUDE)."""
    extra = [e.strip() for e in env.get("DEPLOY_EXCLUDE", "").split(",") if e.strip()]
    return list(EXCLUDES) + [e for e in extra if e not in EXCLUDES]


def after_deploy(env, at, path, ssh):
    """DEPLOY_AFTER, run over ssh in the board's folder; None when it isn't set. It's a
    shell command on the Pi by design: only this machine can set it (see studio/settings_page.py)."""
    cmd = env.get("DEPLOY_AFTER", "").strip()
    if not cmd:
        return None
    check_env("DEPLOY_AFTER", cmd)
    folder = path[2:] if path.startswith("~/") else "." if path == "~" else path
    return [*ssh, at, f"cd {shlex.quote(folder)} && {cmd}"]


def target(env):
    host, user = env.get("PI_HOST", ""), env.get("PI_USER", "")
    path, service = (
        env.get("PI_PATH", "") or "spriteboard",
        env.get("SERVICE_NAME", "") or "spriteboard",
    )
    for k, v in (("PI_HOST", host), ("PI_USER", user)):
        if not v:
            raise ValueError(f"{k} isn't set: say where the Pi is first")
        check_env(k, v)
    check_env("PI_PATH", path)
    check_env("SERVICE_NAME", service)
    alias = env.get("PI_SSH_HOST_KEY_ALIAS", "")
    if alias:
        check_env("PI_SSH_HOST_KEY_ALIAS", alias)
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"] + (
        ["-o", f"HostKeyAlias={alias}"] if alias else []
    )
    return f"{user}@{host}", path.rstrip("/"), service, ssh


def commands(action, env, config_path=None, dry_run=False, config_too=False):
    """[argv, ...] for an action, every value checked; nothing goes through a shell."""
    service = env.get("SERVICE_NAME", "") or "spriteboard"
    check_env("SERVICE_NAME", service)
    if action == "restart_local":
        return [
            ["sudo", "-n", "systemctl", "restart", service],
            ["systemctl", "is-active", service],
        ]
    if action == "status_local":
        return [
            ["systemctl", "is-active", service],
            ["journalctl", "-u", service, "-n", "40", "--no-pager"],
        ]
    at, path, service, ssh = target(env)
    if action == "deploy":
        rsync = ["rsync", "-av"] + (["--dry-run"] if dry_run else [])
        rsync += [x for e in deploy_excludes(env) for x in ("--exclude", e)]
        rsync += ["-e", shlex.join(ssh), f"{HERE}/", f"{at}:{path}/"]
        out = [rsync]
        if config_too and config_path is not None and config_path.exists():
            out.append(
                ["rsync", "-av"]
                + (["--dry-run"] if dry_run else [])
                + ["-e", shlex.join(ssh), str(config_path), f"{at}:{path}/config.json"]
            )
        after = after_deploy(env, at, path, ssh)
        if after and not dry_run:
            out.append(after)
        return out
    if action == "restart_remote":
        return [
            [*ssh, at, "sudo", "-n", "systemctl", "restart", service],
            [*ssh, at, "systemctl", "is-active", service],
        ]
    if action == "status_remote":
        return [
            [*ssh, at, "systemctl", "is-active", service],
            [*ssh, at, "journalctl", "-u", service, "-n", "40", "--no-pager"],
        ]
    raise ValueError(f"no action {action!r}")


def run(argvs, mock=False, timeout=300):
    """Runs each command in turn (stopping when one fails, but a status check goes on), and
    gives back what each printed. mock: says what it would run, runs nothing."""
    out = []
    for argv in argvs:
        if mock:
            out.append(
                {
                    "cmd": shlex.join(argv),
                    "code": 0,
                    "output": "(not run: the studio was started with --mock-commands)",
                }
            )
            continue
        try:
            p = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                stdin=subprocess.DEVNULL,
            )
            out.append(
                {
                    "cmd": shlex.join(argv),
                    "code": p.returncode,
                    "output": (p.stdout + p.stderr)[-20000:],
                }
            )
        except FileNotFoundError:
            out.append(
                {"cmd": shlex.join(argv), "code": 127, "output": f"{argv[0]} isn't on this machine"}
            )
        except subprocess.TimeoutExpired:
            out.append(
                {"cmd": shlex.join(argv), "code": 124, "output": f"stopped after {timeout} s"}
            )
        if out[-1]["code"] != 0 and not ("is-active" in argv or "journalctl" in argv):
            break
    return out


def main():
    import argparse

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("action", choices=["deploy", "restart", "status"])
    ap.add_argument(
        "--dry-run", action="store_true", help="rsync --dry-run: list what would change"
    )
    ap.add_argument(
        "--config-too", action="store_true", help="send config.json too (it's left out otherwise)"
    )
    ap.add_argument(
        "--restart", action="store_true", help="after deploying, restart the service on the Pi"
    )
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    ap.add_argument("--mock", action="store_true", help="print the commands, run nothing")
    args = ap.parse_args()
    env = read_env()
    remote = mode(env) == "dev"
    action = {
        "deploy": "deploy",
        "restart": "restart_remote" if remote else "restart_local",
        "status": "status_remote" if remote else "status_local",
    }[args.action]
    try:
        argvs = commands(action, env, args.config, args.dry_run, args.config_too)
        if args.action == "deploy" and args.restart and not args.dry_run:
            argvs += commands("restart_remote", env)
    except ValueError as e:
        sys.exit(str(e))
    code = 0
    for r in run(argvs, mock=args.mock):
        print("$", r["cmd"])
        print(r["output"], end="" if r["output"].endswith("\n") else "\n")
        code = code or r["code"]
    sys.exit(code)


if __name__ == "__main__":
    main()
