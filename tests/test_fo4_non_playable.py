"""FO3/FNV item flags on Fallout 4: Non-Playable (hidden from loot and barter) and Quest Item.

See: docs/fork/fo4_pipeline.md#non-playable-items, docs/fork/fo4_pipeline.md#quest-items
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import consumables as CS
from fo4_import.spike import equipment as EQ
from fo4_import.spike import records as R
from fo4_import.spike.items import Items
from fo4_import.spike.readables import Readables
from record_convert.base.writer import pack_subrecord


def _source(sig: bytes, tag: str, data: bytes, flags: int = 0) -> SimpleNamespace:
    """A source record of type `sig` holding subrecord `tag` = `data`."""
    return SimpleNamespace(sig=sig, body=pack_subrecord(tag, data), flags=flags)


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


def test_quest_weapons_and_armor_keep_the_flag():
    """A quest item's WEAP and ARMO copies take 0x400, beside Non-Playable's 0x4; its addon (ARMA) does not."""
    fields = EQ.record_flags(_source(b'ARMO', 'BMDT', bytes.fromhex('0800000040000000'), 0x400))
    assert fields == {'non_playable': True, 'quest_item': 0x400}
    assert EQ.playability('ARMO', [], fields)[0] == 0x404
    assert EQ.playability('ARMA', [], fields)[0] == 0
    assert EQ.playability('WEAP', [], {'quest_item': 0x400})[0] == 0x400
    assert EQ.record_flags(_source(b'WEAP', 'EDID', b'x', 0x800)) == {}


def _written(cls, write) -> list:
    """The record flags of what `write(writer object of class `cls`)` adds."""
    added = []
    made = cls.__new__(cls)
    made.builder = SimpleNamespace(counts=Counter(), fnv_id=lambda fid: int(fid, 16),
                                   writer=SimpleNamespace(add_record=lambda sig, rec: added.append(rec),
                                                          derive_formid=lambda site, key: key))
    made.writing = lambda fnv, fid: None
    write(made)
    return [struct.unpack_from('<I', rec, 8)[0] for rec in added]


def test_quest_misc_keys_books_and_chems_keep_the_flag():
    """MISC, KEYM, BOOK and ALCH copy 0x400 and no other source flag; a container with that bit does not."""
    quest, plain = {'FormID': '0000A1', 'RecordFlags': str(0x400 | 0x800)}, {'FormID': '0000A2'}
    for sig, want in (('MISC', 0x400), ('KEYM', 0x400), ('CONT', 0)):
        assert _written(Items, lambda w, s=sig: [w._write(s, lambda fid: R.pack_fo4_record(s, fid, 0, b''), rec)
                                                 for rec in (quest, plain)]) == [want, 0]
    assert _written(Readables, lambda w: w._write(quest, lambda fid: R.pack_fo4_record('BOOK', fid, 0, b''))) == [0x400]
    assert _written(CS.Consumables, lambda w: w._write('ALCH', 0xA1, b'', R.quest_item(quest))) == [0x400]
