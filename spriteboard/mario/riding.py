"""Riding something: a Para-Beetle (SMB3) or a Mega Mole (SMW). Landing on one, being carried across
on its top (or walking over it, off its far end), and hopping off, or on it off the panel. Their side of it is enemies/passers.py's Beetle
and enemies/giants.py's MegaMole."""

import random

from ..scene import GROUND_Y, W, clamp
from .common import STAND_MAX, STAND_MIN, air_time, art_height, edge_gap, flight

HEAD = 2  # px: he hops off before his head would be this near the panel's top
HOP = 2  # px up he hops off (back the way it's come, to the floor)
FEET = 4  # px of him still on its end as he steps off it, walking over it
SIDE = 14  # px from a side of the panel he's carried to: he hops off before that


class Ride:
    """One ride, from landing on it (his state "ride") till he's down and clear of it ("unride")."""

    def __init__(self, hero, beetle):
        """Landed on it: he's held on its top and carried across with it (SMB3
        prg005.asm:3586-3595). Its dip starts under him (Beetle.mount)."""
        self.hero = hero
        hero.state, hero.air_t = "ride", 0.0
        hero.lift = beetle.lift + beetle.height
        hero.spin, hero.extra_clear = False, 0
        self.dx = hero.x - beetle.x  # where he is on its top, from its x
        self.over = beetle.walked_over  # he walks along it and off its far end
        # he's past where he'd hop off: on it, off the top or a side, to the next scene
        self.off_panel = False
        self.leaving = None  # hopping off: the one he's leaving (till he's clear of its side)
        self.top = self.time = 0.0  # ...its top when he left it, and how long the hop takes
        beetle.mount()
        hero.note(beetle.LANDED)

    def carry(self, beetle):
        """Carried on its top as it dips and climbs (the game has it climb as long as he's on). If
        the scene may end (hero.ride_off), or it always takes him with it (carries_off), he rides it on,
        off the top of the panel or a side, and the next scene comes on (Hero.offstage). Else he hops off before his head is at the panel's top
        (HEAD) or he's carried to a side (SIDE), or once it's gone."""
        h = self.hero
        if beetle is None or not beetle.carries:
            self.hop_off(beetle)
            return
        h.x = beetle.x + self.dx
        h.lift = beetle.lift + beetle.height
        at_top = h.lift + art_height(h.look.stand) + HEAD >= GROUND_Y
        if at_top or h.mid < SIDE or h.mid > W - SIDE:
            if h.ride_off or self.off_panel or beetle.carries_off:
                self.off_panel, h.exit_dir = True, beetle.dir  # (on from the other side next)
            else:
                self.hop_off(beetle)

    @property
    def crossing(self):
        """Walking along its back."""
        return self.hero.state == "ride" and self.over

    def cross(self, dt, beetle):
        """Over it: along its back at a walk, the way it's come, as it goes on under him, and down
        off its end, behind it."""
        h, back = self.hero, -beetle.dir
        h.face(back, skid=False)
        x = beetle.x + self.dx + back * h.tune.WALK_SPEED * dt
        h.x = clamp(x, STAND_MIN, STAND_MAX)
        self.dx, h.lift = h.x - beetle.x, beetle.lift + beetle.height
        if edge_gap(h.x, beetle.x, beetle.frame.w) >= -FEET:
            self.hop_off(beetle)

    def hop_off(self, beetle):
        """A small hop back the way it's come, as it goes on past him (the panel's speeds don't get
        him clear of its side in one drop, so he keeps on back from it once down, till he is:
        come_down). Within his walk, never over a gap."""
        h = self.hero
        back = -beetle.dir if beetle is not None else -h.dir
        if beetle is not None:
            beetle.release()
        h.state, h.air_t, self.top = "unride", 0.0, h.lift
        self.time = air_time(HOP, h.tune.JUMP_GRAVITY, h.lift)
        self.leaving = beetle
        h.hop_vx = back * (h.tune.RUN_SPEED if h.can("run") else h.tune.WALK_SPEED)
        h.hop_lo, h.hop_hi = h.walk_span()

    def come_down(self, dt):
        """Down onto the floor, then on back from it at the same pace till he's clear of its side (or
        it's gone). Touching it while he does is no harm (Beetle.touch_ok)."""
        h, beetle = self.hero, self.leaving
        h.air_t += dt
        h.x = clamp(h.x + h.hop_vx * dt, h.hop_lo, h.hop_hi)
        h.lift = max(0.0, self.top + flight(h.air_t, HOP, h.tune.JUMP_GRAVITY))
        clear = beetle is None or beetle.gone or edge_gap(h.x, beetle.x, beetle.frame.w) >= 0
        if h.air_t >= self.time and clear:
            h.state, h.lift, h.timer, h.hop_vx = "idle", 0.0, random.uniform(0.5, 1.5), 0.0
            self.leaving = None
