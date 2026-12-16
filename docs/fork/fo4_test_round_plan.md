# Test round for the 2026-12-12 build

What to run next, in which order, and what each run answers. It covers the
full build of 2026-12-12 (all 16 plugins) with the Tab fix and `F3NV.dll` 12
(companion rules, [D72](fo4_found_differences.md#d72)). The `D` numbers are
rows of [the found differences](fo4_found_differences.md).

**Rounds 1 and 2 are done (2026-12-13): [round 1](#round-1-results),
[round 2](#round-2-results). So are the rebuild and the reruns they asked for:
[night run](#night-results). Round 4 ran on 2026-12-14:
[results](#round-4-results). The four new sessions first ran on 2026-12-15:
[results](#sessions-results).**

## Contents

- [What we need to find out](#questions)
- [Round 1: the cases we have](#round-1)
- [Round 1: results](#round-1-results)
- [Stop rules](#stop)
- [Round 2: new cases](#round-2)
- [Round 2: results](#round-2-results)
- [Night run: results](#night-results)
- [Round 4: results](#round-4-results)
- [New sessions: first run](#sessions-results)
- [Next run: what changed in the tests](#next-run)
- [Round 3: by hand](#round-3)
- [After each round](#after)

## <a id="questions"></a>What we need to find out

1. **Does the build hold?** Freezes and crashes: D25, D27, D64, D65, D83, D85.
2. **Can the story be played?** The player's E press, the choice menu and Tab
   (D78), the stuck controls (D81), Butch (D87), people who were corpses
   (D88), scripts running during a talk (D47).
3. **Do the new rules give the source's numbers?** D2, D3, D5 to D9, D18, D23,
   D36, D53, D75, D86.
4. **What has no case at all?** Companions, V.A.T.S., sneaking past people,
   mines, the recipe menu, New Vegas past the Tops, and everything only an eye
   can judge.

## <a id="round-1"></a>Round 1: the cases we have (laptop, about 12 hours)

Queue: `temp/queue_round_2026-12-13.json`. Times are the last run's. The
short jobs that answer the most come first, and each opening makes the saves
the later jobs load.

| # | Job | Last time | What it answers | Compare with |
|---|---|---|---|---|
| 1 | `nv_story` (creation, opening, Goodsprings, main quest to the Tops) | 55 min | D65, D83, D85 (the teleport to 00131F98 and Lanius's tent), D78, E during a hello, the level-up menu waiting for Sunny's talk (D18), D84 | 14 of 15 cases |
| 2 | `nv_mechanics` | about 20 min | D23, D36 and D75 in New Vegas, D49 (the gecko), D59 | 3 of 6 not run last time |
| 3 | `fo3_opening` | 50 min | D87 (Butch), D78 (Amata, Mrs. Palmer), D79, D82. Makes a `cg04_exit` save on this build, which D81 needs | 39 of 40 |
| 4 | `fo3_mechanics` (25 cases) | over 20 min | D3, D7, D8, D9, D13, D18, D23, D28, D31, D36, D53, D57, D75, D86 | 22 of 25, 3 not run |
| 5 | `fo3_crime` | 6 min | D2, D5 (forgiven after three days), D4 | 4 of 5 |
| 6 | `fo3_pointlookout` | 49 min | D65, D83 (`DLC04MQ02` stage 150 stopped the game in both last runs) | 116 of 444 checks failed |
| 7 | `fo3_story` | 2 h | D81 on a fresh save, D47, D25, D26. Makes the `MQ11` save | 124 of 146 E presses had no prompt |
| 8 | `fo3_brokensteel` | 34 min | D64 (activation loop), D18 (cap 30) | 86 of 263 failed |
| 9 | `fo3_pitt` | 28 min | D67 (riot slaves), D88 (arena fighters) | 50 of 265 failed |
| 10 | `fo3_zeta` | 23 min | D66 (klaxon lights), D68 | 52 of 182 failed |
| 11 | `fo3_anchorage` | 16 min | D54 (stealth armor), General Chase's talk | 24 of 101 failed |
| 12 | `fo3_side` | 4 h 45 min | D88 (Shorty and Big Town), D6 (hiring Charon and Fawkes), D47, D48 | 40 talks opened no menu, 35 had no matching choice |

Two things to read beside pass and fail:

- `F3NV.log` on the laptop must name version 12 and say "companions hidden
  while sneaking: hooked".
- Count `CleanroomUI.log`'s Pip-Boy lines other than "listening" and "on a pad".
  With the Tab fix there should be 0; a run that opened it (2026-12-09) has 25.
  `event Pipboy` is in no run log, so counting that proves nothing.

## <a id="round-1-results"></a>Round 1: results (2026-12-13)

Played on the 2026-12-12 build, so nothing merged on 2026-12-13 was in it.
Runs: `temp/test_queue/2026-12-13_011347` (jobs 1 to 3),
`2026-12-13_033757` (the rest of job 3, then 4 to 12) and
`2026-12-13_150121` (the Anchorage rerun). Each row of
[the found differences](fo4_found_differences.md) holds its own result.

| Job | Cases that ran | Failed checks |
|---|---|---|
| `nv_story` | 13 of 14; crashed at the Tops ([D89](fo4_found_differences.md#d89)) | 38 of 188 |
| `nv_mechanics` | 3 of 5; a wrong id stopped `healing` near its end (fixed), `radiation` never loaded its save | 1 |
| `fo3_opening` | 40 of 40 over two runs | 9 in the first run; its last five cases passed in the second |
| `fo3_mechanics` | 24 of 24 | 7 of 139 |
| `fo3_crime` | 4 of 4 | 2 of 21 |
| `fo3_story` | 10 of 10 | 163 of 918, none new |
| `fo3_brokensteel` | 6 of 6 | 67 of 326 |
| `fo3_pitt` | 5 of 5 | 73 of 316 |
| `fo3_zeta` | 4 of 4 | 55 of 193 |
| `fo3_anchorage` | 4 of 4 on the rerun; the first try crashed at a load ([D90](fo4_found_differences.md#d90)) | 16, all seen before |
| `fo3_pointlookout` | none of 12 finished; crashed in the first quest (D89) | 7 of 39 |
| `fo3_side` | 26 of 26 | 240 different ones, 190 seen before |

**Confirmed in game:** D2, D4, D18, D23 (the sickness), D31, D36, D53, D75
(limbs), and D28's carry weight and poison resistance.

**Better, not proven:** D81 (22 of 141 presses in `fo3_story` found nobody,
from 124 of 146), D78 (the Pip-Boy never opened), D87 (one pass), D88
(Shorty and Red alive), D67, and one clean pass each at D83's New Vegas spot
and D85's tent.

**New:** D89, D90, D91 and [D92](fo4_found_differences.md#d92); D23's doses
and D27's missing spawns had their causes found in these logs.

**The round could not tell:** D3, D5, D35 and D23's max Health (faults of the
cases, corrected), D7 and D8 with a pistol (Lucas never equipped it), D64
(`DLC03EnclaveBase` is in no job), D65 at Point Lookout.

<a id="to-sort"></a>**Still to sort:**

- 7 talks in `fo3_story` and 9 in `fo3_side` listed no choices (D78).
- Jericho's missing reply after a lost challenge (D86).

<a id="late-timers"></a>**Sorted: two timers on an object the game has let
go** ("no native object bound"; read by the Found-Difs session 2026-12-13).
`MQ01SarahLyonsSCRIPT.OnTimer` (FreeformPowerArmor stage 10) and
`FFETriggerScript.OnTimer` (MS08 stage 200) are one harmless error: a GameMode
timer's last tick after the player has left. `SafeGameModeGate` calls
`IsAttached` on a cell that is gone and gets False, so the timer is not set
again until OnCellAttach or OnLoad starts it. That is read from the script, not
watched. The December logs hold 271 of them. `check errors` now leaves out this
one stack ([late ticks](fo4_test_layers_plan.md#late-ticks)); the script change
that stops the error stays planned (cost item 2 of
[script functions](fo4_plan_script_functions.md)).

<a id="ms16-ms18"></a>**Sorted: MS16 to MS18, the tests' own faults** (read
by the Found-Difs session 2026-12-13; no conversion fault found, one lead,
[D93](fo4_found_differences.md#d93)):

- MS16: the save is too early (the quest waits for CG04 and MQ05 at 200).
  Stage 20 pressed pod `000C09D8`, which does nothing for the player in
  Fallout 3 either; stage 10 arms `000B5544`. Overseer Mack is rightly
  disabled while the Overseer lives. Stages 140, 160 and 190 are endings that
  exclude each other, and the test had killed the Overseer at 140. Stages 210,
  215 and 240 need `MS16.Finish`, which the test never sets.
- MS17: the test asked for `0004362D`, an activator placed nowhere; the violin
  is MISC `000033FF`. Without it stages 100 and 150 can't happen. Stage 10:
  Agatha's Speech check was lost.
- MS18: Reilly is in a coma until Doctor Barrows or Medicine 60 wakes them, and
  the test did neither. Stages 20, 40 and 50 need the player in
  OurLadyHope01, the elevator repaired and five mutants dead. At 100 the
  Rangers were hostile because the test killed Brick, as in the source.

<a id="kill-from-afar"></a>**Sorted: MS02 stage 90, the test's order** (same
session). `AntAgonizerScript`'s OnDeath sets it, and ours matches the source.
The test met the AntAgonizer in Forge01, moved the player to Forge03, then ran
`.kill` from there: no Death line was traced, so OnDeath never ran. In
`2026-12-11_210745` the player was back beside the AntAgonizer, and the death
set the stage. New Vegas's Benny (VMQTops stage 43) looks the same. OnDeath
seems to wait while the actor is in a cell the player has just left; that is
inferred from the logs, not read in the exe. Uncle Roe's stage 50 came late
because an open box had paused the scripts.

Rory (MQ07 stage 80) and Amata (MS16 stage 200) have no Death line for
another reason: both are essential, in Fallout 3's records too, until a script
calls `SetEssential 0`, so `.kill` can't kill them.

<a id="route-tool-faults"></a>**Test tool faults behind these, fixed
2026-12-13 and used in [round 2](#round-2-results):**

- E goes only on a prompt holding the target's name
  ([named prompt](fo4_story_tests.md#named-prompt)).
- `activate` takes the reference a script names, `take` what can be carried
  ([named references](fo4_test_layers_plan.md#named-refs)).
- A stage that excludes an earlier one, or needs someone an earlier one
  killed, starts from the save again
  ([fresh save](fo4_test_layers_plan.md#fresh-save)): 15 stages of Fallout 3,
  57 of New Vegas.
- Other quests' stages, items, skills, Speech for challenges, variables and the
  player's cell are set first
  ([stage setup](fo4_test_layers_plan.md#stage-setup)).
- A kill goes to its target, and no talk's need is met by one
  ([kill](fo4_test_layers_plan.md#kill-near)).
- Harmless late timer ticks are no error.

The generated cases were made again with them; the hand-edited ones were left
(MQ04, MQ05, MQ11, the three New Vegas ones, DLC01Quest01, DLC03WQ01,
DLC04FF03). Still not set by the tests, so these stages can fail in round 2:
MS16 210, 215 and 240 (the script's own `Finish`), MS18 10 (Reilly's coma:
Doctor Barrows or Medicine 60), 40 and 50 (the elevator, five dead mutants).

Many failed talks in the story and side jobs are the test generator's: it
took a line that needs something the case never set. Fixed
([fewest needs](fo4_test_layers_plan.md#fewest-needs)); MS01, MS03, MS09,
MS16 and MS17 run again in round 2.

## <a id="stop"></a>Stop rules

Look in after each job. Stop the queue and fix first when:

- **The game freezes or crashes at a teleport** in job 1 or 6: the terrain fix
  (D65) did not work, and every long job is at risk. Read `hang.txt` first.
- **Most E presses have no prompt early in `fo3_story`:** D81 is not only in
  old saves. Jobs 7 to 12 would measure nothing but that.
- **`fo3_opening` makes no `cg04_exit` save:** the queue skips jobs 4 to 12 by
  itself unless an older save is on the laptop. An older save does not count
  for this round.

## <a id="round-2"></a>Round 2: new cases (written while round 1 runs)

Each case covers several rows at once. Ordered by rows answered for the work.

Written and run 2026-12-13 ([results](#round-2-results); queue
`temp/queue_round2_2026-12-13.json`):

- `zz_nv_rules`: a companion hidden while the player sneaks, the Charisma
  bonus (hits and Health printed, the ratio read by a person), rounds per
  shot (D45), the recipe menu, the player's own mine (D73), ten teleports to
  WastelandNV 23,9. Boone is made a teammate by the engine's call, not hired.
  Also Trudy, a food-only vendor, buying a rifle (D52), a Stealth Boy and
  Sneak 0 and 100 beside her (D54, D57), and New Vegas's own settings (D13,
  D14, D55).
- `zz_fo3_rules`: Jericho (not Charon, he stands nearer) as the control that
  Fallout 3's companions are not hidden, and ten Point Lookout teleports.
- Reruns, after the full build with F3NV.dll 14 and CleanroomUI.dll 18: the
  addiction cases of both games (D23), `01_aggro_warns` as rewritten (D3),
  Point Lookout (D89 cut it after 2 of 12 cases), and the side quests
  MS01, MS03, MS09, MS16 and MS17 with regenerated talks
  ([fewest needs](fo4_test_layers_plan.md#fewest-needs)).

`DLC03EnclaveBase` (D64) and Zeta's `DLC05Asm` (D66) are in no queue yet.

Still to write: `vats` (D16's hit chance), a greeter passed while sneaking
(D55, no step sees a line not spoken), `legs and weight` in New Vegas, the
rest of `shots` (D40, D29), `disguise`, a companion's kill XP (D6) and hiring
one through his talk.

| Case | Set-up | Rows |
|---|---|---|
| `nv companion` | Boone hired through his own talk; sneak past a Legion patrol, then fight with Charisma 1 and 9 | D72 (not detected, damage by Charisma), D6 (kill XP share), D51, D75 (an essential companion gets up after 10 s) |
| `fo3 companion` | Charon, the same steps | The control: none of D72's rules may apply, and his kills pay no shared XP (D6) |
| `vats` | One target near, one far, one cloaked, from a save with V.A.T.S. ready | D16 (95 % cap, half for a cloaked target), D14 (no crit meter) |
| `sneak past` | A greeter and a guard, at Sneak 0 and 100, then with a Stealth Boy | D55, D57, D54, D70 |
| `teleport soak` | The two bad spots ten times each, with interiors between | D65, D83, D85: they came once in many runs, so one pass proves little |
| `legs and weight` | Cripple one leg, then both; light and heavy armor; a drawn big gun | D13, D28, D75 (a stimpak's share per limb) |
| `shots` | Gauss and plasma at 10 and 60 m, with and without armor | D45 (rounds per shot), D40 (no falloff), D29 (ammo after DT) |
| `own mine` | Lay a mine and step on it; stand at half its radius | D73, D22 |
| `recipes` | One New Vegas campfire and one workbench: list, Accept, quantity | The [recipe menu](fo4_crafting_plan.md#built), which has never been opened in game |
| `vendor` | Sell a gun to a food-only vendor | D52 |
| `disguise` | NCR armor beside an NCR sniffer | D34 |

Then widen New Vegas. Fallout 3 has route runs for its main quest, side quests
and five DLCs; New Vegas stops at the Tops. `fo4_quest_plan` and
`fo4_stage_sweep --routes --chain` write the cases the same way, in this order:
the main quest from the Tops on, Dead Money, Honest Hearts, Old World Blues,
Lonesome Road, then the side quests.

## <a id="round-2-results"></a>Round 2: results (2026-12-13)

Played on the full build of 2026-12-13 (commit 47e537b3, all 16 plugins,
`F3NV.dll` 14, `CleanroomUI.dll` 18). Runs: `temp/test_queue/2026-12-13_174321`
(Point Lookout, the side quests) and `2026-12-13_211653` (the two rules jobs
again; their first tries were lost to test tool faults). No game crashed or
froze.

| Job | Cases that ran | Failed checks |
|---|---|---|
| `nv_rules` | 11 of 12 and the report; `teleport_soak` stopped at its first step | 14 of 92 |
| `fo3_rules` | 8 of 8 | 5 of 41 |
| `fo3_pointlookout` | 11 of 11 quests, the first full pass | 83 of 515 |
| `fo3_side` (MS01, MS03, MS09, MS16, MS17) | 5 of 5 | 112: MS01 30, MS03 53, MS09 14, MS16 11, MS17 4 |

**Confirmed in game:** D5 (forgiven after three days), D23's sickness in both
games, D36 with Better Healing, D45's Gauss Rifle, D52's food vendor, D75's
limbs in New Vegas, the recipe menu (list, cook, Tab), the settings of D13, D14
and D55, and ten teleports to Point Lookout's bad spot (D65, D83).

**Fails in game:**

- D3: the warned radroach never attacks.
- D35: 2.56 rads where about 20 are due; a drift out of the water is not ruled
  out.
- D73: the player's own mine did nothing (one run). Since found
  [right](#night-results).

**The round could not tell:** D23's addiction (both cases asked `HasSpell`, which
cannot see one; it [passes](#night-results) since: [the right check](../reference/fallout_chems_radiation.md#addiction-check)),
D54's and D57's hiding, D72 (its control failed,
and Boone never fired), D75's 10 s (between 5 and about 10 s), D3 up close.

**New:** [D94](fo4_found_differences.md#d94) (add-ons share script names; fixed
in code) and [D95](fo4_found_differences.md#d95) (some new Fallout 3
games lose a few quests' scripts). The log that showed it was the start-up check
before the Point Lookout job; the job itself loaded a save, so it was not hit.

<a id="quest-variables"></a>**Sorted: the test set the wrong variable.** A
route's fallback set only the global that conditions read, not the quest
script's own variable, so the scripts still saw 0: MS03's food storage never
counted. Fixed ([quest variables](fo4_test_layers_plan.md#quest-variable-fallback)),
210 steps in 44 cases. It explained less than first thought: with the fix,
MS03 failed more checks, not fewer ([why](#ms03-route)).

**Also sorted, the tests' own:**

- MS01: the test drops the player into the mutants' den, and Red dies in the
  fight before the later talks.
- MS09: entering Meresti without Robert's permission turns the Family hostile,
  as in the source, and Ian's lines follow from that.
- MS16: Overseer Mack is disabled while the Overseer lives, and 210, 215 and 240
  need `MS16.Finish` (both [known](#ms16-ms18)).
- Point Lookout: 26 of the 83 are Papyrus errors. Most come from
  `DLC04LvlManTribalRunBySCRIPT.OnTimer` on None and the refused
  `DLC04TheBrainNPC` binding; both look harmless.

**Still to sort:** Point Lookout's failed talks and routes (Desmond, Nadine,
Marguerite, Plik), and the side quests once rerun with the variable fix.

**Test tool faults, fixed 2026-12-13:** a load may take 300 s (New Vegas needs
about 130 s at the main menu); the replies of `GetDetected`, `IsSneaking` and
`IsBleedingOut` are read; the New Vegas `teleport_soak` loads the cell before it
uses the marker. The first is confirmed by the New Vegas rerun, and
`GetDetected` and `IsSneaking` by the Fallout 3 one; the other two have not run.

**Next:** done in the [night run](#night-results).

## <a id="night-results"></a>Night run: results (2026-12-14)

Played on the 11 plugins rebuilt on 2026-12-13 (build code 1356545c; the other
five were unchanged), `F3NV.dll` 14, `CleanroomUI.dll` 18. Runs:
`temp/test_queue/2026-12-13_night`. No game crashed or froze.

| Job | Cases | Failed checks, round 2 to now |
|---|---|---|
| addiction, both games | all passed | the round 2 check was wrong |
| 30 new Fallout 3 games | 30 of 30 clean | - |
| `fo3_side` | 5 of 5 | 112 to 127: MS01 30 to 30, MS03 53 to 67, MS09 14 to 15, MS16 11 to 8, MS17 4 to 7 |
| `fo3_pointlookout` | 11 of 11 quests | 83 to 87: 29 Papyrus errors, 33 route steps, 25 talks |
| `nv_rules` | 11 of 11 | 14 to 7 |

`zz_report` is marked failed whenever any check before it failed.

**Confirmed in game:**

- D23's addiction, both games: none after two Jets, addicted after six.
- D95: 30 new Fallout 3 games, none lost a quest's scripts. The same check finds
  the four lost quests in the round 2 log. The main menu took 9.6 s (median),
  against 10.6 s over 72 earlier starts.
- D94: Plik's line on the rules ends with `set DLC04FF06.basicsTop to 1`. It now
  runs, and the two topics it opens appear; in round 2 they never did.
- D83: ten teleports to New Vegas's bad spot, WastelandNV 23,9.
- D75: Trudy is still down after 5 s and up within the next 10 s, so not Fallout
  4's 20 s.
- D72, hiding: Trudy loses Boone while the player sneaks, finds him once he is no
  teammate, and loses him again as a teammate.

**Not a difference:** D73, the player's own mine did nothing, as in round 2. That
is right: the check expected the wrong thing. No game lets a shooter's mine hurt
an ally, and `PlayerFaction` is its own ally in Fallout3.esm and FalloutNV.esm.

**Could not tell:** D72's Charisma (Boone never fired); D54 and D57 in New Vegas
(Trudy did not see the player even standing, so the hiding checks prove nothing).

**The side quests:** no quest failed to reach a stage in the end, but 59 of the
127 are route steps that did not happen by themselves, after which the test may
set the variable or stage. So these runs do not show the quests can be played
through.

- <a id="ms03-route"></a>MS03, read for stages 10 to 30 only: there the quest
  works and the test plays it wrong. The quest moves its variables by itself, and talking to
  Moira gave stages 10 and 14. The test wants an exact value the quest has
  already passed (`MS03a1` is 4, it waits for 3 and sets it back), and hands in
  the radiation job without taking it or being irradiated. Later stages not read.
- MS17 stage 10 is new: the player got stuck 230 units from Agatha, so no talk
  opened. The same talk worked in round 2.
- MS01, MS09 and MS16 fail as [before](#round-2-results).

**Point Lookout:**

- Plik's payment line needs 1,000 caps on the player, and the test gives none.
- DLC04FF03 stage 101 (Marguerite's second batch) is new; not read yet.
- The other talks (Desmond, Nadine, Obadiah, Marguerite, Kenny) fail as in round
  2; not read yet.

**Next:** [the corrected tests](#next-run).

## <a id="round-4-results"></a>Round 4: results (2026-12-14)

Two runs, no crash and no freeze:

- `temp/test_queue/2026-12-14_154505` on the full build of 27e5022d with the
  [corrected tests](#next-run). Stopped during `fo3_story` to rebuild.
- `temp/test_queue/2026-12-14_202404` on the full rebuild of d70a685f (#141 and
  #143 fixed, all 16 plugins, no existing FormID moved), then the #144 script
  hotfix.

| Job | Run | Cases | Failed checks |
|---|---|---|---|
| `fo3_mechanics` | first | 26 of 27 | 6 of 164 |
| `fo3_side` | first | 5 of 5 | 179 to 97: MS03 95 to 47, MS01 31 to 28, MS09 19 to 7, MS16 18 to 8, MS17 16 to 7 |
| `fo3_pointlookout` | first | 11 of 11 | 57 of 518 |
| `nv_mine`; `fo3_checks` (speech challenge, mine) | second | all passed | 0 |
| `fo3_pointlookout` | second | 11 of 11 | 63 of 516 |
| `fo3_story` | second | 10 of 10 | 140 of 977 (163 of 918 on 2026-12-13) |

`fo3_story` by quest, 2026-12-13 to now: MQ01 19 to 14, MQ02 9 to 14, MQ03 15
to 12, MQ04 33 to 31, MQ05 29 to 20, MQ06 10 to 7, MQ07 20 to 23, MQ08 3 to 3,
MQ09 8 to 8, MQ11 17 to 8.

**Confirmed in game:**

- D73, both games: a live mine pays 5 XP when disarmed, the player's own pays
  none. The first E press sometimes misses, so the case presses again when no
  XP came.
- D86: a lost Speech challenge with Jericho returns to his topic list; a won one
  gets his answer.
- D3, D35 and D23's two failures in the first run are gone.

<a id="topics-second-load"></a>**Topics lost from the second load (#141):** Fallout 4
holds a quest's topics and scenes only while the quest runs. From the second
save load in a session, a script's Topic property on a quest that is not
running binds to None. In the built Fallout3.esm the 55 lost topics were all on
quests that don't start with the game; of the 124 never lost, 122 were on
start-game quests. Fixed by looking the topic up by id when it is used
(`script_convert/topic_lookup.py`). Binding errors, before to after:
`fo3_story` 6,595 over 6 loads to 121 over 10 loads, none a converted topic;
Point Lookout 315 to 46. "Cannot speak a None topic" 3 to 0 in Point Lookout,
1 in the story.

**Point Lookout's `mySelf` (#144):** the tribals' `mySelf` is set only in a
guarded OnLoad, so while they are disabled it stays None, as in Fallout 3, and
every call through it failed: 713 errors in the second run. The fix skips such
a call while the ref is None (`script_convert/load_set_refs.py`). It went out
as a hotfix of 41 scripts after the run; not played.

**Not a fault:** "Failed to find variable `::X_var` … using version from save"
after the rebuild. A test save made before a script changed holds one
suspended frame per script; it aborts once and the script runs on.

**A test's fault:** `heard` needs a trace line, and a dialogue line writes one
only when it has a fragment script. Jericho's 0001E089 and 0001E085 have none;
the earlier passes heard an unrelated bark. The case now checks the menu each
line leads to.

**Still failing:**

- `fo3_mechanics`: Lucas Simms holds his 10mm and never fires (D7, D8).
- Point Lookout, new in the second run: DLC04FF04 stage 152, Kenny opens no
  menu; DLC04MQ02 Papyrus errors at its start and stage 5; DLC04MQ03 stage 80,
  Desmond is in combat with the player, so no menu.
- `fo3_story`: 140 checks, not sorted yet.

## <a id="sessions-results"></a>New sessions: first run (2026-12-15)

Four sessions for rows that had no case: arena (`zz_fo3_arena`, `zz_nv_arena`),
world (`zz_*_world`), society (`zz_*_society`) and DLC spots (`zz_*_spots`).
Queues `temp/queue_arena.json`, `queue_world.json`, `queue_society.json`,
`queue_spots.json`. Runs: `temp/test_queue/2026-12-15_170453` (8 jobs on our
build; `nv_spots` lost when this PC logged off) and
`temp/test_queue/2026-12-16_015339` (`nv_spots` and four source recordings).

| Job | Cases | Failed checks |
|---|---|---|
| `fo3_arena` | 4 of 5 | 2 of 22, both controls |
| `nv_arena` | 4 of 5 | the companion case crashed the game ([#164](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/164)) |
| `fo3_world` | 5 of 6 | 13 of 63; 25 waits unmet |
| `nv_world` | 5 of 6 | 7 of 85; 27 waits unmet |
| `fo3_society` | 4 of 7 | 4 of 16 |
| `nv_society` | 6 of 8 | 7 of 28 |
| `fo3_spots` | 3 of 5 | 6 of 28 |
| `nv_spots` | 1 of 2 | 2 |
| `ttw_chatter`, `fnv_chatter`, `fnv_spots` (source) | recorded | - |
| `ttw_spots` (source) | stopped | `setstage DLC01Quest03 155` did not convert |

The unmet waits are the setting groups that still run Fallout 4's value
([D17](fo4_found_differences.md#d17)), listed, not failed.

**Passes:**

- D17: the settings carried so far read the source's values, both games.
- D11, D12, D37: their settings, both games.
- D46: Colin Moriarty level 10 with 70 Health at player level 5; the Nightkin
  sniper 140 Health.
- D32: Gob's and Anderson's death items.
- D30: karma stops at 1000 and -1000, both games; New Vegas fame follows its
  point rules and caps at 15.
- D61, New Vegas: the forced weathers read their classes.
- D68: the Zeta samurai sits to meditate. D66: the klaxon stages run without an
  error (the light itself is not read).
- D62: night-sky pictures taken, not looked at yet.

**A crash:** `BGSDecalManager::InitializeNonSkinnedDecal` when Boone's rifle
hit the fire gecko; a converted impact data on the stack. New signature:
[#164](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/164).

**Case faults, nothing measured:**

| Row | Fault |
|---|---|
| D24, D42 radio | `IsPlayerRadioOn`, `GetPlayerRadioFrequency`, `IsPlayerListening` are Papyrus natives, not console commands: every read printed nothing |
| D50 Can't Wait | T never opened `SleepWaitMenu`, even in the control cells |
| D50 trespass | the query parser rejects `Is Trespassing Value 1.00` |
| D50 Off Limits, Fallout 3 | Jack Smith never saw the player in Andale's basement |
| D71 barks | `talking` counted 0 lines in 3 minutes in both saloons: `IsTalking` is not true for barks |
| D67 | `{ThePitt.esm:0100A9C6}` is no form |
| D91 | Broken Steel's "has been loaded" box blocked the switch |
| D38 | no message box from the workbench |
| D92 | 0 of 30 hits on the warhead in 180 shots; the Laser Detonator's tutorial box popped |
| D6 Fallout 3, D32 ammo | controls: the radroach was already dead; Lucas did not hold the 10mm |
| D61 Fallout 3 | `TranquilityClear` never became current |

**Not known:**

- D34: the disguise pulse quest never started after the NCR fatigues went on;
  the case or our disguise conversion.
- D6 in New Vegas: the case crashed the game before Boone's kill.

**Next:** the case fixes and #164 are with sub-sessions; then rerun the four
sessions.

## <a id="next-run"></a>Next run: what changed in the tests (2026-12-14)

Its Fallout 3 cases and both mine cases ran in [round 4](#round-4-results);
the New Vegas companion and sneaking cases were not in it.

| Case | What was wrong | Now |
|---|---|---|
| The route cases of 18 quests and DLC quests | [held states, the talk reopened without its guides, two conditions on one variable read as one](fo4_test_layers_plan.md#held-states) | made again by the corrected generator |
| MQ04, MQ05, MQ11, DLC03WQ01, DLC01Quest01 | still an older generator's output | made again |
| MS03 | radiation and injury were set as variables, which the quest script undoes | the player is irradiated and hurt |
| Plik (DLC04FF06) | no 1,000 caps: they come from Fallout3.esm | the player gets them |
| Desmond (DLC04MQ02) | a message box closed the talk after the right choice, which was then never offered again | [offered again, last](fo4_test_layers_plan.md#steer-again) |
| Marguerite (DLC04FF03) | `brewReady` never set, no ingredients | both given |
| Nadine (DLC04MQ03), Obadiah (DLC04FF02) | they open with a greeting the test had no reply to | [replies to greetings](fo4_test_layers_plan.md#greeting-replies), tried last; 202 talks in 50 cases get them |
| Kenny (DLC04FF04) | `movedIn` missing | set; he may still run off mid-talk |
| `companion_charisma` (D72) | a teammate fights only who fights the player or them, so Boone ignored Doc Mitchell | Doc attacks the player first |
| `stealth_boy`, `sneaking` (D54, D57) | Trudy had walked out of the saloon | held, brought to the player and [turned](fo4_story_tests.md#turn) to them; the Stealth Boy is used standing |
| `mine_disarm`, both games (D73) | no case | new: a live mine pays 5 XP, the player's own pays none |

## <a id="round-3"></a>Round 3: by hand (two sittings)

Only for what a test can't judge: looks, sound and feel. Skip a sitting if
round 1 stopped on a freeze.

**New Vegas, about 60 to 90 minutes, a new game, Hardcore on**

| Where | Look at |
|---|---|
| Doc Mitchell's | Lips, a seated talk, E while he talks, Tab while looking away from him (no Pip-Boy), tags and traits |
| Goodsprings | Sunny's walk and idles, a chair and a bar stool, the campfire recipe menu, grass and lights at night, the moon (not red) |
| The fight with the Powder Gangers | Do people take cover and flee, do shots come in bursts, does anyone stagger, barks |
| The road to Primm | Distant land and trees, seams, weather changing, music, radiation from a water source, thirst and hunger pace |
| Primm | The trooper's greeting, the Vikki and Vance casino, prices |
| Novac, by fast travel | Hire Boone, sneak with him, open his menu, dismiss him and get the gear back |

**Fallout 3, about 60 minutes, from the round 1 `cg04_exit` save**

| Where | Look at |
|---|---|
| Springvale and Megaton | First step outside, the E prompt on people, Stockholm, Lucas Simms, Moira's talk and shop |
| Moriarty's | A lost Speech challenge goes back to its own choices (D86), hacking, a lock |
| Megaton's bomb pool | The rads effect by stage, RadAway, Doc Church |
| Big Town | Shorty and the others alive (D88) |
| A dungeon | Music, detection while sneaking, V.A.T.S. slow-down, dismemberment |

For anything wrong, the place and what you were doing is enough. The logs
carry the rest.

## <a id="after"></a>After each round

1. Compare each job with the last column above: new failures first, then old
   ones that are gone.
2. Sort the failed checks of jobs 6 to 12 into harness, conversion and source
   behavior. Batches 12 to 15 were never fully sorted.
3. Set each `D` row's status, with the run that shows it.
4. When rounds 1 and 2 have no crash and no new failure, and the sittings
   found nothing that blocks play, `fo4-testing` is ready to merge into `main`.
