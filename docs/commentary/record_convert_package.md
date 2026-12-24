# tes5_import/packages/converter.py - AI packages

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/packages/converter.py`, `tes5_import/packages/actor_wiring.py`, `record_convert/dialogue/converter.py`, `record_convert/base/conditions.py`

## 1. Ground truth (verified, not assumed)
<a id="1-ground-truth"></a>

Sources: `references/xEdit/Core/wbDefinitionsTES5.pas` (PACK at line 11182) and a
census of all 5,961 `PACK` records in `references/Skyrim.esm/PACK.txt`.

### 1.6 How a package reaches an actor

Two routes, and vanilla uses both:

- **`PKID` on the actor** — the actor's own standing package list (schedules).
- **`ALPC` on a quest reference alias** — quest packages. Vanilla Skyrim.esm has
  **4,125 `ALPC` entries**. Alias packages outrank the actor's base list while the
  quest is running, which is precisely how Oblivion's "quest package with a
  `GetStage` condition sitting at the top of the NPC's list" behaves.

Our `convert_QUST` ([record_convert/dialogue/converter.py:379](../../record_convert/dialogue/converter.py#L379))
currently emits **no aliases at all**. That is a hard prerequisite for quest
packages.

---

## 3. Design
<a id="3-design"></a>

### 3.5 Conditions

TES4 `Condition[N].Raw` → TES5 `CTDA` via the **existing** translator in
[record_convert/base/conditions.py](../../record_convert/base/conditions.py) — do not
write a second one. Quest packages' `GetStage FGC01Rats == 50` conditions are the
entire activation mechanism, so this must be reused, not approximated.

## <a id="travel-to-furniture"></a>A Travel that ends at furniture sits in it

In Oblivion, Fallout 3 and New Vegas a Travel package whose location is a
specific furniture reference (`PLDT` type 0 on a `FURN` placement) uses that
furniture on arrival. Skyrim's `Travel` only walks there, so the converter
emits `SitTarget` on that reference instead (a quest alias when the package's
quest has one), the same template a Find or UseItemAt aimed at a specific
chair already gets.

Authored evidence: New Vegas's opening quest `VCG01` sends Doc Mitchell to his
chair with `VCG01DocMitchellTravelToExamSpot` (Travel, `PLDT` 0 on
`DocMitchellChairREF`, from stage 80), and nothing else seats him; the couch
and chair triggers (`VCG01DocMitchellCouchTriggerSCRIPT`,
`VCG01DocMitchellChairTriggerSCRIPT`) start the psych test only once
`DocMitchellREF.IsCurrentFurnitureRef DocMitchellChairREF`. Converted as a
Travel, Doc stood by the chair and the scene stalled. The same shape is
common: Travel packages ending at a furniture reference number 154 in
Oblivion (`SE04SheogorthSit`, the `SE*Worship` packages), 131 in Fallout 3
(`MS09MidnightMeetingStayBench*`) and 111 in New Vegas (`NVCCSleep*`).

`SitTarget`'s wait time is 0, as in all 276 vanilla instances: sit until the
package is conditioned out. It was 300, which stood a sitter up after five
minutes. Tests: `tests/test_packages.py`
(`test_travel_to_furniture_sits_in_it`,
`test_sit_target_waits_until_conditioned_out`).

### <a id="seated-chat"></a>A topicless chat held at a chair sits in it (built 2026-09-30, untested in game)

**Code:** `types_falloutnv.pick_dialogue`, `converter.travel_seat`.

FO3's Butch chats with Paul and Wally from his chair: `CG02ButchTalkToWally`
and `CG02ButchTalkToPaul` are Dialogue packages (Conversation, no topic) whose
location is `CG02ButchChairREF`, cycling with `CG02ButchSit` through the
`TSWally`/`TSPaul` variables their OnBegin scripts set. No line names Paul or
Wally as listener, so the source talk said nothing authored. Converted to
Skyrim's `Say` (a Travel to the location, then the topic, here HELLO), each
switch stood him up, walked him to the chair and had him say a generic Skyrim
Hello; the play-test recorder shows a stand and sit every 2 to 15 s through
the party. A topicless NPC-to-NPC Dialogue package whose location is a
furniture reference is now `SitTarget` on it, as a Travel ending at furniture
is ([above](#travel-to-furniture)); its conditions and OnBegin script still
drive the cycle.

### <a id="fallout-object-types"></a>FO3/FNV object types read in their own numbering (built 2026-09-30, untested in game)

**Code:** `types_falloutnv.tes4_object_type`, used by `object_criteria_kind`,
`build_location` (type 5) and `build_target` (type 2).

A package's object-type target or location is an enum that differs between
the games (xEdit `wbObjectTypeEnum`): FO3/FNV drop TES4's Apparatus (2) and
Soul Gems (17), reorder the weapon kinds, and add Actors: Any (29). The
converter read FO3/FNV values with TES4's table, so FO3 Furniture (11) was
TES4 Flora and FO3 Food (18) TES4 Keys. CG03's classroom packages ("find any
furniture within 350 of the class marker") became Sandbox with eating,
conversation and wandering on: in the 2026-09-30 play-test students ate at
their desks, and at the G.O.A.T. they stood up and wandered off, some stuck
pathing. Each FO3/FNV value is now translated to the TES4 value of the same
kind first, so those packages sit in a chair (Skyrim's Sit template with a
furniture criteria).

### <a id="greet-at-place"></a>A force greet waits at its package's place (built 2026-10-01, untested in game)

**Code:** `types_falloutnv._greet_at_place`, `trigger_location`;
`fo3fnv_export/record_types/package_falloutnv.py` `_trigger_location_lines`.

A FO3/FNV Dialogue package to the player can carry two locations: `PLDT`,
where the actor waits, and `PLD2`, the area the player must enter before the
actor greets (GECK: Wait Location and Trigger Location). CG03's
`CG03MrBrotchDialoguePlayer` waits at `CG03MrBrotchMarker` and triggers
within 250 of it. Butch's force greet waits at his alias and triggers within
900 of a marker. With only the template's defaults Brotch went looking for
the player and was found outside Dad's office (2026-10-01 play-test).

The export now writes `PLD2.Type/Location/Radius` (384 FO3, 210 FNV
packages). The converted ForceGreet takes `PLDT` as its NPC wait location
(template slot 1) and `PLD2` as its target trigger location (slot 2).
Vanilla's C03Skjor and MG03Faralda fill the slots in that order. A first
build had them swapped, so the player had to stand on the wait marker and
neither Butch nor Brotch ever greeted. A package without `PLD2` sets no
trigger, and the actor walks to the player as FO3's does.

### <a id="say-to-reach"></a>A SayTo the player waits for its trigger location (built 2026-10-01, untested in game)

**Code:** `types_falloutnv.say_to_reach`, added by `converter._guards`.

A FO3/FNV SayTo aimed at the player speaks once the player enters its
trigger location (`PLD2`), then walks within `PTDT.Count` to say it.
Skyrim's `Say` has no trigger and speaks as soon as it runs. CG04's
`CG04Security02Ambush` (Officer Kendall) said "There she is! Hold it right
there!" two seconds into the escape, through the walls. That line sets CG04
12, which enabled the radroaches outside the door and ended Amata's wake-up
package early.

The package now carries the trigger as a condition:

- `PLD2` type 0 (a reference): `GetDistance(<reference>) <= radius`, run on
  the player. Kendall's is `0002D4C4` within 500.
- `PLD2` types 2 and 3: `GetDistance(player) <= radius`, run on the actor.
- otherwise, no condition.

The Say location is the player, within `PTDT.Count`, so the actor walks
over before speaking. A first build gated on 1000 units plus line of sight.
The line of sight test failed at Kendall's post, so his package was skipped
and he fell through to the next one.

### <a id="detected-target"></a>An empty GetDetected target is the player (built 2026-10-01, untested in game)

**Code:** `types_falloutnv.detected_target`, used by `converter._source_conditions`.

FO3/FNV packages ask `GetDetected` (function 45) with an empty reference to
mean "has detected the player". Gomez's force greet in Vault 101 is one.
Converted as written, the condition asked about no reference and never
passed, so he never greeted. An empty `GetDetected` parameter now becomes
the player (`00000014`), in 5 FO3 and 3 FNV packages.

### <a id="run-on-target"></a>A Run On Target condition runs on the package's target (built 2026-10-01, untested in game)

**Code:** `packages/converter.py` `_condition_target`, `_source_conditions`.

FO3/FNV packages ask Run On Target conditions of their own target: Lucas
Simms' `MS11LucasForceGreet` asks `GetInWorldspace` of the player it greets,
Gomez's force greet asks `IsInCombat` of the player. Skyrim.esm has none: of
its 4,699 package CTDAs, 4,273 run on the subject, 238 on a reference and
none on Target, so a Target condition on a package found nothing and failed,
and the force greet never ran (Lucas walked up, said his hello and went on to
patrol; 2026-10-01 play-test). A package whose target is one reference (PTDT
type 0, or the player as Object ID + the player's base) now runs those
conditions on that reference (Run On Reference), as `convert_ctda` already
does for a say topic's listener; identity tests (`GetIsID`) on it drop. A
package with no single target keeps them as before. 56 FO3 and 13 FNV
packages carry one.

## <a id="fallout-package-types"></a>FO3/FNV package types 12-16

**Code:** `tes5_import/packages/types_falloutnv.py`, `record_types/world.py`
`linked_ref_subrecord`, `fo3fnv_export/record_types/package_falloutnv.py`.

FO3/FNV numbers its package types as Oblivion does up to 10, then adds
Sandbox 12, Patrol 13, Guard 14, Dialogue 15 and Use Weapon 16. `_choose`
knew only Oblivion's, so every other type sandboxed at its location: in
FalloutNV.esm, Sandbox 753 (right), Patrol 505, Dialogue 332, Guard 175 and
Use Weapon 82. Each now picks the vanilla template doing the same thing,
with inputs taken from real Skyrim.esm instances:

| FO3/FNV | Skyrim template | Inputs |
|---|---|---|
| Patrol | `Patrol` (00017723) | start: the PLDT's near-reference marker, else the actor's linked ref (PTDA type 3) with Start At Nearest; `PKPT` Repeatable; PLDT radius |
| Guard | `GuardPost` (0001C9FF) | wait at the package location; restricted area the same location, radius 500 when unset |
| Dialogue, to the player | `ForceGreet` | the `PKDD` topic; GREETING/HELLO leave the 0 placeholder so `patch_forcegreet_topics` opens the quest's own greeting; `PTDT.Count` as the forcegreet distance |
| Dialogue, SayTo or to an NPC | `Say` (0001CCB6) | the `PKDD` topic (HELLO when none), the target, the location when authored |
| Use Weapon | `UseWeapon` (0001C338) | the second target (`PTD2`) to shoot and trigger on, the weapon (`PTDT` Object ID), `PKW3` Always Hit / Do No Damage / Crouch / Hold Fire, bursts (Number of Bursts ends the package after N), volley pauses and shots |

A Dialogue package's topic counts as script-driven (`dialogue_source` reads it
as `SayTo <target> <topic>`), so the NPC-to-NPC drop keeps it and its
target conditions retarget onto that target. A player conversation is also a
force greet for `convert_PACK`'s speed and interrupt rules (`_is_force_greet`,
which also covers Oblivion's idiom: an Ambush or Find aimed at the player is
a scripted approach, not a hostile ambush).

Two shared pieces had to widen for these. PLDT location types 6 (near linked
reference) and 7 (at package location) are the same numbers in Skyrim, and
`build_location` used to null them. And a patrol walks the markers' linked
refs, which were never written: `linked_ref_subrecord` now writes the authored
`XLKR` on REFR and ACHR (the export gained it for ACHR/ACRE: 1,164 and 242),
winning over Oblivion's enable-parent mirror.

Not yet carried: a patrol marker's idle time (`XPRD`), idle and embedded
script, `PTDT` Object Type values (FO3/FNV's object-type enum is not TES4's),
and a Dialogue package's `PKDD` flags.

## <a id="patrol-points"></a>FO3/FNV patrol points

**Code:** `record_convert/packages/patrol_falloutnv.py`,
`script_convert/patrol_scripts.py`, `record_types/world.py` (`convert_REFR`).

A FO3/FNV patrol point is a REFR on a Patrol package's linked chain, carrying
an idle time, an idle, an embedded script and a topic
([export](fo3fnv_export_records.md#patrol-points)): FalloutNV.esm has 1,347,
106 with a script, 14 with a topic, none with an idle. The actor that reaches
one waits, runs the script on itself (`moveto`, `Say`, `AddItem`, quest
variables) and says the topic. The REPCON HQ tour, Pete's murals and General
Oliver's emergency are built this way.

Skyrim's REFR keeps most of it natively. 3,179 vanilla patrol markers (the
same `XMarkerHeading` base) carry `XPRD` idle time, the empty `XPPA` Patrol
Script Marker, `INAM` idle (0 on all of them) and a `PDTO` topic (one vanilla
marker sets it). A patrol point is written that way: its idle time, `XPPA`,
idle 0 (a FO3/FNV IDLE names no Skyrim animation) and the topic as a Topic
Ref `PDTO`. Patrol topics and scripts feed the say-topic scans, so a topic
only a marker says is kept.

The script runs from the arrival topic. Skyrim's patrol data names "a dialogue
topic to say when they arrive" (CK wiki, Reference > Patrol Data), and a line
that is said runs its INFO's fragment with `akSpeakerRef` as the speaker.
FO3/FNV ran the script on that same actor. So a marker with a script gets a
silent topic of its own (`TES4PatrolTopic_<FormID>`, a CUST topic under the
start-game quest `TES4PatrolTopics`) and names it in `PDTO`. The topic's one
INFO is a blank line (no text, no voice), and its VMAD runs
`<NS>_PM__<FormID> extends TopicInfo`:

- the converted body runs in the End fragment, so a `Say` inside it is not
  lost while the silent line is still playing;
- a marker that also had its own topic says it afterwards (`Say <topic>`
  appended to the source). Two FalloutNV.esm markers have both.

The engine decides when the actor has arrived, so no radius is involved, and
any patroller reaching the marker runs the script without a package-route
map. FalloutNV.esm has 101 scripted markers; Fallout3.esm has none.

Only patrollers say patrol topics. The GECK names patrol data as a Patrol
package's ("Data on patrol points"; Idle Markers: "used in Patrol Packages,
Sandbox Packages, and UseItemAt Packages"). So the 13 markers that only Travel
packages reach, and the 2 that only Guard packages reach, no longer run their
script. VMS21's Joana, the Legion snipers and the Strip securitrons were
assumed to need it, but nothing authoritative says FO3/FNV ran it for them;
check them in play.

Superseded: a `<NS>_PM__<FormID> extends ObjectReference` watch. It polled
every 0.5 s while its cell was attached, and took the closest actor within
128 units running one of the marker's routed packages, re-arming past 256
units. Those radii were invented, not FO3's.

## Run-once quest packages end when they complete (built 2026-09-30, untested in game)
<a id="run-once-quest-packages"></a>

**Code:** `packages/run_once.py`, `packages/run_once_plan.py`,
`static_scripts/TES4_StagePackageAlias.psc` (`OnPackageEnd`)

Once Per Day made a source actor leave an unscheduled package as soon as it
completed, so the next valid package on its list ran. FO3's CG02 depends on it:
at stage 35 Dad's `CG02DadToIntercom` (Travel to `CG02OverseerSpeechMarker`,
radius 50) comes before `CG02DadTalkToJonasOnIntercom` (Dialogue to the
intercom), both `GetStage CG02 >= 35`. `convert_flags` drops Once Per Day from
quest packages, since Skyrim's daily latch can already be spent on a
persistent actor (CharacterGen's Renault). So Dad reached the marker by the
booths and held there, and the intercom talk never ran. Skyrim has no
condition for "this package completed".

Each unscheduled (`PSDT.Time == -1`) quest-owned package with source Once Per
Day, other than a force greet or a package whose OnChange stage already ends it
([run-once fold](script_convert.md#run-once-package-change)), gets a hidden
faction `TES4RunOnce_<package>` and the condition `GetInFaction(<it>) == 0`.
The package's alias script lists its packages and factions
(`RunOncePackages` / `RunOnceFactions`); on `OnPackageEnd` (the CK wiki: "when
the actor finishes a package") it adds the actor to that package's faction
and re-checks, so the next package takes over. Scheduled packages (Bruma's
daily worship) keep the old behavior.

A FO3/FNV Patrol whose `PKPT` is not Repeatable walks its route once and gives
way; Skyrim's Patrol template reads `repeatable = false` but re-runs a package
that is still valid after it completes, so FO3's `CG04PatrolHannon`
(`CG04Security01StartPatrol`, stages CG04 33 to 200) walked his route over and
over instead of stopping at the vault door. Such a patrol is marked run-once
the same way.

## <a id="locked-door-gates"></a>FO3/FNV packages wait behind a locked door (2026-09-30, untested in game)

**Code:** `tes5_import/packages/door_gates_falloutnv.py` (`plan_door_gates`,
`door_gate`), planned before PACK converts.

Fallout's AI stops at a locked door it holds no key for, and quests use that to
hold actors back. CG04 stage 145 unlocks `Vault101ExitDoor` "so guards can come
in". Skyrim's AI walks up to such a door, sticks, and its failsafe warp moves it
past. The engine registers a movement handler named "FailSafe Warp" (string at
SkyrimSE 1.6.1170 `0x18b4120`). In the 2026-09-30 play-test, guards 07 and 08
started `CG04GuardsToEntrance` at stage 140 and completed it 17–18 s later, on
the far side of the locked door, without activating any door.

So a package waits on `GetLocked == 0` (function 5, run on the door
reference) for each door it would have to cross when all of the following
hold:
- its destination is a placed reference (PLDT type 0);
- every actor holding it (an ACHR whose base lists it) is placed in the
  destination's cell;
- every navmesh route from each such actor to the destination crosses a
  locked door that actor can't open (no key in its inventory, and it doesn't
  own the door, itself or by faction).

While the door is locked, the actor runs its next package; once a script
unlocks the door, it goes.

**Finding a door's triangles.** Neither game's data marks the triangles under
an in-cell door:
- A load door has an NVDP door link. In FO3, all 1,113 linked doors are
  teleport doors, and none of its 184 locked in-cell doors is linked.
- The triangle flag Door (`0x400`, 1,108 triangles in FO3) belongs to those
  linked doors.
- Skyrim's own door triangles name only teleport doors (1,703 of 1,703;
  `tools/navmesh/check.py`). So Skyrim's planner cannot see an in-cell
  door either.

FO3's AI simply stops at the closed door at runtime, and Skyrim's failsafe
warp, which has no game setting, does not.

So a door's triangles are read from its authored bounds. The base's OBND is
placed by the reference's full rotation, with the same `rot_matrix` the
navmesh builder uses for collision. A triangle is under the door when it
overlaps that box seen from above: an exact separating-axis test, so
touching counts. Of those triangles, the one nearest the door's bottom and
not above its top seeds the floor the door stands on. The floor then grows
only through neighbours that are also under the door, so a storey above or
below never joins. There is no tolerance anywhere.

This replaced a footprint widened by an invented 32 units and mirrored to dodge
the rotation's sign. That one gated Moriarty's sleep package behind his
rent-room door, though his route to the bed runs along the hallway beside it
(it took triangle 79 under a footprint that reached 32 units past the door),
and it missed CG04's guards leaving by the exit door.

The routes are breadth-first over the cell's NAVMs, joined by their edge links.
An actor's start is its placed position; the triangle used is the one whose
centroid is nearest the point.

Gated packages, FO3 (20 since the exact bounds; FNV 10):
- CG04's three guard packages (`CG04GuardsToEntrance`, `CG04PatrolEntrance`,
  `CG04GuardEntrance`) and Tom Holden's death run;
- CG02's five target-range packages for Dad and Jonas. The door is unlocked by
  a CG02 stage (`CG02TargetRangeDoorNEW.unlock`), as Fallout ordered it;
- MQ08's guards and Sid;
- MS09's Robert;
- CG04's guards leaving by the exit door, and CG02's guards waiting for the
  Overseer;
- Brotch in his MS16 cell.

Not judged:
- packages whose holders start in another cell;
- alias and template holders;
- destinations that are not a placed reference.
