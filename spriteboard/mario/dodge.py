"""Dodging what's thrown at the hero: paths worked out frame by frame from the game (`Missile`),
and his ways out of them, each tried against every one before he picks (`plans`, `first_hit`).
The thrower asks the same question before it throws (`dodgeable`) and only lets fly something
he has a way out of. Each game frame is GAME_FRAME s here and each px across is ACROSS px, so
speeds across are slowed (common.slowed), speeds up and down rising() and gravity pull(), as
everything else's."""

import itertools
import math
import random

from .common import FPS, SLOWDOWN, UP_SLOWDOWN, art_height

GAME_FRAME = 1 / (FPS * UP_SLOWDOWN)  # s a game frame takes here (0.024)
ACROSS = SLOWDOWN / UP_SLOWDOWN  # px a px across in the game is here (0.336)

HORIZON = 2.5  # s ahead he looks
STEP = 1 / 30  # ...every this much
# s from now he might wait before acting
LATER = tuple(k / 10 for k in range(1, 17))
WAIT = 0.1  # he acts only once waiting longer would leave no way out
REACH = (6, 10, 14, 20, 26, 34)  # px he'd step either way
# px up he'd hop (plus his clearance): the highest clears a fireball bouncing at him, which takes
# 0.8 s to go by (across is slowed more than up)
HOPS = (14, 22, 30, 44)
# for something low coming at him where he is (plans: still): the lowest that clears it
STILL_HOPS = (6, 8, 10, 12, 14, 18, 22)
# px he'd drift either way over a hop (nudging himself along, as a player does)
DRIFT = (4, 8, 12)
RUN_REACH = (14, 20, 26, 34, 44)  # px he'd run either way (picking up speed from his walk)
# of his run speed he'd keep up across a hop (running as he hops)
RUN_DRIFT = (0.65, 0.8, 1.0)
RUN_SHARE = 0.5  # how often, where walking and running would both do, he runs
BODY_IN = 2  # px in from each side of his frame that's him
CLEAR = 1  # px kept between him and anything


def gf(n):
    """Seconds here of n of the game's frames (for what's timed with what's thrown)."""
    return n * GAME_FRAME


def along(points, f):
    """The point f steps along `points`, between the two it's between; None past the last."""
    i = int(f)
    if i >= len(points) - 1:
        return None
    (x0, y0), (x1, y1) = points[i], points[i + 1]
    u = f - i
    return x0 + (x1 - x0) * u, y0 + (y1 - y0) * u


class Missile:
    """Something thrown: a path of (x of its left edge, bottom px off the floor) a game frame
    apart; w by h; drawn with frames[name]."""

    def __init__(self, points, w, h, name, anim=0.1, flip=False):
        self.points, self.w, self.h = points, w, h
        self.name, self.anim, self.flip = name, anim, flip
        self.age = 0.0

    @property
    def done(self):
        return self.age >= (len(self.points) - 1) * GAME_FRAME

    def at(self, t=0.0):
        return along(self.points, (self.age + t) / GAME_FRAME)

    def box(self, t=0.0):
        p = self.at(t)
        return None if p is None else (p[0], p[1], self.w, self.h)


BODY_AHEAD = 0.5  # s a body's taken to keep moving as it is (then where it'd be by then)
ACT_WITHIN = 0.8  # s: with no way out, he does nothing till it's this close


class Body:
    """Something that hurts him where it stands (the thrower itself), moving at vx px/s for
    BODY_AHEAD s."""

    def __init__(self, x, lift, w, h, vx=0.0, pad=0.0, ahead=BODY_AHEAD):
        """ahead: s it keeps on as it is (one coming for him for good: HORIZON)."""
        self.x, self.lift, self.w, self.h, self.vx, self.pad = x, lift, w, h, vx, pad
        self.ahead = ahead

    def box(self, t=0.0):
        return (
            self.x + self.vx * min(t, self.ahead) - self.pad,
            self.lift,
            self.w + 2 * self.pad,
            self.h,
        )


def simulate(x, y, vx, vy, gravity, frames_, cap=None, floor=None, bounce=None, accel=None):
    """A path in the game's units (px, 1/16 px a frame). `floor`: bounces up at `bounce` off y =
    floor (a Fire Bro's fireball). `accel(n, vx, vy)`: the speeds after frame n, for anything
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
    """A path from `simulate` as the panel's, across scaled by `across` (1 for what goes the
    game's distances: a hammer, a boomerang)."""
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
    """His ways out, each (name, how) with how(t) giving (x, lift, height) t s from now. still:
    only those that leave him where he is (a Boss Bass)."""
    x0, stand = hero.x, art_height(hero.look.stand)
    walk = hero.tune.WALK_SPEED
    # on the floor a conveyor belt (SMB3 6-F3) carries him meanwhile: belt_drift
    out = [("stand", lambda t: (x0 + hero.belt_drift(t), 0.0, stand))]
    if hero.can("duck"):
        low = art_height(hero.look.duck)
        out.append(("duck", lambda t: (x0 + hero.belt_drift(t), 0.0, low)))
    for d in () if still else (-1, 1):
        for r in REACH:
            to = min(max(x0 + d * r, hero.stand_min), hero.stand_max)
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
                to = min(max(x0 + d * r, hero.stand_min), hero.stand_max)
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
    lo, hi = hero.hop_span
    for over in STILL_HOPS if still else HOPS:
        jump = hero.jump_of(over + hero.clearance)
        runs = (
            tuple(round(hero.tune.RUN_SPEED * jump.time * k) for k in RUN_DRIFT)
            if hero.can("run")
            else ()
        )
        for dx in (0,) if still else (0, *DRIFT, *runs, *tuple(-r for r in DRIFT + runs)):
            if dx and not lo <= x0 + dx <= hi:
                continue
            out.append(
                (
                    ("hop", over, dx),
                    lambda t, jump=jump, dx=dx: (
                        x0 + dx * min(t / jump.time, 1.0),
                        jump.lift_at(t) if t < jump.time else 0.0,
                        stand,
                    ),
                )
            )
    return out


def delayed(how, wait, x0, h):
    return lambda t: (x0, 0.0, h) if t < wait else how(t - wait)


def ahead(threats, horizon=HORIZON):
    """Where `threats` are from now on, a STEP at a time: (t, [their boxes])."""
    t = 0.0
    while t <= horizon:
        yield t, [box for th in threats if (box := th.box(t)) is not None]
        t += STEP


def first_touch(how, coming):
    """When (s from now) he'd be touched going `how`, by what's `coming` (from `ahead`: a list of
    it, to try many ways against); math.inf if never."""
    for t, boxes in coming:
        hx, hl, hh = how(t)
        a, b = hx + BODY_IN - CLEAR, hx + 16 - BODY_IN + CLEAR
        for x, lift, w, h in boxes:
            if x < b and x + w > a and lift < hl + hh + CLEAR and lift + h > hl - CLEAR:
                return t
    return math.inf


def first_hit(how, threats, horizon=HORIZON):
    """When (s from now) the first of `threats` would touch him going `how`; math.inf if none."""
    return first_touch(how, ahead(threats, horizon))


def clear_after(hero, stand, coming):
    """Whether waiting a while where he stands and then going keeps him clear: a function of
    (how, wait)."""
    standing = first_touch(lambda t: (hero.x, 0.0, stand), coming)

    def clear(how, wait):
        # (a wait past `standing` is no good whatever he does after it)
        return (
            wait <= standing and first_touch(delayed(how, wait, hero.x, stand), coming) == math.inf
        )

    return clear


def dodgeable(hero, threats):
    """Whether he has a way out of all of these, from where he stands: now, or after waiting a while
    (a hop over something still on its way)."""
    options, coming = plans(hero), list(ahead(threats))
    if any(first_touch(how, coming) == math.inf for _, how in options):
        return True
    clear = clear_after(hero, art_height(hero.look.stand), coming)
    # two waits in a row that work, so it isn't a single moment
    for _, how in options[1:]:
        ok = [clear(how, wait) for wait in LATER]
        if any(a and b for a, b in itertools.pairwise(ok)):
            return True
    return False


def choose(hero, threats, away, close=False, still=False):
    """What he does now about `threats`: None, or the name of a way out. `away`: the direction
    away from the thrower (steps that way are tried first). Of hops, the lowest, drifting
    towards the thrower (to be placed to stomp it), or away if he's `close`; straight up last."""
    options, coming = plans(hero, still), list(ahead(threats))
    standing = first_touch(options[0][1], coming)
    if standing == math.inf:
        return None
    clear = clear_after(hero, art_height(hero.look.stand), coming)
    # close to it, a hop towards it would come down on it: only away, or straight up
    hops = [
        o
        for o in options[1:]
        if not (close and o[0][0] == "hop" and o[0][2] and o[0][2] * away < 0)
    ]
    safe = [(name, how) for name, how in hops if first_touch(how, coming) == math.inf]
    runs = random.random() < RUN_SHARE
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
        ran = abs(name[2]) > walk * hero.jump_of(name[1] + hero.clearance).time + 0.5
        return (2, name[1], 0 if (name[2] * away > 0) == close else 1, ran != runs, -abs(name[2]))

    if not safe and any(clear(how, wait) for wait in LATER for _, how in hops):
        return None
    if not safe:
        # no way out of all of it: once it's close, the one that keeps him clear longest
        if standing > ACT_WITHIN:
            return None
        return max(
            hops, key=lambda o: (round(first_touch(o[1], coming), 3), [-v for v in rank(o)])
        )[0]
    if any(clear(how, WAIT) for _, how in safe):
        return None
    return min(safe, key=rank)[0]
