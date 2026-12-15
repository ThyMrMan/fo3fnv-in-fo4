"""The machine-wide heavy-job lock: a second job waits, a crashed holder frees it,
a holder's own child never waits on it, and jobs take the lock in order.

See: docs/commentary/performance.md#one-heavy-job-at-a-time
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows mutex")

#: Takes the test lock and holds it argv[1] seconds.
_HOLDER = (
    "import os, sys, time; sys.path.insert(0, {root!r}); import core.heavy_lock as h; "
    "h.MUTEX_NAME = 'Local\\\\TESConversionHeavyJobTest'; "
    "h.HOLDER_FILE = h.Path({holder!r}); h.QUEUE_DIR = h.Path({queue!r}); "
    "print('held', h.hold_heavy_lock('test'), os.getpid(), time.time(), "
    "flush=True); time.sleep(float(sys.argv[1]))"
)


def _start(tmp_path, seconds: float, env=None) -> subprocess.Popen:
    """A process that takes the test lock and holds it `seconds`."""
    source = _HOLDER.format(root=str(ROOT), holder=str(tmp_path / "holder.txt"),
                            queue=str(tmp_path / "queue"))
    return subprocess.Popen([sys.executable, "-c", source, str(seconds)],
                            stdout=subprocess.PIPE, text=True,
                            env=env or {k: v for k, v in os.environ.items()
                                        if k != "TESCONV_HEAVY_LOCK_HELD"})


def _held(out: str):
    """(pid, time) from the process's `held True` line, or None when it never held the lock."""
    for line in out.splitlines():
        parts = line.split()
        if parts[:2] == ["held", "True"]:
            return int(parts[2]), float(parts[3])
    return None


@_WINDOWS
def test_second_job_waits_until_the_first_exits(tmp_path):
    """A second job names the holder, then takes the lock once it exits."""
    first = _start(tmp_path, 3)
    assert _held(first.stdout.readline())
    started = time.monotonic()
    second = _start(tmp_path, 0)
    out, _ = second.communicate(timeout=60)
    first.wait(timeout=60)
    assert "Waiting for the running heavy job" in out and "test (pid" in out
    assert _held(out.strip().splitlines()[-1])
    assert time.monotonic() - started >= 2


@_WINDOWS
def test_a_killed_holder_frees_the_lock(tmp_path):
    """A holder killed outright leaves no stale lock behind."""
    first = _start(tmp_path, 60)
    assert _held(first.stdout.readline())
    first.kill()
    first.wait(timeout=30)
    second = _start(tmp_path, 0)
    out, _ = second.communicate(timeout=30)
    assert _held(out)


@_WINDOWS
def test_a_holders_child_does_not_wait(tmp_path):
    """A child the holder spawns skips the wait instead of deadlocking."""
    first = _start(tmp_path, 5)
    assert _held(first.stdout.readline())
    env = dict(os.environ, TESCONV_HEAVY_LOCK_HELD=str(first.pid))
    started = time.monotonic()
    child = _start(tmp_path, 0, env=env)
    out, _ = child.communicate(timeout=30)
    first.kill()
    assert _held(out) and time.monotonic() - started < 4


@_WINDOWS
def test_jobs_take_the_lock_in_order_of_arrival(tmp_path):
    """Of two waiting jobs the one that queued first runs first."""
    running = _start(tmp_path, 4)
    assert _held(running.stdout.readline())
    early = _start(tmp_path, 1)
    assert "Waiting" in early.stdout.readline()
    late = _start(tmp_path, 0)
    assert "Waiting" in late.stdout.readline()
    early_out, late_out = (job.communicate(timeout=60)[0] for job in (early, late))
    running.wait(timeout=60)
    assert _held(early_out)[1] < _held(late_out)[1]
    assert not list((tmp_path / "queue").glob("*.json"))
