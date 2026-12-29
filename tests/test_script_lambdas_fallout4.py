"""xNVSE lambdas and event handlers hoisted onto their script for Fallout 4.

See: docs/fork/fo4_plan_closing_drift.md#g18
"""

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.source.parser import Mode, parse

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


def test_a_delayed_lambda_keeps_a_record_it_is_given(convert):
    """A parameter the lambda only hands on may be a record, and stays a Form; one it moves is a reference."""
    out = convert(_block('CallAfterSeconds 5 (begin function {ref rOne, ref rTwo}\nset bDone to GetObjectType rOne\n'
                         'rTwo.MoveTo SomeRef\nend) 0 Caps001 SomeRef'))
    body = _function(out, 'TES4Lambda1')
    assert body[1:3] == ['rOne = akArg0', 'rTwo = akArg1 as ObjectReference']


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
    _block('SetEventHandler "OnActivate" MyUDF'),
    _block('SetEventHandler "OnActivate" MyUDF "first"::MyKey'),
])
def test_what_cannot_be_hoisted_stays_a_note(convert, source):
    """Not FO4's event, or no reference: a note."""
    out = convert(source)
    assert any(';NE:' in line for line in out) and not any(line.startswith('Function TES4Lambda') for line in out)
def _udf(statements: str, takes: str = 'ref rA') -> str:
    """A user function taking `takes` whose body is `statements`."""
    return f'scn T\nint i\nfloat fD\nbegin function {{ {takes} }}\n{statements}\nend\n'


def test_a_delayed_call_passes_its_arguments_and_a_delay_worked_out(convert):
    """Each argument after the mode goes through a local of the declared type; mode 1 waits in menus too."""
    out = convert(_block('CallAfterFrames bDone ({ref rX, int iX} => rX.Disable) 1 SomeRef 4'))
    assert 'Function TES4Lambda1(Form akArg0, Int akArg1, Float afDelay)' in out
    assert 'Utility.WaitMenuMode(afDelay * 0.0167)' in out
    at = out.index('Var[] TES4_Args1 = new Var[3]')
    assert out[at + 1:at + 7] == ['Form TES4_Args1_0 = SomeRef', 'TES4_Args1[0] = TES4_Args1_0', 'Int TES4_Args1_1 = 4',
                                  'TES4_Args1[1] = TES4_Args1_1', 'Float TES4_Args1_2 = bDone as Float',
                                  'TES4_Args1[2] = TES4_Args1_2']


def test_call_when_gives_the_condition_its_argument(convert):
    """Flag 3 passes the argument to both; the condition reads it as the type its parameter is."""
    out = convert(_block('CallWhen MyUDF ({ref r} => r.GetDead) 3 SomeRef'))
    body = _function(out, 'TES4When_MyUDF_akForm0')
    assert body[0] == 'While !((akFormTest0 as Actor).IsDead())'
    assert body[-1] == 'TES4_MyUDF.TES4Call(None, akForm0)'


def test_call_when_flags_may_be_a_sum(convert):
    """`(1 + 2 + 16)` gives the argument to both, as 19 does."""
    out = convert(_block('CallWhen MyUDF ({ref r} => r.GetDead) (1 + 2 + 16) SomeRef'))
    assert _function(out, 'TES4When_MyUDF_akForm0')[0] == 'While !((akFormTest0 as Actor).IsDead())'


def test_a_lambda_in_a_user_function_is_given_the_locals_it_names(convert):
    """What both the function and the lambda, or one inside it, name is passed; a sibling's variable is not."""
    out = convert(_udf('set i to 5\nCallAfter 1 (begin function {}\nset i to i + 1\n'
                       'CallAfter 2 ({} => rA.Disable)\nset fD to 1\nend)\nCallAfter 3 ({} => SomeRef.MoveTo fD)'))
    assert any(line == 'Function TES4Lambda2(Int i, Form rA)' for line in out)
    assert any(line == 'Function TES4Lambda1(Form rA)' for line in out)
    assert 'Float fD = 0.0' in _function(out, 'TES4Lambda2')


def test_two_lambdas_with_one_name_for_two_types_have_a_variable_each(convert):
    """The number is `iv_L1`; the reference keeps the name, for the lambda written in its own as well."""
    out = convert(_block('CallAfter 1 (begin function {int iV}\nset bDone to iV\nend) 0 2\n'
                         'CallAfter 1 (begin function {ref iV}\nCallAfter 1 ({} => iV.Disable)\nend) 0 SomeRef'))
    assert _function(out, 'TES4Lambda1') == ['Utility.Wait(1.0000)', 'iv_L1 = akArg0', 'bDone = iv_L1']
    assert _function(out, 'TES4Lambda3')[:2] == ['Utility.Wait(1.0000)', 'iV = akArg0 as ObjectReference']
    assert _function(out, 'TES4Lambda2')[-1] == 'iV.Disable()'
    assert 'Int Property iv_L1 Auto Conditional' in out and 'ObjectReference Property iV Auto' in out


def test_a_lambda_in_a_variable_is_called_for_its_result(convert):
    """`call rFn` runs the lambda at once; its first SetFunctionValue types the result."""
    out = convert(_block('string_var s\nref rFn = (begin function {int iV}\nif iV\nSetFunctionValue "Male"\nreturn\n'
                         'endif\nSetFunctionValue "Female"\nend)\nlet s := $(call rFn 3) + ".ini"'))
    assert 's = TES4Lambda1(3) + ".ini"' in out and not any(';NE:' in line for line in out)
    at = out.index('String Function TES4Lambda1(Int akArg0)')
    body = out[at + 1:out.index('EndFunction', at)]
    assert body[1:] == ['String TES4_Result = ""', 'If iV', 'TES4_Result = "Male"', 'Return TES4_Result', 'EndIf',
                        'TES4_Result = "Female"', 'Return TES4_Result']


@pytest.mark.parametrize('command, runs_on, given', [
    ('SetOnHitEventHandler ({L}) 1', 'akFirst as ObjectReference', ''),
    ('SetOnUseAidItemEventHandler ({L}) 1', 'akSender', 'akBaseObject'),
    ('SetOnCrippledLimbEventHandler ({L}) 1 SomeRef', 'akSender', ''),
])
def test_a_handler_that_names_this_gets_the_reference_it_runs_on(convert, command, runs_on, given):
    """`this` in a hit, aid or limb handler is who the event happened to, not the script's own quest."""
    body = 'begin function {}\nref r5T\nset r5T to this\nr5T.Disable\nr5T.KillActor\nend'
    lines = convert(_block(command.replace('{L}', body)))
    assert 'Function TES4Lambda1(ObjectReference akCallingRef)' in lines
    assert any(line.endswith('(akCallingRef as Actor)') or line.endswith('= akCallingRef as Actor')
               for line in _function(lines, 'TES4Lambda1')), lines
    assert any(line.strip() == f'TES4Lambda1({runs_on})' for line in lines), lines


def test_a_hit_handler_hears_everyone_and_takes_no_argument(convert):
    """Without a filter it is no longer the player's hits only."""
    lines = convert(_block('SetOnHitEventHandler (begin function {}\nset bDone to 1\nend) 1'))
    assert any('ListenForEvent("onhit", ' in line and line.endswith('None, None)') for line in lines), lines
    assert 'TES4Lambda1()' in lines and not any('RegisterForHitEvent' in line for line in lines)


@pytest.mark.parametrize('line, want', [
    ('set nowhere to 1', ';nowhere = 1  ;NE: declared nowhere'),
    ('\\SomeRef.Disable', 'SomeRef.Disable()'),
    ('if && bDone < 3\nset bDone to 3\nendif', 'If bDone < 3'),
])
def test_what_the_games_compiler_let_pass(convert, line, want):
    """A name nothing declares, a stray backslash, an operator with nothing before it."""
    assert any(got.startswith(want) for got in convert(_block(line))), convert(_block(line))


def test_an_array_element_is_cast_once(convert):
    """As text it is not a Form first."""
    lines = convert('scn T\narray_var aA\nbegin GameMode\nlet aA := Ar_List "x"\n'
                    'MessageEx "%s and %.0f" aA[0] aA[1]\nend\n')
    shown = next(line for line in lines if 'CRUI_Array.Get(' in line and 'and' in line)
    assert 'as Form' not in shown and '%.0f' in shown, shown
