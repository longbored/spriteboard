"""The tests run on a copy of the repo without any sprite sheets: what GitHub has, and what a
new user starts with. So a test can save to mario.json or games.json like the studio does, and
your own files are never touched.
"""

import atexit
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.pop("SPRITEBOARD_PANEL", None)  # (the tests are for a 64x32 display: panel.py)

REPO = Path(__file__).resolve().parents[1]
COPY = Path(tempfile.mkdtemp(prefix="spriteboard-tests-")).resolve()
atexit.register(shutil.rmtree, COPY, ignore_errors=True)

# what git has or would take: not your config.json, .env, games.json or sheets
listed = subprocess.run(
    ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
    cwd=REPO,
    capture_output=True,
    text=True,
    check=True,
).stdout
for name in filter(None, listed.split("\0")):
    if (REPO / name).is_file():
        (COPY / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / name, COPY / name)
sys.path[:0] = [str(COPY), str(COPY / "tools")]

from spriteboard import sheets  # noqa: E402
from spriteboard.mario import games  # noqa: E402

assert Path(sheets.__file__).is_relative_to(COPY), "the tests must not import the real repo"


def _data_files():
    return [*COPY.glob("*.json"), *(COPY / "spriteboard" / "sprites").glob("*.json")]


@pytest.fixture
def repo():
    """The copy's folder, its data files put back as they were afterwards."""
    before = {f: f.read_bytes() for f in _data_files()}
    yield COPY
    for f in _data_files():
        if f not in before:
            f.unlink()
    for f, data in before.items():
        f.write_bytes(data)
    sheets.use_sheets()
    games.use_overrides({}, {})
