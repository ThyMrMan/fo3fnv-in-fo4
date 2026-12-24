# Followers and companions: Fallout 3 / New Vegas against Fallout 4

What the teammate flag does in each engine, how a follower follows, the
companion wheel and command mode, companions in combat, and what our
converter does (`fo4_import/`, `script_convert/`).

**Marks.** ✔ read in code or data. ◇ inferred (a name, the wiki, partial
reading). Addresses as in [fallout_melee_combat.md](fallout_melee_combat.md):
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240; FO4 scripts from `references/fo4_scripts/Base/`. Settings are
written **plugin value (exe default)**. Fallout3.exe 1.7.0.4 was read only where a row cites it; FO3
has the same settings, `SetPlayerTeammate` and follower topics.

**Decomp note.** `FUN_00566950`, called on actors throughout the crime, kill
and AI code, is `IsPlayerTeammate`: a getter of Actor+0x18D merged with an
unrelated one of the same offset ✔.

## Fallout 3 and New Vegas

### What a teammate is

`Actor::SetPlayerTeammate` 0x8bca90 (`actor.cpp:44180`) sets Actor+0x18D and
adds the actor to the player's teammate list (+0x5FC, count +0xD68) ✔.

| Effect | Source | Mark |
|---|---|---|
| **Hostility mirrors the player.** Toward the player, hostile only while fighting the player. Toward others: with script variable **`FollowerSwitchAggressive`** 0 (passive), only actors fighting the player or the teammate; with it set, aggression 1 against the target's reaction **to the player**. Others treat a teammate as they treat the player. | `GetShouldAttackActor` 0x8b06d0 (`actor.cpp:74408–74440`) | ✔ |
| Helping mirrors the player too. | `GetShouldHelp` 0x8b0970 (`:123518`) | ✔ |
| **Essential unless Hardcore**: a teammate is essential while the player's Hardcore byte (+0x7BC) is off. | `GetEssential` 0x87f3d0 (`actor.cpp:536`) | ✔ |
| **Undetectable while the player sneaks**: detection of a teammate is −100 while the player sneaks and neither is in combat. The stealth meter skips teammates; a kill counts as unseen when no non-teammate detects the player. | `actor.cpp:120976`; 0x973710; `IsPlayerDetectedByNonTeammates` 0x967160 | ✔ |
| The teammate sneaks when the player does. | `ProcessActivate` (`highprocess.cpp:62428`) ✔; elsewhere GECK wiki | ◇ |
| Attacking a teammate counts as attacking the player (an assault alarm). Teammates never steal. | 0x8c09e0 (`actor.cpp:110812`); 0x8e2b00 | ✔ |
| **The player gets XP** for damage a teammate deals; the kill camera fires on a teammate's last kill. | `ModTrackedDamage` 0x9134c0; `Actor::Kill` (`actor.cpp:148883`) | ✔ |
| **Perks**: the player's teammate perk entries apply to teammates. **Damage, DR and DT × (1 + 0.05 × player AV 8)** (Charisma). FO3 has neither this nor the hiding above ✔. | `ExecuteEntryPoint` 0x5e58f0; `combatformulas.cpp:2264`, `blk_009a0000_od.cpp:8757, 8772` | ✔ |
| Ammo: a teammate uses none unless its weapon has flag 0x80 ◇. | `ShouldUseAmmo` 0x8a8dd0 | ✔ code; ◇ flag |
| Activating a teammate opens the **companion wheel**, not dialogue. | `TESNPC::Activate` 0x607990 | ✔ |
| **Load doors**: an actor moves with every follower in its follower list (filled by **Follow packages**, not the teammate flag), spaced fFollowSpaceBetweenFollowers apart; a teammate with `Waiting` 1 stays. | `MoveActorAndFollowers` 0x8ad1c0 (`actor.cpp:143756`) | ✔ |

### How a follower follows

`HighProcess::ProcessFollow` 0x8e0f80 (`highprocess.cpp:33261`) ✔.

| Rule | Mark |
|---|---|
| Radius: the package's distance (PTDT count ◇: Veronica 330, 500 when long), else iAIDistanceRadiusMinLocation 100; followers of one leader are spaced by their radii plus **fFollowSpaceBetweenFollowers 192 (100)**. | ✔ |
| Speed: ramps to the leader's inside the walk zone; beyond the match zone while running, × 1.25; otherwise × (1 + fFollowExtraCatchUpSpeedMult 0.2 × fraction); clamped by fFollowRun/Walk Min/Max multipliers (run minimum **0.75 (0.9)**). | ✔ (`AdjustSpeedForFollowing` 0x8855f0) |
| Following the player reuses the player's breadcrumbs through water and jumps; **never teleports to the player** (only to a non-player leader when neither is loaded). Path recomputed after the leader moves 300. | ✔ |
| At most **iNumberActorsAllowedToFollowPlayer 6** on Follow/Accompany packages (`sNoMoreFollowers`); FNV's party rule (one humanoid, one other) is in `VNPCFollowers` script data. | ✔ cap; ◇ rule |
| Waiting is script and packages: the topic sets `Waiting` 1 and evaluates packages. | ✔ |
| In combat on a Follow package, a teammate stays within max(radius × fCombatTeammateFollowRadiusMult 3 + Base 512, Min 512) of the leader. | ✔ (0x980ae0) |

### The companion wheel (FNV only)

Opens on activating a teammate that can speak and is not hostile
(`GetShouldCompanionWheelOpen` 0x754d90) ✔. Buttons (`DoClick` 0x7552e0) ✔:

| Button | Effect |
|---|---|
| Aggressive / Passive | Runs `FollowersTacticsCombatAggressive`/`Passive` and sets `FollowerSwitchAggressive` itself: the only variable the engine writes |
| Use Stimpak | Needs a Stimpak and an injured companion; heals, restores limbs, takes one from the player |
| Wait / Follow | Topics `FollowersWait` / `FollowersLetsGo`; their scripts set `Waiting` |
| Near / Far | `FollowersTacticsDistanceLong`/`Default`: `IsFollowingLong`/`Default`, then evaluate |
| Ranged / Melee | `FollowersTacticsCombatRanged`/`Melee`: `SetCombatStyle`, `CombatStyleRanged`/`Melee` |
| Inventory, Talk, Close | Teammate container; dialogue; close |

FO3 has no wheel: the same `Followers*` topics are dialogue choices, and no
aggressive/passive switch exists (no `FollowerSwitchAggressive` use), so FO3
teammates stay passive ✔ data. FO3 companions (Fawkes, Charon …) die (Fallout3.exe 0x7dbbf0 ✔).

## Fallout 4

### What a teammate is

`SetPlayerTeammate(abTeammate, abCanDoFavor, abGivePlayerXP)` → 0xc93070 ✔:
Actor+0x2D0 bit 26 (teammate), bit 27 (give XP; no reader found ◇,
[companion kills](fallout_leveling.md#companion-kills)), +0x43C bit 7 (can do
favor), a count at player+0xCB0. Per the CK wiki ◇: it sneaks and draws with
the player (drawing only with keyword **`TeammateReadyWeapon_DO`** 001D03E1),
wears its best armor, its crimes count as the player's, it can be commanded
with CanDoFavor. Settings: fAIDistanceTeammateDrawWeapon 2000,
fTeammateAggroOnDistancefromPlayer 4000, fCombatTeammateFollowRadius* 3 /
512 / 512 (as FNV), **iNumberActorsAllowedToFollowPlayer 6** ✔.

### A vanilla companion: the Followers quest

`FollowersScript.SetCompanion` puts the actor in the **Companion** alias of
`Followers` (000289E4) ✔, which brings:

| Piece | What |
|---|---|
| Alias flags 0x00800142 | **Essential**, Is Companion |
| Alias faction | CurrentCompanionFaction 00023C01 |
| Alias keywords | **TeammateReadyWeapon_DO**, VATSRestrictedTargetKeyword, comment-radius keywords |
| Alias packages | Vertibird, sleep near player, forcegreet, power armor, **FollowersCompanionPackage** 0002A101 (template FollowPlayer: Follow/Wait/Go Home by the actor values FollowerState and FollowerDistance; radii near 150–300, medium 300–600, far 600–1000 ◇ by order) |
| Combat override | FollowersCompanionCombatOverride: HoldPosition, so a waiting companion fights in place |
| Script calls (`CompanionDataToggle`) | `SetPlayerTeammate(true, true, true)`, **`IgnoreFriendlyHits(true)`**, **`SetNotShowOnStealthMeter(true)`**, the companion's keywords, hit and combat events |

One human companion or Dogmeat, enforced by script. Command mode
(`OnCommandModeGiveCommand`): Call, Follow, Move, Attack, Inspect, Retrieve,
Stay, Release, Heal, Workshop Assign, Ride Vertibird, Enter Power Armor ✔;
fCommandRequestPickDistance 4000 (2000). Essential bleedout:
fEssentialCompanionDeathTime 10, fEssentialDeathTime 20 (30). Survival:
`HC_ManagerScript` turns off bleedout recovery for a companion ✔.

### How a follower follows

Follow settings as FNV's (fFollowSpaceBetweenFollowers 192 (100), run
minimum 0.75 (0.9), the same zones and multipliers) ✔. FO4 adds a path-fail
warp: the Follow procedure (`BGSProcedureFollowExecState`, counter set up at
0x727638: 20 failures, ratio 2, radius 150) warps the follower after
uFollowingCompanionFailsBeforeWarpAttempt 20 path failures in a row while
bUseCompanionWarping is 1 (0x82cd50 → 0x82d430; interiors × 0.7) ✔ — FNV
never teleports a follower to the player.
fFollowerSpacingAtDoors 200 (read at 0xc6f1c1) ✔.

## Side by side, and what we convert

| Rule | FNV / FO3 | FO4 | Ours |
|---|---|---|---|
| Making a companion | `SetPlayerTeammate 1` + its own Follow packages | `SetCompanion` → Followers alias | `SetPlayerTeammate` → `Actor.SetPlayerTeammate(n, false)`: no favors or command mode ([rule](../fork/script_markers.md#setplayerteammate)); **no Followers alias** (no `SetCompanion` anywhere); FNV's Follow packages → FO4 FollowNPC copies |
| Essential | Teammate essential unless Hardcore; **FO3 mortal**: Actor::IsEssential reads only the ACBS bit (Fallout3.exe 0x7dbbf0 ✔), and teammates take fall damage (no teammate gate in 0x7e8960 ✔) | Alias flag | `F3NV_Hardcore` makes teammates essential while Hardcore is off; FO3's stay mortal ([fo4_hardcore](../fork/fo4_hardcore.md)) |
| Hostility | Mirrors the player; passive by default (`FollowerSwitchAggressive`) | Hostile only to what fights the player or itself: `ShouldAttack` (0xc7b260) reads the teammate's Aggression first, then for a teammate (+0x2d0 bit 26) that is not commanded it judges through the player as leader ✔ code (◇ how much the teammate's own Aggression still decides) — FNV's passive rule | Engine's FO4 rule; FNV's Aggressive setting (`FollowerSwitchAggressive`) has no effect ([companions](fallout_companions.md)) |
| Sneaking | FNV: undetectable while the player sneaks (FO3: no such rule); off the meter | Detected like anyone; the meter (0xDB66B0) already skips teammates | New Vegas companions hidden by `F3NV.dll` ([companion rules](#companion-rules)); the meter needs nothing |
| Friendly hits | Attacking a teammate is an assault alarm | Vanilla `IgnoreFriendlyHits(true)` | Only where an FNV script calls `SetIgnoreFriendlyHits` |
| Drawing with the player | No such rule found in either exe (no setting, no reader of the player's weapon state for teammates) | Needs `TeammateReadyWeapon_DO`, within fAIDistanceTeammateDrawWeapon 2000 (0xD13053) | No keyword, which matches FO3 and FNV |
| Charisma bonus | FNV: damage, DR, DT × (1 + 0.05 × CHA); FO3: none | None | New Vegas companions: `F3NV.dll` ([companion rules](#companion-rules)) |
| Teammate perks | Player's teammate entries apply | — | Companion perks gated on GetPlayerTeammate ([teammate perks](../fork/fo4_perks.md#teammate-perks)) |
| Wheel | Engine menu, six commands | Command mode | **Not built** ([G13](../fork/fo4_plan_closing_drift.md#g13)); the `Followers*` topics are in the menus |
| Load doors | Follow-package followers move with the player | the player's ExtraFollower chain, minus anyone with WaitingForPlayer ≥ 1, is placed around the destination (0xd79f90 → 0xc6f080) ✔ (◇ that load doors are among its 6 callers); plus the path-fail warp ✔ | Engine's |
| Count | 6, plus FNV's party script | 6; one companion by script | FNV's party script |

### <a id="companion-rules"></a>New Vegas companions' hiding and Charisma bonus

**Code:** `fo4_runtime/fo4_condition/companion.cpp`, `damage.cpp`. Built
2026-12-12, not played; needs `F3NV.dll` version 12.

Both apply to a player teammate from FalloutNV.esm or a converted plugin with
it as a master. FO3 has neither rule, so its companions are left alone.

- **Hiding.** FNV's score (0x8A0D10) returns −100 for a teammate when the
  player sneaks and neither of them is in combat. FO4 scores a detector and a
  target in 0xDF21E0, which fills an empty result (0xDF1430: level 0) and
  calls the score (0xC98900, its only call, at 0xDF2486) only when detection
  is allowed. The DLL skips that call for a hidden companion, so the engine
  takes its own "not detected" path. The tests are Papyrus's own
  `IsSneaking` (0x1107B20) and `IsInCombat` (0x1107A60).
- **Charisma.** The factor is 1 + 0.05 × the player's current Charisma
  (1–10). `FalloutDamage` multiplies a companion's damage by it before DR and
  DT; a hit companion's DR by it before the 85 % cap, and its own DT before
  perks and a block's DT. The damage share it returns can pass 1, which both
  callers simply multiply by. The damage floor follows the raised damage.
- ◇ FNV's damage factor sits in the weapon damage function (0x644CE0).
  Ours covers every physical and energy hit the companion deals, an
  explosion's too; whether FNV raises an explosion's own damage was not read.

## Summary for the run session

1. **Sneaking with a companion**: FNV makes a teammate undetectable while
   the player sneaks; FO4 does not. Built, not played
   ([companion rules](#companion-rules)). `SetNotShowOnStealthMeter` would
   not help: it only sets +0x43C bit 26, read only by the meter, which skips
   teammates anyway.
2. **Drawing with the player** is FO4's own rule, not FO3's or FNV's, so
   converted companions do not get its keyword.
3. **Friendly fire on companions** (FO4 read in the exe, hit handler
   0xcd7016): a hit by the player or a teammate is forgiven up to
   iFriendHitCombatAllowed **4 (3)** / NonCombat 0 for a Friend, the Ally
   settings (1000 / 3) for an Ally, unlimited with `IgnoreFriendlyHits`;
   hits within 0.5 s count once. Past it, an owned victim brings a crime,
   else the assault alarm (needs a crime faction). A teammate hitting the
   player is never counted. FNV's hire scripts call `SetIgnoreFriendlyHits
   1`, which ours converts, so hired companions forgive every hit in both.
4. **Charisma bonus**: FNV's 5% per Charisma point on companions' damage,
   DR and DT. Built, not played ([companion rules](#companion-rules)).
5. **The aggressive/passive switch does nothing in FO4**: FNV's engine reads
   `FollowerSwitchAggressive`; FO4 reads nothing by that name. Passive FNV
   companions (the default) attack only those fighting the player; ours
   follow FO4's own hostility.
