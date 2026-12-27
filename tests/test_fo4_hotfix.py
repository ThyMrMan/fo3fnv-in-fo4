"""The script hotfix: which scripts differ from a plugin's last build, and the hotfix mod's files shipped, kept while
newer than a build and cleared by a deploy of a later one.

See: docs/fork/fo4_hotfix.md#how-it-works
"""

import json

from fo4_import.pipeline import script_hotfix
from tools.release import fo4_hotfix


def test_the_build_options_come_from_the_stamps_command(tmp_path):
    """--export, --data, --scripts and --plugin-dirs are read from the command the build stamp records."""
    plugin = tmp_path / 'DeadMoney.esm'
    command = ('fo4_import.pipeline.run --export export/DeadMoney.esm --out x --data temp/profile_data_dm '
               '--scripts temp/fo4_scripts/DeadMoney.esm --plugin-dirs temp/profile_data --world A B --whole')
    (tmp_path / 'DeadMoney.esm.build.json').write_text(json.dumps({'command': command}))
    options = fo4_hotfix.build_options(plugin)
    assert options == {'--export': ['export/DeadMoney.esm'], '--data': ['temp/profile_data_dm'],
                       '--scripts': ['temp/fo4_scripts/DeadMoney.esm'], '--plugin-dirs': ['temp/profile_data']}


def test_the_last_loaded_masters_scripts_come_first(tmp_path, monkeypatch):
    """The plugin's built masters in reverse load order whatever the --plugin-dirs order, an .esp too; the game's
    own master and a stamped plugin that is no master are left out."""
    for name in ('Base.esm', 'Dlc.esp', 'Other.esm'):
        (tmp_path / name).mkdir()
        (tmp_path / name / f'{name}.build.json').write_text(json.dumps({'command': f'run --scripts scripts/{name}'}))
    monkeypatch.setattr(fo4_hotfix, 'ROOT', tmp_path)
    monkeypatch.setattr(fo4_hotfix, 'file_masters', lambda plugin: ['Fallout4.esm', 'Base.esm', 'Dlc.esp'])
    for dirs in (['Base.esm', 'Dlc.esp', 'Other.esm'], ['Other.esm', 'Dlc.esp', 'Base.esm']):
        found = fo4_hotfix.master_script_dirs(tmp_path / 'Mod.esp', {'--plugin-dirs': dirs})
        assert found == [tmp_path / 'scripts' / 'Dlc.esp', tmp_path / 'scripts' / 'Base.esm']


def test_changed_scripts_and_new_helpers_ship_but_not_unused_conversions(tmp_path):
    """A script unlike its staged copy ships, an unchanged one does not; a helper the build never had ships (a
    changed helper may call it), a converted script the build never compiled does not (nothing runs it)."""
    scripts, stage = tmp_path / 'scripts', tmp_path / 'stage'
    scripts.mkdir()
    stage.mkdir()
    for name, now, then in (('TES4Polyfill', 'b', 'a'), ('F3NV_Greeting', 'a', 'a'),
                            ('F3NV_ReputationTab', 'new', None), ('FALLOUTNV_Unused', 'x', None)):
        (scripts / f'{name}.psc').write_text(now)
        if then is not None:
            (stage / f'{name}.psc').write_text(then)
    changed = fo4_hotfix.changed_sources(scripts, stage, 'FALLOUTNV_')
    assert [p.stem for p in changed] == ['F3NV_ReputationTab', 'TES4Polyfill']


def test_a_hotfix_replaces_its_last_and_a_later_build_clears_it(tmp_path):
    """Installing replaces the plugin's earlier files; a build begun before the hotfix keeps it, one begun after
    clears it and its manifest entry."""
    mod, built = tmp_path / 'F3NV - Hotfix', tmp_path / 'out'
    built.mkdir()
    for name in ('A', 'B'):
        (built / f'{name}.pex').write_bytes(name.encode())
    script_hotfix.install_hotfix(mod, 'FalloutNV.esm', [built / 'A.pex'], 100.0)
    assert script_hotfix.install_hotfix(mod, 'FalloutNV.esm', [built / 'B.pex'], 200.0) == 1
    assert sorted(p.name for p in (mod / 'Scripts').iterdir()) == ['B.pex']
    assert script_hotfix.clear_hotfix(mod, 'FalloutNV.esm', 150.0) == 0
    assert script_hotfix.clear_hotfix(mod, 'FalloutNV.esm', 250.0) == 1
    assert not (mod / 'Scripts' / 'B.pex').exists() and script_hotfix.read_manifest(mod) == {}


def test_a_property_a_record_would_fill_needs_a_build(tmp_path):
    """An object property added or retyped is refused; a variable, a defaulted one or a new script ship."""
    scripts, stage = tmp_path / 'scripts', tmp_path / 'stage'
    scripts.mkdir()
    stage.mkdir()
    (stage / 'Q.psc').write_text('ScriptName Q extends Quest\nQuest Property VCG01 Auto\nActor Property Doc Auto\n')
    (scripts / 'Q.psc').write_text('ScriptName Q extends Quest\nQuest Property VCG01 Auto\nObjectReference Property '
                                   'Doc Auto\nArmor Property PipBoy Auto\nInt Property bRun Auto Conditional\n'
                                   'Float Property Delay = 0.1 Auto Hidden\n')
    (scripts / 'New.psc').write_text('Armor Property PipBoy Auto\n')
    reasons = fo4_hotfix.needs_build([scripts / 'Q.psc', scripts / 'New.psc'], stage)
    assert reasons == ['Q: property doc (objectreference) retyped', 'Q: property pipboy (armor) added']


def test_a_link_made_plain_ships_without_a_build(tmp_path):
    """A record's link fits once its type goes from the object's script to a plain one, not the other way."""
    plain, typed = tmp_path / 'plain', tmp_path / 'typed'
    for folder, kind in ((plain, 'ObjectReference'), (typed, 'FALLOUTNV_ChestSCRIPT')):
        folder.mkdir()
        (folder / 'Q.psc').write_text(f'ScriptName Q extends Quest\n{kind} Property ChestREF Auto Const\n')
    assert fo4_hotfix.needs_build([plain / 'Q.psc'], typed) == []
    assert fo4_hotfix.needs_build([typed / 'Q.psc'], plain) == ['Q: property chestref (falloutnv_chestscript) retyped']


def test_each_source_game_has_its_own_hotfix_mod(tmp_path):
    """A Fallout 3 build's hotfix goes to FO3's mod, a New Vegas build's (or one with no stamp) to FNV's."""
    mods = tmp_path / 'mods'
    for name in ('Fallout3.esm', 'FalloutNV.esm'):
        export = tmp_path / 'export' / name
        export.mkdir(parents=True)
        (tmp_path / f'{name}.build.json').write_text(json.dumps({'argv': ['--export', str(export), '--out', 'x']}))
    assert script_hotfix.hotfix_mod(mods, tmp_path / 'Fallout3.esm') == mods / 'F3NV - Fallout 3 Hotfix'
    assert script_hotfix.hotfix_mod(mods, tmp_path / 'FalloutNV.esm') == mods / 'F3NV - Hotfix'
    assert script_hotfix.hotfix_mod(mods, tmp_path / 'Other.esm') == mods / 'F3NV - Hotfix'


def test_a_build_in_its_mod_folder_clears_its_own_hotfix(tmp_path, capsys):
    """A plugin built straight into its MO2 mod clears its scripts from the hotfix mod beside it, another plugin's
    stay; a build outside MO2 clears nothing."""
    plugin, mod = tmp_path / 'mods' / 'F3NV - NV' / 'FalloutNV.esm', tmp_path / 'mods' / 'F3NV - Hotfix'
    script = tmp_path / 'A.pex'
    script.write_bytes(b'a')
    other = tmp_path / 'B.pex'
    other.write_bytes(b'b')
    script_hotfix.install_hotfix(mod, 'FalloutNV.esm', [script], 100.0)
    script_hotfix.install_hotfix(mod, 'DeadMoney.esm', [other], 100.0)
    script_hotfix.clear_built(tmp_path, tmp_path / 'temp' / 'FalloutNV.esm', 200.0)
    assert capsys.readouterr().out == ''
    script_hotfix.clear_built(plugin.parent.parent, plugin, 200.0)
    assert capsys.readouterr().out.startswith('1 hotfix scripts of FalloutNV.esm cleared')
    assert [p.name for p in (mod / 'Scripts').iterdir()] == ['B.pex']
    assert list(script_hotfix.read_manifest(mod)) == ['DeadMoney.esm']
