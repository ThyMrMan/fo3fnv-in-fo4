"""FNV static collections placed as their parts: a reference per part, where the GECK put it.

FNV's SCOL mesh is the GECK's merge of its parts, collision included; in
FO4 that merged collision walled off open ground. A SCOL record lists each
part (ONAM, a STAT) and its placements (DATA: position, rotation, scale; 28
bytes each). The export drops them, so they are read from FalloutNV.esm.
A placement rotates as a reference does, Rx(-x)·Ry(-y)·Rz(-z). A part
reference's FormID is hashed from its SCOL reference's FNV FormID and its
index in the SCOL's list (PART_SITE); a part's base is its FNV STAT, on
FNV's FormID as when it is placed by itself. A piece of furniture packed with
parts (whole) keeps its merged mesh and is placed as any static.

See: docs/fork/fo4_pipeline.md#whole-collections
See: docs/fork/fo4_spikes.md#spike-4-exterior
"""

import math
import struct

import numpy as np

from fo4_import.base.install import source_walk
from record_convert.base.plugin_reader import subrecords

#: derive_formid site of a part reference (key: SCOL reference FormID, part index).
PART_SITE = 'FNV SCOL part'
PLACEMENT = struct.Struct('<7f')
#: XMarker, what a split reference scripts can name leaves on its own FormID, and the record flag Persistent.
SWITCH, PERSISTENT = 0x3B, 0x400
#: A collection of this many parts in bounds no longer than this (game units) is placed whole.
WHOLE_PARTS, WHOLE_SPAN = 50, 256


def whole(parts: int, bounds: tuple) -> bool:
    """Whether a collection of `parts` parts with OBND `bounds` is placed whole.
    See: docs/fork/fo4_pipeline.md#whole-collections
    """
    sides = [hi - lo for lo, hi in zip(bounds[:3], bounds[3:])]
    return parts >= WHOLE_PARTS and 0 < max(sides, default=0) <= WHOLE_SPAN


def _contents(body: bytes) -> tuple:
    """(SCOL record `body`'s parts [(part FormID, (x, y, z, rx, ry, rz, scale))], its OBND)."""
    part, placed, bounds = None, [], ()
    for tag, data in subrecords(body):
        if tag == b'OBND':
            bounds = struct.unpack('<6h', data)
        elif tag == b'ONAM':
            part = struct.unpack('<I', data)[0]
        elif tag == b'DATA' and part is not None:
            placed += [(part, p) for p in PLACEMENT.iter_unpack(data)]
    return placed, bounds


def read_parts(scols: set) -> dict:
    """{FormID: _contents()'s parts} of the SCOLs in `scols` not placed whole()."""
    found = {rec.form_id: _contents(rec.body) for rec, _ in source_walk(b'SCOL') if rec.form_id in scols}
    return {fid: placed for fid, (placed, bounds) in found.items() if not whole(len(placed), bounds)}


def rotation(angles: tuple) -> np.ndarray:
    """A reference's rotation matrix (applied as M @ v) for its (x, y, z) angles."""
    (cx, sx), (cy, sy), (cz, sz) = ((math.cos(-a), math.sin(-a)) for a in angles)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rx @ ry @ rz


def angles(m: np.ndarray) -> tuple:
    """The (x, y, z) angles whose rotation is `m`."""
    b = math.asin(max(-1.0, min(1.0, m[0, 2])))
    return -math.atan2(-m[1, 2], m[2, 2]), -b, -math.atan2(-m[0, 1], m[0, 0])


def compose(position: tuple, angle: tuple, scale: float, placement: tuple) -> tuple:
    """(position, angles, scale) of a part at `placement` in a reference placed so."""
    m = rotation(angle)
    at = np.array(position) + scale * m @ np.array(placement[:3])
    return tuple(at.tolist()), angles(m @ rotation(placement[3:6])), scale * placement[6]


class Parts:
    """The SCOLs' parts."""

    def __init__(self, scols: set):
        """Read the parts of the SCOLs in `scols`."""
        self.parts = read_parts(scols) if scols else {}

    def switch(self, ref: dict) -> bool:
        """Whether split reference `ref` leaves a SWITCH: scripts can name it.
        See: docs/fork/fo4_pipeline.md#split-switches
        """
        return (int(ref['NAME'], 16) in self.parts and bool(ref.get('EditorID'))
                and bool(int(ref['RecordFlags']) & PERSISTENT))

    def fids(self) -> set:
        """Every part's FNV FormID."""
        return {part for placed in self.parts.values() for part, _ in placed}
