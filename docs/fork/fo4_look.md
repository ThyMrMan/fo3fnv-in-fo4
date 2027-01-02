# FNV's look on Fallout 4: grass and lighting

**Code:** `fo4_import/spike/grass.py`, `land_layers.py`, `weathers.py`,
`weather_imagespace.py`; `fo4_import/nif/glow_scale.py`, `shader_anim.py`.

**Status:** partly built. Played 2026-10-23/24: night brightness, windows,
animated signs and lanterns. Built, not played: grass density, where grass
grows, the grass flecks and grass vertex colour ([grass](#grass)), and
every step of the [FO4 route plan](#fo4-route-plan) (tone, neon, horizon
glow and its gate, modern lighting with the Classic switch), built
2026-11-09; the neon and the horizon glow were played once on 2026-11-09
and their fixes since are not. FNV's own cloud layers are not carried:
clouds stay FO4's, recolored ([FO4 route](#fo4-route)). Status also lives in [ROADMAP.md](ROADMAP.md). The design
below was written as a plan on 2026-10-23.

**Direction changed 2026-11-09:** FO4's rendering, FNV's colours and art
([FO4 route](#fo4-route); drift recorded in
[fo4_drift.md](fo4_drift.md#candidates)). The work left follows that
section's plan; parts A and B below stay as the record of what was
measured and built.

The converted region plays right but doesn't look like FNV. The user's
matching shots (2026-10-23: the Prospector Saloon at noon and midnight, the
cemetery lantern at night) are described in
[reference shots](fo4_pipeline.md#reference-shots). Earlier notes:
- [color drift](fo4_pipeline.md#color-drift);
- [weathers](fo4_pipeline.md#weathers), [emittance](fo4_pipeline.md#emittance)
  and [glow](fo4_pipeline.md#glow);
- the [parked](fo4_pipeline.md#parked) table.

This plan replaces those piecemeal items with one pass.

## <a id="rules"></a>How the pass works

- **Reference shots first, every step.** The same spots and times in both
  games, set from the console so they repeat:
  - FNV: `set gamehour to 12` (then 0); `fw <weather>`; the saloon from the
    road; the lantern at the cemetery.
  - FO4: the same commands, the converted weather's EditorID.

  The user keeps the image files in one folder (proposed
  `C:\Coding\tes4skyrim\look_refs\`, outside the repo since they hold
  Bethesda art). Each step is judged from those files: the mean luminance,
  saturation and hue of fixed boxes (sky, wall, ground, window), measured
  by a small script, not by eye alone.
- **One change per play-test,** so each shot shows one cause.
- **Values come from the games, not from tuning.** Colours, textures and
  timing are FNV's authored values. Brightness, exposure, bloom and
  material response follow FO4's conventions: FO4's engine default, or
  vanilla's range for the same kind of thing (a census by kind, as
  `glow_scale` does), never a number chosen over plays. The old grass
  density factor (× 0.25, chosen over three plays) was the example;
  [step 1](#grass-density) replaced it.
- **Judge hue and mood against FNV, brightness against vanilla FO4.**
  `shot_boxes.py`'s hue and saturation compare with FNV's shot; its
  luminance compares with a vanilla Commonwealth shot at the same hour and
  clear weather, so a scene lands where FO4's own scenes do.
- **Kept as FO4's:** the grass fade distance (`fGrassStartFadeDistance`
  7000; decided 2026-10-23), and anything that is a player setting in an
  ini.

## <a id="fo4-route"></a>The FO4 route (decided 2026-11-09)

Reproducing FNV's flat, clipped display pixels through FO4's renderer is
what kept failing: the neon "O" dim at every bake, the hazy OPEN panel,
lamps blowing out. Each fix moved the trade-off rather than closing it,
and the clipped target stops FO4's bloom from firing. So the look now
keeps FO4's rendering and carries FNV's colours and art.

| Kept as FO4's | Carried from FNV |
|---|---|
| The filmic curve, bloom (exposure stays pinned: [tone](#route-tone)) | Grading: the worldspace imagespace's and weather modifier's tint and saturation, in each imagespace's LUT |
| Glow and light brightness, by vanilla's range per kind | Light colours, placement, radius; emittance sources |
| Neon built as vanilla's (lit letter, additive tube) | Each sign's textures, colours and flicker keys |
| Shadows, god rays, material response | Fog, sky, sun, ambient (DALC) and cloud colours |
| Cloud layers (FNV's textures seam on FO4's dome) | Grass textures and vertex colour |

### <a id="fo4-route-today"></a>What is built today

- **Tone (until 2026-11-09):** every imagespace's LUT was
  `grade(fnv_tone(identity))`, undoing FO4's Hable curve for FNV's
  straight one, with exposure pinned at 1.40. Interiors
  (`BASE_IMAGESPACE`) and weathers (`weather_imagespace`) both go through
  `imagespace.py`. Step 1 below replaced it.
- **Night and noon brightness** come from the weathers' DALC taking FNV's
  ambient ([night](#night)). That is FNV's light colour in FO4's own
  field, so it stays, on the ground; walls and undersides get vanilla's
  share of it ([by direction](#directional-ambient)).
- **Glow strengths** already follow the FO4 route (`glow_scale`, decided
  2026-10-23; windows, lanterns and bulbs played right).
- **Clouds** already are FO4's layers in FNV's colours (`weather_clouds`).
- **Lights:** `records.pack_ligh` carries FNV's radius, colour, flags,
  falloff and fade (FNAM) on vanilla's commonest omni light's DATA.

### <a id="fo4-route-plan"></a>Plan

Each step is one change and one play-test (or none), with shots at the
[comparison spots](fo4_plan_world_look.md#spots). No step adds or moves a
FormID, and none needs a new save: imagespaces, LUTs, lights and
materials are read when a cell loads.

1. **<a id="route-tone"></a>Tone: FO4's curve and bloom, FNV's grading**
   (built 2026-11-09, not played).
   - `write_lut` writes `grade(identity(), grading)`; `fnv_tone` is gone,
     so FO4's Hable curve and the template's bloom act. `Cinematic` holds
     only saturation and tint: FNV's contrast and brightness are tone, now
     FO4's.
   - **Exposure stays pinned.** FO4's auto exposure (0.5–15× in
     `BASE_IMAGESPACE`) washed out Vikki and Vance on 2026-10-10: FNV
     does not brighten a dark room ([exposure](fo4_spikes.md#spike-2-imagespace)).
     Vanilla rarely pins (6 of Fallout4.esm's 292 IMGS) but mostly keeps
     narrow ranges (1–2×, 1–3.5×, 1.75–3×). `fixed_exposure` now solves
     FO4's own curve so middle grey shows at FNV's 0.459: 1.46 (Tonemap
     E 0.02). Shadows stay close (exposed 0.01 shows 0.13 against FNV's
     0.12), so the night and noon matches ([night](#night)) hold; white
     shows 0.80 instead of clipping, leaving room for bloom.
   - Tests: `tests/test_fo4_spike.py` (exposure, LUT grading),
     `tests/test_fo4_weather_imagespace.py`, `tests/test_lut_preview.py`.
   - **Offline grading:** FO4 applies the LUT last, to display colours.
     `tools/validate/lut_preview.py neutral` writes identity LUTs under
     the built LUTs' names; installed as a loose-file mod over
     `Textures\Effects\LUTs\FNV`, shots show FO4's frame before grading.
     `lut_preview.py apply` puts any LUT on such a shot exactly, so a
     grading change is judged on images; a chosen LUT ships as loose
     files to confirm in game.
   - Play check: saloon at 12 and 0, cemetery at 0, one interior (Doc
     Mitchell's). Hue and saturation against FNV, luminance against a
     vanilla Sanctuary shot at the same hours in clear weather. Also the
     saloon window at night: on the old tone (2026-11-09) no longer blown
     out but still far too yellow; the graveyard lantern looks right.
     FO4's shoulder compresses bright channels, so check the window here
     before touching its glow.
   - **<a id="interior-blur"></a>No depth of field indoors** (2026-12-27,
     not played, [#523](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/523)).
     `BASE_IMAGESPACE` blurs from 500 units and fully from 3,500, at
     strength 1. FO3/FNV don't blur a room, and theirs are big: 212
     FO3 and 113 FNV interiors (DLC included) are over 4,000 units
     wide, so the Zeta bridge windows, metro halls and Hoover Dam's
     far ends were smeared. An interior's DNAM now has strength 0, as
     Fallout 4's ISSubway does; weathers keep vanilla's blur outdoors.
     The 134 interiors that name no imagespace took FO4's
     DefaultImageSpaceF4, with the same blur and FO4's grading. They
     now take the source's own `00000160` DefaultImageSpaceInterior,
     the record the engine makes at startup when no plugin has it
     (`tesdatahandler.cpp`); its grading is neutral. A mod without
     masters has no such record to read (The Mod Configuration Menu's
     one room, which nobody enters) and keeps FO4's.
2. **<a id="route-neon"></a>Neon, starting at Goodsprings** (built
   2026-11-09, not played). The saloon's OPEN sign never looked right and,
   with the flashing "SAL", read dim, not lit. Found by running
   `convert_static.convert` on the meshes (ref 0016B5E6
   `NV_Open-24-Hours_Sign.NIF`; ref 0016B5E4
   `NV_ProspectorSaloon-Neon_Lights.NIF`):
   - **SAL** (`Shape05:0`, `:1`): unlit tubes, a normal alpha blend
     (0x10ED), emissive 0.955 × 7.5 animated (7.5 for 2.3 s, then 1). We
     drew them as a normal blend at scale 1 and dropped the emittance
     channel (`shader_anim.blended_unlit`): about 0.77 in one channel at
     most. Vanilla's tubes (`neonsign-animatedopen.nif`, NeonRed01 ×2,
     Mackie's ×4.75) are additive near-white texels × a coloured base at
     ×2 or more, about 1.6 linear, enough to bloom.
   - **OPEN and `Shape1:2`:** the overlay bake was stored as linear (^ 2.2),
     taking its median texel to 0.40; × 1.53 × the flicker's 0.51 average is
     about 0.32 linear.
   - **Built:** an unlit shape whose alpha property blends and whose
     emission above 1 is animated (a BSMaterialEmittanceMultController) is
     vanilla's tube: additive (`NEON_ALPHA`), FNV's emissive colour, scale
     `fo4_glow('neon', ×)` (×7.5 → 9), its emittance keys on the neon curve
     (`convert_static._unlit`, `shader_anim._emittance_keys`). Mr. House's
     screen faces (no alpha property, they fade) and its additive scanline
     (emission not animated) are untouched. `glow_image` keeps the alpha
     cut and the raise to white but no longer linearises. The overlay stays
     a decal over the letter's own triangles (vanilla's tube is its own
     shape; without the decal flags the copy may z-fight, untested).
   - Risk to judge: faint glow texels can show again (the old OPEN haze,
     the box around the tubes). Judged at the saloon at 0 for colour and
     pop, against a vanilla Diamond City night shot; then North Gate and
     the Strip.
   - **Played 2026-11-09, against an FNV night shot:**
     - *The "ON" bulbs dark* (fixed, not built). The second O and the N are
       lit by `Bulbs_135:0`–`:2`, unlit alpha-tested shapes (threshold 70)
       with FNV's default falloff, two-sided. The light-cone fix made every
       two-sided falloff shape soft (soft depth 150). The bulbs sit 4–7
       units in front of the letter, so the fade put them under their alpha
       test. Soft_Effect now needs a blend too (`_unlit_shader`). Of 376
       candidate meshes, 30 shapes in 7 meshes change: the bulb signs
       (`nv_prospectorsaloon-neon_lights`, `lucky38entsignglow`,
       `lucky38signglow`, `nv_thetops-sign_lights`) and 3 opaque effects.
     - *OPEN's box* (cause found, not fixed). 13 triangles of
       `Object02:0` (about 107 × 64 units) map a faint full copy of the
       sign (bake median 0.071, 90th 0.133, alpha 255). The bake without
       the ^2.2 shows them at 0.36–0.67 linear at ×5, against 0.015–0.06
       before. The fix wants a floor that keeps the tubes' 0.4–1 cores;
       pick it from authored data first.
     - *SAL's box* (not found). Its texture is ruled out: the tube band's
       alpha is 173–255 and the tubes are thin ribbons. The flash peaks at
       about 4.4–8.6 linear red against vanilla tubes' ~1.6, so bloom is
       the lead.
     - *Windows:* FNV's are pale yellow-green too, with the grime of the
       glass visible; ours read flatter and brighter. Brightness and lost
       detail, not hue.
3. **<a id="route-horizon"></a>The night horizon glow** (built 2026-11-09,
   not played).
   - **Found:** FNV draws it with placed cards, not a weather colour or
     LOD: in WastelandNV's persistent cell, `NVStripLightsPollition` (×2),
     `…Dim`, `…RoundDim` (flat vertical cards up to 122k × 50k units,
     unlit, alpha-blended, vertex colour (0.89, 0.75, 0.60) at alpha 0.12
     fading to 0) and four `FXGlowSimpleFillHalf01Imposter` sheets. Every
     base runs `Lucky38LightScript` (0011B039): from 20:00 to 06:00 it
     plays `Left` (lit), else `Right` (alpha 0). All are region imposters
     (`StripImposterBlackMountain` and others), which the build left out
     with the skyline copies ([imposters](fo4_pipeline.md#imposters)).
   - **Built:** `spike/glow_cards.py` keeps an imposter whose mesh is only
     light (every shape unlit and alpha-blended) and places it Is Full LOD
     (REFR 0x10000) with persistent, as Fallout4.esm's `GSCraterClouds01`
     glow (0x10400; 1,309 vanilla refs are Full LOD). 38 of FNV's 290
     imposters qualify: the 8 glow cards in WastelandNV, their Dim copies
     in the Freeside and North Gate worlds, and 22 casino light overlays
     (Ultra-Luxe window glows, Tops and Gomorrah lights). The overlays'
     lit skyline buildings stay out, so their lights may float at night
     where FNV shows the building; judge from Freeside, North Gate and
     Black Mountain at 0. FO4 has no region gating, so the cards also show
     close by (FNV's `StripImposterClose` already lists Dim and RoundDim).
   - Suspected: a far Full LOD ref's script may skip its animation when
     its 3D is not loaded (`Is3DLoaded`), leaving it at its day state.
   - **Played 2026-11-09:** the Strip's glow from afar looks right. Close
     to Freeside the cards show as floating yellow lights and a solid
     yellow sheet (`FXGlowSimpleFillHalf01Imposter`, refs `001711BB` to
     `001711C2`): the "also show close by" above. Object LOD cannot stand
     in, since it is baked and cannot follow the night animation.
   - **The gate (built 2026-11-09, not played):** `spike/imposter_gate.py`.
     A card some region lists starts disabled. Cards listed by the same
     regions form a group (12 for FalloutNV.esm's 38; 32 for the 70 kept
     [since 2026-12-24](fo4_pipeline.md#distant-lights)). Each group gets a
     player ability of two `F3NV_ImposterGate` effects: one enables the
     group while one of its regions' watch globals is 1, the other disables
     it while all are 0, so a save made with the cards on corrects itself.
     The globals are [the region watch's](fo4_regions.md#built), polled
     from FNV's polygons; the 11 regions add 89 points. A start-game
     quest's player alias gives the abilities (ALSP), and an
     [older save](fo4_pipeline.md#alias-abilities) gets new ones on load. A gated card is
     written persistent: as a temporary reference its effect's `Cards`
     array bound `<nullptr form>` (the 2026-11-14 Papyrus log). FNV's own cell region
     lists name the same regions, but the region watch is the build's one
     region mechanism. Also open, the user's call:
     FNV hid the distant view in fog at a shorter view distance; ours shows
     plain, low-detail object LOD instead. Either distance fog or better
     LOD.
   - <a id="widened-lists"></a>**A mod that changes a master's lists (#713,
     written 2026-12-28, not built or played).** A mod may add its own region
     to a master's imposters (Strip Lights Region Fix: the Strip's lights
     show from more of the Mojave) or edit the master's region. The build
     groups the masters' cards again by the lists as the mod leaves them and
     compares each group with the masters' own. A group the masters do not
     have becomes an ability of the mod's own quest. A master's group whose
     cards changed keeps its ability, and the mod overrides its effects with
     the cards it has now, so no card answers to two groups. The masters'
     cards are read from their built `_HideEffect` records, since a mod's own
     export cannot tell which cards its master kept. `Cards` is a constant
     script property, so a running save takes the change too. A mod whose own
     card shares a master's group is added to that group the same way; before
     #713 its effects replaced the master's and dropped the master's cards.
     - Strip Lights Region Fix: 19 of FalloutNV.esm's 77 kept cards gain a
       region (9 `StripLightsRegion`, 10 `StripLightsRegionClose`), none
       loses one.
     - Two mods changing the same master group conflict and the last one
       wins, as in FNV without a region merger such as hNVSE's.
4. **<a id="route-lights"></a>Modern lighting, with a Classic switch**
   (built 2026-11-09, not played).
   - **Found (census 2026-11-09).** None of FNV's 8,376 placed lights
     casts a shadow or is a spotlight (`cell.light_data` carries FNV's
     flags, so every one converts as a non-shadow omni light), which is
     much of why interiors look flat beside vanilla. FNV's EditorIDs name
     each light's role: Amb 2,174 placed, Key 1,527, Fill 1,498, Kicker
     772, other 2,405 (fire, barrel, lamplight, neon, office, sewer…);
     warm 2,582 and cool 1,434 name the mood. Fallout4.esm's 801 LIGH:
     595 without shadow, 112 shadow spot, 86 shadow omni, 8 shadow hemi;
     non-specular 141, no rim 88, ambient only 6 (flag names from
     xEdit's `wbDefinitionsFO4.pas`). Vanilla's fill, bounce and ambient
     lights are nearly all plain shadowless lights (bounce: 67 of 74 no
     shadow, 9 non-specular). Shadowed lights per lit interior
     (Fallout4.esm, 442 cells): median 1, 75th percentile 4, 90th 6, max
     34; FNV's Key lights per interior: median 1, 75th 4, 90th 9, 95th 17.
   - **Built (`spike/light_roles.py`):** each Key light (a word "Key" in
     its EditorID) gets a copy casting an omni shadow (Shadow
     OmniDirectional 0x1000, `<EditorID>_Shadow`, FormID site `FNV shadow
     light`). In each cell the 6 widest Key references (a reference's own
     radius first; vanilla's 90th percentile) place the copy; the rest,
     and every Fill, Amb and Kicker light, keep FNV's shadowless light as
     vanilla's fills are. Colour, radius, position and fade stay FNV's.
     New records only; no existing FormID moves.
   - <a id="light-near-clip"></a>**Fixtures shadowing their own light
     (found 2026-11-11, Doc Mitchell's ceiling; built, not played).** A
     shadow light renders the meshes around it into a depth map: every
     shape whose shader casts shadows, from the light's point, beyond the
     light's near clip. FNV placed lights freely since none cast, so many
     sit inside their fixture: Doc's Key light (`00103E6E`) is 75 units
     under `LamplightChandelier`'s ceiling plate, 1.2 units from its
     center body and 5.7 from its arms; the three globes are 27 to 35 away.
     With the copy's near clip of 7.217, the arms and globes were drawn
     into the shadow map from close range and thrown across the ceiling
     several times their size: the blades are the arms, the far polygons
     the low-poly globes.
     - **Vanilla (Fallout4.esm, census 2026-11-11):** placed shadow
       lights take the base light's near clip: omni 7.2 (180 placed), 64
       (145), 32 (48); spot 64 (425) and 128 (260); 64 is the commonest
       overall. At fixtures it is the fix for this: cage bulbs with the
       light inside 64, oil lamps with the light 50–75 above the lamp
       64, spots inside ceiling lamps 64. The reference's own near clip
       (XLIG) is almost never set on an omni (2 of ~400). Vanilla's bulb
       shapes (LightbulbInside01Alpha, CageBulb01AlphaEmit) also cast
       nothing, NIF flag and BGSM alike, but glowing tubes and lit glass
       do cast (25 of 52 glow shapes), so "glows" is no rule.
     - **Ours:** every effect-shader shape already casts nothing (3,751
       in the deployed build) and hidden shapes are not converted; the
       meshes were never the cause.
     - **Built:** the `_Shadow` copy's near clip is 64
       (`light_roles.NEAR_CLIP`). Every one of FNV's 75 Key lights has a
       radius of 100 or more (the CK wiki: a near clip past the radius
       hides the light). 697 placements in FalloutNV.esm's 201 cells
       change; 6 have a reference radius (base plus XRDS) under 64.
       Things within 64 units of a Key light stop casting from it.
     - **Not done:** vanilla gives each shadow reference a depth bias
       (XLIG; all 1,106 that have XLIG, omni commonest 2.0); we write no
       XLIG. Doc's globes have FNV emissive white but convert with
       emissive black, so the globe outside the flicker sequence stays
       dark.
   - <a id="fill-marker"></a>**Fills are marked as fills (three rooms of
     each game look as they did before it, laptop 2026-12-30; not seen with path
     tracing).** A light with a word Fill, Amb, Ambi or Ambient in its
     EditorID, and no mesh of its own, is Non Specular (LIGH DATA 0x8000):
     it lights a surface but puts no shine on it (`light_roles.fill_flag`).
     - **Vanilla:** 15,145 of 39,211 placed lights with no role in their
       name and no mesh carry it, 459 of 941 Amb lights, 661 of 1,989
       Bounce lights; 39% in all.
     - **Ours, of all placed lights:** FalloutNV 3,533 of 8,047 (44%),
       Fallout3 6,578 of 11,777 (56%), DeadMoney 249 of 797 (31%),
       PointLookout 285 of 758 (38%). None had it before.
     - **Left alone:** Kickers, which are there for the shine (469 of 761
       in FalloutNV and all 539 in Fallout3 are brighter than 2); Key
       lights; and the electric arcs named Fill, which are visible sparks.
     - **Why:** path tracing makes its own bounced light, so a fake one
       comes on top. [Fallout 4 RTX](https://github.com/Kim2091/Fallout-4-RTX)
       (58244ef, read, not run) leaves a marked light out while a real one
       is near. By its rule that is 1,240 of FalloutNV's 7,414 interior
       lights (17%) and 1,384 of Fallout3's 11,737 (12%), against 40% in
       vanilla: ours stand farther from a real light. Its setting
       `FillLights=2` leaves out every marked light.
     - The mark is on the base light, so it also reaches a fill that is a
       lamp's only light: 61 of 188 [fixture lights](#fixture-lights) in
       FalloutNV, 134 of 192 in Fallout3. The path tracer keeps such a light
       unless a real one is near.
     - The Classic Look plugin does not take the mark off again.
   - **Later, separately:** FO4's fire add-on effects for FNV's flame
     cards and particles. Lamps with no light of their own have
     [their own plugin](#fixture-lights); vending machines and other glowing
     things the games never light do not (Fallout 34 does the machines by
     hand).
   - **The switch (built):** `py -3.14 -m fo4_import.classic_look
     --plugin <built FalloutNV.esm> --out <folder>` writes
     `FalloutNV - Classic Look.esl`, also the converter app's optional
     "Classic Look plugin" stage. Its masters are the built plugin's
     masters then the plugin, so it overrides on the built FormIDs:
     - every `_Shadow` light with its shadow flags cleared;
     - every FNV imagespace (TX00 under `Effects\LUTs\FNV`) on a
       Classic LUT (`Effects\LUTs\FNVClassic`): the built LUT after
       FNV's straight curve (`classic_look.fnv_tone`), exposure pinned at
       the old 1.40 (`classic_exposure`).
     FNV's interior contrast and brightness, which the old LUTs carried,
     are not restored. Ticking it on or off needs no new save.
   - **Checks:** the Prospector Saloon and Doc Mitchell's at night, the
     Lucky 38 casino and Vault 34 (dense lights), each Modern against
     Classic and FNV; frame rate on the same routes as the
     [speed gate](fo4_plan_world_look.md#goal).
   - Fallout 34 for contrast: interior knobs tuned by eye (light colour
     strength, ambient, per-cell exposure), fill "bounce" lights, and an
     optional Reactor ENB preset.
5. **<a id="route-grass"></a>Grass** (built 2026-11-09, not played): the
   flecks and the tip triangle ([grass 3](#grass-flecks)), colour and
   sway (grass 4 and 5). FO4's grass lighting (subsurface, backlight)
   stays.
6. The "flat New Vegas" look as a player choice is the Classic switch in
   [step 4](#route-lights).

## <a id="fixture-lights"></a>Lamps with no light

Made for both games and their DLC, and seen on the laptop on 2026-12-30
([#316](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/316),
[seen](#fixture-lights-seen)). `py -3.14 -m fo4_import.fixture_lights --export export/FalloutNV.esm
--plugin <built FalloutNV.esm> --out <folder>` writes the optional
`FalloutNV - Fixture Lights.esl`: a small shadowless light at each lit lamp or
sign the makers left without one. The same command makes one for Fallout3.esm
and for each DLC, from its own export and built plugin.

**How common it is.** Most lit fixtures without a light are not lamps: vault
walls, consoles, screens and Zeta's panels glow and were never meant to light a
room. Placements whose mesh is lit (`nif/lit_shapes.py`), and those with a light
within 128 units:

| | Interior | with a light | Exterior | with a light | Added |
|---|---|---|---|---|---|
| FalloutNV.esm | 11,226 | 5,266 (47%) | 378 | 110 | 210 |
| Fallout3.esm | 10,972 | 5,696 (52%) | 624 | 3 | 240 |
| Zeta.esm | 7,035 | 1,399 (20%) | 0 | 0 | 12 |
| Fallout4.esm (bases with a lit material and glow map) | 4,174 | 3,389 (81%) | 3,202 | 937 (29%) | |

The other DLC gain 3 to 44: ThePitt 44, OldWorldBlues 27, BrokenSteel 23,
Anchorage 14, PointLookout 9, HonestHearts 8, DeadMoney 5, LonesomeRoad 3.
Added lights are counted from the exports; a lamp a build does not ship gets none.

**The rule** (`spike/fixture_rule.py`), from the lights the makers placed:

- **Lit** is the mesh's emissive color, not its name or glow map: `metlight01b`
  (on) has a bright bulb, `metlight01` (the same lamp, off) has none.
- **A lamp** is a model with a light at one spot in its own space (within 64
  units) in at least half of its interior placements, 10 or more; with 5 to 9
  such placements, three quarters. That leaves 42 models in FalloutNV and 51 in
  Fallout3, 77% and 69% of whose interior placements have a light. On
  Fallout4.esm the same test picks 51 models, all lit lamps and signs, none of
  their Off or Broken copies.
- <a id="fixture-lights-named"></a>**A lamp its makers lit only sometimes** counts
  when they nearly always lit it where it stands alone. Most lamps without their
  own light are reached by another one (in FalloutNV 67 to 100% for most models,
  against 17 to 50% of the lit ones): one light serves several lamps. So only
  the placements no other light reaches say what the makers meant, and three
  quarters of them (5 or more) must have their own light. The model's file must be
  named a light, lamp, sconce, chandelier, lantern or candle, not off, broken, dim
  or a switch, with a lit part no longer than 256 (a string of bulbs is). Such a
  lamp gets a light only where none reaches it at all.
  - The lamps the first rule picks score 76 to 100% on this too, most over 95%
    (`dlc05light01`, with three such placements, 67%).
  - In FalloutNV `vlightr02` (99%), `dlc04lightwall01on` (89%), `hospitallight`
    (88%) and `dlcanchtentlight01on` (79%) pass and add 22 lights. Left dark:
    `lightceilingvault01` (60%), `spherelight` (42%), `lampgenericr01` (39%),
    `hdobsdeckintrecessedlighting` (38%), `sslamp02` (38%), `nvvlightr01` (2%).
  - It goes by game: Fallout3's makers lit `lightceilingvault01` in 87% of such
    places (Vault 101), New Vegas's did not (Vault 3).
  - <a id="fixture-lights-vault3"></a>An earlier form, a third of the placements
    reached by any light, added 348 lights in FalloutNV, 68 of them in Vault 3,
    which cost 17% of the frame rate there. Of those 68 lamps 30 stand in a light
    the makers placed and 9 beside a lit lamp; for 29 nothing says either way.
    The makers hung 49 of `Vault3a`'s 65 lights right under this lamp and left 43
    of the 93 without, and of its pairs within 300 units 10 are both lit where
    chance gives 30: they lit some and skipped their neighbors.
- **No light is added** (the first rule's lamps are served first) when one is within 128 units of the lamp's lit part,
  when the spot already gets half or more of another light's strength, or when 5
  lights reach it (the median at Fallout4.esm's interior lamps). In FalloutNV
  829 lamps without their own light stand in another one, in Fallout3 1,400.
- **State.** The light copies the lamp's enable parent, so both go out together.
  A lamp placed disabled, with a script, linked by another reference or named in
  a script gets none, nor does one lit by a region's daylight.
- **The light** is the nearest lit twin's in the same cell, else the model's
  commonest steady one, at the twins' spot and median radius, at most 244 (the
  75th percentile at Fallout4.esm's lamps; the median is 163).
- <a id="fixture-lights-enlarged"></a>**A lamp not at its own size** has its light
  moved in or out with it, as the makers do for shrunken ones (316 lights of both
  games fit that, 29 the lamp's own distance). For enlarged ones they do both (21
  and 32, by model: the fungus stalks scale, Rivet City's lamps do not), and give
  the light no more radius (1.02 to 1.05 times the usual). So an enlarged lamp's
  light moves out only while it still reaches the lamp, else it stays at the
  lamp's own distance.

**Where, by the first rule alone** (188 and 196 lights). FalloutNV: 147 inside, 41
outside, 60 cells. The largest groups are
cave fungus stalks (57), the casino sign `nv_casding03_cleanb_on` (15) and office and metro
lamps; `Lucky38positionb` and `SLCavernFireRootINT` gain 20 each. Fallout3: 168
inside, 28 outside, 77 cells; office lamps (53) and emergency lights (18);
`MetroCenter01` gains 16.

**Where, with the lamps lit only sometimes.** Every earlier light keeps its id
and place. FalloutNV gains 22, at most 5 in one interior (`Gomorrah01`), none in Vault
3; Fallout3 gains 44, 18 of them in `Vault112a`. Not seen in game.

**<a id="fixture-lights-dark"></a>Street lights and hotel lamps stay dark.** The
Lumen mod lights them, but FNV and FO3 made them switched off: `streetlight01` to
`03`, `lamppost01` and `02` and `hotellamp` have no glowing surface, and not one
of the 228 street ones placed in FalloutNV or the 552 in Fallout3 has a light beside it.
Lumen swaps in meshes of its own with a lit bulb. A light on ours would come from
a dead bulb.

**<a id="shadow-lights"></a>Is there a limit on lights that cast shadows?** Not one
like Skyrim's four. Fallout 4 draws each shadow light's map and then that light,
one after another, with no count in the loop, and has no setting for one.
Fallout4.esm's interiors hold up to 34 (`DunwichBorers01`); 78 of its 440 lit ones
hold more than 4, and up to 9 reach one spot (`HubrisComics01`). Ours hold at
most 6, with at most 3 reaching one spot. The cost is speed: each one draws its
surroundings again. Added lamp lights cast none.

**<a id="fixture-lights-plugin"></a>Why its own plugin.** It is made from a
finished build and can be ticked on or off. Its masters are the built plugin's
then the plugin. It holds copies of the cells it adds to and the new lights; it
edits no other record and moves no FormID. Its own ids are hashed from the lamp's
source FormID and kept in its ledger, so making it again keeps them.

- **Load it right after its plugin, before the DLC and mods,** so their edits of
  those cells win.
- <a id="fixture-lights-again"></a>**Each build of its plugin makes it again**
  (`build_steps.remake_lights`, 5 to 15 s;
  [#836](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/836)): it copies cells, and one left from an earlier
  build hides what changed in them (3 of the 66 cells in FalloutNV's after one round). A finished build looks in
  the mod folders beside its own for `<plugin> - Fixture Lights.esl` and runs the command above for each; so
  does `fo4_deploy`. Without one there, nothing is made. If it fails, the build still counts as finished and
  its log says `NOT made again`. The faces stage changes only NPCs, so it needs no other run after it. After a
  change to the rule itself, run the command by hand.
- A light is no part of a precombined mesh and no existing reference changes, so
  precombines or previs should stay valid. Ours are not built yet; the copied
  cells carry whatever the built plugin's cells say, so make this plugin after
  them.
- Moved into the main plugin later, the lights would get new ids there. Nothing
  refers to them and they keep no state in a save, so that costs nothing.
- **Not looked at:** lamps inside static collections (SCOL).

**<a id="fixture-lights-seen"></a>Seen in game** (`zz_look/12_fixture_lamps` and
`13_fo3_fixture_lamps`, each spot with the plugin off and on). The emergency
light of Springvale's school lights its wall and ceiling (picture 10% to 23%
brighter), the ceiling lamps of Vault-Tec's headquarters their own housings and
the ceiling, the Ultra-Luxe bath house's lamp the ceiling and a post; the
Chryslus building's barely shows. Nothing is too bright, and the frame rate
stayed within 4.

- **Vault 19 shows nothing:** its lamp gets the vault doors' red light, radius 32.
- **The Hoover Dam power plant is faint:** `OffRmLightHanging01` stands there at
  2.28 times its size. Its light hung 293 units below with a reach of 244 and
  showed nothing; [129 below](#fixture-lights-enlarged) it lights the lamp's own
  grille (3.3% of the picture by 3 or more of 255) and no wall of the tall hall.
  The warm haze there is the makers' own (three glows and a light beam), the same
  with our light off. The change moved 4 of FalloutNV's lights and no other in
  either game or their DLC.

## <a id="grass"></a>Part A: grass

Both engines grow grass at runtime:
- each ground texture (LTEX) lists its grasses;
- a grid every `iMinGrassSize` units is walked over the loaded land;
- at each point the texture there rolls its grass's density as a percent,
  and the slope and water limits apply;
- a tuft goes down with random jitter, height and colour variance.

So individual tufts never land in the same place in both games. The
amount, where grass can grow, and what a tuft looks like can match.

1. **<a id="grass-density"></a>Density from the two grids.** The games ship
   `iMinGrassSize` 80 (FNV, `Fallout_default.ini`) and 20 (FO4,
   `Fallout4_Default.ini`). FO4 therefore tries (80 / 20)² = 16× as many
   points on the same ground. The density scale becomes 1/16, written as
   that ratio in `grass.py`, in place of × 0.25 (which left the grass about
   4× too thick).
   - Density is a whole number. FNV's common 25–40 become 2, and the
     sparse 3–4 grasses keep a floor of 1, so the result is close but not
     exact.
   - Played check: the saloon shots, judged on how much of the ground the
     grass covers.
2. **<a id="grass-ground"></a>Where grass grows (bare patches).** Ground
   that is grassy in FNV is bare in ours (the saloon's front, the sign).
   The lead is the land texture conversion: FNV paints layers over each
   other, and FO4 stores shares, so we give each layer what the layers
   above leave showing ([land layers](fo4_spikes.md#spike-4-exterior)). A
   grassy layer under dirt or a road gets a small share.
   1. **Measure:** for every vertex of the saloon's cell, compare the
      dominant texture, and whether it carries grass, in FNV against ours.
   2. **Read both exes:** how a grass point picks its texture. It may take
      the highest weight, the top painted layer, or a roll by share.
      FalloutNV.exe and Fallout4.exe each need reading (the land weight
      code sits near `0x4B3A90` in FO4).
   3. **Fix in `land_layers.py`,** so the texture FO4 picks at a point is
      the one FNV's rule picks. Grass must not change the ground's look,
      so a layer's share moves only where the two rules disagree, and the
      change is measured as the count of vertices whose visible texture
      changes.

   **Found (2026-10-24):** the cause was the 4-texture limit, not the
   pick rule. In the saloon's cell 3 of 4 quadrants hold 7 textures and
   lost their only grassy one (`ScrubBarrenWastes02Grass`); over the
   region 345 quadrants lost one, grassy share fell from FNV's 17,543 to
   14,120 and vertices with any grass from 50,421 to 37,283. Now a grassy
   texture painted inside a quadrant (not only on its border, where
   `blend_borders` brings a neighbour's) replaces the lightest kept
   non-base, non-grassy one (`kept_textures`), and grassy textures keep
   FNV's share when the rest is renormalized (`_renormalized`; the
   leftover goes to the heaviest non-grassy texture). Result: grassy
   share 17,496, vertices with grass 50,159, grass dominant at 15,675
   against FNV's 16,908; 4.4% of all share moves; 22 quadrants still
   lose a grassy texture. Neither exe was read: keeping FNV's shares
   holds under either pick rule.
3. **<a id="grass-flecks"></a>Dark flecks and the tip triangle** (built
   2026-11-09, not played).
   - **FNV's grass shader** (`GRASS2000.vso`, `GRASS2001.pso`,
     `shaderpackage019.sdp`): vertex alpha only weights sway (sin × wind ×
     alpha², sideways); vertex RGB scales the sunlight term only; the pixel
     shader never reads vertex alpha. So FNV draws every triangle; the
     old lead (vertex alpha cuts triangles) was wrong.
   - **Cause: FNV clamps the grass texture, we wrapped it.**
     `TallGrassShader` (FNV decomp, `tallgrassshader.cpp` 0x00bac160)
     sets stage 0 to address pair 0, filled with D3DTADDRESS_CLAMP (3) in
     both directions; our grass BGSMs tiled (tile_flags 3) and the shader
     wrapped (clamp 3). UVs just past 0–1 then sample another grass in the
     atlas. The tip triangle is `GrassWasteland02.nif` (GrassWasteland02,
     02b): each of its 6 single-triangle blades has tip v = −0.013, so
     the top ~5% sampled the atlas's dark bottom row (140 opaque texels per
     blade, mean (77, 63, 33); clamped: 0). Also GrassWasteland04 (81
     texels, 18 of 54 triangles), 07 (140, orange), NVGrassGolf02.
   - **Built:** grass BGSMs `tile_flags` 0 and the shader `clamp` 0
     (`convert_static.GRASS_MATERIAL`, `_lit_blocks`), as vanilla's
     driedgrassobj01 and meadowgrassobj01 (20 vanilla BGSMs tile in
     neither direction; 16 of 81 vanilla grass shaders clamp 0). Grass
     BGSMs now carry `_grass` in their path, so no other shape shares one.
4. **Grass colour** (FNV's dry yellow reads green).
   - Not the textures (same as FNV's; wasteland atlas mean (115, 96, 66)),
     not which grass grows (40 of 52 ground links use the brown atlas),
     not GRAS colour range (a per-tuft brightness in FNV's shader).
   - FNV's vertex colour is warm and dark (red/blue 1.08–1.15, bases to
     0.18). Our grass lacked the lighting shader's Vertex_Colors flag
     (flags2 0x20), which every vanilla grass mesh with vertex colours sets
     (0x31, 0x21, 0x20000031); **built:** `VERTEX_COLORS` on grass shapes.
     FO4 then tints all light by it where FNV tinted sunlight only, so
     shaded bases come out a little darker (drift).
   - The rest is the tone: judge after [step 1](#route-tone).
5. **Sway.** GRAS wave period is already carried (`grass.pack_data`;
   FNV 10–100, vanilla 8–200). The Vertex_Colors flag lets FO4 read the
   colour stream for the sway weight. Whether FO4 weights by alpha or
   alpha² (FNV's) is unread (`Fallout4 - Shaders.ba2`); alpha stays as is.
   Vanilla grass with FNV-like shapes (MeadowGrassObj01, DriedGrassObj01…)
   was weighed as a replacement and rejected: GRAS colour range only
   scales brightness, recolouring means shipping altered Bethesda
   textures, and FNV's shrubs, stalks, lawn and golf grasses have no
   match.

## <a id="lighting"></a>Part B: lighting and colour

The steps run from the widest effect to the narrowest.

1. **<a id="weather-imagespace"></a>The weather's imagespace modifier** (the
   noon haze). Every FNV wasteland weather plays `NVWastelandIS`:
   - a tint toward amber (1.0, 0.737, 0.051) at 0.392;
   - brightness × 1.3 → 1.1;
   - HDR pairs 2, 4, 7, 8 and 11.

   Our weathers keep vanilla's imagespaces, so FO4's noon is clean, blue and
   saturated, and FNV's is hazy amber. How FNV evaluates a weather's
   modifier over its keys is unconfirmed, so that gets read from
   FalloutNV.exe first. Then the modifier converts into the FO4 weather's
   imagespace per time of day, through `imagespace.py`'s FNV-to-FO4 grading
   ([imagespace](fo4_spikes.md#spike-2-imagespace)).
2. **Sky and clouds.** Our weathers keep vanilla's cloud layers, so a clear
   FO4 noon has white cumulus on blue where FNV has grey-amber streaks.
   Convert FNV's cloud textures and colours into the FO4 weather's cloud
   layers. FNV's sky colours are already carried.
3. **<a id="night"></a>Night brightness.** Measured 2026-10-23 on matched
   saloon shots (`look_refs\saloon_night_fnv.webp`, `..._fo4_2026-10-23b`):
   - The road is FNV (37, 38, 44), nearly neutral; ours was (10, 19, 30),
     2× darker and blue.
   - The modifier's blue alone would make FNV's night strongly blue
     (red/blue 0.53); FNV measures 0.86. The GECK's rule fits instead:
     active tints average by their alpha, and `NVDefaultExterior`'s own
     orange tint (0.98, 0.57, 0) at 0.33 counts although its flags are 0.
     Night averages to (0.48, 0.50, 0.61) at 0.627, which predicts red/blue
     0.88. Day averages to a strong amber, as FNV's noon (road (112, 98, 63))
     shows; dropping the grading entirely made the day sky clean blue.
   - The modifiers' brightness (×1.3 by day) and contrast (×1.2 at night)
     don't fit FNV's measured levels, so only the tint carries
     (`weather_imagespace.tinted`).
   - With that tint our night road predicts (22, 24, 26) against FNV's
     (37, 38, 43): the right hue, about 40% darker. The gap is not FNV's
     eye adaptation: its blend's exposure is TargetLum ÷ max(adapted,
     TargetLum), at most 1, so adaptation only darkens a bright scene and
     never lifts a dark one (our dump and
     [NewVegasHDR](https://github.com/masonpetrosky/NewVegasHDR) agree; the
     bloom adds bloom × 0.5 over the same divisor). A night scene is shown
     at exposure 1, so the 40% comes from the light itself (the night
     weather's ambient and moonlight against ours) or from our fixed FO4
     exposure. NewVegasHDR names `shaderpackage017.sdp` as the package
     current GPUs load; our reads are from 019.
   - **The cause: ambient.** FO4 lights an exterior with the weather's DALC
     (six directional ambient colours per FO4 time), not NAM0's ambient
     type. Our weathers kept vanilla `CommonwealthClear`'s DALC, about
     (16, 21, 27) at night, where FNV's night ambient is (172, 170, 215):
     FNV's night is lit mostly by ambient, which is why its road shows a
     third of noon's (37 against 112). By day the two nearly agree (vanilla
     75–130, FNV (87, 105, 138)), which is why noon already matched. Each
     DALC took FNV's ambient at that time in all six directions, as
     interiors' XCLL does; since 2026-12-24 only the ground gets all of it
     ([by direction](#directional-ambient)). The fixed
     exposure is unchanged: noon matched with matching ambient.
     **Played 2026-10-23,** with the flat color: night and noon both close to
     FNV's shots (noon maybe slightly more yellow).
   - <a id="directional-ambient"></a>**Ambient by direction (built
     2026-12-24, not played,
     [#279](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/279)).** The
     flat color lit a wall and an underside like the ground, so shapes in
     shade had no form. The ground now gets exactly the same light as before
     and every other surface vanilla's share of it
     (`spike/weather_ambient.py`):
     - <a id="directional-ambient-axis"></a>**The axis.** A DALC's X+ X- Y+
       Y- Z+ Z- are the ways the light travels: **Z- lights the ground**, Z+
       an underside. Three sources agree. (1) Fallout4.exe's
       `BSShaderManager::SetDirectionalAmbientColors` (`f4_decomp`,
       0x1427D64E0; the same code in 1.11.240 at RVA 0x2182770) keeps the
       mean of the six faces and, per axis, (second face - first) / 2, so
       light on a normal n = mean + n.x (X- - X+)/2 + n.y (Y- - Y+)/2 +
       n.z (Z- - Z+)/2. (2) The composite shaders of `shaders011.fxp`
       (`dp4` of `cb2[6..8]` with (normal, 1)) apply it to the outward
       normal, in display colors, then raise to 2.2. (3) Vanilla's data: Z-
       is the brightest and bluest face (the sky) in 51 of 56 day and 51 of
       56 night DALCs, and where a side is brightest it is X- at
       sunrise (8 of 8 weathers) and X+ at sunset (14 of 15): light from a
       sun in the east, then the west.
     - **Vanilla's faces** (Fallout4.esm's 67 weathers with eight DALCs, those
       not flat; each face over the mean of the six, medians, by luminance):

       | | X+ | X- | Y+ | Y- | Z+ | Z- |
       |---|---|---|---|---|---|---|
       | Day | 0.95 | 0.79 | 0.86 | 0.91 | 0.75 | 1.58 |
       | Night | 0.92 | 0.72 | 0.78 | 0.77 | 0.75 | 2.04 |
       | Sunrise | 0.87 | 0.78 | 0.69 | 0.83 | 0.75 | 2.01 |
       | Sunset | 0.95 | 0.75 | 0.71 | 0.87 | 0.77 | 1.92 |

       By kind the Z- median is 1.46 by day and 1.92 at night for pleasant
       weathers, 1.78 and 2.32 cloudy, 1.86 and 2.44 rainy. Z- leans blue
       except at night (blue 1.03 to 1.08 of its share), Z+ is neutral. Fresnel is 1.0 on
       all 536; the specular color is black on 343 and otherwise mostly a
       grey-blue (94, 102, 105). Both stay the template's.
     - **What the surfaces get** (the formula above; walls and underside over
       the ground, medians; Fallout4.esm, Far Harbor and Nuka-World):

       | | Pleasant | Cloudy | Rainy | CommonwealthClear | CommonwealthRain |
       |---|---|---|---|---|---|
       | Day, mean wall / underside | 0.70 / 0.40 | 0.67 / 0.34 | 0.64 / 0.28 | 0.71 / 0.43 | 0.64 / 0.28 |
       | Night, mean wall / underside | 0.64 / 0.29 | 0.59 / 0.18 | 0.56 / 0.13 | 0.60 / 0.19 | 0.53 / 0.05 |

       CommonwealthClear fits the cloudy weathers too, so the shape is the
       one of the weather ours is a copy of (Clear, Rain for a rainy one),
       at the same time of day.
     - **The rule.** Per color channel, each surface's light is the template's
       share of the ground's, times FO3/FNV's ambient. The six faces written
       are those surface lights themselves: opposite faces sum to the same
       number, so FO4's formula gives them back, the ground's to the exact
       byte, and Z- never passes 255. FO4 blends DALCs linearly between times
       and weathers, so the ground is also exact in between.
     - **Dim weathers.** No surface goes under the template's own night
       (Clear: walls 25, underside 8) unless FO3/FNV's ambient already was:
       the direction is softened as a whole until that holds. Four Dead
       Money weathers (ambient 12 to 20) stay flat, and 11 others (six of
       them The Pitt's, in FNV's copy too) at one to seven of the eight times.
     - **Before and after**, all 143 weathers of FNV, FO3 and their DLC (139
       change; median display levels, before: every surface the ground's):

       | | Ground | Walls | Underside |
       |---|---|---|---|
       | FNV day | 104, unchanged | 74 | 44 |
       | FNV night | 85, unchanged | 51 | 18 |
       | FO3 day | 117, unchanged | 83 | 50 |
       | FO3 night | 83, unchanged | 50 | 16 |

       In linear light a wall gets 0.48 of what it did by day and 0.32 at
       night, an underside 0.15 and 0.03. `NVWastelandClear` at night: ground
       174, walls 104, underside 33 (vanilla's Clear: 42, 25, 8). A slope loses
       a little: at 30 degrees from flat its display level is 0.95 of the
       ground's at night, 0.96 by day (mean over the compass).
     - Interiors keep their flat color (`cell.lighting`, its own code).
   - FNV's HDR, read from `shaderpackage019.sdp`: an adaptation pass
     (`ISHDRADAPT`, length clamped from 0.01 to the upper clamp), then a
     blend that scales the scene by TargetLum ÷ the adapted luminance and
     adds bloom, then the cinematic. Grading comes before the output clips,
     so `imagespace.fnv_tone` no longer clips before `grade` (bright lights
     kept their colour and detail).

   The plan's original list follows. FNV's night is dark and blue-grey.
   Ours lights the ground blue-white and the sky purple. Likely causes,
   checked in this order:
   1. FO4's auto-exposure lifting a dark scene. FNV's HDR eye-adaptation and
      target-luminance fields were dropped; map them onto the FO4
      imagespace's exposure range.
   2. The night weather's sunlight and ambient (moonlight) colours.
   3. The vanilla night imagespace.
4. **<a id="emissive"></a>Glowing surfaces** (windows, the "ON" bulbs, the
   lamp head).
   - **What FNV computes** (read 2026-10-23). The lit glow pixel shader
     (`SLS2004`, `shaderpackage019.sdp`; `tools/disasm/sdp_extract.py
     --dir`) is `diffuse × (ambient + EmittanceColor × glow map + sun ×
     N·L)`, with no clamp of its own. The HDR pass clips later. There is
     no ×15 anywhere in this path (the old note was wrong).
     `EmittanceColor` comes from `0xBC6FE0`:
     - the shape's emissive colour (an animated one when a sequence plays),
       times its emittance multiplier;
     - the multiplier is skipped only when every channel is above 0.1 and a
       renderer flag (`0x11F941E`, set at `0x4DB0DE`) is off.
   - **Ruled out in play (2026-10-23).** Porting "skip the multiplier on a
     bright colour" took the saloon window's ×3 off and kept its grime. But
     it put out the neon "SALOON" letters (near-white colours with ×7.5),
     which FNV draws lit. So in normal play the flag is on and FNV applies
     the multiplier. The rule was reverted.
   - The window's grime shows in FNV, though, so something after the
     shader keeps it under white. Not eye adaptation, which leaves a night
     scene at exposure 1 (step 3); the lead is the shader's own sum
     (FNV lights in gamma space, so ×3 on a dim glow map stays under 1).
   - **The flag is `bDoHighDynamicRange`** (`0x4DB0DE` stores
     `bDoHighDynamicRange:BlurShaderHDR` and a runtime check), on in
     normal play: FNV applies the multiplier. The neon going dark under
     the skip rule was the activator not playing its loop (below).
   - **FO4's effect shader** (`shaders011.fxp`, the family at
     `0x249948`): texture × base colour × scale, then a lerp toward
     `colour × cb2[13]` by the lighting influence, then fog; no gamma
     step. FNV's multiplier scales a display colour and FO4's a linear
     one, so a neon overlay's scale is FNV's ^ 2.2 (OPEN ×2 → ×4.59;
     vanilla's neon BGEMs use 2 to 4.75). The lit glow's multiplier is
     unchanged for now: the window measures 1.17× FNV's mean already.
   - With ×4.59 the OPEN sign glowed and flickered, with a faint box
     around the tubes (played 2026-10-23): the shader shows its texture
     as linear, so a dim texel b shows as (b × scale)^(1/2.2). The
     overlay's baked texture, colour and animated keys are now all FNV's
     ^ 2.2 (`glow_image` with a cut, `shader_anim.to_linear`), so it shows
     FNV's b × colour × multiplier before the clip.
   - **The "O" stayed dim:** FNV adds the glow inside the light sum,
     d × (L + g × E), and clips; FO4 adds the overlay to the lit
     surface in linear light, and (d L)^2.2 + (d g)^2.2 is well under
     (d L + d g)^2.2 (the "O": red 0.6 against 0.87 at full flicker; its
     flicker keys average 0.51). An added amount can match only at one
     light level L. The overlay is now baked against FNV's wasteland night
     ambient (`NVWastelandClear` NAM0 night, 172, 170, 215:
     `shader_anim.NEON_REFERENCE`): each texel holds
     min(1, d (L + g E))^2.2 − min(1, d L)^2.2, FNV's clip included, with
     colour and scale 1. Flicker keys k map through
     ((L + k)^2.2 − L^2.2) / ((L + 1)^2.2 − L^2.2) (`neon_level`; at
     k = 0.5, 0.38). Vanilla builds neon the same additive way
     (DLC02 `NeonLetterKit01`: a lit letter plus an additive BGEM tube at
     ×1.25–1.5), as does the SelFNV sign mod (lit glow maps at ×1–3).
     Interiors are darker than L, so their overlays come out a little
     bright. **Played 2026-10-23: too dim to read as lit; replaced.**
   - **The FO4 route (decided 2026-10-23).** Matching FNV's display numbers
     through FO4's lighting only moves the trade-off, and stops at FNV's
     clipped value, so FO4's bloom never fires: no "pop", which the Strip
     needs. Glows now follow vanilla's own conventions per kind, ranked by
     FNV's multipliers (`nif/glow_scale.py`): FO4 = median_fo4 ×
     (FNV / median_fnv)^s through both games' median and 90th percentile,
     clamped to vanilla's range. Texture (diffuse × glow) and colour are
     FNV's, as vanilla neon uses its texture as authored.
     - Census, FNV (14,909 meshes): alpha-tested glows 1,224 shapes, median
       ×1.1, 90th ×2 (max 15, `clutter/signnv`); lit glows 1,853, median
       ×1, 90th ×10 (the ×10 are dungeon utility bays); unlit tubes 634,
       median ×1, 90th ×7 (`architecture/strip` 15 of the 88 at ×5+).
     - Census, FO4 + DLC (one per material family): additive glow BGEMs
       24, median ×1.8, 90th ×5, range 0.39–9 (neon letter kit 1.25–2,
       Mackie's Packie 4.75); lit glow BGSMs 150, median ×0.8, 90th ×1.7,
       range 0.05–10; lit windows ×0.5–1.
     - Result: neon ×1 → 1.53, ×2 → 5, ×3 and up → 9; lit ×1 → 0.8, the
       saloon window's animated ×3 → 1.15, ×10 → 1.7. Animated emittance
       keys map the same way (`glow_scale.map_keys`); colour keys stay.
       Unlit tubes keep FNV's values (blended ones drop the multiplier).
     - Played 2026-10-23: windows right; the "O" still flat and the OPEN
       panel hazy (raw faint glow texels × 5). Neon is parked until the
       Strip is converted. Last change made: an overlay bake is raised
       so its brightest texel is white (vanilla's tubes are full-range;
       the "O"'s glow map peaks at 0.47) and stored as linear light, which
       drops the faint panel glow to near black.
   - **<a id="lanterns"></a>Lanterns (2026-10-24).**
   - **Graveyard lantern** (`GraveLantern.NIF`, ref 0010B18C): its flame
     is an opaque unlit card, `LanternBloom`, texels (1, 0.95, 0.46),
     whose `Idle` loop holds emittance 14–15. The static conversion draws
     unlit shapes at ×1 but the animation carried ×15, which FO4's bloom
     blew out. Vanilla's lanterns and bulbs are lit glows at ×1–3
     (`metallantern01on` ×1), so an unlit shape's emittance keys now map
     through the lit-glow curve (×15 → ×1.9; the saloon's "ON" bulbs ×7.5
     → ×1.6). Played 2026-10-24: lantern right, but the bulbs went dark:
     their texels × vertex colour peak at 0.49 (the flame's at 1.0), so
     ×1.6 left them grey. The curve's value now applies to the shape's
     brightest texel (`convert_static.texel_peaks`, divided in
     `glow_scale.map_keys`): bulbs ×3.2, the flame unchanged.
   - **Saloon street lamp's light cone** (`IndFXLightRays01`, ref
     00109756): a two-sided, view-falloff beam (FNV's 0.985 → 0.174, the
     same values vanilla's beams use) cutting into the ground and lamp
     with a hard edge, seen as a ring from above. All 31 vanilla beam
     BGEMs set Soft_Effect (flags1 bit 30), depth median 150; an unlit
     falloff shape now does too.
   - **Animated signs (played 2026-10-23).** FO4 plays a mesh's own
     `Idle`/`SpecialIdle` loop on a static (vanilla: 30 of 31 such meshes
     are STAT or MSTT), not on an activator; an FNV activator with no
     script, name, water or station whose mesh loops is now a static
     (`Activators.ambient`): the saloon's "SAL" flickers. Its tubes are
     alpha-blended unlit strips whose texture fades to a faint glow; with
     FNV's ×7.5 emittance keys the faint texels lit a box. FNV clips the
     colour before blending, so a blended unlit shape drops the emittance
     channel (`shader_anim.blended_unlit`); alpha-tested ones (the "ON"
     bulbs) keep it, since their ×7.5 only clips to white.
   - FO4 keeps the energy and tone-maps and blooms it, so the same window
     is a solid, saturated yellow block.
   - A flat rescale was tried and reverted. The first plan was to derive
     each shape's emittance from both pipelines: the FO4 value whose output
     through FO4's tone curve equals FNV's clipped display colour, at the
     exposure FO4 uses for that scene. The FO4 route above (`glow_scale`,
     decided 2026-10-23) replaced it.
5. **Lights** (the lantern lighting the whole ground). Compare the
   lantern's LIGH (radius, fade, colour) and its emittance against FNV's.
   FO4's falloff already matches FNV's in linear light
   ([emittance](fo4_pipeline.md#emittance)), so a difference points at
   intensity, or at night exposure (step 3).
6. **The overall tone.** FO4's filmic curve and LUT against FNV's straight,
   clipped display colours. Decided 2026-11-09: FO4's curve and exposure
   stay, FNV's grading rides in the LUT ([tone](#route-tone)); the old
   flat look returns as the Classic switch ([lights](#route-lights)).

## <a id="found"></a>Also in the shots

- **Open water on the horizon** past the region's edge: the worldspace's
  default water plane where no land is built. A region-build artifact;
  the whole Mojave (and LOD) covers it.

## <a id="order"></a>Order

Superseded 2026-11-09 for lighting by the [FO4 route plan](#fo4-route-plan);
grass 1 to 3 below stand. The original order, kept for the record. Grass 1 to 3 are built, not played
(grass 3 on 2026-11-09). Lighting 3 and 4 are played (neon parked); lighting 1 carries only
the tint; lighting 2 and 6 are not done.

1. Grass 1 (density) and 3 (flecks): small; one play-test each.
2. Grass 2 (where it grows): measure, read both exes, then fix.
3. Lighting 1 (the weather modifier), then 2 (clouds): the biggest
   change to the noon look.
4. Lighting 3 (night), then 4 (glow), then 5 (lights).
5. Grass 4 (colour) and lighting 6 (tone), judged on the result.

Each step ends with new FO4 shots beside the FNV ones, and the measured
boxes, in the same folder.
