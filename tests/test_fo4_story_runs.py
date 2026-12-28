"""What keeps a story run honest without a game: relaunches, repeats, checkpoints, evidence, empty runs, the queue."""
import json
import os
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from tools.live import fo4_checkpoints as K
from tools.live import fo4_evidence as E
from tools.live import fo4_laptop as L
from tools.live import fo4_quest_plan, fo4_stage_sweep
from tools.live import fo4_story_cases as C
from tools.live import fo4_sweep_steps as S
from tools.live import fo4_test_queue as Q
from tools.live.game_bridge import BridgeError


# ---------------------------------------------------------------------------
#  Relaunches
# ---------------------------------------------------------------------------

def cases(*names, first='until 10 GetStage X >= 1'):
    """Cases named `names`, each one step: `first`."""
    verb, _, rest = first.partition(' ')
    return [C.Case(name, [(1, verb, rest)]) for name in names]


def a_run(monkeypatch, games, **settings):
    """A Run whose games give `games` in turn, [(case name, failure)...] each, and the loads they started from."""
    loads, left = [], list(games)

    def run_game(run, todo, load, carried):
        """The next game's results."""
        loads.append(load)
        return left.pop(0), carried

    monkeypatch.setattr(C, 'run_game', run_game)
    monkeypatch.setattr(C.T, 'stop', lambda inst: None)
    monkeypatch.setattr(C.T, 'launch', lambda inst: None)
    return C.Run(None, None, None, keep_going=True, **settings), loads


def test_a_relaunch_with_no_checkpoint_keeps_the_runs_start_save(monkeypatch):
    """The first case fails with no checkpoint: the next game loads the start save."""
    run, loads = a_run(monkeypatch, [[('a', 'broke')], [('b', '')]], load='start')
    assert C.run_all(run, cases('a', 'b')) == [('a', 'broke'), ('b', '')]
    assert loads == ['start', 'start']


def test_cases_with_nothing_to_start_from_are_not_run(monkeypatch):
    """Character creation fails with no save: the opening's cases are not run; one loading its own save is."""
    run, _loads = a_run(monkeypatch, [[('creation', 'broke')], [('own', '')]])
    todo = cases('creation', first='run coc QASmoke') + cases('birth', 'crib') + cases('own', first='load s')
    results = C.run_all(run, todo)
    assert [name for name, failure in results if failure.startswith(C.NOT_RUN)] == ['birth', 'crib']
    assert results[-1] == ('own', '')


def test_a_run_gives_up_after_three_like_failures(monkeypatch):
    """The DLC sweep's save that never loaded (140 relaunches): the same load failure three times ends the run."""
    failure = 'line %d `load s`: load s: timed out waiting; pid %d'
    run, loads = a_run(monkeypatch, [[(str(i), failure % (i, i * 7))] for i in range(3)])
    results = C.run_all(run, cases(*'012345', first='load s'))
    assert len(loads) == 3 and len(results) == 6
    assert all(f.startswith(C.NOT_RUN) and 'alike' in f for _name, f in results[3:])


def test_sweep_cases_that_fail_differently_all_run(monkeypatch):
    """Quests failing in their own ways, each from its own save, do not end it."""
    run, loads = a_run(monkeypatch, [[('a', 'x broke')], [('b', 'y broke')], [('c', 'z broke')], [('d', '')]])
    assert C.run_all(run, cases(*'abcd', first='load s'))[-1] == ('d', '') and len(loads) == 4


def test_a_story_gives_up_after_three_dependent_failures(monkeypatch):
    """Three cases in a row that go on from each other fail: the rest wait."""
    run, loads = a_run(monkeypatch, [[('a', 'x')], [('b', 'y')], [('c', 'z')]], load='start')
    assert C.run_all(run, cases(*'abcd'))[-1][1].startswith(C.NOT_RUN) and len(loads) == 3


def test_a_run_past_its_deadline_starts_no_more(monkeypatch):
    """--minutes: the rest is listed as not run."""
    run, loads = a_run(monkeypatch, [[('a', 'x')]], load='s', deadline=time.time() - 1)
    assert 'out of time' in C.run_all(run, cases('a', 'b'))[1][1] and loads == ['s']


class FakeEvidence:
    """Records what a run keeps."""

    def __init__(self):
        """Nothing kept yet."""
        self.calls = []

    def started(self):
        """A game began."""
        self.calls.append('started')

    def ended(self):
        """A game ended."""
        self.calls.append('ended')

    def failure(self, bridge, case, why):
        """A case failed."""
        self.calls.append((case, why))


def test_a_game_that_never_answers_fails_its_case_with_its_logs_kept(monkeypatch, tmp_path):
    """connect() timing out is the first case's failure, not a traceback that loses the run."""
    def no_pipe(inst, seconds):
        """The game never opened its pipe."""
        raise BridgeError('could not connect', 'E_NO_PIPE')

    monkeypatch.setattr(C.T, 'connect', no_pipe)
    kept = FakeEvidence()
    run = C.Run(SimpleNamespace(my_games=tmp_path), None, kept)
    results, carried = C.run_game(run, cases('a', 'b'), '', None)
    assert [name for name, _ in results] == ['a'] and 'could not connect' in results[0][1] and carried is None
    assert kept.calls[0] == 'started' and kept.calls[-1] == 'ended' and kept.calls[1][0] == 'a'


# ---------------------------------------------------------------------------
#  Nothing tested fails
# ---------------------------------------------------------------------------

def test_a_report_with_no_check_fails_and_each_report_covers_its_own():
    """No check: failed. A report's failures do not come back in the next one; cumulative totals stay."""
    game = SimpleNamespace(sweep=S.Sweep(None))
    with pytest.raises(C.CaseFailed, match='nothing was tested'):
        S.report(game)
    game.sweep.failed, game.sweep.checked = [('n', 's', 'w')], 2
    game.sweep.total_checked, game.sweep.total_failed = 2, 1
    with pytest.raises(C.CaseFailed, match='1 of 2'):
        S.report(game)
    game.sweep.checked, game.sweep.total_checked = 1, 3
    S.report(game)
    assert S.summary(game.sweep) == {'checked': 3, 'failed': 1, 'unmet': 0}


def test_unreported_check_failures_fail_one_round(tmp_path, monkeypatch):
    """A run with failed `check` steps and no `report` case fails via `unreported_checks` and records totals."""
    inst = instance(tmp_path, [])
    args = C.parse_args(['tests/story/fo4_creation.f4test'])

    def fake_run_all(run, picked):
        """Simulates one case passing while leaving a failed `check` unreported."""
        st = S.Sweep(None)
        st.failed.append(('D22', 'expect x == 0', 'x is 7.0'))
        st.checked, st.total_checked, st.total_failed = 2, 2, 1
        run.sweep = st
        return [(picked[0].name, '')]

    monkeypatch.setattr(C, 'run_all', fake_run_all)
    monkeypatch.setattr(C.T, 'stop', lambda _inst: 0)
    monkeypatch.setattr(C.T, 'launch', lambda _inst: 1)
    assert not C.one_round(args, inst, cases('knockdown'), '', {})
    latest = E.runs(inst)[-1]
    body = json.loads((latest / E.RESULTS).read_text(encoding='utf-8'))
    assert [c['case'] for c in body['cases']] == ['knockdown', 'unreported_checks']
    assert '1 of 2 checks failed' in body['cases'][1]['failure']
    assert body['checks'] == {'checked': 2, 'failed': 1, 'unmet': 0}


def test_missing_case_files_exports_and_quests_stop(tmp_path):
    """A folder with no case file, an export that is not there, and a plan with no quest are refused."""
    with pytest.raises(SystemExit):
        C.case_text([tmp_path])
    with pytest.raises(SystemExit):
        fo4_quest_plan.main(['--game', 'No.esm', '--export', str(tmp_path), '--out', str(tmp_path / 'p.json')])
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps({'game': 'X.esm', 'prefix': 'FNV_', 'quests': []}), encoding='utf-8')
    assert fo4_stage_sweep.main([str(plan)]) == 1 and not list(tmp_path.glob('*.f4test'))


# ---------------------------------------------------------------------------
#  Checkpoints
# ---------------------------------------------------------------------------

def instance(tmp_path, plugins):
    """An instance in `tmp_path` whose Plugins.txt enables `plugins`."""
    inst = SimpleNamespace(my_games=tmp_path / 'games', local_appdata=tmp_path / 'local', data=tmp_path / 'data',
                           desktop='none', path=lambda name: tmp_path / name)
    for folder in (inst.my_games / 'Saves', inst.local_appdata / 'Fallout4', inst.data):
        folder.mkdir(parents=True, exist_ok=True)
    for name in plugins:
        (inst.data / name).write_text(name, encoding='utf-8')
    (inst.local_appdata / 'Fallout4' / 'Plugins.txt').write_text(
        '\n'.join('*' + name for name in plugins) + '\noff.esp\n', encoding='utf-8')
    return inst


def writing(monkeypatch, saves):
    """Makes the game write each save it is asked for, at once."""
    monkeypatch.setattr(K, 'POLL_SECONDS', 0.01)
    monkeypatch.setattr(K.T, 'send',
                        lambda bridge, text: saves.file(text.split()[1]).write_text('save', encoding='utf-8'))


def test_a_checkpoint_counts_once_it_is_on_disk(tmp_path, monkeypatch):
    """A save the game writes is stamped; one it never writes is no checkpoint."""
    saves = K.Saves(instance(tmp_path, ['A.esm']))
    writing(monkeypatch, saves)
    assert saves.write(None, 'one') and saves.stamp('one')['plugins'] == ['A.esm']
    monkeypatch.setattr(K, 'WRITE_SECONDS', 0.2)
    monkeypatch.setattr(K.T, 'send', lambda bridge, text: '')
    assert not saves.write(None, 'two')


def test_archive_only_lod_plugin_does_not_invalidate_a_checkpoint():
    """F3NV - LOD.esp (0-record archive mounter) does not invalidate checkpoints."""
    assert K.difference(['FalloutNV.esm'], ['FalloutNV.esm', 'F3NV - LOD.esp']) == ''
    assert K.difference(['FalloutNV.esm', 'F3NV - LOD.esp'], ['FalloutNV.esm']) == ''


def light(data, name: str, form_id: int) -> None:
    """A light plugin `name` in `data` with the master A.esm and one record, `form_id`."""
    head = b'MAST' + struct.pack('<H', 6) + b'A.esm\0'
    (data / name).write_bytes(b''.join(
        struct.pack('<4s4I2H', sig, len(body), 0x200, form, 0, 131, 0) + body
        for sig, form, body in ((b'TES4', 0, head), (b'MISC', form_id, b''))))


def test_a_light_plugin_that_only_overrides_never_matters_to_a_save(tmp_path, monkeypatch):
    """Added or taken out, it leaves the save good; one with a record of its own does not."""
    names = ['A.esm', 'Patch.esl', 'New.esl']
    inst = instance(tmp_path, names)
    light(inst.data, 'Patch.esl', 0x000800)
    light(inst.data, 'New.esl', 0x01000800)
    assert K.setup(inst)['plugins'] == ['A.esm', 'New.esl']
    saves = K.Saves(inst)
    writing(monkeypatch, saves)
    saves.write(None, 'one')
    saves.setup = {'plugins': ['A.esm', 'New.esl'], 'build': 'b'}
    saves.stamp = lambda name: {'plugins': names, 'build': 'b'}
    saves.check('one')
    saves.setup = {'plugins': ['A.esm'], 'build': 'b'}
    with pytest.raises(C.CaseFailed, match='without new.esl'):
        saves.check('one')


def test_a_save_made_with_other_plugins_is_refused_at_once(tmp_path, monkeypatch, capsys):
    """Other plugins: refused, named. Another build: noted once and used. Missing: refused."""
    saves = K.Saves(instance(tmp_path, ['A.esm', 'B.esp']))
    writing(monkeypatch, saves)
    saves.write(None, 'one')
    os.utime(tmp_path / 'data' / 'A.esm', (1, 1))
    later = K.Saves(SimpleNamespace(**vars(instance(tmp_path, []))))
    later.setup = {'plugins': ['A.esm', 'B.esp'], 'build': 'another'}
    later.check('one')
    later.check('one')
    assert capsys.readouterr().out.count('another build') == 1
    with pytest.raises(C.CaseFailed, match='without b.esp'):
        K.Saves(instance(tmp_path, ['A.esm', 'C.esp'])).check('one')
    with pytest.raises(C.CaseFailed, match='no save'):
        later.check('gone')


def test_a_save_stays_good_when_plugins_were_added():
    """A mod added anywhere does no harm; the save's own plugins swapped do."""
    assert K.difference(['A.esm', 'B.esm'], ['A.esm', 'Mod.esm', 'b.esm', 'Mod.esp']) == ''
    assert K.difference(['A.esm', 'B.esm'], ['B.esm', 'A.esm', 'Mod.esp']) == 'in another load order'


def test_a_rebuilt_plugin_changes_the_stamp(tmp_path):
    """The same plugins with another file time are another build."""
    inst = instance(tmp_path, ['A.esm'])
    before = K.setup(inst)
    os.utime(tmp_path / 'data' / 'A.esm', (1, 1))
    assert K.setup(inst)['plugins'] == before['plugins'] and K.setup(inst)['build'] != before['build']


def test_a_load_step_checks_its_save_before_the_game_is_asked():
    """`load` of a save made elsewhere fails without the 120 s wait."""
    def refuse(name):
        """Made with other plugins."""
        raise C.CaseFailed('other plugins')

    with pytest.raises(C.CaseFailed, match='other plugins'):
        S.load(SimpleNamespace(saves=SimpleNamespace(check=refuse), bridge=None), 'one', None)


# ---------------------------------------------------------------------------
#  Evidence
# ---------------------------------------------------------------------------

class BoxBridge:
    """A bridge with a message box up."""

    def status(self):
        """The box's menu is open."""
        return {'menus': ['MessageBoxMenu']}

    def request(self, cmd, text=''):
        """An empty label is refused naming the buttons; a label gives the text."""
        if not text:
            raise BridgeError('E_NOBUTTON no button  in ["OK","Cancel"]', 'E_NOBUTTON')
        return {'body': 'A plugin is missing.', 'buttons': ['OK', 'Cancel']}


def test_a_failure_keeps_the_message_box_and_the_games_logs(tmp_path, monkeypatch, capsys):
    """failure.json holds the box's text; the game's Papyrus log and its own crash logs are copied, older ones not."""
    inst = instance(tmp_path, [])
    monkeypatch.setattr(E.hidden_launch, 'capture', lambda desktop, window: None)
    for name in ('Logs/Script/Papyrus.0.log', 'F4SE/crash-old.log', 'F4SE/crash-new.log'):
        path = inst.my_games / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding='utf-8')
    os.utime(inst.my_games / 'F4SE/crash-old.log', (1, 1))
    kept = E.Evidence(inst)
    kept.started()
    kept.began -= 5
    kept.failure(BoxBridge(), 'creation', 'timed out')
    kept.ended()
    kept.results([('creation', 'timed out')], [])
    state = json.loads((kept.folder / 'game_1' / 'failure.json').read_text(encoding='utf-8'))
    assert state['box']['body'] == 'A plugin is missing.' and 'A plugin is missing.' in capsys.readouterr().out
    assert sorted(p.name for p in (kept.folder / 'game_1').iterdir()) == ['Papyrus.0.log', 'crash-new.log', 'failure.json']
    assert json.loads((kept.folder / 'results.json').read_text(encoding='utf-8'))['run'] == kept.folder.name


class FrozenBridge:
    """A game whose main thread does not answer."""

    def status(self):
        """Refused, as the bridge does while a request stays queued."""
        raise BridgeError('E_LOADING still queued', 'E_LOADING')


def test_a_frozen_games_threads_are_kept(tmp_path, monkeypatch):
    """A game that does not answer leaves hang.txt, read from the running process, and the failure is still kept."""
    monkeypatch.setattr(E.hidden_launch, 'capture', lambda desktop, window: None)
    child = subprocess.Popen([sys.executable, '-c', 'while True: pass'])
    monkeypatch.setattr(E.T, 'running_pid', lambda inst: child.pid)
    kept = E.Evidence(instance(tmp_path, []))
    try:
        time.sleep(1)
        kept.failure(FrozenBridge(), 'VMQ02', 'no answer')
        assert child.poll() is None
    finally:
        child.kill()
    text = (kept.folder / 'game_1' / 'hang.txt').read_text(encoding='utf-8')
    assert ' 1 busy' in text.splitlines()[0] and 'python' in text.splitlines()[2]
    assert (kept.folder / 'game_1' / 'hang.dmp').read_bytes()[:4] == b'MDMP'
    assert (kept.folder / 'game_1' / 'failure.json').is_file()


def test_a_dump_is_copied_whole(tmp_path, monkeypatch):
    """A log keeps its end only; a dump cut short could not be read."""
    monkeypatch.setattr(E, 'LOG_BYTES', 4)
    for name in ('run.log', 'hang.dmp'):
        (tmp_path / name).write_bytes(b'0123456789')
        E.keep_end(tmp_path / name, tmp_path / ('kept_' + name))
    assert (tmp_path / 'kept_run.log').read_bytes() == b'6789'
    assert (tmp_path / 'kept_hang.dmp').read_bytes() == b'0123456789'


def test_a_process_that_cannot_be_read_costs_only_the_sample(tmp_path, monkeypatch, capsys):
    """No such process: the failure is kept without hang.txt."""
    monkeypatch.setattr(E.hidden_launch, 'capture', lambda desktop, window: None)
    monkeypatch.setattr(E.T, 'running_pid', lambda inst: 0)
    kept = E.Evidence(instance(tmp_path, []))
    kept.failure(FrozenBridge(), 'VMQ02', 'no answer')
    assert [p.name for p in (kept.folder / 'game_1').iterdir()] == ['failure.json']
    assert 'no thread sample' in capsys.readouterr().out


def test_only_the_newest_runs_are_kept(tmp_path):
    """The oldest folders past KEEP_RUNS go."""
    inst = instance(tmp_path, [])
    for i in range(E.KEEP_RUNS + 3):
        (tmp_path / E.FOLDER / ('2026-01-01_%06d' % i)).mkdir(parents=True)
    E.Evidence(inst)
    assert len(E.runs(inst)) == E.KEEP_RUNS


# ---------------------------------------------------------------------------
#  Boxes nobody waits for
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('buttons, awaited, taken', [(['OK'], 'LooksMenu', 1), (['Yes', 'No'], 'LooksMenu', 0),
                                                     (['OK'], 'messageboxmenu', 0)])
def test_only_a_one_button_box_nobody_waits_for_is_accepted(monkeypatch, buttons, awaited, taken):
    """Up for BOX_SECONDS, one button, not the awaited menu: accepted once; a choice and the step's own box stay."""
    answered, now = [], [100.0]
    monkeypatch.setattr(C.time, 'time', lambda: now[0])
    monkeypatch.setattr(C.fo4_evidence, 'message_box', lambda bridge: {'body': 'Tribal Pack', 'buttons': buttons})
    monkeypatch.setattr(C, 'answer', lambda bridge, rest, front: answered.append(rest))
    boxes = C.Boxes(None, None, awaited)
    for passed in (0, 4, 7):
        now[0] += passed
        boxes.look({'menus': ['HUDMenu', 'MessageBoxMenu']})
    assert answered == ['5 OK'] * taken


# ---------------------------------------------------------------------------
#  Following a run
# ---------------------------------------------------------------------------

def test_a_lost_connection_is_followed_from_where_it_broke(monkeypatch):
    """255 after 100 bytes, then ssh killed: the same task is followed again from byte 100, then from 150."""
    asked, answers = [], [(L.LOST, 100), (0xFFFFFFFF, 50), (0, 10)]
    monkeypatch.setattr(L, 'passing', lambda cfg, *args: asked.append(args) or answers.pop(0))
    monkeypatch.setattr(L.time, 'sleep', lambda s: None)
    assert L.followed({}, 'local-run') == 0
    assert asked == [('local-run',), ('local-follow', '--offset', '100'), ('local-follow', '--offset', '150')]


def test_a_log_that_stops_growing_ends_the_run(tmp_path, monkeypatch):
    """No new output for STALL_SECONDS: the run is ended; a blank run.done is not an answer yet."""
    (tmp_path / 'run.log').write_text('started', encoding='utf-8')
    (tmp_path / 'run.done').write_text('', encoding='utf-8')
    monkeypatch.setattr(L, 'STALL_SECONDS', 0.05)
    monkeypatch.setattr(L.time, 'sleep', lambda s: None)
    monkeypatch.setattr(L, 'end_stalled', lambda: L.STALLED)
    assert L.follow(tmp_path / 'run.log', tmp_path / 'run.done') == L.STALLED


# ---------------------------------------------------------------------------
#  The queue
# ---------------------------------------------------------------------------

def test_the_queue_refuses_wrong_jobs_before_anything_runs():
    """A missing path, a value not set, an export that is not there, an unknown key and an unknown job are all named."""
    found = '\n'.join(Q.problems([
        {'name': 'a', 'profile': 'P', 'cases': ['tests/story/none']},
        {'name': 'b', 'profile': 'P', 'cases': ['tests/story/fo4_creation.f4test']},
        {'name': 'c', 'profile': 'P', 'sweep': {'game': 'No.esm', 'export': 'nowhere', 'plugin': 'x'}, 'after': 'z'},
        {'name': 'd', 'profile': 'P', 'cases': ['tests/story/fo4_creation.f4test'], 'set': {'SEX': 'male'}, 'mins': 3}]))
    for part in ('a: no case files', 'b: the cases need --set SEX', 'c: no export', 'c: after names no earlier job',
                 'd: unknown key mins'):
        assert part in found
    good = {'name': 'd', 'profile': 'P', 'cases': ['tests/story/fo4_creation.f4test'], 'set': {'SEX': 'male'}}
    assert Q.problems([good]) == []


def results_of(folder, run, kept_run, failures):
    """A job folder whose run.log names evidence `run`, with fetched results of `kept_run`."""
    (folder / 'logs' / 'evidence').mkdir(parents=True)
    (folder / 'run.log').write_text('ok\nevidence: C:\\x\\evidence\\%s\n' % run, encoding='utf-8')
    (folder / 'logs' / 'evidence' / 'results.json').write_text(json.dumps(
        {'run': kept_run, 'cases': [{'case': str(i), 'failure': f} for i, f in enumerate(failures)], 'saved': ['s']}),
        encoding='utf-8')


def test_a_verdict_is_only_read_from_the_runs_own_results(tmp_path):
    """Another run's results count as none; a case not run is not a pass."""
    results_of(tmp_path / 'a', 'now', 'now', ['', ''])
    results_of(tmp_path / 'b', 'now', 'old', ['', ''])
    results_of(tmp_path / 'c', 'now', 'now', ['', C.NOT_RUN + 'x', 'broke'])
    assert Q.verdict(tmp_path / 'a', 0)['status'] == Q.PASSED
    assert 'no results' in Q.verdict(tmp_path / 'b', 0)['why']
    got = Q.verdict(tmp_path / 'c', 1)
    assert (got['status'], got['passed'], got['failed'], got['not_run']) == (Q.FAILED, 1, ['2'], 1)


def test_verdict_surfaces_crashes_hangs_checks_and_stale_saves(tmp_path):
    """Crashes, hangs, failed checks and stale-save notes appear in verdict() and line(); old Documents crashes do not."""
    folder = tmp_path / 'job'
    results_of(folder, 'now', 'now', [''])
    (folder / 'run.log').write_text(
        '    note: save f3nvtest_vcg02_trudy_male was made on another build\n'
        '    CHECK FAILED D22: x is 7.0\n'
        'evidence: C:\\x\\evidence\\now\n',
        encoding='utf-8')
    (folder / 'logs' / 'evidence' / 'game_1').mkdir(parents=True)
    (folder / 'logs' / 'evidence' / 'game_1' / 'crash-2026-12-17.log').write_text('c', encoding='utf-8')
    (folder / 'logs' / 'evidence' / 'game_1' / 'hang.txt').write_text('h', encoding='utf-8')
    (folder / 'logs' / 'Documents' / 'F4SE').mkdir(parents=True)
    (folder / 'logs' / 'Documents' / 'F4SE' / 'crash-old.log').write_text('old', encoding='utf-8')
    got = Q.verdict(folder, 0)
    assert got['status'] == Q.FAILED
    assert got['failed_checks'] == 1
    assert got['crashes'] == ['crash-2026-12-17.log']
    assert got['hangs'] == ['game_1']
    assert got['stale_saves'] == ['f3nvtest_vcg02_trudy_male']
    summary_line = Q.line('job', got)
    for token in ('1 check(s) failed', '1 crash(es)', '1 hang(s)', '1 stale save(s)'):
        assert token in summary_line


def test_the_queue_smokes_each_profile_once_and_skips_what_depends_on_a_failure(tmp_path, monkeypatch):
    """P's mods are sent and its smoke passes once for its three jobs; B's sweep takes A's last checkpoint; R's smoke
    fails, fetches smoke logs, and its job is skipped."""
    smokes, smoke_fetches, ran, pushed = [], [], [], []
    monkeypatch.setattr(Q.L, 'push', lambda cfg: pushed.append(cfg['profile']))

    def fake_call(folder, log, *args):
        """Record smoke runs and failed-smoke log fetches."""
        if log == 'smoke':
            smokes.append(args[-1])
            return 1 if args[-1] == 'R' else 0
        smoke_fetches.append((folder.name, args))
        return 0

    monkeypatch.setattr(Q, 'call', fake_call)

    def run_job(cfg, job, folder, save):
        """A leaves two checkpoints; D fails with none."""
        ran.append((job['name'], save))
        saved = ['one', 'two'] if job['name'] == 'A' else []
        return {'status': Q.FAILED if job['name'] in 'AD' else Q.PASSED, 'passed': 1, 'failed': [], 'not_run': 0, 'saved': saved}

    monkeypatch.setattr(Q, 'run_job', run_job)
    done = Q.run_queue({}, [{'name': 'A', 'profile': 'P'}, {'name': 'B', 'profile': 'P', 'after': 'A', 'save': 'A'},
                            {'name': 'D', 'profile': 'P'}, {'name': 'F', 'profile': 'P', 'after': 'D'},
                            {'name': 'G', 'profile': 'R'}], tmp_path)
    assert smokes == pushed == ['P', 'R'] and ran == [('A', ''), ('B', 'two'), ('D', '')]
    assert len(smoke_fetches) == 1 and smoke_fetches[0][0] == 'R' and '--kind' in smoke_fetches[0][1]
    assert 'smoke' in smoke_fetches[0][1]
    assert done['F']['status'] == done['G']['status'] == Q.SKIPPED
    assert json.loads((tmp_path / 'summary.json').read_text(encoding='utf-8')) == done


def test_a_job_after_a_failure_runs_only_with_every_save_it_loads(tmp_path, monkeypatch):
    """The opening failed: the story, which loads cg04_exit, runs only if the opening saved it this time."""
    case = tmp_path / 'story.f4test'
    case.write_text('case MQ01\nload f3nvtest_cg04_exit_${SEX}\nwait 1\n', encoding='utf-8')
    monkeypatch.setattr(Q, 'REPO', tmp_path)
    story = {'name': 'story', 'profile': 'P', 'after': 'opening', 'cases': ['story.f4test'], 'set': {'SEX': 'male'}}

    def opening(saved: list) -> dict:
        """A failed opening that saved `saved`."""
        return {'opening': {'status': Q.FAILED, 'saved': saved}}
    assert Q.blocked(story, opening(['f3nvtest_cg02_amata_male']), {}) == (
        'opening failed without f3nvtest_cg04_exit_male')
    assert Q.blocked(story, opening(['f3nvtest_cg04_exit_male']), {}) == ''


def test_a_record_job_needs_a_known_game_and_no_profile():
    """A recording names a recorded game and only the recorder's options; it is one job kind, not two."""
    good = {'name': 'r', 'record': {'game': 'falloutnv', 'menu': 'coc X', 'seconds': 60}}
    assert Q.problems([good]) == []
    found = '\n'.join(Q.problems([{'name': 'a', 'record': {'game': 'oblivion', 'speed': 2}},
                                  {'name': 'b', 'record': {'game': 'fallout3'}, 'cases': ['x']},
                                  {'name': 'c', 'cases': ['tests/story/none']}]))
    for part in ('a: unknown record key speed', 'a: record game must be one of', 'b: needs one of', 'c: needs a profile'):
        assert part in found
    bad = Q.problems([{'name': 'd', 'record': {'game': 'falloutnv', 'case': ['tests/story/none'], 'sex': 'x'}}])
    assert bad == ['d: no case file tests/story/none', 'd: sex must be male or female']


def test_a_record_job_converts_its_cases_before_sending(tmp_path, monkeypatch):
    """Cases are converted here (where the export is) with the sex, from `from` through `to`; `repeat` and
    `keep_going` pass through."""
    calls, wrote = [], []
    monkeypatch.setattr(Q.L, 'push_checkout', lambda cfg: None)
    monkeypatch.setattr(Q, 'call', lambda folder, log, *args: calls.append(args) or 0)
    monkeypatch.setattr(Q.source_case, 'write', lambda paths, game, values, out, first, last:
                        wrote.append((values, first, last)) or out)
    job = {'name': 'r', 'record': {'game': 'falloutnv', 'case': ['tests/story/fnv_opening'], 'sex': 'female',
                                   'repeat': 2, 'from': 'vcg01_b', 'keep_going': True}}
    assert Q.problems([job]) == []
    Q.run_queue({}, [job], tmp_path)
    assert wrote == [({'SEX': 'female'}, 'vcg01_b', '')]
    assert calls[0][-7:] == ('--repeat', 2, '--keep-going', '--case', 'temp/source_cases/r.srcase', '--set',
                             'SEX=female')


def test_a_record_job_runs_the_recorder_without_a_smoke_run(tmp_path, monkeypatch):
    """The recording's options pass after `--`; its timeline's lines are counted from the fetched logs."""
    calls = []
    monkeypatch.setattr(Q.L, 'push_checkout', lambda cfg: None)
    monkeypatch.setattr(Q, 'call', lambda folder, log, *args: calls.append(args) or 0)
    timeline = tmp_path / 'r' / 'logs' / Q.L.RECORD_DIR.name / 'falloutnv_timeline.log'
    timeline.parent.mkdir(parents=True)
    timeline.write_text('0|start\n5|cell|1\n', encoding='utf-8')
    done = Q.run_queue({}, [{'name': 'r', 'record': {'game': 'falloutnv', 'until': 'cell', 'seconds': 60}}], tmp_path)
    assert calls[0] == ('fo4_laptop', 'record', '--game', 'falloutnv', '--', '--seconds', 60, '--until', 'cell')
    assert done['r'] == {'status': Q.PASSED, 'why': '2 timeline lines (exit 0)', 'saved': []}
