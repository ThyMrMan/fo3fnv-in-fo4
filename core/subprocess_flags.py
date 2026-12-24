"""Starting child processes without a console window each, and Windows tools through Wine elsewhere.

Every `subprocess` call takes `**POPEN_FLAGS`; a process that makes a pool
calls `configure_multiprocessing()` first. A bundled .exe goes through
`windows_cmd(cmd)`, which adds `wine` off Windows, and each absolute path
argument through `to_wine_path()`: these tools read a leading `/` as a switch.
"""
import os
import shutil
import subprocess
import sys

__all__ = [
    "POPEN_FLAGS",
    "configure_multiprocessing",
    "utf8_output",
    "windows_cmd",
    "call_inherited",
    "to_wine_path",
]

# Flags to hide the console window of any subprocess we spawn on Windows.
POPEN_FLAGS: dict = {}
if sys.platform == "win32":
    POPEN_FLAGS["creationflags"] = subprocess.CREATE_NO_WINDOW

_mp_configured = False


def utf8_output() -> None:
    """Write this process's output, and every Python child's, as UTF-8 with what it cannot hold replaced: a line
    printed never raises, whatever the console or file it goes to.
    See: docs/fork/fo4_chain.md#output
    """
    os.environ['PYTHONIOENCODING'] = 'utf-8:replace'
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)


def configure_multiprocessing() -> None:
    """Make ``multiprocessing`` spawn console-less Python workers on Windows.

    ``multiprocessing`` re-launches the interpreter for each worker. Point it at
    ``pythonw.exe`` (the console-less interpreter) so spawned workers do not each
    pop a console window. Also defaults ``OPENBLAS_NUM_THREADS`` to 1 so each
    process's BLAS does not reserve per-core buffers. Idempotent; the
    interpreter swap is Windows-only.

    See: docs/commentary/performance.md#blas-threads-commit
    """
    global _mp_configured
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    if _mp_configured or sys.platform != "win32":
        return

    import multiprocessing

    try:
        multiprocessing.set_executable(_worker_executable())
    except (RuntimeError, OSError):
        pass

    _mp_configured = True


def _worker_executable() -> str:
    """The console-less ``pythonw.exe`` of the BASE interpreter, else
    ``sys.executable``. A venv's ``pythonw.exe`` is a redirector stub whose
    re-launch drops the pool's handles, so workers die at start; the base one
    is told the venv by ``__PYVENV_LAUNCHER__``, as CPython's spawner does.

    See: docs/commentary/performance.md#venv-pool-workers
    """
    exe = sys.executable
    base = getattr(sys, "_base_executable", exe) or exe
    candidate = os.path.join(os.path.dirname(base), "pythonw.exe")
    if not exe.lower().endswith("python.exe") or not os.path.isfile(candidate):
        return exe
    if os.path.normcase(base) != os.path.normcase(exe):
        os.environ["__PYVENV_LAUNCHER__"] = exe
    return candidate


_wine_bin = None
_wine_checked = False


def _find_wine() -> 'str | None':
    global _wine_bin, _wine_checked
    if not _wine_checked:
        _wine_checked = True
        _wine_bin = shutil.which('wine')
    return _wine_bin


def windows_cmd(cmd: list) -> list:
    """Wrap a command that invokes a bundled Windows ``.exe`` so it also runs
    off Windows, under Wine. No-op on Windows, and no-op for any command whose
    executable is not a ``.exe`` (e.g. ``ffmpeg``, which ships native Linux
    builds) — so callers never need their own ``sys.platform`` guard, exactly
    like ``POPEN_FLAGS`` above.

    Raises ``FileNotFoundError`` with install instructions if wine is required
    but not on PATH, rather than letting Wine's absence surface as a confusing
    "No such file or directory: 'wine'" from deep inside subprocess.
    """
    if sys.platform == 'win32':
        return list(cmd)
    exe = str(cmd[0])
    if not exe.lower().endswith('.exe'):
        return list(cmd)
    wine = _find_wine()
    if not wine:
        raise FileNotFoundError(
            f"wine not found on PATH -- required to run the bundled Windows "
            f"tool {exe!r} on this platform. Install it (e.g. `apt install "
            f"wine` / `pacman -S wine` / `brew install --cask wine-stable`)."
        )
    return [wine, exe] + list(cmd[1:])


def call_inherited(cmd: list, **kwargs) -> int:
    """``subprocess.call(cmd)`` writing to this process's own stdout and stderr, handed over explicitly; the exit code.

    A pythonw.exe parent passes a child no standard handles unless told, so the child's output and traceback vanish.
    See: docs/fork/fo4_gui.md#child-output
    """
    streams = {}
    for name in ('stdout', 'stderr'):
        stream = getattr(sys, name)
        try:
            stream.flush()
            stream.fileno()
        except (AttributeError, OSError, ValueError):
            continue
        streams[name] = stream
    return subprocess.call(cmd, **streams, **kwargs, **POPEN_FLAGS)


def to_wine_path(path) -> str:
    """Render an absolute path the way Wine's guest argv-parsers need it: a
    ``Z:`` drive prefix and backslash separators.

    No-op on Windows and on non-absolute-POSIX-path input (flags, bare verbs
    like 'convert'). See the module docstring — this is for ARGUMENTS to a
    handful of legacy Windows console tools whose own argument parser (not
    Win32's file APIs, which tolerate '/') breaks on a plain '/'-leading path.
    """
    s = str(path)
    if sys.platform == 'win32' or not s.startswith('/'):
        return s
    return 'Z:' + os.path.abspath(s).replace('/', '\\')
