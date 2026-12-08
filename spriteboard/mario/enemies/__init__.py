"""The enemies, one class per kind of behaviour.

An enemy's entry in the theme (`sprites/mario.json`, "enemies") names its
`"behaviour"`; `make_enemy` builds the class registered for it. To add a kind of
enemy that does something new: subclass `Enemy` (enemies/base.py) in the module
that fits (or a new one), list its behaviour name(s) in `BEHAVIOURS`, add the class
to `CLASSES` below, and give it an entry in the theme. A new enemy that behaves like
an existing one needs only the theme entry.
"""
from .base import SKIP, Enemy
from .bowser import BowserFlames
from .bros import Bro, BusterBeetle, Ptooie, Spike
from .goombas import Bomber, ParaGoomba
from .fliers import Bullet, Grinder, Paratroopa, SuperKoopa, Swooper
from .shells import BobOmb, Galoomba, Koopa, ParaBobOmb, ParaGaloomba, Rex, Shelled
from .walkers import BonyBeetle, DryBones, MontyMole, Walker
from .items import OneUp, Star
from .passers import (Arc, BigBubble, Blooper, Boo, Bubble, Climber, Dozer, Fishbone, FishinBoo, Flame, Flier, Hopper, Leaper,
                      Overhead, Passer, Swimmer, Thwimp, Wave, Zigzag)
from .risers import Koopaling, RockyWrench
from .throwers import Chuck, Magikoopa

CLASSES = (Walker, Arc, Swimmer, Dozer, Flame, Blooper, Flier, Overhead, Thwimp, Hopper, Boo, Zigzag, Bubble,
           Leaper, Bullet, Grinder, SuperKoopa, Swooper, Paratroopa, DryBones, MontyMole, Magikoopa, Chuck,
           RockyWrench, Koopaling, BowserFlames, OneUp, Star, BonyBeetle, Fishbone, FishinBoo, Climber,
           ParaGaloomba, Wave, Bro, Spike, BusterBeetle, Ptooie, ParaGoomba, Bomber,
           BigBubble)
BY_BEHAVIOUR = {b: cls for cls in CLASSES for b in cls.BEHAVIOURS}


def enemy_class(behaviour, frames):
    """The class for a behaviour named in the theme ("walk", or none: a walker, which
    its theme entry says more about: frames, the enemy's cut frames with "_spec")."""
    spec = frames.get("_spec", {})
    cls = BY_BEHAVIOUR.get(behaviour, Walker)
    if cls is ParaGaloomba and spec.get("explodes"):
        return ParaBobOmb      # (a Para-Bomb)
    if cls is Walker:
        if "naked_walk" in frames:
            return Koopa           # slides out of its shell
        if spec.get("stomped") == "shrink":
            return Rex             # squashed small
        if spec.get("stomped") == "flip":
            return BobOmb if spec.get("explodes") else Galoomba     # flipped on its back
        if "shell" in frames:
            return Shelled         # a shell
    return cls


def make_enemy(kind, frames, faces_left, x, direction, behaviour="walk", tune=None):
    """An enemy of this kind (frames: its cut frames, with "_spec", its theme entry;
    tune: its game's tuning)."""
    cls = enemy_class(behaviour, frames)
    return cls(kind, frames, faces_left, x, direction, behaviour, tune=tune)
