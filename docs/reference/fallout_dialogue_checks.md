# Speech challenges and skill checks in dialogue: Fallout 3 / New Vegas against ours

How the engine rolls FO3's Speech challenges, how it builds the `[Speech 50]`
tag on a dialogue option, and what it counts and rewards, checked against our
Fallout 4 build. How a conversation starts is in
[fallout_dialogue_start.md](fallout_dialogue_start.md); our tag in the
dialogue menu is in [fo4_dialogue_menu_plan.md](../fork/fo4_dialogue_menu_plan.md#skill-checks).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`); FNV still carries FO3's roll. Settings are
written **plugin value (exe default)**; Fallout3.esm and FalloutNV.esm set the
same values. `Fallout3.exe` 1.7.0.4 addresses are read with
`ghidra_decompile.py --game fo3` and `exe_probe.py`; the FO3 roll
below is read in both exes and they match.

## The FO3 roll

A line is a challenge when its INFO DATA flag 0x80 is set; DNAM (1–5) is its
difficulty (xEdit FNV `wbDefinitionsFNV.pas:6409, 6475`) ✔.

| Rule | Source | Mark |
|---|---|---|
| p = (1 + fSpeechChallengeMultiplier **2 (1)** × (Speech − fSpeechChallengeSpeechBase 50) ÷ 100) × (1 + fSpeechChallengeDispositionMultiplier **1 (2)** × (disposition − fSpeechChallengeDispositionBase **30 (50)**) ÷ 100) × (100 − difficulty) ÷ 100 | FO3 0x601ef0 (reads the settings at 0x601f01–0x601f5b); FNV `ComputeWeightedValue`, `staging/blk_00640000_od.cpp:3751` | ✔ |
| Difficulty: iSpeechChallengeDifficulty Very Easy … Very Hard **10 / 40 / 55 / 70 / 80** (0 / 25 / 50 / 75 / 100); DNAM 0 or out of range gives −1, so (100 − difficulty) ÷ 100 = 1.01 | FO3 0x7b7fc0 (switch on INFO +0x44) | ✔ |
| Chance 100 when p > fSpeechAutoSuccessThreshold **0.9 (0.8)**, else int(p × 100 + 0.5); fails when rand % 100 ≥ chance | FO3 0x601ef0, 0x8eca60; FNV `menutopic.cpp:1253` (0x83e850) | ✔ |
| <a id="disposition"></a>Disposition: an actor speaker's GetDisposition toward the player, 0–100 (Actor vtable +0x344 = 0x7db6e0, the same call the GetDisposition condition makes, 0x6f0010); a speaker that is not an actor uses fSpeechChallengeDispositionBase, so its factor is 1. With Fallout3.esm's values the factor is 1 + (disposition − 30) ÷ 100: 0.7 at 0, 1.7 at 100. How 0x7db6e0 sums an NPC's disposition (0x57e5f0's terms) is not read | FO3 0x8eca60, 0x9238d0 | ✔ |
| Failure: the speaker says the first valid line of the SpeechChallengeFailure topic (DIAL 0xFD; the challenge's topic is passed to the match, ◇ for its Link From); the challenge line is marked said (INFO +0x22, unless it is flagged Info Refusal); a Say Once (216 of 249) or Say Once a Day (10) line leaves the list, so **only 24 FO3 challenges can be retried**; a Say Once a Day line is also recorded on the speaker as said today | FO3 0x8eca60, 0x7b9ec0, 0x8983f0; FNV `menutopic.cpp:1262–1298` | ✔ |
| <a id="failure-penalty"></a>Failure lowers the speaker's disposition toward the player by fSpeechChallengeFailureBase **5 (10)** + fSpeechChallengeFailureMultiplier **20 (50)** × (1 − chance ÷ 100): 5 at chance 100, 25 at chance 0, truncated to whole points. It is a lasting modifier on the actor toward the player (ModDisposition: the same Actor vtable +0x450 = 0x7e8740 the ModDisposition script command calls), clamped so disposition stays in 0–100, so each loss lowers the next challenge's chance with that NPC. Not for a speaker that is not an actor | FO3 0x601f80, 0x8eca60, 0x7e8740, 0x799820 | ✔ |
| Speech Failures: FNV counts one (misc stat 31); FO3 does not: its loss branch counts nothing and `Fallout3.exe` has no "Speech Failures" string | FNV `menutopic.cpp:1265`; FO3 0x8eca60 | ✔ |
| Success: iXPRewardSpeechChallenge Very Easy **5**, then 10 / 20 / 30 / 50 (exe), and Speech Successes +1. FO3 gives both when the option is chosen (0x922c50: player vtable +0x478 with the XP, misc stat 12); FNV when the line is said | FO3 0x8eca60, 0x922c50; FNV `menutopic.cpp:1302`, `dialogmenu.cpp:146–152`; exe table 0x119bc6c | ✔ |
| The answer's first response is shown as `sSpeechChallengeSuccess` or `sSpeechChallengeFailure` + space + its text; the FO3 exe defaults are `[SUCCESS]` and `[FAILED]`, and Fallout3.esm sets neither. No Fallout3.esm response writes them itself | FO3 0x923660; FNV `dialogmenu.cpp:63–89` | ✔ |

Fallout3.esm: 249 challenge lines (difficulty 1–5: 39 / 55 / 91 / 56 / 8), 187
failure lines. FalloutNV.esm: 3 and 3.

## <a id="after-the-roll"></a>After the roll: what the menu shows

The topic manager keeps a stack of lists. The top list's first entry is the
line just said (the greeting at first); the rest are the options the menu
shows (FO3 0x8ed170 `FirstTopic(true)` skips the first; FNV
`menutopic.cpp:293`). When an answer's responses run out, the menu calls
UpdateTopicList and then lists the top list again (FO3 0x923660 → 0x8eda90;
FNV `menutopic.cpp:393`) ✔:

- **Loss.** Before the failure line plays, the challenge is taken out of the
  top list if it is Say Once or Say Once a Day; then a new list holding the
  top list's first entry and the failure line is pushed, and the failure line
  is selected (FO3 0x8eca60, FNV `menutopic.cpp:1277–1295`). After it is said,
  UpdateTopicList sees the loss flag:
  - failure line **without Choices**: the pushed list is popped and nothing is
    rebuilt, so the menu shows **the same options the challenge was chosen
    from, as they were built, minus a Say Once / Say Once a Day challenge**.
    That is the topic list only when the challenge was a topic; most FO3
    challenges are Choices of an earlier line;
  - failure line **with Choices** (38 of 187): its Choices, as after any line;
  - failure line with **Goodbye** (30): the talk ends.
- **Win.** The challenge line plays as any line: its Choices (73 of 249) if
  it has any, the end of the talk if Goodbye (57), else the NPC's topic list
  rebuilt (the player's known topics, player +0x604 in FO3).
- A non-Say-Once challenge stays in the list after a loss and can be rolled
  again at once (24 FO3 challenges). Marking the line said (0x7b9ec0) does not
  hide it, since only a Say Once line checks that mark.

FNV's code is the same at every step. Fallout3.esm counts: of 249 challenges,
42 are topics offered only from the topic list; 189 are offered only as
Choices (127 by one distinct Choices list, 62 by two or more); 10 are both;
8 are offered by nothing. `cg03_butch`: the challenge 01CDEC
(CG03ButchChoiceSpeech, Say Once and Goodbye) is a Choice of Butch's 01CDF7 /
01CDF0 / 01CDF9 / 01CDFA; its failure line 021495 ("Get lost, Poindexter.")
has no Choices, so FO3 shows that line's other three options next (Leave her
alone… or That's it, Butch…, Maybe I can help…, I'll just be going now.).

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
- **FO3** (0x9238d0) builds `[` + the name, `, <chance>%` on a challenge
  (the same 0x601ef0 chance, disposition as in the roll), then `]  ` and the
  prompt, with no required number: `[Science]  text`, `[Speech, 40%]  text` ✔.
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
| Tag | INFO KNAM is exported (`KNAM.ActorValuePerk`, `fo3fnv_export/record_types/falloutnv.py`); `spike/skill_tags.py` tags each answer line from its own KNAM, the name its AVIF or PERK FULL | Lines with a skill condition but no KNAM lose the tag (FNV 55, FO3 16), as in the engine; perk tags appear (FNV `[Black Widow]` …). FNV 1,090 tagged answer lines (1,012 before), FO3 529 (51). A prompt that already starts with `[` is tagged too, as the engine does (20 FNV lines, `[Repair 35] [Repair/Speech] …`) |
| Number | int(value) of the first GetActorValue, whatever the operator; the DLL's row carries it, so `[Speech 50/50]` never shows for `> 50` at 50, as in FNV | 14 FNV tags changed (`[Speech 26]` → `[Speech 25]`) |
| FO3 tag | `[Science]`, no number, no DLL row | — |
| Challenge tag | `[Speech, N%]` in the menu, N the live chance with that speaker ([percent](../fork/fo4_pipeline.md#speech-percent)); `[Speech]` in the plugin, for a challenge that cannot be lost, and without `CleanroomDialogue.dll` | — (2026-12-29, not played) |
| Result words | `[SUCCESS]` / `[FAILED]`, or the game's own setting, before the answer's first response ([words](../fork/fo4_pipeline.md#speech-outcome)) | — (2026-12-29, not played) |
| FO3 roll | Challenge gated on Speech ≥ the rolled threshold, failure copies below it ([speech challenges](../fork/fo4_pipeline.md#speech-challenges)); 249 challenges, 1,580 copies | — |
| Disposition term | The roll is solved with the speaker's live Disposition helper value ([roll](../fork/fo4_pipeline.md#speech-roll)) | Rolled as the talk opens and after each challenge or failure line, not as the option is chosen: the same chance, but two challenges in one list share a roll (2026-12-29, not played) |
| XP | A won challenge's level XP (`F3NV_SpeechCheck`) | — |
| Failure penalty | A failure copy's `F3NV_SpeechFailed` calls `F3NV_FalloutStandings.SpeechChallengeLost` with the challenge's difficulty: FO3's chance from the player's Speech and the speaker's Disposition helper value (refreshed first), then ModDisposition by −int(5 + 20 × (1 − chance ÷ 100)), the settings on the standings quest from the game's GMSTs | — (fixed in code 2026-12-09) |
| Say Once a Day | A challenge (10), won or lost, rests 12 game hours with that speaker ([rule](../fork/fo4_pipeline.md#say-once-a-day)) | — (2026-12-29, not played) |
| Refusal | A failed Say Once challenge is marked said | — (FO3 marks every failed challenge said; only Say Once lines read it) |
| <a id="ours-after-the-roll"></a>After a loss | A failure copy with Follow Ups, Choices or Goodbye goes where its line leads; one with none goes back to the menu that offered the challenge (`Conversations._goes_back`), whose scene starts again, the Say Once challenge already marked said, so its option is gone. Answer topics are built once per FNV topic; a topic's **first menu** (`first_menus`: the topic list when it lists the topic, else the first of the Choices menus offering it, in repr order) keeps the shared answer topic and its keys, and each other menu offering a challenge topic whose failure copies go back gets an answer topic of its own (`DIAL answer <topic> from <menu>`, its lines `at answer from <menu>`). A split failure copy's later parts carry the menu in their step | — (fixed in code 2026-12-09, not built). Fallout3.esm: all 249 challenges have a failure copy going back (1,337 of 1,580 copies); 199 now go back to a Choices menu, 42 are offered only by the topic list (unchanged), 8 by no menu; 117 more answer topics (about 709 INFO copies); 7 failure lines split. No existing key moves. FNV builds no failure copies. Story case `zz_mechanics/07_speech_challenge` (`speech_challenge_fail` picks "Never mind..." from Jericho's menu after the loss) |
| After a win | The challenge's Choices, the end if Goodbye, else the topic list | — (as FO3) |
| Stats | Every KNAM line with a GetActorValue: Failure below the number, else Success (FNV 990, FO3 37); won challenge: Success; failure copy: Failure | FO3 counts no Speech Failures (it has no such stat); a FO3 failure copy's Failure is FNV's rule. FO3's menu code (0x922c50, 0x923660) counts nothing for a KNAM line ◇ (only those two functions read) |

## Summary for the run session

All nine are fixed in code; the table above has the measured counts.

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

After the FO3 read (D86):

6. Fixed in code: a lost challenge goes back to the menu it was chosen from
   ([ours](#ours-after-the-roll)).
7. Fixed in code: the failure's lasting penalty, and the disposition term in
   the roll (a script solves the chance for Speech with the speaker known, so
   the gate stays one global).
8. Fixed in code: Say Once a Day challenges (10) leave the list for the day.
9. Fixed in code: `[SUCCESS]` / `[FAILED]` before the answer's first response.
