# Experience and leveling: Fallout 3 / New Vegas against Fallout 4

How much XP a level needs, where XP comes from, what a level-up gives
(skill points, perks, Health), when the level-up menu opens, and how NPC
levels scale.

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**; FO3's plugin values where they
differ. Fallout3.exe 1.7.0.4 was read only where a row cites it.

## XP per level

**The same formula in both engines** ✔: XP(L) = (L − 1) × iXPBase +
iXPBumpBase × (L − 1)(L − 2) ÷ 2 (FNV `ConvertActorValue` 0x648b50,
`gameplayformulas.cpp:47`; FO4 0x6cecc0).

| | FNV / FO3 | FO4 |
|---|---|---|
| iXPBase | 200 (exe; no plugin sets it) | **200 (1000)** |
| iXPBumpBase | **150 (100)** | **75 (100)** |
| Level 10 | 7,200 XP | 4,500 XP |
| Cap | iMaxCharacterLevel **30 (20)**, XP clamped to the cap (`AddExperience` 0x8d5100, `actor.cpp:31965`); FO3 20, Broken Steel 30; FNV DLCs +5 each ◇ exe logic (no DLC sets the setting) | **none**: no such setting |

## Where XP comes from

| Source | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Kill gate | The player's share of the damage dealt > iXPDeathRewardHealthThreshold **40 (75)** % of Health (0x670700) | damage > fXPDeathRewardHealthThreshold **0.25 (0.75)** × Health (0x6cef40) | ✔ |
| Kill reward | By the victim's level in five brackets: NPCs iXPLevelKillNPC 0/1/7/10/13 → iXPRewardKillNPC 0/10/20/30/50 (exe); creatures 1/3/6/9/12 → iXPRewardKillOpponent 1/5/10/25/50 (`experiencepoints.cpp:14`) | the victim race's XP value plus the ACBS XP Value Offset (0x6534b0, two 16-bit fields added), × fDiffMultXP (kills only; the caller 0xca1027), then perk entry 0x52 for the player | ✔ |
| Multipliers | Difficulty fDiffMultXP (FNV all 1.0; FO3 Very Easy 0.5, Easy 0.75, Hard 1.25, Very Hard 1.5, **kill XP only**: Fallout3.exe 0x600ec0, sole caller 0x7e5b01 ✔); perk entry 9 (Swift Learner) | difficulty on kills only (Fallout4.esm 1.0 on every level but True Survival, which keeps the exe's 2.0 ◇ DLC ESMs unread); perk entry 0x52 on kills; **every XP grant** (0xca71b0) × max(1 + 0.03 × Intelligence, 1) (fXPModBase/Mult, 0x6ca090), then perk entry 0x16 | ✔ |
| Map marker | 10 | 20 | ✔ |
| Lockpick | iXPRewardPickLock 20–60 by level | 5–20 | ✔ |
| Hacking, speech checks | By table (`hackingmenu.cpp:4933`, `menutopic.cpp:1302`), speech by INFO difficulty | **speech checks give XP**: challenge 1 or 4 fAVDCharismaXPEasy, 2 Medium, 3 Hard, **15 / 20 / 25 (5 / 10 / 15)**, other types 0 (0x6c8f70, from 0xc96acd), × perk entry 0x79, then the Intelligence multiplier ✔ (◇ which INFO challenge level is which number); hacking: fHackingExperienceBase is never read, source not traced | ✔ |
| Quests | `RewardXP` | `Game.RewardPlayerXP` | ✔ |

## A level-up

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Skill points | floor(10 + min(Int, 10) × 0.5), +1 on even levels with odd Int; perk entry 10 (Educated) (`gameplayformulas.cpp:148`, `levelupmenu.cpp:3893–3897`). FO3 min(Int − 1, 10) × iLevelUpSkillPointsInterval **1 (2)** + Base **11 (7)** = **10 + Int**, no even-level bonus, then entry 10 (Fallout3.exe 0x601b70 ✔) | no skills | ✔ |
| Perks | when level % iLevelsPerPerk 2 == 0 (`levelupmenu.cpp:3899`); FO3 **every level**: no iLevelsPerPerk setting exists and the level-up 0x93c240 has no modulo ✔ | one point per level: levels rise while XP ≥ the next threshold, then perk points + (new level − old level) (0xd80260–0xd80388), no modulo | ✔ |
| Tag skills | +fAVDTagSkillBonus **15 (10)** | — | ✔ |
| Player Health | + fAVDHealthLevelMult **5** (FO3 10) (20) per level | End × 5 + (L − 1) × (2.5 + End × 0.5) (0x6c9e3d) | ✔ |
| Menu | Opens by itself once XP passes the threshold and no menu is open (`PlayerCharacter::Update`, `falloutcharacterprogression.cpp:69, 156`); no sleep needed | no menu opens: UILevelUp plays and a notice flag is set (0xa79720); sLevelUpAvailable repeats every iLevelUpReminder 300 s (0xa79690); the player opens the perk chart ✔ (◇ what stops the reminder) | ✔ |
| NPC level | ACBS PC Level Mult, level × 1000, calc min/max; leveled lists by level difference 0 | the same, plus encounter zones and fLevelScalingMult **1.0 (0.6)** | ✔ settings; ◇ clamp |

## What we convert

| Rule | Ours |
|---|---|
| XP curve and cap | **Nothing**: FO4's 200 / 75, no cap |
| Kill XP | FO4's rules; the XP Value Offset of the vanilla body the actor is copied from (`actor_data.acbs` keeps bytes 4–5); FO4's Intelligence bonus applies |
| Other XP | `RewardXP` → `Game.RewardPlayerXP` (`command_rows_fallout4.py:111`); map markers, locks, hacking FO4's; no speech-check XP |
| Skill points, perks | `F3NV_CharacterRules.TopUp`: 10 + Int × rate (a fraction carries), a perk every `LevelsPerPerk`; rates `character.RATES` FNV (0.5, 2), FO3 (1.0, 1); TagBonus from fAVDTagSkillBonus |
| Educated | **Lost**: FNV entry point 10 is not in `perks.ENTRY_POINTS`, and `TopUp` adds no bonus (though `fo4_perks.md` says the character rules hand it out) |
| Health | Player: FNV's per-level mult on fHealthEnduranceOffset, fHealthEnduranceMult 0 (`combat_feel.HEALTH_SETTINGS`); NPCs: FO4's per-level bonus taken off (`actor_data.added_health`) |
| Menu | Opens with FO4's LevelUpMenu only (`F3NV_CharacterRules.OpenLevelUp`) |

## Summary for the run session

1. **XP curve: one setting.** The formula is the same; writing iXPBumpBase
   150 (iXPBase 200 is already FO4's) makes FNV's and FO3's curve exact.
   Today level 10 needs 4,500 XP instead of 7,200.
2. **No level cap.** FO4 has no setting; a cap needs Papyrus (stop XP at
   XP(30), or 20 for FO3 without Broken Steel).
3. **Educated gives nothing.** Entry point 10 is dropped and `TopUp` adds
   no bonus; fo4_perks.md says otherwise. Also Intelligence is not clamped
   to 10, and FNV's +1 on even levels with odd Int becomes a carried
   fraction (the same total over two levels).
4. **Kill XP is FO4's**: FO4's thresholds (25 % of Health against FNV's
   40 %), the copied body's XP value, and +3 % per Intelligence. FNV's
   bracket tables are not reproduced.
5. **The level-up menu waits for the player** in FO4; FNV opens it at once.
6. Map marker 20 against 10, lockpicks FO4's, no speech-check XP.
