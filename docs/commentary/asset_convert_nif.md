# asset_convert/nif/nif_converter.py — NIF conversion

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/nif/nif_converter.py`, `asset_convert/nif/sse_nif.py`, `asset_convert/nif/pyffi_monkey_patch.py`, `asset_convert/sources/skyrim_assets.py`

## Asset Pipeline
<a id="asset-pipeline"></a>

The `-ExtractAssets` flag triggers BSA extraction and mesh conversion:

1. **BSA Extraction** — Uses `bsab.exe` (from external/fnv-to-fo4/bin/bsab/) to extract meshes and textures from Oblivion BSA archives
2. **Mesh Conversion** — Uses PyFFI-based NIFConverter (from external/NIFConverter/) to convert Oblivion NIF 20.0.0.4/5 → Skyrim NIF 20.2.0.7
3. **Texture Copy** — DXT textures from Oblivion are compatible with Skyrim; copied as-is under `tes4\` namespace
   - **Path rewriting (`rewrite_tex_path`) must normalize separators FIRST** (fixed 2026-07-27). Oblivion NIFs mix `/` and `\`, sometimes in one file. Testing only for a backslash `'textures\'` prefix let `textures/lowres/foo.dds` fall through and come out as `Textures\tes4\textures/lowres/foo.dds` — a path resolving to nothing, so the mesh renders untextured and the LOD tiles built from it reference 100 nonexistent textures. 96 Morrowind_ob source NIFs hit this; **zero Oblivion.esm ones**, which is why it stayed hidden.
   - `textures\lowres\` is an Oblivion **_far.nif authoring convention** for low-res LOD copies (pyffi ships a `modify_texturepathlowres` spell writing exactly this prefix, documented "used mainly for making _far.nifs"). The segment is **kept** when its source file exists and falls back to the full-res twin otherwise — see lowres textures. The rewrite always prefixes, even a path whose first folder already spells the namespace: Nehrim authors a `Nehrim\` folder, and the asset copy writes it under `nehrim\nehrim\` (see [per-game asset namespace](asset_convert_texture.md#per-game-asset-namespace)).
4. **BSA Repacking** — Not yet automated. Use BSArch.exe or Skyrim CK Archive tool.

### <a id="skip-paths-fixtures"></a>Skipped folders still convert what a placed record names

**Code:** `SKIP_PATHS` and `_collect_nifs` in `asset_convert/nif/nif_batch.py`

The batch skips every mesh under `menus`, `creatures` or `characters`: creatures
and characters have their own stages, which convert only what CREA, NPC_, RACE
and HAIR use and write it under `actors\` or the hair folder. A static or
activator can name one of those meshes as its OWN model, and then nothing wrote
the path its record points at, so it was invisible. Measured on the exports:
Nehrim 15 ACTI + 23 STAT, Oblivion 6 ACTI + 23 STAT -- the Endgame effect meshes
(`Creatures\Endgame\Spawn.NIF`, `Transformation.NIF`, `Destruction.NIF` ...) that
Nehrim's MQ14/MQ34 explosions reuse, `LucienLachanceDead.NIF`, hanging chickens,
`Characters\RaceTextures*.NIF`.

A skipped-folder mesh now converts when a placed-fixture record
(`fixture_plan.FIXTURE_TYPES`: STAT, ACTI, LIGH, CONT, DOOR) names it, into the
normal `meshes\<ns>\creatures\...` path the record already carries.

**Worn items too** (`_named_by_records`). Fallout 3 keeps 19 ARMO models under
`characters\`: every pair of glasses (`GlassesReadingChild` on a birthday-party
kid), the powdered wig and the Pip-Boy glove (`characters\_male\
lefthandpipboyglove.nif`, handed to the player at the party). The hair stage
converts HAIR records only, into `__f`-suffixed files, so these ARMOs named
nothing and rendered as the missing-mesh marker. A mesh the wearable plan
names now converts like any other armor, with the plan's weight variants.
They do not join the fixture set: that set also drops collision, which an
item keeps.

## NIF particle system conversion
<a id="nif-particle-system-conversion"></a>
- **🛑 `NiFlipController` INSIDE A SEQUENCE was the actual `oblivionarchgate01` red triangle (fixed 2026-08-09, THIRD red-triangle cause)**: the property-side flip handler only sees a `NiFlipController` hanging off a geometry's `NiTexturingProperty`; one referenced from a **`NiControllerSequence` controlled block** never reaches it, so the block stayed in the file and kept **121 `NiSourceTexture` frames** alive with it. A sequence stores its controller type as a **string the engine instantiates BY NAME**, so an Oblivion-only type there rejects the whole NIF. Vanilla census (~8,300 meshes): `NiFlipController` and `NiSourceTexture` appear **ZERO** times. Affected exactly 9 of 11,693 output meshes — all four Oblivion gates, three magiceffects, `creatures/endgame/battle`, `health_bar01`. **DROP the entry, don't retarget it**: the flip-book is already fully converted geometry-side into a `*_flip.dds` frame-strip atlas driven by a `BSEffectShaderPropertyFloatController` stepping U Offset (verified: all 5 flip nodes keep their atlas + 16/75/30 stepped keys), so the sequence entry is a pure duplicate. Also added `_VANILLA_SEQ_CONTROLLERS`, a whitelist backstop dropping **any** controller type vanilla never puts in a sequence — every other handler there is type-by-type, so the next Oblivion-only controller would have shipped broken the same way. **Diagnosis method that actually worked**: pyffi parses these files happily (it is far more tolerant than the engine) — use the header/block-size verifier (`_verify_block_structure` in `tests/test_asset_convert.py`) or `tools/nif/nif_block_scan.py --has NiSourceTexture`, which showed 121 structural errors where pyffi showed none. **Caveat when sweeping with that verifier: the 112-byte `BSLightingShaderProperty` variant is VANILLA-LEGAL** (1,876 occurrences in `references/Skyrim Meshes`) and is a gap in the verifier, not a defect — exclude it or you get 340 false positives.
- **A lighting shader over UV-LESS geometry (fixed 2026-08-09, same session — real defect, but NOT the red-triangle cause)**: this was fixed first on the theory that it caused the red triangle; it did not (the user re-tested and the triangle remained — the mesh was failing to LOAD, which is the `NiFlipController` bug above, and a malformed shader would garble a shape rather than replace it with the placeholder). Keep the fix — the state is still vanilla-impossible — but do not credit it with the red triangle. 12 shapes shipped a `BSLightingShaderProperty` over geometry with `num_uv_sets == 0` and no tangents. That shader *always* samples a diffuse texcoord and reads the tangent basis for its normal map, so with neither stream present it reads past the vertex buffer and renders as an untextured red shard. These are Oblivion **helper volumes** (particle emitter sources, spawn/effect proxies) that Oblivion hides with **bit 0 of the node flags**, but `process_geometry` did `ts.flags = NIF_FLAGS`, clobbering the authored hidden bit and un-hiding every one of them. Two earlier narrow workarounds existed for this same clobber — the `EditorMarker` name-prefix strip and the `NiPSysMeshEmitter.emitter_meshes` hiding pass — and **neither reaches a helper the emitter does not link**, which is why these survived. Three fixes: (1) preserve the authored hidden bit in `process_geometry`; (2) `_apply_rest_visibility` only read *keyframed* interpolators and so skipped every **data-less `NiBoolInterpolator`**, whose constant `bool_value` IS the rest state — this mesh drives all 30+ vis-controlled nodes that way, so the meteors/tendrils rendered from cell load; (3) a final safety net that strips the shader and hides any shape still left lit-but-UV-less. **Vanilla census (373 shapes, `references/Skyrim Meshes`): ZERO pair a lighting shader with 0 UV sets** — the 54 UV-less vanilla shapes are either `BSEffectShaderProperty` (45; that shader needs no tangents) or carry no shader at all (9, 8 of them hidden). Detect with a converted-output scan for `num_uv_sets == 0` + `BSLightingShaderProperty`; 0 after the fix. The same fix also cleared `obliviongate_simple` (10), `obliviongate_forming` (9) and `oblivionwargateani02` (6) untargeted, so treat any lit UV-less shape as this bug rather than patching the mesh. **Lesson for the next session: "renders as a red triangle" means the engine REJECTED THE FILE AT LOAD — go straight to block-level structural validation, not to shader/geometry inspection.** A shader or vertex-stream defect garbles a shape; only a load failure substitutes the placeholder.
- **`NiPSysMeshEmitter.emitter_meshes` is a SECOND link to geometry and must be remapped when NiTriStrips→NiTriShape (fixed 2026-07-27, the RED-TRIANGLE bug)**: `se11sheopooffx.nif`, `se01waitingroomwalls.nif` and `palacefont01.nif` rendered as Skyrim's red missing-mesh placeholder — the engine failed the whole NIF at load. `walk_node` converts strips by writing the replacement back into the **parent's `children` array**, but a mesh emitter references its source geometry through `emitter_meshes`, which is not a children array and was never rewritten. The orphaned `NiTriStrips` stayed reachable through that link, so PyFFI happily re-serialized it, leaving raw Oblivion strips in a Skyrim file. **Skyrim has no NiTriStrips renderer** (vanilla census: **107/107** emitter meshes across all 256 `NiPSysMeshEmitter` blocks are `NiTriShape`; the 21 stray NiTriStrips in the whole vanilla tree are all `bhkNiTriStripsShape` collision), so the load fails outright. Fix: extend the existing `_block_map` fixup (which already repaired `NiDefaultAVObjectPalette`) to walk every `NiPSysMeshEmitter` and remap each `emitter_meshes[i]`. Detect it with a converted-output scan for surviving `NiTriStrips`, or for emitter meshes whose class is not NiTriShape — both are 0 after the fix. **The particle CONVERSION itself was never at fault here** — fire and other psys meshes were always fine; this is purely a dangling-reference bug in the strips rewrite, so look for the second link rather than re-auditing the modifier chain.
- **BSXFlags bit 0 (Animated) is REQUIRED or particles NEVER TICK — THE final fire-invisibility root cause (fixed 2026-07-05)**: without BSX bit 0x01 on the root, the engine never updates the mesh's time controllers, so emitters never fire — the file is perfectly valid but the fire is invisible. Census: **399/400 vanilla particle meshes set bit 0** (sole exception: a trailer camera rig); collisionless particle meshes use plain BSX=1 (also 0x201/0x221 with external-emit/editor bits). Two converter gaps caused this: `_add_bsx_flags` (a) early-returned when the root had NO collision (fireopensmall loses its collision → no BSXFlags at all), and (b) detected "animated" only via NiControllerManager on the ROOT — particle controllers live on the NiParticleSystem, so even collision-bearing fire got 0x82 static. Fix: `_tree_is_animated()` (any NiParticleSystem, or any block with a controller, anywhere in the tree) → collisionless+animated gets BSX=1; collision values get bit 0 OR'd in (0x82→0x83, 0xC2→0xC3 — both appear in vanilla census); `_convert_flame_nodes` now CREATES a BSXFlags(=0x10) when the root has none (fake candles without collision previously lost the AddonNode bit). All the fixes below were necessary too, but this was the last blocker: the earlier gravity_object fix repaired the SIM, this makes the engine RUN it. (fixed 2026-07-05, `_skyrimize_modifiers`)**: the SSE particle engine does NOT drive Oblivion-era `NiPSysGrowFadeModifier` (scale) or `NiPSysColorModifier` (color) even though they're valid block types — particles spawn at scale 0 / alpha 0 = invisible. Convert them to the BS* equivalents the engine actually processes, matching a working vanilla fire (`references\Skyrim Meshes\...\slighthousefire.nif` Fireball): **NiPSysGrowFadeModifier → BSPSysScaleModifier** (60-entry scale ramp, grow-in/hold/fade-out, peak ~1.0 taper to 0.1); **NiPSysColorModifier → BSPSysSimpleColorModifier** (fade_in/out % + 3 Color4s). **Inject BSPSysLODModifier** — it's in 498/498 vanilla particle meshes (LOD begin/end/emit-scale/size = 0.033/0.233/0.2/1.0); without it the system culls at all distances. Keep emitter/spawn/rotation/gravity/position/bound-update/age-death as-is. Set NiPSysModifier `order` to vanilla bands: AgeDeath=0, LOD=1, Emitter/Spawn=1000, SimpleColor/Rotation/SubTex/Scale=3000, Gravity=4000, Position=6000, BoundUpdate=7000 (engine processes in ascending order). Set Name/Target(=the NiParticleSystem)/Active on every modifier.
- **Particle shader** (BSEffectShaderProperty): flags1 = `z_buffer_test` + `soft_effect` (see the FX brightness/soft-fade entry below — the earlier "NOT soft_effect" note was drawn from fire meshes only and did not hold for the blended FX population), flags2 = `vertex_colors` ONLY, `emissive_multiple`=**1.0** with emissive_color taken from the source `NiMaterialProperty` (was a blanket 1.5, which over-brightened every non-fire system), texture_clamp_mode=**0xFF03** (u32 packs clamp 3 in the low byte + Lighting Influence 0xFF in byte 1 — every vanilla fire uses 65283, not 3). Always attach a NiAlphaProperty flags=0x100d (additive SRC_ALPHA/ONE) — vanilla particles always have one (campfire01burning uses 0x10ed/threshold 128 standard blending; source alpha is passed through when present).
- **NiBillboardNode root scrambles particle emission → invisible (fixed 2026-07-05; quad re-billboarding added same day)**: Oblivion fire/effect NIFs have a `NiBillboardNode` ROOT (to face the 2D fire quads at the camera) with the particle-system emitters nested UNDER it. A NiBillboardNode re-orients its entire subtree to face the camera every frame; a world-space emitter under it emits into a spinning frame → particles fly off-screen / the system renders nowhere. Vanilla Skyrim keeps particle emitters under a PLAIN NiNode (`slighthousefire.nif`: BSFadeNode→NiNode "Fireball-Emitter"→NiParticleSystem). Fix in nif_converter Pass (root handling): if a NiBillboardNode root's subtree contains any NiParticleSystem, DEMOTE the root to a plain NiNode (copy name/transform/children/extradata/controller) — **but wrap each direct GEOMETRY child (the flat fire quads) in a fresh child NiBillboardNode carrying the source root's billboard_mode** (vanilla campfire01burning pattern: BSFadeNode → NiBillboardNode "Plane05" → NiTriShape). A plain demote leaves the quads fixed-facing = edge-on/backfacing from most in-game angles = fires look invisible (while NifSkope's default camera happens to face them). Emitter/marker child nodes stay unwrapped. Non-particle billboard roots keep the whole-root wrap. **BILLBOARD AXIS CONVENTION (the final fire-quad invisibility fix, 2026-07-05)**: Oblivion mode-1 (ROTATE_ABOUT_UP) keeps local **+Y up / +Z at camera**; Skyrim mode-1 keeps local **+Z up / ±Y at camera**. Fire quads are authored flat in local XY (height along +Y) with IDENTITY transforms — correct under Oblivion's convention, but under Skyrim's an identity-rotation billboard leaves the quad LYING FLAT spinning about Z (edge-on from every standing viewpoint = invisible). The wrapper NiBillboardNode must carry vanilla's **−90°-about-X** static rotation `[[1,0,0],[0,0,1],[0,−1,0]]` (maps local Y→world Z; byte-identical to vanilla campfire01burning "Plane05"). Diagnosed by comparing vanilla billboard-node rotations (non-identity!) vs quad vert planes (both games author quads flat in XY).
- **EditorMarker geometry must be STRIPPED** (`walk_node`): Oblivion hides its editor-marker meshes (the pyramid in fire NIFs) via the node hidden flag, which our conversion clobbers with NIF_FLAGS (visible) — the marker then renders in game as an untextured BLACK PYRAMID (this was the mysterious "black pyramid" at placeatme'd fires; at world-placed fires it sat underground). Vanilla Skyrim ships no editor-marker geometry in these objects.
- **NiAlphaProperty must NOT be shared between particle systems**: Oblivion sources share one alpha block across several PS; vanilla Skyrim always pairs each PS with its own shader+alpha. `_convert_particle_system` clones the source alpha per PS.
- **NifSkope's "animate" option is NOT a valid diagnostic for Skyrim particle chains**: NifSkope 2.0.dev7 only registers the OLD `NiParticleSystemController`/`NiBSPArrayController` for particles (glparticles.cpp) and `BSEffectShaderPropertyFloat/ColorController` for effect shaders — it completely ignores `NiPSysEmitterCtlr`/`NiPSysUpdateCtlr`. A perfectly-authored Skyrim PSys NIF shows "No Animations in this NIF"; vanilla campfire only gets an animate option from its shader controllers on the glow quads.
- **UV SCALE (0,0) = INVISIBLE — THE fire-invisibility ENDGAME bug (fixed 2026-07-05)**: PyFFI's fresh `BSEffectShaderProperty` defaults `uv_scale` to **(0,0)** (vanilla: offset (0,0), scale **(1,1)**). Scale 0 collapses EVERY UV to the texture's top-left texel — transparent on flame textures — so all effect-shader geometry (particles AND quads) rendered fully transparent while being structurally perfect: sim ran (crash proved it), every block census-clean, texture valid. Diagnosed via A/B matrix: vanilla-structure+our-texture visible, our-structure+vanilla-texture invisible → field-by-field shader diff caught the one field never printed. ALWAYS set uv_offset(0,0)+uv_scale(1,1) on any PyFFI-created shader property; regression test asserts non-zero scale on every effect shader.
- **NiFlipController is dead in Skyrim (0/17,216 vanilla) — converted to atlas + float controller (2026-07-05, `asset_convert/nif/flipbook.py`)**: Oblivion animates fire quads by flipping the diffuse per frame. Conversion: decode the N frame DDSes (DXT1/3/5 → BGRA), compose a horizontal strip atlas padded to POT frame count (uncompressed BGRA32 DDS, written into the output textures tree beside `\meshes\`), set `uv_scale.u = 1/N_pad`, and drive `BSEffectShaderPropertyFloatController` (flags 0x48, var **6 = U Offset**, `NiFloatData` keys mode **5 = CONST** at k·delta → k/N_pad; delta from `NiFlipController.delta`, fallback cycle/N or 1/15s). Planned in `process_geometry` (validates source frames via `resolve_source_texture` — maps the rewritten tes4 path back to the export textures tree), built in `convert_nif` (knows dst tree). NifSkope animates it too (its EffectFloatController is supported — NifSkope "no animate option" on PSys-only NIFs is normal, but flip-book quads DO animate there now). Fallback on unresolvable frames: static first frame.
- **NiTextureTransformController → BS*ShaderPropertyFloatController (2026-07-21, `_collect_tex_transform_ctrls`/`_attach_tex_transform_ctrls`)**: Oblivion scrolls/scales UVs (waterfalls, lava, Oblivion gates, sunbeams — 61 Nehrim meshes, 127 controllers) with a `NiTextureTransformController` hosted on `NiTexturingProperty`. Conversion DELETES `NiTexturingProperty`, so the animation was silently lost and e.g. `landscapewaterfall02.nif` rendered as a frozen texture. Skyrim's equivalent is a shader float controller on the UV offset/scale, chained via `next_controller` — vanilla `fxwaterfallbodytall.nif` drives **V Offset with the same 2-key ramp**, and `fxwaterfallthin512x128.nif` chains U Scale + V Offset + U Offset on one shader. Harvest BEFORE properties are cleared in both `process_geometry` and `_convert_particle_system`, then re-attach to whichever shader was built (Lighting *or* Effect), preserving any flip-book controller already on it at the tail of the chain. The `NiFloatData` is reused as-is — both engines read the curve as a UV offset/scale over time. Mapping (`TransformMember` → Lighting/Effect enum): TRANSLATE_U 0→**20**/**6**, TRANSLATE_V 1→**22**/**8**, SCALE_U 3→**21**/**7**, SCALE_V 4→**23**/**9**. Flags: OR in **0x48** and keep the source cycle bits (0x06) — Oblivion's 0x08 lacks Compute-Scaled-Time so the curve never advances. **Dropped, not faked**: `TT_ROTATE` (2) — neither Skyrim shader exposes a UV rotation float, so 50/127 Nehrim controllers have no equivalent; `NiBlendFloatInterpolator` (46/127, all skull/fireball meshes) — driven by a `NiControllerManager` sequence, no inline keys to translate; and single-key curves (constants, not animation).
- **`BS*ShaderProperty*Controller.Target` must name its shader block — a NULL target is a CTD on cell load (2026-08-01, `_bind_shader_ctrl_target` / `_drop_unbound_shader_controllers`)**: `NiTimeController.Target` is a non-optional back-pointer for this controller family. Census: **15/15 vanilla `BS*ShaderProperty{Color,Float}Controller`s name their own shader block** (Lighting controllers → `BSLightingShaderProperty`, Effect → `BSEffectShaderProperty`); **0 nulls in 150 meshes sampled**. The Oblivion sources we rebuild these from (`NiMaterialColorController`, `NiAlphaController`, `NiTextureTransformController`) target the NiTriShape's *property list*, which has no Skyrim counterpart, so the rebuilt controller was written with `target = None`. Skyrim dereferences it while loading the shader property → `EXCEPTION_ACCESS_VIOLATION`. Crash signature: the faulting frame is the engine's own `BSLightingShaderProperty::LoadBinary` (reached via `LooseFileStream` → `BSResourceNiBinaryStream` → `NiStream`); with Community Shaders installed the return address lands in its `TruePBR.cpp` `BSLightingShaderProperty_LoadBinary` hook, which is a **red herring** — the hook simply calls the original, and the fault is inside it. Fix binds the target in `_match_seq_shader_types` (which already resolves each node's real shader for the Lighting-vs-Effect re-stamp) and drops any entry that still cannot be bound.
- **`"<node>:<index>"` in a sequence string palette means GEOMETRY, not a missing node (2026-08-01, `_retarget_geometry_suffix_entries`)** — the reason a shader-controller target can look unbindable. Oblivion's exporter names a node's geometry children two different ways, and `morroblivionchandilier01.nif`'s `Idle` sequence uses **both at once**:
  ```
  node='CandleSkinny01:0'          NiMaterialColorController   (emissive flicker)
  node='CandleSkinny01'            NiTransformController
  node='CandleSkinny01 NonAccum'   NiTransformController
  ```
  The last two name real `NiNode`s, so **the palette is not stale** — only the `:0` form needs translating. It means "geometry child 0 of `CandleSkinny01`", which after conversion is the shape carrying the `BSLightingShaderProperty` (block-named `Tri Tri Light_Com_Chandelier_01 2 0` under the other convention, `Tri <parent> <index>`). Resolve it by walking the named node's subtree, collecting shader-bearing geometry in tree order, and taking the Nth; then rewrite the entry's `node_name` to that real block name so the engine can re-bind at run time. The source `node_name` bytes are empty — the name lives only in the palette — so none of this is visible unless you resolve the offsets.
  **Do NOT "fix" this by deleting the entry.** That was tried first and is wrong twice over: it silently drops the chandelier's emissive flicker (a faithful conversion must keep it — the curve is 5 keys, 0→3s, and survives byte-identical), and emptying the sequence strands its `NiControllerManager` with **0 sequences**, which the engine dereferences exactly the same way — crash log named `RCX/RDI = NiControllerManager*`, `RAX = 0`, on `BSFadeNode "CandleSkinny01"`. Vanilla census: **0/8 managers have 0 sequences; 0/17 sequences are empty.** This was the Seyda Neen Census & Excise Office CTD — the chandelier is placed **7×** in that one room. *(Pre-existing and NOT part of this fix: 24 empty `Forward`/`Backward` sequences on `morroblivion\flora\*anim.nif` — separate issue, no manager involved.)*
- **Skyrim reads ONE UV set — a second one overruns the engine's vertex buffer (2026-08-01, `_clamp_uv_sets`)**: this was the **Seyda Neen Census & Excise Office CTD**. On disk the u16 **`BS Data Flags`** is a bitfield (`references/nif [version].xml` → `BSGeometryDataFlags`): **low 6 bits = UV-set COUNT** (mask 0x003F), bits 6–11 = Havok Material, **bit 12 (0x1000) = Has Tangents**. PyFFI splits that one field into `num_uv_sets` + `extra_vectors_flags`, which is why `extra_vectors_flags = 16` writes bit 12 — the converter's comment calling it an enum ("0=none, 16=has binormal+tangent") is wrong, it is a bitfield. The count is the **only** thing telling the engine how many `TexCoord` arrays follow the vertex colors, so a mesh that stores **2** sets while `BSLightingShaderProperty` binds 1 leaves the vertex buffer a whole array short: the copy runs past the end of the allocation and faults on a **non-temporal store** — `vmovntdq [rcx+N], ymm` where `rcx` is 32-byte aligned and `rcx+N` is exactly the first byte past a 64 KB page. That alignment signature (`memcpy` ≥4 KB, destination landing precisely on the page boundary) is the tell for a short destination buffer, **not** a bad pointer. Oblivion authors the extra set for detail/overlay passes Skyrim has no slot for; set 0 is the diffuse UVs every shader samples, so the surplus is dropped. Census: **2,233 vanilla shapes carry 0 or 1 UV sets, NEVER 2**; we shipped 2 on 5 meshes, including `morro\f\furnucomutableu05.nif` — the file the crash log named in its `inputFilePath`. Also note `bhkCompressedMeshShapeData` blocks legitimately dwarf these (500 KB+), so "big block" alone is not a signal.
- **A block type with no RTTI in SkyrimSE.exe is a hard CTD — audit with `tools/validate/nif_block_type_audit.py` (2026-08-01)**: `NiStream` constructs each block by looking its type NAME up in a factory registry. If the engine has no such class the slot is never built, and a link to it hands `NiPointer::operator=` a non-NiObject pointer; the engine runs `lock cmpxchg [ptr-0x10]` on the "refcount", which lands in **read-only `.rdata`** → `EXCEPTION_ACCESS_VIOLATION` while loading the mesh. No Papyrus trace, and **invisible to PyFFI**, which reads and writes the dead block happily. Diagnosis route (all three tools were essential): `tools/disasm/address_lib.py --log <crash>` to translate the Steam-build stack into GOG RVAs, `tools/disasm/x64_disasm.py --disasm` to read the faulting function, and `--find <ClassName>` to check RTTI. **`NiUVController` was the only such type** across 3000 converted meshes — searching RTTI for `NiUV` returns *only* `NiUVData`. It hit 8 Ghostfence meshes (`morro\x\exuggufence*`, `morroblivion\architecture\ghostgate\fence01*`). Note the whole Oblivion controller family is likewise absent from the exe (`NiFlipController`, `NiMaterialColorController`, `NiTextureTransformController`, `NiAlphaController` — all already converted elsewhere); `NiUVController` was simply missed. Run the audit after any converter change that can emit a new block type.
- **`NiUVController` → `BS*ShaderPropertyFloatController` (2026-08-01, `_collect_uv_ctrls`)**: it is Oblivion's UV-scroll animation carried on the **geometry** controller chain rather than on `NiTexturingProperty`. `NiUVData.uv_groups` is a fixed 4-entry array — **[U offset, V offset, U scale, V scale]** — holding the same curves a `NiTextureTransformController` would, so each populated group (≥2 keys; a single key is a constant) becomes one shader float controller through the existing `_attach_tex_transform_ctrls` path and `_TEX_TRANSFORM_VARS` mapping. Harvest must run **before** `_strip_dead_geometry_controllers`, which now also unlinks `NiUVController`. Ghostfence emits 6 controllers per mesh (U Offset 20 + V Offset 22 × 3 shapes). Shapes used purely as `NiPSysMeshEmitter` sources (`fence01.nif`'s `ForceField2`) legitimately end up with no shader and therefore no controller — that is correct, not a regression.
- **Emitter controller flags** (`NiPSysEmitterCtlr`/`NiPSysUpdateCtlr`/`NiPSysModifierActiveCtlr`): Oblivion ships flags=0x08 (Active only); **OR in 0x48** (Active | Compute-Scaled-Time, bit 0x40 default-true in Skyrim) — do NOT overwrite, because Oblivion's NiPSysUpdateCtlr carries CLAMP cycle bits (0x0c) that vanilla keeps (campfire01burning UpdateCtlr = 0x4c, EmitterCtlr = 0x48). Without Compute-Scaled-Time the birth-rate interpolator can evaluate to 0 (no particles).
- **Dangling gravity_object → broken particle sim → invisible (fixed 2026-07-05; necessary but NOT sufficient — the BSX Animated bit above was the final blocker)**: `collision.py::remove_empty_collision_nodes` deletes EVERY bare empty NiNode child of the root (0 children, no collision). Oblivion fire NIFs have empty marker nodes named `Gravity`/`SparkGravity` that the `NiPSysGravityModifier.gravity_object` points at — deleting them dangles the reference (PyFFI writes "NiNode block is missing from the nif tree: omitting reference"), and the engine's particle physics then fails → particles never render. Vanilla campfire01burning.nif KEEPS its `Gravity` node (block [2], referenced by the gravity modifier). Fix: `remove_empty_collision_nodes` now protects nodes whose id() is in `_collect_psys_referenced_nodes(root)` (gravity_object + every *Emitter.emitter_object). Detect the symptom: convert with pyffi logging at WARNING and grep for "missing from the nif tree", or check `id(gravity_object) in tree` after conversion.
- **NiParticleSystem block size sanity**: at BSStream 83 an empty-modifier-list particle system is ~142 bytes, +8 per extra modifier band; vanilla fire particle systems are 150 (10 modifiers). Compare header block_size across many vanilla meshes — a size that's LOWER than the vanilla floor for the same modifier count means a dropped field/ref. The 4 Far/Near Begin/End ushorts (PyFFI `unknown_short_2`/`unknown_short_3`/`unknown_int_1`, only when user_version≥12) are all 0 in vanilla fire — not a culprit.
- Diagnosing invisibility: read a WORKING vanilla particle mesh and diff the modifier chain (needs `NiPSysData.read` from pyffi_monkey_patch Patch 4 — stock PyFFI can't read Skyrim NiPSysData). The reference NIFConverter (`references/NIFConverter/copyover_legacy_nif_animations.py:915`) just DELETES NiParticleSystem (`replace_global_node(node, None)`) — do NOT copy that; convert to the visible BS* vocabulary instead.
- NiPSysGrowFadeModifier base_scale patch (Patch 2) still needed for any GrowFade that survives; makes the block 29 bytes = correct Skyrim size (NiPSysModifier parent 13 + own 16).
- NiPSysData: preserve original max particle count (`max(num_vertices, 75)` → bs_max_vertices). num_vertices and bs_max_vertices ALIAS the same PyFFI field slot.
- **CRITICAL — PyFFI 2.2.3 NiPSysData layout is STRUCTURALLY WRONG for Skyrim; hand-rolled in `pyffi_monkey_patch.py` Patch 4 (fixed 2026-07-05, the AnvilCastleGreatHall CTD)**: PyFFI's NiPSysData attribute list is the wrong (older Bethesda) field arrangement — it is MISSING Material CRC (4), Consistency Flags (2), Additional Data ref (4), Has Texture Indices (1), Aspect Flags (2), and invents spurious unknown_byte_1/unknown_link/unknown_short_3/unknown_byte_4. Net: an empty block writes 66 bytes where real Skyrim is **70**, and the FIELD ORDER is wrong regardless of size, so the SSE engine (which trusts the header block_size to seek to the next block) misaligns EVERY following block → it builds a BSEffectShaderMaterial from garbage → `vmovntdq [rcx+0xA0/0xC0], ymm` non-temporal store past a page end → CTD (crash logs named `BSEffectShaderProperty "DamageSphere"/"CandleFat02Fake"`). The correct 70-byte #BS202# layout (from `references/nif 0.10.0.0.xml`, verified == 70 on a census of 27 vanilla empty NiPSysData blocks) is emitted by overriding `NiPSysData.get_size`/`write` to pack the bytes directly: GroupID(i) BSMaxVertices(H) KeepFlags(B) CompressFlags(B) HasVertices(B) BSDataFlags(H) MaterialCRC(I) HasNormals(B) BoundCenter(3f) BoundRadius(f) HasVColors(B) ConsistencyFlags(H) AdditionalData(i) HasRadii(B) NumActive(H) HasSizes(B) HasRotations(B) HasRotAngles(B) HasRotAxes(B) HasTexIndices(B) NumSubtexOffsets(I) AspectRatio(f) AspectFlags(H) SpeedToAspect×3(f) HasRotSpeeds(B). **Field values (raw-byte census of ALL 837 NiPSysData blocks in 400 vanilla particle meshes, 2026-07-05 — supersedes the earlier 27-block census which was read through PyFFI's MISALIGNED layout and got the flags wrong)**: HasVertices=1, BSDataFlags=0, MaterialCRC=0, HasNormals=0, **HasVColors=1** (810/837), Consistency=0, **AdditionalData=-1** (837/837 — NULL ref; writing 0 references BLOCK 0 = the root!), **HasRadii=1** (837/837), NumActive=0, HasSizes=1, HasRots=0, HasRotAngles=1|0, HasRotAxes=0, **HasTexIndices=0 whenever NumSubtexOffsets=0** — the engine does `rand % NumSubtexOffsets` for atlas frame selection when the flag is set, so flag=1+count=0 = **EXCEPTION_INT_DIVIDE_BY_ZERO in the emitter update** (`div [rsp+...]`, crash names NiPSysCylinderEmitter+NiPSysData+NiPSysEmitterCtlr; 0/837 vanilla blocks pair flag=1 with count=0; atlas blocks have count 1..128 and block size 70+16×count — all 837 satisfy that size equation, fully validating the layout). AspectRatio=1.0 for non-atlas (0.0 on atlas blocks), AspectFlags=0, s2a floats=0, HasRotSpeeds=0. This crash only SURFACED once the BSX Animated bit made emitters actually run. `read` is NOT overridden for Oblivion sources — the converter only reads Oblivion-version sources (PyFFI's Oblivion layout is separately correct); our Skyrim output is never re-read by the pipeline. **PyFFI can no longer parse our Skyrim particle output — verify via the HEADER block_size table (inspect-only), NOT a PyFFI struct re-read.** Sweep: `NiPSysData` block_size must be 70 for empty pools.
- **Diagnostic method for "which field is wrong" (data-driven, per user directive — never compare against a single mesh)**: census MANY vanilla meshes (`references\Skyrim Meshes`, ~400 particle NIFs) reading only the header block_size table + field values; the value that is uniform across all vanilla but differs in ours is the bug (e.g. `has_subtexture_offset_u_vs`=True in 27/27 vanilla). When PyFFI can't even READ vanilla (`Skipping -4092 bytes`), that itself proves PyFFI's layout ≠ the real engine layout → hand-roll from nif.xml.
- The self-consistency trap: `block.get_size()` (fills header block_size) and `block.write()` can DISAGREE for a mis-conditioned PyFFI struct (get_size=66, write=70) → header says 66 but 70 bytes are written → engine seeks 4 short. A read→write round-trip inside a test masks this (re-read reconstructs arrays). Check `get_size()==len(write())` on the freshly-converted in-memory block, or the deployed file's header block_size vs vanilla census.
- **CRITICAL — `pyffi_monkey_patch.py` NiPSysData vercond precedence bug (fixed 2026-07-05)**: the added-particles shorts vercond was written as `'! version >= X && user_version >= 11'`. PyFFI's Expression parser binds `!` to `version` FIRST → `((!version) >= X) && ...` = ALWAYS FALSE → the two shorts were dropped from OBLIVION reads too, misaligning every source NIF containing NiPSysData by 4 bytes → read abort. This is why the ENTIRE `fire\`, `effects\`, `magiceffects\`, `dungeons\misc\fx\`, `landscape\waterfall*` etc. list in TODO.txt §7 failed with [RD] (123 of 151 recovered by the one-line fix). MUST parenthesize: `'!((version >= 335675399) && (user_version >= 11))'`. Verify with `Expression(expr).eval(ctx)` against Oblivion (v=0x14000004,uv=11 → present=True) and Skyrim (v=0x14020007,uv=12 → present=False). The "Skipping N bytes in NiPSysData/NiPSysGrowFadeModifier" messages when a converted file is re-read by STOCK (unpatched) PyFFI are expected — stock PyFFI has the buggy layout; the game engine follows the real nif.xml (matches our output). Confirm real correctness via a patched-reader round-trip, not stock-PyFFI block-size checks.
- **Fire/effect QUAD emissive (`process_geometry`, flip_ctrl path)**: BSEffectShaderProperty.emissive_multiple defaults to 0.0 → the flame quad renders BLACK. Fire is self-illuminated: set emissive_multiple=1.0. emissive_color is taken from the source `NiMaterialProperty`, falling back to (1,1,1) only when the source declares no emissive at all (see the next entry).
- **FX BRIGHTNESS + THE RECTANGULAR BOUNDING BOX (2026-08-07, `_apply_fx_soft_effect` + the `is_additive_fx` route)** — user report: "smoke effects such as in Vilverin are incredibly bright… way brighter than in Oblivion and difficult to see through, and many transparent effects have what appears to be a rectangular bounding box around them". Three separate defects, all in the FX shader path:
  1. **Authored emissive was discarded.** Both the quad and particle paths hardcoded `emissive_color=(1,1,1,1)`, throwing away Oblivion's own `NiMaterialProperty.emissive_color` — which is precisely how Oblivion dims an FX surface. `dungeons/misc/fx/fxmist01` ships (0.47,0.47,0.47) and `fxmistgroundeffect01` ships (0.13,0.16,0.17); both were being promoted to full white. Under **additive** blending (dst=ONE) the excess accumulates per overlapping layer, so a multi-plane mist reads as blinding and opaque instead of translucent. Now carried across verbatim; white only when the source emissive is pure black. `NiMaterialProperty.alpha` (previously dropped on the effect path entirely) goes to `emissive_color.a`.
  2. **`emissive_multiple` was a blanket 1.5 on every particle system.** That is a *fire* value, but the same code path converts smoke, mist, steam and dust. Vanilla census of 1,164 blended FX shapes: **1.0 in 852**; the brighter values are authored per-effect, never applied wholesale. Now 1.0, with the authored color doing the dimming.
  3. **`slsf_1_soft_effect` was never set anywhere.** Without it a blended FX quad intersecting solid geometry is hard-cut along the intersection line, so the billboard shows **its own quad edge** — the reported rectangle. Vanilla census (1,198 BSEffectShaderProperty shapes across meshes/effects + meshes/dungeons): additive `0x100d` → soft_effect=1 in **417/470**, blended `0x10ed` → **224/362**, *no* NiAlphaProperty → soft_effect=0 in **322/332**. So the rule is **blended FX gets the fade, unblended does not**; `soft_falloff_depth` = **100.0** (the commonest value, 250/521 on mist/smoke/fog geometry, and what vanilla uses for ambient room fog).
- **`lighting_mode == 0` is NOT the only unlit indicator — ADDITIVE BLENDING IS THE SECOND (same fix)**: the FX/lit discriminator was `NiVertexColorProperty.lighting_mode == LIGHTING_E`, but **many Oblivion FX meshes ship no `NiVertexColorProperty` at all**, so the mode defaulted to "lit" and genuine FX geometry took `BSLightingShaderProperty` — lit, normal-mapped, no soft fade. `fxmistgroundeffect01` (the Ayleid-ruin ground mist the user saw in Vilverin) is exactly this: additively-blended AtmosphereCloud01 planes with no vertex-color property, so **all 30 shapes** were misrouted. Across Oblivion's own FX directories **76 of 179** blended shapes declare no lighting_mode. A surface whose NiAlphaProperty sets **dst=ONE** adds its color to the framebuffer and therefore cannot be lit geometry (lighting it double-counts the light it already contributes). Vanilla agrees without exception: of 64 additively-blended shapes sampled, **64/64 use BSEffectShaderProperty, 0 use the lighting shader**. **Plain alpha blending is deliberately excluded** — the same census shows 3 legitimate BSLightingShaderProperty cases (glass/ice), so widening the rule to all blending would misroute real lit geometry. Blast radius measured before shipping: across a 250-mesh sample of architecture/clutter/dungeons only 10 shapes newly reroute, all `textures\effects\` blood decals and FlameTower quads.

### <a id="mesh-emitter-template"></a>A mesh emitter can emit from another particle system

pyffi 2.2.3's nif.xml types `NiPSysMeshEmitter`'s Emitter Meshes as
`Ref<NiTriBasedGeom>`; the current nif.xml (NifSkope's) types them as
`Ptr<NiAVObject>`. Lonesome Road's `nvdlc04_wastelandnukeexp.nif` (STAT
`NVDLC04NukeExplosionFX`) emits from an `NiParticleSystem`, so pyffi refused
the whole file ("expected NiTriBasedGeom, got NiParticleSystem"), and the
DLC build crashed. Patch 17 (`pyffi_monkey_patch._install_mesh_emitter_template`)
takes the current definition. The type has to become a `Ptr`, not just a wider
`Ref`: a `Ref` is a child link, and the emitter's own system loops back to it,
so pyffi's `get_refs` recursed without end. That mesh was the only failure among
Lonesome Road's 1,123 own world-model meshes. FO4's mesh emitter
emits from triangle corners (a `BSPositionData` under a hidden `BSTriShape`), so
`fo4_import.nif.particles._shape` leaves out an emitter mesh with no triangles
(accepted drift; the rest of the effect converts).

## Rewriting the particle modifier chain
<a id="psys-modifier-vocabulary"></a>

**Code:** `_skyrimize_modifiers`, `_psys_order_for` in
`asset_convert/nif/particles.py`

The SSE particle engine drives only its own modifier vocabulary; an Oblivion
chain left as authored leaves the particles INVISIBLE. Four rules:

| Oblivion | Skyrim |
|---|---|
| `NiPSysGrowFadeModifier` | `BSPSysScaleModifier` (60-entry scale ramp) |
| `NiPSysColorModifier` | `BSPSysSimpleColorModifier` |
| — | `BSPSysLODModifier` injected when absent (universal in vanilla) |
| emitter / spawn / rotation / gravity / position / bound-update / age-death | kept as-is |

`NiPSysModifier`'s Name/Order/Target/Active are set on every modifier, and the
list is sorted by vanilla's processing `order` bands (census of
`slighthousefire.nif`). The engine processes modifiers in ascending order, so the
BS* rewrites and the injected LOD must slot into the same bands or the system
misbehaves.

**The scale ramp.** `grow_time`/`fade_time` are absolute seconds, but without the
emitter's life span they are treated as fractions of a unit lifetime — Oblivion's
fire values are small (grow 0.0, fade 0.2), and vanilla ramps peak ~1.0 and taper
to ~0.1.

### <a id="psys-shader-values"></a>The particle shader's values

Flags match vanilla fire (`slighthousefire.nif` "Fireball"): `flags1` is
`z_buffer_test` only, `flags2` is `vertex_colors` only — particles do not write
depth, and they modulate color per-vertex.

**UV scale must be set explicitly.** PyFFI defaults it to (0,0), which collapses
EVERY particle UV to the texture's top-left texel — transparent on flame textures
— giving invisible particles. This was the fire-invisibility endgame bug
(2026-07-05). Vanilla is offset (0,0), scale (1,1).

`texture_clamp_mode` is **0xFF03**: a u32 packing clamp mode in the low byte
(3 = WRAP_S|WRAP_T) with lighting influence in byte 1 (0xFF). Every vanilla fire
effect shader uses this value.

**`emissive_multiple` stays at the neutral 1.0.** 1.5 was once applied to EVERY
particle system regardless of what it emits. It is a fire value (vanilla flame
shaders sit at 1.25–1.5), but the same code path converts smoke, mist, steam and
dust, and a 50% over-brighten on an additively-blended smoke plume makes it
glaring and opaque instead of translucent. Vanilla's overwhelming default is 1.0
(**852/1164** blended FX shapes); brighter values are authored per effect, not
applied blanket. Oblivion states the intended brightness in
`NiMaterialProperty.emissive_color`, so the multiple stays neutral and the
authored color does the dimming.

Whitening the shader when the curve is merely an alpha envelope is what made
Ayleid-ruin fog blinding: `fxcloudthick01` authors (0.078, 0.078, 0.078) against
a plain (0,0,0,0)→(1,1,1,1)→(0,0,0,0) ramp, so whitening over-brightened it
**12.8×** on additively blended geometry that Belda layers several planes deep. A
`NiVertexColorProperty` alone is likewise not a color source — every one of those
fog meshes carries one — so it does not force the tint either.

**Every particle system gets its OWN NiAlphaProperty.** Vanilla particles always
have one (additive: src=SRC_ALPHA dst=ONE, flags `0x100d`), and without it they
do not alpha-blend. Oblivion sources often SHARE one across several systems;
vanilla Skyrim never does, so the block is cloned per system.

**The emitter/update controller flags are OR'd to 0x48.** Oblivion ships
`flags=0x08` (Active only); vanilla Skyrim uses 0x48/0x4c (Active | Compute
Scaled Time, cycle bits preserved). The Compute-Scaled-Time bit (0x40) is
default-true in Skyrim and drives the emitter's time base — without it the
birth-rate interpolator can evaluate to 0. The bit is OR'd rather than
overwritten because Oblivion's `NiPSysUpdateCtlr` carries CLAMP cycle bits (0x0c)
that vanilla keeps (`campfire01burning` UpdateCtlr = 0x4c).

**The NiFlipController is NOT attached to the particle system.** It targets
`NiTexturingProperty`, which is gone by then, and attaching it to a
`NiParticleSystem` causes an invalid-target crash. The static first-frame texture
is used instead.

**`bs_max_vertices` must be non-zero.** At UV2≥34 (BS202) `NiPSysData`'s
per-particle arrays are NOT serialized — only boolean flags and
`bs_max_vertices`. The particle pool size moves from `num_vertices` (Oblivion) to
`bs_max_vertices` (Skyrim), and an empty pool crashes emitters trying to allocate
into it. The Skyrim `NiPSysData` layout is hand-rolled by `pyffi_monkey_patch`
Patch 4, since PyFFI's own layout is structurally wrong for `#BS202#`; that
serializer always emits an empty inline pool with
`BS Max Vertices = max(num_vertices, bs_max_vertices, 75)`.

Every vanilla Skyrim particle system also carries a `BSPSysLODModifier`
(**498/498** census), without which the system culls at all distances.

<a id="strip-particles"></a>**Strip particle systems keep a BSStripPSysData
(2026-09-30).** A FO3/FNV `BSStripParticleSystem` (Megaton's water spray
`FXWaterSpray01`, the flamer's `FlamerFlame01`, the fire ant's flame, Harold's
heart: 9 meshes in each Fallout game, none in Oblivion) needs its data block to
be a `BSStripPSysData`. There were two faults:
- `_fresh_psys_data` rebuilt every system's data as a plain `NiPSysData`. The
  game then ran `BSStripPSysData` code on it and wrote through a float 1.0 read
  as a pointer (`0x3F800000`). That was the crash entering Megaton:
  `BSStripPSysData::Func39` at SkyrimSE+0DF8711.
- The hand-rolled Skyrim `NiPSysData` writer (Patch 4 in
  `pyffi_monkey_patch.py`) never wrote the strip block's own 11 bytes after
  the 70-byte prefix it inherits.

The data is now rebuilt as a `BSStripPSysData` with the authored strip fields
(max point count: 9 for the spray, 4 for the flamer), and
`_install_skyrim_strip_psysdata` writes and reads those 11 bytes after the
prefix, in the source's byte order (a short, then 9 bytes, all zero in every
Fallout strip mesh).

## Early-Oblivion NIF versions (10.0.1.0 / 10.0.1.2 / 10.1.0.106) — the [RD] read failures (SOLVED 2026-07-15)
<a id="early-oblivion-nif-versions-rd"></a>
Oblivion's BSAs contain dev-era leftovers in older NIF versions that PyFFI 2.2.3 can't parse (floorplane01, handscythe01, oar01, stonepedastellarge01, ungrdltraphingedoor, kvatch castle int hallway01, arwelkydclusterfx01, scampswitch01). Fixed with monkey patches 5-7 in `asset_convert/nif/pyffi_monkey_patch.py` (field-presence guards verified against `references/nif 0.10.0.0.xml` + byte-level decode):
- ≤10.0.1.2: extra uint after bhkWorldObject.Shape and at the start of HavokMaterial; bhkRigidBody CInfo lacks the 16-byte filter-copy header and max-velocity trio; bhkMoppBvTreeShape lacks the offset vector; bhkNiTriStripsShape lacks the scale Vector4; 10.0.1.0 mopp data is FULL size (pyffi's "size-1" convention is pre-Bethesda).
- 10.1.0.106: NiSingleInterpController.Interpolator exists since 10.1.0.104 (pyffi said 10.2); NiInterpController has a Manager Controlled byte (10.1.0.104-108); NiPSysEmitterCtlr.VisibilityInterpolator since 10.1.0.104; NiBlendInterpolator uses the full runtime-state layout (item array + per-subclass value snapshot: Transform 35B, Point3 12B) — hand-rolled consume-only reader.
- `bhkConvexSweepShape` (10.0.1.0 clutter) registered as a class at runtime; `_convert_shape` unwraps it to its inner shape (Skyrim never ships it).

## Morrowind-era legacy block types — the [RD] "Unknown block type" failures (SOLVED 2026-09-12)
<a id="legacy-block-types"></a>
PyFFI creates a block with `getattr(NifFormat, block_type)` and raises `ValueError: Unknown block type` for any name its 0.7.1.1 nif.xml never declared, failing the **whole file** on the first occurrence. Tamriel Data (Morrowind-port assets, all version 4.0.0.2) uses `NiCollisionSwitch`, which PyFFI omits even though it ships every other Morrowind legacy node (`AvoidNode`, `RootCollisionNode`, `NiBSParticleNode`). This cost 42 of the 43 mesh failures on `tamriel_data.esm` — every TR water plane, window, fountain, ship interior and incense burner.
- `_install_legacy_block_types` (patch 15) registers each name in `_LEGACY_NINODE_BLOCKS` as a runtime `NiNode` subclass. Both `references/nif 0.10.0.0.xml` and `references/nif 0.9.2.0.xml` declare it `<niobject name="NiCollisionSwitch" inherit="NiNode">` with **no fields of its own**, so the NiNode layout reads it byte-for-byte; OpenMW agrees (`niffile.cpp`: `construct<NiNode, RC_NiCollisionSwitch>`).
- The node's purpose — toggling collision on its subtree — rides in the standard NiNode flags (bit 0x20 = collision disabled), so nothing extra is parsed. It converts as the NiNode it is; Skyrim takes collision from the bhk tree, not from this node.
- Add a name to the tuple, not a new function, when another bare-NiNode legacy type turns up.

## Which sequences earn a behaviour graph
<a id="which-sequences-earn-a-graph"></a>

**Code:** `collect_sequence_names` in `asset_convert/nif/nif_converter.py`

The names collected here become both the graph's state names and the events
that select them, so `PlayAnimation("Forward")` reaches the right sequence.
Four rules decide what qualifies:

- **Only SCRIPT-DRIVEN group names.** A mesh whose sequences are all
  engine-native (`Open`/`Close` on doors) is already animated by the engine and
  must NOT get a graph — attaching one makes the engine bind the sequence
  through the graph instead, and it crashes.
- **`AutoPlay` / `AutoLoop` are kept even though they are not script-driven**,
  because it is the behaviour graph that starts them: **63/63** vanilla AutoPlay
  meshes carry a BGED, confirmed against the arena crowd's graph read out of the
  live engine.
- **A sequence stripped to nothing by `process_controller_manager` is skipped.**
  It animates no node, and giving it a state would make `PlayAnimation()`
  succeed on a dead sequence.
- **No controller manager means no names at all.** A static mesh needs no graph
  and must not get a BGED.

<a id="activator-open-close"></a>
**An activator-only mesh keeps Open/Close (built 2026-10-01, untested in game)**
(`asset_convert/nif/two_state_falloutnv.py`). FO3/FNV activators that open
and close (the Overseer's desk `VRmOverseerDesk01.NIF`, the vault gear door
`VGearDoor01.NIF`, `GenElecSwitch01.NIF`) are driven by
`TES4_TwoStateActivator`'s `PlayAnimation("Open")`, and the rule above kept
their only sequences out of the graph, so no graph was written and nothing
moved (2026-10-01 play-test: the tunnel terminal's "Open Overseer's Tunnel"
and the vault door). A FO3/FNV mesh that an ACTI places and no DOOR does
keeps Open and Close as graph states; a mesh any door uses stays as it was.
The model lists come from the export's `ACTI.txt` and `DOOR.txt`, found from
the mesh's own path.

## The root transform wrapper
<a id="root-rotation-wrapper"></a>

**Code:** `_wrap_root_transform` in `asset_convert/nif/nif_converter.py`

Skyrim **ignores BSFadeNode root-node rotation** for static placement but
applies a child NiNode's rotation correctly. So a non-skinned model whose root
carries a rotation gets an inner NiNode holding that rotation and translation,
and the root's own transform is zeroed.

The collision object **stays on the root**: a `bhkCollisionObject` on a child
NiNode intermittently crashes `hkpCollisionDispatcher`. Instead the rigid body
absorbs the transform that is about to vanish, because the engine places a root
collision body at `REFR ∘ bodyT` while Oblivion applied `REFR ∘ L ∘ bodyT`.
Without that composition the collision is rotated relative to the mesh —
measured on `stackhallentrance01`, which came out 90° off.

Furniture re-origin rides the same wrapper: marker-bearing models are
translated by `furn_shift` so the floor plane sits at z=0, the vanilla origin
convention (the engine anchors seated actors to the REFR z). The importer lowers
the REFRs of every base record using the model by the same amount, so
world-space visuals are unchanged. The shift is absorbed into the rigid body
along with the rotation.

#### <a id="furniture-shift-third-consumer"></a>The navmesh is the THIRD consumer of the shift

The furniture contract has three sides, not two. `f1194fe` fixed the first two
— lift the model in the NIF, lower the REFR in the ESM — but
`record_convert/navmesh/world.py` gathered collision at the **raw `PosZ`** and
never called `get_base_origin_shift`. The navmesh was therefore built against
furniture floating above where the engine actually places it.

Measured over `export/Oblivion.esm` (186 FURN + 6,014 STAT records, 85 marker
models): **221 base records carry a shift**, range **−47.99 .. +126.76**,
median **36.18**. Affected placements in the navmesh test cells:

| cell | floating refs | max shift |
|---|---|---|
| BrumaCastleGreatHall | 23 / 335 | 61.02 |
| BrumaChapelHall | 14 / 212 | 47.43 |
| AnvilFightersGuild | 5 / 125 | 33.91 |
| ImperialDungeon01 | 1 / 453 | 17.78 |
| BrumaChapelUndercroft | 0 / 101 | — |

A bench whose collision floats 47u is wrong twice over: its walkable top is a
surface the generator sees at head height, and its blocking volume is missing
from where the real bench stands.

The shift is along the model's **local** Z, so under rotation it is a vector on
all three axes — which is why both consumers call the one
`record_types/world.py::shifted_position` rather than each subtracting from Z.

Two coupling notes:

- The shift table lives in `record_types/items._BASE_ORIGIN_SHIFT` and is
  populated by `load_furniture_models`. Anything gathering collision outside
  the pipeline (`tools/navmesh/index.py`) has to build it too, or it silently
  sees the old floating geometry.
- Changing navmesh output invalidates the shared cache tag (a SHA-1 over
  `record_convert/navmesh/*.py`), so the cache needs republishing.

## Inventory-marker orientation
<a id="inventory-marker-orientation"></a>

**Code:** `finalise_inv_markers` in `asset_convert/character/equipment_rig.py`

Weapons and shields sit in Skyrim's normalized attachment frames — the Prn node
convention and the SHIELD attach transform — so the vanilla-derived constant
markers written earlier are already exact and are left alone.

Everything else that can appear in the inventory (armor and clothes `_gnd`
models, clutter, books, ingredients, keys, soul gems) is still in an arbitrary
Oblivion modelling frame, where a fixed rotation shows a random side. Those get
a rotation computed from the FINISHED geometry — after root wrapping and any
furniture shift — so the side showing the most mesh faces the inventory camera.
Meshes never viewed in an inventory simply carry an inert extra-data block.

A skinned non-equipment mesh is skipped: it poses through its bones rather than
its node transforms, so geometry analysis would misjudge it.

### No source game authors this — computing it is not a fallback
<a id="no-authored-inventory-orientation"></a>

`BSInvMarker` is `versions="#SKY_AND_LATER#"` in `references/nifxml/nif.xml`: the
block does not exist in the TES4 or FO3/FNV formats, so there is no authored
rotation to prefer for ANY source game. Measured: 0 of 15,013
`export/FalloutNV.esm/meshes` NIFs contain the string `BSInvMarker`, against
1,499 of 17,216 in `references/Skyrim Meshes` — the same scan, so the zero is
real and not a broken query. Neither does the record side carry one: the FNV
`WEAP`/`ARMO` definitions in `references/xEdit/Core/wbDefinitionsFNV.pas` have
no rotation, zoom, pitch or yaw field anywhere.

The reason is that Fallout 3 and New Vegas have no 3D inventory viewer at all —
the Pip-Boy lists items as flat `MICN`/`ICON` 2D icons, which need no
orientation. Skyrim's rotating 3D preview is a new feature with no predecessor
data, so geometry analysis is the ONLY source for the value. Do not add an
"honor the authored marker" branch for FNV; there is nothing for it to read.

## FO3/FNV shader properties

**Code:** `_bs_pp_texture_slots`, the property loops in `process_geometry` and
`_convert_particle_system`.

Oblivion keeps texture paths on `NiTexturingProperty`. FO3/FNV keep them in a
`BSShaderTextureSet` hanging off `BSShaderPPLightingProperty` — nif.xml gates
that block `versions="#FO3#"`, and `Lighting30ShaderProperty` inherits from it,
so an isinstance check covers both.

The property loops read only the Oblivion vocabulary, so for FO3/FNV meshes
`diffuse_path` stayed empty and slot 0 took the `Textures\white.dds` neutral
fallback — every converted mesh rendered purple in NifSkope. Measured before the
fix: of the texture references in a 40-mesh output sample, **3 resolved and 107
did not**, while **149/149** sampled *source* shapes carried a real diffuse path.
The data was always present and simply never read.

Slot order is identical to Skyrim's (0 diffuse, 1 normal, 2 glow), so the paths
need no remapping — only `rewrite_tex_path`, which already normalizes
separators and strips the stray `data\` prefix that FO3 LOD meshes carry.

**The normal map is authored, not derived.** Oblivion rarely ships an `_n`
beside its diffuse, so the Oblivion path guesses `<base>_n.dds` and falls back to
a shared flat normal via `_resolve_normal_for`. FO3/FNV name slot 1 outright, so
an authored value is taken verbatim and the guess is skipped entirely — this is
the AUTHORED indicator, and it must win over the heuristic.

## NiFlipController → frame-strip atlas
<a id="niflipcontroller-atlas"></a>

**Code:** `asset_convert/nif/flipbook.py`, called from `process_geometry`.

Fire and effect quads in Oblivion animate through several discrete textures
using `NiFlipController` on the `NiTexturingProperty`. That block is **dead in
Skyrim: 0 of 17,216 vanilla meshes use it.**

The Skyrim equivalent is a frame-strip atlas texture plus a
`BSEffectShaderPropertyFloatController` on "U Offset" (var 6) with stepped
(`CONST`) keys. The converter composes the source frames into a
horizontal-strip DDS and emits that controller, so the animation survives with
no `NiFlipController` in the output.

<a id="morrowind-num-uv-sets"></a>

## Morrowind (4.0.0.2): the duplicated `Num UV Sets`

**Code:** `asset_convert/nif/pyffi_monkey_patch.py` Patch 11.

pyffi read **0 of 60** Morrowind meshes before this patch. The cause is not the
version gate and not the boolean width -- 4.0.0.2 booleans genuinely are four
bytes, and forcing them to one only moves the failure.

`nif.xml` declares `Num UV Sets` on `NiGeometryData` **twice**, with different
widths *and* different positions:

- a `byte` before `Has Normals`, since 10.0.1.0
- a `ushort` after `Vertex Colors`, until 4.2.2.0

`StructBase.__init__` keeps one value object per attribute NAME and skips
duplicates -- its own comment requires duplicates to share a type, which these
do not -- so the stored object is always the `UByte`. At 4.0.0.2 the version
filter correctly yields the *ushort* attribute, but the read goes through the
byte object and consumes one byte where the file has two. Measured: pyffi read
the count at 2489->2490 where the file ends it at 2491, shifting every later
field by one and overrunning the block.

The fix gives BOTH declarations one shared version-aware type rather than
renaming either. Renaming is not viable: two candidate patches that renamed a
declaration read Morrowind 60/60 but broke **80/80** Oblivion and Skyrim files.

Measured after the patch: **60/60** sampled Morrowind meshes read (5798/5798
over the full corpus), 29,852 `NiTriShapeData` blocks structurally consistent,
and Oblivion/Skyrim round-trips byte-identical to before.

<a id="bethesda-geometry-data-flags"></a>

## Bethesda 20.2: `num_uv_sets` is a FLAG BIT, not a 6-bit count

**Code:** `_is_bs_geom_flags` / `_num_uv_sets_type` in
`asset_convert/nif/pyffi_monkey_patch.py`.

pyffi's bundled `nif.xml` sizes `UV Sets` as `(Num UV Sets & 63)`. For Bethesda
20.2 files that mask is **wrong**, and `references/nifxml/nif.xml` says why: the
u16 splits into two mutually exclusive types, selected by the `#BS202#`
predicate (`version == 20.2.0.7 && BSVER > 0`, so FO3/FNV/Skyrim/SSE):

| | `NiGeometryDataFlags` (non-Bethesda) | `BSGeometryDataFlags` (`#BS202#`) |
|---|---|---|
| bits 0-5 | Num UV Sets (0x003F) | **bit 0 only** = Has UV (bool) |
| bits 6-11 | Havok Material | Havok Material |
| bit 12 | NBT Method | Has Tangents |

The authoritative length expression is
`((Data Flags & 63) | (BS Data Flags & 1))` — one bit on the Bethesda side.
pyffi masks the low byte with `& 63` unconditionally, so **Havok Material's low
two bits (6 and 7) fold into the count**.

That is silent whenever those bits are clear, which is why it went unnoticed:
Havok material 5 gives `0x41 & 63 == 1`, the correct answer by accident. It
breaks the moment a mesh uses a material whose low bits are set. Measured on
FalloutNV: **Havok material 63** (`flags = 0x1FE1`) yields `0xE1 & 63 == 33`,
so pyffi demanded 33 UV arrays where the file has 1 and read past EOF —
`struct.error: unpack requires a buffer of 4 bytes` inside `NiTriStripsData`,
surfacing as the `RD` skip code.

Census over `export/FalloutNV.esm/meshes/clutter/hiddenvalley` (34 files):
**25 fail, 9 read** — exactly the 25 whose Havok material has a low bit set.
The 9 that read all carry `0x1141` (material 5). Tree-wide this was **32**
unconvertible FalloutNV meshes: the 25 `nv_hv_graffiti*` plus 7 under
`architecture/helios_one`.

The fix masks the value to bit 0 on read for `#BS202#` files and stashes the
Havok-material bits, restoring them on write so a round-trip is byte-identical.
Non-Bethesda and Morrowind files keep pyffi's own semantics.

**Note the correction:** the `_clamp_uv_sets` notes above (and
one UV set) describe the low 6 bits as the UV count. That is
true of `NiGeometryDataFlags` only. For every Bethesda file we read or write it
is a single bool, so a count of 2 was never representable there in the first
place; the clamp is still correct, its stated reason is not.

<a id="enum-values-kept"></a>

## An enum field keeps a value nif.xml does not list

**Code:** `asset_convert/nif/pyffi_enum_values.py`.

pyffi reads `Extra Vectors Flags` as the high byte of the `#BS202#` data
flags above: bit 4 (12 of the u16) is Has Tangents, bits 0-3 are the top of
the Havok Material. Its nif.xml lists only 0 and 16, so a mesh whose Havok
material reaches those bits reads as 17 or 20. A read stores any value, but
`EnumBase.set_value` refuses an unlisted one: it logs `invalid enum value (20)
for ExtraVectorsFlags` and keeps the old value. Every copy goes through it,
so turning strips into a shape (`get_interchangeable_tri_shape`, used by the
object LOD reduction in `lod_far_gen`) wrote 0, and the reduction then took
the mesh for one without tangents. Seen 22 times in the first Fallout 3 build
with 0.5 (2026-11-23). On Fallout 4 nothing showed: the static path rebuilds
every tangent frame from positions, UVs and normals (`convert_static.
tangent_frame`). `set_value` now keeps an integer the enum does not list, as
a read does; a listed value or name still goes through pyffi's own path.

<a id="morrowind-collision"></a>

## Morrowind collision: `RootCollisionNode` (2026-09-01)

**Code:** `asset_convert/nif/nif_converter_morrowind.py`;
`attach_morrowind_collision` is called from `_convert_roots` AFTER each
root's Oblivion collision pass.

### Attached after conversion, not before

The first pass built the collision in `_run_source_fixups`. Two things then
happened to it: `collision.py::_convert_shape` unwrapped the
`bhkMoppBvTreeShape` as "stale Oblivion MOPP data" (the block list of every
built mesh had a bare `bhkCompressedMeshShape` under the body, which no
vanilla mesh ever has), and `_to_fade_node` swapped the root so the CMS
`target` pointed at a NiNode no longer in the tree (pyffi: *"NiNode block is
missing from the nif tree: omitting reference"*). Attaching after
`_convert_one_root` fixes both, and also means the triangles are read from
the FINAL geometry, so a root whose rotation `_wrap_root_transform` baked
into a child needs no separate frame correction. The BSXFlags the
collision-less tree earned are dropped and recomputed by `add_bsx_flags`.

One consequence of attaching late: when `_wrap_root_transform` HAS baked a
rotation (84 of 5,798 Morrowind meshes), the source root's children -- the
RootCollisionNode among them -- now sit under one inner NiNode carrying the
root's name, and the engine's direct-child search run on the BSFadeNode finds
nothing. Measured on a 308-mesh sample of the first full build: 4 meshes
(`in_dwrv_wall00`, `in_r_l_int_lcorner_03`, `in_r_s_int_wall_01`,
`ex_strongholdruin_wall02`) still rendered their collision node and had no
collision. `source_children_owner` recognises the wrapper and searches (and
strips) there instead.

Morrowind ships no Havok data whatsoever. Collision is an ordinary triangle
mesh parked under a `RootCollisionNode`, which the engine consumes and never
draws. Left alone that node ships to Skyrim as *visible* geometry and the
object gets no collision at all -- both halves wrong at once.

One exception replaces the node with the render geometry: a single-box node
the plugin places items inside, a stand-in that would eject them. See
stand-in boxes.

### The scale is `1 / 69.9904`, not `0.1`

`collision.py`'s `_HAVOK_SCALE` (0.1) converts OBLIVION havok units (7 game
units each) into Skyrim havok units (69.9904 each). Morrowind authors its
collision mesh in plain render units, so the factor is `1 / GAME_UNITS_PER_HAVOK`
-- the same `_HAVOK_SCALE / 7.0` that `_visual_tri_soup` applies to Oblivion
render geometry. The first pass applied 0.1 to render units and every
collision shape came out **7.0x too large**: `ex_hlaalu_b_12.nif` renders
+/-536 units wide and its CMS spanned +/-53.9 havok units (37,700 game units)
instead of +/-7.66. Measured after the fix on the same mesh: CMS bounds
`(-7.70, -4.91, -4.55)..(7.70, 4.91, 7.71)` against render bounds
`(-539, -344, -318)..(539, 343, 540)` / 69.9904.

The rigid body is the vanilla static block already established by the
SpeedTree generator -- identity transform, mass 0, layer 1 (`SKYL_STATIC`),
motion system 5 -- and the triangles go through the real Havok bridge
(`cms_builder.build_cms_collision`), so the result is a genuine
`bhkMoppBvTreeShape` + CMS rather than an approximation. The material comes
from the mesh's own texture names (surface materials),
falling back to `SKY_HAV_MAT_STONE` — the same fallback `convert_materials`
uses for an unknown Oblivion material.

The node is stripped whether or not a shape was built -- it must never render.

## <a id="fo3fnv-furniture-position-refs"></a>FO3/FNV furniture position refs

**Code:** `asset_convert/nif/furniture_markers_falloutnv.py`

`BSFurnitureMarker.position_ref` names a `furnituremarkerNN.nif`; Oblivion
ships 8 of them, FO3/FNV ship 22. The extra refs fell through the TES4 heading
table's default, and refs 5 and 6, being under 10, were read as beds although
they seat. `FALLOUT_REF_HEADING` carries each FO3-only ref's heading, taken
from the marker NIF's own lateral offset, and `FALLOUT_SIT_REFS` lists the
refs below 10 that seat rather than sleep.

## <a id="already-a-bsfadenode"></a>Roots that are already a BSFadeNode

**Code:** `_normalize_fade_root` in `asset_convert/nif/nif_converter.py`

The furniture-marker carry, superseded-marker drop and PRN conversion ran
inside the NiNode-to-BSFadeNode root swap, so a source whose root is already a
BSFadeNode (every FO3/FNV mesh) skipped all three. `_normalize_fade_root`
applies the same passes to such a root.

## <a id="patch-16-sse-havok-layouts"></a>Patch 16: SSE (BSVER 100) Havok collision layouts

**Code:** `asset_convert/nif/pyffi_monkey_patch.py::_install_sse_havok_layouts`.

PyFFI 2.2.3 predates Skyrim SE and has no BSVER 100 concept at all. That single
fact produced three separate-looking crashes in the Havok blocks, so they are
one patch, not three. `references/nifxml/nif.xml` is authoritative for every
layout below — none of this was inferred from a stack trace.

### The enumeration defect

`HavokFilter` and `HavokMaterial` each declare three mutually exclusive
game-gated variants:

```xml
<field name="Layer" suffix="SK" type="SkyrimLayer" vercond="(#VER# == 20.2.0.7) #AND# #BS_GT_FO3#" />
<field name="Material" suffix="SK" ... vercond="(#VER# == 20.2.0.7) #AND# #BS_GT_FO3#" />
```

PyFFI flattens the Skyrim variant to a literal `user_version_2 == 83`, which
**enumerates** the version instead of bounding it. SSE files carry BSVER 100, so
no variant matches and the field reads **zero bytes**. A sweep over every
`_attrs` entry in raw PyFFI, evaluating each `vercond` at BSVER 83 and again at
100, finds exactly two fields live at 83 and dead at 100 —
`HavokColFilter.layer` and `HavokMaterial.material`. The fix bounds all three
variants (`< 16`, `== 34`, `>= 83`) rather than enumerating them.

PyFFI's `Expression` evaluates only a SINGLE comparison; a multi-term `&&`/`||`
condition silently returns False. That is why the Oblivion variant does not
catch the fallthrough, and why each replacement must stay one comparison.
