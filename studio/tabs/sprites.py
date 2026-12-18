"""The studio's Sprites tab: its data and saves.

Reads and writes where each character's and enemy's frames are on its sheet:
the characters in spriteboard/sprites/characters.json and the enemies in
mario.json's "enemies". An entry is

    {"sheet": "smb1/enemies/enemies-bosses", "size": [16, 16], "transparent": [r, g, b] or [[r, g, b], ...],
     "frames": {"walk": [[x, y], [x, y, w, h]], "squished": [x, y, w, h]}, ...}

a frame being its top-left corner ([x, y], the entry's size) or a box
([x, y, w, h]), and a name holding one frame or a list of them (an animation).
Everything else in the entry (faces, behavior, indoor colors, settings) is
kept as it is unless the page changes it. "family" names the character an entry
is one form of (the walking, flying and net-climbing Koopas are all "koopa"):
only the picker reads it, to list them together.

Saving goes to sprites.json (yours, not committed: "to": "mine", the default), as
only what differs from the repo's entry, so the repo's later changes to the rest
still reach you; or to the repo's own files ("to": "repo"), which also takes the
sprite out of sprites.json. There, saving an enemy rewrites only that entry's lines
in mario.json, so the rest of the file keeps its hand layout; characters.json is
written whole (it has no hand layout to lose). The page shows every entry with
yours over it.

The effects are listed too: the air bubble that rises from the hero under water
(mario.json's "bubble", every game's unless the game has its own: "games" →
"SMW" → "bubble"), a game's splash at the water's surface and waterfall
spray on his head ("games" → "SMB3" → "splash", "spray"), and its puff of
smoke ("games" → "SMB3" → "puff"). They're saved in their
own shapes (a bubble's one "frame"; a splash's or spray's "frames", a list of
steps, each one frame or a choice of frames picked at random), and shown to the
page as an entry like the rest: a bubble as its one frame, "bubble"; a list of
steps, each one frame, as one animation named for the effect; steps with a
choice as a group each, "step1", "step2"... (each group the step's choices).
mario.json is written whole for these (dump lays it out as it is).

The game's other basic elements are listed under headings of their own (ELEMENTS):
each game's clock digits ("games" → game → "digits"), the 1-up ("oneup", and a
game's own), its "1UP" where that's off another sheet, the star ("games" → "SMW" →
"star"), SMW's puff of smoke ("smoke") and the props drawn into scenes ("props").
Each is shown to the page as an entry in the effects' shape (kind "effect", its
"effect" one of ELEMENTS), its frames in groups named for what they are, and saved
back in its own shape as text: only that value's lines in mario.json change
(files.set_path), so the rest of the file keeps its hand layout and saving one
unchanged leaves the file as it was.
"""

import json
import re
from collections import Counter

from PIL import Image

from spriteboard.catalog import VARIANTS, Catalog, game_of, prefix
from spriteboard.mario.levels import LevelCatalog
from spriteboard.sheets import (
    find_sheet,
    load_theme,
    set_sprite,
    sheet_ids,
    sprite_diff,
    sprite_overrides,
)
from studio.tabs.files import SPRITES, THEME, dump, set_path, write

CHARACTERS = SPRITES / "characters.json"
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
# what the form edits itself; the rest of an entry is its settings (each enemy class
# declares its own: spriteboard/mario/settings.py) and any other keys
FORM_KEYS = (
    "family",
    "sheet",
    "size",
    "transparent",
    "frames",
    "faces",
    "behavior",
    "underground",
    "castle",
    "_comment",
    "_why",
)


def _sheets():
    """The sprite sheets that are here, by ID ("smw/enemies/goomba-bob-omb"), every
    game's alike: not the stage maps or backgrounds."""
    return [
        s for s in sheet_ids() if s.split("/")[1] not in ("stages", "backgrounds") and find_sheet(s)
    ]


def _behaviors():
    from spriteboard.mario.enemies import BY_BEHAVIOR

    return sorted(BY_BEHAVIOR)


EFFECTS = {
    "bubble": "the air bubble that rises from him under water",
    "splash": "the splash where he goes into or out of the water's surface",
    "spray": "a waterfall's spray on his head",
    "puff": "the puff of smoke something vanishes in (SMB3: a Piranha Plant's death, what he runs into with the star)",
}
STEPS = re.compile(r"^step([1-9][0-9]*)$")


def _effect_entry(effect, game, spec, shared=False):
    """An effect as the page edits an entry: {"kind": "effect", "name", "game",
    "effect", "shared", "spec": {sheet, size, transparent, frames, _comment}}."""
    page = {k: spec[k] for k in ("_comment", "sheet", "transparent") if k in spec}
    if effect == "bubble":
        x, y, w, h = spec["frame"]
        page["size"], page["frames"] = [w, h], {"bubble": [x, y, w, h]}
    else:
        steps = [st if isinstance(st[0], list) else [st] for st in spec["frames"]]
        first = steps[0][0]
        page["size"] = [first[2], first[3]]
        if all(len(st) == 1 for st in steps):
            page["frames"] = {effect: [st[0] for st in steps]}
        else:
            page["frames"] = {
                f"step{i + 1}": (st if len(st) > 1 else st[0]) for i, st in enumerate(steps)
            }
    name = "bubble" if shared else prefix(game) + effect
    return {
        "kind": "effect",
        "name": name,
        "game": game,
        "effect": effect,
        "shared": shared,
        "spec": page,
        "key": "bubble" if shared else f"{game} {effect}",
        "settings": {"class": None, "settings": [], "notes": [], "frames": []},
    }


def _effects(theme):
    out = []
    if "bubble" in theme:
        out.append(
            _effect_entry("bubble", game_of(theme["bubble"]["sheet"]), theme["bubble"], shared=True)
        )
    for game, gspec in theme.get("games", {}).items():
        for effect in EFFECTS:
            if effect in gspec:
                out.append(_effect_entry(effect, game, gspec[effect]))
    return out


def _effect_spec(effect, page):
    """The page's entry back in the effect's own shape (raises ValueError if it won't do)."""
    size = page["size"]

    def full(o):
        return list(o) if len(o) == 4 else [o[0], o[1], size[0], size[1]]

    frames = page["frames"]
    out = {k: page[k] for k in ("_comment", "sheet", "transparent") if k in page}
    if effect == "bubble":
        if (
            list(frames) != ["bubble"]
            or not frames["bubble"]
            or isinstance(frames["bubble"][0], list)
        ):
            raise ValueError("a bubble is one frame, in a group called bubble")
        out["frame"] = full(frames["bubble"])
        return out
    if list(frames) == [effect]:
        seq = frames[effect]
        steps = [full(o) for o in (seq if isinstance(seq[0], list) else [seq])]
    else:
        nums = []
        for name in frames:
            m = STEPS.match(name)
            if not m:
                raise ValueError(
                    f"its frames are one group called {effect} (a frame a step), "
                    "or step1, step2... (each step one frame or a choice of them)"
                )
            nums.append(int(m.group(1)))
        if sorted(nums) != list(range(1, len(nums) + 1)):
            raise ValueError("the steps go step1, step2... with none missing")
        steps = []
        for n in range(1, len(nums) + 1):
            v = frames[f"step{n}"]
            steps.append([full(o) for o in v] if isinstance(v[0], list) else full(v))
    out["frames"] = steps
    return out


def _save_effect(req, to):
    effect, game, shared, new = (
        req.get("effect"),
        req.get("game"),
        bool(req.get("shared")),
        bool(req.get("new")),
    )
    if effect not in EFFECTS:
        raise ValueError(f"an effect is one of {', '.join(EFFECTS)}")
    spec = req["spec"]
    _check("effect", (prefix(game_of(spec.get("sheet", ""))) or "x") + effect, spec)
    out = _effect_spec(effect, spec)
    # (the repo's; with yours over it)
    raw, seen = json.loads(THEME.read_text()), load_theme(THEME)

    def kept(old):
        """out in the order the entry had its keys, keeping any the page doesn't edit."""
        old = old or {}
        merged = {
            k: out.get(k, v)
            for k, v in old.items()
            if k in out or k not in ("_comment", "sheet", "transparent", "frame", "frames")
        }
        merged.update({k: v for k, v in out.items() if k not in merged})
        return merged

    if shared:
        if effect != "bubble":
            raise ValueError("only the bubble is every game's")
        repo, now, key = raw, seen, "bubble"
        slot = "bubble"
    else:
        game = game_of(spec["sheet"]) if new else game
        if game not in raw.get("games", {}):
            raise ValueError(f"no game {game!r} in mario.json")
        repo, now, key, slot = raw["games"][game], seen["games"][game], f"{game} {effect}", effect
        if new and slot in now:
            raise ValueError(f"{game} already has its own {effect}")
        if not new and slot not in now:
            raise ValueError(f"{game} has no {effect} of its own")
    merged = kept(now.get(slot))
    if to == "mine":
        set_sprite(key, sprite_diff(repo[slot], merged) if slot in repo else merged)
    else:
        repo[slot] = merged
        write(THEME, dump(raw))
        if key in sprite_overrides():
            set_sprite(key, None)
    return {"ok": True}


# --- the game's other elements: clock digits, the 1-up, the star, smoke, props ---------

ELEMENTS = {
    "digits": "the clock's digits in this game's scenes (spriteboard/font.py cuts them from its font sheet)",
    "oneup": "the 1-up mushroom, and the same in an underground or castle scene's colors and under water's",
    "oneup_label": 'the red "1UP" that floats up when he gets a 1-up',
    "star": "the star that bounces in, which he catches and runs into whatever's about with",
    "smoke": "SMW's puff of smoke, for an enemy spin-jumped on or hit by a shot",
    "prop": "a thing drawn into a scene its tiles leave out (the game moves it; here it stays put)",
}
# the heading each is listed under
SECTIONS = {
    "digits": "Clock digits",
    "oneup": "Items",
    "oneup_label": "Items",
    "star": "Items",
    "smoke": "Effects",
    "prop": "Props",
}
# frame groups a 1-up has, and what its entry calls each
ONEUP_FRAMES = {"oneup": "frame", "underground": "underground", "underwater": "underwater"}
ONEUP_OWN = ("frame", "underground", "underwater", "label", "label_sheet", "label_transparent")
DIGITS = [str(d) for d in range(10)]


def _slots(theme):
    """Every element of the theme: [(effect, name, game, path into mario.json)], in the order
    the page lists them. Names are unique: a game's prefix and what it is."""
    out = []
    games = theme.get("games", {})
    if isinstance(theme.get("oneup"), dict):
        g = game_of(theme["oneup"].get("sheet", ""))
        out.append(("oneup", prefix(g) + "oneup", g, ["oneup"]))
        if theme["oneup"].get("label_sheet"):
            out.append(("oneup_label", prefix(g) + "oneup_label", g, ["oneup"]))
    if isinstance(theme.get("smoke"), dict):
        g = game_of(theme["smoke"].get("sheet", ""))
        out.append(("smoke", prefix(g) + "smoke", g, ["smoke"]))
    for game, gspec in games.items():
        for effect in ("digits", "oneup", "star"):
            if isinstance(gspec.get(effect), dict):
                out.append((effect, prefix(game) + effect, game, ["games", game, effect]))
                if effect == "oneup" and gspec["oneup"].get("label_sheet"):
                    out.append(
                        ("oneup_label", prefix(game) + "oneup_label", game, ["games", game, effect])
                    )
    for name, spec in theme.get("props", {}).items():
        if isinstance(spec, dict) and not name.startswith("_"):
            out.append(("prop", name, game_of(spec.get("sheet", "")), ["props", name]))
    return out


def _wh(frame, size):
    """The size of a frame: [x, y, w, h] says, [x, y] is the entry's."""
    return [frame[2], frame[3]] if len(frame) == 4 else list(size)


def _element_page(effect, spec):
    """An element's own entry as the page edits it: {sheet, size, transparent, frames, ...}, its
    frames in groups named for what they are; whatever the page has no control of stays in it."""
    if effect == "digits":
        page = dict(spec)
        first = spec["frames"][DIGITS[0]]
        page["size"] = [first[2], first[3]]
    elif effect == "oneup":
        page = {k: v for k, v in spec.items() if k not in ONEUP_OWN}
        page["frames"] = {g: spec[k] for g, k in ONEUP_FRAMES.items() if k in spec}
        if "label" in spec and not spec.get("label_sheet"):
            page["frames"]["label"] = spec["label"]
        page["size"] = list(spec["size"])
    elif effect == "oneup_label":
        page = {"sheet": spec["label_sheet"], "frames": {"label": spec["label"]}}
        if "label_transparent" in spec:
            page["transparent"] = spec["label_transparent"]
        page["size"] = [spec["label"][2], spec["label"][3]]
    elif effect in ("star", "smoke"):
        page = {k: v for k, v in spec.items() if k != "frames"}
        page["frames"] = {effect: [list(f) for f in spec["frames"]]}
        page["size"] = list(spec.get("size") or _wh(spec["frames"][0], (16, 16)))
    else:  # a prop
        page = {k: v for k, v in spec.items() if k != "frame"}
        page["frames"] = {"prop": spec["frame"]}
        page["size"] = [spec["frame"][2], spec["frame"][3]]
    return page


def _element_entries(theme):
    out = []
    for effect, name, game, path in _slots(theme):
        spec = theme
        for k in path:
            spec = spec[k]
        key = path[-1] if path[0] != "games" else f"{game} {path[-1]}"
        out.append(
            {
                "kind": "effect",
                "name": name,
                "game": game,
                "effect": effect,
                "shared": False,
                "section": SECTIONS[effect],
                "spec": _element_page(effect, spec),
                "key": f"prop {name}" if effect == "prop" else key,
                "settings": {"class": None, "settings": [], "notes": [], "frames": []},
            }
        )
    return out


def _one(v, where, sizes=(2, 4)):
    """One frame from a group's value (a frame, or a list of exactly one)."""
    if isinstance(v, list) and v and isinstance(v[0], list):
        if len(v) != 1:
            raise ValueError(f"{where} is one frame")
        v = v[0]
    if not (isinstance(v, list) and len(v) in sizes and all(isinstance(n, int) for n in v)):
        raise ValueError(
            f"{where}: a frame is "
            + " or ".join("[x, y, w, h]" if n == 4 else "[x, y]" for n in sizes[::-1])
        )
    return list(v)


def _rebuild(old, put, drop=()):
    """old's keys in their order, with `put`'s values in place of theirs, `drop`'s left out,
    and what's new in `put` after."""
    out = {k: put.get(k, v) for k, v in old.items() if k not in drop or k in put}
    out.update({k: v for k, v in put.items() if k not in out})
    return out


def _element_spec(effect, old, page):
    """The page's entry back in the element's own shape, from the entry it had (raises
    ValueError if it won't do). What the page has no control of is kept as it was."""
    frames = page["frames"]
    shared = {k: page[k] for k in ("_comment", "sheet", "transparent") if k in page}
    own = ("_comment", "sheet", "transparent")

    def groups(allowed, required):
        extra = [g for g in frames if g not in allowed]
        if extra:
            raise ValueError(f"{effect}'s frames are in groups called {', '.join(allowed)}")
        missing = [g for g in required if g not in frames]
        if missing:
            raise ValueError(f"it needs a group called {missing[0]}")

    def keep_size(put):
        if "size" in old:
            put["size"] = list(page["size"])
        return put

    if effect == "digits":
        groups(DIGITS, DIGITS)
        put = dict(shared)
        put["frames"] = {d: _one(frames[d], f"digit {d}", (4,)) for d in DIGITS}
        return _rebuild(old, put, drop=own)
    if effect == "oneup":
        inline = "label" in old and not old.get("label_sheet")
        groups(
            ["oneup", "underground", "underwater"] + (["label"] if inline else []),
            ["oneup"] + (["label"] if inline else []),
        )
        put = keep_size(dict(shared))
        for g, k in ONEUP_FRAMES.items():
            if g in frames:
                put[k] = _one(frames[g], g)
        if inline:
            put["label"] = _one(frames["label"], "label", (4,))
        drop = set(own) | {k for g, k in ONEUP_FRAMES.items() if g not in frames}
        merged = _rebuild(old, put, drop)
        return merged
    if effect == "oneup_label":
        groups(["label"], ["label"])
        put = {"label_sheet": page["sheet"], "label": _one(frames["label"], "label", (4,))}
        if "transparent" in page:
            put["label_transparent"] = page["transparent"]
        return _rebuild(old, put, drop=() if "transparent" in page else ("label_transparent",))
    if effect in ("star", "smoke"):
        groups([effect], [effect])
        seq = frames[effect]
        seq = seq if isinstance(seq[0], list) else [seq]
        put = keep_size(dict(shared))
        put["frames"] = [_one(f, f"{effect} frame {i + 1}") for i, f in enumerate(seq)]
        return _rebuild(old, put, drop=own)
    groups(["prop"], ["prop"])
    put = dict(shared)
    put["frame"] = _one(frames["prop"], "prop", (4,))
    return _rebuild(old, put, drop=own)


def _check_element(page):
    """Raises ValueError if its frames aren't on its sheet."""
    sheet = find_sheet(page.get("sheet", ""))
    if sheet is None:
        raise ValueError(f"no sheet {page.get('sheet')!r}")
    size = page.get("size")
    if not (
        isinstance(size, list)
        and len(size) == 2
        and all(isinstance(v, int) and v > 0 for v in size)
    ):
        raise ValueError("size is [width, height]")
    sw, sh = Image.open(sheet).size
    for gname, v in page["frames"].items():
        many = isinstance(v, list) and v and isinstance(v[0], list)
        for i, o in enumerate(v if many else [v]):
            if not (
                isinstance(o, list) and len(o) in (2, 4) and all(isinstance(n, int) for n in o)
            ):
                raise ValueError(f"{gname}: a frame is [x, y] or [x, y, w, h]")
            x, y, w, h = o if len(o) == 4 else (*o, *size)
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > sw or y + h > sh:
                raise ValueError(f"{gname} {i + 1}: {o} is off the sheet ({sw}x{sh})")


def _save_element(req, to):
    effect, name = req.get("effect"), req.get("name")
    raw, seen = json.loads(THEME.read_text()), load_theme(THEME)
    slot = next((s for s in _slots(seen) if s[0] == effect and s[1] == name), None)
    if slot is None:
        raise ValueError(f"no {effect} called {name}")
    _, _, game, path = slot
    page = req["spec"]
    _check_element(page)

    def at(theme):
        for k in path:
            theme = theme[k]
        return theme

    old = at(seen)
    merged = _element_spec(effect, old, page)
    key = (
        f"prop {name}"
        if effect == "prop"
        else (path[-1] if path[0] != "games" else f"{game} {path[-1]}")
    )
    if to == "mine":
        if effect == "prop":
            raise ValueError("a prop is saved to the repo (sprites.json doesn't hold props)")
        repo = at(raw)
        set_sprite(key, sprite_diff(repo, merged))
        return {"ok": True}
    text = THEME.read_text()
    if merged != at(raw):  # (an unchanged one leaves the file as it is)
        value = dump(merged).rstrip("\n").replace("\n", "\n" + " " * (4 * len(path)))
        write(THEME, set_path(text, path, value))
    if key in sprite_overrides():
        set_sprite(key, None)
    return {"ok": True}


def state():
    theme = load_theme(THEME)  # (with your sprites.json over it)
    repo = set(json.loads(CHARACTERS.read_text())) | set(json.loads(THEME.read_text())["enemies"])
    mine = sprite_overrides()
    entries = [
        {
            "kind": e.kind,
            "name": e.name,
            "game": e.game,
            "spec": e.spec,
            "key": e.name,
            "settings": settings({"kind": e.kind, "spec": e.spec, "game": e.game}),
        }
        for e in Catalog(SPRITES).entries()
    ]
    effects = _effects(theme) + _element_entries(theme)
    for e in entries + effects:
        e["yours"] = sorted(mine.get(e["key"], {}))  # the keys sprites.json changes
        e["in_repo"] = e["kind"] == "effect" or e["name"] in repo
    names = Counter(
        f
        for e in entries
        for spec in [e["spec"]] + [e["spec"][v] for v in VARIANTS if v in e["spec"]]
        for f in (spec.get("frames", spec))
    )
    others = Counter(k for e in entries for k in e["spec"] if k not in FORM_KEYS)
    families = sorted({e["spec"]["family"] for e in entries if "family" in e["spec"]})
    from spriteboard.mario.enemies.base import PUFF_FRAME
    from spriteboard.mario.games import tuning

    rates = {
        g: {
            "splash": tuning(g).SPLASH_FRAME,
            "spray": tuning(g).SPRAY_FRAME,
            "puff": PUFF_FRAME,
            "smoke": PUFF_FRAME,
        }
        for g in ("SMB1", "SMB3", "SMW")
    }
    cat = LevelCatalog()
    return {
        "entries": entries + effects,
        "sheets": _sheets(),
        "sheet_names": {s: n for s in _sheets() if (n := (cat.sheets.get(s) or {}).get("name"))},
        "effects": EFFECTS,
        "elements": ELEMENTS,
        "effect_rates": rates,
        "behaviors": _behaviors(),
        "families": families,
        "used_in": _used_in(theme),
        "frame_names": [n for n, _ in names.most_common()],
        "settings": [n for n, _ in others.most_common()],
        "form_keys": FORM_KEYS,
    }


def settings(req):
    """An entry's settings ({"kind", "spec", "game"}): what its class reads, each with
    its default in its game, the game's own, and why they differ (settings.describe),
    and what the class does differently that isn't a number. Asked again when the form
    changes what class it is (its behavior). Characters have none yet."""
    from spriteboard.mario import settings as st

    if req.get("kind") == "character":
        return {
            "class": None,
            "settings": [],
            "notes": [],
            "frames": st.describe_frames(st.CHARACTER_FRAMES),
        }
    if req.get("kind") != "enemy":
        return {"class": None, "settings": [], "notes": [], "frames": []}
    from spriteboard.mario.enemies import enemy_class
    from spriteboard.mario.games import tuning

    spec = req.get("spec") or {}
    frames = dict.fromkeys(spec.get("frames", {}))
    frames["_spec"] = spec
    cls = enemy_class(spec.get("behavior", "walk"), frames)
    game = req.get("game") or game_of(spec.get("sheet", ""))
    return {
        "class": cls.__name__,
        "settings": st.describe(cls, spec, tuning(game)),
        "notes": st.notes_of(cls),
        "frames": st.describe_frames(st.frames_of(cls).values()),
    }


def _used_in(theme):
    """{enemy: [{"where": level name, "levels": 1, "weight", "added": True}, ...]}: the levels
    that add it to their group's pool ("enemies" of a level, or of one of its scenes). The
    studio puts each group's pool in too (studio.enemy_uses), as the scene resolves them."""
    out = {}
    for level in theme.get("levels", []):
        name = level.get("name", level.get("sheet", "?"))
        mixes = [level.get("enemies", {})] + [
            p[-1].get("enemies", {}) for p in level.get("pieces", []) if isinstance(p[-1], dict)
        ]
        for mix in mixes:
            for kind, weight in mix.items():
                out.setdefault(kind, []).append(
                    {"where": name, "levels": 1, "weight": weight, "added": True}
                )
    return out


def _check(kind, name, spec):
    """Raises ValueError if the entry wouldn't load."""
    if not NAME.match(name or ""):
        raise ValueError("a name is lower case letters, digits and _ (starting with a letter)")
    p = prefix(game_of(spec.get("sheet", "")))
    if not name.startswith(p):
        raise ValueError(f"its sheet is {p[:-1].upper()}'s, so its name starts {p}")
    if name == p:
        raise ValueError(f"a name says what it is after {p} (e.g. {p}goomba)")
    if "family" in spec and not NAME.match(spec["family"] or ""):
        raise ValueError("a family is lower case letters, digits and _ (starting with a letter)")
    sheet = find_sheet(spec.get("sheet", ""))
    if sheet is None:
        raise ValueError(f"no sheet {spec.get('sheet')!r}")
    size = spec.get("size")
    if not (
        isinstance(size, list)
        and len(size) == 2
        and all(isinstance(v, int) and v > 0 for v in size)
    ):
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
    lines = dump({name: spec}).rstrip("\n").split("\n")[1:-1]  # (without the outer braces)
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
        lines[at : stop + 1] = entry
    else:
        if not new:
            raise ValueError(f"no enemy called {name}")
        if lines[end - 1].endswith("}"):
            lines[end - 1] += ","  # (the one that was last)
        lines[end:end] = entry
    return "\n".join(lines)


def save(req):
    """Save an entry: {"kind", "name", "spec", "new", "to": "mine" (sprites.json) or "repo"}."""
    to = req.get("to", "mine")
    if to not in ("mine", "repo"):
        raise ValueError('save "to" is "mine" (sprites.json) or "repo"')
    if req.get("kind") == "effect":
        if req.get("effect") in ELEMENTS:
            return _save_element(req, to)
        return _save_effect(req, to)
    kind, name, spec, new = req["kind"], req["name"], req["spec"], bool(req.get("new"))
    if kind not in ("character", "enemy"):
        raise ValueError(f"unknown kind {kind!r}")
    _check(kind, name, spec)
    other = Catalog(SPRITES).get(name)
    if new and other:  # (one name, one sprite, in either file)
        raise ValueError(f"there's already a {other.kind} called {name}")
    if not new and not other:
        raise ValueError(f"no {kind} called {name}")
    repo = (
        json.loads(CHARACTERS.read_text())
        if kind == "character"
        else json.loads(THEME.read_text())["enemies"]
    )
    if to == "mine":
        set_sprite(name, sprite_diff(repo[name], spec) if name in repo else {"kind": kind, **spec})
        return {"ok": True}
    if kind == "character":
        repo[name] = spec
        write(CHARACTERS, dump(repo))
    else:
        write(THEME, _replace_enemy(THEME.read_text(), name, spec, name not in repo))
    if name in sprite_overrides():
        set_sprite(name, None)
    return {"ok": True}


def revert(req):
    """Take a sprite out of sprites.json ({"key": its name, or an effect's "SMW splash"}):
    the repo's entry again (one of yours that isn't in the repo is gone)."""
    key = req.get("key")
    if key not in sprite_overrides():
        raise ValueError(f"{key!r} isn't in sprites.json")
    set_sprite(key, None)
    return {"ok": True}


# --- a replay: the enemy being edited, run against Mario ---------------------------------

REPLAY_DT = 1 / 30
REPLAY_MAX = 20.0  # s at most
REPLAY_AFTER = 1.0  # s more once it's gone


def replay(sc, req):
    """Run an enemy as this entry has it ({"name", "spec"}; "at": [level, piece] to
    choose the scene) in one of its game's scenes, against Mario, for as long as it's
    about: every frame drawn (a strip of panels, as a PNG) and where it was and what
    it was doing ("state"), and where it touched him, if it did (touch.py), so the
    studio can show its path, the time each part takes, and any touch. sc: a MarioScene of the replay's own (not Live's)."""
    import base64
    import io
    import random
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from spriteboard.mario.touch import touching
    from spriteboard.scene import H, W

    kind, spec = req["name"], req["spec"]
    _check("enemy", kind, spec)
    game = game_of(spec["sheet"])
    sc.use_enemy(kind, spec)
    used = [
        (li, pi)
        for li, lv in enumerate(sc.levels)
        if lv.game == game
        for pi, stage in enumerate(lv.stages)
        if kind in stage.enemies
    ]
    others = [
        (li, pi)
        for li, lv in enumerate(sc.levels)
        if lv.game == game
        for pi in range(len(lv.stages))
    ]
    if not others:
        raise ValueError(f"there are no {game} scenes here to try it in")
    at = tuple(req["at"]) if req.get("at") and tuple(req["at"]) in others else (used or others)[0]
    # (the same run each time, for the same settings)
    random.seed(req.get("seed", 1))
    sc.goto(*at)
    # (as tools/impact.py's runs: the same seed, the same run)
    sc.fresh_run()
    t0 = datetime(2026, 11, 24, 12, 0, 5, tzinfo=ZoneInfo("America/Denver"))
    clock = [0.0]

    def step():
        clock[0] += REPLAY_DT
        return sc.render(t0 + timedelta(seconds=clock[0]), REPLAY_DT)

    for _ in range(20):  # (the hero settles in first)
        step()
    sc.director.send(kind)
    frames, track, seen, after = [], [], None, 0
    for n in range(int(REPLAY_MAX / REPLAY_DT)):
        if sc.enemy is None and sc.director.pending == kind and sc.hero.state == "idle":
            sc.director.send(kind)  # (one that waits for him to stand still)
        sc.hero.notes = []  # (what he decides this frame, and why)
        frames.append(step())
        said = sc.hero.notes
        sc.hero.notes = None
        mine = (
            sc.enemy
            if sc.enemy is not None and sc.enemy.kind == kind
            else next((o for o in sc.walking_off if o.kind == kind), None)
        )
        h = sc.hero
        e = touch = None
        if mine is not None:
            seen = type(mine).__name__
            f = mine.frame
            e = [
                round(mine.x + mine.frames["walk"][0].w / 2, 2),
                round(mine.top_y, 2),
                f.w,
                f.h,
                mine.state,
                mine.dir,
            ]
            # any of it drawn over any of him when it shouldn't be (touch.py): where
            touch = next((list(box) for o, _, box in touching(sc) if o is mine), None)
        elif seen:
            after += 1
        track.append({"e": e, "h": [round(h.x, 2), h.state], "t": touch, "n": said})
        if after * REPLAY_DT >= REPLAY_AFTER or (not seen and n * REPLAY_DT > 8):
            break  # gone, or it never came
    strip = Image.new("RGB", (W, H * len(frames)))
    for i, img in enumerate(frames):
        strip.paste(img, (0, i * H))
    buf = io.BytesIO()
    strip.save(buf, "PNG", optimize=False, compress_level=3)
    lv = sc.levels[at[0]]
    return {
        "ok": True,
        "dt": REPLAY_DT,
        "w": W,
        "h": H,
        "frames": len(frames),
        "strip": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"),
        "track": track,
        "came": bool(seen),
        "class": seen or None,
        "at": list(at),
        "scene": f"{lv.name}, x={lv.stages[at[1]].x}",
        "scenes": [
            [
                li,
                pi,
                f"{sc.levels[li].name}, x={sc.levels[li].stages[pi].x}",
                (li, pi) in used,
            ]
            for li, pi in (used + [p for p in others if p not in used])
        ],
    }
