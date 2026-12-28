"""Whole-clip pose math gives each frame bit for bit what the same math gives it alone, so clips stay byte-identical."""

import numpy as np
import pytest

from asset_convert.havok import pose_arrays as P
from asset_convert.havok.clip_retarget import (Skeleton, clip_worlds, compose, mat_to_quat_wxyz, quat_wxyz_to_mat, two_bone,
                                               world_positions)
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip

#: Turns whose largest quaternion part is w, x, y and z: each of the four ways back from a matrix.
CORNERS = [(1.0, 0.1, 0.2, 0.3), (0.1, 1.0, 0.2, 0.3), (0.1, 0.2, 1.0, 0.3), (0.1, 0.2, 0.3, 1.0)]


@pytest.fixture
def turns() -> np.ndarray:
    """Unit quaternions: CORNERS, then 400 at random."""
    q = np.vstack([CORNERS, np.random.default_rng(7).normal(size=(400, 4))])
    return q / np.linalg.norm(q, axis=1)[:, None]


@pytest.fixture
def arm() -> Skeleton:
    """A three-bone arm along +X with a turn at each joint."""
    turn = quat_wxyz_to_mat(np.array([0.9, 0.1, 0.3, 0.2]) / np.linalg.norm([0.9, 0.1, 0.3, 0.2]))
    return Skeleton(['Root', 'Upper', 'Fore', 'Hand'], [-1, 0, 1, 2],
                    [np.eye(4), compose((0, 0, 50.0), turn), compose((12.0, 0, 0), turn, 1.02), compose((11.0, 0, 0), turn)])


def clip_of(turns: np.ndarray, bones: tuple) -> DecodedClip:
    """A clip turning each of `bones` by its own run of `turns`."""
    count = len(turns) // len(bones)
    tracks = [BoneTrack(bone=b, rotations=turns[i * count:(i + 1) * count].copy()) for i, b in enumerate(bones)]
    return DecodedClip(name='c', duration=1.0, cycle_type=0, frequency=1.0, times=np.linspace(0, 1, count), tracks=tracks)


def test_turns_and_matrices_match_one_at_a_time(turns):
    """Both conversions, for every branch of the way back."""
    mats = P.quats_to_mats(turns)
    assert np.array_equal(mats, [quat_wxyz_to_mat(q) for q in turns])
    assert np.array_equal(P.mats_to_quats(mats), [mat_to_quat_wxyz(m) for m in mats])


def test_dots_and_lengths_match_numpys_own(turns):
    """A row's dot and length are those of the two vectors alone."""
    assert np.array_equal(P.dots(turns[1:], turns[:-1]), [np.dot(a, b) for a, b in zip(turns[1:], turns[:-1])])
    assert np.array_equal(P.lengths(turns), [np.linalg.norm(q) for q in turns])


def test_one_side_flips_as_a_frame_by_frame_walk_does(turns):
    """Each row is compared with the row before as already flipped; a clip on one side is left alone."""
    walked = turns.copy()
    for k in range(1, len(walked)):
        if np.dot(walked[k], walked[k - 1]) < 0:
            walked[k] = -walked[k]
    assert np.array_equal(P.one_side(turns.copy()), walked) and np.array_equal(P.one_side(walked.copy()), walked)


def test_worlds_of_a_clip_are_each_frames_own(turns, arm):
    """clip_worlds over all frames, and over some, is world_positions of each; an untracked bone rests."""
    clip = clip_of(turns, ('Upper', 'Hand'))
    worlds = clip_worlds(clip, arm)
    assert worlds.shape == (4, 202, 4, 4)
    for f in (0, 77, 201):
        assert np.array_equal(worlds[:, f], world_positions(clip, arm, f))
    assert np.array_equal(clip_worlds(clip, arm, [5, 9]), worlds[:, [5, 9]])


def test_two_bone_puts_the_hand_on_its_target_in_every_frame(turns, arm):
    """The corrected segments reach each target, and a frame's turns are the same alone."""
    worlds = clip_worlds(clip_of(turns, ('Upper', 'Fore')), arm)
    upper, fore, hand = (worlds[i][:, 3, :3] for i in (1, 2, 3))
    target = upper + (0.0, 9.0, 13.0)
    up, down = two_bone(worlds, (1, 2, 3), target, fore - upper)
    reached = upper + ((fore - upper)[:, None] @ up)[:, 0] + ((hand - fore)[:, None] @ down)[:, 0]
    assert np.allclose(reached, target, atol=1e-6)
    alone = two_bone(worlds[:, 40:41], (1, 2, 3), target[40:41], (fore - upper)[40:41])
    assert np.array_equal(alone[0][0], up[40]) and np.array_equal(alone[1][0], down[40])


def test_turns_between_handles_equal_and_opposite_directions():
    """Equal directions need no turn, opposite ones a half turn about the fallback."""
    along, up = np.array([[1.0, 0, 0], [1.0, 0, 0], [1.0, 0, 0]]), np.array([0.0, 0.0, 1.0])
    onto = np.array([[2.0, 0, 0], [-3.0, 0, 0], [0.0, 5.0, 0]])
    out = P.turns_between(along, onto, up)
    assert np.array_equal(out[0], np.eye(3))
    assert np.allclose((along[:, None] @ out)[:, 0], onto / np.linalg.norm(onto, axis=1)[:, None])


def test_slerps_go_the_short_way_and_stop_at_both_ends():
    """No share leaves the start, all of it gives the end, up to sign; near-equal turns do not divide by zero."""
    a, b = np.array([1.0, 0, 0, 0]), -np.array([np.cos(0.5), np.sin(0.5), 0, 0])
    out = P.slerps(np.stack([a, a, a]), b, [0.0, 0.5, 1.0])
    assert np.allclose(out, [a, (np.cos(0.25), np.sin(0.25), 0, 0), -b])
    assert np.array_equal(P.slerps(a, a, [0.3])[0], a)
