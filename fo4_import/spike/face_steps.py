"""One step of a face (its head, refit, skin, or all of them) with everything it depends on, for its work cache entry:
the records and files it read through the worker's Sources, the other files it read, and the code that ran.

An entry's value starts with {record or file of Sources: digest}, then {other file: digest}, its files
{path under Data: bytes} and the step's own value; it is used while everything listed and the code are unchanged.

See: docs/fork/fo4_facegen_plan.md#own-cache
See: docs/fork/fo4_facegen_plan.md#skin-cache
"""

import functools
import hashlib
import os
import pickle
import tempfile
from dataclasses import dataclass
from pathlib import Path

from asset_convert import paths as data_paths
from asset_convert.sources.source_registry import REGISTRY_NAME
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.face import calibration, facegeom
from fo4_import.pipeline import file_access, work_cache
from fo4_import.pipeline.ran_code import ran_while

#: How files read that are no input of a face end: code, and the source registry (every mod added changes it).
NO_INPUT = ('.py', '.pyc', '.pyd', '.dll', os.sep + REGISTRY_NAME)


@dataclass
class Step:
    """A step's `value` and `files` {path under Data: bytes} (None: no face), what it read and the code that made it
    (module doc), and why the work cache could not give it ('' when it did)."""

    value: object
    files: 'dict | None'
    read: dict
    outside: dict
    ran: dict
    why: str = ''


def held(rec: 'facegeom.Rec | None') -> bytes:
    """A record's owner, signature and subrecords as bytes (b'' for none)."""
    return pickle.dumps((rec.owner, rec.sig, rec.subs)) if rec else b''


def digest(src: facegeom.Sources, item) -> 'str | None':
    """SHA-1 of `item` (Sources.seen) in `src`; a person's record as it is now."""
    return hashlib.sha1(held(src.records[item])).hexdigest() if npc_record(src, item) else _unchanging(src, item)


@functools.cache
def _unchanging(src: facegeom.Sources, item) -> 'str | None':
    """SHA-1 of what `src` holds for `item` (Sources.seen: a record's (owner, local id), or a file), read once per
    worker; None if absent. Not for a person's record, which the refit changes."""
    try:
        data = held(src.records.get(item)) if isinstance(item, tuple) else src.stored(item)
    except (OSError, KeyError):
        return None
    return hashlib.sha1(data).hexdigest()


def npc_record(src: facegeom.Sources, item) -> bool:
    """Whether `item` (Sources.seen) is an NPC_ record."""
    return isinstance(item, tuple) and getattr(src.records.get(item), 'sig', None) == b'NPC_'


def reading(src: facegeom.Sources, make) -> tuple:
    """(make()'s value, {item: digest} of what it read (Sources.seen) and what earlier work in this process read,
    which a memo may hold, but other NPCs' records).
    See: docs/fork/fo4_facegen_plan.md#own-cache
    """
    earlier = set(src.seen)
    src.seen.clear()
    try:
        value = make()
    finally:
        mine = set(src.seen)
        src.seen |= earlier
    used = mine | {item for item in earlier if not npc_record(src, item)}
    return value, {item: digest(src, item) for item in used}


def recorded(src: facegeom.Sources, make) -> tuple:
    """(make()'s value, the Step's read, outside and ran, paths it wrote)."""
    ((value, ran), reads, writes), read = reading(
        src, functools.partial(file_access.opened, functools.partial(ran_while, make)))
    return value, read, outside(reads, src), ran, writes


def read_inputs(paths) -> list:
    """The read files `paths` that are inputs of a face, sorted: not NO_INPUT, nor a file builds keep for themselves
    in their cache folder (code_identity.json); the calibrated bases there are inputs.
    See: docs/fork/fo4_facegen_plan.md#skin-misses
    """
    cache = os.path.normcase(os.path.abspath(data_paths.FO4_CACHE)) + os.sep
    bases = {os.path.normcase(os.path.abspath(p)) for p in calibration.base_paths()}
    return [p for p in sorted(paths) if not p.endswith(NO_INPUT) and (p in bases or not p.startswith(cache))]


def outside(paths, src: facegeom.Sources) -> dict:
    """{path: SHA-1} of read_inputs(`paths`) outside `src`'s folders, Data and temp."""
    folders = (*src.dirs, FALLOUT4_DIR / 'Data', tempfile.gettempdir())
    roots = tuple(os.path.normcase(os.path.abspath(d)) + os.sep for d in folders)
    return {p: file_access.digest(p) for p in read_inputs(paths) if not p.startswith(roots)}


def miss_reason(src: facegeom.Sources, site: str, inputs: tuple, kept: 'tuple | None', other: dict) -> str:
    """Why `site`'s work cache entry `kept` for `inputs` cannot be used: none kept (its key changed) or its code
    did (naming the function), or the first record (by signature) or file of kept[0], or file of `other`, that
    is otherwise now; '' when it can.
    See: docs/fork/fo4_facegen_plan.md#stage-times
    """
    if kept is None:
        code = work_cache.stale_code(site, inputs)
        return f'code changed ({code})' if code else 'no entry (NPC record, masters or head files)'
    item = next((item for item, was in kept[0].items() if digest(src, item) != was), None)
    if isinstance(item, tuple):
        return f'read {getattr(src.records.get(item), "sig", b"gone").decode()} record changed'
    item = item or next((p for p in read_inputs(other) if file_access.digest(p) != other[p]), None)
    return f'read file changed ({item})' if item else ''


def write_files(data_dir: Path, files: 'dict | None') -> None:
    """Write a step's `files` under `data_dir`."""
    for rel, data in (files or {}).items():
        (data_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (data_dir / rel).write_bytes(data)


def written(paths, data_dir: Path) -> dict:
    """{path under `data_dir` (posix): bytes} of the files `paths` there."""
    root = Path(os.path.abspath(data_dir))
    return {Path(p).relative_to(root).as_posix(): Path(p).read_bytes() for p in sorted(paths)
            if Path(p).is_relative_to(root) and Path(p).is_file()}
