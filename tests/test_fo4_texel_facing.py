"""A face texel takes its FNV colour from skin facing its own way, not from the inside of FNV's mouth nearer to it.

See: docs/fork/fo4_facegen_plan.md#texel-facing
"""

import numpy as np

from fo4_import.face import texture as TX
from fo4_import.face.bake import surface


def _sheet(y: float, side: float) -> tuple:
    """(points, triangles) of a square at depth `y` facing `side` along y."""
    points = np.array([(-1.0, y, -1.0), (1.0, y, -1.0), (1.0, y, 1.0), (-1.0, y, 1.0)])
    tris = np.array([(0, 2, 1), (0, 3, 2)])
    return points, tris if side > 0 else tris[:, ::-1]


def _hits(placed: np.ndarray, facing: tuple, *sheets) -> np.ndarray:
    """The sheet each point of `placed`, facing `facing`, lands on by facing_points."""
    points = np.vstack([p for p, _ in sheets])
    tris = np.vstack([t + 4 * i for i, (_, t) in enumerate(sheets)])
    samples = surface(points, tris)
    idx = TX.facing_points(placed, np.tile(facing, (len(placed), 1)), (points, tris), samples)
    return samples[1][idx] // 2


def test_a_texel_skips_nearer_surface_facing_away():
    """Skin by the lips' back takes the outer skin; a texel facing back takes the back."""
    skin, inside = _sheet(1.0, 1), _sheet(0.8, -1)
    placed = np.array([(0.1, 0.75, 0.2), (-0.4, 0.82, 0.0), (0.3, 1.1, -0.5)])
    assert _hits(placed, (0.0, 1.0, 0.0), skin, inside).tolist() == [0, 0, 0]
    assert _hits(placed, (0.0, -1.0, 0.0), skin, inside).tolist() == [1, 1, 1]


def test_with_nothing_facing_its_way_a_texel_takes_the_nearest():
    """Only surface facing away: the nearest of it."""
    placed = np.array([(0.0, 0.9, 0.0), (0.0, 0.1, 0.0)])
    assert _hits(placed, (0.0, 1.0, 0.0), _sheet(1.0, -1), _sheet(0.0, -1)).tolist() == [0, 1]
