"""FNV's low-Intelligence dialogue: flagged lines test the player's Intelligence, and a topic's dim wording is a row
of the menu's links file.

See: docs/fork/fo4_pipeline.md#intelligence-lines
See: docs/fork/fo4_dialogue_menu_plan.md#dim-wording
"""

from types import SimpleNamespace

from fo4_import import dialogue_menu as D
from fo4_import.dialogue_menu import dim_wordings as W
from fo4_import.pipeline.export_index import own_records
from fo4_import.spike import conditions as C
from fo4_import.spike.say_topics import conditions_of, raws
from tools.validate.preflight import menus

#: A GetIsID test marked OR, as the game's own last conditions sometimes are.
OWN = '01000000000000803f4800000088e60e00000000000000000000000000'


def _export(folder, *lines: dict, setting: 'str | None' = '3'):
    """An export folder of `folder` holding INFO `lines` and, unless None, the Intelligence `setting`."""
    def text(sig: str, recs: list) -> str:
        """The export text of `recs`."""
        return ''.join('---RECORD_BEGIN---\n' + ''.join(f'{k}={v}\n' for k, v in {'Signature': sig, **r}.items())
                       + '---RECORD_END---\n\n' for r in recs)
    (folder / 'INFO.txt').write_text(text('INFO', lines), encoding='utf-8')
    if setting:
        gmst = {'FormID': '00000001', 'EditorID': 'iDialogueDummySpeakThisIntOrBelow', 'DATA.Value': setting}
        (folder / 'GMST.txt').write_text(text('GMST', [gmst]), encoding='utf-8')
    return folder


def _line(flags: int, *conds: str) -> dict:
    """An INFO with DATA.Flags2 `flags` and raw `conds`."""
    return {'FormID': '00000A00', 'DATA.Flags2': str(flags), 'ConditionCount': str(len(conds)),
            **{f'Condition[{i}].Raw': raw for i, raw in enumerate(conds)}}


def _tests(rec: dict) -> list:
    """[(function, parameter, type byte's comparison, value)] of `rec`'s conditions."""
    return [(c['func'], c['p1'], c['op_flags'] & 0xE0, c['value']) for c in map(C.parse, raws(rec))]


def test_a_low_line_asks_for_the_settings_intelligence_before_its_own_tests(tmp_path):
    """In front, so a last condition marked OR does not take it in."""
    line, = own_records(_export(tmp_path, _line(0x10, OWN)), 'INFO')
    assert _tests(line)[0] == ('GetActorValue', 9, 0xA0, 3.0) and raws(line)[1:] == [OWN]
    assert line['ConditionCount'] == '2'


def test_a_high_line_asks_for_more_and_the_program_says_four(tmp_path):
    """High Intelligence is above the number, 4 where no plugin sets it."""
    line, = own_records(_export(tmp_path, _line(0x21), setting=None), 'INFO')
    assert _tests(line) == [('GetActorValue', 9, 0x40, 4.0)]


def test_other_lines_stay_as_exported(tmp_path):
    """Say Once a Day alone adds nothing."""
    line, = own_records(_export(tmp_path, _line(1, OWN)), 'INFO')
    assert raws(line) == [OWN]


def test_the_test_converts_to_the_players_intelligence(tmp_path):
    """Fallout 4 gets GetValue Intelligence <= 3 on the player reference."""
    line, = own_records(_export(tmp_path, _line(0x10)), 'INFO')
    ctda = conditions_of(line, {('av', 9): 0x2C6}, {})
    body = ctda[6:]
    assert int.from_bytes(body[8:10], 'little') == C.FO4.index('GetValue')
    assert int.from_bytes(body[12:16], 'little') == 0x2C6 and int.from_bytes(body[24:28], 'little') == 0x14
    assert int.from_bytes(body[20:24], 'little') == 2


def _builder(folder):
    """A builder stand-in on export `folder`, its plugin's load index 2."""
    return SimpleNamespace(export_dir=folder, writer=SimpleNamespace(own_index=2))


def test_wordings_go_to_the_plugins_answers_and_to_topics_it_holds(tmp_path, monkeypatch):
    """A master's answer topic gets a row only when the plugin holds the FNV topic."""
    monkeypatch.setattr(W, 'dim_wordings', lambda: {'00000B01': 'Me fix.', '00000B02': 'Pizza.', '00000B03': 'Moo!'})
    _export(tmp_path)
    (tmp_path / 'DIAL.txt').write_text('---RECORD_BEGIN---\nSignature=DIAL\nFormID=00000B03\n---RECORD_END---\n',
                                       encoding='utf-8')
    answers = {0x02000801: '00000B01', 0x01000802: '00000B02', 0x01000803: '00000B03', 0x02000804: '00000B04'}
    assert W.wording_rows(_builder(tmp_path), answers) == [(0x02000801, 0x2C6, 3, 'Me fix.'),
                                                            (0x01000803, 0x2C6, 3, 'Moo!')]


def test_a_wording_row_has_six_columns_the_check_reads(tmp_path):
    """Answer topic, Intelligence, highest value, text; the links check reads it as a wording."""
    names = ['Fallout4.esm', 'FalloutNV.esm']
    path = D.write_links(tmp_path / 'x.txt', D.rows(names, [(0x01000900, 0x01000801)], [],
                                                    [(0x01000801, 0x2C6, 3, 'Me fix.')]))
    assert path.read_text(encoding='utf-8').splitlines()[-1] == 'FalloutNV.esm\t000801\tFallout4.esm\t0002C6\t3\tMe fix.'
    links, checks, wordings = menus.read_links(path, [n.lower() for n in names])
    assert (links, checks, wordings) == ([(0x01000900, 0x01000801)], [], [(0x01000801, 0x2C6)])
