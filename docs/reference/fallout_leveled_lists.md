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

## <a id="level-modifier"></a>Level modifier

A placed leveled actor's XLCM (s32, 0–3) picks one of four settings; the
actor's level is floor(level × that setting), at least 1. Both games number
the tiers alike, so XLCM is copied and the four settings carry the source's.

| | FO3 / FNV | FO4 |
|---|---|---|
| Tiers | Easy, Medium, Hard, Boss: a table at Fallout3.exe 0x10fdedc indexed by the modifier (0x5e9c10; 4 = none, 1.0) ✔ | Easy, Medium, Hard, Very Hard: a table at Fallout4.exe 0x2eda158, index < 4 (0x2a7ea0) ✔ |
| Settings (plugin, exe) | fLeveledActorMult Easy / Medium / Hard / Boss **0.5 / 0.75 / 1.25 / 2.0** (both ESMs), exe 0.25 / 0.5 / 0.75 / 1.0 ✔ | fLeveledActorMult Easy / Medium / Hard / VeryHard **0.4 / 0.7 / 1.0 / 1.25** (Fallout4.esm) ✔ |
| Level | floor((the leveled level 0x75bb90, jitter included) × mult), at least 1 (Fallout3.exe 0x72a780) ✔ | floor(level × mult), at least 1 (0x5d62e0 `GetLeveledEncounterValue`, 0x1153c30) ✔; which level 0x562aa0 returns ◇ |

Ours: FO4's four GMSTs take the source's four values by tier
(`combat_feel.CARRIED`, VeryHard ← Boss), so every tier multiplies as in
the source; FNV was read through FO3's exe only ◇ (the same GMSTs and
values).

Placed actors carrying XLCM (source plugins, read directly): FalloutNV.esm
ACHR 178 / ACRE 119 (tiers 0–3: 87 / 126 / 79 / 5), HonestHearts 8, the other
FNV DLCs 0; Fallout3.esm ACHR 1,042 / ACRE 1,814, Anchorage 249, ThePitt 261,
BrokenSteel 345, PointLookout 291, Zeta 294. FO3 also puts XLCM on 222 REFRs
(markers: 175 STAT, 47 IDLM), which nothing reads; they are exported, not
converted. Ref XEZN: FalloutNV.esm 16, Fallout3.esm 381, BrokenSteel 22 (all
Fallout3.esm's zones, which a DLC export layers in), PointLookout 11.
LVLG (LVLI only in xEdit's FO3/FNV definitions): FalloutNV.esm 37, FO3 30
(23 / 16 name `ScroungerOdds`), DLCs 1–3 each. WRLD XEZN: Fallout3.esm 19,
DLCs 2–12, FalloutNV.esm 0.

## Ours

| Record | Ours |
|---|---|
| LVLI | `spike/items.py` `_leveled`: chance none, flags, LVLG global, entries (COED); lists over the entry limit split into level-1 sub-lists (the global stays on the parent) |
| LVLN / LVLC | `spike/npcs.py` `_list` (LVLC → LVLN); both packed by `records.pack_leveled` with FNV's flag bits (the same in FO4) and LVLG when the source has one |
| ECZN | `spike/locations.py` `encounter_zones`: owner, rank, min, flags; location 0, max 0 |
| XEZN on cells | `cell.py` (interiors), `exterior.py` (exteriors) |
| XEZN on worldspaces | `exterior.py` `_world` |
| XEZN, XLCM on placed actors | `npcs.leveled_actor` (ACHR and ACRE) |
| ACBS | `actor_data.py`: PC Level Mult, calc min/max, respawn; CONT respawns flag kept |

The export dumps `LVLG.Global` (LVLI, LVLN, LVLC), `XEZN.EncounterZone` and
`XLCM.LevelModifier` (ACHR, ACRE, REFR, PGRE) and a worldspace's
`XEZN.EncounterZone` (`fo3fnv_export/record_types/falloutnv.py`).

| Gap | Note |
|---|---|
| The ±1 level jitter | the source's 1 / 1 written ([carried settings](../fork/fo4_combat_feel.md#carried-settings)) |
| Respawn hours | the source's 72 written for both timers (same link) |
| FO4 "cleared" | the location's cleared byte (+0x134) picks 480 h; a cell with no location or a never-cleared one gets 168 h ✔; our locations carry no LCEC / LCUN, so ◇ never cleared, always 168 h; zones have location 0 |
| Split lists | sub-lists at level 1 change the parent's highest-level pick (very large lists only) |

## Summary for the run session

1. **Respawn is 168 h, FNV 72 h**: iHoursToRespawnCell 72 (and Cleared, by
   choice) is one GMST each.
2. **The ±1 level cycle on leveled picks is gone**: iCalcLevelAdjustUp /
   Down 1 restores it (a counter cycling −1, 0, +1, not a random roll).
3. **LVLG global chance none** and placed actors' **level modifier (XLCM)**
   and **zone (XEZN)** are exported and converted (in code, needs a fresh
   export); the level-modifier mults carry the source's 0.5 / 0.75 / 1.25 / 2
   over FO4's 0.4 / 0.7 / 1 / 1.25 ([level modifier](#level-modifier)).
4. Leveled flags, pick rules, encounter zone level and lock already match;
   FNV zones have no max, and ours write max 0.
