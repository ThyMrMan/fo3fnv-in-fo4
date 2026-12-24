# Crime, alarms and aggression: Fallout 3 / New Vegas against Fallout 4

What counts as a crime and who must see it, what follows (karma,
reputation, hostility, warnings), friendly fire, and how faction reactions
and Aggression decide who attacks on sight. Each rule has its source and
what our converter does (`fo4_import/`).

**Marks.** ✔ read in code or data. ◇ inferred (a name, the wiki, the Skyrim
model). Addresses as in [fallout_melee_combat.md](fallout_melee_combat.md):
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`; names marked
"Xbox" come from `tools.disasm.fnv_names`), `Fallout4.exe` 1.11.240.
Settings are written **plugin value (exe default)**. FO3 has the same AIDT
and FACT layout and the same crime settings, except karma (below) and no
reputation. `Fallout3.exe` 1.7.0.4 (disassembly and Ghidra) agrees with every
FNV row here unless a row says otherwise: alarms, Track Crime, the −5
karma, pickpocket chance (0x57e0a0), warnings, the 3-day expiry (0x803280),
friendly fire (0x7cf852), Aggression (0x7ddce0); FO3 also has no crime gold
reader.

## Fallout 3 and New Vegas

Crime types (xEdit `wbCrimeTypeEnum`, matching the decomp's `new Crime`
calls ✔): 0 Steal, 1 Pickpocket, 2 Trespass, 3 Attack, 4 Murder.

### Who commits, who sees

| Rule | Source | Mark |
|---|---|---|
| **Only the player commits crimes.** The steal and pickpocket alarms return unless the criminal is the player; the attack alarm fires only for the player; the murder alarm for the player or a follower. | StealAlarm 0x8bfa40, 0x8c00e0, AttackAlarm 0x8c0460, MurderAlarm 0x8c09e0 (`actor.cpp:110814, 124654`) | ✔ |
| **Witnesses:** every high-process actor, alive and enabled, not the criminal, whose detection of the criminal is > 0 (line of sight lives inside detection: [detection](fallout_detection.md)). | ProcessLists 0x970f60 (`processlists.cpp:13483`) | ✔ |
| A theft asks only the owner, or one member of the owning faction, to detect the thief. | `blk_008a0000_od.cpp:3266` | ✔ |
| The owner is the reference's owner (NPC or faction). Trespass: the cell has an owner, is not public, and the actor is not the owner or is below the owning faction's rank. | `GetOwner` 0x567790; 0x546da0 (`tesobjectcell.cpp:23423`) | ✔ |
| **Track Crime** (FACT flag 0x100) decides which factions hear of a crime and count it (`HasFactionThatCaresAboutCrime` 0x8b8490). `AddFactionMinorCrime` / `AddFactionMajorCrime` (0x8b7c00 / 0x8b7d20, Xbox names) add 1 to a counter on **every** Track Crime faction of the actor (faction +0x48 / +0x44, via 0x5fda00 / 0x5fda50; FO3 0x7ce3e0 / 0x7ce350, +0x44 / +0x40) and, when their second argument is set, the faction's reputation infamy (fReputationMinorCrimeNeg 2 / MajorCrimeNeg 30, 0x616c20). **They make no one hostile**: the player-enemy flag comes only from the assault and murder alarms ([which factions turn hostile](#faction-enmity)). FNV 191 of 682 factions, FO3 113 of 326. | `actor.cpp:81541, 81596, 81798`; `alarmpackage.cpp:217`; `tesfaction.cpp:662` | ✔ |
| **Picking an owned lock is a theft.** On unlock, if the owner (or a member of the owning faction) is found, the steal alarm runs; otherwise −5 karma unless the owner is evil. | FO3 0x942c2c–0x942c6d (decompiled); FNV ◇ the same, not read | ✔ FO3 |

### What follows

| Crime | What happens | Mark |
|---|---|---|
| Steal | **fKarmaModStealing −5** if the owner is not evil, charged **whether or not anyone saw**. Then up to **iStealWarnings 2** warnings; then the owner says Steal; a second theft the same day makes the owner attack (`ReactToCrime`). The owner's factions get a minor crime. Also charged for hacking an owned terminal. | ✔ |
| Steal: what counts | The steal alarm (FNV 0x8bfa40) takes the owner passed in, else the reference's owner (`GetOwner` 0x567790: its own, else an encounter zone's, else its cell's, for every base but activators and doors). The karma is charged unless the owner is a faction with the evil flag (0x47d7c0) or an NPC whose base Karma is evil or very evil (0x47e040), or the source passes virtual check +0x134 (◇ is an actor). **Not a theft** when the taker owns it (0x5785e0): no owner, the owner is the taker's base, or a faction the taker is in (the rank read there is not used). **Containers** (0x75b750): the container menu sums the value of the items taken that the container's owner owns or no one owns (0x75e240), less what is put back, and on closing runs the steal alarm **once** when that sum is above 0; never for an actor's inventory. A using-item activation (0x5e9360) applies the same owner test and −5. | ✔ (the world pickup's caller was not found; TTW's −5 for Moira's whiskey, cell-owned, shows it) |
| Pickpocket | Each attempt on a non-evil target costs −5 karma, caught or not. Caught: a Pickpocket crime and a minor faction crime; again the same day: attack. iPickPocketWarnings 2 (no reader in FO3). Chance (FO3 0x57e0a0) = 40 + 0.6 × the player's Sneak − 0.6 × the target's Sneak − 0.5 × the amount (◇ value or count), within fPickPocketMin/MaxChance 5/85 (75). | ✔; formula ✔ FO3 |
| Assault | `AttackAlarm` 0x8c0460 (FO3 0x7cf270), the victim's, with the player as attacker. Witnesses (every high-process actor that detects the player, **the victim included** when it does) that share a Track Crime faction with the victim say Assault and join; each shared faction gets "PC is an enemy". Others respond if hostile to the attacker, else say AssaultNoCrime. If any faction joined: a **major crime with no infamy** (0x8b7d20 with its infamy argument 0); if none, nothing ("no one cared"). **Minor Crime weapon** (the attacker's current weapon has WEAP DNAM flags2 0x10, 0x898fd0 at +0x12c): only the victim responds, no faction turns hostile, a minor crime with no infamy (0x8b7c00(1, 0)). FNV has 1 such weapon (MisterGutsyPlasma1HP), FO3 3 (WeapMesmetron, MisterGutsyPlasma1HP, FollowerRL3Plasma1HP). | ✔ (`actor.cpp:64258–64266, 124651–124719`; FO3 0x7cf4c6, 0x7cf623, 0x7cf62a) |
| Murder | `MurderAlarm` 0x8c09e0 (FO3 0x7eac70), from `DoDeathStuff` 0x8b01c0 (FO3 0x7d6640) when the player or a teammate kills an NPC. It first gives **every Track Crime faction of the victim** "PC is an enemy", **seen or not** (the victim's own factions, 0x8b8360 on the victim; FO3 0x7ead95). Then witnesses who care say Murder and attack if they should help the victim (`GetShouldHelp` 0x8b0970); others attack if hostile or helping, else MurderNoCrime. Only if anyone detected the killer: a **major crime with fReputationMajorCrimeNeg 30 infamy** (0x8b7d20(1, 1)). Skipped when the killer is a teammate with Sneak 100 sneaking, or (◇) both are teammates or the killer ignores alarms. The player is marked a murderer unless the victim is in an evil faction. **A creature's death is an assault, not a murder**: on its owner (an NPC's reference, or a faction member) when owned, else on the creature (vtable +0x21c, IsCreature: Creature 0x579cf0 returns 1, Character 0x579c40 0). | ✔ (`actor.cpp:110806–110877`; `highprocess.cpp:27345–27372`) |
| Kill karma | Only when the player kills a victim with a Track Crime faction, by the victim's alignment: neutral 0, good −50, very good −100, evil **+100 (1)**, very evil +2. **FO3** (0x7e5973, decompiled), by the victim's base Karma: in a Track Crime faction, very evil **+100 (1)**, evil **0**, everyone else fKarmaModMurderingNonEvilCreature **−25** or …NPC **−100**; with no such faction, very evil still +100, others 0. So killing an evil (not very evil) victim never pays in FO3. | ✔ |
| Karma | Kept within −1000…1000; a change over 250 shows the major message. | ✔ |
| Reputation (FNV) | Each Track Crime faction of the victim with a reputation (WMI1) raises its infamy by **fReputationMinorCrimeNeg 2** for a reported theft or pickpocketing (0x8bfa40, 0x8c00e0) and **fReputationMajorCrimeNeg 30** for a murder with a witness. An assault adds none, major or minor. | ✔ |

**No bounty, no jail, no guards in FNV.** No iCrimeGold\*, jail or crime
disposition setting has a reader in the decomp ✔ (absence).
iNumberGuardsCrimeResponse 4 caps the actors running an Alarm package
against one criminal; iCrimeAlarmRecDistance 10000 is the victim's yell
range (`SendActorsYellAlarm` 0x9711e0) ✔.

A Track Crime faction gets "PC is an enemy", which makes its reaction to the
player Enemy (`actor.cpp:81927`) ✔. Which factions get it is not "major
spreads, minor stays" (the GECK wiki's wording) but the rule below ✔.

### <a id="how-long"></a>How long it lasts

Read in FNV 0x9723f0, 0x9eb8a0, 0x9eba30, 0x8c0460, 0x8c09e0, 0x972840 and
FO3 0x8db350, 0x803280, 0x801f50, 0x8d5250, 0x8d7e10, 0x7a5fa0 (Ghidra);
the two games agree.

| Rule | Mark |
|---|---|
| **A crime is a record** in one of five lists by type (process lists +0x44…+0x54: steal, pickpocket, trespass, attack, murder) with a day stamp (+0x30), its people (+0x1c, count +0) and the factions it made the player's enemy (+0x38). The assault alarm adds the victim and each witness that cared (shared a Track Crime faction with it); the murder alarm adds the dead victim and each witness that cared. The alarm adds the record whether or not anyone cared. | ✔ |
| **The update** (FNV 0x9723f0, FO3 inside 0x8db350) walks the five lists every 10 s plus the mobile actor count (FO3: the same countdown). | ✔ |
| **A crime ends** (`ShouldCrimeBeRemoved`, FNV 0x9eb8a0, FO3 0x803280) when the day stamp is **iCoolDownTimerSetting 3** or more behind today, or it has no people, or **every one of its people is dead** (vtable +0x22c, `IsDead`). The stamp packs year, month and day (`year << 13 \| month << 9 \| day`), so 3 means three calendar day changes (48–72 h), and a change of month ends every older crime at once. No plugin overrides the setting (FalloutNV.esm, Fallout3.esm). | ✔ |
| **When it ends** (FO3 0x801f50) it leaves every actor's crime list (FNV 0x9eba30), so the victim and witnesses stop being angry, and each faction it named loses "PC is an enemy" unless a live **assault** crime still names it (0x8d5250 walks list +0x50 only). | ✔ |
| So an **unseen murder** sets the victim's factions' flag and the next update (≤ about 10 s) clears it: the crime's only person is the dead victim. Killing every witness of a crime ends it the same way. Shooting a lone NPC dead ends both its assault and murder crimes once it dies. | ✔ (read; not seen in a run) |
| **Nothing else ends it.** Waiting, sleeping and leaving the cell only pass time. `SetPCEnemyofFaction` (FO3 0x7a5fa0) sets or clears the flag directly with no crime, so a script's enmity lasts until a script clears it or a crime naming that faction ends. `[player.]StopCombatAlarmOnActor` (FNV 0x972840) clears the player crime list of every actor in the process lists and the flag of each of their factions. Resetting an actor (FO3 0x7f2290 → 0x8d7e10) ends the crimes it is in. Reputation (`AddReputation`) never touches the flag. | ✔ |
| **No bounty.** No crime gold, jail or pay-off reader exists; iCrimeGold\* are Oblivion leftovers. | ✔ (absence, both exes) |

FO4, by contrast (0x6474c0, 0x647400): `SetPlayerEnemy` stamps the faction
with the time, and `IsPlayerEnemy` drops the flag once **iCrimeEnemyCoolDownTimer
24** game hours have passed, for every set, a script's included; a crime
record ends after iAINumberDaysToStayAngryforCrime 1 day or when no witness
lives ([what follows](#fallout-4)). The bounty stays.

**Ours** ([crime faction](../fork/fo4_pipeline.md#crime-faction)):
iAINumberDaysToStayAngryforCrime = iCoolDownTimerSetting and
iCrimeEnemyCoolDownTimer = 24 × it (`combat_feel.CARRIED`, `HOURS_CARRIED`),
so FO4's own crime records and flags last 3 days.
`F3NV_FalloutStandings` keeps each assault and murder as FNV does (its day,
the factions it named, the victim and the witnesses in those factions) and
every 10 s ends those 3 days old or whose people are all dead, clearing each
named faction no live crime still names (`ExpireCrimes`). It also sets
again every faction left in `TES4PlayerEnemyFactions` that FO4's cooldown
dropped (`KeepEnemies`), so a script's enmity lasts as in FNV, and the
player's `StopCombatAlarmOnActor` clears that list (`TES4StopAlarm`).
Differences kept: the day is `Floor(GameDaysPassed)`, not FNV's packed date
(no early end at a month's change); any live crime, not only an assault,
keeps a faction; the player's `StopCombatAlarmOnActor` clears every listed
faction, not only those of actors in the process lists. On FO4,
`SendAssaultAlarm` converts to `F3NV_FalloutStandings.AssaultAlarm`, which
picks the victim as `TES4AssaultAlarm` does, raises FO4's alarm and records
the crime the same way. Story case: `tests/story/zz_crime/04_cooldown.f4test`.

### <a id="faction-enmity"></a>Which factions turn hostile

"PC is an enemy" is FACT runtime flag 0x10 (`GetPCAnEnemy` 0x5a2270 reads
`factionFlags & 0x10`; FO3 sets it with 0x70c9a0(0x10, 1) on faction +0x34)
✔. One function sets it during a crime: 0x8b8360 (FO3 0x7f3830), called on
an actor A with the victim V. For each of A's factions F with Track Crime
(+0x34 bit 0x100) that V is a member of (V's base lists F and no runtime
change sets rank −1, or a runtime change adds F with rank ≥ 0: 0x6e6e30,
0x5e9a70, 0x5e9ab0), it sets F's flag and adds F to the crime ✔. Its only
callers are the assault and murder alarms (FO3 callers 0x7cf4c6, 0x7ead95,
0x7eadf5) ✔.

| Crime | Factions that become the player's enemy | Needs a witness |
|---|---|---|
| Murder of an NPC by the player or a teammate | **Every** Track Crime faction of the victim (called on the victim itself), plus any a witness shares with it (the same set) | **No**: seen or not ✔ |
| Assault (any weapon but a Minor Crime one), including killing a creature | Each Track Crime faction of the victim that some witness detecting the player also belongs to. The victim is a witness when it detects the player, so then all of its Track Crime factions | Yes: a faction with no member detecting the player stays neutral ✔ |
| Assault with a Minor Crime weapon | None | — |
| Theft, pickpocketing, trespass, lockpicking | **None**. The owner (theft) or victim (pickpocket) warns, then attacks on a second offence the same day, alone (`ReactToCrime`); the Track Crime factions get a minor count and +2 infamy | — ✔ (no call to 0x8b8360 in 0x8bfa40, 0x8c00e0) |

So it is neither "the first Track Crime faction" nor "all of them": murder
reaches all of the victim's, an assault those a detecting member shares.
The major / minor count follows the same split (major: murder with a
witness, assault with a caring witness; minor: theft, pickpocketing, a
Minor Crime weapon's assault) but has no effect on hostility; it feeds
GetMajorCrimeCount / GetMinorCrimeCount and the infamy.

### Friendly fire

`ProcessActorInteraction` 0x8987f0 (`actor.cpp:64296–64330`) ✔. When the
player hits an actor whose reaction to the player is Friend or Ally, the
hits allowed are: Friend **iFriendHitCombatAllowed 4 (3)** in combat,
iFriendHitNonCombatAllowed 0 out of it; Ally iAllyHitCombatAllowed 1000
(never hostile) in combat, iAllyHitNonCombatAllowed 3 out of it. Within the
allowance the actor only speaks; the count decays after fFriendHitTimer
10 s. Past it, an assault on the victim and on the owner.

### Trespass and guard warnings

`ProcessGuardWaitToAttack` 0x902c80 (`highprocess.cpp:54572`; FO3 0x86d920,
decompiled) ✔: inside the Guard radius the guard draws; inside radius ×
**fGuardPackageAttackRadiusMult 0.5 (0.25)** it attacks at once; otherwise it
warns every fWarningTimer 5 s and attacks once the warnings pass the package's
count (fallback 2). Exact rule and timings: [aggro radius](#aggro-radius).
fAITrespassWarningTimer 10 re-arms the trespass line ◇.

### Who attacks on sight

| Rule | Source | Mark |
|---|---|---|
| Reaction between two actors: over every pair of their factions, Ally wins, then Friend, then Enemy, then Neutral. A faction with "PC is an enemy" is Enemy to the player. | `CombineFightReaction` 0x8b8740 (`actor.cpp:11161`) | ✔ |
| **Aggression** 1 attacks Enemies, 2 Enemies and Neutrals, 3 (Frenzied) anyone. A target already fighting this actor is hostile unless Ally or Friend. Teammates are hostile to the player only while fighting them, and to others per the player (or `FollowerSwitchAggressive`). A perk entry can override. | `IsHostileTo` 0x8b06d0 (`actor.cpp:74408`) | ✔ |
| On detection, a hostile target joins the combat list. An actor with **Aggro Radius Behavior** puts a target it detects within its radius on the warn list **only when it is not hostile to it** and its reaction is Neutral or Enemy, so Aggression decides who gets a warning instead of an attack ([aggro radius](#aggro-radius)). Aggression 0 with a hostile target may flee by combat rating against Confidence. | 0x8ff350 (`highprocess.cpp:2062–2304`); FO3 0x85ed30 | ✔ |
| The warning sequence: the warn list builds a runtime **Guard package (type 14) centred on the actor, radius = its aggro radius**, which the guard-wait rule above runs. No global aggro setting; the radius is per actor. FNV sets it on 10 NPCs and 398 creatures; FO3 81 and 120. | FO3 0x85ed30 → 0x7e25e0 (decompiled) → 0x86d920; FNV out of combat, unless already guarding (0x9031b0, `highprocess.cpp:1625–1628`) → 0x897bd0 (`backuppackage.cpp:824–847`, procedure 41, radius from the same getter 0x825c00 detection uses); census | ✔ (FNV line 843 garbled, matched by offset ◇) |
| **Assistance** 1 helps Allies, 2 Friends and Allies; teammates defer to the player. Responsibility has no reader ◇. | `GetShouldHelp` (`actor.cpp:123547`) | ✔ |

### <a id="aggro-radius"></a>Aggro radius, step by step

Read in FNV 0x8ff350 (`highprocess.cpp:2062–2320`), 0x9031b0 (`:1625–1628`),
0x897bd0 (`backuppackage.cpp:825–847`), 0x902c80 (`highprocess.cpp:54573–54694`)
and FO3 0x85ed30, 0x7e25e0, 0x86d920, 0x86dc90, 0x648140, 0x64cc50 (Ghidra).
The two games agree line for line.

| Step | Rule | Mark |
|---|---|---|
| When it is tested | Only on the frame the observer's detection record of the target first rises above the detection threshold: the record's detected byte (FNV `m_bIsDetected`, FO3 record +0x1f) is then set, and the whole test returns at once while it stays set. A new record starts it clear (0x8f62b0). So an actor that already detects the player does not test the radius again as the player walks in ◇ (when a record is dropped and rebuilt was not read). | ✔ |
| **Aggression gates it** | In order: (1) Aggression 0 and the target hostile to the observer: flee, by chance against combat rating; (2) the observer hostile to the target (`IsHostileTo` 0x8b06d0): straight to combat, no warning; (3) else, with Aggro Radius Behavior and a radius > 0, and its reaction to the target Neutral (0) or Enemy (1): in the radius (3-D, `<=`) goes on the warn list, if detection > 0 and not package state 6 (FO3 0x7f4d70(6), unnamed). | ✔ |
| What each Aggression does | **0 Unaggressive**: never hostile by reaction, so Neutral and Enemy targets in the radius are warned. **1 Aggressive**: Enemies are attacked on detection anywhere; Neutrals in the radius are warned. **2 Very Aggressive**: Enemies and Neutrals are both attacked on detection; the radius is never used. **3 Frenzied**: attacks everyone; never used. Friend and Ally reactions are never warned. | ✔ |
| Starting the warning | Out of combat, the warn list starts a runtime Guard package (type 14, procedure 41), unless the interrupt package is already a Guard (0x9031b0). Its location is near the actor itself, radius = the aggro radius (FO3 0x7e25e0 → 0x651ec0; FNV getter 0x825c00). | ✔ |
| Each tick (0x902c80 / 0x86d920) | Distance d from the guard's target point (process vtable +0x128, ◇ the actor) to the player, 3-D. **d ≥ R**: reset the count and timer, mark the package done. **d < R × fGuardPackageAttackRadiusMult**: draw and attack at once. Otherwise draw, face, and add the frame time to the timer; when it reaches **fWarningTimer 5 s**, warn if count ≤ limit (topic category 2, subtype 20; count + 1, timer 0, 0x86dc90), else attack. No detection test inside the loop. While the process is greeting (+0x360 / `pOwnedObject`) it neither warns nor attacks. | ✔ |
| The limit | The package's Guard data (+0x28, only for type 14); the runtime package gets none (0x648140 default branch, 0x64cc50 jump-table byte 0 for type 14), so the **hard-coded fallback 2** applies. iGuardWarnings 2 has no reader in FO3 (exe probe). | ✔ FO3; FNV ◇ the same |
| Timeline | 3 warnings at 5, 10 and 15 s inside the ring, attack at about 20 s, or at once on stepping inside R × 0.5. A creature with no line still counts the warnings silently. | ✔ |
| Settings | fGuardPackageAttackRadiusMult **0.5** in Fallout3.esm and FalloutNV.esm (GMST 000A0C01; exe 0.25, FO3 reader 0x86da12); fWarningTimer 5 (0x86db5e); iGuardWarnings 2. | ✔ |

**The TTW radroach (D3).** CrRadroach (0001CF7C) is Aggression 0, radius
256, RadRoachFaction with no relation to the player (Neutral): it is warned,
not attacked, and its attack ring is 256 × 0.5 = 128. Sitting 100 units off
for 14 s without attacking means no Guard package was running: the rule above
attacks at once inside 128. The code gives two ways: the roach drifted beyond
256 earlier, which ends the package (d ≥ R), and the radius is tested again
only when a fresh detection record forms; or it first detected the player
while outside 256. Either way it waits until its detection of the player
lapses and returns, or it had not detected the player at all ([our case](../commentary/record_convert_falloutnv_actors.md#aggro-case)), which fits TTW attacking in 1 of 2 runs, after 28 s ◇
(read rule; which case happened was not seen).


| Command | Does | Mark |
|---|---|---|
| StopCombatAlarmOnActor (0x1101) | Every high actor stops targeting and alarm packages aimed at the actor; for the player, also clears every actor's player crime list and its factions' "PC is an enemy". | ✔ |
| StopCombat (0x1017) | Stops the combat controller and clears the player crime list. | ✔ |
| SetAlert (0x105a) | The weapon-out alert state, not a crime. | ✔ |
| <a id="send-assault-alarm"></a>`[caller.]SendAssaultAlarm [victim] [faction]` (0x105f; FNV `Execute` 0x5da2a0, `tesscriptfunctions.cpp:44018`; FO3 0x7a21e0) | The attacker is **always the player**. The faction argument only picks a victim; it is never flagged directly. (1) No victim, no faction: the caller is the victim. (2) A victim that is not the player (FNV: and has a process): that victim; **the faction is ignored**. (3) Otherwise, with a faction: the victim is a living high-process member of the faction (rank ≥ 0) that **detects the player** (0x970b30(faction, 1, 1); FO3 0x8d4040: an NPC is preferred over a creature; when it picks a creature, the creature's owner raises the alarm and the creature attacks); none found: nothing. (4) The victim is the player and no faction: nothing. The chosen victim runs the full assault alarm (`AttackAlarm` with the player, not Minor Crime), then starts combat with the player (process vtable +0x338, ◇ name, the call `AttackAlarm` uses for hostile witnesses). So the faction turns hostile only through the assault rule: the chosen member detects the player, so it is a witness (◇ that the pick's detection read, process +0x2d0, and the witness list's, 0x8a0d10, agree), and **every Track Crime faction of that member** gets "PC is an enemy" (the named faction only if it tracks crime and the member is in it, which it is). | ✔ |

## Fallout 4

### Who commits, who sees

| Rule | Mark |
|---|---|
| Crime types 0–5: Steal, Pickpocket, Trespass, Attack, Murder, Escape Jail. | ✔ |
| A crime goes to **one** faction: the crime's own, else the victim's **crime faction** (`GetCrimeFaction` 0xc688c0: a script override, else the NPC's **CRIF**, kept only if the victim is a member of it). **Track Crime is never checked.** With none, the owner's: an owner faction's member's CRIF, else the faction itself; an owner NPC's CRIF. Still none: no bounty, no enmity, only the victim fights (0xc8f110, exit 0xc8f502). That faction gets the gold (CRVA by crime type, 0xc8f540) and `SetPlayerEnemy` (0x6474c0). CRIF is set on 804 of 3,015 vanilla NPCs (a faction per town and settlement, `WorkshopCrimeFaction01..40`). | ✔ |
| Theft witness: the owner NPC or a member of the owning faction who detects the player; the faction charged is the owner's CRIF, else the witness's (0xc6c7c0 → 0xdae160). | ✔ |
| **Assault** (0xc6dab0, type 3): needs the victim's crime faction, else the victim alone gets angry-with-player (0xc71710) if it detects the player. Witnesses: every live high-process actor but the criminal (0xcb80b0), **no distance test**, whose detection of the attacker is > 0 (0xc97060); each joins the crime (0xde5000) and reacts (0xd0dbc0). A crime-faction member not hostile to the victim may charge its own crime faction. Reported (0xc8f110) if such a member saw it or the victim detects the attacker. **Murder** (0xc6e170, type 4): the same, and the witness's crime faction must equal or relate to the victim's (0x6475f0 ◇ what relates). | ✔ |
| Spread: an actor treats the player as an Enemy when its crime faction or any faction it belongs to has the player-enemy flag, or its bounty there exceeds iAttackOnSightViolent 2999 (non-violent 0 = off) (0xc8e577, 0xc814b0). So every member of the crime faction turns hostile. | ✔ |
| FACT flags: 0x40 Track Crime; ignore-crime bits 0x80 murder, 0x100 assault, 0x200 stealing, 0x400 trespass, 0x2000 pickpocket (against non-members); 0x800 do not report crimes against members; 0x1000 crime gold uses defaults; 0x8000 Can Be Owner. Goodneighbor tracks crime but ignores everything except trespass. | ✔ |
| **iCrimeStealDontCareValue 0 (3)**: in `IsAnOwner` (0x562d00) an item worth ≤ it counts as the player's own (armor, books, ingredients, lights, misc, weapons, ammo, keys, aid, notes); at 0 only 0-value items are free to take. | ✔ |
| **Alarm reach**: 0xd01440 passes iCrimeAlarmRecDistance 4000 (no Fallout4.esm override) to 0xd29880, which walks all four process lists: every live member of the crime's faction within 4000 in the same space joins and reacts, **no detection test**; iCrimeAlarmLowRecDistance 2000 is the reach through load doors. | ✔ (◇ that 0xd01420 queues 0xd01440) |
| Lockpicking is blocked while a crime alarm is up (`sNoLockPickIfCrimeAlert`). | ✔ string |
| **Picking an owned lock is a Trespass crime** (0x106d870, "You've been caught lockpicking"): when the lock ref has an owner (or is a door whose linked cell has one) and anyone in high process detects the player (> 0, 0xdb66b0), at chance 1.0 through perk entry 0x56 ModLockpickingCrimeChance, it calls 0xc6e8f0 (the same as `SendTrespassAlarm` 0x10fab30): the owner or an owning-faction member raises the alarm, else the owner's CRIF gets the gold. Unseen: nothing. | ✔ |

### What follows

| Rule | Mark |
|---|---|
| Crime values (CRVA): arrest, attack on sight, gold per crime. **Vanilla uses no gold**: 556 of 699 factions arrest + attack on sight with 0 gold, 123 attack on sight only; of the crime-tracking ones most are attack on sight, no arrest (Diamond City, Goodneighbor). So a crime turns the crime faction hostile. | ✔ data; ◇ result |
| The faction's player-enemy flag clears after **iCrimeEnemyCoolDownTimer 24** game hours (read at 0x64743b, clears runtime bit 0x8 at 0x647464); **the bounty stays**. Each crime record expires after iAINumberDaysToStayAngryforCrime **1** day (FNV 3), or when no witness lives (0xde55e8). **Per actor: "angry with player"** (actor +0x43c bit 0x800, setter 0xc71710, the SetAngryWithPlayer / GetAngryWithPlayer conditions) makes the hostility check 0xc7b260 return hostile (0xc7b5ee). Set on the victim of the player's assault (0xc6e154, via 0xc6dab0 from hits and `SendAssaultAlarm`), when a guard attacks (0xd23c1a), and on combat start for ACBS bit 20 actors (0xd01172); cleared when the crime expires (0xdb1a1e) and by `StopCombat` / `StopCombatAlarm`. So a victim stays hostile for the crime's 1 day, apart from the faction's 24 h ✔ (◇ whether the crime record names victim or witness). | ✔ / ◇ |
| **Trespass warnings iTrespassWarnings 0 (2)**; fAITrespassWarningTimer 5 (10); steal and pickpocket warnings 2; iGuardWarnings 2; iNumberGuardsCrimeResponse 4. | ✔ values; ◇ uses |
| Friendly fire, 0xcd7016–0xcd7654: relation 3 → iFriendHitNonCombatAllowed 0 / iFriendHitCombatAllowed **4 (3)**; else iAllyHitNonCombatAllowed 3 / iAllyHitCombatAllowed 1000; fFriendHitTimer 10. The same settings and values as FNV. | ✔ |
| Assistance 0/1/2 as FNV (vanilla 632 / 1,497 / 886). Confidence 0–4. | ✔ |

### Who attacks on sight

| Rule | Mark |
|---|---|
| XNAM reaction 0 Neutral, 1 Enemy, 2 Ally, 3 Friend; Aggression 1 attacks Enemies, 2 also Neutrals, 3 everyone (CK wiki; FNV's rule). `SetAttackActorOnSight` sets actor+0x43c bit 0x8000 (0xc932f0): every actor that detects it attacks. | ✔ layout, native; ◇ the decision code |
| **Aggro block (AIDT):** Aggro Radius Behavior, then **three radii: Warn, Warn/Attack, Attack** (u16 at the AI data +0xc/+0xe/+0x10, getter 0x30c7d0). Of 497 vanilla NPCs with the behavior: (0, 0, 1500) 65, (0, 0, 1536) 44, (0, 3000, 1024) 34, (0, 0, 512) 29, (1024, 512, 128) 28, (0, 0, 0) 23; nested sets such as (2000, 1500, 1000) and (1500, 1250, 750). | ✔ |
| **Start** (0xd2c3c0, 0xd2d922): out of combat the largest radius is tested (3-D, `<`, a 0 radius never matches, 0xc99290 mode 3). **Inside the Attack radius: combat at once.** Otherwise a Guard package runs with zones from the radii. The start calls the hostility check 0xc7b260 in **mode 1, which never reads Aggression**: it passes when the reaction is not Ally or Friend (or 0xc8eb70 of the target is 3 ◇). So as in FNV, an Aggression 0 actor takes the aggro path for Neutral and Enemy targets. It is tried after 0xd2c4e0's combat start ◇ (the Aggression-based test, not read). It runs when a detection of the target comes in, and only if the actor's current package has the interrupt flag Aggro Radius Behavior (0x40, read at 0xc99290) ✔. | ✔ |
| **Guard** (0xd236c0): approach to fGuardWarnApproachDistance 450; every fWarningTimer 5 s, if detected, face and speak subtype 57 ◇ Trespass; the package ends once the target has gone undetected that long (0xd0df10) ✔; a warning inside the Warn/Attack zone counts after fWarningWarnTimer 1 s; attack when the count passes the guard package data's limit (+0xc, filled from iGuardWarnings **2** by its constructor 0xde9fa0; **3** when there is no data, 0xd239f6–0xd239fc) or the target enters Attack; on attack, combat start 0xd00f80 and the angry-with-player flag (0xd23c1a) when Aggression or Confidence is above 0, else a flee (0xd01270); no fAggroRadius*Timer setting exists. The code tests the three spheres (package data +0x18 Warn, +0x20 Warn/Attack, +0x28 Attack, built by 0xc6a140 from radii 0, 1, 2; a radius under 25 becomes 100, 0x21f670): a warning given **inside the Warn sphere** sets the timer to −1 s and never counts; one outside it sets flag +0x41, and the function's first lines add 1 to the count fWarningWarnTimer 1 s later ✔. So only the ring inside Warn/Attack and outside Warn counts, and with Warn ≥ Warn/Attack, as in (1024, 512, 128), only the Attack sphere starts the fight ✔ ([ours](../commentary/record_convert_falloutnv_actors.md#warn-sphere-never-counts)). | ✔ |
| **Violation** (0xd11d20): the player firing inside Attack × fAggroRadiusViolatedAttackRadiusMult 0.67 (or Warn/Attack × 0.33), or a projectile within min(384, that radius): attack or flee. fGuardPackageAttackRadiusMult exists (0x2f0e7b8, exe 0.25; **Fallout4.esm 0.5**) but no direct reader was found ◇ (the xref tool misses pointer-table reads). | ✔ |

### Papyrus natives

SendAssaultAlarm 0x10faad0 (→ 0xd00f80, beside the alarm-reach reader),
SendTrespassAlarm 0x10fab30, StopCombat 0x10fc240, StopCombatAlarm 0x10fc2a0
(clears the process manager's alarms against the actor), SetAlert
0x1107c10, IsAlerted 0x1107920, SetAttackActorOnSight 0x1107c20 ✔;
Faction.SetPlayerEnemy 0x1143330 → 0x6474c0, which stamps the 24 h
cooldown (checked in `IsPlayerEnemy` 0x647400) ✔.

## Side by side, and what we convert

| Rule | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Who hears a crime | Counts: every Track Crime faction of the victim. Hostility ([rule](#faction-enmity)): murder, all of the victim's, seen or not; assault, those a member detecting the player shares; theft, pickpocket, trespass, none | One faction: the victim's CRIF, else the owner's; never by Track Crime | Factions keep Track Crime (`spike/factions.py`); each actor's CRIF is its first Track Crime faction with a reputation, else its first; `F3NV_FalloutStandings` follows this rule: a person's murder flags all of the victim's, seen or not; an assault those the victim or a loaded member detecting the player shares; a Minor Crime weapon's assault is minor and flags none (keyword `FNV_MinorCrime`) ([crime faction](../fork/fo4_pipeline.md#crime-faction), in code, not built). **Gap:** a creature's NPC owner is not read (its owning faction is) |
| `SendAssaultAlarm` | Picks the victim; the faction only through the assault rule ([command](#send-assault-alarm)) | — | `TES4AssaultAlarm` picks the victim the same way and runs the assault rule on it; on FO4 `F3NV_FalloutStandings.AssaultAlarm` also records the crime (in code, not built) |
| Who commits an assault | The player only | Anyone: a creature's hit on a person not hostile to it alarms the person's crime faction, and its members within 4000 fight whatever their Assistance (0xc6dab0 → 0xd29880) ✔; the murder alarm (0xc6e170) is the player only ✔ | F3NV.dll 11 (`crime.cpp`): on a converted person, only the player's ([player crimes](../fork/fo4_pipeline.md#player-crimes), not played) |
| Result | Crime lasts 3 days or until all its people die; faction PC-enemy until then; a script's enmity stays; no bounty | Crime faction attacks on sight, 24 h, a script's too; no gold in vanilla | Factions take vanilla's no-gold values ([factions](../fork/fo4_pipeline.md#factions)); crimes and script enmity last as in FNV ([how long](#how-long), in code, not built) |
| Karma and infamy | Engine | — | `spike/standings.py` (Kill and CrimeGold story events) ([standings](../fork/fo4_pipeline.md#standings)) |
| Steal karma | −5 seen or not, by the owner | — | −5 by the owner when taken: the container's, else the item's own (read by F3NV.dll as the player picks it up), else the cell's ([steal karma](../fork/fo4_pipeline.md#steal-karma)) |
| Friendly fire | Friend 4 / 0, Ally never / 3 | The same settings and values | Engine's: matches |
| Aggression, Confidence, Assistance | Tiers 0–3, 0–4, 0–2 | The same enums | Copied (`actor_data.aidt`, `aidt_tiers`, `assistance`) |
| Aggro radius | One radius R, only for targets the actor is not hostile to (Neutral/Enemy): 3 warnings 5 s apart, attack at ~20 s or at once within R × 0.5 ✔ ([aggro radius](#aggro-radius)) | Warn / Warn-Attack / Attack radii; start ignores Aggression; only warnings outside Warn count | Warn R × fGuardPackageAttackRadiusMult (the plugin's 0.5), Warn/Attack R, Attack R × 0.5 (`aggro_radius`): matches. Aggression copied: matches |
| Trespass warnings | Guard package count (2) | iTrespassWarnings 0 | Engine's |

## Summary for the run session

1. **Crime has no crime faction on our NPCs.** FO4 charges a crime to one
   faction, the victim's CRIF (it must be a member), else the item's owner's
   ✔; Track Crime is never read. Ours wrote no CRIF, so an assault charged
   no faction: only the victim fought; a theft of a faction-owned item still
   reached that faction. FNV anger spreads through every Track Crime
   faction of the victim. In code (not built): CRIF is the actor's first
   Track Crime faction with a reputation, else its first, and the assault
   and kill events make every Track Crime faction of the victim the
   player's enemy ([crime faction](../fork/fo4_pipeline.md#crime-faction)).
   An alarm raised from inside a fight is no crime in FO4 (0xc6dab0 returns
   when the victim is already hostile), which matters for scripted alarms.
   Check in a run: assault a Goodsprings settler before and after.
   **The FNV/FO3 rule, read** ([which factions](#faction-enmity)), is in
   code now, not built ([crime faction](../fork/fo4_pipeline.md#crime-faction)),
   through these levers in `F3NV_FalloutStandings.psc`:
   - `NoteKill`: when the player kills an NPC (`ActorTypeNPC`), make every
     Track Crime faction of the victim the player's enemy whatever
     `crimeStatus` is (FNV: seen or not); keep the major count and
     `InfamyMajor` for `CRIME_REPORTED` (FNV: only when someone detected
     the killer). A teammate's kill counts too in FNV. A creature's kill is
     an assault on its owner, not a murder.
   - `NoteAssault`: per Track Crime faction F of the victim, make F the
     enemy only if the victim, or a loaded live member of F, detects the
     player (`Game.GetPlayer().IsDetectedBy(member)`); count a major crime
     only if some F was flagged. Skip (minor count) when the player's weapon
     is FNV/FO3's Minor Crime one (FO3 `WeapMesmetron` and two NPC-only
     weapons; FNV one NPC-only weapon).
   - Theft, pickpocket, trespass: no faction hostility in FNV/FO3 (already
     so in `CountCrime`). FO4 itself charges a seen theft to the owner's
     CRIF, which with attack-on-sight values may turn the faction hostile
     (◇ whether FO4 sets the flag for a 0-gold theft; not read).
   `TES4AssaultAlarm` (`script_convert/static_scripts/TES4_FalloutCrime.psc`)
   follows [the command](#send-assault-alarm): victim None and faction
   None, the caller; a victim not the player, that victim, faction ignored;
   victim None or the player with a faction, a nearby live member of the
   faction that detects the player (the caller first if it qualifies), else
   nothing; the player with no faction, nothing. The chosen victim raises
   the alarm, and the factions turned hostile are the chosen victim's Track
   Crime factions (the loop `TES4VictimFactions` runs; `TES4AssaultAlarm`
   is Global, so the Track Crime FormList becomes one more argument), not
   the named one by itself.
2. **Aggro radius** ✔. FNV and FO3 warn a target
   they are not hostile to (Aggression 0 and 1 against Neutrals, 0 against
   Enemies) 3 times, 5 s apart, and attack at about 20 s, or at once within
   R × fGuardPackageAttackRadiusMult (0.5 in both plugins)
   ([aggro radius](#aggro-radius)). Ours writes Warn = R × 0.5, Warn/Attack
   = R, Attack = R × 0.5 (`aggro_radius`; Warn = R counted no warning, D3)
   and copies Aggression; FO4's start
   ignores Aggression the same way. Affects 398 FNV creatures and 10 NPCs,
   FO3 120 and 81. The source games test the radius only when detection
   first starts, so an actor that already sees the player does not warn as
   the player walks in; FO4 tests it each update ◇, so ours can start more
   warnings than FNV.
3. **Steal karma** is decided by the owner now (D4, not built): FNV
   charges −5 for taking any owned item from a non-evil owner, seen or
   not. A world item's own owner, which Papyrus can't read once it is
   taken, comes from F3NV.dll's pickup hook
   ([steal karma](../fork/fo4_pipeline.md#steal-karma)).
4. **Friendly fire matches**: the same settings and values in both engines.
5. **Cooldown differs** (D5): FNV's crime lasts iCoolDownTimerSetting 3
   days or until all its people die, then its factions calm down; a
   script's `SetPCEnemyofFaction` lasts. FO4's faction enmity clears after
   24 h, a script's too, and its crime records after 1 day. In code, not
   built: the FO4 settings carry 3 days and 72 h, and
   `F3NV_FalloutStandings` keeps and ends crimes as FNV does
   ([how long](#how-long)).
6. **Fallout 3 kill karma is its own rule**: +100 only for a very evil
   victim, 0 for an evil one, −100 / −25 for anyone else in a Track Crime
   faction. Our karma story events should branch by game when they read
   the victim's alignment.
7. **Picking an owned lock is a theft in FO3** (steal alarm if the owner is
   around, else −5 karma). FO4 charges a Trespass crime when anyone
   detects the picker (read in the exe), which covers the alarm; the
   unseen −5 is not written.
8. **FO4 witnesses need no distance**: any high-process actor that detects
   the player sees an assault or murder, and every crime-faction member
   within 4000 joins the alarm without detecting anything (read in the
   exe). FNV's witnesses are the same high-process, detection > 0 set.
