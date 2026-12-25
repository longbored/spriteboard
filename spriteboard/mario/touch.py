"""Whether an enemy touches the hero, by what's drawn: a pixel of its body over a pixel of
him. Only bodies count here, not shots (`hazards`) or what sticks to him."""

from PIL import ImageChops

from . import pose
from .common import LAND_ON


def overlap(a, b):
    """Pixels two (image, x, y) things share: (count, (x0, y0, x1, y1) box), or (0, None)."""
    (ia, xa, ya), (ib, xb, yb) = a, b
    x0, y0 = max(xa, xb), max(ya, yb)
    x1, y1 = min(xa + ia.width, xb + ib.width), min(ya + ia.height, yb + ib.height)
    if x0 >= x1 or y0 >= y1:
        return 0, None
    ma = (
        ia.getchannel("A")
        .crop((x0 - xa, y0 - ya, x1 - xa, y1 - ya))
        .point(lambda v: 255 if v else 0)
    )
    mb = (
        ib.getchannel("A")
        .crop((x0 - xb, y0 - yb, x1 - xb, y1 - yb))
        .point(lambda v: 255 if v else 0)
    )
    both = ImageChops.multiply(ma, mb)
    n = both.histogram()[255]
    if not n:
        return 0, None
    bx = both.getbbox()
    return n, (x0 + bx[0], y0 + bx[1], x0 + bx[2], y0 + bx[3])


def meant(hero, e):
    """Whether a touch is fine: harmless, he has the star, or he's coming down on its head."""
    if e.touch_ok(hero) or hero.star > 0:
        return True
    # off a stomp it's fine too, but not off a flashing shell: that goes on moving, and can
    # catch him on the way down
    if hero.state == "bounce" and getattr(e, "state", None) != "disco":
        return True
    return hero.airborne and hero.lift >= e.lift + e.height - LAND_ON - 1


def touching(scene):
    """[(enemy, pixels, box)] for each enemy touching him when it shouldn't."""
    hero = scene.hero
    me = pose.body(hero)
    if me is None:
        return []
    out = []
    for e in [*scene.walking_off, *([scene.enemy] if scene.enemy else [])]:
        if meant(hero, e):
            continue
        body = e.body()
        n, box = overlap(me, body) if body else (0, None)
        if n:
            out.append((e, n, box))
    return out
