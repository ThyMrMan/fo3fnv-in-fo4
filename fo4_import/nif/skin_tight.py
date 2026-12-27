"""Hair kept over the skin it lies on, on FO4's head as on FNV's.

FNV's shaved hair, sideburns and beards are coarse sheets a hair's breadth
over its own coarse head. Moved to FO4's head, whose skin bulges between
their corners, they would show the skin in patches. Every spot of a sheet
that stood over FNV's skin is lifted until it stands as high over FO4's, GAP
at most, by moving the corners of its triangle out.

See: docs/fork/fo4_facegen_plan.md#hair-over-skin
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

#: How high over the skin (head units) a spot need stand, and how deep in it one is still lifted from.
GAP, DEEPEST = 0.07, 1.0
#: The most a corner is moved, the most passes made, and the depth (head units) no pass is made for.
MOST, PASSES, CLOSE = 0.5, 25, 0.005
#: A spot is not lifted for when this much of what it was short is left after every pass: it lies against an ear.
STUCK = 0.5
#: How alike (cosine) the skin at a spot must face to the way its corners move: an ear or the neck's edge does not.
ALIKE = 0.5
#: Skin samples whose facings a corner's way out averages.
AROUND = 24


@dataclass(frozen=True)
class Skin:
    """A head's surface: its samples, which way each faces, and their tree."""
    samples: np.ndarray
    facing: np.ndarray
    tree: cKDTree

    @classmethod
    def of(cls, mesh: tuple) -> 'Skin':
        """Of a head's (positions, triangles, bake.surface of them)."""
        points, tris, (samples, owner, _) = mesh
        a, b, c = (points[tris[:, i]] for i in range(3))
        normals = np.cross(b - a, c - a)
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
        out = np.sign(((a - points.mean(0)) * normals).sum())
        return cls(samples, (normals * out)[owner], cKDTree(samples))

    def height(self, points: np.ndarray) -> tuple:
        """(how far over the nearest skin each of `points` stands, that skin's facing)."""
        near = self.tree.query(points)[1]
        return ((points - self.samples[near]) * self.facing[near]).sum(1), self.facing[near]

    def outward(self, points: np.ndarray) -> np.ndarray:
        """The way out of the skin at each of `points`."""
        way = self.facing[self.tree.query(points, k=min(AROUND, len(self.samples)))[1]].reshape(len(points), -1, 3).sum(1)
        return way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12)


def raised(way: np.ndarray, points: np.ndarray, spots: tuple, wanted: np.ndarray, skin: Skin) -> tuple:
    """(how far each corner of `points` goes its `way`, how short of `wanted` each spot was before, and is after) in
    PASSES of lifted. A pass looks up only spots the last one moved."""
    corners, weights = spots
    lift, before = np.zeros(len(points)), None
    share, spot_way = weights / (weights ** 2).sum(1, keepdims=True), (way[corners] * weights[:, :, None]).sum(1)
    height, facing, moved = np.zeros(len(corners)), np.zeros((len(corners), 3)), np.ones(len(corners), bool)
    for _ in range(PASSES):
        at = (points + lift[:, None] * way)[corners[moved]] * weights[moved][:, :, None]
        height[moved], facing[moved] = skin.height(at.sum(1))
        short = np.where((wanted - height > DEEPEST) | ((facing * spot_way).sum(1) < ALIKE), 0.0, wanted - height)
        before = short if before is None else before
        if short.max(initial=0.0) < CLOSE:
            break
        more = np.zeros(len(points))
        np.maximum.at(more, corners.ravel(), (np.maximum(short, 0.0)[:, None] * share).ravel())
        was, lift = lift, np.minimum(lift + more, MOST)
        moved = (lift != was)[corners].any(1)
    return lift, before, short


def lifted(points: np.ndarray, spots: tuple, wanted: np.ndarray, skin: Skin) -> np.ndarray:
    """The corners `points` of a sheet moved out of `skin` until its `spots` (each one's three corners, its weights of
    them) stand `wanted` over it, or as near as they come; none is moved for a spot that lifting does not free.
    See: docs/fork/fo4_facegen_plan.md#hair-over-skin
    """
    (corners, weights), way = spots, skin.outward(points)
    lift, before, after = raised(way, points, spots, wanted, skin)
    stuck = after > np.maximum(before * STUCK, CLOSE)
    if stuck.any():
        lift = raised(way, points, (corners[~stuck], weights[~stuck]), wanted[~stuck], skin)[0]
    return points + lift[:, None] * way


def over_skin(fnv: tuple, points: np.ndarray, skins: tuple, scale: float) -> np.ndarray:
    """A hair sheet's FO4-frame `points` with every spot that stood over FNV's skin lifted over FO4's. `fnv`: (its
    points in FNV's frame, bake.surface of it there, its triangles); `skins`: FNV's and FO4's Skin; `scale`: FNV
    head units per FO4 one."""
    there, (spread, owner, weights), tris = fnv
    _, first, place = np.unique(np.round(there, 3), axis=0, return_index=True, return_inverse=True)
    height = skins[0].height(spread)[0] / scale
    over = height > 0
    corners = place.reshape(-1)[tris[owner[over]]]
    moved = lifted(points[first], (corners, weights[over]), np.minimum(height[over], GAP), skins[1])
    return moved[place.reshape(-1)]
