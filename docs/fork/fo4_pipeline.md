# FO4 pipeline: from the spike to the whole of FNV

Design only; status is in [ROADMAP.md](ROADMAP.md). This is the
[decision point](fo4_spikes.md#decision) the spikes were building to: the
spikes proved each piece on Doc Mitchell's house and a 3×3 block of
Goodsprings; this plan turns them into a converter for whole plugins.

## Contents

- [Scale](#scale)
- [Is this the right base?](#base)
- [The pipeline](#pipeline)
- [Before the pipeline: build and research](#before)
- [Record census](#census)
- [Speed](#speed)
- [Stability](#stability)
- [Order](#order)
- [Parked](#parked)

## <a id="scale"></a>Scale (measured 2026-10-10)

| | Spike | FalloutNV.esm |
|---|---|---|
| Exterior cells | 9 (one 3×3 block) | 16,397 in WastelandNV; 4,097 each in TheStripWorldNew, WastelandNVmini, Lucky38World |
| Interior cells | 1 + QASmoke | 388 |
| References | ~1,500 | 165,148 exterior + 142,562 interior REFR; 3,386 ACHR; 2,999 ACRE |
| Placed base records | a few hundred | 13,073 (6,414 STAT, 1,722 NPC_, 1,095 ACTI, 650 CONT, 604 CREA, 403 LIGH, 316 DOOR …) |
| Distinct placed models | ~300 | 7,428 (6,282 of them STAT) |
| NAVM / LAND | 1 / 9 | 4,771 / 29,363 |
| QUST / NPC_ / CREA records | 5 / a few / 2 | 436 / 3,816 / 1,578 |

## <a id="base"></a>Is this the right base?

Yes: grow the FO4 converter on this repo's own stack, but not on the spike's
`cell.py`.

**What already exists here.** The Skyrim converter this repo was copied from
already converts all of FalloutNV.esm, every worldspace and interior, at
full scale. Several parts of it are shared with the FO4 path:

- the neutral export (`fo3fnv_export`);
- the shared readers (`MasterExport`, folder tables, each file read once a
  run);
- the stable-FormID writer (`derive_formid`, `reserve_source_ids`);
- worker pools with containment and the machine-wide heavy-job lock;
- the FNV navmesh repack, with authored edge links between cells
  (`navm_falloutnv.py`);
- the script front end (already emitting FO4 Papyrus, 99.9% of FNV's
  scripts compile);
- dialogue unlock plans and the condition remaps;
- the versioned caches.

The spike layer (`fo4_import/spike`, 6,700 lines) holds the FO4 knowledge:
record layouts, the NIF/BGSM/BGEM writers, Elric, FaceGen, scenes, XDI
menus. The pipeline is the Skyrim pipeline's shape with the spike's FO4
knowledge moved into per-record-type converters.

**Alternatives considered:**

| Option | Verdict |
|---|---|
| **Mutagen (C#)**, strongly typed plugin read/write | It covers Oblivion, Skyrim and Fallout 4 (the FO4 package is still alpha) but not FO3/FNV, so it could replace only our FO4 writer, which already works and is tested. It would mean rewriting the spike in C# and losing the shared Python stack (script converter, dialogue plans, navmesh, export). No |
| **xEdit scripting** (the [fnv-to-fo4](research/fo4_target.md#fnv-to-fo4) approach) | Pascal scripts run inside xEdit: slow at 300k references, hard to test, and that project stopped before actors, quests and navmesh. No |
| **nifly / PyNifly** (C++ NIF library, FO4 read and write) | Our NIF writer rebuilds 32,397 vanilla meshes byte for byte and handles what nifly does not (FO4 collision). Keep ours. nifly is the fallback if a measured mesh-speed problem can't be fixed in numpy |
| **Hand-made ports** (Fallout 4: New Vegas, Project Mojave) | Not converters. They are the modlist's job: replacements laid over the converted world ([direction](fo4_replacements.md#direction)) |
| **The engine's own tools** for engine-made data | Yes, as pipeline stages: the CK for FaceGen (`-ExportFaceGenData`, used until our own FaceGen replaced it on 2026-11-24), precombines and previs (`-GeneratePreCombined`, `-GeneratePreVisData`, automated by PJM's scripts, which need CK Platform Extended); xLODGen for terrain LOD (it supports FO4) |

## <a id="pipeline"></a>The pipeline

Stages, each scoped and cached on its own so a fix rebuilds only its stage:

1. **Export:** shared, unchanged.
2. **Index:** read the export once into the shared readers. These are
   references bucketed by cell, bases by type, and the cross-reference
   graph. The spike parses `REFR.txt` (308k records) several times a build.
3. **Records:** one converter per FNV record type over the whole plugin
   (and its masters), writing one FO4 plugin per FNV master.
   - FalloutNV.esm becomes its own FO4 master, and each DLC its own plugin.
     Records keep FNV's object id, and two masters would collide in one
     file.
   - Region filtering is a scope on this stage, not a separate code path.
4. **Assets:** meshes, materials, textures, trees, sounds and voice, each
   keyed by its source file and converted once into a cache. Collision
   (our physics writer; Elric until 2026-11-24) and BA2 packing run on the
   cache's output.
5. **Scripts:** the existing FO4 target, compiled incrementally.
6. **Engine passes:** FaceGen (ours; the CK's until 2026-11-15), LOD (terrain, then objects), then
   precombines and previs last, since any change to a cell's statics
   makes them stale.
7. **Pack:** BA2s per plugin.

## <a id="skeleton"></a>The skeleton (built 2026-10-10)

```bash
py -3.14 -m fo4_import.pipeline.run --export export/FalloutNV.esm --out <Data>/FalloutNV.esm --data <Data> --scripts temp/fo4_scripts/FalloutNV.esm --world WastelandNV --around -18 0 --radius 1 GSDocMitchellHouse
```

`fo4_import/pipeline/` runs the spike's converters (`spike.cell.build`)
with the pipeline's infrastructure under them. It replaced the spike's own
command line.

- **The export read once** (`export_index.export_records`): the spike's
  74 parses (several files read two or three times) became one per type
  file.
- **A mesh cache** (`mesh_cache.cached_convert`). A converted mesh is kept
  under `output/fo4_cache/meshes`.
  - Its key: the source NIF's bytes, the call's pose and animation flag,
    the winding-repair switch, and a code tag. `code_tag` is a SHA-1 over
    the converter's source and every repo module it imports (42 files), so
    no version is bumped by hand.
  - An entry also keeps each FNV texture's size and time; a changed
    texture is a miss.
  - `mesh_cache.warm` fills it first in worker processes, from the meshes
    of the bases the scope places (`run.scope_models`).
- **An Elric cache** (`elric_cache.process`, until 2026-11-24, when our
  physics writer replaced Elric: [seam](fo4_hknp_writer.md#seam)). Elric's
  output was kept per pre-Elric NIF, keyed by its bytes and a SHA-1 over
  Elric's exe, DLLs and settings; a NIF Elric crashed on was remembered as a
  crash.
  - Elric writes uninitialized bytes into its physics: two fresh builds
    differed in 162 of 946 files, only inside `bhkPhysicsSystem` (32 bytes
    in `flamerfuel.nif`, 3 in `woodplanks01nv.nif`). Our own blocks were
    identical. With the cache, every rebuild after the first is byte for
    byte the same.
  - Elric runs as one instance. Four at once never finished: no CPU after
    nine minutes.
  - <a id="held-meshes"></a>*Only finished NIFs reach the data folder.*
    A NIF with Havok input is held in memory (`elric_cache.write_mesh`)
    until `finish()` writes its finished bytes, and only when they
    changed. Each build used to write every Havok NIF twice, first
    pre-Elric, a form FO4 cannot load. Played (2026-10-21): during a build
    that rewrote 2,139 meshes, a game left running drew the red "!"
    missing-model marker on Primm's fence beams and utility poles, though
    the files were whole afterwards. Code reading a mesh the build just
    made uses `mesh_bytes()`.
  - <a id="stale-files"></a>*Stale meshes, materials and clips (built
    2026-10-21).* A mesh, material or idle clip a build stops making
    stayed in the data folder (the encoder probe's clips, worn meshes
    renamed, meshes of cells a region no longer covers). `stale_files`
    lists what a build made under `Meshes/fnv`, `Materials/fnv` and the
    plugin's clip folder (every writer there rewrites its file or, holding
    its bytes, touches it, so files dated from the build's start) beside
    the plugin as `<plugin>.files.txt`; the next build of that plugin
    deletes what the last list named and the new one does not, unless
    another plugin's list names it (a DLC build shares these folders). No
    earlier list, nothing deleted. FaceGen and voice keep their own
    pruning; scripts and textures are not covered.
    A DLC build, in its own data folder, also covers `DLC_ROOTS`:
    `Meshes/Actors` (its rigs and 1st-person clips), `Meshes/Terrain`,
    `Textures/Terrain`, `Textures/fnv`, `Textures/Effects` and
    `LODSettings`. Two Dead Money and Honest Hearts builds rewrote every
    file there; only `Scripts`, the sound archive and `Music` kept older
    files. Before this, files a DLC build stopped writing stayed and got
    deployed: game creature rigs (before `Rigs.shipped`) and Honest Hearts'
    region-only WastelandNV LOD (before
    [no master LOD](fo4_plugin_layout.md#dlc-lod)). The game build keeps
    `ROOTS` alone: its `Meshes/Actors` and `Meshes/AnimTextData` hold
    thousands of files a build does not rewrite (the Creation Kit's
    animation data is regenerated only when its key changes).
    `tools.release.fo4_deploy --plugin` deploys a DLC from its list.
  - <a id="game-plugin-copies"></a>*The game's plugins in a DLC folder
    (built 2026-11-29, not played).* Only the game's build writes
    `FalloutHelpers.esl` and `CleanroomUI.esl` (the helpers stage). All 14
    DLC mod folders (9 FNV, 5 FO3) held Nov 28 copies, and the FNV profile
    ranks each DLC above its game, so Classic Pack's stale helper hid 0.18's 0xC04 to 0xC06 from
    every plugin. Lonesome Road's reference check read its own copy first
    and failed on its three UseWeapon packages (6 references to 0xC06).
    A DLC or mod build (`builder.built`) now deletes either file from its
    own folder when a built master's folder holds one
    (`build_finish.drop_game_copies`, counted as "game plugins an older
    build left here, removed"). A folder shared with the game, or one
    holding the only copy, is left alone.
- **Scripts compiled only when changed.** `script.compile_into` stages the
  needed scripts in a folder that stays put
  (`output/fo4_cache/script_stage`) and compiles through the corpus gate's
  incremental compiler (`tools/script/compile_papyrus.compile_fallout4`),
  in parallel batches. Its state file sits in the data folder's `Scripts`.
- **Voice files kept.** Lines' FormIDs no longer move, so a `.fuz` that
  exists is kept (sounds already were).

**Measured** (the 3×3 block and Doc's house):

| Build | Time | Plugin |
|---|---|---|
| Spike, before | 362 s | (reference) |
| Pipeline, empty caches | 168 s (389 meshes converted in 26 s on all cores) | byte-identical to the spike's |
| Pipeline, rebuilt | 108 s (meshes ready in 8 s, 0 of 440 scripts recompiled) | byte-identical, every mesh too |

Profiled, the spike spent 267 of its 592 profiled seconds in collision
(the shared winding repair, `collision_winding.py`, pure Python), and 113
in the Papyrus compiler. The winding repair now hands each rule only the
render faces that could decide it: the same verdicts, 6.4x less CPU on the
block's meshes, 16 s instead of 26 s to convert them all
([render oracle](../commentary/asset_convert_collision.md#the-render-oracles-grids)).
What a rebuild still spends, profiled:

- outfits and the test chest's armor fitted again every build (38 s);
- the export parse (21 s);
- texture copies and spec maps rewritten (18 s);
- Elric's read and graft over every mesh (15 s);
- voice (29 s, now skipped for existing files).

## <a id="converters"></a>Per-type converters and the region scope (built 2026-10-10)

**Converters.** `fo4_import/pipeline/converters.py` holds `PLACED`: each
FNV base type a reference can place, mapped to the cell builder's
converter for it. `CellBuilder.base()` dispatches on that table instead of
its chain of type checks.

| Converter | Types |
|---|---|
| `record` (its FO4 record; `_make`) | STAT, MSTT, SCOL, LIGH, DOOR, FURN, ACTI |
| `readable` (`spike.readables`, [below](#readables)) | BOOK, NOTE, TERM |
| `idle` (a vanilla idle marker) | IDLM |
| `pickup` (the FO4 item, else a static) | ALCH, AMMO, WEAP, ARMO, KEYM |
| `item` (`spike.items`) | MISC, CONT |
| `tree` (a static from the SpeedTree) | TREE |
| `sound` (a sound marker) | SOUN |

The census tool's new `Placed` column reads the same table, so it can't
disagree with the code. A type gets its own converter by adding a builder
method and pointing its entry at it; a stand-in type leaves
`STATIC_STAND_INS` when it does. The record types that aren't placed
(quests, dialogue, packages, NPCs) came next, built for the spike's cell
quests and stand-ins only until [quest scope](#quest-scope) and
[NPCs](#npcs).

**Region scope.** `--region X0 Y0 X1 Y1` builds any rectangle of a
worldspace's cells (`exterior.Exterior` takes the two corners).
`--around X Y --radius R` remains as the square shorthand.
`--region -19 -1 -17 1` is the spike block, and it builds the same plugin
byte for byte as `--around -18 0 --radius 1` did.

**Growing the area moves nothing.** A 5×5 build (`--region -20 -2 -16 2`):
25 cells, 5,102 records, no FormID duplicated, built in 147 s with the 3×3
block's meshes cached. Every one of the 3×3 build's 3,772 records keeps its
FormID, type and EditorID in it. The first try found two that didn't: a
static collection's part base took a hashed id when it was first reached
as a part, and FNV's id when first placed by itself. A part's base now
always takes FNV's id. That moved the block's 20 part-only bases once.

## <a id="exterior-navmesh"></a>Exterior navmesh (built 2026-10-10)

`spike/navmesh.py` converts every navmesh in the build in one pass: the
interior's and each exterior cell's. An exterior navmesh goes in its cell's
temporary group. Its pathing cell is the worldspace plus the grid, stored
Y then X as in all 7,113 of Fallout4.esm's exterior navmeshes. One NAVI
override registers them all.

**Edge links.** FNV's NVEX links a triangle's edge to a triangle in a
neighboring navmesh (type, navmesh, triangle), and so does FO4's NVNM. FO4
adds one byte: which edge of the linked triangle faces back. A census of
Fallout4.esm's 283,269 links:

- Where the two edges share both ends, the byte is the shared edge in
  207,727 of 207,776.
- Most of the rest are borders split differently on each side. The edge
  nearest the middle of the linking edge matches vanilla's byte in 269,093
  of 269,278 portal links, and 13,080 of 13,991 ledge links.

`facing()` uses that nearest-edge rule. Link types (portal, ledge up,
ledge down) are the same in both games and carry over. A link to a
navmesh neither in the build nor in its [masters](#navmesh-master-links) is
dropped and its edge left open, as before. A NAVI entry lists the navmeshes its navmesh links to; vanilla's
do in 5,882 of its 7,113 exterior entries (962 of the rest also list
preferred links, which FNV doesn't author).

**Measured.**
- Goodsprings to Primm (x −21…−10, y −16…4): 252 cells, 370 navmeshes,
  8,501 FNV links, 8,065 kept (the rest leave the rectangle), in 0.5 s.
  Of the 8,045 portal links kept, 7,951 have the linking edge's middle
  within 1 unit of the facing edge (256 share both ends).
- The spike block (`--region -19 -1 -17 1`): 17 exterior navmeshes added
  with 340 links, all to navmeshes in the plugin. Against the previous
  build only the NAVI record changed; nothing else moved.

### <a id="navmesh-master-links"></a>Links into the masters' navmeshes (2026-12-13, built that day, not played)

An add-on's build writes only the cells its plugin touches, and `linked()`
kept a link only to a navmesh in the same build. So each navmesh at the rim of
those cells lost its links to the game's own navmeshes beside it. Its changed
bytes also kept it from being pruned as the game's own copy, and its NAVI entry
replaced the game's: FO4's loader (0x782310) overwrites an earlier plugin's
entry whole. NPCs could no longer path from those cells into the next ones,
near or far. `_navmesh` now passes the built masters' navmeshes beside the
build too, read for their triangles and never written.

Links cut per add-on before the fix, counted over the cells each edits:

| Add-on | Links cut | Navmeshes | Of them unchanged from the game's |
|---|---|---|---|
| Broken Steel | 4,932 | 310 | 197 |
| Old World Blues | 1,013 | 48 | 48 |
| The Pitt | 286 | 42 | 25 |
| Lonesome Road | 197 | 9 | 9 |
| Point Lookout | 143 | 9 | 1 |
| Zeta | 63 | 1 | 1 |
| Anchorage | 57 | 7 | 1 |
| Honest Hearts | 20 | 1 | 1 |
| Dead Money | 15 | 3 | 3 |

FalloutNV.esm and Fallout3.esm lose none but 96 of FNV's own that name a
triangle the linked navmesh doesn't have. Bethesda's add-ons keep such links:
Far Harbor's 33 changed game navmeshes hold 1,554 into the game's, and its
NAVI lists 2,645 entries, only its own and those it changes.

### <a id="navmesh-islands"></a>Island outlines (2026-12-13, built that day, not played)

Each game's data marks at most one navmesh of a cell as its main one; the
others are islands, and their NVMI carries a simplified outline (bounds,
triangles, vertices). FO4 needs it to place an NPC in a cell that isn't loaded
(0x1df0cc0): the island whose outline holds the position, else the nearest
island close by, else the last navmesh in the cell's list that isn't an island
and has a link. We wrote no outline and no Is Island flag, so every position in
such a cell fell to that last one, wherever it was, and a far-off NPC's path
started or ended on the wrong navmesh. `nav_islands.py` copies FNV's outlines
(the same data, triangles before vertices in FO4), each navmesh's from the
newest plugin that lists it.

| | Cells with navmeshes | With several linked ones | Islands |
|---|---|---|---|
| FalloutNV.esm | 3,085 | 949 | 1,687 |
| Fallout3.esm | 3,572 | 1,377 | 3,626 |
| HonestHearts.esm | 226 | 151 | 359 |
| OldWorldBlues.esm | 157 | 83 | 189 |

No cell has two linked navmeshes that aren't islands. 363 of FNV's outlines
are bounds alone, which the engine takes as a box. FO4 keeps 255 vertices and
255 triangles of an outline; the largest has 220 and 243. Vanilla: 4,484 of
Fallout4.esm's 7,799 entries are islands.

### <a id="navmesh-cover"></a>Navmesh cover (built 2026-11-30, not played)

`spike/nav_cover.py` turns FNV's cover flags into FO4's cover edges. Before
this the build copied FNV's flags as they were and wrote no cover array.
FO4 reads that field as a mask of the edges that have cover, so 1,894 FNV
and 4,507 Fallout 3 navmeshes named cover edges with no entry behind them,
which the CK calls invalid and removes.

**FNV.** A triangle's cover flags hold a 4-bit value and two end bits for
edge 0-1 (bits 0 to 5) and edge 1-2 (6 to 11). Value 0 is an open edge, 1 a
wall with no cover, 2 a ledge, 4 to 14 that many 16-unit steps, 15 the
tallest. NVCA is exactly the list of triangles with a value of 2 or more, in
order, in all 4,771 FNV and 7,198 Fallout 3 navmeshes: it adds nothing to
NVTR, so the converter reads NVTR and an export from before NVCA was dumped
needs no re-export. The end bits mark where the actor can step out. Over
FNV edges with one neighbor at each end, bit 0x10 alone has no cover next
to the edge's first vertex 1,091 + 1,069 times against 425 + 304; bit 0x20
alone is the mirror (1,136 + 1,092 against 421 + 310).

**FO4** (Fallout4.esm: 7,349 of 7,894 navmeshes, 1,145,167 cover edges,
553,744 mappings; field masks from CreationKit.exe's descriptor table at
RVA 0x3C6CCD8, `bsnavmeshcoveredge.cpp`):

| Part | Meaning |
|---|---|
| triangle cover flags | bit per edge with cover (0 to 7 in all 3.66 million triangles) |
| mapping | `triangle << 2 \| edge`, then the cover edge's index (xEdit names them the other way round). The mapped edges equal the flagged ones in 7,642 navmeshes |
| cover edge, vertices | left then right as the actor faces the wall: the triangle's edge reversed |
| data bits 0, 1 | that vertex is a position along the mapped edge (0 to 65535), where vanilla splits an edge by height |
| bits 3-7 | height in 8-unit steps; 2 is a ledge, 6 to 30 heights, 31 the tallest. Nothing else occurs |
| bits 8-10, 11-13 | height joined at the left, right end in 32-unit steps, at least 1, 0 for none. Always `max(1, min of the two >> 2)` inside a chain (962,677 of 962,677) |
| bits 14-16, 17-19 | distance to step out for a line of sight, left and right, 8-unit steps rounded up, 0 to 6 ("LOS Distance" in the CK's print) |
| bits 20, 21 | right and left, on 5% of edges; not identified, written 0 |
| bit 31 | first edge of a chain |

So FNV value 4 is height 8, 15 is 31, 2 stays 2. Each FNV edge becomes one
cover edge with whole vertices; vanilla also merges and splits edges from
its own height scan, which FNV's data can't give. An end bit becomes a step
out of 1, vanilla's most common (366,616 of 586,504 left distances); FNV
authors no distance. An edge joined to another triangle or navmesh is left
out, as the CK asserts on it (66 of FNV's 15,943, 343 of Fallout 3's
61,361). An edge whose link leaves the build is open, and keeps its cover.
Third edges have no cover in FNV's format.

Measured over the work exports: FalloutNV.esm 15,877 cover edges in 1,657
navmeshes (9,836 chains), Fallout3.esm 61,018 in 3,913 (40,380). Navmesh ids
are unchanged.

### <a id="navmesh-height"></a>Triangle Height (built 2026-11-09, not yet played)

FO4's triangle has a Height float that FNV lacks. In Fallout4.esm it is
the measured headroom: 104,134 of 104,984 sampled interior triangles are
finite (median 208), and only 850 are FLT_MAX. Of 36,247 triangles with
another floor above them, Height stops short of that floor in 99%
(median 75 units short, 25th percentile 65). We used to write FLT_MAX on
every triangle. Then a lower floor's triangle claimed the whole column
above it, and an actor placed on the floor above was set down on the
floor below on load (the Tops cashier, placed on the 2nd floor, stood on
the 1st).

`navmesh.heights` finds, for each triangle, the lowest other navmesh
triangle in its cell that overlaps it in x, y (by more than `TOUCH`, so
floors meeting at an edge don't count) and whose center sits more than 128
units higher. Height is that rise less 64 (`FLOOR_GAP`). A triangle with
nothing above it keeps FLT_MAX.

**Over any part, not just the center (2026-11-24, not yet played).** The
first version tested only floors over a triangle's center. FO3's Stockholm
stands on a 7-triangle navmesh island on Megaton's gate (`0005A7B0`, Z
13654–13664). The ground triangle under him (`0005A7AF` triangle 44, Z
12960–13000, 269 × 733 units) has its center outside the perch, so it
kept FLT_MAX, and he loaded on the ground at the gate. It is now 520. The
overlap test runs only on pairs whose bounding boxes overlap and that rise
a floor (`_overlaps`, a separating-axis test). On 400 Fallout3.esm cells
(183,033 triangles): 14,535 Heights change, 6,469 of them from FLT_MAX;
762 drop under 150 (all at least 64), where 520 were under 150 before.
The step took 5.0 s against 3.2 s.

## <a id="interiors"></a>Interiors reached by doors (built 2026-10-10)

A build now includes every interior a door leads into, not just the named
cell (`spike/interiors.py`). Starting from the exterior block's doors and
the named cell's, each door's partner door names a cell. When that cell
is an interior, it is built and its doors are followed in turn. Doors into
another worldspace, or into exterior cells outside the block, are not
followed. A door that leads out of the build still leads to a stand-in in
QASmoke.

<a id="cell-rules"></a>**Off Limits and Can't Wait (fixed in code 2026-12-04, not built;
[D50](fo4_found_differences.md#d50)).** `records.pack_cell` keeps an
interior's record flags Off Limits (0x20000) and Can't Wait (0x80000), the
same bits in FO3/FNV and FO4 (xEdit). Before, every interior was written with
record flags 0. FNV sets them on 10 interiors (`ULPenthouse` Off Limits;
`Gomorrah00`/`01`, `HooverDamExt`, `HiddenValleyBunker1` and 5 more Can't
Wait), FO3 on 9 (`AndaleTheWilsonsShed`, `AndaleTheSmithsBasement`,
`TUStoreRoom` Off Limits; `Vault101a`/`b`/`d`, `RepDaveCapitol`, `PPurity01`,
`PFallsEulogysPad` Can't Wait); no exterior sets either. The trespass warnings beside them are
[carried settings](fo4_combat_feel.md#carried-settings).

**Interiors a script reaches (2026-10-31).** The Lucky 38's Control Room
(Mr. House's screen) and basement have no door in: the elevator doors' script
(`Lucky38ElevatorDoorScript`) MoveTos markers there, and the casino's trigger
script names the Control Room. They were left out, and with them
`NVCRMrHouseSCRIPT` and `Lucky38UpgradeSecuritronsSCRIPT` (VDialogueMrHouse
20, VMQ02 15, VMQHouseFail 1, VMQYesMan01 80 unreachable in the preflight).
A placed object whose base's script names a reference (SCRO) in another
interior now leads there as a door does (`interiors.script_links`). The
whole map gains 8 interiors: the Control Room and basement, Hoover Dam,
Gomorrah's second floor, a sewer, and three holding cells scripts move
actors into and out of (`RandomEncounterNPCs`, `FreesideNPCDump`,
`DummyVESVEFRCell`). Nothing leads into `Lucky38Penthouse`, and nothing
should: it is FNV's unused early test cell (256 references, no door, its
one actor `MrHouseOUTDATED`; the Fallout wiki calls it an early test map).
The real penthouse and lounge are the `Lucky38World` worldspace: the
elevator's `player.MoveTo Lucky38PenthouseMarker` and
`Lucky38CocktailMarker` name references in its persistent cell, which the
worldspace build already holds (checked 2026-11-08; no fix needed).

**Interiors a quest moves the player into (2026-10-31).** The ending slides'
`Endgame` cell has no door and no placed object naming it: the VEnding quest's
script runs `player.MoveTo PlayerSlideshowMarker`. Left out, it took
`NarratorRef` and its `NarratorScript` with it, so none of the 37 `VEnding*`
narrations could play. A `player.MoveTo` in script text tied to no placed
object (a quest or effect script, a quest stage or line result) now seeds its
marker's interior, reached from anywhere (`interiors.moved_to`). Of the 26
interiors FNV moves the player into, only `Endgame` was missing. Since
2026-11-20 any actor's `MoveTo` counts, outside comments
([sweep-errors](#sweep-errors)).

<a id="item-cells"></a>**Interiors a carried item's script names (2026-12-29, issue #686).** Fallout 3's
medic power armor (`MS14PowerArmorMorphine`) speaks through `MS14ArmorVoiceRef`,
who stands in a cell without doors, `MS14ArmorVoice`. The armor is a quest
reward and is placed nowhere, so nothing led there, the voice was not built and
the armor's `Say` had no speaker. An item's script runs wherever it is carried,
so the cells it names are seeds too (`interiors.item_cells`). Fallout 3 gains
that one cell (17 references), New Vegas none.

**Interiors an add-on edits (2026-11-14).** A plugin with masters also seeds
every interior it holds, its own and its overrides
(`interiors.edited_interiors`), so its edits there are built even when no
built door leads in ([edited cells](fo4_plugin_layout.md#edited-cells)).

<a id="said-topics"></a>**Player topics only a script says (2026-10-31).**
A package's begin or end topic and a script's `Say` become
`TES4Polyfill.SayWhenFree` with a Topic property, which resolves only to a
topic the build gave an id: the quests' Conversation topics. A player
(Topic-type) topic said that way, and reached by nothing else, had no id,
so its lines were never built: the Vault 21 tour stopped after its second
stop (each stop's end topic gives Sarah the next package; VVault21Tour 20
unreachable). Such a topic now joins its quest's scripted topics
(`say_topics.script_said`). The first rule (2026-10-31) took only topics
nothing else reached, and the 2026-11-06 preflight still found 87
SayWhenFree calls on an empty Topic property. Now every topic a converted
script or fragment says with SayWhenFree qualifies, except Conversation
topics (always scripted) and GREETING:

- a player topic a Choice, Follow Up or AddTopic also reaches, or a
  top-level one, is still a menu step in the conversation scenes; the
  scripted copy is what Say plays (Hoover Dam's roof and control room
  warnings, Dr. Kemp, ED-E's emotes in Lonesome Road);
- a Dialogue package's topic is still in the greeting scene, and also
  scripted (Black Mountain's Rhonda and Tabitha, Nellis' patients);
- a Detection or other non-player topic a script says
  (`StartCombatResponse`);
- a topic whose lines are borrowed (DIAL SharedInfo, another topic's
  line) gets copies of them in the borrowed line's quest
  (`say_topics.borrowed_lines`): Arcade's remarks share his GREETING
  lines, Cass's endings share VEndingCass's.

A script's Topic property also brings the topic's quests (DIAL Quest
list) into the build (`quest_scope.topic_quests`): DialogueNCRSniffer
was out, so 8 scripts' sniffer challenge said nothing. GREETING stays
out of both rules: FO4's greeting topic only opens the greeting scene
on activation, and a scripted copy would duplicate every voiced greeting
line. A `Say GREETING` now gets copies of only its speakers' lines
([said-greeting](#said-greeting)). Topics with no lines in FNV either
(`vHDNCRBattleAdvance00`, `MegDocChurchMedicalChatter`) stay empty. So do
11 more topics scripts say that have no line in any FO3 or FNV plugin, so
the original says nothing either: `RCMotion`, `RCVote1`, `RCVote2`,
`MQ05TaftDialogue`, `LLZipFollowsPlayer2`, Anchorage's
`DLC02GaryInterrogation`, Point Lookout's `DLC04MQ05aDesmondConfrontBrain1`,
`vDialogueMrHouseRoomBreach`, and Dead Money's `NVDLC01ElijahAct1Intro`,
`NVDLC01ElijahAct2Intro`, `NVDLC01ElijahBarkDetonateCollar`.

<a id="shared-said"></a>**A topic several quests share
([#683](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/683), built
2026-12-31, not yet played).** An FNV topic holds the lines of every quest that
has some, and a script's `Say` plays the first that passes, the highest quest
priority first, skipping a stopped quest. FO4's topic belongs to one quest, so
the build makes one per quest, and a script's property named the last of them:
a `Say` played that quest's lines or nothing. Yes Man's death said none of his
own `Assault` lines (22 quests have some), Fallout 3's doctors had either
Church's or the others', a bear trap's victim one quest's cries, and the
Legion's sniffers no "Imposter!".
- `sayers.Sayers` finds who says a topic: a named reference's base, the bases
  carrying the script (`Self`), the actors listing the package (`akSpeakerRef`),
  the player. Any other speaker is known only in play. A script nobody carries,
  or a package nobody lists or a script adds, never says anything.
- `sayers.shared_lines` keeps the lines one of those bases, or an actor
  templated on it, could say (`QuestScope.says`: voice, race, class, faction,
  GetIsID); every line when a speaker is known only in play.
- Left with one quest's lines, the script gets that quest's own topic. Else
  they are copied into one Custom topic, `FNV_<topic>_Said`, in the Greetings
  quest, as `Say GREETING`'s are ([said-greeting](#said-greeting)). Each copy,
  a greeting's too, also tests that its own quest runs.
- `QuestScope` read a leveled actor list inside another as empty: 230 of New
  Vegas's 5,394 actors and 267 of Fallout 3's 2,180 had no voice or faction to
  test. It follows them now.

| Plugin | Shared topics scripts say | Lines the scripts reach now |
|---|---|---|
| FalloutNV | 11 | 236 (`Hit` 156, `HELLO` 51) |
| Fallout3 | 6 | 489 (`Hit` 208, `IdleChatter` 177, `Attack` 48) |
| Broken Steel | 3 | 229 (`Hit` 211) |
| Zeta, Honest Hearts | 1 each | 246, 193 (`Hit`) |
| Dead Money | 2 | 167 (`Hit` 160) |
| The Pitt | 1 | 36 (`HELLO`) |
| Old World Blues | 2 | 18 |
| Point Lookout | 2 | 4 (the Brain's) |
| Lonesome Road | 1 | 1 |
| Anchorage | 0 | 0 |

<a id="say-target"></a>**A scripted line's Target (2026-11-16, not yet played).**
FO3/FNV's `SayTo <target> <topic>` let a line test the one it is said to
(Run On Target): Fallout 3's birth has Dad's "It's a girl!" / "It's a boy!"
and five more pairs on `GetIsSex` of the Target, one of them setting CG00
stage 80. FO4's `Say(topic, None, False, akTarget)` passes `akTarget`, and
the CK wiki says it is used for conditions, but in play neither line of
any pair ever played: Dad went on to the next unsexed line, and after the
gene projection none was left, so stage 80 never came and the birth stopped
(Papyrus log 2026-11-16 11:27). No vanilla script passes `akTarget` to
`Say`. Vanilla does run 172 dialogue conditions on a Linked Reference,
each naming its keyword in parameter 3 (`0x54BA6`), so:

- `FalloutHelpers.esl` holds the keyword `F3NV_SayTarget` (object id
  `0xC02`, `FALLOUT4_HELPER_SAY_TARGET_KEYWORD`);
- a Custom topic's line (`say_topics.SayTopics.build`, the topics scripts
  say) runs its Target tests on Linked Reference with that keyword
  (`say_topics._target_run_on`). Engine topics (HELLO, GOODBYE, the
  barks) keep Target, which the engine fills, and scene lines keep their
  Listener alias;
- `TES4Polyfill.SayWhenFree` links the speaker to `akTarget` with that
  keyword just before `Say`, and to None when there is no target.

Measured on Fallout3.esm's converted scripts: 15 said topics (outside the
engine's) have lines with Target tests, their callers passing the player,
named references (Amata's `CG03ButchREF`, `CG03PaulHannonREF`,
`CG03WallyMackREF`; Brotch's test-takers) or None. A quest alias per topic
would need the topic's quest at every call, which FO4's `Topic` cannot
give; the speaker is always at hand.

<a id="package-target"></a>**A package's Target tests run on its target
reference (2026-11-19).** In FO3/FNV, Run On Target in a package's
conditions is the package's own target (the GECK wiki: valid only when the
package defines one). FO4 has no such slot: none of vanilla's 4,700 package
conditions runs on Target (Subject 4,318, Reference 150, Package Data 120).
Converted as is, the test never passes and the package never runs. In the
FO3 tutorial, Amata's `CG04AmataSayGoodbye` (Dialogue with the player at
CG04 stage 144, `IsInCombat` on Target == 0) never started, so she never
force-greeted at the vault door and stage 145 never came. A package whose
PTDT names a reference (`packages.target_reference`) now runs those tests
on that reference. Source counts: FO3 56 packages test their Target, 42 of
them with a reference target; FNV 13, with 4. The rest target an object
or type, or name no target; they keep Target, which FO4 cannot fill.

<a id="linked-ref-packages"></a>**A package placed near the linked reference
needs one (2026-12-02, not yet played).** FO3/FNV skip a package whose
location is "near linked reference" (PLDT type 6) for an actor without a
linked reference, and run the next one. Fallout 4 starts it anyway. VCG02's
geckos list `NVCrGecko`'s [DefaultPatrolCasual, DefaultSandboxEditorLocation512]
through their template (AI packages flag). They have no XLKR. The original
game ran the sandbox (recording 22). Ours ran the patrol's fragment and the
sandbox never came (FO4 run 18, [Goodsprings diff](fo4_story_tests.md#goodsprings)).
Each such package now begins with `HasLinkedRef` (362), no keyword, `== 1` on
the subject (`packages.linked_test`). One vanilla FO4 package tests exactly
that; 149 more test a keyword's link. Converted links carry no keyword
(`XLKR` keyword 0), so linked actors still pass. Census of placed actors that
list such a package: FNV 227 packages, 715 actors linked and 2,420 not (1,961
of them DefaultPatrolCasual; for 2,288 it is the first package); FO3 53
packages, 761 linked and 1,029 not.

<a id="far-off-lines"></a>**A far-off speaker's line is waited for with four
checks, not forty.** Fallout 4 picks the packages of unloaded actors again about
every 1.2 s, rolling their random chance each time (New Vegas does so on each
background pass). REPCONN's nightkin, whose package opens with a line, so asked
for about 100 lines a minute all through a New Vegas run, wherever the player
was (6,501 in the 58 minutes of Dead Money's route). None can begin while its
speaker is unloaded, and `SayWhenFree` looked every 0.05 s for 2 s each time; it
now looks every 0.5 s. The ask itself stays, as a speaker may load meanwhile.

<a id="says-settled"></a>**A line's end result waits for scripts still
saying lines (2026-11-16, not yet played).** FO3/FNV's `Say` returned
before any line could end, so the rest of a script's block always ran
before a line it started ran its end result. `SayWhenFree` returns only
once its line has begun (about 0.5-1 s), so a block of several Says runs
for seconds. Fallout 3's birthday party stopped on it: CG02's intro has six
guests say "Surprise!" and then clears its timer (`runTimer = 0`); Dad's
line, under a second long, ended during the fourth Say, and its end result
(`intro = 2`, `runTimer = 1`) was undone by that clear. Officer Gomez never
spoke and the party never went on (Papyrus log 2026-11-16 13:31).

`SayWhenFree` now counts itself while it runs (`F3NV_State.SayAsked`), and
every converted line's end fragment opens with `TES4Polyfill.SaysSettled()`
(`say_to_done.settled_says`), which waits while the count is above zero,
10 s at most. The count ages out 10 s (game time) after the last ask, so one
left high by a save made mid-call holds nothing.

Counted per call, it still fell to zero between two calls of one block:
the happy-birthday round (`intro == 3`) stopped the same way, Dad's line
ending between Gomez's call returning and Stanley's being asked (0.47 s
apart; Papyrus log 2026-11-16 15:01), so Palmer's speech and stage 6 never
came. Now a converted function or event that calls `SayWhenFree` holds
the count from its first ask to its end (`say_to_done.held_says`: a local
`TES4_SaysHeld`, taken by `TES4Polyfill.HoldSays` before each ask, given
back by `ReleaseSays` before each `Return` and at its end), as FO3/FNV ran
the block to its end before any of its lines could end.

A first build held from the block's opening instead (2026-11-16, played):
every quest poll with a `Say` anywhere in it, asked or not, took the hold on
every pass, so the count was almost never zero and the shared `F3NV_State`
was called by hundreds of polls a second. The birth stopped after Dad's
first line: its end fragment never got past `SaysSettled` (no stage 18).
Taken only at an ask, a pass that says nothing never touches the count.

The caps are real seconds (`Utility.GetCurrentRealTime`). They used to add
0.05 per `Utility.Wait(0.05)`, but a pass of `SaysSettled`'s loop also made
about six engine calls (`SaysPending`, and `_GameDays` re-reading the
timescale with `GetFormFromFile` and two `GetValue`s). Under load a pass
took a few tenths of a second, so "10 s at most" ran past two minutes. In
an FNV story run (2026-11-17), four Nightkin far off asked a line every few
seconds (`SayWhenFree`, "not started"), so the count was almost never zero.
Doc Mitchell's 00104BF0 ended at 138.7 s, its end result's `SayTo` never
asked, and VCG01 sat at stage 8 for the 120 s the case waited. In the
earlier passing run the same step took 3.7 s. `_AskSay`'s 3 s and 2 s waits
had the same flaw and are real seconds too.

Only a speaker whose 3D is loaded counts (`TES4Polyfill.CanSayNow`, in
`SayWhenFree` and in `HoldSays`, which the generator now passes each ask's
speaker). An unloaded speaker's `Say` never begins (every one of those
Nightkin asks ended "not started"), so its line cannot end inside the block
that asked it. Before this, their asks kept every line end in the game
waiting the full cap: Doc's 001074A2 shows objective 30 at its end, after
`SaysSettled`, and the Vit-o-matic, used within those 10 s, did nothing.
Why their package fragment asks again and again far from the player is
still open ([re-check](fo4_story_tests.md#recheck)).

<a id="say-to-packages"></a>**A SayTo package to the player walks up and
says its topic (2026-11-16, walk-up scene not yet played).** A FO3/FNV Dialogue package
(PKDT.Type 15) of PKDD.Type `SayTo` walks to its target and says the topic,
with no dialogue menu; `Conversation` opens the menu. Both were built as a
ForceGreet when aimed at the player, and a SayTo's ForceGreet never
greeted: Dad's `CG02DadTowardsPlayerInDiner` (topic `CG02DadSpeech`, within
120 units) never said "Enjoy your party!", whose end result sets CG02 stage
12, so Amata never came over. Next it was built as a Travel near the player
within PTDT.Count whose end fragment said the topic; in play its end
fragment never ran (no trace of it after CG02 stage 10, though no package
above it passes there).

Now it is a **walk-up scene**, as vanilla walks an actor up and talks
(`COMMacCreadyQuestBScene03`: a Package action running
`DefaultApproachPlayerFast`, then a Dialogue action). The package stays in
the actor's list with FO3/FNV's conditions and order, so FO4 picks it when
FO3/FNV would. Its begin fragment (`package_events.walk_up`, added to the
`PF_` script, a section of its own if it had none) calls
`TES4Polyfill.WalkUp`, which starts the `TES4Walk_<package FormID>` scene with
the actor as Speaker and the player as Listener. The scene's `Walk` phase runs
a Travel to the player within PTDT.Count (`Packages._walk`, keyed
`FNV PACK walk`), the next phases the topic as a chat
(`Conversations.talk`): the first passing line, its Target tests on the
player, no menu after. As the scene starts the actor's DialogueDone takes the
package's GreetOnce number (`TES4WalkDone`), so the package parks on its
HoldPosition copy, as FO3/FNV leave a SayTo that has talked done until
another package takes over (`F3NV_DialogueDone` ignores the change to the
scene's own package). Their numbers are minus the package's object id
(`GreetOnce.walk_number`), apart from the force greets' (see
[greet-once](#greet-once)). A parked SayTo never
reaches its own OnEnd, so `WalkUp` returns once the scene has ended and the
begin fragment then calls the package's OnEnd fragment, as FO3/FNV end a SayTo
once its line is said (`MS12RoyPhillipsCheer` sends Roy to the lobby there).
FO3 has 10 such packages (2 with fragments of their own), FNV 16 (1:
`VVault21SarahStartTour`).

A SayTo also has FO3/FNV's two places: its Location, where the actor waits,
and its Trigger Location (PLD2), the area the player must enter before it
walks up (6 of FO3's 10 and 3 of FNV's 16: Stanley waits at his spot and
triggers within 1000, Grouse within 2000). The actor's own package is a
HoldPosition at the wait location (`Packages._talk_to`; one with none holds
where it stands), which never completes, so FO3's end script waits for the
line. `WalkUp` waits, while that package stays current, until the player is
in the trigger area (`TES4Polyfill.InWalkArea`, from the force greet's
`Packages.trigger_area`: near a reference within its radius or its trigger
box, in a cell, near the actor's wait place, near its linked reference); a
SayTo without one walks up at once. The walk-up's quest is in the build's
scope as the topic's was (`QuestScope._walked`): Arcade's location barks
belong to a quest only that pulls in. Its lines are the topic's Hub lines of
its quest, shared infos' copies included (`Conversations._walk`): Arcade's
`ArcadeTestSite` and `ArcadeTheStrip` have no line of their own, only a
SharedInfo.

<a id="walk-up-before-quest"></a>**A SayTo that begins before its quest runs
(found and fixed 2026-11-18).** Fallout 4 does not load a quest's scenes until
the quest starts, so a walk-up scene property binds None before then: the
Papyrus log says `Property TES4Walk_0002D4C5 ... cannot be bound because
<nullptr form> (08D6F888)`. FO3 itself starts such packages early: CG03
stage 40 enables CG04's actors "so they have time to load", and Officer
Kendall's `CG04Security02Ambush` (GetStage CG04 < 12, true while CG04 has
not started) begins in the classroom. `WalkUp` quit on the None scene, the
package never began again, and in CG04 Kendall never walked up, so stage 12
never came. The fragment now also passes the scene's own id and the plugin's
file name (`TES4WalkScene`, `TES4WalkFile`, filled by `Packages._fragments`
from the scene property's FormID and the plugin owning it: a mod that changes
its master's package keeps the scene the master's build made, and naming the
mod's own file left YUP's `LilyTabithaBark`, the Unofficial Fallout 3 Patch's
`CherryFindPC` and `FantasiaFindPC` and Goodies' `MS08RailroadFindPlayer`
waiting for good, #992), and `WalkUp`
keeps waiting, while the package stays current, until
`Game.GetFormFromFile` finds the scene. Played in the tutorial run: the walk-up
waited from CG03 (71 s) to the player in his trigger (478 s), then set 12.
Of the run logs on hand, only this package hit the bind failure (5 times); the
change reaches every walk-up fragment (FO3 11, FNV 17) but alters only one
whose scene was missing when it began. The bind still logged its error, which
the stage sweep counts against CG03 stage 40, so since 2026-11-20 the build
leaves the `TES4Walk_` property unfilled (it stays declared: it is what makes
`Conversations.talk` build the scene) and `WalkUp` always looks the scene up
by id, before its already-playing check.

<a id="hello-sneak"></a>**No passing greeting while the player sneaks (2026-12-09; built: no).**
FO3's and FNV's high-process update says HELLO only when the player is
not sneaking (FalloutNV.exe 0x4997b0 in `HighProcess::Update`; Fallout3.exe
0x877c56–0x877e56). Fallout4.exe's passing greeting has no sneak test; it
refuses only a fully invisible player (0xca2b90)
([dialogue start](../reference/fallout_dialogue_start.md#an-npc-greets-the-player-in-passing-hello)).
Only HELLO checks for sneaking: GREETING (the player activates), force greets
(`CanForceGreet`) and NPC-to-NPC chats have no sneak test. So
`say_topics.SayTopics.build` puts `IsSneaking == 0` run on PlayerRef (0x14)
first in every line of a quest's HELO topic (`UNSNEAKED`), as vanilla
writes a player test (e.g. CTDA `009F0641 00000000 1E01 … 02000000 14000000`
in Fallout4.esm). It comes first with the OR flag clear, so it is ANDed with
the line's own conditions, even an OR group at the end. Lines that answer
HELLO (`barks.replies`), which sit in the same topic, get it too. A script's
`Say HELLO` (FO3 8, FNV 11 calls in scripts and result scripts) plays the same
topic, so it is now refused while the player sneaks, which FNV does not do.
Actor Dialogue chats (`actor_dialogue`) build their own lines and are unchanged.

<a id="hello-cut"></a>**The player's E press cuts a passing hello (2026-12-12; DLL, run on the laptop, not yet played by hand).**
In FO3 and FNV, activating an NPC who is saying a passing HELLO cuts the line
and opens the talk. In FO4 the press did nothing until the line ended.
Fallout4.exe 1.11.240:
- `TESNPC::Activate` (0x655D60) asks whether the NPC can talk (0xC81000, one
  call, at 0x655DFE). The answer is no while the NPC is talking (vtable
  +0x270) with bit 0 of Actor +0x440 set.
- 0xC67F20, which starts any line to the player, sets that bit for a passing
  hello (0xD1171D) as well as for a real talk.
- When the answer is yes, the same activation stops the line under way
  (0xC95A00) and picks the greeting (0x4F4F60). So the engine can already cut
  a line; it did so for Gob's scripted `Say`, which does not set the bit.

F3NV.dll (`fo4_runtime/fo4_condition/hello.cpp`) takes the call at 0x655DFE.
When the engine refuses, the bit is set and the line's topic subtype is Hello
(0x58), it clears the bit and asks the engine again. The engine's other
refusals stay, and a second no puts the bit back. A greeting (0x76) is left
alone, so a second press does not restart the talk. It covers every NPC, so
FO4's own NPCs too. F3NV.log says `hello cut by a talk hooked` at load and
`hello of <id>: the player may talk over it` per press let through.

Measured on the laptop in FO3, pressing E at Megaton's NPCs (Nova, Gob, Jenny
Stahl, Doc Church, Leo Stahl) with a logging DLL:
- Without the fix, all 11 presses that reached the engine during a hello
  were refused.
- With it, 18 of 20 opened the talk. A second E 0.4 s later left the talk
  running.
- The other 2 met an NPC standing up from furniture (sit state 4). Later in
  the same activation FO4 returns silently unless the sit state is 0, 3 or 7,
  hello or not. FNV likewise refuses an NPC with queued furniture
  ([the player talks](../reference/fallout_dialogue_start.md)), so this is
  left as it is: press again once they have moved.

<a id="barks"></a>**Engine topics as FO4 barks (2026-10-31).** FNV's engine
plays its reserved topics itself, from every running quest's lines: Combat
(`Attack`, `Hit`, `Death`, `GuardTrespass`, …), Detection (`AlertIdle`,
`NormalToCombat`, …), Service, Miscellaneous, `IdleChatter`, and the
Topic-type `PLAYER*` reactions (`PLAYERINIRONSITES`, `000000D0`). None were
built: the 2026-10-31 preflight counted 1,595 Combat and 1,079 Detection lines
lost. Each quest's lines of such a topic now become that quest's FO4 topic of
the matching subtype, in no branch, as HELLO and GOODBYE already did
(`barks.FNV_BARKS`, merged into `say_topics.ENGINE_TOPICS`).

- **The subtype table is CreationKit.exe's**: a 125-row array of (name,
  category, SNAM code, number), stride 0x28, its `AlertToCombat` row at file
  offset 0x3BB8698 (`AlertToCombat`, 5, `ALTC`, 69). xEdit's names match it;
  its numbers do not hold for vanilla data.
- **SNAM decides, DATA is well-formed.** Vanilla stores several numbers for
  one code (HELO: 89 records say 0x56, 81 say 0x58, 68 say 0x52), so the
  engine keys on SNAM, as Skyrim's does. A bark's DATA is flags 0, the
  category, and the table's number.
- **One topic per subtype per quest, no branch.** In Fallout4.esm every bark
  subtype (ATCK 55 topics, DETH 69, HELO 360, IDLE 73, PIRN 2, …) is owned at
  most once per quest, and none has a BNAM; only CUST, SCEN and SCCH (scene
  choice) repeat. FNV gives each quest one set of lines per engine topic, and
  no two FNV topics map to one FO4 code, so each built quest keeps the rule.
  The preflight's bark check (`dialogue_loss.bark_findings`) now runs on FO4
  builds too.
- **Mapping.** By name for most (`Attack`→ATCK, `AlertIdle`→ALIL,
  `PLAYERINIRONSITES`→PIRN, `PLAYERFIREWEAPON`→FIWE "ShootBow").
  Renamed ones: `FireExplosive`→THGR (ThrowGrenade), `GuardTrespass`→TRES,
  `TrespassNoCrime`→TRAN, `*NoCrime`→the `*NC` codes, `CombatIdleChatter`→TAUT
  (Taunt, FO4's combat chatter), `Corpse`→NOTI, `IdleChatter`→IDLE (it was
  built as a custom topic no script says).
- **Left out, no FO4 subtype:** `PLAYERTHROWGRENADE` (43 lines),
  `PLAYERLAYMINE` (44), `SpeechChallengeFailure` (3), `GroupStrategy` (0),
  the persuasion topics (0). The topics outside the reserved range are
  [below](#bark-replies).
- **Expected recovery, measured on the 2026-10-31 build (5,732 lost lines):**
  2,503 are lines of the mapped topics; 1,798 of them are in quests the
  build holds and now get built, less any whose conditions do not convert.
  The other 705 are in quests the build leaves out (`vDialogueNightkin`,
  `vDialogueSuperMutant`, `CreatureHits`, `GenericPlayer`, …): generic
  quests that pick their speakers by voice type, race or faction, which
  [quest scope](#quest-scope) does not follow.
- <a id="barks-open"></a>**Closed (2026-11-01): the 705 bark lines in
  generic quests the build left out.** Quest scope took a quest only when
  its lines named a placed actor's base or reference (GetIsID,
  GetIsReference) or a built cell. These quests' lines test voice type,
  race or faction instead. Of the 2,503 bark lines, by quest: GenericRobot
  345, VNPCFollowers 355, VFreeformGoodsprings 481 (all built);
  vDialogueNightkin 134, vDialogueSuperMutant 91,
  vDialogueSuperMutantFirstGen 82, CreatureHits 8, GenericPlayer 27 and
  others (not built). Quest scope now follows those speaker tests to the
  placed actors that pass them ([speaker tests](#quest-scope)). That brings
  in every one of these quests except `GenericPlayer`, whose speaker is the
  player, along with their HELLO and GREETING lines.
- <a id="bark-replies"></a>**Barks outside the reserved range (built
  2026-11-02; in the 2026-11-05 build, not played).** The 2026-11-01 preflight lost 321
  Combat and Detection lines in built quests, all of topics with no
  reserved FormID, so `say_topics` never collected them. Two kinds:
  - *Named barks.* FalloutNV.exe holds the companion status topics' names
    (`HealthQuarter`, `NoAmmo`, `KOed`, …, `0015BCAE`–`0015BCBC`), so its
    engine finds them by EditorID. Three have an FO4 subtype in
    CreationKit.exe's table and become the quest's topic of it
    (`barks.NAMED_BARKS`): `DeathResponse` → AllyKilled (ALKL, 3, 36),
    `Crippled` → CrippledLimb (CRIL, 3, 44), `KOed` → BleedOut (BLED, 3,
    30). Fallout4.esm uses each (14, 21 and 25 topics). 91 lines.
  - *Replies.* The other `*Response` topics are what an ally answers a bark
    with: the bark line's Choice (`NormalToCombat` "Hey!" chooses
    `StartCombatResponse`). FO4 has no reply bark, so a reply's lines join
    the quest's topic of each bark choosing it, after that topic's own
    (`barks.replies`): `StartCombatResponse` follows `NormalToCombat`,
    `AlertToCombat` and `LostToCombat`; `AvoidThreatResponse` follows
    `AvoidThreat` and `FireExplosive`; `AttackResponse`, `FleeResponse` and
    `NormalToAlertResponse` their own. The ally now says it as its own bark
    instead of in answer. 62 lines (169 INFOs).
  - *No FO4 subtype:* the other status barks, 168 lines
    (`HealthQuarter` 25, `WeaponIneffective` 20, `Wake` 19, `WeaponBroke`
    17, `NoAmmo` 17, `HealthHalf` 16, `UsedDoctorBag` 14, `Regenerating`
    13, `Poisoned` 12, `ArmorIneffective` 11, …), all in `VNPCFollowers`,
    each line naming its companion (Cass 49, Raul 32, Lily 29, Boone 21,
    Arcade 20, Veronica 18). 77 are now said by a script
    ([companion barks](#companion-barks)); the rest are still lost.
  - <a id="companion-barks"></a>*Companion status barks (built 2026-11-06,
    not played).* `companion_barks.py`, `F3NV_CompanionBarks.psc`. The four
    topics with a state FO4 reads are built as custom topics of
    `VNPCFollowers` (`say_topics` collects them as a script's):
    `HealthHalf`, `HealthQuarter`, `Wake` and `NoAmmo`. A start-game quest
    per plugin (`FNV_CompanionBarks_<plugin>`, written only when those
    topics were built) carries them as properties. Every second its script
    checks `Game.GetPlayerFollowers()`, and each follower says a topic when
    its state has just crossed into it:
    - `HealthHalf` / `HealthQuarter`: health below half or a quarter of full,
      in combat (once per drop; healing above resets it);
    - `Wake`: it stops bleeding out (FO4's essential companions bleed out
      where FNV's were knocked out);
    - `NoAmmo`: in combat, its gun's ammo type is not in its inventory (once
      per fight).

    `Say` picks the line by its own conditions (the companion's `GetIsID`,
    `VNPCFollowers` variables). Four more since 2026-11-30 (not played),
    from the [hit events](#hit-events) and the follower's own items:
    - `WeaponIneffective`: its hit met the Damage Threshold floor; at most
      once in 30 seconds (our interval);
    - `KnockedBack`: it is down within 1.5 seconds of a hit;
    - `Crippled`: one of its limbs is crippled;
    - `UsedDoctorBag`: it uses the Doctor's Bag item.

    Left out: `ArmorIneffective`, `Poisoned`, `OnFire` and `Frenzy`, which
    FNV's decompiled engine never says either; `WeaponBroke` (companions'
    guns do not wear here); `Regenerating`.
  - *Not losses:* `Vault108DialogueShell` (23 Combat and Detection lines)
    gates on `Vault108GaryFaction`, which no FNV NPC, creature or script
    gives: a Fallout 3 leftover.

Each interior gets:
- its references;
- FNV's lighting and imagespace (one FO4 imagespace per FNV one, shared);
- its water height and type, when the cell has water
  ([cell water](#cell-water));
- its navmesh.

Actors and quests were then the named cell's only; [quest scope](#quest-scope)
and [NPCs](#npcs) later took them from every built cell.

**Height fog.** FO4's XCLL has height fog FNV lacks: a second pair of fog
colors (bytes 100–107) blended in with height (near height 0, range
10,000 in QASmoke's template). The cell took them from QASmoke, whose
near fog is green (75, 99, 97). Doc's house stands about 7,400 units up
in FNV (the saloon ~3,500, the store ~600), so it showed the green
almost fully. Both height-fog colors are now the cell's FNV fog color,
so the fog is the same at every height, as in FNV.

**FNV's fog, read from its shaders and exe** (GOG FalloutNV.exe, shader
package 019):
- The engine sets the shader constant `FogParam` (global `0x11FD934`,
  written at `0xB7AF0A`) to (far, far − near, power, 0) and `FogColor` to
  the fog color.
- The vertex shader computes
  `fog = (1 − saturate((far − d) / (far − near)))^power`.
- A fog-variant pixel shader blends `lerp(lit, FogColor, fog)`. Only 14
  of package 019's 203 standard-lighting pixel shaders read the fog.
- Nothing caps the fog: past the far distance it is the fog color alone.
  So XCLL's fog max is 1.0 (vanilla FO4 writes 1.0 in 307 of 606
  interiors).
  - QASmoke's 0.7 let Doc's house show bright background past its
    1,500-unit fog clip distance: the white shapes at the end of its hall.

Doc's fog values (near 100, far 1,500, power 0.6) are among FNV's
foggiest; FNV's p10/median/p90 far is 1,600/4,000/10,000. In FNV the
fog color (77, 62, 32) is near the room's own brightness, so the fog
barely shows. In FO4 the same color renders as a bright beige haze. The
cause, likely FO4's linear HDR lighting and exposure, is not confirmed:
FO4's shaders carry no constant names to read.

| Scope | Interiors | References in them |
|---|---|---|
| Spike block (`--region -19 -1 -17 1`) | 9 (Doc's house, the saloon, the store, the school, the gas station, 4 houses) | 2,227 |
| Goodsprings to Primm (x −21…−10, y −16…4) | 27 (adds Primm's houses, sheriff, Bison Steve's two floors, Vikki and Vance, the cave, the shacks, the Prospectors' den) | 6,791 |

The spike block built in 104 s (680 meshes). Against the previous build:
- added: 8 cells, 1,764 references, 9 navmeshes and the bases they place;
- removed: nothing; no FormID moved;
- changed:
  - 13 exterior doors, which had no destination and now lead into the
    new interiors (3 take a static load-door copy);
  - 2 scripts, whose properties naming the saloon's references
    (`GSJoeCobbTriggerRef`, `GSRadioRef`) are now filled.

## <a id="region"></a>Goodsprings to Primm (built 2026-10-10)

`--region -21 -16 -10 4` (the [interiors](#interiors) table's second row):

| | |
|---|---|
| Exterior cells | 252 (LAND 252, 37 landscape textures) |
| Interiors | 27 |
| References placed | 20,725 (72 static collections split into 588 parts) |
| Navmeshes | 400 (370 exterior, 30 interior), 8,067 edge links, all resolved |
| Meshes | 1,630; textures packed 2,312 |
| Scripts | 516 compile |
| Plugin | 9.5 MB |
| Build, meshes cached | 177 s (mesh cache 8 s) |

Against the spike-block build:
- **Removed:** one QASmoke stand-in door, because its door now leads to
  its real partner.
- **Changed:**
  - 13 border navmeshes now link outward;
  - two markers now have their linked reference;
  - the worldspace's bounds grew.
- No record that is still built changed its FormID.

<a id="region-measured"></a>**Measured 2026-10-11** ([order](#order) step 1).
- **Frame rate:** a run from Doc's porch down the main road to Primm,
  logged by Afterburner (RTX 5070 Ti, 315 one-second samples). The game
  held its 118 cap with a median frame time of 8.5 ms and the GPU at
  24%. It used 2.9 GB of RAM and 1.3 GB of VRAM. The only spikes were
  cell loads: 1.7 s just after the start and 370 ms entering Primm. So
  this region needs no precombines or previs; denser places (Freeside,
  the Strip) still need their own measurement.
- **Build, meshes cached:** 183 s; peak memory 5.8 GB over all the
  build's processes, with the main process near 3.6 GB throughout.
  Under cProfile (268 s, so shares rather than seconds):

  | Share | Where | Cached? |
  |---|---|---|
  | 25% | Specular maps from FNV normal-map alpha (`write_normal_dds`: BC4 encode and resizing), 2,142 a build | No: re-encoded every build |
  | 20% | `elric.finish` reading every mesh back (the pure-Python vertex reader) | Elric's physics is cached; the read and graft are not |
  | 16% | The QA test chest's outfits and headgear (`equipment.test_items`, pyffi reads) | No |
  | 9% | Parsing the export text (`text_reader`, 50 files; `scope_models` alone 19 s) | Parsed once a run |
  | 6% | Texture BA2 packing | No |
  | 3% | Face tint fit for Doc | No |

  A rebuild with nothing changed still spent most of its time on assets
  the mesh cache already covers in spirit.
- **Work cache (built 2026-10-12).** `pipeline/work_cache.py` keeps a
  piece of work's result on disk, keyed by its site, the `code_tag()` of
  the module doing it, and every byte it reads. It now holds:
  - the specular maps (`normal_dds`) and glow maps (`encode_dds`), keyed
    by the image;
  - each finished mesh after collision (`elric_cache.finish`), keyed by the
    pre-Elric NIF's bytes (and Elric's files, until 2026-11-24), with its
    failed flag;
  - the outfits moved onto FO4's body, their shape materials and the
    rigid-headgear check, keyed by the converted and FNV meshes.

  Region rebuild with meshes cached: 183 s → 86 s (empty work cache: 132
  s; the cache is 220 MB). Both builds wrote all 2,910 output files byte
  for byte as before.
- **Doc's sculpt fit changed once.** One warm build of four wrote
  different sculpt values (FMRS) for Doc. Every other build matched. So
  did 10 parallel standalone fits, a build with the fit's inputs hashed,
  and builds under different memory layouts. The fit
  (`sculpt.fit`, `lsq_linear` with bounds) solves a rank-deficient
  system (the basis's condition number is infinite), so equally good
  answers exist; many values sit on the ±0.9 bound. Not reproduced. A
  small ridge term would make the answer unique, but would change Doc's
  played face.

<a id="audit"></a>**Audit before step 2 (2026-10-12).** Several bugs this far
were one small thing left unconverted with a large effect (portals, XLOC,
add-on nodes, colliders, joints). Two tools now look for them on every
build:
- `tools/validate/fo4_check.py`: FO4Edit's own "Check for errors",
  headless, over the built plugin.
- `tools/validate/fo4_coverage.py`: FNV's references and fields against
  the plugin's, paired by FNV's object ids.
- `tools/validate/fo4_audit.py` (2026-10-13): the defect classes play-testing
  found, checked before playing. It looks for:
  - script properties left unfilled (split into names FNV has outside the
    build and names it has nowhere) or naming no record;
  - creatures keeping their own stats with Health 0;
  - actors left with the copied body's TurretTripodClass;
  - creatures with no factions or combat style that no template supplies;
  - living actors of a burrowing race;
  - FNV package sections with no package VMAD;
  - package targets that lost FNV's Persistent flag;
  - unique actors placed twice;
  - script hazards: patterns where FNV's one-script-at-a-time model breaks
    under Papyrus threads (a cross-script add left non-atomic, a counter
    tested with `==` after its add, a Say in a dialogue result), and
    GetFormFromFile naming a file outside the load order.

  Seconds. Its first run found two counters the atomic-add pass missed
  because FNV wrote them in parentheses (`set VMS16.nGangerDeathCount to
  (VMS16.nGangerDeathCount + 1)`, the snow globes); `find_adds` now takes
  them.
- `tools/validate/fo4_value_census.py` (2026-10-13): what the plugin writes
  that no Fallout4.esm record of the same type does: tags, sizes other than
  vanilla's one fixed size, header flags, and bits in flag/enum words. Leads,
  not defects. Engine semantics leak through this way: PKDT's Continue if PC
  near is set by 0 of 3,828 vanilla packages (and by Sunny's sneak-to-well
  package before it was dropped). First run on the region build: 37 findings, among them NPC_ SNAM
  written at FNV's 8 bytes on 808 faction entries where vanilla writes 5, and
  FACT MNAM/FNAM rank titles no vanilla faction writes. About 5 s.

Found and fixed:
- **Links to references never built.** `ids` held every reference in
  scope, including those `_placed()` skips (a base that doesn't convert,
  a static collection split into parts). So 4 linked references (XLKR,
  furniture to idle markers) and the script properties of 14 activators
  and a door pointed at nothing. `cell._built` now
  keeps only references that are written, and the existing "not built,
  dropped" rule does the rest.
- **Scripts on containers and misc items.** Of 5 scripted containers
  and 5 scripted misc items, none had its script: the graves
  (`GraveContScript`), the schoolhouse safe, the Mojave Express box, the
  mantis ootheca, `VCG02TargetSCRIPT`, the snow globe and the star caps.
  `pack_cont`, `pack_misc` and `pack_keym` now take a VMAD. 15 more
  scripts compile (531), with 7 messages and a book they use.
- No FormID moved, nothing was removed; FO4Edit then reports only the 23
  consumables with no effect left (below).

Found and left for their step (counts for Goodsprings to Primm):

| Gap | Count | Step |
|---|---|---|
| Idle markers (IDLM): placed as vanilla markers by what they play, 2026-10-17 ([audit fixes](#audit-fixes)); 12 protectron markers left out | 185 | 3 (NPCs) |
| Actors: NPCs played 2026-10-12 ([NPCs](#npcs)), creature stats played 2026-10-21 ([creature stats](#creature-stats)) | 206 creatures, 153 NPCs | 3 |
| Ownership (XOWN) on references and cells: played 2026-10-12 ([ownership](#ownership)) | 87 + 14 | 2 |
| Map markers (XMRK, TNAM, FULL): played 2026-10-12 ([ownership](#ownership)) | 15 | 2 |
| Consumable effects with no FO4 effect: done 2026-10-14 ([consumable effects](#consumable-effects)); 20 kinds left are recorded drift | 20 kinds | 2 |
| Leveled-list chance-none globals (LVLG): in code 2026-12-09, needs a fresh export ([leveled spawns](../reference/fallout_leveled_lists.md#level-modifier)) | 18 | 2 |
| Door navmesh links (XNDP), not done ([exterior navmesh](#exterior-navmesh)); patrol data (INAM, SCHR, XPPA, XPRD): patrol point topics built 2026-11-01, not played ([patrol points](#patrol-points)) | 70, 68 | 3 |
| Placeable water (PWAT): built 2026-10-19 as FO4's water tiles ([placeable water](#placeable-water)) | 13 | world gaps |
| Placed mines (PGRE): built 2026-10-19 on FO4's mine projectiles ([placed mines](#placed-mines)) | 11 | world gaps |
| Music zones: FNV audio markers name a media location controller (ALOC, MMRK): built 2026-10-19 ([music](#music)) | 45 | world gaps |
| Looping sounds: statics (RNAM), movable statics and lights (SNAM), doors (BNAM): built 2026-10-19 ([looping sounds](#looping-sounds)) | 256, 13, 6, 3 | world gaps |
| Cell acoustic space (XCAS): interiors built 2026-10-19 ([acoustic spaces](#acoustic-spaces)); cell music (XCMO) built 2026-10-19 ([music](#music)) | 275, 27 | world gaps |
| The Goodsprings store radio (TACT): talking activators built 2026-10-31, not played ([talking activators](#talking-activators)) | 1 | 4 (quests) |
| Radiation on references (XRAD): built 2026-10-19 as vanilla hazards ([radiation](#radiation)) | 6 | world gaps |
| Doors open by default (ONAM), item counts (XCNT), occlusion planes (base 0x17), blood decals (TXST): built 2026-10-19 ([reference fields](#reference-fields)) | 3, 1, 3, 2 | world gaps |
| Billboard nodes (4 glow and dust meshes), the school globe's hinge, heat shimmer controllers | 4, 1, 4 | billboards [written since 2026-11-30](#projectile-looks); the rest parked |

Meshes: of the region's 1,630 FNV meshes, no block type is lost beyond
the parked ones above and the damage stages and phantom already noted.
Standalone transform and visibility controllers sit in weapon,
clothing and skeleton meshes FNV animates only from actor animations.

<a id="stage-items"></a>**Every passing stage item runs (2026-11-16, after
play: FO3's party never reached "all presents").** FO3/FNV run each item
of a stage whose conditions pass (GECK wiki, Quest Stages Tab). The FO4
quest has one log entry per stage, and FO4 runs one entry's fragment
(vanilla's paired `Item_00`/`Item_01` repeat their shared lines, e.g.
`QF_DLC01MQ01` stage 2300), so only a stage's first item ran. CG02's
stages 20, 21 and 23 each end in a second item, gated `GetStageDone CG02
20, 21 and 23`, that sets stage 34 ("all presents given"); it never ran,
and the quest waited for its failsafe timer. CG02 stage 5's three
unconditioned items lost two. Census: 49 FO3 stages with several items
(18 "unconditioned, then conditioned", 8 all conditioned, 6 several
unconditioned ...), 9 FNV.
- The stage's one entry binds its first item's fragment, at log index 0
  (`quest.first_items`); before, a stage whose first item had no fragment
  bound log index 1, which the record does not have.
- That fragment ends by calling the stage's later items' functions, in FO3
  order (`quest_fragments_falloutnv.stage_calls`).
- A conditioned item runs its result script under its conditions, written
  back as FO3 script (`if GetStageDone CG02 20 == 1 && ...`, OR groups in
  parentheses, `item_guard`) for the converter: a quest's or reference's
  script variable as `Owner.variable` (a reference reads its base's script,
  names from `CrossRefGraph.script_vars`), a global as its name, Run On
  Reference as `ref.`. A condition it cannot write (an actor value, Run On
  Subject or Target, an unknown form) makes the guard `0`: the item does
  not run. Journal text and objective lines are not guarded.
- <a id="conditioned-endings"></a>A conditioned item's Complete and Fail
  Quest are written as the commands they stand for (`CompleteQuest`,
  `FailQuest`, [F3NV.dll's](nvse_script_language.md#quest-failed)) inside the
  item's guard, before its script (`flag_commands`, 2027-01-01,
  [#1024](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1024), not
  played). Before, its Complete ran whatever the conditions said and its Fail
  was dropped. Strictly Business (MS13) completed with all four targets dead,
  which fails it in FO3 (stage 200), and stayed open in the Pip-Boy when
  Grouse (240) or every target (250) died early; Big Trouble in Big Town
  (MS01 180) stayed open too. Those are the only conditioned Fails. 13
  entries have a conditioned Complete: FO3 1, FNV 10, Point Lookout 2.
- <a id="stage-fail"></a>Fail Quest (2026-12-04, not built;
  [D48](fo4_found_differences.md#d48)): the stage's one entry carries it as QSDT 0x02,
  the same bit as FNV's (xEdit both games). An unconditioned item always
  runs, so its Fail and Complete join the entry's flags wherever it sits
  (`quest.stage_flags`): FNV 126 entries (96 quests), FO3 12, DLCs 53.

<a id="stage-hold"></a>**A quest's poll waits for its own stage fragment
(2026-12-02, found by the source recording diff; built, not played).**
FO3/FNV run a result script whole, so a quest's GameMode never runs
partway through one. In Fallout 4, a fragment pauses on any latent call
(`PlayBink`, `Wait`, a `Say`), and the quest's converted OnTimer poll ran in
that pause. In the recorded FNV opening, VCG00 stage 0 sets `bRunTimer`,
plays the intro movie and then sets stage 90. Ours polled during the
movie, saw stage 0 and set stage 5 (`AgeRace`, `DisablePlayerControls`).
That stage never runs in FNV. The same pause put VCG01 stage 1 before stage 0.
- Each Fallout 4 quest script keeps `TES4_InStage`, a count of its running
  stage fragments, and `TES4_StageSince`, the time the count last rose from 0
  (`assemble._stage_mark`).
- A quest whose quest script has a type wraps each fragment: the
  `Fragment_Stage_NNNN_Item_N` function calls `TES4StageBegan()`, then the
  body (now `..._Run`, so a `Return` in it still reaches the end), then
  `TES4StageEnded()` (`quest_fragments._stage_marked`).
- The poll returns, traced `held: stage`, while the count is up, capped at
  60 s like `held: overlap` (`assemble._stage_held`).
- Census: 73 FNV quests and 47 FO3 quests have both a GameMode poll and
  stage result scripts. 107 FNV quests wrap their fragments.

<a id="self-starting-quests"></a>**Quests that start by themselves (2026-12-29).** [Quests by
reference](#quest-scope) leaves out a quest nothing names, and a quest the game
starts itself needs no naming. New Vegas lost four with a running script:
`PerkWildWasteland` (switches on `WildWastelandEnabler`, the enable parent of 20
Wild Wasteland references, while the player has the trait), `VStoryStateQuest`
(at `VStoryState` 30 the veteran Rangers and heavy troopers appear),
`VNightTimeQuest` (sets the global `VNight`) and `AchievementQuest` (its command
converts to nothing); Fallout 3 only `AchievementQuest`. A quest with the start
flag whose script has a block is now always in (`quest_scope.self_starting`). The
other 41 left out in New Vegas that start by themselves have no code to run. A
DLC's or mod's own quests were always all in.

<a id="quest-scope"></a>**Quests by reference (built 2026-10-14).** The
build's quests were a hand list of 18; region scripts named 58 quests
outside it, so their stages, variables and objectives did nothing and
conditions on them read 0. `spike/quest_scope.py` now includes every quest
the build's content names, and every quest those name in turn. The content
is the scripts of the placed bases, of the placed actors and of their
packages, the actors' package conditions, and the dialogue lines whose
conditions name a placed actor, base, reference or built cell. A quest is
named by a converted script's property of its EditorID (attach.py fills
properties by name) or by a condition parameter; lines count when their
speaker or cell test (GetIsID, GetIsReference, GetInCell) names a placed
actor, reference or built cell. Each such quest adds the quests its own
scripts start or set a stage on, one step (VCG01 starts VGenericTimer to
give the controls back), but not quests it only reads: following every
reference pulled in 272 quests, the main quest to the Strip; any-parameter
line matches (a caps or weapon check) 154. The rule gives 60 for
Goodsprings to Primm. FNV FormIDs stay one to one.

*Writes count (built 2026-10-18).* A quest whose variables a built script
writes (an atomic add or an assignment) is built too, as one it starts:
VCG01's psych test answers tally in `VCG01Test`, which was left out, so
Doc's stage 85 tag skills read zeros. Goodsprings to Primm gains 9 quests
(69 FNV quests): VCG01Test (VCG01), Generic (Doctors, VDoctors),
VDialogueArcadeGannon, VDialogueCass and vDialogueLily (VNPCFollowers),
VEFR02NCRBad2MostWanted (VFactionSquad), VFreeformNellis
(VDialogueCrimsonCaravan), VMS08 (VFreeformMcCarran) and
vFreeformTheStreet02 (the three Victor quests); 3,203 new FormIDs (2,239
topics, 489 scenes, 270 lines, 174 globals), none moved. VCG01's unfilled
properties drop from 74 to 3, the intended Pip-Boy glove and hand-over idle.

*Empty quests a built quest reads (2026-11-18, found by the stage sweep).*
FNV's `VCGTutorialSCRIPT`, inherited from Fallout 3, reads
`GetStage CG02`. FalloutNV.esm's `CG02` (00014E84) is an empty stub: no
script, stages or lines. Being only read, it stayed out, so the property was
None. FNV reads 0 and goes on; Papyrus aborted the tutorial's poll at
`CG02.GetStage()` ("Cannot call GetStage() on a None object", VCG02 stage
100 in the sweep). A quest that a built quest's scripts name, and that
authors no script, stage or line, is now built as it is
(`QuestScope._empty_reads`), with its FNV FormID.

*Speaker tests (built 2026-11-01; in the 2026-11-05 build, not played).* FNV's generic
dialogue quests pick speakers by faction, voice type or class, not by a
placed actor, so none came in: the 2026-10-31 preflight lost 2,529 lines in
31 such quests. `QuestScope._spoken` now also takes a quest when one of its
lines (its quest's conditions ANDed in) has a Subject GetInFaction,
GetIsVoiceType, GetIsRace, GetIsClass or IsInList that a placed actor passes
by having the form (`== 1`, `!= 0`), and the line's other speaker tests do
not rule that actor out. A form list parameter stands for its entries. The
facts come from the authored base (`speakers()`): its voice type, race and
class from where the Use Traits template flag takes them, its factions
(rank ≥ 0) from where Use Factions does, and every entry of a leveled list
a placed actor or template names. A fact the base does not author stays
open. A negated test alone (`GetInFaction(X) == 0`) pulls nothing in: it
would pass for nearly everyone.

Measured over all FNV placed actors (the whole-map build is close to that):
37 more quests (290 → 327, the one-step started quests included) holding
2,369 lines. Among them `vDialogueNCRCivilian` 331, `VDialogueBrotherhoodOfSteelFaction`
235, `vDialogueFreeside` 224, `vDialogueSecuritron` 163, `vDialogueMojaveCivilian` 159,
`GenericFiend` 158, `vDialogueNightkin` 145, `vDialogueNCRMilitary` 137,
`vDialogueSuperMutant` 96 and `vDialogueSuperMutantFirstGen` 86 (voice type
`CreatureLowIntSM`), `vDialogueCaesarsLegionMilitary` 75, `CreatureHits` 8.
They hold 2,212 of the 2,529 lost lines. Still out, correctly: Fallout 3
leftovers no placed actor belongs to (`WaterBeggars`, `HD00RobotsDialog`,
`Vault108DialogueShell`, `UniqueFriendlyFire`, `DialogueCrimeKarma`),
`VDialogueTEST`, `GenericIdleChatter` (its lines test `FemaleAdult07` both
`== 1` and `== 0`), and `GenericPlayer` (the player is not a placed actor).
The added lines' conditions, run through `conditions_of` with the
2026-10-31 build's forms as the form map, convert 1,799 of 2,369. The rest
are mostly the stand-in form map's own gaps (reputation and quest variable
mirrors, 483 lines; the built quests `vDialogueTheStrip` and `vDialogueKings`
show the same pattern). About 90 hit converter limits: `Exists` 15,
`GetDisposition` 12, `GetIsID` of an unbuilt actor 7, and a few more.
New quests take hashed FormIDs (`derive_formid`), so none should move; the
build's diff confirms.

The shared greeting and the scenes it leads to belonged to the highest
priority built quest and were keyed on it, so a higher-priority quest
joining moved all of them (917 topics and 208 scenes when VMS38 joined).
They now live in a generated start-game quest, `FNV_Greetings`
(`cell._greetings`), keyed on itself; each line keeps a GetQuestRunning on
its own quest. Re-keyed once with approval on 2026-10-14.

<a id="readiness"></a>**Per-quest readiness (built 2026-10-14).** Each
tutorial snag was something converted silently left out. The build now
records, per FNV quest, its lines built and left out with the blocking
condition, choices left with no reply, and objective targets not built,
and per NPC the packages left out (`spike/readiness.py`, written to
`temp/fo4_readiness/<plugin>.json`).
`tools/validate/fo4_quest_readiness.py` joins them with the plugin's
unfilled script properties (by owning quest: stage results, quest script,
its lines' results) and the packages of each quest's speakers, and marks
each quest clear or to check before it is played.

<a id="named-references"></a>**References past the edge (built 2026-10-14).**
Packages aimed at a marker past the build's cells were left out as
location or target not built (Ringo's caravan, Hayes' Forlorn Hope trip),
and GetDistance from one could not convert (the prospectors' meal and sleep
packages measure from `VProspectorDenCampsiteMarkerREF`, 472 units past the
region's south edge). FNV keeps those references persistent in the
worldspace's persistent cell; `spike/named_refs.py` places the ones a
placed actor's packages (its own or its template chain's) name as
location, target or condition parameter there too. FNV's Find package
(the prospectors loot 5 containers, Allow Killing and Stealing) has no FO4
equivalent: FO4's Find procedure only picks a spot or seat for Sandbox and
Sit ([drift](fo4_drift.md#recorded)).

<a id="dialogue-conditions"></a>**Dialogue conditions (built 2026-10-14).**
Lines were left out when a condition named something the build lacks.
Three fixes (`conditions.without_absent`, `spike/condition_forms.py`), and a
fourth (2026-10-31):
- *Fixed in this build.* `IsActorTalkingThroughActivator` has no FO4
  counterpart (FO4's `IsTalkingActivatorActor` runs on the activator), so
  every line testing it was left out (77 in the preflight, Benny's Tops
  greeting `001194B3` among them, which cut off his whole VMQTops
  conversation and stage 20). A line naming an actor some talker speaks as
  now reads the [talking-as lists](#talking-activators); on any other line
  the test reads 0 (`conditions.FIXED`).
- *Settled when the form is not in the build.* A test of an actor, voice
  type, cell, worldspace, quest (stage, variable, objective, running,
  completed), script variable, perk or casino the build leaves out reads 0
  here, as FNV reads an unrun quest's variable as 0: `GetIsID Other == 0`
  holds and drops out, `== 1` never holds and the line goes. OR groups
  settle as a whole (an always-true member satisfies its group). The
  engine's own forms (0x1 to 0x7FF, the player) are never settled. A test
  of no form at all (0) reads 0 too (2026-11-06): five lines test
  `GetQuestVariable` on no quest, among them Papa Khan's `0014B595`.
- <a id="exists"></a>*`Exists` (2026-11-06).* FNV's `Exists` reads 1 when
  the line's subject and target differ: combat chatter checks there is a
  second person to answer (GECK wiki). FO4 has no such function, and an FO4
  line always has a listener, so the test reads 1 (`conditions.FIXED`). This
  brings back 19 lines (`GenericKids`, the combat-chatter quests). Drift: a
  line FNV kept for when a group member is near can play when none is.
  A test **run on** a reference the build does not write reads 0 the same
  way (`conditions.unbuilt_reference`); before, it kept FNV's raw FormID,
  which names whatever Fallout4.esm form has that id. One compared with a
  global cannot settle and leaves its line out, counted.
- *Script variables of placed objects.* GetScriptVariable converts on any
  placed reference whose base runs a converted script (actors, creatures,
  activators, containers, doors and the other scripted base types), not only
  on placed NPCs.
- *Made on demand.* An item a line counts or checks worn (GetItemCount,
  GetEquipped, and GetHasNote, which becomes GetItemCount on the player:
  notes are inventory items here) and a form list of items convert when a
  line names them; voice types, map regions' locations, the built cells and
  the worldspace join the lines' form map. So do the encounter zones
  (2026-11-25, `locations.zone_ids`, known before the zones are written in
  the locations stage). Before, every `GetInZone` failed to convert: FO3's
  `MS01RedFollowingPlayerParadiseFalls`, `MS13Enslaved`, `MS13RedEnslaved`
  and 22 lines.
- <a id="line-actors"></a>*Actors a line tests are made first (2026-11-25).*
  `condition_forms.condition_actors`. A line's `GetIsID` or
  `GetDeadCount` of an NPC, creature or leveled list the build has not made
  yet now makes it through `Npcs.actor_form`, as a script property naming
  it does.
  - Before this, FO3's free-form encounter NPCs (`FFER11Settler`,
    `FFER14Ghoul`, the pilgrims, hunters and hitmen) lost all their lines.
    These NPCs are never placed: `FFERepeatA`/`B` and `FFEUniqueA` spawn them
    with `placeLeveledActorAtMe`. Their bases were made only when the quest
    record filled its script's properties, which happens after the quest's
    lines convert (`cell._quests`), so every `GetIsID` of them read as never
    true. That cost 84 lines.
  - 36 more lines test actors FO3 never places or spawns (Stacey, Karen and
    Tuck Johnson, Little Toe, the Canterbury traders …). Those actors are
    made too, so the conversion stays complete, though the lines cannot play.
  - The "line left out" counts and readiness entries now count each line
    once (`SayTopics.left`). A shared line is tried for every speaker and
    scene, up to 261 times. The scratch FO3 build reported 4,058 GetIsID
    losses that were 120 distinct lines.
- <a id="cell-families"></a>*GetInCell names a group of cells (2026-11-25).*
  `spike/cell_families.py`. FNV's `GetInCell` is true in every cell whose
  EditorID **starts with** the named cell's (GECK wiki: "the first part of
  its cell name"). Authors make an empty "dummy" interior to name a group:
  FO3's `BigTown` ("Dummy Cell", no references) stands for its 11 BigTown*
  cells, 6 interior and 5 exterior. FO4's `GetInCell` tests one interior
  cell; all 213 in Fallout4.esm name an interior. So each dummy was never
  built and every test of it read as never true.
  - Measured on the scratch FO3 build before the change: 1,119 lines and 8
    packages left out as "GetInCell: never true in this build". Among them
    were Little Lamplight's MS01 learn and follow packages (16 NPC losses),
    Crowley's MS14 return and Sarah Lyons' MQ11 follow. A group whose named
    cell holds references (`LL`, `RCLowerDeck`) converted, but only tested
    that one cell.
  - FO3 names 21 groups in 168 conditions (PPurity, Tenpenny, RC, LL,
    Citadel, Underworld, BigTown, Megaton, Paradise Falls …); FNV names 8.
  - How it converts, as the Skyrim side does
    ([getincell-prefix-family](../commentary/record_convert_conditions.md#getincell-prefix-family)):
    `cell_families` reads the anchors that CONDITIONED records' tests name.
    A group has more than one cell, or a built exterior. `in_families`
    rewrites each test of a group before conditions settle:
    - "in the group" becomes an OR of an exact `GetInCell` per interior
      member, plus `LocationHasKeyword` of the group's keyword
      (`FNV_InCell<anchor>`, hashed from the anchor);
    - "not in it" becomes the AND of the same tests, distributed over its OR
      group;
    - unbuilt members settle as 0 and drop out.
  - Exterior members: each built one gets its own location
    (`Locations.of_cell`). It is a child of its region's location, with that
    name and marker, and carries the keywords of its groups. Vanilla tests
    `LocationHasKeyword` 360 times.
  - Not verified in game. FO4's `GetInCurrentLocation` (FO3's
    `PlayerInRegion`) counts a child location: it walks up the parents
    (`0x14049e6f0`). `LocationHasKeyword` asks the location itself only. A group
    whose exterior cells belong to a master's build is tested on its interiors
    only.
  - `GetInCellParam` (2026-11-26) names a group the same way (the CS wiki
    describes the same prefix match; FO3's exe not checked). Its member
    tests keep the reference (parameter 2), and the keyword test runs on
    that reference's location; a member the build lacks reads 0, as for
    `GetInCell` (`conditions.ABSENT_ZERO`). FO3 tests the dummies `Vault101` (Butch,
    "not in Vault 101": 6 lines), `Tenpenny` and `Canterbury` (MS02 and
    MS12 packages: 6 entries).
- <a id="effect-tests"></a>*A script effect's test reads its family keyword
  (2026-11-26).* `condition_forms.condition_effects`. FO3's
  `HasMagicEffect MS13Mezzed` (MS13's slaves: 10 lines and
  `MS13MezzedPackage`) tested an effect FO4 conditions cannot name. Every
  copy of an FNV script effect carries its family keyword `TES4FX_<effect>`
  (`script_effects.ScriptEffects.family`), which converted scripts already
  test. A line's or package's `HasMagicEffect` of one is now FO4's
  `HasMagicEffectKeyword` of that keyword (`say_topics.EFFECT_KEYWORD`).
  The Mesmetron's `MS13MesmetronEffectScript` casts `MS13MezzedSpell`,
  whose copy carries the keyword. Also from the same sweep:
  `GetBaseActorValue Karma` (MQ11's Sarah Lyons, 2 lines) reads the karma
  global as `GetActorValue Karma` does (`KARMA_READS`), and since
  2027-01-01 `GetPermanentActorValue Karma` too: James's two answers in
  Autumn Leaves, one for good and one for bad karma, had no line without
  it (not played; no other converted plugin uses it); `IsWeaponInList`
  makes its form list as `IsInList` does (`ITEM_TESTS`, 2 lines); and a
  form list entry that is an actor base FO3 never places is made on demand
  (`Items._built`, as [line-actors](#line-actors)), so Chesterbrook's
  `NPCFFDCChesterbrookBoSLIST` holds its paladin (6 lines).
- <a id="spell-tests"></a>*A test of a spell on someone reads the spell we
  made (built 2026-12-29; Cass's whiskey contest passed on the laptop).* `condition_forms.condition_spells`. FO4 has
  `IsSpellTarget` too, but only consumables' ids were known, so a test of a
  spell left its line out. The spell is now found as a script property's is
  (`Scripts.spell_form`): a script effect's spell, a perk's ability or the
  addiction Fallout 4 has in its place. New Vegas has one such line,
  0015C795: a player with Endurance 9 whom Cass's whiskey left addicted
  outlasts her ("I feel great, actually. Another?"). A tested aid item is made
  the same way (2027-01-01, not played): in a DLC the drinks and chems are the
  game's, which nothing had made yet, so Doctor Mobius's three answers on
  whether the player is drunk, on chems or sober were left out of Old World
  Blues. They are the only lines of the DLC that ask it; New Vegas's own one
  (0015CDEB, Jet and Psycho) converted already.
- <a id="pipboy-light"></a>*The Pip-Boy light (passed on the laptop 2026-12-29).* FO3
  and FNV light it with an ability, `PipBoyLight` (000147), which Old World
  Blues' stealth suit script and its 4 lines test, and Lonesome Road's
  000C432. Fallout 4's light is no spell: the player holds it (+0xC38, what
  0xD769A0 asks). F3NV.dll (`pipboy_light.cpp`) keeps the helper global
  `TES4PipBoyLight` at 1 while it is on, and conditions and scripts read
  that. Without the DLL the light reads as off.
- <a id="carried-weight"></a>*The weight the player carries
  ([#923](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/923), 2026-12-31,
  not built, not played).* FO3 and FNV keep it as actor value 46,
  `InventoryWeight`; Fallout 4 has none, so nine tests of it were left out.
  Two are Honest Hearts' Jed Masterson (`01009EB6`, `01011525`), who won't
  take a player carrying 76 pounds or more (101 with the higher limit) to
  Zion. Seven are Old World Blues' Hoarder (`NVDLC03TraitHoarderAE`): -1 to
  each SPECIAL under 160 pounds. The helper actor value `TES4InventoryWeight`
  stands for it, and F3NV.dll (`weight.cpp`) answers it on the player with
  the engine's own total (0x507DA0), so conditions and Papyrus both read it.
  A value the engine derives, as Carry Weight is from Strength, would go
  stale: GetBaseActorValue (0xCC9670) keeps the derived answer with the actor
  and the save until a value it depends on changes. Without the DLL it reads
  0: Jed always agrees and Hoarder always costs its points.
- *Renamed.* PlayerInRegion is GetInCurrentLocation on the player, of the
  location made from that map region (a cell takes the region holding its
  centre, so it is cell-grained where FNV tests the polygon).
  GetBaseActorValue is FO4's GetBaseValue (both index 277) of the converted
  actor value, as GetPermanentActorValue is GetPermanentValue: 15 of Dr.
  Usanagi's lines (2026-11-02).
- *More left out than needed (2026-11-02; in the 2026-11-05 build, not played).* Of the
  2026-11-01 preflight's 239 lines left out by a condition:
  - The player's base (0x7) and reference (0x14) have the same FormIDs in
    FO4, but a form parameter was checked against the form map only, which
    has no player base: no line testing `GetIsID Player` or `IsOwner Player`
    ever built (90 + 14 in the preflight, mostly HELLOs FNV says only to the
    player, `Target GetIsID Player == 1`; Fallout4.esm has 56 such lines).
    `conditions.unmapped_form`, now the one copy of that check
    (`say_topics` and `dialogue.unconvertible` had one each), takes them as
    they are.
  - A test of an objective its built quest does not author reads 0, as in
    FNV (`VFreeformCampGolf` lines test objectives 30 and 50, which it lacks).
    `quest.objective_globals` records each built quest's authored indexes
    under `(conditions.AUTHORED, quest)`; a form map without that key (the
    package one) settles nothing.
  - GetIsCurrentPackage converts: the dialogue form map holds the packages
    written (`cell._form_map`), and one the build does not write reads 0
    (`ABSENT_ZERO`), as no actor can run it. No line testing it had built.
  - IsInList's form list is made on demand like an item test's
    (`condition_forms.ITEM_TESTS`), empty when a script fills it
    (`BoomerKidGiftList`); 207 lines in the build log were left out by it.
  - Measured from the preflight: 69 lines lose their only blocker, about 46
    more if their quest variable tests convert. Still out: CMNY money and
    casino chips (GetItemCount; no caravan or casino system yet), Lily's
    child-race tests (FNV's ethnic races have no FO4 counterpart),
    GetDisposition (no FO4 function), `GetCasinoWinningStage`.
  - The 92 "topic in no scene that starts" lines are the same losses one
    step on. Every one sits behind a line its condition left out (Mrs.
    Weathers' `00136DFA`, GetItemCount; Cass's `0015C795`, IsSpellTarget),
    and the scene of that line's Choices is built with nothing to start
    it. 58 of them are behind the blockers above.
- *Census and fixes (2026-11-12, not built).* What the whole-map build
  still leaves out, by cause, and the fixes for empty actor parameters,
  race and class tests, items the build cannot make and uncounted menu
  answers: [dialogue gaps](fo4_dialogue_gaps.md).
- *Quest conditions.* An FNV quest's own conditions gate all its dialogue
  (vDialogueEDE: `GetIsID` ED-E; Doctors: DoctorsDialogueFaction, not Doc
  Mitchell's voice type). `say_topics.with_quest` ANDs them into each line,
  because the shared greeting quest and the Hub have no FNV quest to carry
  them. Without them, ED-E's beeps greeted everyone and doctor topics showed
  on every NPC. A player option is made per prompt **and quest**, so its
  shown conditions (the OR-groups its lines share, plus speakers) can scope
  it. One option for lines from several quests had none, and showed on
  every NPC: 37 prompts before, 1 after (`[Leave]`). When each line adds
  one test of its own to what they share, the option also needs one of
  those tests (an OR group, `Conversations._either`): Johnson Nash's "How's
  Primm these days?" has answers only once Primm has a sheriff, and showed
  with none before (fixed and played 2026-10-17).
  When lines add more than one test, the "some answer passes" test is
  spread into OR-groups: one per pick of a group from each line (an OR of
  ANDs as FO4's AND of ORs), up to `MAX_CLAUSES` (16). Nash's "How can I
  bring rule of law back to Primm?" showed after Beagle's rescue with no
  answer passing (each needs stage 100, or Meyers 2 and NCR 0), and
  choosing it stalled the talk; FNV hides such a topic. 8 options in the
  region changed (fixed and played 2026-10-18).
  Past `MAX_CLAUSES` the option had no such test at all: Tommy Torini's
  "Let's talk about the acts I recruited." (10 lines, 6 needing
  `VMSTopsTalentPool` stage 10) showed as soon as the quest ran (whole
  map, 2026-10-24). It now gets one OR-group of one group per line, the
  one most lines share (`conversation.one_each`): looser than the full
  spread, but false whenever no line could pass. (`one_each` and the pad
  lines went with the XDI menus on 2026-11-11: `9c8f374a`,
  [menu as built](fo4_dialogue_menu_plan.md#converter-built).)

<a id="blank-choices"></a>**Blank choices (2026-10-24; diagnosis corrected 2026-11-01, below).** On the whole
map, Cliff Briscoe offered one choice reading "dialogueentry" (FO4's
text for a choice with no prompt) and Manny Vargas an empty one. A
choice is a player line with the prompt and the answers' conditions
(`Conversations._prompt`), then one empty "pad" line per further answer,
so the player lines pair up with the NPC's. The pads had no conditions.
FO4 shows a topic's first player line that passes; when the prompt's
conditions failed (a topic not yet unlocked), the pad passed instead and
showed blank. Cliff's choice topic holds 11 prompts and their pads. Each
pad now carries its prompt's conditions.
- *Say Once prompts (2026-10-31, after a lone "dialogueentry" option in
  play).* A prompt whose answers were all Say Once also carried FO4's own Say
  Once flag, which the pads did not. Picked once, FO4 dropped the prompt for
  good while its pads, reading the answers' markers, still passed for the
  answers not yet said: a blank option, alone if it was the menu's only one.
  An example is "What are Powder Gangers?", answered by two NPCs. FNV's Say
  Once belongs to the NPC's line, as the markers model it, so prompts no
  longer carry the flag. 383 built options had this shape.
- *Corrected 2026-11-01.* XDI never lists a pad: its DLL skips a player line
  with no response, and "dialogueentry" is the menu's fallback text when no
  option is left at all. So both reports above were menus with no passing
  option. Cliff's prompt failed, and the Say Once prompt dropped once said.
  Neither was a pad showing. The rules and the audit that now checks every
  menu for them are in
  [tools_preflight.md](../commentary/tools_preflight.md#xdi-menus).

<a id="line-order"></a>**Topics are listed, and lines read, in New Vegas's order (#1106, 2027-01-01).**
Two orders went wrong:

- **The topic list.** FO3/FNV keep the topics a person can be asked about
  sorted by the topic's own priority (DIAL `PNAM`, default 50; `0x61A450`,
  `0x83F110`), highest first. The export drops `PNAM`, and we listed topics as
  their first lines stood in the file. 570 of New Vegas's 1,723 listed topics
  and 217 of Fallout 3's 763 have a priority of their own, and 133 of 262 and
  170 of 260 people with two or more listed topics showed them out of order
  (Little Buster asked about Cook-Cook fourth, where New Vegas puts it
  first). Equal topics keep the file's order, as a new game has them: the
  games' own sort, run on New Vegas's 2,283 listed topics, leaves 99% of equal
  pairs so. Loading a save turns equal ones around, which we do not copy. A
  Choices menu keeps its authored order (`BuildMenuTopics`, no sort).
- **An add-on's lines in a game topic.** Both engines load a line after the
  one its `PNAM` names, first for 0, and last without the field (FNV
  `0x619820`; FO4's `TESTopic` the same, and every line of FO4's own DLC
  carries it). We wrote none, so whatever a DLC or a mod added to one of the
  game's topics went last: its topics under `[Leave]`, its answers after the
  game's for the same question, its greetings after all of the game's.
  2,141 of New Vegas's 5,300 GREETING lines name no person (227 of Fallout
  3's 2,542), so a mod's NCR trooper with a game voice said a crowd line
  instead of their own. An add-on's goodbye lines stood behind the silent line
  that always passes, and were never said.

`line_order.LineOrder.rank` is the source's order: quest priority, then each
quest's lines as its plugins place them, then the shared infos it borrows.
`joined` puts each new line before the first of the master's built lines that
ranks after it and names the line in front (`PNAM`); a built line we cannot
rank (the silent ones, `[Leave]`) stays at the end. Barks, `SayTo` topics and
the copies scripts say (`SayTopics.build`, `said_copies`) go the same way.
Lines and options keep their ids.

<a id="greeting-scene"></a>**The greeting opens by script (2026-11-01, after play: every NPC's
talk showed only "dialogueentry" on the 00:24 and 13:25 builds).** Every
NPC's talk runs the one shared GREETING scene. The silent starter line in the
shared Greeting topic used to start it through TSCE, with ALFA putting the
speaker into the Speaker alias. TSCE does nothing to a scene already playing.
A GREETING scene left playing (a talk cut off, a force greeter that never
arrived, or a save made mid-talk, since saves keep a scene running) made every
later talk open the dialogue menu with no menu scene behind it. XDI then
returns no option, and the menu shows its fallback text
([XDI menus](../commentary/tools_preflight.md#xdi-menus)). The REPCONN
intercom still worked because `StartConversation` starts the scene from
Papyrus. Every record of the dialogue path matched the 2026-10-31 build that
played well, so the cause was this runtime state, not a record.

The starter line now carries `F3NV_Greeting` (no TSCE, no ALFA). As the line
begins, the script stops the GREETING scene if it is playing, then calls
`TES4Polyfill.StartConversation`, which forces the speaker into the Speaker
alias and starts the scene, as the intercom's path does. A greeting step
placed past a scene's first phase keeps TSCE. Not yet played.

*A force greet's package test stays in the greeting (2026-12-30, not yet built).*
The lines of a topic a force greet names also test that its package runs
(`GetIsCurrentPackage`). The test used to follow the line wherever it was
said. Two of Ulysses's lines are Follow Ups later in the same talk, after the
package has ended, so neither passed and the talk stopped (137 s and 216 s on
the test machine). Four lines had it outside a greeting: his two and two of
FalloutNV's. `Conversations.packaged` is now keyed by the step too.

<a id="way-on"></a>**A talk goes on when no Follow Up passes (2026-12-30, not yet built).**
After a line FNV plays the first of its Follow Ups that passes. When none does,
`DialogMenu` calls `UpdateTopicList` instead: the line's own Choices, else the
topic list, and the talk closes when there is nothing to show. Our Follow Ups
step held only the Follow Ups, and Fallout 4 waits on a dialogue action whose
topic has no passing line: Jed Masterson stood silent for 57 s and 147 s, until
the player walked off. Lists whose lines can all fail (each has a condition
beside its speaker, or is said once): FalloutNV 185 of 472, Dead Money 25 of
146, Honest Hearts 8 of 12, Old World Blues 53 of 235, Lonesome Road 26 of 73;
FO3 has no Follow Ups.
- Each Follow Ups topic of a player's talk now ends in a silent line without
  conditions (`Conversations._way_on`). It goes to the Choices beside those
  Follow Ups (`Hub.beside`, ten lists in FalloutNV; where the lines naming a list
  differ, two of them, the Choices most of them have), else the topic list, else
  ends the talk.
- The lines beside it still run on to the next phase of their scene. Vanilla
  does this: 76 of Fallout4.esm's lines leave the middle of a scene for another
  one while others of their topic run on.
- A scene's steps are all placed before any of its lines is built
  (`Conversations.scene`). Built one by one, a way on's menu took later steps of
  the scene it was leaving: `00160723`'s scene fell from 10 phases to 2.
- It has no voice of its own, so it gets the short silent recording
  ([silent lines](fo4_spikes.md#silent-line)) in the voices that record one of
  its topic's lines (`voice.way_on_jobs`), not in every voice.
- Chats between two NPCs are left alone: one hung this way in 1,025 test logs.

*Force greets a quest script names (2026-11-02; in the 2026-11-05 build, not played).*
The greeting takes the force greets' topics (`Packages.topics`) when it is
built, but a Dialogue package that only a quest script or stage fragment
names (`AddScriptPackage`) was written when that property filled, with
the quest record, after the greeting. Its topic's lines never joined the
greeting: Vikki and Vance's floor manager (4 lines), Jack's lesson (2, and
the 4 its Choices lead to), Sarah's tour start, Lt. Markland's training.
`Packages.named_by_quests` now makes those packages first.

<a id="shared-infos"></a>**Shared infos (2026-11-02; in the 2026-11-05 build, not played).** An FO3/FNV
DIAL lists, under each of its quests (QSTI), lines of other topics it also
answers with: INFC (the INFO) and INFX (its place in the topic's list),
xEdit's "Shared Infos". The export dropped them. In FalloutNV.esm there are
2,607 such links, and 1,738 topics have no lines of their own, only shared
ones. Each line belongs to the borrowing quest itself, and 1,007 of the 1,033
lines were built under their own topic. The build lost the **player's
option**, though: a Choice of such a topic had no line in the Hub, so the menu
dropped it (readiness "choice without a line": 1,624 topics, 4,070
placements). The export now dumps `SharedInfo[i].Quest`, `.Info` and
`.Index` (`dialog_misc._emit_shared_infos`); only DIAL.txt changed, every
other line identical. The Hub (`conversation.shared_lines`) adds, after the
built quests' own lines, a copy of each shared line a player topic (Topic
type, not GREETING) borrows for a built quest: its ParentDIAL is the
borrowing topic and its Hub key `<INFO> via <topic>`, so the option shows the
borrowing topic's prompt (2,495 of the 2,607 lines have none of their own)
and answers with the line, its voice, fragments and Say Once mark. A copy's
FormID owner is `INFO <line> 1 via <topic>` (`say_topics.SHARED`), so its
count never meets the line's own copies: 4 shared lines hold bare
`INFO <line> N` ledger keys an ordinary copy could have taken over. INFX is
dumped but unused: shared lines follow a topic's own, in file order.
Measured on the 2026-11-02 09:20 build: 2,306 copies give 1,854 topics lines,
which answers 1,624 of its 1,686 unanswered Choice topics (4,074 of 4,233
placements). A topic that lists its own line among its shared infos takes
no copy (2026-11-09, not built): the copy answered it a second time, behind
an identical first (the menu audit's `answer repeated`, 146 menus); 109
copies leave the Hub.

<a id="one-option-per-topic"></a>**One option per topic (built 2026-10-26; Jason Bright's pair played 2026-10-26, Doc Mitchell's not yet).** FNV
shows a topic once, with the prompt of its first passing line. The build
makes an option per prompt and quest (`Conversations._option`), and the
whole-map path had dropped the spike's "no earlier option could be chosen"
test (`dialogue.exclusivity`), so a topic whose lines carry two prompts
showed both whenever both could pass. Found in the records while auditing
the [menu audit plan](done/fo4_menu_audit.md#exclusion): Jason Bright offered
"Sorry. Not interested." and "Like I said, not interested." together before
the first (Say Once) was said; Doc Mitchell offered "Okay, fix me. Here's
100 caps." beside "Sorry, I don't have 100 caps." to a player holding 100
caps. Up to 167 FNV topics have two prompts for one named speaker that can
pass together.
- *The test.* An option now also needs each line of another option of the
  topic that FNV tries before one of the option's lines to fail, unless a
  line of the option before it passes (`Conversations._earlier`). A line
  fails when a test of each condition group fails (the negated tests as
  one OR-group, or one per pick of a test from each group), its Hub quest
  is stopped, or, Say Once, its marker stage is done (`_unpassed`); "a line
  of the option before it passes" ORs in a group of each such line
  (`_unless`, Nash's "How can I bring rule of law back to Primm?", whose
  lines sit before and after four other prompts). A line whose conditions
  always pass leaves the option a never-true test (GetIsID of the player's
  base on the NPC), as FNV never reaches it.
- *Lines said through a talker (2026-11-01, after play: Chris Haversam's
  intercom showed "Got it.", "Sure." and "All right." at once).* The three
  are one FNV topic's lines, a Random pile that tests only GetIsID Chris.
  Through his intercom the speaker is the talker, which passes as
  `GetIsID(Chris) OR IsInList(his talking-as list)`
  ([talking activators](#talking-activators)). "Got it.'s line fails" had
  negated only the GetIsID, which is true for the talker, so the later
  prompts showed. A talked-through speaker test is now a two-test group:
  one "fails" clause per branch (`_clauses`), so the line fails only when
  the speaker is neither Chris nor in his list. FNV picks one of the pile at
  random, and so does the build ([random lines](#random-lines)); an option
  whose pile has several prompts still shows the first one's (FNV 1 pile,
  FO3 15).
- *Which lines count.* Only a line that can pass for the same actor
  (`_together`): the same speaker by a lone GetIsID, or a named speaker
  whose fixed facts let the other line pass (`speaker_facts`: its GetIsID,
  voice type and factions, through its templates). A faction any script
  changes (AddToFaction, RemoveFromFaction, SetFactionRank, ModFactionRank
  in scripts, lines, quests, packages and terminals) is never settled.
  (`_can_say` settles the line with `settled_on`, shared with holotapes.)
  Tried and dropped (third build, 2026-10-26): settling an earlier line
  naming no speaker on each of the option's speakers, one OR-group each
  guarded by "the speaker is not them". On FNV's records with every form
  built it cut GOODBYE by a fifth; on the real build it added 23% more
  tests (701,128 against 568,860), as one OR-group per speaker outweighs
  one shared one.
- *The cap.* The first build (2026-10-25) had neither and no cap: options'
  conditions grew from 476,319 to 3,578,008 (27.9 MB to 145.8 MB of the
  plugin), 99% of it in the shared GOODBYE topic, whose generic options
  came after dozens of named NPCs' own lines, every pad copying the tests.
  An option's test now takes at most `MAX_CLAUSES` OR-groups, earliest
  lines first; one past it is not tested (counted). On FNV's records (every
  form treated as built) a GOODBYE menu's share fell from 77,276 tests to
  10,723.
- *Not tested (counted):* a line whose negation does not convert or would
  need more than `MAX_CLAUSES` OR-groups, and one past an option's cap.
  Those options can still show beside the earlier one, as before.
- *Measured on the whole-map build (2026-10-26).* Menus where two options
  of one FNV topic can pass at once, by their built conditions alone: 760
  menus in 113 topics before, 152 in 8 after; Jason Bright's and Doc
  Mitchell's menus now exclusive. Of the 8: GOODBYE (the cap); three
  doctor topics the count reports only because it does not know speakers'
  fixed facts (Ada Strauss and Linda Schuler are not in
  DoctorsDialogueFaction, Doc Mitchell has the voice type the Doctors
  quest excludes); four (Big Sal, Gloria Van Graff, Diane, Primm's deputy)
  where the earlier option's own gate is looser than its lines (its "one
  answer unsaid" OR-group or speakers judged apart from the answers), so
  it shows with no answer passing. Options' tests: 476,319 before (27.9
  MB), 1,242,864 after (57.1 MB, 95% GOODBYE); the plugin went from 403 to
  432 MB.

<a id="leave-goodbye"></a>**Leaving a talk says GOODBYE (built 2026-11-18).**
`Conversations._exit`. FO3/FNV's GOODBYE topic (`000000D4`) is a
Conversation-type topic, never listed in the menu. The GECK says the
engine also uses it "when the player exits the dialogue menu": the
speaker says the first passing GOODBYE line and its result script runs.
`[Leave]` used to link to one silent End Scene line, so no GOODBYE line or
result ever ran. Its answer topic now holds the Hub's GOODBYE lines in Hub
order, each ending the scene (own ids, keyed `at leave`), then the silent
line for a speaker with none. The DLL says the first passing one.
- *Found by* the FO3 tutorial case: CG03 stage 10 is "Bye, Dad."
  (`0001CE14`/`0001CE9E`, `SetStage CG03 10`). Leaving Dad's force greet
  closed the menu with 10 unset, so player controls stayed off.
- *Census:* FO3 has 861 GOODBYE lines, 28 with a result and 7 that set a
  stage (CG03 10 ×2, MS14 100 ×3, CG02 38 ×2). FNV has 274, 7 with a
  result and 2 that move a quest (VMS01 40 "Goodbye, Jason.", VMS18's
  objective 60).
- *Tab.* CleanroomDialogue.dll's Tab stops the scene directly (`Leave()`),
  without going through the `[Leave]` row.

<a id="npc-chat-distance"></a>**An NPC chat runs wherever the player is (fixed 2026-11-18).**
`records.pack_scen`. A one-phase scene completes once its speaker is more
than `DIALOGUE_DISTANCE` (500) from the player, so a player who walks off
ends their menu. NPC-only chat scenes (a `listener`) got the same test, so
a chat started more than 500 units from the player ended in its first
frame with nothing said.
- *Found by* the FO3 tutorial case: CG03's `CG03AmataButchConv` started
  `FNV_CG03_Scene3` with Amata and Butch 763 units from the player. The
  phase ended 0.15 s later, so stage 25 ("Amata/Butch conv done") was never
  set. With the player moved beside them, the same scene played Amata's
  line.
- FO3 and FNV NPCs converse anywhere in the loaded area, so the test now
  goes on player scenes only.

<a id="chat-quests"></a>**Each NPC chat has a quest of its own (built 2026-11-18).**
`Conversations._chat_quest`, `cell._write_quest`.
`TES4Polyfill.StartConversation` puts the speaker and listener in aliases
0 and 1000 of the scene's quest, and a chat's later scenes start with
whoever holds them. Every chat of a quest used to share that one pair.
- *Found by* the FO3 tutorial case: CG03's Dad/Jonas chat and the
  Amata/Butch chat (stage 25) run at the same time. StartConversation
  forced Amata and Butch into the pair, then Jonas's line ended and
  started Dad's next scene (`FNV_CG03_Scene8`) with Amata in it. Both
  chats broke, and stage 25 was never set.
- Each `TES4Chat_<topic>` now builds its scenes and topics in a start-game
  quest `FNV_<quest>_Chat_<topic>` with its own Speaker and Listener.
- A chat's first step also holds another quest's line of its topic whose
  GetIsID names an actor that lists a chat package with that topic
  (`Conversations._speakers_lines`, `Packages.chat_speakers`, 2026-11-25).
  There is one scene per topic, built by the first quest with a line of
  its own, and it used to keep only that quest's lines. FO3's HELLO spans
  98 quests: Brock's chat lines with Belle are not in the quest that
  builds `TES4Chat_HELLO`. Taking every quest's lines instead was measured
  and dropped: in a scratch FO3 build the GREETING chat went from 17 scenes
  to 2,655 and the HELLO chat from 1 to 807 (generic lines and their
  follow-ups), for 32,827 more INFOs and 58,467 more archived files.
  Another quest's line gets that quest's GetQuestRunning, as on any shared
  step. Measured: a scratch FO3 build seeded with a baseline build's
  ledger (`Fallout3.formids.tsv`) keeps every baseline FormID, with 0
  records lost; only 28 scene and topic EditorIDs renumber
  (`FNV_CG04_Scene1_0` → `Scene8_0`).
- A chat on any other topic says every quest's lines of it (2026-12-31, not
  yet played). One topic of the 11 plugins is such: the Strip's fountain
  girl's `VDialogueTheStreetSS1Fem01Wooo` (12 lines, 3 quests), whose "Wooo"
  tests her faction, not her id, and sat out of the scene Hoover Dam's quest
  builds.
  To compare two builds for drift, give both the same ledger. A fresh
  ledger hashes each keyed record's creation-order key (`new_id`'s
  `legacy`), so two scratch builds with different ledger histories showed
  9,070 INFOs "moved" that a player's rebuild keeps.
- It shares its parent's placed steps and keys, so no existing FormID
  moves (the quests are new ids, `QUST chat <quest> <topic>`). A step
  that two chats both reach is still built once, in the first chat's
  quest.
- Walk-ups (SayTo the player) stay in their quest.

<a id="chat-listener-required"></a>**A chat's Listener is required where it speaks (built 2026-11-18).**
`records.pack_scen`. A chat scene's Listener (alias 1000) was always
Optional. Where the Listener says a line, it is now a required actor; it
stays Optional in scenes where it only listens.
- *Found by* the FO3 tutorial case: CG03 stage 25 never came. Amata's first
  line in `FNV_CG03_Scene3` starts Butch's turn (`FNV_CG03_Scene4`) by TSCE.
  Scene4 began and finished at once with no line, though its counter and
  Butch's condition passed and starting Scene4 by hand played the rest.
- *Measured on the laptop* (console `cgf "TES4Polyfill.StartConversation"`,
  counter reset each time): Scene3 → Scene4 failed 5 of 5 (from counters 0
  and 2, after a quest stop/reset too); the byte-identical Scene5 → Scene4
  worked 4 of 4. Their records, topics, lines and voice files are identical
  but for FormIDs. Butch's own bully taunts were not the cause.
- *The explanation that fits every hand-off seen:* a quest's scenes update
  in file order (CG03's chat: Scene5, Scene4, Scene3). A TSCE target listed
  before the ending scene starts while that scene still holds its actors.
  The required Speaker is taken over (Amata's line ends inside Scene4);
  the Optional Listener is left out, so its action is skipped. Scene5 is
  listed first and ends before Scene4 starts; Scene4 → Scene5 works because
  Scene5's line is the Speaker's. Dad and Jonas's chain (Scene8, 7, 6) fits
  too. The update order is inferred from the trace order, not disassembled.

<a id="actor-dialogue"></a>**NPC-to-NPC chats as Actor Dialogue quests (built 2026-10-31, played 2026-12-30).**
`spike/actor_dialogue.py`. FNV starts a random conversation when an NPC
greets another with a HELLO line whose Link From is blank and which offers
Choices: the other NPC (the Target) answers from those topics, and later
lines alternate as in any chat. Examples: a Kings voice greets Cass in
Freeside (`vDialogueKings` HELLO 00156407..00159769, Cass answers
`VCassFreesideSass*`), a King asks another about the Wrangler
(`WranglerResponses`), Rex growls and Boone calms him
(`VDialogueCraigBooneRexCalm`), Jack meets Janet at Nellis
(`VFreeformNellisNellisJackTopic022` and on). The build put these HELLO
lines in FO4 Hello topics and nothing played their Choices, so the
answers were "never played": 26 of the 89 lost lines on the
2026-10-31 build (Cass 17, the Kings 3, Boone 2, Jack and Janet 4).
Fallout 4 runs such chats as Story Manager Actor Dialogue (`ADIA`) event
quests: 297 in Fallout4.esm, e.g. `ConvDiamondCityGenericNPC03` 00021E6B.
- **Which lines.** Each HELLO line of the cell quests with Link From blank
  and a Choice into a non-engine topic that has lines. Its engine Choices
  (`HELLO`, `GOODBYE`) are dropped, and so is its Goodbye flag: most of
  these HELLOs carry it (Cass's DATA flags 3), yet the Target answers.
- **The quest** (`FNV_Chat<HELLO FormID>`, not start-game enabled, FNV
  quest priority, ENAM ADIA). Two aliases filled from the event (ALFE
  ADIA, Allow Reserved), as `CabotHouseConvEdwardJack01`'s: Speaker (0) is
  its first actor (ALFD `R1`), who starts the talk, on the HELLO's condition
  groups that test no Target; Listener (1000) its second (`R2`), on the
  groups that test only the Target, made Subject tests, plus one OR-group
  of the answers' named speakers (GetIsID) when every answer names one.
  [Why each has its own](#chat-refused).
  Neither alias takes the player (GetIsID 00000007 == 0). A group testing
  both actors stays on the line alone.
- **The scene** is the chat scene StartConversation between NPCs already
  gets (`Conversations`, `TES4Chat_`): the HELLO said by the Speaker, then
  the answers by the Listener, its Target tests on the Listener alias. It
  begins on quest start and stops the quest at its end (FNAM 0x03, as
  `ConvDiamondCityGenericNPC03Scene`'s 0x17).
- <a id="chat-stages"></a>**The whole chat is one scene (#795, passes in game 2026-12-30).**
  `actor_dialogue.Chat`. A chat used to be split into several scenes, as
  [any conversation is](#scene-joins), and the first one's end stopped the
  quest: the next scene was cut as it began. Of 380 logged runs, 21 second
  scenes began, 18 started their first step and none finished it. 1,060 of
  Fallout 3's 1,087 chats were split and 7 of New Vegas's 22.
  - Each step is a phase, placed after every step whose lines lead to it. A
    line leading on sets a stage of the chat's quest as it begins (INFO
    TIQS), numbered as the next step's phase, and that phase starts only
    once the stage is done (`GetStageDone`). The engine skips a phase whose
    start conditions fail (`BGSScene::RunScene`), so a step nobody led to,
    or whose question got no answer, is passed over and the scene still
    runs to its end and stops the quest. A line that ends the chat ends the
    scene (INFO End Running Scene), and so does one leading back to an
    earlier step (15 of the 3,017 ways on in Fallout 3's chats).
  - It is Fallout 4's own way: 504 of its phase start conditions read a stage
    done, and `CabotHouseConvEmogeneWilhelmina03`, an Actor Dialogue quest,
    has lines picked at random set stages 10, 20 and 30 as they begin, for
    the later lines to test. Neither the lines nor the quest need a script
    for it (10 such lines in Fallout4.esm). A quest that starts again has its
    stages cleared.
  - The other way, a first scene that does not stop the quest and hands over
    by TSCE (vanilla's `DogReactionDistaste`: FNAM 0x5, then 0x6), leaves the
    quest running for good when a step has no line to say or the chat is
    interrupted.
  - Every chat built with stand-ins on the exports: the same lines, topics
    and ids, in one scene each. Only the extra scenes go: 2,756 of Fallout
    3's 3,843 and 7 of New Vegas's 29. The longest chat has 17 phases.
  - **A plugin's lines in a master's chat** set the stages the master's scene
    waits for (`MasterTalk.place`: the phase's number), and its override of
    the quest keeps the master's stages. The master's scene is left as it
    is, so a step it has no phase for is left out and counted (`actor
    dialogue steps left out`): 10, all in the Unofficial Fallout 3 Patch.
  - `tools.validate.fo4_trace` counts how far the random chats of a run got.
    On the round of 2026-12-30, 12 of 12 got their answer (Moriarty's Saloon,
    Point Lookout's cathedral).
- <a id="actor-dialogue-own-lines"></a>**A DLC's or mod's chat says the
  plugin's own lines alone.** Its Listener is filled only by someone who has
  one of them. A step no master plays says the masters' lines too in a player
  conversation ([mod edits](fo4_plugin_layout.md#mod-edits)); for these
  chats that copied Fallout 3's lines of each topic into every chat: 3,007
  `INFO` became 8,463 in Anchorage, with 5,840 more voice files, and the same
  in Broken Steel, The Pitt and Zeta (built once, 2026-12-24).
  - **A package's chat too, when the plugin adds its quest** (#258, not yet
    built; `Conversations._whole`). Broken Steel's `DLC03EncounterTPTopic`
    ends on GOODBYE, which 88 Fallout 3 quests share: each of its two GOODBYE
    steps held 634 of Fallout 3's `INFO` beside 53 of the plugin's. The
    raider's authored line is Broken Steel's own `0100275A` ("Come on, boys!
    Let's get 'em!"); 13 of Fallout 3's (such as "Bye.") pass for her too and
    could play instead.
  - A chat of a **master's** quest a plugin edits still says the masters'
    lines. They may lie in another of the masters' quests (`00018569` says
    lines of `00018576`), so the test is whose the chat's quest is, not the
    line's. Census of the 26 built plugins: 47 such `INFO` in Broken Steel and
    4 in Goodies, all kept; only the two steps above change.
- **The node.** One quest node `FNV_ActorDialogueNode` under Fallout4.esm's
  ADIA event node 00021E65, after its last child (RandomConversations
  00021E66), tries the quests highest FNV priority first and starts one
  (Num Quests To Run, MNAM 1, as `AO_LightsNode`), not sharing the event.
  Each quest waits a day before it runs again (raw RNAM 576, as
  `DmndGenericNPCConversations`), where FNV repeats a HELLO whenever its
  conditions pass: accepted drift.
- <a id="actor-dialogue-node"></a>**A DLC's or mod's chats have a node of
  their own (#818, passes in game 2026-12-30: `zz_fo3_spots/23_dlc_chat`, 11 of
  Point Lookout's in four minutes).** The node is a generated record, so a DLC got
  the game's, with its chats added; that is no edit the DLC holds, so
  [`drop_unchanged`](fo4_plugin_layout.md#dlc-dialogue) took it out and
  nothing listed the chats. None of the 173 in the nine built plugins with
  chats could start (Anchorage 16, The Pitt 24, Broken Steel 19, Point
  Lookout 30, Zeta 9, NVWillow 44, Vault 691 23, the Unofficial Fallout 3
  Patch 5, Bounties II 3; the games' own 1,109 were all listed).
  - A plugin whose master holds the node writes `FNV_ActorDialogueNode_<plugin>`
    with its own chats alone, at the same place. A chat it edits stays in its
    master's node, and a plugin with only such chats writes none.
  - Several nodes naming the same previous one is what Fallout 4's DLC do:
    Far Harbor's `DLC03Conversations` and the Vault-Tec workshop's
    `DLC06VaultWorkshopConversations` both follow 0005BCAA. The game puts a
    node straight after the one it names, so the plugin loaded last is tried
    first, then the others, then the game: no node shares the event, and one
    that starts no quest passes it on.
- <a id="chat-refused"></a>**A chat's two roles take one actor each (#819,
  passes in game 2026-12-30: 12 chats started, none refused; 4 of 10 were before).** Of 133 chats in 409 laptop logs, 80 began and said nothing, 52 of
  them over exactly one frame after they began. Both aliases asked for any
  actor of the event (ALFD All), so an NPC passing both roles' tests could
  fill both, and nobody can chat to themselves:
  `chat 08E58FBD of 086D8485 to 086D8485 refused` in F3NV.log.
  - One built NPC passes both roles' id, voice, race, sex and faction tests
    in 342 of Fallout 3's 1,087 chats, 12 of New Vegas's 22 and 13 of Point
    Lookout's 30. Those are 72 of the 74 logged chats that were over within
    0.15 s without a word, and 28 of the 33 that played: the game fills them
    either way.
  - Vanilla asks for All only where no one can fit both, as two voice types.
    58 of its Actor Dialogue quests name the actors, `R1` and `R2`, as ours
    now do. The event holds the NPC who starts the talk, then the one talked
    to (`SendDialogueEvent`), as New Vegas's HELLO has its speaker and its
    Target.
  - How a refusal looks: two NPCs raise the event only when each can chat to
    the other (0xCFF2D0, asked both ways by 0xD2BD40). The quest's scene asks
    again for its speaker as it is about to start (0x637D60). A no there asks
    for the scene's end but does not stop it from starting (0x636F20), so it
    begins, runs no phase and ends on the next frame. The quest then waits
    out its day.
  - What else the game tests there: both may chat, neither fights, both
    packages allow chats, the player is in no talk, the listener is not
    asleep, and the speaker is drawn, says no line, is standing or sitting
    (not on the way), has a package that does not interrupt, waits for no
    player, takes no command, is within 3,000 units of the player and,
    indoors, on the listener's floor. `chats.cpp` in F3NV.dll only watches:
    F3NV.log gets a line for each chat that starts or is refused, with the
    tests it failed ("no test found, 0 apart" is one NPC in both roles).
  - The 5 to 10 s set as a chat starts (`fRandomSceneAgainMinTime` and
    `MaxTime`) hold nothing up: they are set back to 0 as it ends (0x6376D0).
- **Preflight.** A scene beginning on quest start is reachable, so
  `--audit dialogue` counts the answers as played without a change.
- <a id="chat-follows"></a>**A chat says only lines that may follow (#689,
  built 2026-12-29).** The games test an answer's Link From against the topic just
  said ([rule](../reference/fallout_dialogue_start.md#link-from)); the
  converter read none, so a Rivet City chat could close on a goodbye written
  for another talk. `Conversations._after` now leaves out of a chat's next
  step the lines that may not follow (`say_topics.follows`), and a line
  nothing may follow ends the chat.
  - A chat knows what it said before each step, so nothing is tested at run
    time. Where two topics lead to one step and different lines may follow
    them (22 steps of Fallout 3's chats, none of New Vegas's), the first
    topic's step keeps its key and the other gets a step of its own, keyed by
    the topic too: no existing id moves.
  - Every HELLO chat built with stand-ins on the exports: Fallout 3's go from
    350,738 line copies in 4,294 scenes to 280,824 in 3,843, New Vegas's from
    683 in 31 to 671 in 29. 92 of Fallout 3's 3,340 lines and 12 of New
    Vegas's 344 are left with no chat at all; none has a way to play in the
    original either.
  - The Listener is filled by someone with an answer that may follow HELLO.
  - Not done: a script's chat may still open on a line that names a topic
    (the games refuse one between NPCs; McGee and Hayes's
    `PrimmNCRSheriffConvo` has no other), and the topic is the first with a
    passing line, where the games pick one at random.
- **Open.** Only HELLO lines with Choices become chats; a HELLO line that
  tests its Target as another NPC but offers no Choices (the Strip's 28
  `vDialogueTheStrip` remarks to a faction member) stays in a Hello topic.

<a id="say-once"></a>**Say Once across copies (built 2026-10-15; markers moved to their own quest 2026-10-19).**
In FNV, Say Once belongs to the NPC's line. Once it's said, the topic
drops out of every menu.
- **The problem.** The build makes a copy of a line for each menu or step
  it plays in. Sunny's "survive in the desert" topic sits in her greeting's
  choices and in the topic menu. FO4's Say Once (ENAM `0x4`) hid only the
  copy said, and FO4 has no condition reading whether an INFO was said.
- **Size (2026-10-15).** 234 Say Once lines; 84 had more than one copy
  (61 two, 14 three, 4 four, 5 seven).
- **The fix (`spike/say_once.py`).** A Say Once line gets one marker stage
  in one marker quest, `FNV_TES4SayOnce` (start game enabled).
  - Each copy carries the `F3NV_SayOnce` script (properties: the marker
    quest and the stage), whose `OnBegin` sets the stage as the copy
    begins; `OnBegin` runs beside the line's own fragments (vanilla's
    `TopicInfo.psc`). It plays only while the stage is not done
    (GetStageDone == 0 on the marker quest).
  - A player option whose answers are all Say Once shows while one of them
    is unsaid (one OR-group).
  - <a id="say-once-either"></a>A Say Once answer's marker also joins that
    answer's own tests when the option's gate is distributed
    (`Conversations._either`), so the option needs one answer that both
    passes and is unsaid (2026-11-09). Before, the gate ANDed "some answer's
    tests pass" with "some answer is unsaid", which held with no answer able
    to play: Vulpes Inculta's "What lessons did you teach here?" (two Say
    Once answers, KnowVulpes 0 and 1) stayed after its answer was said, and
    choosing it ended the talk. 353 FNV options of two or more lines hold a
    Say Once line (87 all Say Once, 266 some).
  - <a id="either-speaker"></a>Each answer's own speaker test joins its
    tests in that distribution too (2026-11-09, built, not played). Before,
    the speaker was only a separate OR-group, so an option two NPCs answer
    held for either speaker on the other's line. Examples: Big Sal's "Tell
    me about the plan." (Nero's answer has no test) and Rex's "All right,
    you're good." (Arcade's has none). Menu audit check 3: empty options
    233 → 10 ([check 3](done/fo4_menu_audit.md#built-gates)).
  - One marker per line, so a line with copies in two quests (the greeting
    quest and VFreeformGoodsprings) hides in both once said.
  - A failure copy marks its Say Once challenge said too. 76 of FO3's failure
    copies are Say Once themselves, so their one `F3NV_SayOnce` holds both
    marks (`AlsoMarks`, `AlsoStage`); two entries of one script on a line
    could lose a mark.
- **Why not the line's own quest (the first build, played 2026-10-19).**
  The markers first sat in the quest of each copy, set by TIQS (which can
  set only the INFO's own quest). FO4's GetStage, in scripts and conditions
  alike, reads a quest's *highest done* stage (CK wiki,
  `GetCurrentStageID`), so the first marker said stood in for the story
  stage: VCG01 read 22583 after "You're awake", its timer's
  `GetStage() == 5` never held and the intro stalled, while every
  `GetStage >= n` condition passed, so Doc stood up and gave his "please,
  have a seat" greeting. Any quest with a Say Once line was affected.
  Saves that heard a Say Once line under that build keep such a stage.
- **Stage numbers.** Each is hashed from the FNV line: 10000 + CRC32 mod
  55000. They stay put as content arrives; a collision moves up one.
- **Gap.** On an existing save, a line already heard through one copy can
  show once more through another.

<a id="intelligence-lines"></a>**Low and high Intelligence lines (`pipeline/export_index.py`).** FNV INFO
`DATA` byte 3 bit 0x10 (Low Intelligence) lets a line pass only while the listener's Intelligence is at or below
GMST `iDialogueDummySpeakThisIntOrBelow` (the program's default is 4, FalloutNV.esm says 3); bit 0x20 (High
Intelligence) only above it. 55 lines carry one: FalloutNV 28 low and 20 high, Dead Money 3 and 1, Old World Blues
2 and 1. Fallout 4 has no such flag, so `INFO.txt` is read with a `GetActorValue Intelligence` condition on the
player in front of the line's own ones. In front, because a last condition marked OR would take one added behind it
into its group. Every reader of the export gets it: the menu, greetings, edits of a master's line and the test
planner.

<a id="say-once-a-day"></a>**Say Once a Day (`spike/say_daily.py`).** FNV INFO
`DATA` second flags bit 0x1: whoever said the line says it again only after 12
game hours (`fSayOncePerDayInfoTimer`), so the topic goes on to its next line.
FNV keeps the said lines on each speaker, a talking activator's on its reference
(`HasSaidTopicInfo` 0x935A40, the expiry 0x935AE0).
- **Fallout 4's own rule is not used.** ENAM's Reset Hours stamps the said INFO on
  the player (0x69F8D0 -> 0xD75410) and the picker (0x699610) then skips it for
  every speaker (0xD755F0), and the build says one line through several INFOs.
- **Each line gets an actor value,** `FNV_SaidToday_<line>` (its id hashed from the
  FNV line, kept in the ledger). It holds, on whoever said the line, the game day
  they may say it again. Every copy (greeting, answer, chat, a script's `Say`,
  machines) sets it as it begins (`F3NV_SaidToday`: GameDaysPassed + 0.5) and
  passes only while `GetValue <= GameDaysPassed`. An actor value nobody set reads
  0, so an old save needs nothing.
- **Challenges.** A lost one rests too: its failure copy sets and tests the
  challenge's actor value (`AlsoUntil`), as FO3 records a Say Once a Day challenge
  as said on a loss.
- **Size.** 1,108 lines in FO3 and its DLC, 194 in FNV and its DLC. The 15 of them
  on Dead Money's radio are left out: a radio program must always have a next line.
- **A topic with every line resting says nothing,** as in FNV. A script's `Say`
  then gives up after 2 seconds (`TES4Polyfill._AskSay`).
- **Before (2026-12-29):** Reset Hours on lines naming one speaker, nothing for a
  line several people say, a greeting or an answer. What that fixed stays fixed:
  Party Banter 2's Cass and Michelle said the same two lines without end, each
  Say Once a Day and starting the other's
  ([#693](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/693)).

<a id="random-lines"></a>**Random lines (2026-12-29).** FNV INFO `DATA` flags 0x02
(Random) and 0x20 (Random End) are FO4's ENAM flags of the same bits, and both
pickers read them alike: from a passing Random line on, one of the passing Random
lines is taken, up to a Random End or a line that is not Random. The build used to
write neither, so every topic said its first passing line for good
([#784](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/784)).
- **Every copy keeps its line's flags** (`say_topics.converted`), on its first part
  only: a split line's later parts are asked for by step.
- **Size:** lines that could never play before: FO3 6,636 of its 12,062 hellos,
  barks, chats, greetings and answers in random piles, FNV 3,900 of 8,001.
- **Menus.** The option shows one line of the pile, and the engine picks anew each
  time it is asked, so `CleanroomDialogue.dll` keeps the line an option was listed
  with and the NPC says that one, as FNV's menu does.
- **Failure copies** keep their failure line's flags (FO3: 6 of 225 lines are
  Random); no challenge line is Random.

<a id="karma-page"></a>**Karma page (built 2026-10-14).** Karma is the
`TES4Karma` global the scripts' RewardKarma sets (Karma conditions on the
player read it). Its Pip-Boy tab, KARMA on STAT (`spike/karma_page.py`; [fo4_pipboy_tabs.md](fo4_pipboy_tabs.md)),
has two rows, actor values `F3NV_KarmaPage` sets on the player each time
the Pip-Boy opens (it cannot hook every change: karma moves through a
global, and the level on its own): Karma, very evil to very good by
FNV's thresholds (`fAlignVeryEvilMaxKarma` -750, `fAlignEvilMaxKarma`
-250, `fAlignGoodMinKarma` 250, `fAlignVeryGoodMinKarma` 750, from the
engine settings file), and Title, FNV's karmic title for that kind (evil,
neutral, good) and the player's level (capped at 30). FNV's titles are the
settings `sKarmicTitle<Kind><nn>`: FalloutNV.esm sets 53 of the 90 (the
Mojave titles: Samaritan, Mojave Legend, Vegas Crimelord), the rest keep
the engine's defaults, Fallout 3's titles (Vault Guardian, Urban Legend),
read from New Vegas's GECK (`engine_extract.py --settings
sKarmicTitle`). The KARMA mod (Nexus 80425) shows its own Commonwealth
titles the same way, on STAT.

<a id="reputation"></a>**Reputation (built 2026-10-14).** FNV's reputations
take the Skyrim build's design
([fallout reputation](../commentary/record_convert_character_data.md#fallout-reputation)):
each REPU is a FormList on FNV's own object id listing six globals
(infamy, fame, the mixed, good and bad threshold, the maximum,
`reputation_falloutnv.SLOTS`), `TES4_Reputation` keeps them in step and
re-derives the title from FNV's fame-by-infamy grid, the script
converter's AddReputation family calls it, a script property naming the
REPU gets the list, and GetReputation / GetReputationThreshold read a
global (`spike/reputation.py`). Two FO4 mods were read for reference:
REPUTATION (Nexus 79394) and KARMA (Nexus 80425) keep fame, infamy and
karma as actor values on the player, which their Pip-Boy pages (the Pip-Boy
Tabs F4SE plugin, a 4×4 title grid in `RPTN_ReputationTab.ini`) list. The
globals here show on the REPUTATION tab ([fo4_pipboy_tabs.md](fo4_pipboy_tabs.md)).

**Karma page redraw (2026-10-22).** In play, `set TES4Karma to 500` left
the page unchanged: `F3NV_KarmaPage` set its rows as the Pip-Boy opened,
after Pip-Boy Tabs had drawn them. Since 2026-10-23 our own plugin draws
the tab, filling its rows each time it shows
([fo4_pipboy_tabs.md](fo4_pipboy_tabs.md#how)), so that no longer
applies.

<a id="reputation-messages"></a>**What a change shows (2026-11-04, after
play: no message after Ghost Town Gunfight; not yet played).** FalloutNV.exe's
reputation change (0x615730, GOG) does two things.
- **Every change:** a 2 s HUD message, `"%s\n%s"` of the reputation's name
  and `sRepPositiveGain` / `sRepPositiveLoss` / `sRepNegativeGain` /
  `sRepNegativeLoss`. FalloutNV.esm sets these to "Fame Gained!", "Fame
  Reduced", "Infamy Gained!" and "Infamy Reduced".
- **A title change:** a message box (0x6155f0) with the new title and its
  description and an OK button. It plays `sRepChangePosSound`
  (UIRepGood) after a fame change and `sRepChangeNegSound` (UIRepBad)
  after an infamy change. While a menu is open it waits until the menu
  closes.

Which commands announce (built 2026-12-04, not played): AddReputation,
RemoveReputation and their Exact forms, and crime infamy, as FNV
(0x615c90, 0x615fa0, 0x615730, 0x615a00). SetReputation stores the value
raw, unclamped and silent (0x615580); before, it went through the announcing
path, so its 255 FalloutNV.esm calls (disguises, Novac) showed HUD lines FNV
never shows. AddReputation and RemoveReputation take only FNV's values 1–5
(bumps 1, 2, 4, 7, 12); any other value now does nothing, where it was added
as written (one FalloutNV.esm call: `addreputation RepNVCaesarsLegion 1 10`).
Add and AddExact cap at the reputation's maximum, Remove and RemoveExact
floor at 0. GetReputationPct is a 0–1 fraction (no script calls it); its two
Lonesome Road dialogue conditions (`> 1.0`, `< 2.0`) are still not converted.

The FO4 build:
- `TES4_Reputation.Change` (an override; Add, Remove and their Exact forms
  call it, `Set` calls the silent `Store`) hands the change to `Announce`, off
  the caller's stack. It shows `Debug.Notification("<name>: <text>")`.
  On a title change, once no menu or dialogue is open, it plays the sound
  and shows `Debug.MessageBox("<name>\n<title>")`.
- Its data sits on the REPUTATION tab's quest (`F3NV_ReputationTab`,
  extending F3NV_PipboyTab). The titles are the tab's `Values`, the four
  texts come from FalloutNV.esm's settings, and the two SOUNs are
  converted by `Sounds.descriptor`.
- Each reputation's list holds that quest at slot 8; the name is its page
  actor value's (slot 6).
- Drift: the box shows no description. FalloutNV.esm sets one of the 16
  (`sRepTitlePosTwoNegThreeDesc`); the rest are FalloutNV.exe defaults,
  which the export does not have. The HUD line has no icon.

<a id="standings"></a>**Karma and infamy from kills and crimes (built
2026-10-22; kill karma played 2026-10-22: Powder Ganger kills raised karma).** `spike/standings.py`. FNV's engine scores
these itself. FalloutNV.exe's rules were read for the Skyrim build's
character rules
([karma and infamy](../commentary/character_rules.md#fallout-karma-and-infamy)),
and the FO4 build ports them; FO4 has all the events they need:
- **Data.** The same character data (`character_data`) and amounts
  (`amount_table`): the actors of each alignment (FNV's karma through
  trait templates: 32 very evil, 1,196 evil, 302 good, 10 very good in
  FalloutNV.esm; the lists hold those the build made); 188
  crime-tracking and 44 evil factions; for each reputation, the 37
  crime-tracking factions answering to it (FACT WMI1).
- **Amounts.** Karma per kill of a victim a crime-tracking faction
  claims: evil +100, very evil +2, good -50, very good -100; neutral
  0. Theft -5 unless the owner is evil; karma kept within -1,000 to
  1,000. Infamy: 30 for a reported murder, 2 for a kill in a fight or a
  reported theft or pickpocketing.
- **Rules.** `F3NV_FalloutStandings` on a start-game quest
  (`FNV_Standings`). It is `FalloutRules_Main`'s karma and infamy half;
  a leveled victim is sorted by its leveled base as well as its own.
  Karma moves through `ModKarma` (clamped, then `TES4Polyfill.SetKarma`,
  traced `karma`), infamy through `TES4_Reputation.AddExact` (traced `rep`).
- <a id="karma-messages"></a>**Karma messages (built 2026-12-04, not
  played).** FO3/FNV announce every karma change from RewardKarma, kills,
  theft, locks and terminals, even at the limit (FalloutNV.exe 0x94fd30): a
  HUD message, major past `iKarmaChangeThreshold` (engine default 250) else
  minor, "You've gained / lost Karma!" (`sKarma{Major,Minor}{Gained,Lost}`,
  the same text in both games), with an icon, and the UIKarmaUp or
  UIKarmaDown sound. `ModKarma` now shows the text (`Debug.Notification`)
  and plays the converted sound. The converted scripts' RewardKarma calls it
  too (`TES4Standings.ModKarma`), so it is clamped to ±1000 as well; before,
  it moved the global unclamped and silently. RewardKarma sites: FO3 174,
  Broken Steel 22, The Pitt 9, Point Lookout 2, Zeta 1, FalloutNV.esm 140,
  the FNV DLCs 23. Not carried: the icon (FO4's notification has none). A
  Karma actor value change in a script (`ModAV Karma`, `SetAV Karma`) keeps
  the silent, unclamped `TES4Polyfill.ModKarma` / `SetKarma`: whether FNV
  routes those through the announcing function was not read.
- **Kills and crimes.** Two event quests, `FNV_StandingsKill` (event
  KILL, `OnStoryKillActor` with its crime status) and
  `FNV_StandingsAdcr` (ADCR, `OnStoryCrimeGold`). Each is started by a
  Story Manager quest node added after the last child of Fallout4.esm's
  own event node (Kill Actor 00034A37, CrimeGoldEvent 00245FD3), sharing
  the event so vanilla's nodes still run.
- <a id="steal-karma"></a>**Thefts (owner rule and pickup hook in code
  2026-12-08, not built or played).** The quest's player alias
  (`F3NV_FalloutStandingsPlayer`, all items through
  `AddInventoryEventFilter(None)`, and the ContainerMenu opening and
  closing) reports each item taken, and `NoteItem` decides from its owner
  at that moment, as FO3/FNV's steal alarm does
  ([crime](../reference/fallout_crime_and_aggression.md#what-follows)):
  - **A container's owner**: its own, else the player's cell's
    (`GetActorOwner`/`GetFactionOwner`, FNV's `GetOwner` 0x567790 order).
  - **A world item's owner** comes from F3NV.dll (`pickup.cpp`, plugin
    version 5). `OnItemAdded` names no reference for a world item that is
    not persistent, so the plugin replaces PlayerCharacter's
    `PickUpObject` (vtable 0x256C938 slot 0xEC, 0xD62E60 in 1.11.240) and
    notes, by base form, the item's owner before the game takes it: the
    reference's own ownership (`TESObjectREFR::GetOwner` 0x561E20, ID
    2202616: the NPC owner, else the faction owner), else its cell's
    (`TESObjectCELL::GetOwner` 0x4C9280, ID 2200236). `NoteItem` takes the
    note once through `F3NV_Theft.PickedUpOwner`. An item with no source
    that the player didn't pick up (a script's `AddItem`, a gift in talk)
    has no note, so no owner and no charge.
  - **A theft** unless the owner is the player's base, a faction the
    player is in, or evil (`EvilFactions`, `EvilActors`,
    `VeryEvilActors`): −5 (`KarmaTheft`), seen or not.
  - **Not a theft**: no owner, from an actor (corpse, pickpocket,
    companion, gift), in the BarterMenu, or a container item worth 0 caps
    (FNV sums the value taken).
  - **Once a container visit**: FNV charges a container on closing the
    menu; ours charges the first stolen item and no more from that
    container until the ContainerMenu closes (0.5 s after, as the
    challenges alias waits).
  - **Blast radius** (export census, owned pickups): FO3 charges 3,970,
    FNV 11,464. The plugin's owner is FO3/FNV's own rule (the item's,
    else its cell's), so each is charged by its owner; before the hook,
    870 FO3 and 1,840 FNV items (their own owner, not persistent, in a
    cell with no chargeable owner) counted only through FO4's
    `Items Stolen`, and 18 FO3 and 11 FNV were charged to the cell's owner
    where the item's own is the player or evil. Every owned container
    matches (FO3 804, FNV 2,811). Megaton: 642 chargeable pickups and
    containers, all but 24 owned through their cell (Craterside Supply
    93, the Brass Lantern 84).
  - <a id="wronged"></a>**Locks, hacks and pockets** (in code 2026-12-14,
    not built or played; plugin version 16). `F3NV.dll` (`locks.cpp`)
    notes whom the player wronged: the owner of a lock picked or forced
    unseen, the owner of a terminal as its hack starts (FO3 only), and each
    person whose pocket is picked, caught or not. As the lock, terminal or
    container menu closes, `ChargeWronged` takes the notes
    (`F3NV_Theft.Wronged`) and charges `KarmaTheft` for each that is not
    evil and not the player's own
    ([rules](../reference/fallout_lock_hack_pickpocket.md#ours)).
  - **Open**: an item the player drops and picks back up in an owned
    cell is charged to the cell's owner unless FO4 marks a dropped item
    the player's; neither game's drop was read.
- **Open.** Converted crime factions carry vanilla's no-crime-gold values
  (FNV has no bounty), so FO4 may never add crime gold and the ADCR
  event, the reported-theft infamy, may not fire. A reported murder
  comes through the kill event's crime status either way.

<a id="crime-factions-at-once"></a>**A victim's crime factions, asked at once (in code 2026-12-28, not
played).** A kill's karma came 6 to 20 s late ([#448](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/448)).
`KillKarma` walked `CrimeFactions` in Papyrus, and a native costs its script
a frame: 188 factions in New Vegas (112 in Fallout 3) times `GetAt` and
`IsInFaction` is 376 frames, 6.3 s at 60 a second. The shortest delay
measured was 6.2 s. Naming the factions, the infamy and the crime counts
each walked them again.
- `F3NV_Factions.Among(actor, list)` (F3NV.dll version 20, `factions.cpp`)
  gives the list's factions the actor is in, in one call. It asks the
  actor's virtual 266 (+0x850), which is all Papyrus's `IsInFaction` does
  (Fallout4.exe 0x1107a70): the base's factions, those scripts added or
  took, and the crime faction.
- `F3NV_FalloutStandings.CrimeSides` calls it for all four uses. With an
  older DLL it walks the list as before.
- Still a walk: `Refresh`, last after each crime, reads every faction's two
  counts to find those above 0. Only the nearby NPCs' crime counts wait
  for it.

<a id="standings-mods"></a>**A DLC's or mod's own actors and factions (built
2026-12-28, not played).** The lists above read each row by its object id
alone, so a dependent plugin's own faction 0100ABCD was looked up as the game's
0000ABCD: a copy id nothing writes, left out of the list, and its own actors in
no alignment list. So killing a DLC's evil person scored nothing, and a crime
against a DLC's faction counted nowhere, raised no reputation and never made
it hostile by our rule. Left out of the built plugins, counted from the exports:

| Plugin | Crime factions | Evil factions | Actors with an alignment |
|---|---|---|---|
| Broken Steel | 6 | 2 | 252 |
| Point Lookout | 1 | 2 | 248 |
| The Pitt | 6 | 6 | 186 |
| Mothership Zeta | 0 | 1 | 117 |
| Operation Anchorage | 3 | 0 | 6 |
| Lonesome Road | 2 | 0 | 71 |
| Honest Hearts | 4 | 0 | 25 |
| Old World Blues | 0 | 1 | 19 |
| Dead Money | 0 | 0 | 12 |

Rows now keep the whole FormID; the lists' and count globals' keys keep the
object id, so no FormID moves. The count globals were made and listed all
along, and a list's run-time additions come before its own entries
(CommonLibF4 `BGSListForm::GetItemIndex`), so with a DLC installed each count
was read beside the wrong faction. The lists fill as a new game starts: a save
begun on an older build keeps its old lists. A mod whose own reputation a
crime-tracking faction answers to (Dry Wells Reloaded) overrides the rules
quest, whose arrays pair each reputation with its list; of two such mods the
last loaded wins.

<a id="crime-counts"></a>**Crime counts (built 2026-11-25, not played).**
FO3/FNV's GetMajorCrimeCount and GetMinorCrimeCount have no FO4 function, so
52 FO3 lines (38 major, 14 minor) were left out: NPCs reacting to the
player's crimes (DialogueCrimeKarma, GenericCrimeKarma, Little Lamplight,
Megaton, Rivet City security, Dukov, Tenpenny Tower). 27 test "more than 1",
so a yes/no test (FO4's GetCrime, used 0 times in Fallout4.esm) can't stand in.
- **What FO3 counts.** Major crimes are assault and murder; minor ones are
  trespass and theft (GECK wiki, Crime). On an NPC the count is the sum over
  its factions of the crimes against each (FalloutNV.exe `FUN_008b7f00`
  loops the actor's factions; FO3's exe not checked).
- **Built.** Each crime-tracking faction gets two long globals
  (`FNV_StandingsMajorCrimes<faction>`, `...Minor...`, keyed on the FO3
  faction), listed in `CrimeFactions`' order (`MajorCounts`,
  `MinorCounts`). `F3NV_FalloutStandings.CountCrime` adds one against each
  crime-tracking faction of the victim: a reported murder of a person (kill
  event crime status), an assault the event calls a crime that turned a
  faction hostile ([crime faction](#crime-faction); a Minor Crime weapon's
  is minor) (a new ASSU event quest on
  Fallout4.esm's `AssualtActorEvent` 00245FCF), and a reported theft,
  pickpocketing or trespass (ADCR; against its faction when no victim).
  `Refresh` then sets every NPC within 8192 units of the player
  (`ActorTypeNPC`) to the sums over its factions in the helper actor values
  `MajorCrimes` (0x827) and `MinorCrimes` (0x828); it runs again on each
  change of location (the player alias), so NPCs met later read their sums
  too. A line's test is `GetValue` of that value on the subject
  (`say_topics.HELPER_AV_TESTS`, as GetTalkedToPC). Most speakers are in
  two or three crime-tracking factions (Harkness, Moriarty, the Lamplight
  kids), which is why the sum lives on the actor and not in per-faction
  line tests. 38 of the lines are HELLO barks, which run no script, so the
  value must be in place before they play.
- **Open.** Minor crimes come only through ADCR, which may never fire (see
  [standings](#standings): no crime gold). Fallout4.esm has no Trespass or
  Pickpocket event node to hear them otherwise. An NPC that comes within
  range without a change of location keeps its last sums until the next
  crime or location change.

<a id="disposition"></a>**Disposition (built 2026-11-26, not played).**
FO4 has no disposition, so 30 FO3 lines were left out: GetDisposition (22:
Moriarty, Jenny Stahl, Moira, MacCready, Scribe Rothchild and the generic
greetings against the `GenericFriendlyDisposition` global) and
HasFriendDisposition (8: Lucas Simms, Roy Phillips, Bessie Lynn, Michael
Masters). Every one runs on the speaker toward the player or the line's other
party (parameter 0). FO3's scripts call `ModDisposition player <n>` 40 times
(39 in line results, 1 in a quest; 32 are -5); FNV calls it never.
- **What FO3 does.** Disposition runs 0 to 100. Each NPC keeps its
  adjustments toward the player (FalloutNV.exe `FUN_0087fb40`), held so the
  total stays within 0 to 100. The base comes from three game settings,
  `fDispActorCharBase` (-30), `fDispActorCharMult` (10) and
  `fDispTargetCharMult` (10), read here as base + mult × the NPC's Charisma +
  mult × the player's Charisma. That formula is inferred from the setting
  names, not read from the exe.
- **Built.** Two helper actor values, `Disposition` (0x829) and
  `DispositionMod` (0x82A). A GetDisposition test toward the player or
  parameter 0 is `GetValue Disposition` on the speaker
  (`say_topics.HELPER_AV_TESTS`); toward another NPC it stays out.
  HasFriendDisposition `== 1` becomes `Disposition >=` the authored
  `GenericFriendlyDisposition` global (0004E613, 30 in FO3 and FNV), `== 0`
  `<` it (`say_topics._as_disposition`); a plugin without that global keeps
  the line out. `ModDisposition player <n>` on Fallout 4 becomes
  `TES4Standings.ModDisposition(<actor>, <n>)`, a property filled with the
  standings quest (`standings.quest_id`). `F3NV_FalloutStandings` holds the
  three settings from the plugin's GMSTs (`DISPOSITION_SETTINGS`) and keeps
  the adjustment in `DispositionMod`, then sets `Disposition`. Its `Refresh`
  sets `Disposition` on the NPCs near the player on each change of location,
  each load and each crime. Each converted NPC's PRPS carries its authored
  `DATA.Charisma` (from its stats template) as FO4's Charisma
  (`npc_skills.with_charisma`), so the base reads FO3's value.
- **Open.** The base formula and HasFriendDisposition's cutoff are
  unconfirmed. An NPC that comes within range without a change of location or
  a load reads `Disposition` 0 until the next refresh, so its friendly lines
  stay quiet. A GetDisposition on a line between two NPCs reads the speaker's
  disposition toward the player.

<a id="disguises"></a>**Disguises and faction armor (built 2026-10-22, not yet
played).** FNV's disguises are content, not engine code, and convert as
such ([drift](fo4_drift.md#candidates)):
- **FNV's mechanism.** Each faction outfit (the five `FactionGearNV*` form
  lists: NCR, Legion, Brotherhood, Great Khans, Powder Gangers; the White
  Glove set) carries an object script (`NCRFactionOutfitWarningScript`...)
  whose `OnEquip Player` saves the five reputations into
  `DisguiseFactionPulseQuest`, zeroes them, starts that quest and allies
  `PlayerFaction` with the outfit's armor faction (`ArmorNCRFactionNV`,
  which 860 NPC_ carry), and puts the player in its enemy twin
  (`ArmorNCRFactionNVEnemy`, the Legion's foe); `OnUnequip` undoes it and
  adds the saved reputations back. The quest's script (delay 1 s) casts
  `DisguiseFactionPulseActorEffect` on the player: a Touch spell of area
  25 and 5 s whose script effect (`DisguiseFactionPulseScript`) takes a
  sniffer (`VNCRSnifferFaction`...) out of the armor faction while it is
  near, and puts it back when the effect ends. Companions drop faction
  armor given to them (`OnAdd` + `DropMe`).
- **What was missing.** The scripts converted already (FO4's
  `OnEquipped`/`OnUnequipped`, reputation through `TES4_Reputation`,
  `SetAlly`/`SetEnemy` with FNV's friend and neutral flags, `GetEquipped`
  of a form list as `IsEquipped`). Three things kept them from running:
  - *Weapons and armor dropped their script.* A copy drops its FO4
    template's VMAD and now carries FNV's own instead
    (`Equipment._script`), filled like any object's (attach.py).
  - *The quest stayed out.* Quest scope saw only placed bases and actors,
    and outfits are carried. It now also reads the scripts of the items the
    build's placed actors and containers hold: inventories, leveled entries
    and inventory templates (TPLT when the Use Inventory flag is set), at
    any depth (`QuestScope._held`).
  - *The pulse spell was never made.* `spike/script_effects.py` converts a
    spell a script names (a Spell property) when every effect is a script
    effect (MGEF DATA.AssocItem is a SCPT), unconditioned, whose script
    converted: an FO4 Script-archetype effect carrying the converted
    `ActiveMagicEffect` script, on the DATA of Fallout4.esm's
    `BloodyMessNearbyEffect` (Script) with FNV's flags mapped bit by
    bit; the spell keeps FNV's FormID, type, magnitude, area and duration,
    fire and forget (an ability: constant), delivered at the effect's
    range, except a spell FNV casts on its caster ([cast on
    self](#cast-on-self)). FalloutNV.esm has 86 script effects; 47 spells are all script
    effects with no conditions (11 of them abilities). A spell with another effect or a condition
    is left out, counted.
  - *`DropMe`* converts to `ObjectReference.Drop()` (FO4's and Skyrim's),
    where it was a TODO.
- **Region build (Goodsprings to Primm).** Against the deployed plugin:
  32 records added (`DisguiseFactionPulseQuest`, the pulse spell and its
  effect, 20 messages, `FactionGearNVBrotherhood` and the 4 armor pieces
  it lists), none removed, no FormID moved or reused. 30 armor and 3
  weapons gained FNV's script (the outfits; `WeapNVDetonator`,
  `WeapNVBoxingTape`, `VFSWeapLaserRifleVanGraff`); one VMS23 line's
  `DisguiseFactionPulseQuest` property is now filled. 16 spells scripts
  name are left out (not all script effects). Converted scripts: only the
  6 outfit scripts changed (`DropMe`). FO4Edit: 0 errors.
- **Who it affects there.** The armor factions' members, as in FNV: the
  generic Powder Gangers (`PowderGangerGun*` templates; the leveled pair
  at cell -11,-7, `VES04FactReactPowderGanger01`-`03` at -11,-16) and
  Primm's NCR. Joe Cobb's Goodsprings gang (`GoodspringsPowderGangFaction`)
  and Primm's convicts are not members, so an outfit does not calm them.
- **To check in play.** `Actor.IsEquipped` taking a form list (Skyrim's wiki says it
  does; FO4's is silent).

<a id="cast-on-self"></a>**Cast on self (D34).** FNV's
`DisguiseFactionQuestScript` casts the pulse with `Player.CIOS
DisguiseFactionPulseActorEffect`. The GECK wiki (`CastImmediateOnSelf`):
"This function only works with self targeted spells (i.e. the 'Self'
selection is available under 'Range' for each spell effect)". FNV applies
such a spell as Self, its area around the caster, whatever range the effect
names.

- **Measured in FO4 1.11.240** (`touch_vs_self` in
  `tests/story/zz_nv_society/02_disguise.f4test`; `player.cast <spell>
  player Instant`, the path of Papyrus `Spell.Cast(player, player)`; an NPC
  69 units away): Self + area spells reached him (`crYaoGuaiRoarFearSpell`
  area 40, `DetectLifeSpell`); Touch + area spells never did (our pulse,
  vanilla `BloodyMessNearbySpell`). FO4 drops a Touch spell's area when the
  caster is its own target.
- **The rule** (`ScriptEffects._cast_on_self`): a spell is cast on self
  when a Touch effect has an area, every Touch effect's MGEF allows Self
  (FNV DATA flag 0x10), and every cast of it in any script text
  (`export_index.script_texts`: SCPT, INFO and stage results, package,
  terminal item and perk entry scripts, comments stripped) is `CIOS` /
  `CastImmediateOnSelf`. A spell also cast with `Cast` stays Touch.
- **Self alone reaches nobody.** Delivered Self with area 25, the built
  pulse landed on no NPC at 69-450 units. In Fallout4.esm every area effect
  on a Self spell (32) reaches others through a cloak (archetype 35) or an
  explosion, none through its area. So such a spell becomes a cloak
  (`ScriptEffects._cloak`, built on `DetectLifeSpell`, whose inner spell
  reached the NPC at 69 units): the spell keeps its id, fire and forget,
  Self, one cloak effect (`DetectLifeChem`'s DATA, area and magnitude the
  widest FNV area, the longest duration, at least 1 s) whose inner spell
  (concentration, aimed, `DetectLifeCloakChemSpell`'s flags) carries the
  converted effects with no area. The two new records are hashed at
  `FNV cloak` (`<spell EditorID> effect` / `spell`); each script effect
  keeps its id through `legacy` (its Touch key, then the Self key).
- **What it changes.** FalloutNV.esm, 4 spells (each DLC sees the same 4
  through its master, none of its own): `DisguiseFactionPulseActorEffect`
  (area 25; its one `Cast` is in a comment), `VEvaluatePackagePulseSpell`
  (area 1024, `player.cios` at 14 VHD/BMTabitha sites: `evp` on the actors
  around the player), `LegateKnockdownSpell2` (area 10, `CIOS` in
  `VLegateScript`: Lanius knocks back those near him; the effect skips
  him) and `LegionExplorerAura` (area 50, `LegionDude.CIOS` in
  `LegionExplorerAuraToken`). Left Touch: Honest Hearts'
  `NVDLC02DarkDaturaAttackSpell` (`CastImmediateOnSelf`, area 5) because
  its effect allows only Touch (flags 0x20); Zeta's `DLC05CryoParalyzeLONG`
  is no script effect (area 0). Fallout3.esm and its DLC: none.

<a id="hit-events"></a>**Hit events (built 2026-11-30, not played).**
F3NV.dll (`fo4_runtime/fo4_condition/hits.cpp`) listens to two of the game's
own event dispatchers through the game's AddSink wrappers. Fallout4.exe
1.11.240 (the Address Library ID and the 1.11.221 address beside each):

| What | 1.11.240 | ID | 1.11.221 |
|---|---|---|---|
| TESHitEvent dispatcher | 0x533FA0 | 2201886 | 0x533C80 |
| TESHitEvent AddSink | 0x52CF20 | 2201635 | 0x52CC00 |
| TESLimbCrippleEvent dispatcher | 0x531FF0 | 2201847 | 0x531CD0 |
| TESLimbCrippleEvent AddSink | 0x52F150 | 2201756 | 0x52EE30 |
| actor's body part data | 0xC59190 | 2229571 | |
| body part by index | 0x617B40 | 2206215 | |

How each was checked: the callers of both AddSinks pass objects whose RTTI
names a sink of that event (`HUDDirectionalHitIndicatorDataModel`, vtable
0x252F568; `GameScript::BasicEventHandler`, vtable 0x25DA460, handler
0x1190370), and the same pair (AddSink calling dispatcher) stands at the
1.11.221 addresses the library gives. Only 1.11.240 is used; the others are
for a port.

The hit event (sent 0xCD2E3A -> 0x52D0B0) carries the resisted HitData:
weapon +0x58, V.A.T.S. command +0x78, health damage +0x90, flags +0xC4
(0x8 critical, 0x6000 predicted: skipped), body part +0xD0. The part's
condition actor value is at BGSBodyPart +0x100 (0x9924D3). The cripple event
(0xCCB597, 0x9924DA -> 0x52F1B0) names the actor and the limb's actor value;
it is the player's when it comes on the hit's thread within 100 ms of the
player's hit on that actor. A knockdown is a hit whose victim's knock state
(actor +0x130, bits 0x1E00000, 0x59F2C1) is set when Papyrus next asks,
within 1.5 seconds. `F3NV_Hits.Take(queue)` hands over what came since,
added up by kind, victim, weapon and limb: 0 the player's
([challenges](#challenges-hits), [Miss Fortune](#miss-fortune)), 1 the
followers' ([barks](#companion-barks)). Without the DLL the native is
unbound: the call logs an error each second and nothing counts.

<a id="challenges"></a>**Challenges (built 2026-10-23; completions popped up in play 2026-11-29).**
`spike/challenges.py`, `F3NV_Challenges`, `F3NV_ChallengesPlayer`. FNV's
engine counts its 105 challenges (CHAL) itself; on FO4 a start-game quest
does, and they show on a CHALLENGES tab on STAT after KARMA
([tabs](fo4_pipboy_tabs.md#data)). Every plugin's challenges are its own
(2026-11-02, [why](fo4_condition.md#sources)): `F3NV_ChallengeSource` holds
one plugin's rows and does their counting, on the game's quest and on a DLC's
`FNV_Challenges_<plugin>`. As it starts it adds itself to
`FNV_ChallengeSources`. `F3NV_Challenges` tracks the stats and hands each
event to every source. A row's stat group is its index in `STAT_GROUPS`, one
fixed table, so every plugin numbers alike. A DLC's source also adds its
rows and state globals to the game's tab lists (`FNV_ChallengesRows`,
`FNV_ChallengesStates`) as it starts, so every challenge shows on the one
CHALLENGES tab, as in FNV. The F3NV DLL's `SetTab` reads a list's
script-added entries after its authored ones (`pages.cpp` `ListIds`: F4SE's
`BGSListForm::tempForms`); with no DLC the game's tab is as before.
- **The record.** DATA is type, threshold, flags (start disabled,
  recurring, show zero progress), interval (a progress message every
  so many), then two u16 and a u32 whose meaning depends on the type; SNAM
  and XNAM are form links, also by type
  ([export](../commentary/fo3fnv_export_records.md#challenges)). Read from
  the 105 records and their descriptions:
  - kill (types 0-2): Value2 a weapon skill (actor value: 34 Energy
    Weapons, 35 Explosives, 38 Melee, 41 Guns), Value3 a weapon type (FNV
    animation type + 1: 1 hand-to-hand, 4 one-hand pistol, 6 rifle,
    14 thrown), XNAM a weapon list; type 2's Value2 a creature type + 1;
    type 1's SNAM the actor, type 0's (GRA) a list of actors;
  - hit (3): Value1 a body part (0 any, 1 head, 2 torso, 4 right arm),
    Value2 the kind (0 damage, 1 critical, 2 knockdown, 3 cripple), Value3
    and XNAM the weapon;
  - damage (8): as hit, Value2 the skill; discover (4): SNAM a map marker
    or XNAM a list of them; use (5, 9): SNAM an item or a list;
  - misc stat (11): Value1 an index into the engine's 43 stats
    (FalloutNV.exe's table, `FNV_STATS`).
- **Census (FalloutNV.esm).** 41 misc stat, 18 damage, 16 kill with a
  weapon, 16 hit, 5 kill a creature type, 5 discover, 3 use an item, 1 use
  from a list. 39 are recurring, 35 start disabled (unlocked by another's
  reward), 35 show at zero progress. 99 name a reward script (58
  scripts), all effect scripts: `RewardXP`, `AddPerk` of a
  challenge perk with `ShowMessage`, `UnlockChallenge`,
  `RemoveRecurringFromChallenge` (when the perk's last rank is reached),
  `AddAchievement` (dropped).
- **Counting.** 61 are kept (26 recurring, 19 start disabled), each
  counted by one event:
  - *kills* (24: 16 with a weapon, 5 of a creature type, 3 any kill):
    `OnKill` on the player's alias. The weapon is the player's equipped
    one (`UnarmedHuman` when none), checked against a form list of the
    build's weapons of that skill, type and list (FNV's WEAP `DNAM.Skill`
    and animation type); the victim's base (or leveled base) against the
    creatures the build made of that type (CREA `DATA.CreatureType`,
    a Use Traits template's).
  - *FO4 tracked stats* (26): `RegisterForTrackedStatsEvent` on each,
    re-registered one above its value, the rise added. 20 FNV stats have an
    FO4 stat of the same name; Books Read is Skill Books Read, Weapon
    Modifications Weapons Improved, Items Crafted Chems Crafted plus Food
    Cooked. FNV's 5 critical-hit challenges count Critical Strikes with
    the weapon check.
  - *uses* (4): `OnItemEquipped` of a potion in the build's items for
    SNAM; <a id="challenges-markers"></a>*discoveries* (5): on each
    Locations Discovered rise, a marker the player can fast travel to. Two
    DLC challenges name a list (XNAM: Old World Blues' MT Space 35 markers,
    Lonesome Road's Ends of the Earth 25): the row's `Items` holds the
    markers and its progress is how many the player can travel to (#1032;
    not played). FO4 keeps a marker in a form list itself
    (`HC_FastTravelAllowedList`). *Tough Guy*: `OnCripple` on the
    player; *Up to the Challenge*: each completion.
- **State.** Progress is an actor value on the player (the CHAL's FormID:
  the tab's row, FNV's name, description and "Goal: n"). A global per
  challenge (`FNV_<EditorID>`, the tab's shown global) holds -2/-1 while
  locked (hidden/shown once unlocked), 0 counting but hidden (FNV hides a
  challenge with no progress unless Show Zero Progress), 1 shown, 2 no
  longer recurring, 3 and 4 the same once completed. A non-recurring
  challenge stops at its threshold; a recurring one completes at each
  multiple. A threshold of 0 (Find Vault 34) counts as 1: FNV's engine
  completes it at the first count.
- **Rewards.** The SCRI script, converted, runs as a fire-and-forget self
  spell cast on the player (`ScriptEffects.script_spell`, one per script:
  39 for the 56 kept challenges naming one), then the
  notification "Challenge Completed: <name>" (FNV's `sChallengeComplete`)
  and "Challenge Progress: <name> n/goal" when progress lands exactly on a
  multiple of the interval (100 when it is 0), as FNV: a crossing between
  multiples shows nothing, so damage challenges rarely report. The converted
  scripts' `UnlockChallenge` (38 calls), `RemoveRecurringFromChallenge` (5)
  and `GetChallengeCompleted` (20, all in 5 rewards guarding a commented-out
  achievement) call `F3NV_Challenges.Unlock` / `StopRecurring` /
  `Completed` on the state global (a
  property named for the challenge); a left-out challenge's property stays
  empty and the call does nothing.
- <a id="challenges-games"></a>**Casino and Caravan games (built
  2026-11-23, not played):** the 6 challenges on FNV's five game stats
  (`GAME_STATS`: Blackjack, Roulette and Slots Games Played, Caravan Games
  Won and Lost) are kept. FO4 tracks no such stat, so each has a stat group
  of its own, handed to `F3NV_Challenges` as `GameStats`/`GameGroups`
  rather than `StatNames` (no tracked-stats registration). `F3NV_Casino`
  calls `CountGame` after every round the menu reports (`OnMenuRound`:
  one blackjack hand, roulette spin or slots spin) and after every Caravan
  game (`OnCaravanResult`). That a round is one of FNV's "games" is
  assumed, not traced in FalloutNV.exe. FalloutNV.esm: 67 of 105 counted.
- <a id="challenges-left-out"></a>**Left out (2):** Disintegrations and
  Dismembered Limbs, misc stats with no FO4 event found. They have no row.
  A use or discovery whose item or marker is outside the build cannot
  progress. Until 2026-11-30 38 were left out (67 counted); the 18 damage,
  11 more hit and 7 total challenges below close 36 of them: 103 of 105.
  The DLCs' own also gain: GunRunnersArsenal.esm's export (master's
  included) counts 124 of 126.
- <a id="challenges-hits"></a>**Damage and hits (built 2026-11-30, not
  played).** F3NV.dll hands over the player's hits
  ([hit events](#hit-events)) and `F3NV_Challenges` takes them each second
  (a real-time timer, so a save from before it starts one on load of its
  next event). Five events: 6 damage (18 challenges, the amount), 7 hits
  (3), 8 criticals (5; they no longer read FO4's Critical Strikes),
  9 knockdowns (1), 10 limbs crippled (7). The weapon is
  the hit's own, so the filter is exact; a hit without one takes the weapons
  of the explosion that caught the victim, else the fists. `Limbs` holds
  the body part (8 challenges) as FO4's limb condition actor value: FNV part
  1 head Perception, 2 torso Endurance, 3-4 arms LeftAttack/RightAttack,
  5-6 legs LeftMobility/RightMobility. A hit on a follower or the dead
  counts nothing. FalloutNV.esm's hit and damage challenges name no victim;
  GRA's *Even a God-King Can Bleed* does (SNAM Caesar), see
  [DLC filters](#challenges-dlc-filters).
- <a id="challenges-scripted"></a>**Scripted challenges (built 2026-12-04,
  not played).** Type 13 has no engine event: only a script's
  `IncrementScriptedChallenge <CHAL>` counts it, by 1. The DLCs hold 50 (Dead
  Money 14, Honest Hearts 7, Old World Blues 20, Lonesome Road 9; none in
  FalloutNV.esm), and their scripts name each of the 50. They are kept as
  event 15 (`SCRIPTED`, past every F3NV_Hits kind), which no event hands, so
  only the command counts them. The command converts to
  `TES4Challenges.Scripted(<state global>)`: `TES4Challenges` is a
  property filled with the game's counting quest (`HUB_PROPERTY`, the
  master's from a DLC), and `Scripted` asks every registered plugin's
  challenges for the one with that state global (`AddScripted`), which counts
  it as any other (locked, threshold, recurring, reward).
- <a id="challenges-dlc-filters"></a>**GRA's victim and weapon filters
  (built 2026-12-04, not played).** SNAM names the victim of a kill-list,
  kill-one-actor, hit or damage challenge: one actor or a list of them
  (GRA's lists hold only NPC and creature bases). The victim filter takes
  the actor bases the build made for it; 10 GRA challenges gain one (the 9
  kill-list ones and the Caesar hit). The weapon filter (Value3 a weapon
  type, XNAM a list) now applies to every kill type, not only kill-list:
  8 GRA challenges gain one (5 kills of a creature type with a list, 2 kills
  of one actor with a list, *Sic Semper Tyrannis* with a weapon type).
  Value2 is a weapon skill only for kill-list and damage; a creature-type
  kill's Value2 is the creature type.
  **Victims a master built (fixed 2026-12-08, not built).** The 2026-12-07
  build left 6 of GRA's 21 victim lists empty (*A Slave Obeys*, *Dyin' Ain't
  Much of a Living*, *Sic Semper Tyrannis*, *Overkill*, *The Same Could Be
  Said*, *Vault 13's Revenge*). Their actors, and every creature of a type,
  are FalloutNV.esm's, and the filter looked only at the bases GRA's own build
  made. An empty list never matches, so those challenges could never count.
  `Npcs.built` now gives the base this build made, else the one a built
  master's ledger keeps (NPC key at `MADE_SITE`, creature key at the creature
  site), and makes nothing new. A creature-type list takes every creature of
  that type the export holds, masters' included. Against FalloutNV.esm's
  ledger (WastelandNV-scoped build), the six lists resolve as follows: 10 of
  10, 1 of 1, 1 of 1, 328 of 619, 37 of 73 and 69 of 112. A creature-type
  list in the master's own build now also takes template creatures (their
  own NPC_ bases), which only the creature stand-ins' map had missed.
- <a id="challenges-totals"></a>**Totals our scripts count (built
  2026-11-30, not played).** `challenge_totals.py`; each is a game-side stat
  (`TOTALS`), appended after the older groups so their numbers stay, counted
  through `CountGame`:
  - *Barter Amount Traded*: the caps that change hands while the barter menu
    is open, either way (FNV counts |net caps| per deal,
    bartermenu.cpp:3206; FO4 moves a deal's net caps once, assumed).
  - *Health From Stimpaks / Food* (112 consumables in FalloutNV.esm, 107
    food): FNV counts min(magnitude x duration, missing health) by the
    item's medicine or food flag (valuemodifiereffect.cpp 0x82C490). Ours is
    the item's authored amount outside or in Hardcore, up to the health
    missing at use or at the last second's check, since an instant heal has
    landed by the event. An instant effect (duration 0, the stimpak outside
    Hardcore) counts its magnitude; the decompiled code as it reads would
    skip it. Perk and Medicine scaling are not applied.
  - *Speech Failures* and *Speech Successes* follow FNV's own rule
    (FalloutNV.exe `dialogmenu.cpp:139–183`; [checks](../reference/fallout_dialogue_checks.md#the-tag-both-games)):
    an answer line with a KNAM tag and a GetActorValue condition carries
    `F3NV_SpeechCheck`, which counts a Speech Failure when the player's
    value is below the condition's int value and a Speech Success otherwise,
    for every skill, SPECIAL or perk check (990 FNV lines, 37 FO3). A won
    Speech challenge counts a Success, and a failure line's copy
    `F3NV_SpeechFailed` a Failure ([speech challenges](#speech-challenges)).
    Successes go to FO4's own "Speech Successes" stat (`Game.IncrementStat`).
  - *Items Repaired*: each Pip-Boy or hotkey repair that worked
    (`F3NV_ConditionPlayer`). A vendor's repairs do not count, as FNV's
    "yourself" says.
  - *Miss Fortunate Occurrences*: each [Miss Fortune](#miss-fortune).
  - *Doctor Bags Used* is a use of `NVDoctorBag`.
- <a id="speech-challenges"></a>**FO3 Speech challenges roll and can fail
  (D31, 2026-12-08, not built).** `speech_checks.py`,
  `conversation.with_failures`. A challenge line (INFO DATA flag 0x80,
  difficulty DNAM) used to always succeed, and FO3's 187
  SpeechChallengeFailure lines were never said. The roll is the Skyrim
  path's ([chance](../commentary/record_convert_dialogue.md#fallout-speech-chance)),
  shared through `speech_chance_falloutnv.py` (`failure_plan`, `answers`):
  - the Hub holds each challenge line that a failure line answers, marked
    `ROLLS`, followed by a copy of each answering failure line in FO3's
    source order, keyed `<failure> via <challenge>`: a line of the
    challenge's topic and prompt that passes on the challenge's
    conditions, then its own. The answer topic plays the first that passes,
    as FO3 says the first valid failure line;
  - the challenge line gains `GetValue Speech >= TES4SpeechNeed<level>` on
    the player; each copy `GetValue Speech < TES4SpeechNeed<level>`;
  - <a id="speech-roll"></a>**the roll** is the standings quest's
    (`F3NV_FalloutStandings.RollSpeech`), made as a talk with the player opens
    (`F3NV_State.TalkOpens`, asked by `TES4Polyfill.OpenConversation`) and after
    each challenge or failure line (its End fragment). It rolls 0 to 99 once and
    solves [FO3's chance](../reference/fallout_dialogue_checks.md#disposition) for
    Speech with that speaker's live disposition, so each level's global
    (`attach.speech_need`) holds the Speech this roll needs. A disposition change
    of that speaker during the talk sets them again. The settings are the game's
    own GMSTs, a mod's included, on the quest's properties;
  - <a id="speech-percent"></a>**the percent.** The same call sets a second global
    per level, `TES4SpeechChance<level>`, to the chance itself. The links file's
    check row of the line names it, and the menu shows `[Speech, 40%]`; it starts
    at -1, which shows `[Speech]`;
  - <a id="speech-outcome"></a>**the result words.** A challenge's first response
    starts with the game's `sSpeechChallengeSuccess` and a failure copy's with
    `sSpeechChallengeFailure` (`speech_checks.outcomes`; the exe's `[SUCCESS]` and
    `[FAILED]` when no plugin sets them);
  - saying a copy counts a Speech Failure, lowers the speaker's disposition
    toward the player by FO3's penalty
    ([failure penalty](../reference/fallout_dialogue_checks.md#failure-penalty))
    and, for a Say Once challenge (216 of 249), marks the challenge said, so
    it leaves the list as in FO3; a copy of a Say Once challenge also needs
    the challenge unsaid;
  - a copy with no Follow Ups, Choices or Goodbye goes back to the menu that
    offered the challenge, not the topic list
    ([after a loss](../reference/fallout_dialogue_checks.md#ours-after-the-roll));
  - saying a won challenge gives its level's XP (`iXPRewardSpeechChallenge*`:
    Fallout3.esm's Very Easy 5, the exe's 10 / 20 / 30 / 50) and a Speech
    Success (`F3NV_SpeechCheck`).

  Fallout3.esm: 249 challenges, all answered, 1,580 copies (162 challenges
  get 4, four get 114). FalloutNV.esm's 3 have no
  answering failure line and still always succeed; they show `[SUCCESS]` and
  no percent. A Say Once a Day challenge (10) leaves the list for the day,
  won or lost ([say once a day](#say-once-a-day)). One difference left: FO3
  rolls as the option is chosen, ours before the menu lists it, so two
  challenges in one list share a roll; each one's chance is the same.
- <a id="miss-fortune"></a>**Miss Fortune (built 2026-11-30, not played).**
  With the perk, the first V.A.T.S. hit of a playback (more than 4 seconds
  after the last V.A.T.S. hit) rolls FNV's `fVATSFortuneOdds` (0.1) and
  casts `MissFortuneGunSpell`'s conversion on the target. FNV rolls on the
  queue's last action and shows her; here she does not appear.
- <a id="challenges-explosives"></a>**Explosive kills (built 2026-11-25, not
  played).** A kill counts the weapon held, and a thrown grenade or a placed
  mine leaves the gun in hand, so explosive kills counted only while an
  explosive was equipped. A kill check through `IsKillerObject` (a spell cast
  on the corpse) was built 2026-11-08 and removed the same day: it crashed the
  game on a dynamite kill. Fallout4.exe 1.11.240 `GetKillerObject`
  (0x5A36D0) reads the dead actor's killer data at +0x38 without a null check
  (0x5A372A), and an explosion kill leaves none; no condition placed before
  it can see that, and no vanilla record uses the function. Do not use
  `IsKillerObject`. Instead, every explosion copy that an FNV weapon's
  projectile sets off (WEAP `DNAM.Projectile` → PROJ `DATA.Explosion`, masters'
  weapons too) carries an object effect, as 24 Fallout4.esm explosions do
  (`explosive_kills.py`). Its pairs are the stand-in's own enchantment (its
  ENIT kept) or FNV's converted one, plus a 1-second script effect flagged No
  Death Dispel (bit 28), so it still starts on an actor the blast killed.
  Its script, `F3NV_ExplosiveHit`, hands `F3NV_Challenges.Blasted` the actor
  and a form list of the weapons setting that explosion off, unless another
  actor is the caster. `Killed` (the player alias's `OnKill`) credits a kill
  within 3 seconds of a blast to that list, waiting 0.3 s for the effect if it
  has not arrived; `F3NV_ChallengeSource.Holds` matches a challenge whose
  weapons hold any of them. The lists are written last, by `Challenges.write`,
  from the weapons the build made. To check in game: whether the caster of an
  explosion's effect is the thrower, and that a frag grenade kill counts for
  Explosives with a gun drawn.

<a id="globals"></a>**Globals (step 2, built 2026-10-12).** Only dialogue
unlocks, objective mirrors, helper globals and the engine globals were
made, so a script property naming one of FNV's own globals read None, and
every condition comparing against a global (the use-global flag, the
global's FormID in the value) dropped its line.
- `spike/globals.py` writes all 218 FNV globals on FNV's FormIDs with
  type, value and the Constant flag (`0x40` in both games). The six
  both games define (GameHour, GameDaysPassed, GameDay, GameMonth,
  GameYear, TimeScale) stay Fallout4.esm's.
- They join the shared `form_map`, so GetGlobalValue resolves; a
  property of type GlobalVariable takes the FNV global of its name.
- `conditions.fo4_value` keeps the use-global flag and maps the
  global's FormID through `form_map`, for both condition converters
  (say_topics' and conditions.convert); a global with no conversion
  still drops the line.

<a id="factions"></a>**Factions (step 2, built 2026-10-12).** `spike/factions.py`
writes all 682 FNV factions on FNV's FormIDs, read from FalloutNV.esm (the
export keeps rank numbers but not their titles).
- Relations (XNAM: faction, modifier, combat reaction) and ranks (RNAM,
  MNAM, FNAM) have the same layout in both games. A relation names a
  converted faction; one naming a race is dropped. INAM (insignia) is
  unused in FO4.
- DATA: FNV's two flag bytes become FO4's u32: hidden (`0x1`), special
  combat (`0x2`), track crime (`0x40`). Evil (karma) and Allow Sell
  have no FO4 bit; vendors get their own factions ([vendors](#vendors)).
- FO4 requires crime values (CRVA) and vendor values (VENV). Vanilla's 699
  factions: 556 use "arrest, attack on sight, no gold", while
  crime-tracking ones mostly use "attack on sight, no arrest" (123), and
  443 have empty vendor values. The converted factions take those.
- Can Be Owner (`0x8000`, on 270 vanilla factions) is set on each faction
  FNV names as an owner (XOWN on 4,505 references and 158 cells), so
  ownership can follow.
- Factions join `form_map`, so GetInFaction and faction parameters
  resolve.

<a id="crime-faction"></a>**Crime faction (in code 2026-12-09, not built or
played).** Fallout4.exe charges a crime to one faction: the victim's crime
faction (NPC_ `CRIF`, kept only while the victim is a member), else the
stolen item's owner's; Track Crime is never read. With none, an assault is
no crime: only the victim fights, and the ASSU event reports no crime, so
the major crime count never ran either
([crime](../reference/fallout_crime_and_aggression.md#fallout-4)).
FO3/FNV keep no crime faction; a major crime (assault, murder) reaches every
Track Crime faction of the victim.
- **CRIF** (`factions.crime_faction`, written by `npcs.with_factions` before
  `FTST`/`QNAM` as xEdit orders it; a body's own is dropped): of the Track
  Crime factions the actor is a member of (rank 0 or more), the first listed
  with a reputation (FNV's WMI1: the faction FNV charges the crime's infamy
  to), else the first listed. The reputation preference is a tie-break, not
  a source rule; it keeps the disguise factions (`ArmorNCRFactionNV`, no
  reputation, listed first on 125 NPCs), which a sniffer leaves while the
  disguise pulse touches it, from being the one faction FO4 charges. NPCs
  and creatures alike, the template's factions when FNV takes them from one.
- **Which Track Crime factions turn hostile** follows the exes
  ([which factions](../reference/fallout_crime_and_aggression.md#faction-enmity)),
  not the GECK. Each set goes through `TES4_FalloutCrime.TES4SetEnemy`, kept in
  `TES4PlayerEnemyFactions` so GetPCEnemyOfFaction reads it.
  - **Murder** (`F3NV_FalloutStandings.NoteKill`): the player or a teammate
    kills a person (`ActorTypeNPC`). Every crime-tracking faction of the
    victim turns hostile, seen or not (`TES4VictimFactions`). The major
    count and the major infamy come only when the kill event reports it
    (crime status 2).
  - **Assault** (`Assault`, from the ASSU event when it reports a crime, and
    for a creature's death): a crime-tracking faction of the victim turns
    hostile when the victim, or a witness in that faction, detects the
    player (`TES4AssaultFactions`). A witness is a live, loaded actor within
    8192 units of the player that detects the player (`TES4Witnesses`: one
    `FindAllReferencesWithKeyword` sweep over the four ActorType keywords).
    It is a major crime only when a faction was flagged. A creature's owning
    faction is flagged the same way when it tracks crime; an NPC owner is
    not read.
  - **Minor Crime weapon** (FO3/FNV WEAP DNAM Flags2 0x10: FNV
    `MisterGutsyPlasma1HP`; FO3 `WeapMesmetron`, `MisterGutsyPlasma1HP`,
    `FollowerRL3Plasma1HP`): the weapon copy carries the keyword
    `FNV_MinorCrime` (`type_tests.weapon_names`). An assault while the
    player holds such a weapon is a minor crime, and no faction turns
    hostile.
  - **`SendAssaultAlarm`** (`TES4AssaultAlarm`; the row passes
    `TES4TrackCrimeFactions`, which the build fills with the standings
    quest's `CrimeFactions` list, and `TES4PlayerEnemyFactions`). The
    victim is chosen this way:
    - with no arguments, the caller;
    - a named actor other than the player, with the faction ignored;
    - with `Player` and a faction, the caller if it is a member that
      detects the player, else the first witness in the faction, else no
      one.
    The chosen victim raises FO4's alarm, and the assault rule flags its
    Track Crime factions. The named faction is never flagged by itself.
    Census: FNV 92 call sites and FO3 12. Of these, 80 name `Player` and a
    faction, 21 a victim, and 3 nothing. 22 of FNV's name a faction that
    does not track crime: 21 disguise sniffer factions
    (`VNCRSnifferFaction` and others) and `VTopsBennysGoonFaction`. Those
    used to flag only that faction; now the caller's own crime factions
    (`NCRFactionNV` for an NCR sniffer) turn hostile, as in FNV.
    On FO4 the row calls `F3NV_FalloutStandings.AssaultAlarm`, which picks
    the victim through `TES4AlarmVictim`, raises the alarm and records the
    crime as an assault does.
  - Theft, pickpocketing and trespass turn no faction hostile.
- <a id="crime-cooldown"></a>**How long it lasts** (D5,
  [how long](../reference/fallout_crime_and_aggression.md#how-long)). FNV/FO3
  keep each crime until iCoolDownTimerSetting 3 calendar days pass or all its
  people (victim and caring witnesses) are dead, then clear the factions it
  named; a script's `SetPCEnemyofFaction` lasts. FO4 clears every enemy flag
  after 24 h. Ours:
  - GMSTs (`combat_feel.CARRIED`, `HOURS_CARRIED`):
    iAINumberDaysToStayAngryforCrime 3, iCrimeEnemyCoolDownTimer 72.
  - `F3NV_FalloutStandings` keeps a record per murder and assault (its day,
    `Floor(GameDaysPassed)`; the factions it named; the victim and the
    witnesses in those factions). A 10 s timer (`ExpireCrimes`) ends crimes
    `CrimeDays` old (the standings quest's property, filled from
    iCoolDownTimerSetting) or whose people are all dead, and clears each
    faction no live crime still names. An unseen murder's only person is the
    dead victim, so its flag clears at the next tick, as in FNV.
  - `KeepEnemies` sets again any faction in `TES4PlayerEnemyFactions` that
    FO4's cooldown dropped, so a script's enmity stays.
  - The player's `StopCombatAlarmOnActor` (FO4 row, `TES4StopAlarm`) clears
    every listed faction.
  - No FormID moves: a GMST reuses Fallout4.esm's id, else its id is hashed
    from its EDID.
  - Not yet shown in game: `zz_crime/04_cooldown` failed on 2026-12-13, but Broken
    Steel's start box was open, which stops the clock; the main checkout's case now closes it.
- **Crime values**: FNV's FACT has no CRVA. The converted Track Crime
  factions keep vanilla's crime-faction values (no arrest, attack on sight,
  no gold; 116 of Fallout4.esm's 134 Track Crime factions). All 804 vanilla
  NPCs with a CRIF name a Track Crime faction, 792 of them one with these
  values, and 787 are members of it.
  FO4 sets the charged faction's player-enemy flag whatever the gold.
- **Blast radius** (export census, actors whose own factions give one):
  FalloutNV.esm 1,181 NPCs and 171 creatures get a CRIF; 616 NPCs and 35
  creatures choose among several, and the reputation decides it for 234 and
  14. Fallout3.esm (no reputations) 413 NPCs and 73 creatures, 194 and 23
  choosing the first listed. No FormID moves: CRIF names existing factions.
- **Changes with it**: a theft from an NPC owner seen by a witness now
  charges the owner's crime faction, as a faction-owned item already did
  (FO4 sets its player-enemy flag on every reported crime, `0xc6c7c0`);
  FO3/FNV give the faction only a minor crime count for a theft.
- **Open**: FO4's alarm still reaches only the CRIF's members within 4000
  units at once; the other factions turn hostile through the flag.

<a id="player-crimes"></a>**Only the player's assaults are crimes
(F3NV.dll 11, in code 2026-12-12, not played; D87).** Writing CRIF brought a Fallout 4 rule
with it that FO3/FNV lack: `0xc6dab0` makes a crime of any actor's hit on a
person who is not hostile to the attacker, and the alarm (`0xd29880`) puts
every member of the victim's crime faction within 4000 units into the fight,
whatever its Assistance. An Aggression 0 victim is hostile to no one
(`0xc7b260`), so every creature that bites one sets it off.
- **Seen in** `cg04_butch`: radroaches bite Ellen (Aggression 0); Butch
  (Assistance 0) shares her crime faction `CG04ButchFamilyFaction`, draws his
  weapon 0.34 s after the first bite on the roach that landed it, and never
  force greets. On 2026-12-08, before CRIF, he stood through more than 20
  bites once his greeting was over.
- **Who it reaches:** FalloutNV.esm 2,139 built NPC_ records with a CRIF, 630
  of them Aggression 0 and 485 Assistance 0; Fallout3.esm 734, 295 and 92.
- **No data lever:** the ignore-crime flags and CRVA don't tell the player
  from a creature, and `iCrimeAlarmRecDistance` would change vanilla's crimes
  and the player's too. Without CRIF the assault event is never sent, so the
  player's crimes would go uncounted.
- **The fix** (`fo4_runtime/fo4_condition/crime.cpp`): the function's one call
  asking whether the victim is already hostile to the attacker (`0xc6db4f`;
  yes: no crime) also answers yes when the attacker is not the player and the
  victim's crime faction comes from a plugin whose header names the author
  `fo3fnv-in-fo4`, as every converted one does. Vanilla people keep Fallout
  4's rule. The murder alarm (`0xc6e170`) asks for the player itself. Allies
  still join by Assistance, as in FNV. Without the DLL it is Fallout 4's rule.
- **Check:** `cg04_butch` and `zz_crime/02_assault`; `F3NV.log` says
  `only the player assaults: hooked`.

<a id="vendors"></a>**Vendors (built 2026-10-15, played 2026-10-21).**
Barter worked on the vanilla stand-in vendors, which brought their own FO4
vendor factions. The real FNV NPCs had none, so the barter menu was empty
on both sides.
- **Where FNV keeps it.** The merchant container is on the vendor's placed
  reference (ACHR or ACRE `XMRC`): 76 NPCs and one creature, the Gun
  Runners' Vendortron (`000F2EAA`, general goods `0x40B`). The export drops
  a creature's `XMRC`, so `vendors.merchant_chests` reads every actor's from
  FalloutNV.esm; a creature base gets its vendor faction SNAM in
  `Creatures.own_parts`, as an NPC does in `Npcs._factions`. The chests stand in
  `NVVendorChestsCell`. What the vendor trades is its AI services
  (`AIDT.Services`).
- **What we write.** `spike/vendors.py` gives each built vendor NPC its own
  FO4 vendor faction, rank 0. It uses the shape of 57 of vanilla's 92
  vendor factions:
  - DATA Vendor + Can Be Owner;
  - VEND, the buy/sell list, and VENC, the placed chest;
  - VENV: 0–24 h, radius 500, buys stolen and non-stolen items;
  - PLVD type 12.
- **A chest without a model (#602).** A mod may leave its merchant container
  without one: the player never sees it. It takes vanilla's
  `ContainerMarker.nif`, which only the editor shows and 123 of
  Fallout4.esm's 471 containers use, most of them vendor chests. No
  container of FO3, FNV or their DLC lacks a model; The Long 15 has two.
- **Buy/sell list (changed 2026-12-04, not built).** Every vendor is a
  general store, like 61 vanilla vendors: `VendorItemsMisc` (no-sale and
  key items) with Everything Not In List. FNV's services bits filter only
  the vendor's side (`IsFilteredFromBarter` 0x72e6c0; the player's side,
  0x72e570, checks only unsellable, quest, unplayable and key items), but
  FO4's list filters both (0xc68a40), so the earlier keyword lists for
  consumables-only vendors refused the player's guns and armor (D52).
- <a id="vendor-stock"></a>**What the chest holds (built 2026-12-04, not
  played).** `spike/vendor_stock.py` gives `Items` a rule for each container
  a merchant chest is made of: it holds only what its vendors' bits show,
  FNV's switch: weapons and ammo bit 0, armor 1, books 3, misc items and
  weapon mods 10, ingestibles by equipment type (chems 5, stimpaks 6, food
  4, alcohol 2), never keys or notes; caps and every other type always. A
  leveled list with something hidden becomes a copy (`Items.kept`, FormID
  from the list's and the rule's key, `FNV LVLI copy`); one with nothing
  hidden stays itself. Vendors sharing a container with different bits get
  the union (FNV 1 container, FO3 4); one also placed as an ordinary
  container is left whole (FNV 1). Filtered: FNV 20 of 65 chest
  containers, FO3 15 of 39. FO3 is assumed to filter as FNV does (its exe
  not read).
  - Example: Doc Rotson (`0x60`, chems and stimpaks) no longer shows the
    guns and armor in Doc Canton's chest and buys the player's guns.
- **Placing the chests.** Each built vendor's chest, and only that chest, is
  added to the build with its holding cell.
- <a id="merchant-chests"></a>**A script gives a vendor another chest
  ([#914](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/914), 2026-12-31, not built, not played).**
  `SetMerchantContainer` changes the chest on the vendor's reference. Leo
  Stahl's drugs, Cutter's chems and the traders of three random encounters
  (`FFER05`, `FFER15`, `FFER73`) sell from such a chest: 15 lines in
  Fallout3.esm, 9 in the Unofficial Fallout 3 Patch, 4 in Vault 691, none in
  FNV or a DLC. The line was dropped, so Leo sold the bar's food as drugs.
  - Fallout 4 keeps the chest on the vendor faction (`TESFaction` + 0xD0).
    It opens the barter menu (0x2eb990) with the chest of the actor's current
    vendor faction (+0x330), the first valid one of its factions. Papyrus can
    change neither. Another faction could be added to the actor, but the
    current one stays while its own hours, place and conditions hold (0xc68c70).
  - So `F3NV_Extender.SetMerchantChest` (`barter.cpp`) sets the chest of the
    vendor base's own faction. Fallout 4 does not save that field: the
    chests are in F3NV's co-save, and loading another game puts the plugin's
    own back.
  - Every chest a vendor has sold from restocks on the weekday, not only the
    one in use as in FO3.
  - The chests are in a full build already. One that no actor's XMRC
    names is not cut to its vendor's services, as the line alone does not say
    who the vendor is. In Fallout 3 that only shows dirty water in the
    `FFER15` trader's box.
  - Without the new `F3NV.dll` the vendor keeps the chest it has.

<a id="ownership"></a>**Ownership and map markers (step 2, played 2026-10-12: owned doors, beds and a Goodsprings house's items show as owned; markers discovered, fast travel works).**
Both are copied from FalloutNV.esm by `spike/placement.py`, like the room
fields.
- **Ownership.** FNV's XOWN is the owner's FormID (4 bytes); FO4's is 12
  (owner, 4 unused, a No Crime byte, 3 unused), as all 5,909 of vanilla's.
  The owner maps to its converted faction or NPC (at first only the
  stand-in clones; FNV's NPCs since [NPCs](#npcs)); an owner not converted is dropped with its rank (XRNK, the same
  in both). Interior cells take their owner too (`pack_cell`). Goodsprings
  to Primm: 74 of 87 owned references and 11 of 14 owned cells; the rest
  were NPCs', owned once [NPCs](#npcs) were built.
- **Map markers.** Both games mark one with an empty XMRK, then FNAM flags
  (visible, can travel, "show all" hidden: the same bits), FULL and a
  2-byte TNAM whose first byte is the type. FNV's types map to FO4's of
  the same kind (`MARKER_TYPES`: settlement 2 → 13, cave 5 → 0, metro
  13 → 6, vault 14 → 15, …). The discovery radius (XRDS) is kept, as on
  246 of vanilla's 315 markers. FNV also puts TNAM and XRDS on other
  references (68 patrol points), so these fields are kept only beside
  XMRK. The region's 15 markers carry them (Goodsprings, Primm, the
  cemetery, Goodsprings Source, the Powder Ganger camps, …).
- Locations and encounter zones: [below](#locations).

<a id="locations"></a>**Locations and encounter zones (step 2, built 2026-10-12).**
FNV has no location records; FO4's quests, aliases and level ranges lean
on them. `spike/locations.py` builds them from what FNV authored:
- **Places.** FNV's regions with a map name (RDMP, the name FNV shows for
  where the player stands, 55 in FalloutNV.esm, Goodsprings and Primm
  among them) are polygons over a worldspace (RPLD points, world units).
  Each becomes a location under a root location named for the worldspace
  ("Mojave Wasteland"), which the WRLD names (XLCN). Its map marker
  (MNAM) is the built marker of the same name.
- **Cells.** An exterior cell takes the region whose polygon holds its
  centre, else the root. An interior takes the location of the exterior
  door leading into it (doors by FormID, nearest first), passed on through
  interior doors, as `interiors.reached` walks them.
- <a id="master-locations"></a>**A master's interiors** (`with_masters`, not
  played). A mod's build knows only the worldspaces the mod touches, so an
  interior of another one found no door and its override dropped the
  master's XLCN: about 300 of the 1,399 interior overrides in the 64 built
  plugins, 16 of Old World Blues' 16. The override now keeps the master's
  location, and a new room behind it takes the same.
- **Fields.** Vanilla's commonest layout: EDID, FULL, PNAM parent, MNAM
  marker, RNAM, ANAM 1.0 (393 vanilla locations; keywords left out until a
  quest needs one). The CK-computed reference lists (LCPR, LCUN, LCEC …)
  are left out, as a plugin may. Locations are generated, so their ids are
  hashed from the region's (or worldspace's) FormID.
- **Encounter zones.** All 17 FNV zones on FNV's ids: owner (through the
  converted factions and NPCs), rank, minimum level and flags (Never
  Resets, Match PC Below Minimum: the same bits); FO4's location and
  maximum level are 0. Cells keep their XEZN (84 in FalloutNV.esm, all
  interiors; Bison Steve's and Vikki and Vance's in the region).

<a id="npcs"></a>**NPCs (step 3; first played 2026-10-12, whole map built 2026-10-24).** `spike/npcs.py` replaces the
spike's stand-in actors with every FNV NPC placed in the built cells.
- **The body.** Each FNV NPC base becomes a copy of a vanilla NPC for its
  race and sex (the replacement table's `_rules.body`: DocWeathers, DoctorAmari, the ghouls Jones and
  Holly), keeping that NPC's class (its outfit and voice are replaced: below
  and [voice types](#voice-types)). A copy with a fitted face drops the
  body's face fields, its face texture set included (DoctorAmari's is old
  skin; [body skin](fo4_facegen_plan.md#body-skin)). FNV's name,
  factions (SNAM with rank, through the converted factions), AI packages
  and script replace the copy's; its factions and crime faction are left
  out.
- **Outfit and inventory.** FNV keeps worn and carried items in one list.
  Its armor, and leveled lists of only armor (`Items.wearable`), become
  the NPC's outfit (OTFT, keyed by the NPC's FNV id); the rest its
  inventory (CNTO); both replace the body's. Items the replacement table
  leaves out take its defaults ([replacements](fo4_replacements.md)), so
  81 of the region's 84 NPCs wear FNV's clothes and 46 weapons convert
  (3 skipped). Caravan cards and money (CCRD, CMNY: 342 entries) wait for
  the Caravan system.
- <a id="child-bodies"></a>**Children.** An NPC whose FNV race has the
  child flag (RACE DATA flag 4: AfricanAmerican/Asian/Caucasian/
  HispanicChild) takes the `child_male`/`child_female` body,
  `DiamondCitySchoolChildM03`/`F01` on `HumanChildRace` 0011D83F (Billy
  is on ChildGhoulRace, so he is no template). No face fit: FNV's sculpt
  and tint bases are adult, so the template child's face stays. FNV's kid
  outfits are table entries copied (`stats`) from FO4's child clothes,
  whose addons draw on HumanChildRace: Ragamuffin → `ClothesKids02`,
  Junior Officer and Scout → `Clothes_InstituteChildUniform`, Athlete →
  `ClothesKids01`, Blast Off Pajamas → `ClothesKids04`, the ballcap →
  `ClothesKids01Hat`; Fallout 3's kid outfits likewise (the Vault 101
  child's jumpsuit → `Armor_Vault81_UnderwearChild`).

  FNV and FO3 armor names no race: a child wears any piece, scaled down
  with the child. FO4 shows an armor only through an addon naming the
  wearer's race, and refuses to equip it otherwise (`armor cannot be
  equipped by the passed in actor's race`, the slave collar on FO3's Bryan
  Wilks, #884). So every armor written on its own FNV meshes gets a second
  addon on HumanChildRace and GhoulChildRace (`armor_addon.child_addon`,
  keyed `<FNV id> child`) beside the adults', both at index 0, as vanilla's
  26 dog bandanas have one for dogs and one for people. Its mesh, for both
  sexes, is

  - for headgear, one fitted to the child's head (`headgear.CHILD`:
    `childmalehead.nif` on FNV's `headchild.nif`). A child's skull is
    larger in the head bone's space, by 12% in FO4 and 18% in FNV. FO4's
    has no HEAD bone; `Head_skin` sits at the same place;
  - for neck, hand and body pieces, the men's. The child race is on the
    adults' skeleton, and its body has the adults' size in that space.

  An outfit whose men's mesh shows skin between the waist and the chest
  (`ground_model.bares_torso`: 15 of FNV's 140, 6 of FO3's 61, the Great Khans' and
  raiders' among them) gets none, so a child never wears one.

  An NPC child wears what draws on it (`Equipment.draws_on`), a leveled
  list when everything in it does; the rest is carried. When none of it
  clothes the body, the template child's own outfit stays (striped shirt
  and jeans, or the dress). Measured on the export: 37 FalloutNV.esm bases
  take a child body, of which 25 gained a piece (the Forecaster's
  headpiece, the Fort children's recruit armor, the Boomer and refugee
  children's clothes), and 61 in Fallout3.esm, of which 16 did (the slave
  collars of Paradise Falls, Mayor MacCready's helmet, the birthday's party
  hats). The Pip-Boy they own has no worn model, as on adults.
- **The face.** A human takes FNV's face fitted to FO4's sculpt
  regions, tints and head parts, as Doc's was. Each fit is cached
  (work_cache), since the tint fit takes about 8 s. The bases the fits use
  are measured on first use ([calibration](fo4_facegen_plan.md#calibration),
  [published face fits](#published-face-fits)); ghouls keep their body's
  face.
- **Templates.** FNV's template flags (ACBS) are followed per part:
  traits (race, face, sex), factions, AI packages, script. An NPC whose
  traits come from a leveled list (LVLN) is a template actor on the list's
  copy. One that keeps its own traits but takes other parts from a list
  (46 in FNV, 26 of them their inventory, as Freeside's vaporized tourist,
  flags 392) gets a template on the list's copy for just those parts
  (`_listed_template`); before, it lost them and the tourist ran naked.
- **Placement.** Every ACHR in a built cell, persistent as in FNV, with
  its parents, ownership and linked reference. The ids keep the spike's
  keys (`NPC_ <FNV id> STH`, `ACHR <FNV id> STH`), so Doc's moved
  nowhere.
- **Conversation ids keyed on authored data** (approved drift, 2026-10-12).
  With real speakers, 300 dropped lines returned, and 165 of VDoctors'
  generated scene and topic records moved id while 271 were replaced: a
  step's key listed the lines found that build (the Hub's topic list, a
  script's topic), so any line arriving shifted it. `Conversation._key`
  now keys the Hub's menu as `menu hub` and a script-started step by its
  topic (`talk <topic>`); FNV's follow-up, choice and part steps keep their
  authored contents; a player option is keyed by its FNV topic and prompt
  text. Content arriving later adds records without moving any.
- **First NPC play-test (2026-10-12), fixed:**
  - *Doctors' options on everyone.* A menu option answered by several
    speakers' lines is gated by those speakers (GetIsID). A line whose
    speaker is not built gave up the gate ("anyone may answer"), so Doc's
    "I need medical supplies" showed on Chet and Easy Pete. Such lines are
    now left out of the gate; only a line with no speaker test opens it.
  - *Invisible dresses, missing arms* (Trudy, Sunny Smiles).
    `outfit.worn` paired converted shapes with FNV's by name, but FNV
    names some alike: Trudy's dress and shoes are both "arms", so the dress
    (1,786 vertices) was fitted onto the shoes and collapsed at the feet.
    Shapes now pair by name in tree order (`outfit.in_order`, also for
    material swaps).
  - *The menu behind barter.* A line whose FNV result script opens barter
    (`ShowBarterMenu`: 86 in end scripts, 4 in begin) now ends the
    conversation scene (End Running Scene, as vanilla's vendor lines), so
    barter shows alone. FNV returned to the talk after barter; in FO4 the
    player talks again. Played 2026-10-19: Johnson Nash's barter
    (`PrimmNashDialogue`, three lines, all end scripts) still opened over
    the talk. `TES4Polyfill.ShowBarterMenu` waited at most 2 s for the
    dialogue menu to close, and it had not. It now stops the vendor's
    current scene first (`GetCurrentScene().Stop()`), which closes the
    menu, then waits and opens barter.
  - *NPCs standing still:* see [packages](#packages).

<a id="script-packages"></a>**Script packages on NPCs (built 2026-10-16, played 2026-10-21).**
FO3/FNV's `AddScriptPackage <package>` gives an actor a package that
outranks all its others. An actor holds one at a time: a second replaces
the first. `RemoveScriptPackage` takes it away.
- **Size.** FalloutNV.esm has 1,114 `AddScriptPackage` calls on NPCs (516
  packages, 352 actors) and 127 `RemoveScriptPackage` calls.
- **The failure.** The FO4 target converted both commands to
  `EvaluatePackage()`, so no script package ever ran. Example, VMS16:
  Ringo's "Let's do this" moves Sunny to her spawn marker and gives her a
  dialogue package to grab the player. She appeared at the gas station
  and walked straight back out on her own packages.
- **The fix, FO4's own mechanism.** An alias whose package list holds a
  package runs it ahead of the actor's own packages.
  - `spike/script_packages.py` writes one start-game quest,
    `FNV_TES4ScriptPackages`: an empty collection alias per package any
    converted script names. Alias i runs `Packages[i]` of its
    `F3NV_ScriptPackages` script. Collection aliases use vanilla's layout
    (CZ_Arena's Crowd: ALCS, ALMI, ALST, ALID, FNAM, ALPC, VTCK).
  - Converted `AddScriptPackage` is `TES4ScriptPackages.Add(actor,
    package)`. It takes the actor out of every alias, adds it to the
    package's alias and re-evaluates.
  - `RemoveScriptPackage` is `Remove(actor)`.
  - The player's own script packages keep their seat handling.
- <a id="script-package-item"></a>**One that uses a carried item
  ([#864](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/864), not built).** A
  Use Item At aimed at a base object instead of a reference uses it from the
  actor's inventory. Both games and their DLC have three on a potion, all
  Lonesome Road's Stealth Boy: the marked men (one or two each), the Legion
  explorers (one), Ulysses at half health (two). No Fallout 4 package was made
  from them, so none of these people ever cloaked. The call converts to
  `TES4Polyfill.UseCarried`, which has the actor use up one it still holds
  (`EquipItem`). The six aimed at furniture stay packages.
- <a id="script-package-done"></a>**One that finishes is over
  ([#672](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/672); passed on the
  laptop in both games 2026-12-29).** Both games drop a script package once it is done: the actor's own
  list is picked from again, and with nothing valid there the actor keeps the
  finished one. Here it stayed until a script replaced or removed it, so a
  Travel's actor stood at its destination for good. And both start one
  without testing its conditions or schedule, which the alias tested.
  - `script_convert/given_packages.py` marks the packages any script text
    gives (lines' end scripts and packages' own among them, which the first
    scan missed: Fallout 3 99 packages, not 75; New Vegas 447, not 381). The
    converter and the importer both read it: 83 and 294 are marked.
  - A marked package that finishes (Find, Escort, Travel, Flee, Use Weapon, a
    Patrol walked once, a chat with an NPC) closes its end fragment with
    `TES4ScriptPackages.Finished`, which takes the actor off it (`Ends`). Not
    one Must Complete holds for its hours, as both games keep it that long.
  - One given to an actor with no packages of its own is left out of `Ends`
    (Fallout 3 11, New Vegas 89): that actor keeps the finished package, as
    in FO3/FNV. The other 55 and 106 end.
  - One no actor lists loses its conditions and schedule
    ([greetings too](#script-package-conditions)): Fallout 3 11, New Vegas
    49. One an actor also lists (14 and 22) keeps them for that list: every alias puts the keyword
    `F3NV_GivenPackage` on its actors, and each condition block passes for an
    actor with it (`given_keyword.start_anyway`).
  - Hand-outs that could fail before: New Vegas's roulette dealers
    (`RouletteDealerPackage1`), the customers fleeing the Van Graffs
    (`IsInCombat`), the thugs leaving after a Speech success (VMS33) and
    `VMS18SecuritronFire1` (a random percent); Fallout 3's Hannibal, sent on
    to the Memorial (`MS06GoToMemorial`).
  - *Still different:* the packages that never finish (Follow, Accompany,
    Sandbox, Guard, Ambush, Use Item At) and those held for hours keep their
    conditions, the only thing that ends them here: 18 in New Vegas, 2 in
    Fallout 3, and all of them hold when handed out.
- <a id="script-package-unloaded"></a>**An unloaded actor is let go
  ([#742](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/742), first try
  failed in play on 2026-12-29).** FO3/FNV hold an actor to a script package until it is done only
  in the high process (loaded). In the low one (`LowProcess::CanProcessActor`,
  `lowprocess.cpp:471-662`) a package with neither Must Complete (0x4) nor
  Must Reach Location (0x2) gives way as soon as the actor's own list has a
  valid package; with none valid the actor keeps it.
  - Found on Butch (Fallout 3). MS16 moves him to the Muddy Rudder and gives
    him `MS16finButchRCBar`, an endless sandbox that is also fifth in his own
    list. It outranked his follower package, so hired he stayed in the bar.
    Dogmeat, told "Stay here", gets `FFEU255DogmeatWait` (no condition) and
    could never be hired afterwards.
  - The build lists the packages without either flag (`Loose`, Dialogue ones
    aside), and those of them whose every actor's own list holds the package
    too or has an always valid one (`FallBack`).
  - `F3NV_ScriptPackages.LetGo` looks 10 s after `Add` and after each unload.
    An actor whose cell is not attached then leaves the alias if its package is a `FallBack`
    one, or if it is the player's teammate. Any other keeps it: Papyrus
    cannot tell whether its own list has a valid package.
  - It first asked `Is3DLoaded`. `OnUnload` also comes when an actor leaves the
    loaded area with its 3D still held (CK wiki), so Butch and Dogmeat, in
    the cell the player had just left, still counted as loaded and stayed.
    Nothing asked again. Asked for their cell, both were let go 13 s after the
    player left (2026-12-29).
  - Let go, a follower walks after the player off-screen, through the load
    doors ([offscreen travel](../reference/fallout_offscreen_ai.md)); neither
    game puts him beside the player. A `coc` to a far cell, or out of
    QASmoke, which has no doors, therefore never shows him.
  - An actor the quest has no record of (a 129th at once) is not let go, nor
    is one given its package before this in an existing save.
- <a id="script-package-conditions"></a>**A script's greeting starts
  whatever its conditions say (not yet built).** `AddScriptPackage` in both
  engines (Fallout3.exe 0x78e940, FalloutNV.exe 0x5cc4f0) sets the package
  as the actor's current one and applies it; no condition or schedule is
  tested, and it holds until it is done. Here the alias tested them.
  Found on Clover (Fallout 3): `FollowersCloverGreetPlayer` tests
  `Followers.CloverFired == 1`, which is 0 when Eulogy sells her, so she
  never greeted the player and could not be hired.
  - `given_packages.given` drops the conditions of a Dialogue package
    that only scripts give. Its end does not need them: the talk takes it off
    (`Talked`). Other packages: [one that finishes](#script-package-done).
- <a id="script-package-release"></a>**Searching every alias (2026-11-04,
  after play; not yet played).** `Release` takes an actor the quest has no
  record of out of every package alias, one `RemoveRef` per alias; each
  call on another object waits a frame, so the game's 449 aliases cost
  about 10 s. VMS16 stage 100 removes the script packages of four
  Goodsprings settlers who have none, then gives Ringo his thank-you talk
  and ends Sunny's gunfight travel: those lines ran 40 s late (293.4 s,
  then 333.1 s), and both kept walking their gunfight travel routes in
  the meantime. `Talked`, which every clicked talk runs as it opens
  (F3NV_Greeting), likewise checked each of the 114 Dialogue packages'
  aliases (`Find`) for a speaker with none, about 2 s before the talk
  started. Now every package alias carries the quest's keyword
  (`F3NV_InScriptPackage`, KWDA; 34 of Fallout4.esm's collection aliases
  carry keywords), the script's `InPackage`: an actor without it is in no
  package alias, and `Release` and `TalkedHere` return at once.
  F3NV_Greeting also starts the talk before it ends the script package.
  The hold aliases (#greet-hold) are now Optional: `Unhold`'s `Clear()`
  failed on them ("Cannot clear a non-optional alias"), so Ringo stayed
  held at his placed spot.

<a id="overlay-decals"></a>**Overlays as decals (built 2026-10-16, played 2026-10-21).**
FNV's graffiti, posters, stains, grave text and blood splats are blended,
lit, flat sheets set just in front of a surface. Most carry no decal flag:
47 of 55 FNV graffiti meshes don't.
- **What we did before.** They took the cut-out path
  ([blended lit surfaces](fo4_spikes.md#spike-2-transparency)): alpha test at
  128, with their mostly see-through triangles split off to the
  translucent BGEM.
- **What the player saw** (Lone Wolf Radio trailer, 2026-10-16). Half-lit
  graffiti cut by a diagonal, which is the triangle edge between the two
  materials. "LET IT ALL END" was mostly missing, since faint strokes fell
  under the cut-out threshold.
- **Placement was ruled out.** FO4 stores reference rotations as FNV does:
  in 24 of 25 vanilla references found in precombined meshes, the stored
  matrix is FNV's convention (X, then Y, then Z, angles negated). The
  graffiti's FNV transforms lay it flat, about 2 units off the trailer
  wall.
- **The fix.** `convert_static.overlay_sheet` treats a blended lit shape
  that is flat (every vertex within 0.5 units of one plane) and still (no
  controller or skin) as a decal: a blended BGSM with the Decal flags, like
  FO4's own placed decal meshes (`effects\decalsplaced`).
- **Census** (the region's meshes; the scan stopped at its 110 s limit
  partway through). 36 flat blended shapes: graffiti, grave text, the
  Vault 87 blood splats, posters and sign stains. Also two animated flags,
  which are excluded because they have controllers, plus a freezer lid, a
  pinto bean pod and a scope part. 90 non-flat blended shapes (plants,
  hotel walls, trees) keep the cut-out.

<a id="still-bodies"></a>**Bodies that collide with nothing (built 2026-10-16, played 2026-10-21).**
FNV's Broc Flower and White Horse Nettle plants had a dynamic physics body
(motion 4, mass 45, BSX Dynamic) on layer 15, NONCOLLIDABLE.
- **What happened.** FNV left those bodies asleep. In FO4 the body fell
  through the ground, since a body on that layer touches nothing. The
  plant then reset to its placed spot and fell again.
- **Census.** Of FNV's 261 ACTI models, only these two have a moving
  body on a non-collidable layer; every other moving body is on a real
  layer. Vanilla FO4's harvestable plants (hubflower, bloodleaf,
  carrotplant, tato) all have a fixed body on layer 15, BSX 130.
- **The fix.** `collision.moves` treats a body as moving only when it is
  neither keyframed nor fixed, and it either sits on a colliding layer or
  hangs on a constraint. The constraint case is a hanging light,
  `offrmlighthanging01`: its non-collidable bulb swings on a constraint.
- **Blast radius.** Of the build's 2,040 FNV meshes, four change: Broc
  Flower, White Horse Nettle, dead Xander root and `maizewitheredgroup2b`
  (48 maize bodies).
  - A body that doesn't move is written fixed, unless it is keyframed on
    an animated node.
  - A mesh whose bodies are all still drops BSX Dynamic.

<a id="undefined-motion"></a>**Bodies with an undefined motion system (not built).**
Some mods' meshes carry motion systems 154 or 205, which Havok does not define: 12 filled bookcases in Autumn
Leaves, 118 meshes of The Frontier, one of NVMIM. We left all of them out of the game.
- **Why.** Their `bhkRigidBody` holds one float more than FNV's, a 1.0 before the friction, in a block of the same
  236 bytes. Every field after it sits 4 bytes late, so the motion byte is the first of the penetration depth:
  0.15 is `9A 99 19 3E` (154) and 0.1 is `CD CC CC 3D` (205).
- **What FNV does.** It reads the same bytes. Its loader (`0x00c8d510`) lowers a motion of 5 or more by two, and
  the switch that gives a body its motion class (`0x00c9ce00`) has no case for the result.
- **Ours.** `collision.motion_system` reads such a body as fixed. A fixed body uses none of the other late fields.
  The bookcase's 100 books, which hold a mass, stay on their shelves.
- **Motions 0 and 1** (Havok's "invalid" and "some dynamic one") are fixed too
  ([#896](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/896)). Our physics writer covers neither, so four mod
  meshes had no collision: YUP's Nipton door frame and `rowhouse02_nv`, the Unofficial Fallout 3 Patch's `maskgo` and
  Vault 691's `victorybox`. All four bodies are on the static layer with quality 1, fixed. In the 36,000 bodies of
  both games and their DLC, quality 1 always goes with motion 7, fixed, and no body has motion 0 or 1.

<a id="whole-collections"></a>**Filled bookcases are placed whole (not built).**
A static collection (SCOL) is placed as its parts, one reference each, because its merged mesh put invisible walls in
the open ([why](fo4_spikes.md#spike-4-exterior)). Autumn Leaves has twelve bookcase collections of 65 to 100 books
each, placed 722 times: 10,395 references in one room and 13,371 in another
([#462](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/462)).
- **The rule.** `scol.whole`: 50 parts or more in bounds no longer than 256 units is a piece of furniture, and its
  reference stays one, on FNV's id.
- **Census.** No collection the two games and their DLC place comes near it: with 20 parts or more, the smallest is
  588 units long (`MaizeWitheredGroup2b`). Of the mods exported here only Autumn Leaves' twelve (176 units) and The
  Frontier's copies of them pass. So no plugin built so far changes.
- **Drawing.** A merged bookcase is 2 shapes; its parts were up to 101 references.
- **Collision.** The merged mesh holds a body per book. `collision.one_body` puts every triangle into one mesh on the
  root, as an ordinary static has, for a mesh in the `scol` folder with 50 still bodies or more.
  76 meshes of all exports are such; three of Broken Steel's (`dlc03abbld02`, `03`, `12`) hold six flat hulls, which
  become their outline's triangles.
- **The scale trap.** The GECK writes a part's scale into its box and leaves it on the node too: 684 of 684 scaled
  boxes and hulls checked (FNV 103, FO3 1, The Pitt 6, Autumn Leaves 574). A mesh shape is not scaled that way.
  `one_body` therefore scales only the meshes. `collision_nodes` scales both, so a box on a scaled node of a merged
  collection comes out too large. That may be what the invisible walls were; no such mesh is placed now.

<a id="split-switches"></a>**The switch of a split reference (not built).** A reference placed as its parts (a static
collection, placeable water) lost its enable parent and its own FormID, so nothing could turn it on or off.
- Each part now carries the reference's enable parent (XESP).
- A persistent reference with an EditorID, the only kind a script can name, also leaves an XMarker on its own FormID
  with its flags and enable parent. The marker is the parts' enable parent, so `Enable` and `Disable` reach them all.
- New Vegas: the eight `VERT3ShadowMCampNest..REF` collections are disabled until `VERShadows01QuestScript` enables
  them, so the cazador nests never appeared; 12 more have an enable parent. Dead Money 2, Lonesome Road 4, Broken Steel 1
  and Point Lookout 1 have an enable parent, Old World Blues 2 waters and Broken Steel 1.
- Named water: New Vegas 5, Fallout 3 1 (`TakomaFactoryExplosion03REF`, which a script names), Honest Hearts 1, Old
  World Blues 1, disabled.
- A script that moves such a water moves the marker alone; its tiles stay.

<a id="actors-on-the-ground"></a>**Actors on the ground (built 2026-10-16, played 2026-10-21).**
FNV's records place some actors slightly below the landscape, and FNV set
them on the ground as they loaded. FO4 places an actor where its record
says, so such an actor started underground and fell through. Example: a
leveled gecko spawn at z 6668 over ground at 6672.
- `Exterior.on_ground` raises an exterior actor standing below the ground
  to it. The ground height is the highest corner of the landscape square
  the actor stands in, from FNV's own height map (VHGT, decoded with the
  navmesh code's `decode_vhgt`). On a slope that drops it a few units onto
  the ground instead of starting it inside the hill.
- Actors standing above the ground (rooftops, ledges) and actors in
  interiors keep their recorded position.

<a id="creature-stats"></a>**Creature stats (built 2026-10-15, played 2026-10-21).**
A converted creature is a copy of its FO4 stand-in with FNV's stats written
into PRPS (`creatures.with_stats`). FO4 adds health on top of the NPC's own
(`actor_data.added_health`, [NPC health](#npc-health)): its race's, then the
level bonus on an Auto-calc stand-in or its class's on a fixed one.
- **Measured (trace, 2026-10-15).** The base health of FNV's well-3 gecko
  (20 health, level 3, on the vicious dog: race 30) read 60. The Goodsprings
  settler (100, level 1, human race 40) read 140. Your varmint rifle took
  6–15 off a gecko per hit, so one needed 4–6 hits, against about 2 in FNV.
- **The per-level bonus is Auto-calc's** (read from Fallout4.exe 2026-11-19:
  (level − 1) × `fNPCHealthLevelBonus`, run only for Auto-calc NPCs; both
  measured stand-ins are Auto-calc). A fixed-level stand-in gets none, so it
  is no longer taken off: 44 FO3 and 162 FNV creatures on fixed stand-ins
  above level 1 (deathclaw, radscorpion, mirelurk, feral ghoul, robots) gain
  1,360 and 7,715 health in all, back to FO3/FNV's. No stand-in's class has
  a Health property.
- **Level 0 subtracts (measured 2026-11-18).** FO4 applies the level bonus
  at level 0 too: (0 − 1) × 5 = −5. We had assumed a floor at 0, so FO3's
  `CG02Radroach` (Health 5, race 3, level 0) got 2 of its own and spawned
  in game at 0 health. It stood still and would die to any hit; one
  `DamageAV Health 1` killed it, and a resurrect brought it back at 0. The
  bonus is now (level − 1) × 5 at any level. This affects 33 FO3 creatures
  and 35 FNV creatures that are level 0 without PC Level Mult (radroaches,
  bloatflies, eyebots), counting templated ones.
- **Health.** The NPC's health is FNV's less what FO4 adds, so in game the
  creature has FNV's health.
- **Health by level (2026-12-04, not built; [D46](fo4_found_differences.md#d46)).**
  FO3/FNV give a PC Level Mult creature its Health × max(1, level). Its copy
  drops the stand-in's Auto-calc and carries an ability
  (`level_health.py`): Fallout4.esm's `AbFortifyHealth` at its Health once
  per level 2 to its top level, each under `GetLevel >= level`, so the
  sum follows its runtime level. The top is Calc Max, else
  `iMaxCharacterLevel` (FNV and Broken Steel 30; FO3's exe 20) × its
  multiplier; FNV's DLCs raise the cap by script, so a creature with no
  Calc Max stops growing there. FO3 10, Broken Steel 4, Point Lookout 3,
  FNV 45, Dead Money 26, Old World Blues 6, Lonesome Road 1 creatures; a
  nightkin sniper (10, levels 14–18) has 140–180 again, not 10.
- **Attack damage.** An unarmed attack deals the race's unarmed weapon's
  `Damage - Base` (WEAP DNAM offset 67, xEdit) plus `UnarmedDamage`, so FNV's
  `AttackDamage` less that base goes in `UnarmedDamage`. The vicious dog's
  weapon has 0 (its 10 bit the settler for 9); `UnarmedRadRoach` has 2, so
  FO3's radroach, written as 3, bit Officer Kendall for 5 (2026-11-18 run).
  Built: 29 of FO3's 71 and 202 of FNV's 465 creatures with their own
  `UnarmedDamage` are on a race whose weapon has a base (2–25); each now
  bites for FO3/FNV's damage. Not played yet.
  - The trace showed a giant mantis nymph, on the stingwing's attack, taking
    20–28 off a 105-health level-1 player.
  - FO4's player starts with about half of FNV's health (FO4 105 against
    FNV about 200 at Endurance 5). That gap is not converted yet.

<a id="death-items"></a>**Death items and NPC ammo (fixed in code 2026-12-04, not built;
[D32](fo4_found_differences.md#d32)).** `npcs.with_death_item` gives every
NPC and creature FNV's death item (INAM, a leveled list) from the record its
traits come from, placed after the factions and before VTCK, TPLT, LTPT,
LTPC, TPTA or RNAM (xEdit's FO4 NPC_ order). A body or stand-in's own INAM is
dropped when FNV's is missing or does not convert. Before, NPCs got none and
creatures got one only where their stand-in already had an INAM to replace.
Census: 655 of 658 FNV and 514 of 537 FO3 NPCs with a death item have their
own traits; 977 FNV and 303 FO3 creatures carry one. A template actor whose
traits come from its template takes the template's (FO4's Traits slot).
`equipment.npc_ammo` sets each weapon's NPCs Use Ammo (0x2, the same bit in
FNV's DNAM Flags2 and FO4's DNAM flags) from FNV's, over the FO4 template's:
39 FNV and 13 FO3 weapons set it (grenades, mines, the Fat Man, Securitron
missiles, thrown blades), as Fallout4.esm does on its Fat Man and missile
launcher (10 of 252).

<a id="npc-health"></a>**NPC health (built 2026-11-19, not played).** A
converted NPC keeps FO3/FNV's hit points (`npcs.with_health`). Before, it
had FO4's: its body's PRPS Health plus what FO4 adds, so Officer Kendall
(FO3: 40) had 100 and lost the CG04 radroach fight he wins in FO3.
- **FO3/FNV's formula** (`actors_falloutnv.npc_health`; FalloutNV.exe
  0x603fc0 in `references/fnv_decomp`, settings by JIP's addresses): Base
  Health + (Endurance + `fAVDNPCHealthEnduranceOffset`) ×
  `fAVDNPCHealthEnduranceMult` + (level − 1) × `fAVDNPCHealthLevelMult`, at
  least 0, and 0 when Base Health is 0. The offset is −1 in both exes and
  neither plugin sets it; the mults are 5 and 5 (the plugins' GMST over the
  exe's 20). The player's same formula, with the plugins' offset 0, gives
  the wiki's `90 + END×20 + Level×10` (FO3) and `100 + END×20 + (Level−1)×5`
  (FNV). Base Health 0 is a corpse: all 114 such FO3 NPCs and 157 of FNV's
  159 are placed dead. A PC Level Mult NPC counts level 1.
- **What FO4 adds** (Fallout4.exe 1.11.240, `actor_data.added_health`). An
  actor's base values are race PRPS + class PRPS + NPC PRPS (0xbb3e70, class
  from the NPC's +0x240). An Auto-calc NPC (vtable slot 76 0x6448d0: NPC_
  and ACBS 0x10) replaces Health with race + own + (level − 1) ×
  `fNPCHealthLevelBonus` + a class-weighted share of `iAVDhmsLevelUp` (10)
  × (level − 1) (0x65ac20, cached where DNAM's Calculated Health loads; all
  472 vanilla Auto-calc NPCs' DNAM match it). A fixed NPC's DNAM is not used
  (Evan Watson: DNAM 19521, wiki hp 40). Wiki checks: Doc Weathers 40,
  Evan Watson 40, Enrico Thompson 90 (fixed, classes without Health); eight
  level-6 Citizens 190 (Auto-calc). `Citizen`, every converted human's
  class, has Health 60: Kendall's 100 is HumanRace 40 + Citizen 60 + 0.
- **The conversion.** Auto-calc is cleared on every converted NPC and its
  own Health is FO3/FNV's less race and class, so FO4 gives FO3/FNV's
  number. A class copy (`classes.py`) registers Citizen's Health.
- **PC Level Mult NPCs** (40 built in FO3, 239 in FNV; 2026-12-04, not
  built, [D46](fo4_found_differences.md#d46)) keep Auto-calc, so FO4 adds
  (level − 1) × `fNPCHealthLevelBonus` 5, FO3/FNV's 5 a level, at their
  runtime level (the player's × the multiplier). The rest of 0x65ac20 adds
  `iAVDhmsLevelUp` (10) × (level − 1) shared by the class's Health and
  ActionPoints PRPS weights (read at class +0x58), skipped when both are 0;
  Citizen's are 60 and none, so a Citizen would gain 15 a level. Every
  class copy (`classes.py`) therefore drops Citizen's Health weight, and a
  PC Level Mult NPC of an untested class takes `FNV_LevelScaledCitizen`;
  a non-Auto-calc NPC of a copy takes the 60 in its own Health instead
  (`added_health`), so its total is unchanged. Before, they kept their
  level-1 health.
- <a id="level-skills"></a>**Skills by level (2026-12-31, not built or
  played; [#501](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/501)).**
  FO3/FNV work the skills of every PC Level Mult person out again from its
  class when a save loads and at each level-up (`TESNPC` 0x603be0, run by
  0x4614e0): a skill is 2 + 2 × its stat + half of Luck, rounded up; the
  class's tag skills also get `fAVDTagSkillBonus` (15) and a third of the
  skill points of the levels past 1 (10 + half of Intelligence a level, FO3
  10 + Intelligence); what passes 100, shared by the tag skills left, goes
  to the next one. `Fallout3.exe` 0x734c30 does the same. Ours kept the CK's
  stored skills. The rule gives the stored tag skills of 785 of FalloutNV's
  863 fixed-level Auto-calc people with stats of their own, and of 181 of
  Fallout3's 281, most of the other 100 holding one level's share more than
  the exe's own rule gives.
  - Now a person has the tag skills of its lowest level and an ability
    (`level_skills.py`) raising them per level under `GetLevel`, as
    [creatures' health](#creature-stats) does, one per class and range of
    levels. Unarmed raises its fists too.
  - 287 people in FalloutNV, 192 in Fallout3, 71 of Old World Blues's own.
    With the player at level 15, 96 of FalloutNV's 143 with stats of their own
    were 20 or more short in a weapon skill, 25 of them 40 or more: at 30
    instead of 70, a gun does 65% of its damage, not 85%, and spreads wider.
  - One with stats of its own but a template's spells keeps its own list
    (FalloutNV 9, Old World Blues 44). Every random list those spells came
    from gives no ability.
- **Blast radius** (the finished 2026-11-19 FO3 and FNV builds, today's
  health by the rules above against the new): FO3 517 converted NPCs, 114
  take Stats from an FO4 template (unchanged), 391 change (370 lower, 21
  higher, median −35); FNV 2,756, 414 templated, 2,335 change (1,794
  lower, 541 higher, median −30). FNV's VMS49 paladins and North Vegas
  fiends (authored level about 1,000) drop from about 10,000 to FNV's 5,050–
  5,180.

<a id="packages"></a>**AI packages (played 2026-10-12: NPCs sandbox, sit
and sleep).** `spike/packages.py` copies a vanilla instance of the
matching FO4 template per FNV type (`PLANS`): Travel (a seat: Sit),
Sandbox, Wander (as Sandbox), Sleep, Eat, Guard ([Sandbox or
Travel](#guard-goes-to-its-post)), Patrol,
Follow (FollowNPC), UseItemAt a seat (Sit), Dialogue with the player
(ForceGreet). The copy takes FNV's first input, schedule, conditions and
shared PKDT flags, and drops its owner quest and scripts. A Dialogue package
aimed at another NPC (2026-10-31: Captain Parker arresting Keith, Jerry's
poetry, Jean-Baptiste greeting Cass) becomes a Travel near its target, within
FNV's distance (PTDT count; 0 keeps the template's radius). Its fragments
(`F3NV_DialoguePackage`) start the topic's chat scene (`TES4Chat_<topic>`,
built as a script's StartConversation is) when the actor arrives. They do so
once per package start, as FO4 repeats a current package's OnEnd. These had
been left out ("dialogue not with the player"). The build log
counts each left-out package by reason. In the first region build 45 of
110 converted; 49 waited on quests not built (VFreeformGoodsprings, VMS16,
nVPrimmDeputyConv: Trudy, Joe Cobb, Ringo, Sunny, McGee), which
[quest scope](#quest-scope) now builds.
- <a id="npc-chat-wait"></a>**An NPC chat goes to its Wait Location first
  (built 2026-11-24, not played).** The GECK's Dialogue Package page: the
  actor moves to the Wait Location (PLDT); with a Trigger Location (PLD2)
  it waits there until the *target* is inside it; then it moves toward the
  target and talks at the Activate Distance (PTDT count, 0: 150). The chat
  was a Travel toward the target within that distance, so Amata's
  `CG03AmataTurnInTest` (wait at the turn-in marker by Mr. Brotch's desk,
  trigger Brotch's chair, distance 500) talked from her desk, before she
  reached his. Now a chat with a Wait Location is a Travel to it
  (`Packages._talk_to`), and its arrival runs
  `TES4Polyfill.ChatArrived`: wait, while the package stays current, for
  the target in the Trigger Location (`InWalkArea` with the target as
  subject; radius 0 on a reference means within its length, FO3's chairs
  `CG02ButchTalkTo*`/`CG03*TurnInTest`), walk up with `PathToReference`
  beyond the Activate Distance (Always Run: run), play the chat, return
  once it ends. A chat with no Wait Location still travels to its target.
  A chat with no topic says HELLO (`scripts_falloutnv.chat_topic`): the
  GECK's StartConversation page says a topic replaces the default greeting,
  and FO3's topic-less chats were written for it (BrockTalkBelle; 104 of
  FO3's 118 have the speaker's lines in HELLO, and the other 14 are listed
  by no NPC). They were left out as "dialogue topic not named" (FO3 118,
  Broken Steel 4). They play `TES4Chat_HELLO`, which also holds other
  quests' HELLO lines for those speakers ([chat-quests](#chat-quests)).
  FO3: 139 of 204 NPC chats have a Wait Location, 75 a Trigger; 36 wait
  farther from their target than the Activate Distance (bar servers,
  `CG04GuardsRichardsToKendall`). FNV: 9 of 39 (7 near the editor
  location).
- <a id="seat-packages"></a>**A package at one seat sits in it (built
  2026-12-01, after play; not yet played).** In FO3's birthday party
  (CG02) the guests got up and wandered, and Butch's sweetroll grab came
  while he pathed around the room. FO3 keeps them seated:
  - *NPC chats at a seat.* `CG02ButchTalkToWally`/`TalkToPaul` wait at
    `CG02ButchChairREF` and talk to `CG02PaulWallyChairREF`, the facing
    seat of the same booth, 99 units off (Activate Distance 300), so FO3
    plays them seated. They were Travels to the chair, which stood Butch
    up each time. A chat whose Wait Location is a seat is now a Sit in it
    (`Packages._seat`, `SEATED_PLANS`); a Sit never arrives, so its chat
    starts as the package begins (`TES4ChatSeated`: `F3NV_DialoguePackage`
    and the generated `PF_` OnBegin), once the actor sits (`GetSitState`
    3). FO3: `CG02ButchTalkToWally`, `CG02ButchTalkToPaul`,
    `CG04AmataInterrogationStart`, `MS01KitchenDialog`,
    `CG03DadTalktoJonas`; FNV: `VMS21NeroCachinoExecution`,
    `VMS21BigSalCachinoExecution`.
  - *A chat that turns its own condition off.* Butch's chats set
    `TSWally`/`TSPaul` to 1 in their OnBegin, and their conditions need
    them at 0. FO4 dropped each within 0.2–2.2 s, and `ChatArrived` gave
    up as the package changed, so in the 2026-12-01 play neither chat ever
    played. FNV re-checks a running package only when forced, when the
    game hour changes, or every 20 s (`HighProcess::CanProcessActor`
    0x8DA670 sets its timer to 20.0 and runs `LowProcess::CanProcessActor`
    when it runs out), so FO3 kept the chat until it talked.
    `ChatArrived` now runs until 20 s after its package stopped being the
    actor's.
  - *Eat at one seat.* An FO3/FNV Eat (type 3) at a seat reference was
    FO4's Eat, which picks its own seat near the spot: Stanley's
    `CG02PartySitStanley` (at `CG02DinerStool1`) sat on
    `CG02DinerStool2`, the seat of Dad's `CG02PartySitDad`. It was a Sit
    in that seat for one build (2026-12-01), which kept the actor seated
    but never ate: only the Eat procedure sets the used item FO4's
    `FurnitureIdleEatingRoot` asks for
    ([seated eat](fo4_idles.md#seated-eat)).
  - *Now (built 2026-12-01, not played)* an Eat near one seat with radius 0
    stays FO4's Eat, its **Chair Object** (input 1) that seat as a specific
    reference and **Allow Wandering?** off (`Packages._chair`,
    `_stay_seated`). Create Fake Food is on in the copied instance. A radius
    takes any chair within it (GECK), so those keep "any chair" and
    wandering. FO3 73 of the 77 seat Eats, FNV 19 of 20.
  - *Chairs allow eating.* Every converted chair (slots 11-14) carries
    `AnimFurnAllowEating` beside its seat keywords
    (`furniture.CHAIR_KEYWORDS`), as 98 vanilla NPC seats do; without it
    `EatingInFurniture` never passes. A chair's meal is FO4's (the hand
    cup), not FO3's clip. Stools already had it. This also lets a
    sandboxer allowed to eat (`ALLOWS`) eat in a converted chair: FO3 107
    chair FURN, 3,102 placed; FNV 114, 3,237.
- **An NPC chat with package scripts of its own now talks (built
  2026-11-24, not played).** Its fragments are its own `PF_` script, not
  `F3NV_DialoguePackage`, and nothing started the chat: FO3 21 such chats
  (`CG02ButchTalkToWally`, `MS08ArgueWithAnna`, `MQ06ElderTalktoLi`, ...),
  FNV 1 (`VStripSS1FemDialPack06`). `package_events.package_hooks` gives
  it an OnEnd, whose first lines run the same `ChatArrived`
  (`chat_arrival`); the OnEnd's own body runs after the chat, as FO3 ends
  the package once it has talked.
- **A Travel to a linked seat sits (built 2026-11-09, not played).**
  Nipton's crucified stood under their crosses: `vNiptonSurvivorCrucifixTravel*`
  travel to the actor's linked reference (PLDT 6), an `NVCrucifixFurniture`
  reference, and FNV sits them there (`NiptonCrucifiedVictimScript` tests
  `GetSitting == 3`). Only a near-reference Travel to a seat became Sit. Now a
  Travel to the linked reference becomes a Sit at the linked reference when
  every placed actor running it links to a seat (`linked_by_package`): 33 FNV
  packages (the crucified, Nelson and TecMine hostages, Cottonwood slaves,
  Atomic Wrangler and Kings wall leans, two linked sleeps). Shared defaults
  (`DefaultTravelToLinkedPackage`) keep the Travel. The crucifix's own
  marker and pose: [crucifix](#crucifix).
- <a id="guard-goes-to-its-post"></a>**A Guard goes to its post (built
  2026-11-19, not played).** FO3's CG02 radroach (`CG02RadroachREF`, the
  BB-gun range in `Vault101d`) stayed in the corner it is enabled in. Its
  only package, `CG02RadroachGuard`, is a Guard at `CG02RadroachGuardMarker`
  (radius 180), about 300 units out of the corner; Aggression 0, so it
  never comes for the player. The GECK's Guard Package page: the actor
  "will move to the Guard Location when the package starts", and with a
  radius it wanders within it. Our copy was a HoldPosition, and FO4's
  HoldPosition acts only in combat: the Skyrim CK wiki calls its procedure
  "used exclusively as a Combat Interrupt Override Package" that does not
  restrain movement out of combat, and all 128 of Fallout4.esm's
  HoldPosition instances carry interrupt override Combat, none on an NPC's
  own package list (70 on NPC combat override lists, 336 on alias ones,
  7 alias packages). So every converted Guard stood where it was placed.
  - *Now* (`packages.stay`): a Guard with a radius is a Sandbox there that
    only wanders (`GUARD_NO_FLAGS`: FO4's eat, sleep, talk, idle-marker and
    seat Allows off); with none, a Travel to it. Its combat override copy
    for Continue During Combat ([below](#combat-override)) stays a
    HoldPosition. An Ambush with radius 0 had the same HoldPosition and is
    now a Travel; an Ambush with a radius was already a Sandbox.
  - *Reach.* FO3 has 172 Guards (105 with a radius), FNV 175 (67).
    Of the placed actors whose Guard names a reference, 108 of 136 in FO3
    and 39 of 64 in FNV start outside its radius (93 and 32 by more than
    256 units), so they walk to their posts now. Ambush with radius 0: 1
    FO3, 10 FNV. No FormID moved: each copy keeps its id, only its
    template changes.
  - *The roach's corner is an island.* `Vault101d` has 7 navmeshes and no
    edge links between them in FO3 either; the spawn, the guard marker and
    the patrol markers all lie on the 13-triangle `00056A99`, so the
    player's pathing (the story test's walk) cannot reach the roach in
    either game. The player shoots it from the range.
  - *Not converted.* A Guard's warning and attack (bit 28 clear: FO3 72,
    FNV 61; FO4's Guard procedure, as in `TravelAndGuard`, does the same)
    was not converted before and is not now. A Guard with no location
    (FO3 6, FNV 20) takes it from its target in FNV; ours stands where it
    starts, as before.
- <a id="package-conditions"></a>**Package conditions see the dialogue
  forms (built 2026-11-09, not played).** NPC packages were checked against
  a smaller form map than dialogue lines: references, actors, quests and
  cells only. So 38 of the 85 packages the 1108d build left out failed a
  condition that a line with the same test passes: GetEquipped 7,
  GetActorValue 6 (the doctors' and protectrons' `Variable01` state),
  PlayerInRegion 4, GetItemCount 3, GetHasNote 2, and GetInWorldspace 8
  (the worldspace was not in the map). `condition_forms.condition_map` now
  builds both maps: items FO4 shares, actor values, NPC and creature bases,
  the built cells and worldspaces, perks, radio stations, region globals
  and type keywords. An item a package's condition tests is made on demand
  when the package converts (`condition_items`), as a line's is.
  The map is filled while the actors are made, so a package used to see only
  the NPC and creature bases and packages made before it. In the FO3 build, 46
  packages failed a GetIsCurrentPackage test of a package made later
  (ArmitageMuddyRudder tests ZimmerDrink11x7), and 10 failed a GetDeadCount of
  a creature made later (FFEU02RewardPlayer1, FFEU02DeathClaw). Now
  `Packages.tested` first makes the packages (for the first NPC listing
  each, `_runner`) and actor bases (`Npcs.actor_form`) that a package's
  ABSENT_ZERO tests name. Two packages that test each other stay left out, as
  before. A creature's `made` entry is None while its packages are made, so a
  package testing its own creature doesn't build it twice. No FormIDs move.
  A GetIsRace test reads the race as a line's does
  ([races](fo4_dialogue_gaps.md#races)). No package of either game or its DLC
  has one; Zion Trail's Vault 616 ghouls run nothing but four packages that
  test their own race, so 24 of them had no package at all.
  Lines had the same gap: a package a script starts (`addScriptPackage`, a
  script property) was made after the quest's lines converted, so 10 FO3
  lines on GetIsCurrentPackage were left out (the MS16 Gomez escorts, the
  Clover and RL3 greets, FFE's Dogmeat wait). `condition_map` now runs
  `Packages.tested` over the lines too, once their whole map is built (the
  actors stay with `condition_actors`). The other 32 FO3 lines test packages
  nothing gives an NPC (the Dashwood sneaks, Abraham Washington's meals,
  Cromwell's sermon): no NPC lists them and no script names them, so they
  never play in Fallout 3 either and stay left out.
  The two GetInCell cells left (BigTown `0002ADC4`, RC `0002CD2C`) are empty
  "Dummy Cell" interiors with no references, so the tests really are never
  true.
  GetActorFactionPlayerEnemy (no FO4 function) is FO4's `IsHostileToActor`
  of the player (`conditions.TOWARD_PLAYER`): the Tops gamblers'
  `VTopsGamblerFlee` and Hannigan's runner. Drift: FO4 hostility also
  follows the actor's aggression, not only its faction's reaction.
- <a id="escort"></a>**Escort (built 2026-11-09, not played).** FNV's
  Escort (type 2: lead the PTDT target to the PLDT location, waiting when
  it falls behind by the escort distance) is a copy of Fallout4.esm's
  `RRM01LowRoadEscortPackage01`, an `EscortPlayer` instance with the
  template's defaults and no conditions or scripts (38 vanilla instances
  use that template). The location is Destination, the target Target to
  Escort (`ESCORTED_INPUT`), the distance Distance to Wait for Followers
  (`acquire.escort_wait`). <a id="escort-distance"></a>That distance is the
  package's `PKE2`, which the engine reads for an Escort alone (0x6784C0,
  used at 0x8DF1E0: at least 200, 200 without one); the target's count is a
  leftover it does not use, and we wrote that until #1090. The export drops
  `PKE2`, so it is read from the source plugins. All 42 Escorts of the two
  games and the 11 of their DLC have one, and 40 differ from their count (30
  counts are 0, which left the template distance): Orris
  waits at 600, not 256. An Escort whose target is not a built reference is left
  out (`escort target not built`). The 4 FNV ones are Orris's
  (`VFSOrris*Package`, The Strip).
- <a id="find-furniture"></a>**Find a seat (built 2026-11-18).** `Packages._find`.
  A Find package (type 0) aimed at an object type (PTDT type 2) of
  Furniture (11 in FO3 and FNV) sends the actor to its location to sit in a
  free seat there. It is now a copy of Fallout4.esm's `MS13ColetteSit`, a
  `SitFoundRef` instance: Location from the PLDT, Target Selector
  "Furniture: Chairs" (FO4 object type 27) kept from the instance, as
  vanilla's other 6 `SitFoundRef` packages and `RESitFound` use it. A Find
  aimed at a placed seat (PTDT type 0, a built furniture reference) is a Sit
  in that seat, as a Travel to one is (2026-11-25): FO3's CG02 party seats
  (`CG02SusieSit`, `CG02ChristineSit`, `CG02BeatriceSit` and the two
  `SitNoTalk`) and `MS05SierraBakes` at her stove.
  Since 2026-11-26 (`Packages._found_seat`) a UseItemAt or Find aimed at
  furniture by type (11) or by a FURN base (PTDT type 1) is the same
  `SitFoundRef` copy, a base taking the Target Selector (input 1, an Object
  ID): Oasis's five `MS10*MorningRitual` couches, `CG03DadSit`,
  `Vault101StanleyDEMOSitChair`, `FFER19SupermutantCaptiveCaptured`. A
  terminal counts as a seat (`cell.SEAT_BASES`): FO4's terminals are
  furniture with markers (terminals.py), so `MQ05LiHackingDoor` and
  `MS03EntryMegaton` sit at theirs. Not verified in game.
  - <a id="follow-found"></a>*A Follow of an actor not named by reference
    (2026-11-26).* FO3's free-form encounter Follows (pets and brahmin
    following their owner, `FFER27/79*FollowLeader`, `FFEU17FollowSydney`)
    name their leader by base (PTDT type 1); FO4's FollowNPC takes a
    reference only, and its census shows no Object ID target. They are
    the authored `FindFollow` (`acquire.find_follow`): vanilla
    `SitFoundRef`'s tree with Follow in place of Sit. Find fills the object
    list with the base's actor (made now, `Npcs.actor_form`), a list,
    faction, or Actors: Any for an actor type (`ACTOR_TYPES`), within FNV's
    loaded area when the package has no location; Follow takes that list
    as its target (as Sit takes FoundChairs), with FO3's distance as Min
    Radius. That a Follow procedure accepts an object list is not verified
    in game.
  - <a id="escort-found"></a>*A Find or Escort of an actor not named by
    reference (2026-11-26, an approximation).* FO3's Find of an actor
    (27 entries: Leroy Walker's `MS06AttackTemple` against
    TempleUnionFaction, `CG04AndyFightRoaches`, Janice Kaplinski's and
    Anthony Ling's outings, the free-form encounter finds) has no FO4
    procedure. It is the same `FindFollow`: go to one found and stay near
    it. FO3's Find ends once the actor is found and the next package runs;
    the copy stays until its own schedule or conditions end it. A Find's
    PTDT count is how many to find, so it is no Min Radius. Fights happen
    as in FO3, from faction hostility once the NPC is near. The copy keeps
    the package's fragments (MS06AttackTemple's start unlocks the Temple
    gate). `FFER55EscortSlaves` escorts base FFER55Slave, but FO4's Escort
    takes a reference: the authored `FindEscort` (`acquire.find_escort`)
    finds the escorted within 2,048 of the escort, then Escort takes that
    list, the package's own place as Destination (its first input). Escort's
    17 inputs are laid out as vanilla's
    `DNPrime_EscortPlayerMasterPackageTemplate` (which has an "EscortedActor(s)"
    object list input), with `RR201LiamEscortsToZ114Package`'s distances
    (wait 728, follow 128 to 728). That Escort accepts an object list is not
    verified in game.
  - <a id="any-actor"></a>*Any actor is type 29 in Fallout 3 and 28 in New
    Vegas (2027-01-01, not played).* xEdit's two lists and New Vegas's engine
    (`POTYPE_ACTOR`) agree; only 29 was known. The one package that uses it in
    either game, their DLC and the converted mods is `VFSFreesideThugPackage`:
    the thugs `VFSThugSpawningScript` places in Freeside look for anyone
    within 2,000 units, and had no other package but one to flee.
  - Still left out: a Find or Escort of an actor by base or type
    (FFER05/15/73 FindDeadBrahmin, `JaniceKaplinskiFindNPC*`,
    `FFER55EscortSlaves`: 29 entries). FO3's Find goes to the actor and
    completes; no FO4 procedure found takes a found actor and completes
    there, and Escort's target input is a single reference.
  The GECK's Find Package page: the actor goes to its location, finds up to
  Count targets and activates each (an object is picked up, a door opened, a
  chair sat in, an NPC talked to, a creature attacked); out of targets, it
  wanders near the location for the rest of the package (2026-11-25):
  - A Find of a built door or activator copies vanilla's `Min03RonnieOpenDoor`
    (`Activate` template, Target and NumToActivate): Simone Cameron's three
    Temple gate packages, Ahzrukhal's radio.
  - A Find with no target is a Sandbox at its location
    (`germHQAlarmFind`, `NurseGravesStartPosition`, `ArmitageSleep22x8`).
  - <a id="find-talks"></a>A Find of the player or a placed actor is read as
    the Dialogue package it acts as (`scripts_falloutnv.find_talks`, in both
    stages: `packages.talking_packs`, `context_setup.script_records`). Of the
    player, a SayTo of GREETING (the walk-up greeting): FantasiaFindPC,
    CherryFindPC, MS08RailroadFindPlayer, FFEU02/05GreetPlayer. Of an NPC, a
    chat with no topic, which says HELLO
    ([npc-chat-wait](#npc-chat-wait)): Rivet City's security relief shifts,
    PaulieCantelliFindCindy20, FatherCliffordFindDiego, CJYoungRunAway,
    CherryStealKey. A Find's count is a number of targets, not a distance,
    so it is dropped.
  - Scratch FO3 build: `find target not furniture` 54 → 32 (Activate 4,
    Sandbox 3, walk-up 5, chats 10); 816 lines testing GetIsCurrentPackage
    of these packages now convert (lines left out 9,391 → 8,585); no FormID
    moves under the same ledger.
  - <a id="find-items"></a>A Find of an item picks it up (2026-11-25).
    FO3 has 18, and their end scripts move quests on (`MS14.StealDukovKey`,
    Dogmeat's `Find`, the Evergreen Mills slaves' state). These never ran
    while the packages were left out.
    - Aimed at a placed item (`Packages.carried`, an item type of
      `CARRIED`): a copy of vanilla's only Acquire on a placed item,
      `RR102DeaconGrabsPrototypePackage` (000E9876). It is a self-contained
      Stacked → Acquire tree whose input is the reference, and whose Acquire
      has Success Completes Package. This covers Crowley's T-51b helmet and
      armor (`MS14CrowleyGet*`).
    - Aimed at an item by form (PTDT type 1, an item `Items.item` builds)
      or a carried object type (type 2, `acquire.OBJECT_TYPES`): the
      authored `FindAcquire` (`fo4_import/spike/acquire.py`). FO4 ships no
      template for this. Its tree is vanilla `SitFoundRef`'s with Acquire
      in place of Sit: a Sequence of a Simultaneous (Find, and Travel then
      Sandbox at the location) and an Acquire.
      - Find fills the object list (input 2), and Acquire takes it. The
        Skyrim CK wiki's Acquire page says its Target is "usually an
        ObjectList filled by a Find procedure".
      - Acquire alone has Success Completes Package, so the package ends
        and the converted OnEnd runs once the count is picked up.
      - Find gets SearchOwnerInventory and RandomizeList false.
      - The Sandbox gets every Allow, as FO3 wanders at the location.
      - The count is PTDT's count, at least 1. FO3's Allow Stealing (0x400)
        sets Acquire's AllowStealing and AllowPickpocket; Allow Killing
        (0x200) sets AllowKilling.
      - Object types differ between the games (FO3 Ammo 13 is FO4's 12;
        Alchemy 17 is 14; Food 18 is 15). `OBJECT_TYPES` maps every carried
        one from xEdit's two `wbObjectTypeEnum`s. `WEAPON_TYPES` is its
        weapon subset.
      - Input layout: PKC2 values name a data input by its UNAM index
        (xEdit `wbDefinitionsFO4.pas`, Data Input Indexes; 255 is unbound).
        Read from `SitFoundRef`, `CommandMode_Activate` and
        `DogmeatIntroGarageFetchWaitAtItem`.
    - Scratch FO3 build: `find target not furniture or an item` 32 → 14
      (2 Acquire, 16 FindAcquire). Package fragments rose 523 → 538, and
      once-a-day factions 94 → 100. Records went up 24, and no FormID moved
      under the same ledger.
    - Not yet confirmed in game. `FantasiaStealKey`'s key is in nobody's
      authored inventory (a script gives it to Dukov), so its Find may find
      nothing, as in FO3.
  A Find aimed at anything else is still left out (`find target not
  furniture or an item`): NPCs by type or
  list, creature and NPC bases, a faction, and
  `FFER19SupermutantCaptiveCaptured`'s furniture base (Object ID), which no
  vanilla FO4 package aims at with a FURN.
  - *Found by* the FO3 tutorial case `cg03_sit`: every Find was left out
    (`type Find`), so in CG03 Amata, Paul and Wally never went to their
    desks (`CG03AmataSitInClass`, `CG03*GoToClass`, `CG03*TakeTest`:
    furniture within 350 units of the classroom marker 01EFFF). Stage 60
    needs all five students seated, so the G.O.A.T. never started.
- **Every package left out is in the readiness report.** `Packages.package`
  adds one `PACKAGE_LEFT_OUT` entry per left-out package, owner the FNV
  package, detail `<EditorID> (<why>)`, beside the per-NPC entries
  (`for_npc`). The 9 left out only through a script property
  (`write_pending`) now have a cause in the behavior audit.
- **The month.** Form version 122+ records store PSDT's month one higher
  (xEdit `wbPackagePSDTMonthValueToStr`): Any is 0, as in all vanilla
  packages of that version; −1 in older ones. Writing FNV's −1 made every
  package's schedule fail, so no NPC moved: this hid the fixes below until
  it was found. The minute is −1 (242 of vanilla's 252 timed schedules),
  the duration FNV's hours × 60.
- **Places.** NPC packages see the exterior block's references and every
  built cell (FNV's "in cell"); seats are every FURN reference in the build.
  An in-cell Sleep goes to a bed in that cell the NPC owns, else an unowned
  one (`_bed`, FNV's choice), as a near-reference Sleep: with the cell
  alone Chet and Easy Pete stopped at the door.
- <a id="in-cell-places"></a>**In-cell places (built 2026-10-16, played
  2026-10-17: Chet walks his store).** NPCs with an FNV "in cell" package stood still or bunched up
  in cells whose navmesh doesn't cover the cell's origin: Chet in the
  General Store and the Vikki and Vance residents in a corner. The Prospector Saloon, whose navmesh covers the
  origin, worked. So such a package now becomes "near reference": the
  cell's built reference nearest the middle of its navmesh's bounds, with
  a radius reaching the navmesh's farthest vertex (`Packages._in_cell`).
  Without a navmesh or a built reference, the in-cell location is kept.
  - *Persistent anchors.* The first anchors were the nearest reference of
    any kind (a mannequin in the casino). Chet then moved, but the casino
    residents bunched at the casino door: FO4 keeps a non-persistent
    reference unloaded while its cell is, so while the player was outside
    the package had no place and the residents fell to their next one
    (FNV's DefaultSandboxLinkedMarker1024, to markers in their Primm
    houses), heading out the door. The CK makes a reference a package
    points at persistent; the anchor is now a persistent reference (flagged,
    or a teleport door) when the cell has one.
- <a id="sandbox-allows"></a>**Sandbox switches (built and played
  2026-10-17: the casino residents spread out).** Every Sandbox copy came from one vanilla instance,
  MinutemenRadioOperatorSandboxDefault, whose Allow inputs leave only
  conversation and wandering on (eating, sleeping, idle markers, sitting
  and special furniture off). The Primm residents, who sandbox with their
  weapons drawn (FNV general flag 0x800000, Weapon Drawn in both games),
  then had nothing to do and stood where they were: at the casino door,
  inside the anchor's radius, in the save. FNV authors these per package as
  type-specific No flags (No Eating 0x1, No Sleeping 0x2, No Conversation
  0x4, No Idle Markers 0x8, No Furniture 0x10, No Wandering 0x20, xEdit
  `wbDefinitionsFNV`), so an FNV Sandbox or Wander now sets each FO4 Allow
  input to the negation of its flag (`ALLOWS`; No Furniture covers Allow
  Sitting and Allow Special Furniture). The inputs are found by the
  Sandbox template's data names (`value_slots`), not by position.
- <a id="greet-trigger"></a>**A force greet waits for its trigger (built
  2026-10-19, played 2026-10-21).** A ForceGreet copy kept vanilla's Target
  Trigger Location (near its editor location, 250), so FNV's trigger was
  lost: the Primm warning trooper (`PrimmWarningPackage`) reacted only
  within 250 units of his post. FNV's Dialogue package names it as PLD2
  (210 FNV packages), the second location input of FO4's ForceGreet
  template (`Packages._trigger`, as the Skyrim side's `_greet_at_place`).
  The trooper's is near `PrimmWarningMarker` with radius 0: a trigger box
  (XPRM half extents 2,513 by 1,875, centred about 415 units from him).
  FO4 has no "inside a box" location, so a box with radius 0 reaches its
  smaller half extent (1,875): he runs out once the player is within it.
  The leash (player, 5,000) and the greet distance (player, 200) stay
  vanilla's.
  - *No trigger location (built 2026-11-01, not yet played).* 200 of FNV's
    293 player Dialogue packages have no PLD2: FNV then sends the actor
    for the target at once, once at its Wait Location (GECK Dialogue
    Package). They kept the template's trigger, near the actor's editor
    location within 250, so the greet waited for the player to come that
    close: Ringo (`GSRingoDialoguePackage`, editor spot 270 units inside
    the gas station door) sat on while the player stood at the door. The
    trigger is now near the player (always met), its radius FNV's Activate
    Distance, or 150 (iActivatePickLength) where that is 0. Vanilla's own
    force greets use moving triggers too (21 near self of 217).
  - <a id="greet-wait"></a>*Wait where the actor is (2026-11-04, not yet
    played).* The same packages kept their NPC Wait Location (the first
    input) at the template's near package start location. Ringo's last
    line runs `SunnyRef.MoveTo SunnySpawnMarker`, then
    `AddScriptPackage SunnyTriggerGunfightDialoguePackage`; the package
    started (207.56 s) before she loaded inside the gas station (207.69 s),
    so its start location was outside. Her first greet inside opened no
    talk (initiateStart at 214.09 s with no greeting line), and the force
    greet walked her back out to that spot, where she greeted the player.
    FNV sends such an actor for its target at once, so the wait location
    of an FNV Dialogue package with no PLDT is now near self, radius 0
    (`Packages._at`), as 8 of Fallout4.esm's 217 force greets set it. Why
    her first greet opened nothing is not known: the trace shows no starter
    line beginning.
- <a id="greet-in-trigger"></a>**Greet only once the player is in the
  trigger (built 2026-11-16, not yet played).** Fallout4.esm's ForceGreet
  template (00017BAB) greets three ways: the player detected inside the
  Target Trigger Location (data 0x2), the same without detection, or the NPC
  already within the Forcegreet Distance (data 0x5) of the player, with no
  trigger test. FO3's Dad (`CG02DadToInsideTargetRange`: wait at
  `CG02DadTargetRangeInsideMarker`, trigger the player within 150 of it)
  stood beside the player after the BB gun, so the third branch greeted at
  once (0.3 s after "C'mon!") and his parked copy then held him there; the
  player stood about 835 units from the marker. FO3/FNV greet only once
  the target is inside the trigger, so every converted ForceGreet now uses
  `F3NV_ForceGreetInTrigger` (`greet_template`), a copy whose third branch
  also tests the trigger. A package with no FO3/FNV trigger keeps one near
  the player, always met, so it greets as before.
- <a id="greet-hold"></a>**Held at their placed spot until the script's
  greet (built 2026-11-01, not yet played).** In FNV, Ringo stands at his
  editor spot facing the gas station door when the player walks in; on
  FO4 his 6-22h sandbox put him in a chair, and the greet's walk from there
  read as nothing happening. 54 FNV Dialogue packages wait near the
  actor's editor location (PLDT 3); scripts add 2 of them by
  AddScriptPackage (Ringo's `GSRingoDialogueTriggerScript`, the Fort's
  `FortArrivalTriggerScript` greeter). Three more calls
  (`HouseOuterSecret02SCRIPT`, `VFSOrrisThugScript`,
  `VFSLocalVictimScript`) are commented out and are skipped.
  - `script_packages.held_actors` finds them with the Skyrim side's
    `build_script_assigned_packages` (SCPT, INFO and quest stage scripts,
    comments stripped; a bare call names the script's own actor) and maps
    each through `actor_refs`; an actor outside the build is counted
    (`held actor outside the build`).
  - Each gets a forced reference alias on `FNV_TES4ScriptPackages`, after
    its package aliases, running Fallout4.esm's `DefaultStayAtEditorLocation`
    (00003641: Travel near the editor location, radius 0, no conditions;
    vanilla's "stay at editor location" packages are 39 such Travels). No
    new record.
  - `F3NV_ScriptPackages.Add` and `Remove` clear the actor's hold
    (`Unhold`, over the `Holds` aliases) before its script package runs.
  - Drift: FNV's own packages (Ringo's sandbox and sleep) run until the
    trigger; here the actor stands at the spot from game start. The Fort
    greeter's own sandbox already stays within 128 of his. A save made
    before this build keeps the quest without the new aliases.
  - *Greet distance (tried and reverted 2026-10-19).* FNV's Dialogue
    package keeps its Activate Distance in PTDT's count ("how close to
    the target the actor needs to be before initiating dialogue", GECK;
    239 of FNV's 293 player Dialogue packages set one, 256, 512 and 1,024
    commonest). FO4's ForceGreet has a Forcegreet Distance, its third
    location input (near PlayerRef; 122 of vanilla's 217 instances use
    225, 3 use 1,000). Given FNV's count, the Primm trooper ran out, showed
    his "..." prompt at 1,024 units and never spoke (played): FO4 stops the
    actor at that distance but starts the conversation only once the
    player is in talking range. FNV pulls the player into dialogue from
    the activate distance; FO4 does not, so the template's 200 stays.
    *Repeated and fixed 2026-11-04.* FNV's count came back as the greet
    distance (so Sunny would greet from FNV's 512), and the trooper again
    ran up and stopped (played). The distance is now FNV's count capped at
    225 (`packages.TALK_REACH`: 122 of vanilla's 217 force greets; FO4's
    `fAIInDialogueModeWithPlayerDistance` is 250, `fAIDialogueDistance`
    170). Not yet played.
- <a id="hit-proof"></a>**Actors a script keeps alive (built 2026-10-19,
  played 2026-10-21).** Six FNV scripts reset their actor's health in an
  OnHit block (`ResetHealth`), used by 7 actors: Sunny's Well 3 geckos and
  the settler fighting them (`VFreeformGoodspringsGeckoWell3DeathSCRIPT`,
  `VCG02GSSettlerSCRIPT`: neither dies until the player, Sunny or Cheyenne
  hits a gecko), Doc Mitchell during his intro, Max and Stacey, the VMS18
  assassin and a child. FNV runs OnHit before the hit can kill; FO4's
  Papyrus OnHit is queued after the damage, so the converted reset came
  too late: one or two hits killed a 20-health gecko, the settler then
  had no package (his three wait on objective 50) and went on to Well 2
  (played 2026-10-19: the geckos were dead when the player arrived). These
  actors are now Protected (ACBS 0x800, `actor_data.hit_proof`): only the
  player kills them; anyone else's hits leave them in bleedout. The script
  still runs.
  - *Protected for good was wrong (played 2026-11-29).* Once the player
    hit a gecko, Sunny's and Cheyenne's killing hits only sent the geckos
    into bleedout. Bleedout ends at full health, so the gecko's health
    "refilled" 3-4 times (it read -9.1, -11.1 and -9.7 in the hit trace
    and lived). Now the converted OnHit ends with
    `TES4Polyfill.KeepAlive` (`target.kept_alive`, wherever the body resets
    its own health, `target.HEALTH_RESET`). *Corrected 2026-11-29 (played on
    0.19):* checking for no health after the hit never fired, because FO4
    refills a Protected creature on a killing hit before the queued OnHit runs
    (Cheyenne's bite read 1.8 then 20/20 at 899 s). The OnHit now marks each
    hit it resets (`TES4Kept`); a hit it resets keeps the actor Protected, any
    other drops Protected, so the next killing hit kills, as in FNV. Not yet
    played. For the six scripts:
    - Max and the generic child reset every hit, so they never die this way.
    - The VMS18 assassin can die once Chauncey is dead.
    - The settler and the geckos can die once anyone hits a gecko.
    - Doc can die to anyone but the player (his block filters on Player).
    The settler fighting the geckos with his cleaver is FNV's own setup. Not
    yet played.
- <a id="package-flags"></a>**Package flags (built 2026-10-19, not yet
  played).** Bit meanings from xEdit's `wbPackageFlags` (one table, per
  game), xNVSE/JIP `kPackageFlag_*`, the GECK wiki and the Skyrim CK
  wiki's Package Flags page (FO4 shares Skyrim's); counts are FNV's 4,163
  packages and Fallout4.esm's 3,828.
  - *Behavior flags.* FNV's PKDT "Fallout Behavior Flags" (Hellos To
    Player, Random Conversations, Observe Combat, Greet Corpse, Reaction To
    Player Actions, Friendly Fire Comments, Aggro Radius, Idle Chatter) are
    FO4's PKDT Interrupt Flags bit for bit (xEdit names them alike). They
    count only when general flag 0x1000 is set (xEdit: Skip Fallout
    Behavior; the GECK's checkbox is "Enable Fallout Behavior"): all 812
    FNV packages with authored nonzero behavior flags set it, and the
    2,500 without it hold 0 or uninitialized 0xCDCD (276 FO3 leftovers).
    So with 0x1000 FNV's eight bits replace the copy's low byte
    (`_pkdt`); without it the vanilla instance's flags stay. Avoid
    Radiation (0x100, 659) has no FO4 bit.
  - <a id="combat-override"></a>*Continue During Combat (0x4000000, 399).*
    FNV keeps running the package in combat, fighting as it goes. FO4 has
    no such flag; its mechanism is an NPC's Combat Override Package List
    (ECOR, a form list): in combat the first valid package there runs
    instead of combat AI. That fits a hold: the Skyrim CK wiki says a
    HoldPosition there keeps the actor fighting inside its radius, while
    a Travel there stops the actor attacking. So an FNV Guard with the
    flag (87 packages) gets a second, HoldPosition copy with interrupt override
    Combat (4, as all 14 packages on vanilla's 9 override lists) and
    without fragments, and its NPC gets an ECOR list of them
    (`Packages.combat_list`; ids hashed from the FNV package and NPC). The
    other types (Travel 153, UseWeapon 43, Follow 57, Patrol 32 ...) stay
    drift: they drop the flag and fall to FO4's combat AI (Patrol and
    creatures since 2026-11-30: [below](#combat-patrol)).
    Only FNV Guards qualify, not every HoldPosition copy:
    the Goodsprings settlers' cowering flee (`GoodspringsFleePackage`, a
    HoldPosition with the Cowardly script) carries the flag too, and a
    combat copy without that script would have them fight. That script
    (`F3NV_CowerPackage`) sets Confidence to 0 with `SetValue` and puts the
    old value back at the end. Until 2026-11-18 it used `ModValue`, which
    FO4 refuses on Confidence ("cannot be modified in scripts", found by the
    stage sweep in `VMS16b`), so nobody cowered. Vanilla only ever calls
    `SetValue` on Confidence.
  - <a id="combat-patrol"></a>*Use Weapon, Patrol and creatures (built
    2026-11-30, not played).*
    - **Which types FNV honors.** `LowProcess::ShouldUseCombatControllerForPackage`
      (FalloutNV.exe 0x9078d0, decompiled) reads the flag only on types 0, 1,
      6, 7, 13, 14 and 17: Find, Follow, Travel, Accompany, Patrol, Guard
      and 17. Use Weapon (16) always answers false, and the GECK's Use
      Weapon page says "Continue During Combat: Invalid". So the flag on
      FNV's 43 Use Weapon packages does nothing, and they get no override:
      an FO4 one would have the actor ignore whoever attacks it.
    - **What an FO4 override does.** Of Fallout4.exe 1.11.240's 37 package
      procedures only `BGSProcedureHoldPosition` returns true from vtable
      slot 25 (0x72f400; the procedure tree reads it at 0x74a070). What
      reads the tree's answer was not traced; it agrees with the Skyrim CK
      wiki: "with a handful of exceptions (such as the Hold Position
      Package), most combat override packages completely preempt combat".
      Vanilla's 2 Patrol overrides of 172 both move an actor instead of
      fighting (a hiding deathclaw, Concord's boss drawing the player out).
    - **Patrol.** A fighter on an FO4 override Patrol would walk and not
      shoot (47 of Broken Steel's 51 patrol runners are such fighters), so
      only an actor whose AI data says Cowardly (Confidence 0), which never
      fights, gets its Patrol as an override copy. A coward whose AI data
      comes from a leveled list gets none: the record's own value is not
      the one used. Fighters' patrols stay drift, like Travel and Follow.
    - **Creatures.** A plain creature's list is written like an NPC's; a
      template creature already had one (`Npcs._packages`). FO4's
      HoldPosition is ignored by actors with no ranged attack (Skyrim CK
      wiki), so a melee creature's Guard still chases.
    - **`DefaultCombatMasterPackage`** (0x042240). 1,238 of vanilla's 1,339
      override lists are `DefaultCombatMasterPackageList`, which holds only
      it. It acts only on an actor linked by a `DMP_Combat_*` keyword
      (`HasLinkedRef`), and FNV links have no keyword, so no converted
      actor can use it. The human bodies carry no override list, so NPCs
      never had it; stand-ins that carry it keep it (137 actors in the
      2026-11-29 FalloutNV.esm, 148 in Fallout3.esm), and dogs keep
      Dogmeat's (60 and 24), which tests `CurrentCompanionFaction`. Our own
      lists end with it, as 4 vanilla lists of several packages do
      (Bloodbug, Min02, DN017, DN079); the others leave it out.
  - <a id="once-per-day"></a>*Once Per Day (0x400) on a quest-gated
    package (2026-11-16, after play: FO3's Andy never cut the cake).* FO4
    takes such a package for a moment and drops it: `CG02AndyCutCake`
    (`GetStageDone CG02 15`) began at stage 15 and its OnChange fired 0.3 s
    later with Andy back on his hold package, so its OnEnd (the cake's cut
    animation) never ran. The Skyrim path found the same with Oblivion's
    `CGRenoteOpenSecretDoor` (`tes5_import/packages/converter.py`): the
    daily latch counts as spent for an actor loaded since the game began,
    while the quest test already scopes when the package may run. A package
    with any quest test (`QUEST_TESTS`, `quest_gated`) now drops the flag;
    an ungated routine keeps it.
    NPC-to-NPC Dialogue packages (2026-11-18, the FO3 tutorial case) were
    left out of `day_marked`, so dropping the flag left nothing to stop a
    repeat. FO4 restarts the Travel each time the chat scene ends, its
    OnEnd starts the chat again, and that cut off the next speaker's scene:
    CG03's `CG03AmataButchConv` (flags 0x1404) replayed Amata's first line
    2 s after Butch's scene began. A quest-gated (`daily`) chat package now
    gets the day faction too: `F3NV_DialoguePackage`'s OnEnd starts the
    chat and then calls `PackageDone`. SayTo packages to the player keep
    their GreetOnce number instead.
  - <a id="flee-runs"></a>*A flee always runs (2026-11-24, after play: FO3's
    Holdens walked into Vault101d).* FNV's `FleeProcedure` (0x918600) moves
    a flee-to-place actor with run hard-coded (`Run350(actor, 0x201, 1)`),
    whatever Always Run says, and only 4 of FO3's 8 and 7 of FNV's 15 flee
    packages set Always Run. `_pkdt` writes FNV's flags over the vanilla
    FleeTo/FleeFrom copy, which dropped FO4's Preferred Speed (0x2000), so
    the speed byte was ignored and the actor walked. Vanilla FO4 sets it on
    13 of 14 FleeTo and 6 of 8 FleeFrom packages. Every FNV flee (type 10)
    now gets Preferred Speed Run.
  - *In the region build.* 91 of 197 packages take FNV's behavior flags
    (42 Travel, 18 ForceGreet, 10 Sandbox, 8 HoldPosition ...); 4 Guards
    get combat copies, listed on Trudy and three settlers for the
    Goodsprings gunfight. No existing FormID moved; no other NPC field
    changed.
  - *Renamed (2026-11-29, not played).* Three FNV flags sit on bits FO4
    leaves unnamed but have an FO4 flag of their own (`RENAMED_FLAGS`,
    `_pkdt`). No Idle Anims (0x1000000, 29) is Request Block Idles (0x100).
    Pretend In Combat (0x2000000, 53) is Weapon Drawn (0x800000); FO4 has
    no "act as in combat" flag, so this keeps only the drawn weapon. No
    Warn/Attack Behavior (0x10000000, 250) clears the Aggro Radius
    interrupt (0x40), the same bit FNV's own behavior flags use.
  - *Dropped, no FO4 meaning.* Defensive Combat (0x400000, 158) is
    "Unused" (GECK). Head-Tracking Off (0x100000, 114) is FO4's Ignore
    Combat bit, so it must stay dropped. Recorded in the
    [drift table](fo4_drift.md#recorded).
- <a id="package-styles"></a>**A package's own combat style (built
  2026-11-29, not played).** FNV PACK CNAM is a combat style used while
  the package runs (14 FNV packages). The export writes it as
  `CNAM.CombatStyle`; `Packages._style` maps it through the converted
  styles, and `pack_package` writes FO4's CNAM just before PKCU, where
  Fallout4.esm puts it. A style that does not convert writes none.
- <a id="find-activate"></a>**A Find of containers or flora loots them
  (built 2026-11-29, not played).** FNV's Find on an object type of
  containers (5) or flora (10) activates what it finds: in the decompile
  a container is opened and nothing taken, flora is harvested. 9 FNV
  packages (prospectors, bighorners) were left out as "find target not
  furniture". `acquire.find_activate` is FindAcquire's tree with
  Activate in place of Acquire: Find selects FO4's Containers (4) or
  Flora (9), and Activate takes its list with NumToActivate = PTDT's
  count (at least 1) and Success Completes Package.
- <a id="flee-via"></a>**Flee from a target by way of a place (built
  2026-11-29, not played).** A flee with both a target and a location
  (`VMS49ChaseePackage`, Stacey) was left out. The GECK says such a flee
  goes to the location first. FO4's Flee procedure takes both: input 1
  is the flee-from target, input 2 the flee-to location, as vanilla
  FleeTo (00045837) and FleeFrom (00039A34) fill them. `acquire.flee_via`
  is one Flee procedure with both; PTDT's count is its Distance to Flee.
- <a id="seat-location"></a>**Use Item At a person in a chair (built
  2026-11-29, not played).** `VMS21CachinoSalSit` aims at Big Sal with
  Sit Down (0x2) set and its location on the chair. When the target is no
  seat but the location reference is built furniture, `_seat_at` makes
  it a Sit at that chair. Since 2027-01-01 so does one whose target is no
  reference at all: Anchorage's `DLC02GeneralChaseBriefingStart` aims at
  "object type: none" from the battle map, and its begin script is the only
  thing that lets the briefing start. One aimed at a built door or activator
  is an Activate of it, as a Find is (`_worked`): Sally's
  `DLC05FF01sallyRunToExitPKG` runs to a teleporter. Of the 86 Use Item At
  packages of both games and their DLC these two were the only ones left
  out besides Lonesome Road's three Stealth Boys. Not played.
- **A creature's own packages can name it (2026-11-29, not played).**
  Fisto's packages test `GetIsID VFSFisto`, but the creature's id was
  only set after its packages converted, so the test was left out.
  `Creatures.reserved` derives the same id first (same `derive_formid`
  key, no FormID moves).
- <a id="script-use-weapon"></a>**Script `UseWeapon` (built 2026-11-29,
  not played).** FNV's `<actor>.UseWeapon <weapon> <stand at> <target>
  <volleys> [crouch] [hold] [always hit] [no damage]` has no Papyrus
  equivalent. 8 sites call it: VMS21's Nero, Sal and Cachino, Duke's 4,
  and Archimedes. The script conversion names a Package property after
  the call's arguments minus the target (`TES4UseWeapon_`, numbers kept
  as digits), and `TES4Polyfill.UseWeapon` links the target on the helper
  keyword `F3NV_UseWeaponTarget` (0xC06), then adds the package through
  the [script-package quest](#script-packages). The importer
  (`spike/script_use_weapon.py`) builds one package per distinct call: a
  copy of vanilla's UseWeapon at the stand-at reference, the weapon by
  FNV EditorID, the target as that linked ref, single shots for the
  call's volley count, and the call's Bools. Its OnEnd
  (`F3NV_UseWeaponPackage`) removes the package and clears the link.
  Archimedes' receiver, `ARCHIMEDESMarkerREF2`, is a hidden turret (ACRE
  000E07DD), so it fires as FNV's does. An actor whose stand-in lacks the
  weapon is given it first
  ([built-in weapons](fo4_weapon_routes_plan.md#creature-gear)).
- <a id="follow-distance"></a>**Follow distance (built 2026-10-19, not yet
  played).** FNV's Follow and Accompany keep their distance in PTDT's
  count (125 of 132 Follows and all 14 Accompanies set one, 50 to 768).
  FO4's Follow procedure takes Min Radius ("too close, the follower will
  not walk") and Max Radius ("too far away, the follower will begin
  running"); FNV's follower closes to within its distance, so the
  distance is Min Radius and Max Radius stays the instance's 600 unless
  FNV's distance is farther (`Packages._radii`). Vanilla's 26 FollowNPC
  packages pair them with no fixed ratio (200/500 most often). In the
  region 5 FollowNPCs change (128 to 512).
- <a id="use-weapon"></a>**Use Weapon (built 2026-11-01, not yet played).**
  FNV's 82 Use Weapon packages (PKDT type 16: the Novac nightkin shooting
  McBride's brahmin, Boone's and the Securitrons' scripted shots, the
  Misfits' grenades) were left out as "type UseWeapon". They now copy
  Fallout4.esm's `BoSSceneUseWeapon_PATest` (0x19632E), an instance of
  FO4's UseWeapon template (55 vanilla instances). Inputs: Location from
  FNV's PLDT (`_at`); Weapon to Use from PTDT, a weapon form through
  `items.item()` or a weapon object type (FNV 12/21/22/23 → FO4
  11/20/19/18, each game's xEdit `wbObjectTypeEnum`), else the instance's
  Weapons: Ranged; target from PTD2 (reference or linked reference; a
  reference not built leaves the package out). PKW3 fills the Bools Always
  Hit, Do No Damage, Crouch Reload, Hold When Blocked (FNV flags 0x1,
  0x100, 0x10000, 0x1000000), Volley Fire (Fire Rate 1), Volley Wait
  Min/Max (pause), Volley Shots Min/Max, and Volleys To Fire (bursts, or 0
  for FNV's Repeat Fire). Drift: 0 as "fire without end" follows vanilla's
  gun range packages (Volleys To Fire 0, 75–100 shots), not a documented
  meaning; Head-track stays on as in the instance. The packages are often
  given by script (`AddScriptPackage`), which already builds a package a
  script property names (`Packages.named`).
  A Use Weapon with no target (no PTD2) was left out as "no weapon target"
  (2026-11-25; not yet played). The GECK's Use Weapon page says the actor
  then fires in the direction it faces. These are 10 in FO3:
  - Little Lamplight's `MS01Mine2`–`8`: each kid lays a Frag Mine at its
    marker, its OnBegin adding the mine;
  - the baseball pitcher and batter;
  - `MQ05TaftVictimFiringPKG`.
  Every vanilla FO4 UseWeapon has a target, and the only one aimed at no
  form is `SalemIntroSceneAttack`, at object type NONE (PTDA 2, 0). So a
  missing target becomes that. An authored target other than a reference or
  linked reference is still left out ("weapon target not a reference").
- <a id="combat-style-export"></a>**The export had no combat style values
  (found 2026-11-04 after play; exported, in the 2026-11-05 build, not
  played).** A Goodsprings
  Cave coyote fled and came back. Every one of the 84 FalloutNV.esm styles
  (and the DLCs' 48) exported with its EditorID alone: the Oblivion CSTY
  lines are dropped for FO3/FNV (`superseded_keys`, as FNV lays CSTD out
  differently) and nothing wrote FNV's layout. So every converted style came
  from zeros: Offensive and Defensive 0.0 (FO4's least), Avoid Threat at
  FO4's 0.8. `fo3fnv_export/record_types/combat_style_falloutnv.py` now
  writes CSTD (Oblivion's fields up to byte 80, then FNV's 16-bit flags as
  `CSTD.FalloutFlags`, acrobatic dodge, rushing attack chance and distance),
  CSAD and CSSD (xEdit wbDefinitionsFNV). The flags take their own key
  because the Skyrim side reads `CSTD.Flags` with Oblivion's meanings.
  CSCoyote now converts to Offensive 0.49, Defensive 0.37, Avoid Threat 0
  (FNV's Ignore Threats). Re-exported with `--types CSTY` for FalloutNV.esm
  and the four DLCs that have styles; Fallout3.esm's export is unchanged.
- <a id="script-styles"></a>**Styles scripts give (not built).** `SetCombatStyle` names a style by its EditorID in
  a `CombatStyle` property. No property of that type was ever filled, so every such call passed None: a companion told
  to use melee or ranged weapons (`FollowersCombatStyleMelee`, `FollowersCombatStyleRanged`) kept its old style. The
  property now gets the converted style (`CombatStyles.named`), written when no actor has it. Calls: New Vegas about
  54, Fallout 3 72, Dead Money 8, Honest Hearts 9, Old World Blues 9, Lonesome Road 10, The Pitt 7, Broken Steel 14,
  Point Lookout 21.
- <a id="creature-styles"></a>**A creature's combat style starts from its
  stand-in's (built 2026-11-30, not played).** `spike/creature_styles.py`:
  the fields FNV has no source for come from the stand-in's vanilla style
  instead of `DefaultCombatStyle`, so a deathclaw keeps Charging, its
  throws and its bash multipliers. The key is (FNV style, stand-in style):
  `FNV_<EditorID>_<stand-in style>`, site `FNV CSTY`, key the FNV FormID
  and the stand-in style's EditorID. NPC and package styles keep their ids.
  - *Which creatures.* Modes `stats` and `fnv`, whose body, animations and
    attacks are the stand-in's. `rig` and `speaker` copy
    `EncMolerat01Template` or the protectron only as a vehicle, so they
    keep the default body. A stand-in with no style of its own, or with the
    default, changes nothing.
  - *Ids.* An FNV style that no NPC, package or other creature needs on
    the default body hands its FormID to one pair (the one most creatures
    have), through the ledger's `legacy`. The choice reads the export only,
    so the order actors are made in does not matter.
  - Counts: [G3](fo4_plan_closing_drift.md#g3).
- <a id="combat-styles"></a>**Combat styles (built 2026-10-25, not yet
  played; replaced the 2026-10-19 vanilla-style-by-weapon-restriction
  mapping).** `spike/combat_styles.py`: each FNV CSTY becomes its own FO4
  CSTY (`FNV_<EditorID>`, derive_formid site `FNV CSTY`, key the FNV
  FormID), written when an actor first names it. NPCs and creature
  stand-ins take their traits source's style (creatures replace their
  vanilla stand-in's, e.g. csDeathclaw); an actor with no ZNAM gets FNV's
  form 0x3D `DefaultCombatstyle`, as FalloutNV.exe does (NPC load
  0x603558, creature 0x5f9601, both `0x505000` = lookup 0x3D). The method
  is the Oblivion one ([record_convert_actors.md](../commentary/record_convert_actors.md#combat-styles)):
  invert each FNV per-decision chance onto the FO4 multiplier that gives
  it. Fields FNV has no source for keep Fallout4.esm `DefaultCombatStyle`'s.
  - **FO4's side** (Fallout4.exe 1.11.240 unpacked). Every multiplier
    feeds `lerp(min, max, mult)` (0x101b540, unclamped) of two
    `fCombat*Min/Max` settings; Fallout4.esm overrides none of them.
    TESCombatStyle offsets: CSGD +0x20, CSME +0x50, CSRA +0x78, CSCR +0x7c,
    CSLR +0xa8, CSCV +0xbc, CSFL +0xc0, DATA +0xe0.

    | Chance | Getter | Min–Max | Mult |
    |---|---|---|---|
    | Melee attack | 0x101c700 | 0.025–1.0 (Min read from the image, the dump shows no thunk) | Offensive × group term; × max(Attack/PA Staggered) on a staggered target |
    | Block | 0x101cb52 | **0–0** | Defensive: never blocks in vanilla |
    | Block threat | 0x101cb14 | 0–1 | Defensive |
    | Dodge / avoid / evade threat | 0x101d564 / 534 / 594 | 0–1 | CSGD Dodge / Avoid / Evade |
    | Circle, fallback (Dueling) | 0x101b8a4, 0x101b7e4 | 0–0.75, 0–0.5 | CSCR |
    | Cover search distance | 0x101bf40 | 128–4096 | CSCV; 0 or less takes no cover |
    | Optimal range | 0x101cff0 | three-point 0.1 / 1.0 / 1.5 of 2·mult − 1 (0x101b5a0) | CSLR Range |

    Defensive − Offensive is a stance (0x101b16e, 0x101b1ae) and scales
    the optimal range, so Defensive is capped at Offensive for a style that
    attacks, as in Skyrim. Gun fire waits are `lerp(2.0, 0.0, Offensive)`
    (0x101d8c7): no field of their own for FNV's fire timers.
  - **FNV's side** (GOG FalloutNV.exe; a subagent's trace, the default
    style, attack score and roll re-read). Melee re-decides each AI update:
    attack score A = (Attack% + recoil, knockdown and hand-to-hand bonuses
    + skill base + skill mult × skill/100) × under/not-under-attack mult ×
    (target blocking ? during-block mult : 1) (0x644680); block B = (Block%
    + base + mult × 0.5, skill fixed at 50) × under/not-under mult ×
    fBlockScoreNoShieldMult 0.5 × (target attacking ? 1 : 0.25)
    (0x644580); hold H = max(100 − A − B, fCombatMaxHoldScore 30); one
    `rand() % int(A + B + H)` picks (0x9cc8de). Dodge (melee only, while
    the target swings): D = (Dodge% + fatigue and speed terms) × mult,
    passing `rand() % 100 <= D` (0x644990); direction by three 1–5 draws ×
    fAIDodgeDecisionBase 10: back if back ≥ forward and > side, forward
    only beyond 1.5 × reach, else side on the Left/Right% roll (0x644a70).
    Ranged: take cover re-rolled every 10 s; cover search radius in units;
    range mults scale the weapon's min/max range; weapon restrictions
    divide the other kind's weapon score by 10,000 (0x6461cb). Flags: bit 0
    picks power-attack directions only; Ignore Threats stops threat
    detection; no reader of Acrobatic Dodge% or Melee Alert OK.
  - **The mapping:** Offensive from A's share not under attack, or under
    attack where that is higher (FO4 has one attack chance; since
    2026-11-07, after giant ant workers ran from the player at Ivanpah:
    `CSAntWorker` attacks at 0.1x unless its target attacks, 0.9x then,
    so its Offensive was 0.072 and is now 0.665; every other FNV style
    attacks more not under attack and is unchanged), Defensive
    from B's share under attack (both with weapon skill 50); Attack
    Staggered from the share with the recoil bonus over the share without;
    Power Attack Staggered (PA% + fatigue base + bonus) / (PA% + fatigue
    base); Dodge from the under-attack dodge × the chance a direction is
    taken (exact over the 125 draws, at melee range against a melee
    target), Circle and Fallback from the not-under-attack side and back
    dodges; a Ranged Only style dodges, circles and falls back 0 (FNV's
    ranged procedure never dodges); Ignore Threats writes Avoid and Evade
    0; cover 0 without a take-cover chance, else the radius on 128–4096
    (at least 1e-4, so a radius under 128 still searches); Range Mult from
    FNV's mean range mult; Melee Only scores ranged 1e-4, Ranged Only melee
    and unarmed 1e-4. CSME and CSLR are written at vanilla's commonest
    sizes, 10 and 5 floats.
  - **Values** (all 84 finite): DefaultCombatstyle (2,904 actors) Offensive
    0.49, Defensive 0.37, Dodge 0.53; CSDeathclaw Offensive 0.78,
    Defensive 0.08, Dodge 0.14 (FO4's csDeathclaw: 0.7, 0, 1.0).
  - **Dropped** (drift): per-actor terms (weapon skill at 50, speed and
    fatigue terms: FNV adds `int(CalculateWalkSpeed) × mult + base` and the
    fatigue fraction); fire/wait/hold timers; rushing attacks and
    power-attack direction weights (FO4 takes attacks from the race's
    attack data); combat radius; Max Targeting FOV; flee, stealth-boy and
    ignore-damaging flags; partial take-cover chances. Package-level
    combat styles (FNV PACK CNAM) are not exported, so not carried.
  - **Rushing and fleeing stay dropped (checked 2026-11-08): FO4 has no
    counterpart.** FNV's rushing is one more roll inside its melee approach
    (FalloutNV.exe 0x9cf090: `rand() % 100 < Rushing%`, then the usual
    attack/block/hold contest and a path check). FO4's nearest, CSTY DATA
    Charging (0x08), is not a chance but a whole close-range behaviour
    tree picked instead of Dueling (Fallout4.exe 0x87b816: Flanking, then
    Charging, then Dueling), and CSCR Charge Distance (lerp of
    `fCombatChargingDistanceMin/Max`, 0x101bc50) and its throw, sprint,
    sideswipe and disengage chances act only inside it. 5 of Fallout4.esm's
    112 styles set it (the deathclaws, `csRadStagCharge`,
    `csRaider01RangedPowerArmor`); FNV rushes in 66 of its 84 styles,
    `DefaultCombatstyle` (25%) included, so mapping it would swap every
    NPC's Dueling circle and fallback (from FNV's dodges) for the
    deathclaw tree. Rushing's creature side is already carried: charge
    attacks are kept only for a style that rushes ([creature
    attacks](#creature-attacks)). Fleeing: FO4's CSTY has no flee field
    (FO4 flees by the actor's Confidence, converted from the actor), and
    no style in the FalloutNV.esm, five DLC or Fallout3.esm exports sets
    FNV's only flee field, Flee Based on Personal Survival (CSTD flag 0x4).
  - **Template actors.** FNV keeps ZNAM under Use Traits (0x5fb9c5); the
    FO4 CK wiki puts Combat Style on the AI Data tab, so FO4 inherits it
    with Use AI Data (not confirmed in the exe). A template actor therefore
    gets the style its FNV traits chain reaches as its own ZNAM
    (`npcs._template_style`), which FO4 reads only when AI Data is its
    own; a chain that reaches a leveled list gives none (FNV takes the
    drawn actor's). Whole-map build 2026-10-25: 48 styles; 1,674 plain
    actors and 179 template actors on converted styles (0 template actors
    before `_template_style`), 576 template actors with none and 2 on their
    creature body's vanilla style; the 24 plain NPCs without one are
    holotape and radio speakers. FNV-wide, 924 list-templated actors also
    take AI Data from the list (FO4 then inherits the drawn actor's
    style); 179 keep their own and fight with FO4's default style.
- <a id="creature-attacks"></a>**Creature attacks (built 2026-10-25, not
  yet played).** `spike/creature_attacks.py`: a converted creature keeps
  its stand-in's behaviour graph, so it can only play the attack events its
  race lists; each creature gets its own attack list (ATKR its stand-in's
  attack race, then every one of that race's events), each event kept or
  set to chance 0 by what FNV lets the creature do.
  - **FO4's side** (Fallout4.exe; a subagent's trace, the pick loop
    re-read). BGSAttackData is 0x60 bytes: event +0x10, ATKD from +0x18
    (chance +0x1c, flags +0x28, attack angle +0x2c, strike angle +0x30,
    recovery time +0x44 used as the attack's cooldown). An NPC with ATKR
    merges: its entries whose event the attack race lacks are dropped, then
    the race's entries it lacks are added (0x6ffb2f–0x6ffddc), so a race
    attack is suppressed only by listing it at chance 0; ATKD without ATKR
    is the NPC's alone. The chooser (0xf7b5c0) pools the entries whose
    time-to-hit (the clip's `HitFrame`; continuous 1.5 s) is over 0, whose
    cooldown has passed and whose weight (chance × the style's Attack /
    Power Attack Staggered or Power Attack Blocking mult, 0x101c890) is
    over 0; it picks `r = rand(0, total)` by running sum, then rejects when
    `rand01() > weight` or the cone (|target heading − (facing + attack
    angle)| ≤ strike angle × mult, 0xef3030), reach and path checks fail,
    and picks again from the rest. Power and normal attacks share the pool:
    no separate power roll (fAIPowerAttack* have no readers). Power attacks
    and bashes cost action points and are skipped at 0. Bash attacks are a
    list of their own for blocking; charge attacks also feed the charge
    behaviour.
  - **FNV's side** (FalloutNV.exe). A creature's normal attack is
    AttackLeft or AttackRight by its movement clip's `m:` text key
    (0x9ccb20), the `_A`/`_B` variant uniform (0x48f450); power attacks are
    AttackPower/Forward/Back/Left/RightPower by direction; a group with no
    animation means no attack that time. The hit: reach from CREA RNAM,
    a 35° cone (fCombatHitConeAngle, 0x9a6ae0), damage the creature's own
    attack damage with no power bonus (0x8ae98a skips it for creatures).
  - **The mapping.** Off (chance 0): an attack aimed outside FNV's cone
    (|attack angle| > 35); a power attack when the style's power attack
    chance is 0 or the creature has no power-attack animation (by its
    `.kf` groups); a charge attack when the style has no rushing attack;
    whatever vanilla already disables. Kept: damage mult 1; normal and
    power entries weighted so power attacks take FNV's share of attacks,
    (PA% + Power Attack Fatigue Mod Base + 1) / 100 at full fatigue
    (0x644810), the smaller weight 1 so FO4's acceptance roll never
    rejects; entries uniform within each kind, as FNV's variants are.
  - **Not carried:** FNV's power-attack direction weights (FO4's numbered
    events name no direction), the left/right foot rule, rushing attack
    chance and reach ([creature speed](#creature-speed) did not take
    them up), FO4-only front
    attacks that look like nothing FNV has (the deathclaw's horn ram and
    tail combo pass every test). Unverified: whether converted creatures
    have action points for power attacks.
  - <a id="creature-attack-pace"></a>**Attack pace (tried 2026-12-03 for
    Kendall's ambush, reverted after a run).** FNV paces melee by the
    style: each decision rolls attack A, block B or hold, with hold scored
    max(100 − A − B, fCombatMaxHoldScore) (`combat_styles.melee_shares`),
    and a hold waits HoldTimerMin..Max. FO4 has no hold; its only pace is
    each attack entry's Recovery Time (ATKD field 8, BGSAttackData +0x44),
    a cooldown on that entry alone. The chooser (0xf7b5c0) skips an entry
    while `now − stamp < cooldown` (0xf7b8dd–0xf7b8ee), and after an
    attack sets stamp = now, cooldown = +0x44 (0xf7bbc1–0xf7bbd4). Vanilla
    leaves it 0 on all 8 RadRoachRace attacks.
    - **Tried:** every kept entry waited kept count × FNV's interval (mean
      normal-attack clip + (1 − a − b) / a × mean hold; CSRadroach 0.77 s
      + 0.83 s = 1.6 s, so 8 entries × 1.6 = 12.8 s each). Ranged Only
      styles (CSSD Weapon Restrictions 2: bloatfly, whose 0.5–15.5 s holds
      gave 14.4 s, fire ants, Liberty Prime) were left out.
    - **Why it was reverted.** A per-entry cooldown cannot pace a short
      fight: a creature spends its 8 entries back to back before any wait
      starts (one radroach bit at 87.5, 88.4, 89.2 s). And FO4 was not
      faster to begin with: each radroach bit about once per 2.5 s (three
      together: 14 bites in 16 s, against 15 in 14 s before the change),
      already slower than FO3's 1.6 s. Pace is not why Kendall loses
      ([npc-health](fo4_opening_progression_plan.md#npc-health)).
  - <a id="attack-spells"></a>**Attack spells (built 2026-10-27; the deathclaw knockdown played).** FNV casts a
    creature's unarmed attack effect (CREA EITM, a SPEL; part of the Actor
    Effect List template part) on the unarmed hits of [the attack it
    names](#effect-attacks). The export never
    carried it (217 creatures: radscorpion poison 39, bark scorpions 11,
    cazadores 21, nightstalkers 28, the glowing ones' burst 27, deathclaw
    and bighorner knockdowns 19 and 19, Legion mongrel hamstring 20, golden
    geckos' radiation 10); `attack_spells` reads it from FalloutNV.esm.
    FO4 casts an attack's ATKD spell on its hit: Fallout4.esm's radscorpion
    stings carry `PoisonRadscorpion`, the mole rat's every bite
    `PoisonMolerat` (with the `MS19Infect` disease), so stand-in copies
    poisoned with FO4's numbers, and anything on a mole rat stand-in got its
    infection. A stand-in copy's attacks now cast
    FNV's spell, or none: on `PoisonRadscorpion`'s shape (fire and forget),
    delivered by FNV's range. Poisons and drains are FNV's Touch and land on
    the victim; every knockdown (deathclaw, bighorner, Rex, the mongrel
    hamstring) and the spore and glowing-one bursts are Self, whose script
    pushes its own combat target away. FO4 casts an attack's spell on the
    actor hit whatever its delivery: with the knockdown self-delivered on
    the attack, Quarry Junction's mother and alpha male flung the other
    deathclaws (played 2026-10-27: the player, hit, pushed away its own
    combat target). So a Self spell is written self-delivered and the
    attack carries a touch relay (`FNV_<spell>OnHit`, script
    `F3NV_CastOnAttacker`) that casts it on its caster, the attacker,
    where FNV's script expects to run. With the relay the knockdown landed
    on the player, at the script's raw 20, and on getting up
    the player fell through the ground (played 2026-10-27). FNV does not push
    with n: it pushes with (1 − 0.08 × Agility) × (50 + 10n) of the pushed
    actor, uncapped (60 for n 5 at Agility 5), while Fallout 4's native takes
    the force as given, so an NPC is pushed with a tenth of FNV's force, as
    Fallout 4's physics unit is ten of FNV's (`TES4Polyfill.PushForce`;
    [push units](../reference/fallout_hit_reactions.md#push-units)). Fallout 4 never
    pushes the player by script (every vanilla `PushActorAway` is the
    player's on an NPC; its heavy hits stagger the player), so a converted
    `PushActorAway` is `TES4Polyfill.PushActorAway`: the player is staggered
    by Fallout4.esm's `PerkStagger` (StaggerEffect 2, as the yao guai's and
    Mirelurk King's hits), anyone else pushed (played 2026-10-27: the mother
    and alpha male stagger the player, no deathclaw flung). With `set
    TES4Trace to 1` the relay logs `attack` lines and the push `push` lines. Each detrimental touch value effect on vanilla `crPoisonEffect`
    (damage per second; Health) or `StingwingPoisonEffectNPC` (lowered,
    then recovered) or a copy on its actor value, script effects by
    `script_effects`, magnitudes and durations FNV's. A creature FNV gives
    none loses its stand-in's: mantises the stingwing's poison, mole rats
    and anything on the mole rat its infection, deathclaws without FNV's
    knockdown FO4's `abDeathclawClawsSCRIPT`. Rig Test (bark scorpions
    near Hidden Valley, `OVWestSewers03b`): `FNV_BarkScorpionPoison`,
    `FNV_RadScorpion1Poison`, `FNV_RadScorpion2Poison`, none left out;
    Quarry Junction: the mother and alpha male self-cast
    `FNV_DeathClawKnockback`, other deathclaws and Vault 22c's mantises
    cast none. Mantises kept the
    stingwing's body in `stats` mode; since 2026-10-27 they are an own rig
    (played, [fo4_own_rig.md](fo4_own_rig.md#mantis)). Own-rig races
    write attacks with no spell; a creature with an effect on one gets its
    own list ([own rigs](fo4_own_rig.md)). Template actors take their
    template's list.
  - <a id="effect-attacks"></a>**The attack an effect belongs to (#1115; not
    played).** A creature's EAMT names the one attack animation its effect is
    cast on (255: any). FalloutNV.exe compares it with the group playing when
    the hit lands, and casts nothing on another (the hit's cast and, on a
    miss, 0x899200). Most effects have one: the bark scorpion's poison and
    the radscorpions' are on the forward power attack (93, the sting), the
    glowing ones' burst on the backward one (94), the nightstalkers' poison
    and the golden geckos' radiation on the plain one (92), the deathclaws'
    knockdown on the forward or left one (93, 95), the Legion mongrels'
    hamstring on the left bite (26). Cazadores, Rex and trogs have 255. We
    cast every effect on every attack, so each claw poisoned, each
    deathclaw swipe threw its victim and each glowing one's slap burst.
    - `effect_attacks.effect_of` works out how often FNV plays that attack:
      the power-attack chance times the direction's share (its CSTD chance
      over those of the directions the creature has clips for, as 0x9ce870
      rolls them; all alike when the style does not choose by chance), or for
      a normal attack one in as many as the creature has.
    - `with_effect` puts the spell on FO4 attacks of the same kind (any kind
      when none is kept: the Brahmin body of bighorners has no power attack)
      and weights them to that share. An own rig has FNV's clip, so its own
      attack carries it; on a stand-in the attacks Fallout4.esm gives a spell
      do (the radscorpion's two stings), else as many as the share.
    - A style that never picks the direction never casts the effect.
      `CSNVNightStalker` chooses by chance with 50 left and 50 right, and the
      nightstalker has only a plain and a forward power attack: in
      FalloutNV.esm it never power attacks, so it never poisons. YUP gives
      the plain one 10. Our nightstalkers no longer power attack either
      (`power_share` with the creature's groups).
    - Some scripts switch the style: below half health a spore carrier goes
      from `CSSporeCarrier` (backward 0) to `CSSporeCarrierSuicide` (backward
      100), which is when it bursts. FO4 takes the attack list from the NPC,
      not from its style, so the share is the mean over the creature's own
      style and those its script names (`script_styles`).
  - <a id="template-actors"></a>**Template actors** (played 2026-10-27).
    A template actor is a clone of its creature's stand-in, so it kept the
    stand-in's ATKR, and FNV has no template flag for attack data, so TPTA
    never takes it from the template. Jacobstown's nightstalkers (own rig,
    template FNVNightstalkerRace) therefore pulled `MoleratRace`'s attacks,
    whose events their graph lacks: in combat, seeing and facing the player
    at 123 units, they never attacked, while `sae meleeStart_Left` bit.
    `npcs.with_template` drops ATKR, so attacks come from the race the
    template gives, as on the list-templated geckos (no ATKR) that bite;
    confirmed in game. Single-variable tests that changed nothing first:
    combat style circle/fallback, aggro radii, the attack offsets' sideways
    motion, dodge chance, the gecko's whole style, the gecko's race.
    The same pass gives a templated creature its own AI packages
    (`npcs._packages`, `source` reading creature records): FNV's template
    flags left Jacobstown's nightstalker its own sandbox package (349, no
    Use AI Packages), which the creature path dropped.
- <a id="creature-clips"></a>**A creature's clips lie in several archives
  (#1034; not played).** Which attacks a creature keeps and how fast it runs
  are read from the `.kf` files of its skeleton folder. A DLC that ships one
  mesh or clip there has the folder in its export too, and FNV sees both
  archives' files as one folder, so the two are merged, a file of both the
  DLC's (`creature_attacks.folder_clips`). Taking only the DLC's left Broken
  Steel's and Point Lookout's feral ghoul reavers with 5 clips and no attack
  group: 0 of their 21 attacks could be picked.
- <a id="creature-speed"></a>**Creature speed (built 2026-10-25; in the
  2026-11-05 build, not played).** `spike/creature_speed.py`: a converted
  creature's own SpeedMult (PRPS, AVIF 0x2DA; 3,015 vanilla NPCs list it)
  makes its FO4 forward run FNV's.
  - **FNV's side** (FalloutNV.exe; a subagent's trace, the run formula
    re-read at 0x8d4f10). A creature moves by its movement clips' root
    motion: run = int(FastForward clip root speed) × actor value 0x15 (ACBS
    Speed Multiplier) × 0.01 (0x8d4f10, 0x494300); a group with several
    variants reads speed 0 and its clips play at rate 1, so it moves at the
    clips' own speed. Every direction plays at that rate, so walk, side and
    back keep the clips' ratios. Scale is the reference's × BNAM base
    scale. Turning: TNAM degrees/s (45 when 0), × fCreatureTurnSpeedScale
    1.25 in place. NPCs use a settings formula instead (fMoveBaseSpeed,
    fMoveRunMult...), not touched here.
  - **FO4's side** (Fallout4.exe; a subagent's trace, the multiply re-read
    at 0xcb270d). The movement type comes from the behaviour graph: its
    `iState` value names a state `<X>` (variables `iState_<X>`), and the
    MOVT whose MNAM is `<X>` is used, else the race's WKMV, else DOBJ DMWL
    (0xca5c90); so a new race WKMV would not change a creature on a vanilla
    graph. Speeds are capped by the graph's clip speeds, then every
    translation is × scale (reference × NPC height NAM6..NAM4 × race
    height) × |SpeedMult| / 100, 0 read as 100 (0xcb25f0). SpeedMult does
    not touch turning (MOVT yaw). SPED layouts: 112 bytes (form version
    104+) forward run float 10; older 40–68 bytes float 5.
  - **The mapping.** SpeedMult = 100 × FNV run / (FO4 run × the stand-in's
    mean scale, its NAM6..NAM4 midpoint × race height); the placed
    reference's scale is in both and cancels. FO4's movement type: the
    race's WKMV when the graph names it or names none; else the graph's
    `<kind>Default` state (vanilla's name for a base state: DeathclawDefault,
    DogDefault, NPCDefault), else the state the others extend (FeralGhoul
    over FeralGhoulSprint), else the only one. That order stands in for the
    graph's iState initial value, which needs a Havok 2014 reader.
  - **Size (2026-10-27).** FNV's BNAM base scale (from the traits
    template) multiplies the stand-in's height range (NAM6 min, NAM4 max,
    added after NAM7 when missing), since the stand-in's body is sized for
    itself; SpeedMult is computed at that size. On an own rig the body is
    FNV's mesh, so height = base scale ÷ the race's height (its DATA's first
    float, the template's copy) and SpeedMult is FNV's own multiplier.
  - **Not carried:** walk, side and back speeds and turning (one SpeedMult
    scales all four directions alike, and turning only lives in the MOVT
    yaw); FO4's clip-speed cap, which can hold a fast creature below its
    SpeedMult; FNV NPCs' formula speeds.
  - <a id="combat-sprint"></a>**Combat sprint (traced 2026-11-07; turned off game-wide in F3NV.dll, `NoCombatSprint`
    in `fo4_runtime/fo4_condition/plugin.cpp`: the Setting at 0x2F38A98, name checked, data byte 0, at load and
    on GameLoaded).**
    FNV actors never sprint. FO4's combat behaviours Advance (0xf27b00),
    Surround (0xf28800) and Chase (0xf427e0) build their approach path
    controller at speed index 7, which is sprint. The controller update
    (0x1008c20) asks to sprint when `bCombatPathSprinting:Combat` is on and
    the target is beyond reach + `fCombatApproachTargetSprintStopRange`
    (768). The combat style is not read, Charging (CSTY DATA 0x08) included.
    No race, keyword, NPC or style field gates it. Only a crippled leg, CanSprint
    (0xc5b7d0) or the global setting stops it. While the graph's `IsSprinting`
    is true (it is copied to the actor every update, 0xcb1550, and read by
    the IsSprinting condition), speed is the active MOVT's Forward Sprint
    column (0x1e436f0) × |SpeedMult| / 100. SpeedMult is read live on every
    query (0xcb25f0), with no cache. Feral ghouls go to
    `FeralGhoul_Sprinting_MT`, an old 68-byte SPED (forward run 437.3). The
    loader (0x620ce0) fills its missing sprint as run × 1.75 = 765.3, while
    `FeralGhoul_Default_MT` runs at 300 (sprint 334.5). FO4's sprint clip
    root motion is 299 to 368 u/s (`sprintforward.hkx`, `var1`) and the run
    clip 305. Whether the clip caps the sprint is unconfirmed, so the in-game
    sprint is between 437 and 765, against FNV's matched 300. Per-actor
    lever: an ability lowering SpeedMult while IsSprinting (rechecked every
    `fActiveEffectConditionUpdateInterval`, 1 s).
- <a id="door-closer"></a>**Doors close behind NPCs (built and played
  2026-10-17).** FNV closes a door after the NPC who opened it walks
  through; FO4 leaves it open. In the Bison Steve a convict's patrol runs
  through the double door into the deputy's room (markers at (1432, −4276)
  and (783, −4217), the door at (1024, −4224)), so the room stood open.
  Every DOOR base now carries `F3NV_DoorCloser` beside its own script: an
  NPC's OnOpen registers a distance event, and once the NPC is 200 units
  away the door closes if still open. Doors the player opens stay as left.
  - **Not in front of a following player (2026-11-17, found by the story
    cases, not yet played).** In FO3's CG01, Dad opens the nursery's main
    door at stage 80 and leads the player down the hall; in FO3 the doors
    stay open behind him (the user's play). The closer shut it once Dad was
    200 units on, and the following player's path stopped at it. A door
    the player is within 200 units of now stays open.
- <a id="force-greet-menu-stage"></a>**A force greet's End stage on Fallout 4
  (2026-11-16, after play; not yet played).** `force_greet_lines.in_menu_only`
  wraps the End script of a force-greet line that sets the stage its own
  package waits on, so a bark said before the talk opens does not end the
  package. It tested Skyrim's menu name, `UI.IsMenuOpen("Dialogue Menu")`.
  Fallout 4's menu is `DialogueMenu`, so the test was always false and the
  End script never ran. In play, Butch's greeting (`00030A1E`, End
  `setstage CG02 30`, "Butch scene done") played, but stage 30 never came.
  CG02SCRIPT sets the intercom stage 35 only once 30 is done, so the quest
  stopped at 34: no intercom, and the journal never moved past objective 10.
  Amata's "Butch is such an idiot" (stage 32) has the same wrapper. On
  Fallout 4 the test is now the speaker's own `IsInDialogueWithPlayer()`.
  The `DialogueMenu` lingers 16–22 s after a talk ([dialogue gate](#dialogue-gate)),
  and our talk scenes hold only the NPC, so neither of those marks this talk.
- <a id="objective-targets"></a>**Objective targets keep their conditions
  (2026-11-16, after play; not yet played).** An FO3/FNV objective target
  carries conditions. CG02's "Enjoy the party and speak with the guests" has
  three: Amata, Stanley and Old Lady Palmer, each shown while that guest's
  present stage (21, 23, 20) is not done. FO4's QUST takes conditions after
  each target's QSTA (xEdit `wbDefinitionsFO4`), but `quest.objectives`
  wrote the QSTA alone, so every marker stayed up. Each target's
  conditions are now converted. A target whose conditions could not
  convert was written without them and not counted, so its marker showed
  as long as its objective did: 129 markers in ten built plugins
  ([#905](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/905): Old World
  Blues 67 of 130, Dead Money 17 of 62, Fallout 3 12 of 174, Honest Hearts
  7, FalloutNV 4, Point Lookout 3, Lonesome Road 2, The Pitt 1; the
  Unofficial Fallout 3 Patch 16 and YUP 15 of their own copies). Each
  tested an item, note or actor nothing else in the plugin tests, so the
  form map lacked it. Since 2026-12-31 (not built, not played) quests' tests join
  that map ([part tests](#effect-condition-forms)), and a marker converts
  as a message button does (`say_topics.shown_when`): hidden when its
  conditions never pass in this build, shown always and counted as
  `quest marker shown always: <function> (<quest>)` when one cannot convert.
  A target's Compass Marker Ignores Locks flag (bit 0 of FNV's target
  Flags) is also bit 0 of FO4's QSTA flags, so it is kept; other bits are
  dropped. FalloutNV.esm's build keeps it on 105 targets.
- <a id="show-map"></a>**ShowMap reveals; only its 1 opens fast travel.**
  `ShowMap marker [enableFastTravel]` adds the marker to the map; the player
  can fast-travel there only after visiting, unless the optional argument is
  1 (GECK and CS wiki, the same in Oblivion). The row wrote
  `AddToMap(true)` for every call, so every revealed marker was a
  fast-travel target. It now writes `AddToMap(false)` bare or with 0 and
  `AddToMap(true)` with 1. Calls: FO3 68 (1 with 1), FO3 DLCs 16 (1 with 1,
  5 with 0), FNV 87, FNV DLCs 32, Oblivion 72 (3 with 1, 2 with 0); none in
  FNV or its DLCs pass 1.
- <a id="visibility-tracks"></a>**Visibility tracks in mesh animations
  (2026-11-16, after play; not yet played).** FO3's birthday cake
  (`BirthdayCake01FX.NIF`, played by `CG02AndyCutCake`'s End script) swaps
  the whole cake for the cut one in its `Forward` sequence. NiVisController
  tracks hide `BirthdayCake02` at 5.2 s and show `Morph_UnExplode` (the cut
  cake) at 5.2 s and the icing at 5.7 s. `animation._sequence` dropped every
  non-transform track, so the cake never changed. Vanilla Fallout 4 uses
  NiVisController in 259 of its 34,995 meshes (mines, weapons, effects; for
  example `grenadebouquet_shorttriple.nif`). There, the controller sits on
  its node with the sequence's start and stop and an idle
  `NiBlendBoolInterpolator`. Each sequence block names it and carries a
  keyed `NiBoolInterpolator`. A visibility track now converts the same way.
  The node starts as the track's first key shows it. FO3's own controller
  values are unset (2), so the rest state comes from the sequence: whole
  cake shown, cut cake hidden. FO4 has no NiGeomMorpherController (0 of
  34,995), so the cake's morph wobble stays dropped.
  Andy's `CutCake` idle (`Creatures\MisterGutsy\IdleAnims`) plays on FO4's own
  Mister Gutsy rig (`encMrGutsy01Template`) since 2026-12-31
  ([creatures](fo4_idles.md#creatures), not built).
- <a id="slide-strips"></a>**Projector slide strips (2026-11-21; sandbox and
  laptop runs, not yet played by hand).** FO3's G.O.A.T. projector
  (`vprojectorgoatslides01.nif`, played by `CG03GoatSlidesSCRIPT` as Brotch
  asks each question) and FNV's Vault 11 projector (`v11projectorslides.nif`)
  slide one long strip of flat unlit slides past the screen. Each of the ten
  sequences moves node `Slide01` about 800 units, so the next slide sits at
  the screen and the rest of the strip hides behind the wall. The strip is
  8,900 units long (1,400 at the reference's 0.16 scale) and reaches far
  below the classroom's room marker.
  - **Measured in the hidden test instance:** with the strip in the mesh,
    FO4 drew none of it, the rest slide included.
    - The rest slide alone drew, as did a quad of the same size.
    - Adding back any one strip shape hid the whole mesh.
    - Shrinking every shape's stored bound to the screen did not bring it
      back.
  - **Fix:** `nif/slide_strip.py` rebuilds such a node as one node per stop
    (rest, plus each sequence's end translation). Each node holds only the
    triangles whose centre sits in the screen window at that stop. The
    window is the box of the rest pose's triangles covering the screen's
    centre.
    - Each sequence keeps the node still and keys every stop node's scale:
      1 for its end stop, 0 for the others.
    - Each stop's scale is keyed from the stop the sequence's first key
      shows to the stop its last key shows. Over the sequence's 0.3 s, one
      slide shrinks as the next grows, instead of sliding. A sequence
      whose first key matches no stop starts on its end stop. FO4 applies
      the first sequence's start at load, so the rest stop (the G.O.A.T.
      title) shows until Brotch's first question.
    - The thin frame bands between slides (`vprojectorstrips01`), seen
      only mid-slide, are left out.
  - **Blast radius:** of 1,046 animated meshes with unlit shapes across
    FO3, FNV and their DLC, exactly those two projectors are rebuilt.
  - **Multiply blends keep no view falloff.** The rebuilt strip still drew
    nothing until FNV's falloff was dropped. It uses (1, 0, 1, 0), the same
    as the vanished pane in [falloff panes](#falloff-panes). The slides
    blend by multiplying (`NiAlphaProperty` 0x1043: source ZERO,
    destination SRC_COLOR).
    - Flipping the normals did not help.
    - Vanilla has 26 multiply-blended effect shapes in 34,995 meshes, and
      none uses falloff.
    - `convert_static._unlit` now drops the falloff on such a shape
      (`multiplies`). 1,411 FO3, FNV and DLC meshes have one. Nearly all
      are untextured vertex-colour shading overlays (dungeon and
      architecture pieces, clutter, Anchorage, The Pitt), which likely drew
      nothing before and now darken what they overlay, as in FO3/FNV. None
      has been looked at in game.
  - <a id="lit-multiply"></a>**A lit surface that multiplies draws nothing (#358,
    2026-12-26).** FNV's holograms (`0x1043`, half-transparent texture) were
    fully invisible in the laptop pictures, on the insect-wing BGEM; Dean
    Domino's, the same but for an ordinary blend (`0x10ED`), showed. Both
    FNV's factor pair and vanilla's BGEM pair (4, 1) reach the same multiply
    mode in Fallout4.exe (`0x22301E0`), so the pair is not the cause; why the
    lit effect shader then shows nothing is not known. `_seen_through` gives
    such a surface the ordinary blend by its texture's alpha. Over all 59,722
    exported FO3, FNV, DLC and mod meshes that is the holograms, their creature
    versions, the glass on Rex's brain case and Zeta's camera eyes. The 2,035
    unlit multiply shapes keep their blend.
  - **Checked:**
    - Sandbox, built FO3 plugin: the title at rest. Each Papyrus
      `Activate` by Brotch raised the script's `stage` by 1 and changed the
      slide.
    - Laptop: `fo3_opening` from `cg03_brotch` passed every CG03 case,
      `cg03_goat`'s ten questions included.
- <a id="child-flee"></a>**Fallout 4 makes every child flee a fight (found
  2026-11-16, after play: FO3's Butch ran out of the diner into the hall
  during the sweetroll fight; hook built 2026-11-16, not yet played).** In Fallout4.exe 1.11.221 the
  combat tree's "Flee Link" (built under "!Low Combat Selector",
  `0xf75244`) has condition `0xed9340`, which picks Flee when the actor's
  virtual `+0x3f0` returns true, before any morale test. Papyrus
  `Actor.IsChild` (native `0x1107680`) is a jump to that same virtual. The
  tree's flee behaviors include "Flee Through Door". Skyrim does the same
  (the Skyrim fork's R21, in its fallout_runtime doc, fixed by a
  runtime hook), while Fallout3.exe never forces a child to flee: its
  children fight or flee by their own Confidence. Affected: placed children
  with Confidence above Cowardly, FO3 5 (CG02 Butch, Susie Mack, Christine
  Kendall, Timmy Neusbaum, Betty; the other 55 are Cowardly and flee in FO3
  too), FNV 4 (two Mojave dweller kids, Lily's two grandkids). Only Butch is
  put into a fight by a script. `TES4Polyfill.WatchFight` traces each actor
  a converted script sends into a fight (`fight` lines, once a second for
  60 s) while tracing is on.
  **The fix:** F3NV.dll (plugin version 4, `fo4_runtime/fo4_condition/child_combat.cpp`)
  redirects the one IsChild call inside the Flee Link condition. In 1.11.240
  that condition is `0xed96d0`, the call is `FF 90 F0 03 00 00` at `0xed97ba`,
  and the same condition also serves the second combat tree (fn `0xf941c0`).
  An actor marked with `F3NV_Combat.KeepFighting` answers false there, so it
  fights or flees on its own Confidence as in FO3/FNV. Every other actor and
  every other IsChild call is unchanged. The FO4 `TES4Polyfill.ForceCombatNow`
  marks a child after `StartCombat`, and `EndCombat` clears the mark, when
  `F4SE.GetPluginVersion("F3NV") >= 4`. A mark lasts for the session only, so
  a fight saved and reloaded mid-way is back to FO4's flee. Applying it
  automatically in the polyfill covers any plugin's scripted child fight.
  `F3NV.log` says `child combat flee hooked` at load, plus a `child combat:`
  line per mark.
- <a id="allies-join"></a>**Allies join a scripted fight on the player
  (proposed 2026-11-13, not built).** FNV puts an actor that starts combat in a
  combat group with its Allies and Friends, and each joins as its Assistance
  allows (GECK AI Data and Factions pages). Fallout 4 does not: at the Las Vegas
  Boulevard Station `VStripMonorailWarning2TriggerSCRIPT` starts
  `VStripNCRTrooperMonorail1REF` on the player, and the second trooper, NCR's
  Ally with Assistance 2 standing beside him, never fought (played 2026-11-13).
  Vanilla Fallout 4 brings a group in by script (`SetEnemy`,
  `SendAssaultAlarm` after `StartCombat`). `ForceCombatNow` now hands an NPC's
  fight on the player to `RallyAllies`, which walks the loaded actors within
  8192 units of the attacker and starts each one `_Assists` (alive, not
  fighting, not a teammate, the attacker's Ally with Assistance 1 or more or
  Friend with 2, not the player's Ally or Friend, detecting either side) on the
  player, in `PlayerEnemyFaction` as the attacker is. 738 converted FNV call
  sites start an NPC on the player.
- <a id="fight-ends"></a>**A scripted fight ends (built 2026-11-27, not
  played).** FO3's Tunnel Snakes fight (`CG03Script`) starts Butch, Wally and
  Paul on the player and, once anyone falls to half health, `StopCombat`s all
  three. Played: they fought on to the ground (Butch is essential, so he
  bled out and got up) and drew other Vault 101 residents in. `EndCombat`
  only left factions and called `StopCombat`, which in Fallout 4 does not
  clear the alarm the player's first punch on a friendly actor raised, so
  each re-engaged and the alarm spread. Vanilla ends such fights with
  `StopCombatAlarm` on the opponents and on the player
  (`GenericBrawlScript.StopBrawlCombat`, `QF_MS10b` stages 450 and 490,
  `CompanionVertibirdQuestScript`). `EndCombat` now calls it on the actor
  and, when the actor was fighting the player (its combat target, or in
  `PlayerEnemyFaction`), on the player too, after `StandDownRallied` takes
  the actors `RallyAllies` brought in back out: `RallyAllies` marks them with
  `FalloutHelpers.esl`'s hidden `F3NV_Rallied` faction (0xC03), and those
  within 8192 units that are the actor's Ally or Friend leave
  `PlayerEnemyFaction` and stop.
  - **Played 2026-11-27, trace off:** the fight ended, but Andy (CG03Andy:
    `PlayerFaction` only, Aggression 0, Assistance 0) shot at the snakes.
    Nothing scripted sends him in. One suspect: `PlayerEnemyFaction` is an
    Enemy of `PlayerFaction`, so every FO3 actor in `PlayerFaction` sees a
    scripted attacker as an enemy, which FO3 never did. Not proven. For the
    replay, the trace writes a `nearby` line (`TraceNearby`) for each loaded
    actor within 4096 units, with its package, combat state and target: at
    every converted line's begin and end, and every 5 s of a `WatchFight`.
  - **The two sides are our own factions (built 2026-11-29, not played).**
    The suspect holds in the data: FNV's `PlayerFaction` (0x1B2A4) is
    FO4's (`ENGINE_FACTIONS`), and Fallout4.esm's `PlayerEnemyFaction`
    (0x106C2F) is an Enemy of `PlayerFaction`, so the FO3/FNV actors in
    `PlayerFaction` (16 in FO3, Andy and the Vault 101 family among them;
    2 in FNV) took the attacker's side as the player's. `ForceCombatNow`
    now puts the attacker in `FalloutHelpers.esl`'s `F3NV_PlayerFoe`
    (0xC04) and the player in `F3NV_PlayerSide` (0xC05), each the other's
    only relation (Enemy). No NPC is in `F3NV_PlayerSide`. Leaving a fight
    (`_LeavePlayerFight`, from `EndCombat` and `StandDownRallied`) also
    clears `PlayerEnemyFaction`, which actors in saves from earlier builds
    still hold.
- **Patrol start (played 2026-10-17: Victor runs his circuit).** An FNV Patrol starts at its location reference (FNV
  PLDT near reference, e.g. Victor's circuit marker). The FO4 copy's
  Patrol Start is that reference; before, it was the actor's linked
  reference, which Victor doesn't have, so he never ran his circuit.
- <a id="patrol-once"></a>**A Patrol walked once (not yet built).** FNV's
  `PKPT` flag Repeatable is FO4's Patrol input "Repeatable?", and the copied
  vanilla instance has it set, so every patrol went round forever and never
  ran its end script. Now each copy follows the source
  (`Packages._repeats`): 121 of New Vegas's 505 patrols and 38 of Fallout
  3's 180 are walked once, 24 of them with an end script. Vanilla does the
  same on 22 of its 148.
- <a id="patrol-points"></a>**Patrol points (built 2026-11-01, untested in
  game).** FNV has 1,347 patrol points. 106 run a script on the patroller
  that reaches them, and 14 make it say a topic. Mr. Janitor's route uses
  these: he says his cleaning comments, collects caps and parts from the trash,
  and shuts down at the end. So do the Strip escort's `EscortHome` lines, the
  REPCON tour and the Tops performers' cues. FO4's REFR patrol data keeps the
  topic a patroller says on arrival (`PDTO`, Topic Ref; xEdit
  `wbDefinitionsFO4`), and a said line runs its INFO's fragments on the
  speaker. This is the Skyrim converter's mechanism
  ([patrol points](../commentary/record_convert_package.md#patrol-points)).
  `spike/patrol_topics.py` gives each point with a script or topic its own
  arrival topic (`FNV_TES4PatrolTopic_<FormID>`, CUST) under the start-game
  quest `FNV_TES4PatrolTopics`, and `placement` writes that topic into the
  point's `PDTO`. The topic's one line is blank. When it ends it runs the
  point's converted script `FALLOUTNV_PM__<FormID>`, which says the point's
  topic last. A point with only a topic runs `F3NV_PatrolSay` instead, which
  says it. If neither converted, the line runs nothing, but the `PDTO` still
  names a topic that exists. Every FormID is hashed from the point. A
  patrol point whose idle marker has no FO4 stand-in was dropped with the
  marker, breaking its patroller's route. Such a marker is now FO4's
  `EmptyIdleMarker` when it is a patrol point's base (`CellBuilder.idle`,
  `patrol_bases`). That covers 5 of the 33 left-out marker types and
  brings back 67 patrol points: `DefaultRobotIdleMarker` 48, Mr. Janitor's
  `SSHQMrJanitorWorkingIdleMarker` 15, and 4 others. It also places that
  robot marker's 7 references that are not patrol points. Of the 113 points
  with a script or topic, the previous build placed 93. To check
  in game: no vanilla FO4 point sets a `PDTO` topic (all 7,684 write 0), and
  a blank line must still run its fragments. Mr. Janitor's route is the
  first test. If FO4 ignores `PDTO`, the fallback is a script on each point
  that watches for its patroller.
- **Force greets to a topic (played 2026-10-17: the Primm trooper warns
  the player).** An FNV Dialogue package that opens a named
  topic, not GREETING (114 in FNV, e.g. the Primm trooper's warning),
  becomes a ForceGreet like the others. Its topic's lines go first in the
  greeting scene, each needing that package current
  (GetIsCurrentPackage), so the force greet opens on them.
- **The list.** PKIDs follow AIDT, as in all 1,120 vanilla NPCs with
  packages (the body, DocWeathers, has none, so they had gone last).
- **Floor beds.** FNV sleep slots 3–6 (bedrolls, mattresses, bare floor)
  become FO4 floor beds (`AnimFurnFloorBedAnims`, `MarkerSleep01.nif`),
  their marker facing along the mattress as vanilla's (heading 0 where a
  bed's is π/2).
  - <a id="floor-bed-sides"></a>*Getting up on the open side (2026-11-04,
    after play; in the 2026-11-05 build, not played).* Lt. Hayes rose from a Primm tent mattress
    into the tent wall. Our floor beds kept the bed's side: the FNV `L`
    mattress (`BedMattress01FloorL`) had its marker at x −20 entered from the
    Left, the `R` one at +20 from the Right. Every vanilla floor bed pairs
    them the other way: `NpcBedGroundSleep01` and its workshop and double
    copies at x −20 with Right, `WorkshopNpcBedGroundSleep02NoEdit` at +20
    with Left (10 vanilla floor beds; the rest are centred, both sides).
    `furniture.floor_beds` now sets the side from where the marker lies
    across its turned heading: Right left of the middle, Left right of it,
    both within 5 units (`FLOOR_MIDDLE`). Of FNV's 10 floor bed markers,
    6 had the wrong side (both mattresses, both super mutant beds, both
    bedrolls), `FloorSleepL` and its Dead Money copy were already right, and
    `OasisBed01` and the dying soldier are centred and now take both. A
    plain swap would have broken the two `FloorSleepL`. Read as vanilla
    pairs them, the old sides of the Primm tent's three mattresses led out
    of the tent's bounds (into its walls) and the new ones lead into it.
  - <a id="crucifix"></a>*Nipton's crucified victims (marker 2026-11-09,
    after play of 1108d; own pose built 2026-11-09, not played).*
    `NVCrucifixFurniture` (0012A252, 28 placed in the world) has one
    marker, slot 10, which no rule knew: it was built with chair keywords
    and no SNAM, so nobody could use it. FNV's
    `SpecialIdle_NVCrucifixEnter.kf` has no Bip01 track; it holds Bip01
    NonAccum at (3.6, 59.4, 179.4) from the marker, back to the cross
    (its plane is OBND y 63–74), turned 182° from where every FNV enter
    animation starts (NonAccum forward yaw −90°: stool, floor sit,
    restrained sit, wall lean). The FO4 marker is FNV's own, at the
    cross's origin, heading 0 (facing the cross), entered from every side:
    a held pose without Bip01 moves only the body, so `furniture.motion`
    gives it no motion.
    - **FNV's marker (2026-11-09, after play of 1109a; not built).** 1109a
      put the marker at the hold's floor point, (3.6, 59.4, 0), 3.6 units
      from the cross's post. Nobody hung: the Papyrus log shows the four
      victims that start enabled at their cross's origin (for example
      `0971498F` at −33570, −92954, the cross `001375D8`'s position), the
      same as 1108d, when the cross had no usable marker at all. So the
      seat was still not taken. The package (`Sit`, template `00003896`,
      PTDA linked reference) matches vanilla's `MQ203SitLinkedRefWeaponOut`,
      and the keyword, furniture and race entry match vanilla's prisoner
      sit. The marker is the one thing left that differs from FNV: FNV
      stands the actor at the origin, on open ground, and its clip moves
      the body onto the cross. The marker now stays FNV's, and the clips
      keep FNV's frame.
    - **The pose.** Fallout4.esm has no hanging furniture. Its restraint
      furniture (`NPCPrisonerFloorSit`, `NPCHeldHostageKneel`,
      `...KneelHandsUp`) is an invisible marker whose keyword
      `HumanRaceSubGraphData` maps to `FurnitureNoMirrorBehavior.hkx` and a
      folder of three clips: `EnterFromStand`, `PoseA_Idle1`,
      `ExitToStand`. They play in the marker's frame: the prisoner enter
      lowers COM from 66 to 19.5 over the marker with no planar motion, and
      none of the three carries an annotation. `spike/furniture_poses.py`
      gives the crucifix its own: a keyword `FNV_AnimFurnNVCrucified`
      (TNAM 0, as `AnimFurnPrisonerFloorSit`) on the furniture in place of
      the prisoner sit, and an additive race
      `FNV_FurniturePoseSubGraphDataAdditive` (SADD on
      `HumanRaceSubGraphData`, as the gun race) with one entry shaped as
      the prisoner sit's (graph, SRAF `02000000`, no actor keyword) naming
      `Actors\Character\Animations\FalloutNV\Furniture\NVCrucified`.
    - **The clips.** FNV's crucifix idle tree (`NVCrucifixIdles`, by
      `GetSitting`): 2 enter, `SpecialIdle_NVCrucifixEnter.kf` (2.0 s, a
      held hang); 1, `DynamicIdle_NVCrucifiedIdle.kf` (a 14.0 s loop, the
      moan `NPCIdleCrucifiedVox` at 0.33 s); 4 exit,
      `SpecialIdle_NVCrucifixExit.kf` (2.67 s, the drop and
      `NPCIdleCrucifixLand`). Each is retargeted as idles are
      (`human_clip.write_pose`), in FNV's marker frame, as the marker is
      FNV's. `Sound:` keys become `SoundPlay.FNV_<SOUN>` events
      (`creature_sounds.named`). There are no head-tracking events, as in
      vanilla's furniture clips. Read back: 95 tracks, FNV's lengths, COM
      about 180 up, within 1.5 of (3.6, 59.4) ahead of the marker, for the
      whole hold, turned half round from FO4's rest COM within FNV's 2°
      twist (`tests/test_fo4_furniture_poses.py`).
    - **Why not a dynamic idle.** A `dyn_ActivationLoop` IDLE played by
      Papyrus on a standing actor would leave `GetSitState` at 0. FNV's
      `NiptonCrucifiedVictimScript` (`GetSitting == 3`: restrain, show
      `NiptonCrucifiedMsg` on activation) would never fire, and packages
      would break the loop. On a seated actor it is the furniture-graph
      dynamic idle route that crashed with Doc's line idles
      ([seated](fo4_idles.md#furniture)). The furniture pose keeps the sit,
      the script and the package, and needs no IDLE or added script.
      Vanilla has 9 looping `dyn_*` idles, none a held pose on furniture.
    - **The list of files (2026-11-30).** FO4 reads an entry's clips from
      `AnimTextData\AnimationFileData\<id>.txt`. The Creation Kit wrote the
      crucifix's until 2026-11-11; nothing has since, so its offsets were
      skipped too. `furniture_poses.write` writes it now
      ([rule](research/anim_text_data.md#furniture-entries)). Not played.
    - **Fallback.** When a clip is missing from the export, the crucifix
      stays the prisoner floor sit at FNV's marker, in front of the cross.
    - **Drift and unknowns.** The exit ends 58.5 units ahead of where it
      starts, as FNV's; FO4 keeps the actor at the marker, so a freed
      victim would snap back (no FNV script frees one). The actor's capsule
      stays at FNV's marker, in front of the cross, as in FNV. FNV's fidget, give-up
      and scream idles (`GetSitting == 3`, random) are not built. Not
      played: whether the hang shows, and the fall on death.
  - <a id="bar-lean"></a>*Bartenders' hands on the bar (2026-11-30, after
    the user's look at Trudy; not built).* Tending bar
    (`BarKeep`, `CounterLean`: slot 22, idle group `BarKeeping`) took
    vanilla's `AnimFurnBartender`, whose lean holds the finger tips at
    z 79-80. FNV's lean holds the hand bones at 76.7/78.0 and the finger
    tips at 74, over Trudy's 72-high bar (`OfficeReceptionDeskMid01`, its
    edge 27 ahead of FNV's marker), so FO4's hands stood 7 above it.
    - **The pose.** FNV's own clips as the crucifix's: held
      `barkeeper01LeanOnBar` cut at its `StartLoop`/`EndLoop` into
      `EnterFromStand` (0.93 s), `PoseA_Idle1` (6 s) and `ExitToStand` (1 s);
      the group's other idles allowed on the furniture as
      `PoseA_IdleFlavor1..` (`CounterLean` is barred from the two wipes),
      with their rag and glass and their loop counts; `BartenderTalk` as
      the listening and talking clips. Vanilla's other keywords stay
      (`FurnitureScaleActorToOne`).
    - **Hands.** Retargeted plainly, FNV's lean lands 3 higher and 2.5
      further on FO4's longer arms. `human_clip.ARMS` bends each arm
      (`retarget_clip`'s IK) so the hand bone is FNV's. The crucifix's hands
      take it too.
    - **Idle markers** standing in as `NPCBartender` take a pose of the idles
      they list.
    - **Left out:** FO4's walk-in and walk-out clips (the actor enters from
      a stand, as vanilla's push-ups and prisoners), and FNV's random
      weights between the idles.
  - <a id="stools"></a>*Stools sat on at FNV's height (2026-11-30, found by
    the [furniture viewer](fo4_furniture_viewer.md#first-run); not built).*
    Vanilla's `AnimFurnBarStool` clips hold the sitter's COM at z 59.6; FNV
    sits the pelvis at 54.5, so every stool (slot 15; 18 spots, 737 placed in
    New Vegas, 152 in Fallout 3) was sat on 4 to 5 over its seat, the feet
    15.6 up against FNV's 3.0.
    - **The pose.** FNV's own stool clips, as the crucifix and the bar, on
      vanilla's stool graph (`FurnitureBehavior`). Which ones comes from
      FNV's idle tree (`sitting_idles.py`): the tree under `Sitting` is asked
      what plays on that furniture while the actor enters, sits, talks,
      listens, eats and leaves, by each idle's conditions. Most stools take
      `StoolSitting` (arms on the bar); the slot machines' take
      `NVStoolSittingNoLean` with its coin and losing idles; the blackjack
      stools add `NVSitStoolGambling01` and, as in FNV, no talk or meal.
    - **Root motion.** Bip01's travel and NonAccum's turn (to the nearest
      quarter, as vanilla's enter and exit clips) become the clip's reference
      frame (`human_clip.rooted`), so the enter ends at the seat marker.
    - **Upper-body clips.** FNV's talk, listen and meal clips have no legs
      (51 tracks, no pelvis, thighs, calves or feet): they play over the held
      clip's first frame (`PoseClip.under`).
    - **Eating.** FNV's plain meal (`SitStoolEatGeneric`) cut at its loop into
      vanilla's `EatStart`/`EatIdle`/`EatVar`/`EatEnd`. A pose without one
      drops `AnimFurnAllowEating`.
    - **First person.** The player's entries are vanilla's bar stool ones for
      the new keyword.
    - **Left out:** FO4's walk-in, walk-out and run-out clips (27 vanilla
      `FurnitureBehavior` entries have none either), and FNV's drinks: which
      it plays depends on the item used, which FO4's meal does not say.
  - <a id="special-idles"></a>*Special idle furniture plays FNV's idles
    (2026-11-30, found by the [furniture viewer](fo4_furniture_viewer.md#first-run);
    not built).* 22 kinds of slot 22 furniture had no FO4 animation (421
    placed in New Vegas, 218 of them `WarmUpNearFire`; a console more in
    Fallout 3), as FO4 was given one only for tending bar and push-ups.
    - **The pose.** As the bar's: FNV's idle tree (`sitting_idles.py`) says
      what plays there. The first idle is held (cut at its loop into enter,
      hold and exit), the others it may play are the flavors. A clip without
      a loop section is held whole; its enter and exit are its first and last
      two frames. Keywords `FurnitureScaleActorToOne`, the pose's and
      `FurnitureSpecial`: no `FurnitureClass*`, which FNV has nothing like.
    - **FNV's order counts.** New Vegas's `WorkBenchMarker` plays
      `NVRailingLean`, which names it and comes before `WorkBenchAnims`;
      Fallout 3's has the wrenches.
    - **Props.** A flavor showing other props than the held idle puts the
      held one's away first and back at its end (`AnimObjUnequip` takes every
      prop); one with the same leaves it in the hand. A held idle without a
      loop section shows its props anew each time around, as FNV does.
    - **Travel.** Only a seat's enter and exit move the actor. Another clip's
      travel stays in the body: `WallDrunkMarker`'s steps 32 aside and back,
      and as root motion the 0.9 it ends off would add up.
    - **Nothing to play.** `DLCPittSitOnLedgeMarker` (6 placed),
      `DLCPitPreparingMeatMarker` (1) and `VTopsBennyLeanOnRailMarker` have no
      idle in New Vegas either (The Pitt has the first two's).
    - **Add-ons.** 40 more kinds of their own, 118 placed (Operation: Anchorage
      12, The Pitt, Point Lookout and Mothership Zeta 9 each, Honest Hearts 1).
      Of those whose body ends elsewhere (cliff, ladder and vent climbs), FNV
      keeps the actor at the marker too: the travel is Bip01 NonAccum's.
  - <a id="captives"></a>*Captives kneel as FNV's (2026-11-30, found by the
    [furniture viewer](fo4_furniture_viewer.md#first-run); not built).*
    `FFCaptiveMarker` (slot 18, restrained sit) played FO4's
    `AnimFurnPrisonerFloorSit`: hands bound behind, where FNV's are in front
    (30 away), and the seat 5.2 over the floor. It now has its own pose as
    [the stools](#stools): FNV's `RestrainedSit` enter, hold and exit, on the
    graph of vanilla's prisoner sit (`FurnitureNoMirrorBehavior`). FO4's
    shins are longer and its feet shorter, which left the toes 5 over the
    floor; the legs bend from the knee down so the toes are where FNV's are
    (`human_clip.LEGS`). Targeting the ankle or toes from the hip instead
    lifted the knees 10 or swung the feet 20 in the enter.
  - <a id="floor-sit"></a>*Floor sits are FNV's (2026-11-30, found by the
    [furniture viewer](fo4_furniture_viewer.md#first-run); not built).*
    `FloorSitMarker` (slot 17; 303 placed in New Vegas, 17 in Fallout 3) and
    `DLC01FFFloorSitMarker` played FO4's ground sit, hands up to 60 from FNV's,
    which lean on one. They have their own pose as [the stools](#stools), on
    the ground sit's graph (`FurnitureNoMirrorBehavior`): enter, hold, both
    exits, talk and listen. `DanceMarker01` (none placed), which shares the
    mesh, dances.
    - *Add-ons.* Honest Hearts' `NVDLC02FloorSitReadMarker` (10 placed) reads
      and its `NVDLC02FloorSitCrossMarker` (7) sits cross-legged. The cross
      branch is an add-on idle with no previous one, as its master's first
      has: the later file's comes first (`SittingIdles.ordered`), else
      `FloorSit` always won.
    - *Left out:* FNV's drinking on the floor. FO4 plays meals on
      `FurnitureBehavior` only (all 19 vanilla entries with meal clips).
  - <a id="actor-poses"></a>*Poses FNV gives single actors (2026-11-30; not
    built).* Operation: Anchorage's `DLCAnchPoseForPictureMarker` (3 placed)
    played nothing: its three idles each ask `GetIsID` of one soldier. FNV's
    tree is now asked once for each actor it names (`SittingIdles.actors`);
    each answer unlike anyone's is a pose, its keyword on that actor, its
    subgraph entry asking for both the actor's and the furniture's keyword, as
    vanilla's cryopod scene (`AnimFurnCryoPodKellogg` on Kellogg).
    - *Template actors.* The soldiers take their traits, so also their
      keywords, from a leveled list. They keep their own keywords instead, as
      vanilla's `MQ101Kellogg` (template flags 0x3).
    - *Scope.* Special idle furniture (slot 22) alone. No other furniture of
      the 2 games and 9 add-ons has one.
  - <a id="smokers"></a>*Smokers on a wall lean (built 2026-12-01, not
    played).* FO3/FNV's `WallLeanSmoking` (`000711A8`, `SmokingStanding.kf`
    with the cigarette) asks `GetInFaction SmokerFaction` (`000711A4`), and
    `SittingIdles` read every faction test of an idle as 0, so no one
    smoked. The tree is now also asked once per faction its idles test
    (`SittingIdles.factions`, the `MEMBER` fact); a pose unlike everyone's
    is that faction's: its keyword on every NPC in the faction
    (`Npcs._pose_words`, through the template's factions), its entry asking
    for that keyword and the seat's, as the actor poses above. FO3 gives
    `FNV_AnimFurnWallLean_WallLeanSmoking_WallLeanLegDownA_WallLeanLegUpA`:
    the wall lean's two flavors and the smoke. No script adds or removes
    `SmokerFaction` (0 SCPT hits), so the keyword holds. NPCs: FO3 207 (+
    The Pitt 156, Broken Steel 32, Point Lookout 3, Zeta 3), FNV 411 (+ Dead
    Money 3). A templated smoker keeps its own keywords, as the soldiers do.
    Asking for an NPC's poses scans every FURN mesh once (FO3 1.2 s), since
    NPCs are made before furniture. Vanilla lists actor-keyed entries before
    and after the plain one, so the entries' order does not pick one.
  - <a id="creature-furniture"></a>*Liberty Prime's markers (2026-11-30; not
    built).* Broken Steel's six, the only creature furniture of the 2 games
    and 9 add-ons, played nothing. Only `DLC03LibertyPrimeClimbDownMarker2of2`
    is used (`DLC03PrimeScaleMountain` has Prime, placed on it, use it); the
    stomp marker's package is in no list (his script stomps by `PlayIdle`),
    the other four are not placed and no idle names the hook punch's.
    - *Records.* Prime is FO4's own (`EncLibertyPrime`), so each marker is as
      `LibertyPrimeStepUp`: its own keyword with `FurnitureScaleActorToOne` and
      the two through-geometry ones, MNAM Enter With Weapon Drawn, and an entry
      of an additive race on `LibertyPrimeRace` playing `SingleAnimFurniture`'s
      one clip (`creature_furniture.py`).
    - *Clip.* FO3's, retargeted onto FO4's skeleton by a bone table
      (`stand_ins.CREATURES`). The legs are solved so each ankle is FO3's, less the 8.9
      FO3's rests higher, as the clip's travel (2,540 ahead and 832 down the
      cliff, in the body; the actor stays at the marker) is over real ground.
      Prime's pistons point at their other half, as in vanilla's clips (0.1 to
      0.4 degrees off in four); the left shoulder's two bones turn alike (as
      vanilla's); the hip plates take the thigh's turn (roughly, as vanilla's).
      The shoulder plates stay with the chest, which vanilla moves partly with
      the arm.
    - *Left out:* the clips' `Enum: CameraShake` keys. Frame 0 is the rest pose
      at the marker and frame 1 is on the cliff, as in FO3.
    - <a id="creature-idles"></a>*His scripted idles (2026-11-30; not
      built).* The seven Broken Steel's script plays by `PlayIdle` (stomp, hook
      punch, scan, wall punch, steps back, point back, brace) were left out as
      `no human clip`. Each is now an IDLE as Prime's own dynamic idles
      (`LibertyPrimeRootBehavior`, `dyn_Activation`, loose) on FO3's clip,
      retargeted the same way. Any other idle in a `CREATURES` folder follows
      when used: of all 11 exports only Fallout 3's `LPpylonShake`, which two
      of its packages play (`MQ11PrimeShutDownGate`, `MQ11PrimeToGatePKG04`).
      - *Travel.* The hook punch, steps back and brace move `Bip01` (624 ahead,
        450 and 81 back): the actor moves by root motion, as vanilla's turns
        do, and the planted feet stay where FO3's are (0.1 over all frames).
      - *Loop.* Brace loops forever in FO3. Prime's graph has no looping event
        and none of vanilla's 102 `dyn_Activation` idles writes loop counts, so
        it plays once: 8.4 seconds, and since 2026-12-31 its loop for a minute
        (the script disables Prime after about 2 seconds).
      - *Other creatures* on Fallout 4's skeletons follow the same way since
        2026-12-31 ([creatures](fo4_idles.md#creatures)).
      - *Scan.* FO3 hangs a scan fan (ANIO) from the head; FO4's Prime has its
        own scan grid on the same bone (`LibertyPrimeAnimObject`), shown
        through the clip with vanilla's events.
      - *Left out:* the camera shakes, as above: `CameraShake` wants a duration
        FO3's key does not give.
  - <a id="station-entry"></a>*Crafting stations enter from every side
    (2026-11-07, after play; not built).* **Superseded 2026-12-11:** the
    stations are FNV's activators again and open our own recipe menu where
    the player stands ([recipe menu](#recipe-menu)); `station_spot.py` and
    the side records below are gone. History: the reloading bench could not
    be used: the player went to the wrong spot. A converted station
    (`crafting.py`, a copy of vanilla's `WorkbenchChemistryA` or
    `WorkbenchCookingFire`) gets one SNAM marker outside the FNV model on
    its open side (`station_spot`). For the reloading bench that is −y at
    36 of its 39 placements. The marker was written with entry Front only
    (0x01). Vanilla's markers that stand outside their model and face it
    (workshop counters, `NpcGroundConsoleStand02`, `RRTomUseMicroscope`)
    enter from every side, 0xFF: 70 of the 82 such vanilla markers. The
    chemistry station's own SNAM carries 0xFF too. The station's SNAM now
    keeps the template's keyword and entry bytes and replaces only the
    offset and heading. This applies to the workbench and campfires as
    well.
  - *Standing too far back (2026-11-08, after play of 1108c; not built).*
    With 0xFF the Goodsprings bench opened but the player stood far back,
    and Primm's camera pulled back and nothing happened. Vanilla's
    `WorkbenchChemistryA` SNAM is its origin, 40 behind its table's front
    edge (OBND y1 −40; its table top spans y −41 to 73 at z 50–60), so
    FO4's enter animation steps the player back out from the marker. Ours
    stood 40 outside the edge (y −85), so the player ended up about 80
    out. At Primm (`0016A7C1`) that spot is the sheriff's desk (local
    x −8 to 104, y −170 to −102) and a static dining chair (y −162 to
    −116). The marker of a chem-station copy now stands 40 inside its open
    edge as vanilla's (`crafting.INSETS`; reloading bench y −4); navmesh is
    still tested 40 outside. Campfires keep the outside spot.
  - *Inside the bench, and the turned bench (2026-11-09, after play of
    1108d; not built).* At y −4 Primm's player stood inside the bench, so
    FO4 does not step the player out by 40: the 40 outside (y −85) was
    too far, and 40 inside too deep. The reloading bench's front is −y:
    its press (z 80–148) stands at x 10..61, y −44..0, and its table top
    (z 50–70) spans y −35..28. A chem-station copy's marker now stands on
    its model's bounds edge (inset 0: y −45). The Gun Runners bench
    (`0014DE23`, by the Vendortron) faces the other way: FNV navmesh lies
    only behind it (+y), so the one front marker was unreachable and the
    player got stuck. `station_spot.spots` now adds, for each placement
    whose front is blocked, that placement's best open side. The bench
    gets two markers, front (0, −45, heading 0) and back (0, 28, π). Of
    39 placements, 31 reach only the front, 5 both, 1 (Gun Runners) only
    the back, and 2 test cells neither. Assumed: the player takes the
    nearest marker, as on multi-seat furniture.
  - *One side per record (2026-11-09, after play of 1109a; not built).*
    The assumption was wrong: with both markers on the one record, the
    player at Primm and Goodsprings was put at the back marker and left
    into the wall. FNV never had this problem: its reloading bench and
    workbench are activators whose script runs `ShowRecipeMenu`, so the
    player never moves. FO4's workbenches always walk the player to a
    marker. `station_spot.spots` now also says which placements each open
    side serves (the first chosen side open there; one open nowhere goes
    to the first). The station record keeps only the first side's marker.
    Each further side is a copy of the record with only its own marker,
    `FNV_<EditorID>_<Side>` on `derive_formid('FNV station side',
    '<FNV FormID> <Side>')`, and `Crafting.base_of` points the placements
    it serves at it (`cell._placed`). The reloading bench: the station
    keeps the front marker for its 36 front-open placements, and Gun
    Runners' gets `FNV_ReloadingBench_Back`. No existing FormID moves.
  - <a id="mod-recipe-categories"></a>*A mod's own recipe categories
    (2026-11-26; not built, not played).* **The workbench copies and
    COBJs below were replaced 2026-12-11 by the recipe menu
    ([recipe menu](#recipe-menu)); every category is still a keyword and
    every own recipe still converts.** Only three FNV categories
    (Campfire, Workbench, Reloading Bench) were converted; any other
    category's recipes got no COBJ and its stations stayed activators.
    Now every RCCT a recipe names as its `DATA.Category` gets its keyword
    and COBJs, and every activator whose script runs `ShowRecipeMenu
    <category>` becomes a station. The bench it copies: `CampfireRecipes`
    the cooking fire, every other category the chemistry station
    (`crafting.STATIONS`/`BENCH`, as Workbench and Reloading Bench
    already were). FNV's menu has no stance, and the RCCT carries
    nothing else to choose by: its `DATA` byte (xEdit: one flag,
    "Subcategory?") reads 00/3C/FE on the three vanilla stations and
    01/6B/FF on sub-categories, so it says nothing about the bench. Each
    category keeps its own keyword (its FNV FormID), so its recipes show
    only at its own stations. Census of the installed FNV plugins:
    FalloutNV has 10 RCCT and 105 RCPE, all in the three listed
    categories (no change there: same 105 COBJ, same 7 stations). Of
    the DLC, only Dead Money adds a category,
    `NVDLC01VendingMachineRecipes` (49 recipes; its two Sierra Madre
    vending machines open it); Honest Hearts, Old World Blues, Lonesome
    Road and Gun Runners' Arsenal (109 recipes) use FalloutNV's
    categories, which a DLC export reads through its master (layered
    export). Still left out, counted: a recipe with no category (`recipe
    skipped (no category)`; Dead Money has 6, category 0, which no menu
    lists in FNV either). Counted but built: `recipes of a category no
    station opens` (only dialogue opens it, e.g. Lonesome Road's
    `ShowRecipeMenu` in INFO result scripts: [recipe menu](#recipe-menu)).
    Not converted: a station script's other work, such as Dead Money's
    repair-50 gate on the broken vending machine
    (`NVDLC01CraftingMachineRecipeOFFScript`); the station opens at once.
  - <a id="recipe-conditions"></a>*Recipe conditions as dialogue's
    (2026-12-11; not built, not played).* `crafting._condition` knew only
    `HasPerk` and `GetHasNote == 1` and skipped any other recipe, and it
    dropped the OR flag. A recipe's conditions now go through
    `say_topics.conditions_of`, after the skill test. Its forms are
    `builder.forms` plus the items and actors the recipes test, made on
    demand as a line's are. A perk "not held" keeps its own rule through
    `conditions_of(own=)`: HasMagicEffect of the perk's held marker, since
    FO4's crafting menu shows any HasPerk as a requirement
    ([held-marker](fo4_perks.md#held-marker)). Census against the old code,
    forms stubbed: 34 recipes that were skipped now build (Dead Money 13:
    `GetEquipped`, `GetItemCount`, `GetInCell`, `GetQuestVariable`,
    `GetHasNote >= 1`; Honest Hearts 5: `GetStage`, `GetMapMarkerVisible`;
    Lonesome Road 16: `GetItemCount`, `GetDeadCount`). FalloutNV's
    `Recipe44MagnumHandLoad` is Hand Loader OR its note; it had needed
    both. The other 100 base-game recipes, and every other DLC recipe,
    are unchanged. (Since the recipe menu, the converted CTDAs become
    Papyrus [rows](fo4_crafting_plan.md#rows), and a perk not held is plain
    `HasPerk != 1` again: our menu shows no perk requirement.)
    A skipped recipe is counted under the test that blocked it (`blocker`).
    Shared fix: `GetHasNote` becomes `GetItemCount >= 1` (passes held) or
    `< 1` (passes not held), not `GetItemCount == 1`. A note is an item
    in FO4, so the player can hold two and fail `== 1`. This covers all
    337 GetHasNote tests in INFO, MESG, QUST, TERM and PACK across FO3 and
    FNV with its DLC (all `==`/`!=` 0 or 1, or `>= 1`).
    A build now converts only the recipes its own plugin holds
    (`own_records`). A DLC export layers FalloutNV's 105 recipes beneath its
    own, and each DLC build re-made them. `master_overrides` dropped those
    copies, but only as long as they matched. No DLC overrides a base
    recipe (all six exports checked).
  - <a id="recipe-menu"></a>*ShowRecipeMenu opens our own recipe menu
    (2026-12-11; compiled, not built, not played).* Every `ShowRecipeMenu
    <category>` (the station scripts, Dead Money's vending machines, and
    five dialogue lines: Veronica's `WorkbenchRecipes` and Lonesome Road's
    four) converts to `TES4RecipeMenu.Show(<category>)`: a quest property
    filled with `FNV_RecipeMenu` and a `Keyword` property named after the
    category, filled with its keyword (`Crafting.named`). The stations stay
    activators with their scripts, so nothing walks the player anywhere.
    An earlier same-day version placed an invisible furniture bench at the
    player; it is gone with the workbench copies. Design, tables and rows:
    [crafting plan](fo4_crafting_plan.md#built).

<a id="voice-types"></a>**Voice types (played 2026-10-12: NPCs speak in
their FNV voices).** `spike/voice_types.py` writes each FNV voice type an
NPC uses as an FO4 VTYP on FNV's FormID: EditorID and DNAM flags (Allow
Default Dialog 0x1, Female 0x2, the same in both games), read from
FalloutNV.esm because the export doesn't decode VTYP. The NPC's VTCK
(from its traits template) replaces its body's, so a line's recording is
found under its own voice type; `build_finish._voice` (was `cell._voice`) converts the built lines for
every such type (region: 21 types, 610 files; Doc's 197 moved from
`NPCMDocWeathers`). Every other folder in the plugin's voice directory is
swept as stale. FO4's generic barks are tied to vanilla voice types, so
converted NPCs speak FNV's own barks instead ([barks](#barks), built
2026-10-31).

<a id="player-voices"></a>**The player's voice types (built 2026-11-26, not
played).** FO3 tests the player's voice types `PlayerVoiceMale` (0002853B)
and `PlayerVoiceFemale` (00040D42) on 9 lines: the player's combat grunts
on Attack, Hit, PowerAttack and Death (MQ04 in Tranquility Lane 7, CG02 2).
No NPC uses them, so they were never written and the lines were left out
(never true). `VoiceTypes` now knows them from the start as Fallout4.esm's
own `PlayerVoiceMale01` (00018DF4, the player's VTCK) and
`PlayerVoiceFemale01` (00018DF7), writes no record for them, and lists them
in `made`, so the 42 FO3 recordings under the player voices (those grunts
and `GenericPlayer`'s dying breaths) go to the FO4 player voice folders.
Unproven: Fallout4.esm tests its player voice types in 26 lines, all in
custom, Hello and player-choice topics, none in combat topics, so whether
the engine has the player speak a Hit or Attack line is untested. The 8
`GenericSupMutBehemoth` barks (`CreatureSupMutBehemoth`) stay left out on
purpose: FO3 has no recordings for them, and giving the Behemoths that voice
type would drop the roars of their FO4 body's voice type.

**Two mesh faults found at this size.**
- <a id="trap-triggers"></a>`traps/beartrap01.nif` is the only mesh in the
  region with a Havok phantom: the pressure plate's trigger volume
  (`bhkSPCollisionObject` → `bhkSimpleShapePhantom` →
  `bhkTransformShape`). Over the whole map the same holds for every
  trap: bear traps 46 placed, tripwires 44, gas traps 124 (layer 24),
  grenade bouquets 19, pressure plates 7, mailbox bomb 2, baby carriage
  1, laser tripwire 1; their converted scripts already listen for
  `OnTriggerEnter`. Vanilla's trap triggers (`TrapTripwire`,
  `TrapTrigPlate`) are bodies on the same layers (12; gas 24). **Built
  2026-11-09, not played:** `collision_nodes` converts a trigger phantom
  as the creature character controller's (`_phantom`: FNV's shape and
  layer, identity transform, its blocks after every NiNode); placeable
  water's phantoms (FNV layer 11) stay out. Suspected, unchecked: that
  Elric makes them trigger bodies as it does the layer-30 controllers
  (check the output with `fo4bodies.py`).
- Elric writes a node named `Head` as `HEAD`, so its collision didn't
  match ours. `elric.graft` now matches names ignoring case. This hit 5
  skeleton and corpse meshes.

<a id="rooms"></a>**Rooms, portals and ragdolls** (found playing the region).
- **White boxes:** Vikki and Vance's side rooms and Bison Steve's halls
  showed a white box past each doorway, but only from inside a room.
  FNV divides those cells with room markers (`0x1F` RoomMarker, `XMBO`
  bounds) joined by portals (`0x20`, `XPOD` naming the two rooms).
  - Two links were missing:
    - **The portal base:** FNV's portal marker is built into its engine
      (FalloutNV.esm has no `0x20` record), so every portal was skipped.
    - **The room links:** the export keeps `XPRM` but not `XMBO` or `XPOD`.
  - With rooms and no portals, FO4 drew only the room the player stood
    in.
  - Fixes:
    - `items.PORTAL_MARKER` maps `0x20` to Fallout4.esm's PortalMarker
      (`0x20`);
    - `spike/placement.py` copies `XMBO`, `XPRM`, `XPOD` (rooms renumbered)
      and `XRGD` from the source plugin itself (FalloutNV.esm or
      Fallout3.esm, `install.use_source`).
  - Vanilla has the same layout: 1,725 portals are `NAME XPRM XPOD DATA`;
    601 room markers are `NAME XMBO XPRM DATA`.
  - **Trigger boxes keep no XMBO (2026-10-31).** FNV's GECK writes `XMBO`
    on trigger boxes too (873 activator primitives, Ringo's gas-station
    trigger among them), and the copy carried it. In Fallout4.esm, none of
    the 5,335 activator primitives has `XMBO`; the 1,817 references with
    one are room markers (1,816) and a multibound marker. Ringo's trigger
    never fired (no `OnTriggerEnter`: its script package never reached the
    trace in a played Papyrus log), so he sat in his sandbox instead of
    meeting the player at the door with his gun drawn. A reference on an
    activator now keeps its `XPRM` but not its `XMBO`
    (`placement._room_bound`, which knows an acoustic space's
    [box](#space-boxes) too). The same test keeps triggers out of
    `open_rooms`: 126 of them sat in cells with an open portal and were
    left out of the build as rooms.
  - <a id="trigger-layer"></a>**A trigger's primitive is on L_TRIGGER
    (2026-11-17, found by the story cases, not yet played through).**
    - In CG01 the player walked up to Dad's trigger (`CG01DadTrigger`, a sphere of radius 69 on
      `02EA54`) and stopped at its surface in two runs (69–72 units from its center). It never
      fired `OnTriggerEnter` (the trace logged Dad inside it, never the player).
    - FO3 gives 30 trigger bases a model from `meshes\triggers\` (`TrigPlayerWall01.nif`). That
      model's collision is a `bhkSimpleShapePhantom` on layer 1 (L_STATIC), flagged as an editor
      marker. Of the bases placed as triggers, 16 of FO3's 326 and 18 of FNV's 705 have a model.
    - Fallout4.esm's 5,146 activator primitives sit on bases with no model. Most leave `XTRI` off;
      20 write `XTRI = 12`, L_TRIGGER (`DN050BabyTrigger`, `DN050SafetyTrigger` …).
    - The first reading, that a primitive without `XTRI` takes the layer of its base model's
      collision, is wrong. Both engines give an activator's primitive a body of its own on its
      `XTRI`, or on 22 (L_ACTORZONE) without one, model or not (FO4 1.10.163's `0x1404064a0`,
      FO3's `0x4f7b70`). What stopped the player at Dad's trigger is not known; 12 cured it.
    - 12 also meets loose items, dead bodies and shots, which FO3's 22 does not (its layer table,
      built at `0x9f9400`): [loose objects](#trigger-objects) enter for that reason. Of 2,377
      placed triggers in FO3, FNV and Lonesome Road, 38 run a block that never asks who entered.
      Moving to 22 needs a test first ([#806](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/806)).
    - A primitive on an activator now writes `XTRI = 12` (`placement._trigger`).
  - <a id="marker-layer"></a>**An invisible wall keeps its author's collision layer (passes in game
    2026-12-30 for layers 3 and 27, `zz_fo3_spots/24_wall_layers`; 22 not tried;** [#805](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/805)**).**
    - A CollisionMarker (`0x21`) is a solid, invisible box, plane or sphere. `XTRI` names its layer,
      which decides what it stops. Without one, FO3 (`0x4f8140`) and FO4 (1.10.163's `0x140406b50`)
      both use 3, L_TRANSPARENT: people stop, shots pass.
    - We dropped the field, so every wall acted as a 3. Of FO3's 1,210 markers 178 write a layer: 3
      on 85, 22 on 41 (stops people only), 27 on 33 (L_INVISIBLE_WALL: stops shots too), 1 on 14,
      2 on 4, 5 on 1. So 93 stopped the wrong things: 52 let shots through that FO3 stops, and the
      41 also stopped thrown and dropped items and bodies.
    - The other sources with one: Operation: Anchorage 35, The Pitt 13, Point Lookout 13, Broken
      Steel 4, UUF3P 5, Mothership Zeta 3, YUP 2, Lonesome Road 2, Honest Hearts 1, Vault 691 1.
      FalloutNV.esm has none.
    - `placement._layer` now writes the authored layer by FO4's number (`collision.LAYERS`: FO3's
      32 is FO4's 35). Fallout4.esm does the same on 1,071 of its 1,939 markers, 33 of them on 22.
      A layer flagged as a trigger's stays solid on a marker: the flag only picks which trigger
      bodies are listened to (`0x140641740`).
    - A trigger that wrote its own layer keeps 23 (L_PROJECTILEZONE: only shots and throws set it
      off): both `MS01TriggerJunkyard`, `FFbaseballTRIG` and Point Lookout's
      `DLC04FF05ExplosionDummy`. 21 (`IntroTrigger`, `MQ01CityAmbushFailsafe`) is not copied but
      stays 12: FO3's L_ACOUSTIC_SPACE meets people, FO4's only the camera.
- **Corpses vanishing as the player walks up (fixed and played
  2026-10-18: Bison Steve's convicts).** The bodies stayed lootable but
  went undrawn. Bison Steve's two FNV rooms leave its lobby in no room;
  the convicts died there. A patch turning the cell's 2 room markers and 6
  portals into XMarkers (8 bytes) kept the bodies drawn. Our rooms match
  vanilla's (XMBO half extents, XPRM equal to XMBO, persistent markers in
  the persistent group), and vanilla has portals to no room too (51 of
  1,726). The reading: a corpse that settles outside every room stays with
  the room it left, culled once the camera is outside that room. In 29 of
  FNV's 69 roomed interiors a portal leads to no room (188 of 849
  portals); their room markers and portals (944 references) are left out
  (`placement.open_rooms`), so FO4 draws the whole cell: no room culling
  there, which the region's frame rate allows (118 cap at 24% GPU). The
  region leaves out 14. Recorded in [drift](fo4_drift.md#recorded).
- <a id="linked-rooms"></a>**Linked rooms (FO3, 2026-11-19).** In the
  converted Vault 101, the hall and the classroom showed flat grey past
  their doorways. The rooms and portals were all there (Vault101d: 17
  room markers and 9 portals, each `XPOD` naming two built rooms), but
  FO3 also joins rooms with no portal between them: a room marker's
  `XRMR` (link count) and `XLRM` (one per linked room). The copy dropped
  both, so FO4 drew only the rooms a portal reached and left the linked
  room undrawn.
  - Fallout3.esm: 265 of 670 room markers have `XRMR`, with 320 `XLRM`
    links in 44 cells. Every one has the count byte, then `00 00 00` or
    `00 01 00`. FalloutNV.esm has none, so FNV builds don't change.
  - Fallout4.esm has the same layout and order (`XMBO XPRM XRMR XLRM
    DATA`) on 1,096 room markers (1,169 links), and both of FO3's byte
    patterns are among them. FO4's second byte is a flags byte (`0x80`:
    Has Lighting Template). FO3's is the high byte of a 16-bit count,
    which is always 0.
  - `placement._linked_rooms` copies them: each link goes through the
    reference ids, links to rooms the build leaves out are dropped, the
    rest are sorted (xEdit's sorted array), and the `XRMR` count is
    rewritten to match.
  - `open_rooms` already leaves out 132 of FO3's 670 room markers and 133
    of its 577 portals, in cells with a portal to no room. That leaves 215
    room markers gaining 260 links. Vault101d gains 6 links on 6 room
    markers (one has `XRMR` alone), all to built rooms.
  - Vault101a and Vault101b have no room markers or portals in
    Fallout3.esm, so this doesn't touch them.
- **A skeleton standing upright** (`Skeleton50sCasualMale` near Goodsprings):
  FNV lays a ragdolled object down with the reference's `XRGD` bone pose
  (bone id, 3 unused bytes, position, rotation: 28 bytes, as in FO4).
  Without it FO4 shows the mesh's bind pose. Vanilla puts `XRGD` on 4,081
  MSTT references and 1,301 statics.

<a id="effects"></a>**Effect meshes and the interior fog clip** (interior lighting
pass, step 1).
- **White shapes at the end of Doc's hall.** These were left after the
  portal fix: Doc's house has no rooms. FNV clips interior drawing at
  `XCLL` fog clip distance (Doc's: 1,500), where its fog is already the
  full fog color, so the cut never shows. FO4 shows bright background
  past a clip. Interiors now write clip 0, as 578 of 606 vanilla FO4
  interiors do; with fog max 1.0, everything past FNV's far distance is
  pure fog color, as in FNV.
- **View falloff of unlit shapes.** The region places 414 ambient
  effect meshes indoors and 64 outside: light rays (`IndFXLightRays01`),
  dust, haze cards. FNV draws them with `BSShaderNoLightingProperty`,
  usually additive (alpha flags `0x100D`: source alpha, one) with faint
  vertex alpha (the beams: 0–0.1). They already became inline FO4
  effect shaders with that blend, vertex alpha and colors, but without
  FNV's view falloff.
  - In FNV's shader package 019, every one of the 14 unlit vertex
    shaders with a normal input uses the `Falloff` constant, and none of
    the 14 without normals do. The variants differ only by inputs, so FNV
    fades every unlit shape that has normals.
  - The formula, as `NOLIGHT004.vso` computes it:
    `t = saturate((|n·v| − start angle) / (stop angle − start angle))`;
    opacity = start opacity + smoothstep(t) × (stop opacity − start
    opacity), on cosines.
  - Such a shape now gets FO4's `Use_Falloff` (flags1 `0x40`) and FNV's
    four values. Of the region's 313 unlit shader blocks, 244 have FNV's
    default (1, 0, 1, 0): opaque face-on, gone edge-on. The beams have
    (0.98, 0.17, 1, 0).

<a id="lights"></a>**Lights** (interior lighting pass, step 2). FNV's 501 LIGH
records and vanilla FO4's 694 (with a full DATA) use about the same
values:
- radius p10/p50/p90: FNV 128/200/512, FO4 128/256/512;
- fade (FNAM): FNV 0.75/1.2/2.5, FO4 1.0/1.0/4.0.

Two fields were dropped:
- **Falloff exponent and FOV:** written as 1 and 90 for every light. 28
  FNV lights use another exponent (2.0 ×12, 0.5 ×4, 5.0 ×4); spotlights
  have their own FOV. Both are now FNV's.
- **Flicker and pulse:** FO4 drives them by period, intensity amplitude
  and movement amplitude, and every light got period 1 and amplitudes 0,
  so none moved.
  - FNV has 50 flickering lights, 12 slow-flickering, 5 pulsing and 11
    slow-pulsing.
  - FNV's flicker is procedural: sines with random phase rates, in
    `0x50DE60`. The slow flag (0x40) halves its clock (`fdiv 2` at
    `0x50DF15`), and `fFlickerMovement` (8) is its movement.
  - A flickering light now takes vanilla's most common flicker (period
    0.33, intensity 0.45; 31 of 182) with movement 8. A pulsing light
    takes that period and intensity without movement. A slow one doubles
    the period.
  - This is FO4's own flicker, not FNV's exact curve.

<a id="lighting-templates"></a>**FNV lighting templates** (played 2026-10-10). An FNV cell's `LTMP` names an LGTM,
and its `LNAM` flags pick which `XCLL` fields come from the template. The
export has no `LNAM`, so it is read from FalloutNV.esm.
- 273 FNV interiors use a template; the most common flags are `0x9F`
  (68 cells) and `0x98` (28).
- Doc's house (`0x9F`) inherits from `EnclaveLightingTemplate01`:
  - fog from 64 to 5,000 units, where the cell's own values said 100 to
    1,500;
  - ambient (31, 31, 45), where the cell's own color was teal
    (47, 70, 69).
  Converting the unused cell values buried the far end of the hall in fog
  that FNV never shows.
- The converter now resolves each field the way FNV does
  (`spike/lighting_template.py`).

<a id="weathers"></a>**Exterior climate and weathers** (played 2026-10-11; a new save is
needed, since a save keeps its current weather). The exterior used the
Commonwealth's climate: a grey sun (225, 225, 225) and neutral ambient.
WastelandNV's `NVDefaultClimate` lists `NVWastelandClear` and
`NVWastelandClearNight`; the regions over Goodsprings add `NVWastelandGS`
and `NVWastelandBorders`. All four share their colours (sun 255, 227, 170;
ambient 87, 105, 138) and differ only in fog.
- Each climate weather becomes a copy of `CommonwealthClear` with FNV's
  colours (`weathers.py`; FNV's 10 colour types into FO4's 19: fog fills
  near, far and both high fogs; sunlight also fills effect lighting) and
  FNV's fog distances and power (× 2.2). Clouds and imagespaces stay
  vanilla's, as Project Mojave's do.
- The climate copies `DefaultClimate` with FNV's weather list and sun
  timing; the worldspace points at it.
- <a id="empty-climate"></a>**A climate with no weather list gets FNV's
  default weather** (`DefaultWeather`, `0x15E`, #597). That is what FNV plays
  when a climate gives none (`Sky`, `fnv_decomp` `sky.cpp`). The Long 15's
  `ALNorthRoadClimate` has no list, and reading it ended the build
  (`KeyError: b'WLST'`). In the two games and their DLC only
  `UrbanTheMall` has none, and no worldspace uses it.
- The ambient light (DALC) is FNV's color on the ground, with vanilla's
  direction around it
  ([ambient by direction](fo4_look.md#directional-ambient)).
- <a id="weather-data"></a>**FNV's weather rules (built 2026-12-04, not
  played).** Read in the exes by the mechanics session (its
  `fallout_weather.md`):
  - the weather list keeps its globals through `builder.globals`, as
    region lists do: NVDefaultClimate's night weather (chance = `VNight`,
    1 at night against 100) had been chance 100 at every roll;
  - the moons byte (TNAM 5): FNV's moon is bit 0x80, which FO4 draws as
    Masser, a red Mars-like planet; FO4's Moon is Secunda (0x40), so FNV's
    moon is written 0x40 with its phase days (0x83 → 0x43). Changed: FNV 28
    of 31 climates, FO3 15 of 18, Honest Hearts 3, Broken Steel 2;
  - DATA takes FNV's wind, sun glare and damage, precipitation and thunder
    fades, thunder frequency, lightning color and class bits (pleasant,
    cloudy, rainy, snow; FO4's other flags kept), in the same bytes in both
    games. The transition byte is rescaled: FNV runs 0.01–0.25 h
    (FalloutNV.exe), FO4 0.01–3 h (Fallout4.esm `fWeatherTransMax`), so 255
    becomes 20. Every converted weather was pleasant and took 0.30 h;
  - a rainy weather (Honest Hearts' 2) copies `CommonwealthRain`, whose
    precipitation, rain occlusion and HUD rain it keeps.
  Not converted: FNV's weather sounds (SNAM), and FO4's visibility
  multiplier, which shortens only NPC sight (FNV has no such field).
- <a id="weather-override"></a>**The scripts' override flag (built
  2026-12-04, not played).** `ForceWeather`/`SetWeather w 1` lock the
  weather until `ReleaseWeatherOverride`. Oblivion's rows drop the flag
  (its scripts re-apply a weather every frame,
  [script_convert.md](../commentary/script_convert.md#weather-holds-reapplication-vs-lock));
  FO3/FNV's (`command_rows_fallout4.py`) pass it to
  `ForceActive`/`SetActive`. FNV's flagged calls are Hidden Valley's dust
  storm, and each script that sets it also releases it (the storm
  trigger's exit, the bunker doors, the quest's GameMode).
- The region weathers are converted ([region weather](#region-weather)). Not yet: FNV's weather imagespace
  modifiers (`IAD`). These two are most of FNV's "dirty" outdoor haze:
  - every wasteland weather plays `NVWastelandIS` (0x0CEE18; sunrise
    `NVWastelandSunriseIS` 0x0CEE1A). It tints toward amber (1.0, 0.737,
    0.051) at 0.392 and multiplies brightness by 1.3 → 1.1, with HDR
    pairs 2 (0.35 → 0.6), 4 (1.8), 7 (0.4), 8 (0.8) and 11 (1.1). How FNV
    evaluates a weather's modifier over its keys is unconfirmed;
  - `NVWastelandGS` fogs fully at 120,000 (power 0.5) against the clear
    weather's 200,000 (power 0.6);
  - FNV's HDR bloom also softens the image (see [color drift](#color-drift)).
  The tint is a candidate for a player option (an "FNV filter").

<a id="script-weathers"></a>**Weathers only a script names.** Only climate
and region weathers were written, so a `Weather` property naming any other
was None. Batch 8's VCG01 Doc Mitchell trigger called
`NVWastelandClearWindy.ForceActive` on None, along with the Hidden Valley
dust storm scripts' `HVDustStorm` and VCG00's `NVCemeteryIntro`. Such a
property now reserves the weather's FormID (`weathers.named`), and the
weather is written after the worldspaces, which set the imagespace it is
graded under (`write_queued`). FNV has 4 such weathers across 7 scripts;
3 are new records, and `NVWastelandClear` keeps its climate id.

<a id="emittance"></a>**Light brightness and emittance** (played 2026-10-10).
- FO4's tiled light shader (`shaders011.fxp`, compute shader 3584) uses
  `att = (1 − saturate(constant + scalar · (d/r)^exponent))^2.2`, with
  vanilla's 0, 1, 2. FNV's (`SM3000`) is `1 − saturate(d/r)²` in display
  space. FO4's falloff is therefore FNV's in linear light, and no
  falloff conversion is needed.
- A reference's `XEMI` takes its color from another light or a region's
  daylight; FNV and FO4 both use it.
  - Region: 2,276 of FNV's 8,376 light references have one.
  - Doc's house: 23 of its 25 lights (Doc's "warm" lights shine as
    `DLC01FXLightMillSmoke`, 255, 162, 85).
  - Vikki and Vance: all 25 (`NellisGeneratorFillWarm` and others).
  - FO4: vanilla uses it on 8,456 lights.
- Dropping `XEMI` left those lights on their pale base colors. It now
  points at the emittance light's FO4 LIGH, made when no cell places it
  ([named bases](#named-bases)).
- **Region emittance (daylight; built, not played).** FO4's 7,797 sunlight-region
  lights point at `FXLightRegionSunlightWhite` (or its bounce variant).
  That region has one weather, `FXWthrSunlightWhite`, which holds only a
  Sunlight and an Effect Lighting color per time of day.
  - Each FNV region used as emittance becomes such a region, and its
    weather a copy of that weather (`spike/emittance.py`). The copy gets
    the Sunlight of the FNV region's first weather, read from
    FalloutNV.esm because the export misreads FNV's 12-byte `RDWT`
    entries.
  - FO4's early and late sunrise and sunset take FNV's sunrise and
    sunset.
  - `NewVegasRegion` gives (255, 227, 170) by day; the inverted-daylight
    regions are black by day and white at night.

<a id="refraction"></a>**Refraction surfaces (built 2026-10-27, seen 2026-12-30).** An FNV lit
shape whose `BSShaderPPLightingProperty` sets `sf_refraction` draws only a
distortion of what is behind it (heat shimmer, gas, explosion waves, Mr.
Handy jets). It used to fall through to an opaque BGSM of its texture: a
solid blob (Vault 34b's `TrapGasFire01`, 2026-10-27: `fxparttinyglowy` at
2x scale). No vanilla BGSM (6,616) or BGEM (283) sets refraction; vanilla's
gas leak (`effects\gasleakanim.nif`) is a lighting shader with no material
file, flags1 Refraction | z-test (`0x80008000`, plus vertex alpha with
colours), flags2 Double_Sided and vertex colours, no z-write, and a
refraction strength. `convert_static._refract_blocks` writes that, at FNV's
`refraction_strength`, on FNV's diffuse and normal. FNV has 84 such shapes
in 69 meshes (explosions, the glowing ones' burst, Mr. Handy and Mr. Gutsy
jets, the ghoul body effects of Point Lookout and Dead Money, the Helios
laser, Zeta shields, the gas traps); 47 have strength 0 at rest.
- **Strength animation (#526, seen 2026-12-30 on the pulse mine, the flashbang
  and the cryo grenade; the Zeta shield window showed nothing, as [its play
  began at its end](#play-starts-over)).** A `BSRefractionStrengthController`
  raises the strength while the effect plays. It is carried as vanilla's
  `BSLightingShaderPropertyFloatController` on variable 0 (dozens of vanilla
  meshes), FNV's keys unchanged: they peak at 0.03 to 0.4, the Helios
  laser at 1.15; vanilla rests at 0 to 0.797. Both games and their DLC
  have 104 meshes with one: 85 on a refracting surface (100 controllers,
  all carried), 19 on windows, plants, signs and lamps that do not
  refract, which get none. **Case:** `zz_look/26_fnv_shock_waves` and
  `27_fo3_shock_waves`, a picture every few frames at a tenth of the speed.
- `sf_fire_refraction`'s own animation (its period) is not carried.

<a id="glow"></a>**Glow maps** (lighting pass, step 3). FNV lights a lit shape's glow
map (texture set slot 2) with the shape's `NiMaterialProperty` emissive
color and multiplier. None of these shapes sets the glow shader flag, so
the texture's presence is what turns it on.
- In Goodsprings to Primm, 125 shapes in 55 meshes have one: the saloon
  neon (white), the Mojave Express sign (1, 0.35, 0), the hospital light
  (0.26 grey), recessed lighting.
- The BGSM kept only diffuse and normal, so none glowed. It now takes the
  glow map with `glowmap` and `emittance` on, FNV's emissive color
  (clamped to 0–1; the briefcase detonator's is −0.14) and multiplier,
  and `external_emittance` where FNV sets it (18 shapes).
- Vanilla's 209 glow-textured BGSMs mostly turn on `glowmap`. The lit
  ones also turn on `emittance` (white ×1.0 is the most common). Vanilla
  fixture shaders already carry Own_Emit in flags1 (`0x80400201`, as
  ours).
- The material path gains `_glow<rgb>` so shapes sharing a diffuse but
  glowing differently keep their own material.
- **The glow is baked, and a cut-out glow is a neon overlay (played 2026-10-10).** The
  OPEN 24 HOURS sign showed blurry colored blocks on a yellow panel.
  - FNV's glow shader (`SLS2004`) adds `EmittanceColor × glow` to the
    light sum, which then multiplies the diffuse. So FNV's glow is
    diffuse × glow-map color.
  - FO4 adds the glow map as emission without the diffuse, so each glow
    map is now baked: diffuse × glow, at the diffuse's resolution
    (`<diffuse>_<glow>.dds`).
  - The sign's diffuse hides a yellow, blotched panel behind alpha 0, cut
    away by FNV's alpha test (threshold 64). Our material, alpha block
    and packed texture all carried that test.
  - Glow shapes are written as vanilla's alpha-tested glow mesh
    (`cagebulb01.nif`): glow shader, type 2, flags2 Glow_Map `0x40`.
    That did not restore the cut, and neither did a default shader.
    - A one-change test settled it: the sign drew correctly with only its
      glow removed (glow-free BGSM, default shader, empty glow slot).
    - Our glow BGSM's flags all fall inside what vanilla's 54
      glow-and-alpha-test BGSMs use, and vanilla's glow maps are opaque
      BC1 like ours, so the cause is not identified.
  - Vanilla's own OPEN sign (`signgeneralopen.nif`) is not a glow-mapped
    BGSM. Its neon is `NeonRed01.BGEM`: additive (src alpha, one), unlit,
    no z-write.
  - An alpha-tested glow shape is therefore now two shapes: the lit BGSM
    without glow (keeping the cut), and the same triangles with an
    additive BGEM shaped like that neon. The BGEM's base texture is the
    baked glow, colored by FNV's emissive color and multiplier. Black
    adds nothing, so only the glowing parts light.
  - The overlay shares its triangles' depth, and drawn plain it
    z-fought (rapid flicker). It is a decal: BGEM `decal` and the shader's
    Decal and Dynamic_Decal flags (`0x0C000000`), as vanilla's
    `eyeao.bgem` overlays the eye.

<a id="effect-animation"></a>**Effect animation (played 2026-10-10: OPEN sign, saloon ON and windows).** Dust clouds and other effects stood still.
- In the region's FNV meshes, 117 are animated (701 references). Beyond
  the door and container motion already converted, they animate:
  - emissive color (`NiMaterialColorController` `SELF_ILLUM`): 52 meshes,
    263 references;
  - single-node motion: 52 meshes, 221 references;
  - alpha (`NiAlphaController`): 15 meshes, 146 references;
  - emittance (`BSMaterialEmittanceMultController`): 8 meshes, 102
    references;
  - particle systems: 12 meshes, 69 references;
  - texture scroll (`NiTextureTransformController` `0-0-TT_TRANSLATE_U`):
    19 meshes, 56 references;
  - visibility, refraction, morphs, light color: 8 meshes or fewer each
    (light color came later: [a light's mesh](#mesh-lights)).
- The converter kept a mesh's animation only when every channel moved a
  node, so any effect channel dropped the whole animation.
- It now keeps every node motion and every shader channel FO4 has
  (`nif/shader_anim.py`), and leaves out the rest (particles were added
  later: [particles](#particles)).
  FO4 drives the same values on the shape's shader property, as vanilla
  `sentrybotfacelight.nif` and `ashpile01.nif` do: a
  `BS{Effect,Lighting}ShaderProperty{Float,Color}Controller` on the
  shader. Its controlled block names the shape, the property and the
  controller type; its controller ID is the variable's number.

  | FNV channel | Effect shader variable | Lighting shader variable |
  |---|---|---|
  | Alpha | 5 | 12 |
  | U and V offset | 6 and 8 | 20 and 22 |
  | U and V scale | 7 and 9 | 21 and 23 |
  | Emissive color | color 0 | color 1 |
  | Emittance | 0 | 11 |

  The interpolators and keys carry over (`NiFloatInterpolator` and
  `NiFloatData`, `NiPoint3Interpolator` and `NiPosData`). The animated
  shapes join the object palette. An emissive channel of a cut-out glow
  shape drives its neon overlay, named `<shape>Glow`.
- A controller's own interpolator is a blend interpolator, idle until a
  sequence plays: manager-controlled, size 2, value −FLT_MAX, as vanilla's.
  The first build gave it the first sequence's interpolator, so it ran
  that sequence's keys on its own. The saloon window glass played its
  `Left` light-on state forever (solid yellow), and the OPEN sign its
  flicker at full white.
- Scripts play these sequences through `PlayGroup`, as the saloon's
  `Lucky38LightScript` plays `Left` (on, 20:00 to 06:00) and `Right`
  (off). The script converter wrote `PlayAnimation`, which on FO4 sends a
  behavior-graph event and does nothing on an object without a graph.
  For Fallout 4 it now writes `PlayGamebryoAnimation`, which plays the
  NIF's own sequence, as vanilla scripts do
  (`DN158_YangtzeReactorScript`). The sequence keeps FNV's name, where
  Oblivion's case-folding would have made `SpecialIdle` into
  `Specialidle`. That changed 109 of the FNV scripts, and all of them
  compile.
- <a id="play-starts-over"></a>**A play starts at the first frame (#839, not
  built or played).** The converted call is `PlayGamebryoAnimation("Forward",
  True)`. Without `abStartOver` a one-time sequence shows only its last frame:
  - *The engines.* `PlayGroup` sets the sequence's stored offset to -FLT_MAX
    after `Activate` on every play, in Fallout 3 (0x0079EE20) and in Fallout
    4's own copy of the command (`Script::PlayGroupFunction`, 1.10.163
    source). The Papyrus native is the same code without that line; only
    `Activate` with `abStartOver` clears the offset (1.11.240, `+0x1735BB0`).
    New Vegas's exe is encrypted on disk, so its copy was not read.
  - *A later play* keeps the first one's offset, which is long past its end.
  - *The first play* is hit when the sequence is the mesh's first and it has
    no `Idle` or `SpecialIdle`: `TESObjectREFR::InitNonNPCAnimation` poses the
    loading object with that first sequence, which leaves an offset of about 0
    against the game's running time.
  - *Seen:* Zeta's window shield (fades in and out in 1.4 s, ends invisible)
    drew nothing; the death ray generator stood at full height some 2 s into
    its 6.67 s opening. The enemy ship's 66 s flight was right: its mesh has an
    `Idle`.
  - *Reach,* as `PlayGroup` calls on objects in the source scripts, by what the
    old call did: Fallout 3 and its DLC 1,087 (262 wrong on the first play, 399
    from the second on, 258 repeating, 168 with no mesh found), New Vegas and
    its DLC 864 (250, 310, 218, 86).
  - A repeating sequence now also starts at its first frame. One that is
    already running (`Idle`, which a play never stops) runs on: `Activate`
    refuses it either way.
  - Eleven plays sit in per-frame blocks with nothing that stops them coming
    again. None gets worse: eight play poses of 0.03 to 0.07 s, two a
    vertibird's still `Left` (its rotors turn by `Idle`), one waits for a button.
  - Vanilla scripts leave `abStartOver` out (`DN158_YangtzeReactorScript`). How
    their meshes get by was not looked into.
- <a id="unequip-lets-go"></a>**`Unequip` lets a held object go (#684,
  played on the test laptop 2026-12-30).** Fallout 3 and New Vegas hang a trap in place until a script plays
  its `Unequip`; the clip only starts it off (0.03 s, the chandelier's 0.17 s)
  and the physics does the rest.
  - *Which.* Every mesh with weight whose only sequence is `Unequip` is one:
    the two brahmin corpses, the engine block, the two I-beams, the log, the
    sidewalk grate, Tranquility Lane's chandelier and the Museum of
    Technology's P-51 (9 of the 6,520 models Fallout 3's objects use). The bear
    trap also has an `Unequip`, which no script plays. Three scripts play it in
    both games and all DLC: `TrapMaceSCRIPT`, `TrapSidewalkGrateSCRIPT` and
    `MQ04ChandelierTriggerScript`.
  - *Two ways to hold.* The grate and the chandelier are keyframed bodies with
    weight. The swinging traps are free bodies on chains, hung pulled up and
    asleep, and their `Unequip` moves no node, so our mesh has no sequence and
    the log says so once per trap.
  - *Ours.* `TES4Polyfill.ReleaseBreakaway` after the play: a 0.2 s wait,
    `SetMotionType` dynamic, then `ApplyHavokImpulse(0, 0, 1, 5)`, as vanilla's
    `DefaultDisableHavokOnLoad.ReleaseToHavok`. `SetMotionType` alone opens the
    grate and leaves a swinging trap asleep.
  - *Played.* The engine block and both games' I-beam drop and swing; standing
    on their trigger costs 40 health, the script's own `fTrapDamage`. The grate
    opens, and the chandelier falls and kills Mabel. The first brahmin corpse
    needed [its mesh](#joints-animated) as well.
  - *Before.* The call depended on `mesh_bounds_cache.json`, a file only the old
    Skyrim converter wrote: New Vegas's `TrapMaceSCRIPT` had it, Fallout 3's
    three scripts did not.
- That build also turned emittance on for lit shapes with an animated
  emissive color but no glow map. It was dropped: FNV's lit shaders
  without a glow map have no emittance input (`SLS2000` takes no
  `EmittanceColor`).
- <a id="lit-emission-without-glow"></a>*The controller stayed (fixed
  2026-11-24, not yet played).* The emissive-color controller itself was
  still written onto such a shape's FO4 lighting shader (variable 1), and
  FO4 adds that color on top of the lit texture. Megaton's Church of Atom
  (FO3 `MegatonChurchofAtom`) flickers its ring shapes `:26` (emissive
  0 to 1) and `:15` (0 to 0.29) for 3 seconds and clamps at the last key,
  so in FO4 the ring's inner faces stayed plain white. FO3 shows the
  texture alone. `shader_anim._target` now writes no emissive channel
  (`NiMaterialColorController`, `BSMaterialEmittanceMultController`) onto
  a lighting shader that is not a glow shader; glow-mapped and unlit
  shapes keep theirs.

<a id="particles"></a>**Particle systems (played 2026-10-11: Goodsprings loads).** The region places 12 FNV meshes with particle
systems (69 references). Some are particles only, such as the wide light
dust, and drew nothing; the whirlwind's dust puffs went missing.
- **Layouts:** FO4 still uses Gamebryo's `NiPSys` family.
  - The modifiers and controllers have no Bethesda-version conditions in
    nif.xml, so FNV's values fill the same fields.
  - `NiParticleSystem` takes BSGeometry's fields: bound, skin, shader,
    alpha, vertex description and LOD distances.
  - `NiPSysData` keeps counts, flags and subtexture offsets, but no
    per-particle arrays.
  - `nif/particle_blocks.py` writes 22 block types. Each round-trips
    every instance in the first 1,500 vanilla effect meshes byte for
    byte (729 particle systems).
- **Conversion** (`nif/particles.py`):
  - Each modifier and controller carries FNV's values; pyffi's older
    field names are mapped.
  - References go to the converted system, its modifiers, and the kept
    emitter, gravity and drag nodes.
  - FO4-only fields take vanilla's values: the same vertex description
    and zero bound as all 729 systems, and no LOD distances and aspect 1
    as most.
  - The system's material goes through the shapes' path, which makes an
    FNV no-lighting shader an unlit effect shader.
- **Grow and fade:** FO4 never uses `NiPSysGrowFadeModifier` (0 of 729),
  so FNV's grow and fade times become a `BSPSysScaleModifier` curve (33
  points over the first emitter's life span).
- **Animation:** sequences drive the emitter's `BirthRate` and
  `EmitterActive`, and a modifier's activity, through the converted
  controllers. Those controllers' own interpolators are idle blends, as
  vanilla's 1,162 `NiBlendBoolInterpolator`s are (manager-controlled,
  value 2). A mesh whose sequences only drive particles counts as
  animated.
- **Mesh emitters and bombs (played 2026-10-11: loads).** The whirlwind's wisps and debris
  emit from the faces of a hidden mesh and are pushed by a bomb.
  - Vanilla's mesh emitter (`fxbitsdebrisspiral01.nif`) points at a
    hidden `BSTriShape` with no shader and no vertex data, only counts.
    The shape's `BSPositionData` (`BSPosData`, half floats) lists every
    triangle corner unshared: 5 triangles give 15 positions, then 15
    normals (the face's), then 15 zeros.
  - An FNV emitter mesh becomes that shape (16 strip triangles give 48
    corners), made once even when two systems share it, under its kept
    parent.
  - The bomb's node is kept like the emitter's. The mesh emitter, bomb
    and position data round-trip vanilla's 9, 24 and 3 instances.
  - The emitter shapes are made before the system's modifiers are
    numbered. The first build made one partway through, which shifted
    every later modifier onto the shape and its `BSPositionData`, and FO4
    crashed loading the whirlwind.
- **Colliders (played 2026-10-11: the snow globe's flakes stay in the
  glass).** The Goodsprings snow globe's 5 snow systems each have a
  `NiPSysColliderManager` with a chain of 15 colliders (the glass sphere,
  planes for the base and the scene inside). They were dropped, so the
  flakes fell through.
  - The manager, `NiPSysPlanarCollider` and `NiPSysSphericalCollider`
    have no version conditions, and their layouts round-trip all 134 of
    vanilla's (63 managers, 68 planar, 3 spherical in 32 effect meshes).
  - A system's colliders follow its modifiers; each names its manager
    (parent), the next collider, its spawn modifier and its node, which is
    kept like the emitter's.
- A controller of a modifier that was left out is left out too. The
  whirlwind's `NiPSysModifierActiveCtlr` named its bomb modifier, and FO4
  crashed entering Goodsprings looking it up
  (`NiPSysModifierActiveCtlr::InterpTargetIsCorrectType`, null modifier).

<a id="parents"></a>**Enable and activate parents (built; fallback fixed 2026-10-25, not played).** FNV's `XESP` (enable
parent: reference, flags) and `XAPD`/`XAPR` (parent-activate-only flag,
then reference and delay, repeating) have FO4's layout. They are copied
from FalloutNV.esm like the room fields.
- The reference is renumbered through every reference the build makes:
  interiors, exterior and actors.
- One that is not built is dropped. Its child then starts as that
  parent's chain leaves it (`placement.starts_disabled`: disabled when
  the parent starts disabled, flipped by the opposite bit), not by its own
  flag (fixed 2026-10-25). Whole map: 236 references showed at the start
  that FNV hides, nearly all under unbuilt parents in cells no door
  reaches (Hoover Dam's dummy cell: 168 power-plant pieces, NCR markers;
  NVWildwastelandCell: 15 Wild Wasteland items); 255 now start disabled,
  10 enabled. Actor-to-actor parents are still dropped (the actors' ids
  are not in the map yet); those children now take the same fallback.
- FalloutNV.esm has 2,484 references and 647 actors with an enable
  parent, and 216 references with activate parents. Placed actors do not
  carry theirs yet.

<a id="lighting-colors"></a>**Cell lighting colors stay as authored** (Vikki and Vance washed
out against FNV).
- FO4's fog formula, from shader 38 of `shaders011.fxp`:
  `t = d·k − c`; `fog = min(cap, t^power)`, with the cap the fog max,
  rising to 1 over the last quarter. That is FNV's formula with a cap, so
  with the same values FO4's fog is never denser than FNV's.
- Converting the XCLL colors from sRGB to linear was tried and rejected:
  the casino went dark wherever no light fell directly. Vanilla authors
  these bytes at FNV's scale: Fallout4.esm's 66 LGTM records have a median
  ambient of 33, directional ambient 29 and fog 70, against FNV's 388
  interiors at ambient 49 and fog 48. So FO4 reads them as display colors.
- The washed-out look was exposure instead; see
  [spike-2-imagespace](fo4_spikes.md#spike-2-imagespace).
- **Fog power is FNV's × 2.2.** FNV blends fog into display colors, FO4
  into linear light, so the same fog amount lifts a dark pixel further
  (36% fog shows black at 63% of the fog color). Raising the amount to the
  2.2 power makes the two match exactly on black; bright pixels get a
  little less fog than in FNV. In the casino, the mid-ground's contrast
  was half FNV's (std. dev. 10–13 against 19–24) with blacks lifted to 23;
  the haze was gone in play after the change. Doc's house stays foggy
  because its lights came out dimmer than FNV's (fixed by
  [emittance](#emittance)).

<a id="color-drift"></a>**Colour drift from FNV (parked, noted 2026-10-11).** Side by side,
the converted region reads less warm and yellow than FNV, and more
"realistic". Both are accepted for now; worth a later look, possibly as a
player option to match FNV's look more closely.
- **Overall image:** FNV's interiors and exteriors are warmer and more
  yellow. Exposure, fog and the cinematic grade already follow FNV
  ([spike-2-imagespace](fo4_spikes.md#spike-2-imagespace)); what is left is
  the colour itself (FO4's tone curve and LUT against FNV's straight,
  clipped display colours).
- **Grass:** FNV's Mojave grass is dry and yellow; in FO4 the same grass
  reads green and alive. Not measured yet (grass shader tint and lighting
  are the first places to look).
- **Bright ground in exteriors:** the dirt path up the Goodsprings water
  tower hill shows near-white (screenshot 198, 195, 178) where FNV shows
  soft tan (141, 124, 86), while the ground beside it matches (about 85
  in both): road over ground 2.4× in FO4, 1.9× in FNV. The land data is
  not the cause: where we draw the road above 0.5 (1,390 vertices), FNV
  paints it at 0.75 and we write 0.79. A colour-tinted test build showed
  the path is `LDirtPathWasteland01`; ground smoothness at vanilla's 0.17
  changed nothing. The exterior then used the Commonwealth's climate (and
  so FO4's weather imagespaces: eye adaptation, contrast, LUT), not FNV's;
  interiors get FNV's grading. The weathers are FNV's since
  ([weathers](#weathers), [region weather](#region-weather)), so the road
  needs a re-check; FNV's weather imagespace modifiers are still not
  converted.
- **Reference: Project Mojave** (`mods/Project Mojave/ProjectMojave.esm`,
  master Fallout4.esm). Its Mojave worldspace has its own climate
  (`00DCMojaveClimate`: `00DCNVWastelandClear`, `00DCOrangeColouredSky01`).
  The weathers keep vanilla's record layout and clouds; the look is in the
  NAM0 colours. Day, against vanilla `CommonwealthClear` and FNV's
  `NVWastelandClear`: ambient (92, 114, 150) / (93, 93, 93) / FNV
  (87, 105, 138); sunlight (255, 249, 242) / (225, 225, 225) / FNV
  (255, 227, 170); sky upper (67, 98, 155) / (38, 64, 99) / FNV
  (50, 71, 135). Its imagespaces are vanilla's with small tweaks
  (saturation and contrast 1.025, eye adaptation) and vanilla's
  `LUT_CW_ClearDAY`. So: clone a vanilla weather and put FNV's colours in,
  as the emittance region weathers already do
  ([emittance](#emittance)); FNV's sun is warmer than Project Mojave's.
- <a id="reference-shots"></a>**Reference shots (2026-10-23).** The user took
  matching FNV and FO4 shots of the Prospector Saloon at noon and midnight
  and of the Goodsprings cemetery lantern at night. What they show:
  - **Noon:** FNV is hazy and muted: grey-amber clouds, soft shadows, the
    brick a dull ochre. FO4 has a saturated blue sky with white clouds,
    hard shadows, and the brick a bright, saturated yellow. The weathers
    may also have differed in that moment (FNV cloudy, FO4 clear).
  - **Midnight:** FNV's night is dark and blue-grey, and the saloon's windows
    are a dim, pale green-yellow with the panes and grime still visible.
    FO4's windows are solid, saturated bright yellow (no detail), the
    ground is lit a bright blue-white, the "ON" bulbs are blown out, and
    the street lamp and its cone are much brighter.
  - **Lantern:** FNV's makes a small warm pool on a dark ground. FO4's
    blooms into a bright yellow sphere and lights the whole ground yellow,
    under a purple sky. Open water shows on the horizon past the region's
    edge, and dark triangle-shaped flecks float around the water tower
    (a particle drawing without its texture, not yet identified).
  - The NPCs' purple faces in these shots were the plugin rename: the
    FaceGen heads named `FaceCustomization\FNVCellSpike.esp`
    ([names](#f3nv-names)).

<a id="addons"></a>**Add-on nodes** (the trash-can fire outside Vikki and Vance showed
its light but no flame).
- The burning barrels are LIGH records whose model, `Barrel02fireLight`,
  holds a `BSValueNode` (`AddOnNode14`). FNV attaches ADDN index 14's
  particle effect there (`MPSFireSmall01`). FO4 uses the same mechanism,
  and the mesh converter dropped the node.
- FO4's ADDN indices differ, so the FNV index's ADDN EditorID picks
  Fallout4.esm's ADDN of that name (`nif/addons.py`):
  `MPSFireSmall01` 14 → 4, `MPSFireMed01` 0 → 5. The smoke add-ons
  (`MPSSmokeMed01` 2, `MPSSmokeSmall01` 35) have no FO4 namesake and take
  `MPSSmokeFireMed01` (6), the smoke FO4's car damage stages use
  (`STAND_INS`, built 2026-11-09, not played; drift).
- An add-on node goes under its nearest kept or [damage stage](#damage-stages)
  node, in that node's space. One under any other hidden node is left out.
- Region (before damage stages): 1 barrel fire kept. The car, truck,
  motorcycle, electric box and fusion generator add-ons sat under
  damage stages.
- The node is written as vanilla's: a NiNode, the index, a flags byte 0.

<a id="mesh-lights"></a>**A light record's mesh (#1009, not built, not played).**
A LIGH can name a mesh, which says where the light sits, moves it and changes
it over time. Ours lost all of that: 862 placed lights in both games and their
DLC have such a mesh.
- *What both engines do* (FNV `0x50D810`, Fallout 4 1.11.240 `+0x454880`): find
  the mesh's light node, take the first light under it (without the node, the
  first under the root), or make one there. That light gets the record's color
  (diffuse), radius (specular) and fade (dimmer). A controller then writes its
  keys over those values.
- *The node's name differs:* `AttachLight` in FNV, `P-AttachLight` in Fallout 4
  (after `P-AttachLightOverride`). Flattened away or under the old name, the
  light sat at the mesh's origin: 669 lights, 525 of them burning barrels, which
  were lit from the foot and not 102 units up at the flames.
- *The light* (`NiPointLight`) and its `NiLightColorController` and
  `NiLightDimmerController` were left out, so 267 lights that change over time
  were steady: alarm klaxons, Little Lamplight's lanterns, electric arcs, the
  blinking vending machines, the Forbidden Zone. 50 emergency lights and Lonesome
  Road's silo elevator lights should move and stood still.
- `nif/mesh_light.py` now writes the light where FNV has it, and
  `nif/scene_nodes.py` keeps and renames the node. The blocks are vanilla's own
  (`AnimatedLightStages.nif`, `VaultUnderLightAnimatedFlicker.nif`): the same
  layout, controller types and `Diffuse` channel name.
- Only light records' meshes have the node, and three movable statics that
  share one with a light. Vanilla also has lights inside statics, activators
  and explosions, where nothing reads them.
- Left out: ambient lights beside the point light (neither engine picks them).

<a id="script-explosions"></a>**Explosions a script places (2026-11-19, not
played).** A script property naming an FNV/FO3 explosion (`PlaceAtMe
MegatonNuke`, the FakeForce pushes, traps) stayed None: properties were made
only for items and placed bases. It now gets the damage stages' explosion
copy (`Destruction.explosion`): a copy of a Fallout4.esm stand-in with the
source's force, damage and radius. The stand-in is the same-named explosion,
else `STAND_INS`, else the one for the source explosion's art
(`MODEL_STAND_INS`): null art to `FakeForce100Explosion`, frag to
`fragGrenadeExplosion`, Fat Man to `FatManExplosion`, pulse, plasma, the
glowing one's burst, the Megaton nuke to `CGPrewarNuke`. The art table also
covers damage stages whose explosion had no stand-in. Raven Rock's own art
shows `CarExplosion`'s look; art with no entry (`FXGeckActivate01`, a flash
with no force or damage) takes a routed stand-in
([explosion routes](#explosion-routes)). The FO3 whole-map build named 29
explosions.

<a id="script-effect-tests"></a>**A script's test of an effect
([#803](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/803), built
2026-12-30).**
`HasMagicEffect`, `ActorHasEffect` and `IsSpellTarget` (which tests the
spell's first effect) ask one of two things:
- **An effect that runs a script** (its associated item is one,
  `CrossRefGraph.runs_script`): its `TES4FX_<effect>` family keyword, which
  every copy of a script effect carries.
  - Four run a script and still become Fallout 4's own effects, which carry no
    such keyword: `PsychoMagicEffect`, `NukaColaAddCap`,
    `SunsetSarsparillaAddCap` and `RestoreAllLimbs`
    (`constants.FALLOUT4_OWN_EFFECTS`,
    [#831](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/831)). They are
    asked for as any other effect is. Those are all four in the two games and
    their DLC; only our own probe tests one.
- **Any other effect**: the Fallout 4 effect it becomes, a
  `TES4Effect_<effect>` property (`consumable_effects.Effects.named`).
  - `RestoreHealth` is `RestoreHealthFood`, `ChemIncDmgResistPsycho` (Med-X)
    its copy on Fallout 3's damage resistance, `PsychoMagicEffect` is
    `ExtraDamage25Psycho`, `StealthBoyInvis` is `ChameleonEffectStealthBoy`.
  - A withdrawal's effects (`AddictRed*`, `AddictionEFFECT`) are
    `abAddictionCount`, which all 25 of Fallout4.esm's addictions carry and
    our own do too. GenericScript only asks whether the player has any
    addiction, so its `Addicted`, which the doctors' cure lines read, is
    exact.
  - An effect with nothing to become (`MorphineEffect` ignores crippled
    limbs, an actor value Fallout 4 lacks; `Concussion`) is a hidden effect
    that does nothing, on the spells that carry it, when a script of the build
    or its masters tests it (`Effects._marker`).
  - A tested effect that would share Fallout4.esm's plain effect of its actor
    value gets a copy of its own (`Effects.by_value`), so the test does not
    find another effect's.
- <a id="effect-properties"></a>**An effect or enchantment a script puts on an
  item** ([#1000](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1000), not
  built; xNVSE's `AddNewEffect` and `GetNthEffectBase`, JIP's
  `SetObjectEffect`) is a property with the source's own name: a `MagicEffect`
  one is `Effects.named` too, an `Enchantment` one an armor enchantment of the
  source's effects (`Equipment.object_effect`).
  - Used by two converted mods. JSawyer Ultimate gives Dean's Tuxedo and
    Kimball's suit the business suit's Speech bonus. YUPDate takes the lasting
    cure off Fixer (`bTemporaryFixer=1`, its default), which then only makes
    the player dizzy: nothing in New Vegas's data lets Fixer hold an addiction
    off for a while, and the mod does the same there.
  - A weapon's enchantment stays unfilled: scripts only cast or dispel those,
    which Papyrus cannot do with an enchantment.
  - It replaces the item's whole object effect, so an armor with Damage
    Threshold would lose it with the old one; the two suits have none.

- <a id="form-messages"></a>**A message in a `Form` property**
  ([#1004](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1004), not built):
  a command that takes any form (JIP's `GetFormDescription`) holds its argument
  as a `Form`, and the message is made for that too, as for a `Message`
  property. Goodies takes an objective's new text from one; unfilled, it
  blanked "Report back to Eddie with information on the NCR's planned attack".

Before, only the Stealth Boy's test asked for the effect. The addictions read
the keyword `AddictionEffect`, which was always true: 13 of Fallout4.esm's
effects carry it, and our radiation sickness, an ability of every player's, is
made of three of them (`HasMagicEffectWithKeyword` counts an effect whose
conditions fail). So `Addicted` was 1 for everyone and the doctors offered
the cure to a player with no addiction. Med-X's read
`StackMedXDamageResist`, from when the player still took Fallout 4's own chems.
Every other test was always false:
- Old World Blues' stealth suit injects Med-X while none is active, so it used
  up all of it in a fight with a limb crippled, as Fallout 3's Prototype Medic
  Power Armor did: ten in 8 s.
- In Hardcore the stealth suit's and Lonesome Road's auto-inject stimpaks
  did not wait for the last one.
- Implant Y-7 never paid for food.
- GenericScript cast `PlayerConcussed` again on each pass. One cast is enough: only the conditions of the
  effect record keep an effect from being added (`MagicTarget::AddTargetData::CheckAddEffect`, 0x140c6c470). Those of
  the spell's own effect entry (here the crippled head) are asked again every second
  (`ActiveEffect::EvaluateConditions`, 0x140c4ee40).

Not covered: `Poison` on a creature's bite, which is an attack spell
(`attack_spells`), so Lonesome Road's tourniquet and Willow's talk of poison
stay unused for it. A mod's test of an effect that its masters' scripts never
test finds a marker or an own copy only on the spells the mod itself carries;
no other built mod has such a test.

**In game:** `zz_fo3_spots/22_effect_tests`, `zz_nv_spots/21_effect_tests`. On
the builds before the fix (2026-12-29) both failed as expected: `Addicted` 1 on
a new player and all Med-X used up. On the round of 2026-12-30 all of it passes
but one check: Perception still read 1 instead of 4 with the head crippled. That
was never the repeated casts, which replace each other, but Fallout 4's engine,
which takes all of it; `F3NV.dll` stops that
([crippled head](../reference/fallout_injury.md#head-perception)). With that DLL
both games pass.

<a id="empty-lists"></a>**Lists that are empty in the source (not built, #987).**
`Items._leveled` and `Items._form_list` make no record when a list has entries
and none converts, but one that is empty in the source is made empty.
`NVDLC03SinkMainComputerSCRIPT` fills `NVDLC03SinkModList`, which the Sink's
shop chest holds, with each upgrade handed in, so the shop has it again after a
restock; without the record an upgrade not bought by then was gone. It is the
only empty list a script fills (20 others that scripts add to have entries).
The rest, 46 in FalloutNV.esm, 8 in Fallout3.esm, 1 in YUP and 6 in Master
Build, are emptied vendor, death and weapon lists. As an entry of a list that
picks one, such a list can be the pick and gives nothing
(`TESLeveledList::SelectLeveledObject` 0x487d00 picks first, then looks inside);
ours used to skip it. Fallout4.esm has 7 empty lists, all without an entry
count (LLCT); ours have none either.

<a id="item-own-script"></a>**An item's script naming the item
(2026-11-19, not played).** `MQ04RollingPinScript` names `MQ04RollingPin`,
the record it rides on; so do the slasher knife, the slasher mask and the
prototype medic power armor. `Items.item` marks an item None while making
it, so its own script's fill read None. `Items.writing` now gives it the
FormID it is being written as before its script fills (equipment's
`SITES` hash, the items' `fnv_id`).
A form list is the same case one step on (2026-12-28, not built). Each
faction outfit's `OnUnequip` asks whether the player still wears anything of
its `FactionGearNV*` list, which holds the outfit itself. Making the outfit
made the list, whose other outfits then asked for the list still being made
and got None: 28 of FalloutNV.esm's 36 outfits lacked at least their own
faction's list. `IsEquipped(None)` is false, so changing from one outfit of a
faction to another dropped the disguise. `Items._form_list` now marks the list
before its entries. A weapon whose script runs on what it hits is marked too.
Three more cases were still None in the builds of 2026-12-31 (fixed, not built):
- a weapon with no script of its own, named by its enchantment's: the Mean
  Sonofabitch's knockdown asks who carries `WeapSuperSledgeMeanie`, so it
  never knocked anyone down. One with an enchantment is marked now, but not a
  creature's built-in weapon, which is never an item;
- a spell named by its own effect's script. `DLC05TeleportSpell` (Zeta) takes
  itself off its bearer, who kept it for good, its script failing ten times a
  second; `DLC05TeleportOutSpell` and the Mesmetron's `MS13MezzedSpell` dispel
  themselves. `ScriptEffects.spell` marks the spell;
- a Caravan card (#989). `NVDLC01CardAddToPlayerScript` rides on Dead Money's
  five Dead Man's Hand cards and asks which of them it is on. `Items._casino`
  read the script before the card was marked, so no card knew itself and the
  challenge never counted one.

  A census of the magic effects of the 12 built game files finds no other a
  script uses, but one idle with no converted clip (`d3rdPHitHead`).

<a id="neck-items"></a>**Neck items (2026-11-19, not played).** FO3's slave
collar (biped Choker, skinned to `Bip01 Neck1` alone) was never built: no
armor rule covered the neck slots and the headgear path is head-only.
Vanilla FO4 has no human neck-only item (slot 50 appears only on dog
collars and inside outfits and helmets). An item whose biped flags are all
Necklace or Choker now takes the `_rules.armor` neck rule
(`ClothesEyeGlasses`, which has no armor-type keywords) and goes through
the outfit path (`Equipment._outfit`), written in slot 50 alone on both
the armor and its addon, third person only. A shape FNV weights to its
neck bones alone (`outfit.on_neck`) keeps the body fit's placement but is
weighted fully to FO4's `Neck` (`outfit.neck_skin`), as FNV weights it to
`Neck1`. The body's nearest-surface weights would tie its upper rim to
the neck base, which FO4's head mesh rises past, and the rim would cut
into the neck when the head turns.

<a id="damage-stages"></a>**Damage stages** (burning cars: `car03`'s six
fires sit under `BSDamageStage` nodes). FNV and FO4 destroy an object the
same way, on the mesh and on the record.
- **Mesh** (`nif/scene_nodes.py:placed_nodes`): FNV's `BSDamageStage`,
  `BSBlastNode` and `BSDebrisNode` are all `BSRangeNode`s with the same
  three bytes (min, max, current) in both games. Each is written as FO4's
  of the same type, name and range, under its nearest kept ancestor (the
  root for a static), with flags `0x2000000F` (hidden; 226 of vanilla's
  243 range nodes). Add-ons, shapes and particles under a stage go under
  it, so the engine shows them at its stages. `car03` now matches vanilla
  `Coupe01_Postwar`: `DamageStage1-3` (2 small fires, index 4),
  `DamageStage2-3` (3 medium fires, 5), `DamageStage3` (1 medium fire),
  `BlastNode2`, `BlastNode4`.
- Census of FNV's destructible models: 56 damage stages and 42 blast
  nodes, 50 stages holding add-ons. Two hulks (`bushulk01`,
  `vertibirdhulk`) hold debris shapes under a stage; the shapes follow
  it, but their collision stays on the root (solid before the stage).
- **Record** (`spike/destruction.py`): xEdit's `wbDEST` is the same in
  both games: DEST (health, stage count, VATS flag), per stage a DSTD
  (health %, index, model damage stage, flags, self damage, explosion,
  debris, debris count), an optional DMDL and a DSTF. FO4's extras (DAMC,
  DSTA, DMDC, DMDS) are optional and left out; DMDT is dropped. The export
  has no DEST, so the block is read from the source plugin. FNV has it on
  21 MSTT, 34 ACTI and 12 CONT records, and each converted one carries
  it into its FO4 MSTT, ACTI or CONT ([projectiles](#shot-projectiles) too).
  FNV's flags byte holds leftover memory (0x7B, 0xC6, 0xCD); only its one flag,
  V.A.T.S. Targetable, is kept, since Fallout 4's next bit lets a large
  creature destroy the object (set by chance on 5 of those records, and on 8
  in Fallout 3). An activator that
  would have become a static (it only loops its mesh) becomes an MSTT
  with its destruction.
- A stage's model (`CarHulk03`) is converted like any mesh. Its
  explosion is a copy of a Fallout4.esm stand-in with FNV's damage, force
  and radius (`ProjectileCopies.explosion`, the projectiles' copier).
  Only `FireExtinguisherExplosion` has a namesake; the rest take
  `STAND_INS`: the cars' `SmallNukeExplosion` → `CarNukeLargeVehicles`
  and `MediumExplosion` → `CarExplosion`, as FO4's own cars blow up
  ([drift](fo4_drift.md)). An explosion neither names is routed
  ([explosion routes](#explosion-routes)). Debris takes Fallout4.esm's of
  the same name, else FNV's own, converted (below).
- <a id="explosion-routes"></a>**Explosion routes** (`spike/explosion_routes.py`,
  2026-11-26, not played). The tables only name vanilla's explosions, so a
  mod's own (and 44 of FalloutNV.esm's 154, 14 of Fallout3.esm's 78) were
  left out. Order: namesake, `STAND_INS`, `MODEL_STAND_INS`, then three
  routes onto a *listed* explosion's stand-in (one the first three place,
  the masters' included): **same art**; **same kind** — its enchantment's
  first effect's Resist Value (fire 52 alike), else that effect, else no
  enchantment, and whether it does damage; **same damage** — damaging or
  not alike. Among several, the same impact data set wins, then the
  nearest outer radius. The copy still takes the source's force, damage
  and radius, and its FormID hashes the source FormID with the stand-in's,
  so no listed explosion moves. Counted `destruction explosion route
  (<route>)`. The light was tried as the kind and dropped: FNV's
  `Explosion768` lights frag, pulse, plasma and fire blasts alike, sending
  incendiary grenades to the pulse grenade.
- Census of every EXPL the routes now place (namesake / tables / same art /
  same kind / same damage): FalloutNV.esm 5/105/11/29/4, Fallout3.esm
  4/60/4/9/1, Anchorage 4/68/7/15/2, Broken Steel 4/70/5/16/6, Point
  Lookout 4/77/8/20/3, The Pitt 4/60/4/9/1; none left out. Stage
  explosions that change: Fallout3.esm's `BusNukeExplosion` (same art as
  `VertibirdExplosion`) and `TRAPLaserTripwireDestroyed` (FakeForce);
  Anchorage's carpet bomb, fuel tank and gun battery (same kind, the
  nearest damaging unenchanted blast: Fat Man's); Point Lookout's muck
  bubbles (the bloatfly's gore pop, the gas trap) and `LimbExplosion`.
- **Debris** (FNV's and FO4's DEBR are the same, xEdit `wbDebrisModel`:
  per model a DATA of percentage, model path, has-collision byte, then a
  MODT). Fallout4.esm has 5 DEBR, none an FNV name, so every stage's debris
  was dropped. Now an FNV debris with no namesake is written as FO4's
  (`FNV_<EditorID>`, FormID hashed from FNV's at `FNV DEBR copy`), each
  model an export holds converted like a stage model, MODT dropped
  (texture hashes). Census: FalloutNV.esm's `InsectGoreBits01` (12 egg
  sac stages, 7 of 7 models), Fallout3.esm's `GoreBits01` (3 of 3), and
  Point Lookout's three, from Fallout3.esm.
- Vanilla's cars (159 destructible MSTTs) write the same stages, plus a
  `stage2` sequence (DSTA) FNV's meshes don't have. Built 2026-11-09,
  not played.

<a id="empty-collision"></a>**A body with no shape** (Zion Trail's
`ZkbBld06Pillar01_lod.nif`: a MOPP tree over nothing, the one such mesh of
its 526). A mod's exporter leaves these behind and FNV loads them as no
collision. `collision.is_empty` skips the body, where the converter used to
stop the whole build on "unsupported collision shape NoneType".

<a id="mixed-collision"></a>**Mixed collision under a MOPP** (walk-through stove in Bison
Steve). The collision converter treated any body whose shape is a MOPP
tree as one triangle mesh. FNV also puts a MOPP over a list of mixed
shapes, and then the mesh reader found no triangles and the whole body
was dropped. That happened to 10 bodies in Goodsprings to Primm:
- `CookingStove` and 6 rubble chunks: a convex hull plus a MOPP mesh;
- `bigpot01`: 7 boxes and 2 hulls;
- the bear trap's base: two MOPP meshes, one under a transform.

The MOPP is only a lookup structure. Now `collision.is_mesh` tells the two
apart:
- a MOPP over a list converts the list;
- a MOPP inside a list converts its triangles through the same winding
  repair as a whole body's;
- a `bhkTransformShape` in a list becomes a convex transform over a
  convex shape, or is baked into a mesh's triangles;
- a bare mesh in a list (`bhkPackedNiTriStripsShape` or
  `bhkNiTriStripsShape` with no MOPP over it) converts as a MOPP inside a
  list does. FO3's `vehicles\truckarmy01.nif` has one and stopped the first
  whole FO3 build (2026-11-19); of the FO3 export's 109 meshes with a list
  shape, it is the only one with a bare mesh in it.

Elric turns each into a compound (`hknpDynamicCompoundShape`). The
stove's children match its render bounds: hull −41…41 × 21…95 × 0…91,
mesh −38…37 × 25…91 × 0…91, render −41…41 × 12…95 × 0…94.

<a id="two-sided-collision"></a>**Collision from both sides** (wall behind the Bison Steve stove).
FNV collides with both sides of a mesh triangle; FO4's character only
with its front. The winding repair fixes a face from its render twin,
but a collision-only box has none.
- `FacRmWallONLY01` is a 12-triangle box (±16 × ±129 × 0–256) inside
  render faces 53 units out. FNV authored 4 of its triangles facing in,
  including half the face toward the stove, so the player walked
  through.
- A fixed or keyframed body's mesh now also gets a reversed copy of each
  triangle not already present (`collision.both_sides`). Dynamic bodies
  keep one side, so their mass is not changed.
- Elric accepts the doubled meshes; the wall's physics bounds are
  unchanged.
- With both sides present the winding repair decides nothing, so these
  bodies skip it ([still bodies](fo4_build_speed.md#still-bodies-skip-repair)).
  Dynamic bodies keep one side and the repair.
- FO4 has no two-sided switch to use instead, as far as vanilla shows.
  All 701 vanilla compressed meshes WWE compared carry shape flags 516
  ([shape](fo4_hknp_writer.md)). `triangleIsInterior` is a welding hint on
  creased, fully shared triangles, not a side. Doubling is still the
  method.

<a id="ragdolls"></a>**Joints** (skeletons standing up in Bison Steve).
The `XRGD` pose was copied, but FO4 has nothing to pose: the bodies
were converted and the joints between them dropped.
- `SkeletonMale50sCasual` has 16 dynamic bodies, 9 limited hinges and 2
  ragdoll joints. Vanilla's `SkeletonClothed01` (824 placements with
  `XRGD`) has 17 bodies, 6 hinges and 10 ragdoll joints in its physics,
  and BSXFlags `0xEA`; ours had no joints and `0x4A`.
- `collision.joints` now writes FNV's `bhkRagdollConstraint` and
  `bhkLimitedHingeConstraint` in FO4's pre-Elric layout (nif.xml
  "Fallout 3 and later", Havok 2010: per body, the twist or axis vectors,
  then the pivot) and lists them on their body.
  - FNV stores pivot, plane, twist, then the motors. This was checked on
    the data: twist, plane and motor are mutually perpendicular for each
    body.
  - Pivots are scaled to FO4 units. A baked `bhkRigidBodyT`'s transform
    moves its side's vectors.
  - The motor is written as none.
  - FNV also lists Havok actions in a body's constraints
    (`bhkOrientHingedBodyAction` on the sentry turret skeletons,
    `bhkLiquidAction` on `dlc03flamerexplosion` and `nukagrenadeexplosion01`).
    They have no `entities`, and reading them as constraints failed those
    four meshes' conversion. FO4's physics (`hknpPhysicsSystemData`) has no
    actions, so they are left out like any other kind we do not write.
- A mesh with joints sets Articulated (`0x80`).
- **Played: still a solid object with glitchy physics.** The collision
  converter hung each body on a new node off the root, and the visible
  parts stayed on the root, so the bones moved and the mesh did not.
  A jointed mesh now keeps every node with a rigid body, and the nodes
  between it and the root, as animated meshes keep theirs
  (`animation.with_parents`). Each part goes under its bone and each body
  on that bone's node, as vanilla's skeleton has a node per bone.
  `SkeletonMale50sCasual` keeps Torso → Head and both arms, Pelvis →
  right leg, and the left leg and Skull01 as root nodes.
- Elric's output now has `hkpLimitedHingeConstraintData` and
  `hkpRagdollConstraintData`, as vanilla's skeleton does.
- <a id="joints-animated"></a>**An animated jointed mesh keeps its bodied nodes
  too (#684).** It kept only the nodes a sequence moves, so
  Fallout 3's `traps\brahmincorpsetrap1.nif`, whose `Unequip` moves the first
  chain link alone, had its seven other bodies on empty nodes and every visible
  part on that link. Its corpse, a keyframed body of weight 95, was also written
  as fixed, which no script can free. Of the 304 jointed meshes in both games
  and 81 in the DLC, 11 are animated and three lost a bodied node: this one, the
  museum's P-51 (`vehicles\mustang.nif`, 23 of 25) and the sidewalk grate's
  hinge, a fixed body. Played on the test laptop as loose meshes (2026-12-30):
  the corpse swings and hits for 40, the P-51 hangs as before, the grate opens.
- <a id="skin-bones-kept"></a>**A skinned jointed mesh keeps its skin's
  bones too** (2026-11-19). The first whole FO3 build stopped on FO3's
  `clutter\skeleton\westfathercorpse.nif` and `westmothercorpse.nif`: a
  skinned corpse whose skin also names bones with no rigid body. Only the
  bodied bones were kept, and skinning looked up a bone that was not
  (`KeyError` in `animation.skin`). Whenever a mesh keeps any node (animated,
  jointed or holding particles), `convert_static._bones` now keeps every
  skinned shape's bones as well. Of the FO3 export's 73 meshes with a skin and
  a constraint, particles or a controller manager, only these two failed;
  every mesh that converted before keeps the same nodes.

<a id="locks"></a>**Locks and keys** (everything open; the maintenance key on a table
could not be taken).
- **Locks:** `XLOC` was never written. FNV has 426 locked references.
  FO4's XLOC (16 bytes: level, key, flags, 4 more) numbers its levels as
  FNV does: 0, 25, 50, 75, 100, and 255 for "requires key". Vanilla uses
  level 0 on 490 of its 1,358 locks, so 0 is a lock tier, not "none".
  The level and flags are copied, and the key is made as an FO4 key.
- **Inaccessible doors** (built 2026-11-24, not played): FO3/FNV mark a
  door that never opens with REFR flag 0x100, Inaccessible (Fallout3.esm: 48
  door references, 6 of them also locked (5 at level 100, 1 at 50); 20 in
  Vault 101, mostly `VDoorSlidingOFF01`). The flag was dropped, so those
  Vault 101 doors opened (played 2026-11-23). FO4 has the same door flag
  (xEdit's REFR flags for DOOR) and a lock level 254 Inaccessible (42 vanilla
  references). Such a door now gets both (`cell.inaccessible`), over any lock
  it had, which a lockpick could open.
- **Keys:** KEYM was placed as a static stand-in. It is now an item:
  `pack_keym`, laid out as 134 of vanilla's 177 keys (preview
  KeyChainsAlt, the most common), made by `Items` like a misc item.

<a id="lock-script"></a>**Skill gates and the lock script (built 2026-10-22; a locked
terminal played 2026-11-05 and fixed below, not replayed; locks not played).** FNV opens a lock of level L (0 to 100) at Lockpick L and
a terminal at Science L. FO4's lockpicking and hacking keep their own
minigames, on the source's numbers since 2026-12-14
([ours](../reference/fallout_lock_hack_pickpocket.md#ours)); their tiers are held by the hidden `FNV_SkillGates` perk
([fo4_perks.md](fo4_perks.md#skill-gates)): Advanced (50), Expert (75) and
Master (100) open at the FNV skill of the same number, read live. That
leaves two things FO4's tiers cannot say:
- **Easy (25).** FO4's Novice tier holds both 0 and 25 (xEdit's FO4 XLOC
  enum: 1 and 25 Novice, 50 Advanced, 75 Expert, 100 Master) and has no
  gate. FalloutNV.esm: 73 placed locks and 17 placed locked terminals at 25.
- **Password notes.** An FNV terminal's PNAM names a note that unlocks it.
  FO4's passwords are KEYMs (39 of vanilla's 177 keys, EditorID
  `*Password`, 37 on `Holotape_Prop.nif`), which have no text, so the note
  stays a note. FalloutNV.esm: 23 TERMs have one, on 22 placed locked
  terminals (4 of them key-only).

`spike/locks.py` gives such a reference `F3NV_FalloutLock`
(`static_scripts/fallout4/`). While the reference is locked, it blocks
activation (`BlockActivation`, set on load and on every lock change). On the
player's activation it unlocks when the player holds the password note. It
refuses with "Requires Lockpick 25" (or Science) when the skill is below the
current lock level. Otherwise it passes the activation on to the game
(`Activate(ref, true)`, vanilla's HaircutScript pattern), which starts the
minigame. FNV has no leveled locks (0 of 426), so the live lock level is
FNV's. The note is whatever the note converted to: a paper note (BOOK) or a
holotape (NOTE), both inventory items.

**Locked terminals threw the player out (fixed 2026-11-05).** At The Bison
Steve Hotel's terminal (`DefaultUnlockTermDESK1Easy`, Easy), the player
started to use it and stood back up. The record, the mesh
(`terminaldesk01terminal.nif`, byte-identical to the 2026-10-25 build) and
the terminal's own script had not changed: this was the first locked
terminal played. A terminal is used in two steps. The player's activation
walks them into it like furniture, then the game activates the terminal
again to open the hacking or terminal menu. `Activate(ref, true)` let the
first step past the block, but the second met it, so the player was sent
out. No vanilla script passes a terminal's activation on this way; vanilla
uses that pattern on chairs that open their own menu (`HaircutScript`,
`SurgeonScript`), traps and doors. Now a terminal is unblocked and activated
normally (the repeated `OnActivate` returns at once, as it is no longer
blocked). It is blocked again in `OnExitFurniture` while still locked; a
successful hack unblocks it through `OnLockStateChanged`. Locks keep
`Activate(ref, true)`.

Drift: a password note opens the terminal on activation rather than showing
FNV's password menu entry; an Easy lock shows FO4's Novice prompt and is
refused by a notification, not greyed out.

<a id="lock-command"></a>**Lock and Unlock keep the level and the as-owner flag
(fixed 2026-12-17, not built or played).** FO3/FNV's `Lock [level] [as owner]`
locks the reference and, when the level is not 0, sets it (GECK `Lock`: "Lock 0
(default) will lock it but NOT change the lock level"); `Unlock [as owner]`
takes the one flag. FNV's handlers read both arguments (`FUN_005cbf80`,
`FUN_005cc120` in `tesscriptfunctions.cpp`) and, as owner, call the same
routine with false on lock and true on unlock. FO4's `Lock(abLock, abAsOwner)`
has no level, so `lock 75` used to become `Lock(75)`: 75 read as "lock", the
level was dropped and the door kept its placed level; `lock 0` became
`Lock(0)`, an unlock. Now `lock` is `TES4Polyfill.LockAtLevel(ref, level,
owner)` (`Lock(true, owner)`, then `SetLockLevel` when the level is not 0; FNV
stores the level as one byte, so `Lock -1` is 255, needs a key)
and `unlock` is `Lock(false, owner)`. In the converted script stage (newest
copy of each script, mods included): FO3 117 literal levels in 74 scripts and
2 variable ones; FNV 347 in 189 and 1 variable; FNV 6 `Lock(0)` in 6 scripts
(the Lucky 38 elevator in NVCRMrHouseSCRIPT, the McCarran interrogation door,
the Vault 11 extermination chamber) that unlocked and now lock. No vanilla or
DLC script passes the as-owner flag as 1.

<a id="getlocked-states"></a>**GetLocked has three values (fixed 2026-11-18, found by
the FO3 tutorial run).** FO3/FNV's `GetLocked` returns 0 unlocked, 1 locked,
2 locked beyond skill: the FNV decompilation (`FUN_0059d010`) returns 2 for a
lock at the impossible level and for a terminal the player was locked out of
by failed hacking (GECK wiki: "player failed at hacking or lock level is
impossible"). The script stage mapped it to FO4's Bool `IsLocked()`, so
CG04Script's `CG04OverseersTerminalREF.getLocked == 2` became `IsLocked() ==
2`, true for the still-locked terminal, and at CG04 stage 0 the tutorial
message "You are now locked out of the terminal" opened before the player
had touched it. Now `GetLocked` is `TES4Polyfill.LockState(ref)`. Its FO4 row
carries the `number` flag, so `== 1` and `== 0` stay comparisons instead of
folding into a Bool. Scripts comparing with 2: FO3 1 (that tutorial line),
FNV 5 (3 `== 2`, 2 `!= 2`).

**What 2 means (corrected in code 2026-12-14, not built or played).** For a
lock, 2 is its break count (0x59d010 asks the count, not the level), so a
key-only door is 1. Only a terminal is 2 at the key-only level. Ours
returned 2 for every key-only lock, which 19 checks of `== 1` or `!= 1` on
doors read (FO3 6, FNV 4, Dead Money 6, Lonesome Road 1, Broken Steel 2).
`F3NV.dll` counts a hacking lockout on the terminal's lock, as a broken
lock is counted, so `IsLockBroken` answers both and the FO3 tutorial's
lockout message appears again.

<a id="message-buttons"></a>**Message box buttons keep their conditions (built 2026-11-05, not yet
played).** The Bison Steve Hotel's broken elevator asks to be repaired
(`BisonElevatorMessage`, "Repair 35 or higher required"). The player, below
Repair 35, chose Repair Elevator and the elevator was repaired. Deputy Beagle
then took it to the second floor. In FalloutNV.esm the button's ITXT is
followed by a CTDA, GetActorValue Repair (39) >= 35, which hides it below
that. The export kept only button texts, so every button showed. Now
`export_MESSAGE` writes each button's CTDAs as
`Button[i].Condition[j].Raw` by position. The build converts them with
`say_topics.conditions_of` against the readables' form map, and `pack_mesg`
writes them after the button's ITXT, FO4's 'Menu Button' layout (xEdit
`wbRecord(MESG)`; Fallout4.esm's 72 MESG CTDAs all sit after an ITXT). A hidden button keeps its index, so the scripts reading the
button pressed are unchanged. Seen in game (2026-12-16): FO3's schematics
workbench with only the Dart Gun schematic showed two rows, None and Dart
Gun. The engine blanks a failed button to " " in `MessageBoxData::buttonText`
and the movie's list leaves it out
([test bridge](fo4_story_tests.md#instance)).

Scripts make their messages before the dialogue's form map exists (mirror
globals for quest variables, objectives, reputation and karma), so the first
build left 41 FalloutNV.esm buttons ungated. A message with gated buttons is
now written once that map is known, beside the perks (`cell._rules`,
`ObjectScripts.write_gated_messages`), with the items and notes its
conditions name in it ([part tests](#effect-condition-forms)). One requested later is written at
once. `IsHardcore` reads FNV's Hardcore global ([Hardcore](fo4_hardcore.md#built)), so Dead Money's
autodoc "cure exhaustion" shows in Hardcore mode. A button whose conditions never pass in this build
(`never_true`: they test a form it lacks) gets `NEVER_SHOWN`, a test that is always false (the player is not
the player's base).

A button whose conditions still cannot convert shows always, counted as
`message button not gated: <function> (<message>)`. Left on the 2026-11-05
whole build, 9 of FalloutNV.esm's 136:
- 6 on the NCR emergency radio (`VEFR01NCREmergencyRadioMSG`):
  `PlayerInRegion vMapCanSupportPCHere`, a region the build does not convert.
- 3 on the trap computer's grenade rearm (`TrapComputerRearmGrenadeTypeMsg`):
  `GetItemCount` of the frag, pulse and plasma grenades, which converted as
  statics in that build (thrown weapons are weapons since 2026-11-06, not
  deployed or played: [thrown weapons](fo4_thrown_weapons.md#built)). Gated buttons
(conditions): FalloutNV.esm 136 (259), Dead Money 18 (28), Honest Hearts 11
(14), Old World Blues 47 (100), Lonesome Road 14 (18). Gun Runners' Arsenal and
the courier packs have none. `say_topics.conditions_under` picks one button's
or terminal item's conditions out of the record (terminals used their own
copy).

<a id="destroyed-doors"></a>**A destroyed door blocks the way (hotfixed 2026-11-05, not yet
played).** FNV's destroyed door cannot be used, by the player or by NPCs'
paths: the hotel elevator's two load doors are destroyed on load by
`GenericDestroyOnLoad` triggers (`linkedref.SetDestroyed 1`) until the player
repairs them. FO4's `SetDestroyed` sets a flag a door ignores, so the elevator
stayed usable. The FO4 `TES4Polyfill.SetDestroyed` now also locks a destroyed
door that is unlocked at level 254, Inaccessible (xEdit's FO4 lock levels),
and unlocks a door locked at that level when it is no longer destroyed. FNV
locks run 0 to 100 and 255, so 254 marks this lock alone.

<a id="destroyed-talkers"></a>**A destroyed talker finishes its talk (#972, not yet
played).** Dead Money's Gala Event control panel is a talking activator whose
script runs `Activate`, then `SetDestroyed 1`, so it can be used once. In
FO3/FNV the talk is open by then and goes on. FO4's `TESObjectREFR::IsDead`
(0x517560) answers yes for a destroyed reference that is no actor, and a
scene's dialogue action ends at once for a dead speaker (0x63E0F0, again on
every update in 0x63EC20), so the greeting scene ran without a line and the
event could not be triggered. `TES4Polyfill.SetDestroyed` on a talker in a
talk (`InConversation`) now fills the destroyed list at once, which is what
`GetDestroyed` reads, and sets FO4's flag when the talk is over
(`DestroyAfterTalk`). `Say` plays on a destroyed talker, so the speakers that
are destroyed on load (Father Elijah's at the fountain, Mobius's intercom,
Ashur's) need nothing. Census of both games, their DLC, YUP, Master Build,
Willow, Bounties III and the Unofficial FO3 Patch: this panel is the only
talker destroyed before its first line; six lines destroy the talker they are
said through as they end (REPCONN's intercoms, Hoover Dam's control panel).

<a id="restrained"></a>**Freeing a restrained actor (hotfixed 2026-11-05, not yet played).**
Deputy Beagle stayed sitting on the floor of The Bison Steve Hotel after the
player freed him. His trace shows the freeing line
(`000E501C`) ran to its end: `BeagleFollow` and `BeagleCaptured` went to 1
and stage 25 was set. His records (the three packages, his base, his seat
`FFCaptiveMarker`, the quest and its aliases) and his scripts match the
October builds. The one gap found is order: FNV's line re-evaluates first
(`PrimmDeputyRef.evp`), then unrestrains (`setrestrained 0`), so nothing
re-evaluates his packages once he is free. Vanilla FO4 always frees a
captive the other way round (`DefaultCaptiveActor`,
`DefaultCaptiveAlias`, `REPrisonerScript`: `SetRestrained(false)`, then
`EvaluatePackage()`). `setrestrained` now converts to
`TES4Polyfill.Restrain`, which sets FO4's restrained state and, when the
state changed, re-evaluates the actor's packages. 61 of the 237 converted
calls sit in GameMode blocks (`OnTimer`) that re-assert the state every pass,
such as the crucified victims'. A call that changes nothing re-evaluates
nothing, so they are not disturbed. While tracing, each change logs
`restrained` with the package chosen and the sit state, so a failure still
shows its cause. The mechanism is not confirmed; if he still
sits, the `restrained` line names the package he is running.

<a id="set-alert"></a>**SetAlert draws the weapon (built 2026-11-29, not yet played).**
FO3/FNV's `SetAlert 1` puts the actor on alert with the weapon out (GECK:
"weapon drawn", an animation state only). On the 2026-11-29 play, Ringo's
trigger called FO4's `SetAlert(true)` with his 9mm equipped, and he met the
player with it holstered. FO4's alert does not draw a weapon. Vanilla
FO4 never calls SetAlert (two commented-out calls in `QF_Inst302Combat`) and
draws with `DrawWeapon()` in 6 scripts. `setalert` now converts to
`TES4Polyfill.Alert`. It sets FO4's alert state, and when alerting it also
draws it, asking again when the game refuses
([weapon out](nvse_script_language.md#weapon-out)). Clearing only clears; the
AI holsters the weapon out of combat. This is not the Oblivion
mistake ([paired commands](../commentary/script_convert.md#paired-onoff-commands-asymmetric-map)):
the alert state still turns on and off. Sites: 34 calls turn it on and 17
turn it off. The on calls are FalloutNV.esm's 17 scripts and 3 result
scripts, Fallout3.esm's 3 and 8, and BrokenSteel.esm's 3. The `alert` trace
line logs each call.

<a id="readables"></a>**Books, notes and terminals (built 2026-10-14, played 2026-10-21).**
They were statics of their meshes. `spike/readables.py` now makes each
one FNV's FormID keeps, whether a reference places it or a script gives it
(`Items` hands BOOK and NOTE to it). Each FO4 target was checked against
Fallout4.esm and xEdit's layouts:

| FNV | FO4 | Evidence |
|---|---|---|
| Text note | Paper note (BOOK), FNV's mesh when it has one | as before; vanilla's note fields (BoS302BIngramBackupNote) |
| Image note (5) | Paper note showing the image: `<img src='img://Textures/...'>` | vanilla's 2 notes with images use that tag |
| Voice note (34) | Holotape (NOTE, [below](#holotapes)) | vanilla's 133 voice holotapes |
| Sound note (2) | left out | no vanilla holotape is type Sound (0 of 167) |
| Book | BOOK: FNV's mesh, name, text (DESC), value, weight, script; Can't Be Taken (FNV DATA 0x2 = FO4 DNAM 0x2) | xEdit both games |
| Terminal | TERM ([below](#terminals)) | 778 vanilla terminals |

<a id="skill-books"></a>**Skill books.** FNV raises the skill by 3
(`fBookPerkBonus`; Comprehension's entry point adds 1) for every copy read;
Fallout 3 by 1 (Fallout3.esm sets no `fBookPerkBonus`, so its exe default
1 holds, read through the masters' GMSTs by `export_index.setting`),
and uses the copy up. FO4's teach-on-read is DNAM Add Perk: 113 of
vanilla's 327 books, every magazine; Advance Actor Value and Add Spell are
on none. A perk is added once per book record, so it cannot count copies:
not a true equivalent. A skill book instead runs `F3NV_SkillBook`
(ObjectReference's OnRead, raised on every read): the helper
plugin's skill actor value + 3, and the copy removed. In combat it refuses
and keeps the book, as both games do, and a read shows "Speech increased by
3" and counts towards Books Read ([rules](../reference/fallout_skill_books.md#ours),
in code 2026-12-14, not built or played). Comprehension (built, not played): each FNV perk with an Adjust Book Skill Points (11) Add Value effect is a `BonusPerks` entry on its own converted perk, adding its value when the player has it.

<a id="talking-activators"></a>**Talking activators** (`spike/talking_activators.py`,
built 2026-10-31, not yet played). FNV's intercoms, loudspeakers and
radios are TACTs (87); the stations are radio transmitters, and the rest
had been left out, so no line could play through one. FNV's
`[talker.]SetTalkingActivatorActor <actor>` lets the talker pass the actor's
GetIsID in the actor's voice; `IsActorTalkingThroughActivator` tells the two
apart (91 FNV lines, 43 FO3: Ramos's and Benny's intercoms, Chris
Haversam, Black Mountain's radio, Tenpenny's intercom). Fallout 4 has
neither (its `IsTalkingActivatorActor` has no setter and no vanilla use);
vanilla intercoms are TACTs carrying the speaker's voice type (43 bases,
e.g. DmndEntranceIntercom with Danny Sullivan's), said through a quest alias.
- **The record.** EDID VMAD OBND FULL MODL PNAM FNAM VNAM, vanilla's order.
  The voice type is that of the actors the talker speaks as when they share
  one (FNV's HVIntercomUseless has none of its own), else the talker's own.
- **Talking as.** The Skyrim path's design
  ([record_convert_dialogue.md](../commentary/record_convert_dialogue.md#fallout-talking-activators)):
  `scan_pairs` pairs each talker with the actors its call sites name; each
  actor gets a FLST of its own base (`TES4TalkingAs_<actor>`, all in
  `TES4TalkingAsLists`), and `TES4Polyfill.SetTalkingActivatorActor` moves
  the talker's base into the actor's list. A talker speaking as one actor is
  written into that list already: FNV's intercom scripts end in a plain
  `Activate`, which converts to letting the activation through, so FO4
  would open the dialogue before OnActivate moved the base.
- **Conditions** (`conditions.talking_through`). A Subject or Target
  `GetIsID(actor) == 1` becomes `GetIsID(actor) OR IsInList(list)`, run on
  the same side. Target-side (2026-11-16, after play: FO3's CG02 intercom
  scene stalled) covers a line said *to* the talker: Dad's "Jonas?" tests
  its target is Jonas, and the scene's listener is the intercom.
  `IsActorTalkingThroughActivator` below reads only the Subject tests.
  `IsActorTalkingThroughActivator == v` (or `!= v`) becomes
  `GetIsID(actor) == 1 - v`: given the line passes, the speaker is the
  actor or its talker, so "through a talker" is "not the actor". Ramos's
  intercom lines need `== 1` and Benny's face-to-face greetings `== 0`, so
  neither plays from the wrong side.
- **Faction tests** (2026-11-26). A line may name the speaker by faction
  instead: Tenpenny's intercom lines test `GetInFaction TenpennyGuardFaction`
  and talking-through `== 1`, and the intercom's script speaks as Chief
  Gustavo or the day guard. A Subject or Target `GetInFaction(f) == 1` is
  OR'd with `IsInList` of every talking-as list whose actor is in `f`
  (`Talkers.form_map` keys them `(TALKING_FACTION, f)`, from each actor's own
  or template factions), and talking-through becomes `GetInFaction(f) == 1 - v`:
  the talker is in no faction. Before, both lines (`00003102`, `0001F5F8`,
  whose result scripts open the gate on a return visit) were left out.
- **The greeting** (2026-10-31, after play: Tabitha's dish hut transceiver
  stayed silent). An intercom's lines are GREETING lines, which play in the
  shared greeting scene. Its starter line passed only for the NPCs those lines
  name (GetIsID), never for a talker. It now also passes for a talker in such
  an NPC's talking-as list (`IsInList`, `Conversations.greeting`).
- **Activation opens the greeting** (2026-11-01, after play: the REPCONN
  lobby intercom stayed silent). FO4's own activation of a TACT opens no
  Greeting. Vanilla starts its intercoms' lines from scenes. On the
  2026-11-01 00:24 build, `REPCONEnterScript` ran
  `SetTalkingActivatorActor ChrisHaversamREF` and then
  `REPCONLobbyIntercom.activate player` (VMS01 stage 15 traced). After that,
  the intercom said only FNV_GenericAdult's HELLO bark "Hey." (0017529D),
  which its voice type passes. It never said Chris's GREETING 000CD87D. A
  player's activation of a TACT is now `TES4Polyfill.TalkerActivate`. Given
  the `TES4Talk_GREETING` scene, it calls `StartConversation` with the talker
  as Speaker, so the first passing GREETING line plays as whoever the talker
  speaks as. Anyone else gets the game's activation. This applies to a named
  reference whose base is a TACT, or a bare `Activate` in a script on one.
  A TACT's OnActivate always consumes activation, so the bare `Activate` is
  kept rather than dropped as a passthrough. FNV has 10 sites: 8 TACT
  scripts (Chris's, Ramos's two, Benny's, the Tops waiter's, Tabitha's
  dish-hut radio, CG02's diner intercom, Hoover Dam's override box) and 2
  trigger lines (`REPCONEnterScript`, `VTopsAmbushTriggerSCRIPT`).
  Not yet played.
- <a id="talker-default"></a>**A talker whose script leaves it to the game
  (2026-12-31, not yet built).** Only scripts with an `Activate` line opened a
  greeting, but FO3/FNV's own activation opens one for any talking activator.
  Seen on the test laptop: E on Point Lookout's cathedral intercom, three
  times, opened nothing, and `DLC04MQ02` needs that talk. A talker that a
  GREETING line names and whose script, if it has one, has no `OnActivate`
  block now carries `F3NV_Talker` (`talking_activators.greeters`): it blocks
  Fallout 4's activation and opens the scene every NPC's E opens
  (`Hub.greeting`, a master's for a DLC).
  - 10 of them: the Rivet City bridge's intercom and President Eden's screen
    (Fallout3), Margot and Liberty Prime's head (Broken Steel), the cathedral
    intercom, the bank teller and Marcella's speaker, not placed (Point
    Lookout), Elijah's hologram and his speakers (Dead Money), the Think
    Tank's screen (Old World Blues). FalloutNV has none. Of the converted
    mods Autumn Leaves has 7.
  - A talker no greeting names stays silent, as in FO3/FNV.
  - FO3/FNV open no talk either when no greeting passes, but Fallout 4
    [waits on a topic with no passing line](#way-on). Eden runs out at a stage
    of `MQ09` other than 40 and 50 once his Say Once line is said, and Autumn
    Leaves' James panel after its one line. So the greeting ends in a silent
    line for the plugin's own talkers, which ends the talk
    (`Conversations._nothing_to_say`; voices as for the ways on). Each
    plugin's line names its own talkers only, so it never answers for a
    person or another plugin's talker.
  - `TES4Polyfill.OpenGreeting` is what `F3NV_Greeting` did, shared with
    `TalkerActivate`: it waits for another actor's talk
    ([greeting waits](#greeting-waits)) and stops a greeting scene left playing,
    which `OpenConversation` alone would take for a talk still open.

<a id="terminal-hum"></a>**Terminal hum** (`spike/placed_sounds.py`, built
2026-11-30, not played). FNV's terminals loop a hum (TERM SNAM, on 267 of
268 the same SOUN). FO4's terminal record has the field, but writing it
crashed the game, so a sound marker of FNV's sound is placed where each
terminal stands (184 in FalloutNV.esm). Every one of Fallout4.esm's 22,038
enable parents is persistent, and a temporary reference cannot be one: a
persistent terminal's marker names the terminal (44), a temporary one's
takes the terminal's own enable parent if it has one (4), else nothing can
switch the terminal (136).

<a id="terminals"></a>**Terminals** (`spike/terminals.py`). Field by field
against FNV's TERM:
- **Text.** DESC is FNV's welcome text, shown above the menu of that
  terminal page; it becomes BTXT (body text), as vanilla's sub-menus carry
  theirs (538 of 778 have BTXT). NAM0 is left empty, so FO4 shows its own
  RobCo header where FNV showed its server lines.
- **Menu items.** ITXT, RNAM (FNV's result text), ITID (item i is ID i+1,
  vanilla numbers from 1) and the item's conditions (converted as a
  line's, [below](#terminal-conditions)). The type
  (ANAM): a sub-menu is 4 with TNAM, as vanilla's 350; a displayed note is
  8 (Display Text) with the note's text in UNAM, as vanilla's 1,804, or
  [its picture](#terminal-pictures); Force
  Redraw (FNV item flag 0x2) is 6, which vanilla uses on toggles whose
  conditions change; `ForceTerminalBack` is 5 (Return to Top Level, used on
  vanilla's Yes/No confirmations; FNV goes back one level, so deeper menus
  differ); anything else is 8 with no text, as vanilla's script-only items.
- <a id="terminal-pictures"></a>**A displayed image note (in code since
  2027-01-01, [#1026](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1026), not
  built)** is 16 (Display Image) with the picture's path in VNAM: seven items
  of Fallout 3 (Pinkerton's two photos of Harkness, the Overseer's scouting
  photos, the metro map), three of Point Lookout (Wan Yang), and one of Master Build. Before, they showed
  nothing. No vanilla terminal uses the type, but Fallout4.exe carries it
  through: selecting the item enters mode 5 (0xB0CE70), 0xB0E800 loads the
  texture and hands it to `TerminalMenu.swf`'s `LoadDisplayImage`, which puts
  it unscaled at (51, 119) of the 826x700 screen (every picture is 512x512);
  Accept goes back to the menu (0xB0F040). Play case:
  `tests/story/zz_fo3_spots/28_terminal_pictures`. A displayed voice note shows
  nothing in FNV either (0x757F70 handles only sound, text and image notes).
- <a id="terminal-conditions"></a>**Item conditions wait for the build's forms (fixed in code 2026-12-31, not
  built).** An option whose conditions cannot convert is left out, counted as
  `terminal item left out: <function> (<terminal>)`. Until this fix
  terminals converted against a short form list of their own, gathered
  while the cells were placed: no quest objective, no perk and no item
  that only an option tests. The built plugins lacked 121 options:
  FalloutNV 23 (the Hidden Valley self-destruct password, the Nellis
  array, the Lucky 38's elevators, Vault 34's reactor door), Old World
  Blues 34 (the X-8 and X-13 tests), Dead Money 3, Lonesome Road 3,
  Honest Hearts 1, Fallout 3 19, Anchorage 23 (its strike team), Point
  Lookout 8, The Pitt 6, Broken Steel 1; and 45 more in seven mods, 20 of
  them in YUP and 10 in the Unofficial Fallout 3 Patch. A terminal now takes its FormID
  when first named and is written once the dialogue's form map is known
  (`Terminals.write_held`), as a message with conditioned buttons is, and
  both kinds' tests join that map ([part tests](#effect-condition-forms)).
  Checked in scratch against what the built plugins hold: every option of
  the terminals they place converts (FalloutNV 534, Fallout 3 all but
  two). Those two never show in FO3 either: `Daily Affirmation` tests
  `GetIsID` of no form for 6.
- **Item scripts.** FO4 runs `Fragment_Terminal_NN(ObjectReference
  akTerminalRef)` of the TERM's fragment script for item ID NN. The VMAD
  is xEdit's wbVMADFragmentedPERK (bind version 3, the script entry, then
  per fragment its ID, a 1, script and function), as all vanilla terminal
  VMADs. For the FO4 target, script_convert now writes one fragment script
  per TERM (`script_convert/terminal_fragments.py`, `FALLOUTNV_TM__<id>
  extends Terminal`): the item's script converts as a TopicInfo fragment
  whose subject is the terminal, and Add Note adds the note. FalloutNV.esm:
  140 TERMs have one.
- **The terminal's own script.** FNV's TERM SCRI (20 of 344, e.g.
  Lucky38MainframeSCRIPT, which sets vfreeformlucky38 20) attaches as a
  plain script ahead of the fragment block; wbVMADFragmentedPERK makes the
  fragment block optional, so a terminal with only its own script writes
  just that. Vanilla puts plain scripts beside fragments on 5 of its 207
  scripted TERMs.
- **The user's spot.** A FO4 terminal is furniture: vanilla's carry
  keywords (AnimFurnDeskTerminal, PlayerPathToFurniture,
  FurnitureForce1stPerson), MNAM `0x40000001`, a marker model and one
  marker (SNAM: offset, heading, all entry sides). These are copied from
  DN054_ZekesTerminal (TerminalOn.nif). The marker stands where vanilla's
  stands relative to its screen: 55.2 out along the screen's facing and
  79.3 below its centre (TerminalOn.nif's screen centre (0, -5.8, 79.3),
  marker (0, -61, 0)), facing it. FNV's six terminal meshes face +X,
  FO4's -Y.
- <a id="terminal-facing"></a>**Facing -Y (built 2026-10-16, not yet
  played).** FO4 offers a terminal only to a player standing within about
  60° of its mesh's -Y side.
  - **Where that comes from (exe, 1.11.240).** In the crosshair pick's
    target filter (0x996E30), a TERM (form type 0x37) is rejected unless
    -(the mesh's local Y axis · the flat direction from the terminal to the
    player) is at least `fMinTerminalActivateDotProduct` (0.5). "The
    terminal" is the reference's own position (REFR +0xD0, read at
    0x9971B0), not its screen or bounds.
  - **Vanilla agrees.** All 777 vanilla TERM markers sit straight out
    along -Y.
  - **The failure.** Our terminals kept FNV's +X screens, so they showed
    no prompt from the front.
  - **The fix.** `nif/terminal.py` turns each child of the root about Z so
    the screen faces -Y. Elric bakes those transforms into the physics,
    as it does any node's. The marker then sits vanilla's way:
    (0, -55.2, -79.3 from the screen centre), heading 0.
  - <a id="terminal-origin"></a>**Over the origin (2026-11-19, not yet
    played).** The turn alone fails a screen far from its mesh's origin:
    the angle is measured from the origin, so a player in front of such a
    screen can stand on the origin's +Y side. FO3's Overseer terminal
    (`VOverseerTerminal01.nif`, `CG04OverseersTerminal`) has its screen
    about 300 units out; turned, the user's spot sat at (31.6, 248.8) from
    the origin, dot -0.99, so it never showed a prompt. The mesh's children
    are now also shifted flat so the screen centre sits over the origin
    (`_moved`), and every screen mesh's spot is (0, -55.2), dot 1.
    - Affected before: FO3 `voverseerterminal01` (2 placed,
      CG04OverseersTerminal) and `planetariumcontroldeskcontrols` (1 placed,
      MQ02MuseumPlanetariumTerminal02, below); FNV `voverseerterminal01`
      (1 placed, Vault03OverseersTerminal). Every other screen mesh passed
      already (the shift is 5 to 83 units on them).
    - **A root's own collision** would not turn with its children, so that
      mesh was left facing +X (the planetarium desk: spot (813, -17), dot
      0.02). The collision now moves to a new child node,
      `TerminalCollision`, which turns with the rest. `elric.graft` now
      finds a collision node added after the Havok input by the block
      itself; it used the index from before `without_havok` renumbered.
    - **OBND.** A terminal's OBND is boxed around its shapes where their
      nodes put them (`placed_bounds`); `mesh_bounds` reads vertices
      without node transforms, which kept the unturned box (the Overseer's
      sat ~300 units from its geometry).
  - **Placement.** Each placed terminal takes the mesh's move back through
    `guns.turned` (`Terminals.move`), as a converted gun does, so every
    point stands where FNV placed it; the 17 FO3 and 7 FNV tilted terminal
    references are turned exactly, no longer about Z only.
  - **Not covered: meshes with no screen.** `with_screen` finds no unlit
    textured shape on FO3's `vaultruined\clutter\terminaldeskr01.nif`
    (1 placed, LOBESJohnsonEmployeeTerminal) or `mainframe01off.nif`
    (1 placed, MS03robcoMasterControlTerminal). They keep the plain mesh,
    unturned, with no `Screen:0` and the marker at the origin.
- **The screen.** FO4 draws the terminal menu onto the terminal's shape
  named `Screen:0`: the exe's terminal menu code looks the name up, and
  the vanilla terminal meshes checked (TerminalOn, TerminalWall01,
  TerminalOnCorded, TerminalDesk01) have it, lit by
  `Materials\Interface\PipScreenTerminals.BGSM`. FNV draws its menu over
  the whole view, so its meshes mark no screen. `nif/terminal.py` takes
  the largest unlit, textured shape (the glass FNV textures with its
  screen texture; not an untextured glare pane the conversion draws
  through `flatwhite01_d`, which had won on `vcontrolpanel04`, the Lucky
  38 companion dismissal terminal, and `mainframe01`; 2026-11-08, not
  built), names it `Screen:0` with vanilla's shader and texture
  set, and lays its UVs 0 to 1 as vanilla's (u left to right, v top to
  bottom). The mesh is written as `<name>terminal.nif`; the plain mesh
  stays for statics.
  - <a id="terminal-one-screen"></a>**One island, not one shape (fixed
    2026-11-24, not yet played).** FO4 zooms its camera onto and draws the
    menu across all of `Screen:0`. FO3's Overseer terminal
    (`VOverseerTerminal01.nif`, CG04OverseersTerminal) keeps its 2x2 wall
    monitor bank in one shape (`VMonitorBank:2`, four separate 35-vertex
    quads textured `VControlPanelsScreen01`), so the whole bank became the
    screen: the camera sat on the cross between the monitors, and the text
    spread over all four. The screen is now the largest connected island
    (triangles joined through corners at one position) of an unlit
    textured shape, split into its own `Screen:0` beside the shape; the
    other islands keep the shape and its shader. Equal islands go to the
    lowest (FO4's user spot stands 79.3 below the screen centre), then the
    first by position: the Overseer's lower left monitor, centre 91.5
    above the floor (the whole bank's was 111).
    - FO3 itself names no screen (its menu covers the view); its desk
      CRTs (`TerminalScreen01`) are smaller than one wall monitor.
    - Blast radius, the 15 FO3/FNV screen meshes: 10 unchanged; the
      Overseer (FO3, FNV) keeps 1 of 4 monitors; `terminal01`,
      `terminal02`, `mq05openterminal` drop a 2-triangle side light, and
      `planetariumcontroldeskcontrols` its 6 button-light triangles, which
      had been drawn as screen and pulled the screen centre (and the user's
      spot) off the glass (planetarium by about 27 units).
- **Locks.** FNV locks the base (difficulty, Leveled, Unlocked); FO4 locks
  each reference (XLOC, vanilla's 623 terminal references: levels 0, 25,
  50, 75, 100, 255). A placed terminal takes XLOC level difficulty × 25
  (Requires Key: 255) and Leveled (`0x4`). Science opens the tiers
  ([lock script](#lock-script)), and a password note (PNAM) unlocks the
  terminal through the lock script.
- **Left out:** FNV's looping sound (FO4's TERM field is unused by vanilla),
  Alternate Colors, the server type.

<a id="holotapes"></a>*A note on a shared topic (fixed 2026-10-31).* A
note's lines are its topic's lines its speaker passes; a line with no
speaker test passes for anyone. Jacobstown's audio log (`JacobstownAudioLog01`)
names GREETING, which 209 quests share, so its holotape played 2,125 FNV
greetings (1,490 built topics, among them VMS01REPCONGhouls' 0008D218), where
FNV plays one line (`0013DBBF`, GetIsID its speaker). On a topic several
quests share, a line must now name the speaker by GetIsID or GetIsVoiceType
(`holotapes.note_lines`); the 33 other voice notes have topics of their own
and keep every line.

**Holotapes** (`spike/holotapes.py`). FO4 plays a
voice holotape (NOTE DNAM 1) by starting its scene (SNAM). Vanilla's
(DN150_BonnieHolotape in HolotapesQuest) has one phase per line, an actor
of none (alias -2), and Radio actions (type 6) naming each line's topic
and SOMDialogue2D_Holotape as output (stored in DMAX, which xEdit reads as
a float). Each line is a scene topic (DATA category 2, subtype 0x11) with
one INFO whose speaker (ANAM) is an NPC carrying the voice type the
recording is filed under (535 of HolotapesQuest's 536 lines). An FNV voice
note names its topic and speaker: each of the topic's INFOs becomes a line
(`say.info`, so its recordings convert under the speaker's voice type),
and the speaker is a copy of vanilla's DN150_BonnieTournquist with FNV's
name and voice type. The quest, scene, topics and speaker are hashed from
the note's FormID. A script's AddNote declares its note as a `Form`
property on Fallout 4 (`command_rows_fallout4`; the FNV row's `Book` is the
Skyrim target's). attach.py fills a `Form` item with whatever the note
became, paper note or holotape, so FNV's one script-given holotape (Hanlon's
Confession, `TIF__00158676`) is given as a holotape (checked 2026-10-22).

A holotape line's own speaker tests are settled before conversion
(`spoken_by`). FNV says a voice note's lines as its speaker (SNAM), and 8 of
the 9 voice notes with lines test exactly that: `GetIsID <SNAM> == 1` on
Subject, always true in FNV. Kept, the test names the FO4 copy of that NPC
while the line is said by the stand-in speaker (or no actor), so it is never
true: the scene had no line to play, the holotape stayed silent and the End
fragment never ran (Deputy Beagle's journal never completed VMQ01's
objectives 30-38). Subject `GetIsID` and `GetIsVoiceType` tests now resolve
against the note's speaker record (true tests dropped, a line for another
speaker left out); every other test converts as before. Vanilla gives no
counter-example: 5 of HolotapesQuest's 536 lines have conditions, none a
Subject identity test.

**Measured** (Goodsprings to Primm): the region places 4 books, 1 note and
4 terminals; all were statics and all are now their records (2 TERMs, 3
references locked, the Easy desk terminal's unlock item a fragment; the 4
skill books; Bison Steve's ransom note). Scripts now also get 7 books and
1 holotape (Deputy Beagle's journal: 6 lines, 6 recordings under
MaleAdult11) that were skipped before. No FormID moved and nothing was
removed: the 7 records replacing statics keep the static's FNV FormID.

Census of the region's 1,630 meshes' Havok blocks: MOPP/packed strips
941, rigid bodies 928 (+503 T), convex vertices 360, boxes 111, lists 27,
capsules 14, convex transforms 11, spheres 4, constraints 26, phantom and
transform shape 1 each.

<a id="consumable-effects"></a>**Consumable effects (built 2026-10-14, played 2026-10-21).**
`spike/consumable_effects.py` gives each FNV consumable (ALCH) effect a
Fallout4.esm effect only where it is a true equivalent: the same actor value
and the same kind, read field by field from both games' MGEF DATA (xEdit's
layouts: FNV archetype and actor value at 0x40/0x44, FO4's at the same
offsets). FNV's timed boosts (Value Modifier with Recover) become FO4's
timed boosts of that actor value (Peak Value Modifier with Recover, as
FO4's own chems); FNV's restores and damages without Recover over a duration
are per-second changes in both games; instant ones have duration 0 in both.
FNV's magnitude and duration are kept, except Turbo (FNV's magnitude is an
on/off actor value; FO4 Jet's time scale 0.3, the wiki measures FNV's world
at about 35%), Psycho (FNV adds `PsychoPerk`, Calculate Weapon Damage ×1.25;
FO4's `ExtraDamage25Psycho` applies `ChemPsychoDamage`, Mod Weapon Attack
Damage ×1.25, shown as 25) and the all-limbs restore (its script restores
each limb by 100).

- Carried as FO4's own effect: health (food heal; the stimpak's absolute
  heal as `RestoreHealthGeneric`, since FO4's Stimpak archetype heals a
  share of maximum health), rads up and down, Rad-X, SPECIAL and action
  point boosts (the alcohol, Buffout and Mentats ones on FO4's alcohol,
  Buffout and Mentats variants), SPECIAL reductions, damage, fire, poison and
  energy resistance, Stealth Boy's Chameleon, Turbo (FO4 Jet's slow time),
  Psycho (+25% damage), both cap adders (Sunset's script adds a cap 95% of
  the time, a star cap otherwise; FO4's adds a cap), and the all-limbs
  restore (FO4's six `RestoreCondition*`).
- Copied and retargeted: skill boosts (FO4's `FortifyStrength` on the
  helper plugin's skill; was Rad-X's dual-value boost) and Hydra's limb
  restore over time (`RestoreHealthFood` on each limb condition: FO4's own
  limb restores take no duration).
- <a id="effect-conditions"></a>Effect conditions (#983, 2027-01-01, not built) are converted as a perk ability's are
  (`Perks.effect_conditions`), so every test FO4 can ask is kept: IsHardcore as FNV's Hardcore global, which
  keeps both variants of an effect ([Hardcore](fo4_hardcore.md#built)), HasPerk on the perk's first rank
  ([perks](fo4_perks.md#hasperk)), GetActorValue as GetValue, and quests, items and actors. An effect whose
  test never passes in the build, or cannot be asked, is left out and counted (`effect left out (its
  condition: …)`). The tests name forms the build knows only once its quests are made, so a consumable, a
  drinking spell and a spell a script casts are written then (`Effects.when_ready`, `write_waiting`).
  - Before, only the first three kinds were kept and every other test was ignored, so its effect was always
    given. Broken Steel's Aqua Pura cost Strength 2, 2 and 1, Intelligence 1 and gave the FEV effect whether or
    not Project Purity was poisoned (`GetStageDone MQ11 100`, `GetQuestVariable`). 41 of Fallout3.esm's foods
    and drinks gave the Food Sanitizer's extra healing without it (`GetItemCount`). Whiskey gave Cass's Damage
    Threshold to anyone.
  - Checked by making the real consumables of Fallout3.esm (71, 61 tests), BrokenSteel.esm (74, 83),
    FalloutNV.esm (189) and OldWorldBlues.esm (199) in scratch folders and reading their conditions.
  - <a id="consumables-without-model"></a>A consumable without a model is made without one. The only one in the
    two games and their DLC is Old World Blues' `NVDLC03ImplantGRX`, which its perk's quest puts in the
    inventory; it was skipped, so the perk did nothing. Fallout4.esm has 29 of them.
- An item left with no effect carries `FortifyHealth` at magnitude 0 and
  duration 0, as vanilla's `VRWorkshopShared_MutfruitFake` (and
  `HC_SippableWater`, `DamageRadiationChem` at 0). xEdit requires one
  effect and reports an empty list as a NULL MGEF; vanilla leaves the list
  empty only on its two survival status potions, never on an item.
- <a id="effects-by-actor-value"></a>**By actor value (built 2026-11-26,
  not yet played).** An effect no table lists and no converted script
  carries, whose FNV archetype is Value Modifier (MGEF DATA 0x40, read from
  the source plugin: the export drops it), becomes Fallout4.esm's plain
  effect of the same actor value and kind (lowers = Detrimental, recovers =
  Recover), as `perks.constant_target` does for abilities. Plain means a
  `Fortify`/`Reduce`/`Restore`/`Damage` Value or Peak Value Modifier, fire
  and forget on self, shown, with no script, condition or keyword (41 in
  Fallout4.esm; the keyworded chem variants carry perk hooks). Without one,
  a copy of the kind's template on that actor value: `FortifyStrength`,
  `ReduceStrength`, `RestoreHealthFood`, `DamageHealth`. The tables still
  come first, so no listed effect changes. Every drop is counted with its
  reason (`effect dropped (<edid>: script did not convert | actor value FO4
  lacks | archetype N | no record | Hardcore off)`). FNV's Addiction spells
  (SPIT type 10, withdrawals) never become a consumable's fire-and-forget
  spell: scripts only `RemoveSpell` them.
  - Census of the ALCH effects no table listed: FalloutNV.esm 23 kinds (10
    Value Modifier, now carried; 13 Script, carried when their script
    converts), Fallout3.esm 2 (both Script). The DLC exports have no ALCH.
  - Blast radius: FalloutNV.esm `NVReboundChem` gains `FortifyActionPoints`
    5 for 60 s; the Hardcore 1000 stages (dehydration, starvation, sleep)
    gain FNV's `DamageHealth` 10000, the death their design names
    ([Hardcore](fo4_hardcore.md)); spells a converted script casts gain FNV's
    fire damage (`FlamerNormalEffect`, `SpellFlamerEffect`, both games) and
    creature poisons the antivenom script dispels gain their damage. The six
    weapon poisons with such effects take the poison path first, unchanged.
    Fallout3.esm consumables: none change.
  - Not shared: an effect a script tests, which would match every source of
    the vanilla effect ([script-effect-tests](#script-effect-tests)).
- <a id="paralysis"></a>**Paralysis (not built,
  [#557](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/557)).** FNV's
  Paralysis archetype (24) had no route, so its effects were left out. It is
  now Fallout4.esm's `ParalyzeEffect` (0x18526E: by touch; not on an actor in
  power armor or immune to paralysis): as it is on the actor an attack spell,
  an explosion or a weapon hits (`attack_spells`), and as a copy cast on self
  (`FNV_ParalyzeSelf`) in a spell a script casts or a critical hit applies,
  whose other effects are self effects.
  - Census: 6 effects, 8 spells and one enchantment in the two games and their
    DLC. Now carried: Miss Fortune's 9 s (its script), the Compliance
    Regulator's 10 s and the Revelation's 9 s (critical hits), Zeta's cryo
    grenades and traps (3 s) and the cryo lab's aliens (15 s). No reference:
    `DLC05CryoParalyze`, `NVDLC03AntennaClubParalysisAE`. Paralyzing Palm is
    FO4's own perk effect, as before.
  - An actor's own spell list never takes one (`perks.ability`; Ranger
    Stella lists Paralyzing Palm): cast on self, it would fell its owner.
  - The Revelation's test that spares the player is dropped, as every test
    this path cannot write is.
- Drift ([drift](fo4_drift.md#recorded)): addiction
  (FNV's `UMON` usage monitor and withdrawal spells), weapon poisons,
  Damage Threshold, critical chance, Rebound's AP regeneration, Cateye, and
  the script-only effects (Fixer, antivenom, Steady, Super Stimpak's
  after-effect, repair kit, Stealth Boy's stop-combat).
- Region build (Goodsprings to Primm, 125 consumables): effect kinds
  dropped 44 → 20 (34 drops, all drift: 10 `UMON`, 11 on weapon
  poisons); consumables with no effect 31 → 11, now carrying the zero
  placeholder; 47 consumables changed; 6 MGEF copies added (Hydra), no
  FormID moved; FO4Edit 31 errors → 0.

<a id="chem-addiction"></a>**Chem addiction (built 2026-10-29; Jet passes in both games, 2026-12-14).**
`spike/addiction.py`. FNV's ALCH `ENIT` names a withdrawal spell and an
addiction chance (the export drops both; read from FalloutNV.esm). FO4's
chems carry three parts of one addiction: `ENIT`'s addiction spell
(`AbAddictionJet`...) and chance, an `AddictionOdds*` effect raising that
addiction's actor value (25 on Jet), and an `AddictionKeyword*` keyword
(alcohol has none). FO4 has the same addictions as FNV for alcohol, Psycho,
Jet, Mentats, Buffout and Med-X. A chem whose withdrawal is one of those
takes the counterpart chem's spell, effect and keyword at FNV's chance:
morphine counts as Med-X and Ultrajet as Jet. Fixer is its converted script.
Since 2026-11-09 (not built): every other FNV withdrawal (Hydra, Turbo,
Steady, tobacco, ant nectar, Quantum; any Addiction-type SPEL a chem or
cure script names) gets an addiction of its own, built as vanilla's Jet
one is: an actor value `FNV_Addiction<name>` (AddictionJet's default -70,
flags, type), an odds effect `FNV_AddictionOdds<name>` raising it at Jet's
magnitude, a keyword `FNV_AddictionKeyword<name>`, and the withdrawal spell
`FNV_Withdrawal<name>` on `AbAddictionJet`'s SPIT (type Addiction, so the
`CureAddiction` effect of doctors and Addictol dispels it) carrying FNV's
stat losses as constant effects (`Perks.constant_effect`, conditions kept)
and vanilla's `CA_AddictionEffect` and `abAddictionCount` in place of FNV's
`AddictionEFFECT` marker. Each FNV stat loss tests `GetActorValue
IgnoreCrippledLimbs == 0` (all 21 withdrawal effects); FO4 has no such
actor value and nothing sets one, so the test reads 0 and is left out
(`Addictions._settled`); without that every stat loss would be dropped. The spells are written after `perks.write`
(`Addictions.write_spells`). New FormIDs, four per withdrawal, site
`FNV addiction` keyed on the withdrawal's EditorID. `ALCH addiction left
out` now counts only a withdrawal naming no FNV addiction spell.
Since 2026-12-09 (D23; [passes in game](../reference/fallout_chems_radiation.md#addiction-check)): the chems carry FNV's usage monitor as
Fallout4.esm's `UMON` and no odds effect or addiction keyword, and alcohol
no `ObjectTypeAlcohol`, so the roll is FNV's
([addiction](../reference/fallout_chems_radiation.md#addiction-ours)); an
own addiction is its spell alone (the actor value, odds effect and keyword
above are no longer written; the spell keeps its `SPEL <withdrawal>` key).
<a id="doses-never-add"></a>**FO4 never adds up the doses** ✔ (fixed in code). A chem taken while its monitor still
runs should raise the monitor's magnitude. FO4 works out the new magnitude from 0
and drops it, reads the running effect's own value (the call at 0xb8cb27) and
stores that back (0xb8cb2c). One dose is at most 30, under the roll's 70, so none of
our 24 monitored chems ever addicts. The roll (0xb8be00) sums only effects of that
one effect item, so further effects on the chem don't help, and no record setting we
found does. `F3NV.dll` 13 (`addiction.cpp`, confirmed in game 2026-12-14)
redirects that call to add the new dose to the old value, for converted chems only
([fix](../reference/fallout_chems_radiation.md#monitor-no-sum)).

Since 2026-11-06 (not played): a converted script's `Spell` property
named after one of those withdrawals is filled with its FO4 addiction
spell (`Addictions.spell`), so `AddictionRemovalEffectSCRIPT` (doctors and
Fixer's cure) removes the addiction the chem gave; it had 13 empty
properties, now 7 (Hydra, Turbo, Steady, tobacco, ant nectar, Quantum,
Rebound stay empty, as nothing adds them). Since 2026-11-09 those 7 fill
with the own addictions above (Rebound's is made for the cure script alone).

<a id="survival-needs"></a>**Survival needs (built 2026-10-23, replaced 2026-11-07).**
FNV's need effects on consumables fed FO4's Survival mode (`spike/survival_needs.py`, `F3NV_SurvivalNeed` calling
`HC_Manager`'s pools, amounts converted to Survival's 4 per hour, sleep as caffeine). FNV's own Hardcore mode
replaces it: the need effects keep their FormIDs and now carry FNV's amount to FNV's needs
([fo4_hardcore.md](fo4_hardcore.md#built)). How vanilla Survival works is in
[fo4_hardcore.md](fo4_hardcore.md#fo4).

### <a id="reflections"></a>Reflections (played 2026-12-23; the glow and highlight fixes below not built)

[#235](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/235). A shape FNV
draws with an environment map (metal, glass-like paint, chrome) gets an FO4
environment map: `nif/reflection.py`, and `_reflection` in
`nif/convert_static.py`. Before this every one was lost. FNV's texture sets name
4,447 environment maps in 1,611 of 14,909 meshes, FO3's 1,643 in 959 of 10,989.

- **FNV's sum** (`shaderpackage019.sdp`, SLS2057/2058): cubemap x mask x the
  shader's scale, faded by fog and not lit. The mask is slot 5's red; without slot 5, the normal
  map's alpha.
- **FO4's** (`shaders011.fxp`): light x (surface color + cubemap x weight), in
  linear light, the cubemap decoded to linear too, with a weight of
  `3 x R x sqrt(G - 0.3) x env_mask_scale`, R and G being the specular map's
  specular and smoothness. It has no mask of its own, and nothing reflects at a
  smoothness of 0.3 or less.
- **So the specular map holds FNV's mask,** at the direct highlight's energy
  (`specular_scale`), and `env_mask_scale` divides that, `specular_mult` and the
  smoothness term out again, so the weight is FNV's mask x scale. A map made from slot 5 is
  `<mask>_env_s[_g<glossiness>].dds`, one from the normal map `_s` as always. The
  scale stops at 10, vanilla's largest.
- **Glossiness under 10 counts as 10,** or FO4 would show no reflection.
- **No mask at all** (a DXT1 normal map): no specular map, and the
  material's own specular and smoothness. 27 vanilla materials reflect without a map.
- **Neither file there:** no reflection, as its strength is unknown. FNV's own
  data lacks 11 such normal maps' files, FO3's 4, Lonesome Road's 71 (uses in
  texture sets).
- **Cubemaps.** `bronze_e`, `chrome_e`, `shinybright_e` and `shinydull_e` are in
  Fallout 4 under the same names. Any other becomes `mipblur_defaultoutside1`,
  the commonest of vanilla's (1,309 of 2,763 materials naming one).
- **The shape** is shader type 1 with flags1 bit `0x80`, the cubemap in slot 4, as
  vanilla's; a glow-mapped one stays a glow shader.
- <a id="reflections-highlight"></a>**The sun's highlight has its own mask in
  FNV,** the normal map's alpha; in FO4 the specular map masks both. Played with
  the environment mask at full, the Tops doors' green glass went flat cream from
  one side: its mask is 0.95 where the normal map's alpha is about 0.1, and the
  highlight is broad (glossiness 10). The cubemap alone could not do it: at that
  blur `shinybright_e` peaks near 0.03 and the glass gained 0.07 (linear).
  `specular_mult` now takes the highlight down to the factor that fits the
  mask to the normal map's alpha best (`reflection.highlight`), no lower than an
  `env_mask_scale` of 10 can take back: 0.26 on the doors, 0.91 on HELIOS One's
  mirrors.
- <a id="reflections-glow"></a>**A glowing shape does not reflect.** FO4 makes
  one kind of lighting material per shape, and `BGSM` loading
  (Fallout4.exe 1.11.240, 0x216B610) tests environment mapping before the glow
  map. With both, the glow map was dropped and the emission covered the whole
  shape: the Statesman Hotel's windows turned flat, one color from every side.
  Vanilla sets both in 17 of 6,616 materials. The glow is kept, as it carries
  more of the look: 143 shapes in 78 New Vegas meshes and 76 in 36 Fallout 3
  ones (lit windows, mainframes, plasma and laser guns, mines).
- **HELIOS One's mirrors** are whiter than before reflections, as FNV draws them:
  its sum adds up to 0.7 x `chrome_e`'s white bars to the panes.
- **Distant meshes** (`_lod.nif`) keep reflections off, as no vanilla LOD
  material has one. Four in New Vegas name one, the Lucky 38's three among them.
- **An outfit or model swap** whose normal map has no mask turns the
  reflection off with the specular.

### <a id="texture-looks"></a>Objects shown with other textures (2027-01-01, not built or played)

[#1074](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1074). A record can show its mesh
with other texture sets on some shapes (`MODS`: shape name, TXST, shape index). The export
drops it, and only armor's were read: a canyon's rocks, a recolored office door or the Tops'
card table had the mesh's plain textures.

- **How much.** FalloutNV places 923 such objects (613 statics, 266 doors, 29 activators,
  14 terminals, 1 weapon; 123 looks of 81 meshes), Fallout 3 3,999 (3,611 statics, 388
  doors; 93 of 68). 17 bases in FalloutNV and 23 in Fallout 3 hide a shape: an
  office or hotel door's mesh carries both restroom signs, and its record hides one or both, so
  every one of ours showed the two signs over each other.
- **New Vegas's rule** (`TESModelTextureSwap`, 0x0048afe0): the index counts a mesh's shapes
  in tree order, particle systems too; the name is not read. The set replaces all six
  textures of a lit shape's shader and nothing else of it (the shader's flags stay the mesh's). An unlit
  shape keeps its texture. `NullTextureSet` (00000028) hides the shape.
- **Ours:** `nif/texture_look.py` puts the sets on the source mesh, and the converter then
  makes it as any mesh, so glow maps, environment masks and see-through textures follow
  the one rule. It is written beside the plain mesh as `<name>_look<hash>.nif`
  (`builder.base_mesh`; load doors and terminals too); bases with the same look share it.
- **Not a material swap (`MSWP`)**, vanilla's way: it goes by material, so it cannot tell
  two shapes of one material apart, hide a shape, or turn a cut-out into glass.
- **Armor** keeps its material swaps, as a worn mesh is fitted to the body first; each
  swap's material now comes from the mesh converted with the look. Before, it took the
  diffuse and normal map alone.
- **Left:** a gun whose world model is swapped (one, Gun Runners' Arsenal's custom plasma
  defender) keeps the plain one. First-person models (223 statics in FalloutNV) are not
  used: our guns show the world mesh in both views.
- **A distant mesh** keeps the plain textures, as FNV's own LOD meshes do.

### <a id="activation-prompts"></a>Activation prompts (2027-01-01, not built or played)

[#1076](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1076). A New Vegas activator or
placed reference can name what using it does (`XATO`): "Pick Barrel Cactus", "Play Slots",
"Take Elevator to Tops Casino Main Floor". The export drops it, and ours all said Activate
or Open. Fallout 3 has none.

| | Activators | References |
|---|---|---|
| FalloutNV | 59 | 160: 149 doors, 5 activators, 4 people, 2 talking activators |
| Dead Money | 6 | 16 |
| Honest Hearts | 5 | 34 |
| Old World Blues | 17 | 15 |
| Lonesome Road | 4 | 32 |

- **New Vegas's rule** (`HUDMainMenu`): a reference's own prompt, else its activator's, stands
  in place of the verb, and the object's name is not shown.
- **Fallout 4's** (`GetActivateText`: reference 0x5138C0, activator 0x45B810, door 0x46A690,
  person 0x656D60): the name, then the text below it. The text is an activator's or a
  person's `ATTX`, or a door's `ONAM` (closed) and `CNAM` (open); a load door's name is its
  destination's and its lock is still shown. A reference's own text exists only as what Papyrus'
  `SetActivateTextOverride` leaves in a save.
- **Ours** (`spike/prompts.py`): an activator's prompt is its `ATTX`. A door or activator
  whose reference has another is placed on a copy of its base with that text, FormID keyed by the
  base's EditorID and the text. A person or creature takes its reference's prompt itself, as
  each is placed once (Forlorn Hope's injured troopers, the broken ED-E).
- **Left:** containers (Dead Money's and Lonesome Road's corpses, "Search Corpse") and talking
  activators (three), whose records have no such text in Fallout 4, and Honest Hearts' three
  statics ("Plant Explosive").

### <a id="use-sounds"></a>Activators' use sounds (2027-01-01, not built or played)

[#1078](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1078). An activator can name a sound for
its use (`VNAM`, "Sound - Activation"): a radio's knob, a light switch, the ham radio, a control
panel. The export drops it and ours had none.

| Activators with one | FalloutNV | Fallout 3 |
|---|---|---|
| Records, references | 100, 2,763 | 198, 2,128 |
| Drinkable water | 27, 796 | 17, 1,273 |
| A script that replaces the use (plants, campfires, card tables) | 33, 1,673 | 10, 45 |
| A script that passes it on (`Activate`) | 12, 103 | 9, 77 |
| No script, with a model (89 and 295 of them nameless fire extinguishers) | 5, 152 | 9, 373 |
| Trigger volumes and the like, which nobody uses by hand | 23, 39 | 153, 360 |

- **Both engines play it in the activator's own default action** (New Vegas 0x5113F0, Fallout 4
  0x45B600), so a script that replaces that action leaves it unheard. Our scripts block and
  call Fallout 4's default action where the source does, so the same uses sound: a picked plant
  stays silent, a radio's knob clicks.
- **Ours** (`spike/activators.py`): the record's `VNAM`, read from the source plugin.
- **Left out:** a receiver of a station, as Fallout 4 plays its own switch sound for every
  radio, and drinkable water, whose vanilla drinking script plays its own.

### <a id="item-sounds"></a>Items' pick-up and drop sounds (2027-01-01, not built or played)

[#1084](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1084). Taking, putting away or dropping an item
plays its own sound (`YNAM`, `ZNAM`), else the engine's default for its kind. New Vegas 0x8ADCF0 and
Fallout 4 0xC59D50 choose alike; only the defaults differ.

| Names its own | FalloutNV | Fallout 3 |
|---|---|---|
| Clothes and armor | 331 of 389 | 198 of 237 |
| Keys | 262 of 283 | 157 of 160 |
| Weapons | 125 of 261 | 72 of 160 |
| Ammunition | 91 of 92 | 30 of 30 |
| Misc items | 45 of 507 | 1 of 237 |
| Chems, food, drink | 19 of 189 | 7 of 71 |

- **Before:** clothes, keys and misc items had none, so Fallout 4's defaults; ammunition, chems and guns
  kept the template item's.
- **Ours** (`spike/item_sounds.py`): as the last records are written, every item the build wrote gets
  the sound the source engine would play. An item without one gets the source's default: `UIItemGunsBig`,
  `UIItemGunsSmall` or `UIItemMelee` by a weapon's equipment type (`ETYP` 0, 2, 3), else `UIItemGeneric`,
  each with `Up` or `Down`.
- **Left out:** notes and books, which never name one and take Fallout 4's paper and holotape sounds; an
  item that is Fallout 4's own (caps).

### <a id="armor-foley"></a>Outfits heard as their wearer moves (2027-01-01, not built or played)

[#1086](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1086). New Vegas only: cloth rustles, leather and metal
clank. Ours were silent over Fallout 4's normal steps.

| Armors naming the list (`TNAM`) | FalloutNV | DLC and packs |
|---|---|---|
| `ArmorLightAudioTemplate` (cloth) | 134 | 29 |
| `ArmorMediumAudioTemplate` | 63 | 22 |
| `ArmorHeavyAudioTemplate` | 24 | 6 |
| `ArmorPlasticAudioTemplate` (radiation suits) | 6 | - |
| `ArmorPowerAudioTemplate` (T-45d) | 1 | - |

- **New Vegas.** An armor with `BNAM` set uses its own list, any other the list of the armor `TNAM` names
  (0x512D40): the first entry of the type asked for whose chance comes up (all are 100). The walk, run and sneak
  clips carry a text key at each step, and 0x5F2B60 plays the upper body armor's sound for it. The program's own
  table of key names gives types 17 to 22 as `FoleySneak`, `FoleyWalk`, `FoleyRun`, `ArmorSneak`,
  `ArmorWalk`, `ArmorRun`; the sounds' names agree, xEdit's labels do not.
- **Fallout 4** (0xC1B8C0). A step event (`FootLeft`) plays one entry of **every distinct footstep set** among
  the addons worn, always the third-person body's; the default object `DFTS` only when none names a set. So a set
  can add to the steps: `BrahminPackFootstep` does, and `ProtectronWhole` is an addon with a set and no model.
  A set's `DATA` lists swim, sneak, sprint, run, walk; its counts (`XCNT`) run the other way.
- **Ours** (`spike/armor_foley.py`): per source list one `ARMA` with no model in slot 36, whose set has only the
  armor's sounds, on any ground (`Material__GenericMaster`). Each outfit on its own mesh lists it after its own
  addon, which leaves slot 36 (two addons of one priority don't share a slot, 0x3597E0) and names
  `DefaultFootstepSetXXX`, or the normal steps would stop. Sprinting plays the run sound.
- **Silent in New Vegas too:** sneaking in cloth, plastic and heavy armor (`xxx_placeholder_silence.wav`), and the
  T-45d, whose folder `fx\fol\powerarmor_walkrun` is in no archive. Other power armor uses the heavy list.
- **Differs:** the sound comes on the footfall; New Vegas's cloth keys lie between two steps. An outfit on a
  Fallout 4 template's mesh stays silent.

### <a id="outfit-parts"></a>Gloves, backpacks and decals an outfit brings (2027-01-01, not built or played)

An FNV armor can name a list of armor addons (`BIPL`, a form list of `ARMA`)
worn with it: both gloves as a rule, a power armor's backpack and decal, a
badge or medals, two helmets. 115 armors in FalloutNV have one, 75 in
Fallout 3, 56 in the DLC. Until then it was read for fist weapons alone, so
power armor had bare hands and no backpack, and leather armor, the raiders',
mercenaries' and rangers' outfits no gloves.

- **Ours** (`spike/outfit_parts.py`): an `ARMA` per source addon
  (`FNV_AA_Part_<EditorID>`), its mesh moved onto FO4's body as the outfit's
  own is, its fingers on [FO4's fingers](fo4_spikes.md#outfit-fingers), with its
  own alternate textures. The outfit lists it after its own addon. Only gloves
  show in first person.
- **Full or fingerless.** FNV's mesh says which: a fingerless glove holds the bare
  fingers as a skin shape, a full one doesn't and stands in for the hand. Outfits
  come in pairs (FalloutNV: 51 full, 51 fingerless). A fingerless glove is drawn
  over FO4's hand, pushed out of it. A pair of full gloves is drawn whole in the
  hands' own slots 34 and 35 and the outfit covers both, so no skin shows through.
  FO4 draws both bare hands as one addon and takes it off when an armor covers
  either slot (0x3597E0), so a lone full glove (one child's outfit per game) is
  drawn over the hand.
- **Slots.** Two addons can't share a biped slot (the first keeps it), so a piece
  takes an under slot and the outfit's own addon leaves it, as it leaves 36 to
  its [movement sounds](#armor-foley): left fingerless glove 37, right 38, backpack 39, decal or
  badge 40. The body stays in 33. A helmet takes the head slots headgear does, and
  the outfit covers them too.
- **Left out.** A "glove" that is the bare hand mesh alone (`BaseFemaleGlove`, 8
  armors): FO4 draws the hands. A hand with no male model (`DismemberHandL`, four
  dead NCR troopers) is a hand cut off: with both gone the outfit takes both hands'
  slots and nothing draws there; the one trooper missing only the right keeps both.

### <a id="matte"></a>Surfaces with specular off

[#306](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/306). A shape whose
normal map has no specular mask has specular off, and smoothness **0.36**
(`MATTE`), what FNV's default glossiness of 10 converts to and the commonest value
of our specular maps. Until then it kept `1.0`, the template material's.

- **The smoothness counts with specular off.** Fallout4.exe hands the shader the
  material's smoothness either way and only zeroes the strength. With no map, slot
  7 is white, so the surface is stored as perfectly smooth. Community Shaders'
  Vanilla PBR and the ray tracing mod's roughness (`1 - smoothness x G`) both take
  it from there, and would draw it polished.
- **It also sets ordinary light,** with no mod installed. The sun's and lamps'
  shaders (`shaders011.fxp`; the same in Community Shaders' rebuilt `DFLight.hlsl`)
  light a smoothness of 1 as plain N.L, as FNV does, and anything less by a rough
  surface's rule (Oren-Nayar, roughness `1 - smoothness`) plus light at the rim.
  Direct light on walls, a mean over views and sun heights of 15 to 65 degrees:

  | Smoothness | 1.0 | 0.7 | 0.5 | 0.36 | 0.0 |
  |---|---|---|---|---|---|
  | Share of plain light | 1.00 | 0.98 | 0.92 | 0.88 | 0.79 |

  Ambient light does not change.
- **So 0.36, not 0.** Every surface with a specular map is already lit by the rough
  rule, so a shape without one was drawn about a seventh brighter than its
  neighbors, which FNV lights alike. 0 would make it darker than them.
- **At a distance too.** The LOD atlas held 0 for these textures (black specular
  map), so a rock without a mask got darker as it turned to LOD; its green is now
  `MATTE`, and so is a LOD shape of its own texture (`with_specular`).
- **Reach:** 1,947 of our 8,377 materials; 26% of FalloutNV's placed objects, 30% of
  Fallout3's, 30 to 42% in the DLC. Vanilla leaves 1.0 on its 247 such
  materials, 2% of its placed objects.

## <a id="sex-change"></a>Sex change without Garden of Eden (built 2026-10-29, not yet played)

FNV changes the player's sex in Doc Mitchell's intro (VCG01's message box)
and in six test-quest lines. FO4 Papyrus has no sex setter, so
`TES4Polyfill.SetSex` ran the console's `sexchange` through Garden of
Eden's `ExecuteConsoleCommandSilent`, the build's only use of that mod.

The F3NV F4SE plugin did it (`tes_runtime/fo4_condition/sex.cpp`); since
2026-11-13 Cleanroom UI's `CleanroomUI.dll` does, called as
`CRUI_Sex.ChangeSex` (`6de7be12`). It
queues the game's own `SexChange` script command
on the main thread. In Fallout4.exe 1.11.240 the command is opcode 0x11E6 in
F4SE's script command table (`g_firstObScriptCommand`), with two optional
parameters (Sex, Integer) and its handler at 0x5C5B00. The handler reads its
arguments with the engine's argument reader (0x5B3600), which takes a count
of 0 as success. With no sex given it toggles: it reads the actor's sex
(0xC5D930), flips the base's female flag (0x30A6F0 on `actorData`), rebuilds
the head and resets the 3D (0xC742F0). It acts on the calling reference when
that is an actor (form type 0x41), else on the player (`g_player`,
0x32DD370). That is what the console's `sexchange` does, so the behavior is
unchanged; `SetSex` still calls it only when the sex differs. The script
compiler no longer reads Garden of Eden's sources.

**Asked once (2026-11-16), superseded 2026-11-17.** The race menu's own sex
box, and the `F3NV_State.SexChosen` flag that kept Fallout 3's birth from
asking twice, are gone: Fallout 4's character creation picks the sex before
the source game starts, and the source game's sex boxes answer with it
([character creation](#character-creation)).

## <a id="record-compression"></a>Land and navmesh stored compressed (2026-11-04, in every build since)

Load times grew with the plugin: FalloutNV.esm reached 480 MB (Fallout4.esm:
331 MB), and nothing in it was compressed. Fallout4.esm stores every LAND
(37,019 of 37,020) and every NAVM (7,894) compressed: flag 0x40000, the body's
length (u32), then zlib at level 9 (header 78 DA). Ours had 29,180 LAND
(244 MB) and 4,715 NAVM (25 MB) raw.

`fo4_import/base/record_compression.py` compresses them as the writer writes
the file (`FO4PluginWriter._finish_groups`), after every in-memory step that
reads or compares records. Readers already decompress
(`plugin_reader.decompress`: Fallout4.esm's own records); `clear_dangling`,
which patches the written file's VMADs in place, skips compressed records.

Measured on the 2026-11-04 plugin, compressing a copy:
- **Size:** 480 MB to 379 MB; the 33,895 records go from 268 MB to 167 MB.
  Our LAND compresses less than vanilla's (vanilla 15.6 KB to 8.8 KB).
- **Time added to a build:** 1.6 s (bodies deflated on threads, as zlib
  releases the GIL), with a build running beside it.
- **Correctness:** all 738,901 records read back byte-identical.

The bodies go through our [pinned zlib](#pinned-zlib), so the plugin is the
same bytes on every machine.

## <a id="text-encoding"></a>Text is written as UTF-8 (2026-11-19, after play; not yet played)

In the FO3 intro the G.O.A.T. answer "But doctor, wouldn’t that cause…" drew
"wouldn▯t". FO3 stores a curly apostrophe as cp1252 `0x92`. The export decodes it
to `’`, and every writer encoded it back to cp1252. Fallout 4 hands a plugin's
text bytes to its menus as UTF-8, so a lone `0x92` is an invalid byte and draws
as a box. Evidence:
- FO4's menu fonts all have `’ ‘ “ ” – — …` (`Interface/fonts_en.swf`:
  Roboto Condensed and its Bold, Share-TechMono, Futura PT). The message box
  and the Cleanroom DialogueMenu, which embeds no font of its own, use
  `$MAIN_Font` = Roboto Condensed. So the glyph exists, and the bytes are what
  failed.
- `Interface/fontconfig.txt` is UTF-8, and the one string Bethesda added to
  `Fallout4_en.DLSTRINGS` later (a Creations description) is UTF-8.
- Fallout4.esm's English strings hold `0x92` in only 61 + 14 strings (for
  example "O’Neill Family Manufacturing"), and the six DLCs in 5. Bethesda
  wrote almost nothing outside ASCII. xEdit still reads FO4 English as cp1252,
  so xEdit shows these strings correctly even though the game does not.

`fo4_import/base/text_encoding.py` re-encodes cp1252 text as UTF-8 while the
writer writes each top-level group (`FO4PluginWriter._finish_groups`, before
[compression](#record-compression)). The writer is the one place every record
passes. Text is built by about 50 cp1252 encode sites and copied raw from the
source plugin and FO4's masters. The pass touches only the subrecords xEdit's
FO4 definitions name as display text: `wbLString`/`wbLStringKC`, or a string
marked `cpTranslate`. That gives 101 subrecords in 59 records, in
`fo4_import/data/fo4_text_subrecords.json`, written by
`gen_fnv_subrecord_formids.py --text`. Binary data that happens to hold `0x92`
(FormIDs, colors) is left alone. Text that is already valid UTF-8 stays as it
is: the built FNV plugin already had "Fire Ant Fricass\xc3\xa9e" from some
writer. The five bytes cp1252 leaves undefined keep their Latin-1 code points,
as Windows converts them. Compressed records are skipped; only LAND and NAVM
are compressed, and they hold no text.

The generator also had a bug: it matched helper names case-sensitively, but
Pascal ignores case. So BOOK's `wbDESCreq` (helper `wbDESCReq`) went
unresolved. Fixing it added only `BOOK.DESC: none` to
`fo4_subrecord_formids.json`; the FNV and FO3 tables regenerate identical.

Counts:
- **Exports:** Fallout3.esm has 244 strings outside ASCII: 140 subtitles, 64
  notes or holotapes, 9 message buttons, 8 message bodies, 6 topics, 6
  terminals, 3 prompts, 2 container names, 2 objectives, and one each of a
  log entry, a loading screen, an actor note and a script comment. The characters: `’`×364, `…`×49, `“”`×93, `–`×6, `©`×6,
  `‘`×5, `®`×2, `é`×1. FalloutNV.esm has 96: 46 notes, 12 subtitles, 9 + 8
  messages, 7 topics, 5 terminals, 4 + 1 food or recipe names, and 3
  containers.
- **Built plugins:** the 20 MB Vault 101 build changes 80 subrecords in 62
  records (52 INFO NAM1, 9 MESG ITXT, 8 TERM UNAM, 7 MESG DESC, 2 QUST NNAM, 2
  INFO RNAM). The 253 MB FalloutNV.esm build changes 30 subrecords in 24
  records, and the pass adds 1.1 s to its write.
- Every non-ASCII subrecord the pass leaves alone in both builds is binary.
  There are 3,024 in FO3 and 9,992 in FNV, for example NPC_ NAM5, RACE STKD
  and PTRN FormIDs.
- The two FO3/FNV scripts with non-ASCII characters have them only in comments.

## <a id="pinned-zlib"></a>One zlib for everything we compress (2026-11-12)

**Python's zlib is not byte-stable across machines.** The `zlib` module is
whatever the interpreter was built with, and those compress the same input
to different bytes:

| Python | `zlib.ZLIB_RUNTIME_VERSION` |
|---|---|
| Windows 3.13 | `1.3.1` (stock zlib) |
| Windows 3.14 (the pipeline's Python: `native/dist` holds cp314 modules) | `1.3.1.zlib-ng` |
| Linux | the system's library; Fedora ships zlib-ng in its place |

Found on the casino movie: the same movie, every tag identical, came out at
11,305 bytes on 3.13 and 11,323 on 3.14
([swf_framework.md](swf_framework.md#mxmlc-setup)). Decompressing is not
affected: inflating gives the same bytes from any of them.

**The fix:** `fo4_import/base/pinned_zlib.py` compresses with our own copy
of stock zlib 1.4 (`native/src/f3_zlib/zlib`: its deflate sources,
unmodified, from zlib.net, SHA-256 of `zlib-1.4.tar.gz`
`02dd1597…6ad584` checked against the site's). zlib's license ships beside
its sources as `native/src/f3_zlib/zlib/LICENSE` (the zlib license:
permissive, compatible with our GPL-3.0; its notice must stay with the
source). `native/src/f3_zlib/f3_zlib.c`
exports one call, `f3_deflate` (window bits 15 or -15, memory level 8, the
default strategy, as `zlib.compress`). It is built by
`python -m tools.generators.gen_native_c f3_zlib` into `native/dist/f3_zlib.dll`
(`.so`/`.dylib` elsewhere), a plain library loaded through ctypes, so one
build serves every Python version. It is committed and required: a missing
library raises; nothing falls back to Python's zlib. Stock zlib is plain C
with no CPU-dependent code paths; zlib-ng picks code by CPU at run time, and
no source says its output is the same everywhere.

Routed through it: LAND and NAVM bodies (`record_compression.py`), texture
BA2 bodies (`ba2_textures.py`), and the face-fit file (`face_fits.write`,
`pinned_zlib.gzip`: gzip.compress's own header, mtime 0, OS 255). The mxmlc
movies stay uncompressed (`mxmlc.undated`).

**Checked:** the same digest over every test sample at levels 1, 6 and 9
and gzip on Python 3.13 and 3.14 (`tests/test_fo4_pinned_zlib.py`). On
3.13 the bytes equal `zlib.compress` and `gzip.compress`. Against
Bethesda's own bytes (decompress, recompress, compare):

| Sample | Pinned zlib matches | zlib-ng (3.14) matches |
|---|---|---|
| `Fallout4 - Textures1.ba2`, 402 chunks, level 6 | 402 | 0 |
| `Fallout4.esm`, 300 LAND + 300 NAVM bodies, level 9 | 600 | 199 |
| Our deployed `FalloutNV - Textures.ba2` (2026-11-11), 150 chunks | 145 | 5 |

Our deployed archive mixes both: chunks copied forward from earlier packs
are stock zlib's, chunks recompressed on 3.14 are zlib-ng's.

**Cost, measured on Python 3.14 against zlib-ng:**
- Record bodies, level 9: 22.1 MB in 0.42 s (zlib-ng 0.35 s).
- Texture bodies, level 6, on the texture packer's 15 threads: 177.2 MB in
  0.67 s (zlib-ng 0.26 s). That is about 6 s more for a full repack of
  about 2.5 GB of textures; unchanged textures are copied, not recompressed.

**Not yet pinned:** the Skyrim side's compressors: `asset_convert/ui/swf.py`
(CWS movies, DefineBitsLossless)
and `record_convert/navmesh/from_pgrd.py` (NAVM records; it feeds the shared
navmesh cache tag, so changing it means republishing). The collision cache
(`collision_extract._serialize`) is local, and its content hash already
ignores the compressed bytes.

## <a id="menu-speakers"></a>A menu offers only what its speakers can say (2026-11-04, superseded)

**Superseded 2026-11-11:** `menu_speakers` went with the XDI menus; our own
menu model builds each answer topic once, with no copies per menu
(`9c8f374a`, [menu as built](fo4_dialogue_menu_plan.md#converter-built)).

The dialogue lines were 146 MB of the 480 MB plugin: 241,104 INFO (FNV has
23,247; Fallout4.esm 78,087), 580 bytes each against vanilla's 161, and 92 MB of
that was 2.43 million conditions (vanilla: under one per line).
- **The copies are the design.** XDI needs each menu to hold its options and
  answers, so a line FNV reuses in many Choices lists is copied into each:
  4,399 menus against FNV's 4,546 distinct Choices lists.
- **The conditions were not.** `Conversations._option` put every Hub line of
  a menu's topics into every menu, whichever speaker the menu belongs to.
  GOODBYE (`000000D4`) has variants from every quest ("Goodbye.",
  `<Log Off>`, generic voice-type farewells); each later variant carries the
  negation of every earlier one (`_earlier`, FNV's first passing line), so
  41,538 Goodbye options in 4,399 menus held 1,537,441 conditions, 63% of
  all, about 37 each. Their voice-type tests alone made 906,355 GetIsVoiceType
  conditions, against FNV's 16,833.
- **The fix.** `menu_speakers` records, per Choices menu, the FNV actors the
  lines leading to it name (as `joined_steps` finds joins), or None when a
  line names no one. `_option` keeps only the lines one of them can say by
  its fixed facts (`_can_say`: GetIsID, voice type, factions no script
  changes); the Hub's topic list, said by many, keeps all. A line left out
  could never pass in that menu, so no option a player could see goes.
  Counted as `menu lines no speaker of the menu can say`.

## <a id="intense-training"></a>Intense Training (2026-11-04, after play; built, not played)

Taking the perk gave nothing. FNV's perk sets stage 100 + rank on `Generic`
(000038B2) through a Quest Stage effect. The export reads that one-byte stage
as two bytes (52581 for 101), but `perks.py` already masks it. Stage 101's
script is `AddSpecialPoints 1`, which had no row and converted to a TODO
comment.

Now `AddSpecialPoints n` is the character menu `addspecial`.
`F3NV_CharacterRules.AddSpecialPoints` shows FalloutHelpers.esl's
`TES4SpecialPointMessage` (0xB01), one button per SPECIAL stat, once per
point:
- A pick below 10 raises that stat's base by 1. Its governed skills rise by
  2, and on a Luck rise every skill rises by the change in Luck's half,
  rounded up, as the starting values (`SetSkillBases`) count them.
- A pick already at 10 shows the box again. FO4 message buttons carry no
  conditions, and LevelUpMenuEx adds perk and skill points but not SPECIAL
  ones.

**Still no box (2026-11-07, after play; built, not played).** The 11-07 build
had every link: rank 1's PRKE quest-stage effect (`FNV_Generic`, stage
101), the stage's fragment sending `addspecial`, the rules' handler and
the 7-button box. The Papyrus log showed no error from any of them, so the
stage never ran. Fallout4.exe 1.11.240's quest-stage perk entry
(`BGSQuestPerkEntry` vtable slot 11, 0x623090) starts the quest if needed,
then sets the stage (0x66B550). The stage runner (0x683340) skips a stage
already done unless the quest has Allow Repeated Stages (DNAM 0x0008); the
stage's fragment does not run and nothing is logged.
- FNV's Generic has that flag (DATA flags 25), and so do 33 other FNV
  quests (34 of 436). `pack_fnv_quest` wrote only Start Game Enabled, so
  every quest lost it.
- Vanilla's own SPECIAL perks work the same way: `TrainingST01`-`05` all
  set `PerksQuest` stage 600 (Strength +1), and PerksQuest carries the
  flag (DNAM 0x0119).
- Now the quest keeps FNV's flag (`records.REPEATED_STAGES`).

Untested assumption: the perk was taken where stage 101 was already done
(as on a save that took Intense Training under the 11-04 build, whose
stage 101 was a TODO). LevelUpMenuEx adds the perk through the engine's
AddPerk (`PRKF.dll`, after "tryna add perk"). It raises a SPECIAL itself
only for vanilla's `Training*` perks (0xD9784 to 0xD97A2).

**Still no box in build 1108c (2026-11-08, after play; not yet built).**
`FNV_Generic` had the flag (DNAM 0x19). The perk was taken on a new rank,
and the box did not appear after leaving the menu. Papyrus.0.log (14:25 to
15:03) again has no error from the fragment, the event, the rules or the
box. So the assumption above was wrong, or not the only cause. One of
these links still fails, and neither static data nor the log shows which:
- the engine never runs the perk's stage. LevelUpMenuEx's call target is
  resolved at runtime; Papyrus `AddPerk` goes to 0xC92010, which queues
  the perk on the actor.
- the box opens inside the level-up menu and is lost.

The rules no longer depend on either:
- **Perk stages from the rules.** `Perks.stage_effects` lists every
  rank's quest stage effect on a built quest: FNV 20 effects on 10 perks,
  Intense Training's 10 among them. `character.stage_properties` gives
  them to `F3NV_CharacterRules` (`StagePerks`, `StageQuests`,
  `StageIndexes`). When the level-up menu closes, `RunPerkStages` waits
  1 s of game time, so a stage the engine runs itself lands first. It then
  sets each held rank's stage that is not done. The perk's own effect
  stays: 2 of these perks are also added by scripts (`PowerArmorTraining`,
  6 calls in FO3/FNV).
- **The box after menus.** `AddSpecialPoints` waits 0.1 s first, which
  game time only passes outside menus.
- **Traces.** With tracing on, `perkstage` logs a stage the rules had to
  set (so the engine did not), and `addspecial` logs the box being
  reached.

The perk's stage marks payment, so a save whose rank never paid out gets
its box at the next level-up menu close. A stage that was done without a
box (under the 11-04 build) stays done: `setstage FNV_Generic 101`
(through 110) from the console.

**Build 1108d (2026-11-09, after play; not yet built): the stage runs, the
box is lost.** The traces in Papyrus.0.log (23:39 to 00:15) settle it:
- No `perkstage` line, so the rules never had to set a stage: the
  engine's own perk entry ran it.
- `addspecial` was reached 3 times with the box filled. The one from the
  perk (00:07:08) came in the same second as `PipboyMenu` closing; FO4's
  level-up menu lives in the Pip-Boy. The user saw no box.
- The other two (23:50:08, 00:07:21) came seconds after any menu: the
  user's hand runs, whose box did show.

So `Message.Show()` called while the Pip-Boy is still closing never shows.
The 0.1 s `Utility.Wait` passed during the close animation. Now each box
first waits in `WaitOutOfMenus`:
- `Utility.WaitMenuMode` steps until neither menu mode nor `PipboyMenu`
  (F4SE `UI.IsMenuOpen`) is on;
- then 0.5 s of game time.

`addspecial` now also traces each pick: the button, the stat and its value
before.

## <a id="fatigue"></a>Fatigue and knockouts (built 2026-11-04, not yet played)

FO3/FNV knock an actor out when its Fatigue drops to 0 or below. Fatigue
then returns 1 a second (`fFatigueReturnBase` 1, `fFatigueReturnMult` 0)
toward its base, and the actor gets up once it is above 0. Fallout 4 has no
Fatigue, and the shared converter wrote it as Skyrim's `Stamina`, which
Fallout 4 lacks too. So 14 script properties (`TES4AV_Stamina`) were
unfilled, and every knockout FNV scripts with it did nothing:
- gas grenades and the Sleepytime dog treat;
- the boxing gloves, tape and cattle prod;
- Orris's staged ambush (VMS19);
- the Legion warehouse in Freeside;
- Carlyle St. Clair (VMS18);
- the check for whether Hidden Valley's Legion sniper is out (VMQ03a).

Now:
- **The helper actor value.** `FalloutHelpers.esl` holds `TES4Fatigue`
  (`FALLOUT4_HELPER_AVS`, object id 0x821). Its default is 200, an average
  FNV NPC's: `fAVDNPCFatigueBase` 90, plus Endurance 5 × 20, plus level 1
  × 10 (`FALLOUT4_HELPER_AV_DEFAULTS`). A read is a plain `GetValue` or
  `GetBaseValue`.
- **Writes go through the polyfill** (`commands._fatigue_call`) as
  `TES4Polyfill.ChangeFatigue(actor, fatigue, op, value)`. The op is 0 for
  SetAV (the base value), 1 for ModAV, 2 for DamageAV, 3 for RestoreAV and
  4 for ForceAV.
- **ForceAV keeps the base.** It sets only the current value, by damaging
  or restoring the difference. Orris's thugs get up through
  `ForceAV fatigue -310`, then `SetAV fatigue 280`, then
  `ForceAV fatigue -1`: base 280, current -1. Treating ForceAV as SetAV
  would leave them down for good.
- **The knockout.** At 0 or below, `ChangeFatigue` calls
  `SetUnconscious(True)` and starts `RecoverFatigue` (no wait). That
  restores 1 a second while the base is above 0, then wakes the actor. A
  base at or below 0 keeps the actor down until a script sets or restores
  Fatigue.
- **Drift.** Every actor starts at 200, not its own FNV value from
  Endurance and level.
- **The boxing gloves, tape and cattle prod** did nothing until 2026-11-06:
  their scripts name the target through `GetOwnerLastTarget`, which converted
  to None. Fixed by [weapon hits](#weapon-hits).

### <a id="weapon-hits"></a>Weapon on-hit scripts (built 2026-11-06, not played)

FNV runs a weapon's `OnHit` block when the weapon hits, `GetOwnerLastTarget`
naming the actor hit. Six weapons have one: the boxing gloves (three),
the boxing tape and the cattle prod (Fatigue damage, Health on the player),
and the Zap Gloves (`imod ZapGloveISFX`). The converter made them
`ObjectReference` scripts registering hits on themselves, so they ran only
when a dropped weapon was struck, on a target of None.

Fallout 4 sends a weapon no hit; it runs a weapon's object effect on what
the weapon hits (EITM: 30 vanilla weapons, the Cryolator's
`EnchCryoFreeze` among them). So on Fallout 4:
- a script attached only to weapons with an `OnHit` block converts as an
  effect script: the block is its `ScriptEffectStart`, `GetOwnerLastTarget`
  its target (`script_convert/weapon_hits.py`);
- the weapon carries no script; its object effect is an enchantment of one
  script effect running it, touch-delivered, laid out as `EnchCryoFreeze`
  (ENIT flags 0x4), EITM before ETYP (`equipment._hit_effect`).

- `GetContainer`, who holds the weapon, is the effect's caster
  (`resolve_name._container`). Only weapon scripts ask it in such a block: 5 in
  37 exports, four of them YUP's.

**A script with conditional variables counts too (2026-12-26, not built).** The
build knew an on-hit script by a first line *ending* in `extends
ActiveMagicEffect`. Four of YUP's copies have number variables, so theirs end
in `Conditional`; its boxing gloves, golden gloves, boxing tape and
cattle prod got the script on the weapon itself, where Fallout 4 refuses it, and
lost the hit effect ([#393](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/393)).

**FNV's own weapon enchantments (fixed in code 2026-12-08, not built).** The
FO3/FNV WEAP export carries EITM (59 FNV weapons, 23 FO3). The same object
effect carries it: after the on-hit script's effect, each effect of FNV's
enchantment that `AttackSpells` converts on the actor hit (script effects by
`script_effects`, detrimental value effects on `crPoisonEffect` or a copy),
each with FNV's conditions (`perks.effect_conditions`; an effect whose
conditions cannot convert is left out, so the EMP damage stays on robots).
These are written after perks, as armor's are. FNV's enchantment replaces the
template's EITM; a weapon none of whose effects converts keeps the template's.
Measured on the built plugins: FNV 18 of 50 enchanted copies gain effects (the
Legate's two swords and Mean Sonofabitch's knockdowns, the flamers, the Tesla
cannons, the EMP weapons, the centaur spits, Miss Fortune's gun); 32 carry only
`DummyNV*` description effects and keep the template's. FO3: 17 of 17 (Dart
Gun, Mesmetron, Shocker, the flamers, Charon's shotgun scene). Copies losing
a template EITM: the Flamer (Fallout4.esm's `FlamerFXEnchFireHit` visuals;
FNV's `FlamerEffectScript` plays the smoke and flames instead), the centaur
spits (Fallout4.esm's Mirelurk hunter poison), FO3's Firelance and Burnmaster.

<a id="effect-condition-forms"></a>**Forms an effect's conditions test (fixed in code 2026-12-28, not built).** The
form map the conditions convert through held only what lines, packages and
ambient idles test. An item, item list or actor that only an enchantment, spell
or perk names was unknown: its test never converted, or was settled as never
there, and a mod could not see its masters' record of it. All ten attack effects
of BLTC's dart guns and needles test `GetItemCount AnimationRestrictedArmors == 0`
(Fallout3.esm's list) and were dropped, so a sedative dart did not knock anyone
out. `condition_forms.part_tests` now hands every ENCH, SPEL and PERK condition
(and since 2026-12-31 every message button's, terminal option's and quest's) to `master_forms`
and `condition_map` as well. Of the exports, 1 to 27 such forms
per record type in 18 plugins, among them the lists Cowboy, Grunt, Demolition
Expert and Pyromaniac test, and the power armor exceptions of the EMP weapons.

**No stagger.** FNV's WEAP has no stagger field and no hit staggers, so every
weapon copy writes DNAM Stagger None (+124, `equipment._stats`): FNV 215 of
222 copies change, FO3 123 of 130
([hit reactions](../reference/fallout_hit_reactions.md#ours)).

<a id="on-hit"></a>**What a killing hit does to the limb** (2027-01-01, not built or played,
[#1080](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1080)). A weapon's On Hit says it: 0 the
formula, 1 cut off only, 2 burst only, 3 neither. Both engines read the four alike, after
the same roll (New Vegas 0x646E50, Fallout 4 0x6CC320). Ours kept the template weapon's, so a BB
gun, brass knuckles and a baseball bat (3) burst limbs, a combat knife and a machete (1)
burst what they should cut, and a laser pistol's rule depended on its stand-in.

| On Hit wrong in the installed builds | of |
|---|---|
| FalloutNV | 154 of 254 weapons written |
| Fallout 3 | 84 of 149 |

Each copy now takes the source's (`equipment._stats`). A bare hit uses `Fists` (000001F4: 3) in
the source, a creature's bite too, so an own rig's unarmed weapon is 3
(`rig/records.unarmed`); Fallout4.esm's `UnarmedHuman` already is. Vanilla blade and spike mods
change the rule as well (property 9), but no converted weapon carries one.

<a id="limb-damage"></a>**Limb damage of a weapon** (2027-01-01, not built or played,
[#1082](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1082)). `DNAM` +116 multiplies what a hit does
to the limb, beside its damage to Health (New Vegas: the end of `SetTargetedLimb`, `hitdata`). It was
never read. 13 weapons of FalloutNV.esm have one (machetes 2, cleavers and hatchets 1.5, Dead Sea 2.5,
two guns 10, the camera 0.1), 7 of Fallout3.esm (Railway Rifle 3), 19 of Dead Money, 24 of YUP.

Fallout 4's weapons have no such field; its weapon mods use a keyword and a perk entry
(`ModExtraLimbDamage`: 115, Mod Outgoing Limb Damage, x 1.25). So does ours: `type_tests` marks
the weapon `FNV_LimbDamage_<n>` and the combat rules perk multiplies for each n
(`spike/limb_damage.py`). **Entry 115's tabs are attacker, target, weapon** (hit handler 0xCD3178 and the
vanilla perks), not attacker, weapon, target as the damage entry's. A blast's limb damage is another entry
(76) that knows no weapon, so Nellis's munition (5) keeps 1.

### <a id="trigger-objects"></a>Loose objects in a trigger (2026-12-26, not built)

FO3/FNV send a trigger's block everything inside it, and a person's command does
nothing on a toy car. Ours cast what entered to `Actor`, got None, and Papyrus
logged an error per call: Lonesome Road's kill trigger (`GetDead`, `KillActor`)
raised 2,760 in one short visit
([#294](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/294)). In a trigger's
functions, after `X = akActionRef as Actor`, `X.Kill()` now runs only `If X`, and
a yes/no call reads `(X && X.IsDead())`: false, FNV's 0. The branch around it
still runs, as FNV's did (`script_convert/trigger_objects.py`). Calls that return
a form or a number are left as they are.

### <a id="package-end-in-scene"></a>A talk ends a finished package again (2026-11-27, not played)

Amata's door greeting (00067772, voice 6.92 s) ended after 3.1 s in every
traced run. Her `CG04AmataWatchVaultDoor` (00033B6D) ends at the vault door,
and its end says `CG04AmataSpeech` ("Oh my God... you actually opened
it..."), traced at the arrival. When the player talked to her, the greeting
scene took her and Fallout 4 ran the package's end fragment again (traced
33 ms after the scene began, 5.5 s after the first end, the package still
current). Its `SayWhenFree` waited 3 s for her to stop talking, gave up, and
said the topic, which ended the greeting line. FO3/FNV conversations never
end a package.

`PackageEndRepeats` now also treats an end as a repeat when the actor is
still on the package, it ended once already (`F3NV_PackageState.Done`), and
a scene holds the actor (`IsInScene`). The 1 s window stays for Fallout 4's
re-ends on AI updates. Without the scene test, a package that ends every day
(day package, then night, then day again) would lose its later ends.

`SayWhenFree` waits up to 20 s for the speaker's line, not 3 s: FNV queued a
Say until the line ended, and the 3 s cap cut any longer line.

### <a id="ai-procedure"></a>Native reads in script guards (built 2026-11-06, not played)

Three FNV reads dropped out of `&&` guards, so the guard passed early
([script markers](script_markers.md#native-read-follow-ups)):
- **`GetCurrentAIProcedure`** (8 Camp Golf package end fragments wait for
  every Misfit to reach 17, Done; 3 more scripts test 8 Sleep, 21 Get Up and
  43). Fallout 4 has no procedure read. `TES4Polyfill.AIProcedure` answers
  17 while the package whose end fragment last ran for the actor is still
  its current one (Fallout 4 keeps a finished package current;
  `PackageEndRepeats`, which every converted end fragment calls, records it
  in the helper quest `F3NV_PackageState`, `FalloutHelpers.esl` 0x902, the
  oldest of 128 actors giving way); 8 while `GetSleepState` is 3 or 4; 21
  while `GetSitState` is 4; else -1. A package with no end fragment records
  nothing, so its actor never reads Done.
- **`IsLimbGone <n>`** (the giant mantis, Cook-Cook, Nephi, Violet): no row
  at all before. `TES4Polyfill.LimbGone` maps FNV's body-part numbers
  (GetHitLocation: 0 Torso to 13 Brain) to Fallout 4's names for
  `Actor.IsDismembered`, the same names. With a second number
  (`IsLimbGone 0 12`, the Ghost People) it asks for any limb of the range
  (FNV `0x5be760`): `TES4Polyfill.LimbsGone`.
- **`GetTalkedToPC`** in scripts (VMS07's Anders, Arcade's Caesar rant, the
  Racket lines): reads the `TalkedToPC` helper value
  ([first-meeting greetings](#talked-to-pc)).

### <a id="ghost-people"></a>Dead Money's Ghost People get back up ([#909](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/909), 2026-12-31, not played)

`NVDLC01GhostSCRIPT` keeps each Ghost Person essential, so an empty health bar
only knocks it out. While it lies there the script takes the flag off (it can
now be finished), sets its limbs to 10, and puts the flag back when it stands.
A ruined limb, a lost limb or a critical death kills it for good. Three reads
and one command of that script had no row, so the flag was never set and a
Ghost Person died like anyone else:

| FNV | Fallout 4 |
|---|---|
| `SetActorRefEssential n` (Dead Money 22 lines, YUP the same script, Master Build about 10) | `TES4Polyfill.SetRefEssential`: `Actor.SetEssential`, a flag of the reference here too (`0x10fb050`) |
| `IsAnimPlaying` with no group on an actor: 1 while any of its animation sections plays (`0x5c14a0`), so 0 only as a limp body | `TES4Polyfill.ActorUp`: not dead and not down. `TES4_AnimPlaying` times what a script started and read 0 for a person: Lucy West, Doctor Barrows and the FFEDoctor encounters started their work idle again on every pass |
| `IsLimbGone 0 12` | [the range](#ai-procedure) |
| `KillActor player 1` | [the limb too](#kill-limb) |

**Taking the flag off a body that is down.** Fallout 4's actor update
(`0xc641db`) checks an actor lying in the essential state (life state 7) that
is neither essential nor protected: it stands up at once, or dies if its
health is 0. So `SetRefEssential` makes a downed actor Protected instead. The
engine clears Essential in the same call, the player can finish it
(`0xc63400`), and it gets up by itself (`0xc83f80`) with full health and whole
limbs. FNV's stands with its limbs still at 10
([drift](fo4_drift.md#recorded)).

### <a id="kill-limb"></a>A scripted kill takes its limb off ([#910](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/910), 2026-12-31, not played)

`KillActor <killer> <limb> [cause]` kills and then bursts the limb. Only the
kill was converted, so Primm's sheriff kept a head, and so did everyone a slave
collar or a spore carrier killed: 259 different lines in Fallout 3 and its DLC,
205 in New Vegas and its.

The source engine adds 1000 to the limb's burst chance and nothing to its
sever chance (FNV `0x5be2a0`, Fallout 3 `0x7d4f40`), and every human part has a
burst chance, so the limb always bursts and is never cut. It needs loaded 3D
and leaves children alone. `TES4Polyfill.KillLimb` does the same with
`Actor.Kill` and `Actor.Dismember` (force explode), waiting for a load under
way as `OnLoad` triggers run early. `Actor.Kill` does nothing to a Protected
actor unless the player is the killer (`0xc5b410`), so any other killer takes
that flag off first. The third argument (the cause) has no Fallout 4 use.

## <a id="people-heights"></a>People's own height (2027-01-01, not built or played)

An FNV person has a height of its own (`NPC_` NAM6), a multiplier: the engine
sizes an actor by its reference's scale times this (0x567400, the function that
applies a creature's base scale too). At 0 it takes its race's height for its
sex (0x6041D0), 1 for every adult race and 0.8 for the children's; it comes
with Traits from a template. The GECK wiki calls it unused, which is wrong. The
export drops NAM6, so `spike/people_height.py` reads it from the source
plugins. Until then every person was 1.

FO4's `NPC_` has the same field, NAM6 and NAM4 (least and greatest), and
multiplies it in the same way with its own race's height. Our body already has
the race's size, so what is written is the person's height over the race's. 91
people in FalloutNV have one that is not their race's: the Legion's
named guards (1.02 to 1.05), the Followers' guards 1.05, the Fort's greeter
1.1, Legate Lanius 1.15, Freeside's granny gang 0.85 to 0.95.
Dead Money's Christine is 0.92. Weight (NAM7) only shows in the original's face
menu and is not carried.

## <a id="response-sounds"></a>Lines that are a sound (#1111, not played)

Dogmeat, ED-E and a few others have no recordings. Each of their responses
names a sound record instead (TRDT +16; the export drops it): `<bark!>` plays
`VOCDogmeatTactics00096B771`, `{Happy Beep}` a file of `fx\npc\ed_e\happy`.
Until now ours wrote none, so all of these showed their text in silence.

Fallout 4 has the same field (TRDA, a sound descriptor) and uses it alike: 151
responses of Fallout4.esm (Dogmeat's bark, brahmin, robots' pain), 50 in the
DLC. Its engine plays the sound in place of the recording, and the line lasts as
long as the sound (Fallout4.exe's decompile, `Actor` speaking a response).

Lines outside the radio that name a sound, with no recording or a stub of
silence:

| Who | Lines | What |
|---|---|---|
| Dogmeat | Fallout 3, Broken Steel | barks, whines, growls, pants |
| ED-E | New Vegas, Lonesome Road | beeps, his battle tune, his laugh |
| Liberty Prime | Fallout 3, Broken Steel | combat and door lines, mixed to carry far |
| Creatures and robots hit or dying | both | cries, `Bzzt.` |
| Snuffles of Sloan, Cheyenne | New Vegas | snuffles, a sniff |
| The Pitt's arena crowd, Point Lookout's ghost child | DLC | cheers, giggles |

A Behemoth's eight roars stay out: nothing is recorded in its voice type, so it
keeps the one of the Fallout 4 body it stands on, with that body's roars.

The radio's topics are left out: their sounds are songs, which the station's
playlist plays ([radio](fo4_radio.md)). `response_sounds.py` reads the field
for both.

## <a id="imod-sounds"></a>A screen effect's own sound (#1113, not played)

An FNV imagespace modifier can name a sound (IMAD `RDSD`), and the engine plays
it, all around the player, each time a script applies the modifier
(`ImageSpaceModifierInstanceForm::Trigger`, 0x5299A0). A second one (`RDSI`) plays
when it is removed. Fallout 4's IMAD has no field for either.

The exporter dumps both, and `imod`/`ApplyImageSpaceModifier` of a modifier with
a first sound converts to the modifier's `Apply` and the sound's `Play`. Who has
one and is applied by a script:

| Plugin | Modifier | Sound |
|---|---|---|
| FalloutNV | `BarkScorpionPoisonISFX` (nightstalkers', geckos' and datura's poison too) | a sting |
| | `NVCaveEnteringISFX`, `NVCaveExitISFX` | cave wind |
| | `CGCameraFlashISFX` (the thermite in Ring-a-Ding-Ding) | a blast |
| Honest Hearts | `NVDLC02SacredDaturaPoisonIS`, `NVDLC02SacredDaturaPoisonISFX` | the same sting |
| Old World Blues | `NVDLC03RadarConcussionISFX`, `NVDLC03PlayerRezInISFX` (the Big MT fence) | its shock and the way back |
| | `NVDLC03StealthSuitONISFX`, `NVDLC03StealthSuitOFFISFX` | the radio's found and lost beeps |
| | `NVDLC03RedMistISFX` (Battle Brew), `NVDLC03X8ExperimentFX` | a heartbeat, a robot forge |

Six more in FalloutNV.esm belong to weathers, which the engine blends in without
that call, so their sounds are never heard. None of the sounds loops. Only Battle Brew's other modifier has
a second sound, and no script applies that one. Fallout 3 has none.

## <a id="faces-shown"></a>The faces people show (2027-01-01, not built or played)

Every response of an FNV line names an emotion (TRDT: neutral, anger, disgust,
fear, sad, happy, surprise, pained) and its strength, 0-100, 50 by default.
Every person has a mood (AIDT: neutral, afraid, annoyed, cocky, drugged,
pleasant, angry, sad), the face under a neutral line and when nobody talks.
Until now neither was converted, so everyone spoke with a blank face.

Fallout 4 has both, as `AnimFaceArchetype...` keywords:

- A response names one (TRDA, first field). 40,000 of Fallout4.esm's 75,000
  responses do.
- A line that names none (`FFFFFFFF`) shows the keyword on its speaker (NPC_),
  as does an actor who is silent. 498 of Fallout4.esm's 3,015 NPCs have one;
  the rest are `AnimFaceArchetypeNeutral` (`0xCA75B0`).
- The engine sets `CombatAnger` and `...Afraid` itself when a person attacks or
  flees, so those need nothing.
- The keyword's name finds a pose in `Misc\FaceEmotions.bin` (54 morph
  weights), a woman's first under `Female...`. The same file holds the mouth
  shapes of speech, so a head that moves its lips shows these too. A speaker
  without such a head (a robot) is skipped (`0xD3B140`).

`expressions.py` gives each emotion and mood FO4's face of the same name:

| FNV emotion | Fallout 4 | FNV mood | Fallout 4 |
|---|---|---|---|
| anger | Angry | afraid | Afraid |
| disgust | Disgust | annoyed | Irritated |
| fear | Afraid | cocky | Confident |
| sad | Sad | drugged | Tired |
| happy | Happy | pleasant | Friendly |
| surprise | Surprised | angry | Angry |
| pained | InPain | sad | Sad |

**Strength.** FO4's faces have none, and they are bolder: measured on both
games' own head shapes, a pose moves the face 1.5 to 6 times as far as FNV's
emotion does at 100 (surprise and disgust less). So strength only decides
whether a line has a face at all: under 25, half the default, it keeps the
speaker's own. Dead Money's writers used 5 to 15 for most lines, which barely
move a face in New Vegas either.

Responses with a face: 13,302 of Fallout 3's 29,463, 4,767 of New Vegas's
29,674, and 3,781 of the nine DLC's.

An actor whose traits come from a leveled list takes the keywords of whoever
the list draws, so its own mood isn't used.

**The body donor's own character.** Every converted person is a copy of a
Fallout 4 body (`_rules.body`). Doc Weathers, the men's, is
`AnimArchetypeFriendly` and `AnimFaceArchetypeSarcastic`: 2,045 people of New
Vegas's build and 993 of Fallout 3's, raiders and legionaries included, smirked
and stood as its `MT\Friendly` clips do. The male ghoul's and the boy's donors
are Friendly in both; the women's and girl's have none. `bodies()` now drops the
donor's keywords. No idle, package or line in either game tests a mood, so a
mood gives a face and no stance. Most of Fallout4.esm's NPCs (2,110 of 3,015)
have no stance either.

## <a id="loading-screens"></a>Loading screens (2027-01-01, not built or played)

`load_screens.py` converts the LSCR records. Until now none was, so every load
showed a Fallout 4 model and a tip about the Commonwealth. FalloutNV.esm has
208, Fallout3.esm 150, Dead Money 75, Point Lookout 15, Anchorage 6; five of the
mods we convert edit or add some. The other DLC have none.

**The picture.** FNV stretches the ICON over the whole screen. FO4 has no such
field: NNAM names a static, which the menu shows through a camera of its own.
Each picture becomes a static with one unlit sheet that fills that view.

- The camera stands at the origin and looks along +Y, 12 degrees to the top and
  bottom edge, 16:9 (`0x141068fc0`; no TNAM leaves the model at the origin).
- The menu's own backdrop (`LoadScreen02.nif`, moved by
  `fUIBackgroundModel_TranslateY`, 475) is a sheet at y 1475. Ours is at 1470,
  555.6 to each side and 312.7 up and down, and writes depth, so the backdrop
  never covers it. A screen wider than 16:9 shows the backdrop beside it.
- ONAM and ZNAM of 0 and the record flag No Rotation (0x8000) hold it still.

**Which screen.** FNV binds a screen to places (LNAM: an interior cell, a
worldspace, or one grid cell of a worldspace) and shows the ones bound to the
place entered before any unbound one. FO4 tests conditions, on the player but
with the *destination's* location. So each such place has a location of its own:

- a cell a child of the one it had, with that one's name and marker
  (`locations.own_location`, as the [GetInCell groups](#cell-families));
- a worldspace its root location, which its regions are children of;
- all with the keyword `FNV_OwnLoadScreens`.

A bound screen asks `GetInCurrentLocation` of its places (an OR); an unbound one
asks that the location lacks the keyword, and that it isn't the Commonwealth, so
Fallout 4's own places keep their own screens. FO4 puts a screen whose conditions
hold before every one without conditions (`0x141069f50`), and half of its own have
none; the others mostly need a one in a hundred chance or a Commonwealth place.

**Only a place's own screens.** `SetLocationSpecificLoadScreensOnly` hides the
unbound screens. Fallout 3 turns it on for the childhood and Tranquility Lane,
Anchorage's simulation turns it off at its end, and New Vegas never uses it. It
now sets the helper global `TES4OwnLoadScreensOnly`, which an unbound screen
tests too. Where no screen is left, FO3 shows `loading_screen01.dds`, the
"Please Stand By" card, without text. Ours is one more screen,
`FNV_LoadScreenStandBy`, whose conditions are an unbound one's with the global
at 1; without it Fallout 4's own screens would come up.

**When.** As FO4 does it: no picture when the destination is still in memory
(`0x1402cfd20`, `0x1402d86f0`) or for the console's `coc`. A save being loaded
names no location, so it shows an unbound one. Flag 0x400 (Displays In Main Menu)
is the same in both games.

**Differences.**

- FNV shows several pictures in turn, FO4 one with several texts.
- A region's location is shared with the unbound interiors behind its doors, so
  Point Lookout's own screens show in its houses too.
- A screen bound only to cells no build has is left out. Fallout 3's three for
  `Canterbury` and three for `BigTown` name empty dummy cells, which its engine
  compares exactly, so they never showed there either.
- The save list and Pip-Boy are unchanged: a place's own location keeps the name.
- With both games' plugins on at once, a save load can show either one's.

The exporter named LNAM's two grid numbers the wrong way round (the record holds
Y, then X: Boulder City is 12, 5). Until FalloutNV and YUP are exported again,
their screens for Boulder City, Goodsprings and Vault 11's entrance test other
cells.

## <a id="topic-lookup"></a>Topics are looked up when a line is said (2026-12-14, not yet played)

Fallout 4 holds a quest's topics, lines and scenes only while the quest runs.
They are loaded from the plugin as the quest starts (`0x673430`, called by
`0x66a950`, `0x66d470` and `0x681c10`) and dropped when it stops
(`0x673900`). A first load still has them all, so every property binds; each
later load drops and reloads only those of running quests. A script property
naming a topic of any other quest then logs `cannot be bound because <nullptr
form>` and reads None.

Some came back once their quest ran (`NarratorScript.VEndingIntro`, MQ05's
`MQ05LiScream`). Others stayed None: in Point Lookout's mansion battle
`FALLOUT3_DLC04ManMasterSCRIPT` lost Desmond's three lines at the second
load, DLC04MQ02 started 100 s later, and he said nothing ("cannot speak a
None topic info"). The narrators of Dead Money's and Old World Blues'
opening slides lost theirs the same way.

Every property lost in the logs names a quest that is not Start Game Enabled:
125 topics in the Fallout 3 profile and 200 topics and 4 radio scenes in the
New Vegas one. Quest flag 0x10, which keeps a quest's topics loaded, is no way
out: the engine starts every quest that has it with the game (`0x800130`,
`0x800230`), and Fallout4.esm sets it on 274 quests, always with 0x1.

So a converted script no longer holds a topic. `topic_lookup.topic_property`
declares `X__Id` and `X__File` (both `Auto Const`), and `X` as a read-only
property that returns `Game.GetFormFromFile(X__Id, X__File)`, as the
[walk-up scenes](#walk-up-before-quest) already do; code that uses `X` is
unchanged. `ObjectScripts.properties` returns such a topic as a `TopicForm`
(its FormID and the plugin that owns it, a master for a DLC script naming the
base game's topic), and `script_entry` writes the id and the file for it.
While the quest is not running the lookup gives None, as before. The topics
helper scripts hold (`F3NV_CompanionBarks`, `F3NV_PatrolSay`) and every talk
and chat scene belong to quests that start with the game, so they stay bound.

A radio station's program is the one scene list on a quest that may not run:
1 in FalloutNV.esm, 3 in Dead Money, 1 in Old World Blues.
`F3NV_RadioPlaylist` now takes `StepIds` and `StepFile` and looks each step's
scene up the same way.

Both need a plugin build: a script hotfix alone would find the ids empty, so
the hotfix [refuses](fo4_hotfix.md#needs-a-build) them.

## <a id="companion-wheel"></a>FNV's companion wheel (2026-12-17, built, not yet played)

Issue #213. In FNV, activating a teammate opens the companion wheel
(`CompanionWheelMenu`, decompiled in `references/fnv_decomp`), not a talk;
Talk To is one of its eight buttons. Fallout 3 has no wheel: its followers
take the same orders through dialogue, so its plugins write none of this
(`source_game`). We rebuild the wheel on our own movie, as the
[recipe menu](fo4_crafting_plan.md#built) is:

| Piece | Where |
|---|---|
| Movie `F3NV_CompanionWheel.swf` (eight buttons on a ring, the hub showing the title, the companion and the selected button's note) | `fo4_import/companion_wheel/as3`, installed by `movie.py` |
| Wheel quest `FNV_CompanionWheel` (`F3NV_CompanionWheel`, player alias `F3NV_CompanionWheelPlayer`), list `FNV_CompanionWheelTables` | the New Vegas game plugin, `fo4_import/spike/companion_wheel.py` |
| Table quest `FNV_CompanionWheelTable_<plugin>` (`F3NV_CompanionWheelTable`) | every FNV plugin that has wheel topics or companion scripts; it adds itself to the list as it starts |

- **Opening.** The converted `SetPlayerTeammate` calls
  `F3NV_CompanionWheel.SetTeammate`, which runs the native and has the wheel
  track the actor. A teammate whose own script does not take its activation
  is blocked and heard through a remote `OnActivate`. One whose script does
  (Veronica's `OnActivate` calling `Activate`) reaches the wheel through the
  FO4 override of `TES4_TwoStateActivator.DefaultActivate`. On each load the
  wheel tracks `Game.GetPlayerFollowers()` again, so a save from before the
  wheel gets it too. Open test, as FNV's: a living teammate not hostile to the
  player.
- **Toggles** (Aggressive/Passive, Wait/Follow, Keep Distance/Stay Close,
  Ranged/Melee) show the companion script's `FollowerSwitchAggressive`,
  `Waiting`, `IsFollowingLong` and `CombatStyleRanged`, read through
  `CastAs` and `GetPropertyValue`. The table lists each converted companion
  script with a bit per variable it declares. A pick flips the shown state.
  As the wheel closes, each toggle that changed has the companion say its
  follower topic (`FollowersTacticsCombatAggressive` and so on, `TOPICS`), and
  the line's result sets the variables, as FNV's engine does. Aggressive also
  sets `FollowerSwitchAggressive` directly, as FNV's engine does.
- **The topics** are player-choice topics in FNV (`VNPCFollowers`, Dead
  Money's `NVDLC01Followers`, Honest Hearts' and Lonesome Road's quests).
  `say_topics` counts them as said (`wheel_topics`), so each quest's become
  Custom topics. The table lists them by slot with their id and plugin file,
  and the wheel says the slot's topic of the table that lists the
  companion's script (`FindScript`), then the other tables' in turn, until a
  line begins (`SayBegan`). All 257 of the lines with a speaker, in New
  Vegas, its DLC and four companion mods, are for a companion whose script is
  in the same plugin; the other tables serve a companion whose script a mod
  replaced (YUP edits several). Asking every table held the companion about
  2 s for each without a line, 10 s with three DLC, and an order given
  meanwhile was dropped (#213, played 2026-12-24).
- **Use Stimpak** works when the companion is hurt or crippled: hurt, it
  takes one of the player's stimpaks and uses it; crippled only, a stimpak is
  removed. Each body part is then restored. **Open Inventory** opens the
  companion's inventory. **Talk To** activates the companion past the block.
  **Back Up** has the companion walk 256 units further from the player.
- **Words** are FNV's `sCWheel*` settings read from FalloutNV.exe. The
  game's GMST of the same name wins, matched in any case. FalloutNV.esm's
  `sCWheelUseStimPack` is spelled differently from the exe's
  `sCWheelUseStimpak`, so neither game uses it.
- **Assumed, not read from FNV:**
  - the health threshold for "hurt" (`DAT_01012070`, taken as below full);
  - the Back Up distance;
  - the line FNV plays after a stimpak (dialogue subtype 13), not played.
- **Left for #52:** combat Aggressive/Passive needs an F3NV.dll hook.

## <a id="const-properties"></a>Form properties are Auto Const (built 2026-11-04, not yet played)

Fallout 4 stores an `Auto` property's value in the save once a script
instance exists, and loading the save keeps that value over the plugin's.
So a property a later build fills stayed None in every save that had
already run the script. The play-test of 2026-11-04 loaded such a save:
Lonesome Road's `NVDLC04DivideSupport` still failed `GetDeadCount` about
1,100 times in 5 minutes, although the deployed plugin filled both tunneler
bases.

The external forms a converted script names (`conv.sc.property_refs`: a
quest, a faction, a reference, an actor value) are now declared
`Auto Const` on Fallout 4 (`assemble._declare`). The game reads a Const
property from the plugin on every load and never saves it, so each fill
reaches existing saves. A script never assigns these: they name an
EditorID's form, not a variable. The script's own variables stay `Auto`:
- value types (Int, Float, Bool) carry `Conditional`, so conditions can
  read them (GetVMScriptVariable);
- a Float starts at 0.0, because an unset Float property is None.

Fragment scripts (quest stages, packages, terminals, topic infos) declare
through `symbols.property_declarations`, which kept writing plain `Auto`
until 2026-11-19, so a later build's fill never reached a save that had
run them. Vanilla declares all 12,021 of its quest fragment properties
`Auto Const`. Fragment form properties and their `GlobalVariable`s now use
`symbols.form_property`: `Auto Const` on Fallout 4 (5,567 FO3 scripts, all
compiled). It does not fix the None properties of a stopped and restarted
quest ([stopped-quest-fragments](fo4_test_layers_plan.md#stopped-quest-fragments)).

## <a id="onload-disabled"></a>OnLoad skips a disabled reference; Activate needs an action ref (2026-11-20, sweep on the test laptop)

FO3's and FNV's `OnLoad` runs when the 3D loads, so never on a disabled
object, except a disabled trigger box, which has no regular 3D (GECK wiki,
OnLoad). Fallout 4's `OnLoad` also fires on a disabled object as it enters
the loaded area, and again when it is enabled (FO4 CK wiki,
OnLoad - ObjectReference). CG04's three radroaches in Vault 101 start
disabled until stage 18. On every load their `OnLoad` ran `StartCombat`,
and the game answered "Actor has no AI process" (`GetDisabled` 1 on all
three, in the kept game).

A converted `OnLoad` body is now wrapped in `If !IsDisabled()`
(`blocks.FALLOUT4_GUARDS`); the enable's own `OnLoad` runs it. A script
placed on a trigger box (`cross_ref.trigger_bases`: a base with a
reference carrying XPRM) keeps the unguarded body, as the source runs it;
the exemption is per script, so a script also placed on a plain reference
keeps the unguarded body there too. FO3: 142 scripts with a source
`OnLoad`, 130 guarded, 12 trigger scripts not.
Census of the placed references whose script has an `OnLoad`: FO3 has 21
disabled ones, 3 of them triggers (two vertibird landings and
`MQ11Vertibird01DummySCRIPT`); FNV has 641, 1 a trigger
(`VNelsonBattlefieldSCRIPT`).

<a id="onload-self-unset"></a>**A ref set only in OnLoad stays None while
disabled; FO3 does the same, silently.** `DLC04LvlManTribalRunBySCRIPT`
sets `mySelf` to `GetSelf` in OnLoad and calls `myself.getav Variable05` in
GameMode. Its four placed tribals start disabled (RecordFlags 0x800), so the
guard skips the assignment and the GameMode timer logs "Cannot call
GetValue() on a None object" about every pass (1,112 in one Point Lookout
run). FO3 runs scripts on disabled references ("Scripts will run on
disabled references", GECK wiki, Disable), its OnLoad hasn't run either, and
the call logs nothing. When the ref is enabled, FO4's own OnLoad fires (FO4
CK wiki), so `mySelf` is filled as in FO3.

<a id="unset-ref-engine"></a>**What FO3/FNV do with an unset ref** (#437; this
page said until 2026-12-26 that the block stops, which is wrong). Read in
`fnv_decomp` (`ScriptRunner::ParseOutput` 0x5e13a0, `RunScript` 0x5e0d20, the
variable lookup 0x5ac4f0, `Script::GetValue` 0x5ac7a0) and in Fallout3.exe's own
code (0x7b07c0, 0x786090). Only a named reference that is missing stops a script.
Through an unset *variable*:

- **a command runs on another object:** the one any copy of the script last
  found in that variable, else the reference of the line before if that was a
  command on one too, else the script's own object. Which one depends on play,
  so we skip the command. Authors who expect a missing link test for it
  (`MQ11FieldFXDaisyChainSCRIPT`: 36 of its 42 references have none);
- **a value reads 0** and the condition goes on, `Else` included.

`load_set_refs.none_guards` finds each `ref` variable that only OnLoad blocks
assign. Outside OnLoad:

- a command or an assignment that calls through one is wrapped in `If <var>`;
- so is a whole `If` whose test fails when it reads 0 and that has no other
  branch;
- any other `If` keeps running, and its tests read 0 while the variable is
  None: `(!ref || test)` when 0 passes, `(ref && test)` when it doesn't, both
  spelled out when it depends on another variable. A test with no conversion
  still drops out as a whole (`BinOp.guard`), never leaving a bare `ref`.

It covers 50 scripts: Fallout3.esm 6, FalloutNV.esm 9, Anchorage 9, Broken
Steel 4, Point Lookout 3, The Pitt 1, Zeta 10, Dead Money 7, Old World Blues 1;
none in Honest Hearts, Lonesome Road or the packs. Census of converted scripts
that set a ref only in a guarded OnLoad and call through it in the timer:
32 (Fallout3.esm 4, FalloutNV.esm 5, Anchorage 5, Broken Steel 3, Dead Money
3, Point Lookout 1, The Pitt 1, Zeta 10). Of their placed references whose
base is in the same plugin, 31 start disabled: Anchorage 26 (the
`mySelf = Self` ambushers), Point Lookout 4, FalloutNV.esm 1
(`VHDChumScript`).

<a id="maybe-unset"></a>**A ref set only inside an `If` may be None too
([#399](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/399)).** Honest
Hearts' `NVDLC02EncCodeHolderScript` and `NVDLC02EveCodeHolderScript` fill
`rActor01` to `rActor09` for as many actors as the encounter has, and the
clean-up disables all nine: 144 or 288 "Cannot call Disable() on a None
object" lines, in 11 of 114 test runs. New Vegas is silent and runs the
lines after it ([above](#unset-ref-engine)).

So a command called through a ref that the script assigns only inside an
`If` or a loop, and that nothing before it has set or tested, is emitted
inside `If <ref>`. The call did nothing on None, so play is the same. A
condition or an assignment reading through such a ref is left as it was: a
failed read already gives 0 in Papyrus, so only its log line is left. It covers 643 commands in 102
scripts: FalloutNV.esm 94/15, Dead Money 39/3, Honest Hearts 60/5, Old World
Blues 43/4, Lonesome Road 164/6, Fallout3.esm 69/20, Anchorage 11/5, The Pitt
4/1, Broken Steel 57/16, Point Lookout 1/1, Zeta 101/26. Not played.

The same sweep's other start-up error: a bare `Activate` with no action
ref. The GECK's Activate uses the caller's own action ref, and "if the
calling reference doesn't have an ActionRef, the object won't be
activated". `GenericProtectronSCRIPT`'s `OnPackageEnd ProtectronNotActive`
runs one on every Protectron before anyone activated it, and the
conversion passed the empty `TES4_LastActivator` to the native, which
raised "Action ref cannot be None" (4 per load).
`TES4_TwoStateActivator.DefaultActivate`, which every converted default
`Activate` goes through, now does nothing without an action ref.

## <a id="sweep-errors"></a>The FO3 sweep's error checks (2026-11-20, not yet swept)

The fifth FO3 stage sweep left 14 checks with Papyrus errors
([fo4_test_layers_plan.md](fo4_test_layers_plan.md#unmet-waits)). Each was
traced to the source data and the built plugin. Seven causes:

<a id="enable-children"></a>**Enable parents.** A FO3 reference with an
enable parent ignores `Enable` and `Disable` ("it will have no effect",
GECK wiki, Enable and Disable). FO4 ignores them too, but logs "cannot
enable an object with an enable state parent". MQ11 and MQ11LD enable
`MQ11FieldFX01L`/`R`, children of `0004C6F7`. The scan now records each
reference with XESP (`cross_ref.enable_children`), and
`commands_falloutnv.enable_child` leaves those calls out as a `;NE:` note.

The other half: an enable parent the build leaves out. The build places
the child in its parent's starting state, but nothing can switch it later.
MQ05 stage 85 enables `FFEnclaveEncampmentMasterREF`, an XMarker in the
"Dummy Cell" `FFEnclave000Encampment`, which no door reaches; it switches
on 171 references (124 objects, 12 NPCs, 35 creatures). An invisible
marker (XMarker, XMarkerHeading) outside the build that is the enable
parent of a built reference now goes into the first worldspace's
persistent cell, persistent (`named_refs.enable_parents`). FO3 census:
6 such parents with 137 built children. The 3 markers are placed; 2 NPCs
and 1 creature, in interiors outside the build, are not.

**Interiors an actor is moved into.** CG04 stage 110 moves a guard to
`CG04ReactorGuardStartMarker` in `Vault101Reactor`, cut content with no
working door (its door has no teleport, and CG04's unlock is commented
out). FO3 moves him there; FO4 had no such cell and logged "cannot be
moved to a None object's location". `interiors.moved_to` now seeds the
cell of any `MoveTo` target in code (not comments), not only the
player's. In FO3 that adds only `Vault101Reactor` (641 references).

**Radio stations past the Pip-Boy's band.** See
[fo4_radio.md](fo4_radio.md#band): MS16's three Disables and MS17's
Enable named radio references the build had left out.

**Objectives the source never authored.** For Oblivion, a quest with no
`Objective[]` gets an objective per journal stage. FO3 and FNV show only
their QOBJ objectives; a stage's log text is a designer's note ("This
repeatable stage adds notes to the player's pipboy"). The FO4 build writes
objectives only from `Objective[]`, so CG03Test and MS11Fin raised
"unknown quest objective". `quest_fragments` no longer derives objectives
when the target is Fallout 4.

<a id="unloaded-sound"></a>**A 3D sound at an unloaded source.** MQ01
stage 104's `MQ01BehemothArriveMarker.PlaySound3D` became
`Sound.Play(marker)`, and the marker stood unloaded while the sweep sat in
Vault 101: "Object reference has no 3D". FO3 plays nothing there. For
Fallout 4, `PlaySound3D` now plays inside `If TES4Polyfill.Has3D(<source>)`
(`commands_falloutnv.sound_at`), as `PlayGroup` already does.

`Has3D` waits out a load under way, but only for an actor or a base with a
model. `WaitFor3DLoad` (1.11.240, `+0x115F1B0`) queues the script until
3D arrives, and for a reference with nothing to load it never does: Operation
Anchorage's flicker trigger 00CD38 stopped at its sound for good (#522). A
trigger box is no such reference in either game: a primitive gets an empty
node (FO4 `TESObjectREFR::Load3D`; FO3 0x004F7B70 hangs the phantom on it), so
its sounds play. 00CD38 is the one of the 286 flicker triggers without a primitive,
and the only such caller found in both games and their DLC. FO3 plays nothing at it.

<a id="said-greeting"></a>**Say GREETING.** A script's `Say GREETING`
(CG02's Andy after his cake line, Big Town's residents, MQ05's intercoms:
12 speakers in 5 FO3 scripts) had no topic, so the `Greeting` property
stayed empty and FO4 raised "cannot speak a None topic info". The build
now copies the GREETING lines whose `GetIsID == 1` names a speaker such a
`Say` names (`sayers.said_greetings`) into one Custom topic,
`FNV_GREETING_Said`, in the generated Greetings quest, and fills
`GREETING` with it. It copies only those lines, not the whole topic (the
earlier objection: [said topics](#said-topics)). A generic greeting
with no `GetIsID` is not copied. A `Say GREETING` on the script's own
actor (`SayWhenFree(Self, GREETING, …)`, the source's bare `SayTo player
GREETING`) names the bases that carry the script (SCRI): Broken Steel's
Lepelletier has 11 such lines, Point Lookout's Brain 13, and 10 New Vegas
speakers (hostages, Forlorn Hope's injured troopers) 18. Honest Hearts' Happy Trails guards say
GREETING when the player sneaks up on them, but none of their 5,367
GREETING lines names them (907 stay possible once their base, voice and
factions are settled), so their property stays empty and they stay
silent where New Vegas plays a generic greeting.
- **In a package's script** (#513) the speaker is every actor listing the
  package (`Sayers`): The Pitt's John-John, 4 lines over his
  brother's body, and North Vegas's Mrs. Hostetler.
- **In a mod's own script** the speaker's lines may be the game's. They are
  copied too, in the game's order: Goodies for Fallout 3 has a script of
  Mister Burke's that the game lacks, with 27 game lines and none of its
  own. A copy the game build already made keeps its id and is dropped as
  unchanged: 43 of YUP's 48.

**Topics and scenes bound before their quest runs.** CG03 stage 40's
error was `TES4Walk_0002D4C5` on the ambush package `CG04Security02Ambush`,
bound to `FNV_CG04_Scene6` (SCEN 02D6F888 under CG04): the
[walk-up before its quest](#walk-up-before-quest) case, now left unfilled.
Script properties naming another quest's Custom topics show the same
mechanism: 56 topics log `<nullptr form>` in a burst about 100 lines after
every save load in run 9 (fresh save; run 8 with an older save logged the
same set, so the save is not the cause). Each is in the plugin, unique, with
the same fields, group and branch as topics that bind, and the same ids
resolve once their quest runs: `FNV_CG04Interrogation` is null 2,057 times,
then the Overseer says it by name after CG04 starts. Not every property
recovers, though: some lines were lost until scripts
[looked their topics up](#topic-lookup).

## <a id="script-casts"></a>DLC scripts that did not compile (fixed 2026-11-04, not yet played)

Every build until 2026-11-04 compiled all but 16 DLC scripts: 11 in Dead
Money, 1 in Honest Hearts and 4 in Lonesome Road. Caprica, then FO4's own
compiler, rejected them, so they did nothing in game. Each was a
converter gap:

| Scripts | Error | Fix |
|---|---|---|
| Dead Money's kitchen and back doors (3), Lonesome Road's wreckage door | `TES4_LastActivator` undefined | A message box's `MenuMode 1001` (`TES4_MessageBoxClosed`) activates for the last activator. That block converts after `events()` has decided whether to record it. `assemble.late_last_activator` now declares the variable and records it first in OnActivate when a later block reads it. |
| Dead Money's three companion radios | `GetBroadcastState` read as a property | `TES4Polyfill.Get/SetBroadcastState` ([broadcast state](fo4_radio.md#broadcast-state)). |
| Dead Money's casino switch, Lonesome Road's silo reveal code | a script type cast to `Actor` | A script attached to an NPC and an activator (`NVDLC01RouletteScript`) extends ObjectReference, and Papyrus casts no sibling type. On Fallout 4 a script-typed property becomes an Actor through ObjectReference (`target.script_as_actor`). The cast is at the call site because the property's script type is what lets other scripts read its variables (`KreoRef.EvaluatePackage()`). |
| Lonesome Road's auto-inject quest and radiation-heal trigger | a Potion cast to `Spell` | FNV casts an ingestible (`CastImmediateOnSelf` on a stimpak). On Fallout 4 the target equips it silently, which applies it, adding one when the actor has none (`commands._potion_cast`). |
| Dead Money's ghost people | `IsActorRefEssential` undefined | `Actor.IsEssential()` (`commands_falloutnv.is_essential`). |
| Dead Money's hologram worship trigger | `GetIsCreature` missing | It was left out of the Fallout 4 polyfill as unused. Now it is a Fallout 4 override: no ActorTypeNPC (HumanRace, GhoulRace) and no ActorTypeSuperMutant (FO3/FNV super mutants are NPCs) on the actor's race. |
| Lonesome Road's wreckage door | `DispelSpell` on a door | The script's bare `Dispel` dispels from the door, as in FNV. The subject is cast as other actor-only calls are (`_actor_subject`), so it compiles and, as in FNV, removes nothing. |
| Dead Money package `01002E23` | `bRand` undefined | Its OnChange declares `Short bRand` inside an `if`. `parser._hoist_block_vars` now hoists nested declarations in a fragment's statements too, not only in blocks. |
| Dead Money package `01012BDD` | `Self` (the package) passed as the speaker | Package fragments convert as TopicInfo fragments, and a bare `StartConversation` there spoke as `Self`. It now speaks as `akSpeakerRef`, the package's actor or the line's speaker (`commands.start_conversation`). Of the built fragments, only this one used it. |
| Dead Money's casino switch (second site) | a script type cast to `Actor` | `emit/dispatch.py` held a second copy of the script-type cast for command rows (`SetGhost`). It now uses `target.script_as_actor` too. |
| Honest Hearts' rain | a GlobalVariable passed as a Float | `MoveTo`'s offsets were copied from the source unconverted (`moveto player 0 0 NVDLC02zRain`). They now convert like every other argument (the global's `GetValue()`). |

## <a id="night-eye"></a>Night Eye, and actor values Fallout 4 lacks (built 2026-11-04, not yet played)

- **Night Eye.** FNV's Cateye and Dead Money's Ghost Sight set the player's
  `NightEye` to 1 as the effect starts and to 0 as it ends. Fallout 4 has
  no such value. Its `FortifyNightEye` (00046998) is a Peak Value Modifier
  with no image space modifier, and no vanilla spell uses it. On Fallout 4,
  a SetAV or ForceAV of `NightEye` becomes `TES4Polyfill.SetNightEye`
  (`commands._night_eye_call`). For the player it plays the Night Person
  perk's night vision the way vanilla's `PerkNightPersonEffectScript` does:
  `NightPersonperkImodOn` (001E5DC3), after 0.83 s popped to
  `NightPersonperkImod` (001D16EA), and on 0, `NightPersonperkImodOff`
  (001E5DC2). It reads them with `GetFormFromFile`, so no property is
  needed.
- **Other actor values.** On Fallout 4, an actor value that neither
  `Fallout4.esm` nor `FalloutHelpers.esl` has (`fallout4_actor_values`) is
  an inert read or a dropped write, with a note. Before, it was a
  `TES4AV_` property no build could fill, which failed on every use. In
  the converted scripts of 2026-11-04 that was `NightEye` (4 scripts,
  handled above) and `MeleeDamage` (2). The two `MeleeDamage` lines both
  upgrade Rex. FNV raises his `UnarmedDamage` by the same 5 on the next
  line, and Fallout 4 keeps that half; the melee half is the helper's
  `MeleeDamage` since [#900](fo4_combat_feel.md#melee-bonus).

## <a id="dialogue-gate"></a>Polls wait only while the dialogue menu is open (2026-11-12, after play; not yet played)

Every converted poll skips its pass while `TES4Polyfill.PlayerIsInDialogue()`
is true. The shared version asks the last speaker stamped in the player's
Variable05/06 whether `IsInDialogueWithPlayer()`. On Fallout 4 that stayed
true on Doc for about 22 s after his goodbye (Papyrus trace 2026-11-12: the
goodbye's end fragment at 494.5 s, the Goodsprings exterior loaded at
502.9 s, Doc's parked greet package cleared at 516.2 s). So `VGenericTimer`,
which sets VCG01 stage 200 (`GameHour` to 8) about 0.1 s after the talk in
FNV, ran at 516.7 s: the player stood outside at night for seconds, then it
turned day. Every poll waiting for a talk to end had the same delay.

The Fallout 4 override asks instead whether the player and the last line's
speaker are in the same scene: the DialogueMenu stays up 16-22 s after the
talk's scene ends, just as `IsInDialogueWithPlayer()` does. A goodbye line still
playing after the scene keeps the hold (`_IsSpeaking`), as before. A poll pass
asks this and the menu question together
([`TES4Polyfill.Busy`](../reference/fallout_script_timing.md#busy)).

A talk is two scenes about 0.1 s apart, and a poll asking between them used to
end the hold for the rest of the talk, about 1 talk in 4 (#48). The engine
knows it is changing scenes, and `F3NV.dll` 21 reads that
([between two scenes](../reference/fallout_script_timing.md#between-scenes)), so
the hold after a real goodbye is not a moment longer. Not yet played; the cases
are `zz_nv_quest_rules/01_talk_pause` and `zz_fo3_quest_rules/05_talk_pause`,
twelve talks each.

### <a id="gate-speaker"></a>The gate's speaker is one write (2026-11-18, story cases on the test laptop)

The speaker was stamped as two halves of its FormID on the player
(Variable05/06, as a Skyrim actor value float cannot hold 32 bits), written by
two calls in `LineBegan`. The dozens of converted polls each call the gate
every 0.5 s, so one read a half-written stamp (new high half, old low half),
found no form, and cleared both halves: the trace shows `dialogue gate|cleared|None`
at every greeting (Amata's at 47.5 s, Mrs. Palmer's at 54.1 s). The gate then
never held. In FO3's CG02 the cake speech (stage 15, `CG02SCRIPT` GameMode)
waits for the player's talk with Mrs. Palmer; on FO4 it ran in the middle of
it (Andy and Amata's `CG02CakeSpeech` lines at 54–60 s), and her Choices menu
never filled (no `making list` in CleanroomDialogue.log).

On Fallout 4 the stamp (`_StampTalker`, split out of `LineBegan`) is now
`F3NV_State.Talker`, one object variable; `PlayerIsInDialogue` reads it, and
`TalkOver` forgets it only when no newer line's speaker has replaced it. The
Skyrim side keeps the two halves. Measured: with it, Mrs. Palmer's case passes
(menu, `Yes, ma'am.`, stage 20), and the gate holds through Butch's talk.

### <a id="line-stops-its-quest"></a>A line that stops its own quest (2026-12-28)

A line of another quest than its scene's tests that quest running
(`Conversations._running`). A line with several responses and a result script
is split into parts, and the test was on every part, though a later part takes
none of the line's own conditions. Butch Overhaul's hire line (01005E89) runs
`StopQuest DMButchOverhaul` as it begins, as in FO3: its second part could
then not play, so the talk hung with the menu open, the end script never ran,
the player got no perk and Butch stayed behind (laptop run). FO3 and FNV test
a line's conditions only as it is picked. Only the first part tests the quest
now. Lines that stop their own quest as they begin, with several responses, in
the exports: Fallout 3 6 (hiring Butch, Charon and Clover: 0007FBFD, 0002FEE0,
0007FBFE, 000370C4, 00096E5F, 00096E60), Butch Overhaul 3, the Unofficial
Fallout 3 Patch 2, New Vegas and every DLC 0.

### <a id="greeting-waits"></a>A greeting waits for another actor's talk (2026-11-18, story cases on the test laptop)

Every converted conversation shares one Speaker alias, alias 0 of the quest
that builds the shared steps (`Hub.home`), which `StartConversation` force
fills. A line with several responses and a result script is split into parts
([conversation](#greeting-scene)); the part after the first starts a new scene
when the first ends. Before that scene's line plays, another NPC's greeting
could fill the alias: Mrs. Palmer's force greet took it between the parts of
Amata's birthday greeting (000319BD) and said Amata's second line; Stanley
did the same to Butch's (00030A1E), setting CG02 stage 30 from Butch's
result script, and Butch's Choices menu then listed nothing (its answers test
`GetIsID` Butch). In FO3/FNV a greeting cannot start while the player is in
another conversation.

`F3NV_Greeting` now calls `TES4Polyfill.SpeakerFree` first: while the actor
in the Speaker alias is another actor still talking (the gate's speaker while
the gate holds, or in a playing scene of that quest other than the greeting
scene) it waits, up to 60 s, then drops the greeting (a force greet is not
marked spoken, so its package greets again). Trace: `greeting|<speaker>|waits
for|<holder>`, `gave up`. The holder's own `GetCurrentScene()` alone missed
Butch: he is not in the part's scene until its action starts.

A force greet also waits for its own actor's scene. Dad's
`CG02DadTellPlayerTimeToGo` (GetStage CG02 >= 36) greeted while he was in
`CG02_Scene5`, his "Thanks. I'll send him right down." to Jonas on the
intercom: the greeting scene took him, `Scene5` ended with no line, and its
result (stage 38) never ran. The silent greeting line of a quest with force
greets now also needs "the player activated it, or the speaker is in no scene"
(`IsInScene` 0, an OR-group of its own), so a force greet waits until its
actor's scene ends, as FO3/FNV's waits for its conversation. A player's
activation still interrupts, as before.

The story cases' `talk` step waits for any open dialogue menu to close before
it activates the NPC: an activation sent through the console while Amata's
greeting played made the engine talk with Stanley, and Amata's Choices menu
never filled. A player's E goes to the open menu instead.

### <a id="is-talking"></a>`IsTalking` is the actor's voice, not a talk with the player

FO3 and FNV's `IsTalking` (FalloutNV.exe 0x5a1150, `HighProcess::IsTalking`
0x8f6fc0) is 1 while the actor is the speaker of a conversation, or while its
voice plays, whoever hears it. The command row was `IsInDialogueWithPlayer()`,
so a person speaking on their own counted as silent (#935). Fallout 4's own
`Actor.IsTalking` (0xc5d0a0) reads the actor's voice timer. On the test laptop
it read 0 for the player and for people who had not spoken (19 runs), and it
rose with each traced line. `TES4Polyfill.IsTalking` asks that, or whether the
actor is the gate's speaker, which also covers the pauses of a talk.

It matters most where a script says a topic's "say once" lines one after the
other, each time `IsTalking` is 0: `Lucky38UpgradeSecuritronsSCRIPT`, the
Securitron upgrade of Mr. House's and Yes Man's routes. With the old row every
pass asked for a line; once they had run out, each ask waited 2.25 s for a line
that never started, and a pass that long counts as 0.1 s, so the scene's 20 s
timer needed minutes.

Lines that ask it: FalloutNV 17, Fallout 3 4, Dead Money, Lonesome Road and The
Pitt 1 each, YUP 30, the Unofficial Fallout 3 Patch 2, Master Build 26. The play
case is `zz_nv_quest_rules/05_securitron_upgrade`.

### <a id="talking-already"></a>A script starts no talk for an actor already talking (2026-11-29, after play; not yet played)

FNV play, 2026-11-29: the player activated Doc while the psych test had
not yet started, and his leave-house speech (001057E8, the note,
stimpaks and caps) played alongside the test. The trace:
- 283.5 s: the activation; the greeting opens `FNV_Greetings_Scene1` at
  284.21 s. Its line 0010558F begins at 284.61 s, and only then does its
  begin script set `VCG01.bBeganTest`.
- 284.38 s: the couch script's 2 s timer, still seeing `bBeganTest` 0,
  sets `bGiveTest` and calls `StartConversation`, which queues
  `FNV_Greetings_Scene0` with Doc.
- 293.89 s: `Scene0` plays once the test's first scenes end. Its first
  passing greeting is now the leave speech, as the opener is Say Once and
  said.

FO3/FNV start no conversation for an actor already talking. The Polyfill
splits the old call in two:
- `OpenConversation` always opens the talk. The activation greeting
  (`F3NV_Greeting`) and a talking activator use it, and so does a line's
  result script (`TopicInfo`), where a line starts its speaker's next talk
  as it ends (Simon's 001598B4 and Pacer's 001598AF goodbyes, the same
  speaker).
- `StartConversation`, from any other script, does nothing while
  `InConversation`: the scene the last opening started for that speaker
  still plays, the speaker is in a playing scene of that quest, or it is the
  dialogue gate's speaker and the talk goes on. Trace:
  `scene|<scene>|<speaker>|<listener>|already talking`.

FNV and FO3 have 114 and 7 such calls outside lines (11 FNV calls are in
lines). They change only when made while the speaker talks.

The 40 s wait before Doc started the test is most likely the
[trigger loop](fo4_spikes.md#spike-3-trigger) (suspected, not yet played).

### <a id="psych-test-no-choices"></a>Fixed in the harness: Doc's psych test showed no choices (story runs 2026-11-18)

**Cause: the case, not the game.** FO4 lists a talk's choices only while
the player faces the speaker (found in play, 2026-11-18). Seated on the
couch, the player faces the couch's way, and Doc sits off to the side. By
hand the test plays through once the camera turns 30 to 45 degrees left to
take Doc in. The case now does that with `look` (the player's eye turned to
Doc's middle) after the menu opens.

Wrong theory, kept so it isn't tried again: the AI-driven `walk` leaving a
pending `PathToReference`. Two runs passed with that changed (a `moveto` to
the couch, then a `moveto` in place after the path), but only because the
camera happened to end up facing Doc. The measurements below are all true
of a player looking away; only the conclusion they pointed to was wrong.

The story case `vcg01_psych_test` sits the player on Doc's couch, and Doc
starts the test from `VCG01DocMitchellCouchTriggerSCRIPT`'s
`DocMitchellREF.StartConversation Player`, converted to
`TES4Polyfill.StartConversation(TES4Talk_GREETING, Doc)`. This fails in four
runs: both sexes, from the checkpoint and from a new game. What was measured:
- The greeting scene plays Doc's first part of 0010558F ("...say the first
  thing that comes to mind"). Its end starts `FNV_Shared_Scene3748`: the
  second part ("Dog."), then phase 2, the Choices menu (six options).
- The dialogue menu opens as the greeting begins (`menu ready` in
  `CleanroomDialogue.log`), but the game never calls the movie's
  `ShowButtonHelp`. So `making list` never comes, and no option is listed.
  The kept game still had Scene3748 playing, with Doc and the player both
  in dialogue (`IsInDialogueWithPlayer`) and both seated (`GetSitting` 3).
- The answers' only condition is GetIsID Doc Mitchell, so they would pass.
- With the player standing, the same `StartConversation` (through `cgf`,
  after setting `TES4QVar_VCG01_bGiveTest`) opened no dialogue menu at all
  in 60 s.
- Every talk that listed its choices in these runs began with an
  activation or a force greet package. Doc's is the only one started by
  Papyrus alone. Mrs. Palmer's greeting has the same split structure
  (greeting scene, then a TSCE to a part-2 scene with a Choices phase), and
  it lists its choices in the second the phase starts.

The psych test worked in the 2026-11-12 play. Not yet found: what changed
since then. `StartConversation` is the same as at HEAD, and the menu DLL's
option listing is the same as F3NV.dll's before it moved to Cleanroom UI.
The worktree's uncommitted dialogue changes (`say_topics.py`, `records.py`,
`conversation.py`: walk-up scenes, phase end conditions) are not yet ruled
out. Also seen: Doc started the test 85 s after the player sat (FNV: 2 s
after Doc reaches his chair); the second run took under 40 s.

Measured in a kept game on the night of 2026-11-18:
- `FNV_Greetings_Scene0` (the talk `StartConversation` starts) and
  `FNV_Shared_Scene3748` both belong to `FNV_Greetings`. Its Speaker alias
  holds Doc (`sqv`), so the handoff between the scenes is sound.
- Scene3748's phase 1, Doc's second part ("Dog."), ends in 0.77 s. The part
  is said: its INFO's end fragment runs as phase 2 starts. It is short
  because the part has no voice file.
- Phase 2 starts (traced `phase 2 start`) and stays playing, but
  `ShowButtonHelp` never comes.
- The Choices topic holds all six options ("Cat." ... "Dinner.") with no
  conditions, beside an empty NPC topic. Doc's and the player's sit state
  are both 3.
- The scene's shape matches vanilla's `PaulVendorScene`: one NPC actor, no
  player actor, and the Player Dialogue action on that actor. So the player
  is not missing from the scene.
- Ruled out by reading the commits since 2026-11-12: the dialogue gate
  (`PlayerIsInDialogue`, only read by scripts) and the sit-down count
  (`IsCurrentFurnitureRef` from state 2, which only starts the test
  sooner). The Cleanroom movie also lists only on `ShowButtonHelp`, as
  ours did before the move.
- Standing the player up (`player.moveto player`) closed the menu, and the
  scene kept playing. Stopping the quest and activating Doc opened his
  exit greeting, not the test, so it did not settle whether activation
  would list the test's choices.
- Seating the player with a real E press on the couch (not the console)
  fails the same way: seated (`GetSitting` ≥ 2), the dialogue menu opens,
  and its list stays empty for 60 s. So how the player sits is ruled out.
- With `CleanroomDialogue.ini` `[Log] iLevel=3`, the log shows the movie's
  debug `menu ready`, but no `making list`, no `menu shown`, and no line
  from the DLL's options native. The movie logs at debug level, so this
  proves the engine never called `ShowButtonHelp`; it isn't a lost log.
- The pinned Cleanroom DLL (`0a94b32`) installs the same engine hooks as
  F3NV.dll's `dialogue.cpp` did: the Player Dialogue `Run` slot, the
  player, NPC and response call sites, the wheel cameras and the player
  line skip. The bodies of `Run` and `Leave` are the same. The one new
  hook, `TintButton`, records each button's look and passes the call on. So
  the move to Cleanroom UI does not explain it.


### <a id="cg02-targets-unhit"></a>CG02's BB gun targets: the test aimed beside the disc (2026-12-29)

In every story run from 2026-11-18 to 2026-12-29 the three targets
(`CG02Target`, `CG02TargetSCRIPT`) counted 0 hits, from 94 to 900 units
([#800](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/800)). The build is
right: the invisible wall in front of the range lets shots through, as its
[layer](#marker-layer) says. Fallout 3's own `cg02targetpractice01.nif` gives the target one
convex shape, the round disc at the top corner of the figure: y 29 to 56,
z 42 to 68, in an object of y -2 to 55, z -50 to 67. Our mesh has the same.
`shoot` aimed at the middle of the bounds across (y 26) and at five heights,
so every shot passed 3 units or more beside the disc. The case now aims at the
disc (`at 0.3,0.79,0.9`), and passes: two hits on each in 5, 6 and 10 shots
from 317, 349 and 417 units.

The radroach after them (stage 55) dies from the same gun, on the third hit.

## <a id="goodbye-ends-talk"></a>A Goodbye line ends the talk (2026-11-12, after play; not yet played)

The dialogue gate fixes above shortened the gate but not the hold. In the
2026-11-12 play, Doc's goodbye (INFO 001057E7) ended its scene at 496.9 s,
and its end fragment restarted `VGenericTimer` at 497.0 s. The quest's script
bound then, but its first pass (VCG01 stage 200, VCG02 stage 5) ran only at
512.0 s. That came just after Doc's talk ended at 511.6 s (his parked greet
package cleared, a package burst). Fallout 4 does not finish a quest start
while the talk runs, and the talk outlived its scene by about 15 s.

Fallout4.exe 1.11.240:
- A scene's end calls the end-the-talk function 0xBB0720 (MenuTopicManager
  0x30E6E50; calls at 0x637693 and 0x637A06) for a scene flagged Has Player
  Dialogue. The function does nothing while the player's own current scene is
  another scene. Our answer and goodbye scenes hold only the NPC.
- A line flagged End Running Scene (every converted Goodbye) skips the talk's
  other exit, the one begun as a line nears its end (0xC7C0CA, 0x4FF08A).
- Otherwise the speaker's update ends the talk with
  `0xBB0720(manager, speaker, player's current scene, true)` (0xC7CB1B), once
  the speaker's process requests an exit. Without one it waits on the
  dialogue timer: `fAIInDialogueModewithPlayerTimer` is 30 s in Fallout4.esm,
  set as a talk starts and as each line starts (0xC5A0D5, 0xC7C22E).

So every FNV Goodbye line of a Topic (DialogType 0, 6,405 in FalloutNV.esm;
1,044 of them had no fragment and now get one) begins its End fragment with
`F3NV_Talk.EndTalk(akSpeakerRef)` (`script_convert/goodbye_talk.py`). On the
game's next frame F3NV.dll (`talk.cpp`) makes the speaker update's own call,
when the talk still runs with that speaker. It leaves the talk up when the
player is in another scene that still plays (one the result script started).
F3NV.log names each outcome: `goodbye of <speaker>: talk ended | talk left up |
no talk runs`.

**A greet right after a goodbye keeps the menu up (story run 2026-11-18).**
Jonas's CG02 answer (INFO 00063A97, Goodbye) ended its scene at 133.15 s;
`EndTalk` found `no talk runs`. Dad's force greet (CG02 stage 42) began at
133.70 s. `CleanroomDialogue.log` logs no close between the two: the open
dialogue menu went straight on to Dad's greeting and his two choices. In
Fallout 3 the menu closes, then Dad's talk opens. Play is unaffected; the
case `cg02_jonas` no longer waits for the menu to close.

## <a id="furniture-seated"></a>On furniture means seated (2026-11-12, after play; not yet played)

`IsCurrentFurnitureRef` read `GetFurnitureReference()` alone. Fallout 4 names
the furniture as soon as the actor picks it, while it walks there (sit state
1) and plays the sit-down (2). FNV's `VCG01DocMitchellChairTriggerSCRIPT`
starts its 2.5 s timer when Doc is on his chair, then the couch script's
2.0 s, then the psych test's greeting. Started early, the test sometimes
opened with Doc standing; he sat at the next break between stages (played
2026-11-12, varying run to run). The Fallout 4 override needs sit state 3 or
4 too. Of the 7 converted uses, Big Sal's and Nero's already test
`GetSitState() == 3`; the others are Doc's chair (2), the couch (player and
Doc) and Vault 11's extermination chair (player).

**Sitting down counts (2026-11-12, after play; not yet played).** Waiting
for state 3 made Doc's pause before the psych test longer than FNV's. FNV
names the furniture as its package picks it, before the sit
(`FurnitureProcess` 0x917A70, `TryUseFurniture` 0x92A9B0 in the decomp), and
`IsCurrentFurnitureRef` (0x59DF40) reads only that. The chair script's 2.5 s
is its own allowance for the sit-down ("We assume he is in the chair after x
amount of time"). Our chain waited for the sit-down to end, then ran the
2.5 s, then the couch's 2.0 s. In both Papyrus traces of 2026-11-12, Doc
entered the chair trigger 13.8 s and 14.4 s before the test's greeting
(trace 18:49: 220.0 → 233.8 s; 20:35: 262.7 → 277.1 s), and his
`weaponSheathe` came 9.2 to 9.3 s before it. FNV needs about 4.5 s from the
trigger. The override now counts from sit state 2 (playing the sit-down,
FO4 CK wiki `GetSitState`). State 1, still walking there, still does not
count. Ruled out by the same traces: the scripts' timers count real seconds,
no dialogue ran between stage 80 and the greeting, and no package fragment
of Doc's ran in that span.

## <a id="before"></a>Before the pipeline: build and research

In order. **Built** marks what is done.

1. **Stable FormIDs.** **Built 2026-10-10** ([FormIDs](fo4_spikes.md#formids)):
   - FNV's own ids for one-to-one records;
   - hashed ids for generated ones;
   - FalloutNV.esm's source ids reserved first, as the Skyrim pipeline
     does, so the hashed window (0x180000 to 0xF00000) is the one the
     pipeline will use.
2. **Record coverage census.** **Built 2026-10-10** ([census](#census)).
3. **Exterior navmesh across cells.** **Built 2026-10-10** ([exterior navmesh](#exterior-navmesh)). The spike converted one interior
   cell's navmesh. Exteriors need FNV's authored edge links (NVEX) carried
   into FO4's NVNM, and NAVI entries for every navmesh. The parsing is
   in `navm_falloutnv.py`, and FO4's edge-link and NAVI layout is written
   from xEdit's definitions.
4. **Persistent references and the worldspace layout.** **Built** with the
   whole map ([worldspaces](#worldspaces), [whole map](#whole-map)). FO4's persistent
   cell, cell blocks and sub-blocks at full size, and which references
   must stay persistent (quest aliases, doors, map markers, enable
   parents).
5. **Map markers, locations, encounter zones.** **Built 2026-10-12** ([locations](#locations)); WastelandNV's map art built 2026-10-24, not played ([world map](#world-map)).
   - FO4 quests and aliases lean on LCTN records; FNV has none.
   - Design location records from FNV's map markers, encounter zones
     (ECZN) and interior ownership.
   - Also the worldspace map: the CK `-MapMaker` switch, or FNV's map art.
6. **Regions, climate, weather, water.** **Built:** FNV's climate and weathers ([weathers](#weathers)), region
   weathers ([region weather](#region-weather)), water heights ([water](#water-heights)).
7. **Performance without precombines.** The region holds the 118 cap ([measured](#region-measured)); the denser areas wait for the whole map. Measure frame rate in the densest
   FNV areas once they exist (Freeside, the Strip, Novac), before deciding
   whether the precombine/previs stage is needed for the first release.
   FNV's world is sparser than the Commonwealth.
8. **LOD.** **Built:** terrain LOD 2026-10-24 ([terrain LOD](#terrain-lod)), object LOD 2026-10-31 ([object LOD](#object-lod)). Planned as: terrain through xLODGen (FO4 supported) or our own terrain LOD
   generator with an FO4 BTR writer; object LOD from FNV's own LOD meshes
   ([fnv-to-fo4](research/fo4_target.md#fnv-to-fo4) renamed them).
9. **NPCs in general.** **Built from 2026-10-12** ([npcs](#npcs)). Real FNV NPCs, not stand-ins:
   - FO4 races and head parts, with the face fit from spike 2;
   - packages, factions, inventories;
   - LVLC → LVLN;
   - creatures through the replacement table.

## <a id="atomic-adds"></a>Cross-script increments (built 2026-10-13, played 2026-10-21)

`set Q.v to Q.v + 1` on another script's variable read and wrote it in one
step: FO3/FNV run scripts one at a time. Papyrus runs each event on its own
thread, and reading a property and writing it back are two calls into the
owner. So two geckos dying together both read 1 and both wrote 2.
VFreeformGoodsprings then counted 2 of the 3 second-well geckos, and 1 of
the third well's 2, and the gecko hunt stalled.

`script_convert/atomic_adds.py` fixes this. A pre-pass finds every
increment whose owner (a quest's script, or a scripted reference's base
script) declares the variable: 322 sites on 57 variables. The owner then
gets `TES4Add_<v>(by)`, which also keeps the variable's mirror global in
step. Each caller's write becomes a call to it, which Papyrus runs one at a
time per object.

A DLC or mod adding to a master's variable calls the master's function too, when a master adds to that
variable itself, so that its script has the function (#982, 2027-01-01, not built). Before, only owners in
the plugin's own SCPT were known. Over the exports this changed 121 scripts of the Unofficial Fallout 3
Patch, 224 of YUP and 32 of Goodies, most of them copies of the master's lines that now read as the
master's do.

<a id="dialogue-trace"></a>**Dialogue steps in the trace (built 2026-11-05, played 2026-11-05: its traces diagnosed Dawes, [below](#talked-to-pc)).**
Meyers started his greeting again 10 s after a talk the player closed with a
Goodbye option. The log showed his lines' begin and end and the greeting
scene's start, but no scene end, no phase, and not the option the player
chose, so it could not show what replayed the greeting. Three trace points
now cover a talk:
- `line`: a converted line's begin and end also give the speaker's current
  scene (`Actor.GetCurrentScene`) and `talking` (`IsInDialogueWithPlayer`).
  A line FNV flags Goodbye (INFO DATA 0x01, `trace_points.goodbye`) ends as
  `end goodbye`.
- `choice`: each line the build writes with no converted script, namely the
  player's menu prompts, their pads, `[Leave]` and the silent Tab exit line,
  carries the shared `F3NV_TraceTopicInfo` (OnBegin:
  `TES4Polyfill.TraceTopicInfo`). It logs the FO4 INFO, its speaker and the
  speaker's scene. The INFO is FO4's FormID; the ledger names it.
- `scenestep`: each dialogue scene (`R.pack_scen`, every scene
  `Conversations` builds) carries the shared `F3NV_TraceScene`: begin, end,
  and each phase's start and completion (`TES4Polyfill.TraceScene`). The
  fragments sit in vanilla's layout (`vmad.scene_fragments`, checked against
  Fallout4.esm's `SF_JoeQuestScene_00123714`: phase index from 0, its
  function `Fragment_Phase_NN_Begin` or `_End` counting from 1). The script
  has 48 phases' fragments; the largest built dialogue scene has 42.
Every fragment checks the trace switch first, so with tracing off each costs
one call.

<a id="no-packages"></a>**NPCs with no packages stay put (built 2026-11-09, not played).**
The Tops cashier (`vCashierTheTops`, NPC_ 00144F32) stood downstairs
instead of in her raised booth (ACHR 00144F33, z 8448). FNV gives her no
package (AIPackageCount 0), and no script or line names her. Every other
casino cashier has an explicit stay package: Gomorrah's uses
`StayAtInitialLocationUntilActivated`, Primm's `DefaultTravelToEditorLocation`.
We wrote her no PKID and no default package list, so FO4 chose her behavior.
- An FNV NPC whose package source (its own, or its template's with Use AI
  Packages) lists none now runs Fallout4.esm's `DefaultStayAtEditorLocation`
  (0x3641). The build counts them.
- An NPC whose listed packages all fail to convert keeps an empty list.
  Those packages are already counted as left out.

<a id="package-fallback"></a>**An actor with no valid package keeps its last one (D56, 2026-12-13, built that day, not played).**
FNV's pick returns the running package when no listed one is valid
(`packagelist.cpp:158`). FO4's picker (0xc57a20) asks the Default Package
List first and returns the running package only when that fails too. The
list's last entry, `DefaultMasterPackage` (0x42A1C), has no condition, so it
always won: an NPC between two scheduled packages stopped what it was doing
and stood idle.
- An actor whose own packages can all be invalid (`always_valid` false for
  each) now gets its own DPLT: FO4's `DefaultMasterPackageList` with that
  last entry as a copy that needs `GetIsCurrentPackage == 0` for every one
  of the actor's packages (`package_fallback.py`).
- So with one of its own packages running the list fails and FO4's own
  "keep the running one" does the rest. With none running (at load, or after
  a script or scene package ends) the copy is valid and the actor falls back
  as before. A plain empty list would leave a fresh actor with no package at
  all, and would keep an ended script package running.
- Counts (actors with their own package list): FNV 783 NPCs and 138
  creatures, FO3 85 and 27; most packages on one, 48 (Zeta).
- Every template actor taking AI Packages takes the Def Pack List slot too
  (`npcs.def_packs`), so the list follows the packages; until then it
  followed Traits.

<a id="package-holds"></a>**What holds a package (D56, 2026-12-13, built that day, played 2026-12-14).**
Read in FO4's re-pick, 0xcf6620, against FNV's `CheckforNewPackage`.
- *Must Complete (0x4)* works as in FNV and was already copied.
- *Must Reach Location (0x2)* does nothing in FO4: the test is still there
  (0xcf6b40-0xcf6b97), but both its outcomes go on to the same re-pick
  (0xcf6948). In FNV the package is held until the actor arrives. A copy
  that travels ends when it arrives, so Must Complete says the same: a
  package with the flag, no duration and a Travel copy now gets it
  (`held_on_the_way`). FNV 197 packages (167 Travels, 28 Guards, 2
  Ambushes), FO3 133. With a duration Must Complete would hold until the
  window ends, past the arrival, so those stay without it, as do Sandbox,
  Sleep and the like, which never end.
- *Continue If PC Near (0x200)* works as in FNV (0xcf69ba-0xcf69fd), though
  no Fallout4.esm package sets it: a different pick is put back while the
  player is in the actor's cell. Now copied: FNV 364, FO3 89. As in FNV each
  refused switch starts the kept package over; whether that shows on an NPC
  sandboxing next to the player is untested. Even a forced EvaluatePackage
  is refused; only [ResetAI](#reset-ai) gets an actor out, which the first
  play of this build showed on Sunny Smiles.
- *A set hour with duration 0* means that hour alone in FNV
  (`IsHourInRange`). FO4's test (0x75e770) wants start <= hour < start +
  duration and never passes, so the package never ran. `minutes()` writes
  60: FNV 12 packages, FO3 34 (`MS09MidnightMeeting`...), Anchorage and
  Zeta 1 each.

<a id="reset-ai"></a>**ResetAI drops the running package first (#135, 2026-12-14, not built).**
Sunny Smiles stayed at the well after the first geckos. Her sneak package
(0010A217) has Continue If PC Near, so with the player beside her every other
pick is put back. New Vegas does the same, and its script says so:
`VCG02GeckoDeathSCRIPT` calls `SunnyREF.ResetAI ; She tends to get stuck in
the sneak to the well package otherwise`.
- We wrote ResetAI as a plain `EvaluatePackage()`, which the near rule
  refuses. It did no harm until the flag was copied: in 13 runs from 12-05 to
  12-13 she moved on 0.6-1.9 s after the package ended, most without a pulse of
  `EvaluateNearby`. So the pulse #8 removed was not what moved her.
- In FO3/FNV both commands are one routine with a reset flag (FO3 0x7d8cd0).
  FO4's `EvaluatePackage(abResetAI)` (0xc695d0) has the same shape: with the
  flag it clears the current package (0xcf16d0) before it picks, so there is
  nothing to put back. Fallout 4's own scripts pass True 23 times.
- `TES4Polyfill.ResetAI` calls it. The reset also ends a talk with the player
  (0xc745d0), and 114 of FNV's calls are in a goodbye line, so during such a
  talk it evaluates plainly and resets once the talk is over.
- **A package that resets its own actor as it begins (#729, played on the test
  laptop 2026-12-30).** With
  the Viva New Vegas list, Dennis Crocker and Liza O'Malley at the Strip embassy
  started their seat packages some 1,250 times each in 3 minutes, and never
  without the list: YUP gives both an OnBegin of `resetai`.
  - *FO3/FNV.* A reset a script asks for only sets a mark on the actor, and the
    evaluation that acts on it clears the mark at its end (FO3 0x7d8cd0). The
    begin script runs inside that evaluation, so the mark it sets is wiped: one
    restart, not a chain of them. FO4's routine is the same (0xc695d0), but a
    Papyrus fragment runs after it, so each start asked for the next.
  - *Ours.* In a package's OnBegin, ResetAI on the actor itself is written as
    `TES4Polyfill.EvaluatePackage`, which keeps the package it is on. Three
    packages of both games, all DLC and the built mods do it: YUP's two and
    `Lucky38SecuritronToLinkedRef`. Crocker and Liza now start their seats once
    each in the same 3 minutes.
- Calls: FNV 382, DeadMoney 92, OldWorldBlues 88, HonestHearts 55, LonesomeRoad
  29, BrokenSteel 12, FO3 10, Anchorage 4, PointLookout 4, Zeta 1, ThePitt 0.

<a id="end-idle-hold"></a>**A package waiting for its end idle (#135, 2026-12-14, not built).**
Dad closed the playpen gate (`CG01DadCloseGate`) and never went on to the door.
When a Must Complete package with an end idle finishes, both engines mark the
actor as waiting for that idle (FO4 0xd0a110, high process +0x4a4) and refuse
every timed pick while the mark is set (0xd3a200).
- FNV clears the mark when the idle stops (`highprocess.cpp:729, 762`). FO4
  clears it only at process setup, on load and in a forced evaluation
  (0xd39880), never when the idle ends. Vanilla never meets this: two
  Fallout4.esm packages have an end idle and neither is Must Complete.
- The 5-second pulse #8 removed was such a forced evaluation, which hid it
  from 12-09 to 12-13.
- Now the package's OnEnd fragment ends with `TES4Polyfill.EndIdleOver`: it
  waits the idle's length (its KF, times its loops) and, if the actor is alive
  and still on that package, evaluates it (`package_end_idles.py`).
- It covers packages that are Must Complete, or Must Reach Location and so
  [held](#package-holds), with no duration. One with a duration is held by the
  clock in FNV too, and an idle that loops forever never lets go there either.
- Counts, as packages that get the line and how many of those already had an
  OnEnd fragment: FO3 12 (10), Zeta 8 (7), Anchorage 3 (3), BrokenSteel 1 (0),
  FNV 5 (4), HonestHearts 2 (0), the other DLC none. A script hotfix reaches
  those with a fragment; the other 7 need a plugin build, which attaches one.

<a id="greet-once"></a>**Force greets talk once per run (built 2026-11-09, not played).**
Benny grabbed the player three more times after his Tops talk ended. Meyers,
Dawes and others did the same. FNV's `VBennyTopsWander` (001190B2), a Dialogue
package aimed at the player, stays valid from VMQTops stage 10 on. FO4's
ForceGreet copy is picked again as soon as its talk ends.
- **FNV (FalloutNV.exe decomp, `fnv_decomp/src/fallout/ai`).** A finished
  package stays the actor's current package, parked on its done step.
  - Picking the same package again does nothing:
    `LowProcess::SelectNextPackage` returns at once when the pick is the
    current package (`lowprocess.cpp:1834`).
  - The step index resets, which restarts the package, only when a
    different package becomes current (`actorpackage.cpp:309-323`).
  - Once per day (0x400) and a schedule window also restart it.
  - Of FNV's 293 player Dialogue packages, 144 sit in an actor's own list,
    82 are script packages and 95 have no conditions at all.
- **Built (`spike/greet_once.py`).**
  - Each ForceGreet copy gets a number: its object id, the low 24 bits of
    its FormID (12 in a light plugin). The FormID is hashed from the FO3/FNV
    package, so the number never changes on a rebuild, whatever order the
    packages are made in, and two plugins' greets almost never share one
    (it matters only on the same actor). It used to be the copy's place in
    the build's list, so a change to that order (lines making the packages
    they test, 2026-11-25) moved 7 numbers, and every plugin counted from 1
    in the one shared actor value. Under 2^24 it is exact as a float.
  - The talk opening (`F3NV_Greeting`) sets the speaker's helper actor value
    `DialogueDone` (FalloutHelpers.esl 0x826) to the object id of its
    current package when `FNV_DialogueGreets` holds it (`ObjectId`: low 24
    bits, 12 when the slot is FE). It skips a script package, which
    `F3NV_ScriptPackages.Talked` still ends.
  - The ForceGreet copy needs `DialogueDone` != its number.
  - A parked copy (`FNV_<package>Done`: HoldPosition near self, the same
    schedule and conditions, DialogueDone == the number) follows it in the
    actor's list.
  - The parked copy's OnChange (`F3NV_DialogueDone`) clears the mark when
    another package takes over, which is FNV's restart.
  - A line testing `GetIsCurrentPackage` of a numbered ForceGreet also
    passes in its parked copy (`conditions.parked_too`, built 2026-12-01,
    not played): FNV's package is still current on its done step, ours has
    moved to the copy. A test that it is current ORs in the copy; one that
    it is not ANDs it in, unless it sits in an OR group. Butch's sweetroll
    line `00030A1E` needs `CG02ButchFindPlayer` current; `F3NV_Greeting`
    sets `DialogueDone` as the talk opens, so Butch was on the copy before
    the line was picked and said something else. 38 FO3 lines test a
    Dialogue package as current (none as not current); FalloutNV.esm's lines
    test none. The parked copies reach the lines' form map as
    `(conditions.PARKED, FNV package)`.
- **Not covered:** Once per day (21 packages) restarts only when another
  package takes over, not each day.

<a id="talked-to-pc"></a>**First-meeting greetings (built 2026-11-05, not played).**
Dawes (NCRCF, `NCRCFGuardDialogPackage`) walked up and greeted the player
again 0.4 s after every talk, from a fresh save too. His Dialogue package
runs while `VFreeformNCRCF.MetDawes` is 0, and only his first-meeting lines
(`000D6F48`/`49`, `GetTalkedToPC == 0`) set it; the trigger script that
also does is on no FNV object. The trace showed his first talk opening on
his later greeting (`000D6F4B`), with both first-meeting lines ahead of it
in both greeting topics and every other condition passing. Every FO4 talk
opens with the silent line `F3NV_Greeting`, which is itself a line to the
player, so Fallout 4's talked-to flag is already set when the FNV greeting
is chosen: none of the 54 FNV GREETING lines testing `GetTalkedToPC == 0`
appeared in four sessions' logs. Now:
- `GetTalkedToPC` converts to `GetValue` of the helper actor value
  `TalkedToPC` (`FalloutHelpers.esl` 0x822) on the same actor
  (`say_topics.HELPER_AV_TESTS`, which since f3nv-0.10 also holds the crime
  and disposition tests).
- Every FNV GREETING line's begin fragment calls `TES4Polyfill.Greeted`,
  which sets it on the speaker (`script_convert/talked_to_pc.py`), after the
  engine chose the line, as FNV counts talks, not barks.
- Not covered: the 6 converted script lines reading `GetTalkedToPC`
  ([script markers](script_markers.md#native-read-follow-ups)).

<a id="master-mirrors"></a>**A mod's copy of a master's script keeps the master's mirrors (built 2026-11-11, not played).**
Benny repeated his greeting, and objective 10 of `VMQTops` never showed as done.
YUP ships its own `FALLOUTNV_BennySCRIPT.pex`, which overrides the base game's.
Each plugin's conversion picked its quest-variable mirrors (`TES4QVar_`) and objective mirrors
(`TES4ObjDone_`, `TES4ObjShown_`) from its own conditions only. YUP's lines don't test those
objectives, so YUP's copy called `SetObjectiveCompleted(10, 1)` without the mirror `SetValue`s.
The base game's lines read those mirrors, so they never changed. One session's log had 1,069 warnings that
the properties a VMAD binds were missing from the overriding script: 844 `TES4QVar_`, 156 `TES4ObjShown_` and 69 `TES4ObjDone_`.
On Fallout 4 a plugin with masters now picks both kinds of mirror from its masters' INFO, PACK, QUST
and SCPT records plus its own (`script_convert/pipeline.py:_mirrors`, `context_setup.chain_records`).
The masters' builds own those globals. An overriding script's properties bind through the master's VMAD.
Not checked: whether a mod's own new script that sets a master's mirror gets that global bound in the mod's VMAD.

<a id="objective-readers"></a>**Objectives only a message button or terminal tests (fixed in code 2026-12-31, not
built).** The scripts set an objective's mirror only when an INFO, PACK or QUST condition tested it. One that only
a button or a terminal option tests read 0 for the whole game. FalloutNV.esm's Vault 34 autodoc never offered
"Take the diagnostic scanning unit" (`VMS35` 15 displayed) nor the Fort's howitzer "Replace the firing mechanism"
(`VMS32` 20 displayed), and the six ranger radios (`VMS52` 11 to 16) kept offering new codes. Over 40 exports 16
of 25 such tests on buttons and 10 of 26 on terminals had no other reader. `CONDITION_SIGS`
(`record_convert/base/objectives_falloutnv.py`) now names every record type whose conditions the build converts.

The masters' MESG records count the same way (2026-12-05, not played). Old World Blues overrides
`VCG04ActivatorScript` to remove its own traits, and its copy shows FalloutNV's `VCG04Message`. The button-box
plan (`build_message_plan`) read only the plugin's own MESGs. So OWB's copy rendered `GetButtonPressed` as `-1`,
"Finished - Travel Onward" never stopped VCG04, and the FNV story run failed leaving Goodsprings. A census over the
FO3/FNV DLC exports found 21 such sites in 7 plugins: trap disarm and rearm boxes (Dead Money, Honest Hearts,
Point Lookout), the schematics workbenches (Anchorage, Zeta), Broken Steel's artillery switch and `MQAPanelScript`
vial choice, and OWB's chemistry set and VCG04.

<a id="master-delays"></a>**A mod's copy of a master's quest script keeps the master's quest delay (2026-11-15, played).**
No flash of light outside Doc Mitchell's house, and Sunny greeted with "Everything all right?" and never gave the quest.
YUP ships its own `FALLOUTNV_VGenericTimerSCRIPT.pex` but does not override the `VGenericTimer` quest.
The poll delay was read from the plugin's own QUST records only, so YUP's copy fell back to 5 s instead of
the master's 0.1 s. Doc's goodbye event (`SetStage VCG01 200`, `SetStage VCG02 5`) then ran 15 s late, after the
door trigger had already run `StopQuest VCG02`. The trace showed the goodbye at 371.3 s and the event at 386.2 s.
`quest_script_delays` now reads the same master chain as the mirrors (`pipeline._master_chain`),
and a quest's last record wins. That changed 50 scripts in YUP and 1 in JSawyer Ultimate; no other plugin changed.
`TracePass` writes a pass state only when it changes; tracing is on from game start while the Trace mod is enabled ([trace](#trace)), so a traced run sees every change.

<a id="fallout-detection"></a>**A small add-on counts as FO3/FNV by its masters (2026-11-30, f3nv-0.23, not played).**
`export_is_fallout` looked only in the plugin's own export for a record type
only FO3/FNV write (NAVM, TERM, MSTT, IDLM, PWAT, CCRD, REPU). 15 of the 39
FO3/FNV exports have none, among them the four preorder packs, JSawyer,
Better Brotherhood and Agua Fria, so they skipped the mirrors, the masters'
quest delays, the result scripts run as a line begins, and the shared
animation states. It now looks in the masters' exports too. Converting all 15
both ways changed 28 scripts, in Better Brotherhood (22), JSawyer (4) and Agua
Fria (2): their master mirrors are set, result scripts run at `Begin`, and
JSawyer's `VCGTutorialSCRIPT` polls each 1 s, not 5. The other 12 are
unchanged. `tools/release` had a copy of the test, now the same function.
`register_fallout_source` (the Skyrim importer) still reads the plugin's own
records only.

## <a id="trace"></a>Session trace (built 2026-10-13)

Quest bugs in the opening chain showed in game only as "she stands there".
Examples: a line said twice, kills counted once, geckos already dead in an
old save. Each needed a play-through and console checks to narrow down. The
converted scripts now trace what they do, and a reader turns a session's
Papyrus log into a timeline.

- **Switch (since 2026-11-04).** The empty light plugin `F3NV_Trace.esl`
  (no records, no masters, so no load-order slot), in the MO2 mod
  `F3NV - Trace`: tracing is on while it is enabled
  (`Game.IsPluginInstalled`). Write it with
  `fo4_import.helpers_plugin --trace-switch --out <path>`. While it is
  off, each trace point costs one call and builds no text.
  - *Why not the console.* It was `TES4Trace`, a global in
    FalloutHelpers.esl (0xA01), set with `set TES4Trace to 1`. Typed at the
    main menu, the command froze the game for 1 min 25 s, longer as the
    plugin grew. No script runs then, so the console's own lookup is the
    likely cost (not measured further). A save also keeps a global's value,
    so tracing stayed on in every later session of that save, and a value
    set at the main menu gave way to the loaded save's. The global is kept,
    unread, so no form a save names goes missing.
- **Positions (built 2026-11-29, not played).** Every `nearby` line
  (`TraceNearby`) ends with the actor's position and its distance to its
  combat target (-1 with none) and to the player (`TracePlace`), after a
  `center` line for the reference it searched around. The helper quest
  `F3NV_CombatTrace` (FalloutHelpers.esl 0x904, start-game) writes the
  `nearby` lines around the player every 2 s while the player is in combat
  (`TraceCombat`), so a fight no script starts (Sunny's well geckos) shows
  where everyone stood. A save made before this build starts the new quest as
  it loads ([start-game quests](#new-quest-old-save)).
- **Trace points** (`script_convert/trace_points.py`, TES4Polyfill
  `Trace*`):
  - every converted SetStage: the quest, the stage asked, whether it was
    set, and the stage it ends at;
  - every atomic add: owner, variable, new value;
  - every mirror global write;
  - each converted line's begin and end: speaker and FNV INFO, the
    speaker's current scene and whether it is in dialogue with the player,
    and `end goodbye` on an FNV Goodbye line ([dialogue trace](#dialogue-trace));
  - each menu choice and dialogue scene step ([dialogue trace](#dialogue-trace));
  - each `SayWhenFree`: asked, started, not started, or dropped as a
    duplicate;
  - each package fragment: actor, fragment, current package;
  - each scripted OnDeath: who died, and the killer;
  - each scripted trigger's OnTriggerEnter: who entered, and how many
    references it holds; and its cell attaching: the count and the player's
    distance, then again 3 s later. Added 2026-10-31 for Ringo's gas-station
    trigger, whose box holds the door's arrival point (156 door arrivals in
    FalloutNV.esm land inside a scripted box, 773 in Fallout4.esm). It never
    fired, and the log could not tell whether Fallout 4 sends
    OnTriggerEnter to a player who arrives inside.
- **Reader.** `tools/validate/fo4_trace.py` prints the timeline, filtered
  with `--grep` and `--kind`. It flags:
  - a stage not set, or one that goes back;
  - a Say that never started or was dropped;
  - a line begun twice within 30 s;
  - a counter that skips or goes back.

  It also counts the [random chats](#chat-stages) that began, that got
  through their first line and that went on past it.

## <a id="build-stamp"></a>Who builds, and the build stamp (2026-10-31)

Parallel sessions share one checkout, one build folder (`temp/profile_data`),
one MO2 mod folder and one CPU. On 2026-10-31 two whole-map builds ran at
once (30 min instead of 17), a stopped build looked finished to a session
waiting on it, and a MenuMode fix needed the scripts converted again by
hand.

- **Only the main session starts a game build.** Sub-sessions and agents edit
  and run their targeted tests. Then they tell the main session "ready", with
  anything the build must do. The main session starts one build with
  everyone's work and tells them when it ends. DLC packs, GRA and preflight
  run after it, each writing only its own folder.
- **One heavy job at a time.** `fo4_import.pipeline.run` takes the machine's
  heavy-job lock ([performance.md](../commentary/performance.md#one-heavy-job-at-a-time))
  before any work, so a second build queues instead of sharing the CPU.
- **The build converts its scripts.** With `--scripts`, it runs
  `script_convert.pipeline` into that folder first (about 22 s, counted as
  the `script conversion` stage). The compile goes by each script's text, so
  only the scripts that changed recompile.
- **The stamp.** `<plugin>.build.json` sits in the build records beside
  the plugin ([build files](#build-files); `build_steps.write_stamp`). It
  records:
  - `status`: `running`, `finished` or `failed`;
  - when the build started and ended, and its command;
  - `release`: the release that built it (`fo4_import.base.release`: an
    `f3nv-` tag, from the `VERSION` file a release download carries, else
    `git describe`; [release identity](fo4_plan_release.md#release-identity)).
    The install check names it; it never decides whether a plugin needs a
    build ([one truth](fo4_plugin_layout.md#one-truth));
  - the commit it started from, and the files that then differed from it;
  - once it ends, each stage's seconds and peak memory, every count, and the
    resource profile ([memory per stage](fo4_build_resources.md#stage-memory));
    until then, or when it failed, the last finished build's stages under
    `last stages`, so a round still knows what it holds;
  - `light opt-in`: whether the plugin was built with `--light`, which locks
    its type ([light builds](#light-builds)).

  Check it before building on a plugin, preflighting it or deploying it: only
  `finished` is a whole build.

### <a id="outfit-test-mod"></a>The outfit test mod (2026-11-29)

A change to the worn-outfit code (`fo4_import/nif/outfit.py`) changes meshes
only, so it is tried without rebuilding any plugin. `tools.nif.outfit_test_mod`
reads each built `F3NV - *` mod's export folder from its build stamp, makes
that mod's third-person worn outfits again with the current code, and writes
them as loose files into one MO2 mod, `F3NV - Outfit Test`. Loose files win
over every BA2, so the test mod overrides all the built mods at once.
`--profiles` ticks it at the top of those MO2 profiles (close MO2 first;
it rewrites `modlist.txt` on exit). `--only <text>` limits it to meshes whose
path holds that text. Untick the test mod once a real build carries the
change, or its stale meshes keep winning.

With `--cbbe` it instead writes the women's outfits and race skins fitted to
CBBE, a patch over a finished build ([CBBE patch](fo4_bodies_cbbe.md#cbbe-patch)).

## <a id="formid-ledger"></a>FormID ledger (built 2026-10-17)

Generated FormIDs are hashed from authored keys (`derive_formid`), and a
collision goes to whichever key asks first. So a build that adds content
could move an existing record's id, and some keys counted copies in build
order ([audit](fo4_tool_audit.md#formids)). Simulated with the real writer,
growing today's 11,302 hashed ids tenfold moved 34–70 of them.

- **The ledger** (`fo4_import/base/ledger.py`) is `<plugin stem>.formids.tsv`
  in the build records beside the plugin ([build files](#build-files)).
  Each build reads it first: a key it holds keeps its id,
  and its ids are reserved so no new key can take one. A key it lacks is
  hashed as before and added. The file is sorted text, one line per id.
- **Stable numbers** (a quest's alias ids, Say Once marker stages) are kept
  in the same file (kind `n`).
- **Replacing a key keeps its id.** A call site moving to an authored key
  passes the key it replaces as `legacy`: with no ledger entry yet, the id is
  the old key's hash, so the build that switches keys moves nothing.
- **The writer.** `LedgerWriter` (in `ledger.py`, not `writer.py`) is the
  plugin writer that keeps a ledger. It stays out of `writer.py` because the
  face-fit cache's code tag covers `writer.py` (through `spike/records.py`):
  a ledger change there reran all 165 of the region's face fits.
- **Keys that counted copies now name them** (`CellBuilder.new_id(owner,
  key)`; a key given twice raises, since two records would share an id):
  - a copy of a line: the FNV line, its part and where it sits (the quest
    and conversation step, or the quest's topic);
  - a menu option and its padding: the step, the topic, the prompt and the
    line's quest;
  - a menu's five topics (four player topics, then the NPC's): the step and
    the topic's slot;
  - the greeting scene, when force-greet topics join it: labelled
    `greeting` instead of its list of lines, which grows with content.
- **Kept numbers.** A Say Once line's marker stage is its hash moved up
  past the stages already given or kept. An objective target's alias id is
  no longer kept: it is the first target alias plus the target's place among
  the quest's authored targets ([F4](fo4_tool_audit.md#formids-fixed)).
- **Saved before the plugin.** The ledger is written just before the
  plugin, so no written plugin holds an id its ledger lacks.

### <a id="machine-ledger"></a>The machine's ledger copy (built 2026-12-07)

The ledger in the build records is the only copy, so anything that replaces
the output folder replaces it too: a folder swapped for another build's, a
deploy copying another folder's records over it, a deleted mod folder, or an
app output path set to a new folder. The next build then starts an empty
ledger, and every key whose id was a collision rehash (or kept from a
`legacy` key) gets its plain hash instead.

- **What happened.** FalloutNV.esm's preflight baseline (2026-11-15,
  `F3NV - Fallout New Vegas`) against the 2026-12-07 build: 426 EditorIDs
  moved and about 19,000 records removed, mostly INFO lines. The 2026-11-23
  app build into a new `F3NV - Fallout New Vegas Test` folder began an
  empty ledger, and that folder later replaced the main one (its
  `builds.jsonl` begins 2026-11-23). Of the 426 moved records, 404 had a
  rehash of their own key (probe 1–3) on 11-15 and the plain hash (probe 0)
  now. Every build here since 2026-11-23 has the new ids. Builds since then
  moved nothing: 12-05 against 12-07, 0 of 498,351 records moved, and all 16
  plugins' ledgers have 0 changed values. A DLC ledger losing a key the
  master now holds is [shadowing](fo4_plugin_layout.md#dlc-shadowed-ids),
  not a loss.
- **The copy.** `build_ledger` (`fo4_import/base/ledger.py`) keeps a copy of
  every plugin's ledger in the app's config folder (`%APPDATA%\F3NV\ledgers\
  <stem>.formids.tsv`, `MACHINE_DIR`), which no mod folder operation touches.
  A build first gives its ledger the keys it lacks from the copy, unless that
  value is already given (an id anywhere in the ledger, a number at its
  site), then saves the result to both places. Because every build first
  takes what the copy holds, the copy grows with each build and is never
  older than the folder's ledger.
- <a id="machine-ledger-shared"></a>**Two plugins of one name share a copy.**
  New Vegas's `Goodies.esp` and Fallout 3's `Goodies.esm` both save
  `Goodies.formids.tsv` there, so each takes the other's keys and rewrites the
  file. The keys do no harm: of 6,913 in both ledgers none has two values, and
  a key a plugin never asks for makes no record. But the copy was a recorded
  input, so the round of 2026-12-29 ended with `Goodies.esp` stale again and
  stopped before the land bakes, and building it once more would only have
  made the other stale. `build_plan` no longer counts the copy: it only gives
  back what a lost folder ledger held, and a lost folder has no record either.
- **Plugin type.** A light plugin's copy (it holds `FNV 1:1` ids) is not
  taken by a full build, and a full plugin's copy is not taken by a light
  build. A confirmed type switch drops the ids after adoption, as before.
- **Counted** as `FormIDs kept from the machine ledger`: 0 on a normal
  build, the number of keys recovered after a folder was replaced.
- Tests keep their copies in `tmp_path` (`tests/conftest.py`).

### <a id="light-builds"></a>Light builds (built 2026-11-12)

The design and its evidence are in
[research/fo4_light_plugins.md](research/fo4_light_plugins.md#scheme). In code:

- **`--light`** (`fo4_import.pipeline.run`) builds the plugin light;
  `pipeline/light_choice.py` decides from the stamp's `light opt-in` (else a
  ledger holding `FNV 1:1` ids means light). A first build takes what is
  asked. A built plugin keeps its type: asking the other stops with the count
  of FormIDs that move, unless `--switch-plugin-type` confirms it, which drops
  the ledger's ids so every own record gets one of the new type.
- **Refusals.** A light plugin built before but missing its ledger, or with
  own ids its ledger lacks (compacted in xEdit), stops the build; so does a
  full build of a plugin made light outside the converter.
- **Ids.** `LedgerWriter.make_light()` replaces `reserve_source_ids`. Every
  own record is keyed: generated ones as before, 1:1 ones at site `FNV 1:1`
  by their source object id (`one_to_one`, through `SourceIds.key`). The hash
  is `derive_formid`'s, into 0x001–0xFFF, rehashed with the same salts and no
  probe cap; a build needing a 4,096th id raises `LightFull` before anything
  is written. HEDR's next id is the highest own id plus one.
- **Light masters** (ESL flag in the header, any extension) are read through
  their ledgers (`source_ids.key_light`), in full builds too: a record the
  ledger lacks is not in the master, so `fnv_id` copies it as for any record
  a master left out. A light master without its ledger stops the build.
- **At write** (`light_choice.finish_flag`): a full build with no own record
  is flagged light (no id moves); a light build whose own cell carries
  precombine or previs data (XCRI, XPRI, PCMB, VISI, RVIS) stops, since those
  files are named by FormID & 0xFFFFFF. The build counts which it wrote
  (`plugin written ...`).
- **Full builds are unchanged:** same window, same hash, same
  `FORMID_SCHEME_VERSION` (`tests/test_fo4_light_plugins.py` compares a full
  LedgerWriter with the plain writer).
- **A master's id wins** over the plugin's own kept one
  ([shadowed ids](fo4_plugin_layout.md#dlc-shadowed-ids)).
- **What still counts.** `FormIDs from a counted key` in a build's counts is
  how many generated records still take a count-based key.

## <a id="worldspaces"></a>Several worldspaces, and builds without the test cell (built 2026-10-17)

`--world` takes any number of worldspaces (`all`: every one with grid
cells). The first keeps `--region`/`--around`; the others, and the first
with `--whole`, are built whole. Each worldspace gets its own WRLD group,
persistent cell, root location and map-region locations.
- **Doors.** A door's teleport now leads to its partner wherever the build
  placed it: interior, exterior, or another built worldspace. Before, an
  exterior door paired with another exterior door lost its teleport
  (14 WastelandNV doors: the Hoover Dam ladders, FortMainCampGate,
  VHDLegateCampGate, vCCFortGate and NVCCBarge).
- **Doors leading out of the build** are counted. With `--no-test-cell` an
  interior door whose partner is not built keeps no teleport, and QASmoke,
  its stand-in doors and the test chest are left out. Without the switch,
  region builds keep them as before.
- **Interiors.** Every interior a built worldspace's doors reach is built.
  A WastelandNV-only build leaves out 109 of FNV's 388 interiors (44,498
  references) and the Strip, Lucky 38 and Freeside worldspaces; the whole
  build takes them in ([`--world reached`](#reached-worlds)).

## <a id="source-plugin"></a>The source plugin (built 2026-10-17)

Fields the export lacks (reference room and ownership data, static
collection parts, factions, weathers, regions, voice types, imagespace
modifiers, consumable and armor fields) were read from a fixed
FalloutNV.esm, so a Fallout 3 or DLC build would have read another game's
records for its FormIDs. A build now reads the plugin its export came from:
`base/source.py` resolves it through the source registry (Fallout3.esm to
Fallout 3's Data folder), and `build()` hands it to `install.use_source`,
which `install.source_esm()` reads (once a run). One build converts one
plugin, so the readers' run caches hold one plugin's records.

**Imported mods (2026-11-10).** A mod `fo3fnv_export --import-mod` brought in
exports to `export/<mod folder>` (one plugin) or
`export/<mod folder>/<plugin>` (several, its assets in the mod folder),
its plugin kept under `_source`. `source.plugin_name` names the plugin
from the registry, `source_plugin` finds the kept copy,
`source.record_dir` finds a master's export (`export/<plugin>`, else the
mod's), and `asset_dirs` layers a mod's shared asset folder behind its
records. Every name a build derives (quest and race EditorIDs, stale-file
lists) comes from `plugin_stem`, never the folder's name: for the game and
DLC exports they are the same, so nothing moves. `use_source` takes the
masters' files too, since a mod's plugin has no master beside it.

<a id="fnv-nif-header"></a>**A NIF header with bytes before its format
name.** Three Weapons of the New Millenia guns (AK47, FNC, FNCSIL) start
`GamebryoGamebryo File Format, Version 20.2.0.7`, and FNCSIL's material
names string 72 of a 72-string table (its table is an editor's keystroke
trail: `##r`, `##ri`, `##rio`...). FNV loads them; pyffi refuses them
(`Not a NIF file`, `string index too large`). Every FNV NIF and KF read
goes through `nif/fnv_file.read`, which starts at the last format name in
the header line and reads a string index past the table as an empty name.
It reads with our own reader (`nif/fnv_reader`), and with pyffi only a file
of another version or with a block ours could not read
([fnv_nif_reader](research/fnv_nif_reader.md#integration)).

<a id="fnv-nif-stray-weights"></a>**Bone weights of vertices that are not
there.** The Long 15's Stanton outfit was cut down after it was skinned: its
`Scene Root:85` shape has 110 vertices, and 3 bones still weight 83 more.
That ended the build (`list index out of range`, #594). FNV draws from the
skin's partitions, which name only the 110, so `fnv_reader` leaves such
weights out as it reads. 2 of the mod's 773 meshes have them.

## <a id="water-heights"></a>Water heights (built 2026-10-17)

The worldspace copied the Commonwealth's DNAM (default water 450) and every
exterior cell wrote XCLW FLT_MAX, which FO4 reads as "the worldspace's
default" (36,320 of Fallout4.esm's 36,865 exterior cells do the same). FNV's
WastelandNV defaults to −2300 and 412 cells set 2600 (Lake Mead, the
Colorado). So 134 cells dry in FNV fell under 450 and flooded, and 346 lost
their water. The worldspace now takes FNV's default land and water heights
(DNAM) and LOD water height (NAM4), and each cell its own XCLW. The region
had 2 cells losing water and none flooding.

## <a id="placeable-water"></a>Placeable water (built 2026-10-19, played 2026-10-21)

FNV places pools, springs and puddles as PWAT references: a flat mesh, and
the record's water type (DNAM). The export now writes DNAM (flags and water
type); before, PWAT was a bare static and every reference was skipped.
FO4 places water as an activator with a water type (ACTI WNAM) on a generic
tile the reference scales: 33 of Fallout4.esm's 45 use `Water\Water1024.nif`
and 4 `WaterCircle1024.nif`. The tile carries the water shader and a
convex volume on collision layer 11 (water), so swimming and wading come
with it. FNV's meshes are 512 squares, 512-wide strips (1×2 to 1×4), a
2048 square, a 512 circle and a bathtub (46×114).
`fo4_import/spike/placeable_water.py`:

- Each PWAT is a copy of the vanilla tile activator with FNV's EditorID and
  a water type. The circle is picked when the FNV mesh's triangles fill
  under 90% of its extent (a circle fills π/4).
- Each reference becomes tiles placed through the SCOL parts path: squares
  the width of the mesh's shorter side, in a row along the longer side. A
  1×4 strip is four tiles at scale 0.5, the 2048 square one tile at 2, and
  the bathtub three overlapping 46-unit tiles.
- The water type is a copy of the Fallout4.esm placeable water type nearest
  in shallow and deep color (FNV WATR DNAM bytes 40 and 44, FO4's 4 and 8),
  with FNV's own [colors and fog](#water-look).
  <a id="water-visual-data"></a>An older water type keeps its visual data
  in `DATA` instead (xEdit's FNV union; the fields before the colors are the
  same): FO3 has 11 such types (42 in `DNAM`), FNV 8 (70). The first whole
  FO3 build stopped on one (`KeyError: DNAM`); `placeable_water.visual_data`
  now reads either.
  The copy takes FNV's drinking effect: clean (`WaterFountainCleanDrinking`,
  no contact spell) for FNV's Purified water, else irradiated
  (`WaterRadiationDrinking`, `WaterRadiationHazard`). This is the same test
  the drinkable activators use. Nearly every vanilla type is lightly
  irradiated, so taking one as is would have made Goodsprings' spring
  radioactive.
- Part references now keep their source reference's persistence. Before,
  they were always temporary, and `Exterior.group` keeps only the persistent
  part of the persistent cell, so the region's 8 exterior water references
  (in WastelandNV's persistent cell) placed nothing. No SCOL reference in the
  region was affected (616 parts before and after).

Region: 4 water activators and their water types; 28 tiles from 13
references (blood 5, Goodsprings' clean water 20, dirty 1, toxic 2). Whole
game: 29 PWATs on 27 water types.

### <a id="water-spells"></a>Water spells (built 2026-11-30, not played)

`fo4_import/spike/water_spells.py`. FNV's water names one spell (WATR XNAM,
the actor effect). Drinking casts it, and the engine reads its radiation and
health magnitudes into the water type (`TESWaterForm::InitItem`), and standing
in the water costs those rads × `fWadeRadiationDamageMult` every second
(swimming: `fSwimRadiationDamageMult`; FalloutNV.esm and Fallout3.esm set
both to 0.1). FalloutNV.esm's water names six spells (Fallout3.esm the
same five irradiating ones):

| FNV spell | Rads | Health | Water types |
|---|---|---|---|
| `WaterHeal1Purified` | 0 | 2 for 5 s | 15 |
| `WaterHeal2Good` | 4 | 5 | 7 |
| `WaterHeal3Average` | 6 | 5 | 11 |
| `WaterHeal4Bad` | 10 | 5 | 31 |
| `WaterHeal5Terrible` | 20 | 5 | 8 |
| `WaterHeal1Rads500` | 500 | 2 for 5 s | 1 |

FO4's rads run 0 to 1000 as FNV's do, and its contact spell's magnitude is
rads a second (10 in the Commonwealth's water). Each FNV spell becomes a copy
of vanilla's clean or irradiated drinking spell with FNV's health and rads
and its Hardcore thirst (200, or 30 with the perk, on FNV's own tests; FO4's
drinking effect restored none), its other effects as a consumable's (only
Broken Steel's poisoned Tidal Basin has any, [#983](#effect-conditions)),
and a copy of `WaterRadiationHazard` at its
rads × the wading setting (Bad water 1 rad a second; the 10 written before
2026-12-04 was 10× FNV's, [D35](fo4_found_differences.md#d35)). FO4 has
one contact spell for wading and swimming; both settings are 0.1, so one
value serves. Placeable water and drinkable activators (sinks, toilets) use both.
Before, every irradiated water was `WaterRadiationDrinking` (3 rads, 15
health) and `WaterRadiationHazard` (10 rads a second).

Cells and worldspaces use them too ([cell water](#cell-water)).

### <a id="cell-water"></a>Cell and worldspace water (built 2026-11-30, not played)

Cells named no water and every worldspace the Commonwealth's
`ExtOceanWater` (10 rads a second). `PlaceableWater` (`of`, `interior`,
`world`) now writes FNV's own: XCWT on cells (after XLCN, as Fallout4.esm's
518 such cells), NAM2 and NAM3 on worldspaces (NAM3 from the source esm; a
worldspace naming none keeps the Commonwealth's).

- **Exterior cells:** FalloutNV 384, of which 360 clean, 19 at 20 rads, 3
  at 6 and 1 at 4 (1 names no spell); Fallout3 107, all but one 10 rads;
  Point Lookout 251.
- **Flooded interiors:** FalloutNV 50 and Fallout3 12 name a type. 34 and
  39 name none and take `DefaultWater` (0x18, 10 rads), FO4's own 0x18
  under FNV's colors.
- **Template:** outdoors, the nearest in color of the types vanilla's exterior
  cells (XCWT) and worldspaces (NAM2) name, on records of their own
  (`...Open`), so Lake Mead and the Colorado are `ExtLakeWater`. Over every
  placeable type Lake Mead came out `MassFusionWaterBlue`, a reactor pool.
  Pools and interiors keep the placeable types, and their ids and look.
- **Poor templates** (since 2026-12-24 only their waves, foam and
  reflections show; [colors and fog](#water-look) are the source's): the Potomac and `PotomacNRShallow` (FO3's rivers)
  are nearest `ExtMarshScumWater`; FO3's `CreekWater01` (4 cells)
  `ExtGlowingSeaWater01`; interior `NVCleanWater` (9 cells)
  `MassFusionWaterBlue`.
- **DLC:** a DLC names its master's water record through the ledger.
- **Not converted:** FNV's water sounds and flow.

### <a id="water-look"></a>Water colors and fog (built 2026-12-24, not played, issue #278)

`fo4_import/spike/water_look.py`. A water type was a vanilla one with only
FNV's spells, so its colors and clarity were the nearest vanilla type's: over
FalloutNV.esm's 78 types, 67 outdoors and 50 as pools were more than 20 (of
255) off in shallow or deep color. `with_own_look` now writes the source's
colors and fog into the template's `DNAM`. Reflections, refraction, waves,
foam, caustics and the rest stay the template's.

Both games' shaders do the same two things: fog what lies behind the surface
by the length of the look through the water, and turn the shallow color into
the deep one by the depth.

- **FO3/FNV** (`WATER000.pso` of the shader package, the depth written by
  `NOLIGHTWF.pso`): opacity = amount × (path − near) / (far − near) ×
  (depth / far − falloff start) / (falloff end − falloff start), each part
  held to 0-1; color = shallow to deep by depth / far.
- **FO4** (the water pixel shader of the 1.11.240 `Shaders011.fxp`), with
  a = 1 − path / Depth Amount and c = 1 − depth / Depth Amount: opacity =
  shallow alpha to deep alpha by (1 − smoothstep(a between the alpha
  ranges))^0.33; color = deep to shallow by smoothstep(c between the color
  ranges).

| FO4 `DNAM` | Offset | From FO3/FNV (offset) |
|---|---|---|
| Shallow, Deep, Reflection color | 0x04, 0x08, 0x60 | The same three (40, 44, 48), bytes as they are: FNV shows them, FO4 turns them linear by 2.2 and back |
| Depth Amount | 0x00 | start + 1.5 × (far − start); start is near (32), 0 when negative; far (36); at least 18, vanilla's smallest |
| Color shallow, deep range | 0x0C, 0x10 | 1 and 1 − far / Depth Amount |
| Shallow alpha | 0x14 | The opacity a negative near gives at the surface: amount × −near / (far − near) × (1 − falloff end (128)) |
| Deep alpha | 0x18 | Fog amount (132) |
| Alpha shallow, deep range | 0x1C, 0x20 | Where the fog starts and ends, as shares of the Depth Amount left |
| Underwater color | 0x24 | The shallow color, which FNV's underwater fog starts from |
| Underwater amount, near, far | 0x28, 0x2C, 0x30 | 1.0 (FNV's scene fog always fills by far, `sky.cpp`), near (144), far (148) |
| Silt amount | 0xBC | 0. FO4 tints the bottom seen through the water with its silt colors; FNV has none. Vanilla also has 0 |

The older source types ([`DATA`](#water-visual-data)) hold the same offsets.
Two vanilla types (`PurifiedWater`, `DN135_BeerWater`) end before the silt
fields and keep their length.

- **The curve.** FO4's fog rises early where FNV's is straight; 1.5 fog
  lengths keep it nearest. Mean distance from the authored opacity over the
  first 1.2 far: 0.365 before, 0.064 now (FalloutNV), 0.331 and 0.062
  (Fallout3). Worst is `CreekWater01`, 0.168: its falloff fades in over 84% of
  the fog, which FO4 has no field for. Water with a negative near and a short
  falloff (the Potomac) meets the shore at its opacity instead of fading in
  over the first few units.
- **Colors.** No type of the 11 source esms is off now. Before, shallow or deep
  color was more than 20 off (outdoors / pools) in 67 / 50 of FalloutNV's 78,
  44 / 28 of Fallout3's 53 and 47 / 30 of the 56 a Point Lookout build reads.
- **Beside vanilla's 42 types** (145 source types): Depth Amount 18-1500
  (vanilla 18-8192). Deep alpha is 1.0 in all vanilla types and lower in 69 of
  ours, which FNV made clear at any depth. Colors reach past vanilla's in a few
  authored cases: `ReflectingPoolWaterType` and `BathtubWater01` brighter, some
  interior waters' deep color darker (down to 3; vanilla's darkest is 10). The only type with no
  fog at all is Zeta's `testPhilSpaceWaterType`.
- **The Creation Kit's default colors** (teal 0,128,128 to 0,0,24) are written
  where the source has them: `DefaultWater`, which flooded interiors without a
  type take, and `d1PurifiedWater0r30h`, `d2GoodWater4r30h` and
  `d5TerribleWater20r4h`.
- **Unproven:** outdoors FO4 takes its base reflection from the worldspace
  water's deep color. How FO4 uses the underwater amount was not found in its
  shaders; 1.0 is inside vanilla's 0.85-1.0. FNV turns the underwater color
  from shallow to deep as the camera sinks; FO4 has one color.
- **FormIDs** do not move: the records, their sites and their keys (the source
  WATR's FormID) are the same ones.

## <a id="region-weather"></a>Region weather and sounds (built 2026-10-19, played 2026-10-21)

A region with a weather list overrides the climate in the cells that list
it: Goodsprings' `GSWeatherRegion` plays `NVWastelandGS` (FNV's thicker
fog there), and `NVBorderRegion` plays `NVWastelandBorders`. FO4 does the
same, through a REGN record and each exterior cell's region list (XCLR,
after XCLW; 9,264 of Fallout4.esm's cells carry one). The REGN layout is
FNV's: colour (RCLR), worldspace (WNAM), areas (RPLI edge falloff and RPLD
points, one pair per area), then an 8-byte RDAT (type, flags, priority)
before each data entry, with weather entries in RDWT (weather, chance,
global; 12 bytes each). `fo4_import/spike/regions.py`:

- A region FNV's built cells list (XCLR, 4,363 of FNV's 30,497 cells, read
  from FalloutNV.esm because the export has none) is written once, if it
  has a weather entry. It keeps FNV's colour, areas, flags and priority;
  its worldspace and weathers become the converted ones; a global the
  build lacks reads 0. Its other data (map name, sounds, objects, land,
  grass, imposters) is left out; map names are the locations' own.
- The record is on its own hashed FormID (site `FNV weather region`),
  apart from the emittance's daylight copy of the same FNV region: 6 FNV
  regions are both.
- Each weather is written once per build (`weathers.fnv_weather`), whether
  the climate or a region names it first.

Region: 2 weather regions, Goodsprings' on 27 of the 253 exterior cells and
the border on 21; 2 more weathers (4 in all). Whole game: 24 FNV regions
with a worldspace carry weather, 3 of their entries name a global.

**Sounds.** A sound entry (RDAT type 7) is FNV's RDSD: sound, weather flags
(pleasant, cloudy, rainy, snowy) and chance as a percentage × 10,000. FO4's
is RDSA: a sound descriptor, the same flags, and chance as a fraction
(0.01 to 1.0 in Fallout4.esm's 220 entries, median 0.05). The two engines roll
them differently (#1065): FNV and Fallout 3 roll a one-shot once a second at
chance / 20,000,000, and FO4 (`0xba1e60`) rolls chance × 0.5 every 501 ms, so
FNV's 200000 is 0.01. Ours divided by 1,000,000 before, 20 times too often. A
looping sound ignores its chance in both source games; FO4 takes 1.0 or more as
"always playing", so a looping one is written as exactly 1.0. The flags test the weather's class, which our weathers take from
FNV since [weather data](#weather-data); before, every converted weather was
pleasant, so the 8 FNV entries for other weathers never played. A region with weather or sounds is written. Its music (RDMO,
RDSI, RDSB) is left out; music comes from audio markers ([music](#music)). FNV's interior sound regions
(`AudioInt*`) have no worldspace and reach interiors through acoustic
spaces ([acoustic spaces](#acoustic-spaces)). The ledger site keeps its
first name (`FNV weather region`), so the regions built first keep their
FormIDs. Region: 8 regions, 6 of them with 67 sounds.

## <a id="vertex-alpha"></a>Vertex alpha on lit shapes (built 2026-10-19, played 2026-10-21)

Victor's shack (`NV_ShackVictor.NIF`) still showed rusty metal sticking out
after its material was split ([audit fixes](#audit-fixes)). Its triangles,
UVs, texture (DXT5, alpha kept) and alpha test (threshold 100) all match
FNV's. The one difference: the rusty-metal shape's vertex colours carry
junk alpha (as low as −3.3e38). FNV ignores it, because that shader has
`sf_vertex_alpha` off, but the converter clamped it into 605 of the shape's
1,173 vertices at 0. A lit shape's FO4 shader (`SHADER_FLAGS`) never sets
vertex alpha. Vanilla agrees: of 600 Architecture meshes, alpha-tested lit
shapes without the flag have vertex alpha 255 in 84 of 93 cases, and low
alpha goes with the flag (103 shapes). The skinned shaders have no switch for
it: Vertex_Colors alone lets the alpha in ([beards](fo4_spikes.md#beard-shapes)),
so the flag would not keep junk alpha out. A lit shape's vertex alpha is now
written as 1 (`convert_static.opaque`). Unlit shapes keep their vertex
alpha rules (FNV's baked soft shadows fade by it). Grass
(TallGrassShaderProperty) keeps FNV's vertex alpha too: a height ramp FO4's
grass needs to sit on slopes ([spike 4](fo4_spikes.md#spike-4-exterior)). Not yet confirmed in
game as the cause of the shack's strips.

## <a id="acoustic-spaces"></a>Acoustic spaces (built 2026-10-19, played 2026-10-21)

FNV gives an acoustic space (XCAS) to 373 interiors and 17,112 exterior cells.
FO4 gives one only to interiors (282 of Fallout4.esm's cells) and leaves the
outdoors to region sounds, so only an interior's XCAS converts.
`fo4_import/spike/acoustics.py`:

- FNV's ASPC has four loops by time of day, a walla sound, the region whose
  sounds play inside (RDAT; 112 of 113 name one) and an environment type
  (ANAM, an EAX preset). FO4's has one loop (SNAM), the region (RDAT), a
  reverb record (BNAM), the interior flag (XTRI) and weather attenuation
  (WNAM, 0 as 46 of 84 vanilla).
- A space takes FNV's loop, its region (`regions.py`; an interior region has
  no worldspace and is written without one), and its preset's own reverb
  ([below](#acoustic-reverb)).
- Built 2026-11-30, not played: a space with more than one loop (17 of 113)
  names a compound descriptor (CNAM 0x54651A43) whose parts are its loops,
  each a descriptor under `GetCurrentTime`. FNV's four loops start with the
  dawn, day, dusk and night of its default climate: 6, 8, 18 and 20. Three
  vanilla spaces name a compound, and vanilla conditions 43 looping
  descriptors on the hour (the outdoor beds). Whether a loop already playing
  re-checks its condition in an interior is the play test.
- Spaces and the cells' XCAS are read from FalloutNV.esm (the export has
  neither).

Region: 9 acoustic spaces on 27 interiors.

### <a id="space-boxes"></a>Spaces placed as boxes (2027-01-01, not built or played)

A room can have a sound and echo of its own: both games place an acoustic
space as a box ([#1022](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1022)).
Fallout3.esm places 216 (metro tunnels and utility rooms, the Dunwich
Building, the National Archives), FalloutNV.esm 49 (Hoover Dam's turbine
halls, HELIOS One, the Nellis hangars, Vaults 11, 19, 22 and 34). All but two
are indoors. They were skipped as a type without a converter.

Fallout4.esm places 1,020, 261 of them indoors, written `NAME XPRM DATA`, on
spaces with the fields ours have (loop, region, reverb, `XTRI` 1, `WNAM` 0).
So the box is the source's `XPRM` on the space the cells' converter makes
(`CellBuilder.ambience`). None of the 1,020 has room bounds, which 234 of the
two games' boxes do: `placement._room_bound` leaves them out, as on triggers.

### <a id="acoustic-reverb"></a>Reverb (built 2026-11-30, not played)

FNV's environment type is one of the 30 EAX/I3DL2 presets. FO4's REVB holds
the parameters such a preset sets, so each preset is written as a REVB of
its own numbers (`spike/reverbs.py`). Vanilla's
`IntNauticalRoomsSmallReverb` equals the EAX bathroom in every field, which
gives the units: decay in milliseconds, levels in whole dB (EAX has
hundredths), the reflection delay in 255 steps of 300 ms. The reverb class
(ANAM) is the vanilla reverb's nearest it, which the table named before.

### <a id="exterior-spaces"></a>Exterior acoustic spaces and incidental music (built 2026-11-30, not played)

`spike/exterior_spaces.py`. Outdoors FO4 plays region sounds, looping beds
among them (`AMBExtFoothillsBedA01LP` by day, `A02LP` by night, chance 1,
all weathers), so the cells of a worldspace sharing an FNV space list a
region with the space's loops at chance 1, each under its hours, and the
sounds of the region the space names. The beds use vanilla's `SOMStereo`
output model, heard all around.

A region's incidental music (RDSI) is a media set of type 3: a day sound and
a night sound played at random intervals (minimum and maximum seconds) where
no audio marker's music plays. Each becomes a region sound under its hours
(6 to 20, and the rest) at a chance of one over the mean interval, listed by
the cells no music zone reaches. FO4 rolls half the chance every 501 ms, so
one over the mean is right ([region sounds](#region-weather)). FNV plays these in both ears whatever
the sound's own flags say (`mediaset.cpp:756`; 8 of FalloutNV's lack the 2D
flag), and so do ours (`Sounds.around`).

### <a id="sounds-all-around"></a>Sounds heard all around (2026-12-31, not built or played)

An FNV sound is one of three kinds, by its SNDD flags
(`falloutaudio.cpp:395`, `bsaudiomanager_ob1_variant.cpp:1190`). FO4 keeps
the kind in the output model (SOPM), so `Sounds.playback` picks by it:

| FNV sound | FalloutNV | Fallout3 | FO4 output model |
|---|---|---|---|
| 2D (0x40): both ears, at any distance | 439 | 164 | `SOMStereo` |
| 2D Radius (0x800): both ears, fading with distance | 102 | 69 | the nearest `SOMStereoRad<distance>` |
| Neither: from its spot | the rest | the rest | the nearest `SOMMono<distance>` |

Before, all but the ambience beds took a `SOMMono` model
([#879](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/879)): a region's
wind came from one side. Of the 1,322 descriptors FalloutNV's installed build
writes, 196 change to `SOMStereo` and 61 to a `SOMStereoRad`, with no other
field and no FormID changed; of Fallout3's, 38 and 14 (before its older
records were read, [below](#sound-records)).

A sound one of these models plays keeps its recording's two channels
(`Sounds.stereo`, then `spike/stereo_files.py`); a sound from a spot, and
one recorded in one channel, goes through the voice step as before.

### <a id="sound-records"></a>What the engines read in a SOUN (2027-01-01, not built or played)

Both source engines apply a SOUN with the same code (New Vegas `0x0082d400`,
Fallout 3 `0x6bd420`). `Sounds` follows it since
[#1065](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1065):

- **Older records** keep the same data in SNDX instead of SNDD: 862 of Fallout
  3's 1,583 and 136 of FalloutNV's 3,190, none in the DLC. The export names the
  fields `SNDX.*`, which were not read, so these lost their loop and 2D flags,
  volume and reach. They are read under the SNDD names now.
- **Maximum distance** is the byte × 100, and 0 means 60 (6,000 units). The
  template's 2,000 or 800 stood in before.
- **Pitch** varies by plus or minus the percentage, only with flag 0x1. A
  percentage without the flag does nothing, whatever the GECK wiki says. Before,
  ours ignored both and every loop varied by the template's 5%.
- **Hours:** the start and stop bytes (24 hours in 256 steps) say when a sound
  may start, 0 and 255 both midnight, two alike all day (`0x00ae9b50`). 123
  sounds in FalloutNV, 19 in Fallout 3, 16 in Point Lookout, 13 in Honest
  Hearts, 4 in Anchorage, 2 each in Old World Blues and The Pitt: owls,
  crickets, birds, neon signs. They become
  `GetCurrentTime` conditions on the descriptor (`sounds.within`), before any the
  caller adds. Across midnight only the first test carries OR, so further
  conditions still apply to both halves.
- The sawed-off shotgun's shot for the player (`WPNShotgunSawedFire2D`) has the
  hours 09:34 to midnight in New Vegas itself, so it is silent from midnight to
  09:34 there, and here.

### <a id="random-sounds"></a>Sounds an object makes now and then (2027-01-01, not built or played)

In New Vegas trees creak, chain-link fences rattle, bulbs buzz and sinks drip: the
object's looping sound has SNDD flag 0x2 and a chance in RNAM
([#1067](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1067)). Once a second the game
rolls that percentage for every loaded reference with such a sound and, when the player
is within its reach, plays it (`0x005538e0`; `0x00553b60` reads the chance). 242 sounds
have it, none in Fallout 3. In FalloutNV 23,754 statics of 504 bases carry one (12,758
trees), 650 activators, 183 containers, 31 movable statics and 549 placed sounds; Old
World Blues has 1,758 statics, Honest Hearts 895.

Ours took each for a [looping sound](#looping-sounds): the static became a movable
static holding a one-shot, heard once as its area loaded. 59 more bases (2,315
references) became movable for `xxx_placeholder_silence.wav`.

Fallout 4's own way is a sound marker's `REPT`: the least and most seconds between
plays, and whether plays may overlap (42 vanilla markers: drips, creaks, rockfalls).
Its code (`0xBA4560` adds a marker when its cell attaches, `0xBA6F70` counts down each
frame):
- the first play waits a random time too, so nothing sounds at once as an area loads
  (`0x525060` gives a repeating marker no sound of its own);
- it starts the sound however far the player is. An ordinary marker starts only within
  1.1 times its sound's reach (`0x51AF80`), and vanilla places few repeating ones. Ours
  stand up to 820 to the 5 x 5 cells round the player (the pines at Jacobstown), which
  would be some 65 unheard sounds a second, so `F3NV.dll` (`sounds.cpp`, `OnRepeat`)
  keeps the same limit at the loop's one start (`0xBA70F3`). Without the DLL only the
  cost differs.

So `Sounds.marker` gives such a sound `REPT` from 1 to 200/chance - 1 seconds, whose
mean is the source's 100/chance, and `placed_sounds.sound_ref` stands a marker beside
each object, as for a terminal's hum. The object keeps its own type: the 563 bases are
statics again, with their distant meshes. Ids are only added (`FNV object sound`, keyed by
the reference).

A container's sound (CONT RNAM, which the export drops) had no Fallout 4 slot and was
never read: in FalloutNV 421 (most of them trash cans) have flies and 175 refrigerators hum, and get a
marker too. So do Dead Money's 16 vending machines; no Fallout 3 container has one.

## <a id="looping-sounds"></a>Looping sounds (built 2026-10-19, played 2026-10-21)

FNV's statics (STAT RNAM), movable statics (MSTT SNAM), lights (LIGH SNAM)
and doors (DOOR BNAM) can carry a looping sound. FO4 has the slot on
movable statics (SNAM), lights (SNAM, after FNAM) and doors (BNAM), not on
statics. A static with a loop is written as a movable static on the same
FormID with the loop, as vanilla's humming and whirring objects are. The
export drops STAT RNAM and MSTT SNAM, so `sounds.looping_sounds` reads them
from the source plugins. The light and door loops come from the export.

Region: 256 statics now movable statics with their loop, 13 movable
statics, 6 lights, 3 doors. Each loop plays at FNV's own volume and reach
([sounds](fo4_spikes.md#spike-4-sounds)); first play, they all took the
steam-pipe template's, and the casino's hums were far too loud.

Also fixed: two FNV sounds naming the same file queued the same converted
file twice, and the second copy failed on itself (`voice.convert`). Region
sounds were the first to share files.

<a id="source-first"></a>**Every other plugin read FalloutNV.esm's (#385, fixed 2026-12-26, not built or played).**
`install.use_source` names the plugin a build reads, FalloutNV.esm until then.
`cell.build` called it, but two tables are read before that and kept for the
whole run: `sounds.looping_sounds` (`scope_models`, by way of
`master_bases.takes`) and `imposters.imposters` (`exteriors`). So a build of
Fallout 3 or of any DLC had New Vegas's. `run.build_all` now names the source
before its first step.
- **Loops lost,** as bases with a loop of their own and the references placing
  them. New Vegas itself was right.

  | Plugin | Bases | References | What |
  |---|---|---|---|
  | Fallout3 | 7 | 243 | steam wisps, ceiling fans, consoles, sconce fires |
  | Anchorage | 7 | 322 | |
  | ThePitt | 7 | 271 | |
  | BrokenSteel | 8 | 409 | |
  | PointLookout | 9 | 284 | |
  | Zeta | 9 | 305 | |
  | DeadMoney | 12 | 76 | toxic clouds |
  | HonestHearts | 76 | 950 | trees |
  | OldWorldBlues | 95 | 2,049 | big pipes |
  | LonesomeRoad | 31 | 261 | |

- **Loops that were not theirs.** Fallout 3 and its DLC also gave 11 bases (about
  1,257 references: a sconce fire, stasis pods, industrial machines, office
  lights) a loop only New Vegas authors.
- **Record types change, ids do not.** A static with a loop is a movable static on
  the same FormID.
- **Imposters:** the DLC's lists were never seen, so the rules of
  [near imposters](#near-imposters) and [far imposters](#far-imposters) reached
  no DLC. The gate now also covers 7 references in Dead Money, 15 in Old World
  Blues and 12 in Lonesome Road, and 5 of Old World Blues' that copy something
  real are left out (`NVDLC03X8Decal01`, `NVDLC03X2Decal01`,
  `NVDLC03imposterCanyon01`, `NVDLC03imposterCanyon02`, `NVDLC03imposterCrystal`).
  Fallout 3 and its DLC list no imposter.

## <a id="remove-me"></a>RemoveMe on an item in an inventory (2026-11-04, after play)

FNV's `RemoveMe` takes the scripted item out of the inventory holding it (into
its optional container argument). The shared row made it `Delete()`, which
FO4 ignores for an item inside a container. FalloutNV.esm's ammo boxes
(`38SpecialAmmoAddScript` and the other `*AmmoAddScript` box scripts) give
the player their rounds and then `RemoveMe`. In play the .38 Special box
stayed in the inventory as "Item 2 in container playerRef" and paid 50 rounds
on each GameMode pass: 149 times in 3.7 minutes, with the item-added sound
and notification each time.

The Fallout 4 row is `TES4Polyfill.RemoveMe(Self, <container or None>)`:
`GetContainer().RemoveItem(Self, 1, True, target)` for an item in an
inventory, as vanilla's `PAFramePurchaseScript` removes itself; otherwise the
item moves into the target or is deleted. FNV and its DLC call `RemoveMe` in
about 100 script lines (FalloutNV.esm 92, Dead Money 5, Old World Blues 4,
Lonesome Road 2).

The same log showed the box's script running on `[None]` after the player
dropped it: a carried item's poll re-armed while its last holder was live
(`assemble._gate`), even once the item itself was gone. It now re-arms on
the holder only while `Self != None`, so a removed or deleted box's script
stops. Shipped by script hotfix (fo4_hotfix.md); not played.

## <a id="log-noise"></a>Papyrus log noise (2026-10-19)

Played 2026-10-19 with some stutter: Papyrus.0.log had 28,266 lines in five
and a half minutes, most of them errors with stack traces. Grouped by
message and first script frame:

| Errors | Script | Cause | Now |
|---|---|---|---|
| 3,825 | `Lucky38LightScript` (OnTimer, every 0.5 s per light) | FNV's IsAnimPlaying became `GetAnimationVariableBool("bAnimPlaying")`, a Skyrim-side graph variable; FO4's objects play NIF sequences (PlayGamebryoAnimation) with no graph, so every read errored and returned false | IsAnimPlaying is 0 on FO4 (`command_rows_fallout4`): the same value without the error. FO4 has no way to ask a NIF sequence, so a script waiting for one to end does not wait (35 FNV scripts use it; unchanged behavior) |
| 675 | `GenericScript` (OnTimer) | Addiction checks through effect-family keywords (`TES4FX_addict*`, `HasMagicEffectWithKeyword`); FNV effects become vanilla FO4 effects, which carry none, so the properties stay unfilled | Guarded on FO4: `(kw && ref.HasMagicEffectWithKeyword(kw))` |
| about 2,500 | quest timers: followers, the Primm deputy, Arcade, ED-E, VMQ01/05, Victor in the boulder | Calls on references and forms outside the region build (None) | Not changed: a region build lacks them; a whole-map build fills most |
| 210 | vanilla `DLC04_GZSetConsciousOnHit` | A Nuka-World script's properties on a vanilla reference | Not ours |

## <a id="radiation"></a>Radiation (built 2026-10-19, played 2026-10-21)

FNV gives a reference a radiation rate (XRAD, rads a second; 119 in
FalloutNV.esm) over its radius (XRDS). FO4 has no such field: it places
hazards (PHZD; 981 in Fallout4.esm, nearly all its generic
`RadiationHazard<Light|Strong|Deadly><256..2048>`). Their spells give 10, 30
and 60 rads a second (and heal a ghoul 1, 3 and 6).
`fo4_import/spike/radiation.py` places a hazard at the reference's position,
persistent and initially disabled as the reference is, whether or not the
reference's base converts.

Built 2026-11-30, not played: each of FNV's 59 (rate, radius) pairs is a
hazard of its own, a copy of `RadiationHazardLight256` with the pair's radius
(in feet, 256/12 units each), its taper at vanilla's share of it, and a copy
of `RadiationHazardLight` at FNV's rate (14 rates, 0.2 to 720 rads a second;
29 references at 1, 26 at 5, 15 at 10). Before, the three vanilla grades
played FNV's 1 rad a second at 10. Other plugins' XRAD references: FO3 508,
Point Lookout 87, Lonesome Road 56, Old World Blues 41, The Pitt 38, Broken
Steel 25, Anchorage 8, Zeta 4.

Region: 6 hazards. An explosion's radiation is a hazard too, with a
lifetime ([what an explosion leaves](#explosion-remains)).

<a id="radiation-level"></a>**`GetRadiationLevel` asks whether an actor stands in radiation
([#907](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/907), 2026-12-31, not built, not played).** FNV's function
is "the radiation level in the specified actor's current environment", in rads a second (GECK wiki; JIP LN's
`Actor::GetRadiationLevel` adds up the emitters in reach and the water). We read it as `GetValue Rads`, the rads
collected so far, in conditions, and as 0 in scripts. So the Atomic! perk's Strength and message stayed on from the
first rad until all were gone, and Willow never noticed radiation.

Fallout 4 keeps no such number, but every effect of its radiation hazards carries `DamageTypeRadiation` and of
irradiated water `WaterRads`, and ours are copies of them. A test that holds with radiation and not without it
becomes `HasMagicEffectKeyword` of either (`type_tests.translated`); in scripts `TES4Polyfill.GetRadiationLevel`
gives 1 or 0. How strong the radiation is cannot be told, and a radiation weapon's hit counts for its second or so.
Every use tests against 0 or 1: `GhoulRadHeal` in both games (heal 10 a second above 1, burn 100 rads above 0), Old
World Blues' `NVDLC03AtomicPerk` (3) and its two abilities, YUP's versions, and three mod scripts (Willow, two of
Master Build's).

## <a id="engine-checks"></a>Condition functions a script asks for ([#911](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/911), 2026-12-31, not built, not played)

In FO3 and FNV a condition function is also a script command. Fallout 4 kept many of them for conditions only, so
Papyrus has no call for them, and we wrote the whole test as `false`, a `== 0` one too. Fallout4.exe's command table
still has each one's name and the function a condition runs, so `F3NV_Extender.Ask` (`checks.cpp`) finds the row by
name and calls it with the condition's parameters. `TES4Polyfill.EngineCheck` is the scripts' way to it.

| Command | What scripts get | Where it matters |
|---|---|---|
| `GetInZone` | `InZone`: the cell's encounter zone, else the worldspace's | Anchorage's soldiers outside the battle (23 lines), Fallout 3's `MS11FinScript` and Red, and 160 lines of the Unofficial Fallout 3 Patch that bring Megaton's people back inside |
| `GetInCellParam` | `GetInCell` of the reference it names | *Trouble on the Homefront* moves companions out of the vault (30 lines) |
| `IsCombatTarget` | `InCombatWith`, Papyrus alone | Vault 101's guards, Andale, Dead Money's holograms |
| `GetKillingBlowLimb`, `GetHitLocation` | `HitPart`, by FO3/FNV's number | the four Fallout 3 targets Mister Crowley wants shot in the head, Big Sal |
| `GetCauseOfDeath` | the game's own, -1 without the DLL | Dead Money's Dog, YUP's ED-E, The Living Desert's Aurelius |
| `IsInCriticalStage` | `InCritStage` | Ghost People that melt stay dead, Cook-Cook, Violet and Nephi, Lonesome Road's marked men, Pacer's lines |
| `GetShouldAttack`, `GetFriendHit` | the game's own | Ted Gunderson, Joe Cobb, the Omerta thugs |
| `IsGoreDisabled`, `IsPC1stPerson`, `IsPlayerMovingIntoNewSpace`, `GetVATSMode`, `IsPleasant`, `IsMoving`, `IsInWater` | the game's own | the shock hammer's and Tesla effects (`IsGoreDisabled == 0`), Euclid's C-Finder, Master Build's vertibirds |
| `IsPlayerActionActive` | the game's own, by its number | Big Town's mine lesson, Old World Blues' iron sights |
| `GetLastPlayerAction` ([#963](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/963)) | the game's own | The Pitt's opening ambush: the raiders turn on a player who fires (`== 3`), not only on one who hits |

- **The body part numbers differ.** Fallout 4 has an eye, a look-at and a grab part at 2 to 4, so everything from
  `Head2` on is three higher there. `HitPart` gives back FO3/FNV's number.
- **So do the player's actions.** FO3/FNV's 4 is laying a mine, which Fallout 4 throws like a grenade (2); 5 to 10 are
  its 4 to 9. An action known only at run time stays 0. `GetLastPlayerAction` gives Fallout 4's number, which is
  the same up to 3, the only one asked for.
- **Papyrus's `GetEncounterZone` is not the same test.** It reads a zone set on the reference itself first (264 of
  Fallout 3's placed people and 117 creatures have one). It is only `InZone`'s answer without `F3NV.dll`.
- **The zones need a plugin build.** They were plain object properties that no record filled; as `EncounterZone` a build
  fills them. An empty one would read as "outside", which kills Anchorage's soldiers, so it matters that the script
  hotfix refuses such scripts ([why](fo4_hotfix.md#needs-a-build)). The cells of `GetInCellParam` are new properties too.
- **Without the new `F3NV.dll`** a check answers 0, `InZone` asks Papyrus and `InCritStage` says none, which is what an
  actor in no such state would get.
- `GetRestrained` ([#917](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/917)) goes the same way: ED-E in Lonesome Road
  let go when hired, The Pitt's beaten slave, Nipton's crucified men. It was always read as "no".
- `IsIdlePlaying` ([#948](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/948)) cannot go the same way: the function
  behind Fallout 4's own (0x59F9B0) was emptied and always answers 0. The engine still keeps the state. Starting an
  idle (0xCFB0D0) clears "may pick a new idle" in the actor's high process (+0x571, 1 from its constructor), and the
  graph sets it again with `PickNewIdle` as the idle ends (0xDFE5E0; `Meshes/Responses/ActorResponse.txt` names the
  handler); a package waits on it before its next idle (0xD46990).
  `F3NV_Extender.IdlePlaying` reads it. Who started the idle does not matter, as in FO3/FNV: Sarah Lyons's keypad
  idle is her package's. With a name before it the test used to be `If false`, so Legate Lanius's hits never knocked
  anyone down; bare it read 0, so Fallout 3's keypad and caged deathclaws did not wait for their idles.
- `GetCauseOfDeath` ([#959](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/959)) was read as 0, and a term that is always 0 is dropped. 0 means "an explosion" and -1
  "nothing recorded", so any death of Dog in the Cantina Madrid blew the player up, and with YUP "ED-E My Love"
  failed as soon as the broken ED-E's script ran. Fallout 4 has the same numbers: 0 explosion, 1 projectile,
  2 melee weapon, 3 bare hands, 4 object, 5 poison (0xCD2CA0; FNV 0x89A760, Fallout 3 0x71D1B5). Only its 6, a part
  cut off by a powered melee weapon, is new.
- **A cause and a killing limb are recorded only when a part is severed or blown apart,** in all three games: the
  hit limb's condition has to be used up and the gore roll to succeed (FNV 0x8B43A0 and 0x8B4D10, Fallout 3 0x71C3F0
  and 0x71BFE0, Fallout 4 0xC88E70). So Mister Crowley counts a head shot that takes the head off, as in the source.
  FO3 and FNV also record a kill that no limb took, which Fallout 4 does not.

Scripts that changed, helpers included: Fallout 3 22, Anchorage 25, Broken Steel 6, Point Lookout 2, Zeta 3, FalloutNV 25,
Dead Money 3, Honest Hearts 2, Old World Blues 4, Lonesome Road 6, YUP 25, YUPDate 3, the Unofficial Fallout 3 Patch 32,
Goodies 6, Master Build 39. All compile but Master Build's `TFDCController`, which misses a type of its own.

## <a id="permanent-stats"></a>Base and permanent S.P.E.C.I.A.L. ([#939](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/939), 2026-12-31, not built, not played)

FO3 and FNV keep three readings of an actor value, and so does Fallout 4:

| Command | Counts | What scripts get |
|---|---|---|
| `GetAV` | everything | `GetValue` |
| `GetPermanentActorValue` | the picked value and lasting changes (`ModAV`: bobbleheads, implants, perks) | `PermanentStat`: Fallout 4's `GetPermanentValue`, asked through [`EngineAnswer`](#engine-checks) |
| `GetBaseActorValue` | the picked value alone | `BaseStat`: `GetBaseValue` |

All three read `GetValue` for S.P.E.C.I.A.L. before, a remainder of the older converter, whose game lacked these stats.
Who asks:

- No Weaknesses and Almost Perfect (`DLC03CreatorQuest`, 14 reads, also in the Unofficial Fallout 3 Patch) raise each
  stat to 5 and to 9 for good. With +1 from clothes they gave one point too few.
- The seven S.P.E.C.I.A.L. bobbleheads give +1 below 10, and gave nothing to a 9 that clothes made 10.
- The New Vegas Medical Clinic stops at one implant per point of base Endurance, tested with `==`. Lowered by thirst
  or an addiction, the current value could be below the implants already in, and the limit was never met.
- YUP's `GameSettingSCRIPT` (ten in every stat) and Master Build's quick start.

Without the new `F3NV.dll` a permanent read counts everything, as before. Health reads go
[their own way](fo4_combat_feel.md#set-health); no script asks a skill for its permanent value.

## <a id="place-commands"></a>Commands Fallout 4 kept for its console ([#917](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/917), [#919](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/919), 2026-12-31, [#962](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/962), [#968](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/968), 2027-01-01, not built, not played)

Papyrus has none of these. `F3NV_Extender` (`places.cpp`, `wait_travel.cpp`) does what the game's own handlers do; the
scripts' way to them is `TES4Polyfill`.

- **`SetCellImageSpace`** gives a player house the light of its theme (Fallout 3's `HD01QuestScript` and `HD02QuestScript`,
  14 lines; the Unofficial Fallout 3 Patch 12) and turns Old World Blues' Think Tank red (2 lines, YUP 1).
  - Papyrus has no type for an image space, so the script gives its name and the DLL finds the record: in the plugin the
    cell is from, its masters, then any other ([name tables](nvse_script_language.md#name-tables)).
  - The game keeps a cell's image space in its extra data (type 0x56) and does not save it. F3NV's co-save does.
  - A build writes the image spaces scripts name (`imagespace.scripted`), besides those its cells have. Fallout 3's
    `UrbanImageSpace01` and `LoveHouseTheme` were in no build, as no cell uses them.
- **`SetZoneRespawns`** sets the Never Resets flag of an encounter zone, which the game saves: Shalebridge's ants, Fort
  Bannister (Fallout 3 1 line, Broken Steel 3, Goodies 2, the Unofficial Fallout 3 Patch 1).
- **`SetCellFullName`** gives a cell a message's title, which the game saves: "Empty House" becomes "My Megaton House",
  the suite in Tenpenny Tower "My Tenpenny Suite" and Arefu's shack "Alan's Residence" (Fallout 3, 7 lines).
- **`Dispel`** of a chem (0xB89E90 takes any magic item, `DispelSpell` a spell): Broken Steel's start ends 23 chems,
  drinks and foods, and the main quest, Point Lookout and Anchorage end a Stealth Boy.
- **`ShowSleepWaitMenu`** opens the sleep menu without a bed (0x107CC60, as a bed does with its own handle; an empty one
  only means no Well Rested from the bed): Lonesome Road's Roughin' It Bedroll Kit and Honest Hearts' campfires with
  Home on the Range. The game still refuses where sleeping is not allowed. New Vegas's second number is not read.
- **`Reset3DState`** ([#962](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/962)) puts a reference's animations back
  at their start: the twelve bear traps a ranger re-arms around General Oliver (FalloutNV 12 lines, YUP 24, YUPDate 22,
  Master Build 12, the Unofficial Fallout 3 Patch 1).
  - The scripts had `MoveTo` to the object's own place, a Skyrim habit: Fallout 4 then only sets its collision up again.
  - The game's own handler (0x5D1DB0) has the same three steps as Fallout 3's (0x52BB00). It stops every sequence, puts
    the first at its start and drops the two things the game saves of them. The bear trap's first is `Forward`, which
    starts open.
  - Its branch that swaps the model never runs (its test, 0x17A1B10, always answers no). So it raises no `OnLoad`, from
    which YUP's plants call it. A person or creature is left alone, as anything with a behavior graph is.
- **`SetLastExtDoorActivated`** ([#968](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/968)) tells the world map where
  the player is while inside: at Smith Casey's garage after Tranquility Lane, at Raven Rock, above the Outcasts' base
  after the Anchorage simulation, and at the Citadel where Broken Steel starts.
  - Fallout 3 keeps the door (the player's +0x588). Fallout 4 keeps a worldspace and a position, which going inside sets.
    So after Tranquility Lane or the simulation, both worldspaces of their own, the map showed the wrong spot or world.
  - Fallout 4's command of that name sets the door an actor is about to open, so ours writes the two fields
    (PlayerCharacter +0x8B0 and +0x8B8), the position as the game does (0x574500).
  - Anchorage's script asks for it before it moves the player: a thread waits until the player is inside.
- **`SetMinimalUse`** ([#968](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/968)) is the flag of a door that paths
  avoid: the Statesman Hotel's roof door once its elevator works, and the door of the bank in the Atomic Wrangler.
- Without the new `F3NV.dll` nothing changes, as before.

## <a id="reference-fields"></a>Item counts, open doors, occlusion planes, decals (built 2026-10-19, played 2026-10-21)

FO4's REFR keeps these in FNV's layout, so `placement.py` copies them from
FalloutNV.esm:

- XCNT (item count): 33 in FNV.
- ONAM (open by default): 185.
- XOCP and XORD (an occlusion plane's size and its four linked planes,
  renumbered as portal rooms are).

<a id="placed-condition"></a>**A placed item's condition** is FO3/FNV's XHLP,
a float from 0 to 1 on the reference. FO4 has it under another tag, XHLT:
xEdit calls that a whole number, but the program reads a float (0x2786F4) and
stores it as the item's health extra data (0x27B440; 1 and -1 store none),
which is what `F3NV.dll` reads as condition
([condition](fo4_condition.md#entry-condition)). So XHLP is written as XHLT.
FalloutNV.esm has 677 (460 weapons, 217 armors, the middle one at 0.23),
Fallout3.esm 1,080 (870 weapons, 207 armors, 2 of other types and 1 movable
static; 0.23), the DLC 18 to 219 each; none is at 1. Until #1089 all of them
lay there whole.

FNV's plane marker (engine form 0x17) has no record in FalloutNV.esm. It
is Fallout4.esm's `PlaneMarker` on the same FormID (187 placed in vanilla),
shared as the portal marker is (`items.PLANE_MARKER`).

Region: 1 item count, 3 doors open by default, 3 occlusion planes.

**Placed decals.** FO4 places texture sets as decals as FNV does (24,718
in Fallout4.esm; FNV has 2, the blood in Vikki and Vance, enabled after the
robbery). `fo4_import/spike/decals.py` writes the texture set: FNV's
diffuse and normal (staged as any texture), and its decal data (DODT,
the same layout in both games), with three changes. Shininess is FO4's
1.0 (FNV's 300 is a specular exponent; 132 of vanilla's 180 decals use
1.0). Flags keep alpha blending, alpha testing and no subtextures (FNV's
bit 0 is parallax, FO4's POM shadows). FNV's two junk bytes are 0. The
references place as any reference, enable parent included. Region: 1
texture set, 2 decals. A slot whose texture no export layer holds is left
out and counted (`decal textures in no archive (left out)`): Old World
Blues' energy-cell decal names `nvdlc03\weapons\1handpistol\…`, which no
archive ships (the game's copy is under `weapons\1handpistol`), and the
build used to stop on it.

<a id="uv-clamp"></a>**UVs past the half-float range (2026-11-03).** A
BSTriShape's vertex UVs are half floats, at most ±65,504. FNV's
`architecture\suburban\hospital.nif` and `hospital02.nif` have a shape
(`Hospital:8`) with UVs near 55,130,300, garbage FNV tolerates; Lonesome Road
reaches them, and the writer stopped (`OverflowError`). `nif.blocks.half_uv`
clamps each component into range in `pack_vertex`, so every writer gets it.
The vertices clamped travel with the cached mesh (`MeshFiles.clamped`), and the
build log counts them: `mesh vertices with a UV clamped to the half-float
range`.

## <a id="no-falloff"></a>Guns keep their damage at any range (not built)

FNV's guns never lost damage with distance; Min/Max Range only steer its
AI. FO4 multiplies a shot past Max Range by WEAP DNAM's `Damage -
OutOfRange Mult` (offset 32, xEdit). Every gun copy kept its template's
(Fallout4.esm WEAP census: 0.5 on 129, 0.7 on 24, 1.0 on 27, 0.1 on 6,
0.0 on 29, -1.0 on 32, 0.8 on 5), so a creature gun past FNV's AI range
(often 768–2000) and a human gun past FO4's dealt half or a tenth.
`Equipment._gun` now writes 1.0 on every gun copy. Four Fallout4.esm
weapon mods change that property (6): the laser muzzle splitters (MUL+ADD
-0.5) and the plasma flamer barrels (SET 0.7). Each has a model, so a
converted gun includes a per-gun copy of it, and the copy drops property 6
with the cone properties (`guns.DROPPED_PROPERTIES`).

## <a id="nv-ammo"></a>Ammo subtypes, ammo effects and casings (built 2026-10-22, not played; creature-gun projectiles played 2026-10-28)

`spike/ammo_mods.py`, `spike/ammo_casings.py`,
`static_scripts/fallout4/F3NV_AmmoCasings.psc`; export:
`fo3fnv_export/record_types/ammo_falloutnv.py`.

**Projectile (creature guns played 2026-10-28).** A converted FNV ammo is
FO4's 5.56 round (`Consumables.ammo`), and FO4 fires a gun's ammo's
projectile unless a mod overrides it, so the securitron laser fired 5.56
bullets. Ammo a creature's embedded gun fires now takes the projectile of
its FO4 template's ammo (`fired_from`; the lowest FNV weapon FormID's when
several do): the securitron's micro fusion cells fire `LaserRifleBeamRed`
(`Protectron01LeftArmLaserGun`'s `AmmoFusionCell`), its rockets
`MissileProjectile`. Ammo is written after every gun (`write_ammo`).
Taking a human gun's template's ammo projectile was wrong (micro fusion
cells got `RailwayRifleProjectile`, since `gun_choice` picks the FO4 gun
by how it is held and fired, not what it shoots).

<a id="nv-projectiles"></a>**Projectile (human guns, built 2026-10-28, not
yet played).** `spike/projectiles.py`, `data/projectiles.json`. FNV names
the projectile on the gun (WEAP `DNAM` +36), and one round feeds guns that
fly different ones: micro fusion cells feed lasers, plasma rifles, the Gauss
rifle, the tri-beam and the plasma caster. A round overrides its gun's only
for subtypes (AMMO `DAT2` Projectile: 12/20 ga slugs, coin shot, bean bag,
incendiary and HE grenades, HE/HV missiles; 8 rounds). Fallout 4 names it on
the round (AMMO `DNAM`), and a gun overrides it in its own `FNAM`
(`Override Projectile`, right after `# Projectiles`; 47 Fallout4.esm guns
use it, among them the playable Institute laser and the minigun), and a mod
through `OverrideProjectile` (property 80, 73 vanilla properties, all FORM
SET with value 2 = 440). So:

- The table maps each FNV projectile EditorID to a Fallout4.esm one (51
  entries): bullets to the tracer of the nearest caliber, `AutoTracer` to
  `AssaultRifleProjectile`, the minigun's to `MiniGunProjectile`, Gauss to
  `GaussRifleProjectile`, buckshot and slugs to `ProjectileShotgun`; lasers
  to `LaserRifleBeamRed` (the tri-beam to the splitter's
  `LaserSmallBeamRed`, the pulse gun and Tesla cannon to blue beams);
  plasma to `PlasmaProjectileLarge` (the pistol's `PlasmaProjectile02` to
  `PlasmaProjectileSmall`); flamers to the flamer streams; 25/40 mm
  grenades to `BroadsiderProjectile` (an arcing shell exploding on impact,
  75 damage; FNV's are 50 and 100; FO4's frag grenade is a fused lobber,
  its missile flies flat); missiles to `MissileProjectile`; the Fat Man to
  `FatManProjectile`. A target Fallout4.esm lacks fails the build; an FNV
  projectile left out is counted (`projectile not mapped`).
- <a id="fo3-projectiles"></a>Fallout 3's own projectile names (2026-11-20,
  19 entries; the build had counted all 19 as not mapped) follow the same
  rules: .32 rounds to `Projectile38`, .44 to `Projectile45Caliber`, 5.56
  and the sniper rifle's to `AssaultRifleProjectile`, the silenced 10mm to
  `Projectile10mmSuppressor`, the Miss Launcher's lobbed shell to
  `BroadsiderProjectile`, the MIRV and the satellite nuke (FNV's
  `SatcomNukeProjectile` too) to `FatManProjectile`. Three have no FO4
  counterpart and take the nearest look: the Rock-It Launcher the
  `JunkJetProjectile` of the gun it is built on, the dart gun the
  `SyringerProjectile`, the Mesmetron's slow bolt `PlasmaProjectileSmall`
  (how FO3 paralyzes with it is not traced; this maps only the bolt).
- A converted gun whose template is playable takes its FNV projectile's as
  its `FNAM` override and FNV's projectile count (`DNAM.ProjectileCount`)
  as `FNAM`'s; vanilla's splitters and plasma shotgun barrels multiply that
  count (MUL+ADD), so they still work. A default-combination part setting
  `OverrideProjectile` would beat `FNAM`, so such a vanilla part becomes a
  copy without it (`Guns.own_projectile`), and an `fnv`-mode part copy drops
  it. Creature guns (template not playable) are left as above.
- A round with its own FNV projectile has its ammo mod SET
  `OverrideProjectile` to it, so slugs fly as slugs (a mod's property beats
  the gun's `FNAM`). Swapping back to the plain round drops the mod.
- The round itself (`write_ammo`) flies a creature gun's template's
  projectile (above), else its own override's, else that of the
  lowest-FormID FNV gun FNV does not mark Embedded (`DNAM` Flags1 0x20)
  loading it first, else 5.56.

Swapping a part at the workbench to a vanilla one with its own
`OverrideProjectile` (a suppressor) flies that part's, as in Fallout 4.

<a id="projectile-copies"></a>**Projectile copies (built 2026-10-29, not yet played).**
`spike/projectile_copies.py`. Each FNV projectile flies a copy of its
stand-in (FormID hashed from FNV's) with FNV's range, which suits beams too.
A stand-in that flies (Missile or Lobber: grenades, missiles, plasma, the
Fat Man, the alien blaster) also takes FNV's speed and gravity. FO4's
bullets and lasers are hitscan beams, and their speed means nothing. An
explosion is copied when the stand-in has the Explosion flag and FNV's
projectile has one. The copy takes FNV's force, damage and radius as the
outer radius: the 40 mm grenade does 100 (the Broadsider shell 550), the
missile 200. Plasma stand-ins carry `ExplosionMissileShell` without the
flag, so they still don't explode.

<a id="exploding-beams"></a>**Beams and bullets that explode (not built,
[#563](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/563)).** FO4's plain
laser and bullet stand-ins name no explosion, so a source beam's was dropped:
Liberty Prime's laser (200 damage, radius 128) hit nothing in 15 traced shots.
The copy now sets the Explosion flag and takes a copy of
`ExplosiveProjectileExplosion` with the source's numbers, model, light, sounds
and impacts, as vanilla's own exploding beams do (`LibertyPrimeLaserProjectile`,
`GaussRifleProjectile`: type 4, flag 0x2). By plugin: Fallout 3 2 (Prime, the
Zhu-Rong pistol's fire burst), Broken Steel's Tesla Cannon and 4 chain effects
(the chain effects again in New Vegas's DLC), Zeta 8 (ship guns, death ray),
New Vegas Archimedes I, Old World Blues the laser stinger, Lonesome Road the
Arc Welder and ED-E's arc. A stand-in that names a blast without the flag
(plasma, flamers, spit) keeps it as it is.

The other way round, a projectile that names no explosion on a stand-in that
explodes kept the stand-in's: the pitching machine's baseballs, Fallout 3's
trap boulder and the Pitt's ingots went off as Fallout 4's baseball grenade.
The copy now has neither the flag nor the explosion (not built, #683).

<a id="shot-projectiles"></a>**A projectile that is shot (not built,
[#683](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/683)).** Both games
let a grenade or mine blow up when hit, through [destruction
data](#damage-stages) on the projectile (Fallout4.esm: 25 of 139, health 5 as
FNV's). The copy kept the stand-in's block, so a shot frag mine did Fallout
4's damage, not FNV's. It now carries the source's block, or none when the
source has none. By plugin, replaced / added / dropped: New Vegas 22 / 3 / 1,
Fallout 3 11 / 1 / 1, Dead Money 3 / 1 / 0, Honest Hearts 1 / 2 / 0, Old World
Blues 1 / 2 / 0, Lonesome Road 2 / 0 / 0, Gun Runners' Arsenal 7 / 0 / 2,
Point Lookout 5 / 0 / 1, Zeta 5 / 1 / 1, Broken Steel 1 / 0 / 0, The Pitt
0 / 0 / 1, Anchorage 2 / 0 / 1. The added ones are mostly thrown knives, spears
and axes: in FNV too, one stuck in a body explodes when shot.

<a id="explosion-falloff"></a>**Explosion falloff and flags (not built).**
FO4 deals full damage inside an explosion's inner radius and falls off to
the outer; FNV has one radius and falls off from the center. The copy kept
the stand-in's inner radius scaled to FNV's, so a hit near the center did
full damage. It now writes inner 0, which Fallout4.esm uses itself (28 of
86 damaging explosions). The copy also took the stand-in's flags. Bits 1–6
of EXPL DATA flags carry the same names in both games (xEdit): world
orientation, knock down always, knock down by formula, ignore line of
sight, push the source only, ignore image space swap. The copy now takes
FNV's for those bits (`FNV_EXPL_FLAGS`) and keeps the stand-in's others
(chain, vibration, underwater). Bit 0 differs (FNV's
Radius in BS Units) and stays the stand-in's. FalloutNV.esm's 154
explosions: 48 knock down by formula, 14 always, 20 ignore line of sight.

<a id="explosion-remains"></a>**What an explosion leaves behind
([#1054](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1054),
[#1056](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1056), 2027-01-01,
not built, not played).** Until then a copy kept its stand-in's placed
object and spawned projectile, and FNV's own two were dropped
(`ProjectileCopies._left`):

- **The stand-in's go.** Of FalloutNV.esm's copies 15 left something of
  FO4's: a car, motorcycle or monorail `CarNukeActorForce` (a second push,
  and 5 rads a second for 30 s within 512 units), a bus, howitzer shell,
  the HELIOS dish and Lonesome Road's warheads the falling wreck and hull of
  a vertibird, a bottlecap mine a pile of caps to pick up, an incendiary
  grenade the Molotov's fire.
- **FNV's placed object** (EXPL `INAM`) is FO4's Placed Object, kept for
  good (flag 0x200, as FNV's `PlaceObjectReference` leaves it; without it
  Explosion::Initialize, RVA 0xE25D00, makes the reference a temporary one).
  Six explosions in use name one: four of Broken Steel's Tesla Cannon
  (`DLC03TeslaChainStep01` to `04`, activators whose scripts shoot on at who
  stands near and blow vertibirds up: the whole chain lightning), Point
  Lookout's bio gas canister (`DLC04BioGasTrap01`, a cloud that burns when
  lit) and Zeta's `DLC05ZetaDeathExplosion`.
- **FNV's radiation** (EXPL DATA 36: level, dissipation time, radius; read
  from the source plugin, as [XRAD](#radiation) is). FNV's explosion is a
  radioactive reference while it lasts: each update (0x009b13a0) sets its
  radiation to level x (1 - age / time) and it goes when the time is up. FO4's
  way is a hazard with a lifetime (`RadiationHazardCarExplosion`, 30 s); none
  fades. Ours is a copy of the [radiation hazards](#radiation)' template at
  half FNV's level for FNV's time within FNV's radius: the same rads for who
  stays. Explosions with radiation: FalloutNV.esm 24, Fallout3.esm 12, Gun
  Runners' Arsenal 5, Old World Blues 5, Lonesome Road 7, Broken Steel 3,
  Point Lookout 2, Anchorage 1, Zeta 1. An exploding car: 50 rads over 10 s
  within 900 units (FO4's stand-in: 150 over 30 s within 512).

<a id="aimed-fire"></a>**A scripted shot leaves where its source now faces
([#1059](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1059), 2027-01-01, not
built, not played).** FNV's `SetAngle` turns an object at once. In a pass that
moves things ours is a glide over the pass (`TES4Polyfill.GlideAxis`), so
`SetAngle X`, `SetAngle Z`, `FireWeapon` shot before the turn had begun: each
step of the Tesla Cannon's lightning missed its target. `FireWeapon` in such a
pass is now `TES4Polyfill.FireAimed`: a source with more than 5 degrees still
to turn stops its glide and takes the angle first (`SetAngle` waits until it is
applied; RVA 0x115cee0). A turret that follows its target turns less in a pass
and keeps its smooth turn, since Fallout 4's `SetAngle` is a whole move of the
object (0x1181020). Counted over every converted plugin: the three steps of
Broken Steel, and 47 scripts of Master Build that turn and fire from one object;
Liberty Prime and Point Lookout's muck launcher never fire with a turn to make.

<a id="projectile-sounds"></a>**A projectile's own sounds (#1108, not played).** A
projectile names three: the one it makes in flight, the one its timer makes and
the one of disarming it. Ours kept the stand-in's, so a thrown spear, a 40 mm
grenade and a gauss round whizzed as FO4's bullets do (FNV's make no sound), a
Mesmetron's or plasma rifle's bolt did not hum, and lit dynamite made no sound
at all. A copy now takes FNV's three, and none where FNV has none (the export
drops the last two, so `projectile_copies.timer_sounds` reads the source).

- **In flight.** Both engines move the sound along with a flying projectile.
  For a bullet, the GECK's Supersonic flag plays it at the point of the path
  closest to the listener; FO4 does that for every hitscan projectile, the
  player's own aside (`Projectile::ProcessTargetPick`), and reads no such flag.
- **Timer.** FNV starts the countdown sound again only once the last one has
  ended (FalloutNV.exe 0x9C4EC0). FO4 starts it anew at every tick
  (`CheckExplosion`), at most `fMinesBlinkSlow` = 0.25 s apart. `WPNMineTick`
  lasts 0.09 s, the same either way; `WPNDynamiteFuse` (both dynamites, Honest
  Hearts' firebomb) lasts 3.1 s and would pile up twelve deep. A countdown
  sound longer than a tick therefore plays as the flight sound, on a looping
  copy of its descriptor: FO4 stops it when the projectile goes.

<a id="projectile-looks"></a>**Projectile and explosion looks (built
2026-11-30, not played).** Until then models, lights, sounds and impacts
stayed the stand-in's. A copy now takes FNV's:

- **Projectile model** when the stand-in flies (Missile, Lobber, Arrow), or
  when both are beams and FNV's mesh names its end. Bullets, hitscan beams in
  FO4 but missiles in FNV, keep FO4's tracer; flamers keep FO4's stream
  (FNV's is a `BSStripParticleSystem`, which the converter does not write).
  FNV's light, muzzle flash light and impact force go in too. FO4's muzzle
  flash model stays; the [sounds](#projectile-sounds) are FNV's.
- **Beams.** Fallout4.exe (RVA 0xE1FFB0, 1.11.240) finds the node named
  exactly `BeamEnd` and scales the beam along Y by distance over that node's
  Y; a beam without one is not stretched. Vanilla's plain mesh beams
  (`laserbeamfocusred01`, `tracershotgun01`) are a billboard, strips and
  `BeamEnd` at 512. FNV's are the same with the end at 2048 (Tesla chain
  700); its exe holds no such name, so DLC03 numbers its ends (`BeamEnd01`)
  and two meshes have none. `nif/scene_nodes.py` writes every one as
  `BeamEnd`. The two without (`lasergreenprojectile.nif`,
  `pulsegunprojectile.nif`) keep FO4's beam.
- **Explosion model** always (FNV's 1 without one, FO3's `ArtilleryExplosion`,
  keeps the stand-in's). Both engines scale it by the blast radius over the
  distance of `BlastRadiusNode` (Fallout4.exe 0xE26278), which the converter
  used to flatten; both play `SpecialIdle_AreaEffect`. The old `own_models`
  list is gone. The image space modifier stays the stand-in's.
- **Explosion light, Sound 1, Sound 2 and impact set.** `spike/impacts.py`
  writes each FNV IPDS and IPCT as FO4's. FNV names one impact for each of 12
  surfaces; FO4 lists (material, impact) pairs, a material left out taking its
  parent's, so each surface writes its FO4 parent material (and Organic and
  Metal FO4's actor parents too).
- **An impact's decal texture set is always made** (`Impacts._decal`, through
  `CellBuilder.unplaced_base`), whether or not a reference places it.
  Before, only placed texture sets were made, so every FNV impact lost its
  decal (FNV places none of the 14 its impacts name; FO3 places 4), and its
  body part blood spouts were written with No Decal Data and no `DNAM`
  ([#164](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/164)). A hit on
  an actor then crashes: `Actor` hit code (Fallout4.exe 0xC8FDF0) takes the
  hit part's Severable impact set (else the race's), picks the impact for
  the part's blood material (else the race's `NAM4`, then its MATT parents),
  and passes that impact's `DNAM` texture set to
  `BGSDecalManager::InitializeNonSkinnedDecal` (0x32EE30) without a null
  check, which reads its `BSTextureSet` vtable at +0x68. In Fallout4.esm all
  55 race and part lookups reach an impact with a texture set; the FNV build
  had 40 that reached one without (geckos, ants, mantises, securitrons,
  centaurs, nightstalkers, giant rats).

Destruction explosions, mines, thrown weapons, scripts and traps reach the
same `ProjectileCopies.explosion`, so all take these. The FormIDs of the
copies are hashed from FNV's as before: none moved.

Three converter gaps closed with it: `NiPSysSphereEmitter` (a frag blast drew
almost nothing without it), `NiBillboardNode` (glow cards and beams now face
the camera; not on weapons, creatures or worn meshes) and the two engine nodes
above.

**Build check (2026-10-28).** GSDocMitchellHouse with every FNV gun in the
test chest (a scratch harness): 134 WEAP, 82 AMMO, 68 ammo mods. 98 of
the 110 guns on a playable template fly their FNV projectile's stand-in from `FNAM`
(lasers, RCW, gatling `LaserRifleBeamRed`; plasma rifles and caster
`PlasmaProjectileLarge`; plasma pistol, defender, multiplas
`PlasmaProjectileSmall`; tri-beam `LaserSmallBeamRed` x3; shotguns
`ProjectileShotgun` x7; grenade launchers `BroadsiderProjectile`; missile
launchers `MissileProjectile`), and the three missile launchers include a
copy of `mod_PlasmaGun_BarrelPlasma_Short_A` without its
`PlasmaProjectileLarge`. Eight ammo mods carry a round's own projectile
(slugs, coin shot, bean bag, HE/HV missiles, incendiary and HE grenades).
The other 12 name no projectile (detonators, binoculars, the camera,
Euclid's C-Finder) or an unmapped one (7, counted: the MS-22 film, the
four Tesla chain effects, the Nellis artillery, the satellite strike;
scripted effects, not carried). The sawed-off shotguns (14 pellets) match no FO4 gun and are
skipped, as before.

**Export.** FNV's AMMO `DAT2` past the weight (Consumed Ammo: the casing,
and its chance in percent), `ONAM` (short name), `QNAM` (HUD abbreviation)
and every `RCIL` (ammo effect) were dropped, and AMEF was dumped as sizes
only. Both now export (`DAT2.Casing`, `DAT2.CasingChance`, `ONAM`, `QNAM`,
`RCIL[i]`; AMEF `FULL`, `DATA.Type`, `DATA.Operation`, `DATA.Value`). The
change only adds lines. FalloutNV.esm: 92 AMMO, 111 RCIL, 52 rounds with a
casing; 54 AMEF: damage x (19), DT - (15), condition x (11), spread x (5),
DT x (3), fatigue + (1); no DR effect.

**Census: how Fallout 4 changes a gun's ammo.** Fallout4.esm has 11 weapon
OMODs with an `Ammo` property, all `SET`, each with `NPCAmmoList` `SET`:
the Alien Blaster's `AmmoStandard` / `AmmoConversion` pair at `ap_gun_Mag`,
and nine .38/.308/.45/.50 conversion receivers at `ap_gun_receiver`. Each is
crafted at the weapons workbench from a COBJ with no bench keyword. The
Alien Blaster lists `ap_gun_Mag` in its `APPR` and its default combination
includes `AmmoStandard`. 69 of the mod recipes have no components (no
`FVPA`).

**What is built.** Each FNV ammo list (a gun's `NAM0` FLST) that a converted
gun loads, with two or more of its ammo converting, becomes:

- a mod-association keyword `FNV_ma_<list>`, added to every gun loading it;
- one OMOD per ammo, `FNV_mod_<list>_<ammo>`, at our attach point
  `FNV_ap_Ammo` (TNAM 2, named "Ammo"), setting `Ammo` to the converted
  round, with FNV's effects as properties; its name is the round's and
  its description lists the effects;
- a free recipe per mod (`FNV_co_mod_...`: CNAM, INTV 1; no components,
  no bench), as vanilla's free mod recipes.

The gun gains `FNV_ap_Ammo` in `APPR` (inserted before its object template
when it has none) and its default combination includes the list's first
ammo's mod, which is the gun's own `DNAM` ammo. FormIDs are hashed from the
FNV list and ammo FormIDs; existing records keep theirs.

| FNV effect | Fallout 4 property |
|---|---|
| Damage x v | `AttackDamage` MUL+ADD v - 1 |
| Damage +/- v | `AttackDamage` ADD +/-v |
| Spread x v | `AimModelMinConeDegrees` and `AimModelMaxConeDegrees` MUL+ADD v - 1 |
| DT - v | `ActorValues` ADD `FNV_AmmoDTReduction` v, plus `Enchantments` ADD `FNV_enchAmmoDT` |
| DT x v | `ActorValues` ADD `FNV_AmmoDTMultiplier` v - 1, plus the enchantment |
| Projectiles per shot n | `NumProjectiles` SET n (slugs 1, coin shot 8) |
| Condition x v | none on the mod; the condition rows multiply wear by v while its keyword is worn ([condition](fo4_condition.md#built)) |
| Fatigue | none; counted as `ammo effect left out` |

DT follows vanilla's armor-piercing receivers exactly: they add
`enchModArmorPenetration` and the weapon actor value `ArmorPenetration`; the
enchantment's effect (`ModArmorPenetrationAddPerkEffect`) applies
`ModArmorPenetrationPerk`, entry point 37 Mod Target Damage Resistance,
function 14 Multiply 1 + Actor Value Mult over that actor value. Ours are
copies with our own actor values and one perk `FNV_AmmoDTPerk` of two
entries: function 5 Add Actor Value Mult (`FNV_AmmoDTReduction` x -1: the
target's resistance less the DT taken off, flat, as converted armor rates
FNV's DT unscaled) and function 14 (`FNV_AmmoDTMultiplier` x 1). Vanilla
uses function 5 with EPFT 8 in 16 perk entries.

**Casings.** GECK: the casing is "randomly created in the user's inventory
every time the weapon is fired" at the percent chance. Hand Loader (Guns)
and Vigilant Recycler (Energy Weapons) multiply it by 2: entry point 57
Modify Chance for Ammo Item, conditioned on `IsWeaponSkillType`. Fallout 4
has no such field; `OnPlayerFireWeapon` fires only out of combat, on a
timer. So a start-game quest `FNV_AmmoCasings` runs `F3NV_AmmoCasings` on
its player alias: it listens for the `weaponFire` animation event (as the
NV Ammo Crafting mod does), finds the group of the equipped gun's base ammo
(a group is a gun's FNV ammo list, keyed by its first ammo), and 0.5 s
after the last shot reads each group member's count; the drop is the rounds
fired, each rolling FNV's chance (times the group's perk multiplier when
the player holds it). Ammo gained, dropped, handed over or used while a
menu is open (crafting, barter) moves the counts, so it is not taken for
firing; ammo a script removes during play is. This needs no F4SE: the mod used F4SE instance data to
learn the loaded ammo, which the count drop gives here. Arrays: the casing
ammo (`FNV_CasingAmmo`), casings, chances, each group's first ammo,
member ranges, perk and multiplier. A group's perk is the FNV perk of
entry point 57 for the skill of the first gun (lowest FormID) loading it.

Not carried: FNV's projectiles' own explosions and speeds (each flies its
Fallout 4 stand-in's, [above](#nv-projectiles)), `QNAM` (Fallout 4's HUD shows no abbreviation), the bean bag's fatigue, `NPCAmmoList` on the mods, and casings
for NPCs (FNV gives them to the player only). Swapping ammo needs the
weapons workbench. Since 2026-10-22 no FNV weapon or round is a Fallout4.esm record itself
(`item` mode): the 9mm and laser pistols, dynamite, the three mines, the
straight razor, boxing gloves and knife are copies (`stats`), so they carry
FNV's names and stats and take FNV's mods and ammo. The 9mm round and the
small energy cell left the table and convert as every other FNV round
does ("9mm Round", "Energy Cell"): as Fallout 4's "10mm Round" and "Fusion
Cell" they shared names with other ammo. Rows in [drift](fo4_drift.md#recorded).

**Region build (2026-10-22).** 36 of 79 weapons take the ammo slot (19
lists): 65 ammo mods, 65 recipes, 10 more rounds made (the subtypes), 20
condition effects (since built: [condition](fo4_condition.md)) and 1 fatigue effect left out; the casing quest tracks 51
rounds. 167 records added, none of the deployed build's 42,227 FormIDs
moved (its ledger seeded the build). FO4 check: 0 errors; 1,790 of 1,790
scripts compile.

<a id="empty-array-properties"></a>**Empty array properties are left unset
(2026-11-07, from a played log; not built).** FO4 rejects a script
property written as an array of 0 entries: "Property Events on script
F3NV_ChallengeSource ... cannot be initialized because the value is the
incorrect type". It leaves the property unset (None) anyway. One session's
`Papyrus.0.log` held 1,000+ such lines. They came from each DLC's
challenge, condition, ammo-switch and form-list source quests, whose lists
were empty. Every non-empty array on the same scripts initialized. 
`script_entry` now leaves an empty array out. That is the same state at
run time, without the error.

<a id="form-list-items"></a>**AddItem with a form list (2026-11-07, from a
played log; not built).** FNV's `AddItem <FormList> <count>` gives the count of
every item in the list (Lily's `VNPCFollowersQuestSCRIPT` re-arms her with
`NVLilyWeapons` this way). FO4's AddItem refuses a list ("cannot be put in a
container", as the FO4 CK wiki's AddItem page notes), 94 times in one log, and
Lily got nothing. When the item names a FLST, the converter now emits
`F3NV_Items.AddList`, which loops the list and adds each form.

<a id="ammo-switch-sources"></a>**Every plugin's ammo lists (2026-11-02).** Each
plugin's lists are on its own start-game quest (`F3NV_AmmoSwitchSource`: the
game's on `FNV_AmmoSwitch`, a DLC's on `FNV_AmmoSwitch_<plugin>`, holding only
its own rounds; [why](fo4_condition.md#sources)). As it starts, it adds itself
to `FNV_AmmoSwitchSources` (a game form list) and asks `F3NV_AmmoSwitch` to
gather again. `Gather()` (also at start and on each game load) merges every
source by list keyword into the arrays `Cycle()` and the Pip-Boy use: a DLC's
new rounds of a game list (GRA's 10mm loads) follow the game's. The DLL's
`SetLists` takes one set and `TakeChoice` an index into it, so the merge is in
script arrays, at most 128 rounds (game 68, Gun Runners' Arsenal 28, Honest
Hearts 4); rounds past that are left out of the hotkey and logged.
One `Gather()` runs at a time, filling arrays of its own (`Merge`) that take
the old ones' place together at the end; a call made meanwhile has it merge
once more. Before, each plugin's quest started a run of its own as it
started, and with the Viva New Vegas mods the runs filled the same arrays at
once: 105 rounds left out, 5.56mm among them (#298, played 2026-12-24).
The whole load order merges 103 rounds in 23 lists.

<a id="ammo-switch"></a>**The Ammo Type hotkey** (`spike/ammo_switch.py`,
`F3NV_AmmoSwitch.psc`, `F3NV_AmmoSwitchItem.psc`; built 2026-10-22, not yet
played).
- **What FNV does:** the Ammo Type hotkey reloads with the next round of the
  gun's list that the player carries.
- **How it is built:** Loads of Ammo v2's method, in vanilla Papyrus
  ([read](research/fo4_target.md#ammo-switching)).
  - A start-game quest holds each list the build made ammo mods for: the
    list keyword its guns carry, and each round's item, mod, "loaded"
    keyword and notification.
  - `Cycle()` finds the equipped gun's list by that keyword on its weapon
    record (`Weapon.HasKeyword`), and the round
    it holds by the keyword each round's mod adds (`AmmoMods.mark`,
    `FNV_AmmoLoaded_<ammo>`, one per FNV round). Without either keyword it
    takes the first.
  - It then steps to the next round the player carries, wrapping round,
    attaches that round's mod (`AttachModToInventoryItem`), equips the
    ammo and shows the round's FNV name.
- **The hotkey:** an aid item, "Ammo Type", for the Favorites wheel. The
  quest gives the player one. Its script effect gives the item back and
  calls `Cycle()`.
- **The Pip-Boy:** V on a gun lists its rounds and loads the one chosen
  through the same quest ([fo4_condition.md#ammo-list](fo4_condition.md#ammo-list)).
- **Messages:** "No other ammo for this weapon", "This weapon takes one
  kind of ammo".
- **Drift:**
  - With two of the same gun carried, the switch refuses ("drop one"),
    since `AttachModToInventoryItem` cannot pick a copy, as in Loads.
  - Choosing ammo in the Pip-Boy has no counterpart: Fallout 4 cannot
    equip ammo there.
  - The loaded round shows as a notification, not on the HUD.

## <a id="new-game"></a>Starting the source game (`spike/new_game.py`)

`FNV_NewGame` is a start-game quest running `F3NV_NewGame`.
- **New Game:** Fallout 4 runs MQ101 stage 0, its intro movie and then
  character creation at the mirror, which stands in for the source game's
  ([character creation](#character-creation)). Once the player leaves the
  sink, the script undoes the opening and stops Fallout 4's opening quests.
  It then sets the player's SPECIAL to the source player record and sets the
  source game's first stage (FNV's VCG00 0 moves the player to Doc
  Mitchell's and plays FNV's intro; FO3's CG00 0 is the birth).
- **A coc from the main menu** runs no MQ101 stage 0. Until 2026-10-22 that
  started FNV at once, which pulled a `coc qasmoke` test out of its room.
  Now nothing starts; the log says `TES4NewGame|no New Game opening`.
- **Starting by hand** (`F3NV_NewGameStart`'s fragments):
  - `setstage FNV_NewGame 5` runs MQ101 stage 0 by hand, then the same
    character creation and start (`RunOpening`);
  - `setstage FNV_NewGame 10` starts the source game at once
    (`F3NV_NewGame.Begin()`), once only, with Fallout 4's default player.
  - The character creation runs once only. Stage 5 set within 5 s of the
    new game quest starting used to run it twice: once from stage 5 and once
    from `OnQuestInit`'s wait for MQ101 stage 0. When the two `Begin()`
    calls came 0.1 s apart, both set FNV's VCG00 stage 0 on the stopped
    quest. The second start reset the quest's script under the running
    stage 0 fragment, so every property it read was None: no move to Doc
    Mitchell's, and the player stayed in the bathroom.
- A save where the source game's opening or Fallout 4's own game is under
  way is left alone.
- As the source game starts (`Begin`), and on every load once it is under
  way, Fallout 4's `PlayerSleepQuest` (0x1C53CB, property `SleepBonus`) is
  stopped: the source game's own bed script gives Well Rested
  ([Well Rested](../reference/fallout_sleep_wait_travel.md#well-rested)).

## <a id="script-attach"></a>Scripts attach as records load (`FalloutHelpers.ini`, confirmed in game 2026-12-14)

**Seen (D95).** In 14 of 128 logged new games of Fallout 3, quests of
Fallout3.esm had no script of their own for the whole session: their stages
and timers never ran, and other scripts' properties naming them logged "is
not the right type". The lost quests of a session were one stretch of the
quest group, 1 to about 57 quests long, a different one each time. None of
about 52 New Vegas logs had it (472 quests there, 1,427 in Fallout 3). The
same files attach every quest in the other games, so it depends on timing.
Loading a save attaches them all again.

**What the engine does** (Fallout4.exe 1.11.240):
- Reading a record's `VMAD` (0x312FC0) while plugins load, with
  `bBackgroundLoadVMData:General` on (the default) the data is copied and
  queued for the I/O thread, which reads it and attaches the scripts
  (0x315C10). With the setting off the same function (0x20E3F80) runs at
  once, on the thread loading the record.
- The attach (0x10BAA60) can skip a script with no log line, and tries only
  once. Reverting for a save load goes over every record again (0x10B8EF0).
- Which check fails on the background thread is not known. The setting is
  the cause by elimination: it is the one step that attaches scripts beside
  other work while the plugins load.

**What is built.** `fo4_import/base/plugin_ini.py` writes `FalloutHelpers.ini`
with the setting off. As it starts, Fallout 4 reads `Data/<plugin>.ini` for
every plugin active in plugins.txt (0xC3D540), after Fallout4.ini and
Fallout4Custom.ini and before any record loads. Loading to the main menu is
no slower: 9.6 s (median of 30), against 10.6 s over 72 earlier starts.

**Confirmed 2026-12-14:** 30 of 30 new games of Fallout 3 had no "is not the
right type" line naming a Fallout 3 quest, RadioGalaxyNewsQuest and
DLC04TheBrainNPC aside (they log it in clean games too). At 14 in 128, 30 clean
games would be chance about 1 time in 32. In game the setting reads 0.

## <a id="opening-hold"></a>Add-ons wait for the opening (built 2026-11-30, passed on the test laptop)

**What FO3 and FNV do.** An add-on's startup quest runs from the first frame.
Players fix the result with a Delay DLC mod.
- The four preorder packs show their box and give their items at once.
- Honest Hearts, Old World Blues, Lonesome Road and Gun Runners' Arsenal
  wait until the player is not in Doc Mitchell's house, then 5 s. Here the
  character is made in Fallout 4's house, so they ran there.
- Dead Money waits for Radio New Vegas (`RNVTARef` enabled), with 30 s
  more. Its comment says why: the player "has completed chargen and has
  exited Doc Mitchell's house". The FO3 DLCs wait for Enclave Radio
  (`RadioEnclaveREF` enabled) or MQ09 stage 60, with 30 or 60 s more.

**What is built.** `script_convert/opening_hold.py`: a converted quest
script's pass only re-arms while `TES4Polyfill.OpeningHeld()` is true
(traced `held: opening`).
- **Which scripts:** those on a Start Game Enabled quest the base game does
  not have, in any plugin with the base game as master. A quest the plugin
  only overrides (Broken Steel's `RadioGalaxyNewsQuest`) is not held.
- **Not held:** a script naming one of the opening's own quests (VCG00 to
  VCG02, CG00 to CG04). It takes part in the opening, as an alternate start
  mod does.
- **When it ends:** the same test the DLCs author, for all of them
  (`new_game.OPENING_END`). It is kept once seen, because FO3 disables
  Enclave Radio again in MQ04 and MQ09.
- **When it starts:** as `F3NV_NewGame` starts, at character creation and
  at `Begin` (stages 5 and 10). A coc with no opening releases it. The
  state is on `F3NV_PlayerControls` and is off by default, so a save from
  before this is not held.
- No record, quest state or FormID changes: the quests run, only their
  passes wait. Quest scripts' own menu and timer-free events are not held.

**Run on the test laptop (2026-11-30, f3nv-0.23 with all nine FNV add-ons,
male).** No add-on box from character creation through tags and traits, where
0.17 put up 12. Enabling `RNVTARef` then let six through within 90 s: the
Mercenary, Tribal, Classic and Caravan Packs, Dead Money's broadcast and its
level cap. The test case is
`temp/route_sweep/opening_hold/02_release.f4test` (not tracked). Not tested:
walking out of Doc Mitchell's, the four add-ons that also wait until the
player is outside his house, Fallout 3.

## <a id="character-creation"></a>Character creation is Fallout 4's (built 2026-11-17, FO3 played 2026-11-17)

**Why.** FO3 picks the sex in a Boy/Girl box at the birth and the face in
the race menu at stage 60; FNV picks both in Doc Mitchell's Reflectron.
On FO4 we showed our own Male/Female box, then FO4's appearance edit in
mode 1. Both kept failing:
- In CG00 the box was closed again within a second (cause never found).
- Mode 1 cannot change sex.
- FNV's lighting is poor for editing a face, and FO3's Dad blocks the view.

FO4 changes sex only in mode 0, its start-of-game creation. Disassembly of
`LooksMenu` (Fallout4.exe 1.11.240) shows why it needs MQ101's scene:
- `ShowRaceMenu` keeps the female spouse it is given (0x327A890). On
  opening, the menu makes an editor for the player and one for that spouse
  (0x327A8A8 / 0x327A8B0).
- Code function 1, `ChangeSex`, does nothing unless both editors exist. It
  switches which actor is edited; the male spouse (0x327A898), if given,
  takes the player's look.
- Confirming with the spouse's editor current gives the player that sex and
  face. So the sex switch is a choice between two real actors, Nate and
  Nora at the mirror.
- Code function 0, `ConfirmAndCloseMenu`, puts up "Confirm character" only
  when the edited actor's face object is not busy (byte +0x59B, read at
  0xD0C290). Just after `ChangeSex` it is busy loading Nora's face, and
  Done does nothing.

**What is built.**
- **The creation.** `F3NV_NewGame.CreateCharacter` lets MQ101's mirror run as
  in vanilla: movie, spouses, mirror lighting and camera. It waits for
  `MQ101QuestScript.var_MirrorSequenceDone`, which
  `MQ101PlayerScript.OnGetUp` sets as the player leaves the sink and
  vanilla's clean-up runs. Then it leaves the opening and begins the source
  game.
- **The player's run comes back.** Leaving the sink sets MQ101 stage 10,
  whose fragment gives the player `AnimArchetypeFastWalk`. Vanilla undoes it
  only at stage 400, with `ChangeAnimArchetype(AnimArchetypePlayer)`
  (0x6B508). `LeaveOpening` makes the same call. An archetype drives only the
  holstered movement, so without it the player walked slowly, could neither
  run nor sprint holstered, and moved normally with a weapon drawn (found in
  play, 2026-11-18). A save made in that state gets the call on load once the
  source game is under way.
- **The source game's first race menu is skipped.** `Begin` sets
  `F3NV_PlayerControls.RaceMenuDone`. Then `ShowRaceMenu` opens nothing; for
  2 s the menu counts as open, then closes:
  - The open window is `TES4Polyfill.MenuFrame()`, the gate on a bare
    MenuMode body (FO3 CG00's 60→61 runs on it).
  - The close is the custom event `RaceMenuSkipped`. Every converted
    `begin MenuMode 1036` listener registers for it and runs its close body
    (FNV VCG01's 36→40).
- **Later race menus** open FO4's remake (mode 1), with no sex box: FO3's
  vault exit, FNV Doc Mitchell's "change anything?".
- **Sex boxes answer themselves.** `message_menus.sex_buttons` reads the
  script: a `GetButtonPressed` variable whose `== N` branches run
  `player.SexChange male`/`female`. On FO4 that script's only box becomes
  `TES4Polyfill.SexButton(male, female)`, the button for the player's sex.
  Sites: FO3 CG00SCRIPT; FNV's CG00SCRIPT and CG00ScriptNV (FO3 leftovers)
  and VCG01SCRIPT (dead in vanilla).
- **Kept:** FNV's 6 dialogue `SexChange` lines (a story sex change) still
  run `TES4Polyfill.SetSex`.
- **Retired:** the helper's `TES4ChooseSexMessage` (0xB00, not reused).

**Drift.**
- The look is chosen before the birth (FO3) or before Doc Mitchell's (FNV),
  and the Reflectron never opens.
- FO4's later remakes cannot change sex; FNV's Doc redo could.

**Played (2026-11-17, FO3, the laptop's story cases).** Both sexes pass
`tests/story/fo3_opening`: FO4's movie (T twice skips it), the mirror,
Nate or Nora confirmed, the sink left, then CG00's birth with that sex's
lines (Dad's "It's a boy?" 0001F386 / "It's a girl?" 0001F385, Catherine's
0005EDD7 / 0005EDD8), the name, the skipped race menu (stages 60 to 100),
and CG01's "Walk to Daddy" for that sex. The run's cases and harness steps
are in [fo4_story_tests.md](fo4_story_tests.md#cases). FNV is built,
not yet played.

## <a id="music"></a>Music (built 2026-10-19, played 2026-10-21)

**How FNV plays music.** FNV plays its music through audio markers: 572
placed references to the engine's marker 0x23, with MMRK set. Each names a
media location controller (ALOC, 89) over a radius (XRDS) with two layer
boundaries (MNAM, NNAM).

- A controller picks media sets (MSET, 140) by the player's standing with
  a faction (neutral, ally, friend and enemy sets), plus location sets and
  battle sets.
- A set is one of four types:
  - battle (32): one loop;
  - location (81): low, mid and high stems by distance from the marker,
    day and night;
  - dungeon (23): explore, suspense and battle loops;
  - incidental (4): random one-shot sounds.
- A cell's own music type (XCMO, a MUSC) is mostly one of FNV's defaults
  (no music 159, dungeon 63, explore 35, public 26, base 9). Those name
  folders FNV ships no files for, so in FNV they play nothing.

**How FO4 plays music.** FO4 plays a music type (MUSC): flags, priority,
fade and a track list (TNAM) of tracks (MUST). A track is a single file
(ANAM, `data\Music\...wav`, read as .xwm), a palette or silence, chosen
by conditions. Fallout4.esm's explore tracks test day as `GetCurrentTime`
>= 6 and <= 20, and night as < 6 or > 20. Vanilla tracks carry no
duration.

**The mapping** (`fo4_import/spike/music.py`):

- <a id="music-standing"></a>**Controllers (2026-11-30, not played).** A
  controller's NAM1 says which list plays while nobody of its faction (RNAM)
  is near (neutral, enemy, ally, friend, location or none); with one near,
  FNV takes the list of `GetFactionReaction(faction, PlayerFaction)`
  (`MediaLocationController::Update`). It rotates through the list. FO4's
  music type cycles the tracks of the whole list, and a reaction with a list
  of its own plays its tracks under `GetFactionCombatReaction` (the same
  four values), the others not under those. Whether a member is near is not
  tested. Its battle sets are [battle music](#battle-music);
  `musCtrlAAAntiMusic` has only those and plays silence outside a fight. Each
  controller has a music type of its own, though two play the same sets,
  since its type also says whose battle music plays.
- **Location sets (2026-11-30, not played).** FNV plays one stem at a time:
  the enabled one of the smallest boundary still over
  `100 * (distance / radius)^2` (`MediaSet`; day JNAM, KNAM, LNAM, night
  MNAM, NNAM, ONAM, mostly 100, 66.6 and 33.3). So each boundary is a zone
  of its own, of radius `R * sqrt(boundary / 100)`, over the wider ones, with
  a day track and a night track. FNV's day runs from midway through its
  climates' sunrise to midway through their sunset, 7:00 to 19:00 in the
  Mojave (tested as 6:00 to 20:00, vanilla's own, until 2026-12-31). Only the
  stems' crossfade in step is lost.
- **Dungeon sets and music types.** A dungeon set plays its explore loop.
  A MUSC naming a file plays it; one naming a folder plays its files in
  turn (a Cycle Tracks type of single tracks, as Fallout4.esm's MUSDungeonA);
  one whose file or folder the game doesn't ship is silence. FNV ships no
  default folders (`dungeon\`, `public\`, `base\`, `explore\`), so its default
  types stay silent; FO3 ships them, and 237 FO3 interiors play them
  (DefaultDungeon 174, DefaultPublic 34, DefaultBase 20, Tranquility Lane 7).
  FNV's `TenpennyLobbyMusic` names a `.wav` neither game ships: silence.
- **Interiors.** An interior's music (XCMO) is its audio marker's outer
  stem, else its MUSC's. Every built interior has exactly one marker.
- **Outdoors.** Each audio marker becomes a music region: a 16-sided
  polygon of its radius, with the sound entry (RDAT type 7) naming the
  music (RDMO). Every cell it reaches lists it (XCLR), and the narrowest zone
  is heard ([below](#music-zones)). The worldspace's music (ZNAM) is its own ZNAM's, else
  the default music (DOBJ DATA slot 9, DefaultExplore in both games), read
  from the source plugin since the export drops WRLD ZNAM and DOBJ. FNV's
  `explore\` isn't shipped, so FNV stays silent between zones as before;
  FO3's 32 worldspaces play explore music (25) or their own (7).
  Exterior cell XCMO (FO3 107, mostly Tranquility Lane) is not written.
- <a id="music-switches"></a>**Markers a script turns on and off (not
  played).** A music region has no on and off, and a track's conditions are
  only tested when a track is picked (`BSIMusicType::DoPlay` 0x590e60), minutes
  apart. So an outdoor marker that starts disabled, has an enable parent, or
  whose EditorID a script names is placed as an XMarker on its own FormID
  instead (`fo4_import/spike/music_markers.py`), and scripts and parents switch
  that. A start-game quest per plugin with such markers, `F3NV_MusicMarkers`,
  tests every 2 s which enabled one is nearest to the player and adds its
  music type (priority 75: over the regions' 80, under combat music's 8), the
  stem by distance as the regions have it. A mod that gives its master's marker
  a parent does the same to it, on a copy of its FormID, and shrinks the
  master's music region to a radius of 1. A master's marker that a mod only
  names in a script stays a region, as does an interior's. Of 120
  exports five have any, 16 markers: The Frontier's battle music (11), Dry Wells
  Reloaded swapping the town's music for a battle's (2), and one each that
  Functional Post Game Ending (`00167796`), New Vegas Bounties II (`001676FD`)
  and Into the Deep turn off or on with a parent.
- **Files and sources.** Music files convert to `Data\Music\FNV`
  ([in stereo](#music-files)). Media sets, controllers, markers, worldspace music and the
  default objects are read from the source plugin (the export does not
  decode MSET, ALOC, WRLD ZNAM or DOBJ).
- **Region music.** No FNV, FO3 or DLC region has any (RDMO), so there is
  none to convert.

FalloutNV.esm: 279 music types (185 of places, 94 of battle), 199 tracks on
150 files, 292 music regions and 22 battle regions. Fallout3.esm: 7 place types
and one battle type. Counted by running the converter's music step alone over the export.

### <a id="music-zones"></a>Music zones leave the ambience playing (2026-12-31, not built or played)

A region's entry has a priority and an override flag (RDAT). With the flag set, the
engine drops the same kind of entry of every region of a lower priority in
that cell, its sounds and its music alike: Fallout4.esm sets it only where a
region means to replace the ambience. Our zones set it to put a town's music
over the desert's, so every outdoor sound region under a zone went silent:
2,464 of the 17,201 outdoor cells with a region in the built FalloutNV.esm
([#876](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/876)).

No zone sets it now. All the types of the zones around the player are then on
the engine's music stack together, and the lowest priority number plays, so
the order is in the types (`music.ranks`): 80 for a zone over no other, one
less for each wider zone of other music it lies over, to 76. Script-switched
markers keep 75 and the worldspace's own music is 90. FalloutNV.esm: 4 types at 76, 12 at 77,
34 at 78, 48 at 79, 77 at 80.

### <a id="battle-music"></a>Battle music by place (2026-12-31, not built or played)

**FNV** picks the music of a fight by place
(`MediaLocationController::Update`, `falloutaudiomedia.cpp:753`): a dungeon
set already playing turns to its own battle loop; else one of the
controller's battle sets (GNAM); else one of those of the region there
(RDSB); else none. **FO3** plays its default battle music, a random file of
the `Battle` folder, everywhere, and as the fight ends the file of the same
name in `Battle\Finale` (0x8e1010 of the Steam exe puts `\finale` before the
file's name). **FO4** has one combat music type, default object 8
(`MUSzCombat`), which its combat manager adds and removes.

- **The records** (`spike/battle_music.py`). Each controller and each region with battle music
  has a battle type, and so has the default: FO3's folder, silence for FNV,
  which ships none. A battle type copies `MUSzCombat`'s flags, priority (8)
  and ducking, with the 3 s fade of all 32 FNV battle sets. A place type
  belongs to its controller, or to the battle region of its cell where the controller
  has none. Outdoors, where the worldspace's own music plays, 22 regions
  carry a copy of it naming their battle music (`exterior_spaces.py`).
- **The list.** One form list a plugin, `FNV_BattleMusic_<plugin>`, has each battle type
  followed by the place types it plays over. Only battle types have priority 8.
- **The DLL** (`fo4_condition/music.cpp`). `F3NV.dll` reads the lists of the converted
  plugins. As a fight's music starts (0xED240A, 0xED357C) it takes the listed place type of the
  lowest priority number on the music stack and puts its battle type
  in default object 8, which the stop, the clear and the two checks of "is
  this combat music" read as well. With no listed type on the stack it puts
  `MUSzCombat` back, so the Commonwealth is as it was. A save made in a
  fight starts that music while it loads (0xED471F), before any place's is on the
  stack; that start is dropped and the manager's next look, a second later at most, starts it.
  Each choice is a line in `F3NV.log`.
- **Without the DLL** `MUSzCombat` plays in every fight, as before.

Records alone cannot do it: a track's conditions could test the place, but one
type has one track list for every plugin, and a mod's places would each need
the game's own type changed. FalloutNV.esm's interiors: 359 play a
controller's battle music, one a region's, 28 the silent default.

### <a id="battle-tracks"></a>A battle track: intro, loop, outro

FNV's battle set has a loop (NAM2, at NAM8 dB), an intro and an outro sound
(HNAM, INAM). The intro plays over the start of the loop, the loop repeats
from the end of the intro, and the outro plays as the fight ends.

FO4's track has all three: a file, a loop inside it (LNAM: begin, end, count)
and a finale file (BNAM) which starts at the next cue point (FNAM) after the type is
removed. So our file is the loop with the intro mixed over its start, as long
as intro and loop together; the loop runs from the intro's end to the file's;
the finale is the outro; cues are a second apart. The jump back is
made within 50 ms of the end, so the file goes on for half a second past it.
The seam is exact in all 40 FNV loops made so. FNV plays most place music
at -6 dB, its 32 battle sets at -10 and the battle loops of the eight dungeon sets with
an intro at -2.5. Ours has place music at full level, so those are written at
-4 and +3.5 dB, and a file that would clip is turned down as a whole. The
other 15 dungeon sets' battle loops have no intro or outro and play as plain
tracks.

FO3's files play whole, each with its finale.

### <a id="music-files"></a>Music is stereo (2026-12-31, not built or played)

Every sound went through the voice step, which makes one channel, as the lip
generator needs. FNV's and FO3's music is stereo, and so is Fallout 4's: 48
kHz at 48 kbps. `spike/stereo_files.py` now makes music in that form
([the encoder's setup](fo4_ck_replacements.md#xwma-stereo)), and makes again
any one-channel file an earlier build left. A DLC or mod that plays music its master
ships uses the master's file (`master_copies.master_music`): each New Vegas
DLC had 31 to 39 copies, 29 to 37 MB. Songs, ambience and interface sounds
are made the same way when [they play in both ears](#sounds-all-around); New
Vegas's songs need [its loose files](fo4_radio.md#stereo-songs).

## <a id="placed-mines"></a>Placed mines (built 2026-10-19, played 2026-10-21)

FNV arms a mine as a PGRE reference on a projectile (PROJ). FO4 does the
same with its own mine projectiles (Fallout4.esm: 395 PGREs, 340 of them
`FragMineProjectile`). The export now writes PGRE like any placed reference;
before, it was an unknown record type. The cell build reads PGRE with REFR,
and `pack_refr` writes the record type it is given.
`fo4_import/spike/mines.py` takes the FNV weapon that throws the projectile
(WEAP DNAM), converts it through the replacement table, and places the FO4
weapon's projectile (WEAP FNAM, byte 29).

**Regression fixed 2026-11-05.** No placed mine was written in any whole-map
build after 2026-10-24 (FalloutNV.esm: 174 references, `skipped PROJ: 174`;
the user found Primm's mines gone). On 2026-10-24 the mine entries moved into
`data/replacements.json` in `stats` mode, which writes a copy of the FO4 mine
under the build's own FormID. `Mines` looked the projectile up among
Fallout4.esm's weapons only, so every mine projectile was "left out: its
weapon is not a Fallout4.esm one". `Equipment._write` now records each
written weapon's FNAM projectile (`Equipment.fired`), and `Mines` reads it
when the weapon is the build's copy. Table entries: frag mine →
`fragMine`, bottlecap mine → `BottlecapMine`, powder charge → `fragMine`
(FO4 has none). Two FNV items naming the same `item` target used to keep
only the last one (`replacements.items`); both now get it.

Region: 11 frag mines at the Powder Ganger camps. Whole game: 174 placed
(frag 131, powder charge 33, bottlecap 3). The 7 C4 charges at Hoover Dam
were left out, because no converted weapon threw their projectile; C4
converts since the thrown weapons (built 2026-11-06, not deployed;
[thrown weapons](fo4_thrown_weapons.md#built)).

**C4 at Hoover Dam.** C4 converting was not enough: no weapon's DNAM names
the charges' projectile (0014C65C), so they were still left out. From
2026-11-29 they took the projectile of their Default Weapon (PROJ DATA,
`WeapNVC4PlasticExplosive`), and with it thrown C-4's fuse: all 7 went off by
themselves 15 s after Oliver's compound loaded. They are mines of their own
(proximity 100, timer 3 s, as a frag mine).

**A projectile no weapon throws flies its own copy (built 2027-01-01, not
played; [#965](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/965)).** Its
Default Weapon is only what disarming it gives. Of 840 placed mines in both
games, their DLC, YUP and the Unofficial Fallout 3 Patch, the 7 above are the
only ones. Zeta's scripts place another: an overloaded terminal is swapped for
`dlc05AlienControllerMine`, which looks like the terminal and goes off at 256
units; it came out as a plasma mine at 100.

An unlisted lobber that waits for somebody near it, or for a detonator, is of
the kind `mine` and stands in for a frag mine, not a grenade
([kinds](fo4_weapon_routes_plan.md#projectiles)): Zeta's cryo mine could not
be disarmed (a grenade's flags 0x6, a mine's 0x66).

**No converted weapon (not built,
[#683](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/683)).** Two
projectiles that scripts place were still left out: Private Crenshaw's grenade
(`VMS08GrenadeFragProjectile`, no weapon at all) and Point Lookout's methane
bubble (`DLC04MuckProjectile`, its launcher is not converted; 18 script errors
in one test run). They now fly the copy of their kind's stand-in, as a gun's
projectile does ([projectile copies](#projectile-copies)). The bubble names no
explosion; its [destruction data](#shot-projectiles) sets off the gas.

## <a id="weapon-mods"></a>Weapon mods (built 2026-10-22, not yet played)

`spike/weapon_mods.py`. FNV keeps a mod's effect on the gun, not the mod:
WEAP's slots `WMI1`-`WMI3` name an IMOD, and DNAM gives each slot an effect
and a value (offsets 140 and 152; xEdit's `wbModEffectEnum`). FalloutNV.esm:
35 guns name all 50 IMODs; 9 IMODs sit on two guns, 2 of them with
different values (the recycler: 1 shot on the RCW, 3 on the recharger
pistol). So each (gun, slot) becomes its own OMOD. The export dumps IMOD
as sizes only, so names, models and the slot data are read from the
plugin.

- **The item.** An IMOD becomes the loose mod: a MISC on FNV's FormID
  with FNV's name, model, value and weight and `ObjectTypeLooseMod`, as
  vanilla's 1,481 loose mods. It converts wherever FNV puts one
  (containers, leveled lists, vendors, placed in the world), and the
  test chest holds one of each.
- **The recipe, locked.** The workbench lists a weapon mod only through a
  recipe (COBJ, no bench keyword, as all 1,481 vanilla mod recipes). With
  none, a converted gun showed its Ammo slot but none of its FNV mods,
  carried items or not (played 2026-10-22). With a recipe taking the loose
  item, which no vanilla COBJ does (0 of 1,273), each mod showed both a
  build and an attach entry (played 2026-10-22). So a recipe has no
  components and one condition, `HasPerk FNV_WeaponModFound` ("Mod Item"),
  a hidden perk no one holds, as vanilla's perk-gated recipes lock a mod.
  A carried mod item is expected to fit it all the same, as Fallout 4 lets
  a loose mod past its recipe's perk requirements (built 2026-10-22, not
  yet played). FNV's mods are never crafted. A mod
  replaced at the bench comes back as its item (`LNAM`).
- **Which gun takes it.** Each converted gun gets its own
  mod-association keyword (`FNV_ma_<gun>`, KYWD type 5 as vanilla's 163
  `ma_` keywords), which its FNV mods target (`MNAM`); its vanilla `ma_`
  keywords go, so a converted gun lists only FNV's mods (FNV guns took
  only their own). This applies to every gun copy, mods or none. Weapons used
  as FO4's own record (`item` in the table) are not copies, so FNV mods
  attach to nothing there. The 9mm pistol was one until 2026-10-22, when
  it became a copy of the 10mm (`stats`), as did the laser pistol.
- **Where it attaches.** By effect, at the point vanilla gives that part
  (`POINTS`): capacity at the magazine (else the barrel, as a tube
  magazine, then the receiver: the railway rifle and double-barrel
  shotgun have no magazine point), zoom at the scope, silence at the
  muzzle, spread, projectile speed and split beam at the barrel, weight at
  the grip (stock), the rest at the receiver; the first in that list that
  the gun's record (`APPR`) or default parts offer and no earlier slot of
  the gun took. The .357 revolver's condition mod takes the receiver, so
  its long barrel's damage goes on the barrel; the service rifle's forged
  receiver goes on the barrel behind its springs. <a id="spare-points"></a>A
  mod whose own points are all taken or not offered goes, once the gun's
  other mods have theirs, on a free one of the muzzle, grip, barrel,
  receiver and magazine (`SPARE_POINTS`;
  [#1041](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1041), not
  played). Before, five guns could not take a mod of theirs: the Minigun's
  damped subframe (its high-speed motor holds the barrel), the Holorifle's
  advanced calibration, Gun Runners' Arsenal's Tri-beam high-capacity
  terminal, the Red Glare's far-sighting mod (V.A.T.S., which has no FO4
  effect) and the B6P9's suppressor (Weapons of the New Millenia).
- **What it copies.** The FO4 gun's own part of that kind (its `ma_`
  keywords in the part's `MNAM`): its largest magazine, its scope (night
  vision first when FNV's has it) or its suppressor (`HasSilencer`), lowest
  FormID on ties. The copy keeps the part's model, attach slots, includes
  and its keyword, bool and form properties (the scope's overlay, the
  suppressor's quieter projectile) but not its numbers, which are FO4's
  balance. Without such a part it copies the gun's default part at that
  point whole, since installing it removes that part; without one, no
  model.
- **The effect** (FNV's semantics checked against the wiki dump):

  | FNV effect | FO4 properties |
  |---|---|
  | Clip capacity +A | `AmmoCapacity` ADD A |
  | Damage +A | `AttackDamage` ADD A |
  | Weight −A | `Weight` ADD −A |
  | Spread −A | `AimModelMin/MaxConeDegrees` MUL+ADD −A ÷ FNV's spread (DNAM 16): the 10mm laser sight halves both cones |
  | Rate of fire +A (a fraction) | automatic: `Speed` MUL+ADD A (vanilla's faster automatic receivers); else `AttackDelaySec` MUL+ADD −A ÷ (1 + A) (vanilla's hair trigger) |
  | Split beam A | `NumProjectiles` ADD A, `AttackDamage` × 1 ÷ (1 + A): A + 1 beams sharing the damage, as FNV's engine does |
  | Zoom A (the scope's FOV, degrees) | `HasScope`, `ZoomData` the vanilla preset nearest (night vision ones when FNV's DNAM Flags2 0x1000), `ZoomDataFOVMult` 70 ÷ A (FO4's default world FOV, so the view is FNV's A degrees), keywords `HasScope`, `dn_HasScope`, `dn_HasNightVision` |
  | Silence | `SoundLevel` Silent, keywords `HasSilencer`, `s_20_Silenced` (a sound keyword, type 6), `dn_HasMuzzle_Suppressor`: what the 10mm's suppressor adds; a copied suppressor also keeps its projectile override |
  | Max condition, ammo regeneration, projectile speed | none: FO4 has no item condition yet ([drift](fo4_drift.md#candidates)), no ammo regeneration, and no projectile speed property; the mod installs with no effect (counted) |

  A FormID property's second value is vanilla's (440 on keyword ADDs,
  441 on ZoomData), as is a bool's (1).

FormIDs are hashed from FNV's (`FNV weapon mod` and `FNV weapon mod
recipe`: the gun's FormID and slot; `FNV weapon mod lock`: its EditorID; `FNV weapon mod keyword`: the gun's),
so nothing else moves. Tests: `tests/test_fo4_weapon_mods.py`.

Goodsprings to Primm (2026-10-22): 44 mods and recipes on the region's
guns, every slot placed, all 50 loose items; 8 of the 44 have no FO4
effect (condition 4, projectile speed 2, ammo regeneration 2); FO4Edit
check 0 errors. The varmint rifle (on the pipe rifle) takes the pipe
rifle's drum magazine (+3), its zoom scope (night vision preset, 15°)
and its silencer.

## <a id="weapon-criticals"></a>Weapon criticals and AP cost (built 2026-10-29, not yet played)

A converted weapon is a copy of an FO4 weapon, so it carried that weapon's
critical data and V.A.T.S. AP cost; the export did not carry FNV's
([export](../commentary/fo3fnv_export_records.md#weapon-criticals)).
`spike/weapon_vats.py` now writes FNV's onto every copy (FNV stats on an FO4
gun, and FNV guns on their own mesh):

- **AP cost** (DNAM 112): FNV's own on the 203 of 261 weapons with "Override
  - Action Points" (13 to 25 for most guns); the other 58 (creature guns,
  fists) take their class's `fActionPointsAttack*` setting (unarmed 22, one-
  and two-hand melee 15 and 30, pistol 20, rifle 25, handle 20, launcher 40,
  grenade 35, mine 10, thrown the engine's default).
- **Crit Damage Mult** (CRDT 0): FO4 multiplies a critical hit's damage by it
  (the CK's definition; 251 of Fallout4.esm's 252 weapons use 2.0); FNV adds
  its Critical Damage, so the multiplier is (damage + critical damage) /
  damage. FNV: 117 weapons double (2.0), 46 add nothing (1.0), the uniques
  between (1.07 to 3.0); 17 with no base damage keep the FO4 weapon's.
- **Crit Charge Bonus** (CRDT 4): FO4's meter fill multiplier (1.0 on 244
  vanilla weapons, 0 to 80 on the rest) takes FNV's Crit % Mult (1 on 150
  weapons, 0 on 19 that never crit, up to 100).
- **Crit Effect** (CRDT 8): FNV's 8 critical effects (on 64 weapons) are
  self spells on the victim: laser, plasma and alien disintegration, two
  flamer effects, the nuke, and two knockdowns (Rex's bite, the Victory
  rifle). FO4's energy weapons carry their own disintegration effects, so a
  weapon with an FNV effect keeps its FO4 weapon's effect and on-death flag;
  one without has none. Drift: the two knockdowns, and FNV effects on a gun
  whose FO4 weapon has none.

FO4's V.A.T.S. meter still works as FO4's; FNV's random roll is the next
section.

<a id="random-criticals"></a>**FNV's random critical roll (built 2026-10-29, not yet played).**
FalloutNV.exe (GOG 1.4.0.525) rolls a critical on every hit, each bullet
of an automatic its own roll, at 0x9B7060: `rand() % 1000` against the
chance x 10. The chance:

1. the base (0x646D80): the CritChance actor value (14) divided by the
   weapon's Fire Rate when it is automatic (Flags1 0x2; a rate of 0 counts
   1), times its Crit % Mult (skipped below 0). No condition term: the
   GECK wiki's `fWeaponConditionCriticalChanceMult` is Fallout 3's;
2. the attacker's perks on entry point 1, Calculate My Critical Hit Chance
   (`ApplyPerkModifiers` 0x5E58F0, with the weapon and the target), then the
   target's on 0x24, Modify Enemy Critical Hit Chance;
3. plus `fVATSCriticalChanceBonus` in V.A.T.S. (5 in FalloutNV.esm; the
   wiki's 15 is Fallout 3's).

CritChance is `fAVDCritLuckBase` + `fAVDCritLuckMult` x Luck (0 + 1 x
Luck), plus abilities: Finesse +5, True Police Stories, Built to Destroy.
FNV's entry point 1 perks: Laser Commander (+10), Set Lasers for Fun (+2,
+4), Ninja (x1.15, melee and unarmed).

FO4 rolls every hit, in and out of V.A.T.S., on its own entry point 1, Mod
Critical Chance, from 0: vanilla Overdrive's `FortifyCritChance25xChemPerk`
adds 25 there (the "Critical Hits Outside of VATS" mod adds Luck x 1 the
same way). `spike/criticals.py` makes the entries of the hidden perk
`FNV_CombatRules` (`spike/combat_perk.py`, which also carries the [weapon
skills](#weapon-skills)):

- **Weapon factors.** Crit % Mult over Fire Rate when automatic, 32
  distinct values in FalloutNV.esm (124 weapons at 1, 19 at 0, the assault
  rifle's 1/8, uniques up to 100). `type_tests` stamps each weapon with
  `FNV_CritFactored` and its factor's keyword (none at 1).
- **The perk** adds, for each factor f (its keyword on the weapon tab; a
  weapon without `FNV_CritFactored` counts 1): Luck x f x
  `fAVDCritLuckMult`, the helper plugin's `CritChance` x f, and f x
  `fAVDCritLuckBase` when it is not 0. Only additions, so FO4's order of
  perk entries (priority, which the CK wiki leaves unclear) cannot change
  the result.
- **FNV's crit chance multipliers** (Ninja's x1.15) become, in their own
  perk, additions of (multiplier - 1) x the same base, by factor; the
  converted perk keeps its rank and weapon conditions. FNV's additions
  (Laser Commander, Set Lasers for Fun) convert as they did.
- **CritChance** is a new helper actor value (`FalloutHelpers.esl`, object
  id 0x81F, appended), so FNV's crit chance abilities and consumables, which
  were dropped for want of one, now convert onto it.
- **Who holds it:** the player (F3NV_NewGame, on a new game and every load)
  and every NPC and creature record the build writes (PRKR added before the
  plugin is written; a templated actor's comes from its template).

FO4's V.A.T.S. meter is gone since 2026-11-29 ([crit meter](#crit-meter)).
In V.A.T.S. the perk adds `fVATSCriticalChanceBonus` (5), as FNV
does after the perks and whatever the weapon's factor; the owner tab tests
`GetVATSMode` not 0, which no vanilla perk uses (not yet played).

<a id="crit-meter"></a>**No FO4 critical meter (built 2026-11-29, not yet played).**
FO3 and FNV have no critical meter: every hit rolls (above). FO4's meter
added banked criticals on top of that roll, and its "CRIT" bar showed in
V.A.T.S. (the user asked for it gone, 2026-11-29). Two pieces:
- **Charge 0.** `combat_feel.CRIT_CHARGE` writes `fVATSCriticalChargeBase`,
  `fVATSCriticalChargeMult` and `fVATSCriticalChargeBonusMult` as 0, so the
  meter never fills. The third is Fallout4.exe's own (in its setting table,
  not in Fallout4.esm), so the build writes it as a new GMST. Without it a
  weapon's CRDT Critical Charge Bonus, which carries FNV's Crit % Mult,
  still added about 1 per V.A.T.S. hit (not built).
- **Not carried: FO3's condition term.** Fallout3.exe multiplies crit
  chance by the weapon's condition tenth (full × 1.0, half × 0.5). A perk
  condition cannot read a weapon's health in Fallout 4
  (`GetItemHealthPercent` gives -1, [condition spike](fo4_condition.md#spike-results)),
  so it would need a keyword on each condition tier mod and a multiplying
  entry after the perk's additions, whose order FO4 does not document.
- **Hidden.** The bar is `BottomCenterGroup_mc.CritMeter_mc` in
  `HUDMenu.swf`, not part of the V.A.T.S. menu (`VATSMenu.swf` has only the
  execute button). `fo4_import/crit_meter` builds `F3NV_NoCritMeter.swf`
  with mxmlc and writes `F4SE/Plugins/CleanroomUI/Menus/F3NV.ini`. From
  that list, CleanroomUI.dll loads the movie into the HUD (Cleanroom UI's
  inject list). The engine sets the meter's visible and alpha itself, so
  the movie hides it as Cleanroom UI's `Look` hides a HUD part: a 0.1-pixel
  mask inside it, put back each frame if it is gone. The masterless build
  installs both files; the release zip carries the built movie
  (`fo4_slim_zip.OUR_MOVIES`).

<a id="requirement-spread"></a>**Requirement spread (built 2026-10-29, not yet played).**
`spike/requirement_spread.py`. FalloutNV.exe's gun spread (0x646910) is a
sum: `fStandingSpreadPenalty` (0.1) unless crouched,
`fUnaimedSpreadPenalty` (0.2) unless aiming, walking 0.1 and running 0.2
divided by the perk-modified move mult, crippled arms 0.2-0.6, then
`fWeapStrengthReqPenalty` (FalloutNV.esm 0.025) per point of Strength short
of the weapon's requirement (WEAP `DNAM` +168) and the same per started 10
points of its skill short of its skill requirement (+200). The sum is then
scaled by the skill and floored at `fMinGunSpreadValue`. The caller
(0x8B0F99) applies Calculate Gun Spread perks and stores it on the actor.
FalloutNV.esm's 217 weapons need Strength 1-10 and skill 25, 50, 75 or 100.

FO4's Mod Cone-of-fire Mult (134) only multiplies, so a shortfall
multiplies the cone by 1 + penalty / `fStandingSpreadPenalty`: FNV's ratio
for a standing, aimed shooter, 1.25 per point of Strength; for the player at
the hip a third of the addition (S 0.3 against 0.1;
[aim and sway](fo4_plan_aim_sway.md#built)). Moving, FNV's ratio is smaller
(drift). Weapons carry
`FNV_StrengthReq_<n>` and `FNV_SkillReq_<n>` keywords (`type_tests`).
`FNV_CombatRules` holds one Multiply Value entry per requirement and band:
Strength exactly n short (owner `GetValue Strength ==`), and skill k steps
short (two owner conditions, under and at least), whose weapon tab also
tests the weapon's skill keyword. That is 176 bands on FalloutNV.esm, each with
an NPC, an aiming player and a hip-firing player entry. They commute with the skill's multiply.

Weapon Handling (entry point 53, Weapon Strength Req) adds 2 to its holder's
Strength in that sum and nowhere else but the weapon card (New Vegas starts at 0
and adds the perk's value, so FalloutNV.esm's Set Value and YUP's Add Value give
the same). Since 2026-12-31 each Strength band asks for `Strength == n` without
the perk or `Strength == n - 2` with it, as two OR pairs (`Perks.strength_help`);
until then the perk did nothing. Not played.

<a id="sneak-attacks"></a>**Sneak attacks (built 2026-10-29, not yet played).**
FalloutNV.exe flags a hit a sneak attack (0x400) when the attacker sneaks
and the living target has not detected it (0x9B7060), then:

- multiplies the critical chance, V.A.T.S. bonus included, by
  `fCombatSneakAttackBonusMult` (100 in FalloutNV.esm): in practice a
  critical hit, except with an automatic of small factor or a weapon that
  never crits;
- multiplies the hit's damage (0x9B73D0) by
  `fCombatDamageBonusMeleeSneakingMult` (the engine's 5; FalloutNV.esm
  leaves it) with no weapon or a hand-to-hand or melee one (animation
  types 0-2, 0x6450C0), else by `fCombatDamageBonusSneakingMult` (2 in
  FalloutNV.esm; the engine's default is 1, and the code reads the plugin's).
  `fDamageSneakAttackMult` is registered but never read.

FO4 multiplies a sneak attack's damage by its own `fCombatSneak*Mult` (guns
2, melee and unarmed 3). `spike/sneak_attacks.py` gives `FNV_CombatRules`:

- the critical part as additions, as Ninja's multiplier folds: the base
  terms by factor and the V.A.T.S. bonus, each x (100 - 1), under owner tab
  conditions vanilla's `FortifySneakAttackBonus2xChemPerk` uses (IsSneaking,
  and GetDetected of the player run on the target equal to 0) plus
  GetIsID Player. GetDetected names the player, so this is the player's;
  FNV's perks' additions (Laser Commander) are not multiplied by it;
- Mod Sneak Attack Mult (18), Set Value: FNV's 1 with a weapon of a ranged
  FNV animation type (its keyword), else 5 (FO4's fists and creatures'
  attacks carry no FNV keyword, and FNV counts no weapon as melee). This
  replaces FO4's 2 and 3 for everyone holding the perk.

<a id="sneak-skill"></a>**Sneak skill (built 2026-12-04, not yet played).**
FO3/FNV hide a sneaking actor on its Sneak skill (FNV adds a level and a
new-player term against the player; the mechanics branch's
`fallout_detection.md`).
Fallout4.exe's detection (0xcc00c0) uses 5 x Agility plus the formless Sneak
actor value 0x37F (read at 0xcc087b), which nothing in Fallout4.esm sets;
perk entry Mod Detection Sneak Skill (57; two tabs, sneaker and detector) is
applied to it at 0xcc08b1. Both games subtract it from a 10–90 perception
term, so the scales match one to one. `spike/sneak_skill.py` gives
`FNV_CombatRules` two unconditioned entries, Add Actor Value Mult: the
helper's Sneak x 1 and Agility x −5. The player and every NPC (their FNV
Sneak is in their PRPS) hide on their FNV skill; a creature on 0, since FNV
reads no creature Stealth byte (`tescreature.cpp` only saves it). Not
converted: FNV's level and new-player terms and its armor penalty.

<a id="barter-prices"></a>**Trading prices (built 2026-12-08, not yet
played; D20).** FalloutNV.exe prices an item of value V from the player's
Barter skill alone (0x649050): buy V × (fBarterBuyBase + fBarterBuyMult ×
Barter / 100), sell V × (fBarterSellBase + fBarterSellMult × Barter / 100),
1.55/−0.45 and 0.45/0.45 in both FalloutNV.esm and Fallout3.esm. Then
`ShowBarterMenu N` (clamped ±100) multiplies buying by 1 − N/100 and selling
by 1 + N/100, the buy side takes perk entry 0x11, and buying never goes below
V nor selling above it (0x72ed00). Fallout3.exe does the same (0x601900,
0x916ef0). Fallout4.exe (0x6c9020, decompiled with `ghidra_decompile.py`)
takes factor = fBarterMax − (fBarterMax − fBarterMin) × x × 0.1, buys at
V × max(factor, 1), sells at V × min(1 / factor, 1), applies Mod Buy Prices
(8) or Mod Sell Prices (60), then floors buying at fBarterBuyMax × V and caps
selling at fBarterSellMax × V. What we write:
- `barter.SETTINGS` (through `combat_feel.fo4_settings`): fBarterMin =
  fBarterMax = 1, so the factor is 1 whatever Charisma; fBarterBuyMax =
  fBarterSellMax = 1, FNV's limits at V. All four are Fallout4.esm GMSTs, so
  no new FormIDs.
- `spike/barter.py` gives `FNV_CombatRules` per side Multiply Value (base),
  Multiply 1 + Actor Value Mult (the helper's Barter × mult / (100 × base))
  and Multiply 1 + Actor Value Mult (the helper's `BarterShift`, 0x82B, ×
  ∓0.01), owner tab GetIsReference Player. A test runs Fallout4.exe's formula
  with these entries against FNV's over Barter 0–100, Charisma 1–10 and
  N −100 to 100 and gets FNV's price.
- `ShowBarterMenu N` converts to `TES4Polyfill.ShowBarterMenu(vendor, N)`
  (a signed or variable N included; the parser now reads `ShowBarterMenu -50`
  as an argument), which sets the player's `BarterShift` to N while the barter
  menu is open and back to 0 after.
- FO3's Master Trader (entry 17, buy × 0.75) maps to Mod Buy Prices; it was
  left out before. An entry-17 condition on FO3's item tab is left out, since
  FO4's second tab on these entries is the vendor: vanilla Fallout4.esm's 26
  barter entries all use Multiply Value on two tabs, and the ones with a
  second-tab condition test the vendor (GetIsID on DN054 Atom Cats NPCs,
  GetInFaction FarmDiscountFaction).

Still FO4's: casino chips (value 0 here) and Caravan money (CMNY) take the
skill factor, where FNV exempts them, because FO4's barter entries cannot
test the item. FNV's per-item rounding (whole caps over 1, else tenths) is
FO4's own, and a Barter above 100 is not capped.

<a id="weapon-poisons"></a>**Weapon poisons (built 2026-10-29, not yet played).** FNV counts an
ingestible a poison when every effect is hostile (MGEF flag 0x4; JIP's
`AlchemyItem::IsPoison`): Tremble, Mother Darkness, Silver Sting, Bleak
Venom and the scorpion poison (and its dummy). FalloutNV.exe's Pip-Boy
(0x95E6F0) puts one on the equipped weapon only when its skill is Melee
Weapons (0x26) or Unarmed (0x2D), else shows `sPoisonNoWeaponMessage`; a
weapon already poisoned is refused (`sPoisonAlreadyPoisonedMessage`, the
exe's "The current weapon is already poisoned."); the weapon holds one
poison (`ExtraPoison`, no charges), spent on its next hit. FO4 cannot coat
a weapon, so these were converted with no effect. Now
(`spike/weapon_poisons.py`):

- the poison item carries one script effect, `F3NV_WeaponPoison`: with an
  equipped weapon carrying FNV's Melee Weapons or Unarmed skill keyword and
  no coat on (any perk of `FNV_WeaponPoisonCoats`), it gives the player the
  poison's hidden coat perk; otherwise FNV's message shows and the item
  comes back;
- the coat perk casts the poison's spell on the actor hit (Apply Combat Hit
  Spell, 51, Select Spell; its weapon tab tests the same keywords);
- the spell is the poison's effects by touch on the victim, whatever FNV's
  range (`attack_spells.poison`: detrimental value effects on FO4's poison
  effects, script effects converted), plus `F3NV_PoisonSpent`, which takes
  the coat perk from the attacker: one hit, as FNV.

Drift: the coat is the player's, not the weapon's, so it stays through a
switch to another melee or unarmed weapon. FNV's confirm box (built, not played): `FNV_WeaponPoisonConfirm`, Yes/No, "Do you want to poison the weapon?" (exe's `sPoisonConfirmMessage` + "%s?"; a MESG has no weapon-name argument); No gives the item back.

<a id="damage-threshold"></a>**Damage Threshold and Damage Resistance (built 2026-10-29, per-pellet DT and armor DR 2026-11-08; not yet played).**
The hook approach is Zoltanite's "Modular Damage Threshold System - F4SE"
(Nexus Fallout 4 mod 109168; credit Zoltanite as its creator; permissions
and our analysis of it in
[research](research/fo4_damage_threshold_reference.md)). Our code and
formula are our own, from Fallout4.exe 1.11.240 and FalloutNV.exe.

FalloutNV.exe (GOG 1.4.0.525) at 0x9B5A30, per hit: DR first, then DT, then
the floor.

1. DR: the target's DamageResist actor value (0x12) / 100, changed by the
   ammo's DR effect, capped at `fMaxArmorRating` / 100 (85 in
   FalloutNV.esm); damage x (1 - DR).
2. DT: the target's DamageThreshold (0x4C), at least 0, changed by the
   ammo's DT effect, less the attacker's perks' ignored DT (entry 58), plus
   the target's DT perks (entry 0x38, 56), at least 0. Only when the
   attacker's weapon has a split-beam mod (weapon mod effect 12) is DT
   divided by its projectile count (0x525B20); a shotgun's pellet is its own
   hit and faces the whole DT.
3. damage - DT, at least `fMinDamMultiplier` (0.2) x the hit as it came.

FO4 instead scales a hit by its resistance curve, `Fallout4.exe+0x6CB2E0`
(actor value, damage, resistance; returns the share that gets through),
called for physical damage at `+0xE38C3D` (the resistance after the
attacker's Mod Target Damage Resistance perks, entry 37; the HitData in r13)
and per damage type at `+0xE3AF4A` (the HitData at [rbx+0x10]). The
F3NV plugin (`fo4_runtime/fo4_condition/damage.cpp`) points both calls at
stubs that add the HitData and jump to `FalloutDamage`, which for physical
damage and EnergyResist returns FNV's share: max(damage x (1 - DR) - DT,
floor x damage) / damage, DT the physical resistance (energy: the target's
DamageResist), DR the target's FalloutDamageResist. Radiation, fire, cryo
and poison keep FO4's curve. It patches a call only while it still calls
the curve, and stays off until `F3NV_NewGame` calls
`F3NV_Damage.SetRules` (FNV's floor and cap, the three actor values) at a
new game and each load.

<a id="dt-bonuses"></a>**DT against one weapon skill (built 2026-11-30, not yet played).** Stonewall
(+5 DT against melee and unarmed) and Hit the Deck (+25 against explosives)
are entry 56 with a weapon tab, which an ability has none of. Both stubs now
pass the HitData in r9 (physical `mov r9, r13`; typed `mov r9, [rbx+0x10]`),
so every resistance call sees its hit, whoever made it: the nine callers
need no wrapper of their own. The target comes from the hit's handle
(+0x44), the weapon from +0x58; an explosion's hit has its weapon there too
(`+0xE375B0` copies the explosion's, +0x5B0). Each such perk becomes an
ability raising one helper actor value per skill (`DTExplosives`,
`DTMeleeWeapons`, `DTUnarmed`, `DTGuns`, `DTEnergyWeapons`, 0x840-0x844),
and `FalloutDamage` adds to the threshold the target's value for the first skill
keyword the hit's weapon carries (`FNV_WeaponSkill...`, for Unarmed FO4's own
[`WeaponTypeUnarmed`](fo4_perks.md#bare-hands), so Stonewall counts against fists
and claws; two creature weapons carry it beside Melee Weapons).
`F3NV_Damage.SetBonuses` gives it the keywords beside the actor values each
session. A hit with no weapon (a fall, a trap) gets no bonus, as in FNV. Dead Money's two
In Shining Armor effects test IsWeaponSkillType of an actor value that is no
skill (2), on the attacker's tab ([below](#dt-attacker)): never true, in FNV or here.

<a id="dt-attacker"></a>**DT against some attackers
([#1036](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1036); not yet
played).** FNV calls entry 56 with the target, the attacker, its weapon
(`blk_009a0000_od.cpp:8819`), the bonus starting at 0: tab 1 is the attacker
and tab 2 its weapon, where xEdit's FNV definitions name them the other way
round. So Honest Hearts' Fight the Power! and Lonesome Road's Marked, which
test the attacker's armor and race on tab 2, give no DT in FNV. YUP moves the
tests to tab 1, and adds a Stonewall effect for a creature's own attacks. An
effect with such a test goes on FO4's Mod Incoming Battery Damage (118), whose
three tabs are the same (owner, attacker, weapon; `+0x2F07140`) and which
Fallout4.esm uses for a power armor frame's core alone. `FalloutDamage`
evaluates it for the target from 0, as FNV does, and adds the result to the
threshold. Marked multiplies, so it stays 0 in both.

<a id="per-pellet-dt"></a>**Per-pellet DT (built 2026-11-08, not yet played).** FO4 resists a
projectile hit's whole shot, then splits it: its projectile hit
(`+0xE37220`) multiplies the projectile's damage by the shot's projectile
count (the weapon instance's firing data `+0x2C`, else the form's), runs the
typed damage (`+0xE387B0`) and the resistances (`+0xE38A00`), then divides
the damage and resisted amounts by that count (`+0xE37484`). So one DT was
shared by all of a shotgun's pellets (DT / 7 each). The plugin now wraps
those two calls (`ShotTyped`, `ShotResist`) and, while they run, takes DT
once per pellet: damage x (1 - DR) - DT x N, which after FO4's split is
FNV's per-pellet rule. N is the instance's count (coin shot 8, slugs 1)
when the gun's own count is over 1 (FalloutNV.esm's 7 shotguns at 7 or
14, the tri-beam and multiplas at 3, a plasma rifle at 5); a gun firing one
projectile keeps 1, so FNV's split beam (laser rifle and LAER, +2 beams)
still shares DT as FNV's 0x9B5A30 does.

<a id="after-threshold"></a>**Ammo and damage perks after DT, and a block's DT
(D29; built 2026-12-09 in code, DLL compiled not linked, not played).**
FalloutNV.exe's armor step (0x9B5A30, `blk_009a0000_od.cpp:8740–8856`)
takes DR, then DT, then multiplies by the round's damage effect (AMEF type
0) and the attacker's Calculate Weapon Damage perks (entry 0), then floors
at `fMinDamMultiplier` x the hit as it came. Ours multiplied before DT: the
ammo mod's AttackDamage property and Mod Weapon Attack Damage (35), which
Fallout4.exe applies to the hit at `+0xE39EFC` (in `+0xE39D20`, before the
resistance call). 20 damage x 1.5 against DT 15 was 15 in ours, 7.5 in FNV.
Rather than move the multipliers (FO4 applies 35 to every damage type), the
plugin multiplies the DT by the same factor m and divides the floor by it:
damage x (1 - DR) - DT x m, at least floor x damage / m, which is
m x (hit x (1 - DR) - DT), at least floor x hit, FNV's result.

- m comes from FO4's own perk evaluation (`HandleEntryPoint`, `+0x618860`)
  of Mod Ricochet Damage (45) on the attacker, with the hit's weapon instance
  and target, the arguments `+0xE39D20` gives 35: f(1) − f(0), so an Add
  Value (Lonesome Road's Camaraderie +5, which commutes with DT) adds nothing.
  Fallout4.exe's entry table (`+0x2F07200`, its argument counts set by the
  static initializer at `+0x8A3EF`) gives 45 three arguments under the same
  tab names as 35 (owner, weapon, target); every 3-argument entry with those
  tabs is called somewhere, 45 only under hit flag 0x80000 (`+0xE39FA1`,
  `+0xE3B0C1`), a ricochet, which needs a Mod Ricochet Chance (44) perk
  (`+0xE44930` asks the actor hit whether it has entries for 44, then rolls
  44 at `+0xE44BAD`). No converted perk maps to 44.
- `spike/perks.py` writes each FNV entry-0 effect twice, on 35 and on 45
  (FNV only; `ENGINE_TABS[45] = 3`). FalloutNV.esm: 40 effects on 26 perks.
- `spike/armor_step.py` gives `FNV_CombatRules` one 45 entry per round with
  a damage multiplier whose ammo mod was made, Multiply Value by FNV's value
  on a weapon tab `HasKeyword` of the round's mod keyword
  (`ammo_mods.marked`, which `condition.py`'s wear rows now share).
  FalloutNV.esm: 45 rounds carry one, 44 of them in a gun's multi-ammo list
  (hollow points 1.75, energy cells 1.25/1.5/0.85, the bean bag 0.05).
- m applies only to physical damage, and only to a hit with a weapon and an
  actor attacker where `+0xE39D20` applied 35 (not on its flag 0x40000 with a
  weapon of type 9). Converted guns write no damage types (DAMA is dropped),
  so energy weapons' damage is physical too; FO4 resists typed damage before
  35 is applied, so typed damage needs no factor.

A block: FNV adds `fBlockSkillBase` + `fBlockSkillMult` x the blocker's base
Melee Weapons (blocking a weapon with a one- or two-hand melee weapon) or
Unarmed (against no weapon, or blocking with a hand-to-hand weapon), else
the base alone, to its DT; a blocker with no weapon blocks nothing against a
projectile or a weapon that is not melee (FalloutNV.esm: 5 + 0.3 x skill).
`FalloutDamage` adds the same when the target blocks (`+0xCA6820`, as
`+0xE38A00` reads it) with the hit's source (its projectile, else the
attacker) in its cone (`+0xEF2F90`, FO4's own block test). FNV's weapon is
the hit's weapon carrying an FNV animation type keyword; FO4's fists and
creature attacks carry none, which FNV counts as no weapon. FO4's own
blocked share is set to 0 for everyone holding `FNV_CombatRules` (Mod
Percent Blocked, 39, Set Value 0), since FNV takes no share off a block.

`F3NV_NewGame` hands the block settings, the two skills and FNV's 14
animation type keywords to `F3NV_Damage.SetArmorStep`, which also turns the
factor on; a Fallout 3 build has none of these properties and never calls
it. Fallout 3 differs ([damage page](../reference/fallout_damage.md#fallout-3)):
no DT, so nothing to reorder; a block cuts 70 % (25 % unarmed), still FO4's
blocked share. Not built: FNV's weapon resistance-type step after the floor;
FNV's multi-round branch (× (1 − DT ÷ rounds)).

The data:

- FO4's DamageResist carries FNV's DT: armor's rating is its DT (FNV
  armor: 203 with DT; FO3 armor has no DT field, so 0: [below](#fo3-armor-dr)), and
  FNV's DamageThreshold actor value is renamed to it, so DT abilities (20
  spells, creatures' among them) and consumables (Whiskey and the other
  `IncreaseDamageThreshold` items) convert onto it; they were dropped.
- FNV's DamageResist (a percentage) is the helper's new
  `FalloutDamageResist` (0x820): Med-X's and Psycho's DR effects are copies
  of FO4's DR effects on it, and converted scripts and conditions reading
  DamageResist read it. FNV adds armor DR to DamageResist too (the wiki:
  the rebreather, scientist outfit and Vault 11 jumpsuit give DR, not DT).
  9 FalloutNV.esm armors carry DR. The 6 with FNV's DNAM (DT beside it:
  Dam war trooper DR 20, Tesla power armor FX 40, trenchcoat 5, Gannon's
  doctor outfit and the rebreather 3, Vault 11 suit 1) take an armor
  enchantment (built 2026-11-08, not yet played):
  Constant Effect on Self, as all 28 Fallout4.esm armor enchantments, raising
  FalloutDamageResist by the DR. The 3
  with FO3's 4-byte DNAM take it the same way (below).
- <a id="fo3-armor-dr"></a>**FO3 armor's DR is DR, not DT (2026-11-24,
  after play: the Vault 101 officers were very hard to kill; not yet
  built).** Fallout 3 has no Damage Threshold: its ARMO DNAM is the DR
  alone (int16, x100), and FO3's hit is damage x (1 - DR). We wrote that
  DR as the FO4 armor rating, which the damage plugin reads as DT, so a
  percentage was taken off as flat points. The officers wear
  `ArmorVault101Security` (DR 12) and `ArmorVault101SecurityHelmet` (DR 3):
  FO3's BB gun (4) does 3.4 a hit, ours did max(4 - 15, 0.2 x 4) = 0.8;
  the 10mm pistol (9) 7.65 against 1.8; the hunting rifle (25) 21.25
  against 10. Leather armor (DR 24) and combat armor (DR 32) were worse,
  for the player as for NPCs. Now `_fnv_fields` gives FO3 armor `dt` 0 (the
  FO4 rating and the condition tiers' rating) and its DR as `resist`, the
  enchantment raising FalloutDamageResist that FNV's DR already takes.
  `rating` stays each game's own armor rating (FNV DT, FO3 DR), which
  `NPCs._dressed` ranks an outfit's pieces by. Still open: FO3 armor
  condition lowered its DR; ours lowers only the FO4 rating, now 0. The
  officers' health was already FO3's (Kendall 40, Hannon 35:
  [NPC health](#npc-health)).
- <a id="non-playable-items"></a>**Non-Playable items stay Non-Playable
  (2026-11-27, after play: the Pip-Boy 3000 and Pip-Boy Glove showed in
  NPC loot; not yet built).** FO3/FNV mark an item Non-Playable in its own
  data: ARMO BMDT General Flags (offset 4, after the uint32 biped flags)
  0x40, WEAP DNAM Flags 1 (offset 12) 0x80, AMMO DATA Flags 0x2 (xEdit
  `wbDefinitionsFO3`/`FNV`). Fallout3.esm's `PipBoy`, `PipBoyNPC` and
  `PipBoyGlove` all carry it; the Vault 101 NPCs hold `PipBoyNPC` and
  `PipBoyGlove`. FO4 hides an item from loot and barter by record flag 0x4
  (Fallout4.esm's `Pipboy` 0x21B3B has it, as 237 of its 688 ARMO do); its
  WEAP and AMMO pair it with a DNAM flag (WEAP 0x100000 at 48, all 158;
  AMMO 0x2 after the projectile, all 33). We wrote every copy with record
  flags 0, and the export could not tell: `fo3fnv_export` read BMDT in TES4's
  layout (uint16 biped flags, General Flags at offset 2; since fixed, see
  [slotless armor](fo4_replacements.md#slotless-armor)).
  `equipment.non_playable` reads the bit from the source plugin
  (`_fnv_fields`, beside the other fields the export drops) and
  `equipment.playability` sets record flag 0x4 (a weapon's DNAM flag too)
  on the WEAP and ARMO copies; `Consumables.write_ammo` does the same for
  ammo from the export's `DATA.Flags`. Measured on the sources: Fallout3.esm
  19 ARMO, 50 WEAP, 12 AMMO are Non-Playable, of which the last build wrote
  14, 24 and 7 as playable (follower outfits and guns, the slave collars,
  robot ammo among them); FalloutNV.esm 55, 74, 16, written 48, 40 and 10
  (companions' outfits and weapons, `AmmoCompanion`, the Dam war armors). Fallout3.esm's `PipBoy` itself is a stand-in for
  Fallout4.esm's (`replacements.json`), already Non-Playable.
- <a id="quest-items"></a>**Quest items stay with the player
  ([#314](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/314), 2026-12-25;
  selling and storing refused in both games on the 2026-12-26 build).** FO3/FNV mark the item itself, with record flag
  0x400: the player cannot drop, sell or store it, `RemoveAllItems` and
  `RemoveAllTypedItems` leave it, and it weighs nothing. A quest chem is still
  used up. `SetQuestObject` changes the flag in play.
  - **Which:** FalloutNV.esm marks 252 (179 MISC, 52 KEYM, 9 ARMO, 8 WEAP,
    3 ALCH, 1 BOOK), Fallout3.esm 87 (57 MISC, 21 KEYM, 5 WEAP, 3 ARMO,
    1 BOOK); the DLC and mods have more (The Frontier 228).
  - **Fallout 4** has the same rules for an item a quest alias holds, and
    asks `BGSInventoryItem::IsQuestObject` (`0x34A020`, 14 callers). None of
    its own ~4,000 items has bit 0x400 and xEdit names no meaning for it, but
    the record loader (`0x2F8EC0`) copies it into `TESForm::flags`.
  - **Built:** the converter writes 0x400 on WEAP, ARMO, MISC, KEYM, BOOK and
    ALCH (`records.quest_item`; `equipment.record_flags`), and `F3NV.dll`
    (`quest_items.cpp`) redirects four calls of that test, so a flagged item
    answers yes: the Pip-Boy's drop (`0x347F28`), the barter list
    (`0xA4F2C1`), putting into a container (`0x103E211`) and `RemoveAllItems`
    on the player (`0x505F44`). The refusal is the game's own message.
  - <a id="quest-items-remove-all"></a>**`RemoveAllItems` with no container (2026-12-26, compiled, not played).**
    `0x505E40` asks the test only when it has a container to move things into. With none
    it calls `0x34DB50`, which clears the whole inventory, so the first build lost the
    quest item in both games. That call (`0x505EBA`) is redirected: a player holding a
    flagged item loses the rest one by one, through the reference's own `RemoveItem`
    (vtable +0x368), and keeps, as in FNV (`0x4CE380`), quest items and items that are not
    playable. A player holding none is cleared by the game as before. 11 script lines
    empty the player this way: 4 in FalloutNV.esm, 5 in Fallout3.esm, 2 in
    Anchorage.esm. The three other callers of `0x34DB50` are left alone.
  - **The test itself is not detoured:** the game asks it after using a chem
    too (`0x34D860`), and Old World Blues' quest chem `Implant GRX` would
    never run out.
  - **In play:** `SetQuestObject` is `F3NV_Extender.SetQuestItem`. The game's
    save keeps only bits 0x10860 of an item's flags, so the change goes in our
    co-save (record `QITM`). `IsQuestItem` reads the same flag; it used to
    read a placed reference's Persistent bit. On an actor (NVWillow's 31
    calls, YUP's 6) the flag means something else and the call stays a note.
    All 34 of Fallout 3's calls and New Vegas's 7 name items.
  - **Limits:** a scripted `RemoveItem` takes a quest item, as in FNV. A
    weapon or armor workbench does not ask the test, so scrapping there is not
    blocked.
  - <a id="quest-item-releases"></a>**Games saved before this.** There
    `SetQuestObject <item> 0` did nothing, and its script does not run again,
    so the item would stay undroppable. `spike/quest_item_releases.py` finds,
    for each such call, what a save still shows once it has run: the stage
    whose result script it is; the quest its branch needs completed; the dead
    actor of an `OnDeath`; else a stage, completed objective or variable (of a
    quest or a persistent reference) the same pass sets and that no script of
    the plugin or its masters sets without releasing the item. Each plugin
    gets a start-game quest (`F3NV_QuestItemReleases`) that checks its rows on
    every load and calls `F3NV_Extender.ReleaseQuestItem`, which leaves alone
    any item `SetQuestItem` was called on (the co-save has its state). An item
    some script makes a quest item again gets rows only when that line can not
    come after the release (Moira's library holotapes: her line needs
    `MS03c3` 0, the release sets 4).
    - <a id="new-quest-old-save"></a>**A start-game quest an update adds
      starts in an existing save.** Loading a save (`0xC00AB0`) runs
      `0x800230` over every quest: one with Start Game Enabled (flags `0xF4`,
      bit 0x10) and no change record in that save (`0xBECA40`) is started. It
      asks quest by quest, not whether the plugin is new. From the
      disassembly; not seen in play.
    - **Count.** Of 165 item calls in the ten sources compared, 159 release
      (6 set 1). 122 leave a lasting proof. 8 leave a variable that later
      moves on, so a save made after that shows it only through the item's
      other calls: The Pitt's concealed pistol and switchblade (4, taken from
      the player by the same script), the Van Graff armor (New Vegas and
      Goodies; stage 100 or 200 ends that quest) and the two Bitter Springs
      books (YUP; the quest's completion releases them). 29 leave nothing: 21
      buttons of NVWillow's menus (press the button again), the same Pitt
      items in 2 more scripts (4, taken from the player too), two of the eight
      endings with the android component (stage 200 releases it when the quest
      closes), the Soil Stradivarius when Agatha dies before her quest
      starts, and Caleb McCaffery's hat (YUP). Those items stay quest items.
- <a id="npc-fists"></a>**NPC fists hit as FO3/FNV's (2026-11-24, after
  play: the Vault 101 officers put their batons away and fought with
  fists; not yet built).** FO4 rates an NPC's weapons by damage, and a
  converted NPC's fists were FO4's: HumanRace's unarmed weapon
  (`UnarmedHuman`, WEAP DNAM base damage at offset 67) does 8, plus the
  UnarmedDamage actor value (0x2DF). The officers' baton is FO3's 4,
  2.12 after the weapon skills perk at Melee 6, so fists won. FalloutNV.exe
  0x645380 (CalculateWeaponDamage, settings by JIP's addresses) hits an
  unarmed NPC for `fUnarmedDamageMult` (0x11CF810, 0.5) x UnarmedDamage +
  `fDamageSkillMult` x Unarmed / 100, where UnarmedDamage (0x643ED0) is
  `fAVDUnarmedDamageBase` + `fAVDUnarmedDamageMult` x Unarmed. Both plugins
  set those to 0.5, 0.05 and `fDamageSkillMult` 0.5 (the exe's own are 2,
  0.15, 1.8), so a hit is 0.25 + 0.03 x Unarmed: 0.73 for the officers
  (Unarmed 16), 3.25 at 100. `actor_data.fist_damage` computes it from the
  build's settings, and `npcs.with_fists` sets the NPC's own UnarmedDamage
  to it less its race's unarmed base damage (`race_unarmed`), as
  `creatures.with_stats` already did for a creature's Attack Damage. The
  rating FNV gives fists (hit / `fUnarmedNPCDPSMult` 1.57, EvaluateWeaponScores
  0x9993C0) is not carried over: with fists on FO3's scale the baton already
  outranks them. The player's fists are still FO4's 8.
- <a id="armor-enchantments"></a>**Stand-in clothing bonuses (fixed
  2026-11-09, not built).** A copy never keeps its Fallout4.esm template's
  object effect. On the 16:25 2026-11-08 build 308 of 408 converted armors
  carried one (`EnchClothingCHR_END` 173, `EnchClothingLuck` 116,
  `EnchClothingPerception` 10, `EnchClothingCharisma2` 7,
  `EnchClothingPER_CHR` 2). `Equipment._enchant` drops it and writes the
  armor's own enchantment (`FNV_<armor>Ench`) holding its DR (above) plus
  the effects of FNV's own object effect (ARMO `EITM`, read from
  FalloutNV.esm: 186 armors, mostly Perception, Rad Resistance and skill
  boosts) as FO4 constant effects (`Perks.constant_effect`, the ability
  converter), conditions kept (Four Eyes' perk test). Conditions need the
  perks' form map, so `write_enchantments` writes them after `perks.write`.
  On that build's armors: 160 carry FNV's effects (155 of them in place of
  a vanilla bonus), 153 now carry none. New FormIDs: one ENCH per armor with
  FNV effects and no DR (site `FNV armor effect`); an armor with DR keeps its
  `FNV armor DR` id. Effects FO4 has no constant counterpart for are counted,
  `armor effect left out`: since the next two points, only the ones that do
  nothing in FNV either (`Dummy…`, text for the Pip-Boy); Melee Damage has
  [a value of ours](fo4_combat_feel.md#melee-bonus).
- <a id="effect-own-value"></a>**The actor value of an effect (not built).**
  Both the magic effect and the item that uses it name one. FNV's
  `ValueModifierEffect` constructor (0x0082BA60) takes the magic effect's and
  reads the item's only when it has none. The converter read only the item's
  for abilities, armor and attacks, so an effect whose item leaves it blank
  (87 in the 12 ESMs) was dropped: -1 Charisma of the Enclave and Tesla
  helmets, +5 Lockpick of the Vault utility suits, Tenpenny's and Eulogy
  Jones's Guns, Fawkes's and the Family's Damage Resistance, Lonesome Road's
  Thought You Died health, the Tunnelers' leg damage. Five items name another
  value than their effect (General Chase's Overcoat: Energy Weapons for a
  Charisma effect). `consumable_effects.Effects.actor_value` picks as FNV does,
  for all of them.
- <a id="worn-scripts"></a>**Scripts on worn armor (not built).** An armor's
  script effect was left out, so nothing it does ever ran. It now becomes a
  constant script effect (`Perks.constant_effect`,
  `ScriptEffects.effect`), its conditions kept. It is written with the
  enchantments, after the quests, so the script's properties find them:
  - Fallout 3's slave collar, which sends the enslaved person to Paradise Falls
    and tells "Strictly Business" they arrived;
  - Old World Blues' two orbiting helmets, which heal;
  - its Hazmat Darklight Cowl and Lonesome Road's riot helmets: night vision
    while sneaking;
  - the short shimmer of Anchorage's stealth armor as it hides and shows the
    wearer.

  The collar's script also asks whether its wearer is in Paradise Falls. A bare
  `GetInWorldspace` was read as the player's; it is the script's own reference
  now, as every bare call is.
- Ammo DT effects were already FO4's entry 37; FNV's attacker DT perks
  (58: Piercing Strike 15, Shotgun Surgeon 10, the companion suite 10) now
  are too, FNV's Set Value x as Add Value -x.
- Converted actors' own stat lists replace their FO4 stand-ins' (1,151
  Fallout4.esm NPCs carry DamageResist, up to 175 on sentry bots); a
  stand-in race's small DamageResist (Brahmin 10, Bloatfly 5) stays.

Not converted: the defender DT perks (56: Toughness 3/6, Stonewall 5 vs
melee, Hit the Deck 25 vs explosives, the DT implant 4, Bonds of Steel 4,
Kamikaze -2), which FO4 has no defender entry point for (abilities on
DamageResist would carry the unconditioned ones); ammo DR effects. A split
beam from a vanilla FO4 part on a multi-projectile gun counts as pellets.

<a id="weapon-skills"></a>**Weapon skills in combat (built 2026-10-29, not yet played).**
Read from FalloutNV.exe (GOG 1.4.0.525); the GECK wiki's formulas are
Fallout 3's in places:

- **Damage** (0x644CE0): every weapon but hand-to-hand (animation type
  0) does base x (`fDamageSkillBase` + 0.01 x skill x `fDamageSkillMult` x
  the condition penalty). The attacker's Calculate Weapon Damage perks come
  later, after DT, in the armor step (0x9B5A30), not here.
  FalloutNV.esm sets 0.5 and 0.5: half damage at skill 0, full at 100. The
  skill is the weapon's (its DNAM skill), 100 with no weapon. The condition
  penalty scales only the skill part; the condition plugin's own damage
  effect scales all of it (drift at low condition).
- **Spread** (0x646910, the gun spread FNV's Calculate Gun Spread perks then
  modify): standing, walking, running and unaimed penalties, the limbs, then
  `fWeapStrengthReqPenalty` (FalloutNV.esm 0.025) per point of Strength
  short of the weapon's requirement (at most 10), the same setting per
  started 10 points of skill short of its skill requirement (weapon +0x1BC;
  `fWeapSkillReqPenalty` is registered but never read), all of it x (1 -
  `fWobbleToSkillConversion` (0.5) x skill / 100), at least
  `fMinGunSpreadValue`. Fallout 3's `fGunSpreadSkillBase`/`Mult` are
  registered but never read.

FNV's 40 Calculate Weapon Damage perk effects are all multiplies, and of
its 4 gun spread effects only Steady sets (to 0, whatever the order) and
one penalty adds. `spike/weapon_skills.py` gives `FNV_CombatRules`, for
each skill FalloutNV.esm's weapons use (its helper actor value), entries
whose weapon tab tests the weapon's `FNV_WeaponSkill*` keyword and whose
owner tab tests the skill above 0:

- Mod Weapon Attack Damage (35), not on `FNV_WeaponAnimHandToHand`
  weapons: Multiply Value `fDamageSkillBase`, then Multiply 1 + Actor Value
  Mult by the skill x `fDamageSkillMult` / (100 x `fDamageSkillBase`); the
  product is FNV's term, and multiplies commute with FNV's damage perks.
- Mod Cone-of-fire Mult (134): Multiply 1 + Actor Value Mult by the skill x
  -`fWobbleToSkillConversion` / 100.

Converted NPCs carry their FNV skills (`npc_skills.py`), the player theirs
through the character rules. Drift: creatures, which FNV gives one Combat
skill instead, keep full damage and spread (their skill tests fail at 0);
the Strength and skill requirement penalties are additions in FNV's spread
units, which FO4's cone of fire does not share, so they are multipliers here
([requirement spread](#requirement-spread)).

## <a id="audit-fixes"></a>Audit fixes (built 2026-10-17)

The [tool audit](fo4_tool_audit.md)'s findings, as fixed. FormIDs, world
building and dialogue are above ([ledger](#formid-ledger),
[worldspaces](#worldspaces), [water](#water-heights),
[conditions](#dialogue-conditions)).

**Dialogue.**
- *Menu options* take their topic's lines from an index by topic
  (`Hub.by_topic`, in Hub order), as do menu steps and the greeting order,
  instead of scanning every Hub line each time (the audit's model: about
  1.1 billion compares, ~92 s, for the whole game).

**Scripts.**
- *Mirror after an atomic add.* A direct write of a counter after its add in
  the same function sets the kept value first, so the mirror global and
  later reads see the assigned value. 16 writes in 3 FNV scripts; VMS21a's
  Omerta thug now mirrors 4, so INFO 0012745D (`OmertasDead == 4`) can pass.
- *Adders* keep the sum in a local and write, mirror, trace and return it,
  so two adds at once cannot both return the final value (192 adders).
- *Counters on placed references* (`VTopsBlackjackDealer01REF.nPlayersAtTable`
  and others) are atomic too: the adds' owners come from the cross-reference
  graph. 22 more increments in FNV, on 13 owner scripts, with 60 callers.
- *Quest delay.* `SetQuestDelay X 0` means the 5 s default; other values are
  floored at 0.1 s. After a gap over 2 s (a menu, a load), GetSecondsPassed
  counts the quest's current `TES4_Delay`, not the compile-time interval
  (58 quest scripts).
- *Incremental compile.* The saved state carried a hash of every header
  `.psc` (10,284 files, under 1 s), so a changed header recompiled
  everything, until [2026-12-29](#header-declarations). A script that fails with no error of its own (a script it
  uses failed, or the compiler died) is compiled again at once in one batch,
  and again on the next build if it still fails; one with its own errors
  waits for a change. Out of memory is the usual cause: the 15 parallel
  compilers peak at 10.8 GB together (0.94 GB each), on top of the build;
  two runs on a busy machine lost 37 and 61 scripts. So the batches now run
  as many at once as free memory holds (`core.memory_budget.memory_workers`),
  keeping 2 GB free: one compiler measured 0.93 GB on 84 scripts and 1.02 GB
  on 300, so each is counted as 1 GB plus 0.5 MB per script. A compile deletes the `.pex` of a script it compiled last time
  and no longer has; another plugin's scripts in the same folder are never
  touched. The spike compile takes the script prefix from the plugin's
  namespace (`FALLOUT3_` as well) and adds Doc Mitchell's script only when
  it exists.
- *Player-hit trace on old saves.* `F3NV_NewGamePlayer` on the new game
  quest's Player alias starts the trace on every load.

**Items.**
- *Script form lists* hold every entry the build makes (items, placed
  bases, actors and their bases, globals, factions, creatures, messages);
  dropped entries are counted by type, and a list with none left is not
  made. Of FNV's 464 lists, 389 are made when the placed forms are built.
  NVRatList keeps its 9 creatures and DLC03TeslaExplosionList its 12.
- *Armor that kept the template's models* (98 of 389): 47 skinned headgear
  now sit on FO4's head through FNV's Bip01 Head skin transforms; 30 with no
  world model wear their FNV mesh; 21 stay on the template (19 with slots
  that are neither headgear nor upper body, 2 with no FNV model). Each kind
  is counted.
- *Headgear alternate textures* convert as material swaps, as outfits'
  do (HeadWrap02/03/04, HelmetNVNCRTrooperMP).
- *Worn headgear meshes* are `<static>_worn_<slots>[_female].nif`, one per
  slot set, so two hats on one mesh no longer overwrite each other or the
  world mesh.
- *Guns.* Choosing an FO4 gun writes no FNV assets (region: 48 guns, 0
  files). A part copy (experimental `fnv` mode) is keyed on the FNV gun and
  attach point. 68 of 110 guns tie at the best distance (28 across FO4
  weapons); ties still go to the lower FO4 FormID.

**Faces, voice and NPCs.**
- *Skin Tone layers* come from the builder's Fallout4.esm bytes once a build
  (they reread the whole file for every face: 78 ms each).
- *The shared half of a face fit* (the texel to FNV UV mapping, alignment,
  masks, head meshes, FO4's head-part candidates) is kept per process
  (`face/memo.py`). After the first face of a sex and FNV head, a male tint
  fit takes 5.1 s (7.9 before), a female one 1.6 s (4.5), a head-part choice
  about 1.5 s (5.8–6.7). The fitted values are byte-identical (5 NPCs
  compared).
- *Face fits in worker processes.* Before actors are written,
  `Npcs.warm_faces` fits the faces the work cache lacks for every base the
  build reaches (through traits templates and leveled lists), in a pool sized by
  `npcs.face_workers`: one worker per 25 faces, at most half the logical
  cores, capped by free memory. Each worker runs BLAS on one thread. A
  sculpt control that moved no vertex in calibration stays 0, which is
  what makes sculpt bytes the same at every thread count. Measurements
  and the reasons: [build speed, face fits](fo4_build_speed.md#faces).
- <a id="face-fit-head-parts"></a>*Head parts across the master chain.* The
  tint fit draws the NPC's own FNV brows, and the head-part choice reads its
  beards, from its PNAM head parts (`fnv_npc.head_parts`). They used to be
  read only from the plugin being built, but a DLC build also fits faces for
  the bases it reaches in FalloutNV.esm (leveled lists, templates). Those
  NPCs then had no head parts, so they got no brows and no beard. The work
  cache keys a fit by the NPC's face fields, not by the build, so the base
  game reused a fit a DLC build had made first. This changed 210 base NPCs
  between builds (2026-11-03). `head_parts` now looks the NPC up in the
  newest plugin of the export's master chain that holds it, and its parts
  in any of them.
  The key (`face_fits.fit_key`) also holds those head parts. Without them,
  NPCs that share FaceGen but not brows or beards shared one fit, made by
  whichever NPC was fitted first. In FalloutNV.esm, 32 keys covering 96 NPCs
  listed different PNAMs, most only in another order. With the sorted head
  parts in the key, its 2,239 face keys become 2,253;
  computing them takes under 1 s per build. A DLC override that changes
  an NPC's head parts also gets its own fit this way. `head_parts` returns
  the parts sorted, because FNV draws them as a set. In the first build with
  the new key, PNAM order alone gave two NPCs a different FO4 beard from
  look-alikes with the same parts (1EDeadGuy and Fiend3MeleeAMNV: BigBeard02
  where theirs had BigBeard18). The real cause was in `head_parts.choose`.
  It matched each FNV facial-hair mesh on its own, and each match replaced
  the one before, so only the last mesh counted. It now matches one FO4 beard
  against all of them drawn together. Mustache plus goatee now gives BigBeard19
  and mustache plus chin strip gives Beard09, in either order.
  A part with no mesh of its own stands for its extra parts (`HNAM`): both
  games have 15 `BeardMix...` parts like that, and no other. `owned_parts`
  gives the extras in its place, each once. Until #380 it dropped them, and
  those people were clean-shaven.
- *The CK FaceGen timeout* was 2 s per NPC_ record, at least 900 s (the
  region measured 0.43 s per record). No build runs the CK's FaceGen since
  2026-11-24 (`b98daa56`).
- *Stale FaceGen.* Each build deletes the plugin's FaceGen files it no
  longer uses (`facegen.prune`): a FaceGeom NIF of an NPC_ the plugin no
  longer has, and a face texture, loose or staged for the BA2, whose
  FaceGeom NIF is gone. An export writes both for every face and clears the
  NIFs first, so a texture without one is an older export's. The region's
  staging held 186 faces against the last export's 165 (21 from exports of
  Oct 7–12, one of them for no NPC_).
- *FaceGen textures at vanilla's sizes.* After the CK export,
  `facegen.vanilla_textures` (gone with the CK export, `b98daa56`; our own
  FaceGen writes these sizes itself, `face/texture.VANILLA_FACE`) re-encoded the plugin's face textures as
  vanilla does: `_d` and `_msn` BC1 1024 with full mips, `_s` BC5 512 with
  mips. 12.6 MB per NPC became 1.75 MB (about 3.9 GB for 2,247 faces).
- *Voice converted once per recording and transcript*, then copied to every
  line copy that plays it. LipGenerator is not deterministic (two runs of
  one line gave lip tracks of 1,758 and 1,746 bytes), so copies used to
  differ.
- *Vendors* read their services through the template chain
  (`npcs.template_source`, shared with `Npcs.source` and
  `Creatures.source`). No vendor changes: 6 of the 7 templated vendors end
  in leveled lists whose entries trade goods, so a general store is right.
- *Idle markers by what they play.* An FNV idle marker lists idles and
  plays one at random; `idle_markers` reads the list from the export
  (`IDLA.Idle[i]`, exported since 2026-11-19,
  [idle lists](../commentary/fo3fnv_export_records.md#idle-lists)). A placed marker becomes the
  Fallout4.esm marker that plays the like of most of its idles (`PLAYS`, by
  the idle's animation file name, or a creature's skeleton folder); idles
  FO4 has nothing for don't vote, a tie goes to the first idle, and a marker
  with no idles becomes `EmptyIdleMarker`. Weapon-ready idles and ghoul,
  deathclaw and super mutant idles take `PatrolIdleMarker` (which holds
  flavor idles for all three; since 2026-12-31 also mirelurk, yao guai, brahmin
  and behemoth ones); general fidgets `NPCStandingExamineIdleMarker`;
  smoking, hand warming, sweeping, cowering, dogs, bar tending, reading,
  terminals, healing, repairs, bench work, welding and drinking the marker
  or marker furniture vanilla places most for it. Two earlier choices stay by
  EditorID (the shopkeeper's push broom, MS16's cower). Of FalloutNV.esm's
  1,424 placed idle markers, 1,316 are placed (671 before); WastelandNV 545
  of 590; the region 173 of 185. The 108 left out are counted as `idle
  marker left out: <what it plays>`: protectron idles 55 (FO4 has no
  protectron marker), watering plants 18, Mr Gutsy 15, picking up from the
  ground 7, the Mesmetron daze 5, 8 single scene idles. References keep
  FNV's FormIDs, and the 671 placed before keep their stand-in. Since
  2026-11-26 a marker with no stand-in is written as its own IDLM on the
  idles the build converts ([own markers](fo4_idles.md#own-markers)).
- *Creatures with no FO4 base* are counted by skeleton folder (`ACRE
  skipped (no FO4 base): <folder>`): 283 of FNV's 2,999 placed creatures
  in 32 folders (nvraven 43, smspinebreaker 38, mistergutsy 34, giantant
  23). The whole-Mojave build left out 1,024 placed creatures in 121 bases,
  every super mutant and nightkin among them (Westside's
  `WestsideMeanSonofabitch`, Black Mountain, REPCONN), played 2026-10-25.
  The defaults now give the folders whose creature FO4 has a rule of
  their own, in stats mode as the deathclaw's: `smspinebreaker`
  (`EncSuperMutantTemplate`), `smbehemoth`, `mistergutsy`, `sentrybot`,
  `mirelurk`, `mirelurkking` (super mutants played 2026-10-25, Westside's
  among them; placed creatures left out fell from 1,024 to 341). Still
  without one: the close body plans
  (giant ant, giant rat, night stalker, cazador, raven), turrets, robobrain
  (Automatron's), and the creatures with no FO4 counterpart.

**Meshes and assets.**
- *Files named by their contents.* A BGSM's name adds a tag for an unusual
  normal map (not the diffuse's `_n`), a decal, the spec map's glossiness or
  an unusual glow map; a BGEM's for its blend, normal and env map. A spec map
  is `x_s.dds` at glossiness 10 (the default and commonest), else
  `x_s_g<value>.dds`. Over the region's 2,040 source meshes, names shared by
  different contents went from 16 BGSM, 1 BGEM and 66 spec maps to none (2
  spec maps are one file reached by two spellings). About half the names
  changed (668 BGSM, 477 spec maps, all 89 landscape spec maps), mostly for
  glossiness; 1,297 NIFs change only in those names.
- *Mesh files kept.* `write_assets` takes a mesh's NIF and material bytes
  and its OBND from the work cache (`mesh_cache.cached_files`, site
  `mesh_files`), keyed by the mesh key and checked against the same texture
  stamps, so a current mesh is not unpickled, serialized or bounded again; a
  hit marks its mesh entry used. A NIF or material file that already holds
  its bytes is not rewritten, finished ones included ([held meshes](#held-meshes)). Over 223
  region meshes rebuilt, the step went from 1.45–1.50 s to 0.89–0.90 s
  (13.2–13.7 s to 8.1–8.2 s at the region's 2,028 calls), output
  byte-identical before and after Elric; entries are about 35 KB a mesh.
  Most of what is left is the derived maps' signatures (2.3–2.5 s): each
  spec and glow map reads and hashes its FNV images every build. The
  audit's 61 s was mostly texture copies and decodes, fixed earlier.
- *A weapon's posed mesh* is its own `<name>_weapon.nif`, so a static
  placing the same model no longer gets the dressed weapon mesh.
- *Elric one file at a time* (Elric, `elric.finish` and the graft are gone
  since 2026-11-24, [seam](fo4_hknp_writer.md#seam)). `elric.finish` kept only file bytes and parsed
  each file again to graft it: over 600 meshes, 823 MB held became 136 MB,
  output unchanged. `without_havok` refuses a block after the Havok input it
  cannot renumber. `elric_cache.finish` keys a NIF by the SHA-1 of the bytes
  the build wrote, so it reads nothing back (600 cached meshes: 2–5 s to
  0.5 s).
- *Code tags* read CRLF as LF (a fresh git checkout writes CRLF, which reran
  all 186 region face fits), hash the native extensions a module names, and
  skip four import edges into code no FO4 converter calls. The mesh key holds
  the ADDN mapping. Closures: convert_static 59 to 33 files, face_fit 51 to
  34, outfit 68 to 43, headgear 66 to 41. This change reran every cache once.
  Since 2026-11-07 they also hash the `fo4_import/data` tables a module names
  (`hair_styles.json` in the face fit's), so editing a table alone reruns
  the work that reads it; this too reran each cache that reads a table once.
- *Cache pruning.* Entries are touched when used; each build deletes mesh,
  work and Elric entries unused for 14 days (`elric_cache.prune_caches`).
  After a break longer than that, a small build lets a bigger area's entries
  go.
- *Textures.* Every texture goes through `ba2_pack.stage_texture`: written
  once a run, and not at all while its staged copy in `_ba2` matches its
  recorded source (`_ba2/manifest.json`). The archive is repacked only when
  the staged set changed (`<archive>.json`), and staged `fnv` textures no
  build wrote or confirmed are pruned (FaceGen is never touched). For 150
  meshes a rebuild went from 673 copies to none and the pack from 2.5 s to
  0.1 s.

## <a id="published-face-fits"></a>Published face fits (built 2026-10-17, not yet published)

A face fit costs about 2.6 s of wall time in the worker pool, so the game's
~2,247 distinct faces take an estimated 1.5–2 h on a 16-core machine, once
per user and again after any edit to the 34 files in the fit's code tag.
The fits are small numbers, so they can be computed once and installed (`fo4_import/spike/face_fits.py`):

```bash
py -3.14 -m fo4_import.spike.face_fits export --export export/FalloutNV.esm --out face_fits.json.gz
py -3.14 -m fo4_import.spike.face_fits verify face_fits.json.gz   # which sexes this machine can take
py -3.14 -m fo4_import.spike.face_fits install face_fits.json.gz  # -> output/fo4_cache/face_fits.json.gz
```

- **Keyed only on what every user shares.** The work cache keys a fit on
  the basis files' bytes, which hold FO4's baseline head NIF and face
  texture and so can never ship. The file instead carries the fit
  version (`face_fits.FIT_VERSION`, bumped by hand when a fit's result
  changes and kept honest by `tests/test_fo4_face_fit_version.py`),
  each sex's basis hash (`basis_hash`: a SHA-1 of the basis arrays' names,
  types, shapes and values, never the arrays) and, per sex, each face under
  a SHA-1 of its `FIT_FIELDS` values and FNV head parts (`face_id`: the
  work-cache key but the basis files; no FNV data in the file).
- **Only our numbers and Fallout4.esm FormIDs.** Gzipped JSON, read without
  pickle, so a downloaded file runs no code. A sculpt fit is its FMRI region
  numbers and seven controls each (`encode_sculpt` refuses any other
  subrecord); a tint fit its floats; a head part choice its four FormIDs and
  two coverage distances. `HeadChoice.unmapped` (FNV head part EditorIDs,
  read by no build) is left out. Decoding refuses anything but numbers where
  numbers go. The region's file, read back: 133 faces, the only strings its
  own key names and SHA-1s, FormIDs at most 0x1ED510.
- **Byte for byte.** `export` refuses a fit that does not decode to the same
  value bit for bit (`same`). The one exception is a NaN fraction captured
  (a face with nothing to fit: 0/0), whose sign bit JSON cannot keep; no
  record reads the captured fraction.
- **Fallback.** `Npcs.warm_faces` takes a face the work cache lacks from the
  installed file (`face_fits.take`) and stores it under the local work-cache
  key, so later builds read it as their own. A face the file cannot give is
  fitted locally and counted by why: `faces fitted locally (published fits:
  none installed | fit version differs | male/female basis differs | face not in
  file)`; a taken one as `faces from published fits`.
- **Same faces for everyone.** Installed fits are the publisher's for
  every user. Local fits repeated across 1, 4 and 16 BLAS threads on six
  test faces ([build speed](fo4_build_speed.md#sculpt-dead)); across
  different CPUs they are not yet compared.
- **Measured (region, 2026-10-17).** The work cache held 133 current face
  keys (90 male, 43 female) for the region's 165 fitted faces: NPCs with the
  same face fields share one. File: 238 KB (615 KB of JSON). Built twice
  into scratch copies of the mod folder: once with the work cache, and once
  with no face entries in it and the file installed. The second build fitted
  0 faces (133 taken), and all 293 NPC_ records, indeed the whole plugin,
  were byte-identical (276.5 s against 327.0 s).
- **Calibration is ours now, not the CK's.** Since 2026-11-23 the bases are
  measured on our own FaceGen, no CK, in about 2.5 minutes for all six
  ([calibration](fo4_facegen_plan.md#calibration)). It is plain arithmetic on
  the game's own files, so users with the same game files get the same basis
  hash and can take a published fits file. Checked on 2026-11-23: the
  desktop and the test laptop wrote byte-identical files (all six SHA-1s
  and both basis hashes), and so did two runs on the desktop. The laptop
  took 6.6 minutes.
  (The CK route also repeated byte for byte, but took 389–432 s per sculpt
  base.)
- **Publishing** is left to the user: upload the exported file as a release
  asset, as `navmesh_cache.py publish` does for the navmesh cache.
  Republish after a `FIT_VERSION` bump.

## <a id="census"></a>Record census (2026-10-10)

*Superseded: see the later sections; this is the 2026-10-10 snapshot.*

`fo4_import/record_routes.py` routes every FO3/FNV record type to its
Fallout 4 type; the pipeline dispatches from it. Run the census with
`python -m tools.esm.fo4_record_census export/FalloutNV.esm
export/Fallout3.esm`; it prints the counts and fails on a type with no
route or a target Fallout 4 lacks. Today: all 107 FalloutNV.esm types
routed (Fallout3.esm's are a subset), every target real. The Anchorage
and CaravanPack exports hold assets only.

Kinds: **same** (FO4 has the type), **into** (another FO4 type),
**override** (FO4's own singletons and settings), **system** (an FNV game
system FO4 has no record for: rebuilt from quests, globals and scripts),
**engine** (FO4 makes or holds the data elsewhere).

| Status | Types | FNV records | FO3 records |
|---|---|---|---|
| Converter in the spike | 27 | 398,376 (86%) | 673,329 |
| Partly converted | 23 | 58,168 | 40,463 |
| Not started | 57 | 8,472 | 5,159 |

The records that are not started are few but are the game's rules
(factions, races, combat, weather), and the next phase (AI, quests,
NPCs) needs most of them.

**Converter in the spike** (scoped to the spike's cells, but general):

| Types | Where |
|---|---|
| CELL, WRLD, LAND, LTEX, GRAS, REFR, ACHR | `cell.py`, `exterior.py`, `grass.py` |
| NAVM, NAVI | `navmesh.py` (interior only so far: [exterior navmesh](#before)) |
| STAT, MSTT, DOOR, LIGH, FURN, TREE (as STAT), SCOL | `cell.py`, `furniture.py`, `scol.py`, the NIF writers |
| ACTI | `activators.py` |
| CONT, MISC, LVLI | `items.py` |
| ALCH, AMMO | `consumables.py` |
| SOUN (as SNDR) | `sounds.py` |
| IMGS, IMAD | `imagespace.py`, `imods.py` |
| MESG | `attach.py` |
| SCPT (as Papyrus) | `script_convert` FO4 target, 99.9% compile; attached by `attach.py` |

**Partly converted:**

| Types | FNV | What's missing |
|---|---|---|
| DIAL, INFO, QUST | 18,215 / 23,247 / 436 | Built for the five cell quests (scenes, XDI menus, fragments, objectives). Aliases, quest targets and the remaining 431 quests |
| PACK | 4,163 | Travel, sandbox and force-greet packages only |
| NPC_ | 3,816 | Vanilla stand-ins with FNV's face fitted; real NPCs need race, class, factions, inventory and AI data |
| CREA, ACRE | 1,578 / 2,999 | Dogs on Dogmeat, geckos as mole rats; the rest by the replacement table ([creatures](fo4_replacements.md)) |
| WEAP, ARMO, ARMA | 261 / 389 / 131 | FO4 stand-ins by default; melee, headgear and pre-war outfits on FNV's meshes; guns parked |
| NOTE | 894 | Text notes as paper; holotapes (voice, sound, image) left |
| BOOK, KEYM, TERM, IDLM | 27 / 283 / 344 / 211 | Placed as statics only |
| HAIR, EYES | 67 / 12 | Matched to FO4 head parts per NPC |
| PERK, AVIF | 176 / 64 | Traits by name; FNV skills as helper actor values; perk effects left |
| MGEF, SPEL, GLOB, WATR | 289 / 270 / 218 / 78 | Only what the spike's items and scripts use |

**Not started**, by what needs them:

| Need | Types |
|---|---|
| NPCs and AI | FACT 682, CLAS 74, RACE 22, VTYP 100, LVLN 365, LVLC 343 (into LVLN), IDLE 1,597, ANIO 152, BPTD 49, HDPT 61, TACT 87 |
| Combat and effects | PROJ 95, EXPL 154, IPCT 125, IPDS 60, ENCH 145, EFSH 35, DEBR 6, ADDN 37, CAMS 276, PGRE 174, AMEF 54 (into OMOD), IMOD 50 (into OMOD) |
| World | REGN 276, WTHR 63, CLMT 31, ECZN 17, LGTM 31, ASPC 113, CPTH 418, MUSC 20, ALOC 89 (into MUSC), MSET 140 (into MUST), PWAT 29 (into ACTI), TXST 493, LSCR 208, FLST 464 |
| Crafting | RCPE 105 (into COBJ), RCCT 10 (into KYWD), INGR 1 |
| Settings | GMST 648, DOBJ 1 (overrides) |
| FNV systems | CCRD 270, CDCK 13, CSNO 5, CMNY 6, CHIP 5 (into MISC), CHAL 105, REPU 13, HUNG/DEHY/SLPD 5 each |
| Engine-held | RGDL 38, RADS 5, MICN 12, LSCT 1 |

## <a id="speed"></a>Speed

**Built:** 1 to 5 below (the asset and work caches, the Elric cache, the
process pool, the one export index, `--region`); 6 stays the rule. The spike
rebuilt its 3×3 block and Doc's house in 362 s, converting every mesh and
running Elric over all of them each time. At 7,428
distinct models, rebuilding every mesh on every run stops working. In
order of payoff:

1. **An asset cache.** Each converted mesh, material and texture is keyed
   by its source bytes' hash plus a converter version. A rebuild converts
   only what changed. The same rule as the navmesh cache: no mtimes,
   paths or worker counts in the key.
2. **An Elric cache.** Elric's physics was keyed by the pre-Elric NIF's
   bytes and Elric's version, so Elric ran only on meshes whose collision
   input changed. Before the cache it ran once a build over every mesh.
   Since 2026-11-24 our physics writer replaces Elric, in the process pool.
3. **Parallel work.**
   - Mesh, texture and tree conversion run in a process pool (pure
     Python, `cpu_count() - 1` workers).
   - Elric could not: several instances at once deadlock
     ([skeleton](#skeleton)), so its cache carried it. Our writer
     replacing it runs in the pool.
4. **Read once.** One index of the export per run (the
   [import-once](../commentary/performance.md#import-once-per-run) rule),
   instead of each spike module parsing the text files itself.
5. **Stage and region scoping.** `--records-only`, `--meshes-only`, and
   `--region` (a grid rectangle) so a test build of one area takes
   seconds, not the whole map.
6. **Native code last.** numpy first (as the Skyrim mesh path did: 2.4x),
   C++ only for a measured hot loop.

## <a id="caprica"></a>Caprica ahead of FO4's compiler (built 2026-10-31)

**Why.** FO4's `PapyrusCompiler` takes about 0.25 s a script plus about
3 s per batch (300 converted scripts in 75 s; 5 in 3.4 s); memory caps the
parallel batches near 11 scripts a second, so the 17,425 converted scripts
take 25–30 minutes on a first build. Caprica v0.3.0 (Orvid King, MIT,
`external/caprica`, SHA-256 of the release 7z `0037E54C…4EE559`) compiled
the same 299 in 2.1 s serial, 0.6 s parallel.

**Equivalence (2026-10-31, 299 scripts).** Both compilers' .pex as
Champollion assembly, case, temp numbers and declaration order folded: 12
identical; the rest differ only in code generation read as equivalent:
Caprica types `None` and constants (`0.0`, not a cast of `0`), assigns
where FO4's compiler casts to the same type, drops unused temps, and its
user-flag table lists only the flags used. It writes some type names with a
lower-case first letter (`tES4Polyfill`); Papyrus names are not
case-sensitive, not yet confirmed in game.

**Differences handled (`fo4_import/base/caprica.py`):**
- Header constructs Caprica rejects are patched in a copy of F4SE and Base
  (LevelUpMenuEx's too until it was
  [dropped](fo4_level_up_plan.md#dropped); `safe_headers`,
  `output/fo4_cache/caprica_headers`): text
  before `Scriptname` (5 vanilla sources, `TestKevinActivationScript`), a
  struct member named `parent` (F4SE `ObjectReference.ConnectPoint`, now
  `parentNode` in the copy) and `Var x = None` parameters (F4SE
  `ScriptObject.RegisterForFurnitureEvent`). A script using what a patch
  changed fails in Caprica and falls back.
- Caprica stops at the first failing script, has no switch to go on, and
  its parallel mode crashes there (exit 0xC0000409, 46 of 63 .pex written),
  so each run is serial: the failing script is dropped and the rest run
  again. A script's failure is its own error or Caprica's
  ([below](#caprica-errors)); only the second goes to FO4's compiler
  (`compile_papyrus._compile_chunks`). `--no-caprica` runs FO4's compiler
  only.
- Caprica was stricter in places: `SunsetSarsparillaAddCap_1001` (a new
  event on a non-native script) failed in both. Gone by the 2026-11-06
  builds: every one of the base game's 16,044 scripts and every DLC's
  record a compile (`compile_state.json`), and none carries that name.

### <a id="caprica-temp-alias"></a>Caprica's temp aliasing (found 2026-11-11, in every build since)

After an `&&` or `||`, Caprica v0.3.0 can give one temp to two live values.
`If a && b` then `If Foo() == 1` compiles to `CALLSTATIC Foo ::temp0`,
`CAST ::temp0 1`, `COMPAREEQ ::temp0 ::temp0 ::temp0`: always true. FO4's
compiler casts into a separate temp. In the 2026-11-11 build, 97 such compares
in 43 FalloutNV scripts, among them Victor's move to Novac at game start
(`VES01aVictorInNovacQuestSCRIPT`'s `IsPlayerInRegion`), the Psych Test's tag
skill checks (`VCG01TestSCRIPT`) and Doc's chair trigger.

- Each Caprica run dumps its assembly (`--dump-asm`); a script with an
  instruction reading one temp in two source operands (`caprica.aliased`)
  loses its .pex and FO4's compiler compiles it. The .pas files are deleted.
- A `compile_state.json` made by another Caprica keeps no results
  ([below](#caprica-ours)), so every script compiles once more.
- Fallout 4 rows flagged `cmp_bool`/`bare_bool` (InRegion, LimbGone, the
  Hardcore checks) now fold `== 1` as Skyrim rows do
  (`command_rows_fallout4.COMPARISON_BOOL`).
- **Fixed in our Caprica build** ([below](#caprica-ours)). The `aliased`
  check stays as a guard and flags nothing with it.

### <a id="caprica-ours"></a>Our Caprica build (2026-11-11, in every build since)

`external/caprica/Caprica.exe` is Caprica v0.3.0 (commit `2042c90`) with
`external/caprica/f3nv.patch` applied, built by its CI's recipe (Release,
static runtime, `x64-windows-static`); SHA-256 `531dd67b…d74c66`. The
release exe it replaced is `389fef19…153ec6`. Two fixes:

1. **Temps (the aliasing above).** `PexFunctionBuilder::fixup` freed every
   temp an instruction named, the one it writes included. `a && b` is
   `ASSIGN t a`, `JUMPF t`, `ASSIGN t b`, so `t` was freed twice while it
   still held the result, and `IntrusiveStack::push` of a node already on
   top links it to itself: from then on every temp of that type is the same
   slot. Now a temp is freed only when read, never pushed twice
   (`TempVarDescriptor::isFree`), and a temp written again leaves the free
   list (`markTempLive`). Also fixes `(a || b) == Foo()`, where `Foo`'s
   result overwrote the `||` result.
2. **`<`, `<=`, `>`, `>=` on strings**, as FO4's compiler allows
   (`PapyrusBinaryOpExpression::semantic`; the code was already emitted).
   `F3NV_Array.KeyBefore` needs it ([CK replacements](fo4_ck_replacements.md#caprica)).

The patch also moves `vcpkg.json`'s baseline to current vcpkg (with fmt
held at 9.1.0, the old baseline's): Boost 1.80's own build tool fails under
Visual Studio 18. To rebuild: check out `2042c90` of `Orvid/Caprica`,
`git apply f3nv.patch`, then CMake with the vcpkg toolchain as above.
Not offered upstream (decided 2026-11-11): Caprica has had no release in
three years and no fork is active, so the patch is ours to keep.

**Checked (2026-11-11, FalloutNV.esm's 17,507 converted scripts,
`caprica.compile_files`):** the release leaves 60 to FO4's compiler, 59
flagged by `aliased` plus `F3NV_Array`; our build compiles 17,490, the
same 16 own errors, none aliased, and leaves the folder's old
`F3NV_Array` (its `Var` defaults). The new one compiles, making 17,491; `KeyBefore` is `COMPARELT` on its two string casts.
`compile_state.json` records the exe's SHA-1 (`caprica.build_tag`), so a
state another Caprica made keeps no results and every script compiles once.

### <a id="caprica-errors"></a>Whose failure it is, and the runs it costs (built 2026-11-10, in every build since)

**Before.** Every script Caprica failed went to FO4's compiler, and each
failure cost one more Caprica run over the whole batch: YUP took 99 runs,
194 s. Thirteen scripts fail in both compilers on the same line
(`FALLOUTNV_TLDAssassinsscript`: Caprica "Unresolved identifier
'GetPCMovedCell'", FO4 "variable GetPCMovedCell is undefined").

**Rule (`caprica.source_error`).** A script whose every Caprica error is
one of seven kinds keeps them as its own errors and is not compiled again.
The seven are the kinds in 105 reproduced failures, each also an error in
FO4's compiler (AguaFria's 5 and the 4 toy scripts below, compiled with
both):

| Caprica | Recorded as |
|---|---|
| `Unresolved function name 'X'!` | FO4's `X is not a function or does not exist` |
| `Cannot convert from 'A' to 'B'!` | FO4's `cannot cast a a to a b, types are incompatible` |
| `Non-native scripts cannot define new events.` | FO4's `new event <name> cannot be defined because the script is not flagged as native`, the name read from the source line |
| `Unresolved identifier 'X'!` | Caprica's words (FO4 has two: `variable X is undefined`, `X is not a property on script …`) |
| `No implicit conversion from 'A' to 'B' exists!` | Caprica's words (FO4 has several) |
| `You cannot assign to the const property 'X'.` | Caprica's words |
| `The <, <=, >, >=, -, *, /, and % operators are only valid on integers and floats!` | Caprica's words |

The three with one FO4 wording were compiled with both compilers and gave
the same text, so the gate's kinds (`fo4_key`) and
`fo4_compile_baseline.json` (new-event and cast kinds only) still match.
Caprica stops a file at its first fatal error, so a file can show fewer
kinds than FO4's compiler listed, never more. A baseline holding FO4's
words for the other four kinds would need `--write-baseline` once.

**Caprica's problem, left to FO4's compiler:** a run that names no script
of its folder and no script of the shared copy ([below](#caprica-other-folder)),
such as a run past `TIMEOUT` or an error in a header; a script Caprica
crashes on; and a script with any error outside the seven, such as
`Cannot initialize a 'var' value with a 'None'!` or a syntax error. A run
that ends that way without exit code 0 has its .pex deleted, as one may be
half written.

### <a id="caprica-other-folder"></a>A run stopped by another folder's script, or by a crash (built 2026-11-24, shipped in f3nv-0.7)

**Before.** A run that named no script of its own folder ended that
folder, and every script still in it went to FO4's compiler. Zeta.esm left
295 of 879 that way, NewVegasBountiesII.esp 82 of 974. Rerunning Zeta's
staged scripts in 12 folders with each run's output kept showed two
causes, neither a timeout:

- **Another folder's script.** The scripts' own folder is on every run's
  import list, so Caprica also parses the scripts of the other 11 folders
  that a folder's scripts use. `SpaceBridge01MasTri_7703` and
  `SpaceBridge04MasTri_7814` (`Unexpected character ':'`, a syntax error)
  stopped 5 folders; `_errors` keeps only names of the run's own folder,
  so 3 of them (the ones not holding the script) ended.
- **A crash.** `DLC05CryoFreezeRoomSCRIPT` crashes Caprica (exit
  `0xC0000005`, no error line) whenever it is compiled with the masters'
  sources imported, which ended its folder of 74. Bisected alone. Why
  Caprica crashes on it is not found.

**Rule (`caprica._drain`).**

- The runs import a shared copy of the scripts' own folder (`_shared`,
  hard links under `_caprica/own`) in its place. A run whose errors name a
  script there renames it to `.gone` (`_unshare`) and runs again; the
  script's own folder still compiles it and records its errors. Several
  folders can stop on one script at once, so a folder also runs again when
  another already renamed it; a folder never runs again for a name it
  already handled.
- A run with a nonzero exit, no error line and more than one script left
  moves half its scripts to a new folder (`_split`) and drains both, so a
  crash costs about 2 log2(n) runs and leaves only the script it crashes
  on. A timeout and a header error still end the folder (halving either
  would only repeat it).

**Measured** (`caprica.compile_files` over each mod's staged scripts, its
masters' sources imported as the build does):

| Plugin | Caprica before | Runs | Caprica now | Runs |
|---|---|---:|---|---:|
| Zeta.esm | 584 of 879 | 14 | 872 of 879 | 32 |
| NewVegasBountiesII.esp | 892 of 974 (build log) | 12 | 974 of 974 | 12 |

Zeta's 7 left are the 7 FO4's compiler fails too (872 of 879). The shared
copy costs 2.0 s to make and 0.8 s to remove for FalloutNV.esm's 18,627
scripts, only when something is compiled.

**Cost when a master is missing.** With a master's sources absent from
the import list, each script that uses it fails, leaves the shared copy,
and its users fail in turn: NewVegasBountiesII without
`SomeguySeries.esm` took 300 runs (757 compiled) where ending the folder
took 12. A build always imports every master's folder.

**`Var` defaults.** FO4's compiler takes only `None` as a `Var`
parameter's default (`cannot initialize a var to 0`, also `False`, `""`,
`0.0`); Caprica takes none (`Cannot initialize a 'var' value with a 'int'`,
`'bool'`, `'string'`, `'float'`, `'None'`). No default compiles in both, so
`F3NV_Array` (`List`'s 20 `Var a = None`) stays FO4's compiler's, once per
change of that script. Its callers compile in Caprica. Compiling it in
Caprica needs `List` without defaults and `nvse_falloutnv._array_call`
passing all 20 (`aiCount` already equals the arguments given). Done
2026-11-11 ([CK replacements](fo4_ck_replacements.md#caprica)); since
2026-11-12 the helper is Cleanroom UI's `CRUI_Array` (`25fe7c4e`).

**Runs.** The scripts are dealt into as many folders as the workers and
free memory allow (a Caprica reads every import file: 270–313 MB with
31,961), all run at once. Runs = folders + failing scripts. A run costs
0.7–1.4 s alone and 2.2 s (4 at once) to 3.4 s (9 at once) beside others,
nearly all of it reading the imports.

| Scratch compile, 9 folders | Scripts | Caprica runs | FO4 launches | Wall | Fail on their own source |
|---|---|---|---|---|---|
| AguaFria | 11 | 9 | 0 | 8.8 s | 5 |
| TLD | 63 | 11 | 0 | 8.5 s | 2 |
| YUP (every script) | 3,665 | 112 | 0 | 64 s (58 s in Caprica; 68 s with 4 folders) | 103 |

### <a id="own-source-first"></a>A script's own source before a master's (built 2026-11-10, in every build since)

The import list was F4SE, Base, LevelUpMenuEx, the masters' source
folders, then the plugin's own. FO4's compiler finds a script by name
through that list, so for a mod script replacing a master's it compiled the
master's file and wrote it as the mod's .pex: 5 of AguaFria's 11 shipped
.pex name a source under `temp\fo4_scripts\<DLC>.esm\`. Caprica compiled
the mod's file (its batch folder led the list), failed on it, and the
fallback hid that. Both compilers now get the own folder first
(`compile_fallout4`). With it, FO4's compiler alone fails the same 5 and
its 6 .pex all name the own folder.

`compile_state.json` keeps its `imports` text in the old order, so no
plugin's results are voided. A state without `own_first` loses the scripts
a master's folder also names (`shadowing`), so they and their users compile
once more. FalloutNV.esm's 17,507 scripts have none (no Base, F4SE or
LevelUpMenuEx script shares a name); DeadMoney.esm's 1,405 have 6 and
HonestHearts.esm's 827 have 3, each a FalloutNV.esm script the DLC
replaces.

<a id="caprica-import-order"></a>**Two header copies of one script (fixed
2026-12-11).** FO4's compiler takes a script from the first import folder
that has it. Caprica does not follow the list order: F4SE and Base share 19
scripts (`Actor`, `Form`, `ObjectReference`, …), and with F4SE first,
`F3NV_PlayerControls` (calling F4SE's `GetFurnitureReference`) compiled
with `-i <own>;F4SE;Base` but failed with the hotfix's
`-i <batch>;<shared>;<own>;F4SE;Base` ("Unresolved function name"), while
`…;Base;F4SE` compiled. The hotfix shipped nothing for it, and the full
build kept a cached .pex from before the call was added.
`caprica.caprica_imports` now gives Caprica each header copy without the
scripts an earlier header folder has (`safe_headers(folder, shadowed)`), so
there is one copy of each and the order no longer matters.

**Two plugins' copies of one script (#429).** The same happened between a
master's folder and the plugin's own: a script hotfix of Broken Steel, which
replaces `MQ11Script` and others, failed 25 of its 153 changed scripts with
Fallout3.esm's copy picked and none with its own. `caprica.one_copy` gives
Caprica each import folder without the scripts an earlier one has (a folder of
hard links to the rest, in the run's scratch folder; about 10 s for
FalloutNV.esm's 18,654). The order is the plugin's own scripts, then its
masters', the last loaded first (`script_folders`, the hotfix's
`master_script_dirs`), since the game runs the last loaded copy. FO4's
compiler gets the same order. With it Broken Steel's 25 and YUPDate's 223 all
compile. The changed order voids the saved compile results of a plugin with
several masters once.

<a id="header-declarations"></a>**A master's changed scripts (#748, 2026-12-29).**
The saved results used to hang on one hash of every script in the header
folders. A round that changed 3 of Fallout3.esm's scripts and 18 of
FalloutNV.esm's therefore compiled all 8,748 scripts of the five plugins on
top of them (Dead Money 1,413, Old World Blues 1,243, Broken Steel 1,473,
Zeta 886, the Unofficial Patch 3,733), 85 s of compiling.

A master's script is now judged as the plugin's own are: by its
declarations. `compile_state.json` keeps those of the header scripts the
plugin can reach (`reached`: the ones its scripts name, then the ones their
declarations name), and the next run compiles only the scripts using a
declaration that was lost or changed. A changed body or an added function
compiles nothing. Of two folders holding a script the first one's copy
counts, as for both compilers.

<a id="caprica-reached"></a>**Caprica reads only what a compile reaches.** A
run reads every script of its import folders before it compiles anything, so
one changed Dead Money script cost as much as all of them: 40,000 files read
(1.4 s in memory, 76 s from disk) and 20,000 hard links made to hide the
master's copies of the plugin's own scripts (5 s). `reached` now follows the
names out from the scripts to compile, through the plugin's whole scripts and
the declarations of its masters' and the game's, and `caprica.one_copy` links
only those. A script that fails against them compiles again with every script
imported, so a missed one costs time and never a result.

**Proof** on scratch copies: 21 edits to FalloutNV.esm's scripts (18 bodies,
an added function, 2 changed declarations) recompiled 1 of Dead Money's 1,461,
and the folder equals a whole compile against the edited scripts. Compiling
whole with the reached scripts and with every script imported gives the same
code:

| Plugin | Scripts | Differ | Every script imported | Reached only |
|---|---|---|---|---|
| Dead Money | 1,461 | 0 | 33.0 s | 5.7 s |
| Broken Steel | 1,505 | 0 | 17.3 s | 20.0 s (first run, its masters' files read) |
| YUP | 4,895 | 0 | 39.0 s | 44.1 s (the same) |
| Fallout3.esm | 14,501 | 0 | 36.6 s | 36.3 s |

The first run also reads its masters' declarations for the first time, and the
second finds the files in memory, so those rows show no gain. One changed Dead
Money script takes 4.8 s (12.1 s before, 89 s with nothing in memory), none
1.6 s. Of YUP's, 8 differ in bytes only: FO4's compiler, which they fall to,
writes its flag names in a random order.

The declarations are kept by file size and time, one memo per header folder
(`compile_stamps/declarations/<folder path hash>.json`), shared by every
plugin importing it. They hold paths and times, so they are this machine's
only and never published. Results saved before this have no declarations, so
each plugin compiles whole once more.

### <a id="sound-properties"></a>Sound properties in converted scripts (built 2026-11-06, not played)

A converted script's `Sound` property names an FNV SOUN by EditorID
(`OBJStealthBoyActivate` on `CrNightkinSCRIPT`, the decloak sound). No
filler took the type, so every one stayed empty and its `Play()` did
nothing. `Sounds.named` now makes the FNV SOUN's descriptor (the same SNDR
a placed sound or a creature gets) and fills the property
(`attach.NAMED_MAKERS`). The reputation messages' two sounds read through
the same call.

**A file named .wav that ships as .ogg (2026-11-18, found by the stage
sweep).** FNV's music stingers name a `.wav` that the game ships only as an
`.ogg`, and the engine plays the `.ogg`. `Sounds._files` found no file, so it
made no descriptor and left the property empty. `FadeToCreditsTimer`'s
`QSTEndTransitionStinger.Play()` then hit None. A missing file now falls back
to its stem with another audio extension. That covers 10 FNV SOUNs (death,
success, Exit the Vault, the Mysterious Stranger and endgame stingers, the
Tenpenny loop) and 1 FO3 SOUN (`NOTEDadTape01`). The descriptors are new
records on FNV's ids, so no existing FormID moves. Another 205 FNV SOUNs
name files the export lacks under any extension.

### <a id="mesh-sounds"></a>Sounds an object's own mesh plays (#869, built 2026-12-31, not played)

An object's animation names its sounds in text keys: `Sound: <EditorID>`, then the
name of the node to play it at, if any. Both games read them alike. FNV's
`PlaySequenceSounds` (0x4EEF00) and Fallout 4's (RVA 0x52A200) take a key that
starts with `Sound: ` in any case, cut the name at a space or line end, find the
sound by EditorID and play it at the node, or at the object when there is none. Our
meshes kept FNV's name, but the descriptor is `FNV_<EditorID>`, so the key found
nothing.

Most containers have no other sound: 1,473 of New Vegas's 2,478 name one only in
the mesh, 394 of Fallout 3's 535 (footlockers, desks, lockers, first aid boxes), with
68 and 105 activators, 7 and 7 doors, and flags, signs and radios. All were silent.
Vanilla works the same way: 137 of 6,394 meshes have such keys, and none of the 36
containers and 35 activators among them names a record sound too.

- **Names** (`nif.animation.key_text`): a sound's key names `FNV_<EditorID>`.
- **Nodes** (`kept_nodes`): a node a key plays at is kept (the vertibirds'
  `SoundNodeProps`), or the sound would stay where the object started.
- **Descriptors** (`Sounds.named_by_meshes`): each written mesh's sounds are noted
  (`mesh_cache.SOUNDS`) and the build's end makes their descriptors and files. Their
  FormIDs are the ones any other use of the sound gets, so none moves.
- **Doors** (`CellBuilder._door`). FNV plays a door record's open sound only when the
  door leads somewhere (0x518CF0); a door that swings is heard by its mesh alone
  (`SetOpenState`, 0x47AEC0, plays none). Fallout 4 plays the record's open and close
  sounds on a door that swings (0x46AFF0, 0x46B210) and its mesh's keys too. So a door
  whose mesh plays its own leaves the record's out: 1,312 placed ones in New Vegas would
  have sounded twice. A door that leads somewhere is on its own still mesh, which has
  no keys, and keeps them.
- A container with both (New Vegas has 71: vending machines, stoves) plays both, as in
  FNV, whose container menu plays the record's.
- **New descriptors:** 100 in FalloutNV, 109 in Fallout 3, 30 in Old World Blues; the
  other sounds their meshes name (68, 86, 42) already had one. Nine names in New
  Vegas's meshes and three in Fallout 3's are of no sound record, silent there too.

### <a id="missing-pex"></a>A compiled script whose .pex is gone (built 2026-11-05, not played)

A compile deletes each script's old .pex before compiling it, but saves
its per-script results (`compile_state.json`) only when it ends. A build
stopped mid-compile therefore leaves the last saved results saying
"compiled", with no .pex behind them. The next build compiled only what
changed, so it shipped without them: the 2026-11-05 FalloutNV.esm build
had 6,417 .pex for 16,031 sources (`F3NV_Greeting` among those missing),
and the deploy dry run listed 9,647 deployed scripts as stale.
`compile_papyrus.missing_pex` now also compiles every script whose saved
result is "compiled" and whose .pex is missing. The stopped run also left
its last chunk folder (`Scripts/_chunks/0`, 13,805 .psc) in the build,
which the deploy would have shipped; FO4's compiler clears `_chunks` only
when it runs, and a run Caprica finishes never starts it, so the same
function clears `_chunks` first.

## <a id="stability"></a>Stability

- **FormIDs never counted** ([FormIDs](fo4_spikes.md#formids)), guarded by
  a determinism test.
- **Byte-reproducible output.** The same input and converter version give
  the same plugin and meshes. Test it by building twice.
- **The spike block as the golden test.** The pipeline must first rebuild
  the played 3×3 block and Doc's house with the same FormIDs and
  records, or differences that are each explained, before it builds
  anything new.
- **Versioned caches.** A converter change that alters output bumps that
  cache's version.
- **Preflight audits** after each build, for the record links the engine
  rejects silently: missing masters, unresolved FormIDs, NAVI entries
  without a NAVM.

## <a id="order"></a>Order (reworked 2026-10-11)

**The first order (2026-10-10), and where it stands.**
1. FormIDs: built.
2. Record census and the pipeline skeleton: built, with per-type
   converters for placed bases and `--region`.
3. Goodsprings to Primm: the world is built and played. Its other two
   goals were not reached: the opening quests (VCG02, Ghost Town
   Gunfight, the road south), and frame rate and build time measured at
   region scale.
4. The whole Mojave; 5. NPCs, AI and quests; 6. engine passes: not
   started.

Of [before the pipeline](#before): 1–3 are built, and 6 partly
([climate and weathers](#weathers); not regions or water). 4, 5, 7, 8
and 9 were not started then; 5, 8 and 9 are built since, and 6 is finished (see
[before](#before)).

**What happened instead.** From 2026-10-10 to 2026-10-11, each region
play-test found something in the world that didn't look or behave like
FNV's. Each was fixed before moving on: rooms and portals, ragdolls and
joints, mixed and two-sided collision, locks and keys, lights and
lighting templates, emittance, glow maps, effect animation, particles,
add-ons, land texture blending and weathers (sections above).

**What that taught.**
- Almost every fix was a general converter that the whole map needs, so
  none of it is wasted. The region turned up the mesh and record long
  tail at about one fix per kind of asset, not per cell; the whole map
  will turn up more of the same kind.
- Visual parity has no natural end. FNV's exact look (HDR bloom, warm
  display colours, dry grass) fights FO4's renderer. Each round costs a
  build and a play-test, and the last several moved the image less and
  less. Per [accept drift](fo4_drift.md), these wait in
  [parked](#parked), possibly as a player option.
- The region builds in about 180 s with meshes cached.
- NPCs, factions and quests are the census's 57 untouched types and the
  largest unknown left. The world converters are now proven at region
  scale.

**The new order.**
1. **Close the region's world** (short).
   - Frame rate in Goodsprings and Primm, and the build's time and
     memory: measured 2026-10-11 ([measured](#region-measured)).
   - The two pieces still in test (enable parents, region emittance)
     ride along with the next play-test.
   - From here on, triage each play-test finding: fix a crash, a blocker
     or anything that breaks play now; send a look that differs from FNV
     to [parked](#parked).
2. **The records NPCs and quests stand on** ([before](#before) 4, 5
   and 9):
   - persistent references and the worldspace layout;
   - FACT, CLAS, RACE, CSTY, VTYP, LVLN (with LVLC), FLST, and GLOB in
     full;
   - locations from FNV's map markers, encounter zones and ownership;
     map markers;
   - ownership on references and cells (XOWN), leveled lists' chance-none
     globals, and consumable effects (MGEF, SPEL), from the
     [audit](#audit).
3. **Real NPCs in the region.** Goodsprings' and Primm's people as their
   own records (FO4 race and head parts with the spike-2 face fit, class,
   factions, inventory, packages) in place of the stand-ins; creatures
   through the replacement table; idle markers, door navmesh links and
   patrol data ([audit](#audit)).
4. **The opening quests:** VCG02 (Sunny Smiles), Ghost Town Gunfight and
   Primm's quests. This brings quest aliases and targets in general, the
   [force greet](fo4_spikes.md#spike-1-force-greet), terminals and the
   rest of the dialogue. The region is then a playable slice from Doc's
   house to Primm.
5. **The whole Mojave:** every WastelandNV cell and interior, then the
   other worldspaces; regions and water; the worldspace map; build time
   and memory at full size; the [audit](#audit)'s world gaps (placeable
   water, mines, music zones, looping sounds, acoustic spaces).
   Placeable water and mines show in the region already and can come
   sooner.
6. **Engine passes:** terrain and object LOD (Project Mojave's terrain
   LOD as the FO4 format reference), then precombines and previs if
   step 1's frame rate says they are needed.

Where it stands now: steps 1 to 5 and step 6's terrain and object LOD are
built ([whole map](#whole-map), [terrain](#terrain-lod), [objects](#object-lod));
precombines and previs are not started.

Steps 2–4 come before the whole map (the reverse of the first order).
This tests the remaining unknown where the world already works.
The whole-map step then carries NPCs and quests with it, rather than
converting the world twice.

## <a id="whole-map"></a>The first whole-map build (2026-10-24)

`--world WastelandNV --whole` into a scratch Data folder (`temp/whole`).
Each run stopped at one bug the region never had; all were general:

| Run | Stopped after | Cause | Fix |
|---|---|---|---|
| 1 | 2 min | the looping-activator check read a mesh not yet written | read it from the mesh cache |
| 2 | 3 min | a huge activator's bounds overflowed OBND's 16 bits | `mesh_cache.mesh_bounds` clamps |
| 3 | 44 min | a fitted skin tone went negative | `tint.scaled_tone` clamps at 0 |
| 4 | 52 min | a line lists one Choice twice: two INFOs on one key | `conversation._next` lists each once |
| 5 | 64 min | a talk scene added talks while they were built | `cell._all_talks` runs to a fixed point |
| 6 | 7 min | a merchant chest in an exterior cell made it an "interior" | `vendors.with_chests` keeps interior cells |
| 7 | 84 min | Archive2 fails on relative paths | `ba2_pack._pack` passes absolute ones |

Run 8 finished: 6,204 s; peak 15.6 GB over all processes, 12.7 GB in the
build process; 508,186 records, a 258 MB plugin, a 1.2 GB texture archive,
3.8 GB of sound (150,375 voice files), 8.1 GB in all (2.0 GB of it the
texture staging); 9,920 of 9,920 scripts compile. The other worldspaces
(the Strip, Freeside, Lucky 38 and the rest) are separate in FNV and were
not in it.

<a id="dangling-script-properties"></a>**Dangling script properties.**
FO4Edit found 1,001 unresolved references, 991 of them script properties
naming a record the build never wrote: 752 placed creatures with no FO4
base (`npcs.placed` skips them after `actor_refs` gave them an id), 191
references to talking activators that are not radio stations (REPCON,
Hidden Valley and Hoover Dam intercoms), 52 packages left out. Each
kind reserves its id before knowing the record converts.
`base/dangling_scripts.clear_dangling` runs after the plugin is written:
every VMAD object property naming this plugin's index but no record in it
becomes None, in place (the size does not change). On run 8's plugin:
957 cleared, every VMAD read, 1.4 s; FO4Edit then reports 44 (conditions
whose subject is an unbuilt actor or reference: Black Mountain radio
lines, two terminals, one package), from 1,001.

<a id="worldspace-properties"></a>**Worldspace and cell script properties
(2026-11-03).** A script property naming a worldspace (`WorldSpace` type) was
left unfilled: the EditorID map that fills Cell properties (`cell._cell_names`)
held only interiors and exterior cells. Old World Blues showed it.
`NVDLC03RadarFenceSCRIPT` compares `GetWorldSpace()` with its `NVDLC03BigMT`
property. With the property None, an interior (where `GetWorldSpace()` is also
None) passed the check, so walking into the Mojave Outpost saloon raised the
Perimeter Warning and moved the player to Big MT's start marker. The map now holds
the built worldspaces, and in a DLC build also the masters' named cells and
worldspaces that the built master plugin holds (`_master_places`), so Lonesome
Road's properties for `Lucky38World`, `TheFortWorld` and `GreenhouseWorld01`
fill too. Scripts with a worldspace property: FalloutNV 43, Dead Money 5, Honest Hearts 3,
Lonesome Road 4, Old World Blues 7. No FormIDs moved; confirmed in game on Old
World Blues.

<a id="master-references"></a>**Master references in a mod's script properties
(2026-11-14).** A mod build filled an ObjectReference property only from the
references it places, so a master reference in a cell the mod does not edit was
left None. JSawyer Ultimate's `NVJSawyerSetupQuestSCRIPT` moves four vendor
chests out of its holding cell to master markers and stops once Mick's chest has
left; `SecretSalesMarkerREF` (Mick and Ralph's) and `NellisJanetMarker3` were
None, the `MoveTo` failed, and the setup ran every 5 seconds, showing "JSawyer
Ultimate Edition Loaded" each time. `_master_places` now also holds the masters'
named references their built plugins hold. A reference this build places still
wins. No FormIDs move: only property values change.

Packages and conditions see the masters' cells and references too
(2026-11-25). A DLC's packages and conditions map FNV forms through
`cell._form_map`, which held only the plugin's own cells and references. So
Broken Steel's 0.9 build left out 115 packages for "location not built"
(Rosa's package in the FO3 cell `00067488`), 23 for "target not built" and 5
for "weapon target not built", all naming Fallout3.esm forms the built master
holds. `cell._master_held` now lists every master CELL, WRLD and placed
reference that the built masters hold, with its FO4 FormID (`SourceIds.held`).
`_master_places` names them, and `_form_map` maps them by FormID beneath the
plugin's own. A scratch Broken Steel build afterward: location 115 → 0, target
23 → 1, weapon target 5 → 0, find target not furniture 18 → 3, and the
GetScriptVariable, GetInCell and GetInZone conditions (7) → 0. No FormIDs
move.

<a id="master-seats"></a>**What a master's reference is (2027-01-01, not
played).** Whether a package's target or location is a seat, a bed, a door, an
item or a trigger box, and the references an [in-cell place](#in-cell-places)
can anchor to, came only from the cells the build covers. `Packages` now takes
the built masters' references as well (`cell._other_master_refs`), and every
base of the export says what a reference is. Measured over the 2,775 packages
eight DLC and seven mods hold themselves, one plan changes: Broken Steel's
`DLC03WQ03RosaLeaves` sends Rosa into Rivet City's lower deck, a Fallout3.esm
cell, and disables her on arrival; it kept the bare "in cell" place, which
Fallout 4 reads as the cell's origin, and now goes near a reference on its
navmesh. 110 more plans change for packages a plugin's people only list; the
master's copy of those stays anyway. A base game has no masters, so nothing
changes there.

<a id="formid-properties"></a>**References a script names by FormID
(2026-11-14).** FNV scripts may name a reference by its quoted FormID
(YUP's `"15F316".bDoOnce`, `MoveTo "03015284"`), most of them references
with no EditorID, which a property bound by name could not reach: the
converter wrote `d15F316`, declared nothing, and the script failed to
compile. Such a reference is now the property `TES4Form_<FormID>`
(`constants.formid_property_name`, the export's 8-digit FormID), typed by
its script as a named one is. The build names every placed reference,
actor and creature with no EditorID the same way: its own
(`_ref_name`) and its masters' (`_master_places`; a master's actor through
the master's ledger, read only). No FormIDs move. Placed people and creatures
have this name beside their EditorID (`_actors_by_id`), for a script that
[looks one up](nvse_script_language.md#placed-people).

<a id="unique-actors"></a>**An NPC base named where a reference is meant
(2026-11-14).** FNV resolves a unique NPC's base EditorID to its placed
actor (`Willow.MoveTo`, `SarahWeintraub.GetDead`), and the converter types
that property `Actor` or by the NPC's script. The build bound the NPC_ base,
which FO4's VM refuses ("is not the right type"): Willow, the Vault 21,
Better Brotherhood and TLD scripts. A property of a reference type
(`attach._is_reference_type`) whose name is an NPC or creature base placed
exactly once, by this build or a built master (`cell._unique_actors`), now
binds that actor; an `ActorBase` property (EDE, Joshua) keeps the base.

<a id="reached-worlds"></a>**`--world reached` (2026-10-25).** A whole build from the app passed
only `--world WastelandNV`. When it ran into the MO2 folder, it replaced
the 12-world deploy with WastelandNV alone (285 MB against 383), and
Westside could not be entered: its 44 doors had no worldspace to lead to.
`run.reached_worlds` names the worldspaces a build needs:
- each worldspace a load door leads into (11 worlds: WastelandNV 373
  doors, WastelandNVmini 44, TheStripWorldNew 25, GreenhouseWorld01 22,
  and others);
- each worldspace holding a reference that a script names in its SCRO
  list, on scripts or quest stages. FFEncounterWorld, the freeform
  encounters' holding pen, is reached only by its scripts' MoveTo
  (8 scripts).

TestMap01 and FXInvertedDaylightWorld are reached by nothing and are not
built. The app's whole build passes `--world WastelandNV reached`, which
yields the same 12 worldspaces as the hand-picked list below. With the
12-world build restored, Westside could be entered (played 2026-10-25).

**Every worldspace a door reaches** (WastelandNV, TheStripWorldNew,
Lucky38World, the three Freeside worlds, GamorrahWorld,
GreenhouseWorld01, TheFortWorld, BoulderCityWorld, WastelandNVmini, and
FFEncounterWorld, the freeform encounters' holding pen; not TestMap01 or
FXInvertedDaylightWorld). The first run hit a recursion: a package's
fragment script names a package that names it back, and each was written
again before the other finished; `packages.package` now takes the id
before writing. Then: 7,181 s; peak 12.9 GB (12.8 in the build process);
a 361 MB plugin, a 1.3 GB texture archive, 179,299 voice files; 13,140 of
13,140 scripts compile; 1,080 dangling properties cleared. Dialogue lines
dropped as never true (`GetIsID` on an unbuilt speaker) fell from 24,531
to 3,274, doors leading out of the build from 52 to 0, packages for an
unbuilt location from 58 to 3. Still left out then: 1,036 placed creatures of
121 kinds with no FO4 base (the replacement table's gap; 341 since the
2026-10-25 defaults, [audit fixes](#audit-fixes)).

**Where the time goes.** About an hour of each run is LipGenerator, once
per voice line. A voice file is skipped when it already exists, so a
rebuild into the same Data folder skips it; these runs cleared the
folder each time. *Since 2026-11-06 a line with its own `.lip` skips
LipGenerator* ([lips](research/lip_format.md#built)).

<a id="voice-cache"></a>**Voice files kept aside, not deleted (2026-10-25).** Each whole build
ran about 80,000 lines back through LipGenerator: 81,370 voice files
written and 31,972 deleted as stale in the 12-world build, and 76,981 and
65,793 in the one-world build before it. Lines keep their FormIDs (the
ledger; 98 of them counted), and two identical test-block builds showed
the skip works: 1,963 files, then 0 (694 s, then 100 s). The churn came
from scope. A line's .fuz is written for each FO4 voice type a built NPC
uses, so a build with fewer or other NPCs (one world against twelve, a
replacement table swapping NPCs for a mod's) deleted still-valid files,
and the next build to need them converted them again. `voice.remove_stale`
now moves such a file to `_ba2/VoiceCache/<plugin>/<voice type>/`,
outside what the Main BA2 packs, and `voice.restore` moves it back when a
line needs it. Build log: `voice files kept aside`, `voice files
restored`. Silent lines' `.xwm` files ([silent line](fo4_spikes.md#silent-line))
are set aside the same way; at first only `.fuz` were, so Honest Hearts'
silent `FNV_RobotUniqueRex` lines from a build that still placed Rex
stayed staged and packed (13 files, found by `preflight --audit dlc`).

<a id="sound-archive"></a>**Sounds go in the Main BA2 (2026-10-24).** The
first launch of the full build sat on a black screen at 1% CPU. It was
not hung: the main thread was in `ZwCreateFile` under MO2's
`usvfs_x64.dll`, opening the loose voice files one by one in name order
(sampled from the thread's `OBJECT_ATTRIBUTES`), about 290 a second,
so roughly 10 minutes for 179,414 files. After the last one the
game went on to render. Vanilla keeps its voices in a BA2
(`Fallout4 - Voices.ba2`). The build now writes voice and sound-effect
files to the staging folder (`ba2_pack.sound_root`, `<staging>/Sound`)
and packs them as `<plugin> - Main.ba2` (`pack_main`; General,
uncompressed, since .fuz and .xwm are already compressed), which the game
loads with the plugin. A previous build's loose files in the plugin's own
folders (`Sound/Voice/<plugin>`, `Sound/FX/FNV`) are moved into the
staging folder first (`stage_loose_sounds`), so LipGenerator still skips them.

A plugin that stages no sound at all (each courier pack, once its stale
silent lines are set aside) loses its old `<plugin> - Main.ba2` and record
(`ba2_pack.pack_main`, 2026-11-03); the old archive used to stay and
ship 2 stale player voice files per pack.

**The staging folder lives outside the Data folder (2026-10-29).** It held
292,898 files (9.3 GB: sounds 248,028, textures 12,897, the voice cache
31,972) inside the mod folder, all already in the two BA2s. MO2 lists
every file of an enabled mod in its virtual Data folder, so the Creation
Kit sat at "Initializing Archive" and the game's launch paid the same.
`ba2_pack.staging_root` now keeps it in `output/fo4_cache/ba2/<data folder
name>-<hash>`; an old `<data>/_ba2` moves there on the next build (or goes
when the new one exists), so a build into the mod folder leaves none.

**We write the sound archive ourselves (2026-10-29).** A sampled whole-map
build (128 min) spent 56 min in Archive2 packing the Main BA2: 248,028
files, 5.9 GB, about 1 MB/s, all per-file overhead. One added, moved or
restored voice file repacked all of it, so most rebuilds paid it.
`base/ba2_write.write_general` writes the uncompressed general archive
directly: version 8, flags `0x00100100`, the `0xBAADF00D` marker, data back
to back, then the name table, with both name hashes CRC-32 without the
starting or final inversion over the lowercase backslashed stem and folder.
On that build's sounds it gave Archive2's archive exactly (same size, all
248,028 entries and every file's bytes identical). The archive's record
(`<archive>.json`) now keeps each file's size and time, and a repack copies
the files unchanged since, in contiguous blocks, out of the previous
archive, reading only the rest from disk, 16 at a time. Measured: a first
pack from cold files 607 s (opening 248,028 files dominates); a pack with
nothing changed is skipped after listing the files (21 s). The texture
archive is ours too since 2026-11-11 (`base/ba2_textures`,
[why and the check against Archive2](fo4_ck_replacements.md#ba2)).

<a id="main-archive"></a>**Meshes and materials join the sounds in the Main
BA2 (2026-11-09, built, not played).** The deployed mod still held 63,500
loose files (42,869 meshes, 4,017 materials, 16,179 scripts), and a launch
took about 3.5 minutes to the main menu; MO2's usvfs pays per loose file
(the [sound archive](#sound-archive) note above). `ba2_pack.pack_main`, the
last step of `build_finish.finish` (after the stale prune, so every writer,
the CK's AnimTextData and the gun animation text are in), now packs the
staged sounds plus every file under the data folder's `Meshes` and
`Materials` (`ba2_pack.PACKED`) as `<plugin stem> - Main.ba2`; a DLC build
packs its own folder the same way (`DeadMoney - Main.ba2`). Measured on
the 2026-11-09 build: 46,886 files, 2.29 GB (26,820 AnimTextData `.txt`,
9,119 `.nif`, 4,181 `.hkx`, 2,268 `.btr`, 481 `.bto`, 3,813 `.bgsm`, 204
`.bgem`).

- **Why Main, uncompressed.** `Fallout4.exe` names only ` - Main.ba2`,
  ` - Textures.ba2` and ` - Voices_` as plugin archive suffixes (strings at
  0x2472a78, 0x2472a88, 0x2472ac0); any other general archive needs an ini
  list (`sResourceArchive2List`), which a release cannot rely on. Vanilla
  does the same: `DLCRobot`, `DLCCoast` and `DLCNukaWorld - Main.ba2` hold
  their 3,647 / 32,536 / 27,015 NIFs and their BGSMs uncompressed; only
  `Fallout4 - Meshes.ba2` and `- Materials.ba2` use zlib. So no compression
  (`ba2_write` stays uncompressed): the menu-time cost is per file, not per
  byte.
- **Size.** Main grows from 6.1 GB to about 8.4 GB. The 4 GB worry does not
  hold for FO4: entry offsets are 64-bit, and 46,004 of the 162,795 sound
  entries in the 6.1 GB archive already end past 4 GiB, among them Doc
  Mitchell's lines (offset 5.6 GB), and the roadmap has NPC voices
  working.
- **Voices pack apart (2026-11-12).** The staged `Sound/Voice` goes to
  `<plugin> - Voices_<sLanguage>.ba2`, written only when a voice changed;
  Main keeps the rest
  ([voices-archive](fo4_build_speed.md#voices-archive)).
- **Loose copies leave the Data folder after the build (2026-11-11).** A
  mod or DLC build writes straight into its MO2 mod folder, so the deploy's
  clean-up below never ran for it: on 2026-11-11 the `F3NV - *` folders held
  410,702 loose files, 361,518 of them copies of what the same mod's Main
  archive held. `fo4_import.pipeline.run` now ends with
  `ba2_pack.drop_packed`: every loose file the plugin's own Main or Textures
  archive holds is deleted (a loose file wins over the archive, and MO2's
  usvfs pays for each one at launch). The build still reads those files (the
  stale lists, object LOD, the Creation Kit's animation data list, FaceGen's
  checks, the script compiler's state), so it starts with
  `restore_packed`: each Main-archive file under `PACKED` that is not loose
  is written back from the archive, dated as the archive, so `stale_files`
  does not count it as made by this build, and spelled as the archive
  stores it (`Archive.spelled`): `stale_files` compares spellings with the
  last file list, and a first version that wrote the lowercase names pruned
  all 6,192 `Meshes/Actors` files of a scratch Classic Pack build. Meshes and materials are
  rewritten every build anyway (`elric_cache.write_new`); what the restore
  matters for is what no writer remakes each build: the CK's AnimTextData
  and FaceGen. `--keep-loose` skips the drop, for a build folder that
  `tools.release.fo4_deploy` copies (it drops the archived files itself:
  `archived`, then `remove_shadowing` deletes the mod folder's copies on
  every run, `--delete-stale` or not, since the Play profile sets
  `bInvalidateOlderFiles=1` and an empty `sResourceDataDirsFinal`). The
  app's stages run the same commands, so its mod builds drop too.
- **Scripts join Main (2026-11-11).** `PACKED` holds `Scripts/*.pex` (only
  `.pex`: anything else in `Scripts` stays out). That was 16,189 loose
  scripts in the game's build and each mod's own. Vanilla ships scripts the
  same way: `DLCCoast - Main.ba2` holds 830 `.pex`, `DLCNukaWorld` 908,
  `DLCRobot` 483, each Creation Club `- Main.ba2` its own, and the base
  game's 7,875 are in `Fallout4 - Misc.ba2`. Hotfixes still win:
  `fo4_hotfix` writes loose `.pex` into a separate hotfix mod,
  and a loose file beats an archived one; the deploy clears a hotfix older
  than the build as before ([clearing](fo4_hotfix.md#clearing)). The
  compiler reads the loose `.pex` of its own output folder
  (`missing_pex`, `remove_orphans`), which `restore_packed` gives back.
- **FaceGen joins the archives (2026-11-11).** The faces stage
  (`spike.facegen`) runs after the build and left its FaceGeom NIFs and
  FaceCustomization textures loose until the next build packed them. It
  now restores the Main archive's files, exports, then packs: FaceGeom NIFs
  into Main, the face textures into `- Textures.ba2` (`pack_textures` with
  `prune=False`, since that run staged no texture and must not prune the
  build's), and drops the loose copies. Vanilla does the same:
  `Fallout4 - Meshes.ba2` holds 1,094 FaceGeom NIFs and the texture
  archives the FaceCustomization textures; `DLCCoast` 153 NIFs in Main and
  459 face textures in its Textures archive, `DLCNukaWorld` 224 and 672.
  A staged texture the run did not stage keeps the last pack's signature
  while its file is unchanged, so the next build does not rewrite it.
- <a id="faces-repack"></a>**The faces stage repacks only its own files
  (2026-11-12, not yet built).** On the 2026-11-12 build the faces stage
  spent about 240 s packing Textures, 220 s packing Main and 79 s dropping
  loose copies, after restoring 77,355 files at its start. Two causes. The
  restore dates each file as the archive, so no restored file matched the
  `[size, mtime]` the pack record keeps, and `pack_main` read all 152,521
  entries loose and wrote Main anew. And every face texture is written again
  each run with a new date, so `pack_textures` compressed all of them again.
  Now `ba2_pack.archived` reads the Main archive's entries from its pack
  record (only when the record's `[size, mtime]` matches the archive on
  disk), and `pack_main(..., replaced)` keeps every entry outside the
  plugin's FaceGeom folder as packed (`_held`), plus each FaceGeom NIF this
  run wrote with the same bytes the archive holds. A loose file the archive
  also holds still wins. The restore runs only when there is no matching
  record. For textures, `_move_loose` deletes a loose file whose staged copy
  has the same bytes, so the staged copy keeps its date and the pack's
  signature, and only changed face textures are compressed.
  Measured on a scratch hardlink of the 2026-11-12 Main (79,736 entries,
  3.3 GB, 2,382 FaceGeom NIFs; the voices had moved out): with every face
  written again unchanged, as the per-NPC face cache does, `pack_main`
  writes nothing (10.1 s, nearly all comparing the NIFs). When a face did
  change, Main is written with the other 77,354 entries copied out of the
  old archive: 104 s and 162 s in two runs, and the new file was byte for
  byte the old one. A profile put 157 of the 162 s in writing the file
  (about 21 MB/s on this drive); reading took about 5 s. The Textures side
  is covered by tests only, not timed on the real archive.
- <a id="unchanged-bytes"></a>**Main is written only when a byte changed
  (2026-11-12, not yet built).** A warm build rewrote Main every time (89 s
  on the 2026-11-12 base build, 118 s on the one before), though no mesh was
  converted. `elric_cache.write_new` leaves a file whose bytes already match,
  but touches it so `stale_files` counts it as made by this build, and the
  animation data step writes its 15,663 files again. Each new date broke the
  `[size, mtime]` match against Main's pack record, so `pack_main` read
  69,069 files loose and wrote the 3.3 GB archive again. Now `_held` keeps
  as packed every loose file whose size and date match the record, and,
  when only the date differs, every one whose bytes match the archive's
  copy (`ba2_write.same_bytes`: the archive read once in offset order, the
  loose files 16 at a time). When nothing changed, the record's state is
  the same and Main is not written.
  Measured on a D: copy of the 2026-11-12 Main and its record (79,736
  entries; the staged non-voice sounds read from the build's staging),
  running a warm build's archive steps: `restore_packed` 77,355 files in
  54.0 s, every one touched (8.9 s), `pack_main` 45.5 s with Main not
  written, `drop_packed` 11.2 s. The 45.5 s is the comparing; before, the
  same files were read loose and then the whole archive was written as
  well. Still paid every warm build: the restore and the drop, about 65 s
  here and more on C:. Ending them means each step that reads the restored
  files (`stale_files`, object LOD, the Creation Kit's animation list, the
  script compiler, `write_new`'s own check) reading through the archive
  instead.
- <a id="touched"></a>**Touched files need no compare (2026-11-15, not yet
  built).** The byte compare above still read every file the build touched;
  the main archive stage took 36.4 s of the latest 552 s whole-map build
  (not yet profiled, so the compare's share is not measured). The touches
  are ours, so the build now remembers them: `fo4_import/base/touched.py`
  keeps, in the build process, each file `write_new`, `write_stored` or the
  [animation data skip](research/anim_text_data.md#skip) touched with its
  size and time before the run's first touch and after its last. `_held`
  takes a loose file as packed when Main's record matches its time before
  the touch and its size and time now are the last touch's (nothing wrote
  it since). A write through `write_new` forgets the file; a write
  elsewhere changes its time, so the match fails and the bytes are
  compared as before.
  - **The record follows.** A file kept this way, or by its bytes, goes into
    the record at its time now. When every file is known equal to its
    packed copy, `_pack` writes only the record, not Main. Without that,
    the next build's time before the touch would be this build's and miss
    the old record.
  - **Not covered:** touches in worker processes (the record lives in one
    process; the pools return bytes and the main process writes them), and
    files `restore_packed` wrote back from Main (dated as the archive).
    Both fall back to the byte compare.
- <a id="loose-stash"></a>**The loose copies move aside instead of being
  deleted and written back (2026-11-12, not yet built).** Reading through
  the archive would change about 38 reads in 17 files, plus the script
  compiler and the Creation Kit, which read the folder themselves. Instead
  `drop_packed` moves the Main archive's loose files into
  `ba2_pack.stash_dir` (`loose/<plugin stem>` in the Data folder's staging
  folder, outside the mod folder, so neither MO2, the game nor
  `fo4_deploy` sees it), and `restore_packed` moves them back. On one drive
  a move is a rename: `Meshes` and `Materials` go in one rename each, the
  `.pex` files one by one. Every file keeps its date, so `stale_files` does
  not count it as made and the pack record still matches it. The stash is
  kept only when it is exactly the archive's `Meshes`, `Materials` and
  `.pex` entries and sits on the Data folder's drive. Its stamp holds the
  archive's size and time; when anything repacked Main since (a faces run
  that did not restore, a deploy), the stash is deleted and the restore
  writes from the archive as before. The faces stage brings the stash back
  too, so its drop stashes a complete set again. Windows refuses to
  rename a folder while any program has something in it open (that
  failed the FalloutNV.esm build of 2026-12-26 and the DLC
  Enhancements.esp build of 2026-12-28 in their last step); its files
  then move one by one.
  Measured on a D: copy of the 2026-11-12 Main and record, staging on D:
  too, two warm builds' archive steps in a row:

  | Step | First (no stash) | Second (from the stash) |
  |---|---|---|
  | `restore_packed` (77,355 files) | 42.6 s | 3.6 s |
  | `pack_main` (Main not written either time) | 39.3 s | 11.1 s |
  | `drop_packed` | 7.2 s | 6.7 s |

  The second restore gave back the same files with the same sizes and
  dates, so `pack_main` matched every one on its record without comparing
  bytes.
- **A master folder is read through its archives.** A dependent build reads
  its masters' deployed folders, whose loose copies are gone:
  `ba2_pack.data_file` (the persistent subgraph list,
  `gun_anim_text.merge_persistent`) and `archived_names` (`adopted_scripts`:
  a master script compiled into the master's archive is not compiled again
  into the dependent plugin; preflight's `quest_converted.load_scripts`).
  Meshes go by the master's `<plugin>.meshes.json` as before.
- **Cost.** `write_general` packed 6,000 of those files (298 MB) in 2.1 s
  and read all back byte-identical (`Archive`); the full set is about 16 s
  warm, up to about 2 minutes from cold files (the sound pack's 400 files/s).
  Mesh writers touch every unchanged file, so each build re-reads them all;
  the 6.1 GB of sound is copied out of the previous archive in blocks
  (about 1 GB/s here). The deploy then copies the whole Main archive when it
  changed.
- **Readers.** `fo4_import.app.files.Files` (app, preflight) reads archives
  already; `preflight.dlc_overrides.master_prefixes` now finds a master's
  own-rig skeletons in its archive too. The CK (AnimInfo, FaceGen) runs
  through MO2 and should load a plugin's own archives with it, as it does
  vanilla DLC's; not yet checked on a packed deploy.

<a id="build-files"></a>**The build's records leave the Data folder
(2026-11-11).** Each plugin's build kept its records beside the plugin, in
the game's Data: the stamp (`.build.json`), the stale list (`.files.txt`),
the FormID ledger (`.formids.tsv`), the inputs record (`.inputs.json` and
the `.record/` folder of per-process files), the archive records
(`<archive>.ba2.json`), the finished-mesh list (`.meshes.json`), the CK
animation list and key (`.animinfo.txt`, `.animinfo.key`; deleted by
builds since 2026-11-11, which write that data themselves), and the script
compiler's `Scripts/compile_state.json`: 818 files in the `F3NV - *`
folders. They now live in `F3NV_Build.mohidden` beside the plugin
(`fo4_import.base.build_files`; `Scripts/F3NV_Build.mohidden` for the
compiler's state). MO2 and its usvfs skip every `.mohidden` path, so the
game and the CK see none of them, and the records still travel with the
plugin's folder, where every reader finds them from the plugin's path: the
build stamp, the ledger a dependent build reads from its master's folder,
`fo4_deploy`, `fo4_hotfix`, `fo4_install_check`, preflight, the app.
`moved_in` is the one place a record's path is made: a record an older
build left beside the plugin moves into the folder on first use, or, with
both there, the newer one stays, so no ledger is lost. The deploy copies
the folder but the inputs record. A tool on the new code moves an old
folder's records, so a build on older code reading the same folder no
longer finds its ledger: run every build on the new code once one has.

<a id="clip-cache"></a>**FNV clips decoded once (2026-10-29).** The same
build spent about 12 min decoding FNV `.kf` clips (guns, idles, creature
rigs), most of it the B-spline basis computed one sample at a time in pure
Python. `kf_decode.basis_matrix` computes every sample's weights at once
(the same recurrence, zero-division guards and half-open base case): 45 real
clips (2,850 tracks) decode 4.7 times faster, the samples within 1.1e-13 of
before. `fo4_import/havok/kf_cache.decoded` keeps each `.kf`'s decoded clips
in the work cache by the file's bytes and the decoder's code tag, and the
last 256 in memory (one gun reads its aim clip several times); each caller
gets fresh copies, since `split_root_motion` works in place.

Measured on the same whole-map build, rebuilt with both changes (clip cache
filled during the run): 7,712 s to 2,046 s. Largest left: gun clip
retargeting (430 s, the retarget math, not decoding), placed references
(476 s), NPCs (291 s), worldspace groups (288 s).

<a id="terrain-lod"></a>**Terrain LOD from FNV's own tiles (built 2026-10-24, played; the Freeside grid fix played 2026-11-01; the texture half-turn not played).**
FNV ships its terrain LOD prebuilt: per worldspace,
`meshes/landscape/lod/<world>/<world>.level<L>.x<X>.y<Y>.nif` (1,360 for
WastelandNV: 1,024 level-4, 256 level-8, 64 level-16, 16 level-32, the
whole 128 by 128 cells from (-64, -64)) and a diffuse and normal map per
tile. FO4's layout, read from vanilla (`Fallout4 - Meshes.ba2`) and
Project Mojave:
- `Meshes/Terrain/<world>/<world>.<L>.<X>.<Y>.btr`, named by the tile's
  south-west cell as FNV's are. One `BSMultiBoundNode` "chunk", one
  `BSTriShape` "Land" with scale L and positions in tile units (world / L),
  vertex layout `0x300000000203` (half position, UV; no normals, as FNV's
  tiles have none), shader type 18 (LOD land), a `BSMultiBoundAABB` in
  world units. Commonwealth tiles add a `WATER` shape; Mojave's do not.
- `Textures/Terrain/<world>/<world>.<L>.<X>.<Y>.dds` and `_msn.dds`.
- `LODSettings/<world>.lod`, 16 bytes: south-west cell (two int16), size
  in cells, lowest and highest level (Commonwealth -96, -96, 256, 4, 32;
  Mojave -50, -50, 128, 4, 32). The size is a power-of-two count of
  top-level tiles across in every vanilla grid (Commonwealth 8, Diamond
  City 1), however many tiles exist (Commonwealth fills 6 x 6 of its 8 x 8
  level-32 slots). Freeside's three worlds came out 24 cells at top level
  8, 3 across, and crashed the game in `BGSBtrDB` `FlushReleases` on
  load; `lod_settings` rounds up (Freeside to 32), confirmed in game
  2026-11-01.
  <a id="lone-tile"></a>*A grid is never one level-4 tile* (#295). The game
  shows a node of the lowest level by itself; a higher node only when the
  player is far outside its square, else its four children. A node with no
  loaded node above it is queued as a `BGSQueuedTerrainInitialLoad`, whose
  check (Fallout4.exe 1.11.240, RVA `7DE8A0`) reads the parent node with no
  test for none. A grid of one level-4 tile is that node with no parent, so
  every entry crashes (`+07DE8A8`, from `TES::LeaveInterior`). Two of the 61
  grids of the 2026-12-30 bake were 4 cells at levels 4 to 4: `CitadelWorld`
  and `DLC03CitadelWorld`, the Citadel's courtyard. They get 8 cells, as the
  Oasis grove, Mama Dolce's and the Higgs village have. The three grids of
  one level-16 tile, and Diamond City's one level-32 tile, are safe: the
  player stands inside them.
- The WRLD record needs nothing for it: Mojave's has no field ours lacks
  but `MHDT` and `ICON`.

`spike/terrain_lod.py` converts each tile's land shape (its largest; a
second 3-triangle shape some tiles carry is dropped). FNV's UVs run
mirrored (u = 1 - x, v = y; FO4's u = x, v = 1 - y). Each FNV tile holds
two shapes: the land (a shaded NiTriShape with UVs) and its LOD water (a
BSSegmentedTriShape with no properties: Lake Mead flat at 2600, the
Colorado at -2300). Taking the larger shape picked the water on 17 tiles
around Lake Mead and Hoover Dam (x 12 to 28; e.g. 4.28.12: water 3,825
vertices, land 1,773), drawn with the land texture; through the holes it
left, the tile skirts (edge vertices dropped to -14098, on every FNV
tile) showed as grey walls from The Fort. `land_shape` now takes the
shaded shape. That alone left The Fort's view unchanged: the land shapes
carry skirts too, each border vertex repeated at -14098, and where FO4
lowers or hides a neighbour they stand as walls. `without_skirts` drops
every triangle touching a border vertex that lies under another at the same
x, y (4.20.8: 4,207 to 4,044 triangles, lowest vertex -14098 to 2600).
With them gone the cracks between tiles showed, so `with_skirts` hangs
vanilla's instead: every border point repeated 1,000 units below itself per
level step (1,000 at level 4 to 4,000 at 32, as the Commonwealth's tiles),
facing out ([Phase 0](fo4_terrain_lod_plan.md#p0)). The water shapes
became each tile's `WATER` node on 2026-11-09 ([distant water](#distant-water));
FNV's land under the lake is flattened to its surface with a lake-coloured
diffuse, and stays under the water as FNV's does. The
dark rectangles in the tiles east of The Fort are the Legion tents'
footprints baked into FNV's LOD diffuse, which FNV's object LOD covers. The
first play-test (FNV's UVs and textures kept as they were) showed the LOD
dark blue and pushing through the land near the player. FO4 reads a tile's
normal map by name (`Data\Textures\Terrain\%s\%s.%u.%i.%i_msn.DDS` in
Fallout4.exe), not only through the mesh, so both textures now turn half a
turn into FO4's layout and the UVs follow (u = x, v = 1 - y, checked on
every vertex); a model-space normal does not change when its image turns.
Not yet played. FO4 lowers LOD land under loaded cells in its shader
(`fLODLandDropAmount`); the heights need nothing: both FNV's and Project
Mojave's level-4 tiles sit exactly on their land (median difference 0). Both normal maps are model space;
correlating each texel with its triangle's face normal on one tile per
game showed FNV stores x, y, z in R, G, B (blue the up axis, mean 0.81)
and FO4 x, z, y (green up, mean 0.90; blue follows y), so the normal map's
green and blue swap. Textures go through `stage_texture` into the texture
BA2; the meshes are loose. A full WastelandNV run takes 97 s cold (most of
it the 1,360 normal maps through texconv); the meshes are work-cached and
the textures skipped while staged and current. The first every-world build
after this stopped on Lucky38World: 6 of its 135 tile meshes have no
textures (level 4, x-16 y-12 among them). `tiles` now leaves out a tile
missing its diffuse or normal map; every other world keeps all its tiles.

<a id="terrain-lod-from-land"></a>**Tiles from the land (built 2026-11-26, the default since 2026-12-21, played).**
Every worldspace with its own `LAND` gets its tiles from it
(`spike/terrain_land.py`) instead of FNV's: the land shape and normal map
from `VHGT`, the diffuse from the `LAND` texture layers and `VCLR`. The tile
list, `LODSettings` and file layout are the same, and the FNV tile's water is
carried over. FNV's own tiles, described above, are now only the fallback for
a world without `LAND` or one that uses its parent's (`PNAM` Use Land Data).
Same-level neighbours share every edge point (0 gaps over all of WastelandNV)
and the surface sits closer to the land than FNV's at every level. Design,
measurements and quality presets:
[terrain LOD plan](fo4_terrain_lod_plan.md#p2).

<a id="lod-bake"></a>**Where it is baked.** Terrain and object LOD are no
longer part of a plugin build. `pipeline/lod_bake.py` bakes both for the whole
load order into one mod, `F3NV - LOD`
([Phase 5](fo4_terrain_lod_plan.md#p5)). On request it also writes
[terrain shadow maps](fo4_terrain_lod_plan.md#shadow-maps) for Community
Shaders.

<a id="terrain-lod-world-frame"></a>**Tiles authored in world coordinates (2026-11-23, played 2026-12-20).**
Vanilla's `.btr` positions are the tile's own frame, 0 to 4,096 tile units
across (every Commonwealth tile, out to cell -96), and so are every FNV
tile's and 14 of Fallout 3's 15 LOD worlds' (0 to 16,384 world units).
Fallout 3's `washmontop` alone authors its tiles' land in world coordinates
(tile 4.60.-25: x 245,760 to 262,144). Taken as tile
frame, every one of its tiles was drawn a tile corner away, and the 8 past
cell 64 overflowed the half floats (`overflow encountered in cast`, the first
Fallout 3 build with 0.5): world / 4 passes 65,504, so their positions and
bounds were NaN. `tile_origin` takes the tile's corner (from its name) off
a tile whose land lies wholly in its world square, and the same off its
water; a tile in its own frame, or at the origin, is unchanged.

<a id="distant-water"></a>**Distant water (code 2026-11-09, played 2026-12-20).**
Vanilla's layout, read from `Fallout4 - Meshes.ba2`: 2,083 of the
Commonwealth's 3,060 `.btr` carry water. After the land's texture set comes
a `BSMultiBoundNode` named `WATER` (its own `BSMultiBound` and
`BSMultiBoundAABB`). It holds one shape per water body (most tiles have 1;
22 have 2, 5 have 3), each with a `BSEffectShaderProperty` that has no
texture: flags 0x80000000 and 1, clamp 3, lighting influence 255, soft
depth 100. The shape's vertex layout is `0x100000000002`: half-float
positions only, in tile units scaled by the level like the land's. Level
4's shape is a `BSSubIndexTriShape` with 16 segments, one per cell
((cell x - tile x) * 4 + (cell y - tile y), as object LOD's). Each segment
gives its start (3 x its first triangle) and its triangle count; an empty
one is (0, 0), with no parent and no sub-segments. That is what lets the
engine hide a loaded cell's water. Levels 8 to 32 use a plain
`BSTriShape`. The root's children are then land and `WATER`, and the
land's multi-bound comes last.

FNV's water is every unshaded shape in the tile (a `BSSegmentedTriShape`
or `NiTriShape`, no properties). Its positions are in the tile's frame like
the land's. The translation is the tile's corner or zero; a shape with a
zero translation on a tile away from the origin is empty. Its skirts are
walls hanging from every edge: down to -14098, or to lower water at a step
in the Colorado (-2966, -8532). `water_shape` joins the shapes and drops
every triangle with no area seen from above, which removes every wall and
keeps each surface. `_water_blocks` then writes vanilla's node. It cuts
level 4 into cell segments, giving each triangle to the cell holding its
centre (FNV's own water already splits at cell edges). It reaches 32 units
past the tile edge, as FNV's does. The water material is the worldspace's
LOD water type, which `NAM3` copies from the Commonwealth, at FNV's own
heights.

Measured on the export, with no game build: 163 of WastelandNV's 1,360
tiles carry water. On Lake Mead's tile 4.28.12, 4,926 triangles become
3,878, all at 2600, spread over the 16 segments (147 to 338 triangles
each). The level-32 tile 0.0 holds five water heights (-2300, 2290,
2600, 3000, 4050). All 1,360 tiles convert and read back in 53 s on one
thread, cached after that. The land stand-in under Lake Mead lies at
2600, the same height as the water. If the two flicker from afar, the
fix is to lower that land, not the water. Checked by
`test_fo4_terrain_lod.py`'s Lake Mead test.

<a id="all-water-tiles"></a>**All-water tiles need land (D65, D83, not built or played).**
Where a tile is all water, FNV collapses its land: every triangle sits on
one point of the water's surface. Dropping triangles with no area then left
a land shape with 0 triangles, 1 vertex and 12 bytes of data. The 16 built
`Main.ba2` hold 23 of them: 19 in Point Lookout, 4 in WastelandNV (20,-48;
20,-52; 28,12; 32,8). No vanilla `.btr` (8,271) has one.

Fallout 4 does not survive such a shape (decompiled, RVAs of the unpacked
exe). `BSTriShape`'s loader (`0x16da0f0`) skips a shape's buffers only when
its **data size** is 0, so 12 bytes of vertices with no triangles reach
`0x1818910`, which asks for a vertex buffer and a 0-byte index buffer. The
vertex side swaps a 0-byte request for a shared dummy (`0x181a4a0`); the
index side does not. The buffer heap (`0x18530c0`) then gives the 0-byte
block and the free block after it the same offset, and its tree of blocks
by offset refuses the second. From then on freeing a nearby buffer can free
the wrong block or erase a node the tree never held, on the one thread that
serves every buffer request.

Checked by running the exe's own allocate (`0x1854f10`) and free
(`0x1855100`) in an emulator on one heap, 10,000 random allocations and
frees a run: 275 runs without a 0-byte buffer had no fault. With 2 of them,
331 of 462 runs gave two live buffers the same memory, 19 crashed and 20
looped forever; with 19, 5 of 60 crashed and 20 looped. Three of the crashes
were at `0x1854ad4`, the Point Lookout crash log's address (D83). The other
log's, `0x1854cc0` in the same function, did not come up.

In the test runs, every such crash or freeze came with a bad tile in range.
Both D83 crashes and the 12-04 (D65), 12-08 (D85) and 12-12 freezes followed
a move to WastelandNV cell 23,9 (`00131F98`, 21,900 units from tile 28,12;
not the Strip) or a visit to Point Lookout (`0101205F` is 247 units from
tile 7,0). Seven other runs through cell 23,9 finished, as damage to the
heap shows only when a later free meets it. No dump of a hung game exists.

Vanilla keeps land under open water: a flat sheet with skirts, 450 under
the surface in Far Harbor (land 0, water 450), 802 off the Commonwealth.
`sea_floor` writes the same, 450 under the height FNV gave the collapsed
triangles. `pack_tri_shape` also drops the vertices of any shape with no
triangles, so its data size is 0. The empty shapes in converted guns were
already written that way and are harmless.

<a id="imposters"></a>**FNV's imposters are left out (built 2026-10-24, not yet played).**
Playing the whole map showed grey, low-detail copies of the Freeside
overpass and the Strip wall standing over the real ones at the North Gate
(`OverpassRampLo01Imposter01`, `NVStripWallImposter*`, textured with
`McCarranWall_Imposter.dds`). FNV places 216 such references in
WastelandNV (210 persistent) beside the real objects, and shows each only
from inside a region that lists it: region data type 8 (Imposter), an
`RDID` list of references, in 18 regions naming 290 references
(`StripImposter` 222, `StripImposterBlackMountain` 195,
`StripImposterJacobstown` 190, the Freeside worlds' 3 to 9 each). That is
how the Strip's skyline shows from Black Mountain without doubling up
close. FO4 has no region-gated references, so `imposters.imposters()` reads
the lists from FalloutNV.esm and `Exterior` leaves those references out;
the distant skyline is object LOD's job. The exceptions are the lights
([distant lights](#distant-lights)) and the things that stand where they
show ([near imposters](#near-imposters)).

<a id="distant-lights"></a>**Distant lights at night (built 2026-11-09, widened 2026-12-24 for #280, not played).**
- **How FNV lights its landmarks from afar.** Not through LOD: none of
  FNV's 692 or FO3's 555 `_lod.nif`, nor their 4,816 shipped LOD blocks,
  has a glow map. FNV places separate light meshes on the distant casinos
  (`Lucky38LightsWL`, `TopsHotelLightsWL`, `UltraLuxeWindowGlowsWL`,
  `GomorrahLightsWL`, `NVFreesideSignLargeLightsImposter`, the
  `NVStripLightsPollition` cards), shows them as region imposters, and
  `Lucky38LightScript` lights them from 20:00 to 06:00. FO3 has no region
  imposters.
- **How Fallout 4 does it.** The same way: Is Full LOD references with
  effect-shader meshes (`DLC04LODlightFX_*` over Nuka-World,
  `DiamondCityCloudGlow01`). Of its 802 `.bto`, none holds a glow shape.
- **The rule** (`spike/glow_cards.py`): keep a region imposter whose base's
  script reads the hour (`GetCurrentTime`) and whose mesh gives light (a
  shape unlit, or lit with a glow map) with no solid shape (lit, without an
  alpha property or alpha controller). 70 of FNV's 290 qualify: the 38 kept
  since 2026-11-09, plus every Lucky 38 light (16), `TopsHotelLightsWL` and
  its closer copy (5), the Ultra-Luxe's window glows (7), and the Freeside
  sign's lights (4). The old rule wanted every shape unlit and blended, which
  one glow-mapped or unblended shape failed.
- **Cost,** in the busiest region (`StripImposter`, at night): 12 references
  for 9, 32 shapes for 14, 29,417 triangles for 10,818, 1.54 MB of FNV's
  textures for 0.35. By day the group is disabled.
- **Kept out:** 213 skyline copies (no light) and the explosion
  `SecAnimFX2`. Six of the Strip's own signs and lights were left out too
  until #292 ([near imposters](#near-imposters)).
- **Showing them:** persistent, Is Full LOD (REFR 0x10000), starting
  disabled, switched by the [gate](fo4_look.md#route-horizon). The Lucky
  38's have an enable parent, `StripSteamActivate` (the plain lights, or
  the `02` set until the El Dorado substation powers the tower), and FO4
  [ignores Enable](#enable-children) on such a reference. They are written
  without XESP; the script of their group's Show effect reads the parent
  as the effect starts and every 5 s while it lasts (built 2026-12-25, not
  played).
  - **What failed.** The Tops, Gomorrah and the Ultra-Luxe lit and the tower
    stayed dark, on two builds: first with `GetDisabled` on the parent as a
    condition, then with the script. The test save was from 2026-12-19, older
    than the tower's abilities, and [never got them](#alias-abilities). With
    the gate quest stopped and started in that same save, all nine light
    checks pass in Freeside and on Black Mountain, with and without the
    tower's power (played 2026-12-25).
  - **So the conditions were never shown to be at fault.** Fallout4.esm has
    none like them: in its SPEL, MGEF and ENCH records all 48 conditions run
    on a named reference name the player, and its 26 `GetDisabled` ones are
    all in terminals. The script stays, being the one that has played.
  - **Nothing else does it.** Of all built plugins, only this gate's 32
    conditions ran on a placed reference in a SPEL, MGEF, ENCH or ALCH.
  - **Why not a global kept by the [region watch](fo4_regions.md#built).**
    It works on paper too, but every plugin builds that quest, so all 26
    would need a rebuild; only FalloutNV.esm has gate groups.
- **Other landmarks** (Hoover Dam, Megaton, Rivet City) have no such lights
  and were dark from afar in the old games; what lighting them would take is
  in the [plan](fo4_distant_glow_plan.md).

<a id="alias-abilities"></a>**Abilities given by a quest alias, in an older save (built 2026-12-25, not played).**
- **The gap.** An alias's spells (ALSP) are given as the alias fills, once,
  when its quest starts. A quest already running in a save keeps its filled
  alias, so a spell added to the record later never reaches the player.
  Measured in a save from 2026-12-19: `HasSpell` is 1 for an ability of that
  time and 0 for one added on 2026-12-24, and 1 once the quest is stopped and
  started.
- **What it reached.** Of all built plugins, one quest gives spells this way:
  the [region imposter gate](fo4_look.md#route-horizon) in FalloutNV.esm, 32
  abilities, 12 of them from before 2026-12-24. The
  [near imposters](#near-imposters) add more there and a gate in three DLC.
- **Built.** The gate writes a second start-game quest,
  `FNV_ImposterAbilities_<plugin>`, with the same abilities. A quest a save has
  never seen starts in it. Its script (`F3NV_PlayerAbilities`) gives the player
  each ability they lack, 5 seconds after it starts, so that a new game's alias
  gives them first, and on every load, so abilities added later arrive too.
- A new quest that gives the player abilities by alias needs the same.
- **Both quests are the plugin's [own](fo4_plugin_layout.md#plugin-own-records).** A DLC
  that asked its masters got FalloutNV.esm's gate quest, and its groups would have had no
  quest of their own. FalloutNV.esm's id is the same either way.

<a id="near-imposters"></a>**Imposters that are the thing itself (#292, written 2026-12-25, not built or played).**
FNV's region `TheStripLights` lists 12 lights standing on the Strip. Six were
kept as night lights; `TheTopsSignLights`, `Vault21SignLights` and
`Lucky38SignGlow` (solid tubes that stay by day), and `TopsCasinoLights`,
`GomorrahLightsAlwaysOn` and `UltraLuxeGlows` (lit all day) were left out as
skyline copies, though nothing else stands for them on the Strip.
- **When FNV shows an imposter.** While the player is in a region listing it,
  near or far, at any hour: the engine hides the lists of the regions left and
  shows those of the regions entered (`0x0094CAE0`, `SetImposterVisible`
  `0x004F24E0`). The hour is only ever the base's script. `TheStripLights` is
  one square over the whole playable Strip (`TheStripWorldNew`, FNV's only
  Strip worldspace), so there the six always show. The wasteland, Freeside and
  the Gomorrah courtyard have copies of their own under other regions, none of
  these six; the courtyard's own Tops sign (`001201B6`) is no imposter.
- **The rule** (`glow_cards.near_imposters`): a region in which one of the
  references it lists stands (position inside its polygons, same worldspace)
  shows its own surroundings, so its whole list is kept. A region holding none
  of its list shows a view from outside. It splits cleanly in FNV: every
  region holds all its list or none of it, but for the Gomorrah courtyard
  (2 of 6, all night lights already). The skyline regions hold 0 of 222, 195,
  190 and 66.
- **Showing them:** the same [gate](fo4_look.md#route-horizon), with no hour
  (ability `FNV_ImposterGate_<regions>_Always`: Show and Hide, no Day). The
  night groups keep their keys, so no FormID moves.
- **No doubles.** The kept copies for the wasteland, Freeside and courtyard
  stand in other worldspaces, and a kept imposter starts disabled without FNV's
  distant flag, so it gets no object LOD row.
- **What changes,** by plugin (FO3, its DLC and the other New Vegas DLC have no
  region of this kind that qualifies):

  | Plugin | Region | References |
  |---|---|---|
  | FalloutNV | `TheStripLights` | the six |
  | DeadMoney | `NVDLC01SierraMadreVilla`, `NVDLC01SierraMadreETN` | the Sierra Madre's exterior, 1 each |
  | OldWorldBlues | `NVDLC03imposter02` | 15: 6 + 6 light beams, 2 circles, `NVDLC03X13Decal01` |
  | LonesomeRoad | `NVDLC04DivideRadioTowers` | 7: 2 radio towers, 5 sandstorm sheets |
  | The Frontier (mod) | `TFregionCloudsImposter`, `TFRegionFactoryImposter` | 5: 2 cloud groups, the factory, 2 chimneys |

<a id="far-shadows"></a>**Kept imposters cast no shadow, or the game hangs (#379, written 2026-12-26, not built or played).**
The Strip froze for good five times on the laptop, each time the player was moved
north to Gomorrah, whichever way the camera looked.
- **What hangs.** The render thread, in `Fallout4.exe+0x221F620` (1.11.240),
  drawing the shadow map of one of our outdoor omni shadow lights
  (`FNV_StripLightKeyNeutral_Shadow`). A shadow map's shapes are kept in linked
  lists filled from the front (`0x2221EA0`), and one list's last shape pointed
  back at its first, so it had no end. The shapes were the Tops sign's.
- **Why.** Such a light gathers its casters from a list of cells
  (`light+0x1B8`). In all three lists read in the hung game the persistent
  cell stands twice (places 1 and 27), every other cell once. What hangs from
  that cell is what is flagged Is Full LOD, so every caster in it is added
  twice, and the second time closes the loop. This is Fallout 4's own fault.
  Vanilla hardly meets it: Fallout4.esm has 7 outdoor omni shadow lights, and
  its Is Full LOD references near them are clouds, mist and glows.
- **Distance does not help.** The sign's shapes stood 836 to 2,136
  units past the lamp's radius of 325. A rule on lamps near signs would have
  missed it.
- **What casts** (`0x217B8F0`): a lit shape with Cast Shadows, flags1 bit 9. A
  shape without it is never added. Effect shapes never are.
- **The rule** (`glow_cards.unshadowed_bases`, `statics.unshadowed`): a base a
  kept imposter places gets its mesh as `<name>_unshadowed.nif`, on copies of
  its materials that cast no shadow.
- **What changes:** 45 lit shapes in 13 meshes. FalloutNV 35 (the Tops sign 9,
  the Lucky 38 sign 11, the Vault 21 sign 7, the rest window quads and the
  Freeside sign), LonesomeRoad 6 (the radio towers), DeadMoney 3 (the Sierra
  Madre), OldWorldBlues 1 (a decal). FO3 and its DLC keep no imposter. No
  FormID moves. Four of these bases also stand as ordinary references, 26 in
  all: the courtyard's Tops sign, three sky glows and 22 sandstorm sheets.
- **Dead Money would have been next:** its villa has 113 such lights, and the
  Sierra Madre is to stand over it Is Full LOD ([#319](#far-imposters)).

<a id="far-imposters"></a>**Far views with nothing behind them, and scripted effects (#319, written 2026-12-25, not built or played).**
Leaving a far region's list out is right only when it copies something real.
- **The rule** (`far_imposters.backdrops`): a list copies when a Visible When
  Distant reference, or another reference of the same base, stands in the mesh
  box of one of the things it lists (same worldspace, not itself listed). The
  object LOD already draws that. A list for which none does has nothing behind
  it, so all of it is kept.
- **Measured.** The Strip's skyline lists copy: 110 of `StripImposter`'s 222
  have a distant object in their box, 97 of 190 (Jacobstown), 91 of 195 (Black
  Mountain), 47 of 66 (far hotels). FNV's lists with none are the night lights
  on the casinos, kept already. Old World Blues' canyon walls and crystal copy
  (1, 173 and 78 distant objects in their boxes), and so do two of its decals,
  each beside another of the same base.
- **Scripted ones** (`far_imposters.scripted`): an imposter a script names is
  that script's own effect. All of them are only played (`PlayGroup`), never
  enabled or disabled, so the gate does not fight a script.
- **What comes back,** behind the same gate, by day and night:

  | Plugin | Region | References |
  |---|---|---|
  | FalloutNV | `VMapLegateCamp` | the Fort burning, seen from Legate's Camp (`vLegateCampFortFireFX`) |
  | DeadMoney | `NVDLC01SierraMadreVillaD`, `VillaC`, `ETS`, `WTN`, `WTS` | the Sierra Madre's exterior, 1 each |
  | LonesomeRoad | `NVDLC04VistaRegion` | 3 far radio towers |
  | LonesomeRoad | `vMapCanSupportPCHere` | the 2 nuclear explosions its ending plays |

- **To look at in play.** The explosions' region covers most of the Mojave.
  Their solid parts have no opacity and their particle emitters no sequence
  until a script plays them, as in FNV, so nothing should show before the
  ending.

<a id="imposter-plays"></a>**A play on an imposter that is still hidden (#319, written 2026-12-27, not built or played).**
The Fort's fire never showed from Legate Camp, though its reference was on.
- **What FNV shows.** Nothing, in an ordinary run. Only
  `VHDIndependentEndingTriggerSCRIPT` plays it (`vLegateCampFortFireFX.playgroup
  backward 1`), in an Independent or House battle and only while
  `VHDIndependentBattle.bSecuritronVaultActive` is exactly 1; then it turns its
  trigger off.
  - The switch in the east power plant sets 1. The next trigger, on the way out
    (154238, `VHDSecuritronVaultSCRIPT`), sets 2 and the quest's script 3 two
    seconds later. That trigger is also the only thing that sets stage 40,
    "Deal with the Legate". So a player who follows the quest reaches the camp
    at 3 and sees no fire; one who gets round that trigger sees it.
  - `fortfirefx.nif` rests with its four glow sheets at alpha 0 and all 45
    emitters idle. `Forward` is an explosion, played by no script.
    `Backward` loops: 4 fires, 4 smokes and the 4 glows at alpha 1. Our mesh
    carries all of it.
  - So a picture taken without that script shows nothing, in FNV as in FO4.
- **Why ours stayed dark even at 1.** The gate door sets the player down inside
  the trigger's box, so the script runs on arrival. FNV only culls an imposter
  outside its region (`SetImposterVisible` 0x004F24E0, `SetAppCulled`), and
  `PlayGroup` (0x005C0DF0) needs no more than its 3D. Ours is disabled until
  the region watch's next look (every 2 s) and the ability's condition.
  `WaitFor3DLoad` returns false at once for a disabled reference (1.11.240,
  `+0x115F1B0`, form flag 0x800), so the play was skipped and nothing repeated it (stage 50
  turns the trigger on once more, at the end of the camp's fight).
- **What it is not.** A static plays sequences: `PlayGamebryoAnimation`
  (`+0x115AAA0`) asks for 3D and a controller manager, never the base's type,
  and a cell updates every reference whose mesh has BSXFlags bit 0 and
  controllers (`AttachReference3D` in the 1.10.163 source).
- **The rule.** A `PlayGroup` on a reference some region lists
  (`anim_store_falloutnv.is_imposter`) is recorded before the 3D test
  (`TES4Polyfill.AnimPlayed`). The gate, having enabled a reference, plays what
  is recorded and still running (`ResumeAnim`): a repeating sequence always, a
  one-time one within its own length. Leaving the region and coming back works
  the same way.
- **What it reaches.** Six references in both games and their DLC, in four
  scripts. FO3 has no imposters.

  | Plugin | References | Played |
  |---|---|---|
  | FalloutNV | the Fort's fire | on arrival, inside the trigger |
  | LonesomeRoad | 3 far radio towers' lamps | 0, 1 and 2 s after a trigger 144 units from where the way in lands |
  | LonesomeRoad | the 2 nuclear explosions (73 s) | by the ending's triggers, walked to, so normally shown by then |

<a id="object-lod"></a>**Object LOD from FNV's LOD meshes (built 2026-10-31, played on the 2026-10-31 8:28 PM build; its play-test fixes not played).**
FO4's layout, read from vanilla (`Fallout4 - Meshes.ba2`: 497 `.bto`,
Commonwealth 344 level 4, 97 level 8, 20 level 16, 4 level 32) and
Project Mojave (79 for its Mojave worldspace, levels 4 to 16):
- `Meshes/Terrain/<world>/Objects/<world>.<L>.<X>.<Y>.bto`: a root
  `NiNode` "obj", per texture a `BSMultiBoundNode` holding a
  `BSSubIndexTriShape` whose lighting shader (flags 0x80400001, 5) names
  the atlas, `BSMultiBound`, `BSMultiBoundAABB`.
- The atlas `Textures/Terrain/<world>/Objects/<world>.Objects.dds` with
  `_n` and `_s` (Commonwealth 4096 x 2048, BC1, BC5, BC5; Diamond City
  2048 x 2048). Project Mojave's `.bto` name the same files in lower case.
- The STAT keeps Has Distant LOD (0x8000) and `MNAM`: four 260-byte,
  zero-padded mesh paths under `Meshes`, levels 4, 8, 16 and 32. Of
  Fallout4.esm's 3,449 flagged statics, 3,436 carry one; 2,215 name one
  mesh at levels 4 and 8 only (median size 496 units), 229 the same at
  4, 8 and 16 (median 1,040). Project Mojave: 84 of 94 at 4 and 8.

What we write:
1. **The STAT** (`spike/object_lod.py` `ObjectLod.stat`): FNV's flag on
   469 of 6,785 statics (Fallout 3: 344 of 5,803) kept, `MNAM` naming the
   converted `_lod.nif` at levels 4 and 8, and 16 for a static at least
   `LOD16_MIN_SIZE` (1,200 units, `lod_gen`'s gate) across. Every flagged
   FNV static ships a `_lod.nif` (692 files); Fallout 3 lacks one for 6
   (Megaton's destroyed walls, 1,415 to 4,842 units), and a flagged static
   at least `LOD8_MIN_SIZE` (800) across without one gets `lod_far_gen`'s
   reduction of its full model, converted the same way. The LOD meshes go
   through the static mesh path (`builder.mesh`), so Elric and the stale
   file list see them like any other mesh.
2. **The input list** (`ObjectLod.add`, `ObjectLod.write`): every
   reference `_placed` and `_part_refs` write in a worldspace whose base
   has `MNAM`, with the FormID, flags, position and rotation the REFR got,
   in xEdit's FO4 row layout (`wbLOD.pas`: reference, flags, position,
   rotation in degrees, scale, base EditorID, flags, material, full model,
   four LOD models, enable parent, material swaps, part transform). A
   reference that starts disabled is left out unless it is flagged
   Visible When Distant itself or has an enable parent, as xEdit does
   ([quest-changed landmarks](fo4_terrain_lod_plan.md#trees-and-toggles)).
   Written to
   `output/fo4_cache/object_lod/<Data folder key>/<world>.txt`, outside the
   Data folder.
3. **The pass** (`pipeline/object_lod.py`, run by the
   [LOD bake](#lod-bake)): per worldspace with terrain LOD (its
   `LODSettings` gives the cell grid), the atlas (`pipeline/lod_atlas.py`),
   then `LODGenx64.exe` with `GameMode=FO4` through `lod_gen.run_lodgen`.
   The run is cached: its key is the list, the LOD meshes and materials
   they name, the atlas map and the worldspace's `.btr` (LODGen drops faces
   under the land); a hit copies the kept `.bto` back. The log gets one
   line per worldspace (`object LOD <world>: <outcome>, N tiles, Ns`).
   LODGen's own output (its settings header and a line per tile, about 800
   lines for New Vegas) is held (`quiet_lodgen`) and printed only when the
   run fails; `run_lodgen`'s WARNING and ERROR lines always print.
4. <a id="object-lod-masters"></a>**A master's LOD meshes** (2026-11-22).
   LODGen reads every mesh under its one `PathData`, the plugin's own
   folder, and a mesh it cannot find aborts the whole worldspace (exit
   404, no tiles). A DLC's or mod's world places the game's statics, and
   their `_lod.nif` ship in the master's `Main` archive. So 14 worlds had
   no distant objects: Honest Hearts' Zion Canyon (FNV's road LOD
   meshes), seven Lonesome Road worlds, Big MT, and five in New Vegas
   Bounties II and III and Russell. `stage_masters` copies each LOD mesh
   the folder lacks, and each material those name, from the built
   masters' folders (loose, then their archives) before the atlas and the
   run, and `unstage` removes the copies after. The list of copies is
   kept in the work folder, so a killed run's copies go at the next bake.
   The inherited Skyrim pass solves the same failure the same way
   (`lod_gen._import_master_mesh`), from loose folders only.

**Scratch run (2026-10-31, WastelandNV, no game build):** the build's pieces
driven on a scratch Data folder (references through `pack_refr` into
`ObjectLod.add`, terrain `.btr` from the work cache, Elric, then
`bake_all`): 15,664 reference rows, all 469 flagged statics with a LOD
mesh, 0 Elric failures, LODGen in 12 s, 123 s in all (96 s of it the scratch terrain tiles). 399 tiles: 289 at
level 4 (FNV ships the same 289 level-4 blocks), 84 at 8, 26 at 16. Every
tile has vanilla's layout (root `obj`, `BSMultiBoundNode` →
`BSSubIndexTriShape`, shader flags 0x80400001 with 5 or 21 for a cut-out
with `NiAlphaProperty` 4844/128), the atlas named as Project Mojave names
its own (`Data\textures\terrain\fnv_wastelandnv\objects\...objects.dds`).
The atlas holds 112 textures at 2048 x 2048. Drift from vanilla:
- 172 shapes keep their own texture (UVs past 1.5, over 512 texels, or not
  ours); LODGen draws them with it, from the texture archive.
- 18 tiles carry a `BSEffectShaderProperty` shape, from LOD meshes the
  static path gives an effect shader (glass, neon); vanilla's have none.

**Play-test fixes (2026-10-31, the 8:28 PM build):**
- *Glowing white blobs on distant hillsides.* LODGen leaves slot 7 (the
  specular map) empty for a shape whose LOD mesh names none, yet writes
  vanilla's specular flag and smoothness 1.0; with no map, FO4 lit it as a
  mirror and the sun showed on every distant rock (354 of 417 atlas
  shapes in WastelandNV). Every vanilla tile names the atlas `_s`. The
  converter turns specular off for those materials (normal map without a
  mask, or not square, as `nv_rockcanyonlod_n.dds`, 512 x 256), but LODGen
  never reads the `.bgsm`. Now `with_specular` finishes each tile as
  `install` copies it: an atlas shape without a map names the atlas `_s`; a
  shape of its own texture without one gets the specular flag cleared. The
  atlas puts a specular tile only where the LOD mesh names a map, black
  elsewhere. It runs at install, not after LODGen, because a kept run made
  before the pass existed shares the current key: the 2026-11-01 build
  installed 390 atlas shapes still without `_s` from such a run.
- *Tiles above a world's top level.* LODGen writes levels 4, 8 and 16
  whatever the world, but our terrain LOD gives small worlds a shorter
  tree (Freeside: levels 4 to 8; Boulder City: level 4 only). `install`
  copies only tiles within the world's `LODSettings` levels. This was
  first blamed for the Freeside crash; removing them did not stop it. The
  crash was the terrain grid's size ([terrain LOD](#terrain-lod)).

<a id="tree-lod"></a>**Tree LOD (code 2026-11-09, not built or played).** FNV
has no tree LOD. Its export has no `trees` folder or `.dtl` lists for any
worldspace, where Fallout 3 has them for Wasteland, DC and Anchorage. So
FNV's trees popped in: they are statics with record flag 0x40, Has Tree
LOD. A census of WastelandNV placements shows:
- TreeJoshANV (1,304 placed) has Has Tree LOD and a `_lod.nif`, but no
  Visible When Distant. Joshua trees B to E (3,147) carry both flags, so
  they were in object LOD already.
- TreeDead02, 03 and 04 (128 placed), the wasteland evergreens 03 and 04
  (70) and the hardwood (16) have no LOD mesh. Fallout 3 drew them from
  `textures\landscape\trees\treedeadlod.dds`, which FNV also ships. Its
  Wasteland `treetypes.lst` lists 8 types: index, card width and height,
  UV rectangle. Its `.dtl` files list references per type as x, y, z,
  rotation, scale, reference FormID; the export's references name each
  type's static. Type 6 (Evergreen01, none placed in FNV) points at a
  strip of two trees' tops; it is kept as authored.
- FNV's 3 SpeedTree TREEs have billboards at
  `textures\trees\billboards\<.spt name>.dds`: WastelandShrub01 (17,998
  placed), EuonymusBush01 (51), WhiteOak01 (1). The other 7 billboards
  there are Fallout 3's.
- With no LOD mesh, card or billboard: FNV's own sassafras, euro aspen,
  western juniper and ficus (about 600), and TreeDead01 and 05 (86; Fallout 3
  had no type for them). `spike/tree_billboard.py` now renders a card for each
  tall one (25 models). Cactus, yucca, creosote and maize are small and stay
  uncovered. Point Lookout's and Anchorage's trees use their own atlases
  ([trees](fo4_terrain_lod_plan.md#trees-and-toggles); not played).

`ObjectLod.stat` gives a Has Tree LOD static its `_lod.nif` when FNV ships
one, else a `TREE_CARDS` card; it gets the Has Distant LOD flag only with
one. `ObjectLod.tree` gives a TREE a card of its billboard, the whole
image at BNAM's width and height. A card (`card_nif`) is two crossed quads
standing on 0, built on FNV's own `treejoshanv_lod.nif` node and
properties (alpha test 4844, two-sided stencil). It is kept beside the far
reductions and converted by the static mesh path, so LODGen, the atlas and
the rows take it with no new code.

Read back from a scratch Data folder (2026-11-09): every card converts to
the same blocks as FNV's Joshua LOD mesh (`NiNode`, `BSTriShape`, lighting
shader, texture set, `NiAlphaProperty` 4844). The UVs stay inside each
rectangle. The atlas picks up all five textures (`treedeadlod`, `treejosh_lod`,
three billboards at 512 or less). WastelandNV gains about 19,500 LODGen rows
(15,664 before). The atlas may grow a size step from the 2,048 it was at.
No records are added and no FormID moves.

<a id="tree-lod-drawn"></a>**Finding the cards we draw** (fixed 2026-12-24, not
built; [#257](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/257)). A drawn
card's picture is ours, so no export holds it. The mesh converter looked only in
the export, dropped the picture as missing, and gave all 23 drawn cards FO4's flat
white: 9,182 placed trees stood as white cards. The atlas builder did look in the
right folder, but goes by what the meshes name. `export_index.texture_file` is now
the one lookup for both: the export's file, else ours under `DRAWN`. The picture's
name ends in a hash of its bytes (`gen_<tree>_<hash>.dds`), so builds running side
by side, or a mod with its own version of a tree, never swap each other's; it also
changes the card mesh, so no kept white one is reused. The alpha threshold of 0 was
not part of the fault: FNV's own palm and Joshua cards have it, and
LODGen writes 128 in every tile.

<a id="lod-looping"></a>**Statics with a looping sound** (fixed 2026-12-23, not
built; [#250](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/250)). These are
written as movable statics ([looping sounds](#looping-sounds)), which have no
`MNAM`, and used to be left out of the rows too, so the hills around Jacobstown
were bare in play. The bake reads its distant meshes from the rows alone, so the
base's type does not matter to it: `ObjectLod.stat` now runs for them, and the
record is unchanged (no vanilla MSTT, of 961, has the Has Distant LOD flag).
FalloutNV.esm gains 56 bases and 6,695 placed references: 5,941 with their own
`_lod.nif`, 86 on Fallout 3's cards, 668 on rendered billboards. Still without
one, as too small: yucca (4,408 placed, 40 to 167 units tall), maize and
sagebrush. Fallout 3 has none of these.

<a id="lod-hiding"></a>**How FO4 hides a loaded cell's object LOD (disassembly 2026-11-07,
Fallout4.exe 1.11.240 unpacked; open report).** The user saw LOD at close
range over the highway at Ivanpah (REFR 09CE18EA, a part of FNV SCOL ref
001658DE). Measured on the deployed build, no defect found: the LODGen row
and the `.bto` geometry sit on the real road (median 2.3 units off), its
cell (-16,-21) is segment 3 of tile 4.-16.-24 as segment = (cell x − tile
x)·4 + (cell y − tile y), as vanilla; neighbor tiles and terrain exist; the
cell's six Visible When Distant references all have shipped models. The
engine (verified unless marked):
- The LOD node update (0x7db4f0) runs per level-4 tile overlapping the
  loaded grid. For each BSSubIndexTriShape segment it hides the segment
  (0x16c34b0) when the segment's cell exists, is attached (state 8), the
  segment has primitives, and the cell is hide-ready (0x4d5780); else shows
  it. No reference or base flag is read there.
- Hide-ready: a timer passed and a work-done byte set (inferred: the cell's
  attach work). The timer starts at attach plus
  `uDistantObjectExtraHideDelayMS:LOD`, but only once no Visible When
  Distant reference of the cell (REFR 0x8000 or its base's 0x8000,
  0x4fbac0) is still loading 3D; persistent references count against the
  cell at their position. A reference whose 3D never finishes keeps the
  cell's LOD shown.
- REFR 0x8000 only delays the hide; vanilla puts unflagged references into
  LOD too (census of 13 tiles: 302 of 309 unflagged references have LOD
  geometry). Our LOD statics carry the base flag, so dropping FNV's ref
  flag changes nothing.
- `ToggleRefID` extra data on a LOD shape culls it while its named REFR is
  Initially Disabled; unrelated to this report, but it is how
  [quest-changed landmarks](fo4_terrain_lod_plan.md#trees-and-toggles) work.

Remaining drift: 18 tiles carry a `BSEffectShaderProperty` shape (the
Nellis hangar and Westside liquor store LOD meshes), unlit with lighting
influence 0; vanilla's tiles have none.

<a id="lod-atlas"></a>**The atlas.** As xEdit's `wbBuildAtlasFromTexturesList`:
each diffuse a LOD mesh shape uses, its UVs within 1.5 (`AtlasTolerance`
0.5) and at most 512 texels a side (1,024 on the `ultra`
[preset](fo4_terrain_lod_plan.md#quality)), packed into one image; the normal map
beside it (`_n`, flat when missing) and a specular map from it
(`spec_image` at FNV's default glossiness) at the same place, black where
the LOD mesh names no specular map. The map file
LODGen reads has per texture its path, size, place, the atlas path and the
atlas size. The diffuse is encoded by our own BC3 encoder (`dds_encode`), 1.7 to 17 dB
closer to the source textures than the older `encode_dds` on 233 distant textures (2026-12-24).

<a id="lodgen-unattended"></a>**LODGen runs unattended.** This machine
registers `vsjitdebugger` for native and .NET crashes, so a crashing
LODGen could leave a dialog waiting and hang the build. `run_unattended`
(`core/unattended.py`) starts it with the error mode that asks no crash
dialog (`SEM_NOGPFAULTERRORBOX`, which the child inherits, so Windows Error
Reporting is never asked), puts it in a job object of its own with
`DIE_ON_UNHANDLED_EXCEPTION` (forcing that mode on every process in the
job), and ends the job at the timeout (`TIMEOUT`, 900 s per worldspace), as
`fo4_check.py` bounds FO4Edit. `run_lodgen` reports a timeout and the
worldspace keeps no tiles. It is its own module, not `process_job.py`,
because the gun clip cache's code tag covers `process_job.py`: editing it
would rerun every clip (430 s of a build). Tested with a .NET program that
throws unhandled (exit 0xE0434352 at once, no WerFault or vsjitdebugger
left) and one that hangs (ended at its 5 s limit); on this machine the same
crash without the guard also closed with no dialog, so the guard is a
safety net here rather than a measured fix.

<a id="outfit-slots"></a>**One item per slot in an outfit (built 2026-10-25, not yet played).**
Red Lucy wore FO4's sleepwear stand-in: her FNV inventory holds both
`BountyHunterDuster` (DT 6, value 70) and `OutfitPrewarNegligee` ("Sexy
Sleepwear", DT 0, value 6), both upper body (BipedFlags 4). FNV equips the
better one; her script changes her for the bedroom scene. `_inventory` put
every wearable into the FO4 outfit, and FO4 equipped the sleepwear.
193 of 2,303 outfits had two items on one slot (Joana and Martina
Groesbeck the same sleepwear; dirty and clean business wear; the two
Centurion armors). `NPCs._dressed` now keeps, per biped slot, the armor
with the best rating, then value, as FNV does; the rest are carried, so
scripts can still equip them. Leveled lists stay in the outfit.

**Use All lists are opened (built 2026-11-19, not yet played).** The FO3
Vault 101 security officers (`CG04Vault101Security01`..`08`) stood in
underwear with "Vault 101 Security Armor+" in their inventory. Their one
item is `CG04SecurityInventoryWithHelmet`, a Use All list (LVLF 4, chance
none 0) of the helmet and `CG04SecurityInventoryNoHelmet`, itself Use All:
the armor, the Pip-Boy, its glove and `WeapPoliceBaton`. `Items.wearable`
calls a list worn only when every entry is armor, so the baton made the
whole list carried, and the NPC got no DOFT at all. FO3 equips armor from
inventory; FO4 doesn't. Fallout4.esm dresses 2,181 of its 3,015 NPCs
through a DOFT, and only 52 hold armor in CNTO. A Use All list with no
chance none always gives every entry, so `Items.given` now replaces it in
an NPC's inventory with its entries, nested lists too. Counts multiply, and
each entry keeps its own COED, else the list entry's. The armor then goes
to the outfit and the rest is carried. A random list, or one with chance
none, stays whole.
- Fixed: the 26 FO3 NPCs and 1 FNV NPC (`LvlScavenger`) whose armor sat in
  a mixed list; all were Use All lists. No mixed list remains in either
  plugin.
- Blast radius: 656 FO3 and 1,139 FNV NPCs hold a Use All list. Their
  CNTOs now list the items, the same items as before. For 315 and 341 of
  them the list was all armor, and its pieces now go through the
  one-per-slot rule above. None of the 2,020 and 4,127 entries is above
  level 1, so opening the lists ignores no level.
- The "+" after the armor's name is not ours: no converter code, menu or
  DLL source writes one, and FO4's quality names are "Fine" through
  "Legendary". The carried armor had the list's COED (0.6). Worn outfit
  armor has none.

<a id="collision-nodes"></a>**Collision nodes keep their transform (fixed 2026-10-25, the pipe played).** In the
East Central Sewers the player fell through a walkable pipe
(`utlbaycorintalltoppuritypipe.nif`, 00169FD5). Its collision sits on a
child node with no render children, `LPipe1Way02` at x -128.
`elric.graft` reset such collision-only nodes to identity, on the theory
that Elric bakes the node transform into the physics. It does not: Elric
keeps the node's transform, writes the body's vertices local to it, and
copies the node's translation and rotation into the body position, which
FO4 ignores (vanilla `pgaragetoprail1x1str01.nif`: only node × vertices
fits the render shape). So the reset moved the pipe's collision 128 units
to the side. Restoring the node's translation in the deployed mesh let the
player walk inside (played 2026-10-25). The Goodsprings fence collection
(`Havok0`… up to 2,000 units out, rotated) comes out of Elric in exactly
the same layout, so the graft now keeps every node's transform.
`tools/nif/fo4_collision_audit.shipped_parts` placed vertices by the node
and the body position together, which matched FNV only because of the
reset; it now uses the node alone. The SCOL walls that stayed after the
reset until the collections were split into parts
([spike 4](fo4_spikes.md#spike-4-exterior)) fit the same cause.

<a id="stair-helper-pitch"></a>**Stair helpers at the flight's pitch (built 2026-10-25, not yet played).** The player
stuck about 70% up The Thorn's catwalk stairs (`utlcatstairsfull01.nif`,
00133C33): 16 risers of 24 over 24 (45°), then a last step of 8 onto the
landing. The stair-helper slab ([stair ramps](fo4_spikes.md#stair-ramps))
ran through the first and last nosings, so the short last step tilted it
to 43.8° and each nosing stood about 1 unit higher above it per step (10.9
at step 11, 14.9 at step 15); the character riding the slab met them. FNV
has no helper. `stairs._ramp` now takes the median step's rise over run,
lifts the slab so no nosing stands above it, and spans the widest step
edge (the treads ran 8 past the first step's edge on each side). The Novac
motel's stairs are a plain 38° collision ramp behind a plain 16-unit riser,
with no treads for the pass to find; the stuck spot there is not pinned
down.

<a id="stairs-audit"></a>**Stairs audit (tool, 2026-10-25).** `tools/nif/stairs_audit.py` runs
every FNV mesh's collision through the stairs pass and ranks by placements
three kinds of step FO4's character may refuse:
- **Open foot:** a flight whose ramp foot stands more than 32 units above
  the mesh's lowest point. The flight's first steps belong to another
  reference, as with `utlcatstairshalftop` (foot 48, the small Thorn stairs
  09133bb8). The working `utlcatstairsfull01` ends one 26.3-unit floor
  step up (played).
- **Tall risers:** a plain step 16 to 28 units tall that the pass left
  unmarked. It is an upright face whose top meets a walkable face (a tread,
  or a ramp up to 50°) with no stairs material, and whose bottom meets a
  walkable face or the ground. Novac's motel and houses lead this list (the
  motel's 16-unit riser in front of its 38° ramp).
- **Over max:** the same, 28 to 40 units tall: ledges, or steps too tall.

Trial on `architecture/novac` and `dungeons/utility/catwalks` (69 meshes
with mesh collision): 7 with an open foot, 33 with tall risers, 16 over
max. A working flight can still show a riser or two where its top or
bottom step leaves the pass's pairing, so the list is for triage, not a
defect count. It runs in the overnight script after the build
(`temp/overnight/stairs_audit.txt`).

<a id="open-foot"></a>**Helper slabs reach the floor (built 2026-10-25, not yet played).** The
small Thorn stairs (09133bb8, `utlcatstairshalftop`) could not be climbed
at all. Their lowest tread stands 48 above the body's lowest point, with a
22-unit first riser off the catwalk base. The helper slab started at that
tread, out of the character's reach. Vanilla's helper slabs run down into
the floor. `stairs._foot` now starts a flight's slab at the body's lowest
point, at the flight's pitch, so it rises out of the floor where the
flight begins. The exception is a lowest tread that is a landing (a tread
at its level still beyond its edge by 48): that flight starts from its
landing, as the upper hotel and office hall flights do. The whole-export
audit before the change: 52 meshes with an open foot (176 placements);
after, 21 (92), each a flight off a landing. Played 2026-10-25: the small
Thorn stairs still could not be climbed. The user's ID, 09133bb8, is a
bay wall (`UtlBayWallMidTR01`). Its collision and that of every piece
around it match FNV's boxes, and the shipped half-top's helper runs from
-164 to the landing, so its foot was not the cause.

<a id="short-flights"></a>**Two-step runs get a helper (built 2026-10-25; the small Thorn stairs played).** Beside
the half-top, the catwalk turn `UtlCatStairsTurnHalfL01` (00133C2B) climbs
two runs of two 24-unit steps with a landing between them. Flights needed
three steps, so neither run had a helper. Without one, FO4's character
does not climb 24-unit steps (the big Thorn stairs before theirs). A run
of two now gets a helper when both steps rise at least 16, the height FO4
refuses as a plain step. Census over every FNV mesh:
- With two-step runs allowed, 102 meshes (318 placements) gain helpers.
  Most are catwalk turn, half and end pieces, step-downs and wooden steps.
- The 16-unit floor leaves out the display cases (a 22 step, then an
  8 lip).
- It keeps the ruined slide's ladder steps (22 to 24) and the train
  station bench (15 and 18, within 1 unit of 16).

<a id="ramp-lips"></a>**Collision-ramp stairs get their lips marked (proposed 2026-11-13, not yet played).**
Lucky 38's curved staircase (REFR 00116689, `NVLucky38Stairs03`) "isn't
always smooth". Its collision has no treads: FNV built it as a faceted
ramp (27–44°, material 0, no stairs bit) from a 12.5-unit plain riser at
the foot (80 → 93) to 362, then a 54–63° lip 19.5 tall onto the floor at
381.7. The stairs pass found no flight and left both plain; a plain 19.5
step is past what FO4 climbs. Vanilla's own curved stairs
(`BldWoodPSmStairsSpiral01`) carry a stepped mesh plus a layer-31
`hknpDynamicCompoundShape` of 10 planar 8-corner helper slabs, one per
36° sector, level across the radius. `stairs._ramp_steps` now marks a
face too steep to walk (under `WALKABLE`), 16 to 24 tall, between a ramp
face and a level face (or the mesh's lowest point, below), each at least
24 square and the ramp rising more than 8, with the faces it joins. Old
vs new over every FNV mesh: 511 of 14,885 meshes change (334 placed,
5,688 placements); no ramp is added or moved. Stair cases among them:
the Lucky 38 stairs 01/01a/03/04, Novac's motel riser (15.8, the stuck
spot above), vault hall stairs (`vhallsmstairs01`, 24-unit lips onto
landings). The rest are rocks, curbs, roads, walls and vehicle beds with
a 16–24 lip at a ramp's edge; they take only the stairs material.

<a id="sloped-treads"></a>**Steps measured at the probe, not by a tread's mean (fixed 2026-11-24, not yet played).**
FO3 Megaton's ramps "are hard to climb". `MegatonRampStraightSml`'s collision
is a thin slab whose top is a V, 11 deep over 330: two triangles of that one
sloped top differ 3.6 in mean height, so at their shared diagonal edge the
pass found no tread "at the same level" beyond it and took the slab's own
underside, 10.7 lower by mean, for a step. It hung a 330-unit riser
diagonally through the slab, sticking 11.3 out of the underside. Megaton places
many of these ramps upside down (RotX near π, as 00014DC3 below the deck at
X −5061, Y −24209), where the underside is the walking face: an invisible
wedge across the ramp. `_edge_steps` now judges each probe point by every
walkable face's plane height there against the edge's own height: a
walkable face at the edge's height continues the floor (a tread or a ramp up
to `WALKABLE`, as `MegatonRampTurn90Reg`'s 0.978 faces just under `FLAT`),
and only a tread below it is a step. Old vs new over FO3 `architecture/megaton`
and `dungeons/vault`, FNV `architecture/novac`, `architecture/strip` and
`dungeons/utility/catwalks` (403 meshes with mesh collision): 78 change, no
flight added or lost. The Megaton ramp pieces lose every riser; Megaton's
houses lose most (the church 352 to 174 riser faces: sloped scrap roofs and
decks); `ShackStairsRegLeft01` gains its real 24-unit top step and drops a
7.5 one; Lucky 38's plaza swaps risers 37 to 72 tall (sloped wedges read by
mean) for its 13–20 ribs and 15-unit curb.

<a id="flight-foot"></a>**A helper slab starts one step below its flight at most (fixed 2026-11-27, not yet played).**
FO3 Megaton had invisible stairs in mid-air at X −4548, Y −24547, Z 13121:
Lucas Simms' house (REFR 0000442E, `MegatonLucasSimmsHouse.nif`, 1,892
tall) has a porch flight of 5 steps from 613 to 668 and a 12-step flight
from 616 to 851. Neither lower tread reached `2 * REACH` past the first
edge, so the [open-foot](#open-foot) rule ran each slab down to the body's
lowest point at the flight's pitch: 1,246 and 851 units of slab through
the air over the deck. `stairs._foot` now starts the slab where the first
step's lower tread ends short of a probe (1.5 and 2 REACH past the edge)
over a floor more than RISER_MIN and at most RISER_MAX below it (a walkable
face, or the ground); otherwise at that tread. The house's slabs now start
at 588 and 603, a floor one step below each lower tread (148 and 248 long).
FNV's `UtlCatStairsFull01` `Stairs01` body (two-step runs) had 14 slabs,
each run to the body's foot at its own pitch, the last from x −268 under
the whole flight; each now starts one step below its run. The half-top
(`UtlCatStairsHalfTop`) slab now starts at its lowest tread (−112), not the
body's foot (−160): the open-foot change it reverts did not fix that
staircase when played.

Played 2026-11-27: an NPC still walked up thin air at the same spot. The
fix was right but never reached the game. `BrokenSteel - Main.ba2` (built
2026-11-26 against the old `F3NV - Fallout 3 Test` master copy) re-ships
`megatonlucassimmshouse.nif` with the old slab, and Broken Steel loads
after Fallout 3, so its archive wins. That slab runs from (−5127, −24795,
12788) to (−4021, −24220, 13455), 82 wide. At the reported spot (−4548,
−24547) its top is at 13124, 6.5 past its edge, against the reported Z of
13121. `Fallout3 - Main.ba2` holds the fixed slabs (13372–13455 and
13386–13638, within 19 of the house's own collision). Each FO3 DLC archive
built then also overrides master meshes: Anchorage 1,697, Broken Steel
3,169 (135 of them Megaton), Point Lookout 1,760, The Pitt 404 and Zeta 321.
Any master mesh fix stays hidden until those DLCs are rebuilt against the
current master folder: `master_copies.theirs` then leaves the meshes the
master finished the same way to the master's archive. A FO3-only build does
not rebuild them; Rebuild what changed (`stages.rebuilt`) does.

<a id="authored-stairs"></a>**FNV stairs materials keep their stairs bit (fixed 2026-11-27, not yet played).**
FO3 Megaton's scrap-plate stairs (`ScrapGroundPlatesReg02`, REFR
0001E0A9, wooden planks on scrap between two pipes) could not be climbed.
The collision is a sawtooth: plates tilted 15–30° (world, under the
reference's −5.7° tilt), each about 50 long, with a near-vertical riser at
each plate's upper end. The risers along local Y are 13 (−160), 16–21
(−112), 15 (−58), 13–15 (−16), 16–26 (31) and 18–21 (85). Every triangle
carries FO3 material 81: sheet metal (17) with the stairs bit (64,
nif.xml `Fallout3HavokMaterial`). FO3 says these are stairs. `collision.material`
mapped the stairs bit only for bases listed in `STAIRS`, and 17 is not
listed, so the faces went out as plain metal. FO4 climbs about 17 units on
plain collision and takes vanilla's 21–22 risers only on stairs material
([steps](fo4_spikes.md#spike-4-exterior)), so the 16–26 risers stopped the
player. `material` now gives any stairs-bit material `stairs_material` of
its FO4 base: the pair in `STAIRS_OF`, else stone stairs. Bases already in
`STAIRS` map as before. The plates now go out wholly on metal stairs
(`STAIRS[5]`, as vanilla's `hitextintstairs128`). One riser is 24.5–25.8
tall, past vanilla's 22, and gets no helper slab, because the plates hold no
`FLAT` tread. This build never reached the game: Broken Steel's archive
overrides this mesh too (see [flight-foot](#flight-foot)).

The table compares the old and new code over every mesh collision, with the
[sloped-steps](#sloped-steps) revert below included. Placements are counted
from each export's REFRs.

| Export | Meshes | Gain stairs faces | Lose some | Slab moved (count same) |
|---|---|---|---|---|
| Fallout3.esm | 4,903 | 42 (515) | 233 (30,299) | 2 (135) |
| FalloutNV.esm | 6,248 | 69 (227) | 288 (10,846) | 6 (38) |

The gains are authored staircases whose stairs bit sat on a base `STAIRS`
lacked: the catwalk stairs kit (materials 16 hollow metal and 80, its
stairs variant; `UtlCatStairsFull01` 187 → 393 faces), `BasHallSmStairs01`,
the Enclave hall stairs, boat decks and both `ScrapGroundPlates`. The
losses are the revert: canyon rocks, rubble, roads, logs and cliffs.
Slabs moved: `UtlCatStairsEndGround01`'s first slab now starts about 7 lower,
at the collision's lowest point, and `ClassicBldCor01Doorway` moved by a
rounding amount.

<a id="sloped-steps"></a>**Steps between sloped plates and from a buried skirt (2026-11-27, reverted).**
The first diagnosis of the plates: no rule saw their steps, because no
plate is `FLAT` and the front wall's collision runs below the render mesh
(−182 against −122.8). `stairs()` then took the render mesh's lowest point
as the ground (`collision.render_floor`), and `_ramp_steps` took any `FLAT`
tread opposite a ramp, not only a `LEVEL` one. That marked only the front
step and one 23.4 step, plus 242 FO3 and 298 FNV meshes (canyon rocks,
rubble, logs). FO3's own stairs bit marks every face, so both rules are
gone. `_ramp_steps` again needs a `LEVEL` face, and the ground is the
collision's lowest point.

<a id="glass-texture"></a>**Textured glass at full strength (built 2026-10-25; Madrid played).** FNV glass
converts to vanilla's beaker BGEM, whose base colour is a dark grey (0.18,
0.19, 0.20) at scale 0.2: it multiplies FNV's glass texture (the Madrid
building's dirty `apartmentpre01gla.dds`, 63% alpha) to near black, and
the windows read as empty. With base colour white at scale 1 the Madrid
glass looked right in game (2026-10-25). `_effect` now keeps the beaker's
tint only for glass with no texture of its own.

<a id="falloff-panes"></a>**Black window panes (built 2026-10-25, played 2026-10-25: no change; superseded by [black fills](#black-fill)).** FNV fills a
broken shop window with an untextured, black, blended unlit pane whose
view falloff makes it opaque face-on (`BldgCorner04_NV:5`: vertex colour
0.03, falloff 1.0 / 0 / 1.0 / 0): pure black behind the shards, the wires
in front (FNV screenshot, 2026-10-25). Converted as an untextured effect
shader with the same falloff, it vanished face-on; with the falloff
cleared it showed a see-through tint. Every vanilla effect shader with
falloff (a sample of 8,000 meshes) has a source texture, the same values
included (`lightoillampon.nif`: 1.0, 0, 1.0, 0). An untextured unlit shape
with falloff now draws through vanilla's `textures\shared\flatwhite01_d.dds`
(alpha 1). Played 2026-10-25: no change, still a see-through tint. The
pane over the hole (`BldgCorner01_NVs01:5`) blends by vertex alpha (mean
0.34, flagged in FNV too), so FNV draws the same partial pane; its black
is the room behind, which FNV leaves unlit and FO4 lights with the
exterior's ambient. Recorded as drift, not converted further.

<a id="black-fill"></a>**Black fills as vanilla's black flat (built 2026-10-25; played).** The
drift note above was wrong. The black box (`BldgCorner04_NV:5`) is an
unlit, untextured, blended shape whose every vertex and material alpha
is 1 (vertex colour at most 0.19), so FNV's blend never shows through.
FO4 drew it see-through as a blended effect shader; dropping the alpha
property and turning on depth writes did not help either (played
2026-10-25). Vanilla fills such holes with a lit opaque shape on
`materials\shared\black flat.bgsm` (`hitextawindowadmg01black.nif`, the
`hitextskylight*black` meshes: flags 0x80400000 / 0x1, no alpha
property). With that material the box drew solid black (played
2026-10-25). `convert_static.black_fill` now picks every such FNV shape:
unlit, untextured, blended, all alpha 1, vertex colours at most 0.25.
It points at vanilla's material, so no BGSM of ours is written. Census of
14,909 FNV meshes: 6 blended unlit opaque shapes at 0.22 or darker
(`bldgcorner04_nv`, `apartmentpre02`, `bld03stairs01`, `offrmfreecol03`,
`offrmpipes03ralt`, plus `workbenchmarker`'s editor marker). The next
brightest are mist, smoke and bubble effects, from 0.31 up, which stay
effect shaders.

<a id="overlay-layers"></a>**Grime and plaster layers as decals (built 2026-10-24, not yet
played).** Westside row houses (`rowhousebasebred01_nv`, `rowhouse02_nv`)
showed black with orange flecks, and the Madrid building
(`apartmentpre01`) a wrongly coloured, Z-fighting concrete layer. FNV
lays a lit, alpha-blended grime shell (`ApartmentPre01dcl.dds`, 80% of it
clear) over the building's own walls. It is not flat, so
`overlay_sheet` passed it over, and being mostly see-through it went to
the insect-wing BGEM (`_translucent`), which drew it dark. Hiding that
shape in game showed the walls right (played 2026-10-24).
`convert_static.overlay_layers` now marks a blended lit shape whose area
lies on the mesh's opaque triangles (at least half of it within 4 units,
measured at triangle centres, projection inside a triangle) as a layer,
converted as a decal: a BGSM with FO4's decal flags, blended. Measured:
the three grime shells 1.0, 0.91 and 0.99 of their area within 4 units;
free-standing blended shapes 0 (an NCR flag; the building's own glass,
`ApartmentPre01c`) and 0.03 (REPCONN's pod window glass).

*Alpha-tested shapes are not layers (2026-11-04, after play; not yet
built).* Jean's Sky Diving (`NVShackVictor`, `NV_ShackVictor:2`, the
`MobileHome02NV` planks and post) is blended **and** alpha-tested (0x12ED,
threshold 100) and lies mostly against the walls, so it became a decal, and
its free-standing post vanished from some angles. The grime shells only blend
(0x10ED, no test, all three measured meshes); alpha test marks cut-out
geometry. `overlay_layers` now passes over a tested shape, which converts
as before the rule: an alpha-tested BGSM (`mobilehome02nv_a12ec_100`).

*Bounded memory (2026-11-11).* The distance test (`nif/surface_gaps.py`)
once took 256 layer points against every opaque triangle at once. On The
Frontier's space station (677,436 triangles) one temporary was 3.88 GiB.
Now groups of at most 256 nearby points are tested only against the
triangles whose box, grown by the 4-unit gap, reaches the group. Pairs go
2^18 at a time, so each temporary is 6 MB. A triangle counts for a point
whose projection lies inside it with every barycentric coordinate at least
-1e-6 over its doubled area. Such a projection lies inside the triangle
scaled by 1 + 3 × that about its centre, so the box can't drop a point that
counts. Measured identical to the old test: 30 random soups (slivers
included), and 96 real layers in 68 meshes (16,505 near points); all 225
sampled statics are byte-identical.

<a id="wall-lean"></a>**Wall leans face the wall (built 2026-10-24, not yet played).** NPCs
leaned on air facing the wall (Freeside, 001381D2 and others). All 352
FNV wall leans use FURN `WallMarker`: one marker, heading 0, slot 19
(wall lean), at the spot the actor walks up to, facing the wall (its
EditorMarker sits at y +41). FNV's `wallfrontentry.kf` then moves the
actor 31.2 units forward and turns it 180° onto the wall. FO4's
`NPCInvWallLean01` (449 vanilla references) has no enter offset: the
actor leans at the marker, facing its heading. Wall-lean furniture now
moves and turns its markers by that enter motion, as stools and floor
seats already did (`furniture.entered`): `FNV_WallMarker`'s marker
becomes (0, 31.2, 0, 180°). Only the FURN record changes.
*Own pose (2026-11-30, found by the
[furniture viewer](fo4_furniture_viewer.md#first-run); not built).* FO4's lean
crosses its arms (hands 35 from FNV's hanging ones). Slot 19 furniture
(`WallMarker`: 352 placed in New Vegas, 147 in Fallout 3) plays FNV's
`WallLean` clips, as [the stools](#stools): enter, hold, exit, two flavors,
talk and listen, on `FurnitureNoMirrorBehavior`. The other wall-lean keywords
stay.
- *The Pitt's work markers* are slot 19 too, with trees of their own: its
  shovelers, welders and auto-axe slaves (24 placed) leaned on a wall.
- *Left out:* `WallLeanSmoking`, which FNV plays only for `SmokerFaction`
  members (411 New Vegas NPCs); a pose's flavors are for everyone. An idle
  asking for a faction itself is skipped; a branch asking (the Pitt's ledge)
  names the furniture's users. FO4's side walk-ins, walk-outs and
  body-size offset go: FNV has none.
- *The enter motion* is read through the KF decoder (`furniture.motion`), as
  `DLCPittAutoAxeEnter` holds plain keys, which the old reader crashed on. All
  other markers are unchanged.

<a id="talk-facing"></a>**An idle marker's actor leaves it to talk (built 2026-11-27, not yet played).**
Lucas Simms said his greeting with his back to the player. What turns a
talking NPC in Fallout 4 is the scene action's Face Target flag (FNAM bit
15), which our greeting scene sets exactly as 2,439 vanilla player-scene
Dialogue actions do (Face Target and Headtrack Player, no HTID). The engine
drops it while the speaker is in furniture (Fallout4.exe 1.11.240, RVAs):
- `BGSSceneActionDialogue` vtable slot 7 (0x63E000) returns Face Target only
  when the speaker's process has no current furniture: the handle at
  middle-high process +0x3A4, read by 0xD36F60, the same read
  `IsCurrentFurnitureRef`'s condition function (0x59C470) makes.
- The Dialogue action's update (0x63EC20) first checks that furniture's base
  for FURN MNAM 0x08000000, Must Exit to Talk (0x44C550 reads +0x17C). With
  it, the speaker gets up (actor vfunc +0x7C8) and the line waits; then the
  facing goes on (slot 7, then 0xCA79F0).
- `BGSSceneActionPlayerDialogue` slot 7 (0x412A50) keeps Face Target in
  furniture only when it has Must Exit to Talk.

FO3/FNV idle markers are not furniture: the actor drops the idle and turns.
Several of the Fallout4.esm stand-ins they are placed as
([audit fixes](#audit-fixes)) are FURN without Must Exit to Talk, so the
actor kept sweeping with its back turned: NPCPushBroomSweep (every
`DefaultShopkeeperIdleMarker`), NPCStandDrinkCoffee, NPCBartender,
NPCHandWarmingStanding, NPCInspectWounded, NPCKneelWrenchHorizontal,
NPCWeldingLow. Each FO3/FNV idle marker placed as one of them is now that
record copied on the marker's own FormID with Must Exit to Talk, in MNAM and
the record flags (all 84 vanilla FURN with it carry both); its localized
name is left out. Real FO3/FNV furniture (chairs, beds, wall leans) is
unchanged: their actors stay put to talk in FO3/FNV too.

- **The copy keeps vanilla's form version (crash, 2026-11-27).** The first
  build wrote every copy at version 131, and Fallout 4 aborted at load
  (0xC0000409 `memcpy_s` in ucrtbase, no crash log). The FURN field reader
  (`TESFurniture`, 0x44B7C0) sizes SNAM entries by the record's form
  version: all 69 Fallout4.esm FURN at version 124 or below have 20-byte
  entries, all 529 at 125 or above 24-byte ones. NPCHandWarmingStanding is
  an old one, so its 20-byte SNAM read as 0 entries of 24, nothing was
  allocated, and `TESFile::ReadData` (0x2F89F0) copied the field into a
  null buffer (from 0x44BE35).

<a id="rest-alpha"></a>**Effects hidden at rest (built 2026-10-24, not yet played).** The
Freeside North Gate showed a permanent electric web: its load door's mesh
is `forcefieldrightimpact01.nif`, whose two unlit shapes have
`NiMaterialProperty` alpha 0. FNV keeps them invisible until a sequence's
NiAlphaController flashes them (0 → 1 → 0 in 0.433 s, when touched). The
unlit conversion wrote base colour alpha 1.0 and never read the material
alpha, so the effect showed all the time. `_unlit` now carries the
material alpha into the effect shader's base colour alpha (the variable
the converted NiAlphaController drives). 26 FNV meshes have an alpha-0
shape, used by 62 DOOR, ACTI and STAT records: the force-field impact and
glow meshes, vault gear doors, the Lucky 38 lights, the Freeside welcome
sign. The material's emissive tint (the field's cyan) is still dropped.

<a id="gun-controllers"></a>**A gun part's controllers come with it (fixed 2026-11-05).** The game
crashed (`NiProperty::Update`, an access violation) when an actor holding the
Incinerator loaded in The Bison Steve Hotel. `nif/gun.py` builds a gun from
the FO4 receiver plus copies of the FNV parts' shapes, shaders and alpha
properties (`_copy_block`, `_merge_shape`). The copy kept each block's
`controller` link as the FNV mesh's block number, without copying the
controller. In `incinerator_gun.nif`, the pilot light's effect shader
pointed at block 20, the `WeaponOptics2` node, and the game ran that node as
its controller. `_copy_chain` now copies the controller and every one after
it (`next`), each with its interpolator and key data, re-pointed at the copy.
A controller or interpolator the reader keeps as raw bytes is left out, since
its links cannot be moved. Before the fix, 38 built guns had a controller
link to a block that is not a controller, some past the end of the file:
plasma defender, laser RCW, gatling laser, missile launchers, plasma rifle,
recharger guns, Tesla cannon (once in each of five plugins), Holorifle, the
sonic guns, Red Glare and others. A fixed Incinerator keeps its pilot-light
flicker (`BSEffectShaderPropertyFloatController`, its `NiFloatInterpolator`
and keys).

<a id="free-controllers"></a>**Controllers with no manager (built 2026-11-02, not yet played).**
Mr. House's penthouse screen showed no image. `nvdefaultscreen.nif` and
`nvhousecomputerscreen.nif` stack his face, Connection Lost and Yes Man as
coplanar unlit layers. None has a controller manager. Each layer's
material and texturing properties carry their own controllers: alpha,
texture transform, emissive color and emittance, flags 0x48 or 0x4C
(active, loop or clamp, the manager bit 0x20 unset). Their alpha keys
show House (1) and hide the rest (0). Two things were lost:
- The static conversion kept controllers only under a manager.
  `shader_anim.free_controllers` now finds every shader-channel controller
  without the manager bit. `free_running` writes each as the FO4 shader
  controller `shader_block` maps it to, with its own keyed interpolator and
  FNV's flags. BSX gains its animated bit. That is how vanilla runs free
  effect controllers (flags 72 and 76 with a plain `NiFloatInterpolator`,
  in `terminalbar01.nif`, `laserbeamloopltblue.nif` and others; the meshes
  carry BSX bit 0).
- The layers have no `NiAlphaProperty`, so FO4 drew the alpha-0 layers
  solid over the face. In vanilla, all 393 free alpha controllers on
  effect shapes sit on a blending alpha property. FNV fades a shape by its
  material alpha alone. So an unlit shape that fades by its material
  (`material_fades`: alpha below 1, or an `NiAlphaController`) now gets
  the src-alpha blend (`0x10ED`) that vertex-alpha fades already get.

Blast radius over the 14,909 FNV meshes:
- 428 gain free controllers (1,411 in all). Most are effects (muzzle
  flashes, impacts, ambient), weapon glows, consoles and robots. None of
  those controllers is also driven by a sequence. 91 hold a single key.
- 16 newly blend a layer. These are the three penthouse screens, the six
  Lucky 38 light meshes and `bldgcorner01windows.nif` (whose sequences fade
  alpha to 0, the [rest-alpha](#rest-alpha) case, which needs the blend to
  hide), plus `terminal01.nif` and `mainframe01.nif` (keyed at 1 over an
  opaque texture, so they look the same) and four effects.

<a id="own-motion"></a>**Nodes that move by their own controllers (2027-01-01, #1011; not built).**
The same kind of controller also sits on nodes: a `NiTransformController`
(moves, turns or scales it) or a `NiVisController` (shows and hides it). The
static conversion dropped both, so these parts stood still. `nif/own_motion.py`
now keeps such a node, hangs its shapes under it, and carries the controller
over with its keys, flags and timing.
- Vanilla runs them the same way: 97 of its meshes loop a `NiNode` with FNV's
  flags 72, 33 start one with the effect (69), 30 hold a visibility controller
  that starts with it.
- Flags: 0x48 loops, 0x4A goes back and forth, 0x4C plays once, 0x45 plays once
  from the moment an effect appears (the engine starts it, so its active bit
  0x8 is unset). A mesh whose `BSXFlags` lack the animated bit runs none.
- A play-once controller without the 0x1 bit is a leftover of the modeling
  tool (crate lids, leaves, weapon parts, bones of dropped clothes) and is left
  out. Nearly all end where the node rests. A few would do harm: the ghoul
  grenade's hides it, the end of its throw. One is unclear: the light frame of
  `ecvvertihangar01.nif` (3 placed) ends 512 units above its rest. Left out
  too: a node with nothing drawn under it.
- A creature's body part converts without animation, since a shape under a kept
  node is not on the root and drops out of the body: the glow plane of Mister
  Gutsy's plasma gun was missing that way (556 creature meshes compared: 8
  differ, all by gaining shapes). Held guns and a talking machine keep their
  own code.
- <a id="paths"></a>A `NiPathInterpolator` moves its node along a curve. Fallout
  4 reads the same block (five vanilla meshes: the swimming whale runs one by
  itself, the artillery strike and the vault door in their sequences), so it
  carries over as it is, for a controller of its own and for a sequence. In
  the source: lake and river fish, Megaton's fan light rays and Zeta's robot
  assembly lines by themselves; in sequences the artillery shells, dust
  whirlwinds, Zeta's mothership and camera eyes, and Anchorage's bombers.
- Counted over both games and their DLC, looping ones: 1,092 lake plants, about
  100 fish, 591 gas fires, 32 fan walls, 109 dust and snow tubes, 21 vultures,
  51 brain jars, about 110 of Zeta's holograms: about 2,300 placed. Also 60
  effect meshes, among them the burst of nearly every bullet, blade and energy
  impact, which grows from nothing.

<a id="morphs"></a>**Shapes that bend by morphs (2027-01-01, #1014; not built).** An FNV mesh
can store a shape several times over, and a `NiGeomMorpherController` shows the
first plus each other one times its weight (0x00a3aa10; the weights are not
clamped). 66 placed meshes of both games and their DLC do so, in about 320
places: 124 tripwires, about 75 flags, 65 wires, 38 of Zeta's holograms, 15 fog
walls, 16 totems, 13 greenhouse tarps, crane cables. Fallout 4 has no such
controller (0 of its 34,995 meshes) and its `BSTriShape` holds no morphs, so
they stood still; a tripwire stayed taut after it was sprung.
- `nif/morphs.py` changes the source mesh before it converts: the shape gets a
  skin. Its bones only slide, each along the path one of the shape's vertices
  takes through the blend; the others are weighted to up to three of them and
  a resting one. Bones are added, worst-followed vertex first, until no vertex
  is farther from its path than 0.5% of the longest (at least 0.05 units), or
  there are 40.
- The bones' tracks go into the sequences in place of the weights. A morph
  whose controller runs by itself gives its bones
  [controllers of their own](#own-motion).
- Normals stay those of the resting shape.
- A skinned shape hangs under its own node, as 188 of 815 vanilla ones looked
  at do (Liberty Prime's beam under a node that is switched on and off). Until
  this change ours went under the root, where the switch of Harold's heart,
  the exploding birthday cake or the rocket silo's smoke would not reach it.
- A morph that nothing starts stays still, as in the source: the electric arc
  of `hchamberfxlso.nif`, and the NCR's, Nevada's and Followers' flags, which
  wave on the bones of a skin of their own.
- The fit, replayed from the written skin and keys against the morph formula
  for all 56 distinct meshes: 1 to 3% of the longest path off at worst for
  nearly all, 7% (5 to 10 units of up to 170) for the sunken bomber's
  balloons. `as_bones` takes 0.1 to 1.5 s a mesh on one core.

<a id="unlit-emissive"></a>**An unlit shape's animated emissive colour (built 2026-11-02, not yet
played).** FNV draws a no-lighting shape at its emissive colour times its
emittance multiplier. A securitron's face is 0.051 × 30 ≈ 1.5, and Yes Man's
is × 45. The static conversion draws such a shape at white × 1, so it treats
that product as clipped to 1. `SELF_ILLUM` keys on an unlit shape went
straight into the effect shader's base colour, without the multiplier.
That is harmless near 1 (the penthouse layers' 0.93), but it would draw a
securitron's face at 3 to 5%. `shader_anim.unlit_emissive` now writes each
key as min(1, colour × multiplier). Victor's idle (0.023 to 0.042, × 30)
dims his face between 69% and 100%. This covers free-running controllers and
a talking machine's sequences (`clip_motion`). Another mesh's sequence
(`shader_block`) is unchanged, since its shapes' emissive colours sit near 1
or drive neon overlays.

<a id="old-texturing"></a>**Shapes textured the old way (built 2026-10-24, not yet played).** A
purple part on the East Central Sewers' door (`utldoor01.nif`) and on a
rubble pile (`utlrubblepilereg01.nif`): FNV shades some visible shapes
with a Gamebryo `NiTexturingProperty` (base texture) and no BS shader
(`UtlDoor01:12`; the pile's four `debris` shapes). They were converted,
but only a BS shader's texture set was read, so they got the untextured
material and FO4 drew them purple. `_material` now takes the
NiTexturingProperty's base texture as the diffuse. (The door's other two
shader-less shapes, `door_temp10` and `Object281`, carry FNV's hidden
flag and were already left out.)

<a id="no-diffuse"></a>**A lit shape with no diffuse FNV has (built 2026-10-31, not yet played).**
Black Mountain's mounted brahmin head (`clutter\dukovs\mountedbrahminhead01.nif`,
STAT `FNV_MountedBrahminhead01`) drew its plaque purple. The plaque
(`MountedBrahminhead01:0`) is textured the old way with `grey.bmp`, which
FNV's data doesn't have. `drawable` drops it, but a BGSM with an empty
diffuse also draws purple in FO4. A lit material with no diffuse now uses
vanilla's `shared\flatwhite01_d.dds` (`WHITE_DIFFUSE`), so the shape's vertex
colors shade it (here 0.625 grey, as `grey.bmp` intended). Its material keeps
the `untextured` name, and a texture swap names it from the swapped diffuse.
The texture list also keeps FNV's slot order. Before this, a shape whose
diffuse was dropped while its normal map stayed put the normal map in the
diffuse slot.

<a id="world-map"></a>**The Pip-Boy world map (built 2026-10-24, not yet played).** The
Pip-Boy showed the Commonwealth's map with FNV's markers, Freeside East
Gate at its very top. FO4's WRLD names its map image in `ICON`
(`Interface\Pip-Boy\WorldMap_d.dds`, 2048 by 2048, BC1) and its cell
bounds in `MNAM` (two int32 zeros, then the north-west and south-east cell
as int16: -33, 25 and 28, -36). The WRLD copied both from the Commonwealth.
FNV's WastelandNV has its own: `interface\worldmap\wasteland_nv_1024_no_map.dds`
and cells -35, 35 to 25, -25. `exterior._world_map` writes FNV's (the
image staged into the texture BA2 under `fnv\`).

*Border (2026-11-07, not yet played):* in game the Pip-Boy could not
show the map's southern edge. FNV's image runs to its very edge
(1024 by 1024), and the Pip-Boy pans no further than the image, with its
bottom bar covering the last strip; the Commonwealth's map has empty sea
around it. `_world_map` now stages the image in a black frame
(`work_cache.bordered_map`, scaled back to its own size) and widens
`MNAM` by `MAP_MARGIN` (4) cells on each side, so markers keep their
places. Only WastelandNV has a
map in FNV; Freeside, the Strip and the rest use their parent world's.

*Child worldspaces (built 2026-11-08, not played):* `exterior._parented`
writes FNV's parent (`WNAM`), the use-parent flags FO4 shares (`PNAM`,
bits 0-4; FNV's image-space bit has no FO4 match) and FNV's map offset
(`ONAM` scale, X, Y, with FO4's Z offset 0), as Fallout4.esm's DiamondCity
does (Commonwealth, flags 22, offset -16384, -27852.8, 3072). With Use Map
Data the world writes no `ICON`/`MNAM` of its own (DiamondCity has none);
before, each child showed the Commonwealth's copied map. Written only when
the parent is built in the same run (`builder.built_worlds`). In the
`reached` build, 10 worlds link WastelandNV, all with Use Map Data only.

*Child worlds unlinked again (2026-11-09, not played).* The 1108c/d
play-test showed land in the sky in Freeside, North Vegas Square and
Aerotech (both in WastelandNVmini); `tll` hid it, and Freeside's map was
blank. FNV's children keep their own land and LOD (PNAM 4), but
Fallout4.exe 1.11.240 treats a parented world's root as its map world
whatever the flags: `0x835B90` walks `WNAM` to the root (`0x574410`,
no flag check), and `0x835C30` hides the current chain's LOD and turns on
the root's terrain manager (`0x7D8030`), so WastelandNV's LOD was drawn
over the child at the child's coordinates. Only the LOD and land getters
(`0x573D10`, `0x5747A0`) honor PNAM bits 1 and 0. Vanilla has no
parented world with its own LOD (DiamondCity 22, Goodneighbor 31 both use
the Commonwealth's). So `Exterior._parented` links a child (`_linked`:
`WNAM`, `PNAM`, `ONAM`) only when it shares its parent's land or LOD
(PNAM bits 0-1). With Use Map Data alone it writes no link and instead
names the parent's map image, with the parent's bounds moved into its own
cells (`child_map`). This uses FO4's map transform (`0x574500`): parent =
(child - centre) * scale + centre + offset, with the centre between
NAM0 and NAM9 (FNV's authored values); each map edge goes through the
inverse. FO4's ONAM stays the Commonwealth's identity.

*A mod's child world (not played).* The parent counts as built when this
run or one of the plugin's masters built it. Before, only this run counted,
so a mod adding anything to the Strip, whose parent only FalloutNV.esm
holds, put the Commonwealth's map and bounds back. Three overrides in the
built mods had it: Goodies' two Divide worlds and YUPDate's Freeside North.

*Map size (2026-11-09, not played).* The play-test showed the map too
small, with icons too large and the bottom still cut off. FNV's image is
1,024 pixels a side; the Commonwealth's `WorldMap_d.dds` is 2,048. The
Pip-Boy appears to draw the image at its own pixel size, which is inferred
from the symptom and not traced in the SWF. So `bordered_map` now writes
the framed image at `MAP_SIDE` (2,048).

*Markers off their places (2026-11-09, after play of 1109a; not built).*
Primm's marker showed below the hooked road, not on its crossroads. The
two engines place a marker differently, and the black frame assumed they
were the same:
- **FNV** (`MapMenu::RefreshMap` 0x79CDB0, `GetMarkerPosition` 0x79C380):
  the corners are the NW cell's west and north edges and the SE cell's
  east and south edges (the SE cell included). In world-map mode (0x21)
  the fraction across them becomes `0.1015625 + 0.796875 * u` of the
  image (FalloutNV.exe doubles at 0x1075008 and 0x1075010). So FNV's art
  draws its bounds inside its corner-bracket frame, not edge to edge.
- **FO4** (`pipboy_mappage.swf`, `WorldMapHolder` and `MapHolder`): the
  marker sits at the fraction between `WorldMapNWCorner` and the SE
  corner, inside gutters of 0.02686 (left, top) and 0.02832 (right,
  bottom) of the image; Far Harbor and Nuka-World have their own. The
  image's pixel size does not matter. Plotted on the Commonwealth map,
  vanilla's 315 markers land on their places with the corners at the
  corner cells' origins (`NWX·4096`, `NWY·4096`), and beside them with
  the SE cell included.

`_world_map` keeps the bounds grown `MAP_MARGIN` cells a side and now
resamples FNV's image (`work_cache.reframed_map`, an affine per axis from
`exterior.map_axis`), so that every place shows where FO4 marks it. With
all of FNV's markers plotted on the result, Primm sits on its crossroads,
and Novac, the Nipton Road Pit Stop and the Mojave Outpost on their roads.
The margin now shows FNV's own art beyond its frame rather than black.

**Run it inside a build, not alone.** `pack_textures` deletes every staged
`fnv/` texture the current run did not write, which is right for a build
but wrong for a run that only wrote terrain LOD. Writing LOD into the
deployed folder by hand and then packing pruned 7,347 of its 7,437
textures; they came back from the build folder, copied in as loose files,
which the packer moves and keeps.

## <a id="parked"></a>Parked

Found and deliberately left for later. Each needs its own look, not a
quick fix.

| Item | State | Where |
|---|---|---|
| Overall warmth: FO4's tone curve and LUT against FNV's clipped display colours | Built 2026-11-09, not played: FO4's curve kept, FNV's tint and saturation in the LUT; the Classic Look plugin restores FNV's tone | [look](fo4_look.md#route-tone) |
| FNV's weather imagespace modifier: the amber tint (`NVWastelandIS`, 39%) and brightness × 1.3 | Values read; not converted | [weathers](#weathers) |
| Grass reads green, FNV's dry yellow | Not measured | [color drift](#color-drift) |
| Bright dirt road | Re-check now that the weathers are FNV's | [color drift](#color-drift) |
| Bright lamps blown out (the Goodsprings lantern) | Fixed: the user reports the lantern fine (2026-11-09) | [emittance](#emittance) |
| Last land seams: soft edges, the road near the graveyard fading more than FNV's | 67 shared vertices have no common texture | [land seams](fo4_spikes.md#spike-4-exterior) |
| FNV's HDR imagespace fields (skin dimmer, target luminance, bloom alphas) | Dropped | [drift](fo4_drift.md) |
| Trap trigger volumes (Havok phantoms) | Built 2026-11-09, not played: all 8 trap kinds, layer 12 (gas 24) | [traps](#trap-triggers) |
| Smoke add-ons with no FO4 namesake | Built 2026-11-09, not played: stand-in `MPSSmokeFireMed01` | [add-ons](#addons) |
| Damage stages (car fires) | Built 2026-11-09, not played: stage and blast nodes, their add-ons, DEST with stand-in explosion copies | [damage stages](#damage-stages) |
| NPCs catch on steps (Vikki and Vance's front steps, about 30 s, 2 of 6) | Lead: FNV's stepped collision against FO4's ramped stairs; not measured | [packages](#packages) |
| The saloon's night windows read far too yellow (2026-11-09) | FNV's own colour (1, 0.98, 0.29) × 3; the 10-24 shot matches FNV's hue, so the grade may be missing. Needs a shot from the next build | [look](fo4_look.md#fo4-route-plan) |
| FNV's guns on FO4 receivers; creatures with no FO4 rig | The replacement table and the modlist | [guns](fo4_spikes.md#spike-4-guns), [replacements](fo4_replacements.md) |
| Terminal Alternate Colors; FNV's 2 sound notes | Accepted drift ([fo4_drift.md](fo4_drift.md#recorded)). The hum stays out: TERM's Looping Sound crashed the game on load (2026-10-30). If wanted: a sound marker per terminal | [terminals](#terminals) |

<a id="f3nv-names"></a>**Names (2026-10-23).** The Fallout 4 build's own names
dropped the inherited "TES4":
- The 32 static scripts in `script_convert/static_scripts/fallout4/` are
  `F3NV_*` (they were `TES4_*`). The shared converter's names stay:
  `TES4Polyfill`, the top-level `TES4_*` scripts and their `overrides/`
  copies, since the Skyrim converter emits them too.
- The helper plugin is `FalloutHelpers.esl` (was `TES4Helpers.esl`); its
  object ids are unchanged.
- The F4SE plugin is `F3NV.dll`, logging to `F3NV.log` (was
  `FalloutCondition.dll`).
- The built plugin is `FalloutNV.esm` since 2026-10-30 ([layout](fo4_plugin_layout.md#layout)); it was
  `FalloutNV.esp`, and `FNVCellSpike.esp` before that. Its
  ledger, voice and FaceGen folders are named after it, so they moved to
  the new name with it. Measured on the first renamed build: all 43,002
  records and the helper's 30 kept their FormIDs.

The CK's FaceGen heads name the plugin in their face texture paths
(`FaceCustomization\<plugin>\`), so the rename left 167 heads pointing at the old
folder and the faces drew purple. They were repointed in place (a one-off);
a fresh CK FaceGen export writes the new name.

A rebuild deletes the old copies a mod folder still holds:
- `F4SE\Plugins\FalloutCondition.dll`, by `condition.LEGACY_PLUGIN`;
- each `Scripts` `.pex` with no source left, the old `TES4_` names among
  them (the compile step's own cleanup: 32 in the first renamed build).

Existing saves don't carry over: a save names its plugins, and the
scripts on its running quests.


<a id="xdi-html"></a>**XDI shows option text as HTML (played 2026-11-02).** The Black
Mountain transceiver's `<Say nothing.>` showed as an exit icon with no text.
XDI's `DialogueMenu.swf` lists each option's `response` (the player line's
response text; it reads the `prompt` only for its own JSON settings) through
`GlobalFunc.SetText(..., true)`, which sets `htmlText`, so `<...>` reads as an
unknown tag and vanishes. `records.pack_info` escapes `&`, `<` and `>` in a
player line's prompt and response text (a line with a prompt); NPC subtitle
text is left as is. 111 FNV prompts are written in angle brackets
(`<Watch Festus draw a card.>` x9 among them). Escaping the prompt alone
changed nothing in play.

<a id="templated-creature-guns"></a>**A templated creature's own guns (played
2026-11-02).** The Freeside gate securitrons drew their weapons on the gate
tourist and never fired: they had none. FNV's `VFSSecuritronGreeter` takes
traits, stats, effects and AI data from its template (flags 27) but not its
inventory, which holds its submachine gun and launcher. FO4 carries an NPC's
object template (OBTS) with the Inventory slot (68 vanilla template actors
using it carry no OBTS of their own; 69 not using it carry one), so these
creatures needed their own. `Creatures.own_guns` arms a templated creature
whose own inventory (not its template's) holds creature gun copies: the
guns stay in its inventory and its APPR and default OBTS name their forced
mods, as an own-rig creature's. Eight FNV creatures are affected, Victor
and the Strip securitrons among them.


<a id="scene-loops"></a>**Scenes that loop on themselves (built 2026-11-02, not played).**
Saves and loads slowed to a crawl: each save's Papyrus log dumped tens of
thousands of waiting calls (82,291 in one 15-minute session), nearly all the
fragments of Jerry the Punk's poetry line (`FALLOUTNV_TIF__001589F0`,
`VRRCJerryIdle`'s `JerryPoetryBarks`) queued on his script. FNV's poetry
lines name their own topic next, so he keeps muttering, paced by each
line's audio. The scene builder made each such line restart its own scene
(TSCE to an earlier phase). FO4 ends a line at once for an actor out of
earshot, so with nobody near the scene restarted as fast as Papyrus ran,
and every waiting call went into the save. 58 lines in 4 scenes did this:
the Tops stage performances (47, each step leading to itself), Jerry (7)
and one Vegas East chat (4), whose steps bounce between two speakers.
Now a step said without the player whose lines lead back to itself is one
looping dialogue action (FNAM Looping, `ACTION_LOOPING`), saying its topic
again every 5 to 10 s (DMIN/DMAX: vanilla's most common pair, 12 of its 69
looping actions); a line leading back to an earlier step of its own scene
ends the scene, which its trigger (a package, a greeting) starts again. A
player menu that loops (Victor's) is unchanged: the player paces it.

<a id="scene-joins"></a>**A step two lines lead to starts its own scene (built 2026-11-02, in the 2026-11-05 build, not played).**
A scene ran on into any next step not yet placed, so which steps got a
scene of their own depended on which path the build walked first. When
[shared infos](#shared-infos) added paths, 17 scenes (keyed on their first
step) were no longer written: a shared answer's scene reached their step
first and took it as a later phase. Their steps' topics and lines kept
their ids. Now a step that more than one FNV line leads to, counted over the
whole export by FormID (`conversation.joined_steps`), and the topic list
always start a scene of their own (`Conversations._starts_own`), whatever
else joins the build. A [random chat](#chat-stages) alone stays one scene. On the 2026-11-02 09:20 build there are 875 such
steps, and the change splits 172 of them out of 154 scenes (12 get back
the SCEN id an earlier build gave them) plus one topic-list menu. The
scenes they leave keep their ids; the lines ending there start the new
scene by TSCE. The 1,282 `[Leave]`/exit pads the same build dropped did not
move: they key on the menu's authored Choices, and the build stops writing
them once a shared answer lets the menu's talk end (`_leaves`).

<a id="talk-order"></a>**Every quest's script scenes are known before any is built (2026-11-07, not yet built).**
A quest's `TES4Talk_<topic>` scene is built by the quest whose lines hold
the topic (`Conversations.talk`), from the properties scripts have declared
so far. A quest's record, made right after its own scenes, is what declares
its scripts' properties, so a scene that a later quest's script names was
never built. The 2026-11-07 build logged 16 (`no lines in the cell quests`),
among them Cato's morning talk at Hoover Dam, which `VMQ03bTimerSCRIPT`
starts with `StartConversation` (18 lines, preflight 2026-11-07), Captain
Graham's and Benny's. Now every quest's record is made first
(`cell._quests`). The scenes' FormIDs hash from the property name, so they
are added and nothing moves.

A line's own script can start a scene too, and a scene's lines are made while
the scene is built. When its topic was in that same quest or in one already
done, the scene was named and never written (#611): in The Long 15, Sheriff
Bub's "Hey, what the hell are you doing?" (`ALBakerBubSQ02Topic05`), whose end
starts a quest. The quests are now gone through again until no scene adds one
(`cell.quest_talks`), as the greeting quest already was. The first pass is in the
old order, so only the missing scenes are added.

<a id="furniture-scripts"></a>**Furniture keeps its script (2026-11-07, not yet built).**
`furniture()` wrote no VMAD, so FNV's 16 scripted FURN lost their scripts:
every player bed (`PlayerBedSCRIPT`), Red Lucy's and Joana's beds, the casino
stools and Nero's couch, whose `OnActivate` adds Big Sal's force greet
(`VMS21SalBlockerTravel`, topic `VMS21BossGreeting`; 10 lines, preflight
2026-11-07). The FURN now carries the converted script, as DOOR and ACTI do;
the converted script blocks activation and calls `Activate` itself, as FNV's
does.

<a id="consumable-scripts"></a>**Consumables keep their script (2026-12-13, built that day, not played).**
`Consumables.alch` wrote no VMAD, so a scripted ALCH lost its script: the
birthday sweetroll (`CG02Sweetroll`, both games' files), the drugged wine of
"How Little We Know" (`VMS18DruggedWine`) and Lonesome Road's bedroll kit. It
also left every property typed as that script empty ("is not the right
type"), so `VMS18WineSCRIPT` could not enable the drugged bottle. A census of
every scripted base in the installed plugins found no other type losing its
script: weapons' on-hit scripts ride their hit effect, challenges' the
challenge quest, and a templated actor takes its template's.

<a id="talker-says"></a>**A talking activator says its topic itself (2026-11-07).**
A placed TACT's `Say`/`SayTo` in its own voice converts to
`TES4Polyfill.SayWhenFree(talker, topic, target)`, as for any other speaker:
FNV's Vault 11 chamber and slideshow voices, Curtis's radio and the monorail
recording. The importer collects the topics a script says from that call
(`script_facts.SAY_FREE`).

<a id="said-as"></a>**A line said as someone else (2026-12-28, issue #686, not built or
played).** FO3's `Say <topic> <force subtitles> <said as> <at the player>`
has something say a line in an actor's voice, with that actor's lines
(GetIsID): the National Archives intercoms, the planetarium, Vault 101's
shut doors, the Seward Square sermon, Fawkes's intercom, the Pitt's arena
and square speakers, Point Lookout's brain, the MS14 power armor and Old
World Blues' stealth suit. 193 calls, 161 of them with lines: Old World
Blues 92 of 103 (16 of its 27 topics were in no build, as nothing collected
them), Fallout 3 34 of 55 (its museum talk boxes name topics without lines),
the Pitt 23, Point Lookout 12, New Vegas none. Those from a named speaker
converted to a scene no Fallout 4 build makes, the others said the topic as
themselves, which no line allows, so all were silent.

- Fallout 4's `ObjectReference.Say(topic, akActorToSpeakAs,
  abSpeakInPlayersHead, target)` is the same command. The converter passes
  the voice to `SayWhenFree`: a placed actor of that base, else the base (the
  four door voices and the planetarium's have none placed), of which a
  disabled actor is made for the call. A second actor of a base that is
  placed is never made: most are unique.
- An actor's own `Say` ignores the voice and needs the actor loaded. The
  armor's and the suit's voices stand in a holding cell, so a marker at the
  player says their lines. A loaded one (the arena's announcer, Midea,
  Ashur) says the line themself.
- The lines test the actor they are said as, so the target link
  ([say target](#say-target)) goes on that actor.

<a id="thing-lines"></a>**A line a thing says ends (2026-12-28, issue #686, needs the new
F3NV.dll; not played).** `Say` by anything but an actor started the voice
and never finished: the End fragment did not run, a second response never
came and the subtitle stayed. The traces show it: Vault 11's chamber began 7
lines and ended 0, Super Duper Mart's loudspeaker 36 and 10.
Fallout4.exe 1.11.240: `Say` (0x1183550) starts the first response of a
thing's line once (0x4F48A0). What times it, plays the next and runs the End
is the reference's own update (virtual 0x288, 0x4F5120), and only two things
call it for a thing: a scene's dialogue action (0x413AAF, 0x63ECDD), which is
why radio lines end, and the player's update for the reference they are
turned to (0xD7F27F), which is why some loudspeaker lines did. Skyrim's
engine does the same
([measured live](../commentary/record_convert_dialogue.md#speak-as-lines-say-voiced)).
`thing_lines.cpp` follows both jumps to `Say`, remembers a thing that said a
converted topic, and gives it that update each frame until its line is over,
except while a pausing menu is open or the player's update does. It also
points the line at the thing instead of the actor it is said as, so the End
fragment (and `SayToDone`) runs on the thing, as the Begin does. It needs no
script or record, so installed builds gain it with the DLL. A save loaded in
the middle of such a line does not resume it.

<a id="named-bases"></a>**A base only another record names
([#1057](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1057), 2027-01-01, not
built, not played).** `CellBuilder.bases` holds the bases some reference
places, and `base()` makes no other, so what a record names but no cell
places came out empty. Measured in the built plugins: an explosion's light
(`Explosion768`) on 56 of FalloutNV.esm's 58 explosion copies that want one,
36 of Fallout3.esm's 40 and 23 of Lonesome Road's 24, and the muzzle flash's
light (`MuzzleFlashOrange352`, `MuzzleLaserRed300`) on 37 of 46, 16 of 20 and
4 of 8 projectile copies, so gunfire and blasts lit nothing; and the `XEMI`
color of 1,176 of FalloutNV.esm's references (light rays, fog and glass lit
by `VaultAmbDark`, `Vault87FlickerAmb`…) and 488 of Fallout3.esm's.
`CellBuilder.named_base` finds it in every base of the export
(`converters.base_index`) and makes it, as a script's property already did
([below](#base-properties)). Its FormID is its own FNV-derived one.

<a id="base-properties"></a>**A script property naming a base (2026-11-07, built in 1107e).**
Script properties were filled by name from placed references, actors,
quests, topics and items, never from other base records. Once furniture
kept its script ([furniture scripts](#furniture-scripts)), preflight found
`FALLOUTNV_VMS21NeroCouchScript.VMS21NeroCouch` unfilled: the couch's script
names its own base, and its timer checks the player sits on it
(`IsCurrentFurnitureObj`) before Big Sal's force greet, so the greet never
came. A property typed as a base (`Form`, `Activator`, `Furniture`, `Door`,
`Light`, `Static`, `MovableStatic`) naming an FNV placed base by EditorID
now gets that base's FO4 record (`ObjectScripts._base`), made if nothing
placed it yet. A base whose own script names it while it is written gets
its FNV-derived FormID (`CellBuilder.base`). Bases keep their FormIDs; the
build counts `base made for a script property`.

A base no reference places at all, only a script's `PlaceAtMe` (FO3's
Vertibird encounters, `FXArtilleryStrike01`, `FXFlyingRocks01`, the toxic
barrel and shotgun trap MSTTs), was missed: the name index read only
`cell.placed_bases`. It now reads every base of a placed type
(`converters.base_records`), and a base found that way joins
`builder.bases` before it is made (2026-11-19 preflight: 12 timer
properties).

<a id="placed-sounds"></a>**A sound a script places (2026-12-13, not built or
played).** `PlaceAtMe` of a SOUN named the sound's descriptor, which Fallout 4
does not place: the call returned None and the script's later Enable and
Disable failed (Zeta's teleporter hum and healing arch, 3 calls in 2
scripts; no other converted script places a sound). It now names a
`TES4SoundMarker_<sound>` property, filled with the sound's marker as a
placed reference of it gets (`Sounds.marker_named`).

Build 1107e made 15 bases this way. Preflight's unfilled-property errors
fell from 128 to 125, and the Nero couch property is no longer reported.
Not played yet.

<a id="evp-ends-npc-chats"></a>**EvaluatePackage ends an NPC chat its new package ends (2026-11-19, not built or played).**
In converted FO3 CG04 the Overseer went on interrogating Amata, lines and
idles, after the player walked in and Amata left. FO3 ends the
interrogation at stage 38: its fragment calls `evp` on both, and their
packages change (`GetStage CG04 >= 38`: Amata to `CG04AmataCower`, the
Overseer from `CG04OverseerInterrogation` to `CG04OverseerWait`). The
conversation is not a separate thing in FNV: `DialoguePackage` owns it
(`m_pkConversation`, stepped by the package's update,
`references/fnv_decomp/src/fallout/ai/dialoguepackage.cpp`), and
`StartConversation` (`xActorD::StartConversation`, 0x00935480 in
`mobileobject.cpp`) builds such a package for the speaker and gives it to
the listener too. When the package goes, the conversation goes with it. On
FO4 the chat is a scene (`TES4Chat_<topic>`, Speaker alias 0, Listener
alias 1000) that the package only starts, so it kept alternating its scenes.

The converted `evp`/`EvaluatePackage` is now `TES4Polyfill.EvaluatePackage(actor)`
(`command_rows_fallout4.py`; the FO4 override replaces the shared wrapper).
If the actor is in an NPC chat (`NpcChat`: the scene's Speaker and Listener
are both NPCs in that scene), `EndChatOnNewPackage` watches for 1 s; when
the actor's package is no longer the one it had before the evp, the chat
scene stops (traced as `chatend`). It works whether or not the speaker's
package was already marked done when the chat started.

Ruled out first:
- Every chat line carrying the starting package's conditions. FO3 does not
  re-check them between lines. `CG02OfficerGomezToButchAngry` needs
  `CG02.BlameButch == 1`, and its first line sets it to 2. `MQ06ElderTalktoLi`
  needs `MQ06.LiConv == 0`, and its lines raise it. Both chats go on. A census
  found 14 FO3 chats like this, 11 of them without Must Complete.
- The SayTo loop. Stage 36 is guarded by `GetStageDone 38`, and stage 38
  zeroes `InterrogationStage`.

Blast radius (FO3 / FNV exports): 1,058 / 2,027 `evp` sites now call the
polyfill. 314 / 406 of them name an actor that takes part in some NPC chat
(through a Dialogue package aimed at an NPC, or `StartConversation`), and
217 / 142 are bare (Self). The case most likely to fire mid-chat, an `evp` in
the result script of a line reached from an NPC chat's topic (GREETING left
out), comes to 28 in FO3 (13 on the speaker) and 8 in FNV. One of them is
CG04's own "Go to hell" (`setstage CG04 36; evp`). Behavior changes only
when that actor is in an NPC chat at the time and its package changes.
Open: whether FO3's evp also drops a script-started (`StartConversation`)
chat whose package still wins. Here such a chat ends only when the actor's
own package changes.
