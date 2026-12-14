"""A shape that declares vertices and ships none is cleared: LODGen crashes on one."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def nif():
    if not hasattr(time, 'clock'):
        time.clock = time.perf_counter
    from asset_convert.nif.pyffi_monkey_patch import apply_patches
    apply_patches()
    from pyffi.formats.nif import NifFormat
    return NifFormat


def _shape_with_no_vertex_array(NifFormat):
    """Rebuild the authored defect exactly as it comes off disk.

    Read back from the real file, `LeyawiinLowerDoor01` is
    ``num_vertices=16, has_vertices=False, len(vertices)=0`` with 6 triangles
    whose highest index is 15. `update_size()` alone will not produce that —
    it sizes the array from `num_vertices` regardless of the flag — so the
    list is sized while the count is still 0 and the count set afterwards.
    """
    shape = NifFormat.NiTriShape()
    data = NifFormat.NiTriShapeData()
    shape.data = data

    data.has_vertices = False              # <- the defect
    data.num_vertices = 0
    data.vertices.update_size()            # -> genuinely empty, as on read
    data.num_vertices = 16

    data.has_normals = True
    data.normals.update_size()
    data.has_vertex_colors = True
    data.vertex_colors.update_size()
    data.num_uv_sets = 1
    data.uv_sets.update_size()

    tris = [(0, 1, 2), (3, 4, 5), (6, 7, 8),
            (9, 10, 11), (12, 13, 14), (13, 14, 15)]
    data.num_triangles = len(tris)
    data.num_triangle_points = len(tris) * 3
    data.triangles.update_size()
    for t, (a, b, c) in zip(data.triangles, tris):
        t.v_1, t.v_2, t.v_3 = a, b, c
    return shape, data


class TestVertexlessShapeIsCleared:

    def test_the_fixture_reproduces_the_authored_defect(self, nif):
        """Guard on the guard: if this stops being reproducible the test
        below proves nothing."""
        _shape, data = _shape_with_no_vertex_array(nif)
        # Exactly what the real file reads back as.
        assert data.num_vertices == 16
        assert not data.has_vertices
        assert len(data.vertices) == 0, 'fixture is not vertex-less'
        assert len(data.get_triangles()) == 6
        assert max(max(t) for t in data.get_triangles()) == 15, \
            'triangles must index vertices that are not there'
