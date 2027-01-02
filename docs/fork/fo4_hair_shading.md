# Hair shading and flow maps

**Code:** `face/hair_strands.py` (finer strands), `app/preview/render.py` (the same shading in the
[face viewer](fo4_face_viewer.md)). Issues #1096, #1102.

## Contents

- [The game's formula](#formula)
- [What vanilla's materials say](#materials)
- [In a finished head](#heads)
- [Flow maps of our own: tried, not used](#flow)
- [Finer strands](#strands)
- [Strips: a trial](#strips)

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
with the light 25 degrees to the side. None was better with a map
than without. Fallout 4's own Cait, Piper and Desdemona have soft shine there. Maps
make sense again only on hair of [strips](#strips) (#1104).

The code is in the history of #1099 (`face/hair_flow.py`).

## <a id="strands"></a>Finer strands

Code: `face/hair_strands.py`. FNV paints a whole head of hair on 512 texels;
Fallout 4's textures are mostly 1024 and hold a few strands each. Ours are drawn 4
times larger each way, to 2048 (a mod's own 1024 twice, a 2048 not at all). The
hairline's texture is half that. No model and nobody else's texture is used (the
[upscaler](fo4_texture_upscale_plan.md#trial) stays closed).

1. Its strands are [calmed](#calm) to Fallout 4's contrast.
2. The painting is enlarged, and evened out along its strands, whose
   lines are read from its light and dark. The steps of its texels and DXT blocks go.
3. It is sharpened across the strands.
4. Strands 1 to 3 texels wide are drawn on along the lines, as dark to light as
   the painting is there. They fray its alpha where that has an edge.
5. The result is put back to the painting: evened out, it has the calmed painting's
   greys and alpha. So the color, the look from afar and the hair's outline stay.

- **Where no line shows** it is only enlarged, with a fine grain. So is all of
  `HairBase` and `HairAfricanAmericanBase`, whose median line length is 0.12 and
  0.14 (the next is curly hair at 0.56). Strands there looked like worms.
- **A slow fade is no contrast.** Strands frayed the half-clear scalp of
  `HairRaider01` into wood grain until only edges counted.
- **A hard edge is not hair.** Contrast past the 90th percentile of the texture's
  counts as that, or a hair tie (`HairDrLi`) has echoes beside it.

Checked on Fallout 4's own hair, shrunk 4 times and drawn again. Detail by its size
in texels, as a share of the real texture's:

| | 0.5 to 1 | 1 to 2 | 2 to 4 | 4 to 8 |
|---|---|---|---|---|
| `hairshort01`, enlarged only | 0.13 | 0.45 | 0.85 | 0.96 |
| `hairshort01`, ours | 0.63 | 0.86 | 1.10 | 1.03 |
| `hairlong01`, enlarged only | 0.12 | 0.43 | 0.87 | 0.98 |
| `hairlong01`, ours | 0.62 | 0.89 | 1.18 | 1.07 |

### <a id="calm"></a>Calmer strands

How much greys vary, as a share of their mean, is split in two: shades wider than
1/40 of the texture, and the strands within them.

| | Strands | Shades |
|---|---|---|
| Fallout 4's (`hairshort01`, `hairlong01`, `hairlong01_d`, two beards) | 0.13 to 0.20 | 0.05 to 0.20 |
| FNV's 26 hairs and 4 beards, painted | 0.09 to 0.39 | 0.00 to 0.71 |
| Ours | 0.09 to 0.19 | 0.00 to 0.69 |

Strands that vary more than 0.15 are scaled down to it before the finer ones are
drawn, which add about 0.02. That changes 17 of the 26 hairs (`HairMessy01`, from
0.39, the most) and all 4 beards. FO3's textures measure the same.

- **Shades stay.** Scaling all contrast made `DA` (Butch's) look like felt; its
  depth is in the shades.
- **Calmer is further from FNV.** Hair painted with a slick shine, as `DA` is, has
  less of it. It shows in light hair, hardly in black.
- A texture already 2048 wide isn't drawn again, so isn't calmed.

In all 30 the mean grey stays within 0.9 of 255 and the share of texels over the
alpha test within 0.002.

**Cost:** about 3.5 s to draw one, once per texture and kept between builds and
plugins. A diffuse is 5.3 MB instead of 0.3 and a hairline 1.3, before the archive
packs them.

Not seen in game yet.

## <a id="strips"></a>Strips: a trial

Not in the converter. Fallout 4's hair is 80 to 276 overlapping strips, FNV's is a
few sheets. The trial laid strips over two FNV hairs along their strands, with
Fallout 4's own strand texture, in FNV's color, and kept FNV's sheets under them.

| | FNV's triangles | Strips | Their triangles | Result |
|---|---|---|---|---|
| `HairMessy01` | 1,670 | 340 | 7,012 | Good: separate locks, and the sheets' square edges are mostly covered |
| `HairBun` | 1,882 | 273 | 5,916 | The knot and loose ends gain; the pulled-back scalp doesn't |

`hairshort01` has 5,766 triangles. Each took about 5 s to lay.

- **The root end comes from the head, not a [flow map](#flow).** One lock of
  `HairMessy01`'s texture hangs on the mesh both ways up, so one map can't be right
  for both. Finding the point the strands run from, and having neighbors agree,
  set `HairMessy01` right. It is wrong for the bun's scalp, whose roots are at the
  hairline.
- **Contrast matters as much as strips.** Fallout 4's strands vary little in grey
  (spread 22 on a mean of 151); `HairMessy01` has 50 on 96 and `HairBun` 40 on 106.
  Strips drawn with FNV's contrast looked like noise. With Fallout 4's they looked
  like hair, and FNV's own sheets looked better too, without any strips: see
  [calmer strands](#calm).
- **Hair flat on the scalp is better left alone.** Strips there showed as short
  patches, so the bun has them only where hair is 1.5 units off the head. A few
  still landed beside the temple.
- **Left to solve before shipping:** strips that are a part of the hair's mesh or a
  second one, their skin weights and hat cut, the character creator's shapes, and a
  material that names the player's own strand texture.
