"""The Mario theme's scene: the levels and their scenes, sending enemies in, the
minute sync, and moving on from scene to scene."""

import contextlib
import json
import logging
import math
import random
from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageChops

from .. import font
from ..catalog import VARIANTS, Catalog, game_of
from ..scene import GROUND_Y, H, Scene, W, clamp
from ..sheets import SPRITES_DIR, MissingSheet, _cut, load_cast, load_theme
from ..sprites import Sprite
from . import floating, tide
from .common import (
    FPS,
    HERO_W,
    PANEL_FRAME,
    SLOWDOWN,
    STAND_MAX,
    STAND_MIN,
    art_height,
    edge_gap,
    frames,
    minute_of,
)
from .enemies import SKIP, enemy_class, make_enemy
from .games import local_overrides, repo_overrides, tuning, use_overrides
from .hero import FEET, Hero
from .levels import LevelCatalog

log = logging.getLogger(__name__)

CLOCK_RISE = 12.0  # px/s as the clock floats up out of a stomped enemy
CLOCK_RISE_FAST = 45.0  # ...out of a fish under the hero's feet, so it doesn't sit on him
WATER = (32, 56, 236)  # underwater background on the maps
# s to black, and back, leaving by a door or pipe (SMW: 15 steps, one every 2 frames)
FADE_TIME = 0.5
# a background layer's drift, slowed like everything else (SMW's 15 px/s fish: 3.5; its water's 60
# px/s: 14)
DRIFT_SCALE = SLOWDOWN
# The clock only turns over to a new minute when the hero lands on something
# right as the minute changes. Before each minute no new enemies come for a
# while, then one is sent in so the hero, waiting for it, lands on it on time.
SYNC_QUIET = 15  # s before the minute: no more ordinary enemies
SYNC_HOLD = 7  # s before: the hero stops wandering and waits
SYNC_LATE = 6  # s after the minute: show it anyway if nothing was stomped
RIDE_OFF = 1 / 3  # of a scene's time before he may ride a Para-Beetle off it, to the next
SYNC_MARGIN = 0.1  # aim this far after the change, so it never lands early
CATCH = 10  # px apart when the hero has it
LABEL_RISE = 12.0  # px/s for the "1UP" that floats up from it
BUBBLE_RISE = 14.0  # px/s for an air bubble rising underwater
# SMB3's falling water (a waterfall, 4-1): one 8x8 tile, its waves (two colors) rolling
# down 2 px a step, 4 steps, a step every 8 frames (the level's background tiles swap
# banks: PRG030 PT2_Anim, $60 $62 $64 $66). The tile as the bank-$60 step has it, rows
# top to bottom; a map's cut has it at one of its steps (or any roll of it).
SMB3_FALLING_WATER = (
    "33332233",
    "23322223",
    "22223322",
    "32233332",
    "33333333",
    "33333333",
    "33333333",
    "33333333",
)
SMB3_WATER_STEPS = 4
# SMB3's floating water (3-8, floating.py): WATER_ROWS rows from the surface down, a row of
# the game's wave blocks (see-through over the wave) over its plain water, opaque (the theme's
# "floating_water"); with no tiles here, flat blue under a green line
WATER_ROWS = 3 * H
WATER_BLUE, WATER_GREEN = (66, 64, 255), (92, 228, 48)

THEME_FILE = SPRITES_DIR / "mario.json"
SCENES_FILE = SPRITES_DIR / "scenes.json"
# what of an enemy's theme entry isn't for the enemy itself (the rest is: its settings, settings.py)
NOT_SPEC = (
    "frames",
    "sheet",
    "size",
    "transparent",
    "faces",
    "family",
    "behavior",
    "underground",
    "castle",
    "_comment",
    "_why",
)  # the scenes as tiles (tools/build_scenes.py)
TILE_CLEAR = (148, 148, 255)  # see-through pixels on the tileset
# SMB3's dark areas (8-1, 7-5, the undergrounds, the pyramid's inside, the hand traps...)
# load a sprite palette with dark teal ($0C) where the usual one has black ($0F), so the
# enemies' outlines don't vanish into the black: a scene with "outlines": "teal" draws its
# SMB3 enemies so (the sheet's own teal rows are exactly that swap)
OUTLINE_BLACK, OUTLINE_TEAL = (0, 0, 0), (0, 64, 77)


class NotEnough(Exception):
    """The sheets here don't make up a scene: it takes a level, a hero and an enemy."""


def recolored(frames, old, new):
    """These frames ({name: Sprite or [Sprite, ...]}) with color old swapped for new."""

    def one(s):
        img = s.image.copy()
        img.putdata([new + p[3:] if p[:3] == old and p[3] else p for p in img.getdata()])
        return Sprite.from_image(img)

    return {k: [one(s) for s in v] if isinstance(v, list) else one(v) for k, v in frames.items()}


class MarioScene(Scene):
    def __init__(
        self, cast, theme_file=THEME_FILE, playlist_file=None, games=None, level_files=None, **kw
    ):
        """playlist_file: where to keep the shuffled run through the scenes, so a
        restart carries on with it instead of starting a fresh shuffle.
        games: only these games' levels (["SMW"]); all of them if None.
        level_files: (the example's, yours) of the level catalog; games.example.json
        and games.json if None."""
        super().__init__(**kw)
        self.base_clock_size = self.clock_size
        theme = load_theme(theme_file)  # (with your sprites.json over it)
        # each game's tuning: yours, the repo's, the code's
        use_overrides(repo_overrides(theme), local_overrides())
        if games:
            theme["levels"] = [
                lv for lv in theme["levels"] if lv.get("game", "SMB1") in games
            ] or theme["levels"]
        # every sprite by name, and the sheets, opened once
        catalog = Catalog(theme_file.parent)
        # the groups of look-alike levels
        self.level_catalog = LevelCatalog(*level_files) if level_files else LevelCatalog()
        sheet = catalog.sheet
        source = catalog.source  # an entry's sheet, recolored if it says

        # Every sheet is optional: whatever's missing (an enemy, a scene's tiles, the
        # 1-up...) is left out, and what's here still makes a scene, as long as there's
        # a level, a hero and an enemy (NotEnough otherwise).
        self.missing = {"enemies": [], "scenes": [], "extras": []}

        def optional(what, make, default=None):
            """make(), or default if a sheet it needs isn't here."""
            try:
                return make()
            except MissingSheet:
                self.missing["extras"].append(what)
                return default

        smoke = []  # SMW's puff of smoke, for a spin-jumped Galoomba
        if "smoke" in theme:
            spec = theme["smoke"]
            smoke = optional(
                "smoke",
                lambda: [
                    _cut(source(spec), o, spec["size"], spec.get("transparent"))
                    for o in spec["frames"]
                ],
                [],
            )
        self.catalog, self.smoke = catalog, smoke
        self.enemy_kinds = {}
        for kind in catalog.names(kind="enemy"):
            if not catalog.available(kind):
                self.missing["enemies"].append(kind)
                continue
            self.enemy_kinds[kind] = self._load_enemy(kind)

        # (the drifting fish layers, SMW's water overlays: by scene)
        built, self.drifts, self.waters = {}, {}, {}
        # (level, x, top): [(x0, x1, y), ...] (SMB3's donut lifts)
        donuts = {}
        donut_tiles = {
            tuple(c)
            for spec in theme.get("games", {}).values()
            for c in spec.get("donut_tiles", [])
        }
        # game: (frames, seconds a step) of a floating level's water
        self.water_bands = {}
        for game_name, spec in theme.get("games", {}).items():
            if "floating_water" in spec:
                self.water_bands[game_name] = optional(
                    "floating water",
                    lambda s=spec["floating_water"]: _water_band(s, source(s)),
                    _water_band(None, None),
                )
        scenes_file = theme_file.parent / SCENES_FILE.name
        if scenes_file.exists():  # scenes built from the tileset
            data = json.loads(scenes_file.read_text())
            for sc in data["scenes"]:
                # (one that can't be is cut from its level map instead, if that's here)
                with contextlib.suppress(MissingSheet):
                    self._build_scene(sc, data, sheet, built, donuts, donut_tiles)

        def on_foot(kinds):
            return [
                k
                for k in kinds
                if enemy_class(self.enemy_kinds[k][3], self.enemy_kinds[k][0]).ON_FOOT
            ]

        def mix(wanted, game):
            """This enemy mix less what isn't here. If none of it is: whoever's on foot
            from the same game, else from any game, else whatever's here, evenly."""
            here = {k: w for k, w in wanted.items() if k in self.enemy_kinds}
            if here or not self.enemy_kinds:
                return here
            same = [k for k in self.enemy_kinds if catalog[k].game == game]
            stand_in = on_foot(same) or on_foot(self.enemy_kinds) or same or list(self.enemy_kinds)
            return dict.fromkeys(stand_in, 1)

        def swims(kind):
            """Whether it swims (a flag of its class or its entry): only a seabed has it, and nothing else does."""
            cls = enemy_class(self.enemy_kinds[kind][3], self.enemy_kinds[kind][0])
            return bool(
                cls.setting_in(self.enemy_kinds[kind][0], tuning(catalog[kind].game), "swims")
            )

        def too_spiky(kind, game):
            """Whether he can't get past it wading: it can't be stomped, his game has no spin jump
            (SMB3), and a hop out of the water and back is too slow to carry him clean over it."""
            return (
                bool(self.enemy_kinds[kind][0]["_spec"].get("spiky"))
                and "spin" not in tuning(game).MOVES
            )

        def who_comes(level, opts, game, group, sea, wading=False):
            """The enemies of a scene (opts: its own settings, {} for the level): its group's
            pool, cut to the water here (sea: True a seabed, False dry or wading; None, no cut:
            a floating level) and, where he's wading, to what he can get past (too_spiky), then
            its level's and its own "enemies" added (the same kind: that weight instead), less
            their "no_enemies". Only the pool is cut: what a level or a scene lists is its own
            say. With no group and no "enemies", a Goomba."""
            pool = {
                k: w
                for k, w in self.level_catalog.pool(game, group).items()
                if k in self.enemy_kinds
                and (sea is None or swims(k) == sea)
                and not (wading and too_spiky(k, game))
            }
            wanted = {**pool, **level.get("enemies", {}), **opts.get("enemies", {})}
            for kind in (*level.get("no_enemies", ()), *opts.get("no_enemies", ())):
                wanted.pop(kind, None)
            if not wanted and not group and "enemies" not in level:
                wanted = {"smb1_goomba": 1}
            return mix(wanted, game)

        # things drawn into a scene that its tiles leave out (they're sprites in the game): a
        # piece's "props": [[name, x, y], ...] at the panel's x, y, each named in the theme's "props"
        props = {
            name: optional(
                f"{name} prop",
                lambda s=spec: _cut(source(s), s["frame"], None, s.get("transparent")).get(),
            )
            for name, spec in theme.get("props", {}).items()
            if not name.startswith("_")
        }

        self.levels = []
        skipped = []
        for level in theme["levels"]:
            game = level.get("game", "SMB1")
            pieces = []
            for x, lo, hi, *row in level["pieces"]:
                top = row[0] if row else level["top"]
                opts = row[1] if len(row) > 1 else {}  # a scene's own settings, after its top
                # what it's like: its own, else its area's (a place drawn on the map: levels.py), else its level's
                facts = self.level_catalog.facts(level, x, top, opts)
                area = facts["area"] or {}
                night = bool(facts["night"])  # black sky drawn into the scene
                # its level's or area's own: always drawn behind it
                sky = tuple(facts["sky"])
                if (level["name"], x, top) in built:
                    # indoors = a black background (underground, castle), not just no sky
                    # in view (a big hill can fill a scene)
                    img, underwater, dark, backdrop, steps = built[(level["name"], x, top)]
                    # (an area drawn since the build)
                    if "underwater" in area and "underwater" not in opts:
                        underwater = bool(area["underwater"])
                    indoor = (dark or underwater) and not night
                else:  # no tiles for it: cut from the level map
                    if not catalog.has(level["sheet"]):
                        # not built (a scene saved since the last build, or its tileset isn't
                        # here) and its map isn't here either (the Pi doesn't get the stage
                        # maps): leave it out
                        skipped.append(f"{level.get('name')} at {x}, {top}")
                        continue
                    src = sheet(level["sheet"])
                    img = src.crop((x, top, x + W, top + H))
                    data = [(0, 0, 0, 0) if p[:3] == sky else p for p in img.getdata()]
                    img.putdata(data)
                    underwater = sum(p[:3] == WATER for p in data) > W * H // 4
                    indoor = all(p[3] for p in data) and not night
                    backdrop = steps = None
                    if "underwater" in area and "underwater" not in opts:
                        underwater = bool(area["underwater"])
                if "indoor" in area:  # an area says it's closed in or open
                    indoor = bool(area["indoor"])
                if any(props.get(name) for name, *_ in opts.get("props", [])):
                    img = img.copy()
                    for name, px, py in opts["props"]:
                        if props.get(name):
                            img.paste(props[name], (px, py), props[name])
                # backdrop: (frames, fps) of a background layer between the sky and the scene (SMW);
                # steps: (frames, fps) of the scene itself when its tiles animate (SMW ?-blocks, coins...)
                # what's underfoot and round him (each the scene's own, else its level's): the
                # water's "surface" (a panel row: wading, from there down), a "waterfall", the "ice"
                # (true: all the floor; [[x0, x1], ...]: those stretches of the panel), a conveyor
                # "belt" (-1 left, 1 right: SMB3 6-Fortress 3)
                floor = {
                    k: opts.get(k, level.get(k))
                    for k in ("surface", "waterfall", "ice", "outlines", "belt")
                }
                if floor["ice"] is None and facts["slippery"]:
                    floor["ice"] = True
                floor["night"] = night
                # a floating level's own tide: the map y of the water's highest and lowest (floating.py)
                have = opts.get("tide")
                floor["tide"] = (
                    sorted(round(v) for v in have)
                    if level.get("floating") and isinstance(have, list) and len(have) == 2
                    else None
                )
                if floor["surface"] is not None or floor["waterfall"]:
                    underwater = True
                # donut lifts in the floor: [(x0, x1, y), ...], the panel's x and the top of the tile
                floor["donuts"] = donuts.get((level["name"], x, top), [])
                # (a fallen one shows what's behind it: the sky, or a dark area's black)
                floor["dark"] = bool(
                    (level["name"], x, top) in built and built[(level["name"], x, top)][2]
                )
                # who comes in: its group's pool, with what its level and it add and hold back (who_comes)
                floor["group"] = facts["group"]
                sea = (
                    None
                    if level.get("floating")
                    else bool(underwater and floor["surface"] is None and not floor["waterfall"])
                )
                floor["enemies"] = who_comes(
                    level,
                    opts,
                    game,
                    floor["group"],
                    sea,
                    wading=floor["surface"] is not None or bool(floor["waterfall"]),
                )
                # (what's added, for the studio)
                floor["adds"] = {**level.get("enemies", {}), **opts.get("enemies", {})}
                floor["held"] = [*level.get("no_enemies", ()), *opts.get("no_enemies", ())]
                pieces.append(
                    (
                        Sprite.from_image(img),
                        lo,
                        hi,
                        indoor,
                        underwater,
                        (level.get("name", ""), x, top),
                        sky,
                        backdrop,
                        steps,
                        floor,
                    )
                )
            if not pieces:
                continue
            level_sea = (
                None
                if level.get("floating")
                else bool(
                    level.get("underwater")
                    and level.get("surface") is None
                    and not level.get("waterfall")
                )
            )
            self.levels.append(
                {
                    "name": level.get("name", ""),
                    "pieces": pieces,
                    "game": game,
                    # (its scenes may have their own)
                    "group": self.level_catalog.group_id(level),
                    "enemies": who_comes(
                        level, {}, game, self.level_catalog.group_id(level), level_sea
                    ),
                    "adds": dict(level.get("enemies", {})),
                    "held": list(level.get("no_enemies", ())),
                    "pipes": level.get("pipes", []),  # Wendy's castle
                    "grinder_line": level.get("grinder_line"),
                    "nets": level.get("nets", []),
                    "one_of": level.get("one_of"),
                    # doors and pipes he can leave by
                    "exits": level.get("exits", []),
                    "slippery": level.get("slippery", False),  # ice (SMW)
                    "indoor": level.get("indoor", "underground"),
                    "night": level.get("night", False),
                    # the water rises and falls (SMB3 3-8)
                    "floating": level.get("floating", False),
                }
            )

        def oneup(spec):
            src, key = source(spec), spec.get("transparent")
            # its colors in an underground or castle scene, and under water, if given
            looks = {
                where: {"walk": [_cut(src, spec[where], spec["size"], key)]}
                for where in ("underground", "underwater")
                if where in spec
            }
            return {
                "frames": {"walk": [_cut(src, spec["frame"], spec["size"], key)]},
                "looks": looks,
                # (where it is: the studio boxes it)
                "game": game_of(spec["sheet"]),
                "spec": spec,
                # its "1UP": off the same sheet, or its own ("label_sheet", "label_transparent")
                "label": _cut(
                    source({"sheet": spec["label_sheet"]}) if "label_sheet" in spec else src,
                    spec["label"],
                    None,
                    spec.get("label_transparent", key),
                ),
                "chance": spec.get("chance", 0.05),
            }

        # the 1-up mushroom: the theme's, or a game's own ("games": {"SMW": {"oneup": ...}})
        self.oneups = {
            None: optional("1-up", lambda: oneup(theme["oneup"])) if "oneup" in theme else None
        }
        for game, spec in theme.get("games", {}).items():
            if "oneup" in spec:
                # (not another sheet's colors)
                base = {
                    k: v
                    for k, v in theme.get("oneup", {}).items()
                    if k not in ("underground", "underwater")
                }
                own = {**base, **spec["oneup"]}
                one = optional(f"{game} 1-up", lambda own=own: oneup(own))
                if one:
                    self.oneups[game] = one
        # the star, for a game that has one ("games": {"SMW": {"star": ...}})
        self.starmen = {}
        for game, spec in theme.get("games", {}).items():
            if "star" in spec:
                st = spec["star"]
                star = optional(
                    f"{game} star",
                    lambda st=st: [
                        _cut(source(st), o, st["size"], st.get("transparent")) for o in st["frames"]
                    ],
                )
                if star:
                    self.starmen[game] = {
                        "frames": {"walk": star},
                        "chance": st.get("chance", 0.05),
                    }
        self.to_change = 60.0  # s till the next minute change
        self.fade, self.fading_in = 0.0, False  # to black, leaving by a door or pipe
        self.popups = []  # "1UP"s floating up: [sprite, x, y, seconds left]
        self.walking_off = []  # Dry Bones back on their feet, walking off (harmless now)
        self.bubbles = []  # underwater: air from the hero, [x, y, age]
        self.bubble_timer = 1.0
        self.bubble = None
        self.game_bubbles = {}  # a game's own bubble ("games": {"SMW": {"bubble": ...}})
        if "bubble" in theme:
            spec = theme["bubble"]
            self.bubble = optional(
                "bubble", lambda: _cut(source(spec), spec["frame"], None, spec.get("transparent"))
            )
        for game, gspec in theme.get("games", {}).items():
            if "bubble" in gspec:
                spec = gspec["bubble"]
                bubble = optional(
                    f"{game} bubble",
                    lambda spec=spec: _cut(
                        source(spec), spec["frame"], None, spec.get("transparent")
                    ),
                )
                if bubble:
                    self.game_bubbles[game] = bubble
        # a game's splash at the water's surface and spray from a waterfall ("games": {"SMB3":
        # {"splash": ...}}): each a list of steps, each step one frame or a choice of frames
        # and its puff of smoke ("puff": SMB3's poof), handed to its enemies as their "poof"
        self.splash_fx, self.spray_fx, self.puff_fx = {}, {}, {}
        for game, gspec in theme.get("games", {}).items():
            for key, store in (
                ("splash", self.splash_fx),
                ("spray", self.spray_fx),
                ("puff", self.puff_fx),
            ):
                if key in gspec:
                    spec = gspec[key]
                    fx = optional(
                        f"{game} {key}",
                        lambda spec=spec: [
                            [
                                _cut(source(spec), f, None, spec.get("transparent"))
                                for f in (step if isinstance(step[0], list) else [step])
                            ]
                            for step in spec["frames"]
                        ],
                    )
                    if fx:
                        store[game] = fx
        # the clock's digits in each game's scenes, cut from its font sheet ("digits"); without
        # it the clock keeps its own
        for game, gspec in theme.get("games", {}).items():
            if "digits" in gspec:
                spec = gspec["digits"]
                cells = optional(
                    f"{game} digits",
                    lambda spec=spec: {
                        d: source(spec).crop((x, y, x + w, y + h))
                        for d, (x, y, w, h) in spec["frames"].items()
                    },
                )
                if cells:
                    font.add_hud(game.lower(), cells, spec["fill"], spec.get("outline"))
        self.piece_seconds = theme.get("piece_minutes", 3) * 60
        self.enemy_every = theme.get("enemy_every", [15, 45])
        # Each game (SMB1, SMB3...) has its own Mario and Luigi.
        # SMB1's cast is the one passed in (the config's "cast"); others are named
        # in "games" and come from characters.json.
        games = theme.get("games", {"SMB1": {}})
        all_looks = load_cast(theme_file.parent / "characters.json")
        cast = cast or list(all_looks.values())  # (none of the config's here: anyone who is)
        self.casts = {}
        for game, spec in games.items():
            names = spec.get("cast")
            self.casts[game] = [all_looks[n] for n in names if n in all_looks] if names else cast
        self.looks = cast
        if skipped:
            log.info(
                "%d scene(s) left out, no tiles or map for them: %s",
                len(skipped),
                ", ".join(skipped[:3]) + (", ..." if len(skipped) > 3 else ""),
            )
        for what, names in self.missing.items():
            if names:
                log.info(
                    "%d %s left out, no sheet for them: %s",
                    len(names),
                    what,
                    ", ".join(names[:5]) + (", ..." if len(names) > 5 else ""),
                )
        lacking = [
            what
            for what, have in (
                ("a level", self.levels),
                ("a hero", cast),
                ("an enemy", self.enemy_kinds),
            )
            if not have
        ]
        if lacking:
            raise NotEnough("no sheets here for " + " or ".join(lacking))
        self.shuffle = theme.get("order", "shuffle") == "shuffle"
        # how often each member of a cast walks a scene, by place in the cast (Mario first)
        self.cast_weights = theme.get("cast_weights", [1])
        self.playlist_file = playlist_file
        self.playlist, self.seen = self._load_playlist()
        self.auto = True  # False (the demo): no enemies arrive and the hero never leaves
        self.level_i = self.piece_i = self.turn = 0
        # which way the hero walked off the last scene, so on to this one
        self.heading = 1
        if self.shuffle:
            self.level_i, self.piece_i = self._from_playlist()
        self.clock_pos = None  # None: the corner; else [x, y] while it floats up
        self.shown = None  # the time on the clock (it turns over on a stomp)
        self.synced = None  # the minute change an enemy has been sent in for
        # where Bowser's fireballs start (kept while he steps over to a gap)
        self.flame_start = None
        self.chuck_plan = None  # a Chuck's plan, kept while the hero steps over for it
        # a floating level: how far into this rise and fall the water is (s, floating.py)
        self.float_t = 0.0
        self.float_rise = "under"  # and how high this one goes (floating.RISES)
        self._start_piece()

    def _build_scene(self, sc, data, sheet, built, donuts, donut_tiles):
        """One scene of scenes.json, drawn from its tiles into built (and its drifting
        layer, its donut lifts); MissingSheet if a sheet it needs isn't here."""
        key = (sc["level"], sc["x"], sc["top"])
        if "image" in sc:  # SMW: over its own background, cut whole
            atlas = sheet(sc["image"])

            def cut(xy):
                return atlas.crop((xy[0], xy[1], xy[0] + W, xy[1] + H))

            fg = self._from_tiles(sheet(sc["tileset"]), sc, sheet, black=False, see_through=())
            steps = (
                self._animate(fg, sc["anims"], data["tile_anims"], sheet) if "anims" in sc else None
            )
            built[key] = (
                steps[0] if steps else fg,
                sc["underwater"],
                sc["background"] == "black",
                ([Sprite.from_image(cut(b)) for b in sc["bg"]], sc.get("fps", 0)),
                ([Sprite.from_image(f) for f in steps], sc["fg_fps"]) if steps else None,
            )
            if "drift" in sc:  # a layer drifting across in front (SMW's fish)
                band = Image.new("RGBA", (W * len(sc["drift"]), H))
                for i, xy in enumerate(sc["drift"]):
                    band.paste(cut(xy), (i * W, 0))
                self.drifts[key] = (Sprite.from_image(band), sc["drift_speed"] * DRIFT_SCALE)
            # a water overlay in front of everything, drifting (and rising and falling)
            if "water" in sc:
                w = sc["water"]
                col = sheet(w["image"]).crop((w["x"], 0, w["x"] + 16, w["rows"]))
                # (the column across, and its last row held on below)
                wide = Image.new("RGBA", (W + 16, w["rows"] + 8))
                for x in range(0, W + 16, 16):
                    wide.paste(col, (x, 0))
                    for y in range(w["rows"], w["rows"] + 8):
                        wide.paste(col.crop((0, w["rows"] - 1, 16, w["rows"])), (x, y))
                self.waters[key] = {**w, "wide": wide}
            return
        tiles = sheet(sc.get("tileset") or data["tileset"])
        img = self._from_tiles(tiles, sc, sheet)
        steps = None
        if sc["level"].startswith("SMB3"):
            later = [
                self._from_tiles(tiles, sc, sheet, water_step=k) for k in range(1, SMB3_WATER_STEPS)
            ]
            # (falling water: its waves roll)
            if any(f.tobytes() != img.tobytes() for f in later):
                steps = ([Sprite.from_image(f) for f in [img, *later]], 1 / frames(8))
        built[key] = (img, sc["underwater"], sc["background"] == "black", None, steps)
        found = self._donuts(sc, donut_tiles)
        if found:
            donuts[key] = found

    @staticmethod
    def _from_tiles(tiles, sc, sheet, black=None, see_through=(TILE_CLEAR,), water_step=0):
        """A 64x32 scene put together from tileset cells (see tools/build_scenes.py).
        A cell is [x, y] or [x, y, {...}] on the tileset (or the "sheet" it names),
        16x16; or (SMW) {"fill": [r, g, b]}, one color, or {"parts": [[dx, dy, x, y,
        {...}], ...]}, 8x8 pieces. black: see-through pixels drawn black, not clear
        (default: the scene's background is black); see_through: the see-through
        colors of a cell that doesn't say. water_step: SMB3's falling water (any 8x8
        of a cell that's that tile) that many steps on, its waves rolled down."""
        rows, cols = len(sc["grid"]), len(sc["grid"][0])
        black = sc["background"] == "black" if black is None else black
        default_clear = set(see_through)

        def cut(x, y, size, extra):
            swap = {
                tuple(map(int, k.split(","))): tuple(v) for k, v in extra.get("swap", {}).items()
            }
            # "clear": the see-through colors, space-separated ("224,163,216 255,204,197")
            clear = (
                {tuple(map(int, c.split(","))) for c in extra["clear"].split()}
                if "clear" in extra
                else default_clear
            )
            source = sheet(extra["sheet"]) if "sheet" in extra else tiles  # (a redrawn tile)
            tile = source.crop((x, y, x + size, y + size)).convert("RGBA")
            tile.putdata(
                [
                    (0, 0, 0, 255 if black else 0)
                    if p[:3] in clear
                    else (*swap.get(p[:3], p[:3]), p[3])
                    for p in tile.getdata()
                ]
            )
            for px, py, color in extra.get("fix", []):  # pixels as on the stage
                tile.putpixel((px, py), tuple(color))
            if water_step:
                for qy in range(0, size, 8):
                    for qx in range(0, size, 8):
                        q = tile.crop((qx, qy, qx + 8, qy + 8))
                        if _falling_water(q):
                            rows = [q.crop((0, y, 8, y + 1)) for y in range(8)]
                            for y in range(8):  # down 2 px a step, wrapping
                                tile.paste(rows[(y - 2 * water_step) % 8], (qx, qy + y))
            return tile

        big = Image.new("RGBA", (cols * 16, rows * 16), (0, 0, 0, 255 if black else 0))
        for r, line in enumerate(sc["grid"]):
            for c, cell in enumerate(line):
                if not cell:
                    continue
                at = (c * 16, r * 16)
                if isinstance(cell, dict) and "fill" in cell:
                    big.paste((*cell["fill"], 255), (*at, at[0] + 16, at[1] + 16))
                elif isinstance(cell, dict):
                    for dx, dy, x, y, *extra in cell["parts"]:
                        big.paste(cut(x, y, 8, extra[0] if extra else {}), (at[0] + dx, at[1] + dy))
                else:
                    big.paste(cut(cell[0], cell[1], 16, cell[2] if len(cell) > 2 else {}), at)
        return big.crop((sc["dx"], sc["dy"], sc["dx"] + W, sc["dy"] + H))

    @staticmethod
    def _donuts(sc, tiles):
        """Where a built scene's floor is donut lifts (cells of `tiles`): [(x0, x1, y), ...],
        the stretches of the panel and the top row of the tile, in the row he stands on."""
        out = []
        for r, line in enumerate(sc["grid"]):
            y = r * 16 - sc["dy"]
            if not GROUND_Y - 2 <= y <= GROUND_Y:  # (its top is the floor's)
                continue
            for c, cell in enumerate(line):
                if (
                    isinstance(cell, list)
                    and tuple(cell[:2]) in tiles
                    and "sheet" not in (cell[2] if len(cell) > 2 else {})
                ):
                    x0 = c * 16 - sc["dx"]
                    if -16 < x0 < W:
                        out.append((x0, x0 + 16, y))
        return out

    @staticmethod
    def _animate(img, anims, table, sheet):
        """The steps of a scene whose stage tiles animate (SMW ?-blocks, coins...):
        anims [[x, y, name], ...] on the scene, each cycling through table["frames"][name]
        ([x, y, w, h] on table["sheet"], table["key"] see-through)."""
        src, key = sheet(table["sheet"]).convert("RGB"), tuple(table["key"])
        cuts = {}
        for name in {a[2] for a in anims}:
            frames = []
            for fx, fy, w, h in table["frames"][name]:
                f = src.crop((fx, fy, fx + w, fy + h)).convert("RGBA")
                f.putdata([(0, 0, 0, 0) if p[:3] == key else p for p in f.getdata()])
                frames.append(f)
            ever = frames[0].getchannel("A")  # where any frame draws: cleared before each
            for f in frames[1:]:
                ever = ImageChops.lighter(ever, f.getchannel("A"))
            cuts[name] = (frames, ever)
        steps = []
        for step in range(table["steps"]):
            im = img.copy()
            for x, y, name in anims:
                frames, ever = cuts[name]
                f = frames[step % len(frames)]
                im.paste(Image.new("RGBA", f.size, (0, 0, 0, 0)), (x, y), ever)
                im.paste(f, (x, y), f)
            steps.append(im)
        return steps

    @property
    def level(self):
        return self.levels[self.level_i]

    @property
    def tune(self):
        """This level's game's tuning (games.py)."""
        return tuning(self.level["game"])

    def _start_piece(self):
        _, lo, hi, *_ = self.level["pieces"][self.piece_i]
        game = self.level["game"]
        looks = self.casts.get(game) or self.looks
        weights = [
            self.cast_weights[i] if i < len(self.cast_weights) else 1 for i in range(len(looks))
        ]
        # what's left of a star carries on
        star = getattr(getattr(self, "hero", None), "star", 0.0)
        self.hero = Hero(random.choices(looks, weights)[0], lo, hi, self.heading, self.tune)
        self.hero.star = star
        if self.level.get("floating"):  # the water somewhere in a rise, at random
            self._next_rise()
            self.float_t = random.uniform(0, floating.duration(self._rise))
        floor = self.floor
        water = self.overlay
        if self.level.get("floating") or water:
            self.hero.water_top = self._floating_top()
        else:
            self.hero.water_top = (
                None
                if not self.underwater
                else math.inf
                if floor["surface"] is None
                else float(GROUND_Y - floor["surface"])
            )
        # (SMW's layer-3 water pushes him the way it drifts: tune.CURRENT_SPEED)
        if water:
            self.hero.current = water["drift"] * self.tune.CURRENT_SPEED
        self.hero.waterfall = bool(floor["waterfall"])
        self.hero.ice = (
            True
            if floor["ice"] is True
            else [tuple(s) for s in floor["ice"]]
            if floor["ice"]
            else None
        )
        # (px/s across: negative is left)
        self.hero.belt = (floor["belt"] or 0) * self.tune.BELT_SPEED
        self.hero.donuts = [tuple(d) for d in floor["donuts"]]
        self.enemy = None
        self.walking_off = []
        self.star_given = False
        # the game's own digits for the clock (SMW's HUD, SMB1's and SMB3's font)
        game_digits = (self.level.get("game") or "").lower()
        self.clock_size = game_digits if game_digits in font.HUD else self.base_clock_size
        # A level can have groups that never meet: one is picked for the scene (Wendy or Lemmy)
        groups = self.level.get("one_of") or []
        mine = random.choice(groups) if groups else []
        self.left_out = {k for g in groups if g is not mine for k in g}
        self.enemy_timer = random.uniform(5, 10)
        self.on_piece = 0.0
        self.pending = None  # a hopper waiting for the hero to make room

    def _scene_keys(self):
        return {
            lv["pieces"][pi][5]: (li, pi)
            for li, lv in enumerate(self.levels)
            for pi in range(len(lv["pieces"]))
        }

    def _load_playlist(self):
        """The saved run through the scenes, as (level, piece) pairs: those still
        to come and those seen. Scenes added since are slipped in among those to come."""
        if not self.playlist_file:
            return [], set()
        keys = self._scene_keys()
        try:
            saved = json.loads(Path(self.playlist_file).read_text())
            left = [keys[tuple(k)] for k in saved["left"] if tuple(k) in keys]
            seen = {keys[tuple(k)] for k in saved["seen"] if tuple(k) in keys}
        except (OSError, ValueError, KeyError, TypeError):
            return [], set()
        for new in set(keys.values()) - set(left) - seen:
            left.insert(random.randint(0, len(left)), new)
        return left, seen

    def _save_playlist(self):
        if not self.playlist_file:
            return

        def key(lp):
            return self.levels[lp[0]]["pieces"][lp[1]][5]

        path = Path(self.playlist_file)
        tmp = path.with_name(path.name + ".tmp")
        try:
            tmp.write_text(
                json.dumps(
                    {
                        "left": [key(lp) for lp in self.playlist],
                        "seen": [key(lp) for lp in self.seen],
                    }
                )
            )
            tmp.replace(path)
        except OSError:
            pass  # only means a restart reshuffles

    def _from_playlist(self):
        """The next scene from a shuffled run through every level's scenes: none
        comes round again until all the others have been."""
        if not self.playlist:
            every = [
                (li, pi) for li, lv in enumerate(self.levels) for pi in range(len(lv["pieces"]))
            ]
            random.shuffle(every)
            # no scene twice in a row across runs
            if len(every) > 1 and every[-1] == (self.level_i, self.piece_i):
                every[-1], every[0] = every[0], every[-1]
            self.playlist = every  # drawn from the end
            self.seen = set()  # a new run
        lp = self.playlist.pop()
        self.seen.add(lp)
        self._save_playlist()
        return lp

    def _next_piece(self):
        self.turn += 1
        self.heading = self.hero.exit_dir  # off the left, so on from the right (and vice versa)
        if self.shuffle:
            self.level_i, self.piece_i = self._from_playlist()
        else:
            self.piece_i += 1
            if self.piece_i >= len(self.level["pieces"]):
                self.piece_i = 0
                self.level_i = (self.level_i + 1) % len(self.levels)
        self._start_piece()

    @property
    def indoor(self):
        return self.level["pieces"][self.piece_i][3]

    @property
    def oneup(self):
        """This level's game's 1-up mushroom (and its "1UP"), or None: in the scene's colors
        (underground, castle or under water) where its sheet has them."""
        where = "underwater" if self.underwater else "underground" if self.indoor else None
        return self.oneup_for(self.level.get("game", "SMB1"), where)

    def oneup_for(self, game, where=None):
        """A game's 1-up mushroom in a place: where None (overground), "underground" (castle
        too) or "underwater". None if the game has none."""
        one = self.oneups.get(game, self.oneups[None])
        if one is None:
            return None
        if one["game"] != game:  # (SMB3 borrows SMB1's: as it is)
            return dict(one, looks={})
        return dict(one, frames=one["looks"].get(where, one["frames"]))

    @property
    def oneup_here(self):
        """Whether a 1-up can come in here: not in the water, unless it has colors for
        under water and this is all under water (the seabed, not wading or a waterfall)."""
        one = self.oneup
        if one is None:
            return False
        if not self.underwater:
            return True
        floor = self.floor
        return (
            "underwater" in one["looks"]
            and floor["surface"] is None
            and not floor["waterfall"]
            and not self.level.get("floating")
        )

    @property
    def underwater(self):
        """Water at the floor: under water, wading or in a waterfall. On a floating level,
        whether the water is in view now (its surface above the panel's foot)."""
        if self.level.get("floating"):
            return self.water_row < H
        return self.level["pieces"][self.piece_i][4]

    @property
    def water_row(self):
        """A floating level's water: the panel row of its surface now (negative: above the
        panel, H or more: below it). None if the level isn't floating."""
        if not self.level.get("floating"):
            return None
        # (its own limits, on the map: the panel's top row is the scene's top)
        if self.floor["tide"]:
            return floating.row(
                self._rise,
                self.float_t,
                self.level["pieces"][self.piece_i][5][2] - floating.SURFACE_BASE,
            )
        return floating.row(self._rise, self.float_t)

    @property
    def _rise(self):
        """This rise and fall of a floating level's water: PosV a game frame (floating.py)."""
        if self.floor["tide"]:
            return floating.rise_between(*self.floor["tide"])
        return floating.rise_to(
            floating.peak_row(self.float_rise, art_height(self.hero.look.stand))
        )

    def _next_rise(self):
        """How high the water goes next: to his feet, over his head, or over everything
        (floating.RISES: over everything half as often). A scene with a tide always goes between its limits."""
        if not self.floor["tide"]:
            self.float_rise = random.choices(list(floating.RISES), list(floating.RISES.values()))[0]

    @property
    def overlay(self):
        """This scene's SMW water overlay (scenes.json "water", drawn in front of everything), or None."""
        return self.waters.get(self.level["pieces"][self.piece_i][5])

    def _overlay_row(self, water):
        """The panel row of an SMW water overlay's top now (the top of its wave row: the game's swimmable
        surface, SMWDisX bank_00.asm:4219, bank_05.asm:1925), at its offset down from where the map has it at
        rest: the scene's, or the tide's now. Negative: above the panel."""
        _, _x, top = self.level["pieces"][self.piece_i][5]
        off = (
            tide.offset(water["offset"], *water["tide"], self.on_piece)
            if "tide" in water
            else water["offset"]
        )
        return water["y0"] + off - top

    def _floating_top(self):
        """Hero.water_top on a floating level or under an SMW water overlay: px over the ground of the surface
        now, or None when it's below the floor (he's dry)."""
        water = self.overlay
        row = self._overlay_row(water) if water else self.water_row
        # (at the blocks' top edge: under his feet)
        return float(GROUND_Y - row) if row < GROUND_Y - 1 else None

    def _surface_row(self):
        """The panel row of the water's surface where the hero and the enemies are: the
        scene's "surface", or a floating level's water now. None: no water in view."""
        if self.level.get("floating"):
            return self.water_row if self.underwater else None
        water = self.overlay
        # (SMW's: the splash where he goes in; the water's no scene's "underwater")
        if water:
            row = self._overlay_row(water)
            return row if row < GROUND_Y - 1 else None
        return self.floor["surface"] if self.underwater else None

    @property
    def floor(self):
        """This scene's "surface", "waterfall" and "ice" (see __init__), its
        enemies' "outlines" ("teal" in SMB3's dark areas, else None), its "group"
        (of look-alike levels: levels.py) and its "enemies" (that group's pool and what
        its level and it add and hold back)."""
        return self.level["pieces"][self.piece_i][9]

    @property
    def enemies_wet(self):
        """Whether things on the floor here are in the water (SMB3: not in a waterfall)."""
        return bool(self.underwater) and not self.floor["waterfall"]

    @property
    def ground(self):
        """The stretch of the panel with floor underfoot, (x0, x1): where his walk stops
        short of an edge of the panel (0..48), the floor ends under his front foot there,
        with a drop past it; else it goes on past that edge."""
        _, lo, hi, *_ = self.level["pieces"][self.piece_i]
        return (
            lo + FEET[0] if lo > 0 else -math.inf,
            hi + FEET[1] if hi < W - HERO_W else math.inf,
        )

    def _keep_up(self, e):
        """Tell an enemy whether it's in the water and on ice, where it is now, and where
        the floor ends."""
        floor = self.floor
        e.floor = self.ground
        row = self.water_row
        if row is None:
            top = self.hero.water_top
            e.water = self.enemies_wet and (
                top is None or top == math.inf or e.lift + e.height / 2 < top
            )
        else:  # a floating level: the surface now, px over the ground
            e.surface = GROUND_Y - row
            e.water = self.enemies_wet and e.lift + e.height / 2 < e.surface
        ice = floor["ice"]
        if ice is None or ice is True:
            e.slippery = bool(ice)
        else:
            mid = e.x + e.frame.w / 2
            e.slippery = any(x0 <= mid < x1 for x0, x1 in ice)

    def _load_enemy(self, kind):
        """(frames, variants, faces_left, behavior) of an enemy, cut as its entry says."""
        catalog, smoke, spec = self.catalog, self.smoke, self.catalog[kind].spec

        def finish(frames):
            if spec.get("stomped") == "flip":  # a Galoomba: on its back once stomped
                # (a Mechakoopa: knocked flat, key turning)
                frames["flipped"] = frames.get("knocked") or [
                    Sprite.from_image(f.image.transpose(Image.FLIP_TOP_BOTTOM))
                    for f in frames["walk"]
                ]
                if "flash" in frames:  # (a Bob-omb's fuse running out, on its back)
                    frames["flash_flipped"] = [
                        Sprite.from_image(f.image.transpose(Image.FLIP_TOP_BOTTOM))
                        for f in frames["flash"]
                    ]
            if (spec.get("stomped") in ("flip", "shrink") or spec.get("spin")) and smoke:
                frames["puff"] = smoke  # what a spin jump leaves of it
            if spec.get("shot") and smoke:
                frames["smoke"] = smoke  # what a thrown thing leaves where it hits
            # the rest of its entry the enemy itself needs
            frames["_spec"] = {k: v for k, v in spec.items() if k not in NOT_SPEC}
            return frames

        frames = finish(catalog.frames(kind))
        # its colors indoors (SMB1's underground Goombas...): the same enemy otherwise
        variants = {v: finish(catalog.frames(kind, v)) for v in VARIANTS if v in spec}
        if catalog[kind].game == "SMB3":  # its dark-area colors (OUTLINE_TEAL)
            variants["teal"] = finish(recolored(catalog.frames(kind), OUTLINE_BLACK, OUTLINE_TEAL))
        return (frames, variants, spec.get("faces") == "left", spec.get("behavior", "walk"))

    def use_enemy(self, kind, spec):
        """This enemy as this entry has it (the studio's replay of one being edited)."""
        self.catalog.put(kind, "enemy", spec)
        self.enemy_kinds[kind] = self._load_enemy(kind)

    def fresh_run(self):
        """Nothing left of what went before (an enemy, the clock floating up, bubbles):
        as the scene is when it's made, after goto, for a run that's to go the same way
        every time it starts there (the studio's replay, tools/impact.py)."""
        self.enemy, self.pending, self.walking_off = None, None, []
        self.t, self.popups, self.bubbles, self.bubble_timer = 0.0, [], [], 1.0
        self.clock_pos = self.shown = None
        self.on_piece = 0.0
        if self.level.get("floating"):
            # (the water at rest, the game's rise next)
            self.float_t, self.float_rise = 0.0, "under"

    def goto(self, level_i, piece_i):
        """Show this piece now, with the hero already on it (for the demo)."""
        self.level_i, self.piece_i = level_i, piece_i
        self._start_piece()
        self.hero.look = (self.casts.get(self.level["game"]) or self.looks)[0]  # always Mario here
        self.hero.x, self.hero.state, self.hero.timer = self.hero.enter_to, "idle", 2.0

    def _spawn_oneup(self, d=None):
        """A 1-up mushroom sliding in from a side (not where the hero is standing)."""
        if d is None:
            d = 1 if self.hero.x > W / 2 else -1 if self.hero.x < 20 else random.choice((-1, 1))
        x = -16 if d > 0 else W
        self.enemy = make_enemy("oneup", self.oneup["frames"], False, x, d, "item", tune=self.tune)

    # --- what an enemy's class can ask of the scene as it comes in -------------------

    def hold(self, kind):
        """It comes once the hero is standing still."""
        self.pending = kind

    def step_aside(self, kind, spot):
        """The hero steps over to spot to make room for it, then it comes."""
        self.hero.step_to(spot)
        self.pending = kind

    def try_later(self):
        """No room for it now: something (maybe it) in a second."""
        self.enemy_timer = 1.0

    def _exits_in_view(self):
        """The level's doors and pipes ([kind, x, width] on the stage) all in this scene."""
        px = self.level["pieces"][self.piece_i][5][1]
        return [
            (kind, x - px, w) for kind, x, w in self.level.get("exits", []) if 0 <= x - px <= W - w
        ]

    @property
    def _clearing(self):
        """Something done with is still walking off (a Dry Bones back on its feet, a
        Spiny): nothing new comes in till it's gone (with the star, he's after it)."""
        return self.hero.star <= 0 and any(-o.frame.w < o.x < W for o in self.walking_off)

    @property
    def weights(self):
        """This scene's enemy mix, less any group left out of it."""
        return {
            k: w for k, w in self.floor["enemies"].items() if k not in getattr(self, "left_out", ())
        }

    def _spawn(self, kind=None):
        weights = self.weights
        if kind is None and self.oneup_here and random.random() < self.oneup["chance"]:
            self._spawn_oneup()
            return
        star = self.starmen.get(self.level.get("game", "SMB1"))
        if kind is None:
            # nothing that takes a while to see off (a red Paratroopa's three stomps, a slow
            # swimmer's way across) that would still be about in the quiet spell ahead of the
            # minute; if nothing's that quick, the quickest
            fits = {k: wt for k, wt in weights.items() if not self._too_long(k)}
            if not fits:
                quickest = min(self._takes(k) for k in weights)
                fits = {k: wt for k, wt in weights.items() if self._takes(k) == quickest}
            weights = fits
        if kind is None and self.hero.star > 0:
            # with the star: only things on foot, for him to run into
            walkers = {k: wt for k, wt in weights.items() if self._class_of(k).ON_FOOT}
            weights = walkers or weights
        if (
            kind is None
            and star
            and not self.underwater
            and not self.star_given
            and self.hero.star <= 0
            and random.random() < star["chance"]
            and self.to_change > SYNC_QUIET + self.tune.STAR_TIME + 10
            and any(self._class_of(k).ON_FOOT and not self._class_of(k).LONG for k in weights)
        ):
            # the star, bouncing in from the side he's not at
            d = 1 if self.hero.x > W / 2 else -1
            self.enemy = make_enemy(
                "star", star["frames"], False, -16 if d > 0 else W, d, "star", tune=self.tune
            )
            self.star_given = True  # (one a scene at most)
            return
        if not weights:
            return
        kind = kind or random.choices(list(weights), list(weights.values()))[0]
        frames, faces_left, behavior = self.frames_of(kind)
        cls = enemy_class(behavior, frames)
        if not cls.available(self):
            # it can't come in this scene (no line for a Grinder): something else
            others = {k: w for k, w in weights.items() if self._class_of(k).available(self)}
            if not others:
                self.enemy_timer = 1.0
                return
            kind = random.choices(list(others), list(others.values()))[0]
            frames, faces_left, behavior = self.frames_of(kind)
            cls = enemy_class(behavior, frames)
        e = cls.arrive(self, kind, frames, faces_left, behavior)
        if e is not None:
            self.enemy = e
            self.pending = None  # (it's here: nothing's waiting on him any more)

    def frames_of(self, kind):
        """(frames, faces_left, behavior) of this kind as it's drawn here: in the
        level's indoor colors indoors, with teal outlines where the scene says so."""
        frames, variants, faces_left, behavior = self.enemy_kinds[kind]
        if self.floor["outlines"] == "teal" and "teal" in variants:
            frames = variants["teal"]
        elif self.indoor:
            frames = variants.get(self.level["indoor"], variants.get("underground", frames))
        puff = self.puff_fx.get(self.level.get("game", "SMB1"))
        if puff and "poof" not in frames:
            frames = dict(frames, poof=[step[0] for step in puff])
        return frames, faces_left, behavior

    def _class_of(self, kind):
        frames, _, _, behavior = self.enemy_kinds[kind]
        return enemy_class(behavior, frames)

    def _takes(self, kind):
        return self._class_of(kind).takes(self.enemy_kinds[kind][0]["_spec"], self.tune)

    def _too_long(self, kind):
        """Whether it would still be about when the quiet spell before the minute starts."""
        return self._takes(kind) > self.to_change - SYNC_QUIET

    def _free_pipes(self, near=None):
        """The pipes in view, at least half of each (this piece's window: [x,
        width]), the hero isn't on at all (4 px clear of him); with near=(lo,
        hi), only those lo..hi px from him."""
        px = self.level["pieces"][self.piece_i][5][1]
        out = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            gap = edge_gap(self.hero.x, x, w)
            if 0 <= x + w / 2 <= W and gap >= 4 and (near is None or near[0] <= gap <= near[1]):
                out.append((x, w))
        return out

    def _grinder_lift(self):
        """Where a Grinder's bottom is, px over the ground, riding the level's line
        guide ("grinder_line": [x0, x1, y] on the stage) in this scene; None if
        the line isn't in it."""
        line = self.level.get("grinder_line")
        if not line:
            return None
        _, px, top = self.level["pieces"][self.piece_i][5]
        x0, x1, y = line
        if x1 < px + 8 or x0 > px + W - 8 or not top <= y < top + GROUND_Y:
            return None
        return GROUND_Y - (y - top) - 16

    def _net(self):
        """The fence a net Koopa can climb in this scene ("nets": [[x0, x1, y], ...] on the
        stage, y its mesh's bottom row): (left, right, lift) on the panel, lift how high
        its feet can come down to, px over the ground. Only a fence reaching a side (for
        one to climb in from) with some of it in view; one right across first. None if
        there isn't one."""
        _, px, top = self.level["pieces"][self.piece_i][5]
        found = []
        for x0, x1, y in self.level.get("nets", ()):
            left, right = x0 - px, x1 - px
            if not top <= y < top + GROUND_Y or right < 4 or left > W - 5:
                continue
            if left <= 0 or right >= W - 1:
                found.append((left, right, GROUND_Y - 1 - (y - top)))
        found.sort(key=lambda n: not (n[0] <= 0 and n[1] >= W - 1))
        return found[0] if found else None

    def _clear_of_a_pipe(self):
        """Where the hero could stand, nearest him, 4 px clear of some pipe in view."""
        px = self.level["pieces"][self.piece_i][5][1]
        spots = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            if 0 <= x + w / 2 <= W:
                spots += [s for s in (x - 16 - 5, x + w + 5) if STAND_MIN <= s <= STAND_MAX]
        return min(spots, key=lambda s: abs(s - self.hero.x)) if spots else None

    def _pipe_spot(self):
        """Where the hero could stand, nearest him, a short jump from a pipe in view."""
        px = self.level["pieces"][self.piece_i][5][1]
        spots = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            if 0 <= x + w / 2 <= W:
                spots += [s for s in (x - 16 - 10, x + w + 10) if STAND_MIN <= s <= STAND_MAX]
        return min(spots, key=lambda s: abs(s - self.hero.x)) if spots else None

    def _clock_pop(self, now):
        """The clock pops up out of the enemy just stomped, showing the time now."""
        self.shown = now
        e = self.enemy
        h = e.frame.h
        tw, th = self._clock_size(self._clock_text(now))
        if e.pops_low:  # a Cheep-Cheep, right under the hero's feet
            self.clock_pos = [e.x + 8 - tw / 2, float(H - th - 1)]
            self.clock_rise = CLOCK_RISE_FAST
        else:
            self.clock_pos = [e.x + 8 - tw / 2, min(e.top_y + (h - th) / 2, GROUND_Y - th - 1)]
            self.clock_rise = CLOCK_RISE

    def _update_clock(self, dt, now):
        if not self.clock_pos:
            return
        tw, _ = self._clock_size(self._clock_text(now))
        self.clock_pos[0] = clamp(self.clock_pos[0], 1, W - 1 - tw)
        self.clock_pos[1] = max(self.clock_pos[1] - self.clock_rise * dt, 1.0)

    def _sync_kind(self):
        """What to send in for the minute change: the kind its class would most rather
        time (sync_rank: a walker if the level has any, else a red Paratroopa, a pipe
        Koopaling, its leaping Cheep-Cheeps, a Bullet Bill, a swimmer), or None."""
        ranked = {}
        for k, w in self.weights.items():
            if self.enemy_kinds[k][0]["_spec"].get("spiky") and not self.hero.can("spin"):
                continue  # (landing on one hurts him, where he can't spin-jump: SMB3)
            rank = self._class_of(k).sync_rank(self.enemy_kinds[k][3])
            if rank is not None:
                ranked.setdefault(rank, {})[k] = w
        if not ranked:
            return None
        kinds = ranked[min(ranked)]
        if min(ranked) == 0:
            # not a Spiny, if there's anything else: timed to the minute, he can't first back
            # off to make room behind it for coming down off its back
            kinds = {
                k: w for k, w in kinds.items() if not self.enemy_kinds[k][0]["_spec"].get("spiky")
            } or kinds
        return random.choices(list(kinds), list(kinds.values()))[0]

    def _send_for_minute(self, now, change):
        """Send in the enemy for the minute change, if it's time; True once sent (or if
        nothing can be timed to it). On the hour it's a 1-up instead, caught right as
        the hour changes."""
        if change.minute == 0 and self.oneup_here:
            hx = self.hero.x
            sides = [(-1, hx + 16), (1, W - hx)]
            ok = [sd for sd in sides if sd[1] >= CATCH + 12] or sides
            side, dist = min(ok, key=lambda sd: sd[1])
            left = (change - now).total_seconds() + SYNC_MARGIN
            if left > (dist - CATCH) / self.tune.ITEM_SPEED:
                return False
            self._spawn_oneup(1 if side < 0 else -1)
            self.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)
            return True
        kind = self._sync_kind()
        if kind is None:
            return True
        frames, faces_left, behavior = self.frames_of(kind)
        left = (change - now).total_seconds() + SYNC_MARGIN  # until it should land
        e = enemy_class(behavior, frames).arrive_on_time(
            self, kind, frames, faces_left, behavior, left
        )
        if e is SKIP:
            return True
        if e is None:
            return False
        self.enemy = e
        e.sync_at = change + timedelta(seconds=SYNC_MARGIN)
        return True

    def _update_cast(self, dt, now):
        self.on_piece += dt
        if self.level.get("floating"):
            self.float_t += dt
            if self.float_t >= floating.duration(self._rise):  # back at rest: the next rise
                self.float_t -= floating.duration(self._rise)
                self._next_rise()
        change = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        to_change = self.to_change = (change - now).total_seconds()
        # The clock turns over when something is stomped on the minute; if that
        # somehow didn't happen, it catches up a few seconds late rather than stay wrong.
        if (
            self.shown is None
            or not self.auto
            or (minute_of(self.shown) != minute_of(now) and now.second >= SYNC_LATE)
        ):
            self.shown = now
        syncing = self.auto and to_change < SYNC_QUIET and self.synced != change
        self.hero.hurry = syncing
        # a Para-Beetle ridden up to the panel's top: on off it to the next scene, once this one's been
        # up a while (RIDE_OFF of its time) and well clear of the minute (else he hops off it)
        self.hero.ride_off = (
            self.auto and self.on_piece > self.piece_seconds * RIDE_OFF and to_change > 30
        )
        self.hero.hold = self.auto and (
            (syncing and to_change < SYNC_HOLD)
            or (self.enemy is not None and self.enemy.sync_at is not None and not self.enemy.popped)
        )
        # Walk off to the next scene only well clear of a minute change.
        leaving = (
            self.auto
            and self.on_piece > self.piece_seconds
            and to_change > 30
            and not self.hero.donut_out
        )
        self.hero.donut_quiet = self._donut_quiet(syncing, leaving)
        for e in self.walking_off:
            self._keep_up(e)
            e.update(dt)
        self.walking_off = [e for e in self.walking_off if not e.gone]
        if self.enemy and self.enemy.done:
            # Walks off away from the hero, and no longer holds up the next enemy.
            self.enemy.dir = 1 if self.enemy.x > self.hero.x else -1
            self.walking_off.append(self.enemy)
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
        if self.enemy:
            self.enemy.hero_x, self.enemy.hero_dir, self.enemy.hero_lift = (
                self.hero.x,
                self.hero.dir,
                self.hero.lift,
            )
            self.enemy.wind_down = syncing or (
                self.auto and self.on_piece > self.piece_seconds and to_change > 30
            )
            self.enemy.hero_h = art_height(self.hero.look.stand)
            self.enemy.hero = self.hero
            self._keep_up(self.enemy)
            self.enemy.update(dt)
            if self.enemy.gone:
                if self.enemy.state == "puff" and self.enemy.clock_after:
                    self._clock_pop(now)
                self.enemy = None
                self.enemy_timer = random.uniform(*self.enemy_every)
        elif (
            self.pending
            and self.hero.state == "idle"
            and not syncing
            and not self._clearing
            and not self.hero.donut_out
        ):
            if self.auto and self.pending in self.enemy_kinds and self._too_long(self.pending):
                # (too near the minute now for its three stomps; with the board's own enemies off,
                # as on a tour, no minute to keep clear)
                self.pending = None
            else:
                self._spawn(self.pending)
        elif (
            syncing and not self.hero.donut_out
        ):  # (a donut lift that's gone: nothing till it's back)
            if not self.hero.busy and self._send_for_minute(now, change):
                self.synced = change
        elif (
            self.auto
            and not leaving
            and not self.hero.busy
            and not self._clearing
            and not self.hero.donut_out
        ):
            self.enemy_timer -= dt
            if self.hero.star > 0:
                # the star's no fun with nothing to run into
                self.enemy_timer = min(self.enemy_timer, 1.5)
            if self.enemy_timer <= 0:
                self._spawn()
        e = self.enemy
        if e and e.sync_at and not e.popped:
            until = (e.sync_at - now).total_seconds()
            # late: by the time he has to take off, it won't be near enough (he goes to meet it)
            e.late, e.t_off = False, None
            if e.state == "walk" and not e.still:
                t_off = e.t_off = max(until - self.hero.contact_time(e.lift + e.height), 0.0)
                # (on a belt he's carried along meanwhile, standing: Hero.belt_drift)
                e.late = edge_gap(
                    self.hero.x + self.hero.belt_drift(t_off), e.x + e.v * t_off, e.frame.w
                ) > (
                    self.hero.takeoff_gap(e.lift + e.height, e.frame.w, self.hero._approach(e)) + 1
                )
            if (
                e.state == "walk"
                and self.hero.state == "watch"
                and (e.still or not e.hover)
                and until <= self.hero.contact_time(e.lift + e.height)
                # (if it's late, he waits for it to come to him)
                and self.hero.in_reach(e)
            ):
                self.hero.state, self.hero.air_t = "jump", 0.0  # timed to land on the minute
                self.hero.jump_h, self.hero.hurdle = e.lift + e.height, False
                self.hero.pick_spin(e)
                self.hero._note_takeoff(
                    edge_gap(self.hero.x, e.x, e.frame.w),
                    e,
                    timed=f"Timed to the minute: takes off {until:.2f} s before it changes, "
                    f"the time his jump takes to come down on it",
                )
            elif e.state == "path" and until <= 0:
                e.popped = True  # the seabed: it drops the time
                self._clock_pop(now)
        self.hero.others = self.walking_off
        self.hero.exits = self._exits_in_view()
        if (self.level.get("floating") or self.overlay) and not self.hero.airborne:
            # the water's surface where it is this frame (in a jump, where it was as he set off:
            # the way he worked out to go is the way he goes, the water rising or not)
            self.hero.water_top = self._floating_top()
        event = self.hero.update(dt, self.enemy, leaving and not self.enemy)
        e = self.enemy
        if e and e.state == "item" and abs(e.x - self.hero.x) < CATCH and self.hero.lift < 6:
            label = self.oneup["label"]
            self.popups.append([label, e.x + 8 - label.w / 2, GROUND_Y - 16 - label.h - 2, 1.0])
            if e.sync_at:
                self._clock_pop(now)  # the new hour comes with it
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
            event = None
        if event == "stomp":
            self.hero.extra_clear = 0
            e = self.enemy
            # a Rex's second stomp doesn't pop the clock again
            first = not e.hit
            e.popped = e.hit = True
            clock = e.stomped_by(self.hero)  # what it does, and where he bounces
            if self.hero.notes is not None:
                self._note_stomp(e)
            if clock == "after":
                e.clock_after = first  # the clock comes out as its smoke clears
            elif first:
                self._clock_pop(now)
            if clock == "walks_off":
                self.walking_off.append(e)  # (a Spiny: on it walks, done with)
                self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
        elif event == "star":
            # his for a while, but over well before the next minute's enemy comes
            self.hero.star = max(3.0, min(self.tune.STAR_TIME, self.to_change - SYNC_QUIET - 1))
            self.enemy, self.enemy_timer = None, 1.0
        elif event == "starkill":
            p = self.hero.prey
            first = not p.hit
            p.hit = p.popped = True
            p.star_hit(1 if p.x > self.hero.x else -1)
            if p is self.enemy and first:
                self._clock_pop(now)
        elif event == "kick":
            self.enemy.kicked_by(self.hero)
        self._update_clock(dt, now)
        for p in self.popups:
            p[2] -= LABEL_RISE * dt
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]
        self._update_bubbles(dt)

    def _donut_quiet(self, syncing, leaving):
        """Whether he may let a donut lift fall (Hero.donut_quiet): nothing's about or coming
        (no enemy, none waiting or walking off, no star, its timer not due for as long as the
        lift is down), and the minute change is far enough off that the lift is back first."""
        if not self.floor["donuts"]:
            return False
        # down, gone and back, and a margin
        cut = self.tune.DONUT_TIME + self.tune.DONUT_BACK + 2
        return (
            self.auto
            and not syncing
            and not leaving
            and self.enemy is None
            and not self.walking_off
            and self.pending is None
            and self.hero.star <= 0
            and self.enemy_timer > cut
            and self.to_change > SYNC_QUIET + cut
            and self.hero.state in ("idle", "walk")
        )

    def _note_stomp(self, e):
        """For the studio's replay: what a stomp did to it, and to him (Hero.notes)."""
        h, t = self.hero, self.tune
        if e.state == "fall":
            how = (
                'knocked out, it drops away (its "stomped" setting)'
                if e.spec.get("stomped") == "fall"
                else "it drops away"
            )
            h._note(
                f"Stomped: {how}, falling at the game's {t.GRAVITY:.0f} px/s/s",
                ("setting", "stomped") if e.spec.get("stomped") else None,
                ("tune", "GRAVITY"),
            )
        elif e.state == "squished":
            h._note(f"Stomped flat: it's gone after {t.SQUISH_TIME} s", ("tune", "SQUISH_TIME"))
        elif e.state == "puff":
            h._note("Spin-jumped on: gone in a puff of smoke")
        else:
            h._note(f"Stomped: now it's {e.state}")
        if h.spin_drop:
            return
        rise = t.BOUNCE_RISE if h.away is not None else min(t.BOUNCE_RISE, h.clearance + 1)
        h._note(
            f"He bounces {rise:.0f} px up off it{' and down beside it' if h.away is not None else ''}, "
            f"jump let go ({t.LET_GO:.0f} px/s/s)",
            ("tune", "BOUNCE_RISE"),
            ("tune", "LET_GO"),
        )

    def _update_bubbles(self, dt):
        """Underwater, now and then a bubble rises from the hero's mouth."""
        hero = self.hero
        surface = self._surface_row()
        if (
            self.underwater
            and self.bubble
            and hero.state not in ("enter", "exit")
            and not hero.waterfall
        ):  # (a waterfall has its spray instead: SMB3)
            self.bubble_timer -= dt
            if self.bubble_timer <= 0:
                tall = art_height(hero.look.stand)
                mouth_x = hero.x + (12 if hero.dir > 0 else 3)
                mouth_y = GROUND_Y - tall - round(hero.lift) + round(tall * 0.4)
                # (wading: only with his mouth under)
                if surface is None or mouth_y > surface + 1:
                    self.bubbles.append([mouth_x, float(mouth_y), 0.0])
                self.bubble_timer = random.uniform(1.8, 3.2)
        for b in self.bubbles:
            b[1] -= BUBBLE_RISE * dt
            b[2] += dt
        self.bubbles = [b for b in self.bubbles if b[1] > (-2 if surface is None else surface + 1)]
        if not self.underwater:
            self.bubbles = []
        if self.hero.offstage:
            self._next_piece()
        elif self.hero.gone_in:
            # down a pipe or through a door: the screen goes dark, then on to the next scene
            self.fade = min(1.0, self.fade + dt / FADE_TIME)
            if self.fade >= 1.0:
                self._next_piece()
                self.fading_in = True
        elif self.fading_in:
            self.fade = max(0.0, self.fade - dt / FADE_TIME)
            self.fading_in = self.fade > 0

    def _draw_water_fx(self, img):
        """The splash where he goes in or out of the water's surface (wading), and a waterfall's
        spray on his head (SMB3: 5-8 px down from 16 over his head, bobbing every 2 frames)."""
        game, hero = self.level.get("game", "SMB1"), self.hero
        surface = self._surface_row()
        steps = self.splash_fx.get(game)
        if steps and surface is not None:
            for x, age, pick in hero.splashes:
                step = steps[min(int(age / self.tune.SPLASH_FRAME), len(steps) - 1)]
                fr = step[min(int(pick * len(step)), len(step) - 1)]
                im = fr.get()
                img.paste(im, (round(x - fr.w / 2), surface + 2 - fr.h), im)
        spray = self.spray_fx.get(game)
        if spray and hero.poured_on and hero.state not in ("pipe", "door"):
            fr = spray[int(self.t / self.tune.SPRAY_FRAME) % len(spray)][0]
            head = GROUND_Y - art_height(hero.look.stand) - round(hero.lift)
            bob = 5 + int(self.t / frames(2)) % 4
            im = fr.get()
            img.paste(im, (int(hero.x) + (HERO_W - fr.w) // 2, head - 16 + bob), im)

    def _paint_water(self, img):
        """A floating level's water band, from its surface down to the panel's foot: over the
        scenery and its floor (the blocks sink into it), under the sprites (SMB3 3-8). Its body is
        opaque; only the row of waves shows what's behind, above the wave. Nothing while the
        surface is below the panel."""
        row = self.water_row
        if row is None or row >= H:
            return
        top = max(row, 0)
        steps, step = self.water_bands.get(self.level["game"]) or _water_band(None, None)
        band = steps[int(self.t / step) % len(steps)]
        # (the blocks on the map's 16 px grid)
        x0 = -(self.level["pieces"][self.piece_i][5][1] % 16)
        im = band.crop((-x0, top - row, W - x0, H - row))
        img.paste(im, (0, top), im)

    def _paint_overlay(self, img, water):
        """An SMW water overlay (scenes.json "water") in front of everything: its 16 px column tiled across,
        drifting by its "drift" (px a game frame, slowed like the fish's), at its offset down from where the map has
        it at rest: the scene's, or the tide's now."""
        _, x, _top = self.level["pieces"][self.piece_i][5]
        shift = int(self.t * -water["drift"] * FPS * DRIFT_SCALE)
        phase = (x + shift) % 16
        im = water["wide"].crop((phase, 0, phase + W, water["wide"].height))
        img.paste(im, (0, self._overlay_row(water)), im)

    def render(self, now, dt):
        """The next frame, dt seconds on, with the clock showing `now`."""
        self.t += dt
        piece, *_, sky, backdrop, steps, _ = self.level["pieces"][self.piece_i]
        img = Image.new("RGB", (W, H), sky)  # the level's own sky, as the game draws it
        if backdrop:
            frames, fps = backdrop
            im = frames[int(self.t * fps) % len(frames)].get()
            img.paste(im, (0, 0), im)
        self._update_cast(dt, now)
        cast = [*self.walking_off, *([self.enemy] if self.enemy else [])]
        for e in cast:
            if e.behind_scenery:  # (a net Koopa on the fence's far side: the mesh over it)
                e.draw(img)
        if steps:
            frames, fps = steps
            piece = frames[int(self.t * fps) % len(frames)]
        im = piece.get()
        # donut lifts gone or falling: their cells show the sky (what's behind), and one
        # falling is drawn below its cell, as the game's falls
        gaps = [
            ((x0, y, x1, y + 16), self.hero.lift_drop(i))
            for i, (x0, x1, y) in enumerate(self.floor["donuts"])
            if self.hero.lift_drop(i) is not None or self.hero.lift_gone(i) is not None
        ]
        falling = [(box, im.crop(box), drop) for box, drop in gaps if drop is not None]
        if gaps:
            im = im.copy()
            for box, _ in gaps:
                im.paste((0, 0, 0, 255 if self.floor["dark"] else 0), box)
        shaking = [
            d for d, t in zip(self.floor["donuts"], self.hero.donut_t, strict=False) if t > 0
        ]
        behind = img.copy() if shaking else None
        img.paste(im, (0, 0), im)
        if shaking and int(self.t / PANEL_FRAME) % 2:
            # a donut lift he's on shakes (SMB3: 1 px to the left every other frame)
            for x0, x1, y in shaking:
                box = (max(x0, 0), y, min(x1, W), min(y + 16, H))
                img.paste(behind.crop(box), box[:2])
                tile = im.crop(box)
                img.paste(tile, (box[0] - 1, y), tile)
        for box, tile, drop in falling:
            img.paste(tile, (box[0], box[1] + round(drop)), tile)
        self._paint_water(img)

        for e in cast:
            if not e.behind_scenery:
                e.draw(img)
        self.hero.draw(img)
        for e in cast:
            e.draw_over_hero(img)
        self._draw_water_fx(img)
        for label, x, y, _ in self.popups:
            im = label.get()
            img.paste(im, (int(x), int(y)), im)
        bubble = self.game_bubbles.get(self.level.get("game", "SMB1"), self.bubble)
        if bubble:
            im = bubble.get()
            for bx, by, age in self.bubbles:
                x = round(bx + 0.8 * math.sin(age * 5) - im.width / 2)
                img.paste(im, (x, round(by - im.height / 2)), im)
        water = self.waters.get(self.level["pieces"][self.piece_i][5])
        if water:  # (in front of everything, as the game draws its layer 3)
            self._paint_overlay(img, water)
        drift = self.drifts.get(self.level["pieces"][self.piece_i][5])
        if drift:  # (in front of everything, as the game draws its fish)
            band, speed = drift
            im = band.get()
            x = (
                -(int(self.t * -speed) % im.width)
                if speed < 0
                else int(self.t * speed) % im.width - im.width
            )
            img.paste(im, (x, 0), im)
            img.paste(im, (x + im.width, 0), im)
        if self.fade > 0:  # going dark (the clock stays)
            img = Image.blend(img, Image.new("RGB", (W, H)), self.fade)
        pos = self.clock_pos and (int(self.clock_pos[0]), int(self.clock_pos[1]))
        shown = self.shown or now
        self._draw_clock(img, now.replace(hour=shown.hour, minute=shown.minute), pos)
        return img


def _water_band(spec, src):
    """A floating level's water: (steps, seconds a step), each step a band W + 16 px wide
    (to start anywhere on the blocks' 16 px grid) and WATER_ROWS deep, row 0 the top of the
    wave blocks, see-through over the wave, the body under it opaque. spec: the theme's "floating_water", its tiles
    cut from src; with none, one step of flat blue under a green line."""
    width = W + 16
    if spec is None:
        band = Image.new("RGBA", (width, WATER_ROWS), (*WATER_BLUE, 255))
        for x in range(width):
            band.putpixel((x, 0), (*WATER_GREEN, 255))
        return [band], 1.0
    body = _cut(src, spec["body"], (16, 16), None).get()  # (opaque: no see-through color)
    steps = []
    for xy in spec["wave"]:
        wave = _cut(src, xy, (16, 16), spec["transparent"]).get()
        band = Image.new("RGBA", (width, WATER_ROWS))
        for x in range(0, width, 16):
            band.paste(wave, (x, 0))
            for y in range(16, WATER_ROWS, 16):
                band.paste(body, (x, y))
        steps.append(band)
    return steps, frames(spec.get("step", 8))


def _falling_water(q):
    """Whether an 8x8 piece is SMB3's falling water (at any step: its two colors, in
    the tile's pattern rolled any way down)."""
    px = list(q.getdata())
    if len(set(px)) != 2:
        return False
    first = {}
    norm = "".join(str(first.setdefault(p, len(first))) for p in px)
    for r in range(8):
        rows = SMB3_FALLING_WATER[-r:] + SMB3_FALLING_WATER[:-r] if r else SMB3_FALLING_WATER
        flat = "".join(rows)
        m = {}
        if norm == "".join(str(m.setdefault(c, len(m))) for c in flat):
            return True
    return False
