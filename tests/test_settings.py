"""The Settings page: what it writes, what it deploys, and who may use it."""

import json
import shlex
import stat

import pytest

from tools import site_settings as st

ENV = {"PI_HOST": "pi.example", "PI_USER": "pi"}
BOARD = {
    "timezone": "Europe/London",
    "sprites_dir": "",
    "games": ["SMW"],
    "cast": [],
    "chaos": False,
    "clock_hours": 12,
    "clock_max_delay": 6,
    "dark": ["23:00", "06:30"],
    "gpio_mapping": "adafruit-hat",
    "gpio_slowdown": 4,
    "brightness": 60,
}
TOKEN = "a-long-enough-token"


def excluded(argv):
    return [argv[i + 1] for i, a in enumerate(argv) if a == "--exclude"]


# --- deploying ---


def test_a_deploy_leaves_out_your_own_files():
    [rsync] = st.commands("deploy", ENV)
    assert {".env", "config.json", ".git", ".venv"} <= set(excluded(rsync))


def test_excluding_more_never_excludes_less():
    [rsync] = st.commands("deploy", {**ENV, "DEPLOY_EXCLUDE": "Tilesets/, *.wav"})
    assert excluded(rsync) == [*st.EXCLUDES, "Tilesets/", "*.wav"]


def test_config_json_goes_only_when_asked(tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{}")
    assert len(st.commands("deploy", ENV, config)) == 1
    _, second = st.commands("deploy", ENV, config, config_too=True)
    assert second[-2:] == [str(config), "pi@pi.example:spriteboard/config.json"]


def test_a_dry_run_never_runs_your_command():
    env = {**ENV, "DEPLOY_AFTER": "touch here"}
    assert "touch here" in st.commands("deploy", env)[-1][-1]
    for argv in st.commands("deploy", env, dry_run=True):
        assert "--dry-run" in argv and "touch here" not in shlex.join(argv)


def test_chaos_is_turned_on_and_off(tmp_path):
    f = tmp_path / "config.json"
    st.save_board(f, {**BOARD, "chaos": True})
    assert json.loads(f.read_text())["chaos"] is True and st.board_settings(f)["chaos"]
    st.save_board(f, BOARD)
    assert "chaos" not in json.loads(f.read_text())


@pytest.mark.parametrize(
    "bad",
    [
        {"PI_HOST": "pi; rm -rf /"},
        {"PI_HOST": "-oProxyCommand=x"},
        {"PI_USER": "pi$(id)"},
        {"PI_PATH": "../../etc"},
        {"SERVICE_NAME": "a b"},
    ],
)
def test_a_bad_value_never_reaches_a_command(bad):
    with pytest.raises(ValueError):
        st.commands("deploy", {**ENV, **bad})


def test_no_pi_no_deploy():
    with pytest.raises(ValueError, match="PI_HOST"):
        st.commands("deploy", {})


# --- .env ---


def test_env_keeps_comments_order_and_unknown_keys(tmp_path):
    f = tmp_path / ".env"
    f.write_text("# mine\nOTHER=1\nPI_HOST=old\n\nPI_USER=pi\n")
    st.write_env({"PI_HOST": "new", "SERVICE_NAME": "board", "PI_USER": None}, f)
    assert f.read_text() == "# mine\nOTHER=1\nPI_HOST=new\n\nSERVICE_NAME=board\n"


def test_a_token_is_never_shown_and_only_yours_to_read(tmp_path):
    f = tmp_path / ".env"
    st.write_env({"STUDIO_TOKEN": TOKEN}, f)
    assert st.read_env(f)["STUDIO_TOKEN"] == TOKEN
    assert TOKEN not in json.dumps(st.env_settings(f))
    assert stat.S_IMODE(f.stat().st_mode) == 0o600


def test_a_value_comes_back_as_it_was_saved(tmp_path):
    f = tmp_path / ".env"
    for value in ('echo "hi" && ls', r"a\b \"c\" \\", "it's", '"'):
        st.write_env({"DEPLOY_AFTER": value}, f)
        assert st.read_env(f)["DEPLOY_AFTER"] == value


def test_the_example_env_has_every_setting():
    assert set(st.read_env(st.ENV_EXAMPLE)) == set(st.ENV_KEYS)


# --- config.json ---


def test_saving_keeps_what_the_page_does_not_know(tmp_path):
    f = tmp_path / "config.json"
    f.write_text(json.dumps({"_comment": "mine", "panel": {"brightness": 10, "chain": 2}}))
    st.save_board(f, BOARD)
    cfg = json.loads(f.read_text())
    assert cfg["_comment"] == "mine"
    assert cfg["panel"]["chain"] == 2 and cfg["panel"]["brightness"] == 60


def test_what_is_saved_is_what_the_page_shows_next(tmp_path):
    f = tmp_path / "config.json"
    new = {**BOARD, "clock_hours": 24, "clock_max_delay": 0, "brightness": 35}
    st.save_board(f, new)
    assert st.board_settings(f) == {**st.SIZE, "add_marks": False, "scene_sizes": False, **new}


def test_an_older_studio_keeps_the_clock_delay_and_unknown_keys(tmp_path):
    f = tmp_path / "config.json"
    f.write_text('{"clock": {"max_delay": 3, "extra": true}}')
    st.save_board(f, {k: v for k, v in BOARD.items() if k != "clock_max_delay"})
    assert json.loads(f.read_text())["clock"] == {"hours": 12, "max_delay": 3, "extra": True}


def test_adding_doors_is_turned_on_and_off(tmp_path):
    f = tmp_path / "config.json"
    st.save_board(f, {**BOARD, "add_marks": True})
    assert st.board_settings(f)["add_marks"]
    st.save_board(f, {**BOARD, "add_marks": False})
    assert "studio" not in json.loads(f.read_text())


def test_scene_size_outlines_are_turned_on_and_off(tmp_path):
    f = tmp_path / "config.json"
    st.save_board(f, {**BOARD, "scene_sizes": True})
    assert st.board_settings(f)["scene_sizes"]
    st.save_board(f, {**BOARD, "scene_sizes": False})
    assert "studio" not in json.loads(f.read_text())


@pytest.mark.parametrize(
    "bad",
    [
        {"timezone": "Mars/Olympus"},
        {"games": []},
        {"dark": ["25:00", "06:00"]},
        {"brightness": 0},
        {"clock_hours": 13},
        {"clock_max_delay": -1},
        {"clock_max_delay": 60},
        {"clock_max_delay": 1.5},
        {"clock_max_delay": True},
        {"gpio_mapping": "wires"},
    ],
)
def test_a_bad_setting_is_refused_and_nothing_is_written(tmp_path, bad):
    f = tmp_path / "config.json"
    with pytest.raises(ValueError):
        st.save_board(f, {**BOARD, **bad})
    assert not f.exists()


# --- who may change things ---


@pytest.mark.parametrize(
    ("ip", "headers", "env", "allowed"),
    [
        ("127.0.0.1", {"Host": "localhost:8890"}, {}, True),
        ("::1", {"Host": "[::1]:8890"}, {}, True),
        # a page on another site, its name pointed at this machine
        ("127.0.0.1", {"Host": "evil.example:8890"}, {}, False),
        ("192.168.1.9", {"Host": "192.168.1.5:8890"}, {}, False),
        ("192.168.1.9", {"Host": "192.168.1.5:8890"}, {"STUDIO_TOKEN": TOKEN}, False),
        (
            "192.168.1.9",
            {"Host": "192.168.1.5:8890", "X-Studio-Token": "wrong"},
            {"STUDIO_TOKEN": TOKEN},
            False,
        ),
        (
            "192.168.1.9",
            {"Host": "192.168.1.5:8890", "X-Studio-Token": TOKEN},
            {"STUDIO_TOKEN": TOKEN},
            True,
        ),
        # from the internet: never, token or not
        (
            "8.8.8.8",
            {"Host": "192.168.1.5:8890", "X-Studio-Token": TOKEN},
            {"STUDIO_TOKEN": TOKEN},
            False,
        ),
    ],
)
def test_who_may_change_settings(ip, headers, env, allowed):
    assert st.access(ip, headers, env)[0] is allowed


def test_a_change_must_come_from_the_studios_own_page():
    ours = {"Host": "localhost:8890", "X-Studio-Request": "1"}
    assert st.request_ok(ours)
    assert st.request_ok({**ours, "Origin": "http://localhost:8890"})
    assert not st.request_ok({**ours, "Origin": "https://evil.example"})
    assert not st.request_ok({"Host": "localhost:8890"})
