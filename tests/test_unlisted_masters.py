"""A mod that does not list the masters of its master (#488)."""

from collections import Counter
from types import SimpleNamespace

from core.plugin_masters import index_order
from fo4_import.base.source_ids import SourceIds
from fo4_import.pipeline.export_index import export_records, unlisted_masters
from fo4_import.spike.packages import Packages
from script_convert.record_names import plugins_of, record_script

FO4 = ['Fallout4.esm', 'Game.esm', 'DLC.esm', 'Patch.esm']


def _export(root, plugin: str, masters: list, records: dict):
    """An export folder of `plugin` holding `records` ({FormID: (EditorID, SCRI)})."""
    folder = root / plugin
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    (folder / 'MISC.txt').write_text(''.join(
        f'---RECORD_BEGIN---\nSignature=MISC\nFormID={fid}\nEditorID={edid}\nRecordFlags=0\nSCRI={scri}\n'
        '---RECORD_END---\n' for fid, (edid, scri) in records.items()), encoding='utf-8')
    return folder


def _mod(tmp_path):
    """A mod on the game and a patch, the patch being on a DLC too."""
    (tmp_path / 'sources.json').write_text('{}', encoding='utf-8')
    _export(tmp_path, 'Game.esm', [], {'00001000': ('Cup', '00001001')})
    _export(tmp_path, 'DLC.esm', ['Game.esm'], {'01002000': ('Plate', '01002001')})
    _export(tmp_path, 'Patch.esm', ['Game.esm', 'DLC.esm'],
            {'02003000': ('Fork', '01002001'), '01002000': ('Plate', '02003001')})
    return _export(tmp_path, 'Mod.esp', ['Game.esm', 'Patch.esm'], {'02004000': ('Spoon', '01003001')})


def test_the_inherited_master_comes_after_the_plugin(tmp_path):
    """Scripts and records count plugins the same way."""
    mod = _mod(tmp_path)
    assert index_order(mod) == ['Game.esm', 'Patch.esm', 'Mod.esp', 'DLC.esm']
    assert unlisted_masters(mod) == ('DLC.esm',)
    assert unlisted_masters(tmp_path / 'Patch.esm') == ()


def test_the_patch_is_read_in_the_mods_numbering(tmp_path):
    """Without the DLC's own record; a reference to one keeps its place."""
    recs = {r['FormID']: r for r in export_records(_mod(tmp_path), 'MISC')}
    assert sorted(recs) == ['00001000', '01003000', '02004000']
    assert recs['01003000']['SCRI'] == '03002001'


def test_ids_map_to_the_built_plugins():
    """The inherited master's become its converted plugin's."""
    ids = SourceIds(['Game.esm', 'Patch.esm'], FO4, 4, ('DLC.esm',))
    assert [ids.fo4(i << 24 | 5) >> 24 for i in range(4)] == [1, 3, 4, 2]
    assert [ids.is_own(i << 24 | 5) for i in range(5)] == [False, False, True, False, True]


def test_a_person_keeps_the_inherited_masters_packages():
    """The converted DLC's package, in place; one it left out is counted as lost."""
    packages = object.__new__(Packages)
    packages.packs, packages.why, packages.made, packages.once = {}, {}, {}, SimpleNamespace(parked={})
    packages.builder = SimpleNamespace(ids=SourceIds(['Game.esm', 'Patch.esm'], FO4, 4, ('DLC.esm',)), counts=Counter(),
                                       in_masters=frozenset({0x02000005}), readiness=SimpleNamespace(add=lambda *_: None))
    npc = {'FormID': '00000001', 'EditorID': 'Fawkes', 'AIPackageCount': '2', 'AIPackage[0]': '03000005',
           'AIPackage[1]': '03000006'}
    assert packages.for_npc(npc, {}) == [0x02000005]
    assert sum(packages.builder.counts.values()) == 1


def test_script_names_carry_the_right_plugin(tmp_path):
    """A record of the inherited master is not named after the mod."""
    plugins = plugins_of(_mod(tmp_path))
    assert record_script('FALLOUT3_TIF__', '02004000', plugins).endswith('_Mod')
    assert record_script('FALLOUT3_TIF__', '03002000', plugins).endswith('_DLC')
