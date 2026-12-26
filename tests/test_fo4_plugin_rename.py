"""The name and master mark a build takes: a renamed plugin's old folders moved and its old file dropped
(spike.plugin_rename), and the source's mark kept (plugin_masters.loads_as_master)."""

import collections
from types import SimpleNamespace

import pytest

from core.plugin_masters import loads_as_master
from fo4_import.app import light_plugins
from fo4_import.base.source_ids import is_light, is_master
from fo4_import.base.writer import FO4PluginWriter, pack_fo4_record
from fo4_import.spike import cell as CB
from fo4_import.spike import plugin_rename as PR


def _export(folder, *lines):
    """An export folder whose _HEADER.txt holds `lines`."""
    folder.mkdir(parents=True)
    (folder / '_HEADER.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return folder


@pytest.mark.parametrize('plugin, flags, expected', [
    ('Goodies.esp', 'Flags=1', True), ('Goodies.esp', 'Flags=0x00000081', True), ('Mod.esp', 'Flags=0', False),
    ('Mod.esp', 'CNAM.Author=me', False), ('DeadMoney.esm', 'Flags=1', True), ('Unmarked.esm', 'Flags=0', True)])
def test_a_build_keeps_its_sources_master_mark(tmp_path, plugin, flags, expected):
    """A marked .esp is written as a master, an unmarked one is not, an .esm always is; only the mark differs, so
    no FormID moves."""
    export, data = _export(tmp_path / 'export' / 'Mod', flags), tmp_path / 'data'
    assert loads_as_master(plugin, export) is expected
    writer = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=not expected)
    builder = SimpleNamespace(writer=writer, export_dir=export, counts=collections.Counter())
    writer.add_record('KYWD', pack_fo4_record('KYWD', 0x01000800, 0, b''))
    data.mkdir()
    writer.write(str(data / 'before'))
    CB._renamed(builder, data, plugin)
    writer.write(str(data / plugin))
    before, after = (data / 'before').read_bytes(), (data / plugin).read_bytes()
    assert is_master(data / plugin) is expected and not is_light(data / plugin)
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [8] and len(before) == len(after)


def test_light_warnings_go_by_the_mark(tmp_path):
    """A marked .esp master is not called a plain one; new cells in a marked .esp are warned of as in an .esm."""
    root = tmp_path / 'export'
    _export(root / 'Marked.esp', 'Flags=1')
    _export(root / 'Plain.esp', 'Flags=0')
    export = _export(root / 'Mod.esp', 'Master[0]=Marked.esp', 'Master[1]=Plain.esp', 'Flags=1')
    (export / 'CELL.txt').write_text('---RECORD_BEGIN---\nFormID=02000800\n---RECORD_END---\n', encoding='utf-8')
    lines = light_plugins.warnings(export, tmp_path / 'Mod.esp')
    assert any('(Plain.esp)' in line for line in lines) and any('1 new cells in a master' in line for line in lines)


def test_a_renamed_plugins_voice_folder_moves_once_and_the_old_file_goes(tmp_path):
    """Sound/Voice/FalloutNV.esp becomes FalloutNV.esm, files kept; an existing new folder is left alone."""
    voice = tmp_path / 'Sound' / 'Voice'
    (voice / 'FalloutNV.esp' / 'MaleAdult').mkdir(parents=True)
    (voice / 'FalloutNV.esp' / 'MaleAdult' / 'a.fuz').write_bytes(b'x')
    (tmp_path / 'FalloutNV.esp').write_bytes(b'old')
    (tmp_path / 'FalloutNV.esp.files.txt').write_text('x')
    (tmp_path / 'FalloutNV.formids.tsv').write_text('x')
    assert PR.move_renamed('FalloutNV.esm', [voice, tmp_path / 'missing']) == 1
    assert (voice / 'FalloutNV.esm' / 'MaleAdult' / 'a.fuz').read_bytes() == b'x'
    (voice / 'FalloutNV.esp').mkdir()
    assert PR.move_renamed('FalloutNV.esm', [voice]) == 0
    assert PR.drop_old_plugins(tmp_path, 'FalloutNV.esm') == 2 and not (tmp_path / 'FalloutNV.esp').exists()
    assert (tmp_path / 'FalloutNV.formids.tsv').exists()


def test_a_facegen_nif_points_at_the_renamed_plugins_textures(tmp_path):
    """The texture path's FalloutNV.esp folder becomes FalloutNV.esm in place, same length; other bytes kept."""
    nif = tmp_path / '001A8DD5.NIF'
    old = b'x\x30\x00' + rb'Data\Textures\Actors\Character\FaceCustomization\FalloutNV.esp\001A8DD5_d.dds' + b'y'
    nif.write_bytes(old)
    assert PR.retarget_faces(tmp_path, 'FalloutNV.esm') == 1
    assert nif.read_bytes() == old.replace(b'FalloutNV.esp', b'FalloutNV.esm')
    assert PR.retarget_faces(tmp_path, 'FalloutNV.esm') == 0
