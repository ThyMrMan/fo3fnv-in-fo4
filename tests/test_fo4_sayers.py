"""Who a converted script has say a topic, and the lines such a Say can play (fo4_import.spike.sayers).

See: docs/fork/fo4_pipeline.md#shared-said
"""
import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import radio as RA
from fo4_import.spike.line_order import LineOrder
from fo4_import.spike import records as R
from fo4_import.spike import say_topics as SAY
from fo4_import.spike.quest_scope import QuestScope
from fo4_import.spike.sayers import SELF, Sayers, said_greetings, shared_lines
from fo4_import.spike.script import PACKAGE, prefix, record_name
from fo4_import.spike.script_facts import facts
from script_convert.constants import papyrus_script_name
from tests.test_fo4_line_order import flat_order

#: Every record type the tests' plugin may hold; an empty file for one it does not.
KINDS = ('REFR', 'ACHR', 'ACRE', 'SCPT', 'PACK', 'NPC_', 'CREA', 'LVLN', 'LVLC', 'QUST', 'DIAL', 'INFO', 'FLST')


def export(folder, **records):
    """`folder` as an export of `records` {type: [KEY=VALUE lines of each]}."""
    for sig in KINDS:
        text = ''.join('---RECORD_BEGIN---\nSignature=%s\n%s\n---RECORD_END---\n' % (sig, '\n'.join(lines))
                       for lines in records.get(sig, ()))
        (folder / f'{sig}.txt').write_text(text, encoding='utf-8')
    return folder


def is_id(base: int, value: float = 1.0) -> str:
    """One raw FNV condition GetIsID(`base`) == `value`."""
    return struct.pack('<B3xfIIIII', 0, value, RA.GET_IS_ID, base, 0, 0, 0).hex()


def says(call: str, script: str = 'AScript') -> tuple:
    """(converted name, facts) of `script`, which makes one `call`."""
    return papyrus_script_name(script, prefix()).lower(), facts(f'  TES4Polyfill.SayWhenFree({call})')


def greeted(folder, script: tuple, *raw: str) -> list:
    """The numbers of the lines (one condition `raw` each) `script` greets with."""
    lines = [{'FormID': str(n), 'Condition[0].Raw': cond} for n, cond in enumerate(raw)]
    return [int(r['FormID']) for r in said_greetings(Sayers(folder, [script]), lines)]


def test_say_greeting_plays_the_lines_naming_its_speaker(tmp_path):
    """Only lines whose GetIsID == 1 names the base of the reference saying."""
    export(tmp_path, REFR=[['FormID=00000A00', 'EditorID=AndyREF', 'NAME=00000B00']])
    assert greeted(tmp_path, says('AndyREF, Greeting, Player'), is_id(0xB00), is_id(0xB00, 0.0), is_id(0xB01)) == [0]


def test_say_greeting_on_self_plays_the_lines_naming_the_scripts_actor(tmp_path):
    """Self is every base carrying the script (SCRI).
    See: docs/fork/fo4_pipeline.md#said-greeting
    """
    export(tmp_path, SCPT=[['FormID=00000800', 'EditorID=LepScript']],
           NPC_=[['FormID=00000B00', 'SCRI=00000800'], ['FormID=00000B01']])
    assert greeted(tmp_path, says('Self, GREETING, Player', 'LepScript'), is_id(0xB00), is_id(0xB01)) == [0]


def test_say_greeting_in_a_package_plays_the_lines_naming_who_holds_it(tmp_path):
    """A package's speaker is the actor listing it (The Pitt's John-John)."""
    export(tmp_path, PACK=[['FormID=00000D00']],
           NPC_=[['FormID=00000B00', 'AIPackage[0]=00000D00'], ['FormID=00000B01']])
    script = record_name(PACKAGE, '00000D00').lower(), says('akSpeakerRef, Greeting, TrogRef')[1]
    assert greeted(tmp_path, script, is_id(0xB00), is_id(0xB01)) == [0]


def test_a_speaker_told_only_in_play_leaves_the_rest_unknown(tmp_path):
    """A variable's speaker is unknown; the player is base 7; a script nobody carries and a package nobody lists or
    adds never say, one a script adds has a speaker told in play."""
    packs = [record_name(PACKAGE, fid).lower() for fid in ('00000D00', '00000D01')]
    export(tmp_path, PACK=[['FormID=00000D00', 'EditorID=Left'], ['FormID=00000D01', 'EditorID=Added']])
    adder = 'adder', facts('ScriptName Adder\nPackage Property Added Auto Const\n')
    sayers = Sayers(tmp_path, [says('trapVictim, Hit, None', 'Trap'), says('Game.GetPlayer(), Death, None', 'Dies'),
                               says('Self, Flee, None'), adder, (packs[0], says('akSpeakerRef, Idle, None')[1]),
                               (packs[1], says('akSpeakerRef, Alert, None')[1])])
    assert [sayers.bases(t) for t in ('hit', 'death', 'flee', 'idle', 'alert')] == [
        (set(), False), ({7}, True), (set(), True), (set(), True), (set(), False)]
    assert sayers.known[(SELF, says('Self, Flee, None')[0])] == set()


def _shared(folder, call: str, lines: list) -> dict:
    """shared_lines of topic Hit (00000D01) with `lines` (INFO, quest, condition or None), one `call` saying it; quest
    E1 has priority 10, E2 60; base B00 carries the script, B02 is templated on it through a leveled list's list."""
    export(folder, SCPT=[['FormID=00000800', 'EditorID=AScript']],
           NPC_=[['FormID=00000B00', 'SCRI=00000800'], ['FormID=00000B01'],
                 ['FormID=00000B02', 'ACBS.TemplateFlags=513', 'TPLT.Template=00000C01']],
           LVLN=[['FormID=00000C01', 'Entry[0].FormID=00000C02'], ['FormID=00000C02', 'Entry[0].FormID=00000B00']],
           QUST=[['FormID=000000E1', 'EditorID=Low', 'DATA.Priority=10'],
                 ['FormID=000000E2', 'EditorID=High', 'DATA.Priority=60']],
           DIAL=[['FormID=00000D01', 'EditorID=Hit']], INFO=[
               [f'FormID={fid}', 'ParentDIAL=00000D01', f'QSTI.Quest={quest}',
                *([f'Condition[0].Raw={raw}'] if raw else [])] for fid, quest, raw in lines])
    infos, script = list(SAY.export_records(folder, 'INFO')), says(call)
    say = object.__new__(SAY.SayTopics)
    say.export_dir, say.outside, say.theirs, say.quest_conditions = folder, [], {}, {}
    say.order = LineOrder(None, folder)
    say.dials = {r['FormID']: r for r in SAY.export_records(folder, 'DIAL')}
    say.lines, say.by_topic = {r['FormID']: r for r in infos}, {'00000D01': infos}
    say.sayers = Sayers(folder, [script])
    found = shared_lines(say, QuestScope(folder, dict([script])), list(SAY.export_records(folder, 'QUST')))
    return {name: ''.join(r['FormID'][-1] for r in kept) for name, kept in found.items()}


def test_a_topic_several_quests_share_keeps_the_lines_its_speaker_could_say(tmp_path):
    """The lines of a known speaker's base and of an actor templated on it, highest quest priority first; every line
    when the speaker is told only in play; a topic of one quest is left alone."""
    lines = [('00000001', '000000E1', is_id(0xB00)), ('00000002', '000000E1', is_id(0xB01)),
             ('00000003', '000000E2', None), ('00000004', '000000E2', is_id(0xB02))]
    for case, (call, some, kept) in enumerate((
            ('Self, Hit, None', lines, {'Hit': '341'}), ('trapVictim, Hit, None', lines, {'Hit': '3412'}),
            ('Self, Hit, None', lines[:2], {}), ('Self, Flee, None', lines, {}))):
        folder = tmp_path / str(case)
        folder.mkdir()
        assert _shared(folder, call, some) == kept


def test_a_said_copy_plays_only_while_its_quest_runs(monkeypatch):
    """copy_topics gives a script the one quest's own topic its speaker's lines share, else a copy of every line, each
    tested by its quest running; a game topic with a form is left alone.
    See: docs/fork/fo4_plugin_layout.md#dlc-master-topics
    """
    say = object.__new__(SAY.SayTopics)
    say.dials = {'00000D01': {'EditorID': 'Alarm'}, '00000D02': {'EditorID': 'Held'}, '00000D03': {'EditorID': 'Quiet'}}
    say.outside = [{'FormID': f'00000C0{n}', 'ParentDIAL': f'00000D0{n}', 'QSTI.Quest': '00000E01'} for n in (1, 2, 3)]
    say.quest_conditions, say.greeting_said = {'00000E01': [is_id(0xB00)]}, []
    say.sayers, say.order = SimpleNamespace(calls={'alarm': {}, 'held': {}}), flat_order()
    mine = [{'FormID': f'0000010{n}', 'ParentDIAL': '00000D09', 'QSTI.Quest': f'01000E0{n}'} for n in (1, 2)]
    say.lines, say.say_target = {r['FormID']: r for r in mine}, 0
    say.builder = SimpleNamespace(first_id=lambda key: key, new_id=len, counts=Counter(), in_masters={9},
                                  ids=SimpleNamespace(held=lambda fid: 9 if fid == 0xE01 else 0), fnv_id=lambda fid: 0x99)
    assert say.copy_topics({'Held': 1}, {'Hit': mine, 'Flee': mine[1:]}) == {
        'Alarm': 'DIAL said 00000D01', 'Hit': 'DIAL said 00000D09', 'Flee': 'DIAL 01000E02 00000D09'}
    assert [(key, edid, [r['FormID'] for r in lines]) for key, edid, lines in say.copied] == [
        ('said 00000D01', 'FNV_Alarm_Said', ['00000C01']), ('said 00000D09', 'FNV_Hit_Said', ['00000101', '00000102'])]
    assert SAY.raws(say.copied[0][2][0]) == [is_id(0xB00)]
    tests = []
    monkeypatch.setattr(say, 'info', lambda rec, forms, **more: tests.append(more['extra']) or b'I', raising=False)
    monkeypatch.setattr(SAY, 'pack_topic', lambda record, fid, infos: len(infos))
    assert say.said_copies(1, {0x01000E01: 0x55})[1] == [1, 2]
    assert tests == [R.pack_ctda(0, 1.0, SAY.QUEST_RUNNING, fid) if fid else b'' for fid in (0x99, 0x55, 0)]
