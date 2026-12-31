# Vendors: Fallout 3 / New Vegas against Fallout 4 and ours

What makes an actor a vendor, what its services bits filter, how stock and
caps restock, vendor repair, hours, and what our vendor factions carry.
Prices are in [fallout_barter.md](fallout_barter.md), repair cost in
[fo4_condition.md#vendor-repair](../fork/fo4_condition.md#vendor-repair).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`). Settings are written **plugin value (exe
default)**.

## What a vendor is

| Rule | FNV / FO3 | Mark |
|---|---|---|
| Stock | the merchant chest on the placed actor (ACHR XMRC): FalloutNV.esm 76 chests on 73 bases, Fallout3.esm 44; chests stand in a holding cell. A script changes it with `SetMerchantContainer` (FO3 15 lines, FNV none; [ours](../fork/fo4_pipeline.md#merchant-chests)) | ✔ |
| Caps | items in the chest: 67 of 76 FNV chests hold a caps leveled list, 8 Caps001; FO3 39 of 44 `VendorChestCaps*` | ✔ |
| Services | AIDT bits: 0 weapons, 1 armor, 2 alcohol, 3 books, 4 food, 5 chems, 6 stimpaks, 10 misc, 14 training, 16 recharge, 17 repair; FNV 115 of 5,394 actors, FO3 89 of 2,180; FO3 also uses bits 13 (21 actors) and 7 (3), Oblivion's Potions and Lights (xEdit), which FO3's merchant filter (0x918a80) never reads | ✔ |
| **The bits filter only the vendor's side** | `IsFilteredFromBarter` 0x72e6c0 (`bartermenu.cpp:3437`) on the merchant's list (`:2741`): weapons and ammo bit 0, armor 1, misc 10, books 3, notes 10 when valued, keys never, ingestibles by kind; **the player's side (0x72e570, `:2740`) checks only unsellable, quest, unplayable and keys, so an FNV vendor buys anything sellable** | ✔ |
| Opening | only by `ShowBarterMenu` in a result script; FACT has no vendor fields (only "Allow Sell") | ✔ |

## <a id="restock"></a>Restock

FNV checks once a day, on each actor update, whether the weekday equals one
of two settings, **0 and 3** (`iMerchantRespawnDay1/2`, read in FO3 at 0x7eef5e ✔; no plugin
override), and then resets the merchant container
(`actor.cpp:136101–136110`, `global_object_initializers2.cpp:772,775`) ✔
values, ◇ meaning: Sunday and Wednesday. Chests carry Respawns (FNV 70 of 76,
FO3 43 of 44) and caps restock with the stock ✔.

FO4 restocks **when barter opens** (0x6470e0, called from 0x2ebb58): if
today is at least iDaysToRespawnVendor **2 (1)** days past the faction's last
restock day, it stores today and resets the faction's VENC chest (REFR slot
177, 0x516640): a Respawns chest is wiped and refilled from its CNTO list; a
non-Respawns chest loses only stacks with extra type 0x2e (◇ leveled items)
and re-rolls its entries ✔. Vanilla chests
carry caps leveled lists (`LLC_Caps_Vendor_*`), so caps restock too ✔.

## FO4 barter filter

`nsBarterMenu::ValidFunc` (0xa4f280) runs every item through the vendor
faction filter 0xc68a40 ✔:

- the faction is the actor's (+0x330); **no vendor faction → nothing
  trades**; no VEND list and no "Everything Not In List" → nothing;
- an item matches when one of its keywords is in the VEND list (a MISC item
  also when one of its components is); Everything Not In List inverts;
- **the list applies to both sides**: the vendor's chest and the player's
  items; on the player's side a stolen item also needs Buys Stolen, an
  unstolen one Buys NonStolen.

## Ours (`fo4_import/spike/vendors.py`)

One vendor faction per chest-vendor: VENC the chest, VENV 0–24 h, radius
500, stolen and unstolen; PLVD Near Self (`:94–102`) ✔. VEND: the general
store list when the services include goods or no consumables, else a keyword
list of the consumables (`:96`, `:105`) ✔. Respawns kept (`items.py`).
Vendor repair: `ShowRepairMenu` → `F3NV_ConditionCalls.ShowRepairMenu`, skill
from `npc_skills.py`, built, not played; caps paid don't reach the vendor's
chest ✔.

| Gap | Count |
|---|---|
| **Consumable-only vendors refuse the player's weapons and armor** (FO4's list filters both sides, 0xc68a40 ✔; FNV buys anything) | FNV 12, FO3 21 |
| Partial-goods vendors become general stores, showing chest items FNV hid | FNV 26, FO3 20 |
| Restock every 2 days, not on weekdays 0 and 3 | all 120 base-game chests |
| Actors with services but no chest get no vendor faction, so **FO4 barter with them trades nothing** (0xc68a40 refuses every item) ✔; how many a script opens barter with is uncounted | FNV 55, FO3 45 |
| `ShowBarterMenu N` discount dropped | [barter](fallout_barter.md) |
| FO3 service bits 13 and 7; FACT Allow Sell | 24 actors; the bits do nothing in FO3's barter |

## Summary for the run session

1. **Some vendors won't buy the player's guns or armor**: FNV's services
   bits only filter what the vendor shows; ours puts them on FO4's VEND list
   (33 consumable-only vendors). FO4 applies one list to both sides
   (0xc68a40), so FNV's split cannot be written as records. Lever: VEND the
   general list for every vendor, and stock the vendor's own chest only with
   what the bits allow.
2. Restock is FO4's 2 days, not FNV's twice a week.
3. Vendor repair is built but unplayed; its caps never reach the vendor.
