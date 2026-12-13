# Challenges: Fallout 3 / New Vegas against Fallout 4

New Vegas challenges (CHAL): what counts each type, the threshold, interval
and recurring rules, the rewards, and what we convert. The design of ours is in
[fo4_pipeline.md#challenges](../fork/fo4_pipeline.md#challenges).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only. `FalloutNV.exe`
1.4.0.525 (`references/fnv_decomp/src/`; the installed exe is encrypted, so FNV
rests on the decomp), `Fallout4.exe` 1.11.240. Counts are from
`D:\F3NV Work\export\*.esm\CHAL.txt`.

## The record

| Field | Meaning | Source |
|---|---|---|
| DATA Type (u32) | one of 14 types, below | xEdit `wbDefinitionsFNV.pas:8256`; `teschallenge_decls.h:8` ✔ |
| DATA Threshold | progress at which it completes | ✔ |
| DATA Flags | 1 Start Disabled, 2 Recurring, 4 Show Zero Progress (`GetStartsLocked` = flags & 1, `teschallenge.cpp:351`) | ✔ |
| DATA Interval | progress message step; **0 means 100** (`teschallenge.cpp:211`) | ✔ |
| DATA Value1 / 2 / 3 (u16 each) | "special one / two / three": must equal the event's value when set | `teschallenge.cpp:129–165` ✔ |
| SNAM | form one: a victim, item, marker, or a list of them | `teschallenge.cpp:64–96` ✔ |
| XNAM | form two: a list the event's weapon must be in | `teschallenge.cpp:102–123` ✔ |
| SCRI | effect script run on the player at each completion | `teschallenge.cpp:174` ✔ |
| Save | progress and completion count per challenge (`TESChallenge::LoadGame`, `teschallenge.cpp:31`) | ✔ |

**Fallout 3 has no challenges.** Fallout3.esm and its five DLCs export no CHAL,
and xEdit's FO3 definitions have no CHAL record ✔. FO3 has only the Pip-Boy's
misc stats ◇.

## How FNV counts them

Every counting event calls `ChallengeManager::UpdateChallengeProgress(type,
count, form1, form2, v1, v2, v3)` (0x5F5950). It walks the active challenges
of that type, skips locked ones and completed non-recurring ones, then checks
SNAM, XNAM and the three values (`teschallenge.cpp:39–170`) ✔.

| Type | Count | Engine caller and what it passes | Source |
|---|---|---|---|
| 0 Kill from a list | FNV 16, GRA 9 | player's kill: SNAM list holds the victim base; v2 = the weapon's skill (45 Unarmed without one); v3 = the weapon's animation type + 1 | `actor.cpp:148661–148666` ✔ |
| 1 Kill one form | DM 1, GRA 3 | same call, SNAM = the victim base | ✔ |
| 2 Kill a category | FNV 5, GRA 5 | v2 = creature type + 1 (0 for an NPC), no victim form; XNAM still filters the weapon | ✔ |
| 3 Hit | FNV 16, GRA 2 | the player's hit: v1 body part, **v2 0 hit, 1 critical, 2 knockdown, 3 crippled limb**, v3 weapon type + 1. PushActorAway by the player also sends v2 2 | `actor.cpp:129413, 129479, 129997–129999`; `tesscriptfunctions.cpp:22678` ✔ |
| 4 Discover a marker | FNV 5, LR 2, OWB 1 | the compass marker found (SNAM the marker ref) | `hudmainmenu.cpp:9086` ✔ |
| 5 Use an item, 9 use from a list | 3 and 2 | an item used (equip path), SNAM the item or list | `actor.cpp:57969–57970`, `blk_00940000_od.cpp:1445` ✔ |
| 6 Acquire, 10 acquire from a list | 0 and DM 2 | player's inventory add (and remove) | `tesobjectrefr.cpp:51147, 51195` ✔ |
| 7 Use a skill | 0 | **no caller found** | ◇ |
| 8 Do damage | FNV 18, GRA 2 | count = damage dealt (at least 1) to a living target that is not the player; v2 skill, v3 weapon type + 1 | `actor.cpp:129477` ✔ |
| 11 Misc stat | FNV 41 | every misc stat increment; **v1 must equal the stat index, even 0** | `miscstats.cpp:13`, `teschallenge.cpp:137` ✔ |
| 12 Craft with an item | DM 1 | recipe menu, the first component | `tescontainer.cpp:1916` ✔ |
| 13 Scripted | **DM 14, HH 7, LR 9, OWB 20** | only the script command at 0x5DFE30, which adds 1 to one named challenge (`FUN_005f6110`, `blk_005e0000_od.cpp:3936`); the DLC scripts call it IncrementScriptedChallenge (139 call sites in SCPT/INFO/QUST/TERM text) | ✔ code, ◇ the command's name |

**Census.** 184 challenges: FalloutNV.esm 105, Dead Money 19, Gun Runners'
Arsenal 21, Honest Hearts 7, Lonesome Road 11, Old World Blues 21 ✔. No type 7
or type 6 record exists.

| Rule | FNV | Source |
|---|---|---|
| Completion | at progress ≥ Threshold: run SCRI on the player, raise misc stat 27 Challenges Completed (unless the challenge counts stat 27), show "name  N\N / description" with UI sound 21 | `teschallenge.cpp:172–189` ✔ |
| Recurring | progress drops to the excess and it can complete again, until RemoveRecurringFromChallenge | `teschallenge.cpp:190–196` ✔ |
| Not recurring | marked completed; the active lists are rebuilt | `teschallenge.cpp:199, 232` ✔ |
| Progress message | shown only when progress lands **exactly** on a multiple of Interval (the loop stops at 0), so damage challenges rarely show one | `teschallenge.cpp:210–227` ✔ code, ◇ in play |
| Messages on | both messages wait on one bool setting (`DAT_011cb4d4`) | ✔, ◇ which setting |
| Critical hit on a v2 = 0 challenge | a critical sends v2 1 and v2 0; v2 = 0 accepts both, so **a critical counts twice** | `teschallenge.cpp:153–156`, `actor.cpp:129413, 129479` ✔ code, ◇ in play |
| Flags | Start Disabled FNV 35, DM 1, OWB 6; Recurring FNV 39, DM 3; Show Zero 91; SCRI on 178 of 184 | export ✔ |
| Interval | 1 on 75, 0 on 2 | export ✔ |
| Script commands | UnlockChallenge (46 uses), GetChallengeCompleted (23), RemoveRecurringFromChallenge (5), IncrementScriptedChallenge (139) | export text ✔ |
| Conditions | ChallengeLocked, ChallengeComplete | `tesconditionfunctions.cpp:8878, 8903` ✔ |

### Rewards

Reward scripts run once a completion. Across the 184: RewardXP on 165 lines,
AddAchievement 63, UnlockChallenge 44 (chains such as Fistful → Lethal Weapons
→ Gut Check / Starts), ShowMessage 21, AddPerk 16, RemoveRecurringFromChallenge 5 ✔.

| Perk given | Challenges | Source |
|---|---|---|
| ranks to 3, then stop recurring | Animal Control, Abomination, Machine, Mutant, Bug (kill a category) | FNV SCPT ✔ |
| Lord Death, 3 ranks | Lord Death → Murder → Apocalypse (Total Things Killed 200 / 700 / 1000) | ✔ |
| one rank | Day Tripper (Chem), Dine and Dash (Cannibal), Destroy Beauty (Unarmed), One Hand / Two Hands (Melee, 2 ranks), Laser Fun and Beam (Set Lasers for Fun), Not a Drop (Water), Free Radical (RadAway), Fast Times (Turbo), Tough (Self Limb Damage) | ✔ |
| VATSHelperChallengePerk | Mysterious (15 Stranger visits), Miss Fort (15 Miss Fortune events) | ✔ |
| GRA | XP only | ✔ |

## Fallout 4

| Rule | FO4 | Source |
|---|---|---|
| Challenges | **none**: no CHAL record in Fallout4.esm or xEdit's FO4 definitions | ✔ |
| Misc stats | a fixed table of named stats; the FNV names 20 of ours share are strings referenced from the table setup (`Critical Strikes` 0x747F4, `Creatures Killed` 0x74734) | ✔ |
| Papyrus | `Game.QueryStat`, `Game.IncrementStat`, `RegisterForTrackedStatsEvent` / `OnTrackedStatsEvent` (a stat reaching a value) | strings ✔, ◇ semantics |
| Missing FNV stats | Health From Stimpaks / Food, Weapons Created, Water Consumed, Times Slept, Doctor Bags, Challenges Completed, Miss Fortune, Disintegrations, Limbs Crippled, Speech Failures, Items Crafted, Weapon Mods, Items Repaired, Total Things Killed, Caravan / casino games, Barter Amount: not in the exe | ✔ |
| "Dismembered Limbs" | in the exe only as a change-form name (`CHANGE_ACTOR_EXTRA_DISMEMBERED_LIMBS`, 0xBE7C39), **not a stat** | ✔ |
| Hits | TESHitEvent, TESLimbCrippleEvent (no Papyrus hit event for the player's own hits on others) | `tes_runtime/fo4_condition/hits.cpp:3–6` ✔ |

## Ours

`fo4_import/spike/challenges.py` writes each kept challenge as a progress
actor value on the CHAL's FormID, a state global `FNV_<EditorID>` (-2/-1
locked, 0 hidden, 1 shown, 2 no longer recurring, 3/4 completed) and a reward
spell from its SCRI. `F3NV_Challenges` (one start-game quest) hears every event
and hands it to each plugin's `F3NV_ChallengeSource`, which filters and counts.

| FNV type | Ours | Source |
|---|---|---|
| Kill 0/1/2 | player alias `OnKill`; an explosion's weapons if one caught the victim within 3 s | `F3NV_ChallengesPlayer.psc`, `F3NV_Challenges.psc:191` ✔ |
| Hit, damage | F4SE plugin's hit queue, polled every 1 s; **needs the DLL**, none without it | `F3NV_Challenges.psc:85`, `hits.cpp:144–156` ✔ |
| Discover | on `Locations Discovered`, each marker the player can fast-travel to | `F3NV_ChallengeSource.psc` CheckMarkers ✔ |
| Use 5/9 | `OnItemEquipped` of a Potion | `F3NV_ChallengesPlayer.psc` ✔ |
| Misc stat | of FNV's 43 stats: 23 read from FO4 tracked stats, 4 from events, 5 casino games through `CountGame`, 6 totals our scripts count; 5 have no route (2 used by challenges) | `challenges.py` FO4_STATS / STAT_EVENTS / GAME_STATS / TOTALS ✔ |
| Left out | scripted 50, acquire list 2, craft 1, Disintegrations 1, Dismembered Limbs 1: **55 of 184 left out, 129 kept** (FNV 103, GRA 21, DM 2, LR 2, OWB 1) | census through `challenges.counting` ✔ |
| Script commands | UnlockChallenge → `F3NV_Challenges.Unlock`, RemoveRecurringFromChallenge → `StopRecurring`, GetChallengeCompleted → `Completed` | `command_rows_fallout4.py:131–133` ✔ |
| IncrementScriptedChallenge | **no row**: written as `;NE: TODO:` (134 lines in 95 converted DLC scripts of the last script build) | `D:\F3NV Work\scripts\*` ✔ |
| RewardXP | `TES4Polyfill.RewardXP` (`Game.RewardPlayerXP`) | `command_rows_fallout4.py` ✔ |
| Progress message | each time progress crosses an Interval (FNV: lands on one); Interval 0 shows none (FNV: every 100) | `F3NV_ChallengeSource.psc` Add ✔ |
| Completion | state +2, notification, reward cast, Challenges Completed event | `F3NV_ChallengeSource.psc` Complete ✔ |

## Summary for the run session

1. **50 scripted challenges never count** (DM 14, HH 7, LR 9, OWB 20):
   type 13 is left out and IncrementScriptedChallenge has no command row, so
   its 134 lines are TODO comments. Lever: keep type 13 with an event of its
   own and map the command to an `F3NV_Challenges` call on the state global.
2. **Gun Runners' Arsenal's victim and weapon filters are dropped.**
   `Filters.victims` ignores SNAM on kill-list (type 0) challenges, so all 9
   GRA kill-list challenges count any victim; `Filters.weapons` skips types 1
   and 2, so XNAM on 5 kill-category and 2 kill-form challenges and Value3 on
   Sic Semper Tyrannis are ignored. FNV checks all of them
   (`teschallenge.cpp:64–165`). Lever: extend both filters to those types.
3. **Hit and damage challenges (FNV 34, GRA 4) need the F4SE plugin**;
   without it `F3NV_Hits.Take` returns nothing and they never move.
4. **A critical counts twice on FNV's plain-hit challenges** (Value2 0:
   Lucky, Eye Out, Apple) in the decomp; ours counts once. ◇ until seen in
   play.
5. **Progress messages differ**: FNV shows one only when progress lands
   exactly on the interval (rarely for damage), and every 100 when Interval
   is 0; ours shows each crossing and none at 0 (2 records).
6. **Two misc-stat challenges are left out** (... And Know Disintegrations,
   I Dismember You): FO4 tracks neither stat. Lever: count them from the hit
   queue or a death event.
7. **Acquire-list and craft challenges are left out** (Dead Money's
   Souvenir Collector / Aficionado, Big Winner). Lever: the player alias's
   `OnItemAdded` with an item filter, and the crafting menu.
8. **AddAchievement (63 lines) does nothing on FO4**; XP and perks carry
   over through RewardPlayerXP and the reward spell.
