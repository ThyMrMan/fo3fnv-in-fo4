"""An FNV NPC's hair, facial hair, eyes and hair colour chosen among FO4's (face.hair) for its clone.

The clone loses the stand-in's eye, hair and facial hair parts and their
extras, gains the chosen ones and their extras, and takes the chosen hair
colour (HCLF, which FO4 also uses for facial hair). FNV brows become tint
layers (spike.face_fit); FNV parts of no FO4 kind are reported.

See: docs/fork/fo4_spikes.md#spike-2-hair
"""

import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from fo4_import.face import hair, hair_styles
from fo4_import.face.bake import positions, surface, triangles, uvs
from fo4_import.face.memo import digest
from fo4_import.nif import file as nif_file
from fo4_import.spike import fnv_npc
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: FNV ACBS flag Female.
FEMALE = 0x1
#: FO4 HDPT types whose shapes are the skull that hides hair behind it: face, head rear.
SKULL_TYPES = (1, 9)


@dataclass
class HeadChoice:
    """The FO4 parts and hair colour chosen for one FNV NPC, with their coverage distances."""
    hair: int = None
    facial_hair: int = None
    eyes: int = None
    colour: int = None
    distances: dict = field(default_factory=dict)
    unmapped: list = field(default_factory=list)


def skull(assets: hair.Fo4Assets, baseline: bytes) -> tuple:
    """(face points, head depths per view, points of its skin) of the baseline FaceGen NIF's face and head rear."""
    nif = nif_file.read(baseline)
    types = {assets.edid(f): struct.unpack('<I', s[b'PNAM'][0])[0] for f, s in assets.parts.items() if b'PNAM' in s}
    shapes = [raw for kind, raw in nif.blocks if kind in hair.SHAPES and isinstance(raw, bytes)
              and types.get(nif.strings[struct.unpack_from('<i', raw, 0)[0]]) in SKULL_TYPES]
    face = max(shapes, key=lambda raw: len(positions(raw)))
    points = np.vstack([hair.samples(positions(r), triangles(r), uvs(r))[0] for r in shapes])
    return positions(face), hair.head_depths(points), points


def _drawn(mesh: Path, drawn: np.ndarray, at: fnv_npc.Frame) -> tuple:
    """hair.coverage's (points, opacity) of an FNV hair mesh drawn with RGBA `drawn`."""
    points, tris, uv, _ = hair.fnv_shape(mesh)
    spread, spread_uv = hair.samples(at.to_fo4(points), tris, uv)
    return spread, hair.texels(drawn, spread_uv)[:, 3] / 255


def _hair(choice: HeadChoice, assets, export_dir: Path, at: fnv_npc.Frame, depths: list) -> None:
    """Choose the hair (among hair_styles.candidates) and the hair colour; none for an NPC FNV draws bald (as_drawn,
    or a hair mesh with no shape)."""
    if 'HNAM.Hair' not in at.npc:
        return
    record = fnv_npc.record(export_dir, 'HAIR', at.npc['HNAM.Hair'])
    mesh = fnv_npc.asset(export_dir, 'meshes', record['Model.MODL'])
    if not hair.part_shapes(mesh):
        return
    drawn = fnv_npc.hair_rgb(fnv_npc.asset(export_dir, 'textures', record['ICON']), at.npc)
    target = hair.coverage([_drawn(mesh, drawn, at)], depths)
    female = bool(int(at.npc.get('ACBS.Flags', 0)) & FEMALE)
    among, _ = hair_styles.candidates(assets, record, female)
    choice.hair, choice.distances['hair'] = hair.best_part(assets, hair.HAIR, female, target, depths, among)
    choice.colour = _colour(assets, choice.hair, drawn)


def _colour(assets, part: int, drawn: np.ndarray) -> int:
    """The hair colour drawing FO4 hair or beard `part` nearest FNV's `drawn`."""
    return hair.best_hair_colour(assets, assets.shapes(part)[0][1], hair.fnv_hair_colour(drawn))


def _beard(choice: HeadChoice, assets, export_dir: Path, at: fnv_npc.Frame, head: tuple) -> None:
    """Choose the facial hair on `head` = (depths, skin points) of skull(), and with no hair to go by the hair colour,
    which FO4 draws beards in too."""
    facial, _, choice.unmapped = fnv_npc.sorted_parts(export_dir, at)
    if not facial:
        return
    textures = [fnv_npc.mesh_texture(export_dir, mesh) for mesh in facial]
    drawn = [_drawn(m, hair.image(t).astype(float), at) for m, t in zip(facial, textures)]
    skin = cKDTree(at.to_fo4(surface(at.fnv.mean, at.fnv.triangles.astype(np.int64))[0]))
    choice.facial_hair, choice.distances['facial hair'] = hair.best_beard(
        assets, (hair.coverage(drawn, head[0], sheer=True),hair.height(drawn, skin)), *head)
    if choice.colour is None:
        choice.colour = _colour(assets, choice.facial_hair, fnv_npc.hair_rgb(textures[0], at.npc))


def choose(export_dir: Path, edid: str, assets: hair.Fo4Assets, baseline: bytes) -> HeadChoice:
    """The FO4 hair, facial hair, eyes and hair colour for FNV NPC `edid` (HumanRace, its sex's parts); none for a
    part FNV draws none of (fnv_npc.as_drawn), nor eyes whose texture no layer holds."""
    face, *head = assets.kept_value(('skull', digest(baseline)), lambda: skull(assets, baseline))
    at = fnv_npc.frame(export_dir, edid, face)
    choice = HeadChoice()
    _hair(choice, assets, export_dir, at, head[0])
    _beard(choice, assets, export_dir, at, head)
    if 'ENAM.Eyes' not in at.npc:
        return choice
    texture = fnv_npc.asset(export_dir, 'textures', fnv_npc.record(export_dir, 'EYES', at.npc['ENAM.Eyes'])['ICON'])
    female = bool(int(at.npc.get('ACBS.Flags', 0)) & FEMALE)
    if texture.is_file():
        choice.eyes = hair.best_eyes(assets, female, hair.fnv_eye_look(hair.image(texture)))
    return choice


def head_parts_edit(choice: HeadChoice, assets: hair.Fo4Assets, swaps: dict = None, worn: list = ()):
    """A clone edit swapping in the chosen eyes, hair, facial hair (with extras, or the parts `swaps` gives in a
    chosen part's place) and hair colour, then adding the `worn` parts (a bald NPC's empty hair among them:
    own_heads.of); with no eyes chosen the clone keeps its own."""
    replaced = (hair.HAIR, hair.FACIAL_HAIR) + ((hair.EYES,) if choice.eyes is not None else ())
    chosen = [p for p in (choice.eyes, choice.hair, choice.facial_hair) if p is not None]
    added = [q for p in chosen for q in (swaps or {}).get(p, [p] + assets.extras(p))] + list(worn)

    def edit(subs: bytes) -> bytes:
        """The clone's subrecords with its head parts and hair colour replaced."""
        own = [struct.unpack('<I', d)[0] for t, d in subrecords(subs) if t == b'PNAM']
        dropped = {q for p in own if struct.unpack('<I', assets.parts[p].get(b'PNAM', [b'\0' * 4])[0])[0] in replaced
                   for q in [p] + assets.extras(p)}
        out, placed = b'', False
        for tag, data in subrecords(subs):
            if tag == b'PNAM' and not placed:
                out += b''.join(pack_subrecord('PNAM', struct.pack('<I', p)) for p in added)
                placed = True
            if tag == b'PNAM' and struct.unpack('<I', data)[0] in dropped:
                continue
            colour = tag == b'HCLF' and choice.colour is not None
            out += pack_subrecord(tag.decode(), struct.pack('<I', choice.colour) if colour else data)
        return out
    return edit
