"""fo4_import.app.stages and runner: command lines from settings, what can run, packaging, running."""

import json
import sys
import zipfile
from pathlib import Path

from core import run_log
from fo4_import.app import settings as S
from fo4_import.app import stages as ST
from fo4_import.app.runner import Runner
from fo4_import.pipeline import eta
from fo4_import.spike import facegen


def _settings(tmp_path: Path) -> dict:
    """Settings with every game folder, work and output folders under `tmp_path`."""
    s = S.defaults()
    for game in s['games']:
        (tmp_path / game / 'Data').mkdir(parents=True)
        s['games'][game] = str(tmp_path / game)
    s['work_dir'] = str(tmp_path / 'work')
    s['mod_sources'] = [{'folder': str(tmp_path / 'mods'), 'kind': 'folder_of_mods'}]
    return s


def test_build_arguments_follow_the_choices(tmp_path):
    """The build writes into the output folder, reads the settings' mod sources and scopes as asked."""
    s = _settings(tmp_path)
    s['per_source']['falloutnv']['profile'] = 'look'
    s['per_source']['falloutnv']['replacements'] = {'where': 'custom', 'path': str(tmp_path / 'none.json')}
    cmd = ST.command(s, 'falloutnv', 'build', ST.Scope('region', (1, 2, 3, 4), 6), tmp_path / 'fo4_app.json')
    out = tmp_path / 'work' / 'output' / 'FalloutNV'
    assert cmd[1:3] == ['-m', 'fo4_import.pipeline.run']
    assert cmd[cmd.index('--out') + 1] == str(out / 'FalloutNV.esm') and cmd[cmd.index('--data') + 1] == str(out)
    assert cmd[cmd.index('--region') + 1:cmd.index('--region') + 5] == ['1', '2', '3', '4']
    assert cmd[cmd.index('--profile') + 1] == 'look' and cmd[cmd.index('--workers') + 1] == '6'
    assert cmd[cmd.index('--resources') + 1] == 'balanced'
    assert cmd[cmd.index('--mod-sources') + 1] == str(tmp_path / 'fo4_app.json')
    assert '--replacements' not in cmd and cmd[-1] == 'GSDocMitchellHouse'
    test = ST.command(s, 'falloutnv', 'build', ST.Scope(), tmp_path / 'x.json')
    assert test[test.index('--around') + 1:test.index('--around') + 3] == ['-18', '0']
    whole = ST.command(s, 'falloutnv', 'build', ST.Scope('world'), tmp_path / 'x.json')
    assert whole[whole.index('--world') + 1:whole.index('--whole')] == ['WastelandNV', 'reached']


def test_a_chosen_scripts_folder_is_used(tmp_path):
    """Scripts go to the work folder by default, else to the chosen (an earlier run's) folder."""
    s = _settings(tmp_path)
    build = ST.command(s, 'falloutnv', 'build', ST.Scope(), tmp_path / 'x.json')
    assert build[build.index('--scripts') + 1] == str(tmp_path / 'work' / 'scripts' / 'FalloutNV.esm')
    s['per_source']['falloutnv']['scripts'] = str(tmp_path / 'old')
    build = ST.command(s, 'falloutnv', 'build', ST.Scope(), tmp_path / 'x.json')
    assert build[build.index('--scripts') + 1] == str(tmp_path / 'old')


def test_the_build_converts_scripts_itself():
    """No scripts stage: the build converts --scripts itself."""
    assert 'scripts' not in dict(ST.ORDER) and 'scripts' not in ST.WINDOWS_TOOLS


def test_found_says_what_earlier_runs_left(tmp_path, monkeypatch):
    """The export is done; built plugins are named."""
    s = _settings(tmp_path)
    assert [ST.found(s, 'falloutnv', k) for k, _ in ST.ORDER] == [None] * len(ST.ORDER)
    header = tmp_path / 'work' / 'export' / 'FalloutNV.esm' / '_HEADER.txt'
    header.parent.mkdir(parents=True)
    header.write_text('x')
    assert ST.found(s, 'falloutnv', 'export').done
    ST.plugin_path(s, 'falloutnv').parent.mkdir(parents=True)
    ST.plugin_path(s, 'falloutnv').write_text('x')
    built = ST.found(s, 'falloutnv', 'build')
    assert built.text.startswith('FalloutNV.esm built') and not built.done


def test_a_build_by_an_older_release_is_rebuilt_only_where_it_changed(tmp_path, monkeypatch):
    """Its build stage is done and Rebuild what changed runs, whatever release built it; one whose recorded command
    no longer fits the build converts in full, saying why."""
    s = _settings(tmp_path)
    plugin, export = ST.plugin_path(s, 'falloutnv'), ST.S.export_root(s) / 'FalloutNV.esm'
    plugin.parent.mkdir(parents=True)
    plugin.write_text('x')
    export.mkdir(parents=True)
    ST.build_plan.inputs_path(plugin).parent.mkdir(parents=True)
    ST.stamp_path(plugin).write_text('{"status": "finished", "release": "f3nv-0.2"}', encoding='utf-8')
    record = {'root': '', 'dirs': {}, 'masters': {'paths': {}}, 'argv': ['--export', 'export/FalloutNV.esm', '--out', 'x', '--data', 'y']}
    ST.build_plan.inputs_path(plugin).write_text(json.dumps(record), encoding='utf-8')
    assert ST.found(s, 'falloutnv', 'build').done and ST.unavailable(s, 'falloutnv', 'update') == ''
    record['argv'].append('--gone-option')
    ST.build_plan.inputs_path(plugin).write_text(json.dumps(record), encoding='utf-8')
    assert not ST.found(s, 'falloutnv', 'build').done
    assert '--gone-option' in ST.unavailable(s, 'falloutnv', 'update')


def test_an_add_on_waits_for_its_masters_faces_and_a_build_brings_its_own(tmp_path, monkeypatch):
    """An add-on's build cannot run while a master's faces are from an earlier build; a whole build of a plugin with
    faces runs them after it even when they are not ticked, and old faces are not done."""
    s = _settings(tmp_path)
    ST.addons.add(s, 'falloutnv', 'A.esp')
    game = ST.plugin_path(s, 'falloutnv')
    game.parent.mkdir(parents=True)
    game.write_text('x')
    write = lambda ended: ST.stamp_path(game).write_text(json.dumps({'status': 'finished', 'ended': ended}))
    ST.stamp_path(game).parent.mkdir(parents=True, exist_ok=True)
    write('one')
    facegen.write_faces_stamp(game, 'finished', [], tmp_path)
    assert ST.found(s, 'falloutnv', 'faces').done
    monkeypatch.setattr(ST.eta, 'benchmark', lambda: 1.0)
    keys = [k for k, _, _ in ST.plan(s, 'falloutnv', ['build'], ST.Scope(), tmp_path / 'x.json')]
    assert keys == ['build', 'faces']
    s['per_source']['falloutnv']['target'] = 'A.esp'
    monkeypatch.setattr(ST, 'missing_master', lambda *_: '')
    monkeypatch.setattr(ST, 'master_dirs', lambda *_: [game.parent])
    assert ST.unavailable(s, 'falloutnv', 'build') == ''
    write('two')
    assert 'faces of its master FalloutNV.esm are out of date' in ST.unavailable(s, 'falloutnv', 'build')
    s['per_source']['falloutnv']['target'] = ''
    old = ST.found(s, 'falloutnv', 'faces')
    assert not old.done and old.text.endswith('on an earlier build')


def test_a_build_against_another_copy_of_a_master_is_converted_in_full(tmp_path, monkeypatch):
    """A plugin whose last build read a master other than that master's output now is not rebuilt: the rebuild
    would follow the record to the old copy (f3nv-0.13's exit 7 for every FNV DLC)."""
    s = _settings(tmp_path)
    plugin, now, old = ST.plugin_path(s, 'falloutnv'), tmp_path / 'now' / 'X.esm', tmp_path / 'old' / 'X.esm'
    plugin.parent.mkdir(parents=True)
    plugin.write_text('x')
    monkeypatch.setattr(ST, 'masters', lambda *_: [('X.esm', now)])
    monkeypatch.setattr(ST.build_plan, 'record', lambda _: {})
    monkeypatch.setattr(ST.build_plan, 'masters_of', lambda _: [now])
    assert ST.full_build(s, 'falloutnv') == '' and ST.found(s, 'falloutnv', 'build').done
    monkeypatch.setattr(ST.build_plan, 'masters_of', lambda _: [old])
    assert not ST.found(s, 'falloutnv', 'build').done
    assert ST.unavailable(s, 'falloutnv', 'update', 'win32') == f'built against {old}: convert it in full'


def test_export_reads_the_chosen_game_folder(tmp_path):
    """Export reads the records and archives in the game Data folder."""
    cmd = ST.command(_settings(tmp_path), 'falloutnv', 'export', ST.Scope(), tmp_path / 'x.json')
    assert cmd[1:] == ['-m', 'fo3fnv_export', '--data-dir', str(tmp_path / 'falloutnv' / 'Data'), '-f', 'FalloutNV.esm']


def test_what_cannot_run_says_why(tmp_path):
    """FO3 builds but has no Classic Look; the build runs on any OS; a missing game folder blocks its stages."""
    s = _settings(tmp_path)
    assert ST.unavailable(s, 'falloutnv', 'build', 'win32') == ST.unavailable(s, 'fallout3', 'build', 'win32') == ''
    assert 'New Vegas only' in ST.unavailable(s, 'fallout3', 'classic', 'win32')
    assert ST.unavailable(s, 'fallout3', 'export', 'win32') == ''
    assert ST.unavailable(s, 'falloutnv', 'build', 'linux') == ST.unavailable(s, 'falloutnv', 'helpers', 'linux') == ''
    s['games']['fallout4'] = str(tmp_path / 'missing')
    assert 'Fallout 4' in ST.unavailable(s, 'falloutnv', 'check', 'win32')
    assert 'Fallout 4' in ST.unavailable(s, 'falloutnv', 'fo4edit', 'win32')
    assert ST.unavailable(s, 'falloutnv', 'export', 'win32') == ''


def test_the_next_step_and_each_rows_state_follow_what_is_built(tmp_path, monkeypatch):
    """Without its master the game is not pickable; unbuilt, Convert builds it and an add-on waits on it; built, the
    next step is rebuilding or Finished."""
    s = _settings(tmp_path)
    assert ST.game_problem(s, 'falloutnv') and 'folder on the Setup screen' in ST.next_step(s, 'falloutnv')
    (tmp_path / 'falloutnv' / 'Data' / 'FalloutNV.esm').write_bytes(b'')
    assert ST.game_problem(s, 'falloutnv') == '' and ST.next_step(s, 'falloutnv').startswith('Click Convert to build')
    assert ST.row_state(s, 'falloutnv', '') == 'not built yet'
    assert ST.row_state(s, 'falloutnv', 'DeadMoney.esm') == 'convert FalloutNV.esm first'
    game = ST.plugin_path(s, 'falloutnv')
    game.parent.mkdir(parents=True)
    game.write_bytes(b'')
    monkeypatch.setattr(ST.build_plan, 'record', lambda plugin: {} if plugin == game else None)
    monkeypatch.setattr(ST.build_plan, 'built_release', lambda plugin: 'f3nv-0.9')
    assert ST.row_state(s, 'falloutnv', '').startswith('built ') and 'is built' in ST.next_step(s, 'falloutnv')
    assert ST.row_state(s, 'falloutnv', '').endswith(' with f3nv-0.9')
    assert ST.row_state(s, 'falloutnv', 'DeadMoney.esm') == 'not built yet'


def test_a_build_names_the_release_that_made_it():
    """A tag as itself, a describe past one and an untagged tree as development builds; nothing when unrecorded."""
    made_with = ST.release.made_with
    assert made_with('f3nv-0.9') == ' with f3nv-0.9'
    assert made_with('f3nv-0.6-4-gc5e9b73f') == ', a development build after f3nv-0.6'
    assert made_with('f3nv-dev') == ', a development build' and made_with('') == ''


def test_check_is_the_fast_reference_check_and_fo4edit_is_optional(tmp_path):
    """Check runs fo4_ref_check on any OS; FO4Edit's full check is its own Windows-only stage, unticked by default."""
    s = _settings(tmp_path)
    check = ST.command(s, 'falloutnv', 'check', ST.Scope(), tmp_path / 'x.json')
    fo4edit = ST.command(s, 'falloutnv', 'fo4edit', ST.Scope(), tmp_path / 'x.json')
    assert check[1:3] == ['-m', 'tools.validate.fo4_ref_check'] and fo4edit[1:3] == ['-m', 'tools.validate.fo4_check']
    assert check[3] == str(ST.plugin_path(s, 'falloutnv')) and check[4] == '--plugin-dirs'
    assert ST.unavailable(s, 'falloutnv', 'check', 'linux') == ''
    assert 'Windows' in ST.unavailable(s, 'falloutnv', 'fo4edit', 'linux')
    assert ST.OPTIONAL == {'classic', 'fo4edit'} and [k for k, _ in ST.ORDER][-3:] == ['classic', 'check', 'fo4edit']


def test_rebuild_what_changed_covers_the_target_its_masters_and_the_mods_built_on_it(tmp_path, monkeypatch):
    """The game and three mods are built (C on A, A and B on the game); for target A, build_plan --run gets the
    game, A and C, not B, then D, built on C beside the output but not an add-on; it needs a recorded build of A;
    a recorded build or faces run counts as done."""
    s = _settings(tmp_path)
    for name in ('A.esp', 'B.esp', 'C.esp'):
        ST.addons.add(s, 'falloutnv', name)
    game = ST.plugin_path(s, 'falloutnv')
    mods = {n: ST.addons.default_output(s, 'falloutnv', f'{n}.esp') / f'{n}.esp' for n in 'ABC'}
    masters = {mods['A'].resolve(): [game], mods['B'].resolve(): [game], mods['C'].resolve(): [mods['A']]}
    recorded = {game.resolve(), mods['A'].resolve(), mods['B'].resolve(), mods['C'].resolve()}
    monkeypatch.setattr(ST.build_plan, 'record', lambda p: {} if Path(p).resolve() in recorded else None)
    monkeypatch.setattr(ST.build_plan, 'masters_of', lambda p: masters.get(Path(p).resolve(), []))
    monkeypatch.setattr(ST, 'faces_stamp', lambda p: {'status': 'finished', 'ended': 'then'})
    s['per_source']['falloutnv']['target'] = 'A.esp'
    assert ST.rebuilt(s, 'falloutnv') == [game, mods['A'], mods['C']]
    other = game.parent.parent / 'F3NV - D' / 'D.esp'
    other.parent.mkdir(parents=True)
    other.write_text('x')
    recorded.add(other.resolve())
    masters[other.resolve()] = [mods['C']]
    assert ST.rebuilt(s, 'falloutnv') == [game, mods['A'], mods['C'], other]
    argv = ST.command(s, 'falloutnv', 'update', ST.Scope(), tmp_path / 'x.json')()
    assert argv[1:4] == ['-m', 'fo4_import.pipeline.build_plan', '--run']
    assert argv[4:8] == ['--export-root', str(ST.S.export_root(s)), '--scripts-root',
                         str(ST.S.scripts_dir(s, 'falloutnv').parent)]
    assert argv[8:10] == ['--resources', s['resources']]
    assert argv[10:] == [str(game), str(mods['A']), str(mods['C']), str(other)]
    assert ST.unavailable(s, 'falloutnv', 'update', 'win32') == '' and ST.found(s, 'falloutnv', 'faces').done
    mods['A'].parent.mkdir(parents=True)
    mods['A'].write_text('x')
    assert ST.found(s, 'falloutnv', 'build').done
    recorded.discard(mods['A'].resolve())
    assert 'build it once' in ST.unavailable(s, 'falloutnv', 'update', 'win32')
    assert not ST.found(s, 'falloutnv', 'build').done


def test_zip_output_is_packaged(tmp_path):
    """With zip output the folder is zipped beside itself; with folder output nothing is made."""
    s = _settings(tmp_path)
    out = S.output_dir(s, 'falloutnv')
    out.mkdir(parents=True)
    (out / 'FalloutNV.esm').write_bytes(b'x')
    assert ST.package(s, 'falloutnv') is None
    s['per_source']['falloutnv']['output']['kind'] = 'zip'
    made = ST.package(s, 'falloutnv')
    assert made == out.with_suffix('.zip') and zipfile.ZipFile(made).namelist() == ['FalloutNV.esm']


def test_runner_streams_logs_and_stops_at_a_failure(tmp_path, monkeypatch):
    """Each stage's lines arrive in order and go to one run log named for the plugin, which the stages are told of;
    a failing stage ends the run and its errors become warnings."""
    monkeypatch.setenv(run_log.LOGS_DIR_ENV_VAR, str(tmp_path))
    py = sys.executable
    plan = [('a', 'First', [py, '-c', 'import os; print("one"); print(os.environ["TESCONV_RUN_LOG"] != "")']),
            ('b', 'Second', [py, '-c', 'import sys; print("ERROR: bad"); sys.exit(3)']),
            ('c', 'Third', [py, '-c', 'print("never")'])]
    lines = []
    runner = Runner(plan, name='FalloutNV.esm')
    results = runner.run(lines.append)
    assert [(r.key, r.code) for r in results] == [('a', 0), ('b', 3)]
    assert lines[:3] == ['=== First', 'one', 'True'] and 'never' not in lines
    assert runner.warnings == ['ERROR: bad']
    log = next(tmp_path.glob('run-*-FalloutNV.esm.log')).read_text(encoding='utf-8')
    assert 'ERROR: bad' in log and '=== Second: failed (3)' in log and 'stopped or failed' in log


def test_progress_lines_reach_the_window_but_not_the_run_log(tmp_path, monkeypatch):
    """The stage is told to print progress lines; they go to the window only."""
    monkeypatch.setenv(run_log.LOGS_DIR_ENV_VAR, str(tmp_path))
    code = f'import os; print("{eta.PROGRESS}" + os.environ["{eta.PROGRESS_ENV}"]); print("kept")'
    lines = []
    Runner([('a', 'First', [sys.executable, '-c', code])], name='FalloutNV.esm').run(lines.append)
    assert f'{eta.PROGRESS}1' in lines and 'kept' in lines
    log = next(tmp_path.glob('run-*-FalloutNV.esm.log')).read_text(encoding='utf-8')
    assert 'kept' in log and eta.PROGRESS not in log


def test_the_first_build_on_a_machine_is_preceded_by_its_benchmark(tmp_path, monkeypatch):
    """No benchmark: it runs before the build, into the work folder's output; with one, or with no build, it doesn't."""
    s = _settings(tmp_path)
    monkeypatch.setattr(ST, 'unavailable', lambda *args: '')
    monkeypatch.setattr(ST.eta, 'benchmark_path', lambda: tmp_path / 'work' / 'output' / 'machine_benchmark.json')
    plan = ST.plan(s, 'falloutnv', ['helpers', 'build', 'check'], ST.Scope(), tmp_path / 'x.json')
    assert [key for key, _, _ in plan] == ['helpers', 'benchmark', 'build', 'check']
    argv = plan[1][2]
    assert argv[argv.index('--out') + 1] == str(tmp_path / 'work' / 'output' / 'machine_benchmark.json')
    assert argv[argv.index('--dir') + 1] == str(tmp_path / 'work')
    assert 'benchmark' not in [k for k, _, _ in ST.plan(s, 'falloutnv', ['check'], ST.Scope(), tmp_path / 'x.json')]
    monkeypatch.setattr(ST.eta, 'benchmark', lambda: {'version': 1})
    assert 'benchmark' not in [k for k, _, _ in ST.plan(s, 'falloutnv', ['build'], ST.Scope(), tmp_path / 'x.json')]


def test_the_estimate_reads_the_last_build_else_the_export_else_nothing(tmp_path, monkeypatch):
    """No export and no build: no line; an export: its cold and cached estimate; a finished build's stamp wins."""
    s = _settings(tmp_path)
    export = tmp_path / 'export' / 'FalloutNV.esm'
    monkeypatch.setattr(ST, 'export_dir', lambda settings, source: export)
    assert ST.estimate(s, 'falloutnv') == ''
    export.mkdir(parents=True)
    (export / 'NPC_.txt').write_text('---RECORD_BEGIN---\n' * 50)
    assert 'from its export' in ST.estimate(s, 'falloutnv') and 'cold' in ST.estimate(s, 'falloutnv')
    stamp = ST.stamp_path(ST.plugin_path(s, 'falloutnv'))
    stamp.parent.mkdir(parents=True)
    stamp.write_text('{"status": "finished", "stages": {"people": {"seconds": 1.0}}, "counts": {"NPC_": 5}}')
    assert 'from its last build' in ST.estimate(s, 'falloutnv')


def test_the_texture_packs_stage_converts_the_chosen_packs_for_the_game_and_its_dlc(tmp_path, monkeypatch):
    """Off with no pack chosen or one gone; else the overlay command with the game's packs in order, over the built game
    and DLC, not a converted mod; the same run again is build_plan's, and another pack list the overlay's."""
    s = _settings(tmp_path)
    assert 'no texture pack is chosen' in ST.unavailable(s, 'falloutnv', 'packs')
    packs = [tmp_path / 'one pack', tmp_path / 'two']
    s['texture_packs'] = [{'folder': str(packs[0]), 'games': ['falloutnv', 'fallout3']},
                          {'folder': str(packs[1]), 'games': ['falloutnv']}]
    assert 'the folder is gone' in ST.unavailable(s, 'falloutnv', 'packs')
    for pack in packs:
        (pack / 'textures').mkdir(parents=True)
    assert ST.unavailable(s, 'falloutnv', 'packs') == ST.unavailable(s, 'fallout3', 'packs') == ''
    game, dlc = ST.plugin_path(s, 'falloutnv'), tmp_path / 'DeadMoney.esm'
    monkeypatch.setattr(ST, 'built_plugins', lambda *_: [game, tmp_path / 'Mod.esp', dlc])
    argv = ST.command(s, 'falloutnv', 'packs', ST.Scope(), tmp_path / 'x.json')()
    out = game.parent.parent / 'F3NV FNV - Texture Packs'
    assert argv[1:] == ['-m', 'fo4_import.pipeline.overlay', '--out', str(out), '--name', out.name, '--built', str(game),
                        str(dlc), '--mods', *map(str, packs), '--export-root', str(S.export_root(s)),
                        '--resources', 'balanced']
    monkeypatch.setattr(ST.build_plan, 'record', lambda p: {} if p.stem == out.name else None)
    monkeypatch.setattr(ST.build_plan, 'build_argv', lambda plugin, dirs: argv[3:])
    s['resources'] = 'low'
    esl = str(out / f'{out.name}.esl')
    assert ST.packs_command(s, 'falloutnv')[1:] == ['-m', 'fo4_import.pipeline.build_plan', '--run', '--only', esl,
                                                    '--resources', 'low']
    s['texture_packs'].reverse()
    assert ST.packs_command(s, 'falloutnv')[2] == 'fo4_import.pipeline.overlay'


def test_lod_stage_runs_lod_bake_into_per_game_mod_folder(tmp_path):
    """The lod stage targets F3NV FNV - LOD / F3NV FO3 - LOD, passes --quality and --no-objects when unticked,
    and reports recorded quality in found() and lod_status()."""
    s = _settings(tmp_path)
    s['lod_quality'] = 'ultra'
    assert ST.lod_dir(s, 'falloutnv').name == 'F3NV FNV - LOD'
    assert ST.lod_dir(s, 'fallout3').name == 'F3NV FO3 - LOD'
    assert 'Not baked yet' in ST.lod_status(s, 'falloutnv')
    cmd = ST.command(s, 'falloutnv', 'lod', ST.Scope(), tmp_path / 'x.json')()
    assert cmd[1:3] == ['-m', 'fo4_import.pipeline.lod_bake']
    assert cmd[cmd.index('--out') + 1] == str(ST.lod_dir(s, 'falloutnv'))
    assert cmd[cmd.index('--quality') + 1] == 'ultra' and '--no-objects' not in cmd
    assert str(ST.plugin_path(s, 'falloutnv')) in cmd
    s['lod_objects'] = False
    cmd_no_obj = ST.command(s, 'falloutnv', 'lod', ST.Scope(), tmp_path / 'x.json')()
    assert '--no-objects' in cmd_no_obj and '--terrain-shadows' not in cmd_no_obj
    s['lod_terrain_shadows'] = True
    assert '--terrain-shadows' in ST.command(s, 'falloutnv', 'lod', ST.Scope(), tmp_path / 'x.json')()
    lod_esp = ST.lod_dir(s, 'falloutnv') / ST.LOD_PLUGIN
    lod_esp.parent.mkdir(parents=True)
    lod_esp.write_bytes(b'x')
    ST.stamp_path(lod_esp).parent.mkdir(parents=True, exist_ok=True)
    ST.stamp_path(lod_esp).write_text('{"status": "finished", "quality": "ultra"}', encoding='utf-8')
    assert '(ultra)' in ST.found(s, 'falloutnv', 'lod').text
    assert 'F3NV FNV - LOD' in ST.lod_status(s, 'falloutnv') and '(ultra)' in ST.lod_status(s, 'falloutnv')
    ST.stamp_path(lod_esp).write_text('{"quality": "ultra", "terrain shadows": true}', encoding='utf-8')
    assert '(ultra, terrain shadow maps)' in ST.lod_status(s, 'falloutnv')
