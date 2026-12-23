"""Cached work made ahead in worker processes: only what no cache keeps is sent, and only when there is enough of it;
a failure is the build's own; what a kept value was made by counts as run by whoever reads it.

See: docs/fork/fo4_build_speed.md#items-pool
See: docs/fork/fo4_build_speed.md#items-kept-code
"""

import json
import os

import pytest

from fo4_import.base.source_fault import SourceFault
from fo4_import.pipeline import ran_code
from fo4_import.pipeline import work_cache as WC
from fo4_import.pipeline import work_pool as WP

SITE = 'pool_test'


def _double(number: int) -> tuple:
    """The work: twice `number`, with the process that made it; 13 fails."""
    if number == 13:
        raise ValueError('unlucky')
    return number * 2, os.getpid()


def _job(number: int) -> tuple:
    """One job: _double() of `number`, kept in the work cache."""
    return WC.standing(SITE, __name__, (number,), lambda: _double(number))


def _maker(base: int):
    """A worker's job function, on numbers counted from `base`."""
    return lambda number: _job(base + number - base)


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    """An empty work cache for each test."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path)


def test_workers_make_what_is_not_kept_and_the_build_then_reads_it():
    """Of six jobs, the one kept here stays; the other five are made in other processes and read back here."""
    here = _job(1)
    assert WP.fill([1, 2, 3, 4, 5, 6], _job, (_maker, (0,)), 'jobs') == 5
    assert _job(1) == here == (2, os.getpid())
    made = [_job(n) for n in (2, 3, 4, 5, 6)]
    assert [value for value, _ in made] == [4, 6, 8, 10, 12] and os.getpid() not in {pid for _, pid in made}


def test_nothing_is_sent_when_all_is_kept_or_too_little_is_missing(monkeypatch):
    """No pool starts for kept jobs, nor for fewer than FEWEST missing ones."""
    monkeypatch.setattr(WP.concurrent.futures, 'ProcessPoolExecutor', None)
    kept = list(range(20, 26))
    for number in kept:
        _job(number)
    assert WP.fill(kept, _job, (_maker, (0,)), 'jobs') == 0
    assert WP.fill(kept + [30, 31, 32], _job, (_maker, (0,)), 'jobs') == 0 and WC.current(SITE, (30,)) is None


def test_a_job_that_fails_in_a_worker_fails_again_in_the_build():
    """The pool goes on past a failing job, whose error the build meets in its own turn."""
    assert WP.fill([11, 12, 13, 14], _job, (_maker, (0,)), 'jobs') == 4
    assert _job(14)[0] == 28
    with pytest.raises(ValueError, match='unlucky'):
        _job(13)


def test_a_job_at_a_faulty_source_file_is_not_sent():
    """A SourceFault met on kept values alone is the build's to count, not a worker's to make."""
    def faulty(_job):
        """A job whose source file is broken."""
        raise SourceFault('a.nif', 'broken')
    assert WP.kept(faulty, 1)


def test_inside_kept_only_nothing_is_made():
    """cached() work not kept raises NotKept and stores nothing; outside the block it is made."""
    with ran_code.kept_only(), pytest.raises(ran_code.NotKept):
        _job(40)
    assert WC.current(SITE, (40,)) is None and _job(40)[0] == 80
    with ran_code.kept_only():
        assert _job(40)[0] == 80


def test_reading_a_kept_value_counts_the_code_that_made_it_as_run():
    """A value read from the cache puts its makers in RAN and in any open capture, as making it would, so the
    plugin's inputs record names them."""
    _job(50)
    entry = next(p for p in WC.CACHE.rglob('*.ran'))
    makers = set(json.loads(entry.read_text(encoding='utf-8')))
    assert any(key.endswith('_double') for key in makers)
    ran_code.RAN.difference_update(makers)
    with ran_code.capture() as seen:
        WC.standing(SITE, __name__, (50,), None, read=False)
    assert makers <= seen and makers <= ran_code.RAN
