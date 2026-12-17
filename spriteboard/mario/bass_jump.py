"""His jump onto the head of a Boss Bass (SMB3 3-8) as it leaps out of the water at him: picked
so he comes down on it without it touching him first. What he does about one otherwise is
responses.py's meet_lunge."""

import random

from ..scene import clamp
from .common import HERO_W, LAND_ON, STAND_MAX, STAND_MIN, arc, art_height, edge_gap
from .dodge import STEP

PEAKS = (20, 24, 30, 36)  # px up he'd jump (no higher: on the panel)
UP = 6  # px up its head is at least, out of the water, when he comes down on it


def _toward(hero, lunge, x, t, land):
    """His speed across at x, t s into a jump, landing `land` s after take-off: towards over its
    middle where it'll be then (no faster than his run)."""
    left = max(land - t, 0.05)
    p = lunge.at(max(land - t, 0.0))
    if p is None:
        return 0.0
    aim = p[0] + (lunge.w - HERO_W) / 2
    return clamp((aim - x) / left, -hero.top_speed, hero.top_speed)


def _meets(hero, lunge, peak):
    """s into a jump `peak` px up that his way down first meets its head, or None."""
    total = hero.tune.jump_time(peak)
    k = 1
    while k * STEP <= total:
        t = k * STEP
        p = lunge.at(t)
        if p is None:
            return None
        top = p[1] + lunge.h
        if t > total / 2 and top >= UP and peak * arc(t / total) <= top:
            return t
        k += 1
    return None


def _lands_on(hero, lunge, peak, land):
    """Whether, steering there, he comes down on its head `land` s from now, and is never into it
    before that."""
    stand = art_height(hero.look.stand)
    total = hero.tune.jump_time(peak)
    x, t = hero.x, 0.0
    while t < land - STEP / 2:
        t += STEP
        x = clamp(x + _toward(hero, lunge, x, t, land) * STEP, STAND_MIN, STAND_MAX)
        box = lunge.box(t)
        if box is None:
            break
        bx, bl, bw, bh = box
        lift = peak * arc(t / total)
        if (
            t < land - STEP / 2
            and bx < x + HERO_W - 2
            and bx + bw > x + 2
            and bl < lift + stand
            and bl + bh > lift
        ):
            return False
    box = lunge.box(land)
    return box is not None and edge_gap(x, box[0], box[2]) <= -LAND_ON


class BassJump:
    """One such jump: `peak` px up, down on its head `land` s after take-off."""

    def __init__(self, peak, land):
        self.peak, self.land = peak, land

    @classmethod
    def find(cls, hero, lunge):
        """One from here, now, that comes down on its head (its way: lunge) without it touching him
        first, or None."""
        ok = []
        for peak in PEAKS:
            land = _meets(hero, lunge, peak)
            if land is not None and _lands_on(hero, lunge, peak, land):
                ok.append(cls(peak, land))
        return random.choice(ok) if ok else None

    def start(self, hero):
        hero.jump_onto(self.peak - hero.clearance)  # (so its peak's this one's)
        hero.bass_jump = self

    def update(self, hero, dt, fish):
        """Steer over its head; down on it, that's a stomp."""
        total = hero.tune.jump_time(self.peak)
        hero.air_t += dt
        hero.lift = self.peak * arc(hero.air_t / total)
        threats = fish.threats() if fish is not None and fish.state in ("swim", "leap") else []
        if threats:
            vx = _toward(hero, threats[0], hero.x, hero.air_t, self.land)
            hero.x = clamp(hero.x + vx * dt, STAND_MIN, STAND_MAX)
        if fish is not None and fish.leaping and hero.air_t > total / 2:
            top = fish.lift + fish.height
            if hero.lift <= top and edge_gap(hero.x, fish.x, fish.frame.w) <= -LAND_ON:
                hero.state, hero.air_t, hero.lift, hero.jump_h = "bounce", 0.0, top, top
                hero.bass_jump = None
                return "stomp"
        if hero.air_t >= total:
            hero.state, hero.lift, hero.timer, hero.bass_jump = "idle", 0.0, 0.5, None
        return None
