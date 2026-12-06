# Leveled lists, encounter zones and respawn: Fallout 3 / New Vegas against Fallout 4

How the engine picks from a leveled list, what level it uses, how an
encounter zone locks its level, and when a cell resets, with what we convert.
XP and the player's level are in [fallout_leveling.md](fallout_leveling.md),
sleep and wait in [fallout_sleep_wait_travel.md](fallout_sleep_wait_travel.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are written
**plugin value (exe default)**. `Fallout3.exe` 1.7.0.4 was read only where
a row says FO3.

## Resolving a list

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Level used | the ref's encounter zone's locked level, else the player's (`GetReferenceLevel` 0x567e10) ✔; **+ an offset that is not random**: one global counter steps −1, 0, +1, −1 … across every call (iCalcLevelAdjustDown / Up **1**, exe, no plugin override), result at least 1 ✔ (FO3 0x75bb90 the same, decompiled ✔) | the same; Fallout4.esm sets both adjusts **0** ✔ |
| Containers | floor(level × the ref's level mult), at least 1 (0x488350) ✔ | — |
| Chance none | rolled per pick; an LVLG global replaces the byte (0x487790) ✔ | LVLG "Use Global" ✔ |
| Eligible | entries at or below the level; without flag 0x1 a uniform pick among those at the **highest** such level; with 0x1 among **all** of them (iLev{Char,Item}LevelDifferenceMax 0 = no floor) (`tesleveledlist.cpp:197–220`) ✔ | **the same rule** (pick 0x319310, flag byte +0x2b bit 0x1): with 0x1 every entry ≤ level down to level − the max difference (0 = no floor), else a uniform pick among the highest level ≤ level ✔; FO4 adds a per-entry chance none, a legendary-chance level re-roll between fEpicLootMin/Max (0x31a210) and a cap at the player's level when clamped ✔ |
| Count | flag 0x2: `count` separate picks; else one pick × count. Use All (0x4): one chance-none roll, then every entry. Nested lists use the original level ✔ | the same (0x317630): 0x2 separate picks; Use All 0x4 one list chance-none roll, then every entry ≤ level with its own chance none, cut to the list's max Use All count when set, × count; nested lists use the (clamped) level ✔ |

FNV lists (LVLI 2,738, LVLN 365, LVLC 343) by flags: 0: 854, 1: 198, 2: 672,
3: 1,194, 4: 528.

PC Level Mult (ACBS 0x80, level × 1000, calc min/max) is the same bit in both
✔; when FNV recalculates it is not traced ◇ on load.

## Encounter zones

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Fields | owner, rank, min level, flags Never Resets 0x1, Match PC Below Minimum 0x2; **no max** ✔ | + max level, location, workshop, disable combat boundary ✔ |
| Level | below the minimum → the minimum (unless 0x2); else min + (player − min) × fLevelScalingMult **1.0 (0.6)** = the player's (0x526190) ✔ | the same, capped at the max (0 = none), fLevelScalingMult 1.0 (0x494ec0) ✔ |
| Lock | **set once when the player enters a zone cell while unlocked** (0x526270, `tes.cpp:8920`) ✔; cleared on reset ◇ | stored at +0x44 (0x494ea0) ✔ |
| Reset allowed | unlocked: yes; Never Resets: never; else iHoursToRespawnCell after the player left (0x5262a0) ✔ | zone check 0x494fe0 ✔ |

FNV 17 zones, FO3 129; flags 0: 30, 1: 113, 2: 1, 3: 2.

## Respawn

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Hours | iHoursToRespawnCell **72** (exe; no plugin override, `global_object_initializers2.cpp:181`) ✔ | **168 (72)**; cleared locations iHoursToRespawnCellCleared **480 (144)** ✔, × the value of one of two hard-coded globals (0x31edb60 uncleared, 0x31edb98 cleared: the default objects `HoursToRespawnCellMult_DO` / `HoursToRespawnCellClearedMult_DO`, registered at 0x85550 / 0x85510 ✔; `HC_ManagerScript` sets them × 5 / × 4 in Survival and 1.0 otherwise ✔ script; ◇ which Fallout4.esm globals the DOs name) (0x4d2588) ✔ |
| Cell reset | a cell detached over 72 h ago resets; a ref in another zone waits on that zone; a zoned cell also needs the zone stamped after detach (0x54df30) ✔ outline; persistent and respawning-container refs ◇ | location cleared byte picks the timer ✔ |
| "No Reset" cell flag | none in either game: Never Resets on the zone does it ✔ | — |

## Ours

| Record | Ours |
|---|---|
| LVLI | `spike/items.py` `_leveled`: chance none, flags, entries (COED); lists over the entry limit split into level-1 sub-lists |
| LVLN / LVLC | `spike/npcs.py` `_list` (LVLC → LVLN); both packed by `records.pack_leveled` with FNV's flag bits (the same in FO4) |
| ECZN | `spike/locations.py` `encounter_zones`: owner, rank, min, flags; location 0, max 0 |
| XEZN on cells | `cell.py` (interiors), `exterior.py` (exteriors) |
| ACBS | `actor_data.py`: PC Level Mult, calc min/max, respawn; CONT respawns flag kept |

| Gap | Note |
|---|---|
| **LVLG global chance none lost** | not exported; `pack_leveled` writes none ([fo4_pipeline.md](../fork/fo4_pipeline.md), 18 lists) |
| **Placed actors' level modifier (XLCM) and zone (XEZN)** | not exported (0 keys in FNV ACHR.txt); FNV level mods Easy 0.5 / Medium 0.75 / Hard 1.25 / Boss 2 vs FO4 0.4 / 0.7 / 1 / 1.25; use count not measured |
| The ±1 level jitter | gone (FO4 ESM 0; no override written) |
| Respawn hours | 72 → 168 (480 cleared); nothing written |
| FO4 "cleared" | the location's cleared byte (+0x134) picks 480 h; a cell with no location or a never-cleared one gets 168 h ✔; our locations carry no LCEC / LCUN, so ◇ never cleared, always 168 h; zones have location 0 |
| Split lists | sub-lists at level 1 change the parent's highest-level pick (very large lists only) |

## Summary for the run session

1. **Respawn is 168 h, FNV 72 h**: iHoursToRespawnCell 72 (and Cleared, by
   choice) is one GMST each.
2. **The ±1 level cycle on leveled picks is gone**: iCalcLevelAdjustUp /
   Down 1 restores it (a counter cycling −1, 0, +1, not a random roll).
3. **LVLG global chance none (18 lists)** and placed actors' **level
   modifier (XLCM)** and **zone (XEZN)** are not exported, so they cannot
   convert; the level-modifier mults also differ (FNV 0.5 / 0.75 / 1.25 / 2).
4. Leveled flags, pick rules, encounter zone level and lock already match;
   FNV zones have no max, and ours write max 0.
