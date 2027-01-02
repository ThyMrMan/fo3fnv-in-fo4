# Plan: story runs that catch scene bugs before anyone plays (2026-11-17)

Status: built and running on the test laptop: FO3 into CG02 and FNV through the Vit-o-matic pass for both sexes ([progression plan](fo4_opening_progression_plan.md#order)). Status lives in [ROADMAP.md](ROADMAP.md).
Expands the [autoplay plan](../plans/fo4_autoplay.md) and the
[regression plan](../plans/fo4_regression.md) with what upstream's harness already
does for Morrowind and Oblivion.

**Goal.** A converted opening (FO3's Vault 101, FNV's Goodsprings) plays
itself in a hidden copy of the game. The run reports every place it
went off course: a line missing or swapped, a stage that never came, a
speaker facing away, an idle cut mid-line, guests leaving their seats. A
fix is proven against that report before the user plays it.

## Contents

- [Why the earlier plans miss these bugs](#gap)
- [What each approach would have caught](#coverage)
- [What upstream built](#upstream)
- [1. A hidden test instance](#instance)
- [1b. A dedicated test machine](#laptop)
- [2. Story cases](#cases)
- [3. The behavior recorder](#recorder)
- [4. The source game as the answer key](#baseline)
- [5. The data audits: what they can and can't see](#data)
- [How far it goes](#reach)
- [Order and effort](#order)
- [What it needs from the user](#needs)

## <a id="gap"></a>Why the earlier plans miss these bugs

The bugs that took the most rounds since 2026-11-10 were all in the
FO3 opening's scripted scenes, and all about timing and behavior:

| Play test | Bug | Kind |
|---|---|---|
| 2026-11-16 | Dad didn't walk to the intercom (FO3's Once Per Day flag) | package condition |
| 2026-11-16 | Dad talked to the wall after the intercom, an idle looping | idle never released |
| 2026-11-16 | Dad stood still instead of walking to the BB gun room | greet fired outside its trigger |
| 2026-11-17 | Dad's intercom reply never played for a male player; a generic greeting instead; the party stopped | wrong line chosen |
| 2026-11-17 | Dad's idles cut mid-line in the Scene6 talk | the 11-16 idle release firing late (4 of 11 releases) |
| 2026-11-17 | Dad facing away at the surprise | FO3's `Look` turns the body, FO4's `SetLookAt` the head |
| 2026-11-17 | Guests standing after the Overseer, sitting again elsewhere | lead: 469 nearby re-evaluations in the session, 22 to 36 actors each |

The [autoplay plan](../plans/fo4_autoplay.md#check-quests) sets each stage
directly and proves "this stage's machinery works". That skips exactly
the part that broke: the stage is reached, but by the wrong line, late,
or with actors doing the wrong thing. Its dialogue check `Say`s each topic
alone, so a line chosen wrongly in context (the male intercom reply) still
passes. Nothing in either plan watches where an actor faces, what idle it
plays, or whether it stays seated.

## <a id="coverage"></a>What each approach would have caught

| Bug | Data audits today | Autoplay plan as written | Story case | + recorder | + source baseline |
|---|---|---|---|---|---|
| Dad not walking to the intercom | no | no (stage set directly) | yes: `until` the stage times out | yes | yes |
| Idle looping at the wall | no | no | no | yes: idle running past the line's end and the package change | yes |
| Greet outside its trigger | no | no | yes: Dad's line heard far from the range | yes: distance at the line | yes |
| Male intercom reply | partly: a scene-target audit could ([below](#data)) | no (Say per topic) | yes: `hear` names the wrong INFO | yes | yes |
| Idle cut mid-line | no | no | no | yes: idle stop inside a line | yes |
| Facing away | no | no | no | yes: heading to the listener during the line | yes |
| Guests standing | no | no | no | yes: sit state dropped with no package change | yes, and it says whether FO3 did the same |

Rows marked "no" under data are runtime behavior: the records are right,
the engine does something else with them. Only a run can see them.

## <a id="upstream"></a>What upstream built

`bryantmh/tes4skyrim` master, read 2026-11-17: its headless testing
commentary (`headless_testing.md`), `tools/live/test_instance.py`, `tools/live/hidden_launch.py`,
`game_bridge/sandbox/`, `fo4_runtime/common/test_runner.{h,cpp}`, and 184
case files under `fo4_runtime/*/testdata/quests/` (Morrowind main, Temple,
Tribunal, Bloodmoon, Tamriel Rebuilt, Oblivion main, Nehrim main).

- **A hidden, isolated instance.** Hard links to only the vanilla files
  plus the converted mod, launched suspended on its own Windows desktop (it
  renders and ticks, but never takes focus or input), with a DLL that
  answers Documents and LocalAppData from a sandbox folder so the player's
  INIs, saves and logs are never touched. Muted by keeping the audio
  session at zero, so line lengths stay real. Launch to ready in 4 to 5 s.
- **Faster than real time.** `iFPSClamp=N` advances each frame a fixed
  1/N s: N=6 runs about 11 times faster.
- **Story cases** in a small step language, played as a player would:
  `talk`, `ask`, `choose`, `bye`, `activate`, `walk`, `hear <speaker>
  [text]` (a line begun, from the subtitle queue), `until <ticks>
  <condition>`, `expect`, `run` for console stand-ins (`coc`, `kill`).
  A case never sets a stage a player couldn't.
- **Checkpoints**: a save after each passing case, and `--from <case>`
  reruns from there, so a fix is retested without replaying the quest.
  `repeat_case` runs one case N times in a row, because one pass proves
  nothing for an intermittent bug.

The FO3 opening is mostly scenes the player watches, which is what `hear`
and `until` cover.

## <a id="instance"></a>1. A hidden test instance

Port upstream's instance to Fallout 4. Checked in the installed 1.11.240
`Fallout4.exe`: it reads `iFPSClamp`, `bAlwaysActive`,
`sStartingConsoleCommand`, `bDialogueSubtitles` and `fAudioMasterVolume`,
and imports `SHGetFolderPath` (the call upstream's sandbox answers);
`f4se_loader.exe` and `f4se_1_11_240.dll` are installed.

- **The folder**: hard links to Fallout 4's own files, F4SE, the Address
  Library, and the built mod folders the run needs (the plugins, archives,
  `F3NV.dll`, Cleanroom UI, `F3NV - Trace`). This replaces the autoplay
  plan's MO2 `Autoplay` profile: no MO2, no window, and the user can keep
  using the PC.
- **Hidden launch**: upstream's `hidden_launch.inject` starts the game
  suspended on its own desktop, loads the extender's DLL and calls its
  start export. Step 2 reads `f4se_loader.exe` for F4SE's equivalent
  (which export, which arguments) before porting it.
- **The sandbox DLL** answers My Games from the instance's own folder.
  It is a test-only DLL, never shipped ([needs](#needs)).
- **Speed**: `iFPSClamp` with the rate measured on the instance, as
  upstream did; cases that assume time use `until`.

**Built (2026-11-17), not yet working end to end:**

- `tools/live/fo4_test_instance.py`: `build` hard-links the game, F4SE and
  the mods of an MO2 profile (default "Fallout 3") into `<drive>\Fallout 4
  Test` (754 files, 14 mods). It copies config files (`.ini`, `.json`,
  `.txt`) instead, so the game never writes into a mod folder. Slot N
  lives in `Fallout 4 Test N` with its own pipe and desktop. Fallout 4's
  new-game intro (`Video\Intro.bk2`, which MQ101 stage 0 plays,
  interruptible; its menu is `PlayBinkMenu`) cannot be emptied: an empty
  file leaves the menu open on a black screen (2026-11-17), so a case
  skips it with T twice: the first shows the skip prompt, the second
  skips (Esc does nothing).
- `tools/live/hidden_launch.py`: upstream's launcher. F4SE starts the same
  way SKSE does: `f4se_loader`'s stub and `StartF4SE` at ordinal 1.
- `fo4_runtime/fo4_test/`: `TESSandbox.dll` (upstream's, unchanged) and
  `F3NVTest.dll`, a CommonLibF4 plugin with a pipe.
  - The pipe speaks `game_bridge.py`'s protocol (`ping`, `status` with the
    open menus, whether the player exists, and the player's cell;
    `console`; `button`).
  - `console` runs a line through `Script::CompileAndRun` on the main
    thread and returns what it printed. Two engine details, checked in the
    1.11.240 exe:
    - Handlers print only in console mode, the thread-local byte at 0x830
      (`RE::TLS::consoleMode`; `GetStage`'s print helper `0x59CB40` tests
      it). The console menu sets it around each line; the bridge does too.
    - `ConsoleLog::AddString` drops new text once the log holds 0xFFFE
      characters, so a long session returned nothing. The bridge empties
      the log (`BSString::Set`, `0x1E64F0`) before each line and returns
      what is in it afterward.
  - `button` presses the open message box's button with that label, as its
    Flash button does: `0x107A2A0` (ID 4486575) closes the box and gives
    the callback the index. `currentMessage` is at menu+0xF0 on 1.11
    (CommonLibF4's header says 0xE8). A button whose conditions fail is
    blank (" ") in `buttonText` and missing from the movie's `List_mc`, so
    the bridge lists and counts only the shown labels: FO3's schematics
    workbench (`SchematicsWorkbenchMsg`, 8 buttons) with only the Dart Gun
    known holds `None, " ", Dart Gun, " " x5` and shows two rows, Dart Gun
    at list index 1.
  - `coc` from the main menu waits for `status.player`: a `coc` before the
    player exists crashes in `PlayerCharacter::CenterOnCell`.
  - A line that holds the main thread past 20 s (`coc`) answers
    `E_LOADING` and still runs; the task owns its result, because an
    earlier version wrote into a stack frame that was already gone and
    killed the game.
  - `build.bat` builds both DLLs; CommonLibF4 is mirrored from `tools_ext`.
- Measured: the redirect works (INIs, logs, saves and Plugins.txt all go
  to the sandbox); every F4SE plugin loads; the main menu is reached; the
  console answers there.
- **Open:** after `coc QASmoke` from the main menu, the hidden game's
  memory and Papyrus log did not move for over 3 minutes, although the
  bridge kept answering. Suspected: Fallout 4 does not run the load while
  its window is not active, even with `bAlwaysActive=1`. Not yet
  diagnosed.

## <a id="laptop"></a>1b. A dedicated test machine

Built and first run 2026-11-17. A dedicated laptop runs the
cases with the game visible and in front, which sidesteps the stall of
the hidden instance. This PC keeps building and fixing; it drives the
laptop over SSH with `tools/live/fo4_laptop.py`:

| Command | Does |
|---|---|
| `setup --host H --repo R --mo2 M [--profile P] [--fallout3 F] [--falloutnv N]` | Saves the laptop's address, its copy of this checkout, its MO2 folder and its Fallout 3 and New Vegas installs |
| `push` | Sends what differs by size or time, as one tar stream: this checkout as git sees it (tracked and new files, so uncommitted work goes too), the test DLLs, the profile's enabled mods, and its modlist, plugins and INIs. Removes files gone from a pushed mod folder, from the story cases (`tests/story` and the generated case folders) and from the checkout files the last push sent ([mirror](#push-mirror)) |
| `run [--profile P] <case args>` | On the laptop: builds the instance, then runs `fo4_story_cases --visible` and streams the log back. `--profile` (also on `push`) uses that MO2 profile instead of the saved one |
| `record [--game falloutnv] -- <recorder args>` | On the laptop: records Fallout 3 (the default) or New Vegas itself with `source_record` ([the answer key](#baseline)) and streams the timeline back |
| `fetch [--out DIR]` | Brings back the run's Papyrus log, F4SE logs (crash logs included), run log and the original games' timelines |

- **Why a scheduled task:** a program started over SSH runs outside the
  logged-on desktop and can't show a window. `run` creates an interactive
  task (`schtasks /it`) that starts the run in the user's session.
- **`--visible`:** the game runs on the `Default` desktop. Once the main
  menu is up, its window is brought to the front with an Alt tap, then
  `SetForegroundWindow`. The sandbox profile and the mute stay on.
- **Windows' `tar.exe` and `ssh.exe`, by full path:** Git's GNU `tar`
  reads `C:` in a path as a remote host.
- **The laptop needs:**
  - OpenSSH Server with this PC's key;
  - Python 3.14 (`py -3.14`) with `requirements.txt`;
  - Steam (offline mode works) and Fallout 4 with F4SE;
  - the MO2 folder, on the same drive as Fallout 4 (the instance is hard
    links);
  - a user logged on, with sleep, screen lock and the screen saver off;
  - for `record`: GOG Fallout 3, made 1.7.0.3 by the Anniversary
    patcher, with FOSE 1.3 beta 2's DLLs (see [the answer key](#baseline)),
    and Steam New Vegas 1.4.0.525 with xNVSE.
- **The laptop is reached by its address** (its LAN IP, given to `fo4_laptop setup --host`): its name
  resolves only now and then, `.local` included. Reserve the address in
  the router.
- Watch it with Steam Remote Play, Parsec or VNC, not Remote Desktop:
  disconnecting an RDP session locks the console, and the game stops
  drawing.
- <a id="push-mirror"></a>**A checkout push removes what it sent before
  (2026-12-09).** It used to only add: `zz_mechanics/06_skill_book.f4test`,
  renamed `11_skill_book` here, stayed on the laptop and `skill_book` ran
  twice. Now this PC keeps the list of checkout files each push sent
  (`fo4_laptop_pushed.json` in the settings folder, per host and repo), and
  the next push removes those the checkout no longer has. Under `tests/story`
  and the generated case folders, which the laptop never writes in, it also
  removes any file the checkout lacks, so a case pushed before the list
  existed goes too. Nothing else is touched: the laptop's logs, saves,
  evidence and recordings were never pushed, so they are on no list. The
  removal is the mods' (`send`'s `stat` and `remove`).
- <a id="push-order"></a>**A push sends first and removes last
  (2026-12-14, #127).** The laptop's own checkout runs `stat` and `remove`.
  Removing came first, so after the Skyrim pipeline went (728 files) the old
  code deleted modules it still imports, then stopped at
  `_navgrow_native.cp314-win_amd64.pyd` (access denied; no other process held
  it). After that neither command could start, and no push could repair it.
  Sending needs only the laptop's `tar`. If a checkout is ever left like that
  again, `send(..., fresh=True)` sends all of it without asking.
- <a id="push-list"></a>**Each push has its own file list (2026-12-14,
  #130).** `tar` reads the list while it sends. It was one fixed file in the
  temp folder, and `tests/test_fo4_laptop.py` wrote it too: run during a mod
  copy, it ended the push with "Couldn't visit directory" and the queue with
  it. The list now has a temp folder of its own, deleted after the push.
- <a id="ssh-timeouts"></a>**Every ssh call has a time limit (2026-12-16).**
  Windows' OpenSSH Server sometimes leaves a session open after its command
  has ended; keepalives don't end it, since the connection is still alive. On
  2026-12-07 `schtasks /end` did this; on 2026-12-16 the
  `if exist ...\fo4_laptop.py` probe of a push held a queue for 53 minutes
  between jobs, until its `ssh.exe` was killed. Now, in `fo4_laptop.py`:
  - short commands (`ssh_run`) get a closed stdin and are killed after a time
    limit, which is logged: the probe 60 s and 3 tries, `stat`/`remove`
    600 s and 2 tries, a stop command 60 s once. A probe that never answers
    stops the push instead of sending the whole checkout as new;
  - a push's or fetch's tar stream (`piped`) is ended after 2 hours;
  - a followed command (`run`, `smoke`, `record`; `passing`) is ended as a
    lost connection after 30 minutes with no output (the laptop ends a stalled
    run at 25), so `run` and `smoke` follow it again; `query`, `status` and
    `stop` after 5 minutes.

### <a id="relaunch"></a>Runs that stop themselves (built 2026-11-30)

The runs of 2026-11-23 and 2026-11-30 spent hours proving nothing: 140
relaunches (5.3 hours) on a save that never loaded, 193 on one that did not
exist, 38 FO3 cases run at the main menu after the first failed, and DLC
sweeps that passed "10 of 10" with no quest in them (a wrong export path).

- **Nothing tested fails.** `fo4_quest_plan` stops on a missing export
  folder; `fo4_stage_sweep` exits 1 and writes no report case when no quest
  is swept; a run with no case file or no case stops; `report` fails when no
  `check` ran since the last one. Each report covers only its own checks.
- **A relaunch starts from a save.** The last checkpoint made, else the
  run's own start save (dropped before). A case with neither that does not
  load its own save or begin with `coc` is listed as `not run`.
- **`--keep-going` gives up.** After 3 failures in a row that are alike (the
  main menu, or the same step and reason with numbers masked), or of cases
  that each go on from the one before, the rest are listed as `not run`.
- **A game that never answers, or stops answering between cases,** fails its
  case instead of ending the run with a traceback.
- **`--minutes M`** starts no case after M minutes. `fo4_laptop run` also
  ends a run whose log has not grown for 25 minutes, and follows it again
  after a lost connection (SSH keepalive, 6 tries).
- **The runner keeps the machine awake** (`SetThreadExecutionState`): on
  battery the laptop sleeps after 3 minutes.

<a id="quiet-load"></a>**A load may go quiet (2026-11-30).** On f3nv-0.23's
New Vegas the first `coc` held the main thread for about 75 s, reading
about 4 GB, with the main menu still up and no loading menu. The bridge got no
reply in 30 s and the run failed as "the game is hung" (smoke, twice). After
such a silence `wait_status` keeps asking until its own deadline (180 or
240 s; `tests/test_fo4_quiet_load.py`); the smoke then passed. Launch to test
cell took 108 s, against 69 s on 0.17 (profile `DLC Test NV`, three more
mods). In the Papyrus logs the silent step (between the DLC04 bind error and
the first property warning) took 35 s on 0.17 and 74 s on 0.23. Loading a
save pays it too, once a game. What it reads is open:
loose files are 1.3 MB of it (Faster Loose Files' count). The stall is before
any plugin's game-data-ready handler. The ten New Vegas archives hold 4.3 GB of
`AnimationFileData`, about what is read; add-ons' copies of the game's are
[left out since](fo4_plugin_layout.md#master-copies), not timed.

### <a id="checkpoints"></a>Checkpoints (built 2026-11-30)

`fo4_checkpoints`: after `save`, the runner waits for the file to be written
whole (20 s, asked twice) and only then counts it as a checkpoint; three FO3
runs asked for one an open terminal had kept the game from saving. Each has a stamp in
`_profile/checkpoints/<save>.json`: the instance's enabled plugins and a
hash of their sizes and times. Loading one whose plugins this run lacks, or has
in another order, fails at once, naming them; one from another build, or
unstamped, is noted and used. Plugins added since do no harm: the game starts
them in the save, as it does for a player who adds a mod to a running game. To
2026-12-28 they were refused too, and the five Fallout 3 mod cases, which add
their mod to `f3nvtest_cg04_exit_male`, never began.
A light plugin (`.esl`) that only changes its masters' records is left out of
the list (`only_overrides`): a save holds none of its ids, so a patch mod can
come and go (2026-12-26, the look patches of #401).
A case that saves by itself (`run save <name>`) is held to the same: no file,
and the case fails. Before 2026-12-24 it went on: `vnv_extender_smoke` loaded a
save two days old, and every mod case after it ran on that save. The game does
not save under a message box (Agua Fria's load order notice was up), so the step
takes up an open box first.

**After a failure a run makes no more checkpoints (2026-12-05).** With
`--keep-going` the cases after a failed one go on from an older save, which
lacks what the failed case did. Their saves looked good and were not: on
2026-12-04 `vcg01_farewell` failed, `vcg02_meet_sunny` then passed from
`vcg01_tags_traits` (Doc's farewell, and the trigger that gives back
fighting, skipped), and its checkpoint held a player who could not attack.
Every later bottle case loading it clicked six times with no `attackState`.

**What makes a case's checkpoint.** A case is saved when every plain step
passed and no earlier case of the run failed. A failed `check` is set aside
for the `report` case and does not stop the save; a failed plain step ends the
case before its last steps, so its state is not the one the next case expects,
and no save is made. So the FO3 opening writes a fresh `cg04_exit` save only
in a run where everything before it passed too: on 2026-12-08 and 12-09
`cg03_butch` had already failed ("the dialogue menu stayed open" at its
`bye`, [below](#bye-waits)), so even a passing `cg04_exit` would have saved
nothing.

<a id="bye-waits"></a>**`bye` counts from the list, as `choose` does
(2026-12-09).** `cg03_butch` failed at its `bye` exactly when Butch's Speech
challenge was lost: in the three passes with a dialogue log (12-07 fo3g and
fo3h, 12-08 nofreeze_opening_2) his topic answered with the won line (`08CD1B7F`, FO3
`01CDEC`, a Goodbye that ends the talk); in both failures (12-08, 12-09) with
the failure copy `0810274A`, FO3 `021495` "Get lost, Poindexter." The case
takes either outcome, but `bye` gave only 6 s counted from the pick
(`CleanroomDialogue.log`, 12-09):

- +0 to +5.0 s: Butch's failure line (trace `021495` Begin 1857.24, End
  1861.90). The menu lists nothing and takes no Tab: the presses at about +0
  and +3 s log no key event.
- +5.0 s: Butch's topic list comes back (the talk goes on after a lost
  challenge, as in FO3).
- +6.3 s: the third Tab lands: `leave by back`, `left the talk (stopped scene
  080DD72E)`, and the DialogueMenu's close event (`freeze: talk 18 ended`).
- about +9 s, past the 6 s: a DialogueMenu is open again with nothing listed
  (the failure shots show Paul Hannon's and Wally Mack's HELLO lines,
  `01D733` "Snake life forever." and `01D732` "Back off."), and `bye` failed.
  A menu reopening for a short line right after a talk closes is common in
  these logs (Amata's talk 2 opened 13 ms after talk 1 closed, 3 s long). The
  log is cut there (the game was stopped before it flushed), so who spoke
  first in that talk is not known.

So the harness gave up, not the talk: `bye` now holds its count while the
open menu lists nothing (the NPC's answer, or a talk opened right after), at
most `EMPTY_WAIT` (240 s) more, as `choose` does, and presses Tab again every
3 s. A menu that never closes still fails. `leave_other` calls it too, so a
wrong speaker's talk that lists nothing gets the same hold before the bridge
hides it.

<a id="bye-always"></a>**A route talk's `bye` runs even when its stage is done
(#99).** Every step of a generated talk is skipped once the stage it is for is
done, and `bye` was too. The NPC's line often sets that stage as it ends, so the
talk stayed open: in the 2026-12-27 run Moira's menu was still up while the next
steps gave the player 225 rads and waited 10 s for `MS03` to notice. The quest's
timer rightly waits while the player talks (`held: dialogue` from 20:13:05 to
20:14:52), so the check failed, and later ones with it. 371 steps in 58 cases
had this. With no talk open `bye` does nothing.

<a id="tab-pipboy"></a>**Tab only while the talk lists its choices
(2026-12-09).** f3nv-0.28's `cg02_mrs_palmer` failed with the Pip-Boy open
(`temp/test_queue/2026-12-09_134225/fo3_opening`). Amata's answer to "I
really have no idea" is FO3 INFO `0784C3`: three responses, a goodbye whose
end sets CG02 21. The case hid her menu right after the pick and set 21
itself, so her line went on in scene 2264 (`FNV_Shared_Scene2264`) and
reopened a talk with her, listing nothing for 27 s, just as E went to Mrs.
Palmer. `leave_other` pressed Tab every 3 s into it. No Tab reached the talk:
each one opened or shut the Pip-Boy (CleanroomUI.log loads the Pip-Boy movie
every 6.2 s, and the trace's `menu|PipboyMenu` flips every 3 s). The
passing run `2026-12-09_032433` did the same thing, but there an even
number of presses left the Pip-Boy shut. In the failing run an odd number
left it open. The open Pip-Boy paused the game and the walk nearer Mrs.
Palmer stuck. Butch never sitting down (16) most likely follows from the
paused game. So `leave` (used
by `bye`, `leave_other` and `alone`) presses Tab only while the menu lists
something, and the Amata and Mrs. Palmer cases wait for the stage their
answer's end sets (21, 20) before their D78 fallbacks hide the menu.

<a id="box-in-talk"></a>**A box over a talk is accepted (2026-12-09).**
f3nv-0.28's FO3 story run (`temp/test_queue/2026-12-09_134225/fo3_story`)
lost 22 checks of MQ01 stages 20–60 to one box. Confessor Cromwell's talk
opened at 14:52:18 (`CleanroomDialogue.log` talk 1). At 14:52:32 Broken
Steel's `DLC03StartMessage` ("Your level cap has been raised to 30", shown by
`DLC03CreatorQuestScript`'s GameMode 60 s after the player leaves the Vault)
came up over it. The box paused the game: Papyrus logged nothing from
14:52:32 to 14:59:05, and the talk stayed open, listing nothing, for 643 s.
Each later `talk` waited for that talk to close ("another conversation stayed
open") and each `bye` found nothing to Tab, until stage 60's `walk` took the
box (`unexpected box accepted`) and the talk ended. So `talk`'s wait for an
open talk (`wait_closed`) and `bye` accept a box first (`accept_boxes`), as a
player does. Game side, D47's hold (in code, not in 0.28) holds that GameMode
body in a talk, as FO3's menu mode did.

<a id="trade-in-talk"></a>**A trade window in a talk is closed (2027-01-02).** In Honest Hearts' *MS03*
(`dlg_0103/hh_dlg`) `steer` picked Follows-Chalk's "Let's trade equipment.", a guide of its route. The line opens the
companion's trade window (`OpenInventory`), which pauses the game and the talk under it; `heard` and `bye` then waited
20 minutes and three steps failed with "the dialogue menu stayed open". `steer` and `bye` close a `ContainerMenu` now
(`close_stray`). 16 cases name that option.

<a id="level-up-in-route"></a>**A level-up before a talk is left (2026-12-10).**
In batch 8's FNV story run (`temp/test_queue/2026-12-10_140834/nv_story`),
VMQ01's last stage paid 1,000 XP (level 1 to 4). Our level-up menu waited out
Jessup's talk and opened 13 s later, just as the route sweep began VMQ02 with
"talk to Benny". Nothing closed it: `talk` pressed E for 30 s under it and
failed, and it was still open in the run's last snapshot. So `accept_boxes`
first leaves the menu with Back (`leave_level_up`: `ProcessUserEvent Cancel`,
which keeps the points unspent), as a player does before talking on. `talk`,
`bye`, `load` and `settle` do this, never a plain `wait`: the opening's `tags` and
`traits` steps wait for that same menu.

<a id="level-up-pause"></a>**That menu pauses the game, and a `wait` counts on
(2026-12-29).** `f3nvtest_cg04_exit_male`, the save most Fallout 3 cases load,
has a level to spend, so the menu opens about 3 s after the load. Until
something closed it (the first `coc`, a talk) the game's clock stood still while
the case's `wait`s ran out. Read in the running game: the actors' clock
(`Fallout4.exe` 0x3302074) stayed at 3.351 s for good. So a check that
something does *not* happen passed whatever the game does: `fo3_player_limbs`
(#99) "showed" a crippled limb that stays crippled, where Fallout 4 mends it
([limbs stay](../reference/fallout_injury.md#limbs-stay)), and action points
never came back. `load` now leaves the menu in the 6 s it waits after a load,
and `settle` whenever it opens; 13 cases lost their own copy of that. A
Fallout 3 case that waited right after its load and passed before 2026-12-29
proves nothing about time.

A notice box does the same. With the menu closed, `fo3_player_limbs` passed
again: a DLC's radio notice opened 25 s after the load and no script pass ran
for the next 92 s, all of its `wait`s. So a `wait` over 10 s now takes up a
notice box, as `until` and `settle` do, and leaves one with a choice. A shorter
`wait` leaves the box to the next step, which may be its `answer`.

<a id="face-while-greeted"></a>**Manny Vargas walks off from his own talk
(open, 2026-12-10).** VMQ01 stage 50's talk with Manny failed in all six NV
story runs since 2026-12-05 ("no dialogue menu").

In batch 8, E started his greeting (`FNV_Greetings_Scene1`, line 0015FBAD,
176 units away), and its end started `FNV_Shared_Scene0`'s choices phase.
But Manny stayed on his patrol package (`FNV_NovacVargasPatrolToNest`) and
kept walking, and `DialogueMenu` never reached the menu stack.

Facing him was not the cause. In batch 9 (`2026-12-10_154342`) `talk` turned
the player to him every 3 s and the talk still failed. Right after the moveto,
the player walked about 640 units after him and stayed 649 units away, so
Manny walked at the player's pace. Next: whether our greeting scene stops a
speaker's patrol, as FNV's talk does.

<a id="stuck-controls"></a>**No prompt: our control layer left disabled
(open, 2026-12-11).** In batch 9b's fo3_story (`2026-12-10_183103`), 114 of 136 E
presses read crosshair `None`. By quest, MQ01–MQ04 and MQ06–MQ09 had no prompt
at any press, on any NPC; MQ05 (from stage 85) and MQ11 had them. A press with
no prompt never reached the NPC: Sentinel Lyons' 10 prompts matched her 10
`Activate` traces exactly.

On the test laptop, at `f3nvtest_cg04_exit_male` (made on an older build) and
`f3nvtest_MQ02_male`, `DumpInputEnableLayers` showed one layer,
`F3NV_PlayerControls.Disable()`, holding Movement, Fighting, Sneaking, Jumping,
POV change, VATS and Favorites. Activate was enabled. The HUD crosshair
(`CenterGroup_mc.HUDCrosshair_mc`) was hidden. `cqf F3NV_PlayerControls
"F3NV_PlayerControls.Enable"` with all eight arguments (a call without them
does nothing) cleared the layer, and the crosshair and Dr. Zimmer's prompt
came back. `ForceEnablePlayerControls` did not bring the crosshair back. The
opening checkpoints up to `cg04_atrium` had the layer clear.

**The layer travels in the saves (batch 10b, 2026-12-11).** With
`Disable`/`Enable` traced, fo3_story's session (from 08:01) called neither
before MQ05 stage 80, whose `Enable` cleared Movement and Fighting at 09:08.
Yet the MQ05 checkpoint (saved 09:12) loads with the layer holding Movement,
Fighting, Sneaking, POV, VATS and Favorites, and no `Disable` runs at that
load. A game load at 09:10 (stage 85's 25 CG04 binding errors are the
load's; the runner loaded nothing) brought an older save's layer back. Every
story save descends from `f3nvtest_cg04_exit_male`, made on an older build
with the layer disabled, so in-game `Enable`s are undone at each load: 124 of
146 presses had no prompt, MQ01–MQ09; MQ11, after MQ09's 09:48 `Enable` and
no load, had prompts. The fo3_opening run on the current build disables only
from FO3's own stages and re-enables each (Fighting stays off through CG02, as
FO3's data says); it stopped at CG02, so no new `cg04_exit` checkpoint exists
yet.

Still open:
- Whether the current build's opening reaches `cg04_exit` with the layer
  clear.
- With the layer clear, Doctor Li (MQ03, `FNV_MQ03DoctorLiWaitForPlayer`)
  still showed no prompt at 113–120 units, though the crosshair named her.

<a id="after-needs-its-saves"></a>**A job after a failed one needs the saves it
loads (2026-12-11).** A queue job with `after` used to run whenever the job
before it saved any checkpoint. fo3_story loads `f3nvtest_cg04_exit_male`, so
after an opening that failed at CG02 it loaded an older run's save instead,
with that build's bugs (the [stuck layer](#stuck-controls)). Now, when the
job before failed, every save the job's cases `load` must be among the ones
it saved this run; else the job is skipped.

<a id="walk-ends-in-dialogue"></a>**A walk ends when a dialogue opens (2026-12-11).**
An NPC whose package greets from farther than the walk's radius can reach the
player first: in batch 10b, Butch's `CG02ButchFindPlayer` greeted at 143 units
while `walk … 100` went on, and the walk failed "stuck 121 units" with his
greeting already up. The player cannot move in dialogue, so `walk` now returns
when `DialogueMenu` is open; the case's next step (`menu`, `choose`) checks
which dialogue it is.

<a id="walk-ends-in-reach"></a>**A stuck walk within reach of its target's prompt
ends there (2026-12-17).** Mrs. Palmer sits in a booth in CG02: the table held
the player 109 units off while `walk … 64` went on, and the walk failed "stuck"
with her `E) TALK` prompt on screen. Walks to the Overseer's office door and
desk failed the same way the same day. Once a walk is stuck (after its
sidesteps and paths), it now aims inside the target's bounds from up to
`REACH_UNITS` (150, the activate reach) and ends when the activate prompt shows;
the case's next step (`talk`, `activate`) checks the prompt's name.

<a id="stand-on-navmesh"></a>**No prompt: aim at the middle, from the navmesh
(2026-12-09).** MQ05's four talks with the Project Purity intercom
(`MQ05MainframeIntercomRef`, FO3 `08536F`, TACT `MQ05Intercom01`) fail in
every FO3 story run since `2026-12-07_fo3story` ("no dialogue menu",
crosshair `None` at all 27 aims). The converted talking activator works:
in `2026-12-07_wide3` the HUD showed "Activate 'INTERCOM'", E reached
`MQ05IntercomScript`'s OnActivate and the trace logged `Scene|FNV_Greetings_Scene0|`
`[fALLOUT3_MQ05IntercomScript < (0808536F)>]` and the intercom's line
`0001E85A`; in `2026-12-07_fo3story` stage 70's third E did the same (line
`0007C250`). The fault is where the player stands and aims:

- `player.moveto` puts the player at the intercom's own spot. The room's
  floor is z 8000 (its `UtlRm*` pieces and the sandbag in front), the
  intercom spans z 8106–8138 on the wall, and the player ends at z
  8113–8137, on top of it or behind its back (local y −11; its bounds are
  y 0..12). The `path` step then counts 13 units as arrived.
- With no prompt at any spot, `sight` left the aim on its last spot, a corner
  of the bounds, and E went there.

From that same spot (−1240, 1544, 8134) wide3 saw the prompt at the first,
middle aim. Wide3 loaded a `cg04_exit` save made on an older build; every
failing run loads the one `2026-12-07_fo3h` made. What in that save hides the
prompt there is not known (the HUD reads `None` over most NPCs in those runs
too, while E still reaches them).

So `sight` aims at the middle again when no spot shows a prompt, and
`activate` with no prompt moves the player to the nearest navmesh
(`ObjectReference.MoveToNearestNavmeshLocation`, the engine's own "where a
player can stand") and looks again from there when that moved them. A player
already on the navmesh (an NPC's talk) does not move, so it costs nothing
there. Story cases talk to one talking activator (this intercom, 8 steps in
the two MQ05 cases) and activate 30 other non-actors (FO3 4 ACTI, 20 CONT,
4 MISC; FNV 2 DOOR), all through `activate`. Not yet run in the game.

<a id="step-clear"></a>**No prompt from inside the target (2026-12-31).** `player.moveto` a door puts the
player on the door's own spot, on the navmesh already, with the camera inside
it: The Pitt's `DLC01AshurDoor2REF` (`01007E01`) showed no prompt at any of
the 27 aims, twice, and its stages 50 and 55 were never set. `activate` then
puts the player 64 units past each side of the bounds in turn, on the navmesh
there, until the prompt shows. Not yet run in the game.

<a id="force-greet-elsewhere"></a>**A force greet in the target's place is
answered (2026-12-09).** The same run's MQ04 died at stage 15 ("talk 1 with
Betty", case line 574): George Neusbaum's force greet (package
`MQ04GeorgeForceGreetPlayer`, FO3 INFO `02582F` "What can I do for you,
sport?") opened as E went to Betty. Its three choices have no Goodbye and our
menu offers no `[Leave]` there; no Tab press reached the list in 20 s (no key
event logged), the bridge hid the menu, and George's scene
(`FNV_Shared_Scene2576`) opened it again at once (talk 19), so the
`wait_status` timeout escaped as a case failure. `leave_other` now answers
such a talk with its last row (where `[Leave]` sits when offered; George's is
"Who is Betty?", a Goodbye), up to 3 times, before hiding it, and a talk still
open fails the step, not the case.

<a id="cut-off-talk"></a>**A talk the test jumps out of never ends (2026-12-31).** A `player.moveto` or `coc`
during an open talk shuts the dialogue menu, but the talk's scene goes on waiting for the player's answer. While it
waits, no other talk opens, and our quest scripts count the player as talking. A player can't be moved like this, so
it is the test's fault. In the New Vegas run of 2026-12-30 Vulpes's walk-up talk outside the Tops was cut off this way
and kept 27 of the NCR route's 29 failed talks from opening; Broken Steel's start save had Colonel Autumn's talk still
waiting in it (7 of 8 failed talks). `run` now leaves an open talk before a jump, unless it is the talk of the one
jumped to. For a save that already holds one, `talk` compares the player's scene (the bridge's `status` gives `scene`)
before the first E and after an E that opened nothing: the same scene is stopped with the console's `stopscene`, and
the run prints `HUNG TALK`. One of those with no jump before it is worth a look: the game would hang the same way.

<a id="named-prompt"></a>**E only on the one the test means (2026-12-13).**
`talk` and `activate` take a name after the reference, and then press E only
while the prompt holds that name. `sight` used to stop at the first spot of the
target with any prompt. Over every run so far, 416 of the route talks' presses
had the speaker's own name in the prompt and 43 had another's: Reilly's bed (8),
an airlock control in front of Doctor Li (5), a bodyguard in front of Benny
(4), surgical tools beside Wernher (4). When only others' prompts show, the
player stands on the navmesh and looks again, then walks nearer; no E goes to
the wrong one. A door gets no name, because its prompt shows where it leads.
A thing named after its owner does not count as the owner (2026-12-31): 18 of
40 presses meant for Caesar went to "Caesar's Throne".

<a id="greeted-while-aiming"></a>**No E into a talk that opened while
aiming; a stray container closed (2026-12-09).** In the f3nv-0.28 FO3 story
run, MQ03 stage 20's Harkness case failed with his second menu listed ("He
doesn't live here...") where it expected the first ("I'm looking for my
father."). Harkness's Say Once greeting `046BAA` "Hold it right there."
opened on its own (talk 10, 15:26:49.84 in `CleanroomDialogue.log`) while
`activate`'s `sight` was still aiming. Its E landed 4.8 s later in the open
menu as `action accept` and picked row 0. `activate` now takes a `hold` test
after the aim, and `talk` holds while a DialogueMenu is open, which `talk`
then takes as the speaker's own. In the same run, Sentinel Lyons' MQ09
talks timed out with a `ContainerMenu` open: an E that missed her opened a
container, and every later E went into it. `talk` now closes a
`ContainerMenu` (`STRAY`) before each E.

`choose` with a `-` alternative used to count its seconds from the step's
start, not from when the menu listed. Three Dog's answer in MQ02 stage 200
ran 20 s: the pick was at about 15:24:26.4, "Then Rivet City is where I'm
headed." was listed at 15:24:46.39, and the 20 s step had just given up. The `-` alternative now waits for the list as every other
`choose` does. A way that ended closes the menu or lists other prompts, so
nothing is lost.

Not the cause, found on the way: after a lost challenge our talk returns to
Butch's topic list ("Hey, it's none of my business." ... `[Leave]`), where
FO3's `CheckTopicInfoChance` (FalloutNV.exe 0x83e850) marks the challenge a
refusal and takes a Say Once one off the current list, and the TTW recording
([speech roll](fo4_source_recording_plan.md#speech-roll)) saw "the challenge
left the list": FO3 most likely goes back to the challenge's own choices
("Leave her alone..." ... "I'll just be going now."). Our failure copies take
the line's next step, the topic list (`conversation.Conversations._next`).
Suspected, not played.

<a id="cg04-exit"></a>**`cg04_exit`: the player died at the entrance
(2026-12-09).** Its walk failed "stuck 2436 units from 08024720 at 10210,
5192" in both runs of 12-08 and 12-09. The Papyrus log shows why: after
Amata's goodbye (stage 145) the four guards (`CG04GuardsToEntrance`) fight
the player, who arrives with 38 and 0.5 health left after the radroaches and
Security Chief Hannon. Their batons killed it (11 hits in 13 s; one hit), and Fallout 4
loaded the last autosave: the entry from the tunnel into Vault101a, at CG04
stage 120 (the failure's `sqs`), before the switch. The walk then paths from
the tunnel toward the door and stops at `CG04SecretDoorREF` (10240, 5120),
closed again, which only a non-player opens. The one pass (fo3h, 12-07)
traced no hit on the player. The case now raises the player's health by 1000 (`modav`)
for the walk, waits 5 s first (the closing talk can hold the engine's path:
the first `path` moved the player under 20 units in fo3h and 12-08; on 12-09
it was on its way down the stairs when the reload came) and takes the 1000
off again once out, before the save.

**The controls workaround can go** once a run has made a new
`f3nvtest_cg04_exit_male` (FO3 opening passing from `cg00` through
`cg04_exit` with D80's script fix built). The `cqf F3NV_PlayerControls
"F3NV_PlayerControls.Enable" ...` lines in `zz_crime/*.f4test` and
`zz_mechanics/10_no_stagger.f4test` only undo the old save's locked layer
([D81](fo4_found_differences.md#d81)); they are harmless, and they hide a new
lock, so remove them and check that E and shots still land.

### <a id="evidence"></a>What a failure leaves (built 2026-11-30)

`fo4_evidence`: each run has a folder in `_profile/evidence` (the newest 8
are kept), each game in it a `game_N` with its Papyrus, F4SE, F3NV and
Cleanroom UI logs and the crash logs written while it ran, copied before a
relaunch rotates them away (FO4 keeps four Papyrus logs). A failure adds
`shot.png` (the window) and `failure.json` (why, the status, the open message
box's text and buttons). A `shot <name>` step adds `<name>.png`.
`results.json` lists every case. `fo4_laptop fetch` brings the newest run's
folder.

<a id="hang"></a>**A game that stops answering (not run in the game yet)**
also leaves `hang.txt`: every thread's CPU use over 2 seconds, its position
as module+RVA (12 readings for a busy one) and the return addresses on its
stack (`tools/live/thread_sample.py`, also usable by hand with a pid). It
suspends each thread only while reading it and needs no debugger. Beside it
`hang.dmp` is a small minidump: every stack and the memory it points at, not
the whole heap. A `shot` of a frozen window is given up after 30 s; before
that fix it waited in `PrintWindow` until the 25-minute limit, and the two
freezes on the Strip (#379) left no thread list. Three
freezes ([D65](fo4_found_differences.md#d65),
[D85](fo4_found_differences.md#d85), batch 15) left nothing but a log that
stops. If the buffer heap's loop caused them
([all-water tiles](fo4_pipeline.md#all-water-tiles)), a busy thread sits in
`Fallout4.exe+1853050` to `+1855200`. Any other picture is another fault.

### <a id="boxes"></a>Boxes nobody waits for (built 2026-11-30)

A message box pauses the game and every quest script, so one box the case
does not know ("Tribal Pack items added to inventory.") ran `menu 400
LooksMenu` to its end. While `menu`, `closed` or `until` wait, a box with
**one** button that has been up 10 s is named in the log (`unexpected box
accepted: <text>`) and accepted with Enter, then E, as `answer` does. `until`
does not count the time a box was up (at most 60 s more): MS03's radiation
step opened FO3's radiation tutorial, 15 s of a paused game against `until
10`, and stage 20 failed though the quest was right. A box
with a choice is left for the case: it fails with the box's text in its
[evidence](#evidence). `menu MessageBoxMenu` keeps its own boxes.
`settle <seconds>` waits that long taking such boxes after 1 s, then until
none is open; route cases settle 60 s after each load, before any talk
([world events](fo4_test_layers_plan.md#world-events)).

### <a id="queue"></a>Queues and the smoke run (built 2026-11-30)

`python -m tools.live.fo4_test_queue jobs.json [--check]` replaces the one-off
queue scripts. A job names an MO2 profile and either case paths or a `sweep`
(game, export, plugin):

```json
{"jobs": [
  {"name": "nv_opening", "profile": "New Vegas", "set": {"SEX": "male"},
   "cases": ["tests/story/fo4_creation.f4test", "tests/story/fnv_opening"], "args": ["--checkpoints"], "minutes": 40},
  {"name": "dead_money", "profile": "New Vegas", "after": "nv_opening", "save": "nv_opening",
   "sweep": {"game": "DeadMoney.esm", "export": "export", "plugin": "<built DeadMoney.esm>"}}
]}
```

- **Everything is checked before the laptop is touched:** unknown keys, names,
  case paths, export folders and plugins, the sex each case set needs. `--check`
  stops there.
- **A smoke run first, once per profile** (`fo4_laptop smoke`, about 2
  minutes): the game starts, reaches the main menu and a cell with no message
  box open, draws a picture, advances time and writes its Papyrus log. The
  profile's jobs are skipped when it fails.
- **`after`** skips a job whose job failed outright (no checkpoint), or failed
  without saving, this run, every save the job's cases `load`
  ([after needs its saves](#after-needs-its-saves)); **`save`** starts a sweep
  from the last checkpoint that job made.
- **Start a long queue detached from the session**, through WMI
  (`Invoke-CimMethod Win32_Process Create`), not `Start-Process`: on
  2026-12-10 and 2026-12-11 a queue started as a child of an agent session
  died mid-job with no `QUEUE EXIT` line, while the laptop finished the job
  alone. The WMI-started ones (batches 10b, 11b, 11c) ran to the end.
- **Give each job its whole run in `minutes`:** fo3_mechanics used all of its
  20 on 2026-12-11, and its last 3 cases never ran; it needs about 30.
- **A `record` job plays an original game** with [the recorder](#source-recorder)
  and needs no profile, so no smoke run:
  `{"name": "nv_doc", "record": {"game": "falloutnv", "menu": "coc GSDocMitchellHouse", "seconds": 150}}`.
  Its keys are `source_record`'s options (`menu`, `cell`, `seconds`, `until`,
  `repeat`), and for cases `case`, `sex`, `from`, `to` (converted here, as
  `source_case`'s) and `keep_going` (on past a failed case, as a long story
  recording needs).
  It passes when the recorder ran and `until`, if given, matched; the timeline
  lands in `<job>/logs/source_record/`.
- The checkout is sent before each job. A profile's mods are sent before its
  smoke run, and again before a job with `"push": true`. Before 2026-12-07 they
  went only with `"push": true`, which left the laptop's FNV mod a week stale
  (the 2026-11-29 Cleanroom DLL) while every FNV job ran without it.
- Each job's logs go to `temp/test_queue/<time>/<job>/`, and `summary.json`
  and the printed table list passed, failed and not run. Exit 1 unless every
  job passed.

**First full queue (2026-11-30, f3nv-0.23, profile `FNV`):** the male opening,
the female opening, then a sweep per add-on and of FalloutNV.esm, each from
the male run's last save, made after the
[opening hold](fo4_pipeline.md#opening-hold) ended. Done at 16:12:

| Job | Result |
|---|---|
| Male opening | 6 of 6 |
| Female opening | failed in character creation: `answer 30 OK` sent Enter and E to the "Confirm character" box and neither closed it (the mouse cursor was over OK). Not rerun, cause not known |
| Gun Runners' Arsenal | 2 of 2 |
| Dead Money | 194 of 195 checks: `NVDLC01MQ02` stage 50 makes the gala activator `Say` a None topic |
| Honest Hearts | 293 of 298 checks: below |
| Old World Blues | 259 of 264 checks |
| Lonesome Road | 106 of 111 checks |
| Classic, Caravan, Mercenary and Tribal Packs | 10 of 10 checks |
| FalloutNV.esm | 2,024 of 2,066 checks: 38 of the 42 in `VCG00` (36) and `CGTutorial`, the opening quests swept after the opening had ended; not looked into |

- Honest Hearts' `NVDLC02Enc`, `Eve` and `MQ03b` errors (90, 54 and 54 `Disable()` on None) are the
  source's own: the cleanup branch of `NVDLC02EncCodeHolderScript` (read in the export)
  disables nine references the script may never have filled, and FNV says
  nothing. Not a conversion bug; the sweep should not fail on it.
- Left to look at: `NVDLC02MQ00` stage 10 not set by its own timer in 30 s, and
  a None call in `ZionArrivalCodeH…`'s timer at stage 100.

### <a id="alone"></a>A queue the test machine runs by itself (built 2026-12-30)

`fo4_test_queue` runs on this PC and drives the test machine over ssh, so this
PC has to stay on. `tools/live/fo4_alone.py` moves that part over too:

```
python -m tools.live.fo4_alone start temp/queue_old_nv.json
python -m tools.live.fo4_alone status
python -m tools.live.fo4_alone collect queue_old_nv
python -m tools.live.fo4_alone end
```

- `start` checks the jobs, sends the checkout and every profile's mods once,
  then the jobs, and starts `fo4_test_queue` there in a scheduled task of its
  own (`F3NVQueue`, log in `temp/queue_alone/run.log`). That task has full
  rights, as an ssh session has: with ordinary ones, remaking the game's task
  is "Access is denied". The game itself runs as before. The machine's own
  settings file then has the host `.` (`fo4_laptop.HERE`): each command runs
  there without ssh, and nothing is sent between jobs.
- Only jobs of cases can run so. A sweep reads the export and a recording's
  cases are converted here.
- Results stay there, one folder per job in `temp/test_queue/<name>`, until
  `collect` brings them to the same folder here. It can be run while the queue
  goes on, and given job names it brings only those.
- A push, `stop` or another queue from this PC would end its game, so they are
  refused until the queue ends or `end` stops it. After the test machine itself
  restarts mid-queue, `end` is needed too.
- A scheduled task ends after 72 hours.

## <a id="cases"></a>2. Story cases

The same grammar as upstream's `.tes4test`, so cases and the runner core
stay shared with the Skyrim side. The FO4 backend is simpler than
upstream's TES4 one, because the parts it reverse-engineered are ours here:

<a id="menu-names"></a>**Menu names ignore case.** The engine's strings
ignore case and keep the first spelling the game saw, so a menu can be
listed as `cRUI_LevelUp` while a case names `CRUI_LevelUp` (2026-11-18: the
tags case timed out on that with the menu open). The bridge's `status`
returns `menus` as `MenuNames`, whose `in` ignores case, so every check
(`menu`, `closed`, `talk`, `bye`, loading) matches either spelling.

| Step | FO4 backend |
|---|---|
| `{Plugin.esm:id}` | in any step: that source record's FormID in the running game. The test DLL's `form` looks it up wherever the plugin loads (a light plugin's id through its ledger), once a run (`fo4_story_moves.Refs`). `{Plugin.esm:GUN/0}` (0 to 2) is the object mod made of that gun's mod slot, the id of a placed static collection finds its first part, and in a `<plugin> - Fixture Lights.esl` a lamp's id finds the light added to it: each has a FormID only the build's ledger knows |
| `activate <ref> [name]` | the player looks at the ref and presses E (only on a prompt holding the name, when given: [named prompt](#named-prompt)), so it needs what a player needs: the activate prompt and reach (about 150 units; walk up first). The console's `<ref>.activate player` reached any distance and needed no prompt, which hid an unusable terminal and a talk started from 630 units away; it stays available as `run <ref>.activate player` ([why](fo4_test_layers_plan.md#tutorial-harness)). It first takes up any one-button box (a `settle 0`): with a level-cap or tutorial box up, the E answered the box and the crosshair read `None` (D91, first spots run) |
| <a id="detection"></a>`detection off\|on` | sends the console's `tdetect` until its reply names the wanted state, so no actor notices the player. `tdetect` only toggles, and the state outlives a load, so the runner turns detection back on after every case that used the step, failed ones included. Before (to 2026-12-12) `05_water_rads` left it off for every case up to `11_skill_book`: in the three fo3_mechanics runs from 2026-12-09 20:01 on, all the D31, D53 and D86 failures fell in that span. Never write `run tdetect` in a case (tested). God mode is turned off the same way after a case with a `run tgm`: on 2026-12-28 `melee_first_person` left it on, and the carry weight checks of `perk_specials` failed, as nothing over-encumbers a player in god mode. The original games' driver gets the same toggles |
| `unless <query> <op> <value> \| <step>` | runs the step (`run <console line>`, `check talk …`) only when the condition doesn't hold now: the route sweep skips a route's steps once its stage is done, and its fallback `run setstage` must not restart a quest its route already finished ([layer 2](fo4_test_layers_plan.md#l2-built)) |
| `bye [seconds]` | the player leaves the talk: Tab, again every 3 s while the menu lists something (Tab into a talk listing nothing opens the Pip-Boy: [tab-pipboy](#tab-pipboy)), until `DialogueMenu` closes ([layer 2](fo4_test_layers_plan.md#l2-built)). The seconds (default 6) count from when the menu lists something, at most 240 s more (the Think Tank's doctors talk 90 and 150 s before Klein's first choices), so an NPC's answer still playing or a short talk opened right after does not use them up ([bye waits](#bye-waits)) |
| `look <ref>` | turns the player's eye to the middle of the ref's bounds (`setangle` z, then x, as `shoot` aims): FO4 lists a talk's choices only while the player faces the speaker, so a seated player beside the speaker looks first ([psych test](fo4_pipeline.md#psych-test-no-choices)) |
| <a id="turn"></a>`turn <ref> <ref\|player>` | turns the first actor toward the second (`setangle z`), so `GetDetected` asks about sight: an actor sees only inside a 190° cone. Hold the watcher first (`cf "Actor.SetRestrained" true`), or its package turns it back or walks it away, then `moveto` it to the player: in two runs (2026-12-13) Trudy had left the saloon and the sneaking checks proved nothing. The original game skips it |
| `talk [seconds] <ref> [name]` | `activate` on the NPC, again every 6 s until `DialogueMenu` opens: an NPC finishing a bark ignores the first (Mrs. Palmer, 2026-11-18), and a player presses E again |
| `shoot [hits\|dead] <ref> [weapon]` | walks within 300 units of the ref, draws the player's weapon (`Actor.DrawWeapon`), then per shot turns the player toward the ref (`setangle z`), pitches from its eye (90% of its bounds' height) to the ref's bounds (`setangle x`, down positive) and, holding the right mouse button for the sights, clicks the left one, 3 s apart, until the trace's `Hit` lines on the ref grow by `hits` (default 1), or for `dead` until the ref dies. After a miss it walks a third closer and aims at the next share of the ref's height (0.5, 0.7, 0.3, 0.85, 0.15, in turn: the old rise grew without bound, to pitches past 80° by the 13th swing on 2026-12-08); it fails after six shots per hit ([Goodsprings](#goodsprings)). A trailing `from <units>` shoots from that range instead and never walks closer after a miss, so a case can measure damage at a distance it set up (the damage cases, [below](#damage-cases)). A trailing `at <x>,<y>,<z>` aims every shot at that share of the ref's bounds on each axis, for a ref that takes hits on one part only ([CG02's targets](fo4_pipeline.md#cg02-targets-unhit)). Before every shot it waits up to 15 s for a message box to go (a one-button one is taken up, as `walk` does: on 2026-12-08 an FO3 DLC start box was on screen when the crime case's shots missed) and draws the weapon again (the engine's path can holster it); each `attack n (IsWeaponOut >> 1.00)` line in the log says whether it was out |
| `swing [hits] <ref> [weapon]` | `shoot` with the drawn melee weapon: from within 48 units of the ref's bounds, a plain left click, no sights (right mouse blocks, and attacking while blocking bashes). It counts the same traced `Hit` lines, so the ref needs a converted script with `OnHit` (D53's case swings at Lucas Simms) |
| `staggers <ref\|player> [<op> <n>]` | the test DLL's `staggers`: how many times the actor staggered since the last ask, counted afresh each ask (the first ask starts at 0). The DLL takes slot 1 of the actor's class's `BSTEventSink<BSAnimationGraphEvent>` vtable (TESObjectREFR +0x38; Actor's ProcessEvent, Fallout4.exe 1.11.240 0x140cab9a0, which every event the actor's graph raises passes, before its anim-event handlers) and counts each rise of `ActorState::staggered` (actor +0x134 bit 9, what the `IsStaggered` condition reads at 0x1405aad30) seen at one of them; the flag holds until the graph's `staggerStop`. Polling `IsStaggered` from the console would miss a stagger shorter than its poll. With a compare it fails when it does not hold, or when the actor raised no graph event since the last ask (nothing was watched). The original game skips it |
| <a id="replies"></a>`replies <seconds> <pattern> <console line>` | sends the console line each second until its reply holds the pattern, a regular expression without spaces, in any case; fails with the last reply. For replies with no `>>` number, such as a script variable in `{ref}.sv` (ShowVars) |
| <a id="logged"></a>`logged [seconds] <text>` | waits (5 s unless given) for a line of this game's Papyrus log that holds the text, whatever its case (Papyrus keeps one spelling of a text for all its uses, so a script's `two` can print as `Two`): what a script prints, as the [probe mod](#probe-mod) does |
| <a id="trespass"></a>`trespass [label]` | the test DLL's `trespass`: prints one line (also to the game console and the DLL's log) on why the player does or does not trespass in its cell, as Fallout 4's own rule decides it. `cached` is the bit `IsTrespassing` reads (Actor +0x43C bit 12, 0x1405a0180); `rule` calls the rule the player's tracker runs (0x1404c52e0 on Fallout4.exe 1.11.240, from 0x140c82460) with the same arguments; `mine` and `fired` re-read its branches in its own order and name the step that decided. The inputs: `cell`, `cell_flags` (+0x40: Public 0x20, Hand Changed 0x40), `owner` (TESObjectCELL::GetOwner) and `owner_from` (`cell`: its ExtraOwnership; `zone`: its encounter zone's owner), `need_rank` (ExtraRank, -1 none, read as 0), `subject` and `swapped` (the tracker passes the global at 0x1432DD370 when niFlags +0x2D0 bit 26 is set), `rule_player_is_player` (that global against the player singleton), `crime_reporting` (+0xDFF bit 5, read through that global), `ref_owner` (the subject's own ExtraOwnership), `ranked` (whose factions the rank comes from: `ref_owner` when an NPC_, else the base), `rank` (from the base NPC_'s faction list, -2 not a member), `faction_flags` (FACT DATA; the friend check runs only on Can Be Owner 0x8000), `friend_entry` (the player's `factionOwnerFriendsMap` counts for the owner, +0x6C8, or `-`) and `friend_map` (its size), `friend_rank`, `relationship` (an NPC_ owner's rank to the player). Every helper is called by Address Library ID. Checks nothing; fails only when the DLL cannot answer (no parent cell, or a DLL without the command). The original game skips it |
| `gunfire <seconds> <shooter> <target\|player>` | waits that long, then prints the shooter's traced shots (its `anim` lines with `weaponFire`) and its traced hits on the target (`Hit` lines naming it as attacker), per second and per shot; fails only when it fired none. Both need trace lines: the shooter's graph events are traced once its script's OnLoad or OnHit ran, and the target needs a traced OnHit (the player has one). Trace kinds are read in any case: Papyrus keeps a string's first spelling, so `anim` logs as `Anim`. The original game's driver waits the same seconds ([measured](../reference/fallout_ranged_combat.md#measured)) |
| <a id="talking"></a>`talking <seconds> <ref>... [<op> <lines a minute>]` | asks each actor's `IsTalking` every 0.25 s for that long and counts each rise as a line begun (barks, hellos, chats and scene lines alike; no trace needed); prints each actor's count and the lines a minute of them all, which the comparison checks. Fails when no actor answered. A line with a converted script also writes a traced `line\|…\|Begin`, and those last about 17 ms in the game, shorter than a poll: per actor the step counts the larger of its rises and its traced Begins (first society run: Gob, Moriarty and Nova read 0 rises). Untraced lines shorter than a poll, and two lines with no gap between two asks, still count once or not at all, so it can only undercount. D71's measurement (`zz_fo3_society/04_chatter`, `zz_nv_society/04_chatter`). The original game's driver waits the same seconds, and its recorder's `talk` lines give the source's count |
| `box [seconds] <words>` | waits for a message box whose text holds the words (compared plain, as `choose`), and leaves it open for an `answer`: a message's numbers (D38's workbench) |
| `choose [seconds] <words>` | reads the rows our dialogue menu movie (Cleanroom UI) draws (`FadeHolder_mc.Question.0.0`: `count`, `top`, fields `0`..`4`) through `invoke`, then picks the first shown row holding the words (compared plain: case, entities and a `[skill]` tag ignored) through the list's own `pick` ([checked steps](#checked-steps)); `#N` is row N. It waits while the list is not built yet (`E_NOPATH`). `choose A \|\| B` picks the first listed row holding any alternative, so one talk can serve several ways to a line ([layer 2](fo4_test_layers_plan.md#l2-built)) |
| `closed [seconds] <menu>` | waits for that menu to be closed |
| `hear [seconds] <speaker> <INFO>` | the speaker's display name may have several words (`hear Doc Mitchell 1074A2`). Reads the trace's `line\|...\|Begin` lines, which already carry the speaker and the **source INFO FormID**. Stronger than subtitle text: the male and female intercom replies differ by one word, but not by FormID. Several INFOs, comma-separated (`hear Sunny Smiles 15D97E,15F8B6`), match any of them |
| `heard [seconds] <speaker> <INFO>` | as `hear`, but waits for the line's end (`End`, or FNV's `end goodbye`), after its result script ran. Use it before acting on what the line sets: Doc Mitchell's 001074A2 shows objective 30 only as it ends, and the Vit-o-matic does nothing before that, as in FNV. A line converted without a fragment script writes no trace, so neither step ever sees it (Jericho's 0001E085 and 0001E089): check the menu it leads to |
| `until`, `expect` | Papyrus conditions through the test DLL's console, or the trace's `stage` lines. A function the console prints nothing for is asked again through the test DLL's `condition`, which calls its condition function directly: Fallout 4's `IsPlayerRadioOn`, `GetPlayerRadioFrequency` and `IsPlayerListening` have no console handler (their SCRIPT_FUNCTION's execute is null in 1.11.240), and `cgf` never prints a return (D24, D42). A value printed as `<words> Value 1.00` (`IsTrespassing`) is read by its number |
| `walk [seconds] <ref> [radius]` | first the engine's own path: `cgf "Game.SetPlayerAIDriven" 1` and `player.cf "Actor.PathToReference" <ref> 1.0`, polled through the test DLL's `where` until no nearer for 4 s. Then the player faces the ref and holds W, stride by stride. It arrives within radius of the ref's bounds (`where`'s `min`/`max`: a trigger's primitive radii, else the object's own bounds). By default it arrives inside a trigger's primitive, or pressed at its edge by whoever stands in it (Dad stands in his own trigger). A player already standing in the trigger backs out first, so `OnTriggerEnter` fires as it does for a player coming in |
| `run` | any console line (`coc`, `setstage`, `startquest`...). A story case uses it only for what the player cannot do; the sweep cases set stages with it. A temporary reference (`moveto` a trigger) resolves only while its cell is loaded, so `cow` to its cell first (D67). An item an NPC gets from a leveled list in his base's inventory is back on him at his Load, so `removeitem` sent while he is unloaded does not hold: `moveto` him first, then set his inventory (Lucas's rifle came back in 4 D32 and 6 D7 failed checks). Fallout 4 waits only while the player sits (`SleepWaitMenu` opens from a chair; standing, T does nothing), so a wait case sits first (D50) |
| `answer [seconds] <label>` | the test DLL's `button`: waits for a message box, selects the button with that label in its list (`List_mc.selectedIndex`), then brings the game to the front and presses a real Enter, then E (Fallout 4's other Accept key) if the box is still up. LooksMenu's "Confirm character" box takes only E (2026-11-17) |
| `close [seconds] <menu>` | the menu's own Done, the code function its Done button calls: LooksMenu's `ConfirmAndCloseMenu` (puts up "Confirm character"), SPECIALMenu's `tryCloseMenu`; else a hide message. As the greyed-out button, it refuses (`E_DISABLED`) while the card has points left (`pointsRemaining`) or no name. ConfirmAndCloseMenu answers false while the edited actor's face object is busy (byte +0x59B, read at 0xD0C290; just after ChangeSex, while Nora's face loads): the DLL answers `E_BUSY` and the step retries |
| `call [seconds] <menu> <function>` | the menu's code function by name (`BGSCodeObj.<function>()`, as its Flash calls it): `call LooksMenu ChangeSex` (Nate to Nora at the mirror). The names are in the menu's movie (`Fallout4 - Interface.ba2`, decompiled with JPEXS FFDec), so no disassembly |
| `invoke [seconds] <menu> <path> [args]` | a public method of the menu's movie object, by dotted path, with int or string args, as its own buttons call it; `<path>=<value>` sets a member instead. The SPECIAL card: `invoke SPECIALMenu List_mc.selectedIndex=1`, then `invoke SPECIALMenu IncrementPoints` (its right arrow); the name through `invoke SPECIALMenu onVirtualKeyboardResult Tester 1`, the call the gamepad's on-screen keyboard makes. Typing it (Enter, keys, Enter) passed 2 of 5 runs: one Enter both started the edit (key down) and ended it (key up, once focus had moved) |
| `price [seconds] <menu> <list> <item words> <op> <value>` | the price a barter or container menu shows: through `invoke`, reads the list's `entryList` names, selects the first row holding the words (`<list>.selectedIndex=N`, as the cursor does), and compares the `$val` line of that row's item card (`selectedEntry.ItemCardInfoList`). Lists: `ContainerList_mc` (the vendor's) and `PlayerInventory_mc.PlayerList_mc` (vanilla `BarterMenu.swf`, decompiled with FFDec). Fallout4.exe rounds a price to the nearest cap (0x34c790). Waits while the menu or row is not there yet; the original game skips it (`tools/live/fo4_story_lists.py`; D20's case `zz_mechanics/09_barter_prices`) |
| <a id="offer"></a>`offer [seconds] <menu> <item words>` | the player gives one of an item away from an open menu, by the call the menu's own button makes on the item's row: `PipboyMenu` drops it (turned to the tab that shows the item, as the list keeps no selection its filter hides; the row selected, then the page's `ProcessUserEvent XButton`; turn to the inventory page first. `BGSCodeObj.ItemDrop` itself takes only an unsigned count, `0xAE4BD0`, and ignores the signed one `invoke` sends), `ContainerMenu` stores it and `BarterMenu` puts it in the trade (`BGSCodeObj.transferItem`; `call BarterMenu sendXButton` accepts the trade). Read from the vanilla menus, decompiled with FFDec. The game may refuse, and an item it does not list is only said, so check the counts after it. The original game skips it (#314) |
| `errors`, `check`, `load`, `report` | the stage sweep's ([layer 1](fo4_test_layers_plan.md#l1-built)): new Papyrus errors from converted scripts; a step whose failure is kept and the case goes on; a save loaded mid-run; fail listing every kept failure |
| `menu [seconds] <menu>` | waits for that menu to be open (status only, no console line). A greeter's Dialogue package greets only a player inside its radius, so a case waiting on a greet walks up to the greeter first ([greet radius](fo4_source_recording_plan.md#greet-radius)) |
| <a id="fps"></a>`fps <label> <seconds> [pan]` | times every frame for that long (`pan`: a quarter each looking north, east, south, west) and prints the average, the 1% low, the slow frames, `work` (a frame's mean time outside Present), `card` (the graphics card's own mean time per frame, from D3D11 timestamps), and the game's video memory (of the budget Windows gives it) and RAM. Run with `--uncap`: the setting alone is not enough, the game still passes Present a sync of 1 and every time is a whole multiple of the screen's (8.33 ms at 120 Hz), so the test DLL passes 0 then |
| `press [seconds] <key>` | holds a key in the game window: `press T` twice skips the intro movie, `press 1 W` leaves the mirror's sink. `press wheel_up` and `press wheel_down` turn the mouse wheel a notch |
| `down <key>`, `up <key>` | presses a key, `mouse_left` or `mouse_right` and keeps it down, then lets it go, so a picture can be taken meanwhile (a block, a held power attack). What a case leaves down is let go at its end |
| `shot <name> [loading]` | saves the game window as `<name>.png` in the game's [evidence](#evidence) folder, for what only an eye can judge (D62's night sky, `zz_fo3_world`, `zz_nv_world`); with `loading`, once the loading screen the step before started is up (30 s at most). It checks nothing; the original game skips it |
| `${NAME=a:x,b:y}` | x or y by `--set NAME=` (`SEX=male` / `female`), filled before the line is read |

<a id="menu-verbs"></a>**One case file for both games (2026-12-02).** A
case is written once, in this grammar, and drives Fallout 4 and the
original game. `source_case` converts it for the original game's driver
([source recording](fo4_source_recording_plan.md#driving)). The game's own
menus differ, so a case names them by what the player does, and each game
turns that into its own steps (`tools/live/case_menus.py`):

| Step | Fallout 4 | New Vegas |
|---|---|---|
| `newgame` | nothing: `fo4_creation.f4test` ran first | the main menu's New, Yes |
| `movie` | `PlayBinkMenu`, T twice | nothing: it plays out |
| `name <Name>` | nothing: the SPECIAL card names | the name box (1051) takes its own name |
| `appearance` | nothing: the creation case's mirror | the race menu (1036): NEXT three times, DONE, Yes to its confirm box (`sRSMConfirmDone`) |
| `special <Stat> <N> <Name>` | the SPECIAL card: the stat's row, its arrow N times, the name, Done | the Vit-o-matic (1074): raise N times, Done; only its first stat, Strength |
| `tags` | our level-up menu, X: keeps the suggested skills | the tag menu (1048), DONE: keeps the suggested skills |
| `traits` | our level-up menu, X: none | the trait menu (1084), DONE: none |
| `terminal <row> <text>` | `TerminalMenu`, its header's 5 s, S `row` times, E | the terminal (ComputersMenu, 1057), its header's 5 s, a click on the entry `> <text>` ([terminal](fo4_source_recording_plan.md#terminal)) |
| `logoff` | `close TerminalMenu`, until closed | the terminal's own close (`logoff` step) |

A menu step followed by `only <game>` (`ttw`, `falloutnv`, `fallout3`,
`fallout4`) runs in that game alone and is nothing elsewhere. Tale of Two
Wastelands adds New Vegas's trait menu to Fallout 3's birth (CG00 stage
70), so `fo3_opening` says `traits only ttw`, and Fallout 4 and Fallout 3
skip it. TTW keeps Fallout 3's "You're SPECIAL" book (SPECIALBookMenu,
1060) for `special`; its buttons are the Vit-o-matic's (2 raises, 4 exits).

First runs of `tests/story/fnv_opening` from this one file (2026-12-02, on
the test laptop): New Vegas recorded all 4 cases passed (run 31, each
psych-test answer chosen once, the tag and trait menus one DONE each);
Fallout 4 passed all 5 (with its creation case), its 14 `choose` steps each
taken by the first `pick`.

Fallout 3's menus are not driven yet; there each is a `skip`. Before
this, the original game ran a hand-written step file that drifted from
the Fallout 4 case (it picked Guns, Medicine and Speech where Fallout 4 kept
the suggested tags).

<a id="checked-steps"></a>**Steps that act through the game and wait for
proof (2026-12-02).** A step that presses a key and presses again when
nothing seems to change can act twice. The original-game driver's `choose`
did: it clicked a topic list still in memory and ran an answer twice
([psych test](fo4_source_recording_plan.md#diff)). So a step calls the
menu's own function, then reads the menu's own answer:
- **Fallout 4 `choose`** calls the list's `pick(item)` (`ScrollList.pick`,
  what a click calls) for the shown row's item (`top` plus the row), with no
  key press. The menu hides the list only when it takes the pick. A list
  still shown means it refused and nothing happened, so picking again is
  safe. Before, it pressed the row's number key and pressed again if the list
  still showed 3 s later.
- **New Vegas `choose`** calls the menu's own selection
  (`DialogMenu::HandleSelection`) and checks that the game's last INFO is
  the one picked. It acts only while the topics are shown (`eDialogState`
  2).

<a id="failed-check-rows"></a>**Rows whose skill check fails are in another layer (2026-12-31).**
The menu draws a row whose check fails in the Negative holder
(`FadeHolder_mc.Negative.0`, under the row's same name), so the game tints it
apart. Read from the list alone, such a row is a missing object (`E_NOPATH`),
which the steps take as "no list yet": a list with one failed check read as
empty, `choose` and `steer` found nothing, and `bye` never pressed Tab. Cass's
"Are you sure?" list did this in all four talks that reached it. A row missing
from the list is now read from that layer.

The bridge answers a row name the list lacks with the field at that index, if
there is one. Mr. House's list with a failed Barter check in the middle read as
"1000 caps?", "I'll hang on to the Chip for now." twice. So a row counts as the
list's only when its field carries the row's own name.

<a id="goodsprings"></a>**Goodsprings, VCG02 (2026-12-02).**
`tests/story/fnv_goodsprings` follows the opening in one file for both games:
Doc Mitchell's farewell, Sunny's bottles and the first well's geckos, then
Trudy. Fallout 4 ran it whole from the psych test (run 18, 7 of 7); the
diff against the original is in
[the recording plan](fo4_source_recording_plan.md#goodsprings-diff). The
original game showed what the route has to do:
- **Doc's door talk waits for the door.** His conversation package
  (`VCG01DocMitchellFarewellDialogueStart`) runs at VCG01 stage 115, which
  his exit trigger sets. So the player walks into the trigger first. His last
  line (1057E7) shows the Hardcore box and gives back every control but
  fighting (`EnablePlayerControls 1 1 0 1 1 1 0`). Fighting comes back from
  the trigger outside his house (11E660,
  `VCG01RemoveDocCarebearModeTriggerSCRIPT`). A route that jumps straight to
  Sunny never draws a weapon.
- **Sunny's first meeting needs that trigger too.** Doc's goodbye starts
  VCG02 at stage 5 (VGenericTimer event 3, a 0.1 s timer). The trigger
  outside his house runs `StopQuest VCG02`, so Sunny opens with her
  first-meeting greeting 104E7E, whose "Doc Mitchell said you could teach
  me…" (10A1E4) restarts VCG02 at 10. While VCG02 still runs, her VCG02
  greeting 10B755 "Everything all right?" wins instead. Its conditions are
  GetQuestRunning VCG02, objective 70 not shown, and quest 15D912's objective
  40 not shown. It offers only a goodbye topic and GOODBYE. Recordings 10–12
  skipped the trigger and met 10B755. Recording 14, out the front door,
  met 104E7E.
- **`shoot <hits> <ref> <weapon>`.** Fallout 4 walks within 300 units,
  draws, then aims and clicks until the trace's `Hit` lines on the ref
  (a converted OnHit, as `VCG02TargetSCRIPT`'s) grow by `<hits>`, failing
  after six shots per hit. One click per bottle hit one of three (FO4 run
  12). After each miss Fallout 4 walks a third closer (down to 96 units) and
  aims half the target's height higher, then lower, by turns. From where the
  first bottle's walk ended, the second bottle sat behind the fence (FO4
  run 14, 0 of 6). The third was hit at under 96 units only once the aim
  tilted: the eye height (90% of the player's bounds) is an estimate, the
  bridge reads no camera, and a bottle is about 25 units tall (runs 15–16).
  New Vegas shoots until the ref's
  `onhit` events reach `<hits>`, failing after six shots per hit. It checks
  the weapon is equipped and readies it (holds R, the Ready Item key, half
  a second, as a press is). It sets the player 300 units from the target
  if farther. For each shot it turns the crosshair onto the target from the
  camera point, waits half a second, then holds the left mouse button (NVSE
  key 256) for half a second. The camera point is player+0xDD4, plus +0xD58
  in third person (byte +0x64B), the ray JIP's `GetCrosshairRef` casts.
  - `player.FireWeapon` missed every bottle in recording 13. Its shots
    passed them and hit the saloon beyond (1055E0). The first, fired in the
    same frame as the turn, hit a fence behind the player (17B669).
  - Clicks from where Sunny leaves the player, about 900 units out, hit no
    bottle in recording 15. A bottle is about a degree wide there, inside a
    new character's Guns spread. From 300 units, 2 of 5 clicks hit their
    bottle (recording 16).
  - A bottle counts a hit only with the weapon out (`VCG02TargetSCRIPT`).
- **The player follows Sunny to the well.** Her travel package
  (VCG02SunnyTravelToWell1, ending at VCG02SunnyWellMarker1 10A200) sets
  stage 30 when it ends. Left at the bottles, the player let her walk out of
  the loaded area. She was not sampled for 140 s, came back north of where
  she had been, and never arrived (recording 18). The case moves the player
  300 units north of her (behind her) every 15 s, and she arrives in about 65 s.
- **The geckos are killed, not shot.** The case runs `<gecko>.kill player`
  on both: VCG02 counts their deaths, which is what the route compares.
  In New Vegas, `0010A1FE.kill player` as console text did nothing
  (recording 20), as `<id>.activate` never did. So the driver runs
  `run {ref}.<line>` on the ref as its calling reference, or on the
  console's `prid` selection when the recorder can't look the ref up. In
  recording 19 the shots killed the first gecko in two hits. The second
  gecko charged and dodged four shots. A stray spawn
  (VSpawnTier1GeckoSmall50) joined, and one of its hits made the player drop
  the rifle.
- **The preorder boxes come at Sunny in Fallout 4.** New Vegas shows the
  four packs' "items added" boxes in Doc's house (recording 22, 69–80 s).
  Fallout 4 holds them until the opening ends
  ([opening hold](fo4_pipeline.md#opening-hold)), so they open 12–16 s apart
  as the player meets Sunny (FO4 run 6). The add-on intros (Honest Hearts,
  Lonesome Road, Old World Blues, Dead Money), held the same way, follow:
  seven boxes in all (run 11). A box hides the choice list and holds the
  player still. So `choose` and `walk` take up a one-button box after 1 s
  (`menu` and `until` wait 10 s, as a box may be the next step's own), and a
  `walk` held by a box waits instead of counting itself stuck.
- **Doc's psych test sometimes offered no choices** (FO4 runs 5 and 10 of
  four from the same checkpoint): `FNV_Shared_Scene3753` reached its
  player-dialogue phase, but the game never asked the menu to show the six
  choices (no `ShowButtonHelp`, no "making list"). The choice INFOs have no
  conditions, and no DLC overrides them, the scene or Doc. It is the
  [facing rule](fo4_pipeline.md#psych-test-no-choices): the case's `look` runs
  as the menu opens, while Doc still walks to his chair, about 7 s before the
  choices phase. So `choose` turns back to the ref the last `look` named every
  3 s until a `closed` step.
- **A choice named by its tag alone** (`choose [END TUTORIAL]`) matches the
  row that tag leads. Matching drops a leading `[tag]` before words, so the
  bare tag first missed "[END TUTORIAL] I'VE HAD ENOUGH OF GECKOS FOR ONE
  DAY." (FO4 run 16). `hear`/`heard` take up boxes the same way as `choose`
  (run 13: Sunny's line waited under an add-on intro box).
- **The automatic answer holds off** while the current *or next* step
  answers a box. The Hardcore box opens as Doc's line ends, before the
  `answer` step starts. The automatic answer's Down plus the step's own Down
  chose "Yes".
- **An exterior's non-persistent refs can't be looked up.** The recorder's
  `LookupForm` finds nothing for the trigger outside Doc's house, the
  tumbleweed it enables, or the bottles. `player.moveto` to the trigger did
  nothing either: no error, the player stayed in Doc's house (recording 12).
  So the case leaves by his front door (103E61), as a player does. In
  Fallout 4 a `wait 3` follows the `activate`, as on FO3's load doors: the
  door's fade (FaderMenu) comes before the loading menu, so a `ready` right
  away passes inside Doc's house (FO4 run 3).
  <a id="source-walk"></a>`source_case` writes each `walk`, `look` and `shoot` target's authored
  PosX/PosY/PosZ (REFR/ACHR/ACRE exports) into the step. The driver uses the
  live ref when it can, else that position. A `walk` sets the player 256
  units south of it, faces north, holds W for 2.5 s, then sets the player
  onto it. A jump straight into the trigger entered nothing, and the player's
  own position lags a jump, so no distance is measured.

<a id="fnv-story"></a>**Past Goodsprings: `tests/story/zz_fnv_story` (2026-12-05).** The
main quest's next three quests, VMQ01, VMQ02 and VMQTops, as generated
route cases ([how they are made](fo4_source_recording_plan.md#later)), then
`zz_report`. They load no save of their own: they follow
`fnv_goodsprings/02_vcg04.f4test` in the same game. `temp/queue_fnv_story.json`
runs them in both games, as `queue_fo3_story.json` does FO3's main quest:
`nv_story` (ours) and `fnv_story` (the original, recorded), each from a new
character. The wide queue runs `nv_story` after `nv_goodsprings`, with
`--from vcg04_leave_goodsprings`: that loads the `vcg02_trudy` checkpoint
`nv_goodsprings` just made. An older checkpoint fails as soon as the profile's
plugins change (the runner names the plugins that differ).

<a id="fnv-rest"></a>**The rest of New Vegas (generated 2026-12-30 from that day's
build).** Made as Fallout 3's are, [below](#fo3-rest), one folder per span,
all in the FNV profile:

| Folder | Plan | Quests | Stages | Start |
|---|---|---|---|---|
| `zz_fnv_story` | FalloutNV.esm | VMQ01, VMQTops, chained; then `s_after_the_tops` saves `f3nvtest_tops_male` and `t_invited` `f3nvtest_invited_male` | 14 | after `fnv_goodsprings/02_vcg04`, in the same game |
| `zz_fnv_house` | FalloutNV.esm | VMQHouse1–8, VHDHouseBattle, chained | 18 | `f3nvtest_invited_male` |
| `zz_fnv_ncr` | FalloutNV.esm | VMS23, VMS29, VMQ05, VMQ03a, vHDBattleController, chained | 28 | `f3nvtest_invited_male` |
| `zz_fnv_legion` | FalloutNV.esm | VMQ02, VMS35, VMQ03b, VHDLegionBattle, chained | 22 | `f3nvtest_tops_male` |
| `zz_fnv_yesman` | FalloutNV.esm | VMQYesMan01, 01a, 02, 03, Failsafe, VHDIndependentBattle, chained | 18 | `f3nvtest_invited_male` |
| `zz_fnv_side` | FalloutNV.esm | 69 side quests, each on its own | 413 | each loads `f3nvtest_vcg02_trudy_male` |
| `zz_fnv_deadmoney` | DeadMoney.esm | NVDLC01MQ00–MQ03c, chained | 55 | `f3nvtest_vcg02_trudy_male` |
| `zz_fnv_honesthearts` | HonestHearts.esm | NVDLC02MQ00–MQ03c, MS01–MS04, MQ03d, MQ04, MQ07, chained | 51 | `f3nvtest_vcg02_trudy_male` |
| `zz_fnv_hh_flight` | HonestHearts.esm | the other ending: NVDLC02MQ05, MQ05a, MQ05b, chained | 12 | `f3nvtest_vcg02_trudy_male` |
| `zz_fnv_oldworldblues` | OldWorldBlues.esm | NVDLC03MQ00–MQ05 and the Think Tank's, chained | 61 | `f3nvtest_vcg02_trudy_male` |
| `zz_fnv_lonesomeroad` | LonesomeRoad.esm | NVDLC04MQ00–MQ04, chained | 38 | `f3nvtest_vcg02_trudy_male` |

- The endings run only after `zz_fnv_story` left its saves. `f3nvtest_tops_male` is
  made while Vulpes talks to the player in Benny's suite, and a load brings that talk
  back with its options. The Legion's run goes on from it; in the others' first run
  (2026-12-30) it held every talk after it, so they load the save made once he is
  answered. That run's House, NCR and Yes Man results are void.
- <a id="fnv-openings"></a>**Lines after every load** (`fo4_stage_sweep --opening`, 2026-12-31). The first
  run lost checks to two things its cases never set up:
  - `run stopquest FNV_VCG04`, in every run from `f3nvtest_vcg02_trudy_male`: past
    Goodsprings' border `VCG04` offers to revise the character, Enter picks "Edit
    Name" and the box comes back. 323 of the side quests' 749 failed checks followed it.
  - `run set FNV_NVDLC01Collars to 0`, Dead Money: the bomb collars' authored off
    switch. A collar killed the player twice at a radio during a talk.
- Honest Hearts plays MS01–MS04 before MQ03d: MQ03d's last stage starts the escape,
  which switches off Daniel, Waking Cloud, White Bird and Follows-Chalk.
- Left out: side quests whose only routed stages fail them (VMS08, VMS18, VMS39, VMS49,
  VMS53, VCG03); Vault 74 (`VT74`), which our build does not have; Honest Hearts' third
  ending (`NVDLC02MQ06`, begun when its leaders are dead); and the background quests
  (`VDoctors`, the `VEFR` rewards, the encounters).

<a id="fo3-rest"></a>**The rest of Fallout 3: side quests and the five DLC
(2026-12-11).** Past the opening, FO3 runs as generated route
cases ([how they are made](fo4_test_layers_plan.md#l2-built)), one folder
per span, queued by `temp/queue_fo3_rest.json` in the FO3 profile:

| Folder | Plan | Quests | Start |
|---|---|---|---|
| `zz_fo3_story` | Fallout3.esm | MQ01–MQ09, MQ11, chained | `f3nvtest_cg04_exit_male` |
| `zz_fo3_side` | Fallout3.esm | 26 side quests, each on its own (MS01–MS18 but MS07, the Freeform quests, Doctors, the followers, WaterBeggars) | each loads `f3nvtest_cg04_exit_male` |
| `zz_fo3_anchorage` | Anchorage.esm | DLC02OA1–OA4, chained | `f3nvtest_cg04_exit_male` |
| `zz_fo3_pitt` | ThePitt.esm | DLC01Quest01–03, then FFLD and FFCollection | `f3nvtest_cg04_exit_male` |
| `zz_fo3_pointlookout` | PointLookout.esm | DLC04MQ01–MQ04, MQ05a, then FF01–FF06 | `f3nvtest_cg04_exit_male` |
| `zz_fo3_zeta` | Zeta.esm | DLC05MZ1–MZ3, then FF01 | `f3nvtest_cg04_exit_male` |
| `zz_fo3_brokensteel` | BrokenSteel.esm | DLC03BS1–BS3, then WQ01–WQ03 | `f3nvtest_MQ11_male`, the save `fo3_story` leaves after MQ11 |

- Each DLC's plan comes from its own export and built plugin:
  `py -3.14 -m tools.live.fo4_quest_plan --game <DLC>.esm --plugin "<MO2
  mods>/F3NV - FO3 <DLC>/<DLC>.esm" --out
  temp/route_sweep/<DLC>.esm/quest_plan.json`, then `fo4_stage_sweep
  --routes --chain --save <start> --quest <order> --out tests/story/<folder>`.
- Side quests run on their own, not chained: a broken one cannot spoil the
  next, and Megaton's quests (MS11 can destroy it) do not depend on each
  other's ending.
- <a id="fo3-openings"></a>Two of them take opening lines, for what their routes never
  set up (2026-12-31; 47 of the 71 failed checks in that run's first third):
  - `MS01`: the two super mutants beside Red's cell are killed and
    `MS01RedJailCellDoorREF` unlocked. Until then Red only says "Unlock the door!",
    and later dies in the fight.
  - `MS02`: the quest is started and the player waits at `RoeHouseExitMarker` until the
    AntAgonizer and the Mechanist have fought and left (`antAgonizerEscaped`,
    `mechanistEscaped`, set as their escape packages end). Before that each only sends
    the player away.
- Left out: Broken Steel's MQ11 and MS11 overrides (they run in the
  Fallout3.esm cases), Point Lookout's MQ05b (the other side of MQ05a),
  the DLC support quests (Zeta's hangar and assembly staging, Anchorage's
  strike team, the FF and LD background quests), and the random-encounter
  and radio quests.
- First run (2026-12-11, `fo3_side` only): 22 of 26 quests ran in 246
  minutes (about 11 each; MS03 took 64); MS16–MS18 and WaterBeggars did not
  fit its 240. Of the stages in the 22, 96 played by themselves, 102 were
  forced and 20 have no route. The other five jobs never started: each had
  `after` on the one before, and a job with cases not run counts as failed.
  These jobs load saves an earlier batch made, so they must not use `after`;
  `temp/queue_fo3_rest2.json` has the rest without it.
- <a id="dlc-made-ids"></a>**The first DLC run (2026-12-12) does not count:
  the test could not find a DLC's people.** A placed actor, and converted
  gear, chems and ammo, get a made id the ledger keeps under the whole source
  id (`ACHR 010035B3 STH`, Desmond). `local_id` (`fo4_story_moves`) cut the
  id to six digits first, so only Fallout3.esm's (`00…`) were found and 275
  checks failed with `no form`. It now asks with the whole id. 42 of the 75
  DLC references the cases name were missing; none is now. An NPC's own
  record (`NPC_ 00104C6C STH`, Trudy) has a made id too, looked up since
  2026-12-13: `setessential` in `zz_nv_mechanics/04_healing` found none.
- That run's one crash: `DLC04MQ02` stage 150, in the render thread
  (`Fallout4.exe+1854AD4`, `D3DBufferHeap::DeallocateBlock`) while the player
  was moved to `0101205F`: [D83](fo4_found_differences.md#d83) again.
- **The DLC with their people found (batch 15, 2026-12-12):** no `no form`
  left. Played / forced / no route, before the fix in brackets: Anchorage
  7/11/3 (5/13/3), The Pitt 20/21/5 (8/33/5), Point Lookout 28/35/24
  (20/42/25), Zeta 8/18/4 (7/19/4), Broken Steel 8/31/5 (6/33/5); 71 of 231
  played, 46 before. `DLC04MQ02` hung at the same teleport, so its last 3
  stages have not run.
- <a id="fo3-talks"></a>**Why the talks failed (2026-12-12).** Of the 262
  talks in those runs, 78 were clean; 89 opened no menu, 65 opened without
  the wanted reply, 29 never finished the wanted line, 1 other. Causes:
  - *Ours:* Shorty and other living people were corpses from the start
    ([D88](fo4_found_differences.md#d88)), and Dusty and Flash answered to
    that. A press during an NPC's passing hello was lost
    ([fixed since](fo4_pipeline.md#hello-cut)).
  - *The test's:* speakers killed by its earlier stages (most of Megaton
    after MS11's bomb, Red, Moira, Roy Phillips); speakers the story had
    not switched on yet ([now switched
    on](fo4_test_layers_plan.md#speakers-off)); one fixed list of replies
    per depth ([`steer`](fo4_test_layers_plan.md#steer) reaches 35 of 54
    such talks on replay); the first press sent before the teleport had
    settled (now 5 s).
  - *The test's, found by playing MS08 again (2026-12-12):* a message box
    on the press, presses during a hello and a last press given no wait
    ([presses](fo4_test_layers_plan.md#presses)). Fixed, Moira and Victoria
    Watts talk and stages 1, 2, 10 and 15 play by themselves; 1, 2 and 15
    had been forced.
  - *Not checked one by one:* 15 of the 29 unfinished lines (the other 14
    are Moira in MS03, on merged ways `steer` replaced).
- The `zz_fo3_sweep` folder (33 quests, each from the vault exit, made
  2026-12-03 before `settle`) is replaced by `zz_fo3_story` and
  `zz_fo3_side`.

The opening's first case runs Fallout 4's character creation
([character creation](fo4_pipeline.md#character-creation)): `setstage
FNV_NewGame 5` from a coc, the mirror, ChangeSex for a female run, confirm,
leave the sink.

**First pass (2026-11-17):** `cg00_birth` passed on the laptop in 70 s:
`coc QASmoke`, the new game's stage 10, CG00 to stage 5, Dad's two lines
around the Boy/Girl box, and Catherine's line.

**With Fallout 4's character creation (2026-11-17):** all 4 cases of
`tests/story/fo3_opening` pass for both sexes, about 4 minutes a run
(creation 76–79 s, birth 35 s, name and race menu 76–81 s, CG01 17 s).
What it took:
- The intro movie's menu is `PlayBinkMenu`. T twice skips it (the first T
  shows the prompt); Esc does nothing, and an empty `Intro.bk2` leaves it
  open on a black screen.
- `answer` brings the game to the front before each key. The confirm box
  took E in one run and Enter in another, so it tries both.
- `close` retries a busy LooksMenu: right after ChangeSex, Done does nothing
  until Nora's face has loaded, and the old hide fallback closed the menu
  without a confirm.

**Step 1 of the progression plan (2026-11-17):** Fallout 4's character
creation is its own file, `tests/story/fo4_creation.f4test`, run before
either opening's folder (the runner takes several paths in turn). FO3's
CG01 passes on the laptop through the SPECIAL book: walk into Dad's trigger
(12), the playpen gate (30), out of the crib (40), the book (50) and the
SPECIAL card (closed by a hide until step 2). What it took:
- Dad's trigger never fired: the player stopped at its surface. FO3's
  trigger bases carry an editor model whose collision is static, and a
  primitive without `XTRI` became solid. Fixed in the converter
  ([trigger layer](fo4_pipeline.md#trigger-layer)).
- A straight walk can't get round walls, so `walk` lets the engine path
  the player first.
- The bridge client never applied its timeout to the reply: a game hung
  in a load left the runner waiting forever. A request now fails after
  the timeout with `E_TIMEOUT`.
- Open: the engine's path stops in front of CG01's closed main door
  (`CG01MainDoor`, unlocked but closed at stage 80), so `cg01_follow_dad`
  stops there. `--from` hung every checkpoint load ("Reverting game..." and
  nothing after): the console's `load` ran inside the test DLL's F4SE task.
  The DLL's `load` now queues it as the Load menu does
  ([checkpoints](fo4_test_layers_plan.md#s3)).
- `fo4_laptop push --profile "New Vegas"` and `run --profile ...` use
  another MO2 profile. "New Vegas" is "Fallout 3" with FalloutNV.esm in
  place of Fallout3.esm (the same support mods).

<a id="damage-cases"></a>**Damage cases (written 2026-12-17, not run yet).** D40,
D29 and D22 measure one hit's Health loss against a number worked out from
the source records, in `zz_nv_arena` (05–07) and `zz_fo3_arena` (05–06):
- **Where.** QASmoke, Fallout 4's floor-tile test cell. Its refs in the
  Fallout4.esm dump leave one clear line 4418 units long, (−2900, 1000) to
  (−2500, −3400): no ref's rotated bounds come within 40 units of it below
  160 units up. The targets stand on it; the player reaches a spot by `moveto`
  onto the target, which then `setpos`es to its own spot (`player.setpos`
  failed in another cell), and `GetDistance` checks each range.
- **Pinned.** The player's weapon skill 100 (skill term 1.0), Luck 0 and
  CritChance 0 (FNV's crit chance has no other term, fAVDCritLuckBase 0), a
  new weapon (whole), the target's Health set, its HealRate and HealRateMult
  0, nothing worn unless the case says so. Gun targets are restrained;
  explosion targets get SpeedMult 0 instead, so a knockdown is not held.
- **DR stays.** `removeallitems` leaves an FO3 target its outfit's DR
  (2026-12-17: Lucas Simms 6, his Sheriff's Duster and Hat; Colin Moriarty
  12, his Merc Cruiser Outfit), so the FO3 cases check that DR and expect
  damage × (1 − DR / 100), the rule `FalloutDamage` applies; the measured hits
  matched it to the decimal (23.5 of 25; 159.8 of 170).
- **Not pinned.** The difficulty (Normal assumed) and a head hit (× 2); each
  case prints its raw reads (`unmet … | diagnostic:`) beside the checks.

<a id="recheck"></a>**Early decisions to re-check as the cases reach them.** Several
mechanisms were built early, before we knew FO4 well. When a case runs
into one, check it against what vanilla FO4 does before patching it:
- **The door closer** (`F3NV_DoorCloser`, [door-closer](fo4_pipeline.md#door-closer)),
  built for the Primm deputy rescue (doors left open behind NPCs). CG01
  showed it shutting a door in front of a following player; it now leaves
  a door open while the player is within 200 units. Still to measure: what
  FO4's own NPCs do with an ordinary door, which navmeshes don't list
  (Fallout4.esm's navmeshes link only teleport doors: 961 links, none of its
  3,324 ordinary doors, the same as ours).
- **The says-settled count** (`TES4Polyfill.SaysSettled`,
  [says-settled](fo4_pipeline.md#says-settled)) is one count for the whole
  game. In FNV's opening four far-off Nightkin (REPCON's
  `REPCONNightkinGoCrazy` package fragment) asked a line every few seconds
  that never started. So every line's end in Doc Mitchell's house waited on
  them, up to the cap. The count now holds only for speakers whose 3D is
  loaded. Still to find: why their package fragment asks again and again
  far from the player (FNV runs it as the package begins).

**Next:** the verbs for walking, using, talking, choosing, fighting and
terminals, and the beats of both openings that need them, are planned in
[fo4_opening_progression_plan.md](fo4_opening_progression_plan.md#progression).
How the scene runs fit with faster, wider sweeps, and the speed work
before them, is in the [test layers plan](fo4_test_layers_plan.md).

**The first cases** are the FO3 opening, CG00 to CG04 (birth to the
G.O.A.T.), then MQ01's escape, and FNV's opening through Goodsprings. Each
quest is a folder of cases, one per beat, with a checkpoint after each.
A case for the party, for example:

```
case cg02_intercom
until 1200 GetStage CG02 >= 35
hear Dad 00031D3C            # "Jonas?"
hear Intercom 00031D3D       # "Hey doc. We're all set down here."
hear Dad 00031D43            # male player: "Thanks. I'll send him right down."
until 300 GetStage CG02 >= 38
end
```

Cases name source records (EditorIDs, FormIDs), resolved through the
FormID ledger, so they don't change from build to build.

**Both player sexes.** The opening runs twice, once as each. Today's
intercom bug shows only for a male player.

### <a id="new-mods"></a>First runs of seven New Vegas mods (written 2026-12-27, not run yet)

`tests/story/zz_new_mods/` holds one case per mod, each its own queue job: a
job is one game session, and what a case leaves behind would reach the next.
Each checks the start-up script by something it sets, the mod's main place and
people, a voiced talk, one item or gun, and the mod's own script errors, with a
control beside every check that could pass by accident. Two MO2 profiles, both
copies of `FNV`:

| Profile | Added plugins, in load order |
|---|---|
| `FNV_NewMods` | after `TribalPack.esm`: `NVWillow.esp` (a master by its flag), `Weapons.of.the.New.Millenia.esm`, `SomeguySeries.esm`; after `FastAddItemMenu.esp`: `AutumnLeaves.esp`, `NewVegasBounties.esp`, `NewVegasBountiesII.esp`, `Russell.esp` |
| `FNV_JSawyer` | after `FastAddItemMenu.esp`: `JSawyer Ultimate.esp`, alone, as it changes the numbers other cases count on |

**Six more, written 2026-12-28, not run yet.** Sunshine goes in `zz_new_mods/`,
the five Fallout 3 mods in `tests/story/zz_mods_fo3/`. `FO3_Mods` is a copy of
`FO3`:

| Profile | Added plugins, in load order |
|---|---|
| `FNV_NewMods` | `Sunshine On My Shoulders.esm`, then `Strip Lights Region Fix.esm` (#713), after the masters |
| `FO3_Mods` | `Unofficial Fallout 3 Patch.esm`, `Vault 691.esm`, `Goodies.esm`, then `BLTC.esp`, `DMButchOverhaul.esp` |

<a id="probe-mod"></a>**The probe mod** (`tests/mods/F3NV Script Probe`, 2026-12-29) is our own New Vegas
mod of only script files. It uses over 40 script extender commands that some issue fixed and no
installed mod calls where a test can see it, and prints each answer beside the one New Vegas
gives. `14_script_probe.f4test` finds the lines with [`logged`](#logged). Import the folder with
`python -m fo3fnv_export --import-mod`, export and build it as any mod; it runs in
`FNV_NewMods`, loaded last. Add a line here when a fix concerns a command.

- **Every Fallout 3 case may open with a box:** the Unofficial Patch warns that
  Command Extender is missing. `settle` accepts it, and `mod_uf3p` records it.
- **Sunshine is judged against pictures without it:** its case stands where
  `zz_look/01_fnv_light_water` stands, at the same hours and in the same weather.

- **Voiced or silent:** a line without a recording is over in 2 seconds or
  less a part, so `IsTalking` still 1 well after that is a recording playing.
- **`HasLoaded3D` does not prove the right model:** the red marker of a missing
  mesh loads too. The case's picture is what shows it.
- **Stand-ins:** Russell's `Qualified` and Bounties II's `NVBStatus` are set by
  the case, where play sets them at the end of a Bounties I bounty and of
  Bounties I.

## <a id="recorder"></a>3. The behavior recorder

A case checks the lines and stages. The recorder checks what the actors
do between them. During each case, the named actors of the quest being
tested (the quest's aliases and every actor its lines name) are sampled
on each tick of the test quest, into the run's results as one timeline:

- current package, and its start and end events;
- position, and heading to whoever they are talking to;
- sit state (`GetSitState`);
- animation events, through `RegisterForAnimationEvent` on each watched
  actor (today the trace logs them only where a converted script already
  registers, as `CG02DadSCRIPT` does): `initiateStart`, `weaponSheathe`,
  idle starts and stops;
- each line's begin and end, with the speaker and the INFO.

Rules over the timeline, each a finding with the actor, the line and the
time:

| Rule | Catches |
|---|---|
| During a `SayTo` line, the speaker's body heading is within FO4's own dialogue facing of the listener | facing the wall |
| An idle the line started does not stop before the line ends | idles cut mid-line (today's stale release) |
| A held idle stops when the speaker's package changes | idles looping on |
| A line plays to its voice file's length, unless the source cuts it | lines cut short |
| A seated actor stands only when its package changes | guests standing |
| An actor's package is not re-evaluated more than once per source event | evaluate churn |
| A force-greet starts inside the package's trigger location | greeting from the wrong place |

Where FO4 has no Papyrus reading (the idle running now), the test DLL
reads it from the actor's animation graph; it stays test-only.

## <a id="baseline"></a>4. The source game as the answer key

The rules above encode what FO3 does as we understand it, and that is
where we have been wrong. The stronger check records the same opening in
the source game itself and diffs the two timelines: same lines in the
same order, same stages, same sitters, same facing.

- **New Vegas**: xNVSE is installed (`nvse_loader.exe`, `nvse_1_4.dll`).
  An NVSE plugin, built on the xNVSE and JIP LN sources in `references/`,
  writes the timeline: each line begun (speaker, INFO), each stage, and
  every few frames the actors' package, position, heading and sit state.
  The same hidden-desktop launch applies.
- **Fallout 3**: FOSE supports only 1.7.0.3 (English, and German
  no-gore as `fose_1_7ng`). Steam's current exe is **1.7.0.4**, and the
  installed 2022 `fose_loader.exe` refuses it with "Version 1.7.0.4 is
  unsupported. Please downgrade to 1.7.0.3." The DLLs installed beside it
  are FOSE 1.2 beta 2 (2010), which lacks the plugin command-table
  interface. The recorder needs FOSE 1.3 beta 2 (`references/FOSE`) on a
  1.7.0.3 exe. FOSE's script commands add `PrintToConsole`, reference
  walking, key taps and UI reads; package, sitting and heading reads are
  FO3's own condition functions. It has fewer reads than NVSE, so the
  recorder is a FOSE plugin built on the FOSE source in `references/`, and
  a spike measures what it can record before anything is built on it.
- **Driving the source game**: its opening needs few inputs (a name, the
  appearance menu's accept, the dialogue choices). The recorder's plugin
  makes them through the game's own menu calls, as upstream's TES4 backend
  does; a choice list per case picks the same options as the FO4 case.

**Built and run (2026-11-17): the Fallout 3 recorder spike.** Since
2026-12-02 it records New Vegas too ([below](#source-recorder)):
`fo4_runtime/source_test/recorder.cpp` builds (`build.bat`, MSVC x86) into
`SourceRecorder.dll`, one plugin that FOSE and NVSE both load.
`tools/live/source_record.py --game fallout3|falloutnv` installs it,
starts the game, prints the timeline and closes the game; `fo4_laptop
record` runs it on the test machine, and a `record` job runs it from
[the queue](#queue).

- **The game it runs on:** GOG Fallout 3 after the Anniversary patcher,
  which makes it 1.7.0.3 (FOSE checksum `FAEE50E7`, unknown to both FOSE
  loaders), removes GFWL and adds a section that loads `fose_1_7.dll`
  itself. `fo3_record` starts `Fallout3.exe` directly when the exe names
  `fose_1_7.dll`. The Steam copy, given the same patch, quit after one
  second with exit code 0, even without the recorder; that was not
  explained, and the laptop uses GOG.
- **Console lines:** FOSE 1.3 beta 2 has no console interface (its
  `QueryInterface` case sits under `#if 0 // not yet supported`). The
  recorder runs a line the way the console's line handler (`0x62B620`)
  does, matched call for call against New Vegas's (`0x71C3A4`, NVSE's
  `RunScriptLine`). It constructs a temporary `Script` (`0x517010`),
  marks it temporary (`0x4553B0`), sets the text (`0x517450`), runs it
  in the ConsoleManager's script context (`0x518D30`), and destroys it
  (`0x519960`). The ConsoleManager is at `[0x1075D18]`, with the context
  in its first field, as in NVSE: both keep `COFileName` at `+0x810`.
  This works on 1.7.0.3 English only.
- **First run:** `--menu "coc Vault101d"`, then `--cell "startquest
  CG00;setstage CG00 0"`. The run reached CG00 stage 10 after 29 s, with
  950 lines and no fault:
  - every actor's package read as a PACK;
  - `GetSitting`, `IsTalking` and `GetCurrentAIProcedure` answered;
  - Dad's opening line came through as `sayto|000290A7|0001F387|0001F378`,
    the INFO that the Fallout 4 case expects to hear.

  The first sample lists every quest's stage, then only changes.

- **Its tick** is the game's own `PeekMessageA`, swapped in the exe's
  import table, at most every 100 ms. The main loop (`0x9B3CC0` in
  1.7.0.4) calls it with no window filter between frames on the main
  thread, so the reads never land mid-frame. The same loop runs a frame
  only when `GetForegroundWindow()` is the game's window or a few flags
  are set, which supports the unfocused-window stall seen in Fallout 4.
- **Each tick reads:**
  - the player's cell;
  - every actor in it and every talking activator, with position, heading
    (`rotZ`), current package (process at `0x60`, package at `+4`, the
    JIP layout), and `GetCurrentAIProcedure`, `GetSitting` and `IsTalking`
    through FOSE's command table;
  - the INFO and topic of an `ExtraSayToTopicInfo`, each picked by form
    type, since Fallout 3's extra is 0x18 bytes against New Vegas's 0x1C;
  - the player's dialogue topic (`+0x604`);
  - every quest's running flag and `GetStage`.
- **It writes changes only,** as `ms|kind|...` lines: `cell`, `actor`,
  `pos`, `pkg`, `proc`, `sit`, `talk`, `sayto`, `ptopic`, `quest`,
  `stage`, `cmd`, and in New Vegas `idle`.
- **Guarded reads (both games):** every read is guarded, and every pointer is checked
  for its form type. A reader that faults, or a package pointer that is
  not a PACK, writes one `fault|<reader>` line and stops. A wrong layout
  shows in the timeline instead of crashing the game.
- **Starting the opening:** Fallout 3 has no NewGame quest (`FNV_NewGame`
  is ours), so `--menu` and `--cell` take console lines the plugin runs
  at the main menu and in the first cell. Driving the real New Game
  menu is the next step.
- **Still open:** whether `ExtraSayToTopicInfo` carries the lines of
  dialogue packages and conversations, or only `SayTo`, and how common a
  `talk` with no `sayto` (a line it cannot name) is. The run stopped at
  Dad's first line.

<a id="source-recorder"></a>**New Vegas too (2026-12-02).** The same DLL exports
`NVSEPlugin_Query`/`NVSEPlugin_Load` beside FOSE's, so xNVSE loads it from
`Data\NVSE\Plugins`. A table per game holds what differs; form types,
the process's package (`+4`), the cell's object list (`0xAC`) and the
quest's flags, stage and EditorID (`0x3C`, `0x60`, `0x64`) are the same.

| | Fallout 3 1.7.0.3 | New Vegas 1.4.0.525 (JIP LN headers) |
|---|---|---|
| player, DataHandler globals | `0x0107A104`, `0x0106CDCC` | `0x011DEA3C`, `0x011C3F2C` |
| REFR base, rotZ, position, cell, extra list head | `1C`, `28`, `2C`, `3C`, `44` | `20`, `2C`, `30`, `40`, `48` |
| actor process; DataHandler quest list | `60`; `D4` | `68`; `118` |
| player's topic | `604` | not read (offset unknown) |
| console lines | the hand-matched console path | NVSE's console interface, `RunScriptLine` |
| `idle` lines | none (FOSE's headers have no AnimData) | JIP's `GetPlayedIdle`: the High or MiddleHigh process's AnimData (`+0x1C0`), its queued idle (`+0x128`, then `+0x2C`), else its current one (`+0x124`, then `+0x2C`) unless the engine's own test (`0x4985F0`) says it ended |

Env vars are now `SOURCE_RECORD`, `SOURCE_RECORD_MENU`,
`SOURCE_RECORD_CELL`. `source_record` removes an old `F3Recorder.dll`,
so two recorders never load together.

- **New Vegas quits before its first frame when the prefs name another
  graphics card.** Under `nvse_loader.exe` (and as plain `FalloutNV.exe`,
  Steam or GOG) it logged `calling winmain`, then `returned from winmain
  (0)` within 2 s, and `FalloutNVLauncher.exe` started. WinMain
  (`0x86A850`, `references/fnv_decomp` `main.cpp`) calls `0x4DA570`
  (`renderer.cpp`). That compares the adapter Direct3D reports with the
  quoted `sD3DDevice` in `FalloutPrefs.ini`; on a mismatch WinMain runs
  the launcher to detect the hardware again and returns 0. The laptop's
  prefs sync through OneDrive (`OneDrive\Documents\My Games\FalloutNV`)
  and named the desktop's `"NVIDIA GeForce RTX 5070 Ti"`. Running the
  launcher once (it writes `"NVIDIA GeForce RTX 3050 Laptop GPU"`) fixes
  it until the other PC syncs its own name back. Fallout 3's prefs held
  the laptop's name, which is why it ran. Ruled out first, each on its
  own run: the display mode, Steam's restart check (`steam_appid.txt`,
  `SteamAppId`/`SteamGameId`, which `source_record` still sets for a Steam
  copy), and OneDrive placeholder files.
- **The laptop records the GOG copy,** installed through GOG Galaxy in
  `C:\Program Files\GOG Galaxy\Games\Fallout New Vegas`, with xNVSE copied
  in. `Fallout.ini` there has `bAlwaysActive=1` (keeps running
  unfocused) and empty `SIntroSequence`/`SMainMenuMovieIntro` (no intro
  videos); the originals sit beside it as `*.before_recorder`.

<a id="recorder-schema-2"></a>**Recording wide: schema 2 (2026-12-02).** Steps 1 and 2 of the
[recording plan](fo4_source_recording_plan.md#order). The recorder now writes
everything every run, so a route is not recorded again for a missing field.
New lines:

| Line | What | Games |
|---|---|---|
| `schema\|2\|recorder 2` | the schema and recorder version, after `start` | both |
| `mod\|<index>\|<plugin>` | the load order, once loaded (DataHandler's mod list, `+0x210` NV, `+0x19C` FO3) | both |
| `loaded\|<ref>\|1/0` | an actor coming into or leaving the loaded set | both |
| `pos\|<ref>\|x\|y\|z\|heading` | one decimal, heading in degrees; every 100 ms within 4,000 units of the player, every second beyond, when moved | both |
| `obj\|<quest>\|<id>\|<objective>\|<status>` | each objective's status (1 shown, 3 shown and completed): the quest's `+0x4C` list entries that point back at it (`+0x10`), status at `+0x20` | both (FO3's status offset unconfirmed) |
| `var\|<quest>\|<id>\|<var>\|<value>` | quest script variables (`+0x5C` event list, `+0x0C` its variables); whole numbers on change, fractions at most once a second | both |
| `global\|<id>\|<value>` | every global on change, except GameHour and GameDaysPassed | both |
| `gtime\|<days>` | GameDaysPassed, at most once a second | both |
| `line\|<speaker>\|<INFO>\|begin/end\|<caller>,<its caller>` | every line spoken: a hook at JIP's RunResultScript seam (`0x61F184`), whose 12 bytes are checked first; the two return addresses above `TESTopicInfo::RunResult` (recorder 5) name the engine path that ran the script | NV |
| `ev\|<event>\|<ref>\|<form>` | xNVSE's game events through its event manager (interface 8): activate, trigger enter/leave, hit, death, murder, combat start/end, package start/done/change, load, SayTo done, add, drop, open, close, enable, disable | NV |
| `menus\|<id>,...` | the open menus by ID (InterfaceManager `0x11D8A80`, its menu stack at `+0x114`), on change | NV |
| `answer\|1001\|<key>` | Down, then Enter, on a message box once a second (`MenuTapKey`), when `SOURCE_RECORD_ANSWER` is set: `source_record` sets it unless `--keep-messages` | NV |

All of a quest's state (running, stage, objectives, variables) and every
global are written once at the first sample, then on change. New Vegas's
loaded actors come from the process manager (`0x11E0E80`: its high and
middle-high lists); Fallout 3 still reads the player's cell, since FOSE has
no process-manager layout. `source_record` writes `<timeline>.run.json`
beside the timeline: the exe, extender and recorder by size and SHA-1, each
`mod` line's plugin by size and CRC-32, and the run's settings.

What the first runs (2026-12-02, GOG New Vegas, xNVSE 6.4.2) showed:

- **Proven:** `line` (the Prospector Saloon's radio, INFO `0016B80F`
  begun and ended), `idle` (`SitChairLeanBackA` on a seated NPC, others
  starting and stopping), `ev` (in the first seconds about 1,770
  `onpackagestart`, 870 `onload`, a trigger entry), the full first state
  (641 quests, 1,479 objectives, about 4,500 variables, 254 globals), 11
  plugins with their CRCs. No faults.
- **The DLCs' new-game message boxes pause the game.** After `coc` from
  the menu, each DLC pack ("Caravan Pack items added to inventory") opens a
  message box, and the game waits for OK. With nothing to press it, the
  game paused and a changes-only timeline went quiet a second into the
  cell (a screenshot from the desktop session showed it). Enter alone does
  nothing; Down then Enter closes each box. `--cell` lines now wait until
  no menu has been open for 5 s, after the boxes. `source_record` warns
  when the timeline is unchanged for its last 20 s.
- **The launcher resets the INIs:** running `FalloutNVLauncher.exe` (the
  `sD3DDevice` fix above) rewrote `FalloutPrefs.ini` fullscreen and dropped
  `bAlwaysActive` from `Fallout.ini`, which is marked read-only on the
  laptop. Both were set again, keeping the read-only flag.
- **xNVSE 6.4.2 has no `oncellattach`/`oncelldetach`;** setting a handler
  for an unknown event logs a script error, and the first run with them
  never reached its first frame. They are left out.
- **Not yet seen:** a console `activate` on Doc Mitchell opened no
  dialogue and wrote no `onactivate` (see schema 3 below for why). Fallout
  3 runs the same schema except `line`, `ev`, `menus` and `idle`, and
  still reads only the player's cell; not run yet on this build.

<a id="recorder-schema-3"></a>**Cases in the original games: schema 3
(2026-12-02).** Steps 3 and 4 of the
[recording plan](fo4_source_recording_plan.md#order). `source_record
--case <files>` (or a queue `record` job's `case`, `repeat`, `sex`) has
`source_case` turn Fallout 4 story cases into a `.srcase` step file, and
the recorder's case driver (`fo4_runtime/source_test/case.cpp`) runs it
from the main menu. `source_timeline` turns a timeline, or our Fallout 4
trace, into the [shared format](fo4_source_recording_plan.md#format). New
lines:

| Line | What |
|---|---|
| `casefile\|<cases>\|<path>` | the step file read |
| `case\|<name>\|begin/passed/failed\|<line>\|<why>` | each case; a failed step ends its case |
| `step\|<line>\|<verb> <rest>` | each step as it starts |
| `cases\|<passed>\|<failed>` | all cases done: `source_record` ends the run here |
| `cmd\|<line>[ on <ref>]` | every console line the driver ran |
| `note\|skipped/check failed\|<line>\|<text>` | a step only Fallout 4 has, or a `check` that did not hold |
| `jump\|<ref>` | a `walk` done as a `moveto` |
| `topics\|<INFO>:<DIAL>,...` | the dialogue menu's offered topics, on change (NV) |
| `chose\|<INFO>\|<DIAL>\|<said>` | a topic the driver picked (NV), and the INFO the game said for it: another one when a speech challenge was lost ([Butch's](fo4_source_recording_plan.md#speech-roll)) |
| `ui\|<mode>\|<pending>\|<ref>` | the interface mode and pending menu request, on change (NV) |

What the runs on the laptop showed (GOG New Vegas, xNVSE 6.4.2):

- **Proven on Easy Pete** (Prospector Saloon, `temp/fnv_case_12.log`):
  `talk` opened the dialogue menu and his greeting `00104C60` was heard
  begun and ended; `topics` listed four; `choose` picked `00105159` and its
  line `0010515C` was heard; `bye` picked GOODBYE and the menu closed;
  `expect` and `check` (a failing `check` noted, not fatal) worked; the case
  passed and the run ended on `cases`.
- **A console line on a ref must get the ref, not the text
  `00104C6D.activate player`.** NVSE's `RunScriptLine` takes the calling
  ref; the text form never ran on the NPC. With the ref passed, `activate`
  fired `onactivate`.
- **`RunScriptLine`'s bool is not a result.** New Vegas's compile-and-run
  (0x5AC400) returns nothing (fnv_decomp `tesscript.cpp`), so the bool is
  whatever AL holds. In TTW `setstage DLC01Quest03 155` came back false after
  its stage had disabled all nine riot slaves, and the D67 case failed as
  "console refused". The recorder now counts a line as refused only when it
  faulted; the case's own checks judge what it did.
- **A script `Activate` on an NPC never opens dialogue** unless its script
  has an OnActivate block (GECK wiki, Activate: it can even stop the
  player talking to that NPC later). `talk` has the NPC run
  `StartConversation player GREETING` instead.
- **Trudy won't talk on the first visit:** Joe Cobb stands in front of her
  in their argument scene, and she has no package. Pick a free NPC for a
  driver check.
- **Tab does not leave New Vegas dialogue;** `bye` picks the first offered
  topic whose INFO has the Goodbye flag (TESTopicInfo `flags1` +0x25, bit 1;
  GOODBYE 000000D4 when none has it). Then it waits for that line to end and
  the menu to close. Trudy's welcome (104C5B) offers no GOODBYE: its seven topics
  include 104C4C, whose INFO has the flag (recording 22).
- **Not run yet:** `answer`, `save`/`load`, `unless`, and Fallout 3. Its
  driver reads no menus, so `talk` and `choose` fail their case there, and
  it runs a line on a ref as the text `<id>.<line>`, the form that never
  ran on the ref in New Vegas.

<a id="recorder-schema-4"></a>**The opening from New: schema 4 (2026-12-02).** Step 5 of the
[recording plan](fo4_source_recording_plan.md#order). New line:
`done|<quest EDID>|<quest>|<stage>`, written when a stage's done flag
flips (`TESQuest+0x44`, its stage list, each `{stage, isDone}`), so a
stage set and passed between two samples still shows. New steps:

| Step | What |
|---|---|
| `newgame <s>` | from the main menu: New, then Yes, then Escape to skip the intro movie and to close the start menu the skip leaves open; done in the first cell with no start menu |
| `dismiss <s> <menu> [key]` | taps a key (Enter) in a menu until it closes: the name entry |
| `click <s> <menu> <text>` | the menu's own `HandleClick` on the tile showing `text`, or the nearest ancestor with an id: the Reflectron's NEXT and DONE |
| `click <s> <menu> #<id>` | `HandleClick(id, none)`: a 3D menu's buttons, the Vit-o-matic's (2 raises a value, 4 is done once every point is spent; fnv_decomp `lovetestermenu.cpp`) |

`activate` now runs `activate player 1`: without the 1 the console line
skips the object's OnActivate block (GECK wiki, Activate), so the
Vit-o-matic's script never opened its menu.

What getting a new game going showed:

- **Enter on the main menu runs Continue,** whatever is selected ("No
  valid save game found."); `MenuTapKey` Down does not move the selection.
  Selecting New (`ListBox::SetSelectedTile`) and pointing the interface's
  active tile at it changed nothing. The mouse's path does work: the start
  menu's click handler (`0x7CE9B0`) with New's tile.
- **The start menu takes no click for its first ~50 s** (a click faulted
  inside the tile-value lookup); the list taking a selection marks it ready.
- **New opens a Yes/No list in the start menu,** not a message box: its
  second option list. Yes starts the game.
- **The intro movie (`VCG00` stage 0, `PlayBink "FNVIntro.bik"`) is skipped
  by a tapped Escape,** not a held one. A skipped movie leaves the start
  menu open, which pauses the game on a white screen until Escape closes
  it. Clearing `sIntroMovie` instead hung the game; it is back.
- **Message boxes need no step:** `source_record` answers them.
- **`choose` clicks only while the topic list is shown** (`DialogMenu`
  +0x28 `eDialogState` 2). While a line is said, the old list stays in
  memory, and a click on it runs that topic's script again
  ([the psych test](fo4_source_recording_plan.md#diff)).
- **`record` does not send the checkout;** `fo4_laptop push` does (it also
  stops a Fallout 4 game, not New Vegas). A New Vegas run outlives a
  killed ssh; end its `local-record` process on the laptop before the next.
- **The whole opening runs:** `temp/source_cases/opening_full.srcase` (New to VCG01 110)
  passed every case. What the diff found against our build:
  [the diff](fo4_source_recording_plan.md#diff).

Only the timing of each event differs between the two games, so the diff
compares order and relationships, not seconds: Dad's reply after the
intercom's line, the guests seated from the Overseer's speech to the
cake. Each difference is a finding; where FO3 itself behaves oddly, the
baseline says so, and nobody chases it in our build.

This tier also checks our reading of FO3 before a fix is built.

## <a id="data"></a>5. The data audits: what they can and can't see

Data audits stay the cheapest check and run on every build, but they
only see what the records say. Of today's bugs, one is a data bug:

- **Scene targets against line conditions.** Dad's reply to the intercom
  is a GREETING line whose conditions test the intercom as the line's
  target (`GetIsID` run on the target). A new check in the `conditions`
  audit: for each scene dialogue action, evaluate each line's target
  conditions with the action's target. A line that can never pass is an
  error. Built first, because it is a day's work.

  **Built 2026-11-17, not yet confirmed in game:**
  `tools/validate/preflight/scene_targets.py`, run by `--audit conditions`.
  The converter turns a chat line's FO3 Target tests into tests on the
  scene quest's Listener alias (1000), and its Speaker alias (0) is the
  speaker, so the check works on alias fills:
  - Each way a scene starts gives a fill. A `TES4Polyfill.StartConversation`
    or `TalkerActivate` call in a script that names the scene (a dialogue
    package's `F3NV_DialoguePackage`: `akActor` is the NPCs listing the
    package, `Target` its property) fills Speaker and Listener. A passing
    line of a step that starts another scene (TSCE) carries the fill on
    within the same quest, and ALFA puts the speaker in. Forced and
    unique-actor aliases are always known. Any other start (quest start,
    a Greeting line, a menu answer) leaves Speaker and Listener unknown.
  - `GetIsID`, `GetIsReference`, `IsInList`, `GetInFaction`,
    `GetIsVoiceType` and `GetIsRace` run on the speaker, an alias or a
    reference are decided from the records. A list or faction a script
    property or an alias (ALFC) names counts as changeable, and a templated
    NPC as unknown. Anything else (stages, globals, sex, run on Target in a
    Dialogue action) can pass.
  - **Error**: a step none of whose lines can pass under some fill (the
    step plays nothing). **Review**: a line whose known speaker can say it
    but whose listener or alias tests fail under every fill. A line that
    fails its own speaker test is another NPC's line in a shared step
    (every GREETING line is in one), so it is only counted.

  On the FO3 build of 2026-11-17 08:45: 871 scenes reached under 877
  fills, 44 with a known speaker; 1,324 steps judged; 0 errors; 5 reviews,
  all Dad's BB-gun greetings to the player (0001F9BB to 0001F9BF, `GetIsID
  Player` on the listener) in the intercom chat step, which FO3 skips
  there too; 259 lines counted as another speaker's. The intercom reply
  00031D43 (built 02A56D89) passes for Dad and the intercom in this build,
  through its `IsInList TES4TalkingAs_000300E7` test on the listener, so it
  is not flagged. With every talking-as test removed in memory, the check
  reports `CG02_Scene1` action 1 as an error ("Jonas?" wants Jonas as the
  listener); removed from the reply alone, a review of 00031D43. It does
  not judge order: a line ahead of the intended one that can also pass
  still wins, and a generic greeting played instead is that case.

The audits also need their noise cleared before anyone can use them:
today's FO3 run reports 449 dialogue errors, 107 timing errors, 539
condition reviews and 551 packages left out. Some are wrong: the timing
audit says `CG02DadSCRIPT`'s `OnPackageDone` block is gone, but it runs
from the package's fragment (`FALLOUT3_PF__000306D4` calls it). Sorting
each class once into the review ledger, and fixing the audits that are
wrong, makes "new since the last build" mean a real regression.

Facing, idles, seating and timing can't be seen in the records: the
records are correct and the engine does something else with them.

## <a id="reach"></a>How far it goes

| Tier | Runs | Catches | Doesn't |
|---|---|---|---|
| Story cases | Each opening, both sexes, about 15 to 25 min at the measured speed-up | Missing or wrong lines, stages that don't come, quests that stop | How actors behave between lines |
| + recorder | Same runs | Facing, idles, seating, greet placement, churn | Whether it matches FO3 when our rule is wrong |
| + source baseline | One recording per source game per opening, redone only when a case changes | Everything above, judged against the real game | Look and feel |
| Main quests | Nightly, with checkpoints, from upstream's quest-run shape | Story-breaking bugs across the game | Side content the cases don't name |
| The [autoplay sweep](../plans/fo4_autoplay.md) | Nightly on the same instance | Crashes, Papyrus errors, falling actors, navmesh | Story order |

What stays manual is unchanged from the [autoplay plan](../plans/fo4_autoplay.md#manual):
the look, animation quality, combat feel, voice and sound, story choices.

## <a id="order"></a>Order and effort

Effort is agent working days.

| Step | What | Size | Needs |
|---|---|---|---|
| 1 | Scene-target conditions audit; ledger pass over the FO3 audit findings | S, 1 to 2 days | |
| 2 | Hidden instance on FO4: hard-link folder, F4SE hidden launch, sandbox DLL, mute, `iFPSClamp` measured, smoke run | M, 3 days | test-only DLL approval |
| 3 | Case runner on F4SE (upstream's grammar and core); `hear` from the trace; `until` and `expect`; checkpoints; `--from`; `repeat_case` | M, 3 to 4 days | step 2 |
| 4 | Dialogue menu test entry point; `talk`, `ask`, `choose`, `bye` | S to M, 2 days | a Cleanroom UI change |
| 5 | FO3 opening cases, CG00 to CG04, both sexes; FNV opening through Goodsprings | M, 3 days | step 3 |
| 6 | Behavior recorder and its rules | M, 3 to 4 days | step 3 |
| 7 | NVSE recorder for the FNV baseline; timeline diff | L, 1 to 2 weeks | step 6 |
| 8 | FOSE spike, then the FO3 baseline | M to L | |
| 9 | Main quests nightly; the [autoplay](../plans/fo4_autoplay.md#order) cell sweep moved onto the instance | as in that plan | step 3 |

Steps 1 to 5 give a run that would have caught today's intercom bug and
the BB gun stall: about 2 weeks. Step 6 adds today's facing, idle and
seating bugs.

From then on, a fix to a scene is done only when its case passes several
times in a row on the instance and the recorder shows no new findings for
that quest.

## <a id="needs"></a>What it needs from the user

- **Approval for a test-only DLL** (the sandbox and test runner, on
  CommonLibF4 with Address Library IDs). It lives only in the test
  instance and is never shipped, so no feature comes to depend on it.
- **Nothing at run time**: the instance runs hidden and muted, so the PC
  stays usable. Whether the user's own Fallout 4 can run beside it (Steam
  may allow one copy) is measured in step 2.
- The user still plays to judge the look and feel, and marks a build
  good ([regression plan](../plans/fo4_regression.md#good-build)).
