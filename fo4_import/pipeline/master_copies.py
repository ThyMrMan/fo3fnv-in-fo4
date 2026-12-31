"""What a dependent build (an FNV DLC on the built game plugin) would ship that its master's build already ships.

A DLC build remakes the game's meshes, materials, clips, animation data, textures and sounds its records reach.
The master's mod already carries them, so the DLC's folder keeps only what differs: files byte-identical
to the master's same path, loose or in its Main archive, are dropped once the build is done (drop_loose), textures
whose master staged them with the same signature are never staged (ba2_pack.share_masters), and sounds from the
master's export that the master converted are not converted (master_sound). Each build records how it finished its
meshes beside its plugin, and a dependent build does not write or finish a mesh its master finished the same way
(theirs).

See: docs/fork/fo4_plugin_layout.md#dlc-build
"""

import concurrent.futures
import functools
import json
import os
from pathlib import Path

from fo4_import.base.ba2_pack import share_masters, sound_root
from fo4_import.base.file_stamps import files_under
from fo4_import.pipeline.build_inputs import MASTERS, norm
from fo4_import.pipeline.master_files import finished_meshes, holder, key, last_first, meshes_file, register, sha1
from fo4_import.spike.stereo_files import is_stereo

#: Threads drop_loose compares files in: it waits on opening and reading them, not on the CPU.
DROP_THREADS = 16


def master_dirs(builder) -> list:
    """The data folders of `builder`'s built masters, but its own data folder."""
    own = os.path.normcase(os.path.abspath(builder.data_dir))
    dirs = dict.fromkeys(Path(p).parent for p in builder.built)
    return [d for d in dirs if os.path.normcase(os.path.abspath(d)) != own]


def share(builder) -> None:
    """Skip staging textures `builder`'s masters staged alike; log what they answer."""
    register(master_dirs(builder))
    share_masters(builder.data_dir, master_dirs(builder))


def drop_loose(data_dir: Path, masters: list) -> int:
    """Delete each file in `data_dir`'s folders (not its top-level plugin files) that the last of the `masters`
    folders with that path, loose or archived, has with the same bytes, compared in DROP_THREADS threads; how many.
    See: docs/fork/fo4_plugin_layout.md#master-copies
    """
    if not masters:
        return 0
    top = os.path.normcase(os.path.abspath(data_dir))
    files = [Path(e.path) for e in files_under(data_dir)
             if os.path.normcase(os.path.abspath(os.path.dirname(e.path))) != top]
    with concurrent.futures.ThreadPoolExecutor(max_workers=DROP_THREADS) as threads:
        return sum(threads.map(functools.partial(_drop, data_dir=data_dir, masters=last_first(masters)), files))


def left(builder):
    """_left() on `builder`'s data folder and masters; None without masters.
    See: docs/fork/fo4_build_speed.md#master-clips
    """
    masters = last_first(master_dirs(builder))
    return functools.partial(_left, builder.data_dir, masters) if masters else None


def _left(data_dir: Path, masters: list, rel, digest: str) -> bool:
    """Whether `masters` ship the file with SHA-1 `digest` at data path `rel`, so it need not be written (an older
    copy in `data_dir` is deleted): drop_loose's answer, logged as it logs it."""
    name = key(rel)
    found = holder(masters, name)
    if found is None or found.digest(name) != digest:
        return False
    MASTERS.copies[name] = [found.size(name), digest, True]
    MASTERS.covered.add(norm(found.folder / name))
    Path(data_dir, rel).unlink(missing_ok=True)
    return True


def _drop(path: Path, data_dir: Path, masters: list) -> bool:
    """Delete `path` when the first of `masters` holding its place under `data_dir` has its bytes; whether it did,
    logged (MasterLog.copies)."""
    rel, size = key(path.relative_to(data_dir)), path.stat().st_size
    found = holder(masters, rel)
    if found is None:
        MASTERS.copies[rel] = None
        return False
    alike = found.size(rel) == size
    raw = path.read_bytes() if alike else None
    left_out = alike and found.read(rel) == raw
    MASTERS.copies[rel] = [size, sha1(raw), left_out]
    MASTERS.covered.add(norm(found.folder / rel))
    if left_out:
        path.unlink()
    return left_out


def _rel(path, data_dir) -> str:
    """`path` under `data_dir`, '/'-separated, lower case."""
    return key(os.path.relpath(path, data_dir))


def theirs(builder, paths: list) -> dict:
    """{normcased path of `paths`: [mark, ok]} of each mesh a built master in another folder ships finished the same
    way (its meshes_file record, the last master's winning); none unless every such master has a record.
    See: docs/fork/fo4_build_speed.md#fixed
    """
    shipped = finished_meshes(builder.built, master_dirs(builder))
    asked = {os.path.normcase(str(p)): _rel(p, builder.data_dir) for p in paths}
    MASTERS.meshes.update({rel: shipped.get(rel) for rel in asked.values()} if master_dirs(builder) else {})
    MASTERS.covered |= {norm(meshes_file(p)) for p in builder.built}
    return {path: shipped[rel] for path, rel in asked.items() if rel in shipped}


def write_meshes(plugin: Path, data_dir: Path, paths: list, marks: dict) -> int:
    """Write `plugin`'s meshes_file record: each of `paths` (finished, not changed after) still in `data_dir`
    that `marks` ({normcased path: [mark, ok]}) names; how many."""
    rows = {_rel(p, data_dir): marks[k] for p in paths
            if (k := os.path.normcase(str(p))) in marks and marks[k][0] and Path(p).is_file()}
    meshes_file(plugin).parent.mkdir(parents=True, exist_ok=True)
    meshes_file(plugin).write_text(json.dumps(rows, sort_keys=True), encoding='utf-8')
    return len(rows)


def master_music(job, export_dir: Path, data_dir: Path, masters: list) -> bool:
    """Whether music `job` (stereo_files.StereoFile) makes a file of a master's recording that a `masters` folder has in
    stereo; its old copy in `data_dir`, which would play over that one, is deleted."""
    rel = job.dest.relative_to(data_dir)
    if job.source.is_relative_to(export_dir) or not any(is_stereo(folder / rel) for folder in masters):
        return False
    job.dest.unlink(missing_ok=True)
    return True


def master_sound(job: tuple, export_dir: Path, data_dir: Path, masters: list) -> bool:
    """Whether sound job (source, target, text) converts a master export's file the master already converted;
    such a job's old copy in `data_dir`'s sound staging is deleted; a job writing outside the staging (music,
    loose) is not one."""
    source, target = Path(job[0]), Path(job[1]).resolve()
    root = sound_root(data_dir).resolve()
    if not masters or source.is_relative_to(export_dir) or not target.is_relative_to(root):
        return False
    rel = target.relative_to(root)
    if not any((sound_root(m) / rel).is_file() for m in masters):
        return False
    target.unlink(missing_ok=True)
    return True
