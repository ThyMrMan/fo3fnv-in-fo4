"""FNV furniture poses played by FNV's own clips: what Fallout 4 has no furniture for (the crucifix, most special
idles), furniture whose hands rest elsewhere in FO4's clips (tending bar, captives), and seats lower than FO4's
(stools).

FO4 picks a furniture's animations by keyword: HumanRaceSubGraphData maps
it to a furniture behavior graph and a folder of the clips that graph plays
(EnterFromStand, PoseA_Idle1, ExitToStand, and the flavors and talking its
IDLE records name by wildcard; vanilla's prisoner, hostage and bar furniture
use FurnitureNoMirrorBehavior, its stools FurnitureBehavior). A pose gets its own keyword, an additive race
(SADD on HumanRaceSubGraphData, as the gun race) mapping it to that graph and
a folder of FNV's clips, retargeted onto FO4's skeleton in FNV's marker frame
(the FO4 marker is FNV's), and the entry's list of files. A pose FNV gives
one actor (GetIsID) has its keyword on that actor, its entry asking for both
keywords, as vanilla's cryopod scene. A pose whose clips
are missing keeps its vanilla stand-in (furniture.SLOT_SEATS, IDLE_KEYWORDS).

See: docs/fork/fo4_pipeline.md#crucifix
See: docs/fork/fo4_pipeline.md#bar-lean
See: docs/fork/fo4_pipeline.md#stools
See: docs/fork/fo4_pipeline.md#special-idles
See: docs/fork/fo4_pipeline.md#captives
See: docs/fork/fo4_pipeline.md#wall-lean
See: docs/fork/fo4_pipeline.md#floor-sit
See: docs/fork/fo4_pipeline.md#actor-poses
"""

import hashlib
import struct
from dataclasses import dataclass, replace
from pathlib import Path

from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.anim_text import entry_files_listed
from fo4_import.havok.gun_anim_text import ANIM_TEXT, entry_id
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS, subgraph_entries
from fo4_import.havok.human_clip import ENTER, EXIT, HELD, HumanClips, loops_within
from fo4_import.havok.kf_cache import decoded
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import asset_root, export_file, export_records
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike import sitting_idles as S
from fo4_import.spike.creature_furniture import CreatureFurniture
from fo4_import.spike.furniture import (CRUCIFIED, EATING, FLOOR_SIT, IDLE_KEYWORDS, RESTRAINED_SIT, SIT_STOOL,
                                        SLOT_SEATS, SPECIAL, WALL_LEAN, enter_motion, furniture_idles, markers,
                                        special_idle)
from fo4_import.spike.idle_props import IdleProps
from fo4_import.spike.idles import FO4_CLIPS, counted_loops
from fo4_import.spike.mutant_subgraphs import additive_race
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord


@dataclass(frozen=True)
class PoseClip:
    """An FNV clip (under meshes) in a pose: the piece played (human_clip.pose_clip; None: all), the FNV idle whose
    props it shows (0: none), how often its loop section plays, the clip the bones it leaves alone keep to, whether it
    moves its actor, the FNV idle whose props its pose holds (0: none), and whether its toes keep FNV's places."""
    kf: str
    piece: 'str | None' = None
    idle: int = 0
    loops: int = 0
    under: 'str | None' = None
    moves: bool = False
    beside: int = 0
    kneels: bool = False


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
#: A seat's clips by what its actor does (SittingIdles.playing's state and facts).
MOVES = {'EnterFromStand.hkx': (S.ENTERS, {}), 'PoseA_Idle1.hkx': (S.HOLDS, {}), 'ExitToStand.hkx': (S.LEAVES, {}),
         'QuickExitToStand.hkx': (S.LEAVES, {'GetIsAlerted': 1, 'GetAttacked': 1})}
#: The held and enter clips; the talking ones (FNV's idles in order, the last for the rest) and the meal's, with facts.
HOLD_CLIP, ENTER_CLIP = 'PoseA_Idle1.hkx', 'EnterFromStand.hkx'
SAID = ((TALKING[:0:-1], {'GetCurrentAIProcedure': S.DIALOGUE, 'IsTalking': 1}),
        (TALKING[:1], {'GetCurrentAIProcedure': S.DIALOGUE}))
MEAL, MEAL_FACTS = ({'EatStart.hkx': ENTER, 'EatIdle.hkx': HELD, 'EatVar1.hkx': HELD, 'EatVar2.hkx': HELD,
                     'EatEnd.hkx': EXIT}, {'GetCurrentAIProcedure': S.EATING})
#: The furniture graph vanilla's prisoner, hostage and bar furniture name, its stools', and its file data's dialogue one.
GRAPH = 'Actors\\Character\\Behaviors\\FurnitureNoMirrorBehavior.hkx'
SEAT_GRAPH = 'Actors\\Character\\Behaviors\\FurnitureBehavior.hkx'
#: The graph of each FNV marker slot whose pose is the one FNV's sitting idles give the furniture.
SEATS = {SIT_STOOL: SEAT_GRAPH, FLOOR_SIT: GRAPH, RESTRAINED_SIT: GRAPH, WALL_LEAN: GRAPH}
DIALOGUE_GRAPH = 'Actors\\Character\\Behaviors\\DialogueBehavior.hkx'
#: SRAF of vanilla's furniture entries: role 2, third person.
FURNITURE_ENTRY = struct.pack('<HH', 2, 0)
FIRST_PERSON = struct.pack('<H', 1)
#: A pose name longer than the first is cut to the second and a hash of the whole.
NAME_LENGTH, NAME_KEPT = 100, 60
#: The poses' folder under a plugin's clip folder; derive_formid site (keys: EditorIDs); the race's EditorID.
FOLDER, SITE, RACE_EDID = 'Furniture', 'FNV furniture pose', 'FNV_FurniturePoseSubGraphDataAdditive'


class FurniturePoses:
    """The build's own furniture poses: `keyword`, `special` and `marker` hand one out, `write` converts its clips
    and writes its records."""

    def __init__(self, builder, export_dir: Path):
        """Poses of `export_dir`'s clips for `builder`."""
        self.builder, self.meshes, self.used = builder, asset_root(export_dir, 'meshes'), {}
        self.export_dir, self.plugin, self.sitting = export_dir, plugin_stem(export_dir), None
        self.actors, self.targets, self.members, self.scanned = {}, {}, {}, False
        self.creatures = CreatureFurniture(builder, export_dir)

    def keyword(self, slot: int, furniture: int = 0) -> 'str | None':
        """FNV marker slot `slot`'s own pose keyword (_named) on FNV `furniture` (FormID); None without a pose."""
        if slot not in self.builder.enter_motions:
            return None
        if slot in POSES:
            return self._named(*POSES[slot])
        own = self._seat(slot, furniture, SEATS[slot]) if slot in SEATS else None
        tree = self._tree() if own else None
        for faction in sorted(tree.factions()) if tree else ():
            self._member_pose(slot, furniture, own, faction)
        return own

    def _member_pose(self, slot: int, furniture: int, own: str, faction: int) -> None:
        """Hand out the pose `faction`'s members take on `furniture` at `slot` (keyword `own`), unless it is `own`.
        See: docs/fork/fo4_pipeline.md#smokers
        """
        pose = self._seat(slot, furniture, SEATS[slot], {S.MEMBER: frozenset({faction})})
        if pose and pose != own:
            self.members.setdefault(faction, set()).add(pose)
            self.targets.setdefault(pose, set()).add(own)

    def eats(self, edid: str) -> bool:
        """Whether pose `edid` (keyword) has meal clips."""
        return not set(MEAL).isdisjoint(self.used[edid].clips)

    def creature(self, edid: str) -> bool:
        """Whether keyword `edid` is creature furniture's."""
        return edid in self.creatures.used

    def motion(self, edid: str) -> 'tuple | None':
        """The enter_motion() of pose `edid`'s enter clip; None when it moves no one."""
        if self.creature(edid):
            return None
        enter = self.used[edid].clips.get(ENTER_CLIP)
        return enter_motion(str(self.meshes / enter.kf)) if enter and enter.moves else None

    def _tree(self) -> 'S.SittingIdles | None':
        """The build's sitting idles; None without any."""
        if self.builder.idles is None or not self.builder.idles.names:
            return None
        self.sitting = self.sitting or S.SittingIdles(self.builder.idles, self.export_dir)
        return self.sitting

    def _playing(self, slot: int, furniture: int, state: int, facts: dict) -> list:
        """SittingIdles.playing of the build's idles; [] without any."""
        tree = self._tree()
        return tree.playing(slot, furniture, state, **facts) if tree else []

    def actor_words(self, actor: int, factions: frozenset = frozenset()) -> list:
        """The keyword FormIDs of the poses FNV gives actor `actor` (FormID) alone on the export's special idle
        furniture, and the members of its `factions` (FNV FormIDs) on its seats."""
        tree = self._tree()
        if tree is None or actor not in tree.actors() and factions.isdisjoint(tree.factions()):
            return []
        if not self.scanned:
            self.scanned = True
            groups = furniture_idles(export_records(self.export_dir, 'IDLE'))
            for rec in export_records(self.export_dir, 'FURN'):
                self._scan(rec, groups.get(rec['FormID'].upper(), ()))
        poses = self.actors.get(actor, set()).union(*(self.members.get(f, ()) for f in factions))
        return [self.builder.keywords[edid] for edid in sorted(poses)]

    def _scan(self, rec: dict, groups: tuple) -> None:
        """Hand out FNV furniture `rec`'s pose: a special idle's, of idle `groups`, or a SEATS slot's."""
        path = export_file(self.export_dir, 'meshes', rec.get('Model.MODL', '').lower())
        slots = {m[4] for m in markers(str(path))} if path and path.is_file() else set()
        slot = slots.pop() if len(slots) == 1 else None
        if slot == SPECIAL and groups:
            self.special(special_idle(groups), int(rec['FormID'], 16))
        elif slot in SEATS:
            self.keyword(slot, int(rec['FormID'], 16))

    def _acted(self, furniture: int) -> 'str | None':
        """The keyword of special idle `furniture`'s pose: what FNV plays there, and for the actors FNV gives
        another, theirs (`actors`, `targets`); None for nothing."""
        tree, own = self._tree(), self._actor_pose(furniture, S.ANYONE)
        paths = self._playing(SPECIAL, furniture, S.SITS, {})
        for actor in sorted(tree.actors()) if tree else ():
            theirs = self._playing(SPECIAL, furniture, S.SITS, {S.ACTOR: actor})
            pose = self._actor_pose(furniture, actor) if theirs != paths else None
            if pose:
                own = own or self._named(f'{theirs[0][-2:][0]["EditorID"]}_{furniture & 0xFFFFFF:06X}', {})
                self.actors.setdefault(actor, set()).add(pose)
                self.targets.setdefault(pose, set()).add(own)
        return own

    def variants(self, edid: str) -> list:
        """Single actors' pose keywords on the furniture of keyword `edid`."""
        return sorted(pose for pose, targets in self.targets.items() if edid in targets)

    def _actor_pose(self, furniture: int, actor: int) -> 'str | None':
        """The keyword of the pose FNV plays with `actor` on special idle `furniture`; None for nothing."""
        who = {S.ACTOR: actor}
        paths = self._playing(SPECIAL, furniture, S.SITS, who)
        if not paths:
            return None
        if [p[-1] for p in self._playing(SPECIAL, furniture, S.HOLDS, who)] != [p[-1] for p in paths]:
            return self._seat(SPECIAL, furniture, GRAPH, who)
        held, *flavors = [path[-1] for path in paths]
        group = _group_of(paths)
        return self._held('_'.join(dict.fromkeys(r['EditorID'] for r in (group, held, *flavors))), held, flavors)

    def _held(self, name: str, held: dict, flavors: list, talk: 'dict | None' = None) -> 'str | None':
        """`keyword` of pose `name` holding idle `held`, `flavors` played now and then, `talk` in conversation. A held
        idle without a loop section takes its props out and puts them away itself, each time around."""
        hold, beside = replace(pose_clip_of(held), loops=0), 0
        clips = {name: replace(hold, piece=piece) for name, piece in PIECES.items()}
        if not (self.meshes / hold.kf).is_file():
            return None
        if loops_within(decoded(str(self.meshes / hold.kf))[0]):
            beside = hold.idle
        else:
            clips |= {HOLD_CLIP: hold, ENTER_CLIP: replace(clips[ENTER_CLIP], idle=0)}
        clips |= {name: pose_clip_of(talk) for name in (TALKING if talk else ())}
        clips |= {FLAVOR.format(i): replace(pose_clip_of(r), beside=beside) for i, r in enumerate(flavors, 1)}
        return self._named(name, clips)

    def _seat(self, slot: int, furniture: int, graph: str, who: 'dict | None' = None) -> 'str | None':
        """The keyword of the pose FNV's sitting idles give `furniture` at marker `slot`, with facts `who`; None when
        one of MOVES has no idle."""
        ask = lambda state, facts: self._playing(slot, furniture, state, {**(who or {}), **facts})
        moves = {clip: ask(*asked) for clip, asked in MOVES.items()}
        if not all(moves.values()):
            return None
        clips = {clip: replace(pose_clip_of(found[0][-1]), loops=0, moves=clip != HOLD_CLIP,
                               kneels=slot == RESTRAINED_SIT)
                 for clip, found in moves.items()}
        flavors = [path[-1] for path in ask(S.SITS, {})]
        over = lambda rec, **kw: replace(pose_clip_of(rec), under=clips[HOLD_CLIP].kf, **kw)
        sits = {FLAVOR.format(i): over(r) for i, r in enumerate(flavors, 1)}
        for names, facts in SAID:
            said = [path[-1] for path in ask(S.SITS, facts) if path[-1] not in flavors]
            sits |= {name: over(said[min(i, len(said) - 1)], loops=0) for i, name in enumerate(names) if said}
        words = SLOT_SEATS[slot][0] if slot in SLOT_SEATS else (None,)
        meal = [path[-1] for path in ask(S.SITS, MEAL_FACTS) if EATING in words and path[-1] not in flavors]
        sits |= {name: over(meal[0], piece=piece, loops=0) for name, piece in MEAL.items() if meal}
        name = '_'.join([moves[HOLD_CLIP][0][0]['EditorID'], *(r['EditorID'] for r in flavors)])
        return self._named(name, clips | sits, graph, words[0])

    def special(self, group: 'str | None', furniture: int) -> 'str | None':
        """Special idle `group`'s pose keyword on FNV furniture FormID `furniture`; _acted() for a group without
        keywords of FO4's (None: FO4's alone)."""
        records = self._group(group)
        if records:
            return self._special(group, [r for r in records if allowed_on(r, furniture)])
        return None if group in IDLE_KEYWORDS else self._acted(furniture) or self.creatures.keyword(furniture)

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
        """`keyword` of special idle `group`'s pose: its held idle among flavors `idles`."""
        held, talk = (self.builder.idles.records[self.builder.idles.names[n.lower()]] for n in SPECIALS[group])
        flavors = [r for r in idles if r['FormID'] != held['FormID']]
        return self._held('_'.join([group, *(r['EditorID'] for r in flavors)]), held, flavors, talk)

    def _named(self, name: str, clips: dict, graph: str = GRAPH, vanilla: 'str | None' = None) -> 'str | None':
        """Pose `name` of `clips` handed out (Pose): its keyword's EditorID (added to the builder's keywords); None
        when a clip is missing."""
        if not all((self.meshes / c.kf).is_file() for c in clips.values()):
            return None
        if len(name) > NAME_LENGTH:
            name = f'{name[:NAME_KEPT]}_{hashlib.sha1(name.encode()).hexdigest()[:8]}'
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
        the race mapping them; the creature furniture's too."""
        self.creatures.write(data_dir)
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
            if not pose.clips:
                continue
            targets = [builder.keywords[t] for t in sorted(self.targets.get(edid, ()))]
            entries += [pose_entry(folder, t, pose.graph, [keyword]) for t in targets] or [
                pose_entry(folder, keyword, pose.graph)]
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
        if source.idle or source.beside:
            idles.props = idles.props or IdleProps(self.builder, self.export_dir, clips)
        props, held = (idles.props.get(idle) if idle else () for idle in (source.idle, source.beside))
        clips.write_pose(source, out, self.builder.creatures.sounds.named, props, held)


def pose_clip_of(rec: dict) -> PoseClip:
    """FNV IDLE `rec`'s clip, with its props and counted loops."""
    return PoseClip(rec['Model.MODL'].lower(), None, int(rec['FormID'], 16), counted_loops(rec))


def allowed_on(rec: dict, furniture: int) -> bool:
    """Whether no IsCurrentFurnitureObj != 1 keeps FNV IDLE `rec` off `furniture`."""
    conds = [C.parse(rec[f'Condition[{i}].Raw']) for i in range(int(rec.get('ConditionCount', 0) or 0))]
    return not any(c['func'] == 'IsCurrentFurnitureObj' and c['p1'] == furniture
                   and c['op_flags'] & COMPARISON == NOT_EQUAL for c in conds)


def _group_of(paths: list) -> dict:
    """The idle group of SittingIdles.playing's first path."""
    return paths[0][min(1, len(paths[0]) - 1)]


def pose_entry(folder: str, keyword: int, graph: str = GRAPH, actor: 'list | None' = None) -> dict:
    """The subgraph entry of `folder` on `graph` for `keyword` and `actor`'s."""
    return {'actor': actor or [], 'graph': graph, 'paths': [folder], 'target': [keyword], 'flags': FURNITURE_ENTRY}


def first_person(human: list, vanilla: 'int | None', keyword: int) -> list:
    """`human`'s (subrecords) first-person entries of `vanilla`, for `keyword`."""
    return [{**e, 'target': [keyword]} for e in subgraph_entries(human)
            if e['target'] == [vanilla] and e.get('flags', b'')[2:] == FIRST_PERSON]
