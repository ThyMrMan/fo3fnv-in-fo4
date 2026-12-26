"""A FaceGen head taking another shape, and its stored normals following the shape.

`moved` puts every part of one FaceGeom NIF where another's stands, lit the
same (the same NPC's head built twice: the same parts, in order). `relit`
turns each stored normal, tangent and bitangent as the surface under it turned
between the unshaped head and this one; facegeom.build and bake move positions only, so
theirs still light the unshaped head.

See: docs/fork/fo4_facegen_plan.md#stored-normals
"""

import struct

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from fo4_import.face.bake import FACE_PARTS, WELD_DISTANCE, positions, triangles, vertex_layout, with_positions
from fo4_import.nif import file as nif_file
from fo4_import.nif.blocks import VA_NORMAL, VA_TANGENT

#: The shape blocks of a FaceGeom NIF.
SHAPES = ('BSSubIndexTriShape', 'BSTriShape')
#: Bytes from a vertex's bitangent x to its normal, by whether it is full precision: over it and the UV.
TO_NORMAL = {True: 8, False: 6}


# ---------------------------------------------------------------------------
# Stored vectors
# ---------------------------------------------------------------------------

def shapes(nif) -> list:
    """The block indices of a FaceGeom NIF's head parts."""
    return [i for i, (kind, raw) in enumerate(nif.blocks) if kind in SHAPES and isinstance(raw, bytes)]


def face_part(nif_bytes: bytes) -> bytes:
    """A FaceGeom NIF's face, as its shape block."""
    nif = nif_file.read(nif_bytes)
    blocks = (nif.blocks[i][1] for i in shapes(nif))
    return next(raw for raw in blocks if nif.strings[struct.unpack_from('<i', raw)[0]] in FACE_PARTS)


def _vertices(raw: bytes) -> tuple:
    """(vertex bytes [vertex, stride], bitangent x offset, full precision)."""
    start, stride, count, full = vertex_layout(raw)
    return np.frombuffer(raw, np.uint8, count * stride, start).reshape(count, stride), 12 if full else 6, full


def vectors(raw: bytes) -> 'np.ndarray | None':
    """A shape's stored [normal, tangent, bitangent] per vertex, [3, vertex, 3]; None for one storing neither."""
    flags = struct.unpack_from('<Q', raw, vertex_layout(raw)[0] - 18)[0] >> 44
    if not flags & VA_NORMAL or not flags & VA_TANGENT:
        return None
    data, x_at, full = _vertices(raw)
    n = x_at + TO_NORMAL[full]
    signed = data[:, n:n + 8].astype(float) / 127.5 - 1
    x = data[:, x_at:x_at + (4 if full else 2)].copy().view('<f4' if full else '<f2').astype(float)
    return np.stack([signed[:, :3], signed[:, 4:7], np.column_stack([x, signed[:, 3], signed[:, 7]])])


def with_vectors(raw: bytes, turned: np.ndarray) -> bytes:
    """`raw` storing `turned` (as vectors gives them)."""
    data, x_at, full = _vertices(raw)
    out, n, start = data.copy(), x_at + TO_NORMAL[full], vertex_layout(raw)[0]
    stored = np.clip(np.rint((turned + 1) * 127.5), 0, 255).astype(np.uint8)
    out[:, n:n + 3], out[:, n + 4:n + 7] = stored[0], stored[1]
    out[:, n + 3], out[:, n + 7] = stored[2][:, 1], stored[2][:, 2]
    x = np.ascontiguousarray(turned[2][:, :1].astype('<f4' if full else '<f2'))
    out[:, x_at:x_at + x.itemsize] = x.view(np.uint8)
    return raw[:start] + out.tobytes() + raw[start + out.size:]


# ---------------------------------------------------------------------------
# The surface
# ---------------------------------------------------------------------------

def welded(points: np.ndarray) -> np.ndarray:
    """Per point, its group: points within WELD_DISTANCE, chained."""
    pairs = cKDTree(points).query_pairs(WELD_DISTANCE, output_type='ndarray')
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(points),) * 2)
    return connected_components(graph, directed=False)[1]


def one_way(points: np.ndarray, tris: np.ndarray, welds: np.ndarray) -> np.ndarray:
    """[triangle, corner] the sign to count each triangle with in surface_normals so that hair cards, whose every
    triangle has a twin facing the other way, do not cancel out: a twinned one as its corner's first twin faces.
    See: docs/fork/fo4_facegen_plan.md#hair-over-skin
    """
    signs, corners = np.ones(tris.shape), welds[tris]
    _, same, count = np.unique(np.sort(corners, 1), axis=0, return_inverse=True, return_counts=True)
    twins = np.nonzero(count[same.reshape(-1)] > 1)[0]
    face = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])[twins]
    _, first, at = np.unique(corners[twins], return_index=True, return_inverse=True)
    signs[twins] = np.where((face[:, None] * face[first // 3][at.reshape(-1, 3)]).sum(-1) < 0, -1.0, 1.0)
    return signs


def surface_normals(points: np.ndarray, tris: np.ndarray, welds: np.ndarray, signs: np.ndarray = None) -> np.ndarray:
    """Per point, the unit normal of the surface about it, points of one `welds` group sharing theirs; `signs`: each
    triangle's at its corners (one_way)."""
    face = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    out = np.zeros((welds.max() + 1, 3))
    for k in range(3):
        np.add.at(out, welds[tris[:, k]], face if signs is None else face * signs[:, k, None])
    out = out[welds]
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def whole(nif, parts: list) -> tuple:
    """(every vertex of blocks `parts`, their triangles numbered through)."""
    points, tris, at = [], [], 0
    for i in parts:
        points.append(positions(nif.blocks[i][1]))
        tris.append(triangles(nif.blocks[i][1]).astype(np.int64) + at)
        at += len(points[-1])
    return np.vstack(points), np.vstack(tris)


def turned(values: np.ndarray, before: np.ndarray, after: np.ndarray) -> np.ndarray:
    """`values` turned by the least rotation of unit `before` to `after`."""
    axis, cos = np.cross(before, after), (before * after).sum(1, keepdims=True)
    along = (axis * values).sum(1, keepdims=True) / np.maximum(1 + cos, 1e-6)
    return values * cos + np.cross(axis, values) + axis * along


# ---------------------------------------------------------------------------
# Heads
# ---------------------------------------------------------------------------

def _pair(nif_bytes: bytes, other: bytes) -> tuple:
    """(both NIFs read, the block indices of their parts); ValueError unless they hold the same parts."""
    nif, twin = nif_file.read(nif_bytes), nif_file.read(other)
    parts = shapes(nif)
    if parts != shapes(twin) or any(vertex_layout(nif.blocks[i][1])[2] != vertex_layout(twin.blocks[i][1])[2]
                                    for i in parts):
        raise ValueError('the two heads hold different parts')
    return nif, twin, parts


def moved(nif_bytes: bytes, shape: bytes) -> bytes:
    """FaceGeom NIF `nif_bytes` with every part where FaceGeom NIF `shape` (the same parts) has it, lit the same."""
    nif, twin, parts = _pair(nif_bytes, shape)
    for i in parts:
        (kind, raw), (_, other) = nif.blocks[i], twin.blocks[i]
        stored = vectors(other)
        raw = with_positions(raw, positions(other))
        nif.blocks[i] = (kind, raw if stored is None else with_vectors(raw, stored))
    return nif_file.write(nif)


def relit(nif_bytes: bytes, unshaped: bytes) -> bytes:
    """FaceGeom NIF `nif_bytes` with its stored normals, tangents and bitangents turned as its surface did from the
    `unshaped` head's they were made for; vertices together in that head turn together, across parts too."""
    nif, rest, parts = _pair(nif_bytes, unshaped)
    (now, tris), (then, _) = whole(nif, parts), whole(rest, parts)
    welds = welded(then)
    signs, at = one_way(then, tris, welds), 0
    before, after = (surface_normals(points, tris, welds, signs) for points in (then, now))
    for i in parts:
        kind, raw = nif.blocks[i]
        own, at = slice(at, at + vertex_layout(raw)[2]), at + vertex_layout(raw)[2]
        stored = vectors(raw)
        if stored is not None:
            nif.blocks[i] = (kind, with_vectors(raw, np.stack([turned(v, before[own], after[own]) for v in stored])))
    return nif_file.write(nif)

