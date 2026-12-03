"""Check the clock turns over on the minute: run the SMW scenes (as on the Pi) for an
hour and a half in the evening and again in the morning, and count each minute change
as landed by a stomp (with how long after the minute) or caught up late (nothing could
be timed to it: ghost houses, and the scene after one).

    .venv/bin/python tools/check_sync.py [--game SMB1]"""
import sys, random, collections
import os
if os.environ.get("PYTHONHASHSEED") != "0":          # the same run every time (set order, string hashes)
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo
import spriteboard.mario as mm
from spriteboard.mario import MarioScene, minute_of
from spriteboard.sheets import load_cast
from spriteboard.weather import Weather
GAME = sys.argv[sys.argv.index("--game") + 1] if "--game" in sys.argv else "SMW"
for hour, label, seed in ((20, "night", 3), (11, "day", 4)):
    random.seed(seed)
    c=load_cast(); sc=MarioScene(cast=[c['smb1_mario'],c['smb1_luigi']],lat=40.7128,lon=-74.0060,awake=(dtime(7),dtime(21)),lights_out=dtime(22,30),games=[GAME])
    sc.piece_seconds=90; sc.enemy_every=[5,15]
    start=datetime(2026,11,24,hour,0,17,tzinfo=ZoneInfo('America/Denver'))
    popped=[False]; orig=sc._clock_pop
    def spy(now, orig=orig): popped[0]=True; orig(now)
    sc._clock_pop=spy
    dt=0.05; t=0; results=collections.Counter(); offsets=[]; by_level=collections.defaultdict(list); late=[]
    prev=None; lastkind=[None]
    while t<1.5*3600:
        t+=dt; now=start+timedelta(seconds=t); popped[0]=False
        sc.render(now, Weather('clear',20,1.0,40.0), dt)
        if sc.enemy is not None and sc.enemy.sync_at: lastkind[0]=(sc.enemy.kind, sc.enemy.state)
        shown=minute_of(sc.shown)
        if prev and shown!=prev:
            off = now.second + now.microsecond/1e6
            if popped[0]:
                results["by a stomp"]+=1; offsets.append(off); by_level[sc.level["name"]].append(off)
            else:
                results["caught up late (no stomp)"]+=1; e=sc.enemy; late.append((sc.level["name"], now.strftime("%H:%M:%S"), e and (e.kind, e.state, round(e.x), e.naked and (e.naked["state"], round(e.naked["x"])), e.sync_at is not None), sc.hero.state, round(sc.hero.x), [o.kind for o in sc.walking_off]))
        prev=shown
    [print(x) for x in late]
    print(f"{label}: {dict(results)}; stomp landed {min(offsets):.2f}-{max(offsets):.2f}s after the minute")
    worst = sorted(((o, k) for k, v in by_level.items() for o in v), reverse=True)[:3]
    print("    latest:", ", ".join(f"{k} {o:.2f}s" for o, k in worst))
    if late: print("    late:", late[:8])
