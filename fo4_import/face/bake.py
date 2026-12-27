"""Bake an FNV face shape into the FaceGen head the Creation Kit exported for an FO4 NPC.

The CK's FaceGeom NIF is the head the game draws: every head part as a
skinned BSSubIndexTriShape in one head-local frame. Its face part, exported
for an NPC with no face shape, is FO4's mean head. FNV's mean head is aligned
to it (similarity fit over the front of the face), then each FO4 head vertex
gets a displacement:

- 'C1': the NPC's FNV FaceGen offset from FNV's mean, carried across;
- 'C2': onto the NPC's FNV surface itself.

It is smoothed over the head, faded to zero at the body seam (body_seam),
and
every part's vertices (head, eyes, mouth, hair, beard) move with their
nearest head vertices. Positions are rewritten in place; topology, skinning
and vertex order (which FO4's expression and lip morphs index) are kept.

See: docs/fork/fo4_spikes.md#spike-2-facegen
"""

import struct

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from fo4_import.face.fnv_head import FnvHead
from fo4_import.face.memo import by_content
from fo4_import.nif import file as nif_file

#: FaceGeom parts that are the face (FO4 HumanRace's male and female face head parts).
FACE_PARTS = frozenset({'MaleHeadHuman', 'FemaleHeadHuman'})
#: Distance (FO4 head units) from the body seam over which the displacement fades in.
NECK_BLEND = 3.0
#: Points this close are one vertex (just over half-float precision at head size, 0.008); in-shape weld decimals.
WELD_DISTANCE, WELD_DECIMALS = 0.01, 3
SMOOTH_PASSES, ICP_ROUNDS, PART_NEIGHBOURS = 4, 40, 4
#: Samples per triangle edge when FNV's surface is sampled for nearest-point queries.
SURFACE_DENSITY = 6
VA_COLOR, VA_FULL_PRECISION = 0x20, 0x400
#: 'C2F' blend (head units from the eyes part's centre): fade span, ears' depth behind it, jaw's drop below it.
BLEND_SPAN, EAR_DEPTH, JAW_DROP = 2.5, 4.0, 6.0


def vertex_layout(raw: bytes) -> tuple:
    """(first vertex offset, stride, count, full precision) of a BSTriShape-like block's vertex data."""
    n_extra = struct.unpack_from('<I', raw, 4)[0]
    pos = 4 + 4 + 4 * n_extra + 4 + 4 + 12 + 36 + 4 + 4 + 16 + 12
    desc = struct.unpack_from('<Q', raw, pos)[0]
    count = struct.unpack_from('<H', raw, pos + 12)[0]
    return pos + 18, (desc & 0xF) * 4, count, bool((desc >> 44) & VA_FULL_PRECISION)


def positions(raw: bytes) -> np.ndarray:
    """A shape block's vertex positions."""
    start, stride, count, full = vertex_layout(raw)
    fmt = '<3f' if full else '<3e'
    return np.array([struct.unpack_from(fmt, raw, start + i * stride) for i in range(count)], float)


def uvs(raw: bytes) -> np.ndarray:
    """A shape block's vertex UVs (after the position and its bitangent x)."""
    start, stride, count, full = vertex_layout(raw)
    skip = 16 if full else 8
    return np.array([struct.unpack_from('<2e', raw, start + i * stride + skip) for i in range(count)], float)


def vertex_alpha(raw: bytes) -> np.ndarray:
    """A shape block's vertex color alpha, 0 to 1 (1 where it stores no colors).
    See: docs/fork/fo4_spikes.md#beard-shapes
    """
    start, stride, count, _ = vertex_layout(raw)
    desc = struct.unpack_from('<Q', raw, start - 18)[0]
    if not desc >> 44 & VA_COLOR:
        return np.ones(count)
    vertices = np.frombuffer(raw, np.uint8, count * stride, start).reshape(count, stride)
    return vertices[:, (desc >> 24 & 0xF) * 4 + 3] / 255


def with_positions(raw: bytes, points: np.ndarray) -> bytes:
    """`raw` with its vertex positions replaced by `points`."""
    start, stride, count, full = vertex_layout(raw)
    out, fmt = bytearray(raw), '<3f' if full else '<3e'
    for i in range(count):
        struct.pack_into(fmt, out, start + i * stride, *points[i])
    return bytes(out)


def with_uvs(raw: bytes, uv: np.ndarray) -> bytes:
    """`raw` with its vertex UVs replaced by `uv` (half floats)."""
    start, stride, count, full = vertex_layout(raw)
    out, skip = bytearray(raw), 16 if full else 8
    for i in range(count):
        struct.pack_into('<2e', out, start + i * stride + skip, *uv[i])
    return bytes(out)


def surface(vertices: np.ndarray, triangles: np.ndarray) -> tuple:
    """Points spread over the triangles and, per point, (triangle, barycentric weights)."""
    steps = np.linspace(0, 1, SURFACE_DENSITY)
    grid = np.array([(a, b, 1 - a - b) for a in steps for b in steps if a + b <= 1 + 1e-9])
    corners = vertices[triangles]
    points = np.einsum('gk,tkd->gtd', grid, corners).reshape(-1, 3)
    owner = np.tile(np.arange(len(triangles)), len(grid))
    return points, owner, np.repeat(grid, len(triangles), axis=0)


#: surface() remembered per process (memo): every face of a sex lands on the same FNV mean head.
mean_surface = by_content(surface)
#: A cKDTree of points remembered per process (memo): each sex's mean_surface points and body vertices.
point_tree = by_content(cKDTree, kept=8)


def _similarity(src: np.ndarray, dst: np.ndarray) -> tuple:
    """(s, R, t) minimising |s R src + t - dst| (Umeyama)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    a, b = src - mu_s, dst - mu_d
    u, sig, vt = np.linalg.svd(b.T @ a / len(src))
    d = np.diag([1.0, 1.0, np.sign(np.linalg.det(u @ vt))])
    r = u @ d @ vt
    s = float((sig * np.diag(d)).sum() / (a ** 2).sum() * len(src))
    return s, r, mu_d - s * r @ mu_s


@by_content
def align(fo4_head: np.ndarray, fnv_mean: np.ndarray, surface: tuple) -> tuple:
    """(s, R, t) taking FO4 head coordinates onto FNV's mean head, fitted over the front of the face; kept per
    process (memo)."""
    tree = point_tree(surface[0])
    front = fo4_head[fo4_head[:, 1] > 0]
    s = np.ptp(fnv_mean[fnv_mean[:, 1] > 0][:, 0]) / np.ptp(front[:, 0])
    r, t = np.eye(3), fnv_mean[fnv_mean[:, 1] > 0].mean(0) - s * front.mean(0)
    for _ in range(ICP_ROUNDS):
        _, idx = tree.query(s * front @ r.T + t)
        s, r, t = _similarity(front, surface[0][idx])
    return s, r, t


def interpolate(values: np.ndarray, triangles: np.ndarray, surface: tuple, idx: np.ndarray) -> np.ndarray:
    """Per-vertex `values` at surface samples `idx`, barycentrically."""
    _, owner, bary = surface
    return (bary[idx][:, :, None] * values[triangles[owner[idx]]]).sum(1)


def eye_centre(nif, eye_part: str) -> np.ndarray:
    """The mean vertex of a FaceGeom NIF's shape named `eye_part` (its eyes head part)."""
    return positions(next(b for kind, b in nif.blocks if kind in ('BSSubIndexTriShape', 'BSTriShape')
                          and nif.strings[struct.unpack_from('<i', b, 0)[0]] == eye_part)).mean(0)


def face_share(head: np.ndarray, eyes: np.ndarray) -> np.ndarray:
    """Per face vertex, C2's share in 'C2F': 1 on the face below the eyes and on the jaw, fading to 0 over
    BLEND_SPAN on the forehead and toward the ears.
    See: docs/fork/fo4_facegen_plan.md#c2f-outline
    """
    below = np.clip((eyes[2] + BLEND_SPAN - head[:, 2]) / BLEND_SPAN, 0.0, 1.0)
    front = np.clip((head[:, 1] - eyes[1] + EAR_DEPTH + BLEND_SPAN) / BLEND_SPAN, 0.0, 1.0)
    jaw = np.clip((eyes[2] - JAW_DROP + BLEND_SPAN - head[:, 2]) / BLEND_SPAN, 0.0, 1.0)
    return below * np.maximum(front, jaw)


def head_displacement(fo4_head: np.ndarray, fnv: FnvHead, variant: str, eyes=None) -> np.ndarray:
    """Per FO4 head vertex, its move for `variant` in the FO4 frame; 'C2F' blends C2 into C1 by face_share
    around the eye centre `eyes`."""
    if variant == 'C2F':
        share = face_share(fo4_head, eyes)[:, None]
        c1, c2 = (head_displacement(fo4_head, fnv, v) for v in ('C1', 'C2'))
        return share * c2 + (1 - share) * c1
    mean_surface = surface(fnv.mean, fnv.triangles)
    s, r, t = align(fo4_head, fnv.mean, mean_surface)
    placed = s * fo4_head @ r.T + t
    if variant == 'C1':
        _, idx = cKDTree(mean_surface[0]).query(placed)
        moved = interpolate(fnv.npc - fnv.mean, fnv.triangles, mean_surface, idx)
    elif variant == 'C2':
        npc_surface = surface(fnv.npc, fnv.triangles)
        _, idx = cKDTree(npc_surface[0]).query(placed)
        moved = npc_surface[0][idx] - placed
    else:
        raise ValueError(f'unknown face variant {variant}')
    return (moved @ r) / s


def triangles(raw: bytes) -> np.ndarray:
    """A shape block's triangles (vertex index triples)."""
    start, stride, count, _ = vertex_layout(raw)
    n_tris = struct.unpack_from('<I', raw, start - 10)[0]
    return np.frombuffer(raw, '<u2', n_tris * 3, start + count * stride).reshape(-1, 3)


def open_loops(points: np.ndarray, tris: np.ndarray) -> tuple:
    """(per vertex its group, vertices welded by position as UV seams split them; the groups on each of the shape's
    open boundary loops)."""
    _, weld = np.unique(np.round(points, WELD_DECIMALS), axis=0, return_inverse=True)
    weld = weld.ravel()
    welded = weld[tris]
    edges = np.sort(np.concatenate([welded[:, [0, 1]], welded[:, [1, 2]], welded[:, [2, 0]]]), axis=1)
    unique, counts = np.unique(edges, axis=0, return_counts=True)
    open_edges = unique[counts == 1]
    if not len(open_edges):
        return weld, []
    graph = coo_matrix((np.ones(len(open_edges)), (open_edges[:, 0], open_edges[:, 1])), shape=(weld.max() + 1,) * 2)
    _, label = connected_components(graph, directed=False)
    on_loop = np.unique(open_edges)
    return weld, [on_loop[label[on_loop] == loop] for loop in np.unique(label[on_loop])]


def outer_border(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Positions on a shape's largest open boundary loop (open_loops)."""
    weld, loops = open_loops(points, tris)
    where = np.zeros((weld.max() + 1, 3))
    where[weld] = points
    return where[max(loops, key=len)] if loops else np.zeros((0, 3))


def body_seam(face: np.ndarray, borders: list) -> np.ndarray:
    """Where the body joins: the outer border points of the face, and of each part sharing border with
    it, that no other of those parts shares (shared stretches join head parts to each other).

    `face` is the face's border; `borders` every other part's.
    """
    near = [b for b in borders if len(b) and (cKDTree(face).query(b)[0] < WELD_DISTANCE).any()]
    seams = []
    for i, border in enumerate([face] + near):
        others = np.vstack([b for j, b in enumerate([face] + near) if j != i])
        seams.append(border[cKDTree(others).query(border)[0] >= WELD_DISTANCE])
    return np.vstack(seams)


def _smoothed(points: np.ndarray, moves: np.ndarray) -> np.ndarray:
    """`moves` averaged with each vertex's nearest neighbours, SMOOTH_PASSES times."""
    _, near = cKDTree(points).query(points, k=PART_NEIGHBOURS + 1)
    for _ in range(SMOOTH_PASSES):
        moves = moves[near].mean(1)
    return moves


def shape_name(nif, index: int) -> str:
    """The name of a FaceGeom NIF's shape block `index`."""
    return nif.strings[struct.unpack_from('<i', nif.blocks[index][1], 0)[0]]


def part_shapes(nif) -> list:
    """The indices of a FaceGeom NIF's head part shapes."""
    return [i for i, (kind, _) in enumerate(nif.blocks) if kind == 'BSSubIndexTriShape']


def head_shapes(nif) -> tuple:
    """(part_shapes, the index of the face among them), of an adult person's head."""
    shapes = part_shapes(nif)
    return shapes, next(i for i in shapes if shape_name(nif, i) in FACE_PARTS)


def face_shape(nif_bytes: bytes) -> tuple:
    """(positions, UVs, triangles) of a FaceGeom NIF's face part."""
    nif = nif_file.read(nif_bytes)
    raw = nif.blocks[head_shapes(nif)[1]][1]
    return positions(raw), uvs(raw), triangles(raw)


def _seam(nif, shapes: list, face: int) -> cKDTree:
    """A tree over the FaceGeom NIF's body seam points."""
    borders = {i: outer_border(positions(nif.blocks[i][1]), triangles(nif.blocks[i][1])) for i in shapes}
    return cKDTree(body_seam(borders[face], [b for i, b in borders.items() if i != face]))


def seam_tree(nif_bytes: bytes) -> cKDTree:
    """A tree over a FaceGeom NIF's body seam points (_seam)."""
    nif = nif_file.read(nif_bytes)
    return _seam(nif, *head_shapes(nif))


def _head_moves(nif, fnv: FnvHead, variant: str, eye_part: str = None) -> tuple:
    """(head part shapes, the face's index, its vertex positions, their smoothed moves for `variant`; 'C2F'
    places its blend at the shape `eye_part`)."""
    shapes, face = head_shapes(nif)
    head = positions(nif.blocks[face][1])
    eyes = eye_centre(nif, eye_part) if variant == 'C2F' else None
    return shapes, face, head, _smoothed(head, head_displacement(head, fnv, variant, eyes))


def face_moves(nif_bytes: bytes, fnv: FnvHead, variant: str, eye_part: str = None) -> tuple:
    """(face points, `variant` moves) faded out at the neck; C2F needs eye_part."""
    nif = nif_file.read(nif_bytes)
    shapes, face, head, moves = _head_moves(nif, fnv, variant, eye_part)
    return head, moves * np.clip(_seam(nif, shapes, face).query(head)[0] / NECK_BLEND, 0.0, 1.0)[:, None]


def bake(nif_bytes: bytes, fnv: FnvHead, variant: str, eye_part: str = None) -> bytes:
    """The FaceGeom NIF `nif_bytes` with its face and every head part moved to `variant`'s shape ('C2F' needs
    the eyes head part's shape name, `eye_part`)."""
    nif = nif_file.read(nif_bytes)
    shapes, face, head, moves = _head_moves(nif, fnv, variant, eye_part)
    seam = _seam(nif, shapes, face)
    tree = cKDTree(head)
    for i in shapes:
        points = positions(nif.blocks[i][1])
        dist, near = tree.query(points, k=PART_NEIGHBOURS)
        weights = 1.0 / np.maximum(dist, 1e-6)
        shift = (moves[near] * weights[:, :, None]).sum(1) / weights.sum(1)[:, None]
        shift *= np.clip(seam.query(points)[0] / NECK_BLEND, 0.0, 1.0)[:, None]
        nif.blocks[i] = (nif.blocks[i][0], with_positions(nif.blocks[i][1], points + shift))
    return nif_file.write(nif)
