"""Super Mario World: its stage maps are foreground only, so each scene is three layers: the
sky, one of the game's backgrounds, then the stage. Shared by build_scenes.py and the Scenes tab.

The background sheets (SMW/Backgrounds/) are grids of 512-wide panels, each a whole background
(repeating every 512 px across). The animated sheet has one per row, its 4 frames side by side.
Every panel's sky is a placeholder color, filled with the level's "sky" color.
"""

import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

PREFIX = "SNES - Super Mario World - "

STILL = "smw/backgrounds/backgrounds"
ANIMATED = "smw/backgrounds/backgrounds-animated"
PLACEHOLDER = (0, 132, 132)
SKIES = [
    (248, 224, 176),
    (216, 248, 216),
    (0, 96, 184),
    (0, 0, 0),
    (16, 72, 56),
    (24, 48, 72),
    (152, 224, 224),
    (248, 248, 248),
]
ANIMATED_FPS = 7.5

_COLS = [8, 522, 1036, 1550]
_STILL_ROWS = [28, 468, 908, 1348, 1788, 2228, 2688, 3148, 3668]
_STILL_TALL = {3148, 3668}
_ANIM_ROWS = [
    28,
    468,
    908,
    1348,
    1788,
    2228,
    2668,
    3108,
    3548,
    3988,
    4428,
    4868,
    5308,
    5748,
    6188,
    6628,
    7088,
    7528,
]

_STILL_NAMES = [
    ["Hills (green)", "Hills (blue)", "Hills (olive)", "Hills and snowy peak"],
    ["Bushes (green)", "Bushes (gray)", "Bushes (dark)", "Bushes (olive)"],
    ["Rock spires (green)", "Rock spires (tan)", "Rock spires (gray)", "Rocks and clouds (ice)"],
    [
        "Rocks and clouds (tan)",
        "Rocks and clouds (gray)",
        "Rocks and clouds (dark)",
        "Rocks and clouds (green)",
    ],
    ["Mountains (green)", "Mountains (tan)", "Hills (rounded)", "Cloud banks"],
    ["Castle wall (blue)", "Castle wall (gray)", "Castle wall (olive)", "Ship's planks"],
    ["Mesh (light)", "Mesh (blue)", "Floating bricks", None],
    ["Cave rocks (gray)", "Cave rocks (brown)", "Castle windows", "Mist (dark)"],
    ["Mist (purple)", "Water", "Fish", None],
]
_ANIM_NAMES = [
    "Crystals (purple)",
    "Cave (brown)",
    "Cave (blue)",
    "Night sky",
    "Night sky (black ground)",
    "Ghost lights (green)",
    "Ghost lights (blue)",
    "Ghost lights (tan)",
    "Ghost lights (navy)",
    "Ghost lights (dark)",
    "Ghost lights (black)",
    "Castle pillars (white)",
    "Castle pillars (gray)",
    "Castle pillars (blue)",
    "Castle pillars (olive)",
    "Castle pillars (green)",
    "Sparks",
    "Arches",
]


# The game draws these at half brightness in five rooms (level mode $0C, whose color math averages
# layer 2 with black: LevCGADSUBtable), though not the sky through their windows.
HALF_BRIGHT = ["A6", "A8", "A10", "S53"]
# These stay put on the screen as it goes up a tall room, with this row at the top of it.
SCREEN_ROWS = {"S70": 192, "S71": 192, "S72": 192}


def backgrounds():
    """{id: {"name", "sheet", "frames": [[x, y, w, h], ...], "fps"}}. Some have "under": [x, y, w, h],
    another panel its frames are drawn over; "half": drawn at half brightness (panel() does both);
    or "row": the row at the top of the screen in a tall place, wherever that is (window())."""
    out = _backgrounds()
    for i in HALF_BRIGHT:
        out[i + "h"] = {**out[i], "name": out[i]["name"] + ", half bright", "half": True}
    for i, row in SCREEN_ROWS.items():
        out[i]["row"] = row
    # a bit of a panel with nothing on it
    x, y = _COLS[0], _STILL_ROWS[0]
    out["none"] = {"name": "None", "sheet": STILL, "frames": [[x, y, 16, 16]], "fps": 0}
    return out


def _backgrounds():
    out = {}
    for r, y in enumerate(_STILL_ROWS):
        h = 512 if y in _STILL_TALL else 432
        for c, x in enumerate(_COLS):
            name = _STILL_NAMES[r][c]
            if name:
                out[f"S{r}{c}"] = {
                    "name": name,
                    "sheet": STILL,
                    "frames": [[x, y, 512, h]],
                    "fps": 0,
                }
    for r, y in enumerate(_ANIM_ROWS):
        out[f"A{r}"] = {
            "name": _ANIM_NAMES[r],
            "sheet": ANIMATED,
            "frames": [[x, y, 512, 432] for x in _COLS],
            "fps": ANIMATED_FPS,
        }
    # the Arches row isn't four frames: it's the arches, then the wall torches' two flame
    # frames on their own (the rest placeholder), then a credit box. Each frame is a flame
    # frame over the arches.
    y = _ANIM_ROWS[17]
    out["A17"].update(
        frames=[[_COLS[1], y, 512, 432], [_COLS[2], y, 512, 432]], under=[_COLS[0], y, 512, 432]
    )
    return out


def panel(img, bg, frame):
    """One frame of a background, cut from its sheet (a PIL image), with what's "under" it showing
    through its placeholder (the Arches' torch flames over the arches)."""
    x, y, w, h = frame
    out = img.crop((x, y, x + w, y + h)).convert("RGB")
    if "under" in bg:
        ux, uy, _uw, _uh = bg["under"]
        a, under = np.asarray(out), np.asarray(img.crop((ux, uy, ux + w, uy + h)).convert("RGB"))
        out = Image.fromarray(np.where((a == PLACEHOLDER).all(2, keepdims=True), under, a))
    if bg.get("half"):
        a = np.asarray(out)
        out = Image.fromarray(np.where((a == PLACEHOLDER).all(2, keepdims=True), a, a // 2))
    return out


# Each stage's background and sky as the game draws them, from a Lunar Magic export
# (tools/lunar_magic.py): {sheet: {"level", "background", "sky", ...}}.
_LEVELS = Path(__file__).with_name("smw_levels.json")
LEVELS = json.loads(_LEVELS.read_text()) if _LEVELS.exists() else {}

# Otherwise a guess, by world and kind of stage. Change any in the scene picker.
_WORLD = {
    "Yoshi's Island": "S00",
    "Donut Plains": "S40",
    "Vanilla Dome": "A2",
    "Twin Bridges": "S23",
    "Forest of Illusion": "A1",
    "Chocolate Island": "S30",
    "Valley of Bowser": "A2",
    "Star World": "A3",
    "Special World": "S02",
    "Miscellaneous": "S00",
}
_GHOST = {
    "Donut Plains": "A8",
    "Vanilla Dome": "A6",
    "Forest of Illusion": "A5",
    "Chocolate Island": "A7",
    "Valley of Bowser": "A10",
}
_CASTLE = {
    "Yoshi's Island": "A11",
    "Donut Plains": "A12",
    "Vanilla Dome": "A13",
    "Twin Bridges": "A14",
    "Forest of Illusion": "A15",
    "Chocolate Island": "A12",
    "Valley of Bowser": "A12",
}


def default_sky(sheet):
    return LEVELS.get(sheet, {}).get("sky")


def default_background(world, title, sheet=None):
    if sheet in LEVELS and "background" in LEVELS[sheet]:
        return LEVELS[sheet]["background"]
    t = title.lower()
    if "ghost" in t or "secret house" in t:
        return _GHOST.get(world, "A9")
    if any(k in t for k in ("castle", "fortress", "door", "boss room")):
        return _CASTLE.get(world, "A12")
    if "switch palace" in t:
        return "S60"
    if world == "Twin Bridges" and "cookie" in t:
        return "S21"
    if world == "Vanilla Dome" and ("secret 2" in t or "secret 3" in t):
        return "S03"
    if world == "Donut Plains" and "secret" in t:
        return "A2"
    return _WORLD.get(world, "S00")


# Stages painted on solid black where the background should show (their art has black in it
# too, so only a whole 16 px tile of black is see-through)
ON_BLACK = {"smw/stages/ludwigs-castle-boss-room"}
# Those painted on a solid color that's nowhere in their art: every pixel of it is see-through
ON_COLOR = {"smw/stages/bonus-game": (248, 224, 176)}


def stage_image(sheet, img):
    if sheet not in ON_BLACK and sheet not in ON_COLOR:
        return img
    a = np.array(img.convert("RGBA"))
    if sheet in ON_COLOR:
        a[(a[..., :3] == ON_COLOR[sheet]).all(axis=2), 3] = 0
        return Image.fromarray(a)
    for y in range(0, a.shape[0], 16):
        for x in range(0, a.shape[1], 16):
            tile = a[y : y + 16, x : x + 16]
            if not tile[..., :3].any():
                tile[..., 3] = 0
    return Image.fromarray(a)


def stage_png(sheet, path):
    if sheet not in ON_BLACK and sheet not in ON_COLOR:
        return path.read_bytes()
    buf = io.BytesIO()
    with Image.open(path) as img:
        stage_image(sheet, img).save(buf, "PNG")
    return buf.getvalue()


# the game screen, in stage pixels (the background moves with this camera)
TV_W, TV_H = 256, 224


def tall_span(bg, y0, w, h, repeat=False):
    """The span [y0, h] of a tall place (a map, or an area with its own background) on this
    background: taller than it, no wider, and not "bg_repeat"; else None."""
    bw, bh = bg["frames"][0][2:]
    return [y0, h] if h > bh and w <= bw and not repeat else None


def window(level, x, top, bg, span=None):
    """Where a scene's 64x32 window sits on its background: [x, y] on the panel. As the game draws
    it: the background lies on the stage pixel for pixel, repeating every panel size across and
    down, from the top of the stage or "bg_y" rows down (smw_levels.json). "bg_shift" [dx, dy]
    moves it.
    In a tall place (span = tall_span()) it doesn't repeat down but moves with the camera
    (parallax): a TV screen, TV_W x TV_H, centered on the scene (kept inside the place), whose top
    shows the background from row round((camera top - y0) / (height - TV_H) * (panel height -
    TV_H)); the scene is that far below it."""
    w, h = bg["frames"][0][2:]
    dx, dy = level.get("bg_shift", [0, 0])
    if span:
        y0, tall = span
        cam = max(y0, min(y0 + tall - TV_H, top + 16 - TV_H // 2))
        off = (2 * (cam - y0) * (h - TV_H) + (tall - TV_H)) // (2 * (tall - TV_H))
        off = bg.get("row", max(0, min(h - TV_H, off)))
        return [(x + dx) % w, (off + top - cam + dy) % h]
    y0 = LEVELS.get(level.get("sheet"), {}).get("bg_y", 0)
    return [(x + dx) % w, (top - y0 + dy) % h]


# SMW's sprite numbers (as in a level's sprite list) that are enemies, by name.
# Items, platforms, blocks, generators and the like are left out.
ENEMIES = {
    0x00: "Green Koopa (no shell)",
    0x01: "Red Koopa (no shell)",
    0x02: "Blue Koopa (no shell)",
    0x03: "Yellow Koopa (no shell)",
    0x04: "Green Koopa",
    0x05: "Red Koopa",
    0x06: "Blue Koopa",
    0x07: "Yellow Koopa",
    0x08: "Green Paratroopa",
    0x09: "Green Paratroopa (bouncing)",
    0x0A: "Red Paratroopa (vertical)",
    0x0B: "Red Paratroopa (horizontal)",
    0x0C: "Yellow Paratroopa",
    0x0D: "Bob-omb",
    0x0F: "Goomba",
    0x10: "Paragoomba (bouncing)",
    0x11: "Buzzy Beetle",
    0x13: "Spiny",
    0x14: "Spiny (falling)",
    0x15: "Cheep Cheep (across)",
    0x16: "Cheep Cheep (up and down)",
    0x17: "Cheep Cheep (flopping)",
    0x18: "Cheep Cheep (jumping)",
    0x1A: "Piranha Plant",
    0x1B: "Bouncing football",
    0x1C: "Bullet Bill",
    0x1D: "Hopping Flame",
    0x1E: "Lakitu",
    0x1F: "Magikoopa",
    0x22: "Net Koopa (green, vertical)",
    0x23: "Net Koopa (red, vertical)",
    0x24: "Net Koopa (green, horizontal)",
    0x25: "Net Koopa (red, horizontal)",
    0x26: "Thwomp",
    0x27: "Thwimp",
    0x28: "Big Boo",
    0x29: "Koopaling",
    0x2A: "Piranha Plant (upside down)",
    0x2E: "Spike Top",
    0x30: "Dry Bones (throws bones)",
    0x31: "Bony Beetle",
    0x32: "Dry Bones",
    0x33: "Podoboo",
    0x37: "Boo",
    0x38: "Eerie",
    0x39: "Eerie (wavy)",
    0x3A: "Urchin",
    0x3B: "Urchin (wall to wall)",
    0x3C: "Urchin (follows walls)",
    0x3D: "Rip Van Fish",
    0x3F: "Para-Goomba",
    0x40: "Para-Bomb",
    0x41: "Dolphin (long jump)",
    0x42: "Dolphin (short jump)",
    0x43: "Dolphin (vertical)",
    0x44: "Torpedo Ted",
    0x46: "Diggin' Chuck",
    0x47: "Swimming fish",
    0x4B: "Pipe Lakitu",
    0x4D: "Monty Mole (ground)",
    0x4E: "Monty Mole (ledge)",
    0x4F: "Jumping Piranha Plant",
    0x50: "Jumping Piranha Plant (fire)",
    0x51: "Ninji",
    0x61: "Floating skulls",
    0x65: "Chainsaw",
    0x66: "Chainsaw (upside down)",
    0x67: "Grinder",
    0x68: "Fuzzy",
    0x6E: "Dino-Rhino",
    0x6F: "Dino-Torch",
    0x70: "Pokey",
    0x71: "Super Koopa (red cape)",
    0x72: "Super Koopa (yellow cape)",
    0x73: "Super Koopa (feather)",
    0x86: "Wiggler",
    0x91: "Chargin' Chuck",
    0x92: "Splittin' Chuck",
    0x93: "Bouncin' Chuck",
    0x94: "Whistlin' Chuck",
    0x95: "Clappin' Chuck",
    0x97: "Puntin' Chuck",
    0x98: "Pitchin' Chuck",
    0x99: "Volcano Lotus",
    0x9A: "Sumo Bro",
    0x9B: "Hammer Bro",
    0x9E: "Ball 'n' Chain",
    0x9F: "Banzai Bill",
    0xA2: "Mechakoopa",
    0xA4: "Floating spike ball",
    0xA5: "Sparky",
    0xA6: "Hothead",
    0xA8: "Blargg",
    0xA9: "Reznor",
    0xAA: "Fishbone",
    0xAB: "Rex",
    0xAC: "Wooden spike (down)",
    0xAD: "Wooden spike (up)",
    0xAE: "Fishin' Boo",
    0xAF: "Boo Block",
    0xB0: "Boo Stream",
    0xB2: "Falling spike",
    0xB4: "Grinder (free)",
    0xBD: "Sliding Blue Koopa",
    0xBE: "Swooper",
    0xBF: "Mega Mole",
    0xC2: "Blurp",
    0xC3: "Porcu-Puffer",
    0xC5: "Big Boo (boss)",
    0xDA: "Green Koopa shell",
    0xDB: "Red Koopa shell",
    0xDC: "Blue Koopa shell",
    0xDD: "Yellow Koopa shell",
    0xDE: "Eeries (group of 5)",
}


def level_sprites(mwl, vertical=False):
    """[[x, y, number], ...] in level pixels, from a Lunar Magic .mwl file's bytes. Its 4th
    part is the sprite list (after an 8-byte header): one header byte, then 3 bytes a sprite,
    ending at 0xFF."""
    table = int.from_bytes(mwl[4:8], "little")
    off = int.from_bytes(mwl[table + 24 : table + 28], "little")
    size = int.from_bytes(mwl[table + 28 : table + 32], "little")
    d = mwl[off + 8 : off + size]
    out = []
    for i in range(1, len(d) - 2, 3):
        b1, b2, num = d[i], d[i + 1], d[i + 2]
        if b1 == 0xFF:
            break
        screen = (b1 >> 1 & 1) << 4 | (b2 & 15)
        if vertical:
            x, y = (b1 & 1) * 16 + (b2 >> 4), screen * 16 + (b1 >> 4)
        else:
            x, y = screen * 16 + (b2 >> 4), (b1 >> 4) | (b1 & 1) << 4
        out.append([x * 16, y * 16, num])
    return out


# Which of the theme's enemy kinds (mario.json "enemies") stands in for each SMW sprite
# number; the rest aren't drawn.
KINDS = {
    0x00: "smw_koopa",
    0x04: "smw_koopa",
    0xDA: "smw_koopa",
    0x01: "smw_koopa_red",
    0x05: "smw_koopa_red",
    0xDB: "smw_koopa_red",
    0x02: "smw_koopa_blue",
    0x06: "smw_koopa_blue",
    0xDC: "smw_koopa_blue",
    0xBD: "smw_koopa_blue",
    0x03: "smw_koopa_yellow",
    0x07: "smw_koopa_yellow",
    0xDD: "smw_koopa_yellow",
    0x08: "smw_paratroopa",
    0x09: "smw_paratroopa",
    0x0C: "smw_paratroopa",
    0x0A: "smw_paratroopa_red",
    0x0B: "smw_paratroopa_red",
    0x0F: "smw_goomba",
    0x10: "smw_goomba",
    0x3F: "smw_para_goomba",
    0x40: "smw_para_bobomb",
    0x11: "smw_beetle",
    0xAB: "smw_rex",
    0x37: "smw_boo",
    0x30: "smw_drybones",
    0x32: "smw_drybones",
    0x15: "smw_cheep_swim",
    0x16: "smw_cheep_swim",
    0x17: "smw_cheep",
    0x18: "smw_cheep",
    0x1C: "smw_bullet",
    0x9F: "smw_bullet",
    0x0D: "smw_bobomb",
    0x13: "smw_spiny",
    0x14: "smw_spiny",
    0x1F: "smw_magikoopa",
    0x27: "smw_thwimp",
    0x44: "smw_torpedo_ted",
    0xC2: "smw_blurp",
    0x3D: "smw_rip_van_fish",
    0xA2: "smw_mechakoopa",
    0x2E: "smw_spike_top",
    0xBE: "smw_swooper",
    0x4D: "smw_monty_mole",
    0x4E: "smw_monty_mole",
    0x31: "smw_bony_beetle",
    0xAA: "smw_fishbone",
    0xAE: "smw_fishin_boo",
    0x38: "smw_eerie",
    0x39: "smw_eerie_wavy",
    0xDE: "smw_eerie_wavy",
    0x22: "smw_net_koopa_green",
    0x24: "smw_net_koopa_green",
    0x23: "smw_net_koopa_red",
    0x25: "smw_net_koopa_red",
}
FALLBACK_ENEMIES = {"smw_goomba": 3, "smw_koopa": 1}


def fallback_enemies(title):
    """For a stage with none of KINDS: Boos in ghost houses, Dry Bones in castles."""
    t = title.lower()
    if "ghost" in t or "secret house" in t:
        return {"smw_boo": 1}
    if any(k in t for k in ("castle", "fortress", "door", "boss room")):
        return {"smw_drybones": 1}
    return dict(FALLBACK_ENEMIES)


# Levels whose ground is ice, by level number: the game makes them slippery with an
# entrance type of 5 (SMWDisX DATA_05F200 bits 3-5).
SLIPPERY = {"10B", "12D", "1BF", "1C2", "1C3"}


def slippery(sheet):
    return (LEVELS.get(sheet, {}).get("level") or "").upper() in SLIPPERY


# The underwater levels whose layer 3 is the fish (SMWDisX Layer3Ptr: tileset 9 with
# the level's layer 3 setting 3, DATA_05F200 bits 6-7): Soda Lake, Star World 2 and
# Forest of Illusion 4's water. The fish are the "Stars" panel (S82), the 512x512
# layer 3 tilemap as the game draws it. They don't animate: the layer sits on the
# level vertically (it scrolls with layer 1) and drifts left 15 px/s (DATA_05CBEB,
# $40/256 px a frame), in front of everything.
FISH_LEVELS = {"011", "130", "1C1"}
FISH = "S82"
FISH_DRIFT = 15.0


def fish_layer(sheet):
    return (LEVELS.get(sheet, {}).get("level") or "").upper() in FISH_LEVELS


# The Sunken Ghost Ship's deck has mist drifting over everything, as the fish do. It's added to the
# colors under it (level mode $0E), so they show through.
MIST_LEVELS = {"018"}
MIST = "S80"


def mist_layer(sheet):
    return (LEVELS.get(sheet, {}).get("level") or "").upper() in MIST_LEVELS


def front_layer(sheet):
    """What drifts in front of everything on a map: {"id": its panel, "adds": whether its colors are
    added to what's under it}, or None."""
    if mist_layer(sheet):
        return {"id": MIST, "adds": True}
    return {"id": FISH, "adds": False} if fish_layer(sheet) else None


# The half-bright rooms (level mode $0C): the first of Donut, Valley, the second of Vanilla and Forest
# Ghost House, and the Sunken Ghost Ship's hold. Their ghosts are see-through too.
SEE_THROUGH_LEVELS = {"004", "114", "1EA", "1FA", "0F8"}


def see_through(sheet):
    return (LEVELS.get(sheet, {}).get("level") or "").upper() in SEE_THROUGH_LEVELS


REX_LEVELS = (
    "Chocolate Island 1",
    "Chocolate Island 2",
    "Chocolate Island 4",
    "Chocolate Island 5",
)
SWIMMERS = {"smw_cheep_swim", "smw_torpedo_ted", "smw_blurp", "smw_rip_van_fish", "smw_fishbone"}
# Under water (out of a ghost house or castle) only the swimmers: Mario can't
# jump there as he does on land, so nothing he'd stomp.
WATER_ENEMIES = {"smw_cheep_swim": 2, "smw_blurp": 2, "smw_rip_van_fish": 1}


def indoors(title):
    t = title.lower()
    return any(
        k in t for k in ("ghost", "secret house", "ship", "castle", "fortress", "door", "boss room")
    )


def default_enemies(sheet, underwater=False):
    """A level's enemy mix from where the game puts its enemies (the Lunar Magic table): {kind: how
    many the level has}, else fallback_enemies()."""
    title = LEVELS.get(sheet, {}).get("title", sheet).split(" - ")[-1]
    out = {}
    for _, _, num in LEVELS.get(sheet, {}).get("enemies_at", []):
        kind = KINDS.get(num)
        if (
            kind is None
            or (kind == "smw_rex" and not title.startswith(REX_LEVELS))
            or (kind in SWIMMERS and not underwater)
            or (underwater and not indoors(title) and kind not in SWIMMERS)
        ):
            continue
        out[kind] = out.get(kind, 0) + 1
    if out:
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))
    if underwater and not indoors(title):
        return dict(WATER_ENEMIES)
    return fallback_enemies(LEVELS.get(sheet, {}).get("title", sheet))


# --- Animated stage tiles -------------------------------------------------
# The stage sheets are stills: each ?-block, coin and so on shows one frame. The animated
# tiles sheet has every frame, so a scene finds those tiles in its stage window (an exact
# match on any frame) and cycles them. Frames are [x, y, w, h] on TILES, in the game's order;
# magenta is see-through. Turn blocks aren't here: they only spin once hit.
TILES = "smw/misc/foreground-tiles-animated"
TILE_KEY = (248, 0, 248)
TILE_FPS = 7.5


def _ROW(y, xs, w=16, h=16):
    return [[x, y, w, h] for x in xs]


TILE_ANIMS = {
    "berry_red": _ROW(24, (8, 32, 56, 32)),
    "berry_pink": _ROW(48, (8, 32, 56, 32)),
    "berry_green": _ROW(72, (8, 32, 56, 32)),
    "coin": _ROW(184, (8, 32, 56, 80)),
    "blue_coin": _ROW(224, (8, 32, 56, 80)),
    "question": _ROW(264, (8, 32, 56, 80)),
    "yoshi_coin": [*_ROW(112, (8, 32, 56, 80, 104), h=32), *_ROW(112, (80, 56, 32), h=32)],
    "note_block": [*_ROW(256, (200, 224, 248)), [224, 256, 16, 16]],
    "muncher": _ROW(296, (200, 224)),
    "escalator": _ROW(168, (200, 216, 232, 248), w=8, h=24),
    "water": _ROW(64, (344, 368, 392, 416)),
}
TILE_STEPS = 8  # every animation's cycle divides this


def find_tiles(stage, tiles):
    """Where the animated tiles are on a stage sheet: [[x, y, name], ...]. stage: RGBA array of the
    stage sheet; tiles: RGB array of TILES."""
    import numpy as np

    def pack(a):
        return (a[..., 0].astype(np.int32) << 16) | (a[..., 1].astype(np.int32) << 8) | a[..., 2]

    P = np.where(stage[..., 3] > 0, pack(stage), -1)
    H, W = P.shape
    colors, counts = np.unique(P, return_counts=True)
    count = dict(zip(colors.tolist(), counts.tolist(), strict=False))
    found = []
    for name, frames in TILE_ANIMS.items():
        hits = set()
        for fx, fy, w, h in frames:
            t = tiles[fy : fy + h, fx : fx + w]
            T = np.where((t == TILE_KEY).all(2), -1, pack(t))
            ys, xs = np.nonzero(T != -1)
            first = min(range(len(ys)), key=lambda i: count.get(int(T[ys[i], xs[i]]), 0))
            cy, cx = np.nonzero(
                P[ys[first] : H - h + 1 + ys[first], xs[first] : W - w + 1 + xs[first]]
                == T[ys[first], xs[first]]
            )
            for py, px in np.ndindex(h, w):
                if not len(cy):
                    break
                if T[py, px] == -1:
                    continue
                keep = P[cy + py, cx + px] == T[py, px]
                cy, cx = cy[keep], cx[keep]
            hits.update(zip(cx.tolist(), cy.tolist(), strict=False))
        # a step can be another one shifted (the water's, by half a tile), so a row of tiles also
        # matches in between: of those that overlap, the ones on the map's 16 px grid are real
        w, h = frames[0][2:]
        kept = []
        for x, y in sorted(hits, key=lambda at: (at[0] % 16 + at[1] % 16 > 0, at)):
            if all(abs(x - kx) >= w or abs(y - ky) >= h for kx, ky in kept):
                kept.append((x, y))
        found += [[x, y, name] for x, y in sorted(kept)]
    return found


def animate(window, at, found, tiles):
    """TILE_STEPS frames of a stage window (RGBA array) whose top-left is `at` on the stage, with
    the animated tiles in it (found: find_tiles) cycling; None if it has none. tiles: RGB array of
    TILES."""
    import numpy as np

    X, Y = at
    H, W = window.shape[:2]
    mine = []
    for x, y, name in found:
        w, h = TILE_ANIMS[name][0][2:]
        if x - X < W and y - Y < H and x - X + w > 0 and y - Y + h > 0:
            mine.append((x - X, y - Y, name))
    if not mine:
        return None
    out = []
    for step in range(TILE_STEPS):
        im = window.copy()
        for x, y, name in mine:
            fx, fy, w, h = TILE_ANIMS[name][step % len(TILE_ANIMS[name])]
            t = tiles[fy : fy + h, fx : fx + w]
            x0, y0, x1, y1 = max(0, -x), max(0, -y), min(w, W - x), min(h, H - y)
            m = ~(t[y0:y1, x0:x1] == TILE_KEY).all(2)
            # where no frame is ever drawn (a ?-block's corners), what's behind it stays
            ever = np.zeros((h, w), bool)
            for gx, gy, _, _ in TILE_ANIMS[name]:
                ever |= ~(tiles[gy : gy + h, gx : gx + w] == TILE_KEY).all(2)
            dst = im[y + y0 : y + y1, x + x0 : x + x1]
            dst[ever[y0:y1, x0:x1]] = 0
            dst[..., :3][m] = t[y0:y1, x0:x1][m]
            dst[..., 3][m] = 255
        out.append(im)
    return out
