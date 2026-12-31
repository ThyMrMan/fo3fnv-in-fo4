"""The six converter faults the survey of extender mods found, each of which stopped a whole script.

See: docs/fork/research/nvse_port.md#converted-survey
"""

import pytest

from script_convert import udf_fallout4
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.package_fragments import package_psc
from script_convert.pipeline import _info_batch, _new_stats, finish_udf_calls
from script_convert.target import FALLOUT4, TARGET_ENV

#: (FormID, EditorID, signature) of the graph's records.
RECORDS = (('00000001', 'MyList', 'FLST'), ('00000002', 'FormFn', 'SCPT'), ('00000003', 'MyQuest', 'QUST'),
           ('00000004', 'SomeRef', 'ACHR'), ('00000005', 'MyArmor', 'ARMO'), ('00000006', 'LoopFn', 'SCPT'))
#: A user function returning a base form, and one returning what it returns itself.
FORM_FN = 'scn FormFn\nref rOut\nbegin Function {}\nlet rOut := BuildRef 1 2\nSetFunctionValue rOut\nend\n'
LOOP_FN = 'scn LoopFn\nref rOut\nbegin Function {}\nlet rOut := Call LoopFn\nSetFunctionValue rOut\nend\n'


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def xref(monkeypatch):
    """A Fallout 4 graph of RECORDS knowing the two functions' sources."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    graph = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        graph.edid_to_formid[edid.lower()], graph.formid_to_edid[fid], graph.record_type[fid] = fid, edid, sig
    graph.user_functions.sources.update(formfn=FORM_FN, loopfn=LOOP_FN)
    return graph


def _script(xref, statements: str, decls: str = '', params: str = '') -> list:
    """The stripped lines of a user function script running `statements`."""
    source = f'scn T\n{decls}begin Function {{{params}}}\n{statements}\nend\n'
    return [ln.strip() for ln in ScriptConverter(xref).convert_standalone('T', source, 'Quest', 'T').splitlines()]


# ---------------------------------------------------------------------------
# Commands and types
# ---------------------------------------------------------------------------

def test_a_command_standing_alone_takes_a_negative_first_argument(xref):
    """A tight sign after a statement's command is its argument; inside an expression it still subtracts."""
    out = _script(xref, 'SomeRef.SetPosEx -11064 98500 4170\nset i to i -1\nset f to SomeRef.GetPos Y - 100',
                  'int i\nfloat f\n')
    lambda_body = ScriptConverter(xref).convert_standalone(
        'T', 'scn T\nbegin GameMode\nCallAfterFrames 2 ({}=> SomeRef.SetPosEX -11064, 98500, 4170)\nend\n', 'Quest', 'T')
    for text in ('\n'.join(out), lambda_body):
        assert 'SomeRef.SetPosition(-11064 as Float, 98500 as Float, 4170 as Float)' in text
    assert 'i = i - 1' in out
    assert 'f = SomeRef.GetPositionY() - 100' in out


@pytest.mark.parametrize('source, want', [
    ('sv_Replace "a|b" s', 's = F3NV_Extender.StrReplace(s, "a|b", 0, -1, false)'),
    ('sv_Replace "100% off|x" s', 's = F3NV_Extender.StrReplace(s, "100% off|x", 0, -1, false)'),
    ('sv_Replace "75|%.0f" i s', 's = F3NV_Extender.StrReplace(s, "75|" + (i as String), 0, -1, false)'),
    ('sv_Replace "%.0f|%.0f" i j s 2',
     's = F3NV_Extender.StrReplace(s, (i as String) + "|" + (j as String), 2 as Int, -1, false)'),
    ('sv_Insert "%g" i s 3', 's = F3NV_Extender.StrInsert(s, (i as String), 3 as Int)'),
    ('sv_Set "%g" i s', 's = (i as String)'),
])
def test_a_format_string_takes_its_values_before_the_string(xref, source, want):
    """The specifiers say how many arguments come before the string variable."""
    assert want in _script(xref, source, 'int i\nint j\nstring_var s\n')


def test_a_function_result_types_the_ref_it_is_set_on(xref):
    """`Form` for a function returning a base record; a self-calling one ends."""
    out = _script(xref, 'let r := Call FormFn\nlet q := Call LoopFn', 'ref r\nref q\n')
    assert 'Form r = None' in out and 'r = TES4_FormFn.TES4Call(akCallingRef)' in out
    assert xref.user_functions.results['formfn'] == 'Form' and not xref.user_functions.pending


def test_a_form_variable_is_cast_where_a_list_or_spell_is_needed(xref):
    """GetListForms and IsRefInList on a parameter, Dispel on an array element."""
    out = _script(xref, 'let a := GetListForms rList\nset i to IsRefInList rList MyArmor\nlet r := a[0]\n'
                        'rWho.Dispel r', 'ref rList\nref r\nref rWho\narray_var a\nint i\n', 'rList')
    assert 'a = TES4Polyfill.ListToArray((rList as FormList))' in out
    assert any('IsRefInList((rList as FormList), MyArmor)' in line for line in out)
    assert 'Form r = None' in out and 'rWho.DispelSpell((r as Spell))' in out


def test_a_base_record_is_not_asked_for_its_base(xref):
    """A Form variable is passed as it is; a reference still gives its base."""
    out = _script(xref, 'set i to rItem.IsPowerArmor\nset i to SomeRef.IsPowerArmor', 'ref rItem\nint i\n', 'rItem')
    assert any('IsPowerArmor(rItem)' in line for line in out)
    assert any('IsPowerArmor(SomeRef.GetBaseObject())' in line for line in out)


def test_is_form_valid_reads_the_reference_it_is_called_on(xref):
    """`ref.IsFormValid` and `IsFormValid ref` test the same form."""
    out = _script(xref, 'if rItem.IsFormValid == 1\nset i to 1\nendif\nset i to IsFormValid rItem', 'ref rItem\nint i\n',
                  'rItem')
    assert sum('(rItem != None)' in line for line in out) == 2 and not any('( != None)' in line for line in out)


def test_a_bare_game_setting_name_is_quoted(xref):
    """GetNumericGameSetting takes its name with or without quotes, or from a string variable."""
    out = _script(xref, 'let sName := "fJump"\nset f to GetNumericGameSetting fChaseCameraMax\n'
                  'set f to GetNumericGameSetting sName', 'float f\nstring_var sName\n', 'f')
    assert any('Game.GetGameSettingFloat(sName)' in line for line in out)
    assert any('Game.GetGameSettingFloat("fChaseCameraMax")' in line for line in out)


# ---------------------------------------------------------------------------
# Fragments
# ---------------------------------------------------------------------------

def test_calls_are_read_back_from_a_script(xref):
    """Nested calls, commas in strings and commented lines."""
    calls, types = udf_fallout4.calls_in('  Form rA = None\n  rA = NS_F.TES4Call(akSpeakerRef, "a, \\"(b", '
                                         'NS_G.TES4Call(None))\n  ;NS_H.TES4Call(None)\n')
    assert calls == [('NS_F', ('akSpeakerRef', '"a, \\"(b"', 'NS_G.TES4Call(None)')), ('NS_G', ('None',))]
    assert types['ra'] == 'Form' and types['ns_f'] == 'NS_F'


def test_a_dialogue_result_passes_a_function_its_forms(xref, tmp_path):
    """The INFO's script declares each form the function's signature gained and passes it."""
    stats = _new_stats()
    _info_batch([{'FormID': '00000010', 'ResultScript': 'Call FormFn 5'}], str(tmp_path), xref, stats)
    stats['udf_sigs']['tes4_formfn'] = ['ObjectReference', 'Int', 'Float']
    stats['udf_forms']['tes4_formfn'] = [('MyArmor', 'Armor')]
    finish_udf_calls(str(tmp_path), stats)
    text = next(tmp_path.glob('*.psc')).read_text(encoding='utf-8')
    assert 'TES4_FormFn.TES4Call(akSpeakerRef, 5, 0.0, MyArmor)' in text
    assert text.split('\n')[2] == 'Armor Property MyArmor Auto Const'


def test_a_fragment_starts_a_delayed_function(xref):
    """Each lambda is a function of the fragment's script, passed the reference and the local it uses."""
    conv = ScriptConverter(xref)
    first = conv.convert_fragment('int n\nset n to 4\nCallAfterSeconds 3 (begin function {}\nint k\nset k to n\n'
                                  'SetStage MyQuest k\nDisable\nend)', 'TopicInfo')
    second = conv.convert_fragment('CallAfterSeconds 1 (begin function {}\nSetStage MyQuest 20\nend)', 'Quest')
    helpers = conv.get_fragment_helpers()
    assert [line.strip() for line in first[-4:]] == [
        'Var[] TES4_Args1 = new Var[2]', 'TES4_Args1[0] = akSpeakerRef', 'TES4_Args1[1] = n',
        'CallFunctionNoWait("TES4Lambda1", TES4_Args1)']
    at = helpers.index('Function TES4Lambda1(ObjectReference akSpeakerRef, Int n)')
    assert helpers[at + 1:at + 4] == ['  Utility.Wait(3.0000)', '  Int k = 0', '  k = n']
    assert second == ['  CallFunctionNoWait("TES4Lambda2", new Var[0])']
    assert 'Function TES4Lambda2()' in helpers and helpers.count('EndFunction') == 2


def test_a_fragment_registers_for_no_events(xref):
    """An event handler set from a result script stays a note."""
    out = ScriptConverter(xref).convert_fragment('SetEventHandler "OnDeath" FormFn "first"::SomeRef', 'TopicInfo')
    assert not any('RegisterForRemoteEvent' in line for line in out) and any(';NE:' in line for line in out)


def test_a_package_script_holds_its_delayed_function(xref):
    """The PF_ script's fragment starts the function and the script defines it once."""
    psc = package_psc({'FormID': '00000020', 'OnEnd.Script': 'CallAfterSeconds 2 (begin function {}\nDisable\nend)'},
                      xref)
    assert psc.count('Function TES4Lambda1(ObjectReference akSpeakerRef)') == 1
    assert 'CallFunctionNoWait("TES4Lambda1", TES4_Args1)' in psc


@pytest.mark.parametrize('call, tick', [('SetPosEx 1 2 3', '0.1'), ('SetAngleEx 0 0 90', '0.1'),
                                        ('PlaceAtReticle Flare 1 0 900', '0.1'), ('SetGhost 1', '0.5')])
def test_a_poll_that_holds_a_reference_in_place_runs_at_the_moving_pace(xref, call, tick):
    """JIP's snaps and PlaceAtReticle poll as fast as SetPos, and never glide."""
    out = ScriptConverter(xref).convert_standalone('T', f'scn T\nbegin GameMode\n{call}\nend\n', 'Actor', 'T')
    assert f'StartTimer({tick}' in out
    assert 'TES4_Glide' not in out
