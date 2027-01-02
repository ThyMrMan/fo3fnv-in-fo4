"""The Hub's topic index (each topic's lines in Hub order, the greeting order drawn from it), its menus, their
options and answer topics.

See: docs/fork/fo4_dialogue_menu_plan.md#converter
"""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike import say_once as SO
from fo4_import.spike import say_topics as SAY
from fo4_import.spike.conversation import GREETING, Conversations, hub, hub_key, opener_forms, outside_lines, part
from fo4_import.spike.dialogue import LEAVE
from fo4_import.spike.quest import SPEAKER_ALIAS
from fo4_import.spike.say_once import SayOnce
from fo4_import.spike import speech_checks as SC
from fo4_import.spike.cell import quest_talks
from fo4_import.spike.skill_tags import KNAM, Tags
from tests.test_fo4_line_order import flat_order

#: FNV NPCs and their FO4 copies; FNV's caps (an engine form, kept as it is).
JASON, DOC, ADA, NASH, CAPS = 0x1428ED, 0x104C0C, 0x0CE88C, 0x0DA729, 0x0F
FORMS = {JASON: 0x0A000001, DOC: 0x0A000002, ADA: 0x0A000003, NASH: 0x0A000004, CAPS: CAPS}
#: FNV's Speech (actor value index) and its FO4 actor value.
SPEECH, FO4_SPEECH = C.FNV_AV_NAMES.index('Speech'), 0x0100081C
#: FNV's Speech AVIF, and the tags of a game naming it.
SPEECH_AVIF = '000004BB'
TAGS = Tags({SPEECH_AVIF: 'Speech'}, numbered=True)


def _line(fid: str, dial: str, quest: str) -> dict:
    """An FNV INFO of topic `dial` in `quest`."""
    return {'FormID': fid, 'ParentDIAL': dial, 'QSTI.Quest': quest}


def _test(func: str, p1: int, op: int = 0x00, value: float = 1.0, run_on: int = 0) -> str:
    """One FNV condition as the export's raw hex."""
    return struct.pack('<B3xfIIIII', op, value, C.FNV.index(func), p1, 0, run_on, 0).hex()


def _said(fid: str, dial: str, prompt: str, tests: list = (), **more) -> dict:
    """An FNV INFO of topic `dial` in Q1: `prompt`, raw `tests`, more keys."""
    rec = {**_line(fid, dial, 'Q1'), 'Prompt': prompt, 'DATA.Flags': '0', 'ConditionCount': str(len(tests)), **more}
    return {**rec, **{f'Condition[{i}].Raw': raw for i, raw in enumerate(tests)}}


def _say(lines: list, dials: dict, challenges: 'dict | None' = None) -> SimpleNamespace:
    """A SayTopics stand-in over Q1's `lines` (`challenges` its failure plan): its info() packs each line as an INFO
    keyed by line and place."""
    ids = {}
    builder = SimpleNamespace(counts=Counter(), readiness=SimpleNamespace(add=lambda *a: None), export_dir='X',
                              scripts=SimpleNamespace(speech_chance=lambda name: name), writer=WRITER, new_id=lambda owner, key=None: ids.setdefault(key or owner, 0x0A000800 + len(ids)))
    say = SimpleNamespace(challenges=challenges or {}, order=flat_order(), infos={'Q1': lines}, dials=dials, script_vars={}, once=SayOnce(),
                          silent=[], ways_on=[], links=[], checks=[], answers={}, moved=frozenset(), builder=builder, tags=TAGS,
                          engine=SAY.ENGINE_TOPICS)

    def info(rec, form_map, scene=(0, ''), flags=0, forced=None, prompt='', place='', **_unused):
        """The line as a packed INFO."""
        fid = builder.new_id(f'INFO {rec["FormID"]} at {place}')
        return R.pack_info(fid, flags, ('x',), prompt=prompt, scene=scene[0], forced_alias=forced)
    say.info = info
    return say


def _quest(say, fid: int = 1, edid: str = 'One') -> Conversations:
    """Q1's conversations over a Hub of Q1."""
    quest = {'FormID': 'Q1', 'EditorID': edid}
    return Conversations(say, quest, fid, {**FORMS, ('av', SPEECH): FO4_SPEECH}, hub(say, [quest], {edid: fid}, set()))


def _ctdas_in(blob: bytes) -> list:
    """(function, param 1) of every CTDA in a packed topic blob."""
    out, at = [], 0
    while (at := blob.find(b'CTDA\x20\x00', at)) >= 0:
        out.append(struct.unpack_from('<H2xI', blob, at + 6 + 8))
        at += 6
    return out


def _subs(record: bytes) -> list:
    """The subrecords of one packed FO4 record."""
    out, at = [], 24
    while at < len(record):
        size = struct.unpack_from('<H', record, at + 4)[0]
        out.append(SimpleNamespace(type=record[at:at + 4].decode(), data=record[at + 6:at + 6 + size]))
        at += 6 + size
    return out


def _records(blob: bytes) -> list:
    """[(signature, FormID, {subrecord: data})] of the records in a packed topic blob (its DIAL and INFOs)."""
    out, at = [], 0
    while at < len(blob):
        sig, size = blob[at:at + 4], struct.unpack_from('<I', blob, at + 4)[0]
        if sig == b'GRUP':
            at += 24
            continue
        out.append((sig.decode(), struct.unpack_from('<I', blob, at + 12)[0],
                    {s.type: s.data for s in _subs(blob[at:at + 24 + size])}))
        at += 24 + size
    return out


def _index(shared) -> dict:
    """{topic: its lines' keys} of Hub `shared`, in order."""
    return {dial: [key for _, key in lines] for dial, lines in shared.by_topic.items()}


def test_a_topics_lines_come_by_quest_priority():
    """by_topic lists a topic's lines (any case), greetings too, highest quest priority first, ties in file order."""
    infos = {'Q1': [_line('A1', GREETING, 'Q1'), _line('A2', '00000001', 'Q1')],
             'Q2': [_line('B1', GREETING, 'Q2'), _line('B2', GREETING.lower(), 'Q2')]}
    say = SimpleNamespace(challenges={}, order=flat_order(Q1=10, Q2=50), infos=infos, dials={})
    quests = [{'FormID': 'Q1', 'EditorID': 'One', 'DATA.Priority': '10'},
              {'FormID': 'Q2', 'EditorID': 'Two', 'DATA.Priority': '50'}]
    shared = hub(say, quests, {'One': 1, 'Two': 2}, set())
    assert _index(shared) == {GREETING: ['B1', 'B2', 'A1'], '00000001': ['A2']}
    assert Conversations(say, quests[0], 1, {}, shared)._greetings() == ['B1', 'B2', 'A1']


def test_a_shared_info_answers_the_player_topic_borrowing_it():
    """Player topic T1 has no lines but borrows Q1's line A2 (DIAL SharedInfo): the Hub lists T1 and holds a copy
    of A2 as T1's line, keyed 'A2 via T1'; a share for a quest outside the build, or into GREETING, is not taken."""
    infos = {'Q1': [_line('A1', GREETING, 'Q1'), _line('A2', '00000001', 'Q1')]}
    borrow = {'SharedInfoCount': '2', 'SharedInfo[0].Quest': 'Q1', 'SharedInfo[0].Info': 'A2',
              'SharedInfo[1].Quest': 'Q9', 'SharedInfo[1].Info': 'A1'}
    dials = {'T1': {'DATA.Type': '0', 'DATA.Flags': '2', **borrow},
             GREETING: {'DATA.Type': '0', 'SharedInfoCount': '1', 'SharedInfo[0].Quest': 'Q1',
                        'SharedInfo[0].Info': 'A2'}}
    shared = hub(SimpleNamespace(challenges={}, order=flat_order(), infos=infos, dials=dials), [{'FormID': 'Q1', 'EditorID': 'One'}], {'One': 1}, set())
    assert _index(shared)['T1'] == ['A2 via T1'] and shared.topics == ('T1',)
    assert shared.lines['A2 via T1']['ParentDIAL'] == 'T1' and _index(shared)[GREETING] == ['A1']
    assert hub_key(shared.lines['A2 via T1']) == 'A2 via T1' and hub_key(infos['Q1'][1]) == 'A2'


def test_a_shared_copy_takes_its_own_formid_owner(monkeypatch):
    """A shared info's copy is keyed 'INFO <line> 1 via <topic>', so its count never meets the line's own copies."""
    keys = []
    say = SAY.SayTopics.__new__(SAY.SayTopics)
    say.builder = SimpleNamespace(counts=Counter(), readiness=SimpleNamespace(add=lambda *a: None),
                                  new_id=lambda line, key=None: keys.append((line, key)) or 0x900,
                                  idles=SimpleNamespace(line=lambda rec: b'', holds=lambda rec: False,
                                                        gestures=lambda rec: False,
                                                        switch=lambda rec, topic: (0, 0)),
                                  creatures=SimpleNamespace(talking=SimpleNamespace(line=lambda rec: [])),
                                  scripts=SimpleNamespace(dir=None, used=[]))
    say.script_vars, say.voiced, say.once, say.by_topic, say.dials = {}, [], SayOnce(), {}, {}
    monkeypatch.setattr('fo4_import.spike.say_topics.line_sounds', lambda builder, dials, rec: ())
    say.info({**_line('00000A02', 'T1', 'Q1'), SAY.SHARED: 'T1'}, {}, place='P')
    assert keys == [('INFO 00000A02 1 via T1', 'INFO 00000A02 1 via T1 at P')]


def test_say_once_stages_are_numbered_in_formid_order_before_use(monkeypatch):
    """Two lines hashing alike: reserve() numbers them in FormID order, so the stage a line gets does not depend on
    which copy the build made first."""
    monkeypatch.setattr(SO.zlib, 'crc32', lambda data: 0)
    once = SayOnce()
    once.reserve(['000B', '000A'])
    assert (once.stage('000B'), once.stage('000A')) == (SO.FIRST + 1, SO.FIRST)


#: A writer giving every hashed FormID one value (the script-package quest's).
WRITER = SimpleNamespace(derive_formid=lambda site, key: 0x0A00F000, own_index=0x0A)


def test_the_greeting_starts_for_a_talker_in_a_speakers_talking_as_list():
    """Tabitha's dish hut transceiver: activating it opens the Greeting, whose starter line passes for Tabitha
    (GetIsID) or a talker in her talking-as list (IsInList), so her intercom greeting plays."""
    tabitha, flst = 0x0E60F1, 0x0A000099
    line = {**_line('T1', GREETING, 'Q1'), 'ConditionCount': '1', 'Condition[0].Raw': _test('GetIsID', tabitha)}
    say = SimpleNamespace(challenges={}, order=flat_order(), infos={'Q1': [line]}, dials={GREETING: {'DATA.Type': '1'}}, script_vars={}, once=SayOnce(),
                          silent=[], builder=SimpleNamespace(counts=Counter(), new_id=lambda owner, key=None: len(owner),
                                                             scripts=SimpleNamespace(used=[]), writer=WRITER))
    say.info = lambda rec, form_map, *args, **kwargs: b''
    quest = {'FormID': 'Q1', 'EditorID': 'One'}
    talk = Conversations(say, quest, 1, {tabitha: 0x0A000005, (C.TALKING_AS, tabitha): flst},
                         hub(say, [quest], {'One': 1}, set()))
    ctdas = _ctdas_in(talk.greeting([]))
    assert (C.FO4.index('GetIsID'), 0x0A000005) in ctdas and (C.FO4.index('IsInList'), flst) in ctdas


def test_a_force_greet_waits_for_its_actors_scene():
    """Dad's force greet after the intercom took him out of the scene answering Jonas (CG02 stage 38 never set):
    with force greets, the starter also needs the player's activation or the speaker in no scene (IsInScene 0);
    without, no such test."""
    line = {**_line('T1', GREETING, 'Q1'), 'ConditionCount': '1', 'Condition[0].Raw': _test('GetIsID', DOC)}
    say = SimpleNamespace(challenges={}, order=flat_order(), infos={'Q1': [line]}, dials={GREETING: {'DATA.Type': '1'}}, script_vars={}, once=SayOnce(),
                          silent=[], builder=SimpleNamespace(counts=Counter(), new_id=lambda owner, key=None: len(owner),
                                                             scripts=SimpleNamespace(used=[]), writer=WRITER))
    say.info = lambda rec, form_map, *args, **kwargs: b''
    quest = {'FormID': 'Q1', 'EditorID': 'One'}
    talk = Conversations(say, quest, 1, FORMS, hub(say, [quest], {'One': 1}, set()))
    scene = (C.FO4.index('IsInScene'), 0)
    assert scene in _ctdas_in(talk.greeting([0x0A000777])) and scene not in _ctdas_in(talk.greeting([]))


def test_the_greeting_line_opens_its_scene_by_script_not_tsce():
    """A GREETING scene left playing (a talk cut off, a save made mid-talk) made every later TSCE start fail, so
    menus showed nothing; the starter line carries F3NV_Greeting, which stops it and starts it again."""
    line = {**_line('T1', GREETING, 'Q1'), 'ConditionCount': '1', 'Condition[0].Raw': _test('GetIsID', DOC)}
    say = SimpleNamespace(challenges={}, order=flat_order(), infos={'Q1': [line]}, dials={GREETING: {'DATA.Type': '1'}}, script_vars={}, once=SayOnce(),
                          silent=[], builder=SimpleNamespace(counts=Counter(), new_id=lambda owner, key=None: len(owner),
                                                             scripts=SimpleNamespace(used=[]), writer=WRITER))
    say.info = lambda rec, form_map, *args, **kwargs: b''
    quest = {'FormID': 'Q1', 'EditorID': 'One'}
    talk = Conversations(say, quest, 1, FORMS, hub(say, [quest], {'One': 1}, set()))
    starter = talk.greeting([])
    assert b'F3NV_Greeting' in starter and b'TSCE' not in starter and b'ALFA' not in starter
    assert talk.say.builder.scripts.used == ['F3NV_Greeting']
    assert talk.hub.greeting == talk.own[("line", ("T1",))][0]


def _willow_greeting(skip: frozenset) -> tuple:
    """(opener, conversation) of a mod's greeting for Willow, whose quest tests GetIsID; the game's opener names
    `skip`."""
    willow = 0x01000ADD
    say = SimpleNamespace(challenges={}, order=flat_order(), infos={'Q1': [SAY.with_quest(_line('W1', GREETING, 'Q1'), [_test('GetIsID', willow)])]},
                          dials={GREETING: {'DATA.Type': '1'}}, script_vars={}, once=SayOnce(), silent=[],
                          builder=SimpleNamespace(counts=Counter(), new_id=lambda owner, key=None: hash(owner) & 0xFFFF,
                                                  scripts=SimpleNamespace(used=[]), writer=WRITER))
    say.info = lambda rec, form_map, *args, **kwargs: b''
    shared = hub(say, [{'FormID': 'Q1', 'EditorID': 'AWillowD'}], {'AWillowD': 1}, set())
    talk = Conversations(say, {'FormID': 'GREETINGS', 'EditorID': 'Greetings'}, 0x03A37DCF, {willow: 0x0A000007},
                         shared)
    return talk.greeting([], home=(0x0A000123, 'GREETINGS NVWillow', 'Greetings_NVWillow', skip)), talk


def test_a_mod_opens_the_greeting_from_its_own_quest():
    """Willow (NVWillow.esp) passed no Greeting line: the mod's opener took the game's id and was dropped. Given a
    home quest, the opener is keyed on it and sits in it, naming the mod's speaker (her quest's GetIsID)."""
    starter, _ = _willow_greeting(frozenset())
    dial = {s.type: s.data for s in _subs(starter[:24 + struct.unpack_from('<I', starter, 4)[0]])}
    assert dial['QNAM'] == struct.pack('<I', 0x0A000123) and dial['EDID'] == b'FNV_Greetings_NVWillow_Greeting\0'
    assert struct.unpack_from('<I', starter, 12)[0] == hash('DIAL greeting GREETINGS NVWillow') & 0xFFFF
    assert (C.FO4.index('GetIsID'), 0x0A000007) in _ctdas_in(starter)


def test_a_mod_opener_leaves_the_games_speakers_to_the_games_opener():
    """A speaker the game's opener names (opener_forms) gets no second opener, but the greeting scene still builds,
    so the mod's lines join it."""
    starter, talk = _willow_greeting(frozenset({0x0A000007}))
    assert starter == b'' and len(talk.scenes) == 1
    opener = R.pack_info(1, 0, (R.SILENT_LINE,), R.pack_ctda(0, 1.0, C.FO4.index('GetIsID'), 0x0A000007))
    assert opener_forms(opener[24:]) == {0x0A000007}


def test_a_step_two_lines_lead_to_starts_its_own_scene():
    """A follows up with B, which follows up with C; D (another quest's line) also follows up with C. B runs on in
    A's scene, but C, a join, starts a scene of its own, so building D's path first or last places C the same."""
    follow = lambda fid, nxt: {**_line(fid, '00000001', 'Q1'), 'FollowUpCount': '1', 'FollowUp[0]': nxt}
    infos = {'Q1': [follow('A', 'B'), follow('B', 'C'), _line('C', '00000001', 'Q1')], 'Q2': [follow('D', 'C')]}
    ids = {}
    say = SimpleNamespace(challenges={}, order=flat_order(), infos=infos, dials={}, script_vars={}, once=SayOnce(), silent=[],
                          ways_on=[], builder=SimpleNamespace(counts=Counter(),
                                                              new_id=lambda owner, key=None: ids.setdefault(key or owner, len(ids) + 1)))
    say.info = lambda rec, form_map, *args, **kwargs: b''
    quest = {'FormID': 'Q1', 'EditorID': 'One'}
    talk = Conversations(say, quest, 1, FORMS, hub(say, [quest], {'One': 1}, set()))
    assert talk.hub.joins == {('line', ('C',))}
    scene = talk.scene(('line', ('A',)))[0]
    assert talk.hub.placed[('line', ('B',))][0] == scene != talk.hub.placed[('line', ('C',))][0]


def _follow(fid: str, *ids: str, **more) -> dict:
    """An FNV line of Q1 whose Follow Ups are lines `ids`."""
    return _said(fid, '0A1', '', FollowUpCount=str(len(ids)), **{f'FollowUp[{i}]': k for i, k in enumerate(ids)}, **more)


def _last(talk: Conversations, step: tuple) -> dict:
    """The subrecords of the last INFO of `step`'s built topic."""
    fid = talk.say.builder.new_id(f'DIAL {talk._key(step)}')
    return next(_records(blob)[-1][2] for blob in talk.topics if _records(blob)[0][1] == fid)


def test_a_talk_goes_on_when_no_follow_up_passes():
    """A follows up with B or C, B with D: each Follow Ups topic ends in a silent line that always passes, leaving for
    the topic list while B still runs on to D in the same scene; its voices are those of the topic's lines."""
    lines = [_follow('A', 'B', 'C'), _follow('B', 'D'), _follow('C', 'D'), _said('D', '0A1', '')]
    say = _say(lines, {'0A1': {'EditorID': 'Talk', 'DATA.Type': '0', 'DATA.Flags': '2'}})
    talk = _quest(say)
    first, then, topics = ('line', ('B', 'C')), ('line', ('D',)), ('menu', ('0A1',))
    talk.scene(first)
    way_on = _last(talk, first)
    assert not {'CTDA', 'ALFA'} & set(way_on) and way_on['NAM1'] == b'\0'
    assert struct.unpack('<I', way_on['ENAM'])[0] == R.INFO_START_ON_END
    assert struct.unpack('<I', way_on['TSCE'])[0] == talk.hub.placed[topics][0]
    said = [say.builder.new_id(f"INFO {line} at {talk._key(first)}") for line in 'BC']
    assert dict(say.ways_on)[say.builder.new_id(f'INFO way on {first!r}')] == said
    assert len(say.ways_on) == 2 and talk.hub.placed[then][0] != talk.hub.placed[topics][0]


def test_the_way_on_shows_the_choices_beside_the_follow_ups():
    """A line with Follow Ups and Choices: when no Follow Up passes, its Choices follow. With neither Choices nor a
    topic list the talk ends."""
    dials = {'0A1': {'EditorID': 'Talk'}, '0A2': {'EditorID': 'Ask'}}
    lines = [_follow('A', 'B', ChoiceCount='1', **{'Choice[0]': '0A2'}), _said('B', '0A1', ''), _said('C', '0A2', 'Ask.')]
    talk, plain = _quest(_say(lines, dials)), _quest(_say([_follow('A', 'B'), _said('B', '0A1', '')], dials))
    for quest in (talk, plain):
        quest.scene(('line', ('B',)))
    assert talk.hub.beside == {('line', ('B',)): ('menu', ('0A2',))} and plain.hub.beside == {}
    shown = _last(talk, ('line', ('B',)))
    assert struct.unpack('<I', shown['TSCE'])[0] == talk.hub.placed[('menu', ('0A2',))][0]
    ended = _last(plain, ('line', ('B',)))
    assert 'TSCE' not in ended and struct.unpack('<I', ended['ENAM'])[0] == R.INFO_END_SCENE


def test_a_way_on_takes_no_step_of_the_scene_it_leaves():
    """A follows up with B, its Choices T2 beside it; B and T2's answer both lead to C. The menu the way on opens is
    built after B's scene has placed its own steps, so B still runs on to C there."""
    dials = {'0A1': {'EditorID': 'Talk'}, '0A2': {'EditorID': 'Ask'}}
    ask = _follow('Q', 'C', ParentDIAL='0A2')
    lines = [_follow('A', 'B', ChoiceCount='1', **{'Choice[0]': '0A2'}), _follow('B', 'C'), _said('C', '0A1', ''), ask]
    talk = _quest(_say(lines, dials))
    talk.hub.joins = frozenset()
    scene = talk.scene(('line', ('B',)))[0]
    assert talk.hub.placed[('line', ('C',))] == (scene, 'Phase1', 1)


def test_only_a_players_follow_ups_get_a_way_on():
    """A talk's or greeting's opening lines and a chat's steps end as before: no silent line is added."""
    say = _say([_follow('A', 'B'), _said('B', '0A1', '')], {'0A1': {'EditorID': 'Talk'}})
    talk = _quest(say)
    talk.labels[('line', ('A',))] = 'talk talk'
    assert talk._way_on(('line', ('A',)), None, []) == talk._way_on(('chat', SPEAKER_ALIAS, ('line', ('B',))), None, []) == []


def test_a_talker_with_nothing_left_to_say_ends_its_greeting():
    """Eden after his Say Once line: the greeting ends in a silent line for the build's own talkers alone, ending the
    scene, in the voices of the lines naming a talker. A build without talkers adds none."""
    eden, other, base = 0x7DDCE, 0x300, 0x0A000055
    lines = [_said(fid, GREETING, '', [_test('GetIsID', who)]) for fid, who in (('L1', eden), ('L2', DOC))]
    said = {}
    for made in ({eden: (base, '', ()), other: (base + 1, '', ())}, {}):
        say = _say(lines, {GREETING: {'EditorID': 'GREETING', 'DATA.Type': '1'}})
        say.builder.talkers, say.builder.scripts.used = SimpleNamespace(made=made, lists={}), []
        say.builder.export_dir = 'X.esm'
        say.info = lambda rec, form_map, *args, new_id=say.builder.new_id, **more: R.pack_info(
            new_id(rec['FormID']), 0, ('x',), R.pack_ctda(0, 1.0, C.FO4.index('GetIsID'), base * (rec['FormID'] == 'L1')))
        talk = _quest(say)
        talk.form_map = {**talk.form_map, eden: base}
        talk.greeting([])
        said[bool(made)] = _last(talk, ('line', ('L1', 'L2'))), say, talk
    ending, say, talk = said[True]
    assert ending['NAM1'] == b'\0' and struct.unpack('<I', ending['ENAM'])[0] == R.INFO_END_SCENE
    asked = [(C.FO4.index('GetIsID'), base), (C.FO4.index('GetIsID'), base + 1)]
    assert _ctdas_in(talk.topics[0])[-2:] == asked
    assert say.ways_on == [(say.builder.new_id('INFO talkers X Q1 greeting'), [say.builder.new_id('L1')])]
    assert said[False][0]['NAM1'] == b'x\0' and said[False][1].ways_on == []


def test_a_force_greets_package_test_stays_in_the_greeting():
    """L1 is the topic a force greet opens and a Follow Up later in its talk: the greeting's copy waits for the package
    (GetIsCurrentPackage), the Follow Up's does not, for the package has ended by then."""
    say = _say([_follow('L1', 'L2'), _follow('L2', 'L1')], {'0A1': {'EditorID': 'Talk'}, GREETING: {'EditorID': 'GREETING'}})
    say.builder.packages, extras = SimpleNamespace(once=None), {}
    plain = say.info
    say.info = lambda rec, form_map, *args, extra=b'', place='', **more: (
        extras.update({(rec['FormID'], place): extra}) or plain(rec, form_map, *args, place=place, **more))
    talk = _quest(say)
    talk.greeting([0x0A000F00], {'0A1': 0x0A000F00})
    asked = {key for key, extra in extras.items() if (C.FO4.index('GetIsCurrentPackage'), 0x0A000F00) in _ctdas_in(extra)}
    assert asked == {('L1', 'Q1 greeting'), ('L2', 'Q1 greeting')} < set(extras)


def test_a_players_prompt_is_written_as_authored():
    """A prompt and its response keep < > & (shown as plain text)."""
    player = {s.type: s.data for s in _subs(R.pack_info(1, 0, ('<Say nothing.>',), prompt='<Say nothing.>'))}
    assert player['RNAM'] == player['NAM1'] == b'<Say nothing.>\0'


def test_each_topic_is_one_option_linked_to_its_answer_topic():
    """A Choices menu of D1 (a Speech check and its failure, both KNAM Speech) and D2: one option per topic,
    prompted by its first line and tagged with its check; each option is linked to its topic's answer topic, which
    holds every line of the topic with its own prompt; both answers carry the check (F3NV.dll shows the failing
    one's as failed). No [Leave]: the talk ends after."""
    passed = _test('GetActorValue', SPEECH, op=0x60, value=25.0, run_on=1)
    failed = _test('GetActorValue', SPEECH, op=0x80, value=25.0, run_on=1)
    lines = [_said('P1', 'D1', 'Trust me.', [passed], **{KNAM: SPEECH_AVIF}),
             _said('F1', 'D1', 'Trust me.', [failed], **{KNAM: SPEECH_AVIF}), _said('L2', 'D2', '')]
    say = _say(lines, {'D1': {'EditorID': 'TopicD1'}, 'D2': {'EditorID': 'TopicD2', 'FULL': 'Ask.'}})
    talk = _quest(say)
    talk.scene(('menu', ('D1', 'D2')))
    found = {fid: (sig, subs) for blob in talk.topics for sig, fid, subs in _records(blob)}
    answers = talk.hub.answers
    assert [answer for _, answer in say.links] == [answers['D1'], answers['D2']]
    assert [found[option][1]['RNAM'] for option, _ in say.links] == [b'[Speech 25] Trust me.\0', b'Ask.\0']
    tagged = [fid for fid, (sig, subs) in found.items() if sig == 'INFO' and fid not in dict(say.links)
              and subs.get('RNAM') == b'[Speech 25] Trust me.\0']
    assert len(tagged) == 2 and say.checks == [(fid, FO4_SPEECH, 25) for fid in tagged]
    assert LEAVE not in answers and talk.say.builder.counts['menu options'] == 2


def test_a_speech_challenge_answers_with_its_failure_lines_after_it(monkeypatch):
    """FO3 challenge C1 (DATA flag 0x80, Average) with failure lines F1 and F2: the Hub holds C1, then a copy of
    each as a line of C1's topic and prompt ('F1 via C1'), passing on C1's conditions then its own; the answer
    topic holds all three, each tagged [Speech], its row the chance global of the level."""
    monkeypatch.setattr(SC, 'challenge_xp', lambda export_dir: (0, 5, 10, 20, 30, 50))
    monkeypatch.setattr(SC, 'difficulty', lambda export_dir, rank: 55.0)
    mine = _test('GetIsID', DOC)
    challenge = _said('C1', 'D1', 'Give me the caps.', [mine], **{KNAM: SPEECH_AVIF, 'DATA.Flags': str(0x80),
                                                                     'DNAM.SpeechChallenge': '3'})
    failures = [_said(f, '000000FD', '', [_test('GetIsID', DOC)]) for f in ('F1', 'F2')]
    say = _say([challenge], {'D1': {'EditorID': 'TopicD1'}}, {'C1': failures})
    say.builder.export_dir = 'X'
    talk = _quest(say)
    assert list(talk.hub.lines) == ['C1', 'F1 via C1', 'F2 via C1'] and talk.hub.lines['C1'][SC.ROLLS]
    copy = talk.hub.lines['F1 via C1']
    assert copy['ParentDIAL'] == 'D1' and copy[SC.FAILED] is challenge and SAY.raws(copy) == [mine, failures[0]['Condition[0].Raw']]
    talk.scene(('menu', ('D1',)))
    found = [subs for blob in talk.topics for sig, fid, subs in _records(blob) if sig == 'INFO']
    assert [s['RNAM'] for s in found] == [b'[Speech] Give me the caps.\0'] * 4
    assert len({fid for fid, _, _ in say.checks}) == 3 and {row[1:] for row in say.checks} == {('TES4SpeechChance3', 0)}


def test_a_lost_challenge_goes_back_to_the_menu_offering_it(monkeypatch):
    """FO3 (D86): FO3 challenge C1 (topic D1, failure line F1 with no Choices) offered by Choices menus M1 and M2:
    a loss goes back to the menu the challenge was chosen from, not the topic list. M1 (first in repr order) keeps
    the shared answer topic and keys; M2 gets its own, keyed by it, its failure copy starting M2's scene.
    See: docs/reference/fallout_dialogue_checks.md#after-the-roll
    """
    monkeypatch.setattr(SC, 'difficulty', lambda export_dir, rank: 10.0)
    choices = lambda fid, *dials: _said(fid, 'D0', 'Go.', ChoiceCount=str(len(dials)),
                                        **{f'Choice[{i}]': d for i, d in enumerate(dials)})
    challenge = _said('C1', 'D1', 'Trust me.', **{'DATA.Flags': str(0x80), 'DNAM.SpeechChallenge': '1'})
    lines = [choices('A', 'D1', 'D2'), choices('B', 'D1', 'D3'), challenge, _said('L2', 'D2', ''), _said('L3', 'D3', '')]
    say = _say(lines, {'D0': {}, 'D1': {}, 'D2': {}, 'D3': {}}, {'C1': [_said('F1', '000000FD', '')]})
    talk = _quest(say)
    first, second = ('menu', ('D1', 'D2')), ('menu', ('D1', 'D3'))
    assert talk.hub.first_menus['D1'] == first
    for menu in (second, first):
        talk.scene(menu)
    shared, own = talk.hub.answers['D1'], talk.hub.answers[('D1', second)]
    starts = {fid: [subs.get('TSCE') for sig, _, subs in _records(blob) if sig == 'INFO']
              for blob in talk.topics for sig, fid, _ in _records(blob)[:1] if fid in (shared, own)}
    scene_of = lambda menu: struct.pack('<I', talk.hub.placed[menu][0])
    assert shared != own and starts[shared][1] == scene_of(first) and starts[own][1] == scene_of(second)
    assert talk._next(talk.hub.lines['F1 via C1']) == first and talk._next(challenge) is None


def test_an_answer_topic_is_built_once_for_every_menu():
    """Two menus offering D1 (and another quest's conversations on the same Hub) share one answer topic."""
    say = _say([_said('L1', 'D1', 'Hi.'), _said('L2', 'D2', 'Bye.')], {'D1': {}, 'D2': {}})
    talk = _quest(say)
    talk.scene(('menu', ('D1',)))
    talk.scene(('menu', ('D1', 'D2')))
    other = Conversations(say, {'FormID': 'Q2', 'EditorID': 'Two'}, 2, FORMS, talk.hub)
    assert other._answers('D1') == talk.hub.answers['D1'] and other.topics == []
    assert sum(1 for blob in talk.topics if b'FNV_Answer_' in blob) == 2


def test_the_topic_list_ends_in_leave_linked_to_the_exit():
    """The Hub's topic list offers [Leave] last, linked to the one silent End Scene answer."""
    say = _say([_said('L1', 'D1', 'Hi.')], {'D1': {'DATA.Type': '0', 'DATA.Flags': '2'}})
    talk = _quest(say)
    assert talk.hub.topics == ('D1',)
    talk.scene(('menu', talk.hub.topics))
    assert say.links[-1][1] == talk.hub.answers[LEAVE] and len(say.links) == 2
    assert say.silent == [(next(f for f, _ in say.silent), False)]


def test_each_npc_chat_is_built_in_a_quest_of_its_own():
    """Two chats of one quest that play at once (CG03: Dad with Jonas, Amata with Butch) each get a quest of their
    own for their scene and topic, so neither takes the other's Speaker and Listener.
    See: docs/fork/fo4_pipeline.md#chat-quests
    """
    say = _say([_said('L1', 'D1', ''), _said('L2', 'D2', '')],
               {'D1': {'EditorID': 'DadJonas'}, 'D2': {'EditorID': 'AmataButch'}})
    talk = _quest(say)
    assert talk.talk('TES4Chat_DadJonas', 0x0A000F01) and talk.talk('TES4Chat_AmataButch', 0x0A000F02)
    (dad, _, dads), (amata, _, amatas) = talk.chats
    assert dad != amata and talk.scenes == talk.topics == [] and len(dads.scenes) == len(amatas.scenes) == 1
    assert (talk.hub.scene_quests[0x0A000F01], talk.hub.scene_quests[0x0A000F02]) == (dad, amata)


@pytest.mark.parametrize('dial, name, kept', [(SAY.HELLO, 'HELLO', ('L1', 'L2')), ('D1', 'Wooo', ('L1', 'L2', 'L3'))])
def test_a_chat_says_another_quests_line_naming_one_of_its_speakers(dial, name, kept):
    """A chat built in the quest holding its topic's line also says another quest's line of it whose GetIsID names
    an actor running such a chat (Brock's HELLO); one for someone else joins only on a topic of the chat's own (the
    fountain girl's), and a quest with none builds nothing.
    See: docs/fork/fo4_pipeline.md#chat-quests
    """
    say = _say([_said('L1', dial, '')], {dial: {'EditorID': name}})
    say.infos['Q2'] = [{**_said('L2', dial, '', [_test('GetIsID', 0x7E700)]), 'QSTI.Quest': 'Q2'},
                       {**_said('L3', dial, '', [_test('GetIsID', 0x7E777)]), 'QSTI.Quest': 'Q2'}]
    say.builder.packages = SimpleNamespace(chat_speakers=lambda topic: {0x7E700} if topic == 'hello' else set())
    quests = [{'FormID': 'Q1', 'EditorID': 'One'}, {'FormID': 'Q2', 'EditorID': 'Two'}]
    shared = hub(say, quests, {'One': 1, 'Two': 2}, set())
    one, two = (Conversations(say, q, fid, FORMS, shared) for q, fid in zip(quests, (1, 2)))
    assert one.talk(f'TES4Chat_{name}', 0x0A000F01) and not two.talk('TES4Chat_Other', 0x0A000F02)
    assert [step[2] for step in one.labels] == [('line', kept)]


def test_a_chat_of_the_plugins_own_quest_leaves_the_masters_lines_out():
    """Broken Steel's water chat ends on GOODBYE: it says the DLC's own farewell alone. A chat of a master's quest the
    plugin edits, and a player conversation, say the masters' lines too; no step does where a master plays it.
    See: docs/fork/fo4_pipeline.md#actor-dialogue-own-lines
    """
    say = _say([_said('0100275A', SAY.GOODBYE_TOPIC, '')], {SAY.GOODBYE_TOPIC: {'DATA.Type': '1'}})
    say.builder.ids = SimpleNamespace(is_own=lambda fid: fid >> 24 == 1)
    menu, played = ('menu', (SAY.GOODBYE_TOPIC,)), set()

    def said(quest: str, step: tuple) -> list:
        """The lines `step` of FNV `quest` says beside one of the masters'."""
        talk = _quest(say)
        talk.quest = {'FormID': quest, 'EditorID': 'One'}
        talk.hub.outside['00003138'] = theirs = _said('00003138', SAY.GOODBYE_TOPIC, '')
        talk.hub.outside_topics[SAY.GOODBYE_TOPIC] = [((9,), theirs['FormID'])]
        talk.hub.masters = SimpleNamespace(place=lambda key: (1, 'Phase0', 0) if played else None)
        return [rec['FormID'] for rec in talk._members(step, talk._whole(step))]
    assert said('010011AB', ('chat', 0, menu)) == ['0100275A']
    assert said('00014E91', ('chat', 0, menu)) == said('010011AB', menu) == ['0100275A', '00003138']
    played.add(1)
    assert said('00014E91', ('chat', 0, menu)) == ['0100275A']


def test_leave_says_the_hubs_goodbye_line_before_the_silent_one():
    """[Leave]'s answer holds the Hub's GOODBYE line first (FNV says it as the player leaves, its result run), then
    the silent line; each ends the scene. GOODBYE (a Conversation topic) is not listed."""
    lines = [_said('L1', 'D1', 'Hi.'), _said('G1', SAY.GOODBYE_TOPIC, 'Bye, Dad.')]
    say = _say(lines, {'D1': {'DATA.Type': '0', 'DATA.Flags': '2'}, SAY.GOODBYE_TOPIC: {'DATA.Type': '1'}})
    talk = _quest(say)
    talk.scene(('menu', talk.hub.topics))
    leave = next(blob for blob in talk.topics if b'FNV_Answer_Leave' in blob)
    infos = [(fid, subs) for sig, fid, subs in _records(leave) if sig == 'INFO']
    assert talk.hub.topics == ('D1',)
    assert [fid for fid, _ in infos] == [say.builder.new_id('INFO G1 at leave'), say.silent[0][0]]
    assert all(struct.unpack_from('<H', subs['ENAM'])[0] & R.INFO_END_SCENE for _, subs in infos)


def test_shared_steps_are_built_in_the_hubs_home_and_reached_with_the_speaker_forced():
    """A quest's line leading to a menu starts that menu's scene in Hub.home (the start-game quest), putting its
    speaker in home's Speaker alias (ALFA); the quest itself holds no scene of it."""
    lead = _said('L0', 'D0', 'Hello.', ChoiceCount='1', **{'Choice[0]': 'D1'})
    say = _say([lead, _said('L1', 'D1', 'Hi.')], {'D0': {}, 'D1': {}})
    talk = _quest(say)
    home = talk.hub.home = Conversations(say, {'FormID': 'G', 'EditorID': 'Greetings'}, 9, FORMS, talk.hub)
    line = talk._line(lead, False)
    subs = {s.type: s.data for s in _subs(line)}
    assert talk.scenes == [] and len(home.scenes) == 1
    assert struct.unpack('<i', subs['ALFA'])[0] == SPEAKER_ALIAS and talk.hub.scene_quests[
        struct.unpack('<I', subs['TSCE'])[0]] == 9


def test_a_masters_line_that_ends_the_talk_takes_the_leave_off_a_mods_menu():
    """A mod's line L1 offers topics D1 and D2, whose lines are its master's: M1 is followed by nothing (the talk
    returns), M2 only offers D2 again. D1's menu gets no [Leave], D2's (never-ending) keeps it; the Hub's own lines
    stay the mod's. Without masters nothing is outside, and both menus leave as before."""
    choice = lambda fid, dial, to: {**_line(fid, dial, 'Q1'), 'ChoiceCount': '1', 'Choice[0]': to}
    masters = [_line('M1', 'D1', 'Q9'), choice('M2', 'D2', 'D2')]
    quest = {'FormID': 'Q1', 'EditorID': 'One'}
    found = {}
    for outside in (masters, []):
        say = SimpleNamespace(challenges={}, order=flat_order(), infos={'Q1': [choice('L1', 'D0', 'D1')]}, dials={}, outside=outside,
                              lines={}, quest_conditions={})
        shared = hub(say, [quest], {'One': 1}, set())
        shared.outside, shared.outside_topics = outside_lines(say, shared.lines)
        talk = Conversations(say, quest, 1, FORMS, shared)
        found[len(outside)] = [talk._leaves(('menu', (dial,))) for dial in ('D1', 'D2')], list(shared.lines)
    assert found == {2: ([False, True], ['L1']), 0: ([True, True], ['L1'])}
    assert shared.outside == {} and talk._members(('menu', ('D1',)), True) == []


def test_a_masters_split_line_the_mod_leaves_alone_runs_on_in_the_masters_scene():
    """The later part of a master's line, reached from a mod's menu, is the master's step: the mod adds no line to it."""
    say = _say([_said('L1', 'D0', 'Hi.')], {'D0': {}, 'D1': {}})
    talk, place = _quest(say), (0x01000900, 'Phase1', 1)
    talk.hub.outside = {'M1': _said('M1', 'D1', '', ResponseCount='2')}
    talk.hub.masters = SimpleNamespace(place=lambda key: place if key.startswith("('part'") else None, quest=lambda scene: 7)
    step = ('part', 'M1', 2)
    assert talk._members(step) == [] and len(talk._members(step, True)) == 1
    assert talk.scene(step) == place and talk.scenes == []


def test_only_the_first_part_of_a_split_line_tests_its_quest_running():
    """Q2's line in Q1's scene stops Q2 as it begins: its second part has no test, or it could never be said.
    See: docs/fork/fo4_pipeline.md#line-stops-its-quest
    """
    line = _said('L1', 'D1', 'Come along.', ResponseCount='2', ResultScript='StopQuest Two', **{'QSTI.Quest': 'Q2'})
    say = _say([line], {'D1': {}})
    quests = [{'FormID': 'Q1', 'EditorID': 'One'}, {'FormID': 'Q2', 'EditorID': 'Two'}]
    talk = Conversations(say, quests[0], 1, FORMS, hub(say, quests, {'One': 1, 'Two': 2}, set()))
    assert _ctdas_in(talk._running(part(line, 1))) == [(C.FO4.index('GetQuestRunning'), 2)]
    assert talk._running(part(line, 2)) == b''


def test_a_mods_topics_join_the_masters_list_though_no_line_leads_back_to_it():
    """A mod's one line ends the talk: its topic is still an option of the master's topic list, once however often
    it is asked for, in no scene of the mod's; a plugin without masters gets no list nothing reaches."""
    for theirs, built in (((0x01000900, 'Phase0', 0), 1), (None, 0)):
        say = _say([_said('L1', 'D1', 'Ask you something?', **{'DATA.Flags': '1'})],
                   {'D1': {'DATA.Type': '0', 'DATA.Flags': '2', 'EditorID': 'Hire'}})
        say.builder.writer = SimpleNamespace(own_index=0x0A)
        talk = _quest(say)
        talk.hub.masters = theirs and SimpleNamespace(
            place=lambda key, place=theirs: place if key == 'menu hub' else None, quest=lambda scene: 7,
            topic=lambda key: None)
        talk.list_topics()
        talk.list_topics()
        assert (b''.join(talk.topics).count(b'FNV_Answer_Hire'), len(talk.scenes)) == (built, 0)
        assert [option for option, _ in say.links].count(say.builder.new_id('INFO option menu hub D1')) == built


def test_an_answer_the_mod_moves_here_is_keyed_by_its_new_topic():
    """L1 is another topic's answer in the master, whose INFO its line alone names: here it gets one of its own. L2,
    in its master's topic, keeps the key by line."""
    say = _say([_said('L1', 'D1', 'Who won?'), _said('L2', 'D1', 'Who won?')], {'D1': {'EditorID': 'TopicD1'}})
    say.moved = {'L1'}
    held = []
    make = say.builder.new_id
    say.builder.new_id = lambda owner, key=None: held.append(key or owner) or make(owner, key)
    _quest(say).scene(('menu', ('D1',)))
    assert [key for key in held if key.startswith('INFO L')] == ['INFO L1 at answer D1', 'INFO L2 at answer']


def test_a_topic_sharing_its_own_line_takes_no_second_copy():
    """T1 lists its own line A1 as a shared info beside Q1's B1 of another topic: only B1 is copied, so A1
    answers T1 once."""
    infos = {'Q1': [_line('A1', 'T1', 'Q1'), _line('B1', '00000001', 'Q1')]}
    shares = {'SharedInfoCount': '2', 'SharedInfo[0].Quest': 'Q1', 'SharedInfo[0].Info': 'A1',
              'SharedInfo[1].Quest': 'Q1', 'SharedInfo[1].Info': 'B1'}
    dials = {'T1': {'DATA.Type': '0', 'DATA.Flags': '2', **shares}}
    shared = hub(SimpleNamespace(challenges={}, order=flat_order(), infos=infos, dials=dials), [{'FormID': 'Q1', 'EditorID': 'One'}], {'One': 1}, set())
    assert _index(shared)['T1'] == ['A1', 'B1 via T1']


def test_a_choice_fnv_never_answers_is_counted_and_others_name_their_cause():
    """No line anywhere: only a count. A topic whose lines are all in an unbuilt quest, or whose lines do not
    convert, gets a readiness entry naming why."""
    entries = []
    infos = {'Q1': [_line('A1', 'D1', 'Q1')], 'Q2': [_line('B1', 'D2', 'Q2')]}
    dials = {d: {'EditorID': f'Topic{d}', 'DATA.Type': '0'} for d in ('D1', 'D2', 'D3')}
    say = SimpleNamespace(challenges={}, order=flat_order(), infos=infos, dials=dials, builder=SimpleNamespace(
        counts=Counter(), readiness=SimpleNamespace(add=lambda kind, owner, detail: entries.append(detail))))
    quest = {'FormID': 'Q1', 'EditorID': 'One'}
    talk = Conversations(say, quest, 1, FORMS, hub(say, [quest], {'One': 1}, set()))
    for dial in ('D3', 'D1', 'D2'):
        talk._unanswered(dial)
    assert say.builder.counts['choice FNV never answers (no line)'] == 1
    assert entries == ['TopicD1 (D1): condition', 'TopicD2 (D2): not built']


def test_only_a_walk_up_chat_opens_its_scene_with_a_walk():
    """A failure copy's later part (four items, a menu last) gets no Walk phase."""
    walk = Conversations._walk_phase(('chat', SPEAKER_ALIAS, ('line', ('A1',)), (0x800, 128)))
    assert walk[0] == ['Walk']
    assert Conversations._walk_phase(('part', 'A1', 1, ('menu', ('D1',)))) == ([], [], {})


@pytest.mark.parametrize('prop, kind', [('TES4Talk_EDEEnclave', 'line'), ('TES4Walk_0601101D', 'chat')])
def test_a_topic_only_the_mod_starts_says_its_masters_lines(prop, kind):
    """Goodies sends Arcade to the player with a FalloutNV topic no FalloutNV script starts: the scene is built in the
    mod's greeting quest from FalloutNV's line; a mod's quest without a line of it still builds none.
    See: docs/fork/fo4_plugin_layout.md#dlc-master-scenes
    """
    say = _say([], {'D1': {'EditorID': 'EDEEnclave'}, 'C8': {'EditorID': 'GREETING'}})
    say.builder.ids, say.engine = SimpleNamespace(is_own=lambda fid: fid >> 24 == 6), {}
    say.builder.packages = SimpleNamespace(walk_packs={}, topic_names={'D1': 'EDEEnclave'},
                                           packs={'0601101D': {'PKDD.Topic': 'D1', 'PTDT.Count': '100'}})
    talk = _quest(say)
    shared = talk.hub
    shared.outside['L9'] = _said('L9', 'D1', 'Two thousand miles.')
    shared.outside_topics['D1'] = [(1, 'L9')]
    shared.masters = SimpleNamespace(place=lambda key: None)
    home = shared.home = Conversations(say, {'FormID': 'GREETINGS', 'EditorID': 'Greetings'}, 9, FORMS, shared)
    assert not talk.talk(prop, 0x0A000F01) and not home.talk(prop, 0x0A000F01)
    assert home.talk(prop, 0x0A000F01, True) and not home.talk('TES4Talk_Other', 0x0A000F02, True)
    step = next(iter(home.labels))
    assert step[0] == kind and [r['FormID'] for r in home._members(step, home._whole(step))] == ['L9']
    assert len(home.scenes) == 1 and b'FNV_Greetings_Scene0' in home.scenes[0]
    assert [sig for topic in home.topics for sig, _, _ in _records(topic)] == ['DIAL', 'INFO']


def test_a_scene_a_later_quests_line_starts_is_built_by_an_earlier_quest():
    """Quest two's scene names a scene quest one holds, and one's names another of its own: both built, once, and
    one no quest has lines for is asked of the masters' lines last, unless a master holds it; a scene the greetings
    built is not built again.
    See: docs/fork/fo4_pipeline.md#talk-order"""
    found, made, asked = {'Done': 9, 'Second': 2, 'NoLines': 4, 'Theirs': 5, 'Masters': 6}, [], []

    def quest(name: str, holds: dict) -> SimpleNamespace:
        """A Conversations stand-in building the scenes of `holds` {property: the property its lines name}."""
        def talk(prop: str, fid: int) -> bool:
            """Whether it holds `prop`, noted; what its lines name is added to `found`."""
            if prop in holds:
                made.append((name, prop, fid))
                found.update({holds[prop]: 3} if holds[prop] else {})
            return prop in holds
        return SimpleNamespace(talk=talk)
    quests = [quest('one', {'First': 'Own', 'Own': '', 'Done': ''}), quest('two', {'Second': 'First'})]
    builder = SimpleNamespace(scripts=SimpleNamespace(talks=found), counts=Counter(), in_masters={5})

    def borrowed(prop: str, fid: int, masters: bool) -> bool:
        """The greeting quest's talk() of the masters' lines: they have one of `Masters`."""
        asked.append((prop, fid, masters, len(made)))
        return prop == 'Masters'
    quest_talks(builder, quests, {'Done'}, SimpleNamespace(talk=borrowed))
    assert builder.counts == {'NoLines: no lines in the cell quests': 1, 'Theirs: no lines in the cell quests': 1}
    assert made == [('two', 'Second', 2), ('one', 'First', 3), ('one', 'Own', 3)]
    assert asked == [('NoLines', 4, True, 3), ('Masters', 6, True, 3)]
