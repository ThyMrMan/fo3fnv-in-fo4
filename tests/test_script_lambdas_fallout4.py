"""xNVSE lambdas and event handlers hoisted onto their script for Fallout 4.

See: docs/fork/fo4_plan_closing_drift.md#g18
"""

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.source.parser import Mode, parse
from script_convert.target import FALLOUT4, TARGET_ENV

#: (FormID, EditorID, signature) of the graph's records.
RECORDS = (('00000001', 'SomeRef', 'ACHR'), ('00000002', 'MyUDF', 'SCPT'), ('00000003', 'MyKey', 'KEYM'),
           ('00000004', 'DoorRef', 'REFR'), ('0000000F', 'Caps001', 'MISC'))


@pytest.fixture
def convert(monkeypatch):
    """A converter of a script's whole source on Fallout 4: its lines, stripped."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig

    def lines(source: str, extends: str = 'Quest') -> list:
        """`source` converted as an `extends` script."""
        return [line.strip() for line in ScriptConverter(xref).convert_standalone('T', source, extends, 'T').splitlines()]
    return lines


def _block(statements: str) -> str:
    """A script whose GameMode block is `statements`."""
    return f'scn T\nshort bDone\nbegin GameMode\n{statements}\nend\n'


def _function(lines: list, name: str) -> list:
    """The body of function `name`."""
    start = next(i for i, line in enumerate(lines) if line.startswith(f'Function {name}('))
    return lines[start + 1:lines.index('EndFunction', start)]


def test_both_spellings_parse_and_the_rest_of_the_line_stays():
    """A begin-function lambda and an arrow lambda on one line, then the next statement; filters keep their pairs."""
    tree = parse(_block('CallWhen (begin function {ref a}\nSomeRef.Enable\nend) ({} => bDone == 1)\nset bDone to 2\n'
                        'SetEventHandler "OnDeath" MyUDF "first"::SomeRef'), Mode.SCRIPT, False)
    assert [b.btype for b in tree.blocks] == ['gamemode', 'lambda', 'lambda']
    assert [a.text for a in tree.blocks[0].body[0].expr.args] == ['TES4Lambda1', 'TES4Lambda2']
    assert len(tree.blocks[0].body) == 3 and tree.blocks[0].body[2].expr.args[2].text == '"first"::SomeRef'
    assert 'a' in [v.name for v in tree.variables]


def test_a_delayed_lambda_is_a_function_started_on_its_own_thread(convert):
    """The call returns at once; the function waits, then runs the body on the script's variables."""
    out = convert(_block('CallAfterSeconds 5 (begin function {}\nplayer.additem Caps001 1\nset bDone to 1\nend)\n'
                         'CallAfterFrames 6 ({} => SomeRef.Enable)'))
    assert 'CallFunctionNoWait("TES4Lambda1", new Var[0])' in out and not any(';NE:' in line for line in out)
    body = _function(out, 'TES4Lambda1')
    assert body[0] == 'Utility.Wait(5.0000)' and body[-1] == 'bDone = 1'
    assert _function(out, 'TES4Lambda2') == ['Utility.Wait(0.1000)', 'SomeRef.EnableNoWait()']
    assert 'MiscObject Property Caps001 Auto Const' in out


def test_call_when_waits_for_its_condition(convert):
    """The function loops until the condition lambda's expression holds."""
    out = convert(_block('CallWhen (begin function {}\nSomeRef.Enable\nend) ({} => bDone == 1)'))
    assert _function(out, 'TES4Lambda1') == ['While !(bDone == 1)', 'Utility.Wait(0.1)', 'EndWhile', 'SomeRef.EnableNoWait()']


def test_an_event_handler_is_a_remote_event(convert):
    """The reference is registered and the script's handler tests the filters and calls the function or lambda."""
    out = convert(_block('SetEventHandler "OnDeath" MyUDF "first"::SomeRef "second"::PlayerRef\n'
                         'SetEventHandler "OnActivate" ({ref rDoor} => rDoor.Disable) "first"::DoorRef\n'
                         'SetEventHandlerAlt "ShowOff:OnAdd" MyUDF 1::MyKey 2::PlayerRef'))
    assert 'RegisterForRemoteEvent(SomeRef as Actor, "OnDeath")' in out
    at = out.index('Event Actor.OnDeath(Actor akSender, Actor akKiller)')
    assert out[at + 1:at + 3] == ['If akSender == SomeRef && akKiller == Game.GetPlayer()',
                                  'TES4_MyUDF.TES4Call(None, akSender, akKiller)']
    assert 'TES4Lambda1(akSender)' in out
    assert _function(out, 'TES4Lambda1') == ['rDoor = akArg0 as ObjectReference', 'rDoor.Disable()']
    assert 'RegisterForRemoteEvent(Game.GetPlayer(), "OnItemAdded")' in out and 'AddInventoryEventFilter(MyKey)' in out


@pytest.mark.parametrize('source', [
    _block('SetEventHandler "OnCellEnter" MyUDF "first"::DoorRef'),
    _block('SetEventHandler "OnDeath" MyUDF'),
    _block('SetEventHandler "OnDeath" MyUDF "first"::MyKey'),
    'scn T\nbegin Function {}\nCallAfterSeconds 5 (begin function {}\nSomeRef.Enable\nend)\nend\n',
])
def test_what_cannot_be_hoisted_stays_a_note(convert, source):
    """Not FO4's event, no reference, or a Global user function: a note."""
    out = convert(source)
    assert any(';NE:' in line for line in out) and not any(line.startswith('Function TES4Lambda') for line in out)
