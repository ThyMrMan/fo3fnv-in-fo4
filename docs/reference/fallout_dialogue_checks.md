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

Fixed in code for D31 (2026-12-08), not built; counts measured with KNAM read
from the masters, as `--export-only` now writes it.

| Rule | Ours | Gap |
|---|---|---|
| Tag | INFO KNAM is exported (`KNAM.ActorValuePerk`, `tes4_export/record_types/falloutnv.py`); `spike/skill_tags.py` tags each answer line from its own KNAM, the name its AVIF or PERK FULL | Lines with a skill condition but no KNAM lose the tag (FNV 55, FO3 16), as in the engine; perk tags appear (FNV `[Black Widow]` …). FNV 1,090 tagged answer lines (1,012 before), FO3 529 (51). A prompt that already starts with `[` is tagged too, as the engine does (20 FNV lines, `[Repair 35] [Repair/Speech] …`) |
| Number | int(value) of the first GetActorValue, whatever the operator; the DLL's row carries it, so `[Speech 50/50]` never shows for `> 50` at 50, as in FNV | 14 FNV tags changed (`[Speech 26]` → `[Speech 25]`) |
| FO3 tag | `[Science]`, no number, no DLL row | — |
| Challenge tag | `[Speech]` in both games | **Open:** the live `, N%` needs a CleanroomDialogue row type (another repo, a DLL change) |
| FO3 roll | Challenge gated on Speech ≥ the rolled threshold, failure copies below it ([speech challenges](../fork/fo4_pipeline.md#speech-challenges)); 249 challenges, 1,580 copies | — |
| Disposition term | Fixed at 1, as the Skyrim path (`speech_needed`) | FO3 NPCs' usual 35 gives × 1.05 |
| XP | A won challenge's level XP (`F3NV_SpeechCheck`) | — |
| Failure penalty, Say Once a Day | None | Disposition penalty; a Say Once a Day challenge (10) can be retried the same day |
| Refusal | A failed Say Once challenge is marked said | — |
| Stats | Every KNAM line with a GetActorValue: Failure below the number, else Success (FNV 990, FO3 37); won challenge: Success; failure copy: Failure | — |

## Summary for the run session

All five are fixed in code (D31), except the challenge tag's live percent;
the table above has the measured counts.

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
