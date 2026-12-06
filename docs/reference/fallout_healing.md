# Healing: items, skills, regeneration and sleep in Fallout 3 / New Vegas against Fallout 4

How healing items scale with Medicine and Survival, who regenerates, and
what sleep heals, checked against ours. Chems, addiction and rads are in
[fallout_chems_radiation.md](fallout_chems_radiation.md), our Hardcore build
in [fo4_hardcore.md](../fork/fo4_hardcore.md), sleep and waiting in
[fallout_sleep_wait_travel.md](fallout_sleep_wait_travel.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are written
**plugin value (exe default)**. Fallout3.exe 1.7.0.4 was read only where a row cites it.

## Healing items

`magiccaster.cpp:4607–4626` ✔:

| Item (ALCH ENIT flag) | FNV | Mark |
|---|---|---|
| **Medicine (0x4)** | every effect × fMagicMedicineSkillBase 1 + Medicine ÷ 100 × fMagicMedicineSkillMult **2 (0.5)** (0x649530): **× 3 at Medicine 100**, a 30-point stimpak heals 90; Health effects then perk entry 12 | ✔ code; ◇ the call chain to 0x649530 |
| **Food (0x2)** | every effect but Rads × fMagicSurvivalSkillBase 1 + Survival ÷ 100 × fMagicSurvivalSkillMult **2 (0.5)**, **needs included** (Hardcore food and water up to × 3); Rads by perk entry 44 | ✔ code; ◇ 0x8bec80 = the Survival potency |
| FO3 food | FO3 has no Survival skill and Fallout3.esm sets no fMagicSurvivalSkillMult and its cast code scales only Medicine-flagged items (Fallout3.exe 0x995f06; no food branch, no fMagicSurvivalSkill* strings) ✔ unscaled; FO3 food heals at once (InstaMash 5), FNV's over time (1 a second for 5 s) | ✔ data |
| FO4 | no skill terms; perk entry 6 only | ✔ |

## Regeneration

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Heal rate | from Endurance: 0 below 6; 5 at 6–8 (fAVDHealRateEndurance6/7/8Bonus); **10 (2)** at 9–10 (`aiformulas.cpp:183`) ✔ | HealRate AV 0 by default and on every race that sets it (31) ✔ |
| Health back | (HealRate ÷ 3600 + perk entry 12) × hours elapsed; asleep (fHealingRateSleepingBase 2 + HealRate × fHealingRateSleepingMult 2) ÷ 3600 (0x88b510) ✔: a trickle | **none**: fCombatHealthRegenRateMult **0 (0.75)**; only effects (FortifyHealRate) ✔ |
| When | each hour waited or slept (player), every actor while the player sleeps, fast travel ✔; a per-frame path behind a process flag ◇ | — |
| **Sleep's full heal** | at the end of sleep **outside Hardcore only**: Health, AV 0x16 and every limb (0x8a0960, `playercharacter.cpp:21038`) ✔ code, ◇ that the gate is IsHardcore | **no full heal**: each 900 s sleep or wait step regenerates Health and limbs at their own rates (0xd5d4f0 → 0xcc8990 / 0xcc8a90), and the end of sleep (0xd54d60) restores nothing ✔ ([sleep](fallout_sleep_wait_travel.md)) |

FNV's Hardcore ticks, stages, ammo weight and companion death are in
[fo4_hardcore.md](../fork/fo4_hardcore.md); spot checks against the exe held.

## Ours

| Rule | Ours |
|---|---|
| Effects | `consumable_effects.py`: RestoreHealth → RestoreHealthFood, RestoreHealthStimpak → RestoreHealthGeneric |
| Flags | `consumables.py`: Medicine 0x4 → FO4 0x10000 |
| **Medicine scaling** | **None** (no code reads Medicine against healing) ✔ grep |
| **Survival scaling** | **None**: food health and Hardcore need amounts are FNV's base values |
| **Hardcore sleep** | `F3NV_Hardcore.OnPlayerSleepStop` damages back only the six limbs; **Health stays fully healed**, where FNV Hardcore heals only the hourly trickle ✔ code |
| FO4 Survival difficulty | fDiffMultEffectDuration_SV / _TSV **10 (0.1)** ◇ stretches restore effects if a player picks Survival beside our Hardcore |
| Regeneration | engine's 0 (FNV's trickle lost; negligible) |

## Summary for the run session

1. **Stimpaks don't scale with Medicine**: FNV heals × (1 + 2 × Medicine ÷
   100), × 3 at 100. Lever: a player perk on FO4 entry 6 (Modify Recovered
   Health), multiply by 1 + Medicine × 0.02, as `spike/weapon_skills.py`
   builds entry 35 ◇ whether entry 6 also touches food.
2. **Food and drink don't scale with Survival** (× 3 at 100 in FNV),
   Hardcore needs included: the same pattern, Survival × 0.02, food only.
3. **Hardcore sleep heals full Health in ours**; FNV heals in full only
   outside Hardcore. Lever: cache Health beside the limbs in
   `F3NV_Hardcore.OnPlayerSleepStop` and damage it back.
4. Natural regeneration needs nothing (FNV's is a trickle, FO4's is 0).
5. Changes to `script_convert/static_scripts/` rebuild `--scripts-only`
   for every masterless plugin.
