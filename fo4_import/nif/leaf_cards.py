"""Leaf pictures drawn on flat cards: a card cut to its picture's outline, and a generated tree's leaf cards brought
down to the layers vanilla Fallout 4's plants have.

See: docs/fork/fo4_spikes.md#tree-leaf-layers
"""

import numpy as np

#: The leaf cards' area over the area of their crown's side, at most.
LAYERS = 6.0
#: Directions tried for each corner cut (radians).
CUT_ANGLES = np.radians(np.arange(2, 89, 2))


def outline(solid: np.ndarray) -> np.ndarray:
    """At most eight corners (x, y in texels), in order round, of a convex shape holding every True texel of `solid`:
    their box, each corner cut by the line taking most off it."""
    rows = np.flatnonzero(solid.any(axis=1))
    left, right = solid[rows].argmax(axis=1), solid.shape[1] - solid[rows][:, ::-1].argmax(axis=1)
    points = np.concatenate([np.column_stack([x, y]) for x in (left, right) for y in (rows, rows + 1)]).astype(float)
    low, high = points.min(axis=0), points.max(axis=0)
    normals, out = np.column_stack([np.cos(CUT_ANGLES), np.sin(CUT_ANGLES)]), []
    for i, side in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        corner, inward = np.where(side, high, low), 1 - 2 * np.array(side)
        cut = ((points - corner) * inward @ normals.T).min(axis=0)[:, None] / normals
        along_x, along_y = cut[cut.prod(axis=1).argmax()]
        ends = [corner + (0, along_y * inward[1]), corner + (along_x * inward[0], 0)]
        out += ends if i % 2 == 0 else ends[::-1]
    return np.array([p for i, p in enumerate(out) if np.abs(p - out[i - 1]).max() > 1e-6])


def grown(solid: np.ndarray) -> np.ndarray:
    """`solid` with each True texel's eight neighbors, which a filtered edge reaches."""
    padded = np.pad(solid, 1)
    return np.any([np.roll(padded, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)], axis=0)[1:-1, 1:-1]


def doubled_area(corners: np.ndarray) -> float:
    """Twice the signed area of polygon `corners` (x, y)."""
    after = np.roll(corners, -1, axis=0)
    return float((corners[:, 0] * after[:, 1] - corners[:, 1] * after[:, 0]).sum())


def _shape(uv: np.ndarray, solid: np.ndarray) -> np.ndarray:
    """Corners (shares along a card's first and last side) of the outline of what a card with corner UVs `uv` shows of
    leaf picture `solid`, wound as the card; the whole card when it shows nothing."""
    size = np.array(solid.shape[::-1])
    low, high = np.floor(uv.min(axis=0) * size).astype(int), np.ceil(uv.max(axis=0) * size).astype(int)
    shown = grown(solid[max(low[1], 0):high[1], max(low[0], 0):high[0]])
    if not shown.any():
        return np.array([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    corners = (outline(shown) + np.maximum(low, 0)) / size
    shares = np.linalg.solve(np.array([uv[1] - uv[0], uv[3] - uv[0]]).T, (corners - uv[0]).T).T
    return shares if doubled_area(shares) > 0 else shares[::-1]


def _kept(centers: np.ndarray, areas: np.ndarray, most: float) -> np.ndarray:
    """The indices of cards whose `areas` add up to at most about `most`, each the farthest from those before it."""
    if areas.sum() <= most:
        return np.arange(len(areas))
    kept, total = [], 0.0
    far = np.linalg.norm(centers - centers.mean(axis=0), axis=1)
    while total < most:
        kept.append(int(far.argmax()))
        total += areas[kept[-1]]
        apart = np.linalg.norm(centers - centers[kept[-1]], axis=1)
        far = np.minimum(far, apart) if len(kept) > 1 else apart
    return np.sort(kept)


def _cut(group: dict, cards: np.ndarray, shapes: list) -> dict:
    """Leaf `group` (light_leaves) holding only `cards`, each cut to its one of `shapes`."""
    out, tris, first = {name: [] for name in ('verts', 'uvs', 'normals', 'colors')}, [], 0
    for card in cards:
        shares = shapes[card]
        for name, rows in out.items():
            a, b, _, d = group[name][card * 4:card * 4 + 4]
            rows.append(a + shares[:, :1] * (b - a) + shares[:, 1:] * (d - a))
        tris += [(first, first + i, first + i + 1) for i in range(1, len(shares) - 1)]
        first += len(shares)
    return {**group, **{name: np.concatenate(rows).astype(np.float32) for name, rows in out.items()},
            'tris': np.array(tris, np.int32)}


def light_leaves(groups: list, solid: np.ndarray) -> list:
    """Leaf `groups` of a generated tree (spt_generator: four corners a card, in order round) with each card cut to the
    outline of its part of leaf picture `solid` (True where drawn), and cards left out until LAYERS holds."""
    points = np.concatenate([g['verts'].reshape(-1, 4, 3) for g in groups]).astype(float)
    uvs = np.round(np.concatenate([g['uvs'].reshape(-1, 8) for g in groups]).astype(float), 6)
    looks, look = np.unique(uvs, axis=0, return_inverse=True)
    shapes = [_shape(uv.reshape(4, 2), solid) for uv in looks]
    shares = np.array([doubled_area(shape) / 2 for shape in shapes])[look.ravel()]
    areas = shares * np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 3] - points[:, 0]), axis=1)
    wide, deep, tall = np.ptp(points.reshape(-1, 3), axis=0)
    kept, out, first = _kept(points.mean(axis=1), areas, LAYERS * tall * (wide + deep) / 2), [], 0
    for group in groups:
        count = len(group['verts']) // 4
        cards = kept[(kept >= first) & (kept < first + count)] - first
        if len(cards):
            out.append(_cut(group, cards, [shapes[i] for i in look.ravel()[first:first + count]]))
        first += count
    return out
