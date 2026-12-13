"""The player's base Health on Fallout 4, net of the player rules ability's gap (script_convert.player_health_fallout4).

SetAV and ForceAV (both SetValue) on the player write n - the gap; GetBaseAV and GetPermAV read base + the gap;
another actor, the script's own subject, the current value and Mod are unchanged.

See: docs/fork/fo4_combat_feel.md#set-health
"""

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.player_health_fallout4 import HEALTH_GAP
from tests.test_script_converter import conv_expr, conv_line

GAP = f'{HEALTH_GAP}.GetValue()'


@pytest.fixture
def converter(monkeypatch):
    """A Fallout 4 converter."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    return ScriptConverter(CrossRefGraph())


@pytest.mark.parametrize('line, want', [
    ('Player.SetAV Health 1', f'Game.GetPlayer().SetValue(TES4AV_Health, (1) - {GAP})'),
    ('PlayerREF.ForceActorValue Health n', f'Game.GetPlayer().SetValue(TES4AV_Health, (n) - {GAP})'),
    ('JaniceKaplinskiRef.SetAV Health 1', 'JaniceKaplinskiRef.SetValue(TES4AV_Health, 1)'),
    ('player.ModAV Health 10', 'Game.GetPlayer().ModValue(TES4AV_Health, 10)')])
def test_a_base_write_on_the_player_takes_the_gap_off(converter, line, want):
    """Each line as converted."""
    assert conv_line(converter, line, 'Quest') == want


def test_a_base_read_on_the_player_adds_the_gap_and_names_the_global(converter):
    """Reads as converted; the global is a GlobalVariable property."""
    base = f'(Game.GetPlayer().GetBaseValue(TES4AV_Health) + {GAP})'
    assert conv_expr(converter, 'PlayerREF.GetBaseAV Health / 40 > 1', 'Quest') == f'{base} / 40 > 1'
    assert conv_expr(converter, 'player.getPermAV health > 1', 'Quest') == f'{base} > 1'
    assert conv_expr(converter, 'player.getav health > 1', 'Quest') == 'Game.GetPlayer().GetValue(TES4AV_Health) > 1'
    assert HEALTH_GAP not in conv_expr(converter, 'GetBaseAV health > 1', 'Actor')
    assert converter.get_property_refs()[HEALTH_GAP] == 'GlobalVariable'
