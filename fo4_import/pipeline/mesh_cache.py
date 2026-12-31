"""convert_static.convert() through an on-disk cache, and many meshes converted at once in worker processes.

An entry is keyed by the source NIF's bytes, the call's pose and animated
flag, the ADDN mapping (nif.addons) and the winding-repair switch; it keeps
the size and modification time of every FNV texture the mesh uses, and
beside it (`.ran`) the identity of every repo function that ran converting
it. A changed function makes it a miss; other textures (another game's, for a
mesh both ship) are kept beside it, each with its own (_spare). The cache is this
machine's only (a file's time may stand for its contents). An entry's time
is when a build last used it (prune()). cached_files() keeps the bytes a mesh
is written as in the work cache, keyed by the same key and that conversion's
code record.

See: docs/fork/fo4_pipeline.md#skeleton
See: docs/fork/fo4_plugin_layout.md#code-identity
"""

import concurrent.futures
import functools
import hashlib
import os
import pickle
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np

from core.collision_options import WINDING_FIX_ENV_VAR
from core.build_resources import pool_workers
from core.process_job import join_pool_job, limit_own_memory, total_memory
from fo4_import.base.file_stamps import Stamps
from fo4_import.base.source_fault import SourceFault
from fo4_import.base.whole_files import mark, read_whole, replace_with
from fo4_import.nif import bgem, bgsm, blocks
from fo4_import.nif import file as nif_file
from fo4_import.nif import height
from fo4_import.nif.addons import addon_map
from fo4_import.nif.animation import sounds_played
from fo4_import.nif.convert_static import Converted, convert, texture_source
from fo4_import.pipeline.ran_code import ran_while
from fo4_import.pipeline.stage_timer import counted
from fo4_import.pipeline.work_cache import count_makers, current, current_ran, lookup, ran_path, store, write_ran
from fo4_import.pipeline.export_index import texture_file
from asset_convert import paths as data_paths

CACHE = data_paths.FO4_CACHE / 'meshes'
#: The work-cache site of the bytes a mesh is written as (MeshFiles).
FILES_SITE = 'mesh_files'
#: OBND's range: six signed 16-bit coordinates.
OBND_RANGE = (-32768, 32767)


class MeshFiles(NamedTuple):
    """A converted mesh as written: its NIF's bytes, ((material path, BGSM or BGEM bytes), ...), its OBND
    (mesh_bounds) and the Converted fields texture staging and load doors read."""
    nif: bytes
    materials: tuple
    bounds: 'tuple | None'
    textures: set
    spec_maps: dict
    glow_maps: dict
    animatable: bool
    #: How many vertices had a UV past the half-float range (nif.blocks.half_uv).
    clamped: int = 0


#: {mesh path: MeshFiles.clamped} of the meshes cached_files gave this process, for the build's count.
CLAMPED = {}
#: {model path: the EditorIDs of the FNV sounds its own animation plays} of the meshes this process wrote with any.
SOUNDS = {}
#: Mesh paths a warm() worker ran out of its memory cap on this run; cached_convert faults them, never retries.
TOO_LARGE = set()
#: A mesh worker's memory cap: this share of the machine's RAM, at least MIN_WORKER_MEMORY.
WORKER_MEMORY_SHARE, MIN_WORKER_MEMORY = 8, 2 * 2 ** 30
#: What a mesh worker commits, for the worker count (build_resources.pool_workers): 0.17 GB measured, large meshes more.
WORKER_BYTES = 512 << 20
#: How many of an entry's files (_spare) are looked at for the ones made with the textures at hand.
TRIES = 3
#: What warm() notes of a mesh no worker kept.
NOT_KEPT = {'held': None, 'textures': None}
#: Threads warm() checks kept entries in: the check waits on opening small files, not on the CPU.
CHECK_THREADS = 16


def mesh_bounds(nif) -> 'tuple | None':
    """OBND: the integer box around every shape's vertices, held in OBND's signed 16-bit range; None for a mesh with
    none."""
    pts = np.array([v['position'] for kind, b in nif.blocks if kind == 'BSTriShape' for v in b['vertices']])
    if not len(pts):
        return None
    lo, hi = np.floor(pts.min(axis=0)), np.ceil(pts.max(axis=0))
    return tuple(int(v) for v in np.clip(np.concatenate([lo, hi]), *OBND_RANGE))


def mesh_files(converted: Converted) -> MeshFiles:
    """The files converted mesh `converted` is written as."""
    materials = [(p, bgsm.write(m)) for p, m in converted.materials.items()]
    materials += [(p, bgem.write(m)) for p, m in converted.effects.items()]
    before = blocks.CLAMPED['uv']
    nif = nif_file.write(converted.nif)
    return MeshFiles(nif, tuple(materials), mesh_bounds(converted.nif), converted.textures, converted.spec_maps,
                     converted.glow_maps, converted.animatable, blocks.CLAMPED['uv'] - before)


def _key(source: bytes, pose: 'dict | None', animated: bool, addons: dict) -> str:
    """The cache key of one convert() call (the module notes)."""
    parts = (repr(sorted((pose or {}).items())), str(animated), os.environ.get(WINDING_FIX_ENV_VAR, ''),
             repr(sorted(addons.items())))
    return hashlib.sha1(source + '\0'.join(parts).encode()).hexdigest()


def _stamps(converted: 'Converted | MeshFiles', texture_root) -> dict:
    """{FNV texture path: (size, mtime) or None} of the textures `converted` was made from, and of the height maps
    beside them there are (height.beside)."""
    if texture_root is None:
        return {}
    used = set(converted.textures) | {normal for normal, _ in converted.spec_maps.values()}
    heights = {height.beside(texture) for texture in used} - used - {''}
    out = {}
    for texture in sorted(used | heights):
        path = texture_file(texture_root, texture_source(texture))
        if path.exists() or texture in used:
            out[texture] = (path.stat().st_size, path.stat().st_mtime_ns) if path.exists() else None
    return out


def _entry(path, texture_root, pose: 'dict | None', animated: bool, addons: 'dict | None') -> tuple:
    """(cache file, `addons` else `texture_root`'s ADDN mapping) of a convert() call; SourceFault for a model no
    export layer holds."""
    addons = (addon_map(str(texture_root)) if texture_root else {}) if addons is None else addons
    if not Path(path).is_file():
        raise SourceFault(path, 'missing model (in no export layer)')
    key = _key(Path(path).read_bytes(), pose, animated, addons)
    return CACHE / key[:2] / f'{key}.pkl', addons


def cached_files(path, texture_root=None, pose: dict = None, animated: bool = True) -> MeshFiles:
    """files_of() a mesh the build writes: its clamped vertices counted (CLAMPED)."""
    return written(path, files_of(path, texture_root, pose, animated))


def written(path, files: MeshFiles) -> MeshFiles:
    """`files`, of the mesh at `path`, counted in CLAMPED."""
    CLAMPED[str(path)] = files.clamped
    return files


def note_sounds(model: str, files: MeshFiles) -> None:
    """Note the sounds mesh `files`, written as `model`, plays itself (SOUNDS)."""
    played = sounds_played(files.nif)
    if played:
        SOUNDS[model] = played


def files_of(path, texture_root=None, pose: dict = None, animated: bool = True) -> MeshFiles:
    """_files_kept()'s MeshFiles."""
    return _files_kept(path, texture_root, pose, animated, None)[1]


def _files_kept(path, texture_root, pose: 'dict | None', animated: bool, addons: 'dict | None') -> tuple:
    """(the mesh's cache file, mesh_files() of _convert_kept(path, texture_root, pose, animated, addons)), kept in
    the work cache under the mesh key with its texture stamps; a current one marks its mesh entry used, so prune()
    keeps the Converted too."""
    entry, addons = _entry(path, texture_root, pose, animated, addons)
    place = entry
    for _ in range(TRIES):
        made_by = current_ran(place)
        kept = lookup(FILES_SITE, __name__, (place.stem, made_by)) if made_by else None
        if kept is None:
            break
        now = _stamps(kept[1], texture_root)
        if kept[0] == now:
            if place.exists():
                mark(place)
            count_makers(place, made_by)
            return place, kept[1]
        place = _spare(entry, now)
    (place, converted), ran = ran_while(lambda: _convert_kept(path, texture_root, pose, animated, addons))
    files, wrote = ran_while(lambda: mesh_files(converted))
    made_by = current_ran(place)
    count_makers(place, made_by)
    store(FILES_SITE, __name__, (place.stem, made_by), (_stamps(files, texture_root), files), {**ran, **wrote})
    return place, files


def _spare(entry: Path, stamps: dict) -> Path:
    """The file beside `entry` for its mesh made with textures of `stamps`.
    See: docs/fork/fo4_build_speed.md#shared-meshes
    """
    return entry.with_name(f'{entry.stem}-{hashlib.sha1(repr(sorted(stamps.items())).encode()).hexdigest()[:16]}.pkl')


def _standing(entry: Path, texture_root) -> tuple:
    """(the file for `entry`'s mesh on `texture_root`'s textures, the Converted it holds, marked used, or None)."""
    place = entry
    for _ in range(TRIES):
        if not (place.exists() and current_ran(place)):
            break
        stamps, converted = pickle.loads(read_whole(place))
        now = _stamps(converted, texture_root)
        if stamps == now:
            mark(place)
            mark(ran_path(place))
            return place, converted
        place = _spare(entry, now)
    return place, None


def cached_convert(path, texture_root=None, pose: dict = None, animated: bool = True, addons: dict = None) -> Converted:
    """_convert_kept()'s Converted, its makers counted (count_makers)."""
    place, converted = _convert_kept(path, texture_root, pose, animated, addons)
    count_makers(place, current_ran(place))
    return converted


def _convert_kept(path, texture_root, pose: 'dict | None', animated: bool, addons: 'dict | None') -> tuple:
    """(the cache file keeping it, convert(path, texture_root, pose, animated) with `texture_root`'s ADDN mapping,
    addon_map() unless given), from the cache when its entry and the code that made it are current (module notes)."""
    if _same(path) in TOO_LARGE:
        raise SourceFault(path, f'mesh too large to convert (over {worker_memory() / 2 ** 30:.1f} GB)')
    entry, addons = _entry(path, texture_root, pose, animated, addons)
    entry, converted = _standing(entry, texture_root)
    if converted is not None:
        return entry, converted
    converted, ran = ran_while(lambda: _convert(path, texture_root, pose, animated, addons))
    entry.parent.mkdir(parents=True, exist_ok=True)
    if replace_with(entry, pickle.dumps((_stamps(converted, texture_root), converted))):
        write_ran(entry, ran)
    return entry, converted


def _convert(path, texture_root, pose: 'dict | None', animated: bool, addons: dict) -> Converted:
    """convert(path, ...); a SourceFault it raises names `path`."""
    try:
        return convert(str(path), texture_root, pose, animated, addons)
    except SourceFault as fault:
        raise fault.at(path) from None


def worker_memory() -> int:
    """A mesh worker's memory cap in bytes (module constants)."""
    return max(MIN_WORKER_MEMORY, total_memory() // WORKER_MEMORY_SHARE)


def _join_capped() -> None:
    """A mesh worker's initializer: join the build's job, cap its memory."""
    join_pool_job()
    limit_own_memory(worker_memory())


def _warm(job: tuple) -> tuple:
    """One worker's _files_kept(*job), the files discarded: (ran out of memory, what warm() notes of it: its cache
    file's stem and texture stamps as JSON; None's when it failed: such a mesh is left to fail where it is used)."""
    try:
        entry, files = _files_kept(*job)
    except MemoryError:
        return True, NOT_KEPT
    except Exception:
        return False, NOT_KEPT
    return False, {'held': entry.stem,
                   'textures': {t: list(s) if s else None for t, s in _stamps(files, job[1]).items()}}


def _memo(stamps: Stamps, path: Path, addons: dict) -> dict:
    """warm()'s memo of `path` ({'key', 'held', 'textures'}, _kept) by its stamp."""
    make = lambda f: {'key': _key(f.read_bytes(), None, True, addons), **NOT_KEPT}
    return stamps.value(path, make) if path.is_file() else {'key': '', **NOT_KEPT}


def _kept(memo: dict, texture_root) -> bool:
    """Whether a warm() memo entry ({'key', 'held', 'textures'}) names a current cache entry (`held`, its stem) whose
    written files are kept too, its textures unchanged since a worker last checked them; its code record marked used
    (cached_files marks the entry). False sends the mesh to a worker, which checks it fully."""
    entry = CACHE / memo['key'][:2] / f"{memo.get('held')}.pkl"
    made_by = current_ran(entry) if memo['textures'] is not None and entry.exists() else None
    if made_by is None or current(FILES_SITE, (entry.stem, made_by)) is None:
        return False
    now = _stamps(SimpleNamespace(textures=list(memo['textures']), spec_maps={}), texture_root)
    if {t: list(s) if s else None for t, s in now.items()} != memo['textures']:
        return False
    mark(ran_path(entry))
    return True


def warm(paths: list, texture_root, workers: int = 0) -> int:
    """Fill the cache for cached_files(path, texture_root) of every path in `paths` in worker processes (`workers`, else
    the resource profile's: build_resources.pool_workers), each capped at worker_memory(); the ADDN mapping read once;
    how many were converted. A mesh whose entry a
    file-stamp memo shows current (_kept) stays out of the pool.
    See: docs/fork/fo4_build_speed.md#worker-memory
    See: docs/fork/fo4_build_speed.md#fixed
    """
    addons = addon_map(str(texture_root)) if texture_root else {}
    setting = hashlib.sha1(f'{texture_root}|{_key(b"", None, True, addons)}'.encode()).hexdigest()
    stamps = Stamps(CACHE / 'warm' / f'{setting}.json')
    memos = {str(p): _memo(stamps, Path(p), addons) for p in paths}
    with concurrent.futures.ThreadPoolExecutor(max_workers=CHECK_THREADS) as threads:
        kept = list(threads.map(functools.partial(_kept, texture_root=texture_root), memos.values()))
    jobs = [(p, str(texture_root), None, True, addons) for p, done in zip(memos, kept) if not done]
    workers = pool_workers(WORKER_BYTES, len(jobs), workers)
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers, initializer=_join_capped) as pool:
        for job, (too_large, noted) in zip(jobs, counted(pool.map(_warm, jobs, chunksize=1), len(jobs), 'meshes')):
            memos[job[0]].update(noted)
            if too_large:
                TOO_LARGE.add(_same(job[0]))
    stamps.save()
    return len(jobs)


def _same(path) -> str:
    """`path` spelled one way, whatever its slashes and case."""
    return os.path.normcase(os.path.abspath(str(path)))
