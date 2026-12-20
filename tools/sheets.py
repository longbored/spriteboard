#!/usr/bin/env python3
"""The sprite sheets: which ones the board can use, which are here, and what each adds.

The sheets aren't in the repo. Download the ones you want (The Spriters Resource has
them, in a browser: the site doesn't take scripts; or anywhere else), and say which
file is which sheet in the studio's Sheets tab, or in sheets.json by hand
(sheets.example.json has this repo's own names and layout).

  python tools/sheets.py status          # per game: what's here, the missing that add the most
  python tools/sheets.py status --all    # ...every sheet
  python tools/sheets.py open SMW        # the game's page on The Spriters Resource, in your browser

Every sheet is optional: the board runs with a level, a hero and an enemy, and uses
whatever else is here.
"""

import argparse
import json
import sys
import webbrowser
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spriteboard.catalog import GAMES, game_of
from spriteboard.mario.levels import LevelCatalog
from spriteboard.sheets import (
    BUILT,
    SPRITES_DIR,
    find_sheet,
    load_characters,
    load_theme,
    sheet_map,
    use_sheets,
)

# the games' Spriters Resource pages are in games.example.json ("page"); these are for if it's gone
FALLBACK_PAGES = {
    "SMB1": "https://www.spriters-resource.com/nes/supermariobros/",
    "SMB3": "https://www.spriters-resource.com/nes/supermariobros3/",
    "SMW": "https://www.spriters-resource.com/snes/smarioworld/",
}
SHOWN = 8  # missing sheets listed per game, most useful first (--all: every one)
WORDS = {
    "hero": ("hero", "heroes"),
    "enemy": ("enemy", "enemies"),
    "level": ("level map", "level maps"),
    "scenes": ("level's scenes", "levels' scenes"),
    "extra": ("extra", "extras"),
}


def pages():
    """{game: its page on The Spriters Resource}: the catalog's, else the built-in one."""
    try:
        found = {g: spec["page"] for g, spec in LevelCatalog().games.items() if spec.get("page")}
    except (OSError, ValueError):
        found = {}
    return {**FALLBACK_PAGES, **found}


def maps_pages():
    """{game: where its level maps are}, for a game whose maps aren't got from its page."""
    try:
        games = LevelCatalog().games
    except (OSError, ValueError):
        return {}
    return {g: spec["maps_page"] for g, spec in games.items() if spec.get("maps_page")}


def sheets_in(obj):
    """Every sheet ID named anywhere in this bit of JSON."""
    if isinstance(obj, dict):
        for v in obj.values():
            yield from sheets_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from sheets_in(v)
    elif isinstance(obj, str) and obj in sheet_map():
        yield obj


class Uses:
    """Every sheet the board's JSON names, and what each is for."""

    def __init__(self, folder=SPRITES_DIR):
        theme = load_theme(folder / "mario.json")
        chars = load_characters(folder / "characters.json")
        scenes_file = folder / "scenes.json"
        scenes = json.loads(scenes_file.read_text()) if scenes_file.exists() else {"scenes": []}
        self.uses = defaultdict(list)  # sheet: [(what, name), ...]
        self.heroes = {n: s["sheet"] for n, s in chars.items() if not n.startswith("_")}
        self.enemies = {n: s["sheet"] for n, s in theme["enemies"].items() if not n.startswith("_")}
        for n, sheet in self.heroes.items():
            self.uses[sheet].append(("hero", n))
        for n, sheet in self.enemies.items():
            self.uses[sheet].append(("enemy", n))
        # a level is there with its map, or with every sheet one of its scenes is built from
        built = defaultdict(list)
        for sc in scenes["scenes"]:
            need = set(sheets_in({k: v for k, v in sc.items() if k != "level"}))
            if "anims" in sc:
                need.add(scenes["tile_anims"]["sheet"])
            # a scene that also needs a sheet built here (the SMW backgrounds' atlas) comes from
            # downloads only once that's built: until then it's not theirs to add
            if all(s not in BUILT or find_sheet(s) for s in need):
                built[sc["level"]].append(need)
        self.levels = {}  # name: (game, map, [sheets of each built scene])
        for lv in theme["levels"]:
            self.levels[lv["name"]] = (
                lv.get("game", "SMB1"),
                lv["sheet"],
                built.get(lv["name"], []),
            )
            self.uses[lv["sheet"]].append(("level", lv["name"]))
            for sheet in {s for need in built.get(lv["name"], []) for s in need}:
                self.uses[sheet].append(("scenes", lv["name"]))
        rest = {k: v for k, v in theme.items() if k not in ("levels", "enemies")}
        for game, spec in rest.pop("games", {}).items():
            for what, part in spec.items():
                for sheet in sheets_in(part):
                    self.uses[sheet].append(("extra", f"{game} {what}"))
        for what, part in rest.items():
            for sheet in sheets_in(part):
                self.uses[sheet].append(("extra", what))

    def level_here(self, name):
        _, map_, built = self.levels[name]
        return bool(find_sheet(map_)) or any(all(find_sheet(s) for s in need) for need in built)


def unlocks(uses):
    """What a sheet adds, in a few words: "3 enemies (goomba, ...)"."""
    kinds = defaultdict(list)
    for what, name in uses:
        name = name.split(" ", 1)[1] if name.split(" ", 1)[0] in GAMES else name.split("_", 1)[-1]
        if name not in kinds[what]:
            kinds[what].append(name)
    out = []
    for what, (one, many) in WORDS.items():
        names = kinds.get(what)
        if names:
            listed = ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")
            out.append(f"{len(names)} {one if len(names) == 1 else many} ({listed})")
    return "; ".join(out)


def status(u, show_all):
    page, maps = pages(), maps_pages()
    have = {"level": False, "hero": False, "enemy": False}
    for game in GAMES:
        heroes = [n for n, s in u.heroes.items() if game_of(s) == game]
        enemies = [n for n, s in u.enemies.items() if game_of(s) == game]
        levels = [n for n, (g, _, _) in u.levels.items() if g == game]
        h = sum(bool(find_sheet(u.heroes[n])) for n in heroes)
        e = sum(bool(find_sheet(u.enemies[n])) for n in enemies)
        lv = sum(u.level_here(n) for n in levels)
        have["hero"] |= h > 0
        have["enemy"] |= e > 0
        have["level"] |= lv > 0
        sheets = sorted(
            (s for s in u.uses if s not in BUILT and game_of(s) == game),
            key=lambda s: (-len(u.uses[s]), s),
        )
        present = [s for s in sheets if find_sheet(s)]
        print(f"{game}  {page.get(game, '')}")
        if game in maps:
            print(f"  its level maps: {maps[game]}")
        print(
            f"  {len(present)} of {len(sheets)} sheets: {h}/{len(heroes)} heroes, {e}/{len(enemies)} enemies, "
            f"{lv}/{len(levels)} levels"
        )
        listed = sheets if show_all else [s for s in sheets if not find_sheet(s)][:SHOWN]
        if listed and not show_all:
            print("  missing, most useful first:")
        for s in listed:
            print(f"    {'✓' if find_sheet(s) else '✗'} {s}: {unlocks(u.uses[s])}")
        rest = len(sheets) - len(present) - (0 if show_all else len(listed))
        if rest > 0:
            print(f"    ... and {rest} more (--all lists them)")
        for s in sorted(s for s in u.uses if s in BUILT and game_of(s) == game):
            print(f"  {'✓' if find_sheet(s) else '✗'} {s}: made by {BUILT[s]}")
        print()
    missing = [k for k, v in have.items() if not v]
    print(
        "The board runs: it has a level, a hero and an enemy."
        if not missing
        else f"Not enough to run yet: no {', no '.join(missing)} (with less, it shows just the clock)."
    )


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", type=Path, default=ROOT / "config.json", help="for its sprites_dir")
    sub = ap.add_subparsers(dest="command", required=True)
    st = sub.add_parser("status", help="what's here, what's missing, what each sheet adds")
    st.add_argument(
        "--all", action="store_true", help="every sheet, not just the most useful missing"
    )
    op = sub.add_parser(
        "open", help="open the games' pages on The Spriters Resource in your browser"
    )
    op.add_argument("games", nargs="*", metavar="GAME", help="SMB1, SMB3, SMW (all three if none)")
    args = ap.parse_args()

    if args.command == "open":
        cfg = json.loads(args.config.read_text()) if args.config.exists() else {}
        use_sheets(cfg.get("sprites_dir"))
        page = pages()
        games = [g.upper() for g in args.games] or list(GAMES)
        if set(games) - set(page):
            sys.exit(f"no page for {', '.join(sorted(set(games) - set(page)))}: SMB1, SMB3 or SMW")
        for game in games:
            print(f"opening {page[game]}")
            webbrowser.open(page[game])
        return
    cfg = json.loads(args.config.read_text()) if args.config.exists() else {}
    use_sheets(cfg.get("sprites_dir"))
    status(Uses(), args.all)


if __name__ == "__main__":
    main()
