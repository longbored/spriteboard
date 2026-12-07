"""Check every scene of a game (SMW unless --game SMB1 / SMB3) with every enemy in its mix: send each in, watch it through,
and flag anything odd (never comes in, never shows, touches the hero, a thrown shot
hits him, he gets stuck, it's still going after 30 s, he stays on a donut lift long
enough for it to drop, or an error).

    .venv/bin/python tools/check_scenes.py [--game SMB1] [--kind a,b] [trials per scene and enemy, default 3]

Prints the number of runs, then one line per (level, enemy) with anything flagged.
"Never really on screen" goes by what the enemy draws (`in_view`): for Bowser's
fireballs, the flames, not their source at the room's edge."""
import sys, random, collections, traceback, zlib
import os
if os.environ.get("PYTHONHASHSEED") != "0":          # the same run every time (set order, string hashes)
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import spriteboard.mario as m
from spriteboard.sheets import load_cast
args = sys.argv[1:]
GAME = args[args.index("--game") + 1] if "--game" in args else "SMW"
if "--game" in args:
    del args[args.index("--game"):args.index("--game") + 2]
cast = load_cast()
random.seed(1)                      # (the scene's first clouds are random)
sc = m.MarioScene(cast=[cast[n] for n in ("smb1_mario", "smb1_luigi")], games=[GAME])
sc.auto = False
t0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=ZoneInfo("America/Denver"))
ONLY = None                      # --kind smb3_hammer_bro: only that enemy (or those, comma-separated)
if "--kind" in args:
    ONLY = set(args[args.index("--kind") + 1].split(","))
    del args[args.index("--kind"):args.index("--kind") + 2]
TRIALS = int(args[0]) if args else 3
issues = collections.defaultdict(list); runs = 0
for li, lv in enumerate(sc.levels):
    for pi in range(len(lv["pieces"])):
        for kind in list(lv["pieces"][pi][9]["enemies"]):
            if ONLY and kind not in ONLY:
                continue
            for trial in range(TRIALS):
                random.seed(zlib.crc32(repr((li, pi, kind, trial)).encode()))
                try:
                    sc.goto(li, pi); sc.enemy = None; sc.pending = None; sc.walking_off = []
                    t = 0
                    for _ in range(20): t += 1/30; sc.render(t0 + timedelta(seconds=t), 1/30)
                    if kind not in sc.weights: break
                    sc._spawn(kind)
                    tries = 0
                    while sc.enemy is None and tries < 90:
                        t += 1/30; tries += 1
                        if sc.pending and sc.hero.state == "idle": sc._spawn(sc.pending)
                        sc.render(t0 + timedelta(seconds=t), 1/30)
                    runs += 1
                    if sc.enemy is None:
                        issues[(lv["name"], kind)].append("never came in"); continue
                    e0 = sc.enemy; seen_on = False; stuck_hero = 0; last = None; touch = 0; shot_hits = 0
                    for n in range(30 * 30):
                        t += 1/30
                        sc.render(t0 + timedelta(seconds=t), 1/30)
                        h, e = sc.hero, sc.enemy
                        if e is not e0 and e is not None: break
                        if e is None and not any(-o.frame.w < o.x < m.W for o in sc.walking_off): break
                        if e is not None:
                            if e.state not in ("path",) and e.in_view: seen_on = True
                            if e.state == "path" and m._visible(e.x, e.lift, e.frame.h, e.frame.w): seen_on = True
                            # touching him on foot (walkers, shells sliding at him)
                            if e.state in ("walk",) and not e.still and e.on_screen and h.lift < 3 and m.edge_gap(h.x, e.x, e.frame.w) < -1:
                                touch += 1
                            if e.state == "path" and not e.passes_behind and m._touches(e.x, e.lift, e.frame.h, h.x, 0, e.frame.w, m.art_height(h.look.duck if h.ducking else h.look.stand)) and h.lift < 3:
                                touch += 1
                            hh = m.art_height(h.look.duck) if h.ducking else m.art_height(h.look.stand)
                            # what a thrower threw (and the thrower itself, while it's not to be stomped)
                            if hasattr(e, "hazards") and e.state != "fall":
                                if any(x < h.x + 14 and x + w > h.x + 2 and lift < h.lift + hh and lift + hh2 > h.lift
                                       for x, lift, w, hh2 in e.hazards()):
                                    shot_hits += 1
                            if e.shots:
                                for sx, sl, sd, age in e.shots:
                                    if e.shot_hits(sx, sl, h.x, h.lift, hh):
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
                    if sc.hero.donut_most >= getattr(sc.tune, "DONUT_TIME", float("inf")):
                        issues[(lv["name"], kind)].append(f"on a donut lift {sc.hero.donut_most:.2f} s: it'd drop")
                except Exception as ex:
                    issues[(lv["name"], kind)].append("ERROR " + repr(ex) + " " + traceback.format_exc().splitlines()[-3])
print("runs", runs)
for k, v in sorted(issues.items()):
    c = collections.Counter(v)
    print(k, dict(c))
