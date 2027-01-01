"""An FNV quest's conversations as FO4 scenes, for the cell spike.

FNV's StartConversation opens the speaker's GREETING (or a named topic): the
first passing line plays, then its Follow Ups (more of the speaker's lines,
first passing; none: the Choices or the topic list) or its Choices (topics the
player picks from). On FO4 a script
starts the topic's scene (`TES4Talk_<topic>`; TES4Polyfill.StartConversation
puts the speaker in the quest's Speaker alias). Each step is a scene phase:
lines a Dialogue action saying a topic of them, Choices a menu of ours
(F3NV.dll): one option per FNV topic, linked in the plugin's links file to
that topic's answer topic, which holds its lines once for the whole build, so
F3NV.dll lists an option while one of its lines passes and plays the first
that does. The topic list (the Hub) ends in `[Leave]`, FNV's Tab; a Choices
menu has none and its scene prevents the player's exit (Prevent Player Exit
Dialogue, as 84 vanilla scenes), so leaving mid-conversation cannot strand a
quest whose next line is Say Once, unless its conversation can never end (no
step from it ends or returns to the Hub), when it keeps `[Leave]`. A player
conversation's step is built once for the whole build, in the quest that
reaches it first; a line starting a scene of another quest puts its speaker
in that quest's Speaker alias (ALFA). While every line of a step leads to the
same next step (in a chat, those ending it aside), the scene runs on into it;
a menu ends its scene, its answers starting what follows. A line with several
responses and a result script is split into one FO4 line per response, each
a step (Fallout 4 runs a line's Begin fragment once per response, and 94% of
vanilla lines have one response), so its results run once. A Goodbye line ends
the conversation; a line followed by nothing else returns to the topic list
(the Hub), as FNV's does. An FO4 Greeting topic's silent line starts the
GREETING scene when the player activates the speaker or a converted force
greet runs; the GREETING lines are every cell quest's, highest quest priority
first, in one quest's scene. A line of another quest than the scene's needs
that quest running. FNV's StartConversation between two NPCs starts a chat
scene (`TES4Chat_<topic>`): the speaker and listener fill the Speaker and
Listener aliases, each step said by one of them (a line's Choices by the
other unless its Next Speaker is Self), facing the other; a line's Target
tests run on the other's alias.

See: docs/fork/fo4_dialogue_menu_plan.md#converter
"""

import collections
import heapq
import struct
from dataclasses import dataclass, field

from fo4_import.base.source import plugin_stem
from fo4_import.base.vmad import object_scripts
from fo4_import.base.writer import pack_topic
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.dialogue import LEAVE
from fo4_import.spike.dialogue_trace import CHOICE_VMAD, scene_vmad
from fo4_import.spike.line_order import FIRST, LAST, SHARED
from fo4_import.spike.quest import LISTENER_ALIAS, SPEAKER_ALIAS
from fo4_import.spike.readiness import CHOICE_UNANSWERED
from fo4_import.spike.script_packages import quest_id
from fo4_import.spike.skill_tags import tagged
from fo4_import.spike.speech_checks import FAILED, ROLLS, check_rows, checked, helpers
from fo4_import.spike.say_topics import (GOODBYE_TOPIC, GREETING, PART, PARTS, closed, conditions_of, fids, follows,
                                         line_key, parsed, raws, with_conditions, with_quest)
from fo4_import.spike.packages import ACTIVATE_DISTANCE, walk_package
from script_convert.constants import FALLOUT4_CHAT_PREFIX, FALLOUT4_TALK_PREFIX, FALLOUT4_WALK_PREFIX
from record_convert.base.plugin_reader import subrecords

#: FNV INFO DATA flags.
GOODBYE = 0x01
#: FNV INFO DATA Next Speaker Self (0 Target, 2 Either: the other actor answers).
NEXT_SELF = 1
#: FNV DIAL: the Topic type, and the Top-level flag (listed without an AddTopic).
TOPIC, TOP_LEVEL = '0', 0x02
#: CTDA OR-with-next bit; FO4 GetPlayerActivated, GetIsCurrentPackage, GetIsID, GetQuestRunning, GetGlobalValue.
OR, PLAYER_ACTIVATED, CURRENT_PACKAGE = 0x01, C.FO4.index('GetPlayerActivated'), C.FO4.index('GetIsCurrentPackage')
SPEAKER_TEST = 'GetIsID'
IS_ID, QUEST_RUNNING, GLOBAL_VALUE = C.FO4.index(SPEAKER_TEST), C.FO4.index('GetQuestRunning'), C.FO4.index(
    'GetGlobalValue')
#: FO4 IsInList: a talker in an actor's talking-as list (talking_activators) speaks as that actor.
IN_LIST = C.FO4.index('IsInList')
#: FO4 IsInScene: the subject is in a playing scene.
IN_SCENE = C.FO4.index('IsInScene')
#: The script the Greeting line carries: it opens the GREETING scene with its speaker, stopping one left playing.
GREETING_SCRIPT = 'F3NV_Greeting'
#: _joined's answer when a step's lines lead to different steps.
MIXED = ('mixed',)
#: The player's base form (NPC_), which vanilla's player Hello lines test with GetIsID.
PLAYER_BASE = 0x7
#: A failure copy's later part's key: the menu it goes back to, when not its topic's first menu.
BACK = '_back'
#: The labels of the greeting's steps: what an activation opens (greeting), what a script does (talk).
GREETING_STEPS = ('greeting', 'talk greeting')


@dataclass
class Hub:
    """What every cell quest's conversations share: their lines, the topic list and its gates.

    `lines` {FNV INFO: record} of all cell quests in the order FNV reads them (LineOrder.rank), `topics` the FNV
    topics the list shows (top-level or added) in its order, `gates` {topic: FO4 global its AddTopic
    sets}, `quests` {FNV quest: (FO4 quest, FNV priority)}, `by_topic` {FNV
    topic: [(rank, INFO)] in that order}; `joins` the steps more than one FNV line leads to
    (joined_steps); `authored` the FNV topics with a line of their own or shared, in any quest; `outside` and
    `outside_topics` the masters' lines the build does not write, as `lines` and `by_topic` (outside_lines);
    `beside` {Follow Ups step: the menu shown when none passes} (choices_beside);
    `placed` {player step: (scene, phase, index)} and `scene_quests` {scene: FO4 quest} of the steps built,
    `answers` {FNV topic, or (topic, menu) for a menu's own: its answer topic, 0 for none}, `home` the start-game
    quest's Conversations that builds them all (Conversations); `first_menus` (first_menus); `masters` the steps a
    build's masters play (master_talk.MasterTalk; None without masters); `greeting` the scene the greeting opens (0:
    none, or not at its first phase).
    """

    lines: dict = field(default_factory=dict)
    topics: tuple = ()
    gates: dict = field(default_factory=dict)
    quests: dict = field(default_factory=dict)
    by_topic: dict = field(default_factory=dict)
    joins: frozenset = frozenset()
    authored: frozenset = frozenset()
    outside: dict = field(default_factory=dict)
    outside_topics: dict = field(default_factory=dict)
    beside: dict = field(default_factory=dict)
    placed: dict = field(default_factory=dict)
    scene_quests: dict = field(default_factory=dict)
    answers: dict = field(default_factory=dict)
    home: object = None
    first_menus: dict = field(default_factory=dict)
    masters: object = None
    greeting: int = 0


def outside_lines(say, lines: dict) -> tuple:
    """({Hub key: line}, {FNV topic: [(rank, key)]}) of the lines the game has beside the build's `lines`:
    its masters' (say.outside, with their quest's conditions), the plugin's in a quest it does not build, and the
    shared copies they bring (shared_lines); empty for a build without masters. _leaves reads them, and a step no
    master plays says them (_whole).
    See: docs/fork/fo4_plugin_layout.md#dlc-dialogue
    """
    if not say.outside:
        return {}, {}
    whole = {**{r['FormID'].upper(): with_quest(r, say.quest_conditions.get(r.get('QSTI.Quest', '').upper(), []))
                for r in say.outside}, **say.lines, **lines}
    whole.update(shared_lines(say, whole))
    found = {key: rec for key, rec in whole.items() if key not in lines}
    return found, _by_topic(say, found)


def _by_topic(say, lines: dict) -> dict:
    """{FNV topic: [(rank, Hub key)]} of `lines`, each topic's in the order FNV reads it."""
    out = {}
    for rank, key in sorted(((say.order.rank(rec), key) for key, rec in lines.items()), key=lambda item: item[0]):
        out.setdefault(lines[key]['ParentDIAL'].upper(), []).append((rank, key))
    return out


def joined_steps(infos: dict) -> frozenset:
    """The steps (_next) more than one FNV line in `infos` ({quest: lines}, every quest) leads to, by FormID: each
    starts a scene of its own, so a line added on another path never folds it into that path's scene.
    See: docs/fork/fo4_pipeline.md#scene-joins
    """
    leads = collections.defaultdict(set)
    for rec in (r for lines in infos.values() for r in lines):
        step = _next(rec)
        if step:
            leads[step].add(rec['FormID'].upper())
    return frozenset(step for step, lines in leads.items() if len(lines) > 1)


def hub(say, quests: list, quest_fids: dict, added: set) -> Hub:
    """The Hub of FNV quests `quests` (FO4 ids in `quest_fids` by EditorID), its gates not yet set; `added` the
    FNV topics (low 24 bits) anything AddTopics."""
    lines = {r['FormID'].upper(): r for q in quests for r in say.infos.get(q['FormID'].upper(), [])}
    lines.update(shared_lines(say, lines))
    lines = dict(sorted(with_failures(lines, say.challenges).items(), key=lambda item: say.order.rank(item[1])))
    topics = set()
    for dial in {rec['ParentDIAL'] for rec in lines.values()}:
        info, upper = say.dials.get(dial, {}), dial.upper()
        listed = int(info.get('DATA.Flags', 0) or 0) & TOP_LEVEL or int(upper, 16) & 0xFFFFFF in added
        if upper != GREETING and info.get('DATA.Type') == TOPIC and listed:
            topics.add(upper)
    topics = tuple(sorted(topics, key=say.order.topic_rank))
    owners = {q['FormID'].upper(): (quest_fids[q['EditorID']], int(q.get('DATA.Priority', 0) or 0)) for q in quests}
    authored = {r['ParentDIAL'].upper() for found in say.infos.values() for r in found}
    authored |= {d.upper() for d, rec in say.dials.items() if int(rec.get('SharedInfoCount', 0) or 0)}
    return Hub(lines, topics, {}, owners, _by_topic(say, lines), joins=joined_steps(say.infos),
               authored=frozenset(authored), first_menus=first_menus(lines, topics), beside=choices_beside(lines))


def choices_beside(lines: dict) -> dict:
    """{Follow Ups step: Choices menu} for the steps most of whose Hub `lines` have the same Choices beside their
    Follow Ups: what FNV offers when no Follow Up passes.
    See: docs/fork/fo4_pipeline.md#way-on
    """
    found = collections.defaultdict(collections.Counter)
    for rec in lines.values():
        step = _next(rec)
        if step and step[0] == 'line':
            found[step][tuple(dict.fromkeys(fids(rec, 'Choice')))] += 1
    most = {step: choices.most_common(1)[0][0] for step, choices in found.items()}
    return {step: ('menu', choices) for step, choices in most.items() if choices}


def first_menus(lines: dict, topics: tuple) -> dict:
    """{FNV topic: its first menu}: the topic list ('menu', `topics`) when it lists the topic, else the first in
    repr order of the Choices menus Hub `lines` lead to. Its answer topic keeps the shared keys; another menu
    whose failure copies go back to it gets its own (Conversations._answers).
    See: docs/reference/fallout_dialogue_checks.md#ours-after-the-roll
    """
    found = {}
    for step in sorted({s for s in map(_next, lines.values()) if s and s[0] == 'menu'}, key=repr):
        for dial in step[1]:
            found.setdefault(dial, step)
    return {**found, **{dial: ('menu', topics) for dial in topics}}


def hub_key(rec: dict) -> str:
    """The Hub's key of FNV line `rec`: FormID, plus a shared copy's topic."""
    return rec['FormID'].upper() + (f' via {rec[SHARED]}' if rec.get(SHARED) else '')


def shared_lines(say, lines: dict) -> dict:
    """{Hub key: copy} of the shared infos (DIAL SharedInfo) of `lines` that a player topic borrows for their own
    quest: each a line of that topic (ParentDIAL), marked SHARED, after the topic's own lines. A topic sharing
    its own line takes no copy: the line already answers it, and a copy would answer it twice.
    See: docs/fork/fo4_pipeline.md#shared-infos
    """
    quests, out = {r.get('QSTI.Quest', '').upper() for r in lines.values()}, {}
    for dial, rec in say.dials.items():
        if rec.get('DATA.Type') != TOPIC or dial.upper() == GREETING:
            continue
        for i in range(int(rec.get('SharedInfoCount', 0) or 0)):
            info, quest = rec[f'SharedInfo[{i}].Info'].upper(), rec[f'SharedInfo[{i}].Quest'].upper()
            own = info in lines and lines[info]['ParentDIAL'].upper() == dial.upper()
            copy = {**lines[info], 'ParentDIAL': dial.upper(), SHARED: dial.upper()} if info in lines and not own \
                else None
            out.update({hub_key(copy): copy} if copy and quest in quests else {})
    return out


def with_failures(lines: dict, plan: dict) -> dict:
    """Hub `lines` with each challenge line `plan` ({FormID: failure lines}) answers marked ROLLS and followed by a
    copy of each of its failure lines: a line of the challenge's topic and prompt, keyed '<failure> via <challenge
    key>', marked FAILED, passing on the challenge's conditions, then its own.
    See: docs/fork/fo4_pipeline.md#speech-challenges
    """
    out = {}
    for key, rec in lines.items():
        found = plan.get(rec['FormID'].upper(), ())
        out[key] = {**rec, ROLLS: True} if found else rec
        for failure in found:
            copy = {**with_conditions(failure, closed(raws(rec)) + closed(raws(failure))),
                    'ParentDIAL': rec['ParentDIAL'], 'Prompt': rec.get('Prompt', ''), SHARED: key, FAILED: rec}
            out[hub_key(copy)] = copy
    return out


class Conversations:
    """The scenes and scene topics of one FNV quest's conversations; `topics` and `scenes` hold the records."""

    def __init__(self, say, quest: dict, quest_fid: int, form_map: dict, shared: Hub):
        """FNV `quest` (FO4 `quest_fid`) in `say`; steps draw on `shared`'s lines."""
        self.say, self.quest, self.fid, self.form_map = say, quest, quest_fid, form_map
        self.lines = {r['FormID'].upper(): r for r in say.infos.get(quest['FormID'].upper(), [])}
        self.hub, self.topics, self.scenes, self.own, self.labels = shared, [], [], {}, {}
        self.packaged, self.legacy, self.building, self.chats, self.barred = {}, {}, 0, [], {}

    def has_lines(self) -> bool:
        """Whether the quest needs its Speaker and Listener (say.spoken)."""
        return self.say.spoken(self.quest['FormID'])

    def talk(self, prop: str, fid: int, masters: bool = False) -> bool:
        """Build scene `fid` that `prop` (`TES4Talk_<topic>`, `TES4Chat_<topic>`, `TES4Walk_<package>`) starts, if
        the topic has lines in this quest (`masters`: in the build's masters, _masters_lines); the GREETING talk is the
        greeting scene (greeting()), a chat one between two NPCs, a walk-up a chat with the player after its walk."""
        walk = self._walk(prop) if prop.startswith(FALLOUT4_WALK_PREFIX) else ()
        chat = bool(walk) or prop.startswith(FALLOUT4_CHAT_PREFIX)
        topic = walk[0] if walk else prop[len(FALLOUT4_CHAT_PREFIX if chat else FALLOUT4_TALK_PREFIX):].lower()
        if masters:
            infos = self._masters_lines(topic)
        elif topic == 'greeting' and not chat:
            infos = self._greetings()
        elif walk:
            infos = [key for _, key in self.hub.by_topic.get(walk[2], ())
                     if self.hub.lines[key].get('QSTI.Quest', '').upper() == self.quest['FormID'].upper()]
        else:
            infos = [i for i, r in self.lines.items() if self.say.dials[r['ParentDIAL']]['EditorID'].lower() == topic]
            infos = self._speakers_lines(infos, topic) if chat else infos
        step = ('chat', SPEAKER_ALIAS, ('line', tuple(infos)), *walk[1:2]) if chat else ('line', tuple(infos))
        if infos:
            self.labels[step] = prop.lower() if walk else f'{"chat" if chat else "talk"} {topic}'
            (self._chat_quest(topic) if chat and not walk else self).scene(step, fid)
        return bool(infos)

    def _masters_lines(self, topic: str) -> list:
        """The masters' lines of `topic` (EditorID, lower), not GREETING's or an engine's.
        See: docs/fork/fo4_plugin_layout.md#dlc-master-scenes
        """
        return [key for dial, found in self.hub.outside_topics.items() for _, key in found
                if dial != GREETING and dial not in self.say.engine and self.say.dials[dial]['EditorID'].lower() == topic]

    def _speakers_lines(self, infos: list, topic: str) -> list:
        """This quest's lines `infos` of chat `topic`, and every other quest's line of it, one of GREETING or an
        engine topic only if its GetIsID names an actor running such a chat (Packages.chat_speakers); none: [].
        See: docs/fork/fo4_pipeline.md#chat-quests
        """
        packages = getattr(self.say.builder, 'packages', None)
        speakers = packages.chat_speakers(topic) if packages and infos else set()
        dial = self.lines[infos[0]]['ParentDIAL'].upper() if infos else None
        whole = dial != GREETING and dial not in self.say.engine
        return [key for _, key in self.hub.by_topic.get(dial, ()) if whole or key in infos or any(
            c['func'] == 'GetIsID' and c['p1'] in speakers for c in parsed(self.hub.lines[key]))]

    def _chat_quest(self, topic: str) -> 'Conversations':
        """The Conversations building NPC chat `topic` in a quest of its own (noted in `chats`), so its Speaker and
        Listener are its own while another chat of this quest plays; it shares this quest's placed steps and keys.
        See: docs/fork/fo4_pipeline.md#chat-quests
        """
        fid = self.say.builder.new_id(f'QUST chat {self.quest["FormID"]} {topic}')
        child = Conversations(self.say, self.quest, fid, self.form_map, self.hub)
        child.own, child.labels, child.legacy = self.own, self.labels, self.legacy
        child.barred = self.barred
        self.chats.append((fid, f'{self.quest["EditorID"]}_Chat_{topic}', child))
        return child

    def _walk(self, prop: str) -> tuple:
        """(topic EditorID, walk Travel, topic FormID) of a `TES4Walk_<FNV package>` scene: the SayTo package's
        topic, whose Hub lines of this quest it says (its shared infos' copies too), and the Travel to the player
        its Walk phase runs (walk_package).
        See: docs/fork/fo4_pipeline.md#say-to-packages
        """
        packages = self.say.builder.packages
        fnv = packages.walk_packs.get(prop, prop[len(FALLOUT4_WALK_PREFIX):].upper())
        rec = packages.packs[fnv]
        dial, reach = rec['PKDD.Topic'].upper(), int(rec.get('PTDT.Count', 0) or 0) or ACTIVATE_DISTANCE
        return packages.topic_names[dial].lower(), (walk_package(self.say.builder.writer, fnv), reach), dial

    @staticmethod
    def _walk_phase(step: tuple) -> tuple:
        """([phase], [action], {phase: end}) a walk-up `step` (_walk) opens its scene with: its speaker walks until
        within the SayTo's distance of the player (vanilla's approach phases end on GetDistance).
        See: docs/fork/fo4_pipeline.md#say-to-packages
        """
        if step[0] != 'chat' or len(step) < 4:
            return [], [], {}
        package, reach = step[3]
        return ['Walk'], [R.pack_package_action(1, SPEAKER_ALIAS, package)], {'Walk': R.near_player(SPEAKER_ALIAS, reach)}

    def _greetings(self) -> list:
        """The Hub's GREETING lines, in the order FNV reads them."""
        return [i for _, i in self.hub.by_topic.get(GREETING, ())]

    def _placed(self, step: tuple) -> dict:
        """The placed steps holding `step`: a chat's or talk's own, else the build's."""
        return self.own if step[0] == 'chat' or step in self.labels else self.hub.placed

    def scene(self, step: tuple, fid: int = 0) -> tuple:
        """(scene, phase name, phase index) where `step` plays: ('line', FNV lines) said first passing, or
        ('menu', FNV topics).

        A scene starts at `step` and runs on, a phase per step, while every line of a step leads to the
        same next step not yet placed and not _starts_own; a menu ends it. A loop back to the step repeats it;
        one to an earlier step ends the scene (_line). All are placed before a line is made. A step any quest
        reaches is in Hub.home, a master's in the master (_theirs).
        See: docs/fork/fo4_pipeline.md#scene-loops
        """
        shared = self._placed(step) is self.hub.placed
        if shared and self.hub.home not in (None, self):
            return self.hub.home.scene(step)
        if step in self._placed(step) or self._theirs(step):
            return self._placed(step)[step]
        fid, first = fid or self._owned('SCEN', step), step
        owner = 'Shared' if shared else self.quest['EditorID']
        edid, (phases, actions, ends) = f'FNV_{owner}_Scene{len(self._placed(step))}', self._walk_phase(step)
        locked, outer, self.building, run = False, self.building, fid, []
        self.hub.scene_quests[fid] = self.fid
        while step is not None and step not in self._placed(step):
            self._placed(step)[step] = (fid, f'Phase{len(phases)}', len(phases))
            phases.append(f'Phase{len(phases)}')
            nxt = None if step[0] == 'menu' else self._joined(step)
            loops = nxt == step
            continues = loops or (nxt not in (None, MIXED) and nxt not in self._placed(nxt) and not self._starts_own(nxt))
            run.append((step, (len(phases), len(phases) - 1), edid, nxt if continues else None, loops))
            locked |= step[0] == 'menu' and not self._leaves(step)
            step = nxt if continues and not loops else None
        actions += [self._action(*step) for step in run]
        self.building = outer
        listener = LISTENER_ALIAS if first[0] == 'chat' else None
        self.scenes.append(R.pack_scen(fid, edid, self.fid, SPEAKER_ALIAS, actions, 0, tuple(phases),
                                       R.SCENE_NO_EXIT if locked else 0, listener, scene_vmad(len(phases)), ends))
        return self._placed(first)[first]

    def _starts_own(self, step: tuple) -> bool:
        """Whether `step` (a chat's inner step) is the topic list, a join or a master's.
        See: docs/fork/fo4_pipeline.md#scene-joins
        """
        inner = step[2][:2] if step[0] == 'chat' else step
        return inner == ('menu', self.hub.topics) or inner in self.hub.joins or self._master_place(step) is not None

    def _master_place(self, step: tuple) -> 'tuple | None':
        """Where a master plays `step` (MasterTalk.place); None when none does."""
        return self.hub.masters.place(self._key(step)) if self.hub.masters else None

    def _theirs(self, step: tuple) -> 'tuple | None':
        """_master_place(), placed, the plugin's lines of `step` added to the master's topic; None: no master's.
        See: docs/fork/fo4_plugin_layout.md#mod-edits
        """
        place = self._master_place(step)
        if place is None:
            return None
        self._placed(step)[step], self.hub.scene_quests[place[0]] = place, self.hub.masters.quest(place[0])
        nexts = [self._next(r, _chat_alias(step)) for r in self._members(step)] if step[0] != 'menu' else []
        runs_on = next((n for n in nexts if n is not None and self._follows(place, n)), None)
        self._action(step, (1, place[2]), f'FNV_Scene{place[0] & 0xFFFFFF:06X}', runs_on)
        return place

    def _follows(self, place: tuple, step: tuple) -> bool:
        """Whether a master plays `step` in the phase after `place`."""
        after = self._master_place(step)
        return after is not None and (after[0], after[2]) == (place[0], place[2] + 1)

    def leads(self, rec: dict, topic: int) -> tuple:
        """(INFO flags, (scene, phase name, phase index) or None) of what follows FNV line `rec` of a player
        conversation, said in masters' `topic`: the end, the next phase of the topic's scene, or another scene.
        """
        nxt, here = self._next(rec), self.hub.masters.scenes[0].get(topic)
        if nxt is None:
            return R.INFO_END_SCENE, None
        if here and self._follows(here, nxt):
            return 0, None
        return R.INFO_START_ON_END, self.scene(nxt)

    def _whole(self, step: tuple) -> bool:
        """Whether `step` says the masters' lines too: none of them plays it, and it is no chat of a quest the plugin
        adds, whose follow-up to a topic everyone shares (GOODBYE) would take every master's line of it (Hub.home's
        chats are of the masters' lines, _masters_lines).
        See: docs/fork/fo4_pipeline.md#actor-dialogue-own-lines
        """
        if self.hub.masters is None or not self.hub.outside or self._master_place(step) is not None:
            return False
        home = self.hub.home
        return (step[0] != 'chat' or home is not None and self.quest is home.quest
                or not self.say.builder.ids.is_own(int(self.quest['FormID'], 16)))

    def _key(self, step: tuple) -> str:
        """The FormID key of `step`, from what FNV authored: the topic list's; a labelled talk's or a chat's under
        this quest; else the step itself (its lines or Choices), the same in whichever quest builds it.
        See: docs/fork/fo4_pipeline.md#npcs
        """
        if step[0] == 'menu' and step[1] == self.hub.topics:
            return 'menu hub'
        if step in self.labels or step[0] == 'chat':
            return f'{self.quest["FormID"]} {self.labels.get(step, repr(step))}'
        return repr(step)

    def _owned(self, kind: str, step: tuple) -> int:
        """The FormID of `step`'s `kind` record (SCEN, DIAL), keyed by _key(); a step relabelled keeps the id its
        old key gave (`legacy`).
        See: docs/fork/fo4_pipeline.md#formid-ledger
        """
        key = f'{kind} {self._key(step)}'
        if step not in self.legacy:
            return self.say.builder.new_id(key)
        return self.say.builder.new_id(f'{kind} {self.quest["FormID"]} {self.legacy[step]}', key=key)

    def _members(self, step: tuple, whole: bool = False) -> list:
        """The FNV lines of `step` (a split line's first part): its lines, every line of its menu's topics, or
        a split line's later part (marked BACK with a menu it names); a chat step's are its inner step's, those
        that may not follow what was said (_after) left out. `whole` adds the masters' lines the build does not
        write (Hub.outside)."""
        if step[0] == 'chat':
            barred = self.barred.get(step, ())
            return [rec for rec in self._members(step[2], whole) if hub_key(rec) not in barred]
        lines = collections.ChainMap(self.hub.lines, self.hub.outside) if whole else self.hub.lines
        topics = (self.hub.by_topic, self.hub.outside_topics) if whole else (self.hub.by_topic,)
        if step[0] == 'part':
            return [{**part(lines[i], step[2]), **{BACK: menu for menu in step[3:]}} for i in step[1:2] if i in lines]
        if step[0] == 'line':
            return [part(lines[i], 1) for i in step[1] if i in lines]
        return [part(lines[i], 1) for _, i in heapq.merge(*(found.get(d, ()) for found in topics for d in step[1]))]

    def _next(self, rec: dict, alias: 'int | None' = None, menu: 'tuple | None' = None):
        """The step after FNV line `rec` (an answer of `menu`): a split line's next part; its Follow Ups or
        Choices; after a line with neither the Hub's topic list (FNV lists the topics again), or for a failure copy
        the menu it goes back to (_goes_back); None after a Goodbye.

        Said by `alias` in a chat, the step is a chat step: the next part and Follow Ups by the same actor, Choices
        (_after) by the other unless it names itself next (Next Speaker Self); None after neither.
        """
        back = self._goes_back(rec, menu) if alias is None else None
        if rec.get(PART, 1) < rec.get(PARTS, 1):
            own = (back,) if back and back != self.hub.first_menus.get(rec['ParentDIAL'].upper()) else ()
            nxt = 'part', hub_key(rec), rec[PART] + 1, *own
            return nxt if alias is None else ('chat', alias, nxt)
        nxt = _next(rec)
        if alias is not None and nxt is not None:
            same = nxt[0] == 'line' or int(rec.get('DATA.NextSpeaker', 0) or 0) == NEXT_SELF
            step = 'chat', alias if same else _other(alias), nxt
            return step if nxt[0] == 'line' else self._after(step, rec['ParentDIAL'].upper())
        if alias is not None:
            return None
        if back or nxt is not None:
            return back or nxt
        return None if int(rec.get('DATA.Flags', 0) or 0) & GOODBYE else self._topic_list()

    def _topic_list(self) -> 'tuple | None':
        """The Hub's topic list as a step; None when no plugin has one."""
        step = 'menu', self.hub.topics
        return step if self.hub.topics or self._master_place(step) else None

    def _after(self, step: tuple, said: str) -> 'tuple | None':
        """Chat menu `step` said after a line of FNV topic `said`, without the lines that may not follow it
        (`barred`): the step itself for the first lines left out of it, one naming `said` too for others. None when no
        line may follow.
        See: docs/fork/fo4_pipeline.md#chat-follows
        """
        lines = self._members(step[2], True)
        barred = frozenset(hub_key(rec) for rec in lines if not follows(rec, said))
        if len(barred) == len(lines):
            return None
        if self.barred.setdefault(step, barred) != barred:
            step = (*step[:2], (*step[2], said))
            self.barred[step] = barred
        return step

    def _goes_back(self, rec: dict, menu: 'tuple | None') -> 'tuple | None':
        """The menu failure copy `rec` goes back to after it, when it has no Follow Ups, Choices or Goodbye:
        `menu` (the one offering its challenge), its BACK, else its topic's first menu (FO3 shows the menu the
        challenge was chosen from); None for any other line.
        See: docs/reference/fallout_dialogue_checks.md#after-the-roll
        """
        if not rec.get(FAILED) or _next(rec) is not None or int(rec.get('DATA.Flags', 0) or 0) & GOODBYE:
            return None
        return menu or rec.get(BACK) or self.hub.first_menus.get(rec['ParentDIAL'].upper())

    def _leaves(self, step: tuple) -> bool:
        """Whether menu `step` offers `[Leave]` (FNV's Tab): the topic list does, and a Choices menu whose
        conversation can never end (no step reached from it ends or returns to the topic list: Victor's loop);
        any other keeps the player in (SCENE_NO_EXIT), so leaving cannot strand a quest. Judged on the whole
        conversation, the masters' lines included.
        See: docs/fork/fo4_spikes.md#spike-2-vcg01
        """
        if step[1] == self.hub.topics:
            return True
        seen, todo = {step}, [step]
        while todo:
            here = todo.pop()
            for rec in self._members(here, True):
                nxt = self._next(rec, _chat_alias(here), here if here[0] == 'menu' else None)
                if nxt is None or nxt == ('menu', self.hub.topics):
                    return False
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
        return True

    def _joined(self, step: tuple):
        """The step all of `step`'s lines lead to: None if they end, MIXED if they differ; a chat's lines that end
        it (End Scene) leave the others' step.
        See: docs/fork/fo4_pipeline.md#scene-loops
        """
        nexts = {self._next(r, _chat_alias(step)) for r in self._members(step, self._whole(step))}
        if step[0] == 'chat' and len(nexts) > 1:
            nexts.discard(None)
        return nexts.pop() if len(nexts) == 1 else (MIXED if nexts else None)

    def _action(self, step: tuple, place: tuple, edid: str, runs_on: 'tuple | None', looping: bool = False) -> bytes:
        """The scene action playing `step` at `place` (index, phase); its lines leading to `runs_on` go on to the next
        phase; a line step said again and again when `looping`."""
        name = f'{edid}_{place[1]}'
        if step[0] == 'menu':
            return self._menu(step, place, name)
        alias, owner, topic = _chat_alias(step), self._key(step), self._owned('DIAL', step)
        members = self._members(step, self._whole(step))
        lines = self._in_order(topic, owner, [(r, self._line(r, runs_on, alias, owner)) for r in members])
        lines += self._way_on(step, runs_on, lines)
        self.topics.append(pack_topic(R.pack_dial(topic, name, self.fid, R.TOPIC_SCENE, len(lines)), topic, lines))
        if alias is None:
            return R.pack_dialogue_action(place[0], SPEAKER_ALIAS, topic, place[1], looping=looping)
        return R.pack_dialogue_action(place[0], alias, topic, place[1], _other(alias), looping)

    def _in_order(self, topic: int, place: str, made: list) -> list:
        """The INFOs of `made` [(FNV line, INFO or b'')] said at `place` in `topic`, each among its master's lines where
        FNV reads it (LineOrder.joined), a force greet's first.
        See: docs/fork/fo4_pipeline.md#line-order
        """
        first, rank = {key for at, key in self.packaged if at == place}, self.say.order.rank
        ranked = [(FIRST if hub_key(rec) in first else rank(rec), info) for rec, info in made]
        theirs = ((f'{line_key(self.hub.outside[key])} at {place}', at)
                  for dial in {rec['ParentDIAL'].upper() for rec, _ in made}
                  for at, key in self.hub.outside_topics.get(dial, ()))
        return self.say.order.joined(topic, ranked, theirs)

    def _way_on(self, step: tuple, runs_on: 'tuple | None', lines: list) -> list:
        """The silent line said when none of the `lines` of a player conversation's Follow Ups `step` passes, going on
        as FNV does: to the Choices beside them (Hub.beside), the topic list, or the end. [] for another step, or one
        a master plays. Without it the scene waits for ever. A greeting gets _nothing_to_say.
        See: docs/fork/fo4_pipeline.md#way-on
        """
        if self.labels.get(step) in GREETING_STEPS:
            return self._nothing_to_say(step, lines)
        if step[0] != 'line' or step in self.labels or self._master_place(step) is not None:
            return []
        nxt, fid = self.hub.beside.get(step) or self._topic_list(), self.say.builder.new_id(f'INFO way on {self._key(step)}')
        self.say.ways_on.append((fid, [struct.unpack_from('<I', line, 12)[0] for line in lines]))
        on = self._runs_on(nxt, runs_on) is not None
        flags, (scene, phase, *index), forced = (0, (0, ''), None) if on else self._onward(nxt)
        return [R.pack_info(fid, flags, (R.SILENT_LINE,), scene=scene, phase=phase, phase_index=index[0] if index else 0,
                            notes='FNV no Follow Up passes', forced_alias=forced, vmad=CHOICE_VMAD)]

    def _nothing_to_say(self, step: tuple, lines: list) -> list:
        """The silent line ending greeting `step` when none of the plugin's `lines` passes for a talking activator of
        its own, as FO3/FNV open no talk then; [] without any.
        See: docs/fork/fo4_pipeline.md#talker-default
        """
        builder = self.say.builder
        talkers = getattr(builder, 'talkers', None)
        if not talkers or not talkers.made:
            return []
        bases = sorted(made[0] for made in talkers.made.values())
        spoken = [line for line in lines if opener_forms(line[24:]) & {*bases, *talkers.lists.values()}]
        fid = builder.new_id(f'INFO talkers {plugin_stem(builder.export_dir)} {self._key(step)}')
        self.say.ways_on.append((fid, [struct.unpack_from('<I', line, 12)[0] for line in spoken]))
        return [R.pack_info(fid, R.INFO_END_SCENE, (R.SILENT_LINE,), _any([(IS_ID, base) for base in bases]),
                            notes='FNV no greeting passes', vmad=CHOICE_VMAD)]

    def _menu(self, step: tuple, place: tuple, name: str) -> bytes:
        """The Player Dialogue action of menu `step` at `place`: an option per FNV topic it offers (_choice), then
        [Leave] when _leaves(), in one player topic beside an empty NPC one (F3NV.dll answers from the links); a
        master's menu takes each where FNV lists it.
        See: docs/fork/fo4_dialogue_menu_plan.md#converter, docs/fork/fo4_pipeline.md#line-order
        """
        owner, take, hub = self._key(step), self.say.builder.new_id, step[1] == self.hub.topics
        rank = self.say.order.topic_rank if hub else lambda dial: (step[1].index(dial),)
        options = [(rank(dial), self._choice(dial, step)) for dial in step[1]]
        if self._leaves(step):
            self.say.builder.counts['[Leave] on a never-ending Choices menu'] += not hub
            options.append((LAST, self._option(take(f'INFO leave {owner}'), LEAVE, b'', self._exit())))
        player, npc = take(f'DIAL {owner} options'), take(f'DIAL {owner} answers')
        options = self.say.order.joined(player, options, ((f'INFO option {owner} {dial}', rank(dial)) for dial in (
            self.hub.outside_topics if hub else step[1])))
        self.topics += [pack_topic(R.pack_dial(player, f'{name}_P', self.fid, R.TOPIC_SCENE, len(options)), player,
                                   options),
                        pack_topic(R.pack_dial(npc, f'{name}_N', self.fid, R.TOPIC_SCENE, 0), npc, [])]
        self.say.builder.counts['menu options'] += len(options)
        return R.pack_player_dialogue(place[0], SPEAKER_ALIAS, (player,), (npc,), place[1])

    def _option(self, fid: int, text: str, conditions: bytes, answer: int) -> bytes:
        """Option INFO `fid` showing `text`, linked to `answer` (a master links its own)."""
        theirs = self.hub.masters is not None and max(fid, answer) >> 24 < self.say.builder.writer.own_index
        self.say.links += [] if theirs else [(fid, answer)]
        return R.pack_info(fid, 0, (text,), conditions, prompt=text, vmad=CHOICE_VMAD)

    def _choice(self, dial: str, menu: tuple) -> bytes:
        """The option of FNV topic `dial` in `menu`: its first line's prompt, shown while the topic is known
        (_gate); F3NV.dll lists it while one of its answers passes. b'' when none converts (_unanswered)."""
        lines = self._members(('menu', (dial,)), self.hub.masters is not None)
        answer = self._answers(dial, menu) if lines else 0
        if not answer:
            self._unanswered(dial)
            return b''
        text = self._prompt(lines[0], dial)
        tags = (self.say.tags.of(checked(rec)) for rec in lines if self._prompt(rec, dial) == text)
        label = tagged(text, next((tag for tag in tags if tag), None))
        option = self.say.builder.new_id(f'INFO option {self._key(menu)} {dial}')
        return self._option(option, label, self._gate(dial), answer)

    def _prompt(self, rec: dict, dial: str) -> str:
        """FNV line `rec`'s prompt: its own, else its topic `dial`'s name."""
        return rec.get('Prompt') or self.say.dials.get(dial, {}).get('FULL', '')

    def _answers(self, dial: str, menu: 'tuple | None' = None) -> int:
        """FNV topic `dial`'s answer topic in `menu`, made once for the build: the Hub's lines of it in their order,
        each keyed by the line alone and leading where it leads (_answer); 0 when none of them converts. A menu
        other than the topic's first whose failure copies go back to it gets its own, keyed by it too. A topic a
        master answers is the master's, given the plugin's lines; one none does says the masters' lines too.
        See: docs/fork/fo4_dialogue_menu_plan.md#converter
        """
        theirs = self.hub.masters.topic(f'answer {dial}') if self.hub.masters else None
        members = self._members(('menu', (dial,)), self.hub.masters is not None and theirs is None)
        own = menu not in (None, self.hub.first_menus.get(dial, menu)) and any(
            self._goes_back(rec, menu) for rec in members)
        slot, start = ((dial, menu), f' from {self._key(menu)}') if own else (dial, '')
        if slot in self.hub.answers:
            return self.hub.answers[slot]
        lines = [rec for rec in members if conditions_of(rec, self.form_map, self.say.script_vars) is not None
                 or self.say.left_out(rec, self.form_map)]
        fid = self.hub.answers[slot] = self.say.builder.new_id(f'DIAL answer {dial}{start}') if lines else (
            theirs or 0)
        self.say.answers[fid] = dial
        infos = self._in_order(fid, f'answer{start}', [(rec, self._answer(rec, dial, menu, start)) for rec in lines])
        edid = f'FNV_Answer_{self.say.dials.get(dial, {}).get("EditorID") or dial}'
        edid += f'_{sum(isinstance(k, tuple) and k[0] == dial for k in self.hub.answers)}' if own else ''
        if lines:
            self.topics.append(pack_topic(R.pack_dial(fid, edid, self.fid, R.TOPIC_SCENE, len(infos)), fid, infos))
        return fid

    def _answer(self, rec: dict, dial: str, menu: 'tuple | None', start: str) -> bytes:
        """FNV line `rec` of topic `dial` as its answer in `menu`, its prompt led by its KNAM tag, with what saying
        it counts (speech_checks.helpers); a numbered tag's check goes to say.checks. Keyed by the line and `start`,
        a line the plugin moved here (say.moved) by the topic too, as its master's own is another topic's answer."""
        moved = rec['FormID'].upper() in self.say.moved and not rec.get(SHARED)
        place = f'answer {dial}{start}' if moved else f'answer{start}'
        tag = self.say.tags.of(checked(rec))
        info = self._line(rec, None, place=place, prompt=tagged(self._prompt(rec, dial), tag),
                          helpers=helpers(self.say.builder, rec, tag, self.form_map), menu=menu)
        if info:
            self.say.checks += check_rows(struct.unpack_from('<I', info, 12)[0], rec, tag, self.form_map,
                                          self.say.builder.scripts)
        return info

    def _exit(self) -> int:
        """The answer topic ending the talk ([Leave], FNV's Tab), made once: the Hub's GOODBYE lines in Hub order (FNV
        has the speaker say one, its result run, as the player leaves), then one silent line; each ends the scene.
        See: docs/fork/fo4_pipeline.md#leave-goodbye
        """
        if LEAVE not in self.hub.answers:
            take = self.say.builder.new_id
            fid, line = take('DIAL answer leave'), take('INFO answer leave')
            self.say.silent.append((line, False))
            infos = self._in_order(fid, 'leave', [
                (rec, self.say.info(rec, self.form_map, flags=R.INFO_END_SCENE, owner=self.fid,
                                    extra=self._running(rec), place='leave'))
                for rec in self._members(('menu', (GOODBYE_TOPIC,)))])
            infos.append(R.pack_info(line, R.INFO_END_SCENE, (R.SILENT_LINE,), notes='FNV Tab exit', vmad=CHOICE_VMAD))
            self.topics.append(pack_topic(R.pack_dial(fid, 'FNV_Answer_Leave', self.fid, R.TOPIC_SCENE, len(infos)),
                                          fid, infos))
            self.say.builder.counts['[Leave] GOODBYE lines'] += len(infos) - 1
            self.hub.answers[LEAVE] = fid
        return self.hub.answers[LEAVE]

    def _unanswered(self, dial: str) -> None:
        """Record FNV topic `dial` left with no option: when FNV never answers it either (no line anywhere), only a
        count; else a CHOICE_UNANSWERED entry with its cause (`not built`: its lines' quests are not in the build;
        `condition`: no line converts, see their LINE_LEFT_OUT entries).
        See: docs/fork/fo4_plan_dialogue_reach.md#framework
        """
        counts, has = self.say.builder.counts, bool(self.hub.by_topic.get(dial))
        if not has and dial not in self.hub.authored:
            counts['choice FNV never answers (no line)'] += 1
            return
        counts['choice without a line in the quest'] += 1
        self.say.builder.readiness.add(CHOICE_UNANSWERED, self.quest['FormID'],
                                       f'{self.say.dials[dial].get("EditorID", dial)} ({dial}): '
                                       f'{"condition" if has else "not built"}')

    def speakers(self, members: list, run_on: int = R.RUN_TARGET) -> bytes:
        """One OR-group of the lines' speakers (GetIsID), run on `run_on` (the player line's target); b'' when a
        line has none (anyone may answer). A line whose speaker is not built is left out with its speaker."""
        tests = []
        for rec in members:
            found = [c['p1'] for c in parsed(rec) if c['func'] == SPEAKER_TEST and c['value'] == 1.0
                     and not c['op_flags'] & 0xE0]
            if not found:
                return b''
            if found[0] in self.form_map and self.form_map[found[0]] not in tests:
                tests.append(self.form_map[found[0]])
        return b''.join(R.pack_ctda(OR if i < len(tests) - 1 else 0, 1.0, IS_ID, npc, run_on=run_on)
                        for i, npc in enumerate(tests))

    def _hub_quest(self, rec: dict) -> int:
        """FO4 quest of FNV line `rec` if a Hub quest other than this one, else 0."""
        quest = rec.get('QSTI.Quest', '').upper()
        return self.hub.quests[quest][0] if quest != self.quest['FormID'].upper() and quest in self.hub.quests else 0

    def _running(self, rec: dict) -> bytes:
        """GetQuestRunning on `rec`'s Hub quest, if not this one and its first PART.
        See: docs/fork/fo4_pipeline.md#line-stops-its-quest
        """
        quest = self._hub_quest(rec) if rec.get(PART, 1) == 1 else 0
        return R.pack_ctda(0, 1.0, QUEST_RUNNING, quest) if quest else b''

    def _gate(self, dial: str) -> bytes:
        """GetGlobalValue of the global FNV topic `dial`'s AddTopic sets, when it is gated."""
        return R.pack_ctda(0, 1.0, GLOBAL_VALUE, self.hub.gates[dial]) if dial in self.hub.gates else b''

    def _line(self, rec: dict, runs_on: 'tuple | None', alias: 'int | None' = None, place: str = '', prompt: str = '',
              helpers: tuple = (), menu: 'tuple | None' = None) -> bytes:
        """FNV line `rec` as the speaker's INFO (said by chat `alias`, its Target tests on the other actor) at
        `place` (its step): the scene runs on (to `runs_on`), or it starts what follows once said, or ends. An
        answer (`prompt`, played from `menu`) always starts what follows, its speaker forced into the Speaker
        alias, as is a line starting another quest's scene. `helpers` are more scripts on it."""
        extra, target = self._running(rec), None if alias is None else _other(alias)
        package = self.packaged.get((place, hub_key(rec)))
        extra += R.pack_ctda(0, 1.0, CURRENT_PACKAGE, package) if package else b''
        said = {'extra': extra, 'target': target, 'owner': self.fid, 'place': place, 'prompt': prompt,
                'helpers': helpers}
        nxt = self._next(rec, alias, menu)
        on = self._runs_on(nxt, runs_on)
        if on is not None:
            return self.say.info(rec, self.form_map, **on, **said)
        flags, scene, forced = self._onward(nxt, alias, prompt)
        return self.say.info(rec, self.form_map, scene=scene, flags=flags, forced=forced, **said)

    def _onward(self, step: 'tuple | None', alias: 'int | None' = None, prompt: str = '') -> tuple:
        """(INFO flags, scene place started, alias its speaker is forced into) of a line (_line) leaving its scene for
        `step`: the end for None or a way back."""
        if step is None or (not prompt and self._back(step)):
            return R.INFO_END_SCENE, (0, ''), None
        scene = self.scene(step)
        moves = alias is None and (prompt or self.hub.scene_quests.get(scene[0]) != self.fid)
        return R.INFO_START_ON_END, scene, SPEAKER_ALIAS if moves else None

    def _runs_on(self, step: 'tuple | None', runs_on: 'tuple | None') -> 'dict | None':
        """What a line leading to `step` is given when its scene runs on, else None."""
        return {} if step is not None and step == runs_on else None

    def _back(self, step: tuple) -> bool:
        """Whether non-menu `step` is already a phase of the scene being built.
        See: docs/fork/fo4_pipeline.md#scene-loops
        """
        return step[0] != 'menu' and self._placed(step).get(step, (None,))[0] == self.building

    def greeting(self, greets: list, topics: 'dict | None' = None, greet_list: int = 0,
                 home: 'tuple | None' = None) -> bytes:
        """The Greeting topic (b'' with no lines or speakers) of quest `home` (FormID, key, EditorID, forms a
        master's opener names; default this one) whose silent line starts the GREETING scene on activation or force
        greets `greets`. The scene's lines: the topics force greets name (`topics`, {FNV topic: FO4 package}), each while
        its package runs (`packaged`, this step's alone), then _greetings(). The silent line needs a speaker the lines
        name or a talker in its talking-as list.
        See: docs/fork/fo4_pipeline.md#greeting-scene
        """
        quest, key, edid, skip = home or (self.fid, self.quest['FormID'], self.quest['EditorID'], frozenset())
        greeted = {i: (topics or {})[r['ParentDIAL'].upper()] for i, r in self.hub.lines.items()
                   if r['ParentDIAL'].upper() in (topics or {})}
        infos = list(greeted) + self._greetings()
        if not infos:
            return b''
        step = ('line', tuple(infos))
        if step not in self.labels:
            self.labels[step], self.legacy[step] = 'greeting', repr(step)
        self.packaged = {(self._key(step), i): package for i, package in greeted.items()}
        scene, phase, index = self.scene(step)
        self.hub.greeting = 0 if index else scene
        named = {c['p1'] for i in infos for c in parsed(self.hub.lines[i]) if c['func'] == SPEAKER_TEST}
        speakers = sorted({self.form_map[p] for p in named if p in self.form_map} - skip)
        talkers = sorted({self.form_map[(C.TALKING_AS, p)] for p in named if (C.TALKING_AS, p) in self.form_map} - skip)
        if not speakers + talkers:
            return b''
        opened = _any([(PLAYER_ACTIVATED, 0)] + [(CURRENT_PACKAGE, p) for p in greets]) + _unscened(greets)
        opened += _any([(IS_ID, npc) for npc in speakers] + [(IN_LIST, flst) for flst in talkers])
        greet = self.say.builder.new_id(f'INFO greeting {key}')
        self.say.silent.append((greet, False))
        if index:
            line = R.pack_info(greet, 0, (R.SILENT_LINE,), opened, scene=scene, phase=phase, phase_index=index,
                               notes='FNV GREETING', forced_alias=SPEAKER_ALIAS)
        else:
            self.say.builder.scripts.used.append(GREETING_SCRIPT)
            line = R.pack_info(greet, 0, (R.SILENT_LINE,), opened, notes='FNV GREETING',
                               vmad=object_scripts([(GREETING_SCRIPT, {'Greeting': scene, 'ScriptPackages': quest_id(self.say.builder), 'Greets': greet_list}, {})]))
        fid = self.say.builder.new_id(f'DIAL greeting {key}')
        return pack_topic(R.pack_dial(fid, f'FNV_{edid}_Greeting', quest, R.TOPIC_GREETING, 1), fid, [line])

    def list_topics(self) -> None:
        """Add the Hub's topics to the topic list a master plays, though no line of the plugin leads back to it.
        See: docs/fork/fo4_plugin_layout.md#mod-topic-list
        """
        step = ('menu', self.hub.topics)
        if self.hub.topics and self._master_place(step):
            self.scene(step)

    def player_hello(self) -> None:
        """A Hello topic whose one line, said by the player, is SILENT_LINE: it outranks vanilla's player hellos.
        See: docs/fork/fo4_spikes.md#silent-line
        """
        take, key = self.say.builder.new_id, self.quest['FormID']
        hello = take(f'INFO player hello {key}')
        self.say.silent.append((hello, True))
        line = R.pack_info(hello, 0, (R.SILENT_LINE,), _any([(IS_ID, PLAYER_BASE)]), notes='FNV silent player hello')
        fid = take(f'DIAL player hello {key}')
        dial = R.pack_dial(fid, f'FNV_{self.quest["EditorID"]}_PlayerHello', self.fid, R.TOPIC_PLAYER_HELLO, 1)
        self.topics.append(pack_topic(dial, fid, [line]))


def part(rec: dict, number: int) -> dict:
    """FNV line `rec` as part `number` of its split (one response, PART and PARTS set); `rec` itself when it is
    not split (one response, or no result script)."""
    count = int(rec.get('ResponseCount', 0) or 0)
    if count < 2 or not ((rec.get('ResultScript') or '').strip() or (rec.get('ResultScriptEnd') or '').strip()):
        return rec
    prefix = f'Response[{number - 1}].'
    out = {k: v for k, v in rec.items() if not k.startswith('Response[')}
    out.update({'Response[0].' + k[len(prefix):]: v for k, v in rec.items() if k.startswith(prefix)})
    return {**out, 'ResponseCount': '1', PART: number, PARTS: count}


def _next(rec: dict):
    """The step after FNV line `rec`: ('line', Follow Ups) or ('menu', Choices), each topic once (a topic listed
    twice is offered once); None after a Goodbye or neither."""
    follow, choices = list(dict.fromkeys(fids(rec, 'FollowUp'))), list(dict.fromkeys(fids(rec, 'Choice')))
    if int(rec.get('DATA.Flags', 0)) & GOODBYE or not (follow or choices):
        return None
    return ('line', tuple(follow)) if follow else ('menu', tuple(choices))


def _other(alias: int) -> int:
    """The other actor's alias of a chat (Speaker and Listener)."""
    return LISTENER_ALIAS if alias == SPEAKER_ALIAS else SPEAKER_ALIAS


def _chat_alias(step: tuple) -> 'int | None':
    """The alias saying chat step `step`; None for a player conversation's."""
    return step[1] if step[0] == 'chat' else None


def or_groups(rec: dict) -> list:
    """FNV line `rec`'s condition OR-groups, each a tuple of raw hex."""
    out, cur = [], []
    for raw in raws(rec):
        cur.append(raw)
        if not int(raw[:2], 16) & OR:
            out.append(tuple(cur))
            cur = []
    return out + [tuple(cur)] if cur else out


def _any(tests: list) -> bytes:
    """One OR-group of `tests` [(FO4 function, param 1)], each == 1 on the subject."""
    return b''.join(R.pack_ctda(OR if i < len(tests) - 1 else 0, 1.0, func, p1) for i, (func, p1) in enumerate(tests))


def _unscened(greets: list) -> bytes:
    """With force greets `greets`: the OR-group "player activated, or the speaker in no scene", so a force greet waits
    for its actor's scene (a talk) to end, as FO3/FNV's waits for its conversation; b'' without.
    See: docs/fork/fo4_pipeline.md#greeting-waits
    """
    if not greets:
        return b''
    return R.pack_ctda(OR, 1.0, PLAYER_ACTIVATED, 0) + R.pack_ctda(0, 0.0, IN_SCENE, 0)


def opener_forms(body: bytes) -> frozenset:
    """The forms built INFO `body`'s GetIsID and IsInList name."""
    tests = [struct.unpack_from('<H2xI', data, 8) for tag, data in subrecords(body) if tag == b'CTDA']
    return frozenset(p1 for func, p1 in tests if func in (IS_ID, IN_LIST))
