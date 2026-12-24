# Handoff: found differences, 2026-12-09

Where the work on [fo4_found_differences.md](fo4_found_differences.md) stands,
for the next session. Since 2026-12-13 each row's status
is in its [GitHub issue](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues) instead ([how](issue_tracking.md)); the
page keeps the evidence: one row per
difference between our Fallout 4 build and the original games. Every row
has its case, its lever and its status.

The old stage names in the tables below: `--export-only` is now
`py -3.14 -m fo3fnv_export -f <plugin>`, `--import-only` is a plugin build, and
`--scripts-only` a [script hotfix](fo4_hotfix.md) or a plugin build.

## How the work runs

1. Pick a few open rows whose fixes can be tested side by side.
2. Fix them in code, then write a case for each in
   `tests/story/zz_mechanics/` (`zz_report.f4test` closes the folder).
3. List the jobs in a queue file, for example `temp/queue_mechanics.json`:
   - `fo3_mechanics`: our build, profile FO3, `push: true`;
   - `ttw_mechanics`: the same cases recorded in TTW;
   - fight jobs as needed.
4. Check the queue with
   `py -3.14 -m tools.live.fo4_test_queue <json> --check`. The user starts
   the build. Once they ask, run
   `py -3.14 -m tools.live.fo4_test_queue <json> --out <dir>` in the
   background.
5. Read the results against TTW's, then record them in the row and in the
   docs it links.

## <a id="round-4-2026-12-14"></a>Where it stands after round 4, 2026-12-14

The full rebuild of d70a685f (all 16 plugins) finished with no existing FormID
moved; the #144 fix went out after it as a script hotfix (41 scripts).
[Results](fo4_test_round_plan.md#round-4-results). No crash and no freeze.

| Row or issue | State | Next |
|---|---|---|
| [D73](fo4_found_differences.md#d73) mines | passes in both games: a live mine pays 5 XP, the player's own none | none |
| [D86](fo4_found_differences.md#d86) Speech challenge | passes: lost goes back to the topic list, won gets the answer | none |
| #141 topics from the second load | binding errors 6,595 to 121 in `fo3_story` | sort the 121 left |
| #143 Say on Self | merged; Happy Trails guards not fixed | the issue's owner |
| #144 tribals' `mySelf` | hotfix shipped, not played | rerun `fo3_pointlookout` |
| [D7](fo4_found_differences.md#d7), [D8](fo4_found_differences.md#d8) Lucas Simms | holds the 10mm, never fires | open |
| Point Lookout | 63 of 516 checks fail; new: Kenny no menu, DLC04MQ02 errors, Desmond in combat with the player | read them |
| `fo3_story` | 140 of 977 checks fail | sort them |

**New sessions, 2026-12-15:** four new case folders for 22 rows that had no
case ran once ([results](fo4_test_round_plan.md#sessions-results)). Passes:
D17's carried settings, D11, D12 and D37's settings, D46, D32's death items,
D30, D61 in New Vegas, D68. Most other failures are case faults, being fixed;
D34 is not yet known; a new crash is
[#164](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/164).

## <a id="round-2-2026-12-13"></a>Where it stands after round 2, 2026-12-13

The full rebuild (all 16 plugins, commit 47e537b3) finished, with no existing
FormID moved, and round 2 ran on it: [results](fo4_test_round_plan.md#round-2-results).
No crash and no freeze.

| Row | State | Next |
|---|---|---|
| [D23](fo4_found_differences.md#d23) addiction | passes in both games, 2026-12-14: none after two Jets, addicted after six | none |
| [D3](fo4_found_differences.md#d3) warned creature | never attacked after its warnings; fixed in code, merged 2026-12-14 (#8) | a script build of both games, DLC and mods, then `zz_mechanics/01_aggro_warns` |
| [D35](fo4_found_differences.md#d35) water rads | 2.56 in 10 s, about 20 due | check the player stays in the water, then the spell |
| [D73](fo4_found_differences.md#d73) own mine | not a difference: the player is their own ally, so no game lets their mine hurt them. The new disarm case passes, [round 4](#round-4-2026-12-14) | none |
| [D94](fo4_found_differences.md#d94) shared script names | passes 2026-12-14: Plik's script runs and opens his two topics | none |
| [D95](fo4_found_differences.md#d95) quests without scripts | 14 of 130 new Fallout 3 test games lose 1 to 35 quests' scripts; harmless at a load. Likely cause: scripts attached on a background thread. Passes with that off, 2026-12-14: 30 of 30 new games clean | none |

Many of the side quests' failed checks were the test's: it never set the quest
script's own variable ([fixed](fo4_test_round_plan.md#quest-variables)). The
rerun with that fixed failed no fewer; the test plays MS03's early stages wrong
([night run](fo4_test_round_plan.md#night-results)).

## <a id="found-difs-2026-12-13"></a>The Found-Difs branch, 2026-12-13

Merged into `fo4-testing` (09894e43; D90 in 46c257ab, D27 in 48ffb998,
D91 and D92 in 111ad0d0), built 2026-12-13. The states below are from before that build; what has
been played since is [above](#round-2-2026-12-13). No existing FormID moved. All of round 1:
[results](fo4_test_round_plan.md#round-1-results).

| Row | State | What changed |
|---|---|---|
| [D10](fo4_found_differences.md#d10) | fixed in code | own-rig creatures lose limbs and explode by FNV's data ([gore](fo4_own_rig.md#gore)) |
| [D42](fo4_found_differences.md#d42) | fixed in code | radio is clear in reach and fades at the edge ([radio](../reference/fallout_radio.md#ours)) |
| [D44](fo4_found_differences.md#d44) | fixed in code | add-ons keep their navmesh links into the game's cells; island outlines written ([links](fo4_pipeline.md#navmesh-master-links), [islands](fo4_pipeline.md#navmesh-islands)) |
| [D56](fo4_found_differences.md#d56) | fixed in code | an actor with no valid package falls back ([fallback](fo4_pipeline.md#package-fallback), [holds](fo4_pipeline.md#package-holds)) |
| [D27](fo4_found_differences.md#d27) | fixed in code | actors a script spawns, properties named with a digit, consumables' scripts ([consumables](fo4_pipeline.md#consumable-scripts)) |
| [D90](fo4_found_differences.md#d90) | fixed in code | the crash at a load: F3NV.dll 14, installed |
| [D91](fo4_found_differences.md#d91), [D92](fo4_found_differences.md#d92) | fixed in code | FO3's distress radios, Lonesome Road's warheads |
| [D70](fo4_found_differences.md#d70) | fixed in code | light counts in sneaking by the source's settings ([light](../reference/fallout_detection.md#light)) |

Rows built earlier that failed in game, checked against the run
`2026-12-13_033757`:

| Row | Finding |
|---|---|
| [D18](fo4_found_differences.md#d18) | passes: cap 30, no XP at the cap, the level-up menu opens |
| [D5](fo4_found_differences.md#d5) | the test: Broken Steel's "has been loaded" box was open and stopped the clock. `ExpireCrimes` reads right; passes in round 2 |
| [D3](fo4_found_differences.md#d3) | the test could not tell ([why](../commentary/record_convert_falloutnv_actors.md#aggro-case)). Rewritten as `aggro_warns` and `aggro_attacks`; round 2: it warns and never attacks |
| [D23](fo4_found_differences.md#d23) max Health | the test: 170 is FO3's own value at Endurance 3, level 2 |
| [D23](fo4_found_differences.md#d23) addiction | a real fault, read in Fallout4.exe: FO4 never adds up the doses, so without the fix our 24 monitored chems never addict ([addiction](fo4_pipeline.md#chem-addiction)). Fixed in code in `F3NV.dll` 13 (97e696ee); 14, which contains it, is installed. Passes in both games since 2026-12-14 |

## <a id="runs-2026-12-11"></a>Runs of 2026-12-11: a clean FO3 base (batches 10–11c)

Goal: a `cg04_exit` save made by the current build, so `fo3_story` stops
inheriting an older build's state. Not reached yet. Uncommitted changes:

- **Caprica saw two copies of 19 header scripts** (`Actor`, `Form`, …, in both
  F4SE and Base) and could take Base's, so `F3NV_PlayerControls`
  (`GetFurnitureReference`) failed to compile and the hotfix shipped nothing.
  Base's copy now leaves out what F4SE has
  ([caprica-import-order](fo4_pipeline.md#caprica-import-order)).
- **`F3NV_PlayerControls` traces each `Disable`/`Enable`** (`Debug.TraceStack`,
  temporary), shipped by hotfix to both games; the test profiles now enable
  the hotfix mods ([fo4_hotfix.md](fo4_hotfix.md#per-game)).
- **The FO3 stuck controls are in the saves**, not in a script of this build
  ([D81](fo4_found_differences.md#d81),
  [travels in the saves](fo4_story_tests.md#stuck-controls)).
- **Harness:** a walk ends when a dialogue opens
  ([walk-ends-in-dialogue](fo4_story_tests.md#walk-ends-in-dialogue)); a job
  after a failed one needs every save it loads
  ([after-needs-its-saves](fo4_story_tests.md#after-needs-its-saves)).
- **Opening cases:** `cg02_jonas` moves the player when the path fails
  ([fo3-cg02-jonas-path](fo4_opening_progression_plan.md#fo3-cg02-jonas-path));
  `cg04_overseer` adds 1000 Health for the fight
  ([cg04-overseer-death](fo4_opening_progression_plan.md#cg04-overseer-death)).

| Run | Job | Result |
|---|---|---|
| 10 (`2026-12-11_015910`) | nv_story | 14 of 15; `zz_report` only, the Tops talks (Swank, Benny) |
| 10b (`2026-12-11_071438`) | fo3_opening | 10 of 40: Butch's greet caught the walk (fixed) |
| 10b | fo3_crime | 4 of 5; D5's three-day forgiveness failed (by 2026-12-13 the test's own fault, [findings](#found-difs-2026-12-13)) |
| 10b | fo3_mechanics | 22 of 25; out of its 20 minutes |
| 10b | fo3_story | 10 of 11 on the old save; 124 of 146 E presses had no prompt |
| 11b (`2026-12-11_112832`) | fo3_opening | 16 of 40: no path to Jonas (fixed); story skipped |
| 11c (`2026-12-11_150427`) | fo3_opening | 31 of 40: `cg02_intercom`, `cg04_butch` and two after it; story skipped |

**Where 11c stopped:** `cg04_butch` waited 60 s for Butch's greeting. Stage
18 was set as the player entered `CG04ButchTriggerWall`, the three radroaches
went for Ellen DeLoria, and Butch drew his weapon and fought instead of
greeting (batch 9 passed the same case in 50 s). `cg04_atrium` and
`cg04_overseer` failed after it. `cg02_intercom` waited 300 s for CG02
stage 38 (Dad at the intercom), not looked into.

## <a id="batch-2026-12-08"></a>Batch of 2026-12-08 (built and played 2026-12-08/09)

Every row below was built on 2026-12-08 and run on the laptop that evening
and the next night (results in the two tables after this one). The code is
in the main checkout, uncommitted. No existing FormID moved.

| Row | Fix | Needs |
|---|---|---|
| [D59](fo4_found_differences.md#d59) GRA victims | the 6 empty GRA kill lists resolve FalloutNV.esm's actors (`Npcs.built`) | `--import-only` GRA |
| [D80](fo4_found_differences.md#d80) Dad at cg03 | `enable` writes `EnableNoWait`; `PlayGroup`/`Sound` wait only for 3D that can load | `--scripts-only` every plugin |
| [D25](fo4_found_differences.md#d25) Scaleform crash, [D78](fo4_found_differences.md#d78) empty player choice | `cleanroom_ui` working tree: the freeze reads a UI-thread menu flag, `AddRef` made atomic, the menu shows its own list after 600 ms | done: `cleanroom_ui` aef5bd6 (D25 9308c8e, D78 aef5bd6), both DLLs in `fo4_runtime/dist`, pinned in `cleanroom_ui.txt` |
| [D79](fo4_found_differences.md#d79) the playpen | F3NV.dll sizes the player's collision by their scale | F3NV.dll |
| [D20](fo4_found_differences.md#d20) prices | FNV/FO3's Barter formula; `ShowBarterMenu N` kept (`BarterShift`) | FalloutHelpers.esl, `--scripts-only`, `--import-only` |
| [D4](fo4_found_differences.md#d4) steal karma | −5 by the owner; a world item's owner from F3NV.dll's pickup hook (plugin version 5, `F3NV_Theft`) | F3NV.dll, `--scripts-only` every masterless plugin |
| [D53](fo4_found_differences.md#d53) hits | no stagger from any converted hit (weapons None, attacks offset −7); weapon enchantments exported; FNV's push force | `--export-only`, `--import-only`, `--scripts-only` |
| [D39](fo4_found_differences.md#d39) perks | Activate perks, leveled list on death, Educated, Hoarder | FalloutHelpers.esl (`SkillPointsBonus`), `--scripts-only`, `--import-only` |
| [D31](fo4_found_differences.md#d31) Speech | FO3 challenges roll and fail, KNAM tags, challenge XP and counts | `--export-only`, `--scripts-only`, `--import-only` |

**Story queue on the laptop, 2026-12-08 evening** (`temp/test_queue/2026-12-08_195126`, `_184156`):

| Job | Result | This batch |
|---|---|---|
| `fo3_opening` | 37 of 40 | D79 `cg01_playpen` and D80 `cg03_dad` pass; the cg02 talks that failed that morning pass |
| `fo3_crime` | theft passes | D4 confirmed: −5 karma for Moira's whiskey (failed in 7 earlier runs) |
| `fo3_mechanics` | 14 of 15 checks | the miss is the radroach's second warning, known to vary |
| `fo3_story` | MQ01–MQ11 but MQ05; 233 of 858 checks failed (235 of 874 that morning) | MQ05: the walk to Doctor Li went through a load door into Vault 112 |
| `nv_story` | 12 cases, then a hang in VMQ02 | the route's fallback `moveto` to Legate Lanius; the game stopped answering, no crash log |

No game crashed (D25). Not new: `cg03_butch` failed only on a lost Speech roll: `bye` ran out of time while Butch's failure line played (harness fixed 2026-12-09, [bye waits](fo4_story_tests.md#bye-waits), not yet run); FO3 `shoot` never hits (every run since 12-07).

**New cases for this batch, 2026-12-09** (`temp/queue_new_cases_2026-12-08.json`; final run `temp/test_queue/2026-12-09_005739`):

| Case | Row | Result |
|---|---|---|
| `zz_mechanics/07_speech_challenge` | D31 | passes: Jericho's Easy challenge (0001E084) wins at Speech 100 with 10 XP, and says a failure line with no XP at Speech 0 |
| `zz_mechanics/08_perks` `educated` | D39 | passes: a level gives 15 points, 18 with FO3's Educated (+3, not NV's 2) |
| `zz_mechanics/08_perks` `contract_killer` | D39 | **fails**: the good settler dies with no ear (3 runs). The perk's conditions are GetIsAlignment (FNV 474 → FO4 473, `ctda_fnv_remap.py`) on the victim, and an FO4 NPC has no karma to read |
| `zz_mechanics/09_barter_prices` | D20 | passes: Moira buys a Stealth Boy at 146 and 119, sells at 54 and 81 (Barter 20, 80), FO3's formula |
| `zz_mechanics/10_no_stagger` | D53 | passes: Stockholm and Lucas Simms trade fire, hits land, the test DLL's `staggers` counts none. Creature bites: `no_stagger_bites` passes too (2026-12-13), with the radroach made Aggressive and told to fight |
| `zz_nv_mechanics/01_gra_challenge` | D59 | passes: Dyin' Ain't Much of a Living and A Slave Obeys count their listed victims; White Line Nightmare does not count one off its list |

New runner steps: `price` (a barter menu row's price), `staggers` (test DLL count of an actor's staggers), `swing` (melee). FO3 player attacks (`shoot`, `swing`) landed no hit in any run, so the cases avoid them; why is open.

Build order: `--export-only` (Fallout3.esm, FalloutNV.esm and DLCs), then
FalloutHelpers.esl, then `--scripts-only` for every masterless plugin
(FalloutNV.esm, Fallout3.esm) and the DLCs, then
the imports. The agents' worktrees in `.claude/worktrees/` are kept until
the fixes are confirmed in game; unlink their junctions before removing
them. Still open in these rows: D20's Caravan money and stolen goods;
D31's live `[Speech, N%]`, disposition and Say Once a Day; D39's
Mysterious Stranger, Meltdown, Super Slam, Pack Rat; D53's No Knockdowns
and Kill Impulse (no FO4 field) and the player's own power-attack stagger;
D4's dropped-then-retaken item. D81 and D82 are open for investigation.

## Status of the 2026-12-06 batch

| Row | State | Next |
|---|---|---|
| [D1](fo4_found_differences.md#d1) Kendall vs radroaches | Closed as accepted. TTW's Kendall wins because `TaleOfTwoWastelands.esm` gives his armor DT 3; FO3 keeps Fallout3.esm's data ([cripple](fo4_d1_kendall_plan.md#cripple)). | Two D1 trials are still in the code, uncommitted: animation-driven delay 0 (`combat_feel`) and weighting toward the plain swing (`attack_races`). Keep them or revert them. |
| [D3](fo4_found_differences.md#d3) aggro radius | Fixed and built. Neither game attacks at once at 200 units of a 256 radius; the old build did. | Warn-then-attack wasn't shown in either game: TTW attacked in 1 of 2 runs. TTW's roach sat ~100 units away for 14 s without attacking, against the FNV guard rule as read ([aggro radius](../commentary/record_convert_falloutnv_actors.md#aggro-radius)). FO4's warn path is read since, and our case could not tell ([why](../commentary/record_convert_falloutnv_actors.md#aggro-case)). Vanilla FO4 radroaches are Unaggressive with radii 1050 / 881 / 305. |
| [D71](fo4_found_differences.md#d71) hit barks | Carrying FO3's 0.01 chance and threshold made it worse: 5 and 4 Hit lines a fight, against 2.1 on FO4's values and TTW's 2, 2, 0. The two settings are taken back out of `combat_feel.CARRIED` (in code, not yet built). | The real fix is FNV's shared 2–4 s hit-bark timer ([hit barks](fo4_combat_feel.md#hit-barks)). The user put it off. |
| [D73](fo4_found_differences.md#d73) own mines | Not a difference: the player is their own ally, so no game lets their mine hurt them. | None. |

**Waiting on the next import of Fallout3.esm:** the D71 revert. The user
will build it with the next batch.

## Cases for the unbuilt fixes (2026-12-06)

The plan: give each "fixed in code, not built" row a case, so one build
confirms the backlog. Five were written in `tests/story/zz_mechanics/`:

| Case | Row | Holds in Fallout 3 |
|---|---|---|
| `02_time_scale` | [D19](fo4_found_differences.md#d19), [D58](fo4_found_differences.md#d58) | TimeScale 30 |
| `03_carry_weight` | [D28](fo4_found_differences.md#d28) | 150 + 10 × Strength: 200 at 5 |
| `04_action_points` | [D15](fo4_found_differences.md#d15) | 65 + 2 × Agility: 75 at 5 |
| `05_water_rads` | [D35](fo4_found_differences.md#d35) | Megaton's bomb pool: 20 rads × 0.1 a second |
| `11_skill_book` | [D43](fo4_found_differences.md#d43) | Science 20 → 21 from one book |

- `source_case` turns a condition's `GetAV <name>` into the source's actor
  value index (ours `Rads` is its 54), and a bare global in `GetGlobalValue`
  into the source's form, so the same files record in TTW.
- `temp/queue_mechanics.json` runs the Fallout 3 opening with checkpoints
  first. `02_time_scale` needs a cg04 save begun on the new build: a game
  started before keeps TimeScale 20.
- Still without a case, each needing more than a console check: own mines
  (D73: throwing one), vendors buying guns (D52: the barter menu), quest
  failure (D48: no console read of a failed quest found), ShowMessage
  numbers (D38: the box's text), the moon (D61), and the karma clamp (D30:
  RewardKarma is a different console line in each game, and `run` has no
  per-game form).

## <a id="batch-2026-12-09b"></a>Second batch of 2026-12-09 (release f3nv-0.27)

Committed as `b00b8caa`. The first build (`temp/test_queue/2026-12-09_batch2.log`)
stopped after ThePitt because code changed under it. It was rebuilt with the
fixes below through `build_plan --run`, and then queued
`temp/queue_batch3_2026-12-09.json` on the laptop
(`temp/test_queue/2026-12-09_batch3.log`).

**f3nv-0.27 crashed** on every conversation end in the first laptop run
(`temp/test_queue/2026-12-09_112104`, 9 crashes):
[trace-scene cast crash](../commentary/script_convert.md#trace-scene-cast-crash).
Fixed and released as f3nv-0.28. The rerun (`temp/test_queue/2026-12-09_134225`)
had no crash, crime 4 of 4 passed, and the opening stopped at cg02 on talk steps
(harness: Tab into an empty talk toggled the Pip-Boy, [tab-pipboy](fo4_story_tests.md#tab-pipboy)).
nv_story passed creation and Doc Mitchell, then the level-up menu opened over
Sunny's talk ([menu-at-once](../reference/fallout_leveling.md#menu-at-once)).
fo3_story passed MQ01–03, 05, 06, 08, 09 and 11. MQ04 timed out in Betty's
talk. MQ07 crashed once in the game's own HUD code: a compass texture load in
Scaleform, `root1.Menu_mc.FadeValue`, Fallout4.exe+1CEEB49, with no frame from
our DLLs or scripts. 171 of 635 soft checks failed; not yet sorted.
Still open from the first run: health rises by itself in `13_healing` (500,
520, 550, 610 before any stimpak), New Vegas rads 9 where 3 was expected, the
Broken Steel cap still 20 with no kill XP (passes since), and D3's warned
creature never attacking (the case could not tell). Both: [2026-12-13](#found-difs-2026-12-13).

Added after the commit, from Ghidra reads of the exes:

| Rows | Fix | Needs |
|---|---|---|
| [D2](fo4_found_differences.md#d2), [D34](fo4_found_differences.md#d34) crime, second pass | murder flags every Track Crime faction unseen; assault only the factions the victim or a detecting member shares; Minor Crime weapons (`FNV_MinorCrime`) flag nothing; `SendAssaultAlarm` picks its victim as FNV does | import, `--scripts-only` for every masterless plugin (shared `TES4_FalloutCrime.psc`, never compiled for Skyrim here); new case `zz_crime/03_murder` |
| [D37](fo4_found_differences.md#d37) flee | FNV's threshold T(tier) − m and its confidence boosts | F3NV.dll 6 (`flee.cpp`), import, `--scripts-only` |

Nine agents, each in its own worktree, handed back a patch. All were merged
into the main checkout. Each one's targeted tests pass, and 302
pass together after the merge; `test_formid_determinism` passes. The 8 changed
FO4 static scripts compile together with FO4's own compiler. No existing FormID moves;
the new records (keywords, the leveling globals and perk entries, the derived
stats ability, 8 "unscaled" need effects) are hashed by name. Nothing is
built or played.

| Rows | Fix | Needs |
|---|---|---|
| [D53](fo4_found_differences.md#d53) NPC fight | no converter bug: the bash is −7 like every attack; Stockholm's own FO3 script pushed him; the case's `setav aggression` fails in FO4 | rerun `10_no_stagger` |
| [D2](fo4_found_differences.md#d2), [D34](fo4_found_differences.md#d34) crime | CRIF on every actor (the second pass above replaced the hostility rule) | import, `--scripts-only` every masterless plugin |
| [D36](fo4_found_differences.md#d36), [D28](fo4_found_differences.md#d28) stats | Medicine and Survival scale healing (entry 29); melee + STR ÷ 2; poison resistance; FNV speed penalties; Hardcore sleep | import, `--scripts-only` |
| [D18](fo4_found_differences.md#d18) leveling | kill XP tiers, level cap, INT clamp, level-up menu at once | import (FO3, FNV, Broken Steel), `--scripts-only` |
| [D29](fo4_found_differences.md#d29) damage | FNV multipliers after DT, block DT | F3NV.dll (`fo4_runtime/fo4_condition/build.bat`), FNV import, `--scripts-only` |
| [D33](fo4_found_differences.md#d33) leveled spawns | LVLG, XLCM, XEZN exported and written; FO4's level-modifier mults set to the source's | `--export-only` then import, every FO3/FNV plugin but OWB and GRA |
| [D27](fo4_found_differences.md#d27), [D19](fo4_found_differences.md#d19) | no call on an unbinding scene; FO4's own Well Rested stopped | `--scripts-only`, import (new-game quest) |
| [D81](fo4_found_differences.md#d81), [D82](fo4_found_differences.md#d82) harness | a checkout push removes deleted files; `cg04_exit` adds 1000 health (the guards killed the player); `bye` waits while Butch's failure line plays | next `fo4_laptop push` |

New cases (not run): `zz_mechanics/13_healing`, `14_leveling`,
`zz_nv_mechanics/04_healing`; changed: `10_no_stagger`, `zz_crime/02_assault`,
`12_settings` (level-modifier mults), `fo3_opening/04_cg03`, `05_cg04`. New
row: [D86](fo4_found_differences.md#d86) (after a lost Speech challenge, our
talk returns to the topic list).

## <a id="batch-2026-12-09"></a>Batch of 2026-12-09 (built and run 2026-12-09)

**Results** (build 02:00–03:24, all 16 plugins; queue `temp/test_queue/2026-12-09_032433`, rerun
`temp/test_queue/2026-12-09_074418`):

| Job | Result | This batch |
|---|---|---|
| `fo3_mechanics` | 16 cases, 75 of 79 checks | `12_settings` all 16 values; `08_perks` `contract_killer` and `lawbringer` drop their Ear and Finger (D39) |
| `nv_mechanics` | 3 cases, 8 of 8 checks | fire gecko fights with its flame (D49); GRA challenges (D59) still pass |
| `fo3_crime` | theft missed (E on an empty crosshair) and shots missed | both from the save's locked controls layer ([D81](fo4_found_differences.md#d81)) |
| `fo3_opening` | 37 of 40 | same as 12-08 (`cg03_butch`, `cg04_exit`) |
| `nv_story` | through VMQTops, 63 of 303 checks failed (64 of 307 and 64 of 306 before) | no freeze at Legate Lanius ([D85](fo4_found_differences.md#d85)) |
| `fo3_story` | MQ01–MQ11, MQ05 now passes; 241 of 869 failed (233 of 858 before) | D27: EnclaveBroadcast 10 → 0, DLC05MZ1 8 → 0 errors; TraceScene still 22 |
| rerun (controls layer enabled) | 4 cases, 11 of 13 | D4 theft −5, D2 assault (first shot hits), D53 bites 0 staggers. Open: Stockholm never fires at Lucas, and Lucas's gun bash staggers him ([D53](fo4_found_differences.md#d53)) |

Not checked in game: D55 (no step sees a line not spoken), D49 doors and water, D27 Point Lookout.
The laptop still has `zz_mechanics/06_skill_book.f4test` from before its rename (a checkout push does not delete), so `skill_book` runs twice.

Six agents, each in its own worktree, handed back a patch against the main
checkout; all six are merged there, uncommitted, with their targeted tests
passing. Each row's status names what changed. The build (`build_plan --run`,
all 16 plugins: records and scripts) and the laptop queue
`temp/queue_batch_2026-12-09.json` ran as one chain, logged in
`temp/test_queue/2026-12-09_batch.log`; the rerun's queue is
`temp/queue_stagger_rerun_2026-12-09.json`.
New and changed cases: `zz_mechanics/08_perks` (`lawbringer`),
`10_no_stagger` (Aggression before `startcombat`, `no_stagger_bites`),
`12_settings` (16 `getgs` checks), `zz_nv_mechanics/03_creatures` (fire
gecko). No existing FormID moves; new: 4 alignment keywords and 5 settings,
hashed. The worktrees in `.claude/worktrees/agent-*` are kept until the
fixes are confirmed.

| Agent | Rows |
|---|---|
| settings | [D76](fo4_found_differences.md#d76) leveled locks, [D33](fo4_found_differences.md#d33) respawn and level jitter, [D63](fo4_found_differences.md#d63) V.A.T.S., [D35](fo4_found_differences.md#d35) breath, [D41](fo4_found_differences.md#d41) discovery XP, [D21](fo4_found_differences.md#d21) pickpocket and lock XP, [D15](fo4_found_differences.md#d15) FO3 AP regen |
| alignment | [D39](fo4_found_differences.md#d39) Contract Killer and Lawbringer (GetIsAlignment on an FO4 NPC), [D69](fo4_found_differences.md#d69) FO3 kill karma |
| creatures | [D49](fo4_found_differences.md#d49) doors, swimming, fire geckos |
| greetings | [D55](fo4_found_differences.md#d55) sneaking past a greeting |
| DLC overrides | [D27](fo4_found_differences.md#d27) Point Lookout mirelurks, the FNV profile's Nuka-World radio errors |
| runs | FO3 player attacks never land, the radroach that never fights ([D3](fo4_found_differences.md#d3); the case [could not tell](../commentary/record_convert_falloutnv_actors.md#aggro-case)), the VMQ02 hang at Legate Lanius |

What was known before this batch about the settings rows:

- [D76](fo4_found_differences.md#d76) leveled locks. Both exes compute
  `level + (int)fLeveledLockMult × level`
  (`fnv_decomp/src/fallout_shared/extradataobjects.cpp:248`). The cast
  makes the multiplier whole before it is applied. FO4 uses × 1.5, and no
  ESM sets it. Lever: write `fLeveledLockMult` as the source's value cut
  to a whole number. The FO3 default (1.5) comes from the mechanics
  session and wasn't re-read. FNV's exe code is SteamStub-encrypted, so
  read its initializers from the FO3 exe (`Fallout 3 goty/Fallout3.exe`)
  or the decompile.
- [D33](fo4_found_differences.md#d33) respawn and level jitter.
  - Fallout4.esm sets `iHoursToRespawnCell` 168, `…Cleared` 480 and
    `iCalcLevelAdjustUp`/`Down` 0.
  - FO3 and FNV set none of these, so their exe defaults apply (the row
    says 72 h). Neither the defaults nor the jitter values are read yet.
- [D63](fo4_found_differences.md#d63) V.A.T.S. The lever is to stop writing
  `combat_feel.VATS_SLOW` to `fVATSTimeMultTargetSelect`, putting back
  FO4's 0.04. It's hard to test with a case.
- [D49](fo4_found_differences.md#d49) doors. The lever is to set or clear
  the race's Can't Open Doors from the CREA flag.

Settings like these go through `combat_feel.CARRIED` (FO4 name ← source
name) or the FO3-only paths beside it, and their tests are in
`tests/test_fo4_combat_feel.py`.

## Things the last runs taught

- **Temporary refs:**
  - A non-persistent ref exists only while its cell is loaded, so a case
    must `coc` into the cell before it uses `{Plugin:id}`.
  - Interiors that nothing leads to aren't built; `zBoatsAndBait` is.
- **DLC popups:**
  - Outside Vault 101, the five FO3 DLC start boxes come up about 8 s after
    a `coc`, and they pause the game.
  - The harness's Enter and E often fail to close them (the flake in
    [fo4_story_tests.md](fo4_story_tests.md)).
  - `01_aggro_warns` stops the five start quests first: `DLC01Quest01`,
    `DLC02OA1`, `DLC03CreatorQuest`, `DLC04MQ01` and `DLC05MZ1`. Copy
    those five lines into any outdoor FO3 case.
- **The TTW recorder doesn't enforce checks:** "passed" means the recording
  ran. Read the timeline (`onstartcombat`, `pos`, `pkg` lines) for the
  outcome.
- **FO4 fight timelines:**
  - Build them from the run's Papyrus log:
    `py -3.14 -m tools.live.source_timeline fo4 <Papyrus.0.log> --plugin Fallout3.esm --out X.jsonl.gz`.
  - Forms in that trace can carry a different id from the source (Kendall
    showed as `9B61ED`), so find an actor by what it does, not by a fixed
    id.
- **Case-writing lessons from 2026-12-09:**
  - The FO3 `cg04_exit` save still has the opening's controls layer
    disabled ([D81](fo4_found_differences.md#d81)): no E, no shot, no swing.
    A load restores it, so an `Enable` holds only until the next load,
    death reloads included. A case that tests something else first runs
    `cqf F3NV_PlayerControls "F3NV_PlayerControls.Enable" 1 1 1 1 1 1 1 1`
    and `wait 2`.
  - A console `startcombat` is dropped when the attacker is Unaggressive or
    has no hostile reaction; set Aggression 2 first (and for two allies,
    `removefromallfactions`), as vanilla does. The console's
    `setav aggression 2` fails ("Item 'aggression' not found"): Aggression is
    the engine's actor value `000002BC`, so use
    `cf "Actor.SetValue" {Fallout4.esm:0002BC} 2`, not yet run in game.
  - Set a leveled actor's health after its cell has loaded, then `expect` it
    held: Stockholm (a `LvlHunter` template) lost a value set earlier.
  - Don't raise health to 100000 to see a hit: `GetHealthPercentage` still
    reads 1.0, and `GetAV health < 100000` holds with no hit (the actor's own
    modifiers lift it). Use about 1000 and `GetHealthPercentage < 0.995`.
  - A checkout push sends newer files but deletes none, so a renamed case
    stays on the laptop under its old name too.
- **Settings to remember:**
  - FNV's hit-bark timer is the INI's `fDialogHitSoundCooldownMin`/`Max`
    ([Audio]), 2 and 4 s.
  - FO4 has `fAggroRadiusViolatedWarnAttackRadiusMult` 0.33 and
    `fAggroRadiusViolatedAttackRadiusMult` 0.67, read at 0xd11d20 for shots
    fired near an actor. They aren't used for an approach.
