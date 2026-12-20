# V.A.T.S.: Fallout 3 / New Vegas against Fallout 4

What an attack costs in Action Points, how the pool fills, how the hit
chance per body part is computed, how time and the player's damage change
while shots play, and how criticals tie in. Criticals outside V.A.T.S. are
in [fallout_injury.md](fallout_injury.md#criticals).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**; FO3's own plugin values are given
where they differ. Fallout3.exe 1.7.0.4 was read only where a row cites it.

## Action Points

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Pool | Agility × fAVDActionPointsMult + Base: **65 + 3 × AGI** (FO3 65 + 2 × AGI) (`FUN_006439d0`, `aiformulas.cpp:274`) | **60 + 10 × AGI** (65 + 2 × AGI) (0x6c9d50) | ✔ |
| Regen | fActionPointsRestoreRate × dt, perk entry 0x27, × AV 0xC ◇ (max AP): **0.06** × max per s (FO3: **a flat 4.0 AP a second**, Fallout3.esm fActionPointsRestoreRate 4 (exe 1) × dt, no perk entry and no max-AP term: Fallout3.exe 1.7.0.4 0x7f1ce0, getter 0x57ac30 ✔) (0x88b660, `actor.cpp:144958`); none while a queue is set ◇ | per s: ActionPointsRate × 0.01 × **max AP** × ActionPointsRateMult × 0.01, × fCombatActionPointsRegenRateMult 0.75 in combat (0xcc8e68–0xcc928e) ✔; ActionPointsRate is a hard-coded AV (0x2D8, no AVIF) whose base is HumanRace's PRPS **6.0**, ActionPointsRateMult defaults to 100, so **6 % of max a second**; fActionPointsRestoreRate **4 (1)** has no live reader (0x6f7b60 is never called); regen delay up to 5 s (0xd0d3c0) | ✔ |
| Attack cost | The weapon's AP if set, else `fActionPointsAttack<class>` by animation type, then perk entry 0x28 (`GetObjectValue` 0x66dce0; class map `actionpoints.cpp:77`). Unarmed 22, one-hand melee 15, two-hand 30, pistol 20, rifle 25, handle 20, launcher 40, grenade 35, mine 10. Types 12 and 13 have no such setting, but all 25 weapons of those types in the 16 FO3 and FNV plugins set their own AP ✔ | V.A.T.S. cost (0x6f7900, its one caller 0xb1a2e3): the WEAP instance's Action Point Cost (+0xF4), no weapon fActionPointsAttackUnarmed 1; guns as is; melee and thrown × fActionPointsVATSMeleeMult **1 (5)** (power × fActionPointsPowerAttackMult 1.5); then perk entry 0x4f, ÷ a caller value ◇ ✔. (7 + 0.1 × weight) × fPowerAttackActionPointsPenalty 5, bash 5, power bash 10, entry 0x1b (0x6cbca0) is **real-time power-attack AP**, not V.A.T.S. ✔ | ✔ |
| Burst | An automatic fires fire rate × fVATSShotBurstTime 0.43 shots per attack (long burst 1.75 (0.75)) (`GetBurstShotCount` 0x7f5050) | — not read | ✔ |

## Hit chance

**FNV** `GetHitChance` 0x646f70 (`combatformulas.cpp:1948`) ✔:

- Guns: the spread cone's radius at the target, r = tan(spread ×
  fVATSSpreadMult **1.1 (1)** (FO3 0.5)) × distance; target area =
  size² ÷ 3; ratio = min(area ÷ πr², fVATSRangeSpreadMax **100 (2)** (FO3
  3)); chance = HitChanceMult × visibility term × ratio × the part's to-hit
  chance. Which caller value is "visible" ◇.
- Thrown: range falloff plus fVATSSkillFactor × skill; a crippled arm costs
  fCrippledArm1HSpreadPenalty.
- <a id="stealth"></a>Stealth: × fVATSStealthMult 0.5 when the **target's
  Chameleon** (AV 49) or the **attacker's Invisibility** (AV 48) is above 0,
  unless the player has perk entry 0x45 (`combatformulas.cpp:2093–2105`) ✔.
  It is a cloak term, not a sneak term: sneaking, light and detection play
  no part. The Stealth Boy and every cloak in the 16 ESMs are Chameleon and
  no effect is Invisibility ([stealth field](fallout_stealth_field.md)), so
  in practice only a cloaked target (a Stealth Boy user, a nightkin) halves
  the chance; the player's own Stealth Boy does not.
- **Cap fVATSMaxChance 95.** Perk entries 8 and 0x21; 0 when the target is
  out of reach (`CalculateVATSChance` 0x7f1290).
- Melee: "assume 100 %" within fVATSMeleeMaxDistance 300, then the 95 cap;
  the body part is random (`vatsmenu.cpp:2014`).

**FO4** 0x6cc7d0 ✔: chance = (Perception × **0.004 (0.035)** + weapon
accuracy × **0.03 (0.007)** + **0.05 (0)**) × arm term × part visibility ×
(**0.075 (0.031)** × part to-hit + offset) × (distance term × **3 (1)** +
**0.05 (0.001)**) + offset. Weapon accuracy is the aim model's cone (0x6cade0,
perk 0x86); the arm term falls 0.5 per crippled arm; the distance term is
1 − d ÷ (1.25 × range), at least 0.05. Perk entries 0x7a, 0x7b. Melee: 0
beyond fVATSMeleeMaxDistance (400), else flat ◇. Clamped to 0.01–1.0.
**fVATSMaxChance has no reader**: no 95 % cap found. Nor do fVATSStealthMult,
fVATSSpreadMult or fVATSRangeSpreadMax: no code reads their values, only the
static initializers touch the setting objects (`skyrim_xref.py`) ✔, and
0x6cc7d0 has no cloak term ✔. Perk entry 0x7b (Mod VATS Hit Chance) is
applied with the player alone (0x6ccac8: 0x618860(0x7b, player, &chance)),
one condition tab, as all 4 of Fallout4.esm's uses have: no condition can
test the target there.

**Distance.** FNV's gun chance falls with the square of distance (target
area over the spread cone's area, capped at fVATSRangeSpreadMax × the
part's chance), so it holds near the cap until the cone outgrows the
target, then drops fast. FO4's falls linearly: 1 − d ÷
(fVATSChanceWeaponDistanceMultiplier 1 × the weapon's range), at least
fVATSChanceDistanceTermMin, plus a cone bonus (the multiplier read at 0x6cc955) ✔. No
setting maps one onto the other.

## While shots play

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Time | Playback at the camera shot's value or fVATSPlayerTimeUpdateMult **6 (3)** (`GetModeTimeMultiplier` 0x9c8cc0); target select pauses outright (`VATSMenu` 0x420 enters `InterfaceManager` `mode == 5` at `interfacemanager.cpp:2617–2625` / `f3blk_00620000_o2.cpp:26822`, setting `DAT_011dea2b = true` in `MainLoop` 0x0086e650 so `main.cpp:528` passes `0.0` delta time and `main.cpp:8954` skips world update) ✔ | **World time in target select = fVATSTimeMultTargetSelect 0.04 (0.08)**. The V.A.T.S. menu's state table (0x2541230, stride 0x18, read through pointers, so the xref tool misses it) gives states 3 and 4 that setting, state 2 a ramp from fVATSTimeMultEnter 1.0 over fVATSEnterSec 0 (INI), state 6 a ramp over fVATSExitSec 0 to state 8's fVATSTimeMultExit 1.0. Each frame 0xb1d890 eases toward the state's value and calls 0xc4b6f0 (0xb1d985), which queues task 0x68; its handler (0xc4fc09) calls 0xe5b770, which sets the global timer multiplier (0x165bae0, BSTimer 0x339f420) and VATS +0x84 / +0x88 (magicTimeSlowdown, playerMagicTimeSlowdown 1.0) ✔. Leaving resets to 1.0. The same setting also sets the player's apRateMult (setting × 100, 0xb16c7f) ✔. The player runs at real time ◇ (0xe5b830 divides by the slowdown; callers not read). Target select is not a V.A.T.S. mode: VATS +0x40 is None or Playback, and the camera transition 0xe642e0 (0.001 while the camera moves, else the camera shot's value) runs in **playback only** ✔ | ✔ |
| Player's damage taken | × fVATSPlayerDamageMult: **FNV 0.75, FO3 0.1** (1.0) (0x9b5a30) | × 0.1 while V.A.T.S. is active (0xe58990) | ✔ |
| Miss on a high chance | **Rolled once per shot as it is queued**, against the part's chance (`vatsmenu.cpp:2147`, `RandomBoolean` 0x4dff00, into the command's success flag); a success still fails if the target is no longer detected (0x9c8e00). How wide a miss goes was not read | **Rolled once per shot before firing**: hit = rand01 ≤ the body part's chance (0xb19d30, 0xb1a4d4–0xb1a4e2, again 0xb1a72d), stored as bit 7 of the command (0xb16d8a). The shot is still fired: a hit narrows spread × fVATSConeOfFireMult 0.2 (shotgun 0.8); a miss aims just outside the target, within fVATSProjectileMissLimitDeg 5° (0xe5c4da–0xe5cb81). A second path (0xb1f609) always hits ◇ (the critical). fVATSMaxChance, HitChanceMult and the Range/Spread settings are never read | ✔ / ◇ |
| NPCs | Only the player uses V.A.T.S. | Same | ◇ (code read reads only the player) |

## Criticals

FNV adds fVATSCriticalChanceBonus **5 (15)** (FO3 15) to the critical
chance of a V.A.T.S. hit (`CheckCriticalStrike` 0x9b7060) ✔. FO4 instead
charges a critical meter per V.A.T.S. hit: AV ◇ Luck × fVATSCriticalChargeMult
**1.5** + fVATSCriticalChargeBase **5** + the weapon's CRDT Crit Charge
Bonus × fVATSCriticalChargeBonusMult **1.0** (not in the plugin), then perk
entry 0x77, up to 100 (0x6cf4b0) ✔.

## Side by side, and what we convert

| Rule | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Attack AP | WEAP AP, else class setting | WEAP AP | FNV's (`weapon_vats.ap_cost`); its `AP_CLASS` rows for types 12 and 13 are never used: every such weapon sets its own AP |
| AP pool | 65 + 3 × AGI (80 at AGI 5) | 60 + 10 × AGI (110 at AGI 5) | **FO4's**: nothing converts fAVDActionPoints* |
| AP regen | 0.06 × max per s; FO3 a flat 4 per s | 0.06 × max per s, × 0.75 in combat ✔ | FO4's 6 % of max, with fCombatActionPointsRegenRateMult 1 (FNV's in and out of combat); FO3's flat 4 has no setting: 4.0–5.1 per s on FO3's pool ([carried settings](../fork/fo4_combat_feel.md#carried-settings)) |
| Hit chance | spread area against target size, a cloaked target × 0.5, cap 95 | Perception, accuracy, part, distance; no cap | FO4's, plus a skill term on perk entry 123 (0x7b) (`fo4_combat_feel.md`); FNV's cloak term and cap in F3NV.dll ([below](#vats-ours)) |
| Time in target select | paused ✔ | × 0.04 (fVATSTimeMultTargetSelect) ✔ | FO4's 0.04: nothing written since D63 (D63 first read the setting as AP regen only; it is the time too, as the Time row above reads) |
| Player damage | FNV 0.75, FO3 0.1 | 0.1 | The source plugin's (`combat_feel.fo4_settings`) |
| V.A.T.S. crits | + 5 % (FO3 + 15 %) | critical meter | FNV's bonus in the combat perk (`criticals.py`); meter hidden, Base and Mult 0 (`combat_feel.CRIT_CHARGE`) |

<a id="vats-ours"></a>**The cap and the cloak term (F3NV.dll 7, `vats.cpp`;
in code, not built or played).** FO4's hit chance (0x6cc7d0) has one
caller (0xb18b9c), which adds the part's perk bonus (entries 0x6d, 0x6f,
kept at part +0x30) and clamps to 1. Its gun path applies Mod VATS Hit
Chance (0x7b, our FNV entry 8) at 0x6ccac8, with the target in rbp all
through the function; its melee path applies no chance perk. F3NV.dll
sends the 0x7b call through a stub passing rbp. There it multiplies the
chance by fVATSStealthMult (0.5 in both games) when the target is an actor
with Invisibility above 0, then caps it at fVATSMaxChance ÷ 100 (0.95), and
then lets the perk apply. That is FNV's order: cloak, cap, then perk entry 8
(`combatformulas.cpp:2093–2107`, `vatsmenu.cpp:5574`). The caller's call
applies the same rule to a melee chance. FO4's Chameleon and
Invisibility both raise Invisibility (0x2f3), so the Stealth Boy, nightkin
and Anchorage armor cloaks count. FNV's attacker-Invisibility case is left
out: in FO4 the player's own Stealth Boy raises the same value, and FNV
never halved for it ([stealth](#stealth)).

Perk entry 0x45 (Enhanced Sensors, FalloutNV.esm 15C60E and Lonesome
Road's NVDLC04EnhancedSensors, the only two in the 16 ESMs) skips the
halving. It converts as a stat entry: Set Value 1 on the helper's
`VatsSeesCloaked` (0x846, `perks.STAT_ENTRIES`), which the DLL reads on the
player. F3NV_NewGame hands the settings and the two actor values to
`F3NV_Combat.SetVatsRules` on every load (`combat_perk.vats_rules`), and it
only does so from plugin version 7 on. Until then FO4's chance applies.

## Summary for the run session

1. **The hidden crit meter still fills.** `CRIT_CHARGE` zeroes only Base
   and Mult; `weapon_vats.critical_data` writes FNV's Crit % Mult into
   CRDT Crit Charge Bonus, and fVATSCriticalChargeBonusMult stays 1.0, so
   each V.A.T.S. hit adds about 1 (plus perk entry 0x77). Lever: also write
   fVATSCriticalChargeBonusMult 0. Whether a full hidden meter can be spent
   was not checked ◇.
2. **AP pool and regen are FO4's**: 110 AP at Agility 5 against FNV's 80,
   regen 6 % of max a second in both (read in the exe), so 6.6 per s at 110
   AP against FNV's 4.8 at 80, and FO4 × 0.75 in combat (FO3 4 flat). Lever:
   write fAVDActionPointsBase 65 and Mult 3 (FO3 2) and
   fCombatActionPointsRegenRateMult 1; fActionPointsRestoreRate does
   nothing in FO4.
3. **No 95 % cap and no cloak halving in FO4**; FNV's spread-area model
   is replaced by FO4's terms plus our skill term. No setting or perk entry
   can add either: FO4 reads none of fVATSMaxChance, fVATSStealthMult,
   fVATSSpreadMult, fVATSRangeSpreadMax, and Mod VATS Hit Chance only
   multiplies and cannot see the target (one tab). FNV's halving is for a
   cloaked target, not for sneaking ([stealth](#stealth)). The cap and
   the cloak term are now DLL code (D16, [ours](#vats-ours)); the
   spread-area model stays FO4's.
4. `AP_CLASS` types 12 and 13 differ from FNV's class map, with no effect:
   no weapon of those types (25 in 16 plugins) uses its class's cost.
5. **`combat_feel.VATS_SLOW` halves FO4's target-select time** (0.04 →
   0.02 of real time; read in the exe through the V.A.T.S. menu's state
   table). It also sets the player's AP regen in target select to 2 %.
   An earlier reading here said it does not slow time; that was wrong: the
   menu reads the setting through a pointer table the xref tool cannot see.
6. **FO3 regains a flat 4 AP a second** (Fallout3.exe), FNV 6 % of max;
   ours is FO4's 6 %, so FO3 regen runs 1.65× faster at 110 AP. Lever: for
   FO3, scale the player's ActionPointsRate so 6.6 becomes 4.
7. V.A.T.S. misses are real: FO4 rolls the shown chance per shot, then
   fires a miss just past the target (5°) (read in the exe). FNV rolls the
   shown chance per shot too, so this is no gap.
