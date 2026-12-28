"""Blending row-vector frames, and how far a left hand on vanilla's grip is carried onto ours."""

import numpy as np

from asset_convert.havok.pose_arrays import composed, mats_to_quats, quats_to_mats, slerps

#: Units from vanilla's grip within which a vanilla clip's left hand is carried fully, and beyond which not at all.
CARRY_NEAR, CARRY_FAR = 4.0, 12.0


def toward(start: np.ndarray, end: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Row-vector frames `w` of the way from `start` to `end`, a stack each."""
    q = slerps(mats_to_quats(start[:, :3, :3]), mats_to_quats(end[:, :3, :3]), w)
    out = composed(start[:, 3, :3] + w[:, None] * (end[:, 3, :3] - start[:, 3, :3]), quats_to_mats(q))
    return np.where((w >= 1.0)[:, None, None], end, out)


def carry_weight(gaps: np.ndarray) -> np.ndarray:
    """The share (0-1) carried of a left hand `gaps` units from vanilla's grip."""
    t = np.clip((CARRY_FAR - gaps) / (CARRY_FAR - CARRY_NEAR), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)
