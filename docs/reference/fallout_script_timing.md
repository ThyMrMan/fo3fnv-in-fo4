# Script timing: Fallout 3 / New Vegas against Fallout 4 Papyrus

When FNV runs quest, object and effect scripts, what FO4's Papyrus offers
instead, and what our converted polls do. Our design is in
[performance.md#papyrus](../fork/performance.md#papyrus),
[fo4_timing_audit.md](../fork/fo4_timing_audit.md) and
[script_convert.md#poll-interval](../commentary/script_convert.md#poll-interval).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ GECK / CK wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240. `Fallout3.exe` 1.7.0.4 runs quest scripts the same way (0x785820,
fQuestScriptDelayTime 5.0) ✔, and its GameMode, MenuMode and
ScriptEffectUpdate blocks test the same things ([menu mode](#menu-mode)) ✔;
its other rows were not read in FO3.

## FNV

| Rule | Source | Mark |
|---|---|---|
| One runner every frame, **menus included**: enabled quests' scripts in list order, then object scripts of the loaded interior or each loaded exterior grid cell, then ◇ the player's. Its only gate is "script processing on" (ToggleScripts, 0x5ac740); the main loop calls it unconditionally (`main.cpp:9070` → 0x8705d0 → 0x86f670) | 0x455490 (`tes.cpp:9476–9518`) | ✔ |
| **Object GameMode every frame, only in loaded cells** (persistent refs elsewhere do not run ◇); package scripts from the low process | `RunScripts` 0x54c740; `lowprocess.cpp:2075` | ✔ / ◇ |
| **Quest scripts**: a countdown falls by the frame time; at 0 the script runs and the countdown is **increased by** the quest's delay (QUST DATA), or by **`fQuestScriptDelayTime:MAIN` 5.0** (INI, not a GMST) when 0 | `Script::Run` 0x5ac1e0 (`tesscript.cpp:651–683`) | ✔ |
| Default-delay quests start staggered; authored ones run on the first frame; SetQuestDelay changes only the next refill | `tesscript.cpp:3753–3787` | ✔ |
| GetSecondsPassed: a quest script with a running delay reads the time summed since its last run (Script+0x3C, added each frame by `Script::Run`); everything else reads the frame time, `TimeGlobal.secondsPassed` (0x11F6394 +0xC) | 0x59c430 (`tesconditionfunctions.cpp:250`) | ✔ |
| **Both clocks slow with the global time multiplier**: `secondsPassed` is the frame time times the multiplier (SetGlobalTimeMultiplier 0xaa4db0 rescales +0xC by new/old), and the quest countdown and GetSecondsPassed read it. Turbo sets it to **`fTurboTimeMultiplier` 0.35** (FNV only; FO3 has no such setting); `SetGlobalTimeMultiplier` sets it from script | `PlayerCharacter::Update` 0x93e860 (`blk_00920000_od.cpp:6365–6385`); `tesscriptfunctions.cpp:10374` | ✔ |
| **VATS kill-cam slow motion does not slow them**: it scales actor updates only (`VATS::GetModeTimeMultiplier` 0x9c8cc0 × `Actor` process update, `actor.h:438`), not `secondsPassed`. xNVSE multiplies the two itself for its own timers (`Hooks_Gameplay.cpp:961`). VATS targeting is a menu, so GameMode stops there | 0x9c8cc0; `vats_menu.xml` | ✔ (FO3 VATS not read) |
| ScriptEffectUpdate on each magic-target update (every frame for high-process actors ◇); its block test checks only that the effect is running, not menu mode (0x7a20a0 FO3). Actor process updates are skipped in menu mode (`main.cpp:8990`), so ◇ it does not run in a menu either | `scripteffect.cpp:5` | ✔ / ◇ |
| **Dialogue is a menu: GameMode blocks of quest, object and effect scripts all stop during a conversation; `MenuMode` and `MenuMode 1009` run instead** ([menu mode](#menu-mode)). Sleep and wait run the runner once per hour tick | [menu mode](#menu-mode); `sleepwaitmenu.cpp:499–508` | ✔ |

### <a id="menu-mode"></a>Menu mode: which blocks run in a menu

Every script type goes through the same block test: the runner reaches each
`Begin`, calls the block's handler from the block table, and skips the body
when it returns 0 (`ScriptRunner::ParseBlock` 0x5e1550,
`tesscriptrunmanager.cpp:85–122`) ✔. So the rule is per block, not per
script type: a quest, object or effect script's GameMode block stops in a
menu alike.

| Block | Runs when | FNV | FO3 |
|---|---|---|---|
| `GameMode` | not menu mode, and the black screen fader is not fully up (`FaderManager::HasFader(1)`: node set, alpha 1.0) | 0x5c42a0 (`tesscriptfunctions.cpp:1759`); fader flag 0x11DEA2D set in `main.cpp:8932` | 0x792f80 (fader flag 0x123c5ca) ✔ |
| `MenuMode` | any menu mode (same test as GameMode's first half) | 0x5c4240 → 0x59c380 id 0 | 0x799390 → 0x6f2d40 id 0 ✔ |
| `MenuMode <id>` | that menu is open (`Interface::IsMenuActive`), menu mode or not | 0x59c380 | 0x6f2d40 → 0x8fb950 ✔ |
| `ScriptEffectUpdate` | the effect is running (no menu test) | 0x5c4360 | 0x7a20a0 ✔ |

**Menu mode** is `InterfaceManager.currentMode != 1` (1 = GameMode), read
in FO3 at 0x8fb8b0 (`IM` 0x1239ca4 +0xC) ✔; FNV's `Interface::IsInMenuMode`
is 0x702360 (Xbox symbol) and its twin 0x7023a0 reads the same `+0xC != 1`
✔. A menu enters it when it pushes onto the menu stack: the first push sets
mode 3 (`PushMenuStackEntry` 0x714d90, `interfacemanager.cpp:7022–7068`) ✔,
and a menu pushes only when its XML `<stackingtype>` is 102 or 103 (also
6006/6007) (`Menu::SetTile` 0xa1dc70, `menu.cpp:436–441`) ✔. `&no_click_past;`
is 0x66 = 102 ▫ (constwiki entity list); `&does_not_stack;` is 0x1778.

- **DialogMenu (1009) is `&no_click_past;`** in both games
  (`menus/dialog/dialog_menu.xml` line 4) ✔ → menu mode → GameMode false.
- So are VATS, barter, container, computers (terminals), lockpick, hacking,
  pause, sleep-wait, level-up and message boxes ✔ (the XMLs in
  `export/FalloutNV.esm/misc/menus`).
- HUD, quick keys and the breath meter are `&does_not_stack;`: no menu mode
  ✔. The Pip-Boy menus have no `<stackingtype>`; the Pip-Boy pushes the
  stack itself (`PushMenuStackEntry(1)`/`(3)`, `interfacemanager.cpp:3185,
  5652`) ◇.

A quest script's countdown keeps falling during a menu, and a run that
falls due there executes with its GameMode block false and still refills
the delay (`Script::Run` 0x5ac1e0) ✔: a 5 s quest that comes due mid-talk
next runs GameMode up to 5 s after the talk.

Whether FNV honors a quest-script variable named `fQuestDelayTime`
(Oblivion's mechanism, which our converter maps) is unread ◇.

## FO4

Timers pause in menu mode and follow the time multiplier ▫; **dialogue is
not menu mode**, so timers keep firing during conversations ✔
([fo4_spikes.md](../fork/fo4_spikes.md)). `fExtraTaskletBudgetMS:Papyrus`
1.2, `fPostLoadUpdateTimeMS` 500, `iMaxStackDepth` 100 ✔ exe defaults; no
`fUpdateBudgetMS` (Skyrim's). A one-argument `StartTimer` works on
ObjectReference scripts (69 vanilla calls), against the wiki ✔.

## Ours

`poll_interval.update_interval` ✔: an authored quest delay (floored at 0.1),
else 5 s for FO4 quest scripts, 0.1 for GetSecondsPassed or moving scripts,
0.15 Say timers, 0.25 other timers, 0.5 the rest. `TES4SetDelay` sets the
delay and restarts the timer. GetSecondsPassed measures real time, a gap
over 2 s counting as one interval. Two holds, both in
`script_convert/assemble.py` ✔, both on one question a pass,
`TES4Polyfill.Busy()` ([below](#busy)):

- **Menu hold** (`_menu_hold`): every Fallout 4 poll whose MenuMode blocks
  do not poll re-arms and does nothing while `Busy()` is 1: `InMenuMode()`
  (Papyrus menu mode, or the SPECIAL, level-up or looks menu). This already
  matches FNV for every menu except dialogue, because FO4's dialogue is not
  menu mode.
- <a id="dialogue-hold"></a>**Dialogue hold** (`_dialogue_gate`): on
  Fallout 4 every poll the menu hold covers (quest, actor, object and
  effect alike) re-arms at its own interval and does nothing while
  `Busy()` is 2: `TES4Polyfill.PlayerTalks()`. `F3NV.dll` 21 answers that
  itself, except for a last line that outlives its scene. Then, or without
  the DLL, it reads `F3NV_State.Talker` (one `GetFormFromFile` and one
  property read) and returns at once outside a talk; during a talk
  `F3NV_State.StillTalking` keeps the `PlayerIsInDialogue()` answer (player
  scene, two `GetCurrentScene`, `_IsSpeaking`) for 0.1 s, so the expensive
  check runs at most 10 times a second however many polls ask; a new line
  (`Talked`) forces a fresh answer. An `Actor` or `Quest` poll that speaks
  or has a `MenuMode 1009` block still runs its 1009 bodies in the hold, and
  a speaking actor also tests its own `IsInDialogueWithPlayer()`. A script
  whose bare MenuMode polls (`_menu_gated`, split) is not held whole: its
  MenuMode bodies run as before and its GameMode bodies test
  `Busy() == 0`. The Skyrim target keeps the speakers-only
  gate on `PlayerIsInDialogue()`, which was narrowed after gating every poll
  with the full check starved the VM
  ([script_convert.md](../commentary/script_convert.md#the-dialogue-poll-gate)).
  FNV: 608 of 684 polls newly held (FO3: 446 of 531).

FNV build: 694 polling scripts (335 at 0.5 s, 188 at 0.1, 11 at 0.25, 206
quest scripts on `TES4_Delay`) ✔. Sources: GameMode FNV 663 / FO3 524,
ScriptEffectUpdate 22 / 8, MenuMode 46 / 14 ✔.

| Gap | Note |
|---|---|
| Fixed, not yet played: every poll now holds in a talk ([dialogue hold](#dialogue-hold)) | an object script's `MenuMode 1009` body would never run (only Actor/Quest ones do), but no game or DLC has one: the only such block, FNV's `Lucky38VictorElevatorScript`, is an actor's; a recent talker's bark within FO4's 16–22 s `IsInDialogueWithPlayer` linger stamps the speaker and holds polls for that line |
| Per-frame quests floored to 0.1 s: FNV CG00, VCG00, VCG01 (0.01), FO3 CG00–CG04 | the opening sequences ◇ unchecked by hand |
| GetSecondsPassed counts real time: Turbo (×0.35) does not slow our timers; FNV's did ✔ | VATS kill-cam slow motion did not slow FNV's either ✔, so only Turbo and `SetGlobalTimeMultiplier` differ |
| ScriptEffectUpdate every 0.5 s (0.1 if it reads the time) instead of every frame | 22 FNV, 8 FO3 blocks |
| SetQuestDelay restarts the countdown; default quests not staggered; no fixed run order | low |

### <a id="busy"></a>One answer for "is a menu open" and "does the player talk"

These two questions were at least a third of all Papyrus calls
([#325](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/325)). `F3NV.dll`
version 21 answers both in one native, `F3NV_Busy.Now()`, on the script's own
thread. Natives without F4SE's NoWait flag (or the engine's "callable from
tasklets") cost the script a frame each: `Utility.IsInMenuMode`,
`GetCurrentRealTime`, `GetCurrentScene`, `GetParentCell`, `Is3DLoaded` and
`Cell.IsAttached` do; `Game.GetFormFromFile`, `Game.GetPlayer`,
`UI.IsMenuOpen` and `F4SE.GetPluginVersion` do not ✔.

Papyrus calls to answer both questions, counted from the scripts (a stored
property read counts as one):

| A pass | Before | With the DLL |
|---|---|---|
| Outside menus and talks | 10 calls, 1 frame | 3 calls, 0 frames |
| In a menu | 2 calls, 1 frame | 3 calls, 0 frames |
| In a talk, answer kept (under 0.1 s old) | 12 calls, 2 frames | 3 calls, 0 frames |
| `SafeGameModeGate`, live reference | 3 or 4 calls, 2 or 3 frames | 3 calls, 0 frames |

A converted pass asks once (`Int TES4_Busy = TES4Polyfill.Busy()`), not
`InMenuMode()` then `PlayerTalks()`: those two, each on the DLL, would still be
6 calls. In the scripts staged from FNV this changes 521 held polls and 4 whose
MenuMode polls; in FO3, 496 and 9. `SafeGameModeGate` is asked by 429 and 452.

With an older `F3NV.dll`, or none, every question is answered in Papyrus as
before. `F4SE.GetPluginVersion("F3NV") >= 21` is the test, and it stands in
`TES4Polyfill` and `F3NV_State` only.

**What `Now()` answers.** 1 for an open menu plus 2 while the player talks;
from 4 up, only the scripts know whether the player talks (odd still means a
menu). Everything is a plain read of what the Papyrus native reads
(Fallout4.exe 1.11.240) ✔:

- Menu: `Main` (`0x32DD130`) +0x1D0, as `Utility.IsInMenuMode` (`0x118F700`),
  or UI's own `IsMenuOpen` (`0x1A80320`) on the four menus Fallout 4 does not
  count as menu mode.
- Talk: the player and the last line's speaker have the same current scene, or
  the talk is between two scenes (next section).
- Neither, but a speaker is still kept: the DLL cannot see everything
  `_IsSpeaking` does, nor a speaker kept in a save, so it returns a ticket and the
  scripts decide. Once they have forgotten the speaker they hand the ticket
  back (`Quiet`), and `Now()` answers 0 until the next line (`Talk`, from
  `F3NV_State.Talked`). A line begun meanwhile has a newer ticket, so a late
  `Quiet` cannot silence it.

<a id="between-scenes"></a>**Between two scenes of a talk**
([#48](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/48)). Our talk is a
greeting scene, then the choices' scene, and for about 0.1 s neither runs. The
Papyrus check asked in that time found no shared scene and no line, took the
talk for over and forgot the speaker, so nothing held the scripts for the rest of
the talk (about 1 talk in 4). In the log of one: the greeting's scene ends at
790.562 s, the next begins at 790.678 s, and `dialogue gate|cleared` is written
at 790.678 s.

The engine marks this time itself ✔. A line whose end starts another scene, both
with player dialogue, sets `bLeaveMenuOpen` in `MenuTopicManager` (`0x30E6E50`,
+0x52; set at `0x69FAE5`) while the first scene is still current. The new
scene's first update makes it current, then clears the flag (`0x6367A1`). So the old scene, the
flag and the new scene follow each other without a hole. `PlayerIsInDialogue`
asks the DLL for it before it may forget the speaker. No timer is involved, so
the hold after a goodbye is no longer than before. Without the DLL the hole
stays: Papyrus cannot read the flag.

## Summary for the run session

1. **Scripts held through conversations** (fixed, not yet played). FO3 and
   FNV skip every GameMode block, of quest, object and effect scripts alike,
   while the dialogue menu is open ✔; ours now hold every poll on the cheap
   `Busy()` test ([dialogue hold](#dialogue-hold)). If a stage, `MoveTo`
   or fight still lands mid-dialogue, check the trace for `held: dialogue`.
2. **The opening quests (CG00 etc.) ran every frame in FNV**; ours at 0.1 s.
3. **Turbo slows FNV's script clocks (×0.35), not ours** ✔. VATS slow
   motion slowed neither. Low priority.
4. Effect-script updates run at 0.5 s, not every frame.
