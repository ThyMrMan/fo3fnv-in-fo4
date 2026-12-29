"""xNVSE's script language converted for Fallout 4: assignment, eval, operators, loops, arrays and functions.

See: docs/fork/nvse_script_language.md#arrays
"""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from script_convert import udf_fallout4
from script_convert.command_rows import COMMAND_ROWS
from script_convert.commands import REGISTRY
from script_convert.constants import script_prefix
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph, _script_declarations
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.source.parser import SHORT_NAMES, parse


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def fallout4(monkeypatch):
    """Emit Fallout 4 Papyrus for the test."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)


def _lines(src: str) -> list:
    """The converted ObjectReference script's lines, stripped."""
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ObjectReference', 'T')
    return [line.strip() for line in out.splitlines()]


def _body(statements: str, decls: str = '') -> list:
    """The lines `statements` convert to inside an OnActivate block, after `decls`."""
    return _lines(f'scn T\n{decls}begin OnActivate\n{statements}end\n')


def _declares(lines: list, ptype: str, name: str) -> bool:
    """Does the script declare property `name` of `ptype`?"""
    return any(line.startswith(f'{ptype} Property {name} ') for line in lines)


# ---------------------------------------------------------------------------
# Assignment, eval and operators
# ---------------------------------------------------------------------------

def test_a_command_after_not_takes_its_arguments(fallout4):
    """`!cmd x || b` is `!(cmd x) || b`, and `~` turns every bit."""
    out = _body('if eval !IsFormValid rA || rA.GetDead == 0\nlet i := ~i & 7\nendif', 'ref rA\nint i\n')
    assert any(line.startswith('If !(rA != None) || !(rA.IsDead())') for line in out)
    assert 'i = Math.LogicalAnd(Math.LogicalNot(i), 7)' in out


def test_a_slice_of_a_string(fallout4):
    """Both ends as written, a missing one the text's own; setting one sets the variable."""
    out = _body('let s := s[2:]\nlet s := s[0:i]\ns[:1] = "x"\nlet s := a["n"][1:-2]',
                'string_var s\nint i\narray_var a\n')
    assert 's = TES4Polyfill.StrSlice(s, 2 as Int, -1 as Int)' in out
    assert 's = TES4Polyfill.StrSlice(s, 0 as Int, i as Int)' in out
    assert 's = TES4Polyfill.StrSetSlice(s, 0 as Int, 1 as Int, "x")' in out
    assert 's = TES4Polyfill.StrSlice((CRUI_Array.Get(a, "n") as String), 1 as Int, -2 as Int)' in out


def test_let_and_compound_assignment(fallout4):
    """`let`, a bare `=` and each compound operator are one assignment."""
    got = _body('  let i := 2\n  let i += 3\n  i -= 1\n  let f := i ^ 2\n  let f *= 2\n', 'int i\nfloat f\n')
    assert ['i = 2', 'i = i + 3', 'i = i - 1', 'f = Math.Pow(i, 2)', 'f = f * 2'] == \
        [line for line in got if line[:4] in ('i = ', 'f = ')]


def test_eval_conditions_and_bitwise_operators(fallout4):
    """`if eval` drops the eval; bitwise operators call F4SE's Math."""
    got = _body('  if eval (i << 1) | 1 && i\n    set i to 0\n  endif\n', 'int i\n')
    assert 'If Math.LogicalOr(Math.LeftShift(i, 1), 1) && i' in got


def test_a_variable_named_eval_is_not_the_keyword():
    """Oblivion's Dark17FollowingScript tests `If Eval == 0` on its own variable."""
    got = _body('  if Eval == 0\n    set Eval to 1\n  endif\n', 'short Eval\n')
    assert 'If Eval == 0' in got


def test_hex_and_binary_literals_are_decimal(fallout4):
    """`0xF` and `0b101` read as 15 and 5."""
    assert 'i = 5 + 15' in _body('  set i to 0b101 + 0xF\n', 'int i\n')


def test_a_short_name_converts_as_its_full_one(fallout4):
    """GBO, GetEqObj, GFFM and GPC, called on a reference or alone, give what their full names do."""
    body = ('  set r to {0}\n  set r to player.{1} 5\n  set r to {2} "Other.esp" "0055BB"\n'
            '  set r to player.{3}\n  set i to {4} f\n')
    short, full = (_body(body.format(*names), 'ref r\nint i\nfloat f\n') for names in (
        ('GBO', 'geteqobj', 'GFFM', 'GPC', 'Flr'),
        ('GetBaseObject', 'GetEquippedObject', 'GetFormFromMod', 'GetParentCell', 'Floor')))
    assert short == full and not any(';NE:' in line or ';TODO' in line for line in short)


@pytest.mark.parametrize(('short', 'full'), [
    ('set i to r.GetObjectType', 'set i to r.GetType'), ('set i to GetObjectType r', 'set i to GetType r'),
    ('set i to r.IsPA', 'set i to r.IsPowerArmor'), ('set i to GetClipSize r', 'set i to GetWeaponClipRounds r'),
    ('set i to GetNumProj r', 'set i to GetWeaponNumProjectiles r'), ('SetNumProj 3 r', 'SetWeaponNumProjectiles 3 r'),
    ('set f to GetFireRate r', 'set f to GetWeaponFireRate r'), ('set i to r.GetValue', 'set i to r.GetItemValue'),
    ('set i to GetIsAutomatic r', 'set i to GetWeaponIsAutomatic r')])
def test_item_and_weapon_short_names_convert(fallout4, short, full):
    """A form or weapon command's second name gives what the first one does."""
    got, want = (_body(f'  {line}\n', 'ref r\nint i\nfloat f\n') for line in (short, full))
    assert got == want and not any(';NE:' in line or ';TODO' in line for line in got)


@pytest.mark.parametrize(('line', 'want'), [
    ('set r to rObj.GetContainer', '(rObj as ObjectReference).GetContainer()'),
    ('set f to rObj.GetSize', '(rObj as ObjectReference).GetScale()'),
    ('rObj.OpenDoor', '(rObj as ObjectReference).SetOpen(true)')])
def test_a_references_command_casts_a_plain_form(fallout4, line, want):
    """A `rObj` that is a Form parameter is cast for a function only references have."""
    src = f'scn MyUDF\nref r\nfloat f\nref rObj\nbegin Function {{rObj}}\n  set f to rObj.GetObjectType\n  {line}\nend\n'
    got = ScriptConverter(CrossRefGraph()).convert_standalone("MyUDF", src, "Quest", "MyUDF")
    assert want in got, got


def test_the_games_own_second_names_convert(fallout4):
    """GetLineOfSight is GetLOS, and GetAR is GetActionRef."""
    got = _body('  if player.GetLineOfSight r == 0\n    set r to GetAR\n  endif\n', 'ref r\n')
    assert any('HasDetectionLOS(r)' in line for line in got)
    assert got == _body('  if player.GetLOS r == 0\n    set r to GetActionRef\n  endif\n', 'ref r\n')


def test_jip_trigonometry_is_in_degrees(fallout4):
    """JIP LN's fSin, like xNVSE's dSin and Papyrus's Math.sin, takes degrees."""
    assert any('Math.sin(f as Float)' in line and ';NE' not in line for line in _body('  set f to 8 * (fSin f)\n', 'float f\n'))


def test_a_variable_with_a_commands_short_name_stays_a_variable(fallout4):
    """A script's own `gbo` is not GetBaseObject."""
    assert 'gbo = gbo + 1' in _body('  set gbo to gbo + 1\n', 'int gbo\n')


def test_every_short_name_leads_to_a_command_the_converter_knows():
    """Each value of SHORT_NAMES is a known command, and no key is one already."""
    known = ScriptConverter(CrossRefGraph())._is_known_command
    assert [full for full in SHORT_NAMES.values() if not known(full)] == []
    assert [short for short in SHORT_NAMES if short in REGISTRY or short in COMMAND_ROWS] == []


def test_declaration_lists_and_initial_values(fallout4):
    """`int a, b` declares both; `int c = a + 4` stays an assignment."""
    got = _body('  set a to 1\n  int c = a + 4\n', 'int a, b\n')
    assert all(_declares(got, 'Int', name) for name in 'abc')
    assert 'c = a + 4' in got


def test_a_declaration_in_a_condition_goes_before_it(fallout4):
    """`if eval (int iKey = e) > 0` is `iKey = e`, then `If iKey > 0`."""
    got = _body('if eval (int iKey = a + 4) > 0\niKey = (iKey + 1)\nendif\n', 'int a\n')
    assert got[got.index('iKey = a + 4') + 1] == 'If iKey > 0' and _declares(got, 'Int', 'iKey')


def test_a_declaration_may_stand_anywhere_in_an_expression(fallout4):
    """`(int x = e)` declares and sets x in an `elseif` or after `&&`; `(x)` alone declares nothing."""
    got = _body('if a > 3\n  set a to 1\nelseif (int iTwo = a + 4) > 0\n  set a to iTwo\nendif\n'
                'if a > 0 && (float fOne = a + 1) > 2\n  set a to (a)\nendif\n', 'int a\n')
    assert _declares(got, 'Int', 'iTwo') and _declares(got, 'Float', 'fOne')
    assert got.index('iTwo = a + 4') < got.index('If iTwo > 0')
    assert 'fOne = a + 1' in got and 'If a > 0 && fOne > 2' in got


def test_a_block_comment_is_no_code(fallout4):
    """`/* */` on one line or several is a comment, after `;` it is text."""
    got = _body('/* set a to 1\nset a to 2 */\nset a to /* 3 */ 4\n; /*\nset a to 5\n; */\n', 'int a\n')
    assert [line for line in got if line.startswith('a = ')] == ['a = 4', 'a = 5'] and ';set a to 2' in got


def test_a_variable_named_like_a_fallout_4_keyword_is_renamed(fallout4):
    """`group` opens a property group in Fallout 4's Papyrus."""
    assert 'myGroup = 1' in _body('set group to 1\n', 'short group\n')


def test_to_string_and_sv_destruct(fallout4):
    """`$i` casts to String; `sv_Destruct s, t` empties both strings."""
    got = _body('  let s := "n=" + $i\n  sv_Destruct s, t\n', 'int i\nstring_var s\nstring_var t\n')
    assert 's = "n=" + (i as String)' in got
    assert got[got.index('s = ""') + 1] == 't = ""'


# ---------------------------------------------------------------------------
# Loops
# ---------------------------------------------------------------------------

def test_while_with_break_and_continue_uses_flags(fallout4):
    """Continue sets the pass's skip flag; Break sets both and ends the loop through its condition."""
    got = _body('  while i < 10\n    let i += 1\n    if i == 3\n      continue\n    endif\n'
                '    if i == 7\n      break\n    endif\n    set j to i\n  loop\n', 'int i\nint j\n')
    start = got.index('While i < 10 && !TES4_Break1')
    assert got[start - 2:start] == ['Bool TES4_Skip1 = False', 'Bool TES4_Break1 = False']
    assert got[start + 1] == 'TES4_Skip1 = False'
    assert got.count('If !TES4_Skip1') == 2 and 'TES4_Break1 = True' in got


def test_a_loop_without_jumps_has_no_flags(fallout4):
    """No flags when nothing jumps."""
    got = _body('  while i < 3\n    let i += 1\n  loop\n', 'int i\n')
    assert 'While i < 3' in got and not any('TES4_Skip' in line for line in got)


def test_foreach_over_an_array_is_an_index_loop(fallout4):
    """`ForEach it <- a` walks the array by index, setting `it` to a key/value StringMap."""
    got = _body('  foreach it <- a\n    let n += it["value"]\n  loop\n', 'array_var a\narray_var it\nint n\n')
    start = got.index('Var[] TES4_Each1 = a')
    assert got[start + 1:start + 6] == [
        'Int TES4_EachIndex1 = 0', 'While TES4_EachIndex1 < CRUI_Array.Size(TES4_Each1)',
        'it = CRUI_Array.Iterator(TES4_Each1, TES4_EachIndex1)',
        'n = n + (CRUI_Array.Get(it, "value") as Int)', 'TES4_EachIndex1 += 1']


# ---------------------------------------------------------------------------
# Arrays and strings
# ---------------------------------------------------------------------------

def test_array_commands_call_f3nv_array(fallout4):
    """ar_List, ar_Construct, writes, ar_Size, ar_HasKey, ar_Find, ar_BadNumericIndex and ar_Null."""
    got = _body('  let a := ar_List 1, 2, 3\n  let m := ar_Construct "StringMap"\n  let m["x"] := 5\n'
                '  let n := ar_Size a\n  if ar_HasKey m "x"\n    let n := m["x"]\n  endif\n'
                '  if ar_Find 2 a == ar_BadNumericIndex\n    let a := ar_Null\n  endif\n',
                'array_var a\narray_var m\nint n\n')
    assert _declares(got, 'Var[]', 'a')
    for want in ('a = CRUI_Array.List(3, 1, 2, 3, ' + ', '.join(['None'] * 17) + ')',
                 'm = CRUI_Array.Construct("StringMap")', 'CRUI_Array.Set(m, "x", 5)', 'n = CRUI_Array.Size(a)', 'If CRUI_Array.HasKey(m, "x")',
                 'n = (CRUI_Array.Get(m, "x") as Int)', 'If (CRUI_Array.Find(2, a) as Float) == -99999',
                 'a = None'):
        assert want in got


def test_an_element_read_as_a_receiver_is_cast_for_its_command(fallout4):
    """An Actor-only command casts its element to Actor, any other to ObjectReference."""
    got = _body('  if a[0].IsDead\n    a[1].Disable\n  endif\n', 'array_var a\n')
    assert 'If (CRUI_Array.Get(a, 0) as Actor).IsDead()' in got
    assert '(CRUI_Array.Get(a, 1) as ObjectReference).Disable()' in got


def _with_scripts(body: str, decls: str, **scripts) -> list:
    """The lines `body` converts to beside `scripts` ({EditorID: source}), other scripts of the plugin."""
    xref = CrossRefGraph()
    for name, source in scripts.items():
        xref.user_functions.add(name.lower(), source)
    out = ScriptConverter(xref).convert_standalone('T', f'scn T\n{decls}begin OnActivate\n{body}end\n',
                                                   'ObjectReference', 'T')
    return [line.strip() for line in out.splitlines()]


@pytest.mark.parametrize('line, want', [
    ('SetVariable "waiting" 1 HubQ', 'TES4Polyfill.SetScriptVariable(HubQ, "{0}Hub", "waiting", 1 as Float)'),
    ('SetVariable $sName fNum HubQ', 'TES4Polyfill.SetScriptVariable(HubQ, "{0}Hub", sName, fNum as Float)'),
    ('rWho.SetVariable "Waiting" 1', 'TES4Polyfill.SetScriptVariable(rWho, "{0}Ally|{0}Hub", "Waiting", 1 as Float)'),
    ('set fNum to rWho.GetVariable "Waiting"', 'fNum = TES4Polyfill.GetScriptVariable(rWho, "{0}Ally|{0}Hub", "Waiting")'),
    ('set rWho to rWho.GetRefVariable "rFriend"', 'rWho = TES4Polyfill.GetScriptForm(rWho, "{0}Ally", "rFriend")'),
    ('if eval rWho.GetRefVariable "Waiting" == 1\nset fNum to 2\nendif', 'If False  ;NE: Type mismatch fix (rWho.GetRefVariable "Waiting" == 1)'),
    ('if (rWho.GetRefVariable "Nowhere") != 0\nset fNum to 2\nendif',
     'If None != None  ;NE: TODO: rWho.GetRefVariable "Nowhere"'),
    ('if rWho.IsActorDetected == 0\nset fNum to 2\nendif', 'If !(TES4Polyfill.ActorDetected(rWho))'),
    ('rWho.SetVariable $sName 1', ';NE: TODO: rWho.SetVariable sName, 1'),
    ('rWho.SetVariable "Nowhere" 1', ';NE: TODO: rWho.SetVariable "Nowhere", 1'),
])
def test_a_variable_is_reached_by_its_name(fallout4, line, want):
    """In the owner's own script, else in whichever declares the name; a note when neither is known."""
    xref = CrossRefGraph()
    xref.script_all_vars = {'hub': {'waiting': 'Int'}, 'ally': {'waiting': 'Float', 'rfriend': 'ObjectReference'}, 'other': {'i': 'Int'}}
    xref.script_formid_to_edid = {'00000901': 'Hub', '00000902': 'Ally', '00000903': 'Other'}
    xref.edid_to_formid['hubq'], xref.record_type['00000900'], xref.record_scri['00000900'] = '00000900', 'QUST', '00000901'
    out = ScriptConverter(xref).convert_standalone(
        'T', f'scn T\nref rWho\nstring_var sName\nfloat fNum\nbegin OnActivate\n{line}\nend\n', 'ObjectReference', 'T')
    assert want.format(script_prefix()) in [got.strip() for got in out.splitlines()]


def test_a_variable_of_any_type_is_declared_in_its_script(fallout4):
    """An array, a string and a `reference` of another script are known by their types."""
    declared = _script_declarations([{'EditorID': 'S', 'SCTX': 'scn S\narray_var a\nstring_var s\nreference r\nint i\n'}])[2]
    assert declared == {'s': {'a': 'Var[]', 's': 'String', 'r': 'ObjectReference', 'i': 'Int'}}


def test_a_function_that_returns_an_array(fallout4):
    """Its call is an array wherever it stands."""
    got = _with_scripts('  let a := Call MakeList 3\n  let n := Ar_Size (Call MakeList 4)\n', 'array_var a\nint n\n',
                        MakeList='scn MakeList\narray_var x\nbegin Function {int n}\n  let x := Ar_List n\n'
                                 '  SetFunctionValue x\nend\n')
    assert 'a = TES4_MakeList.TES4Call(Self, 3)' in got
    assert any(line.startswith('n = CRUI_Array.Size(') and 'TES4_MakeList.TES4Call(Self, 4)' in line for line in got)


def test_ar_map_is_a_map_of_its_pairs(fallout4):
    """Its keys and values as two lists, also as another command's argument, where it takes the rest of the line."""
    got = _body('  let a := Ar_Map "k"::1, "l"::r\n  Ar_Append b Ar_Map 5::"x"\n  Ar_Append b Ar_Construct "Map"\n',
                'array_var a\narray_var b\nref r\n')
    none = ', None' * 18
    assert f'a = TES4Polyfill.ArrayMap(CRUI_Array.List(2, "k", "l"{none}), CRUI_Array.List(2, 1, r{none}))' in got
    assert (f'CRUI_Array.Append(b, F3NV_Arrays.VarOf(TES4Polyfill.ArrayMap(CRUI_Array.List(1, 5{none}, None), '
            f'CRUI_Array.List(1, "x"{none}, None))))') in got
    assert 'CRUI_Array.Append(b, F3NV_Arrays.VarOf(CRUI_Array.Construct("Map")))' in got


def test_an_inner_array_is_read_and_stored_by_reference(fallout4):
    """F4SE's own conversions copy, so a write into an array inside another would be lost.
    See: docs/fork/nvse_script_language.md#nested-arrays
    """
    got = _body('  let a["k"]["l"] := 2\n  let b := a["k"]\n  let a["m"] := b\n  let b := Ar_DeepCopy a\n',
                'array_var a\narray_var b\n')
    assert 'CRUI_Array.Set(F3NV_Arrays.ArrayOf(CRUI_Array.Get(a, "k")), "l", 2)' in got
    assert 'b = F3NV_Arrays.ArrayOf(CRUI_Array.Get(a, "k"))' in got
    assert 'CRUI_Array.Set(a, "m", F3NV_Arrays.VarOf(b))' in got and 'b = F3NV_Arrays.DeepCopy(a)' in got


def test_the_dll_registers_the_array_natives():
    """Both F3NV_Arrays natives are in F3NV.dll's build and started with the others."""
    plugin = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition'
    source = (plugin / 'arrays.cpp').read_text(encoding='utf-8')
    papyrus = plugin.parents[1] / 'script_convert' / 'static_scripts' / 'fallout4' / 'F3NV_Arrays.psc'
    natives = re.findall(r'Function (\w+)\(.*Global Native', papyrus.read_text(encoding='utf-8'))
    assert natives == ['ArrayOf', 'VarOf'] == re.findall(r'"(\w+)", ARRAYS_SCRIPT', source)
    assert ' arrays.cpp ' in (plugin / 'build.bat').read_text(encoding='utf-8')
    assert 'RegisterArrays(vm)' in (plugin / 'plugin.cpp').read_text(encoding='utf-8')


def test_two_elements_compare_by_what_they_hold(fallout4):
    """Elements compare with SameValue, and with 0; one beside a number is a Float."""
    got = _body('  if eval a["x"] == a["y"] && a["z"] != 0 && a["n"] == 1\n    let i := 1\n  endif\n', 'array_var a\nint i\n')
    assert ('If CRUI_Array.SameValue(CRUI_Array.Get(a, "x"), CRUI_Array.Get(a, "y")) && '
            '!CRUI_Array.SameValue(CRUI_Array.Get(a, "z"), 0) && (CRUI_Array.Get(a, "n") as Float) == 1') in got


def test_a_ref_from_an_array_is_what_its_commands_take(fallout4):
    """A quest command makes it a Quest, MoveTo a reference; SayTo casts its target and topic."""
    got = _body('  let q := a["q"]\n  let i := GetObjectiveDisplayed q 10\n  let m := a["m"]\n  player.MoveTo m\n'
                '  let t := a["t"]\n  let w := a["w"]\n  player.SayTo w t\n', 'array_var a\nint i\nref q\nref m\nref t\nref w\n')
    assert _declares(got, 'Quest', 'q') and _declares(got, 'ObjectReference', 'm')
    assert 'q = (CRUI_Array.Get(a, "q") as Quest)' in got and 'i = q.IsObjectiveDisplayed(10) as Int' in got
    assert 'm = (CRUI_Array.Get(a, "m") as ObjectReference)' in got
    assert any('SayWhenFree(Game.GetPlayer(), (t as Topic), w as ObjectReference' in line for line in got)


def test_skyrim_does_not_lower_arrays(monkeypatch):
    """Off Fallout 4 nothing lowers."""
    monkeypatch.delenv(TARGET_ENV, raising=False)
    got = _body('  let n := ar_Size a\n', 'array_var a\nint n\n')
    assert not any('CRUI_Array' in line for line in got)


# ---------------------------------------------------------------------------
# User-defined functions
# ---------------------------------------------------------------------------

UDF = 'scn TFn\nint n\nbegin Function {ref rItem, int iCount}\n  let n := iCount * 2\n  SetFunctionValue n\nend\n'


def test_a_function_script_is_one_global_function(fallout4):
    """Typed parameters come from the header, variables are locals, and the result is returned."""
    got = _lines(UDF)
    head = got.index('Int Function TES4Call(ObjectReference akCallingRef, Form rItem, Int iCount) Global')
    assert got[head + 1:head + 3] == ['Int n = 0', 'Int TES4_Result = 0']
    assert 'Return TES4_Result' in got and not any(' Property ' in line for line in got)


@pytest.mark.parametrize('sets, rtype', [
    ('SetFunctionValue GetGameDaysPassed 2281 10 13', 'Float'), ('SetFunctionValue 1\n  SetFunctionValue f * 2', 'Float'),
    ('SetFunctionValue n * 2', 'Int'), ('SetFunctionValue player.GetDead', 'Int')])
def test_a_function_returns_the_type_its_values_have(fallout4, sets, rtype):
    """A decimal result makes it a Float; a test's answer is cast to an Int."""
    got = _lines(f'scn TFn\nint n\nfloat f\nbegin Function {{}}\n  {sets}\nend\n')
    assert any(line.startswith(f'{rtype} Function TES4Call(') for line in got)
    assert all(line.endswith('as Int') for line in got if 'IsDead' in line)


def test_a_function_takes_only_the_forms_its_code_uses():
    """A form named only in a note or a string is no parameter; one after a string holding `;` is."""
    conv = SimpleNamespace(sc=SimpleNamespace(
        udf_params=set(), udf_forms=None, property_refs={'Used': 'Quest', 'Noted': 'Actor', 'Quoted': 'Form'}))
    got = udf_fallout4.function(conv, [], [
        'Function TES4Call(ObjectReference akCallingRef)', '  Log("a;Quoted", Used)  ;NE: Cmd Noted', 'EndFunction'])
    assert got[0] == 'Function TES4Call(ObjectReference akCallingRef, Quest Used) Global'
    assert conv.sc.udf_forms == [('Used', 'Quest')]


def test_a_call_names_the_function_script(fallout4):
    """`Call TFn r 3` calls the Global function on its script, declaring no property."""
    got = _body('  let n := Call TFn r 3\n', 'int n\nref r\n')
    assert 'n = TES4_TFn.TES4Call(Self, r, 3)' in got
    assert not _declares(got, 'TES4_TFn', 'TFn')


def test_a_call_to_a_run_time_function_is_a_note(fallout4):
    """`Call (expression)` cannot name a script."""
    got = _body('  Call (GetFormFromMod "x.esp" 0x10)\n')
    assert any('a function chosen at run time' in line for line in got)


def test_typed_parameters_are_declared_from_the_header():
    """`{ref a, int b}` declares both; the filter keeps the names."""
    tree = parse('scn T\nbegin Function {ref a, int b}\nend\n')
    assert [(v.vtype, v.name) for v in tree.variables] == [('ref', 'a'), ('int', 'b')]
    assert tree.blocks[0].filter == '{a, b}'


def test_forms_pass_through_every_caller(tmp_path):
    """A function's forms close over the call graph; each call passes them and each caller declares them."""
    head = 'ScriptName TES4_{0}\n{{Converted from TES4: {0}}}\n'
    (tmp_path / 'TES4_A.psc').write_text(head.format('A') + 'Function TES4Call(ObjectReference akCallingRef, Quest Q) '
                                         'Global\n  TES4_B.TES4Call(akCallingRef)\nEndFunction\n', encoding='utf-8')
    (tmp_path / 'TES4_B.psc').write_text(head.format('B') + 'Function TES4Call(ObjectReference akCallingRef, Sound S) '
                                         'Global\nEndFunction\n', encoding='utf-8')
    (tmp_path / 'TES4_C.psc').write_text(head.format('C') + 'Event OnInit()\n  TES4_A.TES4Call(Self)\nEndEvent\n',
                                         encoding='utf-8')
    forms = {'tes4_a': [('Q', 'Quest')], 'tes4_b': [('S', 'Sound')]}
    callers = {'TES4_A': ([('TES4_B', ('akCallingRef',))], {}), 'TES4_C': ([('TES4_A', ('Self',))], {})}
    assert udf_fallout4.finish_calls(str(tmp_path), forms, callers) == 2
    a = (tmp_path / 'TES4_A.psc').read_text(encoding='utf-8')
    c = (tmp_path / 'TES4_C.psc').read_text(encoding='utf-8')
    assert 'TES4Call(ObjectReference akCallingRef, Quest Q, Sound S) Global' in a
    assert 'TES4_B.TES4Call(akCallingRef, S)' in a
    assert 'TES4_A.TES4Call(Self, Q, S)' in c
    assert _declares(c.splitlines(), 'Quest', 'Q') and _declares(c.splitlines(), 'Sound', 'S')


# ---------------------------------------------------------------------------
# A ref typed by one of its uses
# ---------------------------------------------------------------------------

def _with_records(body: str, decls: str, **records) -> list:
    """`body` converted where `records` {EditorID: record type} exist."""
    xref = CrossRefGraph()
    for i, (edid, kind) in enumerate(records.items(), 1):
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[f'{i:08X}'] = f'{i:08X}', edid
        xref.record_type[f'{i:08X}'] = kind
    out = ScriptConverter(xref).convert_standalone('T', f'scn T\n{decls}begin OnActivate\n{body}end\n',
                                                   'ObjectReference', 'T')
    return [line.strip() for line in out.splitlines()]


def test_a_ref_from_calls_of_two_kinds_is_a_form(fallout4):
    """Weapon ammo is one ammo or a list: the variable is a Form, and the list command casts it."""
    out = _body('set rAmmo to GetWeaponAmmo rItem\nset rAmmo to ListGetNthForm rAmmo 0\nset rAmmo to rItem.GetBaseObject\n',
                'ref rAmmo\nref rItem\n')
    assert _declares(out, 'Form', 'rAmmo')
    assert 'rAmmo = (rAmmo as FormList).GetAt(0)' in out


def test_a_race_is_no_reference(fallout4):
    """`GetRace` types the variable it fills."""
    assert _declares(_body('set rRace to rA.GetRace\n', 'ref rRace\nref rA\n'), 'Race', 'rRace')


def test_a_ref_given_to_a_command_of_another_kind_is_a_form(fallout4):
    """A variable set to a spell and cleared as a list holds both; one given to its own kind keeps it."""
    out = _with_records('set rBoth to MySpell\nListClear rBoth\nset rList to MyList\nListClear rList\n',
                        'ref rBoth\nref rList\n', MySpell='SPEL', MyList='FLST')
    assert _declares(out, 'Form', 'rBoth') and '(rBoth as FormList).Revert()' in out
    assert _declares(out, 'FormList', 'rList') and 'rList.Revert()' in out


def test_set_armor_class_names_the_item_first(fallout4):
    """JIP's `SetArmorClass <item> <class>`; xNVSE's setters give the value first."""
    out = _body('SetArmorClass rA 2\nSetArmorArmorRating 5 rA\n', 'ref rA\n')
    assert sum(line.startswith('F3NV_Extender.SetArmorInt(rA, ') for line in out) == 2


def test_ownership_of_a_form_is_set_on_the_reference(fallout4):
    """A variable that is a Form is cast before its owner is set."""
    out = _body('set rBed to GetFormFromMod "A.esm" "3A5B"\nset rBed to rX.GetBaseObject\nrBed.SetOwnership\n',
                'ref rBed\nref rX\n')
    assert '(rBed as ObjectReference).SetActorOwner(Game.GetPlayer().GetActorBase())' in out


def test_a_ref_another_script_fills_with_a_form_is_a_form(fallout4, tmp_path):
    """`set Owner.rHorn to rHorn`, read by EditorID: neither script casts it to a reference, and PlaySound does."""
    owner = 'scn Owner\\r\\nref rHorn\\r\\nbegin GameMode\\r\\nPlaySound rHorn\\r\\nend'
    filler = ('scn Filler\\r\\nref rHorn\\r\\nbegin GameMode\\r\\nset rHorn to EditorIDToFormID "x"\\r\\n'
              'set OwnerQ.rHorn to rHorn\\r\\nend')
    path = tmp_path / 'SCPT.txt'
    path.write_text(''.join(f'---RECORD_BEGIN---\nSignature=SCPT\nFormID={fid}\nEditorID={edid}\nSCTX={text}\n'
                            '---RECORD_END---\n'
                            for fid, edid, text in (('00000001', 'Owner', owner), ('00000002', 'Filler', filler))),
                    encoding='utf-8')
    xref = CrossRefGraph()
    xref.edid_to_formid['ownerq'], xref.formid_to_edid['00000003'] = '00000003', 'OwnerQ'
    xref.record_type['00000003'], xref.record_scri['00000003'] = 'QUST', '00000001'
    xref.script_formid_to_edid.update({'00000001': 'Owner', '00000002': 'Filler'})
    xref.build_ref_as_int_map(str(path))
    assert xref.ref_as_base_form == {('owner', 'rhorn'), ('filler', 'rhorn')}
    out = ScriptConverter(xref).convert_standalone('Filler', filler.replace('\\r\\n', '\n'), 'Quest', 'Filler')
    assert 'OwnerQ.rHorn = rHorn\n' in out
    out = ScriptConverter(xref).convert_standalone('Owner', owner.replace('\\r\\n', '\n'), 'Quest', 'Owner')
    assert 'Form Property rHorn Auto' in out and '(rHorn as Sound)' in out
    moved = owner.replace('PlaySound rHorn', 'set rHorn to GetFormFromMod "A.esm" "1"\\r\\nPlayer.MoveTo rHorn')
    out = ScriptConverter(xref).convert_standalone('Owner', moved.replace('\\r\\n', '\n'), 'Quest', 'Owner')
    assert 'ObjectReference Property rHorn Auto' in out and '"A.esm") as ObjectReference' in out


def test_an_actor_argument_held_in_a_form_is_cast(fallout4):
    """GetFactionRelation and PushActorAway take an Actor."""
    out = _body('set rA to GetFormFromMod "A.esm" "1"\nset rA to rX.GetBaseObject\nset i to rA.GetType\n'
                'Player.PushActorAway rA 5\n'
                'if Player.GetFactionRelation rA == 1\nset i to 1\nendif\n', 'ref rA\nref rX\nint i\n')
    assert any('PushActorAway(Game.GetPlayer(), (rA as Actor), ' in line for line in out)
    assert any('GetFactionReaction(rA as Actor)' in line for line in out)
