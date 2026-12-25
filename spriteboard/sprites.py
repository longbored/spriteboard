"""A sprite: an RGBA image, drawn as it is or mirrored."""

from PIL import Image


def pixels(image):
    """Row-major pixels across both the Pi's older Pillow and the current release."""
    if hasattr(image, "get_flattened_data"):
        return image.get_flattened_data()
    return image.getdata()


def keyed_pixels(image, keys):
    """RGBA pixels with the given RGB colors made fully transparent."""
    return [(0, 0, 0, 0) if p[:3] in keys else p for p in pixels(image)]


class Sprite:
    def __init__(self, image):
        self.image = image.convert("RGBA")
        self.w, self.h = self.image.size
        self._flipped = None

    @classmethod
    def from_image(cls, image):
        return cls(image)

    def get(self, flip=False):
        if not flip:
            return self.image
        if self._flipped is None:
            self._flipped = self.image.transpose(Image.FLIP_LEFT_RIGHT)
        return self._flipped
