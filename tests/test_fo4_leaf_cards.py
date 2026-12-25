"""A generated tree's leaf cards: cut to their picture's outline, and few enough to see through as vanilla's plants."""

import numpy as np
import pytest

from fo4_import.nif import leaf_cards as L

#: Corner UVs of a card showing the picture's left half, in the generator's order (BL, BR, TR, TL).
LEFT_HALF = ((0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0))


def _group(centers, uv=LEFT_HALF, side=10.0):
    """Upright cards of `side` units a side at `centers`, facing Y."""
    around = np.array([(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)]) * side / 2
    verts = np.concatenate([np.array(c, float) + around for c in centers])
    return {'texture': 'leaves', 'verts': verts, 'uvs': np.tile(np.array(uv, float), (len(centers), 1)),
            'normals': np.tile((0.0, 0.0, 1.0), (len(verts), 1)), 'colors': np.ones((len(verts), 4)), 'tris': None}


def _area(group):
    """The area of `group`'s triangles."""
    a, b, c = (group['verts'][group['tris'][:, i]] for i in range(3))
    return np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2


@pytest.fixture
def picture():
    """A round leaf amid the left half; the right half, on no card, is solid."""
    y, x = np.mgrid[0:64, 0:128]
    return ((x - 32) ** 2 + (y - 32) ** 2 < 300) | (x >= 64)


@pytest.mark.parametrize('uv', [LEFT_HALF, tuple((0.5 - u, v) for u, v in LEFT_HALF)])
def test_a_cut_card_holds_its_leaf_where_it_was(picture, uv):
    """Straight and mirrored: every corner's UV is at its old place, the leaf is inside, and the card faces as it did."""
    group = _group([(0, 0, 0)], uv)
    (out,) = L.light_leaves([group], picture)
    u, v = out['uvs'].T
    mirrored = uv[0][0] > uv[1][0]
    assert np.allclose(out['verts'][:, 0], (0.5 - u if mirrored else u) * 20 - 5, atol=1e-4)
    assert np.allclose(out['verts'][:, 2], 5 - v * 10, atol=1e-4)
    assert u.min() * 128 <= 15 and u.max() * 128 >= 49 and 0.2 < _area(out) / 100 < 0.35
    a, b, c = out['verts'][out['tris'][0]]
    assert np.cross(b - a, c - a)[1] < 0 and len(out['verts']) == len(out['normals']) == len(out['colors']) <= 8


def test_a_crowded_crown_is_thinned_to_the_layers_and_keeps_its_ends(picture):
    """4,000 cards in two groups come down to LAYERS of the crown's side, its farthest cards still there."""
    centers = np.random.default_rng(1).uniform(-50, 50, (4000, 3))
    groups = L.light_leaves([_group(centers[:3000]), _group(centers[3000:])], picture)
    points, sides = np.concatenate([g['verts'] for g in groups]), np.ptp(centers, axis=0) + (10, 0, 10)
    assert sum(map(_area, groups)) == pytest.approx(L.LAYERS * sides[2] * (sides[0] + sides[1]) / 2, rel=0.02)
    assert len(groups) == 2 and (np.ptp(points, axis=0) > 90).all()


def test_a_sparse_crown_keeps_every_card(picture):
    """Four cards far apart are only cut; one that shows nothing keeps its whole shape."""
    centers = [(x, 0, z) for x in (0, 100) for z in (0, 100)]
    assert 80 < _area(L.light_leaves([_group(centers)], picture)[0]) < 140
    assert _area(L.light_leaves([_group(centers)], np.zeros((64, 128), bool))[0]) == pytest.approx(400)
