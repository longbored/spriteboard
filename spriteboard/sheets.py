"""Characters cut from sprite sheets, described by sprites/characters.json.

Each entry names a sheet (a PNG in the sprites folder), the frame size, the
sheet colour to make transparent, and where each frame's top-left corner is:

    "smb1_mario": {
        "sheet": "sheet.png", "size": [16, 16], "transparent": [146, 144, 255],
        "frames": {"stand": [0, 8], "walk": [[20, 8], [38, 8]], "skid": [76, 8], "jump": [96, 8]}
    }

Only "stand" is required. "walk" is a list of frames played in a loop; "skid"
is shown briefly when the character turns around and "jump" during a hop.
Frames should face right ("faces": "left" if the sheet draws them the other
way); they're mirrored for walking left.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from .sprites import Sprite

SPRITES_DIR = Path(__file__).resolve().parent / "sprites"
MANIFEST = SPRITES_DIR / "characters.json"


@dataclass
class Look:
    """How a walking character is drawn."""
    stand: Sprite
    walk: list = field(default_factory=list)
    skid: Sprite | None = None
    jump: Sprite | None = None
    spin: list = field(default_factory=list)   # a spin jump's turns (SMW)
    kick: Sprite | None = None                 # kicking a shell (SMW)
    duck: Sprite | None = None                 # crouching, for something passing over his head (SMW)
    look_up: Sprite | None = None              # watching something well over his head (SMW)
    dust: list = field(default_factory=list)   # the puff of dust at his feet as he skids (SMW)
    kick_fx: list = field(default_factory=list)  # the burst where his foot meets what he kicks (SMW)
    run: list = field(default_factory=list)    # running, arms out (SMW)
    swim: list = field(default_factory=list)   # swimming strokes, under water (SMW)
    pipe: Sprite | None = None                 # facing out of the screen, going down a pipe (SMW)
    walk_frame_time: float = 0.15
    speed: float = 6.0
    umbrella: bool = False


def _cut(sheet, origin, size, key):
    """A frame at origin [x, y] (frame size from `size`) or [x, y, w, h]."""
    x, y, w, h = origin if len(origin) == 4 else (*origin, *size)
    img = sheet.crop((x, y, x + w, y + h)).convert("RGBA")
    if key:  # one colour, or a list of colours, to make transparent
        keys = {tuple(k) for k in key} if isinstance(key[0], (list, tuple)) else {tuple(key)}
        img.putdata([(0, 0, 0, 0) if p[:3] in keys else p for p in img.getdata()])
    return Sprite.from_image(img)


# The characters' names before they were named by game, so an older config's "cast"
# (or --cast) still finds them.
RENAMED = {"mario": "smb1_mario", "luigi": "smb1_luigi", "mario3": "smb3_mario", "luigi3": "smb3_luigi",
           "mario_smw": "smw_mario", "luigi_smw": "smw_luigi"}


def cast_names(names):
    """These character names as characters.json has them now."""
    return [RENAMED.get(n, n) for n in names]


def load_cast(manifest=MANIFEST):
    """Every character in the manifest, as {name: Look}. Empty if there's no manifest."""
    if not manifest.exists():
        return {}
    cast = {}
    sheets = {}
    for name, spec in json.loads(manifest.read_text()).items():
        if name.startswith("_"):
            continue
        path = manifest.parent / spec["sheet"]
        if path not in sheets:
            sheets[path] = Image.open(path).convert("RGBA")
        sheet = sheets[path]
        size = spec["size"]
        key = tuple(spec["transparent"]) if spec.get("transparent") else None
        frames = spec["frames"]
        mirror = spec.get("faces") == "left"            # (the SMB3 sheet draws them facing left)

        def cut(o):
            sprite = _cut(sheet, o, size, key)
            return Sprite.from_image(sprite.image.transpose(Image.FLIP_LEFT_RIGHT)) if mirror else sprite
        cast[name] = Look(
            stand=cut(frames["stand"]),
            walk=[cut(o) for o in frames.get("walk", [])],
            skid=cut(frames["skid"]) if "skid" in frames else None,
            jump=cut(frames["jump"]) if "jump" in frames else None,
            spin=[cut(o) for o in frames.get("spin", [])],
            kick=cut(frames["kick"]) if "kick" in frames else None,
            duck=cut(frames["duck"]) if "duck" in frames else None,
            look_up=cut(frames["look_up"]) if "look_up" in frames else None,
            dust=[cut(o) for o in frames.get("dust", [])],
            kick_fx=[cut(o) for o in frames.get("kick_fx", [])],
            run=[cut(o) for o in frames.get("run", [])],
            swim=[cut(o) for o in frames.get("swim", [])],
            pipe=cut(frames["pipe"]) if "pipe" in frames else None,
            walk_frame_time=spec.get("walk_frame_time", 0.1),
            speed=spec.get("speed", 7.0),
        )
    return cast
