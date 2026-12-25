# Distant landmarks that glow at night
Status: PLAN

For [#280](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/280). What New
Vegas itself lights from afar is built
([distant lights](fo4_pipeline.md#distant-lights)). This page holds what was
measured about the rest, and the two steps left to decide. Measured
2026-12-24.

## <a id="premise"></a>The full models mostly do not glow

The issue asks for the glow of the full model a distant model stands for. Of
the 1,234 models with a distant version (150,359 references, both games and
their DLC), 17 have a glow map or neon of their own, on 246 references:

| Model | References |
|---|---|
| Old World Blues crystals 01 to 05 | 142 |
| `nvwestsideliquorstore02`, `nvwestsideliquorstore` | 71, 2 |
| Point Lookout shacks (5 models) | 24 |
| `atomicwranglersign` | 3 |
| `heliospowerplant`, `newvegassign`, `nvsignmickandralphs`, `nv_prospectorsaloon` | 1 each |

None of the landmarks the issue names is among them. The casinos, Hoover
Dam, Megaton and Rivet City are dark models; their light is separate
objects (neon, window sheets, beams) and real lights placed on them.

- **The Strip:** New Vegas places distant copies of those lights. They are
  built.
- **FO3 has no such copies.** `RCAirCarrierTowerGlow` (Rivet City) and
  `FXGlowSimpleFillSkyline` (Megaton) are ordinary objects that vanish past
  the loaded cells, and none of FO3's or New Vegas's distant models has a
  glow map. So Megaton, Rivet City and Hoover Dam are dark from afar in the
  old games too.

## <a id="engine"></a>What Fallout 4 can draw

- **A glow map in a `.bto` works in the shader, though vanilla never ships
  one** (802 `.bto`, 1,560 shapes, all shader type 0). The engine takes a
  tile's shape through its own shader property, and
  `BSLightingShaderProperty::GetRenderPasses` sets the glow technique from
  the glow map flag (flags 2, 0x40) whether or not the shape is distant.
  Read from the disassembly, not seen in game.
- **The shape must not carry LOD Objects** (flags 2, 0x4): with it, the clip
  volume the engine uses for some scenes asks for a glow and clip shader that
  `shaders011.fxp` does not hold.
- **LODGen keeps it.** A one-mesh test run wrote a glow shape (shader type 2,
  glow slot, emissive color and multiple) into the tiles as its own shape,
  beside the plain one, with the LOD Objects flag already off.
- **It cannot follow the hour.** A tile's shape has no script or animation:
  it glows all day, only less visibly in daylight.

## <a id="a"></a>Step A: glow maps for the 17 models

- For each distant model whose full model glows, make a glow map in the
  distant mesh's own UV layout by projecting the full model's glow (diffuse ×
  glow map × emission) onto it. The crystals share the full model's layout
  and need no projection.
- Write the shape as type 2 with the map in its slot, kept out of the atlas.
- **Cost:** one more shape and draw per tile that holds such a model, and one
  small texture per distant diffuse.
- **For:** a generic rule, for both games, DLC and mods.
- **Against:** 142 of the 246 references are crystals in Old World Blues, 71
  one liquor store wall, and no named landmark changes. The projection is the
  larger part of the work.

## <a id="b"></a>Step B: light the landmarks the old games left dark

Megaton, Rivet City and Hoover Dam would need their separate lights shown
past the loaded cells, as Is Full LOD references or as rows of the distant
bake. This adds a look neither game had, so it is a choice, not a fix.

- **No authored mark says which.** The [distant light
  rule](fo4_pipeline.md#distant-lights)'s mesh test alone, on outdoor
  objects 1,024 units or larger that are not region imposters, takes 517
  references (70 bases) in New Vegas and 810 (53 bases) in FO3. Most are not
  light: dust storms, swamp gas, vultures, lake fish, force fields and
  black window fills. A rule would need a list of names, which this project
  does not allow, or a new test for brightness and shape.
- **Is Full LOD references** follow the hour and quests, but each is drawn
  from anywhere in the worldspace. **Rows in the bake** cost less and can do
  neither.

## <a id="near-signs"></a>Found on the way

Six lights on the Strip itself are left out of the build as imposters,
because the region `TheStripLights` lists them: `TheTopsSignLights`,
`Vault21SignLights`, `Lucky38SignGlow`, `TopsCasinoLights`,
`GomorrahLightsAlwaysOn` and `UltraLuxeGlows`. They are near objects, lit
through the day or with solid tubes, so the night gate does not suit them.
They need the region gate without the hour.
