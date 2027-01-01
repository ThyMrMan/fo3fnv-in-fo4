"""How far apart two versions of an object look: the share of their outlines they have in common and their colors'
distance, from four sides, with words for it.

See: docs/fork/fo4_model_compare.md#measures
"""

from typing import NamedTuple

import moderngl
import numpy as np
from PIL import Image

from fo4_import.app.preview.render import Camera, Renderer
from fo4_import.app.preview.scene import bounds

#: The side of a measured picture, and of the squares its colors are averaged over.
SIDE, CELL = 192, 12
#: The side of a picture to look at.
PORTRAIT = 360
#: The turns an object is measured from, in degrees.
TURNS = (35, 125, 215, 305)
#: The height and nearness versions are seen from, here and in the window (Camera).
PITCH, ZOOM = 25.0, 3.1
#: ((least shared outline, most color distance), what two versions that near are called), the nearest first.
WORDS = (((0.97, 4.0), 'hard to notice'), ((0.94, 9.0), 'small change'), ((0.88, 18.0), 'clear change'))
FAR = 'different look'
#: sRGB to XYZ, by row, over the white point.
XYZ = np.array([(0.4124, 0.3576, 0.1805), (0.2126, 0.7152, 0.0722), (0.0193, 0.1192, 0.9505)]) / [[0.9505], [1.0], [1.089]]


class Difference(NamedTuple):
    """`outline`: the shared share of two outlines (1: the same); `color`: the mean Lab distance where both are."""
    outline: float
    color: float

    def words(self) -> str:
        """What the difference is called."""
        return next((name for (outline, color), name in WORDS if self.outline >= outline and self.color <= color), FAR)


class Studio:
    """An off-screen renderer that pictures versions alike."""

    def __init__(self):
        """Open the off-screen context."""
        self.ctx = moderngl.create_standalone_context(require=330)
        self.fbo = self.ctx.framebuffer([self.ctx.renderbuffer((SIDE, SIDE), 4)], self.ctx.depth_renderbuffer((SIDE, SIDE)))
        self.renderer = Renderer(self.ctx)

    def pictures(self, shown, about: tuple) -> list:
        """[(color, which pixels it covers)] of `shown` (trial.Shown) from each of TURNS, the view about `about`."""
        self.renderer.upload(shown.parts, shown.surfaces)
        out = []
        for yaw in TURNS:
            self.renderer.draw(self.fbo, Camera(yaw, PITCH, ZOOM, about=about))
            color = np.frombuffer(self.fbo.read(components=3, alignment=1), np.uint8).reshape(SIDE, SIDE, 3)
            self.renderer.draw(self.fbo, Camera(yaw, PITCH, ZOOM, about=about), solid=True)
            depth = np.frombuffer(self.fbo.read(components=1, attachment=-1, dtype='f4'), np.float32)
            out.append((color, depth.reshape(SIDE, SIDE) < 1.0))
        return out

    def difference(self, one, other) -> Difference:
        """The Difference of two trial.Shown, both viewed about `one`."""
        about = bounds(one.parts)
        pairs = list(zip(self.pictures(one, about), self.pictures(other, about)))
        shared = [(a & b).sum() / max((a | b).sum(), 1) for (_, a), (_, b) in pairs]
        return Difference(float(np.mean(shared)), float(np.mean([apart(p, q, a & b) for (p, a), (q, b) in pairs])))

    def portrait(self, shown, about) -> Image.Image:
        """A PORTRAIT picture of trial.Shown `shown`, the view about `about`."""
        size = PORTRAIT, PORTRAIT
        fbo = self.ctx.framebuffer([self.ctx.renderbuffer(size, 4)], self.ctx.depth_renderbuffer(size))
        self.renderer.upload(shown.parts, shown.surfaces)
        self.renderer.draw(fbo, Camera(pitch=PITCH, zoom=ZOOM, about=bounds(about.parts)))
        made = Image.frombytes('RGB', size, fbo.read(components=3, alignment=1))
        fbo.release()
        return made.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def apart(one: np.ndarray, other: np.ndarray, where: np.ndarray) -> float:
    """The mean Lab distance of two pictures' colors, averaged over CELL squares, each weighed by its pixels `where`."""
    weight = _cells(where[..., None].astype(float))
    if not weight.any():
        return 0.0
    first, second = (_cells(p * where[..., None].astype(float)) / np.maximum(weight, 1) for p in (one, other))
    return float(np.average(np.linalg.norm(lab(first) - lab(second), axis=-1), weights=weight[..., 0]))


def _cells(picture: np.ndarray) -> np.ndarray:
    """`picture` summed over CELL squares."""
    n = SIDE // CELL
    return picture.reshape(n, CELL, n, CELL, -1).sum(axis=(1, 3))


def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB colors (0 to 255) in CIE Lab."""
    c = rgb / 255.0
    xyz = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92) @ XYZ.T
    x, y, z = np.moveaxis(np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116), -1, 0)
    return np.stack([116 * y - 16, 500 * (x - y), 200 * (y - z)], axis=-1)
