# Perk entry points: what FO3 and New Vegas use, and what reaches Fallout 4

Every perk entry point the FO3 and FNV plugins use, where the FNV engine
applies it, and whether our build carries it. Our design is in
[fo4_perks.md](../fork/fo4_perks.md#census); this page is a census of
what the code does today.

**Marks.** ✔ read in code or data. ◇ inferred. Counts are perks / effects
across the 16 FO3 and FNV plugins in `D:\F3NV Work\export`. FO3's ids 0–36
equal FNV's (`wbDefinitionsFO3.pas:1224`, `wbDefinitionsFNV.pas:1572`) ✔.
Call sites are in `references/fnv_decomp/src`. `Fallout3.exe` 1.7.0.4 passes
ids 10, 11, 17, 20, 21, 26, 27, 28, 30, 32, 35, 36 to ApplyPerkModifiers
(0x59bf50) as immediates; no such site for 18, 19 or any id from 37 up ✔
(a register-passed id would be missed ◇).

## How ours handles an id

`fo4_import/spike/perks.py` ✔: `ENTRY_POINTS` (an FO4 entry point),
`STAT_ENTRIES` (an ability), `VANILLA_EFFECTS` (a vanilla FO4 perk's
effect), `unarmed_moves.MOVES` (61, 62, 66); **any other id is dropped**.

| Carried | FNV ids |
|---|---|
| FO4 entry point | 0→35, 1, 2, 4→3, 6→4, 8→123, 9→22, 11→5, 12→6, 23→11, 25→13, 31→15, 32→16, 34→134, 36→17, 40→79, 54→134, 58→37, 59→103, 72→100 |
| Ability | 37 reload, 39 AP regen, 42 run speed, 43 attack speed, 44 rads consumed, 51 fast travel, 56 DT |
| Vanilla effect | 20→127, 29→155, 33→109, 35→107 |
| Rebuilt elsewhere | 41 Miss Fortune (`challenges.py`), 48 Jury Rigging and 68 item damage (`condition.py`), 57 Hand Loader (`ammo_casings.py`), 11 also `F3NV_SkillBook` |

## Dropped, by how much it shows

| id | Name | Perks | Where FNV applies it | FO4 match | Mark |
|---|---|---|---|---|---|
| **27** | Activate | 10: Cannibal, Mister Sandman, Robotics Expert, Ghastly Scavenger | `blk_00920000_od.cpp:6841` | **14 Activate** | ✔ |
| **21** | Add Leveled List On Death | 4: Contract Killer, Lawbringer (FO3), 2 FNV DLC | `actor.cpp:148643` | **9**, same name | ✔ |
| **10** | Gained Skill Points | 3: Educated (FO3, FNV), Logan's Loophole | `levelupmenu.cpp:3895` | none: `F3NV_CharacterRules` adds no perk term | ✔ |
| **52** | Knockdown Chance | 3 / 4 effects: Super Slam, 2 Dead Money | `actor.cpp:129598` | ◇ 51 Apply Combat Hit Spell | ✔ |
| 69–71 | Improved Detection, Spotting, Item Detection | 4: ED-E, Rex perks | `hudmainmenu.cpp:9256`; `blk_00920000_od.cpp:6475, 6495` | — | ✔ |
| 26 | Drinking Radiation | 2: Lead Belly (FO3), OWB implant | `bgsdehydration.cpp:4817` | the entry-44 ability | ✔ |
| 28 | Mysterious Stranger | 2 | `hudmainmenu.cpp:11391` | FO4's own: no entry point; ranks set PerksQuest stages 20 / 30, rank 3 entry 140, damage by perk MysteriousStrangerDamage (entry 35, 1000), odds VATSStrangerOdds 0.1 ✔ data | ✔ |
| 53 | Weapon Strength Req | 1: Weapon Handling | `interface.cpp:8550` | — (`requirement_spread.py` never reads it) | ✔ |
| 55 | Light Items | 1: Pack Rat | `inventorychanges.cpp:10227` | ◇ weight entry with a condition | ✔ |
| 46 | Meltdown | 1 | `actor.cpp:129562` | ◇ 51 | ✔ |
| 17 | Buy Price | 1: Master Trader (FO3) | `bartermenu.cpp:1752` | 8 | ✔ |
| 22 | Max Carry Weight | 1: Hoarder (OWB) | — | 10, or an ability | ✔ |
| 73 | "Reserved": **weapon weight mult** | 1: Heavyweight | `inventorychanges.cpp:4917` (form type WEAP) | — | ✔ |
| 38, 3, 64, 65, 67, 47 | Equip speed, attack AP, counter, left power attack, V.A.T.S. helper, see enemy health | 1 each | 67 `vatsmenu.cpp:3647`, 47 `:1763` | 3 → 79; 47 not needed | ✔ |

## Mapped but different

| Map | Difference | Mark |
|---|---|---|
| 0 → 35 | FNV after DT, FO4's on attack damage ([damage](fallout_damage.md)) | ✔ |
| 58 → 37 | Subtract DT becomes a negative Add on Mod Target Damage Resistance; works only through our DT hook | ✔ design |
| 20 → 127 | Computer Whiz: FNV a retry, FO4 a shorter lockout | ✔ |
| 35 → 107 | Grim Reaper's Sprint: FNV +20 AP, FO4 a chance of all AP | ✔ |
| 72 → 100 | FO4's applies once (0xe24b84) and only when the explosion's owner is the player: NPCs' Splash Damage does nothing | ✔ |
| 11 → 5 | FO4 applies entry 5 to the player only, when a book that teaches an actor value is read (0x465930; `lea ecx,[rsi+5]` then the perk call at 0x4659b3); our books are scripted, so it never fires for them | ✔ |

## Summary for the run session

1. **Activate (27) is dropped**: Cannibal, Mister Sandman, Robotics Expert
   and Ghastly Scavenger offer nothing (10 perks). FO4 entry 14 matches;
   `TES4Polyfill.StartCannibal` exists but nothing calls it from a perk.
2. **Add Leveled List On Death (21) is dropped**: Contract Killer and
   Lawbringer ears and fingers (FO3) never drop. FO4 entry 9 is the same.
3. **Educated (10) is dropped** (+2 skill points per level; FO3's Educated
   is +3).
4. Super Slam and the Dead Money knockdowns (52), Meltdown (46),
   Mysterious Stranger (28), Pack Rat (55), Weapon Handling (53), Lead Belly
   (26), Master Trader (17), Hoarder (22), Heavyweight (73) and the
   companion detection perks (69–71) are dropped.
5. **Doc fix**: `fo4_perks.md#census` describes 27, 28, 46, 52, 55 and
   10 as mapped; none is in `perks.py`, and nothing else handles them.
