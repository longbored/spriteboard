"""The Mario theme's scene: the levels and their scenes, sending enemies in, the
minute sync, and moving on from scene to scene."""
import json
import logging
import math
import random
from datetime import timedelta
from pathlib import Path

from PIL import Image

from ..scene import GROUND_Y, SKY, Scene, W, H, clamp
from ..sheets import SPRITES_DIR, _cut, load_cast
from ..sprites import Sprite
from .common import *  # noqa: F401,F403
from .enemies import make_enemy
from .hero import Hero
from .planners import *  # noqa: F401,F403

log = logging.getLogger(__name__)

THEME_FILE = SPRITES_DIR / "mario.json"
SCENES_FILE = SPRITES_DIR / "scenes.json"     # the scenes as tiles (tools/build_scenes.py)
TILE_CLEAR = (148, 148, 255)                  # see-through pixels on the tileset

# The 1-1 daytime sky is one flat blue; use it for our day sky too.
MARIO_SKY = dict(SKY, day=((92, 148, 252), (92, 148, 252)))


class MarioScene(Scene):
    SKY_PALETTE = MARIO_SKY

    def __init__(self, cast, theme_file=THEME_FILE, playlist_file=None, games=None, **kw):
        """playlist_file: where to keep the shuffled run through the scenes, so a
        restart carries on with it instead of starting a fresh shuffle.
        games: only these games' levels (["SMW"]); all of them if None."""
        super().__init__(cast=cast, **kw)
        self.base_clock_size = self.clock_size
        theme = json.loads(theme_file.read_text())
        if games:
            theme["levels"] = [lv for lv in theme["levels"] if lv.get("game", "SMB1") in games] or theme["levels"]
        folder = theme_file.parent
        sheets = {}

        def sheet(name):
            if name not in sheets:
                sheets[name] = Image.open(folder / name).convert("RGBA")
            return sheets[name]

        smoke = []                       # SMW's puff of smoke, for a spin-jumped Galoomba
        if "smoke" in theme:
            spec = theme["smoke"]
            smoke = [_cut(sheet(spec["sheet"]), o, spec["size"], spec.get("transparent")) for o in spec["frames"]]
        self.enemy_kinds = {}
        for kind, spec in theme["enemies"].items():
            src, size, key = sheet(spec["sheet"]), spec["size"], spec.get("transparent")

            def cut_frames(origins_by_name):
                return {name: ([_cut(src, o, size, key) for o in origins]
                               if isinstance(origins[0], list) else _cut(src, origins, size, key))
                        for name, origins in origins_by_name.items()}
            def finish(frames):
                if spec.get("stomped") == "flip":   # a Galoomba: on its back once stomped
                    frames["flipped"] = frames.get("knocked") or [     # (a Mechakoopa: knocked flat, key turning)
                        Sprite.from_image(f.image.transpose(Image.FLIP_TOP_BOTTOM)) for f in frames["walk"]]
                if (spec.get("stomped") in ("flip", "shrink") or spec.get("spin")) and smoke:
                    frames["puff"] = smoke          # what a spin jump leaves of it
                # the rest of its entry the enemy itself needs
                frames["_spec"] = {k: v for k, v in spec.items()
                                   if k in ("explodes", "spiky", "shot", "speed", "bob", "followers", "lag", "daze", "accel", "catches", "wingless", "stomped")}
                return frames
            frames = finish(cut_frames(spec["frames"]))
            # its colours indoors (SMB1's underground Goombas...): the same enemy otherwise
            variants = {v: finish(cut_frames(spec[v])) for v in ("underground", "castle") if v in spec}
            self.enemy_kinds[kind] = (frames, variants, spec.get("faces") == "left",
                                      spec.get("behaviour", "walk"))

        built, self.drifts = {}, {}
        scenes_file = theme_file.parent / SCENES_FILE.name
        if scenes_file.exists():                     # scenes built from the tileset
            data = json.loads(scenes_file.read_text())
            for sc in data["scenes"]:
                key = (sc["level"], sc["x"], sc["top"])
                if "image" in sc:                    # cut whole, with its own background (SMW)
                    atlas = sheet(sc["image"])
                    cut = lambda xy: atlas.crop((xy[0], xy[1], xy[0] + W, xy[1] + H))
                    built[key] = (cut(sc["fg"]), sc["underwater"], sc["background"] == "black",
                                  ([Sprite.from_image(cut(b)) for b in sc["bg"]], sc.get("fps", 0)),
                                  ([Sprite.from_image(cut(f)) for f in sc["fg_steps"]], sc["fg_fps"])
                                  if "fg_steps" in sc else None)
                    if "drift" in sc:            # a layer drifting across in front (SMW's fish)
                        band = Image.new("RGBA", (W * len(sc["drift"]), H))
                        for i, xy in enumerate(sc["drift"]):
                            band.paste(cut(xy), (i * W, 0))
                        self.drifts[key] = (Sprite.from_image(band), sc["drift_speed"] * DRIFT_SCALE)
                    continue
                tiles = sheet(sc.get("tileset") or data["tileset"])
                built[key] = (self._from_tiles(tiles, sc, sheet), sc["underwater"], sc["background"] == "black",
                              None, None)

        self.levels = []
        for level in theme["levels"]:
            night = level.get("night", False)           # black sky drawn into the scene
            pieces = []
            for x, lo, hi, *row in level["pieces"]:
                top = row[0] if row else level["top"]
                if (level["name"], x, top) in built:
                    # indoors = a black background (underground, castle), not just no sky
                    # in view (a big hill can fill a scene)
                    img, underwater, dark, backdrop, steps = built[(level["name"], x, top)]
                    indoor = (dark or underwater) and not night
                else:                                   # no tiles for it: cut from the level map
                    if not (folder / level["sheet"]).exists():
                        # a scene saved since the last build, and its map isn't here (the Pi
                        # doesn't get the stage maps): leave it out till the scenes are rebuilt
                        log.warning("no built scene or map for %s at %d, %d: skipped", level.get("name"), x, top)
                        continue
                    src, sky = sheet(level["sheet"]), tuple(level["sky"])
                    img = src.crop((x, top, x + W, top + H))
                    data = [(0, 0, 0, 0) if p[:3] == sky else p for p in img.getdata()]
                    img.putdata(data)
                    underwater = sum(p[:3] == WATER for p in data) > W * H // 4
                    indoor = all(p[3] for p in data) and not night
                    backdrop = steps = None
                # backdrop: (frames, fps) of a background layer between the sky and the scene (SMW);
                # steps: (frames, fps) of the scene itself when its tiles animate (SMW ?-blocks, coins...)
                pieces.append((Sprite.from_image(img), lo, hi, indoor, underwater, (level.get("name", ""), x, top),
                               backdrop, steps))
            if not pieces:
                continue
            self.levels.append({"name": level.get("name", ""), "pieces": pieces,
                                "game": level.get("game", "SMB1"),
                                # a level can keep its own day sky (SMB3's desert levels)
                                "palette": (dict(SKY, day=(tuple(level["day_sky"]),) * 2)
                                            if "day_sky" in level else None),
                                "enemies": level.get("enemies", {"goomba": 1}),
                                "pipes": level.get("pipes", []),          # Wendy's castle
                                "grinder_line": level.get("grinder_line"),
                                "one_of": level.get("one_of"),
                                "exits": level.get("exits", []),          # doors and pipes he can leave by
                                "slippery": level.get("slippery", False),   # ice (SMW)
                                "indoor": level.get("indoor", "underground"),
                                "night": level.get("night", False)})

        def oneup(spec):
            src, key = sheet(spec["sheet"]), spec.get("transparent")
            return {"frames": {"walk": [_cut(src, spec["frame"], spec["size"], key)]},
                    "label": _cut(src, spec["label"], None, key),
                    "chance": spec.get("chance", 0.05)}
        # the 1-up mushroom: the theme's, or a game's own ("games": {"SMW": {"oneup": ...}})
        self.oneups = {None: oneup(theme["oneup"]) if "oneup" in theme else None}
        for game, spec in theme.get("games", {}).items():
            if "oneup" in spec:
                self.oneups[game] = oneup(dict(theme.get("oneup", {}), **spec["oneup"]))
        # the star, for a game that has one ("games": {"SMW": {"star": ...}})
        self.starmen = {}
        for game, spec in theme.get("games", {}).items():
            if "star" in spec:
                st = spec["star"]
                src = sheet(st["sheet"])
                self.starmen[game] = {"frames": {"walk": [_cut(src, o, st["size"], st.get("transparent"))
                                                        for o in st["frames"]]},
                                    "chance": st.get("chance", 0.05)}
        self.to_change = 60.0        # s till the next minute change
        self.fade, self.fading_in = 0.0, False   # to black, leaving by a door or pipe
        self.popups = []             # "1UP"s floating up: [sprite, x, y, seconds left]
        self.walking_off = []            # Dry Bones back on their feet, walking off (harmless now)
        self.bubbles = []            # underwater: air from the hero, [x, y, age]
        self.bubble_timer = 1.0
        self.bubble = None
        self.game_bubbles = {}       # a game's own bubble ("games": {"SMW": {"bubble": ...}})
        if "bubble" in theme:
            spec = theme["bubble"]
            self.bubble = _cut(sheet(spec["sheet"]), spec["frame"], None, spec.get("transparent"))
        for game, gspec in theme.get("games", {}).items():
            if "bubble" in gspec:
                spec = gspec["bubble"]
                self.game_bubbles[game] = _cut(sheet(spec["sheet"]), spec["frame"], None, spec.get("transparent"))
        self.piece_seconds = theme.get("piece_minutes", 3) * 60
        self.enemy_every = theme.get("enemy_every", [15, 45])
        # Each game (SMB1, SMB3...) has its own day sky and its own Mario and Luigi.
        # SMB1's cast is the one passed in (the config's "cast"); others are named
        # in "games" and come from characters.json.
        games = theme.get("games", {"SMB1": {}})
        all_looks = load_cast(theme_file.parent / "characters.json")
        self.casts, self.palettes = {}, {}
        for game, spec in games.items():
            names = spec.get("cast")
            self.casts[game] = [all_looks[n] for n in names if n in all_looks] if names else cast
            day = tuple(spec["sky"]) if "sky" in spec else MARIO_SKY["day"][0]
            self.palettes[game] = dict(SKY, day=(day, day))
        self.looks = cast
        self.shuffle = theme.get("order", "shuffle") == "shuffle"
        # how often each member of a cast walks a scene, by place in the cast (Mario first)
        self.cast_weights = theme.get("cast_weights", [1])
        self.playlist_file = playlist_file
        self.playlist, self.seen = self._load_playlist()
        self.is_night = False        # night-sky levels only join the shuffle after dark
        self.auto = True             # False (the demo): no enemies arrive and the hero never leaves
        self.level_i = self.piece_i = self.turn = 0
        self.heading = 1             # which way the hero walked off the last scene, so on to this one
        if self.shuffle:
            self.level_i, self.piece_i = self._from_playlist()
        self.clock_pos = None       # None: the corner; else [x, y] while it floats up
        self.shown = None           # the time on the clock (it turns over on a stomp)
        self.synced = None          # the minute change an enemy has been sent in for
        self._start_piece()

    @staticmethod
    def _from_tiles(tiles, sc, sheet):
        """A 64x32 scene put together from tileset cells (see tools/build_scenes.py)."""
        rows, cols = len(sc["grid"]), len(sc["grid"][0])
        black = sc["background"] == "black"
        big = Image.new("RGBA", (cols * 16, rows * 16), (0, 0, 0, 255 if black else 0))
        for r, line in enumerate(sc["grid"]):
            for c, cell in enumerate(line):
                if cell:
                    x, y = cell[:2]
                    extra = cell[2] if len(cell) > 2 else {}
                    swap = {tuple(map(int, k.split(","))): tuple(v)
                            for k, v in extra.get("swap", {}).items()}
                    see_through = tuple(map(int, extra["clear"].split(","))) if "clear" in extra else TILE_CLEAR
                    source = sheet(extra["sheet"]) if "sheet" in extra else tiles     # (a redrawn tile)
                    tile = source.crop((x, y, x + 16, y + 16))
                    clear = [(0, 0, 0, 255 if black else 0) if p[:3] == see_through
                             else (*swap.get(p[:3], p[:3]), p[3]) for p in tile.getdata()]
                    tile.putdata(clear)
                    big.paste(tile, (c * 16, r * 16))
        return big.crop((sc["dx"], sc["dy"], sc["dx"] + W, sc["dy"] + H))

    @property
    def level(self):
        return self.levels[self.level_i]

    def _start_piece(self):
        _, lo, hi, *_ = self.level["pieces"][self.piece_i]
        game = self.level["game"]
        looks = self.casts.get(game) or self.looks
        weights = [self.cast_weights[i] if i < len(self.cast_weights) else 1 for i in range(len(looks))]
        star = getattr(getattr(self, "hero", None), "star", 0.0)    # what's left of a star carries on
        self.hero = Hero(random.choices(looks, weights)[0], lo, hi, self.heading)
        self.hero.star = star
        self.hero.swimming = bool(self.level["pieces"][self.piece_i][4] and self.hero.look.swim)
        self.hero.slippery = bool(self.level.get("slippery"))
        palette = self.level["palette"] or self.palettes.get(game, MARIO_SKY)
        if palette is not self.SKY_PALETTE:            # this game's own day sky
            self.SKY_PALETTE, self._sky_cache = palette, (None, None)
        self.enemy = None
        self.walking_off = []
        self.star_given = False
        # SMW's own HUD digits for the clock in an SMW scene
        self.clock_size = "smw" if self.level.get("game") == "SMW" else self.base_clock_size
        # A level can have groups that never meet: one is picked for the scene (Wendy or Lemmy)
        groups = self.level.get("one_of") or []
        mine = random.choice(groups) if groups else []
        self.left_out = {k for g in groups if g is not mine for k in g}
        self.enemy_timer = random.uniform(5, 10)
        self.on_piece = 0.0
        self.pending = None          # a hopper waiting for the hero to make room

    def _scene_keys(self):
        return {lv["pieces"][pi][5]: (li, pi) for li, lv in enumerate(self.levels)
                for pi in range(len(lv["pieces"]))}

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
        key = lambda lp: self.levels[lp[0]]["pieces"][lp[1]][5]
        path = Path(self.playlist_file)
        tmp = path.with_name(path.name + ".tmp")
        try:
            tmp.write_text(json.dumps({"left": [key(lp) for lp in self.playlist],
                                       "seen": [key(lp) for lp in self.seen]}))
            tmp.replace(path)
        except OSError:
            pass                                      # only means a restart reshuffles

    def _from_playlist(self):
        """The next scene from a shuffled run through every level's scenes: none
        comes round again until all the others that can be shown now have been.

        Scenes from night-sky levels wait in the run until after dark; if only
        they are left in the daytime, the rest start their next run."""
        def ok(lp):
            return self.is_night or not self.levels[lp[0]]["night"]
        if not any(ok(lp) for lp in self.playlist):
            every = [(li, pi) for li, lv in enumerate(self.levels) for pi in range(len(lv["pieces"]))]
            again = [lp for lp in every if lp not in self.playlist]
            random.shuffle(again)
            # no scene twice in a row across runs
            eligible = [i for i, lp in enumerate(again) if ok(lp)]
            if len(eligible) > 1 and again[eligible[-1]] == (self.level_i, self.piece_i):
                i, j = eligible[-1], eligible[0]
                again[i], again[j] = again[j], again[i]
            self.playlist = again + self.playlist      # drawn from the end: what was left goes first
            self.seen = set()                           # a new run (night scenes still to come aren't in it)
        i = max(i for i, lp in enumerate(self.playlist) if ok(lp))
        lp = self.playlist.pop(i)
        self.seen.add(lp)
        self._save_playlist()
        return lp

    def _next_piece(self):
        self.turn += 1
        self.heading = self.hero.exit_dir      # off the left, so on from the right (and vice versa)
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
        """This level's game's 1-up mushroom (and its "1UP"), or None."""
        return self.oneups.get(self.level.get("game", "SMB1"), self.oneups[None])

    @property
    def underwater(self):
        return self.level["pieces"][self.piece_i][4]

    def goto(self, level_i, piece_i):
        """Show this piece now, with the hero already on it (for the demo)."""
        self.level_i, self.piece_i = level_i, piece_i
        self._start_piece()
        self.hero.look = (self.casts.get(self.level["game"]) or self.looks)[0]   # always Mario here
        self.hero.x, self.hero.state, self.hero.timer = self.hero.enter_to, "idle", 2.0

    def _spawn_oneup(self, d=None):
        """A 1-up mushroom sliding in from a side (not where the hero is standing)."""
        if d is None:
            d = 1 if self.hero.x > W / 2 else -1 if self.hero.x < 20 else random.choice((-1, 1))
        x = -16 if d > 0 else W
        self.enemy = make_enemy("oneup", self.oneup["frames"], False, x, d, "item")

    def _paratroopa_plan(self, frames):
        """Where a red Paratroopa comes in from and hovers: (direction, stop) with all of it
        in view, SAFE_GAP short of him; None if neither side has room."""
        hx, w = self.hero.x, frames["walk"][0].w
        sides = [(d, hx - SAFE_GAP - w + 1 if d > 0 else hx + 16 + SAFE_GAP - 1) for d in (1, -1)]
        sides = [(d, stop) for d, stop in sides if 0 <= stop <= W - w]
        return random.choice(sides) if sides else None

    def _paratroopa(self, kind, frames, faces_left, d, stop):
        """A red Paratroopa flying in from the d side to hover at stop."""
        w = frames["walk"][0].w
        e = make_enemy(kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "fly")
        e.state, e.speed = "walk", PARA_SPEED
        e.hover = [stop, random.uniform(3, 5), 0.0]
        e.lift = e.hover[1]
        wf, _, wl, _ = self.enemy_kinds[frames["_spec"]["wingless"]]
        e.wingless = (wf, wl)
        return e

    def _exits_in_view(self):
        """The level's doors and pipes ([kind, x, width] on the stage) all in this scene."""
        px = self.level["pieces"][self.piece_i][5][1]
        return [(kind, x - px, w) for kind, x, w in self.level.get("exits", []) if 0 <= x - px and x - px + w <= W]

    @property
    def _clearing(self):
        """Something done with is still walking off (a Dry Bones back on its feet, a
        Spiny): nothing new comes in till it's gone (with the star, he's after it)."""
        return self.hero.star <= 0 and any(-o.frame.w < o.x < W for o in self.walking_off)

    @property
    def weights(self):
        """This scene's enemy mix: the level's, less any group left out of it."""
        return {k: w for k, w in self.level["enemies"].items() if k not in getattr(self, "left_out", ())}

    def _spawn(self, kind=None):
        weights = self.weights
        if (kind is None and self.oneup and not self.underwater
                and random.random() < self.oneup["chance"]):
            self._spawn_oneup()
            return
        star = self.starmen.get(self.level.get("game", "SMB1"))
        if kind is None and self.to_change < SYNC_QUIET + 10:
            # nothing that takes a while to see off (a red Paratroopa's three stomps) just before
            # the quiet spell ahead of the minute
            weights = {k: wt for k, wt in weights.items()
                       if not self.enemy_kinds[k][0]["_spec"].get("wingless")} or weights
        if kind is None and self.hero.star > 0:
            # with the star: only things on foot, for him to run into
            walkers = {k: wt for k, wt in weights.items()
                       if self.enemy_kinds[k][3] in ("walk", "bones")
                       or self.enemy_kinds[k][0]["_spec"].get("wingless")}
            weights = walkers or weights
        if (kind is None and star and not self.underwater and not self.star_given and self.hero.star <= 0
                and random.random() < star["chance"]
                and self.to_change > SYNC_QUIET + STAR_TIME + 10
                and any(self.enemy_kinds[k][3] in ("walk", "bones") for k in weights)):
            # the star, bouncing in from the side he's not at
            d = 1 if self.hero.x > W / 2 else -1
            self.enemy = make_enemy("star", star["frames"], False, -16 if d > 0 else W, d, "star")
            self.star_given = True                       # (one a scene at most)
            return
        if not weights:
            return
        kind = kind or random.choices(list(weights), list(weights.values()))[0]
        frames, variants, faces_left, behaviour = self.enemy_kinds[kind]
        if self.indoor:
            frames = variants.get(self.level["indoor"], variants.get("underground", frames))
        if behaviour == "grinder" and self._grinder_lift() is None:
            # no line for it in this scene: something else
            others = {k: w for k, w in weights.items() if self.enemy_kinds[k][3] != "grinder"}
            if not others:
                self.enemy_timer = 1.0
                return
            kind = random.choices(list(others), list(others.values()))[0]
            frames, variants, faces_left, behaviour = self.enemy_kinds[kind]
        if behaviour in ("leap", "arc", "hop", "swim", "doze", "flame", "float", "blooper", "fly", "zigzag",
                         "overhead", "bubble", "thwimp") and not frames["_spec"].get("wingless"):
            # These all happen around the hero, so only while he's standing still.
            if self.hero.state != "idle":
                self.pending = kind               # it comes once he stops
                return
            self.pending = None
            if behaviour == "leap":
                self.enemy = make_enemy(kind, frames, faces_left, self.hero.x, random.choice((-1, 1)), "leap")
                return
            h = frames["walk"][0].h
            if behaviour == "hop":
                # A bounce clean over him standing, wherever he is: he just looks up as it goes over.
                d = hop_side(self.hero.x)
                plan = plan_hops(self.hero.x, h, d, frames["walk"][0].w, art_height(self.hero.look.stand))
            elif behaviour == "doze":
                plan = plan_doze(self.hero.x, h, frames["walk"][0].w, art_height(self.hero.look.stand))
            elif behaviour == "swim":
                plan = plan_swim(self.hero.x, h, frames["_spec"].get("speed"), frames["_spec"].get("bob", 0))
            elif behaviour == "flame":
                plan = plan_flame(self.hero.x, h, frames["walk"][0].w)
            elif behaviour == "float":
                plan = plan_boo(self.hero.x, self.hero.dir)
                if plan is None:                       # his back's to a wall: turn round first
                    self.hero.face(-self.hero.dir, skid=False)
                    plan = plan_boo(self.hero.x, self.hero.dir)
            elif behaviour == "blooper":
                plan = plan_blooper(self.hero.x, h)
            elif behaviour == "fly":
                plan = plan_fly(self.hero.x, h, frames["walk"][0].w)
            elif behaviour == "zigzag":
                plan = plan_zigzag(self.hero.x, h, self.hero.low)
            elif behaviour == "overhead":
                sp = frames["_spec"]
                trail = frames.get("trail")
                plan = plan_overhead(self.hero.x, h, frames["walk"][0].w, self.hero.low, sp.get("speed", 12),
                                     sp.get("bob", 0), sp.get("followers", 0) * sp.get("lag", 0),
                                     sp.get("accel", 0), 2 * trail[0].w + 2 if trail else 0)
            elif behaviour == "bubble":
                sp = frames["_spec"]
                plan = plan_bubble(self.hero.x, h, frames["walk"][0].w, sp.get("speed", 9), sp.get("bob", 0))
            elif behaviour == "thwimp":
                plan = plan_thwimp(self.hero.x, h, self.hero.low)
            else:
                plan = plan_arc(self.hero.x, h)
            if plan is None and behaviour in ("bubble", "thwimp", "doze", "fly"):
                # These need room to one side of him (to land, settle or pop short of him):
                # standing mid-panel, he steps over towards the nearer side first.
                spot = 38.0 if self.hero.x + 8 > W / 2 else 10.0
                if abs(self.hero.x - spot) > 0.5:
                    self.hero.state, self.hero.shift_to = "shift", spot
                    self.pending = kind
                    return
            if plan is None:
                self.enemy_timer = 1.0
                return
            path, seconds, d = plan
            self.enemy = make_enemy(kind, frames, faces_left, 0, d, behaviour)
            self.enemy.follow(path, seconds)
            return
        if behaviour == "fly" and frames["_spec"].get("wingless") in self.enemy_kinds:
            # A red Paratroopa: flies in low from the side with room and hovers SAFE_GAP short of him.
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            plan = self._paratroopa_plan(frames)
            if plan is None:                             # step over towards a side first
                self.hero.state, self.hero.shift_to = "shift", (38.0 if self.hero.x + 8 > W / 2 else 10.0)
                self.pending = kind
                return
            self.enemy = self._paratroopa(kind, frames, faces_left, *plan)
            return
        if behaviour == "superkoopa":
            # Flying in, either just over his head (he ducks) or level with him (he jumps on it).
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            sp, w = frames["_spec"], frames["walk"][0].w
            if random.random() < 0.5:
                plan = plan_overhead(self.hero.x, frames["walk"][0].h, w, self.hero.low, sp.get("speed", 34), sp.get("bob", 0))
                if plan:
                    path, seconds, d = plan
                    self.enemy = make_enemy(kind, frames, faces_left, 0, d, "superkoopa")
                    self.enemy.follow(path, seconds)
                    return
            # level with him, gliding in slowly enough for him to hop up and come down on it
            d = random.choice((1, -1))
            e = make_enemy(kind, frames, faces_left, -float(w) if d > 0 else float(W), d, "superkoopa")
            e.speed, e.lift, e.flips = SUPER_GLIDE, 3.0, True
            self.enemy = e
            return
        if behaviour in ("swoop", "mole"):
            # A Swooper hanging at the top a way off, or a Monty Mole coming up out of the
            # ground a way off: both then come straight at him.
            if self.hero.state != "idle":
                self.pending = kind
                return
            hx, w = self.hero.x, frames["walk"][0].w
            lo, hi = (24, 40) if behaviour == "swoop" else MOLE_GAP
            spots = []
            for d in (-1, 1):
                for gap in range(lo, hi + 1, 2):
                    x = hx + 16 + gap if d > 0 else hx - gap - w
                    if 0 <= x <= W - w:
                        spots.append(float(x))
            if not spots:
                self.hero.state, self.hero.shift_to = "shift", (W - 16 if hx + 8 > W / 2 else 0)
                self.pending = kind
                return
            self.pending = None
            x = random.choice(spots)
            e = make_enemy(kind, frames, faces_left, x, 1 if hx > x else -1, behaviour)
            if behaviour == "swoop":
                e.lift = float(GROUND_Y - frames["hang"].h)     # hanging from the top
            self.enemy = e
            return
        if behaviour == "flames":
            if self.hero.state != "idle":
                self.pending = kind
                return
            # They come down 32 px apart on the floor tiles: he stands in a 16 px gap between two.
            room_x = -self.level["pieces"][self.piece_i][5][1]          # the room's left edge on the panel
            if getattr(self, "flame_start", None) is None:
                self.flame_start = 16 * random.randrange(FLAME_ROOM // 16)
            gap = [px for px in range(-4, W - 11)
                   if (px - room_x - self.flame_start - 16) % FLAME_STEP == 0]
            spot = min(gap, key=lambda px: abs(px - self.hero.x))
            if abs(self.hero.x - spot) > 0.5:
                self.hero.state, self.hero.shift_to = "shift", float(spot)
                self.pending = kind
                return
            self.pending = None
            self.enemy = make_enemy(kind, frames, False, room_x, 1, "flames")
            self.enemy.drop_flames(room_x, self.flame_start)
            self.flame_start = None
            return
        if behaviour in ("magikoopa", "chuck", "grinder"):
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            hx, w = self.hero.x, frames["walk"][0].w
            if behaviour == "magikoopa":
                # fades in a little way off, facing him
                spots = [x for x in (hx - SAFE_GAP - w - random.uniform(0, 6), hx + 16 + SAFE_GAP + random.uniform(0, 6))
                         if 0 <= x <= W - w]
                if not spots:                       # step over to one side first, then he comes
                    self.hero.state, self.hero.shift_to = "shift", (W - 16 if hx + 8 > W / 2 else 0)
                    self.pending = kind
                    return
                x = random.choice(spots)
                self.enemy = make_enemy(kind, frames, faces_left, x, 1 if hx > x else -1, "magikoopa")
            elif behaviour == "chuck":
                # steps in at the edge further from him
                left = hx + 8 > W / 2
                if (hx if left else W - 16 - hx) < w + SAFE_GAP:
                    # step over towards the other side first, then he comes
                    self.hero.state, self.hero.shift_to = "shift", (W - 16 if left else 0)
                    self.pending = kind
                    return
                # charging in from off the side, to stop at its edge
                x, d = (-float(w), 1) if left else (float(W), -1)
                self.enemy = make_enemy(kind, frames, False, x, d, "chuck")
                self.enemy.target_x = 0.0 if left else float(W - w)
                # pitching, hopping and clapping, punting footballs, or just looking round;
                # punting only with the hero over at the far edge, for the ball to clear him
                self.enemy.plan = getattr(self, "chuck_plan", None) or random.choice(("pitch", "clap", "pass", "lookout"))
                self.chuck_plan = None
                far = W - 16 if left else 0
                if self.enemy.plan == "pass" and abs(hx - far) > 1:
                    self.enemy, self.chuck_plan, self.pending = None, "pass", kind
                    self.hero.state, self.hero.shift_to = "shift", float(far)
            else:                                    # a Grinder along its line, in from a side
                # (starting well off the side, so he has time to see it coming and time his jump)
                d = random.choice((1, -1))
                lead = GRINDER_SPEED * 0.8
                self.enemy = make_enemy(kind, frames, faces_left, -w - lead if d > 0 else W + lead, d, "grinder")
                self.enemy.lift = self._grinder_lift()
            return
        if behaviour == "pipe":
            # Up out of a pipe he isn't on at all.
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            pipes = self._free_pipes()
            if not pipes:
                # he's on (or by) every pipe in view: step over to leave one clear, then she comes
                spot = self._clear_of_a_pipe()
                if spot is None:
                    self.enemy_timer = 1.0
                    return
                self.hero.state, self.hero.shift_to = "shift", spot
                self.pending = kind
                return
            x, w = random.choice(pipes)
            self.enemy = make_enemy(kind, frames, False, x + w / 2 - frames["walk"][0].w / 2, 1, "pipe")
            return
        if behaviour == "wrench":
            # Up out of a hatch in the deck, a little way from the hero, facing him.
            if self.hero.state != "idle":
                self.pending = kind
                return
            self.pending = None
            hx = self.hero.x
            spots = [x for x in (hx - random.uniform(26, 38), hx + random.uniform(26, 38)) if 0 <= x <= W - 16]
            if not spots:
                self.enemy_timer = 1.0
                return
            x = random.choice(spots)
            self.enemy = make_enemy(kind, frames, faces_left, x, 1 if hx > x else -1, "wrench")
            return
        # Either side, but not right on top of the hero.
        left = random.random() < 0.5
        if left and self.hero.x < 20:
            left = False
        elif not left and self.hero.x > W - 36:
            left = True
        x, d = (-16, 1) if left else (W, -1)
        self.enemy = make_enemy(kind, frames, faces_left, x, d, behaviour)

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

    def _clear_of_a_pipe(self):
        """Where the hero could stand, nearest him, 4 px clear of some pipe in view."""
        px = self.level["pieces"][self.piece_i][5][1]
        spots = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            if 0 <= x + w / 2 <= W:
                spots += [s for s in (x - 16 - 5, x + w + 5) if -4 <= s <= W - 12]
        return min(spots, key=lambda s: abs(s - self.hero.x)) if spots else None

    def _pipe_spot(self):
        """Where the hero could stand, nearest him, a short jump from a pipe in view."""
        px = self.level["pieces"][self.piece_i][5][1]
        spots = []
        for x0, w in self.level.get("pipes", []):
            x = x0 - px
            if 0 <= x + w / 2 <= W:
                spots += [s for s in (x - 16 - 10, x + w + 10) if -4 <= s <= W - 12]
        return min(spots, key=lambda s: abs(s - self.hero.x)) if spots else None

    def _clock_pop(self, now):
        """The clock pops up out of the enemy just stomped, showing the time now."""
        self.shown = now
        e = self.enemy
        h = e.frame.h
        tw, th = self._clock_size(self._clock_text(now))
        if e.state == "fall" and e.flips:   # a Cheep-Cheep, right under the hero's feet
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
        """What to send in for the minute change: a walker if the level has any,
        else its leaping Cheep-Cheeps, else (an airship) a cannonball or Bullet
        Bill, else (the seabed) a swimmer."""
        weights = self.weights
        for wanted in ("walk", "fly", "pipe", "leap", "bullet", "swim"):
            kinds = {k: w for k, w in weights.items()
                     if self.enemy_kinds[k][3] in ((wanted, "bones") if wanted == "walk" else (wanted,))}
            if wanted == "fly":                     # a red Paratroopa: stomped as it hovers
                kinds = {k: w for k, w in kinds.items() if self.enemy_kinds[k][0]["_spec"].get("wingless")}
            if wanted == "walk":
                # not a Spiny, if there's anything else: timed to the minute, he can't first back
                # off to make room behind it for coming down off its back
                kinds = {k: w for k, w in kinds.items() if not self.enemy_kinds[k][0]["_spec"].get("spiky")} or kinds
            if kinds:
                return random.choices(list(kinds), list(kinds.values()))[0], wanted
        return None, None

    def _send_for_minute(self, now, change):
        """Send in the enemy for the minute change, if it's time; True once sent.
        On the hour it's a 1-up instead, caught right as the hour changes."""
        if change.minute == 0 and self.oneup and not self.underwater:
            hx = self.hero.x
            sides = [(-1, hx + 16), (1, W - hx)]
            ok = [sd for sd in sides if sd[1] >= CATCH + 12] or sides
            side, dist = min(ok, key=lambda sd: sd[1])
            left = (change - now).total_seconds() + SYNC_MARGIN
            if left > (dist - CATCH) / ITEM_SPEED:
                return False
            self._spawn_oneup(1 if side < 0 else -1)
            self.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)
            return True
        kind, behaviour = self._sync_kind()
        if kind is None:
            return True
        frames, variants, faces_left, real = self.enemy_kinds[kind]
        if self.indoor:
            frames = variants.get(self.level["indoor"], variants.get("underground", frames))
        hx, h, ew = self.hero.x, frames["walk"][0].h, frames["walk"][0].w
        left = (change - now).total_seconds() + SYNC_MARGIN    # until it should land
        if behaviour == "walk":
            # From whichever side makes for a short, sure approach. He takes off
            # SAFE_GAP px short of it (left edge to left edge: that plus its width,
            # or his).
            takeoff = lambda side: SAFE_GAP + (ew if side < 0 else 16)
            sides = [(-1, hx + ew), (1, W - hx)]               # (side, left edges apart at spawn)
            # (and where he can get over its middle to come down on it: a wide one, a Mechakoopa,
            # coming from near him would be stomped half off the panel)
            reach = lambda side: (hx + 16 + SAFE_GAP + (ew - 16) / 2 <= W - 12 if side > 0
                                  else hx - SAFE_GAP - ew / 2 - 8 >= -4)
            ok = [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10 and reach(sd[0])] or \
                 [sd for sd in sides if sd[1] >= takeoff(sd[0]) + 10] or sides
            # not in by the side something's still walking off at
            leaving_by = {o.dir for o in self.walking_off if -o.frame.w < o.x < W}
            ok = [sd for sd in ok if sd[0] not in leaving_by] or ok
            side, dist = min(ok, key=lambda sd: sd[1])
            if frames["_spec"].get("spiky"):
                # A Spiny (a level with nothing else): he comes down off its back behind it, so it
                # comes all the way across from the far side, with him over at the near edge first.
                edge = -4.0 if hx + 8 < W / 2 else W - 12.0
                if abs(hx - edge) > 0.5:
                    if self.hero.state == "idle":
                        self.hero.state, self.hero.shift_to = "shift", edge
                    return False
                side, dist = (1, W - hx) if edge < 0 else (-1, hx + ew)
            lead = contact_time(h, self.hero.clearance) + (dist - takeoff(side)) / frames["_spec"].get("speed", ENEMY_SPEED)
            if left > lead:
                return False
            x, d = (-float(ew), 1) if side < 0 else (float(W), -1)     # (all of it off the side)
            self.enemy = make_enemy(kind, frames, faces_left, x, d, real)
        elif behaviour == "fly":
            # A red Paratroopa flying in to hover short of him, there in time for him to come
            # down on it on the minute (that first stomp, taking its wings, turns the clock).
            if self.hero.state != "idle":
                return False
            plan = self._paratroopa_plan(frames)
            if plan is None:
                self.hero.state, self.hero.shift_to = "shift", (38.0 if hx + 8 > W / 2 else 10.0)
                return False
            d, stop = plan
            x0 = -float(ew) if d > 0 else float(W)
            if left > abs(stop - x0) / PARA_SPEED + 1.5:
                return False
            self.enemy = self._paratroopa(kind, frames, faces_left, d, stop)
        elif behaviour == "pipe":
            # Up out of a pipe a jump away from him, in time to be stomped on the minute.
            pipes = self._free_pipes(near=(4, SAFE_GAP + 6))
            if not pipes:
                # Step over to a jump away from a pipe first (or, with none, the clock catches up).
                spot = self._pipe_spot()
                if spot is None:
                    return True
                if self.hero.state == "idle":
                    self.hero.state, self.hero.shift_to = "shift", spot
                return False
            if left > POP_TIME + contact_time(h, self.hero.clearance) + 0.6 or self.hero.state != "idle":
                return False
            x, w = random.choice(pipes)
            self.enemy = make_enemy(kind, frames, False, x + w / 2 - ew / 2, 1, "pipe")
            self.enemy.plan = "stomp"
        elif behaviour == "bullet":
            # The hero stomps it as it reaches him: it comes from the far side so
            # he has time to turn, and lands a little after the change.
            side = -1 if hx > W / 2 else 1
            dist = hx + 16 if side < 0 else W - hx
            if left + BULLET_SYNC_LATE > dist / BULLET_SPEED or self.hero.state != "idle":
                return False
            x, d = (-16, 1) if side < 0 else (W, -1)
            self.enemy = make_enemy(kind, frames, faces_left, x, d, "bullet")
            self.enemy.plan = "stomp"
        elif behaviour == "leap":
            # Send it a little early, from further below, so it still reaches his
            # feet right on the minute: it covers (H - GROUND_Y) px on screen.
            if left > 0.5 or self.hero.state != "idle":
                return False
            self.enemy = make_enemy(kind, frames, faces_left, hx, random.choice((-1, 1)), "leap")
            self.enemy.t = (H - GROUND_Y) / LEAP_SPEED - left     # negative: still out of sight
        else:                                                   # swim: over his head on the minute
            d = random.choice((-1, 1))
            x0 = -16.0 if d > 0 else float(W)
            speed = 11.0
            lead = abs(hx - x0) / speed
            if left > lead:
                return False
            lift = 16 + 1
            start = left

            def path(t, x0=x0 + d * speed * (lead - start), d=d):
                return x0 + d * speed * t, lift
            self.enemy = make_enemy(kind, frames, faces_left, 0, d, real)
            self.enemy.follow(path, (W + 32) / speed)
        self.enemy.sync_at = change + timedelta(seconds=SYNC_MARGIN)
        return True

    def _update_cast(self, dt, now):
        self.on_piece += dt
        change = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        to_change = self.to_change = (change - now).total_seconds()
        # The clock turns over when something is stomped on the minute; if that
        # somehow didn't happen, it catches up a few seconds late rather than stay wrong.
        if (self.shown is None or not self.auto
                or (minute_of(self.shown) != minute_of(now) and now.second >= SYNC_LATE)):
            self.shown = now
        syncing = self.auto and to_change < SYNC_QUIET and self.synced != change
        self.hero.hold = self.auto and (
            (syncing and to_change < SYNC_HOLD)
            or (self.enemy is not None and self.enemy.sync_at is not None and not self.enemy.popped))
        # Walk off to the next scene only well clear of a minute change.
        leaving = self.auto and self.on_piece > self.piece_seconds and to_change > 30
        for e in self.walking_off:
            e.update(dt)
        self.walking_off = [e for e in self.walking_off if not e.gone]
        if self.enemy and self.enemy.state == "rebuilt":
            # Walks off away from the hero, and no longer holds up the next enemy.
            self.enemy.dir = 1 if self.enemy.x > self.hero.x else -1
            self.walking_off.append(self.enemy)
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
        if self.enemy:
            self.enemy.hero_x, self.enemy.hero_dir = self.hero.x, self.hero.dir
            self.enemy.hero_h = art_height(self.hero.look.stand)
            self.enemy.update(dt)
            if self.enemy.gone:
                if self.enemy.state == "puff" and self.enemy.clock_after:
                    self._clock_pop(now)
                self.enemy = None
                self.enemy_timer = random.uniform(*self.enemy_every)
        elif self.pending and self.hero.state == "idle" and not syncing and not self._clearing:
            if (to_change < SYNC_QUIET + 10 and self.pending in self.enemy_kinds
                    and self.enemy_kinds[self.pending][0]["_spec"].get("wingless")):
                self.pending = None              # (too near the minute now for its three stomps)
            else:
                self._spawn(self.pending)
        elif syncing:
            if not self.hero.busy and self._send_for_minute(now, change):
                self.synced = change
        elif self.auto and not leaving and not self.hero.busy and not self._clearing:
            self.enemy_timer -= dt
            if self.hero.star > 0:
                self.enemy_timer = min(self.enemy_timer, 1.5)    # the star's no fun with nothing to run into
            if self.enemy_timer <= 0:
                self._spawn()
        e = self.enemy
        if e and e.sync_at and not e.popped:
            until = (e.sync_at - now).total_seconds()
            if (e.state == "walk" and self.hero.state == "watch" and (e.still or not e.hover)
                    and until <= contact_time(e.lift + e.height, self.hero.clearance)):
                self.hero.state, self.hero.air_t = "jump", 0.0       # timed to land on the minute
                self.hero.jump_h, self.hero.hurdle = e.lift + e.height, False
                self.hero.pick_spin(e)
            elif e.state == "path" and until <= 0:
                e.popped = True                                     # the seabed: it drops the time
                self._clock_pop(now)
        self.hero.others = self.walking_off
        self.hero.exits = self._exits_in_view()
        event = self.hero.update(dt, self.enemy, leaving and not self.enemy)
        e = self.enemy
        if e and e.state == "item" and abs(e.x - self.hero.x) < CATCH and self.hero.lift < 6:
            label = self.oneup["label"]
            self.popups.append([label, e.x + 8 - label.w / 2, GROUND_Y - 16 - label.h - 2, 1.0])
            if e.sync_at:
                self._clock_pop(now)                     # the new hour comes with it
            self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
            event = None
        if event == "stomp":
            self.hero.extra_clear = 0
            first = not self.enemy.hit              # a Rex's second stomp doesn't pop the clock again
            self.enemy.popped = self.enemy.hit = True
            e = self.enemy
            if e.spec.get("spiky"):
                # off its back and down behind it; it walks on, done with
                self.hero.away = self.hero._behind(e)
                if first:
                    self._clock_pop(now)
                self.walking_off.append(e)
                self.enemy, self.enemy_timer = None, random.uniform(*self.enemy_every)
            elif e.kind_behaviour == "grinder":
                self.hero.high_bounce = True         # it rolls on under him
                if first:
                    self._clock_pop(now)
            elif self.hero.spin and "puff" in self.enemy.frames:
                self.hero.spin_drop = True
                self.enemy.poof()                    # the clock comes out as the smoke clears...
                if first and e.sync_at:
                    self._clock_pop(now)             # ...unless it's timed to the minute: right on it
                else:
                    self.enemy.clock_after = first
            else:
                had_wings = self.enemy.wingless is not None
                self.enemy.stomp()
                self.hero.rebound = self.enemy.state == "shrink"   # a Rex: down again on its small self
                if had_wings:
                    # its wings off, it drops and walks on at him: he bounces back the way he came
                    side = 1 if self.hero.ground_x > e.x else -1
                    e.dir = side
                    self.hero.away = e.x + e.frame.w + SAFE_GAP if side > 0 else e.x - 16 - SAFE_GAP
                n = e.naked
                if n and n["state"] == "slide":
                    # Out of its shell it slides on, away from him; he bounces back the way he
                    # came, clear of the shell for when the Koopa comes back to it.
                    side = 1 if self.hero.ground_x > e.x else -1
                    n["dir"] = -side
                    self.hero.away = e.x + 16 + SAFE_GAP if side > 0 else e.x - 16 - SAFE_GAP
                elif e.state == "shell" and self.hero.away is None:
                    # A Buzzy Beetle's shell, a flipped Galoomba: the game bounces him off at
                    # 3 px a frame, as off anything; down just beside it, the side he came from.
                    side = 1 if self.hero.ground_x > e.x else -1
                    self.hero.away = e.x + e.frame.w + KICK_GAP if side > 0 else e.x - 16 - KICK_GAP
                elif e.state == "fall" and self.hero.away is None:
                    self.hero.away = self.hero.x         # knocked away: the same bounce, straight up and down
                if first:
                    self._clock_pop(now)
        elif event == "star":
            # his for a while, but over well before the next minute's enemy comes
            self.hero.star = max(3.0, min(STAR_TIME, self.to_change - SYNC_QUIET - 1))
            self.enemy, self.enemy_timer = None, 1.0
        elif event == "starkill":
            p = self.hero.prey
            first = not p.hit
            p.hit = p.popped = True
            p.star_hit(1 if p.x > self.hero.x else -1)
            if p is self.enemy and first:
                self._clock_pop(now)
        elif event == "kick":
            e = self.enemy
            if e.naked and e.naked["state"] != "dead":
                e.kick(1 if e.naked["x"] > e.x else -1)    # at the Koopa that came out of it
            else:
                e.kick(1 if e.x > self.hero.x else -1)
        self._update_clock(dt, now)
        for p in self.popups:
            p[2] -= LABEL_RISE * dt
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]
        self._update_bubbles(dt)

    def _update_bubbles(self, dt):
        """Underwater, now and then a bubble rises from the hero's mouth."""
        if self.underwater and self.bubble and self.hero.state not in ("enter", "exit"):
            self.bubble_timer -= dt
            if self.bubble_timer <= 0:
                hero = self.hero
                tall = art_height(hero.look.stand)
                mouth_x = hero.x + (12 if hero.dir > 0 else 3)
                mouth_y = GROUND_Y - tall - round(hero.lift) + round(tall * 0.4)
                self.bubbles.append([mouth_x, float(mouth_y), 0.0])
                self.bubble_timer = random.uniform(1.8, 3.2)
        for b in self.bubbles:
            b[1] -= BUBBLE_RISE * dt
            b[2] += dt
        self.bubbles = [b for b in self.bubbles if b[1] > -2]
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

    def render(self, now, weather, dt, sim_dt=None):
        sim_dt = dt if sim_dt is None else sim_dt
        self.t += dt
        sky = self._sky(now)
        self.is_night = sky.phase != "day"
        wet = weather.kind in ("rain", "storm")
        overcast = clamp(weather.clouds / 100 * 0.6 + (0.25 if wet or weather.kind == "snow" else 0))
        light = sky.light * (1 - 0.2 * overcast)

        img = Image.new("RGB", (W, H))
        self._draw_sky(img, sky, overcast)
        self._draw_stars(img, sky, overcast)
        self._draw_body(img, sky, overcast)
        self._update_clouds(dt, weather)
        self._draw_clouds(img, sky, overcast)
        self._update_snow_cover(sim_dt, weather)

        piece, *_, backdrop, steps = self.level["pieces"][self.piece_i]
        indoor = self.indoor
        if indoor:
            light = 1.0            # underground, castles and underwater look the same at any hour
        if backdrop:
            frames, fps = backdrop
            im = frames[int(self.t * fps) % len(frames)].get(False, light)
            img.paste(im, (0, 0), im)
        if steps:
            frames, fps = steps
            piece = frames[int(self.t * fps) % len(frames)]
        im = piece.get(False, light)
        img.paste(im, (0, 0), im)
        if self.snow_cover > 0.3 and not indoor:
            self._frost(img, 0, 0, im, light)

        self._update_cast(dt, now)
        for e in self.walking_off:
            e.draw(img, light)
        if self.enemy:
            self.enemy.draw(img, light)
        self.hero.draw(img, light)
        for label, x, y, _ in self.popups:
            im = label.get(False, light)
            img.paste(im, (int(x), int(y)), im)
        bubble = self.game_bubbles.get(self.level.get("game", "SMB1"), self.bubble)
        if bubble:
            im = bubble.get(False, light)
            for bx, by, age in self.bubbles:
                x = round(bx + 0.8 * math.sin(age * 5) - im.width / 2)
                img.paste(im, (x, round(by - im.height / 2)), im)
        drift = self.drifts.get(self.level["pieces"][self.piece_i][5])
        if drift:                    # (in front of everything, as the game draws its fish)
            band, speed = drift
            im = band.get(False, light)
            x = -(int(self.t * -speed) % im.width) if speed < 0 else int(self.t * speed) % im.width - im.width
            img.paste(im, (x, 0), im)
            img.paste(im, (x + im.width, 0), im)
        self._update_precip(dt, weather)
        if not indoor:
            self._draw_precip(img, light)
            if weather.kind == "fog":
                self._draw_fog(img, light)
            if weather.kind == "storm":
                self._lightning(img, dt)
        if self.fade > 0:                       # going dark (the clock stays)
            img = Image.blend(img, Image.new("RGB", (W, H)), self.fade)
        pos = self.clock_pos and (int(self.clock_pos[0]), int(self.clock_pos[1]))
        shown = self.shown or now
        self._draw_clock(img, now.replace(hour=shown.hour, minute=shown.minute), sky, pos)
        return img
