"""Which exports count as FO3/FNV's.

See: docs/fork/fo4_pipeline.md#fallout-detection
"""
from record_convert.record_types.world_falloutnv import export_is_fallout


def _export(root, name: str, masters: tuple = (), sigs: tuple = ('QUST',)) -> str:
    """An export folder of `name` with `masters` and one file per record type in `sigs`."""
    folder = root / name
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    for sig in sigs:
        (folder / f'{sig}.txt').write_text('', encoding='utf-8')
    return str(folder)


def test_a_small_add_on_is_fallouts_by_its_masters(tmp_path):
    """A preorder pack (quest, script, items) and a mod on top of it are; a plugin of another game is not."""
    (tmp_path / 'sources.json').write_text('{}', encoding='utf-8')
    base = _export(tmp_path, 'FalloutNV.esm', sigs=('QUST', 'TERM'))
    pack = _export(tmp_path, 'TribalPack.esm', ('FalloutNV.esm',))
    mod = _export(tmp_path, 'Mod.esp', ('TribalPack.esm',))
    _export(tmp_path, 'Oblivion.esm')
    other = _export(tmp_path, 'Other.esp', ('Oblivion.esm',))
    assert [export_is_fallout(d) for d in (base, pack, mod, other)] == [True, True, True, False]
