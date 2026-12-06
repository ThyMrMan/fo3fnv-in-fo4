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
4. **V.A.T.S. time.** FNV pauses while you pick targets; FO4 nearly freezes
   time to `fVATSTimeMultTargetSelect` (0.04). The V.A.T.S. menu reads it
   through a state table (0x2541230, invisible to the xref tool) into the
   global timer; it also sets the player's `ActionPointsRateMult`. The damage the player takes in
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
(FO4's clips), jump and camera feel, stagger in place of FNV's flinches,
the V.A.T.S. camera and kill cams, FO4's core combat AI (pathing, cover
search).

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
  - gore: `iCombatDismemberPartChance` 20 → 50, `iCombatExplodePartChance`
    0 → 75, `iMessTorsoExplodeChance` 25 → 10 (D11);
  - `fCombatPlayerLimbDamageMult` 1 → 0.5 (D12);
  - AP: `fAVDActionPointsBase` 60 → 65, `fAVDActionPointsMult` 10 → 3 (FNV)
    or 2 (FO3) (D15). FNV's `fActionPointsRestoreRate` is not carried: FO4
    reads its own differently, and its regen already matches FNV's (D28);
  - `iXPBumpBase` 75 → 150 (D18);
  - `fAVDCarryWeightBase` (FO4's name) ← `fAVDCarryWeightsBase` 150, FO4's
    exe 200 (D28);
  - falls: `fJumpFallHeightMult` 0.025, `Exponent` 1.65, `Min` 600, each on
    FO4's player setting and its `NPC` twin (FNV uses one formula for every
    actor); `fJumpHeightMin` 64 (FO4 90) (D28);
  - trespass (D50, fixed in code, not built): `iTrespassWarnings` 0 → 2 from
    FNV's `iGuardWarnings` (FNV has no trespass count: its guard package warns
    up to that count, fallback 2; 2 is also Fallout4.exe's own default, which
    Fallout4.esm zeroes) and `fAITrespassWarningTimer` 5 → 10. The mechanics
    session read both values but not how FO4 uses them, so that an owner now
    warns twice before the alarm is untested.
  - <a id="hit-barks"></a>hit barks (D71) are **not** carried: the source's
    `fCombatSpeakHitChance` and `fCombatSpeakHitThreshold` (0.01 each) need a
    timer FO4 lacks.
    - Both games bark when a hit takes more than the threshold share of max
      health, or on a roll under the chance (✔ Fallout4.exe 0xcd3d24;
      FalloutNV.exe `actor.cpp:129807`).
    - FNV then holds every hit bark, for every actor, until a shared timer
      runs out, 2–4 s at random (INI `fDialogHitSoundCooldownMin`/`Max`
      [Audio], `actor.cpp:130025`). FO4 has no such setting, and its hit
      function calls the Hit topic with no timer.
    - Measured on Officer Kendall against the radroaches (a roach bite is
      6.4 % of his health), Hit lines per fight:
      - FO4's own values: 2.1 (nine fights);
      - both carried: 5 and 4 (two fights);
      - TTW: 2, 2 and 0.
      FO4's barks also start under a second after the last one ends.
    - So the values stay FO4's until the shared timer is rebuilt.
    - The attack bark (`fCombatSpeakAttackChance`, 0.6 against 0.01) is not
    carried: its reader was found in neither exe.
  - own mines (D73, built, no case yet):
    `iProjectileMineShooterCanTrigger` 0 → 1. ✔ Fallout4.exe 0xe48440 lets
    the mine's own shooter trigger it only when the setting is above 0.
    ◇ FNV's reader was not read; the setting's name and the source plugins'
    1 are the evidence.
  These are global: Fallout 4's own content runs on them too.
- **Player health.** FNV: base + (Endurance + offset) × 20 + (level − 1) × 5
  (0x6436E0); FO4: base + Endurance × `fAVDHealthStartEndMult` + (level − 1)
  × (Endurance × `fHealthEnduranceMult` + `fHealthEnduranceOffset`)
  (0x1406C9E10). Written: 20, 0, 5. FNV's player record has base 100 and
  FO4's player and race PRPS 80, so the `FNV_PlayerRules` ability adds +20
  Health: 200 at Endurance 5, level 1; 345 at level 30, as FNV.
- **Movement.** FNV runs at `fMoveBaseSpeed` 77 × `fMoveRunMult` 4 = 308
  (0x647D10, 0x647F00); FO4's `Player_Default_MT` at 372.98. The ability's
  SpeedMult −17.4 matches walk and run with a weapon drawn. Drift: FNV is
  10% faster holstered; FO4's weapon movement types scale too; sprint drops
  from 500 to about 413. The new-game script nudges CarryWeight when it
  adds the ability, so the speed takes.
- **Difficulty.** Nothing written: FO4's five non-Survival `fDiffMultHPByPC*`
  and `fDiffMultHPToPC*` defaults are FNV's numbers (2/1.5/1/0.75/0.5 and the
  reverse). Survival keeps FO4's.
- **V.A.T.S.** `fVATSTimeMultTargetSelect` 0.02 (Fallout4.esm 0.04; FNV
  pauses): target select runs world time at half FO4's rate, nearer FNV's
  pause; `fVATSPlayerDamageMult` FNV's 0.75 (FO4 0.1). FNV's skill reaches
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
    The copy is the whole race record, written once per plugin.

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
    AnimTextData copied under the new folder list's id. First person keeps
    vanilla's folders. PowerArmorRace's 7 entries are copied into a race of
    their own (`FNV_PowerArmorRaceSubGraphDataAdditive`).
  - Written: AttackStandingA ← `1hmattackleft_a`, AttackStandingB ←
    `1hmattackright_a`, AttackStandingPower ← `1hmattackpower`,
    AttackForwardPower ← `1hmattackforwardpower`. The moving swings
    (forward, left, right and back A/B) stay vanilla's, since their legs
    walk. Each takes its vanilla clip's annotations, `HitFrame` at `Hit`
    and `attackWinStart` at `a:`, the rest scaled to FNV's length. The left
    swing gets `HitFrame` 0.20, `attackWinStart` 0.40, `attackStop` 0.71.
    FNV's `Sound:` keys are dropped.
  - In Kendall's fight (`temp/fights/fo4_clips_1–3`) `HitFrame` follows
    `weaponSwing` within 0.2 s and back-to-back swings hit 0.65 s apart
    (before: never under 1.12 s). He still swings only 2–5 times a fight,
    so the clips are not what held D1 back.

## <a id="questions"></a>Open questions

Answered by the user on 2026-10-29:

- Sprint: kept, with FO4's AP cost.
- V.A.T.S.: FO4's slowed time, at a lower value.
- Survival difficulty: FO4's multipliers (this plan's default, not
  overridden).
