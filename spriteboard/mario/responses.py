"""What the hero does about each enemy. On the ground and free to act, he asks the enemy what
to do (Enemy.response, the name of one of Responses' ways) and does it."""

import math
import random

from ..scene import W, clamp
from . import dice
from .bass_jump import BassJump
from .common import (
    HERO_W,
    HOLD_OUT,
    KICK_REACH,
    SAFE_GAP,
    art_height,
    edge_gap,
    timed,
)
from .dodge import (
    ACT_WITHIN,
    HOPS,
    LATER,
    RUN_SHARE,
    ahead,
    choose,
    delayed,
    first_hit,
    first_touch,
    plans,
    run_distance,
)
from .settings import settings_of
from .tracks import BOUNCE_EXTRA

HURDLE_H = 30  # how high (plus CLEARANCE) the hero jumps to clear one
CARRY_TIME = 4.0  # s at least a shell must have before it wakes for him to pick it up
FALL_CLEAR = 8  # px back from a gap he stands to let something walk into it
BLAST_CLEAR = 3  # px more he keeps out of a lit Bob-omb's blast than its reach

# How each way (Responses.<way>) reads in the studio's replay; a missing one reads as its
# docstring's first sentence
WAYS = {
    "go_for": "It's on foot: he lets it come in a way, then heads for it and jumps on it",
    "time_jump": "It's flying at him: he stands and times a jump onto it, or clean over it",
    "past_track": "It's riding a track: he stands and watches, and ducks, hops it or spins off it as it passes",
    "stop_shell": "Its shell's coming back at him: he times a stomp onto it, to stop it",
    "bounce_disco": "A flashing shell's chasing him: a stomp only bounces him off it, so he times one "
    "onto it each time it comes at him, and after a couple he runs from it, to the next scene",
    "kick_shell": "A shell: he goes and kicks it",
    "carry": "He carries it a way, then lets go of it, which kicks it",
    "watch_it": "He stands and watches it",
    "watch_pass": "It's passing by: he stands still and watches it go",
    "watch_catch": "He waits while it catches the shell",
    "let_back_in": "The Koopa out of its shell: he lets it get back in (or, if it's near, keeps clear of it)",
    "dodge": "It throws things at him: he keeps his distance, and gets out of their way",
    "minute": "It's timed to the minute: he waits for it, and the scene says when to jump, "
    "so he lands on it as the minute changes",
    "run_away": "There's no beating it: he watches it come, then turns and runs off the other way, "
    "to the next scene",
    "run_into": "He has the star: he runs into it",
    "meet_lunge": "A Boss Bass leaping out of the water at him: he gets out of its way, or times a jump to come "
    "down on its head",
    "flee_bass": "The water's up and a Boss Bass is swimming at him from the side to swallow him: he hops over it, "
    "or up out of the water (swimming, he can't stomp it)",
}


def speed_ref(e):
    """The enemy's own setting for its speed, if it has one (for a note)."""
    keys = settings_of(type(e))
    return next((("setting", k) for k in ("speed", "fly_speed", "walk_speed") if k in keys), None)


class _Box:
    """Something to meet, for dodge.first_hit: box(t) as it'll be t s from now."""

    def __init__(self, box):
        self.box = box


class Responses:
    """His ways of dealing with an enemy, each named as Enemy.response names it."""

    def __init__(self, hero):
        self.hero = hero
        self.way = None
        self.prey = None
        self.hunt_run = False
        self.hunt_v = 0.0
        self.dodge_to = None
        self.dodge_run = False
        self.dodge_v = 0.0
        self.dodge_duck = False
        self.picks_up = None  # [the shell, whether he'll carry it]
        self.hold_t = 0.0  # s he's had hold of it
        self.carry_to, self.carry_dir = 0.0, 1  # where he lets go of it, and the way there
        self.turn_t = 0.0  # s left of turning round with it

    def _say_way(self, way):
        """A note when the way he's dealing with it changes."""
        h = self.hero
        if way == self.way:
            return
        self.way = way
        text = WAYS.get(way)
        if text is None and way:
            doc = (getattr(type(self), way).__doc__ or way).strip()
            text = " ".join(doc.split("\n\n")[0].split()).split(". ")[0].rstrip(".")
        if text:
            h.note(text)

    def _find_prey(self, enemy):
        """With the star: the nearest thing about on foot for him to run into; or, failing that,
        the enemy wherever it is, to leap or run into (Enemy.star_target)."""
        h = self.hero
        cands = [o for o in h.others if o.star_prey(current=False)]
        if enemy and enemy.star_prey():
            cands.append(enemy)
        near = min(cands, key=lambda e: abs(e.x + e.frame.w / 2 - h.x - 8), default=None)
        if near is None and enemy and enemy.star_target():
            return enemy
        return near

    def star_touch(self, enemy, airborne=False):
        """With the star: whether he's touching it now (and it's done for). airborne: only if he's
        in the air."""
        h = self.hero
        if h.star <= 0 or enemy is None or (airborne and not h.airborne):
            return False
        if not (enemy.star_target() or enemy.star_prey()):
            return False
        # as dodge.first_hit has him touch it (a stomp's come down on its top: as touching)
        here = (h.x, h.lift, art_height(h.look.stand))
        if first_hit(lambda t: here, [_Box(enemy.star_box)], 0.0) == 0.0:
            self.prey = enemy
            return True
        return False

    def _shots_coming(self, e):
        """Something e threw (a bone, magic) is still to pass over him (or just has)."""
        h = self.hero
        mid = h.mid
        return any((mid - sx) * sd > -14 and -12 < sx < W + 12 for sx, slift, sd, age in e.shots)

    def act(self, dt, enemy, leaving):
        """Deal with it, or, with nothing to do about one, get on (Hero.get_on). Returns 'stomp',
        'kick', 'star', 'starkill' or None."""
        h = self.hero
        todo = enemy.response(h) if enemy else None
        if todo not in ("dodge", "meet_lunge", "flee_bass"):
            self.dodge_to, self.dodge_run = None, False
        if h.notes is not None:
            if todo in ("fetch", "meet_star"):
                self._say_way(todo)
            elif h.star > 0 and self._find_prey(enemy):
                self._say_way("run_into")
            elif timed(enemy):
                self._say_way("minute")
            else:
                self._say_way(todo)
        if todo in ("fetch", "meet_star"):
            return getattr(self, todo)(dt, enemy)
        if h.star > 0 and self._find_prey(enemy):
            return self.run_into(dt, enemy)
        if todo == "dodge" and self._need_room():
            return None
        if (
            todo in ("go_for", "kick_shell", "stop_shell")
            and not timed(enemy)  # (planned from where he is)
            and self._cross_to(enemy)
        ):
            return None
        if timed(enemy):
            # Timed to the minute: wait for it (time_stomp says when to jump); go to meet it if it
            # stays put out of reach or runs late.
            toward = 1 if enemy.x > h.x else -1
            h.face(toward)
            if (
                (enemy.still and not h.in_reach(enemy)) or enemy.late
            ) and h.stand_min < h.x + toward < h.stand_max:
                h.state = "hunt"
                h.walk(dt, h.tune.WALK_SPEED)
            else:
                h.state = "watch"
            return None
        if todo:
            return getattr(self, todo)(dt, enemy)
        h.get_on(dt, leaving)
        return None

    def fetch(self, dt, enemy):
        """A 1-up: go and get it (or, timed to the hour, wait for it to arrive)."""
        h = self.hero
        h.face(1 if enemy.x > h.x else -1)
        if h.hold or enemy.sync_at:
            h.state = "watch"
        else:
            h.state = "hunt"
            h.walk(dt, h.tune.WALK_SPEED)

    def meet_star(self, dt, enemy):
        """The star bouncing in: go and meet it (or, coming his way, wait for it)."""
        h = self.hero
        gap = enemy.x - h.x
        h.face(1 if gap > 0 else -1, skid=False)
        if abs(gap) < 12 and enemy.lift < art_height(h.look.stand):
            h.state = "idle"
            return "star"
        if gap * enemy.dir < 0 and abs(gap) < 30:
            h.state = "watch"
        else:
            h.state = "hunt"
            h.walk(dt, h.tune.WALK_SPEED)

    def run_into(self, dt, enemy):
        """With the star: run straight into it, and it's done for."""
        h = self.hero
        prey = self._find_prey(enemy)
        if not prey.star_prey(current=prey is enemy):
            return self.leap_into(dt, prey)
        h.face(1 if prey.x + prey.frame.w / 2 > h.mid else -1, skid=False)
        if edge_gap(h.x, prey.x, prey.frame.w) < -2:
            if not prey.star_touchable:
                h.state = "watch"
                return None
            self.prey, h.state = prey, "hunt"
            return "starkill"
        h.state = "hunt"
        h.walk(dt, h.tune.STAR_RUN)

    def leap_into(self, dt, prey):
        """With the star, something in the air or passing by: of standing, ducking, stepping,
        running or hopping (dodge.plans), the way that meets it soonest; it's done for as he
        touches it (star_touch). Out of reach, he watches it."""
        h = self.hero
        h.face(1 if prey.x + prey.frame.w / 2 > h.mid else -1, skid=False)
        if self.star_touch(prey):
            h.state = "hunt"
            return "starkill"
        coming = list(ahead([_Box(prey.star_box)]))
        ways = [(first_touch(how, coming), n, name) for n, (name, how) in enumerate(plans(h))]
        # on his feet if that meets it at all (it comes to him, or he runs to it); else a hop
        on_foot = [w for w in ways if w[2] in ("stand", "duck") or w[2][0] in ("step", "run")]
        t, _, name = min(
            [w for w in on_foot if w[0] < math.inf] or ways, default=(math.inf, 0, None)
        )
        if t == math.inf or name in ("stand", "duck"):
            h.state = "watch"
            return None
        if name[0] in ("step", "run"):
            h.state, h.dir = "hunt", 1 if name[1] > h.x else -1
            h.walk(dt, h.tune.STAR_RUN)
            return None
        h.jump_over(name[1], h.drift(name[1], name[2]))
        h.note(
            f"Has the star: hops {name[1]:.0f} px to meet it {t:.2f} s from now, of standing, "
            f"stepping, running or hopping, the way that reaches it soonest",
            ("tune", "JUMP_GRAVITY"),
        )
        return None

    def _side_clear(self, top, w, speed, extra=0):
        """How far off (middle to middle) something w wide, its top `top` px up, coming at him at
        `speed` must still be when he takes off to come down on it, so it's not into his side
        before he's up over its head. A slow one (a Swooper) needs him off well before; a fast
        one (a Bullet Bill) gets under him anyway."""
        h = self.hero
        return (w + HERO_W) / 2 + speed * h.jump_of(top + h.clearance + extra).rise_time(top) + 1

    def _note_onto(self, gap, speed, contact, side, top, w, extra, e, slack=0):
        """Why he's taken off now to come down on something coming at him."""
        h = self.hero
        if h.notes is None:
            return
        refs = (speed_ref(e), ("tune", "JUMP_GRAVITY"), ("tune", "CLEARANCE"))
        t_up = h.jump_of(top + h.clearance + extra).rise_time(top)
        if speed * contact + slack >= side:
            h.note(
                f"Takes off: it's {gap:.0f} px off (middle to middle), and coming at {speed:.0f} px/s it "
                f"covers that in the {contact:.2f} s his jump takes to come down on its top, "
                f"{top:.0f} px up",
                *refs,
            )
        else:
            h.note(
                f"Takes off: it's {gap:.0f} px off (middle to middle). At {speed:.0f} px/s it's slow, so he "
                f"goes while it's still clear of his side: {(w + HERO_W) / 2:.0f} px for half of it and half "
                f"of him, and {speed * t_up:.0f} px more for the {t_up:.2f} s till he's up over its head. He "
                f"steers in onto it in the air",
                *refs,
            )

    def _passes_under(self, top, over, w, speed):
        """Whether something w wide, its top `top` px up, coming at `speed`, gets all the way
        under him while a jump `over` px up has him up over it."""
        h = self.hero
        peak = over + h.clearance
        if top >= peak:
            return False
        jump = h.jump_of(peak)
        above = jump.land_time(top) - jump.rise_time(top)
        return speed * above >= w + HERO_W

    def stop_shell(self, dt, enemy):
        """A shell kicked back at him (by a blue Koopa): time a stomp onto it, which stops it."""
        h = self.hero
        gap = abs(enemy.x - h.x)
        h.face(1 if enemy.x > h.x else -1, skid=False)
        h.state = "watch"
        speed = abs(enemy.v)
        # px higher or lower than his usual jump over a head
        extra = enemy.jump_over_top - h.clearance if enemy.jump_over_top is not None else 0
        contact = h.contact_time(enemy.height, h.clearance + extra)
        side = self._side_clear(enemy.height, enemy.frame.w, speed, extra)
        if gap <= max(speed * contact + 10, side):
            h.jump_onto(enemy.height, extra)
            self._note_onto(
                gap, speed, contact, side, enemy.height, enemy.frame.w, extra, enemy, slack=10
            )

    def bounce_disco(self, dt, shell):
        """A flashing shell chasing him (SMW: a yellow Koopa back in its shell): a stomp only
        bounces him off it, so each time it comes at him he times one onto it; after a couple,
        once a run would get him off the panel before it could catch him, he runs off the other
        way, to the next scene."""
        h = self.hero
        side = 1 if shell.x > h.x else -1
        run = h.run_from(shell)
        if shell.bounced >= shell.setting("disco_bounces") and not shell.catches(
            lambda t: h.x - side * run(t)
        ):
            h.state, h.exit_dir = "exit", -side
            h.face(-side)
            h.note(
                f"Runs from it, off the other side to the next scene: he's bounced off it "
                f"{shell.bounced} times, and nothing but the star stops it",
                ("setting", "disco_bounces"),
                ("tune", "RUN_SPEED"),
            )
            return None
        if (shell.x + 8 - (h.x + 8)) * shell.v < 0:
            return self.stop_shell(dt, shell)
        h.state = "watch"
        h.face(side, skid=False)
        return None

    def time_jump(self, dt, bullet):
        """A Bullet Bill: stand and time a jump onto it, or clean over it. (Or a Grinder rolling
        along its line: spin-bounce off it, or jump clean over.)"""
        h = self.hero
        speed, w = abs(bullet.v), bullet.frame.w
        gap = abs(bullet.x + w / 2 - h.mid)
        coming = (bullet.x + w / 2 - h.mid) * bullet.dir < 0
        h.face(1 if bullet.x > h.x else -1, skid=False)
        h.state = "watch"
        top = bullet.lift + bullet.height
        grinder = bullet.rolls_on
        over = max(HURDLE_H, top + 12) if grinder else HURDLE_H
        plan = bullet.plan
        if plan != "stomp" and not self._passes_under(top, over, w, speed):
            plan = "stomp"  # too slow to get under him in a jump (a Swooper)
        if coming and plan == "stomp":
            extra = BOUNCE_EXTRA if grinder else 0  # well up, so it rolls in under him
            contact = h.contact_time(top, h.clearance + extra)
            side = self._side_clear(top, w, speed, extra)
            if gap <= max(speed * contact, side):
                h.jump_onto(top, extra, spin=grinder and h.can("spin"))
                if plan != bullet.plan:
                    h.note(
                        f"It was to be jumped clean over, but at {speed:.0f} px/s it would take "
                        f"{(w + HERO_W) / speed:.1f} s to pass under him, longer than any jump keeps him "
                        f"up: he stomps it instead",
                        speed_ref(bullet),
                        ("tune", "JUMP_GRAVITY"),
                    )
                self._note_onto(gap, speed, contact, side, top, w, extra, bullet)
        else:
            if coming and gap <= speed * h.jump_of(over + h.clearance).peak_time:
                h.jump_over(over)
                h.note(
                    f"Jumps clean over it: it's {gap:.0f} px off (middle to middle), and at {speed:.0f} px/s "
                    f"it gets under him in the {h.jump_of(over + h.clearance).peak_time:.2f} s his jump, "
                    f"{over + h.clearance:.0f} px up, takes to peak",
                    speed_ref(bullet),
                    ("tune", "JUMP_GRAVITY"),
                    ("tune", "CLEARANCE"),
                )

    def past_track(self, dt, saw):
        """Something riding a track (tracks.py): he watches it, and ducks, hops or spin-bounces off
        it when it was settled that he would, before it came."""
        h = self.hero
        h.state = "watch"
        h.face(1 if saw.x + saw.frame.w / 2 > h.mid else -1, skid=False)
        if not saw.way or saw.t < saw.way[0][0]:
            return
        _, what, up = saw.way[0]
        if what == "duck":  # (up: till when)
            self.dodge_duck = saw.t < up
            return
        saw.way = saw.way[1:]
        if what == "over":
            h.jump_over(up)
            h.note(
                f"Hops it, {up:.0f} px up: the lowest hop that's clear of it as it goes along its track",
                speed_ref(saw),
                ("tune", "JUMP_GRAVITY"),
            )
        else:
            saw.met = True
            h.jump_onto(up, BOUNCE_EXTRA, spin=True)
            h.note(
                f"Spin-jumps to come down on it as its track brings it under him, {up:.0f} px up",
                speed_ref(saw),
                ("tune", "JUMP_GRAVITY"),
            )

    def watch(self, dt, enemy):
        """Stand still till it's done (Bowser's fireballs raining down either side of him)."""
        h = self.hero
        h.state = "watch"

    def watch_facing(self, dt, enemy):
        """Watch it, facing its middle (a Koopaling coming up out of its pipe, taunting him...)."""
        h = self.hero
        h.state = "watch"
        h.face(1 if enemy.x + enemy.frame.w / 2 > h.mid else -1, skid=False)

    def watch_it(self, dt, enemy):
        """Watch it do its thing, and hop what it throws along the ground (a Rocky
        Wrench's wrench): the lowest hop that's clear of it all the way over, straight up
        or on at his walk towards it (the time it's under him, his feet above it)."""
        h = self.hero
        zone = enemy.blast
        if zone is not None:
            # a lit Bob-omb: out of its blast first (his body, 2..14 px of him, clear of it)
            lo, hi = h.stand_span
            spots = [
                x for x in (zone[0] - 14 - BLAST_CLEAR, zone[1] - 2 + BLAST_CLEAR) if lo <= x <= hi
            ]
            if h.x + 14 + BLAST_CLEAR > zone[0] and h.x + 2 - BLAST_CLEAR < zone[1]:
                to = (
                    min(spots, key=lambda x: abs(x - h.x))
                    if spots
                    else (
                        lo
                        if abs(lo - (zone[0] + zone[1]) / 2) > abs(hi - (zone[0] + zone[1]) / 2)
                        else hi
                    )
                )
                if abs(to - h.x) > 0.5:
                    h.state = "hunt"
                    h.face(1 if to > h.x else -1, skid=False)
                    h.walk(dt, h.tune.RUN_SPEED if h.can("run") else h.tune.WALK_SPEED)
                    return
        h.state = "watch"
        h.face(1 if enemy.x > h.x else -1, skid=False)
        thrown = enemy.wrench_threat
        if thrown is None:
            return
        threats, stand = [thrown], art_height(h.look.stand)
        if first_hit(lambda t: (h.x, 0.0, stand), threats) > ACT_WITHIN:
            return
        lo, hi = h.hop_span
        toward = -1 if thrown.vx > 0 else 1
        hops = []
        for over in HOPS:
            jump = h.jump_of(over + h.clearance)
            for d in (0, toward):
                dx = d * h.tune.WALK_SPEED * jump.time
                if not lo <= h.x + dx <= hi:
                    continue
                hops.append(
                    (
                        (over, d),
                        lambda t, jump=jump, dx=dx: (
                            h.x + dx * min(t / jump.time, 1.0),
                            jump.lift_at(t) if t < jump.time else 0.0,
                            stand,
                        ),
                    )
                )

        def clears(how, wait=0.0):
            return first_hit(delayed(how, wait, h.x, stand), threats) == math.inf

        ok = [
            o
            for o in sorted(hops, key=lambda o: (o[0][0], o[0][1] != 0))
            if any(clears(o[1], w) for w in (0.0, *LATER))
        ]
        if not ok:
            (over, d), _ = max(hops, key=lambda o: first_hit(o[1], threats))
        else:
            (over, d), how = ok[0]
            if not clears(how):
                return
        h.jump_over(over, d * h.tune.WALK_SPEED)
        way = "straight up" if not d else "on at his walk, towards it"
        h.note(
            f"Hops what it threw: {over:.0f} px up, {way}, so his feet clear it as it passes under him",
            ("tune", "JUMP_GRAVITY"),
        )

    def watch_pass(self, dt, enemy):
        """Something passing by: stand still and watch it go (turning to it once he's
        noticed it: a Boo creeping up behind him, only once it's there)."""
        h = self.hero
        h.state = "watch"
        if enemy.hops_over:
            pass
        elif enemy.noticed:
            h.face(1 if enemy.x > h.x else -1)

    def run_away(self, dt, enemy):
        """Something there's no beating (a Mega Mole): he watches it come till it's near, then
        turns and runs off the side away from it, which ends the scene."""
        h = self.hero
        side = 1 if enemy.x + enemy.frame.w / 2 > h.mid else -1
        if not enemy.nears:
            h.state = "watch"
            h.face(side, skid=False)
            return
        h.state, h.exit_dir = "exit", -side
        h.face(-side)
        h.note(
            f"Runs away, off the other side to the next scene: it's "
            f"{edge_gap(h.x, enemy.x, enemy.frame.w):.0f} px off, and nothing he has beats it",
            ("setting", "near"),
            ("tune", "RUN_SPEED"),
        )

    def step_back(self, dt, enemy):
        """Step back from the heap of bones so it can get up and go."""
        h = self.hero
        gap = enemy.x - h.x
        if (
            edge_gap(h.x, enemy.x, enemy.frame.w) < SAFE_GAP + 4
            and h.stand_min < h.x - (1 if gap > 0 else -1) < h.stand_max
        ):
            h.state = "hunt"
            h.face(-1 if gap > 0 else 1, skid=False)
            h.walk(dt, h.tune.WALK_SPEED)
        else:
            h.state = "watch"
            h.face(1 if gap > 0 else -1, skid=False)

    def bump(self, dt, leaping):
        """Stand still; it comes up into the soles of his feet and that's that."""
        h = self.hero
        h.state = "watch"
        if leaping.lift + leaping.height >= h.lift and abs(leaping.x - h.x) < 10:
            h.state, h.air_t = "bump", 0.0
            return "stomp"

    def clear_spiny(self, dt, spiny):
        """A Spiny, with no spin jump (SMB3): as it comes in, he hops clean over it, taking
        the lowest hop that's clear of it now (drifting over it if he must, as a run
        does); until then, or if none is, he lets it by (dodge.py). Where it'd walk off into a
        gap, he gets over the gap first and lets it."""
        h = self.hero
        if self._let_it_fall(spiny):
            return None
        threats = spiny.threats()
        if first_hit(lambda t: (h.x, 0.0, art_height(h.look.stand)), threats) == math.inf:
            return self.dodge(dt, spiny)
        clear = [
            (name, how)
            for name, how in plans(h)
            if name[0] == "hop" and first_hit(how, threats) == math.inf
        ]
        if not clear:
            return self.dodge(dt, spiny)
        (_, over, dx), _ = min(clear, key=lambda o: (o[0][1], abs(o[0][2])))
        h.jump_over(over, h.drift(over, dx))
        h.note(
            f"Hops {over:.0f} px, drifting {abs(dx)} px {'towards' if dx * (1 if spiny.x > h.x else -1) > 0 else 'away from'} "
            f"it: a Spiny can't be landed on without a spin jump, so he hops clean over it",
            ("tune", "JUMP_GRAVITY"),
        )

    def _let_it_fall(self, walker):
        """If it's coming at him and there's a drop ahead of it, hop over that, out of its way.
        Whether he's off."""
        h, at, d = self.hero, walker.falls_at, walker.dir
        if at is None or h.airborne or (h.x - walker.x) * d <= 0:
            return False
        if h.stretch_at(walker.x + walker.frame.w / 2) != (h.lo, h.hi):
            return False  # it falls before it gets to him
        beyond = [s for s in h.reachable() if (s[0] - h.lo) * d > 0]
        if not beyond:
            return False
        lo, hi = h.stretch_stand(*min(beyond, key=lambda s: abs(s[0] - h.lo)))
        h.step_to(min(lo + FALL_CLEAR, hi) if d > 0 else max(hi - FALL_CLEAR, lo))
        h.note("It'll walk off into the gap: he hops over that, and lets it")
        return True

    def go_for(self, dt, walking):
        """Something on foot: let it come in a way, head for it, and jump on it from SAFE_GAP."""
        h = self.hero
        if walking.spec.get("spiky") and not h.can("spin"):
            # SMB3: no spin jump, and landing on a Spiny hurts him
            return self.clear_spiny(dt, walking)
        if (
            walking.spec.get("spiky")
            and edge_gap(h.x, walking.x, walking.frame.w) <= SAFE_GAP + 2
            and not h.stand_min <= h.behind(walking) <= h.stand_max
            and h.stand_min < h.x - (1 if walking.x > h.x else -1) < h.stand_max
        ):
            h.state = "hunt"
            h.face(-1 if walking.x > h.x else 1, skid=False)
            h.walk(dt, h.tune.WALK_SPEED)
        elif self._shots_coming(walking):
            # a bone or magic still on its way over him: wait (ducked) till it's past
            gap = walking.x - h.x
            away = -1 if gap > 0 else 1
            if (
                edge_gap(h.x, walking.x, walking.frame.w) < SAFE_GAP - 2
                and not walking.still
                and not h.ducking
                and h.stand_min < h.x + away < h.stand_max
            ):
                h.state = "hunt"
                h.face(away, skid=False)
                h.walk(dt, h.tune.WALK_SPEED)
            else:
                h.state = "watch"
                h.face(-away, skid=False)
        else:
            gap = walking.x - h.x
            h.face(1 if gap > 0 else -1)
            edge = edge_gap(h.x, walking.x, walking.frame.w)
            top = walking.top_max
            gap, *_, t_down = h.takeoff(top, walking.frame.w, h.approach(walking))
            lands = self._lands_on_floor(walking, t_down)
            if edge <= gap and (walking.turns_in < t_down or not lands):
                h.state = "watch"
            elif edge <= gap:
                h.jump_onto(top)
                h.gap_hop = lands == "across"
                h.pick_spin(walking)
                self.note_takeoff(edge, walking)
            elif walking.hover and not walking.still:
                # still flying in to hang: wait, however wide the panel
                h.state = "watch"
            elif walking.walked < walking.depth:
                h.state = "watch"
            elif (walking.x > h.x and h.x >= h.stand_max) or (
                walking.x < h.x and h.x <= h.stand_min
            ):
                # as far as he can stand: wait for it to come on
                h.state = "watch"
            else:
                if h.state != "hunt":
                    self.hunt_run = h.can("run") and random.random() < RUN_SHARE
                    self.hunt_v = h.tune.HUNT_SPEED
                h.state = "hunt"
                if self.hunt_run:
                    self.hunt_v = min(self.hunt_v + h.tune.RUN_ACCEL * dt, h.tune.RUN_SPEED)
                    h.running = True
                h.walk(dt, self.hunt_v if self.hunt_run else h.tune.HUNT_SPEED)

    def time_stomp(self, e, until):
        """The enemy timed to the minute, `until` s off: whether it'll be late (e.late: he goes to
        meet it) and how long till he takes off for it (e.t_off); and he takes off, when it's time."""
        h = self.hero
        e.late, e.t_off = False, None
        if e.state != "walk":
            return
        top = e.lift + e.height
        contact = h.contact_time(top)
        if not e.still:
            t_off = e.t_off = max(until - contact, 0.0)
            # on a belt he's carried along meanwhile: Hero.belt_drift
            gap = edge_gap(h.x + h.belt_drift(t_off), e.x + e.v * t_off, e.frame.w)
            e.late = gap > h.takeoff_gap(top, e.frame.w, h.approach(e)) + 1
        if h.state == "watch" and (e.still or not e.hover) and until <= contact and h.in_reach(e):
            lands = self._lands_on_floor(e, contact)
            if not lands:
                return
            h.jump_onto(top)
            h.gap_hop = lands == "across"
            h.pick_spin(e)
            self.note_takeoff(
                edge_gap(h.x, e.x, e.frame.w),
                e,
                first=f"Timed to the minute: takes off {until:.2f} s before it changes, "
                f"the time his jump takes to come down on it",
            )

    def note_takeoff(self, edge, e, first=None):
        """Why he's taken off for something on foot from here (first: how it starts, if it's not
        from how far off it is)."""
        h = self.hero
        if h.notes is None:
            return
        top = e.top_max
        _gap, middle, side, closing, t_up, t_down = h.takeoff(top, e.frame.w, h.approach(e))
        approach = h.approach(e)
        comes = (
            f"his run ({h.top_speed:.0f} px/s) and its walk at him ({approach:.0f} px/s)"
            if approach > 0.5
            else f"his run ({h.top_speed:.0f} px/s) less its walk away ({-approach:.0f} px/s)"
            if approach < -0.5
            else f"his run ({h.top_speed:.0f} px/s)"
        )
        if middle >= side:
            why = (
                f"{comes} close {closing:.0f} px/s between them, which in the {t_down:.2f} s till he's down on "
                f"its top, {top:.0f} px up, brings him in over its middle"
            )
        else:
            why = (
                f"no nearer, as {comes} close {closing:.0f} px/s between them, which would have him into its "
                f"side in the {t_up:.2f} s before he's up over its head"
            )
        first = first or f"Takes off {edge:.0f} px from it (edge to edge)"
        h.note(
            f"{first}: {why}",
            ("tune", "RUN_SPEED"),
            speed_ref(e),
            ("tune", "JUMP_GRAVITY"),
            ("tune", "CLEARANCE"),
        )

    def _need_room(self):
        """A thrower needs room to step out of the way: hop to a wider stretch if this one is short."""
        h = self.hero
        stands = h.stand_stretches()
        if not stands:
            return False
        widest = max(stands, key=lambda s: s[1] - s[0])
        if widest[1] - widest[0] <= h.stand_max - h.stand_min + 0.5:
            return False
        if h.stand_max - h.stand_min >= 32:
            return False
        h.step_to((widest[0] + widest[1]) / 2)
        return True

    def _cross_to(self, enemy):
        """If it's on another stretch he can reach, hop over to it."""
        h = self.hero
        if enemy is None or enemy.dropping or h.airborne:
            return False
        there = h.stretch_at(enemy.x + enemy.frame.w / 2)
        if there is None or there == (h.lo, h.hi) or there not in h.reachable():
            return False
        if enemy.hover is not None and not enemy.still:
            return False
        coming_in = enemy.walked < enemy.depth and enemy.state != "shell"
        if not enemy.still and (enemy.lift > 1 or coming_in):
            return False
        lo, hi = h.stretch_stand(*there)
        # the near end of that stretch, not on top of it
        to = lo if there[0] >= h.hi else hi
        if enemy.state != "shell":
            t = abs(to - h.x) / h.tune.WALK_SPEED
            if any(edge_gap(to, enemy.x + enemy.v * s, enemy.frame.w) < SAFE_GAP for s in (0.0, t)):
                return False  # no room beside it: he waits, and jumps the gap onto it
        h.step_to(to)
        return True

    def _lands_on_floor(self, enemy, t):
        """Whether, down on something on foot t s from now, he'd be over floor: "here", his own
        stretch; "across", another he can jump to; None, neither (it'll be over the edge by then)."""
        h = self.hero
        if len(h.stretches) < 2 or enemy.lift > 1:
            return "here"
        there = h.stretch_at(enemy.x + enemy.frame.w / 2 + enemy.v_over(t) * t)
        if there == (h.lo, h.hi):
            return "here"
        return "across" if there is not None and there in h.reachable() else None

    def dodge(self, dt, enemy, still=False):
        """Something throwing things at him (a Hammer Bro, Spike...): keep his distance from it,
        and get out of the way of what it throws (dodge.py: duck, step aside or hop, whichever
        keeps him clear of all of it, as late as still works)."""
        h = self.hero
        threats = enemy.threats()
        away = -1 if enemy.x + enemy.frame.w / 2 > h.mid else 1
        stand = art_height(h.look.stand)
        walk = h.tune.WALK_SPEED
        if self.dodge_to is not None:
            to, x0 = self.dodge_to, h.x
            d = 1 if to > x0 else -1
            if self.dodge_run:
                gone = run_distance(h, self.dodge_v)
                speed = min(self.dodge_v + h.tune.RUN_ACCEL * dt, h.tune.RUN_SPEED)
            else:
                gone, speed = (lambda t: walk * t), walk
            if (
                abs(to - x0) > 0.5
                and first_hit(lambda t: (x0 + d * min(gone(t), abs(to - x0)), 0.0, stand), threats)
                == math.inf
            ):
                h.state, h.dir, self.dodge_v = "hunt", d, speed
                h.running = self.dodge_run
                h.x += clamp(to - x0, -speed * dt, speed * dt)
                h.moved = True
                return None
            self.dodge_to, self.dodge_run = None, False
        pick = choose(
            h, threats, away, edge_gap(h.x, enemy.x, enemy.frame.w) < enemy.keep_away, still
        )
        if pick is None:
            # once backing off, a few px more, rather than turn to and fro with each step it takes
            more = 8 if h.state == "hunt" and h.dir == away else 0
            if (
                enemy.on_screen
                and edge_gap(h.x, enemy.x, enemy.frame.w) < enemy.keep_away + more
                and h.stand_min < h.x + away < h.stand_max
                and first_hit(lambda t: (h.x + away * walk * t, 0.0, stand), threats, 0.4)
                == math.inf
            ):
                h.state, h.dir = "hunt", away
                h.walk(dt, walk)
            elif self._comes_under(enemy, away, threats):
                h.state, h.dir = "hunt", -away
                h.walk(dt, walk)
            else:
                h.state = "watch"
                h.face(-away, skid=False)
            return None
        if pick == "duck":
            h.state, self.dodge_duck = "watch", True
        elif pick[0] in ("step", "run"):
            to = self.dodge_to = pick[1]
            self.dodge_run, self.dodge_v = pick[0] == "run", walk
            h.state, h.dir = "hunt", 1 if to > h.x else -1
            h.x += clamp(to - h.x, -walk * dt, walk * dt)
            h.moved = True
        else:
            h.jump_over(pick[1], h.drift(pick[1], pick[2]))
            way = (
                "straight up"
                if not pick[2]
                else f"drifting {abs(pick[2])} px {'away from' if pick[2] * away > 0 else 'towards'} it"
            )
            h.note(
                f"Hops {pick[1]:.0f} px, {way}: of standing, ducking, stepping either way or hopping, only a "
                f"hop keeps everything it threw off him",
                ("tune", "JUMP_GRAVITY"),
            )
        return None

    def _comes_under(self, enemy, away, threats):
        """Whether he walks in at a Hammer Bro, to where its hammers go over his head."""
        h = self.hero
        if not getattr(enemy, "come_under", False):
            return False
        # once coming in, right up to it, rather than a step at a time
        more = 3 if h.state == "hunt" and h.dir == -away else 9
        gap = edge_gap(h.x, enemy.x, enemy.frame.w) - enemy.keep_away
        to = h.x - away * (gap - 2)
        if gap <= more or not h.stand_min < to < h.stand_max:
            return False
        speed, stand = h.tune.WALK_SPEED, art_height(h.look.stand)
        way = lambda t: (h.x - away * min(speed * t, gap - 2), 0.0, stand)  # noqa: E731
        return first_hit(way, threats) == math.inf

    def meet_lunge(self, dt, fish):
        """A Boss Bass, swimming after him under the water and leaping out at him: he watches for
        it; as it comes, he jumps so as to come down on its head (as often as its
        stomp_share), or else gets out of its way (dodge.py: a hop over it, a step or a run
        clear), whichever keeps it off him."""
        h = self.hero
        h.state = "watch"
        if self.dodge_to is None:
            h.face(1 if fish.x + fish.frame.w / 2 > h.mid else -1, skid=False)
        threats = fish.threats()
        if not threats:
            return None
        stand = art_height(h.look.stand)
        if self.dodge_to is None and first_hit(lambda t: (h.x, 0.0, stand), threats) == math.inf:
            return None
        if fish.plan == "stomp" and self.dodge_to is None:
            jump = BassJump.find(h, threats[0])
            if jump is not None:
                jump.start(h)
                h.note(
                    f"Jumps {jump.peak:.0f} px up, to come down on its head {jump.land:.2f} s from now, as it "
                    f"comes up under him",
                    ("tune", "JUMP_GRAVITY"),
                    ("setting", "leap"),
                )
                return None
            if first_hit(lambda t: (h.x, 0.0, stand), threats) > ACT_WITHIN:
                return None
        return self.dodge(dt, fish)

    def flee_bass(self, dt, fish):
        """The water's up and a Boss Bass is swimming at him from the side, low: he gets out of
        its way (dodge.py: a hop straight up over it, up out of the water if it's just over
        his head), as late as still works. Only straight up: where it turns back depends on
        where he is."""
        return self.dodge(dt, fish, still=True)

    def shake_off(self, dt, enemy):
        """Micro-Goombas stuck to him: little hops, over and over, till they drop off."""
        h = self.hero
        h.state, h.air_t = "bump", 0.0

    def watch_catch(self, dt, shell):
        """A blue Koopa's got the shell under its foot: watch."""
        h = self.hero
        h.state = "watch"
        h.face(1 if shell.x > h.x else -1, skid=False)

    def let_back_in(self, dt, shell):
        """The Koopa that came out of the shell: let it get back in (or, if it's near,
        keep clear of it)."""
        h = self.hero
        x, doing = shell.koopa
        h.face(1 if x > h.x else -1, skid=False)
        near = edge_gap(h.x, x, 16) < SAFE_GAP
        if not near and doing in ("back", "hop_in") and edge_gap(h.x, shell.x, 16) < SAFE_GAP:
            x, near = shell.x, True
        room = h.stand_min < h.x - (1 if x > h.x else -1) < h.stand_max
        if near and room:
            h.state = "hunt"
            h.face(-1 if x > h.x else 1, skid=False)
            h.walk(dt, h.tune.WALK_SPEED)
        elif near and abs(shell.x - h.x) <= KICK_REACH:
            h.state, h.timer, h.kick_t = (
                "idle",
                random.uniform(1.5, 3),
                h.tune.KICK_POSE,
            )
            return "kick"
        else:
            h.state = "watch"

    def kick_shell(self, dt, shell):
        """A shell (or a flipped Galoomba): kick it, or pick it up."""
        h = self.hero
        gap = shell.x - h.x
        h.state = "kick"
        h.face(1 if gap > 0 else -1)
        if self._will_carry(shell):
            if abs(gap) > HOLD_OUT:
                h.walk(dt, h.tune.WALK_SPEED)
                return None
            return self._pick_up(dt, shell)
        if shell.kick_reach(h):
            h.state, h.timer = "idle", random.uniform(1.5, 3)
            h.kick_t = h.tune.KICK_POSE
            h.note("Kicks it: it's up against him", ("tune", "KICK_POSE"))
            return "kick"
        # a still shell he kicks from KICK_REACH, and walks the last of the way once it's on
        # the floor. A flop is kicked only when their art touches: he closes in while it's
        # still, or hopping in place, and waits out a hop that's moving so he doesn't walk into it
        flop = shell.flop
        parked = flop and getattr(shell, "hop_vx", 0.0) == 0.0
        if abs(gap) > KICK_REACH or shell.lift <= 0 or parked:
            toward = 1 if gap > 0 else -1
            if (toward > 0 and h.x >= h.stand_max) or (toward < 0 and h.x <= h.stand_min):
                h.state = "watch"
            else:
                h.walk(dt, h.tune.WALK_SPEED)

    def _will_carry(self, shell):
        """Whether he'll pick this one up rather than kick it: settled once, as he comes to it."""
        h = self.hero
        if not (shell.can_hold and h.can("carry")):
            return False
        if self.picks_up is None or self.picks_up[0] is not shell:
            self.picks_up = [shell, dice.chance("carries it", h.tune.CARRY_CHANCE)]
        if not self.picks_up[1]:
            return False
        self.picks_up[1] = (
            shell.holds_for > CARRY_TIME
            and bool(self._carry_ways(shell))
            and not (
                h.hurry
                or h.others
                or h.slippery
                or h.belt
                or h.water_top is not None
                or h.donuts.lifts
            )
        )
        shell.handled = self.picks_up[1]
        return shell.handled

    def _carry_ways(self, shell):
        """{way he'd go with it: px he could, with it all in view}, where that's far enough."""
        h = self.hero
        lo, hi = h.walk_span()
        x = shell.x - (HOLD_OUT if shell.x > h.x else -HOLD_OUT)  # (where he picks it up)
        room = {1: min(hi, W - shell.frame.w - HOLD_OUT) - x, -1: x - max(lo, HOLD_OUT)}
        return {d: r for d, r in room.items() if r >= h.tune.CARRY_WAY[0]}

    def _pick_up(self, dt, shell):
        h = self.hero
        ways = self._carry_ways(shell)
        self.carry_dir = d = random.choice(list(ways)) if ways else h.dir
        least, most = h.tune.CARRY_WAY
        way = random.uniform(least, max(least, min(most, ways.get(d, 0.0))))
        self.carry_to, self.hold_t = clamp(h.x + d * way, h.stand_min, h.stand_max), 0.0
        self.turn_t = h.tune.CARRY_TURN if d != h.dir else 0.0
        h.note(
            f"Picks it up, to carry {way:.0f} px{' the other way' if d != h.dir else ''}",
            ("tune", "CARRY_CHANCE"),
            ("tune", "CARRY_WAY"),
        )
        return self.carry(dt, shell)

    @property
    def picking_up(self):
        return bool(self.hero.look.pick_up) and self.hold_t < self.hero.tune.PICK_UP

    @property
    def turning(self):
        """Turning round with it: he faces us, and it's in front of him."""
        return not self.picking_up and self.turn_t > 0

    def carry(self, dt, shell):
        """Walk on with it in his hands (turning round first, maybe), then let go of it, which kicks
        it on ahead of him."""
        h = self.hero
        h.state = "carry"
        self.hold_t += dt
        if self.turning:
            self.turn_t -= dt
            if self.turn_t <= 0:
                h.face(self.carry_dir, skid=False)
        elif not self.picking_up:
            at_edge = (h.dir > 0 and h.x >= h.stand_max) or (h.dir < 0 and h.x <= h.stand_min)
            if h.hurry or at_edge or (self.carry_to - h.x) * h.dir <= 0.5:
                shell.lift = 0.0
                h.state, h.timer = "idle", random.uniform(1.5, 3)
                h.kick_t = h.tune.KICK_POSE
                h.note("Lets go of it, which kicks it", ("tune", "KICK_POSE"))
                return "kick"
            h.walk(dt, h.tune.WALK_SPEED)
        shell.held_by(h, self.turning)
        return None

    def looks_up_at(self, enemy):
        """Something well over his head to watch: Bowser's fireballs coming down,
        or a hopper or flier passing high over him."""
        h = self.hero
        if not h.can("look_up") or h.airborne or not enemy:
            return False
        if enemy.falling is not None:
            return enemy.falling
        if enemy.state != "path":
            return False
        if enemy.hops_over:
            return (
                edge_gap(h.x, enemy.x, enemy.frame.w) < 10
                and enemy.lift >= art_height(h.look.stand) + 2
            )
        return (
            edge_gap(h.x, enemy.x, enemy.frame.w) < 6
            and art_height(h.look.stand) + 2 <= enemy.lift < art_height(h.look.stand) + 30
        )

    def ducks_under(self, enemy):
        """Something passing by is right over him, low enough to touch his head
        standing but not crouched: duck (if he can)."""
        h = self.hero
        look = h.look
        if self.dodge_duck:
            self.dodge_duck = False
            if h.can("duck") and not h.airborne:
                return True
        if not h.can("duck") or h.airborne or not enemy:
            return False
        low, high = art_height(look.duck), art_height(look.stand) + 2
        for sx, slift, _sd, _age in enemy.shots:
            if edge_gap(h.x, sx - enemy.shot_span, 2 * enemy.shot_span) < 4 and low <= slift < high:
                return True
        if enemy.state != "path" or enemy.hops_over or not enemy.ducked_under:
            return False
        return any(
            edge_gap(h.x, x, enemy.frame.w) < 4 and low <= lift < high
            for x, lift in enemy.path_parts()
        )
