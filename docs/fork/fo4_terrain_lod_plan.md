# Plan: our own Fallout 4 terrain LOD, better than vanilla (2026-11-12, refreshed 2026-12-19)

Status: phases 0 to 6 and the quality presets are built, on by default, and
passed in game on both games. The last batch,
[trees and quest-changed landmarks](#trees-and-toggles), is built and not
played. Status lives in [ROADMAP.md](ROADMAP.md).
Research behind it: [LOD research](research/fo4_lod_research.md).
Replaces the converted FNV tiles in [terrain LOD](fo4_pipeline.md#terrain-lod).

**Goal.** Distant land with no gaps between tiles, built the way FO4's own
LOD is built, from the land itself rather than from FNV's prebuilt tiles,
with a little more detail and texture than vanilla, and showing mods' land
edits. What is not built yet is under [Later](#later).

**Why not keep FNV's tiles.** They share no edge points (gaps up to 1,968
units, [measured](research/fo4_lod_research.md#gaps)), carry 256² textures
baked by FNV's own renderer, and never change when a mod reshapes the land.
Building from LAND fixes the edges by construction and lets us pick the
budget.

## <a id="target"></a>What we build, against vanilla

"Ours" is the default `high` preset; the others are under
[quality presets](#quality).

| | Vanilla Commonwealth | FNV tiles today | Ours |
|---|---|---|---|
| Source | the CK, from LAND | FNV's prebuilt tiles | LAND (FNV's VHGT, VCLR and texture layers) |
| Surface triangles per tile | about 1,900 to 2,000 at every level (4.0.0: 3,880) | about 1,500 at levels 4 and 8, 2,000 at 16 | budgets of 6,000 at level 4, 4,000 at 8, 3,000 above |
| Tile edges | unmatched (13 to 22 irregular points a side), skirts over them | unmatched, vanilla-depth skirts (Phase 0) | same points on both sides at every level, skirts as vanilla |
| Cell borders inside a level-4 tile | not kept (1 to 6 points on an inner cell line) | not kept | not kept |
| Skirts | 1,000 units per level step (1,000 to 4,000) | as vanilla (Phase 0) | as vanilla, deeper (up to 4,096) only under cliffs |
| Diffuse | 512² BC3 | 256², FNV's bake, BC1 | 1,024² at level 4, 512² above, BC1 (built) |
| Normal map (`_msn`) | 512² BC3 | 256², FNV's, BC1 | 1,024² at level 4, 512² above, from VHGT with `LTEX` detail at level 4, BC1 (built) |
| Water | `WATER` node, segmented at level 4 | `WATER` node from FNV's water shapes, 16 cell segments at level 4 ([distant water](fo4_pipeline.md#distant-water)) | the same, carried over from FNV's tile; built from `XCLW` in a world with none |

Rough size for WastelandNV's 1,360 tiles, with mipmaps: level 4's 1,024
tiles at 1,024² diffuse and 512² normal map come to about 1.7 GB in BC3
(about 1 GB with a BC1 diffuse); the 336 higher tiles at 512² about
0.25 GB. Vanilla's 2,304 level-4 tiles take about 1.6 GB. Measured so far:
a 512² BC1 normal map with mips is 170 KB, 231 MB for the world (FNV's
256² ones: 43 KB). In game the presets differ by 0 to 1 FPS, and `ultra`
takes 300 to 700 MB more video memory ([presets](#quality)).

## <a id="refresh"></a>What the code changed since 2026-11-12

Checked against the code on 2026-11-26, before Phases 3 to 6; what those
changed is in their own sections:

- **Tiles in world coordinates.** Fallout 3's `washmontop` authors its
  tiles in world coordinates; `tile_origin` takes the corner off
  ([world frame](fo4_pipeline.md#terrain-lod-world-frame)). Tiles from
  LAND are built in the tile's own frame, so this stays only on the FNV
  tile path and on the water read from FNV's tiles.
- **Distant water is built** (`WATER` node, level 4 cut into 16 cell
  segments). LAND has no water mesh, so a LAND-built tile carries the FNV
  tile's water (`land_btr` reads it). A world with no FNV tiles has no
  distant water yet (Phase 5).
- **Fallout 3's 15 LOD worlds** go through the same code: 14 in the tile
  frame, `washmontop` in world coordinates. Phase 1 reads any world's LAND
  the same way, so none needs its own path.
- **Object LOD trims against the `.btr`** and its run's cache key includes
  the worldspace's `.btr` ([object LOD](fo4_pipeline.md#object-lod)), so
  switching to LAND tiles re-bakes object LOD once. The masters' LOD meshes
  are staged before the run
  ([master meshes](fo4_pipeline.md#object-lod-masters)); Phase 5's bake
  needs the same.
- **Tree LOD** is object LOD (cards and `_lod.nif` through LODGen,
  [tree LOD](fo4_pipeline.md#tree-lod)); nothing here touches it.
- **`LODSettings` grid rounding.** The grid's size is rounded up to a
  power-of-two count of top-level tiles across, or the game crashes in
  `BGSBtrDB` (Freeside, [terrain LOD](fo4_pipeline.md#terrain-lod)).
  Phases 1 to 4 keep FNV's tile list, so `lod_settings` and its grid are
  unchanged. A world with no FNV tiles (Phase 5) needs our own list: tiles
  aligned to the grid's south-west cell, written through the same
  `lod_settings`.
- **A mod's build writes no LOD for a master's worldspace**
  (`cell._world_groups`, [DLC LOD](fo4_plugin_layout.md#dlc-lod)), so a
  mod reshaping WastelandNV changed no distant land. [Phase 5](#p5) fixed it.

## <a id="phases"></a>Phases

### <a id="p0"></a>Phase 0 (S): skirts on FNV's tiles, now

Replace `terrain_lod.without_skirts` with vanilla-depth skirts: keep each
tile's surface, drop FNV's -14,098 skirt and hang a new one under every
border point, 1,000 units per level step (level 4: 1,000; 8: 2,000; 16:
3,000; 32: 4,000). This closes today's gaps with FNV's tiles and is kept as
the fallback for a world whose LAND we cannot read.

- **Checked by:** the edge measurement ([checks](#checks)) showing every
  crack covered; The Fort, where the old full-depth skirts stood as walls;
  the rail-line spot.
- **Risk:** a 1,000-unit skirt can still show as a wall where FO4 hides a
  neighbouring tile; vanilla lives with the same.

**Built** (`terrain_lod.with_skirts`, which calls `hang_skirts`): FNV's
skirt goes, and each border edge of the surface (as its triangle runs it,
strip stitches skipped) gets two triangles down to copies of its points
`skirt_depth(level)` below, with the same UVs, facing out. Only used
vertices are kept, so the tile's bound no longer reaches -14,098.

**Measured offline** around Goodsprings (cells x -32 to -1, y -16 to 15;
the 158 tiles touching x -36 to 3, y -20 to 19 written to
`D:\scratch\terrain_lod_skirts\before` and `after`), heights every 64 units
along each shared edge with `tools/lod/terrain_lod_edges.py`. "Open" is the
part of a gap no skirt covers, over 1 unit:

| Edge | Edges | Samples | Worst gap per edge, median | Worst gap | Open samples before | Edges / tiles open before | Open after |
|---|---|---|---|---|---|---|---|
| level 4 beside 4 | 144 | 36,864 | 87 | 329 | 28,550 | 144 / 96 | 0 |
| level 4 beside 8 | 160 | 40,960 | 185 | 792 | 37,724 | 160 / 128 | 0 |
| level 8 beside 8 | 40 | 20,480 | 243 | 701 | 17,267 | 40 / 32 | 0 |
| level 8 beside 16 | 48 | 24,576 | 421 | 1,083 | 22,920 | 48 / 44 | 0 |
| level 16 beside 16 | 12 | 12,288 | 647 | 1,209 | 11,259 | 12 / 12 | 0 |
| level 16 beside 32 | 16 | 16,384 | 946 | 1,733 | 16,041 | 16 / 18 | 0 |
| level 32 beside 32 | 5 | 10,240 | 1,388 | 1,634 | 10,002 | 5 / 6 | 0 |

Every gap is under the higher tile's skirt (worst 1,733 against level 16's
3,000). Cost per tile, land shape: level 4 1,514 to 1,767 triangles
(+17%), 8 +8%, 16 +7%, 32 +5%; vertices slightly fewer (FNV's unused skirt
points dropped); files +7% at level 4. Not yet checked in game: The Fort
and the rail-line spot.

### <a id="p1"></a>Phase 1 (M): heights from LAND — built 2026-11-26, played

`terrain_land.cell_heights` decodes each grid cell's `VHGT`
(`decode_vhgt`, as `exterior` reads it), 33 × 33 points per cell;
`tile_heights` lays a tile's cells out on one grid, every land point at
levels 4 and 8, every 2nd at 16 and every 4th at 32 (at most 257 a side).

- **A plugin with masters** takes its masters' LAND under its own: the
  build passes `Exterior.cells` and `Exterior.land`, which come from
  `export_records` and `land_of` → `RecordFinder`, layered over every
  master's export with the plugin's own record winning per cell
  (`export_index._layer`, [master blindness](../../CLAUDE.md#master-blindness)).
  A child worldspace that uses its parent's land (`PNAM` Use Land Data) has
  no LAND of its own and keeps FNV's tiles.
- **Cells that disagree on a shared edge.** 40 of WastelandNV's 32,515
  shared cell edges differ (28 by over 64 units, worst 1,312, mostly on the
  world's rim at ±64). A shared point takes the east, then north, cell's
  height, and a tile reads the cells past its east and north edges too, so
  both tiles beside an edge take the same row. Before this rule the
  whole-world measurement showed same-level gaps up to 861.
- **Cells with no LAND:** a hole the land encloses (`holes`) gets heights
  spread in from the cells around it (`filled`), once per world, so every
  tile sees the same. Outside the land's edge, cells inside a shipped partial
  tile take the worldspace's `WRLD DNAM.DefaultLandHeight`
  (`world_land_height`, matching FO3/FNV's prebuilt partial tiles to the exact
  unit — e.g. 12,288 on `WashMonTop` and `AdamsAFB`, 1,000 on `Freeside`,
  -2,048 underwater on `PointLookout` — so partial tiles never leave square
  cutouts beside flat outer tiles, and never edge-extend cliffs past coasts).
  Child worldspaces with `PNAM` Use Land Data (bit 0, e.g. `ParadiseFalls`)
  keep their prebuilt tiles. WastelandNV has 16,386 land cells and no holes.
- **Under water:** heights kept as they are; the `WATER` node covers them.

### <a id="p2"></a>Phase 2 (M): the tile mesh — built 2026-11-26, played

`terrain_land.tile_mesh`, then `terrain_lod.land_btr`:

- **A right-triangle hierarchy** (as Mapbox's Martini, RTIN) over the
  tile's grid: each point's error is how far it lies off its triangle's
  hypotenuse, at least its descendants', and the points over a threshold are
  added. That keeps the mesh watertight inside the tile with no T-junctions.
- **Fixed border.** Every tile edge has a point every `level × 128` units
  (33 a side) and no other: those are forced in, every other edge point is
  never added, nor any point whose adding would need one (its cone). So
  same-level neighbours share every edge point, and a coarser neighbour's
  points are every other one of a finer one's.
- **Budget** by threshold (the numbers here are the first ones; each
  [preset](#quality) now sets its own): the triangles of a triangulated square are
  2V − B − 2, so the threshold falls out of the sorted errors. Level 4:
  4,000; above: 3,000 (`BUDGET`, `DEFAULT_BUDGET`); never under 1 unit of
  error. At 2,048 above level 4 the tiles were only even with FNV's (level
  8 median off VHGT 39 against FNV's 36), since this hierarchy spends
  triangles less freely than FNV's simplifier; at 3,000 they beat it at
  every level.
- **No cell borders at level 4.** The plan had level 4 built cell by cell
  so it matches the loaded land; vanilla does not (its level-4 tiles have 1
  to 6 points on an inner cell line, gaps up to 2,496 tile units), and
  keeping them every 512 units put the worst error at 644 against 336
  without. `CELL_LINES` can turn it back on per level.
- **Skirts** as Phase 0, hung on the tile's square (`hang_skirts`), so a
  tile whose land stops short of its edge hangs none there.
- **Precision:** no shift needed. Positions are half floats in tile units;
  VHGT heights are multiples of 8, so every height is exact below 16,384
  units (measured: 0 error on every vertex, WastelandNV's Goodsprings
  window up to 15,112). Translation stays 0, as in every vanilla tile.
- **Layout** as `terrain_lod.btr` writes it (land shape, texture set,
  `WATER` node, multi-bound; `_tile` writes both); UVs u = x, v = 1 − y.

**Measured offline, WastelandNV** (scratch, no game build). Edges, the
whole world's 1,360 tiles, every 256 units:

| Edge | Edges | Worst gap per edge, median | Worst gap | Open |
|---|---|---|---|---|
| level 4 beside 4 | 1,984 | 0 | 0 | 0 |
| level 4 beside 8 | 1,920 | 108 | 1,113 | 0 |
| level 8 beside 8 | 480 | 0 | 0 | 0 |
| level 8 beside 16 | 448 | 327 | 1,904 | 0 |
| level 16 beside 16 | 112 | 0 | 0 | 0 |
| level 16 beside 32 | 96 | 776 | 2,884 | 0 |
| level 32 beside 32 | 24 | 0 | 0 | 0 |

Around Goodsprings (the Phase 0 window, 158 tiles) the cross-level medians
drop against FNV's tiles (4 beside 8: 139 from 185; 8 beside 16: 351 from
421; 16 beside 32: 595 from 946) and every same-level gap goes to 0.
Surface against VHGT at every land point of the tiles wholly inside the
window, with tile size:

| Level | Tiles | Triangles (FNV / ours) | Off VHGT median (FNV / ours) | 95% | 99% | Worst | File KB |
|---|---|---|---|---|---|---|---|
| 4 | 64 | 1,499 / 3,775 | 13.7 / 8.0 | 56.5 / 40.0 | 88 / 60 | 516 / 336 | 20 / 49 |
| 8 | 16 | 1,498 / 2,916 | 36.3 / 31.0 | 141 / 132 | 217 / 189 | 735 / 520 | 20 / 39 |
| 16 | 4 | 1,994 / 2,962 | 93.8 / 72.5 | 367 / 284 | 549 / 391 | 1,266 / 912 | 26 / 39 |

Freeside (FreesideWorld, 39 tiles): 0 gaps both ways. Time: the whole
world in 62 s on one thread, cold (FNV's path: 53 s); the work cache keeps
each tile after. The FNV-tile path's bytes are unchanged (three tiles
compared with the user's 2026-11 build's archive).

### <a id="p3"></a>Phase 3 (M): textures — built and played (FNV + FO3)

- **Normal map, built** (sizes now come from the [preset](#quality);
  `terrain_land.normal_map`, `terrain_lod.normal_plan`):
  from the tile's full-resolution heights (every land point, so the land's
  own detail lights distant hills), 512² at every level, FO4's model-space
  layout: R x, G up, B y, image column along x, row 0 at the north edge,
  BC1 as today's. Checked against FNV's own normal maps in the same layout
  ([terrain LOD](fo4_pipeline.md#terrain-lod)): per-channel correlation
  0.89 to 0.98 on five tiles across the levels, same means (Lake Mead's flat
  tile: green 0.37, nearly constant). 0.01 s a tile at level 4, 0.08 s at
  32.
- **Diffuse, built** (`terrain_land.diffuse_map`, `terrain_lod.diffuse_plan`):
  composited from each cell's `land_layers.land_textures` shares (reused
  from `Exterior.group`, so distant ground matches what FO4 draws up close)
  and shaded by `VCLR`, at 1,024² (level 4, 682 KB with 11 mips) and 512²
  (levels 8 to 32, 170 KB with 10 mips), 8 repeats per cell (512 world units
  per repeat), BC1. `LTEX` diffuses resolve through `export_file` under
  `textures/landscape/` then `textures/` (catching DLC paths such as
  `nvdlc02/landscape/terrain/`), so texture replacer overlays (NVTUP) also
  change distant land and invalidate each affected tile's content signature.
  Missing cells inside a partial-land tile fill with the default texture so
  mipmaps never bleed black. Measured offline against the original games'
  baked diffuses (per-channel correlation and RGB means):
  - WastelandNV (6 tiles across levels 4 to 32, Goodsprings, Strip, Lake
    Mead): correlation 0.90 to 0.97, means within 0.006 (756 MB total diffuse
    for all 1,360 tiles; 0.30 s per level-4 tile on one thread, threaded in
    the build).
  - Fallout 3 Wasteland (4 tiles, levels 4 to 16): correlation 0.69 to 0.79,
    means within 0.009.
  - Honest Hearts (`NVDLC02ZionCanyon`, 4 center level-4 tiles): correlation
    0.92 to 0.95, means within 0.004.
  - Point Lookout (`DLC4Pointlookout`, 4 center level-4 tiles): correlation
    0.92 to 0.97, means within 0.008.
- **Format note:** BC1 is used for both diffuse and `_msn`. BC3 shares the
  same 5-6-5 RGB block as BC1 and only adds alpha (doubling size for no RGB
  precision gain), so if play testing shows banding on smooth gradients the
  upgrade path is BC7 (or higher resolution), not BC3.
- **Colour check:** the composited level-4 diffuse against a screenshot of
  the loaded land at the same spot, so distant ground does not turn darker
  or lighter than near ground (a common xLODGen complaint).

### <a id="p4"></a>Phase 4 (S): into the build — default on (built, played on Phase 3 v2)

- `F3NV_TERRAIN_FROM_LAND` has been removed: `LAND`-built terrain LOD
  (mesh, normal map, and 1,024²/512² BC1 diffuse) is now unconditional
  whenever a worldspace has `LAND` and is not a `PNAM` Use-Land-Data child
  worldspace.
- `.btr` tile generation runs in parallel across `ThreadPoolExecutor(profile_cores())`
  (warming tile 0 on the main thread) and applies half-float `ShiftZ`
  (`terrain_lod.z_shift`) into shape `translation[2]` only when
  `max(|z|) / level > 16384`, leaving normal tiles at `translation = (0, 0, 0)`
  byte-identical to Phase 3 v2 while preventing half-float overflow on extreme-Z
  mod worldspaces.
- Each tile's mesh is work-cached on its sampled heights, water input
  (FNV tile bytes or synthesized `cell_water` bytes), level and texture names,
  with the generator's code; each normal map is staged under a hash of its
  full-resolution heights. A rebuild touches only tiles whose land changed.

### <a id="p5"></a>Phase 5 (M): standalone load-order LOD bake (`F3NV - LOD`) — built and played (FNV + FO3)

Terrain and object LOD baking have been moved out of per-plugin builds
(`cell._world_groups`, `build_finish.finish`, `part_replay.meshes`) into a
standalone load-order baker (`fo4_import/pipeline/lod_bake.py`), so future
LOD work requires zero plugin rebuilds and mods editing a master's worldspace
update distant terrain and object LOD:

- **One bake per worldspace** across the built load order (`lod_bake.bake`):
  topologically sorts plugins by `TES4 MAST`, reads built `WRLD` records to
  determine worldspace ownership, and layers `CELL`, `LAND`, and `LTEX` mixes
  in load order (owner first, later plugins override per cell; each plugin's
  `LTEX` FormIDs remap to canonical file paths before cross-cell border
  blending so custom mod `LTEX` records never collide).
- <a id="played-order"></a>**The order is the one played (#365).**
  `--mods` used to sort by mod folder name, masters first, so YUP won over
  mods that load after it in the game. `lod_bake.played_order` now takes the
  order from the MO2 instance's `loadorder.txt` files: the profile in use
  first (`F3NV_MO2_PROFILE`, else MO2's selected one), then what each other
  profile adds, the one listing most of our plugins first (FNV and FO3 have
  their own profiles, and one bake covers both). Plugins no profile lists come
  last. Masters still come before what needs them. The bake prints the order.
- **Standalone mod output (`F3NV - LOD`):** writes a 0-record ESL-flagged
  `F3NV - LOD.esp` (mastering only `Fallout4.esm`, taking zero full-plugin
  slots and loading last), packs `F3NV - LOD - Main.ba2` (`Meshes/Terrain/*`)
  and `F3NV - LOD - Textures.ba2` (`Textures/Terrain/*`), keeps
  `LODSettings/*.lod` loose, drops packed loose meshes, and prunes stale
  worldspaces. On their next rebuild, game and DLC plugin builds automatically
  prune legacy per-plugin `Meshes/Terrain` and `LODSettings`
  (`build_finish.drop_legacy_lod`), while `pack_textures` drops their old
  `Textures/Terrain/FNV_*` entries.
- **Synthesized grids and water for new mod worlds:** when a worldspace ships
  no prebuilt `.nif` tiles, `terrain_land.synth_tiles` builds power-of-two
  aligned tiles up to `top <= 32` where land exists, and
  `terrain_land.cell_water` builds flat distant water quads from each cell's
  `XCLW.WaterHeight` (falling back to `WRLD DNAM.DefaultWaterHeight`), cut
  into 16 cell segments (`BSSubIndexTriShape`) at level 4 and `BSTriShape` at
  levels 8+.
- **Object LOD merged in load order:** every plugin build writes its placed
  object-LOD reference rows (for both owned and master worldspaces, plus
  `-<FID>` tombstones for disabled/non-LOD overrides of master references).
  `lod_bake.merge_object_rows` merges them in load order by canonical
  `(owner_plugin, object_id)` and runs `pipeline.object_lod.bake` with
  newest-first `master_dirs` and `extra_exports` for `lod_atlas`.
- **Wired into chain and GUI:** `tools/release/fo4_chain.py` runs `lod`
  after `others` into `F3NV - LOD`; `fo4_import/app/stages.py` exposes the
  `lod` stage targeting `F3NV FNV - LOD` / `F3NV FO3 - LOD`, and
  `fo4_import/app/mo2_setup.py` enables the LOD mod and `F3NV - LOD.esp` in
  MO2 when built.

### <a id="p6"></a>Phase 6 (S): plugin-less LOD replacers — built and played (FNV + FO3)

`terrain_lod.tiles` searches `(*overlays(), *asset_chain(export_dir))`
(first folder wins per filename) and `_texture_jobs` resolves fallback
diffuse and normal maps through `export_file`, so `F3NV_OVERLAYS` replacers
override fallback `.nif` tiles and LOD textures cleanly without a plugin.

### <a id="quality"></a>Quality presets, micro-normals and cliff skirts — built and played (FNV + FO3)

Built directly on top of `lod_bake` (zero plugin rebuilds required):

- **Quality presets (`terrain_land.PRESETS`, `--quality vanilla|high|ultra`):**
  wired through `lod_bake.py`, `tools/release/fo4_chain.py` (`--lod-quality`),
  `fo4_import/app/settings.py` (`lod_quality`) and `stages.py`:

| Preset | Budgets (L4/L8/L16/L32) | Diffuse (L4/L8/L16-32) | `_msn` (L4/L8/L16-32) | Micro-normal | Object atlas max / side |
|---|---|---|---|---|---|
| `vanilla` | 3,000 / 2,000 / 2,000 / 2,000 | 512 / 256 / 256 | 256 / 256 / 256 | off | 512 / 4,096 |
| `high` (default) | 6,000 / 4,000 / 3,000 / 3,000 | 1,024 / 512 / 512 | 1,024 / 512 / 512 | L4 `0.35` | 512 / 4,096 |
| `ultra` | 8,000 / 6,000 / 4,000 / 4,000 | 2,048 / 1,024 / 512 | 1,024 / 1,024 / 512 | L4 `0.45`, L8 `0.25` | 1,024 / 8,192 |

- **`LTEX` micro-normal blending (`terrain_land.tiled_normal`,
  `micro_normal_map`, `normal_map`):** blends each cell's tiled `LTEX` `_n.dds`
  tangent-space normal maps (DirectX `+R` east, `+G` south → world `+X` east,
  `-Y` north, verified against 8 FNV landscape textures) into the `VHGT`
  model-space `_msn` in the exact surface tangent frame (`E = normalize(nz, 0, -nx)`,
  `B = N × E`), resolved through `overlays()` so texture replacers also sharpen
  distant normal lighting.
- **Adaptive cliff skirts (`terrain_lod.adaptive_skirt`):** extends a LAND
  tile's skirt depth past `skirt_depth(level)` up to `MAX_SKIRT = 4096` only
  when a border side's cross-level midpoint chord deviation exceeds it. Keeps
  gentle slopes at vanilla depth and dropped `HonestHearts.esm`
  `NVDLC02ZionCanyon` (336 tiles, 92,160 samples) from 40 open cross-level
  edges (worst open 1,841 units) to **0** with zero extra triangles.
- **Object LOD atlas normals (`lod_atlas._normal_file`):** strips `_d.dds` →
  `_n.dds` so `_d`-suffixed object-LOD diffuses no longer receive flat dummy
  normals in the atlas, and accepts preset `tile_max` / `sides` (up to 8,192
  on `ultra`).
- **In game (FNV + FO3):** verified across `vanilla`, `high`, and `ultra`
  with monotonic horizon sharpness gains (+7–8% on `ultra`), `dLuma` within
  ±0.0–0.2, 0–1 FPS delta across presets, and +300–700 MB VRAM on `ultra`.

### <a id="tree-cards"></a>Tree cards drawn by the bake — built, not yet baked or played

[#281](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/281); why cards and not 3D models is in
[the plan](fo4_distant_detail_plan.md#trees). `pipeline/tree_cards.py` runs before LODGen and gives every
placed tree three crossed cards (0, 60 and 120 degrees) drawn from its **built FO4 model** and the source textures, so FNV, FO3, DLC and mod
trees all go through one path, SpeedTrees included. It replaces the shipped `_lod.nif` (FNV's Joshua trees and
conifers), Fallout 3's cards and the earlier drawn ones.

- **What counts as a tree:** the row's model lies in a `trees` folder. The Has Tree LOD flag will not do: FNV's red
  cedars and all of Zion's trees lack it, and a Strip monorail platform carries it.
- **Shrubs** are SpeedTree plants under 250 units (our `BSLeafAnimNode` root): 62,268 of 104,447 placed plants. They
  are drawn at the preset's levels (`PRESET_CARDS`): none on `vanilla`, level 4 on `high`, levels 4 and 8 on `ultra`.
- **One picture per plane,** so a lopsided tree is not mirrored, side by side in one texture of at most 256 x 128
  (`ultra` 512 x 256, shrubs 128 x 64). A 900-unit tree is about 137 pixels tall at 1080p where distant land starts.
  At 512 x 256 the Mojave's and Zion's atlases would grow from 2048 to 4096 (16 to 64 MB), so only `ultra` has it.
  Drawn at four samples a side per texel. Clear texels take the nearest drawn color.
- **Thin branches:** each picture, and each mip of every texture on the atlas (`lod_atlas.diffuse_dds`), keeps the
  share of its area that passes LODGen's alpha threshold of 128. Plain mips kept 59 to 78% of a bare tree's by the
  fifth and sixth.
- **Cut to the outline:** the picture's box with each corner cut by the line that removes the most, at most 8 corners
  a plane, 18 triangles a tree.
- <a id="tree-card-leaves"></a>**Unlit leaves count when the alpha test cuts them out.** The three European aspens'
  leaves are effect shader shapes (cutoff 50), the only ones among the 124 models. The first bake left them out and
  8,372 distant aspens were bare trunks. An unlit shape without the test (haze) is still left out.
- <a id="tree-card-width"></a>**Three cards, for the look from the diagonal.** Two cards seen from 45 degrees span only
  0.70 to 0.76 of a red cedar's width. In Deep Creek and aaGraveyard 99 to 100% of the trees stand at a multiple of 90
  degrees, so from the diagonal every one was at its narrowest together; in the Mojave it is 75%, the Capital Wasteland
  61%, Zion 19%. Share of the full plant's width, and difference from it, over twelve angles, by number placed:

  | Plants | Least width, two / three | Mean width | Difference |
  |---|---|---|---|
  | Red cedars (1,362) | 0.72 / 0.85 | 0.89 / 0.96 | 6.3 / 5.5% |
  | Aspens (324) | 0.70 / 0.85 | 0.89 / 0.97 | 4.0 / 3.5% |
  | All trees (42,179) | 0.69 / 0.85 | 0.91 / 0.97 | 5.0 / 4.8% |
  | Shrubs (62,268) | 0.75 / 0.88 | 0.89 / 0.95 | 4.5 / 3.0% |

  Shrubs gain the most, so they have three too. Some bare trees are up to 0.5 points further off with three (the
  commonest, `treewastelandevergreen03`, 3.3 to 3.8%): a third picture of thin branches adds too much, which [thinning](#tree-card-cover) takes out.
  **Known limit:** the least width is still about 0.85.
- <a id="tree-card-cover"></a>**Thinned where the cards cover too much** (`thinned`). Each card holds the whole tree's
  outline and the cards fill each other's gaps, so seen in game bare trees were solid dark clumps, Point Lookout's worst.
  The faintest texels of the three pictures are cleared, the same share in each, until the crossed cards cover at most
  1.05 (`MOST_COVER`) of the tree's own area, averaged over looks all the way round. No sorting into bare and leafy: a
  tree already under it is left as drawn, so all shrubs are, and leafy trees change little. By number placed, over six
  angles, `high`:

  | Trees | Area covered, before / now | Difference from the full tree | Least width |
  |---|---|---|---|
  | Bare (32,293) | 1.21 / 1.07 | 44.0 / 39.9% | 0.90 / 0.87 |
  | Swamp trees, two Joshua trees (5,514) | 1.19 / 1.05 | 39.9 / 41.0% | 0.90 / 0.87 |
  | Leafy (4,372) | 1.11 / 1.04 | 27.1 / 27.9% | 0.89 / 0.88 |
  | Shrubs (62,268) | 1.02 / 1.02 | 20.9 / 20.9% | 0.87 / 0.87 |

  Here the difference is a share of the tree's own area, not of the picture as in the other tables. 41,690 of 104,447
  placed plants change (81 of 95 different models), most leafy ones by a few texels. All the way round, the main bare
  trees go from 1.13 to 1.38 down to 1.01 to 1.08: `dlc04swamptree01` 1.28 to 1.01, `nvsassafrasdead01` 1.30 to 1.05,
  `treewastelandevergreen03` (the commonest, 8,089) 1.18 to 1.08.
  - **Two cards for bare trees** cover as little (1.02) but differ more (44.7%, against 38.5% for thinned ones at a
    limit of 1.0) and are narrower from the diagonal (0.79 against 0.83). A limit of 1.0 would thin the shrubs too.
  - **The smaller mips add nothing:** drawn as the game samples them, the cards cover the same share or less at each
    of the first four.
- **The three pictures share the sheet two had.** Most trees are limited by its height, so they lose no sharpness: a
  sheet half as wide again measured the same (4.80 against 4.81%). Up to half as much more of a sheet is filled.
- <a id="atlas-packing"></a>**The atlas fills its gaps** (`lod_atlas.pack`: each texture goes in the free space it leaves
  the least of; it was rows, which waste the space beside short textures). Packed in rows the Mojave's atlas would have
  gone from 2048 to 4096. Repacked from the last bakes' 62 atlas maps, 54 worlds keep their size, 6 small ones get
  smaller and 2 go from 512 to 1024, because three pictures no longer fit in 512.
- **Always lit and on the atlas,** which ends Fallout 3's unlit trees
  ([#285](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/285)) in the tiles.
- **Files:** meshes and materials are kept under the cache's `object_lod/cards`, laid out as a Data folder, and
  staged for LODGen like a master's; nothing extra ships. If the atlas cannot take a drawn picture, the bake ships it.
- **Still there:** the plugin builds go on writing the older cards (`spike/tree_billboard.py`, `TREE_CARDS`) into each
  static's `MNAM`, which only the bake reads. Remove them with the next plugin build after this has passed in game.

Measured 2026-12-25 on the last bake's reference lists, all 60 worlds (124 tree models, 104,447 placed), without a
bake. "Off" is the share of a 96-pixel picture where tree and sky differ from the full model, over six angles:

| Trees | Today | Cards, `high` |
|---|---|---|
| Joshua trees A to D | 16.7 to 19.8% (8 triangles) | 5 to 8% (12) |
| Red cedars | 12.2 to 13.2% (62 to 74) | 6.0 to 7.0% (12) |
| Zion's leafy trees | 9.8 to 14.3% (168 to 180) | 5.0 to 7.6% (12) |
| Every tree, by number placed | | 5.2% (`ultra` 5.1%) |

This table is with two cards and six angles; what the third changed is under [the width](#tree-card-width).

- A Zion tree with few leaves (`treezvf3`, 46 placed under three names) and two of Zion's rarer kinds are the only
  ones a little further off than the shipped model (8.8 against 6.9%, 7.3 against 6.6%).
- The cards cover about half the area of FNV's own red cedars, and a quarter of its Joshua trees'.
- LODGen on the busiest 16,384-unit square of two worlds, `high`, in scratch. "Shipped" is before any cards; the
  Capital Wasteland's had no distant shrubs:

| Triangles a tile | Shipped | Two cards | Three cards | Atlas, two / three |
|---|---|---|---|---|
| Deep Creek, levels 4 and 8 | 29,679 | 10,585 | 15,163 | 1024 / 1024 |
| Capital Wasteland, level 4 | 11,100 | 17,762 | 22,964 | 1024 / 1024 |
| Capital Wasteland, level 8 | | 11,090 | 12,956 | |

- Deep Creek's tiles go from four textures to the atlas alone, and the Capital Wasteland's unlit shapes are gone. Whole
  worlds on `high`: the Mojave and Zion stay at 2048, Deep Creek at 1024.
- Drawing takes 0.1 to 2.5 s a model, once.
- None of the 26 built plugins recorded any function this changes, so no plugin goes stale.

**Needs** a LOD bake. **Check in game:** Deep Creek (frame time too), Jacobstown, a Joshua tree flat, Megaton's hills and
Zion, from the ground and from above; whether one plane of a tree looks bright and the other dark.

### <a id="trees-and-toggles"></a>Tree LOD refinements and quest-changed landmarks (`ToggleRefID`) — built, not yet played

- **DLC authored tree cards (`spike/object_lod.py`):** added Point Lookout's
  13 `dlc04` tree models (`SWAMP_TREE_CARDS`, mapped to `treeswamplod.dds`
  from `dlc4pointlookout/trees/treetypes.lst`, 2,834 placed trees) and
  Operation: Anchorage's 2 tree models (`TREE_CARDS`, mapped to
  `treedeadlod.dds` from `dlc02glacier/trees/treetypes.lst`, 1,413 placed
  trees). Tree LOD sizing uses `max(size(rec), card_span)` so `OBND == 0`
  trees (`DLC04SwampTree02Canopy`, `NVWestJuniper01`) receive proper LOD
  levels.
- **Rendered tree billboards (`spike/tree_billboard.py`, `pipeline/lod_atlas.py`):**
  pure NumPy/PIL orthographic XZ rasterizer (256² BC3 with 9 mips, Z-buffer,
  alpha cutoff 128, 4-step RGB edge bleed, work-cached under `tree_billboard`)
  for tall (`>= 250` units) uncovered `Has Tree LOD` models under `trees\` or
  `landscape\trees\`. Covers all 25 uncovered FNV tree models (Jacobstown
  junipers/aspens, sassafras, birch, cypress, ficus) in 0.03–0.28 s each
  while skipping all 42 bushes/plants/non-tree meshes; `lod_atlas.fnv_texture`
  resolves generated billboards from `BILLBOARD_ROOT` into the object-LOD
  atlas.
- **Quest-changed landmarks (`spike/object_lod.py`, `pipeline/lod_bake.py`,
  `fo4_runtime/fo4_condition/lod_toggle.cpp`):**
  - `ObjectLod.add` keeps initially-disabled `REFR`s that carry an `XESP`
    enable parent (matching `wbLOD.pas`), so destroyed-state landmarks
    (Megaton ruins, Divide warhead rubble) enter the object-LOD list on next
    plugin rebuild.
  - `lod_bake` streams each plugin's `REFR.txt` once (`xesp_parents`), stamps
    deterministic synthetic `0x7Fxxxxxx` `ToggleRefID`s into LODGen's
    `EnableParent` column (col 17, distinct per `(plugin, id, opposite)`),
    and writes loose `LODSettings/F3NV_lod_toggles.json`. Verified offline:
    `LODGenx64` emits `NiIntegerExtraData("ToggleRefID", 0x7Fxxxxxx)` into
    baked `.bto` tiles.
  - `F3NV.dll` (`lod_toggle.cpp`) hooks both `Fallout4.exe` 1.11.240
    `ToggleRefID` lookup calls (`0x7C3339` live refresh and `0x7C3C70` `.bto`
    load → `0x311B80`), resolves each synthetic ID against the active load
    order (`ModInfo::GetFormID`, full ESM/ESP and light ESL), marks every
    parent with `0x100` (`LOD Respects Enable State`) on load and save-load
    so `Enable()`/`Disable()` refreshes loaded `.bto` tiles live, and returns
    a culled/shown dummy `TESForm` reflecting `(disabled ^ opposite)` for
    native `Opposite of Parent` support.

### <a id="shadow-maps"></a>Terrain shadow maps for Community Shaders — built, not yet played

An option of the LOD bake, **off by default**. It writes one height picture per
worldspace, which
[Community Shaders for Fallout 4](https://github.com/northaxosky/fallout4-community-shaders)
reads for its Terrain Shadows feature: hills then cast shadows at a low sun.
That mod ships maps only for the base game's worlds, and the player has to turn
the feature on. Without it our maps only take disk space.

- **Switch:** `lod_bake --terrain-shadows`, `fo4_chain --lod-terrain-shadows`,
  and in the app **Terrain shadow maps (for Community Shaders)** beside the LOD
  quality (`lod_terrain_shadows`). The stamp records it (`terrain shadows`); a
  stamp without the field had it off. As with the quality, nothing has to be
  marked stale: the chain's `lod` step always runs, and `build_plan` does not
  plan the LOD bake. The setting is left out of `settings.defaults()` and
  `check()`: all 26 built plugins on the test machine had recorded both as code
  their build ran, so a new key in either would have asked for 26 builds.
- **File:** `Textures/Terrain/HeightMaps/<World>.Terrain.HeightMap.<W>.<S>.<E>.<N>.<low>.<high>.dds`
  (`terrain_land.heightmap`). `<World>` is the FO4 worldspace's EditorID, `W S E
  N` the outermost cells with land, `low` and `high` the lowest and highest texel
  less 32,767.
- **Picture:** one 16-bit channel (`L16`), no mips, 32 texels a cell (a cell's
  33rd row and column are its neighbor's first), north at the top. A texel is
  height / 8 + 32,767. Cells without land take the world's default land height.
- **Loose on purpose.** The mod lists the folders right under `Textures/Terrain`
  on disk and never looks in archives, so `pack_textures` keeps the folder loose.
- **Old maps go.** The name holds the bounds and heights, so it changes with the
  land, and the mod warns and takes any one of two maps for the same world. A bake deletes a
  world's old map before it writes the new one, a full bake those of worlds it no
  longer bakes, and a bake with the switch off all of them.
- **No map** is written for a child world that uses its parent's land (the mod
  climbs to the parent and takes that map), for land that is all one height (the
  mod refuses a map whose `low` is not under its `high`), or past 512 cells a
  side (16,384 texels, Direct3D 11's limit).

The name rule, header and scale were read from the mod's v0.6.0 loader and map
script, and its loader is the same in those points in its code of 2026-12-19.

**Measured** (scratch runs on the real exports, one plugin each):

| World | Texels | File | Video memory by the mod's formula | Time |
|---|---|---|---|---|
| WastelandNV | 4,096 x 4,128 | 33.8 MB | 97 MiB | 0.5 s, 0.2 of it the picture |
| Capital Wasteland | 6,304 x 6,400 | 80.7 MB | 231 MiB | 1.2 s, 0.4 of it the picture |

- Read back at three points of each cell, both match the land exactly.
- The pictures are the right way up: Lake Mead is in the north-east with the
  Colorado running south from it, and the Potomac runs from the north-west to
  the south-east.
- The header equals that of the mod's own Diamond City map in every field but the
  sizes.

Not tried in game. Its log says how many maps it found, and it has a debug view
of the heights.

## <a id="checks"></a>How it is checked

- **Edge gaps, measured** (`python -m tools.lod.terrain_lod_edges
  <Meshes/Terrain/World folder> [--cells X0 Y0 X1 Y1] [--step 64]`): the
  height gap along every shared edge, same level and across levels. Target:
  0 between same-level tiles, and every cross-level gap under the coarser
  level's skirt. Met on all of WastelandNV ([Phase 2](#p2)).
- **Heights against the land:** each tile's surface against `VHGT` at every
  land point, beside FNV's tiles ([Phase 2](#p2); the scratch script is not
  a tool yet).
- **Tests:** `tests/test_fo4_terrain_land.py` (watertight tiles with only
  their fixed border points at every level, neighbours sharing edges,
  coarser edges a subset, cells disagreeing on an edge, holes, land
  missing, the normal map's layout) and `tests/test_fo4_terrain_lod.py`
  (a LAND tile's layout, UVs and skirts beside the FNV tile tests).
- **In game:** the rail line, The Fort and Freeside spots
  ([world look](fo4_plan_world_look.md#p2)); frame time and video memory at
  The Fort and on the Strip's edge, vanilla-size textures against ours.

## <a id="later"></a>Later, on the same code

None of these is built. The last three are measured and judged in
[the distant detail plan](fo4_distant_detail_plan.md).

- Emissive glow on distant landmarks at night: the Strip's is
  [built](fo4_pipeline.md#distant-lights), the rest is a
  [plan](fo4_distant_glow_plan.md).
- A tint from the grass in the level-4 diffuse, to soften the line where
  grass stops.
- 3D trees at level 4 in place of crossed cards.
- BC7 for the diffuse, normal map and object atlas, if banding shows. Our DDS
  encoder does not write BC7 yet.

## <a id="not"></a>Not in this plan

Dynamic LOD (needs runtime help) and runtime terrain like OpenMW's (needs the
renderer).
