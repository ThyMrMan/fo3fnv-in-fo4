"""Stairs materials on stepped collision treads (asset_convert/collision/collision_stairs.py).

See: docs/commentary/asset_convert_collision.md#stairs-material
"""
from types import SimpleNamespace

from asset_convert.collision.collision import _packed_tri_owners


def _tri(a, b, c):
    """A packed-data triangle row indexing vertices a, b, c."""
    return SimpleNamespace(triangle=SimpleNamespace(v_1=a, v_2=b, v_3=c))


def test_packed_triangles_belong_to_the_sub_shape_owning_their_vertices():
    """Owners follow the sub-shape vertex ranges; degenerate rows are skipped
    and a vertex past the last range belongs to the last sub-shape."""
    shape = SimpleNamespace(
        sub_shapes=[SimpleNamespace(num_vertices=3), SimpleNamespace(num_vertices=3)],
        data=SimpleNamespace(triangles=[_tri(0, 1, 2), _tri(3, 3, 4), _tri(3, 4, 5), _tri(9, 10, 11)]))
    assert _packed_tri_owners(shape) == [0, 1, 1]
