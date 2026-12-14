# asset_convert/nif/nif_converter.py - shader values

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/nif/shaders.py`, `asset_convert/nif/geometry_shader.py`, `asset_convert/nif/nif_converter.py`, `asset_convert/texture/spec_mask.py`, `asset_convert/texture/luminance_textures.py`

## Refraction surfaces
<a id="refraction-surfaces"></a>

**Code:** `_make_refractive` in `asset_convert/nif/geometry_shader.py`

TES4 marks a refraction surface with the material NAME `refractF` — Bethesda's
own convention, authored, not a filename guess. Census of `export/Oblivion.esm`
`meshes/oblivion`: **17** shapes carry a refraction diffuse and **all 17** are
named `refractF`/`RefractF` (Oblivion gates, sigil stones, the siege crawler);
Morroblivion's ancestor ghost and dwarven spectre use the same name.

Without the refraction bits these ship as ordinary lit geometry, so a
refraction texture — a dark distortion map — draws as a solid dark surface. The
ancestor ghost's `RefractiveSphere` is a **90-unit radius** sphere, reported in
game as a large black ball covering the actor.

Vanilla census of `meshes/magic`: **93** shapes set `slsf_1_refraction`.

**Split them by vertex alpha — it decides every other flag.** A refraction
surface fades at the silhouette either by per-vertex alpha or by the shader.
The 80 shapes WITH vertex colors are split on every flag (fire 37/43, cast
42/38, zwrite 72/8, median strength **0.0**) because the vertex ramp does the
work — `boundswordencheffects`'s `RefrectHit01` ramps alpha 0.0→1.0. The **13
WITHOUT** vertex colors are unanimous: fire refraction **13/13**, cast shadows
**13/13**, receive shadows **13/13**, z-write 10/13, median strength **0.25**.
`slowtimehiteffect`'s `GeoSphere01` is that case exactly — a refraction sphere
with no vertex data.

**TES4 belongs in the unfaded group.** Of 20 `refractF` shapes across
`Oblivion.esm` and Morroblivion's creatures, 13 carry no vertex colors and the
other 7 carry alpha that is flat **1.0** (distinct=1) — no gradient anywhere,
so there is no rim fade to port and setting `slsf_1_vertex_alpha` would only
risk erasing the shape. Hence the single unfaded path.

Copying `RefrectHit01` instead — shadows off, z-write off, strength 0.6, no
fire bit — was the FIRST attempt and was reported in game as the sphere
refracting but showing a hard visible outline. That shape has a vertex ramp;
ours does not, so it was the wrong comparison group.

**The distortion lives in the NORMAL map, not the diffuse.** nif.xml calls bit
15 "Use normal map for refraction effect", and all **93** vanilla refraction
shapes bind a real normal map — none uses a flat default. Oblivion's
`magic/refract.dds` is a **1x1** 132-byte placeholder while `refract_n.dds` is
a real **128x128 DXT1**, so binding the flat default threw the effect away
entirely. The creature pipeline now passes `master_texture_roots` as
`tex_fallback`, without which a Morroblivion creature cannot resolve a texture
that lives in Oblivion.esm's tree (Morroblivion ships no `textures/magic/`).

**Strength is not authored in TES4.** `Refraction Strength` is `#BSVER# #GT# 14`
(FO3 and later), so Oblivion stores none and the value comes from vanilla's
unfaded group: median **0.25** (range 0.15–0.6 over 13). The whole-corpus
median of 0.6 is the wrong number — it is dominated by vertex-faded shapes.

Note the shape keeps `BSLightingShaderProperty` and needs no `NiAlphaProperty`:
vanilla's refraction shapes carry neither an effect shader nor alpha blending.

## The rule: slot 1's alpha decides
<a id="rule-slot-1s-alpha-decides"></a>

`asset_convert/texture/spec_mask.py`. Both engines read the normal map's alpha as the
specular mask — Arcane University's slot table says so for Skyrim ("Black is
zero reflection, white full") and `landscape_normals.py` already relies on it
for terrain. It is the one piece of Oblivion's material authoring that
transfers intact and changes how a surface looks.

**Why it needs no height-style classifier.** A diffuse's alpha is ambiguous —
transparency OR height — which is why `parallax.classify_alpha` weighs mid-tone
ratios and level counts. Slot 1's alpha has no competing meaning. So:

| verdict | condition | `specular_strength` |
|---|---|---|
| `mask` | alpha present, >2 levels, amplitude ≥ 8 | **1.0** |
| `no_alpha` | DXT1 / uncompressed | 0.25 |
| `flat` | amplitude < 8 (a tool that saved DXT5 it never needed) | 0.25 |
| `binary` | two values — on/off, more likely a stray mask | 0.25 |

`SLSF1_Specular` stays **on in every case**. Switching it off would split the
world into shiny and dead surfaces along a line the player cannot read, and a
missing alpha reads as 1.0 in Skyrim, so the strength is what holds it back.

🔴 **Glossiness cannot do this job.** AU defines it as the INVERSE WIDTH of the
highlight: a low value gives a broad sheen over the whole surface, a high one a
small bright hotspot. Neither is "barely shines". Intensity is
`specular_strength`.

`NiSpecularProperty` is deliberately ignored: too rare (4.2%) to carry the
decision, and a shape with the property but no mask would render a uniform
sheen over its whole surface — worse than none.

## What the source does NOT carry
<a id="what-source-does-not-carry"></a>

Measured on 1200 Nehrim meshes / 4038 shapes:

| signal | present | status |
|---|---|---|
| `NiStencilProperty` → `SLSF2_Double_Sided` | 3.5% | mapped |
| emissive color | 7.6% | mapped |
| vertex color `lighting_mode=0` → effect shader | 1.3% | mapped |
| `apply_mode=4` → parallax | 6.7% | mapped (opt-in) |
| **glow texture slot** | **0.7%**, 588 `_g` files exist | **dropped** |
| `apply_mode=3` (HILIGHT) | 3.1% | unexplained |

No dark, detail, gloss or decal slots. No `BSShader*Property`. **No `_e`
cubemaps at all**, so environment mapping cannot be reconstructed — the 12 `_m`
masks have nothing to mask.

Root node type is not a discriminator either: 89% of Oblivion roots are plain
`NiNode`. `BSFadeNode` / `BSLeafAnimNode` / `BSTreeNode` are Skyrim-side
distinctions the converter must CHOOSE, not read. BSXFlags describe physics and
animation, not surface.

The Havok material on the collision body does describe what a surface is made
of, and `collision.py` already translates it — but only for physics. Note it is
per rigid BODY, not per shape: a first census read 30% "Skin" until it turned
out all of it came from one goblin ragdoll skeleton with 18 bodies.

## Dropping the alpha property on a parallax shape
<a id="hilight2-alpha-dropped"></a>

**Code:** `process_geometry` in `asset_convert/nif/geometry_shader.py`

Oblivion's `APPLY_HILIGHT2` (4) is its PARALLAX switch: the diffuse's alpha
channel is a HEIGHT FIELD, not a transparency mask. Skyrim reads that same
channel as plain transparency, so the SI mania/dementia rocks render see-through,
and where the surface is low they disappear completely — `seisland`'s body
texture `mrock01.dds` averages alpha 133, i.e. the whole island ~50% transparent.

**These are provably not cutout masks.** 97–99% of texels are PARTIALLY opaque
with almost no fully-transparent region (`mrock01` **97.9%** ≥ 1 but only **22%**
≥ 254; `DMRockSideRoot01` **99.0%** ≥ 1 and **0%** ≥ 254) — mid-tone-dominant,
which is exactly a height map's profile and not a cutout's.

Vanilla agrees on the remedy: across **600** landscape/clutter meshes,
**1088/1313** shapes ship NO `NiAlphaProperty` at all, and the commonest value on
the rest is `0x12EC` (test, blend OFF). Vanilla rock simply does not alpha-blend.
So the property is dropped and the rock renders solid. This is right whether or
not `--parallax` is on; with it, the height also survives as a real slot-3 map.

**Only the parallax case is touched.** Genuine transparency (gems, bottles,
curtains, potion liquids) ships MODULATE/HILIGHT and keeps its alpha exactly as
authored.

**A shape that KEEPS its alpha property is evidence about the texture.** It reads
the diffuse's alpha as blend weight or test threshold — either way as opacity —
so the channel is not a height field here, whatever the texture-level classifier
decided. That diffuse must keep its alpha and may not be stripped to BC1 later.
Measured on the author's Nehrim parallax mod: **1** shape of **39,201**, but the
converter runs on plugins nobody has measured.

### <a id="detail-overlay-diffuses"></a>Detail-overlay diffuses get a LOD-only copy

**Code:** `redirect_overlay_diffuses` in `asset_convert/lod/lod_far_gen.py`

`APPLY_HILIGHT2` marks a diffuse whose ALPHA the source reads as a per-texel
DETAIL BLEND WEIGHT, not as transparency. Two readers want incompatible things
from that one channel:

- the **full-size mesh still needs that channel as authored** — confirmed in
  game, where removing the LOD-side fix outright brought the bug straight back;
- **object LOD must not have it.** LODGen stamps `slsf_2_lod_objects` on every
  baked shape and the LOD object shader samples diffuse alpha as OPACITY, so
  `RockGreatForest645` renders solid up close and see-through at distance.

So one file cannot serve both, and two tempting fixes are both wrong:

| attempt | why it fails |
|---|---|
| flatten the plugin's texture in place | destroys the blend weight the full mesh reads. **Shipped, and reverted before it built** |
| remove the fix entirely | the transparency bug came straight back. **Confirmed in game** |
| shadow a copy at the SAME path from the LOD mod | two mods hold one path, so install order decides. PIL wrote it **uncompressed and mipless**: 200 files, **401.6 MB** (~100 MB as DXT5), and 192 plugin-owned paths inside `AutoConvertLOD`, which `drop_staged_meshes` (meshes only) never reclaimed |

The fix is a **distinct path**, applied while the `_far` mesh is generated:
`redirect_overlay_diffuses` writes `<name>_lod.dds` beside the original and
repoints the LOD mesh's slot 0 at it. Every file then has exactly one reader --
the plugin's texture keeps its alpha for the full mesh, the `_lod.dds` copy is
opaque for the tiles, and nothing is shadowed or swept. No `.bto` needs
patching: LODGen bakes whatever path the mesh names.

The manifest reaches it unchanged from the mesh stage: `_record_overlay`
(`geometry_shader.py`) collects every `APPLY_HILIGHT2` diffuse into
`stats['overlay_diffuses']`, `convert_meshes` writes it as
`texture_prune.OVERLAY_MANIFEST_NAME` in the plugin's EXPORT asset dir, and
`create_lod._supplier_overlay_dirs` hands those dirs to `generate_lod`
index-aligned with `far_nif_dirs`, so `_overlays_by_asset_dir` can pair each
plugin's output tree with its own set. Keys are the CONVERTED path
(post-`tes4\` rewrite, forward slashes, lowercased), which is what the shipped
mesh references.

It runs from `_write_decimated`, beside `strip_parallax`, so the coarser
`_far8`/`_far16` tiers are covered by the same call. `strip_alpha_to_bc1` does
the conversion losslessly -- a DXT3/DXT5 block is 8 bytes of alpha followed by 8
bytes of color in exactly BC1's layout, so the color half is copied verbatim and
**every mip survives**; an existing `_lod.dds` is reused, so a re-run and a
parallel worker are both safe.

Verified on `anvilaltar01.nif` (10 slot-0 diffuses, Oblivion.esm): the **2**
manifest-listed overlays were redirected and copied (DXT5 → DXT1, 9 and 10 mips
preserved, each exactly half the source bytes), every original byte-identical
afterwards, and `texture_prune.refs_from_assets` harvested both `_lod.dds`
references back out of the generated `_far.nif`, so a packed build keeps them.

The discriminator is the AUTHORED apply mode, never measured alpha. Two of the
diffuses left alone on that same mesh — `rfdunxcolmlitebase01`,
`rfdunxcolmdark003` — are **also DXT5**: alpha alone cannot tell an overlay from
a cutout mask. Gating on "has an alpha channel" instead of the manifest was
measured across 4,000 generated `_far` meshes and would have copied **2,044 of
3,557** diffuses (~678 MB of sources) rather than the authored **64**
(Oblivion.esm) and **128** (Nehrim.esm).

The key is the CONVERTED path (post-`tes4\` rewrite), because that is what the
shipped mesh — and therefore the baked `.bto` tile — actually references.
