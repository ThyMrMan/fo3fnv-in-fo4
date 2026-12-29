"""The region imposters read from the source plugin.

See: docs/fork/fo4_pipeline.md#imposters
"""

import struct
from types import SimpleNamespace

from fo4_import.base import imposters as I
from record_convert.base.writer import pack_subrecord


def region(fid: int, *entries: tuple) -> tuple:
    """A walked REGN `fid` of data `entries` (type, references)."""
    body = b''.join(pack_subrecord('RDAT', struct.pack('<II', kind, 0)) +
                    pack_subrecord('RDID', struct.pack(f'<{len(refs)}I', *refs)) for kind, refs in entries)
    return SimpleNamespace(form_id=fid, body=body), ()


def test_a_reference_has_every_region_whose_imposter_list_names_it(monkeypatch):
    """Two regions list reference 1, one lists 2; an RDID under another entry type is no imposter list. `skip` goes to the walk."""
    monkeypatch.setattr(I, 'source_walk', lambda sig, skip: [region(0xA, (3, (9,)), (I.IMPOSTER, (1, 2))),
                                                       region(0xB, (I.IMPOSTER, (1,)))][skip:])
    I.imposters.cache_clear()
    try:
        assert I.imposters() == {1: frozenset({0xA, 0xB}), 2: frozenset({0xA})}
        assert I.imposters(1) == {1: frozenset({0xB})}
    finally:
        I.imposters.cache_clear()
