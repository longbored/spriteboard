"""What the board shows, loaded from mario.json, scenes.json, the level catalog and the sheets.
Every sheet is optional: what's missing is left out (NotEnough if no level, hero or enemy is
left)."""

import json
import logging
import math
from collections import Counter
from typing import NamedTuple

from PIL import Image

from .. import font
from ..catalog import VARIANTS, Catalog, game_of
from ..panel import LEAST_H, LEAST_W
from ..scene import ABOVE, WIDER, H, W
from ..sheets import SPRITES_DIR, MissingSheet, _cut, load_cast, load_theme, recolor
from ..sprites import Sprite, keyed_pixels, pixels
from .common import FEET, HERO_W
from .enemies import enemy_class
from .games import local_overrides, repo_overrides, tuning, use_overrides
from .levels import FILLER, LevelCatalog, known_marks, rows_above
from .scene_sets import (
    TILE,
    foot_top,
    from_foot,
    levels_for,
    piece_parts,
    piece_walk,
    snap_tile,
    walk_hi,
)
from .stage import Level, Stage
from .tiles import scene_art, water_band

log = logging.getLogger(__name__)

THEME_FILE = SPRITES_DIR / "mario.json"
SCENES_FILE = "scenes.json"
WATER = (32, 56, 236)  # underwater background on the maps
SMB1_BAND = 240  # SMB1's maps stack bands this tall, each a room of its own
# an enemy's theme entry keys that aren't its settings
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
# SMB3's dark areas load a sprite palette with dark teal ($0C) for black ($0F), so enemies'
# outlines don't vanish: a scene with "outlines": "teal" draws its SMB3 enemies so
OUTLINE_BLACK, OUTLINE_TEAL = (0, 0, 0), (0, 64, 77)


class NotEnough(Exception):
    """The sheets here don't make up a scene."""


class EnemyKind(NamedTuple):
    frames: dict  # {name: Sprite or [Sprite, ...]}, and "_spec": its settings
    variants: dict  # its frames in other colors: {"underground", "castle", "teal": frames}
    faces_left: bool
    behavior: str

    @property
    def spec(self):
        return self.frames["_spec"]

    @property
    def cls(self):
        return enemy_class(self.behavior, self.frames)


def recolored(frames, old, new):

    def one(s):
        img = s.image.copy()
        img.putdata([new + p[3:] if p[:3] == old and p[3] else p for p in pixels(img)])
        return Sprite.from_image(img)

    return {k: [one(s) for s in v] if isinstance(v, list) else one(v) for k, v in frames.items()}


def in_colors_of(scene, x, y, steps):
    """Pictures of something a scene shows the first of at (x, y), in the scene's colors (a
    swivel door's frame is its castle's)."""
    first, seen = steps[0].image, {}
    for px in range(max(x, 0), min(x + first.width, scene.width)):
        for py in range(max(y, 0), min(y + first.height, scene.height)):
            was, now = first.getpixel((px - x, py - y)), scene.getpixel((px, py))
            if was[3] and now[3] and any(was[:3]):
                seen.setdefault(was[:3], Counter())[now[:3]] += 1
    pairs = [(was, now.most_common(1)[0][0]) for was, now in seen.items()]
    return [Sprite.from_image(recolor(s.image, pairs)) for s in steps]


def upside_down(sprites):
    return [Sprite.from_image(s.image.transpose(Image.FLIP_TOP_BOTTOM)) for s in sprites]


class Theme:
    def __init__(self, cast, theme_file=THEME_FILE, games=None, level_files=None):
        """cast: SMB1's heroes (the config's "cast"); the other games' are named in the theme.
        games: only these games' levels; all if None. level_files: (the example's, yours) of the
        level catalog."""
        data = load_theme(theme_file)
        use_overrides(repo_overrides(data), local_overrides())
        self.games = data.get("games", {})
        self.catalog = Catalog(theme_file.parent)
        self.level_catalog = LevelCatalog(*level_files) if level_files else LevelCatalog()
        self.missing = {"enemies": [], "scenes": [], "extras": []}

        self._load_extras(data)
        self._load_enemies()
        self._load_casts(cast, theme_file.parent / "characters.json")
        self._load_levels(data, theme_file.parent / SCENES_FILE, games)
        # chaos: the games a hero or an enemy can come from
        self.games_here = sorted({level.game for level in self.levels})
        self._mix_games()

        self.shuffle = data.get("order", "shuffle") == "shuffle"
        self.piece_seconds = data.get("piece_minutes", 3) * 60
        self.enemy_every = data.get("enemy_every", [15, 45])
        # by place in the cast (Mario first)
        self.cast_weights = data.get("cast_weights", [1])
        self._report()

    # --- what's asked of it ----------------------------------------------------------

    def cast_of(self, game):
        return self.casts.get(game) or self.looks

    def bubble(self, game):
        return self.bubbles.get(game, self.any_bubble)

    def water_band(self, game):
        """(steps, seconds a step)"""
        return self.water_bands.get(game, self.flat_water)

    def oneup_for(self, game, where=None):
        """where: None (overground), "underground" (castle too) or "underwater"."""
        one = self.oneups.get(game, self.any_oneup)
        if one is None:
            return None
        if one["game"] != game:  # SMB3 borrows SMB1's: as it is
            return dict(one, looks={})
        return dict(one, frames=one["looks"].get(where, one["frames"]))

    def use_enemy(self, kind, spec):
        """For the studio's replay of an enemy being edited."""
        self.catalog.put(kind, "enemy", spec)
        self.enemy_kinds[kind] = self._enemy(kind)

    # --- the 1-up, the star, the water's and the clock's ------------------------------

    def _optional(self, what, make, default=None):
        try:
            return make()
        except MissingSheet:
            self.missing["extras"].append(what)
            return default

    def _of_theme(self, data, key, make, default=None):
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
        return _cut(self.catalog.source(spec), box, size, spec.get("transparent"))

    def _load_extras(self, data):
        self.smoke = self._of_theme(
            data,
            "smoke",
            lambda spec: [self._cell(spec, o, spec["size"]) for o in spec["frames"]],
            [],
        )
        self.any_oneup = self._of_theme(data, "oneup", self._oneup)
        # a game's is the theme's with its own say, but not another sheet's colors
        base = {
            k: v for k, v in data.get("oneup", {}).items() if k not in ("underground", "underwater")
        }
        self.oneups = self._by_game("oneup", lambda spec: self._oneup({**base, **spec}))
        self.any_bubble = self._of_theme(data, "bubble", self._one_frame)
        self.bubbles = self._by_game("bubble", self._one_frame)
        self.stars = self._by_game("star", self._star)
        # puffs (SMB3's poof) go to the enemies as their "poof"
        self.splashes = self._by_game("splash", self._steps)
        self.sprays = self._by_game("spray", self._steps)
        self.puffs = self._by_game("puff", self._steps)
        self.ghost_doors = self._by_game("ghost_door", self._cells)
        self.net_doors = self._by_game("net_door", self._cells)
        self.water_bands = self._by_game(
            "floating_water", lambda spec: water_band(spec, self.catalog.source(spec))
        )
        self.flat_water = water_band(None, None)
        for game, cells in self._by_game("digits", self._digits).items():
            spec = self.games[game]["digits"]
            font.add_hud(game.lower(), cells, spec["fill"], spec.get("outline"))
        # sprites in the game that its tiles leave out: a scene's "props"
        self.props = {
            name: self._optional(f"{name} prop", lambda s=spec: self._one_frame(s).get())
            for name, spec in data.get("props", {}).items()
            if not name.startswith("_")
        }

    def _one_frame(self, spec):
        return self._cell(spec, spec["frame"])

    def _cells(self, spec):
        return [self._cell(spec, f) for f in spec["frames"]]

    def _steps(self, spec):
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
            "looks": {
                where: {"walk": [self._cell(spec, spec[where], spec["size"])]}
                for where in ("underground", "underwater")
                if where in spec
            },
            "game": game_of(spec["sheet"]),
            "spec": spec,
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
        catalog, spec = self.catalog, self.catalog[kind].spec
        frames = self._finished(catalog.frames(kind), spec)
        variants = {v: self._finished(catalog.frames(kind, v), spec) for v in VARIANTS if v in spec}
        if catalog[kind].game == "SMB3":
            variants["teal"] = self._finished(
                recolored(catalog.frames(kind), OUTLINE_BLACK, OUTLINE_TEAL), spec
            )
        for f in (frames, *variants.values()):
            f["_game"] = catalog[kind].game  # it keeps its own game's speeds, wherever it is
        return EnemyKind(
            frames, variants, spec.get("faces") == "left", spec.get("behavior", "walk")
        )

    def _finished(self, frames, spec):
        if spec.get("stomped") == "flip":  # Galoomba on its back; Mechakoopa knocked flat
            frames["flipped"] = frames.get("knocked") or upside_down(frames["walk"])
            if "flash" in frames:
                frames["flash_flipped"] = upside_down(frames["flash"])
        if (spec.get("stomped") in ("flip", "shrink") or spec.get("spin")) and self.smoke:
            frames["puff"] = self.smoke
        if spec.get("shot") and self.smoke:
            frames["smoke"] = self.smoke
        frames["_spec"] = {k: v for k, v in spec.items() if k not in NOT_SPEC}
        return frames

    def _load_casts(self, cast, characters):
        every = load_cast(characters)
        self.looks = cast or list(every.values())
        self.casts = {}
        for game, entry in (self.games or {"SMB1": {}}).items():
            names = entry.get("cast")
            self.casts[game] = [every[n] for n in names if n in every] if names else self.looks

    # --- the levels and their scenes ---------------------------------------------------

    def _load_levels(self, data, scenes_file, games):
        levels, (self.pick_w, self.pick_h), larger = levels_for(data, W, H)
        # the size its scenes were built at: this one's, or the larger set's it's cropped from
        self.built_at = larger or (self.pick_w, self.pick_h)
        if games:
            levels = [lv for lv in levels if lv.get("game", "SMB1") in games] or levels
        art = self._built_scenes(scenes_file)
        self.known_marks = known_marks()
        self.levels = []
        for level in levels:
            stages = [self._stage(level, piece, art) for piece in level["pieces"]]
            stages = [stage for stage in stages if stage]
            if stages:
                self.levels.append(self._level(level, stages))

    def _built_scenes(self, scenes_file):
        """By (level, x, foot_top, the size it was picked at). A scene whose sheets aren't here is
        cut from its level map instead, if that's here."""
        if not scenes_file.exists():
            return {}
        data = json.loads(scenes_file.read_text())
        donut_tiles = {
            tuple(c) for entry in self.games.values() for c in entry.get("donut_tiles", [])
        }
        art = {}
        for sc in data["scenes"]:
            pick = tuple(sc.get("pick") or (LEAST_W, LEAST_H))
            if pick not in (self.built_at, (LEAST_W, LEAST_H)):
                continue
            sc = from_foot(sc)
            try:
                art[sc["level"], sc["x"], sc["top"], pick] = scene_art(
                    sc, data, self.catalog.sheet, donut_tiles
                )
            except MissingSheet:
                continue
        return art

    def _level(self, level, stages):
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

    def _marks(self, level, opts, kind):
        """The map's, and any the level adds, less those the scene turns off."""
        marks = [*self.known_marks.get(level["sheet"], {}).get(kind, ()), *level.get(kind, ())]
        return [m for m in marks if m not in opts.get("off", {}).get(kind, ())]

    def _stage(self, level, piece, built):
        """piece: [x, walk from, walk to, (top, (its own settings))]. Walk is 16 px tiles."""
        x, lo, hi, top, opts = piece_parts(piece, level["top"])
        pick_w = getattr(self, "pick_w", LEAST_W)
        tiles = piece_walk(piece, pick_w, level["top"])
        lo, hi = tiles[0], tiles[-1]
        facts = self.level_catalog.facts(level, x, top, opts)
        area = facts["area"] or {}
        night = bool(facts["night"])
        sky = tuple(facts["sky"])
        pick_h = getattr(self, "pick_h", LEAST_H)
        top = foot_top(top, pick_h)  # (from here on, as if picked on a 32 px panel)
        pick = getattr(self, "built_at", (LEAST_W, LEAST_H))
        art = (
            built.get((level["name"], x, top, pick))
            or built.get((level["name"], x, top, (LEAST_W, LEAST_H)))
            or self._off_the_map(level, x, top, sky)
        )
        if art is None:
            self.missing["scenes"].append(f"{level.get('name')} at {x}, {top}")
            return None
        underwater = art["underwater"]
        if "underwater" in area and "underwater" not in opts:
            underwater = bool(area["underwater"])
        if "indoor" in area:
            indoor = bool(area["indoor"])
        elif "full" in art:
            indoor = art["full"] and not night
        else:
            # a black background, not just no sky in view (a big hill can fill a scene)
            indoor = (art["dark"] or underwater) and not night
        around = {
            k: opts.get(k, level.get(k))
            for k in ("surface", "waterfall", "ice", "outlines", "belt")
        }
        ice = around["ice"]
        if ice is None and facts["slippery"]:
            ice = True
        floating, tide = bool(level.get("floating")), opts.get("tide")
        props = [[name, px, py - foot_top(0, pick_h)] for name, px, py in opts.get("props", [])]
        if pick_w == W and pick_h == H:
            hi, floor_end = min(hi, walk_hi(W)), None
        else:
            hi, floor_end = self._floor(lo, hi, art.get("floor"))
            # a wider panel may carry the 64 px floor on to the right
            extra = snap_tile(hi, W)
            if extra > tiles[-1]:
                tiles = [*tiles, *range(tiles[-1] + TILE, extra + 1, TILE)]
                hi = tiles[-1]
        exits, nets, lines = (self._marks(level, opts, kind) for kind in ("exits", "nets", "lines"))
        stage = Stage(
            level_name=level.get("name", ""),
            x=x,
            top=top,
            lo=lo,
            hi=hi,
            walk=tuple(tiles),
            floor_end=floor_end,
            pick_w=pick_w,
            pick_h=pick_h,
            image=Sprite.from_image(self._with_props(art["image"], props)),
            sky=sky,
            backdrop=art.get("backdrop"),
            steps=art.get("steps"),
            overlay=art.get("overlay"),
            drift=art.get("drift"),
            drift_adds=art.get("drift_adds", False),
            drift_start=opts.get("drift"),
            see_through=art.get("see_through", False),
            indoor=indoor,
            night=night,
            dark=art.get("dark", False),
            outlines=around["outlines"],
            # 32 px picks store the row of that panel; a taller pick stores its own row
            surface=None
            if around["surface"] is None
            else around["surface"] + (ABOVE if pick_h == LEAST_H else 0),
            waterfall=bool(around["waterfall"]),
            floating=floating,
            tide=(
                sorted(round(v) for v in tide)
                if floating and isinstance(tide, list) and len(tide) == 2
                else None
            ),
            ice=ice if ice is True else [tuple(s) for s in ice] if ice else None,
            belt=around["belt"] or 0,
            donuts=art.get("donuts", []),
            pipes=[[x, y] for kind, x, y in exits if kind == "boss_pipe"],
            exits=[e for e in exits if e[0] != "boss_pipe"],
            # (its picture stays when a scene has it turned off)
            ghost_doors=[
                [x, y] for k, x, y in self._marks(level, {}, "exits") if k == "ghost_door"
            ],
            nets=nets,
            net_doors=[
                (door_x + 4 - x, door_y + 4 - top + ABOVE)
                for door_x, door_y in self._marks(level, opts, "net_doors")
            ],
            lines=lines,
            group=facts["group"],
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
        return self._all_net(stage, level.get("game", "SMB1")) if stage.climb else stage

    def _all_net(self, stage, game):
        """A scene with no floor, only net: what climbs comes there, and only whoever has the
        frames for it. None if nobody does."""
        if not any(look.climb for look in self.cast_of(game)):
            self.missing["scenes"].append(f"{stage.level_name} at {stage.x}, {stage.top}")
            return None
        climbers = {k for k, e in self.enemy_kinds.items() if e.cls.on_net}
        own = {k: w for k, w in stage.enemies.items() if k in climbers}
        stage.enemies = own or dict.fromkeys(
            [k for k in climbers if self.catalog[k].game == game], 1
        )
        steps = self.net_doors.get(game)
        stage.net_doors = [
            (x, y, in_colors_of(stage.image.image, x, y, steps))
            for x, y in stage.net_doors
            if steps
        ]
        return stage

    def _off_the_map(self, level, x, top, sky):
        """A scene that isn't built (saved since the last build, or its tileset isn't here), cut
        from its level map, "full" if no sky shows in the 32 rows it was picked by. Rows above
        the map, or above its room (an SMB1 map's band, or up to an SMB3 map's gray), are sky, or
        black if full. All of a larger pick is its own. None if the map isn't here either (the Pi doesn't get them), or is another
        drawing."""
        if not self.catalog.has(level["sheet"]) or self.level_catalog.redrawn(level):
            return None
        band = top // SMB1_BAND * SMB1_BAND if level.get("game", "SMB1") == "SMB1" else 0
        larger = getattr(self, "pick_h", LEAST_H) > LEAST_H
        above = ABOVE if larger else min(ABOVE, top - band)
        level_map = self.catalog.sheet(level["sheet"])
        nothing = {sky}
        if level.get("game") == "SMB3":
            if not larger:
                above = rows_above(level_map.convert("RGB"), x, top, above)
            nothing.add(FILLER)
        img = level_map.crop((x, top - above, x + W, top + LEAST_H))
        data = keyed_pixels(img, nothing)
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
        """(how far right he walks, where the floor ends or None). A scene says how far in its own
        64 px; where that's all the way and the panel's wider, scenes.json's "floor" is [px of it
        like the scene's own and clear, px till it ends or None], from the 64th."""
        if not WIDER or hi < LEAST_W - HERO_W or not floor:
            return hi, None
        clear, ends = floor
        if ends is not None and ends >= WIDER:
            ends = None
        walk = min(LEAST_W + clear - FEET[1], W - HERO_W)
        return max(hi, walk), None if ends is None else LEAST_W + ends

    def _with_props(self, img, props):
        here = [(self.props[name], x, y) for name, x, y in props if self.props.get(name)]
        if here:
            img = img.copy()
            for prop, x, y in here:
                img.paste(prop, (x, y + ABOVE), prop)
        return img

    # --- who comes in -------------------------------------------------------------------

    def _who_comes(self, level, opts, game, group, sea, wading=False):
        """The scene's enemies (opts: its own settings, {} for the level): its group's pool, cut to
        the water here (sea: True a seabed, False dry or wading; None, no cut: a floating level)
        and, wading, to what he can get past, then its level's and its own "enemies" added (that
        weight instead), less their "no_enemies". With no group and no "enemies", a Goomba."""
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
        return self._here(wanted, game, sea)

    def _mix_games(self):
        """Each scene's chaos_enemies: an enemy from each of the games alike, its own game's as
        the scene has them, the others' from all their groups; what swims only on a seabed, what
        climbs only on a net, and nothing spiky where he wades (his game may have no spin jump)."""
        every = {
            game: {
                k: w
                for gid in self.level_catalog.games.get(game, {}).get("groups", {})
                for k, w in self.level_catalog.pool(game, gid).items()
                if k in self.enemy_kinds and self.catalog[k].game == game
            }
            for game in self.games_here
        }
        for level in self.levels:
            for stage in level.stages:
                mixes = []
                for game in self.games_here:
                    mix = stage.enemies if game == level.game else every[game]
                    mix = {k: w for k, w in mix.items() if self._fits(k, stage, game == level.game)}
                    if game != level.game and stage.climb and not mix:
                        mix = {k: 1 for k in self.enemy_kinds if self._climbs(k, game)}
                    if mix:
                        mixes.append(mix)
                stage.chaos_enemies = {}
                for mix in mixes:  # each game alike
                    total = sum(mix.values())
                    for k, w in mix.items():
                        stage.chaos_enemies[k] = stage.chaos_enemies.get(k, 0) + w / total
                stage.chaos_enemies = stage.chaos_enemies or dict(stage.enemies)

    def _climbs(self, kind, game):
        return self.catalog[kind].game == game and self.enemy_kinds[kind].cls.on_net

    def _fits(self, kind, stage, own):
        """Whether an enemy can come to this scene with chaos on (own: of the scene's own mix)."""
        enemy = self.enemy_kinds[kind]
        if stage.wading and enemy.spec.get("spiky"):
            return False
        if own:
            return True
        if stage.donuts and enemy.behavior == "overhead":
            return False  # (he'd duck it, but on donut lifts he has to keep hopping off them)
        if enemy.cls.runs_from and stage.ground != (-math.inf, math.inf):
            return False  # he has to be able to run off either side
        if bool(stage.climb) != bool(self.enemy_kinds[kind].cls.on_net):
            return False
        return stage.floating or self._swims(kind) == stage.seabed

    def _here(self, wanted, game, sea=None):
        """This mix less what isn't here; if none is, what swims in the same game under water (sea),
        else whoever's on foot from it, else from any game, else whatever's here."""
        here = {k: w for k, w in wanted.items() if k in self.enemy_kinds}
        if here or not self.enemy_kinds:
            return here
        same = [k for k in self.enemy_kinds if self.catalog[k].game == game]
        swimmers = [k for k in same if self._swims(k)] if sea else []
        return dict.fromkeys(
            swimmers
            or self._on_foot(same)
            or self._on_foot(self.enemy_kinds)
            or same
            or self.enemy_kinds,
            1,
        )

    def _on_foot(self, kinds):
        return [k for k in kinds if self.enemy_kinds[k].cls.ON_FOOT]

    def _swims(self, kind):
        """Whether it swims (a flag of its class or its entry): only a seabed has it, and nothing
        else does."""
        enemy = self.enemy_kinds[kind]
        return bool(enemy.cls.setting_in(enemy.frames, tuning(self.catalog[kind].game), "swims"))

    def _too_spiky(self, kind, game):
        """He can't get past it wading: it can't be stomped, his game has no spin jump (SMB3), and a
        hop out of the water and back is too slow to clear it."""
        return bool(self.enemy_kinds[kind].spec.get("spiky")) and "spin" not in tuning(game).MOVES

    # --- what isn't here ----------------------------------------------------------------

    def _report(self):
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
