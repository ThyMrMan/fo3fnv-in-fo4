"""NPC death items, NPCs Use Ammo and cell rule flags (D32, D50)."""

import struct
from types import SimpleNamespace

from fo4_import.spike import npcs as N
from fo4_import.spike import records as R
from fo4_import.spike.equipment import NPCS_USE_AMMO, npc_ammo
from fo4_import.spike.gun_choice import DNAM_FLAGS
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

BODY = (pack_subrecord('ACBS', bytes(4)) + pack_subrecord('INAM', struct.pack('<I', 0x99))
        + pack_subrecord('VTCK', bytes(4)) + pack_subrecord('RNAM', bytes(4)))
ITEMS = SimpleNamespace(item=lambda fnv: {0x10: 0xA10}.get(fnv))


def _tags(subs: bytes) -> list:
    """(tag, payload) pairs of `subs`."""
    return list(subrecords(subs))


def test_an_npc_gets_fnvs_death_item_before_its_voice():
    """FNV's converted death item replaces the body's, after ACBS and before VTCK; one with no INAM gets it too."""
    edit = N.with_death_item(ITEMS, {'INAM.DeathItem': '00000010'})
    assert _tags(edit(BODY))[1] == (b'INAM', struct.pack('<I', 0xA10))
    bare = pack_subrecord('ACBS', bytes(4)) + pack_subrecord('RNAM', bytes(4))
    assert [t for t, _ in _tags(edit(bare))] == [b'ACBS', b'INAM', b'RNAM']


def test_no_death_item_or_one_that_does_not_convert_drops_the_bodys():
    """Without FNV's death item, the copied body's own INAM goes."""
    for rec in ({}, {'INAM.DeathItem': '00000020'}):
        assert b'INAM' not in dict(_tags(N.with_death_item(ITEMS, rec)(BODY)))


def test_npcs_use_ammo_follows_fnvs_flags2():
    """The bit is set from FNV's Flags2 and cleared when FNV's is clear; other flags stay."""
    dnam = bytearray(DNAM_FLAGS + 8)
    struct.pack_into('<I', dnam, DNAM_FLAGS, 0x8000)
    npc_ammo(dnam, {'DNAM.Flags2': str(NPCS_USE_AMMO | 0x1)})
    assert struct.unpack_from('<I', dnam, DNAM_FLAGS)[0] == 0x8000 | NPCS_USE_AMMO
    npc_ammo(dnam, {})
    assert struct.unpack_from('<I', dnam, DNAM_FLAGS)[0] == 0x8000


def test_an_interior_keeps_off_limits_and_cant_wait_only():
    """Record flags 0x20000 and 0x80000 pass through; Persistent (0x400) does not."""
    cell = R.pack_cell(1, 'E', 'N', 1, b'', 0, 5, header=0x20000 | 0x80000 | 0x400)
    assert struct.unpack_from('<I', cell, 8)[0] == R.CELL_RULE_FLAGS


def test_leveled_actor_emits_xlcm_and_xezn_for_placed_refs():
    """Placed REFR markers with XLCM or XEZN emit both subrecords through leveled_actor."""
    builder = SimpleNamespace(zones={0x55: 0x02000055}, counts={'leveled markers': 0})
    subs = dict(subrecords(b''.join(N.leveled_actor(builder, {'XLCM.LevelModifier': '2',
                                                              'XEZN.EncounterZone': '00000055'}))))
    assert struct.unpack('<i', subs[b'XLCM'])[0] == 2
    assert struct.unpack('<I', subs[b'XEZN'])[0] == 0x02000055
