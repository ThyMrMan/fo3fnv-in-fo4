# The start of dialogue: Fallout 3 / New Vegas against Fallout 4

How each engine decides that someone speaks: an NPC greeting the player in
passing (HELLO), a force greet, the player talking to an NPC (GREETING),
NPC-to-NPC chats, idle chatter, combat barks, and the Say/SayTo commands.
It covers how the line is picked, not what the menu does after. Each rule
has its source and what our converter does (`fo4_import/`).

**Marks.** ✔ read in code or data. ◇ inferred (a name, the wiki, a field's
position). Addresses as in [fallout_melee_combat.md](fallout_melee_combat.md):
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp`, paths under its `src/`),
`Fallout4.exe` 1.11.240. Settings are written **plugin value (exe default)**
where the master's GMST overrides the default; FalloutNV.esm and Fallout3.esm
override the same ones with the same values. `Fallout3.exe` 1.7.0.4 matches
the passing-greeting gate (high-process update 0x877c56–0x877e56: detected,
**not sneaking**, ≤ 150, not in combat, the package allows Hellos, timer
fAIGreetingTimer 20) and idle chatter (fIdleChatterCommentTimer **15 (5)**
… Max **60 (30)**) ✔; it has **no fHelloCooldownTime** ✔. CanForceGreet
(0x85d150), the Goodbye spoken in the world and the refusal messages match
✔. One difference: with no valid GREETING line, FO3's activate (0x731410)
still calls the menu opener with the package topic, where FNV returns ✔
code; ◇ what the menu then shows.

## Fallout 3 and New Vegas

FNV's default topics come from `GetTopicSubTypeName(type, index)` 0x61a2d0
(`testopic.cpp:627`), a table at 0x0119a43c ✔: (0,0) GREETING; (1,0) HELLO,
(1,2) GOODBYE, (1,3) IdleChatter; type 2 the combat barks (Attack,
PowerAttack, Hit, Flee, FireExplosive, AvoidThreat, Death,
CombatIdleChatter, …); type 4 detection (AlertIdle … LostToCombat); (6,0–2)
ObserveCombat, Corpse, TimeToGo; (7,0) RadioHello.

A package's "Fallout behavior" flags are read by
`Actor::ShouldSkipFallOutBehavior(type)` 0x8a78f0 (`actor.cpp:8536`), one
case per type 0–8 ✔. That the types are the PKDT bits (0 Hellos to player, 1
Random conversations, 2 Observe combat, 4 Reaction to player actions, 5
Friendly fire comments, 6 Aggro radius, 7 Allow idle chatter 0x80, 8 Avoid
radiation) is ◇; HELLO calls it with 0 ✔ and idle chatter tests 0x80 ✔.

### An NPC greets the player in passing (HELLO)

`HighProcess::Update` 0x8eeec0 (`highprocess.cpp:66017`), per high-process
NPC per frame ✔. HELLO is a one-line bark: no menu.

| Rule | Source | Mark |
|---|---|---|
| Outer gate: the NPC is not in combat, not fleeing (0x8a6650), not dead (lifeState ≠ 3), not already speaking, has no greeting flag set (0x8d8f10); the player is not being spoken to (+0x6cc, set by ProcessGreet). | `:66017–66019` | ✔ code; ◇ some fields' meaning |
| The NPC detects the player (`GetDetectionLevelAgainstActor` > 0), the player is **not sneaking** (0x4997b0) and not trespassing (player vtable +0x448 = `Character_GetTrespassing` 0x8d1e70, `character.cpp:6`), the NPC is not fighting the player, it can head-track the player, and the player is within **fAIMinGreetingDistance 150** (no override in either master). | `:66022–66027`, setting 0x11cd414 | ✔ |
| Then: the player is not in combat (0x953c50), the package allows Hellos (type 0 above), the NPC is not alarmed (0x8a61b0) nor following a "continue if PC near" package (0x8a69d0), and its greeting timer is ≤ 0. | `:66030–66033` | ✔ |
| It speaks HELLO through `Actor::StartGreetingPlayer` 0x8bc3d0 → `HighProcess::ProcessGreet` 0x8dbe30 (`:15910`, the vtable's +0x2a4 slot). Every line said, and every miss (no INFO valid), resets the greeting timer to **fAIGreetingTimer 20 s** (no override). | `:16042/16062/16190` | ✔ |
| **One cooldown for every NPC**: `StartGreetingPlayer` 0x8bc3d0 calls ProcessGreet only while the player's +0xe24 is below 0 (0x8bc520, `actor.cpp:40758`), then stamps it with the current time (0x8bc560, `:87771`); `blk_00920000_od.cpp:7780` expires it after **fHelloCooldownTime 30** s (FNV only). So after any NPC's HELLO no NPC greets for 30 s. | `actor.cpp:86838` | ✔ |

### Idle chatter

The else branch of the same gate (`:66039–66054`) ✔: when the NPC does not
meet the HELLO gate's detection-and-distance part, is not in dialogue, and
its package is none, or not a Dialogue package and has **Allow idle chatter
(0x80)**, it says IdleChatter (1,3) through ProcessGreet. Its own timer is
re-rolled in **fIdleChatterCommentTimer 15 (5) … fIdleChatterCommentTimerMax
60 (30)** s. fCommentOnPlayerActionsTimer is **60 (10)**.

### Force greet: a Dialogue package

| Rule | Source | Mark |
|---|---|---|
| The package walks to its Wait Location and waits until the target is inside Trigger Location + radius; with no Trigger Location it goes straight for the target. It engages at Activate Distance (wiki default 150). A "Conversation" toward the player is the force greet; "Say To" is one line with no menu. There is no Force Greet flag. | GECK wiki `Dialogue_Package` | ◇ |
| At the player, `HighProcess::ProcessActivate` 0x8e9640 (`:62457`) asks the player's `CanForceGreet` 0x8da420 (`:56708`) and retries every frame until it passes. It fails in VATS, if the NPC is not in the player's 360° view, if the player sits, is deep in water, runs package type 6, or two player states are outside the allowed sets. | | ✔ code; ◇ the two states |
| Then it plays a special idle and calls `Activate(player, NPC)`; `OnActivate` 0x5fa330 (`bgsdehydration.cpp:4523`) opens the dialogue menu (`QueueMenuCreate(4, NPC, topic)`) on the package's own topic, unless the menu is open or `CanTalkTo` fails. | | ✔ |
| A Say To package (type 15 with the Say To flag, 0x672710) is marked done when its topic has no valid line. | `ProcessGreet :16056` | ✔ code; ◇ meaning |
| `StartConversation` (opcode 0x1056, 0x5c8740, `tesscriptfunctions.cpp:35522`): a player speaker, or a non-actor on either side, just activates the target. Otherwise Actor 0x8b2170 refuses if the target is entering furniture, either side has no process, or the speaker is dying and missing limb 1 or 2; toward an NPC it needs a valid line of the topic (0x83b9a0). It then gives the speaker (and an NPC target) a **type-28 Dialogue package** on the script's topic: location 1 the given location or the speaker, location 2 the target location with radius + fSandBoxExtraDialogueRange 384. **No combat test.** At the player, `OnActivate` opens the menu on that topic (GREETING when none). | `actor.cpp:78132` | ✔ code; ◇ the walk (package movement not traced) |

### The player talks to an NPC (GREETING)

`OnActivate` 0x5fa330 (`bgsdehydration.cpp:4385`) ✔.

| Rule | Source | Mark |
|---|---|---|
| Refused: in combat, no process, stopping an idle, queued furniture; unconscious (**sNoTalkUnConscious**); fleeing (**sNoTalkFleeing**, except a crime-faction case); an arrested essential NPC; dead opens looting. | `:4385–4450` | ✔ |
| A teammate opens the companion wheel when `GetShouldCompanionWheelOpen` allows, never dialogue directly. | 0x566950 | ✔ code; ◇ "teammate" |
| It builds GREETING's line for (NPC, player). **No valid line: nothing happens.** | `CreateDialogueItem` 0x61b320 | ✔ |
| A line with **Goodbye** (INFO flags1 0x01) and one response is spoken in the world with a subtitle, through `StartDialog` 0x57b7c0: **no menu**. Otherwise the dialogue menu opens. | | ✔ |

### Which line is said

`TESTopic::FindMatchingTopicInfo` 0x61a7d0 (`testopic.cpp:27`) ✔, used by
every path above; `MenuTopicManager::Initialize` 0x83e620 (`menutopic.cpp:65`)
takes the requested topic or GREETING and logs "No GREETING topic was found"
on a miss.

| Rule | Mark |
|---|---|
| Walks the topic's quests, skipping a stopped quest or one whose quest conditions fail; within a quest, INFOs in list order (link-inserted ones at their index). Quest order by priority. | ✔; ◇ the sort |
| Skips a **Say Once A Day** line said in the last **fSayOncePerDayInfoTimer 12** game hours (`mobileobject.cpp:6353`). | ✔ |
| **The first valid non-Random line wins.** Valid **Random** lines are collected until a non-Random or a **Random End** line, then one is picked uniformly. | ✔ |

<a id="link-from"></a>**Which line may follow another (Link From, `TCLF`).** Read in the
FO3 exe (matcher 0x7b5fc0, chat builder 0x7b5800, INFO loader 0x7b96fd); the
New Vegas source has the same code (0x61a7d0, 0x61b440).

| Rule | Mark |
|---|---|
| In a chat between NPCs and on a radio station, after a line of topic T: a line passes when its Link From names **T** or **ANY** (0x0000D3), or when it has **neither Link From nor Choices** (the game then keeps no conversation data for it). | ✔ |
| So a line with Choices and a **blank Link From only opens** a conversation. The data agrees: a scripted Fallout 3 chat is one topic that offers itself, and just its opening lines leave Link From blank. | ✔ |
| Opening a chat, with nothing said before: a line that names any topic is refused, unless the player is the listener. | ✔ |
| The next topic is picked **at random** among the line's Choices, and picked again until one has a line. With none, a chat opened by HELLO or a Conversation topic closes on a GOODBYE line. | ✔ |
| A line already said in the conversation is not said again, nor another line of the same quest and topic unless the quest allows repeated topics. | ✔ |
| The player's menu does not test it, but for the failure line of a speech challenge. | ✔ code; ◇ the failure line |

### NPC-to-NPC conversations

`HighProcess::CheckIfThereSomeoneTalkWith` 0x904800 (`highprocess.cpp:1794`) ✔.

| Rule | Mark |
|---|---|
| Not during an interrupt package, nor package types 4, 8, 9, 14, 15, 16 (12 only with its flag 4 clear); Find, Follow and Escort (1, 2, 7) talk to their own target. | ✔ |
| A timer re-rolled in **fAISocialTimerForConversationsMin 30 (5) … Max 60 (30)** s. | ✔ |
| A partner the NPC sees (detection level 3), not the player, both able to talk, within **fAISocialRadiusToTriggerConversation 2000** (indoors **…Interior 1000 (500)**), not one it talked to in the last **fAItalktosameNPCtimer 120** s. | ✔ |
| A d100 under **fAISocialchanceForConversation 25 (60)** (indoors **…Interior 25**). | ✔ |
| Lines alternate speakers through `DialoguePackage::Speak` 0x9ee0a0; subtitles only with bGeneralSubtitles or a per-actor flag. | ✔ |

### Combat barks

`CombatDialogueManager::StartDialogue` 0x9839b0 (`blk_00980000_od.cpp:5969`) ✔.

| Rule | Mark |
|---|---|
| Off with INI bDisableCombatDialogue. At least **1500 ms** between any two barks. A free group member nearby may say it instead. Not while unconscious or (unless forced) busy. | ✔ |
| Per-kind gaps: Attack/PowerAttack **fCombatDialogueAttackMin/MaxElapsedTime 5/30 (1/5)** s; FireExplosive 1/5; AvoidThreat 3/5; Flee 3/5; detection idle **fCombatDetectionDialogueIdleMin/Max 5/15 (3/10)**; other detection 1/3. | ✔ |
| Hit (`actor.cpp:129805`): not talking nor in dialogue, and fatigue depleted, or damage/max health > **fCombatSpeakHitThreshold 0.01 (0.1)**, or a roll < **fCombatSpeakHitChance 0.01 (0.35)**. | ✔ condition; ◇ that it is Hit |

### Say and SayTo

Say opcode 0x1033 → 0x5c8a50; SayTo 0x1034 → 0x5c9100 (`tesscriptfunctions.cpp:36102`) ✔.

| Rule | Mark |
|---|---|
| A new line **replaces** the one being said (`MobileObject::StopCurrentDialogue` 0x934250); nothing queues. | ✔ |
| Say on a dead speaker, or anyone while the player sleeps or waits, marks the line said and runs its end script without speaking. SayTo needs the speaker not busy. | ✔ |
| No distance limit: both lift iSpeakSoundLipDistance 750 to unlimited while they run; subtitles (`ShowSubtitle` 0x774fd0) have no distance test. | ✔ |
| SayTo turns the speaker to the target unless it is fighting, moving, or in some package types (`ProcessGreet :16220–16290`). | ✔ |

## Fallout 4

FO4 looks a topic up by (category, subtype number): 0x800400 asks 7/0x58
for Hello and 7/0x68 for Idle ✔. Vanilla writes three numbers for HELO
topics (0x52, 0x56, 0x58) and all play, because the DIAL loader (0x697270)
reads DATA first, then looks SNAM's four-letter code up in a 125-entry table
(0x2f09e30) and overwrites the subtype (+0x32) and category (+0x31) from it
(0x697540–0x6975a1); an unknown code gives subtype 0 ✔
([barks](../fork/fo4_pipeline.md#barks) reads it the same way).

### An NPC greets the player in passing

Driver 0xd11170, greeting part 0xd115ed–0xd1172d ✔.

| Rule | Mark |
|---|---|
| Not in combat (either side), not while **VATSMenu** or **WorkshopMenu** is open (0x1a890b0, 0x1a89380; no other menu tested, also before idle chatter), not with base-NPC +0x70 bit 23 set (xEdit's ACBS "No Activation/Hellos" bit; ◇ that +0x70 is ACBS), not dead or unconscious, not while the player has just spoken first (player+0xe00 0x40), not in package types 34/35. | ✔ code; ◇ names |
| The player is detected (> 0), in line of sight (0xc96fa0), not sitting or sleeping (state 7), within the line's **Greet Distance** (INFO GREE, loaded at 0x69c666 into a side map, read by 0x69eaa0; a value > 0 replaces the setting at 0xd11548–0xd11580, from the line picked on an earlier pass, HP+0x408) else **fAIMinGreetingDistance 175**. Fallout4.esm: 126 of 78,087 INFOs set GREE, 100–1536 (400 ×30, 500 ×16). | ✔ |
| The greeting cooldown (HP+0x3dc) is ≤ 0. | ✔ |
| The line (0x4f4f60): the NPC's **Greeting** (7/118) to the player, unless it has none valid or the player's own Greeting line has a higher-priority quest; then **Hello** (7/88). | ✔ |
| Spoken by 0xc67f20: resets the cooldown to **fAIGreetingTimer 15 (20)** and an exclusive timer to fAIExclusiveGreetingTimer 2.5 (2). A failed line also resets the cooldown. | ✔ |
| ForceGreet Hello (flag 7, INFO+0x44 bit 7, 347 INFOs in Fallout4.esm) opens **no menu** in 0xc67f20: it lets an NPC-started line play while the NPC is in a scene (0xc68104–0xc6811c; without it the line is dropped unless the scene's +0x28 bit 2 is set) and clears the "NPC-started" flag. Once the voice plays, 0xcfefb0 gives the NPC a package aimed at the player (radius 3000) and makes the player its dialogue target (0xd0b520); INFO flag 10 "Can Move While Greeting" skips the stop. A conversation comes from the INFO's **Start Scene** (TSCE, read by 0x69ebc0) ◇: where that scene starts was not found. | ✔; ◇ the scene start |
| Idle chatter, same driver: within **fAIIdleChatterDistance 1000**, no combat, its own timer, and no package or a type-18 package. | ✔ |

### Force greet: the ForceGreet template

Template 00017BAB, a Stacked tree ✔ (records):

| Branch | Conditions | Runs |
|---|---|---|
| 1 | Player detected, the player within the Target Trigger Location (data 2, radius 750), not moving into a new space | Travel to Forcegreet Distance (data 5, near the player, 225) with head-tracking, then **ForceGreet** (Success Completes) with the Topic (data 0) |
| 2 | Player within Forcegreet Distance, or "Player must be detected?" 0 | ForceGreet in place |
| 3 | else | Sandbox (if "Sandbox While Waiting?") or Travel to the NPC Wait Location (data 1) |

`BGSProcedureForceGreet` (vtable 0x2510b00; start 0x72c7a0, update 0x719660) ✔:
in high or middle-high process it re-paths when the player moves, turns
both actors to face once the location and topic conditions pass, and starts
dialogue through 0x718100, the ForceGreet procedure's update: at process
levels 2–3 it finishes without greeting; at 0–1 it picks the INFO
(0x643750), checks for an open menu and the "player spoke first" flag, and
queues a main-thread task with the actor and the INFO (0xc46aa0) ✔. The task
(handler 0xc4f37f–0xc4f40a) asks for the player's Greeting toward the NPC
(7/0x76, 0x800400); if there is one and the INFO is a Hello (subtype 0x58) the
**player speaks first** (0xcffe70), else or on failure the NPC speaks through
0xc67f20, re-picking its line when no INFO was passed ✔. No menu opens on
this path; see ForceGreet Hello above. In the low process it finishes without greeting; a dead or
invalid target fails it. fAIForceGreetingTimer 3. If the player leaves, the
branch conditions stop holding and the package falls to the wait branch ◇.

### The player talks to an NPC

`Actor::Activate`, dialogue part 0x656618–0x656cb8 ✔.

| Rule | Mark |
|---|---|
| Refused: the NPC is already the dialogue target (0xd73010), 0xc73e70 holds, or it cannot talk (0xc72960 `CanTalkToPlayer`: the `AllowPCDialogue` extra, else the race's Allow PC Dialogue flag 0x200000); dead, life states 3/4/7 with exceptions. | ✔ |
| Refused while the NPC is speaking with bit 0 of Actor +0x440 set (0xc81000, called at 0x655dfe). 0xc67f20 sets it for every line to the player, a passing hello included; FO3/FNV cut the hello instead ([ours](../fork/fo4_pipeline.md#hello-cut)). A line said without it is stopped (0xc95a00) and the talk opens. | ✔ |
| Nothing happens unless the NPC's sit state (ActorState vtable +0x120) is 0, 3 or 7: not while they sit down or stand up. Seen in game at state 4. | ✔ code; ◇ the other states' names |
| **The player speaks first** (their Greeting, or Hello) when this is another actor than last time or **fPlayerGreetingSameActorTimer 15 (2)** has run out; then the NPC's line through 0xc67f20 with "player activated", which skips the ForceGreet Hello test. | ✔ |

### Scenes

A scene's Dialogue action (`BGSSceneActionDialogue`, update 0x63e0f0) ends
when its alias is empty, the actor is dead, disabled or in life state 4, or
the actor's current scene is another ✔. No distance or line-of-sight setting
is read on that path ✔ (absence). Lines toward the player need the high
process (0xca6aa0) ✔. What combat does to a scene actor was not traced.

### NPC-to-NPC conversations

| Rule | Mark |
|---|---|
| Partners within **fAISocialRadiusToTriggerConversation 1500** (indoors the Interior setting, also 1500), not the player, not in a scene, alive, not talked to within fAItalktosameNPCtimer 120. | ✔ |
| A roll under **fAISocialchanceForConversation 100**; the Interior chance is never read. Period **fAISocialTimerForConversationsMin/Max 45/90 (5/30)**. Within fDistancetoPlayerforConversations 3000 of the player. | ✔ |

### Combat barks

`CombatManager::SpeakCombatDialogue` 0xe8f060 ✔. Each kind's row in a table
(combat 0x2f376d0, detection 0x2f37b70, 56 bytes each) points at its settings:
min and max wait, a global wait and a distance multiplier. The wait is tested
at 0xe8fb30 and rolled between min and max at 0xe8fc60, per actor for Attack,
Power Attack, Bash and Block, per combat group for grenades, orders and
detection. Values: fCombatDialogueAttackMin/Max 5/5, Taunt 15/30, detection
idle 10/25. Hit has no wait: hit chance 0.3 (0.35, read at 0xcd3d21) and
threshold 0.2 (0.1, 0xcd3d18). The attack, power attack and taunt **chances**
(0.6, 1, 0.3) have no reader ✔.

### FO4 against FNV, at a glance

| | FNV / FO3 | FO4 |
|---|---|---|
| Passing greeting | HELLO only; ≤ 150 units; every 20 s per NPC and 30 s after anyone's HELLO; not while the player sneaks | Greeting first, else Hello; ≤ 175 or the line's Greet Distance; every 15 s; line of sight |
| Player activates | NPC's GREETING; none valid → nothing | The player may speak first; then the NPC's Greeting |
| Goodbye + one response | Spoken in the world, no menu | — (the scene decides) |
| Idle chatter | 15–60 s, flag 0x80 | Within 1000, no package or type 18 |
| NPC chats | Every 30–60 s, 25% (indoors 25%), ≤ 2000 / 1000 | Every 45–90 s, 100%, ≤ 1500 |
| Attack bark | Gap 5–30 s; fCombatSpeakAttackChance unread | Gap 5 s; fCombatSpeakAttackChance unread |
| Hit bark | chance 0.01, threshold 0.01 | chance 0.3, threshold 0.2 |

## Side by side, and what we convert

| Path | FNV / FO3 | Ours (`fo4_import/`) |
|---|---|---|
| HELLO in passing | Engine bark: detected, not sneaking, ≤ 150 units, every 20 s | Each quest's HELLO lines become its FO4 **HELO** topic (`say_topics.ENGINE_TOPICS` → `records.TOPIC_HELLO`, DATA 0 7 0x52); FO4's engine plays it. |
| Idle chatter | Engine, 15–60 s, package flag 0x80 | `IdleChatter` → **IDLE** bark (`barks.FNV_BARKS`) |
| Combat and detection barks | Engine, per-kind gaps | The matching FO4 bark subtypes (`barks.FNV_BARKS`, `NAMED_BARKS`) |
| Player talks to an NPC | GREETING's first valid line; none → nothing; Goodbye + one response → no menu | One shared GREETING scene, started by `F3NV_Greeting` on a silent starter line through `TES4Polyfill.StartConversation` ([greeting-scene](../fork/fo4_pipeline.md#greeting-scene)) |
| Force greet | Dialogue package, Wait/Trigger, activate at the player | `F3NV_ForceGreetInTrigger` (`greet_template`): trigger from PLD2, else near the player; waits near self; once per run |
| SayTo package | One line, done when it has none | Walks up and speaks |
| NPC-to-NPC chat | Engine, 30–60 s timer, 25% roll, ≤ 2000 / 1000 units | HELLO lines offering Choices → Actor Dialogue quests (`spike/actor_dialogue.py`), 24 h reset |
| `Say GREETING` in a script | Speaks the first valid GREETING line | `FNV_GREETING_Said` (`say_topics.SAID_GREETING_*`) |

Our shared Greeting topic's silent starter line is valid only when the
player activated the NPC or the NPC runs one of our greet packages
(`conversation.py:601`). So FO4's passing greeting, which asks for the
NPC's Greeting first, finds none and falls back to our HELO lines, as FNV
says HELLO ✔ (conditions read; not played).

## Summary for the run session

1. **Combat barks are much more frequent than FNV's** on Fallout4.esm's values:
   5 s between attack lines against 5–30, fCombatSpeakHitChance 0.3 against
   0.01. Our plugin carries the source's
   ([attack barks](../fork/fo4_combat_feel.md#attack-barks)), which also
   changes vanilla FO4 actors.
2. **NPC-to-NPC chats run more often.** FO4 rolls 100% every 45–90 s within
   1500 units; FNV rolls 25% every 30–60 s within 2000 (1000 indoors). Each
   of our chats is its own Actor Dialogue quest with a 24 h reset, which
   limits repeats.
3. **Passing greetings**: FO4 needs line of sight and allows 175 units
   (FNV 150) every 15 s (FNV 20). FNV also refuses while the player sneaks;
   FO4 does not (read in the exe): its test 0xca2b90 refuses only a fully
   invisible player (Invisibility ≥ 100), and no sneak test is in the
   greeting code. Sneaking past an FNV NPC no longer avoids its greeting.
4. **The player speaks first** in FO4 when activating a new NPC; ours
   already silences it (`Conversations.player_hello`, SILENT_LINE).
5. **Not checked in ours:** FNV speaks a GREETING with Goodbye and one
   response in the world with no menu, and does nothing when no GREETING
   line is valid. Verify that our shared scene does the same before
   reporting a talk that opens an empty menu.
6. **Force greets** run only in the high and middle-high process in FO4: a
   low-process greeter finishes its ForceGreet without greeting, and the
   finished package re-runs within 15 s ([AI packages](fallout_ai_packages.md)).
7. **FNV holds every passing greeting 30 s after any NPC's HELLO**
   (fHelloCooldownTime on the player, read in the source); FO4 has no such
   setting, only its per-NPC 15 s and fAIExclusiveGreetingTimer 2.5 (◇ whether
   that one is shared). In a crowd, ours can greet back to back.
8. **FNV's `StartConversation` has no combat test** and works through a
   type-28 Dialogue package (read in the source); the wiki's "says GREETING
   when fighting" is not in the code.
