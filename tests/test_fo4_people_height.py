"""fo4_import.spike.people_height: a person's own height over its race's.

See: docs/fork/fo4_pipeline.md#people-heights
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import people_height as H
from fo4_import.spike.creature_speed import heights
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: Exported races: an adult one and a child one.
RACES = [{'FormID': '00000019', 'DATA.MaleHeight': '1.0', 'DATA.FemaleHeight': '1.0'},
         {'FormID': '000042C2', 'DATA.MaleHeight': '0.8', 'DATA.FemaleHeight': '0.5'}]


def _size(traits: dict):
    """The heights the edit for `traits` writes, None without an edit."""
    edit = H.with_own_height(traits, H.race_heights(RACES))
    body = pack_subrecord('NAM6', struct.pack('<f', 1)) + pack_subrecord('NAM4', struct.pack('<f', 1))
    return tuple(round(h, 4) for h in heights(dict(subrecords(edit(body))))) if edit else None


@pytest.mark.parametrize('own, race, flags, size', [
    (1.15, '00000019', '0', (1.15, 1.15)), (1.0, '00000019', '0', None), (None, '00000019', '1', None),
    (0.8, '000042C2', '0', None), (1.0, '000042C2', '0', (1.25, 1.25)), (1.0, '000042C2', '1', (2.0, 2.0)),
    (None, '000042C2', '0', None)])
def test_a_person_is_sized_over_its_race(monkeypatch, own, race, flags, size):
    """Both heights are its own over its race's for its sex."""
    monkeypatch.setattr(H, 'own_heights', lambda: {0x10: own} if own else {})
    assert _size({'FormID': '00000010', 'RNAM.Race': race, 'ACBS.Flags': flags}) == size


def test_a_height_of_zero_is_the_race_s(monkeypatch):
    """own_heights leaves out a person at 0 or without the field."""
    people = [SimpleNamespace(form_id=i, body=body) for i, body in enumerate(
        (pack_subrecord('NAM6', struct.pack('<f', 0)), b'', pack_subrecord('NAM6', struct.pack('<f', 0.9))))]
    monkeypatch.setattr(H, 'source_walk', lambda *sigs: ((rec, ()) for rec in people))
    H.own_heights.cache_clear()
    assert {k: round(v, 3) for k, v in H.own_heights().items()} == {2: 0.9}
    H.own_heights.cache_clear()
