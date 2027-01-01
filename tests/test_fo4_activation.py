"""Handlers that run before an activation, message boxes with a function, and SetEssential's two kinds of target.

See: docs/fork/nvse_script_language.md#before-activation
"""

import re
from pathlib import Path

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV

#: (FormID, EditorID, signature) of the graph's records.
RECORDS = (('00000004', 'BoxRef', 'REFR'), ('00000005', 'BoxBase', 'ACTI'), ('01001934', 'HopeLies', 'NPC_'),
           ('00000006', 'Stopper', 'SCPT'), ('00000007', 'Watcher', 'SCPT'), ('00000008', 'VincentRef', 'ACHR'),
           ('0000000F', 'Caps001', 'MISC'))
#: Handlers: one may stop the activation, one never does.
STOPPER = 'scn Stopper\nref rBy\nint iGoing\nbegin function {rBy, iGoing}\nif iGoing\nSetFunctionValue 0\nendif\nend\n'
WATCHER = 'scn Watcher\nref rBy\nint iGoing\nbegin function {rBy, iGoing}\nrBy.Disable\nend\n'
#: A registration as the converter writes it: on or off, the activated, by whom, still going, priority.
LISTEN = 'F3NV_Extender.ListenForActivation(Self, "TES4_T", "TES4On_preactivate_{}", {}, {}, {}, {}, {})'
SCRIPTS = Path(__file__).parents[1] / 'script_convert/static_scripts/fallout4'


@pytest.fixture
def convert(monkeypatch):
    """A converter of a script's whole source on Fallout 4: its lines, stripped."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig
    for name, text in (('stopper', STOPPER), ('watcher', WATCHER)):
        xref.user_functions.add(name, text)
    xref.user_functions.asked.add('stopper')

    def lines(source: str, name: str = 'T', extends: str = 'Quest') -> list:
        """`source` converted as the `extends` script `name`."""
        return [line.strip() for line in ScriptConverter(xref).convert_standalone(name, source, extends, name).splitlines()]
    return lines


def _block(statements: str, decls: str = '') -> str:
    """A script whose GameMode block is `statements`."""
    return f'scn T\n{decls}\nbegin GameMode\n{statements}\nend\n'


def _function(lines: list, name: str) -> list:
    """The body of function `name`."""
    start = next(i for i, line in enumerate(lines) if re.match(rf'(\w+ )?Function {name}\(', line))
    return lines[start + 1:lines.index('EndFunction', start)]


def test_a_handler_before_an_activation_is_the_dlls_listener(convert):
    """Filters count from 0, 2 is still going, the priority is 1 when left out; a removal names the same handler."""
    out = convert(_block('SetEventHandlerAlt "ShowOff:OnPreActivate" Stopper 0::BoxBase 1::PlayerRef 2::1 "priority"::3\n'
                         'SetEventHandlerAlt "ShowOff:OnPreActivate" Watcher 0::BoxRef\n'
                         'RemoveEventHandler "ShowOff:OnPreActivate" Watcher 0::BoxRef'))
    assert [line for line in out if 'ListenForActivation' in line] == [
        LISTEN.format('Stopper', True, 'BoxBase', 'Game.GetPlayer()', 1, 3),
        LISTEN.format('Watcher', True, 'BoxRef', 'None', -1, 1),
        LISTEN.format('Watcher', False, 'BoxRef', 'None', -1, 1).replace('Self, "TES4_T"', 'None, ""')]
    assert not any(';NE:' in line for line in out)


def test_only_a_result_of_0_stops_the_activation(convert):
    """The wrapper compares the result with 0, and answers no for a function that sets none."""
    out = convert(_block('SetEventHandlerAlt "ShowOff:OnPreActivate" Stopper 0::BoxRef\n'
                         'SetEventHandlerAlt "ShowOff:OnPreActivate" Watcher 0::BoxRef'))
    assert _function(out, 'TES4On_preactivate_Stopper') == ['Return TES4_Stopper.TES4Call(akCaller, akBy, aiGoing) == 0']
    assert _function(out, 'TES4On_preactivate_Watcher') == ['TES4_Watcher.TES4Call(akCaller, akBy, aiGoing)', 'Return False']


def test_a_handler_that_sets_no_result_reads_as_not_stopped(convert):
    """Its result starts at 1 when some script registers it, and at 0 if not."""
    assert 'Int TES4_Result = 1' in convert(STOPPER, 'Stopper')
    assert 'Int TES4_Result = 0' in convert(STOPPER.replace('Stopper', 'Other'), 'Other')


@pytest.mark.parametrize('line', [
    'SetEventHandlerAlt "ShowOff:OnPreActivate" ({ref a} => a.Disable) 0::BoxRef',
    'SetEventHandlerAlt "ShowOff:OnPreActivate" Stopper 9::BoxRef',
    'SetEventHandlerAlt "ShowOff:OnPreActivate" Nothing 0::BoxRef'])
def test_a_handler_the_dll_cannot_ask_stays_a_note(convert, line):
    """A lambda, a filter the event has not, and a name that is no function."""
    out = convert(_block(line))
    assert any(';NE:' in got for got in out) and not any('ListenForActivation' in got for got in out)


def test_the_polyfill_hands_an_activation_on_and_answers_it():
    """ActivationEvent always answers: the DLL holds the activation."""
    text = (SCRIPTS / 'overrides/TES4Polyfill.psc').read_text(encoding='utf-8')
    body = text.split('Function ActivationEvent(')[1].split('EndFunction')[0]
    assert body.rstrip().splitlines()[-1].strip() == 'F3NV_Extender.ActivationAnswered(aiHeld, stops)'


def test_a_message_box_gives_its_function_the_button(convert):
    """The text's specifiers are filled, and a format only the script knows is filled as it runs."""
    out = convert(_block('MessageBoxExAlt Watcher "^Title^You have %g caps.|Yes|No" iCaps\nMessageBoxExAlt Watcher sText iCaps',
                         'int iCaps\nstring_var sText'))
    boxes = [line for line in out if 'ButtonBox' in line]
    assert boxes[0].startswith('F3NV_Extender.ButtonBox("^Title^You have " + ') and '" caps.|Yes|No"' in boxes[0]
    assert boxes[1].startswith('F3NV_Extender.ButtonBox(F3NV_Extender.FormatText(sText, 1, (iCaps as String)), Self, ')
    assert _function(out, 'TES4On_button_Watcher') == ['TES4_Watcher.TES4Call(None, aiButton)']


def test_an_arrow_function_written_over_several_lines_ends_at_its_bracket(convert):
    """Its lines are the function's body, and what follows the bracket is the command's next argument."""
    out = convert(_block('MessageBoxExAlt ({int iBtn} => ; what it does\nPlayer.AddItem Caps001 1\nset n to iBtn\n) "Text|OK"\n'
                         'CallWhen ({} =>\nBoxRef.Disable\nset n to 2\n) ({} => n == 1)\nset n to 3', 'int n'))
    assert 'F3NV_Extender.ButtonBox("Text|OK", Self, "TES4_T", "TES4On_button_T_TES4Lambda1")' in out
    body = _function(out, 'TES4Lambda1')
    assert body[-1] == 'n = iBtn' and any('AddItem(Caps001, 1' in line for line in body)
    waits = _function(out, 'TES4Lambda2')
    assert waits[0] == 'While !(n == 1)' and waits[-1] == 'n = 2'
    assert 'n = 3' in out and not any(line.startswith(')') or ';NE:' in line for line in out)


def test_set_essential_on_a_form_id_and_on_a_variable(convert):
    """An ID of digits alone is its record, not a number; a variable holds a reference, whose base is set."""
    out = convert(_block('SetEssential 01001934 1\nset rWho to VincentRef\nSetEssential rWho 0\nset n to 1001934',
                         'ref rWho\nint n'))
    assert 'HopeLies.SetEssential(true)' in out and 'ActorBase Property HopeLies Auto Const' in out
    assert any(re.fullmatch(r'\(?rWho.*GetActorBase\(\)\.SetEssential\(false\)', line) for line in out), out
    assert 'n = 1001934' in out


def test_a_talker_is_destroyed_after_its_talk():
    """SetDestroyed on a talker in a talk leaves the engine flag to DestroyAfterTalk.

    See: docs/fork/fo4_pipeline.md#destroyed-talkers
    """
    text = (SCRIPTS / "overrides/TES4Polyfill.psc").read_text(encoding="utf-8")
    body = text.split("Function SetDestroyed(")[1].split("EndFunction")[0]
    assert (body.index("InConversation(akRef, None)") < body.index("DestroyAfterTalk\", args")
            < body.index("akRef.SetDestroyed(abDestroyed)"))
