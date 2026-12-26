"""FO3's and FNV's height maps (`x_p.dds` beside `x_n.dds`): red, 0 low to 255 high, as Community Shaders reads depth
from the alpha of FO4's shine map, so the values are kept as they are.

See: docs/fork/fo4_shader_mods.md#height
"""

import functools
import io
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.texture.spec_mask import MIN_RANGE

NORMAL, HEIGHT = '_n.dds', '_p.dds'


def beside(normal: str) -> str:
    """The height map path of normal map `normal`; empty for another texture."""
    return normal[:-len(NORMAL)] + HEIGHT if normal.lower().endswith(NORMAL) else ''


def pixels(data: bytes, size: tuple = None) -> np.ndarray:
    """The heights (h, w uint8) of height map DDS `data`, at `size` (width, height; its own by default)."""
    image = Image.open(io.BytesIO(data)).convert('RGB').getchannel('R')
    if size and image.size != tuple(size):
        shrinks = size[0] <= image.width and size[1] <= image.height
        image = image.resize(size, Image.BOX if shrinks else Image.BILINEAR)
    return np.asarray(image)


@functools.lru_cache(maxsize=None)
def _varies(path: str, size: int, mtime: int) -> bool:
    """Whether the heights in file `path` differ by MIN_RANGE or more."""
    return int(np.ptp(pixels(Path(path).read_bytes()))) >= MIN_RANGE


def usable(path: Path) -> bool:
    """Whether `path` is a height map that is not flat (a pack's placeholder); each file read once."""
    if not path.is_file():
        return False
    stat = path.stat()
    return _varies(str(path), stat.st_size, stat.st_mtime_ns)
