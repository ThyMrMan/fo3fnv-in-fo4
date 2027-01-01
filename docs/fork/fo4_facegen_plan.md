# Our own FaceGen heads, and FNV's hair

Plan, written 2026-11-10; much of it is now built. Our own FaceGen heads
are the only faces route since 2026-11-24 (commit `b98daa56`: no Creation
Kit). Everyone's own hair and beard convert ([own hair](#own-hair)), and a
mod's own eyes and face skin ([own heads](#own-heads)). The
dated sections below are the record. [Willow's diagnosis](#willow) fixed two bugs in the
slider route and led to the [revisit](#direct) framing the plan around
mods' own characters.

## <a id="goal"></a>Goal

Every converted NPC wears FNV's own face in Fallout 4: its full head shape,
its face colour and detail, and its own hairstyle and beard. Today the face
goes through FO4's sliders, and the hair is FO4's nearest match.

Two pieces, done in this order:

1. **Our own FaceGen heads.** We write the files the game draws per NPC,
   instead of the Creation Kit exporting them from slider values.
2. **FNV's hair as FO4 head parts.** Each FNV hairstyle and beard becomes an
   FO4 head part, used by those heads.

## <a id="willow"></a>What went wrong with Willow (2026-11-10)

NVWillow's Willow came out of the FO4 build as an older woman: wrinkled
skin, a rounder face, and a straight bob. Her FNV data: her own race
(`WillowRace`) whose female head mesh is FNV's stock `headfemale.nif`
(0.000 surface distance, measured) with the male head's `.egm`/`.tri` beside
it and no `.egt`, her own head skin (`characters\willow race\headhuman.dds`,
2048 px), her own hair (`WillowAlita`, `hairwillowalita.nif`) and eyes. Each
symptom has its own cause:

| Symptom | Cause | Kind |
|---|---|---|
| Aged, wrinkled skin | <a id="body-skin"></a>Every converted woman is a copy of Fallout4.esm's `DoctorAmari` (the `human_female` body rule), and her face texture set `FTST = SkinHeadFemaleOld` stayed on the copy. Men copy `DocWeathers`, who has none. The face fit never touched FTST. | Bug, fixed: a fitted copy drops the body's FTST, so the face uses HumanRace's default (`SkinHeadFemaleHero`), as the men's already did. |
| Her skin colour lost | <a id="race-skin"></a>The colour fit (variant T1) carried only the NPC's `.egt` offset onto FO4's own skin and threw the race's head texture away. Willow has no `.egt`, so her target was all zero: no tint layers, skin tone ×1.0 (Cass, a vanilla woman, gets 19 layers and a tone). The same loss hit 803 FalloutNV.esm NPCs on races with their own head skin (raiders' grime: 529; the Old and OldAged races: 211; children and ghouls are not fitted). | Bug, fixed: the race's skin minus FNV's stock skin of that sex (`characters\<sex>\headhuman.dds`, which every playable race uses) is added to the face texture the tint layers are fitted to, after the skin tone is taken. It never moves the tone: FO4's tone colours the body too, and FNV's body takes FaceGen colour (the race's body `.egt`) but not the head texture. With it in the tone, a Viper leader's tone fell to ×0.47/0.30/0.18; split, every sampled tone is unchanged. |
| Rounder face | The 28 sculpt regions captured 90.6% of her FaceGen shape (Cass: 90.9%), many controls pinned at ±1. Her head mesh is stock, so nothing was lost reading it. The rest is shape FO4's sliders cannot make. | Limit of the slider route; the [plan below](#direct) removes it. |
| A bob instead of her hair | Her hair is the mod's own; no FO4 hair shares its name or style group, so the coverage matcher picked the nearest FO4 cut (`HairFemale15`, colour `HairColor19DirtyBlond`). | Limit of the slider route; her own hair now converts ([own heads](#own-heads)). |
| Shape and colour drawn by the game, not baked | Her build ran no FaceGen stage (`spike.facegen`), so FO4 built her head from the record at run time. | Build step, not code. |

Not a cause: her race's FaceGen data is read correctly (the race's own
head, `.egm` and skin are the ones `fnv_npc` resolves), and the eyes match
(`FemaleEyesHumanBlue`).

Blast radius of the race-skin fix, two NPCs per race kind, tint fit before
→ after (share of the target captured; skin tone identical in all twelve):

| NPC (race) | Target, mean \|Δ\| /255 | Captured | Layers |
|---|---|---|---|
| NVMerchantMale (HispanicOld) | 6.1 → 8.9 | 34% → 26% | 17 → 25 |
| VStreetSS6Gambler01 (AfricanAmericanOld) | 5.6 → 7.7 | 20% → 23% | 26 → 25 |
| VStreetSS6Traveler02 (CaucasianOld, F) | 9.1 → 10.0 | 7% → 20% | 22 → 26 |
| VES09MerchantFem04 (AsianOld, F) | 0.2 → 5.7 | 0% → 34% | 3 → 23 |
| Narrator (CaucasianOldAged) | 6.4 → 17.5 | 22% → 31% | 20 → 29 |
| VFSGrannyGanger2 (CaucasianOldAged, F) | 8.6 → 10.0 | 9% → 11% | 19 → 21 |
| VFSGrannyGanger3 (CaucasianOldAged, F) | 8.5 → 10.0 | 2% → 6% | 22 → 24 |
| VViperGangLeaderMalePers (CaucasianRaider) | 5.4 → 54.3 | 23% → 40% | 23 → 35 |
| VViperGangLeaderFemalePers (CaucasianRaider, F) | 14.4 → 42.4 | 16% → 24% | 22 → 31 |
| Willow (WillowRace, F) | 0 → nonzero | 0% → 12% | 0 → 20 |

Raiders now wear their grime as tint layers on the face. FNV's raider races
have dirty bodies too (`Characters\Raider\UpperBodyMale.dds`), which FO4's
clean bodies don't carry, so the grime stops at the face, as it does on
FO4's own dirt-tinted raiders. A stock-skin face is bit for bit unchanged
(three of the six fit-version references; the other three are on Old and
OldAged races). `FIT_VERSION` is 2: every face refits once, and published
fit files of version 1 no longer install.

The female tint basis was measured on a copy of Amari with her old skin. At
the fit's 256 px working size the two skins differ by 2.35/255 on average
(95th percentile 6.6), against 4.8 for a typical face's target (Cass), so the
basis still serves. The calibration template now drops FTST too, and
the bases are now measured without the CK ([calibration](#calibration)).

## <a id="race-relief"></a>Old faces: the race's own wrinkle relief (2026-11-24, not yet played)

**Code:** `fnv_npc.fnv_relief`, `texture.fnv_turns`, `skin_seams.relief_texture`
(the skin step, `npc_skin.face_relief`).

Played after the [old face set](#age-face-set): better, but most of the
wrinkles and the aged look were still lost. FO3 keeps them in the old race's
normal map (`characters\old\headhuman_n.dds`, female `oldfemale\`): deep
forehead furrows and cheek, jaw and neck lines, where the stock
`characters\male\headhuman_n.dds` is smooth (red/green differ by 10.2/12.4
of 255 on average). No face ever read an FNV or FO3 normal map: a base NPC's
`_msn` was the face set's, an own face set's the copied FO4 default. FO4's
old set has finer wrinkles in another pattern, so FO3's dark wrinkle lines,
carried into `_d` by the [race skin](#race-skin), had no relief under them.

Now, like the race skin on `_d`, the race's normal map minus the stock
skin's is added to the face `_msn`, carried by geometry (`texel_map`) and
faded over `NECK_BLEND` above the neck seam; a race on the stock skin gets
none. It is added as height slopes (x/z, y/z) and renormalized: adding the
red and green themselves left 17% of the ear texels outside the unit disk
(drawn edge-on), slopes none.

The old face set stays. Census of the races that get a relief (mean slope
size; NPCs in FO3 / FNV):

| Races | Relief | NPCs |
|---|---|---|
| OldAged (`characters\old`, `oldfemale`) | 0.40 male, 0.14 female | 64 / 31 |
| Old (`characters\male\headhumanold`, female) | 0.016, 0.035 | 84 / 145 |
| Raider | 0.02 male, 0 female | 214 / 538 |
| Child, Ghoul | 0.07–0.31 | not fitted, so not skinned |

FO3 ages the Old races (Dad, Stanley, Ellen DeLoria) by colour alone; their
normal map is almost the stock one. Without FO4's old set they would lose the
fine wrinkles it gave them and gain nothing, so the relief goes on top of it.

- **Channels:** the static converter ships FNV/FO3 `_n` maps unchanged as
  FO4 normal maps. Measured on the maps themselves, the curl of a height
  field's normals (corr(dR/dv, dG/du)) is +0.51 for FO3's old map and
  +0.59/+0.66 for FO4's young and old head maps: green runs with texture v
  in both, so red/green turn with the UVs.
- **Half of it on Fallout 4's own face sets (#414, 2026-12-26, not yet
  played):** `npc_skin.BASE_RELIEF`. In a low sun from the side old faces
  looked streaked and burnt, more than FO3's do. The old face set has wrinkles
  of its own and FO3's came on top at full strength. Mean slope in the middle
  of the face:

  | | Man | Woman |
  |---|---|---|
  | FO3's own old map | 0.231 | 0.149 |
  | Vanilla's old face set alone | 0.154 | 0.173 |
  | Full relief on it (before) | 0.284 | 0.218 |
  | Half relief on it (now) | 0.211 | 0.188 |

  The young face set with the full relief is worse (0.345), not better. Only
  OldAged people change by an amount that shows. A race with a face set of its
  own keeps the full relief, which is all the wrinkles it has.
- **Turning:** the two heads' UV layouts turn against each other on the
  sides of the face (Tenpenny on the male template, FO4 u-axis in FO3's UVs
  over 16 texels: 10th/90th percentile −25°/+25°). Each texel's relief is
  turned by the closest rotation to its FO4 triangle's map from FO4 UVs to
  FO3 UVs (none on a folded triangle).

## <a id="age-face-set"></a>Old faces drawn on a young face set (2026-11-19, played: better)

Old NPCs looked far too young. A fitted copy drops its body's `FTST`
([body skin](#body-skin)), so every converted face used HumanRace's default
set (`SkinHeadFemaleHero`, `SkinHeadHeroMale`). The skin stage writes the face's
diffuse itself, wrinkles included, but the Creation Kit bakes the face's
normal and specular maps from the face set's `TX01`/`TX07`: a smooth, young
skin under an old face. Vanilla grades age by face set: 123 NPCs wear
`SkinHeadOldMale` (`128C59`) and 36 `SkinHeadFemaleOld` (`03C655`), besides
the women's MidAge and Weathered sets.

The authored age is the race's links (`RACE ONAM` Older, `YNAM` Younger, now
exported for FO3/FNV): an adult race has both, a child race only Older, and
the Old and OldAged races only Younger, pointing back at the adult race (FO3:
`CaucasianOld` and `CaucasianOldAged` both name `Caucasian`). A fitted NPC on
such a race gets the old set of its sex (`npcs.Npcs._aged`); an own face set
([own heads](#own-heads)) still replaces it. The links cannot tell Old from
OldAged, so both get the old set; FaceGen's own age control would, but the
converter does not read FaceGen's control file yet.

The skin stage took any `FTST` as an own face set; it now takes only one in
the plugin's own load slot (`facegen_skin.fitted_npcs`), so an old NPC keeps
the base NPC's T1 skin.

## <a id="texel-projection"></a>Blocky old faces: texels took a sample point's UV (2026-11-16, not yet played)

**Code:** `fo4_import/face/texture.py` (`texel_map`, `projected`).

In play, FO3's older characters looked burned or scarred rather than aged.
Their baked `_d` (Old Lady Palmer, and FNV's `VFSGrannyGanger2` alike) is
patchy in blocks of about 16 texels. `texel_map` gave each FO4 face texel
the FNV UV of the nearest point of `bake.surface` (21 points per FNV
triangle, `SURFACE_DENSITY` 6), so over the large forehead and cheek
triangles a whole patch of texels read one FNV texel. A young face adds
only the smooth `.egt` offset through it, so it hid; an old race adds its
wrinkled skin minus the stock skin ([race skin](#race-skin)), whose detail
came out as blocks. Each texel is now projected onto the nearest point's
triangle and takes that projection's barycentric UV (clamped inside), so
the race skin is sampled continuously. The rear head goes through the
same map.

### <a id="texel-facing"></a>Dark patches at the mouth corners: texels took the back of FNV's lips (#333)

**Code:** `fo4_import/face/texture.py` (`facing_points`).

Benny had dark red patches on the skin at both mouth corners. FNV's head
mesh has the inside of the mouth: triangles behind the closed lips, facing
into the head, drawn from a flat maroon strip of the head texture (about
110, 60, 52). FO4's mouth is wider and its corners lower, so placed on FNV's
head the skin there lay nearer to that hidden strip than to FNV's skin and
took its colour. Everyone had the patches; they show on a face whose FaceGen
colour is strong at the lips. Of sampled face colours, the outer mouth
corners were off by more than 35 of 255 on 32 of 260 in FNV and 20 of 120 in
FO3 (median 12 and 13).

A texel now takes the nearest point of FNV's surface that faces its own way
(normals less than 90 degrees apart). That moves 5,072 of 799,490 texels of
the men's face and 5,508 of 793,317 of the women's: along the lip line, the
edges of the eyelids and a few on the women's ears. Those reach a median 0.20
(men) and 0.12 (women) units instead of 0.18 and 0.09. The map is worked out
once per sex, so it costs about 0.05 s in all.

### <a id="eye-paint"></a>Dark upper eyelids: FNV paints the eyes on the skin (#354)

**Code:** `fo4_import/face/eye_paint.py`, called by `fnv_npc.bare_face`.

Women's upper eyelids carried dark blocks, seen on a blink or a downward
look; men had smaller dark, orange or white patches along the lash line.
FNV's head texture is painted with the eyes open: the lash line, the lid's
edge and the eye slit cover the three rows of triangles round each eye hole
(on women the outermost holds eye shadow). FO4's upper lid is folded away
while the eye is open, so placed on FNV's head all of its skin lay nearest
that strip. Near-black texels also make the FaceGen color's ratio to the stock
skin meaningless, hence the odd colors.

FO4's own face texture and lash meshes already draw lashes and lid edges, so
only the skin color is wanted: the three rows and the hole they surround are
filled smoothly from the skin round them, in the stock skin, the FaceGen color
and the race's skin alike. It fills 5,064 of a 1024 texture's texels and
changes 10,389 of 793,317 texels of the women's face and 9,371 of 799,490 of
the men's, all at the eyes. The face viewer's FNV side keeps the paint
(`fnv_npc.fnv_face`).

Tried first and dropped: matching lid to lid with both heads blinking (FNV's
`.tri` BlinkLeft/BlinkRight, FO4's LUprLidDn/RUprLidDn). The dark blocks went,
but the lash edges still met the painted rows, and leaving those rows out left
ragged steps where the upper lid met the lower.

### <a id="fnv-brows"></a>Two pairs of eyebrows: FO4's default brow under FNV's (#476, not yet played)

**Code:** `fo4_import/face/brows.py`, called by `npc_skin.base_face_texture`;
`face_tint.Face.brows`.

Elder Lyons had his own gray eyebrows and a dark pair just below them.

- **Cause.** HumanRace gives every face a brow unless the NPC lists one: Brow1
  (0x4CE) for men, FemBrow1 (0x4D6) for women, both at 1.0. The face FNV's
  color is painted on (the [tint basis](#calibration) baseline, the CK's
  default face) was drawn with it, so each converted face had it. Taking it out
  moves 10,277 texels of a 1024 `_d` by up to 111 of 255 (women 5,367, up to
  80); no other default layer moves one more than 22 but the skin tone. FO4's
  brow sits lower than FNV's, so it showed below. The `_msn` and `_s`, and the
  whole face of a race with its own face set, had the NPC's fitted FO4 brow, or
  that default.
- **Everyone had it:** all 5,281 fitted people of both games and their DLC
  (Fallout3 1,320, FalloutNV 2,741, Honest Hearts 151, Dead Money 19, Old World
  Blues 61, Lonesome Road 15, The Pitt 250, Point Lookout 219, Broken Steel 237,
  Anchorage 243, Zeta 25). FNV's brow mesh covered at most a third of it.
- **Leaving it out is not enough.** 3,615 of them have no brow mesh. Their brow
  is the one FNV paints on every head skin, and T1 loses it: it takes only the
  race skin's difference from the stock skin, which has the same brow.

**Now** a fitted face is drawn without FO4's brow layer, in all three textures.
The bare template is a calibration base of its own (`browless_face_<sex>.npz`).
For T1 the stock skin's brows are filled from the skin round them, as for the
[eye paint](#eye-paint), and what was taken out is added to the race's skin
(`brows.carried`), so the painted brow comes through and a race skin without
one stays without. The box filled is 0.2 to 1.3 head units over each eye hole,
0.5 past its inner corner and 0.6 past its outer; the painted brows are at 0.35
to 1.03. An own face set's texture is FNV's whole skin and has its painted brow
already; the brow meshes are now drawn over it too (they never were).

**Measured.** FO4 brow layers drawn: 5,281 people before, 0 after. One person
without a brow mesh for each race and sex (154 in the 11 plugins): the darkest
tenth of the painted brow is within a median 0.05 of the original's share of
the skin round it (0.72 against 0.73 on a plain Caucasian man); without the
carrying it would be up to 1.00, no brow, on the stock skins. On eight FO3 samples
the `_d` changes at the brows and in at most 5 texels elsewhere. The skin tone
moves by at most 1%. It costs about 15 ms a face. Twenty people were compared
with the original in the [face viewer](fo4_face_viewer.md).

The record still lists the fitted brow. It only counts where the game builds a
face itself. Children and other unfitted people keep FO4's face and its brow.

**Left:** a man's painted brow has a hard edge at its inner end on his left
side, where the [texel map](#texel-projection) jumps: neighboring texels there
take FNV texels up to 17 apart. Race paint has the same edge.

## <a id="direct"></a>Revisited: characters from their own data and assets

Revisited 2026-11-10 after Willow. The phases below stay; this section
reframes them around a mod's characters. Today a face reaches FO4 through
FO4's presets: sculpt sliders for shape, tint layers for colour, the nearest
FO4 hair. Whatever a mod authored that FO4 has no preset for is lost. The
direct route converts what the NPC and its race actually name:

| FNV authored source | FO4 output | Existing code | Today instead |
|---|---|---|---|
| The race's head mesh (a mod's own included) plus the NPC's FaceGen shape (FGGS/FGGA through the head's `.egm`) | The NPC's FaceGeom NIF, FO4's head with FNV's shape baked in, every part moved with it | `face.fnv_head`, `face.bake` (C1; C2 for a head of another topology) | sculpt sliders: 90.6% of Willow's shape by the fit's own measure; Doc measured 70% through the CK |
| The race's head skin (a mod's own included) plus the `.egt` colour, or the GECK's baked face (`textures\characters\facemods\<plugin>\<id>_0.dds`) when the plugin ships it | FaceCustomization `_d` (and `_msn`, `_s`) | `face.texture` (T2), `vanilla_face_texture` | tint layers: 12% of Willow's colour, 6–40% of the NPCs sampled above |
| The NPC's HAIR mesh and texture (a mod's own included), its HCLR | A hair HDPT per FNV hair, its `.bgsm`, a hair colour (CLFM) per distinct HCLR | `nif.headgear.worn` (FNV head-frame mesh onto FO4's head, skinned to HEAD), `face.hair` (FNV hair colour) | nearest FO4 hair by name, style, then coverage |
| The NPC's head parts (PNAM: brows, beards, lashes) and EYES texture | HDPTs of the same kind; eyes as a texture set on FO4's eye part | `fnv_npc.head_parts` reads them; `headgear.worn` places them | nearest FO4 beard; brows drawn into tints; nearest eye colour |

The slider fit stays and still writes the record: FO4 falls back to it
whenever it builds a face itself (no FaceGen file, or a mod like LooksMenu).
Both are written by the same build, so record and files cannot disagree
(the "dark face" cause).

**Cost, measured per NPC** (this session, one process, after its first
face; the first face per process pays 2.3–2.6 s more for the shared texel
map):

| Step | Time |
|---|---|
| Read the FNV head and FaceGen shape | 0.00–0.46 s (the head mesh is read once per process) |
| Bake the shape into a FaceGeom head (C1) | 0.15–0.24 s |
| Colour pieces (race skin, `.egt`, stock skin) | 0.16–0.36 s |
| Face texture at vanilla's 1024 px (T2) | 0.8 s |
| `_d` to DDS, then the vanilla re-encode | 0.3–0.8 s + 0.7–0.85 s (one texconv run would do both) |

About 2 s per NPC per worker, against the slider fit's 0.45 s
([pool](fo4_build_speed.md#face-pool)) and the CK's ~2 s per NPC run
serially through MO2. *Estimate, not run:* the game's 2,130 faces on 8
workers is about 9 minutes cold; a mod pays only for its own NPCs (NVWillow
has 11 NPC_ records). After that the files are cached per NPC, keyed on its
face fields, head parts and race assets. Unlike the face fits, the files
cannot be published: they are made from Bethesda's head meshes and
textures, so each machine builds its own (the collision cache's rule).
Hairs and head parts convert once per asset (FalloutNV.esm has 67 HAIR,
NVWillow 2), not per NPC.

**What it fixes beyond Willow:**

- Every converted face's full shape and colour, not FO4's preset space;
  today's game build ships no FaceGen at all, so the game builds every face
  from the record at run time.
- Every mod's own heads, skins, hairs, brows, beards and eyes, which have
  no FO4 preset by definition: companion mods, race mods, hair packs.
- FNV's own raiders (grime), Old and OldAged races (wrinkles) exactly,
  where the tint layers above capture 6–40%.
- No Creation Kit or MO2 for faces, so the [app](fo4_gui.md) can build
  faces on any machine.

<a id="race-bodies"></a>**Race bodies: the rest of a custom character.**
Asked 2026-11-10: should the direct route cover bodies too, for a fully
custom character? FNV authors bodies per race, not per NPC, and mods do
ship them. Census of the exported plugins' races naming body or head assets
FalloutNV.esm doesn't (shipped in each export):

| Plugin | Races | Own body assets |
|---|---|---|
| NVWillow | WillowRace | `femaleupperbody.nif` and both hands, `upperbodyfemale.dds` and `handfemale.dds` (2048 px), plus her head and teeth textures. Her body mesh is not FNV's: 10,109 vertices against the stock 4,023, mean 1.06 units off the stock body's vertices (95th percentile 2.7, max 4.6), no `UpperBody` underwear shape |
| HonestHearts.esm | 6 tribal races (White Legs, Dead Horses, Sorrows) | `femaletribalupperbody.nif`, `nvdlc02sorrowupperbody.nif`, tattooed body, hand and head textures per tribe and sex |
| LonesomeRoad.esm | MarkedMenGhoul | body, hand and head textures |
| DeadMoney.esm, OldWorldBlues.esm | Christine; Lobotomites | head textures only (the [race-skin](#race-skin) fix already carries them) |

Today all of these become FO4's own body (the `human_female` or
`human_male` copy's) and FO4's body texture: Willow's body, the tribes'
tattoos and the Marked Men's skin are lost.

FO4's mechanism for an NPC's own body is its skin: the NPC's `WNAM` names
an ARMO whose ARMA holds the body mesh and texture. Vanilla uses it at
scale: 375 HumanRace NPCs in Fallout4.esm name one (`SkinNakedDirty` 337,
`SkinRaider` 18, `SkinNaked` 16, `SkinOldNaked` 3), the same dirty, raider
and old bodies FNV makes with races. So a race with its own body assets becomes
one FO4 skin per race and sex: its body mesh retargeted onto FO4's skeleton
with its own UVs, so its own texture applies as is, and its NPCs' `WNAM`
names it. The retarget is the outfit code's job already (`nif.outfit`: FNV
mesh onto FO4's skeleton and body, FO4's weights at each vertex).

Where it belongs: **the race skin with the direct route** (it is the same
input, the race record's parts, converted once per race like the head
skin, and it is what makes a mod's character whole), **the mechanics with
the [CBBE and BodySlide](fo4_bodies_cbbe.md) plan** (the body choice, bare
skin inside outfits, FNV's underwear shapes, weights). The two meet at bare
skin: an outfit's bare skin is drawn with FO4's body texture today, so a
tattooed tribe loses its tattoos wherever an outfit shows skin, as FO4's
own body texture does with CBBE. FO4's ARMA has Skyrim's answer:
`NAM0`/`NAM1` (male/female skin texture) and `NAM2`/`NAM3` (skin texture
swap lists; xEdit `wbDefinitionsFO4.pas`), present in Fallout4.esm's ARMAs.
Unverified in game: that an outfit's bare skin takes the wearer's skin
texture through them.

<a id="race-skins"></a>**Built: raider races on FO4's dirty skin (2026-11-21,
not yet played).** Replaced 2026-11-22 by a look skin per race
(`spike/race_skins.py`; [race looks](fo4_look_races_plan.md#body));
`npcs.RACE_SKINS` is gone. Census of each exported race's body (the second
`{sex}Part[0]` entry; the export lists head parts, then body parts, under
the same keys):

| Body texture | Races | NPCs |
|---|---|---|
| Stock (`characters\male\upperbodymale.dds`, `female\upperbodyfemale.dds`) | the playable races, Old and OldAged, DM's Christine, OWB's Lobotomites | most |
| Raider (`characters\raider\…`, `raiderfemale\…`) | four Raider races | FNV 538, FO3 214 |
| Ghoul, child | own routes (ghoul and child bodies) | |
| Their own (HH's six tribes, LR's MarkedMenGhoul, NVWillow) | step 2: a skin per race | HH 159, LR 84 |

FNV's Old and OldAged races use the stock body: only their heads are aged
([age face set](#age-face-set)), so they get no old skin. Fallout4.esm's
human skins name their textures in the body addon (`NAM0`/`NAM1`):
`SkinRaider` (19 NPCs) uses SkinNaked's clean textures, and only
`SkinNakedDirty` (337) has dirty ones. FNV's raider body is its stock body
darkened by 46 (male) and 39 (female) of 255, at 256 px; FO4's dirty body is
its clean one darkened by 11 and 13. So `npcs.RACE_SKINS` maps both raider
textures to `SkinNakedDirty`, given as `WNAM` to the converted human of
such a race (`Npcs._skin`), before the tags vanilla's 1,162 `WNAM` come
right before. The faces stage's neck fade reads the NPC's skin, so their
faces blend into the dirty body.

<a id="skin-swap-test"></a>**Test plugin: does an outfit's bare skin take
the wearer's skin? (2026-11-21, played: no).** Only 22 of
Fallout4.esm's 739 `ARMA` set a skin texture (`NAM0`/`NAM1`): the naked
bodies and hands, synths, and one piece of clothing (Cait's bandolier,
`SkinBodyMale_1`). Vanilla's raider harness
(`Armor_GunnerRaider_Underwear2`) draws its bare skin the way our
converted outfits do, a shader type 5 shape on the clean `FemaleBody_d.dds`,
and the dirty-skinned raiders wear it. `spike.skin_swap_test` writes
`F3NV_SkinSwapTest.esl` (masters Fallout4.esm, FalloutHelpers.esl,
FalloutNV.esm) with five copies of DoctorAmari that stand where placed:

| NPC | Skin | Outfit | Shows |
|---|---|---|---|
| Skin test 1 | clean | FNV's prewar negligee | the control |
| Skin test 2 | SkinNakedDirty | the negligee | whether our outfit's skin takes the wearer's |
| Skin test 3 | clean | a negligee copy whose addon names the dirty body textures | whether the addon's fields drive it |
| Skin test 4 | clean | vanilla's harness | vanilla's control |
| Skin test 5 | SkinNakedDirty | the harness | what vanilla does |

If 5 is dirty and 2 is not, our outfits miss what vanilla's have; if both
are, race skins carry into outfits for free; if 3 is dirty, an outfit can
name a race's skin itself. Their faces may draw dark: the copies have no
FaceGen, which doesn't touch the body.

**Played (user, 2026-11-21): only test 3 is dirty.** 2 and 5 draw clean
bare skin. The wearer's skin (`WNAM`) never reaches an outfit's
bare-skin parts, not even vanilla's harness. Only the outfit's own addon
fields (`NAM0`/`NAM1`) change them, as Cait's bandolier does. So vanilla's
337 dirty raiders look dirty only when stripped, and so do ours (step 1,
[race-skins](#race-skins)). One catch: the skin step fades a face's neck
into its skin's body texture (`facegeom.body_addon` reads `WNAM`). A
clothed raider's face is therefore faded to the dirty body while the
outfit around the neck draws the clean one.

**FNV does carry the wearer's skin into outfits.**
`BipedAnimHelper::ApplySkinTextures` (`references/fnv_decomp`,
`bipedanim.cpp`, FNV 0x004AF490) walks every shape of each equipped biped
model. It sets texture 0 to the race's body texture for the NPC
(`TESRace::GetSkinTextures`) on every lighting property with flag bit 10
whose shape name starts with one of five skin names
(`GetBipedObjectFromShaderProperty`: upper body or a hand). FNV's
`armor\raiderarmor04\outfitm.nif` has one such shape, `Arms01` (shader
type 14 `SHADER_SKIN`, flags `82000403`), authored on the stock
`characters\male\UpperBodyMale.dds`; `outfitf.nif` is the same with the
female body. So in FNV a clothed raider's bare arms are dirty. FO3 has the
same raider races (the head and body textures above).

Fallout 4 has no such swap. In Fallout4.esm the only addons naming a skin
texture are the skins' own (naked, old, ghoul, child, synth), Cait's
bandolier and the BoS officer's under-armor (`SkinBodyMale_1`). Each names
one fixed texture for every race it serves. The DLC masters add none
dirty either: Far Harbor's Chase jacket, Nuka-World's glowing ghoul and
animatronic skins, and Vault-Tec Workshop's armor-rack mannequin. A dirty
raider stays dirty only where the skin itself draws: the body when stripped,
and the hands (`NakedHandsDirty`, `SkinNakedDirty`'s hand addon), which most
outfits leave bare. One addon field differs: three synth arm pieces
(`AA_Synth_LArm_*`) name a "Skin Texture Swap List" (`NAM2`), and its one
entry is the material swap `SynthArmorDirty`. That swap dirties the armor's
own materials, not the skin. When the engine applies it is undocumented (the
CK wiki lists the field bare) and not yet traced. So matching FNV means outfit
addons that name the dirty textures (test 3's mechanism), worn only by
dirty-skinned NPCs.

**Order:** phase 1 (write the FaceGeom NIF ourselves, checked against a CK
export), then phase 2 (shape) and phase 3 (texture) together, since
Willow's look needs both; phase 4 (hair and head parts); then race bodies,
once the CBBE plan's body choice exists for them to follow. Unknowns are
listed [below](#risks); the first to settle is whether the game draws our
FaceGeom NIF for an NPC whose record also carries sliders (it should, as it
does the CK's).

## <a id="worn-parts"></a>Built: FNV head parts not drawn as hair, worn (2026-11-13)

**Code:** `fo4_import/spike/own_heads.py` (`_worn_part`), `fo4_import/spike/fnv_npc.py` (`worn_parts`).

FNV's `Eyepatch.NIF` is the one game head part whose mesh names no hair layer
([spike 2](fo4_spikes.md#spike-2-hair)); placed as a brow it was painted onto
Tommy Torini's face texture. Each such part, in any plugin, now becomes its own
FO4 head part:

- **Record:** a new HDPT per FNV HDPT FormID and sex (`derive_formid('FNV own
  head', 'PART <FNV HDPT> <sex>')`, the mesh is fitted per sex): EditorID
  `FNV_<EditorID>_<sex>`, MODL, DATA the sex bit, PNAM 0 (Misc), NAM0/NAM1 its
  chargen `.tri`, as the own hair's. Vanilla's model: Nick Valentine's misc
  parts (`SynthGen2SkinValentine`, `SynthGen2PartsValentine`: PNAM 0, not
  extra parts, listed on the NPC). Of Fallout4.esm's 148 Misc parts 145 are
  extra parts (hairlines); HumanRace's defaults hold no Misc part, so adding
  one hides no race default in the CK's or our FaceGen part list.
- **Mesh:** `Equipment.head_worn`, as the own hair: the FNV static conversion
  (its own `eyepatch.dds` and `_n`, no hair tint) fitted to FO4's head and
  skinned to HEAD, one segment on slot 32 (FaceGen Head), the slot of
  vanilla's eyes (82 of 85) and mouths: FNV draws head parts as part of the
  head, so what hides FO4's head hides it.
- **NPC:** `head_parts_edit` adds it after the chosen parts. Our FaceGen
  (`facegeom.head_parts`) and the CK draw every non-extra part the NPC lists,
  so the FaceGeom carries it with no FaceGen change.

FalloutNV.esm: 13 NPCs list the eyepatch, 10 of them built and face-fitted
(6 men, 4 women), so 2 new HDPT records, 2 worn meshes and 2 chargen `.tri`
files. Measured on the built plugin's ledger (496,896 ids): both keys new,
their ids in neither the ledger nor the plugin, 0 existing ids moved.

## <a id="head-files"></a>A head's companion files, and heads without them (#368, #371, 2026-12-26)

FNV loads a head mesh's `.egm` (shape modes) and `.egt` (skin color modes) by
path, so a mod's own copy of a head still uses the game's. We looked for them
beside the mesh the layers gave. YUP ships `headghoul.nif` and
`headghoulfemale.nif` alone; nobody was hurt, since the build fits no face to a
ghoul body, but a mod doing the same to a human head would stop.
`fnv_head.head_file` now looks each file up on its own.

A head with no `.egm` anywhere has no shape modes and stays the mean head. A
hair mesh with no shape chooses no hair, and `own_heads` then gives the person
the hair part with no mesh. A hair texture no layer holds is drawn as the hair
color alone, and eyes without theirs keep the default ones. Counted over 19
exports (the textures over 12):

| Fault | Where |
|---|---|
| Head with no `.egm` in any layer | Master Build: `TFJack` (`TFTeamJack`) and `TFRobotRace`, both sexes |
| Head whose `.egm` is only in its master | YUP: the two ghoul heads (`Ghoul`, `MarkedMenGhoul`) |
| Hair mesh with no shape | Master Build: `TFAfricanHair` |
| Hair texture in no layer | Master Build: `TFHairMessyJack` (`TFTeamJack`) |
| Eye texture in no layer | Master Build: 4 `TFDEye*` eyes, 28 people |

## <a id="own-heads"></a>Built: a mod's own hair, eyes and face skin (2026-11-11)

**Code:** `fo4_import/spike/own_heads.py`, `fo4_import/nif/hair_mesh.py`,
`fo4_import/face/eyes.py`.

The play test after the fixes above still did not read as Willow: an FO4
bob, darker and older skin, FO4 eyes. What the mod ships and why each was
lost:

| Part | NVWillow ships | Lost because | Now |
|---|---|---|---|
| Hair | Its own HAIR (`WillowAlita`: `hairwillowalita.nif`, `hairalita.dds`) | FO4 has no preset for it; the matcher picks the nearest vanilla cut | The mod's mesh, worn on FO4's head, as a new hair head part |
| Face skin, freckles | Its own race skin (`characters\willow race\headhuman.dds`) | Tint layers approximate a texture with 20 sliders; FO4's face set is FO4's skin | A per-NPC face texture set whose diffuse is FNV's whole face |
| Eyes | Its own EYES (`willow race\eyes\bluedarkeye.dds`) | The matcher picks the nearest vanilla eye colour | A copy of the chosen eyes on FNV's eye texture |
| Face shape | Stock head, FaceGen shape | Sliders capture 90.6% | Unchanged (sliders; see below) |

The trigger is authored: the NPC's HAIR, EYES or RACE record is one the
plugin makes (its FormID in the plugin's own load slot, so not an override
of a master's record: YUP's fixes to vanilla ghoul races would otherwise
qualify), the plugin has masters, and for the face skin the race names a
head texture other than FNV's stock one (a new race on the stock skin
gains nothing over the sliders). A game plugin (masterless) keeps the
slider route for every NPC, so FalloutNV.esm's output is unchanged.

Census of the exported plugins (NPCs reached; new records at most, as only
placed, face-fitted NPCs are built):

| Plugin | Hair | Eyes | Face skin | New records |
|---|---|---|---|---|
| NVWillow | 1 | 1 | 2 | 5 |
| HonestHearts.esm (tribes' war paint) | 0 | 0 | 159 | 9 |
| OldWorldBlues.esm (Lobotomites) | 0 | 0 | 59 | 10 |
| LonesomeRoad.esm (Marked Men) | 0 | 0 | 84 | 2 |
| DeadMoney.esm (Christine) | 0 | 0 | 2 | 1 |
| every other export | 0 | 0 | 0 | 0 |

A face set depends only on the race, sex and FaceGen colour (FGTS), so
NPCs sharing them share one: Honest Hearts' 159 NPCs need 9. Cost per new
part: 1.7 s for a face set (a White Legs guard), 8.6 s for Willow's three
(the first hair also pays the head fit and 3.6 s reading vanilla's split
hairs: 342,286 triangles, 66% of them in the top).

The game builds every face from the record at run time (no FaceGen files
ship), so each part goes in through the record:

- **Hair** (replaced: [own hair](#own-hair)): `Equipment.head_worn` puts the mod's hair mesh on FO4's head
  as headgear already is (fit of FO4's base head onto FNV's, skinned to
  HEAD). Vanilla hairs split their triangles into slot 30 (the top, hidden
  under hats) and slot 31; a converted triangle takes the split of the 25
  nearest vanilla hair triangles (both sexes' split hairs; leaving each
  vanilla hair out in turn, 90.5% of its triangles agree). FO4 tints hair
  by HCLF through the hair shader; FNV draws texture × 2 × HCLR blended
  with its `_hl` layer, which no FO4 hair colour matches, so the colour is
  baked into a copy of the texture and the material does not tint. The
  material copy is set as vanilla human hair's (alpha test at 90,
  two-sided, no glow; the converted static had made FNV's `_hl` layer a
  glow map) and the shapes take vanilla hair's commonest NiAlphaProperty
  (4844, 90: alpha-tested, unblended; 62 of 92 hair shapes, FaceBones copies left out). A vanilla hair HDPT is only EditorID,
  model, DATA and PNAM (no morphs, no RNAM: `HairFemale15`), so the new one
  is the same. It replaces the chosen vanilla hair and its extra parts (its
  hairline belongs to that cut). HCLF stays: it colours facial hair.
- **Face skin:** a copy of HumanRace's default face set (`DFTF`/`DFTM`)
  whose diffuse is `texture.face_texture` T2 (race skin, FaceGen colour) on
  FO4's face UVs; FTST names it. FTST is what gave every woman Amari's old
  skin ([above](#body-skin)), so the game draws it. The texture holds the
  colour the tint layers approximated, so their complexion layers go to 0
  (the brow layer stays in the record, [not in the texture](#fnv-brows)) and the skin
  tone takes T2's scale.
  - The game draws a face set's raw diffuse brighter than the file: at the
    default tone, the CK's export of a default face (the tint basis
    baseline) is the raw `basefemalehead_d` ×1.32/1.43/1.51 per channel
    (male ×1.57/1.77/2.07), within 5/255 on average. T2's tone compares
    FNV's face with that drawn colour (`face_texture(..., shown)`); against
    the raw file Willow's tone came out ×1.6–1.8.
  - As in T1 ([race skin](#race-skin)), the race's own skin never moves
    the tone, which colours the body too: with it in, a White Legs guard's
    war paint took the tone to ×0.55/0.34/0.32. Without it: White Legs
    ×1.08/1.08/1.15, Willow ×1.16/1.17/1.22 (FNV's stock skin is a little
    paler than FO4's default). Willow's paler race skin stays on her face
    only until her race body converts ([race bodies](#race-bodies)).
  - Shape stays with the sliders: the stock head plus sliders is 90.6% of
    her FaceGen shape; the rest needs our own FaceGeom NIF ([phase 1](#phase-1)).
- **Eyes:** FNV paints lashes and shadow round a centred iris; FO4's eye
  texture is a clean sclera with the iris low. `face.eyes` carries the
  colour by geometry: each FO4 eye texel's direction from its eyeball's
  centre (least-squares sphere) picks the FNV eye sample facing the same
  way. The chosen vanilla eyes and their texture set are copied, the copy's
  `TX00` the result, its extras (wetness, lashes) kept.

Every record is new, keyed by authored data (`derive_formid`, site
`FNV own head`): no existing FormID moves.

### <a id="own-hair"></a>Everyone's own hair and beard (#350, 2026-12-25, not yet played)

Code: `spike/own_hair.py`, `nif/hair_mesh.py`. Its shine along the strands:
[hair shading](fo4_hair_shading.md#flow). Its finer
textures: [finer strands](fo4_hair_shading.md#strands).

Every person fitted a face wears FNV's own hair and beard, in their own hair
color. That holds for the games, their DLC and mods. Before, only a mod's own
hair converted, and everyone else took FO4's nearest style.

- **Where it sits.** FNV draws a hair by its vertices as they stand and
  ignores its shapes' own transforms. We applied them, which put some hairs in
  the wrong place. `hair_mesh.fnv_hair` now reads the raw vertices.
- **Which head it was made for.** An old race's hair is made for the old head.
  Placed by the ordinary head, 22% of `HairBaseOld` stands under the skin; by
  `headold.nif`, 0.8%. So a hair or beard is placed by the head mesh of its
  wearer's race, and there is one part per head it is worn on. Master Build has
  people on 15 head meshes other than the ordinary two.
- **Shaved hair and stubble.** Doc Mitchell's balding hair is mostly softly
  transparent, and the static route made it an unlit effect. Our meshes are
  built from FNV's geometry straight away. A mostly transparent texture gets
  vanilla shaved hair's material (`hairshaved_lgrad_8bit`), any other vanilla
  short hair's (`hairshort_lgrad_1bit`).
- **<a id="beard-textures"></a>Beard textures (2027-01-01, not built or played).** FNV makes its beards from
  a dozen meshes and four textures: `BeardThin` (stubble), `BeardCircle`, `BeardFull`
  and `BeardLincoln`, the last on most of the meshes. 24 of the 61 head parts of either game put
  another on theirs with an alternate texture (`MODS`), which the export drops, so a
  thin goatee or mustache came out as the thick Lincoln one. It is read now
  (`fnv_npc.part_texture`) for our beards, the choice of FO4's nearest and the
  face viewer: 265 people in FalloutNV and 114 in Fallout 3. Only their faces are
  fitted again: the texture joins a fit's key where a part has one.
- **Beards.** The first part is a facial hair head part, and the others are its
  extras, as vanilla's hairlines are of its beards. FNV has 79 sets of up to
  four parts on 567 people, FO3 70 sets on 244. That counts the mixed beards,
  which are [lists of other parts](fo4_pipeline.md#face-fit-head-parts) (#380). A beard has an expression
  `.tri` too, so it moves with the jaw.
- **Still used:** FO4's nearest style, when FNV's mesh or texture is missing.
  Children and ghouls are fitted no face, so nothing changes for them.

What it costs: FNV's hair has fewer polygons than FO4's, and long hair doesn't
sway in either game's head parts.

| Plugin | People | Hair parts | Beard parts | Hair colors |
|---|---|---|---|---|
| FalloutNV.esm | 3,724 | 48 | 105 | 681 |
| Fallout3.esm | 1,500 | 48 | 94 | 692 |
| ThePitt.esm | 282 | 28 | 46 | 152 |
| HonestHearts.esm | 170 | 7 | 4 | 9 |
| Master Build | 2,100 | 159 | 112 | 486 |

These are upper counts: every person the plugin has, placed or not.

### <a id="hair-palette"></a>FNV's hair colors in palettes of our own

Code: `face/hair_palette.py`.

FNV draws hair as texture × 2 × HCLR. FO4 looks the texture's grey up in a
palette, in the row the hair color form names. FNV's hair textures are one tint
times grey (off by at most 3 of 255 on average; child and ghoul hairs about
6.6, Master Build's `coreanhair` 11), so a palette row can hold FNV's color
exactly.

- **Vanilla's palette is not enough:** its nearest color misses by a median of
  8.3 ΔE.
- **Baking a color into each texture is too much:** FNV has 1,245 pairs of hair
  and color, over 1 GB.
- **So each FNV hair texture has a palette of its own,** 32 × 8,192, with a row
  for every hair color in the plugin and its masters. It is 1 MB raw and 65 KB
  packed.
- **Eyebrows and vanilla beards use the same form** in vanilla's palette. A
  color's row therefore lies within 4 of vanilla's 512 rows of the vanilla
  color nearest it. That leaves 128 rows a band. The fullest needs 143 in FNV,
  148 in FO3 and 221 in Master Build; the colors past 128 share the row of the
  one nearest.
- **The grey stops half a texel short of each end,** so a sampler that wraps
  can't mix black into a highlight.

The face viewer has to read a palette whole. Scaled to its 1,024 limit, it
showed one person's hair in a neighbor's color.

### <a id="hair-over-skin"></a>Hair kept over the skin

Code: `nif/skin_tight.py`; for reshaped heads `wrap.covered`.

FNV's shaved hair and beards are coarse sheets just over a coarse head. FO4's
skin bulges between their corners, so skin showed through in patches: 11.1% of
`HairBaseOld`, 13.5% of the thin chin strip. Every spot that stood over FNV's
skin is lifted until it stands as high over FO4's, 0.07 units at most, by moving
the corners of its triangle out. Now at most 0.3% of any of the 106 hairs and
beards of either game is under the skin.

A finished mesh is kept in the work cache (`hair_part`), under everything it is
made from but the plugin's name. A mod or DLC so reuses the hair its game's
build made, and FO3 and FNV share theirs. New Vegas's 78 hairs and beards took
60 s to make in every build. They now take 16 s the first time (a pass over the
skin looks up only the spots the last one moved, with the same result) and 1 s
after that. Master Build's 93 take 35 s the first time.

- A corner moves 0.5 units at most, and a spot whose skin faces another way is
  left alone. Without that, corners by the ears flew off by up to 14 units.
- **A spot that lifting does not free is not lifted for** (`STUCK`, #412,
  2026-12-26, not yet played). A shaved shell passes behind the ear, and some of
  its spots lie against the ear's front, which faces forward. Pushed sideways
  they gained 0.01 units for every 0.08, so the corners about them went out to
  the 0.5 limit: dark ragged pieces beside the skull of everyone in a mohawk.
  When half of what a spot was short is still left after the last pass, the lift
  is done again without it. `HairRaiderSpike`, `Mid` and `Sidex` stood 0.74 off
  the skin above the ears (FNV's 0.39 at most) and now 0.49. Of 48 hairs in FNV
  38 had a point more than 0.5 off, now 28; what is left is mostly at the nape,
  where a woman's neck is thinner than FNV's. No more hair is under the skin than
  before (0.53% at worst, was 0.56%).
- A reshaped head does the same again after it takes FNV's shape.
- **So does a head its sliders moved** (`wrap.slid`, #421, 2026-12-26, not yet
  played). The sliders move cheek and hair by slightly different amounts, and
  the cheek hid the tips of Benny's sideburns. Hair that stood within 0.6 units
  of the skin and ended up under it: Benny 5.4%, Ashur's hairline 15.4%, his
  goatee 6.6%, Elder Lyons' beard 3.2%, now 0.2% at most.
  In a sample of 50 heads a game, every kind of person included, more than 1%
  was under on 8% in FNV and 18% in FO3; the worst is now 0.3%. It adds about
  0.2 s a head, once: the finished head is kept.
- All of a person's hair and beard parts are lifted as one, so the
  [hairline](#own-hair-edge) stays on the hair it borders.
- FNV doubles its hair cards, one facing each way. Their normals canceled out
  when a reshaped head was lit again, and the hair went dark.
  `reshape.one_way` counts each pair once.

### <a id="hair-weights"></a>Hair and hats grow with the skull

Code: `headgear.HeadFit.weights`, `skin_rig`.

The human race's bone range modifiers (RACE `BMMP`/`BSMB`/`BSMS`, not the
weight scales beside them, which are 1 for the head) let `Head_skin` grow up to
10% in depth and width, not height. The back of the skull follows `Head_skin`
for 95% of its weight. Hair weighted to `HEAD` alone stayed behind, so the skull
came out through everyone's close-cropped hair as a big bald patch
([#392](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/392)). Drawing the built
head with the skull 5% wider and deeper gives the outline of the in-game
pictures, down to its small islands of hair.

Fallout 4's own hair, beards and headgear take the weights of the nearest head
skin. Mean difference from them (0 the same, 1 nothing shared), within 3 units
of the skin: 0.03 to 0.12 for hair, 0.04 to 0.11 for headgear; from `HEAD` alone
0.50 to 0.88 and 0.11 to 0.53. So ours do too:

- Hair and beards take all of the skin's bones. Over the neck, vanilla hair is
  never wholly on the head (856 spots of 50 meshes).
- Headgear takes the skull's two bones, the neck's share going to `HEAD`. Over
  the neck, vanilla's stiff hats and helmets stay on the head and its soft caps
  follow the neck, and nothing in FNV's data says which a hat is.
- Hoods that are part of an outfit still follow `HEAD` alone (`outfit.HeadPart`).

### <a id="own-hair-order"></a>Drawn from the skin outward

Shaved sides with long locks over them are one mesh in FNV, and one blended
shape here. Blended triangles are drawn in the order they are listed, so the
scalp could be painted over the locks. Each part's triangles are now listed
from the skin outward, the lower part before the top. Vanilla lists them that
way too: 147 of its hair shapes have slot 31 before 30, 12 the reverse.

### <a id="own-hair-edge"></a>The hairline fades into the skin (#415, 2026-12-26, not yet played)

Code: `hair_mesh.halves`, `own_hair.OwnHair._half`.

Moira's and Sunny Smiles' hair ended in a hard, colored edge at the forehead.
FNV blends every hair (`NiAlphaProperty` 4333 or 4845, threshold 0). Its hair
textures fade out at the hairline, and their colors there are the skin's. We
cut every hair at alpha 90, as vanilla's locks are, so half of that fade was
drawn solid, skin colors tinted like hair, and the other half not at all.

Vanilla covers the same edge with a second head part, a blended decal: 95
`*_hairline.nif` meshes. Ours is made from the hair itself.

- **Which triangles:** those within 0.7 units of the skin of *FNV's* head with
  more than 2% of their texels partly transparent. They leave the cut mesh, but
  for [what of them stands off the skin](#loose-hair). Loose locks stay cut:
  blended against the sky or a wall they would be lit as if they were part of it.
- **Why FNV's head (#446, 2026-12-27, not yet played):** it was 0.35 units from
  ours. FNV's `HairDefault` has a second sheet at the nape, up to 0.62 off its
  skin and farther off FO4's thinner neck. Its middle stayed cut: a small dark
  square with a hard edge on Keller, Fitz and everyone in that hair.
- **Whole sheets:** where over 80% of a connected sheet of fading triangles is
  that near, all of it is blended. `HairDefaultF` had four triangles past 0.7,
  a square again. At 50%, loose messy hair would be blended too. In New Vegas's
  hairs 68% of the fading triangles are blended (was 55%), in FO3's 66% (54%).
- **How:** an extra part of the hair, on the locks' own material but blended
  (`alpha_blend`, `decal`, no alpha test, no shadow), with
  [an alpha of its own](#own-hair-blend). It keeps the hair's slots, so a hat
  hides what it hid before.
- **Who:** every hair and beard whose locks stand off the skin somewhere
  ([below](#loose-hair)); hair that lies on the skin whole is blended whole.
- **How many:** all 40 such hairs worn in New Vegas (1,640 people, placed or
  not), 42 in FO3 (801) and the same 42 in The Pitt (884). The edge is 3% to 77%
  of a hair's triangles.
- **Cost:** about half a second a hair the first time, none once kept.
- **Ids:** the hairline is a new head part, keyed `<the hair's key> hairline`.
  No existing id moves.

The face viewer had drawn FNV's hair cut as well, so the two looked alike. It
now draws FNV's solid texels first and blends the rest over them.

### <a id="loose-hair"></a>What stands off the skin is cut too (#1020, 2027-01-01, not yet played)

Code: `hair_mesh.halves`, `hair_mesh._faded`, `own_hair.OwnHair._part`.

A blended decal colors only what is behind it. On the skin that is the skin. In
front of a wall the hair takes the wall's light and fog, and in front of the
open sky it is not drawn at all, or leaves a smear. In the game's pictures
Motor-Runner's spikes and a Great Khan's crest were there against a wall and
gone against the fog, and the tip of Benny's forelock was smeared beside his
forehead.

Two things had let it happen:

- **Shaved hair and beards were blended whole.** A mohawk is one mesh with its
  shaved sides in FNV, a goatee one with its stubble. 7% to 32% of nine raider
  hairs' surface stands more than 1 unit off the skin (`HairRaiderSpike` 7.7 at
  the highest), and 9% to 61% of chin strips', goatees', full beards', choppers'
  and mutton chops'.
- **A hairline triangle only had to touch the skin.** Its other end could be 3
  units up: 2% to 27% of messy, curly and tied-up hair.

Now a hair or beard whose blended half rises off FNV's skin anywhere (`RISING`,
0.5 units) has a cut copy of that half too, in the same mesh as its locks. The
blended half still has every triangle it had.

- **Near the skin only solid hair passes the cut.** The copy's vertices carry an
  alpha, which the game multiplies into the texture's before the alpha test
  ([beards](fo4_spikes.md#beard-shapes)). At the skin it lets through only texels
  over 235 of 255 (`SURE`), which look alike cut or blended. It rises to 1 at 1
  unit (`LOOSE`), and on every corner of a triangle that goes past that, where
  everything over vanilla's 90 shows. 15 of vanilla's own alpha-tested hair
  shapes have such a fading alpha (`FemaleHair25` to `27`, 106 to 255).
- **Choosing whole triangles instead looked wrong.** Cutting those over 1 unit
  left gaps between a skull and its crest and between a chin and its beard. With
  the raised patch around them, the back of a full beard got a hard, ragged edge
  on the cheek. With only the solid ones around them, crumbs of mustache hung in
  the air.
- **Hair on the skin whole stays one blended mesh:** `HairBase` (560 people in
  New Vegas), balding and stubble.
- **The cut keeps what showed.** Loose hair is nearly solid: cut at 90 it covers
  97% to 134% of what it did blended. A shaved texture's alpha is [already
  changed for blending](#own-hair-blend), so its cut is at 127, the same place.
- **How many:** 26 shaved, raider, child and ghoul hairs in New Vegas (466
  people) and 27 in FO3 (335) have a cut half for the first time, and 54 (1,393
  people) and 45 (690) hairs of locks have more of theirs. So have 29 of the
  beards, on 323 people in New Vegas and 175 in FO3.
- **Ids:** the cut half keeps the hair's or beard's id. The blended one is keyed
  `<its key> hairline`, as before. A beard part that is itself an extra hands
  its own to the beard, as no vanilla extra part has one of its own.
- **Seen only in the face viewer's drawing,** over a pale sky as the game would
  show it, beside FNV's: 18 people of New Vegas, FO3 and The Pitt.

### <a id="own-hair-blend"></a>Blended hair as dense as FNV's (#421, 2026-12-27, not yet played)

Code: `hair_palette.linear_alpha`, `own_hair._maps`.

FNV blends in the colors as stored, FO4 in linear light. Dark hair at half
alpha over light skin then lets far more skin through, so every blended hair
was thinner than FNV's. On Benny's sideburn it left a pale gap in the middle.
In the game's picture 59% of the skin's brightness showed there and 39% at the
tip; blending his texels in linear light gives 56% and 38%, as FNV does 45% and
33%. No skin covered it: the hair had been [lifted](#hair-over-skin) already.

So the alpha of blended hair is changed to the one that looks the same in linear
light, for hair 0.3 times as bright as the skin. Half alpha becomes 0.66. Pale
hair is off by little, as there is little to see: at 0.6 times, 0.77 of the
skin's brightness for FNV's 0.80.

- **What takes it:** the hairlines, on a second diffuse (`*_h.dds`), and shaved
  hair, stubble and beards, on their own.
- **What doesn't:** the cut locks, whose alpha only says where they end. Those
  of a shaved hair or a beard share its diffuse and are cut at the changed value.

### <a id="own-hair-ids"></a>Hair ids

Every plugin has its own hair parts, beards and hair colors, its masters' styles
included. A palette's rows are its own people's, and sharing a master's would
tie the two builds together.

- A part's key is the FNV record, the sex and, off the ordinary head, the head
  mesh. A color's is its HCLR. All are new records in the games and their DLC,
  so no existing id moves there.
- A mod's own hair had one part per hair color. It is now one part, which keeps
  the oldest of those ids. The others go: none in NVWillow (1 to 1), 46 of
  Master Build's 63 at most.

### <a id="own-hair-hat"></a>An own hair under a hat: FNV's Hat shape

FNV hair NIFs have two shapes: `NoHat`, drawn bareheaded, and `Hat`, drawn
under a hat. FO4 has no hat swap: a hat hides the hair's slot-30 sub-segment,
and the CK's FaceGeom keeps one shape per head part.

The vanilla-hair vote (`hat_field`) alone put 2,270 of Willow's 3,232 `NoHat`
triangles in the top, down to the shoulders at the sides. Under her bowler hat,
the cards were cut along a jagged line: torn strips and a bare head (in-game,
2026-11-11).

`hair_mesh.one_shape` merges the pair. The triangles only `NoHat` has are the
top (30), all of `Hat`'s are the rest (31), and a triangle both have is there
once. Under a hat the game draws FNV's `Hat` hair; bareheaded, it draws both.
Willow's `Hat` lies inside her `NoHat`: only 318 of its 1,870 vertices sit
farther out, by 0.14 units at the median and 0.28 at the 90th percentile. A
hair without the pair keeps the vote.

### <a id="ck-face-texture-format"></a>A face set texture must match its race's format

In the 2026-11-11 NVWillow build, Willow's (`0047CBE4`) CK `_d`, `_msn` and `_s`
came out byte-identical to `002B6C87`'s, the ghoul the CK exported just before
her. The CK's log (`ckpe.log`, `-ExportFaceGenData:NVWillow.esp`) says why:

```
[FACEGEN] Face customization texture fnv\own\face_0101ce58_f_8aab388173a7_d.dds for NPC FNV_Willow failed to load due to format mismatch with fnv\own\face_0101ce58_f_8aab388173a7_d.dds.
[FACEGEN] Face customization texture fnv\own\face_0101ce58_f_8aab388173a7_d.dds for NPC FNV_Willow failed to load due to unknown error.
[FACEGEN] Face customization texture Actors\Character\Character Assets\FaceDetails\FemBrow1_d.DDS for NPC FNV_Willow failed to load due to unknown error.
```

When a face texture fails, the CK writes the last face it drew. The same log
shows it loading `NVWillow - Textures.ba2` with the plugin, so where the texture
sits does not matter: loose copies (tried in `a7d0e465`) changed nothing.

The face set texture was BC1, 1024, 11 mips, which `encode_dds` picks for an
opaque image. HumanRace's default face sets (`DFTM` `0001FA47`, `DFTF`
`0004D0EA`) are BC3, 1024, 11 mips, as are those of every human, synth and
power-armor race in Fallout4.esm and the DLC. The CK has a sibling check, "Face
customization texture %s differs from other textures on race '%s' with regards
to number of mipmaps", so face textures on a race must agree with each other.
The format check is in `CreationKit.exe` at `0xED7CE6` (flag `+0x24` of the
40-byte per-texture record); the size check is the next block (`+0x14`/`+0x18`
against `+0x1C`/`+0x20`).

`own_heads` now writes a face or eye texture with `texture.dds_like`: the
format, size and full mip chain of the vanilla texture set texture it takes the
place of. Willow's face is now BC3, 1024, 11 mips.

Her face set's `TX04`, `Actors\Character\HumanCommon\BlankDetailmap.dds`, is in
no archive and is not a loose file. This is harmless and vanilla-legal:
HumanRace's own default face sets (`0001FA47`, `0004D0EA`) and 10 of
Fallout4.esm's 382 texture sets name it at `TX04`, and the own face set copies
vanilla's.

## <a id="phase-1-our-own-facegeom"></a>Built in scratch: our own FaceGeom, and phases 2 and 3 (2026-11-11)

**Code:** `fo4_import/face/facegeom.py` (phase 1), `fo4_import/face/own_facegen.py`
(a test mod with phases 2 and 3). Nothing in the build calls either; they
write only where `--out` says (`temp/facegen_heads/`).

### Phase 1: the CK's FaceGeom, rebuilt

Checked against every CK export at hand: NVWillow's 11 NPCs (deployed
2026-11-11) and FalloutNV's Doc Mitchell. Every one comes out the CK's exact
size, with every block the same except:

| Difference | Why |
|---|---|
| Vertex positions | The CK applies the NPC's slider morphs; ours is the unmorphed head that phase 2 reshapes |
| `HEAD` (ours, as every FO4 mesh and skeleton spells it) vs the CK's `Head`; FalloutNV's `data\Textures` vs `Data\Textures` | The CK's case-insensitive string pool keeps the first spelling it met; the engine matches names case-insensitively |
| Hair cloth bone nodes, up to 0.00045 units | Not found; ours are the hair mesh's own nodes at the race height. Cloth physics moves these bones anyway |

`tests/test_fo4_facegeom.py` proves it for Willow: with the CK's vertex
positions and `Head` swapped in, ours is the CK's file byte for byte.
FalloutNV's exports predate its 2026-11-11 rebuild, so 14 of 25 sampled
there list other head parts and most others another skin tone; the 11 with
the same parts differ only as above.

What the CK does, as `facegeom.py` repeats it:

- **Parts:** the race's default head parts for types the NPC lacks (last
  first), then the NPC's own `PNAM`s (last first, extra parts dropped),
  each led by its `HNAM` extra parts.
- **Bone nodes:** a flat list under the root, first seen first, unrotated,
  at the race skeleton's bind positions with the skeleton root scaled by
  the race's height for the sex (`DATA`: 1.0 male, 0.98 female), composed
  in float32 as rotate, scale, translate. A bone the skeleton lacks (hair
  cloth) takes the part mesh's own node. Exact on every node of both sexes.
- **Each part** copies its mesh's shape bytes (vertices, triangles,
  segments), `BSSkin::BoneData` and extra data (eye centre, cloth; listed
  once from the root and again from the shape). It renames the shape to the
  `HDPT` EditorID, zeroes its bound (every vanilla skinned part's bound is 0)
  and sets the vertex descriptor's eye-data offset to 2 where it has none.
  `BSSkin::Instance` has the FaceGen node as its root and `(0, 1, 1)` per
  bone.
- **Shaders** are the mesh's own, with the material inlined (name and root
  material blanked):
  - type from the material: glow map 2, FaceGen 4, skin tint 5, hair tint 6,
    environment map 1, else 0;
  - flags from the material (Specular only when its strength is non-zero,
    Environment_Mapping, Hair, Glow_Map, Skew_Specular_Alpha);
    Eye_Environment_Mapping cleared; Transform_Changed set;
  - smoothness, specular, fresnel, backlight, alpha, emittance and UVs from
    the material; wetness from it, else its root material, else
    `(0.8, 0.7, 0.3, 1, 1.2, 0.1)`;
  - subsurface rolloff kept from the mesh;
  - `grayscale_scale` from the NPC's hair colour (`HCLF` → `CLFM` `CNAM`), on
    every lighting shader;
  - the rear head's skin tint from `QNAM`, rounded to bytes;
  - effect shaders take the BGEM's textures, colour (its alpha last),
    falloff and soft depth.
- **Textures:** the material's paths. The part's texture set (`TNAM`)
  replaces only the diffuse. A body-textured part (`DATA` 0x20) takes the
  skin's body addon's texture set (`BOD2` slot 33, `NAM0`/`NAM1`), or that
  set's material when it names no paths. The face material is the NPC's face
  set (`FTST`), else the race's default (`DFTM`/`DFTF`). Its slots 0, 1 and 7
  are `Data\Textures\Actors\Character\FaceCustomization\<plugin>\<id>_d,
  _msn, _s`.

**The first unknown** ([risks](#risks)): the game already draws a CK
FaceGeom NIF for an NPC whose record has sliders (every deployed plugin ships
them), and ours replaces that file under the same name. Only the in-game
test can show whether the game ever rebuilds the face from the record
instead.

### Phases 2 and 3 on Willow

- **Shape:** `bake.bake` C1 on our unmorphed head. It captures **100.0%** of
  FNV's face shape; the deployed slider fit captures 86.4%. The neck seam
  doesn't move (0.0000).
- **`_d`:** `texture.face_texture` T2 (FNV's whole face, race skin added)
  over the CK's default face export, at vanilla's DXT1 1024.
  - FNV's face texture carries her brows.
  - FO4's tint layers (lip colour, complexion) are not composited.
  - T2 wants Willow's skin tone ×(1.155, 1.167, 1.216); the test mod can't
    change her record, so it shows FO4's median face tone.
- **`_msn` is not a model-space map** ([phase 3](#phase-3)): the CK writes
  the face set's tangent-space normal plus tint-layer detail. Human NPCs'
  `_msn` correlate 0.91–0.94 with their sex's `BaseFemaleHead_n` /
  `BaseMaleHead_n`. A new shape needs no new normal map, so ours is the face
  set's normal (`TX01`) and `_s` its `TX07`, at vanilla's formats.

**Found in the deployed NVWillow build:** Willow's CK `_d`, `_msn` and `_s`
(`0047CBE4`) are byte-identical to the previous NPC's, `002B6C87`
(`FNV_WillowsPreviousTravelCompanion`, a ghoul), so she would show a ghoul's
face. The CK refused her face set texture (`fnv\own\face_0101ce58_f_…_d.dds`)
for its format; see
[a face set texture must match its race's format](#ck-face-texture-format). The
test mod's own files for her replace these.

### <a id="c2f-outline"></a>Second test mod: FNV's face outline (C2F) and T1 (2026-11-11, not yet played)

Played on the first test mod: Willow's, Sunny's and Doc's faces kept FO4's
narrower, longer outline; Doc's bald scalp showed an orange cap.

- **The outline in numbers** (FO4's head frame, FNV mapped by `bake.align`'s
  inverse; chin bottom z, then face half-width at z 0, -2, -3.5, -4.5; the
  eyes are at z 2.8):

  | | FO4 unbaked | C1 | C2F | FNV NPC |
  |---|---|---|---|---|
  | Willow | -5.45; 5.20 4.48 3.59 2.79 | -5.43; 5.21 4.45 3.42 2.57 | -5.50; 5.20 4.48 3.85 2.74 | -5.53; 5.25 4.51 3.62 2.82 |
  | Sunny | -5.45; 5.20 4.48 3.59 2.79 | -5.66; 5.05 4.67 3.84 3.00 | -5.77; 5.23 4.65 3.95 3.61 | -5.80; 4.96 4.81 4.07 3.43 |
  | Doc | -5.58; 5.05 4.51 3.80 3.49 | -5.70; 4.94 4.43 3.80 3.62 | -5.51; 4.98 4.48 3.88 3.60 | -5.47; 4.97 4.40 3.77 3.33 |

  After the similarity fit, FO4's unbaked outline already lies within
  0.1–0.6 units of FNV's on a face about 10 wide, and a per-axis fit gives
  scales 0.98–1.02. C2F brings the lower face nearer each NPC's own FNV
  outline than C1 (Sunny's lower-jaw width 3.61 against FNV's 3.43, C1's
  3.00), but the in-game "narrow and long" look is not mostly a difference
  in this outline. An earlier note here put FO4's jaw 0.5–0.7 off FNV's; that
  was measured on the throat, not the jaw.
- **C2F:** C2 (each vertex onto the NPC's own FNV surface) on the face below
  the eyes and on the jaw, C1 on the forehead, ears and skull, so the hair
  stays put. `bake.face_share` places the blend from the centre of the
  NPC's eyes head part (HDPT type 2; only the male head carries a
  `BSEyeCenterExtraData`, and only the male eyes the vertex eye-data flag):
  full below it, fading over 2.5 units above it; full in front of 4 units
  behind it, fading over 2.5 (FO4's ears lie 5.5–7.6 behind it); the jaw
  under the ears keeps C2 from 6 units below it. The constants are measured
  on FO4's male and female heads, not authored.
- **Doc's cap:** the rear head and body draw the record's skin tone (QNAM)
  while T2's face texture assumed it scaled; with no plugin the scale never
  happened. The second test mod uses T1 and ships `FaceGen Test.esp`.
  - T1 runs on the tint basis baseline (the CK's untinted face of the sex's
    template, DocWeathers or DoctorAmari), not the NPC's CK `_d`: today's
    records carry tint layers and a tone fitted to FNV's colour, so the
    CK's `_d` already holds the FaceGen offset and T1 on it applies it twice
    (Doc's blue came out x0.19).
  - The plugin overrides each NPC with QNAM and the Skin Tone layer set to
    the template's times T1's ratio (`own_facegen.with_template_tone`), as
    the build's untinted T1 copy would have them. The result lands near the
    build's own fit: Doc's QNAM (0.824, 0.646, 0.511) against his fitted
    (0.836, 0.663, 0.500), Sunny's (0.694, 0.498, 0.430) against (0.700,
    0.498, 0.430).
  - An NPC naming its own face set (FTST, made by own heads: Willow) already
    carries FNV's whole face and its tone; it keeps the CK's face texture and
    record, and only its shape changes.
- **Doc's grey mustache is the CK's too:** his head's shaders match the CK's
  in every field. The hair colour is matched on the head hair's diffuse
  (HairShaved06, grey 96) and FO4 draws facial hair in the same colour; his
  beard's FacialHair02 (grey 60) through HairColor04Silver comes out about
  RGB (80, 77, 74). Not changed here.

### <a id="rear-head-texture"></a>Third test mod: the rear head's own texture (2026-11-11, played)

**Played:** "the color looks good and the seams are gone". Left over: Sunny
shows an odd neck seam where her head meets her outfit's collar (see
[outfit neck](#outfit-neck)).

Played on the second test mod: Doc's face met an orange scalp in a sharp line
over the top of his skull, and Sunny showed a colour step at the back of her
neck. T1 and the tone plugin did not close either.

**What the seam was,** measured at the 39 vertices the face and rear head
share (`seam_colours.py` in scratch): Doc's test `_d` there was (165, 134,
115); the rear head draws the body texture (93, 68, 49) under the skin tint
(0.835, 0.663, 0.502); the CK's own face there was (138, 91, 49). Sunny: ours
(125, 97, 74), the CK's (120, 72, 49).

**How the game draws the two sides** (`draw_factor.py`, 24 CK faces of the
fresh FalloutNV export): the face texture as it is; a skin-tint part (rear
head, body) as texture × skin tint × a factor. At the face/rear seam the
CK's face over rear diffuse × tint is (1.75, 2.01, 2.32) per channel
(medians, ±5% between NPCs); at the face's neck ring over the body texture
at the same vertex × QNAM, (1.77, 1.95, 2.16). `skin_seams.SKIN_TINT_DRAW`
is their mean, (1.76, 1.98, 2.24). The body mesh is in the FaceGeom's own
frame (its vertices meet the face's neck ring at distance 0).
Replaced 2026-11-22: the game blends the tint by soft light
(`face/skin_tint.py`, [skin tint](fo4_look_races_plan.md#skin-tint)), and
`SKIN_TINT_DRAW` is gone.

So T1 was wrong for the test: it divided the tone out of the face texture
(`face_colours`), expecting the game to multiply it back on the face; it
does not, so the face came out paler and bluer than the rear head and body
by the tone. `skin_seams` now:

- **Face:** T1 on the untinted template face as drawn (the tone kept in),
  fading over the last `NECK_BLEND` (3) units above the neck seam to the
  body's drawn colour at its nearest body vertex (body texture × QNAM ×
  factor).
- **Rear head:** its own texture per NPC (`<FormID>_rear_d.dds` under
  FaceCustomization, the rear's own format and size): its texture as the
  template's tint draws it plus FNV's colour offset and race skin, placed
  on FNV's head with the face's alignment (`texel_map`'s `frame`), fading to
  its own texture at the neck, then divided through the NPC's tint × factor.
  The NIF's rear shader points at it and takes the plugin's QNAM as its tint.
- **Load order:** the test mod reads an MO2 profile's active plugins and
  enabled mods as the CK does (`own_facegen.profile_order`; the records of
  [later plugins](#own-records) until 2026-12-26), our own test mod and plugin left out.
  CBBE.esp overrides `FemaleHeadHumanRearTEMP` with DATA 0x15 (no
  uses-body-texture bit) and its own texture set `SkinHeadRearCBBE`
  (`femalebhed_d.dds`), and ships its body loose; with CBBE active, the rear
  texture and the neck fade come from those.

**Checked** (`seam_check.py`, drawn colour, medians at each seam; the Play
profile):

| | face / rear head | face / body at the neck | rear head / body at the neck |
|---|---|---|---|
| Doc, ours | (144, 101, 74) / (151, 104, 65) | (132, 90, 57) / (136, 92, 60) | (141, 92, 56) / (139, 92, 57) |
| Doc, CK | (138, 91, 49) / (137, 89, 55) | (134, 91, 56) / (138, 95, 59) | (141, 94, 57) / (141, 95, 55) |
| Sunny, ours | (115, 69, 49) / (115, 69, 47) | (115, 69, 49) / (115, 68, 47) | (120, 69, 48) / (115, 69, 47) |
| Trudy, ours | (115, 74, 49) / (114, 77, 48) | (107, 73, 49) / (110, 73, 48) | (115, 73, 49) / (110, 74, 48) |

Ours now steps by 1–9 levels across each seam, the CK's own heads by 1–6.
With CBBE.esp loaded, Sunny's rear head takes `femalebhed_d.dds` and her
body its loose files.

#### <a id="outfit-neck"></a>Sunny's neck under her outfit: the outfit's fit, not the fade

In game, Sunny shows a lighter band along the bottom of her neck and a ragged
outline where her head meets the collar. She wears `FNV_ArmorLeather`
(`fnv\armor\leatherarmor\f\outfitf_female.nif`). Her bare neck there is the
outfit's own skin shape `Arms01`: 59 vertices, a 7-unit strip from z -13.8 up
to the head's ring at z -6.7. It draws with the skin-tint shader and
`FemaleBody_d.dds`, like the FO4 body. Measured (`sunny_neck*.py`, Play
profile, drawn colour):

| At the head's neck ring | head side | outfit skin | FO4 body (what the fade aims at) |
|---|---|---|---|
| face part, 13 points | (115, 69, 49) | (114, 66, 47) | (115, 68, 47) |
| rear head, 7 points | (120, 69, 48) | (115, 69, 47) | (115, 69, 47) |

Down the strip, the outfit skin stays within 3 levels of the FO4 body at the
same points. Each outfit vertex takes the UV of the nearest FO4 body point
(see [fo4_bodies_cbbe.md](fo4_bodies_cbbe.md)), so the fade target and what
the outfit draws agree. **The band is not the fade.** If they ever differ, the
fade should aim at the outfit skin's own drawn colour (its texture at its UV
× tone × draw factor) at the nearest outfit-skin vertex. The FO4 body is right
only where no outfit skin covers the neck.

The geometry is what differs:

- The strip sits 0.5–0.6 units off the FO4 body's surface. The head ring
  reaches it within 0.16 (rear) to 0.43 (face).
- **Its stored normals are 13° off its own surface** (median, max 28°). The FO4
  body is 1° off, our face 3°, our rear head 2°. Every converted shape of this
  outfit is 9–16° off (`Arms02` 12°, `Upperbody` 16°, `Arms` 9°).
  `outfit._fitted` carries FNV's normals through the retarget, but
  `fit.seamed` moves the positions after that without recomputing them. The
  skin is lit as though it faced another way, which matches the band. This is
  suspected, not yet shown in game.
- The leather collar (`Upperbody`, `outfitf.dds`) comes within 0.24 of the
  head's ring at 38 vertices. That is the ragged outline: FNV's collar edge
  lies over FO4's neck line.

This is the known outfit/neck fit ([fo4_bodies_cbbe.md](fo4_bodies_cbbe.md)),
not FaceGen. A fix would recompute the normals of fitted outfit shapes after
they move. Not done here.

### <a id="slider-test"></a>Fourth test mod: native sliders, never maxed (2026-11-11, not yet played)

Direction: if Willow's shape and look work this way, the rest is acceptable
drift. For a base NPC the goal is a natural face shape that is not pushed to
the slider limits, plus a better FNV tint. FO4's head stays.

#### <a id="morph-presets"></a>Morph presets, measured through the CK

HumanRace's morph groups (Eyes, Forehead, Nose, Ears, Cheeks, Mouth, Neck;
also Jaw and Chin for female, with no presets) hold 185 presets per sex. A
preset names a morph (`MPPM`) of the head's chargen `.tri`. Female has 41
morphs, male 43. An NPC picks presets as `MSDK` keys (the preset's `MPPI`) with
`MSDV` weights, written right after `QNAM`. Across Fallout4.esm's NPCs, no NPC
uses two presets of one group (0 of about 7,400 group uses), so the fit picks
at most one preset per group. A morph is a blend, linear in its weight, so the
CK exports one NPC per distinct morph at weight 1. The difference from the
baseline is the morph's effect.

#### <a id="proportions"></a>Proportions, not every vertex

The fit matches a few measures of the face, not every vertex. Each measure is
a mean over the face vertices that one of the race's named sculpt regions
moves (`FMRN`, from the string table). A region's set is the vertices it
moves by at least half its peak. Measures are linear in the vertex positions,
so they are linear in the controls. Cheek, jaw, eye and nose width are
right-side mean x minus left-side mean x of Cheekbones, Jaw - Outer, Eyes and
Nose - Full. Chin length is Mouth - Bottom minus the lower half of Chin
(mean z). Brow-to-chin height is Eyebrows - Full minus the lower half of Chin.
Nose length is Nose - Bridge minus Nostrils, nose depth is Nose - Tip minus
Cheekbones (y), and nose height is Nose - Tip minus Eyes (z). Lip fullness is
Mouth - Top and Mouth - Bottom minus Mouth - Corners (y). Lip height is Mouth -
Top minus Mouth - Bottom (z).

The target is FNV's proportions: the same measures on FO4's baseline face
moved by FNV's offset from its mean face (C1). The controls are sculpt values
within ±BOUND and preset weights within 0..BOUND. They are fitted by least
squares on the measures plus a ridge penalty on the values.

With one ridge for every control, the ridge that left nothing at the bound
lost the lips (Willow rms 0.051). So each control starts at RIDGE (0.002),
and only a control that sits at the bound has its ridge doubled, up to
RIDGE_MAX, until none does.

**Measured** (test mod 4, `F3NV - FaceGen Test 4`). Each value is the measure's
change from FO4's baseline face, in game units. "Old" is the deployed
record's fit, predicted linearly; "new CK" is the CK's export after one
refine round.

| | Willow | Kilborn |
|---|---|---|
| Controls at the bound | 0 (max 0.56); old fit: 9 at ±1 | 0 (max 0.55, one preset at 0.59); old fit: 8 at ±1 |
| Presets | DefaultFaceType0 0.23, LipFeature3 0.36 | two, 0.14 and 0.59 |
| rms vs FNV: none / old / new CK round 1 / round 2 | 0.232 / 0.022 / 0.023 / 0.014 | 0.178 / 0.037 / 0.035 / 0.025 |
| Largest miss, new CK | lower lip 0.231 for 0.272, lip height -0.078 for -0.103 | upper lip -0.335 for -0.412, jaw width 0.159 for 0.190 |

The CK-in-the-loop round helps both NPCs: it refits to the target moved by
the first export's miss.

- **Rear head:** an NPC's own type-9 part in PNAM replaces the race's. The CK
  drew `FaceGenTest4Rear_*` on its own `TX00` for both NPCs, so no FaceGeom
  patch is needed.
- **Hair:** the CK moved Willow's hair by at most 0.02. The `.tri` predicts
  0.019 at her preset weights (her two presets barely reach the hair). Hair
  points inside the scalp: 27 of 1,870 with the sliders, against 29 on the
  unmorphed head. For the 1,000 points within 1 unit of the scalp, the median
  clearance stays 0.55, and each point changes by -0.30 to +0.40.
- **Skin tone** over the tint basis template's: Willow ×(1.12, 1.15, 1.28),
  set so the body at the neck matches her face set's CK face texture there.
  Kilborn ×(1.09, 0.98, 0.92), from T1.

**Played** (test mod 4, beside FNV). Kilborn is accepted: "isn't bad at
all, he ain't perfect but is pretty close". Willow reads as too angular and
older than FNV's youthful Willow, beyond the hair.

#### <a id="willow-skin"></a>Why Willow looked older, measured

All units are game units, and each value is the change from FO4's baseline
female face.

- **Shape: the target was relative.** C1 is FNV's offset from FNV's mean face,
  carried onto FO4's base face, so FO4's own base shape stays. Against FNV
  Willow's absolute surface (C2), FO4's base is the one that differs:

  | Measure | C1 target | C2 (FNV's own face) | Test 4 (CK) |
  |---|---|---|---|
  | Chin point (Chin lower half minus Jaw - Middle, y) | +0.27 | -0.07 | +0.34 |
  | Jaw middle width | -0.03 | +0.20 | -0.04 |
  | Chin width | -0.15 | -0.02 | +0.01 |
  | Lower face (Mouth - Top minus the lower Chin, z) | -0.14 | +0.01 | -0.12 |
  | Cheek fullness (Cheeks minus Cheekbones, y) | +0.22 | -0.02 | +0.12 |

  FNV's base female face is rounder and wider in the lower jaw than FO4's.
  Willow's offset (a pointier chin than FNV's mean) made FO4's pointier
  still. Test mod 5 fits C2F, which is FNV's own surface below the eyes and
  on the jaw (as the third mod baked), and it adds these measures to the fit.
- **Eyes:** FNV Willow's eye openings (the head mesh's holes) are the FNV
  mean's size: 1.87 wide by 0.41 open, against 1.80 by 0.41. Her larger eyes
  in FNV are not a shape offset. Eye depth relative to the brow is +0.04 in
  C2, and test 4 already has +0.10.
- **Normal map:** her face set used `BaseFemaleHead_n` (the player's default
  face). Its fine detail (pores, the mean |xy| above a 1-texel blur, over the
  face) is 0.034. That is close to FO4's weathered (0.030) and old (0.047)
  female faces. Fallout4.esm's young female face set (`SkinHeadFemaleYoung`,
  `PiperHead_n`) is 0.010, with the same wrinkle-scale shape (0.034 against
  0.035). Its maps have the same format and size (BC5 1024, specular BC5
  512). Test mod 5 overrides her face set's normal and specular with those.
- **Colour:** her complexion tint layers are all 0. The CK's face texture
  from her face set has a median of (132, 105, 90) over the face, against FNV's
  whole skin at (144, 109, 88): cooler and greyer, (0.92, 0.96, 1.02) of FNV.
  The neck tone that matched it then needed a blue boost: ×(1.12, 1.15, 1.28)
  over the template. Test mod 5 scales the CK's face texture per channel to
  FNV's skin median before taking the neck tone, and paints the rear head in
  FNV's skin unscaled.

**Test mod 5** (Willow only, `F3NV - FaceGen Test 5`, `FaceGenTest5.esp`,
not yet played). A run now leaves out every earlier FaceGen test plugin
(description starting `FaceGen test`) and the mod folder holding it. A
first run read Willow through test mod 4's override and kept the race's rear
head.

- Shape (C2F, 19 measures): 0 controls at the bound, the largest 0.26, two
  presets at 0.04 and 0.10. rms against C2F: none 0.074, test 4's fit 0.210,
  CK round 1 0.016, round 2 0.004. Chin point -0.069 (test 4: +0.262), jaw
  middle width +0.179 (-0.024), cheek fullness -0.015 (+0.250), lower face
  +0.013 (-0.155).
- Skin: `_msn` fine detail 0.011 (test 4: 0.029). The face texture median is
  (140, 109, 90), against test 4's (132, 105, 90) and FNV's (144, 109, 88).
  The neck tone is ×(1.22, 1.18, 1.24) over the template, against test 4's
  ×(1.12, 1.15, 1.28).
- The rear head is her own part on its own texture. Hair points inside the
  scalp: 31 of 1,870, against 29 unmorphed. Each point within 1 unit of the
  scalp moves by -0.31 to +0.21.

Played: "That looks much better, the skin texture still isn't there, it reads
as a bit glossy". In game she had strong highlights on the nose, forehead and
lips, while FNV's skin is nearly matte.

#### <a id="fnv-shine"></a>FNV's skin shine as FO4's specular map

- **FNV's source.** The specular flag is on in the head shader
  (`BSShaderPPLightingProperty`), and the head's `NiMaterialProperty` has
  glossiness 10 and specular colour (0, 0, 0). This is the same in vanilla
  `headhuman.nif`, `headfemale.nif` and Willow's race head. The strength is
  the alpha of the head's normal map. That map is the race head texture's
  `_n` (Willow's race has its own) and is otherwise the mesh's own
  `HeadHuman_n`. As the static converter does
  ([spike 2](fo4_spikes.md#spike-2-static)), the material's colour is
  ignored.
- **Alpha means over the map:**

  | Normal map | Alpha mean | p10 | p50 | p90 |
  |---|---|---|---|---|
  | Willow's race | 11.3 | 1 | 12 | 19 |
  | FNV female | 16.0 | 14 | 17 | 18 |
  | FNV male | 12.4 | 9 | 12 | 16 |

  FNV's own skin shine is about 4 to 6% strength.
- **FO4's `_s` channels.** R is specular strength and G is smoothness. On
  `PiperHead_s`, R is highest on the nose tip (63.5) and forehead (50.6), the
  oily T-zone, and lowest on the chin (29.8). G is highest on the forehead
  (109) and cheeks (91). Means over the face:

  | Map | R (specular) | G (smoothness) |
  |---|---|---|
  | Piper (young female) | 34.7 | 67.2 |
  | Base female head | 23.3 | 74.2 |
  | Mid-aged female head | 23.6 | 63.9 |
  | Old female head | 22.8 | 73.3 |
  | 12 vanilla `FaceCustomization` `_s` | 16 to 26 | 59 to 88 |
  | Willow's CK `_s` in test 5 | 34.2 | 66.7 |

  The CK bakes its own `_s` per NPC from the face set's `TX07`, so test 5
  copied Piper's, the shiniest female head in the game.
- **Shader values add nothing.** On 44 sampled vanilla FaceGeoms, every face
  shader (type 4) and rear head shader (type 5) has smoothness 1.0, specular
  strength 1.0 and white specular colour. Willow's are the same. The `_s`
  maps alone set the shine.
- **The rear head.** `FemaleBody_s` over the rear head's texels: R 28.4 (35.9
  toward the hairline) and G 82.6. That is as shiny as Piper's face.
- **The map (`fnv_npc.fnv_shine`, `skin_seams.shine_texture`).** The FNV
  normal alpha goes through the static converter's rule (`spec_image`): R is
  the alpha × `specular_scale`, and G is `smoothness(glossiness)`. At
  glossiness 10, that is R = 0.52 × alpha and G = 92. Both face and rear head
  get it by the face colour's mapping (`texel_map`), faded at the neck into the
  body's `_s`. The face's map overwrites the CK's `_s`. The rear head gets its
  own `_s` in its texture set and FaceGeom. Normal maps are unchanged.

**Test mod 6** (Willow only, `F3NV - FaceGen Test 6`, `FaceGenTest6.esp`,
played) is test 5 with FNV's shine. Shape, `_d`, `_msn` and tone are
unchanged; `_d` and `_msn` are byte-identical to test 5's. Means over each
part's texels:

| Part | R (specular) | G (smoothness) |
|---|---|---|
| Face | 34.3 → 7.4 | 66.8 → 91.2 |
| Rear head | 28.4 → 4.2 | 82.6 → 91.6 |

The face set's `TX07` still names Piper's `_s`. The CK bakes from it, and
our map replaces that bake. The CK writes its BC5 `_s` with the legacy
`BC5U` four-character code, which `texture.LEGACY_FORMATS` now reads.

Played and accepted (2026-11-11): "Willow I think looks close enough to go
ahead with. Maybe in the future I'll spend more time trying for perfection,
but I think I'll take close enough to look at something else."

#### <a id="accepted-drift"></a>Accepted drift

Willow (test 6) and Sgt Kilborn (test 4) are accepted as close enough.
Neither is perfect. What remains is accepted, not a defect to chase:

- FNV's heavier lashes.
- FNV's warmer, flatter lighting.
- The difference between FO4's and FNV's base heads that the native sliders
  cannot reach within ±0.6.
- Willow's hair clipping is the same as on an unmorphed head (31 of 1,870
  points inside the scalp, against 29).

#### <a id="ck-staging"></a>Running the CK without touching a mod folder

MO2 sends the CK's new files to overwrite, but a file that already exists in
a mod is edited where it sits. The third test mod (deployed) has loose
FaceGen for Willow, `F3NV - Fallout New Vegas` has loose FaceGen for
`FalloutNV.esm`, and `F3NV - NVWillow` has loose face textures. An export of
overrides of those NPCs would rewrite them in place. So `face.slider_facegen`
has the CK export copies instead: the NPCs under new FormIDs (EditorID + `CK`)
in a staging plugin, `FaceGenTest4CK.esp`, written into overwrite with the
hair `.tri` and stand-in rear textures. Every file the CK writes is new. The
heads are then renamed to the real NPCs' paths in the test mod, with the
texture paths inside each FaceGeom rewritten to match, and everything staged
is removed. A plugin in overwrite that is not in `plugins.txt` loads as the
CK's active file (as the calibration plugins do).

#### <a id="rear-head-part"></a>Each NPC's own rear head part

On the slider route the CK builds the FaceGeom, so a per-NPC rear texture
needs a record. The test plugin gives each NPC a copy of its race's rear head
part (`*HeadHumanRearTEMP`, part type 9) in place of the race's in its PNAM. The
copy has its own texture set: the body's `_n` and `_s` with the NPC's own `_d`.
It also has the Uses Body Texture flag (0x20) cleared, because with that flag
the part takes the body's texture set.

#### <a id="hair-morphs"></a>Hair that follows the sliders

A head part follows the morph presets only through its own chargen `.tri`
(HDPT `NAM0` 2, `NAM1` the path under `Meshes`). Vanilla hair has none, and
it is skinned to `HEAD` alone, so sculpt regions (face bones) do not move it
either. Willow's hair gets a chargen `.tri`. The vertices and triangles are
its NIF shape's, and each morph of `BaseFemaleHeadChargen.tri` is copied to
each hair vertex from its nearest head points, inverse-distance weighted, the
way Outfit Studio copies slider data. Both files are in the same character
frame: the hair's nearest head point is 0.1 units away.

## <a id="build-faces"></a>Built: test mods 4–6 in the game build (2026-11-12)

The build now makes every face the way the accepted test mods did, and the
scratch tool (`face.slider_facegen`, `face.slider_records`) is gone.

| Step | Where | What |
|---|---|---|
| Slider fit | records stage: `spike.face_fit.sculpt_fit` → `face.slider_fit.fit` | Never-maxed fit (±0.6, a ridge per control, at most one morph preset per group) of FNV's own face (C2F) over the 19 [proportions](#proportions); written as FMRI/FMRS plus MSDK/MSDV |
| Own face set | records stage: `spike.own_heads` | The race's FTST gets Fallout4's young normal and specular (TX01, TX07) |
| Hair | records stage: `spike.own_heads` | Each converted hair gets `<mesh>Chargen.tri` ([hair morphs](#hair-morphs)), HDPT `NAM0` 2 / `NAM1` |
| CK export | faces stage: `spike.facegen` | As before |
| Refine | faces stage: `spike.facegen_skin.refine` | Each NPC refitted to aim + (record's predicted − CK's measured), keeping the record's preset keys so MSDV keeps its size; patched in place; CK exports again |
| Skin | faces stage: `spike.facegen_skin.skin` → `face.npc_skin` | Base NPCs: T1 with the tone kept in. Own face sets: the CK's texture scaled to FNV's whole skin, and [FNV's shine](#fnv-shine) on face and rear head. Both: [FNV's brows](#fnv-brows) and none of FO4's, QNAM and Skin Tone TEND scaled to the tone, patched in place |
| Rear head | `face.npc_skin.rear_head` | Its own texture from FNV's colour, faded to the body at the neck |

Files are read as the CK sees them (MO2's profile), past the mod folder of any
plugin whose description starts `FaceGen test`. Records are
[the plugin's and its masters'](#own-records).
The folders the plugin's own build found its masters in (its stamp's
`--plugin-dirs`, `build_steps.stamp_flag`) come first: the app passes the
game's output there, and the selected profile need not enable it. In
f3nv-0.14 it didn't (an FNV DLC faced with a Fallout 3 profile selected):
every face worker died at its start (`master falloutnv.esm not in …`), all
113 Dead Money heads failed, and the overrides step stopped looking for
`FalloutNV.esm` in Fallout 4's Data.

<a id="own-records"></a>**Only the plugin's and its masters' records (#378, 2026-12-26, not built or played).**
Until then a face read the profile's whole load order, as the CK does, so a
person a DLC overrides was drawn as the DLC on disk had them. In a full round
that is the DLC's *old* build: Elder Lyons got black hair and a black beard from
the Broken Steel built before, while his new record has silver hair, and Broken
Steel's own faces then saw no change to draw. A DLC or mod draws the faces it
changes itself ([override faces](#override-faces)), so a game's faces need none of
them.
- **Measured** on the built plugins, over every person each adds: the load order
  changed records of Fallout3.esm alone, 26 `NPC_` that Broken Steel overrides
  (16 of them people whose face is drawn), and none of FalloutNV.esm, Dead Money
  or Broken Steel. No race, head part, hair color or texture set differed.
- Those people were also never refitted (17 "overridden by a later plugin, left" in the last run's log). They
  are now, and Broken Steel's faces step copies the values into its overrides
  ([add-on faces](#addon-faces)).
Since 2026-11-24 (commit `b98daa56`) the CK export rows above are our own
FaceGen ([own stage](#own-stage)), and the refine fits to that; the CK no
longer runs.

### The rear head lives only in the FaceGeom

The test plugins gave each NPC a [rear head part](#rear-head-part) record.
The build does not: a per-NPC TXST cannot name a texture cut to the rear
head's UV island, because the part mesh's UVs still point into the full body
texture. So, as in the [third test mod](#rear-head-texture) (played, seams
gone), only the FaceGeom names it. The rear texture is cut to a square around
the shape's UV island (`ISLAND_PADDING` out), the shape's UVs are moved onto
it, and it is written at 512 (`REAR_SIZE`) in the body texture's format. On a
2048 body texture the island is about 400 texels across. Measured on Doc
Mitchell: the crop draws the same as the uncropped texture (float difference
0). The shipped 512 BC1 file is within 1.1 of 255 (median), 4.5 (p95) at the
rear head's vertices. The rear `_d` is 174,904 bytes, against 2.8 MB at 2048.

<a id="rear-relief"></a>**The rear head's normal map is cut too** (#351,
2026-12-25). Until then only the color and shine maps were cut. The shape's
moved UVs still read the whole `BaseMaleBody_n`, so the back and shoulders'
bumps lay over the scalp, and a bald head looked dented along its middle.
Everyone fitted had it from `a0ca2853` (2026-11-12) on. The cut is the body's
own map, the same for everyone with that skin and rear head part, so they share
one `rear_<hash>_n.dds` (350 KB) in the plugin's FaceCustomization folder. About
7 cover every person converted, where one each would add 1 GB to FalloutNV.esm.
The hash is of the body map's path and the region. A face's
[cache entry](#skin-cache) names its cut, and the stage writes each one once
after the pool, since eight workers would write the same file at once.

No new records come from this: the own face set TXSTs and own hair HDPTs
already exist (hashed FormIDs) and only gain fields. No existing FormID moves.

### Cost, measured on a dry run (Doc Mitchell base, Willow own)

| Work | Per NPC | FalloutNV.esm (2,957 fitted faces) |
|---|---|---|
| Slider fit at record time | about 0.3 s after a 1 s setup per worker | about 2 min on 8 workers |
| Refit to the CK's export | 0.12 s | under 1 min |
| Second CK export | 0.43 s | about 21 min (one process) |
| Skin (face, rear, tone) | 3.0 s base, 3.1 s own | about 19 min on 8 workers |
| Worker start | 2.5 s per worker | — |
| Disk | +175 KB rear `_d`; own face sets +350 KB rear `_s` | about 0.5 GB |

A converted hair's chargen `.tri` is about 576 KB. Only plugins with their own
hair have one; FalloutNV.esm has none.

### Published face fits

`FIT_VERSION` is 11: version 11 (2026-12-26) changes the tint fits, whose FNV
color no longer holds the [eyes FNV paints](#eye-paint). Version 10
(2026-12-25) changes only the head parts, the
[beards](fo4_spikes.md#beard-shapes) and a few hairs (8 and 9 were tries, never
published). Version 7 (2026-12-25) changes the tint fits, whose FNV
colour no longer comes from [inside the mouth](#texel-facing). Version 6
(2026-12-25) changes only the head parts, the
[eyes](fo4_spikes.md#eye-match) and the hair colour of a bearded person with no
hair. People given [their race's hair or eyes](fo4_spikes.md#race-looks) (#336)
needed no bump: the key holds the hair and eyes FNV draws, so theirs changed.
Version 5 (2026-11-23) only catches up with two changes
that altered fits without a bump: the sculpt fit solving only the controls a
measure sees, and the game's soft-light skin tint. The six reference faces
(`tests/test_fo4_face_fit_version.py`) had all changed. The sculpt entry is (FMRI/FMRS bytes, ((MSDK key,
weight), ...), rms): numbers and Fallout4.esm keys only, so the fits are still
publishable. The basis hash now covers the preset bases too. The refine round
is per machine (it reads the CK's export) and is not published. Version 4:
only head parts drawn as hair are brows or facial hair (the eyepatch's tint
fit no longer counts it as a brow; see
[spike 2](fo4_spikes.md#spike-2-hair)). The fits file must be re-exported and
republished under version 4.

## <a id="calibration"></a>Built: face calibration without the Creation Kit (2026-11-23)

**Code:** `fo4_import/face/calibration.py`, called by `Npcs.__init__` (the
build's people stage) and by the faces stage before anything else.

**Why.** The six face bases (sculpt, preset and tint, per sex) were measured
by `spike/sculpt_calibration.py`, which made the CK export calibration NPCs
through MO2. Nothing in the app ran it. A fresh install of release f3nv-0.2
had no bases, so:

- the build's `Npcs._kind` marked every human not fittable, with no count or
  warning. Every NPC got the template face: no fitted sliders or tints and no
  FNV hair choice;
- the faces stage wrote its heads, then crashed in the slider refit
  (`sculpt.load_basis()` returned None) and left its stamp at `running`.

The bases can't ship. They hold Fallout 4's own head mesh and texture data.

**What runs now.** `calibration.ensure()` measures every missing base on the
user's machine. It writes each calibration plugin to a scratch folder and draws
its NPCs with our own FaceGen (`facegeom.build` for heads, `face_tint` for the
face `_d` at the CK's 2048), reading only Fallout4.esm and the game's
archives. No CK and no MO2, so it can run on Linux and Mac. The CK tool is
deleted. Measured on the dev machine: sculpt 19 s per sex, presets 1.4 s,
tints 39–55 s, so about 2.5 minutes for all six. On the slower test laptop
it took 6.6 minutes, and the files came out byte-identical to the desktop's.
A seventh and eighth, the default face [without its brow](#fnv-brows), take
1 s each; no record fit uses them, so they are not in the basis hash.

**Against the CK-measured bases** (2026-10-06 male, 2026-10-12 female):

| Base | Worst difference | Mean | Note |
|---|---|---|---|
| Sculpt, male / female | 0.0078 / 0.0078 | ~0 | half-float rounding of the stored positions |
| Presets, male / female | 0.0117 / 0.010 | ~0 | same, once heads take presets ([preset morphs](#preset-morphs)) |
| Tints, male / female | effect error median 12% / 19% | 0.07 / 0.09 of 255 | ours 3–6% weaker; worst are texture-set detail layers (slot 22: crater skin, blemishes, pocks) at 0.62–0.89 of the CK's strength |
| Tint baseline | — | 1.3 / 2.1 of 255 | the CK's was read back from its compressed DDS |
| Baseline head | same parts, names, block counts | — | face within the head writer's known 0.044 offset; one bone name differs in case (`Head` / `HEAD`) |

The tint gap doesn't matter much. The faces stage draws a face's textures with
this same code, and for a fitted NPC the skin step redraws the `_d` from FNV's
own face colours anyway. The new bases have a new basis hash, so every face is
fitted again once (`face_fits.basis_hash`).

### <a id="preset-morphs"></a>Morph presets in our own heads

Until 2026-11-23, `facegeom.build` skipped the NPC's morph presets (MSDK/MSDV).
So with `--own-facegen` the refit compared a head with presets (the record's
prediction) against ours without them. `face/chargen.py` now applies them the
way the CK does. Measured against the CK's preset basis, all 31 presets per sex
match within 0.010–0.012:

- A preset key (MSDK) names the race's preset (MPPI) for the NPC's sex, and
  that preset names a morph (MPPM). The weight is MSDV. Morph names match
  without case: the mouth's `.tri` spells `OverBite` where the race says
  `Overbite`.
- Each part that lists a chargen `.tri` (HDPT NAM0 2, then NAM1) takes that
  morph's delta for `.tri` vertex *i* on its own vertex *i*. Vertices past the
  `.tri`'s count stay put. BaseMaleHead.nif has 1,696 vertices and its
  CharGen `.tri` 1,690. The CK leaves the last six at 0. Matching by nearest
  position instead gives errors up to 0.14 there, and up to 0.22 on the female
  head. That `.tri`'s own positions are more than 0.01 off the mesh's at 171
  vertices (133 on the male), so nearest position picks the wrong vertex.
- The deltas go on the part's `_faceBones` twin before the sculpt skins it, as
  morphs come before bones. With no sculpt, they go on the mesh's own vertices.

## <a id="sculpt-regions"></a>Decoded: sculpt regions through the face bones (2026-11-12)

**Code:** `fo4_import/face/face_bones.py`, called from `facegeom.build`.

Our FaceGeom now moves each part's vertices by the NPC's sculpt regions
(FMRI/FMRS) itself, as the CK does, without the CK. The mechanism, all read
from vanilla files:

- `meshes\actors\character\characterassets\humanracefacialboneregions{male,female}.txt`
  is JSON: 32 regions per sex, each with `ID` (the FMRI value), `Name`, and
  `BonesA`. Each bone has `Maxima` and `Minima` for Position xyz, Rotation
  xyz (degrees) and Scale xyz. `Defaults` is all zero in vanilla. The race
  record holds only FMRI and FMRN.
- FMRS holds 9 floats: position xyz, rotation xyz, scale, then two unused
  floats. A value v adds |v| times the bone's Maxima (v ≥ 0) or Minima,
  summed over every region that names the bone. The single scale control
  drives all three scale axes.
- Bone `bone_X` in the JSON is node `skin_bone_X` in
  `skeleton_facebones.nif` (`skeleton_female_facebones.nif`). A bone's node
  becomes `local @ T(pos) @ Rz @ Ry @ Rx (negated angles) @ diag(1 + scale)`,
  and the skeleton carries that down its hierarchy (`C_Chin` under
  `C_MasterBot`, the eyelids under the eyes; scale reaches children too).
- Every head part mesh has a `*_faceBones.nif` twin with the same vertices
  (gap 0.0 on Doc's 12 parts), skinned to the face bones. Each bone's move in
  its own frame (`rest⁻¹ @ moved`) is applied about the twin's bind
  (BSSkin::BoneData), weighted by the twin's skin weights.
- The twin's `CustomizationRemapData` (per vertex: 4 half weights and 4 bone
  bytes) and `CustomizationRemapNewBonesData` rebind the vertices to body
  bones (HEAD, Neck) after the bake. They don't change positions.

Doc Mitchell (32 regions, no morph presets) against the CK's own export:

| Part | Max | RMS |
|---|---|---|
| MaleHeadHuman | 0.044 | 0.0054 |
| MouthShadowMale | 0.043 | 0.0103 |
| HairMale08 | 0.041 | 0.0101 |
| BigBeard20_Hairline | 0.035 | 0.0054 |
| MaleHeadHumanRearTEMP | 0.032 | 0.0096 |
| BigBeard20, MaleMouthHumanoidDefault, MaleNeckGore | 0.030 | 0.003–0.008 |
| the four eye parts | 0.002 | ≤ 0.0005 |

Without the sculpt the head is up to 0.37 off. 0.045 units is about 0.6 mm.

The remainder is deterministic (left and right vertices match) but it is not
a bone effect:

- Vertices skinned to a single bone match within half-float precision.
- Vertices whose bones are all unsculpted (neck, rear head) still move up
  to 0.03. On the rear head the move is along mesh z only, and its sign
  follows each vertex's weight-sum error (half weights summing to 1 ± 0.0003).
- A free affine move per bone, fitted to the CK, lowers the error only
  slightly (neck gore 0.0068 → 0.0058 RMS).

Ruled out, each measured on Doc:

- dual-quaternion blending (no change);
- the race's body-weight bone scales (`humanracebonescales*.txt`, many times
  worse when applied);
- the chargen `.tri` morphs (0.0056 → 0.0054);
- a frame mismatch between the skeleton and the binds (relative transforms
  agree within 0.04°);
- `skeleton.nif` in place of the facebones skeleton (0.07° apart);
- rounding to half floats at character height.

The vertex reader also learned eye data (`VA_EYE_DATA`, a float after the
skin), which FO4 eye meshes carry. Before, every vertex after the first was
read 4 bytes off.

### <a id="sculpt-census"></a>Census: all 2,382 CK faces (2026-11-12)

`tools/nif/facegen_census.py` compared our positions with the CK's export
(`temp/ck_facegen_reference_2026-11-12`) for every NPC. All 2,382 were
measured with no errors. Every part matched the CK file's part list and
vertex counts.

| Parts | Count | Median max | 99th percentile | Worst | Unsculpted median |
|---|---|---|---|---|---|
| Faces, mouths, neck gore, rear heads | 11,701 | 0.033 | 0.045 | 0.045 | 0.23 |
| Eyes | 9,363 | 0.002 | 0.002 | 0.003 | 0.19 |
| Beards | 376 | 0.035 | 0.15 | 0.15 | 0.36 |
| Hairs | 6,784 | 0.043 | 0.28 | 1.38 | 0.24 |

The leftover is a fixed offset per part, not a slider effect: a part's
error hardly varies across the NPCs who use it (MaleHeadHuman 0.044 to
0.045 over 1,557 NPCs; HairMale06 0.282 over 138; HairMale22 0.289 over 53).
It is there even for NPCs with no sculpt: the CK writes HairMale01 0.111
away from its mesh, and its `_faceBones` twin is the same mesh. The
largest hair offsets sit at the back of the neck, pulled toward the neck's
axis.

The plugin gives almost every NPC one of two body weights (MWGT): 2,277
NPCs have (0.552, 0.266, 0.182) and 680 have (0.545, 0.041, 0.415). So a
body-weight effect would show up exactly like this, fixed per part.
Measured, each on one NPC with no sculpt:

- A free 3x4 move per bone, fitted to the CK over all its parts, leaves the
  max unchanged (0.111). So the offset is per vertex, not per bone.
- The body-weight tables' blended scales, applied in each bone's frame,
  make it worse (0.216).
- Skinning with those scales on the mesh weights, then rebinding with the
  twin's `CustomizationRemapData` weights, helps only a little (max 0.111 →
  0.084, RMS 0.0137 → 0.0131).
- The mod's own `skeleton*.nif` overrides (the files the CK read) have the
  same node transforms as vanilla.

Body weight is ruled out. Parts used under two different weights have the
same error under both:

| Part | (0.545, 0.041, 0.415) | (0.5, 0.5, 0.0) |
|---|---|---|
| FemaleHeadHuman | 0.0332 (680 NPCs) | 0.0332 (34) |
| HairFemale12 | 0.0442 (9) | 0.0442 (13) |
| HairFemale01 | 0.0474 (38) | 0.0469 (34) |

So does MaleMouthHumanoidDefault under (0.552, 0.266, 0.182) and (0.75, 0.25,
0.0): 0.0296 and 0.0293. The large male hair offsets occur only under the
male weight, but they behave the same way.

The CK does not re-bind the hair either. On an NPC with no sculpt, the CK's
HairMale01 and HairMale06 have the source mesh's bones, binds and per-vertex
weights exactly. Only the positions differ, most on vertices led by
`Neck_skin`: HairMale01's mean error is 0.034 there, 0.012 on `HEAD` and
0.005 on `Head_skin`.

So the offset is something the CK does to each part's positions,
independent of the NPC. The CK's export stays the reference. 4 mm at the
back of the neck is for play-testing to judge, not a blocker.

One outlier is a CK quirk on a test NPC, skipped: FNV_TestFemaleNVPGSimple
(`42B3DE`, all sliders zero) has its HairFemale32_Hairline1 1.38 off. The
other 14 NPCs with that hairline and the same weight are within 0.045 to
0.050.

### <a id="face-d-decode"></a>The CK's face `_d`, decoded and ported (2026-11-12)

*Superseded by [the CK's face bake, read from its shader](#ck-face-shader). These were fitted before the shader was read; kept as the record.*

Measured against the reference set's `_d` (2048, read at 256 to 512).
Errors are mean absolute per channel, out of 255; the CK's own DXT
compression costs about 2.

- **Base:** the face set's diffuse: the NPC's FTST, else the race's
  DFTM/DFTF, through `facegeom.txst_slots`.
- **Skin tone** (TETI slot 12, a colour layer): Soft Light of the tone
  colour over the base, Photoshop's formula, in sRGB, at the layer's value.
  Blending in linear space is about 10× worse. NPCs whose only active layer
  is the tone match to 2.1–2.7 over four tones and both sexes. The tone's
  mask (`SkinTone.dds`, grey channels) is not used as is. Read through a
  gamma curve it shortens the tail (99th percentile 10.4 → 7.4) but raises
  the mean over 60 NPCs (2.79 → 3.09). So the tone goes on unmasked for now.
- **Race defaults:** an option with a default value (TTED > 0), in a slot
  the NPC lists nothing for, is applied at that value. In HumanRace this is
  the male Brow1 and the female FemBrow1 at 1.0; an NPC with no brow layer
  still gets brows ([taken out](#fnv-brows) of a converted face).
- **No skin tone:** an NPC with no Skin Tone layer gets the tone option's
  first TTEC colour (HumanRace female: 1157, 247, 239, 238) at full value.
  The 47 toneless female speakers and holotapes go from 54.8 to 2.8 with it;
  the other 12 template colours give 9.4–81.9. Only the tone slot does
  this: unlisted face paints don't show in the CK's output.
- **Detail layers** (value-only): the texture's RGB blended by the option's
  TTEB (Default = replace, Multiply, Overlay, Soft Light, Hard Light), at
  strength value × alpha. For Default-blend details other than brows (the
  Splochy blotches), the CK's strength measures as value × √alpha, applied
  twice. For example, Splochy4 at value 0.61 measures 0.36, 0.56, 0.68, 0.77
  and 0.82 at alpha 0.2, 0.3, 0.5, 0.7 and 0.9. Soft Light details fit the
  plain value × alpha. Dropping each of Doc's layers in turn confirms every
  layer's own blend operation.
- **Colour layers** keep their mask in the grey channels (alpha is 1). In
  FalloutNV.esm only the skin tone is one, so the rest are untested.
- **Template colours:** a TEND template value is a TTEC entry's *Template
  Index* field (HumanRace's presets name 1657, 1658, ...), not its position
  in the TTEC list. LooksMenu's `CharGenTint.cpp` reads it the same way.

**Ported:** `fo4_import/face/face_tint.py` (`face_diffuse`; tests in
`tests/test_fo4_face_tint.py`). It isn't wired into the build yet. One 2048
face takes 6 s, plugin loading included.
`python -m tools.nif.facegen_census --textures` measured all 2,382 CK faces
at 256: no errors, mean 2.53, median 2.55, p90 3.03, worst 5.71; 6 NPCs
above 4 (burned bodies and scarred or painted faces). The median 99th
percentile is 13. The super mutants' face sets use `fnv\tinted` textures
that are only in the built mod, so the census needs
`--dirs <mod folder>` for them.

Most of the remaining tail is in two areas. Neither has an authored source
yet, so neither is in the model.

- **Lips: an unlisted lip colour.** With the tone model applied, the CK minus
  ours in the lips is nearly the same for every male, whatever the tone:
  about +2, +13, +11 on the lower lip and −2, +10, +10 on the upper. On 30
  males its average has exactly the shape of `LipColor1Male.dds` (HumanRace's
  slot 13 "Paint" option; xEdit names slot 7 "Lip Color"). Adding that option
  with each of its 11 TTEC colours, 12 of 15 sampled males fit best with
  entry 2 (the other three pick entries 0 or 8): colour 157, 177, 198, Soft Light, alpha 0.50. That cuts the error inside
  the mask from 13.9 to 4.8. No NPC lists the option, its TTED is 0, and the
  race's 15 male presets disagree on lip colour, so nothing authored picks
  entry 2. Females (`LipColor1.dds`) fit less clearly: 5.7–7.8 drops to
  4.0–5.1, with no single entry.
- **The lower-left island: the tone weight follows the SkinTone mask on a
  curve.** The island is where `SkinTone.dds` is black (0.03), and the CK
  leaves it near the base, so our unmasked tone is 20–40 too light there.
  Fitting the tone's weight per texel (CK = lerp(no tone, full tone, w)) over
  24 NPCs gives w = 0.28, 0.38, 0.47, 0.54, 0.60, 0.65, 0.69, 0.72, 0.76, 0.78
  for mask bins 0.025 to 0.475, then about 0.95–1.0 above a mask of 0.6. The
  map is sharp, so it isn't a blurred mask. Linear, gamma 1/2.2, √, linear
  space, a two-part model (masked soft light plus a 0.04 normal blend toward
  the tone: RMS 3.16 → 2.61), and a different base texture all fail to fit
  it. The face set has no alpha mask. Texels below a mask of 0.5 are almost
  all in the island, so this curve can't be told apart from "the island is
  special".

The island core is 348 of 262,144 texels at 512 (0.13%), so these areas
matter for how the face looks up close more than for the whole-texture mean.

### <a id="face-maps"></a>The CK's face `_msn` and `_s`, decoded and ported (2026-11-12)

*Superseded by [the CK's face bake, read from its shader](#ck-face-shader). These were fitted before the shader was read; kept as the record.*

Both are BC5 at 2048, so only red and green carry data.

- **Base:** the face set's slot 1 (`BaseMaleHead_n`, tangent space despite
  the `_msn` name) for `_msn`, and slot 7 (`BaseMaleHead_s`) for `_s`. A
  tone-and-brow NPC matches them to 0.2 and 0.7. The wrinkle map (slot 2)
  is not baked in (3.4–4.5 off).
- **Layers:** each value-only layer whose option has a second (`_n`) or
  third (`_s`) TTET texture lerps that texture's red and green in. The
  weight is value × √(alpha of the layer's own `_d`), once, for every blend
  operation. Colour layers (the skin tone) leave both alone. 97 of
  HumanRace's 143 male options carry `_n` and `_s`.
- **Measured on 40 NPCs at 256:** mean error 0.91 (`_msn`) and 0.99 (`_s`)
  with the diffuse's weights. With √alpha for all layers, five NPCs with
  20–36 Soft Light details went 2.69 → 2.06 on `_msn`. The exponent scan
  (0.35, 0.5, 0.65, 0.8, 1) has its minimum at 0.5 for `_msn`; `_s` is flat
  from 0.5 to 1 (3.1–3.2). Blending by the option's own operation is worse
  (`_s` 9.4 on those five), and so is weighting by the map's own alpha
  (`_msn` 7.0, `_s` 31.9).

Ported in `face_tint.face_map`; `facegen_census --textures` now measures
`_d`, `_msn` and `_s` per NPC. All 2,382 CK faces at 256, no errors:

| Texture | Mean | Median | p90 | Worst | NPCs above 4 |
|---|---|---|---|---|---|
| `_d` | 2.53 | 2.55 | 3.03 | 5.71 | 6 |
| `_msn` | 0.55 | 0.33 | 1.66 | 2.64 | 0 |
| `_s` | 0.87 | 0.46 | 2.47 | 4.86 | 110 |

The worst `_msn` and `_s` NPCs are fiends and gang members with many detail
layers (99th percentile 32–45, so the miss is local). Not chased further.

### <a id="own-stage"></a>The faces stage writing its own FaceGen (`--own-facegen`, 2026-11-12)

`python -m fo4_import.spike.facegen ...` writes the heads itself. Since
2026-11-24 it is the only route: the CK export, its fallback for failed
NPCs and `--collected` are gone, and `--own-facegen` is accepted with no
effect (faces stamps of older builds replay it). Before that, the one run
with failures in 286 logged face runs (`temp/facetest/dm_run2.log`, a
2026-11-21 Dead Money dev run: 5 KeyErrors on face textures the master's
build writes) left the CK fallback failing on the same 5 NPCs; the next
real Dead Money build wrote all 64 faces.

- **Which NPCs:** the ones the CK exports. An NPC gets FaceGen when it
  takes no traits from a template (TPLT plus ACBS template flag Use Traits,
  u16 at byte 14) and its race has FaceGen Head (RACE DATA flags, u32 at
  byte 32, bit 0x2; xEdit's layout). On FalloutNV.esm this predicts the
  CK's 2,382 exported and 1,220 skipped NPCs exactly
  (`facegeom.exported`). Only NPCs the plugin adds are considered; the
  reference has no FaceGen for overridden master NPCs.
- **What is written:** per NPC, `facegeom.build`'s FaceGeom NIF and
  `face_tint`'s `_d`, `_msn` and `_s`, drawn at vanilla's sizes and
  encoded at vanilla's formats (`_d`, `_msn` BC1 1024, `_s` BC5 512, full
  mips; [audit fixes](fo4_pipeline.md#audit-fixes)), under the CK's names.
  The CK route's re-encode step is skipped for them.
- **Then as before:** the slider refit (against our heads now), a second
  pass for the refitted NPCs only, `npc_skin`'s FNV skin, rear head and
  tone, and packing.
- **FNV's head shape** for the people `--reshape` names
  ([wrapped heads](#wrapped-heads)), in the skin step.
- **Speed:** `facegen_skin.pool`, sized by `facegen_skin.workers` (half
  the cores, capped by free memory). That's the one place a shared worker
  setting hooks in.
- **Failures:** each NPC's error is caught in its worker and listed;
  texconv has a 120 s timeout, and a broken pool fails every NPC instead
  of hanging. A failed NPC is listed with its error and left without
  FaceGen; the stage still finishes. (texconv is gone since 2026-11-23:
  [own encoder](#own-dds-encoder).)

**Proof (2026-11-12):** `facegen_own.write_face` over all 3,602
FalloutNV.esm NPCs on a scratch copy against tonight's CK reference, 8
workers (`facegen_skin.workers`):

- **Selection:** 2,382 written and 1,220 skipped, exactly the CK's set.
  No errors.
- **FaceGeom:** every head has the CK's shapes. Median worst vertex 0.076,
  one above 0.3 (the census's 1.38 hair outlier).
- **Encoded textures**, decoded at 256: `_d` mean 2.63 (worst 5.64),
  `_msn` 1.37 (worst 3.48), `_s` 1.23 (worst 4.46). That's slightly above
  the census because vanilla's `_msn` is BC1 where the CK writes BC5.
- **Time:** 31 minutes, a median 5.4 s per NPC in the pool (2.1–2.7 s
  alone). One CK export ran 0.43 s per NPC serially (293 in 127 s). The CK
  route exports every NPC twice; ours redoes only the refitted ones.

Since run: the stage is the only faces route in every release build from
2026-11-24 on.

#### <a id="slider-places"></a>Sliders rounded before they are written (2026-12-27, issue 376)

`slider_fit.as_stored` rounds a fit's sculpt values and preset weights to
`PLACES` (4) decimals, zero unsigned. The records stage's `fit` and the faces
stage's `refit` both go through it. Before, only `fit` rounded: the refit
wrote the solver's own last bits, so running the stage again on New Vegas
moved 106 of the people Goodies.esp reads, and 16 finished plugins counted as
stale.

- **What moved:** controls whose true answer is 0. The solver leaves a
  remainder around 1e-17 there, and FMRS (32-bit floats) keeps it, sign and
  all. The same last bits on a value like 0.3 vanish in the 32-bit float.
- **What moves them:** the arithmetic BLAS uses. Refitted from the as-built
  FalloutNV.esm at one thread, 540 sampled people match the shipped plugin to
  the byte, and 100 of them do so again in reverse order. OpenBLAS's Haswell
  kernel (another CPU's) changes the FMRS of 66 of 100 people, by at most
  6.4e-16; 16 threads change 2 of 540, by at most 1.1e-13. Which condition
  changed in the run that was reported is not known.
- **With the rounding,** 100 people's sliders, records, first and second heads
  are byte-equal at 1 thread, 16 threads and under the Haswell kernel.
- **Not covered: another CPU's kernel moves the skin.** Under the Haswell
  kernel the skin tone (QNAM) of 6 of 6 people moves by about 2e-6 and some
  texels of their face and rear head textures change. Rounding cannot hide a
  gap that size. On one PC, 1 and 16 threads give the same skin files and tone
  (6 people).
- **What rounding costs:** over the 7,934 people with sliders in 19 built
  plugins, no slider or weight changes by more than 0.00005, where the fit's
  range is ±0.6, and no face vertex by more than 0.00008 game units. The
  FaceGeom's own half-float step is 0.0078.
- **Cached work:** `FIT_VERSION` stays, as `fit`'s results are the same. Every
  refitted person's record changes once, so their second head and skin are
  made again once; the first heads are kept.

#### <a id="second-pass"></a>The second head pass draws meshes only (2026-11-12)

The faces stage draws every head (2,382 in the 2026-11-12 run), refits the
sliders, then draws the refitted ones again (2,237). The second pass used
to redraw their `_d`, `_msn` and `_s` too, about half the first pass's
680 s. But the refit (`facegen_skin.slider_edit`) writes only FMRS and
MSDV, and the face textures read neither: `face_tint` imports only
`facegeom`, and no texture code names FMRS, MSDV, MSDK or FMRI. Sliders
reach the FaceGeom NIF only, through `face_bones`.

Now the second head asks for no texture kinds (`whole_faces.made`), so
`face_files` draws the NIF alone and the first head's textures stay on
disk for the skin step. The work cache keys on the kinds too, so a
mesh-only entry never stands in for a full one.

Proof on a scratch copy of the built plugin: 12 exported NPCs drawn, then
refitted by `refit_face`, with the sliders patched into the plugin and
reloaded, then drawn again. All 36 textures were byte-identical to the
first draw, and all 12 FaceGeom NIFs changed.

#### <a id="skin-speed"></a>The skin step's speed (2026-11-12)

`facegen_skin.skin_face` took 2.3 s a face in one process (12 faces),
more than drawing the head. Profiled over 11 faces, the time went to
mapping texels, not to colour:

- `texel_points` looped over every triangle in Python, solving each one's
  barycentrics (77,091 `linalg.solve` calls), once per call: the face, the
  rear head and the specular map each asked again.
- `texel_map` rebuilt FNV's mean-head surface and a k-d tree of it on every
  call, and `align` built another.
- `neck_weight` searched the full distance to the seam for every texel,
  and `body_at` built a k-d tree of the body and looked up every texel,
  though the fade only reaches texels within `NECK_BLEND` of the seam.

What changed. Every output is byte-identical:

- **`texture.texel_cover`** keeps, per UV layout (UVs, triangles, size),
  which texels fall in which triangle and their weights (`COVERS`, 8, per
  process; a 1024 face's is 800k texels, 37 MB). `texel_points` only weights the face's own points:
  `np.matmul` over the stacked weights gives the same floats as the
  per-triangle product.
- **`bake.mean_surface` and `bake.point_tree`** keep FNV's mean-head
  surface and the k-d trees of it and of a body. `texture.padding` keeps a
  layout's island padding.
- **`skin_seams.neck_weight`** stops its search at `NECK_BLEND`; a farther
  texel's weight was 0 already. **`skin_seams.faded`** draws the body's
  colour only where the weight is above 0. Elsewhere the old sum added
  `body × 0`, which changes nothing.
- `memo.by_content` takes how many results to keep.

Measured on a scratch copy of the built plugin: 13 exported NPCs, heads
drawn and then skinned in one process, by the old code (HEAD's tree) and
the new. The machine was busy with another build (82–90% CPU), so times
moved between runs:

| Run | Old, median a face | New, median a face |
|---|---|---|
| First pair | 3.36 s | 1.99 s |
| Back to back | 3.61 s | 2.28 s |
| Final code | | 1.92 s |

All 69 files (FaceGeom NIFs, `_d`, `_msn`, `_s`, rear head textures)
were byte-identical every time. What is left per face is real work: each
face's texels are matched to FNV's head by its own points (`texel_map`'s
query, about 0.29 s a call, twice a face), plus colour sampling, medians
and texconv. FalloutNV.esm has no fitted NPC with its own face texture set
(33 have FTST, none FMRI), so the own-set path (`own_face_texture`) wasn't
measured; its changed parts are the `texel_map` the base path proves.

#### <a id="own-cache"></a>Faces kept between builds (2026-11-12)

Every base build rewrites the plugin, so the faces stage used to redraw
all 2,382 heads. Now `facegen_own.cached_files` keeps each NPC's four
files (FaceGeom NIF, `_d`, `_msn`, `_s`) in the work cache (site
`own_face`), and a later build writes the kept files without drawing them.

- **Key:** the plugin, the NPC's local id, its NPC_ record as indexed
  (owner, signature, subrecords), its plugin's masters, and texconv's
  bytes. A refitted NPC has a different record, so the first pass and the
  second (refit) pass each keep their own entry.
- <a id="own-cache-key"></a>**Not the load order (2026-11-14).** The key
  held every loaded plugin's masters. `Sources` loads the CK profile's
  whole load order (all 32 mod plugins, `f3nv_trace.esl`,
  `CleanroomUI.esl`, `FastAddItemMenu.esp`), so adding or removing any of
  them remade all 2,382 faces: the 11-13 and 11-14 runs had 0 hits from
  51,630 entries. 2,075 NPCs had the same NPC record in both runs yet two
  entries, one per run. A probe running `cached_files` twice in separate
  processes hit every time, so the key is stable otherwise. Another
  plugin's override of a record the face reads is still caught: each read
  record's digest covers which plugin it came from.
- **Checked on use:** every other record and file the face read, by
  SHA-1. `Sources.record`, `get` and `read` note each one in
  `Sources.seen`; `Sources.stored` reads a file without noting it, for the
  check. The work cache's `.ran` record covers the code
  ([code identity](fo4_plugin_layout.md#code-identity)).
- **Per-process memos:** face code caches masks, gradients and skeletons
  per process, so a face can use a file an earlier face read. An entry
  therefore also lists everything earlier faces in the same worker read,
  except other NPCs' records. Without that exception, one changed NPC
  remade every face drawn after it in its worker; the proof caught it.
- **Where:** in `facegen_skin.pool`'s workers, which already hold the
  records. Refine, skin and pack run as before: they patch the plugin and
  the NIFs every build.

Proof on a scratch copy of the built plugin, six NPCs (three exported),
one process each run:

| Run | Result |
|---|---|
| Empty cache | 3 written, 3 skipped; 3.55 s for the first face (memos filling), then 0.54 s and 1.17 s |
| Again, new process | all kept: 0.47 s for the first (hashing the shared inputs), then 0.02–0.05 s; every file byte-identical to the first run and to an uncached draw in that process |
| One NPC's QNAM changed | that NPC written (0.66 s); the other two kept |

An entry is about 2 MB, so all 2,382 faces need about 5 GB; `prune`
drops entries no build used for 14 days.

Before the cache, the whole `--own-facegen` stage took 3,390 s end to end
(2,382 first heads, 2,193 refit, 2,237 second heads and skins, then
packing 22,674 textures and 152,521 Main and voice files). The log has no
per-step times. The first build with the cache fills it, so the cached
time comes from the build after that; not measured yet.

#### <a id="own-stage-speed"></a>Speed (2026-11-12)

Profiled per face, one worker, 42 different NPCs: tint 1.83 s, texconv
with its PNG hand-off 0.47 s, FaceGeom 0.08 s. Tint time was numpy
blending over the whole 1024² image for every layer (about 17 `_d` and 22
map layers a face), plus reloading masks: 68 distinct masks went through
a 24-entry cache (541 hits, 2,122 misses).

What changed. The output is byte-identical: every file of the whole set
matches the previous code's.

- **Each layer is drawn only inside its painted rectangle**
  (`face_tint.painted`). A colour layer is masked by its texture's red
  channel. A value-only layer and its `_msn`/`_s` maps are masked by the
  diffuse's alpha. Outside that rectangle the lerp weight is 0, so the
  pixels can't change. The median mask's rectangle is 15% of the square
  (10 of 68 cover over half). The skin tone stays whole-image.
- **Crops are cached once per worker** (`face_tint.crop`), as uint8, not
  whole float textures. That's 186 MB after 41 faces; whole uint8 images
  were 478 MB.
- **texconv gets an uncompressed TGA** instead of a PNG: saving drops from
  0.10 to 0.003 s a texture, and the DDS bytes are the same.
- **Tried and dropped:** batching several textures into one texconv call
  (0.06–0.09 s a texture either way) and `-singleproc` (no steady gain in
  the pool). Both kept identical bytes.
- **Worker memory:** a worker peaks at 1.84 GB loading `facegeom.Sources`
  (1.42 GB private after), so `facegen_skin.WORKER_BYTES` is 2 GB, up from
  1. Eight workers at the old 1 GB ran out of memory with 15 GB free.

Pool, 63 faces with warm workers: 0.90 s a face on 1 worker, 0.40 on 4,
0.33 on 6, 0.30–0.36 on 8. It levels off at about 6, so `workers()`
stays half the cores, capped by memory. Before, it was 0.82 s a face on
8 workers.

Whole set, every FalloutNV.esm NPC through `facegen_skin.workers` (6
workers, held down by memory, with 15 GB free): 2,382 written, 1,220
skipped, 0 errors in 680 s (0.29 s a written face, 11 minutes). All 9,528
files are byte-identical to the previous code's.

#### <a id="own-dds-encoder"></a>Our own DDS encoder replaces texconv (2026-11-23)

**Code:** `fo4_import/base/dds_encode.py`, called by `face/texture.py`
(`vanilla_dds`, `write_dds`, `dds_like`, `dds_as`; `vanilla_face_texture`
was removed with the CK route on 2026-11-24) and
`spike/terrain_lod.lod_texture`.

The face and terrain LOD textures went through the Creation Kit's
`Tools/Elric/texconv.exe`, which ties the stage to Windows and to the CK.
Now they go through our encoder. The Faces stage no longer needs the CK,
except the fallback for NPCs our FaceGen fails on (that fallback went on
2026-11-24).

- **Formats.** BC1, BC3 and BC5 only, with legacy four-CCs (`DXT1`, `DXT5`,
  and `BC5U` as texconv wrote it). A census of every texture BA2 in
  Fallout 4's Data found only these three in `textures\actors` (BC1 4,062,
  BC3 973, BC5 3,391), apart from 58 uncompressed BGRA files that
  `dds_layout` never accepted. Any other format raises.
- **BC1:** endpoints on each block's principal color axis, inset by a
  sixteenth of the range, then refit by least squares on the chosen
  indices; the closer of the two fits is kept. Indices come from projecting
  onto the endpoint line. BC3 adds `dds_codec.encode_bc4_channel` for alpha;
  BC5 is that for red and green.
- **Mips:** each channel filtered on its own (box shrinking, bilinear
  growing), so color is not weighted by alpha.
- **Faces encode once.** `own_face_texture`, `base_face_texture` and
  `own_facegen.write_skin` used to write a one-level BC3 and then have
  texconv re-encode it to vanilla's BC1; they now encode the RGBA straight
  to vanilla's format, which avoids compressing twice.
- **The work cache keys** of `facegen_own` and `facegen_skin_cache` dropped
  texconv's SHA-1. The code record covers the encoder, so every face
  misses once after this change.
- **BC1 in C (2026-11-25).** `bc1_blocks` was numpy and cost about 1.2 s of
  a face's 4.5 s (head and skin, desktop). The same algorithm is now
  `native/src/bc1` (`f3_bc1.dll`, built by `gen_native_c f3_bc1`, loaded by
  ctypes). Its version is `dds_encode.BC1_VERSION` and the library's
  `f3_bc1_version()`; a mismatch refuses to load. On 408,640 blocks of New
  Vegas character textures and noise, 99.64% are byte-identical to numpy's.
  The rest differ by float summation order, and the total squared error is
  the same (0.00002% lower), each texture within ±0.4%. 1.24 s → 0.16 s.
  The code record changed, so every face and terrain LOD texture is made
  once more.

Measured against texconv on vanilla actor textures box-filtered to half
size (so their old blocks don't line up), PSNR to the source, full mips:

| Texture | Format | texconv | ours | texconv time | our time |
|---|---|---|---|---|---|
| basefemalehead_d, 512² | BC1 | 41.75 dB | 44.09 dB | 0.03 s | 0.07 s |
| basemalehead_d, 512² | BC3 | 40.82 dB | 42.69 dB | 0.03 s | 0.07 s |
| basefemalehead_s, 256² | BC5 | 49.47 dB | 51.20 dB | 0.02 s | 0.01 s |
| basemalebody_d, 1024² | BC1 | 40.46 dB | 42.56 dB | 0.05 s | 0.25 s |

Ours is about 2 dB closer on every format, but about five times slower for
BC1 (texconv is native and multithreaded). That costs roughly 0.2 s of CPU
per face, inside the faces pool.

#### <a id="stage-times"></a>Step times in the log (2026-11-14)

The 2026-11-14 chain's faces stage took 2,157 s, and its log said only
what each step did, not how long. `facegen.steps` now charges each step
to a `stage_timer` stage, and the stage ends with the build's usual
`stage <name>: <s>s` lines and peak memory: `faces restore`, `faces draw`
(until 2026-12-29 `faces heads`, `faces fitted list`, `faces refit`,
`faces heads refitted`, `faces skin` and `faces override heads`,
[one pool](#one-pool)), `faces overrides`, `faces pack` (inside it
`faces pack textures`, `faces pack main`, `faces drop loose`).
`F3NV_PROFILE_STAGES` profiles any of them, as in a build.

That run's heads wrote all 2,382 faces with none from the work cache
([own-cache](#own-cache)). The cache holds a full set from every build
since 2026-11-12 (51,630 entries), and every entry since 2026-11-13 13h is
still current by its code record. So the misses come from the key or the
read check: each NPC's whole `NPC_` record, and every record a face read,
as the base build wrote them. Not yet confirmed which, so the heads step
now says why each face missed (`face_steps.miss_reason`), one line per
cause under the plugin's faces line: `no entry` (its key: the NPC
record, masters or, for a skin, the head files), `code changed` with the
function, `read <SIG> record changed` (the first record it read that differs)
or `read file changed` with the file.

Why the stage cannot simply be skipped when no face input changed: a base
rebuild writes the plugin without the refit's slider patches and the
skin's tone patches (`whole_faces.run` patches the plugin),
and its archives without the FaceGen
([faces-stamp](#faces-stamp)). Every rebuild must apply those again and
pack the faces again, so the gain has to come from each step reusing its
own work.

Planned once the step times and miss reasons are in. Items 2 and 3 are
built ([skin cache](#skin-cache), [one pool](#one-pool)); item 1 is not:

1. **FaceGen in its own plugin's archives.** An empty `F3NV - Faces.esl`
   with its own `- Main.ba2` and `- Textures.ba2`: the game finds a face
   by its NPC's origin plugin and FormID, whatever archive holds it, and
   loads only plugin-named archives ([main-archive](fo4_pipeline.md#main-archive)).
   A base rebuild then leaves the faces packed; they repack only when a
   face changes.
2. **Refit and skin results kept per NPC**, applied to each new base
   build in seconds. The patches stay in the main plugin: an override
   plugin would copy whole `NPC_` records, go stale on every other NPC
   change, and lose to a mod's later override.
3. **The heads' cache key**, fixed by what the miss reasons show.

#### <a id="one-pool"></a>One pool, each face finished in one go (2026-12-29, issue 747)

A rebuild that changed no face still spent minutes on them: 147 s for the
Unofficial Fallout 3 Patch, 194 s for New Vegas. Every head and skin came from
the work cache. The time went elsewhere:

- **Four worker pools per plugin** (heads, refit, heads again, skin), and four
  more for each master whose faces it overrides: the patch has six masters, so
  `faces override heads` alone took 110 s. Each pool's workers read the
  profile's records and archive lists again, about 3 s.
- **The refit was not kept** (New Vegas 45 s, Fallout 3 20 s).
- **A face was keyed by its whole `NPC_` record,** so a changed script, package
  or faction drew it again.

Now one pool per plugin takes each face, its own NPCs' and the overridden ones,
from its record to its finished files (`spike/whole_faces.py`): the head, the
refit, the second head on the refitted record held in memory, and the skin. The
plugin is patched once, at the end, with every slider and tone.

The finished face is one work-cache entry (site `whole_face`): its files, its
sliders and its skin tone. The key leaves out the record fields no face is drawn
from (`NOT_FACE`). The entry lists everything its steps read, and the code they
ran, like the [head's](#own-cache) and [skin's](#skin-cache) entries. Those two stay below
it: they serve a face whose own entry is stale, so the first build with this code
fills the new entries from them and draws nothing.

A head that fails is listed and its face left out, as before. A refit or skin
that fails stops the stage.

**Proof,** old and new code each on its own scratch copy of the built mod: the
plugin and both archives are byte-identical.

| Plugin | Faces | Before | First run | All kept |
|---|---|---|---|---|
| Unofficial Fallout 3 Patch | 227 of its own, 306 overridden | 178.5 s | 36.7 s | 30.0 s |
| Old World Blues | 69 | 31.2 s | 15.7 s | |
| New Vegas | 2,440 | 129.6 s | 127.8 s | |

The New Vegas copy was drawn from a warm cache with nothing to override: its drawing fell from 83 s to
60.6 s, and packing the textures (61 s) hid it. The real round before took 152 s to draw them.

What is left is mostly packing the archives, the workers' start and checking the
code each entry ran (3 s in each worker). The entries take about 2 MB a face,
so about 4 GB for New Vegas.

#### <a id="skin-cache"></a>The skin step kept per NPC (2026-11-21)

The 2026-11-14 and 11-15 chain runs took 1,208 and 1,235 s for the faces
stage, of which the skin step took 1,021 and 1,056 s (85%). Their heads
came almost all from the work cache (2,380 and 2,381 of 2,382), but the
skin redrew every face. `facegen_skin_cache.skin_face` now keeps each
NPC's skin in the work cache (site `face_skin`):

- **Key:** the NPC record, its plugin's masters, texconv, the skin tone
  templates, and the bytes of the FaceGeom NIF and face textures the heads
  step left. The skin reads those and rewrites them in place.
- **Checked on use:** the profile's records and files it read
  (`Sources.seen`, as the heads cache), and the export's files: head
  meshes, `.egt`, race skins, brow and hair textures, found by record.
  `pipeline.file_access` records them through Python's `open` audit event.
  Reads accumulate per process, so an entry also lists what earlier faces
  in its worker read into a memo. The temp folder (texconv's hand-offs),
  code, and every folder `Sources` reads (the profile's mod folders and the
  game's Data, which `Sources.seen` already covers) are left out. Hashing
  those too ran a DLC's or mod's faces out of memory: each worker read its
  master's multi-gigabyte archives whole (Better Brotherhood, 2026-11-21).
- **Kept:** every file the skin wrote under the mod folder (face `_d`, own
  face sets' `_s`, the rear head texture, the FaceGeom NIF) and the skin
  tone the plugin patch takes.

#### <a id="skin-misses"></a>Skins drawn again for nothing (2026-12-23, issue 244)

FalloutNV.esm's faces stage took 1,154 s instead of 116 s: none of its 2,289
skins came from the cache, against 2,260 the day before. Every skin drawn
again that day (sampled one in five) had one of two causes, and every kept
one had neither:

- **`sources.json`** (FalloutNV.esm and the mods, about 1,200 s of skins).
  The export's source registry was among the files each entry listed, so
  adding a mod to it made every skin stale. The Fallout 3 plugins and most
  DLC were converted from the work folder's export, whose registry had not
  changed. An entry no longer lists or checks it: the files a face found
  through it are listed themselves. Entries that list it stay usable.
- **`convert_static.spec_image`** (Point Lookout, The Pitt, Honest Hearts,
  Old World Blues, part of Dead Money; about 220 s). The reflections work
  changed it, and a face with its own face set runs it (`fnv_shine`). An
  entry also lists the code its worker's earlier faces ran, so faces that
  never ran it were marked too: The Pitt has 38 faces with a face set and
  redrew 173 of 212. Those faces now go last in each worker.

With the registry left out, none of 1,186 sampled entries is stale.

**The builds' own cache files (2026-12-27, issue 376).** Identities kept on
disk ([identity memo](fo4_build_speed.md#identity-memo), 2026-12-24) brought
the same fault back: recording an entry's code reads `code_identity.json`,
which every build rewrites, and 244 of 250 sampled entries listed it. The
second New Vegas build kept none of its 2,045 skins.
`face_steps.read_inputs` now leaves out every file in the build's cache
folder except the calibrated bases (`calibration.base_paths`), which a skin is
drawn from. Entries that list the file stay usable.

#### <a id="worker-memory"></a>Face workers' memory (2026-11-24)

On the laptop (Ryzen 7 6800HS, 16 threads, 16 GB) the app's FalloutNV.esm
faces stage took 3,060 s: heads 840 s for 746 faces, skin 1,907 s for 679,
nothing from the work cache. Its pool had 3 workers. A face worker was
budgeted 2 GB (`facegen_skin.WORKER_BYTES`, from the 1.84 GB measured above).

Where a worker's memory went (private bytes, this desktop, 24 threads):

- **1,029 MB just importing the face code.** numpy's and scipy's OpenBLAS
  each reserve buffers per CPU thread
  ([BLAS threads](../commentary/performance.md#blas-threads-commit)).
  `configure_multiprocessing()` sets one BLAS thread for the build's
  workers, but the faces stage is its own process (`-m
  fo4_import.spike.facegen`) and never called it, so it ran with one only
  when its parent (`build_plan`) had set it; the app's launch did not. With
  one thread: 65 MB. Outputs are byte-identical (6 faces skinned both ways,
  168 files).
- **530 MB of archive index** (`Sources`): every BA2 entry of the game and
  the profile's mods, 1.1 million, 667k of them `sound\`. A face reads only
  `meshes`, `textures` and `materials` (`facegeom.FACE_FOLDERS`), so the
  index keeps only those: 605 → 323 MB after the worker starts.
Each pooled step on 39 FO3 faces, 6 workers, every worker on an empty work
cache, largest worker's private bytes:

| Step | Before | After | Time before → after |
|---|---|---|---|
| heads | 1,935 MB | 660 MB | 12.6 → 12.0 s |
| refit | 1,935 MB | 688 MB | 6.5 → 5.8 s |
| skin | 2,386 MB | 1,155 MB | 26.0 → 25.0 s |

All six skin workers together: 13,973 → 6,516 MB. Skin sets the size, so
`WORKER_BYTES` is 1.25 GB, about the headroom the old 2 GB had over its
1.84 GB: the laptop's pool goes from 3 workers to about 5 at the same
memory budget.

**Less per worker (2026-11-25).** The laptop's fresh FalloutNV.esm build
(2,254 fitted faces) spent 2,328 s in skin and 1,127 s in heads, its skin
pool 6.59 GB across 5 workers. On this desktop with the `Play` profile (46
mod folders), a worker's start (`facegen_skin._start`) committed 1.56 GB for
`Sources` alone:

- **Archive index, about 870 MB:** 601,946 paths under `FACE_FOLDERS`, of
  them 247,270 `meshes\animtextdata` and 124,871 `meshes\precombined`. The
  heads and skins of Dead Money's 19 fitted NPCs read 237 paths, all under
  `meshes`, `textures` and `materials\actors\character` but 5 material
  templates and the plugin's own textures. `facegeom.NOT_FACE_FOLDERS` now
  leaves out the engine's animation info, precombines and terrain LOD,
  which no record a face reads names (`ba2.Archive`'s `skipped`).
- **Records, about 530 MB:** every NPC, RACE, HDPT, TXST, CLFM, ARMO and
  ARMA of the load order (15,381; 9,932 NPCs), each split into subrecord
  copies. The same faces looked records up 1,022 times, NPCs 54 of them. `facegeom.Rec` now keeps the
  record's body and splits it the first time `subs` is asked for.

`Sources` now adds 0.53 GB. One worker running every Dead Money head on the
committed code: 1.64 GB after its start, 1.99 GB peak; now 0.60 and 0.95 GB.
Run alone in one process, every head and then every skin peaks at 1.67 GB.
That is a worst case, so `WORKER_BYTES` is unchanged until a pool's
measured worker peak can set it.

The faces stage on a scratch copy of Dead Money, the committed code against
the new code with the numpy BC1 encoder, writes a byte-identical plugin and
both archives. Per face in one process (Dead Money, desktop), with the
native BC1 as well: a head 2.39 → 1.57 s, a skin 2.13 → 1.57 s.

Measure skin memory on fresh heads (the head's files written first), never
on FaceGeoms taken out of a built archive. The skin step rewrites the NIF
with its rear head's UVs moved into the cut (`npc_skin.rear_head`), so
skinning a skinned head cuts nearly the whole 2048² race skin instead of
its ~400-texel island and adds about 900 MB a face that a build never
spends.

#### <a id="addon-faces"></a>Faces for the DLC and mods (2026-11-21)

The chain ran the faces stage for `FalloutNV.esm` only, so every DLC, pack
and mod NPC had no FaceGen and the game drew it from the record. The stage
itself works on a plugin with masters: on a scratch copy of Dead Money it
wrote 63 heads (46 NPCs not exported, as the CK), refit and skinned 19,
and failed none, in 81 s.

- **Which plugins:** `build_plan.faces_due` runs the stage for a built
  plugin whose faces never ran when it has a fitted NPC (`facegen.fitted`:
  an `NPC_` with sculpt regions), with arguments from its build stamp's
  `--export`. As before, it runs again after a rebuild (`faces_stale`).
  When a master's faces ran after its own, only its overrides step runs
  again, since it takes their patches (below,
  [faces-as-built](#faces-as-built)).
- **Profile:** the stage reads records and files through an MO2 profile,
  so the plugin's masters must be enabled in it. `F3NV_MO2_PROFILE` names
  the profile; otherwise MO2's selected one is used. The CK fallback runs
  in the same profile (`ModOrganizer.exe -p`).
- **Overridden NPCs:** the stage patches sliders and skin tone (FMRS,
  MSDV, QNAM, TEND) only into the records of the plugin that adds an NPC,
  and FO4 draws an override with that plugin's FaceGen. Before this, an
  add-on's override kept its unpatched values, so its tone missed its
  FaceGen: measured on the built plugins, YUP's 267 `NPC_` overrides had
  191 with face fields unlike FalloutNV's (118 QNAM and TEND), Goodies 12
  of 40, NVBII 3 of 3, Dead Money 2 of 2. `facegen_inherit` (the stage's
  last step before packing) copies the adding plugin's patched values into
  every converted face (`FMRI`) the plugin overrides, so it matches the
  FaceGen drawn. On scratch copies all of YUP's 209 and Goodies' 21 fitted
  overrides then equal their master's. FO4 FormIDs are hashed, so the FNV
  records pair by EditorID.
- <a id="override-faces"></a>**Overrides that change a face** (2026-11-22):
  their authored FNV face (`face_fits.FIT_FIELDS`, sex, head parts)
  differs from the adding plugin's. The add-on builds log 27, all of
  FalloutNV.esm NPCs (YUP 23: 21 hair length, 2 eyes). Fallout 4 looks
  for an NPC's FaceGen under its adding plugin's folder name
  (`FaceGeom\FalloutNV.esm\<id>.nif`) in whatever folder or archive wins,
  so the overriding mod ships its own copy there
  (`whole_faces.orders`). They are drawn in the same pool and the same way as
  the plugin's own NPCs, from the override's record ([one pool](#one-pool)).
  The refit and skin tone are patched into the
  override, which keeps its own values (`facegen_inherit.inherit` skips
  one with FaceGen of its own). The files pack into the mod's archives,
  which load after the master's. There is no CK fallback, since the CK
  exports only a plugin's own NPCs. A face that fails loses its files and
  takes its master's FaceGen and values, as before. An override the FNV
  plugin does not hold (Dead Money's two) was made by the converter from
  the master's record, so its face is the master's.

**Skin cache, measured** on the scratch Dead Money (19 skinned faces), each
run from the unpatched built plugin: the plugin and all 63 FaceGen files
were byte-identical with the cache empty and full. The skin step took
29.1 s empty and 19.4 s full. What remains is the workers' start (each
builds the profile's `Sources`), a fixed cost that the 2,382-face base
game spreads thin.

### <a id="ck-face-shader"></a>The CK's face bake, read from its shader (2026-11-12)

The two rules the sections above left out (the lips and the island) and
the odd ones they measured (√alpha twice, toneless NPCs) all come from
one GPU pixel shader and the CPU code that fills its constants. Both were
read, not fitted. `face_tint` now follows them.

**Where:** `Fallout 4 - Shaders.ba2` → `shadersfx\shaders011.fxp`, DXBC
blob 3582 (`ps_5_0`). `fxc.exe /dumpbin` from the Windows 10 SDK
disassembles it. One pass draws all three textures: o0 is `_d`, o1 the
`_msn` red and green, o2 the `_s` red and green.

- **Inputs:** t0 a texture array of masks, t1 the layers' diffuse, t2
  their normal maps, t3 their specular maps, t4 a plain 2D gradient. The
  constant buffer `CB12[320]` holds up to 128 layers: [0..31] flag words,
  [32..159] colours, [160..191] strengths, [192..319] array slices.
- **Flag bits per layer:**

  | Bit | Meaning |
  |---|---|
  | 1 | mask from t0's red |
  | 2 | texture set: colour from t1, mask from t1's alpha |
  | 4, 8 | also draw its normal (t2) and specular (t3) |
  | 16 | a constant colour (palette) |
  | 32 | brows: colour from the t4 gradient at (green^(1/2.2), the hair colour's row) |
  | 64 | write alpha |
  | 128 / 256 / 512 / 1024 / 2048 | Default / Multiply / Overlay / Soft Light / Hard Light |

- **Math:** every texture is decoded sRGB → linear by the GPU, and all
  blending is in linear light. A layer's weight is
  **mask^(1/2.2) × strength**, and `out = lerp(out, blend(out, colour),
  weight)`. The output is `out^(1/2.2)`. The maps lerp their raw red and
  green by the same weight.
- **Blends:** Overlay is keyed on the base (< 0.5), Hard Light on the
  layer. Soft Light raises both to 1/2.2, applies Photoshop's formula
  (with the square root), and raises the result back to 2.2.
- **Sampling:** textures are read with `ld`, the nearest texel at
  floor(uv × size), mip 0. No filtering.

That one weight rule explains three earlier measurements. A 0.5 mask
weighs 0.73, not 0.5, which is the island's curve
([above](#face-d-decode): w = 0.28 at a mask of 0.025 is 0.025^(1/2.2) = 0.19
mixed in linear light). Splochy's "√alpha twice" was alpha^(1/2.2) in
linear light. The maps' √alpha was the same alpha^(1/2.2).

### <a id="ck-layer-list"></a>Which layers the CK bakes

Read from `CreationKit.exe` (Steam). RVAs:

- **`0xabe160`** exports an NPC's face. It copies the NPC's own layers
  (TETI/TEND), then merges the race's defaults (`0xa9b540`, `0x41c760`).
- **`0x421070`** adds a default layer, built by `0x41d030`, for every race
  option the NPC doesn't list. Brow options (slot 23) are skipped when the
  NPC has a brow layer above 0.
- **`0x41d030`** picks the entry kind by TETI slot: below 7 a mask, 7–20
  a palette, 21 and up a texture set.
  - A palette's default is its **default entry**: TTED's float bits read
    as an integer index into TTEC. The layer's value is that entry's
    alpha. HumanRace's female LipColor1 has TTED bits 7, so entry 7 at
    0.30. With no TTED it is entry 0.
  - A texture set's default is TTED as a float.
  - A mask's default is 0.
- **`0x41cb30`** sorts the list by the option's position in the race. The
  data fits only the **reverse** of race order: race options drawn last to
  first. Record order and slot order both fit worse.
- **`0xed6890`** fills the constants. A palette layer whose template
  matches a TTEC entry takes that entry's colour and blend. Otherwise the
  layer's own colour is used, and the blend comes from slot 12 → Soft
  Light or a lookup (`0x18bc9`, not read). The brow slot gets bit 32.
  `0xed80f0` uploads them.

That is the lip answer. Every HumanRace NPC who doesn't list a lip option
gets it anyway, at the default entry:

- Male LipColor1Male (option 1558, slot 13) uses entry 0, alpha 0.52,
  Soft Light.
- Female option 1718, a second lip option, also uses entry 0, alpha 0.52.
- Female LipColor1 (option 1320) uses entry 7, alpha 0.30.

The "entry 2 fits best" measurement was entry 0 seen through the wrong
weight curve.

### <a id="face-d-revisit"></a>What we had wrong, and the CK's own quirks

Resolved 2026-11-12 (pinned earlier the same day as "to revisit").

**What the port had wrong.** Each is now replaced by the read rule:

- It blended in sRGB, not in linear light.
- It weighted by value × alpha, or √alpha twice, not mask^(1/2.2) ×
  value.
- It added only TTED > 0 defaults, so it missed every palette default:
  lips, and on some races more.
- Its "toneless NPC gets the first template" rule was the palette default
  rule seen once.
- It drew the tone unmasked; the tone's mask goes through ^(1/2.2) like
  any other.
- It drew layers in NPC record order instead of reverse race order.
- It keyed Overlay on `<=` (the shader uses `<`), drew Soft Light in
  sRGB, and resized masks bilinearly where the shader reads the nearest
  texel.

**The CK's quirks, which `face_tint` copies:**

- **Hidden lips.** No NPC chose them, the race's presets disagree on lip
  colour, and the race menu shows nothing. A converter or an editor that
  reads only an NPC's TETI list can't predict the CK's face.
- **TTED means two things.** It is a float strength for a texture set and
  an integer entry index, stored in a float field, for a palette. xEdit
  shows a palette's TTED 7 as a tiny denormal float.
- **The skin tone's blend.** HumanChildRace's tone entries 1216–1224 store
  blend 0 (Default) in TTEC, yet the CK's child faces are Soft Light. The
  tone is Soft Light whatever its entry says. Either the data or the CK is
  inconsistent here; we follow the CK's output.
- **Nearest-texel masks.** A 512 mask on a 2048 face gives 4×4 blocks at
  mask edges.

**Not ported** ([brows](#ck-brows) are, since):

- Mask-kind options (slots below 7); FalloutNV.esm sets none.
- The `0x18bc9` blend lookup for an own colour with no matching template.

`sRSMLipColor` in the CK is only the race menu's label.

**Measured** on 26 NPCs at 512 (mean / 99th percentile, out of 255): the
old port 2.59 / 14.8; the new rules 0.94–1.51 per NPC, 99th percentile
mostly 3–5. The lips went from about 13 to 1.4–3.2, and the island from
8–28 to about 1.0. The child 6EEA50, the one outlier before the tone was
forced to Soft Light, is 1.51.

**Whole set:** `facegen_census --textures`, all 2,382 CK faces at 256, no
errors. The earlier port's numbers are in brackets.

| Texture | Mean | Median | p90 | Worst | NPCs above 4 | Median 99th pct |
|---|---|---|---|---|---|---|
| `_d` | 1.59 (2.53) | 1.41 (2.55) | 3.00 (3.03) | 3.69 (5.71) | 0 (6) | 6.1 (13) |
| `_msn` | 0.31 (0.55) | 0.29 (0.33) | 0.51 (1.66) | 0.56 (2.64) | 0 (0) | 1.3 |
| `_s` | 0.48 (0.87) | 0.39 (0.46) | 0.89 (2.47) | 1.12 (4.86) | 0 (110) | 2.1 |

The census draws ours at 256 and shrinks the CK's 2048 with PIL's
bilinear filter. `face_tint.image` reads a texture texel by texel (as the
shader does) when the face is at least the texture's size, and shrinks it
with the same bilinear filter when the face is smaller. With nearest-texel
reads at 256 the maps alias (`_msn` 4.3, `_s` 3.2); with a box filter the
two sides disagree by about 0.7. At the stage's own sizes (1024, 512) most
masks are read texel by texel.

The worst `_d` faces are now Fiends and gang members with many detail
layers, and Duke. Brows still use their own texture colour rather than
the hair gradient, which is the next thing to check there.

### <a id="ck-brows"></a>Brows from the hair colour (2026-11-12)

The CK colours brows from the hair, not from the brow texture.

- **Shader** (bit 32, set for TETI slot 23): the brow texture's green,
  which the GPU reads decoded to linear, raised to 1/2.2, picks the
  column of t4. The layer's colour `.x` picks the row. Both are read with
  `ld` at floor(coordinate × size). The texel is lerped in with no blend
  operation, at the usual weight (alpha^(1/2.2) × value).
- **t4** is the race's HNAM, "Hair Color Lookup Texture" (HumanRace:
  `Actors\Character\Hair\HairColor_Lgrad_d.DDS`, 64 × 512, BC1). It
  fits only when decoded as sRGB, although its format is plain UNORM.
- **The row** (`0xed6890` at `0xed707f`): the hair colour from `0xa95450`
  (the NPC's HCLF, else a per-sex default from the race's head data,
  which we read as RACE HCLF). If that CLFM has FNAM flag 2 ("Remapping
  Index"), its CNAM read as a float is the row. Otherwise the row is
  FLT_MAX, off the texture.
- **Black brows.** An off-texture `ld` reads 0, so the CK draws brows
  black for a hair colour without a remapping index. It also draws them
  black for a race without HNAM: HumanChildRace has none, so every child
  gets black brows whatever its hair. Both match the CK's output (the
  child 6EEA50: brow region 7.8 → 0.8).

Ported as `face_tint.brow_colour`, with `Face.hair_row`. The maps are
unchanged (the brow's own `_n`/`_s` as before).

**Measured.** Brow region at 512, before → after:

| NPC | Hair | Before | After |
|---|---|---|---|
| Duke (BE740C) | PlatinumBlond, row 0.488 | 26.2 | 0.9 |
| DCBE56 | PlatinumBlond | 30.7 | 1.1 |
| 180A57 | JetBlack, row 0.613 | 4.9 | 0.8 |
| EEEDC9 | row 0.707 | 11.5 | 0.7 |
| 6EEA50 (child, no HNAM) | | 7.8 | 0.8 |

Whole set (`facegen_census --textures`, 2,382 faces at 256, no errors):
`_d` mean 1.59 → 1.55, median 1.41 → 1.38, worst 3.69 → 3.28; `_msn`
and `_s` unchanged. Brows are a small area, so the mean barely moves.

The census's remaining tail (182 faces above 3) comes from drawing
small, not from the model. Its two worst faces, C5E98E and 47E91A, score
3.28 at 256 but 1.29 when drawn at 1024 and compared at 512. Shrinking
the masks before the non-linear blends is not the same as shrinking the
CK's finished face. The stage draws at 1024 and 512.

The decode matters for the column. Raising the stored green to 1/2.2
without decoding it first gives 18.0 on Duke's brows. The plain stored
green gives 2.9; the decoded rule, 0.9.

## <a id="stored-normals"></a>A reshaped head keeps the unshaped head's normals (2026-12-24)

`facegeom.build`, `bake` and the Creation Kit all move a head part's vertices
and leave the normals it stores as the mesh had them, so light falls on the
head as if it were not reshaped. The face's normal map is tangent space
([maps](#face-maps)), so it follows the stored normals too. `face/reshape.py`'s
`relit` turns each stored normal, tangent and bitangent by the least rotation
the surface under it made. Whether the game works the normals out again itself
is not known. Only [the wrapped heads](#wrapped-heads) use it.

**How much shape the sliders hold.** Counted vertex by vertex, over 28 people,
the shipped sliders hold a median 6% of the shape `bake` makes (3% over the
front of the face, over [30 people](fo4_face_viewer.md#results)). Sliders
fitted to the vertices themselves would hold 48% within the ±0.6 bound and
52% within ±1.0, so no slider fit gets the rest.

## <a id="wrapped-heads"></a>Heads wrapped onto FNV's (2026-12-25, not yet played)

`face/wrap.py` puts Fallout 4's own head mesh in the shape of a person's FNV
head, vertex by vertex, so no slider limits it. The mesh, its skinning, its
vertex order and its expression files stay Fallout 4's. Off unless asked:

```
py -3.14 -m fo4_import.spike.facegen --reshape Benny,Veronica ... FalloutNV.esm
```

`--reshape` takes FNV EditorIDs, or `all`; the faces stamp keeps it. Only the
FaceGeom NIF and the face textures change: no record and no FormID does, and
the sliders stay in the record, so a face the game builds itself looks as today.

**How.**

1. **Lay the face on FNV's average head, once per sex.** The mesh is pulled
   to the nearest FNV surface facing the same way and holds together less and
   less stiffly, so a brow lands on the brow. Points back to back (closed
   lips, a cheek and its lining) are tied, or men's lips part.
2. **Move it to the person's head.** Each vertex keeps its spot on FNV's
   surface and goes where the person's own FaceGen has that spot.
3. **Keep the skull.** The shape fades out 4 to 6.5 units behind the eyes and
   3 to 6 above them, and at the body seam, so hats, hair, ears and necks
   still fit. The skull moves at most 0.16 units.
4. **Carry the rest.** Hair, brows, beard, lashes and mouth go with the face
   nearest them. Eyeballs move whole and the lids keep their distance from
   them; lids that meet in a blink still meet; teeth and gums go 0.3 deeper,
   or a woman's mouth lining comes through her cheeks on a smile.
5. **Turn the stored normals with the shape** ([above](#stored-normals)). The
   textures are drawn with the mesh on FNV's average head, where FNV's
   texture lines up with it.

**Against the old bake.** `bake`'s C2F kept Fallout 4's own forehead and added
only the person's difference from FNV's average above the eyes. That, more
than how few vertices the forehead has, is why it lost FNV's brow.

**Measured** in the [face viewer](fo4_face_viewer.md), in head units off FNV's
surface over the front of the face:

| Person | Today | Reshaped |
|---|---|---|
| Benny | 0.210 | 0.081 |
| Doc Mitchell | 0.144 | 0.068 |
| Sunny Smiles | 0.152 | 0.066 |
| Veronica | 0.164 | 0.071 |
| Regulator (FO3) | 0.190 | 0.078 |
| Daniel Littlehorn (FO3, old) | 0.204 | 0.084 |
| Caucasian female preset (FO3) | 0.140 | 0.063 |
| Dead Horse stalker (Honest Hearts) | 0.142 | 0.067 |
| Joshua Graham (Honest Hearts) | 0.135 | 0.070 |

With Fallout 4's own expressions added to the vertices of nine such heads, a
blink leaves at most 81 of about 3,000 eye pixels showing from the front
(Sunny; 0 to 22 on the other eight, 33 from the side on Daniel),
and a woman's smile shows 2 to 22 pixels of mouth lining from the side, where
the unshaped head shows 136. A sneer shows 87 on the Regulator and none on
the rest.

**Not known.**

- Nothing has been seen in the game, talking least of all: the jaw opens by
  bones, which the pictures above don't show.
- Whether the game works a head's normals out again by itself.
- People with their own face set (tribal paint and the like) keep a texture
  laid out for Fallout 4's unmoved face, so paint may sit slightly off.
- Children, ghouls and people whose looks come from a leveled list are fitted
  no face, so they get no shape either.

## <a id="today"></a>How faces work today

- The converted NPC record holds FO4 slider values: sculpt regions
  (FMRI/FMRS) for shape, tint layers and a skin tone for colour
  ([sculpt](fo4_spikes.md#spike-2-sculpt), [tints](fo4_spikes.md#spike-2-tints)).
- The faces stage writes what the game draws, with our own FaceGen
  ([own stage](#own-stage)); until 2026-11-24 the CK's `-ExportFaceGenData`
  run through MO2 did, and later only for NPCs ours failed on
  ([facegen](fo4_spikes.md#spike-2-facegen)):
  - `Meshes\Actors\Character\FaceGenData\FaceGeom\<plugin>\<id>.nif`: every
    head part as a skinned BSSubIndexTriShape in one head-local frame;
  - `Textures\Actors\Character\FaceCustomization\<plugin>\<id>_d.dds`,
    `_msn.dds` and `_s.dds`, re-encoded at vanilla's sizes (`_d` and
    `_msn` BC1 1024, `_s` BC5 512;
    [sizes](fo4_pipeline.md#audit-fixes)).
- The sliders reach about 70% of an FNV face's shape (Doc: 56% → 69% → 70%
  with the CK in the loop) and about 11% of its colour variation. The rest
  is shape and colour FO4's systems cannot make, which is why converted
  faces read rounder and more generic than FNV's (Sgt Kilborn, 2026-11-09).
- Hair and beards are FNV's own ([own hair](#own-hair)). FO4's nearest style
  ([hair styles](fo4_spikes.md#hair-styles)) is the fallback for a missing
  mesh or texture.
- The stage reads the MO2 profile's mod order (`F3NV_MO2_PROFILE` picks
  another profile) and runs on any OS. An NPC it fails on is listed and has
  no FaceGen; the stage still finishes.
- <a id="ck-exit-hang"></a>**When the CK ran (until 2026-11-24).** It cost
  about 2 s per NPC on a small plugin but 5.7 s per face on FalloutNV.esm
  (2,382 faces in 3.8 hours on 2026-11-12), and could hang on exit after a
  big export: that run wrote its last face at 05:27 and stayed up, after an
  access violation in `CreationKit.exe+38A466`, until closed by hand at
  07:21. `creation_kit.run` then closed a CK quiet for `CK_QUIET` (15 min)
  or with no first file after `CK_FIRST` (30 min), and `facegen.complete`
  failed a stage whose export stopped early. All of it went with the CK run.
- <a id="mod-chain"></a>**A mod built on another mod (2026-12-28).** BLTC names
  Fallout3.esm and the Unofficial Fallout 3 Patch as masters, and the Patch
  names the five DLC. The build's check for old faces (`facegen.outdated`)
  looked for them only in the folders of BLTC's own masters, so the second
  build, the first with faces to check, stopped with `master anchorage.esm
  not in ...`. `facegen_skin.mod_chain` now follows each master's build stamp
  (`--plugin-dirs`) to its own masters, however deep. The build's inputs
  record leaves those reads out: the faces stage draws every face again after
  each build, so a DLC rebuild must not make the mod stale.
- <a id="faces-stamp"></a>**Faces belong to one build of the plugin
  (2026-11-13).** A rebuild writes the plugin without the faces stage's
  slider patches, FaceGen or archives, and before this a base rebuild inside
  `build_plan --run` silently reset them. The stage now writes
  `<plugin>.faces.json` beside the build stamp: `running` at its start,
  `finished` at its end, with the build it ran on (the build stamp's start
  and end times), its arguments and its stages' seconds and peaks (the last
  whole run's, through a stopped or overrides-only one).
  `facegen.faces_stale` says the faces
  must run again when the stamp is not finished or names another build.
  `build_plan --run` runs a stale plugin's faces again with the recorded
  arguments before planning and right after each rebuild, and
  `tools/release/fo4_chain.py` does the same for its faces step.
- <a id="faces-as-built"></a>**Every run starts from the plugin as built
  (2026-11-21).** The refit, skin and overrides steps patch the plugin in
  place, and a rerun on the same build used to read those patches back.
  That had two effects:
  - **Cache misses:** the heads and skin caches key on the NPC record, so
    they missed. The rerun of 20 New Vegas add-ons, none of them rebuilt,
    took about 53 minutes: Goodies drew 43 of 54 heads again and took
    none of its 43 skins from the cache.
  - **Double refit:** the refit started from its own last answer.

  The stage's first act (`facegen.as_built`, before the `running` stamp)
  now copies a freshly built plugin to `<plugin>.built` beside the faces
  stamp, with `<plugin>.built.txt` naming that build. A later run on the
  same build copies it back first. A plugin that some faces run already
  patched before this existed has no copy, and the stage says so. Its next
  rebuild makes one.
- **A master's faces running later reruns only the overrides step.** That
  step is the only one reading the master's faces. `build_plan.faces_due`
  passes `--overrides-only`, which runs `facegen_inherit` on the plugin as
  the last run left it, and skips the restore, heads, skin and packing. The
  stamp keeps the full arguments, so a later stale run is a full run.

## <a id="benefits"></a>What it would give

- **Full face shape**, 100% of FNV's by construction (the October bake, C1,
  showed this on Doc).
- **FNV's face colour and detail** as FNV draws it, not a tint-layer
  approximation.
- **FNV's own hairstyles and beards**, including mods' hairs; no
  nearest-match guessing.
- **No Creation Kit for faces:** no CK stage, no MO2 run, no CK crashes or
  timeouts. Works on a machine without the CK, which the
  [cross-platform app](fo4_gui.md) needs.
- **Repeatable and cacheable builds:** our own code, keyed like the other
  caches.

## <a id="not-included"></a>Not included

- **A per-NPC body shape or weight.** FNV has none: one body per race and
  sex, no weight slider, so there is nothing authored for FO4's `MWGT` to
  carry. Body weight and body presets stay in the
  [CBBE and BodySlide](fo4_bodies_cbbe.md#body-weight) plan. A race's own
  body *assets* are a different matter: [race bodies](#race-bodies).
- **Ghouls, super mutants, children** at first: they keep their current
  route until the human heads work.
- **The face-fit batch** (FNV's baked face textures as the colour source,
  the faster tint fit, unique fit answers). That comes first and stays:
  the record's slider values are the fallback the game uses whenever it
  rebuilds a face itself.

## <a id="phases"></a>Phases

### <a id="phase-1"></a>Phase 1: one head written by us, CK head beside it

Rebuild one CK-exported FaceGeom NIF ourselves, from the same inputs, and
compare.

- Read a CK export of a few NPCs (Doc, Kilborn, a female NPC) and list
  everything in it: the head parts and their extra parts, skin partitions
  and bone list, vertex format, segment data, shader and material paths,
  and the texture paths naming the plugin.
- Write the same file from the race's head part meshes and the NPC's head
  parts, with no shape change. Done when ours matches the CK's byte for byte
  apart from what the CK computes per NPC, and each difference is
  explained.
- Our FO4 NIF writer already rebuilds vanilla meshes byte for byte
  ([nif](fo4_spikes.md#spike-2-nif)), so most of the risk is assembling the
  parts the way the CK does, not the format.

### <a id="phase-2"></a>Phase 2: FNV's shape

- Move the head onto FNV's shape with the October bake
  (`fo4_import/face/bake.py`): FNV's mean head aligned to FO4's, each FO4
  vertex moved by FNV's displacement at its nearest point, the move faded to
  zero within 3 units of the body seam.
- Move every other head part by the same displacement field: eyes, mouth
  and teeth, brows, and FO4's hair and beard, so nothing floats or clips.
- Check facial expressions and lip sync in game. FO4 drives them through
  face bones and per-vertex morphs, which apply as offsets and should
  survive a changed rest shape, but this is unproven.
- Measure: shape captured against FNV's head (expect about 100%, as C1),
  and the seam distance at the neck (expect 0).

### <a id="phase-3"></a>Phase 3: FNV's face textures

- Write `_d` from FNV's own face colour: the race texture with the NPC's
  baked FNV face texture (`textures\characters\facemods\<plugin>\<id>_0.dds`,
  3,049 in FalloutNV.esm) laid onto FO4's UVs through the head alignment
  (`fo4_import/face/texture.py` already maps FNV colour onto FO4 texels).
- The hairline: the October tests showed a step where FNV's colour meets
  FO4's own skin parts (the rear head, the hairline strip). Owning every
  part of the head lets the blend run across them; the overall colour stays
  in the skin tone, which the game applies to face, hairline and body
  alike.
- `_msn` and `_s` from the face set (`TX01`, `TX07`): the CK's `_msn` is
  the face set's tangent-space normal plus tint detail, not a model-space
  map, so a new shape needs no new one
  ([built](#phase-1-our-own-facegeom)).
- Guard against the "dark face" problem: FO4 draws a face dark when its
  FaceGen textures and record disagree. Each NPC's files and record are
  written by the same build, and a check lists any NPC whose FaceGeom NIF
  or textures are missing or older than its record.

### <a id="phase-4"></a>Phase 4: FNV's hair and beards

Built, not played: [own hair](#own-hair). The plan as written:

How the games differ:

| | FNV | FO4 |
|---|---|---|
| Record | `HAIR` (67 in FalloutNV.esm): a mesh and a texture; beards and brows are head-part meshes | `HDPT` head part with extra parts (hairline, rear), a valid-race list and a material |
| Follows the face | FaceGen morphs (`.egm`, 164 under `meshes\characters\hair`; `.tri` for 21) | Skinned to the head's bones, `.tri` morphs for the face sliders, baked into the FaceGeom NIF |
| Colour | Hair shader: texture × 2 × the NPC's `HCLR` at full vertex green ([hair colour](fo4_spikes.md#spike-2-hair)) | Grayscale texture looked up in `haircolor_lgrad_d.dds`; the NPC names a `CLFM` hair colour |
| Material | NIF shader flags, alpha test | `.bgsm` with hair settings |

Steps:

- Convert each FNV hair and beard mesh to an FO4 head-part mesh, skinned to
  the head bones, moved from FNV's head onto FO4's with the same alignment.
- Colour: FNV's hair textures are mostly grayscale tinted by `HCLR`, which
  fits FO4's gradient. Each distinct FNV hair colour becomes its own `CLFM`
  if the gradient can carry it, else the nearest FO4 row; measured on the
  NPCs before choosing.
- One `HDPT` per hairstyle and beard, valid for the human races, with a
  `.bgsm`. The hairline extra part: FO4's closest by shape, or none where
  the phase 3 face texture already covers the hairline.
- `.tri` slider morphs only if needed. With our own heads the hair is baked
  onto the exact head, so the sliders matter only when the game rebuilds a
  face itself.
- The NPC record names the converted head part; the coverage match stays as
  the fallback for an FNV hair that fails to convert.

### <a id="phase-5"></a>Phase 5: the build and the app

- A build stage replaces the CK FaceGen stage, cached per NPC like the face
  fits (keyed on the NPC's face fields, head parts and the code).
- Stale files pruned as today (`facegen.prune`).
- The CK export stays available behind an option for comparison until the
  heads are played.
- The app drops the CK requirement for faces.

Built: our heads became the only route on 2026-11-24 (commit `b98daa56`),
with no CK option kept.

## <a id="risks"></a>Unknowns to settle first

- **When the game uses our files.** It draws the FaceGeom NIF when one
  exists. Which cases rebuild a face from the record instead (LooksMenu,
  missing files, some scripted changes) decides how much the slider fallback
  still shows.
- **Expressions and lip sync** on a reshaped head (phase 2).
- **Hair clipping** on headgear: FO4's hats hide hair through biped slots
  and head-part flags, which converted hair must set the same way.
- **The CK's per-NPC computed data** in the FaceGeom NIF (phase 1). If
  anything there can't be reproduced, a hybrid stays possible: the CK
  exports the head, and we only move its vertices and rewrite its textures,
  as the October bake did.

## <a id="checks"></a>How each phase is checked

- Byte comparison against the CK's export (phase 1).
- Measured shape and colour capture against FNV, on Doc, Kilborn and a
  sample of female, old and child NPCs.
- Side-by-side screenshots against FNV.
- A play test of each phase on the same NPCs before the next phase starts.

## <a id="order"></a>Order and size

After the face-fit batch, in the order above. Phases 1 to 3 are the large
part, about the size of a full pipeline stage. Phase 4 is about the size of
the clothing conversion. Each phase is useful on its own: phase 2 alone
fixes the generic face shapes.
