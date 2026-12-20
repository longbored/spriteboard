"""A board of bare floors, for the tests: no sheets, and who's in it is a plain block, only for
its size."""

from types import SimpleNamespace

from PIL import Image

from spriteboard.mario.stage import Level, Stage
from spriteboard.mario.theme import EnemyKind
from spriteboard.scene import H, W
from spriteboard.sheets import Look
from spriteboard.sprites import Sprite


def block(h=16):
    return Sprite(Image.new("RGBA", (16, h), "white"))


NOTHING = Sprite(Image.new("RGBA", (W, H)))  # a scene with nothing in it


WALKER = EnemyKind(
    {"walk": [block(), block()], "squished": block(8), "_spec": {}}, {}, True, "walk"
)


def blank_theme(mix=None, kinds=("a",), scenes=2, **facts):
    """What MarioScene loads, for one level of bare scenes with this mix of enemies."""
    stages = [
        Stage("a level", i, 0, 0, 48, image=NOTHING, sky=(0, 0, 0), enemies=mix or {}, **facts)
        for i in range(scenes)
    ]
    look = Look(stand=block(), walk=[block()], spin=[block()])
    return SimpleNamespace(
        levels=[Level("a level", game="SMW", sheet="", stages=stages, one_of=[])],
        piece_seconds=180,
        shuffle=False,
        cast_weights=[1],
        casts={},
        cast_of=lambda game: [look],
        oneup_for=lambda game, where=None: {
            "label": block(8),
            "looks": {},
            "chance": 0,
            "frames": {"walk": [block()]},
            "spec": {"sheet": "smw/a", "size": 16, "frame": [0, 0], "label": [16, 0, 16, 8]},
        },
        bubble=lambda game: None,
        ghost_doors={},
        enemy_kinds=dict.fromkeys(kinds, WALKER),
        enemy_every=[15, 45],
        level_catalog=SimpleNamespace(group=lambda game, name: None),
        stars={},
        puffs={},
        splashes={},
        sprays={},
    )
