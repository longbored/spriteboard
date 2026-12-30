"""The studio's Moves page: each game's tuning (spriteboard/mario/games.py), with yours
and the repo's over the code's.

Yours go in tuning.json (not committed: {"SMW": {"WALK_SPEED": 18}}); the repo's in
mario.json, "games" → a game → "tuning". A value a game's class doesn't set itself is
SMW's, and follows SMW's override.
"""

import json
import math

from spriteboard.catalog import GAMES
from spriteboard.mario import games as g
from spriteboard.mario.enemies import enemy_class
from spriteboard.mario.settings import Tune, settings_of
from spriteboard.sheets import load_theme
from studio.tabs.files import THEME, dump, write


def _plain(v):
    if isinstance(v, frozenset):
        return sorted(v)
    if isinstance(v, (tuple, list)):
        return [_plain(x) for x in v]
    if isinstance(v, float):
        return round(v, 3)
    return v


def _used_by(theme):
    """{value name: {game: [[enemy, setting], ...]}}: the enemies whose settings default to it."""
    out = {}
    for name, spec in theme.get("enemies", {}).items():
        if name.startswith("_"):
            continue
        game = name.split("_", 1)[0].upper()
        frames = dict.fromkeys(spec.get("frames", {}))
        frames["_spec"] = spec
        for key, s in settings_of(enemy_class(spec.get("behavior", "walk"), frames)).items():
            if isinstance(s.default, Tune) and key not in spec:
                out.setdefault(str(s.default), {}).setdefault(game, []).append([name, key])
    return out


def state():
    """Every value of every game's tuning: the code's, yours, the repo's, what it ends up as,
    where the number comes from, and what reads it."""
    theme = load_theme(THEME)
    repo, mine = g.repo_overrides(theme), g.local_overrides()
    notes = {game: g.notes(game) for game in GAMES}
    used = _used_by(theme)
    values = []
    for v in g.ABOUT:
        per = {}
        for game in GAMES:
            t = g.tuning(game)
            code = g.code_value(game, v.name)
            if code is None:
                continue
            own = g.own(game, v.name)
            difference = t.deviation(v.name)
            value = g.override(game, v.name, repo, mine)
            layer = "mine" if v.name in mine.get(game, {}) else "repo"
            reset = g.override(game, v.name, repo, mine, skip=layer)
            per[game] = {
                "value": _plain(code if value is None else value),
                "code": _plain(code),
                "reset": _plain(code if reset is None else reset),
                "own": own,
                "note": notes[game].get(v.name, ""),
                "game": _plain(difference.reference) if difference else None,
                "reference_game": (game if v.name in type(t).DEVIATIONS else "SMW")
                if difference
                else None,
                "why": difference.reason if difference else "",
                "mine": _plain(mine.get(game, {}).get(v.name)),
                "repo": _plain(repo.get(game, {}).get(v.name)),
            }
        values.append(
            {
                "name": v.name,
                "group": v.group,
                "unit": v.unit,
                "meaning": v.meaning,
                "per": per,
                "used_by": used.get(v.name, {}),
            }
        )
    return {
        "games": list(GAMES),
        "groups": list(g.GROUPS),
        "moves": list(g.ALL_MOVES),
        "values": values,
        "files": {"mine": g.TUNING_LOCAL.name, "repo": THEME.name},
    }


def _checked(game, name, value):
    about = next((v for v in g.ABOUT if v.name == name), None)
    if about is None or game not in GAMES or g.code_value(game, name) is None:
        raise ValueError(f"no {name} for {game}")
    if value is None:
        return None  # reset just this game's entry in the selected file
    code = g.code_value(game, name)
    if about.unit == "moves":
        if not isinstance(value, list) or any(m not in g.ALL_MOVES for m in value):
            raise ValueError(f"moves are some of {', '.join(g.ALL_MOVES)}")
        return sorted(set(value))

    def number(x):
        return type(x) in (int, float) and math.isfinite(x)

    if isinstance(code, tuple):
        if not (
            isinstance(value, list) and len(value) == len(code) and all(number(x) for x in value)
        ):
            raise ValueError(f"{name} is {len(code)} numbers")
        if min(value) < 0 or (name != "CARRY_WAY" and min(value) == 0):
            raise ValueError(f"{name} needs positive values")
        if name in ("CARRY_WAY", "ARC_SPEED", "FLAME_SPEED") and value[0] > value[1]:
            raise ValueError(f"{name} needs the smaller value first")
        return value
    if not number(value):
        raise ValueError(f"{name} needs a finite number")
    if about.unit == "chance" and not 0 <= value <= 1:
        raise ValueError(f"{name} is a chance from 0 to 1")
    # Zero is valid for e.g. belt speed and probabilities, not for a divisor
    # such as a frame duration or the gravity used to compute flight time.
    if value < 0:
        raise ValueError(f"{name} cannot be negative")
    if (
        value == 0
        and name not in ("BELT_SPEED", "CURRENT_SPEED")
        and (
            about.unit in ("px/s", "px/s up", "x")
            or name.endswith(("_FRAME", "_STEP", "_GRAVITY"))
            or name
            in (
                "GRAVITY",
                "LET_GO",
                "ICE_ACCEL",
                "WADE_DRAG",
                "SWIM_TREAD",
                "STAR_FLASH",
                "STAR_FLASH_TAIL",
                "BUMP_HEIGHT",
            )
        )
    ):
        raise ValueError(f"{name} must be greater than zero")
    return value


def checked_change(req):
    """A preview and a save must address the same game, value and file."""
    game, name, to = req["game"], req["name"], req.get("to", "mine")
    if to not in ("mine", "repo"):
        raise ValueError("save to 'mine' or 'repo'")
    return {"game": game, "name": name, "to": to, "value": _checked(game, name, req["value"])}


def save(req):
    """Set one value in tuning.json or mario.json. Null removes just that override."""
    change = checked_change(req)
    game, name, to, value = change["game"], change["name"], change["to"], change["value"]
    if to == "mine":
        f = g.TUNING_LOCAL
        data = (
            json.loads(f.read_text())
            if f.exists()
            else {
                "_comment": "Your tuning of each game, over the code's (spriteboard/mario/games.py) and mario.json's."
            }
        )
        mine = data.setdefault(game, {})
        if value is None:
            mine.pop(name, None)
        else:
            mine[name] = value
        if not mine:
            del data[game]
        write(f, json.dumps(data, indent=1) + "\n")
    else:
        raw = json.loads(THEME.read_text())
        spec = raw.setdefault("games", {}).setdefault(game, {})
        tune = spec.setdefault("tuning", {})
        if value is None:
            tune.pop(name, None)
        else:
            tune[name] = value
        if not tune:
            del spec["tuning"]
        write(THEME, dump(raw))
    return {"ok": True}
