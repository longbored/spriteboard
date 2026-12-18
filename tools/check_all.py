"""Every check, before a deploy: Ruff, the tests, and the simulations with your sprite sheets
(which GitHub doesn't have, so it runs only the first two).

    .venv/bin/python tools/check_all.py            # about 2½ minutes
    .venv/bin/python tools/check_all.py --same     # ...and that nothing is different (about 4)

--same is for a change that should look the same (moving code around): run
`tools/golden.py record` and `tools/golden_studio.py record` before it. Exits 1 if anything fails.
"""

import argparse
import atexit
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAMES = ("SMB1", "SMB3", "SMW")


def scenes_ok(out):
    """check_scenes prints how many runs it made, then a line for each thing it flags."""
    return re.fullmatch(r"runs [1-9]\d*", out.strip()) is not None


def sync_ok(out):
    """check_sync counts each run's minutes by how they landed: all should be by a stomp."""
    runs = re.findall(r"^run \d+: (\{.*?\})", out, re.M)
    return len(runs) == 2 and all(re.fullmatch(r"\{'by a stomp': \d+\}", r) for r in runs)


def same_ok(out):
    return (
        re.search(
            r"^\d+ runs: 0 draw differently, .* 0 say something else, 0 missing, 0 new$", out, re.M
        )
        is not None
    )


def checks(same):
    """[(name, command after python, what its output must pass, or None)]."""
    found = [
        ("Ruff", ["-m", "ruff", "check", "."], None),
        ("Ruff's format", ["-m", "ruff", "format", "--check", "."], None),
        ("The tests", ["-m", "pytest", "-q"], None),
    ]
    for game in GAMES:
        found.append((f"{game}: every enemy in every scene", scenes(game), scenes_ok))
        found.append((f"{game}: the minute by a stomp", sync(game), sync_ok))
    out = tempfile.mkdtemp(prefix="spriteboard-check-")
    atexit.register(shutil.rmtree, out, ignore_errors=True)
    for mode in ("scenes", "characters"):
        found.append((f"demo.py's {mode}", ["demo.py", mode, "--sheet", f"{out}/{mode}.png"], None))
    if same:
        found.append(("Every frame as before", ["tools/golden.py", "compare"], same_ok))
        found.append(
            ("The studio's answers as before", ["tools/golden_studio.py", "compare"], None)
        )
    return found


def scenes(game):
    return ["tools/check_scenes.py", "--game", game]


def sync(game):
    return ["tools/check_sync.py", "--game", game]


def run(check):
    name, command, passes = check
    start = time.monotonic()
    p = subprocess.run([sys.executable, *command], cwd=ROOT, capture_output=True, text=True)
    ok = p.returncode == 0 and (passes is None or passes(p.stdout))
    print(f"{'ok  ' if ok else 'FAIL'}  {name} ({time.monotonic() - start:.0f} s)", flush=True)
    return ok, name, p.stdout + p.stderr


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--same", action="store_true", help="every frame and answer as recorded")
    args = ap.parse_args()
    for tool, kept in (("golden", ".golden.json"), ("golden_studio", ".golden-studio.json")):
        if args.same and not (ROOT / kept).exists():
            sys.exit(f"nothing to compare with: run tools/{tool}.py record before the change")
    with ThreadPoolExecutor(max_workers=5) as pool:
        failed = [(name, out) for ok, name, out in pool.map(run, checks(args.same)) if not ok]
    for name, out in failed:
        print(f"\n--- {name}\n{out[-4000:]}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
