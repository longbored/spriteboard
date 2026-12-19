"""A sheet is found by its file's name, whichever folder it's been put in."""

import json

from spriteboard import sheets

HERO = "smb1/characters/mario-luigi"


def named(sheet):
    return json.loads(sheets.MAP_EXAMPLE.read_text())["sheets"][sheet]


def put(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


def test_a_download_dropped_in_any_folder_is_found(tmp_path):
    sheets.use_sheets(tmp_path, local=tmp_path / "none.json")
    assert sheets.find_sheet(HERO) is None
    name = named(HERO).rsplit("/", 1)[-1]
    dropped = put(tmp_path / "downloads" / name)
    sheets._where.pop("names")  # (as a second later)
    assert sheets.find_sheet(HERO) == dropped
    assert sheets.sheet_file(HERO) == f"downloads/{name}"


def test_its_own_folder_comes_first(tmp_path):
    sheets.use_sheets(tmp_path, local=tmp_path / "none.json")
    put(tmp_path / "a" / named(HERO).rsplit("/", 1)[-1])
    own = put(tmp_path / named(HERO))
    assert sheets.find_sheet(HERO) == own


def test_a_built_sheet_is_only_where_it_is_built(tmp_path):
    sheets.use_sheets(tmp_path, local=tmp_path / "none.json")
    for sheet in sheets.BUILT:
        put(tmp_path / "old" / named(sheet).rsplit("/", 1)[-1])
        assert sheets.find_sheet(sheet) is None
