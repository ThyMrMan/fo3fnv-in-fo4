# Injury: limbs, knockdown, death and criticals in Fallout 3 / New Vegas against Fallout 4

What a hit does to its target beyond Health: which body part it lands on,
when a limb cripples and what that costs, knockdown and stagger, how a body
dismembers or explodes, what happens to an essential actor, and how critical
hits roll. Melee stagger in detail is in
[fallout_melee_combat.md](fallout_melee_combat.md); crippled-arm gun spread
also in [fallout_ranged_combat.md](fallout_ranged_combat.md); companions'
essential rule in [fallout_followers.md](fallout_followers.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**. FO3: the Fallout3.esm overrides of
every setting below match FalloutNV.esm's ✔, except that FO3 leaves
fVATSCriticalChanceBonus at the exe default; Fallout3.exe 1.7.0.4 only where a row cites it, and no FO3
BPTD values were read.

## Body parts

BPTD gives each part a damage mult, a share of max Health, the condition
actor value it drains, a to-hit chance (V.A.T.S.), an explode chance and
flags (Severable, Explodable, Explodable – Absolute Chance, On Cripple, …).
The human tables ✔ (FNV `DefaultBodyPartData` read straight from
FalloutNV.esm, whose export leaves BPTD undecoded; FO4 `HumanBodyPartData`
from `references/Fallout4.esm/BPTD.txt`):

| Part | FNV mult / Health % / explode % | FO4 mult / Health % / explode % |
|---|---|---|
| Head | 2.0 / 20 / 30 | 2.0 / 20 / 50 |
| Torso | 1.0 / 60 / 50 | 1.0 / **75** / **100** (explodable, not severable) |
| Each arm | 1.0 / 25 / 10 | 1.0 / 25 / **50** |
| Each leg | 1.0 / 25 / 10 | 1.0 / **35** / **50** |

To-hit chances match (head 30, torso 60, arms 45, legs 50). Condition actor
values default to 100 in both.

## Fallout 3 and New Vegas

### Hit location and limb damage

| Rule | Source | Mark |
|---|---|---|
| A projectile's part is the part owning the bone of the Havok body it hit. Otherwise: the V.A.T.S. target part, the contact, or a 200-unit ray from the attacker's eye, a sphere pick, then a random part among those hit. | `Projectile::AddImpact` 0x9bf5a0; `HitData::SetTargetedLimb` 0x9b6620 | ✔ |
| **Limb damage = hit damage ÷ (part Health % × max Health) × 100**, so a 25 % arm loses all 100 condition to a hit of a quarter of max Health. | 0x647a30 (`blk_00640000_od.cpp:3678`) | ✔ |
| × fCombatPlayerLimbDamageMult **0.5 (0.5)** when the target is the player ◇; × the weapon's Limb Dmg Mult (`DNAM` +116, end of `SetTargetedLimb`) ✔; perk entry 6 "Adjust Limb Damage". | `HitMe` (`actor.cpp:129676–129678`) | ✔ perk; ◇ the rest |
| A limb cripples when its condition goes from above 0 to 0 or below (hit flag 0x80). | `HitMe`; `DetermineOutcome` 0x9b73d0 | ✔ |
| A newly crippled limb plays a hit-location idle (bPlayHitLocationIdles), unless IgnoreCrippledLimbs; a hit on a crippled torso plays one at iCombatCrippledTorsoHitStaggerChance 50 %. | `actor.cpp:129775–129793` | ✔ |
| **Disarm**: crippling the right arm (or the left with a two-handed weapon) drops the weapon; a critical on the Weapon part drops it at iWeaponCriticalHitDropChance 100 %. | `actor.cpp:129655–129698` → 0x89f580 | ✔ call; ◇ drop |
| Crippled arms widen gun spread: +0.2 (right arm, one-handed) to +0.6 (both arms, two-handed). | 0x646910 (`combatformulas.cpp:1666–1685`) | ✔ |
| Crippled legs: walk and run × **0.85** for one, **0.75** for both (fMove{One,Two}Crippled…SpeedMult), **for every actor, NPCs too**; a leg counts at condition 0 or below; IgnoreCrippledLimbs cancels it unless the actor is ◇ overencumbered; an NPC skips run-up melee attacks. | the speed function FNV 0x647d10 (`gameplayformulas.cpp:263–271`, called by `Actor` 0x885a50), FO3 0x6017a0 (reads at 0x601806, 0x60181d) ✔ ([movement speed](fallout_player_stats.md#movement-speed)); `combatprocedureattackmelee.cpp:2799` ✔ |
| Crippled head: a concussion every fConcussionTimer **40 (15)** s (imagespace and sound for the player). | `ConcussionEffect::CheckApplyConcussion` 0x80be40 | ✔ |
| Crippled head also: Perception −4 (`HeadCrippleEffect`, an ability, and `PlayerConcussed`, each conditioned on PerceptionCondition ≤ 0; nothing gives `HeadCrippleEffect` to anyone, so −4 once, the player only; [ours](#head-perception)). Arms: melee and V.A.T.S. melee damage settings fDamageArmConditionBase 0.2 / Mult 0.8 ◇ (× 0.2 + 0.8 × arm condition, formula not read), V.A.T.S. throwing × fVATSCrippledArmThrowingPenalty 0.5 ◇. FNV has no crippled-arm sway setting (its gun wobble settings go by skill and scope); FO4's crippled-arm sway is fAimCrippleWobble* and its aim-model cone mults. | SPEL data; FalloutNV.exe settings | ✔ data; ◇ formulas |

### Knockdown

| Rule | Source | Mark |
|---|---|---|
| Explosions knock down with EXPL "Knock Down – Always", or "By Formula" plus the formula; the falloff must exceed fExplosionForceKnockdownMinimum 0.15. | `ProcessHits` 0x9b00a0 | ✔ |
| **Formula**, only when the hit does not kill: down if damage > 75 % of base Health; else if damage > **50 (25)** % of current Health, chance min(0.25, 0.3 × damage ÷ (Agility × 10)). | 0x646400 | ✔; ◇ which setting is base and which current Health |
| Perk entry 52 "Knockdown Chance"; Fatigue at 0 or below (unarmed and melee fatigue damage). WEAP has no knockdown field. | `actor.cpp:129595–129820` | ✔ |
| Down while Fatigue < 0, unconscious or essential-down; up when that ends, playing the `GetUp` idle. **No fixed duration**: Fatigue regeneration sets it. | `UpdateKnockState` 0x920150 | ✔ |
| **No flinch on an ordinary hit** (only the crippled-limb idle above); knockback impulse by Agility and damage, capped at 512. | `HitMe`; 0x646580 | ✔ |

### Death: dismember and explode

| Rule | Source | Mark |
|---|---|---|
| Only on the killing blow, never on an essential actor; at most 2 per frame; none with bDisableAllGore. | `actor.cpp:129723–129768`; `Actor::Dismember` 0x8b4d10 | ✔ |
| **Without Bloody Mess, only the hit limb, and only if its condition is 0 or below.** | `actor.cpp` | ✔ |
| One d100: **explode** if roll < (bonus + iCombatExplodePartChance **75 (5)**) × part explode % ÷ 100 (part % + bonus when Absolute); else **sever** if roll < iCombatDismemberPartChance **50 (25)**. The weapon's On Hit (dismember only / explode only / none) can override ◇. | `RollChanceOutcome` 0x646e50 (`combatformulas.cpp:1382`) | ✔ |
| **Bloody Mess** (attacker's BloodyMess AV): a torso kill explodes the body at iMessTorsoExplodeChance **10 (50)** %; other crippled limbs always go, explode bonus +25; intact limbs sever at 15 %, explode bonus +25; the targeted limb +0. | `actor.cpp:130631–130696` | ✔ |
| A crit effect's stage 1 dissolves the body, 2 and 4 disintegrate it. | 0x8a1a70 | ✔ |

So a non-Mess kill on a crippled FNV head explodes at 75 × 30 % = **22.5 %**
and otherwise severs at 50 %; an arm explodes at 7.5 %.

### Essential

| Rule | Source | Mark |
|---|---|---|
| Essential = the base Essential flag, or a teammate while Hardcore is off. | `GetEssential` 0x87f3d0 (`actor.cpp:526`) | ✔ |
| A killing blow downs the actor for fEssentialDeathTime **10** s (no ESM override; knock state 6), at once restores full Health, Fatigue and every limb (`RestoreFullHealthAndConditions` 0x8a0960), shows "sEssentialCharacterDown"; it gets up at full Health. When the actor is already down (0x437bd0 / 0x437bf0 ◇ unconscious or restrained), Health is only set back to fEssentialHealthPercentReGain 0.3 × base. | `Actor::Kill` 0x89d900 (`actor.cpp:148697–148746`) | ✔ |

### <a id="limb-healing"></a>Limb healing

| Rule | Source | Mark |
|---|---|---|
| **Value and Parts** (MGEF archetype 34; `RestoreHealthStimpak`, `NVDLC02RestoreSightAndLimbs`): with **no part picked** (used from the inventory, or by an NPC), its own actor value gets the full magnitude and **each of actor values 25–31** (head, torso, both arms, both legs, brain) magnitude × fMagicVACNoPartTargetedMult **0.1**; with a part picked on the Pip-Boy's condition screen, that limb gets the full magnitude and Health × fMagicVACPartTargetedMult 0.1. | 0x82b970 (`valueandconditionseffect.cpp`; byte-matched decomp) | ✔ |
| **Limb Condition** (archetype 35; `NVRestoreLimbs`): no part picked, each of 25–31 × 0.1; a part picked, that limb in full. | 0x80f220 (`limbconditioneffect.cpp`) | ✔ |
| So a stimpak used from the inventory heals 30 Health and **3 per limb** (×3 at Medicine 100, as every effect of a Medicine item); outside Hardcore only (its effects test IsHardcore == 0). The Doctor's Bag outside Hardcore runs `RestoreAllLimbs` (a script: every limb in full); in Hardcore `NVRestoreLimbs` 36 (45 with the perk) → 3.6 per limb, 36 on a picked limb. Honest Hearts' Healing Poultice authors 250 (25 per limb), Hydra 10 a second for 60 s (1 a second per limb). The wiki's "heal all limbs for a small amount, or a single limb for a much greater effect" agrees. | ALCH data; FalloutWiki "Doctor's bag (Fallout: New Vegas)" | ✔ |
| Sleep to its end outside Hardcore mends every limb ([sleep](fallout_sleep_wait_travel.md#sleep-heal)); doctors and companions' heal spells by script (`RestoreAV …Condition 100`, `RestoreAllLimbs`). | | ✔ |
| Fallout 3: the Stimpak is the only archetype-34 item, no archetype-35 MGEF; Fallout3.exe holds both settings (0.1, 0.1) ◇ the same code. | Fallout3.esm; `fallout3_engine_settings.json` | ✔ data |

### Criticals

| Rule | Source | Mark |
|---|---|---|
| **Every attacker rolls, NPCs too**: CritChance × weapon Crit % Mult ◇, perk entries 1 and 36, + fVATSCriticalChanceBonus **5 (15)** in V.A.T.S. (FO3 15), rolled ×10 on d1000. FO3 (Fallout3.exe 0x845580 → 0x5bf090 ✔) also **× weapon condition** (× (idx + 1) × fWeaponConditionCriticalChanceMult 0.1, idx from condition ÷ 10: full × 1.0, half × 0.5; ◇ that the field is condition %), and divides CritChance by the fire rate for automatic weapons. | `CheckCriticalStrike` 0x9b7060 | ✔ |
| Unseen: chance × fCombatSneakAttackBonusMult **100** (certain); damage × 2. | `hitdata.cpp:1119–1131` | ✔ |
| Crit damage: weapon CRDT Critical Damage added, or unarmed damage × **1.0 (0.5)**; perk entry 2. The CRDT spell casts unless "On Death", or on a kill. | `actor.cpp:129531` | ✔ |

## Fallout 4

| Rule | Source | Mark |
|---|---|---|
| A limb cripples when its condition AV goes from above 0 to 0 or below (hit flag 0x100). iPartialCrippleAV 30 ◇ a "partly crippled" mark. | 0xe3a516–0xe3a548 | ✔ |
| **Limb damage is cut by armor**: × clamp(((dmg × fLimbDamageFactor **0.15 (0.25)**) ÷ armor)^**0.365 (0.5)**, 0.15, 0.99), armor = (the target's **DamageResist** AV 0x2E3 (ActorValue +0xA8, read at 0x6cc6b2) + the limb's own armor) × fLimbArmorFactor 1 + fLimbArmorBase 0; the limb's armor (0xbb2310) sums the armor rating and damage-type values of each worn ARMO covering that limb. Each typed damage (DMGT) goes through the same formula against its own resistance AV (0x6cc6ff–0x6cc719). fCombatPlayerLimbDamageMult **1**: the player's limbs take full damage. | 0x6cda20; 0x6cc7a7 | ✔ |
| Crippled NPC: aim cone × 1.5 (one) or × 3 (several); melee damage × 0.67 / 0.33 ◇ (arms); attack chance × 0.25; gun fire wait and cooldown +1–2 s / +2–4 s. Leg speed: fPlayerMobilityOneLegCrippledSpeedMult **0.5** and fPlayerMobilityBothLegsCrippledSpeedMult **0.4** (exe; Fallout4.esm sets neither), the player's only (0xddc9a0 multiplies by them by the crippled-leg count 0xcca2a0); no NPC leg setting found ◇. **Both legs crippled on an NPC** (`0xcca2a0` == 2, `leftMobiltyCondition` +0x128 and `rightMobilityCondition` +0x208 both ≤ 0): forces `knockState = 7` (`kDown`) and `bActorMobilityNotFullyCrippled = 0` on limb damage (`0xcccd0f` → `0xcccd4d`) and at the end of ragdoll `GetUp` (`0xd35e40` → `0xd3611b`), staying down until a leg regenerates above 0 (`0xcccd70` → `0xcccd98`) after fDamagedConditionRegenDelay **30 (5)** s (fConditionRegenDelayMax **60 (15)** s). | GMSTs; 0xe3a2bc, 0x101c812; 0xddc9a0, 0xcca2a0, 0xcccd0f, 0xd35e40 | ✔ |
| **Stagger**: the weapon's Stagger (0–4) + the attack's offset ◇ + attacker size − target size, perks, clamped 0–4; − iStaggerBlockOffset **2 (1)** when blocked. Every hit with stagger staggers (iStaggerAttackChance 100), at most 3 s. Not melee-gated ◇. | 0x6cb910, 0x6cbb50; [melee](fallout_melee_combat.md) | ✔ |
| Explosions stagger by EXPL Stagger above power 0.25, and **knock down by the same formula as FNV's** (Always / By Formula; 75 % base, **50 (25)** % current Health, chance cap 0.25), with Agility fixed at a constant 50. In `kExplode` (`0xd359d0`), the actor queues `GetUp` as soon as the ragdoll settles (`0xc8fc70`, velocity squared < 0.025 out of combat / < 0.15 in combat), with fExplosionKnockStateExplodeDownTime **15.0** s (exe default, no ESM override) as a failsafe timeout. | 0x6cbb20; 0xe280ee → 0x6cbe30; 0xd359d0, 0xc8fc70 | ✔ |
| Death roll, killing hit only: explode if roll < (bonus + iCombatExplodePartChance **0 (5)**) × part % (part % + bonus when Absolute); sever if roll < iCombatDismemberPartChance **20 (25)**; the weapon's Hit Behaviour overrides. **A non-Absolute part never explodes from this roll.** The kill's own gore pass (0xcb5350, no Bloody Mess) then rolls the two settings again, flat: explode under iCombatExplodePartChance on a crippled Explodable part, else sever under iCombatDismemberPartChance on any limb. | 0xe3a652, 0x6cc320, 0xcb5350 | ✔ |
| **Bloody Mess path**: taken when the attacker's `bloodyMess` AV (ActorValue +0x60, no AVIF in Fallout4.esm) is > 0 or the caller forces it (0xc88e70 → 0xcb5350); any attacker, NPCs too. Flat d100 chances: torso iMessTorsoExplodeChance **25 (50)**, crippled limb 25, intact limb 25, intact-limb sever 15, targeted +0. | 0xcb55c1–0xcb5659 | ✔ (◇ that only the perk grants the AV) |
| Before either path, 0xcb5350 gives a **crippled** part two plain d100 rolls (0xcb5435–0xcb5472): sever under PART nonLethal Dismemberment % (+0x99), explode under PART Explosion % (+0x98, Explodable non-torso parts). HumanBodyPartData limbs: Severable + Explodable, 50 %. | 0xcb5435–0xcb5472 | ✔ rolls; ◇ the gate flags, and whether this runs on non-killing hits |
| A non-critical kill applies the weapon's crit spell at fCritEffectOnDeathPercent **25 (10)** %. | 0xcd3307 | ✔ |
| **Bleedout**: threshold = ACBS override, else (CLAS Bleedout Default or fBleedoutDefault **0.15 (0.2)**) × max Health; on entering bleedout the regen rate is threshold ÷ **fBleedoutRate 15** (process +0x434, 0xc83c51–0xc83c6f), returned by the Health regen function 0xcc8e40 in life states 7–8; × fEssentialDownCombatHealthRegenMult 0.75 in combat, perk entry 6, HealRateMult; skipped when actor +0x43c bit 5 is set ◇ (NoBleedoutRecovery). So about 15 s to regain the threshold ◇ (per-second unit). | 0x6c9b10; 0xc83c51; 0xcc8fb8 | ✔ |
| Essential: down for **fEssentialDeathTime 20 (30)** when in combat and the player is in its combat group or 0xc7b260 (◇ hostility) holds against the player (0xc83cc1); **otherwise fEssentialCompanionDeathTime 10 s** (0xc83cd7), not only for companions. Health floor fEssentialNPCMinimumHealth −30 for essential or protected (0x43c bits 18/19, 0xc5b3e0) with no attacker test in that clamp; bEssentialTakeNoDamage 1. "Protected dies to the player only" was not found in code ◇. | 0xc83cc1, 0xccc2c6 | ✔ |
| The essential timer (0xc83990, decompiled): fEssentialDeathTime (setting at 0x142f1e548) when the actor is in combat and the player is in its combat group or 0xc7b260 holds; else fEssentialCompanionDeathTime (0x142f1e560). | 0xc83cc1 | ✔ code; ◇ which setting object is which (the strings) |
| **Limb healing**: Fallout4.esm's `Stimpak` carries six `RestoreCondition*` effects at 100 (every limb in full) beside `RestoreHealthStimpak` (archetype 31 "Stimpak"); Fallout4.esm sets fMagicVACNoPartTargetedMult **1.0**. No Pip-Boy limb picker. | Fallout4.esm ALCH, GMST | ✔ |
| **Limbs mend by themselves**: 0xcc8a90 raises every condition actor value (type 5) each update once no limb has been hurt for fDamagedConditionRegenDelay 30 s, by ConditionRate (0x2D9, 1 on HumanRace) % of the limb a second × ConditionRateMult (0x35A, 100) %, × 0.2 in combat; a rate of 0 or less changes nothing. Survival turns it off with a spell on ConditionRateMult (`HC_ReduceLimbConditionHealRateMultEffect` 0x845 at 100, detrimental). | 0xcc8a90, 0xcc92a0, 0xcc8e40; Fallout4.esm SPEL 0x847 | ✔ |
| **Criticals roll for every attacker** from the engine-only AV **CritChance** (ActorValue +0xA0, read by 0x6cc2e0; NPC base not read ◇) × 0.01 against a random float, perk entries 1 (attacker) and 0x11 (target) (V.A.T.S. 0x9a); skipped for IgnoreCritical or damage-prediction hits; damage = (WEAP Crit Damage Mult − 1) × damage, perk entry 2; the crit spell, or on death only. | 0xe3a8ee–0xe3aa4f | ✔ |

## Side by side, and what we convert

Our human NPCs use Fallout4.esm's HumanRace, so its HumanBodyPartData.
Own-rig creatures get their template's FO4 body parts on their bones
(`rig/records.body_parts`), with the template's two hit-reaction bits and
FNV's severing and exploding ([gore](../fork/fo4_own_rig.md#gore)).

| Rule | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Limb Health share | legs 25 %, torso 60 % | legs 35 %, torso 75 % | FO4's for humans; the template's for own-rig creatures |
| Limb damage | hit ÷ part share, player × 0.5, × the weapon's own multiplier | the same, cut by armor; player × 1; no weapon field | Engine's, and the weapon's multiplier by [keyword and perk](../fork/fo4_pipeline.md#limb-damage) |
| Crippled legs | player and NPCs × 0.85 / 0.75 speed ✔ | player × 0.5 / 0.4 (0xddc9a0) ✔; an NPC with one leg at 0 gets keyword `ActorMobilityInjuredLeft` / `Right` (a behavior-graph limp), with both it is **knocked down** until a leg heals (`bActorMobilityNotFullyCrippled` false) (0xcccc12–0xcccdb0) ✔ | The player at the source's 0.85 / 0.75 (fPlayerMobilityOneLegCrippledSpeedMult, …BothLegs…, `combat_feel.CARRIED`; built, not played); NPCs FO4's limp and knockdown; whether our own-rig graphs answer the keyword and the knockdown is unchecked |
| Crippled arm | drops the weapon (right arm, or left with a two-handed weapon) | **an NPC's right arm only** drops the weapon (0xc898c0: RightAttackCondition at 0xc89a14 → drop 0xc61c00; also when that AV reaches 0, 0xccb4a2); the player never drops; no left-arm or two-handed drop; disarm otherwise only by the `DisarmEffect` archetype (Big Leagues perk, weapon mods); iWeaponCriticalHitDropChance is never read ✔ | Engine's |
| <a id="head-perception"></a>Crippled head | the player −4 Perception (GenericScript casts `PlayerConcussed`); the engine takes none (FO3's handler, f3_decomp 0x717dc0, only clears a cached flag) ✔ | **the engine takes all of it**, anyone's: as PerceptionCondition reaches 0 the actor's Perception is damaged by its whole permanent value, and the head's healing restores it (0xccb2be–0xccb2dc, decomp `PerceptionConditionModified`) ✔ | FNV's −4: `head.cpp` in F3NV.dll jumps over the damage; FO4's blur and the restore stay ([#803](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/803)). Before, 60 read 1 with the head crippled, after `dispelallspells` and one fresh cast too; with the patch it reads 56 (laptop, 2026-12-30) |
| Ordinary-hit flinch | none | stagger by weapon (melee page) | none from a converted actor: weapons Stagger None, attacks Stagger Offset −7 ([hit reactions](fallout_hit_reactions.md#ours)) |
| Explosion knockdown | formula by Agility | same formula, Agility 50 | Engine's; EXPL flags carried ◇ |
| Explode on a kill | 75 % × part % (crippled limb) | 0 unless Absolute | **Humans never explode from the death roll** (no human part is Absolute); they can from the Bloody Mess path ✔ and, as a theory, from the crippled-part roll at 50 % ◇; own-rig creatures by the crippled-part roll at FNV's 75 % × part % (D10, fixed in code, not built) |
| Sever on a kill | 50 % (crippled limb) | 20 %, any limb | FNV's 50 % (`combat_feel.CARRIED`), any limb as FO4; own-rig creatures too (D10, fixed in code, not built) |
| <a id="essential-ours"></a>Essential down | 10 s, full Health and limbs at once | 20 s in a fight with the player, else 10 s; bleedout, Health regained to the bleedout threshold ◇ | ACBS Essential copied (`actor_data`); companions via `F3NV_Hardcore`; both FO4 timers carry the source's fEssentialDeathTime 10 (`combat_feel.CARRIED`, fixed in code, not built). FNV restores in full on going down, FO4 on getting up (0xc83f80 → 0xc63870: Health, limbs and rads) ✔ |
| <a id="limb-healing-ours"></a>Limb healing | stimpak: Health + 10 % per limb, or a picked limb in full; Doctor's Bag (Hardcore), Hydra, poultices: 10 % per limb, or a picked limb | stimpak mends every limb | `consumable_effects` gives archetypes 34 and 35 FNV's no-part rule: the own value, then a `RestoreHealthFood` copy per limb (FNV actor values 25–31, Brain included) at magnitude × the source's fMagicVACNoPartTargetedMult (fixed in code, not built). Before, the stimpak healed no limb and `NVRestoreLimbs` gave every limb its full magnitude (10× FNV's). **No Pip-Boy limb picker in FO4**: the picked-limb path is lost |
| <a id="limbs-stay"></a>Limbs left alone | stay crippled | mend 1 % a second after 30 s | **The player's stay crippled**: the ability `FNV_LimbsStay` (`combat_feel.player_abilities`, given by `F3NV_NewGame` at the start and on every load) carries Survival's 0x845 at 100. A record of its own, so a save holding the older abilities gets it. On the laptop (2026-12-29): without it a crippled head read 0 at 20 s, 10 at 40 s and 60 at 90 s in New Vegas, 0 at 11 s, 11 at 41 s and 61 at 91 s in Fallout 3; with that effect on the player (New Vegas) 0 at 40 and 70 s, and 15 points 15 s after it was taken off. The ability itself is not built yet. NPCs keep FO4's mending: one with both legs crippled lies down until a leg mends |
| Criticals | every attacker, CritChance × Crit % Mult | every attacker, AV + perks | FNV's formula in the combat perk (`spike/criticals.py`) |

## Summary for the run session

1. **Own-rig creatures' limbs** (D10, fixed in code, not built): they take
   FNV's flags, chances, debris, explosions and caps
   ([gore](../fork/fo4_own_rig.md#gore)).
2. **Gore chances differ even for humans**: FO4's ESM sets
   iCombatExplodePartChance 0 and dismember 20; FNV's 75 and 50. The
   dismember chance is carried; the explode chance is not, since FO4 rolls
   it flat where FNV multiplies it by the part's.
3. **Player limbs take twice FNV's damage** (fCombatPlayerLimbDamageMult 1
   against 0.5; ◇ that FNV's applies to the player); NPC limbs get FO4's
   armor cut. A GMST override fixes the first.
4. **Crippled legs work differently** (read in all three exes): FO3 and
   FNV slow player and NPCs alike to 0.85 / 0.75 in their one speed
   function; FO4 slows only the player, to 0.5 / 0.4, and makes one
   crippled NPC leg a behavior-graph limp (mobility keywords) and two a
   knockdown until a leg heals. An NPC with both legs crippled lies down in
   ours, runs on in FNV. The player's half is two settings
   (fPlayerMobility…CrippledSpeedMult 0.85 / 0.75, now written).
5. **Essential down time** 20 s in a fight with the player (else 10 s)
   against FNV's 10 s, with bleedout instead of a fall. Both FO4 timers now
   carry the source's 10 s (fixed in code, not built). FNV also restores
   full Health and limbs on going down; FO4's recovery Health is unread.
8. **Limb healing** (D75, fixed in code, not built): FNV's stimpak heals
   each limb 10 % of its magnitude from the inventory, a picked limb in
   full from the Pip-Boy; ours healed no limb, and the Doctor's Bag and
   Hydra gave every limb their full magnitude. Now FNV's no-part rule
   ([limb healing](#limb-healing)). FO4 has no limb picker, so a crippled
   limb far below 0 takes several items, as in FNV without the Pip-Boy.
   Sleep to its end outside Hardcore mends Health and every limb
   (`F3NV_NewGame`, [sleep](fallout_sleep_wait_travel.md#sleep-heal)).
7. **A Bloody Mess NPC or player explodes humans in FO4 too** (read in the
   exe): the path keys on the attacker's bloodyMess actor value, not on the
   body part. A crippled human limb also has its own 50 % explode roll ◇
   (gate not fully read).
6. Criticals already follow FNV's formula; knockdown uses the same formula,
   with Agility fixed at 50.
