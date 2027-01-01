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
effect), `unarmed_moves.MOVES` (61, 62, 65, 66), `perk_specials` (28, 46, 52, 55, 70, 73); any other id
is made elsewhere (`ELSEWHERE`) or **dropped**.

| Carried | FNV ids |
|---|---|
| FO4 entry point | 0→35, 1, 2, 4→3, 6→4, 8→123, 9→22, 11→5, 12→6, 17→8, 21→9, 23→11, 25→13, 27→14, 31→15, 32→16, 34→134, 36→17, 40→79, 54→134, 58→37, 59→103, 72→100 |
| Ability | 10 skill points (`SkillPointsBonus`, added by `F3NV_CharacterRules.TopUp`), 22 carry weight, 26 and 44 rads consumed, 37 reload, 38 draw and holster, 39 AP regen, 42 run speed, 43 attack speed, 51 fast travel, 56 DT, 69 Enhanced Sensors, 28 Mysterious Stranger, 55 Pack Rat, 70 Spotter, 73 Heavyweight |
| A spell on the actor hit | 46 Meltdown, 52 knockdown chance, 61, 62, 65, 66 unarmed moves |
| Vanilla effect | 20→127, 29→155, 33→109, 35→107 |
| Rebuilt elsewhere | 41 Miss Fortune (`challenges.py`), 48 Jury Rigging and 68 item damage (`condition.py`), 53 Weapon Handling (`requirement_spread.py`), 57 Hand Loader (`ammo_casings.py`), 64 Scribe Counter (`unarmed_moves.cpp`), 11 also `F3NV_SkillBook` |

## Dropped, by how much it shows

Logan's Loophole's Set Value 0 on 10 stays dropped too.

| id | Name | Perks | Where FNV applies it | FO4 match | Mark |
|---|---|---|---|---|---|
| 71 | Item Detection | 1: Rex's Search and Mark | `blk_00920000_od.cpp:6495` | — | ✔ |
| 67 | V.A.T.S. helper | 1: Friendly Help | `vatsmenu.cpp:3647` | — | ✔ |
| 3 | Attack AP outside V.A.T.S. | 1: Ain't Like That Now | costs nothing there in New Vegas | not needed | ✔ |
| 47 | See enemy health | 1: Living Anatomy | `vatsmenu.cpp:1763` | not needed: FO4 always shows it | ✔ |

## Mapped but different

| Map | Difference | Mark |
|---|---|---|
| 37, 38 → actor values | FNV multiplies the speed Agility gives (0x8C17C0 reload, 0x8C1940 draw and holster), FO4's values add, so the perk's share is worked out per point of Agility; 38 is played by F3NV.dll ([Agility](../fork/fo4_combat_feel.md#agility-speeds)) | ✔ |
| 0 → 35 | FNV after DT, FO4's on attack damage ([damage](fallout_damage.md)) | ✔ |
| 58 → 37 | Subtract DT becomes a negative Add on Mod Target Damage Resistance; works only through our DT hook | ✔ design |
| 20 → 127 | Computer Whiz: FNV a retry, FO4 a shorter lockout | ✔ |
| 35 → 107 | Grim Reaper's Sprint: FNV +20 AP, FO4 a chance of all AP | ✔ |
| 8 → 123 | FO4's asks its owner alone: weapon tests are asked of the weapon held, a target's are left out ([owner only](../fork/fo4_perks.md#owner-only)) | ✔ |
| 59 → 103 | FNV's speeds every projectile, FO4's throws alone; the weapon's tests go when they cover at least half of them | ✔ |
| 72 → 100 | FO4's applies once (0xe24b84) and only when the explosion's owner is the player: NPCs' Splash Damage does nothing | ✔ |
| 11 → 5 | FO4 applies entry 5 to the player only, when a book that teaches an actor value is read (0x465930; `lea ecx,[rsi+5]` then the perk call at 0x4659b3); our books are scripted, so it never fires for them | ✔ |

## Summary

Still dropped: Rex's Search and Mark (71), Friendly Help (67) and Logan's
Loophole (10, Set Value).
