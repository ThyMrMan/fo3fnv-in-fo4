"""face.wrap: Fallout 4's face laid on another surface, the lids and eyes going with it, and who the stage reshapes.

See: docs/fork/fo4_facegen_plan.md#wrapped-heads
"""

import struct

import numpy as np
import pytest

from fo4_import.face import chargen
from fo4_import.face import facegeom as FG
from fo4_import.face import wrap as W
from fo4_import.spike import whole_faces
from fo4_import.spike.facegen_skin import Face


# ---------------------------------------------------------------------------
# The face
# ---------------------------------------------------------------------------

def _sheet(side: int, step: float) -> tuple:
    """(points, triangles) of a flat square grid of `side` points a side, facing +Z."""
    x, y = np.meshgrid(np.arange(side), np.arange(side))
    points = np.column_stack([x.ravel() * step, y.ravel() * step, np.zeros(side * side)])
    at = np.arange(side * side).reshape(side, side)
    a, b, c, d = at[:-1, :-1].ravel(), at[:-1, 1:].ravel(), at[1:, :-1].ravel(), at[1:, 1:].ravel()
    return points, np.vstack([np.column_stack([a, b, d]), np.column_stack([a, d, c])])


def test_share_ends_behind_and_above_the_eyes():
    """The face is whole at the eyes and nothing at the skull and the ears."""
    points = np.array([(0, 0, 0), (0, -W.BEHIND[1], 0), (0, 0, W.ABOVE[1]), (0, -sum(W.BEHIND) / 2, 0)], float)
    assert W.share(points, np.zeros(3)).tolist() == pytest.approx([1, 0, 0, 0.5])


def test_tied_joins_only_facing_sides():
    """Near points back to back are tied; a side's neighbors and far points not."""
    points = np.array([(0, 0, 0), (0, 0, 0.1), (0.1, 0, 0), (0, 0, 5)], float)
    normals = np.array([(0, 0, 1), (0, 0, -1), (0, 0, 1), (0, 0, -1)], float)
    assert sorted(map(tuple, W.tied(points, normals).tolist())) == [(0, 1), (1, 2)]


def test_laid_reaches_the_surface_where_pulled():
    """A sheet lands on one lifted over it where it is face, and the rest that nothing pulls follows the mesh."""
    points, tris = _sheet(9, 0.5)
    onto = _sheet(17, 0.25)
    lifted = onto[0] + (0, 0, 0.4)
    assert W.laid(points, tris, lifted, onto[1], np.ones(81))[:, 2] == pytest.approx(0.4, abs=0.02)
    part = W.laid(points, tris, lifted, onto[1], (points[:, 0] < 2).astype(float))
    assert part[points[:, 0] == 0, 2] == pytest.approx(0.4, abs=0.05) and np.ptp(part[:, 2]) < 0.1


def test_laid_ignores_a_surface_facing_away():
    """A surface seen from behind, as the inside of a cheek is, pulls nothing."""
    points, tris = _sheet(9, 0.5)
    onto, corners = _sheet(17, 0.25)
    assert W.laid(points, tris, onto + (0, 0, 0.4), corners[:, ::-1], np.ones(81)) == pytest.approx(points, abs=1e-6)


# ---------------------------------------------------------------------------
# The other parts
# ---------------------------------------------------------------------------

def test_carried_parts_go_with_the_surface_nearest():
    """A part off a sheet moves as the sheet beside it does."""
    points, tris = _sheet(9, 0.5)
    moves = np.where(points[:, :1] < 2, (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))
    got = W.carried(np.array([(0.5, 2, 0.2), (3.5, 2, 0.2)]), (points, tris), moves)
    assert got == pytest.approx(np.array([(0, 0, 1), (0, 1, 0)]), abs=1e-3)


def test_shut_lids_still_meet():
    """An upper lid raised off a lower one that stays meets it again when both blink; lids pushed together may stay."""
    points, blink = np.array([(0, 0, 1), (0, 0, 0)], float), np.array([(0, 0, -1), (0, 0, 0)], float)
    for up, gap in ((0.2, 0.0), (-0.2, -0.2)):
        moves = W.shut(points, np.array([(0, 0, up), (0, 0, 0)], float), blink)
        closed = points + moves + blink
        assert closed[0, 2] - closed[1, 2] == pytest.approx(gap, abs=1e-6)


def test_ball_finds_its_sphere():
    """The center and radius of points on part of a sphere."""
    way = np.random.default_rng(0).normal(size=(50, 3))
    way[:, 1] = abs(way[:, 1])
    center, radius = W.ball(np.array((1, 2, 3)) + 1.5 * way / np.linalg.norm(way, axis=1, keepdims=True))
    assert center == pytest.approx((1, 2, 3)) and radius == pytest.approx(1.5)


def test_lids_keep_off_the_eyeballs():
    """A face pushed into the eyes leaves each ball round and every lid point as far off its ball as before."""
    way = np.random.default_rng(1).normal(size=(80, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    eyes = np.vstack([way + (3, 0, 0), way - (3, 0, 0)])
    lids = np.vstack([1.1 * way[way[:, 1] > 0] + side for side in ((3, 0, 0), (-3, 0, 0))])
    tris = np.arange(len(lids) // 3 * 3).reshape(-1, 3)
    out, balls = W.over_eyes((lids, tris), lids * (0.05, -0.2, 0.05), eyes)
    for side in (1, -1):
        ball, lid = eyes[:, 0] * side > 0, lids[:, 0] * side > 0
        assert np.ptp(balls[ball], axis=0) == pytest.approx(0, abs=1e-9)
        center = np.array((3 * side, 0, 0)) + balls[ball][0]
        assert np.linalg.norm(lids[lid] + out[lid] - center, axis=1) == pytest.approx(1.1)


# ---------------------------------------------------------------------------
# Who is reshaped, and from what
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('names, who', [((), [False, False]), (('benny',), [True, False]),
                                        ((whole_faces.EVERYONE,), [True, True])])
def test_only_the_named_are_reshaped(names, who):
    """--reshape matches names in any case, 'all' takes everyone."""
    faces = [Face(1, 'Benny', False, False), Face(2, 'Veronica', True, False)]
    assert [f.reshaped for f in whole_faces.reshaped(faces, frozenset(names))] == who


def test_a_part_names_its_expressions_and_its_chargen_file():
    """part_tri tells a head part's two .tri files apart by the NAM0 before each."""
    subs = [(tag, data) for kind, name in ((1, b'face.tri\0'), (2, b'faceChargen.tri\0'))
            for tag, data in ((b'NAM0', struct.pack('<I', kind)), (b'NAM1', name))]
    part = FG.Rec('p.esp', b'HDPT', subs)
    assert chargen.part_tri(part) == 'faceChargen.tri'
    assert chargen.part_tri(part, chargen.EXPRESSIONS) == 'face.tri'
    assert chargen.part_tri(FG.Rec('p.esp', b'HDPT', [])) == ''
