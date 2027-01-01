"""Telling doors and pipes on a map by the pattern of their tiles, whatever their colors."""

import numpy as np

from spriteboard.mario.levels import known_marks
from spriteboard.mario.stage import EXITS
from studio.tabs.areas import MARK_KEYS
from tools import find_marks


def a_map(at, colors):
    """A map with a made-up pipe mouth's pattern at (x, y)."""
    rng = np.random.default_rng(1)
    tile = rng.integers(0, 3, (14, 30))
    tile[7, :3] = (0, 1, 2)
    rgba = np.zeros((96, 128, 4), np.uint8)
    x, y = at
    rgba[y + 1 : y + 15, x + 1 : x + 31, :3] = np.array(colors)[tile]
    rgba[y + 1 : y + 15, x + 1 : x + 31, 3] = 255
    return tile, rgba


def test_a_pipe_is_known_in_any_colors(monkeypatch):
    green, yellow = (
        [(0, 0, 0), (0, 200, 0), (90, 250, 90)],
        [(9, 9, 9), (200, 180, 0), (255, 240, 0)],
    )
    tile, rgba = a_map((32, 48), green)
    monkeypatch.setitem(find_marks.KNOWN, "SMB1", {"pipe": find_marks.pattern(tile)})
    assert find_marks.find("SMB1", rgba) == [["pipe", 32, 48]]
    assert find_marks.find("SMB1", a_map((64, 16), yellow)[1]) == [["pipe", 64, 16]]


def test_an_smb3_door_is_a_brown_box():
    rgba = np.zeros((96, 64, 4), np.uint8)
    rgba[32:64, 16:32] = (*find_marks.SMB3_DOORS[1], 255)
    assert find_marks.find("SMB3", rgba) == [["door", 16, 64]]


def test_a_wider_patch_of_a_doors_color_is_no_door():
    rgba = np.zeros((96, 64, 4), np.uint8)
    rgba[32:64, 16:48] = (*find_marks.SMB3_DOORS[0], 255)
    assert find_marks.find("SMB3", rgba) == []


def test_an_smb3_black_door_is_a_box_in_a_wall():
    rgba = np.zeros((96, 64, 4), np.uint8)
    rgba[..., :3] = (255, 204, 197)
    rgba[..., 3] = 255
    rgba[32:64, 16:32] = (0, 0, 0, 255)
    rgba[64, 16:32] = (0, 0, 0, 255)
    assert find_marks.find("SMB3", rgba) == [["door", 16, 64]]


def test_a_black_box_open_above_is_no_door():
    rgba = np.zeros((96, 64, 4), np.uint8)
    rgba[..., :3] = (255, 204, 197)
    rgba[..., 3] = 255
    rgba[32:64, 16:32] = (0, 0, 0, 255)
    rgba[31, 16:32] = (0, 0, 0, 255)
    rgba[64, 16:32] = (0, 0, 0, 255)
    assert find_marks.find("SMB3", rgba) == []


def test_the_bottom_of_a_hanging_pipe_is_no_pipe(monkeypatch):
    tile, rgba = a_map((32, 48), [(0, 0, 0), (0, 200, 0), (90, 250, 90)])
    rgba[32:48, 33:63, :3] = np.arange(30)[None, :, None]  # more of it above: stripes down
    rgba[32:48, 33:63, 3] = 255
    monkeypatch.setitem(find_marks.KNOWN, "SMB1", {"pipe": find_marks.pattern(tile)})
    assert find_marks.find("SMB1", rgba) == []


def a_net(high, wide):
    """A clear map with nothing but mesh, 8 x 8 tiles of it, framed a tile thick."""
    rgba = np.zeros((high * 8 + 16, wide * 8 + 16, 4), np.uint8)
    rgba[4:-4, 4:-4, 3] = 255  # the frame, black
    mesh = np.zeros((8, 8), np.uint8)
    for i in range(8):
        mesh[i, i] = mesh[i, (9 - i) % 8] = mesh[i, (i + 1) % 8] = 255
    rgba[8:-8, 8:-8, 3] = np.tile(mesh, (high, wide))
    return rgba


def test_a_net_is_its_mesh_and_half_its_frame():
    rgba = a_net(6, 10)
    assert find_marks.find_nets(rgba) == ([[4, 91, 58, 52]], [])


def test_a_net_with_a_corner_out_is_two_boxes():
    rgba = a_net(6, 10)
    rgba[8:24, 8:24, 3] = 0
    assert find_marks.find_nets(rgba)[0] == [[4, 91, 58, 36], [20, 91, 58, 52]]


def test_lines_are_solid_or_dotted_and_go_across_a_panel():
    rgba = np.zeros((64, 200, 4), np.uint8)
    rgba[10, 5:105, 3] = 255
    rgba[30, 50:120] = (*(255, 255, 255), 255)
    rgba[30, 51:120:2] = (0, 0, 0, 255)
    rgba[50, 5:60, 3] = 255  # too short
    assert find_marks.find_lines(rgba) == [[5, 104, 10], [51, 119, 30]]


def test_the_list_in_the_repo_is_of_kinds_the_board_knows():
    known = known_marks()
    assert known
    assert {key for found in known.values() for key in found} == set(MARK_KEYS)
    kinds = {kind for found in known.values() for kind, _, _ in found.get("exits", ())}
    assert kinds == set(EXITS)
