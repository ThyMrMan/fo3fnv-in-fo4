"""A queue the test machine runs by itself: what each side does, with no second machine."""
import io
import json

import pytest

from tools.live import fo4_alone as A
from tools.live import fo4_laptop as L

#: The test machine as this PC knows it, and as it knows itself.
FROM_HERE = {'host': 'laptop', 'repo': 'C:\\repo', 'mo2': 'C:\\mo2', 'profile': 'FNV'}
ITSELF = {**FROM_HERE, 'host': L.HERE}


def _answers(monkeypatch, text):
    """Every ssh command answers `text`; the list of commands asked."""
    asked = []
    monkeypatch.setattr(L.subprocess, 'run', lambda command, **_k: asked.append(command) or type(
        'Done', (), {'returncode': 0, 'stdout': text, 'stderr': b''})())
    return asked


def test_the_machine_itself_uses_no_ssh_and_sends_nothing(monkeypatch):
    """At HERE a command runs as it is, and a push only stops the game."""
    asked, stops = _answers(monkeypatch, b''), []
    monkeypatch.setattr(L, 'instance', lambda _cfg, args: stops.append(args) or 0)
    assert L.push(ITSELF) == 0 and stops == [['stop']]
    assert all(command.startswith('cmd /c ') for command in asked) and len(asked) == 2
    assert L.remote(ITSELF, 'local-run', 'a b')[1:] == ['-u', '-m', 'tools.live.fo4_laptop', 'local-run', 'a b']
    assert L.remote(FROM_HERE, 'local-run')[0] == L.SSH


def test_a_stop_from_this_pc_is_refused_while_it_runs_alone(monkeypatch):
    """Its own queue would lose its game; once that ended, a stop goes through."""
    _answers(monkeypatch, b'yes\r\n')
    with pytest.raises(SystemExit, match='its own queue'):
        L.stop(FROM_HERE)
    _answers(monkeypatch, b'')
    monkeypatch.setattr(L, 'instance', lambda _cfg, _args: 0)
    assert L.stop(FROM_HERE) == 0


def test_start_sends_each_profile_once_then_the_jobs(tmp_path, monkeypatch):
    """Both profiles are pushed, the jobs file goes to the queue's folder, and the queue is started by its name."""
    case = {'cases': ['tests/story/fnv/01_start.f4test'], 'minutes': 5}
    jobs = [{'name': 'a', 'profile': 'FNV', **case}, {'name': 'b', 'profile': 'FO3', **case},
            {'name': 'c', 'profile': 'FNV', **case}]
    path, steps = tmp_path / 'night.json', []
    path.write_text(json.dumps({'jobs': jobs}), encoding='utf-8')
    monkeypatch.setattr(A.Q, 'problems', lambda _jobs: [])
    monkeypatch.setattr(L, 'push', lambda cfg: steps.append(cfg['profile']))
    monkeypatch.setattr(L, 'send', lambda _cfg, _root, there, rels, **_k: steps.append((there, rels)))
    monkeypatch.setattr(L, 'ask', lambda _cfg, _payload, *args: steps.append(args))
    assert A.start(FROM_HERE, path) == 0
    assert steps == ['FNV', 'FO3', ('C:\\repo\\temp\\test_queue\\night', ['jobs.json']), ('local-queue', '--name', 'night')]
    path.write_text(json.dumps({'jobs': [{'name': 'r', 'record': {'game': 'fallout3'}}]}), encoding='utf-8')
    assert A.start(FROM_HERE, path) == 1 and len(steps) == 4


def test_the_queue_there_starts_in_its_own_task(tmp_path, monkeypatch):
    """`local-queue` saves the machine's settings at HERE and runs the jobs file in the queue's own task."""
    started = []
    monkeypatch.setattr(L, 'CONFIG', tmp_path / 'fo4_laptop.json')
    monkeypatch.setattr(L, 'launch', lambda folder, commands, task: started.append((folder, commands, task)))
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(FROM_HERE)))
    assert L.local_queue('night') == 0
    assert L.load_config() == ITSELF
    folder, (command,), task = started[0]
    assert (folder, task) == (L.REPO / L.ALONE, L.ALONE_TASK)
    assert 'tools.live.fo4_test_queue' in command and 'jobs.json --out' in command
