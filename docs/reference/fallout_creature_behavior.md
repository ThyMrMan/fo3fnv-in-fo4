# Creature behavior: Fallout 3 / New Vegas against our own-rig creatures

What the engine does by creature type and CREA flag, how creatures charge,
dodge, fly and fire, and what our own-rig creatures carry. Animation is in
[fo4_own_rig.md](../fork/fo4_own_rig.md) and the
[creature viewer](../fork/fo4_creature_viewer.md); melee, ranged and morale
rules in [fallout_melee_combat.md](fallout_melee_combat.md),
[fallout_ranged_combat.md](fallout_ranged_combat.md) and
[fallout_morale.md](fallout_morale.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`). Counts: FalloutNV.esm 1,578 CREA,
Fallout3.esm 533.

## Creature type

FNV: Animal 619, Mutated Animal 207, Mutated Insect 184, Abomination 138,
Super Mutant 112, Feral Ghoul 73, Robot 245, Giant 0 (FO3 has no giant
either) ✔. The engine barely reads it: the `GetIsCreatureType` condition,
and types 3, 4, 5, 7 skipping dismemberment and blood decals when a global
switch (low gore ◇) is on (`actor.cpp:33710`, `:130609`) ✔. No robot
immunity or door rule by type was found; those come from record data ◇.
Ours: FO4 ActorType keywords (`rig/records.py`) plus `FNV_CreatureType*`
keywords for conditions (`spike/type_tests.py`) ✔.

## CREA flags

| Flag | FNV | Ours | Mark |
|---|---|---|---|
| Walks | 1,526 | from the template race | ✔ |
| No Low Level Processing | 1,323 | dropped | ✔ |
| **Can't Open Doors** | 563 | set or cleared on the rig race by most of its creatures (below) | ✔ |
| **Swims** | 190 | set or cleared on the rig race by most of its creatures (below) | ✔ |
| No Combat in Water | 0 on rig creatures | cleared on every rig race (MoleratRace and ProtectronRace set it) | ✔ |
| Flies | 77 (48 robots, cazadors, blowflies, ravens) | dropped; FO4 sets it only on VertibirdRace, the cazador is a ground actor held in the air | ✔ / ◇ harmless |
| Allow PC Dialogue | 170 | carried to the rig race | ✔ |
| Immobile | 50 | root speed 0 ([fo4_own_rig](../fork/fo4_own_rig.md)) | ✔ |
| Not Pushable / No Knockdowns / No VATS Melee | 25 / 7 / 10 | the first two as keywords `F3NV.dll` reads ([hit reactions](fallout_hit_reactions.md#ours)); No VATS Melee dropped (copied creatures keep only Essential, Respawn, PC Level Mult, Is Ghost, Invulnerable: `spike/actor_data.py`) | ✔ |

**Rig race flags** (`creatures.rig_race_flags`). FO4 keeps these on the race, FO3/FNV on each creature, and one rig
race carries every creature whose model (its Model/Animation template's) is in the rig's folder. Each flag is
set when more than half of them set it, else cleared: Swims (ACBS bit 4 → RACE 0x40) and No Combat in Water
(bit 18 → 0x800) read from the creature's Model/Animation source, Can't Open Doors (bit 22 → 0x100000) from its
Base Data source, as xEdit's template flags place them. Allow PC Dialogue is added when any own-model creature
talks, never cleared. The two water flags are independent in vanilla: Fallout4.esm sets both on humans and dogs,
Swims alone on mirelurks and Liberty Prime, No Combat In Water alone on most creatures; Can't Open Doors on 18 of
45 races, the mole rat's among them.

Measured on the exports (creatures on the race; before → after):

| Race | FNV | FO3 | Before | After | Creatures that disagree |
|---|---|---|---|---|---|
| FNVSporeCarrier | 13 | — | NCW, Doors | none | — |
| FNVCentaur | 17 | 3 | NCW, Doors | none | FO3 `MS03Centaur` can't |
| FNVGiantRat, FNVNightstalker | 31, 38 | — | NCW, Doors | Swims, Doors | 2 nightstalker spawns don't swim |
| FNVGiantAnt | 39 (31 can't) | 21 (13) | NCW, Doors | Doors | dead, demo and audio ants, `ShalebridgeBlackAnt`, `EvergreenAntSoldierGladiator` |
| FNVMantis | 29 (23 can't) | — | NCW, Doors | Doors | the six `V22` scripted mantises |
| FNVSecuritron | 50 (3 can't) | — | NCW, Talk | Talk | `Lucky38Securitron`, `…MkI`, `Lucky38OUTERSecuritron` can't |
| Gecko, cazador, queen ant, raven, spore plant | 54, 21, 11, 3, 2 | queen ant 3 | NCW, Doors | Doors | — |

Every FNV rig race changes (13; Old World Blues' build 7, its brainbot too), FO3's 3. No record is added or
renumbered.

## Movement and attacks

| Behavior | FNV | Ours | Mark |
|---|---|---|---|
| Rushing | combat style rush chance: centaur 100, fire ant soldier 90, nightstalker 75, gecko 25–50, cazador and mantis 25, securitron 50 with RushingAttackDistanceMult 20 | dropped by design ([combat styles](../fork/fo4_pipeline.md#combat-styles)); rig races set no Charge attack, rig styles keep Charging off | ✔ |
| Dodging | style dodge chance → FO4 Dodge / Circle / Fallback (`combat_styles.py`) | FO4 rolls CSGD Dodge Threat Chance (style +0x48, lerp fCombatDodgeChanceMin 0 / Max 1; 0x101d560, roll at 0xf14c70); Circle and Fallback are dueling fields, not dodge. The clip comes from the IDLE tree under AACT `ActionDodge` 00042651 (11 roots; events `dodgeLeft` / `dodgeRight` / `dodgeBack`), so a rig dodges only with such an IDLE its graph knows; ours have none. FNV's gecko had no dodge clips either ◇ | ✔ / ◇ that DodgeThreat fires ActionDodge |
| Burrowing | none in FO3 / FNV | FO4 tunneling off by `DisableTunnelingKeyword` | ✔ |
| Ranged | inventory guns; style weapon restriction; clip by the gun's animation type | table guns in their own slots (`creature_rigs.json` `guns`), fired by ActionFireSingle/Auto; played: ants, centaurs, spore plants, securitron | ✔ |
| **Fire gecko breath** | `WeapNVFireGeckoFlame` / `…YoungFlame` on 41 CREA, 14 on the ranged-only `CSNVFireGeckoRanged` | wired as the fire ant's: `nvgecko`'s `guns` entry fires `2hlattackspin` from `ProjectileNode_Fire` in the RightHand slot (what `derive.derived` works out from the folder too), and both flames stand in as `Protectron02RightArmFlamer` copies (`replacements.json`), so they are creature guns, not playable flamers | ✔ table; ◇ untried in game |

## Summary for the run session

1. Fire geckos breathe fire through the rig's gun, as fire ants do (41 FNV
   creatures; needs a `--creatures-only --only nvgecko` rebuild).
2. Doors and water follow most of each rig race's creatures (table above):
   spore carriers and centaurs open doors, giant rats and nightstalkers
   swim, and no rig race keeps No Combat In Water. Giant ants, mantises
   and securitrons keep their majority; the few that disagree are listed.
3. Rushing is dropped by design; the centaur (100) and securitron (20× rush
   distance) lose the most.
4. Flies and No VATS Melee have no FO4 counterpart.
