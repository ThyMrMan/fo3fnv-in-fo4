"""Pose math over every frame of a clip at once: stacks of row-vector matrices, quaternions and vectors, each frame's
result bit for bit what the same math gives it alone (products and dots go through matmul, which runs a frame's own
routine per matrix; a clip made frame by frame and one made here are the same file).

See: docs/fork/fo4_build_speed.md#whole-clip-poses
"""

import math

import numpy as np


def dots(a, b) -> np.ndarray:
    """The dot product of each row of `a` with `b`'s (one row serves all)."""
    a, b = np.atleast_2d(a), np.atleast_2d(b)
    return np.matmul(a[:, None, :], b[:, :, None])[:, 0, 0]


def lengths(v) -> np.ndarray:
    """The length of each vector (row) of `v`."""
    return np.sqrt(dots(v, v))


def each(function, *values) -> np.ndarray:
    """math `function` of each entry of `values` (numpy's may round apart)."""
    return np.array([function(*v) for v in zip(*(np.asarray(v).tolist() for v in values))], np.float64)


def quats_to_mats(q) -> np.ndarray:
    """clip_retarget.quat_wxyz_to_mat of each row of `q`, stacked."""
    w, x, y, z = np.asarray(q, np.float64).T
    out = np.empty((len(w), 3, 3))
    out[:, 0, 0], out[:, 0, 1], out[:, 0, 2] = 1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)
    out[:, 1, 0], out[:, 1, 1], out[:, 1, 2] = 2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)
    out[:, 2, 0], out[:, 2, 1], out[:, 2, 2] = 2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)
    return out


def mats_to_quats(m) -> np.ndarray:
    """clip_retarget.mat_to_quat_wxyz of each 3x3 of stack `m`: a (frames, 4) array."""
    m = np.asarray(m)
    m00, m11, m22 = m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]
    trace = m00 + m11 + m22
    first, second = (m00 > m11) & (m00 > m22), m11 > m22
    case = np.where(trace > 0, 0, np.where(first, 1, np.where(second, 2, 3)))
    root = np.choose(case, (trace + 1.0, 1.0 + m00 - m11 - m22, 1.0 + m11 - m00 - m22, 1.0 + m22 - m00 - m11))
    s = np.sqrt(root) * 2
    x, y, z = m[:, 1, 2] - m[:, 2, 1], m[:, 2, 0] - m[:, 0, 2], m[:, 0, 1] - m[:, 1, 0]
    xy, xz, yz = m[:, 1, 0] + m[:, 0, 1], m[:, 2, 0] + m[:, 0, 2], m[:, 2, 1] + m[:, 1, 2]
    rows = ((s, x, y, z), (x, s, xy, xz), (y, xy, s, yz), (z, xz, yz, s))
    q = np.stack([np.choose(case, [row[k] for row in rows]) for k in range(4)], axis=1) / s[:, None]
    q[np.arange(len(q)), case] = 0.25 * s
    return q / lengths(q)[:, None]


def composed(translation, rot3, scale=1.0) -> np.ndarray:
    """clip_retarget.compose of each frame's translation and 3x3 rotation, stacked; either may be one for all."""
    rot3, translation = np.asarray(rot3) * scale, np.asarray(translation)
    count = max(len(rot3) if rot3.ndim == 3 else 1, len(translation) if translation.ndim == 2 else 1)
    out = np.zeros((count, 4, 4))
    out[:, :3, :3], out[:, 3, :3], out[:, 3, 3] = rot3, translation, 1.0
    return out


def one_side(q: np.ndarray) -> np.ndarray:
    """Quaternion rows `q`, each negated when it is on the other hemisphere from the row before, in place."""
    turns = dots(q[1:], q[:-1])
    if (turns < 0).any():
        side = 1.0
        for k, turn in enumerate(turns.tolist(), 1):
            side = -1.0 if side * turn < 0 else 1.0
            if side < 0:
                q[k] = -q[k]
    return q


def turns_about(axes, angles) -> np.ndarray:
    """Row-convention 3x3s turning vectors `angles` radians about `axes`, a row each."""
    k = axes / lengths(axes)[:, None]
    skew = np.zeros((len(k), 3, 3))
    skew[:, 0, 1], skew[:, 0, 2], skew[:, 1, 2] = -k[:, 2], k[:, 1], -k[:, 0]
    skew[:, 1, 0], skew[:, 2, 0], skew[:, 2, 1] = k[:, 2], -k[:, 1], k[:, 0]
    sin, cos = np.sin(angles)[:, None, None], np.cos(angles)[:, None, None]
    return np.swapaxes(np.eye(3) + sin * skew + ((1 - cos) * skew) @ skew, 1, 2)


def turns_between(u, v, fallback) -> np.ndarray:
    """Row-convention 3x3s turning each direction of `u` onto `v`'s; a half turn about `fallback`'s where opposite."""
    un, vn = u / lengths(u)[:, None], v / lengths(v)[:, None]
    axis = np.cross(un, vn)
    s, c = lengths(axis), dots(un, vn)
    crossed = s > 1e-9
    same = ~crossed & (c > 0)
    out = turns_about(np.where(crossed[:, None], axis, np.where(same[:, None], un, fallback)),
                      np.where(crossed, np.arctan2(s, c), np.pi))
    out[same] = np.eye(3)
    return out


def across(v, axis) -> np.ndarray:
    """Each vector of `v` without its component along `axis`'s."""
    n = axis / lengths(axis)[:, None]
    return v - n * dots(v, n)[:, None]


def slerps(a, b, w) -> np.ndarray:
    """Unit quaternions (rows, wxyz) `w` of the way from `a`'s to `b`'s, the short way round."""
    a, b, w = np.atleast_2d(a), np.atleast_2d(b), np.asarray(w, np.float64)
    b = np.where((dots(a, b) >= 0)[:, None], b, -b)
    angle = each(math.acos, np.minimum(1.0, dots(a, b)))
    apart = angle >= 1e-6
    under = np.where(apart, each(math.sin, angle), 1.0)
    mixed = (each(math.sin, (1 - w) * angle)[:, None] * a + each(math.sin, w * angle)[:, None] * b) / under[:, None]
    q = np.where(apart[:, None], mixed, a)
    return q / lengths(q)[:, None]
