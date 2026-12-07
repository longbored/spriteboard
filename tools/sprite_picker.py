"""Sprite picker: the data side of the studio's Sprites tab.

Reads and writes where each character's and enemy's frames are on its sheet:
the characters in spriteboard/sprites/characters.json and the enemies in
mario.json's "enemies". An entry is

    {"sheet": "SMB1/....png", "size": [16, 16], "transparent": [r, g, b] or [[r, g, b], ...],
     "frames": {"walk": [[x, y], [x, y, w, h]], "squished": [x, y, w, h]}, ...}

a frame being its top-left corner ([x, y], the entry's size) or a box
([x, y, w, h]), and a name holding one frame or a list of them (an animation).
Everything else in the entry (faces, behaviour, indoor colours, settings) is
kept as it is unless the page changes it. "family" names the character an entry
is one form of (the walking, flying and net-climbing Koopas are all "koopa"):
only the picker reads it, to list them together.

Saving an enemy rewrites only that entry's lines in mario.json, so the rest
of the file keeps its hand layout; characters.json is written whole (it has no
hand layout to lose).
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scene_picker import dump  # noqa: E402
from spriteboard.catalog import VARIANTS, Catalog, game_of, prefix  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "spriteboard" / "sprites"
THEME = SPRITES / "mario.json"
CHARACTERS = SPRITES / "characters.json"
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
# what the form edits itself; the rest of an entry is its settings (each enemy class
# declares its own: spriteboard/mario/settings.py) and any other keys
FORM_KEYS = ("family", "sheet", "size", "transparent", "frames", "faces", "behaviour", "underground", "castle",
             "_comment", "_why")


def _sheets():
    """The sprite sheets: every game's alike, in its folders by kind ('SMB1/Enemies &
    Bosses/...'), not its Stages/ or Backgrounds/; what's at a game's top is built
    (SMW/scenes.png, SMB3/scene-tiles.png, and SMW/scene-tiles.png if any)."""
    out = []
    for p in sorted(SPRITES.rglob("*.png")):
        parts = p.relative_to(SPRITES).parts
        if len(parts) > 2 and parts[1] not in ("Stages", "Backgrounds"):
            out.append("/".join(parts))
    return out


def _behaviours():
    from spriteboard.mario.enemies import BY_BEHAVIOUR
    return sorted(BY_BEHAVIOUR)


def state():
    theme = json.loads(THEME.read_text())
    entries = [{"kind": e.kind, "name": e.name, "game": e.game, "spec": e.spec,
                "settings": settings({"kind": e.kind, "spec": e.spec, "game": e.game})}
               for e in Catalog(SPRITES).entries()]
    names = Counter(f for e in entries for spec in [e["spec"]] + [e["spec"][v] for v in VARIANTS if v in e["spec"]]
                    for f in (spec["frames"] if "frames" in spec else spec))
    others = Counter(k for e in entries for k in e["spec"] if k not in FORM_KEYS)
    skies = {g: spec.get("sky") for g, spec in theme.get("games", {}).items()}
    families = sorted({e["spec"]["family"] for e in entries if "family" in e["spec"]})
    return {"entries": entries, "sheets": _sheets(), "behaviours": _behaviours(), "families": families,
            "used_in": _used_in(theme),
            "frame_names": [n for n, _ in names.most_common()],
            "settings": [n for n, _ in others.most_common()],
            "skies": skies, "form_keys": FORM_KEYS}


def settings(req):
    """An entry's settings ({"kind", "spec", "game"}): what its class reads, each with
    its default in its game, the game's own, and why they differ (settings.describe),
    and what the class does differently that isn't a number. Asked again when the form
    changes what class it is (its behaviour). Characters have none yet."""
    if req.get("kind") != "enemy":
        return {"class": None, "settings": [], "notes": []}
    from spriteboard.mario import settings as st
    from spriteboard.mario.enemies import enemy_class
    from spriteboard.mario.games import tuning
    spec = req.get("spec") or {}
    frames = dict.fromkeys(spec.get("frames", {}))
    frames["_spec"] = spec
    cls = enemy_class(spec.get("behaviour", "walk"), frames)
    game = req.get("game") or game_of(spec.get("sheet", ""))
    return {"class": cls.__name__, "settings": st.describe(cls, spec, tuning(game)), "notes": st.notes_of(cls)}


def _used_in(theme):
    """{enemy: [[level name, weight], ...]}: the levels whose mix has it, or one of
    whose scenes' own mixes does ("2-2 (a scene)"). Those mixes are the only place an
    enemy is put in a level (nothing else limits where it goes)."""
    out = {}
    for level in theme.get("levels", []):
        name = level.get("name", level.get("sheet", "?"))
        for kind, weight in level.get("enemies", {}).items():
            out.setdefault(kind, []).append([name, weight])
        for piece in level.get("pieces", []):
            own = piece[-1].get("enemies", {}) if isinstance(piece[-1], dict) else {}
            for kind, weight in own.items():
                out.setdefault(kind, []).append([f"{name} (x={piece[0]})", weight])
    return out


def _check(kind, name, spec):
    """Raises ValueError if the entry wouldn't load."""
    if not NAME.match(name or ""):
        raise ValueError("a name is lower case letters, digits and _ (starting with a letter)")
    p = prefix(game_of(spec.get("sheet", "")))
    if not name.startswith(p):
        raise ValueError(f"its sheet is {p[:-1].upper()}'s, so its name starts {p}")
    if "family" in spec and not NAME.match(spec["family"] or ""):
        raise ValueError("a family is lower case letters, digits and _ (starting with a letter)")
    sheet = SPRITES / spec.get("sheet", "")
    if SPRITES not in sheet.resolve().parents or not sheet.is_file() or sheet.suffix != ".png":
        raise ValueError(f"no sheet {spec.get('sheet')!r}")
    size = spec.get("size")
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) and v > 0 for v in size)):
        raise ValueError("size is [width, height]")
    sw, sh = Image.open(sheet).size

    def box(o, where):
        if not (isinstance(o, list) and len(o) in (2, 4) and all(isinstance(v, int) for v in o)):
            raise ValueError(f"{where}: a frame is [x, y] or [x, y, w, h]")
        x, y, w, h = o if len(o) == 4 else (*o, *size)
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > sw or y + h > sh:
            raise ValueError(f"{where}: {o} is off the sheet ({sw}x{sh})")

    for variant in ["frames"] + [v for v in VARIANTS if v in spec]:
        frames = spec[variant]
        if not isinstance(frames, dict) or not frames:
            raise ValueError(f"{variant}: no frames")
        for fname, origins in frames.items():
            if not NAME.match(fname):
                raise ValueError(f"frame name {fname!r}: lower case letters, digits and _")
            if isinstance(origins, list) and origins and isinstance(origins[0], list):
                for i, o in enumerate(origins):
                    box(o, f"{variant} {fname} {i + 1}")
            else:
                box(origins, f"{variant} {fname}")
    if kind == "character" and "stand" not in spec["frames"]:
        raise ValueError("a character needs a stand frame")
    if kind == "enemy" and "walk" not in spec["frames"]:
        raise ValueError("an enemy needs walk frames (its first is how it looks coming in)")


def _entry_lines(name, spec, indent):
    """The entry as dump() lays it out, as lines at this indent (the key's)."""
    lines = dump({name: spec}).rstrip("\n").split("\n")[1:-1]      # (without the outer braces)
    return [" " * (indent - 4) + line for line in lines]


def _replace_enemy(text, name, spec, new):
    """mario.json's text with one enemy entry put in (or replaced), the rest untouched."""
    lines = text.split("\n")
    start = lines.index('    "enemies": {')
    end = next(i for i in range(start + 1, len(lines)) if lines[i] in ("    },", "    }"))
    head = f'        "{name}": {{'
    entry = _entry_lines(name, spec, 8)
    at = next((i for i in range(start + 1, end) if lines[i] == head), None)
    if at is not None:
        if new:
            raise ValueError(f"there's already an enemy called {name}")
        stop = next(i for i in range(at + 1, end) if lines[i] in ("        },", "        }"))
        comma = lines[stop].endswith(",")
        entry[-1] += "," if comma else ""
        lines[at:stop + 1] = entry
    else:
        if not new:
            raise ValueError(f"no enemy called {name}")
        if lines[end - 1].endswith("}"):
            lines[end - 1] += ","                         # (the one that was last)
        lines[end:end] = entry
    return "\n".join(lines)


def _write(path, text):
    json.loads(text)                                     # (never write a file that won't load)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def save(req):
    kind, name, spec, new = req["kind"], req["name"], req["spec"], bool(req.get("new"))
    _check(kind, name, spec)
    other = Catalog(SPRITES).get(name)
    if new and other:                                  # (one name, one sprite, in either file)
        raise ValueError(f"there's already a {other.kind} called {name}")
    if kind == "character":
        chars = json.loads(CHARACTERS.read_text())
        if new and name in chars:
            raise ValueError(f"there's already a character called {name}")
        if not new and name not in chars:
            raise ValueError(f"no character called {name}")
        chars[name] = spec
        _write(CHARACTERS, dump(chars))
    elif kind == "enemy":
        _write(THEME, _replace_enemy(THEME.read_text(), name, spec, new))
    else:
        raise ValueError(f"unknown kind {kind!r}")
    return {"ok": True}
