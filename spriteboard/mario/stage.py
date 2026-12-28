"""A level, and its scenes. A Stage is one 64x32 scene, made once when the levels are loaded.
Places are given on the level's map (x, top: the scene's top left corner there; pipes, exits,
nets and lines are the whole level's) and answered on the panel."""

import math
from dataclasses import dataclass, field

from ..panel import LEAST_H
from ..scene import ABOVE, GROUND_Y, W
from ..sprites import Sprite
from .common import HERO_W, STAND_MAX, STAND_MIN, edge_gap
from .scene_sets import stretches_of
from .tracks import is_track, rides

PIPE_W = 32  # every pipe he can go down, in all three games
# how wide each is. A ghost_door is a ghost house's front doors, which open for him; a boss_pipe is
# one a boss comes up out of, not one he leaves by
EXITS = {"door": 16, "boss_door": 32, "ghost_door": 32, "pipe": PIPE_W, "boss_pipe": PIPE_W}
FENCE_LOW = 8  # px a net's bottom may be over the floor, for him to get on it standing
FLOOR_NEAR = 4  # px a door's foot or a pipe's mouth may be off a scene's floor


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
    drift: tuple | None = None  # (band, px/s): in front (SMW's fish and mist)
    drift_adds: bool = False  # its colors are added to what's under it (the mist)
    drift_start: int | None = None  # px right of where its picture has it, as the scene comes on
    in_front: list = field(default_factory=list)  # [(x0, y0, x1, y1), ...]: drawn over everyone
    see_through: bool = False  # its enemies are (SMW's ghosts, in some rooms)

    pick_h: int = LEAST_H  # the height this scene was picked at
    walk: tuple = ()  # 16 px tiles he may stand on; a gap is a drop he can jump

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
    pipes: list = field(default_factory=list)  # a boss's: [[x, y of its mouth], ...]
    exits: list = field(
        default_factory=list
    )  # doors and pipes he can leave by: [[kind (EXITS), x, y of the floor he leaves from], ...]
    ghost_doors: list = field(default_factory=list)  # drawn over it: [[x, y of the foot], ...]
    nets: list = field(
        default_factory=list
    )  # fences to climb: [[x0, x1, y of its bottom row, how tall], ...]
    # swivel doors in them, the part that turns: [(x, y of its top, its steps), ...]
    net_doors: list = field(default_factory=list)
    # guides to ride: [[x0, x1, y], ...], or of any shape (tracks.py)
    lines: list = field(default_factory=list)
    _rides: dict = field(default_factory=dict, repr=False, compare=False)  # rides(), once found

    # --- who comes in ---
    group: str | None = None
    enemies: dict = field(default_factory=dict)  # {kind: how often}, all told
    chaos_enemies: dict = field(default_factory=dict)  # with chaos on: from every game alike
    adds: dict = field(default_factory=dict)  # what the level and it add to the group's pool
    held: list = field(default_factory=list)

    @property
    def view_top(self):
        """`top` is 32 px up from its foot (scene_sets.foot_top); a taller panel shows that many
        rows higher."""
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
        panel edge, the floor ends with his last tile, a drop past it; else it goes on."""
        end = self.hi + HERO_W if self.hi < W - HERO_W else math.inf
        return (self.lo if self.lo > 0 else -math.inf, end)

    def stretches(self):
        """[(lo, hi), ...]: each run of walk tiles, as left-edge bounds."""
        if self.walk:
            return stretches_of(list(self.walk))
        return [(self.lo, self.hi)]

    def floors(self):
        """[(x0, x1), ...]: each run of floor, from side to side (infinite off the panel)."""
        return [
            (lo if lo > 0 else -math.inf, hi + HERO_W if hi < W - HERO_W else math.inf)
            for lo, hi in self.stretches()
        ]

    def floor_under(self, x):
        """The floor interval under x, or a drop at x if that's a gap."""
        return next(((x0, x1) for x0, x1 in self.floors() if x0 <= x <= x1), (x, x))

    def _on_floor(self, y):
        """Whether a map's row is this scene's floor, near enough."""
        return abs(y - (self.view_top + GROUND_Y)) <= FLOOR_NEAR

    def exits_in_view(self):
        """[("door", "ghost_door" or "pipe", x, width)]: those at his floor, in reach"""
        return [
            ("door" if kind == "boss_door" else kind, x - self.x, EXITS[kind])
            for kind, x, y in self.exits
            if 0 <= x - self.x <= W - EXITS[kind]
            and self._on_floor(y)
            # where he'd stand is on his walk, or a step off it
            and self.lo - 8 <= x - self.x + EXITS[kind] / 2 - 8 <= self.hi + 8
        ]

    def from_left(self, hero_x):
        """Whether what comes on from the far side comes from the left: from the side that has
        floor, if only one does; else from the side further from him."""
        x0, x1 = self.ground
        if (x0 > -math.inf) != (x1 < math.inf):
            return x1 < math.inf
        return hero_x + 8 > W / 2

    def pipes_in_view(self):
        """[(x, width)]: those whose mouths are at his floor"""
        return [
            (x - self.x, PIPE_W)
            for x, y in self.pipes
            if 0 <= x - self.x + PIPE_W / 2 <= W and self._on_floor(y)
        ]

    def free_pipes(self, hero_x, near=None):
        """Pipes in view 4 px clear of him; near=(lo, hi): only those lo..hi px away."""
        out = []
        for x, w in self.pipes_in_view():
            gap = edge_gap(hero_x, x, w)
            if gap >= 4 and (near is None or near[0] <= gap <= near[1]):
                out.append((x, w))
        return out

    def spot_by_a_pipe(self, hero_x, gap, stand=None):
        """Where he could stand, nearest him, `gap` px off a pipe in view; None if nowhere.
        stand: (lo, hi) he can stand on, else the panel's STAND_MIN..STAND_MAX."""
        lo, hi = stand or (STAND_MIN, STAND_MAX)
        spots = [
            s
            for x, w in self.pipes_in_view()
            for s in (x - HERO_W - gap, x + w + gap)
            if lo <= s <= hi
        ]
        return min(spots, key=lambda s: abs(s - hero_x)) if spots else None

    def grinder_lift(self):
        """A Grinder's bottom on a line guide, px over the ground: the lowest going right across,
        clear of the floor; None if there's none."""
        lifts = [
            GROUND_Y - (y - self.view_top) - 16
            for x0, x1, y in (line for line in self.lines if not is_track(line))
            if x0 <= self.x and x1 >= self.x + W - 1 and y >= self.view_top
        ]
        return min((lift for lift in lifts if lift >= 0), default=None)

    def rides(self, r):
        """The rides across the scene that its tracks give something r px either side of them,
        each way along (tracks.rides)."""
        if r not in self._rides:
            ways = [ride for line in self.lines if is_track(line) for ride in rides(line, self, r)]
            self._rides[r] = [*ways, *(way[::-1] for way in ways)]
        return self._rides[r]

    @property
    def climb(self):
        """(left, right, bottom, top) of the net he climbs, where it fills the window the scene's
        picked by: on the panel across, and px over the ground line. None if there's floor."""
        for x0, x1, y, tall in self.nets:
            across = x0 <= self.x and x1 >= self.x + W - 1
            foot = self.top + LEAST_H
            if across and y - tall <= foot - self.pick_h and y >= foot - 1:
                low = GROUND_Y - 1 - (y - self.view_top)
                return x0 - self.x, x1 - self.x, low, low + tall
        return None

    @property
    def fence(self):
        """(left, right, lift, top) of a net behind the floor that he can climb, as net() has it:
        right across, and down to where he stands. None if there's none."""
        net = None if self.climb else self.net()
        if net and net[0] <= 0 and net[1] >= W - 1 and net[2] <= FENCE_LOW:
            return net
        return None

    def net(self):
        """(left, right, lift, top): the fence a net Koopa can climb, lift how high its feet can
        come down to and top its top edge, px over the ground. Only one reaching a side, with
        some in view; one right across first."""
        found = []
        for x0, x1, y, tall in self.nets:
            left, right = x0 - self.x, x1 - self.x
            if not self.view_top <= y < self.view_top + GROUND_Y or right < 4 or left > W - 5:
                continue
            if left <= 0 or right >= W - 1:
                lift = GROUND_Y - 1 - (y - self.view_top)
                found.append((left, right, lift, lift + tall))
        found.sort(key=lambda n: (not (n[0] <= 0 and n[1] >= W - 1), -n[3]))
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
