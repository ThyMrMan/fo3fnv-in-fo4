"""Pool workers must start with one BLAS thread each.

See: docs/commentary/performance.md#blas-threads-commit
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.subprocess_flags import configure_multiprocessing

#: What a fresh process holds after loading the build, in MB: under 150 with one math thread, over 1,000 with 16.
MOST_LOADED = 400


def test_blas_threads_default_to_one(monkeypatch):
    """With nothing set, workers inherit OPENBLAS_NUM_THREADS=1."""
    monkeypatch.delenv('OPENBLAS_NUM_THREADS', raising=False)
    configure_multiprocessing()
    assert os.environ['OPENBLAS_NUM_THREADS'] == '1'


def test_user_blas_threads_win(monkeypatch):
    """A value the user already set is kept."""
    monkeypatch.setenv('OPENBLAS_NUM_THREADS', '4')
    configure_multiprocessing()
    assert os.environ['OPENBLAS_NUM_THREADS'] == '4'


@pytest.mark.skipif(sys.platform != 'win32', reason='reads committed memory through kernel32')
def test_the_builds_own_process_reserves_no_math_buffers():
    """A process that loads the build with nothing set holds little memory: the setting is made before numpy loads."""
    code = ('import fo4_import.pipeline.run; from core.process_memory import own_commit; '
            'print(own_commit() >> 20)')
    env = {k: v for k, v in os.environ.items() if k != 'OPENBLAS_NUM_THREADS'}
    done = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parent.parent, env=env,
                          capture_output=True, text=True, check=True)
    assert int(done.stdout.split()[-1]) < MOST_LOADED
