# FNV idle animations on Fallout 4

**Code:** `fo4_import/havok/human_clip.py` (clips), `fo4_import/spike/idles.py`
(records), `fo3fnv_export/record_types/dialog_misc.py` (line idles in the export).
Status lives in [ROADMAP.md](ROADMAP.md#fo4); this file holds the design and
measurements.

## <a id="census"></a>What FNV has (measured 2026-10-19)

- **1,597 IDLE records.** 1,212 point at a `.kf`, 807 of them under
  `characters\_male`. 1,098 carry conditions; 30 test a named actor,
  reference, quest stage or variable (Doc's chair moments among them). 512
  have no parent: loose idles and the roots of FNV's idle trees.
- **Who plays them.** Converted scripts make 199 `PlayIdle` calls in 84
  scripts. Dialogue plays more: an FNV response can name a **speaker idle**
  (INFO `SNAM`) and a **listener idle** (`LNAM`), 333 and 1 of them in 320
  INFOs, 115 distinct idles (97 human, 18 creature). The exporter dropped
  both until 2026-10-19; it now writes `Response[i].SpeakerIdle` /
  `.ListenerIdle` (the SNAM or LNAM after the i-th TRDT).
- **Doc's 23.** All are loose. The psych test plays its idles as speaker
  idles, not by script: `VCG01DocCardPoint01-03` (14 lines),
  `VCG01DocShrug` (4), `VCG01DocWhoaThere` (1) and `VCG01DocGiveMirror`
  ("How'd I do?", `00104BF8`). The result scripts that would play
  `VCG01DocRorschachTest1-3` are commented out in FNV itself; the
  Rorschach clips are reached only through their animated objects (ANIO
  `VAODocRorschach1`). Every one of these clips is **seated**: FNV's pelvis
  sits at z 36.8 over the actor's origin with the feet 21-31 units
  forward. `VCG01DocGiveMirror` also animates `Weapon` and
  `##Dummy01_Reflectron01` (the mirror). `SpecialIdle_NVDocHelpPlayerup.kf`
  and `SpecialIdle_NVDocChairLeftExit.kf` are missing from FNV's archives.
- **Scripts that wait on animations.** 69
  `GetAnimationVariableBool("bAnimPlaying")` object-animation checks in 34
  scripts always read false on FO4: about 44 test "not playing" and go on,
  about 10 test "playing" and never fire. No quest waits on an actor's idle
  finishing.

## <a id="mechanism"></a>How Fallout 4 plays an arbitrary clip

No behavior graph is edited. 235 vanilla IDLEs are **dynamic idles**:
`DNAM` names a behavior graph, `ENAM` a dynamic-idle event the graph
declares (`dyn_Activation`, `dyn_ActivationLoop`, `dyn_Flavor`,
`dyn_talkGeneric`...), `GNAM` the clip, loaded by path. For humans,
`RaiderRootBehavior.hkx` with `dyn_Activation` (55 records; 128 vanilla
INFOs use such an idle as a speaker idle, for example `IdlePointing`,
`MTCoughing`). A loose one has parent 0, DATA flag 0x01 and no loop
seconds (91 of 98 vanilla loose `dyn_Activation*` idles).

**Seated actors.** The furniture graphs (`FurnitureBehavior.hkx`,
`FurnitureNoMirrorBehavior.hkx`) declare the same `dyn_*` events. Vanilla's
seated talk idles (`RaiderTalkFurniture_PoseB_*`) name the root graph, but
with `dyn_talkGeneric` and a `$(Subgraph)\...` clip. Every vanilla seated
`dyn_Activation` idle names the furniture graph with an absolute clip
(`IdleSitFemaleReactingToViolence`, `IdleExtractionChair`,
`IdleCryoBangOnGlass`, `FurnitureBehavior.hkx`). Chairs
(`AnimFurnChairSitAnims`, which converted FNV seats carry) select
`FurnitureBehavior.hkx` in `HumanRaceSubGraphData`. No vanilla speaker idle
names a furniture graph.

## <a id="clips"></a>1. Clips: FNV .kf to FO4 .hkx

`HumanClips.write` decodes the `.kf` (`kf_decode`), retargets it onto FO4's
`Actors\Character\CharacterAssets\skeleton.hkx` (95 bones, read once from
`Fallout4 - Animations.ba2`) and writes a Havok 2014 64-bit spline clip,
one track per FO4 bone (`anim_fo4.write_fo4_animation`).

- **Retarget.** `clip_retarget.retarget_clip` repeats each FNV bone's
  world rotation change on its FO4 bone, measured from a pose of FNV's
  skeleton that matches FO4's rest pose. The matching pose
  (`matching_pose`) turns each FNV part (limbs, spine, neck, each finger
  joint, the hand toward the middle finger) about its joint onto the
  direction of the FO4 part it maps to; toes, the head and finger tips take
  their leader's turn. FNV's pelvis drives FO4's `COM` (both carry the
  whole body), which also takes the pelvis's translation change. Unmapped
  FO4 bones (twist bones, weapon and camera bones) keep their rest pose.
- **Measured** on `SpecialIdle_CardPoint01` and `..._DocGiveMirror`: FO4's
  joints land within 1-5 units of FNV's (FO4's torso is about 8 units
  taller, so the head and hands sit higher). FO4's own neutral chair loop
  holds `COM` at z 36.3 with the feet 27 forward; the converted FNV seated
  clips hold it at 38.0 with the feet 21-30 forward, so FNV's seated
  clips fit FO4's seat height. Each clip converts in about 0.7-0.9 s.
- **Events.** Every clip carries `HeadTrackingOff` at its start and
  `HeadTrackingOn` at its end, as vanilla dynamic idles do. The vendored
  writer wrote no annotations; it now writes them on track 0, where vanilla
  keeps them. FNV's `Sound:` keys come along ([sounds](#sounds)); its
  `blend:` keys do not.
- **Round trip.** The writer's output reads back through the vendored
  reader with rotation error under 1e-7 (vanilla `Hancock_PlayingKnife`
  and `IdleSitFemaleReactingToViolence`).
- **Not covered yet:** a prop's motion below its chain and its visibility
  keys ([converted props](#converted-props)) and female-only clips.

### <a id="travel"></a>Travel (2026-11-30, not built)

FNV moves an actor by Bip01's travel since the clip's first frame. Our dynamic
idles kept Bip01 in the body, so a clip that starts with Bip01 away from 0 played
that far from its actor (an exit from a chair or bed 35 to 73 units, Megaton's
dying soldier 95), and one that walks snapped back at its end, or on every loop
(Freeside's drunk: 247 units a loop).

- **Vanilla travels by root motion.** Of Fallout4.esm's 44 `dyn_Activation` idles
  that read, 9 carry over 5 units of it (the ending's walk 890, a door kick 35),
  and none starts over 12 units from its actor.
- **Ours now** start at their actor (`leaning`), and a clip played once or a count
  of times travels as root motion (`rooted` without the turn, which stays in the
  body), each loop going on from the last (`travelled_on`). A seated clip (a
  flavor in a chair) and one looped forever travel in the body: the graph loops
  the whole clip, and root motion would carry the actor off.
- **One file per loop count.** Idles of one `.kf` with other loop counts shared
  one clip, and the last written won (the drunk's 4, 7 and 1; push-ups; cowering;
  8 clips in New Vegas, 7 in Fallout 3). A counted clip's name now ends in `_x4`,
  a forever one's in `_loop`.
- **Built idles it moves** (the last builds' records): New Vegas 25 of 195 start
  over 3 units off and 13 travel over 10; Fallout 3 31 and 16 of 240.
- Not checked in the game: that a converted idle's root motion moves the actor as
  vanilla's does.

### <a id="props"></a>Props

FNV pairs a prop mesh with an idle through an ANIO record (`DATA.Idle`);
the smoking idles (`NPCSmokingIdle`, `WallLeanSmoking`,
`LooseSmokingStanding`) show `AnimObjects\aoCigarette.NIF`, hung from
`Bip01 R Hand` (its `Prn`). The clips themselves name no prop.

FO4 loads a prop by events in the clip that name its ANIO's EditorID.
Vanilla `to_smoking.hkx` carries `AnimObjLoad.AnimObjectCigarette` at 0,
`cigOn` and `AnimObjDraw.AnimObjectCigarette` at 0.67 s, and `cigDrag` on
a puff (the prop's own graph lights the tip). `to_normal.hkx` carries
`AnimObjUnequip`, the ANIO's unload event. The prop hangs from
`AnimObjectR1`, a bone under `RArm_Hand` at rest on the hand. Every vanilla
smoking clip holds it at t (11.01, 0, -1.34), turned -35° about z.

`havok/anim_props.py` plays FNV's prop as vanilla's own object
(`data/anim_props.json`), with no ANIO record or mesh converted. A
converted clip whose idle has a listed prop gets:

- the load and draw events at its start, plus the object's start events;
- FNV text keys turned into the object's events (the inhale sound
  `NPCIdleSmokingIn` → `cigDrag`);
- `AnimObjUnequip` at its end;
- the prop bone held as the table's vanilla clip holds it, read at the
  frame that clip draws the object (frame 0 when it never does);
- every prop its ANIO records name, one per prop bone (the scientist
  terminal idles show a clipboard in the left hand and a pencil in the
  right) with a single `AnimObjUnequip`.

**Finding a vanilla object:** `tools/creature/vanilla_anim_props.py` scans
`Fallout4 - Animations.ba2` for `AnimObjLoad.<object>`. For each object it
lists the model and the bone its mesh's `Prn` names, then the clips that
load it, earliest draw first, and the events beside the draw. A row's
bone must be on the same hand as the FNV mesh's `Prn`. A vanilla mesh
hangs from its own bone, so a left-hand object can't stand in for a
right-hand FNV one. Most events beside the draw belong to the actor
(`HeadTrackingOff`, `PathTweenerEnd`). Only the object's own (`cigOn`,
`On`) go in `start`.

| FNV mesh | FO4 object | Bone | Idles |
|---|---|---|---|
| `aoCigarette`, `Benny_cigarette` | `AnimObjectCigarette` | R1 | smoking |
| `RepairTool01` | `AnimObjectWrench` | R1 | repair floor/wall, workbench |
| `aoSyringe` | `AnimObjectMedX` | R1 | doctor heal, revive |
| `Stempax` | `AnimObjectStimpak` | L1 | `3rdPSpecialIdleStimpak` |
| `aoScientistClipboard` | `AnimObjectClipboardLeftHand` | L1 | scientist inspect terminal |
| `aoExamPencil` | `AnimObjectPencil` | R1 | exams, inspect terminal |
| `aoChalk` | `AnimObjectChalk` | R1 | blackboard |
| `aoBarDishRag`, `BarKeepRag` | `AnimObjectDishRag` | R1 | bartender wipes |
| `SandManKnife` | `AnimObjectSandmanKnife` | R1 | Mister Sandman kills |

These have no vanilla stand-in and are converted instead:

- `aoTestPaper`: it's a right-hand prop, and FO4's `AnimObjectPaper` is
  left-hand only.
- `aoBarGlassEmpty`: it's a left-hand prop, and `AnimObjectDishRag_glass`
  is right-hand only.
- `BlacksmithHammer`: `AnimObjectBlacksmithForgeHammer`
  (`AnimObjectHammer_Wall.nif`) is loaded by no clip, so there's no hold to
  copy.

A prop with no entry in the table is converted instead ([converted props](#converted-props)).

### <a id="converted-props"></a>Converted props

`havok/fnv_props.py` and `spike/idle_props.py` convert an FNV prop the table
has no vanilla stand-in for. It needs its mesh in the export and a `Prn`
naming an FNV skeleton bone.

**How FNV places a prop.** FNV hangs a prop's mesh from that skeleton bone.
An idle's clip can also move the mesh's own nodes:
- Doc's Reflectron, the Pip-Boy, the Rorschach cards, the guitar and Benny's
  9mm all move this way;
- the test papers, chalk, meals and drinks hold still.

**How FO4 places a prop.** FO4 hangs a prop from a prop bone that the clip
moves. `AnimObjectR1` and `L1` rest exactly on the hands (identity under
`RArm_Hand`/`LArm_Hand`). `AnimObjectA` rests on `Root`.

**What the conversion does.**

- **Record:** an FO4 ANIO on FNV's FormID and EditorID. Its model is the
  converted mesh, and BNAM is `AnimObjUnequip`. Record flag `0x200` comes
  from Fallout4.esm, where all 145 ANIO records carry it.
- **Mesh:** `<name>_prop.nif`, converted with its chain flattened. The chain
  runs from the root down to the node that holds every shape. The mesh is
  hung (`Prn`) from the FO4 prop bone: R1 or L1 for an FNV hand, A for
  anything else. When an earlier prop of the idle holds that bone, it takes
  the next free one of the same place (R2, R3; L2, L3; B): FO4's skeletons
  hang all three from the hand (`fnv_props.prop_bone`). Until 2026-11-24
  the second prop was dropped: FO3's photo idle (`LooseTakePhotoA`, Jonas
  at the birthday party) hangs the flash and the camera from the left
  hand, and only the flash showed (played 2026-11-23). It also brings back
  the second prop of FO3's beer-drinking and restrained-sitting idles and
  FNV's vomiting idle. A prop finding no free bone is counted and left out.
  It is hung as it is written (`statics.prop_assets`); one with Havok input gets its
  physics in the build's collision pass, with every other mesh
  ([files after records](fo4_plugin_layout.md#files-after-records)).
- **Clip:** the prop bone's track carries the chain's transform on every
  frame, with FNV's clip channels where the clip moves a chain node.
  - On a hand, the transform is turned from FNV's hand frame into FO4's, by
    the same fixed rotation the retarget gives the hand.
  - That rotation is about a half-turn about the hand's long axis, plus a
    3.5° tilt.
  - On another bone (the guitar's pelvis), the transform is in the clip's
    root space, following that FNV bone.

Lost: motion below the chain's end, such as a single card's own swap or the
9mm slide, and visibility keys (the Pip-Boy is hidden for a tenth of
`GivePipBoy` in FNV).

Not converted: a prop whose `Prn` is missing. Benny's two
`weapons\1handpistol\9mm.nif` ANIOs are like this, and the same idle shows
`nv_9mm.nif` on the right hand.

**Checked offline:** in 2026-11-07, the built idles had six props converted:
- the test paper and the Rorschach card are held still;
- the Pip-Boy sits 10 units off the left hand;
- the guitar is on the root at hip height (79 to 83 units up);
- Doc's mirror is within 5 units of the hand for most of the clip, and 183
  units away before he picks it up, where FNV puts it too;
- Benny's 9mm sits 9 units off the hand.

On every sampled frame, each one's world turn matches FNV's
(`tests/test_fo4_idle_props.py`). None has been played in game.

### <a id="creatures"></a>Creatures on Fallout 4's skeletons (#861, 2026-12-31, not built)

**Code:** `spike/stand_ins.py` (the creatures: bones, graph, events, sizes),
`spike/creature_furniture.py` (`convert`, `moved_clip`), `idles.Idles._played`.

Most of our creatures play as Fallout 4's own (`creatures.routes`): the super
mutants, ghouls, deathclaws, behemoths, dogs, protectrons and Mister Gutsies.
An idle converted only for a person, for a creature on [a rig of our
own](fo4_own_rig.md#idles) or for Liberty Prime, so the script, line, package or
marker asking for any of theirs got nothing and the creature stood still. Now
the clip is moved onto the skeleton the creature has, and plays on that
creature's graph by the events its vanilla idles use:

| FNV folder | Fallout 4's | Once, looped | Legs over FNV's | Off, mean / worst |
|---|---|---|---|---|
| `smspinebreaker` | `SuperMutantRace` | `dyn_Activation`, `dyn_ActivationLoop` | 0.967 | 0.5–2.9° / 27° |
| `ghoul` | `FeralGhoulRace` | `DynamicAnim`, `dynamicAnimLooping` | 1.030 | 0.2° / 2° |
| `deathclaw` | `DeathclawRace` | `dyn_Activation` | 1.083 | 0.6–0.9° / 14° |
| `smbehemoth` | `SupermutantBehemothRace` | `DynamicAnim`, `dynamicAnimLooping` | 1.212 | 1.2° / 13° |
| `dog` | `DogmeatRace` | `dynamicIdle`, `dynamicIdleLoop` | 1 | 4.1–6.2° / 26° |
| `protectron` | `ProtectronRace` | `dyn_Flavor`, `dyn_FlavorLooping` | 1.226 | 0.4–0.8° / 5° |
| `mistergutsy` | `HandyRace` | `dynamicIdle_AnimDriven`, `dynamicIdle_Looping_MidArm` | - | 0–1.2° / 22° |

"Off" is the angle between each part's direction and FNV's over the whole clip,
36 idles measured on the written files. The worst is a shin where the legs are
solved for the feet, or a neck. Two single parts are farther off: an eye stalk
of the Gutsy at the purifier (45°; FNV's has one more joint) and the tip of the
dog's tongue (66°).

- **Pose.** As a person's clip ([retarget](#clips)), with three things a
  creature needs. A limb is also *rolled* until its elbow and thumb lie as
  FNV's (`Joints.sides`): without it palms were 21° (ghoul) to 67° (behemoth)
  off. Head and feet turn from rest by as much as FNV's do, so soles lie flat.
  And FNV's clip and skeleton are scaled to the stand-in's legs, its hips and
  ankles then put where FNV's are.
- **Height.** The toes start within 2 units of the stand-in's own rest. FNV's
  rest poses are not all on the floor, so the height is taken from its standing
  idle (`sunk`). A dog has four feet; each ankle rests as high as Dogmeat's
  (`footed`), and the body stands 17.5 units back, where his feet are.
- **Bones a clip leaves alone** hold FNV's standing idle (`mtidle.kf`), which
  FNV plays below the idle. Without it a clip of one arm bent the body to the
  skeleton's rest.
- **Loops.** A counted loop is played out in the clip, as a person's is. A
  forever one plays on the graph's looping event and lasts a minute
  ([forever hold](#forever-hold)). The deathclaw's and Prime's graphs have no
  loop out of combat: their forever idles play the minute once.
- **Travel** is root motion, as a person's ([travel](#travel)): Dog steps up to
  his victim (99 units), a deathclaw leaves its cage (152). The protectron's
  flavor event is not animation driven, and none of its idles travels.
- **Ending a loop.** Fallout 4 loops until `ActionIdleStop`; FNV ends an idle
  when the actor's package changes. A script's `PlayIdle` of a forever idle of
  these creatures is `TES4Polyfill.PlayLoopIdle`, which waits for that
  ([loop release](#loop-release)). In 45 exports it changes 12 lines: `Devour`
  7 times and `DogRockingIdle` in Dead Money, `DogSitLooping` in Old World
  Blues, and 3 in the Unofficial Patch copy of the script Dog runs.
- **Reach** (idles something asks for, the plugin's own records):

| Plugin | FNV's clip | Fallout 4's own idle | Left out |
|---|---|---|---|
| FalloutNV.esm | 22 | 8 | 0 |
| Fallout3.esm | 15 | 8 | 1 |
| Dead Money | 6 | 0 | 0 |
| Broken Steel | 5 | 4 | 0 |
| Old World Blues | 2 | 2 | 1 |
| Point Lookout | 3 | 1 | 0 |

  Before, only Liberty Prime's (1 in Fallout 3, 7 in Broken Steel, not counted
  above) and the bark and growl scripts play were given.
- **Left out.** `MWarning`, one Fallout 3 mirelurk's: FNV's mirelurk stands on
  two legs of three joints, Fallout 4's on four of four. `ScorpSleep`, Old World
  Blues' giant roboscorpion: the radscorpion has no table yet. Brahmin and yao
  guai have none either; no script, line or package asks for an idle of theirs,
  and their markers are vanilla's ([own markers](#own-markers)).
- **Checked** on rendered frames beside FNV's, by eye. Known: the switched-off
  Gutsy's claw is 20 units in the floor in `DLC03MisterGutsyWaitsPurity`, and the
  deathclaw picking its teeth points at its jaw, its arm being shorter.
- **Not checked in the game:** all of it, and whether a looping idle a *package*
  lists ends when its dog must leave (Dogmeat's graph sets `bForceIdleStop`
  while it loops).

#### <a id="dog-idles"></a>Dogs

FNV's dogs are on Dogmeat's skeleton, and Fallout 4's own dog lines name his
idles too: about 50 lines, 18 idles, "(alert bark)" on `Dogmeat_Bark_Alert`. The
clip makes the sound there; the recording is silent filler. So an idle Dogmeat
has is his (`idles.DOG_IDLES`), and the rest are FNV's clips on his skeleton:

| FNV | Plays |
|---|---|
| `LooseDogBarkSingle` | `Dogmeat_Bark_Neutral` |
| `LooseDogBarkSingleHighPriority`, `LooseDogBarkDouble`, `LooseDogBarkTriple` | `Dogmeat_Bark_Alert` |
| `LooseDogBarkHappy` | `Dogmeat_Bark_Playful` |
| `LooseDogAroo` | `Dogmeat_Curious` |
| `LooseDogWhimper` | `Dogmeat_Whimper_Sad` |
| `LooseDogGrowl` | `Dogmeat_Growl_Warning` |
| `DogSearch` | `Dogmeat_Idle_Sniff1` (FNV's loops walk 1,864 units) |
| sit, scratch, look left and right, `DogBark`, pant, hanging tongue | FNV's own clip |

- Fallout 3's Dogmeat has no recordings, so without an idle his lines were
  silent. Rex has them; FNV's clips bark as well, so he does both, as in FNV.
- Dogmeat's barks are 0.5 to 1.3 s on the head alone, over whatever he does.
- An idle a line names for its *listener* is left out for these creatures: the
  listener is the player. Four Fallout 3 lines name one.

<a id="clip-cache"></a>**The clip cache (2026-11-15).** Every build converted
the 113 idle clips again (`idles.write`, about 70 s of the closing-records
stage's 83 s profiled on 2026-11-13). `HumanClips.write` now keeps each
converted clip's bytes as a work-cache entry (site `human_clip`) keyed by
the `.kf` file's bytes, the props it shows (pickled) and both skeletons'
bytes (FO4's `skeleton.hkx` from `Fallout4 - Animations.ba2`, FNV's
`skeleton.nif` from the export); the entry also keeps the code that ran
making it, so an edit to the retarget invalidates it. A hit writes the
bytes through `elric_cache.write_new` (touched when the same). Furniture
poses (`write_pose`, site `human_pose`) are cached the same way, with the
pose's sound events in the key in place of the props: the clip is decoded
first (itself work-cached, `kf_cache`) to look up each `Sound:` key, so a
sound record that converts under another event name converts the pose
again.

### <a id="human-folder"></a>People's clips never go to a creature's rig

New Vegas has one creature on the human skeleton, `LegionCreature` (`00140D4B`, cut: nothing places or
names it), so its model folder `characters\_male` gets a [derived rig](fo4_auto_rig_plan.md#order) like any
other creature's. An idle is given to the rig of the folder its clip lies in, and every human clip lies
below that folder: all 202 human idles of New Vegas, and those of its DLC and mods (12 Dead Money, 11
Honest Hearts, 2 Lonesome Road, 110 Party Banter 2), were written for `FNVCharacters_male`, a graph no
person runs, so none of them could play. Fallout 3 has no such creature and was right. A clip under
`characters\_male` is a person's, whatever creature shares the skeleton (`idles.rig_of`).

### <a id="sounds"></a>Sounds an idle plays (2027-01-01, not built or played)

A clip names its sounds in text keys: `Sound: <EditorID>` plays one and
`Enum: StopSounds` ends those its actor still plays. Furniture poses and stand-in
creatures carried the first; plain idles carried neither
([#1069](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1069)). In the builds
of 2026-12-31 that left 23 idle clips silent in FalloutNV (Doc Mitchell getting you
up, eating, drinking, smoking, writing), 31 in Fallout 3 (the birth, James's and
Sarah's deaths, the exam papers), 11 in Point Lookout (the boat ride, the
dancers) and 8 in Zeta (the probe scene).

Vanilla's clips play a sound with the annotation `SoundPlay.<descriptor>` and end
one with `SoundStop.<descriptor>`, in a later clip if need be: the welder's exit
ends the torch its idle started. So `human_clip.sound_events` writes each
`Sound:` key as a SoundPlay, and each StopSounds as a SoundStop of every sound
the clip has started and of every looping one another idle of the build starts
and leaves (`Idles.running`): the birth's heart monitor runs on from one part of
the scene into the next, which ends it. Ending a sound that is not playing does
nothing. A sound in a loop section plays each time round (`each_time`).

A held sound (`...LPM`: Point Lookout's harmonica and jug) plays its recording
once: held, it would never end when its player is called away before the key.

## <a id="records"></a>2. Records: FNV IDLE as an FO4 dynamic idle

`spike/idles.py`, `Idles`: an FNV idle the build uses becomes an FO4 IDLE
on FNV's own FormID (a new record; nothing already built moves).

- **Used:** a converted script's `Idle` property (by EditorID, through
  `attach`) and a line's speaker and listener idles (`pack_info` writes
  `SNAM`/`LNAM` per response, as FNV has them). `VCG01DocGiveMirror`
  replaced the earlier stand-in (`DialogueGiveItem`); being seated, it plays
  only from VCG01's stage-30 script, not on "How'd I do?" ([seated](#furniture)).
- **Fields:** `DNAM` the root graph (seated clips are left out,
  [seated](#furniture)), `ENAM` `dyn_Activation`
  (`dyn_ActivationLoop` with 255/255 seconds when FNV loops forever),
  `GNAM` the clip under `Actors\Character\Animations\<plugin>\` (FNV's path
  below `characters\_male\`), FNV's conditions (`conditions_of`, the
  dialogue's form map), `ANAM` FNV's parent and previous when they are
  built (else 0, loose flag 0x01), FNV's replay delay.
- <a id="loop-counts"></a>**Loop counts (2026-11-16, not yet played).**
  FNV plays a clip's start up to its `StartLoop` text key once, the
  section to `EndLoop` loop-max times, then the rest. A human idle with a
  counted loop (max over 1, not 255) is baked that way into one clip
  (`human_clip.loop_section`, `repeated`; the whole clip without the keys)
  and played once; a loose one also gets `IsIdlePlaying == 0`, so a later
  line asking for it while it holds does not start it over.
  - Dad's Bible verse (`CG01`): four lines on `LooseCrouchTalkA` (10 s,
    kneeling by 1.83 s, `StartLoop` 1.83, `EndLoop` 10.0, loop count 10),
    then `LooseCrouchTalkB`, which starts crouched and stands. Played once
    per line, he stood up between lines. Looped by FO4's own
    `dyn_ActivationLoop` for the counted seconds, he still stood: that event
    repeats the whole clip, kneel-down included (played 2026-11-16). Baked,
    the clip is 83.5 s (965 KB) and kneels once; `CrouchTalkB` on the last
    line, unconditioned, replaces it and stands him up.
- <a id="loop-release"></a>**Releasing a forever loop (2026-11-16, not yet
  played).** An idle looping forever (255) plays on FO4's
  `dyn_ActivationLoop`, which loops until something stops it; FO3/FNV end
  it when another idle plays or the actor's package moves it on. In play
  Dad's `LooseCrouchTalkToBaby` (`CG01` playpen lines `0001F3E0`/`F3DF`,
  then two lines without an idle) stayed on while his next package walked
  him out, so he stayed kneeling. A line whose speaker idle is held (a
  forever or counted loop, `Idles.holds`; `loops_forever` before
  2026-11-19) now also carries `F3NV_LoopIdle`: as it begins,
  `TES4Polyfill.ReleaseLoopIdle` notes the speaker's package and, once that
  changes, plays Fallout4.esm's `ActionIdleStop` (not while sitting).
- <a id="forever-hold"></a>**A forever loop plays its start once (2026-12-01,
  not yet played).** FNV plays a forever idle's clip up to `StartLoop` once,
  then its `StartLoop`-`EndLoop` section until something replaces it. FO4
  has no record for that: `DynamicLoopAnimation` in `MTBehavior.hkx` is a
  plain looping clip generator (mode 1, no crop), and the one-shot
  `DynamicIdle` sends `idleStop` 0.3 s before its end and returns to
  standing. No vanilla human IDLE plays an intro then a loop, and none sets
  the IDLE Sequence flag (0x02). So every 3 to 6 s FO4 replayed the whole
  clip, intro included. The [sequence viewer](fo4_furniture_viewer.md#sequence)
  found 19 FO3 forever idles that jump on that wrap (12 to 534 units against
  FNV's 0 to 6), the CG00 birth sections, `LooseCG04AngryPointingNPC`,
  `LooseStandingMourning` and `LooseMQ08ColAutumnLooksDown` among them.
  - The clip is now baked as FNV plays it: the start once, then the section
    repeated until the clip lasts `HOLD_SECONDS` (60 s;
    `human_clip.filled`, `idles.clip_loops`). FO4 still loops the whole
    file, so the wrap is still there, once a minute instead of every loop.
    The packages playing the CG00 sections have an idle timer of 0, so no
    authored number bounds the hold; 60 s is a size choice: FO3 and its
    add-ons ship about 93 forever clips (6.6 MB before; about 0.6 MB each
    after, about 60 MB in all).
  - Inside the baked clips the largest frame-to-frame jumps match FNV's
    (`LooseCG04AngryPointingNPC` 17.9 against 17.0; `LooseCG00DadSection02`
    3.0 against 2.9). `LooseStandingMourning`'s 6.0 is at its section's own
    join, where FNV's loop jumps 5.9 too.
  - Removing the wrap needs a second idle chained after the first (section
    only, on `dyn_ActivationLoop`), and FO4 has no IDLE field that does it.
- <a id="spline-blocks"></a>**Clip blocks share their boundary frame
  (2026-12-01, found baking the forever clips).** A vanilla FO4 spline clip
  holds 256 frames a block, each block starting on the last frame of the one
  before: block duration 255 frames (8.5 s at 30 fps) in every vanilla clip
  read, 24 blocks for a 5,888-frame one, and frames 255 and 256 decoding
  identical (10 of 10 clips) when read 256 apart. PyNifly's FO4 writer
  packed blocks 256 apart under that 8.5 s duration, so the game read every
  block after the first one frame off, and `repeated()`/`trimmed()` set the
  shared-frame count over that packing, which for some lengths named a block
  that was not there (`MS13MezzCharm`'s baked clip would not read back). The
  reader and writer now share frames (`anim_fo4.block_layout`); the block
  count and duration always come from the frame count. A vanilla clip
  written and read back differs by at most 3e-5. Every converted clip over
  256 frames changes; the Skyrim writer keeps the old step (unverified
  there).
- <a id="idle-switch"></a>**Switching from a held idle (2026-11-16, not yet
  played).** FO3/FNV start each line's speaker idle over whatever the last
  line left playing; FO4 starts no dynamic idle over a running one. In play
  Dad's baked `LooseCrouchTalkA` (83.5 s) was still running when the verse's
  last line asked for `LooseCrouchTalkB`, which never started, so he stayed
  kneeling. A line whose opening speaker idle is not held itself, in a topic
  where another line's speaker idle is held (counted or forever,
  `Idles.switch`), now plays that idle from `F3NV_SwitchIdle` instead of
  its SNAM: as it begins, `TES4Polyfill.SwitchIdle` plays `ActionIdleStop`
  and then the idle, retried for up to 2 s (traced `switchidle`).
  - *The stop stood him up (2026-11-24, from play).* `ActionIdleStop` goes
    to the graph's standing state, and `CrouchTalkB` starts crouched, so
    Dad stood up, knelt again and stood ("stand up, kneel down, then stand
    up again"). FO3 goes from `CrouchTalkA` straight into `CrouchTalkB`.
    The switch idle now also gets a **bridge**: a loose copy of it on
    `dyn_ActivationLoop` (`Idles._bridge`, EditorID `<idle>Bridge`, FormID
    hashed from the FNV idle at site `FNV idle bridge`). The graph's loop
    wildcard may leave a running one-shot (see
    [the idle review](fo4_idle_review.md#graph)), and from the loop state
    the one-shot idle starts, so `SwitchIdle` plays the bridge, then the
    idle, without the stop. If the bridge is refused it stops first as
    before. If the idle never starts after the bridge did, the bridge is
    stopped. Not played yet.
- <a id="line-gestures"></a>**A counted line gesture ends with its line
  (2026-11-24, from play, not played since).** In play Dad cheered with
  his hands through the Overseer's whole Pip-Boy speech. The trace of the
  2026-11-19 run shows why: his "Happy birthday!" (`CG02IntroYell`,
  `LooseBDayDadCheerTalk`, loop count 10 on a 5 s section) started at
  345.9 s as one baked 50 s one-shot. His next two lines could not replace
  it, and the Overseer spoke from 362.7 to 390.1 s. It stopped only at
  390.3 s, when Dad's package changed (`F3NV_LoopIdle`).
  - FO3's IDLE `Animation Group Section` tells the two kinds apart (low 6
    bits; xEdit `wbIdleAnam`): `CrouchTalkA`/`B` are 20, Whole Body, while
    the cheers, `GivePipBoy` and the beckoning are 7, Special Idle. FO3's
    own talk gestures (`DialogueIdles`, 158 of its 160 nodes) are on
    Special Idle, and the GECK's Idle Animations page says a new animation
    on a group ends the one playing there. So a Special Idle line gesture
    lasts as long as its line, and the loop count only covers a line
    longer than one loop. A Whole Body pose such as the Bible verse
    kneeling holds across lines until another replaces it.
  - A line whose speaker idle is a counted loop on Special Idle
    (`idles.gesture`, `Idles.gestures`) carries `F3NV_GestureIdle` on its
    last part. Its OnEnd plays `ActionIdleStop` (`TES4Polyfill.EndGesture`,
    traced `gesture`), not while sitting. Forever loops are left as they
    were.
  - Reach: Fallout 3 87 line uses of 28 such idles (the CG02 cheers,
    crying, beckoning, `DoctorEyeExamineA`); New Vegas 15 uses of 7. Whole
    Body counted ones (not touched): FO3 4 uses (`LooseCrouchTalkA`,
    `MS17ViolinPlayer`), FNV none.
- <a id="stop-idle"></a>**Scripts that stop an idle.** `StopIdle` (JIP) and `PickIdle` become
  `TES4Polyfill.StopIdle`: `ActionIdleStop`, not while sitting, which the three helpers above use too. The
  row before it sent `PlayAnimation("IdleForceDefaultState")`: no FO4 human graph has that event, and
  `PlayAnimation` refuses an actor, so each call logged an error (the script probe's laptop run).
  In use: `PickIdle` twice in one New Vegas script (the Legate's camp, as combat starts, where FO4 gets the
  legionary up by itself), `StopIdle` 56 times in mods.
- <a id="script-conditions"></a>**A script plays an idle whatever its
  conditions (2026-12-31, not built).** FNV's `PlayIdle` (`005CB2D0`) hands the
  idle to the actor and tests nothing. FO4's Papyrus one (`14110D4E0`, by
  `SetupSpecialIdle`) tests the idle's conditions and plays nothing when they
  fail. So `DogSitLooping`, whose `GetRandomPercent <= 0` keeps it out of the
  dogs' own idles, would have seated Old World Blues' card-playing dogs once in
  a hundred, and MQ01's behemoth stretched once in nine.
  - An idle with conditions that a script names is now also written without them
    (`Idles.named`; EditorID ending in `Scripted`, its id derived from the FNV
    FormID). Lines, packages, markers and trees keep the one with.
  - In the two games and nine add-ons 28 get such a copy (13 in New Vegas): 21
    people's, 2 spore carriers' and 5 on Fallout 4's creatures. For 16 the
    conditions could have failed; the other 12 had lost theirs already, a
    function of theirs having no FO4 like.
- **Left out:** an idle whose clip is missing (2 of Doc's) or is neither a
  human clip, nor in an own rig's folder, nor a [creature's](#creatures) on
  Fallout 4's skeleton. A rig's idles play on that rig's graph with vanilla
  creatures' `dynamicAnim` events ([rig idles](fo4_own_rig.md#idles), built
  2026-11-06).
- **Idle trees:** only the ambient one is built ([trees](#trees)).

## <a id="trees"></a>Ambient idle tree (built 2026-11-06, not played)

`Idles._ambient_tree`. FNV's 1,098 conditioned idles sit in 109 trees,
but most of them are not ambient:

- 394 furniture idles (seated; they crashed in October, [seated](#furniture));
- 160 dialogue gestures, 60 hit reactions and 44 V.A.T.S. melee moves,
  which FO4's own graphs already play.

The FNV root's `AnimGroupSection` does not tell them apart (hit reactions
and `GeneralIdles` both read 135), so the ambient root is named by EditorID:
`GeneralIdles` (Fallout3.esm uses the same name). It is built only by the
plugin owning it; DLC exports carry their master's idles.

**What vanilla does.** `ActionIdle` (AACT `00013002`) has 27 children:
one root per creature graph, plus three human ones.

- `WeaponAltIdleRoot` names `WeaponBehavior.hkx`, `MeleeAltIdleRoot` names
  `MeleeBehavior.hkx`, and `FurnitureIdleRoot` names `FurnitureBehavior.hkx`.
  So the engine runs `ActionIdle` for humans, picking roots by graph.
- A group node holds only EDID, conditions, DNAM (the graph), ANAM and DATA:
  no event (ENAM), no clip (GNAM), not loose.
- The roots' parent is `ActionIdle`, and each root's previous is 0.

No vanilla root names the human root graph (`RaiderRootBehavior.hkx`), so
whether the engine plays this tree is untested. If it doesn't, nothing else
changes.

**What is built.** FNV's root goes under `ActionIdle`, with group nodes
shaped as vanilla's. Leaves are the standing dynamic idles ([records](#records)),
each played once. Each node keeps FNV's conditions and replay delay; its
previous is FNV's, skipping left-out siblings. A node is left out, with
everything below it, when:

- its conditions don't convert (counted `ambient idle left out
  (conditions)`);
- it needs the weapon drawn (`IsWeaponOut == 1`, not ORed). FO4 plays those
  on the weapon graph (`WeaponAltIdleRoot`), and FNV's weapon-type values
  don't map;
- it is a group with nothing kept below it.

**Sitters stay seated.** FO4 played the tree on seated NPCs: they stood
up, played the idle and sat down again. FNV's root has no sitting test,
because FNV's engine never offered that tree to a sitter. Vanilla FO4 gates
its standing talk roots with `GetSitting == 0` (`CreateABotTalkRoot`,
`PowerArmorTalkWeaponRoot`). The root and every loose idle on the standing
graph (a line's speaker or listener idle) now carry that test first, ahead
of FNV's own conditions so their OR groups stay intact (`idles.STANDING`).

**Retry rate (2026-11-08, after play: Captain Parker and Bert Gunnarsson
in Aerotech swatted and scratched every 2–10 s, initiateStart in the trace).**
An idle actor retries its idle tree every `fAIIdleWaitTime`: 1.0 s in FNV
(the `fld1` default where FalloutNV.exe registers it, setting object
`0x11CDD30` per JIP's `settings_enum.h`), 0.1 s in FO4 (Fallout4.esm GMST).
FNV's own throttle is a `GetRandomPercent < 1` on `NPCGeneralIdles`, sized
for one try a second, so FO4 passed it ten times as often.
- *A second random gate failed (1108d, played 2026-11-09).* A
  `GetRandomPercent < 10` on the root left the gaps unchanged (Bert: 5.2,
  3.9, 4.8 s before; 2–10 s after). A random test cannot space FO4's idles:
  its tries are too frequent, or the tests share one draw.
- *Replay delays instead (built 2026-11-09, not played).* Vanilla spaces
  ambient-tree leaves by Replay Delay (`FeralGhoulSitIdle` 21 s,
  `DogIdleFlavorDefault_PoseASit` 25 s; humans have no random ambient tree).
  `Idles._space` gives each kept leaf of a group FNV's mean gap for that
  group, `FNV_IDLE_WAIT` over the chance of the `GetRandomPercent <` tests on
  it and its parents, times its kept leaves, or FNV's own delay if longer.
  `NPCGeneralIdles` (1%, 6 leaves): 600 s each, so at most six general
  idles per 10 minutes, against FNV's mean of one per 100 s.

The tree's own idles are in the form map, for `IsLastIdlePlayed`. Its
form-list tests (`GetEquipped`, for example `FistWeaponsList`) are made the
way a line's are ([condition forms](fo4_pipeline.md#dialogue-conditions)).

Expected from FNV's 31 nodes:

| Branch | Result |
|---|---|
| Drunk walk ×3 (`NVDrunks`, `NVBuzzed`) | Built |
| Smoking (`SmokerFaction`) | Built |
| Swatting, scratching ×2, nose-picking ×2, nail-biting (`GeneralIdleFaction`) | Built |
| Pip-Boy (`GetStageDone` on no quest) | Left out: it never passes in FNV either |
| Weapon loiters (2hr, 2ha) | Left out: they need the weapon drawn |
| `PlayerOrNPCIdles` / `SIRelaxed` | Left out: `GetArmorRating` has no FO4 function |

**Unverified.** The tree passes `GetCurrentAIProcedure != 4 / != 10` (FNV:
dialogue, eat) through unchanged. Those values come from the Oblivion
lineage. Vanilla FO4 tests only 47 and 50, and no FO4 value list exists
offline.

## <a id="own-markers"></a>Idle markers on their own idles (built 2026-11-26, not played)

**Code:** `spike/idle_markers.py` (`IdleMarkers.own`, `pack_marker`),
`spike/cell.py` (`CellBuilder.idle`).

An FNV idle marker matched no vanilla FO4 marker unless its idles' clip names
were in the `PLAYS` hand table, so a mod's marker listing its own new
animations became `EmptyIdleMarker` and the NPC just stood. Now a marker with
no stand-in is written as FO4's own IDLM on its FNV FormID (`fnv_id`), listing
those of its idles this build converts (`Idles.idle`: human clips, seated
ones as flavor, own-rig creature clips). Vanilla does the same: all 30 of
Fallout4.esm's markers that list idles list loose `RaiderRootBehavior`
dynamic idles on `dyn_Activation` / `dyn_DoNotInterrupt`
(`NPCStandingExamineIdleMarker` → `IdleThinking`), which is what converted
FNV idles are. FNV's and FO4's idle fields are the same (xEdit
`wbIdleAnimation`: IDLF, IDLC, IDLT, IDLA); the record keeps FNV's bounds,
flags and timer and adds IDLF bit 3, which all 30 vanilla markers set (FO76
names it Loose Only). FO4's IDLC is one byte (FO3/FNV's had three unused
after it). With none of its idles converting, the marker is still the empty
one. Counted `IDLM (own idles)` and `idle marker placed on its own idles`.

Census (markers with no stand-in now written / their placed references; still
empty / references): FalloutNV.esm 26/38, 7/70 (protectron 55, Mr. Gutsy 15:
no own rig); Fallout3.esm 11/63 (giant ants 43 on their own rig), 6/105
(mirelurks, yao guai, brahmin, behemoth, protectron); Anchorage 19/8, 6/0;
Broken Steel 14/10, 6/0; Point Lookout 15/6, 9/53; The Pitt 17/14, 9/23.
Examples: watering plants (18 refs), Mesmetron daze, picking up from the
ground, Anchorage's power armor and freezing idles, Dunwich's preacher.
Markers with a `PLAYS`/`MARKERS` stand-in are unchanged.

Since 2026-12-31 (#861, not built) the protectrons' and Mister Gutsies' markers
play their own [converted idles](#creatures): `DefaultRobotIdleMarker` (55 placed
in New Vegas, 11 in Fallout 3) and `SSHQMrJanitorWorkingIdleMarker` (15). Those
of mirelurks, yao guai, brahmin and behemoths are `PatrolIdleMarker`, as the
ghouls' are, on which each plays its race's flavor idles: 94 placed in Fallout 3,
35 in Point Lookout, all empty before.

## <a id="furniture"></a>3. Seated idles (Doc's chair)

**Since 2026-11-23 (commit `66191142`, built, not watched in game):** every
seated idle, a line's included, converts as a flavor idle on the chair's
furniture graph (`dyn_Flavor`, or `dyn_FlavorLooping` for a forever loop;
`idles.FLAVOR_EVENTS`), as vanilla's seated flavor idles do. The
October history below led there; where it says seated clips are left out of
lines, that was true until then.

- Doc sits through FO4's own furniture: the chair keeps FNV's markers and
  FO4's sit animations play ([furniture](fo4_spikes.md#spike-2-furniture)).
- A seated FNV clip carries the whole seated pose; its `COM` height
  matches FO4's chair loop (above), so Doc stays on the seat.
- **Root graph on a seated actor crashed (played 2026-10-19).** The first
  build named the root graph for every idle. Four seated speaker idles
  played on Doc (`VCG01DocWhoaThere`, `SitChairTalkPlayerD`,
  `SitChairTalkPlayerA`, `VCG01DocGiveMirror`). When his package changed
  at VCG01 stage 40 and he left the chair, FO4 reset his graph to its base
  state (`ActionInitializeGraphToBaseState`, `InitializeMTGraph`), and
  Havok crashed cloning nodes in that reset (`hkThreadMemory::blockAlloc`
  under `hkbBehaviorGraph::getOrCreateNodeClone`). The clips' array
  headers all carry Havok's do-not-free flag, which rules the files out as
  the source. Vanilla never plays a root-graph `dyn_Activation` on a
  seated actor.
- **The furniture graph crashed too (played 2026-10-19).** Named
  `FurnitureBehavior.hkx`, as vanilla's seated `dyn_Activation` idles
  (played by script, never as speaker idles) are, `VCG01DocGiveMirror` on
  "How'd I do?" did not play (the line ended in 0.2 s). About 2 s later
  the game crashed freeing a behavior graph on a job thread
  (`~hkbBehaviorGraph` → `hkThreadMemory::getMemoryStatistics`, from
  `BSResource::EntryDB<BShkbHkxDB>::FlushReleases`). That looks like the
  idle's graph loaded as a resource of its own. A vanilla clip round-tripped
  through our writer matches FO4's object headers byte for byte, apart
  from the spline data's size and a null resource name, so the clips are
  not the suspect.
- **Seated clips are left out of lines** (`idle left out (seated)`). Played
  2026-10-19 with every seated clip left out: no crash at the hand-over or
  the stand-up.
- **Played by script on the furniture graph, a seated clip works (played
  2026-10-19).** Single-change test: `VCG01DocGiveMirror` names
  `FurnitureBehavior.hkx` (`dyn_Activation`, absolute clip) and is played
  only by FNV's own VCG01 stage-30 script (`PlayIdle`); no line carries
  it. The hand-over played, with no crash then or at the stand-up. That
  is vanilla's shape for scripted seated idles. So the earlier crash came
  from the trigger, a seated clip as a line's speaker idle, which vanilla
  never does. `Idles.named` (a script's `Idle` property) builds seated
  clips this way; `Idles.line` still leaves them out.
- **Seated line idles by script crashed (played 2026-10-19, removed).**
  Each line whose first-response speaker idle was seated carried a helper,
  `TES4_LineIdle` (TopicInfo; `OnBegin` played the idle on the speaker),
  and no `SNAM`. That covered 22 lines (card points 14, shrug 4, "Whoa
  there", `SitChairTalkPlayerA`/`D`, "How'd I do?"). The animations played
  through the psych test. Then the game crashed in a plain per-frame graph
  update on Doc (`hkbStateMachine::updateSync` under
  `hkbBehaviorGraph::update`, a job thread) during the trait intro, whose
  lines carry no idle. Suspected, not confirmed: many furniture-graph
  dynamic idles back to back, a line's idle starting while the last still
  plays, leave the graph broken. The single scripted mirror call never did
  that. Removed: seated line idles stay left out, and only a script's
  `Idle` property plays a seated clip. Untried: the vanilla seated-talk
  route (root graph, `dyn_talkGeneric`) and special furniture (a base-game
  `HumanRaceSubGraphData` edit). A clip is seated when its first frame has
  both thighs near level (drop over length under 0.5) and the pelvis
  below 0.75 of its rest height (`human_clip.SEATED`). Over the 20 clips
  the region uses, the split is clean: Doc's 4 and FNV's `SitChairTalkA`/
  `D` measure 0.54 pelvis and 0.04-0.21 drop; standing clips measure
  0.94-0.98 and 0.92-1.00; the crouching thug clips measure 0.66-0.83.
  It is measured from the clip, not authored: FNV plays a special idle
  over whatever the actor is doing.
- FNV's own chair stand-up (`NVchairStandDoc`, a tree idle conditioned on
  Doc) is left to FO4's furniture exit.

## <a id="seated-eat"></a>Eating and drinking in a seat, smoking on a wall lean (research 2026-12-01)

Why the CG02 birthday party (FO3) eats nothing, and what would bring back
FO3's seated eating, seated drinking and wall-lean smoking. **Built
2026-12-01, not played:** steps 1 and 2 of the recommendation
([seat packages](fo4_pipeline.md#seat-packages)) and the smokers' variant
([smokers](fo4_pipeline.md#smokers)). Steps 3 and 4 (FO3's own chair meal
clips, item-picked drinks) are not built. The scratch scripts are in `temp/` (`eat_idle_census.py`,
`fo4_eat_census.py`, `fo4_eat_packs.py`, `eat_inputs.py`, `eat_seat_census.py`,
`eat_clip_tracks.py`, `chair_census.py`, `fo4_meal_clips.py`,
`graph_eat_events.py`).

**In short.** Seated eating and seated drinking are one FO3 mechanism: an Eat
package seats the actor, and the furniture idle tree picks the clip by the
seat and by the item being eaten. Fallout 4 has the same pair: its `Eat`
template seats the actor and eats, and its `FurnitureIdleRoot` plays the
seat's own meal clips when the chair carries `AnimFurnAllowEating`. We lose
it three ways. A converted Eat is aimed at any chair and may wander. A Sit
(the 2026-12-01 change) never eats. Converted chairs have no eating keyword.
The wall-lean smoke fails for another reason: a pose's flavors play for
everyone, and FO3 gives the smoke only to `SmokerFaction`.

### What FO3 and FNV do (both games have the same tree)

- **The package.** Eat (PKDT type 3): "If radius is given, any chair within
  the location radius is valid to eat in" (GECK, Eat Package). A location
  near one seat reference with radius 0 is that seat. The target names the
  item: a specific object, or an object type (0 any, 18 food).
- **The clip.** `FurnitureIdles` > `Sitting` > the seat's marker branch.
  Each branch has a food node conditioned on `GetCurrentAIProcedure == 10`
  (Eat) and no `AnimationRestrictedHeadGear`. Its leaves are picked by
  `GetIsUsedItem` on form lists of the item being eaten:

| Seat (FO3 branch) | Food node | Item list → idle (clip) | Prop (ANIO) |
|---|---|---|---|
| Chair (`ChairSitting`) | `SitChairFood` `00053BB0` | MeatFood → `SitChairEatA` (`SitChairEatA.kf`); AlchoholicDrinks → `SitChairDrinkB`; NonAlchoholicDrinks → `SitChairDrinkA`; else `SitChairEatB` | `aoBeer01` on DrinkB, `aoChairEatingGenericFood` on EatB; none on EatA, DrinkA |
| Chair in `TableChairs` (19 FURN, the diner booths and school desks) | `EatAtTable` `0006F8C9` | MeatFood → `SitTableChairEatA`; Alcoholic → `SitTableChairDrinkB`; NonAlcoholic → `SitTableChairDrinkA`; else `SitTableChairEatB` | `aoDrinkingGlass`, `aoBeerBottle`, `aoGenericMeal` + `aoEatingTableSpork` |
| Stool (`StoolSitting`, slot 15) | `SitStoolFood` `00053B9C` | MeatFood → `SitStoolEatMeat`; Alcoholic → `SitStoolDrinkBeer`; NonAlcoholic → NukaBottle/Mug/Glass (`SitStoolDrinkB`/`A`.kf); else `SitStoolEatGeneric` | `aoBeer02`, `aoStoolEatingGenericFood`; none on the Nuka, mug and glass drinks |
| Floor sit (slot 17) | `FloorSitFood` `000506ED` | Alcoholic → `FloorSitDrinkAlchohol`; else `FloorSitDrink` (skirt variants for women) | `aoBeerBottle`, `aoDrinkingNukaBottle` |
| Standing (no seat) | `EatIdles` `00003BE3` | Alcoholic → `BeerDrinkingStanding`; else `SodaDrinkingStanding` (`DrinkingStandingA.kf`) | `aoBeer03`, `aoDrinkingStandingB` |

- **"The seated drink idle" is one of these leaves**, not a separate idle.
  Stanley's `CG02PartySitStanley` (`0009D1C2`) names Nuka-Cola (`0001519E`)
  at `DinerStool01L`, so FO3 plays `SitStoolDrinkNukaBottleA` (`00053BA6`,
  `SitStoolDrinkB.kf`). The two party packages at `DinerBooth01Table*`
  (`TableChairs`) play `SitTableChairDrinkA` with a glass.
- **Clips.** Chair, table and floor clips carry the legs (59 tracks). The
  stool eat and drink clips have none (50 tracks: no pelvis, thighs, calves
  or feet), as the [stools](fo4_pipeline.md#stools) note already says.
  Shown alone in the [furniture viewer](fo4_furniture_viewer.md),
  `SitStoolDrinkNukaBottleA` stands our body up with its legs at rest. It
  needs the stool's held pose under it (`PoseClip.under`).
- **Unknown:** the leaves without an ANIO (meat, Nuka, mug, glass) must show
  the eaten item some other way, maybe the item's own model in the hand. Not
  checked in `Fallout3.exe`.

### What Fallout 4 has

- **The `Eat` template** (`00003874`) runs Travel, then Find a chair while
  sandboxing, then Sit with Eat and Sit at once. The inputs of its instance
  `V81CitizenEat7x4` (`001AE26C`, the one `INSTANCES['Eat']` copies), named
  as `value_slots` names them: 0 Eat Location, 4 **Chair Object**
  (TargetSelector), 8 Allow Eating?, 14 **Allow Wandering?**, 17 **Food
  Object** (TargetSelector), 18 **Create Fake Food?**. All 45 vanilla Eat
  instances aim at any chair (object type 27, Furniture: Chairs), any food
  (type 15), with fake food on. None names one chair.
- **The meal itself** is FO4's furniture idle tree. `FurnitureIdleRoot`
  (`00030AFC`, under `ActionIdle` `00013002`, `GetSitting == 3`) >
  `FurnitureIdleUseItemRoot` (`001C63D7`, not `AnimArchetypeElderly`) >
  `FurnitureIdleEatingRoot` (`000673BE`, no worn `AnimHelmetCoversMouth`
  `001E5F73`, `GetIsUsedItemType == 17`) > `EatingInFurniture`
  (`000673BF`, `CurrentFurnitureHasKeyword AnimFurnAllowEating`, event
  `idleEatStart`). The used item is set by the Eat procedure, so a Sit
  package never reaches it.
- **Graphs.** `FurnitureBehavior.hkx` and `FurnitureNoMirrorBehavior.hkx`
  both declare `idleEatStart`, `idleStopEating` and `FurnitureDoneEating`.
  Vanilla's `FurnitureIdleStopEatingWorkbench` (`001835A3`) is an IDLE that
  sends `idleStopEating`.
- **Clips** (`Fallout4 - Animations.ba2`): `EatStart`, `EatIdle`, `EatVar1`,
  `EatVar2`, `EatEnd` under `furniture\chair\neutral`,
  `furniture\barstool\neutral`, `eatingtable`, `eatingbar`, `noodleshop`
  (each with a female folder). FO4's chair and bar-stool "eating" drinks:
  it loads `AnimObjectHandCup` (`001BE8AC`) with the face archetype
  Drinking. The table and bar clips load `AnimObjectFoodPlateOnTable`
  (`0013615B`), `AnimObjectLeftHandFork` (`0013615C`) and
  `AnimObjectDrinkingCup` (`0013615A`).
- **Keywords.** `AnimFurnAllowEating` (`00144A65`) is on 98 vanilla FURN,
  nearly every NPC chair, stool and bench. Which meal a seat plays is its
  animation keyword's `HumanRaceSubGraphData` entry (read 2026-12-01):
  `AnimFurnChairSitAnims` (`00030BB2`) → `Chair\Neutral` (the cup);
  `AnimFurnBarStool` (`00074EC7`) → `BarStool\Neutral` (the cup);
  `AnimFurnChairWithTable` (`00139F9E`, 8 FURN) → `EatingTable` first, then
  `WritingTable`, `Chair\Neutral` (plate and fork);
  `AnimFurnStoolWithBar` (`0014237C`) → `EatingBar`, `BarStool\Neutral`.
  Vanilla's `FurnitureWriting` (`001C63D6`, `idleLoopingStart`) also asks
  for `AnimFurnChairWithTable` and comes before the eating root. Loose seated eat idles exist for
  scenes: `IdleChairSitEatingOnTable` (`0013615E`) and
  `IdleStoolSitEatingOnBar` (`001368B4`), root graph, `dyn_Activation`.

### Why we play none of it

- **A converted Eat** copies `V81CitizenEat7x4` with only its location
  replaced (`PLANS['3']`). Its Chair Object stays "any chair" and Allow
  Wandering stays on, so an actor whose Find misses sandboxes off. That is
  the wandering seen at the party.
- **The 2026-12-01 change** makes an Eat at one seat a Sit (`SEATED_PLANS`).
  The actor stays seated, but no Eat procedure means no used item, so
  `FurnitureIdleEatingRoot` never passes.
- **Chairs** (slots 11-14) take FO4's own chair keywords
  (`furniture.SEAT_KEYWORDS`), without `AnimFurnAllowEating`. Even a working
  Eat would not eat in them, and their meal would be FO4's cup, not FO3's.
- **Stools** have their own pose with `AnimFurnAllowEating` and one meal:
  FO3's leaf with no item (`SitStoolEatGeneric`). FO4's meal does not say
  the item, so the item-picked drinks are left out.
- **Floor sits** have no meal: they are on `FurnitureNoMirrorBehavior`, and
  no vanilla meal plays there (both graphs declare `idleEatStart`, though).

### Recommended: an FO4 Eat aimed at the seat, with the seat's meal

1. **Keep the Eat; aim it at the seat.** An FNV Eat near one seat reference
   becomes an Eat copy whose **Chair Object** is that reference (PTDA type
   0, specific reference), its location near it, Create Fake Food on (as all
   45 vanilla ones). This is FO4's own mechanism: the engine seats the
   actor, sets the used item, starts `idleEatStart` and ends with
   `idleStopEating`. Turn Allow Wandering off when the location is one seat,
   since FO3 seats the actor or wanders only when there is no food (GECK).
2. **Every converted chair gets `AnimFurnAllowEating`**, as vanilla's do.
   That alone plays FO4's chair meal (the hand cup).
3. **FO3's own clip on chairs:** give chairs a pose as the stools have
   (`furniture_poses._seat`; it asks `SittingIdles` for the meal with
   `GetCurrentAIProcedure == 10`). Chair clips have legs, so they need no
   `under`. A `TableChairs` chair would get `EatAtTable`'s leaf. Without this
   step the chairs keep FO4's clips and the meal is FO4's cup. A cheaper
   middle step for FO3's `TableChairs` (19 FURN) is FO4's own
   `AnimFurnChairWithTable`: its table meal has a plate and fork, as FO3's
   has.
4. **Item-picked clips** (drinks, meat) need more than one meal per seat.
   FO4 has one per subgraph entry, so the item cannot pick one. The packages
   that name one item know their clip at convert time:
   `SittingIdles.playing(slot, furniture, SITS, GetCurrentAIProcedure=10,
   GetIsUsedItem=<item's lists>)`. They could take an actor-keyword variant
   pose, as [actor poses](fo4_pipeline.md#actor-poses) do. That touches 4
   FO3 packages (all Nuka-Cola, all CG02) and 4 FNV packages (whiskey,
   vodka). The rest name no item and get FO3's own no-item leaf, the one
   FO3 plays for those too.

**If the Eat aimed at one seat wanders anyway**, the fallback keeps the Sit
of the 2026-12-01 change. Its idle list (or OnBegin idle) gets an IDLE on
the seat's graph sending `idleEatStart`, conditioned
`CurrentFurnitureHasKeyword AnimFurnAllowEating` (`EatingInFurniture`
without the used-item test). Its OnEnd idle gets one sending
`idleStopEating`, as `FurnitureIdleStopEatingWorkbench` does. The same seat
clips play, but the eat loop is ours to start and stop, not the engine's.
Untested: whether the graph starts eating with no used item.

**Rejected:** a `PlayIdle` from the package fragment (a Papyrus copy of what
the idle list does), and FO3's leaf as a plain seated `dyn_Flavor` idle. The
stool clips have no legs and would stand the body up (viewer above), and a
flavor is not a meal: it does not loop as one or end with the package.

### The wall-lean smoke

- **Source.** `WallLeanSmoking` (`000711A8`, both games) under
  `WallLean` > `WallLeanIdles` (`GetSitting == 3`, `GetRandomPercent < 30`).
  Its own conditions: weapon not out, `GetInFaction SmokerFaction`
  (`000711A4`), no `AnimationRestrictedHeadGear`, `GetRandomPercent < 50`.
  Its clip is `SmokingStanding.kf`, loops 2-5, with the cigarette
  (`aoCigarette`, stood in by `AnimObjectCigarette` `000C1AF5` through
  [props](#props)). The clip is a full standing body (42 tracks, legs
  included), so FO3 stands the actor up off the wall to smoke. The viewer
  shows FNV's and ours standing alike.
- **Why it is dropped.** The wall-lean pose ([wall lean](fo4_pipeline.md#wall-lean))
  plays FO3's `WallLean` clips with its flavors. A pose's flavors play for
  everyone, and `SittingIdles` skips an idle that asks for a faction
  (`IDLE_FACTS`). Not the eating failure: no package or item is involved,
  only who the actor is.
- **FO4.** Its smoking is a standing flavor, not a lean: `NPCSmokeIdleMarker`
  (IDLM `000E210E`) sets the flavor keyword `AnimFlavorSmoking`
  (`000B1CF4`, its `QNAM`), and `HumanRaceSubGraphData` maps that to
  `mt\neutral\smoking`. No vanilla furniture smokes.
- **Recommended:** a smokers' variant of the wall-lean pose, the
  [actor poses](fo4_pipeline.md#actor-poses) mechanism with the faction in
  place of `GetIsID`. Each NPC in `SmokerFaction` gets a keyword. The pose
  gets a second subgraph entry asking for that keyword and the pose's, whose
  flavors add `WallLeanSmoking` with its cigarette. No script adds or removes
  `SmokerFaction` in either game (0 hits in SCPT), so the faction is fixed
  authored data and a keyword carries it. Vanilla's own per-actor furniture
  gate is an idle-tree condition instead (`FurnitureUseRadio` asks the
  actor's `HasKeyword`). A `dyn_Flavor` leaf under a new root on
  `FurnitureNoMirrorBehavior` could ask `GetInFaction` directly. No vanilla
  root names that graph, though, so whether the engine plays it is as
  untested as the [ambient tree](#trees).

### Reach

| | Fallout 3 | New Vegas |
|---|---|---|
| Eat packages (PKDT 3) | 296 | 317 |
| … near one seat | 77: 64 chairs (2 `TableChairs` booths), 13 stools | 20: 18 chairs, 2 stools |
| … naming one item | 4 Nuka-Cola (CG02: 2 stools, 2 booths) | 4 (whiskey ×3, vodka ×1) |
| Chair FURN (slots 11-14) / placed, gaining `AnimFurnAllowEating` | 107 / 3,102 | 114 / 3,237 |
| Wall leans placed (slot 19) | 147 | 352 |
| NPCs in `SmokerFaction` | 207 (+ Pitt 156, Broken Steel 32, Point Lookout 3, Zeta 3) | 411 (+ Dead Money 3) |

Add-ons: Honest Hearts adds 6 Eat packages at floor sits (food type), and The
Pitt adds 3 with no seat. Step 2 also changes Sandbox packages: a sandboxer
allowed to eat (`ALLOWS`) can now eat in a converted chair, as FO3's could.

### Not known yet

- Whether FO4's Eat takes a specific reference as its Chair Object (vanilla:
  0 of 45).
- Whether an Eat copy keeps the actor seated between meals or stands it up
  to re-Find. Vanilla's diner residents loop it.
- How FO3 shows the item on the leaves without an ANIO.
- Whether a meal plays on `FurnitureNoMirrorBehavior` (floor sits, Honest
  Hearts' 6). The graph declares the events, but vanilla never uses them
  there.
- Whether an eater at an `AnimFurnChairWithTable` seat writes instead of
  eating: `FurnitureWriting` is the first child of the root the eating root
  sits under, and it does not ask for a used item.

## <a id="off"></a>Switched off (2026-10-19)

With the line route removed, the mirror on its stage-30 script still
crashed once, intermittently: in the player's furniture-graph release as the
looks menu opened (`hkThreadMemory::blockAlloc` under
`BSBehaviorGraphSwapSingleton::KillSDM`), seconds after Doc's clip played. All
four crashes are in Havok memory or graph code after an FNV clip played,
across three graph routes, which points at the clip data (heap corruption
from a clip the engine decodes badly) more than at any route. One structural
difference was found: our clips carried a constant scale channel on 55 of 95
tracks (skeleton.hkx's bone scales are off 1 by up to 4e-5), which vanilla
clips never have. Fixed in code (`human_clip.UNIT_SCALE`); the track masks
now match vanilla's shape. That it was the cause is unproven.

`idles.CONVERT` was off then (removed 2026-10-21: [standing](#standing)):
builds wrote no IDLE, clip or line idle, as before this work. Next test, one change: a vanilla clip re-encoded by our writer
played as the mirror (isolates the encoder), then the scale-fixed FNV clip.

## <a id="encoder-test"></a>Encoder test (built 2026-10-19, played 2026-10-21)

**Question.** Do clips our writer encodes break Havok, whatever the
motion? All four crashes came after an FNV clip played, on three graph
routes, in Havok memory or graph code. A clip is two things: the motion
(FNV's, retargeted onto FO4's skeleton) and the encoding (our Havok 2014
spline writer, `anim_fo4.write_fo4_animation`). This test keeps the
motion vanilla's and the encoding ours.

**Setup** (`idles.PROBE`). With `CONVERT` off, only the idles PROBE
names are built: `VCG01DocGiveMirror`, by the route already played
without a crash at the time, played only by FNV's VCG01 stage-30 script
(`PlayIdle`) on `FurnitureBehavior.hkx` with `dyn_Activation`, no line
carrying it. Its clip is vanilla's `IdleSitFemaleReactingToViolence`
(Kellogg's synth scene, a seated `dyn_Activation` on the furniture graph
in Fallout4.esm), read from Fallout 4 - Animations.ba2, decoded and
written again by our writer (`Probe\IdleSitFemaleReactingToViolence.hkx`
under the plugin's clip folder). Everything else matches the build that
played without a crash.

**Offline check of the re-encoded clip:** duration (10.7 s), 322 frames,
95 tracks, 2 blocks, bone names, binding, skeleton name (`Root`) and its
HeadTrackingOff event are vanilla's; the first 64 header bytes are
identical; decoded, rotations differ by at most 2.9e-4, translations by
2.9e-6, scales not at all. Ours is 80,584 bytes against vanilla's 67,440
(our writer compresses less).

**To play:** a save before Doc's hand-over ("How'd I do?", VCG01 stage
30). Doc should play the Kellogg-scene seated reaction in place of the
mirror hand-over. Play past it: the stand-up, the looks menu (where the
last crash happened), and leaving the house. Repeat from the save two or
three times, as the last crash was intermittent.

**Reading the result.**
- Crash: the encoder is the suspect. Next, the control: the same clip
  unencoded (PROBE's flag False, GNAM naming vanilla's own file). If the
  control is clean, the encoder is confirmed; if it also crashes, the
  route is at fault.
- No crash: the encoder is cleared. Next, the scale-fixed FNV mirror
  clip alone (PROBE emptied for that idle, its own clip converted), which
  tests the retargeted motion and the scale fix.

**Played 2026-10-19: no crash.** The re-encoded vanilla clip played as
the hand-over, then the stand-up, the looks menu and leaving the house:
the first run and a couple more from the save. The encoder is cleared: our writer's files play
safely on this route. (One run lost the player's controls after the
Vit-o-matic, not reproduced; see
[vcg01](fo4_spikes.md#spike-2-vcg01).)

**Next arm, built 2026-10-20:** `PROBE` names the mirror with no vanilla
clip (None), so it plays its own FNV clip, retargeted and written with
the scale fix (`human_clip.UNIT_SCALE`); everything else is unchanged.
This tests FNV's retargeted motion alone. No crash over a few runs clears
the FNV seated clip on this route; a crash puts the motion (or the old
scale channel's fix) in question.

**Played 2026-10-20: crashed on the second run.** The first run played
through; the second crashed at 09:09:43, a second after the player stood
(stage 30 at 09:09:37, stage 35 at :41, `F3NV_PlayerControls.Stand` at
:42). The crash had the same stack as the looks-menu crash of 2026-10-19
14:58: `hkThreadMemory::blockAlloc` reading a corrupt free-list link
(`0x005D002800290091`, packed 16-bit values) while the player's
`Set3D` released a subgraph. That is the player's graph, so Havok's heap
was already corrupt when the player stood up. The clip itself is clean:
95 tracks bound 0 to 94 as in vanilla, no NaNs, unit quaternions, scales
of 1, largest translation 120 units, splines well formed. Its position
masks are all ones vanilla uses (a census of 3,000 vanilla clips: even the
rarest it uses appears in 221 clips). Two things differ from the cleared
arm:
- **Length.** The FNV clip is 3.0 s; the vanilla clip was 10.7 s. In
  every run the player stands 6 to 7 s after stage 30, so the vanilla clip
  was always cut off by the stand-up, and the FNV clip always ended on its
  own first. The cleared arm never tested a clip ending on this route.
- **Track names.** The FNV clip names its 95 annotation tracks after the
  bones; vanilla leaves them blank (0 of 1,500 vanilla clips name them).

**Next arm, built 2026-10-20:** the cleared vanilla clip, re-encoded,
cut to its first 3.0 s (`idles.trimmed`): vanilla motion, blank track
names, the encoder already cleared; only the length changes, so it ends
before the stand-up as the FNV clip did. A crash means a seated clip
ending on its own on this route is the fault, whatever its source; no
crash over a few runs points at the FNV clip's motion or its named tracks,
tested next by blanking the names.

**Played 2026-10-20: no crash, five runs back to back** through the
character creator. A seated clip ending on its own before the stand-up is
cleared.

**Next arm, built 2026-10-20:** the FNV mirror clip again, its annotation
tracks now blank as vanilla's are (`human_clip.TRACK_NAME`, for every
converted clip). Motion, length and events are unchanged from the arm that
crashed. No crash over several runs points at the names; a crash leaves
FNV's retargeted motion itself.

**Played 2026-10-20: no crash.** With blank track names the FNV mirror
clip played through the hand-over, the stand-up and the character
creator. The named annotation tracks were the fault; every converted
clip now writes them blank.

## <a id="standing"></a>Standing idles back on (built 2026-10-21, played: Doc's intro, no crash)

`CONVERT` is gone: every standing idle the build uses converts again, from
lines (speaker and listener idles) and scripts (Idle properties), on the
root graph. A seated idle converts only when a script plays it and it is
in `SEATED_PLAYED` (the mirror hand-over, played safely); every other
seated idle stays out until it is played. `PROBE` is empty.

In the Goodsprings-Primm region: 12 standing idles added (talk head nod
and shake, shrug, arms folded, hands up, angry, NPC giving, Doc's heal and
Pip-Boy hand-over, the opening thugs' hood and pistol whip), plus the
mirror; 35 lines gain speaker or listener idles. Left out: 8 seated, 5 with
no human clip. No FormID moved (41,389 kept, 12 added); FO4Edit clean.

**To play:** a new game through Doc's intro (the Pip-Boy hand-over, his
heal) and the opening scene, then talk around Goodsprings and Primm,
watching for the gestures and for any crash.

## <a id="spike"></a>Spike: Doc's idles in the Goodsprings-Primm build

Built 2026-10-19: the region build converts the idles its scripts and
lines use. Of Doc's, the card points, shrug and "Whoa there" are seated and
left out of lines, and the mirror hand-over plays from the stage-30 script
([seated](#furniture)); his standing idles played 2026-10-21 ([standing](#standing)).
