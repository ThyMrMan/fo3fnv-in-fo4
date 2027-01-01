# Carry weight, movement, falling and SPECIAL-derived values: Fallout 3 / New Vegas against Fallout 4

The player values the engine computes from SPECIAL and gear: carry weight,
walk and run speed and what slows them, jumping and fall damage, poison
resistance, starting skills, melee and unarmed damage. The AP pool is in
[fallout_vats.md](fallout_vats.md), Health per level in
[fallout_leveling.md](fallout_leveling.md), Rad Resistance in
[fallout_chems_radiation.md](fallout_chems_radiation.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**. FO3's plugin values match FNV's
below; Fallout3.exe 1.7.0.4 was read only where a row cites it.

| Value | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| **Carry weight** | **150 + 10 × STR** (`aiformulas.cpp:301`) ✔ | **200** + 10 × STR ✔ | **FO4's: +50** (nothing writes fAVDCarryWeightBase) |
| Overencumbered | cannot run; no fast travel ◇ | the same strings; **no AP drain** unless perk entry 0x83 (Strong Back) lets an overencumbered actor run, then AP drains at the sprint rate (power armor: the battery) (`UpdateSprinting` 0xcb1560) ✔ (◇ 0xc710a0 is the overencumbered test) | Engine's |
| Run speed | SpeedMult ÷ 100 × fMoveBaseSpeed **77 (85)** × legs × fMoveRunMult 4 = 308 (FNV 0x647f00 → 0x647d10; FO3 0x6016d0 → 0x6017a0) ✔ | movement type (`Player_Default_MT` run 373) | SpeedMult −17.4 so the run is 308 (`combat_feel.PlayerRules`) |
| Speed penalties | **The games differ** ([movement speed](#movement-speed)) ✔. **FNV**: body armor by its weight flag, heavy **−15 % (−20 %)**, medium **−7.5 % (−10 %)**; no power armor term (13 FalloutNV.esm power armors are flagged Heavy, 4 Medium); drawn two-handed gun −10 % (energy rifles and two-handed melee none); holstered × 1.1. **FO3**: no armor class or gun type: the **weight of everything equipped** (worn items and the weapon, capped at 150) slows by 0.4 × w ÷ 150 drawn, 0.3 × w ÷ 150 holstered (holstered also × 1.1). Both: crippled legs × 0.85 / 0.75, **NPCs too**; sneaking **× 0.57 (0.6)** | **weapon weight**: × (0.6 + 0.4 × (1 − min(w, 60) ÷ 60)), w = equipped weapons' weight, perk entry 97 (0xcb25f0 → 0x6cdbd0, which reads fMoveWeightMin 0, fMoveWeightMax **60 (150)**, fMoveWeightFactorSpeedPercentageMin **0.6 (0.5)** ✔; the fMoveEncumEffect formula 0x6cdb40 is dead); no armor rule; power armor its own movement type (run 311.7 vs 373, −16 %); crippled legs, player only: fPlayerMobilityOneLegCrippledSpeedMult **0.5**, fPlayerMobilityBothLegsCrippledSpeedMult **0.4** (exe; Fallout4.esm sets neither; 0xddc9a0) ✔; sneaking by movement type (0xca5c90: the graph's `iState` name, else the race's sneak MOVT, else default object DMSN = `NPC_Sneaking`, run 205 / walk 90): **run × 0.55, walk × 0.97** ✔ data (◇ the player lands on `NPC_Sneaking`; `NPC_SneakingScreenspace_MT` would give run × 0.60); sprint × 1.3 ✔ | **FNV**: the player's armor, gun and holster terms (`derived_stats.speed_pairs`, entry 97 off), right against the exe. **FO3**: equipped weight for every actor (`derived_stats.WeightSpeed`: armor enchantments, FO4's weapon rule at fMoveWeightMax 150, holstered weapon by weight keywords). Both: the player's legs 0.85 / 0.75. Neither game: sneak × 0.57, NPC legs; FNV NPCs |
| Agility | no run speed term ✔. **FNV**: reload, draw and holster at 1 + (AGI − 5) × 0.1 (0x8c17c0, 0x8c1940) ✔; FO3 has no such rule | — | **FNV's** ([Agility](../fork/fo4_combat_feel.md#agility-speeds)) |
| **Fall damage** | **0.025 × (h − 600)^1.65**; the player's legs lose 0.5 × that on a roll; teammates take none (`ApplyFallDamage` 0x8a62b0, `actor.cpp:69684`) ✔; FO3 the same formula (plugin 600 / 1.65), but **teammates take it** (Fallout3.exe 0x7e8960, no teammate gate) ✔ | player **0.1 × (h − 600)^1.45**; NPCs 0.1 × (h − 450)^1.65 ✔ | FO4's |
| Jump | fJumpHeightMin 64 (exe) | 90 | FO4's |
| Poison resistance | (END − 1) × 5 (`blk_00640000_od.cpp:3567`) ✔ | not derived: the actor value table gives PoisonResist no derivation function (0x6f9e9f) ✔ | **None** |
| Starting skills | 2 + 2 × governing stat + ceil(Luck ÷ 2) ◇ rounding; tag +15 (`aiformulas.cpp:937`) | — | `F3NV_CharacterRules.SetSkillBases` (base and tag from the settings, 2× and Luck ÷ 2 fixed) |
| Melee damage | **+ STR × 0.5** flat (offset 0 (−6)) (`aiformulas.cpp:327`) ✔ | × (1 + fAVDMeleeDamageMult **0.1 (0.01)** × STR) (MeleeDamage AV 0x6c9a00, applied in 0x6ca5c0 to melee and gun bashes) ✔ | FO4's |
| Unarmed damage | 0.5 + 0.05 × Unarmed skill (`blk_00640000_od.cpp:1297`) ✔ | fAVDUnarmedDamageMult 0 | NPCs by `actor_data.fist_damage`; no player path found |

Fall damage at 200 units over the threshold: FNV 157, FO4 217; at 1,000
over, both about 2,230.

## <a id="movement-speed"></a>Movement speed in Fallout 3 and New Vegas

One function gives every actor's walk speed, the player's and NPCs' alike;
the run is that × fMoveRunMult. Its callers are `Actor` methods (FO3 walk
0x7d0630, run 0x7d0520, each in three actor vtables 0xf8895c, 0xf8a3f0,
0xf93da0; FNV walk 0x885a50, `actor.cpp:21761`) ✔. Each passes the
actor, sneaking (FO3: movement flag 0x400 set and 0x800 clear, ◇ sneak and
swim), **not** `IsWeaponOut` (process vtable +0x450 FO3, +0x454 FNV),
`IsCharacter` (actor +0x218: humanoids, not creatures) and actor +0x358
(◇ IsOverencumbered: JIP's FNV name; FO3 0x7e3e70 tests it before the
"carrying too much" message). An NPC in combat is then × its combat
controller's +0xd8 (walk; FO3 run +0xdc) ◇ what sets it.

**Fallout 3**, `0x6017a0` (fMoveOneCrippledLegSpeedMult read at 0x601806:
this is the speed function ✔):

```
w     = min(equipped weight, fMoveWeightMax)
legs  = 1, fMoveOneCrippledLegSpeedMult (one leg), fMoveTwoCrippledLegsSpeedMult (both)
        (a leg counts when Left/RightMobilityCondition <= 0, 0x5bf010);
        1 when IgnoreCrippledLimbs (AV 0x48) and not +0x358
speed = SpeedMult x 0.01 x fMoveBaseSpeed x legs
effect = fMoveEncumEffect
if IsCharacter and holstered: speed x= fMoveNoWeaponMult; effect = fMoveEncumEffectNoWea
speed x= 1 - (fMoveWeightMin + w) / (fMoveWeightMax - fMoveWeightMin) x effect
if sneaking: speed x= fMoveSneakMult
max(speed, 0)
```

The equipped weight (0x621b70, cached through actor +0x310/+0x30c) sums
weight × count over the inventory entries with a worn extra (0x5d3e00:
ExtraWorn or WornLeft): every worn item in every slot, and the equipped
weapon, which counts once; ammo (type 0x29) is skipped ✔. A worn item
counts its whole stack ◇ (0x623fc0 returns the entry count). This is
**not** the carried load: what overencumbrance does lies outside this
function. A flying creature uses 0x601660: (1 − fMoveEncumEffect × w) ×
(fMoveMinFlySpeed + (fMoveMaxFlySpeed − Min) × SpeedMult ÷ 100) ✔.

**New Vegas**, `0x647d10` (`gameplayformulas.cpp:244`): the same
function with the weight term replaced by armor class and gun type ✔.

```
mult  = fMoveHeavyArmorPenalty if the UpperBody item has BMDT flag 0x80,
        else fMoveMediumArmorPenalty if 0x08          (GetArmorType, tesobjectarmo.cpp:19)
      + if drawn and the gun is two-handed (0x646cb0: types 2, 5, 6, 8, 9):
          Handle or Launcher (8, 9): fMove2HBigPenalty; rifles (5, 6): fMove2HRPenalty;
          two-handed melee (2): nothing
speed = SpeedMult x 0.01 ◇ x fMoveBaseSpeed x legs      (legs as in FO3)
if IsCharacter and holstered: speed x= fMoveNoWeaponMult
speed x= 1 - mult
if sneaking: speed x= fMoveSneakMult
```

The decompile prints the SpeedMult factor as 1.1; FO3's is the double
0.01 at 0xf50f30, and FNV's run of 308 needs 0.01 ◇. There is no weight
term and no power armor term. The armor is the equipped item in slot 2
(UpperBody, `actor.cpp:21786`). Energy rifles (type 7) are not two-handed
here.

| Setting | FO3 exe / Fallout3.esm | FNV exe / FalloutNV.esm |
|---|---|---|
| fMoveBaseSpeed | 85 / **77** | 85 / **77** |
| fMoveRunMult | 4 / 4 | 4 / 4 |
| fMoveSneakMult | 0.6 / **0.57** | 0.6 / **0.57** |
| fMoveNoWeaponMult | 1.1 / — | 1.1 / — |
| fMoveOneCrippledLegSpeedMult | 0.85 / 0.85 | 0.85 / 0.85 |
| fMoveTwoCrippledLegsSpeedMult | 0.75 / 0.75 | 0.75 / 0.75 |
| fMoveEncumEffect, …NoWea | 0.4, 0.3 / — | not read |
| fMoveWeightMin, Max | 0, 150 / — | not read |
| fMoveHeavyArmorPenalty, Medium | none | 0.2, 0.1 / **0.15, 0.075** |
| fMove2HBigPenalty, 2HR | none | 0.15, 0.1 / **0.1**, — |
| fMoveLegConditionMult | 0.9 / 0.9, no reader (probe) | 0.9 / 0.9, not read by 0x647d10 |

Exe defaults from Fallout3.exe 0x10fe79c–0x10ff60c and FalloutNV.exe
(`fnv_names --setting`); plugin values from the exports. No DLC of either
game overrides a movement setting ✔ (every `export/*.esm/GMST.txt`).

So in FO3 at SpeedMult 100: combat armor and an assault rifle (35)
run 308 × (1 − 0.4 × 35 ÷ 150) = 279 drawn, 308 × 1.1 × (1 − 0.3 × 35 ÷
150) = 315 holstered; power armor, helmet and minigun (68): 252 drawn, 293
holstered.

### <a id="speed-ours"></a>Ours against it

- **FNV's player rule is right** (`derived_stats.speed_pairs`): body armor
  by flags 0x80 / 0x08 on UpperBody, Handle and Launcher on 2HBig,
  ballistic and automatic rifles on 2HR, armor and gun added before one
  multiply, holstered × 1.1 × (1 − armor), entry 97 off. Power armor needs
  no term of its own: the flag already gives Enclave power armor and
  three other FNV power armors −7.5 %. Missing: sneak × 0.57, crippled
  legs, NPCs.
- **FO3's rule is built** (`derived_stats.WeightSpeed`, not played), for
  every actor as in Fallout3.exe. S is the player's SpeedMult (100 × 308 ÷
  FO4's run, `player_speed`) on the player (`GetIsID` Player) and 100 on
  anyone else; k = 1 ÷ (fMoveWeightMax − fMoveWeightMin) = 1 ÷ 150.
  1. **Worn items:** each armor's own enchantment (most already carry one
     for DR: 216 of the 219 weighted Fallout3.esm armors; 3 get a first
     one) slows by − S × fMoveEncumEffect × k × w drawn and − S × 1.1 ×
     fMoveEncumEffectNoWea × k × w holstered (creatures × 1, see 3), so items
     add up.
  2. **A drawn weapon:** FO4's own rule (Fallout4.exe 0x6cdbd0, fed by
     0xbb28d0, which sums the base weight of the equipped WEAPs only while
     the weapon is drawn, any actor) is
     `1 − (1 − fMoveWeightFactorSpeedPercentageMin) × (clamp(w) − Min) ÷
     (Max − Min)`; the settings carry fMoveWeightMin 0, fMoveWeightMax 150
     and 1 − fMoveEncumEffect = 0.6 (`combat_feel.COMPLEMENT_CARRIED`), which
     is FO3's drawn weapon term. It multiplies the armor term instead of
     adding (S × 0.4 wa k × 0.4 ww k: 0.6 % at 50 armor and 18 weapon).
  3. **A holstered weapon:** the weapon carries its weight as binary digit
     keywords `FO3_WeaponWeight0_5` … `128` (every FO3 weight is a half; 300
     caps at 150), and the derived stats ability takes − S × 1.1 × 0.3 × k
     × digit per digit worn while holstered; the player and human NPCs
     also gain + S × (fMoveNoWeaponMult − 1). Creatures get no holster bonus
     (Fallout3.exe 0x6017a0 asks IsCharacter), so their holstered terms drop
     the 1.1.
  Left out: FO3's cap of 150 on the total (FO4 caps the weapon alone; no
  FO3 outfit reaches 150), creatures' drawn effect when holstered
  (Fallout3.exe gives a non-character 0.4 always), and sneak × 0.57.
  `fnv_settings` reads Fallout3.exe's table over FalloutNV.exe's for a FO3
  plugin, so the FO3-only fMoveEncumEffect, …NoWea, fMoveWeightMin and Max
  reach the build; no setting both tables hold differs where the importer
  reads it.
- **Crippled legs, both games, built:** fPlayerMobilityOneLegCrippledSpeedMult
  ← fMoveOneCrippledLegSpeedMult 0.85 and …BothLegs… ←
  fMoveTwoCrippledLegsSpeedMult 0.75 (Fallout3.exe 0x10ff600 / 0x10ff60c
  by name; Fallout4.exe 0xddc9a0 reads One at a count of 1 and Both
  otherwise, defaults 0.5 / 0.4, not in Fallout4.esm). FO4 has no NPC leg
  speed: an NPC limps on one leg and is knocked down on two (see
  [injury](fallout_injury.md)), so NPCs stay FO4's. Sneak × 0.57 has no
  FO4 setting: an `IsSneaking` SpeedMult pair would cut both walk and run,
  on top of FO4's sneak movement type.

## Summary for the run session

1. **The player carries 50 more than in FNV or FO3.** One setting:
   fAVDCarryWeightBase ← FNV's fAVDCarryWeightsBase 150 (the multiplier is
   10 in all three), e.g. in `combat_feel.fo4_settings`.
2. **Speed** ([movement speed](#movement-speed), read in both exes):
   FNV's player armor, gun and holster terms are built and match the exe
   (power armor has no term of its own; its weight flag decides). **FO3's
   rule is a different one, now built**: the weight of everything
   equipped slows by 0.4 × w ÷ 150 drawn, 0.3 × w ÷ 150 and × 1.1
   holstered. The player's crippled legs are 0.85 / 0.75 in both (two
   settings); NPCs slow in FO3/FNV but limp or fall in FO4. Both games
   lack sneak × 0.57 (FO4's sneak movement type runs at 0.55 but walks at
   0.97). Details in [ours against it](#speed-ours).
3. **Short falls hurt more** (217 against 157 at 200 units over 600), and
   FNV's leg damage from falls is FO4's; jump height 90 against 64. The
   settings map one to one (fJumpFallHeightMult 0.025, Exponent 1.65,
   fJumpHeightMin 64).
4. **No poison resistance from Endurance** ((END − 1) × 5 in FNV).
5. **Melee damage from Strength** is FO4's multiplier, not FNV's flat
   STR ÷ 2 (a 10-damage knife at STR 6: FNV 13, FO4 16; read in the exe).
