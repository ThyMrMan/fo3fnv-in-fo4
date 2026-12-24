"""Builds run side by side in one round: as many at once as the resource profile's cores and memory hold.

`Slots` holds the machine's heavy-job lock while any of its commands runs, so no export, distant land bake or other
round starts beside them, and gives it back between two when another job waits. Each command's output lines carry
its plugin's name. The commands share this process's job (process_job): stopping the round stops them, and together
they stay within the profile's share of the CPU.

See: docs/fork/fo4_build_resources.md#side-by-side
"""

import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

from core import build_resources, heavy_lock
from core.process_job import cap_cpu
from core.process_memory import job_commits
from core.subprocess_flags import POPEN_FLAGS, call_inherited
from fo4_import.pipeline.eta import PROGRESS

#: Cores of the profile's (build_resources.profile_cores) for each command: most of a build keeps one or two busy.
CORES_EACH = 4


@dataclass(eq=False)
class Job:
    """One step (`what`) of `plugin`: `commands` (argvs) run in `cwd`, each next one only when the last ended with
    code `go_on`, expected to hold `need` bytes."""
    plugin: Path
    what: str
    commands: list
    cwd: Path
    need: int
    go_on: 'int | None' = None


class Slots:
    """Places for jobs to run in, `count` of them (`asked`, else one per CORES_EACH cores)."""

    def __init__(self, asked: int = 0):
        """Nothing running; with several places the round's CPU is capped at the profile's share."""
        self.count = asked or max(1, build_resources.profile_cores() // CORES_EACH)
        #: {future of a running job: the Job}.
        self.running = {}
        self.threads = ThreadPoolExecutor(max_workers=self.count)
        self.printing = threading.Lock()
        self.folder = None
        if self.count > 1:
            self.folder = tempfile.TemporaryDirectory(prefix='side_by_side_')
            os.environ[build_resources.SIDE_ENV] = self.folder.name
            share = build_resources.PROFILES[build_resources.profile_name()].cores
            if share < 1:
                cap_cpu(share)

    def fits(self, need: int) -> bool:
        """Whether a job expected to hold `need` bytes may start now: any when none runs; else with a place
        free, no other job waiting for the lock, all of them within the profile's share of memory, and what they
        have yet to take within the free memory."""
        if not self.running:
            return True
        box = build_resources.machine()
        if len(self.running) >= self.count or not box.free or heavy_lock.waiting():
            return False
        expected = need + sum(job.need for job in self.running.values())
        to_come = max(need, expected - sum(job_commits()))
        share = build_resources.PROFILES[build_resources.profile_name()].memory
        return expected <= box.total * share and to_come <= box.free - build_resources.SPARE_BYTES

    def start(self, job: Job) -> None:
        """Run `job` in a place, holding the machine's heavy-job lock."""
        if not self.running:
            heavy_lock.hold_heavy_lock('fo4_import.pipeline.build_plan --run')
        if self.folder:
            (Path(self.folder.name) / str(id(job))).touch()
        self.running[self.threads.submit(self._run, job)] = job

    def finished(self) -> tuple:
        """(job, exit code, seconds) of the next job to end, waited for."""
        done, _ = wait(self.running, return_when=FIRST_COMPLETED)
        future = done.pop()
        job = self.running.pop(future)
        if not self.running:
            heavy_lock.release_heavy_lock()
        return job, *future.result()

    def close(self) -> None:
        """Let the places go (nothing may run)."""
        self.threads.shutdown()
        if self.folder:
            os.environ.pop(build_resources.SIDE_ENV, None)
            self.folder.cleanup()

    def _run(self, job: Job) -> tuple:
        """(the last exit code, seconds) of `job`'s commands."""
        started, code = time.perf_counter(), 0
        try:
            for argv in job.commands:
                code = self._call(job.plugin.name, argv, job.cwd)
                if code != job.go_on:
                    break
        finally:
            if self.folder:
                (Path(self.folder.name) / str(id(job))).unlink(missing_ok=True)
        return code, time.perf_counter() - started

    def _call(self, name: str, argv: list, cwd: Path) -> int:
        """Run `argv`, its output this process's own with one place, else line by line under `name`; its code."""
        if self.count == 1:
            return call_inherited(argv, cwd=cwd)
        process = subprocess.Popen(argv, cwd=cwd, env={**os.environ, 'PYTHONUNBUFFERED': '1'}, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                                   **POPEN_FLAGS)
        for line in process.stdout:
            self.say(named(name, line.rstrip('\r\n')))
        return process.wait()

    def say(self, line: str) -> None:
        """Print `line` whole, whichever command it is from."""
        with self.printing:
            sys.stdout.write(line + '\n')
            sys.stdout.flush()


def named(name: str, line: str) -> str:
    """Output `line` of `name`'s command, saying so; a PROGRESS line's mark first."""
    if line.startswith(PROGRESS):
        return f'{PROGRESS}{name}: {line.removeprefix(PROGRESS)}'
    return f'[{name}] {line}'
