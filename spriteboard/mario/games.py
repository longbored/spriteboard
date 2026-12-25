"""Each game's tuning: how Mario moves, and the physics every game has.

The numbers are the game's, from its disassembly, slowed for the panel (common.py). Where one differs on
purpose, its comment says so. `Tuning` is SMW's; SMB1 and SMB3 override what differs.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from .common import (
    FPS,
    UP_SLOWDOWN,
    air_time,
    contact_f,
    frames,
    game_rise,
    pull,
    rising,
    slowed,
    steps,
)
from .settings import PANEL


@dataclass(frozen=True)
class Deviation:
    """A reference in panel units, or PANEL for a choice with no game equivalent."""

    reference: object
    reason: str


_BULLET = "Faster so the hero can jump clean over it."
_THROW = "The game kicks a flipped Galoomba along the ground; here it arcs away."
_STRIDE = "Hold each step for a whole number of panel frames to keep an even stride."
_BOUNCE = "Lengthened to clear the hero in one bounce; the slowed hop would cover about 9 px."


class Tuning:
    """Super Mario World (SMWDisX)."""

    # One value a line with its source beside it (notes() reads them): kept by hand.
    # fmt: off
    # The moves Mario has in this game (he makes one only if his sheet has its frames
    # too): a spin jump, skidding (and its dust), his kick pose, running, looking up,
    # ducking, swimming, sinking down a pipe.
    MOVES = frozenset(("spin", "skid", "dust", "kick", "carry", "run", "look_up", "duck", "swim", "pipe"))
    CLEARANCE = 7         # how far above an enemy's head the jump peaks (for a 16px hero; less
                          # for a taller one, so less of him goes off the top: hero.clearance)
    SKID_TIME = 0.2
    SQUISH_TIME = 0.6
    WALK_SPEED = slowed(75)    # 17.5 (SMW: Mario walks 75 px/s, 2.5 times a Goomba's 30)
    HUNT_SPEED = slowed(75)    # heading for an enemy: at a walk
    ENEMY_SPEED = slowed(30)   # 7: a walker
    SHELL_SPEED = slowed(172)  # 40
    # A leaping Cheep-Cheep shoots straight up from below the panel at LEAP_SPEED
    # px/s into the soles of the hero's feet, which bumps him up BUMP_HEIGHT px; the
    # fish flips over and drops away.
    LEAP_SPEED = rising(0x30)  # 125 px/s up as it leaps (SMW: 3 px a frame up out of the water, 24 px high)
    BUMP_HEIGHT = 4       # (it takes a jump's time for that height: jump_time)
    # Knocked out (run into with the star, or by a shell): flipped over, up and off the
    # bottom (SMW: 3 px a frame up and 1 across, which rises 24 px: here less, so it
    # stays on the panel). Stomped ones that fall (SMW: a Super Koopa, a Swooper, a
    # Monty Mole) just drop, as in the game.
    KNOCK_RISE = game_rise(0x30, 3)   # 24 px (common.fit_height keeps it on the panel)
    KNOCK_SPEED = slowed(60)   # 14
    BULLET_SPEED = 70.0   # a Bullet Bill flies straight across at ground height (SMW: 2 px a
                          # frame, 28 slowed: here faster on purpose, so he can jump clean over it)
    BUBBLE_SPEED = slowed(30)  # 7: a bubble with something in it (SMW: 1/2 px a frame)
    HEAD_CLEAR = 4        # px at least he clears a head by (a tall Mario too), so he's over it
                          # long enough to come in over it at his run speed
    KICK_POSE = 0.25      # s he holds his kick pose (SMW)
    CARRY_CHANCE = 0.5    # how often he picks a shell up and carries it a way, where he can (the panel's)
    CARRY_WAY = (10, 34)  # px he carries it before he lets go, which kicks it (the panel's)
    CARRY_TURN = frames(8)  # s turning round with it, facing us (SMW: 8 frames)
    PICK_UP = frames(8)   # s he stoops to pick it up (SMW: 8 frames; SMB3 has no frame for it)
    KICK_FX = 0.15        # s the burst shows where his foot meets it (SMW)
    DUST_EVERY = frames(4)     # between puffs of dust as he skids (SMW: every 4 frames)
    DUST_FRAME = frames(19) / 3   # per frame of each puff, shrinking away (SMW: 19 frames, three sizes)
    # Leaving by a door or down a pipe: down a pipe he sinks out of sight facing out of
    # the screen (SMW: 1 px a frame for 32 frames); at a door he looks up (the player
    # presses up to open it); then the screen fades to black and back
    PIPE_SINK = rising(16)     # 42 px/s
    DOOR_HOLD = 0.25      # s he stands at the door before it goes dark
    # On a net (SMW): the same speed every way, 1 px a frame; his hands and feet change over
    # every 8 frames. His punch is over in 8: held longer here, to be seen.
    CLIMB_SPEED = slowed(60)      # 14 px/s
    CLIMB_STEP = frames(8)
    PUNCH_POSE = 0.2              # s
    GHOST_DOOR_STEP = frames(8)   # a ghost house's front doors swing open in 3 steps (SMW: 8 frames each)
    GHOST_DOOR_OPEN = 0.5         # s they stand open before it goes dark (the panel's)
    # Running (SMW): off the panel at the end of a scene, after enemies with the star, and
    # out of the way of what's thrown at him (on foot, or drifting in a hop)
    RUN_SPEED = slowed(135)    # 31.5 (SMW: 135 against his walk's 75); also his top speed in the air
    RUN_ACCEL = slowed(0xE0 / 256 / 16 * FPS * FPS)   # 46 px/s/s from his walk up to his run (SMB3:
                               # $E0/256 of 1/16 px a frame, each frame; the others here as SMB3's)
    WALK_STEP = steps(6)       # his walk, per step (SMW: every 6 frames at a walk)
    RUN_STEP = steps(3)        # ...at a run (SMW: every 3)
    # Under water (SMW) he stands and walks on the seabed, slowly (30 px/s against 75 on
    # land), and now and then swims a stretch instead, a little faster (60 px/s)
    SEABED_SLOW = 0.4     # times his walk, walking on the seabed (SMW: 30)
    SWIM_SLOW = 0.8       # ...swimming (SMW: 60), also his top speed in the water
    SWIM_TRIP = 0.4       # how often a stroll of his is a swim instead
    SWIM_FRAME = 0.18     # s per frame of a stroke, 3 frames (the panel's: SMW strokes in 16 frames,
                          # but his swim across is slowed, so his strokes are too)
    # Each stroke lifts him off the seabed and he sinks back (SMW: a stroke sets his speed to
    # 24/16 px a frame up, water slows it by 1/32 px a frame each frame, and he sinks at up to
    # 16/16): a quick rise that eases off, then a steady sink. Here only a few px of it.
    SWIM_KICK = 12.0      # px/s up off a stroke
    SWIM_DRAG = 24.0      # px/s/s it eases off by (so a stroke lifts him SWIM_KICK**2 / 2 / SWIM_DRAG: 3 px)
    SWIM_SINK = 8.0       # px/s at most as he sinks back
    SWIM_TREAD = 2.5      # times slower his strokes treading water
    # Wading: water at the floor, up to part of him (a scene's "surface", or SMW's layer-3 water). The game
    # counts him in the water by points of him: SMW's, its center (WET_AT of the way up him) and his head
    # (WET_HEAD): to go in, the water has to cover both; once in he stays while it covers the center, and with
    # his head out he can't stroke but only jump out (up and jump: out at 5.4 px a frame; he's out of it as his
    # head clears). So he walks the floor in the water and his jumps start as a stroke up out of it: up at
    # WADE_RISE, slowed by WADE_DRAG, then out into the air. Coming back down into it, the water stops him dead
    # (SMW: its vertical speed; here across too) the moment his head's under, and he sinks back to the floor from
    # a standstill at WADE_SINK. (SMW: stroke off the floor $D0, 3 px a frame up; the water's pull 2/16 every 4th
    # frame; he sinks at most $40. Its water is the layer-3 overlay's: see CURRENT_SPEED.)
    WET_AT = 14 / 24           # SMW: 14 px up a 24 px Mario, his center
    WET_HEAD = 1.0             # ...and his head, the top of him
    WADE_RISE = rising(0x30)   # 125 px/s
    WADE_DRAG = pull(0.5)      # 54 px/s/s
    WADE_SINK = pull(0.5)      # 54 px/s/s
    WADE_SINK_CAP = rising(0x40)   # 167 px/s
    # The jump out of the water: once his head's clear of the surface (his center still in it) he can't stroke
    # higher (SMW: his rise is capped at $FC, 1/4 px a frame up, bank_00.asm:11887-11905, CODE_00EA65), and up
    # with jump takes him out of it: $AA, 5.4 px a frame up, a splash, out of the water for good (11896-11905);
    # then the air's pull as in any jump. Slowed as other rises are, it's his top speed out: a jump takes him out
    # only as fast as gets it the height it needs (as his jumps do, jump_time), no faster than this.
    JUMP_OUT = rising(0x100 - 0xAA)   # 224 px/s (SMW: $AA is -86 in 1/16 px a frame)
    # SMW's layer-3 water (Mondo's tide and the stationary water of Vanilla Secret 3, Chocolate Island 1's sub
    # area, Cookie Mountain's and Yoshi's Island 4): it has a current, pushing him left, 1 px a frame while he
    # idles swimming and 1/2 on the floor, a walk or swim in it changed by 1/4 (floor) or 1/2 (swimming) of that
    # (SMWDisX bank_00.asm:10636-10675). Slowed as speeds across are; the scene sets it from the water's drift.
    CURRENT_SPEED = slowed(60)   # 14 px/s for each px a frame
    # A waterfall pours down on him (SMB3: every frame in one, his speed down gains 1.5/16
    # px a frame more, up to $3C, and a spray splashes on his head): his jumps and strokes
    # are pulled down that much harder, and he sinks back faster.
    WATERFALL_PULL = pull(1.5)     # 163 px/s/s more
    WATERFALL_SINK = 0x3c / 0x20   # times faster he sinks at most (SMB3: $3C against water's $20)
    SPLASH_FRAME = frames(32 / 6)  # per frame of the splash as he goes in or out of the surface
                                   # (SMB3: six steps over 32 frames)
    SPRAY_FRAME = frames(8)        # per frame of the waterfall's spray on his head
    # Ice (SMW's slippery levels): he picks up speed slowly, his feet going twice as fast
    # as his progress, and slides on when he stops
    ICE_SLOW = 0.75
    ICE_ACCEL = 10.0      # px/s/s as he gets going
    ICE_FRICTION = 9.0    # px/s/s as he slides to a stop
    SEABED_FRAME = steps(8)    # his steps walking on the seabed (SMW: every 8 frames at 30 px/s;
                               # 9 here, 3 of the panel's, so they keep an even beat)
    ICE_FRAME = frames(2)  # his feet racing (SMW: a step every 2 frames on ice, at any speed)
    BELT_SPEED = 0.0       # a conveyor belt carries him along, on the ground (SMB3's only)
    SPIN_FRAME = frames(2)  # per quarter turn of a spin jump (SMW: 2 frames)
    # Off whatever he lands on he bounces (SMW: at 3 px a frame up, falling at Mario's
    # gravity with jump let go: 12 px up). Off a Spiny's back or a heap of bones, to
    # behind it, that high; straight up and down, only as high as his jump peaked over
    # it (CLEARANCE), so he stays on the panel. A spin jump goes on through, and he
    # just drops (SMW: 1/2 px a frame up, nothing to see).
    BOUNCE_RISE = 12      # px
    HIGH_BOUNCE = (0.72, 6)  # s and px: off a Grinder, up while it rolls on under him (the panel's)
    # A kicked Galoomba flies off in an arc (the panel's: SMW kicks them
    # along the ground like a shell)
    THROW_SPEED = 60.0    # px/s across
    THROW_RISE = 15       # px up
    # The star (SMW): bounces in, and once the hero has it he flashes and runs into
    # whatever's about, which flips over and falls away (SMW: 17 s of it).
    STAR_TIME = 17.0
    STAR_VX = slowed(60)  # 14
    STAR_HOP = game_rise(0x38, 3)     # 33 px high, each bounce (SMW: 56/16 px a frame up off each
                                      # landing; fit_height keeps it on the panel)
    STAR_RUN = slowed(135)     # he runs at enemies with it
    STAR_FLASH = frames(1)  # per color as he flashes (SMW: every frame; 4 frames in its last STAR_TAIL s)
    STAR_FLASH_TAIL = frames(4)
    STAR_TAIL = 2.0
    ITEM_SPEED = slowed(60)    # 14: a 1-up mushroom sliding along (SMW: 1/2 px a frame, doubled)
    # Things passing by (SMW's speeds, slowed like the rest)
    SWIM_SPEED = slowed(30)    # 7: a Cheep-Cheep or Blurp swimming across (SMW: 1/2 px a frame)
    BOO_SPEED = slowed(30)     # 7: a Boo creeping up (SMW: up to 1/2 px a frame)
    # Things several games have, each its own way
    WALK_FRAME = 8             # game frames per step of a walker (SMW: every 8; theme "anim" for others)
    SHELL_FRAME = frames(4)    # a kicked shell spinning, per frame
    BONES_TIME = 4.5           # s a stomped Dry Bones lies in a heap before it gets up
    HOP_BOUNCE = (48, 51)      # a Paratroopa's bounce: px long, px high (mostly off the top; the panel's)
    # A Cheep-Cheep flying past (SMW: 1.5-1.9 px a frame across, launched at 4.5 px a frame up
    # under its own gravity, 1/16, so it rises 162 px: here only into view)
    ARC_SPEED = (slowed(90), slowed(112))     # 21-26 px/s across
    FLAME_SPEED = (90.0, 110.0)   # Bowser's flame roaring past (SMB1's; not yet checked)
    # Gravity (SMW: each frame it adds 3/16 px a frame down, for every sprite and for
    # Mario holding jump; 6/16 for Mario once he lets go; a flying Cheep-Cheep has its
    # own, 1/16. Under water it's 1/16, and sprites there move across at 3/4 speed.)
    GRAVITY = pull(3)          # 326 px/s/s: things falling
    JUMP_GRAVITY = pull(3)     # 326: Mario holding jump (his jumps)
    LET_GO = pull(6)           # 652: Mario with jump let go (his bounces off things)
    HOP_GRAVITY = pull(3)      # 326: a Paratroopa's hops, the star's bounces
    FISH_GRAVITY = pull(1)     # 109: a Cheep-Cheep flying past
    WATER_GRAVITY = pull(1)    # 109
    WATER_PACE = 0.75          # sprites in water, across
    FALL_CAP = rising(0x40)    # 167 px/s: as fast as anything falls (SMW: 4 px a frame)
    WATER_FALL_CAP = rising(0x10)   # 42 px/s in water (SMW: 1 px a frame)

    # The board's deliberate choices, read by both Moves and Sprites. Never put a
    # user's tuning here: it mustn't change the reference it is compared against.
    DEVIATIONS = {
        "BULLET_SPEED": Deviation(slowed(120), _BULLET),
        "THROW_SPEED": Deviation(PANEL, _THROW),
        "THROW_RISE": Deviation(PANEL, _THROW),
        "HOP_BOUNCE": Deviation(PANEL, _BOUNCE),
        "CARRY_CHANCE": Deviation(PANEL, "The board chooses when to pick up a shell instead of a player."),
        "CARRY_WAY": Deviation(PANEL, "Keep the carry short enough to see the kick on this display."),
        "HIGH_BOUNCE": Deviation(PANEL, "Give a rolling obstacle time to pass under the hero."),
        "GHOST_DOOR_OPEN": Deviation(PANEL, "Pause before fading so the open doors are visible."),
        "PUNCH_POSE": Deviation(8 / FPS, "Hold the punch longer so it can be seen."),
        "SPIN_FRAME": Deviation(2 / FPS, "A quarter turn needs at least one panel frame."),
        "SWIM_FRAME": Deviation(16 / FPS / 3, "Stretch the three frames of a stroke to match the slower swim."),
        "SEABED_FRAME": Deviation(8 / FPS, _STRIDE),
        "STAR_FLASH": Deviation(1 / FPS, "A new color can only show once per panel frame."),
    }

    # fmt: on

    def deviation(self, name):
        """Inherit the note with the value, unless this game gives its own reference."""
        for c in type(self).__mro__:
            if name in c.__dict__.get("DEVIATIONS", {}):
                return c.DEVIATIONS[name]
            if name in c.__dict__:
                break
        return None

    def game_value(self, name):
        """Reference before any repo or local tuning (used by enemy settings too)."""
        difference = self.deviation(name)
        return difference.reference if difference else getattr(type(self), name)

    def why(self, name):
        difference = self.deviation(name)
        return difference.reason if difference else ""

    def jump_time(self, peak):
        """Seconds a jump that peaks `peak` px up takes, there and back. His jumps
        start only as fast as gets him that high (the game's start at 5 px a frame
        and are cut short by letting go: SMW's would go 66 px up)."""
        return air_time(peak, self.JUMP_GRAVITY)

    def contact_time(self, height, clearance=None):
        """Seconds from take-off until the hero lands on something `height` px tall."""
        clearance = self.CLEARANCE if clearance is None else clearance
        peak = height + clearance
        return contact_f(height, peak) * self.jump_time(peak)

    def bounce_time(self, rise, drop):
        """Seconds of a bounce `rise` px up and down `drop` px further (jump let go)."""
        return air_time(rise, self.LET_GO, drop)


# fmt: off
class SMB1(Tuning):
    """Super Mario Bros. (smbdis). Its speeds across are in 1/16 px a frame like SMW's;
    up and down, whole px a frame and gravity in 1/256 px a frame per frame. What it
    doesn't set is SMW's."""
    MOVES = frozenset(("skid", "run", "duck", "swim", "pipe"))
    WALK_SPEED = slowed(90)    # 21 (SMB1: 1.5 px a frame, without B)
    HUNT_SPEED = slowed(90)
    RUN_SPEED = slowed(150)    # 35 (SMB1: 2.5 px a frame, with B)
    SHELL_SPEED = slowed(180)  # 42 (SMB1: 3 px a frame)
    SQUISH_TIME = 0.5          # a flattened Goomba (SMB1: 2 of its 21-frame timer ticks)
    SKID_TIME = frames(11)     # (SMB1: turning from a walk, friction $98 doubled takes his speed
                               # from $18 to under $0B, where he turns, in 11 frames)
    WALK_STEP = steps(5)       # his walk, per step (SMB1: every 5 frames at a walk; 6 here,
                               # 2 of the panel's, so his stride keeps an even beat)
    RUN_STEP = steps(3)        # ...at a run (SMB1: every 3)
    SEABED_SLOW = 60 / 90      # walking on the seabed (SMB1: 1 px a frame against his walk's 1.5)
    SWIM_SLOW = 1.0            # swimming across (SMB1: 1.5 px a frame, his walk's)
    # Gravity: SMB1 gives each kind of thing its own
    GRAVITY = pull(0x3d, 256)       # 414 px/s/s: enemies falling, knocked out (SMB1: 61/256 px a frame per frame)
    JUMP_GRAVITY = pull(0x20, 256)  # 217: Mario holding A (a standing jump; 66 px high in the game)
    LET_GO = pull(0x70, 256)        # 760: Mario with A let go, as off a stomp
    HOP_GRAVITY = pull(0x1c, 256)   # 190: a green Paratroopa's hops, the Starman's bounces
    FISH_GRAVITY = pull(0x0d, 256)  # 88: a Cheep-Cheep flying up out of the water
    WATER_GRAVITY = pull(0x3d, 256)  # (SMB1 doesn't change an enemy's gravity in water)
    WATER_PACE = 1.0                 # (nor its speed)
    FALL_CAP = rising(3, 1)          # 125 px/s (SMB1: enemies fall at 3 px a frame at most)
    WATER_FALL_CAP = rising(3, 1)
    KNOCK_RISE = game_rise(3, 0x3d, 1, 256)    # 19 px (SMB1: 3 px a frame up, 1 across)
    BOUNCE_RISE = game_rise(4, 0x70, 1, 256)   # 18 px off a stomp (SMB1: 4 px a frame up, A or not)
    LEAP_SPEED = rising(5, 1)        # 208 px/s (SMB1: a flying Cheep-Cheep leaps at 5 px a frame)
    ARC_SPEED = (slowed(19), slowed(128))     # 4-30 px/s across (SMB1: 5/16 to 34/16 px a frame)
    FLAME_SPEED = (slowed(75), slowed(75))    # 17.5: Bowser's flame (SMB1: 1.25 px a frame)
    HOP_BOUNCE = (48, game_rise(3, 0x1c, 1, 256))   # 41 px high (SMB1: 3 px a frame up); 48 long
                                                    # (the panel's: at its 30 px/s, slowed, it'd hop 9)
    # The Starman (SMB1): 735 frames of it; it bounces at 3 px a frame up
    STAR_TIME = 12.25
    STAR_HOP = game_rise(3, 0x1c, 1, 256)     # 41 px (fit_height keeps it on the panel)
    STAR_FLASH = frames(2)           # (SMB1: a palette every 2 frames, every 8 near the end)
    STAR_FLASH_TAIL = frames(8)
    STAR_TAIL = 2.8
    DEVIATIONS = {
        "BULLET_SPEED": Deviation(slowed(90), _BULLET),  # SMB1: $18, 1.5 px a frame
        "HOP_BOUNCE": Deviation(PANEL, _BOUNCE),
        "WALK_STEP": Deviation(5 / FPS, _STRIDE),
        "STAR_FLASH": Deviation(2 / FPS, "A new color can only show once per panel frame."),
    }


class SMB3(Tuning):
    """Super Mario Bros. 3 (captainsouthbird-smb3, cross-checked with segaloco-smb3). Its
    speeds are in 1/16 px a frame like SMW's, and its enemies fall as SMW's do (3/16,
    at most 4 px a frame; in water 1/16, at most 1). What it doesn't set is SMW's.
    (No skid dust: its skid is a frame and a sound, prg008.asm:3058-3065.)"""
    MOVES = frozenset(("skid", "kick", "carry", "run", "duck", "swim", "pipe"))
    WALK_SPEED = slowed(90)    # 21 (SMB3: 1.5 px a frame)
    HUNT_SPEED = slowed(90)
    RUN_SPEED = slowed(150)    # 35 (SMB3: 2.5 px a frame; 3.5 with the P-meter full)
    SHELL_SPEED = slowed(180)  # 42 (SMB3: 3 px a frame)
    SQUISH_TIME = frames(16)   # a flattened Goomba (SMB3: 16 frames)
    SKID_TIME = frames(12)     # (SMB3: turning from a walk, skidding takes 2/16 px a frame off his
                               # speed each frame, from $18 to a stop in 12 frames)
    KICK_POSE = frames(12)     # (SMB3: 12 frames)
    CARRY_TURN = frames(7)     # (SMB3: 7 frames)
    SHELL_FRAME = frames(2)    # (SMB3: its spin, 2 frames a step)
    WALK_STEP = steps(4)       # his walk, per step (SMB3: every 4 frames at his top walk; 6
                               # here, 2 of the panel's, so his stride keeps an even beat)
    RUN_STEP = steps(2)        # ...at a run (SMB3: every 2; 3 here, the panel's 1)
    SEABED_SLOW = 30 / 90      # walking on the sea floor (SMB3: 1/2 px a frame)
    SWIM_SLOW = 1.0            # swimming across (SMB3: 1.5 px a frame)
    PIPE_SINK = rising(8)      # 21 px/s (SMB3: 1/2 px a frame, for 60 frames)
    # Mario's jumps: SMB3 pulls at 1/16 while A is held and he's still rising faster than
    # 2 px a frame, 5/16 otherwise. His jumps here are low, so one pull: the game's
    # average over a standing jump with A held (71 px in 30 frames, 2.5/16)
    JUMP_GRAVITY = pull(2 * 70.7 / 30 ** 2 * 16)   # 274 px/s/s
    LET_GO = pull(5)           # 543: A let go, as off a stomp
    BOUNCE_RISE = game_rise(0x40, 5)   # 26 px off a stomp (SMB3: 4 px a frame up, A let go)
    BONES_TIME = 5.25          # a Dry Bones in a heap, shaking, and getting up (SMB3: 315 frames)
    BOO_SPEED = slowed(60)     # 14 (SMB3: up to 1 px a frame)
    SWIM_SPEED = slowed(60)    # 14: a red Cheep-Cheep swimming (SMB3: 1 px a frame)
    # The Starman (SMB3): 448 frames of it; it bounces at 4 px a frame up
    STAR_TIME = 7.47
    STAR_HOP = game_rise(0x40, 3)      # 43 px (fit_height keeps it on the panel)
    STAR_FLASH_TAIL = frames(4)        # (SMB3: a palette every frame, every 4 in the last 64)
    STAR_TAIL = 64 / 60
    # A donut lift (SMB3): stood on, it shakes, and after the game's 32 frames of him on it
    # (the count starts again if he steps or hops off) it falls. Counted in the game's
    # frames on the panel's scale for up and down (dodge.GAME_FRAME: the game's 60 a second
    # slowed by UP_SLOWDOWN, as heights are), so 32 of them are 0.77 s, not the 2.29 s that
    # 32 frames of his walk would be. Most he steps off first; some he lets fall (donuts.LET_GO).
    DONUT_TIME = 32 / FPS / UP_SLOWDOWN
    DONUT_BACK = 3.0           # s: the game never brings a fallen donut lift back (its tile stays sky); here it does, once he's off that spot
    DONUT_GRAVITY = pull(2)        # 217 px/s/s: a donut lift falling (SMB3: 2/16 px a frame more each frame)
    DONUT_FALL_CAP = rising(0x41)  # 169 px/s at most (SMB3: $41/16 px a frame)
    # Ice (SMB3: the snowy ground of an ice level, "a little slippery"): he gets going as
    # quickly as anywhere ($E0/256 of 1/16 px a frame, each frame) and to his usual walk,
    # but slows to a stop at $60/256 rather than $E0/256. (The ice blocks are slipperier
    # still, $30/256: the panel has the one kind.) Slowed as speeds across are.
    ICE_SLOW = 1.0
    ICE_ACCEL = slowed(0xE0 / 256 / 16 * FPS * FPS)    # 46 px/s/s
    ICE_FRICTION = slowed(0x60 / 256 / 16 * FPS * FPS)  # 20 px/s/s
    # A conveyor belt (SMB3 6-Fortress 3, a left belt): on the ground, while he's not in the air,
    # the game adds 1 px a frame to his speed across (16/16, prg008.asm:6123 ConveyorSlide, from
    # prg008.asm:6343-6360 while Player_InAir is 0), applies it, and takes it out again (1828-1852):
    # so it's on top of his own walk, even standing still. Slowed as speeds across are.
    BELT_SPEED = slowed(60)    # 14 px/s (SMB3: 1 px a frame)
    # Wading (3-Hammer Brother 2 & 3, 7-2, 3-8's floating water): the game counts him in the water while a point
    # 12 px up a 16 px Mario, at his head's tile, is under its surface (the one point: no head test as SMW's). He
    # starts a jump as a stroke off the floor (-$20), 1/16 a frame of drag, and sinks back from a standstill
    # (1/16 every other frame, at most $20).
    WET_AT = 0.75
    WET_HEAD = 0.75
    WADE_RISE = rising(0x20)   # 83 px/s
    WADE_DRAG = pull(1)        # 109 px/s/s
    WADE_SINK = pull(0.5)      # 54 px/s/s
    WADE_SINK_CAP = rising(0x20)   # 83 px/s
    # Out of it (prg008.asm:1595-1625): in the water, in the air and rising, with the head's point clear of
    # it, his rise is capped at -$0C (3/4 px a frame), and up with A takes him out: -$34 (3.25 px a frame up),
    # a splash, no longer in the water; then the air's pull. His top speed out, as SMW's.
    JUMP_OUT = rising(0x34)    # 136 px/s
    DEVIATIONS = {
        "BULLET_SPEED": Deviation(slowed(90), _BULLET),  # SMB3: $18, 1.5 px a frame
        "WALK_STEP": Deviation(4 / FPS, _STRIDE),
        "RUN_STEP": Deviation(2 / FPS, _STRIDE),
        "DONUT_BACK": Deviation(PANEL, "The game leaves a gap. Restore the lift so the scene can keep running."),
    }


# fmt: on

TUNINGS = {"SMW": Tuning(), "SMB1": SMB1(), "SMB3": SMB3()}


def tuning(game):
    """The tuning for a game ("SMW", "SMB1", "SMB3"); SMW's for any other."""
    return TUNINGS.get(game, TUNINGS["SMW"])


# --- what each value is, for the studio's Moves tab ----------------------------------
# Each value of the tuning: its group, unit, and what it's for (the comments above say
# where each game's comes from). Yours (tuning.json, not committed) and the repo's
# (mario.json: "games" → a game → "tuning") are read over the code's: see use_overrides.


@dataclass(frozen=True)
class Value:
    name: str
    group: str
    unit: str
    meaning: str


GROUPS = ("Mario", "Gravity", "Water", "Ice", "Enemies", "The star and items")

# fmt: off
ABOUT = (
    Value("MOVES", "Mario", "moves", "the moves he has in this game (he makes one only if his sheet has its frames too)"),
    Value("WALK_SPEED", "Mario", "px/s", "his walk"),
    Value("HUNT_SPEED", "Mario", "px/s", "heading for an enemy"),
    Value("RUN_SPEED", "Mario", "px/s", "his run: off the panel at the end of a scene, after enemies with the star, out of the way of what's thrown at him; his top speed in the air"),
    Value("RUN_ACCEL", "Mario", "px/s/s", "picking up speed from his walk to his run"),
    Value("WALK_STEP", "Mario", "s", "each step of his walk"),
    Value("RUN_STEP", "Mario", "s", "each step of his run"),
    Value("SKID_TIME", "Mario", "s", "skidding as he turns around"),
    Value("CLEARANCE", "Mario", "px", "how far over an enemy's head his jump peaks (for a 16 px hero; less for a taller one)"),
    Value("HEAD_CLEAR", "Mario", "px", "the least he clears a head by"),
    Value("BOUNCE_RISE", "Mario", "px", "how high he bounces off whatever he lands on"),
    Value("HIGH_BOUNCE", "Mario", "s, px", "off a Grinder: how long he's up, and how high, while it rolls on under him"),
    Value("KICK_POSE", "Mario", "s", "he holds his kick pose"),
    Value("CARRY_CHANCE", "Mario", "chance", "he picks up a shell he could carry, rather than kick it where it lies"),
    Value("CARRY_WAY", "Mario", "px", "he carries it before letting go, which kicks it"),
    Value("CARRY_TURN", "Mario", "s", "he faces us, turning round with it"),
    Value("PICK_UP", "Mario", "s", "he stoops to pick it up (if his sheet has the frame)"),
    Value("KICK_FX", "Mario", "s", "the burst where his foot meets what he kicks"),
    Value("DUST_EVERY", "Mario", "s", "between puffs of dust as he skids"),
    Value("DUST_FRAME", "Mario", "s", "each frame of a puff of dust, shrinking away"),
    Value("SPIN_FRAME", "Mario", "s", "each quarter turn of a spin jump"),
    Value("PIPE_SINK", "Mario", "px/s", "sinking down a pipe"),
    Value("CLIMB_SPEED", "Mario", "px/s", "climbing a net, every way"),
    Value("CLIMB_STEP", "Mario", "s", "hand over hand on a net"),
    Value("PUNCH_POSE", "Mario", "s", "he holds his punch at a net"),
    Value("GHOST_DOOR_STEP", "Mario", "s", "each step of a ghost house's front doors opening"),
    Value("GHOST_DOOR_OPEN", "Mario", "s", "they stand open before it goes dark"),
    Value("DOOR_HOLD", "Mario", "s", "he stands at a door before it goes dark"),
    Value("GRAVITY", "Gravity", "px/s/s", "things falling"),
    Value("JUMP_GRAVITY", "Gravity", "px/s/s", "his jumps (jump held)"),
    Value("LET_GO", "Gravity", "px/s/s", "his bounces off things (jump let go)"),
    Value("HOP_GRAVITY", "Gravity", "px/s/s", "a Paratroopa's hops, the star's bounces"),
    Value("FISH_GRAVITY", "Gravity", "px/s/s", "a Cheep-Cheep flying past"),
    Value("FALL_CAP", "Gravity", "px/s", "as fast as anything falls"),
    Value("SEABED_SLOW", "Water", "x", "walking on the seabed, times his walk"),
    Value("SWIM_SLOW", "Water", "x", "swimming across, times his walk (his top speed in water)"),
    Value("SWIM_TRIP", "Water", "chance", "how often a stroll of his under water is a swim instead"),
    Value("SWIM_FRAME", "Water", "s", "each frame of a stroke"),
    Value("SWIM_KICK", "Water", "px/s", "up, off a stroke"),
    Value("SWIM_DRAG", "Water", "px/s/s", "what a stroke's rise eases off by"),
    Value("SWIM_SINK", "Water", "px/s", "the fastest he sinks back"),
    Value("SWIM_TREAD", "Water", "x", "times slower his strokes are, treading water"),
    Value("SEABED_FRAME", "Water", "s", "each step walking on the seabed"),
    Value("WATER_GRAVITY", "Water", "px/s/s", "things falling in water"),
    Value("WATER_PACE", "Water", "x", "things in water go across at this times their speed"),
    Value("WATER_FALL_CAP", "Water", "px/s", "as fast as things fall in water"),
    Value("WET_AT", "Water", "x", "wading: how far up him the water has to be to keep him in it (SMW: his center)"),
    Value("WET_HEAD", "Water", "x", "wading: how far up him the water has to be to take him in (SMW: his head)"),
    Value("WADE_RISE", "Water", "px/s", "wading: a jump starts as a stroke up out of the water at this"),
    Value("WADE_DRAG", "Water", "px/s/s", "wading: ...slowed by this"),
    Value("JUMP_OUT", "Water", "px/s", "wading: the fastest he jumps out of the water at its surface (a jump takes only what it needs)"),
    Value("WADE_SINK", "Water", "px/s/s", "wading: sinking back to the floor"),
    Value("WADE_SINK_CAP", "Water", "px/s", "wading: the fastest he sinks"),
    Value("WATERFALL_PULL", "Water", "px/s/s", "under a waterfall: how much harder his jumps and strokes are pulled down"),
    Value("WATERFALL_SINK", "Water", "x", "under a waterfall: times faster he sinks at most"),
    Value("CURRENT_SPEED", "Water", "px/s", "a current in the water (SMW's layer 3): each px a frame it pushes him by, standing in it"),
    Value("SPLASH_FRAME", "Water", "s", "each frame of the splash as he goes in or out of the water"),
    Value("SPRAY_FRAME", "Water", "s", "each frame of a waterfall's spray on his head"),
    Value("ICE_SLOW", "Ice", "x", "his progress on ice, times his walk (his feet go twice as fast)"),
    Value("ICE_ACCEL", "Ice", "px/s/s", "picking up speed on ice"),
    Value("ICE_FRICTION", "Ice", "px/s/s", "sliding to a stop"),
    Value("ICE_FRAME", "Ice", "s", "each step of his racing feet on ice"),
    Value("BELT_SPEED", "Ice", "px/s", "a conveyor belt carries him along on the ground, on top of his walk"),
    Value("ENEMY_SPEED", "Enemies", "px/s", "a walker (a Goomba, a Koopa)"),
    Value("WALK_FRAME", "Enemies", "frames", "each step of a walker, in the game's frames"),
    Value("SQUISH_TIME", "Enemies", "s", "a flattened Goomba stays"),
    Value("SHELL_SPEED", "Enemies", "px/s", "a kicked shell"),
    Value("SHELL_FRAME", "Enemies", "s", "each frame of a kicked shell spinning"),
    Value("KNOCK_RISE", "Enemies", "px", "knocked out (by the star or a shell): how high it flips up before it falls away"),
    Value("KNOCK_SPEED", "Enemies", "px/s", "knocked out: how fast it goes across"),
    Value("THROW_SPEED", "Enemies", "px/s", "a kicked Galoomba arcs away: across"),
    Value("THROW_RISE", "Enemies", "px", "a kicked Galoomba arcs away: up"),
    Value("BONES_TIME", "Enemies", "s", "a stomped Dry Bones lies in a heap before it gets up"),
    Value("HOP_BOUNCE", "Enemies", "px, px", "a Paratroopa's bounce: how long, how high"),
    Value("BULLET_SPEED", "Enemies", "px/s", "a Bullet Bill"),
    Value("LEAP_SPEED", "Enemies", "px/s", "a leaping Cheep-Cheep shoots up from below at this"),
    Value("BUMP_HEIGHT", "Enemies", "px", "...and bumps him up this high"),
    Value("ARC_SPEED", "Enemies", "px/s", "a Cheep-Cheep flying past, across (between these)"),
    Value("FLAME_SPEED", "Enemies", "px/s", "Bowser's flame roaring past (between these)"),
    Value("SWIM_SPEED", "Enemies", "px/s", "a Cheep-Cheep or Blurp swimming across"),
    Value("BOO_SPEED", "Enemies", "px/s", "a Boo creeping up"),
    Value("BUBBLE_SPEED", "Enemies", "px/s", "a bubble with something in it"),
    Value("DONUT_TIME", "Enemies", "s", "a donut lift falls after he's been on it this long"),
    Value("DONUT_BACK", "Enemies", "s", "a fallen donut lift comes back after this long (the game never does)"),
    Value("STAR_TIME", "The star and items", "s", "how long the star lasts"),
    Value("STAR_VX", "The star and items", "px/s", "the star bouncing in, across"),
    Value("STAR_HOP", "The star and items", "px", "the star's bounces, how high"),
    Value("STAR_RUN", "The star and items", "px/s", "he runs at enemies with it"),
    Value("STAR_FLASH", "The star and items", "s", "each color as he flashes"),
    Value("STAR_FLASH_TAIL", "The star and items", "s", "each color as he flashes, near the end"),
    Value("STAR_TAIL", "The star and items", "s", "how long near the end is"),
    Value("ITEM_SPEED", "The star and items", "px/s", "a 1-up mushroom sliding along"),
)
# fmt: on
ALL_MOVES = ("spin", "skid", "dust", "kick", "carry", "run", "look_up", "duck", "swim", "pipe")


def code_value(game, name):
    """A value as the code has it for a game (its class's, or SMW's it inherits)."""
    return getattr(type(tuning(game)), name, None)


def own(game, name):
    """Whether this game's class sets this value itself (else it's SMW's)."""
    return name in type(tuning(game)).__dict__


def notes(game):
    """{name: the code's comment on this game's own value} (where its number comes from)."""
    import ast
    import inspect

    lines = inspect.getsourcelines(type(tuning(game)))[0]
    out = {}
    for node in ast.parse("".join(lines)).body[0].body:
        if not (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            continue
        i = node.end_lineno - 1
        text = [lines[i].split("#", 1)[1].strip()] if "#" in lines[i] else []
        # (a comment carried on under it, indented past the name)
        j = i + 1
        while (
            j < len(lines)
            and lines[j].lstrip().startswith("#")
            and len(lines[j]) - len(lines[j].lstrip()) > 8
        ):
            text.append(lines[j].strip()[1:].strip())
            j += 1
        if text:
            out[node.targets[0].id] = " ".join(text)
    return out


def override(game, name, repo, mine, *, skip=None):
    """Winning file value, or None for the code. Skip one layer to preview a reset."""
    chain = [game] if game == "SMW" or own(game, name) else [game, "SMW"]
    for source_game in chain:
        for layer, source in (("mine", mine), ("repo", repo)):
            if source_game == game and layer == skip:
                continue
            if name in source.get(source_game, {}):
                return source[source_game][name]
    return None


def use_overrides(repo, mine):
    """Read the tuning over the code's: each game's {name: value} from the repo's
    (mario.json) and yours (tuning.json), yours first. A value a game's class doesn't
    set itself (it's SMW's) follows SMW's override."""
    for game, t in TUNINGS.items():
        for v in ABOUT:
            t.__dict__.pop(v.name, None)
            found = override(game, v.name, repo, mine)
            if found is None:
                continue
            if v.unit == "moves":
                found = frozenset(found)
            elif isinstance(found, list):
                found = tuple(found)
            setattr(t, v.name, found)


TUNING_LOCAL = Path(__file__).resolve().parents[2] / "tuning.json"


def local_overrides(path=None):
    """Your tuning ({game: {name: value}}), tuning.json's (not committed)."""
    f = Path(path or TUNING_LOCAL)
    return (
        {g: v for g, v in json.loads(f.read_text()).items() if not g.startswith("_")}
        if f.exists()
        else {}
    )


def repo_overrides(theme):
    """The repo's tuning ({game: {name: value}}): mario.json's "games" → a game → "tuning"."""
    return {g: spec.get("tuning", {}) for g, spec in theme.get("games", {}).items()}
