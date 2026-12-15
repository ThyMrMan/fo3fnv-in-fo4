# asset_convert/character/body_wrap.py — worn armor, skin and fitting

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/character/body_wrap.py`, `asset_convert/character/skin_retarget.py`, `asset_convert/character/skin_replacement.py`, `asset_convert/nif/inv_marker.py`, `asset_convert/character/bow_rig.py`

## <a id="biped-slot-conversion"></a>Biped slots: equipment conflicts vs body coverage

**Code:** `tes5_import/record_types/common.py` `_convert_biped_flags`

The source record's biped flags become the TES5 BOD2 first-person flags, and
the conversion adds **equipment-conflict** extras only: a helmet also claims
the Circlet slot so the two cannot be worn together (`BIPED_SLOT_EXTRA`).

**Body-coverage** extras are deliberately NOT added here — a cuirass covering
the forearms goes on the ARMA via `ARMA_BODY_COVERAGE_EXTRA` instead. Putting
coverage on the ARMO would make the ARMO occupy slots it does not equip, so it
would conflict with every other item using them. The ARMA slots decide which
body partitions are hidden; vanilla derives them the same way: IronCuirassAA
Body(32) + ForeArms(34) + Calves(38), IronBootsAA Feet(37) + Calves(38),
IronGlovesAA Hands(33) + ForeArms(34), IronHelmetAA Hair(31) + Ears(43).
Converted lower-body pieces take LowerBody(49) + Calves(38).

When two worn addons claim one slot, the higher ARMA DNAM priority draws it
(CK wiki `ArmorAddon`: naked body 0, torso 5, gloves over sleeves 10).
Skyrim.esm: 111 body-armor ARMAs at 5 and 92 skins at 0, against 51 hand
ARMAs at 10. Every converted ARMA was written at 10, so a converted cuirass
tied a vanilla gauntlet for ForeArms(34) and won it, hiding the gauntlet's
forearm; body and lower-body armor (slots 32, 49) are now written at 5, so
gloves win 34 and boots win Calves(38).

Oblivion hands claim both hands (33 and the right hand, 59) as an equip
conflict, so a glove hides both split hand files
([body slots](#body-slot-layout)).

Which table supplies the bits depends on the source game: Oblivion's 16-bit
set uses `BIPED_SLOT_MAP`, FO3/FNV's 20-bit set `FNV_BIPED_SLOT_MAP` — they
share only bits 0-2, see
[tes4_export_falloutnv.md](tes4_export_falloutnv.md#fnv-biped-slots).

## Hair variants follow the wearer
<a id="hair-variants-follow-the-wearer"></a>

**Code:** `asset_convert/character/hair_plan.py` (the plan both stages read),
`_plan_jobs` in `hair_pipeline.py`, `_resolve_hair_part` in
`tes5_import/actors/npc_face_mapper.py`, `convert_HAIR` in
`tes5_import/record_types/npc.py`

A hair variant is **(length step, gender, head family)**, and the family is the
**wearer's**, from the NPC's race (`RACE_FAMILY`). It used to come from the
hair's EditorID: a race-named hair (`ElfPonytail`, `HighElfpony`) was baked once,
fitted to its named race's head, and every wearer got that one mesh. Oblivion
and Nehrim give those hairs to other races constantly — measured 268 of 1,448
Oblivion NPCs and 621 of 1,584 Nehrim NPCs on race-named hair fitted for a
different head. Rendered on the head he actually has, Nehrim's Celebro (human,
`HighElfpony`) showed skin on **38%** of his hair's pixels against 0.24% on the
elf head it was fitted to (`tools/nif/head_fit_metrics.py --views`).

Only what is needed is baked:

- every (step, gender, family) an NPC of this plugin wears;
- each hair's base variant (step 0, base gender, home family), which keeps the
  source FormID;
- step 0 for every gender and family of the playable races whose authored RACE
  hair list (`Hair[i]`) offers the hair, so the race menu never lists a hair
  with no mesh for that head.

A hair with no .tri has no length morph, so its NPCs all wear step 0. Lengths
are quantized to **4 steps** (was 8). Measured mesh counts, before -> after:
Oblivion 721 -> 410, Nehrim 1,547 -> 603, Fallout NV 1,074 -> 61.

The **home family** (the race the EditorID names, else human) only decides
naming: its variants keep the unsuffixed file name, the unsuffixed EditorID and
the FormID key without a family tag, so a generic hair's human variants and a
race-named hair's own-race variants keep the ids they always had. Other
families add `__hu/__ev/__or/__kh/__ar` to the mesh, `Hum/Elf/Orc/Dre/Kha/Arg`
to the EditorID and `H/E/O/D/K/A` to the FormID key. Dremora wear the human
mesh under their own HDPT.

**Dependents bake only what their master lacks.** A hair first defined by a
master (or overridden here) takes the master's plan as given: an NPC wearing a
variant the master baked points at the master's HDPT, found by EditorID in the
converted master (`master_index.find_by_edid`); a variant the master never
baked is baked and emitted by the dependent itself. Before, every master-owned
hair resolved to its base mesh whatever the NPC's length or race.

Old variant files a previous build wrote but the plan no longer asks for are
deleted from the plugin's hair folder on the next hair bake.

## Each game's hair is fitted from its own head
<a id="hair-source-head"></a>

**Code:** `source_heads` in `hair_plan.py`, `register_source_pack` and
`relaxed_deltas` in `head_fit.py`, `_fit_blocks_to_head` in `hair_pipeline.py`

The shipped fit maps **Oblivion's** head (`OB_HEAD_MESH`) onto Skyrim's. Fallout
NV hair was pushed through it as if authored on that head, but Fallout's scalp
sits 0.61 inside Oblivion's on average (p10 -2.01, p90 +1.67, max 3.03 units),
so shipped `hairbase` had its front hairline sunk under the forehead (3.1% of
hair pixels showing skin) while the crown and back floated 1.2-1.5 units off.

The source head is the one the plugin's playable races author
(`MalePart[0]`/`FemalePart[0]` on Fallout, `FacePart[0]` on Oblivion), most
common first. When it is not the fit's own head, the bake builds a field from it
onto the Skyrim target (`relaxed_deltas`, the same steps the shipped field and
the beast race packs use) and fits through it exactly like a race pack; it
builds in 0.25 s, once per worker. Nehrim's Halb-Aeterna heads (`Ren_Head001/2`)
match Oblivion's within 0.07 over the scalp, so Nehrim keeps the shipped field.

The generated field npz carries an `hf_v4` marker; the loader refuses a field
without it, so a stale npz never feeds the runtime.

## One bake per distinct input, not one per output name
<a id="hair-bake-sharing"></a>

**Code:** `_plan_jobs`, `_record_variants`, `_emit_variant`, `morph_applies` in
`asset_convert/character/hair_pipeline.py`

The head fit is ~90% of a hair variant's cost: one bake of a 1.6k-vert style
solves 2,480,807 closest points, 1,214,100 of them in the triangle pass alone
(`head_fit._fit_core`, which runs its full `TRI_PASS_ITERS` budget and does not
converge early). One HAIR record expands to bucket x gender x race group, so
Fallout NV asked for 1,164 variants from 61 source meshes — 19 bakes per mesh.

A bake depends only on `(mesh, weight, gender, race, group)`, and on `weight`
only when the sibling .tri's HairMorph can actually reach the geometry. The
bake pairs morph to geometry by VERTEX COUNT, so a .tri matching no shape — or
absent — leaves every length bucket baking byte-identical output. All 61 NV
hair meshes ship no .tri, so its nine buckets collapse to one bake; Oblivion's
morphs apply on 54 of 57 meshes, so its buckets stay distinct and hair length
is never flattened. Measured: NV 1,164 variants -> 183 bakes, Nehrim 1,559 ->
1,346, Oblivion 721 -> 659.

Names after the first are COPIES of the produced pair. `convert_nif` and
`_retype_hair_shader` read only the baked BYTES — the output path never feeds
back into their result (verified: identical digests under two different output
names) — so a copy is byte-identical to re-running them. A name REPEATED in
`out_stems` is one file on disk (several records can ask for the same variant,
90 of NV's 1,164) but still counts once each, so the reported totals are the
variants the plugin asked for, not the bakes.

Jobs are ordered LONGEST FIRST and dispatched at `chunksize=1`: bake cost spans
0.6-6.6s, and in plan order a slow mesh could start with nothing left to
overlap it, which measured 2.6x off ideal across the pool.

Measured on FalloutNV, 29 workers: **251.1s -> 46.4s (5.41x)**, output
byte-identical (2,148 files, same SHA-256).

## Morrowind armor assembly
<a id="morrowind-armor-assembly"></a>

**Code:** `assemble_armor` in `asset_convert/character/morrowind_armor.py`,
fed by `tes4_export/morrowind_armor.py`.

A Morrowind wearable is several BODY meshes hung on named attach nodes of
`base_anim.nif` (OpenMW `npcanimation.cpp` `sPartList`: slot 4 Groin, 19
Right Knee, ...), where Skyrim wants one skinned mesh per ARMA. The export
lists the parts on the record (`MorrowindPart[i]`), and the mesh stage builds
the worn NIF the record names BEFORE the batch conversion, into the source
tree at 4.0.0.2, shaped like the Oblivion armor the worn path already
converts. Parts and both skeletons (`base_anim.nif`, `base_anim_female.nif`)
resolve through the plugin's tree, its masters', then the Morrowind install
(vanilla assets); a loose file in
that install beats the archive, as in the engine, and the loose replacers in
a modded install differ from the archive copies (root layout, skin skeleton
root) -- measure on what the assembler actually read.

The attach rules are OpenMW's `SceneUtil::attach`, reproduced per part:

- **Rigid part** (every boot, greave, helm and knee piece): the whole file
  hangs under the attach node; a `BoneOffset` node's translation offsets it,
  and an attach node whose name holds `Left` mirrors it in X (Morrowind ships
  ONE mesh for both sides), so the winding is reversed too. The vertices are
  then stored as `add_prn_skin` leaves an Oblivion helmet: upright offsets
  from the bone pivot (`v_world - pivot`), turned by the rotation that takes
  the bone's rest direction (pivot to first bone child) onto the Skyrim
  bone's, because Morrowind rests with the arms down where Skyrim's A-pose
  does not. The pelvis (the bone directly under `Bip01`) is never turned:
  it stands upright in both rests, but Skyrim's `NPC Spine` sits 5.24 behind
  and 3.79 above `NPC Pelvis` where Morrowind's is 7.61 straight above, so
  the pivot-to-child rule tilted every groin piece 54 degrees backwards and
  opened the pants' waist toward the camera. The turned offsets are then
  stretched along the bone (`RestSkeleton.stretch`): between pivot and
  child joint by Skyrim's segment length over Morrowind's, past the child
  joint keeping their offset from it. Morrowind's calf is 37.36 to the ankle
  against Skyrim's 27.95, so an unstretched ankle piece hung about 9 units
  below the Skyrim ankle -- boots sank below the ground, the foot left
  floating above them (thigh x1.10, upper arm x1.27, forearm x0.95).
  Leg parts (ankle, knee, upper leg; `_CORRECTED_SLOTS`) then take one
  twist about the Skyrim bone and one shift across it
  (`RestSkeleton.correction`): a 2D fit of the reference body's skin of that
  slot, placed the same way, onto where the wrap field fitted it (`dst0`),
  across the bone only, each right slot fitted with its mirrored left twin.
  Knee plates had sat 1.7 units forward of the shin, boot shafts ~1 off
  centre; after, 0.6 and 0.1, and greaves and boots sit right in game.
  Measured and rejected in game: the same correction on the arms (upper
  arm twist ~30 degrees, forearm/wrist shift 3-5 units) looked worse on
  pauldrons, bracers and gauntlets. Fitting rigid parts whole through the
  body wrap (skinned to their real bone at the rest pose), or one
  similarity per slot straight onto `dst0`, both follow the wrap field's
  heights, which ignore the joints: Morrowind's knee skin (z 27.6-50.1, knee
  joint 43.5) lands at z 29.6-48.4 on Skyrim, whose knee is at 33.5, so knee
  plates sat ~10 units high; in game pauldrons popped and warped. A full
  bone-frame match cannot fix the twist: Skyrim bones run along local Z,
  Morrowind's along X, with side axes that differ between arms and legs.
  The first attempt stored bone-LOCAL vertices under the same
  identity bind, and every piece floated: `_bake_shape_into_bone_frame`
  composes the stored verts with the bone's TRANSLATION only. The one-bone
  skin is a plain `NiSkinInstance` on a flat bone node under the root; a
  `BSDismemberSkinInstance` with the head's slot 131 is a FO3 gore cap to
  `hide_dismember_caps`, which runs before the worn path, and hid every helm.
- **Skinned part** (cuirasses, shirts, robes): a part FILE holding any
  skinned shape is a rig (OpenMW loads it as a `SceneUtil::Skeleton`,
  `nifloader.cpp` `getUseSkinning`), and `CopyRigVisitor` copies ONLY its
  skinned shapes whose name starts with the attach node's name,
  case-insensitively and past a `Tri ` prefix -- its UNSKINNED shapes are
  dropped (`attach.cpp`: `if (!isRig) return;`). Every vanilla `B_N_*` body
  part is the whole skinned body plus four 3-vertex unskinned stubs (`Tri
  Left Ankle/Foot/Knee/Upper Leg`), and the `Tri Right` leg and foot shapes
  hold BOTH legs; judging per shape instead wore those stubs as rigid Prn
  pieces. The part carries its own bind skeleton (T-posed, `Bip01` as the
  file root or a child of an unnamed one, and the skin's `skeleton_root` may
  be an arm bone). Bind-pose vertices come from the skinning contract itself
  (`v @ G @ S @ B_i @ W_i`, blended), are moved bone by bone onto the
  shared bind skeleton (`inv(part bone) @ bind bone`, identity for vanilla
  parts) and bound to the `Bip01` tree in that pose, pruned to the bones
  used; the retarget then runs from Morrowind's own rig
  ([pose cache](#morrowind-pose-cache)). Bone names match
  case-insensitively (`Bip01 R Upperarm` on a shirt).
- **Shield**: geometry in the `Bip01 L Forearm` local frame. Measured on the
  iron shields of both games, Morrowind's forearm frame carries the shield
  exactly as Oblivion's `Bip01 L ForearmTwist` frame does (X along the arm,
  boss at -Y, width on Z), so no roll is applied. A 4.0.0.2 extra data has no
  name, so the assembler cannot write the `Prn`; `name_morrowind_shield`
  (`equipment_rig`) names `Bip01 L ForearmTwist` on a Morrowind-version
  shield before the version upgrade, and `shield_attach_transform` seats it
  like an Oblivion shield (same inner-node transform, -20.5/0.34/8.72).

Verified offline on iron boots, greaves, helmet, cuirass, left gauntlet,
shield and tower shield plus common shirt, pants, shoes, skirt and robe: every
converted rigid shape carries flags 14, its bone node at the Skyrim position
and its record slot; the gauntlet's hand shapes span 7 units at the Skyrim
hand; the cuirass torso sits at z 72-106 like Oblivion's. Not yet confirmed
in game.

## <a id="body-slot-layout"></a>Skyrim body slots shared by all three games

**Code:** `asset_convert/character/body_slots.py`,
`tools/creature/patch_body_slots.py`.

| Slot | Body section | Skyrim | Oblivion | Morrowind |
|---|---|---|---|---|
| 32 | torso, forearm ring (34) | cuirass, clothes | upper body | cuirass, shirt, robe |
| 49 | pelvis, thighs, calves (38) | slot-32 items, by the patch | lower body | greaves, pants, skirt, robe |
| 33 | left hand | gauntlets | hands | left gauntlet, bracer, glove |
| 59 | right hand | gauntlets, by the patch | hands | right gauntlet, bracer, glove |
| 57 / 58 | none | -- | -- | left / right pauldron |

49, 57, 58 and 59 are the CK wiki's recommended mod nodes (pelvis primary,
shoulder, left arm, right arm); 44 is face/mouth there, so the lower body left
it. Pauldrons rest on the shoulders and hide nothing.

An equipped item that claims a skin addon's first (lowest) slot drops that
addon whole; any other slot it claims hides only that partition of the file
(`morrowind_coverage.hidden_skin`). Vanilla gloves (33 + 34) and boots
(37 + 38) leave `NakedTorso` (32/34/35/36, its file holding 38 too) drawing
bar the forearm ring or calves, while a Morrowind chest-only cuirass (32
alone) took the forearm ring with the torso in game. So each independently
hidden section is its own file and addon: torso (32 + 34) and legs (49 + 38)
from the body, left (33) and right (59) from the hands, first person
included, and the calves (38) are a third body file and addon. A partition
draws only where its own addon claims the slot (vanilla `NakedTorso` claims
38 for the calves its file holds): a Legs addon on 49 alone left naked calves
invisible, and one on 38 + 49 made 38 its first slot, so boots dropped the
whole leg skin and greaves carried calf skin over boots. The
earlier patch cloned NakedTorso into Thighs/Calves addons that still pointed
at the unsplit vanilla body, whose thighs are partition 32, so pants hid the
Thighs addon while the torso addon went on drawing the legs.

An addon draws only when its slots share a bit with its ARMO's own slots, so
the patch also gives each skin ARMO 49 / 59 (not 38: `SkinNaked` itself lists
only 30/32/33/37 while its addons carry 34/38). Measured on Skyrim.esm: of
4298 ARMO -> ARMA links, 23 share no bit, and every one is an addon for a
race the ARMO is never worn by (`NakedDogAA` on horse skins,
`NakedTailArgonian` on `SkinNaked`). Without the skin bits the split Legs and
RightHand addons -- and the old Thighs/Calves clones -- never drew: naked
actors showed no legs and no right hand.

In first person a slot also has to be in the RACE's own BOD2: the addon
loop at 1.6.1170 RVA 0x213430 (reached from `TESObjectARMA::
InitWornArmorAddon`, 0x2775d0) tests `race + 0x60` (its
`BGSBipedObjectForm`) per slot for the first-person biped only. Every
playable race lists 32/33/34/36/39/61, so slot 59 -- skin, gauntlet or
glove -- never drew in first person. The patch gives every race listing 33
slot 59 too, and nothing else: an addon with no first-person model falls
back to its third-person one, so adding 49 would put greaves in the
first-person view. A race override is only as late as the patch: a mod
overriding the races later in the load order takes 59 away again, so the
patch is built over the whole load order and loads last. Every FormID a
race holds is translated into the patch's master list (xEdit's RACE
definition: FormID lists, the ATKD attack spell at offset 8, alternate-
texture lists). Records wait in their own plugin's master space until the
final master list is known: a real load order merges more than 255 masters
before the unreferenced ones are dropped, and renumbering early overflowed
the 8-bit index (`struct.error` in `pack_record`).

The waist is cut along the border between Oblivion's `upperbody` and
`lowerbody` fitted onto the Skyrim body; the hands split by the side of the
bones each triangle is weighted to.

## <a id="morrowind-pose-cache"></a>Morrowind rest skeleton and pose cache

**Code:** `tools/generators/kf_morrowind.py`,
`asset_convert/havok/extract_skeleton_bones.py`.

Morrowind's skeleton is not Oblivion's rescaled: `base_anim.nif` has 33 bones
(no twist bones) with the same `Bip01` names, but its segments differ per
bone -- Calf->Foot 37.36 vs 27.33, Spine1->Spine2 11.47 vs 8.93,
Spine2->Neck 10.43 vs 13.92, UpperArm->Forearm 18.01 vs 21.85. Carrying a
skinned part through Oblivion's rest pose rescales every weight boundary by
those ratios, so Morrowind gets its own `skeleton_bones_morrowind[_female].json`
and `best_animation_pose_morrowind[_female].json`.

`xbase_anim.kf` is one 348.4 s clip of every animation group, a 4.0.0.2
`NiSequenceStreamHelper`: a NiStringExtraData chain names, in order, the bone
of each NiKeyframeController, and each bone is keyed at its own times (linear
quaternion keys, median spacing 1/15 s). The pose search compares
whole-body frames, so every bone is resampled onto one 1/15 s grid. The female
rig is `base_anim_female.nif` playing `xbase_anim_female.kf` over
`xbase_anim.kf`, as OpenMW loads it.

**The skinned rest is the BIND skeleton, not base_anim's.** Every vanilla
skinned part -- the `B_N_*_Skins` body of each race and armor such as
`A_M_Chitin_skinned` -- is bound to one T-posed skeleton (root transform
included, the imperial body, nord body and chitin cuirass agree to 0.01:
left hand at x -46.55 z 110.28), while base_anim's animation rest hangs the
arms down (left hand x -15.12 z 75.70). `skeleton_bones_morrowind[_female].json`
is that bind skeleton, read from the reference race's chest part
(`morrowind_body.bind_skeleton`); the assembler binds skinned parts to it (a
no-op for vanilla), rigid parts still hang from base_anim's attach nodes, and
the pose generator animates base_anim's hierarchy but measures its deltas
from the bind pose (`kf_morrowind.pose_to_bind`).

Measured against the SAME bind-pose source (`armor_fit_metrics --morrowind`;
the old pipeline's own "source" was already re-posed into Oblivion's rest,
which hid that step's distortion), old Oblivion-rig pipeline -> this one, main
torso shape: new clipping chitin 43.9% -> 16.3%, bonemold 21.6% -> 7.1%,
common shirt 39.6% -> 11.0%; worst edge stretch 292% -> 165%, 290% -> 104%,
347% -> 135%; max displacement ~12.6 -> ~8. Edges stretched >15% rise
(chitin 45% -> 53%) because the armor now FOLLOWS the body onto Skyrim's
shape: the Morrowind reference body itself stretches 65.8% of its edges >15%
to become the Skyrim body (Oblivion's: 30.2%). Re-posing onto base_anim's
arms-down rest instead of the bind skeleton measured no better on edges and
is a needless ~60 degree round trip through linear blend.

The converter hands `was_morrowind` -- the 4.0.0.2 version read before the
upgrade -- to the retarget, which then takes the Morrowind skeleton, pose
cache and wrap field. The bone names are Oblivion's, so the file version is
the authored marker, not the names (unlike FO3/FNV).
