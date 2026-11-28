"""The outfit pose check's math on small made-up meshes: poses turn a bone and what hangs below it, skinning blends
bone moves, stretch reads edge lengths, and skin counts as through only when it crosses a triangle it lay behind.

See: docs/fork/fo4_outfit_rework_plan.md#step-tool
"""

import numpy as np

from tools.nif import outfit_pose_check as P


def test_rotation_turns_x_onto_y_about_z():
    """A right-hand quarter turn about z takes x to y."""
    assert np.allclose(P.rotation(P.Z_AXIS, 90.0) @ [1.0, 0.0, 0.0], [0.0, 1.0, 0.0])


def test_a_pose_turns_the_bone_and_what_hangs_below_it():
    """The child swings about its parent's position; the parent's own parent stays put."""
    frames = {'root': (np.eye(3), np.zeros(3)), 'arm': (np.eye(3), np.array([1.0, 0, 0])),
              'hand': (np.eye(3), np.array([2.0, 0, 0]))}
    parents = {'arm': 'root', 'hand': 'arm'}
    out = P.posed(frames, parents, (('arm', P.Z_AXIS, 90.0),))
    assert np.allclose(out['root'][1], [0, 0, 0])
    assert np.allclose(out['arm'][1], [1, 0, 0])
    assert np.allclose(out['hand'][1], [1, 1, 0])


def test_skinning_blends_two_bone_moves():
    """A point half on a still bone and half on one moved up 2 moves up 1."""
    bone_moves = {'a': (np.eye(3), np.zeros(3)), 'b': (np.eye(3), np.array([0, 0, 2.0]))}
    bones = np.array([['a', 'b', 'a', 'a']], object)
    weights = np.array([[0.5, 0.5, 0.0, 0.0]])
    assert np.allclose(P.pose_points(np.zeros((1, 3)), bones, weights, bone_moves), [[0, 0, 1]])


def test_stretch_is_posed_length_over_rest_length():
    """One triangle scaled by two stretches each edge twice."""
    rest = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    assert np.allclose(P.stretch(rest, rest * 2, np.array([[0, 1, 2]])), 2.0)


def test_skin_counts_through_only_across_the_triangle_it_lay_behind():
    """Behind the cloth at rest, then in front of it: through. Beside it, or in front at rest: not."""
    cloth = np.array([[-1, -1, 0], [2, -1, 0], [-1, 2, 0]], float)
    tris = np.array([[0, 1, 2]])
    rest = np.array([[0, 0, -0.5], [5, 5, -0.5], [0, 0, 0.5]])
    cover = P.covering(rest, cloth, tris)
    assert list(cover) == [0, -1, -1]
    posed = rest + [0, 0, 1.0]
    assert P.pushed_through(posed, cloth, tris, cover) == 1
    assert P.pushed_through(rest, cloth, tris, cover) == 0
