"""FNV's random NPC-to-NPC conversations as Fallout 4 Actor Dialogue (ADIA) quests, for the cell spike.

FNV starts one when an NPC greets another with a HELLO line (Link From blank)
offering Choices: the other NPC answers from those topics, even when the HELLO
is a Goodbye line. Fallout 4's Story Manager runs such chats as ADIA event
quests (297 in Fallout4.esm, e.g. ConvDiamondCityGenericNPC03). Each such HELLO
line of the cell quests becomes one: its Speaker alias takes the event's first
actor, who starts the talk, on the line's condition groups that test no
Target, and its Listener the second, on those testing only the Target (as
Subject tests) plus the answers' named speakers; its one scene (Chat) begins on
quest start and stops the quest at its end. One Story Manager quest node after
Fallout4.esm's last Actor Dialogue child starts the first quest that can, each
waiting a day before it runs again, as vanilla's conversations.

See: docs/fork/fo4_pipeline.md#actor-dialogue
"""

import dataclasses

from fo4_import.base.source import plugin_stem
from fo4_import.base.support_records import NUM_QUESTS_TO_RUN, pack_event_alias, pack_event_quest, pack_story_node
from fo4_import.base.writer import pack_quest
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.conversation import GOODBYE, IS_ID, PLAYER_BASE, Conversations, Hub, or_groups
from fo4_import.spike.dialogue_trace import scene_vmad
from fo4_import.spike.quest import LISTENER_ALIAS, SPEAKER_ALIAS
from fo4_import.spike.say_once import STAGE_DONE
from fo4_import.spike.say_topics import ENGINE_TOPICS, HELLO, conditions_of, fids, follows, with_conditions
from fo4_import.spike.standings import last_child

#: The own_formid site of a plugin's node beside its master's.
SITE = 'FNV actor dialogue'
#: The Story Manager's Actor Dialogue event, and its members: the NPC who starts the talk and the one talked to.
ADIA, STARTER, OTHER = b'ADIA', b'R1', b'R2'
#: Fallout4.esm's Actor Dialogue event node, whose last child our quest node follows.
EVENT_NODE = 0x021E65
#: SCEN FNAM Begin on Quest Start and Stop Quest on End, as ConvDiamondCityGenericNPC03Scene's.
QUEST_SCENE = 0x03
#: Raw RNAM of vanilla's conversation quests (DmndGenericNPCConversations): 24 game hours before one runs again.
RESET = 576.0
#: An alias test the player fails: an FNV chat's speaker and answerer are NPCs.
NOT_PLAYER = R.pack_ctda(0, 0.0, IS_ID, PLAYER_BASE)


def chat_lines(shared: Hub) -> dict:
    """{FNV HELLO line: its chat opening} for the Hub's HELLO lines with Link From blank offering Choices into
    non-engine topics with lines: the opening keeps only those Choices and drops the Goodbye flag."""
    out = {}
    for _, line in shared.by_topic.get(HELLO, ()):
        rec = shared.lines[line]
        kept = [c for c in fids(rec, 'Choice') if c not in ENGINE_TOPICS and c in shared.by_topic]
        if kept and not int(rec.get('LinkFromCount', 0) or 0):
            out[line] = opening(rec, kept)
    return out


def opening(rec: dict, kept: list) -> dict:
    """FNV line `rec` with Choices `kept` and no Goodbye flag."""
    out = {k: v for k, v in rec.items() if not k.startswith('Choice')}
    out.update({f'Choice[{i}]': c for i, c in enumerate(kept)}, ChoiceCount=str(len(kept)))
    return {**out, 'DATA.Flags': str(int(rec.get('DATA.Flags', 0) or 0) & ~GOODBYE)}


def sides(rec: dict) -> tuple:
    """(speaker, listener) raw tests of FNV line `rec`: its OR-groups testing no Target, and those testing only
    the Target; a group testing both stays on the line alone."""
    speaker, listener = [], []
    for group in or_groups(rec):
        runs = {C.run_on_of(C.parse(raw), False, {})[0] for raw in group}
        if R.RUN_TARGET not in runs:
            speaker += group
        elif runs == {R.RUN_TARGET}:
            listener += group
    return speaker, listener


class Chat(Conversations):
    """A random chat, all of it in the one scene its quest stops with: a phase per step, begun when a line said before
    it set the phase's stage (the phase's number), else skipped by the engine.
    See: docs/fork/fo4_pipeline.md#chat-stages
    """

    def whole(self, first: tuple) -> range:
        """Build the scene of the chat `first` opens; its quest's stages. A master's chat keeps its scene, and is given
        the plugin's lines of the steps it plays."""
        steps, theirs, edid = self._order(first, set()), self._master_place(first), f'FNV_{self.quest["EditorID"]}_Scene0'
        fid = theirs[0] if theirs else self._owned('SCEN', first)
        places = [self._master_place(step) if theirs else (fid, f'Phase{i}', i) for i, step in enumerate(steps)]
        self.own.update({step: place for step, place in zip(steps, places) if place})
        actions = [self._action(step, (at + 1, at), edid, tuple(s for s, place in self.own.items() if place[2] > at))
                   for step, (_, _, at) in self.own.items()]
        if theirs:
            self.say.builder.counts["actor dialogue steps left out (not in the master's scene)"] += places.count(None)
            return range(1, self.hub.masters.played[fid])
        starts = {name: R.pack_ctda(0, 1.0, STAGE_DONE, self.fid, at) for _, name, at in places if at}
        self.scenes.append(R.pack_scen(fid, edid, self.fid, SPEAKER_ALIAS, actions, 0, tuple(place[1] for place in places),
                                       QUEST_SCENE, LISTENER_ALIAS, scene_vmad(len(places)), starts=starts))
        return range(1, len(places))

    def _order(self, step: tuple, seen: set) -> list:
        """`step` and the steps it leads to not in `seen`, each after every step leading to it, a way back aside."""
        seen.add(step)
        later = []
        for nxt in dict.fromkeys([self._next(rec, step[1]) for rec in self._members(step)]):
            if nxt is not None and nxt not in seen:
                later = self._order(nxt, seen) + later
        return [step, *later]

    def _runs_on(self, step: 'tuple | None', runs_on: tuple) -> 'dict | None':
        """The stage a line leading to `step` sets; None: not in later steps `runs_on`."""
        return {'stage': self.own[step][2]} if step in runs_on else None

    def _back(self, step: tuple) -> bool:
        """Every step the scene does not run on to ends it."""
        return True


class ActorDialogue:
    """The ADIA quests of the cell quests' NPC-to-NPC HELLO lines, written through a cell builder."""

    def __init__(self, builder, say, form_map: dict, shared: Hub):
        """Lines from `say` and `shared` (the cell quests' Hub), forms through `form_map`."""
        self.builder, self.say, self.form_map, self.shared = builder, say, form_map, shared

    def write(self) -> None:
        """Write a quest per chat line, highest FNV quest priority first, and the quest node trying them in order."""
        lines = sorted(chat_lines(self.shared).items(), key=lambda kv: -self._priority(kv[1]))
        made = [self._quest(line, rec) for line, rec in lines]
        quests = tuple(fid for fid in made if fid >> 24 == self.builder.writer.own_index)
        if quests:
            self._node(quests)

    def _node(self, quests: tuple) -> None:
        """Write the quest node of the plugin's own chat `quests`: the game's, or one beside its master's.
        See: docs/fork/fo4_pipeline.md#actor-dialogue-node
        """
        builder, edid = self.builder, 'FNV_ActorDialogueNode'
        node = builder.new_id('SMQN actor dialogue')
        if node >> 24 != builder.writer.own_index:
            node, edid = builder.writer.own_formid(SITE, 'plugin node'), f'{edid}_{plugin_stem(builder.export_dir)}'
        builder.writer.add_record('SMQN', pack_story_node(
            node, edid, EVENT_NODE, last_child(builder.fo4, EVENT_NODE), quests, NUM_QUESTS_TO_RUN, RESET))

    def _priority(self, rec: dict) -> int:
        """The FNV priority of line `rec`'s quest."""
        return self.shared.quests.get(rec.get('QSTI.Quest', '').upper(), (0, 0))[1]

    def _tests(self, rec: dict, raws: list, swap: bool) -> 'bytes | None':
        """`rec`'s tests `raws` as FO4 CTDAs, sides flipped on `swap`; None: unconverted."""
        return conditions_of(with_conditions(rec, raws), self.form_map, self.say.script_vars, swap=swap)

    def _quest(self, line: str, rec: dict) -> int:
        """Write the ADIA quest whose scene opens with FNV HELLO `line` (its chat opening `rec`), saying the plugin's
        lines alone (its Listener has one to answer with); its FormID, or 0 when an alias's tests do not convert.
        See: docs/fork/fo4_pipeline.md#actor-dialogue-own-lines
        """
        speaker, listener = sides(rec)
        tests = self._tests(rec, speaker, False), self._tests(rec, listener, True)
        counts = self.builder.counts
        if None in tests:
            counts['actor dialogue left out (alias condition)'] += 1
            return 0
        hub = dataclasses.replace(self.shared, lines={**self.shared.lines, line: rec}, outside={}, outside_topics={})
        fid = self.builder.new_id(f'QUST ADIA {line}')
        talks = Chat(self.say, {'FormID': f'ADIA {line}', 'EditorID': f'Chat{line}'}, fid, self.form_map, hub)
        step = ('chat', SPEAKER_ALIAS, ('line', (line,)))
        talks.labels[step] = 'actor dialogue'
        stages = talks.whole(step)
        answers = [hub.lines[i] for dial in fids(rec, 'Choice') for _, i in hub.by_topic[dial]
                   if follows(hub.lines[i], HELLO)]
        aliases = ((SPEAKER_ALIAS, pack_event_alias(SPEAKER_ALIAS, 'Speaker', ADIA, STARTER, NOT_PLAYER + tests[0])),
                   (LISTENER_ALIAS, pack_event_alias(LISTENER_ALIAS, 'Listener', ADIA, OTHER, NOT_PLAYER + tests[1]
                                                     + talks.speakers(answers, R.RUN_SUBJECT))))
        record = pack_event_quest(fid, f'FNV_Chat{line}', ADIA, priority=self._priority(rec), aliases=aliases,
                                  stages=stages)
        self.builder.writer.add_record('QUST', pack_quest(record, fid, [], talks.topics, talks.scenes))
        counts['actor dialogue quests'] += 1
        counts['SCEN'] += len(talks.scenes)
        return fid
