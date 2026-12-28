"""Finding SMW's animated tiles on a map (tools/smw.py)."""

import numpy as np

from tools import smw


def test_a_row_of_water_is_found_once_a_tile(monkeypatch):
    """The water's third step is its first shifted by half a tile, so a row of it also matches
    halfway between its tiles; animating those too would draw over the real ones."""
    first = np.random.default_rng(0).integers(0, 200, (16, 16, 3), dtype=np.uint8)
    third = np.roll(first, 8, axis=1)
    monkeypatch.setattr(
        smw, "TILE_ANIMS", {"water": [[0, 0, 16, 16], [16, 0, 16, 16]], "coin": [[32, 0, 16, 16]]}
    )
    coin = np.full_like(first, 250)
    coin[..., 2] = 0
    tiles = np.concatenate([first, third, coin], axis=1)
    stage = np.zeros((32, 96, 4), dtype=np.uint8)
    stage[16:, 16:64, :3] = np.tile(first, (1, 3, 1))
    stage[3:19, 72:88, :3] = coin  # off the grid, as the Bonus Game's blocks are
    stage[..., 3] = 255
    assert smw.find_tiles(stage, tiles) == [
        [16, 16, "water"],
        [32, 16, "water"],
        [48, 16, "water"],
        [72, 3, "coin"],
    ]
