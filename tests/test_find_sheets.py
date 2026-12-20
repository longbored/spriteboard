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


@pytest.mark.parametrize(
    ("sheet", "now"),
    [
        ("smb3/stages/1-1", "Grass Land - World 1-1"),
        ("smb3/stages/7-airship", "Pipe Land - World 7-Airship"),
        ("smb3/stages/8-bowsers-castle", "Dark Land - World 8-Bowser's Castle"),
        ("smb3/stages/5-hammer-brother-3-4", "Sky Land - World 5-Hammer Brothers 3 & 4"),
        ("smb3/stages/6-10", "Ice Land - World 6-10"),
        ("smb3/overworld/world-1-grass-land", "World Maps - World 1_ Grass Land"),
    ],
)
def test_smb3s_are_found_by_their_names_now(tmp_path, sheet, now):
    sheets.use_sheets(tmp_path, local=tmp_path / "none.json")
    here = put(tmp_path / f"NES - Super Mario Bros. 3 - {now}.png")
    assert sheets.find_sheet(sheet) == here
    assert [s for s in sheets.sheet_ids() if sheets.find_sheet(s)] == [sheet]


def test_the_shared_smb3_maps_come_before_the_sites(tmp_path):
    """They're the ones the scenes were picked on."""
    sheets.use_sheets(tmp_path, local=tmp_path / "none.json")
    put(tmp_path / "NES - Super Mario Bros. 3 - Grass Land - World 1-1.png")
    shared = put(tmp_path / "World 1 - Grass Land - 1-01.png")
    assert sheets.find_sheet("smb3/stages/1-1") == shared


def test_no_two_sheets_would_take_the_same_download():
    data = json.loads(sheets.MAP_EXAMPLE.read_text())
    assert set(data["renamed"]) <= set(data["sheets"])
    files = [f for s, f in data["sheets"].items() if f and s not in sheets.BUILT]
    names = [f.rsplit("/", 1)[-1] for f in (*files, *data["renamed"].values())]
    keys = [sheets._name_key(n) for n in names]
    assert sorted({k for k in keys if keys.count(k) > 1}) == []


def test_a_missing_smb3_map_points_to_the_zip_of_them():
    from studio.tabs import sheets as tab

    assert tab.detail("smb3/stages/1-1")["page"] == tab.maps_pages()["SMB3"]
    assert "spriters-resource" in tab.detail("smb3/enemies/enemies")["page"]
    assert "spriters-resource" in tab.detail("smb1/stages/1-1")["page"]
