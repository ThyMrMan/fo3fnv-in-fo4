"""One FNV NPC's face made as a build and its faces stage make it, without either: the NPC on a plugin of its own in a
trial folder, its FaceGen head and textures, and the same head in the other shapes (LOOKS) the viewer compares.

See: docs/fork/fo4_face_viewer.md#trial
"""

import json
import struct
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from fo4_import.base.install import FALLOUT4_ESM, use_source
from fo4_import.base.source import source_plugin
from fo4_import.base.writer import FO4PluginWriter
from fo4_import.face import calibration, facegeom, hair, slider_fit, tint
from fo4_import.face.bake import bake
from fo4_import.face.own_facegen import FNV_PREFIX, GEOM_DIR, template_tones
from fo4_import.face.reshape import moved, relit
from fo4_import.face.sculpt import FACE_FIELDS
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import facegen_own, facegen_skin, replacements
from fo4_import.spike import records as R
from fo4_import.spike.equipment import Equipment
from fo4_import.spike.fnv_npc import npc_head
from fo4_import.spike.item_meshes import ItemMeshes
from fo4_import.spike.npcs import BODY_TIES, CHILD_RACE, USE_TRAITS, Npcs, bodies, composed, old_races
from fo4_import.spike.own_heads import OwnHeads
from fo4_import.spike.race_skins import RaceSkins
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: A trial's plugin and the file telling what it holds.
PLUGIN, KEPT = 'Face.esp', 'face.json'
#: derive_formid site of a trial's two NPCs, and what the unshaped one's name ends in.
SITE, PLAIN = 'FACE VIEW', '_Unshaped'
#: The NPC_ subrecords holding its face's shape: the presets, then the sculpt regions.
SHAPE_FIELDS = (b'MSDK', b'MSDV', b'FMRI', b'FMRS')
#: Our head's looks and their files: as built, that relit (reshape.relit), baked to FNV's shape, and that relit.
LOOKS = (('Today', 'today.nif'), ('Today, relit', 'today_relit.nif'), ('Reshaped', 'reshaped.nif'),
         ('Reshaped, relit', 'reshaped_relit.nif'))
#: HDPT types: hair and facial hair; a cut neck's gore.
HAIRS, CUTS = (hair.HAIR, hair.FACIAL_HAIR), (7,)
#: The head no slider moved, which the others are measured from.
UNSHAPED = 'unshaped.nif'


# ---------------------------------------------------------------------------
# What a trial holds
# ---------------------------------------------------------------------------

@dataclass
class Trial:
    """One NPC's converted face: FNV EditorID, name, sex, whether it wears a face set of its own, the rms its
    sliders' proportions missed FNV's by before the refit, its head's hair and beard parts, and
    those shown only on a cut neck."""
    edid: str
    name: str
    female: bool
    own: bool
    miss: float
    hairs: list
    cuts: list

    @classmethod
    def load(cls, out: Path, edid: str) -> 'Trial | None':
        """NPC `edid`'s trial under folder `out`, None without one."""
        path = out / edid / KEPT
        return cls(**json.loads(path.read_text(encoding='utf-8'))) if path.is_file() else None

    def nif(self, out: Path, file: str) -> bytes:
        """The head kept as `file` (LOOKS, UNSHAPED)."""
        return (out / self.edid / file).read_bytes()


# ---------------------------------------------------------------------------
# The build's own code, for faces only
# ---------------------------------------------------------------------------

class HeadMeshes(Equipment):
    """Equipment that only makes head_worn's meshes."""

    def __init__(self, builder):
        """For `builder`'s export, written to its data folder."""
        self.builder, self.meshes, self.statics = builder, ItemMeshes(builder.export_dir), {}


class Faces(Npcs):
    """Npcs that only makes faces, into one plugin."""

    def __init__(self, shop: 'Workshop', data_dir: Path):
        """For Workshop `shop`, its assets written to `data_dir`."""
        writer = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False, description='Face viewer trial')
        self.builder = SimpleNamespace(fo4=shop.fo4, counts=Counter(), writer=writer, data_dir=data_dir,
                                       export_dir=shop.export)
        self.builder.equipment = HeadMeshes(self.builder)
        self.export_dir, self.records, self.races, self.child_races = shop.export, shop.npcs, shop.races, shop.children
        self.bodies, self.old_races, self.assets = shop.bodies, shop.old, shop.assets
        self.race_skins = RaceSkins(self.builder, shop.export, shop.race_records, shop.bodies)
        self.lists, self.creatures = {}, SimpleNamespace(records={})
        self.own_heads, self.tone_layers = OwnHeads(self.builder, shop.export), shop.layers

    def write(self, npc: dict) -> tuple:
        """Write FNV NPC `npc` and the same without its sliders; (their local FormIDs, whether it is female)."""
        traits = self.source(int(npc['FormID'], 16), USE_TRAITS)
        if traits is None:
            raise ValueError('its face comes from a leveled list')
        kind, female, face = self._kind(traits)
        if not face:
            raise ValueError(f'the build fits no face to a {kind} body')
        (morphs, edit), skin = self._face(traits, female), self._skin(traits, kind)
        body, ids = self.bodies[kind], []
        for name, last in ((npc['EditorID'], None), (npc['EditorID'] + PLAIN, without_shape)):
            ids.append(self.builder.writer.derive_formid(SITE, name))
            self.builder.writer.add_record('NPC_', R.clone_npc(
                ids[-1], body.body, body.flags, FNV_PREFIX + name, npc.get('FULL', ''), FACE_FIELDS | BODY_TIES,
                morphs, composed(edit, skin, last)))
        self.builder.writer.write(str(self.builder.data_dir / PLUGIN))
        return [fid & 0xFFFFFF for fid in ids], female


def without_shape(subs: bytes) -> bytes:
    """NPC_ subrecords `subs` without SHAPE_FIELDS."""
    return b''.join(pack_subrecord(t.decode(), d) for t, d in subrecords(subs) if t not in SHAPE_FIELDS)


def of_kind(src: facegeom.Sources, form_id: int, kinds: tuple) -> list:
    """The head part records of types `kinds` on the trial's NPC `form_id`."""
    npc, race, female, _ = facegeom.npc_face(src, PLUGIN, form_id)
    return [p for p in facegeom.head_parts(src, npc, race, female) if facegeom.part_type(p) in kinds]


def parts_of(src: facegeom.Sources, form_id: int, kinds: tuple) -> list:
    """The EditorIDs of of_kind's parts and of their extras."""
    whole = of_kind(src, form_id, kinds)
    extras = [src.get(p, d) for p in whole for t, d in p.subs if t == b'HNAM']
    return sorted({facegeom.zstr(p.first(b'EDID')) for p in whole + [e for e in extras if e]})


# ---------------------------------------------------------------------------
# Converting
# ---------------------------------------------------------------------------

class Workshop:
    """What every trial of one export shares: its NPCs and races, Fallout4.esm's bodies and head parts."""

    def __init__(self, export: Path, out: Path):
        """Read `export` and Fallout4.esm (the face bases measured first where missing); trials go under `out`."""
        out.mkdir(parents=True, exist_ok=True)
        calibration.ensure()
        use_source(source_plugin(export))
        self.export, self.out, self.fo4, self.assets = export, out, FALLOUT4_ESM.read_bytes(), None
        self.npcs = {int(r['FormID'], 16): r for r in export_records(export, 'NPC_')}
        self.race_records = export_records(export, 'RACE')
        self.races = {int(r['FormID'], 16): r.get('EditorID', '') for r in self.race_records}
        self.children = {int(r['FormID'], 16) for r in self.race_records if int(r.get('DATA.Flags', 0)) & CHILD_RACE}
        self.bodies, self.old = bodies(self.fo4, replacements.load().rules.body), old_races(self.race_records)
        self.layers = tint.skin_tone_layers(self.fo4)
        self.templates = {f: np.array(struct.unpack('<4f', t[0])[:3])
                          for f, t in template_tones(self.fo4, self.layers).items()}

    def npc(self, edid: str) -> dict:
        """The NPC_ record named `edid`; ValueError without one."""
        found = next((r for r in self.npcs.values() if r.get('EditorID') == edid), None)
        if found is None:
            raise ValueError(f'the export has no NPC {edid}')
        return found

    def trial(self, edid: str) -> Trial:
        """Convert NPC `edid` afresh, every look of its head, and save its Trial."""
        npc, folder = self.npc(edid), self.out / edid
        folder.mkdir(parents=True, exist_ok=True)
        (folder / KEPT).unlink(missing_ok=True)
        faces = Faces(self, folder)
        (own, plain), female = faces.write(npc)
        self.assets = faces.assets
        face = next(f for f in facegen_skin.fitted_npcs(folder / PLUGIN, self.export) if f.form_id == own)
        miss = self.staged(folder, face)
        head = facegen_skin.nif_path(face).read_bytes()
        src = facegen_skin.shared()['src']
        rest = moved(head, facegeom.build(src, PLUGIN, plain))
        self.looks(folder, edid, (head, rest), of_kind(src, own, (facegeom.EYES_PART,))[0])
        made = Trial(edid, npc.get('FULL', ''), female, face.own, round(miss, 4), parts_of(src, own, HAIRS), parts_of(src, own, CUTS))
        (folder / KEPT).write_text(json.dumps(asdict(made), indent=1), encoding='utf-8')
        return made

    def staged(self, folder: Path, face: facegen_skin.Face) -> float:
        """Run the faces stage on `face` of `folder`'s plugin: head, refit, head again, textures, skin; the first
        head's miss."""
        plugin, state = folder / PLUGIN, facegen_skin.shared()
        state.update(export=self.export, data=folder, plugin=PLUGIN, reader=PLUGIN, templates=self.templates,
                     src=facegeom.Sources(plugin, [folder]))
        path = folder / GEOM_DIR / PLUGIN / f'{face.form_id:08X}.nif'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(facegeom.build(state['src'], PLUGIN, face.form_id))
        _, rows, weights, miss = facegen_skin.refit_face(face)
        facegen_skin.patch(plugin, {0x01000000 | face.form_id: facegen_skin.slider_edit(rows, weights)})
        state['src'] = facegeom.Sources(plugin, [folder])
        kinds = facegen_own.drawn_kinds(face.form_id, True, frozenset() if face.own else frozenset({face.form_id}))
        for rel, data in facegen_own.face_files(state['src'], PLUGIN, face.form_id, kinds).items():
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_bytes(data)
        facegen_skin.skin_face(face)
        return miss

    def looks(self, folder: Path, edid: str, heads: tuple, eyes: facegeom.Rec) -> None:
        """Write in `folder` every LOOKS file of NPC `edid`, `heads` its skinned head and that no slider moved, and
        `eyes` its eyes part."""
        head, rest = heads
        shape = bake(rest, npc_head(self.export, edid)[0], slider_fit.SHAPE, facegeom.zstr(eyes.first(b'EDID')))
        files = [file for _, file in LOOKS] + [UNSHAPED]
        for file, data in zip(files, (head, relit(head, rest), shape, relit(shape, rest), rest)):
            (folder / file).write_bytes(data)

    def people(self) -> dict:
        """{EditorID: what to call it} of the NPCs with a face of their own whose race the build may fit one to."""
        out = {}
        for npc in self.npcs.values():
            race = int(npc.get('RNAM.Race', '0'), 16)
            human = race not in self.children and 'ghoul' not in self.races.get(race, '').lower()
            if npc.get('EditorID') and human and not int(npc.get('ACBS.TemplateFlags', 0)) & USE_TRAITS:
                out[npc['EditorID']] = f'{npc.get("FULL", "")}  ({npc["EditorID"]})'
        return out
