"""FNV IDLE records as Fallout 4 dynamic idles, their .kf clips converted, for the cell spike.

An FNV idle the build uses (a converted script's Idle property, a line's
speaker or listener idle) becomes an FO4 IDLE on FNV's FormID: FO4's human
root behavior graph (DNAM), the dynamic-idle event (ENAM; the looping one
when FNV loops the idle forever) and the clip converted onto FO4's skeleton
(GNAM, under Actors\\Character\\Animations\\<plugin>\\). It keeps FNV's
conditions, parent and previous idles when built, and replay delay; an idle
without a parent is loose, as vanilla's loose dynamic idles are. An idle
whose clip is missing or neither a human one, an own rig's nor a stand-in
creature's (stand_ins.CREATURES) is left out. A clip that starts
seated is a flavor idle on the chair's furniture graph (dyn_Flavor, or
dyn_FlavorLooping when FNV loops it forever), as vanilla's seated flavor
idles are: it plays inside the sitting pose and returns to it, never
leaving the seat's state as dyn_Activation does.

FNV's ambient idle tree is built whole (fo4_idles.md#trees): its root under
FO4's ActionIdle, its group nodes as vanilla's (graph and conditions only).

See: docs/fork/fo4_idles.md#records
"""

import functools
import struct
from collections import defaultdict
from pathlib import Path

from external.pynifly_hkx.anim_fo4 import parse_fo4_animation, write_fo4_animation
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.human_clip import FOREVER_LOOPS, PLAY, HumanClips
from fo4_import.pipeline.export_index import asset_root, export_records
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.creature_furniture import convert
from fo4_import.spike.destruction import fo4_names
from fo4_import.spike.idle_props import IdleProps
from fo4_import.spike.replacements import machine_folder
from fo4_import.spike.say_topics import conditions_of, parsed
from fo4_import.spike.stand_ins import FOREVER, loops_of, loops_on, stand_in
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: Encoder probe (fo4_idles.md#encoder-test), {FNV idle: (vanilla clip, re-encoded, seconds kept)}; empty when off.
PROBE = {}
#: The archive holding vanilla's clips (under Meshes).
ANIMATIONS = 'Fallout4 - Animations.ba2'
#: Behavior graphs: standing (the human root) and a chair's (AnimFurnChairSitAnims, HumanRaceSubGraphData).
ROOT_GRAPH = 'Actors\\Character\\Behaviors\\RaiderRootBehavior.hkx'
FURNITURE_GRAPH = 'Actors\\Character\\Behaviors\\FurnitureBehavior.hkx'
#: The mark of a seated clip, played on the furniture graph.
SEATED = 'seated'
#: FO4 dynamic-idle events (played once, and looped until stopped): the human graphs', and vanilla creatures' (ENAM).
HUMAN_EVENTS, RIG_EVENTS = ('dyn_Activation', 'dyn_ActivationLoop'), ('dynamicAnim', 'dynamicAnimLooping')
#: The same for a seated human: the sitting pose's flavor (vanilla IdleFlavorFurniture_PoseA, ...LoopingFurniture).
FLAVOR_EVENTS = ('dyn_Flavor', 'dyn_FlavorLooping')
#: FO4 IDLE DATA flag of an idle with no parent.
LOOSE = 0x01
#: FNV human clips' folder (lowercase), and where their conversions go under Meshes.
FNV_HUMAN = 'characters\\_male\\'
#: FNV dog idle (lower case) -> the one of Fallout4.esm's Dogmeat that shows and sounds the same (fo4_idles.md#dog-idles).
DOG_IDLES = {'loosedogbarksingle': 'Dogmeat_Bark_Neutral', 'loosedogbarksinglehighpriority': 'Dogmeat_Bark_Alert',
             'loosedogbarkdouble': 'Dogmeat_Bark_Alert', 'loosedogbarktriple': 'Dogmeat_Bark_Alert',
             'loosedogbarkhappy': 'Dogmeat_Bark_Playful', 'loosedogaroo': 'Dogmeat_Curious',
             'loosedogwhimper': 'Dogmeat_Whimper_Sad', 'loosedoggrowl': 'Dogmeat_Growl_Warning',
             'dogsearch': 'Dogmeat_Idle_Sniff1'}
FO4_CLIPS = 'Actors\\Character\\Animations'
#: The FNV response keys naming a line's idles: the speaker's and the listener's.
LINE_IDLE_KEYS = ('SpeakerIdle', 'ListenerIdle')
#: FNV's ambient idle tree (its root's EditorID); Fallout4.esm's ActionIdle, the action its ambient trees hang under.
AMBIENT_ROOT, ACTION_IDLE = 'GeneralIdles', 0x00013002
#: FNV's drawn-weapon test: its idles play on FO4's weapon graph (vanilla WeaponAltIdleRoot), not built.
WEAPON_OUT = 'IsWeaponOut'
#: GetSitting == 0, first on a standing idle's conditions (as vanilla's CreateABotTalkRoot): a sitter never stands.
STANDING = R.pack_ctda(0, 0.0, C.FO4.index('GetSitting'))
#: IsIdlePlaying == 0, on a loose idle whose clip holds FNV's counted loops: a later line does not restart it.
HELD = R.pack_ctda(0, 0.0, C.FO4.index('IsIdlePlaying'))
#: How often an idle FNV actor retries its idle tree (fAIIdleWaitTime, FalloutNV.exe default), in seconds.
FNV_IDLE_WAIT = 1.0
#: FNV's random test and its "less than" comparison (CTDA op bits).
RANDOM, LESS = 'GetRandomPercent', 0x80
#: FNV IDLE AnimGroupSection (low 6 bits) of the Special Idle group, where FO3/FNV's own line gestures play.
SPECIAL_IDLE, GROUP_BITS = 7, 0x3F
#: derive_formid sites (key: the FNV idle) of a switch idle's copy on the looping event, and a script's (Idles.named).
BRIDGE_SITE, SCRIPT_SITE = 'FNV idle bridge', 'FNV idle a script plays'


class Idles:
    """The build's FO4 idles: `idle`/`named` hand out an FNV idle's FormID, `write` converts what was handed out."""

    def __init__(self, builder, export_dir: Path):
        """Idles of `export_dir`'s IDLE records for `builder`; `form_map` (FNV -> FO4 forms) is set before write."""
        self.builder, self.meshes, self.plugin = builder, asset_root(export_dir, 'meshes'), plugin_stem(export_dir)
        self.export_dir, self.props, self.running = export_dir, None, ()
        self.records = {int(r['FormID'], 16): r for r in export_records(export_dir, 'IDLE')}
        self.names = {r['EditorID'].lower(): fid for fid, r in self.records.items() if r.get('EditorID')}
        self.used, self.checked, self.counted, self.form_map, self.clips = {}, {}, set(), {}, None
        self.bridged, self.scripted = set(), set()
        self.kids, self.tree, self.groups, self.root = defaultdict(list), {}, set(), None
        for fid, rec in self.records.items():
            self.kids[int(rec.get('ANAM.Parent', '0'), 16)].append(fid)

    def idle(self, fnv: int) -> 'int | None':
        """The FO4 FormID of FNV idle `fnv`, a DOG_IDLES one's Fallout4.esm's; None when left out (the module notes).
        See: docs/fork/fo4_idles.md#dog-idles
        """
        dog = DOG_IDLES.get(self.records.get(fnv, {}).get('EditorID', '').lower())
        if dog:
            return self.vanilla[dog]
        why = self._reason(fnv)
        if why and why != SEATED:
            if (fnv, why) not in self.counted:
                self.counted.add((fnv, why))
                self.builder.counts[f'idle left out ({why})'] += 1
            return None
        self.used.setdefault(fnv, self.builder.fnv_id(fnv))
        return self.used[fnv]

    @functools.cached_property
    def vanilla(self) -> dict:
        """{EditorID: FormID} of Fallout4.esm's idles."""
        return fo4_names(self.builder.fo4, b'IDLE')

    def _built(self, fnv: int) -> bool:
        """Whether FNV idle `fnv` is an idle of ours, playing its own clip."""
        return self.idle(fnv) is not None and fnv in self.used

    def _reason(self, fnv: int) -> str:
        """`_left_out` of FNV idle `fnv`'s clip, worked out once."""
        if fnv not in self.checked:
            self.checked[fnv] = self._left_out(self.records.get(fnv, {}))
        return self.checked[fnv]

    def _left_out(self, rec: dict) -> str:
        """Why FNV idle `rec` is left out; '' when it converts (its clip a human one, a vanilla stand-in creature's or
        one in an own rig's folder), SEATED when it converts seated."""
        model = rec.get('Model.MODL', '')
        ours = stand_in(rec) or rig_of(model, self.builder.creatures.routes)
        if ours and (self.meshes / model).is_file():
            return ''
        if machine_folder(model):
            return "a talking machine's: its look plays it"
        if not model.lower().startswith(FNV_HUMAN) or not (self.meshes / model).is_file():
            return 'no human clip'
        self.clips = self.clips or HumanClips(self.meshes)
        return SEATED if self.clips.seated(model) else ''

    def named(self, edid: str) -> 'int | None':
        """The `idle` a script names `edid`, a copy without its conditions (written by write), which FNV's PlayIdle never
        tests and FO4's does; None if unknown.
        See: docs/fork/fo4_idles.md#script-conditions
        """
        fnv = self.names.get(edid.lower())
        if fnv is None or not self._built(fnv) or not int(self.records[fnv].get('ConditionCount', 0) or 0):
            return None if fnv is None else self.idle(fnv)
        self.scripted.add(fnv)
        return self.builder.writer.derive_formid(SCRIPT_SITE, fnv)

    def line(self, rec: dict) -> tuple:
        """(speaker, listener) FO4 idle (0: none) per response of FNV line `rec`; a listener is the player, on whom no
        creature's idle plays.
        See: docs/fork/fo4_idles.md#dog-idles
        """
        named = [[int(rec.get(f'Response[{i}].{key}') or '0', 16) for key in LINE_IDLE_KEYS]
                 for i in range(int(rec.get('ResponseCount', 0) or 0))]
        return tuple((self.idle(speaker) or 0 if speaker else 0,
                      self.idle(heard) or 0 if heard and not stand_in(self.records.get(heard, {})) else 0)
                     for speaker, heard in named)

    def holds(self, rec: dict) -> bool:
        """Whether FNV line `rec`'s speaker plays an idle that _holds."""
        return any(self._holds(fid) for fid in speaker_idles(rec))

    def _holds(self, fnv: int) -> bool:
        """Whether FNV idle `fnv` is built and outlasts its line."""
        rec = self.records.get(fnv, {})
        return bool((loops_of(rec) == FOREVER or counted_loops(rec)) and self._built(fnv))

    def gestures(self, rec: dict) -> bool:
        """Whether FNV line `rec`'s speaker plays a counted Special Idle gesture.
        See: docs/fork/fo4_idles.md#line-gestures
        """
        return any(gesture(self.records.get(fid, {})) and self._built(fid) for fid in speaker_idles(rec))

    def switch(self, rec: dict, topic: list) -> tuple:
        """(FO4 idle, its bridge) FNV line `rec`'s speaker opens with, which FNV plays over a held idle (_holds)
        another line of `topic` starts and FO4 will not start over one; (0, 0) when none. The bridge, the idle on
        FO4's looping event (written by write), leaves the held idle without the stand an idle stop makes.
        See: docs/fork/fo4_idles.md#idle-switch
        """
        opening = rec.get(f'Response[0].{LINE_IDLE_KEYS[0]}')
        fnv = int(opening, 16) if opening else 0
        if not fnv or self._holds(fnv) or not self._built(fnv):
            return 0, 0
        if not any(other != fnv and self._holds(other) for line in topic for other in speaker_idles(line)):
            return 0, 0
        self.bridged.add(fnv)
        return self.idle(fnv), self.builder.writer.derive_formid(BRIDGE_SITE, fnv)

    def ambient_records(self) -> list:
        """FNV's ambient idle tree's records, root first, if this plugin owns it."""
        root = self.names.get(AMBIENT_ROOT.lower())
        return [] if root is None or not self.builder.ids.is_own(root) else self._subtree(root)

    def _subtree(self, fnv: int) -> list:
        """FNV idle `fnv`'s record and every one below it."""
        return [self.records[fnv], *(rec for kid in self.kids.get(fnv, ()) for rec in self._subtree(kid))]

    def _ambient_tree(self) -> None:
        """Hand out FNV's ambient idle tree, its root under FO4's ActionIdle (_branch).
        See: docs/fork/fo4_idles.md#trees
        """
        records, self.delays = self.ambient_records(), {}
        if records:
            self.root = int(records[0]['FormID'], 16)
            self.tree_map = {**self.form_map, **{fnv: self.builder.fnv_id(fnv)
                                                 for fnv in (int(r['FormID'], 16) for r in records)}}
            self._branch(self.root)
            for group in self.groups:
                self._space(group)

    def _space(self, group: int) -> None:
        """Give each kept leaf of `group` a replay delay: its group's FNV mean gap (FNV_IDLE_WAIT over the chance of
        the random tests on the group and its parents) times its kept leaves, or FNV's own delay if longer.
        See: docs/fork/fo4_idles.md#trees
        """
        leaves = [kid for kid in self.kids.get(group, ()) if kid in self.tree and kid not in self.groups]
        chance, node = 1.0, group
        while node in self.tree:
            chance *= random_chance(self.records[node])
            node = int(self.records[node].get('ANAM.Parent', '0'), 16)
        gap = round(FNV_IDLE_WAIT / chance * len(leaves)) if chance else 0
        for leaf in leaves:
            self.delays[leaf] = min(max(gap, int(self.records[leaf].get('DATA.ReplayDelay', 0) or 0)), 0xFFFF)

    def _branch(self, fnv: int) -> bool:
        """Hand out ambient tree node `fnv` when its conditions convert, it does not need the weapon drawn, and it
        plays a clip (idle) or holds a node that does; whether it is kept."""
        rec = self.records[fnv]
        conditions = None if needs_weapon(rec) else conditions_of(rec, self.tree_map, self.builder.script_vars)
        if conditions is None:
            self.builder.counts['ambient idle left out (conditions)'] += 1
            return False
        group = not rec.get('Model.MODL', '').lower().endswith('.kf')
        if not any([kid for kid in self.kids.get(fnv, ()) if self._branch(kid)] if group else [self.idle(fnv)]):
            return False
        self.tree[fnv] = conditions
        if group:
            self.groups.add(fnv)
            self.used.setdefault(fnv, self.tree_map[fnv])
        return True

    def _links(self, fnv: int) -> tuple:
        """(parent, previous) FO4 idles of FNV idle `fnv`: built ones (a left-out previous skipped to the one before
        it); the ambient root's ActionIdle."""
        if fnv == self.root:
            return ACTION_IDLE, 0
        rec, seen = self.records[fnv], set()
        previous = int(rec.get('ANAM.Previous', '0'), 16)
        while previous and previous not in self.used and previous not in seen:
            seen.add(previous)
            previous = int(self.records.get(previous, {}).get('ANAM.Previous', '0'), 16)
        return self.used.get(int(rec.get('ANAM.Parent', '0'), 16), 0), self.used.get(previous, 0)

    def write(self, data_dir: Path) -> None:
        """Convert every handed-out idle's clip into `data_dir` and add its IDLE record, the ambient tree's
        (_ambient_tree) among them."""
        self._ambient_tree()
        self.running = self._left_running()
        for fnv, fid in sorted(self.used.items()):
            rec = self.records[fnv]
            group = fnv in self.groups
            conditions = self.tree[fnv] if fnv in self.tree else conditions_of(rec, self.form_map,
                                                                                self.builder.script_vars)
            if conditions is None:
                self.builder.counts['idle conditions not converted'] += 1
            played, links = self._played(fnv, rec, group, data_dir), self._links(fnv)
            on_foot = STANDING if played[0] == ROOT_GRAPH and played[1] else b''
            conditions = (STANDING if fnv == self.root else b'' if links[0] else on_foot) + (conditions or b'')
            rec = {**rec, 'DATA.ReplayDelay': str(self.delays[fnv])} if fnv in self.delays else rec
            held = HELD if counted_loops(rec) and not links[0] and played[2] == HUMAN_EVENTS else b''
            self.builder.counts['idle held through its FNV loops'] += bool(held)
            self.builder.writer.add_record('IDLE', pack_idle(fid, rec, held + conditions, played, links))
            if fnv in self.bridged:
                self._copy(BRIDGE_SITE, 'Bridge', fnv, {**rec, 'DATA.LoopMin': '255', 'DATA.LoopMax': '255'}, conditions, played)
            if fnv in self.scripted:
                self._copy(SCRIPT_SITE, 'Scripted', fnv, rec, held + on_foot, played)
            kind = ' (ambient tree)' if fnv in self.tree else ' (seated flavor)' if played[0] == FURNITURE_GRAPH \
                else ' (stand-in creature)' if stand_in(rec) else ' (own rig)' if played[2] == RIG_EVENTS else ''
            self.builder.counts['IDLE' + kind] += 1

    def _left_running(self) -> tuple:
        """The looping sounds the build's human idles start and do not end: their PLAY annotations.
        See: docs/fork/fo4_idles.md#sounds
        """
        left, looping = set(), lambda edid: PLAY + edid if self.builder.sounds.loops(edid) else None
        for model in {self.records[fnv].get('Model.MODL', '') for fnv in self.used if fnv not in self.groups}:
            if model.lower().startswith(FNV_HUMAN):
                events = [e for _, e in self.clips.heard(model, looping)]
                last = max((i for i, e in enumerate(events) if not e.startswith(PLAY)), default=-1)
                left.update(e.removeprefix(PLAY) for e in events[last + 1:])
        return tuple(filter(None, map(self.builder.creatures.sounds.named, sorted(left))))

    def _copy(self, site: str, name: str, fnv: int, rec: dict, conditions: bytes, played: tuple) -> None:
        """Write FNV idle `fnv`'s loose copy of `site`, its EditorID ending in `name`."""
        rec, fid = {**rec, 'EditorID': rec['EditorID'] + name}, self.builder.writer.derive_formid(site, fnv)
        self.builder.writer.add_record('IDLE', pack_idle(fid, rec, conditions, played, (0, 0)))
        self.builder.counts[f'IDLE ({name.lower()} copy)'] += 1

    def _played(self, fnv: int, rec: dict, group: bool, data_dir: Path) -> tuple:
        """(behavior graph, clip under Meshes, (once, looped) events) of handed-out idle `fnv`: a group node plays
        no clip; a stand-in creature's plays on its graph, one in an own rig's folder on that rig (Rigs.idle_clip),
        a human one on the human root or, seated, as the chair graph's flavor.
        See: docs/fork/fo4_own_rig.md#idles
        """
        actor = None if group else stand_in(rec)
        if actor:
            clip = f'{actor.folder}\\{self.plugin}\\{Path(rec["Model.MODL"]).stem}{played_as(rec)}.hkx'
            convert(self.builder, self.export_dir, rec, data_dir / 'Meshes' / clip,
                    actor.driven and not loops_on(rec, actor.events), clip_loops(rec))
            return actor.graph, clip, actor.events
        rig = None if group else rig_of(rec.get('Model.MODL', ''), self.builder.creatures.routes)
        if rig:
            name = rec['Model.MODL'][len(rig.folder) + 1:]
            clip = self.builder.creatures.own_rigs().idle_clip(rig, self.meshes / rec['Model.MODL'], name)
            return rig.path('Behaviors', f'{rig.project}RootBehavior.hkx'), clip, RIG_EVENTS
        seated = self.checked.get(fnv) == SEATED
        return (FURNITURE_GRAPH if seated else ROOT_GRAPH, '' if group else str(self._clip(rec, data_dir)),
                FLAVOR_EVENTS if seated else HUMAN_EVENTS)

    def _clip(self, rec: dict, data_dir: Path) -> Path:
        """Convert FNV idle `rec`'s clip into `data_dir` (PROBE's when it names `rec`); its path under Meshes."""
        if PROBE.get(rec['EditorID']):
            return self._probe(*PROBE[rec['EditorID']], data_dir)
        clip = Path(FO4_CLIPS, self.plugin, rec['Model.MODL'][len(FNV_HUMAN):])
        clip = clip.with_name(f'{clip.stem}{played_as(rec)}.hkx')
        self.props = self.props or IdleProps(self.builder, self.export_dir, self.clips)
        props = self.props.get(int(rec['FormID'], 16))
        sounds = self.clips.heard(rec['Model.MODL'], self.builder.creatures.sounds.named, self.running)
        self.clips.write(rec['Model.MODL'], data_dir / 'Meshes' / clip, props, clip_loops(rec), self.travels(rec), sounds)
        self.builder.counts['idle clip with a prop'] += bool(props)
        self.builder.counts['idle clip with sounds'] += bool(sounds)
        return clip

    def travels(self, rec: dict) -> bool:
        """Whether FNV idle `rec`'s clip moves its actor: not seated, nor forever.
        See: docs/fork/fo4_idles.md#travel
        """
        return loops_of(rec) != FOREVER and not self.clips.seated(rec['Model.MODL'])

    def _probe(self, vanilla: str, encoded: bool, seconds: 'float | None', data_dir: Path) -> Path:
        """The clip a PROBE idle plays: vanilla's own path, or its clip decoded and written by our encoder,
        cut to its first `seconds` when given.
        See: docs/fork/fo4_idles.md#encoder-test
        """
        if not encoded:
            return Path(vanilla)
        raw = Archives(FALLOUT4_DIR / 'Data', ANIMATIONS).read('meshes\\' + vanilla.lower())
        clip = Path(FO4_CLIPS, self.plugin, 'Probe', Path(vanilla.replace('\\', '/')).name)
        (data_dir / 'Meshes' / clip).parent.mkdir(parents=True, exist_ok=True)
        anim = parse_fo4_animation(raw)
        write_fo4_animation(str(data_dir / 'Meshes' / clip), trimmed(anim, seconds) if seconds else anim)
        self.builder.counts['idle probe clip re-encoded'] += 1
        return clip


def trimmed(anim, seconds: float):
    """`anim` (anim_fo4.AnimationData) cut to its first `seconds`, in place; its events past the cut dropped."""
    frames = min(anim.num_frames, round(seconds / anim.frame_duration) + 1)
    anim.num_frames, anim.duration = frames, (frames - 1) * anim.frame_duration
    for track in anim.tracks:
        track.translations, track.rotations, track.scales = (
            track.translations[:frames], track.rotations[:frames], track.scales[:frames])
    anim.annotations = [a for a in anim.annotations if a.time <= anim.duration]
    return anim


def needs_weapon(rec: dict) -> bool:
    """Whether FNV idle `rec` needs the weapon drawn (IsWeaponOut == 1, no OR)."""
    return any(len(group) == 1 and group[0]['func'] == WEAPON_OUT and not group[0]['op_flags'] & 0xE0
               and group[0]['value'] == 1 for group in C.groups(parsed(rec)))


def random_chance(rec: dict) -> float:
    """The chance FNV idle `rec`'s lone `GetRandomPercent < N` tests pass (1.0 without one)."""
    chance = 1.0
    for group in C.groups(parsed(rec)):
        test = group[0]
        if len(group) == 1 and test['func'] == RANDOM and test['op_flags'] & 0xE0 == LESS:
            chance *= min(max(test['value'], 0.0), 100.0) / 100
    return chance


def rig_of(model: str, routes):
    """The own rig (Routes.rig) of the nearest folder holding clip `model`; None for a person's clip.
    See: docs/fork/fo4_idles.md#human-folder
    """
    path = model.lower().replace('/', '\\')
    folders = [] if path.startswith(FNV_HUMAN) else path.split('\\')[:-1]
    return next((rig for i in range(len(folders), 0, -1) if (rig := routes.rig('\\'.join(folders[:i])))), None)


def speaker_idles(rec: dict) -> list:
    """FNV idles (FormIDs) the speaker of FNV line `rec` plays, in response order."""
    return [int(rec[k], 16) for i in range(int(rec.get('ResponseCount', 0) or 0))
            if rec.get(k := f'Response[{i}].{LINE_IDLE_KEYS[0]}')]


def gesture(rec: dict) -> bool:
    """Whether FNV idle `rec` loops a count on the Special Idle group."""
    return bool(counted_loops(rec)) and int(rec.get('DATA.AnimGroupSection', 0) or 0) & GROUP_BITS == SPECIAL_IDLE


def counted_loops(rec: dict) -> int:
    """FNV idle `rec`'s loop max when counted (over 1, not forever); else 0."""
    loops = loops_of(rec)
    return loops[1] if loops != FOREVER and loops[1] > 1 else 0


def clip_loops(rec: dict) -> int:
    """HumanClips.write's `loops` of FNV idle `rec`: counted, or forever.
    See: docs/fork/fo4_idles.md#forever-hold
    """
    return FOREVER_LOOPS if loops_of(rec) == FOREVER else counted_loops(rec)


def played_as(rec: dict) -> str:
    """What FNV idle `rec`'s loops add to its clip's name.
    See: docs/fork/fo4_idles.md#travel
    """
    loops = counted_loops(rec)
    return f'_x{loops}' if loops else '_loop' if loops_of(rec) == FOREVER else ''


def pack_idle(fid: int, rec: dict, conditions: bytes, clip: tuple, links: tuple) -> bytes:
    """FO4 IDLE `fid` of FNV idle `rec` playing `clip` (behavior graph, clip path, (once, looped) events; a group
    node's clip empty: no event, no clip) under `links` (FO4 parent, previous)."""
    forever = loops_on(rec, clip[2])
    data = struct.pack('<BBBBH', *(FOREVER if forever else (0, 0)), 0 if links[0] else LOOSE, 0,
                       int(rec.get('DATA.ReplayDelay', 0) or 0))
    subs = pack_string_subrecord('EDID', rec['EditorID']) + conditions
    subs += pack_string_subrecord('DNAM', clip[0])
    subs += pack_string_subrecord('ENAM', clip[2][forever]) if clip[1] else b''
    subs += pack_subrecord('ANAM', struct.pack('<II', *links)) + pack_subrecord('DATA', data)
    return pack_fo4_record('IDLE', fid, 0, subs + (pack_string_subrecord('GNAM', clip[1]) if clip[1] else b''))
