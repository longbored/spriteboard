"""The 'mario' theme: the hero walks through pieces of levels, stomping enemies.

A non-interactive loop; each scene is drawn over its level's own sky, at any hour.
The panel is only 32 rows, with 7 of ground: to land on a 16px Goomba (or a 24px Koopa) the
hero goes partly off the top for a moment.
"""

from ..scene import W
from .common import art_height, in_view_at, minute_of
from .scene import MarioScene
from .theme import THEME_FILE

__all__ = ["THEME_FILE", "MarioScene", "W", "art_height", "in_view_at", "minute_of"]
