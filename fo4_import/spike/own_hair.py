"""FNV's own hair and beards as FO4 head parts, in the person's own hair colour.

- Mesh: FNV's, worn on FO4's head as one shape hats hide the top of
  (nif.hair_mesh), one per hair or beard and FNV head it is worn on (an old
  race's hair is made for the old head), with a chargen .tri so it
  follows the face sliders; a beard has an expression .tri too, so it moves
  with the jaw, as vanilla's do.
- Material: one per FNV texture, vanilla hair's own (LOCKS, or PAINTED for a
  texture mostly partly transparent: shaved hair, stubble), its diffuse the
  texture in grey and its palette every hair colour of the plugin's people
  on that texture (face.hair_palette).
- Hairline: where locks lie on the skin and fade out, an extra part of the
  hair, its triangles alone, blended (BLENDED), as vanilla's hairlines, on a
  diffuse of its own (SOFT): blended hair's alpha is made for FO4's blending.
- Colour: a hair colour form per HCLR, naming its row of the palettes.
- A person's second beard part and on are extra parts of the first, as
  vanilla's hairlines are of its beards.

Every plugin has its own of these (own_formid), as a palette's rows are its
people's. See: docs/fork/fo4_facegen_plan.md#own-hair
"""

import re
import struct
from pathlib import Path

import numpy as np

from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.face import hair, hair_palette, sculpt
from fo4_import.face.bake import face_shape
from fo4_import.nif import bgsm, fnv_file, hair_mesh
from fo4_import.nif.convert_static import GLOSSINESS, smoothness, spec_image, texture_source, translucent
from fo4_import.nif.headgear import FNV_HEADS
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import fnv_npc
from record_convert.base.writer import pack_subrecord

#: Vanilla's materials of hair locks and of hair painted on the skin, whose settings ours take.
LOCKS = 'materials/actors/character/humanhair/hairshort_lgrad_1bit.bgsm'
PAINTED = 'materials/actors/character/humanhair/hairshaved_lgrad_8bit.bgsm'
#: What ours leave out or add: no flow map (FNV has none), and depth written, as FNV draws hair.
OURS = {'glowmap': False, 'hair': False, 'zbuffer_write': True}
#: What a hairline's material has instead of its locks', as vanilla's: blended over the skin, not cut.
BLENDED = {'alpha_blend': True, 'alpha_test': False, 'decal': True, 'cast_shadows': False}
#: What a diffuse's name ends in, and a hairline's.
DIFFUSE, SOFT = '_d', '_h'
#: The slot of vanilla beards' triangles; the CLFM FNAM bit saying its CNAM is a palette row.
BEARD_SLOT, REMAPPING_INDEX = 48, 2
#: FNV's folder of heads, left out of the names of parts made for one; what of a path no name has.
HEADS, NOT_NAMES = 'characters\\head\\', r'[^a-z0-9]+'
#: The HCLR at which FNV draws a hair texture as it is.
PLAIN = (127.5, 127.5, 127.5)


def hclr(npc: dict) -> tuple:
    """FNV NPC `npc`'s hair colour."""
    return tuple(int(npc[f'HCLR.{c}']) for c in 'RGB')


class OwnHair:
    """The hair and beard head parts and hair colours of one build (module notes), each made once."""

    def __init__(self, heads):
        """Made through own_heads.OwnHeads `heads`."""
        self.heads, self.builder, self.export_dir = heads, heads.builder, heads.export_dir
        self.held, self.materials = None, {}

    def rows(self, assets) -> hair_palette.Rows:
        """The palette rows of the hair colours of every person the plugin or its masters have."""
        if self.held is None:
            people = [n for n in export_records(self.export_dir, 'NPC_') if 'HCLR.R' in n]
            self.held = hair_palette.rows(assets, [hclr(n) for n in people])
        return self.held

    def colour(self, npc: dict, assets) -> int:
        """The hair colour form of FNV NPC `npc`'s HCLR."""
        value = hclr(npc)
        name = ''.join(f'{v:02X}' for v in value)
        subs = (pack_subrecord('EDID', f'FNV_HairColor_{name}\0'.encode())
                + pack_subrecord('CNAM', struct.pack('<f', self.rows(assets).index(value)))
                + pack_subrecord('FNAM', struct.pack('<I', REMAPPING_INDEX)))
        return self.heads.add('CLFM', f'HCLR {name}', lambda fid: pack_fo4_record('CLFM', fid, 0, subs), own=True)

    def _head(self, npc: dict, female: bool) -> tuple:
        """(the sex, and FNV head when not that sex's FNV_HEADS, naming parts made for FNV NPC `npc`; their HeadFit)."""
        _, race, part = fnv_npc.npc_race(self.export_dir, npc['EditorID'])
        sex, model = 'female' if female else 'male', fnv_npc.first(race[f'{part}.Model']).lower()
        own = model != FNV_HEADS[sex]
        fit = self.builder.equipment.meshes.fit(sex, model if own else None)
        return f'{sex}_{re.sub(NOT_NAMES, "_", model.removeprefix(HEADS).removesuffix(".nif"))}' if own else sex, fit

    def hair(self, npc: dict, female: bool, assets) -> 'int | None':
        """The head part of FNV NPC `npc`'s hair (HNAM): the one with no mesh when FNV's draws nothing; None without
        its mesh or texture.
        See: docs/fork/fo4_facegen_plan.md#own-hair-ids
        """
        rec, head = fnv_npc.record(self.export_dir, 'HAIR', npc['HNAM.Hair']), self._head(npc, female)
        key, olds = f'HAIR {rec["FormID"]} {head[0]}', ()
        mesh = fnv_npc.asset(self.export_dir, 'meshes', rec.get('Model.MODL', ''))
        if key not in self.heads.made and mesh.is_file() and not hair_mesh.fnv_hair(mesh):
            return self.heads.no_hair()
        if self.heads.owns('HAIR', rec['FormID']):
            was = f'HAIR {rec["FormID"]} {"female" if female else "male"} '
            olds = tuple(was + "".join(f"{v:02x}" for v in c) for c in sorted(self.rows(assets).row))
        return self._part(key, (rec['EditorID'], rec.get('Model.MODL', ''), rec.get('ICON', '')), head, assets,
                          kind=hair.HAIR, legacy=olds)

    def beard(self, npc: dict, female: bool, assets) -> 'int | None':
        """The facial hair head part of FNV NPC `npc`'s beard and mustache parts, those past the first its extras;
        None without one."""
        at = fnv_npc.frame(self.export_dir, npc['EditorID'], face_shape(sculpt.load_basis(female)[2])[0])
        parts, head = fnv_npc.facial_parts(self.export_dir, at), self._head(npc, female)
        named = [(f'{form_id:08X}', (edid, model, hair.fnv_shape(fnv_npc.asset(self.export_dir, 'meshes', model))[3]))
                 for form_id, edid, model in parts]
        extras = [self._part(f'BEARD {fid} {head[0]} extra', part, head, assets, extra=True) for fid, part in named[1:]]
        if not named:
            return None
        return self._part(f'BEARD {"+".join(fid for fid, _ in named)} {head[0]}', named[0][1], head, assets,
                          name='_'.join(part[0] for _, part in named), kind=hair.FACIAL_HAIR,
                          extras=tuple(e for e in extras if e))

    def _part(self, key: str, part: tuple, head: tuple, assets, name: str = '', **look) -> 'int | None':
        """Head part `key`, called `name` or the EditorID of FNV `part` = (EditorID, mesh, texture) on _head
        `head`, made once; `look`: OwnHeads.head_part's."""
        edid, model, texture = part
        mesh = fnv_npc.asset(self.export_dir, 'meshes', model)
        if key not in self.heads.made:
            if not (model and mesh.is_file() and self._texture(texture).is_file()):
                self.builder.counts['hair or beard left as FO4\'s nearest (no mesh or texture)'] += 1
                return None
            on, beard = head[0], look.get('kind') != hair.HAIR
            out = f'{self.folder()}{edid}_{on}.nif'
            material, edge = self._material(mesh, texture, assets), None
            if not beard and not material[1]['decal']:
                edge = hair_mesh.Edge(self._texture(texture), False)
                look['extras'] = self._hairline(key, part, head, assets)
            nif = hair_mesh.head_part(mesh, head[1], material, BEARD_SLOT if beard else None, edge)
            write_new(self.builder.data_dir / 'Meshes' / out, nif)
            called = f'FNV_{name or edid}_{on}{"_Extra" if look.get("extra") else ""}'
            self.heads.head_part(key, called, (out, nif), on.startswith('female'), assets, moves=beard, own=True, **look)
        return self.heads.made[key]

    def _hairline(self, key: str, part: tuple, head: tuple, assets) -> tuple:
        """The extra head part, alone in a tuple, of the soft edge of the hair _part makes of the same; () without one.
        See: docs/fork/fo4_facegen_plan.md#own-hair-edge
        """
        edid, model, texture = part
        mesh = fnv_npc.asset(self.export_dir, 'meshes', model)
        path, mat = self._material(mesh, texture, assets)
        maps = {**mat['textures'], 'diffuse': mat['textures']['diffuse'].replace(f'{DIFFUSE}.dds', f'{SOFT}.dds')}
        soft = f'{path[:-len(".bgsm")]}_hairline.bgsm', {**mat, **BLENDED, 'textures': maps}
        nif = hair_mesh.head_part(mesh, head[1], soft, edge=hair_mesh.Edge(self._texture(texture), True))
        if nif is None:
            return ()
        out = f'{self.folder()}{edid}_{head[0]}_hairline.nif'
        write_new(self.builder.data_dir / soft[0], bgsm.write(soft[1]))
        write_new(self.builder.data_dir / 'Meshes' / out, nif)
        return (self.heads.head_part(f'{key} hairline', f'FNV_{edid}_{head[0]}_Hairline', (out, nif),
                                     head[0].startswith('female'), assets, extra=True, own=True),)

    def folder(self) -> str:
        """The plugin's own folder under Meshes, Materials and Textures."""
        return f'fnv\\own\\{plugin_stem(self.export_dir)}\\'.lower()

    def _texture(self, name: str) -> Path:
        """The file of FNV texture `name`."""
        return fnv_npc.asset(self.export_dir, '', texture_source(name))

    def _material(self, mesh: Path, texture: str, assets) -> tuple:
        """(path, BGSM dict) of the material of FNV hair texture `texture` as `mesh` wears it, its maps written once."""
        both = hair_mesh.two_sided(mesh)
        if (texture.lower(), both) not in self.materials:
            source = self._texture(texture)
            stem = self.folder() + texture_source(texture)[len('textures\\'):-len('.dds')]
            mat = bgsm.read(assets.archives.read(PAINTED if translucent(source) else LOCKS))
            maps = self._maps(source, mesh, stem, assets)
            mat['textures'].update(glow='', **{k: f'{v}.dds'.replace('\\', '/') for k, v in maps.items()})
            mat.update(OURS, two_sided=both)
            path = f'materials\\{stem}{"_2s" if both else ""}.bgsm'
            write_new(self.builder.data_dir / path, bgsm.write(mat))
            self.materials[texture.lower(), both] = path, mat
        return self.materials[texture.lower(), both]

    def _maps(self, source: Path, mesh: Path, stem: str, assets) -> dict:
        """{BGSM texture: path} of FNV hair texture `source`'s maps, written as `stem` and a suffix: its grey (its
        hairline's beside it), its palette, and its normal map (else `mesh`'s own) with the shine that holds, at
        `mesh`'s glossiness."""
        grey, full = hair_palette.grey_texture(fnv_npc.drawn_hair(source, PLAIN))
        soft = hair_palette.blended(grey)
        self.heads.write_texture(stem + DIFFUSE, soft if translucent(source) else grey)
        if not translucent(source):
            self.heads.write_texture(stem + SOFT, soft)
        write_new(self.builder.data_dir / 'Textures' / f'{stem}_p.dds', self.rows(assets).palette(full))
        maps, blocks = {'diffuse': stem + DIFFUSE, 'greyscale': f'{stem}_p'}, fnv_file.read(mesh).blocks
        named = next((b.textures[1].decode() for b in blocks if type(b).__name__ == 'BSShaderTextureSet'), '')
        normal = source.with_name(source.stem + '_n.dds')
        normal = normal if normal.is_file() or not named else self._texture(named)
        if normal.is_file():
            data, gloss = normal.read_bytes(), next((b.glossiness for b in blocks if hasattr(b, 'glossiness')), GLOSSINESS)
            write_new(self.builder.data_dir / 'Textures' / f'{stem}_n.dds', data)
            shine = spec_image(data, smoothness(gloss))
            self.heads.write_texture(f'{stem}_s', np.dstack([shine, np.full(shine.shape[:2], 255, np.uint8)]))
            maps.update(normal=f'{stem}_n', smooth_spec=f'{stem}_s')
        return maps
