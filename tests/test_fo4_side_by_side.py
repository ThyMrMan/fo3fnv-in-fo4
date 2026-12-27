"""Builds side by side: which starts when (build_plan.Round), what fits (side_by_side.Slots), and what they share.

See: docs/fork/fo4_build_resources.md#side-by-side
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core import build_resources as R
from core import heavy_lock
from core.process_memory import process_commit
from fo4_import.base import whole_files
from fo4_import.pipeline import build_plan as BP
from fo4_import.pipeline import build_steps as BS
from fo4_import.pipeline import side_by_side as S
from fo4_import.pipeline import work_cache as WC
from fo4_import.pipeline.first_build import FirstBuild
from fo4_import.spike import object_lod as OL

GB = R.GB
ROOT = Path(__file__).resolve().parent.parent
WINDOWS = pytest.mark.skipif(sys.platform != 'win32', reason='job objects and the mutex')


class FakeSlots:
    """`count` places whose jobs end shortest first, with exit code `codes`[(what, name)] (else 0)."""

    def __init__(self, count: int, seconds: dict, codes: dict):
        """Nothing running; `log` keeps each start and end, `jobs` what was started."""
        self.jobs = []
        self.count, self.seconds, self.codes = count, seconds, codes
        self.running, self.now, self.log = {}, 0, []

    def fits(self, need: int) -> bool:
        """Whether a place is free."""
        return len(self.running) < self.count

    def start(self, job) -> None:
        """Take a place for `job`."""
        self.jobs.append(job)
        self.running[job] = self.now + self.seconds.get((job.what, job.plugin.name), 1)
        self.log.append(f'{job.what} {job.plugin.name}')

    def finished(self) -> tuple:
        """The job ending first."""
        job = min(self.running, key=self.running.get)
        took, self.now = self.running[job] - self.now, self.running.pop(job)
        self.log.append(f'ended {job.what} {job.plugin.name}')
        return job, self.codes.get((job.what, job.plugin.name), 0), took

    def close(self) -> None:
        """Nothing may run any more."""
        assert not self.running


@pytest.fixture
def round_of(monkeypatch):
    """round_of(masters {name: names}, places, seconds, codes, current names, first builds {name: problem}) -> a run
    Round, every plugin with faces."""
    def make(masters: dict, count: int = 3, seconds: dict = None, codes: dict = None, current: tuple = (),
             first: dict = None):
        """A Round over fake plugins, run."""
        plugins, seconds, built = {name: Path(name) for name in masters}, seconds or {}, set(current)
        new = {plugins[name]: FirstBuild(('py', '-m', 'first', name), ROOT, tuple(plugins[m] for m in masters[name]),
                                         problem) for name, problem in (first or {}).items()}
        monkeypatch.setattr(BP, 'reads', lambda p, *_: [plugins[m] for m in masters[Path(p).name]])
        monkeypatch.setattr(BP, 'cost', lambda p: (seconds.get(('building', p.name), 1), 5 * GB))
        monkeypatch.setattr(BP, 'first_cost', lambda export: (1, 2 * GB))
        monkeypatch.setattr(BP, 'rebase', lambda: None)
        monkeypatch.setattr(BP, 'shared_headers', lambda: None)
        monkeypatch.setattr(BP, 'master_dirs', lambda *_: [])
        monkeypatch.setattr(BP, 'rebuild_commands', lambda p, *_: [['py', '-m', 'build', p.name]])
        monkeypatch.setattr(BP, 'faces_due', lambda p, *_: None if p.name in current else ('due', [p.name], ROOT))

        def check(p):
            """A build the second time it is asked about, unless current."""
            verdict = (BP.CURRENT, '') if p.name in built else (BP.BUILD, 'code')
            built.add(p.name)
            return verdict
        monkeypatch.setattr(BP, 'check', check)
        work = BP.Round(list(plugins.values()), None, FakeSlots(count, seconds, codes or {}), new)
        work.code = work.run()
        return work
    return make


#: Two games, their DLC and a mod reading two of one game's.
GAMES = {'nv.esm': [], 'fo3.esm': [], 'dm.esm': ['nv.esm'], 'hh.esm': ['nv.esm'], 'pitt.esm': ['fo3.esm'],
         'mod.esp': ['nv.esm', 'dm.esm', 'hh.esm']}


def test_a_plugin_starts_only_after_its_masters_and_their_faces(round_of):
    """Every plugin is built once, its faces after it, both after every master's faces; some at the same time."""
    work = round_of(GAMES)
    log = work.slots.log
    assert work.code == 0 and sorted(work.built) == sorted(GAMES)
    for name, masters in GAMES.items():
        assert log.count(f'building {name}') == log.count(f'faces of {name}') == 1
        assert log.index(f'ended building {name}') < log.index(f'faces of {name}')
        assert all(log.index(f'ended faces of {m}') < log.index(f'building {name}') for m in masters)
    assert log[:2] == ['building nv.esm', 'building fo3.esm']


def test_one_place_builds_one_after_the_other(round_of):
    """With one place every start is followed by its own end."""
    log = round_of(GAMES, count=1).slots.log
    assert all(ended == f'ended {began}' for began, ended in zip(log[::2], log[1::2]))


def test_the_longest_way_starts_first(round_of):
    """Of the plugins ready, the one with the most seconds behind it starts first."""
    masters = {'nv.esm': [], 'a.esm': ['nv.esm'], 'b.esm': ['nv.esm'], 'long.esp': ['nv.esm', 'b.esm']}
    log = round_of(masters, count=1, seconds={('building', 'long.esp'): 50, ('building', 'a.esm'): 9}).slots.log
    assert log.index('building b.esm') < log.index('building a.esm')


def test_a_failed_plugin_stops_only_those_reading_it(round_of, capsys):
    """The mod reading a failed DLC, and the one reading that mod, are left; the rest are built; its code returned."""
    work = round_of({**GAMES, 'patch.esp': ['mod.esp']}, codes={('building', 'dm.esm'): 9})
    assert work.code == 9 and sorted(work.built) == ['fo3.esm', 'hh.esm', 'nv.esm', 'pitt.esm']
    said = capsys.readouterr().out
    assert 'mod.esp: left as it is, its master dm.esm' in said and 'patch.esp: left as it is, its master mod.esp' in said


def test_failed_faces_stop_their_readers_too(round_of):
    """A DLC whose faces failed was built, but nothing reading it is."""
    work = round_of(GAMES, codes={('faces of', 'hh.esm'): 3})
    assert work.code == 3 and 'hh.esm' in work.built and 'mod.esp' not in work.built


#: GAMES with a new mod, one mastering it and a rebuilt DLC, and one that cannot be built with its reader.
WITH_NEW = {**GAMES, 'patch.esp': ['nv.esm', 'new.esp', 'dm.esm'], 'new.esp': ['nv.esm'], 'lost.esp': ['nv.esm'],
            'on_lost.esp': ['nv.esm', 'lost.esp']}


def test_new_mods_build_in_the_round_after_their_masters(round_of):
    """Each runs its first build's command once, counted by its export, then its faces, after every master's faces;
    the stale plugins are rebuilt around them."""
    work = round_of({k: v for k, v in WITH_NEW.items() if 'lost' not in k}, first={'patch.esp': '', 'new.esp': ''})
    log, jobs = work.slots.log, {j.plugin.name: j for j in work.slots.jobs if j.what == 'building'}
    assert work.code == 0 and len(work.built) == len(GAMES) + 2 == len(jobs)
    for name in ('patch.esp', 'new.esp'):
        assert jobs[name].commands == [['py', '-m', 'first', name]] and jobs[name].need == 2 * GB
        assert log.index(f'ended building {name}') < log.index(f'faces of {name}')
        assert all(log.index(f'ended faces of {m}') < log.index(f'building {name}') for m in WITH_NEW[name])
    assert jobs['dm.esm'].commands == [['py', '-m', 'build', 'dm.esm']]


@pytest.mark.parametrize('problem, codes, code', [('no master', {}, BP.UNREPEATABLE), ('', {('building', 'lost.esp'): 9}, 9)])
def test_a_new_mod_that_fails_stops_only_those_reading_it(round_of, capsys, problem, codes, code):
    """One that cannot be built never starts, one whose build fails does; either way its reader alone is left too."""
    work = round_of(WITH_NEW, codes=codes, first={'patch.esp': '', 'new.esp': '', 'on_lost.esp': '', 'lost.esp': problem})
    assert work.code == code and sorted(work.built) == sorted(set(WITH_NEW) - {'lost.esp', 'on_lost.esp'})
    assert ('building lost.esp' in work.slots.log) == (not problem) and 'building on_lost.esp' not in work.slots.log
    said = capsys.readouterr().out
    assert 'on_lost.esp: left as it is, its master lost.esp' in said
    assert ('lost.esp: left out, no master' in said) == bool(problem)


def test_a_current_plugin_takes_no_place(round_of):
    """Nothing runs for a current plugin; its readers are judged at once."""
    work = round_of(GAMES, current=('nv.esm', 'dm.esm', 'hh.esm', 'fo3.esm', 'pitt.esm'))
    assert work.built == ['mod.esp'] and work.slots.log[0] == 'building mod.esp'


def test_cost_reads_the_last_builds_stamp(tmp_path):
    """The stages' seconds and the most one held, its workers up to 2 GB; no stamp, or an unfinished one, gives
    the default."""
    plugin = tmp_path / 'X.esm'
    stamp = BP.stamp_path(plugin)
    assert BP.cost(plugin) == (0, BP.UNKNOWN_BUILD)
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps({'stages': {'a': {'seconds': 5, 'peak_main_gb': 2, 'peak_workers_gb': 6},
                                            'b': {'seconds': 7, 'peak_main_gb': 3, 'peak_workers_gb': 0.5}}}))
    assert BP.cost(plugin) == (0, BP.UNKNOWN_BUILD)
    kept = json.loads(stamp.read_text())
    stamp.write_text(json.dumps({**kept, 'status': 'finished'}))
    assert BP.cost(plugin) == (12, 4 * GB)


def test_a_stopped_build_keeps_the_last_finished_ones_figures(tmp_path):
    """Two builds begun after a finished one, the second failing part way, still count as the finished one did."""
    plugin = tmp_path / 'X.esm'
    row = {'seconds': 7, 'peak_main_gb': 3, 'peak_workers_gb': 1}
    BS.write_stamp(plugin, 'finished', time.time(), {'stages': {'a': row}})
    for status, stages in (('running', {}), ('running', {}), ('failed', {'stages': {'a': {**row, 'peak_main_gb': 1}}})):
        BS.write_stamp(plugin, status, time.time(), stages)
        assert BP.cost(plugin) == (7, 4 * GB)
    BS.write_stamp(plugin, 'finished', time.time(), {'stages': {'a': {**row, 'seconds': 9}}})
    assert BP.cost(plugin) == (9, 4 * GB) and BS.LAST_STAGES not in json.loads(BS.stamp_path(plugin).read_text())


@pytest.mark.parametrize('header, cells, need', [('', True, BP.UNKNOWN_BUILD), ('Master[0]=G.esm', True, BP.UNKNOWN_ADDON),
                                                 ('Master[0]=G.esm', False, BP.UNKNOWN_BARE)])
def test_a_first_build_counts_by_its_export(tmp_path, header, cells, need):
    """A game, a mod changing cells and one without any each take their own figure, and the estimate's seconds."""
    plugin, export = tmp_path / 'X.esm', tmp_path / 'export'
    export.mkdir()
    (export / '_HEADER.txt').write_text(header)
    if cells:
        (export / 'CELL.txt').write_text('---RECORD_BEGIN---\n' * 5)
    BS.write_stamp(plugin, 'running', time.time(), {'argv': ['--export', str(export), '--out', str(plugin)]})
    seconds, held = BP.cost(plugin)
    assert held == need and seconds > 0


def test_faces_count_by_their_last_full_run(tmp_path):
    """A full run's stages stay through a stopped run and an overrides-only one."""
    plugin = tmp_path / 'X.esm'
    stages = {'faces heads': {'seconds': 5, 'peak_main_gb': 0.5, 'peak_workers_gb': 1}}
    held = lambda: BP.most_held(BS.finished_stages(BP.facegen.faces_path(plugin)))
    BP.facegen.write_faces_stamp(plugin, 'running', [], tmp_path)
    assert held() == 0
    BP.facegen.write_faces_stamp(plugin, 'finished', [], tmp_path, stages)
    assert held() == 1.5 * GB
    for status in ('running', 'finished'):
        BP.facegen.write_faces_stamp(plugin, status, [], tmp_path)
        assert held() == 1.5 * GB


def test_builds_side_by_side_split_the_memory(monkeypatch, tmp_path):
    """Each takes an even part of the free memory and of the profile's; the count is the folder's files."""
    alone, shared = (R.Machine(16, 32 * GB, 24 * GB, 5 * GB, builds=n) for n in (1, 2))
    assert R.memory_budget(alone, 'full') == 22 * GB and R.memory_budget(shared, 'full') == 11 * GB
    assert R.memory_budget(alone, 'balanced') == 19 * GB and R.memory_budget(shared, 'balanced') == 7 * GB
    monkeypatch.delenv(R.SIDE_ENV, raising=False)
    assert R.side_by_side() == 1
    monkeypatch.setenv(R.SIDE_ENV, str(tmp_path))
    assert R.side_by_side() == 1
    for name in 'ab':
        (tmp_path / name).touch()
    assert R.side_by_side() == 2


@pytest.fixture
def slots(monkeypatch):
    """Three places on a 32 GB balanced machine with 20 GB free, nothing held yet, nobody waiting."""
    monkeypatch.setattr(S, 'cap_cpu', lambda share: True)
    monkeypatch.setattr(R, 'machine', lambda: R.Machine(16, 32 * GB, 20 * GB))
    monkeypatch.setattr(R, 'profile_name', lambda: 'balanced')
    monkeypatch.setattr(S, 'job_commits', lambda: [])
    monkeypatch.setattr(heavy_lock, 'waiting', lambda: False)
    monkeypatch.setenv(R.SIDE_ENV, '')
    made = S.Slots(3)
    yield made
    made.close()


def _job(need: int) -> S.Job:
    """A job holding `need` bytes."""
    return S.Job(Path('x.esm'), 'building', [], ROOT, need)


def test_what_fits(slots, monkeypatch):
    """The first job always; another while the memory they still take is free, within the profile's share, a place
    is free and no other job waits."""
    assert slots.fits(40 * GB)
    slots.running = {1: _job(7 * GB)}
    assert slots.fits(8 * GB) and not slots.fits(12 * GB)
    monkeypatch.setattr(S, 'job_commits', lambda: [6 * GB])
    assert slots.fits(12 * GB) and not slots.fits(18 * GB)
    monkeypatch.setattr(heavy_lock, 'waiting', lambda: True)
    assert not slots.fits(GB)
    monkeypatch.setattr(heavy_lock, 'waiting', lambda: False)
    slots.running = {n: _job(GB) for n in range(3)}
    assert not slots.fits(GB)


def test_an_app_progress_line_keeps_its_mark_first():
    """The app finds it by that mark; other lines start with the plugin."""
    assert S.named('a.esm', 'stage people: 3s') == '[a.esm] stage people: 3s'
    assert S.named('a.esm', S.PROGRESS + 'about 3 min left') == f'{S.PROGRESS}a.esm: about 3 min left'


#: A round of two real jobs under a test lock, in a process of its own: argv[1] the folder, argv[2] the jobs' code.
ROUND = '''
import sys; sys.path.insert(0, {root!r})
from pathlib import Path
import core.heavy_lock as H
from core.process_job import create_pool_job
from core.build_resources import SIDE_ENV
from fo4_import.pipeline import side_by_side as S
folder = Path(sys.argv[1])
H.MUTEX_NAME = 'Local\\\\TESConversionSideBySideTest'
H.HOLDER_FILE, H.QUEUE_DIR = folder / 'holder.txt', folder / 'queue'
if __name__ == '__main__':
    create_pool_job()
    slots = S.Slots(2)
    for name in ('a.esm', 'b.esm'):
        assert name == 'a.esm' or slots.fits(1)
        slots.start(S.Job(Path(name), 'building', [[sys.executable, '-c', sys.argv[2], name]] * 2, folder, 1, 6))
    assert H.HOLDER_FILE.is_file()
    ended = [slots.finished() for _ in range(2)]
    assert not H.HOLDER_FILE.is_file()
    slots.close()
    print('codes', sorted((job.plugin.name, code) for job, code, _ in ended), flush=True)
'''


def _round(tmp_path: Path, code: str) -> subprocess.Popen:
    """ROUND running two jobs of `code`."""
    env = {k: v for k, v in os.environ.items() if k not in (heavy_lock.HELD_ENV_VAR, R.SIDE_ENV)}
    return subprocess.Popen([sys.executable, '-c', ROUND.format(root=str(ROOT)), str(tmp_path), code],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)


@WINDOWS
def test_two_jobs_run_at_once_under_one_lock(tmp_path):
    """Both see two builds running and the lock held; each output line names its plugin; a second command runs only
    after the go-on code."""
    code = (f'import sys, time, os; sys.path.insert(0, {str(ROOT)!r}); from core import build_resources as R\n'
            'seen = sys.argv[1] + ".seen"; until = time.time() + (0 if os.path.exists(seen) else 20)\n'
            'while R.side_by_side() < 2 and time.time() < until: time.sleep(0.01)\n'
            f'print("side", R.side_by_side(), "held", bool(os.environ.get({heavy_lock.HELD_ENV_VAR!r})))\n'
            'open(seen, "w").close(); time.sleep(1); sys.exit(6 if sys.argv[1] == "a.esm" else 0)')
    said = _round(tmp_path, code).communicate(timeout=60)[0]
    assert '[a.esm] side 2 held True' in said and said.count('[b.esm] side 2 held True') == 1, said
    assert said.count('[a.esm] side') == 2 and "codes [('a.esm', 6), ('b.esm', 0)]" in said, said


@WINDOWS
def test_stopping_the_round_stops_its_builds(tmp_path):
    """Killed outright, it leaves neither job running."""
    process = _round(tmp_path, 'import os, time; print("pid", os.getpid()); time.sleep(60)')
    pids = [int(process.stdout.readline().split()[-1]) for _ in range(2)]
    assert all(process_commit(pid) for pid in pids)
    process.kill()
    process.wait(timeout=30)
    until = time.time() + 20
    while any(map(process_commit, pids)) and time.time() < until:
        time.sleep(0.1)
    assert not any(map(process_commit, pids))


def test_two_meshes_at_one_path_are_staged_apart(monkeypatch, tmp_path):
    """Two builds reducing other meshes of one model path each read their own; the same bytes are one file."""
    monkeypatch.setattr(OL, 'FAR_CACHE', tmp_path)
    ours, theirs = OL.keep('rocks\\big.nif', b'ours'), OL.keep('rocks\\big.nif', b'theirs')
    assert (ours.read_bytes(), theirs.read_bytes()) == (b'ours', b'theirs') and ours.name == 'big_lod.nif'
    assert OL.keep('rocks\\big.nif', b'ours') == ours


def test_a_reader_waits_out_a_replace(monkeypatch, tmp_path):
    """A file Windows refuses to open for a moment is read again; one refused for good raises."""
    refused = iter([True, True, False])

    def read(path):
        """Refuse twice."""
        if next(refused, True):
            raise PermissionError(path)
        return b'whole'
    monkeypatch.setattr(Path, 'read_bytes', read)
    assert whole_files.read_whole(tmp_path / 'x') == b'whole'
    monkeypatch.setattr(whole_files, 'READ_WAIT', 0.05)
    with pytest.raises(PermissionError):
        whole_files.read_whole(tmp_path / 'x')


def test_the_sweep_leaves_what_another_build_just_used(monkeypatch, tmp_path):
    """An entry marked used after the sweep listed it stays."""
    old, used = tmp_path / 'old', tmp_path / 'used'
    for path in (old, used):
        path.write_bytes(b'x')
        os.utime(path, (1, 1))
    monkeypatch.setattr(WC, 'PRUNED', tmp_path / 'mark' / 'pruned')
    listed = WC.files_under

    def then_used(folder):
        """List, then another build marks one."""
        found = listed(folder)
        whole_files.mark(used)
        return found
    monkeypatch.setattr(WC, 'files_under', then_used)
    assert WC.prune((tmp_path,)) == 1 and used.exists() and not old.exists()
