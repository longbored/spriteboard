"""The enemies, one class per kind of behavior.

An enemy's entry in the theme (`sprites/mario.json`, "enemies") names its
`"behavior"`; `make_enemy` builds the class registered for it. To add a kind of
enemy that does something new: subclass `Enemy` (enemies/base.py) in the module
that fits (or a new one), list its behavior name(s) in `BEHAVIORS`, add the class
to `CLASSES` below, and give it an entry in the theme. A new enemy that behaves like
an existing one needs only the theme entry.
"""

from .base import SKIP, Enemy
from .bass import BossBass
from .bowser import BowserFlames
from .bros import Bro, BusterBeetle, Ptooie, Spike
from .dinos import DinoRhino, DinoTorch
from .fliers import Bullet, Fuzzy, Grinder, Paratroopa, SuperKoopa, Swooper
from .giants import MegaMole, Porcupuffer
from .goombas import Bomber, ParaGoomba
from .items import OneUp, Star
from .passers import (
    Arc,
    Beetle,
    BigBubble,
    Blooper,
    Boo,
    Bubble,
    Climber,
    Dozer,
    FireSnake,
    Fishbone,
    FishinBoo,
    Flame,
    Flier,
    Hopper,
    Leaper,
    Overhead,
    Swimmer,
    Thwimp,
    Thwomp,
    Wave,
    Zigzag,
)
from .risers import Koopaling, RockyWrench
from .shells import BobOmb, Galoomba, Koopa, ParaBobOmb, ParaGaloomba, Rex, Shelled
from .throwers import Chuck, Magikoopa
from .troopas import FlyingTroopa, HoppingTroopa, SweepingTroopa
from .walkers import BonyBeetle, DryBones, LilSparky, MontyMole, Ninji, Walker

CLASSES = (
    Walker,
    Arc,
    Swimmer,
    Beetle,
    Dozer,
    Flame,
    Blooper,
    Flier,
    Overhead,
    Thwimp,
    Thwomp,
    FireSnake,
    Hopper,
    Boo,
    Zigzag,
    Bubble,
    Leaper,
    Bullet,
    Grinder,
    Fuzzy,
    SuperKoopa,
    Swooper,
    Paratroopa,
    DryBones,
    MontyMole,
    LilSparky,
    Ninji,
    Magikoopa,
    Chuck,
    RockyWrench,
    Koopaling,
    BowserFlames,
    OneUp,
    Star,
    BonyBeetle,
    Fishbone,
    FishinBoo,
    Climber,
    ParaGaloomba,
    Wave,
    Bro,
    Spike,
    BusterBeetle,
    Ptooie,
    ParaGoomba,
    Bomber,
    BigBubble,
    BossBass,
    HoppingTroopa,
    FlyingTroopa,
    SweepingTroopa,
    DinoRhino,
    DinoTorch,
    MegaMole,
    Porcupuffer,
)
BY_BEHAVIOR = {b: cls for cls in CLASSES for b in cls.BEHAVIORS}

# What the rest of the package takes from here (Enemy and SKIP are base.py's)
__all__ = ["BY_BEHAVIOR", "CLASSES", "SKIP", "Enemy", "enemy_class", "make_enemy"]


def enemy_class(behavior, frames):
    """The class for a behavior named in the theme ("walk", or none: a walker, which
    its theme entry says more about: frames, the enemy's cut frames with "_spec")."""
    spec = frames.get("_spec", {})
    cls = BY_BEHAVIOR.get(behavior, Walker)
    if cls is ParaGaloomba and spec.get("explodes"):
        return ParaBobOmb  # (a Para-Bomb)
    if cls is Walker:
        if "naked_walk" in frames:
            return Koopa  # slides out of its shell
        if spec.get("stomped") == "shrink":
            return Rex  # squashed small
        if spec.get("stomped") == "flip":
            return BobOmb if spec.get("explodes") else Galoomba  # flipped on its back
        if "shell" in frames:
            return Shelled  # a shell
    return cls


def make_enemy(kind, frames, faces_left, x, direction, behavior="walk", tune=None):
    """An enemy of this kind (frames: its cut frames, with "_spec", its theme entry;
    tune: its game's tuning)."""
    cls = enemy_class(behavior, frames)
    return cls(kind, frames, faces_left, x, direction, behavior, tune=tune)
