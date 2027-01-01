"""A face fit reads an NPC's FNV head parts from the newest plugin of the export's master chain holding it, so a
DLC build fitting a FalloutNV.esm NPC sees the same brows and beards the base game's build does.

See: docs/fork/fo4_pipeline.md#face-fit-head-parts
"""

import struct
from pathlib import Path

from fo4_import.pipeline import export_index
from fo4_import.spike import fnv_npc

BROW, BEARD, DLC_BROW, MIX, THIN = 0x100, 0x101, 0x01000900, 0x01000901, 0x200
#: No alternate textures.
NONE = bytes(4)
#: {plugin: ({NPC FormID: [PNAM]}, {HDPT FormID: (EditorID, model, [HNAM], MODS)}, {TXST: texture})} the stubbed ESMs hold.
ESMS = {
    'FalloutNV.esm': ({0x801: [BROW, BEARD]},
                      {BROW: ('EyebrowM', 'brow.nif', [], NONE), BEARD: ('Beard', 'beard.nif', [], NONE)},
                      {THIN: 'hair\\thin.dds'}),
    'DLC.esm': ({0x01000800: [DLC_BROW, BEARD], 0x802: [BEARD]}, {
        DLC_BROW: ('DlcBrow', 'dlcbrow.nif', [], NONE), MIX: ('BeardMix', '', [BEARD, DLC_BROW], NONE)}, {}),
}


def _exports(tmp_path, monkeypatch) -> tuple:
    """(base export, DLC export on it) with their ESMs stubbed."""
    base, dlc = tmp_path / 'FalloutNV.esm', tmp_path / 'DLC.esm'
    base.mkdir()
    dlc.mkdir()
    (dlc / '_HEADER.txt').write_text('Master[0]=FalloutNV.esm\n', encoding='utf-8')
    for cached in (export_index.export_masters, export_index.master_names, export_index.master_map):
        cached.cache_clear()
    monkeypatch.setattr(export_index, 'source_plugin', lambda export: Path('data') / Path(export).name)
    monkeypatch.setattr(fnv_npc, '_esm_records', lambda path, _mapping, _game: ESMS[Path(path).name])
    return base, dlc


def test_dlc_build_reads_its_masters_npc(tmp_path, monkeypatch):
    """A DLC export finds a FalloutNV.esm NPC's parts as the base export does."""
    base, dlc = _exports(tmp_path, monkeypatch)
    want = [('Beard', 'beard.nif'), ('EyebrowM', 'brow.nif')]
    assert fnv_npc.head_parts(base, 0x801) == want
    assert fnv_npc.head_parts(dlc, 0x801) == want


def test_override_and_master_parts(tmp_path, monkeypatch):
    """The DLC's override of a master NPC wins; a DLC NPC's master-owned parts resolve."""
    _, dlc = _exports(tmp_path, monkeypatch)
    assert fnv_npc.head_parts(dlc, 0x802) == [('Beard', 'beard.nif')]
    assert fnv_npc.head_parts(dlc, 0x01000800) == [('Beard', 'beard.nif'), ('DlcBrow', 'dlcbrow.nif')]


def test_a_part_of_extra_parts_gives_them(tmp_path, monkeypatch):
    """A mixed beard (no mesh), one part of it also the person's own: each once."""
    _, dlc = _exports(tmp_path, monkeypatch)
    monkeypatch.setitem(ESMS['DLC.esm'][0], 0x804, [MIX, BEARD])
    assert fnv_npc.owned_parts(dlc, 0x804) == [(BEARD, 'Beard', 'beard.nif'), (DLC_BROW, 'DlcBrow', 'dlcbrow.nif')]


def test_a_part_wears_its_alternate_texture(tmp_path, monkeypatch):
    """A DLC's stubble on the game's beard mesh in the game's texture set: read, and part of the face's key."""
    _, dlc = _exports(tmp_path, monkeypatch)
    mods = b''.join(struct.pack('<I7sIi', 7, b'Beard:0', THIN, index) for index in (0, -1))
    monkeypatch.setitem(ESMS['DLC.esm'][1], 0x01000902, ('Stubble', 'beard.nif', [], struct.pack('<I', 2) + mods))
    monkeypatch.setitem(ESMS['DLC.esm'][0], 0x805, [0x01000902, BROW])
    assert fnv_npc.part_texture(dlc, 0x01000902) == 'textures\\hair\\thin.dds' and fnv_npc.part_texture(dlc, BEARD) == ''
    assert fnv_npc.head_parts(dlc, 0x805) == [('EyebrowM', 'brow.nif'), ('Stubble', 'beard.nif', 'textures\\hair\\thin.dds')]


def test_pnam_order_changes_nothing(tmp_path, monkeypatch):
    """Two NPCs listing the same parts in another order get the same head parts."""
    base, _ = _exports(tmp_path, monkeypatch)
    monkeypatch.setitem(ESMS['FalloutNV.esm'][0], 0x803, [BEARD, BROW])
    assert fnv_npc.head_parts(base, 0x803) == fnv_npc.head_parts(base, 0x801)
