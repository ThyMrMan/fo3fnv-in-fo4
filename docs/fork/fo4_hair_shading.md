# Hair shading and flow maps

**Code:** `face/hair_flow.py` (our flow maps), `spike/own_hair.py` (the
materials), `app/preview/render.py` (the same shading in the
[face viewer](fo4_face_viewer.md)). Issue #1096.

## Contents

- [The game's formula](#formula)
- [What vanilla's materials say](#materials)
- [Our flow maps](#flow)
- [In a finished head](#heads)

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

## <a id="flow"></a>Our flow maps

Code: `face/hair_flow.py`. FO3 and FNV have none, but the strands are painted in
their hair textures. Cut locks get a map (`<texture>_f.dds`) and the `hair` and
`glowmap` switches; blended hairlines, shaved hair and stubble get neither, as
in vanilla.

- **The line** a strand runs along is read from the texture's light and dark.
- **Which end is the root** comes from the meshes. Strands run to a point on top
  of the head, and the one the painted strands point at best is taken, per mesh.
  FNV paints many scalps as a whorl, so the crown; hair combed back, the
  forehead. Neighboring texels then agree on an end, or the shine has a bright
  seam where it flips.
- **Every hair that wears a texture** counts: `HairRaider01` is worn by 11.
- **A strip has one root end.** In a patch of texels whose strands all run alike,
  the majority decides; a strip of `HairMessy01` had flipped halfway. (The box on
  the back of that hair is one of FNV's own cards, there without a map too.)
- **Strands tilt** out of the surface where painted lighter. FNV's hair is a few
  big sheets, and with a flat flow the shine on them was one smooth line.
  Vanilla's maps have a tilt too (spread 0.07 to 0.08, ours 0.1).
- **Curly and cropped hair get none**, and keep the shading they had. The measure
  is how alike strands within 24 texels (of 512) run, 0 to 1. Vanilla's hair with
  a flow map has 0.97 and 1.0, its `HairCurly_d`, which has none, 0.25. A map is
  made from 0.55 up. Below it in FNV's textures: `hairafricanamericanbase` 0.14,
  `hairbase` 0.18, `hairwastlandm` 0.41, `hairmessy03` 0.52 and `hairchildmcurly`
  0.53. With maps, those had glitter all over. The next are `hairchildf01` 0.60
  and `hairwastelandf` 0.63. `hairghoul01`, patches on a bare scalp, gets none
  either. Of each game's 67 hairs 49 get a map.

Checked by making maps for vanilla's own hair and comparing them with
Bethesda's:

| Hair | Line off, median | Within 20° | Root end right |
|---|---|---|---|
| `hairshort01` | 4.6° | 88% | 93% |
| `hair01` | 4.6° | 86% | 100% |
| `boyhair01` | 4.2° | 89% | 97% |
| `femalehair08` | 5.4° | 98% | 100% |
| `femalehair05` | 5.8° | 98% | 26% |

The long hair's line is an easy test, as its map is nearly one direction.
`femalehair05` shows the limit: a wrong root end moves the shine along the
strand, and doesn't turn it.

**Weakest:** wavy hair (`HairWavy`, 0.67), whose shine has some short broken
lines. Not seen in game yet.

### <a id="heads"></a>In a finished head

A FaceGen head names no material file, so it carries the switches itself. In 120
of Fallout 4's own heads every `HairLong01_f` and `HairShort01_f` lock (82) has
shader type 2, flags1 `0x80440213`, flags2 `0xF0` and the flow map in texture
slot 2. Ours have the same type, flags1 and slot, and flags2 `0xE1`: written to
depth (`0x01`), and not double-sided (`0x10`) where FNV's isn't.
