"""What the studio answers, with your sprite sheets: for checking that a change meant only to
move its code around changes nothing (golden.py does the same for what the board draws).

    .venv/bin/python tools/golden_studio.py record     # before the change
    .venv/bin/python tools/golden_studio.py compare    # after it: lists any answer that differs

It copies the repo and the sheets to a temporary folder (so your own files are never touched, nor
read), runs studio.py there with the commands only said, and asks it over HTTP for everything its
pages do: each tab's data, pictures, frames with the Live controls and both tours, and a save of
each kind, with what that leaves in the files. The same code always answers the same.

What it leaves out: the pages' own files (only that they're served: they're as git has them,
so a change to one needs no new record), and the Scenes tab's build, which --mock-commands
only says (the build is tools/build_scenes.py: run it, and scenes.json should come out as git
has it).

.golden-studio.json (not kept in git) has a digest of each answer, and of each part of one that's
JSON, to say which part differs."""

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
KEPT = ROOT / ".golden-studio.json"
GAMES = ("SMB1", "SMB3", "SMW")
# the studio, its random numbers the same each time
RUN = "import random, runpy, sys; random.seed(1); sys.argv = sys.argv[1:]; sys.path.insert(0, ''); runpy.run_path('studio.py', run_name='__main__')"


def copy_repo(to):
    """What git has or would take, and the sheets."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    names = {name for name in listed.split("\0") if name}
    names |= {str(f.relative_to(ROOT)) for f in (ROOT / "spriteboard/sprites").rglob("*.png")}
    for name in names:
        if (ROOT / name).is_file():
            (to / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, to / name)


def digest(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, sort_keys=False).encode()
    return hashlib.md5(data).hexdigest()


class Studio:
    """The copy's studio, and the digest of everything it's answered."""

    def __init__(self, home):
        self.home, self.answers = home, {}
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.host = f"127.0.0.1:{port}"
        self.files = self.data_files()
        args = ["studio.py", "--config", "config.json", "--env", str(home / ".env")]
        args += ["--mock-commands", "--port", str(port)]
        self.log = (home.parent / "studio.log").open("w+")
        self.proc = subprocess.Popen(
            [sys.executable, "-c", RUN, *args],
            cwd=home,
            env={**os.environ, "PYTHONHASHSEED": "0"},
            stdout=self.log,
            stderr=self.log,
        )
        for _ in range(300):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                return
            except OSError:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.1)
        self.log.seek(0)
        sys.exit("the studio didn't start:\n" + self.log.read())

    def stop(self):
        self.proc.terminate()
        self.proc.wait()
        self.log.close()

    def data_files(self):
        found = [*self.home.glob("*.json"), self.home / ".env"]
        found += (self.home / "spriteboard/sprites").glob("*.json")
        return {f.name: f.read_bytes() for f in found if f.exists()}

    def fetch(self, path, data=None):
        """(status, content type, the body, its folder and port taken out of it)."""
        headers = {} if data is None else {"X-Studio-Request": "1"}
        req = urllib.request.Request(
            f"http://{self.host}{path}",
            None if data is None else json.dumps(data).encode(),
            headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                status, kind, body = r.status, r.headers["Content-Type"], r.read()
        except urllib.error.HTTPError as err:
            status, kind, body = err.code, err.headers["Content-Type"], err.read()
        for mine, said in ((str(self.home), "<repo>"), (self.host, "<host>")):
            body = body.replace(mine.encode(), said.encode())
        return status, kind, body

    def keep(self, name, status, kind, body):
        """Its digest under this name; the answer, from JSON if it is."""
        out = json.loads(body) if kind == "application/json" else body
        entry = {"status": status, "kind": kind, "all": digest(body)}
        if isinstance(out, dict):
            entry["parts"] = {k: digest(v) for k, v in out.items()}
        n = sum(re.sub(r" \(\d+\)$", "", had) == name for had in self.answers)
        self.answers[name + (f" ({n + 1})" if n else "")] = entry
        return out

    def get(self, path):
        return self.keep(path, *self.fetch(path))

    def served(self, path):
        """A page or a file of one: kept as its status and type, its text given back."""
        status, kind, body = self.fetch(path)
        self.answers[path] = {"status": status, "kind": kind}
        return body.decode()

    def post(self, path, data, label="", ok=True):
        """A change, and what it did to the files. ok: it's meant to be taken."""
        status, kind, body = self.fetch(path, data)
        name = f"{path} {label}".strip()
        if (status == 200) != ok:
            sys.exit(f"{name}: {status} {body[:300]!r}")
        out = self.keep(name, status, kind, body)
        now = self.data_files()
        for f in sorted({*now, *self.files}):
            if now.get(f) != self.files.get(f):
                self.answers[f"{name}: {f}"] = {"all": digest(now.get(f, b""))}
        self.files = now
        return out


def noon(st):
    """The board's clock, off the real time."""
    st.post("/api/control", {"action": "time", "time": "2026-11-24T11:59:20"}, "time")


def look(st):
    """Every tab's data, its pages and pictures."""
    # (the pages, scripts and styles are files as git has them: only that they're served)
    page = st.served("/")
    for name in re.findall(r'(?:src|href)="([\w.-]+\.(?:js|css))"', page):
        st.served("/" + name)
    st.served("/scenes/")
    st.served("/scenes/base.css")
    st.served("/scenes/scene-list.js")
    st.get("/scenes/api/state")
    st.get("/scenes/api/tiles?sheet=smw/stages/yoshis-island-1")
    for path in ("sprites", "games", "impact", "settings", "state", "tour"):
        st.get("/api/" + path)
    for game in GAMES:
        st.get(f"/api/levels?game={game}")
        st.get(f"/api/catalog?game={game}")
        images = st.get(f"/api/images?game={game}")
        path = images["files"][0]
        for ask in ("images/info?path={}", "sheets/file?path={}", "sheets/file?thumb=64&path={}"):
            st.get("/api/" + ask.format(quote(path)))
        st.get(f"/api/oneup?game={game}&part=label")
        for where in ("overground", "underground", "underwater"):
            st.get(f"/api/oneup?game={game}&where={where}")
    for sheet in st.get("/api/sheets")["sheets"]:
        sid = sheet["id"]
        st.get(f"/api/sheets/detail?id={quote(sid)}")
        if "/stages/" in sid:
            st.get(f"/api/sheets/areas?id={quote(sid)}")
    st.get("/sheets/smb1/characters/mario-luigi")
    st.get("/scenes/sprites/smb1/characters/mario-luigi")
    for nothing in ("/nothing.js", "/sheets/nothing", "/api/sheets/areas?id=no", "/api/nothing"):
        st.get(nothing)


def play(st):
    """Live: its controls and its tours."""

    def control(action, ok=True, **how):
        return st.post("/api/control", {"action": action, **how}, f"{action} {how or ''}", ok)

    def frames(n, skip=16):
        for _ in range(n):
            st.get(f"/api/frames?n=40&skip={skip}")

    frames(3, 1)
    state = control("next_scene")
    scenes = len(state["scene_list"])
    for i in range(0, scenes, 7):
        control("goto", scene=i)
        frames(1, 1)
    control("auto", on=False)
    for kind in state["all_enemies"][::5]:
        control("send", name=kind)
        frames(1)
    control("hero", name="smb1_luigi")
    control("auto", on=True)
    control("clock_rate", rate=30)
    frames(4)
    control("clock_rate", rate=1)
    control("leave")
    frames(10)
    control("dance", ok=False)
    for how in (
        {"mode": "scenes", "with_enemy": True, "audit": True, "dwell": 3},
        {"mode": "enemies", "audit": True, "notes": True},
    ):
        control("tour", **how)
        for n in range(400):
            frames(1)
            if n == 20:
                control("tour_step", by=2)
            if json.loads(st.fetch("/api/tour")[2])["done"]:
                break
        st.get("/api/tour")
    control("games", games=["SMB3"])
    control("tour", mode="scenes")
    frames(1)
    control("goto", scene=3)
    control("games", games=list(GAMES))
    control("reload")


def save(st):
    """A save of each kind, yours and the repo's, then each tab as it is after them."""
    for to in ("mine", "repo"):
        st.post("/api/games/save", {"game": "SMW", "name": "STAR_TIME", "value": 7, "to": to}, to)
        sheet = "smb3/stages/1-1"
        areas = st.get(f"/api/sheets/areas?id={sheet}")
        at = {"sheet": sheet, "to": to}
        st.post("/api/sheets/areas/save", {**at, "areas": areas["areas"][:-1]}, to)
        st.post("/api/sheets/name/save", {**at, "name": f"Named {to}"}, to)
        smw_map = {"sheet": "smw/stages/yoshis-island-1", "to": to, "sky": [1, 2, 3]}
        st.post("/api/sheets/map/save", smw_map, to)
        part = "smw/stages/4-ludwigs-castle-1-3-background"
        motion = json.loads((st.home / "games.example.json").read_text())
        motion = motion["games"]["SMW"]["sheets"][part]["motion"]
        st.post(
            "/api/sheets/motion/save",
            {"sheet": part, "motion": {**motion, "about": f"Still, {to}."}, "to": to},
            to,
        )
        theme = json.loads((st.home / "spriteboard/sprites/mario.json").read_text())
        rex = {**theme["enemies"]["smw_rex"], "speed": 11 if to == "mine" else 12}
        enemy = {"kind": "enemy", "name": "smw_rex", "spec": rex}
        st.post("/api/sprites/save", {**enemy, "to": to}, to)
        if to == "mine":
            st.post("/api/sprites/revert", {"key": "smw_rex"})
        catalog = st.get("/api/catalog?game=SMB1")
        st.post("/api/catalog/save", {**catalog, "game": "SMB1", "to": to, "name": f"One {to}"}, to)
    st.post("/api/sprites/settings", {**enemy, "game": "SMW"})
    st.post("/api/sprites/replay", {**enemy, "seed": 5})
    st.post("/api/sheets/choose", {"id": "smb1/characters/mario-luigi", "file": None})
    image = next(iter((st.home / "spriteboard/sprites/SMB1/Playable Characters").glob("*.png")))
    image = str(image.relative_to(st.home / "spriteboard/sprites"))
    st.post("/api/images/associate", {"path": image, "sheet": "smb1/characters/mario-luigi"})
    new = st.post("/api/images/associate", {"path": image, "level": "smb1-1-1"}, "to a level")
    st.post("/api/images/unassociate", {"sheet": new["sheet"]})
    st.post("/api/settings/save", {"env": {"PI_HOST": "pi.example", "SPRITEBOARD_MODE": "dev"}})
    board = {**st.get("/api/settings")["board"], "games": ["SMB1", "SMW"], "timezone": "UTC"}
    st.post("/api/settings/save", {"board": board}, "board")
    noon(st)  # (the new settings put it back to the real time)
    st.post("/api/settings/run", {"action": "deploy", "restart": True, "config_too": True})
    st.post("/api/settings/run", {"action": "dance"}, "dance", ok=False)
    st.post("/api/nothing", {}, ok=False)
    cut = next(lv for lv in theme["levels"] if lv["sheet"] == sheet)
    x, lo, hi, *rest = cut["pieces"][0]
    piece = [x, lo, hi, rest[0] if rest else cut["top"], rest[1] if len(rest) > 1 else {}]
    st.post(
        "/scenes/api/save",
        {"game": "SMB3", "sheet": sheet, "sky": cut["sky"], "pieces": [piece]},
    )
    st.post("/scenes/api/build", {})
    # (which scenes there are: the clouds in their pictures are random, in a program of its own)
    status, kind, body = st.fetch("/scenes/api/scenes")
    cells = [{k: v for k, v in c.items() if k != "png"} for c in json.loads(body)["scenes"]]
    st.keep("/scenes/api/scenes", status, kind, json.dumps({"scenes": cells}).encode())
    st.post("/api/control", {"action": "reload"}, "after the build")
    look(st)
    st.post("/api/impact", {"tune": {"game": "SMB1", "name": "STAR_TIME", "value": 9}})
    for _ in range(600):
        state = json.loads(st.fetch("/api/impact")[2])
        if state["report"] or state["error"]:
            break
        time.sleep(0.5)
    st.get("/api/impact")


def answers():
    with tempfile.TemporaryDirectory(prefix="spriteboard-studio-") as tmp:
        home = Path(tmp).resolve() / "repo"
        copy_repo(home)
        st = Studio(home)
        try:
            noon(st)
            look(st)
            play(st)
            save(st)
        finally:
            st.stop()
        return st.answers


def differs(was, now):
    """In words, how this answer differs from what it was, or None."""
    if was is None or now is None:
        return "new" if was is None else "missing"
    if was == now:
        return None
    a, b = was.get("parts", {}), now.get("parts", {})
    parts = [k for k in {**a, **b} if a.get(k) != b.get(k)]
    if was.get("status") != now.get("status"):
        return f"status {was.get('status')}, now {now.get('status')}"
    return "differs" + (f" in {', '.join(parts)}" if parts else "")


def main():
    if sys.argv[1:] not in (["record"], ["compare"]):
        sys.exit(__doc__)
    now = answers()
    if sys.argv[1] == "record":
        KEPT.write_text(json.dumps(now, indent=0))
        print(f"recorded {len(now)} answers to {KEPT}")
        return
    was = json.loads(KEPT.read_text())
    found = {name: differs(was.get(name), now.get(name)) for name in {**was, **now}}
    found = {name: how for name, how in found.items() if how}
    print(f"{len(now)} answers: {len(found)} differ")
    for name, how in list(found.items())[:40]:
        print(f"  {name}: {how}")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
