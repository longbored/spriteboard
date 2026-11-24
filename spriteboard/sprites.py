"""Original pixel-art sprites, drawn as text.

Each sprite is a list of equal-length strings. '.' is transparent; every other
character is looked up in the sprite's palette. Keep sprites small: the whole
panel is 64x32.
"""
from functools import lru_cache

from PIL import Image

# Shared colours
OUTLINE = (18, 16, 28)
SKIN = (240, 184, 140)


class Sprite:
    def __init__(self, rows=None, palette=None, image=None):
        if image is None:
            widths = {len(r) for r in rows}
            assert len(widths) == 1, f"ragged sprite rows: {rows}"
            image = Image.new("RGBA", (widths.pop(), len(rows)), (0, 0, 0, 0))
            px = image.load()
            for y, row in enumerate(rows):
                for x, ch in enumerate(row):
                    if ch != ".":
                        px[x, y] = (*palette[ch], 255)
        self.image = image.convert("RGBA")
        self.w, self.h = self.image.size
        self._cache = {}

    @classmethod
    def from_image(cls, image):
        return cls(image=image)

    def get(self, flip=False, light=1.0):
        """The sprite image, optionally mirrored and dimmed (light 0..1)."""
        level = max(0, min(20, round(light * 20)))
        key = (flip, level)
        if key not in self._cache:
            img = self.image.transpose(Image.FLIP_LEFT_RIGHT) if flip else self.image
            if level < 20:
                f = level / 20
                r, g, b, a = img.split()
                r, g, b = (c.point(lambda v: int(v * f)) for c in (r, g, b))
                img = Image.merge("RGBA", (r, g, b, a))
            self._cache[key] = img
        return self._cache[key]


def palette(**colours):
    return {"K": OUTLINE, "S": SKIN, **colours}


# --- The wanderer: a kid in a red beanie and blue coat (faces right) --------
_WANDERER_PAL = palette(
    R=(220, 48, 48), r=(150, 24, 32), H=(92, 52, 28), B=(48, 96, 220),
    b=(28, 56, 150), P=(60, 56, 72), O=(120, 70, 36), W=(250, 250, 250),
)
WANDERER_STAND = Sprite([
    "...W....",
    "..RRRR..",
    ".RrrrrR.",
    ".HSSSKS.",
    ".HSSSSS.",
    "..SSSS..",
    ".BBBBBb.",
    ".BBBBBSS",
    ".bBBBBb.",
    "..PPPP..",
    "..P..P..",
    ".OO.OO..",
], _WANDERER_PAL)
WANDERER_STEP = Sprite([
    "...W....",
    "..RRRR..",
    ".RrrrrR.",
    ".HSSSKS.",
    ".HSSSSS.",
    "..SSSS..",
    ".BBBBBb.",
    ".BBBBBSS",
    ".bBBBBb.",
    "..PPPP..",
    ".P....P.",
    "OO....OO",
], _WANDERER_PAL)
# Drawn one column left of the wanderer and three rows above; the handle
# (column 8) comes down to the wanderer's front hand.
UMBRELLA = Sprite([
    "...YYYY...",
    ".YYYYYYYY.",
    "YyYyYyYyYy",
    "........K.",
    "........K.",
    "........K.",
    "........K.",
    "........K.",
    "........K.",
    "........K.",
], palette(Y=(250, 200, 40), y=(200, 120, 20)))
ZZZ = Sprite(["WWW", ".W.", "WWW"], palette(W=(200, 210, 255)))

# --- An orange cat (faces right) --------------------------------------------
_CAT_PAL = palette(O=(240, 140, 40), o=(180, 90, 24), E=(120, 220, 80), N=(250, 150, 170))
CAT_WALK_A = Sprite([
    "o......O.O",
    ".o.....OOO",
    ".o.....OEO",
    "..OOoOOOON",
    "..OoOoOO..",
    "..O.O.O.O.",
], _CAT_PAL)
CAT_WALK_B = Sprite([
    ".o.....O.O",
    "o......OOO",
    "o......OEO",
    ".OOOoOOOON",
    "..OoOoOO..",
    "...O.O.O..",
], _CAT_PAL)
CAT_SIT = Sprite([
    "......O.O.",
    "......OOO.",
    "......OEON",
    ".....OOO..",
    "o...OoOO..",
    ".ooOOOOOO.",
], _CAT_PAL)
CAT_SLEEP = Sprite([
    "..........",
    "..........",
    "..........",
    "...OoOoO..",
    "..OOOOOOO.",
    ".ooooOOOO.",
], _CAT_PAL)

# --- A slime that hops ------------------------------------------------------
_SLIME_PAL = palette(G=(60, 200, 90), g=(150, 250, 160), D=(30, 130, 60))
SLIME_REST = Sprite([
    ".......",
    "..ggG..",
    ".gGGGG.",
    "GGKGKGG",
    "DGGGGGD",
    ".DDDDD.",
], _SLIME_PAL)
SLIME_SQUASH = Sprite([
    ".......",
    ".......",
    ".ggGGG.",
    "GGKGKGG",
    "GGGGGGD",
    "DDDDDDD",
], _SLIME_PAL)
SLIME_JUMP = Sprite([
    "..ggG..",
    ".gGGGG.",
    ".GKGKG.",
    ".GGGGG.",
    "..DGD..",
    ".......",
], _SLIME_PAL)

# --- Fliers -----------------------------------------------------------------
BIRD_A = Sprite(["K...K", ".K.K.", "..K.."], palette())
BIRD_B = Sprite([".....", "KK.KK", "..K.."], palette())
_BAT = palette(V=(110, 70, 150))
BAT_A = Sprite(["V.....V", "VV.V.VV", "..VVV.."], _BAT)
BAT_B = Sprite([".......", "..VVV..", ".V.V.V."], _BAT)

# --- Scenery ----------------------------------------------------------------
_HOUSE_ROWS = [
    "..........cc..",
    "....RRRRRRcc..",
    "...RRRRRRRRR..",
    "..RRRRRRRRRRR.",
    ".RRRRRRRRRRRRR",
    "RrrrrrrrrrrrrR",
    ".WWWWWWWWWWWW.",
    ".WKKKWWWWDDDW.",
    ".WKwKWWWWDDDW.",
    ".WKKKWWWWDDDW.",
    ".WWWWWWWWDDdW.",
    ".WWWWWWWWDDDW.",
]


def house(window):
    """The cottage, with the window drawn in the given colour."""
    return Sprite(_HOUSE_ROWS, palette(
        R=(170, 60, 50), r=(110, 36, 34), c=(120, 110, 110), W=(210, 190, 150),
        D=(110, 66, 36), d=(240, 200, 60), w=window,
    ))


HOUSE_DOOR_X = 10        # door column within the house sprite
HOUSE_WINDOW = (3, 8)    # window pixel within the house sprite
HOUSE_CHIMNEY = (10, 0)

PINE = Sprite([
    "....T....",
    "...TTt...",
    "..TTTTt..",
    "...TTt...",
    "..TTTTt..",
    ".TTTTTTt.",
    "..TTTTt..",
    ".TTTTTTt.",
    "TTTTTTTTt",
    "....b....",
    "....b....",
], palette(T=(30, 120, 60), t=(20, 80, 44), b=(100, 60, 30)))

CLOUD_BIG = Sprite([
    "....WWW.....",
    "..WWWWWWW...",
    ".WWWWWWWWWW.",
    "WWWWWWWWWWWW",
    ".gggggggggg.",
], palette(W=(255, 255, 255), g=(200, 205, 220)))
CLOUD_SMALL = Sprite([
    "..WWW...",
    ".WWWWWW.",
    "WWWWWWWW",
    ".gggggg.",
], palette(W=(255, 255, 255), g=(200, 205, 220)))

SNOWMAN = Sprite([
    "..KKK..",
    "..KKK..",
    ".KKKKK.",
    ".WKWKW.",
    ".WWOWW.",
    "..WWW..",
    ".WWWWW.",
    "WWWKWWW",
    "WWWWWWW",
    ".WWWWW.",
], palette(W=(240, 245, 255), O=(250, 120, 30)))


@lru_cache(maxsize=None)
def tinted(sprite: Sprite, colour, amount):
    """The sprite blended towards a colour (amount 0..1), e.g. to grey clouds."""
    base = sprite.image
    overlay = Image.new("RGBA", base.size, (*colour, 255))
    mixed = Image.blend(base, overlay, amount)
    mixed.putalpha(base.getchannel("A"))
    return mixed
