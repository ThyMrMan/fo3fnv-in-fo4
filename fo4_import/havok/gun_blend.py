"""Blending row-vector frames, and how far a left hand on vanilla's grip is carried onto ours."""

import math

import numpy as np

from asset_convert.havok.clip_retarget import compose, mat_to_quat_wxyz, quat_wxyz_to_mat

#: Units from vanilla's grip within which a vanilla clip's left hand is carried fully, and beyond which not at all.
CARRY_NEAR, CARRY_FAR = 4.0, 12.0


def slerp(a: np.ndarray, b: np.ndarray, w: float) -> np.ndarray:
    """Unit quaternion `w` of the way from `a` to `b` (wxyz), the short way round."""
    b = b if np.dot(a, b) >= 0 else -b
    angle = math.acos(min(1.0, float(np.dot(a, b))))
    q = a if angle < 1e-6 else (math.sin((1 - w) * angle) * a + math.sin(w * angle) * b) / math.sin(angle)
    return q / np.linalg.norm(q)


def toward(start: np.ndarray, end: np.ndarray, w: float) -> np.ndarray:
    """Row-vector frame `w` of the way from `start` to `end` (position lerped, rotation slerped)."""
    if w >= 1.0:
        return end
    q = slerp(mat_to_quat_wxyz(start[:3, :3]), mat_to_quat_wxyz(end[:3, :3]), w)
    return compose(start[3, :3] + w * (end[3, :3] - start[3, :3]), quat_wxyz_to_mat(q))


def carry_weight(gap: float) -> float:
    """The share (0-1) carried of a left hand `gap` units from vanilla's grip."""
    t = min(1.0, max(0.0, (CARRY_FAR - gap) / (CARRY_FAR - CARRY_NEAR)))
    return t * t * (3.0 - 2.0 * t)
