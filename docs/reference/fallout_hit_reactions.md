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
| **An unblocked hit pushes whoever takes it back** by that force, with n the hit's total damage ([hit push](#hit-push)) | `HitMe`, `actor.cpp:129863–129875`; FO3 0x7e0d6b | ✔ |
| Perk entry 52 Knockdown Chance: a success pushes with n 5; script `PushActorAway ref n` uses the same formula, **uncapped** (0x5d6b60 → 0x646580) | `actor.cpp:129597–129611`; `tesscriptfunctions.cpp:22663` | ✔ |
| **Knockdown weapons are script effects**, e.g. `VictoryRifleKnockdownScript` = `PushActorAway myself 5` unless Stonewall; 10 knockdown MGEFs, 3 on weapon enchantments (both Legate swords, Mean Sonofabitch), 7 spells | data | ✔ |
| WEAP has **no stagger field**; Kill Impulse (DNAM +180) is the push of a killing hit ([kill push](#kill-push)) | xEdit; `actor_o2_variant` 0x8ae000 | ✔ |
| Paralysis: only `PerkParalyzingPalm` (touch, 30 s, fVATSParalyzePalmChance **0.3 (0.1)**); `MissFortuneParalysisSpell` 9 s | data | ✔ |
| No Knockdowns (ACBS bit 26): 7 CREA (tumbleweeds, CRVoid, three turrets), 4 NPC (roulette dealers, FortCaesar); the reader goes through a vtable ◇ | data | ✔ |
| Not Pushable (ACBS bit 27): 25 CREA (turrets, Mr. House's and Yes Man's screens, CRVoid, Gojira), in Old World Blues 20 more (spore plants, giant roboscorpions, turrets, the brain tank), in FO3 three robots and two people. Its one reader is the push of a hit | data; `actor.cpp:129863` | ✔ |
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
| Kill Impulse, the push of a kill | a keyword on each New Vegas weapon, read by `F3NV.dll` ([kill push](#kill-push)) | ✔ / ◇ in game |
| PushActorAway | on the player casts `PerkStagger`; others FO4's PushActorAway with a tenth of FNV's force for n from the pushed actor's Agility, (1 − 0.08 × AGI) × (50 + 10n), uncapped (`TES4Polyfill.PushForce`; [units](#push-units)). FO3's exe defaults are the same (fKnockbackAgilBase 1, AgilMult −0.008, DamageBase 50, DamageMult 10; neither plugin overrides them). **FO4 uses the force raw** (native 0x115b960 → 0xd46ab0): no Agility, no fKnockback* settings, no cap. An actor it cannot knock down is staggered instead | ✔ / ◇ in game |
| **Weapon enchantments** | the FO3/FNV WEAP export carries EITM; a weapon copy's object effect is its on-hit script's effect, then each effect of FNV's enchantment `AttackSpells` converts on the actor hit, with FNV's conditions (`equipment._hit_effect`; fixed in code 2026-12-08, not built). FNV: 18 of 50 enchanted copies gain effects, 32 carry only FNV's `DummyNV*` description effects and keep the template's EITM; FO3: 17 of 17 | ✔ |
| Ranger Takedown | FO4 `ParalyzeEffect` 2 s (`unarmed_moves.py`) | ✔ |
| Paralyzing Palm | FO4 IronFist05's effect and chance ([perks](../fork/fo4_perks.md)) | ◇ |
| No Knockdowns, Not Pushable | FO4 has both only on RACE (flags 0x400000 and 0x400), so each is a keyword on the actor (`actor_data.PUSH_KEYWORDS`) that `F3NV.dll` reads (`knockdown.cpp`): `FNV_NoKnockdowns` at the five callers of CanBeKnockedDown, `FNV_NotPushable` at the push of a hit | ✔ / ◇ in game |

## <a id="kill-push"></a>How hard a killing hit throws the body

Read in the three programs (#502). A killing hit gives every bone of the body
a speed: a push × the body part's own factor (the same tables in all three
games).

| Game | The push of a killing hit |
|---|---|
| FO3 (0x7d7370) | By the damage only (0x5bf170): a shot by `fDeathForceRangedDamageMin`/`Max` 0.1 to 10 → `fDeathForceRangedForceMin`/`Max` 20 to 40, anything else by `fDeathForceDamageMin`/`Max` 0.1 to 40 → `fDeathForceForceMin`/`Max` 20 to 60. Not divided by a mass |
| FNV (0x8ae000) | The same only for a hit without a weapon. A weapon's push is its **Kill Impulse × 2.5** (DNAM +180) whatever the damage, and none at 0; a shot from past its Impulse Distance (+196) keeps a tenth |
| FO4 (0xcd92f0 → 0xcd94e0) | By the damage (0x6cc1a0, the same settings), ÷ (`fDeathForceMassBase` 3 + the body's Mass × `fDeathForceMassMult` 0.15) |

- **Units.** One of FO3's and FNV's physics units is 7 game units, FO4's is
  70, and the push is a speed in them: the source's force × 0.1 is FO4's.
- **What FNV's weapons carry.** 65 of FalloutNV.esm's 220 push, by up to 60;
  155 are 0, and their kills are not thrown. In the DLC up to 100. An
  explosion's hit carries the weapon that fired it, in all three.
- **Before.** The source's force of 20 to 60 was carried as it stands, over a
  mass divisor of 3.15: a melee kill threw a body 3.2 times as hard as FO3
  does, and a shot used FO4's own 15 to 24.

**Ours.** `combat_feel` writes the forces × 0.1 and sets the two mass settings
to divide by 1. Each weapon of a New Vegas plugin gets a keyword
`FNV_KillImpulse_<n>`, 0 included (`type_tests.impulse_names`), and `F3NV.dll`
(`kill_push.cpp`) gives the killing call the push of the weapon's keyword. A
weapon without one (Fallout 3's, Fallout 4's, bare hands) pushes by its
damage, as the source has it. Impulse Distance is left out: no weapon in any
of the 40 plugins read has one beside a Kill Impulse. Built with the real
builder: 231 of FalloutNV.esm's weapons, each keyword equal to its field. Not
played.

## <a id="push-units"></a>Bullets, explosions and scripted pushes

Read in the three programs (#929). One of FO3's and FNV's physics units is 7
game units, FO4's is 70; masses are in the same unit. Every push below ends
as a speed or an impulse in that unit, so a number carried as it stands
pushes ten times as hard in FO4, unless the program divides by the unit.

| Push | Rule, the same in all three | FO4 setting for the source's push |
|---|---|---|
| The impulse of a bullet or explosion (FO3 0x6146f0, FO4 0x6ad320) | `fGameplayImpulseScale` × the layer's factor (`fGameplayImpulseMultBiped`, `Prop`, `Clutter`, `Trap`, `DebrisLarge`) × force × min(mass ÷ `fGameplayImpulseMinMass` 5, 1) | scale 150 × 0.1 = **15** (Fallout4.esm 5); Trap 0.15 (1) |
| A bullet (FO3 0x84f350, FO4 0xe50730) | that impulse at the point hit | the scale alone: 3 times too weak before |
| An explosion (FO3 0x8420a0, FO4 0xe2b2d0) | min(that impulse, `fExplosionMaxImpulse`) × `fExplosionForceMultLinear` ÷ the unit (× 1/7, here × 1/70) | cap 8000 × 0.1 = **800**, factor **10**; up to 30 times too weak before. `fExplosionForceMultAngular` stays 1: the scale and the division make its 1/100 |
| A scripted push (FO3 0x613750, FNV 0x91fee0, FO4 0x6ad760) | force × the body part's factor, added to each bone's speed | a tenth of the force (`TES4Polyfill.PushForce`); 10 times too hard from 2026-12-08 on |
| A scripted push on an actor without a ragdoll (FO4's robots, 0xd46ab0) | `fMagicExplosionIncorporealMult` 600 × force ÷ 100, for `fMagicExplosionIncorporealTime` 1.25 s × force ÷ 100 | both × 10, as the force is a tenth; no other reader |

- An explosion that knocks a living actor down gives that knockdown no force
  of its own in either game: the throw is the explosion's impulse.
- FO4 asks whether an NPC's shot would push an object out of its way
  (0xefe120, `fProjectileLOSForceMult` 0.75 × scale × force). The source
  games have no such test. Ours is 5, so a converted projectile (force 0.5)
  counts as FO4's own (10) did: 0.75 × 5 × 10 = 5 × 15 × 0.5.
- Left alone: a cone projectile's push (`fConeProjectileForceMult*`, FO4's
  only) and the melee push on objects (`fWeaponClutterKnock*`: same values,
  each program divides by its unit).

On the laptop, before the fix, a man pushed with n 10 landed 1,066 and 1,121
units away. The corrected numbers are not played.

## <a id="hit-push"></a>The push of a hit

An unblocked hit that does not kill moves its victim straight away from the
attacker (FO3 0x7e0d6b, FNV `HitMe`, FO4 0xcd4234), through the same
controller function in all three (FO3 0xa23370, FO4 0x1896fc0). The force is
a speed in game units a second that dies away evenly over `fKnockbackTime`,
so the victim moves force × time ÷ 2.

| | FO3, FNV | Fallout4.esm |
|---|---|---|
| Force | (1 − 0.08 × Agility) × (50 + **10** × total damage) | 0.6 × (50 + **5** × total damage): Agility 5 for everyone (0x6cbf80) |
| Most (`fKnockbackForceMax`) | **512** | **128** |
| Time (`fKnockbackTime`) | **1 s** | **0.3 s** |
| 20 damage, Agility 5 | 150, so 75 units | 90, so 13 units |
| 50 damage, Agility 5 | 330, so 165 units | 128, so 19 units |

**Ours.** `combat_feel.CARRIED` takes the three settings, which have no other
reader. `F3NV.dll` (`knockdown.cpp`) puts the victim's own Agility in place
of the 5 and gives an actor marked Not Pushable no push. Agility runs from 1
to 10; 5 is the commonest (FalloutNV.esm 1,164 of 1,578 creatures and 2,167
of 3,816 people). Not played.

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
3. **Scripted pushes**: the polyfill computes FNV's force from the pushed
   actor's Agility, no cap (the 512 cap is only on hits), and since #929 a
   tenth of it, for FO4's physics unit.
4. Perk entry 52 Knockdown Chance (Super Slam, FNV only) is not built (D39).
