"""A mod that gives a record another script converts the master's scripts that read its variables again.

See: docs/commentary/script_convert.md#rescripted-readers
"""
import pytest

from script_convert.context_setup import master_readers
from script_convert.cross_ref import CrossRefGraph

#: The master's: a trigger's script, one reading its variable, one calling through it, one naming it in a comment.
SCRIPTS = {'OldSCRIPT': 'scn OldSCRIPT|short state|short gone', 'ReaderSCRIPT': 'scn ReaderSCRIPT|if TrigREF.State == 0|endif',
           'CallerSCRIPT': 'scn CallerSCRIPT|TrigREF.Disable', 'NoteSCRIPT': 'scn NoteSCRIPT|; TrigREF.State',
           'GoneSCRIPT': 'scn GoneSCRIPT|if TrigREF.gone == 0|endif'}


def scripts(names: dict, first: int) -> list:
    """SCPT records of {EditorID: source, its lines split by |}, ids from `first`."""
    return [{'FormID': f'{first + n:08X}', 'EditorID': name, 'SCTX': text.replace('|', '\n')}
            for n, (name, text) in enumerate(names.items())]


@pytest.fixture
def graph(tmp_path):
    """(xref, own SCPT, chain SCPT) of a mod whose trigger 00000900 runs its own NewSCRIPT, not OldSCRIPT."""
    sets = {'Base.esm': (scripts(SCRIPTS, 0x800), '00000800', []),
            'Mod': (scripts({'NewSCRIPT': 'scn NewSCRIPT|short state'}, 0x01000800), '01000800', ['Base.esm'])}
    for name, (records, scri, masters) in sets.items():
        folder = tmp_path / name
        folder.mkdir()
        files = {'SCPT': [{**r, 'SCTX': r['SCTX'].replace('\n', '\\n'), 'SCHR.Type': '0'} for r in records],
                 'ACTI': [{'FormID': '00000900', 'EditorID': 'Trig', 'SCRI': scri}],
                 'REFR': [] if masters else [{'FormID': '00000A00', 'EditorID': 'TrigREF', 'NAME': '00000900'}]}
        for sig, rows in files.items():
            text = ''.join('---RECORD_BEGIN---\nSignature=%s\n%s\n---RECORD_END---\n'
                           % (sig, '\n'.join(f'{k}={v}' for k, v in row.items())) for row in rows)
            (folder / f'{sig}.txt').write_text(text, encoding='utf-8')
        (folder / '_HEADER.txt').write_text(''.join(f'Master[{n}]={m}\n' for n, m in enumerate(masters)), encoding='utf-8')
    xref = CrossRefGraph()
    xref.load_from_export(str(tmp_path / 'Mod'), workers=1)
    xref.build_ref_as_int_map(str(tmp_path / 'Mod/SCPT.txt'))
    return xref, sets['Mod'][0], sets['Base.esm'][0] + sets['Mod'][0]


def test_only_the_reader_of_a_variable_both_scripts_have_is_converted_again(graph):
    """Not a caller, not a comment, not a reader of a variable the new script lacks."""
    xref, own, chain = graph
    assert xref.rescripted == {'00000900': '00000800'}
    assert [r['EditorID'] for r in master_readers(own, chain, xref)] == ['ReaderSCRIPT']


def test_a_reader_the_mod_changes_itself_is_not_added(graph):
    """The mod's own version is converted already."""
    xref, own, chain = graph
    assert master_readers(own + [{'EditorID': 'readerscript'}], chain, xref) == []


def test_a_plugin_without_masters_adds_none(graph):
    """No record of its own can have had another script."""
    assert master_readers([], graph[2], CrossRefGraph()) == []
