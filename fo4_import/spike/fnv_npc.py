"""An FNV NPC's head as the face spikes read it: head mesh, face texture, head parts, and its frame on FO4's head.

The head, FaceGen and race come from the export. FNV's NPC head parts (PNAM)
and HDPT models are not exported yet, so they are read from FalloutNV.esm.
The frame maps FNV head coordinates onto the FO4 head (face.bake.align).
FNV head parts carry no type: one drawn as hair (its mesh names a hair
layer) centred below the eyes is facial hair, one above them a brow; one
not drawn as hair (FNV's Eyepatch) is worn as its own part (worn_parts).

See: docs/fork/fo4_spikes.md#spike-2-hair
"""

import struct
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np

from fo4_import.face import eye_paint, hair
from fo4_import.face.bake import align, surface
from fo4_import.face.fnv_head import FnvHead, coefficients, head, head_file
from fo4_import.face.texture import fnv_texture, rgb, slopes
from fo4_import.nif import fnv_file
from fo4_import.nif.convert_static import smoothness, spec_image
from fo4_import.pipeline.export_index import asset_root, export_file, export_records, plugin_sources
from fo4_import.pipeline.master_plugin import renumbered
from fo4_import.pipeline.master_space import identity
from fo4_import.spike.alternates import look
from record_convert.base.plugin_reader import subrecords, walk, zstr

#: FNV race head part index of the left eye mesh.
FNV_EYE_PART = 6
#: FNV texture set slot of a hair layer (_hl), which only the head parts FNV draws as hair name.
HAIR_LAYER = 2
#: Per race head part key, the head texture FNV's playable races share: the skin FO4's face bases stand for.
STOCK_SKIN = {'MalePart[0]': 'characters\\male\\headhuman.dds', 'FemalePart[0]': 'characters\\female\\headhuman.dds'}
#: Per race body part key, the body texture FNV's playable races share: what race_shade measures a race against.
STOCK_BODY = {'MalePart[0]': 'characters\\male\\upperbodymale.dds',
              'FemalePart[0]': 'characters\\female\\upperbodyfemale.dds'}
#: HAIR DATA flags barring a sex, by whether it is female: Not Male, Not Female.
HAIR_BARRED = {False: 0x2, True: 0x4}
#: The eyes (EYES ICON, lower case) FNV gives anyone whose race lists none.
DEFAULT_EYES = 'characters\\eyes\\eyedefault.dds'
#: A stock texel no brighter than this in every channel is padding outside the UV islands, not skin.
PADDING_LEVEL = 16
#: The hair texture standing in for one no layer holds: opaque white, so its hair color alone.
NO_TEXTURE = np.full((1, 1, 4), 255, np.uint8)


@dataclass
class Frame:
    """An FNV NPC on the FO4 head: its head, records, FNV-to-FO4 mapping and eye height range (FO4 z)."""
    fnv: FnvHead
    npc: dict
    race: dict
    part: str
    to_fo4: object
    eyes: tuple


def first(value):
    """An export value that may repeat: its first."""
    return value[0] if isinstance(value, list) else value


def record(export_dir: Path, kind: str, form_id: str) -> dict:
    """An exported record by FormID."""
    return next(r for r in export_records(export_dir, kind) if r['FormID'] == form_id)


@cache
def _by_id(export_dir: str, kind: str) -> dict:
    """{FormID: record} of an export's `kind` records."""
    return {r['FormID']: r for r in export_records(export_dir, kind)}


def as_drawn(export_dir: Path, npc: dict) -> dict:
    """FNV NPC_ `npc` with the HNAM.Hair and ENAM.Eyes FNV draws it in: its own hair if its race lists it for its sex,
    else the race's default for the sex; its own eyes, else the race's first, else DEFAULT_EYES. A field is left out
    where FNV draws none.
    See: docs/fork/fo4_spikes.md#race-looks
    """
    race = _by_id(str(export_dir), 'RACE').get(npc.get('RNAM.Race'))
    if race is None:
        return npc
    hairs, eyes = _by_id(str(export_dir), 'HAIR'), _by_id(str(export_dir), 'EYES')
    female = bool(int(npc.get('ACBS.Flags', 0)) & 1)
    hair_id, eyes_id = npc.get('HNAM.Hair'), npc.get('ENAM.Eyes')
    listed = {race.get(f'Hair[{i}]') for i in range(int(race.get('HairCount', 0)))}
    if hair_id not in listed & set(hairs) or int(hairs[hair_id].get('DATA.Flags', 0)) & HAIR_BARRED[female]:
        hair_id = race.get('DNAM.FemaleHair' if female else 'DNAM.MaleHair')
    if eyes_id not in eyes:
        fallback = next((f for f, r in eyes.items() if r.get('ICON', '').lower() == DEFAULT_EYES), None)
        eyes_id = race.get('Eyes[0]', fallback)
    drawn = {k: v for k, v in npc.items() if k not in ('HNAM.Hair', 'ENAM.Eyes')}
    drawn.update({'HNAM.Hair': hair_id} if hair_id in hairs else {})
    drawn.update({'ENAM.Eyes': eyes_id} if eyes_id in eyes else {})
    return drawn


def asset(export_dir: Path, folder: str, rel: str) -> Path:
    """An exported asset's path (lower case, forward slashes) under `folder`."""
    return export_file(export_dir, folder, rel.replace(chr(92), '/').lower())


def npc_race(export_dir: Path, edid: str) -> tuple:
    """(NPC record as_drawn, race record, race head part key) of FNV NPC `edid`."""
    npc = as_drawn(export_dir, next(r for r in export_records(export_dir, 'NPC_') if r.get('EditorID') == edid))
    race = record(export_dir, 'RACE', npc['RNAM.Race'])
    return npc, race, 'FemalePart[0]' if int(npc.get('ACBS.Flags', 0)) & 1 else 'MalePart[0]'


def npc_head(export_dir: Path, edid: str) -> tuple:
    """(FNV head, NPC record, race record, race head part key) of FNV NPC `edid`."""
    npc, race, part = npc_race(export_dir, edid)
    model = first(race[part + '.Model'])
    return head(asset_root(export_dir, 'meshes'), model, npc.get('FGGS', ''), npc.get('FGGA', '')), npc, race, part


def fnv_face(export_dir: Path, edid: str) -> tuple:
    """(FNV head, (stock skin, FaceGen colour offset, race skin minus stock skin or None)) of FNV NPC `edid`,
    from its race's head part and FaceGen; None (and the race's skin as stock) on a race using STOCK_SKIN. All
    are in the race texture's size and UV layout.
    See: docs/fork/fo4_facegen_plan.md#race-skin
    """
    fnv, npc, race, part = npc_head(export_dir, edid)
    egt = head_file(asset_root(export_dir, 'meshes'), first(race[part + '.Model']), '.egt')
    texture = asset(export_dir, 'textures', first(race[part + '.Texture']))
    skin, offset = fnv_texture(texture, egt, coefficients(npc.get('FGTS', ''), 50))
    stock = asset(export_dir, 'textures', STOCK_SKIN[part])
    if stock == texture or not stock.is_file():
        return fnv, (skin, offset, None)
    stock = rgb(stock, skin.shape[:2])
    return fnv, (stock, offset, skin - stock)


def bare_face(export_dir: Path, edid: str) -> tuple:
    """fnv_face of FNV NPC `edid`, the eyes FNV paints on the skin cleared."""
    fnv, pieces = fnv_face(export_dir, edid)
    return fnv, eye_paint.cleared(fnv, pieces)


def race_shade(export_dir: Path, edid: str) -> np.ndarray:
    """Per channel, FNV NPC `edid`'s race body texture over the stock body (STOCK_BODY): the race's overall
    shade, which the skin tone carries; ones for a race on the stock body.
    See: docs/fork/fo4_look_races_plan.md#face
    """
    _, race, part = npc_race(export_dir, edid)
    textures = race.get(part + '.Texture')
    stock = asset(export_dir, 'textures', STOCK_BODY[part])
    body = asset(export_dir, 'textures', textures[1]) if isinstance(textures, list) and len(textures) > 1 else stock
    return np.ones(3) if body == stock or not body.is_file() else body_shade(body, stock)


@cache
def body_shade(body: Path, stock: Path) -> np.ndarray:
    """Per channel, the median of `body` over the median of `stock` (resized to it), on `stock`'s skin texels."""
    race = rgb(body)
    clean = rgb(stock, race.shape[:2])
    skin = clean.max(2) > PADDING_LEVEL
    return np.median(race[skin], 0) / np.median(clean[skin], 0)


def fnv_shine(export_dir: Path, edid: str) -> np.ndarray:
    """FNV NPC `edid`'s skin shine as an FO4 specular map image (spec_image, float) in its head's UVs: the alpha
    of the race head texture's normal map (else the head mesh's own) at the head material's glossiness; none (black)
    where no layer holds either.
    See: docs/fork/fo4_facegen_plan.md#fnv-shine
    """
    _, race, part = npc_race(export_dir, edid)
    blocks = fnv_file.read(asset(export_dir, 'meshes', first(race[part + '.Model']))).blocks
    glossiness = next(b.glossiness for b in blocks if hasattr(b, 'glossiness'))
    normal = asset(export_dir, 'textures', first(race[part + '.Texture'])[:-4] + '_n.dds')
    if not normal.is_file():
        textures = next(b.textures for b in blocks if type(b).__name__ == 'BSShaderTextureSet')
        normal = asset(export_dir, '', textures[1].decode())
    return spec_image(normal.read_bytes(), smoothness(glossiness)).astype(float) if normal.is_file() else np.zeros((1, 1, 3))


def fnv_relief(export_dir: Path, edid: str) -> 'np.ndarray | None':
    """FNV NPC `edid`'s race head normal map's height slopes (texture.slopes) minus the stock skin's (STOCK_SKIN)
    in the race texture's UVs; None for a race on the stock skin or without both maps.
    See: docs/fork/fo4_facegen_plan.md#race-relief
    """
    _, race, part = npc_race(export_dir, edid)
    texture = first(race[part + '.Texture'])
    own, stock = (asset(export_dir, 'textures', t[:-4] + '_n.dds') for t in (texture, STOCK_SKIN[part]))
    if own == stock or not (own.is_file() and stock.is_file()):
        return None
    return relief_between(own, stock)


@cache
def relief_between(own: Path, stock: Path) -> np.ndarray:
    """Normal map `own`'s height slopes minus `stock`'s (resized to it)."""
    relief = rgb(own)
    return slopes(relief / 127.5 - 1.0) - slopes(rgb(stock, relief.shape[:2]) / 127.5 - 1.0)


def _forms(subs: list, tag: bytes) -> list:
    """The FormID each `tag` of `subs` holds."""
    return [struct.unpack('<I', d)[0] for t, d in subs if t == tag]


@cache
def _esm_records(esm_path: Path, mapping: tuple, game: str) -> tuple:
    """({NPC: [PNAM head parts]}, {HDPT: (EditorID, model, [HNAM extra parts], its alternate textures)}, {TXST: base
    texture}) of an FNV plugin, FormIDs through `mapping`."""
    npcs, parts, sets, raw = {}, {}, {}, Path(esm_path).read_bytes()
    for rec, _ in walk(renumbered(raw, mapping, game) if mapping and not identity(mapping) else raw,
                       b'NPC_', b'HDPT', b'TXST'):
        subs = list(subrecords(rec.body))
        fields = dict(subs)
        if rec.sig == b'NPC_':
            npcs[rec.form_id] = _forms(subs, b'PNAM')
        elif rec.sig == b'TXST':
            sets[rec.form_id] = zstr(fields.get(b'TX00', b'\0'))
        else:
            parts[rec.form_id] = (zstr(fields[b'EDID']), zstr(fields.get(b'MODL', b'\0')), _forms(subs, b'HNAM'),
                                  fields.get(b'MODS', bytes(4)))
    return npcs, parts, sets


def head_parts(export_dir: Path, form_id: int) -> list:
    """Sorted [(EditorID, model[, part_texture])] of the NPC's owned_parts.
    See: docs/fork/fo4_pipeline.md#face-fit-head-parts
    """
    return sorted((edid, model, *filter(None, [part_texture(export_dir, part)]))
                  for part, edid, model in owned_parts(export_dir, form_id))


def part_texture(export_dir: Path, part: int) -> str:
    """The base texture FNV head part `part` puts on its mesh; '' for none.
    See: docs/fork/fo4_facegen_plan.md#beard-textures
    """
    return _head_chain(str(export_dir))[1][part][3]


def worn_parts(export_dir: Path, form_id: int) -> list:
    """Sorted owned_parts of the NPC not drawn as hair (hair_drawn): the eyepatch.
    See: docs/fork/fo4_spikes.md#spike-2-hair
    """
    return sorted(p for p in owned_parts(export_dir, form_id) if not hair_drawn(asset(export_dir, 'meshes', p[2])))


def owned_parts(export_dir: Path, form_id: int) -> list:
    """[(HDPT FormID, EditorID, model)] of FNV NPC `form_id`'s head parts (PNAM) and their extra parts (HNAM) that have
    a model, each once, in PNAM order, from the newest plugin of `export_dir`'s master chain holding it (a DLC build
    fits its masters' NPCs too), its parts from any of them. FNV draws them as a set.
    See: docs/fork/fo4_pipeline.md#face-fit-head-parts
    """
    chain, parts = _head_chain(str(export_dir))
    left, owned = list(next((npcs[form_id] for npcs in chain if form_id in npcs), [])), {}
    while left:
        part = left.pop(0)
        if part in parts and part not in owned:
            owned[part] = parts[part][:2]
            left = parts[part][2] + left
    return [(p, edid, model) for p, (edid, model) in owned.items() if model]


@cache
def _head_chain(export_dir: str) -> tuple:
    """([{NPC: [PNAM head parts]}] of `export_dir`'s master chain, newest first; {HDPT: (EditorID, model, [extra
    parts], part_texture())} of the chain, the newest plugin's winning), once per process.
    See: docs/fork/fo4_build_speed.md#staged-first
    """
    chain = [_esm_records(*source) for source in plugin_sources(export_dir)]
    parts, sets = {}, {}
    for _, held, textures in chain:
        parts, sets = {**held, **parts}, {**textures, **sets}
    shown = {part: dict(look(mods, sets)).get(0) for part, (*_, mods) in parts.items()}
    return [npcs for npcs, *_ in chain], {part: (*held[:3], f'textures\\{shown[part]}' if shown[part] else '')
                                          for part, held in parts.items()}


def eye_mesh(export_dir: Path, race: dict, part: str) -> Path:
    """The FNV race's left eye mesh for the head part key `part`."""
    return asset(export_dir, 'meshes', race[part.replace('[0]', f'[{FNV_EYE_PART}]') + '.Model'])


def frame(export_dir: Path, edid: str, fo4_face: np.ndarray) -> Frame:
    """FNV NPC `edid` placed on the FO4 face `fo4_face` (its vertex positions)."""
    fnv, npc, race, part = npc_head(export_dir, edid)
    s, r, t = align(fo4_face, fnv.mean, surface(fnv.mean, fnv.triangles))
    to_fo4 = lambda p: ((p - t) @ r) / s
    eye_z = to_fo4(hair.fnv_shape(eye_mesh(export_dir, race, part))[0])[:, 2]
    return Frame(fnv, npc, race, part, to_fo4, (eye_z.min(), eye_z.max()))


@cache
def hair_drawn(mesh: Path) -> bool:
    """Whether FNV head part mesh `mesh` names a hair layer (HAIR_LAYER)."""
    sets = [b.textures for b in fnv_file.read(mesh).blocks if type(b).__name__ == 'BSShaderTextureSet']
    return any(len(t) > HAIR_LAYER and t[HAIR_LAYER] for t in sets)


def sorted_parts(export_dir: Path, at: Frame) -> tuple:
    """([facial hair (mesh, base texture) paths], [brows' likewise], [unmapped EditorIDs]) of the NPC's head parts; a
    part not drawn as hair (hair_drawn) is unmapped wherever it sits.
    See: docs/fork/fo4_spikes.md#spike-2-hair
    """
    facial, brows, unmapped = [], [], []
    for edid, model, *swapped in head_parts(export_dir, int(at.npc['FormID'], 16)):
        path = asset(export_dir, 'meshes', model)
        side = beside_eyes(path, at)
        (facial if side < 0 else brows if side else unmapped).append(
            (path, asset(export_dir, '', *swapped or [hair.fnv_shape(path)[3]])) if side else edid)
    return facial, brows, unmapped


def beside_eyes(mesh: Path, at: Frame) -> int:
    """-1 for a mesh drawn as hair below the eyes, 1 for one above them, else 0."""
    centre = at.to_fo4(hair.fnv_shape(mesh)[0]).mean(0)[2] if hair_drawn(mesh) else None
    return 0 if centre is None else -1 if centre < at.eyes[0] else int(centre > at.eyes[1])


def facial_parts(export_dir: Path, at: Frame) -> list:
    """The NPC's owned_parts that are facial hair (beside_eyes), by FormID."""
    return sorted(p for p in owned_parts(export_dir, int(at.npc['FormID'], 16))
                  if beside_eyes(asset(export_dir, 'meshes', p[2]), at) < 0)


def hair_rgb(texture_path: Path, npc: dict) -> np.ndarray:
    """The colours FNV draws a hair texture in for `npc` (drawn_hair at its HCLR)."""
    return drawn_hair(texture_path, tuple(int(npc[f'HCLR.{c}']) for c in 'RGB'))


def drawn_hair(texture_path: Path, hclr: tuple) -> np.ndarray:
    """RGBA FNV draws a hair texture (else NO_TEXTURE) and its _hl layer in."""
    layer = texture_path.with_name(texture_path.stem + '_hl.dds')
    texture = hair.image(texture_path) if texture_path.is_file() else NO_TEXTURE
    return hair.fnv_hair_rgb(texture, hair.image(layer) if layer.exists() else texture, hclr)
