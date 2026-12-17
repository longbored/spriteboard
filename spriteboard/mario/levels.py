"""The level catalog: every level of each game, and groups of look-alike levels that
share a pool of enemies.

games.example.json (this repo's) lists each game's groups and its levels by world;
games.json (yours, not committed) is read over it, the way sheets.json is read over
sheets.example.json: its groups and levels are added, or replace the example's of the
same name (a group's keys one by one, a level by its "id"), unless a game of yours says
"arranged": true, which makes its worlds all of them (the Games tab writes that when you
reorder or remove levels). The file's own _comment says the shape.

Each game has its "name", its "images" folder (in sprites_dir) and its "page" on The Spriters
Resource, and "sheets": {sheet ID: {"level": the level the whole image is, "name": its short label
within its level ("(1/3)", "Sub area"; for the studio's lists) or, for any other sheet, its display name
("Mario & Luigi"), "role": "moving" for
an image that is a moving part of its level (a platform, wall or layer that moves: not a map;
the board draws no animation for it, but a scene can have it placed in its built image, see
"motion" below), "size": [w, h], for an SMW map "background", "sky" and
"bg_shift" (the map's own, behind its see-through stage), "bg_repeat" (true: repeat the
background down even where the map is taller than it, which it otherwise doesn't), "areas": [...]}}, the places drawn
on a map image in the studio's Sheets tab. An area is {"rect": [x, y, w, h],
"level": a catalog level, "part": "bonus room", "group": ..., and any of "underwater",
"slippery", "night", "indoor" (true or false), and for SMW "background", "sky",
"bg_shift", and "bg_repeat" for an area with a "background" of its own}. A scene is in the area that holds the center of its 64x32 window (the
smallest one, where they overlap). Yours replace the example's areas for a sheet. If the
image's size isn't the one recorded, its areas are skipped (they'd be in the wrong places).

A moving part's "motion" says how it moves over its map, MOTION_KEYS: "of" (the map's sheet ID;
the part's image is that map's size, drawn in the map's own coordinates at rest), "kind" ("slide": a
layer-2 stage part that shifts as a whole; "tide": the rising and falling water; "still": never moves),
"layer" ("behind": drawn behind the stage's own pixels and over the background; "front": over everything),
"axis" ("x" or "y", not for a still), "range" [min, max] (the offset in map pixels, positive
= right / down), "start" (where the game has it when the level loads: a scene's default), "path"
(optional: [[camera x, offset], ...], the game's offset by the camera's left edge; a scene at x is
about camera x - 96), "drift" (optional, a front part: px a game frame its texture slides across relative to
the stage, -1 is left, as SMW's water ripples; the board draws such a part itself, over everything, and the
build doesn't bake it into the scene's tiles) and "about" (a plain sentence). A scene says "moving" in its own
settings: a number (its offset), false (the part left out), or nothing (the part's "start"). For any part but
a drifting one it changes nothing but the built image (tools/build_scenes.py draws the part into it), the board
doesn't read it. A scene on a "tide" part can also say "tide": [upper, lower], offsets in its range (upper <
lower: the high and low tide), and its water then rises and falls between them on the board (tide_limits()).

A scene gets each of its facts (facts()) from the first of these that sets it: the
scene's own settings (the 5th item of a piece in mario.json), its area, its image's entry
under "sheets" (an SMW map's background, sky and nudge), its level entry in mario.json (kept
for older files: SMW's no longer have them), then the catalog (the area's or the entry's
level, and its group); an SMW scene with no sky at all gets SMW_SKY, and S00 behind it. Its
pool is its group's "enemies"; the scene adds its level's and its own "enemies" to that
and takes off their "no_enemies" (MarioScene).
"""

import itertools
import json
import logging
from pathlib import Path

from ..sheets import find_sheet

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "games.example.json"
LOCAL = ROOT / "games.json"

# what a game says about itself, besides its groups, worlds and sheets
DETAILS = ("name", "images", "page")

# what an area can say about its place, besides its group
FACTS = ("underwater", "slippery", "night", "indoor", "background", "sky", "bg_shift", "bg_repeat")

# what a moving part's "motion" says (see above), in the order they're written
MOTION_KEYS = ("of", "kind", "layer", "axis", "range", "start", "path", "drift", "about")

# what an SMW map image says of itself (its "sheets" entry), the part of FACTS that's the map's
MAP_FACTS = ("background", "sky", "bg_shift", "bg_repeat")
# the sky of an SMW map that says none (SMW's blue), and its background S00
SMW_SKY = [0, 96, 184]


def _merge(example, local):
    """The two files' "games" as one: {game: {"name", "images", "page", "groups": {id: group},
    "worlds": [world], "sheets"}}. A game's name, images and page: yours if you have them. Yours over the example's: a group's keys one by one (a null group takes it out), a
    level by its "id" (where it sits in the example unless your file puts it in another world;
    a world of your file is added if it's new)."""
    games = {}
    for source, data in (("repo", example), ("mine", local)):
        for game, spec in data.get("games", {}).items():
            have = games.setdefault(game, {"groups": {}, "worlds": [], "sheets": {}})
            have.update({k: spec[k] for k in DETAILS if spec.get(k)})
            # (a sheet's keys one by one: yours replace the example's areas)
            for sid, sheet in spec.get("sheets", {}).items():
                old = have["sheets"].get(sid, {})
                # (from: whose areas)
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
            # (your worlds are all of them: the example's aren't used)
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
                    if home is mine or source == "repo":  # (changed where it is)
                        home["levels"][home["levels"].index(old)] = {**old, **level}
                    else:  # (yours puts it in another world)
                        home["levels"].remove(old)
                        mine["levels"].append({**old, **level})
    return games


def moving_offset(part, opts):
    """Where a scene (opts: its own settings) has its map's moving part (moving_part()): a number
    (px along the part's axis; 0 for a part that is still), or None if the scene leaves it out.
    Its "moving": a number, false, or {part sheet: number}; else the part's "start"."""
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
    """Whether a moving part (moving_part()) is drawn by the board itself, in front of everything:
    one with a front layer and a "drift" (SMW's water overlays)."""
    return part.get("layer") == "front" and bool(part.get("drift"))


def tide_limits(part, opts):
    """A scene's tide on a "tide" part: [upper, lower] (its "tide", the offsets of its high and low tide, upper
    < lower, inside the part's range), or None: the scene's water stays where "moving" has it."""
    have = (opts or {}).get("tide")
    if part.get("kind") != "tide" or not isinstance(have, (list, tuple)) or len(have) != 2:
        return None
    lo, hi = part.get("range", [-(10**6), 10**6])
    up, low = (max(min(lo, hi), min(max(lo, hi), round(v))) for v in sorted(have))
    return [up, low] if up < low else None


def path_offset(path, cam_x):
    """A moving part's offset at the camera's left edge cam_x, from its "path"
    ([[camera x, offset], ...]): straight lines between the points, the end ones held."""
    pts = sorted(path)
    if cam_x <= pts[0][0]:
        return pts[0][1]
    for (x0, v0), (x1, v1) in itertools.pairwise(pts):
        if cam_x <= x1:
            return round(v0 + (v1 - v0) * (cam_x - x0) / (x1 - x0))
    return pts[-1][1]


def image_size(sheet):
    """(w, h) of a sheet's file (read from its header), or None if it isn't here."""
    from PIL import Image

    found = find_sheet(sheet)
    if found is None:
        return None
    with Image.open(found) as im:
        return im.size


class LevelCatalog:
    """The merged catalog: games[game]["groups"] ({id: {"name", "about", "indoor", "enemies"}}),
    games[game]["worlds"] ([{"name", "levels": [{"id", "name", "group"}]}]) and
    games[game]["sheets"] ({sheet: {"level", "role", "size", "background", "sky", "bg_shift", "motion", "areas",
    "from": "repo" or "mine"}}); sheets
    is all the games' together, by sheet ID."""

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
        self.size_of, self._fits = size_of, {}

    def areas(self, sheet):
        """A sheet's areas, [] if it has none or its image isn't the size they were drawn on."""
        have = self.sheets.get(sheet)
        if not have or not have.get("areas"):
            return []
        if sheet not in self._fits:
            size, now = have.get("size"), self.size_of(sheet)
            # (no file here: can't tell)
            self._fits[sheet] = now is None or size is None or tuple(size) == tuple(now)
            if not self._fits[sheet]:
                log.warning(
                    "%s: its image is %dx%d, not the %dx%d its areas were drawn on: they're skipped",
                    sheet,
                    *now,
                    *size,
                )
        return have["areas"] if self._fits[sheet] else []

    def area_at(self, sheet, x, top):
        """The area holding the center of the scene at x, top (the smallest, where they
        overlap), or None."""
        cx, cy = x + 32, top + 16
        around = [
            a
            for a in self.areas(sheet)
            if a["rect"][0] <= cx < a["rect"][0] + a["rect"][2]
            and a["rect"][1] <= cy < a["rect"][1] + a["rect"][3]
        ]
        return min(around, key=lambda a: a["rect"][2] * a["rect"][3], default=None)

    def facts(self, level, x, top, opts=None):
        """What a scene (at x, top in a level of mario.json; opts: its own settings) is like:
        {"area", "group", and each of FACTS}: from its opts, else its area, else its level
        entry (not "indoor": the entry's is the look of its indoor colors), else None;
        the group goes on to the catalog levels (group_id)."""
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
        if level.get("game") == "SMW" and out["sky"] is None:
            out["sky"] = list(SMW_SKY)
        return out

    def map_facts(self, sheet):
        """What an image says of itself, {"background", "sky", "bg_shift"} (only those it has)."""
        have = self.sheets.get(sheet) or {}
        return {k: have[k] for k in MAP_FACTS if have.get(k) is not None}

    def moving_part(self, sheet):
        """The moving part of a map image, {"sheet": the part's sheet ID, **its motion}, or None.
        (A map has at most one; the first, by ID, if two say they are its.)"""
        for sid in sorted(self.sheets):
            have = self.sheets[sid]
            if have.get("role") == "moving" and (have.get("motion") or {}).get("of") == sheet:
                return {"sheet": sid, **have["motion"]}
        return None

    def role(self, sheet):
        """What an image is: "moving" for a moving part of a level, else None (a map)."""
        return (self.sheets.get(sheet) or {}).get("role")

    def group_id(self, level, opts=None, area=None):
        """The group of a scene (opts: its own settings; area: the one it's in) of a level of
        mario.json: the scene's "group", else its area's (or its area's level's), else the
        level's, else its catalog level's; None if none names one."""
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
        """The catalog level an entry of mario.json is: its own "level", else the one the
        catalog says its whole image is (a sheet's "level"), else None."""
        return level.get("level") or (self.sheets.get(level.get("sheet")) or {}).get("level")

    def group(self, game, gid):
        """A group of a game ({"name", "enemies"...}), or None."""
        found = self.games.get(game, {}).get("groups", {}).get(gid)
        if gid and found is None:
            log.warning("no %s group %r in the level catalog", game, gid)
        return found

    def pool(self, game, gid):
        """The group's enemies, {kind: weight} (empty for none)."""
        return dict((self.group(game, gid) or {}).get("enemies", {}))
