# asset_convert/havok/hkx_anim.py — animation and behaviour graphs

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/havok/hkx_anim.py`, `asset_convert/havok/hkx_animobject.py`, `asset_convert/havok/hkx_behavior.py`, `asset_convert/havok/kf_decode.py`, `asset_convert/havok/kf_writer.py`

## NIF animated mesh conversion
<a id="nif-animated-mesh-conversion"></a>
- Oblivion animated doors/activators use keyframed collision (motion_system=6 in Oblivion format)
- Key differences from static collision in Skyrim:
  - bhkCollisionObject.flags = 137 (0x89 = ACTIVE | D_ANIMATED | bit 7)
  - bhkRigidBody.motion_system = 4 (MO_SYS_KEYFRAMED)
  - **bhkRigidBody.mass = 0 AND filter layer = 2 SKYL_ANIMSTATIC** (see below)
  - bhkRigidBody.quality_type = 1 (MO_QUAL_FIXED)
  - bhkRigidBody.unknown_byte = 10 (broadphase type for animated)
  - NiNode flags |= 0x80 (selective update sync for physics)

### Constrained trap islands are HELD, not dynamic (2026-08-05, in-game confirmed)

A swinging trap (`ctrapswingmacelong01`'s chain links + mace head,
`ctraplogs01`, `cprollingrock01`) is authored exactly like a breakaway piece:
`ms=6` KEYFRAMED bodies with **real mass** and `Unyielding = 1`, wired together
by constraints. Oblivion's own script states the contract in its header:

> `; On activation havok will turn on and logs will roll` — `CTrapLogs01SCRIPT`

The old rule sent any `ms=6` body with *mass + a constraint* to **DYNAMIC**
(case 2), which is why **every swinging trap swung freely the instant the cell
loaded**, before anything tripped it. The opposite error (mass-0 keyframed)
welds the trap solid forever. Both were wrong for the same reason: the island is
**held rigid until the trap script fires**.

Fix (`_node_is_held_trap`): a constrained island member ships **KEYFRAMED but
keeps its authored mass**, and the converted script releases it with
`SetMotionType(Motion_Dynamic)`. Membership is checked **island-wide, not
per-body** — a chain link routinely carries mass with `num_constraints == 0` and
hangs off a neighbour's constraint (same reason `collision_extract` checks
constraints file-wide).

Vanilla `trapmace01` ships its links dynamic because a *Skyrim* trap has no
script-held phase; ours must reproduce Oblivion's held phase instead. Do not
"correct" ours to match vanilla here.

**But the MOTION TYPE is the only thing the held phase changes — quality_type
and solver_deactivation must be the POST-RELEASE values (2026-08-10, in-game
confirmed hang).** `SetMotionType(Motion_Dynamic)` swaps the motion type and
nothing else, so whatever the NIF ships for collision quality is what the body
simulates with *after* it is let go. The keyframed branch used to give every
animated body `quality_type=1` (MO_QUAL_FIXED, "static body") with
`solver_deactivation=1` (OFF) — right for a door, whose position really is
deterministic and which is never released, but wrong for a held trap. On
release that handed Havok a ring of mass-bearing bodies inside a live
constraint island all still claiming to be static with deactivation disabled;
the solver has no consistent state to converge on and the simulation step stops
completing. The game keeps running and never renders another frame — it reads
as a **freeze on a black loading screen**, not a crash, and nothing appears in
the Papyrus log.

Symptom that isolated it: walking onto the tripwire in Natural Caverns
(`ImperialDungeon05`, `CGTrigTripwire01` → three chained `CTrapSwingMaceLong01`)
hung the game, while the Vilverin tripwire was fine. Vilverin's trap is
`CTrapSwingMaceShort01`, and the two differ in exactly one way that matters:
the long mace hangs on **7 `chainLink` bodies with `bhkRagdollConstraint`**,
the short one had no chain at the point it was compared. Same mesh family,
same script, same `playgroup` — the constraint island was the whole difference.

Vanilla is the reference for the released state: `trapmace01.nif` ships every
`Link01..11` **and** `Mace01` at `quality_type=4` (MO_QUAL_MOVING) with
`solver_deactivation=2` (LOW). So `_convert_collision` now branches on
`breakaway_body`: held/breakaway pieces get 4/2, plain animated bodies keep
1/1. Plain animated doors (`cdoor03`, `ricketyfencegate01`) stay
**byte-identical**, and creature skeletons are untouched because they route
through `_convert_blend_collision` before this branch. Regression test:
`test_held_trap_ships_post_release_quality`.

**The release is keyed on the MESH, never the animation-group name.**
`physics_flags_from_data` bit 1 = "ships a keyframed body that kept a non-zero
mass", which `_convert_collision` writes for held pieces only (36 meshes).
Keying off the group name cannot work: `forward` is **491 of Oblivion's 850**
`playgroup` calls and is overwhelmingly gates, doors and portcullises that must
keep following their clip exactly — yet it is *also* the tripwire's break group.
The mesh knows which is which; the name does not.

**The bounds cache is SCHEMA-VERSIONED — bump the version when you add a field**
(2026-08-14). `mesh_bounds_cache.json` carries a `"__schema__": [N]` entry, and
`collision_extract.bounds_cache_is_current()` treats any cache written at a
lower version — or with no stamp at all — as missing, so it regenerates instead
of being trusted. Bump `BOUNDS_SCHEMA_VERSION` in the same commit as any change
to an entry's fields.

This is not hypothetical tidiness; skipping it shipped a bug. Entries are plain
lists, so a cache written before a field existed parses cleanly and reads as
**zero** for that field, which is indistinguishable from a computed zero. The
scan used to run only when the file was **absent**, so when bit 1 (HELD) shipped
on 2026-08-05 Nehrim simply kept its 2026-08-02 cache: 0 of its 11,946 meshes
carried the bit, `needs_havok_release` answered False for every one, and **no**
converted `playgroup` emitted `TES4Polyfill.ReleaseBreakaway`.
`mwallplankbreakaway01`'s planks stopped falling. Oblivion's cache happened to
be rebuilt an hour after that commit, so the *same mesh* still worked there —
which made it look like a Nehrim mesh bug rather than a stale cache. Diagnostic
that settles it in one step: compare the entry length for the same path key
across two plugins' caches (`[…, 2]` vs a bare 6-element list).

`--scripts-only` cannot rebuild the cache (it runs with no mesh scan), so
`script_convert/pipeline.py` prints a loud warning when the cache is stale
rather than silently emitting scripts with no release. The script stage also
has to load that cache in **both** the parent and the spawned workers (Windows
spawn does not inherit module state), or every lookup silently answers 0.

**Layer 14 (`OL_TRAP`) on the striking body is LOAD-BEARING — never remap it.**
`_remap_world_filter` passes 14 through unchanged and must keep doing so: it is
the layer whose contact raises Skyrim's `OnTrapHitStart`, which is the ONLY
thing that makes a converted trap deal damage (see the trap-damage section of
[papyrus_conversion_notes.md](script_convert.md) — the damage lives
in the script's `fTrapDamage` variables, not in the mesh). Oblivion and Skyrim
agree on the idiom: `ctrapswingmacelong01`'s mace-end link is layer 14 with its
chain on 10, and vanilla `trapmace01` is identical (Mace01 = 14, Link01-11 =
10). Flattening 14 → 10 "for consistency" would silently disarm every trap.

## Animated-object behaviour graphs (`asset_convert/havok/hkx_animobject.py`)
<a id="animated-object-behaviour-graphs"></a>

**ONLY meshes whose sequences carry SCRIPT-DRIVEN group names get a GENERATED graph** — `Forward`, `Backward`, `FastForward`, `FastBackward`, `Left`, `Right`, `Equip`, `Unequip`, `SpecialIdle`, `Stagger` (`_SCRIPT_DRIVEN_SEQUENCES` in `nif_converter.py`; 161 trees on Oblivion.esm). Ambient `AutoPlay`/`AutoLoop` meshes point at vanilla's shared `GenericBehaviors\Autoplay.hkx` instead (next section). Generated by `collect_sequence_names` + `_add_animobject_bged`. Layout, sibling to the mesh so two animated NIFs in one folder never collide:

    <model>_behavior/<model>.hkx            project    (this is what BGED names)
    <model>_behavior/Characters/Character01.hkx
    <model>_behavior/CharacterAssets/Skeleton.hkx      1-bone; transforms live in the NIF
    <model>_behavior/Behaviors/Behavior00.hkx          state machine + Gamebryo generators

The bridge is **`BGSGamebryoSequenceGenerator`**, whose `pSequence` names a NIF `NiControllerSequence`. Each sequence becomes one state AND one same-named event, so `PlayAnimation("Forward")` sends `Forward` and lands on the generator bound to the `Forward` sequence, plus a synthetic **`Rest`** start state. BSX bit 0 (Animated) must also be set or the graph loads and never ticks.

## Accum-bone bind pose leaks into every clip (user patches, 2026-08-30)
<a id="accum-bind-pose-leak"></a>

**Code:** `asset_convert/havok/kf_decode.py` `split_root_motion`,
`asset_convert/havok/hkx_behavior.py` `generate_creature_project`.

Four user patches (`AshVampireFixedAnimations`, `AshCreaturesFixedAnims`,
`WingedTwilightFixedAnims`, `FixedAshCreatureOrientation`) covering
ascendedsleeper, ashghoul, ashslave, ashvampire, ashzombie and wingedtwilight.
102 hkx files; 89 of them differ from our output by 2 or 5 bytes only — a single
40-bit compressed quaternion (`_read_40bit_quat`, 5 bytes) on **track 1
(`Bip01 NonAccum`)**, replaced with the identity `01 18 80 01 38`.

### Bug 1 — the accum ROOT was played twice (SUPERSEDED diagnosis)

The first reading of these patches — "NonAccum's frame-0 rotation is a
leak, flatten it to identity" — was wrong, and shipping it turned every
super mutant 90° and put the centaur on its back once track 0 stopped
carrying the rest pose. The real contract is
[the accum root plays as identity](asset_convert_falloutnv.md#accum-root-identity):
the patches only *looked* like a NonAccum fix because our track 0 still held
the skeleton rest pose, and rest pose + NonAccum composed the same heading
twice. The user zeroed the copy on track 1; the converter now zeroes the
copy on track 0 and keeps NonAccum's authored frame 0 (54.18° / 67.11° /
89.99° / 32.67° above are the correct static headings, not leaks).

Measured frame-0 accum yaw, ashvampire source KFs:

| clip | NonAccum frame-0 yaw (kept) | track 0 |
|---|---|---|
| idle / turnleft / attack / equip / awarevocal / ragdollpose | 54.18° | identity |
| stagger | 67.11° | identity |
| wingedtwilight cast | 89.99° | identity |
| ashslave / ashzombie | 32.67° | identity |

Ashvampire `idle.kf` authors a STATIC `Bip01` track (54.2°, Z 85.17), a copy
of the bind pose: `ACCUM_ROOT_BONES` tracks are always written as identity,
so it no longer double-counts against NonAccum's 85.155.
