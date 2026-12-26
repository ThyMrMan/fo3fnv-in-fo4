"""Armor in FNV's high biped slots (Mouth Object, Body AddOn 1-3) or in none is still made.
See: docs/fork/fo4_replacements.md#slotless-armor
"""
import struct
from types import SimpleNamespace

import pytest

from fo3fnv_export.record_types.equipment import export_ARMO
from fo4_import.nif import headgear
from fo4_import.spike.equipment import default_entry
from fo4_import.spike.item_meshes import SEXES, ItemMeshes, accessory_slots, biped_flags
from fo4_import.spike.replacements import load


def _exported(flags: int, general: int) -> dict:
    """The export's fields of an ARMO with biped `flags` and `general` flags."""
    body = struct.pack('<IB3x', flags, general)
    rec = SimpleNamespace(subrecords=[SimpleNamespace(type='BMDT', data=body)])
    return dict(line.split('=', 1) for line in export_ARMO(rec))


def test_all_biped_bits_are_exported():
    """Body AddOn 1 (bit 17), and Non-Playable in the byte after."""
    out = _exported(0x20004, 0x40)
    assert (out['BMDT.BipedFlags'], out['BMDT.GeneralFlags']) == (str(0x20004), '64')


@pytest.mark.parametrize('flags, slots', [(0, (55,)), (0x20000, (56,)), (0x40000, (57,)), (0x80000, (58,))])
def test_slotless_and_addon_armor_has_a_rule_and_a_slot(flags, slots):
    """Each finds an armor rule and an accessory slot."""
    rec = {'Signature': 'ARMO', 'EditorID': 'X', 'BMDT.BipedFlags': str(flags)}
    assert default_entry(rec, load().rules) is not None
    assert accessory_slots(biped_flags(rec)) == slots


def test_mouth_and_addon_bits_keep_headgear_on_the_head():
    """The surgical masks keep their slots; YUP's Legion helm adds Body AddOn 1's."""
    assert headgear.slots(0x15000) == headgear.slots(0x5000) == (48, 49, 59)
    assert headgear.slots(0x24E00) == (46, 47, 48, 49, 56)
    assert headgear.slots(0x20000) is None


@pytest.mark.parametrize('head_only', [True, False])
def test_an_addon_on_the_head_alone_is_headgear(head_only, tmp_path, monkeypatch):
    """A Body AddOn mask is fitted to the head, a jacket to the body."""
    meshes, both = ItemMeshes(tmp_path), dict.fromkeys(SEXES, 'x.nif')
    monkeypatch.setattr(headgear, 'head_only', lambda path: head_only)
    monkeypatch.setattr(meshes, 'path', lambda model: tmp_path / model)
    monkeypatch.setattr(meshes, 'on_head', lambda model, sex: (True, None))
    monkeypatch.setattr(meshes, 'rigid', lambda model: False)
    rec = {'Male.BipedModel.MODL': 'x.nif', 'BMDT.BipedFlags': str(0x20000)}
    assert meshes.headgear(rec) == (((56,), False, both) if head_only else None)
    assert meshes.outfit(rec) == ((56,), both)


def test_a_slotless_piece_is_never_drawn(tmp_path, monkeypatch):
    """FNV draws a piece by its slots: with none it has no worn model."""
    meshes = ItemMeshes(tmp_path)
    monkeypatch.setattr(meshes, 'rigid', lambda model: False)
    rec = {'Male.BipedModel.MODL': 'x.nif', 'BMDT.BipedFlags': '0'}
    assert meshes.headgear(rec) is None and meshes.outfit(rec) is None
