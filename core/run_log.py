"""One log file per run: logs/run-<date>-<time>-<plugin>.log.

The app opens it, writes every line its steps print, and deletes the oldest
beyond DEFAULT_RUNS_KEPT; it names the file in TESCONV_RUN_LOG for the steps.
Nothing here may fail a conversion: every file error means no log.

See: docs/commentary/core_run_log.md
"""

from __future__ import annotations

import os
import time
from pathlib import Path

#: Names the run log the app opened, for the steps it starts.
RUN_LOG_ENV_VAR = "TESCONV_RUN_LOG"

#: Overrides the logs/ directory, so a test never writes beside a live run.
LOGS_DIR_ENV_VAR = "TESCONV_LOGS_DIR"

#: How many runs' logs are kept.
DEFAULT_RUNS_KEPT = 20

#: Stands in for the plugin in a name when a run converts no plugin.
NO_PLUGIN = "global"

_RULE = "-" * 60

_STAMP_FORMAT = "%Y%m%d-%H%M%S"
_NAME_GLOB = "run-*.log"

#: A gap at or above this many seconds is marked, so a slow step is greppable.
SLOW_GAP_SECONDS = 10.0

#: Marks a line whose gap reached SLOW_GAP_SECONDS.
SLOW_MARK = "*"

_ELAPSED_WIDTH = 9

#: Fits "+3600.0" -- a gap longer than an hour is one stage, not a column bug.
_DELTA_WIDTH = 7


def format_stamp(elapsed: float, delta: float) -> str:
    """The `[elapsed +gap]` profiling prefix for one logged line.

    `elapsed` is seconds since the run began, `delta` the gap since the
    previous line; a gap of at least SLOW_GAP_SECONDS carries SLOW_MARK.

    See: docs/commentary/core_run_log.md#profiling-timestamps
    """
    total = max(0.0, elapsed)
    clock = f"{int(total) // 60}:{int(total) % 60:02d}.{int(total * 10) % 10}"
    gap = f"+{max(0.0, delta):.1f}"
    mark = SLOW_MARK if delta >= SLOW_GAP_SECONDS else " "
    return f"[{clock:>{_ELAPSED_WIDTH}} {gap:>{_DELTA_WIDTH}}{mark}] "


def logs_root(default) -> Path:
    """Where run logs go: TESCONV_LOGS_DIR if set, else `default`."""
    return Path(os.environ.get(LOGS_DIR_ENV_VAR) or default)


def plugin_label(name: str | None) -> str:
    """`name` reduced to filename-safe characters, or NO_PLUGIN if empty."""
    kept = "".join(c if (c.isalnum() or c in "._- ") else "_"
                   for c in (name or "").strip())
    return kept.strip(" .") or NO_PLUGIN


def log_name(plugin: str | None, when: float | None = None) -> str:
    """Filename for a run on `plugin` started at `when` (default: now)."""
    stamp = time.strftime(_STAMP_FORMAT,
                          time.localtime(time.time() if when is None else when))
    return f"run-{stamp}-{plugin_label(plugin)}.log"


def free_log_path(logs_dir, plugin: str | None) -> Path:
    """An unused log path for a run on `plugin`, now.

    The stamp resolves to the second, and two runs of a fast stage can start
    within one; a suffix keeps the later one from overwriting the earlier.
    """
    logs = Path(logs_dir)
    base = log_name(plugin)
    path = logs / base
    for n in range(2, 100):
        if not path.exists():
            return path
        path = logs / f"{base[:-len('.log')]}-{n}.log"
    return path


def _sort_key(path: Path):
    """Chronological key for a run log: its name, then mtime as a tiebreak."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (path.name, mtime)


def existing_logs(logs_dir) -> list[Path]:
    """Every run log present, NEWEST FIRST.  Never raises.

    Ordered by name, which the leading timestamp makes chronological, with
    mtime as the tiebreak for hand-renamed files.
    """
    try:
        return sorted(Path(logs_dir).glob(_NAME_GLOB), key=_sort_key,
                      reverse=True)
    except OSError:
        return []


def prune(logs_dir, keep: int = DEFAULT_RUNS_KEPT) -> bool:
    """Delete all but the `keep - 1` newest logs, making room for a new one.

    `keep - 1` because the caller is about to add one; pruning to `keep` would
    leave `keep + 1` on disk.  Deleting rather than renaming means an existing
    log's name never changes, so a path the user opened stays valid.  A file
    locked by an editor is skipped, the rest still pruned.

    Returns True if a new log may be opened.  Never raises.
    """
    if keep <= 0:
        return False
    try:
        Path(logs_dir).mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    for path in existing_logs(logs_dir)[max(0, keep - 1):]:
        try:
            path.unlink()
        except OSError:
            pass
    return True


class RunLog:
    """A single run's log file: header, verbatim lines, footer.

    Line-buffered and flushed per line -- a log that only reaches disk on
    clean exit is empty exactly when it matters most (a crash or a hang).  The
    cost is nothing next to a stage that saturates every core for minutes.
    """

    def __init__(self, path, header: dict | None = None):
        self.path = Path(path)
        self._fh = None
        self._start = time.time()
        self._last = self._start
        try:
            self._fh = open(self.path, "w", encoding="utf-8",
                            errors="replace", newline="\n")
        except OSError:
            self._fh = None
            return
        self._write_header(header or {})

    @property
    def active(self) -> bool:
        return self._fh is not None

    def _raw(self, text: str):
        if self._fh is None:
            return
        try:
            self._fh.write(text)
            self._fh.flush()
        except (OSError, ValueError):
            # The disk filled, or the handle died.  Stop trying; a conversion
            # must never fail because its log could not be written.
            try:
                self._fh.close()
            except (OSError, ValueError):
                pass
            self._fh = None

    def _write_header(self, header: dict):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._start))
        lines = ["# TESRACT run log", f"# Started:  {stamp}"]
        for key, value in header.items():
            if value in (None, ""):
                continue
            lines.append(f"# {key + ':':9} {value}")
        lines.append(f"# {'Columns:':9} [elapsed +gap] -- "
                     f"{SLOW_MARK} marks a gap over {SLOW_GAP_SECONDS:.0f}s")
        lines.append(_RULE)
        self._raw("\n".join(lines) + "\n")

    def write_line(self, line: str):
        """Append one line, prefixed with its elapsed/gap profiling stamp.

        The text is otherwise verbatim -- tags are presentation, and only the
        stamp is added, so the log stays a faithful record of the run's output.
        """
        now = time.time()
        stamp = format_stamp(now - self._start, now - self._last)
        self._last = now
        self._raw(stamp + line.rstrip("\r\n") + "\n")

    def close(self, status: str | None = None):
        """Write the footer and close.

        A run killed mid-flight simply has no footer, which is itself the
        signal that it did not terminate cleanly.
        """
        if self._fh is None:
            return
        elapsed = time.time() - self._start
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        tail = f"# Finished: {stamp}  ({format_elapsed(elapsed)})"
        if status:
            tail += f"  {status}"
        self._raw(_RULE + "\n" + tail + "\n")
        try:
            self._fh.close()
        except (OSError, ValueError):
            pass
        self._fh = None

    # Context-manager sugar so a CLI run closes on any exit path.
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close("EXIT: OK" if exc_type is None else f"EXIT: {exc_type.__name__}")
        return False


def format_elapsed(seconds: float) -> str:
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"
