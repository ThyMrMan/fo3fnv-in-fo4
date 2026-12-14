"""Tests for asset_convert: BSA extraction and collision winding."""

import tempfile
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# BSA extraction tests
# ---------------------------------------------------------------------------

class TestBsaExtract:
    """Test BSA extraction logic."""

    def test_manifest_round_trip(self):
        from asset_convert.sources.bsa_extract import load_manifest, save_manifest
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = {'extracted_bsas': {
                'test.bsa': {'size': 12345, 'file_count': 100}
            }}
            save_manifest(tmpdir, manifest)
            loaded = load_manifest(tmpdir)
            assert loaded['extracted_bsas']['test.bsa']['size'] == 12345
            assert loaded['extracted_bsas']['test.bsa']['file_count'] == 100

    def test_get_bsa_files(self):
        from asset_convert.sources.bsa_extract import get_bsa_files
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / 'Test - Meshes.bsa').write_bytes(b'BSA\x00')
            (Path(tmpdir) / 'Test - Textures.bsa').write_bytes(b'BSA\x00')
            (Path(tmpdir) / 'Test.bsa').write_bytes(b'BSA\x00')
            (Path(tmpdir) / 'Other.bsa').write_bytes(b'BSA\x00')

            bsas = get_bsa_files(tmpdir, 'Test.esm')
            names = [b.name for b in bsas]
            assert 'Test - Meshes.bsa' in names
            assert 'Test - Textures.bsa' in names
            assert 'Test.bsa' in names
            assert 'Other.bsa' not in names


EXPORT_MESHES = Path('export/Oblivion.esm/meshes')


# ---------------------------------------------------------------------------
# Collision winding
# ---------------------------------------------------------------------------


class TestCollisionWindingRepair:
    """Step 0 (the authored normal) must run WITHOUT the toggle, and the
    inferred steps must stay behind it.

    The split exists because the two halves have different risk: step 0 reads
    a fact the NIF states about itself, while steps 1-3 infer one.  Inference
    inverted a whole vanilla tower once already (leyawiincastle02: 274 of 284
    triangles, 806 walkable cells), so it may only run where the authored
    normals were destroyed.
    """

    def _repair(self, tris, normals, enabled, visual=None, groups=None):
        import os as _os
        from asset_convert.collision import collision_winding as W
        prev = _os.environ.get("TESCONV_COLLISION_WINDING_FIX")
        _os.environ["TESCONV_COLLISION_WINDING_FIX"] = "1" if enabled else "0"
        try:
            return W.repair_inverted_floors(tris, visual, groups, normals)
        finally:
            if prev is None:
                _os.environ.pop("TESCONV_COLLISION_WINDING_FIX", None)
            else:
                _os.environ["TESCONV_COLLISION_WINDING_FIX"] = prev

    #: One up-facing quad, wound counter-clockwise (normal = +Z).
    _UP = (((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
           ((1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)))

    def _reversed(self):
        return [(a, c, b) for a, b, c in self._UP]

    def test_reversed_winding_is_repaired_with_the_toggle_OFF(self):
        """The whole point: vanilla Oblivion gets fixed without opting in."""
        tris = self._reversed()
        normals = [(0.0, 0.0, 1.0)] * len(tris)   # authored: faces UP
        out, n = self._repair(tris, normals, enabled=False)
        assert n == len(tris), 'authored-normal repair must run ungated'
        from asset_convert.collision import collision_winding as W
        assert all(W.face_normal(t)[2] > 0 for t in out)

    def test_correct_winding_is_left_alone(self):
        """Zero false positives on a mesh that already agrees with itself."""
        normals = [(0.0, 0.0, 1.0)] * len(self._UP)
        out, n = self._repair(list(self._UP), normals, enabled=False)
        assert n == 0
        assert out == list(self._UP)

    def test_self_consistent_corruption_is_NOT_touched_ungated(self):
        """Morroblivion's case: normals rewritten to match the bad winding.

        Both sources agree while both are wrong, so step 0 has nothing to
        detect and must not guess -- that is what the toggle is for.
        """
        tris = self._reversed()
        normals = [(0.0, 0.0, -1.0)] * len(tris)  # authored to match, i.e. DOWN
        _out, n = self._repair(tris, normals, enabled=False)
        assert n == 0

    def test_missing_normals_are_never_guessed_at(self):
        tris = self._reversed()
        _out, n = self._repair(tris, [None] * len(tris), enabled=False)
        assert n == 0
        _out, n = self._repair(tris, None, enabled=False)
        assert n == 0

    def test_smoothed_vertex_normals_are_rejected(self):
        """A per-vertex average that did not survive the length test is None.

        Averaging three normals across a smoothed edge yields a short vector
        pointing at none of them (mageguilddesk01: |n| = 0.31); trusting it
        rewound 9 correct faces.
        """
        from asset_convert.collision import collision as C
        assert C._AUTHORED_NORMAL_MIN_LEN > 0.9

    def test_normals_track_shape_tri_soup_ordering(self):
        """_shape_tri_normals must align 1:1 with _shape_tri_soup or normals
        bind to the wrong triangles."""
        from asset_convert.collision import collision as C
        from pyffi.formats.nif import NifFormat
        src = EXPORT_MESHES / 'rocks' / 'seisland' / 'seisland.nif'
        if not src.exists():
            pytest.skip('seisland.nif not exported')
        data = NifFormat.Data()
        with open(src, 'rb') as fh:
            data.read(fh)
        checked = 0
        for root in data.roots:
            for node in root.tree():
                shape = getattr(node, 'shape', None)
                if shape is None:
                    continue
                inner = (shape.shape
                         if isinstance(shape, NifFormat.bhkMoppBvTreeShape)
                         else shape)
                soup = C._shape_tri_soup(inner)
                if soup is None:
                    continue
                normals = C._shape_tri_normals(inner)
                if normals is None:
                    continue
                assert len(normals) == len(soup[0]) == len(soup[1])
                checked += 1
        assert checked, 'expected a mesh collision shape in seisland.nif'


class TestFaceUnderAFloorFacesUp:
    """A flat collision face just under a walkable render skin faces up.

    The saloon porch case: one quad, one half wound down, sitting inside the
    plank between its top skin and its underside.
    See: docs/commentary/asset_convert_collision.md#round-4d-a-face-under-a-floor-faces-up
    """

    _QUAD = (((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (0.0, 4.0, 0.0)),
             ((4.0, 0.0, 0.0), (0.0, 4.0, 0.0), (4.0, 4.0, 0.0)))

    def _skin(self, z, up):
        """A render quad at height z facing up or down."""
        a, b, c, d = (0.0, 0.0, z), (4.0, 0.0, z), (0.0, 4.0, z), (4.0, 4.0, z)
        tris = [(a, b, c), (b, d, c)]
        return tris if up else [(p, r, q) for p, q, r in tris]

    def _repair(self, visual, monkeypatch):
        """Run the gated repair on the half-inverted quad; normal z of each face."""
        from asset_convert.collision import collision_winding as W
        monkeypatch.setenv('TESCONV_COLLISION_WINDING_FIX', '1')
        out, _n = W.repair_inverted_floors(list(self._QUAD), visual, None, None)
        return [round(W.face_normal(t)[2]) for t in out]

    def test_face_inside_a_plank_turns_up(self, monkeypatch):
        """Top skin above, underside below: both halves end up walkable."""
        visual = self._skin(0.3, True) + self._skin(-0.3, False)
        assert self._repair(visual, monkeypatch) == [1, 1]

    def test_face_under_a_top_skin_alone_turns_up(self, monkeypatch):
        """A floor modeled with no underside is still stood on from above."""
        assert self._repair(self._skin(0.3, True), monkeypatch) == [1, 1]

    def test_a_ceiling_keeps_facing_down(self, monkeypatch):
        """A down-facing skin alone is a ceiling; the far floor keeps it an oracle."""
        visual = self._skin(0.0, False) + self._skin(-50.0, True)
        assert self._repair(visual, monkeypatch) == [-1, -1]

    def test_a_skin_beyond_a_plank_does_not_decide(self, monkeypatch):
        """An up skin further than a plank's thickness is another surface."""
        out = self._repair(self._skin(3.0, True), monkeypatch)
        assert out[0] == 1 and out[1] == -1


class TestCoplanarNeighboursAgree:
    """A face the render mesh cannot see takes its coplanar neighbour's winding.

    WoodPlanksGroup01: one collision box over separate render planks, the
    down-facing half of the top quad centred over a gap between them.
    See: docs/commentary/asset_convert_collision.md#coplanar-neighbours-agree
    """

    _QUAD = TestFaceUnderAFloorFacesUp._QUAD
    #: An up-facing render plank under the first half's centre only.
    _PLANK = (((0.0, 0.0, 0.3), (3.0, 0.0, 0.3), (0.0, 3.0, 0.3)),)

    def _normals(self, tris, visual, monkeypatch):
        """Run the gated repair; each face's normal z, rounded."""
        from asset_convert.collision import collision_winding as W
        monkeypatch.setenv('TESCONV_COLLISION_WINDING_FIX', '1')
        out, _n = W.repair_inverted_floors(list(tris), visual, None, None)
        return [round(W.face_normal(t)[2]) for t in out]

    def test_half_over_a_gap_follows_its_seen_half(self, monkeypatch):
        """The half no render plank covers turns up with the half one does."""
        assert self._normals(self._QUAD, self._PLANK, monkeypatch) == [1, 1]

    def test_a_folded_sheet_is_left_alone(self, monkeypatch):
        """A face folded back over its neighbour is two-sided, not one surface."""
        folded = (self._QUAD[0], ((4.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 4.0, 0.0)))
        assert self._normals(folded, self._PLANK, monkeypatch) == [1, -1]
