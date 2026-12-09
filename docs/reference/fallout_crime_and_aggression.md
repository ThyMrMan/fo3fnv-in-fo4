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
| **Track Crime** (FACT flag 0x100) decides which factions hear of a crime and count it (`HasFactionThatCaresAboutCrime` 0x8b8490, `AddFactionMinorCrime`/`MajorCrime` 0x8b7c00/0x8b7d20). FNV 191 of 682 factions, FO3 113 of 326. | `actor.cpp:81798` | ✔ |
| **Picking an owned lock is a theft.** On unlock, if the owner (or a member of the owning faction) is found, the steal alarm runs; otherwise −5 karma unless the owner is evil. | FO3 0x942c2c–0x942c6d (decompiled); FNV ◇ the same, not read | ✔ FO3 |

### What follows

| Crime | What happens | Mark |
|---|---|---|
| Steal | **fKarmaModStealing −5** if the owner is not evil, charged **whether or not anyone saw**. Then up to **iStealWarnings 2** warnings; then the owner says Steal; a second theft the same day makes the owner attack (`ReactToCrime`). The owner's factions get a minor crime. Also charged for hacking an owned terminal. | ✔ |
| Steal: what counts | The steal alarm (FNV 0x8bfa40) takes the owner passed in, else the reference's owner (`GetOwner` 0x567790: its own, else an encounter zone's, else its cell's, for every base but activators and doors). The karma is charged unless the owner is a faction with the evil flag (0x47d7c0) or an NPC whose base Karma is evil or very evil (0x47e040), or the source passes virtual check +0x134 (◇ is an actor). **Not a theft** when the taker owns it (0x5785e0): no owner, the owner is the taker's base, or a faction the taker is in (the rank read there is not used). **Containers** (0x75b750): the container menu sums the value of the items taken that the container's owner owns or no one owns (0x75e240), less what is put back, and on closing runs the steal alarm **once** when that sum is above 0; never for an actor's inventory. A using-item activation (0x5e9360) applies the same owner test and −5. | ✔ (the world pickup's caller was not found; TTW's −5 for Moira's whiskey, cell-owned, shows it) |
| Pickpocket | Each attempt on a non-evil target costs −5 karma, caught or not. Caught: a Pickpocket crime and a minor faction crime; again the same day: attack. iPickPocketWarnings 2 (no reader in FO3). Chance (FO3 0x57e0a0) = 40 + 0.6 × the player's Sneak − 0.6 × the target's Sneak − 0.5 × the amount (◇ value or count), within fPickPocketMin/MaxChance 5/85 (75). | ✔; formula ✔ FO3 |
| Assault | Witnesses sharing a Track Crime faction with the victim say Assault and join; others respond if hostile to the attacker, else say AssaultNoCrime. Anyone cared: a major crime, else minor. | ✔ |
| Murder | Witnesses who care say Murder and attack if they should help the victim (`GetShouldHelp` 0x8b0970); others attack if hostile or helping, else MurderNoCrime. Major crime. The player is marked a murderer unless the victim is in an evil faction. Killing an owned creature is an assault on its owner. | ✔ |
| Kill karma | Only when the player kills a victim with a Track Crime faction, by the victim's alignment: neutral 0, good −50, very good −100, evil **+100 (1)**, very evil +2. **FO3** (0x7e5973, decompiled), by the victim's base Karma: in a Track Crime faction, very evil **+100 (1)**, evil **0**, everyone else fKarmaModMurderingNonEvilCreature **−25** or …NPC **−100**; with no such faction, very evil still +100, others 0. So killing an evil (not very evil) victim never pays in FO3. | ✔ |
| Karma | Kept within −1000…1000; a change over 250 shows the major message. | ✔ |
| Reputation (FNV) | Each Track Crime faction of the victim with a reputation (WMI1) raises its infamy by **fReputationMinorCrimeNeg 2 / MajorCrimeNeg 30**. | ✔ |

**No bounty, no jail, no guards in FNV.** No iCrimeGold\*, jail or crime
disposition setting has a reader in the decomp ✔ (absence).
iNumberGuardsCrimeResponse 4 caps the actors running an Alarm package
against one criminal; iCrimeAlarmRecDistance 10000 is the victim's yell
range (`SendActorsYellAlarm` 0x9711e0) ✔.

**How long it lasts.** The victim keeps a player crime list and is angry
while it is not empty (`IsAngryWithPlayer` 0x8bffc0); a crime expires after
**iCoolDownTimerSetting 3 days** (`Crime::ShouldCrimeBeRemoved` 0x9eb8a0).
A Track Crime faction gets "PC is an enemy", which makes its reaction to the
player Enemy (`actor.cpp:81927`) ✔. A major crime spreads to the whole
faction, a minor one stays with the victim ◇ (GECK wiki).

### Friendly fire

`ProcessActorInteraction` 0x8987f0 (`actor.cpp:64296–64330`) ✔. When the
player hits an actor whose reaction to the player is Friend or Ally, the
hits allowed are: Friend **iFriendHitCombatAllowed 4 (3)** in combat,
iFriendHitNonCombatAllowed 0 out of it; Ally iAllyHitCombatAllowed 1000
(never hostile) in combat, iAllyHitNonCombatAllowed 3 out of it. Within the
allowance the actor only speaks; the count decays after fFriendHitTimer
10 s. Past it, an assault on the victim and on the owner.

### Trespass and guard warnings

`ProcessGuardWaitToAttack` 0x902c80 (`highprocess.cpp:54572`) ✔: inside the
Guard radius the guard draws; inside radius × **fGuardPackageAttackRadiusMult
0.5 (0.25)** it attacks at once; otherwise it warns every fWarningTimer 5 s
and attacks once the warnings pass the package's count (fallback 2).
fAITrespassWarningTimer 10 re-arms the trespass line ◇.

### Who attacks on sight

| Rule | Source | Mark |
|---|---|---|
| Reaction between two actors: over every pair of their factions, Ally wins, then Friend, then Enemy, then Neutral. A faction with "PC is an enemy" is Enemy to the player. | `CombineFightReaction` 0x8b8740 (`actor.cpp:11161`) | ✔ |
| **Aggression** 1 attacks Enemies, 2 Enemies and Neutrals, 3 (Frenzied) anyone. A target already fighting this actor is hostile unless Ally or Friend. Teammates are hostile to the player only while fighting them, and to others per the player (or `FollowerSwitchAggressive`). A perk entry can override. | `IsHostileTo` 0x8b06d0 (`actor.cpp:74408`) | ✔ |
| On detection, a hostile target joins the combat list. An actor with **Aggro Radius Behavior** puts a Neutral or Enemy target it detects within its radius on the warn list. Aggression 0 with a hostile target may flee by combat rating against Confidence. | 0x8ff350 (`highprocess.cpp:2062`) | ✔ |
| The warning sequence: the warn list builds a runtime **Guard package (type 14) centred on the actor, radius = its aggro radius**, which the guard-wait rule above runs. No global aggro setting; the radius is per actor. FNV sets it on 10 NPCs and 398 creatures; FO3 81 and 120. | FO3 0x85ed30 → 0x7e25e0 (decompiled) → 0x86d920; FNV out of combat, unless already guarding (0x9031b0, `highprocess.cpp:1625–1628`) → 0x897bd0 (`backuppackage.cpp:824–847`, procedure 41, radius from the same getter 0x825c00 detection uses); census | ✔ (FNV line 843 garbled, matched by offset ◇) |
| **Assistance** 1 helps Allies, 2 Friends and Allies; teammates defer to the player. Responsibility has no reader ◇. | `GetShouldHelp` (`actor.cpp:123547`) | ✔ |

### Script commands

| Command | Does | Mark |
|---|---|---|
| StopCombatAlarmOnActor (0x1101) | Every high actor stops targeting and alarm packages aimed at the actor; for the player, also clears every actor's player crime list and its factions' "PC is an enemy". | ✔ |
| StopCombat (0x1017) | Stops the combat controller and clears the player crime list. | ✔ |
| SetAlert (0x105a) | The weapon-out alert state, not a crime. | ✔ |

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
| **Start** (0xd2c3c0, 0xd2d922): out of combat the largest radius is tested (3-D, a 0 radius never matches). **Inside the Attack radius: combat at once.** Otherwise a Guard package runs with zones from the radii. | ✔ |
| **Guard** (0xd236c0): approach to fGuardWarnApproachDistance 450; every fWarningTimer 5 s, if detected, face and speak subtype 57 ◇ Trespass; a warning inside the Warn/Attack zone counts after fWarningWarnTimer 1 s; attack when the count passes the guard package data's limit (+0xc, filled from iGuardWarnings **2** by its constructor 0xde9fa0; **3** when there is no data, 0xd239f6–0xd239fc) or the target enters Attack; on attack, combat start 0xd00f80 and the angry-with-player flag (0xd23c1a); no fAggroRadius*Timer setting exists; in the outer warn-only ring it warns without counting. The code tests the three spheres (package data +0x18 Warn, +0x20 Warn/Attack, +0x28 Attack, each at least fAIMinLocationHeight 100, 0xdea670): a warning given **inside the Warn sphere** re-arms the timer, one outside it sets package flag +0x41 instead (0xd23b01–0xd23b8d) ✔; that with Warn ≥ Warn/Attack, as in (1024, 512, 128), only the Attack sphere starts the fight is ◇ (what +0x41 gates was not settled). | ✔ flow; ◇ zone edges |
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
| Who hears a crime | Every Track Crime faction of the victim | One faction: the victim's CRIF, else the owner's; never by Track Crime | Factions keep Track Crime (`spike/factions.py`); each actor's CRIF is its first Track Crime faction with a reputation, else its first, and a major crime makes every Track Crime faction of the victim the player's enemy ([crime faction](../fork/fo4_pipeline.md#crime-faction), in code, not built) |
| Result | Victim angry 3 days; faction PC-enemy; no bounty | Crime faction attacks on sight, 24 h; no gold in vanilla | Factions take vanilla's no-gold values ([factions](../fork/fo4_pipeline.md#factions)) |
| Karma and infamy | Engine | — | `spike/standings.py` (Kill and CrimeGold story events) ([standings](../fork/fo4_pipeline.md#standings)) |
| Steal karma | −5 seen or not, by the owner | — | −5 by the owner when taken: the container's, else the item's own (read by F3NV.dll as the player picks it up), else the cell's ([steal karma](../fork/fo4_pipeline.md#steal-karma)) |
| Friendly fire | Friend 4 / 0, Ally never / 3 | The same settings and values | Engine's: matches |
| Aggression, Confidence, Assistance | Tiers 0–3, 0–4, 0–2 | The same enums | Copied (`actor_data.aidt`, `aidt_tiers`, `assistance`) |
| Aggro radius | One radius: warn, then attack within radius × 0.5 ✔ | Warn / Warn-Attack / Attack radii | **One radius in all three** (`aggro_radius`) |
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
2. **Aggro-radius actors attack without warning** ✔: inside the Attack
   radius FO4 starts combat at once, and ours writes FNV's one radius into
   all three. FNV warns first (attack within half: ✔ in FO3's exe and the FNV
   source). Lever: Warn = R,
   Warn/Attack = R, Attack = R × 0.5, nested like vanilla's (2000, 1500,
   1000); the 0.5 is FNV's fGuardPackageAttackRadiusMult, which FO4 also
   carries (0.5) but was not seen reading. Affects
   398 FNV creatures (dogs, geckos …) and 10 NPCs.
3. **Steal karma** is decided by the owner now (D4, not built): FNV
   charges −5 for taking any owned item from a non-evil owner, seen or
   not. A world item's own owner, which Papyrus can't read once it is
   taken, comes from F3NV.dll's pickup hook
   ([steal karma](../fork/fo4_pipeline.md#steal-karma)).
4. **Friendly fire matches**: the same settings and values in both engines.
5. **Cooldown differs**: FNV's victim stays angry 3 days; FO4's faction
   enmity clears after 24 h (the bounty stays) and its crime records after
   1 day.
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
