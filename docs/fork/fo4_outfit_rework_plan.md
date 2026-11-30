# Outfit rework: weights first

Plan, written 2026-11-28. Nothing here is built. It expands item 15 of
[build next](fo4_build_next.md#human-clothing) (human clothing on FO4's
body) with measurements, and puts the head's collar weights first.

## <a id="goal"></a>Goal

Converted FO3/FNV outfits move with FO4's body the way vanilla clothes do:
- collars turn with the neck;
- gloves bend with the hands;
- coat tails and skirts don't split between the legs;
- sleeves meet FO4's hand at the wrist;
- a severed limb takes its sleeve or trouser leg.

The shape fit (where each vertex sits at rest) is in good shape. Most of
what is left is **which bones each vertex follows**, which a rest-pose
check never shows.

## <a id="today"></a>How an outfit is converted today

`fo4_import/nif/outfit.py`, in this order
([outfits](fo4_spikes.md#spike-4-outfits)):

1. **Retarget:** FNV's bones are mapped onto FO4's skeleton.
2. **Body field:** each vertex takes the move of the FNV body vertices under
   it ([body field](fo4_spikes.md#outfit-body-field)).
3. **Seams:** open edges on FNV's wrists and neck snap to FO4's.
4. **Pushes:** gloves are pushed out of FO4's hands, and cloth out of FO4's
   head ([neck push](fo4_spikes.md#outfit-neck-push)).
5. **Weights:** each vertex copies the weights of the nearest point on FO4's
   body plus hands (`BodyFit.skin`, `with_hands`).
6. **Segments:** each triangle goes to its strongest bone's body part. There
   is no cut data.

## <a id="measured"></a>Measured (2026-11-28)

All from the built archives and vanilla `Fallout4 - Meshes.ba2`, male
meshes. The scripts were one-offs.

### <a id="collars"></a>Collars

"Difference" is the L1 distance between two vertices' bone weights: 0 means
identical, 2 means no bone in common. Each outfit is measured on its cloth
within 1.5 units of FO4's head below the jaw.

| Outfit | Neck-bone weight: head / cloth | Difference |
|---|---|---|
| Vanilla Vault 111 suit | 0.46 / 0.56 | 0.34 |
| Vanilla Institute uniform | 0.45 / 0.47 | 0.24 |
| Vanilla lab coat | 0.52 / 0.52 | 0.32 |
| Vanilla Father | 0.43 / 0.43 | 0.33 |
| Vanilla Vault-Tec scientist, longshoreman | 0.48 / 0.62, 0.23 / 0.37 | 0.83, 1.01 |
| Ours, 12 FO3 outfits | 0.32–0.50 / **0.13–0.29** | 0.69–1.28 |

Vanilla collars that sit tight carry the head's own neck weights. Ours copy
the chest under them, so the head's neck slides past the collar when the
head turns. That is the skin still showing at the vault suit's V after the
neck push: at rest only 1 of the head's 15 neck-edge vertices is in front
of the cloth, by 0.03.

Hands already avoid this: since `with_hands` (OUTFIT_VERSION 5), gloves copy
FO4's hand weights. **The head is the one FO4 part, drawn apart from the
body, that is not in that skin surface.** Nothing else FO4 draws meets cloth
this way: the Pip-Boy, hair and beards don't.

### <a id="by-distance"></a>Near the skin and far from it

Each vertex's weights against those of the nearest FO4 body, hand or head
vertex, by distance from it (count: median difference):

| Outfit | < 1 | 1–2 | 2–4 | 4–8 | 8+ |
|---|---|---|---|---|---|
| Vanilla Vault 111 suit | 1666: 0.10 | 1202: 0.18 | 232: 0.45 | 6: 0.10 | - |
| Vanilla lab coat | 479: 0.16 | 1038: 0.20 | 600: 0.33 | 140: 2.00 | 15: 2.00 |
| Vanilla Father | 533: 0.10 | 1197: 0.18 | 700: 0.36 | 180: 2.00 | 8: 2.00 |
| Vanilla longshoreman | 284: 0.60 | 1713: 0.74 | 1897: 0.98 | 731: 2.00 | 714: 2.00 |
| Vanilla Courser | 1174: 0.09 | 1165: 0.15 | 1408: 0.24 | 170: 2.00 | 35: 2.00 |
| Ours: vault suit | 1148: 0.10 | 1774: 0.15 | 726: 0.16 | - | - |
| Ours: metal armor | 786: 0.10 | 1767: 0.14 | 1016: 0.16 | 97: 0.14 | 27: 0.05 |

Vanilla copies the body within about 2 units, as we do everywhere. Farther
out it departs from the body. On the Courser outfit (and the bathrobe) the
far vertices are on hand and finger bones, so cuffs and gloves, not tails.
Long coats do it in one of two ways:

- **Havok cloth.** The lab coat and bathrobe carry `BSClothExtraData` and
  their own `Cloth_*` bones (`Cloth_L_B_02`, ...). FO4's skeleton has no
  such bones; the outfit brings them, and the engine simulates them.
- **Torso weights, no cloth.** The longshoreman's long coat has no cloth
  data. Its tails, 4+ units off the body, follow `Pelvis_skin`,
  `Spine1_skin`, `Spine2_skin` and `Chest_skin`, with some
  `LLeg_Thigh_skin`. The tails swing stiffly with the hips and don't split
  between the legs.

### <a id="loose"></a>Loose cloth in our outfits

All 22 male outfits in the FNV build have cloth 4+ units off FO4's body.
For most it is armor plates and pockets (combat armor, vault suits). The
long ones, with the number of those vertices that copy thigh or calf
weights:

| Outfit | 4+ off | 8+ off | Max | On leg bones |
|---|---|---|---|---|
| Lucas Simms (duster) | 486 | 71 | 12.6 | 418 |
| Metal armor Mk II | 471 | 123 | 13.6 | 8 |
| Ranger armor | 394 | 0 | 6.1 | 46 |
| Leather armor Mk II | 236 | 0 | 6.0 | 124 |
| Metal armor | 200 | 27 | 12.0 | 0 |
| 1950s suit | 149 | 0 | 6.5 | 62 |

FO3's own Lucas Simms duster leans on the legs too: over its 2,071
vertices below z 60, the weights sum to 976 on the thighs, 743 on the
calves and 36 on the pelvis. That count mixes the trousers with the tails,
so it does not settle it, but **FNV's own weights may split the tails as
FNV did**. Item 15's plan to keep FNV's own weights far from the body needs
this measured before it is built ([step 2](#step-weights)).

## <a id="steps"></a>Steps

Every step changes every outfit's mesh: each one raises `OUTFIT_VERSION`
and rebuilds all outfits. No records change and no FormIDs move.

### <a id="step-tool"></a>0. A pose check tool

There is no tool today that bends an outfit and measures it. The super
mutant stretch figures ([weights](fo4_spikes.md#spike-4-creatures)) came
from a one-off. Build `tools/nif/outfit_pose_check.py` first, since every
later step is judged by it:

- **Input:** an outfit NIF (vanilla's or ours, loose or from an archive) and
  the sex.
- **Poses:** set by joint rotations on FO4's `skeleton.nif`. A fixed list:
  - left arm raised 90°;
  - right leg forward 45°, as in a run;
  - head turned 40°, and bent forward 25°;
  - both shoulders shrugged.
- **Skinning:** each shape is skinned on its own bind data
  (`BSSkin::BoneData`) with linear blend skinning. FO4's body, hands and
  head are posed the same way.
- **Report, per pose and shape:**
  - edge stretch (p99 and max);
  - skin in front of the cloth: body, hand and head vertices on the outside
    of the nearest cloth triangle, near it;
  - cloth that splits: triangles whose corners land on both legs.
- **Baseline:** run it on vanilla's Vault 111 suit, lab coat, longshoreman
  and Father outfits. Their numbers are the target, not zero.

Add it to [python_tools.md](../reference/python_tools.md) in the same
change.

**Built 2026-11-28** (`tools/nif/outfit_pose_check.py`,
`tests/test_fo4_outfit_pose_check.py`). What differs from the design above:

- **Poses:** "head turn" turns `Neck` and `HEAD` 20° each, not `HEAD` 40°
  alone, since the collar's neighbors follow `Neck`. Shoulders shrugged was
  left out.
- **Skin through the cloth:** counts head and hand vertices that lay behind
  a cloth triangle at rest (within 2 units, over its face) and stand more
  than 0.05 in front of that same triangle in the pose. Counting every skin
  vertex in front of any cloth triangle read 44–56 at rest even on vanilla
  outfits: neck skin above a collar's top edge counts as "in front" of it.
- **The body isn't checked:** an outfit in slot 33 replaces FO4's body, so
  only the head and hands are drawn beside it.
- **Helper bones only follow their parents.** In the game, animations also
  move FO4's helper bones (`L_RibHelper`, the `_skin` bones) with the arm.
  FO4's own bare body tears 23 edges in the armpit with the arm up (max
  7.9x), so arm-up numbers are compared against the body and vanilla, never
  against zero.

**First measurements** (male; torn = edges past 2x):

| Mesh | Sit: p99, torn | Leg forward: torn | Head turn and down: head through |
|---|---|---|---|
| FO4 body | 1.66, 16 | 1 | 0, 0 |
| Vanilla Vault 111 suit | 1.43, 8 | 0 | 0, 0 |
| Vanilla longshoreman coat | 1.33, 2 | 0 | 0, 2 |
| Vanilla Father | 1.83, 62 | 8 | 0, 0 |
| Ours: vault suit | 1.37, 18 | 9 | 1, 2 |
| Ours: Dad's suit | 1.50, 20 | 9 | 0, 1 |
| Ours: Lucas Simms duster | 2.02, 86 | 20 | 0, 0 |
| Ours: 1950s suit | 2.38 (worst) | | 0, 2 |

Across the 18 male FO3 outfits with skinned shapes (`--all`), sitting is
the worst pose for every one; the 1950s suit, Lucas Simms and Settler 03
tear the most (119, 117 and 114 edges over all poses). The collar signal
is small (0 to 4 head vertices through, against vanilla's 0 to 2): the
neck helper bones the game moves don't
move here, so step 1 is judged on the [collar weights](#collars) and in
game as well.

### <a id="step-head"></a>1. The head in the skin surface

Add FO4's head and rear head (`HeadFit.fo4_mesh`, with their skin weights)
to the surface weights are copied from, beside the hands. `with_hands`
becomes one function for every FO4 part drawn apart from the body. The
head's bones (`Neck`, `Neck_skin`, `Chest_skin`, the collarbone `_skin`
bones, `HEAD`) are body bones, except `HEAD`, which `_add_head` already
adds.

- **Target:** collar neck weight close to the head's, as vanilla's, and
  difference 0.24–0.34 on the vault suit, Dad's suit and the 1950s suit.
- **Check:** head-turn and head-bend poses: no head skin in front of the
  collar beyond vanilla's.
- **Risk:** a high collar that reaches the jaw picks up `HEAD` weight and
  turns with the head. Measure on FO3's Enclave officer uniform and FNV's
  Legion armor before deciding it is wrong.
- **Play test:** on its own. It is small, and the vault suit's V shows it.

### <a id="step-weights"></a>2. Weights far from the body

Within about 2 units, keep copying FO4's surface (vanilla does the same,
median difference ≤ 0.20). Farther out, pick one of two candidates by the
pose check, measured on Lucas Simms' duster, Metal armor Mk II, leather
armor Mk II, the 1950s suit and a female dress:

- **A. FNV's own weights,** each FNV bone on its FO4 bone or its `_skin`
  helper. This is the super mutant rule (`creature._targets`,
  `_own_dense`); move those two into one shared module rather than copy
  them. The FO3 duster above suggests this alone may keep the leg split.
- **B. Vanilla's torso rule,** as the longshoreman coat: far vertices on
  the pelvis and spine `_skin` bones the body carries above them. It needs
  an authored rule for which bones. The body's own weights at the hips
  give them, so this is still read from data, not tuned.

Blend between near and far over a band taken from the vanilla table above
(1 to 4 units), not a tuned constant. If neither candidate reaches the
longshoreman's numbers on the duster, stop and report before building.

- **Play test:** on its own, since every outfit moves differently.

#### <a id="step-weights-measured"></a>Prototyped and measured (2026-11-28)

A scratch run of `outfit.worn` with `BodyFit.skin` swapped for each
candidate (male, pose check torn edges; "today" is the step 1 build):

| Outfit | Pose | Today | A, band 1–4 | A, band smoothed | B |
|---|---|---|---|---|---|
| Lucas Simms duster | sit | 87 | 31 | 37 | 391 |
| Lucas Simms duster | leg forward | 20 | 8 | 11 | 165 |
| 1950s suit | sit | 87 | 32 | | 194 |
| Settler 03 | sit | 59 | 45 | | 449 |
| Raider 01 | sit | 61 | 45 | 37 | |
| Raider 01 | leg forward | 30 | 16 | 25 | |
| Vault suit | sit | 18 | 16 | 18 | |
| NCR ranger coat (FNV) | sit | 21 | 41 | 21 | |
| NCR ranger coat (FNV) | arm up | 18 | 30 | 14 | |
| Metal Armor Mk II (FNV) | arm up | 9 | 52 | 6 | |
| Metal Armor Mk II (FNV) | sit | 28 | 33 | 25 | |

- **B is out.** Loose cloth on the torso alone tears against the
  trousers and sleeves beside it, which stay on the legs and arms (up to
  449 torn). Copying the longshoreman coat would need further rules for
  which cloth counts as tails: a heuristic.
- **A with a per-vertex band split rigid pieces.** Metal Armor Mk II's
  shoulder plate lies 1.6 to 3.5 units off the body, across the band: its
  outer vertices took FNV's `LArm_Collarbone`, its inner ones FO4's
  upper-arm weights, and the plate tore with the arm up. The ranger coat's
  tails split the same way between FNV's pelvis weights and one thigh's.
- **Smoothing the blend fixes that.** Each vertex's blend amount is
  averaged over its NEIGHBOURS (8) nearest vertices for SMOOTH_PASSES (3),
  the body field's own smoothing, so a piece crosses the band gradually.
  Every outfit then tears no more than today, and most much less. Ten
  passes gave the same within a few edges.
- **Other bands:** A from 0 units (0 to 0.5) made leather armor worse
  (sit 48 to 66). 2 to 6 lost most of the duster's gain (sit 42).
- **Not reached:** the longshoreman's 2 torn edges sitting. The duster
  keeps 37 because FO3 weights its tails to the thighs too, so they part
  between the legs as in FO3. Closing that gap would need Havok cloth or a
  tails rule; neither is planned.

**To build:**
1. Move `creature._targets` and `_own_dense` into a module both
   `creature.py` and `outfit.py` import (one rule, no copy).
2. `_fitted` already finds each converted vertex's FNV weights; pass them
   to `BodyFit.skin` beside `on_head`.
3. In `BodyFit.skin`, blend FO4's surface weights (`dense`) into FNV's own
   weights on their FO4 bones by distance off FO4's body: none within 1
   unit, all past 4, the amount smoothed as above. FNV's head share keeps
   going to `HEAD` (`on_head`), as now.
4. A bone `_targets` can't place (None) must fall to its nearest mapped
   ancestor, never to bone 0 (the prototype did that; check the count).
5. Raise `OUTFIT_VERSION`; re-run the pose check over every male and female
   outfit (old against new, as step 1's blast radius) and read every
   outfit that gets worse.

The prototype is `loose_proto.py` in the main session's scratchpad (a
one-off; the numbers above are its output).

#### <a id="skinned-shape-placement"></a>Where a skinned FNV shape sits

Step 2 tore the female combat armor (`combatarmor\f\outfitf.nif`) 0 → 41
edges in the head turn. Cause: its collar `Upperbody02` (66 vertices,
weighted Spine2, Neck1 and both clavicles) carries a stray node translation
of (−42, 13.8, 0) that its skin data doesn't share. Placing it by the node
transform (`fnv_skin`) parked the collar by the left arm. Before step 2 it
rode the forearm's weights there, unseen. With step 2 it took its own neck
weights 40 units from the neck.

Skinning by the bones alone (each vertex × bone bind offset × bone, by
weight) matches the node placement exactly on every other shape of this
outfit and of `vaultsuit\m\outfit.nif`. On those, the skin's overall transform
is the node transform's inverse, so the two cancel. That rule also puts
this collar at (0, −0.4, 107.3), where the male combat armor's collar sits
(0, −0.5, 108). pyffi's `get_skin_deformation` applies the overall transform
last, and `rig/assets.rest_shape` then added the node on top, so the rigged
gun path shared the flaw.

`outfit.bind_shape` is the rule for placement, except a creature on its own rig, which keeps
FNV's binds ([own binds](fo4_own_rig.md#own-binds)). Outfits, creatures
(`creature._fnv_part`) and rigged guns and creatures (`rig/assets.add_skinned`) still match
converted vertices to FNV ones by the node placement (`fnv_skin`). That is
where `convert_static` put them.

### <a id="step-fold"></a>3. Fold the fixes

Once weights follow the right bones, re-measure what the pushes and seams
still do. The hand and head pushes become one `off_skin` push against every
FO4 part. Any step that no longer moves anything (measured) is deleted.
`outfit.py` is 916 lines: put the weights (steps 1 and 2) in their own
module, and keep `outfit.py` the call site.

### <a id="step-wrists"></a>4. Wrists

As item 15 plans: taper the last few units of forearm toward FO4's larger
wrist, so the step to FO4's hand shrinks. Measured by the seam gap and the
arm-raised pose.

### <a id="step-cuts"></a>5. Dismemberment

Write the cut data FO4's body carries (sub-segments and the `.ssf` file),
so a severed limb takes its sleeve. Read vanilla's from `MaleBody.nif` and
a vanilla outfit's; no new rules.

### <a id="step-cloth"></a>Not planned: Havok cloth

Vanilla's lab coat and bathrobe simulate their tails with
`BSClothExtraData`. Writing that for FNV's coats would be a project of its
own (a Havok cloth setup per outfit). It is listed here only so the choice
in step 2 is made knowing it exists.

## <a id="order"></a>Order and play tests

| Step | Size | Play test |
|---|---|---|
| 0. Pose check tool | S | None, a tool |
| 1. Head in the skin surface | S | Alone: the vault suit's V, Dad, a collared NPC turning to talk |
| 2. Weights far from the body | M | Alone: a duster walking and running, leather armor |
| 3. Fold the fixes | S | With 4 and 5 |
| 4. Wrists | S | With 3 and 5 |
| 5. Dismemberment | S–M | With 3 and 4 |

Steps 1 and 2 each change how every outfit moves, so each gets its own
play test. Step 1 doesn't depend on step 2.

## <a id="open"></a>Open questions

- Which candidate wins step 2 (A, B, or neither). Measured, not guessed.
- Whether male necks still need a seam. FNV's male body has no neck edge,
  so bare-skin rims sit 0.82 off FO4's
  ([whole skin loops](fo4_spikes.md#spike-4-outfits)). Re-measure after
  step 1.
- Female outfits: every number above is male. Run the step 1 and 2
  measurements on the female meshes too.
- Whether the same head-in-surface rule helps super mutant armor. Not
  measured; their armor keeps FNV's own weights already.
- CBBE (item 15's option C) inherits all of this unchanged.
