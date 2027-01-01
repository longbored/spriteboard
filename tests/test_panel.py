"""The display's size: what a config says it is, and how a scene fits it."""

import json
import sys
import types

import pytest
from PIL import Image
from test_settings import BOARD

from spriteboard import panel
from tools import site_settings as st


@pytest.mark.parametrize(
    ("have", "size"),
    [
        ({}, (64, 32)),
        ({"rows": 64}, (64, 64)),
        ({"cols": 128, "rows": 64}, (128, 64)),
        ({"chain_length": 2}, (128, 32)),
        ({"parallel": 2}, (64, 64)),
        ({"chain_length": 2, "pixel_mapper": "U-mapper"}, (64, 64)),
        ({"chain_length": 4, "pixel_mapper": "V-mapper"}, (64, 128)),
        ({"cols": 64, "rows": 128, "pixel_mapper": "Rotate:90"}, (128, 64)),
    ],
)
def test_the_whole_displays_size(have, size):
    assert panel.size_of(have) == size


@pytest.mark.parametrize(
    ("size", "shows"),
    [
        ((64, 32), (64, 32)),
        ((64, 48), (64, 48)),
        ((96, 96), (64, 64)),
        ((128, 32), (64, 32)),
        ((128, 64), (64, 64)),
        ((128, 128), (64, 64)),
        ((128, 64, 2), (64, 32)),
        ((128, 128, 2), (64, 64)),
        ((192, 96), (64, 64)),  # (a config edited by hand)
    ],
)
def test_how_much_of_a_level_shows(size, shows):
    assert panel.fit(*size) == shows


@pytest.mark.parametrize("size", [(64, 32), (64, 64), (96, 64), (128, 32)])
def test_bigger_pixels_take_a_display_big_enough(size):
    assert panel.wrong(*size) is None and "no room" in panel.wrong(*size, 2)
    assert panel.wrong(128, 64, 2) is None and panel.wrong(128, 128, 3)


def test_a_scene_is_centered_on_black():
    white = Image.new("RGB", (64, 32), "white")
    assert panel.on_panel(white, (64, 32)).tobytes() == white.tobytes()
    out = panel.on_panel(white, (128, 32))
    assert out.size == (128, 32) and out.getbbox() == (32, 0, 96, 32)
    assert panel.on_panel(white, (128, 64), 2).getbbox() == (0, 0, 128, 64)


def test_the_command_line_then_the_config_say_the_size(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"panel": {"rows": 64}}))
    big = tmp_path / "big.json"
    big.write_text(json.dumps({"panel": {"cols": 128, "rows": 64, "scale": 2}}))
    for argv, size, scale in (
        ([], (64, 64), 1),
        (["--panel", "128x64"], (128, 64), 1),
        (["--panel=128x128@2", f"--config={config}"], (128, 128), 2),
        (["--config", str(big)], (128, 64), 2),
        (["--config", str(tmp_path / "none.json")], (64, 32), 1),
    ):
        monkeypatch.setenv(panel.VAR, "")
        monkeypatch.delenv(panel.VAR)
        panel.from_args(config, argv)
        assert (panel.current(), panel.scale()) == (size, scale)


@pytest.mark.parametrize("size", ["64x48", "32x32", "192x64", "64x64@2", "128x64@3", "big"])
def test_a_size_thats_not_one_is_refused_on_the_command_line(tmp_path, size):
    with pytest.raises(SystemExit, match="--panel"):
        panel.from_args(tmp_path / "none.json", ["--panel", size])


def test_a_configs_odd_size_is_said_but_still_runs(tmp_path, monkeypatch, capsys):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"panel": {"rows": 48}}))
    monkeypatch.setenv(panel.VAR, "")
    monkeypatch.delenv(panel.VAR)
    panel.from_args(config, [])
    assert panel.current() == (64, 48) and "each side" in capsys.readouterr().err


def saved(tmp_path, size, have=None):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"panel": have} if have else {}))
    return st.save_board(config, {**BOARD, **size}).get("panel", {})


def test_the_settings_page_saves_the_size(tmp_path):
    assert not saved(tmp_path, {"cols": 64, "rows": 32})  # (the usual: nothing to write)
    assert saved(tmp_path, {"cols": 128, "rows": 64})["cols"] == 128
    assert saved(tmp_path, {"cols": 32, "chain_length": 3})["chain_length"] == 3
    assert saved(tmp_path, {"cols": 128, "rows": 64, "scale": 2})["scale"] == 2
    assert "scale" not in saved(tmp_path, {"cols": 128, "rows": 64, "scale": 1})
    # (eight 32 x 32s folded in two: 128 x 64)
    folded = {"cols": 32, "chain_length": 8, "pixel_mapper": "U-mapper"}
    assert saved(tmp_path, folded)["chain_length"] == 8
    assert saved(tmp_path, {}, {"rows": 64, "led_rgb_sequence": "RBG"}) == {
        "rows": 64,
        "led_rgb_sequence": "RBG",
        "gpio_mapping": "adafruit-hat",
        "gpio_slowdown": 4,
        "brightness": 60,
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"cols": 32},  # (32 across in all: narrower than a scene)
        {"cols": 48, "chain_length": 2},
        {"rows": 16},
        {"rows": 48},
        {"rows": 160},
        {"chain_length": 0},
        {"chain_length": 3},  # (192 across)
        {"rows": 64, "parallel": 3},
        {"pixel_mapper": "a=b"},
        {"rows": 64, "scale": 2},
    ],
)
def test_a_size_no_scene_fits_isnt_saved(tmp_path, bad):
    with pytest.raises(ValueError, match="panel"):
        saved(tmp_path, bad)


def test_the_driver_gives_up_root_for_the_folders_owner(monkeypatch):
    """(as its default, "daemon", the board can't keep its place in the shuffle)"""
    options = type("Options", (), {"drop_priv_user": "daemon"})
    made = types.SimpleNamespace(RGBMatrixOptions=options, RGBMatrix=lambda options: options)
    monkeypatch.setitem(sys.modules, "rgbmatrix", made)
    assert panel.make_matrix({}).drop_priv_user == panel.ROOT.owner()
