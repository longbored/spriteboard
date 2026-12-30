"""What the winged Koopas share: each flies in from a side to a spot of its own near the hero, and
is there in time for him when it's the one for the minute."""

import random

from ...scene import W
from .base import SKIP, hold_if_busy, over_floor, own_tune, step_to_a_spot


def side_to_hang(scene, frames, height, hx=None):
    """(direction, stop): where one hanging `height` px tall in the air comes in from and stops, as
    far short of him as he takes off from; None if neither side has room. hx: a stand to plan from,
    else where he is."""
    hero = scene.hero
    hx = hero.x if hx is None else hx
    w = frames["walk"][0].w
    gap = hero.takeoff_gap(height, w, 0.0)
    here = hero.stretch_at(hx + 8)
    sides = [
        (d, stop)
        for d, stop in ((1, hx - gap - w), (-1, hx + 16 + gap))
        if 0 <= stop <= W - w
        and over_floor(scene, stop, w)
        and (here is None or hero.stretch_at(stop + w / 2) == here)
    ]
    return random.choice(sides) if sides else None


class FliesIn:
    """Flies in to the spot `spot_for` picks; with none, he steps to a stand that has one."""

    @classmethod
    def spot_for(cls, scene, frames, hx=None):
        """(direction it flies in, where to), or None if there's no room. hx: a stand to plan from,
        else where he is."""
        raise NotImplementedError

    @classmethod
    def flying_in(cls, scene, kind, frames, faces_left, behavior, d, spot):
        """One setting off for that spot."""
        raise NotImplementedError

    @classmethod
    def way_in(cls, scene, frames, d, spot):
        """px it flies to get there."""
        return abs(spot - (-float(frames["walk"][0].w) if d > 0 else float(W)))

    @classmethod
    def _step_for_room(cls, scene, kind, frames, on_time=False):
        return step_to_a_spot(
            scene, kind, lambda x: cls.spot_for(scene, frames, x) is not None, on_time
        )

    @classmethod
    def arrive(cls, scene, kind, frames, faces_left, behavior):
        if hold_if_busy(scene, kind):
            return None
        scene.director.pending = None
        plan = cls.spot_for(scene, frames)
        if plan is None:
            cls._step_for_room(scene, kind, frames)
            return None
        return cls.flying_in(scene, kind, frames, faces_left, behavior, *plan)

    @classmethod
    def sync_rank(cls):
        return 1  # after the walkers, which are in every level

    @classmethod
    def arrive_on_time(cls, scene, kind, frames, faces_left, behavior, left):
        """There in time for him to come down on it on the minute."""
        if scene.hero.state != "idle":
            return None
        plan = cls.spot_for(scene, frames)
        if plan is None:
            return None if cls._step_for_room(scene, kind, frames, on_time=True) else SKIP
        speed = cls.setting_in(frames, own_tune(scene, frames), "fly_speed")
        if left > cls.way_in(scene, frames, *plan) / max(speed, 0.1) + 1.5:
            return None
        return cls.flying_in(scene, kind, frames, faces_left, behavior, *plan)
