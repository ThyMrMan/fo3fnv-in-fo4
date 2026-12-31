"""The faces stage's work: every face of a plugin, its own NPCs' and those of its masters' it overrides, each taken by
one worker from its record to its finished files, and the slider and skin tone patches of its record.

A face is its head (facegen_own); for a fitted NPC also the refit of its sliders to that head's miss, the head
again, and its skin (facegen_skin_cache). The finished face is one work cache entry, keyed by the fields of its
record a face can use; the head and skin entries below it serve a face whose own entry is stale.
"""

import collections
import dataclasses
import functools
from pathlib import Path

import numpy as np

from fo4_import.face.facegeom import Rec
from fo4_import.pipeline import work_cache
from fo4_import.spike import facegen_inherit, facegen_own, facegen_skin, facegen_skin_cache
from fo4_import.spike.face_fit import record_subrecords
from fo4_import.spike.face_steps import Step, held, miss_reason, recorded, write_files
from record_convert.base.plugin_reader import REC_HDR
from record_convert.base.writer import pack_subrecord

#: The work cache site of a finished face.
SITE = 'whole_face'
#: What --reshape says for every fitted person.
EVERYONE = 'all'
#: NPC_ fields no face is drawn from: scripts, factions, packages, items, perks, voice, stats, class, combat, names.
NOT_FACE = frozenset(tag.encode() for tag in (
    'VMAD SNAM INAM VTCK LTPT LTPC TPTA SPCT SPLO DEST PRKZ PRKR PRPS ATKR SPOR OCOR GWOR ECOR FCPL COCT CNTO COED '
    'AIDT PKID KSIZ KWDA CNAM FULL SHRT DNAM ZNAM GNAM CSCR DOFT SOFT DPLT CRIF PTRN STCP').split())


@dataclasses.dataclass(frozen=True)
class Order:
    """A face to finish: the plugin that adds the NPC (its FaceGen's folder), its local FormID there, and its fitted
    Face (None: its head as the plugin has it)."""

    owner: str
    form_id: int
    face: 'facegen_skin.Face | None'


@dataclasses.dataclass
class Done:
    """What finished() did: whether the CK exports a face, (sculpt rows, preset weights, rms miss) and (QNAM RGB,
    report lines, normal maps) of a fitted one, why the work cache missed ('' when it did not), and its error."""

    order: Order
    exported: bool = False
    sliders: 'tuple | None' = None
    skin: 'tuple | None' = None
    why: str = ''
    error: str = ''


def orders(job: tuple, names: frozenset) -> list:
    """The Orders of every NPC the plugin adds and of every face it changes of a master's (facegen_inherit.changed),
    the fitted ones in `names` (lower case, EVERYONE) taking FNV's head shape."""
    export_dir, data_dir, plugin, _ = job
    forms = {plugin: facegen_own.own_npcs(data_dir / plugin), **facegen_inherit.changed(data_dir, plugin, export_dir)}
    out = []
    for owner, ids in forms.items():
        faces = facegen_skin.fitted_npcs(data_dir / plugin, export_dir, None if owner == plugin else owner)
        fitted = {f.form_id: f for f in reshaped(faces, names)}
        out += [Order(owner, form_id, fitted.get(form_id)) for form_id in ids]
    return out


def reshaped(faces: list, names: frozenset) -> list:
    """`faces`, those in `names` (lower case, EVERYONE) taking FNV's head shape.
    See: docs/fork/fo4_facegen_plan.md#wrapped-heads
    """
    return [dataclasses.replace(f, reshaped=EVERYONE in names or f.edid.lower() in names) for f in faces]


def patched(npc: Rec, edit) -> Rec:
    """NPC record `npc` as facegen_skin.patch() writes it with `edit`."""
    raw = bytearray(REC_HDR) + b''.join(pack_subrecord(tag.decode('latin-1'), data) for tag, data in npc.subs)
    edit(raw, record_subrecords(raw, 0, len(raw) - REC_HDR))
    return Rec(npc.owner, npc.sig, bytes(raw[REC_HDR:]))


def refitted(face: facegen_skin.Face, npc: Rec) -> tuple:
    """(Done.sliders of refit_face(`face`), record `npc` with them)."""
    _, rows, weights, miss = facegen_skin.refit_face(face)
    return (rows, weights, miss), patched(npc, facegen_skin.slider_edit(rows, weights))


def made(order: Order, head: Step) -> tuple:
    """(Done.sliders, Done.skin, Steps) of the face finished in this worker from its `head`, its files written.
    See: docs/fork/fo4_facegen_plan.md#second-pass
    """
    worker, face = facegen_skin.shared(), order.face
    src, key = worker['src'], (order.owner.lower(), order.form_id)
    write_files(worker['data'], head.files)
    if face is None or head.files is None:
        return None, None, [head]
    (sliders, src.records[key]), *kept, _ = recorded(src, functools.partial(refitted, face, src.records[key]))
    again = facegen_own.cached_files(src, order.owner, order.form_id, ())
    write_files(worker['data'], again.files)
    skin = facegen_skin_cache.skin_face(face)
    return sliders, skin.value, [head, Step(None, {}, *kept), again, skin]


def whole(order: Order, head: Step, inputs: tuple, group: tuple) -> tuple:
    """(exported, sliders, skin) of made(), kept in the work cache under `inputs` with all its Steps' files, what they
    read but the NPC's own record, and their code."""
    sliders, skin, steps = made(order, head)
    files = None if steps[0].files is None else {rel: data for s in steps for rel, data in s.files.items()}
    read, other, ran = ({k: v for s in steps for k, v in getattr(s, name).items()}
                        for name in ('read', 'outside', 'ran'))
    read.pop((order.owner.lower(), order.form_id), None)
    value = files is not None, sliders, skin
    work_cache.store_latest(SITE, __name__, group, inputs, (read, other, files, value), ran)
    return value


def finished(order: Order) -> Done:
    """The face finished in a facegen_skin worker, from the work cache while its entry is current, else made; a head
    that fails gives its error."""
    worker, face = facegen_skin.shared(), order.face
    worker['plugin'], src = order.owner, worker['src']
    npc = src.records[order.owner.lower(), order.form_id]
    fields = held(Rec(npc.owner, npc.sig, [(tag, data) for tag, data in npc.subs if tag not in NOT_FACE]))
    tones = {sex: tone.round(6).tolist() for sex, tone in worker['templates'].items()} if face else None
    inputs = (order.owner, order.form_id, fields, src.masters.get(npc.owner), face, tones)
    kept = work_cache.lookup(SITE, __name__, inputs)
    why = miss_reason(src, SITE, inputs, kept, kept[1] if kept else {})
    if not why:
        write_files(worker['data'], kept[2])
        return Done(order, *kept[3])
    try:
        head = facegen_own.cached_files(src, order.owner, order.form_id,
                                        facegen_own.drawn_kinds(face and not face.own), brows=face is None)
    except Exception as e:
        return Done(order, error=f'{type(e).__name__}: {e}')
    return Done(order, *whole(order, head, inputs, (npc.owner, order.owner, order.form_id)), why)


def shared_normal(item: tuple) -> None:
    """Write one (path, region) of the normal maps faces share."""
    worker = facegen_skin.shared()
    facegen_skin.write_normals(worker['src'], worker['data'], dict([item]))


def drawn(job: tuple, wanted: list) -> list:
    """finished() over `wanted` in worker processes, then the normal maps the skins share, each once.
    Faces with their own face set come last: a worker's entries also list the code its earlier faces ran.
    See: docs/fork/fo4_facegen_plan.md#skin-misses
    """
    if not wanted:
        return []
    with facegen_skin.pool(job, len(wanted)) as executor:
        done = list(executor.map(finished, sorted(wanted, key=lambda o: bool(o.face and o.face.own)), chunksize=4))
        normals = {name: region for d in done if d.skin for name, region in d.skin[2].items()}
        list(executor.map(shared_normal, normals.items()))
    return done


def edits(plugin_path: Path, plugin: str, layers: frozenset, done: list) -> dict:
    """{FormID in `plugin_path`: edit} writing the sliders and skin tone of every fitted face of `done`."""
    data, slots = plugin_path.read_bytes(), {}
    for owner in {d.order.owner for d in done}:
        slots[owner] = facegen_skin.slot_of(data, None if owner == plugin else owner) << 24

    def both(sliders: tuple, qnam: np.ndarray):
        """An edit of the sliders, then the tone."""
        parts = facegen_skin.slider_edit(*sliders[:2]), facegen_skin.tone_edit(qnam, layers)
        return lambda raw, subs: [part(raw, subs) for part in parts]
    return {slots[d.order.owner] | d.order.form_id: both(d.sliders, d.skin[0]) for d in done if d.skin}


def summary(owner: str, done: list) -> list:
    """Report lines of plugin `owner`'s faces."""
    faces, misses = [d for d in done if d.exported], collections.Counter(d.why for d in done if d.exported and d.why)
    fits = [d.sliders[2] for d in faces if d.sliders]
    failed = sorted((d.order.form_id, d.error) for d in done if d.error)
    lines = [f'{owner} faces: {len(faces)} ({len(faces) - misses.total()} from the work cache), not exported (as the '
             f'CK): {len(done) - len(faces) - len(failed)}, failed: {len(failed)}']
    lines += [f'  work cache missed {count}: {why}' for why, count in misses.most_common()]
    lines += [f'  {form_id:08X} {error}' for form_id, error in failed]
    lines += [f'  fitted: {len(fits)}, rms miss median {np.median(fits):.3f}, max {max(fits):.3f}'] if fits else []
    return lines + [f'  {d.order.form_id:08X} {line}' for d in faces if d.skin for line in d.skin[1]]


def run(job: tuple, names: frozenset = frozenset()) -> list:
    """Finish every face (orders) of job = (export, data folder, plugin, Skin Tone layers), its patches written into
    the plugin in one pass; report lines."""
    _, data_dir, plugin, layers = job
    done = drawn(job, orders(job, names))
    facegen_skin.patch(data_dir / plugin, edits(data_dir / plugin, plugin, layers, done))
    by_owner = {}
    for d in sorted(done, key=lambda d: d.order.form_id):
        by_owner.setdefault(d.order.owner, []).append(d)
    shaped = [d.order.face.edid for d in done if d.skin and d.order.face.reshaped]
    return ([line for owner, group in by_owner.items() for line in summary(owner, group)]
            + [f'people given FNV\'s head shape: {", ".join(shaped) or "none"}'])
