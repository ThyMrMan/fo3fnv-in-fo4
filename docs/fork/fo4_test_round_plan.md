# Test round for the 2026-12-12 build

What to run next, in which order, and what each run answers. It covers the
full build of 2026-12-12 (all 16 plugins) with the Tab fix and `F3NV.dll` 12
(companion rules, [D72](fo4_found_differences.md#d72)). The `D` numbers are
rows of [the found differences](fo4_found_differences.md).

**Round 1 started 2026-12-13.** The queue file passed `fo4_test_queue --check` on
2026-12-12.

## Contents

- [What we need to find out](#questions)
- [Round 1: the cases we have](#round-1)
- [Stop rules](#stop)
- [Round 2: new cases](#round-2)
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
- Count `event Pipboy` lines during talks. With the Tab fix there should be 0.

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

Written 2026-12-13, not run (queue `temp/queue_round2_2026-12-13.json`):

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
