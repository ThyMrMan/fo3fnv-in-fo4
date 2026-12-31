"""The faces stage's own FaceGen heads: for each NPC the Creation Kit exports (facegeom.exported), our FaceGeom NIF
(wrap.slid) and face _d, _msn and _s (face_tint) at vanilla's formats and sizes, named as the CK's export, kept per
NPC in the work cache.

See: docs/fork/fo4_facegen_plan.md#own-stage
"""

import functools
from pathlib import Path

import numpy as np

from fo4_import.face import face_tint, facegeom, own_facegen, wrap
from fo4_import.face.texture import VANILLA_FACE, vanilla_dds
from fo4_import.pipeline import work_cache
from fo4_import.spike.face_steps import Step, held, miss_reason, recorded
from record_convert.base.plugin_reader import masters, walk

#: The work cache site of an NPC's own FaceGen files (cached_files).
SITE = 'own_face'


def own_npcs(plugin_path: Path) -> list:
    """Sorted local FormIDs of the NPC_ records the plugin adds."""
    data = plugin_path.read_bytes()
    own = len(masters(data))
    return sorted(rec.form_id & 0xFFFFFF for rec, _ in walk(data, b'NPC_') if rec.form_id >> 24 == own)


def face_textures(face: face_tint.Face, kinds: tuple) -> dict:
    """{kind: RGBA uint8} of the face's textures of `kinds` (of _d, _msn, _s), each at vanilla's size (VANILLA_FACE)."""
    out = {}
    for kind in kinds:
        size = VANILLA_FACE[kind][1]
        values = face_tint.face_diffuse(face, size) if kind == 'd' else face_tint.face_map(face, kind, size)
        rgb = np.asarray(face_tint.as_image(values))
        out[kind] = np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)])
    return out


def drawn_kinds(redrawn: bool) -> tuple:
    """The face textures drawn with a head: no _d when the skin step draws it again."""
    return tuple(k for k in VANILLA_FACE if not (k == 'd' and redrawn))


def face_files(src: facegeom.Sources, plugin: str, form_id: int, kinds: tuple = tuple(VANILLA_FACE),
               brows: bool = True) -> 'dict | None':
    """{path under Data: bytes} of NPC `form_id`'s FaceGeom NIF and face textures of `kinds`, as the CK names them,
    without its brow when not `brows` (the skin step draws FNV's); None for an NPC the CK exports none for."""
    npc, race, female, _ = facegeom.npc_face(src, plugin, form_id)
    if not facegeom.exported(npc, race):
        return None
    stem = f'{form_id:08X}'
    files = {(own_facegen.GEOM_DIR / plugin / f'{stem}.nif').as_posix(): wrap.slid(src, plugin, form_id)}
    for kind, rgba in face_textures(face_tint.Face(src, npc, race, female, brows), kinds).items():
        files[(own_facegen.FACE_DIR / plugin / f'{stem}_{kind}.dds').as_posix()] = vanilla_dds(rgba, kind)
    return files


def cached_files(src: facegeom.Sources, plugin: str, form_id: int, kinds: tuple = tuple(VANILLA_FACE),
                 brows: bool = True) -> Step:
    """face_files() as a Step, from the work cache or made: kept by the NPC record and its plugin's masters, and used
    while every other record and file it read and the code that made it are unchanged.
    See: docs/fork/fo4_facegen_plan.md#own-cache
    """
    npc = src.records.get((plugin.lower(), form_id & 0xFFFFFF))
    inputs = (plugin.lower(), form_id, held(npc), src.masters.get(plugin.lower()), kinds, brows)
    kept = work_cache.lookup(SITE, __name__, inputs)
    why = miss_reason(src, SITE, inputs, kept, {})
    if not why:
        return Step(None, kept[1], kept[0], {}, work_cache.ran_of(SITE, inputs))
    files, read, other, ran, _ = recorded(src, functools.partial(face_files, src, plugin, form_id, kinds, brows))
    work_cache.store_latest(SITE, __name__, (inputs[0], form_id, kinds, brows), inputs, (read, files), ran)
    return Step(None, files, read, other, ran, why)
