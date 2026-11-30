"""FNV furniture poses played by FNV's own clips: what Fallout 4 has no furniture for (the crucifix), and standing
furniture whose hands rest elsewhere in FO4's clips (tending bar).

FO4 picks a furniture's animations by keyword: HumanRaceSubGraphData maps
it to a furniture behavior graph and a folder of the clips that graph plays
(EnterFromStand, PoseA_Idle1, ExitToStand, and the flavors and talking its
IDLE records name by wildcard; vanilla's prisoner, hostage and bar furniture
use FurnitureNoMirrorBehavior). A pose gets its own keyword, an additive race
(SADD on HumanRaceSubGraphData, as the gun race) mapping it to that graph and
a folder of FNV's clips, retargeted onto FO4's skeleton in FNV's marker frame
(the FO4 marker is FNV's), and the entry's list of files. A pose whose clips
are missing keeps its vanilla stand-in (furniture.SLOT_SEATS, IDLE_KEYWORDS).

See: docs/fork/fo4_pipeline.md#crucifix
See: docs/fork/fo4_pipeline.md#bar-lean
"""

import struct
from dataclasses import dataclass, replace
from pathlib import Path

from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.anim_text import entry_files_listed
from fo4_import.havok.gun_anim_text import ANIM_TEXT, entry_id
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS
from fo4_import.havok.human_clip import ENTER, EXIT, HELD, HumanClips
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import asset_root
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.furniture import CRUCIFIED
from fo4_import.spike.idle_props import IdleProps
from fo4_import.spike.idles import FO4_CLIPS, counted_loops
from fo4_import.spike.mutant_subgraphs import additive_race
from tes5_import.base.tes5_reader import subrecords, walk
from tes5_import.base.writer import pack_subrecord


@dataclass(frozen=True)
class PoseClip:
    """An FNV clip (under meshes) in a pose: the piece played (human_clip.pose_clip; None: all), the FNV idle whose
    props it shows (0: none), and how often its loop section plays."""
    kf: str
    piece: 'str | None' = None
    idle: int = 0
    loops: int = 0


#: FNV clips by the furniture graph's clip names, per FNV marker slot: (pose name, {clip: PoseClip}).
POSES = {CRUCIFIED: ('NVCrucified', {
    'EnterFromStand.hkx': PoseClip('characters\\_male\\idleanims\\specialidle_nvcrucifixenter.kf'),
    'PoseA_Idle1.hkx': PoseClip('characters\\_male\\idleanims\\dynamicidle_nvcrucifiedidle.kf'),
    'ExitToStand.hkx': PoseClip('characters\\_male\\idleanims\\specialidle_nvcrucifixexit.kf')})}
#: FNV special idle group -> (its held idle, cut into enter, hold and exit; the idle its actor talks and listens in).
SPECIALS = {'BarKeeping': ('barkeeper01LeanOnBar', 'BartenderTalk')}
#: The held idle's pieces by the furniture graph's clip names; the clips played by the talking idle; a flavor's name.
PIECES = {'EnterFromStand.hkx': ENTER, 'PoseA_Idle1.hkx': HELD, 'ExitToStand.hkx': EXIT}
TALKING = ('PoseA_Listen1.hkx', 'PoseA_Talk_L1.hkx', 'PoseA_Talk_M1.hkx', 'PoseA_Talk_S1.hkx')
FLAVOR = 'PoseA_IdleFlavor{}.hkx'
#: CTDA comparison bits (op_flags & 0xE0) of "not equal".
NOT_EQUAL, COMPARISON = 0x20, 0xE0
#: The furniture graph vanilla's prisoner, hostage and bar furniture name, and the dialogue graph its file data names.
GRAPH = 'Actors\\Character\\Behaviors\\FurnitureNoMirrorBehavior.hkx'
DIALOGUE_GRAPH = 'Actors\\Character\\Behaviors\\DialogueBehavior.hkx'
#: SRAF of vanilla's furniture entries: role 2, third person.
FURNITURE_ENTRY = struct.pack('<HH', 2, 0)
#: The poses' folder under a plugin's clip folder; derive_formid site (keys: EditorIDs); the race's EditorID.
FOLDER, SITE, RACE_EDID = 'Furniture', 'FNV furniture pose', 'FNV_FurniturePoseSubGraphDataAdditive'


class FurniturePoses:
    """The build's own furniture poses: `keyword`, `special` and `marker` hand one out, `write` converts its clips
    and writes its records."""

    def __init__(self, builder, export_dir: Path):
        """Poses of `export_dir`'s clips for `builder`."""
        self.builder, self.meshes, self.used = builder, asset_root(export_dir, 'meshes'), {}
        self.export_dir, self.plugin = export_dir, plugin_stem(export_dir)

    def keyword(self, slot: int) -> 'str | None':
        """FNV marker slot `slot`'s own pose keyword (_named); None without a pose."""
        return self._named(*POSES[slot]) if slot in POSES and slot in self.builder.enter_motions else None

    def special(self, group: 'str | None', furniture: int) -> 'str | None':
        """Special idle `group`'s pose keyword on FNV furniture FormID `furniture`."""
        records = self._group(group)
        return self._special(group, [r for r in records if allowed_on(r, furniture)]) if records else None

    def marker(self, group: str, listed: list) -> 'str | None':
        """`keyword` of an FNV idle marker listing idles `listed` (FormIDs), its flavors `group`'s idles playing the
        clips of those."""
        idles = self.builder.idles.records
        clips = {idles.get(fid, {}).get('Model.MODL', '').lower() for fid in listed}
        records = self._group(group)
        return self._special(group, [r for r in records if r['Model.MODL'].lower() in clips]) if records else None

    def _group(self, group: 'str | None') -> list:
        """FNV idle group `group`'s idles in FormID order; [] without a pose for it or its held and talking idles."""
        idles = self.builder.idles if group in SPECIALS else None
        if idles is None or not all(name.lower() in idles.names for name in (group, *SPECIALS[group])):
            return []
        return [idles.records[fid] for fid in sorted(idles.kids[idles.names[group.lower()]])]

    def _special(self, group: str, idles: list) -> 'str | None':
        """`keyword` of special idle `group`'s pose, its flavors those of its `idles` that are not its held idle."""
        held, talk = (self.builder.idles.records[self.builder.idles.names[n.lower()]] for n in SPECIALS[group])
        flavors = [r for r in idles if r['FormID'] != held['FormID']]
        clips = {name: replace(pose_clip_of(held), piece=piece, loops=0) for name, piece in PIECES.items()}
        clips |= {name: pose_clip_of(talk) for name in TALKING}
        clips |= {FLAVOR.format(i): pose_clip_of(r) for i, r in enumerate(flavors, 1)}
        return self._named('_'.join([group, *(r['EditorID'] for r in flavors)]), clips)

    def _named(self, name: str, clips: dict) -> 'str | None':
        """Pose `name` of `clips` handed out: its keyword's EditorID (added to the builder's keywords); None when a
        clip is missing."""
        if not all((self.meshes / c.kf).is_file() for c in clips.values()):
            return None
        edid = self._edid(f'FNV_AnimFurn{name}')
        if edid not in self.used:
            self.builder.keywords[edid] = self.builder.writer.derive_formid(SITE, edid)
            self.used[edid] = name, clips
        return edid

    def _edid(self, edid: str) -> str:
        """`edid`, suffixed with the plugin in a dependent build."""
        return f'{edid}_{self.plugin}' if self.builder.built else edid

    def write(self, data_dir: Path) -> None:
        """Convert each handed-out pose's clips into `data_dir`, and write its keyword, its entry's list of files and
        the race mapping them."""
        if not self.used:
            return
        builder, entries = self.builder, []
        for edid, (name, files) in sorted(self.used.items()):
            folder = self.folder(name)
            for clip, source in files.items():
                self.write_clip(source, data_dir / 'Meshes' / folder / clip)
            keyword = builder.keywords[edid]
            builder.writer.add_record('KYWD', R.pack_kywd(keyword, edid, 0))
            entries.append(pose_entry(folder, keyword))
            entry = entry_id(entries[-1]['paths'], GRAPH)
            write_new(data_dir / ANIM_TEXT / 'AnimationFileData' / f'{entry}.txt', entry_files_listed(
                entry, [DIALOGUE_GRAPH, *(folder + '\\' + clip for clip in files)]))
            builder.counts['furniture pose (own clips)'] += 1
        human = next(list(subrecords(r.body)) for r, _ in walk(builder.fo4, b'RACE') if r.form_id == HUMAN_SUBGRAPHS)
        race = self._edid(RACE_EDID)
        subs = additive_race(race, human, entries, HUMAN_SUBGRAPHS)
        builder.writer.add_record('RACE', pack_fo4_record('RACE', builder.writer.derive_formid(SITE, race), 0, b''.join(
            pack_subrecord(s.decode(), b) for s, b in subs)))

    def folder(self, name: str) -> str:
        """Pose `name`'s folder under Meshes."""
        return '\\'.join((FO4_CLIPS, self.plugin, FOLDER, name))

    def write_clip(self, source: PoseClip, out: Path) -> None:
        """Convert pose clip `source` to `out`, with its idle's props."""
        idles = self.builder.idles
        clips = idles.clips = idles.clips or HumanClips(self.meshes)
        props = ()
        if source.idle:
            idles.props = idles.props or IdleProps(self.builder, self.export_dir, clips)
            props = idles.props.get(source.idle)
        clips.write_pose(source.kf, out, self.builder.creatures.sounds.named, source.piece, props, source.loops)


def pose_clip_of(rec: dict) -> PoseClip:
    """FNV IDLE `rec`'s clip, with its props and counted loops."""
    return PoseClip(rec['Model.MODL'].lower(), None, int(rec['FormID'], 16), counted_loops(rec))


def allowed_on(rec: dict, furniture: int) -> bool:
    """Whether no IsCurrentFurnitureObj != 1 keeps FNV IDLE `rec` off `furniture`."""
    conds = [C.parse(rec[f'Condition[{i}].Raw']) for i in range(int(rec.get('ConditionCount', 0) or 0))]
    return not any(c['func'] == 'IsCurrentFurnitureObj' and c['p1'] == furniture
                   and c['op_flags'] & COMPARISON == NOT_EQUAL for c in conds)


def pose_entry(folder: str, keyword: int) -> dict:
    """The subgraph entry playing `folder`'s clips on GRAPH for `keyword`."""
    return {'actor': [], 'graph': GRAPH, 'paths': [folder], 'target': [keyword], 'flags': FURNITURE_ENTRY}
