# AI packages: Fallout 3 / New Vegas against Fallout 4

How each engine picks an actor's package, when it picks again, what the
package flags do, how a package ends, and what interrupts it. Each rule has
its source and what our converter does (`fo4_import/spike/packages.py`
unless named).

**Marks.** ✔ read in code or data. ◇ inferred (a name, the wiki, the Skyrim
model, partial reading). Addresses as in
[fallout_melee_combat.md](fallout_melee_combat.md): `FalloutNV.exe`
1.4.0.525 (`references/fnv_decomp/src/`; `lp` = `fallout/ai/lowprocess.cpp`,
`hp` = `fallout/ai/highprocess.cpp`, `pl` = `fallout_shared/packagelist.cpp`),
`Fallout4.exe` 1.11.240, `CreationKit.exe` 1.11.246. FO3's PACK layout
(`wbDefinitionsFO3.pas`) and every package setting match FNV's.
`Fallout3.exe` 1.7.0.4 runs the same re-pick (0x85d8a0: 20 s timer, hour
change, forced), low-process hold rules (0x87c580: Must Complete, Must
Reach Location, Continue If PC Near) and pick (0x650490: first valid, the
hour window, **nothing valid keeps the current package**) ✔; its DONE step
is **53** (table 0x11146a8), FNV's 54 ✔. Middle-high (0x885d10) and
middle-low (0x896d40) processes re-pick only when forced, with no package,
or on the whole-hour change; middle-high refuses while dead, in combat or
mid-sit, and a Sleep pick redresses the NPC. The low process (0x87c580)
re-picks on every low update outside combat ✔.

**Decomp names that mislead** (PKDT flags at TESPackage+0x1C, Xbox names by
`tools.disasm.fnv_names`) ✔: `IsMustReachLocation` tests 0x400 (Once Per
Day), `IsMustComplete` tests 0x800 (runtime "created"), `UsesPackageAnimation`
tests 0x4000 (runtime script package), `IsFlag10000Set` tests 0x8000 (never
to run). `LowProcess::CanProcessActor` is `CheckforNewPackage` (0x90a1a0),
`SelectNextPackage` is `SetCurrentPackageFromSchedule` (0x907700),
`PackageList::GetPackageForActor` is `FindCurrentPackage` (0x67e780),
`CanRunPackage` is `ShouldUseCombatControllerForPackage` (0x9078d0).

## Fallout 3 and New Vegas

### When the package is picked

| Rule | Source | Mark |
|---|---|---|
| A high-process actor re-picks when forced, with no stable package, when the integer game hour changes, or every **20 s** of real time: a literal, not a setting (the decomp names the field `m_fAnimationBlendValue`). The GECK wiki's "about 10 s" is wrong for FNV. | `HighProcess::CheckforNewPackage` 0x8da670 (`hp:788–835`) | ✔ |
| Not while an interrupt package runs (unless forced), nor while dead or in another life state outside 0, 4, 9. | `hp:790, 801` | ✔ |
| A script package (`AddScriptPackage`, runtime flag 0x4000) starts without a test of its conditions or schedule (FO3 0x78e940, FNV 0x5cc4f0) and blocks re-picking until it reaches its DONE step while the actor is in the high process; a forced check does not drop it. In the low process (unloaded) it blocks only with Must Complete (0x4) or Must Reach Location (0x2). Past DONE it is held only with Must Complete and a duration, until that is over; then the own list is picked from, and with nothing valid there it stays. | `hp:814–817`, `lp:471–662` | ✔ |
| A middle-low actor re-picks when forced, with no package, or on the game-hour change; a low-process actor on each low update, unless dead or in combat. | 0x92cfd0, `lp:103, 481` | ✔ |
| `EvaluatePackage` sets a flag for the next update; the immediate form resets the process and forces a check. A package with no duration re-picks when it completes. | `Actor::EvaluatePackage` 0x8a6ce0 (`actor.cpp:70503`), `lp:444–453` | ✔ |

### Which package

`FindCurrentPackage` 0x67e780 (`pl:56–159`) ✔.

| Rule | Mark |
|---|---|
| The base form's package list, top to bottom; the **first valid** wins. | ✔ |
| A Once Per Day package is skipped if the actor has done it today. | ✔ |
| Schedule (PSDT): Month −1, Date 0, DayOfWeek −1, Time −1 mean any. Otherwise the hour must lie in [start, start + duration) (`IsHourInRange`, `pl:319`), and a window across midnight also accepts the previous day. **Duration 0 is valid only during its start hour.** | ✔ |
| Conditions run on the actor, with the PTDT target as the target (`pl:123`). A package with no procedure is re-resolved against the linked reference (`pl:133`). | ✔ |
| **Nothing valid: the current package is kept** (`pl:158`). There is no default package list. | ✔ |
| A package missing its target or location logs "not a valid package" and becomes type 6 at load (`package.cpp:2681`). | ✔ |

### The flags

`CheckforNewPackage` (`lp:471–662`) ✔ unless marked. Fallout3.esm/FalloutNV.esm
counts from the exports.

| Flag | What it does | FO3 / FNV packages |
|---|---|---|
| Must Complete 0x4 | Without a duration: the package is held until DONE, and a forced check is cancelled. With a duration: held until start + duration (from its start when Time is Any). Eat, Sleep, Wander and Sandbox with a duration are always held by time. | 337 / 964 |
| Must Reach Location 0x2 | Held until the actor is at the location or DONE; out of combat only. | 288 / 1,050 |
| Continue If PC Near 0x200 | If the new pick differs, is not an interrupt, and the player is in the actor's cell, the old package stays (`lp:592–601`). | 89 / 364 |
| Once Per Day 0x400 | Records the game hour at DONE. | |
| Always Run 0x2000 | Sets the actor's run flag (`hp:36823`); a low-process patrol runs (`lp:1276`). | |
| Pretend In Combat 0x2000000, Continue During Combat 0x4000000 | Start a combat controller under the package, for types 0, 1, 6, 7, 13, 14, 17 only (Continue only when alerted) (`lp:2083–2120`). | |
| No Combat Alert 0x8000000 | Sets the detection threshold fSneakNoticedMin (−20) to 0, so only real detection starts combat (`hp:2105`). | |
| Lock/Unlock doors 0x8–0x100 | At start, end or location (`lp:1987, 2025`). | |
| Bit 20 | Head-Tracking Off (xEdit); FNV has no Ignore Combat. | |

### Start and end

| Rule | Mark |
|---|---|
| Each type runs a fixed list of steps ending in DONE (step 54; table at 0x11A3FF0; type → procedure in `ComputePackageFlags`, `package.cpp:2426`). A finished package stays current, parked on DONE, until a re-pick. | ✔ |
| OnBegin, OnEnd, OnChange each run their result script, play their idle (INAM) and say their topic (TNAM) in the high process (`hp:948, 1110, 1134`); in the low process, script and topic only (`lp:2069–2150`). | ✔ |
| On a switch the old package's OnChange runs and an actor OnPackageChange event fires; the new one's OnPackageStart is queued (`pl:142–149`). OnEnd runs once, when the step reaches DONE (`lp:1870, 408`). | ✔ code; ◇ the event masks |

### Procedures

Steps ✔ (exe table); what each step does ◇. Settings equal in FO3 and FNV.

| Type | Steps | Settings |
|---|---|---|
| Find (0) | travel → activate, or travel → acquire, by target type | |
| Follow (1) | follow; with a second location: travel → wait for the target → follow | fFollowSpaceBetweenFollowers 100 |
| Escort (2) | find → activate → wait → escort (an actor), else acquire → escort | wait distance: indoors fAIEscortWaitDistanceInterior 512; outdoors PTDT distance (200 if ≤ 0) × fAIEscortWaitDistanceExterior 2; hysteresis 50 (`lp:373`) ✔ |
| Eat (3), Sleep (4) | travel → eat/sleep → wander | |
| Wander (5) | travel → wander | fAIMaxWanderTime 100 |
| Travel (6) | travel → DONE | |
| Accompany (7) | activate → accompany | |
| UseItemAt (8) | acquire → travel → use | |
| Ambush (9) | travel → wait in ambush | fAmbushOverRideRadiusforPlayerDetection 1000 |
| FleeNotCombat (10) | flee | fFleeDistance 2000 / 300 indoors; done at 2500 / 600 |
| Sandbox (12) | travel → sandbox | fSandboxDurationBase 10; search radius 6000; meals 6–9, 11–14, 17–20; sleep from 19–1 for 6–10 h; rescan every 3–6 s |
| Patrol (13) | patrol | |
| Guard (14) | guard | fGuardPackageAttackRadiusMult 0.25, iGuardWarnings 2 |
| Dialogue (15) | travel → activate → wait → end speaking ([dialogue start](fallout_dialogue_start.md#force-greet-a-dialogue-package)) | |
| UseWeapon (16) | acquire → travel → fire | fAIUseWeaponDistance 5000 |

### Interrupts and unloaded actors

| Rule | Mark |
|---|---|
| Interrupt package types: 18 Combat, 19 CombatLow, 20 Activate, 21 Alarm, 22 Flee, 23 Trespass, 24 Spectator, 25 ReactToDead, 27 DoNothing, 28 In-game dialogue, 29 Surface, 31 AvoidRadiation, 32–36 reactions and warnings (`IsInterruptPackage` 0x678610). While one runs the list is not re-picked. | ✔ |
| The stable package and its step are saved in ExtraPackage (`lp:5554, 5669`); after the interrupt the next check resumes from there. | ✔ save; ◇ resume |
| A low-process patrol turns elapsed game hours into real seconds (× 3600 / timescale, `lp:2153`) and moves point to point at movement speed, teleporting when neither cell is loaded or the player rests (`lp:1239–1316`). Other procedures likely do the same. | ✔ patrol; ◇ others |

## Fallout 4

### When the package is picked

| Rule | Source | Mark |
|---|---|---|
| A high-process actor re-picks when forced, with no package, when the game hour changes, or every **fEvaluatePackageTimer 15 (15)** s (its only reader is 0xd1b431). | 0xd1b260 | ✔ |
| Only in life states 0, 3, 7 (◇ alive, unconscious, essential-down). | 0xd1b260 | ✔ |
| Middle-high actors take 0xd43390; low and middle-low actors re-pick only when forced, with no package, or on the game-hour change. | dispatcher at 0xcefe90 | ✔ |
| The procedure tree is re-checked every **fEvaluateProcedureTimer 0.5 (3.0)** s. | 0xcf7c3b–0xcf7e92 | ✔ |
| Papyrus `EvaluatePackage` and console `evp` both reach `Actor::EvaluatePackage` 0xc695d0. | | ✔ |

### Which package

| Rule | Mark |
|---|---|
| In a state with an override list, its first valid package: Spectator (SPOR), Observe Dead Body (OCOR), Guard Warn (GWOR), **Combat (ECOR)**, Follower Command (FCPL), on the NPC or a quest alias. PKDT byte 5 says which list a package serves. Fallout4.esm: 164 combat-override packages, 1,339 NPCs with ECOR. | ✔ records; ◇ order |
| Quest alias packages (2,939 ALPC), by quest priority; then the actor's own list (PKID), first valid wins. | ◇ (Skyrim model) |
| **Nothing valid: the Default Package List (DPLT), then the running package.** 1,874 NPCs set one, 1,685 of them `DefaultMasterPackageList` 00022B33: EMSystemLinkToSleepWithAmbushPackage, DMPTargetPracticePackage, EMSystemLinkToSleepPackage, **DefaultMasterPackage** 00042A1C, whose template is a Stacked tree of Sit, Sandbox, Patrol and Follow, each gated on the linked reference. The package itself has no condition, so it always wins and the running one is never kept. | ✔ |
| Schedule (PSDT, with minutes) and conditions; only 252 of 3,720 packages set an hour. The hour must lie in [start, start + duration), so a set hour with **duration 0 never runs** (0x75e770). | ✔ |

### The flags

xEdit `wbPackageFlags` (`wbDefinitionsCommon.pas:8349`) and Fallout4.esm
counts over 3,720 packages ✔.

| Bit | FO4 flag | Count | FNV's bit there |
|---|---|---|---|
| 1 | — (still tested at 0xcf6b40, but both outcomes re-pick: **no effect**) | — | Must Reach Location |
| 2 | Must Complete | 28 | Must Complete |
| 3–5 | Maintain Speed At Goal, Treat As Player Follower, — | 21, 15 | Lock doors |
| 9 | Continue If PC Near (honored: 0xcf69ba puts the old package back while the player is in the cell) | **0** | Continue If PC Near |
| 10 | Once Per Day | 28 | Once Per Day |
| 12 | Skip Load Into Furniture | 246 | Skip Fallout Behavior |
| 13 | Preferred Speed (PKDT byte 6: 0 walk, 1 jog, 2 run, 3 fast walk) | 1,261 | Always Run |
| 20 | Ignore Combat | 325 | Head-Tracking Off |
| 23 | Weapon Drawn | 754 | Weapon Drawn |
| 25, 26 | — | — | Pretend In Combat, Continue During Combat |
| 27 | No Combat Alert | 225 | No Combat Alert |

The interrupt flags (u16 at PKDT byte 8) hold FNV's eight behavior flags bit
for bit (0x1 Hellos … 0x80 Idle chatter), plus 0x200 World interactions and
0x400 Off for important scene ✔. A tree branch can override flags, interrupt
flags and speed (PFO2) ✔.

### The procedure tree, start and end

| Rule | Mark |
|---|---|
| A PACK names a template (PKCU) whose tree of Sequence, Stacked, Random and Simultaneous nodes runs procedures. Sequence, Stacked and Random run one child at a time (their exec states derive from `BGSProcedureTreeOneChildExecState`); Simultaneous runs all. | ✔ classes; ◇ child order |
| A Procedure with **Success Completes Package** (FNAM bit 0) ends the package. Travel, Patrol, UseIdleMarker, Activate, UseWeapon, FollowTo complete; **Sandbox and HoldPosition never do**. | ✔ data; ◇ flow |
| A finished package stays current, parked on the Done procedure (0x37), and **picking it again does nothing** (0xcf4810 returns at once when the pick is the running package), as in FNV. It runs again only after another package came between; a ForceGreet greets again because its own talk is one. | ✔ |
| Package fragments: OnBegin, OnEnd (normal end only), OnChange (preempted or ended); each may play an idle and say a topic (POBA/POEA/POCA with INAM/PDTO). | ✔ layout; ◇ wiki semantics |
| Template use in Fallout4.esm: Travel 1,383, Sandbox 505, Sit 419, ForceGreet 217, Patrol 148, HoldPosition 128. | ✔ |
| Sandbox: fSandboxDurationBase **0.1 (0.02)**, fSandBoxRadiusHysteresis 250. ForceGreet: fAIForceGreetingTimer 3. | ✔ |

### Interrupts and unloaded actors

| Rule | Mark |
|---|---|
| In combat the ECOR list replaces packages; Ignore Combat keeps the actor out of combat. Only HoldPosition keeps an override actor fighting ([combat-patrol](../fork/fo4_pipeline.md#combat-patrol)). | ✔ records; ◇ flow |
| A scene's package outranks the actor's own while its phase runs; "Off for important scene" lets packages refuse barks. | ◇ |
| Low-process actors re-pick only on the game-hour change (code above); `LowProcess::SetMobileObjectState` places them at the package location for Find, Follow, Eat, Sleep, Wander and Travel (`lowprocess.cpp:713–792`) ✔, its callers ◇ ([offscreen](fallout_offscreen_ai.md)). | ✔ |

## Side by side, and what we convert

| Rule | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Package shape | One type with fixed steps | A template instance | A copy of a vanilla instance of the matching template (`PLANS`, `INSTANCES`): Wander and Sandbox → Sandbox, Guard/Ambush → a stay, Dialogue → ForceGreet ([greet_template](../fork/fo4_pipeline.md#greet-trigger)), Find/Follow/Escort → authored templates (`acquire.py`) |
| Re-pick timer | 20 s, hour change | 15 s, hour change | Engine's |
| Order | Own list, first valid | Overrides, aliases, own list | PKID in FNV order (`records` clone edit); `AddScriptPackage` → [script packages](../fork/fo4_pipeline.md#script-package-done), over once done |
| **None valid** | **Keep the current package** | **DPLT: DefaultMasterPackage** | Kept, by a DPLT of the actor's own whose last package fails while one of its packages runs ([package-fallback](../fork/fo4_pipeline.md#package-fallback)); an actor with an always-valid package keeps the stand-in's. 1,874 of 3,015 Fallout4.esm NPCs carry one (1,685 `DefaultMasterPackageList`), no RACE does, and the exe has a "Default Pack List" default object ✔. The picker (0xc57a20) tries the override, the own list, then DPLT or the default object (getter 0x654f80), then **keeps the current package**, then alias override lists ✔ |
| Schedule | Hour window; duration 0 = that hour only | PSDT with minutes; duration 0 never | `schedule()`: Month + 1, minute −1, duration × 60, and 60 for a set hour with none |
| Must Complete | Held until DONE or the duration ends | Bit 2; one with an end idle is never let go ([end-idle hold](../fork/fo4_pipeline.md#end-idle-hold)) | Copied (`SHARED_FLAGS` 0x4) |
| **Must Reach Location** | Held until there (1,050 FNV packages) | No effect | Must Complete on Travel copies with no duration ([package-holds](../fork/fo4_pipeline.md#package-holds)); else dropped |
| **Continue If PC Near** | Old package stays while the player is in the cell (364) | Bit 9, works alike, unused by vanilla | Copied; ResetAI gets out of it ([reset](../fork/fo4_pipeline.md#reset-ai)) |
| Once Per Day | Recorded at DONE | Bit 10 | Copied, unless a quest test gates it (`day_marked`) |
| Always Run | Run flag | Preferred speed | Speed byte Run (`_pkdt`) |
| Behavior flags | Behavior word when Skip Fallout Behavior (0x1000) is set | Interrupt flags | Copied bit for bit under 0x1000; Aggro Radius cleared under No Warn/Attack |
| Continue During Combat | Combat controller under the package | ECOR override | Guards (and cowardly Patrols) get a HoldPosition/Patrol override copy ([combat-override](../fork/fo4_pipeline.md#combat-override)) |
| No Combat Alert | Noticed threshold → 0 | Bit 27 | Copied |
| OnBegin/OnEnd/OnChange | Script, idle, topic | Fragments, idle, topic | `_fragments`, `EVENT_IDLES` |

## Summary for the run session

1. **Fallback matched** (2026-12-13): an actor with none of its packages
   valid keeps the last one, by a Default Package List of its own.
2. **Duration-0 schedules matched**: FO4 would never run them, so they get
   the hour FNV gives them.
3. **Must Reach Location** has no effect in FO4; Travel copies without a
   duration are held by Must Complete instead, the rest can still be
   re-picked mid-walk. **Continue If PC Near** works and is copied.
4. **A finished package does not re-run** on the timer in either game.
5. **Procedure tree timer 0.5 s, package timer 15 s** (FNV 20 s): no lever
   needed.
