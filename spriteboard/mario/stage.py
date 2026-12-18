"""A level, and its scenes. A Stage is one 64x32 scene: its pictures, what's underfoot and round him there, and who
comes in. Nothing here changes as the board runs (the water's rise and fall, where the hero
is: that's MarioScene's), so each is made once, when the levels are loaded.

Places are given on the level's map (x, top: the scene's top left corner there; pipes,
exits, nets and grinder_line are the whole level's) and answered on the panel.
"""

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
    sky: tuple  # the color behind it all
    backdrop: tuple | None = None  # (frames, fps): a layer between the sky and the scene (SMW)
    # (frames, fps): the scene itself, where its tiles animate (SMW ?-blocks, coins...)
    steps: tuple | None = None
    overlay: dict | None = None  # SMW's water in front of everything (scenes.json "water")
    drift: tuple | None = None  # (band, px/s): a layer drifting across in front (SMW's fish)

    # on a wider panel: where the floor he's on ends, right of the scene's own 64 px (None: it doesn't)
    floor_end: int | None = None

    # --- what it's like ---
    indoor: bool = False
    night: bool = False  # a black sky drawn into it
    dark: bool = False  # black behind it (what shows where a donut lift has gone)
    outlines: str | None = None  # "teal": its enemies' outlines, in SMB3's dark areas
    underwater: bool = False  # any water at the floor: under it, wading or in a waterfall
    surface: int | None = None  # wading: the panel row the water starts at
    waterfall: bool = False
    floating: bool = False  # the water rises and falls (SMB3 3-8)
    tide: list | None = None  # ...between these, the map's y (else as floating.RISES has it)
    ice: bool | list | None = None  # True: all the floor; [(x0, x1), ...]: those stretches
    belt: int = 0  # a conveyor belt: -1 left, 1 right (SMB3 6-Fortress 3)
    donuts: list = field(default_factory=list)  # donut lifts: [(x0, x1, y of its top), ...]

    # --- on the level's map ---
    pipes: list = field(default_factory=list)  # [[x, width], ...] (Wendy's castle)
    exits: list = field(
        default_factory=list
    )  # doors and pipes he can leave by: [[kind, x, width], ...]
    nets: list = field(
        default_factory=list
    )  # fences to climb: [[x0, x1, y of its bottom row], ...]
    grinder_line: list | None = None  # a Grinder's line guide: [x0, x1, y]

    # --- who comes in ---
    group: str | None = None  # of look-alike levels (levels.py)
    enemies: dict = field(default_factory=dict)  # {kind: how often}, all told
    adds: dict = field(default_factory=dict)  # ...what the level and it add to the group's pool
    held: list = field(default_factory=list)  # ...and what they hold back

    @property
    def view_top(self):
        """The map row at the panel's top: `top`, which is picked for a 32 px tall panel, or as
        many rows over it as this one's taller."""
        return self.top - ABOVE

    @property
    def key(self):
        """What it's known by from one run to the next."""
        return self.level_name, self.x, self.top

    # --- the water and the ice ---

    @property
    def wading(self):
        """The water only reaches part of him, or pours on him: it isn't a seabed."""
        return self.surface is not None or self.waterfall

    @property
    def seabed(self):
        """Under water from top to bottom."""
        return self.underwater and not self.wading

    @property
    def water_top(self):
        """How high the water stands over the ground, px: math.inf on a seabed (and in a
        waterfall), None if it's dry. (Where it rises and falls, MarioScene has it.)"""
        if not self.underwater:
            return None
        return math.inf if self.surface is None else float(GROUND_Y - self.surface)

    def icy_at(self, x):
        """Whether the floor is ice at x."""
        if self.ice is None or self.ice is True:
            return bool(self.ice)
        return any(x0 <= x < x1 for x0, x1 in self.ice)

    # --- the floor, and what's on it ---

    @property
    def ground(self):
        """The stretch of the panel with floor underfoot, (x0, x1): where his walk stops
        short of an edge of the panel (0..48), the floor ends under his front foot there,
        with a drop past it; else it goes on past that edge. (On a wider panel he may stop short
        of something standing on the floor, which goes on under it: floor_end.)"""
        if self.floor_end is not None:
            end = self.floor_end
        else:
            end = self.hi + FEET[1] if self.hi < LEAST_W - HERO_W else math.inf
        return (self.lo + FEET[0] if self.lo > 0 else -math.inf, end)

    def exits_in_view(self):
        """The doors and pipes he can leave by that are all in this scene: [(kind, x, width), ...]."""
        seen = [(kind, x - self.x, w) for kind, x, w in self.exits if 0 <= x - self.x <= W - w]
        if not WIDER:
            return seen
        # (and that he can walk to: not past a drop, or something in the way)
        return [e for e in seen if self.lo - 8 <= e[1] + e[2] / 2 - 8 <= self.hi + 8]

    def from_left(self, hero_x):
        """Whether what comes on from the side further from him comes from the left; on a wider panel,
        with a drop at one side only, from the other, which has floor."""
        x0, x1 = self.ground
        if WIDER and (x0 > -math.inf) != (x1 < math.inf):
            return x1 < math.inf
        return hero_x + 8 > W / 2

    def pipes_in_view(self):
        """The pipes at least half in this scene: [(x, width), ...]."""
        return [(x - self.x, w) for x, w in self.pipes if 0 <= x - self.x + w / 2 <= W]

    def free_pipes(self, hero_x, near=None):
        """The pipes in view he isn't on at all (4 px clear of him); with near=(lo, hi), only
        those lo..hi px from him."""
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
        """Where a Grinder's bottom is, px over the ground, riding the line guide; None if
        the line isn't in this scene."""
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
        """The fence a net Koopa can climb here: (left, right, lift) on the panel, lift how
        high its feet can come down to, px over the ground. Only a fence reaching a side (for
        one to climb in from) with some of it in view; one right across first. None if there
        isn't one."""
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
    # (its scenes may have their own of these)
    group: str | None = None
    enemies: dict = field(default_factory=dict)
    adds: dict = field(default_factory=dict)
    held: list = field(default_factory=list)
    # groups of enemies that never meet, [[kind, ...], ...]: one is picked for a scene (Wendy or Lemmy)
    one_of: list = field(default_factory=list)
    indoor_colors: str = "underground"  # its enemies' colors indoors: these, or "castle"
