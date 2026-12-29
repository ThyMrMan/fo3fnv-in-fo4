"""FNV's region imposters: the references each region's list shows only while the player stands in it.

Read from the source plugin and its masters (install.source_walk), as the export drops the list.
See: docs/fork/fo4_pipeline.md#imposters
"""

import collections
import functools
import struct

from fo4_import.base.install import source_walk
from record_convert.base.plugin_reader import subrecords

#: FNV region data type of an imposter list (RDID: references).
IMPOSTER = 8


@functools.cache
def imposters(skip: int = 0) -> dict:
    """{FNV reference: frozenset of the FNV regions showing it as an imposter} (RDAT type IMPOSTER's RDID list);
    `skip` 1: as the newest master has it."""
    out = collections.defaultdict(set)
    for rec, _ in source_walk(b'REGN', skip=skip):
        kind = None
        for tag, data in subrecords(rec.body):
            kind = struct.unpack_from('<I', data)[0] if tag == b'RDAT' else kind
            for (ref,) in struct.iter_unpack('<I', data) if tag == b'RDID' and kind == IMPOSTER else ():
                out[ref].add(rec.form_id)
    return {ref: frozenset(regions) for ref, regions in out.items()}
