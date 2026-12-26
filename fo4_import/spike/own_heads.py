"""FNV's own hair and beards, and a mod's own eyes and face skin, carried to FO4 NPCs as head parts and a face
texture set.

A plugin with masters that authors its own EYES or RACE record ships the look
FNV draws from it (eye texture, race head texture); the nearest vanilla FO4
part (spike.head_parts) loses it. Everyone keeps the hair and beard FNV gives
them.

- Hair and beards (any plugin): new head parts on FNV's meshes in the chosen
  vanilla parts' place, extras and all, and a hair colour form of the
  person's own (spike.own_hair).
- Eyes: copies of the chosen vanilla eyes and their texture set, its
  diffuse FNV's eye texture carried across by face.eyes.
- Face skin (own race): a copy of HumanRace's default face texture set
  whose diffuse is FNV's whole face (texture.face_texture T2: race skin and
  FaceGen colour) on FO4's face UVs and whose normal and specular maps are
  the sex's young face set's, named by FTST; the tint fit keeps only its
  brows and takes T2's skin tone, as the texture holds the rest.
- Worn parts (any plugin): an FNV head part not drawn as hair (fnv_npc.worn_parts, the eyepatch) as a new Misc
  head part of the NPC's sex, its mesh worn on FO4's head (Equipment.head_worn) in its own converted texture,
  its one segment on FaceGen Head (32) as vanilla's eyes, with a chargen .tri; the NPC lists it, so FaceGen
  draws it.
- No hair (any plugin): a hair head part with no mesh for a person FNV draws bald.

Every record is new and keyed by authored data, so no FormID moves.
See: docs/fork/fo4_facegen_plan.md#own-heads
"""

import hashlib
import struct
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.texture.image_transcode import encode_dds
from fo4_import.base.writer import pack_fo4_record
from fo4_import.face import hair, hair_morphs, sculpt, tint
from fo4_import.face.bake import face_shape, positions, triangles, uvs
from fo4_import.face.eyes import eye_texture
from fo4_import.face.texture import dds_like, face_texture
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import export_masters, export_records
from fo4_import.spike import fnv_npc
from fo4_import.spike import records as R
from fo4_import.spike.own_hair import OwnHair
from fo4_import.spike.void_actors import copy_record
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: derive_formid site of the records made here; folder (under Meshes, Materials, Textures) of their assets.
SITE, FOLDER = 'FNV own head', 'fnv\\own\\'
#: The FNV record types whose own copy in a plugin with masters means that plugin ships its own look.
OWN_TYPES = ('HAIR', 'EYES', 'RACE')
#: HDPT DATA flag of an extra part.
EXTRA_PART = 0x08
#: Fallout4.esm HumanRace, and its default face texture set per sex (female?).
HUMAN_RACE, FACE_SETS = 0x13746, {False: b'DFTM', True: b'DFTF'}
#: Per sex (female?), Fallout4.esm's young face set, whose normal and specular maps an own face set takes.
YOUNG_FACE_SETS, YOUNG_MAPS = {True: 0x0F7E65, False: 0x16F83D}, (b'TX01', b'TX07')
#: HDPT NAM0 of an expression and of a chargen .tri; per kind, the base heads its morphs come from, its name's end.
EXPRESSION_TRI, CHARGEN_TRI = 1, 2
TRI_HEADS = {EXPRESSION_TRI: (hair_morphs.EXPRESSION_HEADS, ''), CHARGEN_TRI: (hair_morphs.CHARGEN_HEADS, 'Chargen')}
#: FO4 HDPT type Misc; the FO4 slot of a worn part's segment: FaceGen Head, as vanilla's eyes and mouths.
MISC, HEAD_SLOT = 0, 32
#: Fallout4.esm's BoyHairNone (a hair with no mesh, for boys); the ledger key of our own for any bald NPC.
BOY_HAIR_NONE, NO_HAIR = 0x1F9AD7, 'HAIR none'


def brows_only(values: np.ndarray, female: bool) -> np.ndarray:
    """Tint fit `values` with every option but its basis' brows at 0."""
    _, options, _, brows = tint.load_basis(female)
    return np.array([v if o in brows else 0.0 for o, v in zip(options, values)])


def shown_scale(raw: np.ndarray, face: tuple, female: bool) -> np.ndarray:
    """Per channel, how much brighter the game draws face set diffuse `raw` at the default skin tone: the tint
    basis baseline's (the CK's export of a default face) median over `face`'s texels over `raw`'s."""
    mask = tint.face_mask(face)
    seen = np.median(tint.reduced(tint.load_basis(female)[2])[mask][:, :3], 0)
    drawn = np.median(tint.reduced(raw)[mask][:, :3], 0)
    return seen / np.maximum(drawn, 1.0)


def _texture_path(stem: str) -> bytes:
    """A texture set's path subrecord for `stem` (under Textures, no extension)."""
    return (stem + '.dds\0').encode()


def _archive_dds(assets, path: bytes) -> bytes:
    """DDS bytes of texture set path `path` from the game's archives."""
    name = path.rstrip(b'\0').decode().replace('/', '\\').lower()
    return assets.archives.read('textures\\' + name)


class OwnHeads:
    """The own head parts and face sets of one build's NPCs (module notes), each made once."""

    def __init__(self, builder, export_dir: Path):
        """Made for `builder`'s build of the plugin exported at `export_dir`."""
        self.builder, self.export_dir = builder, export_dir
        self.made, self.records, self.own = {}, None, None
        self.hair = OwnHair(self)

    def owns(self, sig: str, form_id: 'str | None') -> bool:
        """Whether FNV record `form_id` (export hex) of type `sig` is one a plugin having masters makes: the build's or
        a DLC's it is built on (an edited DLC person keeps the look the DLC gave it), so not the game's.
        See: docs/fork/fo4_plugin_layout.md#mod-edits
        """
        if self.own is None:
            masters = export_masters(str(self.export_dir))
            slots = {i for i, folder in enumerate((*masters, str(self.export_dir))) if export_masters(folder)}
            self.own = {s: {r['FormID'] for r in export_records(self.export_dir, s) if int(r['FormID'], 16) >> 24 in slots}
                        if slots else set() for s in OWN_TYPES}
        return form_id in self.own[sig]

    def of(self, npc: dict, female: bool, chosen, tinted, assets) -> tuple:
        """(head part swaps {vanilla part: own parts} and worn parts for head_parts_edit, FTST edit or None, the tint
        fit to use) of FNV NPC `npc`, given its chosen vanilla parts and tint fit; one FNV draws bald wears NO_HAIR."""
        npc = fnv_npc.as_drawn(self.export_dir, npc)
        worn = [self._worn_part(part, female, assets)
                for part in fnv_npc.worn_parts(self.export_dir, int(npc['FormID'], 16))]
        swaps, worn = {}, [p for p in worn if p is not None]
        worn += [self._no_hair()] if chosen.hair is None else []
        for part, make in ((chosen.hair, self.hair.hair), (chosen.facial_hair, self.hair.beard)):
            own = make(npc, female, assets) if part is not None else None
            swaps.update({part: [own]} if own else {})
        if chosen.eyes is not None and self.owns('EYES', npc.get('ENAM.Eyes')):
            swaps[chosen.eyes] = [self._eyes(npc, female, chosen.eyes, assets)] + assets.extras(chosen.eyes)
        own_race = tinted is not None and self.owns('RACE', npc.get('RNAM.Race'))
        face = self._face(npc, female, assets) if own_race else None
        if face is None:
            return swaps, worn, None, tinted
        return swaps, worn, R.with_face(face[0]), (brows_only(tinted[0], female), face[1], tinted[2])

    def coloured(self, npc: dict, chosen, assets):
        """`chosen` in FNV NPC `npc`'s own hair colour when it has hair or a beard."""
        worn = chosen.hair is not None or chosen.facial_hair is not None
        return replace(chosen, colour=self.hair.colour(npc, assets)) if worn and 'HCLR.R' in npc else chosen

    def _fo4(self, form_id: int):
        """Fallout4.esm's HDPT, TXST or RACE record `form_id` (indexed once)."""
        if self.records is None:
            self.records = {r.form_id: r for r, _ in walk(self.builder.fo4, b'HDPT', b'TXST', b'RACE')}
        return self.records[form_id]

    def add(self, sig: str, key: str, make, legacy: tuple = (), own: bool = False) -> int:
        """The FormID of record `key` (of the `legacy` keys it had before), made by `make(fid)` (its packed bytes) and
        counted the first time; `own`: one every plugin has its own of."""
        if key not in self.made:
            writer = self.builder.writer
            fid = (writer.own_formid if own else writer.derive_formid)(SITE, key, legacy)
            writer.add_record(sig, make(fid))
            self.builder.counts[f'{sig} (a person\'s own head)'] += 1
            self.made[key] = fid
        return self.made[key]

    def write_texture(self, stem: str, rgba: np.ndarray, like: bytes = None) -> None:
        """RGBA uint8 `rgba` as Textures\\`stem`.dds (full mips), in the format and size of vanilla DDS `like` when
        it takes that texture's place (the CK refuses a face texture whose format differs from its race's).
        See: docs/fork/fo4_facegen_plan.md#ck-face-texture-format
        """
        path = self.builder.data_dir / 'Textures' / f'{stem}.dds'
        data = dds_like(rgba, like) if like else encode_dds(Image.fromarray(rgba, 'RGBA'))
        write_new(path, data)

    def _no_hair(self) -> int:
        """The hair head part with no mesh, for either sex, that keeps FO4 from giving a bald NPC its race's hair.
        See: docs/fork/fo4_spikes.md#race-looks
        """
        data = {b'DATA': bytes([hair.MALE | hair.FEMALE])}
        return self.add('HDPT', NO_HAIR, lambda fid: copy_record(
            self._fo4(BOY_HAIR_NONE), fid, 'FNV_NoHair', data, drop=frozenset({b'FULL', b'RNAM'})))

    def head_part(self, key: str, edid: str, mesh: tuple, female: bool, assets, kind: int = MISC, extras: tuple = (),
                  extra: bool = False, moves: bool = False, legacy: tuple = (), own: bool = False) -> int:
        """HDPT `key` named `edid`: type `kind`, of `female`'s sex, on mesh `mesh` = (path under Meshes, NIF bytes)
        with its chargen .tri (one that `moves` with the face: its expressions' too); its `extras`, or itself an
        `extra` of another; `legacy` and `own`: add's."""
        flags = (hair.FEMALE if female else hair.MALE) | (EXTRA_PART if extra else 0)
        subs = (pack_subrecord('EDID', f'{edid}\0'.encode())
                + pack_subrecord('MODL', (mesh[0] + '\0').encode())
                + pack_subrecord('DATA', bytes([flags]))
                + pack_subrecord('PNAM', struct.pack('<I', kind))
                + b''.join(pack_subrecord('HNAM', struct.pack('<I', e)) for e in extras))
        for which in (EXPRESSION_TRI, CHARGEN_TRI) if moves else (CHARGEN_TRI,):
            subs += pack_subrecord('NAM0', struct.pack('<I', which))
            subs += pack_subrecord('NAM1', (self._hair_tri(mesh, female, assets, which) + '\0').encode())
        return self.add('HDPT', key, lambda fid: pack_fo4_record('HDPT', fid, 0, subs), legacy, own)

    def _worn_part(self, part: tuple, female: bool, assets) -> 'int | None':
        """The Misc head part wearing FNV head part `part` = (HDPT FormID, EditorID, model) on `female`'s head
        (module notes), made once per part and sex; None when its mesh is not drawn on the head.
        See: docs/fork/fo4_facegen_plan.md#worn-parts
        """
        form_id, edid, model = part
        sex = 'female' if female else 'male'
        key = f'PART {form_id:08X} {sex}'
        if key not in self.made:
            worn = self.builder.equipment.head_worn(model, sex, (HEAD_SLOT,))
            mesh = None if worn is None else (f'{FOLDER}{edid}_{sex}.nif', worn[1])
            if mesh:
                write_new(self.builder.data_dir / 'Meshes' / mesh[0], mesh[1])
            self.made[key] = mesh and self.head_part(key, f'FNV_{edid}_{sex}', mesh, female, assets)
        return self.made[key]

    def _hair_tri(self, mesh: tuple, female: bool, assets, which: int) -> str:
        """Write hair mesh `mesh` = (path under Meshes, NIF bytes)'s .tri of kind `which` (hair_morphs); its path."""
        path, nif = mesh
        heads, suffix = TRI_HEADS[which]
        out = f'{path[:-4]}{suffix}.tri'
        write_new(self.builder.data_dir / 'Meshes' / out,
                  hair_morphs.hair_tri(assets.archives.read('meshes\\' + heads[female]), nif))
        return out

    def _eyes(self, npc: dict, female: bool, vanilla: int, assets) -> int:
        """A copy of vanilla eyes head part `vanilla` on a copy of its texture set wearing FNV NPC `npc`'s own eye
        texture (face.eyes). Its key names the sex, no longer the eyes picked for it.
        See: docs/fork/fo4_spikes.md#eye-match
        """
        eyes = fnv_npc.record(self.export_dir, 'EYES', npc['ENAM.Eyes'])
        worn = f'EYES {eyes["FormID"]} {npc["RNAM.Race"]}'
        key, olds = f'{worn} {"F" if female else "M"}', [f'{worn} {f:08X}' for f in assets.candidates(hair.EYES, female)]
        if key not in self.made:
            stem = f'{FOLDER}{Path(eyes["ICON"]).stem.lower()}_{vanilla:08x}'
            tnam = struct.unpack('<I', assets.parts[vanilla][b'TNAM'][0])[0]
            fo4 = _archive_dds(assets, assets.texture_sets[tnam][b'TX00'][0])
            self.write_texture(stem, self._eye_rgba(npc, female, vanilla, fo4, eyes, assets), fo4)
            txst = self.add('TXST', f'{key} TXST', lambda fid: copy_record(
                self._fo4(tnam), fid, f'FNV_{eyes["EditorID"]}_Eyes', {b'TX00': _texture_path(stem)}),
                             tuple(f'{old} TXST' for old in olds))
            data = bytes([assets.parts[vanilla][b'DATA'][0][0] & ~hair.PLAYABLE])
            self.add('HDPT', key, lambda fid: copy_record(self._fo4(vanilla), fid, f'FNV_{eyes["EditorID"]}',
                                                           {b'TNAM': struct.pack('<I', txst), b'DATA': data},
                                                           drop=frozenset({b'MODT'})), tuple(olds))
        return self.made[key]

    def _eye_rgba(self, npc: dict, female: bool, vanilla: int, diffuse: bytes, eyes: dict, assets) -> np.ndarray:
        """face.eyes.eye_texture of FNV NPC `npc`'s eye texture (EYES `eyes`) onto vanilla eyes `vanilla`'s mesh
        and its texture set's `diffuse` (DDS bytes)."""
        export_dir = self.export_dir
        at = fnv_npc.frame(export_dir, npc['EditorID'], face_shape(sculpt.load_basis(female)[2])[0])
        points, tris, uv, _ = hair.fnv_shape(fnv_npc.eye_mesh(export_dir, at.race, at.part))
        raw, _ = assets.shapes(vanilla)[0]
        fo4 = hair.image(diffuse)
        fnv = hair.image(fnv_npc.asset(export_dir, 'textures', eyes['ICON']))
        return eye_texture(fo4, (positions(raw), uvs(raw), triangles(raw)), (at.to_fo4(points), tris, uv), fnv)

    def _face(self, npc: dict, female: bool, assets) -> 'tuple | None':
        """(face set, skin tone scale: _face_set) of FNV NPC `npc`, made once per race, sex and FaceGen colour
        (FGTS: all its face texture depends on); None when its race wears FNV's stock head skin (the sliders carry
        its FaceGen colour, as for the game's own races)."""
        colour = hashlib.sha1(npc.get('FGTS', '').encode()).hexdigest()[:12]
        name = f'{npc["RNAM.Race"]}_{"f" if female else "m"}_{colour}'.lower()
        if name not in self.made:
            fnv, pieces = fnv_npc.fnv_face(self.export_dir, npc['EditorID'])
            self.made[name] = None if pieces[2] is None else self._face_set(name, female, assets, fnv, pieces)
        return self.made[name]

    def _face_set(self, name: str, female: bool, assets, fnv, pieces: tuple) -> tuple:
        """(a copy of HumanRace's default face texture set of `female`'s sex wearing the whole face texture (T2)
        of fnv_face's `fnv` and `pieces`, both named by `name`; its skin tone scale)."""
        race = dict(subrecords(self._fo4(HUMAN_RACE).body))
        vanilla = self._fo4(struct.unpack('<I', race[FACE_SETS[female]])[0])
        diffuse = _archive_dds(assets, dict(subrecords(vanilla.body))[b'TX00'])
        fo4 = hair.image(diffuse)
        face = face_shape(sculpt.load_basis(female)[2])
        rgba, tone = face_texture(fo4, face, fnv, pieces, 'T2', shown_scale(fo4, face, female))
        stem = f'{FOLDER}face_{name}_d'
        self.write_texture(stem, rgba, diffuse)
        young = dict(subrecords(self._fo4(YOUNG_FACE_SETS[female]).body))
        maps = {tag: young[tag] for tag in YOUNG_MAPS if tag in young}
        fid = self.add('TXST', f'FACE {name}', lambda fid: copy_record(
            vanilla, fid, f'FNV_Face_{name}', {b'TX00': _texture_path(stem), **maps}))
        return fid, tone
