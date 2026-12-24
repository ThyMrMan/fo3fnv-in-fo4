"""Files written whole: a reader, or another build writing the same one, never sees half of one.

See: docs/fork/fo4_build_speed.md#shared-writes
"""

import contextlib
import os
import threading
import time
from pathlib import Path

#: Seconds a reader waits out other processes replacing its file, and between its tries.
READ_WAIT, READ_AGAIN = 10.0, 0.01


def read_whole(path: Path) -> bytes:
    """`path`'s bytes, read again while another process is replacing it (Windows refuses the open meanwhile);
    PermissionError after READ_WAIT."""
    until = time.monotonic() + READ_WAIT
    while True:
        try:
            return Path(path).read_bytes()
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(READ_AGAIN)


def mark(path: Path) -> None:
    """Give `path` the time now, unless another process is just replacing it."""
    with contextlib.suppress(PermissionError):
        os.utime(path)


def replace_with(target: Path, data: bytes) -> bool:
    """Write `data` to `target` through a temporary file of this thread's own; False when another process holds
    `target` open (two storing the same thing), its copy standing."""
    target = Path(target)
    partial = target.with_suffix(f'.{os.getpid()}.{threading.get_ident()}.tmp')
    partial.write_bytes(data)
    try:
        partial.replace(target)
    except PermissionError:
        partial.unlink(missing_ok=True)
        if not target.exists():
            raise
        return False
    return True
