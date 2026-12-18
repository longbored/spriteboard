"""Check the clock turns over on the minute: run the SMW scenes (as on the Pi) for an
hour and a half twice over (two seeds), and count each minute change
as landed by a stomp (with how long after the minute) or caught up late (nothing could
be timed to it: ghost houses, and the scene after one).

    .venv/bin/python tools/check_sync.py [--game SMB1]"""

import collections
import os
import random
import sys

# the same run every time (set order, string hashes)
if os.environ.get("PYTHONHASHSEED") != "0":
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable, *sys.argv])
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from spriteboard.mario import MarioScene, minute_of
from spriteboard.sheets import load_cast, use_config

use_config()  # (where the sprite sheets are)
GAME = sys.argv[sys.argv.index("--game") + 1] if "--game" in sys.argv else "SMW"
for hour, label, seed in ((20, "run 1", 3), (11, "run 2", 4)):
    random.seed(seed)
    c = load_cast()
    sc = MarioScene(cast=[c[n] for n in ("smb1_mario", "smb1_luigi") if n in c], games=[GAME])
    sc.piece_seconds = 90
    sc.director.every = [5, 15]
    start = datetime(2026, 11, 24, hour, 0, 17, tzinfo=ZoneInfo("UTC"))
    popped = [False]
    orig = sc._clock_pop

    def spy(now, orig=orig, popped=popped):
        popped[0] = True
        orig(now)

    sc._clock_pop = spy
    dt = 0.05
    t = 0
    results = collections.Counter()
    offsets = []
    by_level = collections.defaultdict(list)
    late = []
    prev = None
    lastkind = [None]
    while t < 1.5 * 3600:
        t += dt
        now = start + timedelta(seconds=t)
        popped[0] = False
        sc.render(now, dt)
        if sc.enemy is not None and sc.enemy.sync_at:
            lastkind[0] = (sc.enemy.kind, sc.enemy.state)
        shown = minute_of(sc.shown)
        if prev and shown != prev:
            off = now.second + now.microsecond / 1e6
            if popped[0]:
                results["by a stomp"] += 1
                offsets.append(off)
                by_level[sc.level.name].append(off)
            else:
                results["caught up late (no stomp)"] += 1
                e = sc.enemy
                late.append(
                    (
                        sc.level.name,
                        now.strftime("%H:%M:%S"),
                        e
                        and (
                            e.kind,
                            e.state,
                            round(e.x),
                            e.naked and (e.naked["state"], round(e.naked["x"])),
                            e.sync_at is not None,
                        ),
                        sc.hero.state,
                        round(sc.hero.x),
                        [o.kind for o in sc.walking_off],
                    )
                )
        prev = shown
    [print(x) for x in late]
    print(
        f"{label}: {dict(results)}; stomp landed {min(offsets):.2f}-{max(offsets):.2f}s after the minute"
    )
    worst = sorted(((o, k) for k, v in by_level.items() for o in v), reverse=True)[:3]
    print("    latest:", ", ".join(f"{k} {o:.2f}s" for o, k in worst))
    if late:
        print("    late:", late[:8])
