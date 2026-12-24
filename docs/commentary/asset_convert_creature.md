# asset_convert/havok/creature_pipeline.py - creature conversion

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/collision/collision.py`, `asset_convert/havok/hkx_ragdoll.py`, `asset_convert/havok/animation_data.py`, `tes5_import/actors/creature_races.py`

## 2. Why generation is feasible (evidence, verified 2026-07-07)
<a id="2-why-generation-feasible"></a>

All from `references/Skyrim Animations/` (extracted LE `Skyrim - Animations.bsa`) and
hands-on tool tests:

1. **A creature project is small and boilerplate-heavy.** Deer's complete stack:
   - `deerproject.hkx` (800 bytes): hkbProjectData + hkbProjectStringData → just points at
     `Characters\DeerCharater.hkx`. Pure boilerplate.
   - `characters\deercharater.hkx` (4 KB): hkbCharacterData/StringData → rig path
     (`Character Assets\skeleton.HKX`), behavior path, **the animation filename list**,
     character properties. Template + file list.
   - `behaviors\deerbehavior.hkx` (17 KB, ~40 objects): thin creature wrapper — ragdoll
     drive (hkbPoweredRagdollControlsModifier, hkbRigidBodyRagdollControlsModifier),
     getup (hkbGetUpModifier), death pose matching (hkbPoseMatchingGenerator), and a
     hkbBehaviorReferenceGenerator into the shared locomotion graph.
   - `behaviors\quadrupedbehavior.hkx` (79 KB, ~350 objects, ~30 hkb class types): the
     real state machine — 21 nested hkbStateMachine, 57 states, 29 hkbClipGenerator,
     blend trees, expressions, BSLookAtModifier, BSSpeedSamplerModifier, foot IK.
2. **Bethesda themselves used one shared graph across species.** `quadrupedbehavior.hkx`
   serves deer, wolf, dog, cow, sabrecat, skeever, horse, and bear — its variables include
   `iCharacterSelector`, `iState_WolfDefault`, `iState_BearDefault`, `bIsWolf`, and its
   events include per-species idles (`idleDogBarkStart`, `idleCowFeedingStart`). Our
   generator replicating one parameterized graph per creature is *simpler* than what
   vanilla does (no cross-species switching needed).
3. **The engine⇄graph interface is enumerable.** From the graph string data:
   - Variables the engine drives: `Speed`, `TurnDelta`, `Direction`, `TargetLocation`,
     `iCombatStance`, `staggerMagnitude`, `bHeadTrackingOn`, `bAnimationDriven`,
     `bAllowRotation`, `FootIKEnable`, `IsAttacking/IsStaggering/IsRecoiling/IsBleedingOut`
     + foot-IK gains (`m_*`).
   - Events the engine sends: `moveStart/moveStop`, `moveForward/moveBackward`,
     `turnLeft/turnRight/turnStop`, `cannedTurnLeft90/…180/cannedTurnStop`,
     `combatStanceStart/Stop`, `weaponDraw/weaponSheathe`, **`attackStart_<Name>`**
     (must match RACE ATKE strings — we generate both sides, so consistency is by
     construction), `staggerStart`, `recoilStart/recoilLargeStart`,
     `bleedOutStart/Stop`, `deathStart`, `IdleStop/idleExit`, `ReanimateLeft/Right`,
     `GetUpLeft/Right`, `SyncLeft/SyncRight`.
   - Events the graph emits: `preHitFrame`, `HitFrame`, `SoundPlay`, `FootFront/FootBack`,
     `attackStop`, `GetUpEnd`, `Reanimated`, `AddCharacterControllerToWorld`.
4. **The full authoring toolchain is CLI-automatable and verified**:
   - `hkxcmd convert -v:XML` dumps any LE hkx to editable XML; `-v:WIN32` compiles XML →
     binary **byte-count-identical to the original** (deerproject round-trip: 800 → 800
     bytes). hkxcmd is at `references/PyNifly-27.4.0/io_scene_nifly/hkxcmd.exe`.
     **Generation/validation happen in Skyrim LE format (32-bit WIN32); the SHIPPED
     files must be converted to 64-bit AMD64 as the final step** (`hkx_xml.
     convert_hkx_to_amd64`, wired in creature_pipeline). SSE loads LE-format NIF/
     texture assets, but its 64-bit Havok runtime CANNOT deserialize 32-bit packfiles —
     every vanilla SSE hkx has pointer size 8 (verified against the user's install),
     and a 32-bit project makes the behavior-graph load fail silently → the actor
     spawns INVISIBLE with only its collision capsule working (the 2026-07-08 bug).
     `hkxcmd convert -v:AMD64` on the LE dogproject.hkx reproduces Bethesda's shipped
     SSE dogproject.hkx BYTE-IDENTICAL, proving it is the correct LE→SSE conversion.
     The 32-bit hkxcmd cannot READ AMD64 files back, so all round-trip validation must
     run on the WIN32 file before the in-place AMD64 conversion.
   - So generation = **emit XML from Python templates (diffable, testable) → hkxcmd →
     binary**. No Havok SDK. pynifly's native hk_2010 reader doubles as a validator.
5. **The sidecar data files are plain text.** The LE BSA ships *per-project sources*:
   - `meshes/animationdata/<x>project.txt`: behavior/character/skeleton file list + one
     entry per clip (clip name, playback rate, trigger events with timestamps, e.g.
     `GetUpEnd:2.66667`).
   - `meshes/animationdata/boundanims/anims_<x>project.txt`: **per-clip root motion** as
     keyed translation/rotation rows (`1.03333 0 1.95652 0` = time x y z) — exactly what
     we'll compute from the decoded Oblivion `Bip01 NonAccum` tracks.
   - `meshes/animationsetdata/<x>projectdata/`: attack-set/weapon-state data, same style.
   - The engine consumes merged `animationdatasinglefile.txt` /
     `animationsetdatasinglefile.txt` — a concatenation with an index; we need a merge
     step in the pipeline (grammar fully visible from the extracted sources).
6. **No separate ragdoll hkx for creatures.** Deer's character assets contain only
   `skeleton.hkx`; ragdoll physics come from the Skyrim-format bhk blocks in
   `skeleton.nif` (which our `collision.py` constraint conversion already handles) driven
   by the graph's ragdoll modifiers. (Verify against draugr/werewolf during
   implementation.)

## 4. Step-by-step pipeline
<a id="4-step-step-pipeline"></a>

<a id="ragdoll-mass-and-friction"></a>
### ★★ Corpses "weigh a million pounds" + 4 creatures never fall over (2026-08-08)

Two independent defects, both fixed after the
`lockTranslation` teleport fix landed.

#### 3. `_SYNTH_FRICTION` (contributing, not the cause)

**Symptom:** skeleton, shambles, mehrunesdagon and stormatronach never fall
over on death (user-confirmed 4/4); everything else does.

**Cause:** those are **exactly** the 4 creatures whose Oblivion rig ships
bodies with NO authored constraint (skeleton/shambles 3 each on `Head` + both
`UpperArm`; mehrunesdagon 22 of 23 — its whole spine and both legs;
stormatronach 53, its rock shell). Every other creature has exactly one
unconstrained body — the ragdoll ROOT, which needs no joint. Our planner
attaches unconstrained bodies with the atronach rock-joint template, which
carried `_SYNTH_FRICTION = 10.0`; `maxFrictionTorque` is an angular friction
torque, so a joint with 10 resists rotation hard enough that the chain through
it cannot collapse under gravity. **Vanilla creature ragdolls are friction 0
across the board (dog census: 42/42 `maxFrictionTorque` = 0.000000).**

The tell was the storm atronach: its ROCKS (the synthetic-jointed bodies)
tumbled correctly while its BODY stayed rigid, and its mainline spine/leg
joints are authored at friction 0 — the frozen links were the ones our
template gave friction to.

**Fix, BOTH sides:** `hkx_ragdoll._SYNTH_FRICTION = 0.0`, and in
`collision.py` the creature blend joints are now clamped to **0.0** instead of
being exempted from the clamp. The old comment there claimed "vanilla
skeleton.nif joints mix 10.0/0.5/0.01 so keep the authored value" — measurably
wrong: a census of the vanilla dog/wolf/sabrecat/skeever creature skeleton.nifs
is **89/89 constraints at exactly 0.000000**. Rock-joint LIMITS (cone 50,
plane +-90, twist +-5) stay: a sane vanilla-derived default for a joint
Oblivion never authored.

**Dead ends on the fall-over hunt — do not re-chase.** Nothing on the
geometry/keyframe side separates fallers from non-fallers: skeleton and zombie
have IDENTICAL free-at-death sets (`Head`, `L Hand`, `R Hand`) and 17 parts
each, yet zombie falls. Also falsified: joint-limit tightness (zombie falls
with a 1-5 deg spine vs skeleton's 15), keyframe percentages (80-83% in both
groups), mass ratios, SPHERE_INERTIA counts (boar falls at 25%, horse did not
at 23%), "a free body must be low enough to touch the floor" (10/18
mismatches), and synthetic joints blocking the load path (stormatronach's
mainline legs are unblocked). The horse was ALSO a false lead — reported
not-falling once, then confirmed falling on a retest, so its uniform 44-55
mass spread is NOT a defect.

<a id="keyframe-bone-sets"></a>
### ★★ Contributing cause (2026-08-08): every ragdoll bone was keyframed

**Symptoms (all four from one cause):** on death the corpse (1) teleports to a
different frame of reference, (2) has rigid limbs that never flop — exactly
like the rigid `prisoncellchains01.nif`, (3) falls through the floor or floats
above it, and (4) loses pick/activation geometry on the PRN-attached parts
(mountain-lion head), even though the *standing* creature was fully
selectable.

**Root cause:** the three `hkbBoneIndexArray`s in the generated behavior graph
were all `list(range(ragdoll['parts']))` — **every** ragdoll bone.
`hkbKeyframeBonesModifier` **PINS** each listed ragdoll body to the animation
pose, and a pinned body is immovable by the solver *and generates no
contacts*. With all of them pinned:

- nothing can flop (rigid limbs);
- `BSRagdollContactListenerModifier` never fires, because contact requires a
  dynamic body — so the `Ragdoll` release never comes from contact (the
  earlier "the contact listener never fired for our keyframed bodies" note was
  this bug, worked around with a clip trigger instead of fixed);
- `WORLD_FROM_MODEL_MODE_RAGDOLL` derives worldFromModel from a root body that
  is itself keyframed to the anim pose — a circular definition that resolves
  to the raw bind transform, snapping the corpse (teleport);
- the pinned bodies hold the bind pose while the character controller is
  removed, so the pick geometry sits where the bind pose is, not where the
  corpse is drawn — worst at the extremities, i.e. the attached parts.

**Vanilla dogbehavior census (22-body dog ragdoll) — none is `range(n)`:**

| array | modifier | count | contents |
|---|---|---|---|
| `#0122` | `KeyframeFullRagdoll` (death state 3) | **18/22** | all EXCEPT the deepest limb leaves (LBackLegToe, RFrontLeg2, L/RFrontLegPalm) |
| `#0134` | `KeyframeLowerBody` (LIVE root state) | **17/22** | all EXCEPT the tail chain, Neck2 and Head |
| `#0120` | `CollisionListener.bones` | **8/22** | limb ROOTS + Spine1/Spine3/Neck2/Head — no toe/palm tips, no tail |
| `#0126` | `DriveRagdollRB.bones` | **0** | empty == all bodies |

The splits are load-bearing: at death the limb *tips* are already free so
gravity gets a purchase; while alive the tail/neck/head hang free so a living
creature's tail wags (vanilla's live modifier is literally named
`KeyframeLowerBody`, not `KeyframeAllBones`).

**Fix:** `hkx_ragdoll._keyframe_bone_sets(parts)` derives all three
generically from ragdoll tree topology + bone names and returns them via
`ragdoll_info()` as `keyframe_full` / `keyframe_lower` / `contact_bones`;
`hkx_behavior` consumes those instead of `range(n)`. Measured against vanilla
(dog 81%/77%/36%), our output lands at 80–87% / 55–88% / 38–66%. Bone-name
matching is by WHOLE WORD (`_bone_words`), never substring — a plain
`'ear' in name` also matches "For**ear**m" and set every forearm loose.

Regression check: no `hkbBoneIndexArray` feeding a keyframe modifier or the
contact listener may ever equal `range(parts)`.

<a id="root-bone-not-identity"></a>
#### Measured, NOT the ragdoll bug: 33/42 non-identity `NPC Root [Root]` (clips fixed, skeleton not)

Clip-side this is solved — every animation writes bone 0 as identity, see
[the accum root contract](asset_convert_falloutnv.md#accum-root-identity).
The skeleton's own referencePose[0] below is still the NIF's `Bip01`.

**This is NOT the cause of the broken corpses** — the rat is in the
non-identity group and is one of the two creatures that ragdoll *correctly*,
while the mountain lion and goblin are identity-rooted and broken. The real
cause is the ragdoll root bone. Kept here as a
separate real deviation from the engine contract, unfixed.

Vanilla requires the anim skeleton's bone 0 `NPC Root [Root]` to be **exactly
identity** (dog referencePose[0] = t(0,0,0) q(0,0,0,1); it is the node the
engine equates with the reference's world position, at the actor's ground
origin). Oblivion's `Bip01` root carries an **arbitrary authored bind
transform**, and `BONE_RENAMES` renames it in place without normalizing:

| creature | `Bip01` bind translation | rotation |
|---|---|---|
| bear, boar, deer, dog, goblin, mountainlion, slaughterfish, troll, willothewisp (9) | (0,0,0) | identity ✅ |
| daedroth | (0,0,**101.96**) | 90° |
| frostatronach | (0,−6.42,**89.14**) | 90° |
| mehrunesdagon | (0,0,**691.92**) | 90° |
| rat | (0,**−20.01**,**27.29**) | ~90° |
| …29 more | z 13.6–105.2 | mostly 90° |

Census: `for p in export/<plugin>/meshes/creatures/*/skeleton.nif:
load_skeleton_bones(p)[0]`. The rat is the extreme case — its ragdoll ROOT
part is `Bip01 NonAccum` (the motion-accumulation node) rather than a real
trunk bone like every other creature's `Bip01 Spine0`, and its whole skeleton
sits at (0,−20,+27.3) instead of the origin.

This is a real deviation from the engine contract and a plausible second
contributor to death-frame misplacement on those 33 creatures. It was NOT
changed together with the keyframe fix: normalizing the root means
re-expressing every bone transform, every animation track and every skinned
mesh bind, which would touch the 9 creatures that currently work. Do it as its
own scoped pass with its own in-game verification — do not bundle it.

<a id="animdata-plugin-collision"></a>
<a id="runtime-animation-cache-composition"></a>
### Runtime animation-cache composition (CreatureRuntime.dll)

**Code:** `tes_runtime/creature/`, `asset_convert/havok/animation_data.py`
(`write_fragment`, `compose_animationdata`, `compose_animationsetdata`).
Fragment schema: [fo4_runtime_fragments.md](../reference/fo4_runtime_fragments.md).

`animationdatasinglefile.txt` and `animationsetdatasinglefile.txt` are ONE
global file each, so a converter that adds projects used to rewrite the whole
file. That single-owner design failed in three measured ways:

- Two top-level plugins (Oblivion.esm and Nehrim.esm) each shipped a rival
  copy; whichever the mod manager installed last de-registered the other's
  creatures, which then froze in their idles (confirmed in game 2026-08-07).
- A child plugin built before its master had nothing to write through to,
  and a master installed before the child was converted kept a stale copy.
- `animdata_index_check` reported out-of-range indices with a perfectly
  correct `anim_file_index()`, because the block and the character hkx came
  from different plugins: Morrowind_ob's clannfear is 27 clips / 21 files,
  Oblivion's 23 / 17, so building Morrowind_ob last put a 21-file block on a
  17-file hkx (6 projects mismatched, 13 out-of-range indices, 2026-08-10).
- Nemesis and Pandora regenerate both files wholesale; a build-time patch
  over Nemesis output broke the moment the user re-ran Nemesis. Pandora's own
  README states custom projects are "Not yet implemented", so neither can
  register a brand-new project.

The converter now writes **only its own** projects to one fragment per
plugin (`SKSE\Plugins\CreatureRuntime\animation\<plugin>.json`), and `CreatureRuntime.dll`
composes `vanilla base + every fragment in Data` in memory at the moment the
engine parses each file. Load order and install order stop mattering, and a
Nemesis/Pandora-generated loose singlefile becomes the base the fragments are
appended to instead of a competitor for the path.

The engine facts this rests on (GOG/AE 1.6.659, translated through the
Address Library so the DLL never hardcodes an RVA):

| Fact | Evidence |
|---|---|
| The two path strings live in one global each (`0x2fb8828`, `0x2fb8840`), read exactly once: `0x4f7347` in the AnimData parser (`0x4f7280`, id 32571) and `0x4fb43d` in the AnimSetData parser (`0x4fb3c0`, id 32624) | rip-relative xref scan |
| Both parsers are called back to back from `0x501f40` (id 32719), each guarded by a null check on a cached global: a one-shot, once-per-process init | disassembly |
| Each parser opens its file through the shared resource-open helper `0xc7e2d0` (id 69839): `rcx` = path, `rdx` = out `BSResource::Stream*`, `r8b`/`r9` = 0, returns 0 on success | disassembly of both parsers |
| The stream is refcounted in one state word (count in bits 12+, `lock cmpxchg` ±0x1000; released with `vtable[0](this, 1)` at zero) and carries `totalSize` at `+8`. **That word is at `+0xc` on 1.6.659 and Skyrim VR but `+0x10` on 1.6.1170** — a memory stream that kept text at +0x10 had its data pointer AddRef'd, the parser read 14 bytes of garbage and every project (DefaultMale included) went unregistered: all actors froze. `DetectStreamLayout` now reads the offset off the parser's own `lock cmpxchg [rcx+disp8], edx` | wrapper ctor `0xcb0a10` (id 71015; `0xd3c8a0` on 1.6.1170, `0xcbc5a0` VR), parser teardown `0x4f7700`; live 1.6.1170 disassembly |
| Skyrim VR 1.4.15 has the same parsers (`0x4ec580` / `0x4f0860`), open helper (`0xc89d60`), vtable slots and the 659 stream layout; its prologues differ, so `ids.h` carries VR signatures as `|` alternates and `VersionDb::Load` refuses AE-space ids on any pre-AE runtime. `SKSEPlugin_Query` is exported for SKSEVR / SKSE 2.0.x discovery. Unpacked with a third-party unpacker (`SkyrimVR.exe.unpacked.exe`): .text entropy 6.37 vs 8.00 packed | static disassembly of the unpacked VR exe |
| The parser wraps it in a `BSResourceNiBinaryStream` (`0xcb0a10`), sets flag bits `0xe`, calls `vtable[1]` (DoOpen), then reads lines with `0xcb0e40` (id 71022; buffer 0x104, delimiter `\n`) which pulls ONE byte per `vtable[6]` (DoRead) call and stops when `read == 0`; teardown clears `0xe`, calls `vtable[2]` (DoClose), `0xcb0be0` (id 71016) and releases | disassembly |

So the DLL patches the single `call` to the helper inside each parser (found
by scanning the resolved parser body for the `E8` whose target is the resolved
helper — self-validating on any build). Its replacement calls the ORIGINAL
helper for the vanilla path, reads the base through the engine's own wrapper
and line reader, appends every fragment with the same dedupe-by-name rule
`compose_animationdata` uses, and hands back a memory-backed stream whose
vtable implements exactly the slots measured above. When no fragment exists
it returns the original stream untouched.

**The composition is safe to do at runtime** because the old merge was
already pure append, order-independent and dedupe-by-name; the Python
`compose_*` is the DLL's spec and `test_cpp_composer_matches_python` runs
`tes_runtime/compose_test.exe` (the DLL's own composer) against it byte for
byte, append splices included. Measured against the last build-time merge
(256 projects across every output plugin, composed in the old sorted-union
order): the animationdata file is byte-identical through line 174,278 of
327,590, where the first divergence is a project whose manifest on disk had
been regenerated since that merge (block 1,411 vs 1,474 lines) — a stale
input, not a composition difference. The same run exposed an FNV clip
(libertyprime `mtforward`) whose NiTextKey holds two `Sound:` keys joined by
CRLF; emitted verbatim it split the trigger line on the wrong colon and
desynced every project after it. `parse_kf_events` now splits multi-line
keys.

### <a id="creature-partitions-are-body"></a>Every creature partition is the body slot

A creature's skin ARMA claims body slot 32 alone, and Skyrim culls any skin
partition whose slot the ARMA does not claim. `regen_skin_partition` fills a
`BSDismemberSkinInstance` from the wearing record's slot, and a creature mesh
has no wearing record, so it fell through to the armor geometry-name guess:
Fallout 3's Mister Handy hull is the shape `MisterHandy:0`, which contains
"hand" and was tagged 33 (hands). Andy at the birthday party showed only his
brain and claws, could not be targeted to talk to, and his cake line (CG02
stage 15, `SayTo` Amata) never finished, so stage 16 and Amata's present never
came and the party never ended. `regen_creature_skins` and `_cap_skin_bones`
now write 32 when no record states a slot. Over the converted bodies, 62 of
242 in the two Fallout games had a visible partition off 32: every Mister
Gutsy/Handy body and most of New Vegas's Super Mutant armor (boots 37,
greaves 49, gauntlets 33, headgear 131).

### Step 3 — Skeleton + body meshes (asset_convert) — DONE
Implemented as `nif_converter creature=True`: skeleton.nif → BSFadeNode +
BSX=198 with bhkBlendCollisionObject ragdoll KEPT and converted
(`collision.py::_convert_blend_collision` — flags 137, keyframed/fixed,
layer 8 BIPED, translation scaled not zeroed); body parts keep NiNode root +
plain NiSkinInstance with regenerated partitions; Prn-attached heads/eyes
get node transforms baked into verts + rigid plain-NiSkinInstance to the
original Oblivion bone. skeleton.hkx (3.3) includes the full ragdoll stage
via hkx_ragdoll.py. BSBound/BSInvMarker/SkeletonID extra data not emitted
(engine-optional). Original notes:

Because we keep the Oblivion skeleton, **no reskinning/retargeting is needed at all** —
bone names, weights, and bind matrices in body meshes stay valid. This deletes the
hardest humanoid-pipeline problem (rest-pose retarget) from the creature path entirely.

3.1 **skeleton.nif conversion** (new `asset_convert/creature_skeleton.py` or a
    nif_converter branch): version upgrade 20.0.0.4→20.2.0.7; root NiNode "Scene Root" →
    BSFadeNode; add extra data set (BSXFlags=198, BSBound from bone extents, BSInvMarker,
    BSBoneLODExtraData from the UPB `BSBoneLOD#` strings, `SkeletonID`); keep ALL bone
    names/transforms verbatim; per-bone `bhkBlendCollisionObject`/`bhkRigidBody` ragdoll →
    Skyrim bhk format via the existing `collision.py` machinery (constraint pivots ×0.1,
    ragdoll motor basis, malleable demotion — all already implemented for world objects);
    keep per-bone NiTransformController+bhkBlendController (vanilla Skyrim skeletons have
    them too).
3.2 **Body mesh conversion**: remove `'creatures'` from `nif_converter.SKIP_PATHS`; route
    `meshes/creatures/**` through a creature-body branch: **plain NiNode root**,
    NiTriStrips→NiTriShape, BSLightingShaderProperty (`tes4\` texture prefix), keep plain
    `NiSkinInstance`, rebuild NiSkinPartition, NO skin retarget. Ground truth:
    `references/Skyrim Meshes/meshes/actors/canine/character assets wolf/wolf.nif`.
3.3 **skeleton.hkx generation**: hkaSkeleton (bone names, parent indices, reference pose
    from the converted skeleton.nif) — emit as hkx XML → hkxcmd. Small, fixed-structure
    file; vanilla examples in `references/Skyrim Animations/meshes/actors/*/character
    assets/skeleton.hkx` (dump with hkxcmd to copy the exact object layout, incl. the
    hkaSkeleton + hkbCharacterStringData conventions).

<a id="root-bone-rename"></a>
#### The rig root must be renamed to `NPC Root [Root]`

The engine binds the behavior graph to the actor's 3D through a root node
hard-named `NPC Root [Root]`; all 30 vanilla creature `skeleton.hkx` name
their anim `hkaSkeleton` AND its bone 0 exactly that. A rig whose root keeps
its authored name never binds, and the actor spawns INVISIBLE with only its
collision capsule working.

`BONE_RENAMES` (`hkx_skeleton.py`) maps every authored spelling onto it.
Source censuses over the converted skeletons:

| source | roots found |
|---|---|
| Oblivion.esm, 32 creatures | 31x `Bip01`, 1x `Bip02` (3ds Max second-biped, the horse) |
| Morrowind.esm, 47 creatures | 32x `Bip01`, 15x `Root Bone` |

`Root Bone` is the TES3 spelling and pairs with `Root Bone NonAccum`, which
joins `UNLOCKED_BONES` for the same reason `Bip01 NonAccum` is there — see
the teleport-on-death root cause.

`find_skeleton_root` picks the root structurally (first NiNode child with
NiNode children), never by name, so these rigs always converted; only the
emitted NAME was wrong.

The rename must reach every site a bone name is emitted: `skeleton.hkx`
(`hkx_skeleton`), animation tracks / `originalSkeletonName` (`hkx_anim`),
ragdoll lookups (`hkx_ragdoll`), and the converted skeleton/body NIF node
names (`nif_converter` creature mode). `split_root_motion`
(`kf_decode.py`) matches accum bones by authored name BEFORE the rename, so
its `accum_bones` tuple carries the authored spellings instead.

### Step 4 — Animations: KF → Skyrim HKX
4.1 **B-spline decode** — the blocker. The KF corpus is dominated by
    `NiBSplineCompTransformInterpolator` (dog forward.kf: 43/45 bone tracks;
    `kf_animation_explorer.py:146` currently skips them). Decode: quantized-short control
    points in `NiBSplineData`, dequantized by offset/half-range, cubic B-spline eval over
    `NiBSplineBasisData`. Check PyFFI 2.2.3 for existing helpers
    (`get_times()/get_translations()/get_rotations()/get_scales()` — the niftools addon
    calls exactly this API); else port from niftools `nifgen` or NifSkope. Edge cases:
    no-basis-data interpolators (bowidle.kf) = static pose;
    `NiBSplineCompFloatInterpolator` (bone stretch) dropped; `-3.4e38` sentinel = rest
    pose (already handled).
4.2 New `asset_convert/havok/kf_decode.py`: per KF emit uniform 30 fps sampled local transforms
    per target bone (NiStringPalette resolution as in kf_animation_explorer), text keys,
    cycle type, duration. **Root motion split**: the sampled `Bip01 NonAccum` (and root
    `Bip01`) translation/rotation is extracted into a root-motion curve (→ boundanims,
    Step 6) and removed from the in-hkx track (Skyrim clips are in-place).
4.3 **Write HKX** — IMPLEMENTED (`asset_convert/havok/hkx_anim.py`, 2026-07-08): no bone
    retargeting needed (our own skeleton). Winning path after testing all three:
    tracks → pynifly's `_compress_all_blocks` spline compressor (vendored
    `external/pynifly_hkx/`) → hkaSplineCompressedAnimation as packfile XML
    (`hkx_xml.HkxPackfile`) → `hkxcmd convert -v:WIN32`. Validated: 0.0000u /
    0.0000° track error vs the decoded source (pynifly reader) AND clean reads by
    hkxcmd's real Havok deserializer (XML round-trip + EXPORTKF).
    Rejected paths, measured: (a) `hkxcmd CONVERTKF` — its compressor is broken-lossy
    (vanilla round-trips at median 7.4°/max 37.6° bone rotation error); kept as a
    debug tool in `kf_writer.py` (its Skyrim-format KF output opens in NifSkope).
    (b) pynifly's hand-rolled BINARY packfile writer — output crashes real Havok
    deserializers (unaligned allocations, layout quirks; even a rewritten vanilla
    file crashes hkxcmd). Its reader + compressor are used; its writer is not.
4.4 **Text keys → ANNOTATIONS INSIDE THE ANIMATION HKX** (root cause of silent
    creatures, CONFIRMED IN GAME 2026-08-07): the engine dispatches these
    events from **hkaAnnotationTrack entries embedded in the animation .hkx
    itself** — 58/74 vanilla wolf animations carry `SoundPlay.NPCWolfAttackA`,
    `FootFront`/`FootBack`, `weaponSwing`/`preHitFrame`/`HitFrame` as
    annotations in the binary; `idle_sitdpeck.hkx` carries
    `SoundPlay.NPCChickenPeck`. Writing the triggers ONLY into
    `animationdatasinglefile.txt` (+ declaring them in the graph event table)
    produced **zero audio**; the same events embedded as animation annotations
    produce correct audio. Worse, the old converter embedded Oblivion's raw
    text keys VERBATIM (`Sound: NPCDogGrowl`, `Enum: Left`) — meaningless to
    Skyrim. The translation (hkx_anim.parse_kf_events/event_annotations):
    `Sound: X` → `SoundPlay.TES4_<X>_SNDR`, gait `Enum: Left/Right/BackLeft/
    BackRight` → the foot_tags event (AUTHORED footfall times — use them),
    `Hit` → hit times. animationdata triggers are still written to mirror
    vanilla, but they are not the dispatch channel.

    The sound annotation MUST be `SoundPlay.<SNDR EditorID>` — a bare
    `SoundPlay` is measured and discarded by the engine before any lookup
    (handler `0x140565c90`, GOG build), so vanilla's bare entries are inert
    leftovers and must not be copied.

    **Channel split (no event may fire from two places):** SoundPlay + foot
    events live in the animation annotations; the weaponSwing/preHitFrame/
    HitFrame damage triple and end-events live in the GRAPH's
    hkbClipTriggerArray (proven live: attack states return to default through
    them). Embedding the triple in the animation too would double the damage
    window. Attack clips without an authored `Hit` key get one synthesized at
    40% duration so the triple always exists.

#### The audio file the SNDR names (silent-creature root cause, 2026-08-05)

Non-voice (creature/effect) audio is **PCM `.wav` in both games** — vanilla's
`sound/fx/npc/bear/npc_bear_idlerooting_01.wav` is `RIFF/WAVE` with
`wFormatTag=0x1`, and the Oblivion source is the same, so it needs no
transcode. **Never re-encode it to `.xwm`.**

There is **no extension substitution in the engine**: the SNDR `ANAM` is
opened exactly as written. The only exe code touching the `.wav`/`.xwm`/`.fuz`
strings (`0x140512485`) is the `sound\` / `data\sound\` path-prefix helper.
Encoding these to `.xwm` while ANAM still said `.wav` pointed all ~2000 actor
sound references at nonexistent files — every creature was silent even though
records, triggers and files each looked correct in isolation.

Only `.mp3` is transcoded (to PCM `.wav`), because the SSE exe contains no
`.mp3` string at all. `_shipped_name()` in `dialog_misc.py` mirrors that one
rename and must stay in lockstep with `audio_converter.convert_sounds`.
**Voice lines are the exception** and are legitimately `.xwm`/`.fuz` (lip data
loads only from `.fuz`) — that separate path working is what wrongly suggested
xWMA was needed everywhere.

## 6. Open questions (resolve during implementation)
<a id="6-open-questions"></a>

1. ~~Does PyFFI 2.2.3 ship the B-spline decode helpers?~~ **RESOLVED (2026-07-07)**: yes —
   `get_times/get_translations/get_rotations/get_scales` exist and dequantize correctly,
   but they return raw CONTROL POINTS (PyFFI's own docstring says curve evaluation is
   unimplemented). Proper cubic B-spline (de Boor) evaluation implemented in
   `asset_convert/havok/kf_decode.py` using NifSkope's exact algorithm (glcontroller.cpp:
   degree 3, clamped integer knots, Cox–de Boor blend).
3. Ragdoll sufficiency: deer has no separate ragdoll hkx (skeleton.nif bhk + graph
   modifiers only) — confirm the same holds for draugr/werewolf, and that our converted
   bhk ragdolls satisfy the PoweredRagdoll modifiers (bone index arrays must match).
4. `animationsetdatasinglefile.txt` requirements for creatures without weapon-draw states
   — do minimal projects need an entry at all?
5. GNAM/BPTD (body part data) — is it mandatory on RACE, and what's the minimal valid
   BPTD (dismemberment targeting)? Check what vanilla creatures without dismemberment use.
6. Does the singlefile merge require CRC-hashed project names in its index (some
   community docs mention hashed dir entries)? Derivable from diffing the vanilla
   singlefile against the per-project sources.
7. Per-variant NIFZ handling: one RACE per CREA record vs shared race + multiple skin
   ARMOs for variants sharing a skeleton (wolf/dog). Skyrim precedent supports either.
8. Character controller dimensions (hkbCharacterData capsule) — generate from creature
   bounds; verify units against vanilla values.

---

## FO3/FNV creature clip naming

**Code:** `asset_convert/havok/hkx_behavior_falloutnv.py`

`classify_clips` flat-scans a creature folder for `.kf` files and matches
bare TES4 basenames (`idle`, `forward`, `turnleft`). FO3/FNV name and nest
them differently, so every FNV creature failed with
`ValueError: creature has no idle clip`.

Census over `export/FalloutNV.esm/meshes/creatures` (42 folders) against
Oblivion's 44:

| | FalloutNV | Oblivion |
|---|---|---|
| idle clip named `idle` | **1** | 43 |
| idle clip named `mtidle` | **39** | 0 |
| folders with a `locomotion/` subfolder | **24** | 0 |
| folders with an `idleanims/` subfolder | 35 | 42 |
| folders shipping no `.kf` at all | 2 | 0 |

Two conventions differ:

- **The `mt` prefix.** FO3/FNV write `mtidle`, `mtforward`, `mtturnleft`
  where Oblivion writes `idle`, `forward`, `turnleft`. Stripping `mt`
  recovers the TES4 name for every gait.
- **The `locomotion/` subfolder.** Gaits live there rather than flat; the flat
  scan never saw them. `idleanims/` is common to both and is read elsewhere.

Vanilla ships its own misspellings — `mtfoward.kf` (2 folders) and
`mtfastfoward.kf` (1) — which are aliased explicitly rather than pattern-matched.

The two clipless folders (`failedfevsubject`, `securitron`) have no animation
to convert and are a separate concern from naming.

**Aliases never overwrite.** `setdefault` means a folder already shipping the
bare TES4 name keeps it, so Oblivion's 44 folders are untouched.

---
