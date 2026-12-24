# Navmesh contracts read out of the pathfinder

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

What Skyrim's pathfinder actually does with a written NVNM, read from the
`bspathfinding` library. The addresses are **CreationKit.exe** (Steam, not
DRM-packed), which compiles the same library as the game and keeps its assert
paths (`e:\_skyrimhd\code\gamesln\bspathfinding\*.cpp`) and log strings. The
game build lays the same code out differently, so these functions were not
byte-matched in SkyrimSE 1.6.1170; treat them as the library's behavior, confirmed
by data where noted.

`tools/navmesh/engine_check.py` applies these rules to a built ESM.

## The lookup grid

The NVNM tail carries a `divisor × divisor` grid over the mesh bbox: cell
width/height = span / divisor, lists stored **row-major** (`row × divisor +
col`, row = Y). Vanilla lists a triangle in **every cell it truly overlaps**:
over 300 Skyrim.esm navmeshes (91,574 triangles) the exact triangle/rectangle
overlap rule reproduces 91,109 lists exactly; the rest differ only by cells a
triangle touches along an edge. Vanilla grids hold ~1.5–2 entries per triangle
(949 for 554, 1,254 for 784).

`record_convert/navmesh/lookup_grid.py` builds it the same way. The writer used to
list each triangle once, in the cell holding its centroid, so a point on a
triangle whose centroid lay in a neighbouring grid cell was not found by step 2
and fell to the nearest-center guess of step 3: 494 of 1,742 triangles in
Nehrim's SchattenrufMinePart01, 333 of 6,968 surface samples mislocated. With
the overlap rule, the rebuilt Nehrim.esm (2,942 navmeshes) and Oblivion.esm
(8,238) have no grid misses, at 1.48 and 1.50 entries per triangle. Over 300
vanilla navmeshes the builder reproduces 91,112 of 91,574 triangles' cell sets;
the remaining vanilla-only entries lie up to 173 units from cells the triangle
does not touch, which is harmless to the lookup. The module is excluded from the
navmesh cache tag: it packs, it never shapes cached geometry.
