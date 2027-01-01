# Plan: optional local texture upscaling

Status: CLOSED. [Step 2](#steps), packs in the app, is built. The user decided on 2026-12-25, after the
[trial](#trial), not to build the upscaler: steps 3 to 6 are not to be started and stay for reference ([#282](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/282),
split from [#114](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/114)). Measured and
checked on the web 2026-12-24.

Every claim is marked: **measured** (from our data or code that day), **source** (read on
the linked page) or **guess**.

## <a id="verdict"></a>Verdict

**Texture packs in the app, no upscaler** (decided 2026-12-25). The plan was to build one only if a small trial
showed normal maps gain from it; [they lost](#trial).

- A community pack already covers the diffuse maps. NVTUP 2.0 holds **all 3,223** diffuse
  and landscape textures our FalloutNV build ships and **all 2,698** of the New Vegas
  DLCs' (measured). Our overlay command converts such a pack, and the app now
  [offers it](fo4_gui.md#texture-packs).
- What packs of that kind lack is **normal maps** (NVTUP has none of ours), about 15% of
  Fallout 3's diffuse maps and 35% of its DLCs', and mods' own textures. Only that gap needs
  an upscaler, and normal maps are the part upscalers do worst.
- If it is built, it is a separate overlay mod. No plugin, FormID, mesh or LOD file changes.

## <a id="trial"></a>The trial (step 1), run 2026-12-25

40 textures of ours (28 diffuse, 12 normal maps) and 16 known answers: a 1024 original shrunk to 256, given
DXT1 damage, and enlarged again to compare with the truth. One RTX 5070 Ti, PyTorch. All 56 sheets were looked at
by the agent, none in game.

**Outcome: the upscaler is not built.** Use a pack.

| | Known answer at 2x: SSIM (1 is the truth) | Seconds per million pixels | FNV at tier B |
|---|---|---|---|
| Bicubic | 0.79 | | |
| SPAN V4 | 0.75 | 0.16 | 7 min |
| RPLKSRd V3 | 0.76 | 1.39 | 1 h |
| DAT2 V1 | 0.77 | 13.2 | 9.5 h |

(One pass; alpha adds a second for the textures that have it.)

- **Diffuse:** every model looks sharper than today's, but none beats NVTUP on the 25 textures it covers; the pack is as sharp or
  sharper in each. The models' fine detail is mostly invented: it agrees with the true texture no better than
  bicubic's does (0.23 to 0.27 against 0.28), so by the numbers all three are slightly further off than bicubic.
- **RPLKSRd** looks best and closest to the pack, but has FreePBR in its training ([decision 3](#decisions)). **SPAN** adds a
  fine speckle. **DAT2** turns blacks and whites gray (the eye chart, the Church of Atom sign).
- **Text** stayed readable where the original is, and was not misspelled. Lines the original blurs stay unreadable.
- **Clear alpha:** SPAN and RPLKSRd, and DAT2 in places, leave a faint haze where the original is fully clear. A build would have to clamp it.
- **Normal maps:** the model removes the DXT blocks and rounds edges well on smooth objects (a TV, a radio, a pressed ceiling).
  On flat or woven surfaces it makes up grain (the Goodsprings saloon sign, a shack wall). It tilts normals 35% more than
  the source on average, up to 2.4 times. On **all 8** known answers it is further from the truth than bicubic: 11.1 against
  8.3 degrees at 4x, 8.7 against 6.6 at 2x. So by the [rule](#rules) normal maps are dropped.
- **What is left for an upscaler:** Fallout 3's diffuse maps no pack covers, and mods' own textures. SPAN could do those in
  minutes, but the user chose not to have it.

## <a id="corrections"></a>What #114 and #282 assumed, checked

| Claim | Found |
|---|---|
| `onnxruntime-directml` is the way to every GPU | It works, but DirectML [is in maintenance mode](https://github.com/microsoft/DirectML): security fixes only. The wheel is at [1.24.4, March 2026](https://pypi.org/project/onnxruntime-directml/), while ONNX Runtime is at [1.32](https://github.com/microsoft/onnxruntime/releases/tag/v1.32.0). See [runtime](#runtime) |
| PBRify_Remix is CC0 | The [license file](https://github.com/Kim2091/PBRify_Remix/blob/main/LICENSE) is CC0-1.0. Its README says it was trained only on ambientCG, but the [RPLKSRd V3 release](https://github.com/Kim2091/Kim2091-Models/releases/tag/4x-PBRify_RPLKSRd_V3) also lists FreePBR, which is [free for non-commercial use only](https://freepbr.com/about-free-pbr/). See [models](#models) |
| RealPLKSR is MIT | The [PLKSR code](https://github.com/dslisleedh/PLKSR/blob/main/LICENSE) is. Each set of weights has its own license |
| Nomos is CC-BY-4.0 | Yes, per release ([example](https://github.com/Phhofm/models/releases/tag/4xNomos2_realplksr_dysample)). Trained on photos, and its author says it shifts colors |
| SPAN has about 0.4M parameters | The [trainer's benchmark](https://github.com/the-database/traiNNer-redux/blob/master/docs/source/benchmarks.md) counts 2.6M in the training form |
| ONNX exports exist | PBRify's releases offer `.pth` and `.safetensors` as loose files, no ONNX. We would export it once ourselves |
| Upscaled land textures improve terrain LOD | No gain. `terrain_land.tiled_texture` shrinks each land texture to 64 pixels or less per repeat, even in the `ultra` preset (measured in code) |
| Users run a frozen app | They run Python 3.14 from a private `.venv` that `Convert to Fallout 4.cmd` fills from `requirements.txt`. An optional package is a pip install, not a bigger download |
| [fo4_replacements.md](fo4_replacements.md) decides which user textures win | It covers records (guns, armor, creatures). Texture packs go through [asset overlays](fo4_plugin_layout.md#asset-overlays) |

## <a id="census"></a>Census (measured)

Every texture in the newest texture staging of FalloutNV, its 9 DLCs and packs, Fallout3 and its 5
DLCs: 45,777 files, by DDS header. A DLC's count leaves out what its game already ships.

| Role | FNV | FNV DLC | FO3 | FO3 DLC | Upscale? |
|---|---|---|---|---|---|
| Diffuse | 3,054 | 2,544 | 1,584 | 659 | yes |
| Landscape diffuse | 169 | 154 | 72 | 50 | yes |
| Normal | 2,438 | 1,928 | 1,403 | 595 | yes, own path |
| Derived maps (specular, baked glow, masks) | 2,513 | 585 | 1,513 | 657 | specular follows its normal map |
| Glow | 120 | 128 | 73 | 41 | no |
| Environment mask | 12 | 6 | 1 | 0 | no |
| Cubemap | 12 | 5 | 4 | 4 | no |
| Sky, effects, water, decals | 142 | 129 | 60 | 77 | no |
| Faces, bodies, hair, skins | 11,972 | 1,796 | 5,986 | 4,157 | no: Fallout 4's or already fitted |
| Interface, fonts, other | 234 | 319 | 98 | 30 | no |
| Small LOD textures | 280 | 121 | 33 | 19 | no |
| **Size, uncompressed DDS** | 8.2 GB | 3.0 GB | 4.3 GB | 3.2 GB | |

- Terrain LOD and object atlases are in the separate `F3NV - LOD` mod, not counted here.
- Roles come from path and name suffix, so a few noise or solid masks sit in "diffuse".
- **Sizes of FNV's diffuse maps** (long side): 229 up to 128, 826 at 256, 1,084 at 512, 909
  at 1024, 6 at 2048. 2,276 of 3,054 are BC1 (DXT1).
- **Normal maps:** 782 at 256, 1,044 at 512, 239 at 1024; 2,063 of 2,438 are BC3 (DXT5),
  whose alpha is the specular mask.

### <a id="sizes"></a>Size of the upscaled files

BC7 or BC5 with mips, specular maps included, before the archive compresses them. Textures
under 32 pixels are skipped. Our archives hold 0.66 to 0.67 of the DDS size today (measured
on both games); upscaled files may do a little worse.

| Tier | Rule (long side) | Textures (FNV / DLC / FO3 / DLC) | FNV | FNV DLC | FO3 | FO3 DLC |
|---|---|---|---|---|---|---|
| A | up to 256: 4x; 512: 2x | 4,470 / 3,590 / 2,436 / 751 | 7.4 GB | 4.3 GB | 4.4 GB | 1.2 GB |
| B | up to 1024: 2x | 5,636 / 4,604 / 3,052 / 1,294 | 12.4 GB | 9.0 GB | 6.8 GB | 5.0 GB |
| C, #114's example | up to 256: 4x; 512 and 1024: 2x | as B | 14.8 GB | 10.4 GB | 8.1 GB | 5.3 GB |
| D | 4x, no side over 2048 | as B | 27.6 GB | 17.8 GB | 16.2 GB | 7.7 GB |
| E | 4x, no side over 4096 | 5,648 / 4,617 / 3,054 / 1,303 | 50.0 GB | 36.2 GB | 27.3 GB | 20.1 GB |

Keeping BC1 where the source is BC1 takes 8 to 23% off, by tier and game.

### <a id="vram"></a>Video memory

Every texture the placed models of a 5 by 5 cell block name, all at full size (measured from
the references and meshes). People, land textures, LOD and the game's own buffers come on top.

| Place | Now | A | B | C | D | E |
|---|---|---|---|---|---|---|
| WastelandNV, middle block | 54 MB | 231 | 271 | 325 | 743 | 1,094 |
| WastelandNV, worst block | 137 MB | 488 | 621 | 715 | 1,620 | 2,506 |
| The Strip, worst block | 102 MB | 458 | 535 | 671 | 1,376 | 2,142 |
| FNV interiors, worst | 159 MB | 609 | 767 | 933 | 1,851 | 3,059 |
| Capital Wasteland, worst block | 192 MB | 775 | 864 | 1,092 | 2,232 | 3,468 |

A to C are safe on an 8 GB card and D is likely to be; E is not worth its cost (guess, from
these figures). Our archives store each texture as one piece so the game never drops its top
mip ([why](fo4_spikes.md#spike-4-exterior)). An upscaled texture has a mip to spare, so it can
go back to vanilla's several pieces and let the game stream it ([step 6](#steps)).

### <a id="time"></a>Time (estimate)

Basis: the trainer's [published benchmark](https://github.com/the-database/traiNNer-redux/blob/master/docs/source/benchmarks.md)
of a 640x480 input at 4x on an RTX 4090 in PyTorch, times our input pixels. 2x is the 4x
result halved, so B, C and D take the same model time. A texture with alpha adds a second pass.
Then ×3 for a slower card, DirectML and tile overlap; the ×3 is a **guess**. Nothing was run here.

| Model | Benchmark, memory | FNV, tier B: 2,596 million pixels | With ×3 | All four sets, with ×3 |
|---|---|---|---|---|
| SPAN | 0.012 s, 0.65 GB | 2 min | 5 min | 15 min |
| RealPLKSR (dysample) | 0.17 s, 2.2 GB | 25 min | 1¼ h | 3½ h |
| DAT2 | 3.5 s, 3.9 GB | 8 h | 1 day | 3 days |

- Encoding is minor: 0.24 s (BC1) or 0.53 s (BC5) for a 2048 texture with mips and 0.16 s to
  compress it, on one core (measured). FNV at tier B is about 2 minutes on 15 cores. BC7 has
  no encoder here and would be slower.
- On a processor alone expect tens of times longer (guess): hours for SPAN, days for the others.

## <a id="packs"></a>The cheaper route: texture packs

**Does it already work?** From the command line, yes, for unpacked packs:
`fo4_import.pipeline.overlay` converts a pack into its own mod with an empty ESL, copies only
textures the named plugins ship, remakes specular maps from replaced normal maps and
masks, and [mends premultiplied color](fo4_plugin_layout.md#premultiplied-replacers). It built
NVTUP with NVMIM on 2026-11-10. That page still says "not played"; the
[dev log](dev_log.md) records one session with the whole mod list.

**What was missing** (all three built 2026-12-25: [app](fo4_gui.md#texture-packs),
[overlays](fo4_plugin_layout.md#asset-overlays)):

1. **The app has no page for it** (no mention under `fo4_import/app/`).
2. **It reads folders only,** not a pack's `.bsa`.
3. **Fallout 3 needs a picture check.** NVTUP shares a path with 1,406 of Fallout3's 1,656
   diffuse maps and 459 of its DLCs' 709. Of the 1,403 Fallout3 files FNV also has, 1,379 show the same
   picture (mean difference under 3 of 255) and **24 do not**, such as
   `architecture/urban/utilitypole01.dds`. Copied blindly, those 24 would be wrong.
   *Corrected when built:* some of them, `utilitypole01.dds` included, differ only in color
   under clear alpha. Compared by what shows, 15 textures of Fallout 3 and its DLC are left
   out ([measured](fo4_plugin_layout.md#other-picture)).

| | Pack (NVTUP 2.0) | Our upscaler |
|---|---|---|
| FNV diffuse and landscape | 3,223 of 3,223 | same files, no hand checking |
| Normal maps | 0 of 2,438 | 2,430 |
| Fallout 3 diffuse and landscape | 1,382 of 1,656 with the check | all worth doing |
| Mods' own textures | no | yes |
| Size, FNV | 12.1 GB for diffuse alone | 12.4 GB with normal and specular (B) |
| Worst WastelandNV block | 821 MB | 621 MB (B) |
| User's work | download it | wait, needs a GPU |
| New code and support | small | large |

Both together (the pack, plus our normal and specular maps at B) come to 1,057 MB in the worst
WastelandNV block. Our part is then 5.7 GB for FNV.

### <a id="bump-packs"></a>A pack for the normal maps: Charge's

NVTUP's author points to Charge's FNV HD Texture Packs
([66368](https://www.nexusmods.com/newvegas/mods/66368)) for them. Measured
2027-01-01, its Clutter 2X and Architecture 2X (2.2 GB to download, 1.45 GB of normal maps):

- **Same picture.** They hold 1,287 of the 2,047 normal maps New Vegas's placed
  objects use, each at twice the size. Of the 1,077 that are not near flat, 1,072
  follow ours over 0.8 (correlation of the slopes at our size), at 0.99 of our
  strength; two, the reloading bench's, are other pictures, and their shine is ours within 0.3 of 255.
- **A small gain.** Beside NVTUP alone on nine objects close up, edges, seams and
  cracks are a little crisper and nothing looks invented; from a few steps away
  it is hard to see.
- The 4x set in the Nuclear Sunset list is no substitute: 57% of a sample of 161
  show another picture than New Vegas's.
- **Measuring trap:** shrink a normal map without its alpha. Pillow weighs the
  color by the alpha (here the shine), and a third of these maps then looked like
  other pictures.

We never ship or fetch a pack; the user downloads it. NVTUP's permission page could not be
read here, and nothing in this plan depends on it.

## <a id="design"></a>Design of the upscaler

### Where it sits

A new command, `fo4_import.pipeline.upscale`, run after the plugin builds, like
[the LOD bake](fo4_terrain_lod_plan.md#p5):

```
built plugins' texture lists -> choose -> model -> derive -> encode -> F3NV - Upscaled (empty ESL + BA2)
        (overlay.shipped)       rules     cache                         stage_texture, pack_textures
```

It is **not** a hook in `stage_texture` or `copy_texture`. There it would put a GPU inside
every build, make a build's bytes depend on the machine, and make LOD worse
([below](#derived)). As an overlay, turning it off means unticking a mod.

### <a id="determinism"></a>FormIDs and repeatable builds

- **FormIDs:** the ESL has no records, so nothing can move. Plugins, meshes and materials are
  never opened for writing.
- **GPU output differs between machines.** ONNX Runtime publishes no promise of identical
  results that we found, and a [DirectML report](https://github.com/microsoft/DirectML/issues/362)
  shows one GPU matching the processor within 1e-5 and another diverging. So the promise becomes:
  1. Plugins and base archives stay byte-reproducible, as now.
  2. The upscaled archive is repeatable **on one machine while its cache is kept**.
  3. It is never published, shared or compared by bytes; tests check size, format and
     closeness to the source.
- **Cache key** (`work_cache.versioned`, whose version is bumped by hand): source bytes, the
  model file's SHA-256, scale and cap, wrap mode, output format. The GPU, driver and runtime
  version stay **out**, so a driver update doesn't redo hours of work. They are written to the
  build stamp for bug reports.
- **Cache folder:** its own, outside `work`. `prune()` deletes work entries unused for 14 days,
  too soon for hours of GPU time. The app shows its size and a delete button.

### <a id="wins"></a>What wins over what

1. The user's packs. The command takes the same list of packs as the overlay command and skips every path
   they hold, and their overlay loads after ours.
2. A converted mod's own texture. Our ESL must load before mods' plugins. That a mod's archive
   then wins over an ESL's is **not verified**; step 5 checks it.
3. Ours.
4. The converted original.

### <a id="derived"></a>Textures made from other textures

| Made from | What happens |
|---|---|
| Specular map (`_s`, from a normal map's alpha) | Made again from the upscaled alpha through `spec_image`, for every glossiness the build ships. It takes any image Pillow reads, as `lod_atlas._images` already uses it |
| Reflection mask (`_env_s`, from `_m`), baked glow | Left at the original size: UVs don't depend on size. Only 19 shipped masks |
| Face, body and race skins | Left. They blend into Fallout 4's own textures |
| Object LOD atlas | **Must read the originals.** `lod_atlas.tiles` drops any texture over 512 pixels (1024 in `ultra`), so an upscaled source would fall off the atlas |
| Terrain LOD | Left: no gain ([above](#corrections)) |

So the upscaled files never go into `F3NV_OVERLAYS`, which the LOD bake also reads.

### <a id="rules"></a>Rules by texture kind

- **Diffuse:** decode the top mip, upscale RGB, shrink to the tier's size, then match the
  source's low-frequency color so nothing shifts hue. BC1 stays BC1 at first; BC7 is
  [decision 4](#decisions).
- **Alpha:** upscaled on its own as gray. For alpha-tested materials, keep the share of texels
  above the threshold equal to the source's, so fences and leaves don't thicken. Color under
  clear alpha is filled from its neighbors before upscaling. `encode_dds` already filters color
  and alpha apart in the mips.
- **Normal maps:** never the diffuse model. Take red and green only, upscale, rebuild
  `z = sqrt(1 - x² - y²)`, normalize, write BC5. The candidate is
  [Normal RG0 BC1](https://github.com/RunDevelopment/ESRGAN-models) (repository CC-BY-4.0;
  [OpenModelDB](https://openmodeldb.info/models/4x-Normal-RG0-BC1) says CC0-1.0, so ask or
  credit it). A plain bicubic resize is the control: if the model doesn't clearly beat it, normal
  maps are dropped, because Fallout 4 already filters them that way for nothing.
- **Tiling:** pad with wrapped texels and crop when the shape's authored clamp mode wraps and its
  UVs pass 0 to 1; land textures always. Otherwise pad by repeating the edge. `lod_atlas.uv_ranges`
  already reads UV ranges. Tiles inside one image overlap the same way.
- **Left out:** the "no" rows of the [census](#census), sides under 32, solid colors, and any
  path a user lists.

### <a id="models"></a>Models

| Model | License | Trained on | File |
|---|---|---|---|
| [PBRify SPAN V4](https://openmodeldb.info/models/4x-PBRify-UpscalerSPANV4) | CC0-1.0 | ambientCG, UltraSharpV2 | 9 MB |
| [PBRify RPLKSRd V3](https://github.com/Kim2091/Kim2091-Models/releases/tag/4x-PBRify_RPLKSRd_V3) | CC0-1.0 | PolyHaven, **FreePBR**, ambientCG, UltraSharpV2 | 30 MB |
| [PBRify DAT2 V1](https://github.com/Kim2091/Kim2091-Models/releases/tag/4x-PBRify_UpscalerDAT2_V1) | CC0-1.0 | ambientCG, PolyHaven | 140 MB |
| [PBRify V4 (DAT2)](https://github.com/Kim2091/Kim2091-Models/releases/tag/4x-PBRify_UpscalerV4) | CC0-1.0 | "custom", from DAT2 V1 | 140 MB |

All were trained to undo DXT1 damage on game textures, which is our case. The trial compares
SPAN, RPLKSRd and DAT2. PBRify's normal, roughness and height models guess from color; FO3 and
FNV have authored normal maps, so they are not used. UltraSharpV2's license could not be read.

**Shipping weights:** we export ONNX once on a developer machine and attach it to a
release of ours, with its license and SHA-256. The app downloads it on first use and checks the
hash. Weights stay out of git and the 12 MB release zip.

### <a id="runtime"></a>Runtime

| Choice | Python 3.14 wheel | Notes |
|---|---|---|
| [`onnxruntime-directml`](https://pypi.org/project/onnxruntime-directml/) 1.24.4 | yes, 25.6 MB, MIT | Any DirectX 12 GPU, one package. Maintenance only |
| [`onnxruntime-windowsml`](https://pypi.org/project/onnxruntime-windowsml/) with [`windowsml`](https://pypi.org/project/windowsml/) | yes, 26.7 MB + 0.5 MB | The successor. [Still includes DirectML](https://learn.microsoft.com/en-us/windows/ai/new-windows-ml/supported-execution-providers), as legacy; makers' faster providers need Windows 11 24H2. `windowsml` is under Microsoft's own terms, and the [guide](https://learn.microsoft.com/en-us/windows/ai/new-windows-ml/get-started) lists Python 3.10 to 3.13 only |
| [`onnxruntime-webgpu`](https://pypi.org/project/onnxruntime-webgpu/) 1.27 | yes, 28.0 MB, MIT | Also Linux. Newer, untried here |

**Pick `onnxruntime-directml`,** behind one function that opens a session, so a move is one
file. The API is the same in all three. It installs only when the user turns the option on, from
its own requirements file. DirectML needs memory patterns off, sequential runs, and
[one thread per session](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html).

### <a id="failures"></a>When something goes wrong

| Failure | What happens |
|---|---|
| No usable GPU | Say so with an estimate; run on the processor only if the user asks, SPAN only |
| Out of GPU memory | Halve the tile, down to 128, then skip that texture and count it |
| Driver reset or crash | Finished textures are cached; the next run carries on |
| A GPU gives wrong pictures | One test image is checked against the processor before the run. Each result, shrunk back, must stay near its source, or it is skipped and counted |
| Download fails or hash differs | Stop before any work; nothing is written |
| Disk fills | Estimate first, from the census; refuse below that plus a margin |

## <a id="files"></a>Files to change

| File | Change |
|---|---|
| `fo4_import/pipeline/overlay.py` | Read packs from `.bsa`; skip a texture whose original is another picture; share its choose, stage and pack parts |
| `fo4_import/app/stages.py`, `convert_view.py`, `settings.py` | An optional "Texture packs" stage; later an "Upscale textures" stage with tier and model |
| `fo4_import/pipeline/upscale.py` (new) | The command: choose, run, derive, stage, pack |
| `fo4_import/texture_upscale/` (new) | `rules.py` (tier, role, wrap), `model.py` (session, tiles), `maps.py` (color, alpha, normals) |
| `fo4_import/base/ba2_textures.py` | Optional: several pieces per texture |
| `fo4_import/base/dds_encode.py`, `native/src/` | Optional: BC7 |
| `fo4_import/pipeline/build_plan.py` | Know the new command, as it knows the overlay |
| `requirements-upscale.txt` (new), `NOTICE`, `README.md` | The optional package and the credits |

## <a id="steps"></a>Steps

Each is tested by itself, and each can be the last.

1. **Judge quality first (S, no converter code). [Run](#trial) 2026-12-25, not in game.** Pick about 40 textures that show in Doc
   Mitchell's house and Goodsprings: wood, metal, cloth, signs with text, leaves, a land
   texture, and 12 normal maps. Upscale them with SPAN, RPLKSRd and DAT2 in an existing tool
   such as chaiNNer. Make one sheet with the original, bicubic, the pack's version and each
   model, plus normal maps lit from the side. Then put the best set through today's overlay
   command and look in game.
   *Go on only if* the user prefers a model to the pack, or its normal maps to bicubic.
   Needs the user's OK to download the models.
2. **Packs in the app (M). Built 2026-12-25, not played.** The stage, `.bsa` reading, the picture check. *Test:* a tiny pack
   with one good, one premultiplied, one different-picture and one unshipped file; a count
   against the 24. **Worth doing whatever step 1 says.**
3. **Rules without a model (S).** Choose, tiers and skips, with a dry run printing count, size
   and time. *Test:* matches the census; pack paths are skipped.
4. **Model and maps (M).** Session, tiles, wrap, alpha, normals, cache. *Test* with a stand-in
   model that repeats pixels: a wrapped texture has no seam, alpha share is kept, normals have
   length 1, a second run does no model work.
5. **The command and app stage (M).** *Test:* no plugin or base archive byte changes, the ESL has
   no records, a stopped run carries on. In game: load order against a pack and a mod.
6. **Streaming and BC7 (M, optional).** Only if step 5 shows banding or memory trouble.

## <a id="costs"></a>Costs

- **Work:** steps 1 and 2 are a small and a medium change; 3 to 5 are about three times step 2
  (guess).
- **User's disk:** the archive (about 8 to 11 GB for FNV at B), the cache at about the same, and
  about 100 MB of packages and weights.
- **Upkeep:** GPU and driver reports from users, and a runtime move when DirectML goes.

## <a id="risks"></a>Risks

- **Normal maps may not improve.** The model is from 2022 and saw 577 images. Step 1 decides.
- **Two textures drift apart:** a sharp diffuse over a soft normal map can look flat or noisy.
- **Text on signs** can come out misspelled. Signs go on the skip list if step 1 shows it.
- **Baked shadows and DXT blocks** can be sharpened rather than removed.
- **Weights' license:** CC0 on the file doesn't settle what it was trained on
  ([decision 3](#decisions)).
- **Load order** between our ESL and mods is unproven until step 5.

## <a id="builds"></a>Builds needed

- **No plugin rebuild, for any step.** No face, script, LOD or DLL work either.
- Steps 1 and 2: one overlay build per pack, started by the user.
- Step 5: one upscale run per game, started by the user after the game and its DLC. Run it again
  when `build_plan` says a plugin's texture list changed; the cache makes that short.

## <a id="decisions"></a>Decisions for the user

1. **Packs first, the upscaler only if the trial earns it.** Decided 2026-12-25: packs go in
   the app, and after the [trial](#trial) no upscaler. Decisions 3 to 5 fall away with it.
2. **Download the models and chaiNNer for the trial.** Decided 2026-12-25: yes, on one machine.
3. **Is a model with FreePBR in its training acceptable?** Recommended: no. Ship SPAN V4 or DAT2
   V1, and ask the author about UltraSharpV2; use RPLKSRd only for comparison.
4. **BC7 or the source's BC1?** Recommended: BC1 first. BC7 doubles those files and needs a new
   encoder ([bc7enc](https://github.com/richgel999/bc7enc_rdo), MIT or public domain, built like
   `f3_bc1`).
5. **Default tier?** Recommended: B, with A for small cards. No D or E.
6. **Fallout 3 from a New Vegas pack?** Recommended: yes, with the picture check.
