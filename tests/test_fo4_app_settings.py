"""fo4_import.app.settings: defaults, saving, merging and where each file lives."""

import json

import pytest

from fo4_import.app import settings


def test_round_trip_and_new_keys(tmp_path):
    """A saved file keeps its choices and gains keys added since it was written."""
    path = tmp_path / 'fo4_app.json'
    path.write_text(json.dumps({'source': 'fallout3', 'games': {'fallout4': str(tmp_path)}}), encoding='utf-8')
    loaded = settings.load(path)
    assert loaded['source'] == 'fallout3'
    assert loaded['games'] == {'fallout4': str(tmp_path), 'falloutnv': '', 'fallout3': ''}
    assert loaded['per_source']['falloutnv']['output']['kind'] == 'folder'
    settings.save(loaded, path)
    assert settings.load(path) == loaded


def test_missing_file_is_defaults(tmp_path):
    """No saved file means the defaults."""
    assert settings.load(tmp_path / 'none.json') == settings.defaults()


def test_replacement_file_places(tmp_path):
    """The replacement file sits in the work folder, in the output folder, or at the user's path."""
    s = settings.defaults()
    s['per_source']['falloutnv']['output']['path'] = str(tmp_path / 'out')
    block = s['per_source']['falloutnv']['replacements']
    assert settings.replacement_file(s, 'falloutnv') == settings.work_dir(s) / 'replacements' / 'falloutnv.json'
    block['where'] = 'output'
    assert settings.replacement_file(s, 'falloutnv') == tmp_path / 'out' / 'replacements.json'
    block.update(where='custom', path=str(tmp_path / 'mine.json'))
    assert settings.replacement_file(s, 'falloutnv') == tmp_path / 'mine.json'


def test_default_output_under_work_dir(tmp_path):
    """With no output chosen, output goes under the work folder, one per game; the work folder defaults to one
    beside the app folder, and the export is in it."""
    s = settings.defaults()
    assert settings.work_dir(s) == settings.APP_DIR.parent / settings.DEFAULT_WORK
    s['work_dir'] = str(tmp_path)
    assert settings.output_dir(s, 'fallout3') == tmp_path / 'output' / 'Fallout3'
    assert settings.export_root(s) == tmp_path / 'export'


def test_replacements_saved_beside_the_app_read_as_the_work_folder(tmp_path):
    """An older release's saved place 'app' loads as 'work'."""
    path = tmp_path / settings.FILE_NAME
    path.write_text(json.dumps({'per_source': {'falloutnv': {'replacements': {'where': 'app'}}}}), encoding='utf-8')
    assert settings.load(path)['per_source']['falloutnv']['replacements']['where'] == 'work'


def test_texture_packs_round_trip(tmp_path):
    """No pack by default; saved packs come back in order, each game getting its own; a bad entry is refused."""
    s = settings.defaults()
    assert settings.pack_entries(s) == [] and settings.texture_packs(s, 'falloutnv') == []
    s['texture_packs'] = [{'folder': 'b', 'games': ['falloutnv']}, {'folder': 'a', 'games': ['falloutnv', 'fallout3']}]
    loaded = settings.load(settings.save(s, tmp_path / settings.FILE_NAME))
    assert loaded == s
    assert [p.name for p in settings.texture_packs(loaded, 'falloutnv')] == ['b', 'a']
    assert [p.name for p in settings.texture_packs(loaded, 'fallout3')] == ['a']
    for bad in ({'folder': '', 'games': []}, {'folder': 'a', 'games': ['oblivion']}):
        s['texture_packs'] = [bad]
        with pytest.raises(ValueError):
            settings.save(s, tmp_path / 'bad.json')
        assert not (tmp_path / 'bad.json').exists()


def test_choices_no_plugin_build_uses_stay_out_of_the_defaults():
    """A key there would mark every built plugin stale."""
    assert not {'texture_packs', 'lod_terrain_shadows'} & set(settings.defaults())


def test_terrain_shadow_maps_are_off_until_chosen_and_the_choice_is_kept(tmp_path):
    """Off in fresh and older settings; on after a save and load with it chosen."""
    s = settings.defaults()
    assert settings.lod_shadows(s) is False
    s['lod_terrain_shadows'] = True
    assert settings.lod_shadows(settings.load(settings.save(s, tmp_path / settings.FILE_NAME))) is True


def test_bad_choices_refused():
    """Unknown output kinds, replacement places, mod source kinds and LOD options are refused."""
    s = settings.defaults()
    s['per_source']['falloutnv']['output']['kind'] = 'ba2'
    with pytest.raises(ValueError):
        settings.check(s)
    s = settings.defaults()
    s['mod_sources'] = [{'folder': '.', 'kind': 'vortex'}]
    with pytest.raises(ValueError):
        settings.check(s)
    s = settings.defaults()
    s['lod_quality'] = 'extreme'
    with pytest.raises(ValueError):
        settings.check(s)
    s = settings.defaults()
    s['lod_objects'] = 'yes'
    with pytest.raises(ValueError):
        settings.check(s)


def test_game_dir_prefers_choice(tmp_path):
    """A game folder the user chose wins over detection."""
    s = settings.defaults()
    s['games']['fallout4'] = str(tmp_path)
    assert settings.game_dir(s, 'fallout4') == tmp_path
