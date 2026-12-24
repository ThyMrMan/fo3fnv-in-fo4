"""LAND VHGT decoding and the navmesh lookup grid."""

import struct

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")

from record_convert.navmesh.lookup_grid import build_navmesh_grid


class FakeWriter:
    def __init__(self, start=0x01000800):
        self._next = start

    def alloc_formid(self):
        fid = self._next
        self._next += 1
        return fid


    def derive_formid(self, site, key):
        if not hasattr(self, '_derived'):
            self._derived = {}
        k = (site, repr(key))
        if k not in self._derived:
            self._derived[k] = self.alloc_formid()
        return self._derived[k]
# ---------------------------------------------------------------------------
# LAND VHGT decoding
# ---------------------------------------------------------------------------

def test_vhgt_offset_is_scaled_like_the_deltas():
    """The VHGT offset float is in delta units and scales by 8, like the deltas.

    Regression: the old decoder did `offset / 8` in and `* 8` out, which cancels
    for the deltas but ANNIHILATES the offset — putting exterior terrain
    thousands of units below the objects standing on it (Tamriel 47,6 decoded to
    z=829..3213 while its own REFRs sat at z=18288..19776).
    """
    from record_convert.navmesh.world import decode_vhgt
    offset = 2397.0
    data = struct.pack('<f', offset) + bytes(33 * 33)   # all-zero gradients
    grid = decode_vhgt(data.hex())
    assert grid is not None
    assert grid.min() == pytest.approx(offset * 8.0)
    assert grid.max() == pytest.approx(offset * 8.0)


def test_vhgt_constant_slope_accumulates_linearly():
    from record_convert.navmesh.world import decode_vhgt
    deltas = bytes([1]) * (33 * 33)          # +1 per step on both axes
    data = struct.pack('<f', 0.0) + deltas
    grid = decode_vhgt(data.hex())
    assert grid[0][0] == pytest.approx(8.0)
    assert grid[0][32] == pytest.approx(33 * 8.0)
    assert grid[32][0] == pytest.approx(33 * 8.0)


# ---------------------------------------------------------------------------
# NVNM / NAVI binary layout (validated against real Skyrim.esm records)
# ---------------------------------------------------------------------------


def test_lookup_grid_lists_a_triangle_in_every_cell_it_overlaps():
    """A long triangle is in both cells it crosses; a cell it misses lacks it.

    See: docs/reference/navmesh_engine_contracts.md#the-lookup-grid
    """
    verts = [(0.0, 0.0, 0.0), (190.0, 10.0, 0.0), (10.0, 20.0, 0.0),
             (150.0, 150.0, 0.0), (160.0, 150.0, 0.0), (150.0, 160.0, 0.0)]
    grid = build_navmesh_grid(verts, [(0, 1, 2), (3, 4, 5)], 0.0, 0.0, 200.0, 200.0, 2)
    assert grid == [[0], [0], [], [1]]
