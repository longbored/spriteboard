"""The stage maps, every game alike: the sheets whose IDs are "<game>/stages/...". Where a
file is says its world and title: a folder per world (SMB1's 'World 1', SMB3's 'World 1 - Grass
Land', SMW's 'Yoshi's Island'), each map named '<game prefix> - <world> Stages - <title>.png'
('1-1', '2-Fortress', 'Yoshi's Island 4 (1_2)'), or for SMB3 '<world> - <title>.png' ('World 1 -
Grass Land - 1-01'). Shared by the Scenes tab and lunar_magic.py.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spriteboard.sheets import find_sheet, sheet_ids, sheet_map

# Not stages to pick from: moving parts of a level ("role": "moving" in games.example.json;
# these names catch one not marked yet).
SKIP = ("movable-stage-object", "scrolling-water-overlay", "-background")


def moving_parts():
    """The sheet IDs the level catalog says are moving parts of a level, not maps."""
    from spriteboard.mario.levels import LevelCatalog

    return {sid for sid, have in LevelCatalog().sheets.items() if have.get("role") == "moving"}


def title_of(stem):
    """'1-1' from 'World 1 - Grass Land - 1-01', or what's after ' Stages - '."""
    stem = re.sub(r"^World \d - .* Land - (\d-)0?", r"\1", stem)
    return stem.split(" Stages - ", 1)[-1]


def stage_files(game):
    out, moving = [], moving_parts()
    for sheet in sheet_ids(f"{game.lower()}/stages/"):
        p = find_sheet(sheet)
        if p is None or sheet in moving or any(s in sheet.split("/")[-1] for s in SKIP):
            continue
        named = Path(sheet_map()[sheet])  # the file may be in any folder, by a newer name
        out.append((sheet, named.parent.name, title_of(named.stem)))
    return sorted(out, key=lambda t: str(sheet_map()[t[0]]))


def _natural(text):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", text)]


def world_names(game, cat=None):
    """{catalog level ID: its world's name} for a game, as the Games tab has them (and in its order:
    the dict is in world order, levels in each world's order)."""
    from spriteboard.mario.levels import LevelCatalog

    cat = cat or LevelCatalog()
    return {
        lv["id"]: w["name"] for w in cat.games.get(game, {}).get("worlds", []) for lv in w["levels"]
    }


def stages_in_order(game, level_of=None, cat=None):
    """stage_files(game) in the catalog's order, maps in no catalog level after (1-2 before
    1-10)."""
    from spriteboard.mario.levels import LevelCatalog

    cat = cat or LevelCatalog()
    place = {lid: n for n, lid in enumerate(world_names(game, cat))}
    level_of = level_of or {}

    def key(t):
        n = place.get(level_of.get(t[0]))
        return (
            (0, n, [], _natural(t[2])) if n is not None else (1, 0, _natural(t[1]), _natural(t[2]))
        )

    return sorted(stage_files(game), key=key)


def level_name(game, title):
    title = re.sub(r"\((\d)_(\d)", r"(\1/\2", title)
    return f"{game} {title}"


def level_tree(game, level_of, cat=None):
    """The game's maps the way the Sheets tab lists them, for the Scenes tab and the Live list:
    {"levels": [{"id", "name", "world", "images": [{"sheet", "label", "title"}]}], "other":
    [image]}."""
    from spriteboard.mario.levels import LevelCatalog

    cat = cat or LevelCatalog()
    by, other = {}, []
    for sheet, folder, title in stages_in_order(game, level_of, cat):
        name = level_name(game, title)[len(game) + 1 :]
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
                rest = (
                    im["label"][len(lv["name"]) :].strip()
                    if im["label"].startswith(lv["name"])
                    else ""
                )
                im["label"] = rest or im["label"]
            levels.append(
                {"id": lv["id"], "name": lv["name"], "world": w["name"], "images": images}
            )
    return {"levels": levels, "other": other}
