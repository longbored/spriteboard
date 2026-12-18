"""The 'mario' theme: the hero walks through pieces of levels, stomping enemies.

A non-interactive loop. Each scene is drawn over its level's own sky (and, for
SMW, the level's own background), as the game draws it, at any hour.

The loop: the hero walks in from one side and wanders. Every so often an enemy
walks on from either side. The hero watches it come in a way, then heads for
it, jumps and lands on it: a Goomba flattens; a Koopa drops into its shell,
which the hero then kicks off the screen. Instead of a score, the clock pops
up out of the stomped enemy, floats to the top of the panel and stays there
until the next stomp. After about a minute on a piece (piece_minutes) the hero
walks off one edge (mostly the nearer) and the next piece starts, with him
walking on from the other edge: pieces from every level are shuffled together
(or, with "order": "levels", played level by level). Each piece goes to a
member of the cast picked at random ("cast_weights": Mario more often than
Luigi).

A piece with no sky in it (underground, castle) is "indoors": enemies use the
level's indoor colors ("indoor": "underground" by default, or "castle") if the
theme gives them.

The panel is only 32 rows, with 7 of ground: to land on a 16px Goomba (or a
24px Koopa) the hero goes partly off the top for a moment. A taller hero (SMW's
22px Mario) jumps less high over its head, so as little as can be goes off.

Where things are:

    theme.py      Theme: the levels, enemies and everything else, loaded
    stage.py      Level and Stage: one 64x32 scene, what it's like and who comes in
    tiles.py      drawing a scene from its tiles
    playlist.py   Playlist: which scene comes next
    director.py   Director: who comes in and when, the minute's enemy too (each
                  kind's class brings itself in)
    scene.py      MarioScene: the board as it runs, with the hero and what's on
    hero.py       Hero: how he moves
    responses.py  Responses: his ways of dealing with an enemy
    riding.py     Ride: on a Para-Beetle's back
    bass_jump.py  BassJump: his jump onto a Boss Bass's head
    jumps.py      how each kind of jump of his goes: dry, wading, in a waterfall
    donuts.py     SMB3's donut lifts: falling under him, and how he keeps off them
    pose.py       how he's drawn
    enemies/      one class per kind of behavior (see enemies/__init__.py); each
                  says how it comes in, what it does, how it's drawn, what a stomp
                  does to it, and what the hero should do about it (`response`)
    planners.py   paths for things passing by, planned never to touch him
    touch.py      whether an enemy touches him, by what's drawn
    games.py      each game's tuning, from its disassembly (SMB1 and SMB3 take
                  SMW's where they don't set their own)
    common.py     what all of it shares: SAFE_GAP and the geometry helpers
"""

from ..scene import W
from .common import _visible, art_height, minute_of
from .scene import MarioScene
from .theme import THEME_FILE

# What's used from outside as spriteboard.mario.<name> (the studio, main.py, demo.py, the tools)
__all__ = ["THEME_FILE", "MarioScene", "W", "_visible", "art_height", "minute_of"]
