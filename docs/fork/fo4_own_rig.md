# FNV creatures on their own rig (design)

A fourth creature mode beside `fnv`, `stats` and `item`
([fo4_replacements.md](fo4_replacements.md)): the FNV creature keeps its own
skeleton, body, clips and behaviour, written as Fallout 4 files, on a race
copied from a vanilla template. The gecko was the first played
([fo4_spikes.md#own-rigs](fo4_spikes.md#own-rigs), tests 18–51); the mantis,
cazador, securitron and the ranged rigs followed (below). Everything
the played gecko needed, and why, is in
[fo4_spikes.md#own-rig-ragdoll](fo4_spikes.md#own-rig-ragdoll) and the
notes before it.

See one beside FNV's original without a build:
[the creature viewer](fo4_creature_viewer.md).

## <a id="stages"></a>Stages

1. **Havok 2014 files** (done): `fo4_import/havok/packfile.py`,
   `packfile_write.py`, `graph.py`
   ([fo4_spikes.md#own-rig-code](fo4_spikes.md#own-rig-code)).
2. **The gecko through a rig table**, as mode `rig` in `creatures.py`
   (done 2026-10-27: [parity](#parity)).
3. More creatures: each a table entry plus whatever its body plan needs
   (12 rigs built: [remaining](#remaining)).

## <a id="table"></a>The rig table

`fo4_import/data/creature_rigs.json`, keyed by FNV skeleton folder
(`creatures\\nvgecko`). An entry names what FNV's files cannot say:

| Key | Gecko | Use |
|---|---|---|
| `project` | `FNVGecko` | file and folder names (`Actors\FNVGecko\…`), MOVT `MNAM`, `iState_<project>` |
| `template` | `MoleratRace` etc. | the vanilla race, body parts, skin, movement type and NPC copied |
| `clips` | `Idle: mtidle.kf`, … | FO4 clip role → FNV `.kf` (roles: Idle, TurnLeft, TurnRight, WalkForward, RunForward, CombatIdle, attacks) |
| `attacks` | `AttackLeft: meleeStart_Left`, … | attack clip → melee event, power or not, label |
| `parts` | `Pelvis: Bip01 Pelvis`, … | template body-part node → our bone |
| `pose_bones` | `Bip01 Pelvis`, `Bip01 Spine4`, `Bip01 R UpperArm` | the pose matcher's ragdoll bones, in the template's roles (pelvis, chest, upper arm) |

The mode's entry in `replacements.json` reads
`{"use": "Fallout4.esm|EncMolerat01Template", "as": "rig"}`: the NPC to copy,
as `stats` does; the race comes from the rig table.

## <a id="modules"></a>Modules

- `fo4_import/rig/assets.py`: `skeleton.hkx` (animation skeleton only,
  `anim_fo4`), clips with root motion (`kf_decode` → `anim_fo4`, motion
  patched with `packfile`), `skeleton.nif` (FNV's ragdoll through our writer, `hknp_ragdoll`, plus
  `CharacterController`/`CharacterBumper` phantoms, BSXFlags 0xC6, `BSBound`),
  the skinned body and its materials.
- `fo4_import/rig/behavior.py`: the root graph (creature states inline,
  `RagdollAndGetUp` on a pose matcher, the `DeathAnimation` step), character
  and project from the template's files in the game archives.
- `fo4_import/rig/records.py`: RACE, BPTD, ARMO/ARMA, MOVT (the form
  version's `SPED` layout) and the action IDLEs, on the template's records.
- `fo4_import/rig/build.py` (`project_file_data`): the project's
  AnimationFileData. The rest of its AnimTextData is written after the plugin
  ([below](#anim-info); id rule and formats:
  [anim_text_data](research/anim_text_data.md#ids)).
- `creatures.py`: mode `rig` calls these once per skeleton folder and writes
  the NPC as `stats` does, on the rig's race.

### <a id="body-parts"></a>Body part names (V.A.T.S.)

A rig's BPTD is the template race's on the creature's bones (the table's
`parts`). V.A.T.S. shows each part's name (BPTN), and until 2026-10-31 that
name was the bone's (`Bip01 Head`): the template's is a Fallout4.esm string
ID. Now each part takes the name of FNV's part covering its bone: FNV's
BPTD on the rig's skeleton folder (its MODL) names each part (BPTN) and the
node it starts at (BPNN), and a part covers that node's subtree, so the
bone and its ancestors are searched nearest first (`limbs.covering`; the gecko's
Head sits on `Bip01 Neck1`). A bone no FNV part covers (Root, a pelvis
above FNV's parts, all of the raven's and spore carrier's) takes the
template's own name through Fallout4.esm's strings.

### <a id="segments"></a>Body mesh segments (V.A.T.S. hit chances; built 2026-11-29, not yet played)

V.A.T.S. sees each body part through its body mesh segment, which is the
part's Geometry Segment Index in BPND (byte 78). Until now, every own-rig
body shape had two segments, as vanilla `Dogmeat.nif` does: an empty one,
then one with every triangle. The parts keep the template's indices: the mole
rat's head is 1, torso 2, legs 3 to 6, and its ankles and root are 0. Played
2026-11-29: on the gecko and the mantis, only the head showed a chance (43%).
Every other part showed 0, because its segment did not exist.

Each triangle now goes to the segment of the part covering the bone its
corners are weighted to ([a limb FNV cuts](#gore) goes by FNV's partition
first). `limbs.mesh_segments` finds that part, nearest ancestor first
(`covering`), the torso first on a bone two parts share; `assets.by_weight`
sums the three corners' weights per segment. A part on segment 0 covers nothing, as vanilla leaves it
empty. A bone no part covers (Root, WEAPON) takes the segment covering the
rig's `default_part`. The segment map is part of the body's cache key.

### <a id="gore"></a>Severed limbs and gore (D10; fixed in code 2026-12-13, not built)

**Code:** `fo4_import/rig/limbs.py`, `records.body_parts`,
`assets.in_segments`, `outfit.cap_segments`.

Until now `body_parts` kept only the template's two hit-reaction flags and
`assets` dropped FNV's dismemberment caps, so no own-rig creature lost a limb
or blew up. FNV's own data holds all of it: each body part's flags, explode
chance, debris, explosion, impact sets and limb model (BPTD), and in each
body NIF one skin partition per limb plus the caps of both wounds.

**How FO4 does it** (read in Fallout4.exe and measured on `RadRoach.nif`).
A cut part hides the mesh segment its BPND names and shows that segment's cap
sub-segments: user index 100 is the cap on the limb, 101 the cap on the body.
Both are hidden until then. The flag 0x10 (Meat Cap Sever) cuts on the segment
alone, without the cut planes a `.ssf` file gives. A sub-segment also names its
bone by the CRC-32 of its lower-case name (`limbs.bone_hash`); the engine does
not compare it.

**What we write:**

- *Which part.* `limbs.matched` pairs each template limb with the FNV part on
  or below its bone and moves it to FNV's node. A part FNV cuts that no
  template limb stands for (middle legs, wings, antennae, tongues, a
  securitron's antenna) becomes a new part on segment 7 + its FNV type, with a
  BPTD type no other part has: FO4 keeps one part per type.
- *Which triangles.* A triangle in a limb's FNV partition goes to that limb's
  segment, any other by bone weight, never to a limb that has a partition.
  FNV's caps (100 + type on the limb, 200 + type on the body) become
  sub-segments 100 and 101. FNV's 1000 + type partitions stay on the body: the
  body caps sit on their border with the limb, not behind them.
- *Which numbers.* `limbs.Gore.bpnd`: Severable and Explodable from FNV, with
  debris, explosions and impact sets made by the same makers as destructible
  objects and thrown weapons. The explode chance is
  `iCombatExplodePartChance` 75 x the part's percent, or the part's percent
  alone when FNV marks it Absolute. A part that always explodes is not
  Severable. FO4's chance to cut a living creature's limb is 0.

**Reach.** 21 own rigs; FNV cuts or blows up 102 limbs on 17 of them, 24 of
those on parts only FNV has. The raven and the spore plant have no such limb,
nor have Anchorage's Chimera and spider mine. The Think Tank's bodies have no
caps in FNV either.

**V.A.T.S. changes with it.** Parts now sit on FNV's nodes (a gecko's leg
starts at the calf, its head at `Neck1`) and take its names where the template
bone was above FNV's, and the added parts can be targeted, as in FNV.

**The explode setting stays FO4's 0.** D11 carried `iCombatExplodePartChance`
75, but FO4 rolls it flat for any crippled Explodable part (0xcb5350) after
the part's own chance, so every such part blew up at 75 % or more against
FNV's 75 % x part. The percent is now in each part and the setting is left
alone, which also puts FO4's own humans and creatures back on their parts' own
chances.

**Drift left:** FO4 rolls `iCombatDismemberPartChance` for intact limbs too
(FNV only for crippled ones); its torso never explodes from this roll (FNV's
raven and centaur torsos can); a securitron's face screen stays when its
head goes, being a shape of its own.

### <a id="model-names"></a>Body model file names

A body is named after its FNV parts joined by `+` (`build.body_name`), and
that name keys the skin's FormIDs. The Think Tank's bodies
join seven parts, up to 197 characters. Under
`F3NV - Old World Blues\Meshes\Actors\FNVBrainBot\CharacterAssets\` six of
them reached 292 characters, past Windows' 260-character path limit. With
the DLC enabled the game crashed within a second of launch, before the crash
logger wrote anything; it booted with the DLC off (2026-11-07). Before that
fix, every other mod folder's longest path was 214 characters, in the base
game.

So the file is `records.model_file(name)`: the name itself up to 64
characters, else the first part's stem, `+` and 12 hex digits of the SHA-1
of the lowercased name. `build.model` writes that file and `records.body_path`
names it, so the mesh and its ARMA agree. The skin's FormIDs still come from
the full name, so nothing moves.

### <a id="skin-names"></a>Skin and addon names

`records.skin` names the skin and its addons after `model_file` too (#845).
As the game dresses an actor it writes `<ARMA EditorID> (<FormID>)[<n>]/<ARMO
EditorID> (<FormID>)` into a 260-byte buffer with `sprintf_s` (Fallout4.exe
1.11.240, RVA `35A3A7`), and text that doesn't fit ends the program: exception
`0xC0000409`, a Windows dump and no crash log. Entering the Think Tank did that
(2026-12-30): its five bodies' names and Dr. Mobius's made 367 to 417
characters. Those six were the only ones over the limit in 45 built plugins;
FalloutNV.esm's longest was 259, one short of it, Fallout3.esm's 106 and
vanilla Fallout4.esm's 126.

### <a id="missing-body"></a>A body file that is missing

The Long 15's four vultures (`ALWBVulture`, `ALWBWildVulture`, two more) name
`vulture.nif` and `vulture2.nif` on New Vegas's raven rig. Neither New Vegas
nor the mod ships those files, and reading one ended the build (#592).
`build.with_body` leaves out a missing part and counts it as a source fault.
A creature with no part left wears the body of the first creature on its rig
that has one, here the raven; with none, it stands in as its Fallout 4 target.
FO3/FNV would show no body at all.

24 of New Vegas's creatures and 30 of Old World Blues' miss a part too, but
all of them stand in as a Fallout 4 creature or a speaker, whose FNV body is
not read.

## <a id="anim-info"></a>AnimTextData: ours since 2026-11-11

The game reads a race's graphs through AnimTextData: animation offsets,
speed info, stance data, clip generator data, event info, file data, dynamic
idle data and the persistent subgraph list. Until 2026-11-11 the Creation
Kit wrote them (`-GenerateAnimInfo:<plugin> Data Data --speed --stance`,
through MO2), 233 s a build. The build now writes them itself after the
plugin (`build_finish._anim_text`, `havok/anim_text.py`,
[ours](research/anim_text_data.md#ours)); the CK stage and its lists beside
the plugin (`<plugin>.animinfo.txt`, `.animinfo.key`) are gone.

What running the CK through MO2 taught. FaceGen ran it too until
2026-11-24; no build step runs the CK now, and
`fo4_import/pipeline/creation_kit.py` keeps only the profile lookup and
where MO2 sends the CK's files:
- MO2 sends the files the CK creates to the selected profile's custom
  overwrite for the Creation Kit, else to `overwrite`
  (`creation_kit.output_dir`).
- The CK edits a file that already exists in a mod in place. Once the build
  was deployed, the deployed mod held every AnimTextData file, so the CK
  edited those and nothing reached `overwrite` (found 2026-10-31): two
  rebuilds collected 0 files and the CK ran on every build.
- It also edits `CreationKitPrefs.ini`, `ckpe.log` and the `Logs` folders in
  the game folder in place.

## <a id="graph-check"></a>The graph checker (built 2026-11-13)

`py -3.14 -m tools.validate.fo4_graph_check <plugin> [--data DIR] [--race
EDID ...]` checks a built plugin's creature graphs and AnimTextData offline,
for the mistakes that cost the gecko spike its frozen builds
([spike 4](fo4_spikes.md#own-rig-graph-contract)). It checks every race with
a graph in the data folder (the default is the plugin's folder), with the
game's archives behind it. That covers our rigs, any FO4 mod's creatures, or
vanilla's when it is pointed at `Fallout4.esm`. It follows each race's
project to its root graph, its subgraph entries, and the files those load
through `hkbBehaviorReferenceGenerator`. It exits 1 on an error.

**Errors** (each was a freeze or a dead attack in play):
- **Names.** The root lacks a name a third-person subgraph entry's graph
  uses (test 12). First-person graphs attach to the first-person root, so
  they're skipped.
- **Wildcards.** A wildcard transition flagged neither local (0x800) nor
  global (0x400). Havok ignores it, so its event is "not processed" (test
  15).
- **Clip names.** Two clip generators in one graph share a name (test 21).
- **iState.** Two `iState_` variables start at the value `iState` starts at.
  The game maps an `iState_<name>` value to the MOVT named `<name>`, so it
  picks one at random: the gecko with the mole rat's `iState_Molerat`
  (tests 29–40).
- **Attacks.** An attack state never raises `attackStop`, so the creature
  attacks once (test 23). The event may be raised on exit, by its
  generators, by a state its transitions lead to (a combo), or on exit of a
  state holding its machine (the deathclaw's `Attack_State`).
- **Clips.** A clip the root graph plays is missing from its project's file
  data, or a clip a file data lists is not there.
- **AnimTextData.** A required file is missing:
  - the project's `AnimationFileData\<project>.txt`;
  - the root graph's `AnimEventInfo`;
  - each entry's `AnimationFileData` and `DynamicIdleData`, unless the
    persistent list names the entry.
- **MOVT speed.** A SPED whose size isn't its form version's layout: 112
  bytes from version 104 (the gecko's 17 floats at 131, tests 29–40).

**Warnings** (legal in vanilla):
- The root lacks `PickNewIdle`, `Ragdoll`, `SoundPlay`, `weapEquip`,
  `weaponDraw`, `weaponSheathe`, `bAnimationDriven` or `camerafromx/y/z`.
  Every vanilla root has them but the vertibird's, which has a subgraph.
- An attack event no graph names. The cat's 15 have none: cats never
  fight.
- `iState_` variables sharing another value. The super mutant's
  `iState_SuperMutantBlocking` and `iState_NPCBlocking` both start at 5.
- An `iState_` naming no MOVT: Liberty Prime, the deathclaw's sprint, the
  companion protectron.
- AnimTextData loose in the data folder. All 35 installed mods pack theirs,
  but packing alone fixed nothing in test 11, and loose files were never
  tested. The deployed mod has them loose while a build is between the
  plugin write and the Main archive.

**Measured (2026-11-13):**
- **Our 12 rigs** in the built `FalloutNV.esm`: 0 errors, in 4 s.
- **The Fallout 3 build's giant ant** has no `AnimationFileData` for its
  subgraph entry (`7046690657184703767`). The FNV build has one only as a
  leftover from an older build (dated 2026-11-12, kept because `prune`
  doesn't own that folder). No current code writes an own-rig entry's file
  data: `rig.build` writes only the project's, and `gun_clips` only gun
  entries'. Fixed 2026-11-13 (`anim_text.entry_file_data`, commit
  `188c76d0`), in every build since:
  [entry file data](research/anim_text_data.md#entry-file-data).
- **The gecko's graph broken again in memory** the spike's ways: every
  break is reported, the clean graph nothing.
  - wildcards at 0: 3 machines;
  - `PickNewIdle` gone;
  - `iState_Molerat` added at 0;
  - attack exits cleared: 4 states;
  - a shared clip name.
- **All of `Fallout4.esm`:** 45 races with graphs, 0 errors, 47 warnings, in
  43 s. Reading each data folder's archives once made this 11 times faster
  (473 s).

The first version took the spike's rules literally, and vanilla broke them
1,427 times on 17 creature races:
- **Names.** The vertibird's root lacks the fixed root names. First-person
  subgraphs don't carry the race root's names.
- **Wildcards.** The spike's "every vanilla wildcard carries 0x800" is
  wrong. Over vanilla's 147 actor graphs, 1,299 wildcards carry 0x800, 360
  carry 0x400 and 229 both. None has neither.
- **iState.** "Only its own `iState_` variable" is too strong. 16 vanilla
  graphs have several (the deathclaw's default, hard turn and sprint), each
  at its own value in 15 of them.
- **ClipGeneratorData.** No vanilla root graph has it (17 of 17), so only
  `AnimEventInfo` is required there.
- **Clips.** Shared graphs (furniture, ambush) name clips an entry's folders
  lack, so an entry's file data is only checked for listed clips that are
  missing.

## <a id="nightstalker"></a>Second creature: the nightstalker (2026-10-27)

A table entry only, to check the gecko's code holds for another ground
biter. The nightstalker shares 14 of its 53 bones with the gecko (its back
legs are `Bip01LCalf…`, its front legs `Bip01LUpperArm…`, with a five-bone
tail, a seven-bone spine and a five-bone neck). It has every clip role the
gecko uses (FNV spells its walks `mtfoward.kf` and `mtfastfoward.kf`), with
footfall, hit and `Enum: Auxiliary` sound keys, and one body NIF. Its
ragdoll covers pelvis, spine 1 and 4, neck, head, the legs and the tail,
so the pose bones are `Bip01 Pelvis`, `Bip01 Spine4` (the top spine body)
and `Bip01RUpperArm`. Template: the mole rat's, as the gecko's. Its 38
FNV creatures are placed in caves (Jacobstown, Sulfur caves, Vault 19,
the sewers).

## <a id="mantis"></a>Third creature: the giant mantis (played 2026-10-27)

A table entry only, on the mole rat template as the gecko and nightstalker
(it was a `stats` copy of the stingwing, so it had the stingwing's body).
It has every clip role the gecko uses (`locomotion\mtforward.kf`,
`mtfastforward.kf`). Its 41 bones are an insect's: `Bip01 Root` (the
pelvis role), `Thorax00`/`Thorax01`, neck, head with antennae, the
raptorial arms `LeftArm00-02`/`RightArm00-02` (the template's front legs),
four walking legs `Front/Back Left/Right Leg00-03` (the back pair the
template's back legs), the abdomen `Gaster00-01` and four wing bones. Its
ragdoll has 25 bodies; pose bones `Bip01 Root`, `Bip01 Thorax00`, `Bip01
RightArm00`. Checked before play against every rule the gecko's tests
found: the pose bones are in the written ragdoll (0, 2, 9), the graph
carries only `iState_FNVMantis`, the four `meleeStart_*` events and
`attackStop`, and the movement type is the 28-float layout (walk 44.9,
run 279.8, sprint 489.6 from the FNV clips' root speeds).

## <a id="cazador"></a>Fourth creature: the cazador (played 2026-10-27: moves, attacks, its poison and FNV's woozy screen effect land)

A table entry, on the mole rat template; it had no rule, so no cazador
converted. FNV's cazador, like FO4's flying insects, is a ground actor whose
clips hold the body in the air, so the mole rat's movement type carries it.
It has the gecko's clip roles (`locomotion\mtforward.kf`,
`mtfastforward.kf`; `h2h*` attacks). Its 62 bones hang from `Bip01 Root`
(the thorax: the pelvis role): six legs `Front/Mid/Back Left/Right
Leg01-04` (front as the template's front legs, back as its back legs), the
neck and head (with antennae and mandibles), a four-bone tail ending in
`Bip01 Stinger` (the spine roles), four wings. Its ragdoll has 42 bodies;
pose bones `Bip01 Root`, `Bip01 Neck`, `Bip01 FrontRightLeg01`.

**Attack spells on an own rig.** A rig's race lists its attacks with no
spell, so FNV's unarmed attack effect (the cazador's `CazadorPoison`, the
nightstalker's `NightstalkerPoison`, the golden gecko's radiation) never
landed. A rig creature with one now gets its own attack list, as a stand-in
copy does: ATKR its race, the race's attacks at its combat style's
power-attack share, each casting its spell (`Rigs.attacks`,
`creature_attacks.with_spell`; [attack spells](fo4_pipeline.md#attack-spells)).

## <a id="remaining"></a>The remaining creatures (built 2026-10-27; ants', centaurs' and spore plants' ranged attacks played 2026-10-28)

Every FNV creature folder with no rule, decided by body plan and attack:

| Folder | Mode | Why | Pose bones |
|---|---|---|---|
| `nvgiantrat` | rig | the gecko's clip set, a ground biter | `Spine0`, `Spine3`, `R UpperArm` |
| `giantant` | rig | the gecko's clip set; the fire ant's breath (`2hl`, `ProjectileNode_Fire`) is a creature gun ([ranged](#ranged)) | `Spine`, `Head`, `R UpperArm` |
| `queenant` | rig | three attacks (no forward power); her body hangs off a tail chain under the root | `Spine1`, `Head`, `R Thigh Front` |
| `nvsporecarrier` | rig | a biped; turns in `locomotion\` | `Bip`, `Spine1`, `R UpperArm` |
| `centaur` | rig | power attacks `h2hattackleft/rightpower`; front legs `L/R Thigh`, back legs `L2/R2 Thigh`; its spit is a creature gun ([ranged](#ranged)) | `Spine`, `Neck`, `R UpperArm` |
| `nvsporeplant` | rig, immobile | every movement role its idle (root speed 0: `Builder.root_speed`), the melee lash `h2hattackright`; its spore spit is a creature gun ([ranged](#ranged)) | `Spine02`, `Neck02`, `LeafR1 01` |
| `nvraven` | rig, immobile | only `mtidle.kf`; no attacks | `RigPelvis`, `RigTorso`, `RigTail02` |
| `sentryturret`, `minisentryturret` | stats on `EncTurretBubbleLaserTemplate` | FO4's own ceiling/wall turret, its own weapon; the other bubble turrets are template actors on it | |
| `robobrain` | stats on `EncProtectron01Template` | a gun user (the rig is melee only); FO4's robobrain is DLCRobot's | |

Scratch builds of Vault 22e, the Nellis generator, the rat cave, the South
Vegas ant mound, the Securitron vault, a North Vegas house and two centaur
cells: every rig's pose bones are in its written ragdoll, its graph carries
only its own `iState_`, and its movement type is the new layout. Two fixes
on the way: a clip with no root motion (the immobile rigs' idle in every
movement role) has speed 0, and `ragdoll_bones` decodes only
`hknpRagdollData` (the centaur's ragdoll has `hknpSphereShape` bodies,
which the layout table lacks: `packfile.read(only=...)`). Stand-in copies
now drop the stand-in's short name too (SHRT: the turret's and
protectron's, which the leftover check caught).

Not creatures and not rigs: the `marker_creature.nif` records (33
Fallout 3 leftovers, none placed in FNV, not converted) and FNV's talking
machines (Mr. House's screen 365 lines, Yes Man's mainframe 134, Festus 91,
Mr. House's pod 10: no ragdoll, two to seven body parts), which convert as
mode `speaker` ([talking machines](fo4_creature_audit.md#talking-machines)).

## <a id="ranged"></a>Ranged attacks (securitron SMG and launcher played 2026-10-28)

**Played:** Victor (Goodsprings) fires his SMG repeatedly, walking or
standing, his gun arm aimed at the target, and fires rockets level from his
left arm.

**One gun per slot, as the robots (played 2026-10-28).** With all of
Victor's guns in the right hand he only ever held the SMG (he chased the
player with it at 1333 units, past its FNV max of 1024): only one gun fits
a slot. FO4's robots never switch guns: each sits
in its own equip slot, all equipped at once, and the AI fires whichever
suits, passing its slot with the fire action. So each securitron gun copies
an FO4 gun in the slot FNV mounts it on: the SMG `SentryBotRightMinigun`
(right hand, 0), the launcher `SentryBotLeftMiniRocketLauncher` and the
laser `Protectron01LeftArmLaserGun` (left hand, 1: FNV's
`ProjectileNode_Launcher` and `_GatlingLaser` are both under `Bip01 LHand`),
the missile `SentryBotRightShoulderClusterLauncher` (right shoulder, 3:
FNV's `ProjectileNode_Missle` is on `Bip01 Body`).

**Equipping them all (`rig/gun_mods.py`).** Guns in the NPC's inventory
list are not all equipped: FO4 equips the one it rates best, and with the
SMG and launcher in two slots Victor still fired only the SMG (one rocket
in one test, none in the next; played 2026-10-28). A robot's guns come from
its part mods instead: `Bot_HandLeftProtectronClaw_Lasergun01` is an actor
object mod (form type `NPC_`) at attach point `ap_Bot_HandLeft` whose one
property, ForcedInventory (value type form, function Add, second value
440), adds `Protectron01LeftArmLaserGun` forced equipped. The bubble
turrets do the same without robot parts: the NPC offers `ap_TurretWep`
(APPR) and its object template's default combination includes
`Bubble_Turret_Ballistic3shot`; the vertibird offers two gun points. So a
rig NPC offers one attach point per equip slot (`FNV_ap_GunSlot<EQUP>`) and
includes one ForcedInventory mod per embedded gun copy (`FNV_mod_Gun<FNV
FormID>`), the guns left out of its inventory list (their ammo stays). Our
combination and mod DATA match the turret's byte for byte. FO4's WEAP
Min/Max Range is damage falloff, not an AI range (CK wiki, Weapon), so FNV's
ranges below change no gun choice.

**Each slot's node (race ZNAM).** A race names the node each equip slot's
gun hangs on in a ZNAM after that slot's QNAM: the robots' `C-HandRight`,
`C-HandLeft` (connect points in their part meshes), the vertibird's
`GunParent_R` and `GunParent_L`. The eyebot names none and has one gun.
With ZNAM dropped, Victor's force-equipped launcher never reached the left
hand: `GetEquippedWeapon` (equip index 0-4, `TraceEquipped`) showed the
SMG in 0 and nothing in 1 (played 2026-10-28). So each gun's slot names its
node: `WEAPON` for slot 0, `WEAPON<slot>` for the others
(`table.weapon_node`), each on the FNV node that gun fires from (the
table's third gun field).

**Range.** FNV's AI picks the gun whose Min/Max Range (WEAP DNAM at 44)
covers the distance to its target: the securitron SMG 128-1024, laser
0-1750, launcher 10-2000, missile 50-1536. An embedded gun copy takes FNV's
range over its FO4 template's (`Equipment._weapon`). FO4 also scales damage
past Max Range; the export drops both fields, so they are read from
FalloutNV.esm (`_fnv_fields`). Human guns keep their FO4 ranges. No
converted gun loses damage past its range any more
([no falloff](fo4_pipeline.md#no-falloff)).

How a Fallout 4 creature fires a built-in gun, from the eyebot, the
turrets, the robots (`Actors\CreateABot`) and the Capital Wasteland
Centaurs mod's spit (a working custom-rig ranged creature):

- **The weapon** is an embedded gun in the creature's inventory, in an
  equip slot its race lists (QNAM), the race's equip types (VNAM) allowing
  Gun (0x200). Every vanilla creature gun has a magazine of 0 (never
  reloads) and none but the turrets' has Charging Attack (0x200, fired
  through `TurretFireCharge` → `attackCharge`). FO4 does not spend a
  creature gun's rounds.
- **The start is an IDLE**: action `ActionFireSingle` (or `ActionFireAuto`
  for an automatic gun) → an IDLE whose DNAM is the creature's root graph.
  The robots hold a root IDLE with no event under the action and one child
  per slot under it, `GetActionDataByte == <slot>` (function 747: the
  firing gun's slot, 0 right arm, 1 left arm, 2 head, 3 right shoulder, 4
  left shoulder, the race's QNAM order), each sending its slot's event.
- **The shot** is the event `weaponFire`, its payload the slot (a robot
  clip's annotation `weaponFire.<slot>`; single-gun creatures use plain
  `weaponFire`).
- **The graph around it**: the firing state raises `AttackState<slot>`
  "Enter"/"Exit" (single-gun creatures `attackState`), and the combat idle
  raises `ReadyState` "Enter". FO4 fires once per `ReadyState`: raised only
  on entering combat, Victor fired once; raised again after each shot, he
  fires steadily. The robots' firing is a layer over their arms
  (`RightArmAttack` and the like, blended with bone weights over combat
  locomotion, idling on that same locomotion), so they aim while walking.

The rig, for a table entry with `guns` (clip role → equip slot):

- **Records** (`records.fire_idles`): for `ActionFireSingle` and
  `ActionFireAuto`, the robots' tree, each gun's child sending
  `rangedAttackStart<slot>`; the race adds Gun to its equip types. The
  securitron's template race is `ProtectronRace` (talking needed it:
  [talk](#talk)), whose QNAM gives the slot numbers.
- **Graph** (`behavior.Builder.arm_layer`): combat locomotion blended with an
  arm machine over its guns' bones' subtrees (every bone without any). The
  arm machine idles on the locomotion itself, raising `ReadyState` "Enter"
  on each return, and enters a gun's state on its `rangedAttackStart<slot>`
  from anywhere: that gun's clip, blended over the locomotion on that gun's
  own bones only, with `weaponFire` (payload the slot) at each FNV `Hit`
  key, `AttackState<slot>` around it, `AttackEnd` 0.2 s before the clip's
  end but after its last shot (`ranged_end`: FNV's `1hpattackleft` is
  0.17 s long). A shot carried as a `weaponFire` annotation in the clip file
  never fired; the graph trigger does. Each clip moves only its own arm
  (the securitron's guns: `Bip01 RShoulder` for the SMG, `Bip01 LShoulder`
  for the launcher and the missile): with the launcher's clip on both arms
  and every shot leaving the right arm, its right arm turned 35-46° per
  joint from the aim and Victor fired one rocket into the ground (played
  2026-10-28). A gun fires no sooner than the blend into its state ends
  (`shots`, `ATTACK_BLEND` 0.1 s): FNV's launcher barrel is level in
  `2hlattackleft` (-1.4° pitch) but 29° down in the combat idle `1hpaim`,
  and its `Hit` key at 0.033 s caught the arm a third of the way up (-17.6°),
  so the rockets hit the ground ahead of him (played 2026-10-28). The SMG's
  barrel is level in both.
- **Skeleton** (`assets.move_weapon`, `add_fire_node`): each gun's node
  (`weapon_node`; FNV's `WEAPON` moved for slot 0, a new node otherwise) sits
  on that gun's FNV fire node, turned so its +Y runs level ahead (model +Y)
  with +Z up in its clip's pose at the first shot, the root unmoved
  (`aim_turn`, `build.gun_nodes`), with `ProjectileNode` under it; FNV's keys
  for `WEAPON` are dropped. FNV takes only the fire node's place and fires
  at its target; FO4 fires along the node. Through the securitron FNV's
  nodes' +X ran down the barrel (6° off level ahead for the SMG), but the
  spore plant's points 84° up at its shot.
- **Inventory** (`Creatures._ammo`, `Equipment._weapon`): FNV's guns on
  table copies of FO4 creature guns (not playable: embedded or not), with
  FNV's count of their ammo (else `ARMED_AMMO`, 100); a creature gun copy
  keeps its template's magazine of 0.
- **Slots** (`records.with_slots`): the table names each gun's equip slot
  by its EQUP EditorID; it becomes the slot's index in the race's QNAM list,
  a slot the template race lacks added after its own (the mole rat's race
  has only RightHand and LeftHand; the mirelurk hunter's spit is MiddleHand).

**Creature guns (played 2026-10-28: fire ants flame, centaurs and spore plants spit, level at the player).** A clip fires on `Hit`
and on `Fire` (an attack loop's start: `SHOT_KEYS`). Each plays over every
bone (no `bones` in the table: the whole attack).

| Rig | FNV weapon | FO4 template | Slot | Clip | Fire node |
|---|---|---|---|---|---|
| `giantant` | fire ant `Flame2HL` (worker, soldier, guard) | `Protectron02RightArmFlamer` | RightHand | `2hlattackspin` (`Fire` at 0.367 s) | `ProjectileNode_Fire` |
| `queenant` | `MS04FireAntQueenFlame2HL`; `QueenAnt2HL` (acid, not placed in FNV) | the flamer; `WeapMirelurkhunter01` | RightHand; MiddleHand | `2hlattackright` | `ProjectileNode_Fire` |
| `centaur` | `CentaurSpitMissile`, `CentaurEvolvedSpitMissile` | `WeapMirelurkhunter01` (acid spit) | MiddleHand | `2hlattackleft` | `ProjectileNode` (head) |
| `nvsporeplant` | `SporePlantSpitMissile` | `WeapMirelurkhunter01` | MiddleHand | `2hrattackleft` | `ProjectileNode` (orifice) |

Fallout4.esm has no embedded spit gun; the mirelurk hunter's is a creature
gun (not playable, magazine 0, `AmmoMirelurkHunter` → `MirelurkHunterSpitProj`)
without the Embedded flag, as are the bloatfly's and mirelurk queen's.

FNV picks a gun's clip by its animation type, each aiming its own arm or
mount: the securitron SMG (pistol, type 3) `1hpattackleft`, the right-arm
machine gun; the laser (type 7) `2hrattackleft`, the left arm; the launcher
(type 9) `2hlattackleft`, the left arm; the missile (type 8) `2hhattack*`,
the body. The table has one clip per slot: `RangedAttack` (slot 0,
`1hpattackleft`), `RangedAttackLeft` (slot 1, the launcher's
`2hlattackleft`, also played for the laser: drift) and
`RangedAttackMissile` (slot 3, `2hhattackleft`, its body motion outside
the arm layer). Its body
is several NIFZ parts merged into one (`build.body_name` joins them with
`+`); its face screen, a rigid part, was missing until
[rigid parts](#rigid-parts) (built 2026-11-02, not played).

## <a id="talk"></a>Talking (played 2026-10-28: Victor talks in Goodsprings)

**What made it work:** the race. On a race copied from the mole rat's
Victor never spoke; with `ProtectronRace` as the securitron's template race
(the race he talked on as a stand-in) his greeting played and the whole
Goodsprings conversation works. The talk states below were built first and
are kept (the robots' graph has them); whether the engine needs them was
not split out.

Victor (a securitron on the rig) kept his Talk prompt but never opened
dialogue, though his force greet ran, the greeting accepted him and his
voice folder had the silent greeting file. He had talked as a protectron
stand-in, whose race borrows the robots' graph (`ProtectronRace` SRAC →
`AssaultronRace` → `CreateABot\Behaviors\ProtectronWrappingBehavior.hkx`).
That graph carries `DialogueBehavior.hkx`; a rig's graph had no talk
handling at all.

- **The start is an IDLE**: action `ActionTalking` holds one
  tree per talking graph (`CreateABotTalkRoot`, `RaiderTalkRoot`,
  `DogTalkRoot`, `RobotTalkingRoot`...); the robots' children send
  `dyn_talkGeneric`.
- **The graph's answer**: `DialogueBehavior` enters `DynamicAnim` on
  `dyn_talkGeneric` and `PCapDynamicAnim` on `dyn_Talk`, the latter raising
  `StartVoice` and `PCapEnter`; both leave on `00NextClip`, `idleStop` or
  `InstantExitClip`.

Every rig now gets an `ActionTalking` IDLE sending `dyn_talkGeneric`
(`records.ACTIONS`) and, in its non-combat standing machine, two talk
states entered from anywhere on those events, playing the table's `Talk`
clip (else the idle) and leaving on the same three events
(`Builder.talking`). The securitron's talk clip is FNV's
`idleanims\specialidle_talk01.kf`. Whether the engine waits on these
before it opens dialogue is the theory under test.

Played 2026-10-28: no change, and the securitron's guns still did not fire
though everything checked offline matched the eyebot. The next test swaps
the race: the securitron's template race is `ProtectronRace` (the race
Victor talked on as a stand-in), keeping the rig's skeleton, graph and
clips. A template race's subgraph template race (`SRAC`) is replaced by the
rig's entry, its equip slot nodes (`ZNAM`) and movement type (`WKMV`) are
left out, its `Anims*` keywords go with its `ActorType*` ones, and an
own-rig NPC's height is taken against the template race (the protectron is
0.93 tall, the mole rat 1.0).

## <a id="own-binds"></a>A skinned part keeps its own binds (built 2026-11-30, not played)

`assets.own_bind` writes each skinned shape's BoneData from its own
`NiSkinData` binds. The vertices are set by one transform for the whole shape
(where its heaviest bone holds it at the skeleton's rest), so every posed vertex
is FNV's exactly.

Until then the vertices were posed by the part file's bones (`bind_shape`) and
bound by the skeleton's rest, which agree only where the two poses do:

- The spore carrier's and Tunneler's files pose their bones up to 10.5 units off
  the skeleton's rest: vertices 16.2 to 24 units off, a stretched neck, broken
  feet, the lowest point 8.9 units under the ground (FNV 1.9).
- The Raven's binds (file and skeleton agree) do not match its own bones:
  2.1 to 2.7 units in its clips. Same kind, under the viewer's 1.5: centaur, ants, queen
  ant, Zeta's combat droid, Point Lookout's hillfolk.

The viewer's whole list (NV, FO3, the add-ons) then shows no body off FNV's;
no creature's other checks got worse, and Zeta's abomination no longer slides.

`outfit.paired` gives each converted shape its own FNV geometry where a file
repeats a name; the Tunneler's two `Body:0` shared one's weights. Own-rig and
stand-in parts repeating a drawn name: the Tunneler, its queen and Dead Money's
hologram (`PipBoyOff:0`); the others repeat only caps.

## <a id="untracked"></a>A clip over the idle below it (built 2026-11-30, not played)

FNV leaves a bone a clip has no track for to the sequence playing below it; FO4
shows the skeleton's rest. `kf_cache.over` gives the clip the idle's tracks for
those bones (the accumulation root stays identity). Combat's clips play over
CombatIdle and what it lacks over Idle, the others over Idle (`assets.below`):
- played once (attacks, hit reactions, dynamic idles): the idle's frames from its start;
- walks, turns and CombatIdle, which loop: the idle's first frame held;
- `Talk`: the clip repeated over one whole idle, so the rest of the body keeps
  idling. A talk clip with sound keys or root motion holds the idle's first frame
  instead: its keys would play once.

The Think Tank's `talking.kf` is 0.33 s of eyes, mouth and shell: without this its arms went to
the rest pose, up to 143 degrees off, each time it spoke. It now is the 13.3 s idle
with 40 rounds of it. Its hit reactions had no shell (180 degrees off).
Others: of the trial clips of New Vegas and its add-ons, Fallout 3's included, these change by over
0.3 degrees or 0.1 units: the Creeper's ponytail (6 degrees, 10 clips), the Chimera's neck in
RangedAttack (57, the idle's turn), the queen ant's tail in AttackPower
(it keeps swaying as in CombatIdle, up to 53 units; it stood still),
the Think Tank's pelvis in its ranged attacks (2.3 units, outside the arm layer), and the undrawn
WEAPON of the centaur's walks and turns, and of the spore carrier's and LegionCreature's hit
reactions. The graph changes only for the ants (the sounds).

## <a id="rigid-parts"></a>Rigid parts (built 2026-11-02, not yet played)

A securitron showed no face: its screen is a rigid body part, and the body
kept only skinned shapes. An FNV body part with no skin names the bone it
attaches to in a `Prn` string extra data (`prn_bone`). FNV puts the part's
root there with no offset.

`assets.add_part` now carries each such shape as a BSSubIndexTriShape
weighted fully to that bone. FO4 draws an actor skin's unskinned shape at
the actor's root, not on a bone. Its rest position is the part's geometry
with its root at the bone's skeleton frame (`attached`), matching
`convert_static.posed`'s placement for the talking machines to 0.01 units.
The shape's free-running shader controllers
([free controllers](fo4_pipeline.md#free-controllers)) go on its shader, as
vanilla's `deathclaw_albino.nif` skin runs its own.

Census of the 12 rig folders' bodies (CREA NIFZ):
- Only the securitron (50 records over 17 part sets) has rigid parts.
  The other 11 rigs' 16 body NIFs are all skinned.
- A securitron gains:
  - its face screen (`Screen01:0` and the lit `Screenreflection01:0` on
    `Bip01 Screen10`), from one of 8 files: Victor, Yes Man, police,
    infantry, Jane, Marilyn, Mr. House, blank. Three records list none
    (`SecuritronDead`, `VaultSecuritron`, `GSVictorDisabled`);
  - the static overlay (`ScreenStatic:0`, `whitenoise01.dds`, on
    `Bip01 ScreenStatic`);
  - the voice box (`##VoiceBox_talk:0` on `Bip01 Spin02`).
- Not carried: `nvsecuritronsmoketrail.nif` on `Bip01 WheelFork` holds
  only a particle system (`##PCloud02Smoke`). A part's `…Root:0` strip has
  no shader and is not converted.

## <a id="screen-clips"></a>Clip shader channels (built 2026-11-02, not yet played)

FNV's creature clips key shapes as well as bones. The securitron's
`mtidle.kf` (`Idle`, 13.33 s, loop) keys these channels:
- `Screen01:0`: four texture transforms (the UV glitch near 2 s) and its
  emissive colour, a compressed B-spline (`NiBSplineCompPoint3Interpolator`,
  220 control points, 0.023 to 0.042);
- `ScreenStatic:0`: UV scale, offset and rotation drift;
- `##VoiceBox_talk:0`: emissive colour, held at 0.

FO4 plays creature clips through Havok, which drives bones only. So
`clip_shaders.clip_channels` reads the rig's idle clip (the table's `Idle`),
and `assets.animate` writes its channels as controllers on the body shapes.
They use vanilla's free loop flags (0x48) over the clip's span, and take the
place of the shape's own controller on the same channel. B-spline channels
are sampled at 30 keys per second (`shader_anim.spline`, the B-spline
evaluator in `kf_decode`). The emissive keys go through
[unlit emissive](fo4_pipeline.md#unlit-emissive).

Only the securitron's idle has shader channels; the other 11 rigs' idles key
bones only. The body's work-cache key now includes the idle clip.

Left out (drift):
- texture rotation (FO4 has no shader variable for it);
- the clips that play on events: `talking.kf` pulses the screen's and voice
  box's emissive, and the special idles (fidgets, `screentransition1`)
  replay the glitch. A loop baked into the NIF can't wait for an event.

## <a id="expressions"></a>Securitron expressions (built 2026-11-02, not yet played)

**What FNV does.** `SetSecuritronExpression <ref> <face> <expression>`
retextures the shape `Screen01:0` with
`Textures\creatures\Securitron\%s_%s.dds` (face, expression) and keeps the
face on the reference (`ExtraSecuritronFace`). These are FalloutNV.exe's
own strings. The textures exist for 7 faces × Neutral and Alert. Two live
scripts call it, all with `Infantry Neutral`: `VFSSecuritronSCRIPT` (on load,
once securitrons are upgraded) and `SVMainConsoleScript` (6 Fort
securitrons). `Lucky38UpgradeSecuritronsSCRIPT`'s calls are commented out.

**Vanilla's way: screens as armor swapped by equip.**
- The body part holding `Screen01:0` (`assets.screen_part`) is no longer
  merged into the body. It is its own model (`CharacterAssets\<part file>`)
  and the skin's second addon, on biped slot 47 (Eyes). The template skin
  covers only 33. The skin lists both addons as INDX/MODL pairs over both
  slots, as vanilla's `SkinNaked` does (`records.skin`).
- An expression is an armor `FNV_SecuritronScreen_<face>_<expression>` on
  slot 47 (`records.screen_armor`, `Rigs.screen_armor`). Its addon is the
  rig's first screen part, sorted by name, retextured as FNV does
  (`assets.retextured`; all face screens share one geometry). Equipping it
  replaces the skin's screen.
- The script converter writes
  `(<ref> as Actor).EquipItem(TES4Screen_<face>_<expression>, true, true)`
  (`commands_falloutnv.securitron_expression`). The importer makes the
  armor when it fills that property (`attach._made`). One with no rig
  screen or no texture is left empty and counted.

New records only: the screen addon per securitron body, and one
armor and addon per expression used. The skin and body FormIDs keep their
keys.

## <a id="ragdoll-order"></a>Ragdoll order and DLC builds (built 2026-11-02)

**Elric's ragdoll order is random.** Three Elric runs of the giant rat's skeleton
on the same input gave three body orders. The ragdoll's skeleton, motions and
constraints follow that order, and so does each node's
`bhkNPCollisionObject` body id. The root behaviour takes its ragdoll indices
from it, so any rebuild that missed the work cache wrote new bytes. This was
measured after build_1102g. Dead Money's skeleton.nif for the rat differed
from the game's in 7,772 bytes and its behaviour in 4.

`nif/ragdoll_order.in_node_order` renumbers the bodies in the skeleton.nif's
own node order (parents first) after Elric, and moves everything that follows
them. The packfile is rewritten depth first, which reproduces an unmoved
Elric blob byte for byte. Two runs now give identical files.

All 12 own-rig skeletons pass: each comes out identical across two runs, and
each raw Elric ragdoll is read and written back byte for byte. Two gaps showed
up beyond the rat. The fix for these was first built and tested on the rat only, and build_1102h crashed.
- **A class the table lacked.** The centaur gets an `hknpSphereShape`. The
  layout table (`tools/generators/hk2014_layouts.py`) now also keeps every
  hkxpack shape, constraint-data and motor class: 89 added, the 279 existing
  ones unchanged. A ragdoll that still names an undescribed class keeps
  Elric's bytes (`ragdoll_order.described`).
- **Pointers in fixed-size arrays.** The cazador, raven and spore plant's ragdoll
  constraints all point at one shared `hkpPositionConstraintMotor`, but only
  through `motors[3]` in their atoms. The writer's depth-first walk skipped
  fixed-size arrays, so even a plain round trip failed. `packfile_write`
  now walks those objects after the rest. A file without them keeps its order and bytes.

**A DLC build leaves a master's rig to the master.** A DLC places base-game
creatures too (Dead Money: rats, mantises, nightstalkers, securitrons). It wrote
those rigs again, and `drop_loose` only drops byte-identical files. Now `Rigs.shipped`
finds the rig's skeleton.nif in a built master's folder. The build then writes none of the rig's shared
files (skeleton, clips, behaviour, character, project, file list) and reads
the ragdoll bones from the master's skeleton.nif. A body model the master ships is left to it too
(`Rigs.model`, `own-rig bodies left to the master's folder`). Honest Hearts
had written the game's five securitron face screens. The DLC still writes the race record and any body the
master lacks (Honest Hearts' `NVDLC02GreenGecko.nif`). Counted as
`own-rig files left to the master's folder`.

## <a id="sounds"></a>Creature sounds (every mode; the graph on an own rig)

**Code:** `fo4_import/spike/creature_sounds.py`.

FNV gives a creature a sound set: per sound type (CSDT 0-21) one SOUN and a
chance. A creature without one inherits another's (`CSCR`); a templated
creature takes its template's with Model/Animation (flag 0x40): of
FalloutNV.esm's 1,578 creatures, 467 templated ones with that flag carry no
sounds of their own, and only one templated creature without it lacks them. 86 creatures hold a set; none repeats a
type, 51 have a chance under 100. Animation text keys `Enum: <type>`
(`Left`, `Attack`, `Auxiliary1`...) play a type and `Sound: <EditorID>` a
SOUN; Death plays on dying and the conscious loop while alive (GECK
"Sounds Tab").

FO4 has no per-type table. Fallout4.esm's creature audio templates
(`AudioTemplateMolerat`) hold one actor sound, a loop (`CS2H 1`, `CS2D
NPCMoleratBreatheLP`, `CS2E`, `CS2F 0`, after `NAM8`); only Dogmeat keys
actor sounds (`CS2K`), by anim archetype. Every other creature sound is a
`SoundPlay.<SNDR EditorID>` event in its graph.

- **Every mode:** the NPC's inherited sounds (`CSCR`) give way to FNV's
  conscious loop (none without one; 2,285 vanilla NPCs carry no actor
  sounds), and it carries its set's keyword `FNV_<set>Sounds`. A stand-in's
  other sounds stay its own: they are in its vanilla graph.
- **Own rig:** a rig's race and graph serve several FNV sets (green, fire,
  golden geckos). Each type the rig's creatures use becomes a compound SNDR
  `FNV_<project>_<type>` with one layer per set: a copy of the type's SOUN
  under `HasKeyword <set keyword>` and, below 100, `GetRandomPercent <
  chance`. That is vanilla's layering (392 compounds; `UIPerkNerdRage`
  picks its male or female layer by `GetIsSex`, 30 SNDRs roll
  `GetRandomPercent`). The graph raises `SoundPlay.<compound>` on each
  `Enum:` key, `SoundPlay.FNV_<SOUN>` on each `Sound:` key, and the Death
  compound as the death step starts. When the rig plays FNV foot sounds,
  its skins' addons drop the template's footstep set (`SNDD`), so feet are
  not heard twice.
- **Hit, Idle and Aware** play only where a clip's `Enum:` key calls them,
  in FNV too (GECK "Sounds Tab"; in fnv_decomp the engine itself asks
  `TESCreature::PickCreatureSound`, 0x5F92D0, only for feet, Death, Jump and
  the random loop). The graph raises those keys like the others, so they
  are carried wherever a converted clip has one: Hit in the cazador's three hit
  clips, Idle in the giant ant's `mtidle`, Aware in the giant ant's and spore
  carrier's `h2haim`. A set's Hit sound with no key (the gecko's) is silent
  in FNV. Left: the spore plant's Aware, in `2hrequip.kf`, since a rig plays
  no draw clip (checked 2026-11-30).
- **Not carried:** the movement loop (type 10) has no FO4 actor-sound slot.

## <a id="think-tank"></a>The Think Tank (built 2026-11-06, not yet played)

Old World Blues' Think Tanks (`nvdlc03\creatures\brainbot`, 37 creatures,
none placed directly: all through leveled lists such as
`NVDLC03DoctorKleinLVL`) stood in as FO4's Mr. Gutsy (`stats`). They are now
a rig, the first one whose FNV files exist only in a DLC export
(`asset_root` finds them).

- **Template:** the securitron's: race `ProtectronRace` so
  they can talk ([talk](#talk)), the mole rat's parts, skin, movement and
  graph files, `UnarmedProtectron`.
- **Clips:** `mtidle`, turns and walk/run from `locomotion\`, combat idle
  `1hpaim`, talk `talking.kf`. FNV's attack clips `1hpattackright` and
  `2hrattackright` (0.7 s, `Hit` at 0.033 s) hold the pose and move no bone.
- **Ragdoll and pose bones:** FNV's ragdoll covers the pelvis, the three
  arms (joints 1-3 and each `MonitorLean`) and the three gun joints; the shell
  and head have none. Pose bones: `Bip01 Pelvis`, `Bip01 Gun Joint01`,
  `Bip01 ArmR Joint01`.
- **Parts:** FNV's BPTD (`NVDLC03BrainBotbodypartdata`) has six parts: the
  three monitors, brain, shell and gun; [part names](#body-parts) come from
  it. The template's head is the brain bone, its legs the three arms.
- **Body:** each record's 7 NIFZ parts. Only `nvdlc03_brainbot.nif` (and
  Mobius's `nvdlc03_mobius.nif`) is skinned; shell, eyes, mouth, brain and
  gun lens are rigid parts on their `Prn` bones ([rigid parts](#rigid-parts)).
- **Guns:** every Think Tank carries `NVDLC03BrainBeam1HPRight` (animation
  type 3, 38 damage) and `NVDLC03BrainMesmetron` (type 5). Neither has a
  model, so each needs a weapon rule: the beam on
  `Protectron01RightArmLaserGun` (right hand, `1hpattackright`), the
  Mesmetron on `Protectron01LeftArmLaserGunBlue` (left hand,
  `2hrattackright`). Both play over the gun's subtree (`Bip01 Gun Joint01`).
- **Fire node.** FNV takes a weapon's fire node from its `NNAM`, else
  `ProjectileNode` (FalloutNV.exe `0x00525700`, then `##ProjectileNode`).
  Both name `Weapon`: the skeleton's own WEAPON node, 7.09 units out from
  `Gun Joint03`, with `ProjectileNode_Right` under it at its origin.
  The table names `ProjectileNode_Right`. Moving WEAPON onto its own child
  would loop, so its children first move onto its parent in place
  (`assets.lift_children` for the animation skeleton, `lift_nif_children`
  for skeleton.nif). Then WEAPON moves onto the fire node as the
  securitron's does. A WEAPON without children (every other rig) is
  unchanged.

## <a id="sound-keys"></a>How FNV reads sound keys (2026-11-30)

`creature_sounds.cues`, as FNV's `TESAnimGroup` (fnv_decomp `tesanimgroup.cpp`): each
line of a key that starts with `Sound:` or `Enum:` in any case, the name six or seven
characters in, up to a space or comma, types compared without case. We compared
types with their case, so the fire ant's `Enum: attack` (22 keys in creature
clips) was silent, `left`, `right` and `backLeft` (41) made no footstep, and a
two-line key (`Enum: Right` then `Enum: Left`, 6) neither.

## <a id="idles"></a>Creature idles on a rig (built 2026-11-06, not yet played)

FNV creature IDLE records (special idles, line speaker idles) were left out
as `no human clip`: 31 in FalloutNV.esm, 12 in Dead Money, 7 in Honest
Hearts, 44 in Old World Blues and 19 in Lonesome Road. The Think Tanks' 24
special idles are used by 847 lines.

**Vanilla.** A creature's IDLE names its root graph (DNAM), the event
`DynamicAnim` (ENAM, 17 brahmin idles; `dynamicAnimMirrored` and
`dynamicAnimLooping` too) and the clip (GNAM,
`Actors\Brahmin\Animations\DynamicAnimation\IdleMooRight.hkx`). The
creature shared core (`moleratsharedcorewrappingbehavior.hkx`) enters a
`DynamicAnim` machine on that event from any state. Its states are a
`DynamicAnimationTaggingGenerator` over a stand-in clip
(`..\Bloatfly\Animations\Idle.hkt`), which the engine swaps for the IDLE's
clip. A trigger 0.2 s before the clip's end raises `returnToDefault`.

**The rig.**
- **Graph** (`behavior.Builder.dynamic`): the non-combat standing machine
  gets `DynamicAnim` (5, played once, `returnToDefault` 0.2 s before the
  end) and `DynamicAnimLooping` (6), both entered from any state there.
  Each is a tagging generator over the rig's Idle clip, and both go back to
  Idle on `returnToDefault` or the talk states' end events. Every rig's
  graph changes.
- **The idle's end** ([#951](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/951)). Both states raise
  `PickNewIdle` as they are left. Starting an idle clears "may pick a new idle" on the actor, and only that event
  sets it again ([how](fo4_pipeline.md#engine-checks)); a package with an idle list waits for it, so a rig creature
  played one idle and no more. Every vanilla creature's graph raises it: most from a
  `BSEventEveryNEventsModifier` in the shared core, Liberty Prime's two dynamic states this very way.
- **Records** (`idles.Idles._played`): an idle whose clip is under a rig
  table folder (`rig_of`) converts. Its IDLE names the rig's root graph and
  sends `dynamicAnim` (`dynamicAnimLooping` for FNV's forever loop). The
  clip goes onto the rig's skeleton (`Rigs.idle_clip`, WEAPON's keys
  dropped as for the rig's own clips) in
  `Actors\<project>\Animations\DynamicAnimation\<FNV path>.hkx`. It is
  counted `IDLE (own rig)`.
- Not built: an idle while the creature moves or fights (the states are in
  the non-combat standing machine only); mirrored idles (FNV has none).
- **Clips FNV never shipped.** `NVopeningSecuritron` and
  `NVopeningSecuritronIdle` (VCG00 stages 50, 54 and 60 play them on Victor)
  name `SpecialIdle_NVopening_Securitron*.kf`, which is in no FNV archive
  and no loose file: only the thugs' opening clips exist. FNV played nothing
  there; the build leaves them out (`no human clip`), so the script's idle
  property is None and Papyrus logs the PlayIdle call. Nothing to build.

## <a id="hit-reactions"></a>Hit reactions (built 2026-11-21, not yet played)

**FNV.** A creature's hit reactions are idles in its folder under a
`...HitReactions` group (`GetHitLocation != -1`), each gated by
`GetHitLocation` (FNV part type: 0 torso, 1–2 head, 3–4 left arm, 5–6 right
arm, 7–9 left leg, 10–12 right leg, 13 brain) and by that limb's condition
actor value `<= 0`: they play when a limb is crippled. Some take the location
from a parent group (the securitron's `NVSHitArmLeft` under `NVCHitWings`,
3 or 4). Nine rigs have them: gecko, nightstalker, mantis, cazador, giant
rat, giant ant, spore carrier, centaur, securitron; the queen ant, raven,
spore plant and Think Tank have none.

**FO4.** A crippled limb is the action `ActionLimbCritical` (legs:
`ActionLegsCritical`). Create-a-Bot's IDLEs send `hitReactionStart` for
both; the mole rat's root enters `HitReaction` on it from any state: a
manual selector on `cHitReactionBodyPart` (the struck part's BPND part
type, an 8-bit int), each clip under `bAnimationDriven` raising
`ReevaluateGraphState` 0.2 s before its end (the same return the played
get-up uses).

**Built** (`rig/reactions.py`, `behavior.Builder.hit_reaction`):
- Per template body part (`records.template_parts`: type and the rig's bone),
  the FNV part covering that bone (`records.covering` over
  `records.fnv_parts`), else the FNV part of the same name (`SAME_NAMED`:
  the template's torso sits on the pelvis, above FNV's first part on Spine1;
  the spore carrier's FNV body part data names another skeleton, so none of
  its bones is covered). Its location's clip, the first idle in record
  order, is the part's; none plays a clip raising `ReevaluateGraphState` at
  once, as FNV plays nothing there.
- The clips join the rig's clips as `Hit_<FNV file stem>`; root state 2,
  wildcard `hitReactionStart`; the two critical actions' IDLEs send it
  (`records.actions`). A rig without hit idles is unchanged.
- FO4, not FNV's condition, decides when: both play on a crippled limb.
- <a id="hit-blends"></a>**Blends (2026-11-30, not built or played).** Both ends
  were instant, and FNV's clips start or end up to 142 units from CombatIdle
  (cazador, securitron, hillfolk, LegionCreature). In: vanilla's mole rat,
  stingwing, mirelurk, mirelurk hunter, eyebot, brahmin and yao guai roots and the
  mosquito's blend 0.1 s on `hitReactionStart` (the FEV hound, gorilla and radstag
  do not blend), so ours does. Out: on `ReevaluateGraphState` the engine is taken
  to run `ActionInitializeGraphToBaseState`, not the Instant action (not checked;
  if the Instant one, the way out stays instant). Vanilla's events for the two (`g_defaultState`) blend in 15 of 24 graphs (0.1 to 0.5 s) and in 1
  of 24. HitReaction now has its own `g_InitializeGraph` transition, 0.2 s (the
  clip's lead, the radscorpion's return). The root's wildcard stays instant: the
  get-up leaves on it and raises `GetUpEnd`, as played. Vanilla has an own and a
  wildcard transition on one event with different blends (the Handy's
  `GetFoodState`, `MeleeReadyState`). Attacks already blend 0.1 s as vanilla's.

## <a id="staggers"></a>Staggers (built 2026-11-30, not played)

FO4 staggers an actor through `ActionStaggerStart`. Vanilla's shared core
(`moleratsharedcorewrappingbehavior.hkx`) enters a stagger state from
anywhere with no blend. The state plays a clip under `bAnimationDriven` and
`bEquipOk`, raises `returnToDefault` 0.2 s before its end and `staggerStop`
on leaving. The creature's IDLEs pick the state by
`GetActorStaggerMagnitude` and `GetActorStaggerDirection`; the radroach's
last one has no condition.

FNV ships no stagger clips, so a rig staggers with a hit clip
(`reactions.stagger_clip`): the one for the lowest hit location, which is the torso
where the rig has one. Direction and magnitude pick nothing, because FNV's
hit clips have neither and vanilla's left and right clips don't agree on
which way they push. A clip with a `StartLoop` key is passed over.

| Rig | Clip | Seconds |
|---|---|---|
| gecko, giant rat | `HitReaction_Torso` | 1.0 |
| spore carrier | `specialidle_hittorso` | 1.0 |
| centaur | `SpecialIdle_HitTorso` | 1.33 |
| giant ant | `MTSpecialIdle_Head` (no torso clip) | 1.33 |
| Think Tank | `MTSpecialIdle_HitTorso` | 0.83 |
| securitron | `SpecialIdle_HitHead` (its torso's too) | 2.0 |
| cazador | `H2HHitBody` | 2.6 |
| mantis | `SpecialIdle_HitTorso` | 2.67 |

Vanilla creatures' stagger clips run 0.5 to 3.67 s (the deathclaw's large one).
The nightstalker's only hit clip is an 11.67 s loop, and the queen ant,
raven and spore plant have no hit clips: those four have no stagger.

- **Graph** (`behavior.Builder.staggering`): the state sits inside
  NonCombat and inside Combat, so a stagger leaves neither (no
  `weaponSheathe`, no second draw). In Combat it is outside the
  `IsAttackReady` modifier, so a staggered creature can't start an attack.
- **Records:** one IDLE per rig on `ActionStaggerStart` sending
  `StaggerMedium` (new FormIDs, none moved).

## <a id="walk-back"></a>Walking backward (built 2026-11-21, not yet played)

FO4 walks a creature backward through `ActionMoveBackward` and
`ActionMoveForward` (the mole rat's IDLEs send `moveBackward` and
`moveForward`; its walking machine swaps WalkForward and WalkBackward on
them). There is no creature strafe action, so FNV's side steps
(`mtleft`/`mtright`) have no route. Seven rigs have FNV's backward walk:
mantis, giant rat, giant ant, queen ant, spore carrier, centaur and
securitron (table role `WalkBackward`).

- **Graph:** each locomotion machine gets `MovingBackward` (2) beside
  `Moving`, entered on `moveBackward` and left on `moveForward` or
  `moveStop`. It sits beside `Moving`, not in a machine under it, so the
  speed file's entry (keyed by machine name) and its moving state stay
  as they were.
- **Records:** the two direction IDLEs (`records.actions`); the movement
  type's back walk and run both take the clip's root speed (`records.sped`,
  as `Yaoguai_Default_MT`'s 112.4 and 112.4).

## <a id="parity"></a>Stage 2 against the played gecko (2026-10-27)

Built for `creatures\nvgecko` and compared with test 51's files:

- **Byte for byte:** the root graph, character, project and body NIF.
- **Same content:** `skeleton.hkx` and all ten clips (fixups in another
  order).
- **Records** (by EditorID, FormIDs mapped): race, body parts, skin, addon,
  movement type and all 15 IDLEs match; the attack weights come from the
  FNV creature's combat style.
- **`skeleton.nif`:** the same blocks, ragdoll and friction (joint friction
  now converted with the other lengths in `collision._joint`), but Elric
  orders the ragdoll's bodies differently from run to run. So the pose
  matcher's bones are looked up by name in the file just written
  (`assets.ragdoll_bones`): the played file had pelvis, chest and arm at 0,
  6, 11; a fresh build gives 0, 7, 12.
- **Wired** as mode `rig` (`creatures.Creatures._own_rig`, `rig/build.py`),
  `creatures\nvgecko` its default (the target NPC `EncMolerat01Template`).
  Run end to end into a scratch folder: the race's files once, a body NIF
  and skin per FNV body (green, fire, golden), 15 IDLEs; the graph's pose
  bones match the written skeleton.nif. The FNV gecko's 54 creatures each
  get their body's skin (`WNAM`, after `RNAM`).
- **The Creation Kit step** ran once through MO2 on the test plugin: it
  loads for about 15 minutes, and without `--forceAll` it writes nothing for
  a race whose AnimTextData the load order already has (the test plugin's
  archive did), so a build's own files must be gone first (they are: last
  run's list is deleted before the run). Builds now run it
([AnimTextData](#anim-info)).
