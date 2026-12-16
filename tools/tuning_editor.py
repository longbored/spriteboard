"""The studio's Moves page: each game's tuning (spriteboard/mario/games.py), with yours
and the repo's over the code's.

Yours go in tuning.json (not committed: {"SMW": {"WALK_SPEED": 18}}); the repo's in
mario.json, "games" → a game → "tuning". A value a game's class doesn't set itself is
SMW's, and follows SMW's override.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scene_picker import dump  # noqa: E402
from sprite_picker import THEME, _write  # noqa: E402
from spriteboard.mario import games as g  # noqa: E402
from spriteboard.mario.enemies import enemy_class  # noqa: E402
from spriteboard.mario.settings import PANEL, Tune, settings_of  # noqa: E402
from spriteboard.sheets import load_theme  # noqa: E402

GAMES = ("SMB1", "SMB3", "SMW")


def _plain(v):
    if isinstance(v, frozenset):
        return sorted(v)
    if isinstance(v, (tuple, list)):
        return [_plain(x) for x in v]
    if isinstance(v, float):
        return round(v, 3)
    return v


def _used_by(theme):
    """{value name: {game: [[enemy, setting], ...]}}: the enemies whose settings default
    to it (and don't set their own)."""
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
    """Every value of every game's tuning: what it is, the code's, yours, the repo's,
    what it ends up as, where the number comes from, and what reads it."""
    theme = load_theme(THEME)
    repo, mine = g.repo_overrides(theme), g.local_overrides()
    g.use_overrides(repo, mine)
    notes = {game: g.notes(game) for game in GAMES}
    used = _used_by(theme)
    values = []
    for v in g.ABOUT:
        per = {}
        for game in GAMES:
            t = g.tuning(game)
            if not hasattr(t, v.name):
                continue
            own = g.own(game, v.name)
            gv = t.game_value(v.name) if own else None
            per[game] = {
                "value": _plain(getattr(t, v.name)),
                "code": _plain(g.code_value(game, v.name)),
                "own": own,
                "note": notes[game].get(v.name, "") if own else "",
                "game": None
                if gv is None or gv == getattr(type(t), v.name, None)
                else ("panel" if gv == PANEL else _plain(gv)),
                "why": t.why(v.name) if own else "",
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
    """The value as it's saved, or ValueError if it isn't the right shape."""
    about = next((v for v in g.ABOUT if v.name == name), None)
    if about is None or game not in GAMES:
        raise ValueError(f"no {name} for {game}")
    code = g.code_value(game, name)
    if about.unit == "moves":
        if not isinstance(value, list) or any(m not in g.ALL_MOVES for m in value):
            raise ValueError(f"moves are some of {', '.join(g.ALL_MOVES)}")
        return sorted(set(value))
    if isinstance(code, tuple):
        if not (
            isinstance(value, list)
            and len(value) == len(code)
            and all(isinstance(x, (int, float)) for x in value)
        ):
            raise ValueError(f"{name} is {len(code)} numbers")
        return value
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{name} is a number")
    return value


def save(req):
    """Set one value of a game's tuning ({"game", "name", "value"}; a null value goes
    back to the code's), in yours ("to": "mine", tuning.json) or the repo's ("repo")."""
    game, name, to = req["game"], req["name"], req.get("to", "mine")
    value = None if req.get("value") is None else _checked(game, name, req["value"])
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
        _write(f, json.dumps(data, indent=1) + "\n")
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
        _write(THEME, dump(raw))
    return {"ok": True}
