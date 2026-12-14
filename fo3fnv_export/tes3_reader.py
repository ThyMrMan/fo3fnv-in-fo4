"""
TES3 (Morrowind) binary file reader.

TES3 shares no container structure with TES4: records are a flat sequence with
no GRUP tree, carry no FormID and no version field, and identify each other by
case-insensitive string. Subrecord sizes are u32, not u16.

    record header:    16 bytes (type[4] + dataSize[4] + unused[4] + flags[4])
    subrecord header:  8 bytes (type[4] + dataSize[4])

Deletion is signalled by a DELE subrecord, not by a header flag.

See: docs/commentary/fo3fnv_export_morrowind.md#the-tes3-container
"""

import struct
from dataclasses import dataclass, field

from .plugin_reader import Subrecord

RECORD_HEADER_SIZE = 16
SUBRECORD_HEADER_SIZE = 8

#: File magic of the TES3 header record, which is also the whole-file magic.
TES3_MAGIC = b"TES3"


@dataclass
class Tes3Record:
    """A parsed TES3 record. `record_id` is the NAME subrecord, the identity."""
    type: str
    flags: int
    subrecords: list = field(default_factory=list)
    record_id: str = ""
    offset: int = -1
    deleted: bool = False


def parse_subrecords(data: bytes) -> list:
    """Every subrecord in one record's data block."""
    subs = []
    pos = 0
    length = len(data)
    while pos + SUBRECORD_HEADER_SIZE <= length:
        sig = data[pos:pos + 4].decode("ascii", errors="replace")
        size = struct.unpack_from("<I", data, pos + 4)[0]
        pos += SUBRECORD_HEADER_SIZE
        if pos + size > length:
            break
        subs.append(Subrecord(type=sig, data=data[pos:pos + size]))
        pos += size
    return subs


def get_string(sub: Subrecord) -> str:
    """A TES3 string subrecord as text, decoded cp1252.

    See: docs/commentary/fo3fnv_export_morrowind.md#the-tes3-container
    """
    if sub is None:
        return ""
    return sub.data.split(b"\x00", 1)[0].decode("cp1252", errors="replace")


def get_all_subrecords(rec: Tes3Record, sig: str) -> list:
    """Every subrecord with this signature, in file order."""
    return [sub for sub in rec.subrecords if sub.type == sig]


def read_masters(filepath: str) -> list:
    """The master filenames this plugin declares, in load order."""
    header, _ = _read_header_only(filepath)
    if header is None:
        return []
    return [get_string(s) for s in get_all_subrecords(header, "MAST")]


def _read_header_only(filepath: str) -> tuple:
    """(header record, its data size) without walking the whole file."""
    with open(filepath, "rb") as fh:
        head = fh.read(RECORD_HEADER_SIZE)
        if len(head) < RECORD_HEADER_SIZE or head[:4] != TES3_MAGIC:
            return None, 0
        data_size = struct.unpack_from("<I", head, 4)[0]
        flags = struct.unpack_from("<I", head, 12)[0]
        rec = Tes3Record(type="TES3", flags=flags, offset=0)
        rec.subrecords = parse_subrecords(fh.read(data_size))
    return rec, data_size
