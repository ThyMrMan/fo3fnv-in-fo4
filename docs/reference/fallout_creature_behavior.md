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
| **Can't Open Doors** | 563 | **every rig race takes its template's flags** (`rig/records.py:156`): 11 rigs on MoleratRace (Can't Open Doors, Tilt, No Combat In Water), 2 on ProtectronRace | ✔ |
| **Swims** | 190 | dropped; mole-rat rigs get No Combat In Water | ✔ |
| Flies | 77 (48 robots, cazadors, blowflies, ravens) | dropped; FO4 sets it only on VertibirdRace, the cazador is a ground actor held in the air | ✔ / ◇ harmless |
| Allow PC Dialogue | 170 | carried to the rig race | ✔ |
| Immobile | 50 | root speed 0 ([fo4_own_rig](../fork/fo4_own_rig.md)) | ✔ |
| Not Pushable / No Knockdowns / No VATS Melee | 25 / 7 / 10 | dropped (copied creatures keep only Essential, Respawn, PC Level Mult, Is Ghost, Invulnerable: `spike/actor_data.py`) | ✔ |

## Movement and attacks

| Behavior | FNV | Ours | Mark |
|---|---|---|---|
| Rushing | combat style rush chance: centaur 100, fire ant soldier 90, nightstalker 75, gecko 25–50, cazador and mantis 25, securitron 50 with RushingAttackDistanceMult 20 | dropped by design ([combat styles](../fork/fo4_pipeline.md#combat-styles)); rig races set no Charge attack, rig styles keep Charging off | ✔ |
| Dodging | style dodge chance → FO4 Dodge / Circle / Fallback (`combat_styles.py`) | FO4 rolls CSGD Dodge Threat Chance (style +0x48, lerp fCombatDodgeChanceMin 0 / Max 1; 0x101d560, roll at 0xf14c70); Circle and Fallback are dueling fields, not dodge. The clip comes from the IDLE tree under AACT `ActionDodge` 00042651 (11 roots; events `dodgeLeft` / `dodgeRight` / `dodgeBack`), so a rig dodges only with such an IDLE its graph knows; ours have none. FNV's gecko had no dodge clips either ◇ | ✔ / ◇ that DodgeThreat fires ActionDodge |
| Burrowing | none in FO3 / FNV | FO4 tunneling off by `DisableTunnelingKeyword` | ✔ |
| Ranged | inventory guns; style weapon restriction; clip by the gun's animation type | table guns in their own slots (`creature_rigs.json` `guns`), fired by ActionFireSingle/Auto; played: ants, centaurs, spore plants, securitron | ✔ |
| **Fire gecko breath** | `WeapNVFireGeckoFlame` / `…YoungFlame` on 41 CREA, 14 on the ranged-only `CSNVFireGeckoRanged` | **`nvgecko` has no `guns` entry**, though its folder has `2hlattackspin`, `2hlaim`, `2hlequip` clips | ✔ |

## Summary for the run session

1. **Fire geckos don't breathe fire**: 41 FNV creatures; the rig has the
   clips but no `guns` entry in `creature_rigs.json` (also "Not done" in
   fo4_spikes).
2. **Mole-rat template rigs can't open doors**: about 91 FNV creatures that
   open doors in FNV (spore carriers 58, centaurs 17, giant ants 10, mantis
   6). Lever: set or clear the race's Can't Open Doors from the CREA flag.
3. **Nightstalkers and giant rats (97) lose Swims** and gain No Combat In
   Water ◇ won't follow into water.
4. Rushing is dropped by design; the centaur (100) and securitron (20× rush
   distance) lose the most.
5. Not Pushable (11 spore plants) and No Knockdowns are dropped; Flies has no
   FO4 counterpart.
