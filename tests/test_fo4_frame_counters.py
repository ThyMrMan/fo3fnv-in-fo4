"""Scripts that count frames, or an effect's seconds, keep the source games' pace on Fallout 4.

See: docs/commentary/script_convert.md#frame-counters
"""
import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV

AGAIN = 'TES4_NextPass = 0.01'
UP_TO = 'if nCount < 30\n    set nCount to nCount + 1\n    return\n  endif'


@pytest.fixture(autouse=True)
def fallout4(monkeypatch):
    """Convert for Fallout 4."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)


def _script(body: str, extends: str = 'ObjectReference', delay: float = 0.0, block: str = 'GameMode') -> str:
    """The Papyrus of a script with a few variables and `body` in its block."""
    conv = ScriptConverter(CrossRefGraph())
    conv.sc.quest_delay = delay
    return conv.convert_standalone('T', f'scn T\nshort nCount\nshort nState\nfloat T\nbegin {block}\n  {body}\nend\n', extends, 'T')


@pytest.mark.parametrize('body, test', [
    (UP_TO, 'nCount < 30'),
    ('if nCount >= 30\n    set nState to 1\n  else\n    set nCount to (nCount + 1)\n  endif', 'nCount < 30'),
    ('if nState == 1 && nCount > 9\n    set nState to 0\n  else\n    set nCount to nCount + 1\n  endif', 'nCount <= 9'),
    ('if nState == 1\n    set nState to 2\n  elseif nCount > 10 && nCount <= 40\n    set nCount to nCount + 1\n  endif', 'nCount <= 40'),
])
def test_a_frame_counter_asks_for_the_next_frame_until_its_count(body, test):
    """Each step is followed by the request, only while the count goes on."""
    lines = [line.strip() for line in _script(body).split('\n')]
    at = lines.index(AGAIN)
    assert lines[at - 1] in (f'If {test}', f'If ({test})') and lines[at - 2].startswith('nCount = nCount + 1')
    assert lines.count(AGAIN) == 1


def test_every_pass_of_a_counting_script_starts_at_its_own_interval():
    """The interval is set back before a pass can return; every re-arm uses it."""
    event = _script(UP_TO).split('Event OnTimer(')[1].split('EndEvent')[0]
    assert event.index('TES4_NextPass = 0.5') < event.index('TES4_Busy') < event.index('nCount = nCount + 1')
    assert 'StartTimer(0.5)' not in event and event.count('StartTimer(TES4_NextPass)') >= 4


@pytest.mark.parametrize('body', [
    'if nState == 1\n    set nCount to nCount + 1\n  endif',
    'if nCount == 3\n    set nCount to nCount + 1\n  endif',
    'if nCount < 30\n    if nState == 1\n      set nCount to nCount + 1\n    endif\n  endif',
    'if nCount < 30\n    set nState to nState + 1\n  endif',
    'if nCount < 30\n    set nCount to nCount + nState\n  endif',
    'set nCount to nCount + 1',
])
def test_a_counter_of_events_leaves_the_pace_alone(body):
    """A step that waits on something else counts events, not frames."""
    assert 'TES4_NextPass' not in _script(body)


@pytest.mark.parametrize('delay, marked', [(0.01, True), (0.1, False), (5.0, False), (0.0, False)])
def test_a_quest_counts_passes_at_its_own_delay(delay, marked):
    """Only a quest the source game ran every frame counts frames."""
    out = _script(UP_TO, 'Quest', delay)
    assert (AGAIN in out) == marked
    assert ('  TES4_NextPass = TES4_Delay\n' in out) == marked


@pytest.mark.parametrize('body, secs', [('set T to T - ScriptEffectElapsedSeconds', '0.1'),
                                        ('set T to T + ScriptEffectElapsedSeconds * 0.1', '0.5')])
def test_an_effect_that_counts_down_runs_at_the_timers_pace(body, secs):
    """A hologram's flicker counts down; a regeneration adds up and may stay slow."""
    assert f'StartTimer({secs})' in _script(body, 'ActiveMagicEffect', block='ScriptEffectUpdate')
