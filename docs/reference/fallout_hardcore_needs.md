# Hardcore needs: Fallout 3 / New Vegas against Fallout 4

FNV's Hardcore thirst, hunger and sleep loss, and the Hardcore rules for
stimpaks, the Doctor's Bag, ammo weight and companions. Then FO4's Survival
(`HC_Manager`) and what we convert. Our design and build notes are in
[fo4_hardcore.md](../fork/fo4_hardcore.md). FO3 has no Hardcore mode.

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`; setting names and
defaults read from the installed exe's data), `Fallout4.exe` 1.11.240
(unpacked). FO4 Papyrus from `references/fo4_scripts/Base/Hardcore`.
Settings are written **plugin value (exe default)**.

## FNV

### The switch

| Rule | Source | Mark |
|---|---|---|
| `IsHardcore` is the int at player +0x7BC == 1 | `FUN_004d1360`, `inventorychanges.cpp:1030`; condition 0x24A at 0x005A5F90 (`tesconditionfunctions.cpp:4591`) | ✔ |
| The need tick runs only while that is 1: from the player update and once per hour waited or slept | `blk_00920000_od.cpp:6503`, `sleepwaitmenu.cpp:509–511` | ✔ |
| `SetHardcore 0` takes all three needs back to 0 (removes their modifiers) | 0x00969E90, `playercharacter.cpp:57246–57254` | ✔ |

### The needs

Three actor values, 0 to 1000: 73 `Dehydration`, 74 `Starvation`, 75
`SleepDeprivation` ✔ (the tick's indexes 0x49–0x4B; ALCH effects name 73
and 74).

**The tick** (`HardcorePlayer` 0x00969C30, `playercharacter.cpp:56421`) ✔:
for each need, interval = rate × TimeScale / 60 in game minutes (the clock
is days × 24 × 60, constant at 0x01012638 = 60.0). Each whole interval passed
adds 1. So the rate is **real seconds per point**, and points per game hour =
3600 / (rate × TimeScale).

| Need | Setting | Value | Per game hour (TimeScale **30**) | 0 to 1000 |
|---|---|---|---|---|
| Thirst | fHCDehydrationRate | **10 (10)**: FalloutNV.esm does not set it | 12 | 83 game h |
| Hunger | fHCStarvationRate | **25 (0.39)** | 4.8 | 208 game h |
| Sleep | fHCSleepDeprivationRate | **50 (0.26)** | 2.4 | 417 game h |

| Rule | Source | Mark |
|---|---|---|
| Sleep Deprivation does not rise while player +0x658 is set (asleep ◇ name); thirst and hunger rise at full rate through sleep | `playercharacter.cpp:56452–56456` | ✔ code, ◇ flag name |
| Each hour slept in Hardcore lowers Sleep Deprivation by fHCSleepRestorationMod **60 (60)**, never below 0 | 0x0094DF80, `playercharacter.cpp:21020–21026` | ✔ |
| The tick skips when a player state flag (0x4 at +0x680) is set | `playercharacter.cpp:56423` | ✔ code, ◇ what the flag is |
| HUD colors: fHCHalfAlphaTextThreshold **200**, fHCFullAlphaTextThreshold **400**, fHCRedTextThreshold **600**, fHCFlashTextThreshold **800**, exe only | exe settings 808–811 | ✔ values, ◇ use |

### Stages

Three record types, each DATA = threshold (uint32) + spell ✔ (parsed from
FalloutNV.esm; our export writes them as `# Unknown record type`). They are
stored 1000 first. `FindStage` returns the first stage whose threshold ≤
the value (`bgsdehydration.cpp:175`), so the highest reached wins ✔. On a
change, the old stage's spell is dispelled, the new one cast, and the player
sees the raised or lowered message (0x008C5610,
`actor_magic.cpp:5336–5373`) ✔ for thirst, ◇ that hunger and sleep use
sibling copies.

| Need (records) | 200 | 400 | 600 | 800 | 1000 |
|---|---|---|---|---|---|
| Thirst (DEHY `Water1`–`5` → `Dehydration200`…) | END −1 | END −2, PER −1 | END −3, PER −2, INT −1 | END −3, AGL −2, PER −2 | DamageHealth 10000 |
| Hunger (HUNG `hunger1`–`5` → `Starvation200`…) | STR −1 | STR −2, CHR −1 | STR −3, CHR −2, PER −1 | STR −3, CHR −2, PER −2 | DamageHealth 10000 |
| Sleep (SLPD `sleep1`–`5` → `SleepDeprivation200`…) | AGL −1 | AGL −2, INT −1 | AGL −3, INT −2, END −1 | AGL −3, END −2, INT −2 | DamageHealth 10000 |

All ✔ (SPEL export, FormIDs 0x15FA1C–0x15FA2A). `Dehydration1000` is SPIT
type 4, `Dehydration200`–`800` type 1 ✔; the other needs' types ◇.

### What lowers or raises a need

Effects `Restore<Need>Level` / `Damage<Need>Level` on ALCH and SPEL ✔. For
example `WaterPurified` thirst −50, and −7 more on a second effect;
`InstaMash` hunger −25; `BlamcoMacandCheese` hunger −20 ✔. Whether these
change the value outside Hardcore ◇.

### Other Hardcore rules

| Rule | FNV | Mark |
|---|---|---|
| **Stimpak** | in Hardcore `RestoreHealth` **5 a second for 6 s** (6 with perk 0x94EBF); otherwise `RestoreHealthStimpak` **30 at once** (36). Effects 0–3 each test 0x24A IsHardcore and HasPerk | ✔ ALCH |
| **RadAway** | Hardcore: 5 rads a second for 10 s; otherwise 50 at once | ✔ ALCH |
| **Doctor's Bag** | `NVDoctorBag`: Hardcore `NVRestoreLimbs` **36** (45 with the perk); otherwise `RestoreAllLimbs` | ✔ ALCH |
| **Sleep mends limbs** | 0x008A0960 heals health and limb values 0x19–0x1F (`actor.cpp:120106–120126`) | ✔ code, ◇ that the caller skips it in Hardcore |
| **Ammo weight** | `GetWeightForForm` (0x0048EBC0) returns AMMO (type 0x29) weight only when its bool argument is true (`tesweightform.cpp:63–67`) | ✔ code, ◇ that callers pass IsHardcore |
| **Companions** | a player teammate is essential while IsHardcore is 0; in Hardcore only its record's flag counts (0x0087F3D0, `actor.cpp:536`) | ✔ |

## FO4 Survival

Survival is the quest `HC_Manager` running `Hardcore:HC_ManagerScript`. It
starts on difficulty 6 and shuts down when the difficulty leaves 6
(`HC_ManagerScript.psc:15`, `164–173`) ✔.

### Needs as pools

| Rule | Source | Mark |
|---|---|---|
| Eating adds the item's **gold value** to the food pool (`ObjectTypeFood`); drinking likewise to the drink pool by keyword | `HC_ManagerScript.psc:1207`, `1260–1280` | ✔ |
| Hunger-raising items take 0.65 × value, thirst-raising 0.5 ×; Nuka: thirst +0.4 ×, hunger −0.2 × | `:947`, `:961`, `:970`, `:973`, `:1268–1286` | ✔ |
| One tick a game hour (`GamesHoursPerTick` 1), polled every 0.1 game hours; each tick costs 4 food, 4 drink | `:299`, `:1020`, `:1030`, `:1046`, `:1393–1418` | ✔ |
| **While sleeping, ticks come 4 times slower** (SustenanceTickWhileSleepingMult 0.25) | `:1024`, `:1365` | ✔ |
| A combat shortens the next tick by 0.25 h | `:1026`, `:1159` | ✔ |
| Sleep worsens one tier every **14 game hours** | `GameTimerInterval_SleepDeprivation`, `:295` | ✔ |

| Pool | Stage tiers (pool ≤) |
|---|---|
| Food | Peckish −24, Hungry −48, Famished −96, Ravenous −144, Starving −256 (`:1032–1036`) ✔ |
| Drink | Parched −16, Thirsty −36, Mildly Dehydrated −72, Dehydrated −120, Severely Dehydrated −180 (`:1048–1052`) ✔ |
| Sleep | `HC_SE_*` globals: Well Rested 0, Rested 1, Tired 2, Overtired 3, Weary 4, Exhausted 5, Incapacitated 6 ✔ GLOB |

At 4 a game hour, Starving is reached after 64 game hours of no food and
Severely Dehydrated after 45 ◇ arithmetic.

### Stage effects

The stage number lives in actor values `HC_HungerEffect`, `HC_ThirstEffect`,
`HC_SleepEffect`. Each stage is a potion whose effects test `GetValue(AV) ==
<stage global>` ✔ (Fallout4.esm ALCH, decoded this session).

| Stage | Effects |
|---|---|
| Hunger 1–5 | END −1 … END −10, CHR −5, LCK −3; Starving adds `HC_StarvingEffect_DamagePlayerEffect` |
| Thirst 1–5 | INT −1 … INT −10, PER −7, LCK −3; Severely Dehydrated adds `HC_SeverlyDehydratedEffect_DamagePlayerEffect` |
| Sleep 2–6 | AP regen −5, −15, −30, −50, −75 (percent ◇); STR up to −6, AGL −4, LCK −3; Exhausted no sprint, Incapacitated no run |

Only the sleep stages cut action point regeneration ✔. The two damage
effects run `HC_EncumbranceEffect_CastScript` with its default
CastTimerInterval **45 s**, casting SPEL 0x867 `HC_StarvingEffect_DamagePlayer`
(DamageHealth **10**) ✔: 10 damage every 45 s while Starving or Severely
Dehydrated. Whether that can take the player to 0 ◇ (engine not checked).

### Other Survival rules

| Rule | Source | Mark |
|---|---|---|
| **Ammo weight**: form weight 0x321FD0, AMMO case calls the difficulty getter 0xD6D600 at 0x3220E0, `cmp eax, 6`, and only then reads the weight at +0x150 | disassembly | ✔ |
| **Stimpak** is the same in every mode: `RestoreHealthStimpak` 6 a second for 5 s; its six limb restores test `HC_Rule_NoLimbConditionHeal` == 1 | ALCH | ✔ |
| **Healing stretched, total kept**: 0x6ceed0 picks fDiffMultEffectDuration_* and fDiffMultEffectMagnitude_* by difficulty (0xd6d600: 5 = SV, 6 = TSV) from pointer tables 0x2f1f8f0 / 0x2f1f810, read image-base-relative (the xref tool sees no reader). Duration SV/TSV **10 (0.1)**, magnitude SV/TSV 0.1; every other difficulty 1. Applied in effect setup 0xb73df0 when the target is the player ◇ (global 0x31ede50), and 0xb09350 for the player as caster (perk entries 0x1D, 0x1E); inverted for a Hostile MGEF. **Only MGEFs with DATA flag bit 20 (0x100000)** get the duration and bit 19 (0x80000) the magnitude (xEdit: Unknown 19/20): of 638 Fallout4.esm MGEFs, bit 20 on `RestoreHealthStimpak`, `RestoreHealthFood`, `RestoreHealthChem`, `RestoreRadsFood`, `RestoreRadsChem`; bit 19 also on the 11 `RestoreAddiction*`. A stimpak on Survival: 0.6 a second for 50 s, still 30. | 0x6ceed0; MGEF census | ✔ |
| **Companions** get `CompanionSetNoBleedoutRecovery(true)` (only with `HC_Rule_CompanionNoHeal` on and the `playerCanStimpak` keyword). The native (thunk 0x1107cc0 → 0xccd840) sets Actor +0x43c bit 0x20 (CommonLibF4 kNoBleedoutRecovery); the regen and get-up paths (0xcd9800, 0xcc8990, 0xcc8e40, 0xccc1a0, 0xc63bc0, 0xcd04e0) skip while it is set. Only a **Stimpak-archetype** effect (StimpakEffect 0xb9b040: `RestoreHealthStimpak`, `RestoreHealthChem`; not food) stands a downed actor with the flag up (0xc63870 → 0xc83f80), when +0x2d0 bit 26 is set ◇ (teammate). The script clears it when the companion leaves or Survival shuts down. | `HC_ManagerScript.psc:87–88`; 0xccd840 | ✔ |
| Respawn: `HC_HoursToRespawnCellMult` / `ClearedMult` are **1** in the ESM; the script sets 5 and 4 on start, 1 on shutdown | GLOB; `:39–40`, `:100–101`, `:212–213` | ✔ |
| Rule globals `HC_Rule_*` (9) are all 0 in the ESM | GLOB | ✔ |

## Ours

| Rule | Ours | Mark |
|---|---|---|
| Needs | helper actor values `Dehydration`, `Hunger`, `SleepDeprivation` (`fo4_import/spike/hardcore.py:42`) | ✔ |
| Switch | global `F3NV_Hardcore`; FNV `IsHardcore` conditions become `GetGlobalValue` on it (`hardcore.py:119–121`), so both stimpak, RadAway and Doctor's Bag variants are kept | ✔ |
| Rates | `per_hour` = 3600 / FNV TimeScale (30, from the export) / rate (`hardcore.py:68–71`): **12, 4.8, 2.4 per game hour**, the GMSTs with FalloutNV.exe's defaults (`:43`) | ✔ |
| Tick | quest `FNV_Hardcore`, script `F3NV_Hardcore`: every 0.1 game hours adds PerHour × hours since the last tick, fractional (`F3NV_Hardcore.psc:216–238`) | ✔ |
| Sleep | Sleep Deprivation holds while asleep; on waking −60 × hours slept (`:281–303`) | ✔ |
| Stages | 12 potions (200–800), each effect tested `GetValue need >= low AND < next` (`hardcore.py:88–90`, `166–180`); equipped silently on a stage change (`F3NV_Hardcore.psc:271–278`) | ✔ |
| 1000 | `Game.GetPlayer().Kill()` (`F3NV_Hardcore.psc:275`), not FNV's DamageHealth spell | ✔ |
| Clamp | needs held from 0 to the last threshold (`:244–249`); FNV has no cap ◇ | ✔ |
| Need effects | `F3NV_HardcoreNeed` script effects of FNV's amount; ignored while off (`:172–177`) | ✔ |
| Limbs on sleep | cached at sleep start, damaged back on waking (`:289–312`) | ✔ |
| Ammo | F3NV.dll redirects the call at 0x3220E0 to answer 6 while `F3NV_Hardcore` is on (`tes_runtime/fo4_condition/hardcore.cpp:4–8`, `57–60`) | ✔ code, ◇ in game |
| Companions | every 3 s, teammates are made essential while Hardcore is off and given back when it turns on (`F3NV_Hardcore.psc:89–116`) | ✔ |
| Survival on top | on difficulty 6 after FNV's choice: `HC_Manager.ShutdownHardcore()`, four `HC_Rule_*` set to 0, Hardcore on (`:125–131`, `315–323`) | ✔ |
| TimeScale | `F3NV_NewGame` sets **20** (`F3NV_NewGame.psc:163`); FO4's own is 20 too | ✔ |

**Where [fo4_hardcore.md](../fork/fo4_hardcore.md) disagrees with code or data:**
- §9 says f3nv-0.13 "restored the 1000 stages' `DamageHealth`"; the code
  builds no 1000 potion and calls `Kill()` instead.
- §2 lists "a lower action point regeneration rate" among all stage
  effects; only Survival's sleep stages carry it.
- §2 gives the respawn globals as 5 and 4; they are 1 in Fallout4.esm and
  the script sets 5 and 4.

## Summary for the run session

1. **Needs rise 1.5× slower in real time than FNV.** Same points per game
   hour (12 / 4.8 / 2.4), but TimeScale is 20, not 30. Lever: `PerHour`
   (`hardcore.py:159`, `per_hour`), or TimeScale in `F3NV_NewGame.psc:163`.
2. **Ours kills at 1000, as FNV; FO4 Survival only damages** (10 Health
   every 45 s while Starving or Severely Dehydrated, read in the psc and
   records; whether that kills ◇).
   Death comes after 83 / 208 / 417 game hours from 0 (FNV pace). Lever:
   `ApplyStage` (`F3NV_Hardcore.psc:271`).
3. **Hunger and thirst keep full pace in sleep (FNV and ours); FO4 slows
   them to a quarter.** No lever needed; it matches FNV.
4. **Stage penalties are FNV's (−1 to −3 SPECIAL), far milder than
   Survival's (up to −10 and −75 % AP regen).** Lever: the stage spells,
   read from DEHY/HUNG/SLPD.
5. **Stimpaks in Hardcore heal 5 a second for 6 s (30 total), FNV's
   rule.** FO4's stimpak is 6 a second for 5 s in every mode. On difficulty
   6 the engine stretches only effects whose MGEF has flag bit 20 (read in
   the exe): ours maps FNV `RestoreHealth` to `RestoreHealthFood` and
   `RestoreRadiationLevel` to `RestoreRadsChem` (both stretched ×10, total
   kept), and FNV `RestoreHealthStimpak` to `RestoreHealthGeneric` (not
   stretched). `copy()` keeps the template's flags, so `NVRestoreLimbs` and
   the `VALUE_TEMPLATES` copies of `RestoreHealthFood` are stretched too, on
   any actor value (`consumable_effects.py:36–37, 60, 266`). Lever: the
   `IsHardcore` → `F3NV_Hardcore` condition (`hardcore.py:119`), and bit 20
   on our effect copies.
6. **Ammo weighs only through F3NV.dll** (the 0x3220E0 difficulty test).
   Without the DLL, ammo is weightless in Hardcore off Survival.
7. **Companions:** FNV makes them mortal in Hardcore; FO4 Survival only
   stops bleedout recovery. Ours polls every 3 s and toggles
   `SetEssential`; a companion essential by record is never touched.
8. **Survival picked by an FNV Hardcore character** keeps Survival's engine
   rules (bed saves ◇, ×2 damage taken, ammo weight). `ShutdownHardcore`
   also puts respawn back to ×1 and companion bleedout recovery back on
   (`HC_ManagerScript.psc:100–101`, `156–157`), so those Survival rules go
   too. Lever: `TurnSurvivalOff` and `SURVIVAL_RULES` (`hardcore.py:54`).
