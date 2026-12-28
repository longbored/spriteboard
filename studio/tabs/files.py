"""Saving into the studio's JSON files as text: one value set in its place (set_path), and the
rest of the file left as it was, its layout and its comments (a "_comment" key) with it.

mario.json has a hand layout of its own (dump); games.json and games.example.json are written a
part at a time (set_path, with areas.py's render_sheets and render_worlds).
"""

import json
import re
from pathlib import Path

from spriteboard.mario.levels import EXAMPLE, LOCAL
from spriteboard.mario.scene_sets import size_key
from spriteboard.panel import LEAST_H, LEAST_W
from spriteboard.scene import H, W

ROOT = Path(__file__).resolve().parents[2]
SPRITES = ROOT / "spriteboard" / "sprites"
THEME = SPRITES / "mario.json"


def target(to):
    if to not in ("mine", "repo"):
        raise ValueError('save "to" is "mine" (games.json) or "repo"')
    return LOCAL if to == "mine" else EXAMPLE


def _string_end(t, i):
    i += 1
    while t[i] != '"':
        i += 2 if t[i] == "\\" else 1
    return i + 1


def _skip(t, i):
    if t[i] == '"':
        return _string_end(t, i)
    if t[i] in "{[":
        depth = 0
        while True:
            c = t[i]
            if c == '"':
                i = _string_end(t, i)
                continue
            depth += (c in "{[") - (c in "}]")
            i += 1
            if depth == 0:
                return i
    while t[i] not in ",}] \n\t\r":
        i += 1
    return i


def _members(t, start):
    """[(key, value start, value end)] of the object that starts at t[start], and the index of its
    closing brace."""
    out, i = [], start + 1
    while True:
        while t[i] in " \n\t\r,":
            i += 1
        if t[i] == "}":
            return out, i
        k_end = _string_end(t, i)
        key = json.loads(t[i:k_end])
        i = k_end
        while t[i] in " \n\t\r:":
            i += 1
        end = _skip(t, i)
        out.append((key, i, end))
        i = end


def _wrapped(keys, value, depth):
    """The member "k1": {"k2": {... "kn": value}}, a space deeper each time."""
    pad = " " * (depth + 1)
    if len(keys) == 1:
        return f'{pad}"{keys[0]}": {value}'
    return f'{pad}"{keys[0]}": {{\n{_wrapped(keys[1:], value, depth + 1)}\n{pad}}}'


def set_path(text, path, value):
    """The file's text with the value at path (["games", "SMW", "sheets"]) set to `value` (JSON
    text), added where it isn't there. Nothing else in the text changes."""
    obj, depth = text.index("{"), 0
    for n, key in enumerate(path):
        members, close = _members(text, obj)
        found = next((m for m in members if m[0] == key), None)
        if found is None:
            member = _wrapped(path[n:], value, depth)
            if members:
                at = members[-1][2]
                return text[:at] + ",\n" + member + text[at:]
            return text[: obj + 1] + "\n" + member + "\n" + " " * depth + text[close:]
        if n == len(path) - 1:
            return text[: found[1]] + value + text[found[2] :]
        obj, depth = found[1], depth + 1
    return text


def _items(t, start):
    out, i = [], start + 1
    while True:
        while t[i] in " \n\t\r,":
            i += 1
        if t[i] == "]":
            return out
        end = _skip(t, i)
        out.append((i, end))
        i = end


def _level_arrays(text, size=None):
    """The "[" of each scene set: this panel's if size is (W, H), else every stored set.
    64×32 is "levels"; another size is scenes_by_size["WxH"]."""
    obj = text.index("{")
    members = _members(text, obj)[0]
    arrays = []
    want = size_key(*size) if size else None
    if want in (None, size_key(LEAST_W, LEAST_H)):
        found = next((m for m in members if m[0] == "levels"), None)
        if found:
            arrays.append(found[1])
    if want != size_key(LEAST_W, LEAST_H):
        found = next((m for m in members if m[0] == "scenes_by_size"), None)
        if found is not None:
            for key, start, _end in _members(text, found[1])[0]:
                if want is None or key == want:
                    arrays.append(start)
    return arrays


def _sheet_in(text, array, sheet):
    for start, end in _items(text, array):
        if text[start] == "{" and json.loads(text[start:end]).get("sheet") == sheet:
            return start
    return None


def level_object(text, sheet):
    """The index of the "{" of the first entry of this panel's scene set whose "sheet" is this one,
    or None. 64×32 is "levels"; another size is scenes_by_size["WxH"]."""
    for array in _level_arrays(text, (W, H)):
        found = _sheet_in(text, array, sheet)
        if found is not None:
            return found
    return None


def level_objects(text, sheet):
    """The "{" of every scene set's entry whose "sheet" is this one: marks belong to the map."""
    return [
        found
        for array in _level_arrays(text)
        if (found := _sheet_in(text, array, sheet)) is not None
    ]


def set_member(text, obj, key, value):
    """The text with the member `key` of the object at text[obj] set to `value` (a value as the file
    lays it out: the member's own lines, indented as its siblings are), added after the last one
    where it isn't there, or taken out if `value` is None."""
    members = _members(text, obj)[0]
    found = next((n for n, m in enumerate(members) if m[0] == key), None)
    if value is None:
        if found is None:
            return text
        if found == 0:
            raise ValueError(f"{key!r} is the first member of its object: not taken out as text")
        return text[: members[found - 1][2]] + text[members[found][2] :]
    if found is not None:
        return text[: members[found][1]] + value + text[members[found][2] :]
    if not members:
        raise ValueError("an empty object takes no member as text")
    line = text.rfind("\n", 0, members[-1][1]) + 1
    pad = " " * (len(text[line:]) - len(text[line:].lstrip(" ")))
    return text[: members[-1][2]] + f",\n{pad}{json.dumps(key)}: {value}" + text[members[-1][2] :]


def read(path):
    return Path(path).read_text() if Path(path).exists() else "{}\n"


def own_sheets(path, game):
    return json.loads(read(path)).get("games", {}).get(game, {}).get("sheets", {})


def dump(theme):
    text = json.dumps(theme, indent=4)
    text = re.sub(
        r"\[\s*([-0-9.,\s]+?)\s*\]",
        lambda m: "[" + ", ".join(v.strip() for v in m.group(1).split(",")) + "]",
        text,
    )
    # a scene with its own settings, [x, lo, hi, top, {...}], on one line too (its own
    # enemy mix, {"enemies": {...}}, with it)
    text = re.sub(
        r"\[\s*([-0-9,\s]+?),\s*\{\s*((?:[^{}]|\{[^{}]*\})*?)\s*\}\s*\]",
        lambda m: (
            "["
            + ", ".join(v.strip() for v in m.group(1).split(","))
            + ", {"
            + re.sub(
                r"([\[{])\s+",
                r"\1",
                re.sub(r"\s+([\]}])", r"\1", re.sub(r"\s*\n\s*", " ", m.group(2))),
            )
            + "}]"
        ),
        text,
    )
    return text + "\n"


def write(path, text):
    json.loads(text)  # never write a file that won't load
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)
