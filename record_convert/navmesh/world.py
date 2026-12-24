"""Decoding a LAND record's heights."""

import numpy as np


_LAND_VERTS = 33
_VHGT_UNIT = 8.0


def decode_vhgt(vhgt_hex):
    """Decode LAND VHGT into a 33x33 grid of absolute Z (game units).

    BOTH the offset and the accumulated deltas scale by _VHGT_UNIT.
    See: docs/commentary/record_convert_navmesh.md#vhgt-offset-scales-too
    """
    try:
        data = bytes.fromhex(vhgt_hex)
    except ValueError:
        return None
    if len(data) < 4 + _LAND_VERTS * _LAND_VERTS:
        return None
    offset = float(np.frombuffer(data, dtype='<f4', count=1)[0])
    deltas = np.frombuffer(data, dtype=np.int8, offset=4,
                           count=_LAND_VERTS * _LAND_VERTS
                           ).reshape(_LAND_VERTS, _LAND_VERTS).astype(np.float64)
    row_starts = np.cumsum(deltas[:, 0])
    grid = np.cumsum(deltas, axis=1)
    grid = grid - deltas[:, [0]] + row_starts[:, None]
    return (grid + offset) * _VHGT_UNIT
