"""The Sprites tab's other elements (clock digits, the 1-up, the star, smoke, props): listed as
entries, saved back in their own shape, and mario.json left as it was around them."""

import json

import pytest
from PIL import Image

from studio.tabs import files, sprites

ALL = [
    "smb1_digits",
    "smb3_digits",
    "smw_digits",
    "smb1_oneup",
    "smb3_oneup",
    "smb3_oneup_label",
    "smw_oneup",
    "smw_star",
    "smw_smoke",
    "smb1_cloud_lift",
]


@pytest.fixture
def sheet(repo, monkeypatch, tmp_path):
    """Every sheet is a big blank one (the tests have no sprite sheets)."""
    path = tmp_path / "sheet.png"
    Image.new("RGB", (4000, 4000)).save(path)
    monkeypatch.setattr(sprites, "find_sheet", lambda _id: path)
    return path


def entry(name):
    return next(
        e for e in sprites.state()["entries"] if e["kind"] == "effect" and e["name"] == name
    )


def request(e, to="repo"):
    """What the page sends: the entry's spec as it has it."""
    return {
        "kind": "effect",
        "name": e["name"],
        "effect": e["effect"],
        "game": e["game"],
        "shared": False,
        "new": False,
        "spec": json.loads(json.dumps(e["spec"])),
        "to": to,
    }


def test_each_element_is_listed_under_a_heading(repo):
    found = {e["name"]: e for e in sprites.state()["entries"] if e["kind"] == "effect"}
    for name in ALL:
        assert name in found, name
    assert found["smw_digits"]["section"] == "Clock digits"
    assert found["smw_oneup"]["section"] == "Items"
    assert found["smw_star"]["section"] == "Items"
    assert found["smb1_cloud_lift"]["section"] == "Props"
    assert found["smw_digits"]["spec"]["frames"].keys() == {str(d) for d in range(10)}
    assert set(found["smb1_oneup"]["spec"]["frames"]) == {
        "oneup",
        "underground",
        "underwater",
        "label",
    }
    # a "1UP" off another sheet is its own entry, on that sheet
    assert "label" not in found["smb3_oneup"]["spec"]["frames"]
    assert found["smb3_oneup_label"]["spec"]["sheet"] == "smb3/misc/hud-font"


@pytest.mark.parametrize("name", ALL)
def test_saving_an_element_unchanged_leaves_mario_json_as_it_was(sheet, name):
    before = files.THEME.read_bytes()
    sprites.save(request(entry(name)))
    assert files.THEME.read_bytes() == before


def test_moving_a_digit_changes_only_its_line(sheet):
    before = files.THEME.read_text()
    e = entry("smw_digits")
    req = request(e)
    req["spec"]["frames"]["5"][0] += 1
    sprites.save(req)
    after = files.THEME.read_text()
    a, b = before.splitlines(), after.splitlines()
    assert len(a) == len(b)
    assert sum(x != y for x, y in zip(a, b, strict=True)) == 1
    old = json.loads(before)
    new = json.loads(after)
    old["games"]["SMW"]["digits"]["frames"]["5"][0] += 1
    assert new == old


def test_a_one_up_keeps_its_shape(sheet):
    req = request(entry("smw_oneup"))
    req["spec"]["frames"]["oneup"] = [10, 20]
    req["spec"]["frames"]["label"] = [1, 2, 16, 8]
    sprites.save(req)
    one = json.loads(files.THEME.read_text())["games"]["SMW"]["oneup"]
    assert one["frame"] == [10, 20] and one["label"] == [1, 2, 16, 8]
    assert "frames" not in one and "underground" not in one


def test_an_off_sheet_label_saves_into_its_one_up(sheet):
    req = request(entry("smb3_oneup_label"))
    req["spec"]["frames"]["label"] = [3, 4, 16, 8]
    sprites.save(req)
    one = json.loads(files.THEME.read_text())["games"]["SMB3"]["oneup"]
    assert one["label"] == [3, 4, 16, 8] and one["label_sheet"] == "smb3/misc/hud-font"
    assert one["frame"] == [241, 292]  # (the mushroom itself is as it was)


def test_the_star_and_smoke_are_lists_of_frames(sheet):
    req = request(entry("smw_star"))
    req["spec"]["frames"]["star"].append([104, 568])
    sprites.save(req)
    star = json.loads(files.THEME.read_text())["games"]["SMW"]["star"]
    assert star["frames"][-1] == [104, 568] and star["chance"] == 0.05 and star["size"] == [16, 16]
    req = request(entry("smw_smoke"))
    req["spec"]["frames"]["smoke"][0] = [230, 1700]
    sprites.save(req)
    smoke = json.loads(files.THEME.read_text())["smoke"]
    assert smoke["frames"][0] == [230, 1700] and len(smoke["frames"]) == 4


def test_a_prop_keeps_its_frame(sheet):
    req = request(entry("smb1_cloud_lift"))
    req["spec"]["frames"]["prop"] = [116, 74, 40, 8]
    sprites.save(req)
    prop = json.loads(files.THEME.read_text())["props"]["smb1_cloud_lift"]
    assert prop["frame"] == [116, 74, 40, 8] and "_comment" in prop


def test_what_wont_do_is_refused_and_nothing_is_written(sheet):
    before = files.THEME.read_bytes()
    bad = request(entry("smw_digits"))
    del bad["spec"]["frames"]["3"]
    with pytest.raises(ValueError, match="group called 3"):
        sprites.save(bad)
    off = request(entry("smw_star"))
    off["spec"]["frames"]["star"][0] = [99999, 0]
    with pytest.raises(ValueError, match="off the sheet"):
        sprites.save(off)
    extra = request(entry("smw_smoke"))
    extra["spec"]["frames"]["other"] = [0, 0]
    with pytest.raises(ValueError, match="groups called"):
        sprites.save(extra)
    assert files.THEME.read_bytes() == before


def test_mine_goes_to_sprites_json_and_leaves_mario_json(sheet):
    before = files.THEME.read_bytes()
    req = request(entry("smw_star"), to="mine")
    req["spec"]["frames"]["star"][0] = [9, 568]
    sprites.save(req)
    assert files.THEME.read_bytes() == before
    assert sprites.sprite_overrides()["SMW star"]["frames"][0] == [9, 568]
    assert entry("smw_star")["spec"]["frames"]["star"][0] == [9, 568]
    with pytest.raises(ValueError, match="prop"):
        sprites.save(request(entry("smb1_cloud_lift"), to="mine"))
