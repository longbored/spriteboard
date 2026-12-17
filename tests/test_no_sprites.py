"""With no sprite sheets, as a new user starts: the board is a clock. (The studio without them: test_studio.py.)"""

import subprocess
import sys

import pytest
from PIL import Image

from spriteboard.mario import MarioScene
from spriteboard.mario.theme import NotEnough


def test_a_scene_says_what_is_missing(repo):
    with pytest.raises(NotEnough, match="no sheets here"):
        MarioScene(cast=[])


def test_the_board_shows_just_the_clock(repo, tmp_path):
    shot = tmp_path / "clock.png"
    run = subprocess.run(
        [sys.executable, "main.py", "--snapshot", str(shot), "--time", "12:34"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert "showing just the clock" in run.stderr
    assert Image.open(shot).convert("L").getextrema()[1] > 100
