"""FNV's NPC-to-NPC HELLO chats as Fallout 4 Actor Dialogue (ADIA) quests: which lines, their aliases, scene and node."""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.base.support_records import NUM_QUESTS_TO_RUN, pack_story_node
from fo4_import.spike import actor_dialogue as A
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.conversation import GOODBYE, hub
from fo4_import.spike.quest import LISTENER_ALIAS, SPEAKER_ALIAS
from fo4_import.spike.say_once import STAGE_DONE, SayOnce
from fo4_import.spike.say_topics import fids
from record_convert.base.plugin_reader import subrecords, walk
from tests.test_fo4_line_order import flat_order

#: FNV forms: Cass, a voice type, the Kings' faction; FNV's GOODBYE topic and Cass's answer topic.
CASS, VOICE, KINGS = 0x133FDD, 0x0717E1, 0x13FB6A
FORMS = {CASS: 0x0A000001, VOICE: 0x0A000002, KINGS: 0x0A000003}
GOODBYE_TOPIC, SASS = '000000D4', '0015A934'
#: A line whose Link From names HELLO.
AFTER_HELLO = {'LinkFromCount': '1', 'LinkFrom[0]': A.HELLO}
IS_ID, VOICE_TYPE = C.FO4.index('GetIsID'), C.FO4.index('GetIsVoiceType')


def _test(func: str, p1: int, run_on: int = R.RUN_SUBJECT, op: int = 0) -> str:
    """One FNV condition as the export's raw hex."""
    return struct.pack('<B3xfIIIII', op, 1.0, C.FNV.index(func), p1, 0, run_on, 0).hex()


def _line(fid: str, dial: str, quest: str, tests: list = (), choices: list = (), flags: int = 0, **extra) -> dict:
    """An FNV INFO of topic `dial` in `quest` with raw `tests`, `choices` and DATA `flags`."""
    rec = {'FormID': fid, 'ParentDIAL': dial, 'QSTI.Quest': quest, 'DATA.Flags': str(flags),
           'ConditionCount': str(len(tests)), 'ChoiceCount': str(len(choices)), **extra}
    rec.update({f'Condition[{i}].Raw': raw for i, raw in enumerate(tests)})
    return {**rec, **{f'Choice[{i}]': c for i, c in enumerate(choices)}}


def _ctdas(subs: list) -> list:
    """[(op flags, value, function, param 1, run on)] of `subs`' CTDAs."""
    return [struct.unpack_from('<B3xfH2xI4xI', data) for tag, data in subs if tag == b'CTDA']


def _aliases(body: bytes) -> dict:
    """{alias id: its subrecords} of a QUST body."""
    out, alias = {}, None
    for tag, data in subrecords(body):
        alias = struct.unpack('<I', data)[0] if tag == b'ALST' else alias
        if alias is not None:
            out.setdefault(alias, []).append((tag, data))
    return out


def _begun(infos: list) -> dict:
    """{FNV line: the stage it sets as it begins, 'ends' when it ends the scene} of INFOs `infos`."""
    out = {}
    for _, body in infos:
        subs = dict(subrecords(body))
        ends = struct.unpack_from('<H', subs[b'ENAM'])[0] & R.INFO_END_SCENE
        out[subs[b'NAM2'].rstrip(b'\0').decode()] = 'ends' if ends else struct.unpack('<HH', subs[b'TIQS'])[0]
    return out


def _phases(scene: bytes) -> list:
    """Per phase of SCEN body `scene`: the quest and stage its start conditions ask for (() for none)."""
    out, starting = [], False
    for tag, data in subrecords(scene):
        if tag == b'NAM0' and starting:
            out.append(())
        elif tag == b'CTDA' and starting:
            assert struct.unpack_from('<B3xfH', data) == (0, 1.0, STAGE_DONE)
            out[-1] += struct.unpack_from('<II', data, 12)
        starting = tag == b'HNAM' or starting and tag not in (b'NEXT', b'ALID')
    return out


def _stages(quest: bytes) -> list:
    """The stage numbers of QUST body `quest`."""
    return [struct.unpack_from('<H', data)[0] for tag, data in subrecords(quest) if tag == b'INDX']


def _build(lines: list, outside: list = (), masters=None, theirs: dict = {}) -> tuple:
    """(records by signature [(FormID, body)], counts) ActorDialogue writes for Hub `lines` (quests K, C), its
    masters' lines `outside`; `masters` plays their steps (none when None) and made the records `theirs` {key: id}."""
    ids, written, counts = dict(theirs), [], Counter()
    builder = SimpleNamespace(counts=counts, new_id=lambda line, key=None: ids.setdefault(key or line, 0x0A001000 + len(ids)))
    builder.writer = SimpleNamespace(add_record=lambda sig, blob: written.append(blob), own_index=0x0A,
                                     own_formid=lambda site, key: builder.new_id(f'{site} {key}'))
    builder.export_dir = 'export/ThePitt.esm'
    vanilla = b''.join(pack_story_node(fid, 'V', A.EVENT_NODE, prev, (1,)) for fid, prev in ((0x51, 0), (0x52, 0x51)))
    builder.fo4 = b'TES4' + bytes(20) + vanilla

    def info(rec, form_map, flags=0, stage=R.NO_STAGE, **said):
        """A stand-in for SayTopics.info: one response, the line's FormID in its notes."""
        return R.pack_info(builder.new_id(f'INFO {rec["FormID"]} {said.get("place")}'), flags, ('x',),
                           stages=(stage, R.NO_STAGE), notes=rec['FormID'])
    quests = [{'FormID': 'K', 'EditorID': 'Kings', 'DATA.Priority': '40'}, {'FormID': 'C', 'EditorID': 'Cass'}]
    say = SimpleNamespace(challenges={}, order=flat_order(), infos={q: [r for r in lines if r['QSTI.Quest'] == q] for q in 'KC'}, dials={},
                          script_vars={}, once=SayOnce(), builder=builder, info=info)
    shared = hub(say, quests, {'Kings': 0x0A000100, 'Cass': 0x0A000200}, set())
    shared.masters = masters
    if outside:
        shared.masters = SimpleNamespace(place=lambda key: None, topic=lambda key: None)
        shared.outside.update({r['FormID']: r for r in outside})
        for i, rec in enumerate(outside):
            shared.outside_topics.setdefault(rec['ParentDIAL'], []).append((i, rec['FormID']))
    A.ActorDialogue(builder, say, FORMS, shared).write()
    out = {}
    for blob in written:
        for rec, _ in walk(blob, span=(0, len(blob))):
            out.setdefault(rec.sig.decode(), []).append((rec.form_id, rec.body))
    return out, counts


def _cass_hello(**extra) -> dict:
    """Cass's Freeside HELLO: a voice greets Cass, who answers SASS (or GOODBYE)."""
    tests = [_test('GetIsID', CASS, R.RUN_TARGET), _test('GetIsVoiceType', VOICE)]
    return _line('00156407', A.HELLO, 'K', tests, [SASS, GOODBYE_TOPIC], 3, **extra)


def test_chat_lines_are_hellos_offering_conversation_choices_and_keep_going_past_goodbye():
    """A HELLO with Link From blank whose Choices reach a topic with lines opens a chat: its engine Choices and
    Goodbye flag go; one with a Link From, or only engine Choices, does not."""
    answer = _line('A1', SASS, 'C', [_test('GetIsID', CASS)])
    lines = [_cass_hello(), _line('H2', A.HELLO, 'K', choices=[SASS], LinkFromCount='1'),
             _line('H3', A.HELLO, 'K', choices=[GOODBYE_TOPIC]), answer]
    say = SimpleNamespace(challenges={}, order=flat_order(), infos={'K': lines[:3], 'C': [answer]}, dials={})
    shared = hub(say, [{'FormID': 'K', 'EditorID': 'Kings'}, {'FormID': 'C', 'EditorID': 'Cass'}], {'Kings': 1, 'Cass': 2},
                 set())
    found = A.chat_lines(shared)
    assert list(found) == ['00156407']
    assert fids(found['00156407'], 'Choice') == [SASS] and not int(found['00156407']['DATA.Flags']) & GOODBYE


def test_sides_split_condition_groups_by_the_actor_they_test():
    """Groups testing no Target go to the speaker, groups testing only the Target to the listener, and a group
    testing both to neither."""
    subject, target = _test('GetIsVoiceType', VOICE), _test('GetIsID', CASS, R.RUN_TARGET)
    either = [_test('GetIsID', CASS, op=C.OR_NEXT), _test('GetInFaction', KINGS, R.RUN_TARGET)]
    rec = _line('H', A.HELLO, 'K', [subject, target] + either)
    assert A.sides(rec) == ([subject], [target])


def test_a_plugins_chat_does_not_copy_its_masters_lines():
    """A DLC's chat answers with the DLC's own line of a topic, not also with every line its masters hold there."""
    own = [_cass_hello(), _line('A1', SASS, 'C', [_test('GetIsID', CASS)])]
    theirs = [_line(f'THEIRS{i}', SASS, 'C', [_test('GetIsID', CASS)]) for i in range(3)]
    alone, beside = _build(own), _build(own, theirs)
    assert sum(b'THEIRS' in body for _, body in beside[0]['INFO']) == 0 and len(alone[0]['INFO']) == len(beside[0]['INFO'])


def test_a_hello_chat_builds_an_adia_quest_its_scene_and_a_story_node_after_vanillas():
    """Cass's HELLO: the ADIA event's two actors, one per alias so no NPC fills both (Speaker on the voice test,
    Listener on Cass as Subject and as the answer's speaker, neither the player), a scene beginning on quest start and stopping it with the HELLO
    then Cass's answer, and one quest node after the event's last child starting one quest a day."""
    out, counts = _build([_cass_hello(), _line('A1', SASS, 'C', [_test('GetIsID', CASS)])])
    assert counts['actor dialogue quests'] == 1
    (quest, body), = out['QUST']
    subs = dict(subrecords(body))
    assert subs[b'ENAM'] == A.ADIA and subs[b'DNAM'][2] == 40 and struct.unpack('<I', subs[b'ANAM'])[0] == 1001
    aliases = _aliases(body)
    for alias, member in ((SPEAKER_ALIAS, b'R1\0\0'), (LISTENER_ALIAS, b'R2\0\0')):
        fill = dict(aliases[alias])
        assert fill[b'ALFE'] == A.ADIA and fill[b'ALFD'] == member
    player = (0, 0.0, IS_ID, A.PLAYER_BASE, R.RUN_SUBJECT)
    assert _ctdas(aliases[SPEAKER_ALIAS]) == [player, (0, 1.0, VOICE_TYPE, FORMS[VOICE], R.RUN_SUBJECT)]
    cass = (0, 1.0, IS_ID, FORMS[CASS], R.RUN_SUBJECT)
    assert _ctdas(aliases[LISTENER_ALIAS]) == [player, cass, cass]
    (_, scene), = out['SCEN']
    scene_subs = subrecords(scene)
    flags = next(struct.unpack('<I', d)[0] for t, d in scene_subs if t == b'FNAM')
    assert flags & A.QUEST_SCENE == A.QUEST_SCENE and sum(t == b'HNAM' for t, _ in scene_subs) == 2 * 2
    assert [struct.unpack('<i', d)[0] for t, d in scene_subs if t == b'ALID'][-2:] == [SPEAKER_ALIAS, LISTENER_ALIAS]
    (_, node), = out['SMQN']
    node_subs = dict(subrecords(node))
    assert struct.unpack('<5I', b''.join(node_subs[t] for t in (b'PNAM', b'SNAM', b'DNAM', b'MNAM', b'NNAM'))) == (
        A.EVENT_NODE, 0x52, NUM_QUESTS_TO_RUN, 1, quest)
    assert struct.unpack('<f', node_subs[b'RNAM'])[0] == A.RESET


def _node_of(out: dict) -> tuple:
    """(FormID, EditorID, [parent, previous, flags, quests to run], [quests]) of the one story node of `out`."""
    (fid, body), = out['SMQN']
    subs = subrecords(body)
    found = dict(subs)
    return (fid, found[b'EDID'].rstrip(b'\0').decode(), [struct.unpack('<I', found[t])[0] for t in (
        b'PNAM', b'SNAM', b'DNAM', b'MNAM')], [struct.unpack('<I', d)[0] for t, d in subs if t == b'NNAM'])


def test_a_plugins_own_chats_get_a_node_beside_its_masters():
    """The game holds the node and one of the two chats: a DLC or mod overrides that chat, and lists the other in a
    node of its own at the same place, named for the plugin."""
    lines = [_cass_hello(), {**_cass_hello(), 'FormID': '01000A01'}, _line('A1', SASS, 'C', [_test('GetIsID', CASS)])]
    game, chat = 0x01024D00, 0x01024D01
    alone, _ = _build(lines)
    out, _ = _build(lines, theirs={'SMQN actor dialogue': game, 'QUST ADIA 00156407': chat})
    own = next(fid for fid, _ in out['QUST'] if fid != chat)
    fid, edid, place, quests = _node_of(out)
    assert len(out['QUST']) == 2 and quests == [own] and own >> 24 == fid >> 24 == 0x0A
    assert edid == 'FNV_ActorDialogueNode_ThePitt'
    assert place == _node_of(alone)[2] == [A.EVENT_NODE, 0x52, NUM_QUESTS_TO_RUN, 1]
    assert _node_of(alone)[1] == 'FNV_ActorDialogueNode' and len(_node_of(alone)[3]) == 2


def test_a_plugin_editing_only_its_masters_chats_writes_no_node():
    """The game's node already lists them."""
    lines = [_cass_hello(), _line('A1', SASS, 'C', [_test('GetIsID', CASS)])]
    out, _ = _build(lines, theirs={'SMQN actor dialogue': 0x01024D00, 'QUST ADIA 00156407': 0x01024D01})
    assert len(out['QUST']) == 1 and 'SMQN' not in out


def test_answers_ending_the_chat_or_leading_on_keep_one_scene():
    """KingsUpTo: one answer ends the chat, another's Choice leads on; one scene of three phases, the ending answer
    ending it, so stopping the quest at the scene's end never cuts the reply."""
    reply = '00163C6C'
    lines = [_cass_hello(), _line('A1', SASS, 'C', [_test('GetIsID', CASS)]),
             _line('A2', SASS, 'C', [_test('GetIsID', CASS)], [reply], **AFTER_HELLO), _line('R1', reply, 'K')]
    out, _ = _build(lines)
    (quest, body), = out['QUST']
    (_, scene), = out['SCEN']
    assert _phases(scene) == [(), (quest, 1), (quest, 2)] and _stages(body) == [1, 2]
    assert _begun(out['INFO']) == {'00156407': 1, 'A1': 'ends', 'A2': 2, 'R1': 'ends'}


def test_answers_leading_to_different_replies_keep_one_scene():
    """Two answers ask for different replies, one of them asked for by the other's reply too: each reply is a phase of
    the one scene, after every line leading to it, begun by the line that asked; a way back to an earlier step ends."""
    ask, reply, last = '00163C6A', '00163C6C', '00163C6D'
    cass, after = [_test('GetIsID', CASS)], lambda topic: {'LinkFromCount': '1', 'LinkFrom[0]': topic}
    lines = [_cass_hello(), _line('A1', SASS, 'C', cass, [last], **AFTER_HELLO),
             _line('A2', SASS, 'C', cass, [reply], **AFTER_HELLO), _line('R1', reply, 'K', choices=[ask], **after(SASS)),
             _line('Q1', ask, 'C', cass, [last], **after(reply)), _line('Q2', ask, 'C', cass, [reply], **after(reply)),
             _line('L1', last, 'K')]
    out, _ = _build(lines)
    (quest, body), = out['QUST']
    (_, scene), = out['SCEN']
    begun = _begun(out['INFO'])
    assert _phases(scene) == [()] + [(quest, i) for i in range(1, 5)] and _stages(body) == [1, 2, 3, 4]
    assert begun == {'00156407': 1, 'A2': 2, 'R1': 3, 'Q1': 4, 'A1': 4, 'Q2': 'ends', 'L1': 'ends'}


def test_a_mods_line_in_a_games_chat_sets_the_stage_the_games_scene_waits_for():
    """The game plays the answers in its third phase and the reply in its fifth: the mod adds its lines to those topics
    and no scene, its quest keeps the game's stages, and a line to a step the game's scene lacks ends the chat."""
    reply, other = '00163C6C', '00163C6D'
    cass = [_test('GetIsID', CASS)]
    lines = [_cass_hello(), _line('A1', SASS, 'C', cass, [reply], **AFTER_HELLO),
             _line('A2', SASS, 'C', cass, [other], **AFTER_HELLO), _line('R1', reply, 'K'), _line('O1', other, 'K')]
    at = {'actor dialogue': 0, SASS: 2, reply: 4}
    masters = SimpleNamespace(topic=lambda key: None, played={0x900: 6}, place=lambda key: next(
        ((0x900, f'Phase{i}', i) for name, i in at.items() if name in key), None))
    out, counts = _build(lines, masters=masters)
    (_, body), = out['QUST']
    assert 'SCEN' not in out and _stages(body) == [1, 2, 3, 4, 5]
    assert _begun(out['INFO']) == {'00156407': 2, 'A1': 4, 'A2': 'ends', 'R1': 'ends'}
    assert counts["actor dialogue steps left out (not in the master's scene)"] == 1


def test_the_listener_is_someone_with_an_answer_that_may_follow_the_hello():
    """An answer anyone may give, written for another topic, is not said and does not open the Listener to all."""
    other = _line('A2', SASS, 'C', LinkFromCount='1', **{'LinkFrom[0]': SASS})
    out, _ = _build([_cass_hello(), _line('A1', SASS, 'C', [_test('GetIsID', CASS)]), other])
    (_, body), = out['QUST']
    cass = (0, 1.0, IS_ID, FORMS[CASS], R.RUN_SUBJECT)
    assert _ctdas(_aliases(body)[LISTENER_ALIAS])[-2:] == [cass, cass]
    assert [dict(subrecords(b))[b'NAM2'].rstrip(b'\0') for _, b in out['INFO']] == [b'00156407', b'A1']


def test_a_hello_whose_alias_test_cannot_convert_builds_no_quest():
    """A Target test of a form the build lacks: no quest, no node, counted."""
    hello = _line('H', A.HELLO, 'K', [_test('GetIsID', 0x999999, R.RUN_TARGET)], [SASS])
    out, counts = _build([hello, _line('A1', SASS, 'C')])
    assert 'QUST' not in out and 'SMQN' not in out and counts['actor dialogue left out (alias condition)'] == 1
