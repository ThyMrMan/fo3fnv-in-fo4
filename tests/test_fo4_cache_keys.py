"""Cache keys that hold: a site's code record keeps what per-process memos ran for it, versioned sites, their
honesty check, and pruning entries no lookup takes.

See: docs/fork/fo4_build_speed.md#keys
"""

import functools
import hashlib
import json
import os
import threading
import time

import numpy as np
import pytest

from fo4_import.base import source_fault as SF
from fo4_import.pipeline import elric_cache as EC
from fo4_import.pipeline import ran_code as RC
from fo4_import.pipeline import work_cache as WC
from tests import fo4_versions as V

HERE = 'tests/test_fo4_cache_keys.py::'
#: The per-process memo _memoized fills.
_MEMO = {}


def _expensive() -> int:
    """A repo function that only a memo's first fill runs."""
    return 7


def _memoized() -> int:
    """_expensive()'s value, worked out once per process (_MEMO)."""
    if 'value' not in _MEMO:
        _MEMO['value'] = _expensive()
    return _MEMO['value']


def _entry_value(n: int) -> int:
    """One entry's value, read through the memo."""
    return _memoized() + n


def _record_of(cache, site: str, inputs: tuple) -> dict:
    """The code record of `site`'s entry for `inputs` in work cache `cache`."""
    name = WC.key(site, inputs)
    return json.loads(WC.ran_path(cache / site / name[:2] / name).read_text(encoding='utf-8'))


@pytest.fixture
def cache(tmp_path, monkeypatch):
    """An empty work cache and memo."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    monkeypatch.setattr(RC, 'SITES', {})
    _MEMO.clear()
    return tmp_path / 'work'


def test_a_memo_filled_for_entry_one_is_in_entry_two_record(cache):
    """The memoized helper runs during entry 1 only, yet entry 2 of the same site records it."""
    for n in (1, 2):
        assert WC.cached('memo_site', __name__, (n,), functools.partial(_entry_value, n)) == 7 + n
    entry_two = _record_of(cache, 'memo_site', (2,))
    assert HERE + '_expensive' in entry_two and HERE + '_entry_value' in entry_two


def test_ran_while_keeps_sites_apart(cache):
    """ran_while's site is the code its maker runs: another maker's record holds none of this one's memo work."""
    _, first = RC.ran_while(lambda: _entry_value(1))
    _, second = RC.ran_while(lambda: _entry_value(2))
    _, again = RC.ran_while(functools.partial(_entry_value, 3))
    assert HERE + '_expensive' in first and HERE + '_expensive' not in second | again


def _threaded() -> int:
    """A repo function another thread starts first."""
    return 1


def test_a_capture_keeps_only_its_own_threads_starts(cache):
    """A function another thread starts during a capture is not in it; the capture's own later call of it is."""
    with RC.capture() as seen:
        other = threading.Thread(target=_threaded)
        other.start()
        other.join()
        before = HERE + '_threaded' in seen
        _threaded()
    assert not before and HERE + '_threaded' in seen


def _alone_entry(n: int) -> int:
    """Entry `n`'s value; entry 1 alone also asks source_fault (another file)."""
    if n == 1:
        SF.faulted('x')
    return _entry_value(n)


def test_ran_alone_keeps_a_memos_work_not_another_entrys_code(cache):
    """Entry 2's record holds the memo fill entry 1 ran (a file entry 2 runs in) but not source_fault, which only
    entry 1 ran."""
    _, first = RC.ran_alone(functools.partial(_alone_entry, 1))
    _, second = RC.ran_alone(functools.partial(_alone_entry, 2))
    fault = 'fo4_import/base/source_fault.py::faulted'
    assert fault in first and HERE + '_expensive' in first
    assert fault not in second and HERE + '_expensive' in second


def test_a_versioned_entry_keys_on_its_version_alone(cache):
    """A versioned value is kept whatever code ran, with an empty code record; a new version makes it again."""
    made = []
    make = lambda: made.append(1) or len(made)
    assert WC.versioned('site', 1, (b'in',), make) == 1 == WC.versioned('site', 1, (b'in',), make)
    assert WC.versioned('site', 2, (b'in',), make) == 2
    assert _record_of(cache, 'site', WC.versioned_inputs(1, (b'in',))) == {}


@pytest.fixture
def records(tmp_path, monkeypatch):
    """An empty reference record folder; recording off."""
    monkeypatch.setattr(V, 'RECORDS', tmp_path / 'versions')
    monkeypatch.delenv(V.RECORD_ENV, raising=False)
    return monkeypatch


def _record(monkeypatch, version, references: dict) -> None:
    """Record `references` under `version`."""
    monkeypatch.setenv(V.RECORD_ENV, '1')
    with pytest.raises(pytest.skip.Exception):
        V.check('site', version, references)
    monkeypatch.delenv(V.RECORD_ENV)


def _refs(a_in: bytes, a_out, b_out) -> dict:
    """References 'a' (inputs `a_in`, value `a_out`) and 'b' (value `b_out`)."""
    return {'a': ((a_in, 1), lambda: a_out), 'b': ((b'b',), lambda: b_out)}


def test_the_version_check_fails_a_change_under_the_same_version(records):
    """Same results pass; a changed result under the same version and inputs fails, and recording it is refused;
    a bumped version needs the references recorded again, then passes."""
    _record(records, 1, _refs(b'a', np.arange(3.0), {'x', 'y'}))
    V.check('site', 1, _refs(b'a', np.arange(3.0), {'y', 'x'}))
    changed = _refs(b'a', np.arange(3.0) + 1e-15, {'x', 'y'})
    with pytest.raises(AssertionError, match='bump the version'):
        V.check('site', 1, changed)
    records.setenv(V.RECORD_ENV, '1')
    with pytest.raises(AssertionError, match='bump the version'):
        V.check('site', 1, changed)
    records.delenv(V.RECORD_ENV)
    with pytest.raises(AssertionError, match='not recorded'):
        V.check('site', 2, changed)
    _record(records, 2, changed)
    V.check('site', 2, changed)


def test_new_inputs_are_recorded_not_judged(records):
    """A reference whose inputs changed says nothing about the version: it fails until recorded, and recording it
    under the same version is allowed."""
    _record(records, 1, _refs(b'a', 1, 2))
    with pytest.raises(AssertionError, match=r"\['a'\] not recorded"):
        V.check('site', 1, _refs(b'new', 5, 2))
    _record(records, 1, _refs(b'new', 5, 2))
    V.check('site', 1, _refs(b'new', 5, 2))


def test_digest_tells_float_bits_and_ignores_set_order():
    """-0.0 and 0.0 differ, as do arrays of other types; set order does not count."""
    assert V.digest(0.0) != V.digest(-0.0) and V.digest(np.zeros(2)) != V.digest(np.zeros(2, np.float32))
    assert V.digest(frozenset(('a', 'b', 'c'))) == V.digest(frozenset(('c', 'b', 'a')))


def _finish_stand_in(data: bytes) -> tuple:
    """Stand in for elric_cache.finished: `data` with b'+' appended, covered."""
    return True, data + b'+'


def test_a_finished_mesh_keeps_the_code_that_ran_finishing_it(cache, tmp_path, monkeypatch):
    """elric_finish's entry keys on the mesh bytes; its record is what ran finishing (the stand-in), not every
    function of nif.hknp_write's import tree."""
    monkeypatch.setattr(EC, 'finished', _finish_stand_in)
    mesh = tmp_path / 'a.nif'
    mesh.write_bytes(b'a')
    assert EC.finish([mesh]) == [] and mesh.read_bytes() == b'a+'
    record = _record_of(cache, 'elric_finish', (hashlib.sha1(b'a').digest(),))
    assert HERE + '_finish_stand_in' in record and not any(k.startswith('fo4_import/base/') for k in record)


def _put(path, text: str = 'x') -> None:
    """Write `text` to `path`, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def test_prune_drops_unnamed_sites_and_unrecorded_entries(cache):
    """Sites no code names go whole; an entry with no code record and a partial go; a recorded entry, a versioned
    one (empty record) and their records stay."""
    for site in ('bordered_map', 'normal_dds'):
        _put(cache / site / 'ab' / 'abcd')
    kept = [cache / 'spec_map' / 'ab' / 'ab01', cache / 'spec_map' / 'ab' / 'ab01.ran',
            cache / 'tint_fit' / 'cd' / 'cd01', cache / 'tint_fit' / 'cd' / 'cd01.ran']
    for path in kept:
        _put(path, '{}' if path.suffix == '.ran' else 'x')
    for path in (cache / 'spec_map' / 'ab' / 'ab02', cache / 'tint_fit' / 'cd' / 'cd02.1234.tmp'):
        _put(path)
    assert WC.prune_unnamed(cache) == ['bordered_map', 'normal_dds']
    assert WC.prune_unrecorded((cache, cache / 'missing')) == 2
    assert sorted(p for p in cache.rglob('*') if p.is_file()) == sorted(kept)


def test_a_used_entry_and_its_record_are_marked_only_when_old(cache):
    """mark_used touches an entry and its code record when MARK_EVERY old, and neither when fresh."""
    entry = cache / 'spec_map' / 'ab' / 'ab01'
    for path in (entry, WC.ran_path(entry)):
        _put(path, 'x')
        os.utime(path, (1.0, 1.0))
    WC.mark_used(entry, time.time())
    assert entry.stat().st_mtime == 1.0 == WC.ran_path(entry).stat().st_mtime
    WC.mark_used(entry, 1.0)
    assert entry.stat().st_mtime > 1.0 and WC.ran_path(entry).stat().st_mtime > 1.0
