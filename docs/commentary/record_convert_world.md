# tes5_import/record_types/world.py — CELL, WRLD and placed references

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/record_types/world.py`

CELL, WRLD, REFR and ACHR are the placement records: where a thing stands, what
owns it, and what it is linked to. Region decoration (REGN, LSCR, WATR) lives in
[landscape](record_convert_landscape.md).

## Contents

- [Fallout lock levels: 255 needs the key](#fallout-lock-levels)
- [WRLD land and water defaults](#wrld-land-and-water-defaults)

## <a id="fallout-lock-levels"></a>Fallout lock levels: 255 needs the key

**Code:** `map_lock_level` in `record_convert/base/constants.py`,
`requires_key_level` in `record_convert/record_types/world_falloutnv.py`.

TES4 marks a lock that needs its key with level 100, so `map_lock_level` turned
every 100 into Skyrim's Requires Key (255). FO3/FNV do what Skyrim does: 100 is
a pickable Very Hard lock and 255 needs the key. `FalloutNV.esm`'s exported
locks are 121 at 50, 103 at 255, 73 at 25, 58 at 75, 39 at 0 and 32 at 100, so
those 32 Very Hard locks converted as unpickable. The source's key level is now
a parameter: 100 for TES4, 255 for a Fallout source, whose 100 becomes a Master
lock.

## <a id="wrld-land-and-water-defaults"></a>WRLD land and water defaults

`DNAM` (Default Land Height, Default Water Height) and `NAM4` (LOD Water
Height) are the planes the engine draws for a cell that has **no LAND record
of its own**. Only FO3/FNV author them; TES4 WRLD has neither field —
measured over `export/Oblivion.esm/WRLD.txt`: **0 `DNAM` lines, 0 `NAM4`
lines** in 84 worldspaces.

Reading them unconditionally therefore gave every TES4 worldspace
`land=-2048, water=0`, because only the land read carried an explicit
fallback. That inverts the two planes: water ended up **2048 units above**
the fallback land, so every LAND-less cell rendered as open sea. It showed up
first in the small Imperial City worldspaces, where most of the grid has no
LAND — `ICImperialPalace` ships 47 LAND records over a footprint spanning
(-2,-2)..(8,17) — while Tamriel hid it by having real LAND nearly everywhere.

Vanilla always puts water at or below land: Skyrim's worldspaces run
`DefaultLandHeight` -27000..9399 against `DefaultWaterHeight`
-500000..9999999, and **no vanilla worldspace floats water above its land
plane** the way the converted output did.

`_world_water_and_planes()` writes both planes with
`_TES4_DEFAULT_PLANE_HEIGHT` (-2048) as the fallback for EACH, so an absent
field can never leave water above land, and writes this run together with the
water types.
**NAM2** honours the authored TES4 pointer — 14 of Oblivion.esm's 84
worldspaces point it at lava, and hardcoding `0x18` made every Oblivion realm
render as ordinary blue water regardless of its WATR. Worldspaces with no
authored water fall back to Skyrim.esm's DefaultWater (`0x18`, master index
0), as vanilla Tamriel does. **NAM3** stays on DefaultWater in all cases: it
is the water drawn on distant terrain LOD, which vanilla always renders as
ordinary water, and a null NAM3 makes the terrain-LOD water codepath deref a
null WATR pointer and CTD as soon as a `.btr` contains a WATER
`BSMultiBoundNode`.


## <a id="every-interior-gets-an-xcll"></a>Every interior CELL gets an XCLL

**Code:** `build_cell_xcll` in `tes5_import/record_types/world.py`

`build_cell_xcll` used to return `None` when the source authored no ambient
color, so the CELL shipped with no lighting block at all. **All 590 of
Skyrim.esm's interior cells carry an XCLL** — there is no vanilla precedent
for omitting it, and a converted cell without one does not render like a
vanilla cell.

**Exteriors are the opposite: 0 of Skyrim.esm's 16,978 exterior cells carry
an XCLL**, so an exterior that authored none still gets none. Writing the
fallback on every cell put it on all 5,333 Arktwend exteriors, which then
rendered extremely bright.

That bites hardest on a Morrowind quasi exterior
(Show Sky): those cells
carry no `AMBI`, so they reached the engine with no XCLL, and their water did
not appear even with Has Water and a valid height set.

The fallback is a real vanilla block rather than zeros — the most common XCLL
among Skyrim's own Show Sky interiors, shared verbatim by 61 of them: ambient
`1E1E28`, black directional and fog colors, fog near/far 0, fog power, scale
and fog max 1.0, the six directional-ambient colors it ships with, and
inherit flags `0x9F`. An earlier constant was a different block that only 2
vanilla cells use, with pale blue `B0DCF7` fog from 340 to 14,000 units; it
did not match this description. An authored source still overrides every field it
states; the block only fills in what TES3/TES4 never authored.
