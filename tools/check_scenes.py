"""Check every scene of a game (SMW unless --game SMB1 / SMB3) with every enemy in its mix: send each in, watch it through,
and flag anything odd (never comes in, never shows, touches the hero (any of it drawn
over any of him: spriteboard/mario/touch.py), a thrown shot
hits him, he gets stuck, it's still going after 30 s, or an error). SMB3's donut lifts
are checked on their own, with nothing about: one falls only once he's let it go, with
him hopping off it as it starts; he's never on foot over one that's falling or gone; and
no enemy comes in while one is out.

    .venv/bin/python tools/check_scenes.py [--game SMB1] [--kind a,b] [trials per scene and enemy, default 3]

Prints the number of runs, then one line per (level, enemy) with anything flagged.
"Never really on screen" goes by what the enemy draws (`in_view`): for Bowser's
fireballs, the flames, not their source at the room's edge."""

import sys, random, collections, traceback, zlib
import os

# the same run every time (set order, string hashes)
if os.environ.get("PYTHONHASHSEED") != "0":
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import spriteboard.mario as m
from spriteboard.mario.hero import FEET
from spriteboard.mario.touch import touching
from spriteboard.sheets import load_cast

args = sys.argv[1:]
GAME = args[args.index("--game") + 1] if "--game" in args else "SMW"
if "--game" in args:
    del args[args.index("--game") : args.index("--game") + 2]
cast = load_cast()
random.seed(1)  # (the scene's first clouds are random)
sc = m.MarioScene(cast=[cast[n] for n in ("smb1_mario", "smb1_luigi")], games=[GAME])
sc.auto = False
t0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=ZoneInfo("America/Denver"))
# --kind smb3_hammer_bro: only that enemy (or those, comma-separated)
ONLY = None
if "--kind" in args:
    ONLY = set(args[args.index("--kind") + 1].split(","))
    del args[args.index("--kind") : args.index("--kind") + 2]
TRIALS = int(args[0]) if args else 3
issues = collections.defaultdict(list)
runs = 0
for li, lv in enumerate(sc.levels):
    for pi in range(len(lv["pieces"])):
        for kind in list(lv["pieces"][pi][9]["enemies"]):
            if ONLY and kind not in ONLY:
                continue
            for trial in range(TRIALS):
                random.seed(zlib.crc32(repr((li, pi, kind, trial)).encode()))
                try:
                    sc.goto(li, pi)
                    sc.enemy = None
                    sc.pending = None
                    sc.walking_off = []
                    t = 0
                    for _ in range(20):
                        t += 1 / 30
                        sc.render(t0 + timedelta(seconds=t), 1 / 30)
                    if kind not in sc.weights:
                        break
                    sc._spawn(kind)
                    tries = 0
                    while sc.enemy is None and tries < 90:
                        t += 1 / 30
                        tries += 1
                        if sc.pending and sc.hero.state == "idle":
                            sc._spawn(sc.pending)
                        sc.render(t0 + timedelta(seconds=t), 1 / 30)
                    runs += 1
                    if sc.enemy is None:
                        issues[(lv["name"], kind)].append("never came in")
                        continue
                    e0 = sc.enemy
                    seen_on = False
                    stuck_hero = 0
                    last = None
                    touch = 0
                    shot_hits = 0
                    for n in range(30 * 30):
                        t += 1 / 30
                        sc.render(t0 + timedelta(seconds=t), 1 / 30)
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
                            hh = (
                                m.art_height(h.look.duck)
                                if h.ducking
                                else m.art_height(h.look.stand)
                            )
                            # what a thrower threw (and the thrower itself, while it's not to be stomped)
                            if hasattr(e, "hazards") and e.state != "fall":
                                if any(
                                    x < h.x + 14
                                    and x + w > h.x + 2
                                    and lift < h.lift + hh
                                    and lift + hh2 > h.lift
                                    for x, lift, w, hh2 in e.hazards()
                                ):
                                    shot_hits += 1
                            if e.shots:
                                for sx, sl, sd, age in e.shots:
                                    if e.shot_hits(sx, sl, h.x, h.lift, hh):
                                        shot_hits += 1
                        # any of it drawn over any of him, short of a stomp or what's harmless (touch.py)
                        if touching(sc):
                            touch += 1
                        st = (h.state, round(h.x))
                        stuck_hero = (
                            stuck_hero + 1
                            if st == last and h.state in ("hunt", "kick", "shift")
                            else 0
                        )
                        last = st
                        if stuck_hero > 90:
                            issues[(lv["name"], kind)].append(
                                f"hero stuck in {h.state} at {round(h.x)}"
                            )
                            break
                    else:
                        e = sc.enemy
                        issues[(lv["name"], kind)].append(
                            f"still going after 30 s ({e and e.state}, x {e and round(e.x)}, walking off {len(sc.walking_off)})"
                        )
                    if not seen_on:
                        issues[(lv["name"], kind)].append("never really on screen")
                    if touch > 2:
                        issues[(lv["name"], kind)].append(f"touched him {touch} frames")
                    if shot_hits:
                        issues[(lv["name"], kind)].append(f"shot hit him {shot_hits} frames")
                except Exception as ex:
                    issues[(lv["name"], kind)].append(
                        "ERROR " + repr(ex) + " " + traceback.format_exc().splitlines()[-3]
                    )
# donut lifts (SMB3): nothing about, so he may let one go (hero.donut_quiet); 36 s of each
# scene that has them, to the minute change's quiet spell (the scene's clock starts at :01)
for li, lv in enumerate(sc.levels):
    for pi in range(len(lv["pieces"])):
        if not lv["pieces"][pi][9]["donuts"]:
            continue
        key = (lv["name"], "donut lifts")
        for trial in range(TRIALS):
            random.seed(zlib.crc32(repr(("donut", li, pi, trial)).encode()))
            try:
                sc.goto(li, pi)
                sc.auto = True
                sc.enemy, sc.pending, sc.walking_off = None, None, []
                # (no enemy comes: nothing about, so he may let one go)
                sc.enemy_timer = 1e9
                t = 0.0
                was = None
                for _ in range(36 * 30):
                    t += 1 / 30
                    sc.render(
                        datetime(2026, 11, 24, 12, 0, 1, tzinfo=ZoneInfo("America/Denver"))
                        + timedelta(seconds=t),
                        1 / 30,
                    )
                    if (sc.level_i, sc.piece_i) != (li, pi):
                        break
                    h = sc.hero
                    fall = [h.lift_drop(i) is not None for i in range(len(h.donuts))]
                    gone = [h.lift_gone(i) is not None for i in range(len(h.donuts))]
                    for i in range(len(h.donuts)):
                        if fall[i] and not (was and was[i]) and not (h.airborne and h.hurdle):
                            issues[key].append(
                                "a donut lift fell with him on it (he didn't hop off as it started)"
                            )
                        if (
                            not h.airborne
                            and (fall[i] or gone[i])
                            and int(h.x) + FEET[0] < h.donuts[i][1]
                            and int(h.x) + FEET[1] > h.donuts[i][0]
                        ):
                            issues[key].append(
                                "he stood over a donut lift that was falling or gone"
                            )
                    if any(fall) or any(gone):
                        if sc.enemy is not None:
                            issues[key].append("an enemy came in while a donut lift was out")
                    was = fall
            except Exception as ex:
                issues[key].append(
                    "ERROR " + repr(ex) + " " + traceback.format_exc().splitlines()[-3]
                )
print("runs", runs)
for k, v in sorted(issues.items()):
    c = collections.Counter(v)
    print(k, dict(c))
