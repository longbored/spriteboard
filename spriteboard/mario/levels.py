"""The level catalog: levels, groups of look-alike levels, and what's where on each map.
docs/DATA.md has the format. games.json (yours) is read over games.example.json (the repo's).
"""

import itertools
import json
import logging
from pathlib import Path

from ..sheets import find_sheet, open_sheet

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "games.example.json"
LOCAL = ROOT / "games.json"
# every door, pipe, net and line on the maps: tools/find_marks.py writes it
KNOWN_MARKS = ROOT / "spriteboard" / "sprites" / "marks.json"

DETAILS = ("name", "images", "page")

FACTS = ("underwater", "slippery", "night", "indoor", "background", "sky", "bg_shift", "bg_repeat")

MOTION_KEYS = ("of", "kind", "layer", "axis", "range", "start", "path", "drift", "about")

# the part of FACTS that's the map image's own (its "sheets" entry)
MAP_FACTS = ("background", "sky", "bg_shift", "bg_repeat")
# The Spriters Resource's gray round the rooms of an SMB3 map: there's no map there
FILLER = (52, 52, 52)

# each game's usual blue, for a map that says no sky
SMW_SKY = [0, 96, 184]
SKIES = {"SMB1": [92, 148, 252], "SMB3": [181, 235, 242], "SMW": SMW_SKY}


def known_marks():
    """{map: {"exits", "nets", "net_doors", "lines": [...]}}, as docs/DATA.md has them; a map
    has the ones it has any of."""
    if not KNOWN_MARKS.exists():
        return {}
    data = json.loads(KNOWN_MARKS.read_text())
    return {sheet: found for sheet, found in data.items() if sheet != "_comment"}


def _merge(example, local):
    """The two files' "games" as one: {game: {"name", "images", "page", "groups": {id: group},
    "worlds": [world], "sheets"}}. Yours over the example's: a game's name, images and page; a
    group's keys one by one (a null group takes it out); a level by its "id" (where it sits in
    the example unless your file puts it in another world)."""
    games = {}
    for source, data in (("repo", example), ("mine", local)):
        for game, spec in data.get("games", {}).items():
            have = games.setdefault(game, {"groups": {}, "worlds": [], "sheets": {}})
            have.update({k: spec[k] for k in (*DETAILS, "maps_page") if spec.get(k)})
            # a sheet's keys one by one: yours replace the example's areas
            for sid, sheet in spec.get("sheets", {}).items():
                old = have["sheets"].get(sid, {})
                # "from": whose areas
                have["sheets"][sid] = {
                    **old,
                    **sheet,
                    "from": source if "areas" in sheet or not old else old["from"],
                }
            for gid, group in spec.get("groups", {}).items():
                if group is None:
                    have["groups"].pop(gid, None)
                else:
                    have["groups"][gid] = {**have["groups"].get(gid, {}), **group}
            # your worlds are all of them: the example's aren't used
            if source == "mine" and spec.get("arranged"):
                have["worlds"] = []
            for world in spec.get("worlds", []):
                mine = next((w for w in have["worlds"] if w["name"] == world["name"]), None)
                if mine is None:
                    mine = {"name": world["name"], "levels": []}
                    have["worlds"].append(mine)
                for level in world.get("levels", []):
                    home = next(
                        (
                            w
                            for w in have["worlds"]
                            if any(x["id"] == level["id"] for x in w["levels"])
                        ),
                        None,
                    )
                    if home is None:
                        mine["levels"].append(dict(level))
                        continue
                    old = next(x for x in home["levels"] if x["id"] == level["id"])
                    if home is mine or source == "repo":  # changed where it is
                        home["levels"][home["levels"].index(old)] = {**old, **level}
                    else:  # yours puts it in another world
                        home["levels"].remove(old)
                        mine["levels"].append({**old, **level})
    return games


def moving_offset(part, opts):
    """Where a scene (opts: its own settings) has its map's moving part: px along the part's
    axis (0 for a part that is still), or None if the scene leaves it out. Its "moving": a
    number, false, or {part sheet: number}; else the part's "start"."""
    have = (opts or {}).get("moving")
    if isinstance(have, dict):
        have = have.get(part["sheet"])
    if have is False:
        return None
    if part.get("kind") == "still":
        return 0
    if isinstance(have, (int, float)) and not isinstance(have, bool):
        lo, hi = part.get("range", [-(10**6), 10**6])
        return max(min(lo, hi), min(max(lo, hi), round(have)))
    return part.get("start", 0)


def is_water(part):
    """Whether the board draws a moving part itself, in front: a front layer with a "drift"
    (SMW's water overlays)."""
    return part.get("layer") == "front" and bool(part.get("drift"))


def tide_limits(part, opts):
    """A scene's tide on a "tide" part: [upper, lower], the offsets of its high and low tide
    (upper < lower, inside the part's range), or None: the water stays where "moving" has it."""
    have = (opts or {}).get("tide")
    if part.get("kind") != "tide" or not isinstance(have, (list, tuple)) or len(have) != 2:
        return None
    lo, hi = part.get("range", [-(10**6), 10**6])
    up, low = (max(min(lo, hi), min(max(lo, hi), round(v))) for v in sorted(have))
    return [up, low] if up < low else None


def path_offset(path, cam_x):
    """A moving part's offset at camera x, from its "path" [[camera x, offset], ...]: straight
    lines between the points, the end ones held."""
    pts = sorted(path)
    if cam_x <= pts[0][0]:
        return pts[0][1]
    for (x0, v0), (x1, v1) in itertools.pairwise(pts):
        if cam_x <= x1:
            return round(v0 + (v1 - v0) * (cam_x - x0) / (x1 - x0))
    return pts[-1][1]


def image_size(sheet):
    """(w, h) of a sheet's file, or None if it isn't here."""
    from PIL import Image

    found = find_sheet(sheet)
    if found is None:
        return None
    with Image.open(found) as im:
        return im.size


def image_colors(sheet):
    """Every (r, g, b) in a sheet that's here."""
    with open_sheet(sheet) as im:
        return {color for _, color in im.convert("RGB").getcolors(im.width * im.height)}


def rows_above(img, x, top, most):
    """How many of the `most` rows over (x, top) on an SMB3 map (RGB) are the same room: up to the
    first of FILLER."""
    right = min(x + 63, img.width - 1)
    for n in range(most):
        if img.getpixel((x, top - 1 - n)) == FILLER == img.getpixel((right, top - 1 - n)):
            return n
    return most


class LevelCatalog:
    """The merged catalog: games[game]["groups"] ({id: {"name", "about", "indoor", "enemies"}}),
    games[game]["worlds"] ([{"name", "levels": [{"id", "name", "group"}]}]) and
    games[game]["sheets"] ({sheet: {"level", "role", "size", "background", "sky", "bg_shift",
    "motion", "areas", "from": "repo" or "mine"}}); self.sheets is all the games' together."""

    def __init__(self, example=EXAMPLE, local=LOCAL, size_of=image_size):
        files = [
            json.loads(Path(f).read_text()) if Path(f).exists() else {} for f in (example, local)
        ]
        self.games = _merge(*files)
        self.levels = {}  # id: (game, level)
        self.sheets = {}
        for game, spec in self.games.items():
            self.sheets.update(spec["sheets"])
            for world in spec["worlds"]:
                for level in world["levels"]:
                    self.levels[level["id"]] = (game, level)
        self.size_of, self._redrawn = size_of, {}

    def areas(self, sheet):
        return (self.sheets.get(sheet) or {}).get("areas") or []

    def redrawn(self, level):
        """Whether the map here isn't the one its scenes were picked on: The Spriters Resource
        has some in other sizes and colors. Nothing's cut or built from it."""
        sheet = level["sheet"]
        if sheet not in self._redrawn:
            size, now = (self.sheets.get(sheet) or {}).get("size"), self.size_of(sheet)
            other_size = bool(size and now) and tuple(size) != tuple(now)
            # (an SMB1 map's rooms don't all show the map's sky; an SMW map has none)
            smb3 = level.get("game") == "SMB3" and now
            sky = self.map_facts(sheet).get("sky") if smb3 else None
            self._redrawn[sheet] = other_size or (sky and tuple(sky) not in image_colors(sheet))
            if self._redrawn[sheet]:
                log.warning("%s: another drawing of this map than its scenes are from", sheet)
        return bool(self._redrawn[sheet])

    def area_at(self, sheet, x, top):
        """The area holding the scene's center (the smallest, where they overlap), or None."""
        cx, cy = x + 32, top + 16
        around = [
            a
            for a in self.areas(sheet)
            if a["rect"][0] <= cx < a["rect"][0] + a["rect"][2]
            and a["rect"][1] <= cy < a["rect"][1] + a["rect"][3]
        ]
        return min(around, key=lambda a: a["rect"][2] * a["rect"][3], default=None)

    def facts(self, level, x, top, opts=None):
        """What a scene (opts: its own settings) is like: {"area", "group", and each of FACTS}
        from its opts, else its area, else its level entry (not "indoor": the entry's is the
        look of its indoor colors), else None."""
        opts = opts or {}
        area = self.area_at(level.get("sheet"), x, top)
        out = {"area": area, "group": self.group_id(level, opts, area)}
        mine = self.map_facts(level.get("sheet"))
        for key in FACTS:
            for source in (opts, area or {}, mine, {} if key == "indoor" else level):
                if key in source:
                    out[key] = source[key]
                    break
            else:
                out[key] = None
        if out["sky"] is None:
            out["sky"] = list(SKIES[level.get("game", "SMB1")])
        return out

    def map_facts(self, sheet):
        """The MAP_FACTS the image has."""
        have = self.sheets.get(sheet) or {}
        return {k: have[k] for k in MAP_FACTS if have.get(k) is not None}

    def in_front(self, sheet):
        """[[x, y, w, h], ...]: what on the map is drawn in front of everyone."""
        return (self.sheets.get(sheet) or {}).get("in_front") or []

    def moving_part(self, sheet):
        """{"sheet": the part's sheet ID, **its motion}, or None. A map has at most one: the
        first, by ID, if two say they are its."""
        for sid in sorted(self.sheets):
            have = self.sheets[sid]
            if have.get("role") == "moving" and (have.get("motion") or {}).get("of") == sheet:
                return {"sheet": sid, **have["motion"]}
        return None

    def role(self, sheet):
        """What an image is: "moving" for a moving part of a level, else None (a map)."""
        return (self.sheets.get(sheet) or {}).get("role")

    def group_id(self, level, opts=None, area=None):
        """The scene's "group", else its area's (or its area's level's), else the level's, else
        its catalog level's; None if none names one."""
        found = (opts or {}).get("group") or (area or {}).get("group")
        if not found and area and area.get("level"):
            found = self.levels.get(area["level"], (None, {}))[1].get("group")
        found = found or level.get("group")
        if found:
            return found
        lid = self.level_id(level)
        if lid and lid not in self.levels:
            log.warning("%s: no level %r in the level catalog", level.get("name"), lid)
        _, entry = self.levels.get(lid, (None, {}))
        return entry.get("group")

    def level_id(self, level):
        """Its own "level", else the one the catalog says its whole image is, else None."""
        return level.get("level") or (self.sheets.get(level.get("sheet")) or {}).get("level")

    def group(self, game, gid):
        found = self.games.get(game, {}).get("groups", {}).get(gid)
        if gid and found is None:
            log.warning("no %s group %r in the level catalog", game, gid)
        return found

    def pool(self, game, gid):
        return dict((self.group(game, gid) or {}).get("enemies", {}))
