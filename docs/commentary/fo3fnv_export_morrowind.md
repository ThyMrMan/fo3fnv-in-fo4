# Morrowind (TES3) export

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `fo3fnv_export/tes3_reader.py`, `tes4_export/export_morrowind.py`,
`tes4_export/morrowind_ids.py`, `tes4_export/morrowind_world.py`,
`tes4_export/morrowind_cell.py`, `tes4_export/morrowind_land.py`,
`tes4_export/record_types/morrowind.py`

Morrowind shares no container structure with TES4, so it gets a parallel reader
rather than the header-size probe FO3/FNV needed. The exporter's contract is
unchanged: emit the same KEY=VALUE vocabulary `record_convert` already consumes, so
no new record converters are required.

Format authority is the OpenMW source at `references/openmw/components/esm3/`.

## <a id="the-tes3-container"></a>The TES3 container

| | TES4 | TES3 |
|---|---|---|
| Record header | 20 bytes (24 for FO3/FNV) | **16** — type, dataSize, unused, flags |
| Subrecord header | 6 bytes, u16 size | **8 bytes, u32 size** |
| Grouping | nested GRUP tree | **none** — a flat record stream |
| Identity | 32-bit FormID | **case-insensitive string** in NAME |
| Deletion | header flag | **a DELE subrecord** |

`esmreader.cpp:332-393` is the spec. Walking `Morrowind.esm` with a 16-byte
stride reaches exact EOF at 48,295 records: INFO 23693, STAT 2788, NPC_ 2675,
CELL 2538, DIAL 2358, GMST 1449, LAND 1390, PGRD 1194.

Strings are cp1252 and NUL-*padded*, not NUL-terminated — decoding as UTF-8
destroys every accented character in the German and French releases.

## <a id="pathgrids"></a>Pathgrids become PGRD, then navmesh

**Code:** `tes4_export/morrowind_pathgrid.py`

TES3 and TES4 pathgrids hold the same graph in different encodings. Confirmed
against both `wbDefinitionsTES3.pas:1989` and OpenMW `esm3/loadpgrd.cpp`:

| | TES3 | TES4 |
|---|---|---|
| Point position | `PGRP` S32 x3 | `PGRP` float x3 |
| Edge target | `PGRC` U32 | `PGRR` S16 |
| Cell link | `NAME` (interior) / `DATA` grid | `ParentCELL` FormID |
| Inter-cell | *none* | `PGRI` |

`PGRC` is a flat run grouped by each point's connection count, exactly as
`PGRR` is. Edges are stored directed and often asymmetrically -- Morrowind
walks an edge from either end regardless -- so each pair is normalized to
`(lo, hi)` and re-expanded symmetrically.

### Leading with an edge-bearing point

`from_pgrd.py` probes **`Point[0].Edge[0]` alone** and falls back to
nearest-neighbour topology for the WHOLE record when it is missing -- which
splitting a cell causes whenever point 0's every edge became a crossing.
Each quadrant is rotated so a point keeping an in-cell edge leads, which cut
the fallback from 173 records to 71 over TR_Mainland; the remainder are
single-point cells where no in-cell edge can exist and the PGRI exits carry
the connectivity instead.

### Measured result

Nothing is needed on the import side: `record_convert/navmesh/from_pgrd.py`
already builds NAVM from PGRD and has no source-game branch, so these records
flow through the standard navmesh stage unchanged.

TR_Mainland.esm (Morroblivion mode), from 3,436 source pathgrids:

| | |
|---|---|
| PGRD records exported | 4,059 (2,929 interior, 1,130 exterior) |
| Points / edges | 110,405 / 133,102 undirected pairs |
| PGRI inter-cell entries | 3,730 |
| Duplicate FormIDs | 0 |
| NAVM generated | 4,059 cells, 0 errors |
| Edge links | 5,294 portals over 955 cells (85% of exteriors) |
| Door links (XNDP) | 9,421 |
| NAVI registered | 4,246 navmeshes |

## <a id="creatures"></a>Creatures: one NIF split into a creature folder

**Code:** `tes4_export/record_types/morrowind_actors.py` (`export_CREA`),
`asset_convert/havok/creature_split_morrowind.py`.

The creature pipeline converts "any folder holding a skeleton.nif plus .kf
animations" (`creature_pipeline.convert_creatures`), which is Oblivion's
layout. A Morrowind creature is ONE self-contained NIF: `r\Guar.NIF` holds the
`Bip01` skeleton, 17 skinned shapes, 50 `NiKeyframeController`s spanning a
single 27 s timeline and one `NiTextKeyExtraData` whose 58 keys cut that
timeline into animation groups (`Idle: Start` / `Loop Start` / `Loop Stop` /
`Stop`, `Attack1: Hit`, `SoundGen: Left`). 52 of the 105 creature meshes
instead pair an `x<name>.nif` model with an `x<name>.kf` (a
`NiSequenceStreamHelper` whose extra-data chain names each controller's node),
which the engine prefers when present.

The exporter points each CREA at the folder layout the pipeline scans --
`Model.MODL=r\<stem>\skeleton.nif`, `NIFZ[0]=<stem>.nif` -- and records the
source as `MorrowindModel`. The split runs at the head of `--creatures-only`:
it writes `skeleton.nif` (the tree without geometry, controllers or text
keys), `<stem>.nif` (the same tree with the skinned shapes and no controllers)
and one `.kf` per animation group, sampled at 30 fps over the group's range
and written through `kf_writer.write_skyrim_kf`, so `decode_kf`,
`classify_clips` and `read_animgroup` consume them exactly as Oblivion clips.
A group with a loop segment ships only that segment (Skyrim gaits loop whole
clips), everything else ships `Start`..`Stop`. Group names map onto the
Oblivion stems the clip tables claim (`WalkForward` -> `forward`, `RunForward`
-> `runforward`, `Hit1` -> `recoil`, `Knockdown` -> `stagger`, `Death1` ->
`death`, `SpellCast` -> `casttarget`); `SoundGen: Left/Right` become
`Enum: Left/Right` footfalls, `Attack: Hit` becomes `hit`, `Sound: X` is kept,
and the other `SoundGen` cues are covered by the CREA sound slots below.

Sound slots come from `SNDG` (per-creature sound generators), exported in the
TES4 `SoundType[i].Type/.Sound` vocabulary: LeftFoot/RightFoot keep their
slots, Moan -> Idle (4), Roar -> Attack (6), Scream -> Hit (7); the swim and
Land cues have no TES4 slot.

The split runs from `creature_pipeline._creature_folders`, before the folder
walk, and resolves the source model through the plugin's tree, its masters'
and the Morrowind install (vanilla assets); a folder whose
`skeleton.nif` postdates the model, its `x*.kf` and the splitter is kept. The
first in-game build shipped every creature INVISIBLE: the stage found no
folders (`creature_projects.json` held an empty map), so the importer wrote
ARMA paths no mesh backed. Split and converted, `pc_RedServKeeper_01` yields
a 9-bone body with `BSLightingShaderProperty` and its texture, a skeleton and
14 clips.

A Morrowind creature also parents RIGID shapes under bones, which the engine
draws in the bone's frame: `tr_troll_frost01` carries its head, bone helm,
three billboard eyes, hair, the log club (under `Bip01 R Hand`) and eight toe
claws that way. The pipeline knows only skinned and Prn-attached geometry and
shipped them as static shapes at the origin, so the body animated while those
parts floated. `_skin_rigid_parts` bakes each such shape's chain from its
nearest NAMED ancestor node into the vertices and gives it a one-bone identity
skin on that node, under the root, exactly the shape `rigid_skin_creature_parts`
gives an Oblivion Prn part; every skeleton NiNode is a bone
(`hkx_skeleton.collect_bones`), so the node need not be a `Bip01` bone.

Morrowind authors a creature's heading and height on `Bip01` itself: the
frost troll's root is yawed 90° at z 52.65 and its walk animates that node.
The pipeline plays the accum root as identity and keeps heading and height on
`Bip01 NonAccum` ([accum root identity](asset_convert_falloutnv.md#accum-root-identity)),
so the first build faced every creature 90° right and sank it into the
ground. `_insert_nonaccum` gives the split skeleton and body Oblivion's
layout: a `<root> NonAccum` child takes the root's transform, subtree and
skin bindings, the root becomes identity, and the root's animation track is
written under the NonAccum name, where `split_root_motion` extracts the
locomotion and keeps frame 0 (measured: NonAccum first sample (4.3, 28.1,
50.1) at 90°, forward motion 107.8 units).

### <a id="rig-root-is-the-file-root"></a>A rig authored with no scene node

**Code:** `find_skeleton_root` (`hkx_skeleton.py`), `prepare_creature_rig`
(`equipment_rig.py`).

Most rigs wrap the bones in a scene node, so the file root is a filename
(`udyrfrykte.NIF`) and the first NiNode child is `Bip01`. 9 of 151 Tamriel Data
creature skeletons instead make `Bip01` itself the file root: `tr_vermai`,
`tr_vermai_helmet`, `tr_velk`, `tr_nixmount`, `tr_nixrouge`, `tr_skylamp_01`
through `_03`, `tr_skeleton_arise01`. No Oblivion creature does (0 of 43).

Two passes assumed the scene node.

`find_skeleton_root` skipped the file root and returned `Bip01 Pelvis`, one bone
too deep, so `_insert_nonaccum` built the accum child under the pelvis and
`skeleton.hkx` had no `NPC Root [Root]` bone at all. It now returns the file root
when the root's own name is one `BONE_RENAMES` knows.

The second is the one that made the actor INVISIBLE, and it is an ALIASING bug,
not a naming rule. `_to_fade_node` wraps the NiNode root in a BSFadeNode, and
`_copy_root_frame` did `fade.name = root.name` -- a pyffi string object copied by
REFERENCE. Normally the old root is discarded and nothing notices. When the file
root IS a bone it survives as the fade node's child, so the two share one name
object and `prepare_creature_rig`'s `Bip01` -> `NPC Root [Root]` rename wrote
through to BOTH: the file ended up with two `NPC Root [Root]` nodes (measured: 9
of 278 converted creatures). The engine binds the actor through that name,
reaches the scene node instead of a bone in the animated skeleton, and nothing
renders -- collision, AI and sound all work.

The fix is `fade.name = bytes(root.name)`. Renaming the root by hand instead
leaves BOTH nodes named `Bip01` and no root bone at all -- the same invisible
actor by the opposite route.

## <a id="groundcover-as-grass"></a>Groundcover plugins become real grass

**Code:** `tes4_export/morrowind_grass.py`

Morrowind has no grass record. Groundcover mods place one static per clump
because the engine offers nothing else, so the Aesthesia set for Tamriel
Rebuilt ships 2,730,470 placed references across 2,125 cells (median 1,030 per
cell, max 4,097) driving just 65 distinct `Grass\*.nif` statics. Converting
those literally gives Skyrim millions of individually rendered STATs with no
instancing, no grass LOD and no wind.

Skyrim scatters grass procedurally per LANDSCAPE TEXTURE instead: a GRAS record
names the model, and each LTEX names the grasses growing on it. The conversion
inverts the placements into that model:

1. A static whose model path starts `Grass\` is groundcover. That prefix is
   authored by the mod, not inferred.
2. Every placement samples the land texture beneath its X/Y.
3. Counts accumulate per (texture, model), with the authored `XSCL` spread.
4. One GRAS per model, bound through `GNAM` on each texture it grew on.
5. The 2.73M references are dropped.

The result is statistical, not clump-for-clump: the same grasses appear on the
same land textures at the same coarseness, which is the most a procedural
scatter can preserve. Deliberately mowed patterns are the part that is lost,
because Skyrim has no way to express them.

### <a id="groundcover-density"></a>Density is solved per (texture, model) pairing, under the engine's grass cap

**The cap is 3 at the default ini, not 2.** The planter (SkyrimSE.exe
`0x26a2c0`, the only reader of `iMaxGrassTypesPerTexure`) walks the LTEX's
GNAM list with `cmp eax, edi; jg exit` before each entry, so it takes entries
while `taken <= cap`: the shipped default of 2 admits three, which is exactly
why vanilla's four 3-GNAM textures (LReachGrass01, LPineForest02,
LCoastOceanFloor01, LRiverBottom01) work on a stock install. Entries past
that are skipped outright; nothing renormalises the kept densities.
`MAX_GRASSES_PER_TEXTURE` is therefore 3, which keeps 70% of TR's clumps on
their own model before reattribution (2 kept 55%, 7 would keep 89%; the
author places a median 16 distinct models per texture).

**Skyrim plants a quad as 8x8 blocks of 256 units, not as one 2048 grid**
(SkyrimSE.exe 1.6.1170, disassembled). The block side is `2 x 128`
(`0x201318`: a static 1 shifted by 7, so two LAND vertex spacings). The
generator (`0x203810`) lays `min(floor(256/PositionRange),
floor(256/iMinGrassSize))` candidates per block side and keeps each when
`rand(0x7fff) < weight x 32768`, the weight bilinear over the block's 3x3
vertices. So a quad gets `64 x floor(256/PositionRange)^2` candidates: at the
old PositionRange 140 that is 64, where the export assumed
`floor(2048/140)^2 = 196`. Measured on the shipped records, the engine
planted 0.37x of the authored clumps for Sky_Main_Grass and 0.58x for
Aesthesia, against 0.92x for Oblivion and 0.91x for Morrowind_ob (both at
PositionRange 80, 3 per block). `POSITION_RANGE` is now 85: 3 per block side,
576 per quad. Exactly 256/3 truncates to 2 in the engine's float32 divide,
and `convert_GRAS` floors PositionRange at 80.

**The vertex weight is full Density wherever the texture shows at all, not
Density x blend.** The weight builder (`0x2a9f90`) gives each of the 9
vertices `Density x 0.01` when the texture's opacity there is above
`fTexturePctThreshold` (default 0.0), else 0; the BASE's opacity is
`1 - sum(alpha bytes)/255` (`0x2a5590`). So the area a texture is solved over
is the vertices it is visible on, each weighed by its share of the bilinear
blocks (1/4 interior, 1/8 edge, 1/16 corner; `_vertex_share`). The blend
share still decides which texture a clump stands on. With both corrections
the engine plants 0.99x (Sky_Main_Grass) and 0.96x (Aesthesia) of the
authored clumps; confirmed much denser in game.

**A pairing whose density rounds to 0 is dropped, not planted at 1.** The
old `max(1, ...)` floor planted 36 sparse pairings at 2-28x their authored
count. At 576 candidates a pairing needs about 3 clumps per quad to survive:
Sky_Main_Grass keeps 31 GRAS over 17 textures (from 50 over 19), Aesthesia
401 over 147 (from 497 over 173), with the totals above.

Vanilla fixes PositionRange at 29-55 and varies Density over 3-23, because each
of its 27 GRAS records carpets a texture on its own. A groundcover set does not
work that way: 65 models share one cell's ~1,030 clumps, so the median model
places only 85 per cell. Held at a vanilla PositionRange those all round to
Density 0-1 -- the first build emitted Density 1 for all 64 records, which
plants almost nothing.

The second build (one GRAS per model, density from clumps per CELL the model
appears in) was still "extremely sparse" in game, for two measured reasons:

- **The engine plants only the first `iMaxGrassTypesPerTexure` grasses a
  texture names (default 2; vanilla LTEX carry at most 3).** The bindings
  named up to 20 models per texture (median 6), so on the heaviest textures
  the engine planted 25-55 clumps per quad of an authored 190-210.
- **A cell is not the texture's area.** Dividing a model's clumps by the
  cells it appears in undercounts where the texture covers a fraction of
  each cell; the LAND quads whose dominant texture it is are the planter's
  own unit. Across all 180 textures the records implied a median 79 per quad
  (26 after the cap) against an authored 50.

So `bindings()` keeps the two commonest models per texture and hands them the
texture's whole clump count in proportion, and every kept pairing gets ITS
OWN GRAS (356 records for 180 textures; FormID keyed on the static id plus
the LTEX FormID, both authored), so each texture carries the density its
author gave it rather than a mean over the model's textures. PositionRange is
fixed (above) and Density follows the authored count. The floor of 80 is
`convert_GRAS`'s Oblivion-parity rule (`PositionRange = max(80)`, Density x
80/PositionRange), which is not count-preserving, so the exporter never goes
below it.

**HeightRange is the authored spread relative to the mean.** The planter
scales an instance by `1 + HeightRange x rand(-1..1)`, so the old `max - min`
of the authored scales (up to 1.49) drew scales from below zero to 2.5x, in
game "overly large and small grass". `height_range` now returns
`sqrt(3) x std / mean`, capped at 0.9: 0.15-0.30 for Sky_Main_Grass, about
0.47 for Aesthesia. The authored MEAN scale (1.31 for Sky_Main_Grass, 0.76
for Aesthesia) is still not carried: a GRAS record has no base scale.

The rest of DATA comes from the vanilla census (27 records in
`references/Skyrim.esm/GRAS.txt`, DATA stored as hex): MaxSlope 45 (vanilla
34-50; 90 grows grass up cliff faces), ColorRange 0.2, WavePeriod 120, and
**Flags 6** -- Uniform Scaling + Fit to Slope, which all 27 set (bit meanings
from `wbDefinitionsTES5.pas:7763`). HeightRange is the one field the source
supplies: the authored `XSCL` spread, 0.49-0.99 here.

## <a id="surface-materials"></a>Surface materials

**Code:** `tes4_export/record_types/morrowind_materials.py`

Morrowind records no material anywhere, so footsteps and impacts had nothing
to read and every Morrowind surface converted as stone.

This was confirmed against OpenMW rather than assumed:

- TES3 LTEX accepts only `NAME`, `INTV`, `DATA` and its loader's `default:`
  case is `esm.fail("Unknown subrecord")`
  (`references/openmw/components/esm3/loadltex.cpp:36`) — a material field
  could not exist without breaking vanilla loading.
- LAND carries normals, heights, world-map colours, vertex colours and texture
  indices; the "material palette" comment at `loadland.hpp:48` means the LTEX
  index table.
- `bulletnifloader.cpp` assigns no material to any shape, and `grep -i
  material` over `apps/openmw/mwphysics/` returns nothing.
- Both NIF candidates are version-gated above Morrowind: `mMaterialHash` needs
  >= 10.0.1.0 **and** Bethesda-version > FO3 (`nif/data.cpp:116`), and
  `NiGeometry::MaterialData` early-returns below 10.0.1.0 (`nif/node.cpp:236`).
  `NiMaterialProperty` holds only ambient/diffuse/specular/emissive/gloss/alpha
  (`nif/property.cpp:505`).
- Morrowind's own footsteps come from swim state plus the armor SKILL of the
  equipped boots — 12 sound ids, ground never consulted
  (`apps/openmw/mwclass/npc.cpp:71,1161`).

So there is **no faithful port available**; a material assignment here is new
authored intent, not a reproduction of engine behaviour.
