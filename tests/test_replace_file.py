"""A finished file waits for the one it replaces while another program has that open.

See: docs/fork/fo4_build_resources.md#replace-when-free
"""
import mmap
import sys
import threading

import pytest

from core.replace_file import replace_when_free

windows_only = pytest.mark.skipif(sys.platform != 'win32', reason='only Windows refuses to replace an open file')


def _mapped(tmp_path):
    """(new file, the file it replaces, that file mapped as a viewer or a build's reader holds it)."""
    new, target = tmp_path / 'a.esm.tmp', tmp_path / 'a.esm'
    new.write_bytes(b'new')
    target.write_bytes(b'old')
    with target.open('rb') as f:
        return new, target, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)


def test_a_free_or_missing_target_is_replaced_at_once(tmp_path, capsys):
    """Nothing is printed and the new file is gone from its own name."""
    for _ in range(2):
        (tmp_path / 'b.tmp').write_bytes(b'new')
        replace_when_free(tmp_path / 'b.tmp', tmp_path / 'b')
    assert (tmp_path / 'b').read_bytes() == b'new' and not (tmp_path / 'b.tmp').exists()
    assert capsys.readouterr().out == ''


@windows_only
def test_a_file_let_go_in_time_is_replaced(tmp_path, capsys):
    """The wait is said once and ends when the other program closes the file."""
    new, target, held = _mapped(tmp_path)
    threading.Timer(0.3, held.close).start()
    replace_when_free(new, target, patience=20, pause=0.05)
    assert target.read_bytes() == b'new' and capsys.readouterr().out.count('is open in another program') == 1


@windows_only
def test_a_file_never_let_go_is_named_and_kept(tmp_path):
    """The old file stays whole and the unfinished one is removed."""
    new, target, held = _mapped(tmp_path)
    with pytest.raises(PermissionError, match='another program has it open'):
        replace_when_free(new, target, patience=0.2, pause=0.05)
    held.close()
    assert target.read_bytes() == b'old' and not new.exists()
