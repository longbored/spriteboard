"""What the studio's tabs list from the board's scene: its scenes in order (Live), where each
enemy comes in and each game's 1-up (Sprites)."""

import re

import stages  # (tools/stages.py)

from spriteboard.mario.levels import LevelCatalog
from studio.tabs import areas

GAMES = ("SMB1", "SMB3", "SMW")
ONEUP_PLACES = ("overground", "underground", "underwater")  # where a 1-up's colors differ


# --- the scenes ---------------------------------------------------------------------------


def _tags(lv, stage):
    """What the Live list says of a scene: night, water, ice..."""
    water = (
        "waterfall" if stage.waterfall else "wading" if stage.surface is not None else "underwater"
    )
    ice = stage.ice and (
        "ice" if stage.ice is True else "ice " + " ".join(f"{a}-{b}" for a, b in stage.ice)
    )
    return [
        t
        for t, on in (
            ("night", stage.night),
            (water, stage.underwater),
            (ice, ice),
            ("teal outlines", stage.outlines == "teal"),
            ("indoor", stage.indoor and not stage.underwater and lv.game != "SMW"),
        )
        if on
    ]


def map_order(scene, games, theme):
    """Each game's maps as the Sheets tab lists them (stages.level_tree: {game: tree}), and for
    each of the scene's levels its map's place: [(n, world, sheet)], in scene.levels' order."""
    stage_at, trees = {}, {}
    cat = LevelCatalog()
    level_of = areas.sheet_levels(cat)
    for game in games:
        trees[game] = stages.level_tree(game, level_of, cat)
        # (a map's world: its catalog level's, in the Games tab's order)
        worlds = stages.world_names(game, cat)
        for n, (sheet, _folder, _title) in enumerate(stages.stages_in_order(game, level_of, cat)):
            stage_at[sheet] = (n, worlds.get(level_of.get(sheet), "Other maps"), sheet)
    sheet_of = {
        (lv.get("game", "SMB1"), lv.get("name", "")): lv.get("sheet")
        for lv in theme.get("levels", [])
    }
    places = [
        stage_at.get(sheet_of.get((lv.game, lv.name)), (len(stage_at), "Other maps", None))
        for lv in scene.levels
    ]
    return trees, places


def _natural(text):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", text)]


def scene_list(scene, places):
    """Every scene, as the Live list has them: [(level, piece, label, x, tags)], by game, then
    its map's place (places: map_order's), then level, then x."""
    found = []
    for li, lv in enumerate(scene.levels):
        for pi, stage in enumerate(lv.stages):
            tags = _tags(lv, stage)
            label = f"{lv.name or '?'}, x={stage.x}"
            found.append((li, pi, label + (f" ({', '.join(tags)})" if tags else ""), stage.x, tags))
    order = {g: i for i, g in enumerate(GAMES)}

    def key(item):
        li, pi = item[:2]
        lv = scene.levels[li]
        return (
            order.get(lv.game, len(order)),
            places[li][0],
            _natural(lv.name or ""),
            lv.stages[pi].x,
        )

    return sorted(found, key=key)


# --- the enemies ----------------------------------------------------------------------------


def level_mixes(scene):
    """Each level's enemy mix as the scene uses it (after the stand-ins), and each
    scene's (piece's), with its group and which of it is added (its level's and its own
    "enemies": the rest is the group's pool) or held back; the level's mix is only listed
    where some scene uses it. [{"game", "name", "group", "group_name", "enemies", "adds",
    "held", "scenes": [{"x", "group", "group_name", "enemies", "adds", "held", "own"}]}]
    ("own": the scene's mix isn't its level's)."""
    cat = scene.theme.level_catalog

    def named(game, gid):
        return (cat.group(game, gid) or {}).get("name", gid) if gid else None

    out = []
    for lv in scene.levels:
        scenes = [
            {
                "x": stage.x,
                "group": stage.group,
                "group_name": named(lv.game, stage.group),
                "enemies": stage.enemies,
                "adds": stage.adds,
                "held": stage.held,
                "own": stage.enemies != lv.enemies,
            }
            for stage in lv.stages
        ]
        shared = any(not sc["own"] for sc in scenes)
        out.append(
            {
                "game": lv.game,
                "name": lv.name or "?",
                "group": lv.group,
                "group_name": named(lv.game, lv.group),
                "enemies": lv.enemies if shared else {},
                "adds": lv.adds,
                "held": lv.held,
                "scenes": scenes,
            }
        )
    return out


def enemy_uses(levels):
    """{enemy: [{"where", "levels", "weight", "added"}, ...]} from level_mixes: where each
    comes in, by group ("SMB3 Fortress": the levels whose scenes are in it, "weight" the
    most it has there), and, apart, each level it's added to ("SMB3 3-8", "added": true)."""
    found = {}
    for lv in levels:
        for sc in lv["scenes"]:
            for kind, weight in sc["enemies"].items():
                added = kind in sc["adds"]
                where = lv["name"] if added else f"{lv['game']} {sc['group_name'] or 'no group'}"
                use = found.setdefault(kind, {}).setdefault(
                    (added, where), {"levels": set(), "weight": 0}
                )
                use["levels"].add(lv["name"])
                use["weight"] = max(use["weight"], weight)
    return {
        kind: [
            {"where": where, "levels": len(use["levels"]), "weight": use["weight"], "added": added}
            for (added, where), use in sorted(
                uses.items(), key=lambda it: (it[0][0], it[0][1].lower())
            )
        ]
        for kind, uses in found.items()
    }


# --- the 1-up -------------------------------------------------------------------------------


def oneup_at(scene, game, where):
    """The 1-up a game's levels show in a place ("overground", "underground" or
    "underwater"), as the scene cuts it, or None where it doesn't come in. Under water
    it needs colors of its own for it (Director.oneup_here)."""
    one = scene.theme.oneup_for(game, None if where == "overground" else where)
    if one is None or (
        where != "underground" and where != "overground" and where not in one["looks"]
    ):
        return None
    return one


def oneups(scene):
    """Each game's 1-up by place: the URL of its frame there (None where it doesn't come
    in), the URL of its "1UP" label (None if it has no 1-up), and where they are on
    their sheet (oneup_boxes)."""
    info = {}
    for game in GAMES:
        places = {
            w: (f"api/oneup?game={game}&where={w}" if oneup_at(scene, game, w) else None)
            for w in ONEUP_PLACES
        }
        info[game] = {
            "places": places,
            **oneup_boxes(scene, game, places),
            "label": f"api/oneup?game={game}&part=label" if scene.theme.oneup_for(game) else None,
        }
    return info


def oneup_boxes(scene, game, places):
    """Where a game's 1-up frames (the places it comes in) and its "1UP" are on their
    sheets: {"sheet", "boxes": [{"name", "box": [x, y, w, h]}], "label_sheet"}; a frame
    used in more than one place is one box. {} if it has no 1-up."""
    one = scene.theme.oneup_for(game)
    if one is None:
        return {}
    spec = one["spec"]
    w, h = (spec["size"], spec["size"]) if isinstance(spec["size"], int) else spec["size"]
    boxes = {}
    for where, url in places.items():
        if url:
            xy = tuple(spec.get(where, spec["frame"]) if where != "overground" else spec["frame"])
            boxes.setdefault(xy, []).append(where)
    out = [
        {"name": "1-up, " + " and ".join(names), "box": [*xy, w, h]} for xy, names in boxes.items()
    ]
    label_sheet = spec.get("label_sheet", spec["sheet"])
    label = {"name": "1UP", "box": list(spec["label"])}
    if label_sheet == spec["sheet"]:
        out.append(label)
    return {
        "sheet": spec["sheet"],
        "boxes": out,
        "label_sheet": label_sheet,
        "label_box": label if label_sheet != spec["sheet"] else None,
    }


def oneup_image(scene, game, part, where):
    """A game's 1-up frame in a place, or its "1UP" label, as the scene cuts them (a PIL
    image), or None."""
    if scene is None or game not in GAMES:
        return None
    if part == "label":
        one = scene.theme.oneup_for(game)
        return one["label"].get() if one else None
    one = oneup_at(scene, game, where)
    return one["frames"]["walk"][0].get() if one else None
