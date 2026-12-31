# NPC and creature stats from level and class: Fallout 3 / New Vegas against ours

How the engine sets an NPC's health, SPECIAL, skills and AP from its level,
class and the PC Level Mult flag, and what our NPCs and creatures get.
Leveled lists and PC Level Mult levels are in
[fallout_leveled_lists.md](fallout_leveled_lists.md); FO4's health sum in
[fo4_pipeline.md#npc-health](../fork/fo4_pipeline.md#npc-health).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`). Settings are written **plugin value (exe
default)**; FO3's equal FNV's unless noted. `Fallout3.exe` 1.7.0.4 (Ghidra)
has the same level (0x6e6770), NPC health (0x733df0), creature × level
(0x6fad90), auto-calc (0x734c30) and AP (0x57d900) rules ✔.

## The engine

| Stat | Rule | Mark |
|---|---|---|
| Level | PC Level Mult (ACBS 0x80): player level × ACBS level ÷ 1000, within Calc Min / Max (0x47ded0) | ✔ |
| **NPC health** | max(0, Base + (END − 1) × fAVDNPCHealthEnduranceMult **5 (20)** + (level − 1) × fAVDNPCHealthLevelMult **5 (20)**); Base 0 → 0 (`tesnpc.cpp:3447`) | ✔ |
| **Creature health** | DATA Health; **with PC Level Mult × max(1, level)** (`tescreature.cpp:574–588`) | ✔ |
| Creature damage and combat skill (FO3) | with PC Level Mult also + level × fCreatureCalcDamage **1** to attack damage (0x6fac40) and + level × fCreatureCalcCombat **2** to combat-flagged actor values (0x6fabb0, 0x6fa560) | ✔ code; ◇ FNV the same |
| Auto-calc (0x10) | SPECIAL from the class (cap 10); each skill 2 + 2 × governing stat + Luck × 0.5; tag skills + fAVDTagSkillBonus **15 (10)** + a level-and-Intelligence share, overflow past 100 to the next tag (`tesnpc.cpp:545–628`) | ✔ |
| Recompute | every NPC with PC Level Mult is re-auto-calculated (`tesdatahandler.cpp:2424`) ✔; at player level-up ◇ | ✔ / ◇ |
| AP | 65 + AGI × fAVDActionPointsMult **3** (FO3 2) (`aiformulas.cpp:274`) | ✔ |

Check against the CK's stored DNAM: a fixed-stat NPC matches exactly; an
auto-calc centurion on 12 of 14 skills (two unexplained) ✔.

## Ours

Health = FNV's number minus what FO4 adds (`npcs.with_health`; FNV's from
`actors_falloutnv.npc_health`, FO4's from `actor_data.added_health`);
Auto-calc cleared, PC Level Mult kept (`npcs.py`); skills = DNAM + offset
(`npc_skills.py`), only Charisma of SPECIAL written; creatures DATA health
and SPECIAL flat (`creatures.STATS`).

| NPC | FNV | Ours |
|---|---|---|
| VOVDefenderMale (fixed, level 3) | 80 | 80 ✔ |
| VLegionaryWastelandCenturionT4 (auto-calc, level 12) | 130 | 130 ✔ |
| HVBrotherhoodOfSteelPaladinTemplate (PC Level Mult, Calc Min 15) | 230 to player level 15, 305 at 30 | **160** |

| Gap | Count |
|---|---|
| **PC Level Mult NPC health fixed at level 1** (`npc_health` sets level 1): short by at least (Calc Min − 1) × 5 | 268 FNV, 197 FO3 NPC records (all also auto-calc); listed as "not exact" in fo4_pipeline |
| **PC Level Mult creature health not × level**: e.g. a nightkin sniper 10 × max(14, player level) ≥ 140 in FNV, 10 in ours | 45 of 1,578 FNV, 10 of 533 FO3 creatures; undocumented |
| PC Level Mult NPC skills stayed the CK's stored DNAM; [fixed 2026-12-31](../fork/fo4_pipeline.md#level-skills) | same 268 + 197 |
| Auto-calc NPCs whose stored END differs from their class (paladins 6 vs 8, ~10 health) ◇ | 150 FNV, 0 FO3 |
| Only Charisma of SPECIAL reaches FO4 | anything reading NPC SPECIAL sees FO4's |

## Summary for the run session

1. **Levelled creatures are far too weak**: 45 FNV / 10 FO3 PC Level Mult
   creatures keep their level-1 health (nightkin sniper 10, FNV ≥ 140).
   Lever: FO4's PC Level Mult creatures could use a level-scaled health
   (class or curve), or bake health × Calc Min as a floor.
2. **Levelled NPCs are short of health**: 268 FNV / 197 FO3 records at level
   1's number (paladin 160 vs 230+). Lever: at least use Calc Min as the
   level in `npc_health` for PC Level Mult NPCs.
3. Their skills stayed the CK's numbers; since 2026-12-31 the tag skills
   [follow the level](../fork/fo4_pipeline.md#level-skills).
