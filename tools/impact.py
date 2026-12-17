"""What a change would do, before it's made: every run it reaches, as things are and
with the change, side by side, and what differs.

    .venv/bin/python tools/impact.py < change.json

The change is one of
    {"tune": {"game": "SMW", "name": "CLEARANCE", "value": 9}}    a game's value (null: the code's)
    {"enemy": {"name": "smw_swooper", "spec": {...}}}             an enemy's entry as edited

A game's value reaches every enemy in every scene of that game (and of SMB1 and SMB3,
for an SMW value they don't set themselves); an enemy's entry, only its own scenes.
Each is sent in (the same seed both times) and watched through, and each level's
first scene is run over a minute change, for the enemy timed to the minute. Runs go
on all cores.

Prints a line of JSON as each run is done ({"done": n, "of": total}), then the report
({"report": ...}): what got worse (it touches him now, it's no longer stomped, the
minute's missed), what got better, what only moves differently, and how many runs
are the same. The studio's Moves and Sprites tabs show it (studio/server.py: /api/impact)."""

import json
import os
import random
import sys
from datetime import datetime, timedelta
from multiprocessing import get_context
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TZ = ZoneInfo("America/Denver")
DT = 1 / 30
MAX_S = 15.0  # s at most an enemy's watched for
AFTER_S = 1.0  # ...and this long after it's gone
MINUTE_DT = 0.05
TOUCHES = 2  # frames of touching that count (check_scenes' threshold)

_sc = None  # each worker's scene, and the two ways it's run
_before = _after = None


def _scene(games):
    import spriteboard.mario as m
    from spriteboard.sheets import load_cast

    cast = load_cast()
    sc = m.MarioScene(
        cast=[cast[n] for n in ("smb1_mario", "smb1_luigi") if n in cast],
        games=games,
        playlist_file=None,
    )
    sc.auto = False
    return sc


def _layers(change, theme):
    """The tuning as things are and with the change: two (repo, mine) pairs for use_overrides."""
    from spriteboard.mario.games import local_overrides, repo_overrides

    repo, mine = repo_overrides(theme), local_overrides()
    if "tune" not in change:
        return (repo, mine), (repo, mine)
    t = change["tune"]
    repo2 = {g: dict(v) for g, v in repo.items()}
    mine2 = {g: dict(v) for g, v in mine.items()}
    if t.get("value") is None:  # back to the code's
        repo2.get(t["game"], {}).pop(t["name"], None)
        mine2.get(t["game"], {}).pop(t["name"], None)
    else:
        mine2.setdefault(t["game"], {})[t["name"]] = t["value"]
    return (repo, mine), (repo2, mine2)


def _init(games, change):
    global _sc, _before, _after
    from spriteboard.mario import THEME_FILE
    from spriteboard.sheets import load_theme

    _sc = _scene(None)  # (every game's levels, numbered as plan's)
    before, after = _layers(change, load_theme(THEME_FILE))
    kind = change.get("enemy", {}).get("name")
    _before = {
        "tune": before,
        "enemy": (kind, dict(_sc.theme.catalog[kind].spec)) if kind in _sc.theme.catalog else None,
    }
    _after = {"tune": after, "enemy": (kind, change["enemy"]["spec"]) if kind else None}


def _use(way):
    from spriteboard.mario.games import use_overrides

    use_overrides(*way["tune"])
    if way["enemy"]:
        _sc.use_enemy(*way["enemy"])


def _enemy_run(li, pi, kind, seed):
    """One enemy sent into one scene and watched through: what became of it."""
    from spriteboard.mario.touch import touching

    sc = _sc
    sc.auto = False
    random.seed(seed)
    sc.goto(li, pi)
    sc.fresh_run()
    t0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=TZ)
    t = 0.0
    for _ in range(20):
        t += DT
        sc.render(t0 + timedelta(seconds=t), DT)
    if kind in sc.director.weights or kind in sc.theme.enemy_kinds:
        sc.director.send(kind)
    track, touch, stomp, came, after, start = [], 0, None, False, 0, t
    for n in range(int(MAX_S / DT)):
        if sc.enemy is None and sc.director.pending == kind and sc.hero.state == "idle":
            sc.director.send(kind)
        t += DT
        sc.render(t0 + timedelta(seconds=t), DT)
        h = sc.hero
        mine = (
            sc.enemy
            if sc.enemy is not None and sc.enemy.kind == kind
            else next((o for o in sc.walking_off if o.kind == kind), None)
        )
        if mine is not None:
            came = True
            if any(o is mine for o, _, _ in touching(sc)):
                touch += 1
            if mine.hit and stomp is None:
                stomp = round(t - start, 2)
        elif came:
            after += 1
        track.append(
            (
                (round(mine.x), round(mine.lift), mine.state) if mine is not None else None,
                round(h.x),
                round(h.lift),
                h.state,
            )
        )
        if after * DT >= AFTER_S or (not came and n * DT > 8):
            break
    return {"track": track, "touch": touch, "stomp": stomp, "came": came}


def _minute_run(li, seed):
    """A level's first scene over a minute change: when the clock comes out, from the minute."""
    sc = _sc
    sc.auto, sc.piece_seconds = True, 10**9
    random.seed(seed)
    sc.goto(li, 0)
    sc.fresh_run()
    sc.director.synced, sc.on_piece = None, 0.0
    start = datetime(2026, 11, 24, 12, 4, 40, tzinfo=TZ)
    t, pops = 0.0, []
    while t < 30:
        t += MINUTE_DT
        shown = sc.shown
        sc.render(start + timedelta(seconds=t), MINUTE_DT)
        if sc.shown is not shown and sc.shown is not None:
            pops.append((round(t - 20, 2), sc.enemy.kind if sc.enemy else None))
    sc.auto = False
    first = next((p for p in pops if p[0] > -10), None)
    return {"pop": first[0] if first else None, "by": first[1] if first else None}


def _job(job):
    """Both ways, back to back, from the same start."""
    kind, args = job[0], job[1:5] if job[0] == "enemy" else job[1:]
    out = []
    for way in (_before, _after):
        _use(way)
        out.append(_enemy_run(*args) if kind == "enemy" else _minute_run(*args))
    _use(_before)
    return job, out


def _seed(*parts):
    import zlib

    return zlib.crc32("|".join(map(str, parts)).encode())


def plan(change):
    """(games, jobs) for a change."""
    from spriteboard.mario import games as g

    sc = _scene(None)
    if "tune" in change:
        t = change["tune"]
        games = [t["game"]]
        if t["game"] == "SMW":
            games += [x for x in ("SMB1", "SMB3") if not g.own(x, t["name"])]
        kinds = None
    else:
        kind = change["enemy"]["name"]
        games = sorted(
            {lv.game for lv in sc.levels for stage in lv.stages if kind in stage.enemies}
        )
        kinds = {kind}
    jobs = []
    for li, lv in enumerate(sc.levels):
        if lv.game not in games:
            continue
        mine = False
        for pi, stage in enumerate(lv.stages):
            for kind in stage.enemies:
                if kinds is None or kind in kinds:
                    mine = True
                    trials = 1 if kinds is None else 3
                    jobs += [
                        ("enemy", li, pi, kind, _seed(li, pi, kind, n), n if trials > 1 else None)
                        for n in range(trials)
                    ]
        if mine:
            jobs.append(("minute", li, _seed("minute", li)))
    return games, jobs, sc


def _apart(a, b):
    """From when (s) two runs part, and how far apart (px) they get: Mario, it."""
    first, hero, it = None, 0, 0
    for i in range(max(len(a), len(b))):
        fa = a[i] if i < len(a) else None
        fb = b[i] if i < len(b) else None
        if fa == fb:
            continue
        if first is None:
            first = i
        if fa and fb:
            hero = max(hero, abs(fa[1] - fb[1]) + abs(fa[2] - fb[2]))
            if fa[0] and fb[0]:
                it = max(it, abs(fa[0][0] - fb[0][0]) + abs(fa[0][1] - fb[0][1]))
    return first, hero, it


def judge(sc, job, before, after):
    """What differs, as {"worse": [...], "better": [...], "moved": text or None}."""
    worse, better = [], []
    if job[0] == "minute":
        a, b = before["pop"], after["pop"]
        if a == b:
            return None
        if b is None:
            worse.append(
                f"the clock no longer comes out over the minute (it did {a:+.2f} s from it)"
            )
        elif a is None:
            better.append(f"the clock comes out {b:+.2f} s from the minute (it didn't before)")
        elif abs(b) > abs(a) + 0.05:
            worse.append(f"the clock comes out {b:+.2f} s from the minute, not {a:+.2f} s")
        elif abs(b) < abs(a) - 0.05:
            better.append(f"the clock comes out {b:+.2f} s from the minute, not {a:+.2f} s")
        else:
            return {
                "worse": [],
                "better": [],
                "moved": f"the clock comes out {b:+.2f} s from the minute, not {a:+.2f} s",
            }
        return {"worse": worse, "better": better, "moved": None}
    if before["track"] == after["track"]:
        return None
    if before["came"] and not after["came"]:
        worse.append("it never comes in now")
    ta, tb = before["touch"] > TOUCHES, after["touch"] > TOUCHES
    if tb and not ta:
        worse.append(f"it touches Mario now ({after['touch'] * DT:.1f} s)")
    elif ta and not tb:
        better.append("it no longer touches Mario")
    elif ta and tb and after["touch"] > before["touch"] * 1.5:
        worse.append(
            f"it touches Mario longer ({before['touch'] * DT:.1f} → {after['touch'] * DT:.1f} s)"
        )
    sa, sb = before["stomp"], after["stomp"]
    if sa is not None and sb is None:
        worse.append(f"it's no longer stomped (it was at {sa:.1f} s)")
    elif sa is None and sb is not None:
        better.append(f"it's stomped now, at {sb:.1f} s")
    first, hero, it = _apart(before["track"], after["track"])
    moved = None
    if sa is not None and sb is not None and abs(sa - sb) >= 0.05:
        moved = f"stomped {abs(sb - sa):.1f} s {'sooner' if sb < sa else 'later'}, at {sb:.1f} s"
    elif first is not None and hero:
        moved = f"Mario goes differently from {first * DT:.1f} s (up to {hero} px off)"
    elif first is not None:
        moved = f"it goes differently from {first * DT:.1f} s (up to {it} px off); Mario's the same"
    return {
        "worse": worse,
        "better": better,
        "moved": moved,
        "shift": round(sb - sa, 2) if sa is not None and sb is not None else None,
    }


def where(sc, job):
    lv = sc.levels[job[1]]
    if job[0] == "minute":
        return f"{lv.name}, timed to the minute"
    n = len(lv.stages)
    return (
        lv.name
        + (f" ({job[2] + 1}/{n})" if n > 1 else "")
        + (f", run {job[5] + 1}" if job[5] is not None else "")
    )


def run(change, progress=None):
    games, jobs, sc = plan(change)
    found = []
    procs = max(1, min(len(jobs), (os.cpu_count() or 2) - 1))
    with get_context("spawn").Pool(procs, initializer=_init, initargs=(games, change)) as pool:
        for n, (job, (before, after)) in enumerate(pool.imap_unordered(_job, jobs, chunksize=2), 1):
            j = judge(sc, job, before, after)
            if j:
                found.append(
                    {
                        "where": where(sc, job),
                        "kind": job[3] if job[0] == "enemy" else (after["by"] or before["by"]),
                        "at": [job[1], job[2] if job[0] == "enemy" else 0],
                        "minute": job[0] == "minute",
                        "seed": job[4] if job[0] == "enemy" else None,
                        **j,
                    }
                )
            if progress:
                progress(n, len(jobs))
    found.sort(key=lambda f: (not f["worse"], not f["better"], f["kind"] or "", f["where"]))
    return {
        "games": games,
        "runs": len(jobs),
        "same": len(jobs) - len(found),
        "found": found,
        "kinds": sorted({f["kind"] for f in found if f["kind"]}),
    }


def main():
    change = json.load(sys.stdin)

    def progress(n, total):
        print(json.dumps({"done": n, "of": total}), flush=True)

    print(json.dumps({"report": run(change, progress)}), flush=True)


if __name__ == "__main__":
    # (set order, the same both ways and every time)
    if os.environ.get("PYTHONHASHSEED") != "0":
        os.environ["PYTHONHASHSEED"] = "0"
        os.execv(sys.executable, [sys.executable, *sys.argv])
    main()
