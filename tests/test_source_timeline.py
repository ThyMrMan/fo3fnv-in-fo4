"""The shared timeline format: recorder lines and our Fallout 4 trace as typed, named events."""
import json

from fo4_import.base.ledger import ID, Ledger, ledger_path
from fo4_import.spike.cell import MADE_SITE
from fo4_import.spike.greet_once import SITE as DONE_SITE
from fo4_import.spike.npcs import ACHR_KEY
from tools.live import source_timeline as S

LINES = [
    '0|start|falloutnv|runtime 040020D0|xse 06030000',
    '1|mod|00|FalloutNV.esm',
    '1|mod|02|DeadMoney.esm',
    '100|gtime|0.5',
    '120|pos|00104C80|1.5|-2|3456|90',
    '130|topics|0010515C:00105159,0015EBF1:000000D4',
    '140|case|pete|failed|10|the menu did not take topic 0|again',
    '150|line|02001234|02005678|end',
    '155|done|VCG01|00104C1C|36',
    '160|newkind|a|b',
    '170|partial',
]


def write_export(folder):
    """A one-plugin export with two named records and one unnamed."""
    folder.mkdir(parents=True)
    (folder / 'NPC_.txt').write_text('---RECORD_BEGIN---\nSignature=NPC_\nFormID=00104C7F\nEditorID=GSEasyPete\n'
                                     '---RECORD_END---\n---RECORD_BEGIN---\nFormID=00104C80\nEditorID=\n'
                                     '---RECORD_END---\n', encoding='utf-8')
    (folder / 'DIAL.txt').write_text('FormID=00105159\nEditorID=GSEasyPeteTopic\n', encoding='utf-8')


def test_recorder_lines_become_typed_events():
    """Forms take their plugin from the run's `mod` lines, numbers their types, a text tail keeps its bars."""
    events = {e['k']: e for e in S.source_events(LINES)}
    assert events['pos'] == {'t': 120, 'gt': 12.0, 'k': 'pos', 'ref': 'FalloutNV.esm:104C80', 'x': 1.5, 'y': -2.0,
                             'z': 3456.0, 'heading': 90.0}
    assert events['topics']['topics'] == [['FalloutNV.esm:10515C', 'FalloutNV.esm:105159'],
                                          ['FalloutNV.esm:15EBF1', 'FalloutNV.esm:0000D4']]
    assert events['case']['why'] == 'the menu did not take topic 0|again' and events['case']['line'] == 10
    assert events['line']['speaker'] == 'DeadMoney.esm:001234'
    assert events['newkind']['fields'] == ['a', 'b'] and events['partial']['fields'] == []
    assert events['done']['quest'] == 'FalloutNV.esm:104C1C' and events['done']['stage'] == 36


def test_forms_are_named_from_the_export(tmp_path):
    """A form our export names gets its EditorID in the header; unnamed and unknown forms get none."""
    write_export(tmp_path / 'FalloutNV.esm')
    assert S.export_names('FalloutNV.esm', tmp_path) == {0x104C7F: 'GSEasyPete', 0x105159: 'GSEasyPeteTopic'}
    events = [{'k': 'chose', 'info': 'FalloutNV.esm:104C80', 'topic': 'FalloutNV.esm:105159'},
              {'k': 'topics', 'topics': [['FalloutNV.esm:104C7F', 'Gone.esm:000001']]}]
    assert S.named(events, tmp_path) == {'FalloutNV.esm:104C7F': 'GSEasyPete',
                                         'FalloutNV.esm:105159': 'GSEasyPeteTopic'}


def test_a_recording_round_trips_with_its_run_header(tmp_path):
    """The header carries the `.run.json` and the format; the events read back as written."""
    log = tmp_path / 'falloutnv_timeline.log'
    log.write_text('\n'.join(LINES) + '\n', encoding='utf-8')
    (tmp_path / 'falloutnv_timeline.log.run.json').write_text(json.dumps({'game': 'falloutnv'}), encoding='utf-8')
    rows = S.convert_source(log, tmp_path / 'no_export')
    header, events = S.read(S.write(rows, tmp_path / 'out.jsonl.gz'))
    assert header['format'] == S.FORMAT and header['game'] == 'falloutnv' and header['names'] == {}
    assert events == rows[1:]


def test_a_fallout4_trace_names_our_plugins_forms_by_their_source(tmp_path):
    """Forms in our plugin's slot become source records, Fallout4.esm's stay its own; time starts at 0 ms."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('[12/02/2026 - 10:00:00AM] TES4TRACE|10.5|stage|[Quest < (0A104C66)>]|5|set|5\n'
                   '[12/02/2026 - 10:00:01AM] TES4TRACE|11.25|line|[Actor < (0A104C80)>]|0010515C|BEGIN\n'
                   '[12/02/2026 - 10:00:01AM] TES4TRACE|11.5|cell|[Cell < (00000E3D)>]\n', encoding='utf-8')
    header, *events = S.convert_trace(log, 'FalloutNV.esm', export=tmp_path)
    assert header['slot'] == '0A'
    assert events[0] == {'t': 0, 'gt': None, 'k': 'stage', 'quest': 'FalloutNV.esm:104C66', 'asked': 5,
                         'set': 'set', 'stage': 5}
    assert events[1]['info'] == 'FalloutNV.esm:10515C' and events[1]['phase'] == 'begin' and events[1]['t'] == 750
    assert events[2]['fields'] == ['Fallout4.esm:000E3D']


def test_a_fallout4_line_names_the_speakers_package(tmp_path):
    """A line begun names its scene, whether it talks with the player, and the speaker's package as a source form."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text("[12/02/2026 - 10:00:01AM] TES4TRACE|11.25|line|[Actor < (0A104C80)>] 'Pete'|0010515C|Begin|"
                   'scene None|talking False|package [Package <FNV_X (0A104C1E)>]|furniture None\n', encoding='utf-8')
    event = S.convert_trace(log, 'FalloutNV.esm', export=tmp_path)[1]
    assert event['package'] == 'FalloutNV.esm:104C1E' and event['talking'] == 'talking false'


def test_a_placed_actors_made_id_is_named_by_the_builds_ledger(tmp_path):
    """Our placed actor's made ID becomes the source reference its ledger key names; a Dialogue package's done copy
    becomes that package."""
    built = tmp_path / 'FalloutNV.esm'
    ledger = Ledger(ledger_path(built))
    ledger.put(ID, MADE_SITE, ACHR_KEY.format('00104C0F'), 0xEA88E8)
    ledger.put(ID, DONE_SITE, 0x105BD2, 0xEAACB3)
    ledger.save()
    assert S.made_ids(built)[0xEAACB3] == 0x105BD2
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('[12/02/2026 - 10:00:00AM] TES4TRACE|1|stage|[Quest < (0A104C66)>]|5|set|5\n'
                   '[12/02/2026 - 10:00:01AM] TES4TRACE|2|line|[Actor < (0AEA88E8)>]|0010515C|BEGIN\n', encoding='utf-8')
    header, *events = S.convert_trace(log, 'FalloutNV.esm', export=tmp_path, built=built)
    assert events[1]['speaker'] == 'FalloutNV.esm:104C0F'


def test_the_schema_lists_every_kind():
    """The schema names each recorder kind's fields, and the units."""
    schema = S.schema()
    assert set(schema['original']) == set(S.KINDS) and schema['original']['pos']['heading'] == 'float'
    assert schema['format'] == S.FORMAT and 'gt' in schema['units']
