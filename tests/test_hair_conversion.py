"""The FaceGen .tri codec: refuses bad input and round-trips what it reads."""

import os
import struct

import pytest

from asset_convert.character.facegen_tri import MAGIC, TriError, TriFile

_HAIR_DIR = os.path.join('export', 'Oblivion.esm', 'meshes', 'characters', 'hair')
_HAS_SOURCE = os.path.isdir(_HAIR_DIR)
_needs_source = pytest.mark.skipif(not _HAS_SOURCE,
                                   reason='Oblivion hair export not present')


def _tri(name):
    return TriFile.from_file(os.path.join(_HAIR_DIR, name + '.tri'))


# ---------------------------------------------------------------------------
# Codec
# ---------------------------------------------------------------------------


def test_rejects_non_tri():
    with pytest.raises(TriError):
        TriFile.from_bytes(b'NOTATRI\0' + b'\0' * 64)


def test_rejects_truncated_vertex_block():
    header = MAGIC + struct.pack('<10I', 100, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    header += b'\0' * 16
    with pytest.raises(TriError):
        TriFile.from_bytes(header)          # promises 100 verts, supplies none


@_needs_source
def test_roundtrip_every_vanilla_hair_tri():
    """Parse + re-serialize every shipped hair .tri without drift."""
    names = [f[:-4] for f in os.listdir(_HAIR_DIR) if f.lower().endswith('.tri')]
    assert names, 'no hair .tri files found'
    for name in names:
        src = _tri(name)
        back = TriFile.from_bytes(src.to_bytes())
        assert back.vertices == src.vertices, name
        assert back.faces == src.faces, name
        assert set(back.morphs) == set(src.morphs), name
        for morph, deltas in src.morphs.items():
            peak = max((abs(c) for d in deltas for c in d), default=0.0)
            tol = max(peak / 32767.0 * 1.5, 1e-6)
            for a, b in zip(deltas, back.morphs[morph]):
                for x, y in zip(a, b):
                    assert abs(x - y) <= tol, (name, morph)


# ---------------------------------------------------------------------------
# The morph IS hair length
# ---------------------------------------------------------------------------

@_needs_source
def test_hair_morph_only_ever_lengthens():
    """HairMorph extends hair DOWNWARD, never upward.

    This is the measurement the whole bake rests on: across the shipped hair
    set the morph lowers the mesh's z-minimum (or leaves it alone for the
    short/spiky styles that have no length to add) and never raises it.
    """
    names = [f[:-4] for f in os.listdir(_HAIR_DIR) if f.lower().endswith('.tri')]
    grew_down = 0
    for name in names:
        tri = _tri(name)
        deltas = tri.hair_morph()
        if deltas is None:
            continue
        base_zmin = min(v[2] for v in tri.vertices)
        morphed_zmin = min(v[2] for v in tri.morphed_vertices(deltas, 1.0))
        # Never shorter than the base mesh.
        assert morphed_zmin <= base_zmin + 1e-3, name
        if morphed_zmin < base_zmin - 0.01:
            grew_down += 1
    assert grew_down > len(names) // 2, 'expected most hairs to lengthen'


@_needs_source
def test_weight_zero_is_the_untouched_base_mesh():
    tri = _tri('style03')
    assert tri.morphed_vertices(tri.hair_morph(), 0.0) == tri.vertices


# ---------------------------------------------------------------------------
# In-game defects found on the first playable build
# ---------------------------------------------------------------------------

_BUILT = os.path.join('output', 'Oblivion.esm', 'meshes', 'tes4',
                      'characters', 'hair')


def _mesh_bounds(path):
    """(min, max) per axis over every vertex in a NIF."""
    from asset_convert.nif.pyffi_monkey_patch import apply_patches
    apply_patches()
    from pyffi.formats.nif import NifFormat
    data = NifFormat.Data()
    with open(path, 'rb') as fh:
        data.read(fh)
    lo = [1e9] * 3
    hi = [-1e9] * 3
    for block in data.blocks:
        if not isinstance(block, (NifFormat.NiTriShape, NifFormat.NiTriStrips)):
            continue
        if block.data is None:
            continue
        for v in block.data.vertices:
            for i, c in enumerate((v.x, v.y, v.z)):
                lo[i] = min(lo[i], c)
                hi[i] = max(hi[i], c)
    return lo, hi


def test_built_hair_is_fitted_not_a_passthrough():
    """The written meshes really carry the head fit, per gender.

    The male and female Skyrim skulls differ (max 1.23 units over the scalp),
    so the two gendered outputs of a unisex hair must differ from the source
    AND from each other.
    """
    if not (os.path.isdir(_BUILT) and os.path.isdir(_HAIR_DIR)):
        pytest.skip('converted hair not built')

    checked = 0
    for stem in ('bretonmaletonsure', 'style03'):     # unisex styles
        src = os.path.join(_HAIR_DIR, stem + '.nif')
        out_m = os.path.join(_BUILT, stem + '.nif')
        out_f = os.path.join(_BUILT, stem + '__f.nif')
        if not all(os.path.isfile(p) for p in (src, out_m, out_f)):
            continue
        src_lo, src_hi = _mesh_bounds(src)
        m_lo, m_hi = _mesh_bounds(out_m)
        f_lo, f_hi = _mesh_bounds(out_f)
        # fitted: moved from the source, but still recognisably the same
        # hairstyle (no uniform blow-up -- the old guessed-scale failure)
        for lo, hi in ((m_lo, m_hi), (f_lo, f_hi)):
            moved = max(abs(o - s) for o, s in zip(lo + hi, src_lo + src_hi))
            assert moved > 0.5, stem
            for axis in range(3):
                r = (hi[axis] - lo[axis]) / (src_hi[axis] - src_lo[axis])
                assert 0.8 < r < 1.35, (stem, axis, r)
        # gendered: the two fits differ
        gender_delta = max(abs(a - b) for a, b in zip(m_lo + m_hi,
                                                      f_lo + f_hi))
        assert gender_delta > 0.05, stem
        checked += 1
    assert checked, 'no hair triples compared'
