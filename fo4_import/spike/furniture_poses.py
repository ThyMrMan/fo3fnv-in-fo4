"""FNV furniture poses played by FNV's own clips: what Fallout 4 has no furniture for (the crucifix), furniture whose
hands rest elsewhere in FO4's clips (tending bar), and seats lower than FO4's (stools).

FO4 picks a furniture's animations by keyword: HumanRaceSubGraphData maps
it to a furniture behavior graph and a folder of the clips that graph plays
(EnterFromStand, PoseA_Idle1, ExitToStand, and the flavors and talking its
IDLE records name by wildcard; vanilla's prisoner, hostage and bar furniture
use FurnitureNoMirrorBehavior, its stools FurnitureBehavior). A pose gets its own keyword, an additive race
(SADD on HumanRaceSubGraphData, as the gun race) mapping it to that graph and
a folder of FNV's clips, retargeted onto FO4's skeleton in FNV's marker frame
(the FO4 marker is FNV's), and the entry's list of files. A pose whose clips
are missing keeps its vanilla stand-in (furniture.SLOT_SEATS, IDLE_KEYWORDS).

See: docs/fork/fo4_pipeline.md#crucifix
See: docs/fork/fo4_pipeline.md#bar-lean
See: docs/fork/fo4_pipeline.md#stools
"""

import struct
from dataclasses import dataclass, replace
from pathlib import Path

from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.anim_text import entry_files_listed
from fo4_import.havok.gun_anim_text import ANIM_TEXT, entry_id
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS, subgraph_entries
from fo4_import.havok.human_clip import ENTER, EXIT, HELD, HumanClips
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import asset_root
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike import sitting_idles as S
from fo4_import.spike.furniture import CRUCIFIED, SIT_STOOL, SLOT_SEATS, enter_motion
from fo4_import.spike.idle_props import IdleProps
from fo4_import.spike.idles import FO4_CLIPS, counted_loops
from fo4_import.spike.mutant_subgraphs import additive_race
from tes5_import.base.tes5_reader import subrecords, walk
from tes5_import.base.writer import pack_subrecord


@dataclass(frozen=True)
class PoseClip:
    """An FNV clip (under meshes) in a pose: the piece played (human_clip.pose_clip; None: all), the FNV idle whose
    props it shows (0: none), how often its loop section plays, and the clip the bones it leaves alone keep to."""
    kf: str
    piece: 'str | None' = None
    idle: int = 0
    loops: int = 0
    under: 'str | None' = None


@dataclass(frozen=True)
class Pose:
    """A pose handed out: its folder, {clip: PoseClip}, its graph, and the vanilla keyword whose first-person entries
    it takes (None: none)."""
    name: str
    clips: dict
    graph: str
    vanilla: 'str | None' = None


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
#: FNV marker slots whose pose is the one FNV's sitting idles give the furniture.
SEATS = (SIT_STOOL,)
#: A seat's clips by what its actor does (SittingIdles.playing's state and facts).
MOVES = {'EnterFromStand.hkx': (S.ENTERS, {}), 'PoseA_Idle1.hkx': (S.HOLDS, {}), 'ExitToStand.hkx': (S.LEAVES, {}),
         'QuickExitToStand.hkx': (S.LEAVES, {'GetIsAlerted': 1})}
#: The held and enter clips; the talking ones (FNV's idles in order, the last for the rest) and the meal's, with facts.
HOLD_CLIP, ENTER_CLIP = 'PoseA_Idle1.hkx', 'EnterFromStand.hkx'
SAID = ((TALKING[:0:-1], {'GetCurrentAIProcedure': S.DIALOGUE, 'IsTalking': 1}),
        (TALKING[:1], {'GetCurrentAIProcedure': S.DIALOGUE}))
MEAL, MEAL_FACTS = ({'EatStart.hkx': ENTER, 'EatIdle.hkx': HELD, 'EatVar1.hkx': HELD, 'EatVar2.hkx': HELD,
                     'EatEnd.hkx': EXIT}, {'GetCurrentAIProcedure': S.EATING})
#: The furniture graph vanilla's prisoner, hostage and bar furniture name, its stools', and its file data's dialogue one.
GRAPH = 'Actors\\Character\\Behaviors\\FurnitureNoMirrorBehavior.hkx'
SEAT_GRAPH = 'Actors\\Character\\Behaviors\\FurnitureBehavior.hkx'
DIALOGUE_GRAPH = 'Actors\\Character\\Behaviors\\DialogueBehavior.hkx'
#: SRAF of vanilla's furniture entries: role 2, third person.
FURNITURE_ENTRY = struct.pack('<HH', 2, 0)
FIRST_PERSON = struct.pack('<H', 1)
#: The poses' folder under a plugin's clip folder; derive_formid site (keys: EditorIDs); the race's EditorID.
FOLDER, SITE, RACE_EDID = 'Furniture', 'FNV furniture pose', 'FNV_FurniturePoseSubGraphDataAdditive'


class FurniturePoses:
    """The build's own furniture poses: `keyword`, `special` and `marker` hand one out, `write` converts its clips
    and writes its records."""

    def __init__(self, builder, export_dir: Path):
        """Poses of `export_dir`'s clips for `builder`."""
        self.builder, self.meshes, self.used = builder, asset_root(export_dir, 'meshes'), {}
        self.export_dir, self.plugin, self.sitting = export_dir, plugin_stem(export_dir), None

    def keyword(self, slot: int, furniture: int = 0) -> 'str | None':
        """FNV marker slot `slot`'s own pose keyword (_named) on FNV `furniture` (FormID); None without a pose."""
        if slot not in self.builder.enter_motions:
            return None
        if slot in POSES:
            return self._named(*POSES[slot])
        return self._seat(slot, furniture) if slot in SEATS else None

    def eats(self, edid: str) -> bool:
        """Whether pose `edid` (keyword) has meal clips."""
        return not set(MEAL).isdisjoint(self.used[edid].clips)

    def motion(self, edid: str) -> 'tuple | None':
        """The enter_motion() of seat pose `edid`'s own enter clip; None for another pose."""
        pose = self.used[edid]
        return enter_motion(str(self.meshes / pose.clips[ENTER_CLIP].kf)) if pose.graph == SEAT_GRAPH else None

    def _seat(self, slot: int, furniture: int) -> 'str | None':
        """The keyword of the pose FNV's sitting idles give `furniture` at marker `slot`; None when one of MOVES
        has no idle."""
        if self.builder.idles is None or not self.builder.idles.names:
            return None
        self.sitting = self.sitting or S.SittingIdles(self.builder.idles, self.export_dir)
        ask = lambda state, facts: self.sitting.playing(slot, furniture, state, **facts)
        moves = {clip: ask(*asked) for clip, asked in MOVES.items()}
        if not all(moves.values()):
            return None
        clips = {clip: replace(pose_clip_of(found[0][1]), loops=0) for clip, found in moves.items()}
        flavors = [r for _, r in ask(S.SITS, {})]
        over = lambda rec, **kw: replace(pose_clip_of(rec), under=clips[HOLD_CLIP].kf, **kw)
        sits = {FLAVOR.format(i): over(r) for i, r in enumerate(flavors, 1)}
        for names, facts in SAID:
            said = [r for _, r in ask(S.SITS, facts) if r not in flavors]
            sits |= {name: over(said[min(i, len(said) - 1)], loops=0) for i, name in enumerate(names) if said}
        meal = [r for _, r in ask(S.SITS, MEAL_FACTS) if r not in flavors]
        sits |= {name: over(meal[0], piece=piece, loops=0) for name, piece in MEAL.items() if meal}
        name = '_'.join([moves[HOLD_CLIP][0][0]['EditorID'], *(r['EditorID'] for r in flavors)])
        return self._named(name, clips | sits, SEAT_GRAPH, SLOT_SEATS[slot][0][0])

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

    def _named(self, name: str, clips: dict, graph: str = GRAPH, vanilla: 'str | None' = None) -> 'str | None':
        """Pose `name` of `clips` handed out (Pose): its keyword's EditorID (added to the builder's keywords); None
        when a clip is missing."""
        if not all((self.meshes / c.kf).is_file() for c in clips.values()):
            return None
        edid = self._edid(f'FNV_AnimFurn{name}')
        if edid not in self.used:
            self.builder.keywords[edid] = self.builder.writer.derive_formid(SITE, edid)
            self.used[edid] = Pose(name, clips, graph, vanilla)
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
        human = next(list(subrecords(r.body)) for r, _ in walk(builder.fo4, b'RACE') if r.form_id == HUMAN_SUBGRAPHS)
        for edid, pose in sorted(self.used.items()):
            folder = self.folder(pose.name)
            for clip, source in pose.clips.items():
                self.write_clip(source, data_dir / 'Meshes' / folder / clip)
            keyword = builder.keywords[edid]
            builder.writer.add_record('KYWD', R.pack_kywd(keyword, edid, 0))
            entries.append(pose_entry(folder, keyword, pose.graph))
            entry = entry_id(entries[-1]['paths'], pose.graph)
            write_new(data_dir / ANIM_TEXT / 'AnimationFileData' / f'{entry}.txt', entry_files_listed(
                entry, [DIALOGUE_GRAPH, *(folder + '\\' + clip for clip in pose.clips)]))
            entries += first_person(human, builder.keywords.get(pose.vanilla), keyword)
            builder.counts['furniture pose (own clips)'] += 1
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
        clips.write_pose(source, out, self.builder.creatures.sounds.named, props)


def pose_clip_of(rec: dict) -> PoseClip:
    """FNV IDLE `rec`'s clip, with its props and counted loops."""
    return PoseClip(rec['Model.MODL'].lower(), None, int(rec['FormID'], 16), counted_loops(rec))


def allowed_on(rec: dict, furniture: int) -> bool:
    """Whether no IsCurrentFurnitureObj != 1 keeps FNV IDLE `rec` off `furniture`."""
    conds = [C.parse(rec[f'Condition[{i}].Raw']) for i in range(int(rec.get('ConditionCount', 0) or 0))]
    return not any(c['func'] == 'IsCurrentFurnitureObj' and c['p1'] == furniture
                   and c['op_flags'] & COMPARISON == NOT_EQUAL for c in conds)


def pose_entry(folder: str, keyword: int, graph: str = GRAPH) -> dict:
    """The subgraph entry playing `folder`'s clips on `graph` for `keyword`."""
    return {'actor': [], 'graph': graph, 'paths': [folder], 'target': [keyword], 'flags': FURNITURE_ENTRY}


def first_person(human: list, vanilla: 'int | None', keyword: int) -> list:
    """`human`'s (subrecords) first-person entries of `vanilla`, for `keyword`."""
    return [{**e, 'target': [keyword]} for e in subgraph_entries(human)
            if e['target'] == [vanilla] and e.get('flags', b'')[2:] == FIRST_PERSON]
