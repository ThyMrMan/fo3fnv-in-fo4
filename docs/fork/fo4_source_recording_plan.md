# Recording Fallout 3 and New Vegas: what to record and how to run it
Status: PLAN

The [source recorder](fo4_story_tests.md#source-recorder) works in both
original games. This plan settles **what** it records, so that a route is
recorded once and never again for a missing field, and **how** the whole
story gets recorded unattended. It is layer 4 of the
[test layers](fo4_test_layers_plan.md#l4) in detail. Nothing here is
built yet beyond what the recorder section describes.

Goals, in order:

1. **Complete:** every signal our FO4 trace and story checks compare, plus
   the ones we will want next, in one pass.
2. **Comparable:** the same names and IDs as our FO4 trace, so a diff is
   mechanical.
3. **Shareable:** a dataset someone else can use (nv-rs, NVForever's parity
   lab, TTW, quest-mod authors, wiki editors), with nothing in it that is
   Bethesda's text, audio or art.

## Contents

- [What the FO4 side compares today](#fo4-side)
- [What the recorder lacks](#gaps)
- [The record format](#format)
- [Recording wide, once](#wide)
- [Driving the original games](#driving)
- [Coverage: which runs](#coverage)
- [Fallout 3: FOSE and TTW](#fo3)
- [The diff](#diff)
- [Later stages: the main quest past Goodsprings](#later)
- [Sharing the dataset](#sharing)
- [Order and effort](#order)
- [Open questions](#open)

## <a id="fo4-side"></a>What the FO4 side compares today

Our converted scripts write `TES4TRACE|time|kind|...` lines
(`script_convert/trace_points.py`, the `Trace*` functions in
`TES4Polyfill.psc`), read by `tools/validate/fo4_trace.py`. The story cases
(`hear`, `heard`, `until`, `expect`, `talk`, `choose`) and the
[behavior rules](fo4_story_tests.md#baseline) check them. Everything there
needs an answer from the original game:

| Group | FO4 trace kinds |
|---|---|
| Quests | `stage` (asked, set, after), `queststart`, `value` (quest and ref script variables), `global` |
| Dialogue | `line` (speaker, INFO, begin/end), `say` (asked, started, not started, dropped), `scene`, `message` |
| AI | `package` (fragment, current package), `pkgstart`, `evaluate`, `load` (position at load and 5 s later), `nearby`, `combat`, `equipped` |
| World | `activate`, `trigger` (enter, count), `hit`, `death`, `item`, `rep`, `karma` |
| Animation | `Anim` events, held idles |

The behavior rules add: facing the listener during a SayTo, an idle not cut
mid-line, a held idle that stops on a package change, a line that plays for
its voice length, a seated NPC that stands only on a package change, and a
force-greet that fires inside its trigger.

## <a id="gaps"></a>What the recorder lacks

What `SourceRecorder.dll` writes today: `start`, `menu`, `cmd`, `fault`,
`cell`, `actor`, `pos` (500 ms, rounded), `sayto`, `talk`, `pkg` (current
only), `idle` (FNV, unproven), `proc`, `sit`, `ptopic` (FO3), `quest`,
`stage`. Actors only in the player's cell.

| Missing | Why it matters | Where it comes from (FNV / FO3) |
|---|---|---|
| **Line begin and end**, any speaker, with INFO and topic | `hear`/`heard` and every line-order check; today only a SayTo's topic is seen | FNV: JIP's RunResultScript seam in `TESTopicInfo::RunResult` (0x0061F170; nv-rs found it, [nv_rs.md](research/nv_rs.md#timeline)). FO3: the same function, found by matching |
| Topics offered and the choice made | which branch the run took; replaying the same choice | the dialogue menu's topic list and its select call |
| **Objectives** shown and completed | the quest log order | FNV: `BGSQuestObjective` state at +0x20; FO3: same layout to confirm |
| Quest and ref script variables, globals | `value`/`global` checks, and why a stage didn't fire | each quest's `ScriptEventList`; the globals list. Changes only |
| Package start, done and change, with target | `pkgstart`, `package`; the seated and held-idle rules | FNV: NVSE events `OnPackageStart/Done/Change`. FO3: hook `SetCurrentPackage` |
| Furniture and marker used; heading to the listener | sitters and facing rules | the process's furniture ref; heading computed at write time from both refs |
| Idle for FO3; animation actions both games | held-idle and cut-idle rules | FO3 AnimData layout to measure; action changes from the high process |
| Activate, trigger enter/leave | `activate`, `trigger`, force-greet rule | FNV: `OnActivate`, `OnTriggerEnter/Leave`. FO3: hooks |
| Hit, death, combat start/end | `hit`, `death`, `combat` | FNV: `OnHit`, `OnDeath`, `OnStartCombat`, `OnCombatEnd`. FO3: hooks |
| Items added/removed, karma, reputation | `item`, `karma`, `rep` | FNV: `OnAdd`/`OnDrop`, karma actor value, the reputation forms. FO3: no reputation |
| Actor load and unload, beyond the player's cell | `load`, `nearby`; NPCs that walk in from elsewhere | FNV: `OnLoad`, `oncellattach`/`oncelldetach`; else every loaded cell's actors |
| SayTo done, line length | the voice-length rule | FNV: `SayToDone`; both: line begin and end times |
| FNV player topic | which topic the player is in | offset to measure (FO3 has it at 0x604) |
| Game time and frame number | waits measured in game hours; ordering within a frame | `GameDaysPassed`, a frame counter |
| **A run header** | without it, no one can tell later which game, patch and load order made it | game, exe version and hash, extender version, recorder and schema version, load order with each plugin's size and CRC, the case and its settings, player sex |

FNV events come from the xNVSE event manager
(`NVSEEventManagerInterface::SetNativeEventHandler`, `PluginAPI.h`; the event
list in `EventManager.cpp`), so most of the New Vegas column is a handler
each, no hooks. FOSE 1.3 beta 2 has no event interface (its one call is
commented out in `PluginManager.cpp`), so Fallout 3 needs a hook per event at
the same engine function, found by matching FNV's decompilation
(`references/fnv_decomp`) to FO3's exe.

<a id="fo3-plugins"></a>No Fallout 3 extender plugin supplies those events
(checked 2026-12):

- **xFOSE** ([AtomicTEM/xFOSE](https://github.com/AtomicTEM/xFOSE)) is a
  one-commit fork from March 2025 with FOSE 1.3's six interfaces, no event
  manager.
- **ButcherPete FOSE** ([c6-dev/ButcherPeteFOSE](https://github.com/c6-dev/ButcherPeteFOSE),
  Nexus 26358) adds 146 functions ported from New Vegas and its plugins,
  but no events. Its source reads FO3 1.7.3 state we still have to measure,
  so it is a layout reference (`GetPlayedIdle`, `IsIdlePlayingEx`,
  `GetKiller`, `GetGameDaysPassed`, `GetActiveMenuMode`).
- **Command Extender** (Nexus 23682) ports JIP LN functions, and
  **lStewieAl's Tweaks** (Nexus 23561) is engine tweaks. Neither lists
  events.

## <a id="format"></a>The record format

Today's `ms|kind|...` lines stay what the DLL writes: cheap, flushed per
line, readable after a crash. A converter turns each run into the shared
form:

- **One JSON Lines file per run**, gzipped. Line 1 is the header (above);
  every other line one event: `{"t": ms, "f": frame, "gt": game hours,
  "k": kind, ...fields}`.
- **Every form as `Plugin.esm:XXXXXX`** (plugin name, 24-bit object ID),
  resolved offline from the header's load order. So one run reads the same
  under any load order, and a TTW run maps back to Fallout 3 by the low 24
  bits ([measured for quests](fo4_test_layers_plan.md#ttw)).
- **EditorIDs added offline** from our export of the same plugin, since the
  games drop most EditorIDs at load. A reader gets `"CG01"` beside
  `Fallout3.esm:014E83`.
- **IDs and numbers only.** No dialogue text, names, subtitles, audio or
  pictures. An INFO's FormID says which line; anyone with the game reads its
  text themselves.
- **A schema file** (`schema_version`, every kind and field, units: game
  units, degrees for heading, ms) ships with the data. Adding a field raises the minor
  version; changing one raises the major. Readers ignore fields they don't
  know.
- **Our FO4 trace converts to the same format,** its forms named by source
  FormID through the ledger, so the diff reads two files of one kind.

## <a id="wide"></a>Recording wide, once

The recorder writes everything every run; a run never records "just what
this case checks".

- **All events above, changes only,** for every actor loaded, not only the
  player's cell.
- **Positions:** every 100 ms for actors within 4,000 units of the player,
  every 1 s beyond; full precision. Heading with each.
- **All quests' stages, objectives and variables, all globals,** changes
  only. The first record of a run lists their full state, so a run started
  from a save is complete too.
- **A save at each stage change** of the case's quests, kept beside the
  run. A later check can start mid-route in the original game without
  replaying from the start.
- **Repeats:** each route twice. What differs between two runs of the same
  game is noise (random barks, idle picks, combat), and the diff ignores it
  in our build too.
- **Size:** today's FNV log for one cell and one actor is small; 100 ms
  positions for 20 actors are about 200 lines a second, under 1 MB a
  minute before gzip. Not a constraint.
- **Optional video:** a screen recording of the run, kept on the test
  machine only (game images are Bethesda's, so never in the shared
  dataset). It answers "what did it look like" without a replay.

## <a id="driving"></a>Driving the original games

The same case files as the FO4 story runs, so one route runs in all three
games:

- **A case file** (`SOURCE_RECORD_CASE=<file>`) replaces the two console
  lists. The DLL runs it step by step on the game's main thread.
- **Steps it runs directly:** `run` (console), `until`/`expect` on its own
  events (stage, line ended, package, menu), `wait`, `save`, `load`.
- **Steps through the game's own calls,** as upstream's TES4 backend does:
  `talk` (the NPC runs `StartConversation player GREETING`; a script
  `Activate` on an NPC with no OnActivate block never opens dialogue),
  `choose` (select a topic by INFO or DIAL FormID in the open dialogue
  menu), `bye` (choose the GOODBYE topic, `000000D4`), `answer` (message
  box button), `activate` (`activate player 1`, so the OnActivate block
  runs), `newgame` (New, Yes, then Escape through the intro movie),
  `dismiss` (a menu closed by Escape or a key), `click` (a menu tile by its
  text or `#id`, through the menu's own click handler). Details:
  [schema 4](fo4_story_tests.md#recorder-schema-4).
- **Walking:** `walk` jumps 256 units south of the ref, holds W for 2.5 s
  north, then sets the player onto the ref, so the player crosses a
  trigger's edge ([details](fo4_story_tests.md#source-walk)). Landing on the
  ref is within any radius the FO4 case gives, so the radius is dropped.
  `look` turns the player to face the ref, as `shoot` aims.
- **Steps that only fit FO4** (`call LooksMenu`, `invoke`, `press`) are
  skipped with a note; the case converter counts them.
- <a id="terminal"></a>**Terminals** are the `terminal <row> <text>` and
  `logoff` menu steps. In New Vegas's ComputersMenu (1057) each entry shows
  as `> <text>`. HandleClick (0x757F70) runs an entry only when the clicked
  tile is one of its list box items (menu+0x68), so `click <menu> @<text>`
  clicks each tile from the text up through the first tile with an id, all
  with id -1. Any tile that isn't an item is ignored. The id walk the other
  menus' clicks use lands on the list's container (id 1) and runs nothing.
  Tab only reaches the menu's Back (0x758A80) through a key gate (0x702450),
  and tapping it never closed the Overseer's terminal. So `logoff` calls the
  menu's own close (0x757EA0), which Back calls once no earlier page is left.
  `dismiss` now fails once its seconds are up with the menu still open,
  where it used to tap until the run's time ran out.
- **The game's menus** are written once, by what the player does
  (`special`, `tags`, `traits`...), and each game turns them into its own
  clicks ([menu verbs](fo4_story_tests.md#menu-verbs)). So
  `tests/story/fnv_opening` drives both games, and the hand-written
  `opening_full.srcase` is no longer needed.
- `tools/live/source_record.py --case <file>` converts the FO4 case: `{Plugin:id}`
  stays a source FormID, FO4-only steps drop out.
- <a id="source-saves"></a>**Checkpoints and `--from`.** Each converted case
  ends with `check save <name>`, named as the FO4 runner names its
  checkpoints (`f3nvtest_<case>_<--set values>`), so a case that fails never
  saves and a failing save only notes it. `--from CASE` (on `source_case`
  and `source_record`, so also after `fo4_laptop record --`) drops the cases
  before it and first loads the save of the case before it: `load`, `wait 5`,
  `ready 120`. `--to CASE` stops after a case. So a run that reached
  CG04 restarts at `--from cg04_terminal` instead of replaying 30 minutes of
  CG00–CG03; the save is the original game's own, in its save folder.
- <a id="first-failure"></a>**A run stops at its first failed case.**
  `source_record` closes the game on the driver's `case|<name>|failed` line
  and exits 1, since later cases mostly fail because of it; `--keep-going`
  runs the rest. `--until` still overrides both. A `check` failure is only
  a note and never stops the run.
- **The queue** already takes `record` jobs; a job gains `case`, `repeat`
  and `sex`, and a batch file lists every route.

## <a id="coverage"></a>Coverage: which runs

- **Every route layer 2 generates and every hand-written story case,** in
  story order, once per game, twice each.
- **Player sex:** a second pair only for routes whose dialogue or quest
  conditions test sex (`GetIsSex`), counted from the export.
- **The stage sweep (layer 1)** recorded the same way gives each quest's
  stage results in isolation.
- **A played recording** of anything the driver can't do yet, by whoever
  wants to play it; same format, marked "played".
- Rerun only when the case changes or the schema's major version does.

## <a id="fo3"></a>Fallout 3: FOSE and TTW

Two ways, both kept:

- **FOSE on Fallout 3 1.7.0.3 (GOG):** the true game. Each event needs its
  own hook (no event interface), so its column fills more slowly.
- **TTW on New Vegas:** Fallout 3's content on FNV's engine, so the New
  Vegas recorder records it with every event at once. TTW changes some of
  Fallout 3's scripts and its start, so before a TTW run counts, CG00 to
  CG01 is recorded both ways and compared; every difference is listed as a
  TTW note, as a source bug is. TTW 3.4 is installed on the test machine
  ([setup](#ttw-setup)) and plays CG00 to CG02 ([how far](#ttw-reach)).

Recommendation: start Fallout 3 on TTW for breadth, and FOSE for the
openings and any stretch where TTW is listed as changed.

<a id="ttw-changes"></a>**How much TTW 3.4 changes Fallout 3's scripts.**
Measured against our vanilla `export/Fallout3.esm`. Comments, case,
parentheses and command aliases (`getav`, `evp`, `player`/`playerref`) are
ignored:

| | Vanilla with script | Code changed by TTW |
|---|---|---|
| Scripts (SCPT) | 1,257 | 338 (27%) |
| Quests with stage scripts | 62 | 45 |
| Dialogue result scripts (INFO) | 5,289 | 807 (15%) |

- TTW's `Fallout3.esm` is nearly vanilla: 5 scripts and 1 line differ.
  Nearly every change is in `TaleOfTwoWastelands.esm`; `YUPTTW.esm`
  touches no Fallout 3 script.
- The changes are mostly adaptation to New Vegas, plus TTW's own fixes:
  - followers move to NV's `VNPCFollowers`;
  - achievements and karma videos are dropped;
  - quest variables are renamed (`MQ01.target` → `MQ01.iTarget`);
  - item and caps handling is reworked.
- The median changed script differs by 17 tokens, the median line by 4.
- **Every main quest (MQ01–MQ11) and the Vault 101 opening (CG00–CG04) are
  touched.** Their quest scripts, stage scripts, lines, and actors such as
  Dad, Butch, Amata and the Overseer all change. So a TTW run can show
  breadth, but a difference it finds is a lead until FOSE (or the vanilla
  export) confirms it.
- Not measured: TTW's non-script edits (NPCs, packages, cells), and how New
  Vegas's engine runs the same script differently from Fallout 3's.

### <a id="ttw-setup"></a>The TTW copy on the test machine

- **Where:** `C:\Games\Fallout New Vegas TTW`, a copy of the GOG New Vegas
  with TTW 3.4's files laid over it (from
  `references\Tale of Two Wastelands 3.4-...\TTW_Mod_Files`). It is its own
  folder, so the plain New Vegas and its MO2 profile stay untouched.
  `fo4_laptop.json` names it as game `ttw`; the recorder runs it as New
  Vegas (`GAMES['ttw']`), and `source_case --game ttw` converts a Fallout 3
  case against `Fallout3.esm`.
- **Load order is file dates.** Neither `plugins.txt` nor `NVDLCList.txt`
  lists anything; the game loads every plugin in `Data` by modified time,
  and TTW's files carry dates in their order (FalloutNV.esm 1999-12-31
  through YUPTTW.esm 2000-01-17).
- **It needs TTW's NVSE plugins.** `TaleOfTwoWastelands.esm` checks for
  each at a new game and shows a "Missing/outdated dependency!" box
  (`TTW*MissingMessage`) that holds the start: xNVSE 6.3.5, JIP LN NVSE
  57.21, Johnny Guitar NVSE 5.01, lStewieAl's Tweaks 9.41, ShowOff xNVSE
  1.80, the ROOGNVSE plugin ([Nexus 77415](https://nexusmods.com/newvegas/mods/77415)),
  and the 4GB patch. The copy has, from the desktop's VNV modlist, xNVSE
  6.4.5 (`__Files Requiring Manual Install`; JohnnyGuitar 5.23 hangs at
  load on 6.4.2) and JIP 57.30, JohnnyGuitar 5.23, ShowOff 1.83 and Stewie
  Tweaks 9.81 (`mods\<mod>\nvse\plugins`), each with its default
  settings, and ROOGNVSE 3.3.3b (`ttw_nvse.dll` and `TTW.ini` in
  `Data\nvse\plugins`).
- **TTW needs two `Fallout.ini` values that plain New Vegas must not
  have**, and `source_record` writes the right pair before each launch
  (`INI_VALUES`, `apply_ini`). The INIs live in Documents (OneDrive's on
  the laptop) and both games share them:
  - `SCharGenQuest` under `[General]`: the quest a new game starts.
    `00102037` is New Vegas's opening (VCG00). `001FFFF8` is `TTWStart`,
    whose script shows the Capital/Mojave choice; no record starts it, so
    without this value TTW plays the New Vegas opening.
  - `bBackgroundLoadLipFiles` under `[BackgroundLoad]`: TTW's start script
    shows "Misconfigured INI settings detected!" (`TTWBadINIMessage`) while
    it is 0, where the start box should be.

  `Fallout.ini` gets both (keys missing from their section are added) and
  `FalloutPrefs.ini` the ones it already lists, since it overrides
  `Fallout.ini`. A read-only file stays read-only. TTW's guide also blanks
  `sIntroMovie`, which no script checks; it stays, because `newgame` presses
  Escape through the film. Source: TTW's guide via
  [rauls-trusty-toolbox#442](https://github.com/JorisJonkers-dev/rauls-trusty-toolbox/issues/442).
  The laptop's originals from before the first hand edit sit beside them
  as `*.before_ttw_lip`.
- **"Start in Capital Wasteland" plays Fallout 3's intro film.** TTW's CG00
  stage 0 runs `PlayBink "Fallout INTRO Vsk.bik" 1 1 0 1` and sets stage 5
  only after it. Unskipped, the film held the run for 204 s, longer than
  `cg00_birth`'s 120 s wait for stage 5. The TTW start steps
  (`case_menus._ttw_start`) tap Escape twice after the box closes, each
  only while CG00 is below stage 5, so a tap never reaches gameplay, where
  Escape would open the pause menu.
- **TTW opens New Vegas's menus in Fallout 3's birth and playpen.** Stage 40's
  `GetPlayerName` opens the name box, stage 60's `TTW_ShowGeneProjector` the
  race menu, whose DONE asks `sRSMConfirmDone` (Yes; the automatic answer's
  first-button press left the menu open), stage 70 the trait menu, and the
  playpen's book Fallout 3's SPECIALBookMenu (1060), which opens on its cover:
  button 0 turns to Strength before 2 raises and 4 exits. `fo3_opening` names
  them with the menu verbs (`name`, `appearance`, `traits only ttw`,
  `special`; [menu verbs](fo4_story_tests.md#menu-verbs)), which are nothing
  on Fallout 4 except `special`, the SPECIAL card the case spelled out before.
- <a id="greet-radius"></a>**A greeter's Dialogue package greets only a player
  inside its radius, so a case walks up to the greeter first.** The party's
  greets are Dialogue packages aimed at the player, and each one's radius is
  its PTDT Count:

  | Package | Radius | Runs while |
  |---|---|---|
  | `CG02ButchFindPlayer` | 150 | stages 16 and 20 done, 30 and 35 not |
  | `CG02DadGreetPlayerAboutPicture` | 200 | stage 70–79 |
  | `CG02BeatriceForceGreetPlayer` | 120 | stage ≥ 40 (after the party) |
  | `CG02JonasGreetPlayer` | 150 | stage 40–41 |

  Butch's greet (INFO 030A1E) needs only GetIsID Butch and
  GetIsCurrentPackage `CG02ButchFindPlayer`. Of three runs (11–13), he
  greeted in one. In the other two he sat in procedure 43
  (DIALOGUE_ACTIVATE) with nothing opening until stage 35 closed his window.
  The case then caught Dad's surprise and Beatrice's poem and failed on her
  topics; the two greets never collide. The player had been left by the Mrs.
  Palmer step on the next booth's table, 148.3–149.6 units away: the edge of
  150. From the aisle beside his booth (run 14), he greeted on the tick the
  package started. Dad's photo greet waited 120 s in run 14 with the player
  on the radroach, about 500 units off. A case leaves the player where its
  last step put them, not where a player goes to meet a greeter, so
  `cg02_butch` and `cg02_dad_after_radroach` now `walk` to the greeter
  first. In runs 16 and 17 both passed: Butch about 41 s after his case
  began, Dad in 8–11 s. Butch's walk waits for stage 16 (the gang seated).
  In run 15 it came earlier, and Wally and Paul pushed the player along the
  north wall (about 15 units/s) on their way to their seats, out of range.
- **The recorder turns the player for `look`.** `CG02PlayerPictureTriggerSCRIPT`
  sets PlayerReady only while the player's GetHeadingAngle to Jonas is within
  ±45°. The recorder used to skip `look`, so in run 16 the player stood in
  the trigger facing north and stage 90 never came. `look <ref> [x y z]` now
  turns the player to the ref's live position (as `shoot` aims), and in run
  17 the photo passed in 15 s, which ended CG02.
- **The recorder's line hook chains with Johnny Guitar.** The recorder
  used to replace 12 bytes at `0x61F184` in `RunResultScript`, which
  covered the call at `0x61F18B`. Johnny Guitar detours that call after
  plugin load, found a jump there and stopped the game on a "WriteRelCall:
  Cannot write detour" dialog. The recorder now detours only that call,
  on xNVSE's DeferredInit (after every plugin's own hooks), and goes on to
  whatever the call ran before. JIP's dialogue-topic event hook, if a
  script turns it on, jumps over the call and would stop line events.
- **Without JIP the game crashes** a minute in, on the loading screen: an
  access violation at `FalloutNV.exe+0x282307`, which reads a command's
  parameter table with a command index past the vanilla table. TTW's
  conditions call JIP functions (opcodes 0x277C and 0x27EC in 17 records
  of `TaleOfTwoWastelands.esm` and `YUPTTW.esm`); the
  [TTW FAQ](https://taleoftwowastelands.com/faq) names a missing JIP as the
  usual startup crash. The vendored `references\JIP-LN-NVSE` (57.30) also
  builds with VS 2022 (v143) once the four bare template declarations of
  `NiTMap`/`NiTPtrMap` members (`Ni_types.h`, `GameAPI.cpp`) become
  `template` explicit instantiations; build it in a scratch copy, since
  `references\` is shared.
- **A missing dependency's box opens where the start box should.** With
  JIP alone the game started in Doc Mitchell's house (TTW's new game always
  does), and Johnny Guitar's box opened. The recorder's automatic
  Down/Enter answer closed it after about 10 s; then New Vegas's own
  opening (VCG00) ran and CG00 stayed at stage 0. A TTW `newgame` now
  clicks "Start in Capital Wasteland (Recommended)" in TTW's start box
  (`TTWStartMessage`) by its text (`case_menus._ttw_start`), and a failed
  `click` lists the texts the menu does show, which is how the dependency
  box was found.
- **Some Fallout 3 records keep New Vegas's index.** TTW's Fallout3.esm
  injects part of its records into FalloutNV.esm's ID space: CG00 is
  `0001F388` and CG02 `00014E84`, while CG01, CG03 and CG04 are `06...`.
  The case driver (`case.cpp` `FormId`) tries the plugin's own index
  first, then each plugin loaded before it, so `{Fallout3.esm:01F388}`
  finds CG00 either way. Before that fix, the first case failed on its
  first stage wait with `no form {Fallout3.esm:01F388}`.
- **A condition on a ref split at the plugin's dot.** In
  `{Fallout3.esm:0300EF}.GetDistance ...`, `case.cpp` read everything before
  the first `.` as the ref, so `cg02_targets` failed with `no form
  {Fallout3`. The split now starts after the closing brace (run 14 passed
  it).
- <a id="speech-roll"></a>**Butch's speech line is a dice roll.** "If you keep
  messing with her…" (topic `CG03ButchChoiceSpeech`, INFO `01CDEC`) is a
  Fallout 3 speech challenge (INFO flag 0x80, DNAM Very Easy), which TTW keeps
  as is. The game rolls it against the player's Speech
  ([the chance](../commentary/record_convert_dialogue.md#fallout-speech-chance)):
  at about 15 Speech a 16-year-old wins roughly 27%; at 100 it always wins.
  In run 18 the roll was lost: the game said the `SpeechChallengeFailure` line
  `021495` in place of `01CDEC`, the challenge left the list, and the case
  waited for a choice no longer offered. Our Fallout 4 build rolls the same
  way (rerolled threshold globals). So `choose` now counts any line the game
  says for the pick (the `chose` line names it), and `cg03_butch` takes either
  outcome. A win's line ends the talk and sets 30. After a loss, `bye` takes
  the goodbye topic "I'll just be going now.", and Mr. Brotch's stage 40 sets
  30 (CG03's "player ignores Amata" entry), so the wait for 30 moved after
  him.
- <a id="ttw-reach"></a>**How far the TTW opening runs** (run 20,
  2026-12-03): all 30 cases of CG00 to CG03 pass, birth to leaving the
  G.O.A.T. classroom. Run 23 also passes CG04 up to the Overseer's office.
  Two fixes got it there: the Overseer case waits on his key, since the
  password is a note and GetItemCount never counts it; and an optional
  `choose ... || -` plus `bye` answers Officer Gomez, who greets the player
  at the atrium door only when he catches up in time. The rest of CG04 passes
  from checkpoints: the terminal from the office save (run 28,
  [terminal](#terminal)), then the control pod, Amata's goodbye and the exit
  to MQ01 from the terminal save (run 29). So the whole Fallout 3 opening
  now runs in TTW. Amata's goodbye at stage 144 is CG04AmataSayGoodbye, a
  Dialogue package with radius 150, so the case walks to her first
  ([greet radius](#greet-radius)). What CG03 needed:
  - **`[Leave]` is the GOODBYE topic.** Fallout 4's exit row has no source
    text, so `choose [Leave]` was skipped, Dad's talk never ended (no stage
    10) and every later talk landed in it (each listed Dad's topics).
    `source_case` now writes it as `bye`.
  - **A message button can carry quote marks.** The G.O.A.T.'s first box
    shows `"Yeah? Up yours too, buddy!"` with its quotes, which `answer`
    stripped before the lookup. Buttons are now found without quotes and
    clicked with the text as shown.
  - **The recorder read only a tile's first 63 characters,** so a longer
    button ("Loosen the bolts on some pipes…", 85) never matched.
    `TileText` reads up to the string's end.
  - Butch's [speech roll](#speech-roll), lost in runs 18 to 20.
- **Not the cause:** the game being GOG while TTW was built against a
  Steam install. TTW rebuilds the masters, and the six New Vegas masters
  hash the same on both stores; the exe is already large-address aware.
- One `GunNut` perk condition calls opcode 0x3807, in the block the
  [opcode base table](https://geckwiki.com/index.php/NVSE_Opcode_Base)
  reserves for TTW. No plugin here provides it, and the game starts
  without it.

## <a id="diff"></a>The diff

`tools/validate/source_diff.py` (new): two runs in the shared format, ours
and the original, per quest:

- **Order:** stages, objectives, lines begun and ended, packages per actor,
  menus, aligned as sequences; missing, extra and swapped events listed.
- **Relations:** each behavior rule as a query over both files (facing
  during a SayTo, idle across a line, sitter across a package change).
- **Places:** where an actor ends a package or sits, by marker or within a
  distance; not paths.
- **Not seconds:** time differences only beyond a set factor, since FO4
  and the old engines run at different speeds.
- Noise from the repeat pair and the source-bug and TTW notes are skipped.

Built so far: order (stages, lines begun per speaker, packages per actor)
and places; a stream only one run has is one line. Two recording limits it
allows for:

- **Stages set in one sample** have no order of their own in the original
  (its `done` lines list them by number), so ours decides it. VCG01's stage
  75 script sets 76, which sets 79: one frame there. Ours logs a stage when
  its script returns, so a stage set from inside another's script logs
  first. (VCG01 1 before 0 was not this: it was our poll running inside
  stage 0's script, now fixed, see below.)
- **Packages at the span's edges:** the package each actor ran as the span
  opened, and the first sample after it closed, count. Doc takes
  VCG01DocMitchellTravelToExit at stage 110 in the original, 1.3 s later
  in ours, between two of our samples.

First result, the original FNV opening (New to VCG01 110) against f3nv-0.23
(`--quest FalloutNV.esm:104C1C`): no package or place differences; VCG01's
stages equal except 1 before 0 (above); and:

- **Radios speak only in ours:** eight talking activators (NVCGRadioREF,
  RNVTARef, RadioBlackMountainTAREF, four more) each begin a line about
  every 5 s, 44 to 47 each in the span. The original begins none in the
  whole run. Its line hook is `TESTopicInfo::RunResult`, and these lines
  have result scripts (`showmessage NVCGHalfordRadio3`), so a radio the
  player can't hear seems not to speak there. Not yet checked with a radio
  in earshot. Fixed, not played: programs wait for a listener
  ([radio](fo4_radio.md#heard)).
- **Four psych-test answers ran their script twice in the original**
  (10559E, 1055A5, 105577, 105565): our driver's fault, not the game's.
  Each line's callers (recorder 5) showed both begins coming from
  `DialogMenu::DoClick` (`0x762756`), and the early end from
  `LoadNextScreen` called by `DoClick` (`0x76277A`), not by the menu's
  update (`0x762D6B`). Steps 56 to 59 accept the same five topics. While
  Doc says a line, the old topic list is still in memory, so the next
  `choose` clicked the topic just picked a second time, 110 ms later. That
  ran its script again and cut the line short. `choose` now clicks only
  while the list is shown (`DialogMenu` +0x28 `eDialogState` 2). Rerun:
  every line begins once and the four play 3 to 4 s, as in ours.
- Not covered yet: objectives, menus, relations; ours samples no player
  packages; no repeat, so nothing is filtered as noise.

Second run, the whole opening with the fixed driver (run 30, New to VCG01
110; `--quest` VCG00 `104C1C` and VCG01 `102037`) against the same
f3nv-0.23 trace:

- **Doc's lines and packages, and the psych test, match.**
- **VCG00 sets stages 5 and 90 extra in ours, and VCG01 stage 1 moves:**
  a real bug. VCG00 stage 0's script sets `bRunTimer`, plays the intro
  movie, then sets 90. Our quest poll ran while the movie played, saw stage
  0, and set 5 (`AgeRace`, `DisablePlayerControls`), a stage FNV never runs.
  FNV runs a result script whole. Fixed, not played: a quest's poll waits
  while one of its own stage fragments runs
  ([stage hold](fo4_pipeline.md#stage-hold)).
- **Radios** still speak only in ours. The trace predates the radio fix.
- **Player packages** appear only in the original. This is a trace limit:
  ours does not sample the player.

<a id="goodsprings-diff"></a>Third run, Goodsprings (recordings 22, 8 of 9
cases, and 23, 9 of 9; FO4 run 18, 7 of 7 from the psych test; `--quest`
VCG02 `10A214`). Both recordings give the findings below.
VCG02's stages and every speaker's lines match. Our package samples were
thin: `nearby` lines name a bystander's package, not the speaker's, so
Sunny had none. Ours now also samples the package a trace `line` names and
each package fragment run, and `--built` names the Dialogue packages' done
copies (ledger site `FNV PACK dialogue done`: Doc's EAACB3 is 105BD2's).
Then:

- **VCG02's geckos patrol in ours, sandbox in the original:** a real bug,
  fixed, not played. Their template's list starts with DefaultPatrolCasual,
  near a linked reference they don't have; New Vegas skips it
  ([linked-ref packages](fo4_pipeline.md#linked-ref-packages)).
- **Sunny's packages run in the same order.** The original's three `FF:`
  packages are what it makes from a Dialogue package; ours names the
  authored ones (105CC7, 10A21A, 10A218). Ours shows two short stops
  between steps (DefaultStayAtEditorLocation after her first talk,
  StayAtCurrentLocation between the sneak packages).
- **Places** differ by where each run happened to sample: Doc's sandbox
  549 units, Victor's patrol 1,662, settlers 300–660. Cheyenne "ended" her
  accompany in the saloon in the original only because her first run ended
  there (t 443–460 s); at the end both runs have her beside Sunny, about 90
  units apart.
- **Hellos:** Easy Pete said "Morning." in recording 22, nobody in 23, Joe
  Cobb a hello in ours. Which bystander greets depends on the route.
- **Far actors' packages only in ours** (Nightkin, the Hidden Valley
  knights, Boone, Manny Vargas): our package fragments run for actors
  anywhere, the recorder samples loaded actors only.
- **Radio 16B74C** begins and ends lines in the same instant in the
  original (its holding cell is not loaded) and plays in ours.
- Still sampled only in the original: packages of actors that never come
  near a speaker or a fight in ours (the Goodsprings settlers, bighorners,
  coyotes, the other wells' geckos).

### <a id="fights"></a>Fights

A fight is random (who a creature picks, where it stands, whether a swing
lands), so one run on each side proves little. `--ours` takes several of our
runs, and the original takes repeats as always. The report's `fights` table
gives each actor's counts as a range over each side's runs:

| Column | Original | Ours |
|---|---|---|
| landed, taken | `ev\|onhit` lines | `hit` lines |
| kills, died s | `ev\|ondeath` lines; seconds from the run's first hit or death | `death` lines |
| swings, HitFrames, shots | none (the recorder has no graph events) | `anim` lines: `attackStop`, `HitFrame`, `weaponFire` |

Shots matter for gunfights ([D7–D9](fo4_found_differences.md#d7): how often
and how well NPCs fire). The original side has no shot count yet. The
recorder would need a fire event: JIP LN NVSE's weapon-fire handler in New
Vegas and TTW. Until then, compare our shots per second with the original's
hits per second.

The recorder logs every hit. Our trace logs a hit only where the target's
script has an OnHit, so hits count only on targets that our runs record.
Deaths are logged on both sides for every scripted actor.

## <a id="later"></a>Later stages: the main quest past Goodsprings

Layer 2's route cases drive both games past the hand-written cases. VMQ01
(They Went That-a-Way), VMQ02 (Ring-a-Ding-Ding) and VMQTops in story order:

```bash
py -3.14 -m tools.live.fo4_quest_plan --game FalloutNV.esm --out temp/route_sweep/FalloutNV.esm/quest_plan.json
py -3.14 -m tools.live.fo4_stage_sweep temp/route_sweep/FalloutNV.esm/quest_plan.json --routes --chain --quest VMQ01 VMQ02 VMQTops --out temp/route_sweep/fnv_later
py -3.14 -m tools.live.source_case <load case> tests/story/fnv_goodsprings/02_vcg04.f4test temp/route_sweep/fnv_later --game falloutnv --out temp/source_cases/fnv_later.srcase
```

- **Saves for later starts.** Both games start from a checkpoint with the
  same `--from vcg04_leave_goodsprings`: the original's run from the save
  every converted case leaves ([source saves](#source-saves)), Fallout 4
  from its own `--checkpoints`.
- **What the converter does to a route case:** a `check <step> | note`
  loses its note; `choose A || B || -` picks any alternative's records;
  `coc`/`cow` keep the bare EditorID (neither takes a FormID); our mirror
  globals `TES4ObjShown_Q_N`/`TES4ObjDone_Q_N` become the source's
  `GetObjectiveDisplayed`/`GetObjectiveCompleted`; `answer [s] <label>`
  clicks the box's button by its text in New Vegas and TTW; `run setpqv
  FNV_<quest> <var> N` becomes `set <quest>.<var> to N`, and a `run set
  TES4QVar_…` (our mirror global) is skipped. Quest-variable
  mirrors (`TES4QVar_*`) have no source condition: the `unless` reads
  "unknown name" and runs its step.
- **Leaving Goodsprings shows VCG04Message.** VCG01 200 starts VCG04; its
  script shows the box once the player is in WastelandNV past Goodsprings'
  borders. Enter picks "Edit Name", whose rename shows the box again, so
  any harness that accepts boxes with Enter loops there (our Fallout 4 run
  sat 28 minutes behind it). `fnv_goodsprings/02_vcg04.f4test` leaves
  Goodsprings and answers "Finished - Travel Onward" in both games.
- **`answer` by Down presses was timing-dependent:** three Downs for button
  2 wrapped round to "Edit Name" when the first press already counted. New
  Vegas answers by clicking the button's text now.
- **New Vegas opens its level-up menu (1027) by itself.** Nothing answered
  it, so every step after VMQ01's XP ran behind it (recording 1: all of
  VMQ02's talks failed). The driver now works it as a player does, whatever
  step it holds: Right on the highlighted skill 20 times, Continue (on a
  level with no perk the skill page shows Done), Enter on the highlighted
  perk, Done; the held step starts over. VMQ01's XP gave three levels in a
  row. Fallout 4 opens ours only when the player asks, so its runner needs
  nothing.
- **Seated speakers:** Caesar on his throne (`sit` 3) never took
  `StartConversation`; `talk` now also presses Activate on the speaker every
  other try.
- **Route gaps, the same in both games:** Manny Vargas's VMQ01 50 line hangs
  off his REPCONN job or a speech check, which the route doesn't do first;
  Caesar's VMQ02 lines wait on quest variables; each falls back to
  `setstage`.

What the first whole-run diff (load → VCG04 → VMQ01 → VMQ02 → Tops) showed:

- **VMQNCRFail ran only in ours** (stages 2 and 5, so the NCR turns
  hostile). Cause: VMQ02 stage 100 is a "complete quest" stage, and our
  fragment called `CompleteAllObjectives()`, which marks unseen objectives
  25 and 30 complete; `VMQNCRFailSCRIPT` reads them. Fixed in
  `quest_fragments.py`
  ([why](../commentary/script_convert.md#complete-flag-ends-the-quest)).
- **Mr. House dies in both games.** The route's VMQ02 15 step is `kill` on
  him, and his `OnDeath` sets stage 15 and VMQHouseFail 1, identically in
  each. It is a route choice, not a conversion difference.
- **Radios speak 300+ lines each only in ours** and **actors patrol where
  the original sandboxes**: both are fixes already in the source and not
  yet built (programs wait for a listener; linked-ref packages).
- **Our trace logs a stage only when a converted script sets it.** Console
  `setstage` fallbacks show as "missing" in ours, and `--quest` spans
  shrink, so read a whole-run diff for route cases.
- Line differences for Benny, Caesar, Swank and the Tops dealers follow
  from route fallbacks that land at different moments.

## <a id="sharing"></a>Sharing the dataset

- A release asset per game and schema version (`source-timelines-fnv-1.zip`),
  with the schema, a README, the recorder's version and a short reader in
  Python. Our own data under CC0 or CC BY (to decide).
- What is in it: FormIDs, EditorIDs, numbers. What is not: anything from the
  game's files beyond those IDs.
- Who can use it: nv-rs and NVForever as a parity reference; TTW for
  checking its changes; mod authors for a quest's real event order; anyone
  documenting quest stages.
- The recorder itself (`fo4_runtime/source_test/`) can ship too, so others
  record their own runs in the same format.

## <a id="order"></a>Order and effort

Effort is agent working days.

| Step | What | Size |
|---|---|---|
| 1 | Run header, full first state, 100 ms positions, all loaded actors | **built 2026-12-02** ([schema 2](fo4_story_tests.md#recorder-schema-2)); FO3 still the player's cell |
| 2 | FNV events through the event manager; line begin/end and topics; objectives, variables, globals | **built 2026-12-02**, plus menus and message boxes answered; topics offered not yet (the dialogue menu's list layout) |
| 3 | Shared format: converter, offline names, schema; FO4 trace into it | **built 2026-12-02** (`tools/live/source_timeline.py`); no frame counter (`f`) yet |
| 4 | Case driver in the DLL; `--case` converter; queue `case`/`repeat`/`sex` | **built 2026-12-02** ([schema 3](fo4_story_tests.md#recorder-schema-3)); talk, topics, choose, line and bye proven on Easy Pete; `answer`, `save`/`load` not run yet; plain Fallout 3 (FOSE) drives `run`, `wait`, `ready` and `expect` from a `coc` at the menu (2026-12-12, [a question to the game itself](../commentary/record_convert_actors.md#fallout-starts-dead)), its talk steps untried |
| 5 | The diff, on FNV's opening (VCG00 to VCG01) against our build | **built 2026-12-02**: the opening recorded from New to VCG01 110 by `newgame`, `dismiss` and `click`; [first result](#diff); relations, objectives and menus not compared yet, no repeat yet |
| 6 | TTW on the test machine; CG00 to CG01 both ways | TTW **runs 2026-12-03**: CG00 to CG02 recorded ([how far](#ttw-reach)); the FOSE side of the comparison not yet |
| 7 | FO3 hooks, one event at a time, by need | M to L |
| 8 | Record every route; publish the first dataset | runs overnight; S to package |

Step 1 and 2 come before any wide recording, since recording before them is
what this plan exists to avoid.

## <a id="open"></a>Open questions

- Whether to keep screen recordings on the test machine (disk, and the
  laptop's speed during a run).
- The license for the shared data, and whether to publish it at all.
- Whether nv-rs's own `nv-trace` should write the same format, making it a
  third source for FNV ([nv-rs](fo4_test_layers_plan.md#nv-rs)).
