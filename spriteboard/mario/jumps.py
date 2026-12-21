"""How his jumps go: how high he is, and when. Heights are px over the floor, times s from
take-off. Hero.jump_of picks the kind by the water he's in."""

import math

from .common import arc, contact_f, flight


class Jump:
    """Dry: one parabola, `peak` px up."""

    def __init__(self, peak, tune):
        self.peak, self.tune = peak, tune
        self.time = self._timed()  # till he's back on the floor
        self.peak_time = self._to_the_top()

    def _timed(self):
        return self.tune.jump_time(self.peak)

    def _to_the_top(self):
        return self.time / 2

    def rise_time(self, height):
        """When he's `height` px up, going up."""
        return (1 - math.sqrt(max(0.0, 1 - height / self.peak))) / 2 * self.time

    def land_time(self, height):
        """When he comes down to `height` px up."""
        return contact_f(height, self.peak) * self.time

    def lift_at(self, t):
        return self.peak * arc(t / self.time)

    def stroke_age(self, t):
        """How long since his last stroke (in water, a stroke sends him up)."""
        return t

    def back_in_water(self, t):
        """Whether he's back down to the water's surface by then."""
        return False


class WadingJump(Jump):
    """Out of water `surface` px deep: a stroke up out of it, the air, then sinking back to the
    floor from a standstill."""

    def __init__(self, peak, tune, surface):
        self.surface, self.gravity = surface, tune.JUMP_GRAVITY
        # he leaves the surface at no more than the game's JUMP_OUT, then the air's pull takes over
        self.top = min(peak, surface + tune.JUMP_OUT**2 / (2 * self.gravity))
        super().__init__(peak, tune)

    def _timed(self):
        self.stroke = self._stroke_time(self.surface)  # till his head's clear
        self.air = math.sqrt(2 * (self.top - self.surface) / self.gravity)  # one way
        self.sink = self._sink_time(self.surface)
        return self.stroke + 2 * self.air + self.sink

    def _to_the_top(self):
        return self.stroke + self.air

    def _stroke_time(self, height):
        """How long the stroke off the floor takes to rise `height` px."""
        v, g = self.tune.WADE_RISE, self.tune.WADE_DRAG
        disc = v * v - 2 * g * height
        return (v - math.sqrt(disc)) / g if disc > 0 else 2 * height / v

    def _sink_time(self, depth):
        return _fall_time(depth, self.tune.WADE_SINK, self.tune.WADE_SINK_CAP)

    def _from_the_top(self, height):
        """How long the air takes him from the top to `height` px up."""
        return math.sqrt(2 * max(self.top - height, 0.0) / self.gravity)

    def rise_time(self, height):
        if height <= self.surface:
            return self._stroke_time(height)
        return self.peak_time - self._from_the_top(height)

    def land_time(self, height):
        if height >= self.surface:
            return self.peak_time + self._from_the_top(height)
        return self.stroke + 2 * self.air + self._sink_time(self.surface - height)

    def lift_at(self, t):
        if t < self.stroke:
            v, g = self.tune.WADE_RISE, self.tune.WADE_DRAG
            return min(v * t - g * t * t / 2, self.surface)
        if t < self.stroke + 2 * self.air:
            return self.surface + flight(t - self.stroke, self.top - self.surface, self.gravity)
        sunk = _fallen(t - self.stroke - 2 * self.air, self.tune.WADE_SINK, self.tune.WADE_SINK_CAP)
        return max(0.0, self.surface - sunk)

    def back_in_water(self, t):
        return t >= self.time - self.sink


class WaterfallJump(Jump):
    """In a waterfall (SMB3): strokes up against it, each from a standstill, then it pours him
    back down."""

    def __init__(self, peak, tune):
        # pulls him back as he strokes up: the water's 1/16 a frame, and the fall's 1.5/16
        self.drag = tune.WADE_DRAG + tune.WATERFALL_PULL
        # (pull, fastest) of him coming down: the water's sink, and the fall's push
        self.pour = (
            tune.WADE_SINK + tune.WATERFALL_PULL,
            tune.WADE_SINK_CAP * tune.WATERFALL_SINK,
        )
        super().__init__(peak, tune)

    def _timed(self):
        self.strokes, self.top_time = self._climb()
        return self.top_time + _fall_time(self.peak, *self.pour)

    def _to_the_top(self):
        return self.top_time

    def _kick(self):
        """How fast a stroke sends him up (SMB3: -$20)."""
        return self.tune.WADE_RISE

    def _climb(self):
        """His strokes, [(when, from how high, speed up)], the last only as hard as gets him to
        the top; and when he's there."""
        v, g = self._kick(), self.drag
        step = v * v / (2 * g)  # how high a stroke gets him
        strokes, t, lift = [], 0.0, 0.0
        while lift < self.peak - 1e-6:
            h = min(step, self.peak - lift)
            v0 = math.sqrt(2 * g * h)
            strokes.append((t, lift, v0))
            t, lift = t + v0 / g, lift + h
        return strokes, t

    def _stroke_at(self, t):
        return next(stroke for stroke in reversed(self.strokes) if stroke[0] <= t)

    def rise_time(self, height):
        for t0, lift0, v0 in reversed(self.strokes):
            if height >= lift0:
                return (
                    t0
                    + (v0 - math.sqrt(max(0.0, v0 * v0 - 2 * self.drag * (height - lift0))))
                    / self.drag
                )
        return 0.0

    def land_time(self, height):
        return self.top_time + _fall_time(self.peak - height, *self.pour)

    def lift_at(self, t):
        if t >= self.top_time:
            return max(0.0, self.peak - _fallen(t - self.top_time, *self.pour))
        t0, lift0, v0 = self._stroke_at(t)
        return lift0 + v0 * (t - t0) - self.drag * (t - t0) ** 2 / 2

    def stroke_age(self, t):
        return t - self._stroke_at(t)[0] if t < self.top_time else t


class SwimJump(WaterfallJump):
    """Under water from top to bottom: no jump, a swim up, a stroke at a time (each as long as
    a stroke's frames, the water slowing him), then sinking back to the floor."""

    def __init__(self, peak, tune):
        self.drag = tune.WADE_DRAG
        self.pour = (tune.WADE_SINK, tune.WADE_SINK_CAP)
        Jump.__init__(self, peak, tune)

    def _kick(self):
        return self.drag * 3 * self.tune.SWIM_FRAME


def _fall_time(depth, g, cap):
    """Seconds to fall `depth` px from a standstill under g, no faster than cap."""
    reach = cap * cap / (2 * g)  # how far before he's at cap
    if depth <= reach:
        return math.sqrt(2 * max(depth, 0.0) / g)
    return cap / g + (depth - reach) / cap


def _fallen(t, g, cap):
    """px fallen t s from a standstill under g, no faster than cap."""
    t_cap = cap / g
    return g * t * t / 2 if t <= t_cap else cap * t_cap / 2 + cap * (t - t_cap)
