"""The FO4 pipeline's infrastructure: the shared export reads, the code tag, the mesh and Elric caches.

See: docs/fork/fo4_pipeline.md#skeleton
"""

import json
import mmap
import os
import struct
import time
from types import SimpleNamespace

import pytest

from fo4_import.base import install
from fo4_import.nif.convert_static import Converted
from fo4_import.nif.file import NifFile
from fo4_import.pipeline import build_steps as BS
from fo4_import.pipeline import code_tag as CT
from fo4_import.pipeline import converters as CV
from fo4_import.pipeline import elric_cache as EC
from fo4_import.pipeline import export_index as EI
from fo4_import.pipeline import master_copies as MCP
from fo4_import.pipeline import mesh_cache as MC
from fo4_import.pipeline import run as RUN
from fo4_import.pipeline import stale_files as SF
from fo4_import.pipeline import work_cache as WC
from fo4_import.record_routes import ROUTES
from fo4_import.spike.cell import CellBuilder


def test_an_export_file_is_parsed_once_and_shared(tmp_path):
    """Two reads of one type return the same parse; a missing type is empty."""
    (tmp_path / 'MISC.txt').write_text('---RECORD_BEGIN---\nSignature=MISC\nFormID=00000801\n---RECORD_END---\n',
                                       encoding='utf-8')
    first = EI.export_records(tmp_path, 'MISC')
    assert first is EI.export_records(tmp_path, 'MISC') and first[0]['FormID'] == '00000801'
    assert EI.export_records(tmp_path, 'NOTE') == ()


def test_parsed_records_share_keys_and_values_and_keep_repeats(tmp_path):
    """One file's records share each key and each value text; a key repeated with the same text keeps both."""
    block = '---RECORD_BEGIN---\nSignature=LAND\nFormID={}\nPos=1\nPos=1\nOpacity=1.0\n---RECORD_END---\n'
    (tmp_path / 'LAND.txt').write_text(block.format('00000801') + block.format('00000802'), encoding='utf-8')
    first, second = EI.export_records(tmp_path, 'LAND')
    assert first['Pos'] == ['1', '1'] and first['Opacity'] is second['Opacity']
    assert next(k for k in first if k == 'Opacity') is next(k for k in second if k == 'Opacity')


def test_a_plugin_is_mapped_not_read(tmp_path, monkeypatch):
    """fallout4_esm() is a read-only map of the plugin's bytes, made once, that the plugin readers take as bytes."""
    body = b'MAST' + struct.pack('<H', 6) + b'A.esm\0'
    plugin = tmp_path / 'P.esm'
    plugin.write_bytes(b'TES4' + struct.pack('<I', len(body)) + bytes(16) + body)
    monkeypatch.setattr(install, 'FALLOUT4_ESM', plugin)
    mapped = install.fallout4_esm()
    assert isinstance(mapped, mmap.mmap) and mapped is install.fallout4_esm() and mapped[:] == plugin.read_bytes()
    assert install.masters_of(mapped) == ['A.esm']


def test_a_record_found_by_a_field_is_the_one_the_whole_parse_gives(tmp_path):
    """A mod's record, its master's it leaves alone in the mod's numbering, none it deletes, the last of a value;
    a type with no file finds nothing."""
    block = '---RECORD_BEGIN---\nSignature=LAND\nFormID={}\nRecordFlags={}\nParentCELL={}\nNote=a\\n{}\n---RECORD_END---\n'
    base, mod = tmp_path / 'Base.esm', tmp_path / 'Mod.esp'
    for folder, rows in ((base, ('00000801 0 00000A01 x', '00000802 0 00000A02 x', '00000803 0 00000A03 x')),
                         (mod, ('00000801 0 00000A01 y', '00000802 32 00000A02 y', '01000804 0 01000A04 y',
                                '01000805 0 01000A04 z'))):
        folder.mkdir()
        (folder / 'LAND.txt').write_text(''.join(block.format(*r.split()) for r in rows), encoding='utf-8')
    (mod / '_HEADER.txt').write_text('Master[0]=Base.esm\n', encoding='utf-8')
    found = EI.RecordFinder(mod, 'LAND', 'ParentCELL')
    whole = {r['ParentCELL']: r for r in EI.export_records(mod, 'LAND')}
    assert set(whole) == {'00000A01', '00000A03', '01000A04'} == set(found.places)
    assert {cell: found.get(cell) for cell in whole} == whole and found.get('00000A02', {}) == {}
    assert found.get('01000A04')['Note'] == 'a\nz' and EI.RecordFinder(mod, 'NOTE', 'FormID').places == {}


def test_relative_and_from_imports_name_their_modules(tmp_path):
    """Relative imports resolve against the package, `from` names as submodules."""
    source = tmp_path / 'm.py'
    source.write_text('from . import a\nfrom ..b import c\nimport x.y\n', encoding='utf-8')
    assert CT.imported(source, 'p.q') == {'p.q', 'p.q.a', 'p.b', 'p.b.c', 'x.y'}


def test_a_cached_mesh_is_converted_once_per_key(tmp_path, monkeypatch):
    """The second call with the same NIF and flags comes from the cache; another flag converts again."""
    calls = []
    monkeypatch.setattr(MC, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(MC, 'convert', lambda *a, **_: calls.append(a) or Converted(NifFile(), animatable=True))
    nif = tmp_path / 'a.nif'
    nif.write_bytes(b'nif bytes')
    assert MC.cached_convert(nif).animatable and MC.cached_convert(nif).animatable
    MC.cached_convert(nif, animated=False)
    assert len(calls) == 2


def test_cached_work_runs_once_per_input_and_keeps_a_none(tmp_path, monkeypatch):
    """Same inputs come from the cache (even a None value); other inputs run the work again."""
    calls = []
    monkeypatch.setattr(WC, 'CACHE', tmp_path)
    work = lambda: calls.append(1)
    assert WC.cached('site', 'fo4_import.pipeline.work_cache', (b'a', 1), work) is None
    assert WC.cached('site', 'fo4_import.pipeline.work_cache', (b'a', 1), work) is None
    WC.cached('site', 'fo4_import.pipeline.work_cache', (b'a', 2), work)
    assert len(calls) == 2
    assert WC.lookup('site', 'fo4_import.pipeline.work_cache', (b'b',), 'none') == 'none'


def test_a_finished_mesh_is_written_back_from_the_cache_with_its_failure(tmp_path, monkeypatch):
    """elric_cache.finish() finishes only meshes it has not seen, each alone; a seen one gets its finished bytes and
    its failed flag back."""
    runs = []

    def fake(data):
        """Stand in for elric_cache.finished: append b'+'; 'b' is not covered."""
        runs.append([data])
        return data != b'b', data + b'+'
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(EC, 'finished', fake)
    paths = [tmp_path / 'a.nif', tmp_path / 'b.nif']
    for _ in range(2):
        for p in paths:
            p.write_bytes(p.stem.encode())
        assert EC.finish(paths) == [tmp_path / 'b.nif']
        assert [p.read_bytes() for p in paths] == [b'a+', b'b+']
    assert runs == [[b'a'], [b'b']]


def test_a_mesh_a_master_finished_alike_is_left_out_and_its_mark_recorded(tmp_path, monkeypatch):
    """finish() records each finished mesh's mark; a later build leaves out (deletes, does not write) one whose
    master gives the same mark, keeps its failed flag, and writes one whose mark differs."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(EC, 'finished', lambda data: (data != b'b', data))
    monkeypatch.setattr(EC, 'MARKS', {})
    monkeypatch.setattr(EC, 'LEFT', {})
    paths = [tmp_path / 'a.nif', tmp_path / 'b.nif', tmp_path / 'c.nif']
    for p in paths:
        p.write_bytes(p.stem.encode())
    EC.finish(paths)
    theirs = {k: v for k, v in EC.MARKS.items() if not k.endswith('c.nif')}
    theirs[os.path.normcase(str(paths[2]))] = ['other', True]
    assert EC.finish(paths, theirs) == [paths[1]]
    assert list(EC.LEFT) == [os.path.normcase(str(p)) for p in paths[:2]]
    assert not paths[0].exists() and paths[2].read_bytes() == b'c'
    assert EC.mesh_bytes(paths[0]) == b'a'


def test_a_dependent_build_trusts_mesh_records_only_when_every_master_has_one(tmp_path):
    """theirs() maps a mesh path to the last master's record of it; one master folder without a record means none."""
    game, dlc, own = tmp_path / 'game', tmp_path / 'dlc', tmp_path / 'own'
    for folder in (game, dlc, own):
        folder.mkdir()
    builder = SimpleNamespace(data_dir=own, built=[game / 'G.esm', dlc / 'D.esm'])
    mesh = own / 'Meshes' / 'fnv' / 'A.nif'
    MCP.write_meshes(game / 'G.esm', game, [game / 'Meshes' / 'fnv' / 'a.nif'], {})
    assert MCP.theirs(builder, [mesh]) == {}
    (game / 'Meshes' / 'fnv').mkdir(parents=True)
    (game / 'Meshes' / 'fnv' / 'a.nif').write_bytes(b'x')
    MCP.write_meshes(game / 'G.esm', game, [game / 'Meshes' / 'fnv' / 'a.nif'],
                     {os.path.normcase(str(game / 'Meshes' / 'fnv' / 'a.nif')): ['m1', True]})
    (dlc / 'D.esm.meshes.json').write_text(json.dumps({'meshes/fnv/a.nif': ['m2', False]}), encoding='utf-8')
    assert MCP.theirs(builder, [mesh]) == {os.path.normcase(str(mesh)): ['m2', False]}
    MCP.meshes_file(dlc / 'D.esm').unlink()
    assert MCP.theirs(builder, [mesh]) == {}


def test_warm_leaves_a_mesh_kept_and_unchanged_out_of_the_pool(tmp_path, monkeypatch):
    """A second warm() sends no mesh whose entry is current and textures unchanged; a changed texture sends it."""
    sent = []

    class Pool:
        """An in-process stand-in for the worker pool."""
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def map(self, fn, jobs, chunksize):
            sent.extend(job[0] for job in jobs)
            return [fn(job) for job in jobs]
    monkeypatch.setattr(MC, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    monkeypatch.setattr(MC, 'mesh_bounds', lambda nif: None)
    monkeypatch.setattr(MC.concurrent.futures, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr(MC, 'addon_map', lambda root: {})
    monkeypatch.setattr(MC, 'convert', lambda *a, **_: Converted(NifFile(), textures={'t.dds'}))
    texture = tmp_path / 'textures' / 't.dds'
    texture.parent.mkdir()
    texture.write_bytes(b'one')
    nif = tmp_path / 'a.nif'
    nif.write_bytes(b'nif')
    for _ in range(2):
        MC.warm([nif], tmp_path)
    texture.write_bytes(b'two!')
    MC.warm([nif], tmp_path)
    assert sent == [str(nif), str(nif)]


def test_every_placed_type_has_a_converter_and_a_route():
    """PLACED names only builder methods and routed types; stand-ins are placed."""
    assert all(callable(getattr(CellBuilder, method, None)) for method in CV.PLACED.values())
    assert set(CV.PLACED) <= set(ROUTES) and CV.STATIC_STAND_INS <= set(CV.PLACED)


def test_a_placed_acoustic_space_is_the_one_its_cells_would_name():
    """An ASPC base is the cells' converted space; one the source lacks, none."""
    builder = object.__new__(CellBuilder)
    builder.acoustics = SimpleNamespace(space={0x10: 0x01000010}.get)
    assert getattr(builder, CV.PLACED['ASPC'])(0x10, 'ASPC', {}) == 0x01000010
    builder.acoustics = SimpleNamespace(space=lambda fnv: 0)
    assert builder.ambience(0x11, 'ASPC', {}) is None


def test_a_region_is_its_two_corners_and_around_is_its_square():
    """--region in any corner order is (low, high); --around is its square."""
    region = SimpleNamespace(region=[-17, 1, -19, -1], around=(0, 0), radius=1, whole=False)
    assert RUN.scope_cells(region) == ((-19, -1), (-17, 1))
    assert RUN.scope_cells(SimpleNamespace(region=None, around=(-18, 0), radius=1, whole=False)) == (
        (-19, -1), (-17, 1))
    assert RUN.scope_cells(SimpleNamespace(region=[-17, 1, -19, -1], whole=True)) == (None, None)


def test_a_build_takes_the_heavy_job_lock_before_any_work(monkeypatch):
    """main() queues behind any other heavy job before it starts the build's processes."""
    calls = []
    monkeypatch.setattr(RUN, 'arguments', lambda: SimpleNamespace(resources=None, plugin_dirs=()))
    monkeypatch.setattr(RUN, 'hold_heavy_lock', lambda label: calls.append(label))

    def stop():
        """The first step after the lock: end the run here."""
        calls.append('work')
        raise SystemExit
    monkeypatch.setattr(RUN, 'configure_multiprocessing', stop)
    monkeypatch.setattr(RUN.sys, 'argv', ['run.py', '--out', 'x.esm'])
    try:
        RUN.main()
    except SystemExit:
        pass
    assert calls == ['fo4_import.pipeline.run --out x.esm', 'work']


def test_a_build_does_not_start_while_a_masters_faces_are_out_of_date(tmp_path, monkeypatch, capsys):
    """A master rebuilt since its faces ran: main() stops before the lock and the stamp, naming the command that runs
    them; once they ran on that build, nothing stops it; the plugin's own old faces never do."""
    game, dlc = tmp_path / 'game' / 'Game.esm', tmp_path / 'dlc' / 'Dlc.esm'
    for plugin in (game, dlc):
        plugin.parent.mkdir()
        plugin.write_bytes(b'x')
        BS.write_stamp(plugin, 'finished', 1.0, {})
        RUN.facegen.write_faces_stamp(plugin, 'finished', [], tmp_path)
        BS.write_stamp(plugin, 'finished', 100000.0, {})
    args = SimpleNamespace(resources=None, plugin_dirs=[str(game.parent), str(dlc.parent)], out=dlc)
    monkeypatch.setattr(RUN, 'arguments', lambda: args)
    monkeypatch.setattr(RUN, 'hold_heavy_lock', lambda label: pytest.fail('started'))
    before = BS.stamp_path(dlc).read_bytes()
    with pytest.raises(SystemExit) as stopped:
        RUN.main()
    out = capsys.readouterr().out
    assert stopped.value.code == RUN.MASTER_FACES and BS.stamp_path(dlc).read_bytes() == before
    assert out.count('not started') == 1 and f'build_plan --run --only "{game}"' in out
    RUN.facegen.write_faces_stamp(game, 'finished', [], tmp_path)
    RUN.stale_master_faces(args)


def test_the_stamp_says_running_then_finished_or_failed(tmp_path, monkeypatch):
    """The stamp beside the plugin reads running during the build (recording its inputs), its inputs record is
    written before it reads finished, and it reads failed when the build raises."""
    out = tmp_path / 'FalloutNV.esm'
    seen = []
    monkeypatch.setattr(RUN, 'arguments', lambda: SimpleNamespace(out=out, data=tmp_path, keep_loose=False, plugin_dirs=(),
                                                                  resources='low', light=False,
                                                                  switch_plugin_type=False))
    for name in ('hold_heavy_lock', 'configure_multiprocessing', 'create_pool_job'):
        monkeypatch.setattr(RUN, name, lambda *a: None)
    monkeypatch.setattr(RUN, 'estimate', lambda args: lambda stage, seconds: None)
    monkeypatch.delenv(RUN.build_resources.ENV_VAR, raising=False)
    monkeypatch.setattr(RUN, 'source_state', lambda: {'commit': 'abc', 'changed files': ['x.py']})
    stamp = BS.stamp_path(out)
    status = lambda: json.loads(stamp.read_text())['status']
    monkeypatch.setattr(RUN, 'build_inputs', SimpleNamespace(record_dir=lambda plugin: plugin,
                                                             start=lambda folder: seen.append('record'),
                                                             write=lambda *a: seen.append(f'inputs {status()}')))
    monkeypatch.setattr(RUN, 'build_all', lambda args, started: seen.append(status()) or {'NPC_': 2})
    RUN.main()
    body = json.loads(stamp.read_text())
    assert (seen, body['status'], body['commit'], body['changed files']) == (
        ['record', 'running', 'inputs running'], 'finished', 'abc', ['x.py'])
    assert body['resources']['profile'] == 'low' and body['counts'] == {'NPC_': 2} and 'stages' in body

    def fails(args, started):
        """A build that dies part way."""
        raise RuntimeError('boom')
    monkeypatch.setattr(RUN, 'build_all', fails)
    try:
        RUN.main()
    except RuntimeError:
        pass
    assert json.loads(stamp.read_text())['status'] == 'failed'


def test_a_build_names_its_source_then_converts_its_scripts(monkeypatch):
    """build_all names the source plugin (use_source) and converts the --scripts before any other step reads them.
    See: docs/fork/fo4_pipeline.md#source-first
    """
    calls = []
    monkeypatch.setattr(RUN, 'plugin_sources', lambda export: ((f'{export}.esm', (), 'fnv'), 'master'))
    monkeypatch.setattr(RUN, 'use_source', lambda *source: calls.append(source))
    monkeypatch.setattr(RUN.player_body, 'choose', lambda export, mods: calls.append('body') or [])
    monkeypatch.setattr(RUN, 'convert_scripts', lambda export, scripts: calls.append((export, scripts)))

    def stop(args):
        """The step after the conversion: end the run here."""
        raise SystemExit
    monkeypatch.setattr(RUN, 'exteriors', stop)
    try:
        RUN.build_all(SimpleNamespace(scripts='s', export='e', mod_sources=()), 0.0)
    except SystemExit:
        pass
    assert calls == [('e.esm', ('master',)), 'body', ('e', 's')]


def test_the_first_world_takes_the_rectangle_and_the_rest_are_whole(monkeypatch):
    """--world A B of a game: A's cells in --region, B's all; none without --world."""
    monkeypatch.setattr(RUN, 'export_masters', lambda folder: ())
    args = SimpleNamespace(export=None, world=['A', 'B'], region=[0, 0, 1, 1], whole=False)
    assert RUN.exteriors(args) == (('A', (0, 0), (1, 1)), ('B', None, None))
    assert RUN.exteriors(SimpleNamespace(export=None, world=[], region=None, whole=False)) == ()


def test_an_addon_builds_what_it_adds_and_edits_whatever_its_arguments_say(monkeypatch):
    """The new worldspace a door reaches whole, the masters' in their edited cells alone, the largest first; an old
    command's --world and --region change nothing.
    See: docs/fork/fo4_plugin_layout.md#edited-cells
    """
    worlds = [{'FormID': '00000001', 'EditorID': 'Small'}, {'FormID': '00000002', 'EditorID': 'Mojave'},
              {'FormID': '01000003', 'EditorID': 'Mine'}, {'FormID': '01000004', 'EditorID': 'MyTestMap'}]
    cells = [{'ParentWRLD': w, 'XCLC.X': '0'} for w in ('00000001', '00000002', '00000002', '01000003', '01000004')]
    monkeypatch.setattr(RUN, 'export_masters', lambda folder: ('FalloutNV.esm',))
    monkeypatch.setattr(RUN, 'export_records', lambda folder, sig: {'WRLD': worlds, 'CELL': cells}[sig])
    monkeypatch.setattr(RUN, 'reached_worlds', lambda folder, found: {'00000001', '00000002', '01000003'})
    monkeypatch.setattr(RUN, 'edited_grids', lambda folder: {'00000001': {(7, 7)}, '00000002': {(3, 4), (2, 9)}})
    stale = SimpleNamespace(export=None, world=['Mojave'], region=[-18, -25, 16, 32], whole=False)
    assert RUN.exteriors(stale) == (('Mojave', (2, 9), (2, 9), frozenset({(3, 4), (2, 9)})), ('Mine', None, None),
                                    ('Small', (7, 7), (7, 7), frozenset({(7, 7)})))


def test_a_dlc_builds_list_also_covers_its_rigs_and_lod_and_a_game_builds_does_not(tmp_path):
    """made(): a DLC build lists fresh files under DLC_ROOTS too; the game build's list is ROOTS alone."""
    for name in ('Meshes/fnv/a.nif', 'Meshes/Actors/FNVGecko/CharacterAssets/skeleton.nif',
                 'Meshes/Terrain/FNV_Zion/Objects/FNV_Zion.4.0.0.bto', 'LODSettings/FNV_Zion.lod', 'Scripts/A.pex'):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b'x')
    started = time.time() - 1
    assert SF.made(tmp_path, 'HonestHearts', started) == {'Meshes/fnv/a.nif'}
    assert SF.made(tmp_path, 'HonestHearts', started, dlc=True) == {
        'Meshes/fnv/a.nif', 'Meshes/Actors/FNVGecko/CharacterAssets/skeleton.nif',
        'Meshes/Terrain/FNV_Zion/Objects/FNV_Zion.4.0.0.bto', 'LODSettings/FNV_Zion.lod'}


def test_stale_files_are_what_the_last_list_named_and_no_list_names_now(tmp_path):
    """A build's files are those under ROOTS dated from its start; the next build deletes its last list's others,
    keeping one another plugin lists; with no earlier list nothing goes."""
    files = {name: tmp_path / name for name in ('Meshes/fnv/a.nif', 'Meshes/fnv/old.nif', 'Materials/fnv/m.bgsm',
                                                'Meshes/fnv/shared.nif', 'Meshes/other/x.nif')}
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x')
    os.utime(files['Meshes/fnv/old.nif'], (1, 1))
    os.utime(files['Meshes/fnv/shared.nif'], (1, 1))
    started = time.time() - 1
    assert SF.made(tmp_path, 'FalloutNV', started) == {'Meshes/fnv/a.nif', 'Materials/fnv/m.bgsm'}
    plugin = tmp_path / 'A.esp'
    assert SF.prune(plugin, tmp_path, {'Meshes/fnv/a.nif', 'Meshes/fnv/old.nif', 'Meshes/fnv/shared.nif'}) == []
    (tmp_path / ('B.esp' + SF.LIST_SUFFIX)).write_text('Meshes/fnv/shared.nif\n', encoding='utf-8')
    assert SF.prune(plugin, tmp_path, {'Meshes/fnv/a.nif'}) == ['Meshes/fnv/old.nif']
    assert not files['Meshes/fnv/old.nif'].exists() and files['Meshes/fnv/shared.nif'].exists()
    assert SF.list_path(plugin).read_text(encoding='utf-8') == 'Meshes/fnv/a.nif\n'
