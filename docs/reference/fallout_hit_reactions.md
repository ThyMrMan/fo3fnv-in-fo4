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
| **Weapon stagger** | the FO4 stand-in's DNAM is copied, only weight, value, damage, reach and AP overwritten (`equipment.py:452–459`): of 210 table stand-ins 174 Small, 29 Medium, 7 None | ✔ |
| Kill Impulse, Impulse Dist | not exported | ✔ |
| PushActorAway | on the player casts `PerkStagger`; others FO4's PushActorAway with FNV's n (`TES4Polyfill.psc:129–143`). **FO4 uses the force raw** (native 0x115b960 → 0xd46ab0): a ragdoll impulse of n, no Agility, no fKnockback* settings, no cap; FO4's knockback formula is only in weapon hits (0x6cbf80, Agility fixed at 50, cap fKnockbackForceMax). So FNV's `PushActorAway ref 5` (force 60 at AGI 5) pushes with 5 | ✔ |
| **Weapon enchantments** | **the FNV WEAP export has no enchantment field**; weapons get an EITM only from an on-hit script (`equipment._on_hit`) | ✔ |
| Ranger Takedown | FO4 `ParalyzeEffect` 2 s (`unarmed_moves.py`) | ✔ |
| Paralyzing Palm | FO4 IronFist05's effect and chance ([perks](../fork/fo4_perks.md)) | ◇ |
| No Knockdowns | dropped (`actor_data.py`); creature copies keep the stand-in's `NoStagger` | ✔ |

## Summary for the run session

1. **Ordinary hits stagger in ours, never in FNV**: 203 of 210 stand-ins
   stagger Small or Medium. Stagger None on melee and creature attacks was
   tried and reverted ([opening progression](../fork/fo4_opening_progression_plan.md)).
2. **Weapon enchantments are never exported**: the Legate's two swords and
   Mean Sonofabitch lose their knockdown (and any other weapon ENCH). Lever:
   export WEAP EITM in `tes4_export`.
3. **Scripted pushes are about 12× weaker**: FO4's PushActorAway takes the
   force as given, while FNV and FO3 turn n into (1 − 0.08 × AGI) × (50 +
   10n), with no cap (the 512 cap is only on hits). Lever: compute that force in
   `TES4Polyfill.PushActorAway` from the target's Agility before calling
   the native.
4. Perk entry 52 Knockdown Chance (Super Slam, FNV only) is not built; No Knockdowns
   (11 actors) is dropped; Kill Impulse (65 weapons) is lost.
