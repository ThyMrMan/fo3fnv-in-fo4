"""The brows of a converted face: FNV's own, with Fallout 4's left out.

HumanRace gives each face its sex's default brow unless the NPC lists another, so the face FNV's color goes on is one
drawn without a brow (face). FNV paints a brow on every head skin and lays a mesh over it for some people. Fallout 4's
face stands for FNV's stock skin, so the stock skin's brows are moved to the race's skin (carried), which is drawn.

See: docs/fork/fo4_facegen_plan.md#fnv-brows
"""

import numpy as np
from PIL import Image

from fo4_import.face.eye_paint import eye_holes, filled
from fo4_import.face.fnv_head import FnvHead
from fo4_import.face.memo import by_content
from fo4_import.face.sculpt import CACHE
from fo4_import.face.texture import texel_points

#: A painted brow's box, head units from an FNV eye hole: past its inner and outer corners, and heights over its top.
INWARD, OUTWARD, HEIGHTS = 0.5, 0.6, (0.2, 1.3)
#: How far behind an eye hole the box reaches: the back of the skull is as high.
BEHIND = 3.0
#: The square size the box is drawn at, then scaled to a texture's.
SIZE = 1024


def basis_path(female: bool = False):
    """The cached face of one sex without a brow."""
    return CACHE / f'browless_face_{"female" if female else "male"}.npz'


def face(female: bool) -> np.ndarray:
    """The tint basis' baseline face (RGBA) without its brow."""
    with np.load(basis_path(female)) as kept:
        return kept['face']


@by_content
def over_eyes(points: np.ndarray, tris: np.ndarray, uvs: np.ndarray) -> np.ndarray:
    """The texels [SIZE, SIZE] of a head's texture in the box over each eye hole, off the border; kept per process."""
    rows, cols, where = texel_points(points, uvs, tris, SIZE)
    weld, holes = eye_holes(points, tris)
    mask = np.zeros((SIZE, SIZE), bool)
    for hole in holes:
        rim = points[np.isin(weld, hole)]
        inner, outer = np.abs(rim[:, 0]).min(), np.abs(rim[:, 0]).max()
        across, up = where[:, 0] * np.sign(rim[0, 0]), where[:, 2] - rim[:, 2].max()
        inside = ((across > inner - INWARD) & (across < outer + OUTWARD) & (up > HEIGHTS[0]) & (up < HEIGHTS[1])
                  & (where[:, 1] > rim[:, 1].min() - BEHIND))
        mask[rows[inside], cols[inside]] = True
    mask[[0, -1]] = mask[:, [0, -1]] = False
    return mask


@by_content
def unpainted(skin: np.ndarray, points: np.ndarray, tris: np.ndarray, uvs: np.ndarray) -> np.ndarray:
    """Head texture `skin`, its brows filled in; kept per process."""
    mask = Image.fromarray(over_eyes(points, tris, uvs)).resize(skin.shape[1::-1], Image.NEAREST)
    return filled(skin, np.asarray(mask))


def carried(fnv: FnvHead, pieces: tuple) -> tuple:
    """fnv_face's `pieces`, the stock skin's brows moved to the race's skin."""
    stock, offset, race = pieces
    bare = unpainted(stock, fnv.mean, fnv.triangles, fnv.uvs)
    return bare, offset, stock - bare + (0 if race is None else race)
