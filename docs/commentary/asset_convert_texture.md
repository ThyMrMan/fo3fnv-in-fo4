# asset_convert/texture/parallax.py — textures, shaders and parallax

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/texture/parallax.py`, `asset_convert/texture/luminance_textures.py`, `asset_convert/texture/spec_mask.py`, `asset_convert/texture/texture_prune.py`, `asset_convert/texture/landscape_normals.py`

## Contents

- [Oblivion parallax → Skyrim height maps (asset_convert/texture/parallax.py, opt-in, 2026-08-15)](#oblivion-parallax-skyrim-height-maps)
- [Landscape normal maps: DXT1 = shiny ground (2026-07-09)](#landscape-normal-maps-dxt1-shiny)
- [Dependents borrow a master's textures](#dependents-borrow-a-masters-textures)
  - [A generated companion joins its family's namespace](#borrowing-across-a-namespace-boundary)
- [Per-game asset namespace](#per-game-asset-namespace)
    - [...and the ROOT it resolves against is found by marker, not by `.parent`](#export-root-by-marker)
- [Loose .tga/.bmp textures are transcoded, not just copied](#loose-tgabmp-textures)

## Oblivion parallax → Skyrim height maps (`asset_convert/texture/parallax.py`, opt-in, 2026-08-15)
<a id="oblivion-parallax-skyrim-height-maps"></a>

`NiTexturingProperty.apply_mode == APPLY_HILIGHT2 (4)` is **Oblivion's parallax
switch**, and the height field lives in the **diffuse's ALPHA channel**. It was
long read here as a "detail-overlay blend weight"; the *action* that reading
produced (drop the NiAlphaProperty) is right either way, but the reason was
wrong and the height was being thrown away. Parallax and glow map are mutually
exclusive in Oblivion.

Skyrim's side: shader type **3** (Heightmap), `SLSF1_Parallax` in Shader Flags
1, the height map in **texture slot 3** as `<name>_p.dds`, height read from the
RED channel, **vertex colors required** (all-white is fine), incompatible with
glow map and env map, compatible with specular and shadow. Type 3 adds **no
conditional fields** to the record (`references/nif 0.10.0.0.xml`: only types
1/5/6/7/11/14/16 do), so setting it changes the enum and nothing else.

## Landscape normal maps: DXT1 = shiny ground (2026-07-09)
<a id="landscape-normal-maps-dxt1-shiny"></a>
- Skyrim's landscape shader reads the normal map ALPHA channel as the specular mask. Oblivion's terrain shader never used it, so most Oblivion landscape `*_n.dds` are DXT1 (no alpha) → sampled alpha = 1.0 → full-strength specular over the whole terrain (user-visible "very shiny ground"). Oblivion normals that are already DXT5 carry a real mask (avg ~77/255) and are correct as-is.
- Fix: `asset_convert/texture/landscape_normals.py` (pipeline step after the texture copy, so re-copies can't resurrect DXT1) re-containers DXT1 → DXT5 with constant dark alpha 32/255. DXT1 and DXT5 share the 8-byte color block format, so RGB is preserved losslessly; DXT1 3-color blocks (c0<=c1, ~0.05%) get endpoints swapped + indices 0↔1 remapped since DXT5 color blocks are always 4-color mode.
- **A DXT5 landscape normal with a "real-looking" mask is not evidence of intent either.** Morroblivion's 127 terrain normals (`tes4\landscape\morro\`) are all DXT5; 97 classify as a per-texel mask with median alpha 102 and p90 119, against a median of 16 / p90 72 for Oblivion's own DXT5 landscape normals. In TES4 the normal alpha is the PARALLAX height field (what `parallax.py` turns into `_p` maps), never specular, so `run()` now gives every landscape normal the 32/255 constant whatever its format, skipping files already carrying it.
- **A land texture with NO normal map at all renders shiny too.** `convert_LTEX` names `<diffuse>_n.dds` in every TXST, and Morrowind ships no normal maps: Tamriel Rebuilt's 294 LTEX all pointed at files that exist nowhere in `output/`. `landscape_normals.ensure_ltex_normals` (run for every plugin at the end of `convert_meshes`, even one with no texture tree of its own) looks for each LTEX's normal under every plugin's output tree and writes a flat DXT5 normal with the 32/255 mask under this plugin's tree when none ships it. Path spelling comes from `tes5_import.record_types.common.landscape_texture_path`, the same function the TXST writer uses. NOT yet in-game verified.
- Related: LTEX SNAM is a Phong exponent (never write 0 — see convert_LTEX comment); the alpha mask is what actually controls specular *amount*.

## Dependents borrow a master's textures
<a id="dependents-borrow-a-masters-textures"></a>

**Code:** `_refs_from_dependents`, `_dependent_export_dirs` in `asset_convert/texture/texture_prune.py`

Every converted plugin ships its own BSA pair, and all of them merge into ONE
flat Data namespace holding exactly one file per path. So a child plugin's mesh
that names `<ns>\architecture\cathedral\tracery01.dds` resolves against the
MASTER's copy and correctly ships none of its own -- `_fill_missing_lod_textures`
relies on the same rule, and duplicating instead would cost 828 files / 165 MB
for ElsweyrAnequina alone.

But `build_refs` assembles each plugin's keep-set from that plugin's OWN
producers (its mesh manifest, its records, its generated meshes), and
`bsa_pack` drops anything absent from it. A texture only a DEPENDENT uses is
invisible to the master that ships it.

Measured with each supplier's keep-set reconstructed the way `nif_batch` builds
`textures_used` (the union of every converted mesh's own texture paths):

| plugin | borrowed refs the SUPPLIER would prune |
|---|---|
| Knights.esp | **58** (cathedral floor/pillar/step/wall, from Oblivion.esm) |
| TWMP_Valenwood_Elsweyr.esp | **2** (`anvilstonetrimuc02`, from Oblivion.esm) |
| Oblivion.esm, Tamriel.esp, Translation.esp | 0 |

No Oblivion mesh or record names `tracery01.dds`; Knights' meshes do. Oblivion's
BSA dropped it and Knights rendered untextured. Loose `output/` copies survive,
so this only ever appeared in a PACKED build -- the same blind spot that hid the
tree-billboard prune.

The fix unions in each dependent's mesh manifest. Membership is AUTHORED, read
from `_HEADER.txt` via `master_names`: a sibling export dir counts only when it
declares this plugin as a master. Never a filesystem sweep of `output/*`, which
would keep unrelated plugins' art and defeat the prune.

### A generated companion joins its family's namespace
<a id="borrowing-across-a-namespace-boundary"></a>

**Code:** `COMPANION_ROOTS` in `asset_convert/game_paths.py`

Sharing above works because supplier and borrower write the SAME namespace, so
the master's shipped path is the one the dependent's records and meshes name.
A master in a DIFFERENT namespace silently breaks that:
`resolve_source_texture` still finds the file in the master's EXPORT tree, so
conversion succeeds and nothing warns, but the borrower emits its OWN namespace
while the only shipped copy sits under the master's. Purple at runtime.

`Morrowind-Morroblivion-Compatibility.esp` was the case that exists. It is
built standalone from the vanilla Morrowind ESMs and so declares NO master —
nothing to declare — which made `namespace_for` read it as a game root and give
it a namespace of its own. Everything that borrows from it (`Tamriel_Data.esm`,
Tamriel Rebuilt) roots at Oblivion through `Morrowind_ob.esm` and writes
`tes4`. Measured on the built output: 4,783 patch textures and 552 meshes, and
of 2,043 distinct refs in Tamriel_Data's first 3,000 meshes, **440 resolved to
nothing; 437 of those the patch ships**. Tamriel Rebuilt, which ships no art at
all, lost **92 of its 297 LTEX land textures** the same way.

The patch is not a game — it is a generated COMPANION to the Morroblivion load
order, where **Oblivion is the root master**, so the whole family shares one
namespace. Listing it in `COMPANION_ROOTS` makes it resolve to
`DEFAULT_NAMESPACE`, and every borrower's existing `tes4\` path then names
exactly where the patch already ships.

🛑 **Nothing is copied.** Textures are REFERENCED from the master that ships
them — see [dependents borrow a master's textures](#dependents-borrow-a-masters-textures).
Copying a borrowed tree into each dependent duplicates art the masters already
provide and throws away the 828-file/165 MB saving that rule exists to protect.

## Per-game asset namespace
<a id="per-game-asset-namespace"></a>

**Code:** `namespace_for`, `set_namespace`, `current_namespace` in `asset_convert/game_paths.py`

Every converted asset used to ship under one hardcoded `tes4\` folder,
whatever game it came from. All converted plugins merge into ONE flat Data
namespace holding exactly one file per path, so two unrelated games writing the
same relative path silently overwrite each other -- last BSA in load order wins.

Measured on the built output, FalloutNV.esm against Oblivion.esm:

| kind | colliding paths | identical | **DIFFERENT** |
|---|---|---|---|
| meshes | 14 | 0 | **14** |
| textures | 25 | 1 | **24** |

`tes4\marker_error.nif` is 7,178 bytes in FNV and 3,420 in Oblivion;
`tes4\creatures\dog\dog.dds` is 1,398,256 against 699,192. Nehrim is the same
hazard with far more overlap -- it is a total conversion built on Oblivion's
asset NAMES with modified content -- and shares no worldspace or master with
Oblivion, so neither should ever see the other's meshes.

The namespace is the NAME of the masterless plugin at the root of the master
chain, read from `_HEADER.txt` via `master_names`. Resolved over the 11 plugins
with headers in `export/`:

```
Oblivion.esm   (masterless) -> tes4        <- kept, so existing output stays valid
  Knights.esp, Tamriel.esp, Morrowind_ob.esm, ElsweyrAnequina/Pelletine,
  TWMP_Valenwood_Elsweyr, Unique Landscapes  -> tes4
FalloutNV.esm  (masterless) -> falloutnv
  Fallout3.esm (master=FalloutNV.esm)        -> falloutnv
Nehrim.esm     (masterless) -> nehrim
```

Plugins that share a master keep sharing art, which is required -- Knights
borrows Oblivion's cathedral textures rather than shipping its own (see
[dependents borrow a master's textures](#dependents-borrow-a-masters-textures)).
Only unrelated FAMILIES are separated.

Oblivion keeps `tes4` deliberately: it is the largest existing output tree, and
renaming it would invalidate every shipped BSA for no collision benefit.

`Fallout3.esm` declares FalloutNV.esm as its master in this workspace (a
TTW-style setup), so it correctly lands in the FNV namespace rather than
claiming its own.

🛑 **The record side must move in lockstep.** `record_convert` writes the
namespace into MODL paths; if the asset copy and the record writer disagree,
every converted record points at a path no BSA provides. That is total purple,
far worse than the handful of missing textures this fixes.

🛑 **Every path is prefixed exactly once, with no "already prefixed" test.**
`prefix_path`, `rewrite_tex_path`, navmesh `model_key` and `cross_ref`'s mesh key
take AUTHORED paths only. They used to skip a path that already started with the
namespace, a harmless test while the namespace was a fixed `tes4` no mod
authors. Now that it is the root plugin's name, Nehrim's own `Nehrim\` folder
matched it: 398 of Nehrim's 10,055 distinct model paths start with `Nehrim\`,
and those records named `meshes\Nehrim\x.nif` while the copy wrote
`meshes\nehrim\nehrim\x.nif`, so the meshes did not draw (the intro gear
`ZahnradGrobLoch01.nif`) and their OBND fell back to the type default. Textures
authored under `Textures\Nehrim\` (578 files) broke the same way.

### ...and the ROOT it resolves against is found by marker, not by `.parent`
<a id="export-root-by-marker"></a>

**Code:** `_export_root` in `asset_convert/game_paths.py`

Calling `record_dir` is necessary but not sufficient: it also needs the export
ROOT. `_chain_root` took `export_dir.parent`, which is the root only for a
plain `export/<plugin>/`. For a plugin nested in a mod folder
(`export/<mod>/<plugin>/`) the parent is the MOD folder, so every master
resolved to a path under it that does not exist, the walk fell through to
`return dirs[0]`, and the namespace was named after that bogus dir.

`Grass_Aes_TRv25_05_mowed.esp` (masters `Morrowind_ob.esm`, the compat patch,
`TR_Mainland.esm`) resolved all three against `export/Aesthesia groundcover/`:

| plugin | chain root before | ns before | chain root now | ns now |
|---|---|---|---|---|
| Grass_Aes_TRv25_05_mowed | `Aesthesia groundcover/Morrowind_ob.esm` (absent) | `morrowindob` | `Oblivion.esm` | `tes4` |

It therefore wrote WRLD MODL `morrowindob\worldmapclouds\wrldmorrowind.nif`
while Morrowind_ob, Tamriel_Data and TR_Mainland all wrote `tes4\...`. No mesh
is ever generated under `morrowindob\`, and the grass ESP loads last and wins
the override, so WrldMorrowind got a dangling cloud model and the world map
drew NO clouds. `_export_root` walks up to `output_layout.REGISTRY_FILENAME`
(`sources.json`, which marks the export root and exists for exactly this
distinction) and falls back to `.parent` only when no marker is found.

## The namespace crosses process boundaries through the environment
<a id="namespace-crosses-process-boundaries"></a>

**Code:** `NAMESPACE_ENV`, `set_namespace` in `asset_convert/game_paths.py`

The active namespace is module state, and **module state does not survive a
process boundary.** Windows SPAWNS pool workers -- a fresh interpreter that
re-imports `game_paths` and starts at `DEFAULT_NAMESPACE`. Measured, parent set
to `falloutnv`, in an unseeded spawned child:

```
namespace     = 'tes4'
anim_prefix   = 'Animations\TES4Guns\'
inv_tex_dir   = 'textures\tes4\clutter\books\inv'
script_name   = 'TES4_AbcScript'
project_hkx   = 'Actors\tes4\creatures\scamp\tes4creatures_scampproject.hkx'
```

Every value wrong. This is why guns, books, creatures and scripts kept writing
`tes4` folders under FalloutNV long after the helpers themselves were correct
-- an audit of the helpers, or a grep for a stray `tes4` literal, can never
find it, because there is no offending string and no wrong helper.

An AST sweep of all 55 pool constructions found **10** whose worker reached a
namespace-derived helper without seeding it. Fixing them one pool at a time
requires every future call site to remember, which is precisely the failure
mode -- three separate rounds each fixed the pools then in view and missed the
rest.

So the namespace rides the ENVIRONMENT, which spawn and `subprocess` both
inherit by construction: `set_namespace` exports `TESCONV_ASSET_NAMESPACE`, and
module init reads it back. A child is correct with no per-pool code, and a pool
added later inherits it without knowing this contract exists.

Per-pool `initializer`/`initargs` seeding is kept where it already exists
(`nif_batch`, `spt_converter`, `lod_far_gen`, `script_convert/pipeline`): it is
harmless, explicit, and independent of environment inheritance.

🛑 The environment is per-process GLOBAL state, so a parent that converts two
plugins must call `set_namespace` for each -- it is the phase's entry point
that owns this, not the pool.

<a id="loose-tgabmp-textures"></a>
## Loose .tga/.bmp textures are transcoded, not just copied

**Code:** `asset_convert/texture/image_transcode.py`

`tex_paths.as_dds` rewrites every `.tga`/`.bmp` reference in a converted NIF to
`.dds`, because Morrowind and Oblivion both name the artist's source file while
their archives ship the DDS and substitute the extension at load. Skyrim does
not substitute, and it cannot read TGA or BMP at all.

The rewrite is therefore only half a fix. A plugin that ships its art LOOSE
rather than in a BSA has no DDS for the mesh's rewritten path to find, so the
mesh renders untextured. Measured on Arktwend: 5,589 DDS ship, but 179 `.tga`
and 78 `.bmp` do too, and **251 of those have no DDS twin** — every mesh naming
one of them lost its diffuse. `arktwendenglish\a pmelise.tga` was the reported
case; `pmelisenstrauch.NIF` asks for `a pmelise.dds`, which was never written.

So the copy is followed by a transcode: any `.tga`/`.bmp` with no `.dds`
sibling gets one written beside it, mip chain included. Skipping when the twin
exists keeps the pass idempotent and, more importantly, stops it clobbering
the DDS the plugin shipped itself or one the L8/specular/parallax repairs
rewrote — which is also why it runs FIRST, before those passes, so they see
the new files.

`.jpg` is deliberately left alone (1 file on Arktwend). `as_dds` does not
rewrite `.jpg`, so transcoding it would write a DDS nothing names while the
mesh still points at a file Skyrim cannot read; the fix there is a path rewrite,
not an encode.
