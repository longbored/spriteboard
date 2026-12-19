"""The base scene: the panel's size and the clock.

A theme draws the scene in `render(now, dt)`, which advances the animation by dt real seconds
and returns a WxH RGB image; `now` is the (possibly simulated) local time the clock shows.
"""

from . import font, panel

# The scene's size, as the panel has room for: from the 64x32 it's picked by to 128x128. A
# bigger one shows more to the right and above; the ground is the same 7 rows at its foot.
W, H = panel.fit(*panel.current(), panel.scale())
WIDER = W - panel.LEAST_W  # columns more than the 64 a scene is picked by
ABOVE = H - panel.LEAST_H  # rows more than the 32 a scene is picked by
REACH = min(ABOVE, 32)  # of which he can jump up into: what he's to land on is no higher
GROUND_Y = H - 7  # first ground row; sprites stand on the one above
CLOCK_COLOR = (255, 236, 190)


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def clock_options(cfg):
    """What a config's "clock" asks for, as a Scene takes it."""
    clock = cfg.get("clock", {})
    return {
        "clock_size": clock.get("size", "small"),
        "clock_corner": clock.get("corner", "top-left"),
        "clock_hours": clock.get("hours", 12),
    }


class Scene:
    """What every theme shares: the clock."""

    def __init__(self, clock_size="small", clock_corner="top-left", clock_hours=12):
        self.clock_size, self.clock_corner = clock_size, clock_corner
        self.clock_hours = clock_hours
        self.t = 0.0

    def _clock_text(self, now):
        hour = f"{now.hour:02d}" if self.clock_hours == 24 else now.hour % 12 or 12
        colon = ":" if now.second % 2 == 0 else " "
        return f"{hour}{colon}{now.minute:02d}"

    def _clock_size(self, text):
        if self.clock_size == "large":
            return font.text_width(text), font.HEIGHT
        if self.clock_size in font.HUD:
            _, h, outlined = font.HUD[self.clock_size]
            bare = 0 if outlined else 2  # sized as if outlined: see _draw_clock
            return font.hud_width(self.clock_size, text) - bare, h - bare
        return font.tiny_width(text), font.TINY_HEIGHT

    def _draw_clock(self, img, now, pos=None):
        text = self._clock_text(now)
        # a game's own digits: its white
        color = font.HUD_WHITE.get(self.clock_size, CLOCK_COLOR)
        tw, th = self._clock_size(text)
        if pos:
            x, y = pos
        else:
            corner = self.clock_corner
            x = {"left": 1, "right": W - 1 - tw, "center": (W - tw) // 2}[corner.split("-")[-1]]
            y = 1 if corner.startswith("top") else H - 1 - th
        if self.clock_size in font.HUD:

            def draw(*a, **k):
                return font.draw_hud(self.clock_size, *a, **k)

            if not font.HUD[self.clock_size][2]:
                # digits with no outline (SMB1's) fill the box the outlined ones'
                # outlines reach, so they line up with them in the corner
                x, y = x - 1, y - 1
        else:
            draw = {"large": font.draw_text}.get(self.clock_size, font.draw_tiny)
        draw(img, text, x, y, color, outline=(0, 0, 0))


class ClockScene(Scene):
    """Just the clock, on black: what the board shows when its sheets don't make up a scene."""

    def render(self, now, dt):
        from PIL import Image

        img = Image.new("RGB", (W, H))
        self._draw_clock(img, now)
        return img
