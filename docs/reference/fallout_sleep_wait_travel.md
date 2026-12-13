# Sleep, wait, fast travel and game time: Fallout 3 / New Vegas against Fallout 4

How fast game time runs, where the player may sleep, wait or fast travel,
what each heals, how long a trip takes, and what else advances while time
skips. Hardcore needs during sleep are in
[fo4_hardcore.md](../fork/fo4_hardcore.md); weapon condition in
[fo4_condition.md](../fork/fo4_condition.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. FO3 shares FNV's
scripts and plugin values here. `Fallout3.exe` 1.7.0.4 was read only where
a row says FO3.

## Time

| | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| TimeScale (GLOB) | **30**: a day in 48 real minutes | **20**: 72 minutes | 20 (`F3NV_NewGame` sets it); FNV's needs are rated per game hour, so they rise 1.5× slower in real time ([drift](../fork/fo4_drift.md)) |

## Sleep and wait

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Sleep refused | owned bed, trespass, combat, hostiles near, radiation, taking Health damage | the same, plus in air, cell flag, alarm, rad damage, warn to leave | ✔ strings / GMSTs |
| **Wait** | **anywhere**, refused in jail, alarm, combat, trespass, under water, hostiles near, in air, cell flag, radiation, Health damage | **only while sitting**: wait opens only from `SitWaitMenu` (0x107bab0) on furniture without `FurnitureCantWait` (0xBA2F6) or a second default keyword; `CanSleepWait` (0xd57aa0) refuses for trespass, warnings, in air, alarm, hostiles near, health or rad damage, cell flag, owned bed | ✔ |
| Each hour slept or waited | Calendar; process lists stepped 3,600 s (schedules); `RestoreHealth`; crime lists (`UpdateCrimeLists`); Hardcore sleep relief (`PlayerCharacter` 0x94df80, `playercharacter.cpp:20991–21038`); FO3 the same without Hardcore (0x8bf8c0) | not traced | ✔ |
| End of sleep | Outside Hardcore: **full Health, Fatigue and every limb** (`RestoreFullHealthAndConditions` 0x8a0960); not after a wait. FO3 the same (0x7f1f10, decompiled: Health, Fatigue and the seven limb conditions; no rads). Per hour the heal is (heal rate + perk entry 12) × seconds, the rate × fHealingRateSleepingMult 2 + Base 2 while sleeping (0x7f2160, 0x601b00) ✔; ◇ which value is the heal rate | **no full heal**: each sleep or wait step (iSecondsToSleepPerUpdate 900 s, 0xd5d4f0) regenerates Health (0xcc8990) and every limb (0xcc8a90) at the actor's own rates; the end of sleep (0xd54d60) clears the sleep state and autosaves, no restore in its body; rads untouched ✔ (◇ its callees unread; whether a night reaches full depends on the regen rate). Survival's script caches and re-damages around sleep | ✔ / ◇ |
| Well Rested | Script: `PlayerBedSCRIPT` on owned beds casts `WellRestedSpell`: `resetHealth` and +10 % XP for 1,440 s; also after a few companion scenes | Script: `PlayerSleepScript.OnPlayerSleepStop` casts `WellRested` (+10 % XP, 1,440 s) on an owned bed or the bed's workshop; Lover's Embrace by dialogue | ✔ |

## Fast travel

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Duration | hours = path distance ÷ player speed ÷ 3600 × TimeScale; each whole hour runs the full hourly update and a heal; no path = 0 (`TravelRef` 0x93cdf0, `playercharacter.cpp:9954`). Both games keep **only the whole hours, the fraction dropped** (`hours = (int)duration`; a trip under an hour advances its fraction). FO3 the same (0x8b7660, decompiled); each travelled hour heals **2 seconds' worth** (0x7f2160(player, 2.0)), against 3,600 ÷ TimeScale seconds per hour of wait | seconds = distance ÷ (fFastTravelSpeedMult 1.0 × speed, at least 1), no path = 0 (0xd58542–0xd5855d); speed is the player's **forward walk** (+0x24 of the speed struct, 0xc82cf0), not run; the seconds advance the calendar by seconds × TimeScale ÷ 3600 (0xc1f3d0). 10,000 units: FO4 walk 92.55 → 0.60 h (power armor 0.49 h) | ✔ |
| Refused | combat, hostiles near, cell flag, script block, overencumbered, taking damage, undiscovered, alarm, in air; perk entry 0x33 (Long Haul) | the same idea plus Survival and the Vertibird; `FastTravelSkipEncumberanceTest_DO` | ✔ strings |
| Followers come along | ◇ | the player's ExtraFollower chain, skipping anyone with WaitingForPlayer ≥ 1, is placed around the destination (0xd79f90 → 0xc6f080, spacing fFollowerSpacingAtDoors 200, fFollowerTeleportOffsetFudge 30) ✔ code; ◇ that fast travel is one of its 6 callers | ◇ / ✔ |
| Encounters on arrival | none from the engine | **none from the engine**: random encounters are trigger volumes whose `RETriggerScript` sends a Story Manager script event (`EncounterType.SendStoryEventAndWait`) on entry or on cell load, gated by DaysUntilReset; a fast-travel arrival starts one only if its cell loads such a trigger ✔ script | ✔ |
| Heal on the way | each travelled hour heals 2 s' worth (above) | the travel seconds regenerate Health and limbs at their rates (0xd58615, 0xd58624) | ✔ |

## What else advances

| | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Cell respawn | iHoursToRespawnCell 72 ✔ (exe; [leveled lists](fallout_leveled_lists.md#respawn)) | **168**, cleared 480 ✔ | the source's 72 (D33) |
| Vendor restock | fixed weekdays ◇ (iMerchantRespawnDay1/2 = Sunday, Wednesday) | every iDaysToRespawnVendor **2** days ✔ | FO4's |

## What we convert

- `PlayerBedSCRIPT` converts to an `OnPlayerSleepStart`/`Stop` latch that
  casts FNV's `WellRestedSpell`; the effect's `resetHealth` becomes
  `RestoreValue(Health, 9999)`, so its limb heal is lost (covered by the
  next point).
- <a id="sleep-heal"></a>**The end of sleep mends in full (fixed in code,
  not built).** `F3NV_NewGame.OnPlayerSleepStop` restores Health and the six
  limb conditions in full after a sleep that was not interrupted
  (`abInterrupted`, as FNV heals only when the hours run out), while FNV's
  Hardcore global is off or absent (Fallout 3). Both games do so
  (FNV 0x8a0960 behind `PlayerCharacter.isHardcore` +0x7BC, xNVSE
  `GameObjects.h`; FO3 0x7f1f10); FO4 only regenerates at the actor's rates.
  In Hardcore `F3NV_Hardcore` damages back what sleep mended. The script
  registers for sleep as the quest starts and on every load, so a save from
  before this change gets it. FNV also restores Fatigue (no FO4 value) and
  Brain Condition (no player brain part).
- <a id="well-rested"></a>**Well Rested comes once, the source game's.**
  Fallout 4's `PlayerSleepQuest` (0x1C53CB, start game enabled) registers
  `PlayerSleepScript` for sleep in its stage 0 fragment
  (`QF_PlayerSleepQuest_001C53CB`); on waking in a bed the player owns, or
  whose workshop is the player's, it casts FO4's `WellRested` (0x5C528).
  Its effect `WellRestedEffect` (0x5C527) applies the perk
  `WellRestedXPBonus` (0x5C526, MGEF DATA perk to apply): entry point 22
  (Mod Experience), Multiply Value 1.1, no conditions ✔ (Fallout4.esm).
  Our `PlayerBedSCRIPT` casts FO3's or FNV's `WellRestedSpell`, whose
  effect script adds `WellRestedPerk`: FO3/FNV entry point 9 (Mod
  Experience) Multiply 1.1, which `spike/perks.py` maps to the same FO4
  entry point 22 ✔. Two Multiply Value entries on one entry point multiply
  in turn, so with both the player got 1.1 × 1.1 = **+21 % XP**, not +10 %
  ◇ (the engine's perk entry sum not read), plus FO4's message and Vault
  Boy beside ours. Both source games give it only through
  `PlayerBedSCRIPT` (checked in both exports), so `F3NV_NewGame` stops
  `PlayerSleepQuest` (property `SleepBonus`) as the source game starts and
  on each load once it is under way; a stopped quest's script drops its
  sleep registration (CK wiki, RegisterForPlayerSleep). Nothing in
  Fallout4.esm is overridden.
- `EnableFastTravel` and `SetCanFastTravelFromWorld` go to
  `F3NV_PlayerControls.FastTravel` (`command_rows_fallout4.py:116–117`);
  Long Haul maps to `FastTravelOverEncumbered` (`spike/perks.py:45`).
- Nothing converts waiting or vendor timing; cell respawn carries the
  source's 72 h (D33).

## Summary for the run session

1. **Waiting needs a chair in FO4**; FNV waits anywhere the rules allow.
   Nothing of ours restores it (◇ a lever: a wait menu hotkey cannot open
   FO4's without furniture; needs a native or a portable seat).
2. **Well Rested came twice on a player-owned bed**: vanilla
   `PlayerSleepQuest`'s `PlayerSleepScript.OnPlayerSleepStop` cast FO4's
   `WellRested` (0x5C528) beside our `PlayerBedSCRIPT`'s `WellRestedSpell`;
   the two XP perks share one entry point, so they stacked to +21 % ◇.
   Fixed in code, not built: `F3NV_NewGame` stops `PlayerSleepQuest`
   ([Well Rested](#well-rested)).
3. **Restock is FO4's**: vendors every 2 days. Cells respawn after the
   source's 72 h ✔ (read; built under D33).
4. **A day lasts 72 real minutes** (FNV 48); already recorded as drift.
5. Fast travel time follows the same shape (distance ÷ speed × TimeScale);
   FO4 divides by the player's walk speed (92.55, read in the exe), and FNV
   also heals each whole hour of travel.
