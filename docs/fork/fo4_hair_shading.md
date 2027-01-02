# Hair shading and flow maps

**Code:** `app/preview/render.py` (the same shading in the
[face viewer](fo4_face_viewer.md)). Issue #1096.

## Contents

- [The game's formula](#formula)
- [What vanilla's materials say](#materials)
- [In a finished head](#heads)
- [Flow maps of our own: tried, not used](#flow)

## <a id="formula"></a>The game's formula

Read from `Fallout4 - Shaders.ba2` (one file, `Shaders011.fxp`, 3,939 compiled
programs that `D3DDisassemble` turns into readable instructions) and, for the
names, the decompiled `Renderer::SetPerFrameConstants`.

- 21 surface programs draw hair. All sample the flow map (`t3`), turn it into
  a direction by the vertex's tangent frame, as they do the normal map, and
  store it where other surfaces store their shine, marked as material 1. **None
  samples the specular map**, so a hair with a flow map ignores its `_s`.
- Every light program has a branch for material 1. With `T` the flow, `L` the
  way to the light and `V` the way to the eye:

```
a(shift)     = -(T.L) cos(shift) - sqrt(1 - (T.L)^2) sin(shift)
near(shift)  = max(0, a (T.V) + sqrt(1 - a^2) sqrt(1 - (T.V)^2))
color light  = min(shadow, saturate(1.2 near(-0.4)^160 + N.L))
white light  = 0.02 near(0.36)^125
```

The numbers are the defaults in `Fallout4.exe` of the `:HairLighting` settings
`fHairPrimSpecScale`, `Pow`, `Shift` (white) and `fHairSecSpecScale`, `Pow`,
`Shift` (times the hair's color). They are constant registers 28 and 29 of the
per-frame buffer. Light programs that take no shine have the color light alone.

- The palette is read at (the diffuse's green, the color's row less
  `1 - vertex red`), so a darker vertex color moves a strand to another row.
- The light is added as `surface color x color light + white light`, nothing
  between. So near-black hair shows the white one as pale streaks.

The viewer uses this formula in linear light, at the strength of its one light.

## <a id="materials"></a>What vanilla's materials say

- **Cut locks** (`hairshort_lgrad_1bit`, `hairlong_lgrad_1bit`,
  `wig_lgrad_1bit`): `hair` and `glowmap` on, `aniso_lighting` off, the flow map
  in the `glow` slot.
- **Everything blended** (`*_8bit`, the hairlines and shaved hair) and the curly
  hair (`haircurly1_1bit`): no flow map, `aniso_lighting` on.
- The hair meshes' own shaders carry neither switch: flags1 `0x80400213`, flags2
  `0x30`, shader type 0. The game takes them from the material.
- The flow maps are 2048, BC1 and not sRGB. Red is along U and green along V, as
  in a normal map, and blue is out of the surface (0.02 to 0.03 on average).
- **They point from a strand's tip to its root.** `HairLong01_f` is nearly one
  direction all over, straight up the texture (green averages -1.00).
  `HairShort01_f` turns (green averages -0.49, spread 0.51).

## <a id="heads"></a>In a finished head

A FaceGen head names no material file, so it carries the switches itself. In 120
of Fallout 4's own heads every `HairLong01_f` and `HairShort01_f` lock (82) has
shader type 2, flags1 `0x80440213`, flags2 `0xF0` and the flow map in texture
slot 2.

## <a id="flow"></a>Flow maps of our own: tried, not used

Converted hair has no flow map. It keeps its normal and specular maps and FNV's
soft shine. Maps were made from the strands painted in FNV's textures, and their
root end from the meshes. On vanilla's own hair they were right (the line off by
4.2 to 5.8 degrees in the middle, 86 to 98% within 20), and on FNV's the shine
still was flat gray patches, blocks and outlines.

- **The cause is FNV's meshes, not the maps.** The white light is a band about 12
  degrees wide, with nothing of the surface's own normal in it. Fallout 4's hair is
  80 to 276 overlapping strips, each turned a little differently, so the band falls
  apart into strands. FNV's is a few smooth sheets, where it is one line, or a
  whole flat sheet at once.
- **No better map helps.** One with the line of the strands, one with nothing but
  the meshes' smooth way to the root, and none with any lean out of the surface all
  had the outlines (`HairBun`, `HairPompadour`, `HairDrLi`).
- **Strands that each lean their own way** (spread 0.3, 0.5 and 0.8, against
  vanilla's 0.08) break the patches up. What is left is gray streaks all over the
  hair, like graying, and sparkle from afar, where a texel holds many strands.
- **Hair of many cards is no exception:** `HairMessy01` had the cards' square ends
  in the shine, `HairWasteF` patches.

Seen in the face viewer on seven styles (`HairBun`, `HairPompadour`, `HairDA`,
`HairDrLi`, `FemaleB`, `HairWasteF`, `HairMessy01`), from the front, side and back
with the light 25 degrees to the side. None was better
with a map than without. Fallout 4's own Cait, Piper and Desdemona have soft shine
there. Maps make sense again only on hair of strips (#1104).

The code is in the history of #1099 (`face/hair_flow.py`).
