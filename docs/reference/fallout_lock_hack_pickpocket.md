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
| Sweet spot | By the lock's level only: iSweetSpotLength* **400 / 200 / 100 / 50 / 25** menu units, iConcentricLength* 200 beside it, over half a turn of the menu's width (1646.67 units at 16:9): 43.7° / 21.9° / 10.9° / 5.5° / 2.7°. `UpdateSweetSpot` (0x791000) blends a Min and a Max length by skill past the requirement, but the two are equal on every level, so **skill changes nothing** | (fLockpickSkillSweetSpotBase 0.2 + Mult 0.006 × Lockpicking AV) × perk entry 0x3B × fSweetSpot<tier> **80 / 60 / 40 / 20 (17 / 8 / 5 / 3)** + broken picks × fLockpickBrokenPicksMult **0** (0x6cefc0, from the lockpick menu 0x106c069); partial zone (1 + 0.015 × AV) × fPartialPick<tier> 45 / 35 / 25 / 15 (0x6cf050) ✔; ◇ the player's Lockpicking AV is 0, giving 16° / 12° / 8° / 4° | ✔ |
| Pin breaks | Health 1 + skill ◇ × fLockpickBonusHealth 0.01, drained by dt ÷ fPickBreakSecs 1 past the stop; one pin lost at 0 (LPM:2479–2523). **FO3: a flat 1.0, no skill term** (0x941412, 0x9431a8; no fLockpickBonusHealth setting) ✔ | pick health (fLockpickBreakSkillBase 1 + 0.005 × Lockpicking AV) × fLockpickBreak<tier> **2 on every tier (1 / 0.75 / 0.5 / 0.25)** (0x6cf0c0) | ✔ |
| Force lock | chance = clamp(skill − req + 10, 0, 100); a failure jams the lock ◇ (`HandleLockPickAction` 0x790330, gameplayformulas.cpp:428) | **none** | ✔ |
| Owned lock | a crime against the owner; with none and a non-evil owner, −5 karma (LPM:2393–2431) | being seen is a crime | ✔ |
| XP | first unlock only: 20 / 30 / 40 / 50 / 60 | 5 / 10 / 15 / 20 | ✔ |

## Hacking

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Who may try | Science ≥ 0 / 25 / 50 / 75 / 100 (INI fHackingMinSkill), level 5 key only (`bgsterminal.cpp:525`) | perk tier by entry 98 | ✔ |
| Words | **20 at the requirement, 5 at Science 100**: 5 + round(15 × (1 − (skill − req) ÷ (100 − req))), perk entry 30 (HM:4356–4368) | iHackingMinWords **6**, Max 20, by FO4's own skill value | ✔ |
| Word length | 4 + 2 × level + (FormID & 1), at most 12 (`bgsterminal.cpp:358`) | the same on its four tiers: 4 + 2 × tier + odd, at most 12 (0x6ce9f0) | ✔ |
| Attempts | 4 (more if needed); a bracket pair removes a dud, or once per terminal (1 in 4) resets attempts (HM:4890–4962) | 4, run through perk entry 0x7E, then clamped to 1–5 (0xb103c0; the 4.0 is a constant, no setting) | ✔ |
| Lockout | Counted on the terminal (FO3 0x5b4530): after one, **closed for good** unless perk entry 0x14 (Computer Whiz) gives a second try; after two, always closed. Leaving early resets attempts ◇ | **a 10 s timer** (iTerminalLockoutTime) | ✔ |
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

## <a id="ours"></a>What we convert (built in code 2026-12-14, not built or played)

Fallout 4 runs the same three minigames on its own numbers. `F3NV.dll`
(`locks.cpp`, plugin version 16) redirects the calls where those numbers
are read, for a lock, terminal or person of a converted plugin only; any
other keeps FO4's. `F3NV_NewGame` hands it the settings on every load
(`F3NV_Locks.SetRules`, from `spike/lock_rules.py`); without the plugin the
minigames stay FO4's.

| Rule | Ours |
|---|---|
| Lock levels | Copied from XLOC (`spike/cell.py`) |
| Terminal levels | difficulty × 25, 255 for key only (`spike/terminals.py` `lock_of`) |
| Skill gates | `FNV_SkillGates` perk: entries 62 and 98 open FO4's Advanced / Expert / Master at Lockpick or Science 50 / 75 / 100 (`perks.SKILL_GATES`, `GATE_SKILLS`) |
| Easy locks, password notes | `F3NV_FalloutLock.psc` (`spike/locks.py` `lock_vmad`) refuses below the skill, unlocks for the note |
| Sweet spot, partial zone | The source's lengths by its five levels, at a 16:9 menu's width (calls 0x106c069, 0x106c080); the pick perks (entry 0x3B) still multiply the sweet spot |
| Pin | 1 s + fLockpickBonusHealth × Lockpick in FNV, 1 s in FO3 (call 0x106c140); entry points still multiply it |
| Broken lock | FO4 keeps the count itself (lock data +0x14, saved) and blocks at 1, or 2 with entry 16 (our Infiltrator), as the source does |
| [Force lock](#force-lock) | An Activate choice of `FNV_SkillGates` |
| Words, word length | 5 + round(15 × (1 − past)) by Science, 4 + 2 × level + odd by five levels (call 0xb10e51, code 0x6ce9f0); FalloutDict.txt has words of every length from 4 to 12 |
| Lockout | Counted on the terminal's lock (calls 0xb12741, 0x4427bf): one closes it unless entry 127 (our Computer Whiz sets FO4's lockout time to 0) allows a second try, two always |
| XP | iXPRewardPickLock* and iXPRewardHackComputer* by five levels, 20 to 60 (calls 0x106c3de, 0xb125a6) |
| Pickpocket | The source's settings ([carried](../fork/fo4_combat_feel.md#carried-settings)) on both actors' Sneak, in the roll (0xd7212c) and the chance shown (0x103eade) |
| Karma | −5 (`KarmaTheft`) for an owned lock picked or forced unseen, an owned terminal as its hack starts (FO3 only), and each pick of a non-evil person's pocket ([steal karma](../fork/fo4_pipeline.md#steal-karma)) |

**Blast radius** (export census). Placed locks at 0 to 100 (a skill opens
them), then key only, then owned:

| Plugin | Very Easy | Easy | Average | Hard | Very Hard | Key only | Owned |
|---|---|---|---|---|---|---|---|
| Fallout3 | 144 | 183 | 231 | 77 | 119 | 100 | 182 |
| FalloutNV | 39 | 73 | 121 | 58 | 32 | 103 | 161 |
| BrokenSteel | 1 | 7 | 15 | 11 | 4 | 22 | 2 |
| DeadMoney | 15 | 14 | 14 | 9 | 0 | 41 | 0 |

62 of Fallout 3's locks have a level between the five; like the source, a
level counts as the next one up. Locked terminals by difficulty 0 to 5:
Fallout3 28 / 25 / 104 / 21 / 9 / 10 (26 owned), FalloutNV 10 / 17 / 23 /
12 / 11 / 4 (18 owned).

## <a id="force-lock"></a>Force lock

The source's lock menu has a Force Lock button. Fallout 4's has none, and
its movie is the game's own, so ours is a second choice on the lock itself
("Force Lock", beside Unlock): an Activate entry point with a fragment
(`F3NV_ForceLock`), as vanilla's own perk choices are.

- **Shown** on a locked reference at level 0 to 100 that is not broken,
  while the player holds a bobby pin and has the level's Lockpick (the
  same gate as the minigame). A terminal has none.
- **Chance** (Fallout3.exe 0x601ad0): Lockpick − the level (0, 25, 50, 75
  or 100) + fLockSkillBase **10**, in percent. At the bare requirement it
  is 10%; a Very Easy lock at Lockpick 90 always opens.
- **Success** unlocks and opens it with a picked lock's XP, `Locks Picked`
  count, crime and karma. **Failure** breaks the lock: "The lock has been
  broken." Only a key, a script or Infiltrator's second try opens it.

## What still differs

1. The chance to force a lock is not shown, and it is a choice at the
   crosshair rather than a button in the menu.
2. A broken lock says FO4's "This lock cannot be picked. It requires a
   key".
3. The source pays XP only for a lock's first unlock; a lock a script
   locks again would pay twice.
4. The sweet spot uses a 16:9 menu's width on every screen.
