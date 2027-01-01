"""An item lying in the world keeps its own FO3/FNV condition.

See: docs/fork/fo4_pipeline.md#placed-condition
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import placement as PL
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: FNV references: a worn revolver counted twice, a whole one.
WORN, WHOLE = 0x106643, 0x106644


@pytest.fixture
def placed(monkeypatch):
    """placement's scan over WORN and WHOLE."""
    name = pack_subrecord('NAME', struct.pack('<I', 0x8F216))
    bodies = {WORN: name + pack_subrecord('XHLP', struct.pack('<f', 0.4)) + pack_subrecord('XCNT', struct.pack('<i', 2)),
              WHOLE: name}
    recs = [(SimpleNamespace(form_id=fid, flags=0, body=body), None) for fid, body in bodies.items()]
    monkeypatch.setattr(PL, 'source_walk', lambda *sigs: recs if b'REFR' in sigs else [])
    caches = (PL._scan, PL._activators, PL._spaces)
    for cache in caches:
        cache.cache_clear()
    yield
    for cache in caches:
        cache.cache_clear()


def test_a_worn_items_condition_is_written_as_fallout_4s_health(placed):
    """XHLP's float goes out as XHLT, after the count."""
    assert list(subrecords(PL.placement(WORN, {}))) == [(b'XCNT', struct.pack('<i', 2)), (b'XHLT', struct.pack('<f', 0.4))]


def test_an_item_without_one_stays_whole(placed):
    """No field, no health: the game takes the item as whole."""
    assert PL.placement(WHOLE, {}) == b''
