"""Paths planned up front for things that pass by the hero without being stomped
(Cheep-Cheeps, Paratroopa hops, Boos, bubbles, Thwimps...): each planner returns a
path that never touches him, or None if there's no such path from here."""

import math
import random

from ..scene import ABOVE, GROUND_Y, WIDER, H, W
from .common import CLEAR, SAFE_GAP, _check, air_time, fit_height, frames, launch, pull, slowed

BALL_SPEED = slowed(90)  # 21: a Puntin' Chuck's football
# A Thwimp's hop (SMW: 6 px a frame up and 1 across, gravity 3/16 going up and 8/16
# coming down, so it rises slowly and drops fast; its hop: passers.Thwimp's settings)
THWIMP_UP, THWIMP_DOWN = pull(3), pull(8)
LOW_PASS = 1 / 3  # on a taller panel, how many still pass just over his head


def pass_at(lift, h):
    """How high something h px tall passes over him: `lift`, just over his head, where that's all the
    room there is; on a taller panel mostly anywhere from there to the top of it."""
    if not ABOVE or random.random() < LOW_PASS:
        return lift
    return random.uniform(lift, max(lift, GROUND_Y - h))


# Fliers and hoppers that pass by without being stomped (behavior "arc" or
# "hop"); their whole path is planned up front so it never touches the hero.


def plan_arc(hx, h, gravity, speed):
    """A Cheep-Cheep flying past under `gravity`, at `speed` (lo, hi) across: up from
    under the bridge and away, or down and in from above or a side (higher on a taller panel). Returns (path,
    seconds, direction) or None."""
    for _ in range(60):
        vx = random.uniform(*speed)
        if random.random() < 0.5:  # up and away, peaking 1-36 px up
            x0 = random.uniform(-8, W - 8)
            d = 1 if x0 > hx else -1
            lift0 = -(H - GROUND_Y) - h
            vx, vy0 = d * vx, launch(random.uniform(1, 36 + ABOVE) - lift0, gravity)
        elif random.random() < 0.5:  # down and in, from above
            x0 = random.uniform(-8, W - 8)
            vx *= random.choice((-1, 1))
            lift0, vy0 = (
                float(GROUND_Y),
                random.choice((-1, 1)) * launch(random.uniform(0, 2), gravity),
            )
        else:  # down and in, from a side, peaking up to 5 px higher
            d = random.choice((-1, 1))
            x0 = -16.0 if d > 0 else float(W)
            vx, lift0 = d * vx, random.uniform(12, 24 + ABOVE)
            vy0 = launch(random.uniform(0.2, 5), gravity)

        def path(t, x0=x0, vx=vx, lift0=lift0, vy0=vy0):
            return x0 + vx * t, lift0 + vy0 * t - gravity * t * t / 2

        end = _check(path, h, hx)
        if end and end > 0.4:
            return path, end, (1 if vx > 0 else -1)
    return None


def plan_swim(hx, h, speed, bob=0.0, speed_left=None):
    """A Cheep-Cheep swimming straight across the seabed, as in the game, just
    over the hero's head: its belly 1 px above him, or higher on a taller panel (pass_at). With only
    8 rows above his head, its lower half shows. speed_left: its speed leftwards, if not the same
    (a Spike Cheep). Returns (path, seconds, direction) or None."""
    d = random.choice((-1, 1))
    if d < 0 and speed_left:
        speed = speed_left
    x0 = -16.0 if d > 0 else float(W)
    lift = pass_at(16 + 1 + bob, h + bob)
    phase = random.uniform(0, 6.3)

    def path(t):
        # (a Blurp drifts gently up and down as it goes: SMW speeds it up and down by 1/16 px a frame every 4)
        return x0 + d * speed * t, lift + bob * math.sin(phase + t * 3.5)

    end = _check(path, h, hx, t_max=(W + 32) / speed + 1, clear=1)
    return (path, end, d) if end else None


def plan_beetle(h, speed, top, d):
    """A Para-Beetle (h tall) flying straight across, direction d, at a height its top is `top`
    px up: low enough for the hero to hop onto it and ride (passers.Beetle), so it comes across
    where he's standing (he times a jump onto it: Responses.time_jump). Returns (path, seconds, d)."""
    x0 = -16.0 if d > 0 else float(W)
    lift = top - h

    def path(t):
        return x0 + d * speed * t, lift

    return path, (W + 32) / speed, d


def plan_doze(hx, h, w, hh, speed, doze_time):
    """A Rip Van Fish (w wide) swimming in from a side, slowing to a stop on the
    seabed SAFE_GAP from the hero, dozing, then turning round and swimming back
    off. The path gives (x, lift, frame, dir): frames 0-1 asleep, 2-3 swimming.
    Returns (path, seconds, direction) or None."""
    sides = []
    for d in (1, -1):
        spot = hx - SAFE_GAP - w if d > 0 else hx + 16 + SAFE_GAP
        if -w / 2 <= spot <= W - w / 2:
            sides.append((d, spot))
    if not sides:
        return None
    d, spot = random.choice(sides)
    x0 = -float(w) if d > 0 else float(W)
    t_in = 2 * abs(spot - x0) / speed
    doze = random.uniform(*doze_time)
    lift0 = 6.0

    def path(t):
        if t < t_in:  # swimming in, slowing, sinking
            f = t / t_in
            return (
                x0 + (spot - x0) * (1 - (1 - f) ** 2),
                lift0 * (1 - f) ** 2,
                2 + int(t / frames(4)) % 2,
                d,
            )
        if t < t_in + doze:  # asleep on the seabed
            return spot, 0.0, int((t - t_in) / 0.6) % 2, d
        u = t - t_in - doze  # awake: round and off, picking up speed
        return (
            spot - d * (speed * 0.4 * u + 6 * u * u),
            min(4.0, 6 * u),
            2 + int(u / frames(4)) % 2,
            -d,
        )

    t_out = 0.5
    while -w < path(t_in + doze + t_out)[0] < W:
        t_out += 0.1
    end = t_in + doze + t_out
    return (path, end, d) if _check(path, h, hx, t_max=end + 0.1, w=w, hh=hh) else None


def plan_football(x0, d, hx, hh):
    """A football kicked from x0 (its left edge) going d-wards: one big bounce centered
    over the hero (at hx, hh tall), its bottom clear of his head all the while it's
    over him, then low bounces on off the panel. Returns (path, seconds); path(t) = (x, lift)."""
    hx = W / 2 - 8 if hx is None else hx
    a, b = x0, 2 * hx - x0  # symmetric about him
    half = abs(b - a) / 2
    f = max(0.08, 0.5 - (16 + CLEAR) / (2 * half))  # where over it the ball first reaches him
    hops = [(a, b, (hh + CLEAR) / (4 * f * (1 - f)))]
    x = b
    while -16 < x < W:
        nxt = x + d * random.uniform(14, 22)
        hops.append((x, nxt, random.uniform(4, 8)))
        x = nxt
    times, t = [], 0.0
    for p, q, _ in hops:
        dur = abs(q - p) / BALL_SPEED
        times.append((t, t + dur))
        t += dur

    def path(t, hops=hops, times=times):
        for (p, q, hgt), (t0, t1) in zip(hops, times, strict=False):
            if t <= t1:
                g = (t - t0) / (t1 - t0)
                return p + (q - p) * g, hgt * 4 * g * (1 - g)
        return hops[-1][1], 0.0

    return path, t


def plan_flame(hx, h, w, speed):
    """One of Bowser's flames roaring in from the right, passing just over the
    hero's head (at least 1 px clear, so nearly all of it shows) and off the left. Returns (path, seconds, direction) or None."""
    speed = random.uniform(*speed)
    # its bottom edge, just above his head (or higher: pass_at)
    lift = pass_at(16 + 1.6 + random.uniform(0, 1), h + 1)

    def path(t):
        return W - speed * t, lift + 0.6 * math.sin(t * 9)  # a slight flicker up and down

    end = _check(path, h, hx, t_max=(W + w) / speed + 0.5, clear=1, w=w)
    return (path, end, -1) if end else None


def plan_boo(hx, hero_dir, speed, gap, freeze):
    """A Boo creeping up behind the hero, as in the game: it drifts in from the
    side he has his back to until it's right behind him; he turns round, it
    covers its face and freezes, then floats up and away off the top.
    Returns (path, seconds, direction) or None if there's no room behind him;
    the path also gives the frame (0 chasing, 1 hiding)."""
    behind = -hero_dir
    x0 = -16.0 if behind < 0 else float(W)
    stop = hx + behind * (16 + gap)  # where it ends up, just behind him
    if abs(stop - x0) < 12:
        return None
    arrive = abs(stop - x0) / speed
    d = 1 if stop > x0 else -1
    lift0 = random.uniform(4, 8)

    def path(t):
        bob = 1.5 * math.sin(t * 2.5)
        if t < arrive:
            return x0 + d * speed * t, lift0 + bob, 0
        t2 = t - arrive
        if t2 < freeze:
            return stop, lift0 + bob, 1
        t3 = t2 - freeze  # away up, still hiding its face
        return stop - d * 6 * t3, lift0 + 1.5 * math.sin(t * 2.5) + 14 * t3 + 6 * t3 * t3, 1

    end = _check(path, 16, hx, t_max=arrive + freeze + 6)
    return (path, end, d) if end else None


def plan_blooper(hx, h):
    """A Blooper pulsing in from a side as in the game, each pulse a push
    with its tentacles out and a sink all bunched up. It comes up to the
    hero, bobs in front of him a few times, then pulses up and away off the top.
    Returns (path, seconds, direction) or None; the path also gives the frame
    (0 out, 1 bunched)."""
    # (SMB3, prg003 ObjNorm_Blooper: its speed up or down changes 2/16 px a frame each frame, to
    # 36/16 and back, so it's 36 frames rising, across as fast as up, then 36 sinking)
    push = sink = 36 / 60
    cycle = push + sink
    for _ in range(40):
        d = random.choice((-1, 1))
        x0 = -16.0 if d > 0 else float(W)
        stop = hx - d * (16 + 6)  # just in front of him
        if (stop - x0) * d < 8:
            continue
        lift0 = random.uniform(2, 6)
        moves = []  # (along, up, down) for each pulse
        n_in = math.ceil((stop - x0) * d / 9)
        moves += [((stop - x0) * d / n_in, 5, 5)] * n_in
        moves += [(0, 5, 5)] * random.randint(2, 3)
        moves += [(-6, 10, 3)] * 6

        def path(t, x0=x0, d=d, lift0=lift0, moves=moves):
            n, f = divmod(t, cycle)
            n = int(n)
            x, lift = x0, lift0
            for along, up, down in moves[:n] + moves[-1:] * max(n - len(moves), 0):
                x, lift = x + d * along, lift + up - down  # (past its end: still pulsing away)
            along, up, down = moves[min(n, len(moves) - 1)]
            if f < push:  # picking up speed, then slowing
                g = (1 - math.cos(f / push * math.pi)) / 2
                return x + d * along * g, lift + up * g, 0
            return x + d * along, lift + up - down * (f - push) / sink, 1

        end = _check(path, h, hx, t_max=len(moves) * cycle)
        if end:
            return path, end, d
    return None


def hop_side(hx):
    """Which way a Paratroopa should travel past a hero at hx."""
    return random.choice((-1, 1))


def hop_spot(d):
    """Where the hero stands so the Paratroopa's bounces land just either side of him."""
    return W / 2 - 8


def plan_hops(hx, h, gravity, bounce, d=None, w=16, hh=16, floor=(-math.inf, math.inf)):
    """A Paratroopa (w wide) bouncing in from a side, clean over the hero (hh
    tall, ducking if he can) in one of its (all alike) bounces, (length, height)
    px, and off the other side, landing only on the floor (x0, x1: its middle
    over it, wherever any of it's in view). Returns (path, seconds, direction) or None."""
    d = d or hop_side(hx)
    length, height = bounce
    dur = air_time(height, gravity)
    # long enough that where it's over any of him, it's clear of his head
    span = (w + 16) / 2 + CLEAR  # center to center, while over him
    need = (hh + CLEAR) / height  # 4f(1-f) at least this there
    if need < 1:
        f_edge = (1 - math.sqrt(1 - need)) / 2
        length = max(length, span / (0.5 - f_edge))
    over = hx + 8 - w / 2 - d * length / 2  # the bounce centered on him starts here
    k = 0
    while -16 < over - d * length * k < W:  # first bounce starts off-screen
        k += 1
    x0 = over - d * length * k
    n = k + 1
    while -16 < x0 + d * length * n < W:  # last one ends off-screen
        n += 1
    lands = [x0 + d * length * i for i in range(n + 1)]
    if any(-w < x < W and not floor[0] <= x + w / 2 <= floor[1] for x in lands):
        return None  # one would come down over a drop

    def path(t):
        i = min(int(t / dur), n - 1)
        f = min(t / dur - i, 1.0)
        return x0 + d * length * (i + f), height * 4 * f * (1 - f)

    end = _check(path, h, hx, t_max=n * dur + 0.1, w=w, hh=hh)
    return (path, end, d) if end else None


def plan_zigzag(hx, h, hh, speed, top):
    """A Zigzag Lava Bubble in from a side, going at 45 degrees, bouncing off the
    floor and back up (and down again from off the top), clear of the hero
    (hh tall). Returns (path, seconds, direction) or None."""
    for _ in range(40):
        d = random.choice((1, -1))
        x0 = -16.0 if d > 0 else float(W)
        lift0, down = random.uniform(4, top - 4), random.choice((True, False))

        def path(t, x0=x0, d=d, lift0=lift0, down=down):
            y = lift0 + (-1 if down else 1) * speed * t
            span = 2 * top
            y %= span
            return x0 + d * speed * t, (y if y <= top else span - y)

        end = _check(path, h, hx, t_max=(W + 32) / speed + 0.5, hh=hh)
        if end:
            return path, end, d
    return None


def plan_overhead(hx, h, w, low, speed, bob=0.0, after=0.0, accel=0.0, tail=0, top=None, high=True):
    """Something floating or zooming straight across just over the hero's head
    (low: his height ducked), bobbing bob px. after: s more for ones following
    it along the same path. accel: px/s/s it picks up speed by (Torpedo Ted,
    from speed at first, up to top px/s). tail: px of something trailing behind
    it (Torpedo Ted's bubbles), still to go by once it's off. high: it may pass higher up on a
    taller panel (pass_at). Returns (path,
    seconds, direction) or None."""
    d = random.choice((1, -1))
    x0 = -float(w) if d > 0 else float(W)
    lift0, phase = low + 2 + bob, random.uniform(0, 6.3)
    if high:
        lift0 = pass_at(lift0, h + bob)

    t_top = (top - speed) / accel if accel and top else math.inf  # when it stops speeding up

    def gone_by(t):
        if t <= t_top:
            return speed * t + accel * t * t / 2
        return speed * t_top + accel * t_top * t_top / 2 + top * (t - t_top)

    def path(t):
        return x0 + d * gone_by(t), lift0 + bob * math.sin(phase + t * 2.2)

    span = W + w + 8 + tail
    if not accel:
        t_max = span / speed
    else:
        t_max = (-speed + math.sqrt(speed * speed + 2 * accel * span)) / accel
        if t_max > t_top:
            t_max = t_top + (span - gone_by(t_top)) / top
    end = _check(path, h, hx, t_max=t_max + 0.05, clear=1, w=w, hh=low)
    if end and tail:
        end = t_max  # (it's past, but its trail is still going by)
    return (path, end + after, d) if end else None


def _gas_bubble_wave():
    """SMW's big green bubble's rise and fall (sprite 90, CODE_02E311): its speed
    down changes by 1/16 px a frame every 4 frames, from 0 up to +1 px a frame, then
    swinging between +1 and -1 (256 frames a wave), while it goes 1 px a frame across.
    Returns its height (px up from its lowest) for each game frame (px across) of a wave."""
    y = vy = 0
    turn, ys = 0, []
    for n in range(256 * 2):
        if n % 4 == 0:
            vy += 1 if turn % 2 == 0 else -1
            if vy == (16 if turn % 2 == 0 else -16):
                turn += 1
        y += vy
        ys.append(y / 16)
    ys = ys[256:]  # (a whole wave, once it's swinging)
    low = max(ys)  # (down's + on the SNES)
    return [low - v for v in ys]


GAS_BUBBLE_WAVE = _gas_bubble_wave()


def plan_big_bubble(hx, h, w, low, speed):
    """A big green bubble (SMW's Vanilla and Valley Ghost Houses): it drifts across
    toward the hero at the game's 1 px a frame (slowed, like everything across), rising
    and falling on the game's wave (64 px from top to bottom, 256 px of the way across
    from one low to the next), timed so its low comes right over him with its bottom
    just over his head ducked (low: his height ducked). Coming down in from above the
    panel, and up and away out of it on the other side. Returns (path, seconds,
    direction) or None."""
    d = random.choice((1, -1))
    x0 = -float(w) if d > 0 else float(W)
    xc = hx + 8 - w / 2  # its middle over his
    rest = low + 2  # its bottom just over his ducked head
    n_low = GAS_BUBBLE_WAVE.index(0.0)
    wave = GAS_BUBBLE_WAVE

    def path(t):
        x = x0 + d * speed * t
        n = int(n_low + (x - xc) * d) % 256  # game frames (px across) from its low
        return x, rest + wave[n]

    end = _check(path, h, hx, t_max=(W + w + 8) / speed, clear=1, w=w, hh=low)
    return (path, end, d) if end else None


def plan_wave(hx, h, w, low, speed, wavelength, clear=1):
    """A wavy Eerie (SMW): across on a wave, timed so its crest comes right over the
    hero (low: his height ducked) and its troughs are down on the floor either side
    of him. The wave is the game's length (96 px: 1 px a frame across, its speed up
    and down swinging between +-1.5 px a frame by 1/16 a frame), only shallower: the
    game's 36 px swing won't fit, so it's as deep as clears his ducked head while
    it's over him. Returns (path, seconds, direction) or None."""
    d = random.choice((1, -1))
    x0 = -float(w) if d > 0 else float(W)
    xc = hx + 8 - w / 2  # its middle over his
    k = 2 * math.pi / wavelength
    reach = 8 + w / 2 + clear  # how far off its middle it's still over him
    if k * reach >= math.pi:
        return None
    crest = math.ceil(2 * (low + clear) / (1 + math.cos(k * reach)) * 2) / 2

    def path(t):
        x = x0 + d * speed * t
        return x, crest / 2 * (1 + math.cos(k * (x - xc)))

    end = _check(path, h, hx, t_max=(W + w) / speed + 0.05, clear=clear, w=w, hh=low)
    return (path, end, d) if end else None


def plan_bubble(hx, w, speed, bob, seconds, floor=(-math.inf, math.inf)):
    """A bubble (w wide) floating in from a side at his head's height, to pop against
    him with what's in it landing just beside him, in view (or after `seconds`, by
    itself), over the floor. Returns (path, seconds, direction) or None."""
    for d in random.sample((1, -1), 2):
        x0 = -float(w) if d > 0 else float(W)
        # where what's in it lands
        fish = hx - w + (w - 16) / 2 if d > 0 else hx + 16 + (w - 16) / 2
        if not 0 <= fish <= W - 16 or (WIDER and not floor[0] <= fish <= floor[1] - 16):
            continue
        lift0, phase = 14 + bob, random.uniform(0, 6.3)

        def path(t, x0=x0, d=d, lift0=lift0, phase=phase):
            return x0 + d * speed * t, lift0 + bob * math.sin(phase + t * 2.2)

        return path, seconds, d
    return None


def plan_thwimp(hx, h, low, hop):
    """A Thwimp hopping in from a side, landing short of the hero, pausing, and
    mostly hopping back out the way it came (now and then on, clean over him).
    Returns (path, seconds, direction) or None."""
    step, height = hop[0], fit_height(hop[1], h)
    for d in random.sample((1, -1), 2):
        x0 = -16.0 if d > 0 else float(W)
        lo, hi = (2, hx - SAFE_GAP - 16) if d > 0 else (hx + 16 + SAFE_GAP, W - 18)
        if hi < lo:
            continue
        x1 = random.uniform(lo, hi)
        segs = []  # (start, end, from x, to x, height)

        def hops(xa, xb, hgt, n=None, segs=segs):
            n = n or max(1, math.ceil(abs(xb - xa) / step))
            t = segs[-1][1] if segs else 0.0
            # up slow, down fast
            dur = air_time(hgt, THWIMP_UP) / 2 + air_time(hgt, THWIMP_DOWN) / 2
            for i in range(n):
                a, b = xa + (xb - xa) * i / n, xa + (xb - xa) * (i + 1) / n
                segs.append((t, t + dur, a, b, hgt))
                t += dur

        def pause(x, p, segs=segs):
            t = segs[-1][1]
            segs.append((t, t + p, x, x, 0))

        hops(x0, x1, height)
        pause(x1, random.uniform(0.6, 1.5))
        landing = list(segs)
        if random.random() < 0.2:  # on, over him, and off the far side
            hops(x1, W + 2 if d > 0 else -18.0, low + CLEAR + 18, n=2)
        else:
            hops(x1, x0, height)

        def path(t, segs=segs):
            for t0, t1, a, b, hgt in segs:
                if t <= t1:
                    f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
                    return a + (b - a) * f, thwimp_lift(t - t0, hgt) if hgt else 0.0
            return segs[-1][3], 0.0

        end = _check(path, h, hx, t_max=segs[-1][1] + 0.1, hh=low)
        if not end and len(segs) > len(landing):  # couldn't clear him: back the way it came
            del segs[len(landing) :]
            hops(x1, x0, height)
            end = _check(path, h, hx, t_max=segs[-1][1] + 0.1, hh=low)
        if end:
            return path, segs[-1][1], d
    return None


def thwimp_lift(t, height):
    """A Thwimp t s into a hop `height` px high: up slowly, down fast."""
    up = math.sqrt(2 * height / THWIMP_UP)
    if t <= up:
        return launch(height, THWIMP_UP) * t - THWIMP_UP * t * t / 2
    return max(height - THWIMP_DOWN * (t - up) ** 2 / 2, 0.0)


def plan_fly(hx, h, w, speed):
    """A red Paratroopa (SMW) flying in low from a side, bobbing as it goes,
    turning back SAFE_GAP px short of the hero and flying off the way it came;
    never below the ground. Returns (path, seconds, direction) or None; the path
    also gives which way it's facing."""
    for d in random.sample((1, -1), 2):
        x0 = -float(w) if d > 0 else float(W)
        stop = hx - SAFE_GAP - w if d > 0 else hx + 16 + SAFE_GAP  # its left edge there
        if not -w / 2 < stop < W - w / 2:
            continue  # the hero's too near that side
        wait = random.uniform(1.2, 2.2)
        arrive = abs(stop - x0) / speed
        base, phase = random.uniform(4, 6), random.uniform(0, 6.3)

        def path(
            t, x0=x0, d=d, stop=stop, speed=speed, wait=wait, arrive=arrive, base=base, phase=phase
        ):
            bob = base + 3 * math.sin(phase + t * 2.2)
            if t < arrive:
                return x0 + d * speed * t, bob, None, d
            if t < arrive + wait:
                return stop, bob, None, d
            return stop - d * speed * (t - arrive - wait), bob, None, -d

        end = _check(path, h, hx, t_max=2 * arrive + wait + 1, w=w)
        if end:
            return path, end, d
    return None
