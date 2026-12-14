#!/usr/bin/env python3
"""Reading a plugin with 24-byte record headers (Skyrim, Fallout 4) into records and their subrecords."""

import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from record_convert.base.plugin_reader import REC_HDR, subrecords, walk

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: File-level flag in the TES4/file header record.
FLAG_LOCALIZED = 0x00000080

#: GRUP type 7 -- topic children, labelled with the owning DIAL's FormID.
GRP_TOPIC_CHILDREN = 7


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class Sub:
    """A single subrecord."""
    type: str
    data: bytes


@dataclass
class TES5Record:
    """A parsed TES5 record with all subrecords."""
    type:         str
    data_size:    int
    flags:        int
    form_id:      int
    form_version: int       # bytes 20-21 of the 24-byte header
    subrecords:   list = field(default_factory=list)
    # Hierarchy tracking
    parent_wrld:  int = 0
    parent_cell:  int = 0
    parent_dial:  int = 0


# ---------------------------------------------------------------------------
# Low-level parsing
# ---------------------------------------------------------------------------

def _parse_subrecords(data: bytes) -> list:
    """Parse 6-byte-header subrecords from raw record data."""
    return [Sub(type=t.decode('ascii', errors='replace'), data=d)
            for t, d in subrecords(data)]


def _shape(rec, wrld: int, cell: int, dial: int, parse: bool) -> TES5Record:
    """One shared-reader Record restated as this tool's TES5Record."""
    out = TES5Record(type=rec.sig.decode('ascii', errors='replace'),
                     data_size=rec.size, flags=rec.flags,
                     form_id=rec.form_id, form_version=rec.form_version,
                     parent_wrld=wrld, parent_cell=cell, parent_dial=dial)
    if parse:
        out.subrecords = _parse_subrecords(rec.body)
    return out


def read_tes5_file(filepath: str, parse_types=None):
    """
    Read a TES5 ESM/ESP.

    parse_types: optional set of record signatures to fully parse; records of
    other types are returned with header fields (type/form_id/flags) only.

    Returns:
        header_rec: TES5Record (the TES4/file header)
        all_records: list[TES5Record]
        is_localized: bool

    parent_wrld/cell/dial come from the enclosing GRUP's label, which is scoped
    by the walk. A record that labels a group sits OUTSIDE it and correctly
    reports 0.
    See: docs/reference/python_tools.md#tes5-record-parent-fields
    """
    raw = Path(filepath).read_bytes()
    size = struct.unpack_from('<I', raw, 4)[0]
    header = TES5Record(type='TES4', data_size=size,
                        flags=struct.unpack_from('<I', raw, 8)[0],
                        form_id=struct.unpack_from('<I', raw, 12)[0],
                        form_version=struct.unpack_from('<H', raw, 20)[0])
    header.subrecords = _parse_subrecords(raw[REC_HDR:REC_HDR + size])
    is_localized = bool(header.flags & FLAG_LOCALIZED)

    want = None if parse_types is None else frozenset(
        s.encode('ascii') for s in parse_types)
    records = []
    for rec, stack in walk(raw, bodies=want):
        topic = stack.of_type(GRP_TOPIC_CHILDREN)
        records.append(_shape(
            rec, stack.worldspace or 0, stack.cell or 0,
            0 if topic is None else topic.label_fid,
            want is None or rec.sig in want))
    return header, records, is_localized
