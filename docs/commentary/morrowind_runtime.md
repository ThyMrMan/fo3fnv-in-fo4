# Morrowind runtime

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes_runtime/morrowind/`, `external/openmw/`, `tools/generators/vendor_openmw.py`

MorrowindRuntime: its own source folder and its own DLL, beside the other
runtimes under `fo4_runtime/`, shipping in the same `TESRuntime.zip`. Journal
stage text, which used to live here, works on every quest and moved to
TESRuntime: tes_runtime_journal.md.

Morrowind's dialogue, topics and journal run natively in Skyrim by porting
OpenMW's own dialogue engine and MWScript VM into an SKSE plugin, rather than
reshaping TES3 dialogue into TES5 DIAL/INFO records.

## <a id="activation"></a>Activation: which NPCs get this menu

**Code:** `tes_runtime/morrowind/plugin/activation.cpp`,
`tes5_import/dialogue/morrowind_sidecar.py`

Routing is **one bit test on the FormID's load-order index byte**, the rule
this project already uses everywhere (`project_master_index_routing`). At load
the DLL asks the engine for each converted plugin's current
index and sets that bit; a plugin the user has not installed
never sets one.

```
idx = formId >> 24
if !mwPluginMask.test(idx):              return false   # vanilla, untouched
if !speakers.count(formId & 0xFFFFFF):   return false   # a mute Morrowind actor
OpenMorrowindDialogue(formId);           return true
```

The first test rejects every vanilla Skyrim NPC — and every Oblivion-converted
one — before any map is touched, which is what keeps the hook off the hot path
for content this runtime has nothing to do with. 🛑 Never route by EditorID or
file name (`feedback_never_classify_by_filename`).

### <a id="the-menu-must-render-itself"></a>🛑 A menu DRAWS ITSELF: vtable slot 6

First in-game result: the menu registered, `LoadMovie` returned a non-null
`GFxMovieView*`, `showmenu MorrowindDialogueMenu` took mouse focus away from the
game world — **and nothing appeared on screen.**

The engine renders no menu on its owner's behalf. `IMenu::Render` is **vtable
slot 6**, and our vtable filled slots 6–15 with a no-op, so the movie was
loaded, on the stack, holding focus, and never drawn. `MessageBoxMenu::Render`
(`0x539ac0` on 1.6.659, stable id **33632**) is the whole of it:

```asm
mov  rcx, [rcx + 0x10]      ; this->view
test rcx, rcx
je   done
mov  rax, [rcx]
jmp  qword ptr [rax + 0x130]   ; GFxMovieView::Render
```

So `GFxMovieView::Render` is at vtable byte offset **`0x130`**, and a menu that
does not make this call is invisible by construction. SKSE's `CustomMenu`
overrides `Render()` for exactly this reason; the vtable-by-hand approach has to
supply it explicitly.

## <a id="result-scripts"></a>Result scripts run on OpenMW's own compiler

**Code:** `plugin/script_runner.cpp`, `plugin/script_context.cpp`,
`plugin/dialogue_state.cpp`, `plugin/script_test.cpp`

`RunResultScript` is `DialogueManager::executeScript`: the vendored scanner,
`ScriptParser` and interpreter, with `Compiler::registerExtensions` used WHOLE
so every command parses. What a command DOES is the port's progress:

| Kind | How |
|---|---|
| Real | journal, topics, `Choice`, `Goodbye`, disposition, reputation, faction reactions, the player's factions and crime level, `AddItem`/`RemoveItem`/`GetItemCount`, `StartScript`/`StopScript`/`ScriptRunning` |
| Deliberate no-op | `ShowMap`, `FadeIn/Out/To`, `ClearInfoActor` |
| Stub | pops exactly the arguments its signature pushes (letters `Sclsf` before `/`, plus one for an explicit reference, plus the optional count on segment 3), returns zero, logs its name once |

The extension table keeps its opcodes private, so each stub's opcode is
recovered by asking the table to GENERATE the command and reading the word.

<a id="the-context"></a>`DialogueContext` is the `Interpreter::Context` both the
scripts and `fixDefinesDialog` (`%name`, `%PCName`) run under.
<a id="dialogue-state"></a>`DialogueState` is what scripts write and the filter
reads: journal, disposition, globals, locals by owner, the player's factions.

### <a id="one-queued-tick"></a>At most one tick is queued

The tick thread posts only while no posted tick is waiting. Alt-tabbing stops
the task pump, and an unconditional post queued 30 ticks a second that all ran
at once on return.

### <a id="the-tick-sleeps-whole-milliseconds"></a>🛑 The tick thread sleeps in WHOLE milliseconds

The thread used to wait with `sleep_for(duration<float>(1/30))`. MSVC's
`_To_absolute_time` builds the deadline as `decltype(now + rel)`, and
`nanoseconds + duration<float>` is `duration<float, nano>`: a float count of
nanoseconds since boot. At 2^49 ns (about 156 hours of uptime, which Windows
Fast Startup does not reset) a float's step is 67 ms, so `now + 33 ms` rounds
back to `now` and the sleep returns at once. Computed with the STL's own
types: 33.5 ms at 150 h, 0 ms at 157 h and every uptime after.

The spinning thread then re-posted the next tick the moment the running one
cleared `g_queued`, and SKSE drains a task posted mid-drain in the same sweep.
The frame ended only when Windows happened to deschedule the thread. Frame time
became one tick's cost times the ticks that slipped in:

| State | Tick cost | Reported |
|---|---|---|
| A pausing menu, the console, chargen | a few µs (the tick is gated) | 60 fps |
| Oblivion only, nothing staged | small | 30-50 fps, erratic |
| Morrowind, Tribunal, Bloodmoon | the sweep, 40 carried polls, 7 globals | 1-3 fps |

It was never the tick's own work. A headless bench over the real three
sidecars (10,640 placements, the same 7 globals) measured 0.03 ms a tick with
the engine stubbed and no C++ throws, and every engine call in it is a list walk
or a hash lookup (`GetFormFromFile` 1.6.1170 `0xa0c7e0`, `GetItemCount`
`0xa3e420`). The float sleep shipped in 0.658; a heavier 0.664 tick only made
each spin cost more. Every spun tick also advanced the runtime clock 1/30 s, so
Morrowind timers ran fast while it lasted.

`kTickSleep` is `milliseconds(33)`, which holds at every uptime. The shared
main-thread timer (`common/engine.cpp` `StartMainThreadTick`) sleeps in
milliseconds too.

### <a id="move-and-rotate-are-rates"></a>`Move` and `Rotate` are RATES, and that set the tick rate

**Code:** `plugin/script_ops_move.cpp`, `plugin/object_tick.cpp`

OpenMW multiplies both by the frame duration (`transformationextensions.cpp`,
`OpMove` / `OpRotate`), so `rotate z -110` means **110 degrees per second** and
the authoring convention is to call it every frame from a `GameMode` block. The
runtime ticks at a fixed rate instead of per frame, so the factor here is
`TickDelta()` — authored motion then plays at its authored speed whatever the
frame rate.

🛑 **That is why the tick left 15 Hz.** `object_tick.h` already carried the
warning: at 15 Hz a rate command runs at half its authored speed unless it is
delta-scaled, and both are now scaled and the rate is 30 Hz. Measured over both
corpora — 326 `move`/`moveworld` sites and 86 `rotate`/`rotateworld` sites.

`MoveWorld` and `Move` differ properly: the world form adds along a world axis,
the plain form along the object's own, which is what `abMatchRotation` and a
rotated offset give. `RotateWorld` and `Rotate` are the SAME call here, because
Skyrim's `TranslateTo` takes Euler degrees with no world-composed form. They agree
on any single axis; of the 17 scripts that rotate anything, **2** turn more than
one (`TR_m1_lud_cogspinner`, `TR_m7_HH_Alvynu_7_ShipSink_sc`) and are the only
places the approximation can show.

🛑 **Each step is a `TranslateTo` glide, never `SetPosition`/`SetAngle`.**
Those two reload the reference's 3D, which fades back in; called every tick,
the object never finishes fading and reads as nearly invisible (Arktwend's
`ex_de_constr_06` intro door). `game_calls_move.cpp:GlideTo` instead aims
`TranslateTo` (id 56237, `0x9d1f70` on 1.6.659) at the tick's goal with
speed = distance / `TickDelta()`, so it arrives as the next tick starts —
confirmed smooth in-game. Details that matter:

- The goal CHAINS from the previous goal while calls come every tick, and
  same-tick calls add into it, so a two-axis rotate is one glide, not the last
  axis alone. `Position` drops the chain; `SetPos`/`SetAngle` join it (below).
- A rotation cannot finish before the position does, so a pure rotate adds a
  0.01-unit Z nudge (alternating up/down) to give the glide a duration.
- Target angles are taken the short way from the current ones, since the
  reference stores normalized radians.

The absolute setters (`SetPos`, `SetAngle`, `Position`, `PositionCell`) stay
on the instant natives — they are single teleports — with one exception:
`SetPos`/`SetAngle` on a reference whose glide chain is live (it asked last
tick or this one) become that glide's goal instead. Scripts close a
`Rotate` loop with an absolute reset — the shop-sign `SignRotate` swings
+2/−4/+2 degrees and then runs `SetAngle, y, GetStartingAngle, y` — and the
native there faded the sign out and back in once per loop. Confirmed in-game.

## <a id="sound-opcodes"></a>The sound commands

TES3 scripts name a **SOUN id**; the record Skyrim plays is the **SNDR** the
import minted, which `SOUN.txt` maps (see
tes5_import_sound.md). Measured
over the Tamriel Rebuilt chain: 10 of the 11 sound commands are ported,
covering **1,764 call sites** — `playsound` 804, `playsound3d` 280, `say` 184,
`saydone` 44, `getsoundplaying`
120, `playsoundvp` 97, `playsound3dvp` 85, `stopsound` 72, `playloopsound3dvp`
59, `playloopsound3d` 19.

| Native | 1.6.659 | id |
|---|---|---|
| `Sound.Play` | `0x9eaad0` | 56740 |
| `Sound.PlayAndWait` | `0x9eabf0` | 56741 |
| `Sound.StopInstance` | `0x9ead70` | 56742 |
| `Sound.SetInstanceVolume` | `0x9eadc0` | 56743 |

All four register against the class string `'Sound'` in one function at
`0x9eaeb0`, and each id exists in all 12 shipped versionlibs. `Play` and
`PlayAndWait` are MEMBER functions, so the SNDR form is `self`; the other two
are global and take a tag.

🛑 **`Sound.Play` RETURNS the playback instance id, and that id is the whole
mechanism.** Skyrim has no "is this instance playing" native, so `StopSound`
and `GetSoundPlaying` answer from what this session started, keyed by
`(reference, sound)` — `StopSound` stops what THIS reference started, and a
stopped sound is forgotten in the same step so it stops reporting as playing.
That matches the authored use: of 243 `GetSoundPlaying` sites, 157 test `== 0`
immediately before starting a loop.

🛑 **A `cXX` command is segment 5, not segment 3.** The segment is chosen by
whether the argument string holds a `/` (`Extensions::registerInstruction`),
and `X` is consumed by the COMPILER, which pushes nothing for it. Installing
`playsound`/`playloopsound3d`/`stopsound` with `Real3` left all three as
logging stubs while the `cff` forms worked, because the stub pass decodes a
segment-3 word as `(word >> 8) & 0x3ffff` and the opcode constants are far
larger than that field. The volume a script writes after a `cXX` command never
reaches the stack; only the `VP` forms carry one.

`say` and `saydone` are ported through their own hooks rather than through a
SNDR: a voice line moves the actor's mouth only when the engine plays it as
DIALOGUE. See [scripted Say](#scripted-say).

`streammusic` (1 call site) is the only sound command left stubbed.

### <a id="scripted-say"></a>`Say` names a FILE; the engine needs a TOPIC

**Code:** `tes4_export/record_types/morrowind_say.py`,
`record_convert/dialogue/say_morrowind.py`, `say_topics.py`,
`game_calls.cpp:SayLine`.

`say "Vo\Misc\x.mp3" "text"` names a recording. `ObjectReference.Say` takes a
**Topic** and lets the engine pick the INFO, so:

* **Each distinct line gets a topic of its own holding one INFO.** Saying the
  topic can then only say that line. The first version hung every line under
  one shared topic and handed `Say` the INFO's FormID: a `TESTopicInfo` where
  the native reads a `TESTopic`, and had it been the topic the engine would
  have picked the same first-passing line every time.
* **The topic is a Conversation topic marked `MorrowindSay`**, which
  `say_topics.build_say_topic_dispositions` files with Oblivion's script-driven
  topics: kept, `CUST`, on a Normal (non-top-level) branch so it never reaches
  the player's menu. The first version used the `Idle` bark EditorID, which put
  all 134 vanilla scripted lines on the ambient idle channel.
* **The INFO is gated by `GetIsID` on its authored speakers** -- the actors
  carrying the script, the reference a call names with `->`, or a result
  script's `ONAM`. `_record_voice_entry` reads those ids to file the recording
  under each speaker's OWN voice-type folder, which is where the engine looks.
* **A speaker with no mouth plays the file as a sound.** Doors, activators, a
  script no actor carries and `Player->Say` cannot lip-sync, so the export also
  mints a SOUN (`MWSaySound<id>`) for such a line and `SayLine` falls back to
  `Sound.Play` at the reference. Measured in the exports: Morrowind.esm mints
  92 Say topics and 3 Say sounds, TR_Mainland 144 and 3.

`say_formid.txt` carries the way back:
`path=Plugin.esm|TOPIC FormID|seconds|SOUN id`, keyed by the path lowercased
with `/` folded to `\`. The topic is `00000000` for a line no actor speaks.

`SayDone` has no engine counterpart, so it is answered from `seconds` -- the
recording's real length, read at import from the staged file
(`asset_convert/audio/mp3_length.py`, or `wave` for a PCM wav) -- and only
falls back to a subtitle-length estimate when that is 0.

🛑 **An actor must not greet while a `Say` is in flight** -- the CK wiki records
a crash to desktop for exactly that overlap, which is why `sayDone` is answered
from the line actually started rather than assumed finished.

A voiced line on a TOPIC, greeting or persuasion INFO is not played: 0 of
78,096 such lines carry a recording across Morrowind.esm, Tamriel Rebuilt and
Tamriel Data, and OpenMW leaves the same spot a `// TODO play sound`.

## <a id="licensing"></a>Licensing

OpenMW is **GPL-3.0**, vendored from 0.52.0 (`b4b1c5ae`). This follows the
pattern `external/pynifly_hkx/` already established: the project's own code is
MIT, everything under `external/` carries its own license.

MorrowindRuntime is **its own DLL**, like every runtime under `fo4_runtime/`:
its own source folder, built by `tes_runtime/build.bat` into `fo4_runtime/dist/`
and shipped in the same `TESRuntime.zip`. That boundary is what keeps the
license contained. `CreatureRuntime.dll`, `FalloutRuntime.dll`,
`HavokWorldSize.dll` and `TESGameBridge.dll` never link OpenMW code, so they
stay MIT; linking OpenMW into any of them would make that whole binary
GPL-3.0. `TESRuntime.dll` links none of the vendored tree, but its
`tes/alchemy.cpp` ports OpenMW's `Alchemy::applyTools` line for line, so
that file is GPL-3.0-derived and the TESRuntime binary with it
(tes_runtime_alchemy.md).

The boundary runs one way only. MorrowindRuntime compiles the MIT sources in
`fo4_runtime/common/` (`skse_abi.h`, `addresses.*`, `log.*`, `paths.*`) like
every other runtime: MIT code may be distributed inside a GPL binary, and those
files stay MIT in the source tree. What must never happen is the reverse, a
`common/` file including anything under `external/openmw/`.

## <a id="character-sheet"></a>The character sheet: stats window and level-up dialog (2026-09-29, unconfirmed in game)

**Code:** `plugin/stats_sheet.cpp`, `plugin/levelup_menu.cpp`,
`plugin/leveling.cpp`, `plugin/menu.cpp` (`CustomMenu`),
`plugin/menu_widgets.cpp`; the movies and `plugin/stats_layout.h` from
`tools/generators/gen_morrowind_stats_swf.py`. The Morrowind-only first step of
[the character sheet plan](../plans/character_sheet.md).

Two more windows, built and registered exactly as the dialogue window is:

| Menu name | Movie | Layout |
|---|---|---|
| `MorrowindStatsMenu` | `Interface/morrowind_stats.swf` | `openmw_stats_window.layout`, 500 x 342 |
| `MorrowindLevelUpMenu` | `Interface/morrowind_levelup.swf` | `openmw_levelup_dialog.layout`, 440 x 496 |

**More than one menu.** `menu.cpp` now keeps each window's state in a
`CustomMenu` (up to four). MenuManager calls a creator with no argument, so each
slot has its own creator function; every window's engine object carries one
vtable, and the object keeps a pointer to its window at `+0x40`, past the base
`IMenu` (0x30) in the part of the 0xa8 allocation only a MessageBoxMenu's own
code would touch. The dialogue window's free functions (`OpenMenu`,
`SetMenuText`, ...) are its `CustomMenu`'s, unchanged.

**Only with Morrowind content.** `plugin.cpp` installs the sheet only when the
store loaded a sidecar, so an Oblivion or Fallout game never sees the key or
the level-up step.

**Off by default.** Both windows, and the skill sampling behind the level-up
step, stay unregistered unless `[CharacterSheet] Enabled=1` in
`SKSE\Plugins\MorrowindRuntime\MorrowindRuntime.ini`. The ini ships in
`TESRuntime.zip` with `Enabled=0` (source `tes_runtime/morrowind/MorrowindRuntime.ini`,
packaged by `package_runtime_dll.py` as `HavokWorldSize.ini` is); a missing ini
or key also means off. `Hotkey` is a decimal virtual-key code, as
`FalloutRuntime.ini`'s keys are, 75 (K) when absent.

**The default hotkey is K.** A census of Skyrim's own `interface/controls/pc/controlmap.txt`
(read through `skyrim_assets.get_asset_bytes`): the letters it binds to nothing
are G, H, K, U, Y, B and N (1-8 are the favorites hotkeys, which the file does
not list). The key is read with `GetAsyncKeyState` on the shared fixed tick
(`main_tick`, every 33 ms, paused or not): only while this process owns the
foreground window, no menu pauses the game and no conversation is open; K again
or Escape closes the window. Unverified in game: whether Skyrim's DirectInput
keyboard leaves the async key state alone.

**What the stats window shows.** Health, Magicka and Fatigue (Skyrim's Stamina)
as `current/maximum`, the maximum being the current value over
`GetActorValuePercentage`, drawn as `menu_bar_gray` tinted with
`Morrowind.ini`'s `color_health`, `color_magic` and `color_fatigue` and covered
past the value as the disposition bar is. Then Level, Reputation and Bounty; the
eight attributes and 27 skills from the stat store (`ActorAttribute`,
`ActorSkill`), so what the window shows is what persuasion, the filter and
scripts read; the skills under their specialization, by name; and the player's
factions with the rank name. Every label is a GMST (`sHealth`, `sSkillLongblade`,
`sSpecializationCombat`, ...).

**Rows are fields the plugin places.** A list's rows are single-line fields at
18 px, OpenMW's row, moved by `_y` as the dialogue window's topic list is. The
embedded face's own line pitch is 16-17.4 px, so a multi-line field would drift
from the layout.

**The level-up dialog** is OpenMW's `LevelupDialog`: the class image for the
level's combat/magic/stealth increases (`getLevelupClassImage`, all 21
`textures\levelup` images in the movie, one shown), `sLevelUpMenu1` with the
level, `sLevelUpMenu2`, three gold coins (`icons\tx_goldicon.dds`), and the eight
attributes in two columns with `xN` beside any that would rise by more than 1.
A click spends a coin (the last one moves once all are spent), the value shows
the result, and OK stays disabled until the coins are spent. It has no cancel,
as Morrowind's own has none.
