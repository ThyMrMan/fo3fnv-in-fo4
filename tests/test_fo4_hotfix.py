"""The script hotfix: which scripts differ from a plugin's last build, the hotfix mod's files shipped, kept while
newer than a build and cleared by a deploy of a later one, and the versions other plugins have of them.

See: docs/fork/fo4_hotfix.md#how-it-works
"""

import json
import struct

import pytest

from fo4_import.base.ba2_write import write_general
from fo4_import.pipeline import script_hotfix, script_versions
from tools.release import fo4_hotfix
from tools.release.hotfix_profiles import profile_faults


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


def test_scripts_compile_in_the_projects_own_temp_folder(tmp_path, monkeypatch):
    """The scratch folder is on the project's drive, so a master's scripts can be linked into it; made if missing."""
    monkeypatch.setattr(fo4_hotfix, 'SCRATCH', tmp_path / 'temp')
    monkeypatch.setattr(fo4_hotfix, 'compile_fallout4', lambda args: (set(), {}, ['A']))
    source = tmp_path / 'A.psc'
    source.write_text('x')
    pex, failed, work = fo4_hotfix.compile_changed([source], '')
    assert work.parent == tmp_path / 'temp' and (work / 'src' / 'A.psc').read_text() == 'x'
    assert not pex and list(failed) == ['A']


def test_a_hotfix_without_a_plugin_is_of_the_built_new_vegas_mod():
    """The default is where builds go, beside the mods it reads."""
    args = fo4_hotfix.parse([])
    assert args.plugin.name == 'FalloutNV.esm' and args.plugin.parents[1] == args.mods


def test_a_hotfix_of_no_plugin_stops_before_it_looks_for_records(tmp_path):
    """A path in the records folder is refused, and the build stamp there stays where it is."""
    books = tmp_path / 'F3NV_Build.mohidden'
    books.mkdir(parents=True)
    (books / 'X.esm.build.json').write_text('{}')
    with pytest.raises(SystemExit, match='no plugin'):
        fo4_hotfix.main(['--plugin', str(books / 'X.esm')])
    assert (books / 'X.esm.build.json').is_file()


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
    """A game's plugin and its DLC share its hotfix mod; a converted mod has its own, named for the folder it is in,
    even when the build hotfixed is a copy elsewhere."""
    mods = tmp_path / 'mods'
    (mods / 'F3NV - Some Mod').mkdir(parents=True)
    for name in ('Some.esp', 'Some.esp.build.json'):
        (mods / 'F3NV - Some Mod' / name).write_bytes(b'')
    names = {'Fallout3.esm': 'F3NV - Fallout 3 Hotfix', 'Zeta.esm': 'F3NV - Fallout 3 Hotfix',
             'FalloutNV.esm': 'F3NV - Hotfix', 'DeadMoney.esm': 'F3NV - Hotfix',
             'Some.esp': 'F3NV - Some Mod Hotfix', 'New.esp': 'F3NV - New Hotfix'}
    assert {name: script_hotfix.hotfix_mod(mods, tmp_path / name).name for name in names} == names
    assert script_hotfix.hotfix_mod(mods, mods / 'F3NV - Some Mod' / 'Some.esp') == mods / 'F3NV - Some Mod Hotfix'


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

#: The scripts each test plugin ships: {plugin: (folder, masters, {script: source})}.
BUILDS = {
    'FalloutNV.esm': ('NV', (), {'FALLOUTNV_A': 'nv', 'FALLOUTNV_B': 'nv', 'FALLOUTNV_C': 'nv', 'TES4Polyfill': 'nv'}),
    'DeadMoney.esm': ('DM', ('FalloutNV.esm',), {'FALLOUTNV_C': 'dm'}),
    'Patch.esm': ('Patch', ('FalloutNV.esm',), {'FALLOUTNV_A': 'patch', 'FALLOUTNV_B': 'nv', 'TES4Polyfill': 'old'}),
    'More.esp': ('More', ('FalloutNV.esm', 'Patch.esm'), {'FALLOUTNV_A': 'more'}),
}


def _build(mods, name: str, began: str = '2026-01-01 00:00:00', scripts: dict = None) -> None:
    """Write plugin `name` (BUILDS) into its mod folder: header, stamp, archive of its scripts, script stage."""
    folder, masters, held = BUILDS[name]
    folder, held = mods / folder, scripts or held
    (folder / 'F3NV_Build.mohidden').mkdir(parents=True, exist_ok=True)
    body = b''.join(struct.pack('<4sH', b'MAST', len(m) + 1) + m.encode() + b'\0' for m in masters)
    (folder / name).write_bytes(struct.pack('<4sI16x', b'TES4', len(body)) + body)
    stamp = {'status': 'finished', 'started': began, 'argv': ['--data', str(folder)]}
    (folder / 'F3NV_Build.mohidden' / f'{name}.build.json').write_text(json.dumps(stamp))
    stage = script_versions.stage_dir(folder)
    stage.mkdir(parents=True, exist_ok=True)
    named = {}
    for script, text in held.items():
        (stage / f'{script}.psc').write_text(text)
        named[f'Scripts/{script}.pex'] = stage / f'{script}.pex'
        named[f'Scripts/{script}.pex'].write_text(f'{text} pex')
    write_general(named, folder / f'{name.split(".")[0]} - Main.ba2')


@pytest.fixture
def mods(tmp_path, monkeypatch):
    """An MO2 mods folder with every plugin of BUILDS built."""
    monkeypatch.setattr('fo4_import.spike.script.STAGE', tmp_path / 'stage')
    for name in BUILDS:
        _build(tmp_path / 'mods', name)
    return tmp_path / 'mods'


def _ship(mods, name: str, scripts: dict, when: float = 2e9) -> None:
    """Ship `scripts` ({name: text}) as plugin `name`'s hotfix."""
    out = mods.parent / 'out'
    out.mkdir(exist_ok=True)
    for script, text in scripts.items():
        (out / f'{script}.pex').write_text(text)
    script_hotfix.replace_hotfix(mods, mods / BUILDS[name][0] / name, [out / f'{s}.pex' for s in scripts], when)


def _loose(mods) -> dict:
    """{hotfix mod: {script: text}} of the loose scripts in `mods`."""
    found = {m.name: {p.stem: p.read_text() for p in (m / 'Scripts').iterdir()} for m in script_hotfix.hotfix_mods(mods)}
    return {name: scripts for name, scripts in found.items() if scripts}


def test_a_game_hotfix_takes_the_mods_own_versions_along(mods):
    """Mods keep the script they changed (A); B, shipped unchanged, takes the fix."""
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_A': 'fix', 'FALLOUTNV_B': 'fix', 'TES4Polyfill': 'fix'})
    assert _loose(mods) == {'F3NV - Hotfix': {'FALLOUTNV_A': 'fix', 'FALLOUTNV_B': 'fix', 'TES4Polyfill': 'fix'},
                            'Patch Hotfix': {'FALLOUTNV_A': 'patch pex'}, 'More Hotfix': {'FALLOUTNV_A': 'more pex'}}


def test_a_mod_hotfix_stays_out_of_the_games_and_of_its_masters(mods):
    """A mod's fix goes into its own hotfix mod, over the copy kept there; a later mod's version is kept, its
    master's, which loads before it, is not."""
    _ship(mods, 'More.esp', {'FALLOUTNV_A': 'more fix'})
    assert _loose(mods) == {'More Hotfix': {'FALLOUTNV_A': 'more fix'}}
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_A': 'fix'})
    _ship(mods, 'Patch.esm', {'FALLOUTNV_A': 'patch fix'})
    assert _loose(mods) == {'F3NV - Hotfix': {'FALLOUTNV_A': 'fix'}, 'Patch Hotfix': {'FALLOUTNV_A': 'patch fix'},
                            'More Hotfix': {'FALLOUTNV_A': 'more fix'}}
    _ship(mods, 'Patch.esm', {'FALLOUTNV_B': 'patch fix'})
    assert _loose(mods)['Patch Hotfix'] == {'FALLOUTNV_A': 'patch pex', 'FALLOUTNV_B': 'patch fix'}


def test_a_kept_version_hides_a_later_mods_that_undid_the_change(mods):
    """More ships the game's own A again, so Patch's kept copy hides it: it is kept too."""
    _build(mods, 'More.esp', scripts={'FALLOUTNV_A': 'nv'})
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_A': 'fix'})
    assert _loose(mods) == {'F3NV - Hotfix': {'FALLOUTNV_A': 'fix'}, 'Patch Hotfix': {'FALLOUTNV_A': 'patch pex'},
                            'More Hotfix': {'FALLOUTNV_A': 'nv pex'}}


def test_a_dlcs_own_version_outranks_the_games(mods):
    """The game's hotfix leaves out a DLC's own version, not the other way."""
    names = ['FALLOUTNV_A', 'FALLOUTNV_C']
    assert script_versions.outranked(mods, mods / 'NV' / 'FalloutNV.esm', names) == {'FALLOUTNV_C': 'DeadMoney.esm'}
    assert script_versions.outranked(mods, mods / 'DM' / 'DeadMoney.esm', names) == {}


def test_builds_refresh_and_clear_the_kept_versions(mods):
    """A mod's later build replaces its kept copy with its new one; once the game's build holds the fix, the kept
    copies go with it."""
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_A': 'fix'}, 100.0)
    _build(mods, 'Patch.esm', scripts={'FALLOUTNV_A': 'patch two'})
    script_hotfix.clear_built(mods, mods / 'Patch' / 'Patch.esm', 50.0)
    assert _loose(mods) == {'F3NV - Hotfix': {'FALLOUTNV_A': 'fix'}, 'Patch Hotfix': {'FALLOUTNV_A': 'patch two pex'},
                            'More Hotfix': {'FALLOUTNV_A': 'more pex'}}
    script_hotfix.clear_built(mods, mods / 'NV' / 'FalloutNV.esm', 200.0)
    assert _loose(mods) == {}
    assert all(script_hotfix.read_manifest(mod) == {} for mod in script_hotfix.hotfix_mods(mods))


def test_an_older_releases_shared_hotfix_is_read_and_cleared(mods):
    """A mod's scripts an older release shipped into the game's hotfix mod: the game's next fix writes over one, and
    the mod then keeps its own; the mod's next hotfix, or build, clears the rest wherever they are."""
    old = mods.parent / 'old'
    old.mkdir()
    for name in ('FALLOUTNV_A', 'FALLOUTNV_B'):
        (old / f'{name}.pex').write_text('old')
    for folder in ('F3NV - Hotfix', 'By Hand'):
        script_hotfix.install_hotfix(mods / folder, 'Patch.esm', sorted(old.iterdir()), 1.9e9)
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_A': 'fix'})
    assert _loose(mods)['F3NV - Hotfix'] == {'FALLOUTNV_A': 'fix', 'FALLOUTNV_B': 'old'}
    script_hotfix.clear_built(mods, mods / 'Patch' / 'Patch.esm', 1.95e9)
    assert _loose(mods) == {'F3NV - Hotfix': {'FALLOUTNV_A': 'fix'}, 'Patch Hotfix': {'FALLOUTNV_A': 'patch pex'},
                            'More Hotfix': {'FALLOUTNV_A': 'more pex'}}


def test_a_hotfix_an_installed_build_holds_goes_with_the_next(mods):
    """Shipping a hotfix clears another plugin's that its build already holds."""
    script_hotfix.install_hotfix(mods / 'By Hand', 'More.esp', [], 100.0)
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_B': 'fix'})
    assert script_hotfix.read_manifest(mods / 'By Hand') == {}


def test_each_profile_is_told_which_hotfix_mods_to_turn_on_or_move(mods):
    """The last loaded plugin's hotfix mod must be on and above the others; one whose mod is not loaded must be off; a
    profile in order has no line."""
    _ship(mods, 'FalloutNV.esm', {'FALLOUTNV_A': 'fix'})
    order = ('FalloutNV.esm', 'Patch.esm', 'More.esp')
    profiles = {'Game': (order[:1], '+F3NV - Hotfix\n-Patch Hotfix\n'),
                'Good': (order, '+More Hotfix\n+Patch Hotfix\n+F3NV - Hotfix\n'),
                'Moved': (order[:2], '+F3NV - Hotfix\n+Patch Hotfix\n'),
                'Off': (order, '-More Hotfix\n+Patch Hotfix\n+F3NV - Hotfix\n'),
                'Extra': (order[:1], '+Patch Hotfix\n+F3NV - Hotfix\n')}
    for name, (plugins, modlist) in profiles.items():
        folder = mods.parent / 'profiles' / name
        folder.mkdir(parents=True)
        (folder / 'plugins.txt').write_text('# MO2\n' + ''.join(f'*{p}\n' for p in plugins) + 'Off.esp\n')
        (folder / 'modlist.txt').write_text(modlist)
    assert profile_faults(mods) == [
        'MO2 profile Extra: "Patch Hotfix" runs the version of patch.esm, which is not loaded: turn it off (1 scripts)',
        'MO2 profile Moved: move "Patch Hotfix" above "F3NV - Hotfix" (1 scripts)',
        'MO2 profile Off: turn on "More Hotfix" above "Patch Hotfix" (1 scripts)']
