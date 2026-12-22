# Ownership, trespassing, owned beds, doors and keys: Fallout 3 / New Vegas against Fallout 4

Who owns a cell, item or bed, when an actor is trespassing, who may pass a
locked door, and what our cells, references, locks and packages carry.
Theft, witnesses and bounties are in
[fallout_crime_and_aggression.md](fallout_crime_and_aggression.md),
lockpicking in [fallout_lock_hack_pickpocket.md](fallout_lock_hack_pickpocket.md).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only. `FalloutNV.exe`
1.4.0.525 (`references/fnv_decomp/src/`). Settings are written **plugin value
(exe default)**. FO4 rules were read in `Fallout4.exe` 1.11.240. `Fallout3.exe`
1.7.0.4 matches the trespass timer (0x872ad0), sleep refusals (0x713700) and
fValueofItemForNoOwnership 45 (0x7d7b24) ✔; its leveled-lock rule differs
(below), and sNoSitOnOwnedFurniture has no reader.

## Trespassing

| Rule | FNV / FO3 | Mark |
|---|---|---|
| Trespass ground | an owned cell, unless DATA Public (0x20) or Hand Changed (0x40) is set or its ownership global (XGLB) is nonzero (`TrespassCellView` 0x546da0, `tesobjectcell.cpp:23423`) | ✔ |
| Who trespasses | NPC owner: every other actor; faction owner: rank below the cell's XRNK (non-members −1) | ✔ |
| What NPCs do | a detecting observer starts a trespass package (`highprocess.cpp:~3505–3650`); in an **Off Limits** cell (record flag 0x20000) without warnings ◇ | ✔ / ◇ |
| Warning time | fAITrespassWarningTimer **(10)**; FNV has no iTrespassWarnings | ✔ |
| Sleep and wait | refused while trespassing (`sNoSleepTrespass`, `sNoWaitTrespass`) | ✔ |

FO4 (read in the exe) ✔:

- `IsTrespassing` (0x4c52e0): false with no cell owner, Public (0x20) or
  Hand Changed (0x40), for the owner NPC, or a faction member of rank ≥ the
  required rank; NPC_ actors only. Only the player (and teammates, tested
  as the player) is tracked (0xc82460): `sTrespassing` and a
  `TrespassPackage` carrying the owner and iTrespassWarnings.
- The owner (0xd41a73): in an **Off Limits** cell (record flag 0x20000,
  0x4cb790), or with no warnings left, the alarm at once; else a warning
  every fAITrespassWarningTimer **5 (10)** s. iTrespassWarnings is **0 (2)**
  in Fallout4.esm, so **vanilla FO4 never warns**.
- The alarm (0xc6e8f0) is a crime (type 2) against the owner faction with a
  bounty: `GetCrimeGold` (0xc8f540) reads the faction's CRVA Trespass
  (+0x96), or iCrimeGoldTrespass 5 when the faction's Use Defaults flag
  (0x1000) copied the settings in at load (0x646f84).

| Cells | FNV | FO3 | FO4 |
|---|---|---|---|
| Owned (all interior) | 158 | 51 | 47 |
| Owned, not Public or Hand Changed | 23 (Primm houses, Lucky 38 and Ultra-Luxe penthouses, Novac motel) | 15 (Megaton houses, Andale) | 27 |
| Off Limits | 1 (`ULPenthouse`) | 3 (Andale shed and basement, `TUStoreRoom`) | 1 |
| Can't Wait | 9 | 6 | 1 |

## Ownership

| Rule | FNV / FO3 | Mark |
|---|---|---|
| Owner test | the owner NPC; a faction member of rank ≥ XRNK; anyone while the ownership global is nonzero (0x546ca0, 0x502550) | ✔ |
| **Owned bed** | sleep refused (`sNoSleepInOwnedBed`), not a crime (0x5095b0); furniture likewise (`sNoSitOnOwnedFurniture`) | ✔ |
| Cheap or looted items | fValueofItemForNoOwnership **45**: in an owned cell, an item worth ≤ 45 or taken from a dead actor goes to the player (`actor.cpp:103417`) | ✔ code / ◇ meaning |
| FO4 | XOWN owner + a No Crime byte; fValueofItemForNoOwnership 45 the same rule (0xc79b32: a dead actor's drop is unowned, a living NPC's ≤ 45 goes to the player); **iCrimeStealDontCareValue 0 (3)**: an item worth ≤ it is the player's to take (0x562d00), so only 0-value items are free | ✔ |

Owned references: FNV 4,505 (faction 4,029, NPC 466; MISC 1,762, ALCH 814,
CONT 773, FURN 461, DOOR 64), FO3 2,288; owned beds FNV 204 of 1,488, FO3 227
of 836; XGLB on no reference or cell ✔.

**Ours**: references copy XOWN and XRNK with the owner remapped
(`spike/placement.py:144–158`); interior cells keep their owner but no XRNK
(`records.pack_cell`); DATA `& 0xFF` keeps Public and Hand Changed
(`spike/cell.py:1418`); `pack_cell` keeps the source CELL's Off Limits
(0x20000) and Can't Wait (0x80000) record flags (`spike/cell.py:1425`
passes `RecordFlags`, `spike/records.py:595` masks it with
`CELL_RULE_FLAGS`, line 29), e.g. Andale's basement 02DC03 and ULPenthouse
125AAD ✔. SetCellPublicFlag → `Cell.SetPublic`,
SetCellOwnership → `SetFactionOwner` / `SetActorOwner`, SendTrespassAlarm →
native ✔.

## Doors and keys

| Rule | FNV / FO3 | Ours | Mark |
|---|---|---|---|
| AI may pass a locked door | no lock; owns the source cell (and the destination is unowned or its own); owns the door; guard class allowed to ignore locks (`CanActorOpenDoor` 0x502310, `doorlock.cpp:232`) | FO4's path gate `PathingLockData` slot 2 (0x7a10d0): `IsAnOwner` (0x562c90: key holder, owner NPC, faction rank, teammates as the player, **and anyone when neither door nor cell has an owner**), else `CanPassDoor` (0x443c90): FNV's cell and door owner rules, an Alarm-package actor below level 255, the key, or the lockpick item on a non-key lock. A refused door is impassable to the path search; no warp code found | ✔ / ◇ |
| AI may unlock | holds the key, or the lock is not Requires Key and it carries the lockpick item (0x502450) | FO4 the same in `CanPassDoor`: the item is default object 4 Lockpick (0x30e7920, read at 0x4440dc), which DOBJ sets to `BobbyPin` 0000000A (LKPK) | ✔ |
| Leveled lock | level + actor level × fLeveledLockMult 1.5, cap 99. **FO3 truncates the mult to a whole number** (`cvttss2si` at 0x5e9b1b): level + **1 ×** the player's level, cap 99 ✔ | FO4 the same (0x2a35a0) | ✔ |
| Lock data | FNV 426 locked refs (242 doors), 103 Requires Key, 99 doors with a key; FO3 854, 33 leveled (fLeveledLockMult 1.5), 62 at off-tier levels 7/20/40/80/99 | XLOC level, flags and key (KEYM) copied (`cell.py:697–713`); inaccessible doors 254 | ✔ |
| Package Lock / Unlock doors | Lock at start / end / location, Unlock at start / end / location: FNV 17/9/24 and 21/18/11, FO3 14/7/13 and 17/17/13 | Unlock start and end kept as PKDT flags (`packages.SHARED_FLAGS`); Lock ×3 and Unlock at location set the copy's door input where its template has one ([below](#package-door-inputs)), else dropped | ✔ |
| Auto-close | FNV closes a door behind an NPC | `F3NV_DoorCloser` on every DOOR base ([door closer](../fork/fo4_pipeline.md#door-closer)), played | ✔ |

### Hand Changed: an NPC unlocking a door ends trespassing

FO4's only setter of cell flag Hand Changed (0x40) is the teleport-door
lock code (0x4cb6a0, through 0x2c2640) ✔: an NPC that **unlocks** the
locked doors of the cell it is in sets Hand Changed on the owned cells on
both sides; one that **locks** them clears it. `IsTrespassing` (0x4c52e0)
then reports no trespass in a Hand Changed cell. The NPC unlock or lock
runs from the package procedures UnlockDoors / LockDoors
(`BGSProcedureLock`), the PKDT flags Unlock Doors At Package Start (0x40)
and End (0x80), and `Actor.UnlockOwnedDoorsInCell`. The plugin's CELL DATA
is unchanged; the flag lives in the save.

Found by an in-game probe (D50): FO3's Andale basement 02DC03 and Billy
Creel's house 003A33 had runtime Hand Changed, the Megaton Armory not,
with DATA 0x0001 on all three.

### Package door inputs

FO3/FNV PKDT general flags (xEdit `wbPackageFlags`, `IsTES4FO3`) ✔: Lock
Doors At Package Start 0x8, End 0x10, At Location 0x20; Unlock Doors At
Package Start 0x40, End 0x80, At Location 0x100. FO4 keeps only 0x40 and
0x80 with that meaning. Of the templates our packages copy (`INSTANCES`),
three have a door input; each is now set from the source's own flags
(`packages.DOOR_INPUTS`, `Packages._doors`):

| FO4 template (vanilla instance) | Input | Instance value | Set to 1 by |
|---|---|---|---|
| Eat (V81CitizenEat7x4 1AE26C) | Unlock on Arrival? | 1 | Unlock At Location 0x100 |
| Sandbox (24674E) | Unlock on Arrival? | 0 | Unlock At Location 0x100 |
| Sleep (RailroadTiconSleep24x6 1B9EB0) | Lock Doors? | 0 | Lock At Start, End or Location (0x38) |

Sleep's Warn Before Locking? keeps the instance's 1. Lock flags on other
types, and Unlock At Location on templates other than Eat and Sandbox, have
no input and stay dropped. Before this, every Eat copy unlocked on arrival
(the instance's 1) and no Sleep locked.

Change, counted from the exports (upper bound, keys not checked): FO3 295
Eat copies stop unlocking, 7 Sandbox and 12 Sleep copies gain their input;
FNV 315, 4 and 20. Owned non-Public interiors no longer unlocked by an Eat:
FO3 `MegatonMisterBurkesHouse`, `ArefuKingResidence`,
`AndaleTheSmithsBasement`, `TUStoreRoom`; FNV none. Newly locked at sleep:
FO3's Megaton houses of Nathan and Manya, Lucy West, Moira, Billy Creel and
Lucas Simms; FNV none. Billy Creel's house is still unlocked by his own
Unlock At Start / End flags by day, as authored, and now locked by his
Sleep. A save keeps a cell's Hand Changed until an owner locks it again, so
the fix reaches new games only; a save from an older build keeps those cells
non-trespass, and no runtime cleanup is planned (decided 2026-12-17). A test of
the fix has to load a checkpoint saved on the new build.

## Summary for the run session

1. **Off Limits and Can't Wait are kept** (FNV 1 + 9 cells, FO3 3 + 6):
   `records.pack_cell` passes the CELL `RecordFlags` 0x20000 / 0x80000
   through (`spike/records.py:595`).
2. **Cell Required Rank (XRNK) is dropped** (FO3 1 cell).
3. **Package Lock-door flags reach only a Sleep's Lock Doors?** (FNV 50, FO3
   34 packages; Unlock at location 11 / 13 reach an Eat's or Sandbox's Unlock
   on Arrival?); elsewhere FO4 has no flag or input, so they are dropped
   ([package door inputs](#package-door-inputs)).
4. **FO4's door gate is FNV's plus one rule**: a locked door with no owner
   on the door or its cell is open to every NPC's path (0x562c90 returns
   its 4th argument inverted when nothing owns the ref; the path gate passes
   0, 54 of 67 callers do the same).
   Quest barriers that FNV kept shut by the lock alone (an unowned locked
   door, no key) leak in FO4; give such doors an owner. No warp past a
   refused door was found (fo4_target R14 unproven).
5. FO4 keeps FNV's guards-in-alarm and NPC lockpicking rules; FO3's
   off-tier lock levels (62) matter only at 255 (Requires Key).
6. **Vanilla FO4 never warns a trespasser** (iTrespassWarnings 0): the
   owner raises the alarm at once, while FNV warns for 10 s. Lever: set
   iTrespassWarnings in our plugin if FNV's warnings are wanted.
7. **FO3's 33 leveled locks get harder 1.5× faster in ours**: FO3
   truncates fLeveledLockMult 1.5 to 1 (level + player level), FO4 uses
   × 1.5. Lever: fLeveledLockMult 1.0 in an FO3 plugin's GMSTs.
