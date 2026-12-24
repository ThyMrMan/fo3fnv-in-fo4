"""Reading an FO3/FNV navmesh's vertices.

See: docs/commentary/fo3fnv_export_records.md#navmesh-authored-not-generated
"""

import struct


#: Bytes per NVVX vertex: three f32.
_VERTEX_SIZE = 12


def parse_vertices(raw: bytes) -> list:
    """NVVX -> [(x, y, z)] in world units."""
    return [struct.unpack_from('<3f', raw, i * _VERTEX_SIZE)
            for i in range(len(raw) // _VERTEX_SIZE)]
