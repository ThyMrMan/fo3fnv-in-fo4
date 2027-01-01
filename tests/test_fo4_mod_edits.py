"""A mod's edits of its masters' records in FO4: whichever plugin loads last wins (line_edits, held_keys, master_forms)."""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.base import quest_tree
from fo4_import.base.ledger import Ledger, LedgerWriter, ledger_path
from fo4_import.base.master_ledgers import MasterLedgers
from fo4_import.base.master_overrides import held_by
from fo4_import.base.source_ids import master_ledgers
from fo4_import.base.vmad import info_with, object_scripts
from fo4_import.base.writer import GRP_QUEST_CHILDREN, GRP_TOPIC_CHILDREN, pack_fo4_record, pack_quest, pack_topic
from fo4_import.pipeline import export_index as X
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.expressions import SAD, line_faces
from fo4_import.spike.held_keys import Holds
from fo4_import.spike.line_edits import NEVER, LineEdits, living
from fo4_import.spike.master_forms import master_forms
from fo4_import.spike.master_talk import scene_topics
from fo4_import.spike.say_once import STAGE_DONE
from fo4_import.spike.npcs import MADE_SITE
from fo4_import.spike.say_topics import Said, moved_lines, raws
from fo4_import.spike.script import FRAGMENT, record_name
from fo4_import.spike.script_links import ScriptLinks
from fo4_import.spike.skill_tags import KNAM, Tag
from fo4_import.spike.speech_checks import CHECK_SCRIPT
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

GAME, MOD = 'FalloutNV.esm', 'Mod.esp'
TALK, OTHER, DIAL, SCENE = '0000A000', '0000A001', '0000B000', 0x01000C00
#: The game's lines: said once, said in two places, and its topic's option.
HELLO, TWICE = '00000101', '00000102'
STAGE = C.FO4.index('GetStage')
SCIENCE = C.FNV_AV_NAMES.index('Science')


# ---------------------------------------------------------------------------
# A game, its build, and a mod
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _fresh_exports():
    """No export folder of an earlier test."""
    X.export_masters.cache_clear()


def _records(folder, sig: str, records: list) -> None:
    """Write export `folder`'s `sig`.txt of `records` (dicts of KEY=VALUE)."""
    blocks = [''.join(f'{k}={v}\n' for k, v in {'Signature': sig, **r}.items()) for r in records]
    (folder / f'{sig}.txt').write_text(''.join(f'---RECORD_BEGIN---\n{b}---RECORD_END---\n' for b in blocks),
                                       encoding='utf-8')


def _plugin(root, name: str, masters: list, **types):
    """Export folder `name` under `root` with `masters` and `types` {signature: records}."""
    folder = root / name
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    for sig, records in types.items():
        _records(folder, sig, records)
    return folder


def _line(fid: str, text: str, conds: tuple = (), **more) -> dict:
    """FNV line `fid` of the game's topic saying `text` on raw conditions `conds`."""
    return {'FormID': fid, 'ParentDIAL': DIAL, 'QSTI.Quest': TALK, 'ResponseCount': '1',
            'Response[0].ResponseText': text, 'ConditionCount': str(len(conds)),
            **{f'Condition[{i}].Raw': raw for i, raw in enumerate(conds)}, **more}


def _tests(conds: list) -> bytes:
    """One GetStage for each raw FNV condition of `conds`, against its number."""
    return b''.join(R.pack_ctda(0, float(int(raw, 16)), STAGE, 0x800) for raw in conds)


def _converted(rec: dict, _form_map: dict, _marked: bool, **_where) -> Said:
    """SayTopics.converted without a build: a line's texts and _tests."""
    texts = tuple(rec[f'Response[{i}].ResponseText'] for i in range(int(rec.get('ResponseCount', 0))))
    return Said(texts, (), _tests(raws(rec)), b'', (), 0, line_faces(rec), ())


def _tag(rec: dict) -> 'Tag | None':
    """A line's tag: a check of 30 of the skill its KNAM names."""
    return Tag(rec[KNAM], (SCIENCE, 30), numbered=True) if KNAM in rec else None


def _game(root, shows: str = '[Speech] Ask.') -> tuple:
    """(built game plugin, {place: INFO}, its option): HELLO answers in a scene, TWICE answers and barks, each INFO
    closed by a condition its own scene needs."""
    game = LedgerWriter(masters=['Fallout4.esm'], is_esm=True)
    game.use_ledger(Ledger(ledger_path(root / GAME)))
    places = {name: game.derive_formid(MADE_SITE, f'INFO {name}') for name in (
        f'{HELLO} 1 at answer 1', f'{TWICE} 1 at answer 1', f'{TWICE} 1 at bark', f'option 1 {DIAL}')}
    scene_test = R.pack_ctda(0, 77.0, STAGE, 0x801)
    texts = {HELLO: ('Hello.', ['10']), TWICE: ('Twice.', ['20'])}
    infos = [R.pack_info(fid, 0, (texts[name[:8]][0],), _tests(texts[name[:8]][1]) + scene_test, scene=SCENE, phase='Menu',
                         forced_alias=0) for name, fid in places.items() if not name.startswith('option')]
    option = places[f'option 1 {DIAL}']
    infos.append(R.pack_info(option, 0, ('Ask.',), prompt=shows))
    topic = pack_topic(pack_fo4_record('DIAL', 0x01000B00, 0, pack_subrecord('EDID', b'T\0')), 0x01000B00, infos)
    game.add_record('QUST', pack_quest(pack_fo4_record('QUST', 0x01000A00, 0, pack_subrecord('EDID', b'Q\0')), 0x01000A00,
                                       topics=[topic]))
    (root / 'built').mkdir()
    game.write(str(root / 'built' / GAME))
    game.ledger.save()
    return root / 'built' / GAME, places


def _edits(tmp_path, lines: list, leads: tuple = (R.INFO_END_SCENE, None), voiced: tuple = (), shows: str = '[Speech] Ask.',
           scripts=None, **types) -> tuple:
    """({place: the INFO's subrecords as the mod holding `lines` (and `types`) writes it}, its edits, the
    places); the mod's build says `voiced` and has `scripts`; the option `shows` a text."""
    game = _plugin(tmp_path, GAME, [], INFO=[_line(HELLO, 'Hello.', ('10',)), _line(TWICE, 'Twice.', ('20',))],
                   DIAL=[{'FormID': DIAL, 'FULL': 'Ask.'}], QUST=[{'FormID': TALK, 'EditorID': 'Q'}])
    mod = _plugin(tmp_path, MOD, [GAME], INFO=lines, **types)
    path, places = _game(tmp_path, shows)
    writer = LedgerWriter(masters=['Fallout4.esm', GAME], is_esm=True)
    held = held_by([path], writer.masters)
    writer.use_master_ledgers(MasterLedgers(master_ledgers(writer.masters, (game.parent,)), hold=held))
    builder = SimpleNamespace(built=[path], export_dir=mod, writer=writer, masters=writer.masters, in_masters=held,
                              counts=Counter(), scripts=scripts)
    say = SimpleNamespace(lines={r['FormID']: r for r in lines if 'ResponseCount' in r}, say_target=0x900,
                          outside=[r for r in X.export_records(mod, 'INFO') if r['FormID'] not in {x['FormID'] for x in lines}],
                          quest_conditions={r['FormID']: raws(r) for r in X.export_records(mod, 'QUST')},
                          voiced=list(voiced), checks=[], tags=SimpleNamespace(of=_tag),
                          dials={r['FormID']: r for r in X.export_records(mod, 'DIAL')}, converted=_converted,
                          vmad=lambda rec, marked: object_scripts([(f'TIF_{rec["FormID"]}', {}, {}), *marked]))
    edits = LineEdits(builder, say)
    edits.plan(SimpleNamespace(leads=lambda rec, topic: leads), {('av', SCIENCE): 0x02000040})
    names = {fid: name for name, fid in places.items()}
    return {names[fid]: subrecords(rec[24:]) for fid, rec in edits.records.items()}, edits, places


def _of(subs: list, *tags: bytes) -> list:
    """The data of `subs`' subrecords of `tags`."""
    return [data for tag, data in subs if tag in tags]


# ---------------------------------------------------------------------------
# A line's edits
# ---------------------------------------------------------------------------
def test_a_reworded_line_is_reworded_in_every_place_the_master_says_it(tmp_path):
    """Both of the master's INFOs of the line get the mod's text; their conditions, scene and own test stay, and the
    line the mod does not hold is not written."""
    found, _, _ = _edits(tmp_path, [_line(TWICE, 'Two times.', ('20',))])
    assert sorted(found) == [f'{TWICE} 1 at answer 1', f'{TWICE} 1 at bark']
    for subs in found.values():
        assert _of(subs, b'NAM1') == [b'Two times.\0']
        assert _of(subs, b'TSCE') == [struct.pack('<I', SCENE)]
        assert [struct.unpack_from('<f', data, 4)[0] for data in _of(subs, b'CTDA')] == [32.0, 77.0]


def test_a_line_the_mod_gives_another_emotion_shows_it(tmp_path):
    """The master's INFO keeps its text and takes the face."""
    sad = {**_line(HELLO, 'Hello.', ('10',)), 'Response[0].EmotionType': '4', 'Response[0].EmotionValue': '50'}
    subs = _edits(tmp_path, [sad])[0][f'{HELLO} 1 at answer 1']
    assert _of(subs, b'NAM1') == [b'Hello.\0'] and struct.unpack_from('<I', _of(subs, b'TRDA')[0])[0] == SAD


def test_a_lines_changed_conditions_replace_its_own_and_leave_the_scenes(tmp_path):
    """The mod's test in place of the master's, the test the master's build closed the INFO with after it."""
    found, _, _ = _edits(tmp_path, [_line(HELLO, 'Hello.', ('30', '40'))])
    subs = found[f'{HELLO} 1 at answer 1']
    assert [struct.unpack_from('<f', data, 4)[0] for data in _of(subs, b'CTDA')] == [48.0, 64.0, 77.0]
    assert _of(subs, b'NAM1') == [b'Hello.\0']


def test_an_edit_fo4_has_no_place_for_writes_nothing(tmp_path):
    """A changed field no converter reads: counted, no override."""
    found, edits, _ = _edits(tmp_path, [_line(HELLO, 'Hello.', ('10',), SomeField='1')])
    assert found == {} and edits.builder.counts['master lines whose edit changes nothing here'] == 1


def test_a_line_the_mod_makes_end_the_talk_ends_its_scene_where_it_answers(tmp_path):
    """Goodbye added: the answer loses the scene it started and ends its own; a bark of the line leads nowhere, so
    keeps what it had."""
    found, _, _ = _edits(tmp_path, [_line(TWICE, 'Twice.', ('20',), **{'DATA.Flags': '1'})])
    assert list(found) == [f'{TWICE} 1 at answer 1']
    subs = found[f'{TWICE} 1 at answer 1']
    assert not _of(subs, b'TSCE', b'INTV', b'ALFA')
    assert struct.unpack_from('<H', _of(subs, b'ENAM')[0])[0] & R.INFO_END_SCENE


def test_a_result_script_the_mod_adds_runs_on_the_masters_line(tmp_path):
    """The mod's fragments go on the INFO, everything else staying."""
    found, _, _ = _edits(tmp_path, [_line(HELLO, 'Hello.', ('10',), **{'ResultScript[0].SCTX': 'x'})])
    subs = found[f'{HELLO} 1 at answer 1']
    assert subs[0][0] == b'VMAD' and f'TIF_{HELLO}'.encode() in subs[0][1]
    assert _of(subs, b'NAM1') == [b'Hello.\0'] and _of(subs, b'TSCE')


def test_a_line_whose_script_gains_a_property_gets_it_with_its_source_unchanged(tmp_path):
    """The Unofficial Patch's Three Dog lines: their own scripts keep counters the master's do not."""
    links = ScriptLinks(None, None, None)
    name = record_name(FRAGMENT, HELLO)
    links.folders = [tmp_path / 'own', tmp_path / 'master']
    for folder, more in zip(links.folders, ('GlobalVariable Property TES4QVar_Q_v Auto Const\n', '')):
        folder.mkdir()
        (folder / f'{name}.psc').write_text(f'Quest Property Q Auto Const\n{more}', encoding='utf-8')
    line = [_line(HELLO, 'Hello.', ('10',))]
    found, _, _ = _edits(tmp_path, line, scripts=SimpleNamespace(links=links))
    assert links.line_adds(name) == {'TES4QVar_Q_v'} and links.line_adds(record_name(FRAGMENT, TWICE)) == set()
    assert _of(found[f'{HELLO} 1 at answer 1'], b'VMAD') == [object_scripts([(f'TIF_{HELLO}', {}, {})])]


def test_a_renamed_topic_renames_the_masters_option(tmp_path):
    """The option keeps its record, and its tag."""
    found, _, _ = _edits(tmp_path, [_line(HELLO, 'Hi.', ('10',))], DIAL=[{'FormID': DIAL, 'FULL': 'Ask nicely.'}])
    subs = found[f'option 1 {DIAL}']
    assert _of(subs, b'RNAM') == [b'[Speech] Ask nicely.\0'] and _of(subs, b'NAM1') == [b'Ask nicely.\0']


def test_a_line_the_mod_deletes_is_never_said(tmp_path):
    """The master's INFO stays, first testing what never passes."""
    found, _, _ = _edits(tmp_path, [{'FormID': HELLO, 'RecordFlags': '32'}])
    assert list(found) == [f'{HELLO} 1 at answer 1']
    subs = found[f'{HELLO} 1 at answer 1']
    assert next(s for s in subs if s[0] == b'CTDA') == NEVER[0] and _of(subs, b'NAM1') == [b'Hello.\0']


def test_a_quests_new_conditions_reach_the_lines_the_mod_does_not_hold(tmp_path):
    """The mod gives the quest a condition and holds no line: each of the game's INFOs of it gets the condition after
    its line's own, before its scene's."""
    quest = {'FormID': TALK, 'EditorID': 'Q', 'ConditionCount': '1', 'Condition[0].Raw': '30'}
    found, _, _ = _edits(tmp_path, [], QUST=[quest])
    assert {name: [struct.unpack_from('<f', data, 4)[0] for data in _of(subs, b'CTDA')]
            for name, subs in found.items()} == {
        f'{HELLO} 1 at answer 1': [16.0, 48.0, 77.0],
        **{f'{TWICE} 1 at {place}': [32.0, 48.0, 77.0] for place in ('answer 1', 'bark')}}


def test_a_line_moved_to_another_topic_is_said_where_the_mod_says_it_alone(tmp_path):
    """TWICE goes to another topic, where the mod's build has an INFO of its own; the bark it still says stays."""
    moved = _line(TWICE, 'Twice.', ('20',), ParentDIAL='0000B001')
    game = tmp_path / 'first'
    game.mkdir()
    bark = _game(game)[1][f'{TWICE} 1 at bark']
    found, _, _ = _edits(tmp_path, [moved], voiced=((0x02000900, moved), (bark, moved)))
    assert list(found) == [f'{TWICE} 1 at answer 1']
    assert (b'CTDA', NEVER[0][1]) in found[f'{TWICE} 1 at answer 1']
    (tmp_path / 'unsaid').mkdir()
    assert not _edits(tmp_path / 'unsaid', [moved])[0]


def test_a_line_is_moved_when_its_topic_is_not_the_one_the_oldest_master_has_it_in(tmp_path):
    """The DLC moves TWICE and a mod over both leaves it there: its key is still the DLC's, by the new topic. A line
    in its old topic and one no master holds are not moved."""
    there, own = _line(TWICE, 'Two.', ParentDIAL='0000B001'), _line('02000101', 'New.', ParentDIAL='0000B001')
    _plugin(tmp_path, GAME, [], INFO=[_line(HELLO, 'Hello.'), _line(TWICE, 'Twice.')])
    _plugin(tmp_path, 'Dlc.esm', [GAME], INFO=[there])
    mod = _plugin(tmp_path, MOD, [GAME, 'Dlc.esm'])
    lines = {rec['FormID']: rec for rec in (_line(HELLO, 'Howdy.'), there, own)}
    assert moved_lines(mod, lines) == {TWICE}


def test_a_skill_check_the_mod_adds_tags_the_option_and_counts_when_said(tmp_path):
    """HELLO becomes a Science 30 check: its option shows it, its answer counts it and has the menu DLL's row."""
    found, edits, places = _edits(tmp_path, [_line(HELLO, 'Hello.', ('10',), **{KNAM: 'Science'})], shows='Ask.')
    assert edits.say.checks == [(places[f'{HELLO} 1 at answer 1'], 0x02000040, 30)]
    assert _of(found[f'option 1 {DIAL}'], b'RNAM', b'NAM1') == [b'[Science 30] Ask.\0'] * 2
    assert CHECK_SCRIPT.encode() in _of(found[f'{HELLO} 1 at answer 1'], b'VMAD')[0]


def test_the_edits_are_written_under_the_masters_quest_and_topic(tmp_path):
    """The quest and topic the master holds the line in, as the master's own records, with the edited line alone;
    the copy the mod's build made of it goes."""
    _, edits, places = _edits(tmp_path, [_line(HELLO, 'Hi.', ('10',))])
    writer, fid = edits.builder.writer, places[f'{HELLO} 1 at answer 1']
    copy = pack_topic(pack_fo4_record('DIAL', 0x02000900, 0, b''), 0x02000900, [R.pack_info(fid, 0, ('Copy.',))])
    writer.add_record('QUST', pack_quest(pack_fo4_record('QUST', 0x02000901, 0, b''), 0x02000901, topics=[copy]))
    assert edits.apply() == {fid}
    writer.write(str(tmp_path / 'built' / MOD))
    data = (tmp_path / 'built' / MOD).read_bytes()
    infos = [(rec.form_id, stack.of_type(GRP_QUEST_CHILDREN).label_fid, stack.of_type(GRP_TOPIC_CHILDREN).label_fid)
             for rec, stack in quest_tree.held(data, b'INFO')]
    assert infos == [(fid, 0x01000A00, 0x01000B00)]


def test_a_line_is_compared_with_the_last_master_not_deleting_it(tmp_path):
    """The DLC rewords HELLO and deletes TWICE: HELLO as the DLC has it, TWICE as the game does; both under the
    quest conditions of the last master, whose build put them on every line."""
    quest = lambda raw: {'FormID': TALK, 'EditorID': 'Q', 'ConditionCount': '1', 'Condition[0].Raw': raw}
    _plugin(tmp_path, GAME, [], INFO=[_line(HELLO, 'Hello.'), _line(TWICE, 'Twice.')], QUST=[quest('10')])
    _plugin(tmp_path, 'Dlc.esm', [GAME], INFO=[_line(HELLO, 'Howdy.'), {'FormID': TWICE, 'RecordFlags': '32'}])
    _plugin(tmp_path, 'Late.esm', [GAME, 'Dlc.esm'], QUST=[quest('20')])
    mod = _plugin(tmp_path, MOD, [GAME, 'Dlc.esm', 'Late.esm'])
    found = living(mod)
    assert found[HELLO]['Response[0].ResponseText'] == 'Howdy.' and raws(found[HELLO]) == ['20']
    assert found[TWICE]['Response[0].ResponseText'] == 'Twice.'


# ---------------------------------------------------------------------------
# What a mod's edit reaches, and what its conditions name
# ---------------------------------------------------------------------------
def test_a_generated_record_is_the_mods_edit_when_its_key_names_a_record_the_mod_holds(tmp_path):
    """By FormID or EditorID; a record of its own is no edit, and dialogue is line_edits'."""
    _plugin(tmp_path, GAME, [])
    mod = _plugin(tmp_path, MOD, [GAME], WEAP=[{'FormID': '00001234', 'EditorID': 'WeapVarmint'},
                                               {'FormID': '01000800', 'EditorID': 'WeapOwn'}])
    holds = Holds(mod)
    assert holds('FNV gun', '00001234 grip') and holds('FNV gun', (0x1234, 2)) and holds('FNV gun', 'mod weapvarmint 1')
    assert not holds('FNV gun', '00001235 grip') and not holds('FNV gun', 'WeapOwn') and not holds('FNV gun', '01000800')
    assert holds(MADE_SITE, 'NPC_ 00001234') and not holds(MADE_SITE, 'INFO 00001234 1 at answer 1')


def test_a_condition_naming_what_only_the_master_holds_keeps_the_masters_form(tmp_path):
    """A tested faction the built master holds maps to it; one it never built, and one of the mod's own, do not."""
    faction = lambda fid: struct.pack('<B3xfIIIII', 0, 1.0, C.FNV.index('GetInFaction'), fid, 0, 0, 0).hex()
    mod = _plugin(tmp_path, MOD, [], QUST=[])
    ids = SimpleNamespace(held=lambda fnv: 0x01000000 | fnv, is_own=lambda fnv: fnv >> 24 == 1)
    builder = SimpleNamespace(in_masters=frozenset({0x01001000}), ids=ids, script_vars={}, writer=None)
    line = _line(HELLO, 'Hello.', tuple(faction(fid) for fid in (0x1000, 0x1001, 0x01000800)))
    assert master_forms(builder, mod, [line]) == {0x1000: 0x01001000}
    assert master_forms(SimpleNamespace(in_masters=None), mod, [line]) == {}


def test_a_scene_tells_which_topic_each_phase_plays():
    """Two phases, an NPC's line then the player's menu, of one quest; a phase's start conditions change nothing."""
    actions = [R.pack_dialogue_action(1, 0, 0x901, 0), R.pack_player_dialogue(2, 0, (0x902, 0, 0, 0), (0x903, 0, 0, 0), 1)]
    body = R.pack_scen(0x900, 'S', 0xA00, 0, actions, 0, phases=('Walk', 'Menu'),
                       starts={'Menu': R.pack_ctda(0, 1.0, STAGE_DONE, 0xA00, 1)})[24:]
    assert scene_topics(body) == ([(0x901, 'Walk', 0), (0x902, 'Menu', 1)], 0xA00)


# ---------------------------------------------------------------------------
# The records underneath
# ---------------------------------------------------------------------------
def _info(fid: int) -> bytes:
    """An INFO record alone."""
    return pack_fo4_record('INFO', fid, 0, b'')


def _shape(quest: bytes) -> list:
    """(signature, FormID) of each record of packed `quest`, in order."""
    return [(rec.sig, rec.form_id) for rec, _ in walk(quest, bodies=(), span=(0, len(quest)))]


def test_a_line_added_to_a_packed_quest_goes_to_its_topic_and_a_new_topic_before_the_scenes():
    """Taking the only line out of a topic takes its group too, and the other way round."""
    dial = lambda fid: pack_fo4_record('DIAL', fid, 0, b'')
    scene = pack_fo4_record('SCEN', 9, 0, b'')
    quest = pack_quest(pack_fo4_record('QUST', 1, 0, b''), 1, topics=[pack_topic(dial(2), 2, [_info(20)])], scenes=[scene])
    more = quest_tree.with_infos(quest, {2: [_info(21)], 3: [_info(30)]}, {3: dial(3)})
    assert _shape(more) == [(b'QUST', 1), (b'DIAL', 2), (b'INFO', 20), (b'INFO', 21), (b'DIAL', 3), (b'INFO', 30), (b'SCEN', 9)]
    bare = quest_tree.without(quest, frozenset({20}))
    assert bare == pack_quest(pack_fo4_record('QUST', 1, 0, b''), 1, topics=[dial(2)], scenes=[scene])
    assert quest_tree.with_infos(bare, {2: [_info(20)]}, {}) == quest


def test_a_lines_helper_scripts_are_replaced_and_the_masters_others_kept():
    """The managed script goes with the mod's in its place; an unmanaged one stays; nothing left is no VMAD."""
    kept = object_scripts([('Once', {'Marks': 5}, {}), ('Other', {}, {})])
    assert info_with(kept, object_scripts([('Loop', {}, {})]), frozenset({'Once', 'Loop'}), False) == object_scripts(
        [('Other', {}, {}), ('Loop', {}, {})])
    assert info_with(object_scripts([('Once', {}, {})]), b'', frozenset({'Once'}), True) == b''
