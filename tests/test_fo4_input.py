"""Key, control and gamepad handlers, main loop callbacks and menu clicks of xNVSE and JIP LN on Fallout 4.

See: docs/fork/nvse_script_language.md#input
"""

from pathlib import Path
import re

import pytest

from script_convert import pipeline as sc_pipeline, udf_fallout4
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.lambdas_fallout4 import WHEEL_BUTTONS
from script_convert.target import FALLOUT4, TARGET_ENV

ROOT = Path(__file__).resolve().parents[1]
STATICS = ROOT / 'script_convert/static_scripts/fallout4'
INPUT_CPP = (ROOT / 'fo4_runtime/fo4_condition/input.cpp').read_text(encoding='utf-8')
WHEEL = (STATICS / 'F3NV_CompanionWheel.psc').read_text(encoding='utf-8')
POLYFILL = (STATICS / 'overrides/TES4Polyfill.psc').read_text(encoding='utf-8')
#: (FormID, EditorID, signature) of the graph's records.
RECORDS = (('00000001', 'SomeRef', 'ACHR'), ('00000002', 'MyUDF', 'SCPT'))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def convert(monkeypatch):
    """Statements of a GameMode block converted on Fallout 4 in script T: the lines, stripped."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig

    def lines(statements: str, decls: str = '', extends: str = 'Quest') -> list:
        """`statements` after `decls`, in a script on an `extends`."""
        source = f'scn T\n{decls}\nbegin GameMode\n{statements}\nend\n'
        return [line.strip() for line in ScriptConverter(xref).convert_standalone('T', source, extends, 'T').splitlines()]
    return lines


def _function(lines: list, name: str) -> list:
    """The header and body of function `name`."""
    start = next(i for i, line in enumerate(lines) if line.startswith(f'Function {name}('))
    return lines[start:lines.index('EndFunction', start)]


# ---------------------------------------------------------------------------
# Keys, controls and buttons
# ---------------------------------------------------------------------------

LISTEN = 'F3NV_Extender.ListenForInput("{0}", Self, "TES4_T", "TES4On_{0}_MyUDF", True, {1})'
STOP = 'F3NV_Extender.ListenForInput("{0}", None, "", "TES4On_{0}_MyUDF", False, {1})'


@pytest.mark.parametrize('kind', ('Key', 'Control', 'Trigger'))
@pytest.mark.parametrize('way', ('Down', 'Up'))
def test_a_key_control_or_trigger_handler_is_the_dlls_listener(convert, kind, way):
    """On with a code, off with one and off with none; the wrapper hands the function the code."""
    command, event = f'SetOn{kind}{way}EventHandler MyUDF', f'on{kind}{way}'.lower()
    out = convert(f'{command} 1 28\n{command} 0 28\n{command} 0')
    assert [line for line in out if 'ListenForInput' in line] == [
        LISTEN.format(event, 28), STOP.format(event, 28), STOP.format(event, -1)]
    assert _function(out, f'TES4On_{event}_MyUDF') == [
        f'Function TES4On_{event}_MyUDF(Int aiCode)', 'TES4_MyUDF.TES4Call(None, aiCode)']


def test_event_handler_names_with_a_code_are_the_same_listeners(convert):
    """`"OnKeyDown:28"`, a gamepad mask, a code joined on by `+ $`, and the removal without a code."""
    out = convert('SetEventHandler "OnKeyDown:28" MyUDF\nSetEventHandler "OnButtonDown:8192" MyUDF\n'
                  'SetEventHandler "OnKeyUp:" + $iKey MyUDF\nRemoveEventHandler "OnKeyDown:28" MyUDF\n'
                  'RemoveEventHandler "OnKeyDown" MyUDF', 'int iKey')
    assert [line for line in out if 'ListenForInput' in line] == [
        LISTEN.format('onkeydown', 28), LISTEN.format('onbuttondown', 8192), LISTEN.format('onkeyup', '(iKey as String) as Int'),
        STOP.format('onkeydown', 28), STOP.format('onkeydown', -1)]
    assert not any(';NE:' in line for line in out)


def test_a_key_that_is_a_float_or_an_array_element_is_an_int(convert):
    """The code is an Int parameter: an element is read as one, never through a Form."""
    out = '\n'.join(convert('let aKeys := Ar_List 28, 57\nSetOnKeyDownEventHandler MyUDF 1 fKey\n'
                            'SetOnKeyUpEventHandler MyUDF 1 aKeys[0]', 'float fKey\narray_var aKeys'))
    assert LISTEN.format('onkeydown', 'fKey as Int') in out
    element = re.search(r'"TES4On_onkeyup_MyUDF", True, (.*)\)', out)[1]
    assert 'CRUI_Array.Get(aKeys, 0) as Int' in element and 'as Form' not in element


def test_a_lambda_handler_takes_the_code_and_drops_its_result(convert):
    """Its wrapper carries the script's name, and `SetFunctionValue` is left out: nothing reads it."""
    out = convert('SetOnKeyDownEventHandler (begin function {int iPressed}\nset iLast to iPressed\n'
                  'SetFunctionValue 1\nend) 1 57', 'int iLast')
    assert 'F3NV_Extender.ListenForInput("onkeydown", Self, "TES4_T", "TES4On_onkeydown_T_TES4Lambda1", True, 57)' in out
    assert _function(out, 'TES4On_onkeydown_T_TES4Lambda1')[1] == 'TES4Lambda1(aiCode)'
    body = _function(out, 'TES4Lambda1')
    assert 'iLast = iPressed' in body and not any('TES4Result' in line for line in body)


def test_a_handler_that_is_no_function_stays_a_note(convert):
    """On or off, a name the plugin has no script of registers nothing."""
    out = convert('SetOnKeyDownEventHandler Nothing 1 28\nSetOnKeyDownEventHandler Nothing 0 28')
    assert not any('ListenForInput' in line for line in out) and sum(';NE:' in line for line in out) == 2


def test_key_and_control_reads_are_the_dlls(convert):
    """IsKeyPressed and IsControlPressed are Bools; GetControl and GetAltControl give the key."""
    out = convert('if IsKeyPressed 42\nset iKey to GetControl 5\nendif\nif IsControlPressed 6 == 0\n'
                  'set iKey to GetAltControl 5\nendif', 'int iKey')
    text = '\n'.join(out)
    assert re.search(r'If F3NV_Extender\.KeyPressed\(42( as Int)?\)$', text, re.M)
    assert re.search(r'If !\(?F3NV_Extender\.ControlPressed\(6( as Int)?\)', text)
    assert re.search(r'iKey = F3NV_Extender\.ControlKey\(5( as Int)?, false\)', text)
    assert re.search(r'iKey = F3NV_Extender\.ControlKey\(5( as Int)?, True\)', text) and ';NE:' not in text


@pytest.mark.parametrize('line, call', (
    ('DisableKey 47', 'SwitchOffKey(47 as Int, True, 0 as Int)'), ('EnableKey 47 1', 'SwitchOffKey(47 as Int, False, 1 as Int)'),
    ('DisableControl 13', 'SwitchOffControl(13 as Int, True, 0 as Int)'),
    ('EnableControl 13 2', 'SwitchOffControl(13 as Int, False, 2 as Int)'),
    ('TapKey 1', 'TapKey(1 as Int)'), ('HoldKey 17', 'HoldKey(17 as Int, True)'),
    ('ReleaseKey 17', 'HoldKey(17 as Int, False)'), ('TapControl 14', 'TapControl(14 as Int)')))
def test_keys_a_script_switches_off_or_presses_are_the_dlls(convert, line, call):
    """No mask is 0, which the DLL reads as both."""
    out = convert(line)
    assert f'F3NV_Extender.{call}' in out and not any(';NE:' in text for text in out)


def test_switched_off_keys_read_as_bools(convert):
    """IsKeyDisabled and IsControlDisabled alone and against a number."""
    text = '\n'.join(convert('if IsKeyDisabled 264 && IsControlDisabled 13 == 0\nset i to 1\nendif', 'int i'))
    assert re.search(r'If F3NV_Extender\.KeyOff\(264[^)]*\) && !\(?F3NV_Extender\.ControlOff\(13', text), text


def test_every_input_native_runs_off_the_main_thread():
    """input.cpp names each native it registers in AnyThread, and hears the triggers."""
    named = set(re.findall(r'"(\w+)", EXTENDER_SCRIPT', INPUT_CPP))
    assert named == set(re.findall(r'"(\w+)"', INPUT_CPP[INPUT_CPP.index('AnyThread(vm'):])) and 'TapControl' in named
    assert '"ontriggerdown", "ontriggerup"' in INPUT_CPP


# ---------------------------------------------------------------------------
# The main loop
# ---------------------------------------------------------------------------

def test_a_main_loop_callback_runs_on_its_reference(convert):
    """The named reference, an object script's own, or None for the player; frames 1 and modes 3 when left out."""
    call = 'F3NV_Extender.SetMainLoop(Self, "TES4_T", "TES4On_mainloop_MyUDF", True, {})'
    out = convert('SetGameMainLoopCallback MyUDF 1\nSomeRef.SGMLC MyUDF 1 5 9\nSGMLC MyUDF 0')
    assert call.format('1, 3, None') in out and call.format('5, 9, SomeRef') in out
    assert 'F3NV_Extender.SetMainLoop(None, "", "TES4On_mainloop_MyUDF", False, 1, 3, None)' in out
    assert _function(out, 'TES4On_mainloop_MyUDF') == [
        'Function TES4On_mainloop_MyUDF(ObjectReference akCaller)', 'TES4_MyUDF.TES4Call(akCaller)']
    assert call.format('10, 1, Self') in convert('SGMLC MyUDF 1 10 1', extends='ObjectReference')


def test_a_loop_that_asks_for_rain_gets_an_answer(convert):
    """YUPDate's loop stops the rain quest while IsRaining is 0, as it is indoors."""
    out = '\n'.join(convert('if IsRaining == 0\nset iWet to 0\nelseif eval IsRaining\nset iWet to 1\nendif', 'int iWet'))
    raining = 'Weather.GetCurrentWeather() && Weather.GetCurrentWeather().GetClassification() == 2'
    assert re.search(rf'If !\(*{re.escape(raining)}', out) and re.search(rf'ElseIf \(?{re.escape(raining)}', out)


def test_a_main_loop_switch_in_a_variable_is_passed(convert):
    """`SetGameMainLoopCallback <handler> bOn` starts or stops by the variable's value."""
    assert any('"TES4On_mainloop_MyUDF", bOn as Bool, 1, 3, None)' in line
               for line in convert('SetGameMainLoopCallback MyUDF bOn', 'short bOn'))


# ---------------------------------------------------------------------------
# Menu clicks
# ---------------------------------------------------------------------------

def test_a_click_on_the_companion_wheel_is_its_event(convert):
    """A button by path or by id, and a path all eight start with; other menus stay notes."""
    out = convert('SetOnMenuClickEventHandler MyUDF 1 "CompanionWheelMenu/NOGLOW_BRANCH/CWM_MainRect/CWM_Button_Use_Stim"\n'
                  'SetOnMenuClickEventHandler MyUDF 0 "CompanionWheelMenu#3"\n'
                  'SetOnMenuClickEventHandler MyUDF 1 "StartMenu#609"')
    names = 'Self, "TES4_T", "TES4Event_menuclick_MyUDF")'
    assert f'F3NV_Extender.RegisterCustomEvent("MenuClick:1075:1", {names}' in out
    assert f'F3NV_Extender.UnregisterCustomEvent("MenuClick:1075:3", {names}' in out
    assert sum(';NE:' in line for line in out) == 1
    every = convert('SetOnMenuClickEventHandler MyUDF 1 "CompanionWheelMenu\\NOGLOW_BRANCH\\CWM_MainRect"')
    assert sum('RegisterCustomEvent' in line for line in every) == 8


def test_the_wheel_sends_fnvs_tile_ids_and_names():
    """The converter's tile order is the wheel script's, and its buttons that differ from FNV's are mapped."""
    sent = dict(re.findall(r'names\[(\d)\] = "CWM_Button_(\w+)"', WHEEL))
    assert tuple(sent[str(i)].lower() for i in range(8)) == WHEEL_BUTTONS
    order = dict(re.findall(r'Int Property Button(\w+) = (\d)', WHEEL))
    assert [order[k] for k in ('Inventory', 'Talk', 'BackUp')] == ['3', '4', '6']
    mapped = dict(re.findall(r'aiButton == Button(\w+)\n\s+Return (\d)', WHEEL.split('Function TileOf(')[1].split('EndFunction')[0]))
    assert mapped == {'Inventory': str(WHEEL_BUTTONS.index('open_inventory')), 'BackUp': str(WHEEL_BUTTONS.index('back_up')),
                      'Talk': str(WHEEL_BUTTONS.index('talk_to'))}


# ---------------------------------------------------------------------------
# F3NV.dll and Papyrus
# ---------------------------------------------------------------------------

def test_the_dll_calls_the_polyfill_functions_there_are():
    """InputEvent and LoopEvent take what input.cpp passes, and a callback always says it is done."""
    assert 'CallPolyfill("InputEvent", host' in INPUT_CPP and 'CallPolyfill("LoopEvent", host' in INPUT_CPP
    assert 'Function InputEvent(Form akHost, String asScript, String asFunc, Int aiCode) Global' in POLYFILL
    loop = POLYFILL.split('Function LoopEvent(Form akHost, String asScript, String asFunc, Form akRef, Int aiLoop) Global')[1]
    assert 'LoopDone(aiLoop)' in loop.split('EndFunction')[0].split('EndIf')[-1]


def test_words_in_a_string_declare_no_form(tmp_path):
    """`"used a Stimpak"` is not a property `Stimpak`: the caller of a function that needs one gains it."""
    (tmp_path / 'X.psc').write_text('ScriptName X\n{Converted from TES4: X}\nString s = "used a Stimpak"\n'
                                    'Function F()\n  Y.TES4Call(None)\nEndFunction\n', encoding='utf-8')
    udf_fallout4.finish_calls(str(tmp_path), {'y': [('Stimpak', 'Potion')]}, {'X': ([('Y', ('None',))], {})})
    out = (tmp_path / 'X.psc').read_text(encoding='utf-8')
    assert 'Potion Property Stimpak Auto' in out and 'Y.TES4Call(None, Stimpak)' in out


@pytest.mark.parametrize('result', ['', 'Int '])
def test_a_functions_own_event_passes_its_host_as_self(tmp_path, result):
    """JSawyer's companion stimpak handler turns itself off and on: only TES4Call has the host as a parameter."""
    (tmp_path / 'X.psc').write_text(
        'ScriptName X extends Quest\n{Converted from TES4: X}\n'
        f'{result}Function TES4Call(ObjectReference akCallingRef, X TES4Host_X) Global\n  Listen(TES4Host_X)\nEndFunction\n\n'
        'Function TES4Event_menuclick_X(Var[] akArgs)\n  X.TES4Call(None)\nEndFunction\n', encoding='utf-8')
    udf_fallout4.finish_calls(str(tmp_path), {'x': [('TES4Host_X', 'X')]}, {'X': ([('X', ('None',))], {})})
    out = (tmp_path / 'X.psc').read_text(encoding='utf-8')
    assert 'X.TES4Call(None, Self)' in out and 'Listen(TES4Host_X)' in out and 'Property TES4Host_X' not in out


@pytest.mark.parametrize('result', ['', 'Int '])
def test_a_form_an_event_function_declares_is_a_parameter_too(tmp_path, result):
    """Agua Fria's startup call passed two forms its function had only as its event functions' properties."""
    (tmp_path / 'X.psc').write_text(
        'ScriptName X extends Quest\n{Converted from TES4: X}\n\nMessage Property Shown Auto Const\n\n'
        f'{result}Function TES4Call(ObjectReference akCallingRef) Global\n  Y.TES4Call(None)\nEndFunction\n\n'
        'Function TES4Event_a(Var[] akArgs)\n  Shown.Show()\nEndFunction\n', encoding='utf-8')
    udf_fallout4.finish_calls(str(tmp_path), {'x': [], 'y': [('Shown', 'Message')]}, {'X': ([('Y', ('None',))], {})})
    out = (tmp_path / 'X.psc').read_text(encoding='utf-8')
    assert 'Function TES4Call(ObjectReference akCallingRef, Message Shown) Global' in out
    assert 'Y.TES4Call(None, Shown)' in out and out.count('Property Shown') == 1


def test_a_handlers_code_is_an_int_to_its_function():
    """A function whose parameter is a Float takes the code as it is."""
    text = 'Function TES4On_onkeydown_X(Int aiCode)\n  X.TES4Call(None, aiCode)\nEndFunction'
    assert sc_pipeline._apply_udf_call_edit(text, 'X', ('None', 'aiCode'), ['ObjectReference', 'Float'], {}) == text
