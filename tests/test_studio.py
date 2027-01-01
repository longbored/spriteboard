"""The studio over HTTP, as its page uses it: every address answers without sheets, a bad request
gets an error it can show, and the Live tab's controls and tour work (on a board of bare floors).
"""

import base64
import json
import random
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest
from blank import blank_theme

from spriteboard.mario import scene as scenes
from spriteboard.mario.director import Director
from spriteboard.sheets import sheet_map
from studio import server as studio
from studio.board import FPS
from studio.settings_page import SettingsPage
from tools import site_settings


class Client:
    def __init__(self, url):
        self.url = url

    def ask(self, path, data=None, page=True, **headers):
        """(status, the answer: from JSON if it is). page: a change sent as the studio's own page
        sends it (its header)."""
        if data is not None and page:
            headers = {**OURS, **headers}
        body = data if data is None or isinstance(data, bytes) else json.dumps(data).encode()
        try:
            with urllib.request.urlopen(
                urllib.request.Request(self.url + path, body, headers), timeout=20
            ) as r:
                status, kind, out = r.status, r.headers["Content-Type"], r.read()
        except urllib.error.HTTPError as err:
            status, kind, out = err.code, err.headers["Content-Type"], err.read()
        return status, json.loads(out) if kind == "application/json" else out

    def get(self, path):
        status, out = self.ask(path)
        assert status == 200
        return out

    def do(self, action, **how):
        status, out = self.ask("/api/control", {"action": action, **how})
        assert status == 200, out
        return out

    def play(self, seconds):
        """Run the board on this long (of its own time): the last frame's readout."""
        frames = round(seconds * FPS / 8)
        while frames > 0:
            n = min(frames, 40)
            info = self.get(f"/api/frames?n={n}&skip=8")["frames"][-1]["info"]
            frames -= n
        return info


@pytest.fixture
def serve(repo, tmp_path):
    """serve(): the studio on a copy of the repo, its commands only said."""
    servers = []

    def start():
        studio.Handler.board = studio.Board({})
        studio.Handler.settings = SettingsPage(
            site_settings, tmp_path / "config.json", tmp_path / ".env", mock=True
        )
        server = studio.Server(("127.0.0.1", 0), studio.Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        servers.append(server)
        return Client(f"http://127.0.0.1:{server.server_address[1]}")

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def bare(serve):
    return serve()


@pytest.fixture
def live(serve, monkeypatch):
    """With three bare scenes to show, an enemy in their mix and one in nobody's."""
    random.seed(7)
    theme = blank_theme({"smw_a": 1}, kinds=("smw_a", "smw_b"), scenes=3)
    monkeypatch.setattr(scenes, "Theme", lambda *a, **k: theme)
    return serve()


# --- without sheets ---

PAGES = (
    "/",
    "/live.js",
    "/base.css",
    "/scenes/",
    "/scenes/base.css",
    "/scenes/scene-list.js",
    "/scenes/util.js",
    "/scenes/smw-background.js",
)
READS = (
    "/api/state",
    "/api/tour",
    "/api/frames",
    "/api/sprites",
    "/api/sheets",
    "/api/sheets/detail?id=smb1/characters/mario-luigi",
    "/api/sheets/areas?id=smb3/stages/1-1",
    "/api/catalog?game=SMW",
    "/api/images?game=SMB1",
    "/api/games",
    "/api/impact",
    "/api/settings",
    "/scenes/api/state",
    "/scenes/api/tiles?sheet=smw/stages/yoshis-island-1",
)


@pytest.mark.parametrize("path", PAGES + READS)
def test_every_address_answers(bare, path):
    assert bare.ask(path)[0] == 200


def test_the_picker_is_under_a_folder_of_its_own(bare):
    with urllib.request.urlopen(bare.url + "/scenes", timeout=20) as r:
        assert r.url.endswith("/scenes/")  # (else its own addresses would go to the studio's)


@pytest.mark.parametrize(
    "path",
    [
        "/nothing.js",
        "/sheets/smw/nothing",
        "/api/oneup?game=SMW",
        "/api/sheets/file?path=../../../main.py",
        "/api/sheets/file?path=nothing.png",
        "/scenes/api/nothing",
        "/scenes/sprites/smw/nothing",
    ],
)
def test_what_isnt_there_is_a_404(bare, path):
    assert bare.ask(path)[0] == 404


@pytest.mark.parametrize(
    "path", ["/api/sheets/areas?id=nothing", "/api/catalog?game=no", "/api/images/info?path=no.png"]
)
def test_a_bad_question_says_why(bare, path):
    status, out = bare.ask(path)
    assert status == 400 and out["error"]


CHANGES = (
    "/api/sheets/choose",
    "/api/sheets/areas/save",
    "/api/sheets/map/save",
    "/api/sheets/name/save",
    "/api/sheets/motion/save",
    "/api/catalog/save",
    "/api/images/associate",
    "/api/images/unassociate",
    "/api/games/save",
    "/api/impact",
    "/api/sprites/save",
    "/api/sprites/revert",
    "/api/sprites/replay",
    "/api/control",
)


def files(repo):
    return {
        f: f.read_bytes()
        for folder in (repo, repo / "spriteboard" / "sprites")
        for f in folder.glob("*.json")
    }


@pytest.mark.parametrize("path", CHANGES)
def test_a_change_missing_what_it_needs_says_so_and_changes_nothing(bare, repo, path):
    before = files(repo)
    status, out = bare.ask(path, {})
    assert status == 400 and out["error"]
    assert files(repo) == before


@pytest.mark.parametrize("path", CHANGES)
def test_a_change_that_isnt_json_says_so(bare, path):
    status, out = bare.ask(path, b"not JSON")
    assert status == 400 and "Expecting value" in out["error"]


def test_a_change_to_nowhere(bare):
    assert bare.ask("/api/nothing", {}) == (404, {"error": "not found"})


def test_an_enemys_settings(bare):
    _, out = bare.ask("/api/sprites/settings", {"kind": "enemy", "game": "SMW"})
    assert out["class"] and out["settings"]


def test_with_no_sheets_the_controls_say_what_is_missing(bare):
    assert "no sheets here" in bare.get("/api/state")["lacking"]
    assert bare.get("/api/frames")["frames"] == []
    status, out = bare.ask("/api/control", {"action": "next_scene"})
    assert status == 400 and "no sheets here" in out["error"]
    assert bare.do("reload")["changed"] is False
    assert bare.do("games", games=["SMB3"])["games"] == ["SMB3"]


# --- what the tabs save ---


def test_a_games_value_is_saved_and_the_board_has_it(live, repo):
    change = {"game": "SMW", "name": "STAR_TIME", "value": 3.5}
    gen = live.get("/api/state")["gen"]
    assert live.ask("/api/games/save", change)[0] == 200
    assert json.loads((repo / "tuning.json").read_text())["SMW"] == {"STAR_TIME": 3.5}
    assert live.get("/api/state")["gen"] > gen  # (made again)


def test_a_sheets_name_is_saved(bare, repo):
    change = {"sheet": "smb1/characters/mario-luigi", "name": " The  brothers "}
    assert bare.ask("/api/sheets/name/save", change) == (200, {"ok": True, "name": "The brothers"})
    assert "The brothers" in (repo / "games.json").read_text()


def test_a_sheets_file_can_be_none(bare, repo):
    sheet = next(iter(sheet_map()))
    assert bare.ask("/api/sheets/choose", {"id": sheet, "file": None})[0] == 200
    assert json.loads((repo / "sheets.json").read_text())["sheets"][sheet] is None


def test_what_a_change_would_do_says_why_it_cant(bare):
    change = {"tune": {"game": "SMB1", "name": "STAR_TIME", "value": 9}}
    assert bare.ask("/api/impact", change)[0] == 200
    for _ in range(100):  # (it's a program of its own)
        out = bare.get("/api/impact")
        if out["error"]:
            break
        time.sleep(0.1)
    assert "no sheets here" in out["error"]


# --- who may change anything ---

OURS = {"X-Studio-Request": "1"}  # (what the studio's own pages send: requests.js)

EVERY_CHANGE = (
    *CHANGES,
    "/api/settings/save",
    "/api/settings/run",
    "/scenes/api/save",
    "/scenes/api/build",
)


@pytest.mark.parametrize("path", EVERY_CHANGE)
@pytest.mark.parametrize(
    ("headers", "why"),
    [
        ({}, "the studio's own page"),  # (a form, or a page on another site: no header)
        ({**OURS, "Origin": "https://evil.example"}, "the studio's own page"),
        ({**OURS, "Host": "evil.example"}, "isn't this machine's"),  # (a name pointed at it)
    ],
)
def test_a_change_from_anywhere_else_is_refused(bare, repo, path, headers, why):
    before = files(repo)
    status, out = bare.ask(path, {"action": "goto", "scene": 0}, page=False, **headers)
    assert status == 403 and why in out["error"]
    assert files(repo) == before


def test_a_refusal_is_heard_however_long_the_change(bare):
    """(left unread, the body's end closes the connection on the answer)"""
    status, out = bare.ask("/api/settings/save", {"board": "x" * 500_000}, page=False)
    assert status == 403 and "the studio's own page" in out["error"]


@pytest.mark.parametrize(
    ("ip", "token", "can"),
    [
        ("127.0.0.1", None, True),
        ("192.168.1.20", None, False),  # (another machine on the network)
        ("192.168.1.20", "wrong", False),
        ("192.168.1.20", "s3cret", True),
        ("8.8.8.8", "s3cret", False),  # (not on the network)
    ],
)
def test_who_may_change_things(tmp_path, ip, token, can):
    env = tmp_path / ".env"
    env.write_text("STUDIO_TOKEN=s3cret\n")
    page = SettingsPage(site_settings, tmp_path / "config.json", env)
    headers = {"Host": "127.0.0.1:8890", **OURS, **({"X-Studio-Token": token} if token else {})}
    assert (page.refused(ip, headers) is None) == can


# --- Settings ---

CHANGE = {"env": {"PI_HOST": "pi.example"}}


def test_settings_need_the_studios_own_page(bare):
    assert bare.ask("/api/settings/save", CHANGE, page=False)[0] == 403
    assert not studio.Handler.settings.env_path.exists()


def test_settings_are_saved(bare):
    status, out = bare.ask("/api/settings/save", CHANGE, **OURS)
    assert status == 200 and out["env_saved"] == ["PI_HOST"]
    board = {**bare.get("/api/settings")["board"], "games": ["SMB3"]}
    status, out = bare.ask("/api/settings/save", {"board": board}, **OURS)
    assert status == 200 and out["board_saved"]
    assert bare.get("/api/state")["games"] == ["SMB3"]


@pytest.mark.parametrize(
    "data", [b"not JSON", {"env": {"PI_HOST": "a; b"}}, {"env": {"no good": "1"}}]
)
def test_settings_that_wont_do(bare, data):
    status, out = bare.ask("/api/settings/save", data, **OURS)
    assert status == 400 and out["error"]


def test_a_deploy_then_a_restart(bare):
    bare.ask(
        "/api/settings/save", {"env": {"PI_HOST": "pi.example", "SPRITEBOARD_MODE": "dev"}}, **OURS
    )
    status, out = bare.ask("/api/settings/run", {"action": "deploy", "restart": True}, **OURS)
    assert status == 200 and out["ok"] and out["mock"]
    assert len(out["steps"]) >= 2
    assert bare.ask("/api/settings/run", {"action": "dance"}, **OURS)[0] == 400


def test_one_deploy_at_a_time(bare):
    bare.ask(
        "/api/settings/save", {"env": {"PI_HOST": "pi.example", "SPRITEBOARD_MODE": "dev"}}, **OURS
    )
    with studio.Handler.settings.running:
        status, out = bare.ask("/api/settings/run", {"action": "restart"}, **OURS)
    assert status == 409 and "still going" in out["error"]


# --- Live: the panel and its controls ---


def test_the_panels_frames(live):
    live.do("time", time="2026-01-01T09:05:00")
    out = live.get("/api/frames?n=3&skip=2")
    assert (out["w"], out["h"], out["fps"], len(out["frames"])) == (64, 32, FPS, 3)
    assert all(len(base64.b64decode(f["px"])) == 64 * 32 * 3 for f in out["frames"])
    info = out["frames"][-1]["info"]
    assert (info["frame"], info["shown"]) == (6, "09:05")
    assert info["time"] == "2026-01-01 09:05:00"  # (6 steps of 1/20 s)
    assert len(live.get("/api/frames?n=9999")["frames"]) == studio.MAX_BATCH


def test_the_scenes_listed(live):
    state = live.get("/api/state")
    assert [(sc["level"], sc["x"]) for sc in state["scene_list"]] == [
        ("a level", x) for x in range(3)
    ]
    assert state["enemies"] == ["smw_a", "oneup"]
    assert state["all_enemies"] == ["smw_a", "smw_b"]


def test_where_each_enemy_comes_in_and_the_1up(live):
    out = live.get("/api/sprites")
    assert out["used_in"] == {
        "smw_a": [{"where": "SMW no group", "levels": 1, "weight": 1, "added": False}]
    }
    one = out["oneups"]["SMW"]
    assert one["places"]["overground"] and one["places"]["underwater"] is None
    assert [b["name"] for b in one["boxes"]] == ["1-up, overground and underground", "1UP"]
    for url in (one["places"]["overground"], one["label"]):
        assert live.get("/" + url).startswith(b"\x89PNG")


def test_going_to_a_scene_and_the_next(live):
    assert live.do("goto", scene=2)["info"]["scene"] == 2
    assert live.do("next_scene")["info"]["scene"] == 0
    assert live.do("next_scene", by=-1)["info"]["scene"] == 2


def test_he_leaves_when_told(live):
    live.do("time", time="2026-01-01T09:05:05")
    live.do("goto", scene=0)
    live.do("leave")
    assert live.play(12)["scene"] != 0


def test_sending_an_enemy(live):
    live.do("auto", on=False)
    live.do("time", time="2026-01-01T09:05:05")
    live.do("spawn", kind="smw_b")  # (at once, or when he's standing still)
    assert live.play(4)["enemy"] == "smw_b"
    assert "still on" in live.do("spawn", kind="smw_a")["note"]


def test_an_enemy_that_cant_come(live):
    live.do("auto", on=False)
    assert live.do("spawn", kind="nobody")["note"] == "nobody can't come in right now"


def test_the_time(live):
    assert live.do("time", time="2026-01-01T23:59:00")["time"] == "2026-01-01T23:59:00"
    live.do("clock_rate", rate=60)
    assert live.play(2)["time"] == "2026-01-02 00:01:00"
    assert live.do("clock_rate", rate=10**6)["clock_rate"] == 600


@pytest.mark.parametrize(
    "what",
    [
        {"action": "dance"},
        {"action": "goto"},
        {"action": "goto", "scene": "x"},
        {"action": "hero", "name": "nobody"},
        {"action": "send", "name": "nobody"},
        {"action": "tour", "mode": "dance"},
        {"action": "tour_step"},
    ],
)
def test_a_control_that_wont_do_says_why(live, what):
    gen = live.get("/api/state")["gen"]
    status, out = live.ask("/api/control", what)
    assert status == 400 and out["error"]
    assert live.get("/api/state")["gen"] == gen


# --- the tour ---


def tour(live, **how):
    live.do("time", time="2026-01-01T09:05:05")
    return live.do("tour", **how)["tour"]


def test_a_tour_of_the_scenes(live):
    assert live.get("/api/tour") is None
    assert tour(live, mode="scenes", dwell=2)["n"] == 3
    seen = {live.play(0.4)["scene"] for _ in range(16)}
    out = live.get("/api/tour")
    assert seen == {0, 1, 2}
    assert out["done"] and not out["stopped"]
    assert [(r["n"], r["ended"], r["flagged"]) for r in out["results"]] == [
        (n, "dwell", False) for n in (1, 2, 3)
    ]
    assert live.get("/api/state")["auto"]  # (as it was before)


def test_a_tour_of_the_scenes_sends_an_enemy_into_each(live):
    tour(live, mode="scenes", dwell=2, with_enemy=True, audit=True)
    live.play(90)
    out = live.get("/api/tour")
    assert out["done"]
    assert [(r["kind"], r["came_in"], r["seen"], r["stomped"]) for r in out["results"]] == [
        ("smw_a", True, True, True)
    ] * 3


def test_a_tour_of_the_enemies(live):
    tour(live, mode="enemies", audit=True)
    live.play(45)
    first, second = live.get("/api/tour")["results"]
    assert (first["kind"], first["ended"], first["flags"]) == ("smw_a", "gone", [])
    assert (second["kind"], second["ended"]) == ("smw_b", "skipped")  # (in no scene's mix)


def test_a_tours_skip_and_stop(live):
    tour(live, mode="scenes", dwell=60)
    live.play(1)
    assert live.do("tour_step")["tour"]["i"] == 2
    assert live.do("tour_step", by=-1)["tour"]["i"] == 1
    out = live.do("tour_stop")["tour"]
    assert out["stopped"] and out["done"]
    assert [(r["n"], r["ended"]) for r in out["results"]] == [(1, "stopped"), (2, "skipped")]


def test_moving_the_board_by_hand_stops_a_tour(live):
    tour(live, mode="scenes")
    state = live.do("goto", scene=1)
    assert state["tour"]["stopped"] and "you moved the board" in state["note"]


def test_changing_the_games_stops_a_tour(live):
    tour(live, mode="scenes")
    state = live.do("games", games=["SMW"])
    assert state["tour"]["stopped"] and "the games in the mix changed" in state["note"]
    assert state["games"] == ["SMW"]


def test_a_scene_that_breaks_is_noted_and_the_tour_goes_on(live, monkeypatch):
    whole = scenes.MarioScene.render

    def render(self, now, dt):
        if self.stage_i == 1:
            raise RuntimeError("broken")
        return whole(self, now, dt)

    monkeypatch.setattr(scenes.MarioScene, "render", render)
    tour(live, mode="scenes", dwell=1, audit=True)
    live.play(5)
    results = live.get("/api/tour")["results"]
    assert [r["ended"] for r in results] == ["dwell", "error", "dwell"]
    assert "broken" in results[1]["flags"][0]


@pytest.mark.parametrize(
    ("comes", "ended", "flag"),
    [(False, "no entry", "did not come in"), (True, "timeout", "never really on screen")],
)
def test_the_audit_flags_one_that_doesnt_come_or_doesnt_go(live, monkeypatch, comes, ended, flag):
    send = Director.send

    def stuck(self, kind=None):
        if comes:  # (in, but never a step further)
            send(self, kind)
            if self.scene.enemy:
                self.scene.enemy.update = lambda dt: None

    monkeypatch.setattr(Director, "send", stuck)
    tour(live, mode="enemies", audit=True)
    live.play(50)
    result = live.get("/api/tour")["results"][0]
    assert (result["ended"], result["flagged"]) == (ended, True)
    assert flag in result["flags"]


def test_his_reasoning_is_shown_on_a_tour_that_asks(live):
    tour(live, mode="enemies", notes=True)
    said = [note for _ in range(10) for note in live.play(1)["notes"]]
    assert said and all(isinstance(note, str) for note in said)
    live.do("tour_stop")
    assert live.play(1)["notes"] == []


def test_half_a_request_doesnt_hold_up_the_board(bare):
    host, port = bare.url.removeprefix("http://").split(":")
    with socket.create_connection((host, int(port))) as s:
        head = f"POST /api/control HTTP/1.0\r\nHost: {host}:{port}\r\nContent-Length: 50\r\n"
        s.sendall((head + "".join(f"{k}: {v}\r\n" for k, v in OURS.items()) + "\r\n{").encode())
        time.sleep(0.2)
        assert bare.ask("/api/state")[0] == 200
