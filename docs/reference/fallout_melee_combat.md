# Melee combat: Fallout 3 / New Vegas against Fallout 4

How each engine decides that an NPC swings, which swing it picks, whether the
swing lands, and what cuts it short. Each rule has its source, what our
converter does (`fo4_import/`), and how sure it is.

**Marks.** ✔ read in code or data. ◇ inferred (a reading of disassembly or a
wiki, not checked against data). Addresses: `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp` matches it byte for byte), `Fallout4.exe` 1.11.240
(`Fallout4.exe.unpacked.exe` is the same build). Fallout 3 shares New Vegas's
combat code; where a Fallout 3 value differs (a setting, a record) it is
named.

## Sources and tools

| Source | Use |
|---|---|
| `references/fnv_decomp`, `py -3.14 -m tools.disasm.fnv_names` | FNV functions by address and name |
| `tes4_export/falloutnv_engine_settings.json`, `fallout3_engine_settings.json` | FNV and FO3 setting defaults (from each GECK) |
| `tools/disasm/ck_settings_dump.py --exe Fallout4.exe.unpacked.exe --pattern "fCombat\w*"` | FO4 setting defaults compiled into the exe |
| `tools/disasm/skyrim_disasm.py --exe`, `skyrim_xref.py --exe` (`--setting-xref`, `--calls`), `ck_strref.py --exe` | FO4 disassembly, setting readers, callers, string users |
| `ck_settings_dump.py --exe CreationKit.exe` | FO4 settings the game-exe dump leaves `no-thunk` (e.g. fCombatAttackStrikeAngleMult 0.67) |
| `D:\SteamLibrary\steamapps\common\Fallout 4\Data\Fallout4.esm` | FO4 records (the `references/Fallout4.esm` text dump cuts binary fields at 100 bytes) |
| `D:\F3NV Work\export\Fallout3.esm`, `FalloutNV.esm` | the source records |

## Fallout 3 and New Vegas

`cpam` is `src/fallout/ai/combat/combatprocedureattackmelee.cpp` in the
decomp. Setting names come from the exe's `.rdata`, since the decomp
names them `originalRuntimeFloatSettingN`. FO3's defaults in
`fallout3_engine_settings.json` match FNV's for every setting below.
Fallout3.exe 1.7.0.4 is not SteamStub-packed (no `.bind` section); read in
Ghidra it matches FNV's roll (0x822070, attack score 0x5bec00, block score
0x5becd0), power roll (0x5bee30), attack pick (0x8229a0), rush (0x820310)
and reach (0x5be9e0) ✔. Two differences: FO3's block anim group is
**0x8B**, and its hit cone has **no ×3 close-range widening** (below).

### When an NPC attacks

| Rule | Source | Mark |
|---|---|---|
| Each combat update runs the attack state machine (0 attacking, 1 blocking, 2 holding, 3 deciding), then one movement mode (choose, reaction, dodge, approach, engage). | `CombatProcedureAttackMelee::Update` 0x9cc240 (cpam:5002), `UpdateState` 0x9cf570 | ✔ |
| The NPC decides only in state 3 and only within reach. | 0x9cc510 (cpam:1731–1778), `IsWithinThreshold` 0x9cefd0 | ✔ |
| **One roll over three weights.** Attack A = (AttackChance + StaggerBonusToAttack if the target recoils or staggers + KOBonus if knocked down + H2HBonus if unarmed + AttackSkillModBase + Mult × skill) × AttackWhileUnderAttackMult if the target is attacking, else NotUnderAttackMult; × AttackDuringBlockMult if the target blocks. | `CalculateWeightedValue` 0x644680 | ✔ |
| A gets +100 when a controller timer passes 5 s, and +100 when the target is not in combat (Actor +0x104, xNVSE `GameObjects.h`) and is not the player. | cpam:1783–1786 | ✔ code, ◇ the timer's meaning |
| Block B = (BlockChance + BlockSkillModBase + BlockSkillModMult × 50 %) × Block(Not)UnderAttackMult × fBlockScoreNoShieldMult (0.5) × (1 if the target attacks, else 0.25). B is 0 when the actor lacks anim group 0xAA, the target is a ranged attacker, or the actor is recoiling or staggered. | `FUN_00644580` (cpam:1787–1802) | ✔ |
| Hold H = max(100 − A − B, fCombatMaxHoldScore 30). | cpam:1803 | ✔ |
| `rand() % (A+B+H)`: below A, attack; below A+B, block (`Actor::SetBlock` 0x894cc0, state 1); otherwise hold (state 2) for CSTD HoldTimerMin–Max. | cpam:1809–1850 | ✔ roll; ◇ hold length is random in that range |
| Reach = WEAP Reach × fCombatDistance (128) × actor scale; unarmed: the race's unarmed reach. Distance is center to center minus both actors' radii. | `GetWeaponReach` 0x9a69c0, `GetDistanceBetweenFacingActors` 0x9a64d0 | ✔ code; ◇ the radii are bound radii |
| Out of reach, a rush attack: 1 s gate, target in the cone, roll under RushAttackChance, a power attack, reach × RushAttackDistMult. | `TryAttackTarget` 0x9cf090 | ✔ |
| **No cooldown between swings.** In state 0 `HandleAttack` (0x9cced0) waits until the attack passes its `a:` key, then decides again at once, so a combo can chain. The gaps come only from hold rolls and holds. | cpam:1873–1887 | ✔ code; ◇ slot state 3 = past `a:` |

Kendall, FO3 `DefaultCombatstyle`, skill taken as 50 %: target not
attacking A 50, B 5, H 45 (50 % attack); radroaches biting A 37.5, B 40,
H 30 (35 % attack, 37 % block, 28 % hold) ✔ (`combat_styles.melee_shares`
reproduces this roll).

### Which attack

| Rule | Source | Mark |
|---|---|---|
| Power or not: `rand() % 100 ≤ PowerAttackChance + StaggerBonusToPower (target recoils/staggers) + KOBonusToPower + FatigueModBase + (1 − fatigue %) × FatigueModMult`. fAIPowerAttack* are not on this path. | 0x9ccb20 → `CheckChanceSuccess` 0x644810 | ✔ |
| Power direction among AttackPower/Forward/Back/Left/Right (groups 92–96) the actor has: weighted by CSTD PowerAttack N/F/B/L/R when CSTD flag 1 is set (it is in `DefaultCombatstyle`, flags 449); else by distance and strafing. | `SelectPowerAttack` 0x9ce870 | ✔ |
| Normal attack: WEAP `AttackAnim` when not 255; else the current sequence's `a:` key picks AttackLeft (`a:l`) or AttackRight; mid-combo `a:3`…`a:8` pick Attack3–8. | 0x9ccb20 | ✔ |
| `_A`/`_B` variants | not found | — |

### Whether a swing lands

| Rule | Source | Mark |
|---|---|---|
| One test at the hit event, against one target, not a sweep: `Actor::ProcessQueuedHit` → `findTarget` → `CombatHit` → `HitMe`. | 0x8ba600 → 0x899200 → 0x8990f0 → 0x899cb0 → 0x89a760 | ✔; ◇ the `Hit` text key sets the event |
| An attacker with a combat target can hit only that target, in the cone and in reach; otherwise the swing misses. | 0x9a60e0 | ✔ |
| Cone: half-angle fCombatHitConeAngle 35, ×3 under 128 units (2D), ×fCombatDeadActorHitConeMult 2 on a dead target. **FO3** (0x83c660, decompiled): 35°, × the dead-actor mult on a down target, **no distance term**; the player's angle is measured from the weapon's ProjectileNode. | `IsTargetInCone` 0x9a6ae0 | ✔ |

### What interrupts a swing

| Rule | Source | Mark |
|---|---|---|
| A blocked hit (hit data +0x24 > 0): the defender plays BlockHit (0xAB, action 7); the **attacker** plays Recoil (0xAC, action 8), or blends its attack out if it has no Recoil. | `HitMe` (actor.cpp:129826), 0x894d90, 0x894e90 | ✔ |
| A blocker leaves block when its timer ends, or early when its target recoils. | 0x9ccfb0 (cpam:2150) | ✔ |
| **An unblocked hit plays no flinch on the victim.** `HitMe` plays no Recoil or Stagger: only knockback on furniture or a perk roll, a hit-reaction idle for a crippled limb, a ragdoll push for low-process actors. A radroach bite (FO3 CrRadroach AttackDamage 3) cannot stop a swing, short of a crippled limb or fatigue knockout. | `HitMe` read whole | ◇ (from paths absent) |


## Fallout 4

RVAs in `Fallout4.exe.unpacked.exe` 1.11.240. Setting defaults are the
exe's (`ck_settings_dump.py` on the CK); Fallout4.esm overrides
`fCombatDistance` to **141**.

### When an NPC attacks

| Rule | Source | Mark |
|---|---|---|
| The melee behavior tree: `Melee Context` → `Attack Repeat` → `Attack Selector` over `Special Attack`, `Attack` (a chance test, then CombatBehaviorAttack), `RetargetAttack`, `Attack Idle` (wait fCombatMeleeIdleTime **0.25 s** while ready), `Attack Idle Quick` (0.05 s). | builder 0xf7f380 (node names are its string literals) | ✔ nodes; ◇ child order (from append order) |
| **One attack roll per pass**: attack when `chance ≥ rand01()`, else idle 0.25 s and loop. | 0x85feb0 | ✔ |
| Chance = lerp(fCombatAttackChanceMin 0.025, Max 1.0, CSGD Offensive × a group factor 0x101b1e0); × max(CSME Attack Staggered, Power Attack Staggered) when the target is staggered; × fCombatAttackChanceBlockingSwingMult 0 or lerp(BlockingMultMin 0.2, Max 0.67) when the target blocks; × CSME +0x74 within fCombatAttackWhenIncapacitatedTimeLimit 1 s of the attacker's own incapacitation; × 0.25 / 0.125 for crippled limbs; × a ramp from 1 to fCombatAttackChanceLastAttackBonus 1.5 over 5 s since the last attack. | 0x101c700 | ✔ lerp and settings; ◇ the group factor |
| CombatBehaviorAttack runs only when the actor is ready (attack state 0 or 4, 0xcd2470); it calls the chooser, starts a combat line, and finishes when the attack state returns to 0 or 4, stamping the last-attack time. | Enter 0xf7da50, Update 0xf7dd50 | ✔ |
| fAIPowerAttackNPCChance (20) and the other fAIPowerAttack* have no readers. | `skyrim_xref.py --setting-xref` | ✔ |

### Which attack

| Rule | Source | Mark |
|---|---|---|
| The chooser pools the race's (or NPC's) ATKD entries whose cooldown has passed and whose weight is over 0, picks by running sum, and **tries** each pick in turn: cone, reach, then the ATKD event sent as an action, which the graph may refuse; then the next. On success the entry's cooldown = its Recovery Time. | 0xf7b5c0; cone 0xef2f90; reach 0xf7be70; action 0xe6efe0, 0xe6f290 | ✔ |
| **Chooser cone: \|facing + attack angle − bearing\| ≤ strike angle × fCombatAttackStrikeAngleMult 0.67**: 23.5° for every HumanRace entry. | 0xf7ba82, 0xef3030 | ✔ |
| Power attacks are entries like any other: no separate power roll, no charged hold for NPCs. | chooser fields | ✔ |
| HumanRace `meleeattackStart` (the plain swing) has Recovery 3.0 s, every other entry 0 (table below). | Fallout4.esm | ✔ |

### Whether a swing lands

| Rule | Source | Mark |
|---|---|---|
| Reach = fCombatDistance × the weapon's reach, or the race's unarmed reach without a weapon. | 0xccda47 → 0x6cb8f0 | ✔ |
| At `HitFrame` (HitFrameHandler 0xdfcd90), one target: the combat target if within reach and the strike-angle cone at mult 1.0 (35°); else the best-angled actor near. A reach-and-angle test, not a physics sweep. | 0xcd2aa0, 0xef0db0, 0xcd7670 | ✔ |
| `preHitFrame` (AnticipateAttackHandler, 0xcd2920's one caller 0xdfce28) writes a position into the **attacker's** combat data (reader not traced), then picks the would-be victim (combat target, else the best-angled actor near). **Only a victim already blocking** (`IsBlocking`, 0xca6820) that passes the cone test 0xef2f90 at mult **1.0** (0x2929458; not the Anticipate settings) performs ActionBlockAnticipate (0xdc0250, 0xcd2a4f). It never starts a block; Fallout4.esm has no IDLE for ActionBlockAnticipate, so vanilla plays nothing ◇. | 0xdfce10 → 0xcd2920 | ✔ |

### Graph events

The engine binds handlers by class name; `initiateStart`, `recoilStop`,
`staggerStop` and `weaponDraw` are not strings in the exe ✔, so which event
reaches which handler is graph data.

| Event | What the engine does | Mark |
|---|---|---|
| `weaponSwing` | attack state := 2 (WeaponSwingHandler 0xdfc550) | ✔ |
| `HitFrame` | the hit; attack state 2 → 3 | ✔ |
| `AttackWinStart` | attack state := 4, the next-attack window (0xdfc630) | ✔ |
| `attackStop` | attack state := 0 (0xdfc6d0) | ✔ |
| `recoilStop` | clears the recoil flags, Actor +0x134 bits 6–7 (0xdfc730) | ✔ |
| `staggerStop` | clears the staggered flag, +0x134 bit 9 (0xdfce40) | ✔ |
| `attackRelease` | **sent by the engine** when it interrupts an attack: 0xcdab40 sends `attackRelease` for a melee weapon whose instance flag bit 15 is set, else `attackStop`; reached through 0xcce060 → 0xcda470 (12 callers) | ✔ routine; ◇ which caller fires in D1 |
| `initiateStart` | none in the engine; raised by the graph on the return to the ready stance (clips below) | ◇ |

### What interrupts a swing

| Rule | Source | Mark |
|---|---|---|
| **Every hit with stagger over 0 staggers**, unless the victim is already staggered: the hit handler applies HitData stagger (+0xac) when `rand % 100 < iStaggerAttackChance` (100), setting graph variable `staggerMagnitude`; it lasts at most fStaggerMaxDuration 3 s. No size filter. | 0xcd3178–0xcd4234, 0xc92870 | ✔; ◇ whether the graph cuts an attack already swinging |
| Fallout4.esm `UnarmedRadRoach` (000C2C34) and `TireIron` have Stagger **Small** (1). | WEAP DNAM +124 | ✔ |
| Blocking is its own tree (CombatBehaviorTreeBlock), which **polls the attacker** rather than waiting on `preHitFrame`: its node (0xf22bcd) starts a block when the attacker's swing is aimed at it within strike angle × fCombatBlockStrikeAngleMult 0.9 (0xef2f90, the same test the `preHitFrame` handler calls at 0xcd29d5) and the attack is anticipated: within angle × fCombatAnticipateAttackStrikeAngleMult 1.25 and reach × ReachMult 1.5 + both radii (0xef1280). Chances lerp(min, max, CSTY Defensive Mult) (0x101b140): BlockAttackChance 0–1, BlockThreatChance 0–1, BlockChance 0–0 (× fCombatBlockChanceWeaponMult 0.25 unarmed), StartDistance 32–192 + reach, StopDistance 128–384 (exe defaults). | 0xf22bcd, 0xef2f90, 0xef1280, 0x101ca90 | ✔ code; ◇ node roles, ESM overrides |
| **What starts a recoil**: only the hit function 0xcd2ca0 calls `Recoil` 0xc92810 (ActionRecoil, or ActionRecoilLarge with its second argument; sets +0x134 bits 6–7). (a) 0xcd42b6: when the hit's percentBlocked (HitData +0xA0) is over 0, the **victim** performs ActionBlockHit (0xc92740) and the **attacker** recoils, unless the hit came from a projectile, is a bash (+0xC4 bit 15) or the victim is dead. (b) 0xcd3d70: a timed bash (bit 16) recoils the victim (large) instead of staggering it. percentBlocked is set only in HitData populate (0xe38a00), when the victim's graph variable `IsBlocking` is true, the cone holds and the hit has no stagger. Fallout4.esm: ActionRecoil → IDLE `MeleeRecoil` (`Recoil01`, MeleeBehavior.hkx); ActionBlockHit and ActionRecoilLarge have no IDLE. `recoilStart` is not a string in the exe. | 0xc92810 (2 callers), 0xcd4230–0xcd42b6 | ✔ |

## Records the case uses

Officer Kendall (`CG04Vault101Security02`, 0006490F) ✔:
- FO3: level 2, Strength 1, no `ZNAM`; his traits are his own (template
  flags 0xC0: Model/Animation and Base Data only), so he fights with FO3's
  `DefaultCombatstyle` (0x3D).
- Weapon `WeapPoliceBaton` (00004345): one-hand melee (`DNAM.FalloutAnimType`
  1), Reach 1.0, Speed 1.0, Damage 4, `AttackAnim` 255 (default),
  `AnimAttackMult` 1.0, 25 AP.
- FO3 `DefaultCombatstyle`: AttackChance 40, BlockChance 30,
  PowerAttackChance 25, IdleTimer 0.5–1.5 s, HoldTimer 0.5–1.5 s,
  DodgeChance 75, AttackSkillModifierMult 20, AttackWhileUnderAttackMult
  0.75, PowerAttackFatigueModBase 5, Mult −10.

Ours ✔ (main checkout, built from `fo4_import/data/replacements.json`
`weapon.one_hand`): the baton is a copy of Fallout4.esm `TireIron`
(00185D25): animation type 1 (OneHandSword), Speed 1.0, Attack Delay 0,
flags 0x100. Its Reach 0.8 (113 units at 141) and Damage 12 are written
over by FNV's: Damage 4, Reach 1.0 × 128/141 = 0.908, 128 units
(`equipment.melee_reach`).

HumanRace's attack list (Fallout4.esm, ATKD per xEdit's layout) ✔. Every
entry has strike angle 35 and attack angle 0 unless named:

| Event | Chance | Flags | Recovery (s) | Note |
|---|---|---|---|---|
| `meleeattackStart` | 1 | — | **3.0** | the plain swing |
| `meleeattackLeftStart`, `RightStart`, `ForwardStart`, `BackStart`, `SneakStart`, `StartStagger` | 1 | — | 0 | |
| `meleeattackBehindStart` | 1 | Rotating | 0 | attack angle −180 |
| `meleeattackStartPower`, `PowerStart`, `PowerLeftStart`, `PowerRightStart`, `PowerBackStart`, `PowerForwardStart`, `PowerForwardShortStart`, `PowerSneakStart` | 1 | Power | 0 | damage ×1.5, stagger offset 1 |
| `meleeattackSprintStart` | 1 | Power | 0 | damage ×1.5, AP ×0.5 |
| `meleeAttackBashStart` | 1 | Bash | 0 | |
| `meleeAttackGun` | 1 | Power | 1.0 | gun bash, AP ×0.25 |
| `meleeAttackRipperStart`, `RipperSneakStart` | 1 | Continuous | 0 | |
| `meleeAttackShredder`, `meleeAttackGunSynth`, `meleeattackParalyzingStart`, `meleeAttackBayonet`, `meleeAttackPowerGun` | 0 | | | off |
| `MeleeBaseState to BerserkEnter.hkt` | 1 | — | 0 | |

## FO4's one-hand melee clips

Third-person `meshes\actors\character\animations\1hm\` in `Fallout4 -
Animations.ba2`, annotation times in seconds from the clip's start ✔ (read
with `external/pynifly_hkx/anim_fo4.fo4_animation_header`):

| Clips | Length | `weaponSwing` / `preHitFrame` | `HitFrame` | `attackWinStart` | `attackStop` |
|---|---|---|---|---|---|
| `attackstandinga`/`b`, `attackleft*`, `attackright*`, `attackforward*`, `attackbackward*` | 1.77–1.87 | 0.30–0.33 | 0.47–0.50 | 1.1 | 1.2 |
| `attackstandingpower`, `attackforwardpower`, `attack*powerfromrunning` | 2.17 | 0.667 | 0.833 | — | 2.1 |
| `attacksprinting` | 1.47 | 0.267 | 0.433 | 0.733 | 1.2 |
| `attack180behind` | 1.87 | 0.333 | 0.5 | 1.333 | 1.333 |

So a normal swing takes 1.2 s from start to `attackStop` and a power swing
2.1 s; between the attack clip's start and `weaponSwing` lie only 0.3 s or
0.67 s.

## FO3 and FNV one-hand melee clips

`meshes\characters\_male\1hmattack*.kf` from the exported Fallout3.esm and
FalloutNV.esm, text-key times in seconds (`fo4_import.havok.kf_cache.decoded`)
✔. FO3 and FNV are the same except FNV's FXSwingKnife sound keys and its
custom power clips:

| Clips | Length | Hit | Next swing (`a:` key) | End |
|---|---|---|---|---|
| `1hmattackleft_a`/`_b`, `leftup`/`leftdown` `_a`/`_b` | 1.10 | 0.20 | `a:R` 0.40 | 1.10 |
| `1hmattackright_a`/`_b`, `rightup`/`rightdown` `_a`/`_b` | 1.13 | 0.30 | `a:L` 0.43 | 1.13 |
| `1hmattackpower` | 1.20 | 0.57 | — | 1.20 |
| `1hmattackforwardpower` | 1.60 | 0.67 | — | 1.60 |
| `1hmattackleftpower` / `rightpower` / `backpower` | 1.37 / 1.23 / 1.27 | 0.63 / 0.27 / 0.57 | — | |
| FNV `1hmattackcustom1`/`2`/`3power` | 2.00 / 2.33 / 1.60 | 0.57 / 1.10 / 0.67 | — | |
| `1hmattackspin(up/down)` | 0.87 | Fire 0.43 | Loop 0.60 | |

FNV decides again once an attack passes its `a:` key (`HandleAttack`,
above), so an alternating left/right chain hits every **0.33–0.50 s**. FO4's
clips hit at 0.47–0.50 s and open the next attack at `attackWinStart` 1.1 s
(`attackStop` 1.2 s), so at best about **one hit per 1.6 s**.

**`initiateStart` is not in these clips.** Of 400 files in the archive
holding the string, 34 are graphs under `meshes\actors\character\behaviors`;
the clips that carry it as an annotation are first-person and gun clips
(a gun's ready and reload clips). In Kendall's trace it comes with every
`weaponDraw`, right after `attackStop`, and with `staggerStop`: it marks the
graph's return to the weapon-ready stance ◇ (from the trace's order; the
graph itself is not read yet). The 0.7–2.2 s from `initiateStart` to
`weaponSwing` is therefore mostly time spent standing ready before the
attack clip starts: at most 0.67 s of it is the clip's own wind-up.

## D1 measured: Kendall's swings, original against ours

From `temp/fights/` (main checkout) ✔.

**TTW (3 runs).** Kendall hits a radroach 8, 8 and 10 times (`onhit`
events, attacker 064912) over 10.5, 10.7 and 6.6 s: 0.75–1.5 hits a
second. Gaps between his hits run 0.31–3.1 s, a third of them 0.31–0.42 s.

**Ours (9 runs, `fo4_*.log`).** His graph events cut at each
`initiateStart` give 49 ready-to-ready cycles:
- 25 reach `weaponSwing`, 23 of them `HitFrame`. Ready to `weaponSwing`
  takes 0.55–2.2 s: 1.5–2.2 s for the first swing after drawing (every
  run), mostly 0.55–1.3 s later on. Four of these cycles end in the block
  and recoil events below after their swing.
- 8 never swing and run `recoilStop`, `attackRelease`, `recoilExit`,
  `AttackWinStart`, `blockStop`, `attackStop` in some order, 0.6–3.5 s
  long; 2 end in `staggerStop` and 4 in `attackStop` with no swing.
- The other 10 are empty or weapon sheathes after the fight.

Ruled out by runs (see `docs/fork/fo4_found_differences.md#d1`): NPC
health, bite pace, bite stagger, and FO3's 31% power-attack share on human
NPCs (three runs, all worse: Kendall killed 0–1 and died at 9–11 s;
reverted). The reach fix (WEAP Reach × 128/141) stays.

So of 39 cycles in the fight, 14 never swing: Kendall's HitFrames are lost
to cycles that never swing and to slow cycles, not to swings that miss.
Over a fight he reaches `HitFrame` about once every 1.7–4.5 s (runs 6 and 4), against TTW's
0.75–1.5 hits a second. These cycles carry the block and recoil events of the
graph's block and recoil states (`1hm\block.hkx` raises `blockStop` at
1.0 s; `1hm\recoilright.hkx`, 1.5 s, has no annotations) ◇. The engine
recoils an attacker only when **his** hit lands on a target whose graph is
blocking ✔ (row above); radroaches have no block, so his recoil events come
from inside his own graph (for example out of his block state) ◇.

## What the trace can and cannot show

The FO4 trace (`TES4Polyfill.psc` `TraceAnimEvents`) registers 34 graph
events, `meleeattackStart` among them. A Papyrus animation event fires only
for an event the graph raises, so the attack event the AI sends never
appears ✔ (no run logs `meleeattackStart`); the trace cannot say which of
the entries above Kendall picked. Nor does it log facing, so the cone below
is not seen at work in the trace.

## Side by side, and what we convert

| Rule | FO3 / FNV | Fallout 4 | Ours (`fo4_import/`) |
|---|---|---|---|
| Decision pace | a roll each time the attack state reaches 3; hold 0.5–1.5 s on a hold roll; no cooldown | a roll every 0.25 s while ready | Offensive from FNV's attack share (`combat_styles.converted_values`): Kendall 0.487, chance 0.50 before the group factor |
| Block | 37 % of Kendall's rolls while the radroaches bite; a blocked bite sends the **radroach** into Recoil | its own tree, polling the attacker's swing (angle and reach, row above) ✔ | Defensive = FNV's block share, capped at Offensive: Kendall 0.374 |
| Power share | PowerAttackChance + fatigue mods (Kendall ≈ 30 %) | weight of power entries in the pool (HumanRace: 10 of 21 enabled) | HumanRace's list as it is (FO3's share tried, reverted) |
| Plain-swing cooldown | none | `meleeattackStart` Recovery 3.0 s | vanilla's 3.0 s |
| **Cone to start a swing** | none: within reach is enough | **23.5°** (35 × 0.67) | vanilla's |
| **Cone to land a swing** | 35°, **105° within 128 units** | 35° | vanilla's |
| Reach | WEAP Reach × 128 (baton 128) | WEAP Reach × 141 | Reach × 128/141 (`equipment.melee_reach`): baton 128 |
| Being bitten | no flinch | staggers on any stagger over 0 (bite: Small) | none: every converted attack has Stagger Offset −7 ([hit reactions](fallout_hit_reactions.md#ours); offset −1 was tried for D1 and reverted, then FO3/FNV made the rule) |

## D1: what explains Kendall's slow fight

The engine reading narrows D1 to three rules, most likely first:

1. **The 23.5° cone before a swing starts.** FNV's NPC swings whenever the
   target is in reach, and lands it within 105° at that distance. FO4 does
   not start a swing until the target is within 23.5° of his facing, then
   needs it within 35° at `HitFrame`. Three small radroaches at 74–93 units
   leave that cone often, so he stands ready, rolling every 0.25 s while he
   turns ◇ (no facing angle in the trace).
2. **Blocking.** 8 of his 39 cycles are block-and-recoil cycles with no
   swing, and 4 more end in one ✔ (trace). FNV blocks about as often, but a
   blocked bite there sends the radroach into its recoil, and **FO4 does the
   same** (0xcd42b6 recoils the attacker) ✔; in ours the cycle ends in
   Kendall's own recoil events, which the engine did not send: his graph
   runs them ◇.
3. **The 3 s cooldown on `meleeattackStart`**, and the graph refusing
   other entries, for example while he draws (fits the 1.5–2.2 s before
   every first swing ◇). FNV has no cooldown. The tree itself has **no
   first-swing wait** (no setting for one ✔; the attack roll before Attack Idle ◇
   from build order), and the
   last-attack ramp raises the chance after a pause.

Bite stagger is smaller: 2 cycles end in a stagger alone.

**The clips set a floor before any AI rule.** FNV's alternating chain hits
every 0.33–0.50 s, matching TTW's shortest gaps between Kendall's hits
(0.31–0.42 s). FO4's clips allow at best about one hit per 1.6 s (about 0.6
a second), below TTW's slowest run (0.75 a second); our best run (one
`HitFrame` per 1.7 s) is already at that floor. So the clips account for a
3–4× gap, and the three rules above explain the rest (our 4.5 s runs).
Lever, not built: play FNV's own attack clips converted, as the gun and idle
clips are, with `HitFrame` at Hit and the next-attack window at `a:`.

### Summary for the run session

- Kendall's swings land (23 of 25 reach `HitFrame`); he lacks swings:
  14 of 39 cycles have none, and starting one takes 0.55–2.2 s.
- FO4 starts a melee attack only with the target within 23.5° of the
  attacker's facing (ATKD Strike Angle 35 × fCombatAttackStrikeAngleMult
  0.67). FNV checks no cone to decide and lands within 105° inside 128
  units. Levers: ATKD Strike Angle on the NPC's attack list, or the setting.
- FO4 blocks from a separate tree prompted by each incoming attack. A run
  with Defensive 0 on Kendall's converted style measures its share.
- `meleeattackStart` waits 3 s between uses; FNV has no wait. Lever:
  Recovery Time 0 on the NPC's copy of the list (`creature_attacks.with_attacks`).
- FO4's engine recoils the **attacker** of a blocked hit, as FNV does
  (read in the exe); `preHitFrame` never starts a block. Kendall's recoil
  events with no blocked swing come from his own graph ◇: read
  `MeleeBehavior.hkx`'s block and recoil states next.
- Still unknown: whether a Small stagger cuts a swing already under way.
