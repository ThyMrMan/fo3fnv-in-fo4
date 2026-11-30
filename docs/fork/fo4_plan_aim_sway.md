# Gun sway and the shot cone on Fallout 4 (PLAN 2026-11-30)

Can hip and iron-sight sway by skill come to Fallout 4, and would that give
back a shot cone that tightens when the player aims or crouches?

**Built 2026-11-30, not played: options 0, 1 and 3** ([what was
built](#built)). Options 2 and 4 are not.

## Contents

- [1. The short answer](#answer)
- [2. FNV: what is cone and what is sway](#fnv)
- [3. What we build now, and four things wrong with it](#now)
- [4. FO4: the cone](#fo4-cone)
- [5. FO4: the sway](#fo4-sway)
- [6. Options](#options)
- [What was built](#built)
- [7. Recommendation](#recommendation)
- [8. How other mods do it](#mods)
- [9. Not verified](#unverified)

## <a id="answer"></a>1. The short answer

**Sway and the cone are two different things, and in FNV only sway changes.**
The player's shot cone in FNV is a fixed Min Spread: no aiming, crouching,
moving or skill term. Aiming, crouching, standing still and skill shrink the
*sway*, which visibly swings the gun and carries the bullet with it.

So the assumption is half right. Bringing the sway back would give back FNV's
reward for aiming and crouching. It would not make the *cone* variable, and
FNV's cone never was.

Fallout 4 has the variable cone built in, and the two meet in the middle:

| | Aiming, crouching, moving change | Skill changes | Seen as |
|---|---|---|---|
| FNV cone (player) | nothing | nothing | random scatter, fixed |
| FNV sway (player) | everything | halved at 100 | the gun swinging; the bullet follows |
| FO4 cone | everything, from record fields | by perk entry | random scatter; the crosshair opens and closes |
| FO4 sway | scoped only (hip and sights: crippled arms only) | scoped, by perk entry | the whole view swinging |

That gives two roads, which are alternatives (both at once would count the
same penalty twice):

- **Variable cone**, records only, no DLL: hip, iron sights, crouch, walk and
  run, with a formula fitted to FNV's sway size. Scoped too.
- **True sway**, one small DLL hook for hip and iron sights; scoped needs no
  DLL.

Both need one fix first: [our cones are half FNV's width](#half), because
FO4's angle is a full angle and ours was taken as a half angle.

## <a id="fnv"></a>2. FNV: what is cone and what is sway

FalloutNV.exe, GOG 1.4.0.525 (32-bit addresses), each checked against the
source in `references/fnv_decomp`. That project decompiles the Steam
1.4.0.525 exe at the same addresses, so it confirms the reading, not the
game's behavior.

**The cone.** `TESObjectWEAP::Fire` (0x523150) takes
`(Min Spread + Spread × GetSpread(1)) × π/180`, applies the ammo's spread
effect, and for each projectile draws a uniform radius in `[0, that]` and a
uniform angle. So Min Spread is a half angle in degrees, and the average miss
is half of it.

- `GetSpread(1)` (0x8B0DD0) returns the actor's +0x178, or stores and returns
  0 when that is negative. Mode 1 returns before the spread sum is ever
  computed. A search of the Actor code (0x860000–0x9F0000) for stores to
  +0x178 found two on an Actor, this one and the reset at 0x8BBDB0, which
  writes −1. The other four hits are small accessors and constructors, which
  I read as other classes. So it stays 0, and this mostly closes
  [combat feel](fo4_combat_feel.md#base-accuracy)'s open live read.
- The record's Spread field therefore does nothing. The GECK wiki agrees from
  play: "This value has no known effect".

**The sum S** (0x646910), used for everything but the player's cone. It is
computed for modes 0, 2 and 3, then passed through Calculate Gun Spread perks:

| Term | Value | Set by |
|---|---|---|
| Standing (not crouched) | +0.1 | exe default |
| Not aiming | +0.2 | exe default |
| Walking / running | +0.1 / +0.2 (÷ move perks) | exe default |
| Crippled arms | 0.2 (one-handed) or 0.4 (two-handed) for one arm, 0.4 or 0.6 for both | exe default |
| Strength short of the requirement | 0.025 a point, 10 at most | FalloutNV.esm |
| Skill short of the requirement | 0.025 a started 10 points | FalloutNV.esm |
| All × (1 − 0.5 × skill / 100) | halved at skill 100 | exe default |
| Floor | 0.01 | exe default |

FalloutNV.esm sets none of the stance terms; its DLC were not read for them.
Without penalties:

| Stance | S, skill 0 | S, skill 100 |
|---|---|---|
| Hip, running | 0.5 | 0.25 |
| Hip, walking | 0.4 | 0.2 |
| Hip, standing still | 0.3 | 0.15 |
| Hip, crouched | 0.2 | 0.1 |
| Aimed, walking | 0.2 | 0.1 |
| Aimed, standing | 0.1 | 0.05 |
| Aimed, crouched | 0.01 | 0.01 |

**The sway** (0x962DE0, every frame). Melee gets none.

- *Hip and iron sights:* S while attacking; otherwise S ×
  `fNonAttackGunWobbleMult`, followed at 0.75 a second. It scales a looped
  5-second rotation from `Meshes\Characters\WeaponWobbles`: `1HP` pistols,
  `2HR` rifles, `2HA` automatics, `2HH` handled, `2HL` launchers. It turns
  the first-person spine node, so the gun swings while the view stays still.
- *Scoped:* S (mode 0, no attack factor) × `fGunWobbleMultScope` scales
  `ScopeWobble` and turns the **view**.
- *The bullet follows.* The launch code (0x965620) aims at the crosshair's
  target and then adds the wobble's rotation (0x11E09EC) to its yaw and
  pitch. The swing is real aim error, not decoration. The cone is added on
  top.

Measured from the six wobble NIFs (500 samples over the loop; the Euler order
is the one that reproduces each node's rest rotation exactly):

| NIF | Degrees off aim at S = 1: average (rms) | Largest |
|---|---|---|
| 1HP | 4.42 | 7.1 |
| 2HR | 4.40 | 8.7 |
| 2HA, 2HH, 2HL (same data) | 4.63 | 7.5 |
| ScopeWobble | 4.21 | 6.7 |

So when a shot is fired from the hip, standing, at skill 0 (S = 0.3), FNV's
gun is off by 1.3° on average and up to 2.5°. Aiming cuts that to 0.44°,
crouching and aiming to 0.04°. At skill 100 each is halved, the floored one
excepted. Fallout 3's NIFs hold the same keys.

**NPCs** have no sway. Their shots add `fNPCMaxGunWobbleAngle` × S (mode 2,
0x524014) to Min Spread, so *for NPCs* stance and skill do widen the cone.

**Corrections to our docs.** Three factors are FalloutNV.esm's, not the exe
defaults the docs quote (read from the esm itself and from `export`;
Fallout3.esm has the same three):

| Setting | Docs | In the game |
|---|---|---|
| `fNPCMaxGunWobbleAngle` | 5° | **15°** |
| `fNonAttackGunWobbleMult` | 0.25 | **0.5** |
| `fGunWobbleMultScope` | 0.2 | **1.0** |

**Fallout 3** uses another formula per the GECK wiki: a product of sights,
crouch, skill and movement terms, derived by its author from watching the
sway. Fallout3.exe was not read.

## <a id="now"></a>3. What we built before, and four things wrong with it

`spike/aim_models.py` copies the stand-in's aim model per gun with min = max =
Min Spread, no growth per shot, sneak and sights multipliers 1.
`spike/weapon_skills.py` scales NPCs' cones by skill, and the player's scoped
sway through entry 102. `spike/requirement_spread.py` widens NPCs' cones for
missing Strength and skill.

1. <a id="half"></a>**Every converted cone is half FNV's width.** FO4
   multiplies the aim model's degrees by 0.5 before using them as a radius
   (0x140836F09; the same 0.5 at 0x140842E89 in 1.10.163). An AMDL cone is a
   *full* angle and FNV's Min Spread a *half* angle, so the record should
   hold 2 × Min Spread. This covers player and NPC guns alike. Only relative
   mod and ammo multipliers are unaffected.
2. **Scoped sway is gone on guns with their own first-person clips**, so
   entry 102 has nothing to scale there. FO4's scoped sway *is* the clip
   `WPNIdleSightedWobble`, and `GunClips._neutral_layers` replaces it with one
   that moves nothing. 80 of them are in the New Vegas staging cache (2,899
   over all plugins' caches), each 7,392 bytes against vanilla's 76,640. The
   same clip is FO4's crippled-arm wobble, so that is gone too.
3. **NPCs' extra spread.** FO4 adds its own accuracy offset to an NPC's cone,
   10° (min 5°) at the worst accuracy down to 0, after the 0.5. FNV's is
   15° × S. The [docs say 5°](#fnv).
4. **The floor.** Nothing gives back FNV's reward for aiming, crouching or
   standing still from the hip or sights. That is this plan's subject.

## <a id="fo4-cone"></a>4. FO4: the cone

Fallout4.exe 1.11.240 unpacked; names from CommonLibF4's `AimModel.h` and the
engine's own setting names. Address Library ids in [the hook list](#hooks).

**At a shot, and each frame for the crosshair** (0x140836BD0; called by the
shot code 0x140836540, `HUDCrosshair` 0x1409BD280 and one more):

```
min radius = min(20°, 0.5 × Min × sneak × sights × entry134 × limbs + NPC offset)
max radius = min(30°, 0.5 × Max × sneak × sights × entry134 × limbs + NPC offset)
radius     = min + (max − min) × fireConeSize      (× V.A.T.S. mult when firing in it)
```

- `sneak` is the AMDL sneak multiplier while sneaking.
- `limbs` applies to the player only while `bAimModelCrippledLimbsAffectPlayer`
  is on (the exe default, 1; Fallout4.esm does not set it).
- Several projectiles are kept apart from each other (0x140836540: up to ten
  tries each), so a shotgun's pattern is more even than FNV's.
- `sights` applies only in the sighted gun states: the AMDL sights multiplier
  for the player (at least 0.2 in third person, unscoped), a flat 0.3
  (`fAimModelAIIronSightsConeMult`) for NPCs.
- `entry134` is Mod Cone-of-fire Mult, evaluated live with its conditions.
  Vanilla's `SteadyAim` already tests `GetInIronSights` (773) on it.
- The shot draws a uniform radius in `[0, radius]` and a uniform angle, as
  FNV does.

**fireConeSize** (0x140836330, per frame) rises by the AMDL increase per shot
and falls by decrease per second. It is also held up by movement: 0.5 ×
(speed ÷ walk speed) up to a walk, 0.5 to 1 from walk to run, 1 sprinting.
In the sights that floor is × `fAimModelPlayerMovementIronSightsConeMult`
(0: no effect).

So **FO4's cone already differs by aiming, crouching and moving**. Our copies
switch it all off by setting min = max and the multipliers to 1. FO4's
movement floor is also in FNV's own proportions: walking sits halfway between
standing and running, as FNV's +0.1 and +0.2 do.

Vanilla's values (51 AMDL records): min 3.5 and max 8 median, sneak 0.8 (45
of 51), sights 0.4 (34 of 51).

**Where the shot starts.** From the hip or sights, a player's bullet flies
from the muzzle to the point under the crosshair (player +0x720, a ray along
the camera, 0x140DA2DD0; used at 0x140E43168). Swinging the arms alone moves
no bullet. Swinging the camera does.

## <a id="fo4-sway"></a>5. FO4: the sway

One additive clip per weapon, `WPNIdleSightedWobble`, is all of it.

| Graph variable | Where the clip plays | Set each frame by |
|---|---|---|
| `AimWobble` (weight), `AimWobbleSpeedMult` | Sighted states | 0x140D61DD0: scoped, clamp(1 − base stability × entry 102(AimStability, × `fAimStabilityCrouchedScopeMult` 1.05 sneaking)) (0x1406CCD30); **0 when not scoped** |
| `fCrippledWobbleWeight` (weight) | The root of the gun graph, so hip, sights and scope | Same function: 0x1406CCEA0, by crippled arms × `fAimCrippleWobbleHipMult` / `IronSightMult` / `ScopeMult` |

The engine facts were read from `gunbehavior.hkx` (bindings of the named
variables) and the exe. Both 1st-person only.

- **Hip and sights sway exists** in the graph, as the crippled-arm wobble.
  The note "no data hook" stands (no crippled arms: weight 0, and the engine
  overwrites the variable each frame, so Papyrus cannot hold it). "Per-frame
  aim code" does not: it is one value.
- The vanilla `1HM` clip (351 frames, 11.7 s, additive) turns `COM` and
  `Camera` by the same rotation, 2.1° rms and 5.0° at most at weight 1. The
  first-person camera takes the rotation of the animated camera node
  (`FirstPersonState::GetRotation`, 0x141020FA0), so FO4's sway moves the
  view, the gun and the aim point together.
- FO4's own crippled wobble at hip is 0.5 of that clip for one arm
  (Fallout4.esm; 0.1 of it in sights or scope).

## <a id="options"></a>6. Options, cheapest first

"Exact" means it follows from the code and data above. "Fitted" means a
chosen rule on measured numbers.

### <a id="opt-0"></a>0. Correct the cone's width (records, XS)

Write 2 × Min Spread in `fnv_cone`.

- *Restores:* FNV's Min Spread, all stances and scoped. No aim or crouch
  change.
- *Measured:* the 0.5 in two exes. *Changes:* every gun's cone doubles, NPCs'
  included (FNV's own size).
- *Play test:* 20 pistol shots at a wall from a known distance. With Min
  Spread 2, half the holes must lie within 1.0° of the aim: 17 units at 1000
  units range. Today it would be half that.

### <a id="opt-1"></a>1. Variable cone in the aim model (records, S)

Give back aiming and crouching as FO4's own cone, sized from FNV's sway. Per
gun, with M its Min Spread and w its wobble NIF's rms per unit of S:

`R(S) = √(M² + 3 w² S²)`: the cone whose rms miss equals FNV's cone plus sway.
*Fitted:* the rms rule (a uniform radius R has rms R/√3) is the one choice.
Every input is a record field, a setting or mesh data. Being a fit, it stays
fork-only.

| AMDL field | Value | At M = 0.5, rifle |
|---|---|---|
| Min cone | 2 R(0.3), hip standing | 4.7° |
| Max cone | 2 R(0.5), hip running | 7.7° |
| Sneak mult | R(0.2) / R(0.3) | 0.69 |
| Sights mult | R(0.1) / R(0.3) | 0.39 |
| Increase per shot | 0, as now | |
| `fAimModelPlayerMovementIronSightsConeMult` (GMST, one for all guns) | (S 0.2 / S 0.1 aimed) 2.36 at M 0.5, 3 at M 0 | optional |

Vanilla's own medians are 3.5, 8, 0.8 and 0.4, so this lands at FO4's usual
size and feel.

- *Covers:* hip, iron sights, crouched, walking, running, sprinting; scoped,
  which FO4 counts as sights. Third person too (its sights multiplier is
  held at 0.2 or more).
- *Exact:* every field for hip still, hip running, hip crouched and aimed
  standing. Walking lands within 0.02° at Min Spread 0 to 2. *Approximate:*
  crouched and aimed multiplies the two (0.62° against 0.51° at M 0.5; 0.51°
  against 0.08° at M 0, 20 of 154 base guns).
- *Skill:* drop `not_player()` on the skill cone entries (they exist) and the
  requirement ones with it. At skill 100 the whole cone halves; from the hip
  that is within 0.1° at M ≤ 0.5, but aimed it also shrinks Min Spread itself
  (0.46° against 0.63° at M 0.5). [Option 2](#opt-2) fixes it.
- *Shotguns:* keep option 0's fixed cone for guns with more than one
  projectile (13 of 154). FNV's sway moves the whole pattern; widening the
  cone would scatter the pellets instead.
- *Changes in our fixed-cone choice:* it replaces it. Weapon skill, Steady,
  requirements, crouch and sights all act on the cone again. FO4's crosshair
  opens and closes with them.
- *NPCs share the record.* Their cone grows as the player's does, then
  × 0.3 in sights plus FO4's accuracy offset. FNV's NPC term is 15° × S
  against this fit's 7.6° × S, so it is closer to FNV than today but FO4's
  offset is not FNV's. Set `fAimModelAIAccuracyCone*` to 0, or leave; decide
  by play.
- *Not FNV's:* crippled arms multiply the cone by FO4's own 1.5 and 3, and
  weapon mods that scale the cone now scale the stance part with it.
- *V.A.T.S.* uses the same cone × 0.2 (`fVATSConeOfFireMult`), so its misses
  may widen.
- *Play test:* one varmint rifle and one 9 mm pistol, Guns 25. From 1000 units
  at a wall: hip still, hip walking, hip crouched, sights, sights crouched,
  scoped, then the hip again at Guns 100. The group sizes must order as
  [the S table](#fnv), and the crosshair must visibly tighten crouching and
  aiming. Then one NPC firefight for accuracy.

### <a id="opt-2"></a>2. The exact version of 1 (records, M)

Set the AMDL at M + sway for hip still at skill 0, multipliers 1, and put each
stance's ratio on the combat perk as entry-134 pairs (`Multiply Value`, then
`Multiply 1 + Actor Value Mult` on the skill), keyed by one keyword per (Min
Spread, wobble class) and conditions `IsSneaking` and `GetInIronSights`.

- *Adds:* crouched-and-aimed and skill at the right floors.
- *Cost:* the base game has 69 (Min Spread, class) pairs: 69 × 4 stances × 2
  entries = 552 entries on the player's perk, evaluated on each shot and each
  crosshair update. The linear skill step is only
  exact at the fitted ends, since `R(S)` is not linear in S. Grouping Min
  Spreads (39 values) would cut the count and lose exactness.
- *Verdict:* only if the play test finds option 1's skill or crouch-aim wrong.

### <a id="opt-3"></a>3. Scoped sway back, FNV's own (clips and records, S–M)

Write FNV's `ScopeWobble` into each scoped converted gun's
`WPNIdleSightedWobble` (COM and Camera, as vanilla's clip does) instead of
the neutral clip, and set entry 102 so that `AimWobble` is S: 0.1 standing,
0.05 at skill 100, 0.01 crouched.

- *Restores:* scoped sway only, at FNV's size, and it revives the built-but-
  dead entry 102. No DLL.
- *Measured:* the clip, the weights and the neutral replacement.
  *Inferred:* that this clip on our retargeted rig does not pull the arms into
  the camera, the reason it was blanked (vanilla's clip is authored on FO4's
  hold; FNV's is a pure COM/Camera turn).
- *Not covered:* hip and iron sights (weight 0 there).
- *Cone:* scoped guns then must not also have option 1's scoped sights term.
  FO4 counts scoped as sights, so a scoped gun's sights multiplier would be
  M / R(0.3).
- *Play test:* [the existing one](fo4_build_next.md#sway): a scoped varmint
  rifle at Guns 10 and 100, standing and crouched. The reticle's swing must
  roughly halve from 10 to 100, and almost stop crouched.

### <a id="opt-4"></a>4. Hip and sights sway (DLL, M; not built)

Hook the single call `1406CCEA0` at 0x140D61DF7 (5-byte call, the function has
one caller) and return the larger of FO4's own value and S for the player:

`S = the FNV sum, × 0.5 when not attacking, followed at 0.75 a second`

Every term is readable on the player: sneaking, sighted, gun state, move
speed, crippled arms, helper Guns/Energy/Explosives actor values, requirements
from the weapon's keywords. FNV's wobble NIF for the gun's class goes in the
gun's `WPNIdleSightedWobble`, at full size (S is the weight).

- *Covers:* hip and iron sights, crouched, moving, skill and requirements, as
  the game's own sway. Scoped comes with option 3: one clip serves both, so
  scoped guns take `ScopeWobble` and the others their class's.
- *First person only:* the third-person graphs have no such wobble.
- *When:* per frame, in the player's animation update; a few actor value reads.
- *Look:* FO4 swings the whole view and the gun together (FNV swings the gun
  under a still view, and only scoped turns the view). Bullets follow the
  view, so accuracy matches FNV's; the look does not.
- *Risk:* a small call-site hook, found by Address Library id. It touches no
  records. Vanilla's crippled wobble stays (we take the larger). Motion sickness:
  a hip sway that turns the camera is stronger than FNV's, so it needs a
  strength setting. If another mod writes this variable, ours and theirs
  compete.
- *Alternative, with its own look:* write the wobble on the arm bones only and
  turn the bullet instead, by hooking the aim computation `140E42EA0` (its call
  in the fire function, per shot) and adding the rotation to the launch angles
  (+0x4C yaw, +0x50 pitch). Then the gun swings under a still view as in FNV.
  It is the only
  way that also reaches third person. Cost L: the arms must hold together through retargeting, and the current
  phase of the clip must be read so the bullet matches what is seen.
- *Replaces:* option 1's sights, crouch and movement terms. Both together
  would double the penalty; keep the cone at 2 × Min Spread (option 0).
- *Play test:* a 9 mm pistol from the hip at Guns 10: the gun must drift and
  the holes follow the drift, not scatter around the crosshair. Crouch, aim,
  Guns 100: less each time. Then 30 minutes of play for comfort.

<a id="hooks"></a>**Addresses** (1.11.240 RVA + 0x140000000, Address Library id): cone
0x140836BD0 (2214973), cone update 0x140836330 (2214970), shot angles
0x140836540 (2214971), crippled wobble 0x1406CCEA0 (2209038), scope wobble
0x1406CCD30 (2209037), player animation update 0x140D61DD0 (2233005), launch
angles 0x140E42EA0 (2236960), crosshair target 0x140DA2DD0 (2233942),
`FirstPersonState::GetRotation` 0x141020FA0 (2248261), `HUDCrosshair` update
0x1409BD280 (2220263). Other builds resolve by id.

**Rejected:** a script or magic effect that writes the graph variable (the
engine rewrites it each frame); crippling an arm to switch the wobble on (real
penalties come with it); a fixed wobble baked into the idle clips (no skill or
stance); a replaced vanilla `gunbehavior.hkx` (clashes with every animation
mod).

### Compared

| Option | Size | Hip | Sights | Scope | Crouch, aim, skill | DLL |
|---|---|---|---|---|---|---|
| 0 | XS | width only | width only | width only | no | no |
| 1 | S | cone | cone | cone | yes; skill over-narrows when aimed | no |
| 2 | M | cone | cone | cone | yes, closest fit | no |
| 3 | S–M | no | no | sway, FNV's | scoped only | no |
| 4 + 3 | M | sway | sway | sway | yes, FNV's | yes |

## <a id="built"></a>What was built (2026-11-30, not played)

`spike/gun_spread.py` (S, R(S)), `aim_models.py`, `weapon_skills.py`,
`requirement_spread.py`, `perks.py` (`_moving`), `weapon_mods.py`,
`guns.py`, `havok/gun_layers.py`. No FormID moves; one new keyword,
`FNV_FixedCone`. No DLL.

- **Cone:** option 1's fields, on FalloutNV.esm's 154 guns: 126 plain, 15
  with their own scope, 13 with several projectiles (2 × Min Spread, all
  stances). Fallout3.esm: 96, 82 and 5 and 9. Medians: min 4.8, max 8.0,
  sneak 0.68, sights 0.39; none reaches FO4's 20° or 30° caps. A gun with
  its own scope keeps Min Spread alone aimed, as its sway is the view's
  (2 guns of Min Spread 0 get no cone there, as FNV).
- **Skill and requirements on the player's cone**, not on a fixed cone nor
  aiming a scope. Requirements take FNV's ratio for a standing aimed shooter
  in the sights and a third of it at the hip (S 0.1 against 0.3). That makes
  528 requirement entries of 176 bands and 98 skill entries on
  `FNV_CombatRules`.
- **Weapon mods:** a spread mod scales min, max and sights by R(S) at the
  smaller Min Spread (10mm pistol: −4%, −2%, −19%); an added scope drops the
  sights cone to Min Spread. Copied stand-in parts also lose base stability
  (66: 126 vanilla parts −0.2).
- **Run 'n Gun:** [its own note](fo4_perks.md#move-spread).
- **Scoped sway:** FNV's `ScopeWobble` in every converted gun's
  `WPNIdleSightedWobble`, not only scoped ones: a mod adds scopes, and the
  clip is off unscoped but for crippled arms, which FNV sways too. It turns
  `COM` and `Camera` alike in the world, each in its own frame (vanilla's
  clip does: the same angles on swapped axes). Written and read back: 151
  frames over 5 s, 4.22° rms, 6.7° at most. Its keys are read as quadratic,
  the tangent before a key `forward` and after it `backward`. A gun without
  the NIF in its export keeps the still clip. GUN_CLIPS_VERSION 7.
- **Entry 102** gives S per stance and skill: standing 0.1 → 0.05, walking
  0.2 → 0.1, crouched 0.01, crouched walking 0.1 → 0.05.

Known gaps:

- Guns on a vanilla stand-in's clips play vanilla's sway clip (2.1° rms), so
  their scoped sway is half FNV's.
- Walking in the sights does not open the cone: that needs the global
  `fAimModelPlayerMovementIronSightsConeMult` (exe 0), which would change the
  Commonwealth's guns too.
- Ammo spread effects (match, JFP, surplus: × 0.65, 0.8 or 1.2) scale the
  whole cone, sway share included; slug and bean bag are exact (fixed cones).
- A requirement shortfall does not move scoped sway.
- Crippled arms multiply the cone by FO4's 1.5 and 3 and now also sway.
- NPCs share the wider cone and keep FO4's accuracy offset; judge by play.

## <a id="recommendation"></a>7. Recommendation

**Build 0, then 1; add 3; hold 4 until 1 has been played.**

1. Option 0 is a plain correction and the base for the rest.
2. Option 1 gives back the thing the user asked for (aiming and crouching
   tighten the shot) with no DLL, in FO4's own crosshair language, sized by
   FNV's own data. Its honest limit: it is random scatter where FNV has a
   visible swing.
3. Option 3 repairs scoped sway, which is dead today, and costs no DLL. Do it
   in the same pass so the scoped test is one play.
4. Option 4 is the faithful answer if the scatter feels wrong after that.
   When built, take option 1's stance terms out (cone back to option 0).

**Order of play tests:** option 0's holes, then option 1's groups and
crosshair, then the scoped rifle, then a firefight for NPC accuracy.

**If built, fix the docs:** the 5°/0.25/0.2 figures and the half-angle note in
[combat feel](fo4_combat_feel.md#base-accuracy) and
[sway](fo4_build_next.md#sway), and the gun-accuracy row of
[fo4_drift.md](fo4_drift.md).

## <a id="mods"></a>8. How other mods do it

No source was in reach: CommonLibF4 and F4SE (both local) have the aim-model
structs and no sway code, and the Nexus and geckwiki pages refused automated
reads (HTTP 403), so these are web-search summaries only, not read pages:

- [Steady Hands](https://www.nexusmods.com/fallout4/mods/107296): an F4SE
  plugin; sway grows as Action Points run out, not random spread.
- [FP Gunplay Overhaul](https://www.nexusmods.com/fallout4/mods/105089):
  inertia with separate hip and sights settings, per-weapon files.
- [Uneducated Shooter](https://www.nexusmods.com/fallout4/mods/56789): an
  F4SE plugin for inertia and leaning; credits CommonLibF4.
- Record-only spread mods ([31586](https://www.nexusmods.com/fallout4/mods/31586),
  [28595](https://www.nexusmods.com/fallout4/mods/28595)) edit or zero the
  aim model's cone; the hits say scripts or an ESP, no F4SE.
- FNV: a [Nexus forum explanation](https://forums.nexusmods.com/topic/4867950-salvaged-info-in-depth-explanation-of-spreadaccuracy)
  and [Dynamic Weapon Spread 2.0](https://www.nexusmods.com/newvegas/mods/82393)
  describe the vanilla player's weapon spread as the static Min Spread, with
  the player's own part being sway. That agrees with the exe.

## <a id="unverified"></a>9. Not verified

- No live read or play: everything above is the exes, the records, the NIFs
  and one graph file.
- FNV's +0x178 stays 0 by the absence of other stores found, not by watching.
- The FO4 shot's rotation is taken as "deviation = the drawn radius" from its
  call order; the 0.5 is read in two exes. Option 0's wall test settles both.
- The vanilla clip's track-to-bone names come from the binding's identity
  order; only `1HM`'s rotations were read in full.
- Whether converted guns keep their hands steady under a sway clip that turns
  `COM` and `Camera`.
- Fallout 3's engine: its wobble NIFs and the three settings match, its formula
  does not (GECK wiki).
