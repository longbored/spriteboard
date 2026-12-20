"""SMW's see-through things: the ghosts in its dimmest rooms, and the ghost ship's mist."""

from types import SimpleNamespace

from PIL import Image

from spriteboard.mario.scene import MarioScene
from tools import smw


def test_a_see_through_ghost_is_half_its_colors_over_the_wall():
    img = Image.new("RGB", (2, 1), (40, 40, 40))
    ghost = SimpleNamespace(draw=lambda im: im.putpixel((0, 0), (200, 100, 0)))
    MarioScene._draw_see_through(None, ghost, img)
    assert img.getpixel((0, 0)) == (140, 90, 40)
    assert img.getpixel((1, 0)) == (40, 40, 40)


def test_a_half_bright_background_keeps_its_sky():
    panel = Image.new("RGB", (2, 1), smw.PLACEHOLDER)
    panel.putpixel((0, 0), (100, 60, 20))
    out = smw.panel(panel, {"half": True}, [0, 0, 2, 1])
    assert out.getpixel((0, 0)) == (50, 30, 10)
    assert out.getpixel((1, 0)) == smw.PLACEHOLDER


def test_windows_stay_put_on_the_screen_up_a_tall_room():
    bg = {"frames": [[0, 0, 512, 512]], "row": 192}
    rows = [smw.window({}, 0, top, bg, [0, 2048])[1] for top in (500, 900, 1500)]
    assert rows == [192 + 96] * 3


def test_every_smw_map_has_a_background_there_is():
    from spriteboard.mario.levels import LevelCatalog

    sheets = LevelCatalog().games["SMW"]["sheets"]
    named = {s["background"] for s in sheets.values() if s.get("background")}
    assert named <= set(smw.backgrounds())


def test_what_drifts_in_front_of_a_map():
    ship = "smw/stages/sunken-ghost-ship-"
    assert smw.front_layer(ship + "1-3") == {"id": smw.MIST, "adds": True}
    assert smw.front_layer(ship + "2-3") is None
    assert {smw.front_layer(s)["id"] for s in smw.LEVELS if smw.fish_layer(s)} == {smw.FISH}
