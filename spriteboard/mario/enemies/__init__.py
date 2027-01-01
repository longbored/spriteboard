"""The enemies, one class per kind of behavior. A theme entry's `"behavior"` names the
class (`BEHAVIORS`, listed in `CLASSES` below); `make_enemy` builds it."""

from .base import SKIP, Enemy
from .bass import BossBass
from .bowser import BowserFlames
from .bros import BoomerangBro, FireBro, HammerBro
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
    PushingBlooper,
    Swimmer,
    Thwimp,
    Thwomp,
    Wave,
    Zigzag,
)
from .risers import Koopaling, RockyWrench
from .shells import BobOmb, Galoomba, Koopa, MechaKoopa, ParaBobOmb, ParaGaloomba, Rex, Shelled
from .smb3_throwers import BusterBeetle, Ptooie, Spike
from .stretch import Stretch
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
    PushingBlooper,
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
    HammerBro,
    BoomerangBro,
    FireBro,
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
    Stretch,
    MechaKoopa,
)
BY_BEHAVIOR = {b: cls for cls in CLASSES for b in cls.BEHAVIORS}

__all__ = ["BY_BEHAVIOR", "CLASSES", "SKIP", "Enemy", "enemy_class", "make_enemy"]


def enemy_class(behavior, frames):
    """The class for a theme behavior; "walk" or none is a walker, which its frames
    (with "_spec", its theme entry) say more about."""
    spec = frames.get("_spec", {})
    cls = BY_BEHAVIOR.get(behavior, Walker)
    if cls is ParaGaloomba and spec.get("explodes"):
        return ParaBobOmb
    if cls is Walker:
        if "naked_walk" in frames:
            return Koopa
        if spec.get("stomped") == "shrink":
            return Rex
        if spec.get("stomped") == "flip":
            return BobOmb if spec.get("explodes") else Galoomba
        if "shell" in frames:
            return Shelled
    return cls


def make_enemy(kind, frames, faces_left, x, direction, behavior="walk", tune=None):
    """An enemy of this kind (frames: its cut frames, with "_spec"; tune: its game's)."""
    cls = enemy_class(behavior, frames)
    return cls(kind, frames, faces_left, x, direction, behavior, tune=tune)
