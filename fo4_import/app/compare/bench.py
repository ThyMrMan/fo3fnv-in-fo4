"""The work behind the window and the report, off the caller's thread: versions converted in processes, read in threads,
and compared on one thread that owns the off-screen renderer. Each answer is asked for once and kept.

See: docs/fork/fo4_model_compare.md#trials
"""

from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

from fo4_import.app.compare.library import Version
from fo4_import.app.compare.measure import Studio
from fo4_import.app.compare.trial import convert, shown

#: How many read versions are kept; a 2K one with three maps is about 48 MB.
KEPT = 24


class Bench:
    """Versions of one export's objects, converted into `out` by `workers` processes."""

    def __init__(self, export: Path, out: Path, workers: int = 4):
        """Nothing starts until a version is asked for."""
        self.export, self.out, self.studio = Path(export), Path(out), None
        self.converters, self.readers = ProcessPoolExecutor(workers), ThreadPoolExecutor(workers)
        self.drawer = ThreadPoolExecutor(1)
        self.conversions, self.versions, self.measured = {}, {}, {}

    def converted(self, version: Version) -> Future:
        """A Future of why `version` did not convert, empty when it did."""
        key = version.folder, version.model
        if key not in self.conversions:
            self.conversions[key] = self.converters.submit(convert, self.export, self.out, version)
        return self.conversions[key]

    def shown(self, version: Version) -> Future:
        """A Future of `version` as a trial.Shown; it raises ValueError, saying why, when it does not convert."""
        key = version.folder, version.model
        found = self.versions.pop(key, None) or self.readers.submit(self._read, version)
        self.versions[key] = found
        for old in [k for k, f in self.versions.items() if f.done()][:max(0, len(self.versions) - KEPT)]:
            del self.versions[old]
        return found

    def _read(self, version: Version):
        """`version` converted, then read."""
        failed = self.converted(version).result()
        if failed:
            raise ValueError(failed)
        return shown(self.out, version)

    def difference(self, one: Version, other: Version) -> Future:
        """A Future of the measure.Difference of two versions."""
        key = one, other
        if key not in self.measured:
            first, second = self.shown(one), self.shown(other)
            self.measured[key] = self.drawer.submit(lambda: self._studio().difference(first.result(), second.result()))
        return self.measured[key]

    def portrait(self, version: Version, about: Version) -> Future:
        """A Future of `version`'s picture, seen as `about` is."""
        first, second = self.shown(version), self.shown(about)
        return self.drawer.submit(lambda: self._studio().portrait(first.result(), second.result()))

    def _studio(self) -> Studio:
        """The drawer thread's own renderer."""
        self.studio = self.studio or Studio()
        return self.studio

    def close(self) -> None:
        """Drop what waits and end the workers."""
        for pool in (self.readers, self.drawer, self.converters):
            pool.shutdown(wait=False, cancel_futures=True)
