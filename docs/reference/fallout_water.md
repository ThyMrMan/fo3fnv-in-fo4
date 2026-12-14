# Swimming, breath and irradiated water: Fallout 3 / New Vegas against Fallout 4

Breath and drowning, swimming, rads from water and drinking, and what we
convert. Rads in general are in
[fallout_chems_radiation.md](fallout_chems_radiation.md); our water spells in
[fo4_pipeline.md#water-spells](../fork/fo4_pipeline.md#water-spells).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`; the installed exe is encrypted, so FNV rests on
the decomp), `Fallout4.exe` 1.11.240. Settings are written **plugin value (exe
default)**. `Fallout3.exe` 1.7.0.4 has the same breath and drowning
(0x602110, 0x6020f0), depth thresholds and gravity (0x7f7790), and water
rads (0x7f8b4f; Fallout3.esm sets Swim and Wade both **0.1**) ✔.

## Breath and drowning

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Breath | fActorSwimBreathBase 10 + END × fActorSwimBreathMult 0.5 (exe): **12.5 s at END 5**, 10.5–15 s (`gameplayformulas.cpp:136`) ✔ | fActorSwimBreathTime **35 s** flat, + perk entry Mod Breath Timer (0x6ce81b) ✔ |
| Depth | submerged ≥ 0.01 in water, ≥ 0.7 deep, ≥ 0.875 under (`actor.cpp:134176–134225`) ✔ | depth ÷ actor height: fFeetUnderwaterThreshold **0.4 (0.3)** in water (the contact spell on), fShouldersUnderwaterThreshold **0.7** swimming (unless WaterWalking), fNeckUnderwaterThreshold **0.875** under, breath drains (0xc64f1b / 0xc64f29 / 0xc64f39; Shoulders also read at 0xcbfc83) ✔ |
| Drowning | fActorSwimBreathDamage 0.2 × (◇ Health) a second, plays NPCHumanDrowning ✔ code, ◇ caller | **player only**: base Health × 0.2 a second (0x6ce860, its one caller 0xc653a8, behind a player test at 0xc65379), NPCHumanDrowning ✔; no breath loss with WaterBreathing; a Swims-only race loses breath out of water (0xc5ac30) |
| NPCs | a non-swimmer short of breath drowns ✔ | **never drown**: an NPC whose breath is shorter than its time to surface (depth ÷ swim speed × 1.5 + 1 s) gets a Surface package (type 0x1D, 0xc65504–0xc655c2); after ≥ fActorLeaveWaterBreathTimer 4 s under it says a topic of subtype 0x70 on surfacing ✔ (◇ that 0x70 is the gasp) |
| Breath meter | shown at ≥ 0.875, breath ÷ maximum (0x77e4f0) ✔ | **none**: the breath value is read only by its getter (0xd00e20; callers the water update and 0xc5ac70) and the save writer ✔ (◇ a byte-pattern search) |

## Swimming

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Speed | fMoveSwimWalkBase / RunBase 0.5 (exe); fJumpSwimmingMult 2 ✔ | the race's movement type; no fMoveSwim* ✔ |
| Weapons | **holstered** in deep water (swim flag 0x800, `SetWeaponOut(false)`, `actor.cpp:134313`) ✔ | the water update never sheathes ✔; swimming sets an actor-state flag (0x400) and sends a swim-start / swim-stop action to the graph, so any holster is the graph's ◇; nothing found reading RACE No Combat In Water ◇ |
| Gravity | 0.1 under water, else 1.6 ✔ | — |
| Creatures | CREA ACBS Swims (bit 4), No Combat in Water (bit 18): FalloutNV.esm 190 swim, 3 no-combat; Fallout3.esm 22 and 1 ✔ | RACE DATA Swims 0x40, No Combat In Water 0x800 ✔ |
| Followers | swim breadcrumbs lead them (0x437ce0) ✔ | `ExtraFollowerSwimBreadcrumbs` exists (vtable 0x2471e18, made by the save-load extra factory) ✔; its runtime writer not found ◇ |

## Irradiated water

FNV's water type names one spell (XNAM); `TESWaterForm::InitItem`
(`teswaterform.cpp:84–103`) caches its Rads and Health magnitudes ✔. WATR DATA
damage is 0 in every record and only one FO3 water sets Causes Damage ✔.

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| **In water** | **rads a second = the spell's rads × fWadeRadiationDamageMult (shallow, not swimming) or fSwimRadiationDamageMult, both 0.1 (Swim 0.5) × the rad-resistance mult**, when the actor can drown or swims (`actor.cpp:134382–134396`) ✔. Bad water (10) gives 1 a second | a contact spell (YNAM); vanilla's `WaterRadiationHazard` magnitude 10 on most water, applied per second (Ours, below) ✔; **on only from fFeetUnderwaterThreshold 0.4**, so wading under 40 % of body height gives no rads (FNV from 0.01) ✔ |
| Drinking | casts the XNAM spell at full magnitude; drinkable activators name a water type (ACTI WNAM: FNV 31, FO3 21) ✔ data, ◇ code | drinking spell (XNAM); sinks `drinkFromFountainScript` ✔ |
| Spells | FNV: Purified 15, Good 7, Average 11, Bad 31, Terrible 8, Rads500 1; FO3: Bad 27, Average 11, Good 4, Terrible 7 ✔ | — |

## Ours

| Rule | Ours |
|---|---|
| Water tiles, swimming | `placeable_water.py`: FNV's water types on cells and worlds, collision layer 11 ✔ |
| Drinking | `water_spells.WaterSpells.drink`: FNV's health, rads and thirst on a copy of vanilla's drinking spell; activators get `drinkFromFountainScript` (`activators.py`) |
| **Contact** | `water_spells.WaterSpells.contact`: the spell's rads **× 0.1** (Bad 1, Terrible 2) on a copy of `WaterRadiationHazard`, from [FNV's depth](#water-depth-ours) ✔ code. FO4 adds the water's YNAM spell when the actor enters the water and removes it on leaving (0xc65239, 0xc6526e); a Value Modifier on a Disease-type spell (SPIT 1) applies magnitude × frame time (0xba0070, 0xb9fde0), so the magnitude is rads a second ✔ |
| Breath | FNV's: `fActorSwimBreathTime` the source's base 10, + Endurance × 0.5 on Mod Breath Timer ([breath](../fork/fo4_combat_feel.md#breath)) |
| **Creature swimming** | **Not mapped**: rig races keep the template race's DATA flags plus Allow PC Dialogue (`rig/records.py:156`); FNV's Swims / No Combat in Water are dropped ✔ |
| Causes Damage, DATA damage | dropped (unused in vanilla) |

<a id="water-depth-ours"></a>**Depth (not played).** The built
plugins set `fFeetUnderwaterThreshold` **0.01** (`combat_feel.WATER_DEPTH`).
At Fallout4.esm's 0.4 Megaton's pool never irradiated: its surface is z 11674
and its floor about 11648, so it is 12–26 units deep, 9–20 % of the player's
height. `zz_mechanics/05_water_rads` read 2.56 rads after 10 s in nearly every
run, ◇ the bomb's own, taken on arrival. The setting is read only by the actor's
water update (0xc648a0), which also casts the contact spell (0xcdda50); no
other reader was found ✔. It is one value for the whole game, so the
Commonwealth's water (10 rads a second) irradiates the player from the ankles
too.

**NPCs.** FO4 takes max Health from anyone's rads, and only 945 of
Fallout4.esm's 3,015 NPCs hold `ImmuneToRadiation`; settlers, raiders, gunners
and Minutemen do not, so at the new depth one standing ankle deep would die
in about 100 seconds. All 40 waters with a contact spell in Fallout4.esm, and
the DLC's four, use spells of one effect, `WaterRadiationHazardEffect`, as our
copies do. `water_spells.spare_waders` overrides it with one more condition:
the player, **or** `IsSwimming` (the 0x400 state set at shoulder depth, 0.7).
An NPC between 0.4 and 0.7 deep is therefore spared where vanilla irradiates
it. Our own NPCs [never die of rads](fallout_chems_radiation.md#sickness-ours).

## Still different

1. **FNV creature swim flags are dropped** on rig races (190 FNV swimmers);
   FO4's RACE Swims 0x40 / No Combat In Water 0x800 are the targets.
2. FNV holsters weapons in deep water; FO4's water code never sheathes
   (the graph's swim action is unread). FO4 NPCs never drown: they get a
   Surface package; FNV's non-swimmers drown. FO4 shows no breath meter.
