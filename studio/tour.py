"""The Live tab's tour: every scene of the games in the mix in turn ("scenes"), or every enemy in
the first scene whose mix has it ("enemies"), each audited the way tools/check_scenes.py does.

With "every way", each enemy comes in again for each way he can meet it: every option of each
roll (spriteboard.mario.dice) made on its runs, the rolls each new way leads to as well, and once
with the star.

It goes on the steps the board makes, so it runs at the page's pace and waits when the page does.
Its scene changes don't bump the board's gen: the page keeps its picture.
"""

import logging
import random
from dataclasses import asdict, dataclass, field, replace

from spriteboard.catalog import GAMES
from spriteboard.mario import dice
from spriteboard.mario.common import in_view_at
from spriteboard.mario.touch import touching

MODES = ("scenes", "enemies")
SPAWN_AT = 2.0
SETTLE = 3.0  # an enemy's: longest to wait for him to stand still first
COME = 20.0
RUN = 40.0  # longest an enemy stays on before it's a timeout
AFTER = 1.0
STUCK = 90  # frames of him in hunt, kick or shift at one spot
NOTES_KEPT, NOTES_SHOWN = 50, 6
MOST_WAYS = 16  # runs of one enemy at most, its first included
TRIES = 3  # runs of a way at most, till it comes about (the dice and his place must allow it)
COMPLETE = ("gone", "timeout", "dwell", "no entry")  # item endings that ran their course
log = logging.getLogger("studio")


def in_view(e):
    if e.state == "path":
        return in_view_at(e.x, e.lift, e.frame.h, e.frame.w)
    return bool(e.in_view)


def say(roll, option):
    """A roll's option in words: "carries it: no", "plan: over"."""
    return f"{roll}: {'yes' if option is True else 'no' if option is False else option}"


def way_of(item):
    """The way an item's run is set to go, in words ("" if left to the dice)."""
    ways = [say(roll, option) for roll, option in item.force.items()]
    return ", ".join(
        [f"as {item.hero}'s hero"] * bool(item.hero) + ["with the star"] * item.star + ways
    )


@dataclass
class Item:
    label: str
    scene: int | None  # in the board's scene_list; None: an enemy in no scene's mix
    scene_label: str | None
    kind: str | None = None
    force: dict = field(default_factory=dict)  # {roll: option}, as dice.forced
    star: bool = False  # he has the star as it comes in
    tries: int = 0  # runs so far that didn't come to its way
    hero: str | None = None  # with chaos on, the game of the hero whose run its way came up in


@dataclass
class Result:
    n: int
    item: str
    scene: str | None
    kind: str | None
    way: str = ""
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
    item: Item
    result: Result
    phase: str  # "dwell" (a scene's), or its enemy's: "settle", "come", "run"
    t: float = 0.0
    sent: str | None = None
    t_sent: float = 0.0
    enemy: object = None
    spot: tuple | None = None  # his state and place
    still: int = 0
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
        self.ways = self.mode == "enemies" and bool(how.get("ways"))
        self.tried = {}  # {kind: {(roll, option), ...}}: its ways that have come up or are coming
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
                ((k, name) for k, name, stage in self._hosts(scenes, kind, game)), (None, None)
            )
            if k is None:
                item = Item(f"{kind} in no scene's mix", None, None, kind)
            else:
                item = Item(f"{kind} in {name}", k, self._scene_label(k), kind)
            items.append((GAMES.index(game), kind, item))
        return [item for *_, item in sorted(items, key=lambda it: it[:2])]

    def _hosts(self, scenes, kind, game):
        """The scenes it comes to; with chaos on, other games' (in any order) if any."""
        if not self.board.scene.chaos:
            return [sc for sc in scenes if kind in sc[2].enemies]
        here = [sc for sc in scenes if kind in sc[2].chaos_enemies]
        levels = self.board.scene.levels
        theirs = [sc for sc in here if levels[self.board.scene_list[sc[0]][0]].game != game]
        return random.sample(theirs, len(theirs)) or here

    # --- from one item to the next ----------------------------------------------------------

    def start(self):
        # no enemies of the board's own, nor walking on: the tour's own
        self.auto_before, self.board.scene.auto = self.board.scene.auto, False
        self.running = True
        self._begin(0)

    def stop(self):
        self.stopped = True
        self._record("stopped")
        self._finish()

    def skip(self, by):
        self._advance("skipped", by)

    def broke(self, error):
        log.exception("tour: %s", self.label)
        if self.visit is not None:
            self.visit.result.error = repr(error)
        self._advance("error")

    def _begin(self, i):
        """Start item i: its scene shown (an enemy item's enemy comes next, in the steps). An item
        that can't be shown is recorded and passed over; past the last, it's done."""
        for n in range(i, len(self.items)):
            item = self.items[n]
            self.i, self.label = n, item.label
            self.visit = Visit(
                item,
                Result(n + 1, item.label, item.scene_label, item.kind, way_of(item)),
                phase="dwell" if self.mode == "scenes" else "settle",
            )
            if item.scene is None:
                self._record("skipped")
                continue
            dice.clear(item.force)
            self.board.scene.hero_pin = item.hero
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
        visit = self.visit
        if ended in COMPLETE and visit is not None and self._missed(visit.item):
            visit.item.tries += 1
            if visit.item.tries < TRIES:
                self._begin(self.i)  # again, from the start
                return
        self._record(ended)
        if self.ways and visit is not None and visit.sent is not None:
            self._more_ways(visit.item)
        self._begin(max(self.i + by, 0))

    def _more_ways(self, item):
        """After a run of an enemy: a run each for the ways it could have gone and didn't, of the
        rolls made (one way set at a time, on top of those this run had set), and with the star."""
        kind = item.kind
        tried = self.tried.setdefault(kind, set())
        tried.update(dice.came.items())
        tried.update(item.force.items())
        new = []
        scene = self.board.scene
        hero = scene.hero.game if scene.chaos else None  # (another's may never come to its ways)
        if ("star", True) not in tried:
            tried.add(("star", True))
            new.append(replace(item, force={}, star=True, hero=hero))
        for roll, options in dice.asked.items():
            for option in options:
                if (roll, option) not in tried:
                    tried.add((roll, option))
                    new.append(
                        replace(item, force={**item.force, roll: option}, star=False, hero=hero)
                    )
        runs = [n for n, it in enumerate(self.items) if it.kind == kind]
        new = new[: max(MOST_WAYS - len(runs), 0)]
        at = runs[-1] + 1
        base = item.label.split(" · ")[0]
        self.items[at:at] = [replace(it, label=f"{base} · {way_of(it)}") for it in new]
        for r in self.results:  # results are numbered by item
            if r.n > at:
                r.n += len(new)

    @staticmethod
    def _missed(item):
        """The ways set for this run that didn't come about."""
        return [(roll, opt) for roll, opt in item.force.items() if dice.came.get(roll) != opt]

    def _finish(self):
        dice.clear()
        scene = self.board.scene
        scene.auto = self.auto_before
        scene.hero_pin = None
        if self.notes:
            scene.hero.notes = None
        self.running, self.done = False, True
        if not self.stopped:
            self.i = len(self.items)

    def _record(self, ended):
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
        for roll, option in self._missed(visit.item):
            flags.append(f"never came to {say(roll, option)} in {TRIES} runs")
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
                scene.hero.notes = []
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
        busy = hero.state in ("hunt", "kick", "carry", "shift")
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
        else:  # its enemy's arrival and run are watched through, past the dwell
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
                    # an enemy the minute change is too near for its run is dropped: no entry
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
            visit.clear += dt
            if visit.clear >= AFTER:
                self._advance("gone")

    def _send(self, kind):
        visit, scene = self.visit, self.board.scene
        visit.sent, visit.t_sent, visit.phase = kind, visit.t, "come"
        visit.result.kind = kind
        scene.director.pending = None
        if self.ways:  # (none left over from the run before)
            scene.hero.star = scene.tune.STAR_TIME if visit.item.star else 0.0
        if scene.enemy is None:
            scene.director.send(kind)

    # --- what the page shows ------------------------------------------------------------------

    def progress(self):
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
        return {**self.progress(), "results": [asdict(r) for r in self.results]}

    def notes_shown(self):
        notes = self.board.scene.hero.notes
        return [n["text"] for n in notes[-NOTES_SHOWN:]] if self.notes and notes else []
