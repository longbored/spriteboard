"""Golden traces: a fingerprint of exactly what the Mario theme draws, for checking
that a change meant only to move code around changes nothing.

    .venv/bin/python tools/golden.py record [file]     # before the change
    .venv/bin/python tools/golden.py compare [file]    # after it: lists any run that differs

The file defaults to .golden.json (not kept in git). Each run is seeded, so the same
code always draws the same frames:

  - every enemy in every scene of every game (SMW, SMB1, SMB3): sent in, then
    12 s of frames;
  - free-running play: each game for 15 minutes from just before a minute, twice
    over, with different seeds (spawning, the minute sync, scene changes, exits);
  - each level's first scene for 70 s over a minute change (its enemy timed to the
    minute).

Each run keeps two digests: of the frames drawn, and of the state (Mario's and the
enemy's state, place and lift every frame). A state that differs while the frames
don't is a rounding change too small to show; a frame that differs is a real change.

    .venv/bin/python tools/golden.py trace "SMW | Donut Plains 1 | 0 | galoomba_smw" out.txt

writes one run's state, a line a frame, to diff against the same run on the old code
(git stash, trace, git stash pop) to find where they part."""

import hashlib
import json
import os
import random
import sys
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

if os.environ.get("PYTHONHASHSEED") != "0":  # set iteration order must not vary
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable, *sys.argv])

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import spriteboard.mario as m
from spriteboard.sheets import load_cast

TZ = ZoneInfo("America/Denver")
DT = 1 / 30
CAST = load_cast()


def scene(game):
    sc = m.MarioScene(cast=[CAST[n] for n in ("smb1_mario", "smb1_luigi")], games=[game])
    return sc


def state(sc):
    h, e = sc.hero, sc.enemy
    s = [h.state, h.x, h.lift, h.dir, h.ducking]
    if e is not None:
        s += [e.kind, e.state, e.x, e.lift, e.dir]
    s += [(o.kind, o.state, o.x) for o in sc.walking_off]
    return repr(s)


class Run:
    def __init__(self):
        self.img, self.st, self.states = hashlib.md5(), hashlib.md5(), None

    def frame(self, sc, img):
        self.img.update(img.tobytes())
        s = state(sc)
        self.st.update(s.encode())
        if self.states is not None:
            self.states.append(s)

    def result(self):
        return [self.img.hexdigest(), self.st.hexdigest()]


def seed(*parts):
    random.seed(zlib.crc32("|".join(map(str, parts)).encode()))


def enemy_runs(game, keep=None):
    seed(game)  # (the scene's first clouds are random)
    sc = scene(game)
    sc.auto = False
    t0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=TZ)
    for li, lv in enumerate(sc.levels):
        for pi in range(len(lv.stages)):
            for kind in list(lv.stages[pi].enemies):
                name = f"{game} | {lv.name} | {pi} | {kind}"
                if keep and name != keep:
                    continue
                seed(game, li, pi, kind)
                run = Run()
                if keep:
                    run.states = []
                try:
                    sc.goto(li, pi)
                    sc.enemy = None
                    sc.director.pending = None
                    sc.walking_off = []
                    t = 0
                    for _ in range(20):
                        t += DT
                        sc.render(t0 + timedelta(seconds=t), DT)
                    if kind in sc.director.weights:
                        sc.director.send(kind)
                    for _ in range(360):
                        t += DT
                        if sc.enemy is None and sc.director.pending and sc.hero.state == "idle":
                            sc.director.send(sc.director.pending)
                        run.frame(sc, sc.render(t0 + timedelta(seconds=t), DT))
                    yield name, run
                except Exception as ex:
                    yield name, f"ERROR {ex!r}"


def free_runs(game, keep=None):
    for hour in (11, 20):
        name = f"{game} | free play | {hour}:59"
        if keep and name != keep:
            continue
        seed(game, "free", hour)
        sc = scene(game)
        run = Run()
        if keep:
            run.states = []
        start = datetime(2026, 11, 24, hour, 59, 30, tzinfo=TZ)
        t, dt = 0.0, 0.05
        try:
            while t < 15 * 60:
                t += dt
                run.frame(sc, sc.render(start + timedelta(seconds=t), dt))
            yield name, run
        except Exception as ex:
            yield name, f"ERROR {ex!r}"


def minute_runs(game, keep=None):
    """Each level's first scene for 70 s from just before a minute, staying there: the
    enemy timed to the minute, and what comes after it."""
    seed(game, "minute")
    sc = scene(game)
    sc.piece_seconds = 10**9
    for li, lv in enumerate(sc.levels):
        name = f"{game} | {lv.name} | minute"
        if keep and name != keep:
            continue
        seed(game, "minute", li)
        run = Run()
        if keep:
            run.states = []
        start = datetime(2026, 11, 24, 12, 4, 40, tzinfo=TZ)
        try:
            sc.goto(li, 0)
            sc.enemy = None
            sc.director.pending = None
            sc.walking_off = []
            sc.director.synced, sc.on_piece = None, 0.0
            t, dt = 0.0, 0.05
            while t < 70:
                t += dt
                run.frame(sc, sc.render(start + timedelta(seconds=t), dt))
            yield name, run
        except Exception as ex:
            yield name, f"ERROR {ex!r}"


def all_runs(keep=None):
    for game in ("SMW", "SMB1", "SMB3"):
        yield from enemy_runs(game, keep)
        yield from free_runs(game, keep)
        yield from minute_runs(game, keep)


def main():
    args = sys.argv[1:]
    if (
        not args
        or args[0] not in ("record", "compare", "trace")
        or (args[0] == "trace" and len(args) != 3)
    ):
        sys.exit(__doc__)
    mode, keep, path = args[0], None, ROOT / ".golden.json"
    if mode == "trace":
        keep, out = args[1], args[2]
    elif len(args) > 1:
        path = Path(args[1])
    if mode == "trace":  # one run's states, frame by frame
        for name, run in all_runs(keep):
            Path(out).write_text(run if isinstance(run, str) else "\n".join(run.states))
            print("states of", name, "written to", out)
        return
    results = {}
    for name, run in all_runs():
        results[name] = run if isinstance(run, str) else run.result()
    if mode == "record":
        path.write_text(json.dumps({"runs": results}, indent=0))
        errors = [n for n, r in results.items() if isinstance(r, str)]
        print(
            f"recorded {len(results)} runs to {path}"
            + (f" ({len(errors)} errors)" if errors else "")
        )
        return
    base = json.loads(path.read_text())["runs"]
    frames = [n for n in base if n in results and results[n][0] != base[n][0]]
    states = [
        n
        for n in base
        if n in results and results[n][0] == base[n][0] and results[n][1] != base[n][1]
    ]
    missing = [n for n in base if n not in results]
    new = [n for n in results if n not in base]
    print(
        f"{len(results)} runs: {len(frames)} draw differently, {len(states)} differ only in state, "
        f"{len(missing)} missing, {len(new)} new"
    )
    if frames:
        by_game = {}
        for n in frames:
            by_game[n.split(" | ")[0]] = by_game.get(n.split(" | ")[0], 0) + 1
        print(
            "  drawn differently, by game:",
            ", ".join(f"{g} {k}" for g, k in sorted(by_game.items())),
        )
    for label, names in (
        ("DRAWN DIFFERENTLY", frames),
        ("state only", states),
        ("missing", missing),
        ("new", new),
    ):
        for n in names[:40]:
            print(f"  {label}: {n}")
    sys.exit(1 if frames or missing else 0)


if __name__ == "__main__":
    main()
