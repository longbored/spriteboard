"""The Live list's order: each map under its level's world, whatever size its scenes are."""

from types import SimpleNamespace

from studio import listing
from tools import stages

SHEET = "smb3/stages/5-3"


def test_a_map_with_scenes_at_only_one_size_is_in_its_world(monkeypatch):
    monkeypatch.setattr(stages, "stage_files", lambda game: [(SHEET, "World 5 - Sky Land", "5-3")])
    level = {"name": "SMB3 5-3", "sheet": SHEET, "game": "SMB3", "pieces": [[592, 0, 48]]}
    scene = SimpleNamespace(levels=[SimpleNamespace(game="SMB3", name="SMB3 5-3")])

    def place(theme):
        return listing.map_order(scene, ["SMB3"], theme)[1][0]

    short, tall = (
        place({"levels": [level]}),
        place({"levels": [], "scenes_by_size": {"64x64": [level]}}),
    )
    assert tall == short
    assert tall[1] != "Other maps" and tall[2] == SHEET
