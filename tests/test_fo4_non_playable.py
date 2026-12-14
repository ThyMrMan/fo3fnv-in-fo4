"""FO3/FNV Non-Playable items stay Non-Playable on Fallout 4 (hidden from loot and barter).

See: docs/fork/fo4_pipeline.md#non-playable-items
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import consumables as CS
from fo4_import.spike import equipment as EQ
from record_convert.base.writer import pack_subrecord


def _source(sig: bytes, tag: str, data: bytes) -> SimpleNamespace:
    """A source record of type `sig` holding subrecord `tag` = `data`."""
    return SimpleNamespace(sig=sig, body=pack_subrecord(tag, data))


def test_fo3_pip_boy_glove_reads_as_non_playable():
    """Fallout3.esm PipBoyGlove's BMDT (General Flags 0x40) is Non-Playable."""
    assert EQ.non_playable(_source(b'ARMO', 'BMDT', bytes.fromhex('0800000040cdcdcd'))) == {'non_playable': True}
    assert EQ.non_playable(_source(b'ARMO', 'BMDT', bytes.fromhex('0400000000000000'))) == {}


def test_a_weapon_reads_its_dnam_flags1():
    """A WEAP's Non-Playable is DNAM Flags 1 (offset 12) bit 0x80."""
    dnam = bytearray(120)
    assert EQ.non_playable(_source(b'WEAP', 'DNAM', bytes(dnam))) == {}
    dnam[12] = 0x80
    assert EQ.non_playable(_source(b'WEAP', 'DNAM', bytes(dnam))) == {'non_playable': True}


def test_playability_flags_armor_and_weapon_copies_only():
    """A Non-Playable item's ARMO and WEAP copies take record flag 0x4 (a weapon its DNAM flag too); its addon
    (ARMA) and a playable item's copies stay 0."""
    dnam = bytes(EQ.DNAM_FLAGS + 8)
    hidden, shown = {'non_playable': True}, {}
    assert EQ.playability('ARMO', [(b'EDID', b'x')], hidden) == (EQ.NON_PLAYABLE_RECORD, [(b'EDID', b'x')])
    assert EQ.playability('ARMA', [(b'EDID', b'x')], hidden)[0] == 0
    assert EQ.playability('ARMO', [(b'EDID', b'x')], shown)[0] == 0
    flags, subs = EQ.playability('WEAP', [(b'DNAM', dnam)], hidden)
    assert flags == EQ.NON_PLAYABLE_RECORD
    assert struct.unpack_from('<I', subs[0][1], EQ.DNAM_FLAGS)[0] == EQ.FO4_NOT_PLAYABLE


def test_non_playable_ammo_is_written_non_playable():
    """write_ammo flags Non-Playable ammo in its record header and DNAM; playable ammo keeps neither."""
    added = []
    cons = CS.Consumables.__new__(CS.Consumables)
    cons.builder = SimpleNamespace(counts=Counter(), projectiles=SimpleNamespace(ammo=lambda fnv: None),
                                   writer=SimpleNamespace(derive_formid=lambda site, key: 0x03000000 | key,
                                                          add_record=lambda sig, rec: added.append(rec)))
    cons.vanilla = {CS.AMMO_TEMPLATE: (0x1F278, {b'DNAM': struct.pack('<I', 0x481F) + bytes(12)})}
    cons.projectiles, cons.fired_by = {}, {}
    cons.pending = {0xA1: (b'', b'', True), 0xA2: (b'', b'', False)}
    cons.write_ammo()
    assert [struct.unpack_from('<I', rec, 8)[0] for rec in added] == [CS.NON_PLAYABLE_RECORD, 0]
    assert [rec[24 + 6 + CS.PROJECTILE_SIZE] for rec in added] == [CS.FO4_AMMO_NOT_PLAYABLE, 0]
