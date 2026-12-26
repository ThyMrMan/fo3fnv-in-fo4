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
| Kim2091's Fallout 4 path tracing | not readable | Early access for supporters. What it needs is not known |

Both readable mods are GPL-3.0. We read what they expect and copy no code. They
change often, so check a row below again before building on it.

## <a id="check"></a>What was checked

The finished builds of 2026-12-25 (every F3NV mod and the distant land), against
the two mods' source and vanilla Fallout 4. **Neither mod was run.** This says
what their code would do with our files, not what was seen.

| What the mods read | Ours | Result |
|---|---|---|
| Metal, from the shine map's blue (ray tracing) | Every `_s` map is BC5, which has no blue | Fine: nothing turns to metal |
| Depth, from the shine map's alpha (Extended Materials) | BC5 has no alpha | Fine: stays flat. Depth has to be added ([order](#order)) |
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

## <a id="order"></a>What to build, in order

1. **Fix the polished surfaces** ([done in #309](#polished), not built).
2. **Depth from texture packs.** The converter drops their height maps. Put them
   in the shine map's alpha, as BC3 or BC7.
3. **The old games' own height maps** (`_p.dds`), dropped today: 21 in FalloutNV,
   17 in Fallout3, 1 in PointLookout.
4. **Lamps and glowing fixtures with no light**
   ([an optional plugin](fo4_look.md#fixture-lights), not played). This helps
   without any mod too.

In 2 and 3 the shine map's blue has to stay 0, or ray tracing reads metal.
