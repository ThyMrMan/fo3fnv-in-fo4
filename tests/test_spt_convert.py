"""SpeedTree (.spt): the parser and the geometry generator."""

from pathlib import Path

import numpy as np
import pytest

from asset_convert.speedtree.spt_parser import parse_spt, SptParseError, BezierSpline
from asset_convert.speedtree import spt_generator

_EXPORT = Path('export/Oblivion.esm/trees')
_HAVE_EXPORT = _EXPORT.is_dir() and any(_EXPORT.glob('*.spt'))

try:
    from asset_convert.nif.pyffi_monkey_patch import apply_patches
    apply_patches()
    from pyffi.formats.nif import NifFormat
    _HAVE_PYFFI = True
except (ImportError, AttributeError):
    _HAVE_PYFFI = False


# ---------------------------------------------------------------------------
# BezierSpline
# ---------------------------------------------------------------------------

class TestBezierSpline:
    def test_constant_curve(self):
        s = BezierSpline.parse('BezierSpline 0.5 0.5 0\n{\n2\n'
                               '0 1 1 0 0.1\n1 0 1 0 0.1\n}\n')
        assert s.eval(0.0) == 0.5
        assert s.eval(1.0) == 0.5
        assert s.lo == s.hi == 0.5

    def test_range_maps_curve(self):
        # y goes 1 -> 0 over x; value = lo + y*(hi-lo)
        s = BezierSpline.parse('BezierSpline 10 20 0\n{\n2\n'
                               '0 1 1 0 0.1\n1 0 1 0 0.1\n}\n')
        assert abs(s.eval(0.0) - 20.0) < 1e-3   # y=1 -> hi
        assert abs(s.eval(1.0) - 10.0) < 1e-3   # y=0 -> lo

    def test_variance_bounds(self):
        s = BezierSpline.parse('BezierSpline 0 10 2\n{\n2\n'
                               '0 1 1 0 0.1\n1 0 1 0 0.1\n}\n')
        rng = np.random.default_rng(0)
        vals = [float(s.eval_var(0.0, rng)) for _ in range(200)]
        base = s.eval(0.0)
        assert all(abs(v - base) <= 2.0 + 1e-6 for v in vals)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _HAVE_EXPORT, reason='Oblivion tree export unavailable')
class TestParser:
    def test_all_spts_parse_completely(self):
        files = sorted(_EXPORT.glob('*.spt'))
        assert len(files) > 50
        for p in files:
            t = parse_spt(p)                       # raises on trailing bytes
            assert t.version == '__IdvSpt_02_'
            assert t.num_levels >= 2
            assert len(t.levels) == t.num_levels
            assert t.size > 0
            assert t.bark_texture

    def test_known_tree_values(self):
        oak = _EXPORT / 'treeenglishoakforestsu.spt'
        if not oak.exists():
            pytest.skip('oak sample missing')
        t = parse_spt(oak)
        assert t.size == 200.0
        assert t.num_levels == 4
        # trunk stores gravity 1 (stay vertical)
        assert t.levels[0].gravity.lo == 1.0
        assert t.leaf_maps                          # composite leaf textures
        assert t.leaf_quads                         # section 10002 UV crops

        willow = _EXPORT / 'treeweepingwillowsu.spt'
        if willow.exists():
            w = parse_spt(willow)
            # willow leaves store gravity 90 (hang straight down)
            assert w.levels[-1].gravity.lo == 90.0
            # branch levels store the strong upward gravity 2..4
            assert w.levels[1].gravity.hi == 4.0

    def test_bad_data_raises(self):
        with pytest.raises((SptParseError, Exception)):
            parse_spt(__file__)                     # this .py file is not an spt


# ---------------------------------------------------------------------------
# Geometry generator
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _HAVE_EXPORT, reason='Oblivion tree export unavailable')
class TestGenerator:
    def _build(self, stem):
        return spt_generator.build_tree(parse_spt(_EXPORT / f'{stem}.spt'))

    def test_bark_and_leaves_present(self):
        geo = self._build('treeenglishoakforestsu')
        assert len(geo.bark_verts) > 100
        assert len(geo.bark_tris) > 100
        assert geo.leaf_groups
        assert sum(len(g['verts']) for g in geo.leaf_groups) > 100

    def test_bark_winding_faces_outward(self):
        # geometric triangle normals must align with the radial vertex normals
        # (inverted winding renders the trunk visible only from inside)
        geo = self._build('treeenglishoakforestsu')
        vs, ns = geo.bark_verts, geo.bark_normals
        tris = geo.bark_tris
        gn = np.cross(vs[tris[:, 1]] - vs[tris[:, 0]],
                      vs[tris[:, 2]] - vs[tris[:, 0]])
        gl = np.linalg.norm(gn, axis=1)
        ok = gl > 1e-6
        gn = gn[ok] / gl[ok, None]
        vn = (ns[tris[:, 0]] + ns[tris[:, 1]] + ns[tris[:, 2]])[ok] / 3.0
        dots = (gn * vn).sum(axis=1)
        assert (dots > 0).mean() > 0.8

    def test_deterministic(self):
        a = self._build('shrubdeadbush')
        b = self._build('shrubdeadbush')
        assert np.array_equal(a.bark_verts, b.bark_verts)

    def test_willow_drapes_below_branches(self):
        # weeping willow leaf gravity = 90 -> hanging strands reach well below
        # the lowest branch attachment
        geo = self._build('treeweepingwillowsu')
        assert geo.leaf_groups
        leaf_z = min(g['verts'][:, 2].min() for g in geo.leaf_groups)
        # foliage descends into the lower third of the tree
        assert leaf_z < geo.height * 0.55

    def test_collision_soup_present(self):
        geo = self._build('treeenglishoakforestsu')
        assert geo.collision_verts and geo.collision_tris
        # trunk tube must be in the soup
        total = sum(len(t) for t in geo.collision_tris)
        assert total > 20
