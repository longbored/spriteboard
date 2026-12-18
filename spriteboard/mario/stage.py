"""A level, and its scenes. A Stage is one 64x32 scene, made once when the levels are loaded.
Places are given on the level's map (x, top: the scene's top left corner there; pipes, exits,
nets and grinder_line are the whole level's) and answered on the panel."""

import math
from dataclasses import dataclass, field

from ..panel import LEAST_W
from ..scene import ABOVE, GROUND_Y, WIDER, W
from ..sprites import Sprite
from .common import FEET, HERO_W, STAND_MAX, STAND_MIN, edge_gap


@dataclass
class Stage:
    level_name: str
    x: int
    top: int
    lo: int  # how far he walks, left and right, on the panel
    hi: int

    # --- its pictures ---
    image: Sprite
    sky: tuple
    backdrop: tuple | None = None  # (frames, fps): between the sky and the scene (SMW)
    # (frames, fps): the scene itself, where its tiles animate
    steps: tuple | None = None
    overlay: dict | None = None  # SMW's water in front of everything
    drift: tuple | None = None  # (band, px/s): in front (SMW's fish)

    # on a wider panel: where the floor ends, right of the scene's own 64 px (None: it doesn't)
    floor_end: int | None = None

    # --- what it's like ---
    indoor: bool = False
    night: bool = False
    dark: bool = False  # black behind it (what shows where a donut lift has gone)
    outlines: str | None = None  # "teal": its enemies' outlines, in SMB3's dark areas
    underwater: bool = False  # any water at the floor
    surface: int | None = None  # wading: the panel row the water starts at
    waterfall: bool = False
    floating: bool = False  # the water rises and falls (SMB3 3-8)
    tide: list | None = None  # ...between these, the map's y (else as floating.RISES has it)
    ice: bool | list | None = None  # True: all the floor; [(x0, x1), ...]: those stretches
    belt: int = 0  # a conveyor belt: -1 left, 1 right (SMB3 6-Fortress 3)
    donuts: list = field(default_factory=list)  # [(x0, x1, y of its top), ...]

    # --- on the level's map ---
    pipes: list = field(default_factory=list)  # [[x, width], ...]
    exits: list = field(
        default_factory=list
    )  # doors and pipes he can leave by: [[kind, x, width], ...]
    nets: list = field(
        default_factory=list
    )  # fences to climb: [[x0, x1, y of its bottom row], ...]
    grinder_line: list | None = None  # [x0, x1, y]

    # --- who comes in ---
    group: str | None = None
    enemies: dict = field(default_factory=dict)  # {kind: how often}, all told
    adds: dict = field(default_factory=dict)  # what the level and it add to the group's pool
    held: list = field(default_factory=list)

    @property
    def view_top(self):
        """`top` is picked for a 32 px panel; a taller one shows that many rows higher."""
        return self.top - ABOVE

    @property
    def key(self):
        return self.level_name, self.x, self.top

    # --- the water and the ice ---
    @property
    def wading(self):
        """The water only reaches part of him, or pours on him: it isn't a seabed."""
        return self.surface is not None or self.waterfall

    @property
    def seabed(self):
        return self.underwater and not self.wading

    @property
    def water_top(self):
        """How high the water stands over the ground, px: math.inf on a seabed or in a waterfall,
        None if dry."""
        if not self.underwater:
            return None
        return math.inf if self.surface is None else float(GROUND_Y - self.surface)

    def icy_at(self, x):
        if self.ice is None or self.ice is True:
            return bool(self.ice)
        return any(x0 <= x < x1 for x0, x1 in self.ice)

    # --- the floor, and what's on it ---
    @property
    def ground(self):
        """The stretch of the panel with floor underfoot, (x0, x1): where his walk stops short of a
        panel edge (0..48) the floor ends under his front foot, with a drop past it; else it goes
        on."""
        if self.floor_end is not None:
            end = self.floor_end
        else:
            end = self.hi + FEET[1] if self.hi < LEAST_W - HERO_W else math.inf
        return (self.lo + FEET[0] if self.lo > 0 else -math.inf, end)

    def exits_in_view(self):
        """[(kind, x, width)]"""
        seen = [(kind, x - self.x, w) for kind, x, w in self.exits if 0 <= x - self.x <= W - w]
        if not WIDER:
            return seen
        return [e for e in seen if self.lo - 8 <= e[1] + e[2] / 2 - 8 <= self.hi + 8]

    def from_left(self, hero_x):
        """Whether what comes on from the far side comes from the left (on a wider panel, from the
        side that has floor, if only one does)."""
        x0, x1 = self.ground
        if WIDER and (x0 > -math.inf) != (x1 < math.inf):
            return x1 < math.inf
        return hero_x + 8 > W / 2

    def pipes_in_view(self):
        return [(x - self.x, w) for x, w in self.pipes if 0 <= x - self.x + w / 2 <= W]

    def free_pipes(self, hero_x, near=None):
        """Pipes in view 4 px clear of him; near=(lo, hi): only those lo..hi px away."""
        out = []
        for x, w in self.pipes_in_view():
            gap = edge_gap(hero_x, x, w)
            if gap >= 4 and (near is None or near[0] <= gap <= near[1]):
                out.append((x, w))
        return out

    def spot_by_a_pipe(self, hero_x, gap):
        """Where he could stand, nearest him, `gap` px off a pipe in view; None if nowhere."""
        spots = [
            s
            for x, w in self.pipes_in_view()
            for s in (x - HERO_W - gap, x + w + gap)
            if STAND_MIN <= s <= STAND_MAX
        ]
        return min(spots, key=lambda s: abs(s - hero_x)) if spots else None

    def grinder_lift(self):
        """A Grinder's bottom on its line guide, px over the ground; None if the line isn't here."""
        if not self.grinder_line:
            return None
        x0, x1, y = self.grinder_line
        if (
            x1 < self.x + 8
            or x0 > self.x + W - 8
            or not self.view_top <= y < self.view_top + GROUND_Y
        ):
            return None
        return GROUND_Y - (y - self.view_top) - 16

    def net(self):
        """(left, right, lift): the fence a net Koopa can climb, lift how high its feet can come
        down to, px over the ground. Only one reaching a side, with some in view; one right
        across first."""
        found = []
        for x0, x1, y in self.nets:
            left, right = x0 - self.x, x1 - self.x
            if not self.view_top <= y < self.view_top + GROUND_Y or right < 4 or left > W - 5:
                continue
            if left <= 0 or right >= W - 1:
                found.append((left, right, GROUND_Y - 1 - (y - self.view_top)))
        found.sort(key=lambda n: not (n[0] <= 0 and n[1] >= W - 1))
        return found[0] if found else None


@dataclass
class Level:
    name: str
    game: str
    sheet: str  # its map (an ID of sheets.json)
    stages: list
    # its scenes may have their own of these
    group: str | None = None
    enemies: dict = field(default_factory=dict)
    adds: dict = field(default_factory=dict)
    held: list = field(default_factory=list)
    # groups of enemies that never meet, [[kind, ...], ...]: one is picked for a scene
    one_of: list = field(default_factory=list)
    indoor_colors: str = "underground"  # its enemies' colors indoors: these, or "castle"
