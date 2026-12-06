# Ammo effects, ammo use and weapon mods: New Vegas against ours

How FNV's ammo effects and weapon mod slots act in the engine, how many the
plugins use, and what our build carries. The damage order is in
[fallout_damage.md](fallout_damage.md), wear in
[fo4_condition.md](../fork/fo4_condition.md); FO3 has neither ammo effects
nor weapon mods.

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`).

## Ammo effects (AMEF)

`ComputeAmmoEffectValue` (`tesammoeffect.cpp:350–388`): add (0), multiply
(1), subtract (2); **multiplies first** ✔.

| Type | Where | Uses (FalloutNV.esm records / rounds) | Ours (`spike/ammo_mods.py`) |
|---|---|---|---|
| 0 damage | after DT (`blk_009a0000_od.cpp:8838`) ✔ | × 19 / 45 | AttackDamage MUL + ADD: **before DT** |
| 1 DR | target DR before the cap (:8764) ✔ | **0** | none (nothing to carry) |
| 2 DT | target DT before blocking (:8780) ✔ | − 15 / 29, × 3 / 11 | armor-penetration AV, perk, enchantment ✔ |
| 3 spread | fire spread (`tesobjectweap.cpp:3853`) ✔ | × 5 / 5 | both aim cones ✔ |
| 4 condition | per-shot wear (`combatformulas.cpp:1045`) ✔ | × 11 / 20 | `condition._ammo_wear` ✔ (still counted "left out" at `ammo_mods.py:216`) |
| 5 fatigue ◇ | :8754 | + 1 (bean bag, 250) | none |

Gun Runners' Arsenal adds 19 AMEF, Dead Money 3 (junk rounds × 0.75 damage,
× 1.5 wear), Honest Hearts 3, Lonesome Road 1 ✔. Projectiles per round
(coin shot 8, buckshot 4, Dragon's Breath 7, flechette 5, Tiny Tots 9) →
`NumProjectiles` ✔.

**Ammo switching**: FNV takes any round in the gun's list; NPCs pick their
best carried round (`FindBestAmmoChange`, `inventorychanges.cpp:8162`) ◇
score. Ours: one OMOD per round at `FNV_ap_Ammo`, switched at a bench, by
the Ammo Type hotkey (`F3NV_AmmoSwitch`) or the Pip-Boy list ✔; **NPCs fire
the default round** (no NPCAmmoList) ◇.

**Ammo use per shot**: WEAP `DNAM.AmmoUse` > 1 on 17 FalloutNV.esm guns
(Gauss, Tesla, pulse gun 5; plasma 2 …), 41 across FNV and its DLCs ✔;
**nothing in `fo4_import` reads it** ✔.

## Weapon mods (WEAP mod slots)

Enum `combatformulas_weapon.h:89–105` ✔. FalloutNV.esm: 35 guns, 50 IMODs;
Gun Runners' Arsenal 17 / 41 (mostly melee max condition).

| Effect | FalloutNV.esm slots | Ours (`weapon_mods.py:343–363`) |
|---|---|---|
| Capacity, damage, weight | 15, 3, 4 | ADD ✔ |
| Spread | 6 | the three cones ✔ |
| Rate | 7 | Speed (automatic) or AttackDelaySec ✔ |
| Zoom, silence / suppressor | 8, 6 | zoom data, FOV, scope keywords; Silent + keywords ✔ |
| Split beam | 1 (+3 OWB) | NumProjectiles + damage ÷ (1 + A) ✔; **FNV also divides the target's DT by the count** (`:8826`) — not carried |
| **Max condition** | 5 (+7 GRA, 1 each DM, HH, LR) | **none**: `condition.py` never reads weapon mods |
| Regen, projectile speed | 2 (+2 OWB, 2 GRA), 2 | none |
| Equip time, V.A.T.S. | 0 | — |

Melee mods (GRA, HH) may find no attach point ◇ (`weapon mod skipped`).

## Summary for the run session

1. **Ammo use per shot is dropped**: Gauss, Tesla, pulse guns (5 a shot) and
   plasma (2) use one round in ours (17 FNV guns, 41 with DLC).
2. **Ammo damage comes before DT** (known; hollow points gain most).
3. **Weapon mod max condition is ignored** (15 slots across FNV and DLC),
   though the condition system exists.
4. NPCs never pick a round; split beam's DT division, regen and
   projectile-speed mods, and the bean bag's fatigue are not built.
5. Doc and counter fixes: `fo4_pipeline.md` still says condition effects
   are left out; `ammo_mods.py:216` still counts them as left out.
