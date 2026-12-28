"""The faces stage's work on the Creation Kit's heads, in worker processes: each fitted NPC's sliders refitted to
the miss of the CK's first export, then its skin (face.npc_skin) and skin tone, both patched into the plugin where
they lie (fixed sizes, one pass).

A fitted NPC is a converted one with sculpt regions (FMRI); a face set (FTST) in the plugin's own load slot marks
a race with its own skin (Fallout4.esm's old face set marks only an old race). Records are the plugin's and its
masters'; plugins and assets are found through MO2's selected profile, without the mod folders holding FaceGen test
plugins (description starting TEST_DESCRIPTION).

See: docs/fork/fo4_facegen_plan.md#build-faces
"""

import os
import struct
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from core.build_resources import pool_workers
from core.mod_sources import PLUGIN_SUFFIXES
from core.process_job import join_pool_job
from fo4_import.base.install import FALLOUT4_ESM, masters_of
from fo4_import.face import face_tint, facegeom, npc_skin, own_facegen, reshape, sculpt, slider_fit, tint, wrap
from fo4_import.face.bake import face_shape
from fo4_import.pipeline import creation_kit
from fo4_import.pipeline.build_inputs import aside
from fo4_import.pipeline.build_steps import stamp_flag
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.face_fit import brow_overlay, record_subrecords
from fo4_import.spike.fnv_npc import bare_face, fnv_relief, fnv_shine, npc_head, race_shade
from record_convert.base.plugin_reader import subrecords, walk

#: How every FaceGen test plugin's description starts, so the stage reads past them.
TEST_DESCRIPTION = 'FaceGen test'
#: Bytes one worker holds at most (the skin step peaks at 1.13 GB). See docs/fork/fo4_facegen_plan.md#worker-memory.
WORKER_BYTES = 1280 << 20
#: FO4 ACBS flag Female.
FEMALE = 0x1
#: A worker process's shared inputs (_start).
_worker = {}


@dataclass(frozen=True)
class Face:
    """A fitted NPC of the plugin: local FormID, FNV EditorID, female, own face set, and whether its head takes FNV's
    shape (face.wrap)."""

    form_id: int
    edid: str
    female: bool
    own: bool
    reshaped: bool = False


def fitted_faces(data_dir: Path, plugin: str, export_dir: Path, reader: str = None) -> list:
    """fitted_npcs() of `plugin`'s records in the plugin file `reader` (default `plugin`) whose FaceGeom NIF the
    heads step wrote.
    See: docs/fork/fo4_facegen_plan.md#own-stage
    """
    geom = data_dir / own_facegen.GEOM_DIR / plugin
    npcs = fitted_npcs(data_dir / (reader or plugin), export_dir, plugin if reader else None)
    return [f for f in npcs if (geom / f'{f.form_id:08X}.nif').is_file()]


def slot_of(data: bytes, owner: str = None) -> int:
    """Load slot of plugin `data`'s records of master `owner` (None: its own)."""
    names = [n.lower() for n in masters_of(data)]
    return names.index(owner.lower()) if owner else len(names)


def fitted_npcs(plugin_path: Path, export_dir: Path, owner: str = None) -> list:
    """The plugin's fitted NPCs (module doc) that FNV made as NPCs (`export_dir`'s NPC_ records), by FormID: those
    it adds, or with `owner` its overrides of that master's; a converted creature has no FNV FaceGen to refit or
    skin to. A face set of the plugin's own or of the NPC's owner is an own face set."""
    out, data = [], plugin_path.read_bytes()
    npcs = {own_facegen.FNV_PREFIX + r['EditorID'] for r in export_records(export_dir, 'NPC_') if 'EditorID' in r}
    slot, sets = slot_of(data, owner), {slot_of(data), slot_of(data, owner)}
    for rec, _ in walk(data, b'NPC_'):
        subs = dict(subrecords(rec.body))
        edid = facegeom.zstr(subs.get(b'EDID', b'\0'))
        if b'FMRI' in subs and edid in npcs and rec.form_id >> 24 == slot:
            female = bool(struct.unpack_from('<I', subs[b'ACBS'])[0] & FEMALE)
            own = b'FTST' in subs and struct.unpack('<I', subs[b'FTST'])[0] >> 24 in sets
            out.append(Face(rec.form_id & 0xFFFFFF, edid[len(own_facegen.FNV_PREFIX):], female, own))
    return sorted(out, key=lambda f: f.form_id)


def without_tests(dirs: list, order: list) -> list:
    """`dirs` without the mod folders holding a FaceGen test plugin of `order`."""
    tests = {name for name in order if own_facegen.find(dirs, name).is_file()
             and description(own_facegen.find(dirs, name).read_bytes()).startswith(TEST_DESCRIPTION)}
    return [d for d in dirs if not any((d / name).is_file() for name in tests)]


def description(data: bytes) -> str:
    """A plugin's description (TES4 SNAM)."""
    size = struct.unpack_from('<I', data, 4)[0]
    return next((facegeom.zstr(d) for t, d in subrecords(data[24:24 + size]) if t == b'SNAM'), '')


def mod_chain(folders: list) -> list:
    """`folders`, then the folders the builds of the plugins in each found their masters in (--plugin-dirs), and
    theirs in turn; a running build's record leaves out what this reads.
    See: docs/fork/fo4_facegen_plan.md#mod-chain
    """
    out = [Path(folder) for folder in folders]
    for folder in out:
        with aside([folder]):
            found = [Path(d) for p in sorted(folder.iterdir()) if p.suffix.lower() in PLUGIN_SUFFIXES
                     for d in stamp_flag(p, '--plugin-dirs')]
        out += [d for d in dict.fromkeys(found) if d not in out and d.is_dir()]
    return out


def profile_dirs(data_dir: Path) -> list:
    """`data_dir`'s mod_chain(), then the mod folders the CK sees, but `data_dir`.
    See: docs/fork/fo4_facegen_plan.md#build-faces
    """
    dirs = without_tests(*own_facegen.profile_order(creation_kit.profile_dir(), creation_kit.MO2, (data_dir.name,)))
    return list(dict.fromkeys([*mod_chain([data_dir])[1:], *dirs]))


def sources(plugin_path: Path, data_dir: Path) -> facegeom.Sources:
    """The records and files the plugin's faces are drawn from (module doc)."""
    return facegeom.Sources(plugin_path, [data_dir, *profile_dirs(data_dir)])


def reader(job: tuple) -> str:
    """The plugin file read and patched: job[4] (its overrides of job[2]), else job[2]."""
    return job[4] if len(job) > 4 else job[2]


def full_ids(job: tuple, edits: dict) -> dict:
    """`edits` {local id of job[2]'s NPC: edit} keyed by full FormID in reader(job)."""
    data = (job[1] / reader(job)).read_bytes()
    slot = slot_of(data, job[2] if reader(job) != job[2] else None) << 24
    return {slot | fid: edit for fid, edit in edits.items()}


def _start(job: tuple) -> None:
    """A worker's start: join the pool job; job = (export, data folder, plugin, Skin Tone layers[, reader])."""
    join_pool_job()
    export_dir, data_dir, plugin, layers = job[:4]
    templates = own_facegen.template_tones(FALLOUT4_ESM.read_bytes(), layers)
    _worker.update(export=export_dir, data=data_dir, plugin=plugin,
                   src=sources(data_dir / reader(job), data_dir),
                   templates={f: np.array(struct.unpack('<4f', t[0])[:3]) for f, t in templates.items()})


def shared() -> dict:
    """This worker's shared inputs (_start): export, data, plugin, src..."""
    return _worker


def workers(jobs: int) -> int:
    """Worker processes for `jobs` faces: half the cores, pool_workers()' memory."""
    return pool_workers(WORKER_BYTES, jobs, max(1, (os.cpu_count() or 2) // 2))


def pool(job: tuple, work, faces: list) -> list:
    """`work` over `faces` in worker processes sharing `job` (_start), in order."""
    if not faces:
        return []
    with ProcessPoolExecutor(max_workers=workers(len(faces)), initializer=_start, initargs=(job,)) as executor:
        return list(executor.map(work, faces, chunksize=4))


def nif_path(face: Face) -> Path:
    """The face's FaceGeom NIF in the worker's data folder."""
    return _worker['data'] / own_facegen.GEOM_DIR / _worker['plugin'] / f'{face.form_id:08X}.nif'


def record_sliders(npc: facegeom.Rec, p: slider_fit.Problem) -> tuple:
    """(sculpt values [region, CONTROLS] in p.regions' order, {MSDK key: weight}) of NPC record `npc`."""
    values, region, keys, weights = np.zeros((len(p.regions), sculpt.CONTROLS)), None, [], []
    for tag, data in npc.subs:
        region = struct.unpack('<I', data)[0] if tag == b'FMRI' else region
        if tag == b'FMRS' and region in p.regions:
            values[p.regions.index(region)] = struct.unpack_from(f'<{sculpt.CONTROLS}f', data)
        keys = list(struct.unpack(f'<{len(data) // 4}I', data)) if tag == b'MSDK' else keys
        weights = list(struct.unpack(f'<{len(data) // 4}f', data)) if tag == b'MSDV' else weights
    return values, dict(zip(keys, weights))


def refit_face(face: Face) -> tuple:
    """(FormID, new sculpt values {region: controls}, new weights in the record's MSDK order, rms miss of the
    export) of the face refitted to its target moved by the CK export's miss, values rounded as the records
    stage rounds them (slider_fit.as_stored).
    See: docs/fork/fo4_facegen_plan.md#slider-places
    """
    p = slider_fit.problem(face.female)
    npc = facegeom.npc_face(_worker['src'], _worker['plugin'], face.form_id)[0]
    values, weights = record_sliders(npc, p)
    goal = slider_fit.target(p, npc_head(_worker['export'], face.edid)[0])
    actual = slider_fit.measured(p, nif_path(face).read_bytes())
    new = slider_fit.refit(p, goal + slider_fit.predicted(p, values, weights) - actual, weights)
    picked = {k: v for k, _, v in new.presets}
    rows = dict(zip(p.regions, new.sculpt))
    return face.form_id, rows, [picked.get(k, 0.0) for k in weights], slider_fit.rms(actual - goal)


def skin_of(face: Face, laid: tuple = None) -> npc_skin.Skin:
    """The face's npc_skin.Skin, read through the worker's Sources and export, its brows drawn on the head shape `laid`
    (bake.face_shape; default the tint template's)."""
    src, export = _worker['src'], _worker['export']
    npc, race, female, _ = facegeom.npc_face(src, _worker['plugin'], face.form_id)
    textures = facegeom.body_textures(src, race, race, female)
    size = npc_skin.template_face(female).shape[0]
    laid = laid or face_shape(sculpt.load_basis(female)[2])
    brows = None if face.own else brow_overlay(export, face.edid, laid, size)
    return npc_skin.Skin(female, bare_face(export, face.edid), face.own, brows,
                         fnv_shine(export, face.edid) if face.own else None,
                         face_tint.neck_mask(src, race, female, size),
                         np.array(struct.unpack('<4f', npc.first(b'QNAM'))[:3]),
                         (src.read('textures\\' + textures[0]), src.read('textures\\' + textures[npc_skin.SPECULAR])),
                         _worker['templates'][female], race_shade(export, face.edid),
                         npc_skin.untinted_face(src, facegeom.face_diffuse(src, npc, race, female), size),
                         fnv_relief(export, face.edid))


def reshaped_heads(face: Face) -> tuple:
    """wrap.heads of the face: its head on FNV's average head, and on its own FNV head."""
    src, plugin = _worker['src'], _worker['plugin']
    features = wrap.Features.of(src, *facegeom.npc_face(src, plugin, face.form_id)[:3])
    rest = facegeom.build(src, plugin, face.form_id, shaped=False)
    return wrap.heads(rest, npc_head(_worker['export'], face.edid)[0], features)


def skin_face(face: Face) -> tuple:
    """Write the face's skin and FaceGeom, a reshaped one's in its FNV shape; (FormID, QNAM RGB, report lines, the
    rear head normal maps it names, for write_normals).
    See: docs/fork/fo4_facegen_plan.md#wrapped-heads
    """
    stem, plugin = f'{face.form_id:08X}', _worker['plugin']
    folder = _worker['data'] / own_facegen.FACE_DIR / plugin
    rear = (_worker['data'] / 'Textures', f'{own_facegen.FACE_PATH}\\{plugin}\\{stem}_rear')
    drawn, shape = reshaped_heads(face) if face.reshaped else (nif_path(face).read_bytes(), None)
    laid = face_shape(drawn) if shape else None
    nif, qnam, lines, normals = npc_skin.skinned(skin_of(face, laid), drawn, folder, stem, rear)
    nif_path(face).write_bytes(reshape.moved(nif, shape) if shape else nif)
    return face.form_id, qnam, lines, normals


def write_normals(src: facegeom.Sources, data_dir: Path, normals: dict) -> None:
    """Write skin_face's normal maps `normals` into `data_dir`, read through `src`."""
    npc_skin.write_normals(lambda path: src.read('textures\\' + path), data_dir / 'Textures', normals)


def patch(plugin_path: Path, edits: dict) -> None:
    """Apply `edits` {FormID: edit(raw, [(tag, data offset, size)])} to the plugin's NPC_ records where they lie."""
    raw = bytearray(plugin_path.read_bytes())
    for rec, _ in walk(bytes(raw), b'NPC_'):
        edit = edits.get(rec.form_id)
        if edit:
            edit(raw, record_subrecords(raw, rec.offset, rec.size))
    plugin_path.write_bytes(bytes(raw))


def slider_edit(rows: dict, weights: list):
    """An edit writing sculpt values `rows` {region: controls} (each FMRS by its FMRI) and preset `weights`."""
    def edit(raw: bytearray, subs: list) -> None:
        """Patch the record's FMRS and MSDV."""
        region = None
        for tag, at, size in subs:
            region = struct.unpack_from('<I', raw, at)[0] if tag == b'FMRI' else region
            if tag == b'FMRS' and region in rows:
                struct.pack_into(f'<{sculpt.CONTROLS}f', raw, at, *rows[region])
            elif tag == b'MSDV':
                struct.pack_into(f'<{size // 4}f', raw, at, *weights)
    return edit


def tone_edit(qnam: np.ndarray, layers: frozenset):
    """An edit scaling the record's QNAM to `qnam` and its Skin Tone layer colour by the same scale."""
    def edit(raw: bytearray, subs: list) -> None:
        """Patch the record's QNAM and Skin Tone TEND."""
        at = next(a for t, a, _ in subs if t == b'QNAM')
        scale, layer = npc_skin.tone_scale(qnam, bytes(raw[at:at + 16])), None
        for tag, at, size in subs:
            layer = struct.unpack_from('<HH', raw, at)[1] if tag == b'TETI' else layer
            if tag == b'QNAM' or (tag == b'TEND' and layer in layers and size >= 4):
                raw[at:at + size] = tint.scaled_tone(tag, bytes(raw[at:at + size]), scale)
    return edit


def refine(job: tuple, faces: list) -> list:
    """Refit every face (refit_face) to the export and patch the plugin; report lines."""
    fits = pool(job, refit_face, faces)
    patch(job[1] / reader(job), full_ids(job, {fid: slider_edit(values, weights) for fid, values, weights, _ in fits}))
    misses = [miss for *_, miss in fits]
    return [f'sliders refitted to the export: {len(fits)} faces, rms miss median {np.median(misses):.3f}, '
            f'max {max(misses):.3f}'] if fits else []
