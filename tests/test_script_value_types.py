"""Values given the Papyrus type their place needs, commands with no row, and message text, on Fallout 4.

See: docs/fork/nvse_script_language.md#value-types
"""

import pytest

from script_convert import pipeline as sc_pipeline
from script_convert.call_types import helper_type, outermost_call
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.message_format import joined
from script_convert.target import FALLOUT4, TARGET_ENV
from tools.generators.gen_extender_functions import REG

DECLS = 'ref rA\nref rB\nint i\nfloat f\narray_var a\nstring_var s\n'


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def body(monkeypatch):
    """Convert statements of a quest's GameMode block; its lines, stripped."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)

    def convert(statements: str) -> list:
        """The whole script's lines."""
        src = f'scn T\n{DECLS}begin GameMode\n{statements}\nend\n'
        out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Quest', 'T')
        return [line.strip() for line in out.splitlines()]
    return convert


# ---------------------------------------------------------------------------
# Tests as numbers
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('line, want', [
    ('let f *= (f > 0)', 'f = f * ((f > 0) as Int)'),
    ('let f -= f - i', 'f = f - (f - i)'),
    ('let f := f * !rA.IsChild', 'f = f * ((!rA.IsChild()) as Int)'),
    ('let i := !f', 'i = (!f) as Int'),
    ('AuxVarSetFlt "*x" (!0)', 'F3NV_Extender.AuxVarSetFlt(None, "*x", (!0) as Float, 0, "")'),
])
def test_a_test_in_arithmetic_is_a_number(body, line, want):
    """Papyrus takes no Bool there, and `!x as Int` is `!(x as Int)`."""
    assert want in body(line)


def test_a_weapon_test_is_stored_as_a_number(body):
    """Papyrus stores no Bool in an Int by itself."""
    got = [line for line in body('let i := IsWeaponRanged rA') if line.startswith('i = ')]
    assert len(got) == 1 and got[0].endswith(' as Int')


def test_a_file_check_in_arithmetic_is_a_number(body):
    """A helper's own declaration says it gives a Bool."""
    assert any(line.startswith('f = 2 - (F3NV_Extender.FileExists(') and line.endswith(' as Int)')
               for line in body('let f := 2 - (eval (FileExists "x.txt"))'))


def test_an_ordered_test_is_a_number(body):
    """`GetMapMarkerVisible < 2` compares 0, 1 or 2 in FNV."""
    assert 'If (SomeRef.IsMapMarkerVisible() as Int) < 2' in body('if SomeRef.GetMapMarkerVisible < 2\nendif')


# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('line, want', [
    ('AuxVarSetFlt "*x" a["time"] 1 rA',
     'F3NV_Extender.AuxVarSetFlt(rA, "*x", (CRUI_Array.Get(a, "time") as Float), 1 as Int, "")'),
    ('AuxVarSetRef "*x" 0', 'F3NV_Extender.AuxVarSetRef(None, "*x", None, 0, "")'),
    ('let s := AuxVarGetStr a["v"] 0 rA', 's = F3NV_Extender.AuxVarGetStr(rA, (CRUI_Array.Get(a, "v") as String), 0 as Int, "")'),
    ('let f := GetNumericGameSetting a["g"]', 'f = Game.GetGameSettingFloat((CRUI_Array.Get(a, "g") as String))'),
    ('SetNumericGameSetting fMove 3', 'F3NV_Extender.SetNumericGameSetting("fMove", 3 as Float)'),
    ('SetNumericGameSetting a["g"] f',
     'F3NV_Extender.SetNumericGameSetting((CRUI_Array.Get(a, "g") as String), f as Float)'),
    ('let i := GetRandomInRange 0 (f + 1)', 'i = Utility.RandomInt(0, (f + 1) as Int)'),
    ('RewardXP 100', 'TES4Polyfill.RewardXP(100)'),
    ('let f := rand 0 5 -1', 'f = Utility.RandomFloat(0, 5)'),
    ('let f := player.GetDistance2D a[0]',
     'f = TES4Polyfill.Distance2D(Game.GetPlayer(), (CRUI_Array.Get(a, 0) as ObjectReference))'),
    ('Ar_Erase a', 'CRUI_Array.Clear(a)'),
])
def test_an_argument_has_its_parameters_type(body, line, want):
    """An array element is read, and a number cast, as the parameter's type."""
    assert want in body(line)


def test_the_size_of_a_boxed_array_multiplies(body):
    """`Ar_Size *a * 2` is twice the size of the array in `a`."""
    assert any('CRUI_Array.Size(' in line and line.endswith(') * 2') for line in body('let i := (Ar_Size *a) * 2'))


def test_a_number_passed_to_a_functions_int_is_cast(monkeypatch):
    """A variable's type, or a helper's declared one, against the function's own."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    number = 'F3NV_Extender.ToNumber((x as String), false)'
    assert sc_pipeline._reconcile_udf_args(('None', number, 'v', 'v'), ['ObjectReference', 'Int', 'Int', 'Float'], {'v': 'Float'}) \
        == ['None', f'({number} as Int)', '(v as Int)', 'v']


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('line, want', [
    ('if rA.IsChild == 0\nendif', 'If !(rA.IsChild())'),
    ('if SomeRef.GetIsLockBroken\nendif', 'If SomeRef.IsLockBroken()'),
    ('let i := player.IsPCOverencumbered', 'i = Game.GetPlayer().IsOverEncumbered() as Int'),
])
def test_commands_on_fallout_4s_own_natives(body, line, want):
    """Each has a native that answers the same question."""
    assert want in body(line)


def test_a_tag_skill_read_from_a_command_is_a_note(body):
    """Its actor value has no property to name; it was written into one's name."""
    out = body('SetPlayerTagSkill (player.AuxVarGetStr "*x" 8) 0')
    assert not any('SuggestTag' in line for line in out)
    assert any(line.startswith(';NE:') and 'SetPlayerTagSkill' in line for line in out)


def test_an_unknown_command_is_a_note_with_a_value_of_its_type(body):
    """Bare or on a reference, a command with no row leaves no raw name behind."""
    out = body('let i := GetDebugMode\nlet rA := rB.GetMapMarkerRep')
    assert any(line.startswith('i = 0') and 'GetDebugMode' in line.partition(';')[2] for line in out)
    assert not any('GetMapMarkerRep' in line.partition(';')[0] for line in out)


def test_a_helpers_function_has_its_declared_type(monkeypatch):
    """Only a value that is that call as a whole."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    assert helper_type('F3NV_Extender.FileExists("a)", false)') == 'Bool'
    assert helper_type('F3NV_Extender.FileExists("a", false) || x') == ''
    assert outermost_call('Game.GetPlayer().PlaceAtMe(x)') == 'placeatme'


# ---------------------------------------------------------------------------
# INI settings
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('line, want', [
    ('let f := GetINIFloat_Cached "A:b" "x.ini" 100', 'f = F3NV_Extender.GetINIFloatOrDefault("A:b", "x.ini", "", 100 as Float)'),
    ('let f := GetINIFloat_Cached "A:b" "x.ini"', 'f = F3NV_Extender.GetINIFloat("A:b", "x.ini", "")'),
    ('let f := GetINIFloatOrDefault_Cached "A:b" "x.ini"', 'f = F3NV_Extender.GetINIFloat("A:b", "x.ini", "")'),
    ('let i := GetINIFltOrCreateC "A:b" "x.ini" 1 "; note"',
     'i = F3NV_Extender.GetINIFloatOrDefault("A:b", "x.ini", "", 1 as Float) as Int'),
    ('let f := GetINIFloatOrCreate_Cached "A:b" "x.ini"', 'f = F3NV_Extender.GetINIFloat("A:b", "x.ini", "")'),
    ('let s := GetINIString_Cached "A:b" "x.ini" "none"', 's = F3NV_Extender.GetINIStringOrDefault("A:b", "x.ini", "", "none")'),
    ('SetINIValC "A:b" f "x.ini" "; note"', 'F3NV_Extender.SetINIFloat("A:b", f as Float, "x.ini", "")'),
    ('SetINIValue_Cached "A:b" s "x.ini"', 'F3NV_Extender.SetINIString("A:b", s, "x.ini", "")'),
    ('SetINIIntC "A:b" f "x.ini"', 'F3NV_Extender.SetINIString("A:b", ((f as Int) as String), "x.ini", "")'),
    ('SetINIIntC ("A:" + s) #s "x.ini"',
     'F3NV_Extender.SetINIString("A:" + s, (((s as Float) as Int) as String), "x.ini", "")'),
    ('if HasINISettingC "A:b" "x.ini"\nendif', 'If F3NV_Extender.HasINISetting("A:b", "x.ini", "")'),
])
def test_cached_ini_settings(body, line, want):
    """ShowOff's names: a missing setting gives the call's own default."""
    assert want in body(line)


def test_a_setting_with_an_unknown_value_is_left_alone(body):
    """Writing 0 would change the player's file."""
    got = body('SetINIValC "A:b" (GetUIFloatAlt "HUDMainMenu\\x") "x.ini"')
    assert not any('SetINI' in line.split(';')[0] for line in got)
    assert any('GetUIFloatAlt' in line for line in got)


@pytest.mark.parametrize('line', ['SaveCachedIni "x.ini"', 'ReloadIniCache "x.ini"', 'ClearFileCacheShowOff "x.ini" 0'])
def test_the_ini_cache_has_nothing_to_do(body, line):
    """Our settings are read and written in the file."""
    assert any('INI files are read and written directly' in got for got in body(line))


# ---------------------------------------------------------------------------
# Message text
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('line, want', [
    (r'MessageBoxEx "in %qData\nvse%q%rVersion: %g%%" f',
     r'Debug.MessageBox("in \"Data\\nvse\"\nVersion: " + F3NV_Extender.FormatText("%g", 1, (f as String)) + "%")'),
    ('MessageBoxEx ("Missing.%r%rDisable %z.") s', r'Debug.MessageBox("Missing.\n\nDisable " + (s as String) + ".")'),
    ('MessageEx s', 'Debug.MessageBox(s)'),
    ('MessageBox Nuked', 'Debug.MessageBox("Nuked")'),
    ('MessageBox "Hello" "Yes" "No"', 'Debug.MessageBox("Hello")'),
    ('Message "Rank %.0f Fireball" i 10', 'TES4_Notify("Rank " + (i as String) + " Fireball")'),
    ('Message "100% done"', 'TES4_Notify("100% done")'),
])
def test_message_text(body, line, want):
    """`%r` and `%q` take no value; a text that is no literal is converted."""
    assert want in body(line)


def test_a_text_read_by_a_command_is_converted(body):
    """It was quoted as source text, which broke every script that calls this one."""
    assert any(line.startswith('Debug.MessageBox((F3NV_Extender.AuxVarGetStr(Game.GetPlayer(), "*z", 4 as Int')
               for line in body('MessageEx (player.AuxVarGetStr "*z" 4)'))


def test_a_specifier_without_a_value_stays():
    """`%` is also an ordinary character."""
    assert joined('%g of %g', [('x', 'Int')]) == '(x as String) + " of %g"'


def test_a_plugins_registrations_are_read():
    """JIP LN's, JohnnyGuitar's and ShowOff's macros, not the macro's definition."""
    source = '#define REG_CMD(name) x\n\tREG_CMD(A)\n\tREG_CMD_STR(B)\nREG_TYPED_CMD(C, Form)\n'
    assert REG.findall(source) == [('', 'A', ''), ('STR', 'B', ''), ('', 'C', 'Form')]
