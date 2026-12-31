"""What every game's build shares: the windows scenes are picked by, a level's scenes (Piece),
and colors packed into one number."""

from dataclasses import dataclass

import numpy as np

from spriteboard.mario.levels import LevelCatalog
from spriteboard.mario.scene_sets import foot_top
from spriteboard.panel import MOST_H
from spriteboard.sheets import sheet_path

LEVELS = LevelCatalog()


def save(img, sheet, **kw):
    path = sheet_path(sheet)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, **kw)


@dataclass(frozen=True)
class Pick:
    """The size a set of scenes is picked at. It's built 64 rows tall in all: those over a
    shorter pick are for a taller panel."""

    w: int = 64
    h: int = 32

    @classmethod
    def of(cls, level):
        w, h = level.get("_pick") or (64, 32)
        return cls(int(w), int(h))

    @property
    def above(self):
        return max(MOST_H - self.h, 0)

    @property
    def cell(self):
        """A scene with the rows over it: (w, h)."""
        return self.w, self.above + self.h

    def rows_above(self, top, band=0):
        """Rows over a scene's "top", at most `above`: down to the top of its map or of its `band`."""
        return min(self.above, top - band)


@dataclass(frozen=True)
class Piece:
    """A scene as mario.json has it: [x, lo, hi, top, {its own settings}] of a level."""

    level: dict
    pick: Pick
    x: int
    top: int
    says: dict  # its own settings

    @property
    def facts(self):
        """Its own settings, else its area's (the one at its foot, as the board has it), else its
        level's."""
        return LEVELS.facts(self.level, self.x, foot_top(self.top, self.pick.h), self.says)

    @property
    def erased(self):
        """The level's "erase" boxes, from the scene's top left corner."""
        x, top, w, h = self.x, self.top, self.pick.w, self.pick.h
        return [
            [x0 - x, y0 - top, x1 - x, y1 - top]
            for x0, y0, x1, y1 in self.level.get("erase", [])
            if x0 < x + w and x1 >= x and y0 < top + h and y1 >= top
        ]


def pieces_of(level):
    pick = Pick.of(level)
    return [
        Piece(level, pick, x, row[0] if row else level["top"], row[1] if len(row) > 1 else {})
        for x, _lo, _hi, *row in level["pieces"]
    ]


def rgb(img):
    return np.asarray(img.convert("RGB"), dtype=np.int64)


def codes(a):
    return (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]


def pack(c):
    return (c[0] << 16) | (c[1] << 8) | c[2]


def unpack(v):
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255]


def distance(a, b):
    return sum(abs(x - y) for x, y in zip(unpack(a), unpack(b), strict=False))


def color_key(v):
    """A packed color as scenes.json has it: "r,g,b"."""
    return "{},{},{}".format(*unpack(v))
