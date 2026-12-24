"""One heavy conversion job at a time on this machine, in arrival order.

A second build or export WAITS for the first instead of
racing it for CPU and memory: two pooled stages at once exhaust RAM and die as
`BrokenProcessPool` or a bare `MemoryError`. The lock is a named Windows
mutex held until the process exits, and the kernel releases it however the
holder dies, so a crashed run never leaves a stale lock. A round of builds side by side
(fo4_import.pipeline.side_by_side) holds it for all of them and gives it back between
two when another job waits (waiting, release_heavy_lock).

See: docs/commentary/performance.md#one-heavy-job-at-a-time
"""

import atexit
import json
import os
import sys
import time
from pathlib import Path

#: The mutex every heavy job takes; per logon session, as the agents share one.
MUTEX_NAME = "Local\\TESConversionHeavyJob"

#: Set once held, so a child the holder spawns never waits on its own parent.
HELD_ENV_VAR = "TESCONV_HEAVY_LOCK_HELD"

#: Who holds the lock, `{pid, label, queued, started}`; the holder deletes it on exit.
HOLDER_FILE = Path(__file__).resolve().parent.parent / "logs" / "heavy_job.txt"

#: One `<pid>.json` ticket per waiting job: its label and when it queued.
QUEUE_DIR = HOLDER_FILE.parent / "heavy_queue"

#: How often a waiting job checks its ticket, and says it is still waiting.
_POLL_MS = 2000
_REPORT_S = 5 * 60

_WAIT_OBJECT_0 = 0x0
_WAIT_ABANDONED = 0x80
_WAIT_TIMEOUT = 0x102
_ACQUIRED = (_WAIT_OBJECT_0, _WAIT_ABANDONED)
_QUERY_LIMITED = 0x1000
_STILL_ACTIVE = 259

#: The held mutex's handle, open until release_heavy_lock(): the kernel releases it when the process ends.
_HANDLE = None


def _kernel32():
    """kernel32 with pointer-sized handles for the calls used here."""
    import ctypes
    import ctypes.wintypes as wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, ctypes.c_wchar_p]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    k32.ReleaseMutex.argtypes = [ctypes.c_void_p]
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    return k32


def _runs(k32, pid: int) -> bool:
    """Whether process `pid` is still running."""
    import ctypes.wintypes as wintypes

    handle = k32.OpenProcess(_QUERY_LIMITED, False, pid)
    if not handle:
        return False
    code = wintypes.DWORD()
    ok = k32.GetExitCodeProcess(handle, code)
    k32.CloseHandle(handle)
    return bool(ok) and code.value == _STILL_ACTIVE


def _read(path: Path) -> dict:
    """A ticket, or {} when it is gone or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _holder() -> str:
    """What the holder wrote about itself, or a placeholder."""
    holder = _read(HOLDER_FILE)
    return f"{holder['label']} (pid {holder['pid']})" if holder else "another job"


def _forget_holder() -> None:
    """Delete the holder file at exit, when it still names this process."""
    if _read(HOLDER_FILE).get("pid") == os.getpid():
        HOLDER_FILE.unlink(missing_ok=True)


def _first_in_line(k32, place: float) -> bool:
    """Whether no other running process's ticket holds an earlier place than `place`; dead tickets are deleted."""
    for path in QUEUE_DIR.glob("*.json"):
        ticket = _read(path)
        pid = ticket.get("pid")
        if not pid or pid == os.getpid():
            continue
        if not _runs(k32, pid):
            path.unlink(missing_ok=True)
        elif (ticket.get("queued", 0), pid) < (place, os.getpid()):
            return False
    return True


def snapshot() -> tuple:
    """(running job or None, [queued jobs] in arrival order), live processes only.

    The running job is the holder file's `{pid, label, queued, started}`; each
    queued job is its ticket, `{pid, label, queued}`.
    """
    alive = (lambda pid: bool(pid) and _runs(_kernel32(), pid)) if sys.platform == "win32" else bool
    holder = _read(HOLDER_FILE)
    queued = [_read(path) for path in QUEUE_DIR.glob("*.json")]
    return ((holder if alive(holder.get("pid")) else None),
            sorted((t for t in queued if alive(t.get("pid"))), key=lambda t: t["queued"]))


def waiting() -> bool:
    """Whether another job stands in line for the lock."""
    return bool(snapshot()[1])


def release_heavy_lock() -> None:
    """Give back the lock this process took, on the thread that took it; nothing under another holder."""
    global _HANDLE
    if not _HANDLE:
        return
    _forget_holder()
    os.environ.pop(HELD_ENV_VAR, None)
    k32 = _kernel32()
    k32.ReleaseMutex(_HANDLE)
    k32.CloseHandle(_HANDLE)
    _HANDLE = None


def _queue(k32, handle, label: str, log) -> tuple:
    """Wait in line for the lock, in order of arrival; (final wait status, when this job queued)."""
    place = time.time()
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    ticket = QUEUE_DIR / f"{os.getpid()}.json"
    ticket.write_text(json.dumps({"pid": os.getpid(), "label": label, "queued": place}), encoding="utf-8")
    started, reported, wait_ms = time.monotonic(), None, 0
    try:
        while True:
            status = _WAIT_TIMEOUT
            if _first_in_line(k32, place):
                status = k32.WaitForSingleObject(handle, wait_ms)
            else:
                time.sleep(wait_ms / 1000)
            if status != _WAIT_TIMEOUT:
                return status, place
            if reported is None or time.monotonic() - reported >= _REPORT_S:
                reported = time.monotonic()
                log(f"  Waiting for the running heavy job to finish: {_holder()} "
                    f"({(reported - started) / 60:.0f} min so far)")
                sys.stdout.flush()
            wait_ms = _POLL_MS
    finally:
        ticket.unlink(missing_ok=True)


def hold_heavy_lock(label: str, log=print) -> bool:
    """Take the machine's heavy-job lock until release_heavy_lock() or this process
    ends, waiting for any other holder to finish first. Returns True when held.

    A no-op off Windows, under a holder, or without a mutex: the lock must
    never fail a conversion.
    See: docs/commentary/performance.md#one-heavy-job-at-a-time
    """
    global _HANDLE
    if sys.platform != "win32" or _HANDLE or os.environ.get(HELD_ENV_VAR):
        return bool(_HANDLE or os.environ.get(HELD_ENV_VAR))
    k32 = _kernel32()
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return False
    status, place = _queue(k32, handle, label, log)
    if status not in _ACQUIRED:
        return False
    _HANDLE = handle
    os.environ[HELD_ENV_VAR] = str(os.getpid())
    try:
        HOLDER_FILE.parent.mkdir(parents=True, exist_ok=True)
        HOLDER_FILE.write_text(json.dumps({"pid": os.getpid(), "label": label, "queued": place,
                                           "started": time.time()}), encoding="utf-8")
        atexit.register(_forget_holder)
    except OSError:
        pass
    return True
