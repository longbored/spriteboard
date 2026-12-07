"""The stage maps, every game alike: each game's are in its Stages/ folder, a
folder per world (SMB1's 'World 1', SMB3's 'World 1 - Grass Land', SMW's 'Yoshi's Island'),
each map named '<game prefix> - <world> Stages - <title>.png' ('1-1',
'2-Fortress', 'Yoshi's Island 4 (1_2)'). Shared by scene_picker.py and lunar_magic.py.
"""
import re

# Not stages to pick from: layers drawn over another stage, and Japanese versions (SMW's).
SKIP = ("Movable Stage Object", "Scrolling Water Overlay", "JPN", " - Background.png")


def stage_files(sprites, game):
    """[(sheet path relative to sprites/, world, title)] for every pickable stage of a game."""
    out = []
    for p in sorted((sprites / game / "Stages").rglob("*.png")):
        if any(s in p.name for s in SKIP):
            continue
        title = p.stem.split(" Stages - ", 1)[-1]
        out.append((p.relative_to(sprites).as_posix(), p.parent.name, title))
    return out


def level_name(game, title):
    """A new level's name: SMB1's are just its title ('1-1'); others' say the game
    ('SMB3 2-Fortress', 'SMW Yoshi's Island 4 (1/2)')."""
    title = re.sub(r"\((\d)_(\d)", r"(\1/\2", title)
    return title if game == "SMB1" else f"{game} {title}"
