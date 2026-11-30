"""FNV navmesh cover written as FO4's cover edges (fo4_import.spike.nav_cover).

See: docs/fork/fo4_pipeline.md#navmesh-cover
"""

import struct

from fo4_import.spike import nav_cover as NC
from fo4_import.spike import navmesh as NM


def _square(first: int, second: int) -> list:
    """The two triangles of square 0-1-2-3, with their cover flags."""
    return [[0, 1, 2, -1, -1, 1, 0, first], [2, 3, 0, -1, -1, 0, 0, second]]


def _fields(packed: bytes) -> tuple:
    """(left, right vertex, height, joins, step-outs, chain start)."""
    a, b, data = NC.COVER.unpack(packed)
    return a, b, data >> 3 & 31, data >> 8 & 7, data >> 11 & 7, data >> 14 & 7, data >> 17 & 7, data >> 31


def test_a_height_step_is_half_of_fnvs():
    """The ledge and the tallest keep FO4's own values."""
    assert [NC.height(v) for v in (2, 4, 14, 15)] == [2, 8, 28, 31]


def test_joined_edges_share_the_lower_height_and_a_lone_end_joins_nothing():
    """Max cover on 0-1, 64 units on 1-2: one chain from vertex 2 to 0."""
    packed, maps, flags = NC.cover(_square(15 | 4 << 6, 0))
    assert [_fields(p) for p in packed] == [(2, 1, 8, 0, 2, 0, 0, 1), (1, 0, 31, 2, 0, 0, 0, 0)]
    assert [NC.MAPPING.unpack(m) for m in maps] == [(0 << 2 | 1, 0), (0 << 2 | 0, 1)] and flags == {0: 0b11}


def test_a_closed_run_joins_its_last_edge_to_its_first():
    """A room walled all round, as Fallout4.esm 000B0FCB stores it: joins 7 everywhere, one chain start."""
    packed, maps, flags = NC.cover(_square(15 | 15 << 6, 15 | 15 << 6))
    fields = [_fields(p) for p in packed]
    assert [f[2:] for f in fields] == [(31, 7, 7, 0, 0, i == 0) for i in range(4)] and flags == {0: 3, 1: 3}
    assert all(a[1] == b[0] for a, b in zip(fields, fields[1:] + fields[:1])) and len(maps) == 4


def test_stepping_out_at_the_second_vertex_is_fo4s_left():
    """0x10 is the edge's first vertex, at the right of an actor facing it."""
    assert _fields(NC.cover(_square(4 | 0x20, 0))[0][0])[5:7] == (1, 0)
    assert _fields(NC.cover(_square(4 | 0x10, 0))[0][0])[5:7] == (0, 1)


def test_an_inner_edge_a_linked_edge_and_a_wall_without_cover_have_none():
    """The CK asserts on cover on an edge that isn't outside; FNV's value 1 is a wall with no cover."""
    inner, linked, wall = _square(0, 0), _square(15, 0), _square(1, 0)
    inner[0][3:6], inner[0][7] = [1, -1, 1], 15
    linked[0][3], linked[0][6] = 0, 1
    assert [NC.cover(t) for t in (inner, linked, wall)] == [([], [], {})] * 3


def test_a_triangles_flags_name_its_cover_edges_and_the_arrays_follow_the_doors():
    """FNV's cover value never reaches FO4's triangle, which the engine reads as a mask of edges."""
    verts = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]
    nvnm = NM.pack_nvnm((0, 1), verts, _square(8 << 6, 1), [], [], [1.0, 1.0])
    at = 16 + 4 + 12 * 4 + 4
    assert [NM.FO4_TRIANGLE.unpack_from(nvnm, at + i * 21)[9] for i in range(2)] == [2, 0]
    assert struct.unpack_from('<3I', nvnm, at + 42) == (0, 0, 1)
    assert NC.COVER.unpack_from(nvnm, at + 54)[:2] == (2, 1)
    assert struct.unpack_from('<IHHI', nvnm, at + 62) == (1, 1, 0, 0)
