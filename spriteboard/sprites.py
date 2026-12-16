"""A sprite: an RGBA image, drawn as it is or mirrored."""

from PIL import Image


class Sprite:
    def __init__(self, image):
        self.image = image.convert("RGBA")
        self.w, self.h = self.image.size
        self._flipped = None

    @classmethod
    def from_image(cls, image):
        return cls(image)

    def get(self, flip=False):
        """The sprite image, mirrored if flip."""
        if not flip:
            return self.image
        if self._flipped is None:
            self._flipped = self.image.transpose(Image.FLIP_LEFT_RIGHT)
        return self._flipped
