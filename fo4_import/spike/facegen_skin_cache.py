"""The faces stage's skin step (facegen_skin.skin_face) kept per NPC in the work cache, so a rebuild writes each
face's skin, rear head and FaceGeom from the cache instead of drawing them again.

An entry is keyed by the NPC record, its plugin's masters, the skin tone templates, and the bytes of the
face's FaceGeom NIF and face textures the heads step left (the skin reads and rewrites them in place). It holds
what the skin read beside those (the profile's records and files, Sources.seen; the export's files, file_access)
and is used while all of it and the code that made it are unchanged; it keeps the files the skin wrote and the
NPC's skin tone.

See: docs/fork/fo4_facegen_plan.md#skin-cache
"""

import functools
import hashlib

import numpy as np

from fo4_import.face import own_facegen
from fo4_import.pipeline import work_cache
from fo4_import.spike import facegen_skin
from fo4_import.spike.face_steps import Step, held, miss_reason, recorded, write_files, written

#: The work cache site of an NPC's skin.
SITE = 'face_skin'
#: The face texture kinds the heads step writes and the skin reads.
KINDS = ('d', 'msn', 's')


def face_inputs(face: facegen_skin.Face) -> tuple:
    """The cache key's inputs of `face` (module doc)."""
    worker, stem = facegen_skin.shared(), f'{face.form_id:08X}'
    src, plugin, folder = worker['src'], worker['plugin'], worker['data'] / own_facegen.FACE_DIR / worker['plugin']
    npc = src.records.get((plugin.lower(), face.form_id))
    files = [facegen_skin.nif_path(face)] + [folder / f'{stem}_{kind}.dds' for kind in KINDS]
    return (plugin.lower(), face, held(npc), src.masters.get(plugin.lower()),
            {k: v.round(6).tolist() for k, v in worker['templates'].items()},
            [hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() else None for p in files])


def skin_face(face: facegen_skin.Face) -> Step:
    """facegen_skin.skin_face as a Step of value (QNAM RGB, report lines, normal maps), its files written: from the
    work cache when an entry for its inputs is current, else drawn and kept."""
    worker = facegen_skin.shared()
    src, data_dir, inputs = worker['src'], worker['data'], face_inputs(face)
    kept = work_cache.lookup(SITE, __name__, inputs)
    why = miss_reason(src, SITE, inputs, kept, kept[1] if kept else {})
    if not why:
        read, other, files, qnam, lines, normals = kept
        write_files(data_dir, files)
        return Step((np.array(qnam), lines, normals), files, read, other, work_cache.ran_of(SITE, inputs))
    (_, qnam, lines, normals), read, other, ran, writes = recorded(
        src, functools.partial(facegen_skin.skin_face, face))
    files = written(writes, data_dir)
    work_cache.store_latest(SITE, __name__, (inputs[0], face.form_id), inputs,
                            (read, other, files, np.asarray(qnam).tolist(), lines, normals), ran)
    return Step((np.asarray(qnam), lines, normals), files, read, other, ran, why)
