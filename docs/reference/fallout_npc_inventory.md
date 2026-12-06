# NPC ammo, weapon pickup, death drops and corpses: Fallout 3 / New Vegas against Fallout 4

Whether NPCs and companions use up ammo, when they pick up a weapon, what a
corpse keeps, and what we convert. NPC weapon choice and reloading are in
[fallout_ranged_combat.md](fallout_ranged_combat.md), condition in
[fo4_condition.md](../fork/fo4_condition.md), followers in
[fallout_followers.md](fallout_followers.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are written
**plugin value (exe default)**. `Fallout3.exe` 1.7.0.4 matches bForceNPCsUseAmmo
(0x7722f0), the death drop (iDeathDropWeaponChance **100 (0)**, gate
iMaxHiPerfCombatCount 4, 0x7e6322) and excess-dead removal (complex above
24 loaded actors, 0x8d3280) ✔.

## Ammo

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Magazine | always counts down (`ConsumeAmmo` 0x8a89a0, `actor.cpp:71933`) ✔ | the same: every actor's magazine counts down when the weapon has a capacity, except in furniture with a keyword while bCombatFurnitureShouldReload is 0; ChargingReload weapons go to 0 ✔ |
| Inventory rounds used up | only for the player, a weapon with DNAM Flags2 0x2 **NPCs Use Ammo**, or a **playable weapon in a player teammate's hands** (`CanRemove` 0x8a8dd0, `actor.cpp:39574–39599`) ✔ | the same flag (DNAM 0x2), **and the teammate clause** (a playable gun, minus the DontUseAmmo keyword; 0xcced00, below) ✔ |
| Everyone else | reloads a full magazine from any stack of ≥ 1 round (`actor.cpp:43046`): infinite, but needs one round ✔ | reload fills the full magazine **without checking inventory** (reload, Address Library ID 2231060, 0xcce39b–0xcce485) ✔; whether a gun with no rounds can be chosen at all ◇ not traced |
| Out of ammo | reloads or unequips (`actor.cpp:71949–71974`) ✔ | — |
| bForceNPCsUseAmmo (exe 0) | sets the flag on every weapon at load (`tesobjectweap.cpp:701`) ✔ | the same, 0x477d18 ✔ |
| Flagged weapons | FalloutNV.esm 39 of 261 (grenades, mines, thrown, machetes, Fat Man, grenade launchers, Securitron weapons); Fallout3.esm 13 of 160 ✔ | Fallout4.esm 10 of 252 (Fatman, MissileLauncher, synth grenades, Protectron lasers) ✔ |

**Companions (FNV)** ✔: their default guns are Non-Playable copies
(`NVCompanionWeapons`) firing `AmmoCompanion`, one round never used up;
`VNPCFollowersQuestSCRIPT` restores weapon and round if lost. A playable gun
the player hands over does use up ammo (the teammate clause), in any mode.

## Pickup, death, corpses

| Rule | Both | Mark |
|---|---|---|
| Pick up a ground weapon at ≥ fPickupWeaponMinDPSImprovementPercent 0.5 better DPS; ranges unarmed 256–2048, melee 256–1024, ranged 512–2048; disarmed × 2, re-look every 2.5 s; delay 0.8 s | exe strings, no plugin override | ✔ names, ◇ use |
| FO4 adds fCombatAcquire* (incl. looking for ammo) | exe | ✔ names |
| **Weapon drops on death** when rand % 100 < iDeathDropWeaponChance: **100 (0)** in all three ESMs; everything else stays in the corpse | FNV `actor.cpp:149103` ◇ the combat-count gate; FO4 0xca1823 ✔, rolled only for a high-process actor with a weapon and **no commanding actor** (0xd39ff0 returns middle-high +0x3b8; `IsCommandedActor`), a forced drop skipping the roll | ✔ |
| Excess dead: FNV iRemoveExcessDeadCount 15 of 20 actors, every 10 s (3 / 2.5 s when 25+ are loaded): the oldest leaves full AI ◇ deleted or not | `processlists.cpp:4355–4448` | ✔ |
| FO4 iHoursToClearCorpses 24: the cell's reference walk (0x4d28ad) cleans up or queues each dead ACHR more than 24 h dead | — | ✔ |
| **FO4 ammo per shot** (0xcced00): the player uses inventory ammo; an NPC when the gun has NPCs Use Ammo (0x2); **a teammate also with any playable gun**, unless it has `TeammateDontUseAmmoKeyword` (DFOB `KeywordTeammateDontUseAmmo_DO`, unused in Fallout4.esm); Not Playable guns never use ammo | — | ✔ |
| NPCs looting: FNV Find packages | [fo4_pipeline.md#find-activate](../fork/fo4_pipeline.md#find-activate) | built, not played |

## Ours

| Rule | Ours |
|---|---|
| Inventory and ammo counts | `npcs.py` `_inventory` → `with_inventory`, FNV CNTO 1:1; `AmmoCompanion` stays one round |
| Armor worn | `npcs.py` `_dressed` |
| **NPCs Use Ammo** | **Not converted**: `equipment._weapon` keeps the copied FO4 gun's DNAM flags and changes only Automatic. FNV's 39 / FO3's 13 flagged weapons lose it; a gun copied from FO4's Fatman or MissileLauncher gains it ✔ code |
| Companions with a given gun | uses ammo, as FNV: FO4's teammate clause (0xcced00) ✔; their own non-playable weapons don't |
| **NPC death items** | **None**: 658 FNV / 537 FO3 NPCs set INAM DeathItem; only creatures write it (`creatures._death_item`); no writer in `npcs.py` ✔ grep, ◇ output ESM not checked |
| NPCAmmoList | not written (`fo4_issue_plan.md`) |
| Death drop, pickup, excess dead | engine's, the same values |

## Summary for the run session

1. **NPC death items are missing**: 658 FNV and 537 FO3 NPCs carry INAM; the
   creature writer (`creatures._death_item`) shows the edit; NPCs have none.
2. **The NPCs Use Ammo flag is the stand-in's, not FNV's**: set DNAM 0x2 from
   FNV's Flags2 0x2 in `equipment._weapon` beside the Automatic bit.
3. Companions use up the ammo of a player-given gun, as in FNV (FO4's
   teammate rule, 0xcced00): nothing to do.
4. Death drop chance (100), pickup and corpse settings need nothing.
