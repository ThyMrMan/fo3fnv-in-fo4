"""Items' pick-up and drop sounds (YNAM, ZNAM): the source's own, else the source engine's defaults."""
import struct
from types import SimpleNamespace

from fo4_import.spike import item_sounds as S
from fo4_import.spike.records import pack_fo4_record
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

SOUNDS = SimpleNamespace(descriptor=lambda fnv: fnv + 0x1000,
                         named=lambda name: {'UIItemGunsBigUp': 0x11, 'UIItemGunsBigDown': 0x12,
                                             'UIItemGenericUp': 0x21, 'UIItemGenericDown': 0x22}.get(name, 0))


def _source(fid: int, sig: bytes, *subs: tuple) -> SimpleNamespace:
    """A source item of `subs` (tag, u32)."""
    return SimpleNamespace(form_id=fid, sig=sig, body=b''.join(pack_subrecord(t, struct.pack('<I', v)) for t, v in subs))


def test_an_items_own_sound_goes_before_the_default_for_its_kind():
    """A key's own two; a minigun's default by its type; a laser pistol's (ETYP 1) and a mug's the generic ones."""
    found = [S.chosen(SOUNDS, rec) for rec in (
        _source(1, b'KEYM', ('YNAM', 1), ('ZNAM', 2)), _source(2, b'WEAP', ('ETYP', 0)), _source(3, b'WEAP', ('ETYP', 1)),
        _source(4, b'MISC'), _source(5, b'ARMO', ('YNAM', 3), ('ETYP', 0)))]
    assert [[sound for _, sound in pair] for pair in found] == [
        [0x1001, 0x1002], [0x11, 0x12], [0x21, 0x22], [0x21, 0x22], [0x1003, 0x22]]


def test_each_record_gets_them_where_fallout_4_keeps_them(monkeypatch):
    """A shirt's stand before its equip type, a gun's after it in place of the template's; another record is left."""
    records = {'ARMO': [pack_fo4_record('ARMO', 0x801, 0, pack_subrecord('FULL', b'A') + pack_subrecord('ETYP', bytes(4))
                                        + pack_subrecord('DATA', bytes(4)))],
               'WEAP': [pack_fo4_record('WEAP', fid, 0, pack_subrecord('ETYP', bytes(4)) + pack_subrecord('YNAM', bytes(4))
                                        + pack_subrecord('KSIZ', bytes(4))) for fid in (0x802, 0x803)]}

    def patch(sig, edit):
        """LedgerWriter.patch_records."""
        before = records.get(sig, [])
        records[sig] = [edit(r) for r in before]
        return sum(a != b for a, b in zip(before, records[sig]))
    monkeypatch.setattr(S, 'source_walk', lambda *_: [(_source(1, b'ARMO', ('YNAM', 5)), 0), (_source(2, b'WEAP'), 0)])
    builder = SimpleNamespace(items=SimpleNamespace(made={1: 0x801, 2: 0x802}), sounds=SOUNDS,
                              writer=SimpleNamespace(patch_records=patch))
    assert S.write(builder) == 2
    shirt, gun, other = (subrecords(r[24:]) for r in (*records['ARMO'], *records['WEAP']))
    assert [t for t, _ in shirt] == [b'FULL', b'YNAM', b'ZNAM', b'ETYP', b'DATA'] and [t for t, _ in other][1] == b'YNAM'
    assert gun == [(b'ETYP', bytes(4)), (b'YNAM', struct.pack('<I', 0x21)), (b'ZNAM', struct.pack('<I', 0x22)),
                   (b'KSIZ', bytes(4))] and other[1][1] == bytes(4)
