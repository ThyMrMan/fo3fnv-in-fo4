# Hit reactions, knockback, stagger and paralysis: Fallout 3 / New Vegas against Fallout 4

What a hit does to the victim beyond damage, how knockback and scripted
knockdowns work, and what our weapons and spells do instead. Explosion
knockdown, Fatigue knockout and the get-up are in
[fallout_injury.md#knockdown](fallout_injury.md#knockdown); blocked-hit recoil
and `iStaggerAttackChance` in [fallout_melee_combat.md](fallout_melee_combat.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**; FO3's equal FNV's. `Fallout3.exe`
1.7.0.4 (Ghidra) has the same bark rule (HitMe 0x7dfb70), knockback formula
(0x5bf4a0), PushActorAway (0x79fea0) and settings ✔; it has **no perk entry
52** (nothing passes 0x34 to ApplyPerkModifiers) ✔.

## FNV

| Rule | Source | Mark |
|---|---|---|
| **No hit makes an actor flinch**; the damage share only picks a pain bark: damage ÷ max Health > fCombatSpeakHitThreshold **0.01 (0.1)**, or fCombatSpeakHitChance **0.01 (0.35)**, or no Fatigue (both plugins set 0.01) | `HitMe`, `actor.cpp:129805–129809` | ✔ |
| Knockback force = (fKnockbackAgilBase ◇ 1 + fKnockbackAgilMult −0.008 × AGI × 10) × (fKnockbackDamageBase 50 + fKnockbackDamageMult 10 × n), capped at fKnockbackForceMax 512 **only in HitMe** (its one reader; FO3 0x7e0d6b); AGI 5, n 5 → 60 | `combatformulas.cpp:926`; `actor.cpp:129866–129875` | ✔ |
| Perk entry 52 Knockdown Chance: a success pushes with n 5; script `PushActorAway ref n` uses the same formula, **uncapped** (0x5d6b60 → 0x646580) | `actor.cpp:129597–129611`; `tesscriptfunctions.cpp:22663` | ✔ |
| **Knockdown weapons are script effects**, e.g. `VictoryRifleKnockdownScript` = `PushActorAway myself 5` unless Stonewall; 10 knockdown MGEFs, 3 on weapon enchantments (both Legate swords, Mean Sonofabitch), 7 spells | data | ✔ |
| WEAP has **no stagger field**; Kill Impulse (DNAM +180) nonzero on 65 of 220, up to 45 (anti-materiel rifle); Impulse Dist on 2; where the engine reads them unfound | xEdit; data | ✔ / ◇ use |
| Paralysis: only `PerkParalyzingPalm` (touch, 30 s, fVATSParalyzePalmChance **0.3 (0.1)**); `MissFortuneParalysisSpell` 9 s | data | ✔ |
| No Knockdowns (ACBS bit 26): 7 CREA (tumbleweeds, CRVoid, three turrets), 4 NPC (roulette dealers, FortCaesar); the reader goes through a vtable ◇ | data | ✔ |
| fKnockdownCurrentHealthThreshold **50 (25)**, fGameplayImpulseMultBiped **0.04 (0.2)**, fProjectileKnockMultBiped **0.25 (1.75)** | GMST | ✔ |

## FO4

Weapon stagger in DNAM (+124): Fallout4.esm None 34, Small 149, Medium 61,
Large 6, Extra Large 2 ✔. fKnockbackForceMax **128 (512)**,
fKnockbackDamageMult **5 (10)**, fKnockbackTime **0.3 (1)**,
fGameplayImpulseMultBiped 0.6 ✔; keywords `NoStagger`, `BigStagger`,
`ImmuneParalysis`.

## Ours

| Rule | Ours | Mark |
|---|---|---|
| **Weapon stagger** | every weapon copy writes Stagger None (DNAM +124, `equipment._stats`; fixed in code 2026-12-08, not built). Before: the stand-in's, FNV build 178 Small, 37 Medium, 7 None of 222 copies; FO3 98, 25, 7 of 130. Fallout4.esm has 34 weapons at None | ✔ |
| **Attack stagger** | every converted attack (creature lists, own-rig attacks, the NPCs' paced race copies) writes ATKD Stagger Offset −7, so FO4's clamp(weapon stagger + offset + attacker Size − victim Size, 0, 4) is 0 for any hit by a converted actor ([no stagger](../fork/fo4_combat_feel.md#no-stagger); fixed in code 2026-12-08, not built). The player's attacks are Fallout4.esm's and still stagger on a power attack | ✔ code, ◇ in game |
| Kill Impulse, Impulse Dist | not exported; FO4's WEAP has no such field (xEdit), so nothing to write | ✔ |
| PushActorAway | on the player casts `PerkStagger`; others FO4's PushActorAway with FNV's force for n from the pushed actor's Agility, (1 − 0.08 × AGI) × (50 + 10n), uncapped (`TES4Polyfill.PushForce`; fixed in code 2026-12-08, not built). FO3's exe defaults are the same (fKnockbackAgilBase 1, AgilMult −0.008, DamageBase 50, DamageMult 10; neither plugin overrides them). **FO4 uses the force raw** (native 0x115b960 → 0xd46ab0): a ragdoll impulse of n, no Agility, no fKnockback* settings, no cap; FO4's knockback formula is only in weapon hits (0x6cbf80, Agility fixed at 50, cap fKnockbackForceMax). Before the fix FNV's `PushActorAway ref 5` (force 60 at AGI 5) pushed with 5. That FNV's and FO4's impulse units agree is not measured | ✔ / ◇ units |
| **Weapon enchantments** | the FO3/FNV WEAP export carries EITM; a weapon copy's object effect is its on-hit script's effect, then each effect of FNV's enchantment `AttackSpells` converts on the actor hit, with FNV's conditions (`equipment._hit_effect`; fixed in code 2026-12-08, not built). FNV: 18 of 50 enchanted copies gain effects, 32 carry only FNV's `DummyNV*` description effects and keep the template's EITM; FO3: 17 of 17 | ✔ |
| Ranger Takedown | FO4 `ParalyzeEffect` 2 s (`unarmed_moves.py`) | ✔ |
| Paralyzing Palm | FO4 IronFist05's effect and chance ([perks](../fork/fo4_perks.md)) | ◇ |
| No Knockdowns | dropped (`actor_data.py`); creature copies keep the stand-in's `NoStagger`. FO4 has No Knockdowns only on RACE (DATA flag 0x400000: 9 Fallout4.esm races, TurretBubbleRace among them), no NPC flag or keyword; the nearest per-actor value, `IgnoreExplosionKnockdown`, covers explosions only | ✔ |

## Summary for the run session

1. **Ordinary hits staggered in ours, never in FNV**: fixed in code, every
   weapon copy has Stagger None and every converted attack Stagger Offset
   −7, so no hit by a converted actor staggers, creature bites and race Size
   included. Stagger None on melee weapons and creature attacks was tried for
   D1 and reverted only because it did not change Kendall's fight
   ([opening progression](../fork/fo4_opening_progression_plan.md)); FO3/FNV
   are the source of truth (user, 2026-12-08), so it stays.
2. **Weapon enchantments were never exported**: fixed in code; the Legate's
   two swords and Mean Sonofabitch carry their knockdown again, with every
   other weapon enchantment effect that converts.
3. **Scripted pushes were about 12× weaker**: fixed in code; the polyfill
   computes FNV's force from the pushed actor's Agility, no cap (the 512 cap
   is only on hits).
4. Perk entry 52 Knockdown Chance (Super Slam, FNV only) is not built (D39);
   No Knockdowns (11 actors) and Kill Impulse (65 weapons) have no FO4 field
   to carry them.
