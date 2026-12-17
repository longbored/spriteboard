"""Dodging what's thrown at the hero (a Hammer Bro's hammers, a Boomerang Bro's
boomerangs, a Fire Bro's bouncing fireballs, Spike's spike balls, a Buster Beetle's
ice block): things that fly along paths worked out frame by frame from the game
(`Missile`), and the hero's ways out of their way, each tried against every one of
them before he picks (`plans`, `first_hit`).

The enemy throwing asks the same question before it throws (`dodgeable`): it only
lets fly something he has a way out of, with everything else of its still in the air.

A path from the game: each game frame is GAME_FRAME s here, and each px across is
ACROSS px, so its speeds across come out slowed (common.slowed), its speeds up and
down rising() and its gravity pull(), as everything else's.
"""

import itertools
import math
import random

from .common import FPS, SLOWDOWN, STAND_MAX, STAND_MIN, UP_SLOWDOWN, art_height, edge_gap

GAME_FRAME = 1 / (FPS * UP_SLOWDOWN)  # s here a game frame takes (0.024)
ACROSS = SLOWDOWN / UP_SLOWDOWN  # px here a px across in the game is (0.336)

HORIZON = 2.5  # s ahead he looks
STEP = 1 / 30  # ...every this much
# s from now he might wait before acting (for the thrower to ask)
LATER = tuple(k / 10 for k in range(1, 17))
WAIT = 0.1  # he acts only once waiting this much longer would leave him no way out
REACH = (6, 10, 14, 20, 26, 34)  # px he'd step either way
# px up he'd hop (plus his clearance): the highest to clear a fireball bouncing at him, which takes
# 0.8 s to go by (across is slowed more than up)
HOPS = (14, 22, 30, 44)
# ...for something low coming at him by where he is (plans: still): the lowest that does, so he
# stays on the panel
STILL_HOPS = (6, 8, 10, 12, 14, 18, 22)
# px he'd drift either way over a hop (nudging himself along, as a player does)
DRIFT = (4, 8, 12)
RUN_REACH = (14, 20, 26, 34, 44)  # px he'd run either way (picking up speed from his walk)
# of his run speed he'd keep up across a hop (running as he hops)
RUN_DRIFT = (0.65, 0.8, 1.0)
RUN_SHARE = 0.5  # how often, where walking and running would both do, he runs
BODY_IN = 2  # px in from each side of his frame that's him
CLEAR = 1  # px kept between him and anything


class Missile:
    """Something thrown: a path worked out up front, (x of its left edge, its bottom px
    off the floor) a game frame apart; w by h; drawn with frames[name], a step every
    `anim` s; gone once past the end of its path."""

    def __init__(self, points, w, h, name, anim=0.1, flip=False, hurts=True):
        self.points, self.w, self.h, self.name, self.anim, self.flip = (
            points,
            w,
            h,
            name,
            anim,
            flip,
        )
        self.age = 0.0
        self.hurts = hurts

    @property
    def done(self):
        return self.age >= (len(self.points) - 1) * GAME_FRAME

    def at(self, t=0.0):
        """(x, lift) t s from now; None once past the end."""
        f = (self.age + t) / GAME_FRAME
        i = int(f)
        if i >= len(self.points) - 1:
            return None
        (x0, y0), (x1, y1) = self.points[i], self.points[i + 1]
        u = f - i
        return x0 + (x1 - x0) * u, y0 + (y1 - y0) * u

    def box(self, t=0.0):
        p = self.at(t)
        return None if p is None else (p[0], p[1], self.w, self.h)


BODY_AHEAD = 0.5  # s a body's taken to keep moving as it is (then where it'd be by then)
ACT_WITHIN = 0.8  # with no way out of it all, he does nothing till it's this close


class Body:
    """Something that hurts him where it stands (the thrower itself), across x..x+w,
    lift..lift+h, moving at vx (px/s) for BODY_AHEAD s (it turns, stops...)."""

    def __init__(self, x, lift, w, h, vx=0.0, pad=0.0):
        self.x, self.lift, self.w, self.h, self.vx, self.pad = x, lift, w, h, vx, pad

    def box(self, t=0.0):
        return (
            self.x + self.vx * min(t, BODY_AHEAD) - self.pad,
            self.lift,
            self.w + 2 * self.pad,
            self.h,
        )


def simulate(x, y, vx, vy, gravity, frames_, cap=None, floor=None, bounce=None, accel=None):
    """A path in the game's units (px, 1/16 px a frame, as the game counts): from
    (x, y up) at (vx, vy up), pulled down `gravity` a frame, falling no faster than
    `cap`, for `frames_` frames. `floor`: bouncing up at `bounce` off y = floor (a
    Fire Bro's fireball). `accel(n, vx, vy)`: the speeds after frame n, for anything
    that isn't gravity (a boomerang turning back). Returns [(x, y)] in game px."""
    out, sx, sy = [], x * 16, y * 16
    for n in range(frames_):
        out.append((sx / 16, sy / 16))
        if accel:
            vx, vy = accel(n, vx, vy)
        else:
            vy -= gravity
            if cap is not None:
                vy = max(vy, -cap)
        sx += vx
        sy += vy
        if floor is not None and sy < floor * 16:
            sy, vy = floor * 16, bounce
    return out


def to_panel(points, x0, lift0, across=ACROSS):
    """A path from `simulate` (relative to where it started) as the panel's: from
    (x0, lift0), across scaled by `across` (ACROSS, as everything else; 1 for what
    goes the game's distances: a hammer, a boomerang), heights as they are."""
    gx, gy = points[0]
    return [(x0 + (x - gx) * across, lift0 + (y - gy)) for x, y in points]


# --- his ways out ---------------------------------------------------------------------


def run_distance(hero, v0):
    """How far (px) he's run t s from now, from v0 px/s: picking up speed to his run."""
    top, a = hero.tune.RUN_SPEED, hero.tune.RUN_ACCEL
    v0 = min(v0, top)
    t1 = (top - v0) / a
    s1 = v0 * t1 + a * t1 * t1 / 2
    return lambda t: v0 * t + a * t * t / 2 if t < t1 else s1 + top * (t - t1)


def plans(hero, still=False):
    """His ways out from where he stands, each (name, how) with how(t) giving (x, lift,
    height) t s from now: stand, duck, step either way, hop (straight up, or drifting
    either way at a walk, as a player nudges himself along in a hop). still: only those
    that leave him where he is (for what comes at him by where he is: a Boss Bass)."""
    x0, stand = hero.x, art_height(hero.look.stand)
    walk = hero.tune.WALK_SPEED
    # (on the floor, a conveyor belt (SMB3 6-F3) carries him meanwhile: belt_drift; a hop's in the air)
    out = [("stand", lambda t: (x0 + hero.belt_drift(t), 0.0, stand))]
    if hero.can("duck"):
        low = art_height(hero.look.duck)
        out.append(("duck", lambda t: (x0 + hero.belt_drift(t), 0.0, low)))
    for d in () if still else (-1, 1):
        for r in REACH:
            to = min(max(x0 + d * r, STAND_MIN), STAND_MAX)
            if abs(to - x0) < r - 0.5:
                continue
            out.append(
                (
                    ("step", to),
                    lambda t, to=to, d=d: (
                        x0 + d * min(walk * t, abs(to - x0)) + hero.belt_drift(t, walking=True),
                        0.0,
                        stand,
                    ),
                )
            )
        if hero.can("run"):
            run = run_distance(hero, walk)
            for r in RUN_REACH:
                to = min(max(x0 + d * r, STAND_MIN), STAND_MAX)
                if abs(to - x0) < r - 0.5:
                    continue
                out.append(
                    (
                        ("run", to),
                        lambda t, to=to, d=d, run=run: (
                            x0 + d * min(run(t), abs(to - x0)) + hero.belt_drift(t, walking=True),
                            0.0,
                            stand,
                        ),
                    )
                )
    # (the floor he can come down on, and where he is now, if he's stood past it)
    lo, hi = min(max(hero.lo, STAND_MIN), x0), max(min(hero.hi, STAND_MAX), x0)
    for over in STILL_HOPS if still else HOPS:
        peak = over + hero.clearance
        total = hero.jump_time(peak)
        runs = (
            tuple(round(hero.tune.RUN_SPEED * total * k) for k in RUN_DRIFT)
            if hero.can("run")
            else ()
        )
        for dx in (0,) if still else (0, *DRIFT, *runs, *tuple(-r for r in DRIFT + runs)):
            if dx and not lo <= x0 + dx <= hi:
                continue
            out.append(
                (
                    ("hop", over, dx),
                    lambda t, peak=peak, total=total, dx=dx: (
                        x0 + dx * min(t / total, 1.0),
                        hero._jump_lift(t, peak) if t < total else 0.0,
                        stand,
                    ),
                )
            )
    return out


def delayed(how, wait, x0, h):
    """A way out taken `wait` s from now, standing till then."""
    return lambda t: (x0, 0.0, h) if t < wait else how(t - wait)


def first_hit(how, threats, horizon=HORIZON):
    """When (s from now) the first of `threats` would touch him going `how`; math.inf if none."""
    t = 0.0
    while t <= horizon:
        hx, hl, hh = how(t)
        a, b = hx + BODY_IN - CLEAR, hx + 16 - BODY_IN + CLEAR
        for th in threats:
            box = th.box(t)
            if box is None:
                continue
            x, lift, w, h = box
            if x < b and x + w > a and lift < hl + hh + CLEAR and lift + h > hl - CLEAR:
                return t
        t += STEP
    return math.inf


def dodgeable(hero, threats):
    """Whether he has a way out of all of these, from where he stands: now, or after
    waiting a while (a hop over something still on its way)."""
    stand = art_height(hero.look.stand)
    options = plans(hero)
    if any(first_hit(how, threats) == math.inf for _, how in options):
        return True
    # (two waits in a row that work, so it doesn't come down to a single moment)
    for _, how in options[1:]:
        ok = [first_hit(delayed(how, wait, hero.x, stand), threats) == math.inf for wait in LATER]
        if any(a and b for a, b in itertools.pairwise(ok)):
            return True
    return False


def choose(hero, threats, away, close=False, still=False):
    """What he does now about `threats`: None (nothing yet: standing is fine, or every
    way out still works a moment later), or the name of a way out, taken now. `away`:
    the direction away from the thrower (steps that way are tried first). Of hops, the
    lowest, drifting in towards the thrower (to be placed to stomp it), or away from it
    if he's `close` to it already, as far as works; straight up last. still: see plans."""
    options = plans(hero, still)
    stand = art_height(hero.look.stand)
    if first_hit(options[0][1], threats) == math.inf:
        return None
    safe = [(name, how) for name, how in options[1:] if first_hit(how, threats) == math.inf]
    runs = random.random() < RUN_SHARE  # (this time, where either would do, he runs)
    walk = hero.tune.WALK_SPEED

    def rank(o):
        name = o[0]
        if name == "duck":
            return (0, 0)
        if name[0] in ("step", "run"):
            ran = name[0] == "run"
            return (1 if (name[1] - hero.x) * away > 0 else 3, ran != runs, abs(name[1] - hero.x))
        if not name[2]:
            return (2, name[1], 2, 0, 0)
        ran = abs(name[2]) > walk * hero.jump_time(name[1] + hero.clearance) + 0.5
        return (2, name[1], 0 if (name[2] * away > 0) == close else 1, ran != runs, -abs(name[2]))

    if not safe and any(
        first_hit(delayed(how, wait, hero.x, stand), threats) == math.inf
        for wait in LATER
        for _, how in options[1:]
    ):
        # a way out later on (a hop over what's still coming): wait
        return None
    if not safe:
        # no way out of all of it: the one that keeps him clear longest (away from it, on a
        # tie), once it's close
        if first_hit(options[0][1], threats) > ACT_WITHIN:
            return None
        return max(
            options[1:], key=lambda o: (round(first_hit(o[1], threats), 3), [-v for v in rank(o)])
        )[0]
    if any(first_hit(delayed(how, WAIT, hero.x, stand), threats) == math.inf for _, how in safe):
        return None  # still time: wait and see
    return min(safe, key=rank)[0]


def keep_off(hero, x, w, gap):
    """Whether he's within `gap` px of something w wide at x."""
    return edge_gap(hero.x, x, w) < gap
