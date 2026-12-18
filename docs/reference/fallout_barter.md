# Trading and prices: Fallout 3 / New Vegas against Fallout 4

What an item costs to buy and sell, what decides the price, where vendors'
caps come from, what they trade, and how reputation changes prices. Item
condition's effect on value is in [fo4_condition.md](../fork/fo4_condition.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**. FO3's plugin values match FNV's.
`Fallout3.exe` 1.7.0.4 (Ghidra) runs the same condition value (0x600f60),
player-Barter factor (0x601900, set once at menu open), per-item price
with entry 0x11 on the buy side (0x916ef0) and ShowBarterMenu clamp
(0x915ed0) ✔. It also keeps an Oblivion-style disposition price (0x601e40)
whose callers do not reach the barter menu ◇.

## Fallout 3 and New Vegas

| Rule | Source | Mark |
|---|---|---|
| Value after condition = V × (Base + (1 − Base) × Mult × (10 h)^1.5); with the plugin's Base **0 (0.25)** and Mult **0.0316**, ≈ **V × h^1.5** | `ComputeItemValue` 0x647c00 (`gameplayformulas.cpp:88`) | ✔ |
| **Only the player's Barter skill counts**: buy × (**1.55 (1.5)** − **0.45 (0.5)** × skill/100), sell × (**0.45 (0.5)** + **0.45 (0.5)** × skill/100); at Barter 100, buy × 1.10, sell × 0.90. The vendor's skill plays no part. | 0x649050 (`gameplayformulas.cpp:696`); read at menu open (`bartermenu.cpp:1017`) | ✔ |
| Per item: buy max(V′ × buy × mod, V′) with perk entry 0x11; sell min(V′ × sell × mod, V′). Casino chips and money items skip the skill factor. | `bartermenu.cpp:1729` | ✔ |
| **`ShowBarterMenu N`** shifts prices by N % (±100): positive cheapens buying and raises selling. 26 scripted uses in FalloutNV.esm (Novac by reputation threshold, Freeside by reputation 10–30 %, one −25 markup), **38 INFO scripts in Fallout3.esm** (−15 to +30, 3 by the variable `DialogueTenpenny.ShakesDiscount`), 5 Gun Runners' Arsenal, 2 Honest Hearts. The engine itself has no karma or fame pricing. | `bartermenu.cpp:1015`; INFO scripts | ✔ |
| Stock and caps: the items in the vendor's merchant container (ACHR XMRC; 76 in FalloutNV.esm), caps are Caps001; a deal the merchant can't pay is refused. Restock on weekdays 0 and 3 ([vendors](fallout_vendors.md#restock)). | `bartermenu.cpp:2152` | ✔ |
| What a vendor trades: the NPC's AIDT Services bits; they filter only the vendor's side ([vendors](fallout_vendors.md)). The player-side filter (`FUN_0072e570`) never checks item ownership, so every vendor buys stolen goods. | `bartermenu.cpp:520–553`, `2740–2741` | ✔ |

## Fallout 4

| Rule | Source | Mark |
|---|---|---|
| factor = fBarterMax **3.5** − (3.5 − fBarterMin **2.0 (1.5)**) × ◇ Charisma × 0.1. Buy V × max(factor, 1), perk entry 8, never below fBarterBuyMax **1.2 (1.05)** × V; sell V × clamp(1 ÷ factor, 0, 1), perk entry 0x3C, never above fBarterSellMax **0.8 (0.95)** × V. So buying costs **2.0–3.35× value**, selling pays 0.29–0.5×. | 0x6c9020 | ✔; ◇ Charisma |
| Entries 8 and 0x3C have two condition tabs, the perk owner (the player) and the **vendor**, not the item: 0x436b50 builds the second subject from a reference, and vanilla's second-tab conditions test vendors (GetIsID DN054 Atom Cats NPCs, GetInFaction FarmDiscountFaction). All 26 vanilla entries use Multiply Value. | 0x6c9020, 0x436b50; Fallout4.esm | ✔ |
| Caps are items in the vendor chest; restock every iDaysToRespawnVendor **2** days. | GMST | ✔ |
| The vendor **faction** carries VEND (keyword buy/sell list), VENC (chest), VENV (hours, radius, stolen flags), PLVD. | xEdit; data | ✔ |

## What we convert

| Rule | Ours |
|---|---|
| Price formula | **The source's** (fixed in code, not built): fBarterMin/Max = 1 and fBarterBuyMax/SellMax = 1, and the combat rules perk prices by the player's Barter with the source's fBarter* settings (`spike/barter.py`, [barter prices](../fork/fo4_pipeline.md#barter-prices)) |
| Discounts | **Kept** (fixed in code, not built): `ShowBarterMenu N` passes N to `TES4Polyfill.ShowBarterMenu`, which holds it in the helper's `BarterShift` while the menu is open; FO3 Master Trader maps to entry 8 |
| Vendors | `spike/vendors.py`: XMRC chests, AIDT Services → a vendor FACT with VEND (`VendorItemsMisc` or a keyword list), VENC, VENV (0–24 h, radius 500, buys stolen) |
| Caps | Caps001 stays FO4's caps (`spike/items.py`); casino chips (`CHIP`) and Caravan money (`CMNY`) become MISC tagged with `F3NV_CasinoChip` / `F3NV_CaravanMoney`, and `F3NV.dll` (`barter.cpp`, hook at `0x34C7ED`) returns `1.0×` base value for those keywords so the Barter skill factor skips them ([casino plan](../fork/fo4_casino_plan.md)) |
| Condition | value × h^1.5 by eleven condition mods (`spike/condition.py`) |

## Summary for the run session

1. **Prices are FO4's and steep**: buying costs 2.0–3.35× an item's value
   by Charisma, against FNV's 1.10–1.55× by the player's Barter skill;
   selling pays 0.29–0.5× against 0.45–0.90×. Lever ◇: set fBarterMin and
   fBarterMax so FO4's factor spans FNV's range (FO4 reads Charisma, not
   Barter; matching the skill needs a perk on entry points 8 and 0x3C,
   scaled by our Barter actor value).
2. **Reputation and quest discounts are lost**: `ShowBarterMenu N` drops N
   (71 uses across FNV, FO3 and two DLCs). Lever: pass N to
   `TES4Polyfill.ShowBarterMenu` and apply it while the menu is open (a
   temporary perk on entry points 8 and 0x3C).
   Items 1 and 2 are fixed in code, not built
   ([barter prices](../fork/fo4_pipeline.md#barter-prices)).
3. Chips and Caravan money skip the Barter factor in `F3NV.dll` (`barter.cpp`,
   matching `F3NV_CasinoChip` / `F3NV_CaravanMoney`, built but awaiting in-game check).
4. Vendors buy stolen goods by our VENV, which matches FNV (`bartermenu.cpp:520–553`
   has no ownership/stolen check on the player-side filter) ✔.
