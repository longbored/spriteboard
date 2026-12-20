"""Characters and sprites cut from sheets, described by sprites/characters.json (docs/DATA.md).

Only "stand" is required. Frames should face right ("faces": "left" if the sheet draws them the
other way); they're mirrored for walking left.
"""

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from .sprites import Sprite

SPRITES_DIR = Path(__file__).resolve().parent / "sprites"
MANIFEST = SPRITES_DIR / "characters.json"

ROOT = SPRITES_DIR.parent.parent
# The JSON calls each sheet by an ID ("smw/characters/mario"); only these maps name files.
# sheets.json (yours) is read over sheets.example.json; paths are relative to sprites_dir.
MAP_EXAMPLE = ROOT / "sheets.example.json"
MAP_LOCAL = ROOT / "sheets.json"
# sheets made here from the others, and what makes them
BUILT = {
    "smw/built/scenes": "tools/build_scenes.py",
    "smw/built/scene-tiles": "tools/build_scenes.py",
    "smw/built/scene-water": "tools/build_scenes.py",
    "smb3/built/scene-tiles": "tools/build_scenes.py",
}
# Your own sprites: sprites.json is read over the repo's entries, by name (sprite_overrides()).
SPRITES_LOCAL = ROOT / "sprites.json"
# The sheets' folder, for the programs this one starts: use_sheets() sets it, they read it.
VAR = "SPRITEBOARD_SPRITES"
_where = {
    "dir": Path(os.environ.get(VAR) or SPRITES_DIR),
    "local": MAP_LOCAL,
    "map": None,
    "renamed": {},
    "sprites": SPRITES_LOCAL,
}


class MissingSheet(FileNotFoundError):
    """A sheet the JSON names that isn't here: not in the map, or no such file."""


def use_sheets(sprites_dir=None, local=MAP_LOCAL, sprites=SPRITES_LOCAL):
    """Where the sheets are (the config's "sprites_dir"; spriteboard/sprites if None), your
    map of names to read over the example's, and your own sprites' file."""
    if sprites_dir:
        os.environ[VAR] = str(Path(sprites_dir).expanduser().resolve())
    else:
        os.environ.pop(VAR, None)
    _where.update(
        dir=Path(sprites_dir).expanduser() if sprites_dir else SPRITES_DIR,
        local=Path(local),
        map=None,
        sprites=Path(sprites),
    )


def use_config(path=ROOT / "config.json"):
    """use_sheets() with the folder a config names, for a tool run by itself (one the studio
    started has the studio's already)."""
    if VAR not in os.environ:
        path = Path(path)
        use_sheets(json.loads(path.read_text()).get("sprites_dir") if path.exists() else None)


def sprites_dir():
    return _where["dir"]


def sheet_map():
    """{sheet ID: file}: sheets.json's over sheets.example.json's (a null: none for that sheet)."""
    if _where["map"] is None:
        merged, renamed = {}, {}
        for f in (MAP_EXAMPLE, _where["local"]):
            if f.exists():
                data = json.loads(f.read_text())
                merged.update(data.get("sheets", {}))
                renamed.update(data.get("renamed", {}))
        _where["map"] = {k: v for k, v in merged.items() if v}
        _where["renamed"] = renamed
    return _where["map"]


def sheet_ids(prefix=""):
    return sorted(k for k in sheet_map() if k.startswith(prefix))


def _name_key(name):
    """What a download's called, however the site has its stages filed: "World 1 Stages - 1-1.png"
    was one, and is now "Stages - World 1-1.png"; "Grass Land Stages - 1-1.png" is "Grass Land -
    World 1-1.png". SMB3's maps as they're shared whole are "World 1 - Grass Land - 1-01.png"."""
    name = name.lower()
    name = re.sub(
        r"^world \d - [a-z]+ land - (\d-)0?", r"nes - super mario bros. 3 - stages - \1", name
    )
    name = re.sub(r" - [^-]*\bstages - ", " - stages - ", name)
    return re.sub(r" - (stages|[a-z]+ land) - world (?=\d+-)", " - stages - ", name)


def _by_name():
    """{its file name, and its _name_key: path} of every PNG in the sheets' folder, looked for again
    after a second (a studio is open while they're dropped in)."""
    root, (of, at, found) = _where["dir"], _where.get("names", (None, 0, {}))
    if of != root or time.monotonic() - at > 1:
        found = {}
        for p in sorted(root.rglob("*.png")):
            found.setdefault(p.name, p)
            found.setdefault(_name_key(p.name), p)
        _where["names"] = root, time.monotonic(), found
    return found


def sheet_path(sheet):
    """Where this sheet's file is, or would go (a built one); None if the maps don't have it.
    One that isn't in its folder is found by its name in any other."""
    name = sheet_map().get(sheet)
    if not name:
        return None
    path = _where["dir"] / Path(name).expanduser()
    if sheet in BUILT or path.is_file():
        return path
    by_name = _by_name()
    for called in filter(None, (path.name, _where["renamed"].get(sheet))):
        if found := by_name.get(called) or by_name.get(_name_key(called)):
            return found
    return path


def sheet_file(sheet):
    """sheet_path() as the maps write it: from sprites_dir, if it's in there."""
    path = sheet_path(sheet)
    root = _where["dir"]
    return (
        None if path is None else str(path.relative_to(root) if path.is_relative_to(root) else path)
    )


def find_sheet(sheet):
    path = sheet_path(sheet)
    return path if path is not None and path.is_file() else None


def open_sheet(sheet):
    path = find_sheet(sheet)
    if path is None:
        raise MissingSheet(f"no sheet {sheet!r}" + ("" if sheet in sheet_map() else " in the maps"))
    return Image.open(path)


def local_map():
    local = _where["local"]
    return json.loads(local.read_text()).get("sheets", {}) if local.exists() else {}


def set_sheet(sheet, name):
    """Save which file is this sheet in sheets.json (name relative to sprites_dir, or a full
    path). None says it has none: a null where sheets.example.json names a file for it, else
    its entry is taken out."""
    local = _where["local"]
    data = (
        json.loads(local.read_text())
        if local.exists()
        else {
            "_comment": "Which file is which sprite sheet, as you've named them (see sheets.example.json)."
        }
    )
    data.setdefault("sheets", {})[sheet] = name
    if name is None and not (
        MAP_EXAMPLE.exists() and json.loads(MAP_EXAMPLE.read_text()).get("sheets", {}).get(sheet)
    ):
        del data["sheets"][sheet]
    data["sheets"] = dict(sorted(data["sheets"].items()))
    local.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    _where["map"] = None


# --- your own sprites: sprites.json over the repo's entries ---------------------------


def sprite_overrides():
    """{name: entry} from sprites.json: a character or enemy by its name ("smw_luigi"), or
    one of the theme's extras by what it is ("smoke", "SMW splash"). Its keys replace the
    repo entry's; a null takes one out."""
    f = _where["sprites"]
    return (
        {
            k: v
            for k, v in json.loads(f.read_text()).get("sprites", {}).items()
            if not k.startswith("_")
        }
        if f.exists()
        else {}
    )


def _over(entry, mine):
    if not mine:
        return entry
    out = dict(entry)
    for k, v in mine.items():
        if v is None:
            out.pop(k, None)
        elif not k.startswith("_"):
            out[k] = v
    return out


def _added(mine, kind, have):
    """sprites.json's own sprites of this kind that aren't in the repo."""
    return {
        n: {k: v for k, v in s.items() if k != "kind" and v is not None}
        for n, s in mine.items()
        if s.get("kind") == kind and n not in have
    }


def load_characters(path=MANIFEST):
    data = json.loads(Path(path).read_text())
    mine = sprite_overrides()
    out = {n: (s if n.startswith("_") else _over(s, mine.get(n))) for n, s in data.items()}
    out.update(_added(mine, "character", out))
    return out


def load_theme(path=SPRITES_DIR / "mario.json"):
    """mario.json, with sprites.json's entries over its enemies and its extras (a game's as
    "SMW splash")."""
    theme = json.loads(Path(path).read_text())
    mine = sprite_overrides()
    if not mine:
        return theme
    theme["enemies"] = {
        n: (s if n.startswith("_") else _over(s, mine.get(n)))
        for n, s in theme.get("enemies", {}).items()
    }
    theme["enemies"].update(_added(mine, "enemy", theme["enemies"]))
    for key, v in list(theme.items()):
        if isinstance(v, dict) and "sheet" in v:
            theme[key] = _over(v, mine.get(key))
    for game, spec in theme.get("games", {}).items():
        for key, v in list(spec.items()):
            if isinstance(v, dict) and "sheet" in v:
                spec[key] = _over(v, mine.get(f"{game} {key}"))
        for name, v in mine.items():  # your extra for a game that has none of it
            g, _, key = name.partition(" ")
            if g == game and key and key not in spec and v.get("sheet"):
                spec[key] = {k: x for k, x in v.items() if x is not None}
    return theme


def sprite_diff(repo, entry):
    """What sprites.json needs to make the repo's entry this one: the keys that differ, and a
    null for each it lacks. None if they're the same."""
    out = {k: v for k, v in entry.items() if repo.get(k) != v}
    out.update({k: None for k in repo if k not in entry})
    return out or None


def set_sprite(name, entry):
    """Save your entry in sprites.json, only what differs from the repo's (sprite_diff); None
    takes it out."""
    f = _where["sprites"]
    data = (
        json.loads(f.read_text())
        if f.exists()
        else {"_comment": "Your own sprites, over the repo's entries by name (see docs/SHEETS.md)."}
    )
    sprites = data.setdefault("sprites", {})
    if entry is None:
        sprites.pop(name, None)
    else:
        sprites[name] = entry
    data["sprites"] = dict(sorted(sprites.items()))
    # number lists on one line, as in mario.json
    text = json.dumps(data, indent=1, ensure_ascii=False)
    f.write_text(
        re.sub(
            r"\[\s*([-0-9.,\s]+?)\s*\]",
            lambda m: "[" + ", ".join(v.strip() for v in m.group(1).split(",")) + "]",
            text,
        )
        + "\n"
    )


def recolor(img, pairs):
    """img (RGBA) with each [from, to] color pair swapped: an entry's "recolor": [[[r, g, b],
    [r, g, b]], ...] (SMW's Luigi: Mario's frames in Luigi's colors)."""
    swap = {bytes(src): bytes(dst) for src, dst in pairs}
    img = img.convert("RGBA")
    a = img.tobytes()
    out = b"".join(
        swap.get(a[i : i + 3], a[i : i + 3]) + a[i + 3 : i + 4] for i in range(0, len(a), 4)
    )
    return Image.frombytes("RGBA", img.size, out)


@dataclass
class Look:
    """How a walking character is drawn."""

    stand: Sprite
    walk: list = field(default_factory=list)
    skid: Sprite | None = None
    jump: Sprite | None = None
    spin: list = field(default_factory=list)  # a spin jump's turns (SMW)
    kick: Sprite | None = None  # kicking a shell (SMB3, SMW)
    carry: Sprite | None = None  # holding a shell (SMB3, SMW)...
    carry_walk: list = field(default_factory=list)  # ...walking with it
    pick_up: Sprite | None = None  # ...and stooping to pick it up (SMW)
    duck: Sprite | None = None  # crouching, for something passing over his head (SMW)
    look_up: Sprite | None = None  # watching something well over his head (SMW)
    dust: list = field(default_factory=list)  # the puff of dust at his feet as he skids (SMW)
    kick_fx: list = field(
        default_factory=list
    )  # the burst where his foot meets what he kicks (SMW)
    run: list = field(default_factory=list)  # running, arms out (SMW)
    swim: list = field(default_factory=list)  # swimming strokes, under water (SMW)
    pipe: Sprite | None = None  # facing out of the screen, going down a pipe (SMW)
    # on a net (SMW): "away", on our side of it, his back to us; "towards", behind it, facing us
    climb: dict = field(default_factory=dict)  # {side: [hand over hand, ...]}
    climb_punch: dict = field(default_factory=dict)  # {side: Sprite}
    climb_turn: list = field(default_factory=list)  # round with a net door, from away to towards
    walk_frame_time: float = 0.15
    speed: float = 6.0
    umbrella: bool = False


def _cut(sheet, origin, size, key):
    """A frame at origin [x, y] (frame size from `size`) or [x, y, w, h]; key: see-through
    color(s)."""
    x, y, w, h = origin if len(origin) == 4 else (*origin, *size)
    img = sheet.crop((x, y, x + w, y + h)).convert("RGBA")
    if key:  # one color or a list
        keys = {tuple(k) for k in key} if isinstance(key[0], (list, tuple)) else {tuple(key)}
        img.putdata([(0, 0, 0, 0) if p[:3] in keys else p for p in img.getdata()])
    return Sprite.from_image(img)


# Old names, so an old config's "cast" (or --cast) still finds them.
RENAMED = {
    "mario": "smb1_mario",
    "luigi": "smb1_luigi",
    "mario3": "smb3_mario",
    "luigi3": "smb3_luigi",
    "mario_smw": "smw_mario",
    "luigi_smw": "smw_luigi",
}


def cast_names(names):
    return [RENAMED.get(n, n) for n in names]


def load_cast(manifest=MANIFEST):
    """{name: Look} for every character in the manifest whose sheet is here."""
    if not manifest.exists():
        return {}
    from .catalog import Catalog  # it builds on this module's Look and _cut

    cat = Catalog(manifest.parent)
    return {name: cat.look(name) for name in cat.names(kind="character") if cat.available(name)}
