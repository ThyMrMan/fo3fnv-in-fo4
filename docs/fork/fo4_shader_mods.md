# Working with Community Shaders and ray tracing mods

Decided on 2026-12-25 ([#114](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/114)):
we don't make our own surface depth, contact shadows, bounce light or soft skin.
Shader mods do that. Our part is to give them files they read correctly.

- **The game must look right with no shader mod installed.**
- **Nothing that only one mod can use,** unless it is harmless without it.
- Community Shaders' True PBR textures wait: they are on a branch, and its
  ground support is not finished.

## <a id="mods"></a>The mods

| Mod | Version read | State |
|---|---|---|
| [Community Shaders for Fallout 4](https://github.com/northaxosky/fallout4-community-shaders) | 6256fbc, 2026-12-19 | Beta. Runs on 1.11.240. Nearly every feature is off by default |
| [CreationEngineRaytracing](https://github.com/Gistix/CreationEngineRaytracing) | 6ce046f, 2026-12-25 | Early test release, v0.0.1: path tracing and ray traced bounce light |
| [Fallout4-RT](https://github.com/theSchizz92/Fallout4-RT) (f4rhi) | ff64f59, 2026-12-26 | 1.0, source only. **Cannot run our games**: it is a rebuilt 1.10.163 exe ([check](#f4rhi)) |
| [Fallout 4 RTX](https://github.com/Kim2091/Fallout-4-RTX) (Kim2091) | 58244ef, 2026-12-28 | Alpha 1.4.0, free: full path tracing through RTX Remix. Runs on 1.11.240, reads version 8 archives, and hooks no function `F3NV.dll` hooks. Read, not run. Works without Community Shaders, ENB or ReShade only. Our fake bounce lights need a mark it looks for ([#564](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/564)) |

Both readable mods are GPL-3.0. We read what they expect and copy no code. They
change often, so check a row below again before building on it.

## <a id="check"></a>What was checked

The finished builds of 2026-12-25 (every F3NV mod and the distant land), against
the two mods' source and vanilla Fallout 4. **Neither mod was run.** This says
what their code would do with our files, not what was seen.

| What the mods read | Ours | Result |
|---|---|---|
| Metal, from the shine map's blue (ray tracing) | Every `_s` map is BC5, which has no blue; [those with heights](#height) hold 0 there | Fine: nothing turns to metal |
| Depth, from the shine map's alpha (Extended Materials) | BC5 has no alpha | Fine: stays flat. [Depth added since](#height), not built yet |
| Smoothness, from the shine map's green | Median 0.32; vanilla's is 0.30 | Fine |
| **Smoothness where shine is off** (ray tracing) | **1.0, with no shine map** | **[Was wrong](#polished)**: 0.36 since #309, not built yet |
| Glow, over the whole surface unless there is a glow map (ray tracing) | All 579 glowing materials have a glow map. Strength up to 2.7; vanilla goes up to 10 | Fine |
| Glow color left in a mesh | Black in all 87,248 lit shapes outside faces, and in distant objects | Fine |
| Solid unlit panels, which give off light (ray tracing) | 855 shapes in 507 meshes: screens, window panes, painted skies | [As the old games drew them](#panels) |
| Skin, hair and eyes, by shader type | People use Fallout 4's own materials; 65,557 shapes in the face files carry the same types as vanilla's | Fine |
| Which skin is human, by race keyword (soft skin) | Creatures keep their own meshes with ordinary materials | Fine: they get no soft skin |
| Ground layers: ray tracing reads 4 | At most 4 in every plugin checked. Vanilla goes over 4 in 8,657 quarters | Fine |
| Meshes that share a ground texture (Terrain Variation) | 70 materials on 45 textures: rocks, rubble and dirt. No road sets | Fine |
| Lights with no radius, no brightness or a negative flag | 1 with no radius in each base game, 1 with no brightness (Dead Money), none negative (7 plugins) | Fine |
| Terrain shadow maps | Built, 61 worlds | Fine; not seen in game |

## <a id="polished"></a>Surfaces with shine off read as polished

[#306](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/306). Fixed in #309
([surfaces without shine are matte](fo4_pipeline.md#matte)): they now get
smoothness 0.36. Not built or played yet. This is what was wrong: where the old
normal map has no shine mask, we turned shine off, left the shine map out and
left smoothness at 1.0. The ray tracing mod never looks at the "shine off"
switch:

1. The engine puts its white default texture in the empty slot (1.11.240, RVA
   `0x21D3C60`, which swaps the normal-map default for white).
2. The mod reads that white as full shine and no metal.
3. Roughness is 1 - smoothness x green, so 0.

| Plugin | Materials | Placed objects with one |
|---|---|---|
| FalloutNV | 963 of 3,954 | 73,325 of 278,322 (26%) |
| Fallout3 | 335 of 2,064 | 161,076 of 531,573 (30%) |
| HonestHearts | 93 of 183 | 3,416 of 8,245 (41%) |
| DeadMoney | 86 of 254 | 6,803 of 16,371 (42%) |
| OldWorldBlues | 141 of 396 | 3,052 of 7,983 (38%) |
| PointLookout | 91 of 257 | 8,137 of 26,852 (30%) |
| Zeta | 15 of 115 | 7,905 of 24,229 (33%) |
| Fallout4 (vanilla) | 247 of 6,616 | 26,557 of 1,130,018 (2%) |

The most placed are dead shrubs, trees and road pieces. 408 distant-object
shapes have it too. A mesh counts if any of its shapes does.

Not confirmed: Community Shaders' Vanilla PBR gives every surface a small
minimum reflection (0.02), so it may show the same thing; that depends on what
the game writes for a surface with shine off. Sixteen ground textures also have
no shine map, and what the engine gives ground then was not checked.

## <a id="panels"></a>Solid panels that give off light

The old games drew screens, lit windows, painted skies behind windows and Zeta's
floor grates without lighting. We keep them unlit, and the ray tracing mod turns
an unlit solid surface into a light source at the brightness of its texture.
Vanilla Fallout 4's own meshes do the same.

Of 317 of our mesh and texture pairs from the two base games, 284 were compared
with the original mesh and every original has an unlit shape. The other 33 were
split out or renamed by the converter and were not compared.

Worth a look once a ray tracing mod can be tried:

- Painted skies behind windows (`wastelandfakesky01`: 362 placed in Fallout3, 93
  in FalloutNV), which may light a room at night.
- The aspen leaves of `nv_euroaspen01` (324 placed), unlit in New Vegas too.

Blended glow (neon signs, Zeta's light strips) is skipped by the ray tracing mod,
as is vanilla's, so it lights nothing by itself.

## <a id="height"></a>Height maps in the shine map

[#317](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/317). **Not built, and
nobody has run the shader mod on it.** Code: `nif/height.py` (which height map
goes with which texture), `base/bc7.py` (the encoder), `spike/statics.py`
(`stage_spec`), `pipeline/overlay.py` (`--height-maps`, texture packs).

**What Extended Materials reads** (its source at 6256fbc, 2026-12-19):

- The alpha of the shine map, 0 low to 1 high, 0.5 at the surface. The view is
  shifted by (height - 0.5) x 0.05 of a texture repeat.
- Only when the shine map's format stores alpha: BC2, BC3, BC7, RGBA8 or BGRA8.
  Vanilla's BC5 is never taken, so it stays flat. No material flag is read.
- Only with a full mip chain, and not when the smallest mip's alpha is 1.
- Not on distant objects, decals and alpha-tested overlay shapes.
- On ground, each layer's own shine map; a layer in BC1 or BC5 counts as flat.
  The height also decides which layer shows where two blend.

**The old games' height maps** (`x_p.dds` beside `x_n.dds`) hold the same thing.
Their parallax shader (package 019, `PAR2000.pso`, the same in both games) reads
red and shifts the view by 0.04 x height - 0.02: same direction, same middle, a
little shallower. So the values are copied as they are.

**What we write:**

| Surface | Map | Material |
|---|---|---|
| Normal map with a shine mask | Its own `x_s` map, same name, BC7: red and green as before, blue 0, height in alpha | Unchanged |
| Normal map without one | A new `x_p_s.dds`, BC3: 255, 255, 0 and the height | Names it, with shine still off and [matte](#polished) |
| Ground texture | Its `x_s_g30` map, BC7 | - |
| No height map, or a flat one | BC5, byte for byte as before | Unchanged |

- 255, 255 is what the engine's white default gives a surface with no shine map,
  so naming the new map changes nothing without a mod. Vanilla does it too: 196
  of its 467 materials with shine off name a shine map.
- The mesh file does not name the new map: the distant-object atlas would take
  it for shine. Meshes come out byte-identical.
- A height map of another size is resized to the shine map's.
- The rule is the file name, not the mesh's parallax flag. A shape without the
  flag that shares the texture gets depth too (counts below).
- Reflecting surfaces whose shine map is made from an environment mask get none.

**Is the format safe for the game itself?** No vanilla `_s` map is BC3 or BC7,
so that is argued, not copied. Vanilla ships `_s` maps in two formats, 5,768 BC5
and 90 BC1, so the shader does not depend on one, and most of the BC1 ones have
blue at 255, so blue is not read. Vanilla draws 15,027 BC3 textures, and one BC7
one from its archives (`interface/loadingmenubg.dds`).

**Why BC7.** Against the uncompressed shine map, largest level, all height-mapped
textures; errors are of 255:

| Glossiness | BC5 red (today) | BC3 red | BC7 red | BC7 green, most | BC7 height |
|---|---|---|---|---|---|
| 10 | 0.42 (most 9) | 2.12 (20) | 0.55 (15) | 0 | 2.86 |
| 40 | 0.19 | 1.48 (9) | 0.43 (5) | 1 | 1.96 |
| 50 | 0.15 | 1.37 (8) | 0.40 (5) | 1 | 1.77 |
| 100 | 0.07 | 1.13 | 0.41 (4) | 1 | 1.30 |

Blue is 0 everywhere. BC7 is the same size as BC5. The encoder is our own, in
numpy: 0.7 to 0.9 s for a 512 map, 3 s for a 1024 one, cached. The height maps
are DXT1, whose red has steps of 8, so the height error is below their own.

**Which textures change:** a trial over every placed mesh that uses a height map,
and all ground:

| | Shine maps made BC7 | New maps | Materials |
|---|---|---|---|
| FalloutNV | 18 | 7 | 8 |
| Fallout3 | 13 | 4 | 5 |

**Placed objects.** "With parallax" are drawn with it in the old game too;
"plain" share the texture but had no parallax flag; "borrowed" use another
texture's height map and are not covered. Objects on list-made bases are not
counted.

| Plugin | With parallax | Plain | Borrowed |
|---|---|---|---|
| FalloutNV | 4,357 | 1,764 | 70 |
| Fallout3 | 11,411 | 2,229 | 47 |
| DeadMoney | 6 | 2 | 0 |
| HonestHearts | 800 | 638 | 0 |
| OldWorldBlues | 270 | 178 | 0 |
| LonesomeRoad | 840 | 157 | 7 |
| Anchorage | 207 | 1 | 0 |
| ThePitt | 247 | 7 | 0 |
| BrokenSteel | 279 | 166 | 0 |
| PointLookout | 30 | 16 | 0 |
| Zeta | 0 | 14 | 0 |

- Mostly rubble piles, suburban rubble and cave walls.
- Two height maps are only ever used without the flag: `moonscape01` (Fallout3)
  and `rephq04` (FalloutNV), one placed object each.
- FalloutNV's `architecture/urban/rubblepile05_p` has no texture of its own name,
  so only shapes that borrow it could use it.
- Three pairs borrow: `rockcanyonrubble01`, `rockcanyonrubbledirt01` and
  `rubblebrick`, with the height map of a rubble pile or `suburbanrubble01`.
- The old games never drew ground with parallax. With the mod, rubble ground now
  gets depth like the rubble lying on it.

**Texture packs.** A pack's `x_p.dds` is used the same way, for any texture the
game ships, whether or not the game had a height map. Each pack is read over the
game alone, so a normal map from one pack and a height map from another are not
put together.

### <a id="height-patch"></a>For a game that is already built

`--height-maps` makes a small mod of only the changed shine maps and materials,
with no meshes and no records but an empty ESL. It loads after the game:

    py -3.14 -m fo4_import.pipeline.overlay --height-maps --out "<mods>/F3NV FNV - Height Maps"
        --name "F3NV FNV - Height Maps" --built "<mods>/<New Vegas>/FalloutNV.esm" "<mods>/<DLC>/<DLC>.esm"

One run per game, with that game's DLC. Remove the mod after the games are
rebuilt, since they then hold the same files. A texture pack mod made earlier
must load after it (its shine maps go with its own normal maps), or be made
again with `--height-maps` added.

## <a id="f4rhi"></a>Fallout4-RT, the rebuilt exe

Not a mod: a new `Fallout4.exe` 1.10.163 built from the decompiled source, with
a Direct3D 12 renderer (`f4rhi.dll`), ray traced sun and lamp shadows, one bounce
of light and DLSS. The player builds it. Read, not run.

**Why our games can't run on it today:**

| What | Why |
|---|---|
| All 83 of our archives | They are BA2 version 8. The 1.10.163 exe skips any version above 1 (`f4_decomp`, `f4blk_141b60000_f_f4.cpp`, `hdr.uiVersion <= 1`), so no mesh, texture or sound loads |
| `F3NV.dll` | Loads on 1.11.240 only |
| F4SE and address-based plugins | The project assumes they don't work with a rebuilt exe (its `CHANGES.md` 6.4), so a second build of our DLL would not be enough |

The archives could be written as version 1. The other two are not ours to fix:
its renderer is a DLL called from edited game code, so it would have to come to
the current exe, or a script extender to the rebuilt one.

**What it would make of our files, if it ran:**

| What it reads | Ours | Result |
|---|---|---|
| Shine: the game's own gloss and strength, no metal channel | As vanilla | Fine. It never reads the shine map's blue or alpha |
| Surfaces with shine off | Smoothness 0.36 since [#309](#polished) | Fine |
| Glow: the material's color and glow map | All glowing materials have a glow map | Fine |
| Solid unlit panels (painted skies, screens) | [855 shapes](#panels) | Fine: only lit materials give off light |
| Faces, hair, skin | Fallout 4's own materials | Fine: the game's hair and skin shading is kept |
| Lamps against "fill" lights with no lamp near; fills are cut to half | See below | Close to vanilla |
| Outdoor distance fog, cut to 12% and dimmed to 60% | Our weathers carry the old games' fog | **Changes the look**: the far land shows through. Two sliders put it back |
| Waves on all outdoor water, 36 units high, one heading | Lakes, rivers and ponds alike | **Changes the look**: the river rules are for the Commonwealth only. One switch |

**The lights.** Its rules (`rt_lightclass.h`) run over every lit interior light
of the built plugins. A light is a lamp when it has a model, flickers, casts a
shadow or has a glowing shape near; the rest are fills. Glow inside precombined
meshes and moving lights are not modeled.

| | Lights | Fills | Fills, by brightness and reach | Middle room | Rooms with only fills |
|---|---|---|---|---|---|
| FalloutNV | 7,300 | 72% | 68% | 75% | 26% |
| Fallout3 | 11,622 | 75% | 67% | 75% | 18% |
| Fallout4 (vanilla) | 37,457 | 67% | 58% | 64% | 17% |

So our rooms would darken a little more than vanilla's. Of our Key lights, 51%
(FalloutNV) and 46% (Fallout3) count as fills: those past the six a cell gives a
shadow. It reads a list of FormIDs that overrides the rules
(`f4rhi_lightclass.txt`), so the light names of FO3 and FNV could settle it.

## <a id="order"></a>What to build, in order

1. **Fix the polished surfaces** ([done in #309](#polished), not built).
2. **Depth from texture packs** ([done](#height), not built).
3. **The old games' own height maps** (`_p.dds`; [done](#height), not built): 21
   in FalloutNV, 17 in Fallout3, 1 in PointLookout.
4. **Lamps and glowing fixtures with no light**
   ([an optional plugin](fo4_look.md#fixture-lights), not played). This helps
   without any mod too.

In 2 and 3 the shine map's blue has to stay 0, or ray tracing reads metal.
