"""Each game's tuning: how Mario moves (walking, running, jumping, swimming, on ice,
with the star) and the physics every game has (walkers, shells, bullets, gravity).

The numbers come from the game's disassembly, slowed for the panel: one shared
slowdown of about 4.3 for horizontal speeds (SMW's walker 30 px/s is 7 here), the
short timings close to the game's own. `Tuning` is Super Mario World's (from
SMWDisX). A game tuned differently subclasses it and overrides what differs; SMB1
and SMB3 use SMW's for now.

The hero, each enemy and the scene reach theirs as `.tune` (the current level's game).
"""
from .common import contact_f, slowed


class Tuning:
    """Super Mario World (SMWDisX)."""
    CLEARANCE = 7         # how far above an enemy's head the jump peaks (for a 16px hero; less
                          # for a taller one, so less of him goes off the top: hero.clearance)
    BOUNCE_TIME = 0.45
    SKID_TIME = 0.2
    SQUISH_TIME = 0.6
    WALK_SPEED = slowed(75)    # 17.5 (SMW: Mario walks 75 px/s, 2.5 times a Goomba's 30)
    HUNT_SPEED = slowed(75)    # heading for an enemy: at a walk
    ENEMY_SPEED = slowed(30)   # 7: a walker
    SHELL_SPEED = slowed(172)  # 40
    # A leaping Cheep-Cheep shoots straight up from below the panel at LEAP_SPEED
    # px/s into the soles of the hero's feet, which bumps him up BUMP_HEIGHT px for
    # BUMP_TIME s; the fish flips over and drops away.
    LEAP_SPEED = 90.0
    BUMP_HEIGHT = 4
    BUMP_TIME = 0.3
    FALL_POP = 25.0       # px/s upward as a flipped fish starts to fall
    BULLET_SPEED = 70.0   # a Bullet Bill flies straight across at ground height (fast on purpose,
                          # so he can jump clean over it)
    HEAD_CLEAR = 4        # px at least he clears a head by (a tall Mario too), so he's over it
                          # long enough to come in over it at his run speed
    KICK_POSE = 0.25      # s he holds his kick pose (SMW)
    KICK_FX = 0.15        # s the burst shows where his foot meets it (SMW)
    DUST_EVERY = 0.1      # s between puffs of dust as he skids (SMW)
    DUST_FRAME = 0.07     # s per frame of each puff, shrinking away
    # Leaving by a door or down a pipe: down a pipe he sinks out of sight facing out of
    # the screen (SMW: 1 px a frame for 32 frames); at a door he looks up (the player
    # presses up to open it); then the screen fades to black and back
    PIPE_SINK = 30.0      # px/s
    DOOR_HOLD = 0.25      # s he stands at the door before it goes dark
    # Running (SMW): off the panel at the end of a scene, and after enemies with the star
    RUN_SPEED = slowed(135)    # 31.5 (SMW: 135 against his walk's 75); also his top speed in the air
    RUN_FRAME = 0.6       # times his walk's frame time
    # Under water (SMW) he stands and walks on the seabed, slowly (30 px/s against 75 on
    # land), and now and then swims a stretch instead, a little faster (60 px/s)
    SEABED_SLOW = 0.4     # times his walk, walking on the seabed (SMW: 30)
    SWIM_SLOW = 0.8       # ...swimming (SMW: 60), also his top speed in the water
    SWIM_TRIP = 0.4       # how often a stroll of his is a swim instead
    SWIM_FRAME = 0.18     # s per frame of a stroke (3 frames)
    # Each stroke lifts him off the seabed and he sinks back (SMW: a stroke sets his speed to
    # 24/16 px a frame up, water slows it by 1/32 px a frame each frame, and he sinks at up to
    # 16/16): a quick rise that eases off, then a steady sink. Here only a few px of it.
    SWIM_KICK = 12.0      # px/s up off a stroke
    SWIM_DRAG = 24.0      # px/s/s it eases off by (so a stroke lifts him SWIM_KICK**2 / 2 / SWIM_DRAG: 3 px)
    SWIM_SINK = 8.0       # px/s at most as he sinks back
    SWIM_TREAD = 2.5      # times slower his strokes treading water
    # Ice (SMW's slippery levels): he picks up speed slowly, his feet going twice as fast
    # as his progress, and slides on when he stops
    ICE_SLOW = 0.75
    ICE_ACCEL = 10.0      # px/s/s as he gets going
    ICE_FRICTION = 9.0    # px/s/s as he slides to a stop
    ICE_STEPS = 0.55      # times his walk's frame time
    SPIN_FRAME = 0.045    # s per quarter turn of a spin jump (the game: 2 frames)
    BACK_BOUNCE = 12      # px up as he bounces off a Spiny's back (or a heap of bones) to behind it
    SPIN_DROP = 0.25      # s to drop to the ground through something he's spin-jumped
    THROW_V = (60.0, 70.0)  # px/s across and up as a kicked Galoomba flies off
    # The star (SMW): bounces in, and once the hero has it he flashes and runs into
    # whatever's about, which flips over and falls away (SMW: 17 s of it).
    STAR_TIME = 15.0
    STAR_VX = slowed(60)  # 14
    STAR_BOUNCE = (0.9, 18)  # s and px high per bounce (SMW: 56/16 px a frame up off each landing)
    STAR_RUN = slowed(135)     # he runs at enemies with it
    STAR_FLASH = 0.05     # s per colour as he flashes (slower in its last STAR_TAIL s)
    STAR_TAIL = 2.0
    ITEM_SPEED = 30.0     # a 1-up mushroom sliding along the ground
    GRAVITY = 160.0

    def jump_time(self, height):
        """Seconds a jump onto (or over) something `height` px tall takes, there and back."""
        return 0.45 + height * 0.016

    def contact_time(self, height, clearance=None):
        """Seconds from take-off until the hero lands on something `height` px tall."""
        clearance = self.CLEARANCE if clearance is None else clearance
        return contact_f(height, height + clearance) * self.jump_time(height)


class SMB1(Tuning):
    """Super Mario Bros.: SMW's tuning for now."""


class SMB3(Tuning):
    """Super Mario Bros. 3: SMW's tuning for now."""


TUNINGS = {"SMW": Tuning(), "SMB1": SMB1(), "SMB3": SMB3()}


def tuning(game):
    """The tuning for a game ("SMW", "SMB1", "SMB3"); SMW's for any other."""
    return TUNINGS.get(game, TUNINGS["SMW"])
