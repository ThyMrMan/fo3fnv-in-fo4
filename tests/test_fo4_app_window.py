"""The app's Qt screens off screen: Setup round trip, saving the settings file, the wizard's result."""

import os

import pytest
from PySide6.QtWidgets import QApplication

from fo4_import.app import settings as S
from fo4_import.app import stages as ST
from fo4_import.app import texture_packs_view as TV
from fo4_import.app import window as W
from fo4_import.app.setup_view import SetupView
from fo4_import.app.wizard import FirstRunWizard
from fo4_import.pipeline.player_body import REFERENCE


@pytest.fixture(scope='module')
def app():
    """One QApplication for the module, drawing off screen when none exists yet."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    return QApplication.instance() or QApplication([])


def test_setup_keeps_each_games_own_fields(app, tmp_path):
    """Switching the game keeps what was typed for the other; collect() returns every field."""
    view = SetupView()
    s = S.defaults()
    s['mod_sources'] = [{'folder': str(tmp_path), 'kind': 'flat', 'profile': '', 'enabled': False}]
    view.load(s, 'x', False)
    view.output.edit.setText(str(tmp_path / 'nv'))
    view.profile.setText('look')
    view.source.setCurrentIndex(1)
    view.output.edit.setText(str(tmp_path / 'fo3'))
    got = view.collect()
    assert got['source'] == 'fallout3'
    assert got['per_source']['falloutnv']['output']['path'] == str(tmp_path / 'nv')
    assert got['per_source']['falloutnv']['profile'] == 'look'
    assert got['per_source']['fallout3']['output']['path'] == str(tmp_path / 'fo3')
    assert got['mod_sources'] == s['mod_sources']


def test_setup_offers_cbbe_only_where_a_mod_holds_it(app, tmp_path):
    """The Women's body row: CBBE greyed out until a mod source holds it, and kept per game."""
    s, view = S.defaults(), SetupView()
    s['mod_sources'] = [{'folder': str(tmp_path), 'kind': 'flat', 'profile': '', 'enabled': True}]
    view.load(s, 'x', False)
    assert view.body.currentData() == 'vanilla' and not view.body.model().item(1).isEnabled()
    reference = tmp_path / REFERENCE
    reference.parent.mkdir(parents=True)
    reference.write_bytes(b'')
    view.show_body()
    assert view.body.model().item(1).isEnabled() and tmp_path.name in view.body_note.text()
    view.body.setCurrentIndex(1)
    view.source.setCurrentIndex(1)
    assert view.body.currentData() == 'vanilla'
    got = view.collect()
    assert (S.female_body(got, 'falloutnv'), S.female_body(got, 'fallout3')) == ('cbbe', 'vanilla')


def test_saving_moves_the_file_between_places(app, tmp_path, monkeypatch):
    """Saving beside the app removes the config folder's copy, and the other way round."""
    monkeypatch.setattr(S, 'APP_DIR', tmp_path / 'app')
    monkeypatch.setattr(S, 'config_dir', lambda: tmp_path / 'config')
    (tmp_path / 'app').mkdir()
    first = W.save_settings(S.defaults(), portable=False)
    assert first == tmp_path / 'config' / S.FILE_NAME and S.settings_path() == first
    second = W.save_settings(S.defaults(), portable=True)
    assert second == tmp_path / 'app' / S.FILE_NAME and not first.exists() and S.settings_path() == second


def test_wizard_result(app, tmp_path):
    """The wizard's fields become settings: the game folders, a folder of mods, output and place."""
    wizard = FirstRunWizard()
    wizard.games['fallout4'].edit.setText(str(tmp_path / 'fo4'))
    wizard.mod_group.buttons()[2].setChecked(True)
    wizard.mod_folder.edit.setText(str(tmp_path / 'mods'))
    wizard.output.edit.setText(str(tmp_path / 'out'))
    wizard.place.setCurrentIndex(1)
    wizard.portable.setChecked(True)
    made, portable = wizard.result_settings()
    assert portable and made['games']['fallout4'] == str(tmp_path / 'fo4')
    assert made['mod_sources'] == [{'folder': str(tmp_path / 'mods'), 'kind': 'folder_of_mods', 'profile': '',
                                    'enabled': True}]
    block = made['per_source']['falloutnv']
    assert block['output']['path'] == str(tmp_path / 'out') and block['replacements']['where'] == 'output'


def test_main_window_builds(app, tmp_path):
    """The window has its five screens; the Convert screen lists every stage, FO4Edit's check left unticked."""
    window = W.MainWindow(S.defaults(), tmp_path / S.FILE_NAME)
    assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == ['Setup', 'Convert', 'Texture packs',
                                                                             'Replacements', 'Finished']
    assert list(window.convert.checks) == [key for key, _ in ST.ORDER]
    window.convert.refresh(S.defaults())
    assert window.convert.checks['check'].isChecked() and not window.convert.checks['fo4edit'].isChecked()


def test_lod_options_sync_between_convert_and_setup_and_bake_button(app, tmp_path, monkeypatch):
    """Changing LOD quality or object-LOD on Convert syncs into Setup and saved settings; Bake LOD launches only
    the lod stage once a built plugin exists."""
    s = S.defaults()
    for game in s['games']:
        (tmp_path / game / 'Data').mkdir(parents=True)
        s['games'][game] = str(tmp_path / game)
    s['work_dir'] = str(tmp_path / 'work')
    window = W.MainWindow(s, tmp_path / S.FILE_NAME)
    window.convert.refresh(window.setup.collect())
    assert not window.convert.bake_lod.isEnabled()
    window.convert.lod_quality.setCurrentIndex(2)
    window.convert.lod_objects.setChecked(False)
    assert window.setup.collect()['lod_terrain_shadows'] is False
    window.convert.lod_shadows.setChecked(True)
    collected = window.setup.collect()
    assert collected['lod_quality'] == 'ultra' and collected['lod_objects'] is False
    assert collected['lod_terrain_shadows'] is True
    plugin = ST.plugin_path(collected, 'falloutnv')
    plugin.parent.mkdir(parents=True)
    plugin.write_bytes(b'x')
    ST.stamp_path(plugin).parent.mkdir(parents=True, exist_ok=True)
    ST.stamp_path(plugin).write_text('{"status": "finished"}', encoding='utf-8')
    ST.build_plan.inputs_path(plugin).write_text('{"argv": [], "root": "", "dirs": {}, "masters": {"paths": {}}}', encoding='utf-8')
    window.convert.refresh(window.setup.collect())
    assert window.convert.bake_lod.isEnabled() and window.convert.lod_shadows.isChecked()
    launched = []
    monkeypatch.setattr(window.convert, '_launch', lambda item: launched.append(item) or True)
    monkeypatch.setattr(window.convert, 'get_settings', lambda: (window.setup.collect(), tmp_path / S.FILE_NAME))
    window.convert.run_stage('lod')
    assert len(launched) == 1 and launched[0].chosen == ('lod',)


def test_the_texture_packs_screen_keeps_order_and_games_and_converts_alone(app, tmp_path, monkeypatch):
    """Rows become settings, moved and ticked; Convert for a game waits for its build, then runs only its stage."""
    s = S.defaults()
    s['work_dir'] = str(tmp_path / 'work')
    s['games']['fallout4'] = str(tmp_path / 'fo4')
    (tmp_path / 'fo4' / 'Data').mkdir(parents=True)
    for name in 'ab':
        (tmp_path / name / 'textures').mkdir(parents=True)
    window = W.MainWindow(s, tmp_path / S.FILE_NAME)
    monkeypatch.setattr(window, 'save', lambda: (window.setup.collect(), tmp_path / S.FILE_NAME))
    window.convert.get_settings = window.save
    window.tabs.setCurrentWidget(window.packs)
    table = window.packs.packs
    monkeypatch.setattr(TV.QFileDialog, 'getExistingDirectory', lambda *_: str(tmp_path / picked[0]))
    for picked in ('a', 'b'):
        table._add()
    table.table.cellWidget(1, 2).setChecked(True)
    table.table.setCurrentCell(1, 0)
    table._move(-1)
    assert window.setup.collect()['texture_packs'] == [
        {'folder': str(tmp_path / 'b'), 'games': ['falloutnv', 'fallout3']},
        {'folder': str(tmp_path / 'a'), 'games': ['falloutnv']}]
    button = window.packs.buttons['falloutnv']
    assert not button.isEnabled() and 'nothing converted yet' in window.packs.states['falloutnv'].text()
    monkeypatch.setattr(ST.build_plan, 'record', lambda plugin: {'masters': {'paths': {}}} if plugin.stem == 'FalloutNV' else None)
    window.packs.show_settings(window.setup.collect())
    launched = []
    monkeypatch.setattr(window.convert, '_launch', lambda item: launched.append(item) or True)
    monkeypatch.setattr(window.convert, 'refresh', lambda *_: None)
    button.click()
    assert [(i.source, i.chosen) for i in launched] == [('falloutnv', ('packs',))]
    assert window.tabs.currentWidget() is window.convert
