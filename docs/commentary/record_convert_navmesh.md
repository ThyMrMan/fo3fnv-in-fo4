# record_convert/navmesh/ - PGRD to NAVM, LAND and worldspace

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/import_main.py`, `asset_convert/collision/collision_extract.py`, `asset_convert/lod/worldmap_clouds.py`, `fo3fnv_export/record_types/world.py`

## PGRD → NAVM/NAVI Conversion (PathGrid → NavMesh)
<a id="pgrd-navmnavi-conversion"></a>

TES4 PGRD (per-cell pathgrid of nodes+edges) is converted to a TES5 NAVM per
cell PLUS a single top-level NAVI (Navmesh Info Map). Implemented in
`record_convert/navmesh/from_pgrd.py` (`convert_PGRD`) and `record_convert/navmesh/navi.py`
(`build_navi_record`), wired in `import_main.py` Phase 4 for both interior
(`_build_cell_groups`) and exterior (`_build_world_groups`) cells.

- **NAVI IS MANDATORY**: Skyrim only uses a NAVM for pathfinding when it is also
  indexed in a top-level NAVI record. NAVM records alone are ignored. NAVI goes
  in the top-level group order immediately BEFORE CELL (verified vs xEdit
  `wbAddGroupOrder`, and added to `writer._group_order`).
> ### ⚠ Surface-generation sections below are HISTORICAL (flagged 2026-07-26)
>
> The **collision-voxel** algorithm described in the next block — and every
> `voxel.*` / `region.*` / `spanmesh.*` / decimation rule that follows from it —
> **is no longer how the navmesh is built.** Those modules are deleted from
> `master`. The live generator is the **pathgrid corridor-ribbon** model:
> [navmesh_corridor_redesign.md](record_convert_navmesh.md) (implemented),
> tuned per [performance_notes.md](performance.md).
>
> **Still current and safe to rely on** in this file: NAVI-is-mandatory, the NVNM
> and NVMI binary layouts, door handling/links, the base-model index, triangle
> flags, LAND VHGT decode, REFR rotation transpose, world-space obstruction, the
> collision cache, and the iteration tools. Treat the voxel/region/spanmesh
> pipeline details as background on a superseded attempt.

- **Algorithm (collision-voxel — HISTORICAL, see the notice above; rewritten
  2026-07-12 to replace the pathgrid-buffering approach that could not represent
  walls)**: VOXELIZE the real Havok
  collision geometry of everything placed in the cell. The collision mesh is
  exactly what the engine uses to decide what an NPC stands on / is blocked by,
  so we use it directly instead of guessing from the pathgrid. Modules live in
  `record_convert/navmesh/`:
  1. `world.gather_cell_geometry`: for every REFR, transform its base mesh's
     cached collision soup by the ref's FULL rotation + scale + position into
     cell space; split by surface normal into WALKABLE (|nz|≥cos46°) and
     BLOCKING. Exteriors also emit the LAND height field as walkable terrain.
  2. `voxel.build_heightfield` + `apply_filters`: rasterize into a column grid of
     Z-spans (CS=16u interior / 32u exterior, CH=8u), then Recast filters —
     low-hanging-obstacle merge, ledge (MAX_CLIMB=34u), min-headroom
     (AGENT_HEIGHT=128u) — plus agent-radius erosion (AGENT_RADIUS=24u) for a
     correct standoff from walls.
  2b. `voxel.stamp_pathgrid` — **the pathgrid goes in HERE, before any filter.**
     A band of PGRD_BAND (24u) either side of every pathgrid line is stamped as
     PROTECTED walkable spans, snapping onto real collision at that height where
     it exists and synthesizing a span where it does not. Protected spans are
     immune to every later stage: ledge filter, headroom filter, region cull and
     agent erosion all skip them. The stamp yields to NOTHING (an early version
     skipped columns with blocking collision, which silently refused to stamp
     staircases — a stair's own faces are steep, hence "blocking" — and left the
     storeys of a house as disconnected islands).
     **The sweep FOLLOWS THE WALKED SURFACE, not the edge's chord (2026-07-17).**
     Each step predicts `z + chord_slope` then locks onto the walkable surface
     nearest that prediction (window: PGRD_SNAP_Z=48 down, MAX_CLIMB up), so the
     ribbon walks down through gullies and up staircases like the NPC would; the
     chord is only the pacing fallback where geometry is absent. Snapping each
     sample independently against the raw chord had band columns alternating
     between terrain and chord height — a jagged lattice of near-vertical
     triangles down every hillside. Three self-contamination guards matter:
     (1) the follow ignores spans the sweep itself synthesized (`synth_tops`) —
     locking onto its own tail made climbing ribbons lag their chord and arrive
     a storey low (100+ broken edges in geometry-less cave cells); (2) a
     re-stamp keeps whichever pgz is CLOSER to the current sample — re-snapping
     onto a synth-merged span's walkable top ratcheted the mesh up furniture
     one MAX_CLIMB per pass; (3) post-sweep, a synthesized span within
     AGENT_HEIGHT of a SNAPPED protected span in the same column is dropped
     (two standable layers can't be that close; the chord fabricated air over
     real treads). Synth-vs-synth conflicts are kept — switchback flights both
     crossing a floor-less column are each load-bearing.
  3. `region.build_regions` + `seed_regions` + `keep_regions`: flood-fill spans
     into connected regions and KEEP only those a pathgrid node vouches for.
     Tabletops/roofs/ledges hold no node and are dropped. `keep_pathgrid_heights`
     then drops any span no pathgrid sample vouches for at its height — this is
     what stops navmesh appearing on the CEILING of a room a staircase passes over.
  4. `spanmesh.build_mesh`: mesh the SPAN GRAPH directly (see below). Then
     `_decimate` collapses edges, bounded by BOTH a plane error (MAX_SIMPLIFY_ERR)
     and a triangle-QUALITY test (aspect ratio ≤6, edge ≤TRI_TARGET_EDGE).
  5. `build.build_navmesh`: orchestrates the above, then `_drop_steep_triangles`
     (MAX_SLOPE_DEG is a HARD ceiling with no exceptions), `_cull_boundary_flaps`
     and `_prune_islands` (see below). Then this module computes adjacency,
     water flags, door triangles.

### 🔴 A door needs XNDP on the REFR, not just door triangles (found 2026-08-03)

**Symptom:** the *same* CharacterGen Ambush A stall as the drop-down bug above,
still present after that fix. The four Mythic Dawn assassins stayed in their
holding cell at stage 22+. Every layer checked out: `CGAssassinsAmbushA1-A4`
convert to Travel instances of the vanilla `Travel` template (00016FAA) with the
right `GetStage` CTDAs; all three packages per assassin sit on the actor's QUST
reference alias in TES4 order (ALPC verified in the written ESM); the aliases
are filled with the right ACHRs; `pack_validate.py` reports clean.

**Cause.** Three separate structures bind a door to the navmesh, and we wrote
only two:

| Structure | Direction | Written? |
|---|---|---|
| NVNM "Door Triangles" (in NAVM) | navmesh → door | yes |
| NAVI NVMI "Door Links" | navmesh → door | yes |
| **REFR `XNDP`** | **door → navmesh triangle** | **no** |

The engine builds its `BSPathingDoor` from the DOOR REFERENCE an actor is
heading for, so it needs the door→navmesh direction — and that is `XNDP` alone.
Without it a teleport door is not a pathing node: an actor whose destination
lies beyond it has no route, and simply never leaves the room even though its
package, alias and conditions are all correct.

**Vanilla census (the invariant):** 1,705 of 1,722 Skyrim.esm teleport-door
REFRs (99.0%) carry XNDP, and 1,705 of the 1,706 XNDP-bearing REFRs in the file
are teleport doors — the subrecord is essentially *the* teleport-door navmesh
binding. `XNDP` also appears as a literal in SkyrimSE.exe's REFR load switch.

**Layout** (xEdit `wbStruct(XNDP, 'Navmesh Door Link')`): `Navmesh FormID u32 +
Triangle s16 + 2 unused`, 8 bytes. The trailing 2 bytes are uninitialised CK
memory in vanilla (`DA08` x1262, but `0000` x107) — write zero.

**Ordering:** XNDP goes LAST, immediately before DATA — after XLOC/XOWN/XLRT/
XSCL. All 1,706 vanilla records agree.

**Fix:** `_convert_pgrd` already computes `door_tris` = `[(triangle, door_ref)]`
for NVNM; it now also exports `meta['door_xndp']` = `{door_ref: (navm_fid,
triangle)}`. `import_main` merges those across every navmesh right after
`build_edge_links` (triangle indices are final only then, and it must precede
the group builders that convert REFRs) and hands them to
`world.set_door_navmesh_links`; `convert_REFR` emits the subrecord.
`convert_worker.init_worker` replays the map into pool children — module state
like the location maps, and a worker missing it writes door REFRs with no
navmesh link at all.

Note `build_edge_links` only appends edge links to *exterior* meshes and never
reorders triangles, so indices captured before it stay valid.

<a id="fallout-edge-links"></a>**FO3/FNV edge links are authored, so they are
carried, not stitched** (`navm_falloutnv`). A Fallout navmesh names its
neighbours in NVEX (xEdit `wbRecord(NAVM)`: u32 type, NAVM FormID, u16
triangle; 10 bytes, the same as Skyrim's), and a triangle whose flag bit 0, 1
or 2 is set holds an NVEX index in that edge, not a neighbour triangle (xEdit
`wbNVTREdgeToStr`). The exporter dropped NVEX and the parser ignored the flag,
so a linked edge either vanished or, when its index was below the triangle
count, joined an unrelated triangle; the geometric seam pass then linked only
241 of the 2,727 exterior cells it counted (9%), though FalloutNV.esm authors
94,467 links on 4,105 navmeshes (4,095 exterior). NPCs could not cross an
exterior cell border: Sunny
Smiles's `VCG02SunnyTravelToWell1` started and she never moved. Each authored
link is now written after the mesh is packed, through `NavMeshView.add_link`
with the source link type, to the target's output FormID
(`derive_formid('NAVM', (cell, source FormID))`, mapped for every navmesh
before any is converted). `build_edge_links` only fills border edges that
carry no link, so it adds to them and never duplicates one.

<a id="every-mesh-in-a-cell"></a>**The seam pass keys every exterior mesh, not
every cell** (`edge_links._exterior_views`, `_stitch_seams`). It used to index
meshes by `(worldspace, grid)`, so a cell holding several kept only the last
one, and `_prune_dead_links` then stripped every link into the dropped ones.
That was invisible while every source had one exterior mesh per cell
(Oblivion's splitter cuts interiors only, after this pass), but FalloutNV.esm
has 990 exterior cells with 2 to 8 navmeshes (2,523 meshes, 59% of the
exterior). With the authored links carried in, the pass deleted 14,485 of the
94,467 across 1,466 meshes. Keyed per mesh, with each seam matched across
every mesh on both sides at once, it loses none, and 4,097 of 4,260 exterior
meshes end up linked (96%). With one mesh per cell the output is
byte-identical to the old pass (3,238 FNV meshes, one per cell, compared).

<a id="fallout-door-links-renumbered"></a>**FO3/FNV door links are renumbered
like every other reference** (`navm_falloutnv.parse_door_links`). An authored
Fallout navmesh names its doors in NVDP by the source FormID, `0010618E` for
the Prospector Saloon's front door. The converted plugin has Skyrim.esm as its
first master, so that door is written as `0110618E`, and `convert_REFR` looks
its link up by that id. The door links were stored unrenumbered, so the import
logged "1100 doors bound" while none of FalloutNV.esm's 1,108 teleport doors
got XNDP, and the navmeshes' own Door Triangles named records in Skyrim.esm's
space. No NPC could path through a door: Sunny Smiles's Back in the Saddle
package (travel to `VCG02SunnyOutsideMarkerREF` outside the saloon) started
and she never moved.

<a id="navmesh-worker-rebuilt-globals"></a>
**What `init_worker` must rebuild in every pool child** (`navmesh/worker.py`).
A spawned child does NOT inherit the parent's module globals, so each of these
is rebuilt per worker or the stage silently produces nothing:

- `text_reader._formid_index_offset` — the load-order master-index shift
  `get_formid()` applies (e.g. +1 for Oblivion.esm behind Skyrim.esm). Left at
  the default 0, every FormID `convert_PGRD` reads (PathingCell
  ParentCELL/ParentWRLD, door REFR links, ONAM base objects) keeps master index
  `0x00` instead of the plugin's real index; the engine then cannot resolve the
  navmesh's parent cell at load and null-derefs in `Hook_NavMeshLoad`. **MUST be
  set before any `get_formid()` call.**
- `collision_extract._COLLISION` — the per-mesh Havok collision soups the
  navmesh is voxelized from. Without it every cell has no geometry and produces
  no navmesh at all.
- `from_pgrd`'s door caches — see the door-center caches.
- The containment job (`core.process_job.join_pool_job`), so a worker cannot
  outlive a parent that dies without cleanup. No-op off Windows.

### Door placement convention + closed-pose cache (2026-08-03)

* **Placement rotation is the TRANSPOSE.**  Bethesda applies the inverse of
  the stored REFR rotation when placing a mesh (`navmesh/world.py
  _rot_matrix`, measured on the AnvilFG floor shell).  `_door_threshold` and
  every door direction formula used the naive CCW form — wrong for any
  rotation off 0/180, which is why it survived every cardinal-rotation test:
  Arvena's upstairs door (raw 90°) had its center one FULL door width from
  the real doorway.  Correct forms everywhere now: center offset
  `(lx·c + ly·s, −lx·s + ly·c)`; threshold `(sin rz, cos rz)`; facing
  `(cos rz, −sin rz)`.
* **The door cache measures the ORIGINAL NIF at the CLOSED pose**
  (`asset_convert.collision.collision_extract.door_closed_geometry`, built by
  `collision_extract.scan_door_axes` from `export/<plugin>/meshes`; the
  converted-mesh scan no longer writes it).  The 'Close' controller
  sequence's FINAL key values override the animated nodes, and the union
  bbox of the KEYED shapes — the door leaf/leaves, never frames or static
  fence sections — gives `[axis, width, center_x, center_y, z_min]` per
  model.  This is the only correct source: idgate01's leaves are STORED
  mid-open (nowhere near the doorway; they swing 90° shut), its static side
  grates span 269u where the keyed leaves close to 133u, and the converted
  collision (the previous source) additionally baked the leaf transforms
  wrong — which is what rotated the CharacterGen pen gate's Door Triangle
  90° and put a corner at the door center.  z_min (the closed slab's base)
  also replaces the whole-NIF bounds z-min as the pivot→floor drop.
* **Attach completion ladder** (in order, each a measured failure): stitch →
  T-junction split → apex bridges → **carve** (`_carve_door`: locally remove
  the same-storey triangles overlapping the wedge, retriangulate the region
  minus the wedge from their own vertices with the kept-mesh boundary edges
  and the wedge's edges forced back — the last resort when another sheet's
  uncut ground covers the doorway) → **door-to-door bridge** (a 2-triangle
  strip to the nearest other door triangle: a room with doors but no
  pathgrid, the CharacterGen pen, keeps nothing else to attach to) →
  withdraw.  The attach runs TWO passes so a door with nothing to attach to
  can succeed once its neighbours attached.
* **Known limitation**: pathgrid-less interiors (prison pens, closets) keep
  only door triangles plus their bridges — thin but traversable door to
  door; and a door no pathgrid approaches within 384u still gets no
  triangle.

<a id="storey-grouping-by-connectivity"></a>**Storey grouping is by CONNECTIVITY, not a Z threshold** (`corridor_union._storey_groups`). Flattening a cell into one 2D union bridges an upper and a lower floor that overlap in plan, producing triangles with corners on two floors at once. A Z threshold cannot separate them either, because a STAIRCASE legitimately spans two floors. So two ribbons join the same storey when they share a pathgrid NODE and their heights AT THAT NODE agree within `SAME_SURFACE_Z`: a stair joins the floor at its foot and the floor at its head, merging all three, while two floors that merely overlap in plan and share no node never merge.

#### <a id="child-worldspaces-walk-the-parents-land"></a>A child worldspace walks on its PARENT's land

**Code:** `navmesh/pool.py::navmesh_land_at`. A job's land used to be
`land_by_cell[cell_fid]` — the LAND under that exact CELL. But a child
worldspace (WNAM set) whose PNAM does not clear bit 0 (Use Land Data) draws the
**parent's** land; every TES4 child qualifies, because TES4 authors no PNAM and
the engine's WNAM default is "use everything"
([child worldspace PNAM default](fo3fnv_export_records.md#child-worldspaces)).
The child's own LAND is never drawn, so the navmesh was built on the wrong
terrain, or on none at all.

The job's land now resolves through the WNAM chain to the worldspace whose land
is drawn, at the same grid square, masters included. The child's own LAND is
only a fallback where the parent has none. Authored FO3/FNV PNAMs without bit 0
keep the child's own land.

Cellview and every `NavIndex` tool resolve a cell's land through the same
function (`tools/navmesh/index.py::NavIndex.land_for`). Before that, they read the
LAND stored under the cell's own FormID, so the Fringe's `XPGardensExterior`
(−13, 0) opened on the child's `00018EC9` (base 73), not the parent's
`0000D4EC` (base 253) the pipeline builds on.

Found through Jayred Ice-Veins, who stopped leading the player in SE02 ("Through
the Fringe of Madness"). SETheFringe is a child of SEWorld (`00009F18`):

| Fringe square | Own LAND | What the navmesh did |
|---|---|---|
| (−12, 0), the Garden courtyard gate | none in Oblivion.esm | built as landless: no cell clip (`corridor.py` clips only when `land_rec` is set), vertices spilled to x −49,452…−44,867, **0** edges on the x −49,152 seam, **0** links to (−13, 0) |
| (−13, 0) | `00018EC9`, VHGT base 73 (×8 units) | built on terrain the game never draws; the parent's `0000D4EC` has base 253 |

The escort destination (`XSE02JayredFindBones`) was unreachable from Jayred and
from his house (`tools/navmesh/reach.py`). The escort procedure then ran with
no route (`GetCurrentAIProcedure` = −1), and neither `evp` nor `ResetAI`
revived it. After the fix, (−12, 0) is clipped to its square, has 3 seam edges
and 3 links to (−13, 0) and 19 links in total, and both routes are reachable.
NAVM FormIDs did not move (8,239 before and after).

Oblivion.esm has 1,765 exterior cells with no LAND of their own (93 in
SETheFringe). Any of them with a pathgrid got the same unclipped mesh.
`pool.py` is outside the cache tag, and each cell's land VHGT is in its
`geom_hash`, so only cells whose resolved land changed rebuild.
`tools/navmesh/audit.py` and `cell_check.py` still read the cell's own LAND.

### 🔴 Corridor redesign regressed edge links — the ribbons never reach the seam (found 2026-07-23)

The pathgrid-corridor redesign (build.py/corridor*.py, "THE PATHGRID IS THE
MESH") builds one flat ribbon per pathgrid EDGE. But `build_edge_links` matches
triangle border edges lying within `SEAM_BAND` (24u) of the exact cell-boundary
plane, and a corridor ribbon stops at the last pathgrid NODE **inside** the cell
— it never reaches the seam. Result: only **182 edge links across 6,504
exterior meshes**, every exterior cell an island again. Pinarus could leave his
house (interior door works) but couldn't cross a single Anvil grid seam.

**The missing input is PGRI (InterCell).** TES4 PGRD carries, besides the
intra-cell `Point[i].Edge[j]` topology, a **PGRI array of cross-cell links**:
each entry names a LOCAL node and the world-space EXIT point it connects to in a
neighbouring cell. `convert_PGRD` built edges only from `Point.Edge` and ignored
PGRI, so no ribbon ever crossed a boundary.

**Fix (two parts):**
1. **Export bug — PGRI is 16 bytes, not 14:** U16 local node, **2 unused
   bytes**, then float X/Y/Z of the FOREIGN node (xEdit
   `wbDefinitionsTES4.pas`: `wbInteger('Point', itU16), wbUnused(2)`). The old
   14-byte reading misaligned every entry after the first into uninitialised CS
   memory (denormal floats ~1e-41, node indices like 17306). Fixed in
   `fo3fnv_export/record_types/world.py::_pgri_lines`. This is a pure-dump
   correctness fix — it belongs in the export, per CLAUDE.md.
   - **The unused bytes are NOT zero.** UESP's `long` reading made the node a
     U32, which pulled CS garbage into the high half (`794951681` =
     `0x2F620001` = node 1). `_collect_intercell` then dropped it as out of
     range, so the ribbon never reached the seam — Nehrim grid (-16,-9)/(-15,-9)
     had no link at y≈-35000. Measured on the U32 export: 26,323 of 82,121
     Nehrim entries and 31,751 of 290,661 Oblivion entries had the high half
     set; every one is in range once read as U16 (0 remain out of range).
2. **Import — build a cross-seam ribbon per valid PGRI link.**
   `pgrd_to_navm._collect_intercell` parses PGRI, drops residual garbage
   (LocalNode out of range, `(0,0,~0)` padding, non-finite / far-away exits),
   and for each survivor appends a synthetic node at the exit point plus an edge
   LocalNode→exit. The ribbon then physically crosses the boundary plane. To keep
   each mesh inside its own cell, `corridor_union.build_union_mesh` takes a
   `cell_bounds` rectangle (exterior only) and **clips the unioned coverage to it
   with shapely** before triangulating — leaving a clean border edge exactly on
   the seam for `build_edge_links` to stitch. Chosen over extending geometry into
   the neighbour cell (the "clip at seam, links only" model).

**Verified** on the 8 Anvil cells around Pinarus (worldspace 0x0001C31A, grid
x −48..−46, y −9..−7) via `tools/navmesh/seam_probe.py`: before = 8 isolated
islands; after = **104 reciprocal Portal links, all 8 cells in ONE connected
component**. InterCell yield jumped with the export fix (e.g. grid (−47,−8):
30→42 of 58 kept; total portals in the patch 30→104). `tools/navmesh/seam_probe.py
--wrld <hex> --gx lo hi --gy lo hi` reports per-cell seam-edge counts, InterCell
kept/raw, reciprocity, and the connected-component structure for a cell range —
use it to spot-check a region without a full rebuild.

## Cell geometry gathering (`world.py`)
<a id="cell-geometry-gathering"></a>

**Code:** `record_convert/navmesh/world.py`

<a id="refr-placement-is-the-transpose"></a>**A REFR's placement matrix is the TRANSPOSE of the naive product** (`_rot_matrix`). Oblivion and Skyrim store a REFR's rotation and the engine applies its INVERSE when placing the mesh, so the placement matrix is `(Rz @ Ry @ Rx).T`. Verified on AnvilFightersGuild: the floor shell has RotZ = -90 deg, and only the transpose lands its footprint (x -852..584, y -822..431) under the cell's pathgrid (x -769..511, y -742..357) -- **52/52 nodes inside, vs 34/52 with the non-transposed matrix**, a ~180 deg error that put the room mesh backwards relative to the furniture.

<a id="vhgt-offset-scales-too"></a>**BOTH the VHGT offset and its accumulated deltas scale by `_VHGT_UNIT`** (`decode_vhgt`). The layout is a float offset then a 33x33 grid of SIGNED int8 gradients -- the first column of each row is a delta from the previous row's first column, and within a row each column is a delta from the previous. The old converter did `offset / 8` going in and `* 8` coming out, which cancels for the deltas but silently ANNIHILATES the offset's contribution, so every exterior cell's terrain came out at the wrong absolute height. For **Tamriel (47,6) that put terrain at z=829..3213 while the cell's own pathgrid and REFRs sat at z=18288..19776, a ~16,700u error**; with the offset scaled correctly the terrain lands at 17608..19992, under the objects standing on it.

<a id="placements-are-slope-resplit"></a>**The walkable/blocking split is re-derived from PLACED normals** (`gather_cell_geometry`). Rotating a static can turn a floor triangle into a wall and vice versa, so the cache's local-space classification cannot be trusted once a rotation is applied. Both classes are re-split: the extractor classifies by slope alone, so a cached wall face that the placement lays flat is floor. Re-splitting only the walkable class left **4,743 of 60,125 placed wall faces in Nehrim's SchattenrufMinePart04 flatter than the walk limit** — rotated cave rocks (`crock02`/`crock03`) whose tops the pathgrid walks on. As walls they covered the floor beneath them (2,378 of 2,978 floor columns on the climb past the bridge) and left only the pathgrid's protected strip standing.

<a id="door-panels-are-never-blocking"></a>**A door panel contributes no BLOCKING collision, but keeps its FLAT faces** (`gather_cell_geometry`, `skip_bases`). A door is a thing an actor OPENS, never a wall: vanilla navmesh runs under every door, and treating the panel as blocking walls off the corridor wherever the panel happens to be parked -- measured on **Pinarus's upstairs ANIMATED door, whose at-rest panel sits 47u from its threshold ACROSS the passage**, pinching the ribbon to nothing and making the doorway unwalkable. The walkable faces stay because a trapdoor or platform door IS the floor the pathgrid walks on -- measured on **ImperialDungeon01 nodes 243-248, whose whole junction stands on a flat door piece**; excluding it wholesale deleted the floor. Gates are authored upright and laid flat by rotation, so the classification comes from the placed slope, and steep door faces are DISCARDED rather than demoted to blocking (a vertical panel's edge sliver would wall the doorway right back up).

<a id="land-split-for-the-grid-rasterizer"></a>**`split_land=True` keeps LAND terrain separate** (`gather_cell_geometry`). Terrain is a regular grid of large triangles, and the generic scalar rasterizer spends most of an exterior cell's build time on it, so the caller sends it down the vectorized grid-rasterizer path instead.

<a id="wild-placements-are-dropped"></a>**A REFR placed beyond `MAX_PLACEMENT` (1e7) contributes no collision** (`_finite_placement`). Such a ref is nowhere near the pathgrid so it could contribute nothing usable, and a non-finite or absurd placement crashed a worker and failed the whole Nehrim import with a bare `BrokenProcessPool`. The ref itself is still converted and written normally by the record path.

Oblivion's worldspaces span roughly ±2e5 units (a 4096-unit cell grid at ±32 blocks), so the 1e7 threshold is ~50x the whole map and cannot be a real placement. **This is not defensive padding.** Nehrim genuinely ships refs whose position the CS never initialised: **17 REFRs across 10 base objects carry PosY = 8.936455989415117e+17** (with PosX = 1.68e-36), e.g. REFR `001E57C4` in cell `001E4FEC`. Placing one stretches the cell's triangle soup to 8.9e17 units wide, which blew the native TriGrid's dense bucket grid to **5.4e14 buckets — a 4-billion-GB allocation** whose `std::bad_alloc` aborted the pool worker.

## <a id="ledge-links"></a>Ledge links: both sides, or neither

**Code:** `record_convert/navmesh/from_pgrd.py` (`_resolve_ledge_links`)

A DROP-DOWN between disconnected storeys is Skyrim's own mechanism for
stepping off a ledge — vanilla Skyrim.esm carries 476 Ledge Down / 467 Ledge Up
across 3,000 navmeshes. Bridging the gap with triangles instead makes actors
walk on air across the lip.

On each linked triangle the link goes on the edge that has no neighbour and
faces the other side; vanilla marks it with the per-edge link bit
(0x0801/2/4).

**A pair is committed only if BOTH directions resolve an open edge.**
`_open_edge_towards` is evaluated independently per side, and slightly
asymmetric geometry can make one side find a facing open edge while the other
does not. A one-sided link is what the CK's own loader flags as *"Bad portal
navmesh ID/triangle index … the cell needs to be refinalized"*.

Measured: exactly **1 of 234,612** vanilla-verified portal links in a full
Oblivion.esm conversion came out one-sided this way, in FortRayles. Skipping
the half-resolved pair leaves that lip un-linked — no fall-through — instead of
writing a reference the engine's own validator rejects.
