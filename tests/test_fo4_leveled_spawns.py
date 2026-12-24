"""FO3/FNV leveled-spawn fields on Fallout 4: a list's chance-none global (LVLG), a placed actor's encounter zone
(XEZN) and level modifier (XLCM), read from a hand-made export fragment.

See: docs/reference/fallout_leveled_lists.md#level-modifier
"""

import struct
from types import SimpleNamespace

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import records as R
from fo4_import.spike.items import Items
from fo4_import.spike.npcs import leveled_actor
from record_convert.base.plugin_reader import subrecords

#: An export fragment as fo3fnv_export writes it: a list naming a global, an actor with zone and modifier.
FRAGMENT = {
    'LVLI': ['Signature=LVLI', 'FormID=00001000', 'EditorID=LootList', 'RecordFlags=0', 'LVLD.ChanceNone=50',
             'LVLF.Flags=1', 'LVLG.Global=00002000', 'EntryCount=1', 'Entry[0].Level=1',
             'Entry[0].FormID=00003000', 'Entry[0].Count=1'],
    'ACHR': ['Signature=ACHR', 'FormID=00004000', 'RecordFlags=0', 'NAME=00005000', 'XEZN.EncounterZone=00006000',
             'XLCM.LevelModifier=3'],
}
#: A placed actor with neither field.
PLAIN_ACTOR = ['Signature=ACHR', 'FormID=00004001', 'RecordFlags=0', 'NAME=00005000']
#: The FO4 forms the build gave the global and the zone.
GLOBAL, ZONE = 0x01002000, 0x01006000


def _export(tmp_path) -> dict:
    """{sig: records} parsed by export_records from FRAGMENT (and PLAIN_ACTOR) written as export files."""
    for sig, lines in FRAGMENT.items():
        blocks = [lines] + ([PLAIN_ACTOR] if sig == 'ACHR' else [])
        text = ''.join('\n'.join(['---RECORD_BEGIN---', *b, '---RECORD_END---']) + '\n' for b in blocks)
        (tmp_path / f'{sig}.txt').write_text(text, encoding='utf-8')
    return {sig: export_records(tmp_path, sig) for sig in FRAGMENT}


def test_the_export_reader_keeps_the_new_keys(tmp_path):
    """LVLG.Global, XEZN.EncounterZone and XLCM.LevelModifier reach the import."""
    found = _export(tmp_path)
    assert found['LVLI'][0]['LVLG.Global'] == '00002000'
    assert (found['ACHR'][0]['XEZN.EncounterZone'], found['ACHR'][0]['XLCM.LevelModifier']) == ('00006000', '3')


def test_a_leveled_list_writes_its_global_after_its_flags(tmp_path):
    """The LVLI names the converted global in LVLG, between LVLF and LLCT as Fallout4.esm's lists order it."""
    rec = _export(tmp_path)['LVLI'][0]
    items = SimpleNamespace(builder=SimpleNamespace(globals={0x2000: GLOBAL}), _parts=lambda r, e, f, s: e)
    packed = Items._pack_leveled(items, rec, 0x01001000, '', [(1, 0x01003000, 1)])
    tags = [tag for tag, _ in subrecords(packed[24:])]
    assert tags[tags.index(b'LVLF') + 1:tags.index(b'LVLF') + 3] == [b'LVLG', b'LLCT']
    assert struct.unpack('<I', dict(subrecords(packed[24:]))[b'LVLG'])[0] == GLOBAL


def test_a_list_without_a_global_writes_no_lvlg():
    """No global, no LVLG."""
    assert b'LVLG' not in dict(subrecords(R.pack_leveled('LVLN', 1, 'x', 0, 0, [(1, 2, 1)])[24:]))


def test_a_placed_actor_takes_its_zone_and_level_modifier(tmp_path):
    """XEZN names the converted zone and XLCM keeps FNV's tier; an actor with neither gets neither."""
    with_both, without = _export(tmp_path)['ACHR']
    builder = SimpleNamespace(zones={0x6000: ZONE})
    zone, level = leveled_actor(builder, with_both)
    assert struct.unpack('<I', dict(subrecords(zone))[b'XEZN'])[0] == ZONE
    assert struct.unpack('<i', dict(subrecords(level))[b'XLCM'])[0] == 3
    assert leveled_actor(builder, without) == (b'', b'')


def test_a_zone_the_build_did_not_make_is_left_out(tmp_path):
    """A zone not in the build's zones writes no XEZN."""
    zone, _ = leveled_actor(SimpleNamespace(zones={}), _export(tmp_path)['ACHR'][0])
    assert zone == b''
