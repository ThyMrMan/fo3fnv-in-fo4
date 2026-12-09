"""FO3/FNV's trading prices on Fallout 4: the player's Barter skill and ShowBarterMenu's percent.

FalloutNV.exe buys an item of value V at V x (fBarterBuyBase + fBarterBuyMult x Barter / 100) and sells at
V x (fBarterSellBase + fBarterSellMult x Barter / 100) (0x649050, the player's Barter only), then x (1 - N / 100)
and x (1 + N / 100) for ShowBarterMenu N, never past V (0x72ED00); Fallout3.exe alike (0x601900, 0x916EF0).
Fallout4.exe (0x6C9020) prices V x its Charisma factor, then Mod Buy Prices (8) or Mod Sell Prices (60), then
clamps at fBarterBuyMax or fBarterSellMax x V. SETTINGS make the factor 1 and the clamps V; the combat rules perk's
entries carry the skill and N (the player's BarterShift, set by TES4Polyfill.ShowBarterMenu).

See: docs/fork/fo4_pipeline.md#barter-prices
"""

import struct

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike.weapon_skills import FLOAT_PARAM, MULTIPLY, MULTIPLY_AV, MULTIPLY_ONE_PLUS_AV, av_param, player

#: FO4 entry points Mod Buy Prices and Mod Sell Prices, and their tab count (owner, vendor; vanilla's).
BUY, SELL, TABS = 8, 60, 2
#: FO4 settings: a factor of 1 whatever Charisma, buying never under value, selling never over (FNV's limits).
SETTINGS = {'fBarterMin': 1.0, 'fBarterMax': 1.0, 'fBarterBuyMax': 1.0, 'fBarterSellMax': 1.0}
#: Per side: entry point, the source's base and per-skill settings, the price change per point of N.
SIDES = ((BUY, 'fBarterBuyBase', 'fBarterBuyMult', -0.01), (SELL, 'fBarterSellBase', 'fBarterSellMult', 0.01))


class BarterPrices:
    """The combat rules perk's price entries."""

    def __init__(self, settings: dict, helper_index: int):
        """Source `settings` (fnv_settings); helper plugin `helper_index`."""
        self.settings = settings
        self.barter = actor_value_form('Barter', helper_index)
        self.shift = actor_value_form('BarterShift', helper_index)

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: per side, base x (1 + Barter x mult / (100 x base)), then x (1 -/+ N / 100);
        Multiply Actor Value Mult on a base of 0. None without the helper's Barter."""
        if self.barter is None:
            return []
        out, owner = [], {0: player()}
        for entry, base_name, mult_name, per_point in SIDES:
            base, mult = self.settings.get(base_name, 0.0), self.settings.get(mult_name, 0.0)
            if base:
                out += [(bytes([entry, MULTIPLY, TABS]), owner, [(b'EPFT', bytes([FLOAT_PARAM])),
                                                                (b'EPFD', struct.pack('<f', base))]),
                        (bytes([entry, MULTIPLY_ONE_PLUS_AV, TABS]), owner, av_param(self.barter, mult / (100 * base)))]
            else:
                out.append((bytes([entry, MULTIPLY_AV, TABS]), owner, av_param(self.barter, mult / 100)))
            if self.shift is not None:
                out.append((bytes([entry, MULTIPLY_ONE_PLUS_AV, TABS]), owner, av_param(self.shift, per_point)))
        return out
