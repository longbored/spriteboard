"""With no sprite sheets, as a new user starts: the board is a clock, and the studio opens."""

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

import studio
from spriteboard.mario import MarioScene
from spriteboard.mario.scene import NotEnough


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


@pytest.fixture
def url(repo, tmp_path):
    studio.Handler.board = studio.Board({})
    studio.Handler.config_path = tmp_path / "config.json"
    studio.Handler.env_path = tmp_path / ".env"
    studio.Handler.mock_commands = True
    server = studio.Server(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def post(url, data, **headers):
    req = urllib.request.Request(url, json.dumps(data).encode(), headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as err:
        return err.code, json.load(err)


@pytest.mark.parametrize(
    "page",
    [
        "/",
        "/scenes/",
        "/api/state",
        "/api/sheets",
        "/api/sprites",
        "/api/games",
        "/api/catalog",
        "/api/levels",
        "/api/settings",
    ],
)
def test_every_tab_of_the_studio_opens(url, page):
    with urllib.request.urlopen(url + page, timeout=20) as r:
        assert r.status == 200 and r.read()


def test_settings_save_from_the_studios_page_only(url):
    change = {"env": {"PI_HOST": "pi.example"}}
    assert post(url + "/api/settings/save", change)[0] == 403
    evil = {"X-Studio-Request": "1", "Origin": "https://evil.example"}
    assert post(url + "/api/settings/save", change, **evil)[0] == 403
    assert not studio.Handler.env_path.exists()
    code, out = post(url + "/api/settings/save", change, **{"X-Studio-Request": "1"})
    assert code == 200 and out["env_saved"] == ["PI_HOST"]
