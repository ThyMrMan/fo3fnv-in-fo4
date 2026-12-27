"""Fallout 4: every converted poll holds while the player talks, as FO3/FNV's GameMode stops in the dialogue menu.

See: docs/reference/fallout_script_timing.md#dialogue-hold
"""
import pytest

from script_convert import target
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

SILENT = 'scn T\nshort x\nbegin GameMode\n  set x to 1\nend\n'
ASK, HOLD = '  Int TES4_Busy = TES4Polyfill.Busy()', '  If TES4_Busy == 2'


def fo4(monkeypatch, src: str, extends: str) -> str:
    """`src` as a Fallout 4 script extending `extends`, from its OnTimer poll on."""
    monkeypatch.setenv(target.TARGET_ENV, target.FALLOUT4)
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, extends, 'T')
    return out.split('Event OnTimer(', 1)[1]


@pytest.mark.parametrize('extends', ['Quest', 'ObjectReference', 'Actor', 'ActiveMagicEffect'])
def test_a_silent_poll_holds_before_its_body(monkeypatch, extends):
    """A poll that never speaks holds too, on the cheap test, and re-arms at its own interval."""
    src = SILENT.replace('GameMode', 'ScriptEffectUpdate') if extends == 'ActiveMagicEffect' else SILENT
    body = fo4(monkeypatch, src, extends)
    assert body.count('TES4Polyfill.Busy()') == 1 and body.index(ASK) < body.index('  If TES4_Busy == 1')
    assert HOLD in body.splitlines()
    assert body.index(HOLD) < body.index('myX = 1')
    assert 'PlayerIsInDialogue' not in body
    held = body[body.index(HOLD):].split('  EndIf', 1)[0]
    assert ('StartTimer(TES4_Delay)' in held) == (extends == 'Quest')


def test_a_speaking_actor_also_asks_its_own_dialogue(monkeypatch):
    """The speakers keep IsInDialogueWithPlayer beside the shared answer."""
    body = fo4(monkeypatch, 'scn T\nshort x\nbegin GameMode\n  set x to 1\n  sayto player SomeTopic\nend\n', 'Actor')
    assert '  If TES4_Busy == 2 || IsInDialogueWithPlayer()' in body


def test_a_dialogue_menu_block_runs_in_the_hold(monkeypatch):
    """`MenuMode 1009` bodies run inside the hold, before it re-arms."""
    body = fo4(monkeypatch, 'scn T\nshort x\nbegin MenuMode 1009\n  set x to 2\nend\n'
                            'begin GameMode\n  set x to 1\nend\n', 'Quest')
    held = body[body.index(HOLD):].split('  EndIf', 1)[0]
    assert 'myX = 2' in held


def test_a_polled_menumode_keeps_running_while_gamemode_holds(monkeypatch):
    """A bare MenuMode that polls is not held; only the GameMode body waits out the talk."""
    body = fo4(monkeypatch, 'scn T\nshort b\nbegin MenuMode\n  set b to 1\nend\nbegin GameMode\n  set b to 2\nend\n',
               'Quest')
    assert HOLD not in body.splitlines()
    assert '  If TES4Polyfill.Busy() == 0' in body
    assert '  If TES4Polyfill.MenuFrame()' in body
