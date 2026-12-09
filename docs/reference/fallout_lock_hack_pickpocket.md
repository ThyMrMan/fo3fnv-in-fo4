# Lockpicking, hacking and pickpocketing: Fallout 3 / New Vegas against Fallout 4

What skill opens a lock or terminal, how the minigames scale with skill,
what failure costs, the XP each pays, and the pickpocket chance.

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`; LPM = `fallout/interface/menus/lockpickmenu.cpp`,
HM = `hackingmenu.cpp` beside it), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**. FO3's plugin values match FNV's.
`Fallout3.exe` 1.7.0.4 (Ghidra) runs the same lock gate and sweet spot
(0x941590, 0x941a00), force chance (0x601ad0), owned-lock crime, lock and
hack XP, hacking gate, words, length and attempts (0x5b3ef0, 0x9254c0,
0x5b3e50, 0x928f8c), lockout and entry 0x14, and pickpocket chance
(0x57e0a0) ✔, except the pin health (below). FO3 also takes −5 karma when
a hack of an owned, non-public terminal starts (0x5b373b) ✔.

## Lockpicking

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Who may try | Lockpick ≥ 0 / 25 / 50 / 75 / 100 by lock level (iLockLevelMax*, exe; `CreateLockpickMenu`, LPM:1547–1554) | perk tier by entry 62 Set Player Gate Lockpick | ✔ |
| Sweet spot | **Grows with skill above the lock's requirement**: fraction (skill − req) ÷ (2 × (next − req)) blends per-level lock nodes (`UpdateSweetSpot` 0x791000) | (fLockpickSkillSweetSpotBase 0.2 + Mult 0.006 × Lockpicking AV) × perk entry 0x3B × fSweetSpot<tier> **80 / 60 / 40 / 20 (17 / 8 / 5 / 3)** + broken picks × fLockpickBrokenPicksMult **0** (0x6cefc0, from the lockpick menu 0x106c069); partial zone (1 + 0.015 × AV) × fPartialPick<tier> 45 / 35 / 25 / 15 (0x6cf050) ✔; ◇ the player's Lockpicking AV is 0, giving 16° / 12° / 8° / 4° | ✔ |
| Pin breaks | Health 1 + skill ◇ × fLockpickBonusHealth 0.01, drained by dt ÷ fPickBreakSecs 1 past the stop; one pin lost at 0 (LPM:2479–2523). **FO3: a flat 1.0, no skill term** (0x941412, 0x9431a8; no fLockpickBonusHealth setting) ✔ | pick health (fLockpickBreakSkillBase 1 + 0.005 × Lockpicking AV) × fLockpickBreak<tier> **2 on every tier (1 / 0.75 / 0.5 / 0.25)** (0x6cf0c0) | ✔ |
| Force lock | chance = clamp(skill − req + 10, 0, 100); a failure jams the lock ◇ (`HandleLockPickAction` 0x790330, gameplayformulas.cpp:428) | **none** | ✔ |
| Owned lock | a crime against the owner; with none and a non-evil owner, −5 karma (LPM:2393–2431) | being seen is a crime | ✔ |
| XP | first unlock only: 20 / 30 / 40 / 50 / 60 | 5 / 10 / 15 / 20 | ✔ |

## Hacking

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Who may try | Science ≥ 0 / 25 / 50 / 75 / 100 (INI fHackingMinSkill), level 5 key only (`bgsterminal.cpp:525`) | perk tier by entry 98 | ✔ |
| Words | **20 at the requirement, 5 at Science 100**: 5 + round(15 × (1 − (skill − req) ÷ (100 − req))), perk entry 30 (HM:4356–4368) | iHackingMinWords **6**, Max 20 | ✔ |
| Word length | 4 + 2 × level + (FormID & 1), at most 12 (`bgsterminal.cpp:358`) | not read | ✔ |
| Attempts | 4 (more if needed); a bracket pair removes a dud, or once per terminal (1 in 4) resets attempts (HM:4890–4962) | 4, run through perk entry 0x7E, then clamped to 1–5 (0xb103c0; the 4.0 is a constant, no setting) | ✔ |
| Lockout | **Permanent** (lock state 1) unless perk entry 0x14; leaving early resets attempts ◇ | **a 10 s timer** (iTerminalLockoutTime) | ✔ |
| XP | 20 / 30 / 40 / 50 / 60; an owned terminal logs a crime | FO4's | ✔ |

## Pickpocket

**FNV** (`ComputeClampedSettingSum` 0x643400, `aiformulas.cpp:150`) ✔:
chance = clamp(40 + 0.6 × player Sneak − 0.6 × target Sneak − 0.5 × value
of the stack, 5, 85). Planting rolls with amount 1. No weight or facing
term. Caught: the victim reacts ◇ and the menu closes. Each attempt trains
Sneak and costs −5 karma on a non-evil target.

**FO4** (0x6c9630, caller 0xd7212c) ✔: clamp(20 + 1 × the player's
**Agility** + 20 − 0.25 × the target's **Perception** − 0.1 × max(1, value)
− **4 × weight × count**, perk entry 0x38, plant ×
fPickPocketPlantChanceMult, 0, 90).

## What we convert

| Rule | Ours |
|---|---|
| Lock levels | Copied from XLOC (`spike/cell.py`) |
| Terminal levels | difficulty × 25, 255 for key only (`spike/terminals.py` `lock_of`) |
| Skill gates | `FNV_SkillGates` perk: entries 62 and 98 open FO4's Advanced / Expert / Master at Lockpick or Science 50 / 75 / 100 (`perks.SKILL_GATES`, `GATE_SKILLS`) |
| Easy locks, password notes | `F3NV_FalloutLock.psc` (`spike/locks.py` `lock_vmad`) refuses below the skill, unlocks for the note |
| Pickpocket and lock XP settings | The source's bases, amount term, caps and lock XP; no weight term; skill terms and hacking XP stay FO4's ([carried settings](../fork/fo4_combat_feel.md#carried-settings)) |
| Minigame settings | FO4's |

## Summary for the run session

1. **Skill above a lock's level no longer helps.** FNV widens the sweet
   spot and toughens pins with every point past the requirement; FO4 fixes
   both per tier. No force lock.
2. **Hacking lockout is a 10 s timer in FO4**, permanent in FNV; FNV's
   word count falls from 20 to 5 as Science passes the requirement.
3. **Pickpocketing is FO4's**: it reads FO4's actor values, not FNV's Sneak,
   and charges 4 points per unit of weight; FNV's caps are 5–85, FO4's
   0–90. Lever ◇: write FNV's settings and a perk on entry 0x38 by our
   Sneak actor value.
4. XP: locks pay 5–20 against FNV's 20–60; hacking XP is FO4's.
5. FNV's −5 karma for picking an owned lock is not mirrored (D4 covers
   theft).
