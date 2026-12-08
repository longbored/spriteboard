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

# Not stages to pick from: layers drawn over another stage, and Japanese versions (SMW's).
SKIP = ("movable-stage-object", "scrolling-water-overlay", "jpn", "-background")


def stage_files(game):
    """[(sheet ID, world, title)] for every pickable stage of a game that's here."""
    out = []
    for sheet in sheet_ids(f"{game.lower()}/stages/"):
        p = find_sheet(sheet)
        if p is None or any(s in sheet.split("/")[-1] for s in SKIP):
            continue
        title = p.stem.split(" Stages - ", 1)[-1]
        out.append((sheet, p.parent.name, title))
    return sorted(out, key=lambda t: str(find_sheet(t[0])))


def level_name(game, title):
    """A new level's name: the game and its title ('SMB1 1-1', 'SMB3 2-Fortress',
    'SMW Yoshi's Island 4 (1/2)')."""
    title = re.sub(r"\((\d)_(\d)", r"(\1/\2", title)
    return f"{game} {title}"
