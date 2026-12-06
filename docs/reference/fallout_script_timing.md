# Script timing: Fallout 3 / New Vegas against Fallout 4 Papyrus

When FNV runs quest, object and effect scripts, what FO4's Papyrus offers
instead, and what our converted polls do. Our design is in
[performance.md#papyrus](../fork/performance.md#papyrus),
[fo4_timing_audit.md](../fork/fo4_timing_audit.md) and
[script_convert.md#poll-interval](../commentary/script_convert.md#poll-interval).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ GECK / CK wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240. `Fallout3.exe` 1.7.0.4 runs quest scripts the same way (0x785820,
fQuestScriptDelayTime 5.0) ✔; its other rows were not read in FO3.

## FNV

| Rule | Source | Mark |
|---|---|---|
| One runner every frame: enabled quests' scripts in list order, then object scripts of the loaded interior or each loaded exterior grid cell, then ◇ the player's | 0x455490 (`tes.cpp:9476–9518`) | ✔ |
| **Object GameMode every frame, only in loaded cells** (persistent refs elsewhere do not run ◇); package scripts from the low process | `RunScripts` 0x54c740; `lowprocess.cpp:2075` | ✔ / ◇ |
| **Quest scripts**: a countdown falls by the frame time; at 0 the script runs and the countdown is **increased by** the quest's delay (QUST DATA), or by **`fQuestScriptDelayTime:MAIN` 5.0** (INI, not a GMST) when 0 | `Script::Run` 0x5ac1e0 (`tesscript.cpp:651–683`) | ✔ |
| Default-delay quests start staggered; authored ones run on the first frame; SetQuestDelay changes only the next refill | `tesscript.cpp:3753–3787` | ✔ |
| GetSecondsPassed: frame time for object scripts, time since its last run for quests ◇; scaled by the global time multiplier (VATS) ▫ | | ◇ / ▫ |
| ScriptEffectUpdate on each magic-target update (every frame for high-process actors ◇) | `scripteffect.cpp:5` | ✔ |
| **Dialogue is a menu: GameMode stops during a conversation**; MenuMode runs instead ▫. Sleep and wait run the runner once per hour tick | `sleepwaitmenu.cpp:499–508` | ✔ / ▫ |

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
over 2 s counting as one interval. Menus hold passes; the dialogue hold covers
76 scripts (those that speak or have a MenuMode 1009 block).

FNV build: 694 polling scripts (335 at 0.5 s, 188 at 0.1, 11 at 0.25, 206
quest scripts on `TES4_Delay`) ✔. Sources: GameMode FNV 663 / FO3 524,
ScriptEffectUpdate 22 / 8, MenuMode 46 / 14 ✔.

| Gap | Note |
|---|---|
| **~600 polls run during conversations**; FNV's GameMode stops | deliberate (`script_convert.md`); stages, combat or `MoveTo` can fire mid-talk |
| Per-frame quests floored to 0.1 s: FNV CG00, VCG00, VCG01 (0.01), FO3 CG00–CG04 | the opening sequences ◇ unchecked by hand |
| GetSecondsPassed counts real time: VATS and Jet slow-motion do not slow our timers | ◇ |
| ScriptEffectUpdate every 0.5 s (0.1 if it reads the time) instead of every frame | 22 FNV, 8 FO3 blocks |
| SetQuestDelay restarts the countdown; default quests not staggered; no fixed run order | low |

## Summary for the run session

1. **Scripts keep running through conversations** (FNV pauses GameMode in
   dialogue); only 76 speaking scripts are held. Suspect this first when a
   stage, `MoveTo` or fight happens mid-dialogue.
2. **The opening quests (CG00 etc.) ran every frame in FNV**; ours at 0.1 s.
3. **Slow-motion does not slow our script timers** (real-time
   GetSecondsPassed).
4. Effect-script updates run at 0.5 s, not every frame.
