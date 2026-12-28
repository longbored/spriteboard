"""What on a scene is in front of everyone: Bowser's parapets, the forest's trunks."""

from datetime import datetime

from blank import blank_theme
from PIL import Image

from spriteboard.mario import paint
from spriteboard.mario import scene as scenes
from spriteboard.mario.levels import LevelCatalog
from spriteboard.scene import GROUND_Y, H, W
from spriteboard.sprites import Sprite

BRICK = (100, 100, 88)
TOP = GROUND_Y - 9


def test_he_walks_behind_the_parapets(monkeypatch):
    art = Image.new("RGBA", (W, H))
    art.paste((*BRICK, 255), (32, TOP, 48, GROUND_Y - 1))  # one, and a gap either side
    theme = blank_theme(in_front=[(0, TOP, W, GROUND_Y - 1)])
    for stage in theme.levels[0].stages:
        stage.image = Sprite(art)
    monkeypatch.setattr(scenes, "Theme", lambda *a, **k: theme)
    board = scenes.MarioScene([])
    board.hero.x, board.hero.state = 26.0, "idle"
    img = paint.draw(board, datetime(2026, 1, 1, 12, 0))
    row = GROUND_Y - 4
    assert img.getpixel((36, row)) == BRICK, "the parapet covers him"
    assert img.getpixel((30, row)) == (255, 255, 255), "he shows beside it"
    assert img.getpixel((36, TOP - 2)) == (255, 255, 255), "and over it"


def test_bowsers_room_has_its_parapets_in_front():
    assert LevelCatalog().in_front("smw/stages/bowser-boss-room") == [[0, 184, 256, 9]]


def test_only_the_trunks_through_the_floor_are_in_front():
    trunks = {x for x, *_ in LevelCatalog().in_front("smw/stages/forest-of-illusion-3")}
    assert 2800 in trunks and 2880 not in trunks
