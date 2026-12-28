"""Scripts compiled without the statements that cannot compile (#491).

See: docs/fork/fo4_script_compile.md#dropped-statements
"""

import pytest

from fo4_import.base import salvage as S

SCRIPT = '''ScriptName S extends Quest
Int Property Count Auto
Event OnTimer(int aiTimerID)
  Int left = Gone.Size()
  If Gone.IsInCombat()
    Count = 1
  EndIf
  While left > 0
    left = Gone.Next()
    Gone.Say()
  EndWhile
  Gone.Say()
  Return
EndEvent
'''


def line(text: str) -> int:
    """The number of SCRIPT's first line holding `text`."""
    return next(i for i, row in enumerate(SCRIPT.splitlines(), 1) if text in row)


def test_a_test_becomes_false_and_a_call_a_comment():
    """The blocks stay whole; a local keeps its declaration."""
    out, gone = S.without(SCRIPT, {line('Int left'), line('If Gone'), line('Gone.Say')})
    rows = out.splitlines()
    assert rows[line('Int left') - 1].startswith('  Int left  ;DROPPED: ')
    assert rows[line('If Gone') - 1].startswith('  If False  ;DROPPED: ')
    assert rows[line('Gone.Say') - 1] == ';DROPPED: Gone.Say()'
    assert gone == ['Int left = Gone.Size()', 'If Gone.IsInCombat()', 'Gone.Say()']


@pytest.mark.parametrize('text', ['Int Property', 'ScriptName', 'left = Gone.Next', 'Return', 'EndIf', 'EndEvent'])
def test_other_lines_leave_the_script_failed(text):
    """A declaration, a Return, a block's end, and an assignment in a loop, whose counter it may be."""
    assert S.without(SCRIPT, {line(text)}) is None


def compiler(bad: dict):
    """A compile_folder failing each script on its first line holding a text of `bad` ({text: message}) uncommented."""
    def compile_folder(folder, out_dir, imports):
        """One error per script and run, as an error can hide others."""
        log = ''
        for psc in folder.glob('*.psc'):
            rows = [row.split(';')[0] for row in psc.read_text(encoding='utf-8').splitlines()]
            hit = next(((n, why) for n, row in enumerate(rows, 1) for text, why in bad.items() if text in row), None)
            if hit:
                log += f'C:\\x\\{psc.name}({hit[0]},2): {hit[1]}\n'
            else:
                (out_dir / f'{psc.stem}.pex').write_bytes(b'pex')
        return log
    return compile_folder


def test_a_script_compiles_once_every_bad_statement_is_gone(tmp_path):
    """Round by round; its changed copy stays in the folder, the source is not touched."""
    source, out = tmp_path / 'S.psc', tmp_path / 'out'
    source.write_text(SCRIPT, encoding='utf-8')
    out.mkdir()
    done = S.compile_without([source], tmp_path / 'kept', out, 'heads', compiler({'If Gone': 'a', 'Gone.Say': 'b'}))
    assert done == {'s': ['If Gone.IsInCombat()', 'Gone.Say()', 'Gone.Say()']}
    assert source.read_text(encoding='utf-8') == SCRIPT and 'If False' in (tmp_path / 'kept' / 'S.psc').read_text()


def test_a_script_that_cannot_be_saved_leaves_no_copy(tmp_path):
    """Its bad line is a declaration."""
    source, out = tmp_path / 'S.psc', tmp_path / 'out'
    source.write_text(SCRIPT, encoding='utf-8')
    out.mkdir()
    assert S.compile_without([source], tmp_path / 'kept', out, '', compiler({'Property': 'a'})) == {}
    assert not list((tmp_path / 'kept').iterdir()) and not list(out.iterdir())
