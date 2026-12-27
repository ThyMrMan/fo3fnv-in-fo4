"""What a converted poll asks before its body: one F3NV.dll answer (busy.cpp), and the scripts' own way without it.

See: docs/reference/fallout_script_timing.md#busy
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'script_convert' / 'static_scripts' / 'fallout4'
PLUGIN = ROOT / 'fo4_runtime' / 'fo4_condition'
NATIVES = ('Now', 'Talk', 'Quiet', 'Live')
GUARD = 'If F4SE.GetPluginVersion("F3NV") >= '


def functions(path: Path) -> dict:
    """{name: body} of a script's functions, without their docstrings."""
    return dict(re.findall(r'^(?:[\w\[\]]+ )?Function (\w+)\([^\n]*\n(?:  \{[^}]*\}\n)?(.*?)^EndFunction',
                           path.read_text(encoding='utf-8'), re.M | re.S))


POLYFILL, STATE = functions(SCRIPTS / 'overrides' / 'TES4Polyfill.psc'), functions(SCRIPTS / 'F3NV_State.psc')


def test_the_plugin_registers_what_the_script_declares():
    """busy.cpp is built and registers each native F3NV_Busy declares, none waiting a frame."""
    native, declared = (PLUGIN / 'busy.cpp').read_text(), (SCRIPTS / 'F3NV_Busy.psc').read_text()
    assert ' busy.cpp ' in (PLUGIN / 'build.bat').read_text()
    assert 'RegisterBusy(vm);' in (PLUGIN / 'plugin.cpp').read_text()
    assert 'BUSY_SCRIPT = "F3NV_Busy"' in native
    assert re.findall(r'Function (\w+)\(.*Global Native', declared) == list(NATIVES)
    assert all(f'"{name}", BUSY_SCRIPT' in native for name in NATIVES)
    flagged = re.search(r'for \(const char \*name : \{(.*?)\}\)\s+vm->SetFunctionFlags\(BUSY_SCRIPT, name, '
                        r'IFunction::kFunctionFlag_NoWait\)', native)
    assert re.findall(r'\w+', flagged[1]) == list(NATIVES)


@pytest.mark.parametrize('body', [body for body in (*POLYFILL.values(), *STATE.values()) if 'F3NV_Busy.' in body])
def test_no_script_asks_an_older_plugin(body):
    """The natives are used only after a version test this plugin passes."""
    version = int(re.search(r'kVersion,\s+(\d+),', (PLUGIN / 'plugin.cpp').read_text())[1])
    assert body.index(GUARD) < body.index('F3NV_Busy.')
    assert int(body.split(GUARD, 1)[1].split()[0]) == 21 <= version


def test_each_question_keeps_its_way_without_the_plugin():
    """The Papyrus answers stay for a missing or older F3NV.dll."""
    assert 'Utility.IsInMenuMode() || UI.IsMenuOpen("SleepWaitMenu")' in POLYFILL['InMenuMode']
    assert 'kept.StillTalking()' in POLYFILL['PlayerTalks']
    assert 'InMenuMode()' in POLYFILL['Busy'] and 'PlayerTalks()' in POLYFILL['Busy']
    assert 'Is3DLoaded()' in POLYFILL['SafeGameModeGate'] and 'IsAttached()' in POLYFILL['SafeGameModeGate']


def test_the_plugin_counts_the_same_menus():
    """busy.cpp's menus are the ones InMenuMode names."""
    listed = re.search(r'menus\[\] = \{(.*?)\}', (PLUGIN / 'busy.cpp').read_text())[1]
    assert re.findall(r'"(\w+)"', listed) == re.findall(r'IsMenuOpen\("(\w+)"\)', POLYFILL['InMenuMode'])


def test_a_talk_between_two_scenes_is_not_forgotten():
    """The plugin, which sees the change of scene, is asked before TalkOver (#48)."""
    body = POLYFILL['PlayerIsInDialogue']
    assert body.index('F3NV_Busy.Now()') < body.index('GetCurrentScene()') < body.index('TalkOver(')


def test_a_new_line_is_kept_before_the_plugin_hears_of_it():
    """A poll the plugin sends back to the scripts finds the new speaker."""
    assert STATE['Talked'].index('Talker = akSpeaker') < STATE['Talked'].index('F3NV_Busy.Talk(akSpeaker)')


def test_a_load_makes_the_plugin_ask_the_scripts_again():
    """The plugin's own speaker is not in a save: a load or new game drops it."""
    message = (PLUGIN / 'plugin.cpp').read_text().split('void OnMessage(', 1)[1].split('\n}', 1)[0]
    assert message.count('ResetBusy();') == 2
