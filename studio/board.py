"""The board the studio runs: the scene, its simulated clock, and the Live tab's controls."""

import base64
import threading
from datetime import datetime, timedelta

import level_editor
import sprite_picker
import stages

from main import load_config, local_zone
from spriteboard.catalog import Catalog
from spriteboard.mario import THEME_FILE, MarioScene
from spriteboard.mario.games import TUNING_LOCAL
from spriteboard.mario.levels import EXAMPLE as LEVELS_EXAMPLE
from spriteboard.mario.levels import LOCAL as LEVELS_LOCAL
from spriteboard.mario.theme import NotEnough
from spriteboard.sheets import (
    MAP_EXAMPLE,
    MAP_LOCAL,
    SPRITES_LOCAL,
    cast_names,
    load_cast,
    load_theme,
    sheet_path,
    sprites_dir,
    use_sheets,
)
from studio import listing
from studio.tour import Tour

FPS = 20
STEP = 1 / FPS  # each frame: a fixed step of game time, the panel's
GAMES = listing.GAMES
TOUR_HALTS = (
    "goto",
    "next_scene",
    "spawn",
    "send",
    "hero",
    "leave",
    "auto",
)  # by hand: stop a tour
BUILT = (
    "smw/built/scenes",
    "smw/built/scene-tiles",
    "smw/built/scene-water",
    "smb3/built/scene-tiles",
)


def files_stamp():
    """When the theme's files last changed (the picker saves mario.json; a build rewrites
    scenes.json and the scene sheets; the Sheets and Games tabs save sheets.json, and the
    areas, levels and games in games.json or games.example.json)."""
    built = [sheet_path(s) for s in BUILT]
    files = list(THEME_FILE.parent.glob("*.json"))
    files += [f for f in built if f is not None and f.exists()]
    mine = (MAP_EXAMPLE, MAP_LOCAL, SPRITES_LOCAL, TUNING_LOCAL, LEVELS_EXAMPLE, LEVELS_LOCAL)
    files += [f for f in mine if f.exists()]
    return tuple(sorted((f.name, f.stat().st_mtime) for f in files))


class Board:
    """One running board: the scene and its simulated clock. Every method is called with the
    lock held."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.tz = local_zone(cfg.get("timezone"))
        self.games = list(cfg.get("games") or GAMES)
        self.now = datetime.now(self.tz)
        self.clock_rate = 1.0  # sim seconds of clock per second of game time (main.py's --speed)
        self.gen = 0  # bumped on every change, so the page drops frames drawn before it
        self.frame_no = 0
        self.tour = None  # the Live page's (tour.py): the one running, or the last
        self.note = ""  # what the last control did, for the page
        self.sent_hero = None  # (his look, his name): one sent in by hand, from another game
        self.replay_scene = self.replay_stamp = None
        self._build()

    def _cast(self, default):
        looks = load_cast()
        names = cast_names(self.cfg.get("cast") or [n for n in default if n in looks])
        return [looks[n] for n in names if n in looks]

    def _scene(self, **more):
        clock = self.cfg.get("clock", {})
        return MarioScene(
            playlist_file=None,
            clock_size=clock.get("size", "small"),
            clock_corner=clock.get("corner", "top-left"),
            **more,
        )

    def _build(self):
        self.stamp = files_stamp()
        self.theme = load_theme(THEME_FILE)
        self.scene_list = []  # (level, piece, label, x, tags): listing.scene_list
        try:
            self.scene = self._scene(
                cast=self._cast(("smb1_mario", "smb1_luigi")), games=self.games
            )
            self.lacking = None
        except NotEnough as e:  # (the Sheets tab still works, to find the rest)
            self.scene, self.lacking = None, f"{e} (looked in {sprites_dir()})"
            return
        # (each game's maps by catalog level, as the Sheets tab lists them; each level's world and
        # place in it, as the Scenes tab lists them)
        self.stages, self.level_stage = listing.map_order(
            self.scene, self.games, self.theme, stages, level_editor
        )
        self.scene_list = listing.scene_list(self.scene, self.level_stage)

    def use_config(self, path):
        """Settings saved: set up again with them."""
        self.cfg = load_config(path)
        use_sheets(self.cfg.get("sprites_dir"))
        self.tz, self.games = (
            local_zone(self.cfg.get("timezone")),
            list(self.cfg.get("games") or GAMES),
        )
        self.now = datetime.now(self.tz)
        self.stamp = None  # (so the reload builds it over again)
        self.control({"action": "reload"})

    def replay(self, req):
        """The Sprites tab's replay of an enemy being edited (sprite_picker.replay), in a
        scene of its own, made the first time and again when the theme's files change."""
        if self.replay_scene is None or self.replay_stamp != files_stamp():
            self.replay_stamp = files_stamp()
            self.replay_scene = self._scene(cast=self._cast_named(["smb1_mario"]))
        return sprite_picker.replay(self.replay_scene, req)

    def _cast_named(self, default):
        looks = load_cast()
        return [looks[n] for n in cast_names(self.cfg.get("cast") or default) if n in looks]

    # --- frames ---------------------------------------------------------------------

    def frames(self, n, skip):
        """n frames for the page, each skip steps on from the last."""
        out = []
        if self.scene is None:
            return out
        for _ in range(n):
            for _ in range(skip):
                self.now += timedelta(seconds=STEP * self.clock_rate)
                img = self._render()
                self.frame_no += 1
            out.append({"px": base64.b64encode(img.tobytes()).decode("ascii"), "info": self.info()})
        return out

    def _render(self):
        """One simulated step of the scene. While touring, the tour's step follows it; an item
        whose step raises is recorded as an error, and the tour goes on to the next."""
        while True:
            try:
                img = self.scene.render(self.now, STEP)
                if self.touring:
                    self.tour.step(STEP)
                return img
            except Exception as ex:
                if not self.touring:
                    raise
                self.tour.broke(ex)

    def scene_index(self):
        s = self.scene
        return next(
            (
                i
                for i, (li, pi, *_) in enumerate(self.scene_list)
                if (li, pi) == (s.level_i, s.stage_i)
            ),
            None,
        )

    def info(self):
        """Each frame's readout."""
        s, h, e = self.scene, self.scene.hero, self.scene.enemy
        game = s.level.game
        cast = self.theme.get("games", {}).get(game, {}).get("cast") or []
        looks = s.theme.casts.get(game) or []
        who = (
            cast[looks.index(h.look)] if h.look in looks and looks.index(h.look) < len(cast) else ""
        )
        if not who and self.sent_hero and self.sent_hero[0] is h.look:
            who = self.sent_hero[1]
        shown = s.shown or self.now
        return {
            "frame": self.frame_no,
            "time": self.now.strftime("%Y-%m-%d %H:%M:%S"),
            "shown": shown.strftime("%H:%M"),
            "scene": self.scene_index(),
            "game": game,
            "hero": who,
            "hero_state": h.state,
            "enemy": e.kind if e else None,
            "enemy_state": e.state if e else None,
            "to_minute": round(s.to_change, 1),
            "on_scene": round(s.on_piece, 1),
            "leaves_after": s.piece_seconds,
            "floor": self.floor_text(),
            "tour": self.tour.progress() if self.tour else None,
            "notes": self.tour.notes_shown() if self.tour else [],
        }

    def floor_text(self):
        """What's underfoot and round him in this scene: water and ice (and the
        enemies' teal outlines, in SMB3's dark areas, and whether it has its own mix)."""
        s, h = self.scene, self.scene.hero
        parts = []
        if h.waterfall:
            parts.append("in a waterfall")
        elif h.water_top not in (None, float("inf")):
            tide = s.stage.tide
            rising = (
                ""
                if not s.stage.floating
                else f", rising and falling between map y {tide[0]} and {tide[1]}"
                if tide
                else f", rising to {s.float_rise} height and falling"
            )
            parts.append(f"wading (the water from row {s._surface_row()} down{rising})")
        elif h.water_top is not None:
            parts.append("under water")
        if h.ice is True:
            parts.append("ice")
        elif h.ice:
            parts.append("ice at x " + ", ".join(f"{a}-{b}" for a, b in h.ice))
        if s.stage.outlines == "teal":
            parts.append("enemies outlined in teal (a dark area)")
        if s.stage.enemies != s.level.enemies:
            parts.append("its own enemies (not the level's)")
        if s.stage.group != s.level.group:
            parts.append(f"its own group ({s.stage.group})")
        return "; ".join(parts)

    def state(self):
        """Everything the Live page shows that isn't a frame."""
        s = self.scene
        if s is None:
            return {
                "gen": self.gen,
                "lacking": self.lacking,
                "games": self.games,
                "all_games": list(GAMES),
                "scenes": [],
                "scene_games": [],
                "scene_list": [],
                "note": "",
            }
        return {
            "gen": self.gen,
            "games": self.games,
            "all_games": list(GAMES),
            "scenes": [label for _, _, label, *_ in self.scene_list],
            "scene_games": [s.levels[li].game for li, *_ in self.scene_list],
            "stages": self.stages,
            # for the Live page's list: by game, then level, then where in it
            "scene_list": [
                {
                    "game": s.levels[li].game,
                    "level": s.levels[li].name or "?",
                    "x": x,
                    "tags": tags,
                    "world": self.level_stage[li][1],
                    "stage": self.level_stage[li][2],
                }
                for li, _, _, x, tags in self.scene_list
            ],
            "enemies": sorted(s.director.weights) + (["oneup"] if s.oneup else []),
            "all_enemies": sorted(s.theme.enemy_kinds),
            "characters": Catalog().names(kind="character"),
            "auto": s.auto,
            "time": self.now.strftime("%Y-%m-%dT%H:%M:%S"),
            "clock_rate": self.clock_rate,
            "info": self.info(),
            "tour": self.tour_state(),
            "note": self.note,
        }

    # --- controls -------------------------------------------------------------------

    def control(self, c):
        """A page's change: {"action", ...} (each a _do_ method). Whether anything changed. By
        hand, a scene change stops a tour."""
        halts = c.get("action") in TOUR_HALTS and self.touring
        changed = self._control(c)
        if halts:
            self._stop_tour("you moved the board")
        return changed

    def _control(self, c):
        act = c.get("action")
        self.note = ""
        if self.scene is None:  # not enough sheets: only a reload can help
            if act not in ("reload", "games"):
                raise ValueError(self.lacking)
            if act == "games":
                self.games = [g for g in c.get("games", []) if g in GAMES] or self.games
            elif files_stamp() == self.stamp:
                return False
            self._build()
            self.gen += 1
            return True
        if act == "send":  # any sprite by name: a character walks, an enemy comes in
            entry = Catalog().get(c.get("name"))
            if entry is None:
                raise ValueError(f"no sprite called {c.get('name')!r}")
            act = "hero" if entry.kind == "character" else "spawn"
            c = {"action": act, "name": entry.name, "kind": entry.name}
        do = getattr(self, f"_do_{act}", None) if act in CONTROLS else None
        if do is None:
            raise ValueError(f"unknown action {act!r}")
        if do(c) is False:
            return False  # nothing changed: carry on as we were
        self.gen += 1
        return True

    def _do_games(self, c):
        games = [g for g in c.get("games", []) if g in GAMES]
        if games and games != self.games:
            self._stop_tour("the games in the mix changed")
            self.games = games
            self._build()

    def _do_reload(self, c):
        if files_stamp() == self.stamp:
            return False
        self._stop_tour("the scenes were rebuilt")
        where = self.scene.stage.key
        self._build()
        if self.scene is None:
            return None
        spot = next(
            (
                i
                for i, (li, pi, *_) in enumerate(self.scene_list)
                if self.scene.levels[li].stages[pi].key == where
            ),
            None,
        )
        if spot is not None:
            self.scene.goto(*self.scene_list[spot][:2])
        self.note = "scenes reloaded"

    def _do_goto(self, c):
        self.scene.goto(*self.scene_list[int(c["scene"]) % len(self.scene_list)][:2])

    def _do_next_scene(self, c):
        i = self.scene_index() or 0
        self.scene.goto(*self.scene_list[(i + int(c.get("by", 1))) % len(self.scene_list)][:2])

    def _do_leave(self, c):
        s = self.scene
        s.on_piece = s.piece_seconds + 1  # he heads off once clear of a minute change

    def _do_spawn(self, c):
        s, kind = self.scene, c.get("kind")
        if s.enemy is not None:
            self.note = f"{s.enemy.kind} is still on: send it once that's dealt with"
            return
        s.director.pending = None
        if kind == "oneup":
            s.director.send_oneup()
        elif kind in s.theme.enemy_kinds:
            s.director.send(kind)
        if s.enemy is not None:
            self.note = f"{s.enemy.kind} on its way" + (
                "" if s.enemy.kind == kind else f" ({kind} can't come here)"
            )
        elif s.director.pending:
            self.note = f"{kind} comes once he's standing still"
        else:
            self.note = f"{kind} can't come in right now"

    def _do_hero(self, c):
        entry = Catalog().get(c.get("name"))
        if entry is None or entry.kind != "character":
            raise ValueError(f"no character {c.get('name')!r}")
        look = Catalog().look(entry.name)
        self.scene.hero.look = look
        self.sent_hero = (look, c["name"])  # (for the readout: he's not in this game's cast)
        self.note = f"{c['name']} walks this scene"

    def _do_auto(self, c):
        self.scene.auto = bool(c.get("on"))

    def _do_time(self, c):
        if c.get("now"):
            self.now = datetime.now(self.tz)
        else:
            self.now = datetime.fromisoformat(c["time"]).replace(tzinfo=self.tz)
        self.scene.shown = None  # the clock shows the new time at once

    def _do_clock_rate(self, c):
        self.clock_rate = max(0.0, min(float(c["rate"]), 600.0))

    def _do_tour(self, c):
        tour = Tour(self, c)
        self._stop_tour("a new tour")
        self.tour = tour
        tour.start()
        self.note = f"Touring {len(tour.items)} {tour.mode}"

    def _do_tour_stop(self, c):
        self._stop_tour()

    def _do_tour_step(self, c):
        if not self.touring:
            raise ValueError("no tour is running")
        self.tour.skip(int(c.get("by", 1)))

    # --- the tour -------------------------------------------------------------------

    @property
    def touring(self):
        return self.tour is not None and self.tour.running

    def _stop_tour(self, why=None):
        if not self.touring:
            return
        self.tour.stop()
        self.note = (
            "Tour stopped" + (f" ({why})" if why else "") + (f"; {self.note}" if self.note else "")
        )

    def tour_state(self):
        """The tour's progress and every result so far (None if no tour has been started)."""
        return self.tour.state() if self.tour else None


CONTROLS = (
    *("games", "reload", "goto", "next_scene", "leave", "spawn", "hero", "auto", "time"),
    *("clock_rate", "tour", "tour_stop", "tour_step"),
)
