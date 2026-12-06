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
| Run speed | SpeedMult × fMoveBaseSpeed **77 (85)** × fMoveRunMult 4 = 308 (`gameplayformulas.cpp:117–244`) ✔ | movement type (`Player_Default_MT` run 373) | SpeedMult −17.4 so the run is 308 (`combat_feel.PlayerRules`) |
| Speed penalties | heavy armor (and ◇ power armor) **−15 %**, medium −7.5 %; drawn big gun or launcher −10 %, other two-handed −10 %; crippled legs × 0.85 / 0.75; sneaking **× 0.57 (0.6)**; holstered × 1.1 ◇ which flags ✔ | **weapon weight**: × (0.6 + 0.4 × (1 − min(w, 60) ÷ 60)), w = equipped weapons' weight, perk entry 97 (0xcb25f0 → 0x6cdbd0; the fMoveEncumEffect formula 0x6cdb40 is dead); no armor rule; power armor its own movement type (run 311.7 vs 373, −16 %); sneaking by movement type (0xca5c90: the graph's `iState` name, else the race's sneak MOVT, else default object DMSN = `NPC_Sneaking`, run 205 / walk 90): **run × 0.55, walk × 0.97** ✔ data (◇ the player lands on `NPC_Sneaking`; `NPC_SneakingScreenspace_MT` would give run × 0.60); sprint × 1.3 ✔ | **None of FNV's**; FO4's weight slowdown applies |
| Agility | no speed term ✔ | — | — |
| **Fall damage** | **0.025 × (h − 600)^1.65**; the player's legs lose 0.5 × that on a roll; teammates take none (`ApplyFallDamage` 0x8a62b0, `actor.cpp:69684`) ✔; FO3 the same formula (plugin 600 / 1.65), but **teammates take it** (Fallout3.exe 0x7e8960, no teammate gate) ✔ | player **0.1 × (h − 600)^1.45**; NPCs 0.1 × (h − 450)^1.65 ✔ | FO4's |
| Jump | fJumpHeightMin 64 (exe) | 90 | FO4's |
| Poison resistance | (END − 1) × 5 (`blk_00640000_od.cpp:3567`) ✔ | not derived: the actor value table gives PoisonResist no derivation function (0x6f9e9f) ✔ | **None** |
| Starting skills | 2 + 2 × governing stat + ceil(Luck ÷ 2) ◇ rounding; tag +15 (`aiformulas.cpp:937`) | — | `F3NV_CharacterRules.SetSkillBases` (base and tag from the settings, 2× and Luck ÷ 2 fixed) |
| Melee damage | **+ STR × 0.5** flat (offset 0 (−6)) (`aiformulas.cpp:327`) ✔ | × (1 + fAVDMeleeDamageMult **0.1 (0.01)** × STR) (MeleeDamage AV 0x6c9a00, applied in 0x6ca5c0 to melee and gun bashes) ✔ | FO4's |
| Unarmed damage | 0.5 + 0.05 × Unarmed skill (`blk_00640000_od.cpp:1297`) ✔ | fAVDUnarmedDamageMult 0 | NPCs by `actor_data.fist_damage`; no player path found |

Fall damage at 200 units over the threshold: FNV 157, FO4 217; at 1,000
over, both about 2,230.

## Summary for the run session

1. **The player carries 50 more than in FNV or FO3.** One setting:
   fAVDCarryWeightBase ← FNV's fAVDCarryWeightsBase 150 (the multiplier is
   10 in all three), e.g. in `combat_feel.fo4_settings`.
2. **FNV's speed penalties are gone**: heavy and power armor −15 %, medium
   −7.5 %, big guns −10 %, sneaking × 0.57 (FO4's sneak movement type runs
   at 0.55 but walks at 0.97, so a sneaking walk barely slows). FO4 slows by equipped weapon weight instead (up to
   −40 %, read in the exe), and power armor by its own movement type.
3. **Short falls hurt more** (217 against 157 at 200 units over 600), and
   FNV's leg damage from falls is FO4's; jump height 90 against 64. The
   settings map one to one (fJumpFallHeightMult 0.025, Exponent 1.65,
   fJumpHeightMin 64).
4. **No poison resistance from Endurance** ((END − 1) × 5 in FNV).
5. **Melee damage from Strength** is FO4's multiplier, not FNV's flat
   STR ÷ 2 (a 10-damage knife at STR 6: FNV 13, FO4 16; read in the exe).
