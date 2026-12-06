# Speech challenges and skill checks in dialogue: Fallout 3 / New Vegas against ours

How the engine rolls FO3's Speech challenges, how it builds the `[Speech 50]`
tag on a dialogue option, and what it counts and rewards, checked against our
Fallout 4 build. How a conversation starts is in
[fallout_dialogue_start.md](fallout_dialogue_start.md); our tag in the
dialogue menu is in [fo4_dialogue_menu_plan.md](../fork/fo4_dialogue_menu_plan.md#skill-checks).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`); FNV still carries FO3's roll. Settings are
written **plugin value (exe default)**; Fallout3.esm and FalloutNV.esm set the
same values. Fallout3.exe was searched only for strings.

## The FO3 roll

A line is a challenge when its INFO DATA flag 0x80 is set; DNAM (1–5) is its
difficulty (xEdit FNV `wbDefinitionsFNV.pas:6409, 6475`) ✔.

| Rule | Source | Mark |
|---|---|---|
| p = (1 + fSpeechChallengeMultiplier **2 (1)** × (Speech − fSpeechChallengeSpeechBase 50) ÷ 100) × (1 + fSpeechChallengeDispositionMultiplier **1 (2)** × (disposition − fSpeechChallengeDispositionBase **30 (50)**) ÷ 100) × (100 − difficulty) ÷ 100 | `ComputeWeightedValue`, `staging/blk_00640000_od.cpp:3751` | ✔ |
| Difficulty: iSpeechChallengeDifficulty Very Easy … Very Hard **10 / 40 / 55 / 70 / 80** (0 / 25 / 50 / 75 / 100) | GMST | ✔ |
| Chance 100 when p > fSpeechAutoSuccessThreshold **0.9 (0.8)**, else round(p × 100); fails when rand % 100 ≥ chance. A speaker that is not an actor uses the base disposition. | `menutopic.cpp:1253` (0x83e850) | ✔ |
| Failure: Speech Failures stat +1; the speaker says the first valid line of the SpeechChallengeFailure topic; the challenge line is marked a refusal, and a Say Once (216 of 249) or Say Once a Day (10) line leaves the list, so **only 24 FO3 challenges can be retried** | `menutopic.cpp:1262–1298` | ✔ code, ◇ meaning |
| Failure also lowers disposition by fSpeechChallengeFailureBase **5 (10)** + FailureMultiplier **20 (50)** × (1 − chance ÷ 100) | same | ◇ that it is disposition |
| Success: XP when the line is said, iXPRewardSpeechChallenge Very Easy **5**, then 10 / 20 / 30 / 50 (exe); Speech Successes +1 | `menutopic.cpp:1302`, `dialogmenu.cpp:146–152`; exe table 0x119bc6c | ✔ |

Fallout3.esm: 249 challenge lines (difficulty 1–5: 39 / 55 / 91 / 56 / 8), 187
failure lines. FalloutNV.esm: 3 and 3.

## FNV checks: thresholds

A check is two authored lines with one prompt, one gated `GetActorValue X >= N`,
the other below; no roll ✔. `[SUCCEEDED]` / `[FAILED]` are written in the
response text (472 and 436 FNV lines), not by the engine ✔. No XP from the
engine for a threshold check ✔.

## The tag (both games)

`DialogMenu::LoadTopicsList` (0x7638b0, `dialogmenu.cpp:220–298`) ✔:

- A line is tagged when its INFO has **KNAM**, an actor value or a perk; the
  condition alone does not tag it. The tag is `[` + that form's name, so
  `[Strength 6]` and `[Cherchez La Femme]` are engine-made.
- Challenge: `, <chance>%`.
- Otherwise the first GetActorValue (function 14) condition gives
  `<required>` on a pass, or `<current>/<required>` on a fail, which also
  greys the option. **Required is int(condition value), whatever the
  operator.** A perk line with no such condition shows only its name.
- Then `]  ` and the prompt.
- **FO3** has `[%s`, `%s, %i` and `%s]  %s` but neither `%s %d` nor `%s %d/%d`:
  `[Science]  text` with no number ◇ rendering.
- Stats when a KNAM line is chosen (`dialogmenu.cpp:155–180`): the first
  GetActorValue decides; below the number counts a **Speech Failure**, else a
  **Speech Success**, for every skill, SPECIAL or perk check, not only Speech.

KNAM: FalloutNV.esm 1,097 INFOs (Speech 538, Barter 210, Medicine 60; perks
such as Terrifying Presence 21, Black Widow 17, Cherchez La Femme 6);
Fallout3.esm 544 (263 Speech, Child at Heart 34, Intelligence 32).

## Ours

| Rule | Ours | Gap |
|---|---|---|
| Tag | `spike/skill_tags.py` `tagged`, from the first player GetActorValue condition, in `conversation.py`; the DLL rewrites it live with the fail tint | **KNAM is not exported** (`tes4_export/record_types/dialog_misc.py`; 0 KNAM keys in INFO.txt): perk tags (about 90 FNV lines) never show; 1,040 condition-tagged lines against 1,097 KNAM |
| Number | `NEEDED` adds 1 for `>` and `<=` | FNV prints the raw value ◇ count of lines changed not taken |
| FO3 tag | FNV's numbered tag on 49 FO3 lines | FO3 shows no number; its 263 Speech challenges get **no tag** |
| **FO3 roll** | **Nothing**: no reference in `fo4_import/` to flag 0x80, DNAM, the failure topic or a speech gate (grep) | **Every FO3 challenge succeeds; the 187 failure lines are never said.** The Skyrim path has it (`tes5_import/dialogue/speech_challenges_falloutnv.py`, `speech_chance_falloutnv.py`) |
| Disposition term | Skyrim path's `speech_needed` fixes it at 1 (disposition 30) | FO3 NPCs' usual 35 gives × 1.05 |
| XP, failure penalty, refusal | None | — |
| Stats | `challenge_totals.py` counts `F3NV_SpeechFailed` only on lines gated below a Speech number (247) | FNV also counts other skills' (214) and perks' failed checks, and every passing check as a Success (fo4_pipeline.md#challenges-totals calls this rule "not decompiled": it is the above) |

## Summary for the run session

1. **FO3 Speech challenges always succeed in the FO4 build**: 249 rolls, 187
   failure lines unused. The formula and settings are above; the Skyrim path
   already builds it (`speech_chance_falloutnv.py`).
2. **Perk and KNAM tags are lost**: export INFO KNAM, then tag from it, not
   from conditions (`--export-only`, then the FO4 import).
3. The tag's number is the condition's raw value; `skill_tags.NEEDED` adds 1
   for `>` / `<=`.
4. FO3 builds should show `[Science]` with no number, and `[Speech, N%]` on
   challenges.
5. Challenge XP (5 / 10 / 20 / 30 / 50) and the Speech Successes / Failures
   counts for every KNAM check are not modelled.
