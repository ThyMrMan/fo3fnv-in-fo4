"""What an export was made from, and who says it is out of date: the exporter's record, the build plan and the app.

See: docs/reference/pipeline.md#export-record
"""

import json
import os
import sys
from types import SimpleNamespace

import pytest

from fo3fnv_export import __main__ as X
from fo4_import.app import settings as S
from fo4_import.app import stages as ST
from fo4_import.pipeline import build_inputs as BI
from fo4_import.pipeline import build_plan as BP
from fo4_import.pipeline import build_steps as BS
from fo4_import.pipeline import code_identity as CI
from fo4_import.pipeline import export_record as ER
from fo4_import.pipeline.first_build import FirstBuild


@pytest.fixture
def export(tmp_path):
    """An export folder made from `Mod.esp` and its master `Game.esm`, both beside it."""
    folder = tmp_path / 'export' / 'Mod.esp'
    folder.mkdir(parents=True)
    (folder / '_HEADER.txt').write_text('Flags=0\n', encoding='utf-8')
    for name in ('Mod.esp', 'Game.esm'):
        (tmp_path / name).write_bytes(name.encode())
    ER.write(folder, [tmp_path / 'Mod.esp', tmp_path / 'Game.esm'])
    return folder


def _touched(path, data: bytes) -> None:
    """Write `data` to `path` with a time a minute on."""
    when = path.stat().st_mtime + 60
    path.write_bytes(data)
    os.utime(path, (when, when))


def test_an_export_is_out_of_date_when_a_plugin_it_read_changed(tmp_path, export):
    """Other bytes in the plugin or its master name it; the same bytes with a new time, or a plugin gone, do not."""
    assert ER.outdated(export) == ''
    _touched(tmp_path / 'Mod.esp', b'Mod.esp')
    assert ER.outdated(export) == ''
    _touched(tmp_path / 'Game.esm', b'Game.esm 2')
    assert ER.outdated(export) == 'Game.esm'
    (tmp_path / 'Game.esm').unlink()
    assert ER.outdated(export) == ''


def test_a_plugin_too_big_to_hash_goes_by_its_time(tmp_path, export, monkeypatch):
    """A game's own plugin is over the size stamps hash."""
    monkeypatch.setattr(BI, 'HASHED', 3)
    ER.write(export, [tmp_path / 'Mod.esp'])
    assert ER.outdated(export) == ''
    _touched(tmp_path / 'Mod.esp', b'Mod.esp')
    assert ER.outdated(export) == 'Mod.esp'


def test_an_export_is_out_of_date_when_the_exporter_changed(export, monkeypatch):
    """The exporter's own functions are recorded, not `core`'s; one that reads otherwise now is named."""
    kept = json.loads((export / BI.EXPORT_RECORD).read_text(encoding='utf-8'))
    assert 'fo3fnv_export/export.py::export_header' in kept['code'] and None not in kept['code'].values()
    assert not [key for key in kept['code'] if key.startswith('core/')]
    kept['code']['fo3fnv_export/export.py::export_header'] = 'another'
    (export / BI.EXPORT_RECORD).write_text(json.dumps(kept), encoding='utf-8')
    assert ER.outdated(export) == 'fo3fnv_export/export.py::export_header'


def test_an_export_from_before_records_says_nothing(export):
    """No record, or half of one, is no reason to export again."""
    (export / BI.EXPORT_RECORD).write_text('{', encoding='utf-8')
    assert ER.outdated(export) == ''
    ER.forget(export)
    ER.forget(export)
    assert ER.outdated(export) == ''


def test_the_record_changes_no_folder_a_build_listed(export):
    """A plugin built before the record was there stays current."""
    with_record = BI.listing(export)
    ER.forget(export)
    assert BI.listing(export) == with_record
    (export / 'WEAP.txt').write_text('x', encoding='utf-8')
    assert BI.listing(export) != with_record


def test_the_export_command_keeps_the_record(tmp_path, monkeypatch):
    """The records' export writes it last; one that stops leaves none, so nothing vouches for half an export."""
    source, master, folder = tmp_path / 'Mod.esp', tmp_path / 'Game.esm', tmp_path / 'export' / 'Mod.esp'
    source.write_bytes(b'mod')
    master.write_bytes(b'game')
    monkeypatch.setattr(X, 'record_dir', lambda _root, _name: folder)
    monkeypatch.setattr(X, 'master_files', lambda *_: {'Game.esm': str(master)})
    monkeypatch.setattr(X, 'export_plugin', lambda _source, out, _masters: folder.mkdir(parents=True, exist_ok=True))
    assert X.export_records('Mod.esp', str(source), '')
    kept = json.loads((folder / BI.EXPORT_RECORD).read_text(encoding='utf-8'))
    assert list(kept['files']) == [str(source), str(master)] and ER.outdated(folder) == ''

    def stops(*_):
        """An export that fails half way."""
        raise OSError('disk full')
    monkeypatch.setattr(X, 'export_plugin', stops)
    with pytest.raises(OSError):
        X.export_records('Mod.esp', str(source), '')
    assert not (folder / BI.EXPORT_RECORD).exists()


def test_the_plan_names_an_export_out_of_date(tmp_path, export):
    """A built plugin's export is the one its stamp names, or that of the same name in the folder given; a new mod's
    is its first build's; a plugin with no stamp has none."""
    built, new, bare = (tmp_path / name / 'Mod.esp' for name in ('built', 'new', 'bare'))
    built.parent.mkdir()
    BS.write_stamp(built, 'finished', 0, {'command': 'fo4_import.pipeline.run', 'argv': ['--export', str(export)]})
    first = {new: FirstBuild(('py',), export, ())}
    assert BP.old_exports([built, new, bare], first) == []
    _touched(tmp_path / 'Mod.esp', b'an update')
    said = BP.old_exports([built, new, bare], first)
    assert said == ['Mod.esp: its export is out of date (Mod.esp changed since); export it before its next build'] * 2
    assert BP.old_exports([built], {}, str(tmp_path / 'other')) == []
    assert BP.old_exports([built], {}, str(tmp_path / 'export')) == said[:1]


def test_the_app_exports_again_what_is_out_of_date(tmp_path, export, monkeypatch):
    """The export stage is done until something it read changed; then its line says what, and it is ticked."""
    monkeypatch.setattr(ST, 'target', lambda *_: SimpleNamespace(mod='', plugin='Mod.esp', output=tmp_path))
    monkeypatch.setattr(ST, 'export_dir', lambda *_: export)
    settings = S.defaults()
    assert ST.found(settings, 'falloutnv', 'export').done
    _touched(tmp_path / 'Mod.esp', b'an update')
    old = ST.found(settings, 'falloutnv', 'export')
    assert old.text.endswith('out of date: Mod.esp changed') and ST.ticked_by_default('export', old)


def test_a_path_in_the_records_folder_is_refused_and_moves_nothing(tmp_path, monkeypatch, capsys):
    """Asked about the records folder's own path the plan stops; asked about the plugin it still finds its build."""
    plugin = tmp_path / 'Mod.esp'
    plugin.write_bytes(b'mod')
    stamp = BS.write_stamp(plugin, 'finished', 0, {}) or BS.stamp_path(plugin)
    wrong = stamp.parent / plugin.name
    assert stamp.is_file() and BP.unbuilt(wrong) and not BP.unbuilt(plugin)
    for argv in ([str(wrong)], ['--run', str(wrong)], ['--verify', str(wrong)]):
        monkeypatch.setattr(sys, 'argv', ['build_plan', *argv])
        with pytest.raises(SystemExit) as stopped:
            BP.main()
        assert stopped.value.code == 2 and 'no built plugin at' in capsys.readouterr().err
    assert stamp.is_file() and BS.stamp_path(plugin).is_file()
    plugin.unlink()
    assert not BP.unbuilt(plugin)


def test_every_exporter_function_has_an_identity():
    """None missing: a missing one would call every export out of date."""
    assert CI.changed(ER.exporter_code()) is None
