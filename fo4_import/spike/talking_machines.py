"""FNV's talking machines (creature mode `speaker`): Mr. House's screen and pod, Yes Man's mainframe, Festus.

FNV draws them as creatures: skinned frames and rigid screens animated by
their own controllers (alpha, texture scroll, transform), on a skeleton with
no ragdoll, two to seven body parts, speaking through dialogue. An own rig
keeps only skinned shapes and needs a ragdoll, so each becomes an invisible
speaker with its look beside it:

- the speaker: its entry's NPC copied as a `stats` copy is (FNV's name,
  voice, scripts, factions, packages) on SpeakerRace, ProtectronRace (which
  allows player dialogue and has no FaceGen head) with an empty skin and the
  Immobile flag;
- its look: each FNV body part as an activator named as the machine, posed
  where FNV attaches it, placed where the speaker is and enable-parented to
  it (`look`), so a quest swapping one screen for another swaps both;
  activating it activates the speaker (LOOK_SCRIPT), as activating FNV's
  screen talked to it.

FNV's idles change the picture and move the body: each part has the
machine's clips as controller sequences, and the first part's script (the
lead) plays one on them all: what a script or line names, else what the
machine's idle tree picks (machine_idles).

See: docs/fork/fo4_creature_audit.md#talking-machines
"""

import struct
from collections import Counter
from typing import NamedTuple

import numpy as np

from fo4_import.base.source_fault import without_fault
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.nif.clip_motion import channels_of, hang, play
from fo4_import.nif.convert_static import ATTACH, NifFormat, convert
from fo4_import.nif.outfit import fnv_nif, prn_bone
from fo4_import.nif.terminal import placed_bounds
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.pipeline.mesh_cache import cached_convert
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.creature_sounds import PLAY, cues
from fo4_import.spike.machine_idles import line_plays, machine_clips, rests
from fo4_import.spike.perks import RAISE
from fo4_import.spike.say_topics import MACHINE_SCRIPT, blocker, conditions_of, with_conditions
from fo4_import.spike.statics import write_converted
from fo4_import.spike.void_actors import invisible_race
from record_convert.base.writer import pack_subrecord

#: The talkable race the speaker copies; FO4 RACE flag Immobile.
SPEAKER_RACE, IMMOBILE = 'ProtectronRace', 0x200
SITE = 'FNV talking machine'
#: The posed parts' file suffix, beside the unposed conversion.
SUFFIX = '_speaker'
#: The look's script and its property naming the speaker; the look's activate prompt.
LOOK_SCRIPT, SPEAKER_PROPERTY, PROMPT = 'F3NV_SpeakerLook', 'Speaker', 'Talk'
#: Fallout4.esm's keyword LinkCustom10: the speaker's link to its look's lead part (TES4Polyfill.MachineIdle).
LEAD_LINK = 0x30972
#: The actor value holding the bits of the tree rows that pass; no script of ours or the games' sets it on a machine.
PASSING = 'Variable02'


class Rig(NamedTuple):
    """A machine folder's skeleton root, its clips (machine_clips), and the body part (lower case) that plays their
    sounds."""
    skeleton: object
    clips: list
    voice: str


def bone_worlds(skeleton) -> dict:
    """{node name: (translation, rotation rows)} of every node of FNV skeleton NIF `skeleton` in its world."""
    root = fnv_nif(skeleton)
    out = {}
    for node in root.tree():
        if isinstance(node, NifFormat.NiNode):
            world = np.array(node.get_transform(root).as_list())
            out[node.name.decode('cp1252')] = (tuple(map(float, world[3, :3])),
                                               [list(map(float, row[:3])) for row in world[:3]])
    return out


def part_pose(part, worlds: dict) -> dict:
    """posed()'s ATTACH of `part` at its `Prn` bone's world; {} for none."""
    prn = prn_bone(fnv_nif(part))
    return {ATTACH: worlds[prn]} if prn in worlds else {}


def body_parts(rec: dict) -> list:
    """FNV creature `rec`'s body part names (its NIFZ), lower case."""
    return [rec[f'NIFZ[{i}]'].lower() for i in range(int(rec.get('NIFZCount', 0) or 0))]


def idle_rig(export_dir, folder: str) -> 'Rig | None':
    """The Rig of machine `folder`, voiced by the part most of its creatures wear, so each plays a sound once; None
    without clips."""
    clips = machine_clips(export_dir, folder)
    if not clips:
        return None
    worn = Counter(name for rec in export_records(export_dir, 'CREA') for name in body_parts(rec)
                   if rec.get('Model.MODL', '').replace('/', '\\').lower().rpartition('\\')[0] == folder)
    return Rig(fnv_nif(export_file(export_dir, 'meshes', folder, 'skeleton.nif')), clips,
               worn.most_common(1)[0][0] if worn else '')


def speaker_assets(export_dir, part: tuple, rig: 'Rig | None', data_dir, heard=lambda text: ()) -> tuple:
    """write_converted() of FNV body part `part` (model, pose) as `<name><SUFFIX>.nif`. With `rig` it is converted
    with its nodes, hung on the skeleton by its `Prn` bone, the rig's clips its controller sequences (their sounds
    by `heard`), bounded where its nodes put it; without one, posed and flattened.

    See: docs/fork/fo4_creature_audit.md#talking-machine-clips
    """
    model, pose = part
    path = export_file(export_dir, 'meshes', model.replace('/', '\\').lower())
    rel = model.lower()[:-4] + SUFFIX + '.nif'
    if rig is None:
        return write_converted(export_dir, cached_convert(path, export_dir, pose), rel, data_dir)
    fnv = fnv_nif(path)
    converted = convert(str(path), export_dir, every_bone=True, driven=channels_of(rig.clips))
    hang(converted.nif, rig.skeleton, prn_bone(fnv))
    play(converted.nif, fnv, rig.clips, export_dir, heard)
    return write_converted(export_dir, converted, rel, data_dir)[0], placed_bounds(converted.nif)


class TalkingMachines:
    """The speaker race and the talking machines' looks, written once through `builder`."""

    def __init__(self, builder, export_dir, data_dir, named=lambda edid: None):
        """For `builder`'s plugin, reading `export_dir`'s meshes, writing into `data_dir`; `named(edid)`: the event
        playing FNV sound `edid` (CreatureSounds.named)."""
        self.builder, self.export_dir, self.data_dir, self.named = builder, export_dir, data_dir, named
        self.speaker, self.parts, self.rigs, self.trees = None, {}, {}, {}

    def race(self) -> tuple:
        """(race, skin): SPEAKER_RACE invisible and immobile, written once."""
        if self.speaker is None:
            self.speaker = invisible_race(self.builder, SPEAKER_RACE, SITE, 'Speaker', IMMOBILE)
        return self.speaker

    def statics(self, rec: dict) -> list:
        """The activators showing FNV creature `rec`'s body parts (its NIFZ) posed on its skeleton, written once; with
        no skeleton (a model alone: creature_routes' STILL), its model unposed."""
        folder, model = self._folder(rec)
        skeleton, names, rig = export_file(self.export_dir, 'meshes', folder, 'skeleton.nif'), body_parts(rec), None
        if not skeleton.is_file():
            names, worlds = [model], {}
        else:
            rig = self._rig(folder)
            worlds = bone_worlds(skeleton) if rig is None else {}
        present = [name for name in names if export_file(self.export_dir, 'meshes', folder, name).is_file()]
        self.builder.counts['talking machine part left out (no file)'] += len(names) - len(present)
        made = [self._part(folder, name, (worlds, rig), rec.get('FULL', '')) for name in present]
        self.builder.counts['talking machine part left out (a source fault)'] += made.count(None)
        return [fid for fid in made if fid is not None]

    @staticmethod
    def _folder(rec: dict) -> tuple:
        """(skeleton folder, model file) of FNV creature `rec`, lower case."""
        folder, _, model = rec.get('Model.MODL', '').replace('/', '\\').lower().rpartition('\\')
        return folder, model

    def _rig(self, folder: str) -> 'Rig | None':
        """idle_rig() of machine `folder`, made once."""
        if folder not in self.rigs:
            self.rigs[folder] = idle_rig(self.export_dir, folder)
        return self.rigs[folder]

    def _heard(self, text: str) -> list:
        """The sound descriptors (EditorIDs) FNV text key `text` plays."""
        events = [self.named(name) for kind, name in cues(text) if kind == 'sound']
        return [event.removeprefix(PLAY) for event in events if event]

    def _part(self, folder: str, name: str, posing: tuple, full: str) -> 'int | None':
        """The activator of body part `name` in skeleton folder `folder`, named `full`, `posing` being (bone
        worlds, Rig): rigged when there is one, else posed by the worlds. A part with no triangles (a
        particle spray) is bounded by zeros; None for one with a source fault. Its mesh joins builder.meshes, whose
        collision a build finishes."""
        model = f'{folder}\\{name}'
        if (model, full) not in self.parts:
            worlds, rig = posing
            pose = part_pose(export_file(self.export_dir, 'meshes', model), worlds) if rig is None else None
            heard = (self._heard,) if rig and name == rig.voice else ()
            made = without_fault(speaker_assets, self.export_dir, (model, pose), rig, self.data_dir, *heard)
            if made is None:
                self.parts[(model, full)] = None
                return None
            written, bounds = self.builder.meshes[f'{model}#speaker'] = made
            fid = self.parts[(model, full)] = self.builder.writer.derive_formid(SITE, f'{model} {full}')
            edid = f'FNV_{name[:-4]}{full.replace(" ", "").replace(".", "")}Speaker'
            self.builder.writer.add_record('ACTI', R.pack_acti(fid, edid, full, written, bounds or (0,) * 6, b'', PROMPT))
            self.builder.counts['talking machine part'] += 1
        return self.parts[(model, full)]

    def look(self, achr: int, rec: dict, ref_key: str, placed: tuple) -> tuple:
        """(the ACHR's link to its lead part, the placed statics) of speaker `achr` (FNV creature `rec`, placed
        reference `ref_key`), each enable-parented to it: `placed` is its ACHR's (position, rotation, scale,
        persistent, disabled). With no clips there is no lead."""
        pos, rot, scale, persistent, disabled = placed
        parent, bases = pack_subrecord('XESP', struct.pack('<IB3x', achr, 0)), self.statics(rec)
        parts = [self.builder.new_id(ref_key, key=f'{ref_key} speaker part {i}') for i in range(len(bases))]
        lead = parts[0] if parts and self._rig(self._folder(rec)[0]) else 0
        objects = {SPEAKER_PROPERTY: achr, **({'Lead': lead} if lead else {})}
        tree = self._tree(self._folder(rec)[0], parts) if lead else ({}, {})
        self.builder.scripts.used.append(LOOK_SCRIPT)
        out = b''
        for fid, base in zip(parts, bases):
            more, values = tree if fid == lead else ({}, {})
            vmad = self.builder.scripts.vmad(0, ((LOOK_SCRIPT, {**objects, **more}, values),))
            out += R.pack_refr(fid, base, pos, rot, scale, persistent=persistent, placement=parent, disabled=disabled,
                               vmad=vmad)
        return pack_subrecord('XLKR', struct.pack('<II', LEAD_LINK, lead)) if lead else b'', out

    def _tree(self, folder: str, parts: list) -> tuple:
        """({object}, {value}) properties of the lead of machine `folder`'s look of references `parts`: the parts,
        and the rows of its idle tree with the ability telling which pass (written by write()).
        See: docs/fork/fo4_creature_audit.md#talking-machine-idles
        """
        rows, values = rests(self.export_dir, folder), {'Parts': ('objects', parts)}
        if not rows:
            return {}, values
        effects = self.builder.scripts.effects
        self.trees[folder] = rows
        return {'Rest': effects.ability_id(self._ability(folder)),
                'Passing': actor_value_form(PASSING, self.builder.scripts.helper_index)}, {
                    **values, 'RestClips': ('strings', [row.play.clip for row in rows]),
                    'RestSeconds': ('floats', [row.play.seconds for row in rows]),
                    'RestAfter': ('ints', [row.after for row in rows]),
                    'RestTalking': ('ints', [int(row.talking) for row in rows])}

    def line(self, rec: dict) -> list:
        """[the script playing FNV line `rec`'s machine idles on its speaker's look (line_plays)]; [] with none."""
        plays = line_plays(self.export_dir, rec)
        self.builder.counts['lines a talking machine plays an idle on'] += bool(plays)
        return [(MACHINE_SCRIPT, {}, {'Clips': ('strings', [play.clip for _, play in plays]),
                                      'Seconds': ('floats', [play.seconds for _, play in plays]),
                                      'Starts': ('floats', [start for start, _ in plays])})] if plays else []

    @staticmethod
    def _ability(folder: str) -> str:
        """The EditorID of machine `folder`'s rest ability."""
        return f'FNV_{folder.rpartition(chr(92))[2]}Rest'

    def write(self) -> None:
        """Write each placed machine's rest ability: PASSING raised by 1 << i while row i's conditions pass. One
        whose conditions cannot convert never passes, counted. The build's forms (builder.forms) must be made."""
        builder, forms = self.builder, self.builder.forms
        for folder, rows in sorted(self.trees.items()):
            effect = builder.perks.effects.copy(RAISE, PASSING, 'copy', f'{RAISE} {PASSING}', f'FNV_{RAISE}_{PASSING}')
            pairs = b''
            for i, row in enumerate(rows):
                rec = with_conditions({}, row.tests)
                tests = conditions_of(rec, forms, builder.script_vars)
                if tests is None:
                    why = blocker(rec, forms, builder.script_vars)
                    builder.counts[f'talking machine idle left out (condition: {why})'] += 1
                    continue
                pairs += effect_pair(effect, float(1 << i), 0, 0) + tests
            builder.scripts.effects.ability(self._ability(folder), pairs)
            builder.counts['talking machines with an idle tree'] += 1
