# FNV combat feel on Fallout 4 (2026-10-29)

FO4's combat is faster and more about the player's own aim. FNV's is slower
and decided more by the character's stats. This file lists what already
carries FNV's rules, what is still FO4's, and a first pass that changes
data only (settings, records, perks), with no DLL work. The first pass
(plan steps 1–6) is built 2026-10-29 ([as built](#built)); the ROADMAP
now rates V.A.T.S. and combat feel Works. Step 8 was built 2026-10-30
([creature skill](fo4_build_next.md#creature-skill)); step 7 is not built. Status lives in [ROADMAP.md](ROADMAP.md).

## <a id="done"></a>Already converted

Checked against the code on 2026-10-29. None of the combat rules below has
been played yet unless it says so.

| Piece | Where it stands |
|---|---|
| Damage Threshold and Resistance | FNV's order and 20% floor, through the F3NV DLL's resistance hook ([damage threshold](fo4_pipeline.md#damage-threshold)) |
| Weapon skills | Skill scales damage and the cone of fire on every NPC and the player ([weapon skills](fo4_pipeline.md#weapon-skills)); creatures keep full damage and spread |
| Critical hits | FNV's random roll and V.A.T.S. +5 ([random criticals](fo4_pipeline.md#random-criticals)); FO4's meter off and hidden ([crit meter](fo4_pipeline.md#crit-meter)) |
| Sneak attacks, weapon poisons | Built ([sneak attacks](fo4_pipeline.md#sneak-attacks), [weapon poisons](fo4_pipeline.md#weapon-poisons)) |
| V.A.T.S. AP costs | Each weapon's AP cost is FNV's ([weapon criticals](fo4_pipeline.md#weapon-criticals)) |
| Combat styles | Each FNV style is its own FO4 style, chances inverted from both exes ([combat styles](fo4_pipeline.md#combat-styles)). Dropped: combat radius, fire and wait timers (FO4 ties gun waits to Offensive), rushing attacks, flee and Stealth Boy flags |
| Creature health and attack damage | FNV's, with FO4's race and level bonus taken off (played 2026-10-21, [creature stats](fo4_pipeline.md#creature-stats)) |
| Mod and ammo spread | Multipliers on the FO4 gun's own aim cones ([weapon mods](fo4_pipeline.md#weapon-mods), [ammo](fo4_pipeline.md#nv-ammo)) |
| Level scaling | FNV's leveled lists and encounter zones, no legendaries |
| Requirement spread, chem addiction | Built into the whole map 2026-10-29 and deployed, not played ([requirement spread](fo4_pipeline.md#requirement-spread), [chem addiction](fo4_pipeline.md#chem-addiction)) |

## <a id="gaps"></a>Still FO4's (before the first pass)

Items 1 to 6 are built since ([first pass](#built)); 7 is open.

1. **Base accuracy.** A converted gun keeps its FO4 stand-in's aim model,
   so its cone of fire, recoil and sway are FO4's. FNV's own spread (WEAP
   DNAM Min Spread and Spread) only reaches FO4 as the divisor for mod
   spread. FNV's walking, running and unaimed penalties are not converted.
   This gap does the most to make guns feel like FO4's.
2. **The player's health.** FO4's player starts near 105 health against
   FNV's roughly 200 at Endurance 5 ([creature stats](fo4_pipeline.md#creature-stats)).
   Creatures already have FNV's health, so FNV enemies hit the player twice
   as hard as they should.
3. **Difficulty multipliers.** FO4's damage-by and damage-to multipliers per
   difficulty are its own; FNV's (`fDiffMultHPByPC*`, `fDiffMultHPToPC*`)
   are not written.
4. **V.A.T.S. time.** FNV pauses while you pick targets. FO4's world time
   in target select is `fVATSTimeMultTargetSelect` (0.04), which also sets
   the player's `ActionPointsRateMult` there. Read in Fallout4.exe
   (2026-12-09): the V.A.T.S. menu's state table 0x2541230 names it for
   states 3 and 4; entering the ramp state stores it as the target
   (0xb18cd0), and each frame eases the global timer toward it (0xb1d890 →
   0xc4b6f0 → 0xe5b770). The damage the player takes in
   V.A.T.S. is FO4's (`fVATSPlayerDamageMult` 0.1). The hit chance is FO4's
   Perception and distance formula (`fVATSChance*`), not FNV's skill-based
   one.
5. **Sprint.** FNV has none. FO4's sprint drains AP
   (`fSprintActionPointsDrainMult` 12) and speeds up fights.
6. **Movement speed.** FO4's walk and run speeds are its own; FNV's
   (`fMoveRunMult` and the rest) are not compared yet.
7. **Creatures' Combat skill.** FNV gives creatures one Combat skill;
   whether it scales their damage and accuracy is unchecked.

Staying FO4's (accepted drift): reload, fire and melee animation speed
(FO4's clips), jump and camera feel, the V.A.T.S. camera and kill cams,
FO4's core combat AI (pathing, cover search). Not stagger: FNV has no hit
reaction at all, so no converted actor's hit staggers
([no stagger](#no-stagger)).

## <a id="plan"></a>Plan

The design record. Steps 1–6 are built ([as built](#built); step 3 wrote
nothing, since FO4's defaults already are FNV's, and step 5 kept FO4's
sprint, the user's choice); not played. A first pass, all data, built and
played together:

1. **Base accuracy from FNV's spread.** Find in FalloutNV.exe (spread
   0x646910 down to the projectile's angle) what unit FNV's spread is in.
   Then write each converted gun's aim model with a min and max cone from
   FNV's Min Spread and Spread, keeping the FO4 stand-in's recoil and sway.
   FNV's movement and unaimed penalties go on the combat rules perk as
   cone-of-fire entries, if FO4 has a movement condition for them;
   otherwise they are drift. The weapon-skill cone entry then narrows it as
   FNV's does.
2. **Player health.** Read FNV's player health formula (FalloutNV.esm's
   `fAVDHealth*` settings and the exe) and FO4's, then match it: FO4's
   settings where they line up, else a helper ability on Health.
3. **Difficulty.** Write FNV's damage multipliers onto FO4's very easy to
   very hard settings, after reading FO4's defaults from the exe (the esm
   sets only Survival's). Survival keeps FO4's, as Hardcore maps onto
   Survival.
4. **V.A.T.S.** Lower `fVATSTimeMultTargetSelect` toward a pause; the
   lowest value that works needs a test. Set `fVATSPlayerDamageMult` to
   FNV's. Add FNV's skill term to the hit chance through Mod VATS Hit
   Chance (entry 123) on the combat rules perk, once the FNV formula is
   read from the exe.
5. **Sprint.** Either turned off for the player (Papyrus
   `InputEnableLayer.EnableSprinting(false)` at the new game) or kept with
   FO4's AP cost. Needs the user's choice; a global could make it a
   setting.
6. **Movement speed.** Compare FNV's and FO4's player walk and run speeds
   and match them through FO4's settings or the player's SpeedMult.

After the play test:

7. **Combat style tuning.** Only if enemies still fight like FO4's
   (flanking, cover) once the rest is in. The fields to try are FO4's
   cover and flanking fields that FNV's style has no source for.
8. **Creatures' Combat skill.** Check the exe; if FNV scales creature
   damage or spread by it, give creatures the weapon-skill entries on it.

## <a id="built"></a>First pass built (2026-10-29, not yet played)

`spike/combat_feel.py`, `spike/aim_models.py`, the V.A.T.S. entries in
`spike/weapon_skills.py`.

- <a id="base-accuracy"></a>**Base accuracy.** FalloutNV.exe fires within
  `(Min Spread + Spread × the actor's spread) × π/180` radians of the aim
  (0x523A0C; the projectile at 0x9AB715 takes a uniform radius and angle),
  so the cone is a half-angle in degrees. The actor's spread there is mode 1
  of `Actor::GetSpread` (0x8B0DD0), which nothing computes: it stays 0. So
  the player's cone is Min Spread whatever the stance, aiming or skill. The
  stance, skill and requirement sum (0x646910) reaches the player as sway
  (PlayerCharacter's update 0x962DE0: hip and iron sights scale a wobble
  animation, scoped rotates the view), the V.A.T.S. hit chance (mode 3,
  × `fNPCMaxGunWobbleAngle` 15 in both games, 0x7F14CA), and NPC shots as + 15° × the sum
  (mode 2, 0x524014) ([sway](fo4_build_next.md#sway)). Unverified: a live
  read that the actor's +0x178 stays 0 (no other store found 2026-11-30,
  [aim and sway](fo4_plan_aim_sway.md#fnv)).
  Each converted gun gets a copy of its stand-in's aim model (AMDL) whose
  cone stands for Min Spread and the player's sway together, narrowed
  crouched and aimed and opened by moving, with no increase per shot
  ([what was built](fo4_plan_aim_sway.md#built), 2026-11-30, not played;
  until then min = max = Min Spread, half FNV's width, since FO4 halves the
  angle at 0x140836F09). Recoil stays the stand-in's. Copied stand-in parts
  lose their cone and stability properties (33-35, 38, 47, 66), so a barrel
  no longer rescales the cone; FNV's own mods and ammo still do. Drift: FO4's
  AI accuracy offsets decide NPCs' extra spread in place of FNV's 15° term.
- <a id="carried-settings"></a>**Settings read alike (built 2026-12-04, not
  played).** `combat_feel.CARRIED` writes the source game's value (its
  master over FalloutNV.exe's defaults, `fnv_settings`) for the settings
  the mechanics session found read by the same formula in both games
  ([found differences](fo4_found_differences.md#settings)):
  - gore: `iCombatDismemberPartChance` 20 → 50, `iMessTorsoExplodeChance`
    25 → 10 (D11). `iCombatExplodePartChance` is no longer carried: FO4 rolls
    it flat, so own rigs have it in each part ([gore](fo4_own_rig.md#gore));
  - `fCombatPlayerLimbDamageMult` 1 → 0.5 (D12);
  - AP: `fAVDActionPointsBase` 60 → 65, `fAVDActionPointsMult` 10 → 3 (FNV)
    or 2 (FO3) (D15). FNV's `fActionPointsRestoreRate` is not carried: FO4
    reads its own differently, and its regen already matches FNV's (D28);
  - `iXPBumpBase` 75 → 150 (D18);
  - detection (D70, fixed in code, not built): the pass interval
    `fDetectionUpdateTimeMin`/`Max` 1 / 2 → 0.3 / 0.3 from FNV's
    `fDetectionTimerSetting`, and `fSneakMaxDistance` 4096 → 2500,
    `fSneakExteriorDistanceMult` 1.25 → 2, `fSneakSoundLosMult` 0.4 → 0.1,
    `fSneakRunningMult` 2 → 1.5, `fSneakLightMoveMult`/`RunMult` 0.2 / 0.4 →
    0.01 / 0.2 (`sneak_skill.DETECTION`;
    [what we convert](../reference/fallout_detection.md#ours)); light
    (2026-12-13): `fSneakLightMult` 0.33 and `fSneakLightExteriorMult` 0.5 →
    1.4, `fDetectionSneakLightMod` 15 → 0, `iLightLevelMax` 150 → 100 and
    `iLightLevelInteriorMod` 25 → 0 (`sneak_skill.LIGHT_LEVEL`;
    [light](../reference/fallout_detection.md#light));
  - kills (D18, built 2026-12-09, not played): `fXPDeathRewardHealthThreshold`
    0.25 → 0.40 from `iXPDeathRewardHealthThreshold` 40 (a percent,
    `SCALED_CARRIED`), and `fXPModMult` 0.03 → 0 (`SOURCE_RULES`: FO3/FNV
    give no XP per Intelligence); the rewards are a perk's
    ([kill XP](../reference/fallout_leveling.md#kill-xp));
  - the push of a kill (`fDeathForce*`): the damage bounds as they are, the
    forces × 0.1, no mass division
    ([kill push](../reference/fallout_hit_reactions.md#kill-push));
  - the push of bullets and explosions (#929): `fGameplayImpulseScale` 5 →
    15, `fGameplayImpulseMultTrap` 1 → 0.15, `fExplosionMaxImpulse` 8000 →
    800, `fExplosionForceMultLinear` 1 → 10, and what follows from them
    ([units](../reference/fallout_hit_reactions.md#push-units));
  - the push of a hit on its victim (#929): `fKnockbackForceMax` 128 → 512,
    `fKnockbackDamageMult` 5 → 10, `fKnockbackTime` 0.3 → 1
    ([hit push](../reference/fallout_hit_reactions.md#hit-push));
  - barter (D20, fixed in code, not built): not carried but set,
    `fBarterMin`/`fBarterMax`/`fBarterBuyMax`/`fBarterSellMax` all 1, so the
    combat rules perk carries the source's Barter prices
    ([barter prices](fo4_pipeline.md#barter-prices));
  - `fAVDCarryWeightBase` (FO4's name) ← `fAVDCarryWeightsBase` 150, FO4's
    exe 200 (D28);
  - essential down time (D75, fixed in code, not built): `fEssentialDeathTime`
    20 → 10 and `fEssentialCompanionDeathTime` ← the source's
    `fEssentialDeathTime` 10, so an essential actor is down 10 s in a fight
    with the player too ([essential](../reference/fallout_injury.md#essential-ours));
  - falls: `fJumpFallHeightMult` 0.025, `Exponent` 1.65, `Min` 600, each on
    FO4's player setting and its `NPC` twin (FNV uses one formula for every
    actor); `fJumpHeightMin` 64 (FO4 90) (D28);
  - trespass (D50, fixed in code, not built): `iTrespassWarnings` 0 → 2 from
    FNV's `iGuardWarnings` (FNV has no trespass count: its guard package warns
    up to that count, fallback 2; 2 is also Fallout4.exe's own default, which
    Fallout4.esm zeroes) and `fAITrespassWarningTimer` 5 → 10. The mechanics
    session read both values but not how FO4 uses them, so that an owner now
    warns twice before the alarm is untested.
  - <a id="hit-barks"></a>hit barks (D71): the source's
    `fCombatSpeakHitChance` and `fCombatSpeakHitThreshold` (0.01 each), with a
    timer FO4 lacks in `F3NV.dll` (`barks.cpp`).
    - Both games bark when a hit takes more than the threshold share of max
      health, or on a roll under the chance (✔ Fallout4.exe 0xcd3d24;
      FalloutNV.exe `actor.cpp:129807`).
    - FNV then holds every hit bark, for every actor, until a shared timer
      runs out, 2–4 s at random (INI `fDialogHitSoundCooldownMin`/`Max`
      [Audio], `actor.cpp:130025`). FO4 has no such setting, and its hit
      function calls the Hit topic with no timer.
    - Measured on Officer Kendall against the radroaches (a roach bite is
      6.4 % of his health), Hit lines per fight, before the timer was built:
      - FO4's own values: 2.1 (nine fights);
      - both carried: 5 and 4 (two fights);
      - TTW: 2, 2 and 0.
  - <a id="search-barks"></a>a searching enemy's lines (in code, not built,
    [#508](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/508)):
    `fCombatDetectionDialogueIdleMinElapsedTime` 10 → 5 and `MaxElapsedTime`
    25 → 15. Read through the same kind of table as the attack barks: the
    Alert Idle and Lost Idle rows (0x2f37b70, 0x2f37ba8) hold pointers to both,
    checked in the exe. It reaches Fallout 4's own actors too.
  - <a id="attack-barks"></a>attack barks (D71, in code, not built):
    `fCombatDialogueAttackMinElapsedTime` 5 and `MaxElapsedTime` 5 → 30.
    - **The rule, the same in all three exes:** starting an attack asks for an
      Attack line; after one, the actor's next waits a random time between the
      two settings. FNV `TryStartDialogue` 0x9839b0; FO3 reads both at
      0x80f2b4; FO4 tests the wait at 0xe8fb30 and rolls it at 0xe8fc60.
    - **No chance is rolled.** `fCombatSpeakAttackChance` (0.6 against 0.01),
      `fCombatSpeakPowerAttackChance` and `fCombatSpeakTauntChance` have no
      reader in Fallout4.exe, direct or through a pointer. Fallout3.exe has none
      for the attack chance, and FNV's callers test no chance before the call.
    - **Why it was missed:** FO4 reads the wait through a table of bark kinds
      (0x2f376d0, 21 rows of 56 bytes: name, timer, min, max, global wait,
      distance), so a search for direct reads finds nothing and the settings
      were listed as dead.
    - **Measured on Sunny Smiles** attacking a player who never strikes back,
      60 s: 10, 11 and 10 lines (builds of 2026-12-23 to 25). Running the rule
      over the attacks traced in those three fights gives 10, 11 and 10 with
      5–5 s, and 3.2 on average with 5–30 s (over the case's 6.9 limit in
      0.03 % of 20,000 draws).
    - The count of 1 in the nine runs up to 2026-12-19 was not a fight: she
      drew, searched (combat state 2), put the gun away after 10 s and landed
      no attack. The settings were the same then.
    - FO4 uses the same two settings for Bash, Block and Throw Grenade lines;
      FNV has its own 1–5 s for grenades
      ([drift](fo4_drift.md#recorded)). They reach vanilla FO4 actors too.
  - <a id="gun-attack-lines"></a>**Attack lines from people with guns (#509;
    in code 2026-12-28, not built).** Lucas Simms fired 260 shots and more in
    each of 14 laptop runs and said none of his seven Attack lines. It was
    not him: Fallout4.exe never asks a gunman for one. FO3 asks on every pass
    of its three gun fight procedures (0x81f6f0, 0x821790, 0x8240f0, topic 2
    subtype 0). FO4 asks from a swing (0xf7da50) and at 0xf9700d, which is its
    bow code: it runs only in attack state 10, a drawn bow, and ends by
    releasing one, while a gun's states are 15 to 17. Vanilla's gunmen talk
    through Taunt (0xed7340) alone, which holds FO3/FNV's `CombatIdleChatter`.
    `F3NV.dll` (`barks.cpp`) follows each shot (0x4799b0, its three calls)
    with the swing's own request (0xe8ee20) when the shooter is converted and
    in combat. The request keeps the 5–30 s wait above, so the count does not
    follow the rate of fire. Vanilla's actors are left alone.
    - **First laptop run with it:** Lucas said "Now THAT was a mistake."
      (his Attack line 0206BA) 5 s into the fight, then nothing in two
      minutes of firing from 2,270 to 2,370 units away.
    - <a id="line-reach"></a>**Distance.** FO4's request (0xe8f4e0) drops
      a line said farther from the listener than the default voice output's
      reach (`SOMDialogue3DDefault`, 3,000 units) times the kind's
      `fCombatDialogue<kind>DistanceMult`: Attack, Bash and Block 0.33 (990
      units), Power Attack and Hit 0.5, Bleedout and Taunt 0.75, the rest 1.
      Fallout4.esm sets none of them. FO3's (0x80f0f0) tests no distance.
      `combat_feel.LINE_REACH` sets 1 for the five kinds with FO3/FNV lines
      below it (in code 2026-12-29, not built). Vanilla actors get it too.
  - own mines (D73): `iProjectileMineShooterCanTrigger` 0 → 1, read alike by
    Fallout4.exe (0xe48440), FNV (0x9c3930) and FO3 (0x84bef0). It does not
    make the player's mines hurt them in any of the three:
    [own mines](../reference/fallout_explosives.md#own-mines);
  - disarming a mine (D73): `iMineDisarmExperience` 5 in all three plugins;
    Fallout4.exe never reads it, `F3NV.dll` does
    ([disarm XP](../reference/fallout_explosives.md#disarm-xp));
  - respawn (D33, in code 2026-12-09, not built): `iHoursToRespawnCell`
    168 → 72 and `iHoursToRespawnCellCleared` 480 → 72. FO3 and FNV have one
    timer for every cell (FalloutNV.exe default 72,
    `fnv_decomp` `generated/global_object_initializers2.cpp:181`; Fallout3.exe
    72 at 0x11095f8; neither ESM sets it), so the cleared timer takes it too.
    Fallout4.exe's own defaults are 72 / 144; Survival still multiplies both
    through its globals;
  - level jitter (D33): `iCalcLevelAdjustUp` / `Down` 0 → 1 (FalloutNV.exe 1 / 1,
    `global_object_initializers2.cpp:193` / `:190`; Fallout3.exe 1 / 1 at
    0x1109758 / 0x110974c, read by its leveled-level function 0x75bb90 as a
    counter cycling −1, 0, +1). Fallout4.exe's defaults are 1 / 1 too; only
    Fallout4.esm zeroes them;
  - level modifier (D33, in code 2026-12-09, not built): `fLeveledActorMult`
    Easy / Medium / Hard 0.4 / 0.7 / 1.0 → 0.5 / 0.75 / 1.25 and `VeryHard`
    1.25 → 2.0 from `Boss` (both source ESMs). Both exes index a four-setting
    table by the placed actor's XLCM and take floor(level × mult), at least 1
    ([level modifier](../reference/fallout_leveled_lists.md#level-modifier));
  - discovery XP (D41): `iXPRewardDiscoverMapMarker` 20 → 10 (both source ESMs
    10; Fallout3.exe reads it where a marker is discovered, 0x934cbd);
  - <a id="breath"></a>breath (D35): FO3 and FNV give
    `fActorSwimBreathBase` 10 + Endurance × `fActorSwimBreathMult` 0.5 seconds
    (Fallout3.exe 0x602110; neither ESM sets them; FalloutNV.exe the same
    defaults). FO4 gives `fActorSwimBreathTime` (35, exe only) through perk entry
    Mod Breath Timer (0; Fallout4.exe 0x6ce81b, any actor). So
    `fActorSwimBreathTime` takes the base and the combat rules perk adds
    Endurance × the mult on entry 0 (`combat_feel.Breath`): 10.5–15 s, 12.5 at
    Endurance 5, for the player and every converted actor;
  - pickpocket (D21): Fallout4.exe 0x6c9630 sums the same-named terms FO3 does
    (Fallout3.exe 0x57e0a0): actor skill base + mult × the thief's stat, target
    base + mult × the victim's, amount base + mult × value, plus a weight term
    FO3/FNV lack, then clamps to min / max. Carried by name: `ActorSkillBase` 20
    → 40, `TargetSkillBase` 20 → 0 (the two bases still add to 40),
    `AmountMult` −0.1 → −0.5, `MinChance` 0 → 5, `MaxChance` 90 → 85,
    `AmountBase` 0; `fPickPocketWeightMult` −4 → 0, since the source has no
    weight term. `ActorSkillMult` 1 → 0.6 and `TargetSkillMult` −0.25 → −0.6
    multiply Sneak, which `F3NV.dll` puts in place of FO4's Agility and
    Perception ([ours](../reference/fallout_lock_hack_pickpocket.md#ours));
  - lock XP (D21): `fLockpickXPReward` Easy / Average / Hard / VeryHard 5 / 10 /
    15 / 20 → 30 / 40 / 50 / 60 from `iXPRewardPickLock` of the same name (both
    source ESMs; Fallout4.exe's own defaults are the same numbers). FO4's Novice
    tier holds FNV's levels 0 and 25, so `F3NV.dll` pays a converted lock by
    its own five levels (Very Easy 20). It pays hacking XP too: FO4 has no
    per-tier setting, only `fHackingExperienceBase` × a difficulty table
    (0xb125bf → 0x6ced10);
  - AP regen (D15): `fCombatActionPointsRegenRateMult` 0.75 → 1 (exe only):
    neither source game slows regen in combat (Fallout3.exe 0x7f1ce0).
    FO3's flat 4 AP a second does not convert: FO4's regen is ActionPointsRate
    % of max AP a second, so no setting gives a flat rate; with FO3's pool
    (65 + 2 × Agility) it is 4.0–5.1 a second;
  - not carried, no difference (D76): FO3, FNV and FO4 all compute a leveled
    lock as level + (int) `fLeveledLockMult` × level, capped at 99
    (Fallout4.exe 0x2a35da `cvttss2si`, Fallout3.exe 0x5e9af0, FalloutNV
    `extradataobjects.cpp:248`); 1.5 everywhere, no ESM sets it.
  - flee (D37): `fConfidenceCautious` / `Average` / `Brave` 0.375 / 0.15 /
    0.0375 → 0.375 / 0.1875 / 0.0375 (only Average differs), `fCombatThreatRatioUpdateTime`
    5 → 7.5, `fCombatConfidenceModifierMin` / `Max` −0.25 / 1.0 (already
    equal), Cowardly 1000 and Foolhardy 0 (exe defaults in all three). FO4's
    flee test also needs code: [flee rule](#flee-rule).
  These are global: Fallout 4's own content runs on them too.
- <a id="flee-rule"></a>**Flee rule (D37, in code 2026-12-09, not built or
  played).** FO3/FNV flee while the strength ratio < T(tier) − m, m
  subtracted only when T > 0
  ([the FNV rule](../reference/fallout_morale.md#fnv-flee-rule)); FO4's
  Flee Link (0xed96d0) flees while table(tier + m), blended between tiers
  (0x30c430), is above the ratio.
  - **No setting reproduces it.** The blend would have to equal T(t) − m for
    every tier t and m in −0.25..1.0, so its value at one tier + m would have
    to differ by source tier: at 2.0, Cautious with m = 1 needs 0.375 − 1 =
    −0.625 (never flee) and Average with m = 0 needs 0.1875. One table cannot
    hold both; and a blend's slope between tiers is the gap between two table
    values (0.1875 FNV), where T − m needs a slope of −1. Changing the
    modifier range moves the same m on both sides. Modifier 0..0 removes the
    rule's spread entirely.
  - **So F3NV.dll does it** (`fo4_runtime/fo4_condition/flee.cpp`, plugin
    version 6). This adds a DLL dependency to fleeing: without F3NV.dll 6,
    FO4's rule plays on the carried settings. Each call below was checked to
    still call its target at load (`CallsTarget`), read in Fallout4.exe
    1.11.240 with `ghidra_decompile.py --game fo4` and `x64_disasm.py`:
    - 0xed97ef `call 0x30c430` (the blended lookup; tier byte +0x6f, m +0x74,
      ratio +0x70 just before) → a stub `mov rdx, rbx` (the combat object)
      → `FleeLookup`: T(tier) from 0x30c400 (FO4's fConfidence\* table),
      minus m when T > 0. FO4's own exits before it (a child, 0xed97ba; no
      target; 0xea5df0 ≤ 0) stay.
    - FNV steps a fleeing actor one tier up (0x9a1280; FO4's 0xed94c0 is the
      same rule: tier < 4 and T < 100) when hit (0x99a6b0) and when a threat
      update finds an enemy within `fCombatFleeBoostConfidenceTargetRadius`
      512 (0x9a1060). FO4 steps up only from its flee tree's two Boost
      Confidence nodes (0xf5f6b0 builds them, after the hide and in the flee
      selector), roughly FNV's third step on reaching the flee point. So the
      two threat-update calls (0xed74bd, 0xed7692 → 0xed9500) go to
      `ThreatUpdate`: the update, then a step when hit in the last 120 s and
      the actor's combat target is within the radius; and the two calls
      recording a hit on the target's combat controller (0xc634f6, 0xcd4f84 →
      0x87a5a0, which jumps to 0xed7780 on the combat object at +0x48) go to
      `Hit`: a step first. "Fleeing" is the FNV test itself, ratio <
      T − m (FNV keeps a flee state flag; ◇ the same while FO4's tree runs
      its flee branch on the Flee Link). ◇ FNV tests every enemy of the
      group against the radius; ours only the actor's own target (controller
      +0x6c).
  - **Already FO4's, read:** the ratio starts at 100 (constructor 0xed6f80)
    and the threat update 0xed9500 sets it back to 100 unless the actor was
    hit in the last 120 s (+0x5c, written by 0xed7780 from the hit paths
    0xc63400 and 0xcd2ca0), then takes the group's strength ÷ its enemies'
    (combat group +0x88 / +0x94), as FNV. Small drift: FO4's first update
    runs at once, FNV's after a random 0..7.5 s (both 100 until hit).
  - Off until `F3NV_Combat.SetFleeRules(FleeBoostRadius)`, which
    `F3NV_NewGame.GivePerks` calls on every new game and load when
    `F4SE.GetPluginVersion("F3NV") >= 6` (`combat_feel.flee_rules`, from
    the source's setting, 512 in both exes; neither ESM sets it). Global:
    Fallout 4's own actors flee by it too.
- <a id="force-flee"></a>**A script's ForceFlee** (played 2026-12-29). Fallout 4
  has FO3/FNV's command under the same number (0x10F5), but only for the
  console: no Papyrus function flees. The two do the same (FO3 0x792c50, FO4
  0x5cf870): unless the actor is fighting, `Actor::InitiateFlee` with nobody
  named, combat mode on, the cell and the reference given, and both distances
  −1. `F3NV_Combat.ForceFlee(actor, cell, ref)` calls it. One difference: FO3
  also gives an actor already fleeing from a fight its new destination, FO4
  leaves it alone.
  - Before, the call filled an alias of a Skyrim quest (`TES4ForceFlees`) no
    Fallout 4 build had, so nothing fled.
  - In game: in the Nellis barracks both `F3NV_Combat.ForceFlee` and the
    console's `ForceFlee` make a child flee. In the class the children sit
    by day, where `GetCurrentAIPackage` answers −1, neither does.
  - 8 calls in New Vegas: Kimball at the speech (6), Private Stone when
    attacked in his cell, Lindsay at Nellis (to a marker in the barracks).
    YUP adds Martina Groesbeck, Bounties III Pierre, Master Build two
    parasites. Fallout 3 and the DLC have none.
- **Player health.** FNV: base + (Endurance + offset) × 20 + (level − 1) × 5
  (0x6436E0); FO4: base + Endurance × `fAVDHealthStartEndMult` + (level − 1)
  × (Endurance × `fHealthEnduranceMult` + `fHealthEnduranceOffset`)
  (0x1406C9E10). Written: 20, 0, 5. FNV's player record has base 100 and
  FO4's player and race PRPS 80, so the `FNV_PlayerRules` ability adds +20
  Health: 200 at Endurance 5, level 1; 345 at level 30, as FNV.
  - <a id="set-health"></a>**Setting the base: scripts take the +20 off
    (built 2026-12-09, not played; D36).** The +20 is an ability modifier,
    not part of the base, so a bare `SetValue(Health, n)` gives a maximum of
    n + 20 where FO3/FNV give n. In the healing cases of 2026-12-09
    (`zz_mechanics/13_healing`, `zz_nv_mechanics/04_healing`) the console's
    `setav health 1000` read as healing (Health 520 after `damageav health
    500`, every later check 20 over); the cases set 980 for that reason.
    Converted scripts now write and read the player's base net of the gap
    (`script_convert/player_health_fallout4.py`): `Player.SetAV Health n`
    and `ForceAV` (both `SetValue` on FO4) write n − `TES4PlayerHealthGap`;
    `GetBaseAV` and `GetPermAV` read the base + it. The import writes that
    global per plugin naming it, at the ability's Health
    (`PlayerRules.health()`, 0 when the ability carries none;
    `attach._global_form`). Only a subject that is the player by name
    (`Player`, `PlayerREF`); other actors and current-value or Mod calls are
    unchanged. The console's `setav` keeps the +20.
    - Census (every `SetAV/ForceAV/ModAV/GetBaseAV/GetPermAV Health` in both
      exports, SCPT, QUST, INFO, PACK text): on the player by name,
      Fallout3.esm `ColonelAutumnScript` (`Player.SetAV Health 1`, MQ09);
      DeadMoney `NVDLC01KitchenGasDamage` and `NVDLC01ToxicCloudTrigger`
      (`GetBaseAV Health ÷ 200`, `÷ 40`, damage read 20 short before);
      Zeta's healing arch quest (`getPermAV health`, 20 short before).
      FalloutNV.esm's `CalmHeartScript` (effect script, its own target)
      reads `GetBaseAV` + 50 and writes it back, consistent either way. No
      condition reads GetBaseActorValue Health.
    - **Why not the base.** Overriding Fallout4.esm's Player NPC_ PRPS (40,
      the race's 40 beside it) would make the base 100 for a new game only:
      FO4 keeps the player's base actor values in the save, so an existing
      save would keep 80 and, with the ability's Health gone, lose 20. A
      migration by `SetValue` on load would fix the derived Health at that
      number (a set base replaces the Endurance and level terms: the 1000
      above stayed 1000 at any Endurance). The script route changes nothing
      in a save.
- **Movement.** FNV runs at `fMoveBaseSpeed` 77 × `fMoveRunMult` 4 = 308
  (0x647D10, 0x647F00); FO4's `Player_Default_MT` at 372.98. The ability's
  SpeedMult −17.4 matches walk and run with a weapon drawn. Drift: FNV is
  10% faster holstered; FO4's weapon movement types scale too; sprint drops
  from 500 to about 413. The new-game script nudges CarryWeight when it
  adds the ability, so the speed takes.
- **Difficulty.** Nothing written: FO4's five non-Survival `fDiffMultHPByPC*`
  and `fDiffMultHPToPC*` defaults are FNV's numbers (2/1.5/1/0.75/0.5 and the
  reverse). Survival keeps FO4's.
- **V.A.T.S.** `fVATSTimeMultTargetSelect` is no longer written (D63,
  2026-12-09): it is FO4's world time in target select and the player's AP
  regen there (item 4 above), so the 0.02 written before ran target select
  at half FO4's speed and halved AP regen; Fallout4.esm's 0.04 applies. `fVATSPlayerDamageMult` FNV's 0.75 (FO4 0.1). FNV's skill reaches
  V.A.T.S. through spread; Mod VATS Hit Chance (123) multiplies by
  1 − `fWobbleToSkillConversion` × (1 − skill / 100) when the worn weapon has
  that skill's keyword: × 0.5 at skill 0, × 1 at 100. FNV's spread enters
  squared; this is linear (drift).
- **Sprint.** FO4's, with its AP drain (the user's choice).
- <a id="attack-pace"></a>**When an NPC starts a melee attack (built
  2026-12-05, run 6 times in `cg04_hall`: no change to Kendall's fight;
  [D1](fo4_found_differences.md#d1)).** FO3 and FNV
  check no cone and no cooldown before an NPC swings: within reach is
  enough. FO4 checks both (the mechanics session's melee page, on its
  branch):
  - the start cone is ATKD strike angle × `fCombatAttackStrikeAngleMult`
    (0.67, the exe's default; Fallout4.esm sets none): 23.5° for every
    HumanRace attack. `combat_feel.START_CONE` writes the setting as 12,
    180 / 15, the smallest nonzero strike angle among Fallout4.esm's races'
    698 entries (22 have 0), so every attack may start in any direction.
    Landing is untouched: FO4 tests the strike angle at mult 1.0 at
    `HitFrame` (35°), FO3 35° at any distance, FNV 35°, × 3 within 128 units;
  - each ATKD's Recovery Time is a cooldown. HumanRace's `meleeattackStart`
    has 3.0 s, `meleeAttackGun` 1.0 s, `meleeAttackPowerGun` 6.0 s; 37 of the
    races' 698 entries have one. Our creature lists and own-rig attacks write 0
    (`creature_attacks.paced`). An NPC on a race's own list (no own ATKD;
    3,350 of FalloutNV.esm's 3,666 NPC_ had no ATKR) borrows a copy of that
    race, `F3NV_<race>Paced`, with every recovery 0, through ATKR
    (`attack_races.AttackRaces`), as 1,779 Fallout4.esm NPCs borrow a race's
    attacks through ATKR alone (114 GhoulRace NPCs borrow HumanRace's).
    The copy is the whole race record, written once per plugin;
  - <a id="no-stagger"></a>a hit staggers in FO4 when clamp(weapon stagger
    + ATKD Stagger Offset + attacker race Size − victim race Size, 0, 4) is
    over 0 (0xe38100 → 0x6cbb50, [D1 plan](fo4_d1_kendall_plan.md)). FNV and
    FO3 have no hit reaction at all
    ([hit reactions](../reference/fallout_hit_reactions.md#ours)), so every
    weapon copy writes Stagger None and `paced` also writes Stagger Offset
    −7 (`creature_attacks.NO_STAGGER`: the largest weapon stagger, 4, plus
    the largest Size difference, 3), so no converted actor's hit staggers.
    A race whose only change is a stagger is copied too
    (`attack_races.needs_pacing`, in code 2026-12-08, not built). Of
    Fallout4.esm's 41 races with attacks, 13 had a recovery and were
    already copied; the other 28 are copied when an NPC attacks as one.
    Their 698 entries had offsets −1 (5), 0 (510), +1 (179, the power
    attacks), +2 (4). The player's own attacks (Fallout4.esm's Player and
    HumanRace) are not ours to change, so the player's power attacks still
    stagger.
  - <a id="bash-stagger"></a>A bash takes the same path (read in
    Fallout4.exe): HitData populate 0xe38100 calls 0x6cb910, which adds
    the weapon's stagger (form +0x2a0, or its instance data) to the
    attacker's current attack's Stagger Offset (attack data +0x34) and
    hands it to 0x6cbb50 (race Sizes, perk entry points 0x21 and 0x22,
    clamp 0–4). No bash GMST or bash-only stagger enters; the one extra is a
    stagger of 0 raised to 1 when the attacker is the player. A gun bash is
    the race's `meleeAttackGun`, so a converted NPC's bash is 0 + −7 + Size
    difference: none. Built 2026-12-09: Lucas Simms and Stockholm borrow
    `F3NV_HumanRacePaced` (all 27 entries −7, `meleeAttackGun` and
    `meleeAttackBashStart` included) and their rifles have Stagger None.
    Every NPC_ that fights is paced: FO3 1,910 of 2,002 NPC_ and FNV 3,620 of
    3,666 attack only with −7; the rest are holotape and radio speaker
    actors on plain HumanRace (80, 36) and actors on races with no attacks
    (12, 10).
  - A scripted push is not a hit. `PushActorAway` (0xd46ab0) ragdolls the
    actor, or, when it cannot be ragdolled, staggers it at
    clamp(force + 1 − Size, 0, 4) through 0xc92870. In the
    [no stagger case](../../tests/story/zz_mechanics/10_no_stagger.f4test)
    on 2026-12-09 the one stagger was FO3's own: at 10 health or less
    `StockholmScript` runs `Player.PushActorAway Stockholm 25` and kills
    him (it knocks him off his tower), which our trace logs as the player's
    push. He was that low because the case set his health before his cell
    loaded and, a leveled actor (template `LvlHunter`, Use Stats), he did
    not keep it; the case now sets health once both actors are loaded and
    checks it, and sets Aggression through `cf "Actor.SetValue"` on AVIF
    000002BC, since the console has no actor value named aggression.

  Not changed: FO4's blocking (FNV blocks about as often). Three runs with
  Defensive 0 on every style removed Kendall's blocks and recoils but not
  his losses ([D1](fo4_found_differences.md#d1)).
- <a id="attack-clips"></a>**One-handed swings play FNV's clips (built
  and run 3 times on 2026-12-05; [D1](fo4_found_differences.md#d1)).**
  `MeleeBehavior.hkx` times no attack itself: its attack clip generators
  trigger only `Idle`, `startAllowRotation` and the block window, so
  `weaponSwing`, `HitFrame`, `attackWinStart` and `attackStop` come from the
  clips' annotations alone. Vanilla's `1HM\AttackStandingA`/`B` hit at 0.5 s,
  open the next swing at 1.1 s and stop at 1.2 s of 1.8 s; FNV's
  `1hmattackleft_a`/`right_a` hit at 0.2/0.3 s and allow the next at their
  `a:` key, 0.40/0.43 s, of 1.1 s.
  - A one-handed FNV weapon on its default swings (AttackAnim 255 or 26:
    every FO3 and FNV one except the four Rippers, which spin, and FNV's
    stun baton, on AttackRight) trades `Anims1hmWeapon` for
    `FNV_Anims1hmWeapon` (`spike/melee_anims.py`). Fallout4.esm's 18
    one-handed weapons carry it in their own KWDA; no mod adds it.
  - Every HumanRaceSubGraphData entry targeting it (64) is copied into the
    gun race for the new keyword (`havok/melee_clips.py`). A third-person
    copy searches `Actors\FNV\Character\Animations\1HM` first, with its
    AnimTextData copied under the new folder list's id. PowerArmorRace's 7 entries are copied into a race of
    their own (`FNV_PowerArmorRaceSubGraphDataAdditive`).
  - Written: AttackStandingA ← `1hmattackleft_a`, AttackStandingB ←
    `1hmattackright_a`, AttackStandingPower ← `1hmattackpower`,
    AttackForwardPower ← `1hmattackforwardpower`. The moving swings
    (forward, left, right and back A/B) are still vanilla's in third person,
    since their legs walk. Each takes its vanilla clip's annotations, `HitFrame` at `Hit`
    and `attackWinStart` at `a:`, the rest scaled to FNV's length. The left
    swing gets `HitFrame` 0.20, `attackWinStart` 0.40, `attackStop` 0.71.
    FNV's `Sound:` keys are dropped.
  - In Kendall's fight (`temp/fights/fo4_clips_1–3`) `HitFrame` follows
    `weaponSwing` within 0.2 s and back-to-back swings hit 0.65 s apart
    (before: never under 1.12 s). He still swings only 2–5 times a fight,
    so the clips are not what held D1 back.
  - **Expanded to full `1hm`, `2hm` and `h2h` sets in both views
    ([#109](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/109), built in
    code, not played).** `havok/melee_clips.py` and `spike/melee_anims.py` now
    convert all three classes in both third person (71–73 clips: standing and
    directional power attacks, sprinting attack, stomp, idle,
    sneak idle, equip/unequip, block, recoil, plus upper-body strides over
    FO4's legs with the grip taken from `Idle.hkx`) and first person (11–12
    clips: attacks, standing power, sprinting, block-bash counter, idle,
    equip/fast equip, unequip, block, recoil, held run). Two-handed melee
    (`2hm`) pins FO4's left hand onto FNV's Weapon-frame left hand (turned
    180° about +Y) with two-bone arm IK. Unarmed maps bare-handed
    `UnarmedHuman` (`0xC2C27`, base builds only) to `FNV_AnimsUnarmed`, with
    slashing gauntlets (`AttackAnim 38`) and power fists (`AttackAnim 50`) on
    `FNV_AnimsUnarmed_3` / `FNV_AnimsUnarmed_5` sharing the base `H2H` folder.
    Injured folders stay ahead of ours so crippled-arm clips remain intact,
    Power Armor copies all traded melee/unarmed entries, and
    `mutant_subgraphs.py` maps traded 2HM/unarmed keywords onto
    `SuperMutantRace`. Hold viewer (third person): `WeapSwitchBlade`,
    `WeapTireIron`, `WeapPowerFist`, `WeapDeathclawGauntlet`,
    `WeapBrassKnuckles` 0 flagged; `WeapBaseballBat` 1 of 135;
    `WeapThermicLance` 12 → 2 of 135 (`right=0`). For FNV's four unarmed
    special move perks (Legion Assault 61, Ranger Takedown 62, Khan Trick
    65/66, Scribe Counter 64), `havok/melee_clips.py` writes the five FNV
    clips into unused `MeleeBehavior.hkx` slots in both views and `F3NV.dll`
    (`unarmed_moves.cpp`) swaps `hkbClipGenerator::m_animationBindingIndex`
    on `*g_player` without editing any vanilla behavior graph
    ([moves](fo4_perks.md#unarmed-moves)).
  - A swing is laid over its class's aim (`over_aim`): a bone the clip has no
    key for keeps the aim's first pose, as the old engine leaves it. In both
    games the first-person `2hmattackleft_a`, `2hmattackright_a`,
    `2hmattackpower`, `2hmattackforwardpower` and `2hmrecoil` key no fingers,
    and without this the hands opened on the shaft in every swing. It also
    gives the third-person `1hmblockidle` and `1hmrecoil` their fingers and the
    first-person one-handed block, equip and unequip their left arm.
  - <a id="travel"></a>**Travel
    ([#483](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/483), not
    played as built).** Fallout 4 carries a person by the clip's root motion
    (its reference frame) and predicts a melee approach from the same keys in
    AnimationOffsets. The clip writer leaves the frame zero, so people with our
    melee clips ran on the spot: put 150 units from the player, they stayed at
    150 and never swung with New Vegas's bat or bare fists, and closed in and
    hit with Fallout 4's bat. Vanilla's travel put into the 171 stride clips
    and the 242 offsets files that name them, as loose files, made them close
    in and swing in 4 of 4 tries. So:
    - A stride takes the vanilla clip's travel, whose legs it has
      (`rig/assets.travel_as`): `2HM\RunForward` 0 to 240 units.
    - A whole FNV pose takes FNV's own, `Bip01`'s (`rooted`, as idles do).
      Before, a forward power attack slid the body 281 units inside the clip
      while its owner stood still, and snapped back at its end.
    - First person keeps none, as vanilla's clips there have no frame.
    - Guns: strides and the vanilla clips posed on our gun (throws) take
      vanilla's (`GUN_CLIPS_VERSION` 13). People with our guns moved without
      it; their predicted movement was zero. The other gun slots travel
      nowhere in vanilla (2.6 units at most, the Flare Gun's unused bolt clip
      apart).
  - A creature's modelless gear, whose record is
    [written for scripts](fo4_weapon_routes_plan.md#creature-gear), keeps FO4's keyword.
    The four Rippers (1HM, AttackAnim 80) keep FO4's clips. Weapons whose
    AttackAnim is an attack of their own play their class's default swings:
    unarmed 68 (7 in Dead Money), 62 and 144 (2 and 5 in Old World Blues) and
    80 (1 in Lonesome Road), and the chainsaws and Thermic Lance (2HM, 80
    and 86).
  - Checked without a build, the melee stage alone on the real weapons: New
    Vegas adds 341 entries, 265 clips and 70,548 AnimationFileData lines,
    Fallout 3 341, 254 and 70,496, and every line names a file that exists.
    Against the built ledgers no id moves or goes; each game gains four
    keywords, its DLC none (they use the game's). Each game also overrides
    Fallout4.esm's `UnarmedHuman`, so everyone bare-handed fights with FNV's
    moves, FO4's own people too. (A game is a plugin without masters that
    holds the player's record: the Mod Configuration Menu has no masters
    either, and its build stopped on the clips it doesn't have.)

- <a id="healing-skills"></a>**Stimpaks scale with Medicine, FNV food with
  Survival (built 2026-12-09, not played; D36).** Code:
  `spike/healing_skills.py`, parts of `combat_perk.py`'s perk.
  - FNV (`magiccaster.cpp` 4607–4626): an item with the Medicine flag
    (ALCH ENIT 0x4) multiplies every effect by
    `fMagicMedicineSkillBase` (1) + Medicine ÷ 100 × `fMagicMedicineSkillMult`
    (2.0). A food (0x2) does the same with the Survival pair (Mult 2.0 in
    FalloutNV.esm) on every effect except actor value 54 (Rad Level). The
    caster can be any actor.
  - FO3 has the same Medicine rule (Fallout3.esm sets
    `fMagicMedicineSkillMult` 2.0). Its food is not scaled (Fallout3.exe
    0x995f06, [healing](../reference/fallout_healing.md)).
  - **Why not FO4 entry 6 (Mod Recovered Health).** Fallout4.exe calls it
    once, at 0xcc923c in the actor value regeneration-rate function, for
    Health and the owner tab only. It scales natural regeneration and
    nothing else; its only vanilla user is `DogmeatSuppressRegen`. It never
    touches an item.
  - **FO4's own route is entry 29 (Mod Spell Magnitude), as Medic and Party
    Girl use.** Tabs: owner, spell, target. There is no effect tab: tab 2 is
    the target actor (vanilla's tab 2 tests are GetDead, GetSleeping,
    IsChild, HasKeyword). Tab 1 tests `EPMagic_SpellHasKeyword` (693),
    which matches the item's own KWDA (Party Girl's `ObjectTypeAlcohol`,
    on 23 ALCH and no MGEF) and the effect's (Medic's `ChemTypeStimpack`,
    on 2 MGEF and no ALCH), so a keyword test there picks single effects.
  - Built: consumables carry `FNV_MedicineItem` / `FNV_FoodItem` by their
    ENIT flag. The player's perk gets, per scaled flag, Multiply Value base
    (left out at 1.0), then Multiply 1 + Actor Value Mult on the skill
    (`TES4Medicine`, `TES4Survival`) with mult ÷ (100 × base). FNV gets both
    entries, FO3 Medicine only. The scaling sits on the perk, so it is the
    player's alone (FNV scales any caster).
  - <a id="food-rads"></a>**Food rads stay unscaled.** The food entry's tab 1
    also requires `EPMagic_SpellHasKeyword == 0` for each keyword that only
    Rads effects carry in Fallout4.esm, taken from the FO4 effects FNV's
    Rad Level effects map to: `HC_IngestedRads` (on DamageRadiationChem
    alone) and `ChemTypeRadaway` (on RestoreRadsChem alone). `ChemEffect`
    is on 62 effects, so it is not used. FalloutNV.esm's food has 81
    DamageRadiationLevel and 1 RestoreRadiationLevel effects; no other food
    effect FO4 maps carries either keyword. A Rads effect with no keyword of
    its own is counted (`food Rads effect scaled (no keyword of its own)`).
    Before (built 2026-12-09): a tab 2 `GetIsID == 0` per rad effect, which
    tested the target actor and always passed, so a DogSteak (3 rads) gave
    9 at Survival 100 (`zz_nv_mechanics/04_healing`).
  - Hardcore need amounts are script properties, which Mod Spell Magnitude
    cannot reach: [Hardcore survival](fo4_hardcore.md#survival).
  - <a id="better-healing"></a>**Better Healing on items (built 2026-12-09,
    not played; D36).** FNV entry 12 (Mod Recovered Health) has two uses.
    Natural regeneration: FO4 entry 6, as before. Items: `magiccaster.cpp`
    4608–4620 runs entry 12 on the magnitude (after the Medicine or Survival
    scale) of each effect on actor value 16 (Health) of a Medicine (0x4) or
    food (0x2) item, when the caster is a Character. Perks using it:
    FalloutNV.esm `BetterHealing` (×1.2, no conditions) and OldWorldBlues.esm
    `NVDLC03CardiacArrestMirrorPerk` (×1.25, an owner test); Fallout 3 has
    none. Built (`perks._with_copies`, `healing_skills.item_healing`): each
    entry 12 also becomes FO4 entry 29 with FNV's function, value and owner
    tests, its spell tab (`FNV_MedicineItem` OR `FNV_FoodItem`) AND
    `FNV_HealthEffect`. That keyword is an effect keyword: Fallout4.esm's
    `RestoreHealthFood` and `RestoreHealthGeneric`, which FNV's
    `RestoreHealth` and `RestoreHealthStimpak` become, carry no keyword
    (`FortifyHealthBuff` has `ChemEffect`, on 62 effects), so the build
    overrides the Fallout4.esm effects its FNV Health effects became
    (`Effects.health`) with the keyword added, once a perk wrote it
    (`mark_health_effects`, at the combat perk's write, all items made).
    FNV's flagged items with a Health effect: 107 foods and 5 Medicine items
    (117 `RestoreHealth`, 4 `RestoreHealthStimpak` effects). A stimpak at
    Medicine 100 with Better Healing heals 30 × 3 × 1.2 = 108.
- <a id="derived-stats"></a>**Strength melee damage, Endurance poison
  resistance, armor and gun speed (built 2026-12-09, not played; D28).**
  Code: `spike/derived_stats.py`.
  - **Melee damage.** FNV adds actor value 17 (MeleeDamage) flat for weapon
    types 1, 2 and 13 (`combatformulas.cpp` 2219–2225); the derived value is
    (STR + 0) × 0.5 in both plugins. FO4 instead multiplies by
    1 + `fAVDMeleeDamageMult` (0.1) × STR. Built: `fAVDMeleeDamageMult` 0,
    and entry 35 (Mod Weapon Damage) Add Actor Value Mult Strength × 0.5 on
    a melee or thrown weapon (plus Add Value offset × mult when the offset
    is not 0).
  - <a id="melee-bonus"></a>**Melee damage bonuses**
    ([#900](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/900), not built or
    played). What gear, abilities, food and scripts add to MeleeDamage was
    dropped: Zeta's Samurai Armor +10, the Little Leaguer Cap +5 with a
    bat, Motor-Runner +10, Rex's brains +5, the Weapon Binding
    Ritual +10, 17 people and 2 outfits of Master Build. (New Vegas Bounties
    lists a Melee Buff +50 on 57 fighters as a plain actor effect, which the
    engine [never applies](fo4_perks.md#actor-abilities).)
    Fallout4.exe has a MeleeDamage of its own (0x2DE, no record), but it
    multiplies: (weapon + skill) × (1 + MeleeDamage) (0x6CA5C0), so +10 would
    be eleven times the damage. The bonus is the helper plugin's
    `TES4MeleeDamage` (0x847), which a second entry 35 adds × 1.
  - **Poison resistance.** (END + `fAVDPoisonResistEnduranceOffset` −1) ×
    `fAVDPoisonResistEnduranceMult` 5, the same in both exes. Built: the
    perk carries the ability `FNV_DerivedStats`, one PoisonResist +5 effect
    per Endurance step `GetValue Endurance >= n`, n 2–10. Rad resistance
    the same way, (END − 1) × 2 on RadResistExposure (D23,
    [sickness](../reference/fallout_chems_radiation.md#sickness-ours)).
  - **Speed (FNV only).** `gameplayformulas.cpp` FUN_00647d10: the item in
    slot 2 (UpperBody) slows by `fMoveHeavyArmorPenalty` 0.15 (BMDT general
    flag 0x80) or `fMoveMediumArmorPenalty` 0.075 (0x08). A drawn
    two-handed gun slows by `fMove2HBigPenalty` 0.1 (Handle, Launcher) or
    `fMove2HRPenalty` 0.1 (rifles). Holstered, the character moves at
    `fMoveNoWeaponMult` 1.1 × (1 − armor). Built: `FNV_BodyArmorHeavy` /
    `Medium` on body armor; the player rules' SpeedMult effects add the
    exact differences, tested with `IsWeaponOut` and `WornHasKeyword`.
    Entry 97 (Mod Drawn Weapon Weight Speed Effect) is Set 0, which turns
    off FO4's weight slowdown (Fallout4.exe 0xcb2638:
    f' = (1 − f)(1 − v ÷ 100) + f; `PowerArmorPerk` uses it the same way).
  - **Speed (FO3, built 2026-12-09, not played).** Fallout3.exe 0x6017a0
    slows every actor by the weight of everything equipped: worn items on
    each armor's enchantment, a drawn weapon by FO4's own weight rule
    (fMoveWeightMax 150), a holstered one by weight-digit keywords on the
    derived stats ability (`WeightSpeed`;
    [ours against it](../reference/fallout_player_stats.md#speed-ours)).
  - <a id="agility-speeds"></a>**Reload, draw and holster speed (FNV only**;
    [#932](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/932),
    not built or played). FalloutNV.exe plays every actor's reload (0x8c17c0)
    and its draw and holster (0x8c1940) at 1 + (Agility −
    `fAgilityReloadBase` 5) × `fAgilityReloadModifier` 0.1, times its perks of
    entry 37 or 38. Both settings are the exe's own defaults; Fallout3.exe has
    neither. Ours: `spike/weapon_speeds.py`, `equip_speed.cpp`.
    - **Reload** is Fallout4.exe's own ReloadSpeedMult (0x2D3): −0.4 at
      Agility 1 and +0.1 a point, on the ability above. Rapid Reload (×1.25)
      adds 0.25 × the same speed, +0.15 at Agility 1 to +0.375 at 10, because
      the value only adds.
    - Fallout4.exe hands an actor's graphs (1 + ReloadSpeedMult) × the weapon's
      reload speed when the value changes (0xcca5a0, anyone's) and when the
      player equips a weapon (0xcad0a0), but not when anyone else does.
      F3NV.dll hands it again to a converted actor who draws, so a second gun,
      or a person met again, reloads at the right speed.
    - **Draw and holster** have no value or entry point in Fallout 4. The draw
      and holster clips of its 151 actor behavior graphs (`[WPN][Un]Equip[Fast]`)
      all play at speed 1 with nothing bound to it. The helper plugin's
      `TES4EquipSpeedMult` (0x849, 0 is speed 1) holds the sum, Quick Draw's
      (×1.5) share included, and F3NV.dll's clip hook
      ([moves](fo4_perks.md#unarmed-moves)) writes 1 + it into the clip
      (hkbClipGenerator +0xb0) as it starts. The actor is the graph's owner
      (BShkbAnimationGraph +0x380).
  - **Crippled legs (both games, built):** the player's
    fPlayerMobility…CrippledSpeedMult 0.85 / 0.75 (`CARRIED`).
  - **Not built:** FNV NPC speed (each actor has its own SpeedMult base);
    sneak speed (×0.57 against FO4's movement types); NPC crippled legs
    (FO4 limps or knocks down instead).

## <a id="questions"></a>Open questions

Answered by the user on 2026-10-29:

- Sprint: kept, with FO4's AP cost.
- V.A.T.S.: FO4's slowed time, at a lower value.
- Survival difficulty: FO4's multipliers (this plan's default, not
  overridden).
