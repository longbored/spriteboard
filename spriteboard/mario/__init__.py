"""The 'mario' theme: the hero walks through pieces of levels, stomping enemies.

A non-interactive loop. Each level's flat sky colour is made transparent so the
shared sky (day/night, sun, moon, stars, clouds) shows behind it, and the
weather and clock work as in the cottage scene.

The loop: the hero walks in from one side and wanders. Every so often an enemy
walks on from either side. The hero watches it come in a way, then heads for
it, jumps and lands on it: a Goomba flattens; a Koopa drops into its shell,
which the hero then kicks off the screen. Instead of a score, the clock pops
up out of the stomped enemy, floats to the top of the panel and stays there
until the next stomp. After a few minutes on a piece the
hero walks off one edge (mostly the nearer) and the next piece starts, with him walking on from the other edge: pieces from every
level are shuffled together (or, with "order": "levels", played level by level). Each piece goes to a
member of the cast picked at random ("cast_weights": Mario more often than Luigi).

A piece with no sky in it (underground, castle) is "indoors": no weather is
drawn over it, and enemies use the level's indoor colours ("indoor":
"underground" by default, or "castle") if the theme gives them.

The panel is only 32 rows, with 7 of ground: to land on a 16px Goomba (or a
24px Koopa) the hero goes partly off the top for a moment. A taller hero (SMW's
22px Mario) jumps less high over its head, so as little as can be goes off.

Where things are:

    scene.py      MarioScene: the levels and their scenes, sending enemies in (each
                  kind's class brings itself in), the minute sync, scene changes
    hero.py       Hero: how he moves, and his ways of dealing with an enemy
    enemies/      one class per kind of behaviour (see enemies/__init__.py); each
                  says how it comes in, what it does, how it's drawn, what a stomp
                  does to it, and what the hero should do about it (`response`)
    planners.py   paths for things passing by, planned never to touch him
    games.py      each game's tuning (SMW's from its disassembly; SMB1 and SMB3
                  share it for now)
    common.py     what all of it shares: SAFE_GAP and the geometry helpers
"""
from ..scene import GROUND_Y, H, W  # noqa: F401  (for the tools)
from .common import CLEAR, SAFE_GAP, _check, _hue_shift, _touches, _visible, arc, art_height, contact_f, edge_gap, minute_of  # noqa: F401
from .enemies import Enemy, enemy_class, make_enemy  # noqa: F401
from .games import Tuning, tuning  # noqa: F401
from .hero import Hero  # noqa: F401
from .scene import MARIO_SKY, SCENES_FILE, THEME_FILE, MarioScene  # noqa: F401
