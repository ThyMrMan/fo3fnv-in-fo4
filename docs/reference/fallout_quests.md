# Quests: Fallout 3 / New Vegas against Fallout 4

Quest flags, stages, log entry flags, objectives, and stopping and completing
quests in the engine, and what our quest records and stage fragments carry.
Quest script timing is in [fallout_script_timing.md](fallout_script_timing.md),
quest targets in [fallout_map_markers.md](fallout_map_markers.md), our stage
design in [fo4_pipeline.md#stage-hold](../fork/fo4_pipeline.md#stage-hold).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ GECK / CK wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240 (quest flags word +0xF4, current stage +0x2B4, Papyrus Quest
natives at 0x1185B60–0x1188DB0). `Fallout3.exe` 1.7.0.4 has the same SetStage
(0x775840), stage items and complete/fail flags (0x776200), StopQuest,
CompleteQuest and SetObjectiveDisplayed (0x7a5ab0) ✔. Counts: FalloutNV.esm 436 QUST, Fallout3.esm 192,
Fallout4.esm 1,336.

## Quest flags

| FNV DATA flag | FNV / FO3 | Engine | Ours | Mark |
|---|---|---|---|---|
| 0x01 Start Game Enabled | 281 / 141 | runs from a new game (`tesquest.cpp:189`, `:480`) | FO4 0x11 (Start Game Enabled + Starts Enabled, as 274 vanilla quests); not for the three hand-started VCG00, VCG01, CGTutorial (`cell.py`) | ✔ |
| 0x04 Allow Repeated Conversation Topics | 94 / 96 | a topic may be said twice in one conversation ▫ | dropped (FO4's 0x04 is a different flag) | ▫ / ◇ effect |
| 0x08 Allow Repeated Stages | 34 / 26 | a done stage runs again only with the flag (`tesqueststage.cpp:271`); FO4 the same (0x683340) | carried (`quest.py`) | ✔ |
| 0x10 script delay | 282 / 125 | [quest delay](../commentary/fo3fnv_export_records.md#quest-delay) | | ✔ |

Quest conditions gate every line of the quest's dialogue (92 FNV quests);
ours folds them into each line's conditions (`dialogue.py`) ✔.

## Stages

| Rule | FNV | FO4 / ours | Mark |
|---|---|---|---|
| SetStage starts the quest | unless completed without Allow Repeated Stages (`tesquest.cpp:105–123`), **keeping its done stages** | FO4's SetCurrentStageID (0x11862C0) starts a stopped quest, and a start clears every done stage, GetStage, objectives and the completed / failed bits (0x66BB30); ours keeps them ([started again](#started-again)) | ✔ |
| Current stage | raised only by a higher stage (`:114`): GetStage = highest done; a lower stage still runs its items | FO4 the same: SetStage (0x66B550) keeps the higher of old and new; a done stage without Allow Repeated Stages is skipped (0x683357) | ✔ |
| Items | every log entry whose conditions pass, result scripts run inside the SetStage call (`tesqueststage.cpp:120–150`) | FO4 fragments are latent ▫; ours chains later items from the first, each behind its condition (`script_convert/quest_fragments.py:103–111`), under the [stage hold](../fork/fo4_pipeline.md#stage-hold) | ✔ |
| Log flag 0x01 Complete Quest | marks completed, Quests Completed stat, HUD notice (`:124–131`); **does not stop the quest** ▫ | every flagged entry gets a fragment calling `CompleteQuest()` (`quest_fragments.py:33,83`); FO4's flag and `CompleteQuest()` are the same call 0x66ACE0 (completed, not active unless Misc, notice if an objective was shown; not stopped) | ✔ |
| Log flag 0x02 Fail Quest | marks failed + completed, HUD "failed" (`:133–140`, `tesquest.cpp:772–788`) | the stage's own flag ([stage fail](../fork/fo4_pipeline.md#stage-fail)), or a command when the entry has conditions ([conditioned endings](../fork/fo4_pipeline.md#conditioned-endings)). FO4's QSDT 0x02 (0x683860 → 0x66A9F0) does the same as FNV's, but **only if the quest is not already completed**, and Complete is applied first; `FailAllObjectives` fails no quest | ✔ |
| Log text | never displayed in FO3/FNV ▫ | FO4 CNAM empty: nothing lost | ▫ |
| <a id="next-quest"></a>Next Quest (NAM0) | **nothing**, whatever the GECK wiki says: it is read only while the finished quest is still the player's tracked one (0x9528C0; Fallout 3 0x775CC5), and the entry has just cleared that (0x60FB60; 0x55E786) | not exported, nothing lost: 22 entries name one (FNV 3, FO3 7, DLC 12) | ✔ |
| FO4 Run On Start / Stop, Keep Instance | no source | INDX flags 0 | ✔ |

## Objectives

FNV SetObjectiveDisplayed starts the quest if not completed, makes it the
active quest when there is none, and queues the text on the HUD with the
`UIQuestUpdate` sound (`bgsquestobjective.cpp:611–631`, `hudmainmenu.cpp:8015`);
a completed objective shows only while the quest is open (`:636`); a completed
quest gives no compass targets (`tesquest.cpp:76`) ✔. Ours: native
SetObjectiveDisplayed / Completed (`commands_falloutnv.py`),
`TES4Polyfill.StartForObjective` for the auto-start ✔; 1,045 FNV / 301 FO3
objectives, targets as aliases. FO4's notices are native ✔: the first shown
objective posts "quest added" (`UIQuestNew`) and marks the quest shown
(0x66A340); completed and failed notices need that mark, so **Misc quests
get none**; objective changes on a stopped quest are ignored (0x629BC0).

## Stop and complete

| Rule | FNV | Ours | Mark |
|---|---|---|---|
| StopQuest | clears only the running bit; stages, completion, journal stay (`tesscriptfunctions.cpp:1071–1081`) | `Stop()`: FO4 keeps stages, GetStage and completion, but runs the Run On Stop stages, **clears every alias**, and freezes objectives (0x1186610 → 0x800840 → 0x66ED10); `TES4Start` / `TES4SetStage` keep the script variables across the restart (`assemble.quest_restart`), `F3NV.dll` the stages ([started again](#started-again)) | ✔ |
| CompleteQuest | marks completed, does not stop (`FUN_005c7280`, matched by shape ◇) | `CompleteQuest()` (FO4 0x1185B60 → 0x66ACE0) | ✔ FO4 / ◇ FNV |
| Quest XP | none built in; `RewardXP` in stage results (124 FNV / 51 FO3) | FO4 XNAM unset, correctly | ✔ |

## <a id="started-again"></a>A quest started again

**FO3/FNV.** StartQuest sets the running bit and nothing else (Fallout3.exe
0x7AB030 -> 0x775720). SetStage (0x7A6BA0 -> 0x775840) sets the same bit unless
the quest is completed and has no Allow Repeated Stages, then runs the stage if
it is not done. So a quest a script stops and starts keeps its done stages,
objectives and completed mark, and a finished quest can still run a new stage
without running again. Only ResetQuest clears one.

**Fallout 4.** Each start clears the quest first: 0x7FF280, the last step of a
start, calls 0x66BB30 at 0x7FF2D9. That clears the done stages, the current
stage, the objectives, the said-once lines and the completed and failed marks.
ResetQuest's native (0x1185E50) and console command (0x5D6540) call it too. Its
own flag against this, Run Once (0x0100), refuses the start and the stage
(0x66B440), so the new stage of a finished quest would be lost.

**Reach.** Scripts stop 55 FNV and 42 FO3 quests. 26 and 3 of those are also
started by a script. After its end, a quest can still be started or given a
stage from 541 places in FNV (48 quests) and 221 in FO3 (32 quests): deaths,
pickups, triggers, quest timers. Ours then ran the finished quest again from
nothing, so a line or script asking for its last stage read 0.

**Ours (#253, not played).**
- `F3NV.dll` (`quest_restart.cpp`) skips the clearing at 0x7FF2D9 for a
  converted quest that ran before. The engine marks that at +0x2B6, right after
  the first clearing, and saves it. A first start and both resets are untouched.
- `TES4SetStage` and `TES4Polyfill.SetStage` ask `QuestOver` (the same dll):
  stopped, completed and no repeated stages. Such a quest does nothing for a
  stage it has done; for a new one it starts, runs it and stops again, since
  Fallout 4 runs a stage only on a running quest (0x66B550).
- Without the dll, or with an older one, a restart clears the quest as before.

**What still differs.** Fallout 4 shows no objective of a completed quest
(0x1186040); FO3/FNV still prints its text on the HUD. A completed quest gets no
compass marker in either.

## Summary for the run session

1. Fail Quest was dropped: 126 FNV log entries (96 quests, e.g. VCG02,
   VCG03, NellisSunshineBoogie) and 16 FO3 (12 quests, MQ02, MS01, MS03).
   Fixed since, with FO4's own stage log flag QSDT 0x02 Fail (142 vanilla
   entries; same effect as FNV's, read in the exe). An entry with both bits
   ends completed, not failed, in FO4.
2. Next Quest does nothing in either source game ([above](#next-quest)).
3. **A stopped quest that starts again forgets its stages in FO4** (read in
   the exe): GetStage, GetStageDone and the completed flag go back to 0, and
   Stop() empties its aliases. FNV keeps them. Our restart wrappers keep
   only script variables. Suspect this when a quest that was stopped and
   restarted repeats stages or loses its quest-target aliases.
4. Allow Repeated Conversation Topics (94 FNV / 96 FO3) has no FO4 flag
   (FO4's quest 0x04 is Add Idle Topic to Hello); FO4 limits repeats per
   INFO only (Say Once on 5,748 vanilla INFOs, Reset Hours on 6,357, info
   group Random / Don't Do All Before Repeating). No per-conversation
   "already said" rule was found ◇.
