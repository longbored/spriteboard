#!/usr/bin/env python3
"""Sprite Board Studio: a local web app for watching and steering the board.

    .venv/bin/python studio.py                  # then open http://localhost:8890
    .venv/bin/python studio.py --config config.preview.json

The Live tab shows the panel as the Pi draws it, with controls to pause, step,
slow down or fast-forward, jump to any scene, send in an enemy, and set the
time. The Scenes tab is the scene picker
(tools/scene_picker.py, served here under /scenes/); what it saves and builds
shows in Live when you go back to it. The Sprites tab places each character's
and enemy's frames on its sheet (tools/sprite_picker.py), and can send what
you're working on into Live to watch it. The Sheets tab says which of your files is
which sheet, and the Moves tab tunes how each game moves (tools/tuning_editor.py).
The home page (/) has a card for each, and a small panel playing.

The engine only runs when the page asks for frames: the page asks for a short
batch at a time and plays them out on its own clock, so the picture keeps the
board's real pace whatever the connection does, and pausing the page pauses
the board. Each frame is a fixed step of game time (1/20 s, the panel's rate).

The Live tab's Tour goes through every scene (or every enemy) in turn, sending an enemy
into each, and audits each the way tools/check_scenes.py does; its results are at
/api/tour, and "show his reasoning" lists what the hero decided, from Hero.notes.
"""

import argparse
import base64
import io
import json
import logging
import os
import random
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from main import HERE, load_config, local_zone
from spriteboard.mario import THEME_FILE, MarioScene
from spriteboard.mario.common import _visible
from spriteboard.mario.games import TUNING_LOCAL
from spriteboard.mario.levels import EXAMPLE as LEVELS_EXAMPLE, LOCAL as LEVELS_LOCAL, LevelCatalog
from spriteboard.mario.scene import NotEnough
from spriteboard.mario.touch import touching
from spriteboard.scene import W, H
from spriteboard.catalog import Catalog
from spriteboard.sheets import (
    MANIFEST,
    MAP_EXAMPLE,
    MAP_LOCAL,
    SPRITES_LOCAL,
    cast_names,
    find_sheet,
    load_cast,
    load_theme,
    sheet_path,
    sprites_dir,
    use_sheets,
)

sys.path.insert(0, str(HERE / "tools"))
import game_editor  # noqa: E402
import level_editor  # noqa: E402
import scene_picker as picker  # noqa: E402
import sheet_mapper  # noqa: E402
import site_settings  # noqa: E402
import sprite_picker  # noqa: E402
import stages  # noqa: E402
import tuning_editor  # noqa: E402

PAGE_DIR = HERE / "studio"
PORT = 8890
FPS = 20
STEP = 1 / FPS
MAX_BATCH = 40  # frames in one answer
MAX_SKIP = 16  # game steps per frame sent (fast-forward)
GAMES = ("SMB1", "SMB3", "SMW")
# the places a 1-up's colors differ in (the Sprites tab)
ONEUP_PLACES = ("overground", "underground", "underwater")
TOUR_SPAWN_AT = 2.0  # a tour's scene: the enemy it sends comes this many seconds in
TOUR_SETTLE = 3.0  # a tour's enemy: longest to wait for him to stand still first
TOUR_COME = 20.0  # longest to wait for an enemy to come in
TOUR_RUN = 40.0  # longest an enemy stays on before it's a timeout
TOUR_AFTER = 1.0  # the panel clear this long before the next item
TOUR_STUCK = 90  # frames of him in hunt, kick or shift at one spot
NOTES_KEPT, NOTES_SHOWN = 50, 6
TOUR_COMPLETE = ("gone", "timeout", "dwell", "no entry")  # item endings that ran their course
# by hand: stop a tour
TOUR_HALTS = ("goto", "next_scene", "spawn", "send", "hero", "leave", "auto")
log = logging.getLogger("studio")


def _in_view(e):
    """Whether an enemy shows on the panel, as tools/check_scenes.py counts it."""
    if e.state == "path":
        return _visible(e.x, e.lift, e.frame.h, e.frame.w)
    return bool(e.in_view)


def enemy_uses(levels):
    """{enemy: [{"where", "levels", "weight", "added"}, ...]} from Board.level_mixes: where each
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


class Board:
    """One running board: the scene and its simulated clock. Every
    method is called with the lock held."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.tz = local_zone(cfg.get("timezone"))
        self.games = [g for g in (cfg.get("games") or GAMES)]
        self.now = datetime.now(self.tz)
        # sim seconds of clock per second of game time (main.py's --speed)
        self.clock_rate = 1.0
        # bumped on every change, so the page drops frames drawn before it
        self.gen = 0
        self.frame_no = 0
        # the Live page's tour (see _tour_start), and its running part
        self.tour, self._run = None, None
        self._build()

    @staticmethod
    def _files_stamp():
        """When the theme's files last changed (the picker saves mario.json; a build
        rewrites scenes.json and the scene sheets; the Sheets and Games tabs save sheets.json, and the
        areas, levels and games in games.json or games.example.json)."""
        folder = THEME_FILE.parent
        built = [
            sheet_path(s)
            for s in (
                "smw/built/scenes",
                "smw/built/scene-tiles",
                "smw/built/scene-water",
                "smb3/built/scene-tiles",
            )
        ]
        files = list(folder.glob("*.json")) + [f for f in built if f is not None and f.exists()]
        files += [
            f
            for f in (
                MAP_EXAMPLE,
                MAP_LOCAL,
                SPRITES_LOCAL,
                TUNING_LOCAL,
                LEVELS_EXAMPLE,
                LEVELS_LOCAL,
            )
            if f.exists()
        ]
        return tuple(sorted((f.name, f.stat().st_mtime) for f in files))

    def _build(self):
        self.stamp = self._files_stamp()
        self.theme = load_theme(THEME_FILE)
        clock_cfg = self.cfg.get("clock", {})
        looks = load_cast()
        names = cast_names(
            self.cfg.get("cast") or [n for n in ("smb1_mario", "smb1_luigi") if n in looks]
        )
        names = [n for n in names if n in looks]
        self.scene_list = []  # (level, piece, label, x, tags), by game, world, level, then x
        try:
            self.scene = MarioScene(
                cast=[looks[n] for n in names],
                games=self.games,
                playlist_file=None,
                clock_size=clock_cfg.get("size", "small"),
                clock_corner=clock_cfg.get("corner", "top-left"),
            )
            self.lacking = None
        except NotEnough as e:  # (the Sheets tab still works, to find the rest)
            self.scene, self.lacking = None, f"{e} (looked in {sprites_dir()})"
            return
        for li, lv in enumerate(self.scene.levels):
            for pi, piece in enumerate(lv["pieces"]):
                x = piece[5][1]  # (its key: level, x, top)
                floor = piece[9]
                water = (
                    "waterfall"
                    if floor["waterfall"]
                    else "wading"
                    if floor["surface"] is not None
                    else "underwater"
                )
                ice = floor["ice"] and (
                    "ice"
                    if floor["ice"] is True
                    else "ice " + " ".join(f"{a}-{b}" for a, b in floor["ice"])
                )
                tags = [
                    t
                    for t, on in (
                        ("night", floor["night"]),
                        (water, piece[4]),
                        (ice, ice),
                        ("teal outlines", floor["outlines"] == "teal"),
                        ("indoor", piece[3] and not piece[4] and lv["game"] != "SMW"),
                    )
                    if on
                ]
                label = f"{lv['name'] or '?'}, x={x}"
                self.scene_list.append(
                    (li, pi, label + (f" ({', '.join(tags)})" if tags else ""), x, tags)
                )
        order = {g: i for i, g in enumerate(GAMES)}
        # each level's world and place in it, as the Scenes tab lists them (stages.py)
        # every stage of each game, as the Scenes tab lists them (the Live list shows the same)
        # (self.stages: each game's maps by catalog level, as the Sheets tab lists them: stages.level_tree)
        self.stage_at, self.stages = {}, {}
        cat = LevelCatalog()
        level_of = level_editor.sheet_levels(cat)
        for game in self.games:
            self.stages[game] = stages.level_tree(game, level_of, cat)
            # (a map's world: its catalog level's, in the Games tab's order)
            worlds = stages.world_names(game, cat)
            for n, (sheet, folder, title) in enumerate(stages.stages_in_order(game, level_of, cat)):
                self.stage_at[sheet] = (n, worlds.get(level_of.get(sheet), "Other maps"), sheet)
        sheet_of = {
            (lv.get("game", "SMB1"), lv.get("name", "")): lv.get("sheet")
            for lv in self.theme.get("levels", [])
        }
        self.level_stage = [
            self.stage_at.get(
                sheet_of.get((lv["game"], lv["name"])), (len(self.stage_at), "Other maps", None)
            )
            for lv in self.scene.levels
        ]

        def natural(text):
            return [
                (0, int(t), "") if t.isdigit() else (1, 0, t.lower())
                for t in re.split(r"(\d+)", text)
            ]

        def key(item):
            li, pi = item[:2]
            lv = self.scene.levels[li]
            return (
                order.get(lv["game"], len(order)),
                self.level_stage[li][0],
                natural(lv["name"] or ""),
                lv["pieces"][pi][5][1],
            )

        self.scene_list.sort(key=key)

    def replay(self, req):
        """The Sprites tab's replay of an enemy being edited (sprite_picker.replay), in a
        scene of its own, made the first time and again when the theme's files change."""
        if getattr(self, "replay_scene", None) is None or self.replay_stamp != self._files_stamp():
            self.replay_stamp = self._files_stamp()
            looks = load_cast()
            names = [n for n in cast_names(self.cfg.get("cast") or ["smb1_mario"]) if n in looks]
            clock_cfg = self.cfg.get("clock", {})
            self.replay_scene = MarioScene(
                cast=[looks[n] for n in names],
                playlist_file=None,
                clock_size=clock_cfg.get("size", "small"),
                clock_corner=clock_cfg.get("corner", "top-left"),
            )
        return sprite_picker.replay(self.replay_scene, req)

    # --- frames ---------------------------------------------------------------------

    def frames(self, n, skip):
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

    def scene_index(self):
        s = self.scene
        return next(
            (
                i
                for i, (li, pi, *_) in enumerate(self.scene_list)
                if (li, pi) == (s.level_i, s.piece_i)
            ),
            None,
        )

    def level_mixes(self):
        """Each level's enemy mix as the scene uses it (after the stand-ins), and each
        scene's (piece's), with its group and which of it is added (its level's and its own
        "enemies": the rest is the group's pool) or held back; the level's mix is only listed
        where some scene uses it. [{"game", "name", "group", "group_name", "enemies", "adds",
        "held", "scenes": [{"x", "group", "group_name", "enemies", "adds", "held", "own"}]}]
        ("own": the scene's mix isn't its level's)."""
        cat = self.scene.level_catalog

        def named(game, gid):
            return (cat.group(game, gid) or {}).get("name", gid) if gid else None

        out = []
        for lv in self.scene.levels:
            scenes = [
                {
                    "x": piece[5][1],
                    "group": piece[9]["group"],
                    "group_name": named(lv["game"], piece[9]["group"]),
                    "enemies": piece[9]["enemies"],
                    "adds": piece[9]["adds"],
                    "held": piece[9]["held"],
                    "own": piece[9]["enemies"] != lv["enemies"],
                }
                for piece in lv["pieces"]
            ]
            shared = any(not sc["own"] for sc in scenes)
            out.append(
                {
                    "game": lv["game"],
                    "name": lv["name"] or "?",
                    "group": lv["group"],
                    "group_name": named(lv["game"], lv["group"]),
                    "enemies": lv["enemies"] if shared else {},
                    "adds": lv["adds"],
                    "held": lv["held"],
                    "scenes": scenes,
                }
            )
        return out

    def oneup_at(self, game, where):
        """The 1-up a game's levels show in a place ("overground", "underground" or
        "underwater"), as the scene cuts it, or None where it doesn't come in. Under water
        it needs colors of its own for it (MarioScene.oneup_here)."""
        one = self.scene.oneup_for(game, None if where == "overground" else where)
        if one is None or (
            where != "underground" and where != "overground" and where not in one["looks"]
        ):
            return None
        return one

    def oneups_info(self):
        """Each game's 1-up by place: the URL of its frame there (None where it doesn't come
        in), the URL of its "1UP" label (None if it has no 1-up), and where they are on
        their sheet (oneup_boxes)."""
        info = {}
        for game in GAMES:
            places = {
                w: (f"api/oneup?game={game}&where={w}" if self.oneup_at(game, w) else None)
                for w in ONEUP_PLACES
            }
            info[game] = {
                "places": places,
                **self.oneup_boxes(game, places),
                "label": f"api/oneup?game={game}&part=label"
                if self.scene.oneup_for(game)
                else None,
            }
        return info

    def oneup_boxes(self, game, places):
        """Where a game's 1-up frames (the places it comes in) and its "1UP" are on their
        sheets: {"sheet", "boxes": [{"name", "box": [x, y, w, h]}], "label_sheet"}; a frame
        used in more than one place is one box. {} if it has no 1-up."""
        one = self.scene.oneup_for(game)
        if one is None:
            return {}
        spec = one["spec"]
        w, h = (spec["size"], spec["size"]) if isinstance(spec["size"], int) else spec["size"]
        boxes = {}
        for where, url in places.items():
            if url:
                xy = tuple(
                    spec.get(where, spec["frame"]) if where != "overground" else spec["frame"]
                )
                boxes.setdefault(xy, []).append(where)
        out = [
            {"name": "1-up, " + " and ".join(names), "box": [*xy, w, h]}
            for xy, names in boxes.items()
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

    def oneup_image(self, game, part, where):
        """A game's 1-up frame in a place, or its "1UP" label, as the scene cuts them (a PIL
        image), or None."""
        if self.scene is None or game not in GAMES:
            return None
        if part == "label":
            one = self.scene.oneup_for(game)
            return one["label"].get() if one else None
        one = self.oneup_at(game, where)
        return one["frames"]["walk"][0].get() if one else None

    def info(self):
        s, h, e = self.scene, self.scene.hero, self.scene.enemy
        game = s.level["game"]
        cast = self.theme.get("games", {}).get(game, {}).get("cast") or []
        looks = s.casts.get(game) or []
        who = (
            cast[looks.index(h.look)] if h.look in looks and looks.index(h.look) < len(cast) else ""
        )
        sent = getattr(self, "sent_hero", None)
        if not who and sent and sent[0] is h.look:
            who = sent[1]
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
            "tour": self.tour_progress(),
            "notes": self._notes_shown(),
        }

    def floor_text(self):
        """What's underfoot and round him in this scene: water and ice (and the
        enemies' teal outlines, in SMB3's dark areas, and whether it has its own mix)."""
        s, h = self.scene, self.scene.hero
        parts = []
        if h.waterfall:
            parts.append("in a waterfall")
        elif h.water_top not in (None, float("inf")):
            tide = s.floor["tide"]
            rising = (
                ""
                if not s.level.get("floating")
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
        if s.floor["outlines"] == "teal":
            parts.append("enemies outlined in teal (a dark area)")
        if s.floor["enemies"] != s.level["enemies"]:
            parts.append("its own enemies (not the level's)")
        if s.floor["group"] != s.level["group"]:
            parts.append(f"its own group ({s.floor['group']})")
        return "; ".join(parts)

    # --- controls -------------------------------------------------------------------

    def state(self):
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
            "scene_games": [s.levels[li]["game"] for li, *_ in self.scene_list],
            "stages": self.stages,
            # for the Live page's list: by game, then level, then where in it
            "scene_list": [
                {
                    "game": s.levels[li]["game"],
                    "level": s.levels[li]["name"] or "?",
                    "x": x,
                    "tags": tags,
                    "world": self.level_stage[li][1],
                    "stage": self.level_stage[li][2],
                }
                for li, _, _, x, tags in self.scene_list
            ],
            "enemies": sorted(s.weights) + (["oneup"] if s.oneup else []),
            "all_enemies": sorted(s.enemy_kinds),
            "characters": Catalog().names(kind="character"),
            "auto": s.auto,
            "time": self.now.strftime("%Y-%m-%dT%H:%M:%S"),
            "clock_rate": self.clock_rate,
            "info": self.info(),
            "tour": self.tour_state(),
            "note": getattr(self, "note", ""),
        }

    def control(self, c):
        """A page's change (see _control). By hand, a scene change stops a tour."""
        halts = c.get("action") in TOUR_HALTS and self._run is not None
        changed = self._control(c)
        if halts:
            self._tour_stop("you moved the board")
        return changed

    def _control(self, c):
        s = self.scene
        act = c.get("action")
        self.note = ""
        if s is None:  # not enough sheets: only a reload can help
            if act not in ("reload", "games"):
                raise ValueError(self.lacking)
            if act == "games":
                self.games = [g for g in c.get("games", []) if g in GAMES] or self.games
            elif self._files_stamp() == self.stamp:
                return False
            self._build()
            self.gen += 1
            return True
        # any sprite by name: a character walks, an enemy comes in
        if act == "send":
            entry = Catalog().get(c.get("name"))
            if entry is None:
                raise ValueError(f"no sprite called {c.get('name')!r}")
            act = "hero" if entry.kind == "character" else "spawn"
            c = {"action": act, "name": entry.name, "kind": entry.name}
        if act == "games":
            games = [g for g in c.get("games", []) if g in GAMES]
            if games and games != self.games:
                self._tour_stop("the games in the mix changed")
                self.games = games
                self._build()
        elif act == "reload":
            if self._files_stamp() == self.stamp:
                return False  # nothing changed: carry on as we were
            self._tour_stop("the scenes were rebuilt")
            where = self.scene.level["pieces"][self.scene.piece_i][5]
            self._build()
            if self.scene is None:
                self.gen += 1
                return True
            spot = next(
                (
                    i
                    for i, (li, pi, *_) in enumerate(self.scene_list)
                    if self.scene.levels[li]["pieces"][pi][5] == where
                ),
                None,
            )
            if spot is not None:
                li, pi = self.scene_list[spot][:2]
                self.scene.goto(li, pi)
            self.note = "scenes reloaded"
        elif act == "goto":
            i = int(c["scene"]) % len(self.scene_list)
            li, pi = self.scene_list[i][:2]
            s.goto(li, pi)
        elif act == "next_scene":
            i = self.scene_index() or 0
            li, pi = self.scene_list[(i + int(c.get("by", 1))) % len(self.scene_list)][:2]
            s.goto(li, pi)
        elif act == "leave":
            s.on_piece = s.piece_seconds + 1  # he heads off once clear of a minute change
        elif act == "spawn":
            kind = c.get("kind")
            if s.enemy is not None:
                self.note = f"{s.enemy.kind} is still on: send it once that's dealt with"
            else:
                s.pending = None
                if kind == "oneup":
                    s._spawn_oneup()
                elif kind in s.enemy_kinds:
                    s._spawn(kind)
                if s.enemy is not None:
                    self.note = f"{s.enemy.kind} on its way" + (
                        "" if s.enemy.kind == kind else f" ({kind} can't come here)"
                    )
                elif s.pending:
                    self.note = f"{kind} comes once he's standing still"
                else:
                    self.note = f"{kind} can't come in right now"
        elif act == "hero":
            entry = Catalog().get(c.get("name"))
            if entry is None or entry.kind != "character":
                raise ValueError(f"no character {c.get('name')!r}")
            look = Catalog().look(entry.name)
            s.hero.look = look
            # (for the readout: he's not in this game's cast)
            self.sent_hero = (look, c["name"])
            self.note = f"{c['name']} walks this scene"
        elif act == "auto":
            s.auto = bool(c.get("on"))
        elif act == "time":
            if c.get("now"):
                self.now = datetime.now(self.tz)
            else:
                self.now = datetime.fromisoformat(c["time"]).replace(tzinfo=self.tz)
            s.shown = None  # the clock shows the new time at once
        elif act == "clock_rate":
            self.clock_rate = max(0.0, min(float(c["rate"]), 600.0))
        elif act == "tour":
            self._tour_start(c)
        elif act == "tour_stop":
            self._tour_stop()
        elif act == "tour_step":
            if self._run is None:
                raise ValueError("no tour is running")
            self._tour_advance("skipped", int(c.get("by", 1)))
        else:
            raise ValueError(f"unknown action {act!r}")
        self.gen += 1
        return True

    # --- the tour -------------------------------------------------------------------
    #
    # A tour goes through every scene of the games in the mix ("scenes"), or every enemy
    # in the first scene whose mix has it ("enemies"), and audits each the way
    # tools/check_scenes.py does. It steps on the simulated steps frames() makes, so it
    # runs at the page's pace and waits when the page does. Its scene changes don't bump
    # gen: the page keeps its picture.

    def _tour_items(self, mode):
        s = self.scene
        order = {g: i for i, g in enumerate(GAMES)}
        scenes = []  # (scene index, level's name, its enemy mix)
        for k, (li, pi, *_rest) in enumerate(self.scene_list):
            lv = s.levels[li]
            if lv["game"] in self.games:
                scenes.append((k, lv["name"] or "?", lv["pieces"][pi][9]["enemies"]))
        if mode == "scenes":
            return [
                {
                    "kind": None,
                    "scene": k,
                    "label": f"{name}, x {self.scene_list[k][3]}",
                    "scene_label": self.scene_list[k][2],
                }
                for k, name, _mix in scenes
            ]
        kinds = [
            k
            for k in s.enemy_kinds
            if k.split("_")[0].upper() in self.games and k not in ("oneup", "star")
        ]
        items = []
        for kind in sorted(
            kinds, key=lambda k: (order.get(k.split("_")[0].upper(), len(order)), k)
        ):
            hit = next((sc for sc in scenes if kind in sc[2]), None)
            if hit is None:
                items.append(
                    {
                        "kind": kind,
                        "scene": None,
                        "label": f"{kind} in no scene's mix",
                        "scene_label": None,
                    }
                )
            else:
                items.append(
                    {
                        "kind": kind,
                        "scene": hit[0],
                        "label": f"{kind} in {hit[1]}",
                        "scene_label": self.scene_list[hit[0]][2],
                    }
                )
        return items

    def _tour_start(self, c):
        mode = c.get("mode", "scenes")
        if mode not in ("scenes", "enemies"):
            raise ValueError(f"a tour goes through scenes or enemies, not {mode!r}")
        items = self._tour_items(mode)
        if not items:
            raise ValueError(
                "no scenes of the games in the mix"
                if mode == "scenes"
                else "no enemies of the games in the mix"
            )
        dwell = max(1.0, min(float(c.get("dwell", 10)), 600.0))
        self._tour_stop("a new tour")
        s = self.scene
        self._run = {
            "items": items,
            "prev_auto": s.auto,
            "rec": None,
            "kind": None,
            "sent": None,
            "e0": None,
            "t": 0.0,
            "t_sent": 0.0,
            "phase": "",
            "stuck": 0,
            "last": None,
            "clear": 0.0,
            "near": False,
        }
        self.tour = {
            "mode": mode,
            "dwell": dwell,
            "with_enemy": mode == "scenes" and bool(c.get("with_enemy")),
            "audit": bool(c.get("audit")),
            "notes": bool(c.get("notes")),
            "n": len(items),
            "i": 0,
            "label": "",
            "flagged": 0,
            "done": False,
            "stopped": False,
            "results": [],
        }
        # (no enemies of its own, nor walking on: the tour's own)
        s.auto = False
        self._tour_begin(0)
        self.note = f"Touring {len(items)} {'scenes' if mode == 'scenes' else 'enemies'}"

    def _tour_begin(self, i):
        """Start item i: its scene shown (an enemy item's enemy comes next, in the steps).
        An item that can't be shown is recorded and passed over; past the last, it's done."""
        run, tour = self._run, self.tour
        while i < len(run["items"]):
            it = run["items"][i]
            tour["i"], tour["label"] = i, it["label"]
            run.update(
                kind=it["kind"],
                sent=None,
                e0=None,
                t=0.0,
                t_sent=0.0,
                stuck=0,
                last=None,
                clear=0.0,
                near=False,
                phase="dwell" if tour["mode"] == "scenes" else "settle",
            )
            run["rec"] = {
                "n": i + 1,
                "item": it["label"],
                "scene": it["scene_label"],
                "kind": it["kind"],
                "came_in": None,
                "seen": False,
                "touched": 0,
                "stuck": None,
                "lasted": 0.0,
                "stomped": False,
                "ended": None,
                "error": None,
                "flags": [],
                "flagged": False,
            }
            if it["scene"] is None:
                self._tour_record("skipped")
                i += 1
                continue
            li, pi = self.scene_list[it["scene"]][:2]
            try:
                self.scene.goto(li, pi)
            except Exception as ex:
                log.exception("tour: %s", it["label"])
                run["rec"]["error"] = repr(ex)
                self._tour_record("error")
                i += 1
                continue
            return
        self._tour_finish()

    def _tour_advance(self, ended, by=1):
        """The item running ends (how: ended); the one by places on from it."""
        self._tour_record(ended)
        self._tour_begin(max(self.tour["i"] + by, 0))

    def _tour_record(self, ended):
        """The running item's result, with its audit (for the flags that count: the ones an
        item that ran its course can show; all of them when the audit is on)."""
        run, tour = self._run, self.tour
        rec = run["rec"]
        if rec is None:
            return
        run["rec"] = None
        e0 = run["e0"]
        rec.update(
            ended=ended,
            lasted=round(run["t"] - run["t_sent"], 1),
            stomped=bool(e0 is not None and e0.hit),
        )
        flags = []
        if rec["error"]:
            flags.append("error: " + rec["error"])
        if tour["audit"] and ended in TOUR_COMPLETE:
            if run["sent"] is not None:
                if e0 is None:
                    flags.append("did not come in")
                elif not rec["came_in"]:
                    flags.append(f"came in as {e0.kind}")
                elif not rec["seen"]:
                    flags.append("never really on screen")
            if rec["touched"] > 2:
                flags.append(f"touched him {rec['touched']} frames")
            if rec["stuck"]:
                flags.append(f"stuck: {rec['stuck']}")
            if ended == "timeout":
                flags.append(f"still going after {TOUR_RUN:.0f} s")
            if run["near"]:
                flags.append(
                    "the minute change is too near for its run (the clock's, not the scene's)"
                )
        rec["flags"], rec["flagged"] = flags, bool(flags)
        tour["results"] = sorted(
            [r for r in tour["results"] if r["n"] != rec["n"]] + [rec], key=lambda r: r["n"]
        )
        tour["flagged"] = sum(r["flagged"] for r in tour["results"])

    def _tour_send(self, kind):
        """Send this enemy in, as the Send button does (it comes once he's standing still, if it must)."""
        run, s = self._run, self.scene
        run.update(sent=kind, t_sent=run["t"], phase="come")
        run["rec"]["kind"] = kind
        s.pending = None
        if s.enemy is None:
            s._spawn(kind)

    def _tour_watch(self):
        """One simulated step of the tour: what he and any enemy did, for the audit, and
        whether the item is over."""
        run, tour, s = self._run, self.tour, self.scene
        rec, h = run["rec"], s.hero
        run["t"] += STEP
        if tour["notes"]:
            if h.notes is None:
                h.notes = []  # (a new hero: his notes start again)
            del h.notes[:-NOTES_KEPT]
        if run["sent"] is not None and run["e0"] is None and s.enemy is not None:
            run["e0"] = s.enemy
            rec["came_in"] = s.enemy.kind == run["sent"]
        if tour["audit"]:
            e0 = run["e0"]
            if e0 is not None and not rec["seen"]:
                rec["seen"] = _in_view(e0)
            if touching(s):
                rec["touched"] += 1
            st = (h.state, round(h.x))
            run["stuck"] = (
                run["stuck"] + 1
                if st == run["last"] and h.state in ("hunt", "kick", "shift")
                else 0
            )
            run["last"] = st
            if run["stuck"] > TOUR_STUCK and not rec["stuck"]:
                rec["stuck"] = f"{h.state} at x {round(h.x)}"
        if tour["mode"] == "scenes":
            self._tour_scene_step()
        else:
            self._tour_enemy_step()

    def _tour_scene_step(self):
        run, tour, s = self._run, self.tour, self.scene
        if tour["with_enemy"] and run["sent"] is None and run["t"] >= TOUR_SPAWN_AT:
            mix = s.weights
            if mix:
                kinds = list(mix)
                self._tour_send(random.choices(kinds, [mix[k] for k in kinds])[0])
        if run["t"] < tour["dwell"]:
            return
        if run["sent"] is None:
            self._tour_advance("dwell")
        else:  # (its enemy's arrival and run are watched through, past the dwell)
            self._tour_enemy_step()

    def _tour_enemy_step(self):
        run, s = self._run, self.scene
        if run["phase"] == "settle":
            if s.hero.state == "idle" or run["t"] >= TOUR_SETTLE:
                self._tour_send(run["kind"])
        elif run["phase"] == "come":
            if run["e0"] is not None:
                run["phase"] = "run"
            elif (s.enemy is None and s.pending is None) or run["t"] - run["t_sent"] >= TOUR_COME:
                # (an enemy the minute change is too near for its run is dropped, so it's no entry)
                run["near"] = run["sent"] in s.enemy_kinds and s._too_long(run["sent"])
                self._tour_advance("no entry")
                return
        if run["phase"] == "run":
            if run["t"] - run["t_sent"] >= TOUR_RUN:
                self._tour_advance("timeout")
            elif s.enemy is None and s.pending is None and not s.walking_off:
                run["clear"] += STEP  # (the panel clear for a second more, then on)
                if run["clear"] >= TOUR_AFTER:
                    self._tour_advance("gone")
            else:
                run["clear"] = 0.0

    def _tour_finish(self):
        run, tour = self._run, self.tour
        self.scene.auto = run["prev_auto"]
        if tour["notes"]:
            self.scene.hero.notes = None
        tour["done"] = True
        if not tour["stopped"]:
            tour["i"] = tour["n"]  # (a stopped tour keeps the item it was on)
        self._run = None

    def _tour_stop(self, why=None):
        if self._run is None:
            return
        self.tour["stopped"] = True
        self._tour_record("stopped")
        self._tour_finish()
        self.note = (
            "Tour stopped" + (f" ({why})" if why else "") + (f"; {self.note}" if self.note else "")
        )

    def _render(self):
        """One simulated step of the scene. While touring, the tour's step follows it; an item
        whose step raises is recorded as an error, and the tour goes on to the next."""
        while True:
            try:
                img = self.scene.render(self.now, STEP)
                if self._run is not None:
                    self._tour_watch()
                return img
            except Exception as ex:
                if self._run is None:
                    raise
                log.exception("tour: %s", self.tour["label"])
                if self._run["rec"] is not None:
                    self._run["rec"]["error"] = repr(ex)
                self._tour_advance("error")

    def tour_progress(self):
        """The tour's progress, small enough for every frame's readout (None if no tour)."""
        t = self.tour
        if t is None:
            return None
        return {
            "mode": t["mode"],
            "i": min(t["i"] + 1, t["n"]),
            "n": t["n"],
            "label": t["label"],
            "flagged_so_far": t["flagged"],
            "done": t["done"],
            "stopped": t["stopped"],
            "notes": t["notes"],
        }

    def tour_state(self):
        """The tour's progress and every result so far (None if no tour has been started)."""
        if self.tour is None:
            return None
        return dict(self.tour_progress(), results=list(self.tour["results"]))

    def _notes_shown(self):
        h = self.scene.hero
        if self.tour is None or not self.tour["notes"] or not h.notes:
            return []
        return [n["text"] for n in h.notes[-NOTES_SHOWN:]]


class Impact:
    """The one "what would it change?" running (tools/impact.py), in a process of its
    own, as it changes the tuning while it runs; a new one stops the last."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc, self.id, self.state = None, 0, {}

    def start(self, change):
        if "tune" in change:
            t = change["tune"]
            if t.get("value") is not None:
                t["value"] = tuning_editor._checked(t["game"], t["name"], t["value"])
        elif "enemy" in change:
            sprite_picker._check("enemy", change["enemy"]["name"], change["enemy"]["spec"])
        else:
            raise ValueError("a change is a game's value (tune) or an enemy's entry (enemy)")
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            self.id += 1
            self.state = {"id": self.id, "done": 0, "of": 0, "report": None, "error": None}
            self.proc = subprocess.Popen(
                [sys.executable, str(HERE / "tools" / "impact.py")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
            threading.Thread(
                target=self._follow, args=(self.proc, self.id, json.dumps(change)), daemon=True
            ).start()
            return self.id

    def _follow(self, proc, my, change):
        try:
            proc.stdin.write(change)
            proc.stdin.close()
        except OSError:
            pass
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                if self.id == my:
                    self.state.update(msg)
        err = proc.stderr.read().strip().splitlines()
        proc.wait()
        with self.lock:
            if self.id == my and self.state.get("report") is None:
                self.state["error"] = err[-1] if err else "it stopped"

    def get(self):
        with self.lock:
            return dict(self.state)


_thumbs = {}


def _thumb(path, size):
    """A PNG of the image no bigger than size (a box), for the image browser's lists."""
    from PIL import Image

    key = (str(path), path.stat().st_mtime, size)
    if key not in _thumbs:
        if len(_thumbs) > 2000:
            _thumbs.clear()
        with Image.open(path) as im:
            im = im.convert("RGBA")
            im.thumbnail((size, size), Image.NEAREST if max(im.size) <= size else Image.BILINEAR)
            buf = io.BytesIO()
            im.save(buf, "PNG")
        _thumbs[key] = buf.getvalue()
    return _thumbs[key]


class Handler(SimpleHTTPRequestHandler):
    board: Board = None
    impact = Impact()
    config_path: Path = HERE / "config.json"  # what the Settings page reads and writes
    env_path: Path = site_settings.ENV_FILE
    # the Settings page's commands only said, not run
    mock_commands = False
    running = threading.Lock()  # one deploy or restart at a time

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(PAGE_DIR), **kw)

    def log_message(self, fmt, *args):
        if "/api/frames" not in self.path:
            log.debug(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _png(self, path):
        self._png_bytes(path.read_bytes())

    def _png_bytes(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _png_image(self, img):
        """A PIL image, as a PNG."""
        buf = io.BytesIO()
        img.save(buf, "PNG")
        self._png_bytes(buf.getvalue())

    def _picker(self, method):
        """The scene picker's own handlers, with /scenes stripped off the path."""
        if self.path in ("/scenes", "/scenes?"):
            self.send_response(301)
            self.send_header("Location", "/scenes/")
            self.end_headers()
            return
        self.path = self.path[len("/scenes") :]
        getattr(picker.Handler, method)(self)

    def _settings(self):
        """The Settings page: what's set, where it's from, and whether this browser may change it."""
        env = site_settings.read_env(self.env_path)
        can, why, where = site_settings.access(self.client_address[0], self.headers, env)
        detected = site_settings.detected_mode()
        mode = site_settings.mode(env)
        try:
            names = Catalog(MANIFEST.parent).names(kind="character") if MANIFEST.exists() else []
        except Exception:  # (a broken manifest: no list, nothing else lost)
            names = []
        return {
            "can": can,
            "why": why,
            "where": where,
            "token_set": bool(env.get("STUDIO_TOKEN")),
            "mode": mode,
            "detected": detected,
            "set_mode": env.get("SPRITEBOARD_MODE", "auto") or "auto",
            "mock": self.mock_commands,
            "config_file": self._shown(self.config_path),
            "env_file": self._shown(self.env_path),
            "env_exists": self.env_path.exists(),
            "config_exists": self.config_path.exists(),
            "env": site_settings.env_settings(self.env_path),
            "board": site_settings.board_settings(self.config_path),
            "choices": {
                "games": list(site_settings.GAMES),
                "corners": list(site_settings.CORNERS),
                "gpio_mappings": list(site_settings.GPIO_MAPPINGS),
                "characters": [n for n in names if n.startswith("smb1_")],
                "timezones": sorted(site_settings.available_timezones()),
            },
            "listening": self.server.server_address[0],
        }

    @staticmethod
    def _shown(path):
        try:
            return str(path.resolve().relative_to(HERE))
        except ValueError:
            return str(path)

    def _settings_post(self, path):
        env = site_settings.read_env(self.env_path)
        can, why, where = site_settings.access(self.client_address[0], self.headers, env)
        if not site_settings.request_ok(self.headers):
            return self._json(
                {"ok": False, "error": "that didn't come from the studio's own page"}, 403
            )
        if not can:
            return self._json({"ok": False, "error": f"Not allowed: {why}."}, 403)
        try:
            req = json.loads(
                self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1 << 20)) or b"{}"
            )
        except ValueError:
            return self._json({"ok": False, "error": "not JSON"}, 400)
        if path == "/api/settings/save":
            return self._settings_save(req, local=where == "local")
        action = req.get("action")
        mode = site_settings.mode(env)
        actions = {
            "dev": {"deploy": "deploy", "restart": "restart_remote", "status": "status_remote"},
            "pi": {"restart": "restart_local", "status": "status_local"},
        }[mode]
        if action not in actions:
            return self._json(
                {
                    "ok": False,
                    "error": f"there's no {action!r} here (the studio is in {mode} mode)",
                },
                400,
            )
        try:
            argvs = site_settings.commands(
                actions[action],
                env,
                self.config_path,
                dry_run=bool(req.get("dry_run")),
                config_too=bool(req.get("config_too")),
            )
            if action == "deploy" and req.get("restart") and not req.get("dry_run"):
                argvs += site_settings.commands("restart_remote", env)
        except ValueError as err:
            return self._json({"ok": False, "error": str(err)}, 400)
        if not self.running.acquire(blocking=False):
            return self._json(
                {"ok": False, "error": "another deploy or restart is still going"}, 409
            )
        try:
            log.info("settings: %s (%s)%s", action, mode, " [mock]" if self.mock_commands else "")
            steps = site_settings.run(argvs, mock=self.mock_commands)
        finally:
            self.running.release()
        return self._json(
            {
                "ok": all(st["code"] == 0 for st in steps)
                and len(steps) == len(argvs)
                or action == "status",
                "steps": steps,
                "mock": self.mock_commands,
            }
        )

    def _settings_save(self, req, local=False):
        out = {}
        try:
            changes, now = {}, site_settings.read_env(self.env_path)
            for key, value in (req.get("env") or {}).items():
                if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    raise ValueError(f"{key}: not a setting")
                if site_settings.is_secret(key) and value == "":
                    continue  # a secret left blank stays as it was
                value = site_settings.check_env(key, value)
                if key in site_settings.LOCAL_ONLY and value != now.get(key, "") and not local:
                    raise ValueError(
                        f"{key}: only this machine can change it (it runs a command on the Pi)"
                    )
                if value != now.get(key, "") and not (
                    value == "auto" and key == "SPRITEBOARD_MODE" and key not in now
                ):
                    changes[key] = value  # (only what changed: the rest stays as written)
            for key in req.get("clear") or []:  # secrets the page asked to unset
                if key in now:
                    changes[key] = None
            if "board" in req:
                names = (
                    Catalog(MANIFEST.parent).names(kind="character") if MANIFEST.exists() else []
                )
                board = dict(req["board"], cast=cast_names(req["board"].get("cast") or []))
                site_settings.save_board(self.config_path, board, names)
                out["board_saved"] = True
            if changes:
                if not self.env_path.exists() and site_settings.ENV_EXAMPLE.exists():
                    # its comments, to start
                    self.env_path.write_text(site_settings.ENV_EXAMPLE.read_text())
                site_settings.write_env(changes, self.env_path)
                out["env_saved"] = sorted(changes)
        except (KeyError, ValueError, TypeError) as err:
            return self._json({"ok": False, "error": str(err)}, 400)
        if out.get("board_saved"):
            b = self.board
            with b.lock:  # the studio's board, with the new settings
                b.cfg = load_config(self.config_path)
                use_sheets(b.cfg.get("sprites_dir"))
                b.tz, b.games = local_zone(b.cfg.get("timezone")), list(b.cfg.get("games") or GAMES)
                b.now = datetime.now(b.tz)
                b.stamp = None  # (so the reload builds it over again)
                b.control({"action": "reload"})
        return self._json(dict(self._settings(), ok=True, **out))

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        b = self.board
        if url.path == "/scenes" or url.path.startswith("/scenes/"):
            return self._picker("do_GET")
        if url.path.startswith("/sheets/"):  # a sprite sheet, for the Sprites tab
            found = find_sheet(unquote(url.path[len("/sheets/") :]))  # (by its ID)
            if found is None:
                return self.send_error(404)
            return self._png(found)
        if url.path == "/api/sprites":
            state = sprite_picker.state()
            # the levels and 1-ups as the scene uses them
            with b.lock:
                if b.scene is not None:
                    levels = b.level_mixes()
                    state.update(used_in=enemy_uses(levels), oneups=b.oneups_info())
            return self._json(state)
        # a 1-up's frame in a place, or its "1UP" label
        if url.path == "/api/oneup":
            with b.lock:
                img = b.oneup_image(
                    q.get("game", [""])[0],
                    q.get("part", ["frame"])[0],
                    q.get("where", ["overground"])[0],
                )
            if img is None:
                return self.send_error(404)
            return self._png_image(img)
        if url.path == "/api/sheets":
            return self._json(sheet_mapper.state())
        if url.path == "/api/impact":
            return self._json(self.impact.get())
        if url.path == "/api/settings":
            return self._json(self._settings())
        if url.path == "/api/games":
            with b.lock:  # (it reads the tuning over again)
                return self._json(tuning_editor.state())
        if url.path == "/api/sheets/detail":
            return self._json(sheet_mapper.detail(q.get("id", [""])[0]))
        # a stage's areas, its scenes and the game's levels
        if url.path == "/api/sheets/areas":
            sheet = q.get("id", [""])[0]
            if not sheet.startswith(("smb1/", "smb3/", "smw/")):
                return self._json({"error": "not a sheet"}, 400)
            return self._json(level_editor.areas_state(sheet))
        if url.path == "/api/levels":  # a game's levels and groups
            return self._json(level_editor.catalog_state(q.get("game", ["SMB1"])[0]))
        # any PNG in sprites_dir, by its path there
        if url.path == "/api/sheets/file":
            found = sheet_mapper.file_path(q.get("path", [""])[0])
            if found is None:
                return self.send_error(404)
            # (a small one, for the image browser's lists)
            if q.get("thumb", [""])[0].isdigit():
                return self._png_bytes(_thumb(found, min(int(q["thumb"][0]), 512)))
            return self._png(found)
        if url.path in ("/api/catalog", "/api/images", "/api/images/info"):  # the Games tab
            try:
                return self._json(
                    game_editor.state(q.get("game", ["SMB1"])[0])
                    if url.path == "/api/catalog"
                    else game_editor.images(q.get("game", ["SMB1"])[0])
                    if url.path == "/api/images"
                    else game_editor.image_info(q.get("path", [""])[0])
                )
            except ValueError as err:
                return self._json({"error": str(err)}, 400)
        if url.path == "/api/state":
            with b.lock:
                return self._json(b.state())
        if url.path == "/api/tour":
            with b.lock:
                return self._json(b.tour_state())
        if url.path == "/api/frames":
            n = max(1, min(int(q.get("n", ["10"])[0]), MAX_BATCH))
            skip = max(1, min(int(q.get("skip", ["1"])[0]), MAX_SKIP))
            with b.lock:
                gen = b.gen
                return self._json(
                    {"gen": gen, "w": W, "h": H, "fps": FPS, "frames": b.frames(n, skip)}
                )
        if url.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path in ("/api/settings/save", "/api/settings/run"):
            return self._settings_post(urlparse(self.path).path)
        if urlparse(self.path).path.startswith("/scenes/"):
            return self._picker("do_POST")
        if urlparse(self.path).path in (
            "/api/sheets/choose",
            "/api/catalog/save",
            "/api/images/associate",
            "/api/images/unassociate",
        ):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            work = {
                "/api/sheets/choose": sheet_mapper.choose,
                "/api/catalog/save": game_editor.save,
                "/api/images/associate": game_editor.associate,
                "/api/images/unassociate": game_editor.unassociate,
            }[urlparse(self.path).path]
            try:
                out = work(req)
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
            with self.board.lock:  # the board, with the sheets as they are now
                self.board.control({"action": "reload"})
            return self._json(out)
        if urlparse(self.path).path in (
            "/api/sheets/areas/save",
            "/api/sheets/map/save",
            "/api/sheets/name/save",
            "/api/sheets/motion/save",
        ):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                out = {
                    "/api/sheets/areas/save": level_editor.save_areas,
                    "/api/sheets/map/save": level_editor.save_map,
                    "/api/sheets/name/save": level_editor.save_name,
                    "/api/sheets/motion/save": level_editor.save_motion,
                }[urlparse(self.path).path](req)
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
            with self.board.lock:  # the board, with the areas and map as saved
                self.board.control({"action": "reload"})
            return self._json(out)
        if urlparse(self.path).path == "/api/impact":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                return self._json({"ok": True, "id": self.impact.start(req)})
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
        if urlparse(self.path).path == "/api/games/save":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                out = tuning_editor.save(req)
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
            with self.board.lock:  # the board, tuned as saved
                self.board.control({"action": "reload"})
            return self._json(out)
        if urlparse(self.path).path == "/api/sprites/replay":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                # (the replay's scene shares the random numbers)
                with self.board.lock:
                    return self._json(self.board.replay(req))
            except (KeyError, ValueError, TypeError, NotEnough) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
        if urlparse(self.path).path in (
            "/api/sprites/save",
            "/api/sprites/settings",
            "/api/sprites/revert",
        ):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if urlparse(self.path).path.endswith("/settings"):
                    return self._json(sprite_picker.settings(req))
                if urlparse(self.path).path.endswith("/revert"):
                    return self._json(sprite_picker.revert(req))
                return self._json(sprite_picker.save(req))
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"ok": False, "error": str(err)}, 400)
        if urlparse(self.path).path != "/api/control":
            return self._json({"error": "not found"}, 404)
        c = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        b = self.board
        with b.lock:
            try:
                changed = b.control(c)
            except (KeyError, ValueError, TypeError) as err:
                return self._json({"error": str(err)}, 400)
            return self._json(dict(b.state(), changed=changed))


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to open it to the network")
    ap.add_argument(
        "--env",
        type=Path,
        default=site_settings.ENV_FILE,
        help="the .env the Settings page reads and writes",
    )
    ap.add_argument(
        "--mock-commands",
        action="store_true",
        help="the Settings page says what it would deploy or restart, and runs nothing",
    )
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = load_config(args.config)
    # where the sprite sheets are, if not in spriteboard/sprites
    use_sheets(cfg.get("sprites_dir"))
    Handler.board = Board(cfg)
    Handler.config_path, Handler.env_path, Handler.mock_commands = (
        args.config,
        args.env,
        args.mock_commands,
    )
    if Handler.board.lacking:
        log.warning("%s: the Sheets tab says which file is which", Handler.board.lacking)
    server = Server((args.host, args.port), Handler)
    log.info(
        "studio on http://%s:%d", "localhost" if args.host == "127.0.0.1" else args.host, args.port
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("studio stopped")
    finally:
        server.server_close()


class Server(ThreadingHTTPServer):
    """The studio's server, quiet about a browser hanging up mid-request (a reload, a
    page change, a tab closed, an idle connection dropped): nothing's wrong then."""

    daemon_threads = True  # (Ctrl-C needn't wait on a page's open requests)

    def handle_error(self, request, client_address):
        if isinstance(
            sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)
        ):
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    main()
