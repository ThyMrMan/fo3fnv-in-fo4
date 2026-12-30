"""Which plugins need a build: code identity, the functions that ran, a build's inputs record and the plan.

See: docs/fork/fo4_plugin_layout.md#which-builds
"""

import concurrent.futures
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.build_resources import SIDE_ENV, machine
from fo4_import.base import ba2_pack
from fo4_import.base import source as SRC
from fo4_import.base.ba2_write import write_general
from fo4_import.base.ledger import ID, Ledger, ledger_path
from fo4_import.base.master_ledgers import MasterLedgers
from fo4_import.base.writer import FO4PluginWriter, pack_fo4_record
from fo4_import.pipeline import build_inputs as BI
from fo4_import.pipeline import build_plan as BP
from fo4_import.pipeline import build_steps as BS
from fo4_import.pipeline import code_identity as CI
from fo4_import.pipeline import master_copies as MC
from fo4_import.pipeline import master_files as MF
from fo4_import.pipeline import mod_dirs as MD
from fo4_import.pipeline import ran_code as RC
from fo4_import.pipeline import stage_timer as ST
from fo4_import.pipeline import work_cache as WC
from fo4_import.pipeline.code_tag import ROOT
from fo4_import.pipeline.first_build import FirstBuild
from fo4_import.spike import script_facts as SF
from record_convert.base.writer import pack_subrecord

MODULE = '''"""A module."""
from {pkg}.other import LIMIT

SCALE = 2
UNUSED = 5


def make():
    """Docstring."""
    return [1, 2]


TABLE = make()


class Point:
    """Fields."""
    x: int = 0


def scaled(v):
    """Scale v."""
    return v * SCALE + LIMIT + len(TABLE) + Point.x


def other(v):
    return v
'''


@pytest.fixture
def package(monkeypatch):
    """A throwaway repo package `temp/ci_<id>` holding `mod.py` (MODULE) and `other.py`; identities fresh."""
    name = f'ci_{uuid.uuid4().hex[:8]}'
    root = ROOT / 'temp' / name
    root.mkdir(parents=True)
    (root / '__init__.py').write_text('', encoding='utf-8')
    (root / 'other.py').write_text('LIMIT = 10\n', encoding='utf-8')
    (root / 'mod.py').write_text(MODULE.format(pkg=f'temp.{name}'), encoding='utf-8')
    monkeypatch.setattr(CI, 'STARTED', time.time() + 3600)
    yield root, f'temp/{name}/mod.py::scaled'
    shutil.rmtree(root)


def _edit(path: Path, old: str, new: str) -> None:
    """Replace `old` with `new` in `path`, its mtime a second on (a same-size edit in one clock tick reads as the
    same file), clearing the identity memo."""
    before = path.stat().st_mtime
    path.write_text(path.read_text(encoding='utf-8').replace(old, new), encoding='utf-8')
    os.utime(path, (before + 1, before + 1))
    CI.identity.cache_clear()


@pytest.mark.parametrize('old, new, moves', [
    ('"""Scale v."""', '"""Scale the value v."""', False),
    ('UNUSED = 5', 'UNUSED = 6', False),
    ('    return v\n', '    return v + 1\n', False),
    ('return v * SCALE', 'return v * SCALE * 1', True),
    ('SCALE = 2', 'SCALE = 3', True),
    ('x: int = 0', 'x: int = 1', True),
    ('return [1, 2]', 'return [1, 2, 3]', True),
])
def test_identity_moves_only_with_what_the_function_reads(package, old, new, moves):
    """A docstring, an unread constant or another function leave `scaled`'s identity; its body, a constant, class
    or import-time call it reads move it."""
    root, key = package
    before = CI.identity(key)
    _edit(root / 'mod.py', old, new)
    assert before is not None and (CI.identity(key) != before) == moves


def test_identity_follows_an_imported_constant(package):
    """`from .other import LIMIT`: editing LIMIT in the other module moves `scaled`'s identity."""
    root, key = package
    before = CI.identity(key)
    _edit(root / 'other.py', 'LIMIT = 10', 'LIMIT = 11')
    assert CI.identity(key) != before and CI.changed({key: before}) == key


def test_identity_is_unknown_after_an_edit_during_the_run(package, monkeypatch):
    """A file edited after this process started is not the code running: no identity, so nothing is kept."""
    root, key = package
    monkeypatch.setattr(CI, 'STARTED', time.time() - 3600)
    CI.identity.cache_clear()
    assert CI.identity(key) is None


def test_the_plan_reads_code_edited_after_it_started(package, monkeypatch):
    """The build plan runs none of the code it checks: a file edited after it started (a peer's edit during a
    multi-plugin --run) still has an identity, so a plugin built from that code is current, not rebuilt forever."""
    root, key = package
    recorded = CI.identity(key)
    monkeypatch.setattr(CI, 'STARTED', time.time() - 3600)
    CI.identity.cache_clear()
    assert CI.changed({key: recorded}) == key
    CI.rebase()
    assert CI.changed({key: recorded}) is None
    _edit(root / 'other.py', 'LIMIT = 10', 'LIMIT = 11')
    CI.rebase()
    assert CI.changed({key: recorded}) == key


def test_a_cache_entry_is_remade_only_when_code_that_made_it_changes(package, tmp_path, monkeypatch):
    """work_cache.cached keeps the functions that ran making a value: an edit to another function in the same
    module keeps the entry; an edit to a constant the maker read remakes it."""
    root, _ = package
    mod = importlib.import_module(f'temp.{root.name}.mod')
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    made = []
    make = lambda: made.append(1) or mod.scaled(1)
    assert WC.cached('site', 'unused', (b'in',), make) == 2 * 1 + 10 + 2 + 0
    _edit(root / 'mod.py', '    return v\n', '    return v + 1\n')
    WC.cached('site', 'unused', (b'in',), make)
    assert len(made) == 1
    _edit(root / 'mod.py', 'SCALE = 2', 'SCALE = 3')
    WC.cached('site', 'unused', (b'in',), make)
    assert len(made) == 2


def test_identity_is_the_same_in_every_process():
    """Names are walked in sorted order, so a process's string hash seed cannot change which definitions an
    identity takes in (a cell.py method naming many module-level names)."""
    code = ('from fo4_import.pipeline.code_identity import identity; '
            "print(identity('fo4_import/spike/cell.py::CellBuilder.__init__'))")
    seen = {subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True,
                           env={**os.environ, 'PYTHONHASHSEED': seed}).stdout for seed in ('1', '2', '3')}
    assert len(seen) == 1 and 'None' not in seen.pop()


def _helper(v: int) -> int:
    """A repo function for capture()."""
    return v + 1


def test_capture_records_the_repo_functions_that_ran():
    """capture() sees a function that already ran before it (re-armed) and nothing that did not run."""
    _helper(1)
    with RC.capture() as seen:
        _helper(2)
    assert 'tests/test_fo4_build_plan.py::_helper' in seen
    assert 'tests/test_fo4_build_plan.py::test_identity_follows_an_imported_constant' not in seen


@pytest.fixture
def recording(tmp_path, monkeypatch):
    """This process recording into a fresh record (no masters asked, no code run by earlier tests), stopped
    after."""
    monkeypatch.setattr(RC, 'RAN', set())
    RC.start()
    sys.monitoring.restart_events()
    monkeypatch.setattr(BI, '_SEEN', {k: set() for k in BI._SEEN})
    monkeypatch.setattr(BI, '_STATE', {'on': False, 'main': False})
    log = BI.MasterLog()
    for module in (BI, MF, MC, ba2_pack):
        monkeypatch.setattr(module, 'MASTERS', log)
    monkeypatch.setattr(RC, 'PARTS', {})
    monkeypatch.setattr(RC, '_PART', [None])
    monkeypatch.setenv(RC.PART_ENV, '')
    monkeypatch.delenv(BI.ENV, raising=False)
    BI.start(tmp_path / 'record')
    yield tmp_path
    BI._STATE['on'] = False


def _finished(plugin: Path) -> None:
    """Write `plugin` and a finished stamp beside it."""
    plugin.parent.mkdir(parents=True, exist_ok=True)
    if not plugin.exists():
        plugin.write_bytes(b'plugin')
    plugin.with_name(plugin.name + '.build.json').write_text(json.dumps({'status': 'finished'}), encoding='utf-8')


def test_a_build_records_what_it_read_not_what_it_wrote(recording):
    """Read inputs are recorded with their bytes; a file the build wrote and read back is not; editing an input
    makes the plan say build, naming it."""
    source, data = recording / 'source.txt', recording / 'data'
    BI._STATE['on'] = False
    source.write_text('fnv', encoding='utf-8')
    BI._STATE['on'] = True
    data.mkdir()
    (data / 'out.nif').write_text('made', encoding='utf-8')
    source.read_text(encoding='utf-8')
    (data / 'out.nif').read_text(encoding='utf-8')
    _helper(3)
    plugin = data / 'Test.esm'
    _finished(plugin)
    rec = json.loads(BI.write(plugin, data, ['--export', 'x']).read_text(encoding='utf-8'))
    assert BI.norm(source) in rec['files'] and not any(p.startswith(BI.norm(data)) for p in rec['files'])
    assert 'tests/test_fo4_build_plan.py::_helper' in rec['code']
    assert BP.check(plugin) == (BP.CURRENT, '')
    source.write_text('fnv2', encoding='utf-8')
    assert BP.check(plugin) == (BP.BUILD, f'file {BI.norm(source)}')


def test_the_list_of_builds_side_by_side_is_no_input(recording, monkeypatch):
    """A build counts the builds beside it in a folder that changes under it: its record leaves the folder out."""
    beside = recording / 'beside'
    beside.mkdir()
    with BI.aside([beside]):
        (beside / 'one').touch()
    monkeypatch.setenv(SIDE_ENV, str(beside))
    assert machine().builds == 1
    plugin = recording / 'P.esp'
    plugin.write_bytes(b'x')
    rec = json.loads(BI.write(plugin, recording / 'data', []).read_text(encoding='utf-8'))
    assert not [p for p in (*rec['dirs'], *rec['files']) if 'beside' in p]


def _asset_helper(v: int) -> int:
    """A repo function run only in an assets stage."""
    return v * 2


def _pack_stage() -> None:
    """An assets stage running _asset_helper and _helper."""
    _asset_helper(2)
    _helper(2)


def test_a_build_records_the_parts_each_function_ran_in(recording):
    """A function run only in an assets stage is kept under assets; one run before it, in records, under both;
    a change to the first is an assets-only change, to the second a change to both."""
    data = recording / 'data'
    _helper(1)
    ST.timed('pack', RC.ARCHIVES)(_pack_stage)()
    plugin = data / 'Test.esm'
    _finished(plugin)
    rec = json.loads(BI.write(plugin, data, ['--export', 'x']).read_text(encoding='utf-8'))
    parts, asset, both = rec['code_parts'], 'tests/test_fo4_build_plan.py::_asset_helper', \
        'tests/test_fo4_build_plan.py::_helper'
    assert asset in parts[RC.ARCHIVES] and asset not in parts[RC.RECORDS]
    assert both in parts[RC.ARCHIVES] and both in parts[RC.RECORDS]
    assert BP.stale_parts({**rec, 'code': {**rec['code'], asset: 'old'}}) == {RC.ARCHIVES}
    assert BP.stale_parts({**rec, 'code': {**rec['code'], both: 'old'}}) == {RC.ARCHIVES, RC.RECORDS}
    assert BP.stale_parts({'code': {both: 'old'}}) is None


def _worker_helper(v: int) -> int:
    """A repo function run only in a pool worker."""
    return v - 1


def _pool_stage() -> int:
    """An assets stage running _worker_helper in a worker process."""
    with concurrent.futures.ProcessPoolExecutor(1) as pool:
        return pool.submit(_worker_helper, 3).result()


def test_a_pool_worker_records_in_the_part_of_the_stage_that_started_it(recording):
    """A worker started inside an assets stage keeps what it ran under assets alone."""
    assert ST.timed('pool', RC.ARCHIVES)(_pool_stage)() == 2
    plugin = recording / 'data' / 'Test.esm'
    _finished(plugin)
    parts = json.loads(BI.write(plugin, recording / 'data', []).read_text(encoding='utf-8'))['code_parts']
    key = 'tests/test_fo4_build_plan.py::_worker_helper'
    assert key in parts[RC.ARCHIVES] and key not in parts.get(RC.RECORDS, [])


def _mo2(root: Path, modlist: str, junk: str = '') -> None:
    """An MO2 folder at `root` selecting profile `play` (ini plus `junk`)."""
    (root / 'profiles' / 'play').mkdir(parents=True, exist_ok=True)
    (root / 'ModOrganizer.ini').write_text(f'[General]\nselected_profile=@ByteArray(play)\n{junk}', encoding='utf-8')
    (root / 'profiles' / 'play' / 'modlist.txt').write_text(modlist, encoding='utf-8')


def test_mo2_answers_stand_for_its_files(recording, monkeypatch):
    """MO2's ini and mod list are not inputs, the answers read from them are: an ini rewrite or an unrelated mod
    ticked leaves the plugin current; the file moving to a higher-priority mod makes it build.
    See: docs/fork/fo4_mod_builds.md#mo2-answers
    """
    mo2 = recording / 'mo2'
    monkeypatch.setattr(BP.creation_kit, 'MO2', mo2)
    _mo2(mo2, '+A\n')
    for mod in ('A', 'B'):
        (mo2 / 'mods' / mod).mkdir(parents=True)
    (mo2 / 'mods' / 'A' / 'x.txt').write_text('a', encoding='utf-8')
    assert BP.creation_kit.holding(Path('x.txt')) == mo2 / 'mods' / 'A' / 'x.txt'
    plugin = recording / 'data' / 'Test.esm'
    _finished(plugin)
    rec = json.loads(BI.write(plugin, recording / 'data', []).read_text(encoding='utf-8'))
    assert not any('modorganizer.ini' in p or 'modlist.txt' in p for p in rec['files'])
    _mo2(mo2, '+A\n+B\n', junk='[Settings]\ngeometry=changed\n')
    assert BP.check(plugin) == (BP.CURRENT, '')
    (mo2 / 'mods' / 'B' / 'x.txt').write_text('b', encoding='utf-8')
    _mo2(mo2, '+B\n+A\n')
    assert BP.check(plugin) == (BP.BUILD, 'mo2 holding x.txt')


def test_a_plugin_lookup_stands_for_the_mod_sources(recording, monkeypatch):
    """A replacement plugin found through the app's MO2 source is the input, not the settings, ini or mod list: an
    app setting changed, an ini rewrite or an unrelated mod ticked leave the plugin current; the plugin found in
    another mod makes it build.
    See: docs/fork/fo4_mod_builds.md#mo2-answers
    """
    mo2, app = recording / 'mo2', recording / 'fo4_app.json'
    monkeypatch.setattr(MD, 'FALLOUT4_DIR', recording / 'fo4')
    (recording / 'fo4' / 'Data').mkdir(parents=True)
    _mo2(mo2, '+A\n')
    for mod in ('A', 'B'):
        (mo2 / 'mods' / mod).mkdir(parents=True)
    (mo2 / 'mods' / 'A' / 'Guns.esp').write_bytes(b'a')
    source = {'folder': str(mo2), 'kind': 'mo2_profile', 'profile': '', 'enabled': True}
    app.write_text(json.dumps({'mod_sources': [source]}), encoding='utf-8')
    assert MD.find('Guns.esp', MD.plugin_dirs([], app)) == mo2 / 'mods' / 'A' / 'Guns.esp'
    plugin = recording / 'data' / 'Test.esm'
    _finished(plugin)
    rec = json.loads(BI.write(plugin, recording / 'data', []).read_text(encoding='utf-8'))
    assert not any(p.endswith(('modorganizer.ini', 'modlist.txt', 'fo4_app.json')) for p in rec['files'])
    app.write_text(json.dumps({'mod_sources': [source], 'work_dir': 'elsewhere'}), encoding='utf-8')
    _mo2(mo2, '+A\n+B\n', junk='[Settings]\ngeometry=changed\n')
    assert BP.check(plugin) == (BP.CURRENT, '')
    (mo2 / 'mods' / 'B' / 'Guns.esp').write_bytes(b'b')
    _mo2(mo2, '+B\n+A\n')
    verdict, reason = BP.check(plugin)
    assert verdict == BP.BUILD and reason.startswith('plugin found ["Guns.esp"')


def test_the_source_registry_stands_for_its_lookups(recording):
    """A plugin's registry lookups are the input, not sources.json: another plugin's export rewriting the registry
    leaves it current; its own entry moving makes it build; a record listing the registry file ignores it.
    See: docs/fork/fo4_mod_builds.md#mo2-answers
    """
    export, game, dlc = recording / 'export', recording / 'GameData', recording / 'DlcData'
    for folder, name in ((export / 'Game.esm', ''), (game, 'Game.esm'), (dlc, 'Dlc.esm')):
        folder.mkdir(parents=True)
        if name:
            (folder / name).write_bytes(b'')
    registry = export / 'sources.json'

    def listed(*folders):
        """The registry listing `folders` as Data folders."""
        registry.write_text(json.dumps({'version': 2, 'directories': [{'path': str(f)} for f in folders]}), 'utf-8')
        SRC.source_registry._CACHE.clear()

    listed(game)
    assert SRC.source_data(export / 'Game.esm') == game
    plugin = recording / 'data' / 'Test.esm'
    _finished(plugin)
    rec = json.loads(BI.write(plugin, recording / 'data', []).read_text(encoding='utf-8'))
    assert BI.norm(registry) not in rec['files'] and rec['asked'][0][0] == SRC.ASKED
    listed(game, dlc)
    assert BP.check(plugin) == (BP.CURRENT, '')
    assert BP._files({'files': {BI.norm(registry): ['old'], **rec['files']}, 'dirs': {}, 'programs': {}}) is None
    (dlc / 'Game.esm').write_bytes(b'')
    listed(dlc, game)
    verdict, reason = BP.check(plugin)
    assert verdict == BP.BUILD and reason.startswith(SRC.ASKED)


def test_two_plugins_of_one_name_leave_each_other_current(tmp_path, monkeypatch):
    """New Vegas's Goodies.esp and Fallout 3's Goodies.esm save one machine ledger copy: the second build rewriting
    it leaves the first current; another file that changed still makes it build."""
    monkeypatch.setattr(BP, 'MACHINE_DIR', tmp_path / 'Ledgers')
    copy, other = tmp_path / 'Ledgers' / 'Goodies.formids.tsv', tmp_path / 'other.txt'
    copy.parent.mkdir()
    for path in (copy, other):
        path.write_bytes(b'one')
    rec = {'files': {BI.norm(p): BI.stamp(p) for p in (copy, other)}, 'dirs': {}, 'programs': {}}
    copy.write_bytes(b'both games')
    BP.file_stat.cache_clear()
    assert BP._files(rec) is None
    other.write_bytes(b'changed')
    BP.file_stat.cache_clear()
    assert BP._files(rec) == f'file {BI.norm(other)}'


def test_a_child_build_writes_to_the_parents_output_under_pythonw(tmp_path):
    """A pythonw parent whose output is a pipe: a child it starts through call_inherited reaches the pipe."""
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    if not pythonw.is_file():
        pytest.skip('no pythonw.exe beside this Python')
    middle = ('import sys; from core.subprocess_flags import call_inherited; '
              'sys.exit(call_inherited([sys.executable, "-c", "print(\'child line\')"]))')
    done = subprocess.run([str(pythonw), '-c', middle], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert 'child line' in done.stdout and done.returncode == 0


def _plugin(path: Path, masters: list, records: list) -> Path:
    """A plugin at `path` mastering `masters` and holding `records` [(signature, FormID, body)]."""
    writer = FO4PluginWriter(masters=masters, is_esm=True)
    for sig, fid, body in records:
        writer.add_record(sig, pack_fo4_record(sig, fid, 0, body))
    path.parent.mkdir(parents=True, exist_ok=True)
    writer.write(str(path))
    return path


def _game(path: Path, records: list) -> Path:
    """A built game plugin at `path` holding `records` [(signature, FormID, body)]."""
    _plugin(path, ['Fallout4.esm'], records)
    _finished(path)
    return path


def test_master_formids_are_read_in_the_dependent_plugins_numbering(tmp_path):
    """Two DLC each number their own records 02 (after Fallout4 and the game); a mod mastering both reads the
    second's as 03, so asking whether 03000FD0 is held looks at that DLC alone."""
    masters = ['Fallout4.esm', 'Game.esm', 'One.esm', 'Two.esm']
    one = _plugin(tmp_path / 'One.esm', masters[:2], [('FLST', 0x02000FD0, b'a')])
    two = _plugin(tmp_path / 'Two.esm', masters[:2], [('FLST', 0x02000AAA, b'b')])
    held = BP.held((str(one), str(two)), tuple(masters), frozenset())
    assert {0x02000FD0, 0x03000AAA} <= held
    assert 0x03000FD0 not in held and 0x02000AAA not in held


def test_a_masters_answer_is_asked_again_in_that_masters_numbering(tmp_path):
    """The record keeps the numbering the build asked with: the same ledger answers the same, a dropped key does not."""
    path = ledger_path(tmp_path / 'HonestHearts.esm')
    ledger = Ledger(path)
    ledger.put(ID, 'S', '01000800 gun', 0x911)
    ledger.save()
    asks = MasterLedgers({2: ledger}, {2: (0, 2)}, own=3)
    log = {'paths': {'ledger:2': [str(path)]}, 'numbering': asks.numbering(),
           'ledgers': [['S', repr('02000800 gun'), 0x02000911], ['S', repr('01000800 gun'), None]]}
    BP.read_ledger.cache_clear()
    assert BP._ledgers(log, frozenset({0x02000911})) is None
    assert BP._ledgers(log, frozenset()) == "master ledger S '02000800 gun'"


def test_asking_held_for_no_id_is_not_logged(monkeypatch):
    """A master form with no id (None: its ledger lacks the actor) is not held, and the log stays writable."""
    monkeypatch.setattr(BI, 'MASTERS', BI.MasterLog())
    held = BI.Held({0x01000900})
    assert None not in held and 0x01000900 in held
    assert BI.MASTERS.body()['held'] == {'01000900': True}


def _dlc_asks(game: Path, dlc_data: Path) -> Path:
    """A DLC build that asked the game whether it holds 0x01000900 and read record 0x01000901; its plugin."""
    masters = ['Fallout4.esm', game.name]
    held = BI.Held(BP.held((str(game),), tuple(masters), frozenset()))
    BI.MASTERS.cover('plugin', game)
    assert 0x01000900 in held
    body = BP._records([game], {0x01000901: 'FLST'}, masters)[0x01000901]
    BI.MASTERS.records[0x01000901] = body
    plugin = _plugin(dlc_data / 'Dlc.esm', masters, [])
    _finished(plugin)
    BI.write(plugin, dlc_data, [])
    return plugin


def test_a_dlc_is_current_after_a_game_change_it_did_not_read(recording):
    """Rebuilding the game with a new record and another record changed leaves the DLC current; changing the
    record it read, or dropping the one it asked about, makes it build."""
    game = _game(recording / 'game' / 'Game.esm', [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'b'),
                                                   ('FLST', 0x01000902, b'c')])
    dlc = _dlc_asks(game, recording / 'dlc')
    assert BP.check(dlc) == (BP.CURRENT, '')
    _game(game, [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'b'), ('FLST', 0x01000902, b'z'),
                 ('FLST', 0x01000903, b'new')])
    assert BP.check(dlc) == (BP.CURRENT, '')
    _game(game, [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, pack_subrecord('EDID', b'x\0'))])
    assert BP.check(dlc) == (BP.BUILD, 'master record 01000901: Game.esm changed its FLST, which this overrides or '
                                       'read')
    _game(game, [('FLST', 0x01000901, b'b')])
    assert BP.check(dlc)[1] == 'master holds 01000900'


def test_a_dlc_waits_for_a_game_that_needs_a_build(recording):
    """The plan puts the game first; a DLC whose game needs a build waits for it rather than being judged."""
    game = _game(recording / 'game' / 'Game.esm', [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'b')])
    dlc = _dlc_asks(game, recording / 'dlc')
    planned = BP.plan([dlc, game])
    assert [(p.name, verdict) for p, verdict, _ in planned] == [('Game.esm', BP.BUILD), ('Dlc.esm', BP.AFTER)]


def test_a_game_named_alone_brings_the_built_dlc_beside_it_that_read_it(recording):
    """Planning the game alone adds the built DLC in a folder beside it whose build read it, after the game, not a
    built plugin there that did not; once the game is rebuilt with a record the DLC overrides changed, the DLC
    needs a build naming that record and the game."""
    game = _game(recording / 'game' / 'Game.esm', [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'b')])
    dlc = _dlc_asks(game, recording / 'dlc')
    other = _plugin(recording / 'other' / 'Other.esm', ['Fallout4.esm'], [])
    _finished(other)
    BI.MASTERS = BI.MasterLog()
    BI.write(other, recording / 'other', [])
    assert BP.with_dependents([game]) == [game, dlc]
    assert BP.with_dependents([dlc]) == [dlc]
    rows = BP.plan(BP.with_dependents([game]))
    assert [(p.name, verdict) for p, verdict, _ in rows] == [('Game.esm', BP.BUILD), ('Dlc.esm', BP.AFTER)]
    assert rows[1][2].startswith('Game.esm builds first')
    _game(game, [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'changed')])
    assert BP.check(dlc) == (BP.BUILD, 'master record 01000901: Game.esm changed its FLST, which this overrides or '
                                       'read')


def _first(plugin: Path, *masters: Path, problem: str = '') -> dict:
    """{`plugin`: its first build over `masters`}."""
    return {plugin: FirstBuild(('py', plugin.name), plugin.parent, masters, problem)}


def test_the_plan_lists_new_mods_after_their_masters(recording):
    """A new mod names its folder and the masters building before it, stale or new; one that cannot be built is left
    out with why, and the one reading it."""
    game = _game(recording / 'game' / 'Game.esm', [])
    one, two, lost, on_lost = (recording / name / f'{name}.esp' for name in ('one', 'two', 'lost', 'on_lost'))
    new = {**_first(two, game, one), **_first(on_lost, game, lost), **_first(lost, game, problem='no export'),
           **_first(one, game)}
    said = BP.lines(BP.plan([game, *new], new))
    assert said[0].startswith('Game.esm: build') and set(said[1:]) == {
        'one.esp: new (first build, into one, after Game.esm)',
        'two.esp: new (first build, into two, after Game.esm, one.esp)',
        'lost.esp: left out (no export)', 'on_lost.esp: left out (its master lost.esp is left out)'}
    assert said.index('one.esp: new (first build, into one, after Game.esm)') < next(
        i for i, line in enumerate(said) if line.startswith('two.esp'))


def test_new_mods_bring_their_built_masters(recording):
    """A mod's built masters are planned though not named, and what reads them unless --only; a named mod that has a
    finished build is planned as built."""
    game = _game(recording / 'game' / 'Game.esm', [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'b')])
    dlc, mod = _dlc_asks(game, recording / 'dlc'), recording / 'mod' / 'Mod.esp'
    found = _first(mod, game, recording / 'none' / 'None.esm')
    assert BP.with_new([], found, True) == ([game, mod], found)
    assert BP.with_new([], found, False) == ([game, mod, dlc], found)
    assert BP.with_new([game], {dlc: None}, True) == ([game, dlc], {})


@pytest.mark.parametrize('argv, plugins, new', [
    (['--run', 'A.esm', 'B.esm', '--new', 'My Mod', 'x'], ['A.esm', 'B.esm'], ['My Mod', 'x']),
    (['A.esm', '--new', 'x', '--run'], ['A.esm'], ['x']), (['--run', '--new', 'x'], [], ['x']),
    (['--run', 'A.esm'], ['A.esm'], []), (['--new', 'x', '--run', 'A.esm'], ['A.esm'], ['x'])])
def test_the_command_line_takes_built_plugins_and_new_mods(argv, plugins, new):
    """Built plugins and --new mods, in either order, either alone."""
    args = BP.parser().parse_args(argv)
    assert (list(map(str, args.plugins)), args.new) == (plugins, new)


def test_the_git_a_build_ran_is_no_input(recording):
    """git labels a build: a new record leaves it out, and an old one naming another git, by name or path, is
    current; a changed program that makes something still builds."""
    subprocess.run(['git', '--version'], capture_output=True)
    subprocess.run([sys.executable, '-c', ''])
    plugin = recording / 'data' / 'Test.esm'
    _finished(plugin)
    path = BI.write(plugin, recording / 'data', [])
    rec = json.loads(path.read_text(encoding='utf-8'))
    assert list(rec['programs']) == [sys.executable]
    old = [46480, 1, 'another git']
    for changed, verdict in (({'git': old, 'C:\\Git\\mingw64\\bin\\GIT.exe': old, 'taskkill': None}, (BP.CURRENT, '')),
                             ({sys.executable: old}, (BP.BUILD, f'program {sys.executable}'))):
        path.write_text(json.dumps({**rec, 'programs': {**rec['programs'], **changed}}), encoding='utf-8')
        os.utime(path, (len(changed), len(changed)))
        assert BP.check(plugin) == verdict


def test_a_plan_keeps_nothing_of_what_it_read(tmp_path, monkeypatch):
    """After plan() and check(), even one that fails, no record, walk, ledger or stat stays: the planner waits beside
    the builds."""
    memos = BP._inputs, BP.built_walk, BP.held, BP.read_ledger, BP.file_stat

    def judged(plugin):
        """Read something, then answer or fail."""
        BP.file_stat(str(plugin))
        if plugin.name == 'Bad.esm':
            raise ValueError('unreadable')
        return BP.CURRENT, ''
    monkeypatch.setattr(BP, 'verdict', judged)
    assert BP.lines(BP.plan([tmp_path / 'A.esm'])) == ['A.esm: current']
    assert not any(memo.cache_info().currsize for memo in memos)
    for ask in (lambda p: BP.plan([p]), BP.check):
        with pytest.raises(ValueError):
            ask(tmp_path / 'Bad.esm')
        assert not any(memo.cache_info().currsize for memo in memos)


def test_other_plugins_script_lists_stay_out_of_the_record(monkeypatch, tmp_path):
    """Script conversion leaves the shared scripts folder and every plugin's owned list beside it out of the record,
    so a DLC's script build never makes its game look changed."""
    scripts = tmp_path / 'fo4_scripts' / 'Game.esm'
    scripts.mkdir(parents=True)
    (scripts.parent / 'Dlc.esm.owned.txt').write_text('DlcScript\n')
    left = []
    monkeypatch.setattr(BS, 'leave_out', lambda paths: left.extend(paths))
    monkeypatch.setattr(BS.subprocess, 'run', lambda *_, **__: subprocess.CompletedProcess([], 0, '', ''))
    BS.convert_scripts(tmp_path / 'export', scripts)
    assert set(left) == {scripts.parent, scripts.parent / 'Dlc.esm.owned.txt'}


def test_a_stamp_command_keeps_paths_with_spaces(tmp_path):
    """A stamp's space-joined command splits back into its arguments, a mod folder's spaces kept in one path."""
    mod = tmp_path / 'F3NV - Old World Blues'
    mod.mkdir()
    (mod / 'OldWorldBlues.esm').write_bytes(b'')
    argv = BP.stamp_argv(f'fo4_import.pipeline.run --export export/X.esm --out {mod}/OldWorldBlues.esm --data {mod} '
                         f'--world WastelandNV NVDLC03BigMT --replacements replacements/falloutnv.json Cell01')
    assert argv[argv.index('--out') + 1] == f'{mod}/OldWorldBlues.esm'
    assert argv[argv.index('--data') + 1] == str(mod)
    assert argv[-3:] == ['--replacements', 'replacements/falloutnv.json', 'Cell01']


def test_a_rebuild_writes_the_plugin_in_its_own_folder(tmp_path):
    """A command recorded for a scratch build is rebuilt into the plugin's own folder, its masters from `dirs`."""
    plugin, game = tmp_path / 'Mod' / 'Dlc.esm', tmp_path / 'Game'
    argv = ['--export', 'export/Dlc.esm', '--out', 'temp/scratch/Dlc.esm', '--data', 'temp/scratch',
            '--plugin-dirs', 'temp/profile_data', '--no-test-cell']
    assert BP.retarget(argv, plugin, [game]) == ['--out', str(plugin), '--data', str(plugin.parent), '--plugin-dirs',
                                                 str(game), '--export', 'export/Dlc.esm', '--no-test-cell']


def test_a_plugin_rebuilt_alone_reads_its_masters_where_its_last_build_did(tmp_path, monkeypatch):
    """A master outside the planned folders comes from the folder the record names, also after a stopped build; a
    planned one, one that is gone and a scratch copy do not."""
    plugin = _plugin(tmp_path / 'Mod' / 'Mod.esp', ['Fallout4.esm', 'Game.esm', 'Dlc.esm'], [])
    game, dlc, moved = (_plugin(tmp_path / name, ['Fallout4.esm'], [])
                        for name in ('Game/Game.esm', 'Dlc/Dlc.esm', 'New/Dlc.esm'))
    scratch = _plugin(tmp_path / 'temp' / 'Old.esm', ['Fallout4.esm'], [])
    monkeypatch.setattr(BP, 'SCRATCH', (tmp_path / 'temp',))
    read = [str(p) for p in (game, dlc, scratch, tmp_path / 'Gone' / 'Gone.esm')]
    record = {'root': str(BP.ROOT), 'argv': ['--out', str(plugin), '--no-test-cell'], 'masters': {'paths': {'plugin': read}}}
    BP.inputs_path(plugin).parent.mkdir(parents=True, exist_ok=True)
    BP.inputs_path(plugin).write_text(json.dumps(record), encoding='utf-8')
    BP.stamp_path(plugin).write_text(json.dumps({'command': BP.RUN, 'argv': ['--out', 'x'], 'status': 'failed'}))

    def dirs(planned: list) -> list:
        """The --plugin-dirs of the next build."""
        argv = BP.build_argv(plugin, planned)
        return argv[argv.index('--plugin-dirs') + 1:argv.index('--no-test-cell')]
    assert dirs([]) == [str(game.parent), str(dlc.parent)]
    assert dirs([moved.parent]) == [str(moved.parent), str(game.parent)]


def test_a_rebuild_from_the_app_reads_the_apps_own_export_and_scripts(tmp_path):
    """A build recorded elsewhere (relative paths from a checkout) is rebuilt from the roots given: same names."""
    work = tmp_path / 'F3NV Work'
    argv = ['--out', 'x.esm', '--export', 'export/Anchorage.esm', '--scripts', 'temp/fo4_scripts/Anchorage.esm',
            '--world', 'Wasteland']
    roots = {'--export': str(work / 'export'), '--scripts': str(work / 'scripts')}
    assert BP.rooted(argv, roots) == ['--out', 'x.esm', '--export', str(work / 'export' / 'Anchorage.esm'),
                                      '--scripts', str(work / 'scripts' / 'Anchorage.esm'), '--world', 'Wasteland']
    assert BP.rooted(argv, {'--export': None}) == argv


def test_a_record_from_a_moved_app_folder_reads_its_paths_in_this_one(tmp_path):
    """Paths inside the app folder a record names (its root, else its listed fo4_import's folder) move into this
    one; paths elsewhere stay."""
    old = str(tmp_path / 'f3nv-0.2')
    rec = {'argv': ['--export', old + '\\export\\FalloutNV.esm', '--data', 'D:\\Mods\\Out'],
           'files': {os.path.normcase(old + '\\fo4_import\\data\\x.json'): [1, 2, None]},
           'dirs': {os.path.normcase(old + '\\fo4_import'): 'a', 'c:\\py': 'b'}, 'programs': {}, 'natives': {}}
    moved = BP.here(rec)
    assert moved['argv'] == ['--export', str(ROOT) + '\\export\\FalloutNV.esm', '--data', 'D:\\Mods\\Out']
    assert set(moved['dirs']) == {str(ROOT) + '\\fo4_import', 'c:\\py'} and moved['root'] == str(ROOT)
    assert list(moved['files']) == [str(ROOT) + '\\fo4_import\\data\\x.json']
    assert BP.here({**rec, 'root': str(ROOT)})['argv'] == rec['argv']


def test_the_release_that_built_a_plugin_never_decides(recording):
    """A plugin whose stamp names an old release, or none, is current while its record is; nothing refuses it."""
    game = _game(recording / 'game' / 'Game.esm', [('FLST', 0x01000900, b'a'), ('FLST', 0x01000901, b'b')])
    dlc = _dlc_asks(game, recording / 'dlc')
    stamp = json.loads(BS.stamp_path(dlc).read_text(encoding='utf-8'))
    for made in ('f3nv-0.1', 'f3nv-99.0', ''):
        BS.stamp_path(dlc).write_text(json.dumps({**stamp, 'release': made}), encoding='utf-8')
        assert BP.check(dlc) == (BP.CURRENT, '')


def test_a_run_refuses_first_what_it_cannot_repeat(tmp_path, monkeypatch, capsys):
    """An option the build no longer takes, a gone export or no record stops the run before any plugin builds, each
    named; a command that fits, its export there, is not refused."""
    monkeypatch.setattr(BP, 'Round', lambda *_: pytest.fail('started'))
    plugins, export = {}, tmp_path / 'exports' / 'X.esm'
    export.mkdir(parents=True)
    for name, argv in (('Good.esm', ['--export', str(export)]), ('Flag.esm', ['--export', str(export), '--gone', '1']),
                       ('Export.esm', ['--export', str(tmp_path / 'gone')]), ('Old.esm', None)):
        plugins[name] = tmp_path / name[:-4] / name
        plugins[name].parent.mkdir()
        _plugin(plugins[name], ['Fallout4.esm'], [])
        if argv:
            BS.write_stamp(plugins[name], 'finished', time.time(), {'command': 'fo4_import.pipeline.run', 'argv': argv})
    assert BP.unrepeatable(plugins['Good.esm']) == ''
    assert BP.run(list(plugins.values())) == BP.UNREPEATABLE
    said = capsys.readouterr().out
    assert 'Good.esm' not in said and '--gone' in said and 'its --export' in said and 'nothing records' in said


def test_a_master_folders_answers_stand_for_its_archives(recording):
    """A DLC that left a clip to the game's archive, kept its own version of another, read a file and compiled against
    a script stays current when the game's archive is packed again with a new file; a changed answer names the file."""
    game, dlc, made = recording / 'game', recording / 'dlc', recording / 'made'
    plugin = _game(game / 'Game.esm', [('FLST', 0x01000900, b'a')])

    def pack(**files):
        """The game's Main archive holding `files` (stem: bytes)."""
        BI._STATE['on'] = False
        out = {}
        for stem, data in files.items():
            rel = f'Scripts/{stem}.pex' if stem == 'S' else f'Meshes/{stem}.hkx'
            out[rel] = made / stem
            out[rel].parent.mkdir(exist_ok=True)
            out[rel].write_bytes(data)
        write_general(out, game / 'Game - Main.ba2')
        BI._STATE['on'] = True
    was = dict(same=b'clip', other=b'game', read=b'text', S=b'pex')
    pack(**was)
    BP.fresh_reads()
    MF.register([game])
    for stem, data in (('same', b'clip'), ('other', b'mine'), ('own', b'own')):
        (dlc / 'Meshes').mkdir(parents=True, exist_ok=True)
        (dlc / 'Meshes' / f'{stem}.hkx').write_bytes(data)
    assert MC.drop_loose(dlc, [game]) == 1
    assert ba2_pack.data_file(game, 'Meshes/read.hkx') == b'text'
    assert ba2_pack.data_file(game, 'Meshes/none.hkx') is None
    BI.MASTERS.compiled = {'folders': [str(game)], 'names': MF.compiled(['S', 'T'], [game])}
    dlc_plugin = _dlc_asks_nothing(plugin, dlc)
    kept = json.loads(BI.inputs_path(dlc_plugin).read_text(encoding='utf-8'))
    assert not [f for f in kept['files'] if f.endswith('.ba2')] and BP.check(dlc_plugin) == (BP.CURRENT, '')
    pack(**was, new=b'unrelated')
    assert BP.check(dlc_plugin) == (BP.CURRENT, '')
    for change, named in ((dict(same=b'CLIP'), 'master file meshes/same.hkx'), (dict(other=b'mine'), 'master file meshes/other.hkx'),
                          (dict(own=b'now'), 'master file meshes/own.hkx'), (dict(read=b'TEXT'), 'master file Meshes/read.hkx'),
                          (dict(none=b'now'), 'master file Meshes/none.hkx'), (dict(T=b'x'), '')):
        pack(**{**was, **change})
        assert BP.check(dlc_plugin) == ((BP.BUILD, named) if named else (BP.CURRENT, ''))
    pack(**{k: v for k, v in was.items() if k != 'S'})
    assert BP.check(dlc_plugin) == (BP.BUILD, 'master compiled script S')


def test_a_rebuilt_masters_folders_are_no_input(recording):
    """The game built again (its process records renamed, a new loose file, a new folder) leaves a DLC that listed
    its data folder current; a folder of no master still counts."""
    game, own = recording / 'game', recording / 'sources'
    BI._STATE['on'] = False
    plugin = _game(game / 'Game.esm', [])
    for folder, name in ((game / 'Game.esm.record', '100.json'), (game / 'Meshes', 'a.nif'), (own, 'one.txt')):
        folder.mkdir()
        (folder / name).write_text('x', encoding='utf-8')
    BI._STATE['on'] = True
    BP.fresh_reads()
    MF.register([game])
    os.listdir(own)
    dlc = _dlc_asks_nothing(plugin, recording / 'dlc')
    listed = json.loads(BI.inputs_path(dlc).read_text(encoding='utf-8'))['dirs']
    assert BI.norm(own) in listed and not [d for d in listed if d.startswith(BI.norm(game))]
    (game / 'Game.esm.record' / '100.json').rename(game / 'Game.esm.record' / '200.json')
    (game / 'Meshes' / 'b.nif').write_text('x', encoding='utf-8')
    (game / 'Sound').mkdir()
    assert BP.check(dlc) == (BP.CURRENT, '')
    (own / 'two.txt').write_text('x', encoding='utf-8')
    assert BP.check(dlc) == (BP.BUILD, f'folder {BI.norm(own)}')


def test_bulk_reads_of_a_masters_scripts_are_one_answer(recording, monkeypatch):
    """The scan of the game's scripts keeps their facts, not each file: a silent script changed or added leaves the
    DLC current, one saying another topic or starting a quest makes it build; one read for itself is an input."""
    monkeypatch.setattr(SF, 'STAGE', recording / 'memo')
    own, game = recording / 'scripts' / 'Dlc.esm', recording / 'scripts' / 'Game.esm'

    def write(name: str, text: str) -> None:
        """A converted game script, its time moved on."""
        BI._STATE['on'] = False
        game.mkdir(parents=True, exist_ok=True)
        own.mkdir(exist_ok=True)
        (game / f'{name}.psc').write_text(text, encoding='utf-8')
        os.utime(game / f'{name}.psc', ns=(len(text) * 10 ** 9,) * 2)
        BI._STATE['on'] = True
        BP.fresh_reads()
    write('Talker', 'ScriptName Talker\nTES4Polyfill.SayWhenFree(a, Tour, None)')
    write('Silent', 'ScriptName Silent')
    write('Read', 'ScriptName Read')
    found = SF.script_facts(SF.Layered((own, game)))
    assert found['talker'].said == ['tour'] and not [f for f in BI._SEEN['reads'] if f.endswith('.psc')]
    (game / 'Read.psc').read_text(encoding='utf-8')
    dlc = _dlc_asks_nothing(_game(recording / 'game' / 'Game.esm', []), recording / 'dlc')
    kept = json.loads(BI.inputs_path(dlc).read_text(encoding='utf-8'))
    assert [Path(f).name for f in kept['files'] if f.endswith('.psc')] == ['read.psc']
    write('Silent', 'ScriptName Silent\n; edited')
    write('New', 'ScriptName New')
    assert BP.check(dlc) == (BP.CURRENT, '')
    write('Silent', 'ScriptName Silent\nTES4Polyfill.SayWhenFree(a, Other, None)')
    assert BP.check(dlc) == (BP.BUILD, f'{SF.SAID} {game}')
    write('Silent', 'ScriptName Silent\n; edited again')
    assert BP.check(dlc) == (BP.CURRENT, '')
    write('Silent', 'ScriptName Silent\nVMS01.SetStage(10)')
    assert BP.check(dlc) == (BP.BUILD, f'{SF.SAID} {game}')


def test_a_masters_scripts_are_opened_once(recording, monkeypatch):
    """A second build takes the game's scripts from the summary, opening only one changed since; the own scripts are
    each read again, as inputs; an own script stands in for the game's of the same name."""
    opened, read = [], SF._read
    monkeypatch.setattr(SF, 'STAGE', recording / 'memo')
    monkeypatch.setattr(SF, '_read', lambda path: opened.append(path.stem) or read(path))
    own, game = recording / 'scripts' / 'Dlc.esm', recording / 'scripts' / 'Game.esm'
    for folder, name, topic in ((own, 'Both', 'Mine'), (game, 'Both', 'Theirs'), (game, 'Other', 'Tour')):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f'{name}.psc').write_text(f'TES4Polyfill.SayWhenFree(a, {topic}, None)', encoding='utf-8')
    folders = SF.Layered((own, game))
    first = SF.script_facts(folders)
    assert sorted(opened) == ['Both', 'Both', 'Other'] and first['both'].said == ['mine']
    opened.clear()
    (game / 'Other.psc').write_text('VMS01.Start()', encoding='utf-8')
    assert SF.script_facts(folders)['other'].starts == ['VMS01'] and sorted(opened) == ['Both', 'Other']
    assert not SF.script_facts(None)


def test_a_folder_python_searched_for_modules_is_no_input(recording, monkeypatch):
    """An import's folder scan is left out, so a new source file there makes nothing build; the same folder listed
    by the build itself is an input."""
    folder = recording / 'package'
    folder.mkdir()
    monkeypatch.syspath_prepend(str(folder))
    importlib.invalidate_caches()
    assert importlib.util.find_spec('f3nv_no_such_module') is None
    assert BI.norm(folder) not in BI._SEEN['dirs']
    os.listdir(folder)
    assert BI.norm(folder) in BI._SEEN['dirs']


def _dlc_asks_nothing(game: Path, dlc_data: Path) -> Path:
    """A finished DLC build recorded with the master questions logged so far; its plugin."""
    BI.MASTERS.cover('plugin', game)
    plugin = _plugin(dlc_data / 'Dlc.esm', ['Fallout4.esm', game.name], [])
    _finished(plugin)
    BI.write(plugin, dlc_data, [])
    return plugin


def test_a_mesh_a_master_finished_otherwise_makes_a_dlc_build(recording):
    """The marks of the meshes asked about decide, not the master's whole mesh list."""
    game, dlc = recording / 'game', recording / 'dlc'
    plugin = _game(game / 'Game.esm', [('FLST', 0x01000900, b'a')])
    marks = MF.meshes_file(plugin)

    def write(**rows):
        """The game's finished-mesh record."""
        BI._STATE['on'] = False
        marks.parent.mkdir(exist_ok=True)
        marks.write_text(json.dumps({f'meshes/{k}.nif': [v, True] for k, v in rows.items()}), encoding='utf-8')
        os.utime(marks, ns=(len(str(rows)) * 10 ** 9,) * 2)
        BI._STATE['on'] = True
    write(a='1')
    BP.fresh_reads()
    MF.register([game])
    asked = [dlc / 'Meshes' / 'A.nif', dlc / 'Meshes' / 'B.nif']
    assert len(MC.theirs(SimpleNamespace(data_dir=dlc, built=[plugin]), asked)) == 1
    dlc_plugin = _dlc_asks_nothing(plugin, dlc)
    write(a='1', unasked='22')
    assert BP.check(dlc_plugin) == (BP.CURRENT, '')
    write(a='1', b='333333')
    assert BP.check(dlc_plugin) == (BP.BUILD, 'master mesh meshes/b.nif')


@pytest.mark.parametrize('executable, args, program', [
    (None, '"C:\\Program Files\\Tool\\Caprica.exe" -o out', 'C:\\Program Files\\Tool\\Caprica.exe'),
    (None, 'cmd /c echo hi', 'cmd'),
    (None, ['Archive2.exe', 'x'], 'Archive2.exe'),
    ('C:\\py.exe', 'ignored', 'C:\\py.exe'),
])
def test_a_popen_names_its_program(executable, args, program):
    """A Popen's program: executable, else first item or command-line token."""
    assert BI._program(executable, args) == program


class _Annotated:
    """A class with an annotation: Python 3.14 runs its generated __annotate__ when the annotations are read."""
    size: int = 0


def test_generated_annotate_functions_are_not_recorded():
    """A generated __annotate__ (no source of its own) is not recorded."""
    with RC.capture() as seen:
        _Annotated.__annotations__
    assert not any(k.endswith('__annotate__') for k in seen)


def test_the_recording_itself_is_not_recorded():
    """The audit hook runs inside every capture; its file is left out, so editing it keeps every cache entry."""
    with RC.capture() as seen:
        BI._audit('open', ('x', 'r', 0))
        _helper(4)
    assert not any(k.startswith('fo4_import/pipeline/build_inputs.py') for k in seen) and seen


def test_a_builds_script_folders_are_its_own_then_the_last_loaded_masters_first(tmp_path):
    """Of two masters the later one's folder comes first."""
    from fo4_import.spike.build_finish import script_folders
    folders = script_folders(tmp_path / 'Mod.esp', [tmp_path / 'data' / 'Base.esm', tmp_path / 'data' / 'Dlc.esm'])
    assert folders == [tmp_path / 'Mod.esp', tmp_path / 'Dlc.esm', tmp_path / 'Base.esm']


def test_master_scripts_follow_the_names_a_script_uses(tmp_path):
    """A DLC script naming a master script reaches it and what that one names; an unnamed one stays out."""
    master, own = tmp_path / 'master', tmp_path / 'own'
    master.mkdir()
    own.mkdir()
    (master / 'F3NV_Base.psc').write_text('ScriptName F3NV_Base extends Quest', encoding='utf-8')
    (master / 'F3NV_Packages.psc').write_text('ScriptName F3NV_Packages extends F3NV_Base', encoding='utf-8')
    (master / 'F3NV_Other.psc').write_text('ScriptName F3NV_Other', encoding='utf-8')
    (own / 'Dlc.psc').write_text('F3NV_Packages Property P Auto', encoding='utf-8')
    found = BI.master_scripts([own / 'Dlc.psc'], (master,))
    assert [p.name for p in found] == ['F3NV_Base.psc', 'F3NV_Packages.psc']


def _overlay_setup(tmp_path: Path) -> tuple:
    """Two built masters in folders with spaces, an old and a new copy of each, two replacer mods, and an overlay ESL
    whose stamp holds the old space-joined command (no argv, no inputs record): (esl, old masters, new masters,
    mods)."""
    old, new = tmp_path / 'old mods', tmp_path / 'mods'
    olds, news = [], []
    for mod, name in (('F3NV - Fallout New Vegas', 'FalloutNV.esm'), ('F3NV - Dead Money', 'DeadMoney.esm')):
        for root, out in ((old, olds), (new, news)):
            (root / mod).mkdir(parents=True, exist_ok=True)
            (root / mod / name).write_bytes(b'')
            out.append(root / mod / name)
    mods = [tmp_path / 'FNV Texture Upscale Project (NVTUP) 2.0', tmp_path / 'New Vegas Mesh Improvement Mod 1.14 2026']
    for mod in mods:
        mod.mkdir()
    folder = new / 'F3NV - NVTUP and NVMIM'
    folder.mkdir()
    (old / 'F3NV - NVTUP and NVMIM').mkdir()
    esl = folder / 'F3NV - NVTUP and NVMIM.esl'
    FO4PluginWriter(masters=['FalloutNV.esm', 'DeadMoney.esm'], is_esm=False, is_esl=True).write(str(esl))
    command = (f'fo4_import.pipeline.overlay --out {old / "F3NV - NVTUP and NVMIM"} --name F3NV - NVTUP and NVMIM '
               f'--built {" ".join(map(str, olds))} --mods {" ".join(map(str, mods))}')
    BS.write_stamp(esl, 'finished', time.time(), {'command': command})
    return esl, olds, news, mods


def test_an_overlay_command_splits_back_with_its_spaces(tmp_path):
    """An overlay's old stamp command: --out one path, --built and --mods several (each the longest existing path),
    --name every word up to the next flag."""
    esl, olds, _, mods = _overlay_setup(tmp_path)
    command = json.loads(BS.stamp_path(esl).read_text(encoding='utf-8'))['command']
    assert BP.stamp_argv(command) == ['--out', str(tmp_path / 'old mods' / 'F3NV - NVTUP and NVMIM'),
                                      '--name', 'F3NV - NVTUP and NVMIM', '--built', *map(str, olds),
                                      '--mods', *map(str, mods)]


def test_an_overlay_is_replayed_by_overlay_on_the_planned_masters(tmp_path):
    """The NVTUP overlay is rebuilt by pipeline.overlay (not run, which wanted --export), into its own folder, over
    the planned masters' current copies."""
    esl, _, news, mods = _overlay_setup(tmp_path)
    command, = BP.rebuild_commands(esl, [p.parent for p in news])
    assert command[1:3] == ['-m', BP.OVERLAY]
    assert command[3:] == ['--out', str(esl.parent), '--name', 'F3NV - NVTUP and NVMIM', '--built',
                           *map(str, news), '--mods', *map(str, mods)]


def test_an_unknown_build_module_is_not_replayed(tmp_path, monkeypatch):
    """A stamp naming a module build_plan cannot replay is refused, nothing run."""
    plugin = _plugin(tmp_path / 'X.esm', ['Fallout4.esm'], [])
    BS.write_stamp(plugin, 'finished', time.time(), {'command': 'fo4_import.other --out x'})
    monkeypatch.setattr(BP, 'Round', lambda *_: pytest.fail('ran'))
    assert BP.run([plugin]) == BP.UNREPEATABLE


def _recorded_overlay(recording, monkeypatch) -> tuple:
    """overlay.main run over _overlay_setup, only opening its packs and reading what the game ships: (esl, masters,
    mods, a texture of the first pack, the game's file list, its argv)."""
    from fo4_import.pipeline import overlay as OV, stale_files as SF, texture_packs as TP
    esl, _, news, mods = _overlay_setup(recording)
    texture = mods[0] / 'textures' / 'rock.dds'
    BI._STATE['on'] = False
    texture.parent.mkdir()
    texture.write_bytes(b'dds')
    listed = SF.list_path(news[0])
    listed.parent.mkdir(parents=True, exist_ok=True)
    listed.write_text('Textures/fnv/rock.dds')
    BI._STATE['on'] = True
    argv = ['--out', str(esl.parent), '--name', esl.stem, '--built', *map(str, news), '--mods', *map(str, mods)]
    for name in ('hold_heavy_lock', 'configure_multiprocessing', 'create_pool_job'):
        monkeypatch.setattr(OV, name, lambda *a: None)
    monkeypatch.setattr(OV.data_paths, 'FO4_CACHE', recording / 'cache')

    def overlay(args, unpacked: Path) -> dict:
        """What the overlay reads of its packs and games."""
        TP.open_pack(args.mods[0], unpacked, OV.replaceable(OV.shipped(args.built[0])))
        return {'read': len(texture.read_bytes())}
    monkeypatch.setattr(OV, 'overlay', overlay)
    monkeypatch.setattr(BI, 'start', lambda folder: (folder.mkdir(parents=True, exist_ok=True),
                                                     monkeypatch.setenv(BI.ENV, str(folder))))
    monkeypatch.setenv(OV.OVERLAY_ENV, '')
    monkeypatch.setattr(sys, 'argv', ['overlay', *argv])
    for master in news:
        _finished(master)
    OV.main()
    BI._STATE['on'] = False
    return esl, news, mods, texture, listed, argv


def test_an_overlay_records_its_inputs_and_masters(recording, monkeypatch):
    """overlay.main keeps argv in its stamp and writes an inputs record with its --built plugins as masters: the
    plan orders it after them and finds it current."""
    esl, news, _, _, _, argv = _recorded_overlay(recording, monkeypatch)
    assert json.loads(BS.stamp_path(esl).read_text(encoding='utf-8'))['argv'] == argv
    assert BP.masters_of(esl) == news
    assert BP.ordered([esl, *news], {})[-1] == esl
    assert BP.check(esl) == (BP.CURRENT, '')


def test_an_overlay_is_rebuilt_for_a_changed_pack_or_game(recording, monkeypatch):
    """A pack's file, a new file or archive in it, and what the game ships each make it need a build; one with a pack
    gone is left out of the game's rebuild."""
    esl, news, mods, texture, listed, _ = _recorded_overlay(recording, monkeypatch)
    for path, reason in ((texture, 'file'), (listed, 'file'), (texture.with_name('new.dds'), 'folder')):
        before = path.read_bytes() if path.is_file() else None
        path.write_bytes(b'changed')
        assert BP.check(esl) == (BP.BUILD, f'{reason} {BI.norm(path if before else path.parent)}')
        path.unlink() if before is None else path.write_bytes(before)
        assert BP.check(esl) == (BP.CURRENT, '')
    (mods[0] / 'New.bsa').write_bytes(b'')
    assert BP.check(esl) == (BP.BUILD, f'folder {BI.norm(mods[0])}')
    assert BP.with_dependents([news[0]]) == [news[0], esl]
    shutil.rmtree(mods[1])
    assert BP.with_dependents([news[0]]) == [news[0]]
