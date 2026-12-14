# asset_convert/speedtree/spt_generator.py - SpeedTree conversion

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/speedtree/spt_generator.py`, `asset_convert/speedtree/spt_engine_geom.py`, `asset_convert/speedtree/spt_parser.py`, `tools/disasm/oblivion_disasm.py`

## Contents

- [3. VERIFIED: the parser is correct](#3)
- [5. DEFECTS in spt_generator.py (measured, 139 Oblivion.esm SPTs)](#5-defects-sptgeneratorpy)
- [6f. The branch builder — 0x7925b0](#6f-branch-builder-0x7925b0)
- [6g. The leaf system — parser + placement](#6g-leaf-system-parser-placement)
- [6i. 🛑 PARSER BUG FOUND: section 7000 is a COUNT, not a bare marker](#6i-parser-bug)
- [6l. 🛑 Position-along-branch is ARC-LENGTH PARAMETRIC, not index-linear (0x78f720)](#6l-position-along-branch-arc)
- [6n. 🛑 THE RING LOOP — seg_pack warps ring spacing (ACTIONABLE)](#6n-ring-loop-segpack-warps)
- [6p. 🛑 THE REAL BEND CODE — FOUND (0x793206 → 0x78f160 → 0x78edd0)](#6p-real-bend-code)
- [6q. 🛑 THE COMPLETE GRAVITY BEND MODEL — CLOSED](#6q-complete-gravity-bend-model)
- [6r. Implemented so far (2026-08-21) — ENGINE-DERIVED ONLY](#6r)
- [6s. 🛑 FLARES — FULLY RECOVERED (0x791e80, 0x78f2c0, 0x790138)](#6s-flares-fully-recovered)
- [6t. 🛑 LEAF MAP RECORD + CARD SIZE — RECOVERED](#6t-leaf-map-record-card)
- [6u. 🛑 LEAF MAP SELECTION IS UNIFORM — blossom sections are DEAD](#6u-leaf-map-selection-uniform)
- [6w. 🛑 LEAF ORIENTATION — RECOVERED (0x79a301-0x79a36c)](#6w-leaf-orientation-recovered)

**Goal**: reproduce an Oblivion tree's geometry exactly as the engine builds it,
minus the leaf BILLBOARDS (camera-facing quads, impossible in Skyrim — we
substitute crossed quads). Everything else — trunk, branches, leaf placement,
UVs, LOD — should be a faithful port of the engine's own algorithm, not a
heuristic fitted to billboard renders.

**Ground truth is `Oblivion.exe`**, which statically links SpeedTreeRT 4.x with
symbols intact. This outranks `references/spttools-master/FORMAT` (a
reverse-engineered GPL doc), the CAD notes, and ck-cmd. Where they disagree,
the exe wins.

> **The billboard renders are NOT ground truth for geometry.** They are a 2D
> projection, and the current generator was already fitted to them by image
> comparison — so an image A/B can never reveal a 3D structural error. Use the
> exe. (This supersedes the "ALWAYS compare against the billboards" advice in
> [nif_conversion_notes.md](asset_convert_nif.md).)

---

## 3. VERIFIED: the parser is correct
<a id="3"></a>

### 3.1 Per-level 6000–6017 block — exact match

Level parser at **`0x7a7900`**, reached from the 1016 container (`0x7a4190`)
which loops `call 0x7a7900` once per level:

```
007a79be  call 0x78eb40           ; section id
007a79c5  add  eax, 0xffffe890    ; -6000
007a79ca  cmp  eax, 0x11          ; 18 entries (6000..6017)
007a79cd  ja   0x7a7c68
007a79d3  jmp  dword ptr [eax*4 + 0x7a7cbc]
```

Jump table at `0x7a7cbc` decodes to **exactly 6000–6017 in order**:

| sid | handler | sid | handler |
|---|---|---|---|
| 6000 | `0x7a79da` | 6009 | `0x7a7b98` |
| 6001 | `0x7a7a0a` | 6010 | `0x7a7ba7` |
| 6002 | `0x7a7a3a` | 6011 | `0x7a7bb6` |
| 6003 | `0x7a7a6a` | 6012 | `0x7a7bc2` |
| 6004 | `0x7a7aca` | 6013 | `0x7a7bce` |
| 6005 | `0x7a7afa` | 6014 | `0x7a7bda` |
| 6006 | `0x7a7b2a` | 6015 | `0x7a7be6` |
| 6007 | `0x7a7b5a` | 6016 | `0x7a7c11` |
| 6008 | `0x7a7b8a` | 6017 | `0x7a7a9a` |

Field types + struct offsets confirmed by reading the handlers:

| sid | code | type | level-struct offset |
|---|---|---|---|
| 6008 cross_segments | `call 0x78eb40; mov [edi], eax` | int32 | `+0x00` |
| 6009 length_segments | `call 0x78eb40; mov [edi+4], eax` | int32 | `+0x04` |
| 6010 child_first | `call 0x78eb10; fstp [edi+8]` | float | `+0x08` |
| 6011 child_last | `call 0x78eb10; fstp [edi+0xc]` | float | `+0x0c` |
| 6012 child_freq | `call 0x78eb10; fstp [edi+0x10]` | float | `+0x10` |
| 6013 u_tile | `call 0x78eb10; fstp [edi+0x14]` | float | `+0x14` |
| 6014 v_tile | `call 0x78eb10; fstp [edi+0x18]` | float | `+0x18` |
| 6015/6016 u_abs/v_abs | byte path | byte | — |
| 6000-6007, 6017 | `call 0x7909d0` (intstring) | BezierSpline | — |

Each level object is allocated with `push 0x74; call malloc` at `0x7a792d` —
**level struct is 0x74 = 116 bytes**.

**Conclusion: `spt_parser.py` matches the engine on the entire 6xxx block.**

## 5. DEFECTS in `spt_generator.py` (measured, 139 Oblivion.esm SPTs)
<a id="5-defects-sptgeneratorpy"></a>

Ranked by effect on silhouette / distribution.

### Finding A — level-1 stem cap destroys conifer silhouette (WORST)

`MAX_STEMS_PER_LEVEL = {1: 64, 2: 260, 3: 320}`
([spt_generator.py:90](../../asset_convert/speedtree/spt_generator.py#L90)).

**31/139 trees exceed the level-1 cap; 53/117 exceed level 2; 6/6 exceed level 3.**
Level 1 IS the silhouette on a conifer (many short whorled boughs):

| tree | authored boughs | kept |
|---|---|---|
| treejuniper01 | 240 | **27%** |
| treewhitepinefree | 212 | **30%** |
| treewhitepineyoung / _fa | 180 | **36%** |
| treescotchpineforest / _snow | 154 | **42%** |
| treeeasthemlock / _fa / _snow | 154 | **42%** |
| treewhitepineforest / _fa / _snow | 140 | **46%** |

Median tree authors only 31 boughs and is unaffected — this is concentrated
damage on exactly the species whose shape is bough-count-defined.

### Finding C — Placement Distance applied at a random azimuth

Leaves-level 6004 (Placement/Distance) IS read
([spt_generator.py:771](../../asset_convert/speedtree/spt_generator.py#L771)) but offsets the
card at `rng.uniform(0, 2pi)` around the twig, so it puffs symmetrically rather
than directionally.

**Downgraded in importance by the Finding B revision.** Since leaves already sit
further out than their branches on every measured tree, a symmetric puff is not
what is starving the crown edge. Worth matching to the engine for fidelity, but
it is not the silhouette defect it looked like — and note the engine's own leaf
orientation is *also* a random draw (§6g), so symmetric scatter may well be
correct behaviour.

### Finding D — leaf window silently clamped off the twig base

`lx0 = np.clip(carrier_lv.child_first, 0.02, 0.95)`
([spt_generator.py:731](../../asset_convert/speedtree/spt_generator.py#L731)).
**4 of 7 sampled trees author `child_first = 0.00`** (white pine, quaking
aspen, willow, azalea) and get 0.02. `lx1 = max(lx1, lx0+0.05)` is a second
unauthored widening of narrow windows.

### Finding E — golden-angle azimuth has NO basis in the engine

`golden = pi*(3-sqrt(5))`, used as `az = golden*ci + rng.uniform(-0.35,0.35)`
([spt_generator.py:582](../../asset_convert/speedtree/spt_generator.py#L582),
[:638](../../asset_convert/speedtree/spt_generator.py#L638)).

Scanned the whole binary for the phyllotaxis constants:

| constant (f32) | occurrences in Oblivion.exe |
|---|---|
| golden angle 2.39996 rad | **0** |
| 137.5077° | **0** |
| golden ratio 1.61803 | **0** |

SpeedTree places children by **seeded RNG** (`0x7a24f0`), not a deterministic
spiral. Our spiral imposes a regular helical rhythm the engine never produces.

### Finding F — `cnt = max(cnt, 4)` fabricates foliage

[spt_generator.py:789](../../asset_convert/speedtree/spt_generator.py#L789) forces ≥4 leaf
attachments per carrier even when `child_freq * stored_length` rounds to 0.
dbush03 generates 2.2× its authored leaf count as a result.

### Finding G — authored fields read but never applied

| field | set in | consequence |
|---|---|---|
| `size_variance` (2007) | **132/139** (median 10) | every instance of a tree type is identically sized; the engine varies them (ck-cmd passes `fVariance`) |
| `orientation_var` (4002) | **138/139** (median 0.20) | used, but scaled by an invented `*90.0` at [spt_generator.py:1093](../../asset_convert/speedtree/spt_generator.py#L1093); spec says percent |
| `seg_pack` (16002) | **80/139** | vertex packing along length ignored |
| `blossom_depth` (3001) | **57/139** | blossom depth rule unimplemented |

Confirmed **unused in all 139 vanilla trees** (safe to keep ignoring, but must
be handled for third-party plugins): `gen_dist` (26007), `gen_depth` (26008),
`hang` (72005), `rotate` (72006), `use_mesh` (72001), `floor_*` (27002-27006),
`fork_*` (26009-26012), `gnarl` (26021), `rough_amount` (26004),
`v_offset`/`u_offset` (50010/50017), `first_visible_level` (29002),
`orientation_angle` (74002), fronds (13xxx/14xxx).

> **Floor (27000) matters**: our crown-floor percentile heuristic
> ([spt_generator.py:934-956](../../asset_convert/speedtree/spt_generator.py#L934-L956))
> duplicates an authored mechanism that **0/139 vanilla trees enable**. The
> authored answer is "no floor" — so that cull removes foliage Oblivion keeps.

### Finding H — leaf-collision mode 2 modelled as poisson-disk thinning

[spt_generator.py:837-868](../../asset_convert/speedtree/spt_generator.py#L837-L868) affects
**124/139 trees** (mode 2; 15 are mode 1). Blue-noise spacing is not what the
engine does — it prunes leaves that intersect geometry. Tolerance (3007)
median 0.32, range 0.00–0.60.

### NON-defects (checked, do not "fix")

- **Radius-profile `*1.05` monotone clamp**
  ([spt_generator.py:404](../../asset_convert/speedtree/spt_generator.py#L404)): every
  sampled `radius_profile` (6006) is monotone-decreasing (max increase negative
  on all 7 trees), so the clamp never fires. Not a defect.
- **Segment caps** `_CROSS_CAP`/`_RING_CAP`: mostly already under the caps.
  Only real clips are cottonwood L0 cross 20→16 and L1 length 13→10.
- **`4006` vs `4005*Size`**: deriving from 4005 is correct. Scope correction —
  the doc says "~15 shrubs"; measured **202/465 leaf maps** disagree.
- **Bark seam duplication, v_dds = 1 − v_tga flip**: both confirmed correct
  (the flip by ck-cmd's `SetTextureFlip(true)`).

---

## 6f. The branch builder — `0x7925b0`
<a id="6f-branch-builder-0x7925b0"></a>

`0x7925b0` (5200 bytes) is the branch generation routine (it encloses the child
spawn site `0x793664` found above). Structure recovered so far:

- `0x792639` → `call 0x791870` when level index == 0 (trunk special-case).
- `0x792665`: level params fetched as `levels[idx]` from the vector at
  `0xb429e0` — 4-byte pointer stride.
- `0x7926a3`, `0x7926e5`, `0x7926f9`: repeated
  `Evaluate(curve_at [esi+NN], position)` calls — the per-child shape draws.
  Curve offsets seen on the level object: **`+0x54`, `+0x60`, `+0x6c`**.
- `0x7926ce`: azimuth `uniform(-180, +180)` (see §6c).
- `0x7935e2`: `Seed(counter + 3)` — **per-branch reseed**, then child position
  `uniform(child_first, child_last)`.
- Global RNG instance `0xb429c9`; a separate spline-local RNG at `0xb4295d`.

Level-object curve offsets still need to be matched to section ids (6000-6007,
6017). The three seen (`+0x54/+0x60/+0x6c`, stride 12) suggest curve objects are
inlined 12 bytes apart (lo/hi/variance), i.e. the level struct embeds the
splines rather than pointing at them.

### 🛑 RESOLVED: `count = child_freq * stored_length` — WE ARE ALREADY CORRECT

The units are now reconciled, and the answer kills the "port the engine
formula" plan. The key is that **the same ratio appears in two places**:

```
R = [esp+0x68] / [esp+0x108]

bark V, when v_abs == 0:   v     = R * v_tile     ; 0x7927a4-0x7927af
child count:              count = freq * R        ; 0x793559-0x793567
                                   (fld freq; fdiv [0x108]; fmul [0x68])
```

The bark-V rule is **already verified against real trees** (dogwood trunk
12 x 0.8 stored = 9.6 repeats, landing square texels against its U density —
recorded in `nif_conversion_notes.md` and reconfirmed from the engine in the
Bark UV section below). That rule is stated as *"v_abs=0 means the repeat count
scales with the stem's STORED length."*

Therefore **R is the stem's stored (pre-scale) length**:
- `[esp+0x68]` = the stem's absolute/world length
- `[esp+0x108]` = arg1 = the randomised tree size
- `R = world_length / size = stored_length`

So the engine computes:

```
count = child_freq * stored_length
```

which is **exactly** what `spt_generator.py` already does:

```python
cnt = parent_lv.child_freq * pstem.stored_length   # spt_generator.py:595
```

**There is no `/D` normalization and no recursive density falloff to port.**
The `w + t*(1-w)` blend at `0x79387a` propagates the *size* argument down the
recursion (so nested levels normalize against a size that drifts toward 1.0);
it is not a count attenuator. My earlier framing of it as a "density falloff"
was wrong twice over — first with D=1.0 (provably a no-op), then as a count
mechanism (it is a units divisor).

**Consequence: Finding A cannot be fixed by porting the count formula.** Our
counts already match the engine. The gap is purely the artificial
`MAX_STEMS_PER_LEVEL` ceiling clamping a correct count. Removing/raising that
cap is a budget decision, NOT an algorithm port — there is no engine-verified
alternative rule waiting to be implemented.

`size_variance` (2007) remains genuinely unimplemented and engine-verified
(it feeds `[esp+0x108]`), but note it *cancels* out of the count entirely —
its real effect is on absolute geometry scale, not on branch counts.

## 6g. The leaf system — parser + placement
<a id="6g-leaf-system-parser-placement"></a>

### Leaf card size — `0x79a25b`–`0x79a2a6`

```
size  = map[idx].f_1c * [esi+0x10] * 0.5      ; 0.5 = f64 @ 0xa2faa0
size  = size * map[idx].f_20
[esi+0x14] = size
```
then an orientation draw:
```
[esi+0x1c] = RandomRange(map[idx].f_24, map[idx].f_28)
```
i.e. **the leaf's orientation is a uniform draw between two authored per-map
bounds**, not a `±(var*90°)` tilt as we currently model it
([spt_generator.py:1093](../../asset_convert/speedtree/spt_generator.py#L1093)).

Then, at `0x79a348`:
```
if (leaf_index & 1)  orientation *= -1.0     ; f64 -1.0 @ 0xa3d360
```
**Alternating leaves are MIRRORED.** Odd-indexed leaves get their orientation
negated — a cheap way to break up repetition that our generator (which draws a
fresh `rng.uniform` yaw per card) does not reproduce. Finally:
```
[esi+0x20] = [esp+0x34] * [esi+0x10]         ; a second size-scaled term
```

Two more constants pinned while here:
- `0xa3ddd8` = **255.0** — the vertex-color byte scale.
- `0xb2b714` = **6.28318548 (2π)** — the bark-U wrap factor used at `0x7927bb`
  when `u_abs == 0`, i.e. `u = u_tile * run * 2π`. This is the circumference
  term in the bark UV rule.

## 6i. 🛑 PARSER BUG FOUND: section 7000 is a COUNT, not a bare marker
<a id="6i-parser-bug"></a>

**2 of 636 exported SPTs fail to parse today** — both Nehrim:

```
export\Nehrim.esm\meshes\trees\tree1.spt      : unknown section 4 at offset 4846
export\Nehrim.esm\meshes\trees\treetest4.spt  : unknown section 2 at offset 5379
```

`spt_parser.py` lists `7000`/`7001` in `_MARKERS` (payload-less). **The engine
reads an int32 immediately after 7000.** At `0x7a42d0` (the handler the main
loop calls when it sees `cmp eax, 0x1b58` = 7000 at `0x7a4fe6`):

```
007a430f  call 0x78eb40                  ; read_int32()
007a4314  mov  [esi+0xc0], eax           ; = number of billboard-leaf groups
...                                       ; then loop that many times:
007a43d0  cmp  eax, 0x1b5a               ; 7002 = group begin
007a43e2  cmp  eax, 0x1b5b               ; 7003 = group end
007a43f0  cmp  eax, 0x1b5c               ; 7004 = billboard leaf -> 0x7a8250
007a4488  cmp  eax, 0x1b59               ; 7001 = block end
```

Hex confirmation from `tree1.spt` at offset 4842:
```
581b0000 04000000 5a1b0000 5c1b0000 5e1b0000 ...
  7000       4       7002     7004     7006
```
The `4` is the group count — our parser reads it as a section id and dies.

## 6l. 🛑 Position-along-branch is ARC-LENGTH PARAMETRIC, not index-linear (`0x78f720`)
<a id="6l-position-along-branch-arc"></a>

This is the most important structural finding for placement fidelity.

After drawing `x = uniform(child_first, child_last)`, the engine does **not**
map `x` onto the ring array by simple index scaling. It calls a bracket search:

```
0078f720  cmp  [ecx+0x18], 0            ; ring array base
0078f724  je   ret
0078f726  cmp  [ecx+0x1c], 2            ; ring count; needs >= 2
0078f72a  jl   ret
          edi = base + 0x88             ; = &ring[1].param
0078f752  fld  [edi]                    ; ring[i+1].param
0078f754  fcomp st(1)                   ; compare against x
0078f758  test ah, 0x41                 ; while (ring[i+1].param <= x)
0078f75d  add  edx, 1
0078f760  add  edi, 0x48                ;   advance one ring (stride 0x48 = 72)
          ...
0078f76c  [ebx]   = index               ; OUT: bracketing ring index
0078f777  fsub [ecx+eax*8+0x40]         ; x - ring[i].param
0078f785  fsub [eax+0x40]               ; ring[i+1].param - ring[i].param
0078f788  fdivp
0078f78a  [ebx+4] = frac                ; OUT: fraction within that segment
```

`0x88 − 0x40 = 0x48` = exactly one stride, confirming **field `+0x40` of each
72-byte ring is that ring's cumulative parameter**, and the search returns
`(segment_index, fraction_within_segment)`.

### …but we are ALREADY equivalent here — measured, NOT a defect

My first reading of this was that our index-linear interpolation
(`fi = x * (len(points)-1)` at
[spt_generator.py:764](../../asset_convert/speedtree/spt_generator.py#L764) and
[:626](../../asset_convert/speedtree/spt_generator.py#L626)) would drift from the engine's
arc-length parametrisation on curved stems. **That is wrong.**

`_grow_stem` advances by a **fixed step**:
```python
seg = world_len / n_rings        # spt_generator.py:311
...
p = p + d * seg                  # spt_generator.py:394
```
Every ring is therefore already equally spaced *in arc length*, so index-linear
and arc-length-parametric mappings are the same function.

Measured over reconstructed trunks for 7 trees (cottonwood, willow, sugar
maple, white pine, deadbush, azalea, quaking aspen), sampling 201 positions
each: **max drift 0.00%, mean 0.00%** of branch length. Zero on every tree.

**Not a defect. Do not "fix" it.** The one caveat: if `seg_pack` (16002) or
`seg_keep_*` (26005/26006) are ever implemented — they control non-uniform ring
packing and are set in 80/139 trees — then the two parametrisations diverge and
the bracket search above becomes the correct model. Until then this is settled.

## 6n. 🛑 THE RING LOOP — `seg_pack` warps ring spacing (ACTIONABLE)
<a id="6n-ring-loop-segpack-warps"></a>

The per-ring loop of the branch builder starts at `0x792f20`:

```
00792f24  fild [esp+0x48]              ; i   (ring index)
00792f28  mov  ecx, [eax+0x1c]
00792f2b  sub  ecx, 1                  ; n-1
00792f32  fidiv [esp+0x1c]             ; i / (n-1)
00792f45  fld  [esi+0x24]              ; seg_pack  (section 16002)
00792f54  call 0x985b70                ; CRT pow()
                                       ; t = pow(i/(n-1), seg_pack)
00792f61  mov  ecx, [esi+0x68]         ; 6006 radius_profile
00792f7e  call 0x784210                ; Evaluate(radius_profile, ...)
00792f83  fmul [esp+0x6c]              ;   * base radius
00792f87  fstp [ebp+0x18]              ;   -> ring radius
00792f8a  mov  ecx, [esi+0x5c]         ; 6003 flex_profile
00792f95  call 0x784210                ; Evaluate(flex_profile, t)
00792f9a  fmul [esp+0x80]              ;   * flexibility  (from 0x792734)
```

**Section 16002 storage confirmed**: the flare-block parser writes it at
`0x7a2cfe` — `fstp [eax+0x24]` — the exact slot the `pow` exponent reads.
(The block is a chained `cmp eax, 0x3e82…0x3e8c` = 16002…16012 at
`0x7a2cc4`–`0x7a2ed6`.)

### Why this matters for silhouette and branch shape

`t` feeds **both** the radius profile (6006) and the flexibility profile
(6003). So `seg_pack` simultaneously controls:

1. **Where the stem tapers** — a high pack keeps the base thick far up the
   limb, then narrows sharply.
2. **Where the stem bends** — flex_profile gates the gravity response along
   the stem, so packing shifts the bend toward the tip.

Our `_grow_stem` uses a **uniform** `t = i / n_rings`
([spt_generator.py:357](../../asset_convert/speedtree/spt_generator.py#L357)) and ignores
`seg_pack` entirely. On the 23% of levels that author it, both the taper
profile and the bend distribution are placed at the wrong points along the
limb.

**This is the first engine-verified, directly actionable branch-shape defect
found.** It is a small, contained change (one exponent in the ring parameter),
it is authored data rather than a heuristic, and it affects taper and curvature
together.

Related but NOT yet decoded: `seg_keep_length` (26005) / `seg_keep_cross`
(26006) also modulate tessellation and are read by our parser but unused.

## 6p. 🛑 THE REAL BEND CODE — FOUND (`0x793206` → `0x78f160` → `0x78edd0`)
<a id="6p-real-bend-code"></a>

Located by following the flexibility product instead of the argument block.

### The SECOND bend term — DISTURBANCE (`0x793248`-`0x793280`)

Immediately after the angle-profile rotation, the loop runs a second,
independent rotation driven by **6000 disturbance** (`[esi+0x50]`, offset
verified §3.1):

```
0x793248  mov  ecx, [esi+0x50]      ; 6000 DISTURBANCE
0x79324f  call 0x784370             ; d1 = EvaluateVar(disturbance, <param>)
0x793254  mov  ecx, [esi+0x50]      ; same curve again
0x79325b  fld  [esp+0x50]           ; the ring parameter t
0x793263  call 0x784370             ; d2 = EvaluateVar(disturbance, t)
                                    ;      param verified = E-176 = the
                                    ;      pow(seg_pack) ring parameter
0x793280  call 0x78ef60(d1, d2)     ; TWO-ANGLE rotation, both in DEGREES
```

`0x78ef60` divides by `57.2957802` and takes `sin`/`cos` of **two** angles —
a two-axis (yaw+pitch style) deflection, not a single-plane bend.

`0x784370` is a **variance-aware** spline evaluator: like `0x784210` it ends in
`RandomRange` (`0x78ea00`), so each disturbance sample carries its own random
draw. Two *separate* draws (`d1`, `d2`) per ring give the deflection a
direction as well as a magnitude.

This is the engine's disturbance model: **two independent variance-carrying
samples of curve 6000 per ring, applied as a two-angle rotation**. Our
generator instead uses a single deterministic sine "snake" with a per-stem
random phase ([spt_generator.py:346-350](../../asset_convert/speedtree/spt_generator.py#L346-L350)),
which is a different construction.

## 6q. 🛑 THE COMPLETE GRAVITY BEND MODEL — CLOSED
<a id="6q-complete-gravity-bend-model"></a>

All slots resolved with a real **esp tracker** (`tools/disasm/oblivion_disasm.py
--esp`), not per-block hand counting. That matters: the branch builder
addresses the same frame slot with different `[esp+N]` offsets depending on how
many pushes are live, and the earlier per-block naming produced wrong
identifications twice.

Frame-entry-relative (E) addresses:

| write site | operand | E-rel | meaning |
|---|---|---|---|
| `0x792704` | `fstp [esp+0x84]` | **E−124** | GRAVITY, `Evaluate(6001)` |
| `0x79273c` | `fstp [esp+0x80]` | E−128 | FLEXIBILITY, `Evaluate(6002)` |
| `0x792fab` | `fstp [esp+0x38]` | E−200 | `flex_profile(t) * flexibility` |
| `0x793194` | `fstp [esp+0x98]` | E−108 | axis.x |
| `0x7930cb` | `fstp [esp+0x28]` | **E−216** | `theta_deg` |
| `0x7930f5` | `fstp [esp+0x20]` | **E−224** | torque falloff |

and the three reads in the angle product all resolve cleanly:

| read site | operand | E-rel | resolves to |
|---|---|---|---|
| `0x7931ff` | `fmul [esp+0x94]` | **E−124** | **GRAVITY** ✔ |
| `0x793206` | `fmul [esp+0x38]` | **E−216** | **theta_deg** |
| `0x79320a` | `fmul [esp+0x30]` | **E−224** | **torque falloff** |

### What each piece means

- **`axis = dir × (0,0,-1)`** — the horizontal axis perpendicular to the stem.
  Rotating about it tilts the limb toward or away from the ground. The
  reference vector `(0,0,-1)` is the global at `0xb2b724`-`0xb2b72c`
  (components read as 0, 0, −1); all three cross-product terms verified
  individually.
- **`torque = 1 - |theta - 90|/90`** — the classic gravity moment: **1 when the
  limb is horizontal, 0 when it points straight up or straight down.** Note it
  is a **LINEAR falloff in degrees**, not the `sin(theta)` our generator uses
  ([spt_generator.py:369-376](../../asset_convert/speedtree/spt_generator.py#L369-L376)).
- **`theta_deg`** appears as a *second*, independent factor — so the bend scales
  with the angle from the pole **and** with the torque falloff.
- **Everything is in DEGREES**; `0x78f160` divides by 57.2957802 internally.

### Consequences for `spt_generator.py`

1. `GRAVITY_RESPONSE = 4.5` has **no engine counterpart**. The magnitude comes
   entirely from `gravity * theta_deg * torque * 2*(angle_profile-0.5)`.
2. Our `sin(theta)` torque is the wrong curve — the engine uses
   `1 - |theta-90|/90`. Both peak horizontally, but the engine's is linear and
   reaches exactly 0 at both poles.
3. Our tropism rotates toward a **pole vector**; the engine rotates about
   `dir × (0,0,-1)`. These differ once a stem is not in the vertical plane.
4. The **angle profile (6017) is a signed multiplier on the whole bend**, so a
   flat-0.5 profile disables gravity bending entirely for that level.

### Rotation is CUMULATIVE — confirmed

```
0x792fa5  lea ebx, [ebp+0x1c]        ; ebx = the stem's RUNNING frame
0x792fb6  rep movsd (9 dwords)       ; seed it from the previous ring
...
0x793230  call 0x78edd0              ; ecx = ebx  -> rotate the running frame
0x793242  rep movsd (9 dwords)       ; write the result BACK into ebx
```

`ebx` points at `[ebp+0x1c]` — a persistent 36-byte (3x3) frame on the stem
object, not a scratch copy. Each ring's rotation is applied to it and the
result stored back, so **curvature accumulates ring over ring**. The
disturbance rotation at `0x793280` operates on the same `ebx`.

This matches our `_grow_stem`, which also rotates a running direction
([spt_generator.py:356-396](../../asset_convert/speedtree/spt_generator.py#L356-L396)) —
that structural choice is correct; only the torque curve, the axis, and the
magnitude terms differ (§6q).


## 6r. Implemented so far (2026-08-21) — ENGINE-DERIVED ONLY
<a id="6r"></a>

Four changes are in `spt_generator.py`.  Each cites the disassembly; none rests
on image comparison or on a silhouette score.

| change | engine basis |
|---|---|
| Bend: no `/n_rings` division | The angle product at `0x7931ff`-`0x793219` has **no ring-count term**; the full angle is applied at every ring. |
| Leaf card `* 0.5` | `0x79a266  fmul qword [0xa2faa0]`, that f64 is **0.5**. Full expression `0x79a25b`-`0x79a2a6`. |
| One card per attachment | SpeedTreeRT emits ONE quad per leaf (`m_pLeafMapCoords`, 4 corners) — `references/ck-cmd-master/src/spt/sptconvert.cpp:1479-1503`. |
| Bare-tree leaf gate | Child count is `freq * stored_length` (`0x793559`), so `child_freq == 0` yields zero leaves. dtree01/04/10 are bare dead trees. |

## 6s. 🛑 FLARES — FULLY RECOVERED (`0x791e80`, `0x78f2c0`, `0x790138`)
<a id="6s-flares-fully-recovered"></a>

This CLOSES the largest remaining unknown.  `_flare_multiplier` in
`spt_generator.py` was invented; the engine's model is below and is exact.

### What this means for `spt_generator.py`

`_flare_multiplier` must be **deleted** and replaced with the above.  The
engine's flare is:

* **angularly localised** — it only thickens a wedge of the trunk around
  `f.angle` of half-width `f.radial_infl`, decaying as
  `(1 - d/infl) ** radial_exp`.  Our version thickened the whole ring
  uniformly, which is why `treeenglishoakforest01su` came out at **64.8**
  world units against an authored **55.0**: we applied a full-ring bulge where
  the engine applies a directional buttress.
* **root-limited** — it dies at `t >= len_dist`, with profile
  `((len_dist - t)/len_dist) ** len_exp`.
* **additive across flares**, then `1 +` the sum.

Because it is per-vertex and angular, flares cannot be reproduced by any
radius-only scalar; the ring must be emitted with per-vertex radii.

## 6t. 🛑 LEAF MAP RECORD + CARD SIZE — RECOVERED
<a id="6t-leaf-map-record-card"></a>

### 🛑 THE CARD SIZE EXPRESSION — settled

```
0x79a25b  fld   [map + 0x1c]        ; size.x
0x79a263  fmul  [leaf + 0x10]       ; * stem/attachment scale
0x79a266  fmul  qword [0xa2faa0]    ; * 0.5
0x79a26c  fstp  [leaf + 0x14]       ; -> half-width

0x79a29b  fld   [map + 0x20]        ; size.y
0x79a2a3  fmul  [leaf + 0x14]
0x79a2a6  fstp  [leaf + 0x14]
```

So the card's two dimensions come from **`size.x` and `size.y` separately**.
The `* 0.5` is the half-extent conversion (already implemented, section 6r).

**This retires the UV-crop aspect rule as invention.**  `spt_generator.py`
currently computes the card aspect from the texture crop
(`crop_ar = du/dv`) and then solves `w`/`h` from an area — a construction with
no counterpart in the engine.  The authored data confirms the engine's reading:
every sampled map stores an explicit `size = (x, y)` pair
(`dbush03` = 0.03/0.03, second map 0.04/0.04) plus an `origin` that is
**not** centered (0.539, 0.493 / 0.475, 0.562), i.e. the pivot is authored per
map — exactly what `origin` at `+0x30` is for.

### Consequence for the generator

- Card width/height must be `size.x * K` and `size.y * K` (times the
  attachment scale and the existing 0.5), NOT derived from the crop aspect.
- `origin` is the attachment pivot **on the card** and is already applied at
  `spt_generator.py` line ~1183.
- 4007 must be ignored (the engine discards it).

## 6u. 🛑 LEAF MAP SELECTION IS UNIFORM — blossom sections are DEAD
<a id="6u-leaf-map-selection-uniform"></a>

### Consequence

`spt_generator.py`'s blossom scheme — blossom maps gated by
`leaf_blossom_distance` and taking `leaf_blossom_weight` of the picks — was
**invention** and is removed.  Selection is now `rng.integers(0, len(maps))`,
cached per attachment.

## 6w. 🛑 LEAF ORIENTATION — RECOVERED (`0x79a301`-`0x79a36c`)
<a id="6w-leaf-orientation-recovered"></a>

```
0x79a301  fld   [ebp+0x28]        ; map angle HI  -> pushed as arg2 ([esp+4])
0x79a315  fld   [ebx+0x24]        ; map angle LO  -> pushed as arg1 ([esp+0])
0x79a31b  call  0x78ea00          ; RandomRange(lo, hi)  = lo + t*(hi-lo)
0x79a328  fst   [esi+0x1c]        ; leaf.angle = that

0x79a32b  mov   eax, [edi+0x0c]   ; branch-level vector
0x79a337  ...   /0x18             ; its element count
0x79a348  test  al, 1             ; COUNT PARITY
0x79a34c  fmul  qword [0xa3d360]  ; that f64 is -1.0
0x79a352  fstp  [esi+0x1c]        ; leaf.angle = -leaf.angle on ODD counts

0x79a359  fld   [esp+0x34]        ; the function's float argument
0x79a361  fmul  [esi+0x10]        ; * the attachment scale
0x79a36c  fstp  [esi+0x20]        ; leaf.size factor
```

`0x78ea00` is `RandomRange`: it draws from the **Newran** RNG (`0x7a6fd0`) and
computes `lo + t*(hi - lo)` with `lo = [esp+4]`, `hi = [esp+8]` (i.e. the first
pushed value is the low bound).  Verified at `0x78ea0a`-`0x78ea1a`.

So:

```
angle = RandomRange(map.angle_lo, map.angle_hi)      # DEGREES
if (num_branch_levels & 1):
    angle = -angle                                   # mirror on odd counts
```

The mirror is keyed on the **branch-level count parity**, not the leaf index —
an earlier note said "odd-index mirroring", which was wrong.

### ⚠️ WHICH authored sections feed the angle pair is NOT yet established

What IS proven: the two `RandomRange` bounds are the **leaf-map** struct's
`+0x24` and `+0x28`, where the struct has stride `0x2c` (44) and
`+0x1c`/`+0x20` are `size.x`/`size.y`.

What is NOT proven: which authored section reaches those two slots.  Three
candidate mappings were tested and **all three were falsified**:

1. *Sections 3000/3002.* Falsified — those store to the **leaf-system**
   object (`ebp` = `this`, set `0x7a6062`, restored `0x7a6473`), a different
   struct that merely happens to also have `+0x24`/`+0x28`. Measured over the
   corpus they are always in `[0,1]` (3000: 0.75/0.20/0.25; 3002:
   0.80/0.50/1.00) — fractions, not degrees.
2. *Sections 72005/72006 (`hang`/`rotate`).* Falsified — the 72xxx ids do
   **not appear anywhere in Oblivion.exe** (searched `0x780000`-`0x7c0000`);
   this engine build never parses that group.
3. *A flat `0x20` shift of the 0x54 authored record* (which would explain
   `size.x`/`size.y` landing at `+0x1c`/`+0x20` exactly). Falsified — it
   predicts `angle_lo = size.z` (always 0.0 in all 1,599 authored maps) and
   `angle_hi = world_size.x`, whose values are 6.0 / 10.0 / 16.0 — not angles,
   and a field the engine *overwrites* anyway (`0x7a4839`, section 6t).

The 44-byte runtime struct is therefore a **distinct type**, not a shifted
copy of the 0x54 authored record, and the loop that fills it has not been
located. Its layout is pinned only by the reads:

| offset | evidence |
|---|---|
| `+0x00` | 4 bytes |
| `+0x04` | `std::string` texture name (`[+0x18]` cmp `0x10` = capacity, `0x78aa30`) |
| `+0x1c` | size.x (`0x79a25b`) |
| `+0x20` | size.y (`0x79a29b`) |
| `+0x24` | angle LO (`0x79a315`) |
| `+0x28` | angle HI (`0x79a301`) |

**Do not guess this.** `spt_generator.py`'s current orientation code
(`orientation_var * 90`, plus `uniform(-0.3, 0.3)` / `uniform(-0.25, 0.25)`
fudges) is left in place *and still flagged as invention* rather than being
replaced by another guess. Section 4002 `orientation_var` is the most likely
source — it defaults to **0.2**, matching the authored-record constructor's
`+0x10` default (`0x7a5925`, f32 = 0.2), and its corpus range is 0.0-0.65 —
but the derivation from that fraction to a degree pair is unproven.
