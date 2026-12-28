"""A scene on a panel taller than the 32 rows it was picked by: more of the map over it, its own
rows as they were at the foot."""

from types import SimpleNamespace

import pytest
from PIL import Image

from spriteboard.mario import theme, tiles

RED, GREEN, BLUE, SKY = (255, 0, 0), (0, 255, 0), (0, 0, 255), (90, 150, 250)
CLEAR, BLACK = (0, 0, 0, 0), (0, 0, 0, 255)


@pytest.fixture(params=[32, 48, 64])
def high(request, monkeypatch):
    h = request.param
    for module in (tiles, theme):
        monkeypatch.setattr(module, "H", h)
        monkeypatch.setattr(module, "ABOVE", h - 32)
    monkeypatch.setattr(tiles, "GROUND_Y", h - 7)
    return h - 32


@pytest.fixture
def tall(monkeypatch):
    for module in (tiles, theme):
        monkeypatch.setattr(module, "H", 64)
        monkeypatch.setattr(module, "ABOVE", 32)
    monkeypatch.setattr(tiles, "GROUND_Y", 57)


def fill(color):
    return [{"fill": list(color)}] * 4


def scene(grid, background="sky", **more):
    return {
        "level": "SMB1 a level",
        "tileset": "the tiles",
        "background": background,
        "underwater": False,
        "dx": 0,
        "grid": grid,
        **more,
    }


def no_sheet(name):
    return Image.new("RGBA", (16, 16))


def drawn(sc):
    return tiles.scene_art(sc, {}, no_sheet, set())["image"]


def test_the_rows_over_it_are_the_maps(high):
    img = drawn(scene([fill(RED), fill(GREEN), fill(BLUE), fill(BLUE)], above=32, dy=32))
    assert img.size == (64, 32 + high)
    assert img.crop((0, high, 64, high + 32)).getcolors() == [(64 * 32, (*BLUE, 255))]
    if high:
        assert img.getpixel((0, high - 1)) == (*GREEN, 255)
    if high == 32:
        assert img.getpixel((0, 0)) == (*RED, 255)


@pytest.mark.parametrize(("background", "nothing"), [("sky", CLEAR), ("black", BLACK)])
def test_what_the_map_hasnt_got_is_the_background(tall, background, nothing):
    img = drawn(scene([fill(GREEN), fill(BLUE), fill(BLUE)], background, above=8, dy=8))
    assert img.getpixel((0, 23)) == nothing
    assert img.getpixel((0, 24)) == img.getpixel((0, 31)) == (*GREEN, 255)
    assert img.getpixel((0, 40)) == (*BLUE, 255)


def test_an_older_build_has_nothing_over_it(tall):
    # (no "above"; its grid starts with the rest of the tiles its first row cuts)
    img = drawn(scene([fill(GREEN), fill(BLUE), fill(BLUE)], dy=8))
    assert img.getpixel((0, 31)) == CLEAR and img.getpixel((0, 32)) == (*GREEN, 255)


def test_what_the_panels_top_cuts_off_is_erased(high):
    """A palm's trunk, with its fronds in the rows over the scene: there where those are."""
    row = [{"fill": [0, 0, 0]}, {"fill": list(GREEN)}, None, None]
    sc = scene([[None] * 4, [None] * 4, row, row], above=32, dy=32, erase=[[7, -4, 24, 20]])
    img = drawn(sc)
    assert img.getpixel((7, high)) == (BLACK if high else CLEAR)
    assert img.getpixel((6, high)) == img.getpixel((7, high + 21)) == BLACK
    assert img.getpixel((20, high)) == (*GREEN, 255)


def test_smw_backgrounds_have_their_rows_over_it(high):
    """A cell of the atlas is 64x64 where the scene has an "above", else 64x32."""
    atlas = Image.new("RGBA", (64, 64), RED)
    atlas.paste(BLUE, (0, 32, 64, 64))
    sc = scene([fill(GREEN)], image="the atlas", bg=[[0, 0]], above=0, dy=0)

    def backdrop(sc):
        return tiles.scene_art(sc, {}, lambda name: atlas, set())["backdrop"][0][0].get()

    img = backdrop(sc)
    assert img.size == (64, 32 + high)
    assert img.getpixel((0, high)) == img.getpixel((0, high + 31)) == (*BLUE, 255)
    assert not high or img.getpixel((0, 0)) == (*RED, 255)
    del sc["above"]
    img = backdrop(sc)
    assert img.getpixel((0, high)) == img.getpixel((0, high + 31)) == (*RED, 255)
    assert not high or img.getpixel((0, high - 1)) == CLEAR


def test_a_tile_over_it_animates_only_where_it_shows(high):
    sheet = Image.new("RGBA", (32, 16), RED)
    sheet.paste(GREEN, (16, 0, 32, 16))
    coin = {"coin": [[0, 0, 16, 16], [16, 0, 16, 16]]}
    table = {"sheet": "coins", "key": [1, 2, 3], "steps": 2, "frames": coin}
    img = Image.new("RGBA", (64, 32 + high))
    steps = tiles.animate(img, [[0, -32, "coin"]], table, lambda name: sheet)
    if high < 32:  # (its last row is the 17th over the scene)
        assert steps is None
    else:
        assert [s.getpixel((0, 0)) for s in steps] == [(*RED, 255), (*GREEN, 255)]
    steps = tiles.animate(img, [[16, 4, "coin"]], table, lambda name: sheet)
    assert steps[1].getbbox() == (16, high + 4, 32, high + 20)


def test_donut_lifts_are_on_the_floor(high):
    row = [None, [7, 7], None, None]
    sc = scene([[None] * 4, [None] * 4, [None] * 4, row], above=23, dy=23)
    assert tiles.donut_lifts(sc, {(7, 7)}) == [(16, 32, 25 + high)]


def off_the_map(image, level, top, redrawn=False):
    catalog = SimpleNamespace(has=lambda name: True, sheet=lambda name: image)
    levels = SimpleNamespace(redrawn=lambda level: redrawn)
    here = SimpleNamespace(catalog=catalog, level_catalog=levels)
    return theme.Theme._off_the_map(here, {"sheet": "a map", **level}, 0, top, SKY)


def test_cut_from_the_map_it_stays_in_its_own_band(tall):
    """SMB1's maps stack rooms 240 px tall: what's over one is another."""
    level_map = Image.new("RGBA", (64, 480), RED)
    level_map.paste(BLUE, (0, 240, 64, 480))
    img = off_the_map(level_map, {}, 250)["image"]
    assert img.size == (64, 64)
    assert [img.getpixel((0, y)) for y in (0, 21, 22, 63)] == [BLACK] * 2 + [(*BLUE, 255)] * 2
    img = off_the_map(level_map, {"game": "SMB3"}, 250)["image"]
    assert img.getpixel((0, 0)) == (*RED, 255)


def test_cut_from_the_map_its_room_ends_at_the_gray(tall):
    """SMB3's maps have gray where there's no room: over it is another, right of it is nothing."""
    level_map = Image.new("RGBA", (128, 128), RED)
    level_map.paste(theme.FILLER, (0, 70, 128, 80))
    level_map.paste(theme.FILLER, (60, 80, 63, 128))
    img = off_the_map(level_map, {"game": "SMB3"}, 96)["image"]
    over = [img.getpixel((0, y))[3] for y in range(64)]
    assert over == [0] * 16 + [255] * 48
    assert img.getpixel((61, 40))[3] == 0


def test_cut_from_the_map_its_own_rows_say_what_its_like(tall):
    level_map = Image.new("RGBA", (64, 96), theme.WATER)
    level_map.paste(RED, (0, 64, 64, 96))
    art = off_the_map(level_map, {}, 64)
    assert art["full"] and not art["underwater"]
    level_map.paste(SKY, (0, 64, 64, 80))
    assert not off_the_map(level_map, {}, 64)["full"]


def test_nothings_cut_from_another_drawing_of_the_map():
    assert off_the_map(Image.new("RGBA", (64, 96), RED), {}, 64, redrawn=True) is None


def test_a_prop_stays_where_it_was_picked(high):
    prop = Image.new("RGBA", (8, 8), RED)
    here = SimpleNamespace(props={"a lift": prop})
    img = theme.Theme._with_props(
        here, Image.new("RGBA", (64, 32 + high)), [["a lift", 4, 10], ["not here", 0, 0]]
    )
    assert img.getbbox() == (4, high + 10, 12, high + 18)


def test_how_many_rows_the_build_finds_over_a_scene():
    pytest.importorskip("numpy")  # (the build's own need: the board and the checks do without)
    import build_scenes

    assert build_scenes.rows_above(100) == 96
    assert build_scenes.rows_above(8) == 8
    assert build_scenes.rows_above(250, 240) == 10


def test_the_build_leaves_the_waters_surface_out_over_the_seabed():
    np = pytest.importorskip("numpy")
    import build_scenes

    sky, water = 1, 2
    level_map = np.full((160, 64), water)
    level_map[:50] = sky  # (the surface is in the tile row at 48)

    def first(top, level=None, row=()):
        gy0 = (top - 32) // 16 * 16
        return build_scenes.water_from(level_map, level or {}, row, top, 32, gy0, sky)

    assert first(80) == 64
    assert first(100) == 64  # (none over it has any sky)
    assert first(80, {"surface": 12}) == 48  # wading: it's all there
    assert first(80, {}, [80, {"waterfall": True}]) == 48
    assert first(82) == 48  # its tiles' row is, but the sky in it isn't
    assert first(40) == 0  # the surface is in view


@pytest.fixture
def wide(monkeypatch):
    for module in (tiles, theme):
        monkeypatch.setattr(module, "W", 128)
    monkeypatch.setattr(theme, "WIDER", 64)


def test_a_wider_panel_shows_whats_right_of_the_scene(wide):
    row = [{"fill": list(BLUE)}] * 4 + [{"fill": list(GREEN)}] * 2
    img = drawn(scene([row, row], above=0, dy=0))
    assert img.size == (128, 32)
    assert [img.getpixel((x, 0)) for x in (63, 64, 95, 96)] == [
        (*BLUE, 255),
        (*GREEN, 255),
        (*GREEN, 255),
        CLEAR,
    ]


def test_a_background_cell_is_as_big_as_the_build_says(wide):
    atlas = Image.new("RGBA", (256, 128), RED)
    atlas.paste(BLUE, (128, 96, 192, 128))
    atlas.paste(GREEN, (192, 96, 256, 128))
    sc = scene([fill(GREEN)], image="it", bg=[[128, 0]], above=0, dy=0, cell=[128, 128])
    img = tiles.scene_art(sc, {}, lambda name: atlas, set())["backdrop"][0][0].get()
    assert img.getpixel((63, 0)) == (*BLUE, 255) and img.getpixel((64, 31)) == (*GREEN, 255)


@pytest.mark.parametrize(
    ("hi", "floor", "walk"),
    [
        (48, [64, None], (112, None)),  # it goes on all the way
        (48, [20, None], (72, None)),  # something on it: he stops short, it doesn't
        (48, [20, 20], (72, 84)),  # a drop
        (48, [0, 0], (52, 64)),
        (30, [64, None], (30, None)),  # it ended in the scene already
        (48, None, (48, None)),  # no floor info
    ],
)
def test_how_far_he_walks_on_a_wider_panel(wide, hi, floor, walk):
    assert theme.Theme._floor(None, 0, hi, floor) == walk


def test_a_wider_panel_keeps_the_donuts_the_map_has(wide):
    row = [None, [7, 7], None, None, [7, 7], None, None, None]
    sc = scene([[None] * 8, [None] * 8, [None] * 8, row], above=23, dy=23)
    assert tiles.donut_lifts(sc, {(7, 7)}) == [(16, 32, 25), (64, 80, 25)]
