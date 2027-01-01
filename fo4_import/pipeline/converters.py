"""The pipeline's per-type converters for placed bases: which cell-builder method makes an FNV base of each type.

`PLACED` is the table CellBuilder.base() dispatches on, and the census reads
the same table, so its column of what converts cannot drift from the code.
A type in `STATIC_STAND_INS` is placed as a static of its mesh until it has
a converter of its own; its route (record_routes) names where it belongs.

See: docs/fork/fo4_pipeline.md#converters
"""

import functools
from collections.abc import Iterator

from fo4_import.pipeline.export_index import export_records

#: FNV base type -> the CellBuilder method making a placed base of it, in the order bases are read.
PLACED = {
    'STAT': 'record', 'MSTT': 'record', 'SCOL': 'record', 'ALCH': 'pickup', 'WEAP': 'pickup', 'ARMO': 'pickup',
    'BOOK': 'readable', 'KEYM': 'pickup', 'NOTE': 'readable', 'AMMO': 'pickup', 'TERM': 'readable', 'IDLM': 'idle',
    'LIGH': 'record', 'DOOR': 'record', 'FURN': 'record', 'ACTI': 'record', 'TREE': 'tree', 'SOUN': 'sound',
    'MISC': 'item', 'CONT': 'item', 'PWAT': 'water', 'PROJ': 'mine', 'TXST': 'decal', 'TACT': 'transmitter',
    'IMOD': 'pickup', 'CCRD': 'item', 'CMNY': 'item', 'CHIP': 'item', 'ASPC': 'ambience',
}
#: Placed types written as a static of their mesh until they get a converter of their own.
STATIC_STAND_INS = frozenset()


def placed_types(*methods: str) -> tuple:
    """Placed types `methods` make (all when none named), in PLACED's order."""
    return tuple(sig for sig, method in PLACED.items() if not methods or method in methods)


def base_records(export_dir) -> Iterator:
    """(FNV FormID, type, record) of each base of a non-item placed type."""
    for sig in (s for s in placed_types() if PLACED[s] != 'item'):
        for rec in export_records(export_dir, sig):
            yield int(rec['FormID'], 16), sig, rec


@functools.cache
def base_index(export_dir) -> dict:
    """{FNV FormID: (type, record)} of base_records."""
    return {fid: (sig, rec) for fid, sig, rec in base_records(export_dir)}
