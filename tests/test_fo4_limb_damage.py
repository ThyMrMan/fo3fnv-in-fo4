"""A weapon's own limb damage multiplier: its keyword, and the combat rules perk's entry for it."""
import struct
from types import SimpleNamespace

from fo4_import.spike import limb_damage as L
from fo4_import.spike import type_tests as T
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


def _dnam(mult: float) -> bytes:
    """A DNAM of no animation type or skill and limb damage `mult`."""
    dnam = bytearray(struct.pack('<I', 99) + bytes(136))
    struct.pack_into('<i', dnam, T.DNAM_SKILL, -1)
    struct.pack_into('<f', dnam, 116, mult)
    return bytes(dnam)


def test_a_weapon_names_its_limb_damage():
    """A machete's 2 and the camera's 0.1 are named; 1 and a short DNAM are not."""
    names = [T.weapon_names({b'DNAM': _dnam(mult)}) for mult in (2.0, 0.1, 1.0)]
    assert names == [('FNV_LimbDamage_2',), ('FNV_LimbDamage_0.1',), ()] and T.limb_mult(bytes(110)) == 1.0


def test_each_multiplier_is_one_entry_on_the_weapons_tab(monkeypatch):
    """Weapons of 2, 1.7, 2 and 1 give two Multiply Value entries of 115, testing the keyword on tab 2.
    See: docs/fork/fo4_pipeline.md#limb-damage
    """
    weapons = [SimpleNamespace(body=pack_subrecord('DNAM', _dnam(mult))) for mult in (2.0, 1.7, 2.0, 1.0)]
    monkeypatch.setattr(L, 'source_walk', lambda *_: [(rec, None) for rec in weapons])
    forms = {'FNV_LimbDamage_1.7': 0x801, 'FNV_LimbDamage_2': 0x802}
    entries = L.LimbDamage(SimpleNamespace(type_keywords=SimpleNamespace(keyword=forms.__getitem__))).entries()
    assert [data for data, _, _ in entries] == [bytes([115, 3, 3])] * 2 and [list(t) for _, t, _ in entries] == [[2], [2]]
    tested = [struct.unpack_from('<I', subrecords(tabs[2])[0][1], 12)[0] for _, tabs, _ in entries]
    values = [round(struct.unpack('<f', dict(params)[b'EPFD'])[0], 4) for _, _, params in entries]
    assert tested == [0x801, 0x802] and values == [1.7, 2.0]
