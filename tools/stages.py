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


def level_tree(game, level_of, cat=None):
    """The game's maps the way the Sheets tab lists them, for the Scenes tab and the Live list:
    {"levels": [{"id", "name", "world", "images": [{"sheet", "label", "title"}]}], "other": [image]}.
    Every catalog level in the catalog's order (an empty "images" if none of its maps is here),
    each image labeled by its "name" in games.json / games.example.json's "sheets" ('(2/3)',
    'Sub area'; its title less the level's name if it has none yet), and
    "other" for the maps that belong to no level of the game. Moving parts aren't maps (stage_files
    leaves them out). level_of: {sheet: catalog level ID} (level_editor.sheet_levels)."""
    from spriteboard.mario.levels import LevelCatalog
    cat = cat or LevelCatalog()
    by, other = {}, []
    for sheet, folder, title in stages_in_order(game):
        name = level_name(game, title)[len(game) + 1:]
        lid = level_of.get(sheet)
        own = (cat.sheets.get(sheet) or {}).get("name")
        image = {"sheet": sheet, "label": name, "named": bool(own), "title": f"{folder} - {title}"}
        if own:
            image["label"] = own
        if lid in cat.levels and cat.levels[lid][0] == game:
            by.setdefault(lid, []).append(image)
        else:
            other.append(image)
            image.pop("named")
    levels = []
    for w in cat.games.get(game, {}).get("worlds", []):
        for lv in w["levels"]:
            images = by.get(lv["id"], [])
            for im in images:
                if im.pop("named"):
                    continue
                rest = im["label"][len(lv["name"]):].strip() if im["label"].startswith(lv["name"]) else ""
                im["label"] = rest or im["label"]
            levels.append({"id": lv["id"], "name": lv["name"], "world": w["name"], "images": images})
    return {"levels": levels, "other": other}
