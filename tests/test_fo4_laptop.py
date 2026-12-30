"""The test-machine runner's parts that need no second machine."""
import io
import json
import os
import sys

from tools.live import fo4_laptop as L
from tools.live import fo4_test_instance as T


def _files(root, names):
    """Writes each of `names` under `root` with its own name as content."""
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding='utf-8')


def _unpack(popen, stream, folder):
    """The test machine's side of a push, here: tar unpacking `stream` into `folder`."""
    done = popen([L.TAR, '-x', '-f', '-', '-C', str(folder)], stdin=stream)
    done.wait()
    return done


class _Done:
    """A finished local process: empty output, exit 0, usable in `with`."""

    returncode = 0

    def __init__(self):
        self.stdout = io.BytesIO()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def wait(self, timeout=None):
        """Exit 0 at once."""
        return 0


def test_send_sends_changed_then_removes_stale(tmp_path, monkeypatch):
    """A file the test machine lacks or holds older is sent; then one only it has, under a pushed folder, goes."""
    _files(tmp_path, ['Mod/a.esm', 'Mod/b.ba2'])
    os.utime(tmp_path / 'Mod/a.esm', (2_000_000_000, 2_000_000_000))
    steps, sent = [], []

    def fake_ask(_cfg, payload, *args):
        """The test machine: a.esm older there, b.ba2 the same, gone.txt only there."""
        steps.append((args[0], payload))
        same = L.stats(tmp_path, ['Mod/b.ba2'])['Mod/b.ba2']
        return {'Mod/a.esm': [9, 1], 'Mod/b.ba2': same, 'Mod/gone.txt': [1, 1]} if args[0] == 'stat' else 1

    def fake_tar(cmd, **_kwargs):
        """Stands in for the local tar, recording what it would send."""
        sent.append(open(cmd[-1], encoding='utf-8').read().split())
        return _Done()

    monkeypatch.setattr(L, 'ask', fake_ask)
    monkeypatch.setattr(L.subprocess, 'Popen', fake_tar)
    monkeypatch.setattr(L.subprocess, 'run',
                        lambda *a, **k: steps.append(('unpack', [])) or type('Done', (), {'returncode': 0})())
    L.send({'host': 'h'}, tmp_path, 'D:\\mods', L.tree(tmp_path, ['Mod']), ('Mod',))
    assert steps[1:] == [('unpack', []), ('remove', ['Mod/gone.txt'])]
    assert sent == [['Mod/a.esm']]


def test_each_push_has_its_own_file_list(tmp_path, monkeypatch):
    """Two pushes never share the list tar reads as it goes, and neither leaves its list behind (real tar, no ssh)."""
    _files(tmp_path, ['from/a.esm', 'to/kept.txt'])
    lists, popen = [], L.subprocess.Popen

    def local_tar(cmd, **kwargs):
        """The real tar, its list noted."""
        lists.append(cmd[-1])
        return popen(cmd, **kwargs)

    monkeypatch.setattr(L.subprocess, 'run', lambda _cmd, stdin, **_: _unpack(popen, stdin, tmp_path / 'to'))
    monkeypatch.setattr(L.subprocess, 'Popen', local_tar)
    for _ in range(2):
        L.send({'host': 'h'}, tmp_path / 'from', 'D:\\mods', ['a.esm'], fresh=True)
    assert (tmp_path / 'to/a.esm').read_text(encoding='utf-8') == 'from/a.esm'
    assert lists[0] != lists[1] and not any(os.path.exists(path) for path in lists)


def test_push_checkout_removes_what_it_pushed_before_and_nothing_else(tmp_path, monkeypatch):
    """A renamed case and a file an earlier push sent go; the test machine's own logs and saves stay."""
    monkeypatch.setattr(L, 'PUSHED', tmp_path / 'pushed.json')
    cfg = {'host': 'h', 'repo': 'C:\\F3NV'}
    L.pushed_files(cfg, ['tools/old.py', 'tools/kept.py'])
    there = {'tests/story/zz/06_skill_book.f4test': [1, 1], 'tools/old.py': [1, 1], 'tools/kept.py': [1, 1],
             'temp/test_queue/run.log': [1, 1], 'saves/f3nvtest_cg04_exit_male.fos': [1, 1]}
    removed = []

    def fake_ask(_cfg, payload, *args):
        """The test machine: what it holds of the asked files and under the asked folders."""
        if args[0] == 'remove':
            removed.extend(payload)
            return len(payload)
        return {r: s for r, s in there.items()
                if r in payload['files'] or any(r.startswith(u + '/') for u in payload['under'])}

    monkeypatch.setattr(L, 'has_checkout', lambda _cfg: True)
    monkeypatch.setattr(L, 'stop', lambda _cfg: 0)
    monkeypatch.setattr(L, 'checkout_files', lambda: ['tools/kept.py', 'tests/story/zz/11_skill_book.f4test'])
    monkeypatch.setattr(L, 'stats', lambda _root, rels: {r: [1, 1] for r in rels})
    monkeypatch.setattr(L, 'ask', fake_ask)
    monkeypatch.setattr(L.subprocess, 'Popen', lambda *a, **k: _Done())
    monkeypatch.setattr(L.subprocess, 'run', lambda *a, **k: type('Done', (), {'returncode': 0})())
    L.push_checkout(cfg)
    assert sorted(removed) == ['tests/story/zz/06_skill_book.f4test', 'tools/old.py']
    assert L.pushed_files(cfg) == ['tests/story/zz/11_skill_book.f4test', 'tools/kept.py']


def test_stat_command_lists_named_files_and_folders(tmp_path, monkeypatch, capsys):
    """The test machine answers the named files plus everything under the named folders."""
    _files(tmp_path, ['repo/x.py', 'Mod/one.esm', 'Mod/sub/two.dds'])
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps({'files': ['repo/x.py', 'repo/missing.py'],
                                                             'under': ['Mod', 'NotThere']})))
    L.stat_command(tmp_path)
    assert sorted(json.loads(capsys.readouterr().out)) == ['Mod/one.esm', 'Mod/sub/two.dds', 'repo/x.py']


def test_local_run_builds_then_runs_visible_cases(tmp_path, monkeypatch):
    """The story-case task builds the instance, then runs the cases visibly, each only if the last passed."""
    started = {}
    monkeypatch.setattr(L, 'start_task', lambda folder, commands: started.update(commands=commands) or 0)
    L.local_run('D:\\MO2', 'Fallout 3', ['tests/story/fo3_opening', '--set', 'SEX=male'])
    build, cases = started['commands']
    assert 'fo4_test_instance build --mo2 D:\\MO2 --profile "Fallout 3"' in build
    assert 'fo4_story_cases --visible tests/story/fo3_opening --set SEX=male' in cases
    text = L.task_script(tmp_path, started['commands']).read_text()
    assert text.count('if %errorlevel% equ 0') == 2 and 'run.done' in text
    assert T.Instance(1, visible=True).desktop == 'Default'


def test_local_record_runs_the_recorder(monkeypatch):
    """The recording task runs source_record on the given game and install, writing the timeline beside its log."""
    started = {}
    monkeypatch.setattr(L, 'start_task', lambda folder, commands: started.update(folder=folder, commands=commands))
    L.local_record('falloutnv', 'C:\\Games\\Fallout New Vegas', ['--seconds', '60'])
    (command,) = started['commands']
    assert 'tools.live.source_record --game falloutnv --dir "C:\\Games\\Fallout New Vegas"' in command
    assert '--seconds 60' in command and str(started['folder'] / 'falloutnv_timeline.log') in command


def test_cmdline_quotes_what_cmd_would_split():
    """Spaces, pipes and semicolons are quoted for cmd; plain words are not."""
    assert L.cmdline(['--until', r'\|stage\|5$', 'coc X;say', 'plain']) == r'--until "\|stage\|5$" "coc X;say" plain'


def test_record_arguments_pass_through():
    """`record -- --seconds 60` hands the options after `--` to the recorder."""
    args = L.parse_args(['record', '--game', 'falloutnv', '--', '--seconds', '60', '--menu', 'coc X'])
    assert [a for a in args.case_args if a != '--'] == ['--seconds', '60', '--menu', 'coc X']
    assert args.game == 'falloutnv' and L.parse_args(['record']).game == 'fallout3'


def test_stop_goes_on_past_an_ssh_session_left_open(monkeypatch):
    """`schtasks /end` ends on the test machine but its session stays open: stop ends it and goes on to the game."""
    ran = []

    def fake_run(command, **kwargs):
        """The first command never closes; the rest return."""
        ran.append(command[-1])
        if len(ran) == 1:
            raise L.subprocess.TimeoutExpired(command, kwargs['timeout'])
        return L.subprocess.CompletedProcess(command, 0, b'', b'')

    monkeypatch.setattr(L.subprocess, 'run', fake_run)
    monkeypatch.setattr(L, 'alone', lambda _cfg: False)
    monkeypatch.setattr(L, 'instance', lambda cfg, args: ran.append(' '.join(args)) or 0)
    assert L.stop({'host': 'laptop'}) == 0
    assert ran == ['schtasks /end /tn %s' % L.TASK, L.RUNNER_KILL, 'stop']


def test_a_probe_left_open_is_ended_and_asked_again(monkeypatch):
    """The probe's first session never closes: it is ended after PROBE_SECONDS and asked again, stdin closed."""
    calls = []

    def fake_run(command, **kwargs):
        """The first try hangs; the second answers yes."""
        calls.append(kwargs)
        if len(calls) == 1:
            raise L.subprocess.TimeoutExpired(command, kwargs['timeout'])
        return L.subprocess.CompletedProcess(command, 0, b'yes\r\n', b'')

    monkeypatch.setattr(L.subprocess, 'run', fake_run)
    assert L.has_checkout({'host': 'laptop', 'repo': 'C:\\F3NV'})
    assert [(c['timeout'], c['input']) for c in calls] == [(L.PROBE_SECONDS, b'')] * 2


def test_a_probe_that_never_answers_stops_the_push(monkeypatch):
    """Every try times out: the push stops instead of sending the whole checkout as new."""
    def hang(command, **kwargs):
        """A session that never closes."""
        raise L.subprocess.TimeoutExpired(command, kwargs['timeout'])

    monkeypatch.setattr(L.subprocess, 'run', hang)
    try:
        L.has_checkout({'host': 'laptop', 'repo': 'C:\\F3NV'})
    except SystemExit as err:
        assert 'probe' in str(err)
    else:
        raise AssertionError('a probe with no answer passed')


def test_a_silent_session_is_ended_as_lost(monkeypatch):
    """A silent followed command is killed and reported LOST."""
    monkeypatch.setattr(L, 'remote', lambda cfg, *args: [sys.executable, '-c', 'import time; time.sleep(60)'])
    assert L.passing({}, 'local-run', quiet=0.5) == (L.LOST, 0)


def test_a_pipe_that_never_ends_is_ended():
    """A pipe whose head never closes: both ends are ended."""
    sleeper = [sys.executable, '-c', 'import time; time.sleep(60)']
    reader = [sys.executable, '-c', 'import sys; sys.stdin.buffer.read()']
    assert L.piped(sleeper, reader, seconds=1) == (None, None)


def test_pack_sources_scopes_fo4_record_and_smoke_logs(tmp_path, monkeypatch):
    """`fo4` skips source_record and old Documents crashes; `record` takes only recordings; `smoke` filters old crashes."""
    profile = tmp_path / 'profile'
    my_games = profile / 'Documents' / 'My Games' / 'Fallout4'
    rec = tmp_path / 'source_record'
    _files(profile, ['run.log', 'run.cmd', 'smoke.png', 'Documents/TESSandbox.log',
                     'evidence/2026-12-18_000001/results.json',
                     'Documents/My Games/Fallout4/Logs/Script/Papyrus.0.log',
                     'Documents/My Games/Fallout4/F4SE/f4se.log',
                     'Documents/My Games/Fallout4/F4SE/crash-old.log',
                     'Documents/My Games/Fallout4/F4SE/crash-new.log'])
    _files(rec, ['falloutnv_timeline.log'])
    os.utime(my_games / 'F4SE/crash-old.log', (1, 1))
    inst = type('Inst', (), {'profile': profile, 'my_games': my_games,
                             'path': lambda self, name: profile / name})()
    monkeypatch.setattr(L, 'RECORD_DIR', rec)
    copy = tmp_path / 'copy'
    fo4_dsts = [dst.relative_to(copy).as_posix() for _src, dst in L.pack_sources(inst, copy, 'fo4')]
    assert fo4_dsts == ['run.log', 'evidence']
    rec_dsts = [dst.relative_to(copy).as_posix() for _src, dst in L.pack_sources(inst, copy, 'record')]
    assert rec_dsts == ['source_record']
    smoke_dsts = [dst.relative_to(copy).as_posix() for _src, dst in L.pack_sources(inst, copy, 'smoke')]
    assert 'smoke.png' in smoke_dsts and 'Documents/TESSandbox.log' in smoke_dsts
    assert 'Documents/My Games/Fallout4/F4SE/crash-new.log' in smoke_dsts
    assert 'Documents/My Games/Fallout4/F4SE/crash-old.log' not in smoke_dsts
    assert L.parse_args(['fetch', '--kind', 'fo4']).kind == 'fo4'
    assert L.parse_args(['pack-logs', '--kind', 'smoke']).kind == 'smoke'
