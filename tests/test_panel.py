"""The display's size: what a config says it is, and how a scene fits it."""

import json

import pytest
import site_settings as st
from PIL import Image
from test_settings import BOARD

from spriteboard import panel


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
    ("size", "fits"),
    [
        ((64, 32), (32, 1)),
        ((64, 48), (48, 1)),
        ((64, 64), (64, 1)),
        ((64, 128), (64, 1)),
        ((128, 32), (32, 1)),
        ((128, 64), (32, 2)),
        ((128, 128), (64, 2)),
        ((192, 96), (32, 3)),
    ],
)
def test_how_a_scene_fits(size, fits):
    assert panel.fit(*size) == fits


def test_a_scene_is_centered_on_black():
    white = Image.new("RGB", (64, 32), "white")
    assert panel.on_panel(white, (64, 32)).tobytes() == white.tobytes()
    out = panel.on_panel(white, (128, 32))
    assert out.size == (128, 32) and out.getbbox() == (32, 0, 96, 32)
    assert panel.on_panel(white, (128, 64)).getbbox() == (0, 0, 128, 64)


def test_the_command_line_then_the_config_say_the_size(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"panel": {"rows": 64}}))
    for argv, size in (
        ([], (64, 64)),
        (["--panel", "128x64"], (128, 64)),
        (["--panel=128x128", f"--config={config}"], (128, 128)),
        (["--config", str(tmp_path / "none.json")], (64, 32)),
    ):
        monkeypatch.setenv(panel.VAR, "")
        monkeypatch.delenv(panel.VAR)
        panel.from_args(config, argv)
        assert panel.current() == size


def saved(tmp_path, size, have=None):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"panel": have} if have else {}))
    return st.save_board(config, {**BOARD, **size}).get("panel", {})


def test_the_settings_page_saves_the_size(tmp_path):
    assert not saved(tmp_path, {"cols": 64, "rows": 32})  # (the usual: nothing to write)
    assert saved(tmp_path, {"cols": 128, "rows": 64})["cols"] == 128
    assert saved(tmp_path, {}, {"rows": 64, "led_rgb_sequence": "RBG"}) == {
        "rows": 64,
        "led_rgb_sequence": "RBG",
        "gpio_mapping": "adafruit-hat",
        "gpio_slowdown": 4,
        "brightness": 60,
    }


@pytest.mark.parametrize(
    "bad", [{"cols": 32}, {"rows": 16}, {"chain_length": 0}, {"pixel_mapper": "a=b"}, {"rows": 999}]
)
def test_a_size_no_scene_fits_isnt_saved(tmp_path, bad):
    with pytest.raises(ValueError, match="panel"):
        saved(tmp_path, bad)
