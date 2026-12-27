"""Per-size scene sets: which levels a panel uses, and the lower-left crop of a larger set."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from spriteboard.mario import scene_sets, tiles
from spriteboard.mario.scene_sets import (
    crop_piece,
    foot_top,
    from_foot,
    levels_for,
    piece_parts,
    piece_walk,
    size_key,
    stretches_of,
    tiles_of,
)

DATA = {
    "levels": [
        {
            "name": "a",
            "sheet": "s",
            "top": 100,
            "pieces": [[0, 0, 48], [64, 0, 48, 120, {"surface": 8, "ice": [[32, 64]]}]],
        }
    ]
}


def test_64_uses_the_levels():
    levels, pick, cropped = levels_for(DATA, 64, 32)
    assert pick == (64, 32) and not cropped
    assert levels[0]["pieces"][0][2] == 48


def test_a_missing_size_falls_back_to_64_until_a_larger_set_exists():
    levels, pick, cropped = levels_for(DATA, 128, 128)
    assert pick == (64, 32) and not cropped
    assert levels is DATA["levels"] or levels == DATA["levels"]


def test_a_smaller_panel_crops_the_lower_left_of_a_larger_set():
    data = {
        **DATA,
        "scenes_by_size": {
            "128x128": [
                {
                    "name": "a",
                    "sheet": "s",
                    "top": 4,
                    "pieces": [[16, 0, 112, 4, {"surface": 104, "ice": [[32, 120]]}]],
                }
            ]
        },
    }
    levels, pick, cropped = levels_for(data, 96, 32)
    assert cropped and pick == (96, 32)
    piece = levels[0]["pieces"][0]
    assert piece[0] == 16
    assert piece[2] == 80  # walk clamped to 96-16
    assert piece[3] == 4 + 96  # top moved down to the lower-left 32 rows
    assert piece[4]["surface"] == 104 - 96
    assert piece[4]["ice"] == [[32, 96]]


def test_crop_piece_clips_ice_and_walk():
    piece = crop_piece([0, 0, 112, 10, {"ice": [[0, 40], [80, 120]]}], 10, 128, 128, 64, 32)
    assert piece[2] == 48
    assert piece[4]["ice"] == [[0, 40]]


def test_walk_snaps_to_the_tile_grid():
    assert tiles_of(0, 36, 64) == [0, 16, 32]
    assert piece_walk([0, 0, 36], 64) == [0, 16, 32]


def test_a_gap_lists_the_tiles_he_may_stand_on():
    tiles = piece_walk([0, 0, 112, 4, {"walk": [0, 16, 32, 64, 80, 96, 112]}], 128)
    assert tiles == [0, 16, 32, 64, 80, 96, 112]
    assert stretches_of(tiles) == [(0, 32), (64, 112)]


def test_crop_keeps_a_gap_in_the_lower_left():
    piece = crop_piece([0, 0, 112, 10, {"walk": [0, 16, 48, 64, 96, 112]}], 10, 128, 128, 64, 32)
    assert piece[1:3] == [0, 48]
    assert piece[4]["walk"] == [0, 16, 48]


def test_size_key():
    assert size_key(96, 64) == "96x64"


@pytest.mark.parametrize("panel", ["64x32", "96x32", "128x32", "64x64", "128x128"])
def test_panel_size_is_fixed_for_a_run(panel):
    """Size is read at import, so each size is its own process."""
    env = {**os.environ, "SPRITEBOARD_PANEL": panel, "PYTHONPATH": os.pathsep.join(sys.path)}
    out = subprocess.check_output(
        [
            sys.executable,
            "-c",
            "from spriteboard.scene import W, H; print(W, H)",
        ],
        env=env,
        text=True,
    )
    w, h = panel.split("x")
    assert out.split() == [w, h]


@pytest.mark.parametrize("size", [(64, 32), (96, 32), (96, 64), (128, 32), (128, 64), (128, 128)])
def test_every_scene_has_its_built_picture_at_every_size(size):
    """A cropped set's scenes are found by the foot they share with the larger pick."""
    sprites = Path(scene_sets.__file__).parents[1] / "sprites"
    theme = json.loads((sprites / "mario.json").read_text())
    built = {
        (s["level"], s["x"], from_foot(s)["top"], tuple(s["pick"]))
        for s in json.loads((sprites / "scenes.json").read_text())["scenes"]
    }
    levels, pick, larger = levels_for(theme, *size)
    for level in levels:
        for piece in level["pieces"]:
            x, _lo, _hi, top, _opts = piece_parts(piece, level["top"])
            assert (level["name"], x, foot_top(top, pick[1]), larger or pick) in built


@pytest.mark.parametrize("high", [32, 64, 128])
def test_a_tall_pick_keeps_its_floor_at_the_foot(monkeypatch, high):
    monkeypatch.setattr(tiles, "H", high)
    monkeypatch.setattr(tiles, "ABOVE", high - 32)
    red, green = (255, 0, 0, 255), (0, 255, 0, 255)
    grid = [[{"fill": list(red[:3])}] * 8] * 7 + [[{"fill": list(green[:3])}] * 8]
    sc = {"level": "SMB1 a level", "tileset": "t", "background": "sky", "underwater": False}
    sc |= {"x": 0, "top": 10, "dx": 0, "dy": 0, "above": 0, "pick": [128, 128], "grid": grid}
    sc = from_foot(sc)
    assert sc["top"] == 106
    img = tiles.scene_art(sc, {}, lambda name: Image.new("RGBA", (16, 16)), set())["image"]
    assert img.getpixel((0, high - 1)) == img.getpixel((0, high - 16)) == green
    assert img.getpixel((0, high - 17)) == img.getpixel((0, 0)) == red
