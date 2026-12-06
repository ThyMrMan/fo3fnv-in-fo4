# Handoff: found differences, 2026-12-06

Where the work on [fo4_found_differences.md](fo4_found_differences.md) stands,
for the next session. That page is the source of truth: one row per
difference between our Fallout 4 build and the original games. Every row
has its case, its lever and its status.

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

## Status of the last batch

| Row | State | Next |
|---|---|---|
| [D1](fo4_found_differences.md#d1) Kendall vs radroaches | Closed as accepted. TTW's Kendall wins because `TaleOfTwoWastelands.esm` gives his armor DT 3; FO3 keeps Fallout3.esm's data ([cripple](fo4_d1_kendall_plan.md#cripple)). | Two D1 trials are still in the code, uncommitted: animation-driven delay 0 (`combat_feel`) and weighting toward the plain swing (`attack_races`). Keep them or revert them. |
| [D3](fo4_found_differences.md#d3) aggro radius | Fixed and built. Neither game attacks at once at 200 units of a 256 radius; the old build did. | Warn-then-attack wasn't shown in either game: TTW attacked in 1 of 2 runs. TTW's roach sat ~100 units away for 14 s without attacking, against the FNV guard rule as read ([aggro radius](../commentary/tes5_import_falloutnv_actors.md#aggro-radius)). FO4's warn path for a creature isn't read yet. Vanilla FO4 radroaches are Unaggressive with radii 1050 / 881 / 305. |
| [D71](fo4_found_differences.md#d71) hit barks | Carrying FO3's 0.01 chance and threshold made it worse: 5 and 4 Hit lines a fight, against 2.1 on FO4's values and TTW's 2, 2, 0. The two settings are taken back out of `combat_feel.CARRIED` (in code, not yet built). | The real fix is FNV's shared 2–4 s hit-bark timer ([hit barks](fo4_combat_feel.md#hit-barks)). The user put it off. |
| [D73](fo4_found_differences.md#d73) own mines | Built (`iProjectileMineShooterCanTrigger` 1). | No case and no in-game check yet. |

**Waiting on the next import of Fallout3.esm:** the D71 revert. The user
will build it with the next batch.

## Next batch (started, nothing changed yet)

The user asked to queue the next set of fixes. These are the candidates,
with what is already known:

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
- **Settings to remember:**
  - FNV's hit-bark timer is the INI's `fDialogHitSoundCooldownMin`/`Max`
    ([Audio]), 2 and 4 s.
  - FO4 has `fAggroRadiusViolatedWarnAttackRadiusMult` 0.33 and
    `fAggroRadiusViolatedAttackRadiusMult` 0.67, read at 0xd11d20 for shots
    fired near an actor. They aren't used for an approach.

## Uncommitted work

The tree has many uncommitted changes. Most come from earlier sessions and
are the user's to commit after testing in game. This line of work touched:

- `tes5_import/record_types/actors_falloutnv.py` and `actor_common.py`: the
  aggro radius;
- `fo4_import/spike/actor_data.py`, `creatures.py` and `npcs.py`: the AIDT
  takes the settings;
- `fo4_import/spike/combat_feel.py`: own mines carried; hit barks taken back
  out;
- `tests/test_import.py` (the aggro radius test);
- `tests/story/zz_mechanics/` (new);
- the docs linked above, with the new `fo4_found_differences.md` and
  `fo4_d1_kendall_plan.md`.
