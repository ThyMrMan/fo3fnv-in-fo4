# NPC ranged combat: Fallout 3 / New Vegas against Fallout 4

When an NPC with a gun fires, how often and for how long, how its shots
spread, how it moves (strafe, cover), and how it picks weapons and grenades.
Melee is in [fallout_melee_combat.md](fallout_melee_combat.md); the player's
own gun spread in `fo4_import/spike/gun_spread.py`. Each rule has its
source and what our converter does (`fo4_import/spike/combat_styles.py`).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`, combat files under `fallout/ai/combat/`),
`Fallout4.exe` 1.11.240. Settings are written **plugin value (exe
default)**; Fallout4.esm overrides none of the ranged settings below. FO3:
the same CSSD and WEAP layout, the same default style and the same ranged
settings and overrides ✔. `Fallout3.exe` 1.7.0.4 was read (disassembly and
Ghidra) for FO3's spread ([below](#fallout-3-spread)); the planner classes
and burst settings match by name and value, its code was not traced ◇.

## Fallout 3 and New Vegas

### A planner, not a roll

The combat controller plans over 27 actions with preconditions, effects and
costs (`CombatPlanner::GetNodeConnections` 0x9950c0; costs at 0x11a4280) ✔:
ranged attack 1.5, from cover 1.0, grenade 1.5 (flush target 1.25, from
cover 1.0), melee 2.0, switch weapon 2.0, dodge 0.1, search 3.0. An attack's
cost adds its weapon's DPS deficit against the best weapon; no weapon of the
type makes it impossible ✔ (`GetWeaponDPSDeficit` 0x97ac30). A teammate set
to melee on the wheel never plans a ranged attack ✔. An attack runs
`CombatProcedureAttackRanged` beside a movement procedure (`BeInCover` for
the from-cover actions, else `EngageTarget`) ✔. How often it replans was not
traced.

### When an NPC fires

`CombatProcedureAttackRanged::Update` 0x9d0a30
(`combatprocedureattackranged.cpp:1333–1663`) ✔.

| Rule | Mark |
|---|---|
| **No chance roll**: the procedure fires whenever the weapon can. | ✔ |
| Range: min = WEAP Min Range × CSSD range mult min; max = WEAP Max Range × CSSD range mult max (neither with WEAP "Range – Fixed"); never beyond max × **fCombatAbsoluteMaxRangeMult 4.0 (1.5)**; with a projectile, max ≤ its range × 0.85 (`ComputeOptimalWeaponRanges` 0x9a9180). | ✔ |
| **Automatic: fire 1 s, pause 1 s** (fAutomaticWeaponBurstFireTime, …CooldownTime ◇ names; plus the spin-up time for anim types 80/86). | ✔ |
| **Semi-auto**: the next shot after rand(WEAP Semi-Auto Fire Delay Min × CSSD mult min, Max × mult max). | ✔ |
| Target out of sight: **suppressive fire**, retried every 2 s. | ✔ |
| Line of fire: a trace from the muzzle; it fires if the first actor hit is the target or "friendly" (◇ which), or for an explosive if the hit lies within the blast; else it holds. Explosives wait 2.5 s when blocked. | ✔ |
| CSSD Max Targeting FOV, when > 0, limits the cone (0 in the default style). CSTD dodge/rush/attack chances are not read here. | ✔ |
| The first shot waits only for the turn into WEAP Aim Arc (× 0.75 standing) and the fire animation; no fixed aim time. | ✔ arc; ◇ the rest |

### Aim and spread

`FireWeapon` 0x523150 (`tesobjectweap.cpp:3848–3909`) ✔: spread = (WEAP Min
Spread + Spread × c1)° + S × **fNPCMaxGunWobbleAngle 15 (5)**° + the
process's spread. S is the spread sum 0x646910 (`combatformulas.cpp:1644`):
standing 0.1, walking 0.1 or running 0.2, unaimed 0.2, crippled arms
0.2–0.6, the strength and skill requirement terms, all × (1 − skill × 0.005),
at least 0.01 ✔ (that c2 is S ◇). c1 is 0 for every actor (`GetCachedSpeed(1)` 0x8b0dd0 stores and returns 0), so **WEAP Spread adds nothing in FNV either** ✔. Moving
targets are led by 10 iterations of intercept time, out to 8192 units
(`GetProjectedPointForTarget` 0x9a8f00) ✔.

<a id="fallout-3-spread"></a>**Fallout 3** has its own spread sum, 0x5bf250 ✔
(decompiled): the weapon-skill term fGunSpreadSkillBase **0.5 (1)** + Mult
**−0.005 (−0.01)** × skill, the condition term **0 (1 − condition)**, a head
term from PerceptionCondition (NPCs only), drift × fGunSpreadDriftMult **0
(0.1)**; × (1 − 0.65 aiming) × (1 − 0.4 sneaking) × the walk or run factor;
clamped 0–1; then + the arm term **0.5 − 0.5 × arm factor** (0x5bef20: both
arms' mean for two-handed types, the right arm for one-handed), and NPCs
with a crippled arm × 1 + 0.5. **No Strength or skill-requirement term.**
The NPC cone (fire 0x770880) is Min Spread + Spread ×
fWeaponConditionSpread[condition bucket] + S × fNPCMaxGunWobbleAngle **15
(5)**° ✔. Fallout3.esm sets fWeaponConditionSpread1–9 to **0** (10 has
no override, exe 0), so **WEAP Spread adds nothing in FO3**: the cone is Min
Spread + S × 15° ✔. FalloutNV.esm sets the same nine to 0 ✔.

### Movement

| Procedure | Rule | Mark |
|---|---|---|
| EngageTarget 0x9d3b80 | Re-decides every **2–5 s** (hard-coded). Out of range: after 2 s seek a better spot or step 128–256. In range: **75 %** strafe 64–192 (128–384 in cover), else hold or keep crouch-moving. No style field feeds it. | ✔ |
| BeInCover 0x9d25b0 | Path to cover; wait CSSD Wait Timer (default 2); step out; wait for a sighting up to CSSD Wait-to-Fire (10); fire CSSD Fire Timer (2) or until the clip is below 25 %; back. Reload in cover below 33 %. | ✔ |
| Cover permission | Re-rolled each tick as `value / 100` (◇ Take Cover Chance, default 100); avoid threats 0.5. Cover Search Radius has no reader found. | ✔ / ◇ |

### Weapons

`EvaluateWeaponScores` 0x9993c0 ✔: each weapon scored by DPS; no ammo drops
it; out of range (× 1.25 (1.5) for the current one) divides the score by
10,000; the current weapon gets +1,000,000. Re-scored every 5 s (2.5 when
disarmed). Melee against ranged is the planner's cost comparison, not a
switch distance. Grenades are planner actions: low arc, then high at 0.67
speed (`CheckProjectileArc` 0x9a7670) ✔. No CSTY field sets a grenade chance.

## Fallout 4

### The trees

`Ranged Sequence` → equip a ranged weapon → by weapon type: Gun, Grenade,
Thrown, Bow ✔. The gun tree (builder 0x872150) loops over: **Reload**
(behind cover first), **attack by fire mode** (burst, charge or plain; each
a random choice of normal or suppressive), and a **0.25 s idle** ✔.

### When an NPC fires

| Rule | Mark |
|---|---|
| **A chance each pass**: `lerp(0.1, 1.0, Offensive)` (fCombatRangedGunAttackChanceMin/Max, 0x101d7e0); Offensive rises to 1 as the target closes from 512 to 256. A miss idles 0.25 s. | ✔ |
| After the target becomes visible (0.5 s), a reaction time of **0.33–0.67 s**. Firing arc 30° (suppression 45°, blind fire 150°). | ✔ |
| **Semi-auto wait**: rand(0, rand(0, lerp(2.0, 0, Offensive))) + the weapon's fire interval + recoil 0–1.5 s + crippled arms; × 1.5–2.5 while moving (0x101d810). | ✔ |
| **Burst length**: by recoil per shot 0 / 3 / 6° → 10 / 1 / 0.67 s (no recoil: continuous); ±0.2 by distance, crippled arms, ±0.15 (0x101dc90). | ✔ values; ◇ shape |
| **Cooldown**: rand(0, lerp(0.5, 0, Offensive)) + recoil 0.4–1.5 s + crippled; ± 33 % (0x101e160). | ✔ |
| Accurate range: target size ÷ (cone × 0.4), ≥ 512; ×3 for big fast automatics (0x101e4e0). | ✔ |
| No friendly-fire check found. | — |

### Aim and spread

Accuracy = **CSRA** × group term × 0.25 blind firing × **0 when the target
is lost** (0x6ccc10) ✔. The NPC's cone adds `lerp(5°, 0°, accuracy)` to the
AMDL minimum and `lerp(10°, 0°, accuracy)` to the maximum (only readers
0x836dbf, 0x836deb), capped at 20° / 30°; crippled limbs × **1.5 (2)** for one, × 3 for several
(fAimModel{Min,Max}Cone{Single,Multiple}CrippledLimbMult); × 0.3
aiming down sights ✔. **No skill or level term.** No lead setting found ◇.
The cone builder (0x140836bd0) multiplies the AMDL cone by the actor's perk
entry Mod Cone-of-fire Mult (134) and only then adds the offset, so a perk
scales an NPC's cone but not the style offset ✔. The offsets are settings:
fAimModelAIAccuracyCone{Min,Max}ExtentOffset{Min,Max} (5 / 0 and 10 / 0) ✔.

### Movement

| Rule | Mark |
|---|---|
| Re-decides every `rand(lerp(0.25, 2.5, CSLR Wait), lerp(0.75, 5, Wait))` s. | ✔ |
| Strafe: chance = CSLR Strafe (+0.25 when aimed at), 64–384 units. Adjust range and crouch likewise from CSLR. | ✔ |
| **Cover: search distance lerp(128, 4096, CSCV); CSCV 0 never takes cover.** Waits 2.5–6 s and attacks 2–8 s by stance; flank, rush, blind-fire and advance chances by stance (Defensive − Offensive). | ✔ |
| Fallback, circle, flank, charge from CSCR. | ✔ |

### Weapons

Reload when empty, or below 67 % with the target unseen 1 s ✔. Grenade
chance `lerp(0, 0.05, Offensive)`, thrown `lerp(0, 0.1, Offensive)` ✔.
Weapon choice by `CombatInventory` scores (CSGD equipment mults), at least
5 s between changes ◇.

## Side by side, and what we convert

| Rule | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Fire decision | None: fires whenever it can | `lerp(0.1, 1, Offensive)` per 0.25 s pass | Chance 1 at any Offensive ([below](#ours)) |
| Semi-auto pace | WEAP delay × CSSD mults | 0–2 s by Offensive + weapon interval + recoil | Weapon interval + the source guns' mean delay |
| Automatic | 1 s on, 1 s off | 0.67–10 s by recoil, then 0–2 s | FNV's 1 s on, 1 s off |
| Spread | WEAP spread + S × 15° (stance, skill) | AMDL cone + 0–5° / 0–10° by CSRA, no skill | AMDL cone × skill × 15 / (√3 × wobble); no style offset |
| Range | WEAP range × CSSD mults; up to × 4 | Optimal range by CSLR Range | `range` from CSSD's mean mult (`_ranged`) |
| Strafe | 75 % every 2–5 s, no field | CSLR Strafe, every 0.25–5 s | CSLR kept at FO4's 0.5 |
| Cover | Take Cover Chance; CSSD timers | CSCV search distance; stance timers | CSCV from Cover Search Radius, 0 when Take Cover Chance is 0 (`_ranged`) |
| Grenades | Planner cost | 0–5 % by Offensive | Engine's |
| Weapon choice | DPS, sticky current weapon | Inventory scores | CSGD melee/ranged scores from Weapon Restrictions |

### <a id="ours"></a>The settings we write (`spike/npc_gunfire.py`)

The four gun-tree functions, decompiled with Ghidra (Fallout4.exe
1.11.240), and the setting each reads (names and defaults from
`tools/disasm/ck_settings_dump.py --pattern "fCombat\w*"` on the unpacked
exe; the `DAT_` address is the setting object + 8):

| Function | Formula | We set |
|---|---|---|
| Fire chance 0x14101d7e0 | `lerp(Offensive, AttackChanceMin 0.1, Max 1.0)` | Min and Max 1 |
| Semi-auto wait 0x14101d810 | `(1 + rand(MovementSpeedMult…)) × (rand(0, rand(0, lerp(Off, FireWaitTimeMax 2, Min 0))) + max(0, (attackDelay − fireSeconds) / speed) + lerp(recoil 1–10, FireWaitRecoilTime 0–1.5) + crippled 0.5–2)` | FireWaitTime Min = Max = 4 × the source guns' mean NPC delay; the other FireWait terms 0; the weapon's own interval stays |
| Burst 0x14101dc90 | `(1 ± VarianceMult 0.15 ± DistanceMult 0.2 + crippled −0.16…−0.67) × (lerp3(recoil 0/3/6, BurstFireTime Max 10 / Mid 1 / Min 0.67), or Continuous 1000 with no recoil)` | every BurstFireTime FNV's fAutomaticWeaponBurstFireTime (1); variance, distance, crippled 0 |
| Cooldown 0x14101e160 | `(1 ± VarianceMult 0.33 + movement) × (lerp3(recoil, CooldownRecoilTime 0.4 / 0.75 / 1.5) + rand(0, rand(0, lerp(Off, CooldownTimeMax 0.5, 0))) + crippled)` | every CooldownRecoilTime FNV's fAutomaticWeaponBurstCooldownTime (1); the rest 0 |
| NPC cone 0x140836bd0 | `AMDL × perk 134 + lerp(accuracy, offset Min, Max)` | offsets 0 |

So an NPC fires on every pass, an automatic fires 1 s and pauses 1 s, and
neither Offensive nor recoil changes how often it shoots. Left as FO4's:
the 0.33–0.67 s reaction once a target shows, suppressive fire (its own
settings, not read here), charging weapons.

**The semi-auto delay** is per weapon in the source (WEAP DNAM +128/+132,
× CSSD Semi-Auto Firing Delay Mult min/max) and global in FO4, so
`semi_auto_wait` matches its mean: FO4's `rand(0, rand(0, x))` averages
x / 4, so x is 4 × the mean of (Min + Max) / 2 over the plugin's
semi-automatic guns (animation types 3–9, Flags1 Automatic clear). Measured:
FalloutNV.esm's 113 such guns (mostly 0–0.3 or 0.1–0.5 s) give x = 1.00;
Fallout3.esm's 63 (mostly 0.1–0.5 or 0.1–2.0 s) give x = 2.65. Drift: one
gun's own spread of delays and the CSSD mults (1 and 1 in both default
styles) are not carried.

**The NPC cone.** FNV's NPC cone radius is Min Spread + S × 15°, the
player's sway, which our aim model stands for, S × WOBBLE rms, a cone of
radius √3 × WOBBLE × S ([gun spread](../fork/fo4_plan_aim_sway.md#opt-1)).
At Min Spread 0 the two differ by 15 / (√3 × WOBBLE) at every stance and
skill: 1.96 for pistols, 1.97 for rifles, 1.87 for the 4.63 types.
`NpcSway` gives the combat rules perk one Mod Cone-of-fire Mult entry per
gun animation type, for anyone but the player and not on a fixed cone,
multiplying by that ratio. The skill entry already there (`weapon_skills`,
× (1 − 0.005 × skill)) multiplies too, so the NPC cone scales with skill
as FNV's does. Drift: a gun's Min Spread is scaled by the ratio as well
(FNV adds it unscaled), and a fixed cone (shotguns) gets no NPC term.

### <a id="measured"></a>Measured in our build

`tests/story/zz_mechanics/18_npc_gunfire.f4test`: Lucas Simms fights an
unkillable player for 20 s, first with Fallout 3's Chinese assault rifle,
then with its 10mm pistol. The `gunfire` step prints his traced shots
(`weaponFire` anim lines) and his traced hits on the player, per second
and per shot; the original game's driver waits the same 20 s.

Before this change (f3nv-0.27, `temp/test_queue/2026-12-09_112104/fo3_crime`,
the crime case's fight with his own Chinese assault rifle at 68–168
units): 36 shots in 14.1 s (2.55 a second), 25 hits on the player; bursts
0–0.87 s with 1.33–2.76 s pauses, where FNV's rule is 1 s and 1 s.

## Summary for the run session

1. **Offensive drove gunfire too** (fixed in code, [ours](#ours)): the fire
   chance is 1 and the Offensive waits are 0, so a style's Offensive (from
   FNV's melee attack share) no longer changes how often its NPCs shoot.
2. **NPC accuracy**: FO4's engine has no skill term, but the combat rules
   perk's skill entry already scaled NPC cones by skill. What differed was
   the NPC's own wobble (15° at S = 1 against the player's sway); the perk
   now carries it and the style offset is 0 ([ours](#ours)).
3. **Automatic fire** (fixed in code): every burst and pause is FNV's 1 s.
4. **Cover matches in intent**: CSCV 0 when FNV never takes cover; the
   search radius maps onto FO4's 128–4096.
5. **Fallout 3 NPCs ignore WEAP Spread**: Fallout3.esm zeroes the condition
   spread table, so an FO3 NPC's cone is WEAP Min Spread + S × 15°, the
   form `NpcSway` assumes for both games.
