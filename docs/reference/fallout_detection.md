# Sneak and detection: Fallout 3 / New Vegas against Fallout 4

How each engine decides that one actor detects another, what detection
starts (combat, warnings, sneak attacks, comments), and what reads it
(conditions, the sneak meter). Each rule has its source and what our
converter does (`fo4_import/`).

**Marks.** ✔ read in code or data. ◇ inferred. Addresses as in
[fallout_melee_combat.md](fallout_melee_combat.md): `FalloutNV.exe`
1.4.0.525 (`references/fnv_decomp`, paths below under its `src/`),
`Fallout4.exe` 1.11.240. Settings are written **plugin value (exe
default)** where the master's GMST overrides the default; FalloutNV.esm and
Fallout3.esm override the same ones.

## Fallout 3 and New Vegas

### The loop

| Rule | Source | Mark |
|---|---|---|
| Only high-process actors detect. Each run tests the player first, then every actor in the high-process list. | `HighProcess::RunDetection` 0x8e40d0 (`fallout/ai/highprocess.cpp:2323`) | ✔ |
| Nothing runs during a fade, for a disabled or ghost actor, or one 8192 units or more from the player. | same | ✔ |
| Runs every fDetectionTimerSetting **0.3 s** (plus the elapsed time out of combat). The decomp misnames the timer: field +0x2F8 (`m_fSocialTalkDelay`) counts down by the frame time (0x8e40a0, named `ResetDetectionState`) and `RunDetection` resets it to setting 922, which `fnv_names --setting` resolves to fDetectionTimerSetting 0.3 (no plugin sets it; Fallout3.exe's default is also 0.3). | 0x8e40a0, `highprocess.cpp:3057–3066` | ✔ |
| In combat, enemies go through the combat detection lists instead; the player is checked on 2 of every 12 runs (a 12-slot table at 0x11a3780). | `EvaluateCombatDetectionLists` 0x9031b0, 0x8ffe10 | ✔ code; ◇ the table's meaning |
| Targets beyond fSneakMaxDistance **2500 (1500)** are skipped; outdoors the limit doubles (a hard-coded 2.0). Within 2 units: score 100. | `RunDetection` | ✔ |
| Each detector keeps a record per target: level enum (`LOST 0, UNSEEN 1, NOTICED 2, SEEN 3`), score, last-seen position and time, line of sight. Only 0 and 3 are ever written (3 when the score > fSneakSeenMin 0); the record against the player is made with 0. The GECK wiki's GetDetectionLevel page saw only 0 and 3. | `processlists_actor_enums.h:360`, `FindDetectionRecord`, `GetDetectionLevelAgainstActor` | ✔ |
| No decay: the score is recomputed each run; thresholds fSneakSeenMin 0, fSneakNoticedMin −20, fSneakLostMin −20, fSneakUnseenMin 0. | | ✔ |

### The score

`Actor::GetDetectionLevelAgainstActor` 0x8a0d10 (`fallout/ai/actor.cpp:120963`)
gathers the inputs and calls 0x642ed0 (`fallout_shared/aiformulas.cpp:726`,
misnamed `ComputeDamageResult`) ✔ structure; setting names recovered from
the exe's `.rdata`:

```
R     = fSneakMaxDistance × (detector outdoors ? fSneakExteriorDistanceMult 2 : 1)
g     = max((R − d) / R, 0) ^ fSneakDistanceAttenuationExponent 2
gS    = line of sight (or an ambusher that sees) ? g : g × fSneakSoundLosMult 0.1 (0.25)
move  = moving × (fSneakBootWeightBase 12 (14) + fSneakBootWeightMult 0.5 (1.0) × body armor weight)
        × (running ? fSneakRunningMult 1.5 (2.0) : 1)
sound = max(gS × fSneakSoundsMult 1.6 × (int(fSneakActionMult 2 (1)) × noise + move), 0)
sight = max(in view cone and LOS and not invisible × g
            × (1 + moving × fSneakLightMoveMult 0.01 + running × fSneakLightRunMult 0.2)
            × (fDetectionSneakLightMod 0 + target light, at most 100) × fSneakLightMult 1.4 × size term, 0)
perc  = (fSneakPerceptionSkillMin 10 + (Max 90 − 10) × Perception / 10)
        × (1 + alerted × fSneakAlertMod 0.2 + sleeping × fSneakSleepBonus −0.2
             + other combat target × fSneakCombatMod −0.4 + ambush mod)
Seff  = Sneak + iSneakLevelBonus 5 × (target level − detector level)
        + max(iSneakStartBonus 50 − target level × iSneakStartBonusLevelPenatly 10, 0) − armor penalty
skill = fSneakSkillMult 0.5 × (perc × g − sneaking × Seff)
score = fSneakBaseValue −35 (−25) + sound + sight + skill
```

- View cone fDetectionViewCone **190°**; line of sight `Actor::LineOfSight`
  0x88b880 ✔.
- Invisible = Invisibility or Chameleon actor value > 0 (Stealth Boy);
  sight × fSneakStealthBoyMult 0 (no plugin sets it; 0 is FO3's and FO4's exe
  default, FNV's is built at runtime and unread ◇). FO4 instead scales by
  the value: full hiding only at 100 ([stealth field](fallout_stealth_field.md)). Night Eye: light × fDetectionNightEyeBonus
  3, cap 100 ✔.
- Armor penalty iHeavyArmorStealthPenalty 20 / iMediumArmorStealthPenalty 10 ✔.
- Perk entry 69 Has Improved Detection: distance × fImprovedDetectModifier
  0.25, forced line of sight, ignores Stealth Boy and sneaking; entry 31
  Ignore Running During Detection ✔.
- A player teammate uses the higher of its own and the player's Sneak ✔.
- Size term: n = floor(height / fDetectionLargeActorThreshold 135); ×(1 +
  (n−1) × fDetectionLargeActorSizeMult 1) when n > 1 ✔ code, ◇ whose height.
- `noise` (target `FUN_00472380`) is not identified ◇.
- **Fallout 3:** Fallout3.exe has no `iSneakLevelBonus`, `iSneakStartBonus`,
  armor-penalty or `fImprovedDetectModifier` strings, and its perk list no
  entry 69: FO3's score lacks those terms ✔ (Fallout3.exe 0x57e300 takes the target's raw Sneak AV 0x2A from 0x7db449, applies perk entry 31 twice; none of the level, start-bonus, armor-penalty or Improved Detection settings exist in the exe; no teammate "higher Sneak" either);
  the shared settings have the same values ✔.

**Detection events** (gunfire, `CreateDetectionEvent`) score by a second
formula (0x642bc0): base + sound level term + sight term, no Perception or
Sneak. It runs only when the normal score is at or below 0 and the detector
is hostile, and can raise the score only to −19: noticed, never seen ✔.

### What detection starts

| Rule | Source | Mark |
|---|---|---|
| A newly detected target with score > fSneakNoticedMin (−20), or > 0 under the package flag No Combat Alert (bit 27): if the detector is hostile to it (`IsHostileToActor`), it goes on the combat list. | `HighProcess::ActorEntity` 0x8ff350 | ✔ |
| Aggression 0 and the target hostile: the detector may avoid or flee by combat rating against Confidence. | 0x8ff350, `EvaluateDetection` 0x8f5480 | ✔ code; ◇ the ratio's direction |
| Aggro Radius Behavior on, radius > 0, a neutral or enemy target within it, score > 0, and the package allowing it: the target goes on the aggro-warn list. | 0x8ff350 | ✔ code; ◇ meanings |
| Census, aggro radius on: FNV 10 of 3,816 NPC_ and 398 of 1,578 CREA; FO3 81 of 1,647 NPC_ and 120 of 533 CREA. | the exports | ✔ |
| Sneak attack: the attacker sneaks and the target's stored score for it is ≤ 0 → crit chance × fCombatSneakAttackBonusMult 3, melee damage × fCombatDamageBonusMeleeSneakingMult 5. | 0x9b7060 (`hitdata.cpp:611`), 0x9b73d0 | ✔ |
| Sneak meter: Danger in combat (Caution when a second flag is set), Caution on another flag, Detected when the highest detection score of anyone against the player is > 0, else Hidden. | `HUDMainMenu::UpdateSneak` 0x7732d0, `GetHighestDetectionValue` 0x973710 | ✔ code; ◇ the flags' meanings |

### What reads detection

| Rule | Source | Mark |
|---|---|---|
| `GetDetected` returns 1 when the stored score is > 0 (no recompute). | 0x59d6e0 (`tesconditionfunctions.cpp:7119`) | ✔ |
| `GetDetectionLevel` returns the record's enum byte, 0 without a record: in practice 0 or 3. | 0x5a1ee0 | ✔ |
| Player-action comments pick only actors whose score against the player is > 0, not in combat, alive; search radius 350, growing by 200 to 1000. | `StartActorDialogue` 0x977cb0 | ✔ |
| The player scores every NPC too; at or above fPlayerDetectActorValue −30 (−35) the NPC joins the player's perceived list. | 0x8c84c0 | ✔; ◇ that the compass uses it |
| Greetings | read in [dialogue start](fallout_dialogue_start.md): FNV also needs detection | — |
| Find/Wander/Search/Alarm packages | not read yet | — |

## Fallout 4

Settings: exe default / **Fallout4.esm** value where it differs.

### The loop

| Rule | Source | Mark |
|---|---|---|
| Each actor's AI update schedules its next detection pass at a random interval between fDetectionUpdateTimeMin **1 s** and Max **2 s** (2.5–5 s when a global "complex" flag at 0x32dd0fc is set). The pass (0xd0c6b0) runs when the interval has passed and a per-frame budget allows it (0x6febd0: a count below a limit, both in the object at 0x3217490), so a shorter interval cannot run more passes a frame than that limit. Both pairs are game settings (no INI section), read only here. | 0xd129a5–0xd12a2a | ✔; ◇ the flag |
| Two channels per target, **visual and sound**, each an int16 (ceil of the score; 0 stored as −1; −1000 without an entry). Detected = either channel ≥ 1. Entries unrefreshed for fDetectionStateExpireTime 30 s are dropped. | 0xc97060, 0xc97190, 0xc98979, 0xd28f4d | ✔ |
| Range = fSneakMaxDistance **4096** × fSneakExteriorDistanceMult 1.25 outdoors × fSneakTargetObservedDistanceMult 1.25 for the group's observed target × fSneakFlyingDistanceMult 3 for fliers × detection size (0.5/1/1.5/2, above 1 only) × fDetectionCombatNonTargetDistanceMult 0.75 for an in-combat detector's non-target. Distance counts height at fDetectionDistanceHeightMult 0.25. | 0x6c8350, 0xcc0254, 0xcc0379 | ✔ |
| Sneak meter: out of combat, DETECTED when anyone's level on the player is > 0, else HIDDEN; in combat, DANGER while a combat group knows where the player is, CAUTION once every group has lost the player for fCombatDetectionLostTimeLimit 10 s. | 0xd70034–0xd7020d, 0xed2ca0 | ✔ |

### The score

Functions 0x6c8770 (sight and sound), 0x6c8580 (detection events), data
filler 0xcc00c0 ✔.

```
DM    = (fSneakPerceptionSkillMin 10 + (Max 90 − 10) × Perception × 0.1)
        × (1 + fSneakAlertMod 0 + sleeping × fSneakSleepMod 0
             + in combat, other target × fSneakCombatMod −0.4 + ambusher × fSneakAmbushTargetMod 0.5)
S     = sneaking ? fSneakAgilitySkillMin 0 + (fSneakAgilitySkillMax **50** − Min) × Agility × 0.1 + Sneak AV : 0
        (= 5 × Agility + Sneak AV; the Sneak AV is what perks change)
a     = max(0, (R − d) / R) ^ fSneakDistanceAttenuationExponent 2
LT    = min(light × (NightEye ? 3 : 1), iLightLevelMax 300 → **150**)
        × (outdoors ? fSneakLightExteriorMult 0.5 : fSneakLightMult 0.33) + fDetectionSneakLightMod 15
M     = 1 + moving × fSneakLightMoveMult 0.2 + running × fSneakLightRunMult 0.4
visual = fSneakVisualBaseValue −20 + M × a × LT × (100 − Blindness)% × size × (Invisibility ≥ 100 ? 0 : 1)
        + 0.5 × a × DM − 0.5 × S × max(0, (LMax − light) / LMax)       [needs LOS and the 190° cone]
s     = max(0, (R − d) / R)² × (no LOS ? fSneakSoundLosMult 0.3 → **0.4** : 1)
W     = moving (speed ≥ 5) ? (fSneakEquippedWeightBase 12 + 0.5 × equipped weight) × MovementNoiseMult
        × (running ? fSneakRunningMult 2 : 1) : 0
N     = max(0, (s × DM − S) × fSneakSkillMovementMult 0.25 + W) + action noise × fSneakActionMult 1
sound = fSneakSoundBaseValue −20 + fSneakSoundsMult 1 × s × N × (100 − Deafness)%
```

- Close range: with no Stealth Boy, a visual score under fSneakVisualMinValue
  25 rises toward 25 between 300 and 150 units, inside 45° ✔.
- The visual range shrinks with partial invisibility, objects in between
  (0.4 − 0.15 per extra, at least 0.15, up to 3), cover × 0.5, and × 0.33 /
  0.5 beyond 30° / 45° off the view axis ✔.
- Action noise is the target's last action's sound level (iSoundLevel
  Silent 10, Quiet 25, Normal 50, Loud 100, VeryLoud 200) ◇.
- Detection events reach fDetectEventDistancePlayer 2048 / NPC 512 (×2 when
  VeryLoud), light fixed at 100 ✔.
- fSneakNoticedMin, fSneakNoticeMin and fPlayerDetectActorValue have no
  readers ✔.

### What detection starts and what reads it

| Rule | Source | Mark |
|---|---|---|
| ShouldAttack (0xc7b260) reads the Aggression AV; `GetShouldAttack` returns 100 or 0, asking the combat manager when the target is already in a combat group. | 0xc7b260, eval 0x59d820 | ✔ (the per-aggression rule is on the Hostile on detection row below); ◇ the hand-off from a detection to combat |
| AIDT: Aggression, Confidence, Energy, Morality, Mood, Assistance, then Aggro Radius Behavior and three radii (Warn, Warn/Attack, Attack). fAggroRadiusViolatedAttackRadiusMult 0.67. | xEdit `wbDefinitionsFO4.pas:6214` | ✔ |
| In combat a lost target is tracked by stealth points (fCombatStealthPoint*; ESM raises the regen rates). | settings | ◇ logic not read |
| `GetDetected` returns 1 when the cached visual or sound level is > 0 (no recompute). | eval 0x59ba80 → 0xc97190 | ✔ |
| **There is no `GetDetectionLevel`.** `GetLineOfSight`, `IsSneaking`, Papyrus `IsDetectedBy` and `HasDetectionLOS` exist. | command table, xEdit | ✔ |
| **A greeting needs detection**: the player within fAIMinGreetingDistance 150 → **175**, the NPC's level on the player > 0, a check 0xc96fa0 (line of sight ◇), the NPC not asleep; fAIGreetingTimer 20 → **15**. | 0xd11495 | ✔ |
| `GetAlarmed` is 1 while the current package's procedure type is 0x15. | eval 0x59cd90 | ✔ |
| Force greet packages | not read | — |

## <a id="ours"></a>Side by side, and what we convert

The settings both engines read at the same place in the score are carried
from the source game (`sneak_skill.DETECTION`, written by
`combat_feel.CARRIED`; values from FalloutNV.exe and the master, the same in
Fallout3.esm and FalloutNV.esm). Each FO4 reader below was found with
`skyrim_xref.py --setting-xref`: all sit in the detection functions
0x6c8350, 0x6c8580, 0x6c8770 and the scheduler 0xd12a01 ✔.

| Setting (FO4) | Source | FNV / FO3 | FO4 | Where both read it |
|---|---|---|---|---|
| fDetectionUpdateTimeMin, Max | fDetectionTimerSetting | 0.3, 0.3 | 1, 2 (exe) | the wait between passes |
| fSneakMaxDistance | same | 2500 | 4096 | R |
| fSneakExteriorDistanceMult | same | 2 | 1.25 | R outdoors |
| fSneakSoundLosMult | same | 0.1 | 0.4 | sound without line of sight |
| fSneakRunningMult | same | 1.5 | 2 | movement noise while running |
| fSneakLightMoveMult, LightRunMult | same | 0.01, 0.2 | 0.2, 0.4 (exe) | 1 + moving × a + running × b on the light term |
| fSneakLightMult, fSneakLightExteriorMult | fSneakLightMult | 1.4 | 0.33, 0.5 | the light level's factor |
| fDetectionSneakLightMod | same | 0 | 15 | light added in the dark |
| iLightLevelMax | a literal | 100 | 150 | the light level's cap |
| iLightLevelInteriorMod | none | 0 | 25 | ambient light taken off indoors |

Not carried, because the two formulas differ around them: the base values
(−35 against −20 per channel; FNV puts a hostile target on the combat list
from −20 up, so FO4's base is the nearer one for starting a fight), movement
noise's weight base (FNV boot weight, FO4 equipped weight) and the action
noise.

### <a id="light"></a>The light level

| Rule | Source | Mark |
|---|---|---|
| **Fallout 3:** 100 × (the point lights' luminance at the actor's upper body + indoors the cell's ambient and directional light, outdoors the sun's), **clamped to 0..100** (0xf3cd04). The brightest of red, green and blue counts. | Fallout3.exe 0x8857d0, stored by `HighProcess` slot 0x72c, read by the detection function 0x7db0e0 | ✔; ◇ for New Vegas (same setter and getter in the decomp, its update function not found) |
| **Fallout 4:** 100 × (the point lights' luminance + ambient + the directional light + recent muzzle flash), less `min(ambient × 100, iLightLevelInteriorMod 50 → 25)` indoors or iLightLevelExteriorMod 0 outdoors; at least 0, capped at iLightLevelMax where it is used. The average of red, green and blue counts. | 0xd38920, 0x21bbc60, stored by 0xd0c190 | ✔ |

With the five settings above FO4's light term is FNV's: level (at most 100)
× 1.4. A dark room now hides the player fully and a lit one shows them far
more than under FO4's × 0.33. What stays different: FO4 takes the sneaker's
skill off only as far as it is dark, 0.5 × S × (cap − light) / cap, where
FNV takes it off at any light, so a good sneaker is easier to see in full
light than in FNV. No setting changes that. FO4 also uses the factor in its
`GetLightLevel`, which one vanilla record reads: `PlayerPerk`'s shadow armor
entry (level < 50), so that armor works below light 36, in and out of doors,
instead of at any light indoors and below 100 outdoors. How bright our converted lights are in FO4's units is ◇.

| Rule | FO3 / FNV | Fallout 4 | Ours |
|---|---|---|---|
| How often | every 0.3 s | every 1–2 s | the source's 0.3 s (within FO4's per-frame budget) |
| Range | 2500 (×2 outdoors: 5000) | 4096 (×1.25 outdoors: 5120) | the source's, times FO4's own extra terms (observed target, fliers, size, in-combat non-target) |
| Result | one score; noticed > −20, seen > 0; only 0 or 3 stored | visual and sound channels; detected at ≥ 1 on either | FO4's |
| Sneaker's side | Sneak skill (+ level and new-player bonuses, armor penalty in FNV) | 5 × Agility + Sneak AV | FNV's skills are helper-plugin actor values (`spike/character.py`); FNV's `Sneak` maps to helper AV 0x81B (`script_convert/constants.py` `FALLOUT4_HELPER_AVS`). FO4's Sneak AV is the formless **0x37F** (index 0xC3 + 0x2BC, 0x6fd272), read at 0xcc087b with perk entry 0x39 at 0xcc08b1; no Fallout4.esm record or field touches it and we write none, so the player sneaks on 5 × Agility plus FO4 perks ✔ |
| Detector's side | Perception lerp 10–90 | same lerp, same values | — |
| Light | × fSneakLightMult 1.4, [level](#light) at most 100 | × 0.5 out / 0.33 in, + 15, cap 150, indoor ambient − 25 | the source's |
| Movement noise | boot weight 12 + 0.5 × body armor weight; running × 1.5 (master values) | 12 + 0.5 × equipped weight; running × 2 | FO4's weight term, the source's running × 1.5 |
| Hostile on detection | combat list when noticed (> −20) and hostile | `ShouldAttack` (0xc7b260): reaction Neutral 0 / Enemy 1 / Ally 2 / Friend 3; Unaggressive attacks an Enemy only when a target flag (+0x43c bit 15 ◇ meaning) is set, Aggressive an Enemy, Very Aggressive an Enemy or Neutral; once hostile, anyone not Ally or Friend; teammates and commanded actors judge through their leader; guards check the player's crime; perk entry 7 can override; result cached ✔ code (◇ Frenzied is handled elsewhere) | Aggression, Confidence, Assistance, Aggro Radius from AIDT (`actor_data`, `aidt_tiers`, `aggro_radius`) |
| `GetDetectionLevel` | 0 or 3 | absent | `IsDetectedBy × 3` (`script_convert/command_rows.py:990`) |
| `GetDetected` | score > 0 | either channel > 0 | `IsDetectedBy`; the sneak-attack perk tests `GetDetected` (`sneak_attacks.sneaking`) |
| Sneak attack | sneaking and score ≤ 0: crit × 3, melee × 5 | FO4's own sneak multipliers | FNV's values on Mod Sneak Attack Mult (`sneak_attacks`) |
| Companions | FNV: never detected while the player sneaks and neither is in combat | detected like anyone | New Vegas companions hidden by `F3NV.dll` ([companion rules](fallout_followers.md#companion-rules)) |
| Greeting | needs detection too: detected, player not sneaking, within 150 ✔ ([dialogue start](fallout_dialogue_start.md)) | needs the NPC to detect the player | the force greet template tests the trigger (`greet_template`) |

## Summary for the run session

- FO4 rechecks detection every 1–2 s, FNV every 0.3 s. **Carried** (D70):
  our plugins set FO4's interval to 0.3 s, and the range, unseen-sound and
  movement settings to the source's ([what we convert](#ours));
  `zz_mechanics/15_detection.f4test` checks the values in game. The timing
  itself is not measured: the story harness polls once a second.
- FO4 lets the player sneak on Agility (5 per point) and the Sneak AV; FNV
  on the Sneak skill. Our Sneak skill feeds nothing in FO4's detection: a
  low-Agility FO3 character with high Sneak is easier to spot than in TTW.
- FO4 needs the NPC to detect the player before a greeting (0xd11495), and
  so does FNV (detected, player not sneaking, within 150; read in
  [dialogue start](fallout_dialogue_start.md)): no gap.
- Light counts far less in FO4 indoors (× 0.33 + 15, cap 150) than in FNV
  (× 1.4). **Carried** (2026-12-13, [light](#light)): dark rooms hide the
  player and lit ones show them as in FNV.
- `GetDetectionLevel` conditions and scripts become 0 or 3 from
  `IsDetectedBy`, which matches FNV's only two stored values.
- Unread on both sides: FNV's force greet in part, Find/Search/
  Alarm packages, and the hand-off from detection to combat in FO4.
