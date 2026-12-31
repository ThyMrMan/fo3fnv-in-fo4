"""FNV's face textures without the lashes and eye slit painted round the eye holes.

FNV paints a head's texture with the eyes open: the lash line, the lid's edge
and the slit itself cover the rows of triangles round each eye hole. FO4's
upper lid is folded away while the eye is open, so its whole skin landed on
that dark strip. FO4's own face texture and lash meshes draw those features;
only FNV's skin colour is wanted, so the strip is filled from the skin round it.

See: docs/fork/fo4_facegen_plan.md#eye-paint
"""

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_fill_holes
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from fo4_import.face.bake import open_loops
from fo4_import.face.fnv_head import FnvHead
from fo4_import.face.memo import by_content

#: Rows of triangles round an eye hole FNV paints lashes, lid edge or eye shadow on.
PAINTED_ROWS = 3
#: The four neighbours of a texel (row, column).
BESIDE = ((0, 1), (0, -1), (1, 0), (-1, 0))


def eye_holes(points: np.ndarray, tris: np.ndarray) -> tuple:
    """(per vertex its welded group, [the groups round each eye hole: an open loop on one side of the face])."""
    weld, loops = open_loops(points, tris)
    across = np.zeros(weld.max() + 1)
    across[weld] = points[:, 0]
    return weld, [loop for loop in loops if across[loop].min() > 0 or across[loop].max() < 0]


def eye_rows(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Per triangle, whether it is in the PAINTED_ROWS round an eye hole."""
    weld, holes = eye_holes(points, tris)
    near = np.zeros(weld.max() + 1, bool)
    for hole in holes:
        near[hole] = True
    corners, rows = weld[tris], np.zeros(len(tris), bool)
    for _ in range(PAINTED_ROWS):
        rows = near[corners].any(1)
        near[corners[rows]] = True
    return rows


@by_content
def painted(points: np.ndarray, tris: np.ndarray, uvs: np.ndarray, shape: tuple) -> np.ndarray:
    """The texels [rows, columns] of a `shape` head texture in eye_rows or an eye hole, off the image's border;
    kept per process (memo)."""
    image = Image.new('1', (shape[1], shape[0]))
    draw = ImageDraw.Draw(image)
    for corners in uvs[tris[eye_rows(points, tris)]] * (shape[1], shape[0]) - 0.5:
        draw.polygon([tuple(c) for c in corners], fill=1, outline=1)
    mask = binary_fill_holes(np.asarray(image))
    mask[[0, -1]] = mask[:, [0, -1]] = False
    return mask


@by_content
def filled(image: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """`image` [rows, columns, channels] with the texels of `mask` (none on the border) smoothly filled from those
    round them: each the mean of its four neighbours. Kept per process (memo)."""
    rows, cols = np.nonzero(mask)
    count, at = len(rows), np.full(mask.shape, -1)
    at[mask] = np.arange(count)
    around, inside, other = np.zeros((count, image.shape[2])), [], []
    for down, right in BESIDE:
        beside = at[rows + down, cols + right]
        around += np.where(beside[:, None] < 0, image[rows + down, cols + right], 0.0)
        inside.append(np.nonzero(beside >= 0)[0])
        other.append(beside[beside >= 0])
    inside, other = np.concatenate(inside), np.concatenate(other)
    links = coo_matrix((np.full(len(inside), -1.0), (inside, other)), (count, count)).tocsc()
    links.setdiag(float(len(BESIDE)))
    out = image.astype(float)
    if count:
        out[mask] = spsolve(links, around).reshape(count, -1)
    return out


def cleared(fnv: FnvHead, pieces: tuple) -> tuple:
    """fnv_face's `pieces` (images in `fnv`'s UVs, or None) without eye paint."""
    return tuple(None if piece is None else filled(piece, painted(fnv.mean, fnv.triangles, fnv.uvs, piece.shape[:2]))
                 for piece in pieces)
