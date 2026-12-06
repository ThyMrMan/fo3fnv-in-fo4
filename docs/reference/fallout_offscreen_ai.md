# NPCs away from the player: process levels, offscreen travel and persistence

How New Vegas runs actors that are not near the player, how they travel
while unseen, and which actors exist offscreen at all, against ours.
Package picking is in [fallout_ai_packages.md](fallout_ai_packages.md),
cell reset in [fallout_leveled_lists.md](fallout_leveled_lists.md#respawn).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/fallout/ai/`). `Fallout4.exe` 1.11.240: process
levels below; how FO4 picks an actor's level was not read ◇.
`Fallout3.exe` 1.7.0.4 has the same defaults (iLowProcessingMilliseconds 2,
iAINumberActorsComplexScene 20) and patrol timing (0x881a90, 0x881ec0) ✔;
its process-level intervals were not read ◇.

## Process levels (FNV)

| Rule | Source | Mark |
|---|---|---|
| **The level comes from the actor's cell**, not a distance: a buffered (loaded) cell high or middle-high, a cell with extra data middle-low, else low; unchanged while the player sleeps or waits | 0x9334b0 (`mobileobject.cpp:1135`) | ✔ |
| Middle-high updates every 0.15 game hours, middle-low every 0.3, low once an hour | `processlists.cpp:9303, 8901, 1577` | ✔ |
| Low pass budget iLowProcessingMilliseconds 2 a frame, resumed where it stopped; throttled below 50 fps | `processlists.cpp:1536, 9849` | ✔ |
| No cap on high-process actors (iAINumberActorsComplexScene 20 caps a nearest-actor cache) | `processlists.cpp:3655` | ✔ |
| A complex scene stops low and middle-low updates | ◇ the flag is `SetSceneIsComplex` | ◇ |
| Each hour slept or waited runs every non-high list with a 3600 s step | `playercharacter.cpp:21008` | ✔ |

## Process levels (FO4)

| Rule | Source | Mark |
|---|---|---|
| Four lists: high, low, middle-high, middle-low (ProcessLists +0x40 / +0x58 / +0x70 / +0x88, CommonLibF4), run by one update | 0xda8d20 (ID 2233998) | ✔ |
| **Middle-low** updates when the game hour has moved **0.15 ÷ a calendar value** (◇ the timescale; about 1.35 real seconds at 20) since its last update, on a midnight wrap, or when sleep or wait skipped time; **low** the same with **0.3** | loops 0xda98f5 (list +0x88), 0xdb8e11; constants 0x2929418 / 0x2929434 | ✔ code; ◇ the divisor |
| Frame budget fProcessListsUpdateTimeMax **2** at ≥ fProcessListsUpdateHighFrameRate 30 fps, Min **0.5** below LowFrameRate 20, between them fps ÷ 50 × 2.5 (◇ milliseconds); iLowProcessingMilliseconds has no direct reader ◇ | 0xda9073–0xda909c | ✔ |
| An actor on the wrong list is flagged (+0x134 \|= 0x400) and moved | 0xda9a90, 0xdafc00 | ✔ |
| High and middle-high run every frame; the level follows the cell as in FNV (a kCellMidLowProcess extra exists) | — | ◇ |

## Offscreen (FNV)

| Rule | Source | Mark |
|---|---|---|
| Packages run at low process for actors in memory: sandbox, guard, patrol, activate, acquire, alarm…; sleep and eat only log | `LowProcess::Update` 0x90ad40 | ✔ |
| **Travel is simulated walking on the navmesh** at the actor's speed, changing cells at load doors; it appears where it has got to | `UpdatePathMovement` 0x9ea8a0 (`virtualactorpathhandler.cpp:603–695`) | ✔ |
| Patrol jumps to the next point when neither cell is loaded or the player rests, charging the time | `lowprocess.cpp:1264–1309` | ✔ |
| **Catch-up**: on a package change the actor is placed at the package location (Find, Follow, Eat, Sleep, Wander, Travel) | `SetMobileObjectState` 0x90c3e0 (`lowprocess.cpp:666–833`) | ✔ code, ◇ callers |
| After loading a save, low actors resume with their clock 0.5 h back | `mobileobject.cpp:943` | ✔ |
| Non-persistent actors are not in memory once their cell unloads: no schedule | engine design | ◇ |

Persistent placed actors: FalloutNV.esm ACHR 3,056 of 3,386, ACRE 890 of
2,999; Fallout3.esm 1,747 of 2,154 and 613 of 3,349 ✔.

FO4 exe defaults ✔ (`skyrim_xref.py --setting-search`): iLowProcessingMilliseconds
2 (no direct reader; the fProcessListsUpdateTime\* budget above), bRunMiddleLowLevelProcess 1, **bDisableUnloadedPaths 0**,
fSceneFillerTimeOffscreenBeforeReposition 4 s. bDisableUnloadedPaths' one
reader (0x1e08c00, in the path-request check 0x1e08bb0) refuses a request
whose start and goal navmesh are both unloaded; at 0 **FO4 plans paths over
unloaded navmesh** ✔. An unloaded actor's path goes to
`MovementAgentPathFollowerVirtual` (vtable 0x28a1150), whose update
(0x1e8a750 → 0x1e8ae60) **steps the position along the navmesh path by speed
× elapsed time**, messaging each path node it passes (doors), until it is
within the goal radius: no arrival-time estimate and no jump ✔. The set is
picked by **process level, not by loading**: high process uses the loaded set
(0xdc7fa0), every other level the virtual one (0xdc8050, 0xc9ab5b–0xc9ac36);
during sleep and wait every high-process actor is switched to the virtual
set and back (`PlayerSleepWaitMovementControllerAdapter`, 0xc2f5c0 /
0xc417e0) ✔. The controller update (0xc66160 → 0xc66910) has three callers:
the player, a per-actor job over actors in **attached** cells with loaded 3D
(0xdb9c00, filter 0xdbce90), and fast travel (0xda9ee0) ✔. So actors move
while their cell is attached; in a detached cell nothing steps them until
catch-up ◇ (no other caller found; the job's own caller not traced).

**Catch-up** ✔: FO4's MoveToPackageLocation (0xcefbc0) places an actor at its
package's location. When the player enters an interior, the post-load
callback (0x46b830 → 0xda8480) runs it for every live, enabled actor of the
cell; it also runs on game load (0x2d5b20) and on other per-actor paths
(0xcaabb0, 0x50fcb0, 0xdaa1d0). The interior pass skips an actor sitting in
furniture (middle-high +0x478 is its furniture marker index, −1 when none;
cleared on getting up, 0xd31030) ✔. No blanket exterior catch-up was found ◇.

## Ours

| Rule | Ours |
|---|---|
| Persistence | FNV's flag exactly (`npcs.py` placed actors; exterior persistent actors in the worldspace's persistent cell, `exterior.py`); REFRs persistent if FNV's, teleport doors, radios, gated imposters (`cell.py`) ✔ |
| Package markers | persistent world-cell markers packages name are added outside the build (`named_refs.py`) |
| **Scoped builds** | only actors in built cells are placed: an actor outside the build never exists, so it never walks in; interior targets and named actors are not pulled in ◇ |
| Offscreen pathing | NAVI written (`cell.py`, `navmesh.py`); FO4 plans unloaded paths over navmesh ✔, so our NAVI connections carry offscreen travel |
| Catch-up, patrol jump | FO4's own: interior actors placed at their package location on the player's entry and on load ✔; offscreen travel stepped over our NAVI ✔; no patrol jump found |

## Summary for the run session

1. **In a scoped build, scheduled NPCs from unbuilt cells never arrive**:
   they are not placed. Expected for a scoped build, but a missing NPC there
   is not a package bug.
2. If FNV NPCs stall offscreen, suspect our NAVI connections: FO4 plans
   unloaded paths over navmesh (read in the exe), so a broken edge link
   between cells refuses the path.
3. FNV places an actor at its sleep or eat spot when it picks the package
   offscreen; FO4 walks it there over the navmesh while unloaded and places
   interior actors at their package location when the player enters (read
   in the exe). An exterior actor whose path fails stays where it was.
4. `skyrim_xref.py --setting-search` now finds FO4's INI settings (it
   missed names whose first byte followed a non-zero byte, and any search
   for the middle of a name).
