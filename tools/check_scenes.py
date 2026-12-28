"""Check every scene of a game (SMW unless --game SMB1 / SMB3) with every enemy in its mix: send each in, watch it through,
and flag anything odd (never comes in, never shows, touches the hero (any of it drawn
over any of him: spriteboard/mario/touch.py), a thrown shot
hits him, he gets stuck, it's still going after 30 s (longer on a wider panel), or an error). An enemy that
can't come on this panel's floor is skipped. SMB3's donut lifts
are checked on their own, with nothing about: one falls only once he's let it go, with
him hopping off it as it starts; he's never on foot over one that's falling or gone; and
no enemy comes in while one is out.

    .venv/bin/python tools/check_scenes.py [--game SMB1] [--kind a,b] [trials per scene and enemy, default 3]

Prints the number of runs, then one line per (level, enemy) with anything flagged.
"Never really on screen" goes by what the enemy draws (`in_view`): for Bowser's
fireballs, the flames, not their source at the room's edge."""

import collections
import copy
import os
import random
import sys
import traceback
import zlib
from concurrent.futures import ProcessPoolExecutor

# the same run every time (set order, string hashes)
if os.environ.get("PYTHONHASHSEED") != "0":
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable, *sys.argv])
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import spriteboard.mario as m
from spriteboard.mario.touch import touching
from spriteboard.sheets import load_cast, use_config

T0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=ZoneInfo("UTC"))
FRESH = None  # each worker's scene as it starts, copied for every run


def start(game):
    global FRESH
    random.seed(1)  # the scene's first clouds are random
    cast = load_cast()
    FRESH = m.MarioScene(
        cast=[cast[n] for n in ("smb1_mario", "smb1_luigi") if n in cast], games=[game]
    )
    FRESH.auto = False


def enemy_run(li, pi, kind, trial):
    """(1 if it ran, else 0; what it flagged)."""
    random.seed(zlib.crc32(repr((li, pi, kind, trial)).encode()))
    flags = []
    try:
        return _enemy_run(li, pi, kind, flags)
    except Exception as ex:
        return 1, [*flags, "ERROR " + repr(ex) + " " + traceback.format_exc().splitlines()[-3]]


def _enemy_run(li, pi, kind, flags):
    sc = copy.deepcopy(FRESH)  # each run on its own, whatever ran before it
    sc.goto(li, pi)
    sc.enemy = None
    sc.director.pending = None
    sc.walking_off = []
    t = 0
    for _ in range(20):
        t += 1 / 30
        sc.render(T0 + timedelta(seconds=t), 1 / 30)
    if kind not in sc.director.weights or not sc.director._cls(kind).available(sc):
        return 0, []
    sc.director.send(kind)
    tries = 0
    walk = max(sc.hero.tune.WALK_SPEED, 0.1)
    stands = sc.hero.stand_stretches()
    span = (
        max(s[1] for s in stands) - min(s[0] for s in stands)
        if stands
        else sc.hero.stand_max - sc.hero.stand_min
    )
    wait = max(90, round(span / walk * 30) + 40)
    while sc.enemy is None and tries < wait:
        t += 1 / 30
        tries += 1
        if sc.director.pending and sc.hero.state == "idle":
            sc.director.send(sc.director.pending)
        sc.render(T0 + timedelta(seconds=t), 1 / 30)
    if sc.enemy is None:
        return 1, ["never came in"]
    e0 = sc.enemy
    seen_on = False
    stuck_hero = 0
    last = None
    touch = 0
    shot_hits = 0
    watch = max(30, round(30 * m.W / 64))  # a wider panel takes longer to cross
    for _n in range(watch * 30):
        t += 1 / 30
        sc.render(T0 + timedelta(seconds=t), 1 / 30)
        h, e = sc.hero, sc.enemy
        if e is not e0 and e is not None:
            break
        if e is None and not any(-o.frame.w < o.x < m.W for o in sc.walking_off):
            break
        if e is not None:
            if e.state not in ("path",) and e.in_view:
                seen_on = True
            if e.state == "path" and m._visible(e.x, e.lift, e.frame.h, e.frame.w):
                seen_on = True
            hh = m.art_height(h.look.duck) if h.ducking else m.art_height(h.look.stand)
            # what a thrower threw (and the thrower itself, while it's not to be stomped)
            threw = hasattr(e, "hazards") and e.state != "fall"
            if threw and any(
                x < h.x + 14 and x + w > h.x + 2 and lift < h.lift + hh and lift + hh2 > h.lift
                for x, lift, w, hh2 in e.hazards()
            ):
                shot_hits += 1
            if e.shots:
                for sx, sl, _sd, _age in e.shots:
                    if e.shot_hits(sx, sl, h.x, h.lift, hh):
                        shot_hits += 1
        # any of it drawn over any of him, short of a stomp or what's harmless (touch.py)
        if touching(sc):
            touch += 1
        st = (h.state, round(h.x))
        stuck_hero = (
            stuck_hero + 1 if st == last and h.state in ("hunt", "kick", "carry", "shift") else 0
        )
        last = st
        if stuck_hero > 90:
            flags.append(f"hero stuck in {h.state} at {round(h.x)}")
            break
    else:
        e = sc.enemy
        flags.append(
            f"still going after {watch} s ({e and e.state}, x {e and round(e.x)}, walking off {len(sc.walking_off)})"
        )
    if not seen_on:
        flags.append("never really on screen")
    if touch > 2:
        flags.append(f"touched him {touch} frames")
    if shot_hits:
        flags.append(f"shot hit him {shot_hits} frames")
    return 1, flags


def donut_run(li, pi, trial):
    """SMB3's donut lifts, nothing about, so he may let one go (DonutLifts.quiet): 36 s of the
    scene, to the minute change's quiet spell (the scene's clock starts at :01)."""
    random.seed(zlib.crc32(repr(("donut", li, pi, trial)).encode()))
    flags = []
    try:
        sc = copy.deepcopy(FRESH)
        sc.goto(li, pi)
        sc.auto = True
        sc.enemy, sc.director.pending, sc.walking_off = None, None, []
        # no enemy comes: nothing about, so he may let one go
        sc.director.timer = 1e9
        t = 0.0
        was = None
        for _ in range(36 * 30):
            t += 1 / 30
            sc.render(
                datetime(2026, 11, 24, 12, 0, 1, tzinfo=ZoneInfo("UTC")) + timedelta(seconds=t),
                1 / 30,
            )
            if (sc.level_i, sc.stage_i) != (li, pi):
                break
            h = sc.hero
            lifts = h.donuts.lifts
            fall = [d.drop is not None for d in lifts]
            for i, d in enumerate(lifts):
                if fall[i] and not (was and was[i]) and not (h.airborne and h.hurdle):
                    flags.append(
                        "a donut lift fell with him on it (he didn't hop off as it started)"
                    )
                if not h.airborne and d.out and d.under(h.x):
                    flags.append("he stood over a donut lift that was falling or gone")
            if h.donuts.out and sc.enemy is not None:
                flags.append("an enemy came in while a donut lift was out")
            was = fall
    except Exception as ex:
        flags.append("ERROR " + repr(ex) + " " + traceback.format_exc().splitlines()[-3])
    return 0, flags


def job(what):
    kind, *how = what
    return enemy_run(*how) if kind == "enemy" else donut_run(*how)


def main():
    use_config()
    args = sys.argv[1:]
    game = args[args.index("--game") + 1] if "--game" in args else "SMW"
    if "--game" in args:
        del args[args.index("--game") : args.index("--game") + 2]
    only = None  # --kind smb3_hammer_bro: only that enemy (or those, comma-separated)
    if "--kind" in args:
        only = set(args[args.index("--kind") + 1].split(","))
        del args[args.index("--kind") : args.index("--kind") + 2]
    trials = int(args[0]) if args else 3
    start(game)
    jobs, keys = [], []
    for li, lv in enumerate(FRESH.levels):
        for pi, stage in enumerate(lv.stages):
            for kind in list(stage.enemies):
                if not only or kind in only:
                    for trial in range(trials):
                        jobs.append(("enemy", li, pi, kind, trial))
                        keys.append((lv.name, kind))
    for li, lv in enumerate(FRESH.levels):
        for pi, stage in enumerate(lv.stages):
            if stage.donuts:
                for trial in range(trials):
                    jobs.append(("donut", li, pi, trial))
                    keys.append((lv.name, "donut lifts"))
    issues, runs = collections.defaultdict(list), 0
    with ProcessPoolExecutor(initializer=start, initargs=(game,)) as pool:
        for key, (ran, flags) in zip(keys, pool.map(job, jobs, chunksize=8), strict=True):
            runs += ran
            issues[key] += flags
    print("runs", runs)
    for k, v in sorted(issues.items()):
        if v:
            print(k, dict(collections.Counter(v)))


if __name__ == "__main__":
    main()
