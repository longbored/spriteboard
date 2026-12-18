"""What the board shows, loaded: the levels and their scenes, the enemies, each game's Mario
and Luigi, and its 1-up, star, bubble, splash and clock digits, from mario.json, scenes.json,
the level catalog and the sprite sheets.

Every sheet is optional: whatever's missing (an enemy, a scene's tiles, the 1-up...) is left
out, and what's here still makes a scene, as long as there's a level, a hero and an enemy
(NotEnough otherwise). Once loaded, only the studio's replay changes anything (use_enemy).
"""

import json
import logging
from typing import NamedTuple

from PIL import Image

from .. import font
from ..catalog import VARIANTS, Catalog, game_of
from ..panel import LEAST_H, LEAST_W
from ..scene import ABOVE, WIDER, H, W
from ..sheets import SPRITES_DIR, MissingSheet, _cut, load_cast, load_theme
from ..sprites import Sprite
from .common import FEET, HERO_W
from .enemies import enemy_class
from .games import local_overrides, repo_overrides, tuning, use_overrides
from .levels import LevelCatalog
from .stage import Level, Stage
from .tiles import scene_art, water_band

log = logging.getLogger(__name__)

THEME_FILE = SPRITES_DIR / "mario.json"
SCENES_FILE = "scenes.json"  # the scenes as tiles (tools/build_scenes.py), beside the theme's file
WATER = (32, 56, 236)  # underwater background on the maps
SMB1_BAND = 240  # SMB1's maps stack bands this tall, each a room of its own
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
)
# SMB3's dark areas (8-1, 7-5, the undergrounds, the pyramid's inside, the hand traps...)
# load a sprite palette with dark teal ($0C) where the usual one has black ($0F), so the
# enemies' outlines don't vanish into the black: a scene with "outlines": "teal" draws its
# SMB3 enemies so (the sheet's own teal rows are exactly that swap)
OUTLINE_BLACK, OUTLINE_TEAL = (0, 0, 0), (0, 64, 77)


class NotEnough(Exception):
    """The sheets here don't make up a scene: it takes a level, a hero and an enemy."""


class EnemyKind(NamedTuple):
    """An enemy as its entry has it, ready to send in."""

    frames: dict  # {name: Sprite or [Sprite, ...]}, and "_spec": its settings
    variants: dict  # its frames in other colors: {"underground", "castle", "teal"...: frames}
    faces_left: bool
    behavior: str

    @property
    def spec(self):
        return self.frames["_spec"]

    @property
    def cls(self):
        return enemy_class(self.behavior, self.frames)


def recolored(frames, old, new):
    """These frames ({name: Sprite or [Sprite, ...]}) with color old swapped for new."""

    def one(s):
        img = s.image.copy()
        img.putdata([new + p[3:] if p[:3] == old and p[3] else p for p in img.getdata()])
        return Sprite.from_image(img)

    return {k: [one(s) for s in v] if isinstance(v, list) else one(v) for k, v in frames.items()}


def upside_down(sprites):
    return [Sprite.from_image(s.image.transpose(Image.FLIP_TOP_BOTTOM)) for s in sprites]


class Theme:
    def __init__(self, cast, theme_file=THEME_FILE, games=None, level_files=None):
        """cast: SMB1's heroes (the config's "cast"); the other games' are named in the theme.
        games: only these games' levels (["SMW"]); all of them if None.
        level_files: (the example's, yours) of the level catalog; games.example.json
        and games.json if None."""
        data = load_theme(theme_file)  # (with your sprites.json over it)
        # each game's tuning: yours, the repo's, the code's
        use_overrides(repo_overrides(data), local_overrides())
        self.games = data.get("games", {})  # each game's own entry: its cast, 1-up, star...
        self.catalog = Catalog(
            theme_file.parent
        )  # every sprite by name, and the sheets, opened once
        # the groups of look-alike levels
        self.level_catalog = LevelCatalog(*level_files) if level_files else LevelCatalog()
        self.missing = {"enemies": [], "scenes": [], "extras": []}

        self._load_extras(data)
        self._load_enemies()
        self._load_levels(data, theme_file.parent / SCENES_FILE, games)
        self._load_casts(cast, theme_file.parent / "characters.json")

        self.shuffle = data.get("order", "shuffle") == "shuffle"
        self.piece_seconds = data.get("piece_minutes", 3) * 60
        self.enemy_every = data.get("enemy_every", [15, 45])
        # how often each member of a cast walks a scene, by place in the cast (Mario first)
        self.cast_weights = data.get("cast_weights", [1])
        self._report()

    # --- what's asked of it ----------------------------------------------------------

    def cast_of(self, game):
        """A game's own Mario and Luigi."""
        return self.casts.get(game) or self.looks

    def bubble(self, game):
        """The bubble he breathes out under water: the game's own, else the theme's, else None."""
        return self.bubbles.get(game, self.any_bubble)

    def water_band(self, game):
        """A floating level's water in this game: (steps, seconds a step)."""
        return self.water_bands.get(game, self.flat_water)

    def oneup_for(self, game, where=None):
        """A game's 1-up mushroom in a place: where None (overground), "underground" (castle
        too) or "underwater". None if the game has none."""
        one = self.oneups.get(game, self.any_oneup)
        if one is None:
            return None
        if one["game"] != game:  # (SMB3 borrows SMB1's: as it is)
            return dict(one, looks={})
        return dict(one, frames=one["looks"].get(where, one["frames"]))

    def use_enemy(self, kind, spec):
        """This enemy as this entry has it (the studio's replay of one being edited)."""
        self.catalog.put(kind, "enemy", spec)
        self.enemy_kinds[kind] = self._enemy(kind)

    # --- the 1-up, the star, the water's and the clock's ------------------------------

    def _optional(self, what, make, default=None):
        """make(), or default if a sheet it needs isn't here."""
        try:
            return make()
        except MissingSheet:
            self.missing["extras"].append(what)
            return default

    def _of_theme(self, data, key, make, default=None):
        """What make does of the theme's own entry for this ("smoke", "bubble"...)."""
        return self._optional(key, lambda: make(data[key]), default) if key in data else default

    def _by_game(self, key, make):
        """{game: what make does of its own entry for this}, for the games that have one."""
        made = {}
        for game, entry in self.games.items():
            if key in entry:
                one = self._optional(f"{game} {key}", lambda spec=entry[key]: make(spec))
                if one:
                    made[game] = one
        return made

    def _cell(self, spec, box, size=None):
        """A piece of an entry's sheet, see-through where the entry says."""
        return _cut(self.catalog.source(spec), box, size, spec.get("transparent"))

    def _load_extras(self, data):
        # SMW's puff of smoke, for a spin-jumped Galoomba
        self.smoke = self._of_theme(
            data,
            "smoke",
            lambda spec: [self._cell(spec, o, spec["size"]) for o in spec["frames"]],
            [],
        )
        # the 1-up mushroom and the bubble: the theme's, or a game's own
        self.any_oneup = self._of_theme(data, "oneup", self._oneup)
        # (a game's is the theme's with its own say, but not another sheet's colors)
        base = {
            k: v for k, v in data.get("oneup", {}).items() if k not in ("underground", "underwater")
        }
        self.oneups = self._by_game("oneup", lambda spec: self._oneup({**base, **spec}))
        self.any_bubble = self._of_theme(data, "bubble", self._one_frame)
        self.bubbles = self._by_game("bubble", self._one_frame)
        # the star, for a game that has one
        self.stars = self._by_game("star", self._star)
        # a game's splash at the water's surface, its spray from a waterfall, and its puff of smoke
        # (SMB3's poof), handed to its enemies as their "poof"
        self.splashes = self._by_game("splash", self._steps)
        self.sprays = self._by_game("spray", self._steps)
        self.puffs = self._by_game("puff", self._steps)
        # a floating level's water (with none here, flat blue)
        self.water_bands = self._by_game(
            "floating_water", lambda spec: water_band(spec, self.catalog.source(spec))
        )
        self.flat_water = water_band(None, None)
        # the clock's digits in each game's scenes, cut from its font sheet; without it the clock
        # keeps its own
        for game, cells in self._by_game("digits", self._digits).items():
            spec = self.games[game]["digits"]
            font.add_hud(game.lower(), cells, spec["fill"], spec.get("outline"))
        # things drawn into a scene that its tiles leave out (they're sprites in the game): a
        # scene's "props" in mario.json are [[name, x, y], ...] from its top left corner
        self.props = {
            name: self._optional(f"{name} prop", lambda s=spec: self._one_frame(s).get())
            for name, spec in data.get("props", {}).items()
            if not name.startswith("_")
        }

    def _one_frame(self, spec):
        return self._cell(spec, spec["frame"])

    def _steps(self, spec):
        """An effect's steps, each one frame or a choice of frames."""
        return [
            [self._cell(spec, f) for f in (step if isinstance(step[0], list) else [step])]
            for step in spec["frames"]
        ]

    def _star(self, spec):
        return {
            "frames": {"walk": [self._cell(spec, o, spec["size"]) for o in spec["frames"]]},
            "chance": spec.get("chance", 0.05),
        }

    def _digits(self, spec):
        return {
            d: self.catalog.source(spec).crop((x, y, x + w, y + h))
            for d, (x, y, w, h) in spec["frames"].items()
        }

    def _oneup(self, spec):
        label = {
            "sheet": spec.get("label_sheet"),
            "transparent": spec.get("label_transparent", spec.get("transparent")),
        }
        return {
            "frames": {"walk": [self._cell(spec, spec["frame"], spec["size"])]},
            # its colors in an underground or castle scene, and under water, if given
            "looks": {
                where: {"walk": [self._cell(spec, spec[where], spec["size"])]}
                for where in ("underground", "underwater")
                if where in spec
            },
            # (where it is: the studio boxes it)
            "game": game_of(spec["sheet"]),
            "spec": spec,
            # its "1UP": off the same sheet, or its own
            "label": _cut(
                self.catalog.source(label if label["sheet"] else spec),
                spec["label"],
                None,
                label["transparent"],
            ),
            "chance": spec.get("chance", 0.05),
        }

    # --- the enemies and the heroes --------------------------------------------------

    def _load_enemies(self):
        self.enemy_kinds = {}
        for kind in self.catalog.names(kind="enemy"):
            if self.catalog.available(kind):
                self.enemy_kinds[kind] = self._enemy(kind)
            else:
                self.missing["enemies"].append(kind)

    def _enemy(self, kind):
        """An enemy's EnemyKind, cut as its entry says."""
        catalog, spec = self.catalog, self.catalog[kind].spec
        frames = self._finished(catalog.frames(kind), spec)
        # its colors indoors (SMB1's underground Goombas...): the same enemy otherwise
        variants = {v: self._finished(catalog.frames(kind, v), spec) for v in VARIANTS if v in spec}
        if catalog[kind].game == "SMB3":  # its dark-area colors (OUTLINE_TEAL)
            variants["teal"] = self._finished(
                recolored(catalog.frames(kind), OUTLINE_BLACK, OUTLINE_TEAL), spec
            )
        return EnemyKind(
            frames, variants, spec.get("faces") == "left", spec.get("behavior", "walk")
        )

    def _finished(self, frames, spec):
        """An enemy's frames with the ones made here, and its settings ("_spec")."""
        if spec.get("stomped") == "flip":  # a Galoomba: on its back once stomped
            # (a Mechakoopa: knocked flat, key turning)
            frames["flipped"] = frames.get("knocked") or upside_down(frames["walk"])
            if "flash" in frames:  # (a Bob-omb's fuse running out, on its back)
                frames["flash_flipped"] = upside_down(frames["flash"])
        if (spec.get("stomped") in ("flip", "shrink") or spec.get("spin")) and self.smoke:
            frames["puff"] = self.smoke  # what a spin jump leaves of it
        if spec.get("shot") and self.smoke:
            frames["smoke"] = self.smoke  # what a thrown thing leaves where it hits
        # the rest of its entry the enemy itself needs
        frames["_spec"] = {k: v for k, v in spec.items() if k not in NOT_SPEC}
        return frames

    def _load_casts(self, cast, characters):
        """Each game has its own Mario and Luigi, named in its entry; SMB1's are the config's."""
        every = load_cast(characters)
        self.looks = cast or list(every.values())  # (none of the config's here: anyone who is)
        self.casts = {}
        for game, entry in (self.games or {"SMB1": {}}).items():
            names = entry.get("cast")
            self.casts[game] = [every[n] for n in names if n in every] if names else self.looks

    # --- the levels and their scenes ---------------------------------------------------

    def _load_levels(self, data, scenes_file, games):
        levels = data["levels"]
        if games:
            levels = [lv for lv in levels if lv.get("game", "SMB1") in games] or levels
        art = self._built_scenes(scenes_file)
        self.levels = []
        for level in levels:
            stages = [self._stage(level, piece, art) for piece in level["pieces"]]
            stages = [stage for stage in stages if stage]
            if stages:
                self.levels.append(self._level(level, stages))

    def _built_scenes(self, scenes_file):
        """Each built scene's pictures, by (level, x, top). One whose sheets aren't here isn't
        in it (it's cut from its level map instead, if that's here)."""
        if not scenes_file.exists():
            return {}
        data = json.loads(scenes_file.read_text())
        donut_tiles = {
            tuple(c) for entry in self.games.values() for c in entry.get("donut_tiles", [])
        }
        art = {}
        for sc in data["scenes"]:
            try:
                art[sc["level"], sc["x"], sc["top"]] = scene_art(
                    sc, data, self.catalog.sheet, donut_tiles
                )
            except MissingSheet:
                continue
        return art

    def _level(self, level, stages):
        """A level of mario.json, with its scenes."""
        game, group = level.get("game", "SMB1"), self.level_catalog.group_id(level)
        wading = level.get("surface") is not None or bool(level.get("waterfall"))
        seabed = bool(level.get("underwater")) and not wading
        return Level(
            name=level.get("name", ""),
            game=game,
            sheet=level["sheet"],
            stages=stages,
            group=group,
            enemies=self._who_comes(
                level, {}, game, group, None if level.get("floating") else seabed
            ),
            adds=dict(level.get("enemies", {})),
            held=list(level.get("no_enemies", ())),
            one_of=level.get("one_of") or [],
            indoor_colors=level.get("indoor", "underground"),
        )

    def _stage(self, level, piece, built):
        """A scene of a level: its piece in mario.json, [x, walk from, walk to, (top, (its own
        settings))]. None if its tiles and its level map are both missing."""
        x, lo, hi, *row = piece
        top = row[0] if row else level["top"]
        opts = row[1] if len(row) > 1 else {}
        # what it's like: its own, else its area's (a place drawn on the map: levels.py), else its level's
        facts = self.level_catalog.facts(level, x, top, opts)
        area = facts["area"] or {}
        night = bool(facts["night"])
        sky = tuple(facts["sky"])
        art = built.get((level["name"], x, top)) or self._off_the_map(level, x, top, sky)
        if art is None:
            self.missing["scenes"].append(f"{level.get('name')} at {x}, {top}")
            return None
        underwater = art["underwater"]
        if "underwater" in area and "underwater" not in opts:  # (an area drawn since the build)
            underwater = bool(area["underwater"])
        if "indoor" in area:  # an area says it's closed in or open
            indoor = bool(area["indoor"])
        elif "full" in art:
            indoor = art["full"] and not night
        else:
            # a black background (underground, castle), not just no sky in view (a big hill can
            # fill a scene)
            indoor = (art["dark"] or underwater) and not night
        # what's underfoot and round him: each the scene's own, else its level's
        around = {
            k: opts.get(k, level.get(k))
            for k in ("surface", "waterfall", "ice", "outlines", "belt")
        }
        ice = around["ice"]
        if ice is None and facts["slippery"]:
            ice = True
        floating, tide = bool(level.get("floating")), opts.get("tide")
        hi, floor_end = self._floor(lo, hi, art.get("floor"))
        stage = Stage(
            level_name=level.get("name", ""),
            x=x,
            top=top,
            lo=lo,
            hi=hi,
            floor_end=floor_end,
            image=Sprite.from_image(self._with_props(art["image"], opts.get("props", []))),
            sky=sky,
            backdrop=art.get("backdrop"),
            steps=art.get("steps"),
            overlay=art.get("overlay"),
            drift=art.get("drift"),
            indoor=indoor,
            night=night,
            dark=art.get("dark", False),
            outlines=around["outlines"],
            # (picked as a row of a 32 px tall panel)
            surface=None if around["surface"] is None else around["surface"] + ABOVE,
            waterfall=bool(around["waterfall"]),
            floating=floating,
            # (the map y of the water's highest and lowest: floating.py)
            tide=(
                sorted(round(v) for v in tide)
                if floating and isinstance(tide, list) and len(tide) == 2
                else None
            ),
            ice=ice if ice is True else [tuple(s) for s in ice] if ice else None,
            belt=around["belt"] or 0,
            donuts=art.get("donuts", []),
            pipes=level.get("pipes", []),
            exits=level.get("exits", []),
            nets=level.get("nets", []),
            grinder_line=level.get("grinder_line"),
            group=facts["group"],
            # (for the studio)
            adds={**level.get("enemies", {}), **opts.get("enemies", {})},
            held=[*level.get("no_enemies", ()), *opts.get("no_enemies", ())],
        )
        stage.underwater = bool(underwater) or stage.wading
        stage.enemies = self._who_comes(
            level,
            opts,
            level.get("game", "SMB1"),
            stage.group,
            None if floating else stage.seabed,
            wading=stage.wading,
        )
        return stage

    def _off_the_map(self, level, x, top, sky):
        """A scene that isn't built (saved since the last build, or its tileset isn't here), cut
        from its level map: as tiles.scene_art has one, and "full" if no sky shows in the 32 rows it
        was picked by. The panel's rows over the map, or over an SMB1 map's own band (the room it's
        in), are sky, or black in a full one. None if the map isn't here either (the Pi doesn't get
        them)."""
        if not self.catalog.has(level["sheet"]):
            return None
        band = top // SMB1_BAND * SMB1_BAND if level.get("game", "SMB1") == "SMB1" else 0
        above = min(ABOVE, top - band)
        level_map = self.catalog.sheet(level["sheet"])
        img = level_map.crop((x, top - above, x + W, top + LEAST_H))
        data = [(0, 0, 0, 0) if p[:3] == sky else p for p in img.getdata()]
        img.putdata(data)
        picked = [p for n, p in enumerate(data[above * W :]) if n % W < LEAST_W]
        full = all(p[3] for p in picked)
        if above < ABOVE:
            whole = Image.new("RGBA", (W, H), (0, 0, 0, 255 if full else 0))
            whole.paste(img, (0, ABOVE - above))
            img = whole
        return {
            "image": img,
            "underwater": sum(p[:3] == WATER for p in picked) > LEAST_W * LEAST_H // 4,
            "full": full,
        }

    def _floor(self, lo, hi, floor):
        """(how far right he walks, where the floor ends or None) on this panel. A scene says how far
        in its own 64 px; where that's all the way and the panel's wider, the build found how the
        map's floor goes on (scenes.json's "floor": [px of it like the scene's own and clear, px
        till it ends or None], from the 64th)."""
        if not WIDER or hi < LEAST_W - HERO_W or not floor:
            return hi, None
        clear, ends = floor
        if ends is not None and ends >= WIDER:
            ends = None
        walk = min(LEAST_W + clear - FEET[1], W - HERO_W)
        return max(hi, walk), None if ends is None else LEAST_W + ends

    def _with_props(self, img, props):
        """A scene's picture with its props drawn in, [[name, x, y], ...] from its "top" (those that
        are here)."""
        here = [(self.props[name], x, y) for name, x, y in props if self.props.get(name)]
        if here:
            img = img.copy()
            for prop, x, y in here:
                img.paste(prop, (x, y + ABOVE), prop)
        return img

    # --- who comes in -------------------------------------------------------------------

    def _who_comes(self, level, opts, game, group, sea, wading=False):
        """The enemies of a scene (opts: its own settings, {} for the level): its group's
        pool, cut to the water here (sea: True a seabed, False dry or wading; None, no cut:
        a floating level) and, where he's wading, to what he can get past (_too_spiky), then
        its level's and its own "enemies" added (the same kind: that weight instead), less
        their "no_enemies". Only the pool is cut: what a level or a scene lists is its own
        say. With no group and no "enemies", a Goomba."""
        pool = {
            k: w
            for k, w in self.level_catalog.pool(game, group).items()
            if k in self.enemy_kinds
            and (sea is None or self._swims(k) == sea)
            and not (wading and self._too_spiky(k, game))
        }
        wanted = {**pool, **level.get("enemies", {}), **opts.get("enemies", {})}
        for kind in (*level.get("no_enemies", ()), *opts.get("no_enemies", ())):
            wanted.pop(kind, None)
        if not wanted and not group and "enemies" not in level:
            wanted = {"smb1_goomba": 1}
        return self._here(wanted, game)

    def _here(self, wanted, game):
        """This enemy mix less what isn't here. If none of it is: whoever's on foot
        from the same game, else from any game, else whatever's here, evenly."""
        here = {k: w for k, w in wanted.items() if k in self.enemy_kinds}
        if here or not self.enemy_kinds:
            return here
        same = [k for k in self.enemy_kinds if self.catalog[k].game == game]
        return dict.fromkeys(
            self._on_foot(same) or self._on_foot(self.enemy_kinds) or same or self.enemy_kinds, 1
        )

    def _on_foot(self, kinds):
        return [k for k in kinds if self.enemy_kinds[k].cls.ON_FOOT]

    def _swims(self, kind):
        """Whether it swims (a flag of its class or its entry): only a seabed has it, and nothing else does."""
        enemy = self.enemy_kinds[kind]
        return bool(enemy.cls.setting_in(enemy.frames, tuning(self.catalog[kind].game), "swims"))

    def _too_spiky(self, kind, game):
        """Whether he can't get past it wading: it can't be stomped, his game has no spin jump
        (SMB3), and a hop out of the water and back is too slow to carry him clean over it."""
        return bool(self.enemy_kinds[kind].spec.get("spiky")) and "spin" not in tuning(game).MOVES

    # --- what isn't here ----------------------------------------------------------------

    def _report(self):
        """Log what was left out; NotEnough if what's here doesn't make a scene."""
        for what, names in self.missing.items():
            if names:
                log.info(
                    "%d %s left out, no %s for them: %s",
                    len(names),
                    what,
                    "tiles or map" if what == "scenes" else "sheet",
                    ", ".join(names[:5]) + (", ..." if len(names) > 5 else ""),
                )
        lacking = [
            what
            for what, have in (
                ("a level", self.levels),
                ("a hero", self.looks),
                ("an enemy", self.enemy_kinds),
            )
            if not have
        ]
        if lacking:
            raise NotEnough("no sheets here for " + " or ".join(lacking))
