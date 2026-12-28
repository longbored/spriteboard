"""Line guides of any shape, for a Grinder or Fuzzy to ride: a track is [[x, y], [x, y, 1], ...],
the points it goes through on the map, a third number 1 where that corner is rounded (a loop's
first point is its last too, and may be one). (A level
line, [x0, x1, y], isn't one: Stage.grinder_lift.) `rides` finds the stretches of one that cross
a scene, and `way_past` how he gets by what's riding one, tried against all of its ride before
it comes in. studio/web/marks.js has the same shapes and `rides`, for the editor."""

import itertools
import math

from ..scene import GROUND_Y, H, W
from .common import HERO_W, art_height

STEP = 2.0  # px along a track between the points kept of it
JOIN = 96  # px out of view it may go and still be the same ride
EDGE = 2  # px of what rides it may show at the panel's side and still count as out of view
LEAST_RIDE = 32  # px of it in view, or it isn't worth sending anything
LONGEST = 8.0  # s at most that a ride may take

FRAME = 1 / 30  # s between the moments a ride is tried at
HOPS = (14, 22, 30, 38, 46, 56, 64)  # px up he may hop, plus his clearance: the lowest that does
KEEP = 2  # px kept between him and it
HOLDS = 3  # moments in a row a jump must work from, so it isn't only just timed
LEAD = 0.8  # s it waits out of view, so he has time to see it and time his jump
NOTICE = 0.3  # s after it's sent before he does anything
BOUNCE_EXTRA = 11  # px higher he goes to spin-bounce off it (Responses.time_jump's)
BOUNCE_MID = 5  # px its middle may be off his as he comes down on it, or it may have climbed...
SETTLED = 0.1  # ...in this many s before


LAST = "last"  # way_past: spinning off it only where nothing else would do


def is_track(line):
    return isinstance(line[0], list | tuple)


def is_loop(track):
    return len(track) > 2 and track[0][:2] == track[-1][:2]


def _toward(a, b, d):
    """The point d px from a on the way to b."""
    far = math.dist(a, b)
    return (a[0] + (b[0] - a[0]) * d / far, a[1] + (b[1] - a[1]) * d / far)


def outline(track):
    """The points of a track with its rounded corners as arcs: each as wide as its two sides
    leave room for (half a side that's rounded at both ends)."""
    if is_loop(track) and len(track[0]) > 2 and track[0][2]:
        # where it starts is rounded too: from halfway along its first side instead
        (ax, ay), (bx, by) = track[0][:2], track[1][:2]
        half = [(ax + bx) / 2, (ay + by) / 2]
        track = [half, *track[1:-1], track[0], half]
    at = [p[:2] for p in track]
    bent = [0 < i < len(track) - 1 and len(p) > 2 and bool(p[2]) for i, p in enumerate(track)]
    out = [tuple(at[0])]
    for i in range(1, len(at)):
        if not bent[i]:
            out.append(tuple(at[i]))
            continue
        a, b, c = at[i - 1], at[i], at[i + 1]
        r = min(
            math.dist(a, b) * (0.5 if bent[i - 1] else 1),
            math.dist(b, c) * (0.5 if bent[i + 1] else 1),
        )
        if r <= 0:
            continue
        p, q = _toward(b, a, r), _toward(b, c, r)
        # an arc of a circle, as a weighted curve from p to q pulled to the corner
        weight = min(math.dist(p, q) / (2 * r), 1.0)
        for k in range(13):
            t = k / 12
            m, n, o = (1 - t) ** 2, 2 * t * (1 - t) * weight, t * t
            out.append(tuple((m * p[j] + n * b[j] + o * q[j]) / (m + n + o) for j in (0, 1)))
    return [p for i, p in enumerate(out) if i == 0 or math.dist(p, out[i - 1]) > 1e-6]


def along(points):
    """Points STEP px apart along these, and the last of them."""
    out, left = [points[0]], STEP
    for a, b in itertools.pairwise(points):
        far = math.dist(a, b)
        while left <= far:
            out.append(_toward(a, b, left))
            left += STEP
        left -= far
    if math.dist(out[-1], points[-1]) > 1e-6:
        out.append(points[-1])
    return out


def _in_view(p, r):
    return -r < p[0] < W + r and -r < p[1] < H + r


def _led_out(p, r):
    """Where a track that ends at the panel's edge goes on to, till what rides it is out of view:
    straight out of that side. None if it ends inside the panel."""
    x, y = p
    if x <= 0:
        return (-r, y)
    if x >= W - 1:
        return (W + r, y)
    if y <= 0:
        return (x, -r)
    if y >= H - 1:
        return (x, H + r)
    return None


def rides(track, stage, r):
    """The stretches of a track that cross the scene, for something r px either side of it, as
    points on the panel, from out of view to out of view. One that starts or ends inside the
    panel isn't any use, nor one that runs through the floor, nor a loop that never leaves it."""
    pts = along([(x - stage.x, y - stage.view_top) for x, y in outline(track)])
    if is_loop(track):  # round and round: from where it's out of view, if it ever is
        away = next((i for i, p in enumerate(pts) if not _in_view(p, r - EDGE)), None)
        if away is None:
            return []
        pts = [*pts[away:], *pts[1 : away + 1]]
    seen = [i for i, p in enumerate(pts) if _in_view(p, r - EDGE)]
    runs = []
    for i in seen:
        if runs and (i - runs[-1][1]) * STEP <= JOIN:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    out = []
    for i, j in runs:
        ride = pts[max(i - 1, 0) : j + 2]
        if i == 0:
            ride.insert(0, _led_out(pts[0], r))
        if j == len(pts) - 1:
            ride.append(_led_out(pts[-1], r))
        if None in ride:
            continue
        shown = [p for p in ride if 0 <= p[0] < W and 0 <= p[1] < GROUND_Y]
        if len(shown) * STEP >= LEAST_RIDE and not _hits_floor(ride, stage.floors(), r):
            out.append(ride)
    return out


def _hits_floor(ride, floors, r):
    return any(
        _in_view((x, y), r)
        and y + r > GROUND_Y + 1
        and any(x + r > x0 and x - r < x1 for x0, x1 in floors)
        for x, y in ride
    )


class Ride:
    """Going along a ride's points at `speed`: `at(t)` is (x, lift) of what's w by h, its middle on
    the track, t s after it's sent: it waits out of view for LEAD of them."""

    def __init__(self, points, speed, w, h):
        self.points, self.speed, self.w, self.h = points, speed, w, h
        self.far = [0.0]
        for a, b in itertools.pairwise(points):
            self.far.append(self.far[-1] + math.dist(a, b))
        self.seconds = LEAD + self.far[-1] / speed

    def at(self, t):
        d = min(max((t - LEAD) * self.speed, 0.0), self.far[-1])
        lo, hi = 0, len(self.far) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if self.far[mid] <= d else (lo, mid)
        a, b = self.points[lo], self.points[hi]
        u = (d - self.far[lo]) / max(self.far[hi] - self.far[lo], 1e-9)
        x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
        return x - self.w / 2, GROUND_Y - y - self.h / 2

    def path(self, t):
        """As Enemy.follow has a path: which frame is its own business, and which way it goes."""
        x, lift = self.at(t)
        ahead = self.at(t + FRAME)[0] - x
        return (x, lift, None) if abs(ahead) < 0.01 else (x, lift, None, 1 if ahead > 0 else -1)


def way_past(hero, ride, bounce=False):
    """How he gets by it from where he stands, every bit of him clear of it all the way: a list of
    [s after it's sent, what he does, how high], in turn, what he does being "duck", "over" or
    "bounce"; empty if standing there does. None if there's no way. bounce: he spins off it if he
    can (LAST: only if nothing else does)."""
    return _way_past(hero, ride, hero.x, bounce)


def _way_past(hero, ride, x, bounce):
    stand = art_height(hero.look.stand)
    near = []  # (when, its bottom, its top), whenever it's over or beside him
    for n in range(math.ceil(ride.seconds / FRAME) + 1):
        ex, lift = ride.at(n * FRAME)
        if ex < x + HERO_W + KEEP and ex + ride.w > x - KEEP:
            near.append((n * FRAME, lift, lift + ride.h))
    bad = [t for t, low, _ in near if low < stand + KEEP]
    if not bad:
        return []
    spin = _bounce(hero, ride, x, near, stand) if bounce else None
    if spin and bounce != LAST:
        return [spin]
    if hero.can("duck") and all(low >= art_height(hero.look.duck) + KEEP for _, low, _ in near):
        return [[max(bad[0] - 0.25, 0.0), "duck", bad[-1] + 0.1]]
    out, ready = [], NOTICE
    while bad:
        hop = _hop(hero, near, stand, bad[0], ready)
        if hop is None:
            return [spin] if spin else None
        out.append(hop[0])
        ready = hop[1] + 0.15  # (down, and up again)
        bad = [t for t in bad if t > hop[1]]
    return out


def _hop(hero, near, stand, first, ready):
    """The lowest hop, straight up, that's clear of it from `first` till he's down again:
    ([when, "over", how high], when he's down)."""
    for over in HOPS:
        jump = hero.jump_of(over + hero.clearance)
        run = []
        for n in range(math.ceil(max(first - jump.time, ready) / FRAME), int(first / FRAME) + 1):
            t0 = n * FRAME
            if all(
                top + KEEP <= (up := jump.lift_at(t - t0)) or low >= up + stand + KEEP
                for t, low, top in near
                if t0 <= t <= t0 + jump.time
            ):
                run.append(t0)
            elif len(run) >= HOLDS:
                break
            else:
                run = []
        if len(run) >= HOLDS:
            t0 = run[len(run) // 2]
            return [t0, "over", over], t0 + jump.time
    return None


def _bounce(hero, ride, x, near, stand):
    """A spin jump that comes down on it as it's under him, and is clear of it from then on."""
    if not hero.can("spin"):
        return None
    up_s, high = hero.tune.HIGH_BOUNCE
    for t, _, top in sorted(near, key=lambda n: n[2]):  # (the lowest he can, to stay in view)
        if abs(ride.at(t)[0] + ride.w / 2 - x - HERO_W / 2) > BOUNCE_MID:
            continue
        if abs(ride.at(t)[1] - ride.at(t - SETTLED)[1]) > BOUNCE_MID:
            continue  # too steep: it would be out from under him before he's down on it
        jump = hero.jump_of(top + hero.clearance + BOUNCE_EXTRA)
        t0 = t - jump.land_time(top)
        if t0 < NOTICE:
            continue

        def lift(s, t=t, t0=t0, top=top, jump=jump):
            if s < t0:
                return 0.0
            if s < t:
                return jump.lift_at(s - t0)
            f = (s - t) / up_s
            if f >= 1:
                return 0.0
            return (
                top + high * math.sin(2 * math.pi * f) if f < 0.5 else top * (1 - (2 * f - 1) ** 2)
            )

        if all(high_ <= lift(s) + 1 or low >= lift(s) + stand + KEEP for s, low, high_ in near):
            return [t0, "bounce", top]
    return None


def spot_to_wait(hero, ride, bounce=False):
    """The nearest place to him on this stretch of floor that he could get by it from, or None."""
    lo, hi = hero.stand_span
    spots = sorted(
        (lo + d for d in range(0, max(int(hi - lo), 0) + 1, 6)), key=lambda x: abs(x - hero.x)
    )
    return next((x for x in spots if _way_past(hero, ride, x, bounce) is not None), None)
