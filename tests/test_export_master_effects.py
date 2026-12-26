"""FO3/FNV export: a DLC's effects name its master's MGEF by EditorID, read from the master beside it or, for
a mod in its own folder, from where that master is.

See: docs/commentary/fo3fnv_export_records.md#master-effects
"""

import mmap
import struct

from fo3fnv_export import export_falloutnv as EF
from fo3fnv_export.record_types.falloutnv import MGEF_EDITOR_IDS


def _sub(sig: bytes, data: bytes) -> bytes:
    """One subrecord."""
    return sig + struct.pack('<H', len(data)) + data


def _record(sig: bytes, fid: int, body: bytes) -> bytes:
    """A 24-byte-header record."""
    return sig + struct.pack('<III', len(body), 0, fid) + bytes(8) + body


def _plugin(masters: tuple, mgefs: list) -> bytes:
    """A plugin: its header naming `masters`, then a MGEF group of (FormID, EditorID)."""
    header = _record(b'TES4', 0, b''.join(_sub(b'MAST', m.encode() + b'\0') + _sub(b'DATA', bytes(8)) for m in masters))
    records = b''.join(_record(b'MGEF', fid, _sub(b'EDID', edid.encode() + b'\0')) for fid, edid in mgefs)
    return header + b'GRUP' + struct.pack('<I', 24 + len(records)) + b'MGEF' + bytes(12) + records


def _indexed(plugin) -> dict:
    """The effect names prepare_source finds for `plugin`."""
    EF._INDEXED_SOURCE[0] = None
    with open(plugin, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        EF.prepare_source(mm, len(mm), 24, str(plugin))
    EF._INDEXED_SOURCE[0] = None
    return dict(MGEF_EDITOR_IDS)


def test_a_mod_in_its_own_folder_reads_each_master_where_it_is(tmp_path):
    """Two masters in two other folders, the second's own effect under its index in the mod's list; a master
    nobody has leaves its effects out."""
    for folder in ('game', 'dlc', 'mod'):
        (tmp_path / folder).mkdir()
    game, dlc, mod = tmp_path / 'game/FalloutNV.esm', tmp_path / 'dlc/DeadMoney.esm', tmp_path / 'mod/YUP.esm'
    game.write_bytes(_plugin((), [(0x00000A10, 'RestoreHealth')]))
    dlc.write_bytes(_plugin(('FalloutNV.esm',), [(0x01000C30, 'CloudDamage')]))
    mod.write_bytes(_plugin(('FalloutNV.esm', 'DeadMoney.esm'), [(0x02000B20, 'ModEffect')]))
    try:
        EF.use_masters({'falloutnv.esm': str(game), 'DeadMoney.esm': str(dlc)})
        assert _indexed(mod) == {0x00000A10: 'RestoreHealth', 0x01000C30: 'CloudDamage', 0x02000B20: 'ModEffect'}
        EF.use_masters({'FalloutNV.esm': str(game)})
        assert _indexed(mod) == {0x00000A10: 'RestoreHealth', 0x02000B20: 'ModEffect'}
    finally:
        EF.use_masters({})


def test_a_dlcs_effect_reads_its_masters_mgef_and_its_own_win(tmp_path):
    """FalloutNV.esm's own MGEF (index 00) reads under the DLC's 00; the DLC's own (01) too; a master's record
    from its own master is skipped."""
    (tmp_path / 'FalloutNV.esm').write_bytes(_plugin((), [(0x00000A10, 'RestoreHealth')]))
    dlc = tmp_path / 'ClassicPack.esm'
    dlc.write_bytes(_plugin(('FalloutNV.esm',), [(0x01000B20, 'PackEffect')]))
    assert _indexed(dlc) == {0x00000A10: 'RestoreHealth', 0x01000B20: 'PackEffect'}
