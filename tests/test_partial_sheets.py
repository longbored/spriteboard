"""A copy with only some of the sheets, or with them in a folder of their own."""

import json
import os

import pytest

from spriteboard import sheets


@pytest.fixture
def builder():
    from tools import build_scenes

    return build_scenes


LEVELS = [
    {"name": "SMB1 1-1", "sheet": "smb1/stages/1-1"},
    {"name": "SMB3 1-1", "game": "SMB3", "sheet": "smb3/stages/1-1"},
    {"name": "SMB3 1-2", "game": "SMB3", "sheet": "smb3/stages/1-2"},
    {"name": "SMB3 1-3", "game": "SMB3", "sheet": "smb3/stages/1-3"},
]
OLD = [
    {"level": "SMB1 1-1", "grid": [[[0, 0]]]},
    {"level": "SMB3 1-1", "grid": [[[0, 0]]]},
    {"level": "SMB3 1-2", "grid": [[[0, 0]]]},
    {"level": "SMB3 1-3", "grid": [[[16, 0, {"sheet": "smb3/built/scene-tiles"}]]]},
    {"level": "gone", "grid": []},
]


def test_a_level_that_cant_be_built_keeps_its_scenes(builder):
    still = builder.kept(OLD, LEVELS, {"SMB3 1-1"})
    assert [s["level"] for s in still] == ["SMB1 1-1", "SMB3 1-2"], (
        "but not those using a sheet that's made again without their tiles"
    )


def test_a_kept_scene_loses_a_tile_made_here_only_where_its_own_window_doesnt_show_it(builder):
    made = [16, 0, {"sheet": "smb3/built/scene-tiles"}]
    tall = {"level": "SMB3 1-3", "dx": 0, "dy": 16, "grid": [[made, [0, 0]], [[0, 0], [0, 0]]]}
    (still,) = builder.kept([tall], LEVELS, {"SMB3 1-1"})
    assert still["grid"] == [[None, [0, 0]], [[0, 0], [0, 0]]]
    assert tall["grid"][0][0] == made
    assert builder.kept([{**tall, "dy": 0}], LEVELS, {"SMB3 1-1"}) == []


def test_a_map_thats_been_redrawn_is_told_by_its_size_or_its_sky(monkeypatch):
    from spriteboard.mario import levels

    monkeypatch.setattr(levels, "image_colors", lambda sheet: {(1, 2, 3)})

    def redrawn(size, game, sky=(1, 2, 3)):
        catalog = levels.LevelCatalog(size_of=lambda sheet: size)
        catalog.sheets["smb3/stages/1-1"]["sky"] = list(sky)
        return catalog.redrawn({"sheet": "smb3/stages/1-1", "game": game})

    assert not redrawn((2816, 640), game="SMB3")
    assert redrawn((2816, 624), game="SMB3")
    assert redrawn((2816, 640), game="SMB3", sky=[9, 9, 9])
    assert not redrawn((2816, 640), game="SMB1", sky=[9, 9, 9])
    assert not redrawn(None, game="SMB3"), "no map here"


def test_a_game_that_isnt_built_keeps_the_sheets_made_for_it(builder):
    still = builder.kept(OLD, LEVELS, {"SMB1 1-1"})
    assert [s["level"] for s in still] == ["SMB3 1-1", "SMB3 1-2", "SMB3 1-3"]


def test_building_with_no_sheets_says_so_and_changes_nothing(builder, tmp_path, monkeypatch):
    sheets.use_sheets(tmp_path)
    monkeypatch.setattr(builder, "save", lambda *a, **kw: pytest.fail("saved a sheet"))
    with pytest.raises(SystemExit, match="nothing to build"):
        builder.main()


def test_a_tool_finds_the_sheets_where_the_config_says(tmp_path):
    folder, config = tmp_path / "mine", tmp_path / "config.json"
    config.write_text(json.dumps({"sprites_dir": str(folder)}))
    sheets.use_sheets()
    sheets.use_config(config)
    assert sheets.sprites_dir() == folder
    assert os.environ[sheets.VAR] == str(folder.resolve()), "and so do the programs it starts"


def test_a_tool_the_studio_started_keeps_the_studios_folder(tmp_path):
    sheets.use_sheets(tmp_path / "studio")
    sheets.use_config(tmp_path / "none.json")
    assert sheets.sprites_dir() == tmp_path / "studio"
