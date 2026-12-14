# asset_convert/collision/collision.py — Havok collision

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/collision/collision.py`, `asset_convert/collision/collision_constraints.py`, `asset_convert/collision/collision_winding.py`, `asset_convert/collision/collision_hulls.py`, `asset_convert/collision/collision_material.py`, `asset_convert/collision/collision_stairs.py`, `asset_convert/collision/collision_extract.py`, `asset_convert/collision/mopp.py`

## Inverted collision winding — "I fall through the floor" (SOLVED 2026-07-20; **rewritten 2026-08-20, see round 3 below**)
### <a id="packed-shape-vertex-scale"></a>A packed shape stores verts at 1/7 scale

`_offset_collision_shape_verts` must handle BOTH mesh shape types, and they
store vertices at DIFFERENT scales:

- `bhkNiTriStripsShape` — game units (x7 Havok units) -> add the offset as-is.
- `bhkPackedNiTriStripsShape` — 1/7 game units (Oblivion Havok units) -> the
  offset must be divided by 7 first.

Handling only the strips case silently dropped the offset for every
packed-shape mesh, leaving its collision centered on the origin while the
visual mesh sat elsewhere. Battlehorn's `stackstairsmid02b` is the case in
point: a `collisionStackBalconyMid02b` node at Z=+394.5 whose collision came
through at z[-332.8..332.8] instead of z[61.7..727.3] — the shape ends up half a
storey low, which on a stair/balcony wedge reads in-game as the collision being
flipped upside-down. Its sibling `stackbalconymid02.nif` has the identical node
offset but ships a `bhkNiTriStripsShape`, so it was always converted correctly
— the pair is the A/B that isolates the shape type as the discriminator.

<a id="inverted-collision-winding-i-fall"></a>
Falling through floors in Nehrim (worst in caves) that are solid in Oblivion. **Source-data corruption, not a conversion bug** — the converter faithfully reproduced broken input.

> **⚠ Read [round 3](#rewritten-2026-08-20-round-3--the-winding-is-authored-stop-inferring-it) before changing anything here.** Two claims in the sections below are now superseded: the repair is **no longer Nehrim-specific** (vanilla Oblivion has the same damage — `seisland.nif` ships 1480 inverted triangles, `meshes/rocks` measures 14.5%), and **"vanilla Oblivion is the control test for any detector" is FALSE**. The winding is recorded per-triangle in the NIF itself, so the primary repair no longer infers anything; the inferred steps described below still exist but are now gated to Morroblivion alone.
- **Symptom shape matters**: you fall through *half* a floor, not all of it. Collision is present, MOPP is clean, layer/material/orientation all correct.
- **Cause**: Nehrim re-exported collision as `bhkPackedNiTriStripsShape` (Oblivion ships `bhkNiTriStripsShape`). Flattening strips → triangle lists dropped the parity flip on odd-indexed triangles, so one half of every floor quad has reversed winding. **Havok mesh collision is single-sided** → a down-facing triangle is walked straight through from above.
  - `priorychapelinterior.nif` floor: Oblivion `(37,35,34)`+`(35,36,34)` both UP; Nehrim `(37,35,34)` UP + `(35,34,36)` **DOWN** (last two indices swapped). Floor area 719k → 359k, exactly half.
  - `rfrmfloor.nif` (fort/cave tileset, used in hundreds of cells): Oblivion `(0,1,2)`+`(1,3,2)` UP; Nehrim `(0,1,2)` UP + `(1,2,3)` DOWN.
- **Scale**: 1065/4485 Nehrim meshes vs 10/4199 vanilla Oblivion (~100×). Vanilla-Oblivion cleanliness is the control test for any detector here — if a scanner flags lots of Oblivion meshes, the scanner is wrong.
- **Fix**: `_repair_inverted_floors()` in `asset_convert/collision/collision.py`, called from `_rebuild_mesh_collision` after the body-transform bake (so triangles are in final orientation). Counter via `inverted_floor_flip_count()`.
- **Verify**: A/B a mesh with `_repair_inverted_floors` monkeypatched to a no-op and compare output hashes; count up/down near-horizontal faces in the decoded CMS (`asset_convert.collision.cms.decode_cms`) before/after.

### Rewritten 2026-08-20 (round 3) — the winding is AUTHORED; stop inferring it

Round 2 solved Nehrim but was gated per-plugin and off for vanilla, on the
premise that "vanilla Oblivion is authored correctly". **That premise is
false**, and the gate hid a signal that was in the file the whole time.

- **Vanilla Oblivion falls through its own floors.** `rocks/seisland/seisland.nif`
  (the Shivering Isles island, `STAT 00078C2C`, placed at scale 1.0 in two
  worldspaces) ships **1480 of 3590** collision triangles wound against their
  own recorded normal. Downward-raycast over its top surface: **538 walkable /
  432 fall-through**. Across `meshes/rocks`, **14.5%** of decidable floor faces
  are inverted in vanilla. The converter reproduced this faithfully — it was
  never a conversion bug, and the per-plugin gate meant it was never repaired.

- **THE AUTHORED INDICATOR: every collision triangle records the direction it is
  meant to face, independently of the winding that produces that facing.**

  | format | field |
  |---|---|
  | `hkPackedNiTriStripsData` | `triangles[i].normal` — one per triangle |
  | `NiTriStripsData` | `normals[]` — per **vertex**, averaged per face |

  A strip flatten reverses the winding and carries the stored normal through
  **unchanged**, so `dot(face_normal(tri), stored_normal) < 0` is the file
  stating which of its own triangles are damaged. No adjacency walk, no oracle
  mesh, no thresholds, and inert wherever the two already agree. On seIsland it
  identifies 1480 triangles — matching the 1487 the round-2 heuristic flips —
  and rewinding to it alone gives **970 walkable / 0 fall-through**.

  Cross-checked against the render-skin oracle (`collision_winding_truth.py`,
  which is independent of both winding and normals):

  | tree | authored normal agrees with render truth |
  |---|---|
  | Oblivion architecture | **98.6%** |
  | Nehrim architecture | **97.9%** |
  | Morroblivion `morro/i` | **60.0%** |

- **This is now STEP 0 and it is UNGATED.** `_shape_tri_normals()` extracts the
  normals index-aligned with `_shape_tri_soup` (**same degenerate-triangle
  filtering — edit the two together or normals bind to the wrong faces**), and
  `_repair_inverted_floors` applies them before consulting the toggle at all.

- **Steps 1-3 are INFERENCE and stay gated, because inference costs false
  positives.** Step 1 seeds each welded component from an arbitrary triangle and
  propagates that choice, so a component seeded inward inverts wholesale:
  `architecture/castle/leyawiin/leyawiincastle02.nif` is ONE `NiTriStripsData`
  block of 1849 triangles that welds into **40 disconnected components**; step 1
  flipped **274 of 284** triangles in one of them (96% — the tell that the seed
  was in the 4%) and cost **806 walkable raycast cells on a vanilla mesh**.
  Step 2 nearly caught it (visual vote 11:1 against, well past `_VIS_MARGIN`)
  but abstained: the component is not closed, and coverage was **137/284**,
  five short of the quorum. Measured over Oblivion architecture, step 1 alone
  takes 43 inverted faces to **103**.

- **Nehrim no longer needs the gate.** Its exporter left the normals intact, so
  step 0 alone does the job and the inference risk is not worth taking:

  | tree | raw | step 0 only (SHIPPED) |
  |---|---|---|
  | Nehrim dungeons | 46.07% inverted | **0.09%** |
  | Nehrim architecture | 24.17% | **0.70%** |

- **Morroblivion still needs it, and is the ONLY default member.** Its exporter
  rewrote each normal to match the winding it emitted, so both agree while both
  are wrong and step 0 has nothing to detect. `morro/i/inuhlaaluuroomuside.nif`:
  all 10 triangles score `dot = +1.0` over a floor (`z = -123`, under a ceiling
  at `z = +97`) you fall straight through. Across `morro/i` the authored normals
  change **0 of 5496** inverted faces; steps 1-3 take it to **20**.

- **⚠ MEASURING AN ENCLOSED MESH: a downward raycast sees the CEILING.** This
  cost two wrong conclusions in one session — that `inuhlaaluuroomuside` was
  unrepaired (it is repaired; its floor is simply under a roof) and that the
  round-2 docstring was stale (it is accurate). For a room, score the **lowest**
  surface, or use the render-skin oracle. Never read a top-down "fall-through"
  count on interior geometry.

- **Result, scored on the SHIPPED output against the source render skin:**

  | tree | raw | shipped |
  |---|---|---|
  | Oblivion rocks | 17.8% | **0.10%** |
  | Oblivion architecture | 0.81% | **0.43%** |
  | Oblivion dungeons | 0.10% | **0.10%** (inert) |
  | Nehrim dungeons | 46.07% | **0.09%** |
  | Nehrim architecture | 24.17% | **0.70%** |

  `leyawiincastle02` ships **847 walkable / 0 fall-through**, identical to its
  source — zero false positives.

- **Caveat on the numbers above.** The render-skin oracle shares its signal with
  step 2's `_component_visual_vote` (same coincidence rule, same constants), so
  scores for variants *containing step 2* are partly self-graded and read high.
  The step-0 figures do not depend on it — they come from reading normals
  directly out of the files. The oracle also has a documented thin-slab trap
  (chairs, benches, stairs), which is why Oblivion clutter/furniture measure
  ~9-12% "inverted" raw while `lowerclasschair01` and `lowerclassbench01` in
  fact have **0** triangles disagreeing with their normals.

### <a id="havok-material-crc"></a>Material values: enum index vs CRC

**Code:** `asset_convert/collision/collision_material.py`

Oblivion stores a havok material as a small enum index (0-31); Skyrim stores a
CRC of the material's name. Values ≤ 31 are therefore Oblivion indices and
anything larger is already a Skyrim CRC, which makes `convert_materials`
idempotent — safe to call on a partially converted tree.

`set_havok_material` assigns `it._value` directly instead of calling PyFFI's
`set_value()`. **`EnumBase.set_value` only logs a warning and RETURNS when the
value is not in its enum list**, and every Skyrim CRC is outside the
Oblivion-era list PyFFI matched at read time, so `set_value` would silently do
nothing. PyFFI also instantiates one enum item per read context, typed as
whichever variant matched the source version, which is why the write loops over
`_items` rather than touching a single field.

### <a id="winding-repair-steps"></a>The four steps, and what each one can see

**Code:** `asset_convert/collision/collision_winding.py`

> **⚠ Steps 1-3 below were REPLACED in round 4** by the render-mesh twin/nearest
> rule ([Morroblivion round 4](#morroblivion-collision-is-copied-render)), which
> scores 99.87% against the Morrowind oracle where these scored far worse and
> actively damaged correct input. `_orient_components`, `_component_sign`,
> `_repair_inverted_walkables` and the welding they needed are DELETED. The
> shipped steps are now **0 (authored normal, ungated)** and **the render-mesh
> repair (gated)**. The rest of this section is kept for the false-positive
> measurements, which still constrain any future detector.

| Step | Question it answers | Gated |
|---|---|---|
| 0 — authored normal | Does this triangle contradict its own recorded normal? | no |
| ~~1 — relative orientation~~ | ~~Do edge-neighbours traverse the shared edge in opposite directions?~~ | removed |
| ~~2 — absolute sign~~ | ~~Which way does this whole COMPONENT face?~~ | removed |
| ~~3 — walkable repair~~ | ~~Which way does this ONE floor triangle face?~~ | removed |
| render twin / nearest | Which render face is this collision face a copy of, or nearest to? | yes |

Step 1 is exact and threshold-free: two triangles sharing an edge are
consistently wound if and only if they traverse it in opposite directions, so a
breadth-first walk of the shared-edge graph settles a whole connected component
from whichever triangle it starts on. It undoes a dropped strip parity exactly
and is inert on correctly-wound input.

Step 2 supplies the absolute reference step 1 cannot: flipping every triangle
of a component is also self-consistent. A CLOSED component must enclose
positive volume; otherwise the render mesh decides, since the artist's visual
winding is correct by construction. The visual vote needs a quorum — at least
half the component's triangles must have seen a qualifying visual face. Every
false positive measured on already-correct vanilla collision came from a single
stray facet (typically the far skin of a thin slab: an altar top, a shelf, a
step tread) condemning a whole component. Where neither test is decisive the
component is left alone: a lone down-facing surface is a perfectly valid ceiling
or overhang, and flipping it would punch a new hole.

### <a id="morroblivion-collision-is-copied-render"></a>Morroblivion round 4 — the collision triangle IS a render triangle

**Measured against the Morrowind authored `RootCollisionNode`**, which is the
only ground truth for Morroblivion: 24 oracle-matched meshes, 12,882 collision
triangles matched to an oracle face by exact vertex set (5,948 of them, 46%,
wound against it).

The per-triangle fields say nothing. Every candidate scores at chance against
that key: `triangles[i].normal` (the round-3 signal) **53.8%** — it agrees with
the winding in all 12,882 cases, so step 0 is inert here; every `welding_info`
bit 50.2–53.8%; triangle-index parity 47.3/47.1; within-strip-run parity
46.9/47.6. Morroblivion's exporter recomputed the normal from the winding, so
the round-3 contradiction never exists.

**The authored signal is the RENDER mesh, matched by identity rather than
proximity.** Morroblivion built collision by copying render triangles, so:

1. **Twin** — the collision triangle's vertex set IS a render triangle's
   (quantized 0.02). That render face's winding is the answer. Resolves
   **9,700 / 12,882 (75%)** with **0 genuine errors**.
2. **Nearest surface** — otherwise the collision is an independent
   simplification; the parallel, projection-overlapping render face at least
   **vertex-set** distance decides. Resolves the remaining 3,181.

Combined: **99.868%** (17 genuine errors; 6 further mismatches are answer-key
artifacts where the oracle itself carries both windings on one vertex set).
21 of 24 files are perfect; 15 of the 17 errors are in `exubmutombu03`, whose
collision is a coarse remodel sharing no vertices with its render mesh.

Three measurement traps, each of which cost a wrong conclusion:

- **Node transforms must be applied to render vertices.** `NiTriShapeData`
  vertices are in the shape's own frame; collision is in the root's.
  `exuggu02` has 6 of 8 nodes translated, putting its render mesh at
  x[-797..-217] against collision at x[-284..295] — 254 of its 300 triangles
  read as unmatched until `get_transform(root)` is applied, then 300/300.
- **Area voting among coincident faces is wrong.** A large distant face at
  plane offset 0.0071 outweighs the exact coincident face at 0.0000. Switching
  the fallback from area vote to nearest-vertex-set took 41 errors to 22.
- **Proximity matching on centroids fails on coarse collision.** A 25–58 havok
  unit collision triangle's centroid is ~6.7 units from the nearest render
  centroid, against `_VIS_RADIUS` 0.30, so steps 2 and 3 abstain.

Do NOT reach for a census of vanilla or Morroblivion meshes to support a claim
here — collision-winding censuses over these trees have repeatedly produced
confident wrong answers (a vanilla-Skyrim sweep reporting ~47% down-facing
faces invites the conclusion that winding is irrelevant, which the oracle
disproves). The oracle is the only admissible evidence.

### <a id="round-4b-the-rule-must-abstain"></a>Round 4b — the rule MUST be able to abstain

Round 4 as first shipped broke `inuaru08` (a cave arch): source raycasts **0
fall-through**, the shipped output **152**. It had no abstain path, so on a
coarse shell far from any render skin it flipped 30 triangles on what were
coin flips — the two nearest candidates sat **within 1 unit of each other
pointing opposite ways** (t8: dist 164.2 align -0.998 vs 165.1 align +0.999).
Only 3 of its 48 horizontal faces are decidable at all by the directional skin
test; 45 have no evidence.

Three additions:

- **Directional slab gate** (`_wrong_side_of_slab`) — a skin may only decide a
  face it could BE: an up-facing face by a skin at or above it, a down-facing
  face by one at or below. This is the rule `collision_winding_truth.py`
  already documents as the THIN-SLAB TRAP; round 4 simply failed to carry it
  over. These are thin PLANKS, so both skins are real surfaces a thickness
  apart, and raw proximity picks between them at random.
- **Consensus abstain** (`_CONSENSUS_MARGIN` 0.05) — when the candidates within
  5% of the nearest disagree, return None and leave the source winding alone.
- **`_SLAB_EPS` IS IN GAME UNITS, AND THIS CODE IS IN HAVOK UNITS.** The 0.005
  slack was copied from `collision_winding_truth.py`, which works in game
  units; the repair works in havok units (7x smaller), so the tolerance meant
  to absorb float noise was effectively ZERO. The gate then rejected the truly
  coincident skins 1.6-3.8 units below a near-flat face and left only a face
  **7x further away** to decide it unopposed — `inuaru09` lost 3 cells to
  exactly that. At **1.0 game unit** it is right, and fixing it improved BOTH
  metrics at once: oracle wrong **20 -> 12**, cells lost **22 -> 18**, gained
  518 -> 527. It also dissolved an apparent tradeoff (dz 8 vs 10) that was
  never real — raising dz had only been compensating for the broken gate.
- **Absolute slab thickness** (`_MAX_SLAB_DZ`, 8 game units) — a plank is
  THIN, so a skin further than this along z is a different surface even when
  it is on the side the directional test wants. `exuvelothiustriderportu01`
  lost 87 of 96 standable cells to a skin 46 units above it: its authored
  oracle stands at z 66.9 with 196 cells, the repair put it at z -138.3 with
  12. Measured over `morro`, 8 beats both 10 (88 lost) and uncapped (94).
- **Relative distance cap** (`_MAX_MATCH_WIDTHS` 2.0) — a winner further than
  two of the collision triangle's own mean edge lengths is a DIFFERENT
  surface. Relative, not absolute, so it scales from a 26-unit plank to a
  1000-unit floor slab. On `morro/i` by raycast this removes every regression:
  standable cells **lost 105 -> 0**, net **+288 -> +393**, keeping all 393
  gains.

Result: `inuaru08`/`09`/`10` lose **0 standable cells**, and the oracle key
wrong answers go **41 -> 12** (81 abstaining). Over 60 `morro` meshes,
standable cells **lost 138 -> 18, gained 527, net +509**, regressing files
13 -> 6. Abstaining is the right trade: a wrong flip is a hole in the floor,
an abstention is the source winding, which is mostly right.

### <a id="round-4c-the-render-mesh-can-be-wrong-too"></a>Round 4c — the render mesh is not always an oracle

Checking the SHIPPED files (not a simulation) found two more, both invisible
to the oracle key because the key only covers 24 meshes:

- **`inuvelothismalludju01` lost all 62 standable cells.** Its render mesh has
  **0 up-facing and 40 down-facing** horizontal triangles — the visible
  geometry is itself wound backwards, so it cannot be the orientation oracle.
  64 of its 129 collision faces twin-match a render face pointing the opposite
  way, and the twin rule dutifully inverted a floor that was correct.
  `_render_states_a_floor` now refuses a render mesh with no up-facing floor
  at all. Across the whole oracle corpus every mesh has real up-faces (lowest
  ratio 0.05, `furnucomushelfu01`), so this is categorical, not a threshold.
- **`inudweuend00uexp`'s "196 of 196 lost" was a MEASUREMENT bug**, not a
  pipeline one: source and shipped are identical (2 triangles, normal
  (0,-1,0), a vertical wall). The probe counted vertical faces as floors
  because `-0.0 <= 0`. A standable-cell probe must require a real upward
  slope (`n[2] > 0.05`), not merely a non-negative one.

**Ranking candidates by |dz| instead of vertex distance is WORSE** — tried
because the arch family's bad winners sat at dz +6.93 while a dz +1.27 face
pointed the other way. Measured: cells lost **26 vs 18**, net +491 vs +509,
abstentions 154 vs 81, oracle unchanged at 12 bad. Rejected; whole-triangle
vertex distance stays.

**Not every "lost" cell is a defect.** `inumusewerucapu02` loses all 31 of
its standable cells, and that is CORRECT: its authored Morrowind collision
has 0 up-faces and 0 standable cells of its own — a sewer cap is a ceiling.
Check the oracle before treating a loss as a regression. The `inuaru*` arch
family is the opposite case: 18 cells lost of 653 with **0 gained**, so the
repair has nothing to offer there and every flip is neutral or harmful; they
are the regression fixture in `TestWindingRepairNeverRemovesFloor`.

**What the cap does NOT fix**: `barracks01` (FNV) stays at -117 net. Its
collision triangles are over 1000 units across against a 6423-triangle render
mesh, so two triangle-widths is a huge allowance and the cap never binds; its
15 bad up-face flips are decided by render faces 469-739 units away that all
agree with each other, so the consensus check passes too. Left as measured
rather than tuned away with an absolute threshold, which would cost the
Morroblivion gains. FNV overall is still net **+288**.

**FO3/FNV get the same rules** — no special case. The first FNV numbers said
otherwise (0 -> 150) but were measured with a scorer that CALLS
`_nearest_says_inverted`, so adding the slab gate moved the instrument and the
before/after were not comparable across runs (the "before" itself shifted
815 -> 728). Re-measured two ways, gated wins on both: residual inversions
**137 vs 150**, and by raycast — which shares no code with the repair —
**146 standable cells lost vs 205**. Score a winding change with a raycast,
never with the repair's own predicate.

**A raycast probe must ignore down-facing faces.** Taking the highest hit of
any orientation counts a legitimate underside sitting above the walkway as a
fall-through, which reported the ramp as 900/900 broken when it was correct.
The engine's question is "descending from above, is there an up-facing face to
land on?". With that fixed, the repaired ramp's walkable surface is
z -379.7..-132.3 over 900 cells — **identical to the authored Morrowind
collision**, while the Morroblivion source floats ~145 units above its own
visible ramp (render walkable z -384.0..-30.2).

**Scope.** The render-mesh repair sits behind the same `winding_fix_enabled()`
gate the removed steps 1-3 did, and `WINDING_FIX_DEFAULT_PLUGINS` holds only
`morrowind_ob`, so it is unreachable for Oblivion, Nehrim, Morrowind (native
mode) and plugin ESPs — measured per plugin, flips 0 for each. Those keep step
0 alone, which is what took Nehrim dungeons 2710 inverted -> 14. FO3/FNV still
reach it through `is_fallout_source()`.

**It supersedes step 0 where it reaches a verdict**, because a normal the
Morroblivion exporter recomputed from the winding is not evidence, while the
render face the collision was copied from is. Step 0 still runs first and is
the whole repair when the gate is off or the node has no render geometry.

Re-measured on the PRODUCTION soups (`_shape_tri_soup` +
`_bake_body_transform_into_tris` + `_visual_tri_soup`, i.e. the exact inputs
`repair_inverted_floors` receives): **3,092 / 3,106 correct (99.55%), 0
undecided**, same failure set. (That figure predates round 4b; the shipped
rule scores 20 wrong on the oracle key with 96 abstaining.)

**Score a winding change by RAYCAST, not by the repair's own predicate.** The
first FNV numbers here were measured with a scorer that calls
`_nearest_says_inverted`, so each rule change moved the instrument and the
before/after were not comparable between runs — the "before" itself drifted
815 -> 728 -> 630. The standable-cell raycast in `walk2.py` shares no code
with the repair and is the metric that matched the user's in-game report.

### <a id="round-4d-a-face-under-a-floor-faces-up"></a>Round 4d — a face under a floor faces up

User report: at the Prospector Saloon in Goodsprings, "the porch floor lets
you fall through, so you have a lip that you have to jump over".

The porch deck is two collision triangles at z 8384. Triangle 262 faces up and
263 faces down, in the FNV source and in our output alike; FNV collides both
sides, so it never mattered there. The render plank has its top skin at 8387
facing up and its underside at 8382 facing down. The slab gate lets each skin
decide only the faces on its own side, so a down-facing face finds the
underside 2 units below it and is judged correct. Inside a plank, nearest-skin
accepts either winding, so this face could never be flipped.

The rule is `_floor_says_inverted`, run after the twin match and before
nearest-skin. A flat face (|n.z| ≥ 0.5) faces up when an up-facing render face
covers its centroid in XY, anywhere from `_SLAB_EPS` below it to
`_MAX_SLAB_DZ` above. That surface is stood on from above, and Skyrim
collides one side only. An underside skin is not required. A down-facing skin
alone (a ceiling) decides nothing here, and neither does a skin further away
than a plank's thickness.

**Centroid coverage, not any overlap.** Mere overlap flipped the whole of a
large face that a small skin touched at one corner. In `barracks02int`, a face
at z 144 turned up over 64 cells where the only render floor is at 59. Over
the barracks and Goodsprings meshes, overlap scored 30,164 cells gained and
64 lost; centroid scored 29,869 gained and 0 lost.

Measured with the real converter and a standable-cell raycast. The raycast
counts cells whose highest up-facing collision face lies within 16 units of
the highest up-facing render face. It ignores down-facing faces and shares no
code with the repair.

| Goodsprings (33 meshes) | before | after |
|---|---|---|
| mixed up/down edge pairs (`collision_winding.py --converted`) | 71 in 12 meshes | 36 in 7 |
| down-facing flat collision area | 4,510,359 | 1,048,973 |
| standable cells (of 175,965) | 158,169 | 165,198 (lost 0) |

`barracks01` is the mesh the round-4c notes left at net −117. It goes from
4,640 standable cells to 17,907 of 18,028. `barracks02` goes from 16,257 to
25,830, and the barracks set as a whole loses 0 cells.

Wider sample: novac (39 meshes) plus the first 60 of noso, megaton and
wasteland. Of 2,002,287 cells, 1,384,349 were standable before and 1,463,777
after: 79,710 gained, 282 "lost".

The losses are a limit of the probe, not holes. In the three worst meshes
(`firingrangeawning01` 87, `novachouse02shell` 69, `novac_motel` 23), the
floor's up-facing face is still under every lost cell. What changed is a roof
or awning face overhead, now facing up; the probe scores only the highest
up-facing face, so those cells count as lost. The overhead face sits 200+
units above the floor, over head height.

**Open: it may help Oblivion too (unmeasured).** The rule lives in the
render-mesh repair, which runs only for FO3/FNV and `morrowind_ob`. Oblivion,
Nehrim and native Morrowind get step 0 alone, which reads the authored
per-triangle normal. That covers most of it: Oblivion architecture measured
1.16% inverted, and step 0 took Nehrim dungeons 2,710 → 14.

Vanilla Oblivion is not clean, though:

- `seisland.nif` has 553 mixed pairs;
- 14.5% of the decidable floor faces in `meshes/rocks` are genuinely inverted.

A face whose winding AND stored normal both point down passes step 0
unchanged, and this rule would catch it when a walkable render skin covers
it. To decide, run the same before/after standable-cell raycast on Oblivion
`rocks`, `architecture` and `dungeons` with `TESCONV_COLLISION_WINDING_FIX=1`.
Add Oblivion to `WINDING_FIX_DEFAULT_PLUGINS` only if it gains cells and loses
none. The scratch harness (convert a folder with the real converter; score two
trees by downward raycast, ignoring down-facing faces) is described above.

### <a id="coplanar-neighbours-agree"></a>Round 4e — coplanar neighbours agree

User report: New Vegas's `WoodPlanksGroup01` (`000039D0`) drops the player,
first bridging the broken overpass outside Primm (`001568A5`), then on the
second floor of the NCR Correctional Facility administration (`0008DEAE`).
Its collision is one closed box, 6 units thick, over a render mesh of several
separate planks with gaps between them. On the top face, triangle 2 faced up
and triangle 3 faced down, with the same shape on the bottom face. Every rule
above abstained on triangle 3: its centre, (-24.6, 67.1), lies in a gap
between render planks, so no up-facing skin covers it and nearest-skin finds
no consistent match. Half of the plank was open from above. The earlier look at
this plank checked the box's shape, placement and MOPP, not the winding of
each triangle.

`_spread_to_coplanar` runs after the render verdicts. A face they leave
undecided takes its winding from its edge neighbours in the same plane:
normals within `COPLANAR_DOT` (0.999) either way, the same plane offset, and
the two faces on opposite sides of their shared edge. A face folded back
over its neighbour is a two-sided sheet, not a continuing surface. All
decided coplanar neighbours must agree, or the face stays undecided, and a
decision spreads across the plane until nothing changes.

Measured with the real converter on 287 New Vegas meshes (Goodsprings,
`clutter/junk`, Primm, Novac, NCR): 996 faces newly decided, 404 of them
flipped, and no face whose decided neighbours disagreed. Goodsprings' mixed
up/down edge pairs (`collision_winding.py --converted`) went from 36 to 31,
with no mesh getting worse. The pairs left are faces the render mesh itself
decided both ways, which this rule does not override. Navmesh extraction
classifies by `abs(nz)`, so no walkable output and no cache version changed.

### <a id="the-render-oracles-grids"></a>The render oracle's grids: the same verdicts, a fraction of the work (2026-10-10)

The nearest and floor rules each scanned every render face for every
collision face without a twin: on `nv_noso_ranchhouse03.nif`, 1,383,880
nearest tests and 1,312,300 floor tests, when 50,378 (3.6%) and 3,598
(0.27%) could matter. `RenderOracle` builds the render side once per body,
on first use: the faces, the twin index, and two grids with the median
face width as cell edge. Each rule is handed only the faces that could
decide it, in face order:

- **Nearest:** faces whose centre lies within
  `(_MAX_MATCH_WIDTHS * width * (1 + _CONSENSUS_MARGIN) + 1e-9) / 3`.
  This is exact. A face's vertex-set distance is at least three times its
  centre distance (the sum of corner distances is at least the length of
  their sum, which is three times the centre offset). A face further than
  that bound is beyond the match cap and beyond the consensus margin of any
  nearest within the cap, so it can neither win nor break a tie. A query
  spanning more cells than are occupied reads every cell instead.
- **Floor:** up-facing faces whose footprint box (grown by
  `_REACH_SLACK` of a cell) holds the point. A face that covers the point
  lies in its box, and any covering face gives the same verdict. Faces
  spanning over `_WIDE_CELLS` cells are offered to every query.
- **Shared:** `repaired_mesh_soup` builds one oracle and hands it to both
  `repair_inverted_floors` and `two_sided_floors`. FO3/FNV meshes had
  rebuilt the faces and twin index, then run the floor rule a second time.
  Both functions still take a plain triangle list.

**Measured.** Every call's inputs and results were recorded with the old
code, then replayed through old and new (scratch harness, all cores):

| Sample | Calls | Results differing | CPU old → new |
|---|---|---|---|
| FNV, the FO4 spike block's 389 meshes | 1,040 | 0 | 161 s → 25 s (6.4x) |
| Oblivion, 400 architecture and dungeon meshes, repair forced on | 439 | 0 | 796 s → 55 s (14.5x) |

`nv_noso_ranchhouse03.nif` converts (FO4) in 0.37 s instead of 1.18 s. The
FO4 spike block's 389 meshes convert on all cores in 16.1 s instead of
25.7 s, every mesh byte-identical after Elric. The Morrowind fixtures
(`test_solid_source_stays_solid`, Tamriel Data) were not run here, since
their exports are not on this machine.

## Constrained objects: chains, swinging traps, gates, trigger phantoms (2026-07-15)
<a id="constrained-objects-chains-swinging-traps"></a>
Besides the non-T rotation root cause above, the "chains/traps look right but never move when touched/grabbed" cluster had four more independent causes, all in `asset_convert/collision/collision.py`:
1. **Constraint max_friction**: Oblivion ships 3.0 (limited hinge) / 10.0 (ragdoll); in Skyrim that much joint friction locks the joint solid. Vanilla Skyrim prop constraints use **0.01** (desecratedimperial.nif ragdolls, spitpot hinges, tavern signs). Clamp >0.5 → 0.01 in BOTH `_fix_limited_hinge` AND `_fix_ragdoll` (the sign fix originally only covered limited hinge — chains use ragdoll constraints).
2. **Collision-filter layer remap** (`_remap_world_filter`): Oblivion layers 0-18 equal Skyrim's, but 19+ diverge and Oblivion authored world props on ragdoll bone layers (cellchain01 anchor = 42 OL_L_FOOT → Skyrim PATHPICK = raycast-only, NO collision). Body-part layers 33-57 → 10 SKYL_PROPS (vanilla trapmace links' layer); pick layers shift +15; stairs 19→31, char controller 20→30, avoid box 21→34.
3. **Filter flags/part byte + group must be zeroed** on world objects: Oblivion chains ship 0x80|partnum ("Linked Group" bit 7 + biped part); vanilla Skyrim constrained props ship 0 and rely on runtime per-reference group assignment. Biped part numbers only mean anything on layer 8/32/33.
4. **Oblivion MO_SYS_KEYFRAMED (6) is a THREE-WAY split** (this took three in-game test rounds to get right — both simpler rules made things worse):
   - node driven by animation (`_node_is_animated`: sequence controlled-blocks, NiMultiTargetTransformController extra targets, or a transform controller on the node) → Skyrim KEYFRAMED (ms 4, quality 1, collObj 137, node flag |0x80, **mass forced to 0**). Gate leaves (mass=100, no constraints, Open/Close sequences) — treating gates as dynamic made them "fall off their hinges" (they have NO hinge constraints; they swing by animation). **The mass-0 forcing is mandatory**: a keyframed body with non-zero mass is an active simulated island, so physics overwrites the animated transform every step and the object never visibly moves even though the sequence plays normally (vanilla: 11/11 keyframed bodies are mass 0). See "A keyframed body MUST have mass 0" above.
   - mass>0 AND owns a constraint → DYNAMIC. Oblivion marks entire swinging traps keyframed ("Unyielding=1" links) because ITS engine holds traps rigid until the trap script enables havok; Skyrim's trapmace01 ships the same links DYNAMIC (ms 3, quality 4). Keyframing them = trap welded solid.
   - everything else (constrained-island anchors cellchain01/cellChainMiddle mass=100, unyielding props) → STATIC with mass forced to 0. Vanilla chain/noose/trap anchors are ALWAYS static mass-0 bodies (NooseRopePiece01 root, trapmace Base01), NEVER keyframed — a keyframed body with anim flags on a non-animated object flips the engine into the baked path and the whole compound (all its dynamic children included) acts welded solid.
- **Trigger phantoms are SUPPORTED by Skyrim** — do NOT strip `bhkSPCollisionObject`/`bhkSimpleShapePhantom`: vanilla ships 31 under meshes/traps alone (tripwire, pressure plates, bear trap), always collObj flags=129 + layer 12 TRIGGER. Convert the inner shape (×0.1 + material) and keep. Stripping them killed every Oblivion trigger volume (tripwire never fired).
- <a id="phantom-collision-objects"></a>**`bhkPCollisionObject` takes the same path** (`PHANTOM_COLLISION_OBJECTS`): a `bhkSimpleShapePhantom` body is kept, any other phantom is dropped. It used to fall through to the rigid-body code, which crashed on `rb.translation`. The only phantom of another kind in either Fallout master is `bhkAabbPhantom`, on Fallout 3's five `meshes/temp/stairs*.nif` STATs (none in New Vegas). There it is the mesh's only collision: an AABB overlap volume with no shape and no solid surface, and pyffi reads its body as 15 unknown ints, so there is nothing to scale. Dropping it leaves the stairs exactly as solid as the source: not at all.
- Vanilla reference meshes: `traps/macetrap/trapmace01.nif` (swinging mace analogue), `traps/tripwire/traptripwire01.nif`, `clutter/woodfires/spitpot*.nif` (hinge), `clutter/deadsoldiers/desecratedimperial.nif` (prop ragdoll constraints).
- Debug tool: `python tools/nif/havok_constraint_dump.py <nif|dir>` prints per-body filter (layer/flags/group), inertia, motion/quality, damping, and full constraint descriptors (pivots/axes/limits/friction) — the scene-tree analyzers hide all of this.

## NIF bhkMultiSphereShape (dead in Skyrim, fixed 2026-07-05)
<a id="nif-bhkmultisphereshape"></a>
- **0 of 17,216 vanilla Skyrim meshes ship bhkMultiSphereShape** (deprecated Havok path). The only Oblivion source that has one is `clutter\magesguild\apparatusalembicnovice.nif`, and shipping it converted CRASHES SSE at cell load (Anvil Mages Guild) with no crash log. Vanilla expresses the same thing as ConvexTransform+Sphere children in a list shape (`clutter\kitchen\woodenladle01.nif`).
- `_expand_multisphere()` in collision.py expands it: each sphere → a `bhkSphereShape` (radius ×0.1) wrapped in a `bhkConvexTransformShape` (identity rotation, sphere center ×0.1 in the 4th column, 4th matrix row all zeros incl. m_44 — matches vanilla). 1 sphere → bare wrapper, N → bhkListShape. `_convert_shape`'s bhkListShape branch now FLATTENS a nested list produced by the expansion (a list shape has no transform of its own so flattening is safe; vanilla never nests list shapes).

## FO3 bhkConvexListShape (no class in Skyrim, 2026-09-28, unconfirmed in game)
<a id="convex-list-shapes"></a>

**Code:** `collision._convert_shape`, `collision_hulls.list_shape_over`

`bhkConvexListShape` has no RTTI in SkyrimSE 1.6.1170, so the engine cannot
construct it (`tools/validate/nif_block_type_audit.py`). A mesh that carries
one fails to load, and the game draws its red missing-model marker in its
place. Nothing converted the block, so it passed through unchanged. 51 of
Fallout3.esm's 11,148 converted meshes had one, none in FalloutNV.esm. They
include the kid's party hat `PartyHatGO.nif` (three sit on the diner counter
at the birthday party, the red mark by Andy), `VDoor01.nif`,
`OperatingLight01.nif` and the Megaton walkway ramps. It holds a list of
convex shapes, as `bhkListShape` does, so it is rebuilt as one over the same
pieces, keeping its material. The list branch then converts each piece.

## Constraint descriptor conversion
<a id="constraint-descriptors"></a>

**Code:** `asset_convert/collision/collision_constraints.py`

Oblivion's constraint descriptors are missing fields Skyrim's Havok 2010
layout requires. PyFFI leaves them zero, which ships a degenerate or singular
basis, so each joint kind needs its own derivation.

### <a id="plain-hinge-promotion"></a>Plain hinges are ILLEGAL in a ragdoll — promote to limited hinge

A `bhkHingeConstraint` on a ragdoll body crashes SSE at actor Load3D
(2026-09-07, the FalloutNV sentry turret). Read out of the GOG/AE exe:
the ragdoll attach (id 63792) calls `hkpConstraintUtils::convertToPowered`
(id 62885, `0xb04e80`), which dispatches on the constraint data's `getType()`
and accepts **only type 2 (limited hinge) and type 7 (ragdoll)** — the
`0xb04ebb`/`0xb04ec4` compares. Every other type takes the error path, which
emits

    Cannot convert constraint "<name>" to a powered constraint.
    Only limited hinges and ragdoll constraints can be powered.
    Constraint\Bilateral\hkpConstraintUtils.cpp

and returns **NULL** (`0xb04faa xor eax,eax`). The caller stores that in `rdi`
(`0xb34443`) and immediately calls `hkReferencedObject::removeReference`
(id 57011) on it **unguarded** at `0xb34459`, so `rcx = 0` and the crash lands
on `cmp word ptr [rcx+8], 0` — id `57011+0x6`, returning to `63792+0x4EE`.
Note the sibling call at `0xb344ea` guards the same call with `test rbx,rbx`;
this one does not.

The crash is therefore about the joint's TYPE, not its geometry (the turret's
hinge has fully populated axes and pivots) and not the tree order (its tree is
a clean chain: 4 bodies, bare root, each joint to the previous body).

**Census.** 50 vanilla actor skeletons carry 853 ragdoll constraints: 453
`bhkRagdollConstraint` + 400 `bhkLimitedHingeConstraint` and **zero** plain
hinges. Skyrim never ships one in a ragdoll. Ours had 3 of 5,006 across 296
rigs, all FalloutNV: `sentryturret`, `minisentryturret`, `zaxeye`.

**Fix** (`promote_plain_hinge`, applied from `_chosen_joints` so it runs on
exactly the joints the shared `plan_ragdoll_tree` keeps): rewrite the block as
a `bhkLimitedHingeConstraint` with limits ±pi. The seven frame vectors are
common to both descriptors, so it is a field copy; `_fix_limited_hinge` then
derives the B-side perpendicular as for any other limited hinge. ±pi is a full
circle, which is the free rotation a plain hinge means — the joint binds only
at the wrap point, which a corpse never reaches under the motor.

The hkx side already did this implicitly: `_joint_info` has no `plain_hinge`
branch, so a plain hinge fell through to the `else` and got ±pi limits inside
an `hkpLimitedHingeConstraintData`. That made the two files disagree on the
joint's type while the ENGINE USES THE NIF's copy (it overwrites hkx
`constraint[i-1]` with NIF `B[j-1]`), so the well-formed hkx constraint was
discarded and the illegal NIF one converted. `plain_hinge` is now deleted as a
kind: a plain hinge classifies as `hinge` everywhere, with the limits carried
in the descriptor.

## <a id="nested-and-multiple-collision"></a>Nested and multiple collision

**Code:** `asset_convert/collision/collision.py` (`collision_owner`,
`hoist_collision`), `asset_convert/nif/nif_converter.py`
(`_hoist_root_collision`), `asset_convert/collision/collision_falloutnv.py`
(`merge_static_parts`)

Skyrim reads the `bhkCollisionObject` on the root BSFadeNode. Oblivion and
FO3/FNV meshes hang collision off child NiNodes, sometimes several and
sometimes several levels down. `hoist_collision()` moves ONE of them, the
first `collision_owner()` finds depth-first, onto the root; any others stay
on their own nodes. For an FO3/FNV source, `merge_static_parts()` runs first
and, when every collision part is a fixed packed body, merges them all into
one root body instead.

<a id="every-collision-owner"></a>**The animation gate checks the node the
hoist will move.** `_hoist_root_collision` skips the hoist when that node is
moved by animation, so a swinging part keeps its collision on the node its
animation drives. The gate used to run its own search, reverse depth-first,
while the hoist searched forward. Where the two met different owners the gate
approved a still frame and the hoist then moved the moving leaf's collision
onto the static root: the leaf swung open and its collision stayed shut.
Census of every exported mesh with two or more collision owners, one of them
animated (unconstrained): the hoist took an animated owner past a still check
in 14 Oblivion meshes (the five `ruininteriors/doors` gates, `rfswitch01`,
`arfloorsmasher01`, `obturretbig01`, `obminetrap01`, the siege crawler
activator, the Kvatch `postsmash01`/`woodpilecrumble01`, `blackwoodpump02`, a
citadel ground plate), 12 Nehrim and 22 FalloutNV (`nv_fencepickburntgate01`,
the vault sliding doors, office doors, `junkdoor`, `vendortrunk01`). Both now
call `collision_owner()`. The reverse case also changes: 17 Oblivion, 10
Nehrim and 14 FalloutNV meshes (torture cages, display cases, door frames,
fridges) where the old gate hit a moving part first and skipped the whole mesh
now hoist their first, still part, as the 40 Oblivion meshes whose two searches
already agreed on a still part always did.

<a id="nested-owner-transform"></a>**A nested owner carries its whole
transform relative to the root** (`_frame_in_root`). The hoist baked only the
owner's own local transform, so an owner under a moved parent lost that
parent's offset. `ctorturecage01`'s wall sits on `wall02` (z -296.7) under
`chain01` (z -798.1): hoisted, its collision landed 798 units above the cage.
`arwelkydcage01`'s cage collision sat at z -93..1 while the cage hangs at
-522..-428. A direct child is still baked from its own node, so its output is
byte-identical; only a nested owner under a moved ancestor changes. Census:
30 Oblivion, 33 Nehrim and 19 FalloutNV meshes have one; the animated ones
and creature skeletons never reach the hoist.

**The extractor applies a body's own transform** (`collision_extract._body_transform`).
It placed a body by its node chain only, on the assumption that conversion
folds every `bhkRigidBodyT` into the shape. That holds for CMS, which
`_bake_body_transform_into_tris` folds and demotes to a plain body, but not
for convex hulls and primitives, which keep the transform on the body. So
every hoisted non-CMS body with an offset reached the navmesh at its owner's
origin: the hoisted cage wall extracted at z -6..222 while the converted file
holds it at -1100..-873. The body transform now applies before the node
chain; a CMS body carries none, so its extraction is unchanged. The fix bumped
`COLLISION_SCHEMA_VERSION` to 7 (`TESCOL10`).

## <a id="collision-extraction-scale"></a>Collision extraction scale

**Code:** `asset_convert/collision/collision_extract.py`

`extract_nif_collision()` runs on CONVERTED meshes, where every shape already
sits in the same units: `collision.py` multiplies primitive vertices, box
half-extents, sphere/capsule radii and `bhkConvexTransformShape` translation
columns by `_HAVOK_SCALE` (0.1) on write, and `decode_cms()` returns havok
units divided by 7. Both therefore reach game units through the same factor,
`70.0` (7 game-per-havok / 0.1), so `CMS_TO_GAME == PRIM_TO_GAME`.

`PRIM_TO_GAME` was previously `10.0`, the factor correct for a TES4 SOURCE
mesh, whose primitives are plain havok units. Against converted output that
extracted every primitive shape exactly 7x too small, so navmesh generation
saw a collision body far inside the render geometry and walked straight
through it. Measured on `furniture/middleclass/middletable02.nif`
(`bhkListShape` of a box plus two convex hulls): render geometry spans
+/-57 units, extracted collision spanned +/-8.11, a collision/geometry size
ratio of 0.141 on x, 0.146 on y, 0.143 on z. The three sibling tables
(`middletable05/06/08`), which convert to `bhkCompressedMeshShape` and so take
the CMS path, measured 0.997-1.010 on the same test and were never affected.
2,327 meshes under `output/Oblivion.esm/meshes/tes4` carry a primitive
collision shape and were all extracted undersized.

<a id="body-placement"></a>**A rigid body is placed at its OWNING NODE's world transform** (`collision_from_data`, `_body_placements`). The extractor read every `bhkRigidBody` out of `data.blocks` and emitted its triangles in the body's own frame, on the stated assumption that conversion moves collision to the root node. That holds for most meshes but not all: `tes4/dungeons/chargen/prisonsecretwall01.nif` keeps its two boxes on the child nodes `bed` (translation 12.8, 170.0, -125.8) and `wall` (-61.6, 214.7, -64.0), so both were emitted ~200u from where they belong -- a phantom 171x94x227u box at the mesh origin that the navmesh then built against, while IN GAME the collision sits correctly because the engine honours the node chain. The walk accumulates rotation, uniform scale and translation per node and records a placer only for a chain that is not the identity, so the common root-mounted body pays nothing. The shape's own transform is already baked in by `_primitive_tris` / `decode_cms` and is not re-applied.

<a id="transparent-layer"></a>**Layer 3 (OL_TRANSPARENT) is invisible collision and blocks actors** (`_PATHING_LAYERS`). The extractor drops a body whose layer is not on that whitelist, and layer 3 was left off along with clutter, biped and trigger. But transparent is the layer Oblivion's invisible walls and walkways are authored on: `dungeons/misc/collisionbox01.nif` (STAT `CollisionBox01`) is a single `bhkBoxShape` on layer 3, and in Nehrim's `SchattenrufMinePart02` a long pathgrid edge runs over placed `CollisionBox01` references. With the layer dropped the box extracted to nothing and the navmesh never saw the floor the pathgrid was authored on. It is now whitelisted and the box yields 4 walkable + 8 blocking triangles. The conversion keeps the layer (Skyrim's layer 3 is also L_TRANSPARENT), so the converted mesh reads the same. The fix bumped `COLLISION_SCHEMA_VERSION` to 6 (`TESCOL09`); `tools/navmesh/rescan_mesh_caches.py` refreshes existing caches without an import.

## <a id="keyless-transform-stubs"></a>Keyless transform stubs must not count as animation

**Code:** `asset_convert/collision/collision_anim.py` (`node_transform_is_animated`)

Oblivion's exporter writes a `NiTransformController` entry into the `Idle`
sequence for the root and `NonAccum` node of nearly every mesh, whether or not
the node ever moves. On a static the entry's `NiTransformInterpolator` has
`data = None` -- no rotation, translation or scale keys at all -- so it only
restates the node's fixed base transform.

`_hoist_root_collision` skipped any mesh whose root owned a
`NiControllerManager`, which those stubs guarantee. The collision then stayed
on the child `NonAccum` node instead of moving to the root, where Skyrim
expects a static's `bhkCollisionObject` (vanilla `candlehornfloor01.nif` puts
it on the root `BSFadeNode`).

Measured over 500 source NIFs that keep collision on a child node: 13 carry
REAL transform keys (a correct skip), 6 are keyless stubs (a wrong skip), and
28 have no transform entry at all. In converted output, 21 of 400 meshes
(5%) kept collision on a child while their body was not keyframed.

`ctrapswingmacelong01.nif` is the case that proves the test must be the KEYS
and not the entry: its transform interpolators are keyless stubs too, because
the mace swings on a `bhkRagdollConstraint` rather than an animation. It stays
unhoisted through the separate `has_constraints` gate, not this one.

This was found while chasing the Bosmora Temple doorway CTD but did NOT cause
it; the cause is float32-collinear triangles.

<a id="every-collision-owner"></a>**The gate checks every collision owner,
not one.** A door can keep a still frame and a moving leaf, each with its own
collision. New Vegas's picket gate (`nv_fencepickburntgate01`) has `BPosts`
(fixed) and `BGate` (keyframed, swung by `Open`/`Close`). The gate used to
check only the first owner its search met, the posts, and found them still.
`hoist_collision` searches in a different order and moved `BGate`'s collision
onto the root. The mesh then swung open while its collision stayed shut
("the animation plays but you can't walk through"). Now any animated owner
leaves every collision where the source put it. Over the New Vegas export,
42 meshes had a still owner found first and a moving one elsewhere: vault
sliding doors, office doors, road gates, the junk door, the Protectron pod,
windmills. Oblivion has 54 of 9,459: the Oblivion bridge ruin gates, tower
switches and gate latches, the torture cages, the big turret, the siege
crawler.

## <a id="keyframed-velocity-caps"></a>Keyframed doors need the UNLIMITED velocity cap

**Code:** `asset_convert/collision/collision.py` (keyframed branch of `_convert_collision`)

A keyframed body is moved by the engine, not the solver, so vanilla removes the
solver's velocity ceiling on it: `max_linear_velocity` and
`max_angular_velocity` are both `1000002.0`.

Census of `references/Skyrim Meshes/meshes` (2000 NIFs, 78 keyframed bodies):
every one of the 37 CLAMPED bodies (104.4 / 31.57) is a `bhkCapsuleShape` in a
`skeleton.nif` -- an actor ragdoll bone. Every non-skeleton keyframed body --
`wrcastledoor01`, `shouseintdoor01`, `ruinsmediumdoor01`, `dweptndoor01`,
`riftenrwdoorspecial01`, `spatiogate01`, `rtmercerramp01`,
`trapstonepressureplate01` and the rest -- uses `1000002.0`. There is no
vanilla door with 104.4.

Our keyframed branch wrote the ragdoll pair onto everything, so 0 of the
converted doors carried the unlimited cap: `inumhudooru02`, `inuciudooru01`,
`exusudoorudouble`, `inumhujaildooru01` and ~30 more all shipped 104.4.

The skeleton case is handled separately in `_convert_blend_collision`, which is
why the door branch can take the unlimited pair unconditionally.

## <a id="stairs-material"></a>Stepped stairs need the stairs material on their treads

**Code:** `asset_convert/collision/collision_stairs.py`, `_shape_tri_soup` / `cms_builder.build_cms_collision` (per-triangle materials)

**Symptom:** Oblivion stairs, and Morroblivion's stepped stairs, are not smoothly
walkable by the player or NPCs; Morrowind.esm stairs are.

**Mechanism.** A Skyrim MATT record has a `Stair Material` flag (FNAM bit 0).
The CK wiki: it "allows proper IK movement when walking up or down stair
collision. (Note: Failing to do this will result in stuttering)". The CK names
the lookup `bhkUtilFunctions::GetMaterialIsStairs()`. Oblivion's own character
controller climbed steps without any marker, so its authors never set one.

**Vanilla does one of two things** (census of the 75 `*stair*` NIFs under
`references/Skyrim Meshes/meshes/architecture`):

- stepped collision with a stairs material on the treads (`hhstairs01`: 24u
  rises, all StairsStone; `walkwaystairs*`, `rtcanalsstairs01`,
  `whintstairs01`). Stairs material sits on 6.95M u² of flat treads.
- a ramp with a plain material (`sovintstairsmain01/02`, `wrcastlestairs01`,
  `wrpondstairs01/02`).

Stairs material on a ramp is also legal: `mrkdocksideplatforms03stairs` is a 40°
StairsStone ramp. Do not strip it.

**What we shipped.**

- Oblivion: **150 of 155** `*stair*` NIFs carry no stairs material and no
  OL_STAIRS layer, and their collision is stepped (`castlestairs01`: 12-13u
  rises, HAV_MAT_STONE). Stepped + plain = the stutter.
- Morroblivion: 27 of 78 `*stair*` NIFs are stepped, 19 of those with no stairs
  material (`exutustair*`, `exuimpuwallustairs*`, `inudaeuhallulstair*`). Their
  Morrowind.esm originals (`ex_t_stair_01`, `ex_imp_wall_stairs_01`,
  `in_dae_hall_l_stairs_01`) are RAMPS, which is why Morrowind.esm works. The
  Morroblivion ramps are the same ramps and material as Morrowind's.
- Every packed shape lost its per-sub-shape materials: `_shape_tri_soup` took
  `sub_shapes[0]` for the whole shape and the CMS held one material
  (`inucustairuplainutallu01`: source parts 24/9/0/12 all shipped StairsWood).

**Fix.** Triangles keep their own sub-shape's material (the CMS carries one
chunk material per distinct value, and a chunk or big tri indexes it, as
vanilla does: `wrjorvaskr01` big tris index 0 of [Wood, StairsStone]).
`cms_builder.build_cms_collision` then runs `stairs_materials`, so every static
CMS the converter writes (TES4 mesh collision, Morrowind render-geometry
collision, SpeedTree) gets it. It switches the treads of every stepped flight
to the stairs variant of their material, using TES4's own enum pairing
(i → i + 15):

- a tread is up-facing triangles tilted < 10°, joined when they touch and sit
  < 4u apart in height (a nosing lip, a rug);
- two treads are one step apart when they rise 4-48u (Morroblivion's
  `exutustairu01` rises 31-44u), sit no farther apart horizontally than 8u plus
  the rise (a riser at 45° or steeper: `exutustairu90ulushort`'s chamfered
  risers leave 28-32u between 32u steps), and share at most half
  the smaller tread's footprint. Overlap is summed per TREAD, not per
  triangle: a shelf board is a quad split on its diagonal, and the halves of
  two stacked boards touch along it without overlapping;
- a flight needs at least two inner treads (a step both below and above), so
  a bed's mattress-pillow-headboard (one inner) is not one;
- only treads up to twice the flight's median inner tread are tagged, which
  leaves a room floor or a wide landing at a flight's foot or head plain;
- the RISERS are tagged too: every non-level face whose height lies within
  one step of the flight (± 4u), within 8u of one of its treads and within
  8u plus the rise of the other (a chamfered step's riser sits a rise from
  the lower tread). The steps onto the floor above and below count. Vanilla
  does the same: on the 43 vanilla stair NIFs with stairs treads, short
  (≤ 40u) vertical faces carry 3.17M u² of stairs material against 1.63M
  plain, and pure stair pieces (`hhstairs01`, `whintstairs01`,
  `rttempleplazastairs01`, `skyhaventmpextplatstairmid01`) have no plain
  riser at all. Tagging treads alone made `anvilhousemcinterior02`'s lower
  flight easier but the player still caught on the steps in-game; tagging the
  risers as well cured it (confirmed in-game).
- the two ENDS of a flight are tagged too. Tagging only what lies between two
  treads of one mesh left the first and last step hard to climb, worst for
  NPCs (fixed, confirmed in-game):
  - the first riser climbs from a floor another mesh owns, so no step band
    covered it (`arstairs01` -1→19, `stackstairsmid01` -63→-52,
    `bravilintstair01` -111→-91). Faces up to 48u below any tread and within
    8u of it are now tagged. Vanilla pure stair pieces tag the same faces
    (`whintstairs01`, `rifrmsmsecondfloorstair01`: floor→first tread riser is
    stairs);
  - the landing above the top tread is left plain by the twice-the-median
    rule, so the edge a climber steps over last was plain. Landing triangles
    within 8u plus the rise of the top tread are now tagged. Vanilla puts a
    stairs strip on the landing edge (`rtdockstairsturn01`: ~2,350u² of
    stairs on otherwise plain landings) or tags the whole landing
    (`whintstairs01`, 27,525u²). Tagging is per triangle, so a landing made of
    a few big triangles is tagged whole (`stackstairsmid01`: 162,452u²).

  Why a plain face there matters: the CK's `bhkCharacterController::IsStep`
  returns true at once when the contacted triangle's material is stairs, and
  otherwise falls back to its raycast step test, the path that stutters.

Measured on converted output: every flight in `castlestairs01`,
`bravilintstair01`, `stackstairsmid01`, `kvatchspiralstair01`, `arstairs01`,
`exutustairu01`, `exuimpuwallustairsu01`, `inudaeuhallulustairsu01` and vanilla
`hhstairs01` / `walkwaystairs8` is tagged; the Morrowind-style ramp
`inutustairsustrtu256` and Oblivion's authored ramp `rfwstairs01` get nothing.
In `furniture/` (142 NIFs) only `middlebrewersteps01` (real steps),
`middlechair04/05` and `middledesk01` are tagged. After a rebuild, 90 of the
101 stepped `*stair*` NIFs in Oblivion, 26 of 27 in Morroblivion and 2 of 4 in
Morrowind.esm carry the stairs material. The misses are two-step pieces (one
inner tread, the same shape as a bed) and the Telvanni pod stair, whose 4u
rises make it a ramp. The Anvil interiors (76 NIFs) tag only their
built-in staircases, at 0.00-0.02 s per mesh.
