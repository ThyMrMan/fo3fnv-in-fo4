"""The faces stage's skin step (facegen_skin.skin_face) kept per NPC in the work cache, so a rebuild writes each
face's skin, rear head and FaceGeom from the cache instead of drawing them again.

An entry is keyed by the NPC record, its plugin's masters, the skin tone templates, and the bytes of the
face's FaceGeom NIF and face textures the heads step left (the skin reads and rewrites them in place). It holds
what the skin read beside those (the profile's records and files, Sources.seen; the export's files, file_access)
and is used while all of it and the code that made it are unchanged; it keeps the files the skin wrote and the
NPC's skin tone.

See: docs/fork/fo4_facegen_plan.md#skin-cache
"""

import collections
import functools
import hashlib
import os
import tempfile
from pathlib import Path

import numpy as np

from asset_convert import paths as data_paths
from asset_convert.sources.source_registry import REGISTRY_NAME
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.face import calibration, own_facegen
from fo4_import.pipeline import file_access, work_cache
from fo4_import.pipeline.ran_code import ran_while
from fo4_import.spike import facegen_skin
from fo4_import.spike.facegen_own import held, miss_reason, reading

#: The work cache site of an NPC's skin.
SITE = 'face_skin'
#: The face texture kinds the heads step writes and the skin reads.
KINDS = ('d', 'msn', 's')
#: How files read that are no input of a face end: code, and the source registry (every mod added changes it).
NO_INPUT = ('.py', '.pyc', '.pyd', '.dll', os.sep + REGISTRY_NAME)


def face_inputs(face: facegen_skin.Face) -> tuple:
    """The cache key's inputs of `face` (module doc)."""
    worker, stem = facegen_skin.shared(), f'{face.form_id:08X}'
    src, plugin, folder = worker['src'], worker['plugin'], worker['data'] / own_facegen.FACE_DIR / worker['plugin']
    npc = src.records.get((plugin.lower(), face.form_id))
    files = [facegen_skin.nif_path(face)] + [folder / f'{stem}_{kind}.dds' for kind in KINDS]
    return (plugin.lower(), face, held(npc), src.masters.get(plugin.lower()),
            {k: v.round(6).tolist() for k, v in worker['templates'].items()},
            [hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() else None for p in files])


def read_inputs(paths) -> list:
    """The read files `paths` that are inputs of a face, sorted: not NO_INPUT, nor a file builds keep for themselves
    in their cache folder (code_identity.json); the calibrated bases there are inputs.
    See: docs/fork/fo4_facegen_plan.md#skin-misses
    """
    cache = os.path.normcase(os.path.abspath(data_paths.FO4_CACHE)) + os.sep
    bases = {os.path.normcase(os.path.abspath(p)) for p in calibration.base_paths()}
    return [p for p in sorted(paths) if not p.endswith(NO_INPUT) and (p in bases or not p.startswith(cache))]


def outside(paths, src) -> dict:
    """{path: SHA-1} of read_inputs(`paths`) outside `src`'s folders, Data and temp."""
    folders = (*src.dirs, FALLOUT4_DIR / 'Data', tempfile.gettempdir())
    roots = tuple(os.path.normcase(os.path.abspath(d)) + os.sep for d in folders)
    return {p: file_access.digest(p) for p in read_inputs(paths) if not p.startswith(roots)}


def moved(files: dict) -> str:
    """The first of an entry's `files` that changed, as a miss reason; '' if none."""
    path = next((p for p in read_inputs(files) if file_access.digest(p) != files[p]), None)
    return f'read file changed ({path})' if path else ''


def written(paths, data_dir: Path) -> dict:
    """{path under `data_dir` (posix): bytes} of the files `paths` (file_access) there."""
    root = Path(os.path.abspath(data_dir))
    return {Path(p).relative_to(root).as_posix(): Path(p).read_bytes() for p in sorted(paths)
            if Path(p).is_relative_to(root) and Path(p).is_file()}


def skin_face(face: facegen_skin.Face) -> tuple:
    """facegen_skin.skin_face's (FormID, QNAM RGB, report lines, normal maps) and why the work cache could not give it
    ('' when it did): its files written from there when an entry for its inputs is current, else drawn and kept."""
    worker = facegen_skin.shared()
    src, data_dir, inputs = worker['src'], worker['data'], face_inputs(face)
    kept = work_cache.lookup(SITE, __name__, inputs)
    why = miss_reason(src, SITE, inputs, kept) or moved(kept[1])
    if not why:
        files, qnam, lines, normals = kept[2:]
        for rel, data in files.items():
            (data_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            (data_dir / rel).write_bytes(data)
        return face.form_id, np.array(qnam), lines, normals, ''
    make = functools.partial(file_access.opened, functools.partial(ran_while, functools.partial(
        facegen_skin.skin_face, face)))
    (((form_id, qnam, lines, normals), ran), reads, writes), records = reading(src, make)
    value = (records, outside(reads, src), written(writes, data_dir), np.asarray(qnam).tolist(), lines, normals)
    work_cache.store_latest(SITE, __name__, (inputs[0], face.form_id), inputs, value, ran)
    return form_id, qnam, lines, normals, why


def skin(job: tuple, faces: list) -> list:
    """Write every face's skin, FaceGeom and skin tone (skin_face; tones patched into the plugin), then the normal maps
    they share, each once; report lines.
    Faces with their own face set come last: a worker's entries also list the code its earlier faces ran.
    See: docs/fork/fo4_facegen_plan.md#skin-misses
    """
    done = facegen_skin.pool(job, skin_face, sorted(faces, key=lambda face: face.own))
    edits = {fid: facegen_skin.tone_edit(qnam, job[3]) for fid, qnam, *_ in done}
    facegen_skin.patch(job[1] / facegen_skin.reader(job), facegen_skin.full_ids(job, edits))
    normals = {name: region for *_, shared, _ in done for name, region in shared.items()}
    if normals:
        facegen_skin.write_normals(facegen_skin.sources(job[1] / facegen_skin.reader(job), job[1]), job[1], normals)
    misses = collections.Counter(why for *_, why in done if why)
    return ([f'{fid:08X} {line}' for fid, _, lines, *_ in done for line in lines]
            + [f'faces skinned: {len(done)} ({len(done) - misses.total()} from the work cache)']
            + [f'  work cache missed {count}: {why}' for why, count in misses.most_common()])
