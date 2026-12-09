"""FO3/FNV trading prices on Fallout 4: the combat rules perk's barter entries, FO4's settings, ShowBarterMenu N.

See: docs/fork/fo4_pipeline.md#barter-prices
"""

import struct
from pathlib import Path

import pytest

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import barter as B
from fo4_import.spike.combat_feel import fo4_settings
from fo4_import.spike.weapon_skills import MULTIPLY, MULTIPLY_AV, MULTIPLY_ONE_PLUS_AV
from script_convert.constants import FALLOUT4_HELPER_AVS, FALLOUT4_HELPER_PLUGIN
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV

#: The helper plugin's load index in these tests; the folder of Fallout 4's TES4Polyfill.
HELPER = 3
POLYFILL = Path(__file__).resolve().parents[1] / 'script_convert/static_scripts/fallout4/overrides'
#: FalloutNV.esm's and Fallout3.esm's barter settings (their exports), FalloutNV.exe's defaults, a zero base.
GAMES = {'plugin': {'fBarterBuyBase': 1.55, 'fBarterBuyMult': -0.45, 'fBarterSellBase': 0.45, 'fBarterSellMult': 0.45},
         'exe': {'fBarterBuyBase': 1.5, 'fBarterBuyMult': -0.5, 'fBarterSellBase': 0.5, 'fBarterSellMult': 0.5},
         'zero base': {'fBarterBuyBase': 1.2, 'fBarterBuyMult': 0.0, 'fBarterSellBase': 0.0, 'fBarterSellMult': 0.8}}


def fnv_price(game: dict, value: float, barter: int, percent: int, buying: bool) -> float:
    """FalloutNV.exe's price before rounding: skill factor (0x649050), N's shift and the value limit (0x72ED00)."""
    side = 'Buy' if buying else 'Sell'
    amount = value * (game[f'fBarter{side}Base'] + game[f'fBarter{side}Mult'] * barter / 100)
    amount *= 1 - percent / 100 if buying else 1 + percent / 100
    return max(amount, value) if buying else min(amount, value)


def fo4_price(entries: list, settings: dict, value: float, avs: dict, buying: bool, charisma: int) -> float:
    """Fallout4.exe's price (0x6C9020) with `entries` as the player's only barter perk entries."""
    top, low = settings['fBarterMax'], settings['fBarterMin']
    factor = top - (top - low) * charisma * 0.1
    amount = value * (max(factor, 1.0) if buying else min(max(1.0 / factor, 0.0), 1.0))
    for data, _, params in entries:
        if data[0] != (B.BUY if buying else B.SELL):
            continue
        epfd = dict(params)[b'EPFD']
        if data[1] == MULTIPLY:
            amount *= struct.unpack('<f', epfd)[0]
            continue
        av, mult = struct.unpack('<If', epfd)
        amount *= avs[av] * mult + (1.0 if data[1] == MULTIPLY_ONE_PLUS_AV else 0.0)
        assert data[1] in (MULTIPLY_AV, MULTIPLY_ONE_PLUS_AV)
    limit = settings['fBarterBuyMax' if buying else 'fBarterSellMax'] * value
    return max(amount, limit) if buying else min(amount, limit)


@pytest.mark.parametrize('game', GAMES)
@pytest.mark.parametrize('percent', (-100, -50, 0, 15, 30, 100))
def test_entries_price_as_the_source_game_across_the_skill_and_charisma(game, percent):
    """Every Barter 0-100, Charisma 1-10 and side: FO4's price with our settings and entries is FNV's."""
    entries, settings = B.BarterPrices(GAMES[game], HELPER).entries(), fo4_settings({})
    barter, shift = actor_value_form('Barter', HELPER), actor_value_form('BarterShift', HELPER)
    for skill in range(0, 101, 5):
        for charisma in (1, 5, 10):
            for buying in (True, False):
                got = fo4_price(entries, settings, 120.0, {barter: skill, shift: percent}, buying, charisma)
                assert got == pytest.approx(fnv_price(GAMES[game], 120.0, skill, percent, buying), rel=1e-5, abs=1e-3)


def test_entries_test_the_player_on_fo4s_two_tabs():
    """Owner tab only, two tabs as vanilla's; buy and sell."""
    entries = B.BarterPrices(GAMES['plugin'], HELPER).entries()
    assert {d[0] for d, _, _ in entries} == {B.BUY, B.SELL} and {d[2] for d, _, _ in entries} == {B.TABS}
    assert all(list(tabs) == [0] for _, tabs, _ in entries)


def test_settings_set_fo4s_factor_to_one_and_its_limits_to_value():
    """fo4_settings carries barter.SETTINGS whatever the source's settings."""
    assert {k: v for k, v in fo4_settings({}).items() if k.startswith('fBarter')} == B.SETTINGS


def test_the_polyfill_sets_the_helpers_barter_shift():
    """TES4Polyfill.ShowBarterMenu sets BarterShift at its helper id and puts it back to 0."""
    polyfill = (POLYFILL / 'TES4Polyfill.psc').read_text(encoding='utf-8')
    body = polyfill[polyfill.index('Function ShowBarterMenu('):]
    body = body[:body.index('EndFunction')]
    assert f'Game.GetFormFromFile(0x{FALLOUT4_HELPER_AVS["BarterShift"]:08X}, "{FALLOUT4_HELPER_PLUGIN}")' in body
    assert 'player.SetValue(shift, aiPercent as Float)' in body and body.rstrip().endswith('player.SetValue(shift, 0.0)')


@pytest.mark.parametrize('line,arg', [('ShowBarterMenu', '0'), ('ShowBarterMenu 30', '30'),
                                      ('ShowBarterMenu -50', '-50'), ('ShowBarterMenu;', '0'),
                                      ('ShowBarterMenu DialogueTenpenny.ShakesDiscount',
                                       'DialogueTenpenny.ShakesDiscount')])
def test_show_barter_menu_hands_its_percent_to_the_polyfill(monkeypatch, line, arg):
    """N reaches TES4Polyfill.ShowBarterMenu, a negative one too; none is 0."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', f'scn T\nbegin GameMode\n  {line}\nend\n', 'Quest', 'T')
    assert f'TES4Polyfill.ShowBarterMenu(((Self as ObjectReference) as Actor), {arg})' in out
