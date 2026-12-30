# Replacements: the user-editable table and the modlist (plan, steps 1, 2 and 3a built)

Status: step 1 built 2026-10-08 (the table and its modes for items, in the
cell spike); creature entries (3a) built and played 2026-10-10, with the
`rig` mode since ([fo4_own_rig.md](fo4_own_rig.md)). The GUI is built
(the app's [Replacements screen](fo4_gui.md#replacements-screen), 2026-10-24).
Profiles (no `fo4_import/data/profiles/` yet) and the modlist below are
designed, not built. Status lives in [ROADMAP.md](ROADMAP.md).

## <a id="direction"></a>Direction: the modlist is a soft requirement (2026-10-10)

The converter makes a complete, playable game on its own: every quest,
line, script, cell and item converts, and anything it cannot rebuild from
FNV's data stands in as Fallout 4's nearest record (an FO4 gun, an FO4
creature, FO4's body). That is FNV *playable*. A Wabbajack modlist is the
**full experience**: hand-made ports of what automation cannot reach
(guns with their own animations, creatures FO4 has no rig for, bodies and
clothing fitted by hand, higher quality assets), wired in by a replacement
profile. Without it the game runs; with it, it looks and plays as FNV.

Why the split: the work that does not automate is open-ended. Guns were
tried twice and parked (FO4's animations fit only FO4's layouts,
[guns](fo4_spikes.md#spike-4-guns)), until FNV's own clips made them
convert ([gun clips](fo4_spikes.md#spike-4-gun-clips), 2026-10-29); a creature with no FO4 counterpart
needs a skeleton, ragdoll and behaviour graph made for it
([option 3](fo4_spikes.md#creature-option3)). Mod authors have already
hand-made many of these. The converter keeps what scales (dialogue,
quests, scripts, cells, items, FNV meshes on FO4 rigs: 78% of FNV's and
98% of FO3's creature placements) and leaves the rest to the table.

Rules:

- **Never required to run.** Every entry has a default the converter can
  build alone. A missing or removed mod falls back to the default; it
  never breaks the conversion.
- **Never ships a mod's files.** The modlist installs mods from their own
  pages; the converter only reads the profile and the installed plugins.
  Each mod's permissions are checked before the modlist names it.
- **Pinned versions.** Wabbajack pins each mod's exact files, so a profile
  names records that exist.
- **Coverage is checked, not assumed.** The creature census lists what
  needs a port (FNV geckos 256 placements, giant mantises 126, securitrons
  104, centaurs, spore carriers; FO3 centaurs 53); a profile is measured
  against it.

## <a id="how"></a>How it works

One table maps each FNV form to what shows up in its place. The converter
writes every reference, leveled list, container, outfit and script
property against the table's answer, so one entry changes the form
everywhere it appears.

```
FNV form (EditorID) --table--> stand-in --> converted plugin's records
                                           (placed refs, lists, scripts)
```

Layers, each over the one before, entry by entry:

1. **Converter defaults** (`fo4_import/data/replacements.json`; its layout
   by category and its `_rules` are in [fo4_gui.md](fo4_gui.md#replacement-data)):
   what the converter builds alone (FO4 records, FNV stats, FNV meshes on
   FO4 rigs).
2. **A profile** (`vanilla-fo4`, `fnv-look`, a modlist's), picked at
   conversion time.
3. **The user's file**, which a GUI writes.

A stand-in is a target and a mode. Items have them now (`item`, `stats`,
`fnv`, below). Creatures get the same shape: `item` uses an FO4 race's
own NPC; `fnv` puts FNV's mesh on an FO4 creature's rig (Cheyenne on
Dogmeat, [creatures](fo4_spikes.md#spike-4-creatures)), only where the FO4 creature is the same
animal: FNV's gecko on the deathclaw read as a deathclaw; `rig` keeps
FNV's own skeleton, clips and behaviour on a race of its own (the target is
the NPC copied onto it; [fo4_own_rig.md](fo4_own_rig.md#table), the gecko
first); another mod's record (`"use": "Port.esp|NVGecko"`) uses a port as
it is.
The mod's plugin becomes a master of the converted plugin, as items'
already do.

## <a id="gui"></a>The GUI

Designed in full in [fo4_gui.md](fo4_gui.md#replacements-screen) (two
columns, mods read from any folder, 3D previews); the outline below is the
first sketch.

The table is plain JSON keyed by EditorID, so a GUI is a front end over
it, with no conversion logic of its own:

- **Lists every FNV form by category** (weapons, armor, creatures,
  consumables...) from the export, each with its current stand-in and
  where that comes from (default, profile, user).
- **A picker per form:** FO4's records of the right type by name, the
  installed mods' records (read from the MO2 profile's plugins), and the
  modes that form allows. A preview shows the mesh.
- **Saves the user's file** and offers a reconvert of only what changed
  (the table's answer feeds record writing, so a swap rewrites those
  records and nothing else; FormIDs are hashed from FNV's, so a swap moves
  no other record).
- **A modlist ships a profile;** the GUI shows which entries it sets, and
  the user can still override any of them.

## Step 1: the table (built)

`fo4_import/data/replacements.json`, one entry per FNV item by
EditorID, under its category (since phase 2 of the [app](fo4_gui.md#replacement-data)):

```json
"Weap44MagnumScoped": {"use": "Fallout4.esm|44", "as": "stats",
                       "mods": ["mod_44_Scope_ScopeShort"]}
```

- `use`: `Plugin|EditorID` of the target record.
- `as`:
  - `item` uses the target record itself (its name, stats, model): the
    old stand-ins (9mm pistol → 10mm); by default only the lockpick and
    the Pip-Boy ([engine items](#engine-items));
  - `stats` writes a copy of the target with FNV's name and stats (value,
    weight, damage, magazine, ammo, armor rating): guns by default;
  - `fnv` writes a copy showing FNV's own mesh: melee weapons, headgear and
    the pre-war outfits by default; on an outfit it moves the mesh onto FO4's body
    ([outfits](fo4_spikes.md#spike-4-outfits)); on a gun it builds the mesh on the FO4 gun
    `spike.gun_choice` picks, with FNV's own clips since 2026-10-29
    ([gun clips](fo4_spikes.md#spike-4-gun-clips)).
- `mods`: OMOD EditorIDs that replace a gun's default parts at the same
  attach points; with them only the default combination is kept, so a
  leveled list cannot hand out a variant with the old part. The scoped
  .44 takes the .44's short scope.
- <a id="fo3-guns"></a>**FO3's guns** (2026-11-19): all 67 have an entry
  (20 had one before; the other 47 fell to `gun_choice`'s layout match).
  A gun Fallout 4 also has is `stats` on it, its uniques and followers'
  copies too (10mm, .44, sawed-off shotgun, laser, plasma, Gatling laser,
  minigun, missile launcher, Fat Man, alien blaster, railway rifle; the
  Rock-It Launcher on the Junk Jet). The assault rifle (FO3's R91, a G3) and
  combat shotgun (a drum-fed semi-auto) share only a name with FO4's, so
  since 2026-11-24 they and their uniques and followers' copies keep their
  own mesh on that gun (it fires as they do: full auto, semi-auto). One FO4
  lacks keeps its own mesh (`fnv`) on the template its FNV counterpart plays
  well on: Chinese assault rifle on the assault rifle as FNV's assault
  carbine, 10mm SMG on the submachine gun as FNV's 9mm SMG, Chinese pistol
  and dart gun on the 10mm as FNV's 9mm pistol, .32 pistol on the .44,
  Lincoln's repeater and the three BB guns on the hunting rifle as FNV's
  lever actions. `WeapBBGun` left the pipe bolt-action for the hunting
  rifle that `CG02WeapBBGun` already used.
- A user file of the same shape (`--replacements file.json` on the cell
  spike) is laid over the defaults entry by entry.
- **Another mod's record** (`"use": "BBGunMod.esp|BBGun"`, `as: item`):
  the plugin is found in the game's Data folder or `--plugin-dirs`
  (MO2 mod folders), appended to the converted plugin's masters, and its
  record's FormID renumbered to ours. Only `item` mode: a `stats` or `fnv`
  copy would carry the other plugin's FormIDs, which would all need
  renumbering field by field. Appending a master changes only the top byte
  of the converted plugin's own FormIDs (the low 24 bits, which the hashing
  sets, stay), as adding a master in xEdit does.

Dropping a weapon mod into the load order does not replace an FNV item by
itself: the converted plugin's leveled lists, containers and placed
references name the converted record. The table entry is what points them
at the mod's record.

## <a id="later-steps-designed"></a>Later steps (designed; 2 and 3a built)

1. **Profiles.** Named tables (`vanilla-fo4`, `fnv-look`, a modlist's)
   that ship beside the defaults, picked at conversion time; the user's
   file still lies over the chosen one.
2. **GUI** ([above](#gui)): built 2026-10-24 as the app's
   [Replacements screen](fo4_gui.md#replacements-screen).
3. **Wabbajack modlist** ([direction](#direction)): installs weapon,
   armor, body and creature mods (permission permitting) plus a profile
   naming their records. The converter only reads the profile; it never
   ships a mod's files. The modlist installs after the conversion, or the
   conversion is rerun with the profile.
3a. **Creature entries.** The table keyed by FNV CREA EditorID as well:
   `item` (an FO4 race's NPC), `fnv` (FNV's mesh on an FO4 rig), or a
   mod's record. Built: the `fnv` path for dogs (played) and the `item`
   path for geckos (an FO4 mole rat, played; FNV's gecko on the deathclaw was played
   and dropped), placed by the cell spike ([creatures](fo4_spikes.md#spike-4-creatures)).
4. **Copy mode for mods' records.** `stats` on another plugin's record
   needs its FormID fields renumbered (field layouts from xEdit's
   definitions); worth it only if users want FNV stats on a mod's model.
5. <a id="bodyslide"></a>**CBBE and BodySlide** (an opt-in body choice
   since 2026-11-02: [human clothing](fo4_build_next.md#human-clothing)).
   FNV's outfits are cut for
   FNV's body, and FO4's base body carries painted underwear
   ([outfits](fo4_spikes.md#spike-4-outfits)). CBBE, the common FO4 body
   replacer, brings its own body, textures without underwear, and
   BodySlide, which reshapes outfits to any body preset. The converted
   outfits are already FO4 worn meshes (skinned to FO4's body bones, FO4
   segments), so they fit its known pipeline:
   - **By hand, now:** open a converted outfit in Outfit Studio, load the
     CBBE reference (its vanilla-to-CBBE conversion reference, as the
     outfit sits on FO4's vanilla body), conform, fix by brush, save as a
     BodySlide project. The usual conversion process.
   - **Automated, later:** the converter writes the BodySlide project
     itself: the outfit as the project's shapes, CBBE as its reference
     (read from the player's install, never shipped), and the slider data
     made as Outfit Studio's conform makes it, each outfit vertex taking
     the slider moves of the reference vertices nearest it. Bare skin then
     uses the CBBE body: one body and texture for skin and hands, no
     painted underwear. Open: CBBE's permissions for generated
     conversions, and whether conform alone fits FNV's loose clothes
     (skirts, robes) or needs per-outfit fixes.
6. <a id="candidate-mods"></a>**Candidate mods (noted 2026-10-10).**
   - [GrilledTurkey](https://www.nexusmods.com/profile/GrilledTurkey): many
     FO3/FNV adaptations for Fallout 4. Candidates for the modlist, or as
     dependencies if creature conversion ([creatures](fo4_spikes.md#creature-census))
     keeps creatures with no FO4 counterpart through existing ports rather
     than rebuilt skeletons.
   - **Permissions (read 2026-10-25):** stricter than first noted. The
     About Me (retired) allows edits and patches, bans reuploading
     unedited files or ESMs, and allows reuploads only of substantially
     changed files that need the original as a requirement. Each creature
     mod's permission block is stricter still: asset use needs permission
     or is "not allowed … under any circumstances" (Cazadores, Yao Guai,
     Brahmin), conversion to other games is not allowed, and the authors
     no longer read messages. Only a user-installed dependency (the
     modlist names the mod; nothing of theirs ships) fits. Their custom
     creatures (new skeleton, Havok ragdoll, behaviours, animations; 3ds
     Max 2013 with Bethesda's official exporter): Mojave Mantises 48442,
     Geckos 50275, the Securitron in the Capital Wasteland Robot Pack
     52147, Cazadores 57161, Bighorners 57991, Capital Wasteland Centaurs
     59379. See the prior-art report [research/fo4_creature_rig_prior_art.md](research/fo4_creature_rig_prior_art.md).

## Defaults now

- Guns: since 2026-10-29, FO4's gun (`stats`) for an FNV gun with a near
  match (10mm, .44, laser and plasma, Minigun...); every other gun on
  FNV's mesh and clips (`fnv`) ([which guns convert](fo4_spikes.md#spike-4-gun-clips)).
- Melee weapons (bat, rolling pin, switchblade, tire iron) and headgear
  (hockey mask, pre-war hat, reading glasses): FNV's meshes (`fnv`).
- Outfits: the 12 pre-war outfits on FNV's meshes (`fnv`), their variants
  as material swaps ([outfits](fo4_spikes.md#spike-4-outfits)).
- The old stand-ins: FO4's records (`item`).
- **Anything the table leaves out** (2026-10-12, so real NPCs are dressed
  and armed): an armor goes on FNV's mesh (`fnv`) on a template for what
  it covers, by FNV's biped slots (the table's `_rules.armor`: upper body
  on ClothesPrewarShortSleeves, head, headband or hat on
  ClothesMobsterhat, eyeglasses on ClothesEyeGlasses, mask or mouth on
  Clothes_Raider_SurgicalMask, and since 2026-11-26 every other slot:
  [armor rules](#armor-rules)); a gun is the FO4 gun gun_choice picks for
  it, with the parts it matched, under FNV's name (`fnv` since 2026-10-29); any
  other weapon takes the stand-in of its animation type (`_rules.weapon`, all
  14 types; an older layer's `_rules.melee` is read as it, warned DEPRECATED):
  hand to hand on FNV's mesh on the Knuckles ([fists](fo4_spikes.md#spike-4-fists)),
  one-handed on the TireIron, two-handed on the BaseballBat, guns, grenades and mines on a FO4 one. A table
  entry still wins; the full order is in the
  [weapon routes](fo4_weapon_routes_plan.md#order).

<a id="armor-rules"></a>**Armor rules cover every FNV biped slot (2026-11-26,
not played).** The first five rules left a piece worn only in other slots
with no template, counted `item skipped (ARMO)`: in the FO3/FNV exports
17 pieces (4 Right Hand, 4 PipBoy, 4 Backpack, 2 Left Hand, 2 Hair, 1 Nose
Ring), and any mod's gloves, backpacks or jewelry. Three rules now follow
the first five (first match wins, so no piece an earlier rule caught
changes template). The template gives the record (keywords, races); the
look is always FNV's own mesh or nothing, never the template's object:

| FNV slots | Template (Fallout4.esm) | Why that one |
|---|---|---|
| Hair | ClothesMobsterhat | the hat rule's; the headgear path maps Hair to 30 |
| Backpack, PipBoy, Weapon, Body AddOn 1–3, Nose Ring, Earrings | ClothesEyeGlasses | no armor-type keyword, as the neck rule |
| Left Hand, Right Hand | Armor_WeddingRing | FO4's only playable piece worn on the hand alone (`ArmorBodyPartHands`) |

A piece whose slots are all accessories (`equipment.ACCESSORY_SLOTS`)
gets its own FO4 slot per FNV slot, never one a vanilla human item uses:

| FNV | FO4 | Vanilla use of that FO4 slot (Fallout4.esm and the six DLCs) |
|---|---|---|
| Necklace, Choker | 50 Neck | dog collars |
| Left Hand, Right Hand | 51 Ring | the wedding rings |
| Backpack | 54 | none |
| PipBoy | 55 | two non-playable skins (Robobrain mask, armor rack) |
| Body AddOn 1, 2 | 56, 57 | none |
| Body AddOn 3, Weapon | 58 | Handy's FX (non-playable) |
| Nose Ring, Earrings | 59 Shield | creature skins only |

FO4 slot 60 is the player's Pip-Boy, so an FNV Pip-Boy item never takes it:
equipping one would take the real Pip-Boy off. Weapon, Body AddOn 3 and the
two face slots share a slot because FO4 has seven free ones for nine FNV
slots, and none of the FO3/FNV pieces uses Weapon or Earrings.

<a id="slotless-armor"></a>**Armor that looked slotless (not built or
played).** FNV's biped flags are 32 bits; the export kept the low 16, so
Mouth Object and Body AddOn 1-3 were lost. A piece worn in those alone had no
slot, matched no rule and was never made. Read from the plugins:

- FO3: `ArmorTeslaPowerFX`. FNV: that, `DamWarFaceMask`, `DamWarLegionHelm`
  and `NVLegionExplorerAuraToken`. Dead Money: `nvdlc01starletSkelDress`. All
  Body AddOn 1. NVWillow has 5 on Body AddOn 1-3 (two jackets, an outfit, a
  badge, a bracelet), Essential DLC Enhancements 1.
- `MS03SurgicalMask` and `DLC03SurgicalMask` also have Mouth Object. It is FO4's
  slot 49, which Mask already takes, so they keep their slots. A hat may cover
  a Body AddOn too (YUP's `DamWarLegionHelm`).
- A Body AddOn piece is headgear when its mesh is skinned to the head (and neck
  or Spine2) alone, as `DamWarFaceMask` and `DamWarLegionHelm` are
  (`headgear.head_only`), so it is fitted to FO4's head. The other seven checked
  also use arm, spine or leg bones and are drawn on the body.
- Fallout 3, Broken Steel and Dead Money were still built from exports made before the fix (found 2026-12-30), so
  `ArmorTeslaPowerFX` and `nvdlc01starletSkelDress` sit undrawn in slot 55 there until those three are exported and
  built again ([#828](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/828)).
- The Hoover Dam battle's soldiers wear both: FNV's NPC records name the mask 149
  times and the helm 26. Builds before this have them bareheaded.

A piece that truly has no slot is a mod's: NVWillow's radio, combat menu,
points checker, tracker, baseball and weapon token, which the player equips to
run a script. FNV draws a piece in each slot it has
(`tesbipedmodelform.cpp`, `flags & (1 << slot)`), so in none it never shows, and
ours has no worn model. FO4 has no armor without a slot, so they take the PipBoy bit's
slot 55 (`item_meshes.SLOTLESS`): nothing the player wears is there, so using
one takes no clothing off. Their type keywords stay FNV's (none). Two such
items cannot be worn at once, as they can in FNV.

How it is drawn:
- Skinned, not face jewelry: the [neck-item](fo4_pipeline.md#neck-items)
  outfit path on FO4's body, third person only, gloves first person too.
- Face jewelry alone (no other head slot): the headgear path, on the head
  in 59. Beside other head slots, see [full helmets](#full-helmets).
- Otherwise (rigid, no worn model, a source fault): no worn model, as
  vanilla's `Armor_BoS_Ingram` (the one FO4 armor with no addon): no
  `MODL`, its own BOD2, FNV's world model or none (`Equipment._unshown`,
  counted `ARMO with no worn model (...)`).

<a id="full-helmets"></a>**Full helmets and mixed slots (built 2026-11-30, not
played).** FNV's Head bit (0x1) had no path, so full helmets kept the
template hat; with the mixed slots below, 43 of the 625 pieces (by EditorID) in
FO3, FNV and their DLCs change path, 23 worn meshes. Such a
piece replaces the face: the meshes carry their own neck caps, a whole skull
(`NVDLC03SkeletonHead`) or face (Ulysses' `UfaceD.dds`), all skinned to
Bip01 Head or rigid. Head is FO4's 30, 31 and 32: vanilla's worn helmets on
32 (FaceGen Head: the raider hoods, hazmat hats, power armor helms) all cover
30 and 31 too. A helmet on 32 hides the hair whatever its brim, so it is
neither tipped to the hair line nor tested to keep the hair top. Head slots
mixed with neck or face-jewelry bits take both games' slots (surgical mask
0x5000: 48, 49, 59); one not on the head (the slave collar, 0x8200, on
Bip01 Neck1) takes the outfit path on 46 and 50. Dismemberment caps
(`MeatCapNeckHead`) no longer show on any worn headgear.

<a id="whole-person"></a>**Outfits that cover more than the body (#358, not
played).** An upper-body outfit used to take the template clothes' slots
whatever else FNV said it covers, so the wearer's own head and hands showed
beside the outfit's. `headgear.outfit_slots` now adds, on the armor and its
addon, FO4's slots for the outfit's FNV head bits (as for headgear above; any
hat bit also hides the hair top) and, when it covers the head and both hands,
the hands (34, 35). In FNV, FO3 and their DLCs:

| FNV flags | Pieces | Now also covers |
|---|---|---|
| `0x1f`, `0xffff` | Dead Money's holograms (used by Old World Blues), Vera's skeleton | the head and the hands |
| `0x7` | `DamWarEnclaveScientist` | the head |
| `0x6` | `OutfitMysteriousStranger` | the hair top (its mesh has the hat) |
| `0x4e04` | the radiation, Enclave scientist, environment and Chinese stealth suits | hair top, hats, glasses, masks |

Such a person's own hands are fitted without the push that keeps gloves outside
FO4's hands, in a mesh of its own (`_whole`). Outfits with the hand bits but not
the head (`0x1c`, `0x14`) keep FO4's hands under their gloves.

<a id="ground-models"></a>**Ground models (built 2026-11-30, not played).**
An armor FNV gives no world model takes one from its worn mesh
(`nif/ground_model.py`): the static conversion in bind pose, without caps,
bare skin or the Pip-Boy wrist, stood on the origin, in a convex box on the
body settings of `armor\raiderarmor04\hatgo.nif` (both games ship it).
Alternate worn textures go on it. Over FO3, FNV and their DLCs, 56 pieces have
a worn mesh and no world model (4 of them a [women's one](#one-sex-armor)
only); 7 have neither and keep the template's. `stats`-mode pieces (children's) keep the template's as
everything else of theirs is.

<a id="one-sex-armor"></a>**Armor with one sex's model (#353, not played).**
FNV gives most hats and suits a men's worn model only, and draws women in it
(`TESBipedModelForm::SetBipedModel`). Five pieces have a women's only:
`OutfitCass`, `CassHat`, and Dead Money's `nvdlc01starletHologramoutfit`,
`nvdlc01Scarlethologramoutfit` and `nvdlc01starletSkeleton`. They counted as
having no worn model, so Cass and Vera Keyes wore the template's Fallout 4
clothes. `item_meshes.worn_models` now gives either sex the other's model when
it has none, fitted to its own body, and the ground model comes from it too.
FNV shows a man nothing in such a piece; no man in either game wears one.

The borrowed model brings its alternate textures (#357, not played): FNV hands
over the whole `TESModelTextureSwap`, so `item_meshes.model_sexes` says whose
model and textures each sex wears. Before, women got the men's mesh in its
plain colors. In the games and their DLC 27 pieces change (FO3 13, Operation
Anchorage 6, Mothership Zeta 1, FNV 6, Dead Money 1): Outcast power armor and
helmets, the T-51b, Tesla and Talon helmets, three head wraps and Three Dog's,
the NCR MP helmet. Two of FO3's are worn by nobody and not built; YUP has 2 more. Both sexes and
the ground model name one MSWP, now written once: the child's police hat had
its record twice in FalloutNV.esm and in Fallout3.esm, with the same content.

Measured over all 695 FO3/FNV armor pieces: 17 newly convert, 0 others
change rule, headgear, body path or fallback. Their look: FNV's mesh on the
body for the two Pip-Boy gloves, the metro car and steamboat armors (51) and
the slave backpack (54); FNV's mesh on the head for the papakha helmet, the
head scar (30) and the test head scar (59); no worn model for the four
Pip-Boys and Pimp-Boys (rigid; 55, FNV's world model) and the five audio
templates (no model at all; 51 or 54). A piece with no biped slot at all (5:
FX and script tokens) still gets no rule: no FO4 armor has an empty BOD2.

<a id="engine-items"></a>**Aid items (built 2026-11-30, not played).** The 7
consumables and the Vault 21 suit that were Fallout4.esm's records are FNV's
own now (FNV's name, model, value, weight and effects). Two stay FO4's because
the engine names that exact form:
- `Lockpick` is FO4's bobby pin: Fallout4.esm's BobbyPin is engine form 0xA,
  which the lockpicking menu counts and breaks;
- `PipBoy` is FO4's Pip-Boy: default object `PipboyCleanObject_DO` names it,
  on slot 60. FNV's is a rigid arm mesh on slot 55, inert in FO4.

Default objects also name the Stimpak (`StimpackObject_DO`), RadAway and Rad-X
(`RadXObject_DO`). The plugin overrides those three DFOB records to name FNV's
items, as it overrides Fallout4.esm's game settings. While the plugin is
loaded they apply in the Commonwealth too, and of two converted games the
last one loaded wins. RadAway was FNV's own record before this, with
`RadAwayObject_DO` still naming FO4's.

FormIDs that moved (xx: the plugin's index; a dependent plugin's references
follow its master):

| FNV/FO3 item | Was (Fallout4.esm) | Is |
|---|---|---|
| `Stimpak` (015169) | `Stimpak` 00023736 | xxF6829B |
| `Morphine` (050F8F) | `MedX` 00033779 | xxF1FE76 |
| `RadX` (015168) | `RadX` 00024057 | xxD68306 |
| `BloodPack` (034051) | `Bloodpack` 00052409 | xxBFA241 |
| `Cram` (08C552) | `Cram` 000330EE | xxC01C47 |
| `PorkNBeans` (08C55E) | `PorknBeans` 000330F0 | xx83B4A9 |
| `SugarBombs01` (08C551) | `SugarBombs` 000330F2 | xxFC9ACE |
| `VaultSuit21` (104184, FNV only) | `Armor_Vault111_Underwear` 0001EED7 | xx8CDA37 |

The ids are the hash alone (a build rehashes one that collides). Export lines
naming the eight: 1,089 in FalloutNV.esm (541 placed, 310 leveled), 1,243 in
Fallout3.esm (1,077 placed).

## <a id="fallout34"></a>Prior art: Fallout 34's stand-ins (read 2026-11-06)

Fallout 34 (Cobalt Mods, [Nexus 110254](https://www.nexusmods.com/fallout4/mods/110254))
converts FO3, NV and every DLC into Fallout 4 on the user's machine, as we
do. Its converter is closed source: a Nuitka-compiled `f34conv.exe`, with
the `.py` files left as empty placeholders. What is below comes from the
31 annotated JSON tables, `pipeline.ini` and `installer.ini` that ship in
installer v0.9.33 (`references/Fallout34 Installer 110254 0.9.33 …/payload/app/mappings`).
**Ideas only:** their code and tables carry no licence, so nothing of
theirs is copied into this repo. The exception is their Havok helper
`f34havok`, which is GPL-3 with its source on GitHub.

**Direction.** Their tables lean toward a Fallout 4 look (FO4 forms,
terrain, weathers, armor visuals and behaviour graphs). Ours keep FNV's
look and leave Fallout 4 stand-ins to the user's table and profile. Their
tables are fixed, decided by their author; ours are user-editable
([how](#how)). They avoid Fallout 4 DLC masters (the FO3 robobrain becomes
a protectron because DLCRobot.esm is not a master); our table can name DLC
and mod forms.

### Creatures

| | Fallout 34 | Us |
|---|---|---|
| Has a Fallout 4 equivalent | FO4 donor NPC (57 skeleton folders, `*` default mole rat); picks almost the same as `_rules.creature` | `stats` |
| No equivalent, own model | 13 creatures keep their FO3/NV mesh and `.kf` clips. The donor's vanilla behaviour graph, character, project and ragdoll stay byte-identical; each donor bone is driven by one FO3 bone, and clips are baked into those bones. FO3 bones beyond the donor's bone count follow their nearest mapped parent bone (gecko tails and tongue use the hound's spare face bones). Donor by body type: FEV hound (gecko, trog, nightstalker, giant rat, spore carrier, centaur), radroach (ants, mantis), feral ghoul (abomination, swamp folk), brahmin (bighorner) | `rig` ([fo4_own_rig.md](fo4_own_rig.md)): the FNV skeleton and our own written graph, all on mole-rat template records; ranged on the securitron, ants, centaurs and spore plants ([ranged](fo4_own_rig.md#ranged)) |
| Securitron | Plain Mr. Gutsy; their swap onto the robot's parts is switched off (the last attempt was invisible) | Own rig on ProtectronRace, SMG and launcher played |
| Mr. House, penthouse computer | Set piece: an invisible protectron plus the pod model as a static | `speaker` |
| Robots with their own model | Zeta drone and securitron clips re-baked from `.kf` onto the Mr. Gutsy rig | none yet |
| Stats | FO3 health ×2, capped at 1.25× the strongest vanilla FO4 NPC of the donor race; attack damage ×0.5; DR% ×2 replaces the donor's armor | FNV's own stats |

The trade-off between the two creature approaches: theirs gets every state
the donor graph has (stagger, injured locomotion, get-up, death) without
writing one, but caps the bone count at the donor's. Ours keeps every FNV
bone and builds each state.

**AnimTextData without the CK.** Their table notes state that the engine
finds an AnimTextData chunk by `BSCRC32(race SAPT folders, lower case,
joined by '|') << 32 | BSCRC32(race behaviour path, lower case)`, and that
they write the file data, speed info and stance sections themselves. This
is a fact about the file format. Checked against the CK's output and every
vanilla file (2026-11-06): it holds for entries with two or more folders,
but one folder is hashed in its authored case
([ids](research/anim_text_data.md#ids)). 98% of what the CK step writes is gun
entries, not our rigs; what replacing it takes is in
[anim_text_data](research/anim_text_data.md#writer).

### Items

| | Fallout 34 | Us |
|---|---|---|
| Weapons | About 200 mapped onto 67 FO4 templates. Three policies: becomes the FO4 form, FO4 look, or FO3 mesh lined up on the template. Damage = template's FO4 damage × FO3 weapon ÷ the FO3 weapon named as the template's counterpart | 108 entries plus gun_choice with matched parts; melee on FNV meshes |
| Armor | Their note says FO3 outfit meshes cannot be converted yet. Each outfit is an FO4 ARMO layered from FO4 pieces (fatigues plus combat-armor pieces), 235 entries; DR ×2.5, rad resist ×4 | FNV's meshes on FO4 bodies (`fnv`), by biped slot |
| Shared items | Automatic: an FO3 item with the same display name as an FO4 item becomes that item, unless it is a quest item, has a script, or the FO4 target has one; a reviewed list covers differing names, an exclude list blocks matches. Clutter statics using the same model take the FO4 mesh | 7 consumables by hand |
| Aid | 49 substitutions, foods on templates by type, a table mapping effects | per record |

### World and looks

| | Fallout 34 | Us |
|---|---|---|
| Terrain | 50 land textures mapped to FO4's | FNV's textures and blending |
| Trees | 9 FO3 trees become FO4 trees, scaled to size; shrubs on open ground rebuilt as clusters fitted to the slope | FNV's own |
| Water, climate, weather, imagespace | Mapped to FO4 forms (54 water types) | FNV's converted; FNV's grading baked into an FO4 LUT |
| Hair | FO3 hair meshes ported; 15 mapped to FO4 hair, 57 beard combinations | FO4 hair matched by coverage ([hair](fo4_spikes.md#spike-2-hair)) |
| Lighting | Added fills, lamp halos and god rays, tuned live per named area | FNV's lights and lighting templates |

### Ideas worth taking

- **The automatic shared-item matcher** (same name, no script, not a quest
  item, reviewed exceptions), as a `_rules` entry beside the table.
- **Reusing a donor's behaviour graph as-is** for creatures whose body type
  fits a vanilla one, as a cheaper alternative to writing our own graph.
- **The AnimTextData key** above, to drop the CK from own-rig builds.
- Their per-creature placement offsets (the ceiling turret's measured
  height) are heuristics: fork only, never in an upstream PR.
