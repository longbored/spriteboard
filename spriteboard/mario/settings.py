"""Settings: the numbers each enemy goes by, declared where they're used.

Each enemy class lists its own in `SETTINGS` (a subclass adds to its parents', or
replaces one by declaring the same key). A setting has a default, the unit it's
in, what it means, and, where following the game would give something else, what
the game gives (`game`) and why the default differs (`why`). A default can be a
value of the game's tuning (`Tune("ENEMY_SPEED")`: games.py), so it's each game's
own; the tuning says the same of its values in its `GAME` and `WHY`.

What a class does differently from the game that isn't a number (a Galoomba kicked
arcs away rather than sliding) it says in `DIFFERS`, a line each.

An enemy's entry in the theme (sprites/mario.json) overrides any setting by its
key ("speed": 10.5), and can say why under "_why" ({"speed": "..."}). The studio's
Sprites tab shows every setting of an entry: its default, the game's, and any
override, so what's been changed from the game is in one place.

Units: "px/s" across (slowed from the game: common.slowed), "px/s up" (slowed less:
common.rising), "frames" (the game's, 60 a second: the code turns them into
seconds), "s" (seconds, the panel's own), "px", "x" (times something), "chance"
(0..1), "flag" (true or false), "choice" (one of its `options`), "enemy" (another
enemy's name), "groups" (some of the entry's own frame groups: those starting with
its `options`' one prefix). A pair is (low, high), picked between.

Frame groups: each class also lists the groups of frames it draws in `FRAMES` (a
subclass adds to its parents', or redescribes one by naming it again): the group's
name (or a prefix ending in "_*", for a numbered set like a Koopaling's taunts),
what it's for, whether the enemy needs it, and whether it's one frame or an
animation. The Sprites tab shows them as the entry's slots, and flags a group
nothing draws. CHARACTER_FRAMES are the characters' (what the hero draws).
"""

from dataclasses import dataclass

from .common import SLOWDOWN, UP_SLOWDOWN


class Tune(str):
    """A default that's a value of the game's tuning, by name (games.py)."""


PANEL = "panel"  # a setting's `game` where the game has nothing like it (the panel's own)


@dataclass(frozen=True)
class Setting:
    key: str
    default: object
    unit: str
    meaning: str
    game: object = None  # what following the game gives, where the default isn't that
    why: str = ""  # ...and why not
    options: tuple = ()  # a "choice"'s choices; a "groups"' prefix
    # the states of the enemy it shapes ("hang", "swoop"), where its key doesn't say (the studio's
    # replay marks them as it's changed)
    states: tuple = ()


@dataclass(frozen=True)
class Frames:
    """A group of frames a class draws: its name ("taunt_*": any starting "taunt_"),
    what it's for, whether the enemy needs it, and whether it's one frame (False), an
    animation (True), or either (None)."""

    name: str
    meaning: str
    need: bool = False
    many: object = None


# What the hero draws of a character (spriteboard/sheets.py's Look).
CHARACTER_FRAMES = (
    Frames("stand", "standing still; its size is the character's", need=True, many=False),
    Frames("walk", "walking, in a loop", many=True),
    Frames("skid", "skidding as he turns round", many=False),
    Frames("jump", "in the air, hopping or stomping", many=False),
    Frames("spin", "a spin jump's turns (SMW)", many=True),
    Frames("kick", "kicking a shell (SMW)", many=False),
    Frames("duck", "crouching, for something passing just over his head (SMW)", many=False),
    Frames("look_up", "watching something go by well over his head (SMW)", many=False),
    Frames("dust", "the puff of dust at his feet as he skids (SMW)", many=True),
    Frames("kick_fx", "the burst where his foot meets what he kicks (SMW)", many=True),
    Frames(
        "run",
        "running at full power, arms out (SMW, SMB3): unused, as the P-meter never fills on the panel",
        many=True,
    ),
    Frames("swim", "swimming strokes, under water (SMW)", many=True),
    Frames("pipe", "facing out of the screen, going down a pipe (SMW)", many=False),
)


_BY_CLASS = {}


def notes_of(cls):
    """What a class does differently from the game that isn't a number (its own
    `DIFFERS` and its parents', most general first)."""
    out = []
    for c in reversed(cls.__mro__):
        out += [n for n in c.__dict__.get("DIFFERS", ()) if n not in out]
    return out


def frames_of(cls):
    """Every frame group a class draws, by name (its own over its parents')."""
    found = {}
    for c in reversed(cls.__mro__):
        for f in c.__dict__.get("FRAMES", ()):
            found[f.name] = f
    return found


def describe_frames(groups):
    """Frame groups (Frames) for the studio: name, meaning, need, many."""
    return [{"name": f.name, "meaning": f.meaning, "need": f.need, "many": f.many} for f in groups]


def settings_of(cls):
    """Every setting of a class, by key (its own over its parents')."""
    found = _BY_CLASS.get(cls)
    if found is None:
        found = {}
        for c in reversed(cls.__mro__):
            # (FLAGS: what it is or does
            for s in c.__dict__.get("SETTINGS", ()) + c.__dict__.get("FLAGS", ()):
                # that isn't a number)
                found[s.key] = s
        _BY_CLASS[cls] = found
    return found


def resolve(v, tune):
    return getattr(tune, v) if isinstance(v, Tune) else v


def value(cls, spec, tune, key):
    """The setting's value for an enemy of this class with this theme entry, in this
    game: the entry's, or the default."""
    if key in spec:
        return spec[key]
    return resolve(settings_of(cls)[key].default, tune)


def game_value(s, tune):
    """What following the game gives for a setting (in its unit), and why the default
    differs ("" if it doesn't)."""
    if isinstance(s.default, Tune):
        return tune.game_value(s.default), tune.why(s.default)
    return (s.default if s.game is None else s.game), s.why


def in_game_terms(v, unit):
    """A value as the game counts it, in words, where the unit is slowed for the panel
    (a walker's 7 px/s: "30 px/s"); None where it's the same."""
    if v is None or v == PANEL or isinstance(v, (bool, str)):
        return None
    scale = {"px/s": SLOWDOWN, "px/s up": UP_SLOWDOWN}.get(unit)
    if scale is None:
        return None
    vs = v if isinstance(v, (list, tuple)) else [v]
    return "-".join(f"{x / scale:.0f}" for x in vs) + " px/s"


def describe(cls, spec, tune):
    """Every setting of a class for the studio: key, unit, meaning, default, the
    game's, why the default differs, and the entry's override (if any)."""
    out = []
    for key, s in settings_of(cls).items():
        default = resolve(s.default, tune)
        game, why = game_value(s, tune)
        out.append(
            {
                "key": key,
                "unit": s.unit,
                "meaning": s.meaning,
                "options": list(s.options),
                "states": list(s.states),
                "tune": str(s.default) if isinstance(s.default, Tune) else None,
                "default": _plain(default),
                "game": _plain(game),
                "why": why,
                "in_game": None if game == PANEL else in_game_terms(game, s.unit),
                "differs": game != PANEL and _plain(game) != _plain(default),
            }
        )
    return out


def _plain(v):
    """A value as JSON has it (tuples as lists, floats rounded for showing)."""
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, float):
        return round(v, 3)
    return v
