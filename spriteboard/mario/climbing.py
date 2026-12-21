"""The hero on a net: one that's all there is, edge to edge, with nothing but net Koopas
(NetHero), or one behind a floor, that he gets on and off (FenceHero).

He climbs on our side of it or behind it. As in the game, only what's on his own side can touch
him: he stomps a Koopa there by having his feet at its head. A punch goes through the net: it
knocks off a Koopa on the other side, and by the middle of a swivel door it swings that round
too, with him on it. Heights are his feet's, px over the ground line (below it too, where there's
no ground)."""

import math
import random

from ..scene import GROUND_Y, H, W, clamp
from . import dice
from .common import FPS, HERO_W, art_height
from .hero import Hero

BELOW = H - GROUND_Y  # rows under the ground line, all net here
DOOR = 40  # px square, the part of a swivel door that turns
# A punch swings the door, hit or miss, if he's less than this far (px) from its middle across,
# with his feet this far under it
DOOR_HALF = 12
DOOR_UNDER = (0, 24)
DOOR_OFF = 5  # ...and at least, so he's seen going round with it
TURN_FRAMES = 31  # the game's, a half turn of the door
# what he shows as he goes round: the last of those frames for each of his turning poses
TURN_POSES = ((4, 0), (12, 1), (20, 2), (24, 3), (TURN_FRAMES, 4))
SWING_CHANCE = 0.35  # how often, with a door in reach and nothing about, he swings it
# The game's boxes. A stomp: his feet this far under the top of a Koopa, and their x's this far
# apart, as long as he isn't climbing up. He needn't jump, and doesn't bounce.
STOMP_DOWN = (3, 15)
STOMP_ACROSS = 12
# A punch: how far right of him a Koopa may be, and how far its feet over his. Which way it
# reaches further goes by his side of the net, not by how he faces.
PUNCH_ACROSS = {"away": (-8, 24), "towards": (-24, 8)}
PUNCH_UP = (-15, 22)
# With a floor: how often he gets on the net rather than take a stroll, and for a net Koopa
GET_ON_CHANCE = 0.35
KOOPA_CHANCE = 0.65
STAYS = (8, 16)  # s on it, if nothing comes
SEEN = 8  # px of a Koopa in view before he goes for it
WAYS = {"left": (-1, 0), "right": (1, 0), "up": (0, 1), "down": (0, -1)}


class NetHero(Hero):
    on_net = True

    def __init__(self, look, stage, heading=1, tune=None):
        super().__init__(look, stage.lo, stage.hi, heading, tune)
        left, right, low, high = stage.climb or stage.fence
        self.tall = art_height(look.climb["away"][0])
        # where he can climb to: on the net, and all of him in view
        self.across = (max(left, 0), min(right + 1, W) - HERO_W)
        self.up_down = self._room(low, high)
        self.open_ways = [
            way
            for way, there in (
                ("left", left <= 0),
                ("right", right >= W - 1),
                ("up", high >= GROUND_Y),
                ("down", low <= -BELOW),
            )
            if there
        ]
        self.door = self._door_in_reach(stage)
        self.far_side = dice.chance("the net's far side", 0.5)
        self.aims = None  # (the Koopa he's after, px across and down from it he goes for it at)
        self.gap = math.inf  # px he was last off where he means to punch it from
        self.until = None  # s till the minute's Koopa should be knocked off (the scene says)
        self.stepped = 0.0  # s he's been climbing, for his hands and feet
        self.to_swing = False  # he's on his way to the door, to swing it
        self.off = 0.0  # px from the door's middle as it started to turn
        self.to = self._somewhere()
        self._come_on(heading)

    def _room(self, low, high):
        return max(low, -BELOW), min(high, GROUND_Y) - self.tall

    def _door_in_reach(self, stage):
        """The middle of the swivel door he can swing here, (x, px over the ground), or None."""
        for x, top, _ in stage.net_doors:
            mid_x, mid = x + DOOR / 2, GROUND_Y - top - DOOR / 2
            lo, hi = (v + HERO_W / 2 for v in self.across)
            feet = mid - self.tall / 2
            if lo <= mid_x <= hi and self.up_down[0] - 6 <= feet <= self.up_down[1] + 6:
                return mid_x, mid
        return None

    def _come_on(self, heading):
        way = "left" if heading > 0 else "right"
        if way not in self.open_ways or random.random() < 0.3:
            way = random.choice(self.open_ways)
        dx, dy = WAYS[way]
        self.x, self.lift = self.to
        if dx:
            self.x = -float(HERO_W) if dx < 0 else float(W)
        else:
            self.lift = float(GROUND_Y) if dy > 0 else -float(BELOW + self.tall)
        self.state = "enter"

    def settle(self):
        self.x, self.lift = self.to
        self.state, self.timer = "idle", 2.0

    def _somewhere(self):
        return random.uniform(*self.across), random.uniform(*self.up_down)

    # --- what he's doing, as the scene asks ---

    @property
    def side(self):
        return "towards" if self.far_side else "away"

    @property
    def can_swing(self):
        """Free to act, and where he can swing the door at once."""
        return (
            not self.busy
            and self.door is not None
            and DOOR_OFF <= abs(self.mid - self.door[0]) <= DOOR_HALF
        )

    @property
    def _door_here(self):
        """Whether a punch from here swings the door."""
        if self.door is None:
            return False
        under = self.door[1] - self.lift
        return abs(self.mid - self.door[0]) < DOOR_HALF and DOOR_UNDER[0] < under < DOOR_UNDER[1]

    @property
    def offstage(self):
        return self.state == "exit" and (
            not -HERO_W - 1 <= self.x <= W + 1
            or not -BELOW - self.tall - 1 <= self.lift <= GROUND_Y + 1
        )

    @property
    def door_turn(self):
        """Which picture of the swivel door shows: 0 (shut) to 8 (edge on), and back."""
        if self.state != "swing":
            return None
        left = int((TURN_FRAMES - self._turned) / 2)
        return min(left, 16 - left)

    @property
    def _turned(self):
        """Frames of the game into the door's turn."""
        return self.exit_t * FPS

    # --- a frame of him ---

    def update(self, dt, enemy, leaving):
        self._count_down(dt)
        self.moved = False
        event = self._CLIMBING[self.state](self, dt, enemy, leaving)
        if self.moved:
            self.stepped += dt
        return event

    def _climb(self, dt, to):
        """Towards (x, lift), as the crow flies; True once there."""
        dx, dy = to[0] - self.x, to[1] - self.lift
        step = self.tune.CLIMB_SPEED * dt
        # (the game has one speed each way, so a slant is quicker)
        self.x += clamp(dx, -step, step)
        self.lift += clamp(dy, -step, step)
        self.moved = bool(dx or dy)
        if abs(dx) > 0.5:
            self.dir = 1 if dx > 0 else -1
        return abs(dx) <= step and abs(dy) <= step

    def _enter(self, dt, enemy, leaving):
        if self._climb(dt, self.to):
            self._rest(0.5, 2)

    def _rest(self, least, most):
        self.state, self.timer = "idle", random.uniform(least, most)

    def _free(self, dt, enemy, leaving):
        if enemy is not None and enemy.on_net and enemy.state == "path":
            return self._deal_with(dt, enemy)
        if self.hold:
            self.state = "idle"
        elif leaving and enemy is None:
            self._head_off()
        elif self.state == "walk":
            if self._climb(dt, self.to):
                if self.to_swing:
                    self._punch(1 if self.door[0] > self.mid else -1)
                else:
                    self._rest(1, 3)
        elif self.timer <= 0:
            self.state, self.to_swing, self.to = "walk", False, self._somewhere()
            if self.door and not self.hurry and dice.chance("swings the door", SWING_CHANCE):
                self.to_swing, self.to = True, self._by_the_door()
        return None

    def _by_the_door(self):
        """The nearest place he can swing it from."""
        mid, high = self.door
        off = self.mid - mid
        off = math.copysign(clamp(abs(off), DOOR_OFF + 1, DOOR_HALF - 2), off or 1)
        return mid + off - HERO_W / 2, clamp(high - self.tall / 2, *self.up_down)

    def _head_off(self):
        way = random.choice(self.open_ways)
        dx, dy = WAYS[way]
        self.exit_dir = dx or random.choice((-1, 1))
        self.to = (self.x + dx * 2 * W, self.lift + dy * 2 * H)
        self.state = "exit"

    def _exit(self, dt, enemy, leaving):
        self._climb(dt, self.to)

    # --- a Koopa, and the door ---

    def over(self, e):
        """Whether his feet are where they'd stomp it, if it's on his side."""
        return STOMP_DOWN[0] <= e.lift + e.height - self.lift <= STOMP_DOWN[1]

    def _deal_with(self, dt, e):
        in_view = min(e.x + e.frame.w, W) - max(e.x, 0)
        if self.aims is None or self.aims[0] is not e:
            lo, hi = PUNCH_ACROSS[self.side]
            self.aims = e, random.uniform(lo + 2, hi - 4), random.uniform(6, 13)
            self.gap = math.inf
        if e.behind != self.far_side:
            return self._go_punch(dt, e, in_view)
        if not e.by_the_door:
            return self._go_stomp(dt, e, in_view)
        if self._climb(dt, self._by_the_door()) and in_view > 0:
            self._punch(1 if self.door[0] > self.mid else -1)
        return None

    def _where(self, e):
        """Its x when he's to get it: at the minute, if it's timed."""
        return e.path(e.t + max(self.until or 0.0, 0.0))[0]

    @property
    def _too_soon(self):
        return self.until is not None and self.until > 0

    def _go_punch(self, dt, e, in_view):
        lift = clamp(self.lift, e.lift - PUNCH_UP[1] + 4, e.lift - PUNCH_UP[0] - 4)
        x = clamp(self._where(e) - self.aims[1], *self.across)
        if self.until is not None or in_view >= SEEN:
            self._climb(dt, (x, clamp(lift, *self.up_down)))
        closing, self.gap = abs(self.x - x) < self.gap - 0.01, abs(self.x - x)
        lo, hi = PUNCH_ACROSS[self.side]
        reached = lo <= e.x - self.x <= hi and PUNCH_UP[0] <= e.lift - self.lift <= PUNCH_UP[1]
        if not reached or self._too_soon or in_view < SEEN:
            return None
        if self.until is None and closing and self.gap > 2:
            return None  # (in reach, but he means to get nearer, and can)
        self._punch(1 if e.x > self.x else -1)
        return "stomp"

    def _go_stomp(self, dt, e, in_view):
        """To its head's height, keeping off till he's there, then at it."""
        lift = clamp(e.lift + e.height - self.aims[2], *self.up_down)
        if abs(lift - self.lift) > 1:
            x = self.across[0] if e.x > self.x else self.across[1]
        elif self.until is not None:
            x = clamp(self._where(e) + e.dir * STOMP_ACROSS, *self.across)
        else:
            x = clamp(e.x, *self.across) if in_view >= SEEN else self.x
        was = self.lift
        self._climb(dt, (x, lift))
        if self._too_soon or self.lift > was or not self.over(e):
            return None
        if abs(e.x - self.x) > STOMP_ACROSS:
            return None
        self._rest(0.8, 2)
        return "stomp"

    def _punch(self, way):
        self.state, self.dir = "punch", way
        self.timer = self.tune.PUNCH_POSE

    def _punching(self, dt, enemy, leaving):
        if self.timer > 0:
            return
        if self._door_here:
            self.state, self.exit_t = "swing", 0.0
            self.off = self.mid - self.door[0]
            self.dir = 1 if self.off < 0 else -1
            self.was_far = self.far_side
        else:
            self._rest(0.8, 2)

    def _swinging(self, dt, enemy, leaving):
        """Round on the door, to the same place on its other side: across its middle, beside it
        as it's edge on."""
        self.exit_t += dt
        f = min(self._turned / TURN_FRAMES, 1.0)
        out = self.off * math.cos(math.pi * f) - self.dir * 5 * math.sin(math.pi * f)
        self.x = self.door[0] + out - HERO_W / 2
        self.far_side = self.was_far != (f >= 0.5)
        self.aims = None  # (he reaches the other way from there)
        if f >= 1:
            self._rest(0.3, 1)

    _CLIMBING = {
        "enter": _enter,
        "idle": _free,
        "walk": _free,
        "punch": _punching,
        "swing": _swinging,
        "exit": _exit,
    }

    # --- how he's drawn ---

    @property
    def frame(self):
        look = self.look
        if self.state == "swing" and look.climb_turn:
            turned = self._turned if not self.was_far else TURN_FRAMES - self._turned
            return look.climb_turn[next((p for end, p in TURN_POSES if turned < end), -1)]
        if self.state == "punch" and self.side in look.climb_punch:
            return look.climb_punch[self.side]
        steps = look.climb.get(self.side) or [look.stand]
        return steps[int(self.stepped / self.tune.CLIMB_STEP) % len(steps)]

    @property
    def flipped(self):
        # (climbing, he's drawn both ways round already: turning him too would undo it)
        return self.state in ("punch", "swing") and self.dir < 0


class FenceHero(NetHero):
    """With a floor, and a net behind him that he can get on: on foot (as a Hero) till he does.
    He climbs on our side of it."""

    on_net = False

    def __init__(self, look, stage, heading=1, tune=None):
        super().__init__(look, stage, heading, tune)
        self.far_side = False
        self.called_down = False  # something's to come that he can't meet up there
        self.stays = 0.0  # s more he'll be on it

    def _come_on(self, heading):
        """(on foot: as Hero has it)"""

    def _door_in_reach(self, stage):
        """(none: round one, he'd come down behind the net)"""

    def _room(self, low, high):
        # (on a 32 px panel the top of his cap is out of view)
        return low, max(min(high, GROUND_Y) - self.tall, low + 1)

    def settle(self):
        Hero.settle(self)

    @property
    def offstage(self):
        return NetHero.offstage.fget(self) if self.on_net else Hero.offstage.fget(self)

    @property
    def busy(self):
        return super().busy or (self.on_net and (self.hurry or self.called_down))

    def climb_on(self):
        self.on_net, self.called_down = True, False
        self.ducking = self.looking = False
        self.skid = self.vx = 0.0
        self.stays = random.uniform(*STAYS)
        self.state, self.to_swing, self.to = "walk", False, self._somewhere()

    def climb_down(self):
        self.called_down = True

    def update(self, dt, enemy, leaving):
        if self.on_net:
            self.stays -= dt
            return super().update(dt, enemy, leaving)
        if (
            self.may_climb
            and self.state == "idle"
            and self.timer <= dt
            and dice.chance("gets on the fence", GET_ON_CHANCE)
        ):
            self.climb_on()
            return None
        return Hero.update(self, dt, enemy, leaving)

    def _free(self, dt, enemy, leaving):
        done = self.hurry or self.called_down or (self.stays <= 0 and not leaving)
        if (done or enemy) and not (enemy and enemy.on_net):
            self.state = "down"
            return None
        return super()._free(dt, enemy, leaving)

    def _down(self, dt, enemy, leaving):
        if self._climb(dt, (self.x, 0.0)):
            self.on_net = False
            self._land(random.uniform(0.5, 1.5))

    _CLIMBING = {**NetHero._CLIMBING, "idle": _free, "walk": _free, "down": _down}
