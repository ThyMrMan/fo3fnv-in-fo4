# Distant detail: trees, atlas, grass tint, terrain shadows (plan 2026-12-24)

Plan for [#281](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/281), split
from [#114](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/114). Nothing here
is built; status lives in [ROADMAP.md](ROADMAP.md). It follows
[the terrain LOD plan](fo4_terrain_lod_plan.md).

**Measured** means read from vanilla, from the finished bake of 2026-12-24 or
from scratch runs on it. **Guess** marks the rest. Nothing here was tried in
game.

## <a id="verdicts"></a>Verdicts

| Piece | Verdict | Deciding numbers |
|---|---|---|
| [1. 3D trees at level 4](#trees) | **Not as asked. Build better cards instead** | On nine of twelve trees tried, every leafy one among them, a 4-triangle card with a picture per plane is closer to the real tree than a 52 to 133 triangle model. Cards also cut Deep Creek's distant trees from about 500,000 triangles to 51,000 |
| [2. BC7 atlas](#bc7) | **Not now. Swap the encoder instead** | Our own BC3 encoder gains 1.6 to 14.7 dB over the one the atlas uses, at the same size. BC7 adds only 0.1 to 1.9 dB more |
| [3. Grass tint](#grass) | **Not worth it** | Grass ends at least 1,192 units before distant land starts, so the tint would add a second edge. It would move the color by 5 to 9 of 255 on most grassy land |
| [4. Terrain shadow heightmaps](#shadows) | **Worth it, small** | The Fallout 4 port exists and has the feature. A map takes 0.15 s to make; WastelandNV's is 33.8 MB on disk |

No piece adds or changes a record, so **no FormID moves**. All of it can be
done in the [LOD bake](fo4_pipeline.md#lod-bake), with no plugin build.

## <a id="trees"></a>1. Distant trees

### <a id="trees-vanilla"></a>How vanilla does it (measured)

Fallout4.esm has 54 tree statics with distant models. Vanilla does use real
3D trees near the player:

| Level | Statics with a model | Triangles, median (range) |
|---|---|---|
| 4 | 54 | 51.5 (9 to 302) |
| 8 | 47 | 6 (2 to 133) |
| 16 and 32 | 18, green pre-war trees only | 4 |

- A tree is two shapes, trunk and branches, each on a shared LOD material
  (`MapleTrunksLOD`, `MapleBranchesLOD`, `PreWarTreeTrunksLOD`). The models are
  made by hand for this, and most are bare trunks with a few branch cards.
- In the tiles everything is on the atlas, with the lit shader. A quarter of
  the Commonwealth's tiles (117) hold no effect-shader shape.
- The heaviest level 4 tile of that sample has 35,912 triangles, the heaviest
  level 8 tile 111,520.

### <a id="trees-ours"></a>What ours are (measured)

| World | Trees and shrubs | Of them shrubs | Most in one level 4 tile |
|---|---|---|---|
| WastelandNV | 24,855 | 18,362 (74%) | 568 |
| Capital Wasteland | 66,354 | 38,669 (58%) | 870 |
| Point Lookout | 6,197 | 3,656 (59%) | 1,079 |
| Deep Creek (Bounties III) | 13,459 | 0 | 794 (31,390 triangles) |

- Fallout 3's cards have 4 triangles, New Vegas' Joshua trees 8 (one kind 40),
  its conifers 62 to 74. The conifers are the shipped `_lod.nif`.
- Full models have 878 to 4,018 triangles.
- Every tree is in both level 4 and level 8 with the same mesh. Fallout 4
  draws one or the other, so this costs disk, not frame time.
- Shrubs are 165 to 175 units tall: about 27 pixels at 1080p where distant
  land starts, 7 at 30,000 units.
- **Fallout 3's cards are unlit.** They use the effect shader and are off the
  atlas. That is a fault of its own,
  [#285](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/285).

### <a id="trees-cost"></a>What drives the cost

Three test shots fell from 38 to 29, 41 to 31 and 25 to 21 fps: 8.2, 7.9 and
7.6 ms a frame (measured in play). The load behind such shots, worked out from
the bake's list at 1920 x 1080 (field of view 75, trees within 90,000 units):

| View | Triangles sent | Tree cards' area, share of the screen |
|---|---|---|
| Deep Creek, three test shots | 497,000 to 509,000 | 190 to 218% |
| Graveyard test shot | 22,000 | 33% |
| Jacobstown, own camera | 91,000 | 69% |
| Capital Wasteland's densest tiles, own camera | 109,000 | 33% |

Area counts every layer and ignores what hides what, so it is an upper bound.

- **Overdraw is the likely main cost (guess).** Each pixel of a card is
  textured and tested, even where the tree is see-through. Only 13 to 41% of a
  card's area is solid.
- **Conifers' triangles come second (guess).** They are 480,000 of Deep Creek's
  500,000, many smaller than a pixel far away.
- **Draw calls are not it.** Tiles average 1.6 to 4.3 shapes at level 4, vanilla's
  1.9.
- **The white cards ([#257](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/257))
  are 50 to 60 of Deep Creek's 190 to 218 points.** The fix leaves that area as
  it is and makes about a third of it solid. It saves shading, not testing, and
  far trees stop hiding behind solid cards. So expect a small gain; re-measure
  after it lands.

### <a id="trees-3d"></a>3D against cards (measured)

Twelve trees were drawn beside their full models and compared at 96 and 32
pixels tall; eleven are listed, the twelfth (aspen 03) goes like aspen 01. "Off" is the share of the picture where tree and
background differ, at 96 pixels, over six angles; lower is better.

| Tree | Today | Two pictures (4 tris) | Three pictures (6 tris) | Pruned 3D (triangles) |
|---|---|---|---|---|
| Sassafras | 7.6% | 6.7% | 5.5% | 12.2% (85) |
| Aspen 01 | 3.1% | 2.4% | 1.6% | 6.2% (133) |
| Western juniper | 12.8% | 9.7% | 7.6% | 15.5% (82) |
| Red cedar 01 | 7.5% (shipped, 62) | 4.6% | 3.9% | 11.2% (108) |
| Red cedar 02 | 8.7% (shipped, 62) | 5.4% | 4.5% | 11.9% (125) |
| Point Lookout swamp tree | 10.5% | 5.6% | 5.5% | 7.6% (52) |
| FO3 hardwood | 11.3% | 6.1% | 6.0% | 7.0% (84) |
| FO3 evergreen 03 | 3.0% | 2.1% | 2.0% | 2.7% (96) |
| Joshua tree B | 15.7% (shipped, 8) | 6.7% | 5.3% | 5.0% (95) |
| Dead tree 02 | 4.7% | 2.8% | 2.2% | 2.0% (40) |
| Dead tree 03 | 2.9% | 1.3% | 0.9% | 1.1% (39) |

- **The reducer we have (`lod_far_gen`) does not fit leaves.** Its guards keep
  every loose leaf card, so aspen stops at 959 triangles, red cedar at 626 and
  juniper at 741, and the trunk goes instead: aspen and Joshua tree lose
  theirs in the pictures.
- **The pruner tried** keeps an even spread of leaf cards, enlarges them to
  hold the total leaf area and reduces the trunk by itself. In the pictures it
  leaves a few big tufts on bare branches. At about 200 triangles leafy trees
  are still worse than a card.
- **Bare trees** match a card in numbers, but in the pictures the 3D ones lose
  every branch and the top of the trunk. Cards keep both.
- **Joshua trees** are the only near tie. The shipped picture is about 32
  texels wide and looks like blocks; any of the new ones is a clear gain.
- Bark textures repeat 4 to 15 times along the trunk, past the atlas limit of
  1.5, so 3D trunks would also need a baked bark tile or extra draws.
- **Budget.** At 100 triangles each, Capital Wasteland's densest tile would hold
  up to 87,000 triangles if all its plants were 3D, 2.4 times the heaviest
  sampled vanilla one. Deep Creek's would hold 79,000.

### <a id="trees-options"></a>Cheaper choices (worked out, same views)

| Choice | Deep Creek NE | Jacobstown | Capital Wasteland |
|---|---|---|---|
| Today | 502k tris, 190% | 91k, 69% | 109k, 33% |
| No shrubs | same | 79k, 69% | 43k, 24% |
| ... and two pictures for every tree | **51k, 172%** | **10k, 63%** | **43k, 23%** |
| ... and each cut to its outline, about 12 tris a tree | **153k, 107%** | **30k, 39%** | **130k, 14%** |
| Three pictures instead | 76k, 261% | 15k, 94% | 65k, 33% |
| 3D of 100 tris under 30,000 units, two pictures past it | 486k | 67k | 152k |

Cutting to the outline takes the picture's convex outline, 51 to 69% of its
rectangle on the trees measured (62% used here). Trees past 30,000 units are
64 to 84% of the triangles in the three Deep Creek views and 77 to 126 of the
190 to 218 points of area, so a nearer cut-off would help; that is the
player's own `fBlockLevel1Distance` setting (25,000 on Low, 60,000 on High,
90,000 on Ultra).

### <a id="trees-do"></a>What to build

The bake makes the tree cards itself, from each placed tree's full model.

| Preset | Trees | Shrubs |
|---|---|---|
| Vanilla | two pictures, cut to outline | none |
| High | two pictures, cut to outline | level 4 only |
| Ultra | two pictures, cut to outline; three only if the test shows room | levels 4 and 8, as now |

Steps, each tested alone:

1. **Encoder swap** ([piece 2](#bc7)).
2. **A picture per plane** (`spike/tree_billboard.py`). `render` takes a yaw and
   crops to the tree; today's card shows the same front picture on both planes,
   which mirrors a lopsided tree. Test: the error table above, as a unit test on
   one made-up lopsided tree.
3. **Keep thin branches in the smaller mips.** Plain mips leave
   `treedeadlod.dds` 78% of its solid texels at the fifth and 59% at the sixth,
   and evergreen 03's own picture 70% at the fifth. Scale alpha per mip until the
   solid share matches the top one. Test: the share per mip. Do it on the
   atlas, per tile, since the atlas makes its own mips.
4. **Outline cards** (`spike/object_lod.py`, `_card_data`): up to 8 corners per
   plane. Test: every solid texel lies inside.
5. **The bake swaps them in** (`pipeline/lod_bake.py`, `_world_object_rows`,
   before LODGen): for a row whose model is a tree, write the card through
   `card_nif`, `cached_files` and `write_files` into the bake's folder and name
   it in the row's LOD columns. Name the file by its picture's hash, so Fallout
   3 and New Vegas never share one. Always use the lit template, which fixes
   #285 for baked tiles. Trees need a rule for "tree": the source record's Has
   Tree LOD flag or TREE type, which the rows do not carry, so read it from the
   export by the row's base.
6. **Presets and shrub levels** (`spike/terrain_land.py`, `LodPreset`): shrubs
   are TREE records under `TREE_MIN_HEIGHT` (250 units), not a name list.
7. **Delete what this replaces:** the authored card tables and the plugin-side
   cards in `spike/object_lod.py`, once the bake has passed in game.

**Cost.** A picture takes under 0.3 s to draw (measured in
[the billboards' work](fo4_terrain_lod_plan.md#trees-and-toggles)) and is
work-cached. WastelandNV has 38 plant kinds. At 128 x 256, two pictures each add
about 2.5 million texels to a 4.2 million texel atlas that is 44% full, so it
should stay at 2048 or just pass it (worked out, not packed). Passing it means
4096: 64 MB in place of 16 for its three maps with mips.

**Builds:** a LOD bake. Nothing else, unless step 7 is done, which changes
statics' distant model names and so needs plugin builds; it can wait for the
next one.

**Risks**
- Cards are flat from above. The test shots are taken high up; judge from the
  ground too.
- Flat cards light one plane bright and one dark. If it shows, point the
  corners' normals outward from the trunk.
- The shipped conifer models are the source game's own look. Ours is closer to
  the full tree, but it is a change of art.
- The gain in fps is a guess until played. If outline cards do not move it, the
  cost is somewhere else.

**How it is checked.** Three bakes of Deep Creek and Jacobstown on the test
laptop, same cameras: today's with #257 fixed, two pictures, two pictures cut
to outline. The first pair tells triangles apart, the second overdraw.

## <a id="bc7"></a>2. The object atlas

**Would BC7 work? Very likely.**
- LODGen is only given the atlas map (path, sizes, places), never the image, so
  the format does not matter to it (read from `pipeline/object_lod.py`).
- The engine reads BC7: vanilla ships one such texture,
  `Interface/LoadingMenuBG.dds`. No vanilla atlas or world texture uses it;
  their atlases are BC1 or BC3 (all measured).
- Our archive writer already passes a DX10 header's format through.
  `dds_header` cannot write one yet.

**Memory.** BC7 and BC3 are both 1 byte a texel. Our atlases are BC3 with two
BC5 maps: 16 MB for a 2048 atlas set with mips. BC7 changes nothing; BC1 would
halve the diffuse but has no soft alpha.

**Gain, on the real atlases** (error on solid texels against the source texture;
higher dB is better; one thread, top level):

| Atlas | Today's encoder | Our own BC3 (`dds_encode`) | BC7, best setting |
|---|---|---|---|
| WastelandNV, 2048 | 46.1 dB, 0.8 s | 48.6 dB, 0.4 s | 50.0 dB, 0.9 s |
| Capital Wasteland, 1024 | 48.2 dB, 0.2 s | 49.8 dB, 0.1 s | 49.9 dB, 0.2 s |
| Point Lookout, 2048 | **34.5 dB**, 0.8 s | **49.2 dB**, 0.3 s | 51.1 dB, 0.5 s |

- The atlas still goes through `image_transcode.encode_dds`, an older encoder
  than the terrain's. On Point Lookout's boardwalk it falls to 24.6 dB.
- BC7 gains little because the source textures are themselves BC1, BC2 or BC3.
  It even does worse on some tiles (Joshua tree picture: 35.8 dB; its BC3
  worst tile is 42.2).
- On freshly drawn tree pictures BC7 is 0.6 to 6.7 dB better than BC3 (29 to 36
  dB). That is leaf noise at a size where nobody can see it (guess).

**Do this instead** (`pipeline/lod_atlas.py`, `compose`): encode the diffuse with
`dds_encode.encode(..., BC3)`. One line, one test that a tile's error stays
under a limit, and a check that the cached atlas is made again. All presets; a LOD bake; saves time; no risk found. Its mips use
a box filter in place of Lanczos, slightly softer.

**If BC7 is wanted later** (upscaled textures,
[#282](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/282), would be fresh
images and gain more):
[bc7enc](https://github.com/richgel999/bc7enc_rdo/blob/master/LICENSE) is one
C++ file, MIT or public domain at the user's choice. It built here with MSVC
beside our BC1 encoder's setup, so users would get a small DLL and install
nothing. Its faster sibling `bc7e.ispc` is Apache 2.0 and needs the ISPC
compiler; avoid it.

## <a id="grass"></a>3. Grass tint on distant land

**The method would be simple.** Each `LTEX` lists its `GRAS`; the compositor
(`terrain_land.diffuse_map`) already has every texture's share per cell. Blend
each grassy texture's palette tile toward its grass picture's mean color by
the share of ground the grass covers.

**Why not:**
- **The edge is not there (measured from the game's settings).** Grass starts to
  fade at 7,000 units on Ultra, 4,000 on High. Distant land starts at the edge
  of the loaded cells, 8,192 to 12,288 units away. Between them lies loaded
  ground with no grass and no tint. A tinted distance would add a second edge
  where the color now matches.
- **It is little land.** 4% of WastelandNV's painted land and 14% of the Capital
  Wasteland's has a texture that grows grass.
- **It is a small change.** Seen at 10 degrees, full tint moves the mean color
  by 5 to 9 of 255 on most of it. Exceptions: `LDirtPebblesCanyon01Grass` 20,
  `LWaterMossNV01Grass` 39 (0.2% of New Vegas' land).
- Grass color in game is not settled either
  ([color drift](fo4_pipeline.md#color-drift)), so a tint from the source
  picture could miss it.

**What would move the edge** is the player's `fGrassStartFadeDistance`; past
8,192 it would reach distant land, at a cost in fps nobody has measured here.
Drop this piece.

## <a id="shadows"></a>4. Terrain shadow heightmaps

**The feature exists for Fallout 4 (checked 2026-12-24).**
[Community Shaders for Fallout 4](https://github.com/northaxosky/fallout4-community-shaders)
v0.6.0 (2026-12-02, beta, GPL-3.0 with exceptions) runs on 1.11.240, our
version. Its Terrain Shadows feature ships maps for the base game and DLC
worlds only, and is off until the player enables it. Without a map, a world has
no such shadows.

**The file,** read from its
[loader](https://github.com/northaxosky/fallout4-community-shaders/blob/v0.6.0/features/TerrainShadows/src/TerrainShadows.cpp)
and [map script](https://github.com/northaxosky/fallout4-community-shaders/blob/v0.6.0/scripts/generate_terrain_heightmaps.py):

- `Textures/Terrain/<any folder>/<World>.Terrain.HeightMap.<W>.<S>.<E>.<N>.<low>.<high>.dds`,
  **loose**: it lists folders on disk and never looks in archives.
- One 16-bit channel (`L16`), 32 texels a cell, north at the top, no mips.
  Value = height / 8 + 32,767; cells without land take the world's default land
  height. `W S E N` are cell bounds, both ends included; `low` and `high` the
  lowest and highest value less 32,767.
- `<World>` is the worldspace's editor ID, `FNV_WastelandNV` for ours. A child
  world that uses its parent's land takes the parent's map.

**Steps**
1. `heightmap(heights, default)` in `spike/terrain_land.py`, from the
   `cell_heights` the bake already has: name and bytes. Test: a made-up two-cell
   world, read back.
2. `pipeline/lod_bake.py` writes it per world, removes a world's old map and
   those of pruned worlds, and keeps it out of `pack_textures` and
   `drop_packed`.
3. The switch in `app/settings.py`, `app/stages.py` and
   `tools/release/fo4_chain.py`.
4. In game with Community Shaders: its log says how many maps it found and it
   has a debug view of the heights. Look at Goodsprings and Zion at a low sun.

The format is a fact we can write from our own code; do not copy theirs.

**Cost (measured in scratch, from our LAND reader):**

| World | Size | File | Video memory by its formula | Time |
|---|---|---|---|---|
| WastelandNV | 4096 x 4128 | 33.8 MB | 97 MiB | 0.15 s |
| Zion Canyon | 2048 x 2048 | 8.4 MB | 24 MiB | 0.04 s |

Times leave out reading the land, which the bake does anyway. All 62 baked
worlds come to about 199 MB (worked out from their sizes). Memory is used only by players
with the feature on, for the world they are in.

**Preset:** none; its own switch. **Build:** a LOD bake. **Risks:** the port is
beta and may change the name rule; its frame cost is not measured. Shadows on
the far side of hills will be darker than the source games drew them.

## <a id="order"></a>Order

1. Encoder swap (piece 2): smallest, no risk.
2. #257 in game, then the laptop's frame times again.
3. Tree cards (piece 1, steps 2 to 6) and the three-bake check.
4. Heightmaps (piece 4), any time.

## <a id="decisions"></a>Decisions for the user

1. **Cards in place of 3D trees?** Recommended: yes. If 3D is wanted for its own
   sake, Joshua trees at about 95 triangles, `ultra` only, are the one case the
   numbers allow. Three pictures on Ultra: decide after the test; they cost half
   as much area again.
2. **Replace New Vegas' own distant conifers with drawn cards?** Recommended:
   yes, all presets. They hold nearly all of Deep Creek's tree triangles.
3. **Shrubs in the distance:** recommended none on Vanilla, level 4 only on
   High, as now on Ultra.
4. **Terrain shadow maps:** recommended as a switch, off by default, since they
   add up to 199 MB of loose files that only that mod reads.
5. **Drop BC7 and the grass tint?** Recommended: yes. Look at BC7 again with #282.
