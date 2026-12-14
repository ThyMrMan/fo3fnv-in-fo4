"""Every stage finds a plugin that sits in a mod group: its records, its assets and its masters."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _fake_group(tmp_path, plugins, label='My Pack'):
    """An export root holding one registered mod. Returns the root."""
    exp = tmp_path / 'export'
    exp.mkdir(exist_ok=True, parents=True)
    (exp / 'sources.json').write_text(json.dumps({
        'version': 1,
        'sources': {n: {'kind': 'archive', 'plugin': n, 'group_id': 'g1',
                        'group_label': label,
                        'group_plugins': list(plugins)} for n in plugins},
    }), encoding='utf-8')
    return exp


# ---------------------------------------------------------------------------
#  The nesting rule must be STABLE
# ---------------------------------------------------------------------------

def test_record_dir_does_not_move_when_a_sibling_is_imported(tmp_path):
    """The nesting rule reads the ARCHIVE's plugin list, not the registry.

    Keying it on how many members happened to be REGISTERED meant importing a
    second plugin from the same archive silently relocated the first one's
    record directory. Its already-exported .txt dump was left behind, and
    every later stage then reported "No export directory" and skipped.
    """
    from asset_convert.sources import source_registry

    full = _fake_group(tmp_path / 'full', ['A.esp', 'B.esp'])
    # The same archive with only A.esp registered so far. `group_plugins`
    # still names both, because it records what the ARCHIVE ships.
    partial = _fake_group(tmp_path / 'part', ['A.esp'])
    reg = json.loads((partial / 'sources.json').read_text(encoding='utf-8'))
    reg['sources']['A.esp']['group_plugins'] = ['A.esp', 'B.esp']
    (partial / 'sources.json').write_text(json.dumps(reg), encoding='utf-8')

    assert source_registry.record_dir(full, 'A.esp').name == 'A.esp'
    assert source_registry.record_dir(partial, 'A.esp').name == 'A.esp'


def test_a_one_plugin_mod_keeps_its_records_in_the_group_root(tmp_path):
    """Nesting a lone plugin would move every single-plugin mod on disk."""
    from asset_convert.sources import source_registry
    exp = _fake_group(tmp_path, ['Solo.esp'], label='Black Marsh')
    assert source_registry.record_dir(exp, 'Solo.esp').name == 'Black Marsh'


# ---------------------------------------------------------------------------
#  Ingest
# ---------------------------------------------------------------------------

def test_asset_only_mod_is_not_reimported_every_run(tmp_path):
    """The idempotence gate must not demand a plugin an asset-only mod lacks.

    Such a mod registers under its own LABEL, which is not a file and never
    lands in `_source/` (only the retained archive does), so requiring it
    there could never be satisfied and every run re-unpacked the archive.
    """
    import zipfile
    from asset_convert.sources import mod_ingest

    arc = tmp_path / 'MyAssetPack.zip'
    with zipfile.ZipFile(arc, 'w') as z:
        z.writestr('meshes/a.nif', 'x' * 16)
    exp = tmp_path / 'export'
    exp.mkdir()

    mod_ingest.ingest(arc, exp, log=lambda *a: None)
    again = mod_ingest.ingest(arc, exp, log=lambda *a: None)
    assert all(v.get('cached') for v in again.values())


def test_adding_a_plugin_member_still_reimports(tmp_path):
    """Caching must not swallow a run that would ADD a plugin to the group."""
    import struct
    import zipfile
    from asset_convert.sources import mod_ingest

    def _esp():
        return b'TES4' + struct.pack('<IIIII', 0, 0, 0, 0, 0) + b'\x00' * 4

    arc = tmp_path / 'Pack.zip'
    with zipfile.ZipFile(arc, 'w') as z:
        z.writestr('meshes/a.nif', 'x' * 16)
        z.writestr('A.esp', _esp())
        z.writestr('B.esp', _esp())
    exp = tmp_path / 'export'
    exp.mkdir()

    mod_ingest.ingest(arc, exp, plugin_members=['A.esp'], log=lambda *a: None)
    added = mod_ingest.ingest(arc, exp, plugin_members=['B.esp'],
                              log=lambda *a: None)
    assert not any(v.get('cached') for v in added.values())

    both = mod_ingest.ingest(arc, exp, plugin_members=['A.esp', 'B.esp'],
                             log=lambda *a: None)
    assert all(v.get('cached') for v in both.values())


# ---------------------------------------------------------------------------
#  Output-side resolution
# ---------------------------------------------------------------------------


def _headers(exp, masters_of):
    """Write `_HEADER.txt` for each {plugin: [masters]} at its record dir."""
    from output_layout import record_dir
    for plugin, masters in masters_of.items():
        rec = record_dir(exp, plugin)
        rec.mkdir(parents=True, exist_ok=True)
        (rec / '_HEADER.txt').write_text(''.join(
            f'Master[{i}]={m}\n' for i, m in enumerate(masters)),
            encoding='utf-8')


# ---------------------------------------------------------------------------
#  Master lookups: four modules, one answer
# ---------------------------------------------------------------------------

def test_master_lookups_all_agree_on_the_export_root(tmp_path):
    """A master's records resolve the same way from anywhere.

    Four modules answer this question and each was written separately; three
    of them still walked `dirname(export_dir)` after the fourth was fixed. A
    master that IS exported then read as missing and the feature died
    silently: dropped manifest entries, no voice-type adoption, no inherited
    creature projects -- each with at most a warning.
    """
    from core.plugin_masters import export_root, master_export_dir

    exp = _fake_group(tmp_path, ['A.esm', 'B.esp'])
    rec = exp / 'My Pack' / 'A.esm'
    rec.mkdir(parents=True)
    (exp / 'Oblivion.esm').mkdir()

    assert export_root(str(rec)) == str(exp)
    assert master_export_dir(export_root(str(rec)),
                              'Oblivion.esm') == str(exp / 'Oblivion.esm')

    # A plain (non-grouped) plugin is unchanged.
    plain = exp / 'Nehrim.esm'
    plain.mkdir()
    assert export_root(str(plain)) == str(exp)


def test_script_stage_finds_a_master_outside_the_mod_folder(tmp_path):
    """Morrowind_ob.esm imported as a mod lost Oblivion.esm: 939 compile errors.

    The script stage joined the master's name onto the record dir's PARENT,
    which for a mod is the mod folder, and skipped the miss silently.
    """
    from script_convert.cross_ref import export_dirs_with_masters
    from core.plugin_masters import master_chain

    exp = _fake_group(tmp_path, ['Mod.esm', 'Mod.esp'])
    _headers(exp, {'Oblivion.esm': [], 'Mod.esm': ['Oblivion.esm'],
                   'Mod.esp': ['Oblivion.esm', 'Mod.esm']})
    esp = str(exp / 'My Pack' / 'Mod.esp')
    assert master_chain(esp) == ['Oblivion.esm', 'Mod.esm']
    assert export_dirs_with_masters(esp) == [
        str(exp / 'Oblivion.esm'), str(exp / 'My Pack' / 'Mod.esm'), esp]
