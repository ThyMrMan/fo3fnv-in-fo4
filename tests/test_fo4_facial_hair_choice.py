"""An NPC's FO4 facial hair is chosen once, against all its FNV facial hair meshes drawn together, so a mustache
and a goatee pick the beard covering both, whatever their PNAM order; by what each beard really draws, and how far
it stands off the skin.

See: docs/fork/fo4_pipeline.md#face-fit-head-parts
See: docs/fork/fo4_spikes.md#beard-shapes
"""

import struct
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.spatial import cKDTree

from fo4_import.face import bake as B
from fo4_import.face import hair as H
from fo4_import.spike import head_parts as hp

#: Head depths per view with no head in the way; bytes before a shape block's vertex layout.
OPEN, BEFORE_LAYOUT = [np.full((H.GRID, H.GRID), -np.inf)] * len(H.VIEWS), 100


def test_facial_hair_matches_every_facial_mesh_at_once(monkeypatch):
    """best_beard runs once, on the coverage and height of both meshes; their order does not change what it sees.
    With no hair, the beard picks the hair colour."""
    seen = []
    assets = SimpleNamespace(kept_value=lambda key, make: ('face', 'depths', 'skin'))
    at = SimpleNamespace(npc={}, to_fo4=lambda points: points, fnv=SimpleNamespace(mean=None, triangles=np.zeros(3)))
    monkeypatch.setattr(hp, 'digest', lambda data: 'baseline')
    monkeypatch.setattr(hp, 'surface', lambda points, tris: (np.zeros((1, 3)), None))
    monkeypatch.setattr(hp.fnv_npc, 'frame', lambda d, edid, face: at)
    monkeypatch.setattr(hp.fnv_npc, 'mesh_texture', lambda d, mesh: mesh)
    monkeypatch.setattr(hp.hair, 'image', lambda path: hp.np.zeros(1))
    monkeypatch.setattr(hp.fnv_npc, 'hair_rgb', lambda path, npc: path)
    monkeypatch.setattr(hp, '_colour', lambda a, part, drawn: (part, drawn))
    monkeypatch.setattr(hp, '_drawn', lambda mesh, drawn, at: mesh)
    monkeypatch.setattr(hp.hair, 'coverage', lambda parts, depths, sheer: (frozenset(parts), sheer))
    monkeypatch.setattr(hp.hair, 'height', lambda parts, skin: len(parts))
    monkeypatch.setattr(hp.hair, 'best_beard', lambda a, target, depths, skin: seen.append(target) or (7, 0.5))
    for order in (['mustache', 'goatee'], ['goatee', 'mustache']):
        monkeypatch.setattr(hp.fnv_npc, 'sorted_parts', lambda d, at, o=order: (o, [], []))
        choice = hp.choose(None, 'Npc', assets, b'')
        assert choice.facial_hair == 7 and choice.colour == (7, order[0])
    assert seen == [((frozenset({'mustache', 'goatee'}), True), 2)] * 2


def _shape(alphas: 'tuple | None') -> bytes:
    """A two-vertex shape block of full-precision positions, with vertex colors of `alphas` or none."""
    attrs, words = B.VA_FULL_PRECISION | (B.VA_COLOR if alphas else 0), 5 if alphas else 4
    data = b''.join(struct.pack('<4f', i, 0, 0, 0) + (bytes((9, 9, 9, alphas[i])) if alphas else b'') for i in range(2))
    layout = struct.pack('<QIHI', attrs << 44 | (4 << 24 if alphas else 0) | words, 0, 2, len(data))
    return bytes(BEFORE_LAYOUT) + layout + data


@pytest.mark.parametrize('alphas, want', [((0, 255), [0, 1]), (None, [1, 1])])
def test_vertex_alpha_is_the_colors_last_byte(alphas, want):
    """Vertex alpha is a color's fourth byte over 255; 1 without colors."""
    assert B.vertex_alpha(_shape(alphas)).tolist() == want


def test_sheer_coverage_takes_a_pixels_mean_and_lays_part_over_part():
    """Four samples in one pixel, one opaque: a lock covers it, sheer stubble a quarter of it, two layers 7/16."""
    stubble = np.zeros((4, 3)), np.array([1.0, 0.0, 0.0, 0.0])
    block = H.POOL ** 2
    for parts, sheer, want in (([stubble], False, 1.0), ([stubble], True, 0.25), ([stubble] * 2, True, 7 / 16)):
        assert H.coverage(parts, OPEN, sheer)[0].max() * block == pytest.approx(want)


def test_height_counts_only_what_is_drawn():
    """A part's height off the skin is its opaque samples' mean; clear ones and an empty part count for nothing."""
    skin = cKDTree(np.zeros((1, 3)))
    points = np.array([(0, 0, 1.0), (0, 0, 9.0)])
    assert H.height([(points, np.array([1.0, 0.0]))], skin) == pytest.approx(1.0)
    assert H.height([(points, np.zeros(2))], skin) == 0.0


def test_of_two_beards_drawn_alike_the_one_standing_as_far_off_the_skin_wins(monkeypatch):
    """A painted beard of the wanted outline loses to a real one, and wins where FNV's lies on the skin too."""
    drawn = np.ones((1, 2, 2))
    monkeypatch.setattr(H, 'beard_heights', lambda assets, skull: {1: 0.05, 2: 0.5})
    monkeypatch.setattr(H, 'part_coverages', lambda *args: [(drawn, 1), (drawn * 0.95, 2)])
    assert H.best_beard(None, (drawn, 0.5), OPEN, None)[0] == 2
    assert H.best_beard(None, (drawn, 0.05), OPEN, None)[0] == 1
