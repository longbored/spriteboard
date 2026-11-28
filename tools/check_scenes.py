"""Check every scene of a game (SMW unless --game SMB1 / SMB3) with every enemy in its mix: send each in, watch it through,
and flag anything odd (never comes in, never shows, touches the hero, a thrown shot
hits him, he gets stuck, it's still going after 30 s, or an error).

    .venv/bin/python tools/check_scenes.py [--game SMB1] [trials per scene and enemy, default 3]

Prints the number of runs, then one line per (level, enemy) with anything flagged.
("never really on screen" for Bowser's fireballs is expected: their position is the
room's edge, off the panel.)"""
import sys, random, collections, traceback, zlib
import os
if os.environ.get("PYTHONHASHSEED") != "0":          # the same run every time (set order, string hashes)
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import spriteboard.mario as m
from spriteboard.sheets import load_cast
from spriteboard.weather import Weather
args = sys.argv[1:]
GAME = args[args.index("--game") + 1] if "--game" in args else "SMW"
if "--game" in args:
    del args[args.index("--game"):args.index("--game") + 2]
cast = load_cast()
random.seed(1)                      # (the scene's first clouds are random)
sc = m.MarioScene(cast=[cast[n] for n in ("mario", "luigi")], lat=40.0, lon=-105.0, awake=(dtime(7), dtime(21)), lights_out=dtime(22, 30), games=[GAME])
sc.auto = False
w = Weather("clear", 10, 1.0, 50.0)
t0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=ZoneInfo("America/Denver"))
TRIALS = int(args[0]) if args else 3
issues = collections.defaultdict(list); runs = 0
for li, lv in enumerate(sc.levels):
    for pi in range(len(lv["pieces"])):
        for kind in list(lv["enemies"]):
            for trial in range(TRIALS):
                random.seed(zlib.crc32(repr((li, pi, kind, trial)).encode()))
                try:
                    sc.goto(li, pi); sc.enemy = None; sc.pending = None; sc.walking_off = []
                    t = 0
                    for _ in range(20): t += 1/30; sc.render(t0 + timedelta(seconds=t), w, 1/30)
                    if kind not in sc.weights: break
                    sc._spawn(kind)
                    tries = 0
                    while sc.enemy is None and tries < 90:
                        t += 1/30; tries += 1
                        if sc.pending and sc.hero.state == "idle": sc._spawn(sc.pending)
                        sc.render(t0 + timedelta(seconds=t), w, 1/30)
                    runs += 1
                    if sc.enemy is None:
                        issues[(lv["name"], kind)].append("never came in"); continue
                    e0 = sc.enemy; seen_on = False; stuck_hero = 0; last = None; touch = 0; shot_hits = 0
                    for n in range(30 * 30):
                        t += 1/30
                        sc.render(t0 + timedelta(seconds=t), w, 1/30)
                        h, e = sc.hero, sc.enemy
                        if e is not e0 and e is not None: break
                        if e is None and not any(-o.frame.w < o.x < m.W for o in sc.walking_off): break
                        if e is not None:
                            if e.state not in ("path",) and e.on_screen: seen_on = True
                            if e.state == "path" and m._visible(e.x, e.lift, e.frame.h, e.frame.w): seen_on = True
                            # touching him on foot (walkers, shells sliding at him)
                            if e.state in ("walk",) and not e.still and e.on_screen and h.lift < 3 and m.edge_gap(h.x, e.x, e.frame.w) < -1:
                                touch += 1
                            if e.state == "path" and m._touches(e.x, e.lift, e.frame.h, h.x, 0, e.frame.w, m.art_height(h.look.duck if h.ducking else h.look.stand)) and h.lift < 3:
                                touch += 1
                            hh = m.art_height(h.look.duck) if h.ducking else m.art_height(h.look.stand)
                            if e.shots:
                                f = e.frames[e.spec["shot"]["frames"]][0]
                                for sx, sl, sd, age in e.shots:
                                    if sx - f.w/2 < h.x+14 and sx + f.w/2 > h.x+2 and sl < h.lift+hh and sl + m.art_height(f) > h.lift:
                                        shot_hits += 1
                        for o in sc.walking_off:
                            if -o.frame.w < o.x < m.W and h.lift < 3 and m.edge_gap(h.x, o.x, o.frame.w) < -1:
                                touch += 1
                        st = (h.state, round(h.x))
                        stuck_hero = stuck_hero + 1 if st == last and h.state in ("hunt", "kick", "shift") else 0
                        last = st
                        if stuck_hero > 90:
                            issues[(lv["name"], kind)].append(f"hero stuck in {h.state} at {round(h.x)}"); break
                    else:
                        e = sc.enemy
                        issues[(lv["name"], kind)].append(f"still going after 30 s ({e and e.state}, x {e and round(e.x)}, walking off {len(sc.walking_off)})")
                    if not seen_on: issues[(lv["name"], kind)].append("never really on screen")
                    if touch > 2: issues[(lv["name"], kind)].append(f"touched him {touch} frames")
                    if shot_hits: issues[(lv["name"], kind)].append(f"shot hit him {shot_hits} frames")
                except Exception as ex:
                    issues[(lv["name"], kind)].append("ERROR " + repr(ex) + " " + traceback.format_exc().splitlines()[-3])
print("runs", runs)
for k, v in sorted(issues.items()):
    c = collections.Counter(v)
    print(k, dict(c))
