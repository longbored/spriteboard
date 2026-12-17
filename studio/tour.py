"""The Live tab's tour: every scene of the games in the mix in turn ("scenes"), or every enemy in
the first scene whose mix has it ("enemies"), each audited the way tools/check_scenes.py does.

It goes on the steps the board makes, so it runs at the page's pace and waits when the page does.
Its scene changes don't bump the board's gen: the page keeps its picture.
"""

import logging
import random
from dataclasses import asdict, dataclass, field

from spriteboard.catalog import GAMES
from spriteboard.mario.common import _visible
from spriteboard.mario.touch import touching

MODES = ("scenes", "enemies")
SPAWN_AT = 2.0  # in a scene: the enemy it sends comes this many seconds in
SETTLE = 3.0  # an enemy's: longest to wait for him to stand still first
COME = 20.0  # longest to wait for an enemy to come in
RUN = 40.0  # longest an enemy stays on before it's a timeout
AFTER = 1.0  # the panel clear this long before the next item
STUCK = 90  # frames of him in hunt, kick or shift at one spot
NOTES_KEPT, NOTES_SHOWN = 50, 6
COMPLETE = ("gone", "timeout", "dwell", "no entry")  # item endings that ran their course
log = logging.getLogger("studio")


def in_view(e):
    """Whether an enemy shows on the panel, as tools/check_scenes.py counts it."""
    if e.state == "path":
        return _visible(e.x, e.lift, e.frame.h, e.frame.w)
    return bool(e.in_view)


@dataclass
class Item:
    """One of the things a tour goes through."""

    label: str
    scene: int | None  # in the board's scene_list; None: an enemy in no scene's mix
    scene_label: str | None
    kind: str | None = None  # the enemy, on a tour of the enemies


@dataclass
class Result:
    """How an item went, as the page lists it."""

    n: int
    item: str
    scene: str | None
    kind: str | None
    came_in: bool | None = None
    seen: bool = False
    touched: int = 0  # frames
    stuck: str | None = None  # at what, and where
    lasted: float = 0.0
    stomped: bool = False
    ended: str | None = None
    error: str | None = None
    flags: list = field(default_factory=list)
    flagged: bool = False


@dataclass
class Visit:
    """The item it's on, as it goes."""

    item: Item
    result: Result
    phase: str  # "dwell" (a scene's), or its enemy's: "settle", "come", "run"
    t: float = 0.0
    sent: str | None = None  # the enemy it sent,
    t_sent: float = 0.0  # when,
    enemy: object = None  # and what came in
    spot: tuple | None = None  # his state and place,
    still: int = 0  # and for how many frames
    clear: float = 0.0  # how long the panel's been clear since
    near: bool = False  # the minute change was too near for it to come


class Tour:
    """board: studio.server's Board, whose scene it steers. how: the page's request ({"mode",
    "dwell": s in each scene, "with_enemy", "audit", "notes"}). Raises ValueError if it can't be."""

    def __init__(self, board, how):
        self.board = board
        self.mode = how.get("mode", "scenes")
        if self.mode not in MODES:
            raise ValueError(f"a tour goes through scenes or enemies, not {self.mode!r}")
        self.items = self._scenes() if self.mode == "scenes" else self._enemies()
        if not self.items:
            raise ValueError(f"no {self.mode} of the games in the mix")
        self.dwell = max(1.0, min(float(how.get("dwell", 10)), 600.0))
        self.with_enemy = self.mode == "scenes" and bool(how.get("with_enemy"))
        self.audit, self.notes = bool(how.get("audit")), bool(how.get("notes"))
        self.i, self.label = 0, ""
        self.visit, self.auto_before = None, None
        self.results = []
        self.running = self.done = self.stopped = False

    # --- what it goes through -------------------------------------------------------------

    def _in_mix(self):
        """[(its place in scene_list, its level's name, its stage), ...] of the games in the mix."""
        levels = self.board.scene.levels
        return [
            (k, levels[li].name or "?", levels[li].stages[pi])
            for k, (li, pi, *_) in enumerate(self.board.scene_list)
            if levels[li].game in self.board.games
        ]

    def _scene_label(self, k):
        return self.board.scene_list[k][2]

    def _scenes(self):
        return [
            Item(f"{name}, x {stage.x}", k, self._scene_label(k))
            for k, name, stage in self._in_mix()
        ]

    def _enemies(self):
        scenes = self._in_mix()
        items = []
        for kind in self.board.scene.theme.enemy_kinds:
            game = kind.split("_")[0].upper()
            if game not in self.board.games or kind in ("oneup", "star"):
                continue
            k, name = next(
                ((k, name) for k, name, stage in scenes if kind in stage.enemies), (None, None)
            )
            if k is None:
                item = Item(f"{kind} in no scene's mix", None, None, kind)
            else:
                item = Item(f"{kind} in {name}", k, self._scene_label(k), kind)
            items.append((GAMES.index(game), kind, item))
        return [item for *_, item in sorted(items, key=lambda it: it[:2])]

    # --- from one item to the next ----------------------------------------------------------

    def start(self):
        # (no enemies of the board's own, nor walking on: the tour's own)
        self.auto_before, self.board.scene.auto = self.board.scene.auto, False
        self.running = True
        self._begin(0)

    def stop(self):
        self.stopped = True
        self._record("stopped")
        self._finish()

    def skip(self, by):
        """On to the item by places from this one."""
        self._advance("skipped", by)

    def broke(self, error):
        """A step of this item's raised an error: noted, and on to the next."""
        log.exception("tour: %s", self.label)
        if self.visit is not None:
            self.visit.result.error = repr(error)
        self._advance("error")

    def _begin(self, i):
        """Start item i: its scene shown (an enemy item's enemy comes next, in the steps).
        An item that can't be shown is recorded and passed over; past the last, it's done."""
        for n in range(i, len(self.items)):
            item = self.items[n]
            self.i, self.label = n, item.label
            self.visit = Visit(
                item,
                Result(n + 1, item.label, item.scene_label, item.kind),
                phase="dwell" if self.mode == "scenes" else "settle",
            )
            if item.scene is None:
                self._record("skipped")
                continue
            try:
                self.board.scene.goto(*self.board.scene_list[item.scene][:2])
            except Exception as ex:
                log.exception("tour: %s", item.label)
                self.visit.result.error = repr(ex)
                self._record("error")
                continue
            return
        self._finish()

    def _advance(self, ended, by=1):
        """This item ends (how: ended); the one by places on from it."""
        self._record(ended)
        self._begin(max(self.i + by, 0))

    def _finish(self):
        scene = self.board.scene
        scene.auto = self.auto_before
        if self.notes:
            scene.hero.notes = None
        self.running, self.done = False, True
        if not self.stopped:
            self.i = len(self.items)  # (a stopped tour keeps the item it was on)

    def _record(self, ended):
        """This item's result, with its audit (in place of any it had from before)."""
        visit, self.visit = self.visit, None
        if visit is None:
            return
        result = visit.result
        result.ended = ended
        result.lasted = round(visit.t - visit.t_sent, 1)
        result.stomped = bool(visit.enemy is not None and visit.enemy.hit)
        result.flags = self._flags(visit)
        result.flagged = bool(result.flags)
        others = [r for r in self.results if r.n != result.n]
        self.results = sorted([*others, result], key=lambda r: r.n)

    def _flags(self, visit):
        """What's wrong with how it went; but for an error, only of an item that ran its course."""
        result, flags = visit.result, []
        if result.error:
            flags.append("error: " + result.error)
        if not self.audit or result.ended not in COMPLETE:
            return flags
        if visit.sent is not None:
            if visit.enemy is None:
                flags.append("did not come in")
            elif not result.came_in:
                flags.append(f"came in as {visit.enemy.kind}")
            elif not result.seen:
                flags.append("never really on screen")
        if result.touched > 2:
            flags.append(f"touched him {result.touched} frames")
        if result.stuck:
            flags.append(f"stuck: {result.stuck}")
        if result.ended == "timeout":
            flags.append(f"still going after {RUN:.0f} s")
        if visit.near:
            flags.append("the minute change is too near for its run (the clock's, not the scene's)")
        return flags

    # --- a step ------------------------------------------------------------------------------

    def step(self, dt):
        """After each step the board makes: what he and any enemy did, for the audit, and whether
        the item is over."""
        visit, scene = self.visit, self.board.scene
        visit.t += dt
        if self.notes:
            if scene.hero.notes is None:
                scene.hero.notes = []  # (a new hero: his notes start again)
            del scene.hero.notes[:-NOTES_KEPT]
        if visit.sent is not None and visit.enemy is None and scene.enemy is not None:
            visit.enemy = scene.enemy
            visit.result.came_in = scene.enemy.kind == visit.sent
        if self.audit:
            self._audit(visit, scene)
        if self.mode == "scenes":
            self._scene_step(visit, dt)
        else:
            self._enemy_step(visit, dt)

    def _audit(self, visit, scene):
        result, hero = visit.result, scene.hero
        if visit.enemy is not None and not result.seen:
            result.seen = in_view(visit.enemy)
        if touching(scene):
            result.touched += 1
        was, visit.spot = visit.spot, (hero.state, round(hero.x))
        busy = hero.state in ("hunt", "kick", "shift")
        visit.still = visit.still + 1 if busy and visit.spot == was else 0
        if visit.still > STUCK and not result.stuck:
            result.stuck = f"{hero.state} at x {round(hero.x)}"

    def _scene_step(self, visit, dt):
        mix = self.board.scene.director.weights
        if self.with_enemy and visit.sent is None and visit.t >= SPAWN_AT and mix:
            self._send(random.choices(list(mix), list(mix.values()))[0])
        if visit.t < self.dwell:
            return
        if visit.sent is None:
            self._advance("dwell")
        else:  # (its enemy's arrival and run are watched through, past the dwell)
            self._enemy_step(visit, dt)

    def _enemy_step(self, visit, dt):
        scene = self.board.scene
        waiting = scene.enemy is not None or scene.director.pending is not None
        since = visit.t - visit.t_sent
        if visit.phase == "settle":
            if scene.hero.state == "idle" or visit.t >= SETTLE:
                self._send(visit.item.kind)
            return
        if visit.phase == "come":
            if visit.enemy is None:
                if not waiting or since >= COME:
                    # (an enemy the minute change is too near for its run is dropped: no entry)
                    visit.near = visit.sent in scene.theme.enemy_kinds and scene.director.too_long(
                        visit.sent
                    )
                    self._advance("no entry")
                return
            visit.phase = "run"
        if since >= RUN:
            self._advance("timeout")
        elif waiting or scene.walking_off:
            visit.clear = 0.0
        else:
            visit.clear += dt  # (the panel clear for a second more, then on)
            if visit.clear >= AFTER:
                self._advance("gone")

    def _send(self, kind):
        """Send this enemy in, as the Send button does (it comes once he's standing still, if it
        must)."""
        visit, scene = self.visit, self.board.scene
        visit.sent, visit.t_sent, visit.phase = kind, visit.t, "come"
        visit.result.kind = kind
        scene.director.pending = None
        if scene.enemy is None:
            scene.director.send(kind)

    # --- what the page shows ------------------------------------------------------------------

    def progress(self):
        """How far it's got, small enough for every frame's readout."""
        return {
            "mode": self.mode,
            "i": min(self.i + 1, len(self.items)),
            "n": len(self.items),
            "label": self.label,
            "flagged_so_far": sum(r.flagged for r in self.results),
            "done": self.done,
            "stopped": self.stopped,
            "notes": self.notes,
        }

    def state(self):
        """How far it's got, and every result so far."""
        return {**self.progress(), "results": [asdict(r) for r in self.results]}

    def notes_shown(self):
        """The last few things he decided (Hero.notes), if it's to show them."""
        notes = self.board.scene.hero.notes
        return [n["text"] for n in notes[-NOTES_SHOWN:]] if self.notes and notes else []
