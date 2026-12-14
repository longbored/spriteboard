"""The stage maps, every game alike: the sheets whose IDs are "<game>/stages/..."
(sheets.example.json), and where each one's file is says its world and title: our
layout has a folder per world (SMB1's 'World 1', SMB3's 'World 1 - Grass Land', SMW's
'Yoshi's Island'), each map named '<game prefix> - <world> Stages - <title>.png'
('1-1', '2-Fortress', 'Yoshi's Island 4 (1_2)'). Shared by scene_picker.py and
lunar_magic.py.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spriteboard.sheets import find_sheet, sheet_ids  # noqa: E402

# Not stages to pick from: the moving parts of a level (games.example.json marks each image
# "role": "moving"; these names catch one not marked yet), and Japanese versions (SMW's).
SKIP = ("movable-stage-object", "scrolling-water-overlay", "jpn", "-background")


def moving_parts():
    """The sheet IDs the level catalog says are moving parts of a level, not maps."""
    from spriteboard.mario.levels import LevelCatalog
    return {sid for sid, have in LevelCatalog().sheets.items() if have.get("role") == "moving"}


def stage_files(game):
    """[(sheet ID, world, title)] for every pickable stage of a game that's here."""
    out, moving = [], moving_parts()
    for sheet in sheet_ids(f"{game.lower()}/stages/"):
        p = find_sheet(sheet)
        if p is None or sheet in moving or any(s in sheet.split("/")[-1] for s in SKIP):
            continue
        title = p.stem.split(" Stages - ", 1)[-1]
        out.append((sheet, p.parent.name, title))
    return sorted(out, key=lambda t: str(find_sheet(t[0])))


# SMW's worlds in the order the game goes through them (its folders sort by name)
SMW_WORLDS = ("Yoshi's Island", "Donut Plains", "Vanilla Dome", "Twin Bridges", "Forest of Illusion",
              "Chocolate Island", "Valley of Bowser", "Star World", "Special World")


def world(game, folder):
    """A stage's world, numbered, from its folder: 'World 1' (SMB3's 'World 1 - Grass Land'
    too), or for SMW '1 Yoshi's Island' ('Miscellaneous' and the like as they are)."""
    name = folder.split(" - ")[0]
    if game == "SMW" and name in SMW_WORLDS:
        return f"{SMW_WORLDS.index(name) + 1} {name}"
    return name


def _natural(text):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", text)]


def stages_in_order(game):
    """stage_files(game) by world, numbered worlds first and in the game's order, then by
    title (1-2 before 1-10): the order the Scenes tab and the studio's Live list show."""
    return sorted(stage_files(game), key=lambda t: (_natural(world(game, t[1])), _natural(t[2])))


def level_name(game, title):
    """A new level's name: the game and its title ('SMB1 1-1', 'SMB3 2-Fortress',
    'SMW Yoshi's Island 4 (1/2)')."""
    title = re.sub(r"\((\d)_(\d)", r"(\1/\2", title)
    return f"{game} {title}"
