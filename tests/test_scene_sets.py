"""Per-size scene sets: which levels a panel uses, and the lower rows of a taller set."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from spriteboard.mario import scene_sets, tiles
from spriteboard.mario.scene_sets import (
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
    levels, pick, cropped = levels_for(DATA, 32)
    assert pick == 32 and not cropped
    assert levels[0]["pieces"][0][2] == 48


def test_a_missing_size_falls_back_to_the_levels():
    levels, pick, cropped = levels_for(DATA, 64)
    assert pick == 32 and not cropped
    assert levels is DATA["levels"] or levels == DATA["levels"]


def test_a_shorter_panel_shows_the_lower_rows_of_a_taller_set():
    own = {"surface": 40, "ice": [[32, 60]], "walk": [0, 32], "props": [["p", 3, 50]]}
    level = {"name": "a", "sheet": "s", "top": 4, "pieces": [[16, 0, 32, 4, own]]}
    data = {"levels": [], "scenes_by_size": {"64x64": [level]}}
    levels, pick, larger = levels_for(data, 32)
    assert (pick, larger) == (32, 64)
    assert levels[0]["top"] == 4 + 32
    x, lo, hi, top, opts = levels[0]["pieces"][0]
    assert (x, lo, hi, top) == (16, 0, 32, 4 + 32)
    assert opts == {"surface": 8, "ice": [[32, 60]], "walk": [0, 32], "props": [["p", 3, 18]]}


def test_walk_snaps_to_the_tile_grid():
    assert tiles_of(0, 36, 64) == [0, 16, 32]
    assert piece_walk([0, 0, 36], 64) == [0, 16, 32]


def test_a_gap_lists_the_tiles_he_may_stand_on():
    tiles = piece_walk([0, 0, 48, 4, {"walk": [0, 16, 48]}], 64)
    assert tiles == [0, 16, 48]
    assert stretches_of(tiles) == [(0, 16), (48, 48)]


def test_no_scene_is_bigger_than_64x64():
    sprites = Path(scene_sets.__file__).parents[1] / "sprites"
    theme = json.loads((sprites / "mario.json").read_text())
    assert set(theme["scenes_by_size"]) == {"64x64"}
    built = json.loads((sprites / "scenes.json").read_text())["scenes"]
    assert all(s["pick"][0] == 64 and s["pick"][1] <= 64 for s in built)


def test_size_key():
    assert size_key(64, 64) == "64x64"


@pytest.mark.parametrize(
    ("panel", "scene"),
    [("64x32", "64 32"), ("64x64", "64 64"), ("128x32", "64 32"), ("128x128", "64 64")],
)
def test_panel_size_is_fixed_for_a_run(panel, scene):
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
    assert out.strip() == scene


@pytest.mark.parametrize("high", [32, 48, 64])
def test_every_scene_has_its_built_picture_at_every_size(high):
    """A cropped set's scenes are found by the foot they share with the taller pick."""
    sprites = Path(scene_sets.__file__).parents[1] / "sprites"
    theme = json.loads((sprites / "mario.json").read_text())
    built = {
        (s["level"], s["x"], from_foot(s)["top"], tuple(s["pick"]))
        for s in json.loads((sprites / "scenes.json").read_text())["scenes"]
    }
    levels, pick, larger = levels_for(theme, high)
    for level in levels:
        for piece in level["pieces"]:
            x, _lo, _hi, top, _opts = piece_parts(piece, level["top"])
            assert (level["name"], x, foot_top(top, pick), (64, larger or pick)) in built


@pytest.mark.parametrize("high", [32, 48, 64])
def test_a_tall_pick_keeps_its_floor_at_the_foot(monkeypatch, high):
    monkeypatch.setattr(tiles, "H", high)
    monkeypatch.setattr(tiles, "ABOVE", high - 32)
    red, green = (255, 0, 0, 255), (0, 255, 0, 255)
    grid = [[{"fill": list(red[:3])}] * 4] * 3 + [[{"fill": list(green[:3])}] * 4]
    sc = {"level": "SMB1 a level", "tileset": "t", "background": "sky", "underwater": False}
    sc |= {"x": 0, "top": 10, "dx": 0, "dy": 0, "above": 0, "pick": [64, 64], "grid": grid}
    sc = from_foot(sc)
    assert sc["top"] == 42
    img = tiles.scene_art(sc, {}, lambda name: Image.new("RGBA", (16, 16)), set())["image"]
    assert img.getpixel((0, high - 1)) == img.getpixel((0, high - 16)) == green
    assert img.getpixel((0, high - 17)) == img.getpixel((0, 0)) == red
