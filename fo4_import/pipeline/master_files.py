"""What a dependent build asked its masters' data folders (build_inputs.MASTERS), asked again: which of its files a
master ships alike, what it read from them, which meshes they finished, which scripts they hold compiled. The
answers stand for the masters' archives, so a master's rebuild or faces run that leaves them the same leaves the
dependent plugin current.

See: docs/fork/fo4_plugin_layout.md#master-files
"""

import functools
import hashlib
import json
import os
from pathlib import Path

from fo4_import.base.ba2 import Archive
from fo4_import.base.ba2_pack import MAIN_ARCHIVES, archived_names, data_reader
from fo4_import.base.build_files import BOOKS, moved_in
from fo4_import.base.file_stamps import files_under
from fo4_import.pipeline.build_inputs import MASTERS, norm

#: Beside a plugin: {mesh path: [elric_cache.mark(), collision ok]} of each mesh it ships as Elric finished it.
MESHES_SUFFIX = '.meshes.json'
#: The top folders looked for in a master's Main archive too.
ARCHIVED = ('meshes', 'materials')


def key(rel) -> str:
    """Data path `rel`, lower case, '/'-separated."""
    return str(rel).replace(chr(92), '/').lower()


def sha1(raw: 'bytes | None') -> 'str | None':
    """`raw`'s SHA-1; None for None."""
    return None if raw is None else hashlib.sha1(raw).hexdigest()


class MasterFolder:
    """A built master's data folder: its loose files and the Meshes and Materials of its Main archives."""

    def __init__(self, folder):
        """Index `folder`'s loose files and Main archives (the last by name winning)."""
        self.folder, self.digests = Path(folder), {}
        self.loose = {key(os.path.relpath(e.path, folder)): Path(e.path) for e in files_under(self.folder)}
        self.archives = [Archive(p, ARCHIVED) for p in sorted(self.folder.glob(MAIN_ARCHIVES), reverse=True)]

    def size(self, rel: str) -> 'int | None':
        """The size of the file at `rel` (key()), loose before archived; None when it has none."""
        if rel in self.loose:
            return self.loose[rel].stat().st_size
        archive = self._archive(rel)
        return archive and archive.entries[rel.replace('/', chr(92))][2]

    def read(self, rel: str) -> bytes:
        """The bytes of the file at `rel`, which size() found."""
        return self.loose[rel].read_bytes() if rel in self.loose else self._archive(rel).read(rel)

    def digest(self, rel: str) -> str:
        """The SHA-1 of the file at `rel`, read once."""
        if rel not in self.digests:
            self.digests[rel] = sha1(self.read(rel))
        return self.digests[rel]

    def _archive(self, rel: str) -> 'Archive | None':
        """The archive holding `rel`."""
        return next((a for a in self.archives if rel.replace('/', chr(92)) in a.entries), None)


def holder(masters: list, rel: str) -> 'MasterFolder | None':
    """The first of `masters` (the last loaded first) with a file at `rel`."""
    return next((m for m in masters if m.size(rel) is not None), None)


@functools.cache
def fingerprint(folder: str) -> str:
    """A SHA-1 of the path, size and time of every file in data `folder` but its plugins and build records: while
    it stays, so do that folder's answers. Taken once per plan (build_plan.fresh_reads)."""
    rows = sorted((key(os.path.relpath(e.path, folder)), e.stat().st_size, e.stat().st_mtime_ns)
                  for e in files_under(Path(folder)))
    kept = [r for r in rows if not r[0].startswith(BOOKS.lower() + '/') and not r[0].endswith(('.esm', '.esp', '.esl'))]
    return hashlib.sha1(json.dumps(kept).encode()).hexdigest()


def register(folders: list) -> None:
    """The build reads its masters' data `folders`, in load order: their folders and archives are left out of the
    file record, and what it asks of them is logged with their fingerprints."""
    for folder in map(str, folders):
        MASTERS.cover('data', folder)
        MASTERS.prints[folder] = fingerprint(folder)
        MASTERS.covered |= {norm(top) for top, _dirs, _files in os.walk(folder)}
        MASTERS.covered |= {norm(p) for p in Path(folder).glob('*.ba2')}


@functools.lru_cache(maxsize=16)
def _indexed(folder: str, _print: str) -> MasterFolder:
    """MasterFolder of `folder`, indexed again when its fingerprint changes."""
    return MasterFolder(folder)


def forget() -> None:
    """Let every folder read so far go."""
    for memo in (fingerprint, _indexed, _marks):
        memo.cache_clear()


def last_first(folders: list) -> list:
    """The MasterFolder of each of data `folders`, the last loaded first."""
    return [_indexed(str(d), fingerprint(str(d))) for d in reversed(folders)]


def meshes_file(plugin) -> Path:
    """`plugin`'s record of its finished meshes (MESHES_SUFFIX)."""
    return moved_in(Path(plugin).with_name(Path(plugin).name + MESHES_SUFFIX))


@functools.lru_cache(maxsize=32)
def _marks(path: Path, _mtime: int) -> dict:
    """The meshes_file at `path`, read once per file time."""
    return json.loads(path.read_text(encoding='utf-8'))


def finished_meshes(plugins: list, folders: list) -> dict:
    """{mesh path: [mark, ok]} of what those of built `plugins` in `folders` shipped finished, the last one's
    winning; {} unless every such plugin has a record."""
    dirs = {os.path.normcase(os.path.abspath(d)) for d in folders}
    records = [meshes_file(p) for p in plugins if os.path.normcase(os.path.abspath(Path(p).parent)) in dirs]
    if not all(r.is_file() for r in records):
        return {}
    return {rel: mark for r in records for rel, mark in _marks(r, r.stat().st_mtime_ns).items()}


def compiled(names: list, folders: list) -> dict:
    """{script name: whether one of data `folders` holds it compiled}."""
    packed = set().union(*(archived_names(d) for d in folders))
    return {n: key(f'scripts/{n}.pex') in packed or any((Path(d) / 'Scripts' / f'{n}.pex').is_file() for d in folders)
            for n in names}


def _copy_moved(masters: list, rel: str, kept: 'list | None') -> bool:
    """Whether the build's file at `rel` would now be left out (or shipped) where it was not: `kept` is None (no
    master had one there) or [its size, its SHA-1 when a master's had that size, whether it was left out]."""
    found = holder(masters, rel)
    if kept is None:
        return found is not None
    size, digest, left_out = kept
    if found is None:
        return left_out
    same = found.size(rel) == size and (digest is None or found.digest(rel) == digest)
    return same != left_out


def _files_moved(log: dict, folders: list) -> 'str | None':
    """The first file shipped alike or read (MasterLog.copies, files) that `folders` now answer otherwise."""
    masters = last_first(folders)
    rel = next((r for r, kept in log['copies'].items() if _copy_moved(masters, r, kept)), None)
    if rel:
        return f'master file {rel}'
    for folder, asked in log['files'].items():
        read = data_reader(Path(folder))
        rel = next((r for r, digest in asked.items() if sha1(read(r)) != digest), None)
        if rel:
            return f'master file {rel}'
    return None


def moved(log: dict) -> 'str | None':
    """The first answer of the masters' data folders in master `log` (MasterLog.body) that is another now; the
    files only when a folder's fingerprint changed. A record from before these were kept has none."""
    if 'copies' not in log:
        return None
    folders = log['paths'].get('data', [])
    now = finished_meshes(log['paths'].get('plugin', []), folders)
    rel = next((r for r, mark in log['meshes'].items() if now.get(r) != mark), None)
    if rel:
        return f'master mesh {rel}'
    asked = log['compiled']
    held = compiled(list(asked['names']), asked['folders']) if asked['names'] else {}
    name = next((n for n, answer in asked['names'].items() if held[n] != answer), None)
    if name:
        return f'master compiled script {name}'
    same = all(Path(d).is_dir() and fingerprint(d) == kept for d, kept in log['prints'].items())
    return None if same else _files_moved(log, folders)
