# tes5_import/record_types/magic.py - magic conversion

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/record_types/equipment.py`, `tes5_import/record_types/magic.py`, `tes5_import/record_types/magic_variants.py`, `tes5_import/record_types/magic_art.py`, `tes5_import/generated/vanilla_mgef_data.py`, `asset_convert/character/skyrim_overrides.py`

## The four defects, in priority order
<a id="four-defects-priority-order"></a>

### 4. All per-effect art, sound and counter-effect data is discarded

Per MGEF, the source carries and the conversion drops:

| field | Oblivion MGEFs carrying it |
|---|---|
| `Model.MODL` (cast art) | 141 |
| casting/bolt/hit/area sounds | 144 |
| `EffectShader` / `EnchantEffect` | 83 |
| `AssocItem` | 118 |
| `Light` | 87 |
| counter effects (ESCE) | 41 |

`EFSH` *is* converted (`record_types/world.py:856`) but nothing references the
result for magic, because no MGEF is written. The 22 magic-effect meshes are
converted and unused. Since the mesh pipeline is now solid, this data is
recoverable — it just has nowhere to land today.

Note also that `EFSH` conversion itself is partial: it writes a 128-byte DATA
populated only through offset 44 (flags, fill color, 6 fill-alpha floats) and
zeroes the rest.

Supporting record types with **no writer at all**: `ARTO`, `RFCT`, `IPDS`,
`EXPL`, `PROJ`, `HAZD`. `ARTO` (art object) is what Skyrim uses for
casting/hit art — it is the destination for those 141 `Model.MODL` paths.
(`SCRL` gained one in Phase 1: sigil stones and enchanted books both write it.)

## Path to complete conversion
<a id="path-complete-conversion"></a>

Ordered so each phase is independently shippable and testable. Phase 0 is a
prerequisite for everything after it.

### Phase 4 — Script effects (`SEFF`) — DONE 2026-07-31 (with Phase 1)

The single most-used dropped code — **143 uses in Oblivion, 176 in Nehrim** —
used to map to 0, so a script-effect spell converted to an inert filler that
merely held the original duration so `HasMagicEffectByID` polling still saw it.

Done as part of Phase 1 because it could not be separated from it: a TES4
script effect names its script **per effect**, so archetype 1 forces one MGEF
per distinct script (see Phase 1 item 3). `build_seff_variants()` emits them
with the converted `ActiveMagicEffect` attached as a VMAD.

Two script-side gaps had to be closed for these to be more than inert records
(both found by tracing the Scroll of Icarian Flight end to end):

- **`SetNumericGameSetting` was unconverted** — it fell through as a bare call
  that did not compile. SKSE's `Game.SetGameSettingFloat` is the literal
  counterpart but **does not compile against the vanilla headers this pipeline
  builds with** (verified directly against `papyrus.exe`: "undefined function
  `SetGameSettingFloat`", while the *getter* resolves fine). So the settings
  with a per-actor equivalent go through `Actor.ForceActorValue` instead
  (`_GMST_TO_ACTOR_VALUE` in `script_convert/converter.py`), and the *getter*
  is routed to the same channel — otherwise the save/restore idiom these
  scripts use reads back a number the write never changed. Anything with no
  actor-value equivalent keeps a `;TODO` marker rather than a call that
  silently does nothing.
  - **`fJumpHeightMax` does not exist in Skyrim** (only `fJumpHeightMin`) —
    confirmed against both Skyrim.esm's GMST records and the SkyrimSE.exe
    settings strings. Scripts that set both are writing one real setting and
    one Oblivion dropped.
- **`ResetFallDamageTimer` was a no-op** on one half of a paired on/off
  command — the latent soft-lock in
  [papyrus_conversion_notes.md](script_convert.md). Skyrim keeps the
  console command (opcode 4404) but binds no Papyrus equivalent, and
  `fJumpFallHeightMin` has readers but no vanilla writer. It now calls
  `TES4Polyfill.SuppressFallDamage()`, and the converter **injects the paired
  `RestoreFallDamage()` into the teardown event** (synthesizing an
  `OnEffectFinish` when the script has none), so the resistance cannot outlive
  the effect. `SetGhost`/`SetInvulnerable` were rejected: they suppress ALL
  damage, so a levitation scroll would grant temporary immortality — a worse
  defect than the one being fixed. The suppression is now a falling-damage
  perk window, not DamageResist
  ([fall damage is a perk](script_convert.md#fall-damage-is-a-perk)).

## <a id="owner-casting-type"></a>Casting type and delivery follow the owner

**Code:** `tes5_import/record_types/magic_variants.py` (`delivery_variant`), `record_types/equipment.py` (`_slot_mgef`)

Skyrim keeps the casting type (Constant, Fire and Forget, Concentration) and
the delivery (Self, Contact, Aimed, ...) on the MGEF. The engine applies an
effect the way *the effect* says, whatever the spell holding it says.
Oblivion has neither field: the item decides.

**The rule, from a census of every vanilla effect slot:** casting type and
delivery match the owner on **2,138 of 2,146** slots.

| Owner | Effect casting type / delivery |
|---|---|
| Ability | Constant / Self |
| Disease | Constant / Contact |
| Apparel enchantment | Constant / Self |
| Potion, poison, ingredient | Fire and Forget / Self (803 of 803) |
| Scroll (owner cast type 3) | Fire and Forget, the owner's delivery |
| Weapon enchantment | Fire and Forget / Contact |
| Spell, power, staff | the owner's casting type and delivery |

**This was the "effects die after a few milliseconds" bug.** On the build
before the fix, 3,097 of about 4,300 effect slots did not match their owner.
Every ability carried Fire-and-Forget effects, so the engine applied them
once and they expired at once. Script-called spells died the same way.

Each slot is re-pointed at a clone of its MGEF carrying the owner's pair.
`delivery_variant` returns the effect itself when it already matches.
Otherwise it writes one clone per (source, casting type, delivery, burst),
hashed at site `MGEF_DELIVERY`, so existing FormIDs are untouched. A spell
whose effects have different ranges gives each effect its own TES4 range; the
spell takes Aimed if any effect is, else Target Actor, else Self
(`owner_delivery`).

**Touch is Target Actor, not Contact.** The CK wiki's Magic Effect page:
Contact "only works for Weapons". None of the 70 vanilla Contact spells is
hand-cast by the player, so a converted Touch spell appeared in the menu but
never cast. Skyrim's hand-cast touch spells (Heal Other, Soul Trap, Fade
Other, the Daedra commands: 19 spells) are Target Actor with a 0 range. A
weapon enchantment is fixed to Contact, the one owner that fires it. Changing
this renumbered every Touch copy (the delivery is in the `MGEF_DELIVERY` key).
The base MGEF follows (`_delivery_and_cast`).

### <a id="ability-hit-visuals"></a>An Ability draws almost no hit visuals

**Code:** `tes5_import/record_types/magic_variants.py` (`ability_variant`), `record_types/equipment.py` (`_slot_mgef`)

Skyrim draws a Constant effect's hit shader and hit art for as long as the
effect lasts. Vanilla uses this on purpose: 47 of Skyrim.esm's 265 Constant
MGEFs carry a hit shader (`AbOnFire`, `AbGhostFire`, `dunSaarthalFlameFX`).
Oblivion does not, so a straight copy set Agronak gro-Malog permanently on
fire: `AbArenaAgronak` holds two magnitude-0 Fire Damage effects. On the
build before the fix, 86 of 150 Constant copies in Oblivion.esm carried a
hit shader.

**Oblivion.exe** (Nehrim install, VAs): `ActiveEffect::Update` (`0x68e670`)
draws an effect's visuals on first apply unless:

- the active effect's flag `0x1` (`+0x14`) is set;
- the MGEF flag bit 27, "No hit effect", is set (already converted);
- the owner's spell type (`+0x28`, from the item's vtable slot 6: a spell
  returns its `SPIT.Type`, an enchantment always 6) is 4, Ability, and
  either `0x41b950(effect code)` returns 0 or the magnitude is 100 or more.
  `0x41b950` is nonzero only for `FISH`, `FRSH`, `LISH`, `SHLD`, `REDG`,
  `RSNW`. Otherwise it sets flag `0x4`, which the visuals builder (`0x69d9f0`)
  reads as "no hit model": only the shader plays.

So an Ability slot points at a copy with hit art cleared, and its hit shader
cleared too unless the code is one of the six under magnitude 100. The copies
are hashed at site `MGEF_ABILITY` on (source, keeps shader). Enchantments and
diseases are untouched: this gate does not reach them.

**Not for Morrowind or Fallout.** OpenMW plays an Ability's effects, looping
(`mwmechanics/spelleffects.cpp`, `playEffects`), so a slot carrying
`MorrowindIndex` keeps its visuals. FO3/FNV's rule is unmeasured, so a
Fallout source keeps them too. A filler we add to an empty Ability has no
authored visuals anywhere, so it always loses them.

## <a id="effect-families"></a>Effect families: HasMagicEffect tests a keyword

**Code:** `tes5_import/record_types/magic.py` (`settle_family_keywords`), `record_types/magic_variants.py` (`_emit`), `record_convert/base/conditions.py` (`_effect_family`), `script_convert/commands.py` (`has_magic_effect`, `is_spell_target`)

One source effect becomes several MGEFs: the base, a copy per owner casting
type and delivery, per actor value, per script, and scripted bound items.
A spell carries a copy, but `HasMagicEffect` compares one exact MGEF. So a
script asking for the base effect never saw the copy on the actor.

The failure that exposed it: New Vegas's `GenericScript` ends with
`If Player.HasMagicEffect Concussion == 0` → `CastImmediateOnSelf
PlayerConcussed`. The spell is Fire and Forget / Self, so its effect is the
copy `TES4ConcussionFFSelf`, not `Concussion`. The test never passed, and the
converted poll re-cast the spell every 0.5 s. The player piled up dozens of
"Concussion" and "Reduced Perception" entries, each 315,360,000 s (87,600 h).

**The fix:** every MGEF a plugin can reference gets one keyword,
`TES4FX_<effect EditorID, lowercase>`. The base and every copy carry it in
`KWDA`.
- The keyword is written in the magic pre-scan, before any record converts. It
  is hashed at site `KYWD_MGEF_FAMILY` on the effect's EditorID, so no existing
  FormID moves.
- A master's effect adopts the master's keyword by EditorID. A dependent
  plugin writes keywords only for its own effects that the masters lack.
- Scripts: `HasMagicEffect X`, where X is an MGEF, becomes
  `HasMagicEffectWithKeyword(TES4FX_x)`. The property binds through
  `WELL_KNOWN_PROPERTIES`. Any other argument keeps the plain call.
- `IsSpellTarget S` tests the family of S's first effect that has an MGEF
  record. It used to test the vanilla Skyrim alias of that effect, which no
  converted spell carries since MGEF became a converted record, so it always
  read false.
- Conditions: `HasMagicEffect` (214) on an effect with a family becomes
  `HasMagicEffectKeyword` (699) with the keyword.

Not yet confirmed in-game.

## <a id="effect-shader-particles"></a>Effect shader particle counts

**Code:** `tes5_import/record_types/world.py` (`convert_EFSH`)

EFSH DATA offsets 124 and 128 are ratios (0 to 1) in TES4. TES5 reads them as
**counts**: Full Particle Birth Ratio and Persistent Particle Count. Vanilla
writes 40 to 150 for these.

Copied as-is, a ratio of 1.0 spawned about one particle, so hit shaders barely
showed. Bethesda's own port of `LifeDetected` maps 1.0 to 300, and that factor
is `EFSH_PARTICLES_PER_RATIO`. After it, all 102 Oblivion EFSH records carry
counts of 100 or more.

## <a id="no-magnitude-forces-one"></a>No Magnitude makes a value modifier apply 1.0

**Code:** `tes5_import/record_types/magic.py` (`magnitude_flag_allowed`), `record_convert/base/owned_records.py` (`_MGEF_FALL_FLAGS`)

**The engine ignores the authored magnitude of a No Magnitude value modifier.**
The `ValueModifierEffect` constructor (1.6.1170 `0x5d8210`) tests MGEF flag
`0x400` and, when set, stores `1.0` as the effect's magnitude. It also forces an
actor value outside 0..0xA4 to Health (0x18). `PeakValueModifierEffect`
(`0x5cb2d0`) and `DualValueModifierEffect` (`0x5b7ce0`) both call it.
`GetMagnitude` (`0x5ac570`) returns that stored value, and the per-frame update
(`0x5d8780`) adds magnitude × frame time to the actor value.

**Vanilla uses the flag on value modifiers only for on/off actor values.** Of
Skyrim.esm's 461 value-modifier MGEFs, 19 carry No Magnitude: 10
Invisibility, 6 Water Breathing / Water Walking, and three one-offs
(`NN01PerkEffect`, `ArmorFFSelf100`, `VoiceDragonrendEffectScript`). Every
Oblivion and Nehrim spell authors magnitude 0 on its no-magnitude effects, so
1.0 is right exactly where 1 means "on".

**The rule:** a value-modifier archetype keeps No Magnitude only on Paralysis,
Invisibility, Night Eye, Water Breathing or Water Walking; anywhere else the flag
is dropped and the authored magnitude applies.

**Found through the Shivering Isles Gatekeeper.** Its script calls
`ResetFallDamageTimer` every frame, which casts `TES4NoFallDamage` on every poll
(about every 0.37 s). That effect was a No Magnitude value modifier on Health,
so each 10 s cast healed 1 HP/s. About 27 copies overlapped, for roughly
28 HP/s of extra healing, measured in game. The bone arrows' weakness (Damage
Health 8/s, paired with his Regeneration 8/s on every level) could never catch
up.

**Still open:** Silence (`SLNC`, Peak Magicka) and Stunted Magicka (`STMA`, Peak
MagickaRate) have no authored amount. They now apply 0 instead of the engine's
1, and neither works until each gets a real Skyrim mechanism.

## <a id="morrowind-effects"></a>Morrowind effects key on an index, not a code

**Code:** `tes5_import/record_types/magic_morrowind.py`

Morrowind has no four-character effect codes: its 143 effects are an
engine-fixed table addressed by index, so `EFFECT_ARCHETYPES` cannot describe
them and must not be extended to try. `MW_EFFECT_ARCHETYPES` is the parallel
table, keyed by index, and nothing in it is reachable from the Oblivion path --
`convert_MGEF` consults it only for a record carrying `MorrowindEffectIndex`.

The export writes each effect's EditorID (`MW014FireDamage`) as the `EFID`,
and `register_mgef_formids` already indexes `_code_to_fid` by EditorID, so
`_resolve_mgef` resolves Morrowind effects with **no change at all**.

<a id="runtime-effects-read-the-active-effect-list"></a>
### SwiftSwim, Levitate, SlowFall and Sanctuary

**Code:** `magic_morrowind.py` (`MW_RUNTIME_EFFECTS`, `MW_EFFECT_PERKS`, `register_effect_perks`), `magic.py` (`_morrowind_perk`), `tes_runtime/morrowind/plugin/game_calls_flight.cpp`, `game_calls_sanctuary.cpp`

Levitate and SlowFall are confirmed in game. Sanctuary is untested.
🛑 **SwiftSwim is NOT confirmed: re-check it.** With 60 points the runtime
reads the effect and scales the stroke ×1.60, yet swimming feels no faster
(the open lead).

The magic-effect apply sink reports only when an effect *starts*, and these
four last. None of them needs an end signal: each is an effect the engine's
own active-effect list holds, magnitude and all, for as long as it lasts.

| Effect | Converts as | What acts on it | OpenMW source |
|---|---|---|---|
| SwiftSwim 1 | script-less Script effect | MorrowindRuntime swim stroke | `actor.hpp`: swim speed × (1 + 0.01 × magnitude) |
| Levitate 10 | script-less Script effect | MorrowindRuntime flight | `npc.cpp` `getMaxSpeed`, `worldimp.cpp` `isFlying` |
| SlowFall 11 | script-less Script effect + PERK `MWSlowFallPerk` | the perk, and MorrowindRuntime | `movementsolver.cpp`, `mtphysics.cpp` |
| Sanctuary 42 | script-less Script effect + PERK `MWSanctuaryPerk` | the perk, on a rank MorrowindRuntime sets | `creaturestats.cpp` `getEvasion`, `combat.cpp` `getHitChance` |

🛑 **No effect parks its state on a vanilla actor value, obsolete or not.**
The first build put Levitate, SlowFall and Sanctuary on the limb conditions
(50-52). Those carry an implicit engine base (they are on the CK wiki's Actor
Value notes list), and the exe still carries Fallout's limb damage
(`fCombatPlayerLimbDamageMult`). So Levitate read as always on and overwrote
every jump: the player could not jump at all. Instead, the runtime sums a
runtime-carried effect's magnitude straight off the actor's active-effect list
(`ActiveMagnitude`). A perk reads a rank in a converter-owned faction.

**SwiftSwim** is runtime-carried; the stroke scaling is in
Levitate and SlowFall.
🛑 **SpeedMult gated on `IsSwimming` does not work.** The first two builds
converted it as vanilla Frost Slow turned around: a Peak Value Modifier on
SpeedMult with an MGEF condition `IsSwimming == 1`. In game the player's
SpeedMult stayed at 100 for the potion's whole run, swimming included, so the
refresh (`ModActorValue` CarryWeight ±0.1, the CK wiki's recipe) was never
the problem: the gated effect never switched on. No vanilla MGEF gates on
`IsSwimming`; all 27 live-state MGEF conditions are `IsInInterior`.

**Sanctuary** is vanilla `DeftMovement`'s dodge: a Mod Incoming Damage entry
(36, Multiply Value, 3 tabs) that rolls `GetRandomPercent` and multiplies the
hit by 0. A roll cannot compare against a magnitude, so `MWSanctuaryPerk`
carries one entry per point, 1 to 100. Each entry tests
`GetFactionRank(MWSanctuaryFaction) == k`, then rolls `GetRandomPercent < k`,
and rank 100 always dodges. MorrowindRuntime holds each holder's rank at its
summed Sanctuary, capped at 100: OpenMW adds `min(100, Sanctuary)` to evasion,
so stacked Sanctuaries add. OpenMW's evasion lowers weapon hit chance only,
and Mod Incoming Damage fires on weapon hits only. The faction is hidden and
rankless; `effects_formid.txt` names it for the runtime
(Sanctuary).

**SlowFall's damage** is exact: OpenMW calls `land()` every step while
SlowFall is above 0 (`mtphysics.cpp`), so no fall under it ever hurts.
`MWSlowFallPerk` carries the same unconditioned zeroing entry as
`TES4NoFallDamagePerk` (`owned_records.FALL_DAMAGE_ENTRY`). It is a separate
perk so that a converted `RestoreFallDamage` dispelling its spell cannot also
remove SlowFall's protection. The slower drift down is the runtime's job
(Levitate and SlowFall).

**PerkToApply** is how an effect gives its target a perk; vanilla does this
on 9 MGEFs. `register_effect_perks` adopts a master's perk and faction by
EditorID, else writes them, before any MGEF or variant is built. Every
delivery clone copies the base DATA, so every clone applies the same perk.

Open question for the first in-game test: whether the engine refcounts a perk
applied by two overlapping effects.
