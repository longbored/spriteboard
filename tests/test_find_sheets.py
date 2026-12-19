"""A sheet is found by its file's name, whichever folder it's been put in."""

import json

import pytest

from spriteboard import sheets


@pytest.fixture(autouse=True)
def back_to_none():
    yield
    sheets.use_sheets()
    sheets._where.pop("names", None)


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


def test_a_stage_is_found_by_the_sites_name_for_it_now(tmp_path):
    sheets.use_sheets(tmp_path, local=tmp_path / "none.json")
    now = put(tmp_path / "NES - Super Mario Bros. - Stages - World 1-1.png")
    assert sheets.find_sheet("smb1/stages/1-1") == now
    assert sheets.find_sheet("smb1/stages/1-2") is None
    assert sheets.find_sheet("smb3/stages/1-1") is None


def test_no_two_sheets_would_take_the_same_download():
    files = json.loads(sheets.MAP_EXAMPLE.read_text())["sheets"]
    names = [f.rsplit("/", 1)[-1] for s, f in files.items() if f and s not in sheets.BUILT]
    keys = [sheets._name_key(n) for n in names]
    assert sorted({k for k in keys if keys.count(k) > 1}) == []
