"""FNV's navmesh island outlines (NAVI's NVMI) as FO4's.

A cell holds at most one main navmesh; every other one is an island, whose
NVMI carries an outline (bounds, vertices, triangles). While the cell isn't
loaded, both engines tell which navmesh a position is on by these outlines.

See: docs/fork/fo4_pipeline.md#navmesh-islands
"""

import struct

from fo4_import.pipeline.export_index import export_masters, master_map, own_records
from fo4_import.pipeline.master_space import renumber

#: FNV NVMI: flags, navmesh, location, grid Y and X, center; an island's bounds, vertex and triangle counts follow.
FNV_INFO, FNV_BOUNDS = struct.Struct('<3I2h3f'), struct.Struct('<24s2H')
#: The Is Island flag of an NVMI, the same bit in both games.
IS_ISLAND = 0x20


def outline(info: bytes) -> bytes:
    """FNV NVMI `info`'s island as FO4 writes it (bounds, triangles, vertices); b'' for a main navmesh."""
    if not FNV_INFO.unpack_from(info)[0] & IS_ISLAND:
        return b''
    bounds, verts, tris = FNV_BOUNDS.unpack_from(info, FNV_INFO.size)
    at = FNV_INFO.size + FNV_BOUNDS.size
    split = at + verts * 12
    return (bounds + struct.pack('<I', tris) + info[split:split + tris * 6]
            + struct.pack('<I', verts) + info[at:split])


def islands(export_dir) -> dict:
    """{FNV navmesh FormID: outline()} of the plugin's NAVI and its masters', the newest entry of each navmesh."""
    folder, out = str(export_dir), {}
    layers = [(folder, ()), *((m, master_map(folder, m)) for m in reversed(export_masters(folder)))]
    for source, mapping in layers:
        for rec in own_records(source, 'NAVI'):
            for info in (bytes.fromhex(value) for key, value in rec.items() if key.startswith('NVMI[')):
                out.setdefault(f'{renumber(FNV_INFO.unpack_from(info)[1], mapping):08X}', outline(info))
    return out
