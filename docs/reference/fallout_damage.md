# Hit damage and armor: Fallout 3 / New Vegas against Fallout 4

How a hit's damage is built from the weapon, skill and Strength, and how
DT, DR and perks reduce it, in order. Criticals and limb damage are in
[fallout_injury.md](fallout_injury.md), condition in
[fo4_condition.md](../fork/fo4_condition.md), explosions in
[fallout_explosives.md](fallout_explosives.md), V.A.T.S. damage in
[fallout_vats.md](fallout_vats.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`; the installed exe is encrypted, so FNV rests
on the decomp alone), `Fallout4.exe` 1.11.240. Settings are written **plugin
value (exe default)**. `Fallout3.exe` 1.7.0.4 was read (disassembly and
Ghidra) only where a row says FO3; FO3 plugin values are Fallout3.esm's.

## Fallout 3 and New Vegas

### Before armor

Per hit (0x644ce0, `combatformulas.cpp:2208`; `CalculateWeaponDamage`
0x645380 is only the DPS figure for AI and the Pip-Boy) ✔:

((fDamageWeaponMult 1 × base + mods) × **skill term** + **flat bonus**) ×
condition × companion bonus (1 + 0.05 × the player's Charisma).

| Term | Rule | Mark |
|---|---|---|
| Skill | fDamageSkillBase **0.5 (0.2)** + Mult **0.5 (1.8)** × skill ÷ 100 × arm factor (0.2 + 0.8 × arm health): **50 % at skill 0, 100 % at 100**; the attacker's own skill, NPCs too (creatures by Combat skill). Hand-to-hand weapons get only the arm factor. | ✔ |
| Flat bonus | Melee and thrown: MeleeDamage = STR × 0.5. Fists and hand-to-hand: UnarmedDamage = 0.5 + 0.05 × Unarmed. | ✔ |
| Strength requirement | No damage penalty (only gun spread). | ✔ |
| Sneak | melee × fCombatDamageBonusMeleeSneakingMult 5; others × fCombatDamageBonusSneakingMult **2 (1)** (0x9b73d0) | ✔ |
| Difficulty | dealt by the player 2 / 1.5 / 1 / 0.75 / 0.5, taken 0.5 / 0.75 / 1 / 1.5 / 2 (very easy … very hard; exe, no plugin override) | ✔ values; ◇ where applied |

### Armor, in order

`HitDamage` 0x9b5a30 (`blk_009a0000_od.cpp:8740–8850`) ✔:

1. **DR**: damage × (1 − DR), DR capped at fMaxArmorRating **85 (90)**,
   raised for teammates by Charisma, changed by the ammo's DR effect.
2. **DT**: the target's, raised for teammates, changed by the ammo's DT
   effect; **+ blocking** fBlockSkillBase 5 + 0.3 × the blocker's base
   Melee Weapons or Unarmed when the hit comes within its block cone;
   − the attacker's perk entry 58, + the target's entry 56; at least 0.
3. **Damage − DT** (a branch for some multi-round weapons uses × (1 − DT ÷
   rounds) ◇ which weapons).
4. **Then the ammo damage multiplier (effect 0), then the attacker's
   Calculate Weapon Damage perks (entry 0)** (lines 8838–8841).
5. At least fMinDamMultiplier **0.2** × the hit (FNV; FO3 has no such
   setting ◇ no floor); then the weapon's resistance type; in V.A.T.S. the
   player × fVATSPlayerDamageMult.

### Fallout 3

The hit paths (melee 0x845e70, projectile 0x846150, explosion 0x845bf0) set
the damage, then run the attacker's **Calculate Weapon Damage perks (entry
0) first**, then the critical (0x845580), then armor (0x846460), then the
sneak multiplier (0x845930) ✔. Base damage is 0x5bdff0 ✔:

| Term | FO3 rule | Mark |
|---|---|---|
| Skill | Same settings and values as FNV; the arm factor counts only for melee types 0–2, guns get 1; hand-to-hand and fists get the arm factor without the skill term | ✔ |
| Condition | Linear: guns fDamageGunWeapCondBase **0.66 (0)** + Mult **0.34 (1)** × health fraction, melee **0.5 + 0.5** ×; grenades and mines 1 | ✔ |
| Flat bonus | Same as FNV (MeleeDamage, UnarmedDamage), added after the skill factor | ✔ |
| Companion bonus | **None** | ✔ |
| Ammo | **No ammo effects** in FO3 | ✔ |
| Automatic melee | × the time multiplier outside V.A.T.S., × fVATSAutomaticMeleeDamageMult **(2)** in it | ✔ code; ◇ the global is the time mult |
| Power attack | Melee × fDamagePowerAttackBonus **2 (3)** | ✔ |
| Sneak | Same values (5 melee, 2 others), applied **after armor**; flag set in the critical when the sneaking player is undetected | ✔ |

Armor (0x846460) ✔, decompiled:

1. **DR only. FO3 has no DT**: no DT setting, field or string in the exe.
   DR = min(DamageResistance, 100) ÷ 100, capped at fMaxArmorRating **85
   (90)**. No teammate or ammo change.
2. **No floor**: no fMinDamMultiplier.
3. The weapon's resistance actor value (WEAP +0x16c), right after DR.
4. **Blocking cuts a share**, not DT (0x5bdb10): min((fBlockSkillBase 0 +
   fBlockSkillMult **2 (1)** × 50 ÷ 100) × fBlockAmountWeaponMult **1
   (0.5)**, fBlockMax **0.7 (0.75)**). The skill is the constant 50 (`push
   0x32`), so a weapon block takes **70 %** off, an unarmed block
   fBlockAmountHandToHandMult **(0.25)**. Guns and explosions cannot be
   blocked; unarmed blockers block only melee.
5. The player as target in V.A.T.S. × fVATSPlayerDamageMult **0.1 (1)**.

## Fallout 4

Each damage type is resisted on its own (0x6cb2e0) ✔: the share let through
= clamp(((0.15 × damage) ÷ resistance)^0.365, 0.05, 0.99), so at most 95 %
stopped and always at least 1 %; resistance 0 lets all through. No DT.
MeleeDamage = STR × fAVDMeleeDamageMult **0.1 (0.01)** (0x6c9a00) ✔, a
+10 % per point multiplier ◇. No skills.

## What we convert

| Rule | Ours |
|---|---|
| Skill scaling | `spike/weapon_skills.py`: entry 35 Mod Weapon Attack Damage on `FNV_CombatRules`, NPCs and the player; creatures by Combat skill |
| DT then DR, floor, cap | `fo4_runtime/fo4_condition/damage.cpp` `FalloutDamage` replaces both calls to 0x6cb2e0; DT once per pellet (not played) |
| Ammo DT | `spike/ammo_mods.py`: Mod Target Damage Resistance |
| Ammo damage, damage perks | On attack damage, before DT (FNV entry 0 → FO4 35, `perks.ENTRY_POINTS`); for FNV, `FalloutDamage` multiplies physical DT by the same factor (read from copies on Mod Ricochet Damage, 45) and divides the floor by it, which is FNV's order ([after-threshold](../fork/fo4_pipeline.md#after-threshold)) |
| Ammo DR | Not built; no FO3 or FNV ammo has a DR effect ([ammo](fallout_ammo_and_mods.md)) |
| Sneak | `spike/sneak_attacks.py`: 5 and the plugin's 2 (its docstring says 1) |
| Difficulty | Nothing written: FO4's exe defaults equal FNV's (taken 0.5–2, dealt 2–0.5; the plugin sets only Survival, 2 / 0.5) and apply only when the player is the victim or attacker (0x6cede0, 0xc63475–0xc634bb), so followers get none ✔ |
| Blocking DT | FNV: `FalloutDamage` adds fBlockSkillBase + fBlockSkillMult × Melee Weapons or Unarmed when FO4's own block test passes; FO4's blocked share set to 0 (Mod Percent Blocked). FO3: FO4's blocked share, not FO3's 70 % / 25 % |
| Strength melee bonus | FO4's multiplier (inbox D28) |
| Companion bonus | New Vegas companions' damage, DR and DT: `FalloutDamage` ([companion rules](fallout_followers.md#companion-rules)); FO3 has none |

## Summary for the run session

1. **Ammo damage and damage perks come before DT in ours, after it in
   FNV.** DT is taken off boosted damage, so hollow points and +damage
   perks gain against armor. Example: 20 damage, ×1.5, DT 15: FNV 20 − 15 =
   5 × 1.5 = 7.5 (above the 4 floor); ours 30 − 15 = 15. Built (not played):
   `FalloutDamage` scales DT by the factor
   ([after-threshold](../fork/fo4_pipeline.md#after-threshold)).
2. **Blocking adds no DT**; FNV adds 5 + 0.3 × Melee or Unarmed skill to a
   blocker's DT. Built (not played), same section.
3. FNV's weapon resistance-type step after the floor is not modelled.
4. **Fallout 3 differs:** no DT and no floor (DR only, cap 85), damage perks
   before armor (so ours already matches FO3's order), and a block takes a
   flat 70 % off a melee hit (25 % unarmed); ours blocks nothing extra.
5. Docs to correct: `fo4_pipeline.md#weapon-skills` says 0x644ce0 applies
   the Calculate Weapon Damage perks (0x9b5a30 does, after DT);
   `sneak_attacks.py` and `#sneak-attacks` say the non-melee sneak mult is
   1 (FalloutNV.esm sets 2; the code already reads 2).
