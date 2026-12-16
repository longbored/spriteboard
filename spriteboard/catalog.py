"""Every sprite by name: one lookup for the characters (sprites/characters.json) and
the enemies (sprites/mario.json's "enemies").

A name is its game, then what it is (smb1_mario, smw_koopa_red, smb3_cheep_swim),
so one name finds one sprite whichever file it's in:

    cat = Catalog()
    cat["smw_luigi"].kind              # "character"
    cat.look("smw_luigi")              # a Look, for the hero
    cat.frames("smb1_goomba")          # {"walk": [Sprite, Sprite], "squished": Sprite}
    cat.frames("smb1_goomba", "castle")
    cat.names(kind="enemy", game="SMW")

Sheets are opened once per catalog and shared by everything cut from them. A
sheet that isn't here raises MissingSheet; available(name) says beforehand.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .sheets import (
    SPRITES_DIR,
    Look,
    _cut,
    find_sheet,
    load_characters,
    load_theme,
    open_sheet,
    recolor,
)
from .sprites import Sprite

GAMES = ("SMB1", "SMB3", "SMW")
VARIANTS = ("underground", "castle")  # an enemy's frames again in those levels' colors


def game_of(sheet):
    """The game a sheet is from (its ID's first part: "smw/..." is SMW's), or "other"."""
    top = sheet.split("/", 1)[0].upper()
    return top if top in GAMES else "other"


def prefix(game):
    """What a name starts with in this game (smw_koopa_red, smb3_mario); "" for no game."""
    return "" if game == "other" else game.lower() + "_"


@dataclass(frozen=True)
class Entry:
    name: str
    kind: str  # "character" or "enemy"
    game: str  # "SMB1", "SMB3", "SMW" or "other"
    spec: dict  # its entry as the file has it

    @property
    def short(self):
        """Its name without the game's prefix (koopa_red)."""
        p = prefix(self.game)
        return self.name[len(p) :] if self.name.startswith(p) else self.name


class Catalog:
    def __init__(self, folder=SPRITES_DIR):
        self.folder = Path(folder)
        self._sheets = {}
        self._entries = {}
        chars = self.folder / "characters.json"
        theme = self.folder / "mario.json"
        for kind, path, key in (("character", chars, None), ("enemy", theme, "enemies")):
            if not path.exists():
                continue
            # (with sprites.json's over them)
            data = load_theme(path) if key else load_characters(path)
            for name, spec in (data[key] if key else data).items():
                if name.startswith("_"):
                    continue
                if name in self._entries:
                    raise ValueError(f"{name} is both a {self._entries[name].kind} and an {kind}")
                self._entries[name] = Entry(name, kind, game_of(spec["sheet"]), spec)

    # --- finding them ---------------------------------------------------------------

    def __getitem__(self, name):
        try:
            return self._entries[name]
        except KeyError:
            raise KeyError(f"no sprite called {name!r}") from None

    def __contains__(self, name):
        return name in self._entries

    def get(self, name, default=None):
        return self._entries.get(name, default)

    def entries(self, kind=None, game=None):
        return [
            e
            for e in self._entries.values()
            if (kind is None or e.kind == kind) and (game is None or e.game == game)
        ]

    def names(self, kind=None, game=None):
        return [e.name for e in self.entries(kind, game)]

    def put(self, name, kind, spec):
        """Use this entry for this sprite (new, or in place of the file's)."""
        self._entries[name] = Entry(name, kind, game_of(spec["sheet"]), spec)

    # --- cutting them out -----------------------------------------------------------

    def has(self, path):
        """Whether this sheet is here (find_sheet)."""
        return path in self._sheets or find_sheet(path) is not None

    def available(self, name):
        """Whether this sprite's sheet is here."""
        return self.has(self[name].spec["sheet"])

    def sheet(self, path, recolored=None):
        """A sheet (by its ID), opened once; MissingSheet if it isn't here. recolored:
        [[from, to], ...] colors swapped (an entry's "recolor")."""
        key = (path, json.dumps(recolored)) if recolored else path
        if key not in self._sheets:
            self._sheets[key] = (
                recolor(self.sheet(path), recolored)
                if recolored
                else open_sheet(path).convert("RGBA")
            )
        return self._sheets[key]

    def source(self, spec):
        """The sheet an entry's frames are cut from: its "sheet", with its "recolor"."""
        return self.sheet(spec["sheet"], spec.get("recolor"))

    def frames(self, name, variant="frames"):
        """Its frames as Sprites, by frame name: a list for an animation, else one.
        variant: "frames", or an enemy's "underground" / "castle" colors."""
        spec = self[name].spec
        src, size, key = self.source(spec), spec["size"], spec.get("transparent")
        return {
            fname: (
                [_cut(src, o, size, key) for o in origins]
                if isinstance(origins[0], list)
                else _cut(src, origins, size, key)
            )
            for fname, origins in spec[variant].items()
        }

    def look(self, name):
        """A character, as the hero draws it (frames turned to face right)."""
        e = self[name]
        if e.kind != "character":
            raise KeyError(f"{name} is an {e.kind}, not a character")
        spec = e.spec
        mirror = spec.get("faces") == "left"  # (the SMB3 sheet draws them facing left)

        def right(s):
            return Sprite.from_image(s.image.transpose(Image.FLIP_LEFT_RIGHT)) if mirror else s

        f = {
            k: ([right(s) for s in v] if isinstance(v, list) else right(v))
            for k, v in self.frames(name).items()
        }

        def one(k):
            v = f.get(k)
            return v[0] if isinstance(v, list) else v

        def many(k):
            v = f.get(k, [])
            return v if isinstance(v, list) else [v]

        return Look(
            stand=one("stand"),
            walk=many("walk"),
            skid=one("skid"),
            jump=one("jump"),
            spin=many("spin"),
            kick=one("kick"),
            duck=one("duck"),
            look_up=one("look_up"),
            dust=many("dust"),
            kick_fx=many("kick_fx"),
            run=many("run"),
            swim=many("swim"),
            pipe=one("pipe"),
            walk_frame_time=spec.get("walk_frame_time", 0.1),
            speed=spec.get("speed", 7.0),
        )
