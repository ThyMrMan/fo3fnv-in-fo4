"""What a build does not work out twice: a function's identity (code_identity.save) and a file's SHA-1 (build_inputs.stamps).

See: docs/fork/fo4_build_speed.md#identity-memo
"""

import os
import time

import pytest

from fo4_import.pipeline import build_inputs as BI
from fo4_import.pipeline import code_identity as CI

ONE, TWO = 'one.py::first', 'two.py::second'


def _process(monkeypatch) -> None:
    """Start over as a new process would: nothing looked up, its start now."""
    monkeypatch.setattr(CI, 'STARTED', time.time() + 5)
    monkeypatch.setattr(CI, '_FOUND', {})
    for kept in (CI.identity, CI._memo, CI._parsed_at):
        kept.cache_clear()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repo of two files, `first` naming a constant of its own and `second` one, its cache folder beside it."""
    monkeypatch.setattr(CI, 'ROOT', tmp_path)
    monkeypatch.setattr(CI.data_paths, 'FO4_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(CI, '_maker', lambda: ['this', 'python'])
    (tmp_path / 'one.py').write_text('SIZE = 1\ndef first():\n    return SIZE\n')
    (tmp_path / 'two.py').write_text('NAME = 2\ndef second():\n    return NAME\n')
    _process(monkeypatch)
    yield tmp_path
    for kept in (CI.identity, CI._memo, CI._parsed_at):
        kept.cache_clear()


def test_a_kept_identity_is_taken_until_a_file_it_names_changes(repo, monkeypatch):
    """The next process parses nothing; a changed constant gives its function, and only it, another identity."""
    before = CI.hashes([ONE, TWO])
    CI.save()
    _process(monkeypatch)
    monkeypatch.setattr(CI, 'parsed', None)
    assert CI.hashes([ONE, TWO]) == before
    monkeypatch.undo()
    monkeypatch.setattr(CI, 'ROOT', repo)
    monkeypatch.setattr(CI.data_paths, 'FO4_CACHE', repo / 'cache')
    monkeypatch.setattr(CI, '_maker', lambda: ['this', 'python'])
    (repo / 'one.py').write_text('SIZE = 100\ndef first():\n    return SIZE\n')
    _process(monkeypatch)
    assert set(CI._memo()) == {TWO}
    assert CI.identity(ONE) not in (None, before[ONE]) and CI.identity(TWO) == before[TWO]


def test_an_identity_whose_file_is_gone_is_not_taken(repo, monkeypatch):
    """Whether the file went before it was kept or after."""
    CI.hashes([ONE, TWO])
    (repo / 'one.py').unlink()
    CI.save()
    (repo / 'two.py').unlink()
    _process(monkeypatch)
    assert CI.hashes([ONE, TWO]) == {ONE: None, TWO: None}


def test_kept_identities_of_another_maker_are_not_taken(repo, monkeypatch):
    """Another Python, or a changed code_identity.py, starts over."""
    CI.hashes([ONE])
    CI.save()
    _process(monkeypatch)
    assert set(CI._memo()) == {ONE}
    monkeypatch.setattr(CI, '_maker', lambda: ['this', 'newer python'])
    CI._memo.cache_clear()
    assert CI._memo() == {}


def test_a_known_stamp_stands_while_size_and_time_do(tmp_path):
    """Its SHA-1 is not read again; a rewritten file, one nobody knows and a missing one are looked at."""
    paths = {name: tmp_path / name for name in ('same', 'changed', 'new')}
    for path in paths.values():
        path.write_bytes(b'old')
    known = {str(paths[n]): [*BI.stamp(paths[n])[:2], 'as recorded'] for n in ('same', 'changed')}
    paths['changed'].write_bytes(b'rewritten')
    os.utime(paths['changed'])
    made = BI.stamps([*map(str, paths.values()), str(tmp_path / 'gone')], known)
    assert made == {str(paths['same']): known[str(paths['same'])],
                    **{str(paths[n]): BI.stamp(paths[n]) for n in ('changed', 'new')}}
