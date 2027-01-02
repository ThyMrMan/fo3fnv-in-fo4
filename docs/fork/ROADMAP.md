# Roadmap and status

What works in **fo3fnv-in-fo4** today, what is built but not yet played, and
what is next. Dates, counts and history are in the
[development log](dev_log.md#roadmap-2026-11-23) and the doc each row links.

## <a id="fo4-state"></a><a id="alpha"></a>Where it stands

**Release:** [f3nv-0.29](https://github.com/ThyMrMan/fo3fnv-in-fo4/releases/tag/f3nv-0.29),
an alpha (prerelease, 2026-12-23). It adds built-in FOSE / xNVSE / JIP LN
script extender support for converted mods, unified load-order distant land
and object LOD (`F3NV - LOD` with Vanilla/High/Ultra presets), our own
recipe crafting menu, own-rig creature dismemberment, radio range fade,
light-based stealth, and a broad set of Fallout 3 and New Vegas rule and
stability fixes verified in automated test runs. A fresh download converts
either game, faces and LOD included; a new release unzips beside the old one
and reuses its work folder ([work folder](fo4_gui.md#work-folder)). What
each release changed is in the [changelog](../../CHANGELOG.md).

**In progress on separate branches** (not in 0.29): New Vegas's companion
wheel ([#213](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/213))
and renaming the remaining Skyrim/Oblivion folder and file names
([#100](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/100)).

- **New Vegas** is playable from Doc Mitchell's house onward, with its four
  story DLC, five add-on packs and about 20 mods. Nearly every system is
  built. Our automated runs play its story as far as the Tops; the rest of the
  story and the DLC have not been played.
- **Fallout 3** is experimental: nobody has played it by hand past Vault 101.
  Our automated runs go through the opening, most of the main quest, 26 side
  quests and quests in all five DLC. They jump between quest stages, and many
  of their checks still fail, some through the tests' own faults
  ([latest results](fo4_test_round_plan.md#round-4-results)).
- **The app** converts either game, its DLC and mods, and queues several
  conversions. It runs no Creation Kit tool, but still needs the CK's script
  sources ([CK replacements](fo4_ck_replacements.md)).

**1.0** is both games played through once by hand, start to finish
([#211](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/211) New Vegas,
[#104](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/104) Fallout 3, and
what blocks them in the
[`1.0` milestone](https://github.com/ThyMrMan/fo3fnv-in-fo4/milestone/1)).
A public release comes first, when the automated runs end
([the way to 1.0](../plans/fo4_release_1_0.md)).

Most of what is left is play-testing by hand and fixing what it finds. Each
open piece of work is a [GitHub issue](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues)
([how](issue_tracking.md)); the numbers in the tables below link to them.

| State | Means |
|---|---|
| Works | Played and working |
| Passes in test runs | Our automated runs checked it in game; nobody has played it by hand |
| Built, not played | In the build; nobody has tried it in game yet |
| Partial | Some of it works, some is missing or unchecked |
| Not built | Not converted yet |

## <a id="fo4"></a>Status by area

### The world

| Feature | State | What's left | Doc |
|---|---|---|---|
| Landscape | Works | A few soft land seams; no longer needs the Black Landscape Fix mod ([played without it](fo4_spikes.md#empty-land-layers)) | [exterior](fo4_spikes.md#spike-4-exterior) |
| Distant terrain | Works | Unified load-order bake (`F3NV - LOD`, Vanilla/High/Ultra presets) builds terrain from `LAND` and passed in game on both games, their DLC and a mod's own worlds | [terrain LOD](fo4_pipeline.md#terrain-lod) |
| Distant objects | Partial | Baked into `F3NV - LOD`, passed in game; New Vegas trees with a looping sound had no distant version, now seen in game [#250](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/250); aspens, junipers and city trees stood as white cards, fixed in code, not built [#257](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/257); [new tree cards](fo4_terrain_lod_plan.md#tree-cards) drawn from the full trees, in code, not baked [#281](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/281) | [object LOD](fo4_pipeline.md#object-lod-masters) |
| Pip-Boy world map | Partial | Marker positions fixed, not played | [world map](fo4_pipeline.md#world-map) |
| Worldspaces and exteriors | Partial | Traps, smoke and burning-car damage not played | [whole map](fo4_pipeline.md#whole-map) |
| Interiors | Works | | [interiors](fo4_pipeline.md#interiors) |
| Room culling | Partial | 29 interiors draw everything at once | [rooms](fo4_pipeline.md#rooms) |
| Water | Partial | Shallow-water rads and resistance pass in test runs; each lake's own water, with its own colors and fog, built, not played | [water](fo4_pipeline.md#cell-water), [colors and fog](fo4_pipeline.md#water-look) |
| Navmesh | Partial | Cover data built, not played; NPCs sometimes catch on steps; walks get stuck in Vault 101 [#77](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/77) | [navmesh](fo4_pipeline.md#exterior-navmesh) |
| Weathers | Partial | Clouds are Fallout 4's, recolored; not seen in game: the amber tint, FNV's weather classes, rain [#62](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/62) and the Moon [#63](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/63) ([weather data](fo4_pipeline.md#weather-data)). Ambient light by direction built, not played [#279](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/279) ([ambient](fo4_look.md#directional-ambient)) | [weathers](fo4_pipeline.md#weathers) |
| Grass | Built, not played | | [grass](fo4_look.md#grass) |
| Lights, neon and glow | Built, not played | The saloon window is too yellow | [neon](fo4_look.md#route-neon) |
| Reflections (metal, chrome, shiny paint) | Partial | Played on both games, all 18 subjects fine; a plasma or laser gun, a mainframe and Tenpenny Tower's windows not seen yet [#235](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/235) | [reflections](fo4_pipeline.md#reflections) |
| Distant lights at night | Partial | The Lucky 38, the Tops, the Ultra-Luxe and the Freeside sign light up from afar, built, not played; six of the Strip's own signs and lights shown again ([#292](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/292)), built, but they [hang the game](fo4_pipeline.md#far-shadows) on the Strip ([#379](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/379): fixed, not built); Hoover Dam, Megaton and Rivet City [need a decision](fo4_distant_glow_plan.md) [#280](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/280) | [distant lights](fo4_pipeline.md#distant-lights) |
| Terrain shadows | Built, not played | An option of the LOD bake, off by default, writes the height maps Community Shaders needs for hills to cast shadows [#281](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/281) | [shadow maps](fo4_terrain_lod_plan.md#shadow-maps) |
| Projector slides and shading overlays | Built, not played | | [slides](fo4_pipeline.md#slide-strips) |
| Color tone | Built, not played | | [FO4 route](fo4_look.md#fo4-route) |
| Modern lighting and Classic Look | Built, not played | | [lights](fo4_look.md#route-lights) |
| Lights at lamps left dark | In code, not played | An optional plugin, made by a command; few fixtures need it (188 in FalloutNV, 196 in Fallout3) [#316](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/316) | [fixture lights](fo4_look.md#fixture-lights) |
| Precombines and previs | Not built | Precombines researched; previs needs the Creation Kit | [research](research/fo4_precombines_previs.md#own-precombines) |
| Frame rate | Partial | Freeside, the Strip and Novac not measured | [measured](fo4_pipeline.md#region-measured) |
| Intro movie | Works | | [play test](bink_movies.md#play-test) |

### NPCs

| Feature | State | What's left | Doc |
|---|---|---|---|
| Faces | Works | | [sculpt](fo4_spikes.md#spike-2-sculpt) |
| Hair and eyes | Works | Long-hair stretch fix not checked | [hair](fo4_spikes.md#hair-styles) |
| Our own FaceGen | Built, not played | FNV's own hair and beards on everyone (#350); an NPC it fails on has no FaceGen (no Creation Kit fallback since 2026-11-24) | [own stage](fo4_facegen_plan.md#own-stage) |
| DLC and mod faces | Built, not played | | [DLC and mods](fo4_facegen_plan.md#addon-faces) |
| Hair and beard textures with finer strands | Built, not played | Drawn four times larger along the painted strands, no stronger than Fallout 4's (#1102) | [finer strands](fo4_hair_shading.md#strands) |
| Outfits | Partial | Full helmets and ground models from FNV's meshes built, not played; 11 armors with no worn mesh keep Fallout 4's ground model; wrist seam; loose cloth; collars off the neck's weights | [clothing](fo4_build_next.md#human-clothing), [rework plan](fo4_outfit_rework_plan.md#steps) |
| Headgear | Works | | [headgear](fo4_spikes.md#spike-4-headgear) |
| Race looks (raider grime, tribal paint, burns) | Partial | FNV's raiders work; the other look races not played | [plan](fo4_look_races_plan.md#body) |
| Body choice (CBBE, BodySlide) | Partial | Women's outfits fit vanilla or CBBE, not played; BodySlide presets and male bodies are not built | [body plan](fo4_bodies_cbbe.md) |
| Super mutants and nightkin | Partial | Fallout 4's mutant body under New Vegas's armor | [super mutants](fo4_build_next.md#super-mutants) |
| Ghouls and glowing ones | Works | | [ghouls](fo4_creature_audit.md#ghouls) |
| Ghost People and holograms | Built, not played | | [Dead Money](fo4_spikes.md#dead-money-humans) |
| Daily routines | Partial | Most of the 17 routines missing in New Vegas built 2026-11-29, not played or recounted ([closing plan](fo4_plan_closing_drift.md#g2)); people whose routine has no valid place now fall back [#57](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/57), trips into add-on cells [#45](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/45): neither played; fighters drop theirs in combat | [packages](fo4_pipeline.md#packages) |
| Scripted routines | Partial | Patrol-point actions not played | [patrol points](fo4_pipeline.md#patrol-points) |
| Standing idles | Works | | [standing](fo4_idles.md#standing) |
| Ambient idles | Built, not played | Weapon-out idles not built | [trees](fo4_idles.md#trees) |
| Seated idles | Partial | Not watched in game | [furniture](fo4_idles.md#furniture) |
| Furniture poses (stools, bar and wall leans, floor sits, captives, special idles) | Built, not played | New Vegas's own clips since 2026-11-30; some kneeling seats measure wrong in the viewer and about 55 exit idles are left out | [furniture](fo4_pipeline.md#creature-furniture), [viewer](fo4_furniture_viewer.md#first-run) |
| Idle props and markers | Built, not played | 7 creature markers (protectrons, Mr. Gutsy) wait for those creatures' own rigs | [markers](fo4_pipeline.md#audit-fixes) |
| Animated objects | Built, not played | Animations the engine starts read as stopped; ones another script starts are seen since 2026-11-30 | [plan](fo4_plan_script_functions.md#phases) |

### Creatures

| Feature | State | What's left | Doc |
|---|---|---|---|
| Own-rig creatures (geckos, nightstalkers, mantises, cazadors) | Works | | [own rig](fo4_own_rig.md#mantis) |
| Own-rig creatures, the rest | Built, not played | | [remaining](fo4_own_rig.md#remaining) |
| Liberty Prime | Built, not played | Fallout 3's clips on Fallout 4's Prime (its markers and scripted idles); no camera shakes | [idles](fo4_pipeline.md#creature-idles) |
| Own-rig reactions | Partial | Dismemberment and explosions pass in test runs; crippled reactions, backward walks and staggers (9 of 13 rigs) built, not played | [hit reactions](fo4_own_rig.md#hit-reactions) |
| Stand-in creatures (deathclaws, dogs, robots...) | Partial | Fallout 4-only moves switched off and the stand-in's own combat style, not played | [race abilities](fo4_creature_audit.md#race-abilities) |
| Spawns | Built, not played | | [void](fo4_creature_audit.md#void) |
| Corpse poses | Partial | Robots (no ragdoll in FO4's robot skeleton) and corpses whose bones don't map ragdoll | [poses](fo4_spikes.md#creature-poses) |
| Talking machines (Mr. House, Yes Man, Festus) | Partial | [Idles](fo4_creature_audit.md#talking-machine-idles) built, not played; Yes Man and Festus not played | [machines](fo4_creature_audit.md#talking-machines) |
| Securitrons | Partial | Face screen not played | [screens](fo4_build_next.md#screens) |
| Think Tanks | Built, not played | | [think tank](fo4_own_rig.md#think-tank) |
| Creatures with no rule (FO3 DLC, mods) | Built, not played | Chimera, spider mine and swamp folk get rigs derived from their files; Bonecrusher shares the super mutant's; derived gun rigs unchecked | [routes](fo4_auto_rig_plan.md#order) |

### Dialogue

| Feature | State | What's left | Doc |
|---|---|---|---|
| Conversation menu | Works | Cleanroom UI's dialogue menu; Extended Dialogue Interface must be off; some talks open with no choices [#75](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/75) | [menu](../plans/dialogue_menu_mod.md) |
| Dialogue lines | Partial | 92 lines left out by a condition (61 a GetIsID of an actor never placed) | [census](fo4_dialogue_gaps.md#census-2026-11-23) |
| Shared-answer choices | Partial | 13 choices without a line, 9 for actors never placed | [census](fo4_dialogue_gaps.md#census-2026-11-23) |
| Say Once, skill checks, voices | Works | A lost Speech challenge's penalty not checked [#32](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/32); its return to the topic list passes in test runs | [voice types](fo4_pipeline.md#voice-types) |
| Topics and scenes of quests not running | Passes in test runs | Lost from the second save load in a session until 2026-12-14; now looked up when used [#141](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/141) | [round 4](fo4_test_round_plan.md#topics-second-load) |
| Silent player, lip sync, greetings | Built, not played | | [lips](research/lip_format.md#built) |
| Force greets | Partial | Only Ringo and the Primm trooper tested | [greet trigger](fo4_pipeline.md#greet-trigger) |
| The world pauses while you choose | Built, not played | | [built](fo4_talk_in_combat_plan.md#built) |
| Barks and companion barks | Partial | People bark and chat too often [#71](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/71); doctor's bag, weapon ineffective, knocked back and crippled built 2026-11-30, not heard; FNV's engine never says the poisoned, on fire and frenzy ones; weapon broke and regenerating left out | [barks](fo4_pipeline.md#barks) |
| Ambient chats, talking activators | Built, not played | | [chats](fo4_pipeline.md#actor-dialogue) |
| Scenes | Partial | Looping and branching scenes untested | [scenes](fo4_pipeline.md#scene-loops) |

### Quests and scripts

| Feature | State | What's left | Doc |
|---|---|---|---|
| New game | Works | Two timing fixes at Doc Mitchell's not played. DLC and mods wait for the opening to end (0.23): passed on the test laptop, not played by hand ([hold](fo4_pipeline.md#opening-hold)) | [seated](fo4_pipeline.md#furniture-seated) |
| Quests | Partial | Played by hand from Goodsprings to Primm only; the test runs reach the Tops in New Vegas, and most of Fallout 3's main quest. Failing a quest not seen in game [#49](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/49); Point Lookout's tribals' calls through an unset `mySelf` skipped, as in FO3, not played [#144](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/144) | [preflight](fo4_preflight.md#results-2026-11-07) |
| Script converter | Partial | 510 calls do nothing; most have no Fallout 4 counterpart ([decision table](fo4_plan_script_functions.md#decision-table)) | [scripts](fo4_spikes.md#spike-3-gate) |
| Unconverted functions | Partial | Package timers, music cues, container resets and aimed UseWeapon shots built, not played; `EnterTrigger` on a variable needs research | [decision table](fo4_plan_script_functions.md#decision-table) |
| Condition reads, triggers, region tests | Built, not played | | [reads](script_markers.md#native-read-follow-ups) |
| Companions | Partial | Kill XP sharing, sneaking visibility, Aggressive setting and `SetPlayerTeammate` favors-off pass in test runs; companion wheel in progress [#213](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/213); hiring and gear return untested | [drift](fo4_drift.md#candidates) |
| Terminals, message boxes | Works | | [terminals](fo4_pipeline.md#terminals) |
| Locks and hacking | Passes in test runs | FO3/FNV pin/pickpocket/hacking formulas pass in test runs; not played by hand | [locks](fo4_pipeline.md#lock-script) |

### Radio

| Feature | State | What's left | Doc |
|---|---|---|---|
| Radio New Vegas, Mojave Music Radio, placed radios | Works | | [radio](fo4_radio.md#steps-model) |
| Black Mountain, lounges, scripted broadcasts | Built, not played | Black Mountain's event lines | [start radio](fo4_radio.md#start-radio-conversation) |

### The character

| Feature | State | What's left | Doc |
|---|---|---|---|
| S.P.E.C.I.A.L., skills, sex change | Works | | [vcg01](fo4_spikes.md#spike-2-vcg01) |
| Tag skills | Built, not played | | [special](fo4_opening_progression_plan.md#special-built) |
| Level-ups (our own menu, options in MCM) | Passes in test runs | Opening, cap and XP pass; the menu itself not used by hand; a crash as it opened is fixed, not proved [#81](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/81) | [our menu](fo4_level_up_plan.md#menu) |
| Perks | Partial | Educated, Contract Killer and Lawbringer pass in test runs; some still do nothing [#40](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/40); attack speed, Run 'n Gun, Long Haul, Miss Fortune and the unarmed special moves built, not played; equip speed and aiming speed left ([closing plan](fo4_plan_closing_drift.md#g9)) | [census](fo4_perks.md#census) |
| Traits | Partial | Effects not played | [drift](fo4_drift.md#recorded) |
| Companion perks, skill books, Intense Training | Partial | Skill books (points, message, count and refusal in combat) pass in test runs; the rest not played | [books](fo4_pipeline.md#skill-books) |
| Skill magazines | Works | | [consumables](fo4_pipeline.md#consumable-effects) |
| Karma | Partial | Theft karma passes in test runs; picking a dropped item back up in an owned cell [#9](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/9) | [standings](fo4_pipeline.md#standings) |
| Disposition and crime counts | Partial | Assault, murder and forgiveness after three days pass in test runs; minor crimes and far-off allies not checked [#7](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/7) | [disposition](fo4_pipeline.md#disposition), [crimes](fo4_pipeline.md#crime-counts) |
| Reputation | Built, not played | The title-change box has all 16 descriptions since 2026-11-30 | [reputation](fo4_pipeline.md#reputation-messages) |
| Challenges | Partial | 103 of 105 counted; kill lists pass in test runs; some still do not count, such as collecting and crafting ones [#60](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/60); disintegrations and dismembered limbs left out | [left out](fo4_pipeline.md#challenges-left-out) |
| Hardcore mode | Built, not played | MCM switch, ending notice and essential companions built 2026-11-30; sleep [#37](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/37) and the rest [#59](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/59) not checked | [Hardcore](fo4_hardcore.md#built) |
| Chem addiction | Passes in test runs | Addiction and radiation sickness pass in both games; withdrawal effects are Fallout 4's | [addiction](fo4_pipeline.md#chem-addiction) |
| Fatigue, disguises | Built, not played | | [disguises](fo4_pipeline.md#disguises) |
| Pip-Boy SKILLS, REPUTATION, KARMA, CHALLENGES | Works | | [tabs](fo4_pipboy_tabs.md#how) |

### Combat

The original games' combat rules (how often and how well people shoot, limb
damage, V.A.T.S. chances, stagger, explosion falloff) are built. No stagger,
rounds per shot and limb healing pass in test runs; the rest wait for a check
([combat issues](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues?q=is%3Aissue+is%3Aopen+label%3Aarea%3Acombat)).

| Feature | State | What's left | Doc |
|---|---|---|---|
| Guns | Partial | New Vegas's third-person clips built, not played; holds corrected for every gun 2026-11-30 | [guns](fo4_gun_animation.md#order), [viewer](fo4_gun_hold_viewer.md#first-run) |
| Ammo types, scopes, jams, criticals, sneak attacks | Works | | [ammo](fo4_pipeline.md#ammo-switch) |
| Weapon mods | Partial | Not played; 9 do nothing [#46](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/46) | [mods](fo4_pipeline.md#weapon-mods) |
| Condition and repair | Works | Vendor repair not played | [condition](fo4_condition.md#built) |
| Damage Threshold | Built, not played | Stonewall and Hit the Deck built 2026-11-30; needs the new F3NV.dll | [DT](fo4_pipeline.md#damage-threshold) |
| Weapon poisons | Built, not played | | [poisons](fo4_pipeline.md#weapon-poisons) |
| V.A.T.S. and combat feel | Works | V.A.T.S. slows time instead of pausing; FNV's spread and sway as FO4's cone, and scoped sway, built 2026-11-30, not played ([aim and sway](fo4_plan_aim_sway.md#built)) | [feel](fo4_combat_feel.md#built) |
| Thrown weapons and explosives | Works | | [thrown](fo4_thrown_weapons.md#built) |
| Melee and unarmed | Built, not played | `1hm`, `2hm` and `h2h` (plus bare hands and gauntlet/power-fist variants) converted in both views (`havok/melee_clips.py`, [#109](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/109); [D1 plan](fo4_d1_kendall_plan.md#order)); holds verified in the viewer (`WeapThermicLance` 12 → 2 flagged, 1HM and fists 0 flagged); all four FNV unarmed special moves (Legion Assault, Ranger Takedown, Khan Trick 65/66, Scribe Counter) wired in both views via `F3NV.dll` (`unarmed_moves.cpp`; needs the new F3NV.dll) | [melee](fo4_spikes.md#spike-4-melee), [clips](fo4_combat_feel.md#attack-clips) |
| Projectiles, combat styles | Built, not played | Bullet and flamer looks and muzzle flashes are Fallout 4's | [projectiles](fo4_pipeline.md#projectile-looks) |
| Weapons with no rule (DLC, mods) | Built, not played | Only creatures' modelless attack gear is left out; checks are muzzle and rifle aim view only; automatic fire rate is the template's | [routes](fo4_weapon_routes_plan.md#order) |
| No combat sprinting | Works | | [sprint](fo4_pipeline.md#combat-sprint) |
| Allies join a scripted fight | Built, not played | | [allies](fo4_pipeline.md#allies-join) |

### Items

| Feature | State | What's left | Doc |
|---|---|---|---|
| Consumables | Partial | Script-driven effects not played | [consumables](fo4_pipeline.md#consumable-effects) |
| Crafting | Passes in test runs | Our own recipe menu: listing, cooking and closing pass; condition rows and quantity not played | [plan](fo4_crafting_plan.md#built) |
| Healing items | Passes in test runs | Stimpaks by Medicine and food by Survival | [consumables](fo4_pipeline.md#consumable-effects) |
| Vendors and prices | Partial | Barter prices and what vendors buy pass in test runs; restock days and repair caps [#53](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/53), chips and Caravan money wrongly priced by the Barter skill [#22](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/22) | [drift](fo4_drift.md#recorded) |
| Caps | Works | | [items](fo4_casino_plan.md#items-built) |
| Other money and cards | Built, not played | | [items](fo4_casino_plan.md#items-built) |
| Item models | Built, not played | The lockpick and Pip-Boy are Fallout 4's | [drift](fo4_drift.md#recorded) |

### Casino games

| Feature | State | What's left | Doc |
|---|---|---|---|
| Slots, roulette, blackjack | Works | No animations or sounds; no gamepad cursor | [blackjack](fo4_casino_plan.md#blackjack-built) |
| Caravan | Built, not played | | [caravan](fo4_casino_plan.md#caravan-built) |
| Lucky Horseshoes | Built, not played | | [Lucky Horseshoes](fo4_casino_plan.md#lucky-horseshoes) |

### DLC, mods and Fallout 3

| Feature | State | What's left | Doc |
|---|---|---|---|
| Story DLC | Built, not played | | [DLC](fo4_plugin_layout.md#dlc-build) |
| Gun Runners' Arsenal and courier packs | Built, not played | | [packs](fo4_plugin_layout.md#courier-packs) |
| A mod's edits of the game's and DLC's records | Partial | A mod on several DLC made copies instead of changing the DLC's records [#258](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/258), and lost its edits to lines and people [#261](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/261); edits to effects, packages, messages and water it holds alone, quest conditions, skill tags and new recordings were lost too [#262](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/262) [#286](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/286): all fixed in code; the last two not built | [a mod's edits](fo4_plugin_layout.md#mod-edits) |
| New Vegas mods (extender-backed and vanilla) | Partial | Built-in FOSE/xNVSE/JIP LN runtime verified in test runs on *The Living Desert*, *Essential DLC Enhancements*, *Goodies* (318/318), *YUPDate* (118/118) and *Agua Fria* (40/40) [#231](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/231); not played long-term by hand | [mod builds](fo4_mod_builds.md) |
| Fallout 3 opening | Passes in test runs | All 40 cases, over two runs; walks in the vault still get stuck at times [#77](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/77); not played by hand since | [FO3](fo4_fo3_plan.md) |
| Fallout 3 world and DLC | Partial | Automated runs only, with many failed checks ([results](fo4_test_round_plan.md#round-1-results)); nothing by hand past the vault door | [FO3](fo4_fo3_plan.md#next) |
| Fallout 3's child player | Built, not played | The child race (built 2026-11-16) played without its height; the height fix not played | [child player](fo4_fo3_child_player.md#child-race) |

### <a id="fo4-app"></a>The app and installing

| Feature | State | What's left | Doc |
|---|---|---|---|
| Conversion app | Partial | Used end to end since 0.2; the queue (0.12) and DLC rebuilds (fixed through 0.15) not yet confirmed by testers; *Rebuild what changed* now builds several plugins at once, not run on a real round yet [#263](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/263) | [app](fo4_gui.md#convert-screen), [queue](fo4_gui.md#queue), [side by side](fo4_build_resources.md#side-by-side) |
| Installing | Built, not played | README steps not yet followed on a clean setup | [install](../../README.md#install) |
| Replacements | Partial | Named profiles and a Wabbajack list | [replacements](fo4_replacements.md#direction) |
| Texture packs | Built, not played | The app converts packs the user downloaded, loose or in a `.bsa`, for either game; no whole pack converted from the app yet [#282](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/282). Height maps go to Community Shaders [#317](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/317) ([heights](fo4_shader_mods.md#height)) | [app](fo4_gui.md#texture-packs), [overlays](fo4_plugin_layout.md#asset-overlays) |
| Building without the Creation Kit | Partial | Faces and collision are ours alone (Elric and the CK FaceGen fallback dropped 2026-11-24); scripts Caprica cannot compile still go to Fallout 4's compiler, and its script sources must be installed | [CK replacements](fo4_ck_replacements.md) |
| Light plugins (opt-in, for converted mods) | Built, not played | | [design](research/fo4_light_plugins.md#design) |
| Linux and macOS | Partial | Never tried; three C binaries (`f3_zlib`, `f3_bc1`, `xwma_enc`) and Caprica ship for Windows only, `LODGen.txt` needs Wine paths, and `file_version()` is Windows-only ([blockers](../audits/fo4_redo_audit_2026-11-23.md#off-windows)) | [Windows tools](fo4_gui.md#windows-tools) |

## <a id="known-bugs"></a>Known bugs a player will see

- With CBBE installed, bare skin in outfits fitted to the vanilla body looks
  scrambled; choosing CBBE as the women's body should fix it, not played
  ([body plan](fo4_bodies_cbbe.md#bare-skin), [#112](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/112)).
- With both `Fallout3.esm` and `FalloutNV.esm` on, both openings start and
  you get stuck in Vault 101. Keep each game in its own MO2 profile
  ([TTW](fo4_fo3_plan.md#ttw), [#105](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/105)).
- The first load into a cell can stand still for over a minute, with the menu
  still showing (seen on the test laptop, 0.23; cause not known)
  ([quiet load](fo4_story_tests.md#quiet-load)).
- Some conversations open with no choices; seen in Fallout 3 ([#75](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/75)).
- People talk too much in fights and in towns ([#71](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/71), hit-bark shared cooldown now in 0.29; the wait between attack lines, [#256](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/256), in code, not built).

**Fixed in the build, not yet confirmed by hand:**
- Add-on boxes during character creation
  ([opening hold](fo4_pipeline.md#opening-hold)).
- Holes and dark blocks in distant land
  ([terrain LOD](fo4_pipeline.md#terrain-lod)).
- NPCs and the player catching on stairs (the Novac motel, Vikki and
  Vance's steps, Megaton) ([stairs](fo4_pipeline.md#stair-helper-pitch)).
- The left hand leaving the gun in third person, except in reloads
  ([guns](fo4_gun_animation.md#third-person-clips)).
- Scripts waiting for an object's animation to finish: the Lucky 38 lights,
  gear doors, and vertibirds landing or taking off
  ([IsAnimPlaying](fo4_plan_script_functions.md#phases)).
- Scripts waiting for an animation another script started, which read as
  already finished ([G16](fo4_plan_closing_drift.md#g16)).
- Explosives-kill challenges counting only while an explosive is equipped
  ([explosive kills](fo4_pipeline.md#challenges-explosives)).
- A scripted fight that never ends and draws in bystanders (Fallout 3's
  Tunnel Snakes) ([fight ends](fo4_pipeline.md#fight-ends)).
- The Pip-Boy, companions' gear and slave collars showing up as loot
  ([Non-Playable items](fo4_pipeline.md#non-playable-items)).
- Shallow water giving too few rads ([#36](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/36)).
- A creature that warns you never attacking ([#8](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/8)).

Please report what you find in
[the issues](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues).

## <a id="fo4-next"></a><a id="parked"></a>Planned work

The bigger features still to come are GitHub issues labeled
[`status:planned`](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues?q=is%3Aissue+is%3Aopen+label%3Astatus%3Aplanned),
one per feature, each with what it is, where it stands and its plan. They cover
finishing the conversion (Fallout 3 by hand, both games together, any mod or
whole modlist), looks and frame rate, Fallout 4 features as options, and more
platforms and languages. Comment on one, or give it a thumbs up, to say you
want it. They come after 1.0, in the tracks of
[the way to 1.0](../plans/fo4_release_1_0.md#after); Fallout 4's own combat,
Survival and the like are one optional layer,
[FO4ification](../plans/fo4ification.md).

## <a id="inherited"></a>The inherited Skyrim converter

<a id="character"></a><a id="stability"></a><a id="performance"></a><a id="standalone-play"></a>This
repository started as a copy of a Morrowind and Oblivion → Skyrim converter.
It converts only to Fallout 4 now, and the Skyrim pipeline is gone; the tag
`skyrim-pipeline-last` is the last commit with it. Skyrim names and branches
inside shared code are still coming out
([#90](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/90)). The last
status of its plans is in the [development log](dev_log.md#character).

## Where the details live

| Doc | Holds |
|---|---|
| [issue_tracking.md](issue_tracking.md) | How work is tracked in GitHub issues: statuses, labels, who does what, the commands |
| [dev_log.md](dev_log.md) | The history, and the detail this page no longer carries |
| [fo4_issue_plan.md](done/fo4_issue_plan.md) | Replaced by GitHub issues: the open work of 2026-11-08, sized |
| [fo4_pipeline.md](fo4_pipeline.md) | How the build works, and each system built on it |
| [fo4_drift.md](fo4_drift.md) | Where play differs from New Vegas |
| [fo4_gui.md](fo4_gui.md) | The conversion app |
| [fo4_plugin_layout.md](fo4_plugin_layout.md) | The plugins, the DLC builds and FormIDs |
| [fo4_fo3_plan.md](fo4_fo3_plan.md) | Fallout 3 |
| [fo4_spikes.md](fo4_spikes.md) | The first experiments, and many findings since |
| [fo4_story_tests.md](fo4_story_tests.md) | Story runs and the test machine |
| [fo4_test_layers_plan.md](fo4_test_layers_plan.md) | Testing in layers |
| [fo4_source_recording_plan.md](fo4_source_recording_plan.md) | Recording Fallout 3 and New Vegas: what, in which format, and how |
| [fo4_found_differences.md](fo4_found_differences.md) | Archive (2026-12-13; the work left is in GitHub issues): the differences automated runs found between the original games and our build, measured over repeats, each with its status and the page that explains it |
| [fo4_test_round_plan.md](fo4_test_round_plan.md) | The test round of 2026-12-13 and 14: what ran, what passed and failed, and the two sittings by hand still to do |
| [fo4_handoff.md](fo4_handoff.md) | Where the found-differences work stood after the night run of 2026-12-14, and what the runs taught; each status is in its GitHub issue |
| [fo4_regression.md](../plans/fo4_regression.md) | Catching regressions |
| [fo4_autoplay.md](../plans/fo4_autoplay.md) | Unattended play-test runs |
| [fo4_preflight.md](fo4_preflight.md) | The checks run on every build |
| [fo4_menu_audit.md](done/fo4_menu_audit.md) | Replaced 2026-11-11: the audit of the XDI dialogue menus |
| [fo4_timing_audit.md](fo4_timing_audit.md) | The progress timing audit |
| [fo4_build_resources.md](fo4_build_resources.md) | How much of the PC a build uses, and its time estimate |
| [fo4_build_speed.md](fo4_build_speed.md) | Build time: what is slow, what was made faster, and what is left |
| [performance.md](performance.md) | What the converted scripts cost while playing |
| [fo4_idle_review.md](fo4_idle_review.md) | Idles from every authored place |
| [fo4_regions.md](fo4_regions.md) | Region tests |
| [fo4_scene_driving_plan.md](fo4_scene_driving_plan.md) | Scenes on Fallout 4's engine |
| [fo4_facegen_plan.md](fo4_facegen_plan.md) | Our own FaceGen |
| [fo4_hair_shading.md](fo4_hair_shading.md) | The hair highlight, read from the game: its formula, and why our hair has no flow map |
| [fo4_outfit_rework_plan.md](fo4_outfit_rework_plan.md) | Outfit weights: collars, loose cloth, wrists, dismemberment |
| [fo4_own_rig.md](fo4_own_rig.md) | Creatures on their own skeletons |
| [fo4_creature_audit.md](fo4_creature_audit.md) | Every creature field and where it goes |
| [fo4_perks.md](fo4_perks.md) | Perks and traits |
| [fo4_condition.md](fo4_condition.md) | Item condition, repair and jams |
| [fo4_hardcore.md](fo4_hardcore.md) | Hardcore mode |
| [fo4_radio.md](fo4_radio.md) | Radio |
| [fo4_pipboy_tabs.md](fo4_pipboy_tabs.md) | The Pip-Boy tabs |
| [fo4_look.md](fo4_look.md) | Grass, lighting and color |
| [fo4_terrain_lod_plan.md](fo4_terrain_lod_plan.md) | Distant land built from the land itself |
| [fo4_distant_detail_plan.md](fo4_distant_detail_plan.md) | Better distant trees, a sharper object atlas, grass tint and terrain shadow maps |
| [fo4_shader_mods.md](fo4_shader_mods.md) | Working with Community Shaders and ray tracing mods: the check of our files, and what to build |
| [fo4_texture_upscale_plan.md](fo4_texture_upscale_plan.md) | Texture packs in the app (built), and why there is no upscaler |
| [fo4_casino_plan.md](fo4_casino_plan.md) | The casino games and Caravan |
| [fo4_level_up_plan.md](fo4_level_up_plan.md) | Our own level-up menu |
| [fo4_crafting_plan.md](fo4_crafting_plan.md) | Crafting |
| [fo4_mod_builds.md](fo4_mod_builds.md) | Converting New Vegas mods |
| [fo4_ck_replacements.md](fo4_ck_replacements.md) | The build without the Creation Kit |
| [fo4_hknp_writer.md](fo4_hknp_writer.md) | Our own Fallout 4 physics writer, which replaced Elric |
| [fo4_chain.md](fo4_chain.md) | The whole build chain, run and watched (`tools.release.fo4_chain`) |
| [fo4_script_compile.md](fo4_script_compile.md) | Converted scripts that failed to compile, and why each now does |
| [fo4_furniture_viewer.md](fo4_furniture_viewer.md) | The furniture and idle viewer: where a converted NPC lands on each FNV furniture and in each idle, beside FNV's own, without a build |
| [fo4_creature_viewer.md](fo4_creature_viewer.md) | The creature viewer: any own-rig creature posed beside FNV's original and checked clip by clip, without a build |
| [fo4_face_viewer.md](fo4_face_viewer.md) | The face viewer: any converted person's face, as built and in other shapes, beside FNV's own, without a build |
| [fo4_model_compare.md](fo4_model_compare.md) | The model compare tool: any two versions of a placed object (the game's, an upscale pack's, each replacer mod's) on either side of a slider, without a build |
| [fo4_swap_variety.md](fo4_swap_variety.md) | The variety add-on: New Vegas Base Object Swapper mods (a random look per placed crate, bedroll or barrel) as an optional add-on; not played |
| [fo4_gun_hold_viewer.md](fo4_gun_hold_viewer.md) | The gun hold viewer: any converted gun held by a posed body, measured and drawn, without a build |
| [fo4_hotfix.md](fo4_hotfix.md) | Script hotfixes between builds |
| [nvse_script_language.md](nvse_script_language.md) | NVSE's script language in converted scripts |
| [kill_cams.md](../plans/kill_cams.md) | Kill cams and killmoves |
| [spin_offs.md](spin_offs.md) | Parts of the project released as mods |
| [dialogue_menu_mod.md](../plans/dialogue_menu_mod.md) | The dialogue menu as a standalone mod |
| [swf_framework.md](swf_framework.md) | Our Flash menu toolkit |
| [dynamic_collision_mod.md](../plans/dynamic_collision_mod.md) | Collision that changes size while playing |
| [fo4_tool_audit.md](fo4_tool_audit.md) | The converter audit before the whole-map build |

Group plans:
[animation](fo4_plan_animation.md),
[dialogue reach](fo4_plan_dialogue_reach.md),
[our own dialogue menu](fo4_dialogue_menu_plan.md),
[effects](../plans/fo4_plan_effects.md),
[NPC behavior](fo4_plan_npc_behavior.md),
[closing the drift](fo4_plan_closing_drift.md) (every gap, in groups, and what is left),
[aim and sway](fo4_plan_aim_sway.md),
[release](fo4_plan_release.md),
[stand-in leftovers](../plans/fo4_plan_standin_leftovers.md),
[world look](fo4_plan_world_look.md).

Inherited from the Skyrim fork: [character.md](character.md).

Research: [Fallout 4 as the target](research/fo4_target.md),
[the FNV decompilation](research/fnv_decomp.md),
[NVSE features](research/nvse_port.md),
[AnimTextData](research/anim_text_data.md),
[lip files](research/lip_format.md),
[damage threshold reference](research/fo4_damage_threshold_reference.md),
[dynamic collision](research/fo4_dynamic_collision.md),
[light plugins](research/fo4_light_plugins.md),
[precombines and previs](research/fo4_precombines_previs.md),
[character findings](research/character_findings.md),
[dialogue robustness](research/fo4_dialogue_robustness.md),
[our own FNV NIF reader](research/fnv_nif_reader.md),
[creature rig prior art](research/fo4_creature_rig_prior_art.md)
([community ports](research/fo4_creature_rig_prior_art/fnv_fo3_creature_ports.md),
[technique](research/fo4_creature_rig_prior_art/fo4_creature_technique.md),
[Havok tools](research/fo4_creature_rig_prior_art/fo4_havok_tools.md),
[new-creature mods](research/fo4_creature_rig_prior_art/fo4_new_creature_mods.md)),
[FO4 animation replacer port](research/fo4_oar_port.md),
[open frameworks and tools survey](research/fo4_open_landscape.md),
[CommonLibF4 forks](research/commonlibf4_forks.md),
[terrain and object LOD](research/fo4_lod_research.md),
[graphics options](research/graphics_options.md),
[NifSkope Wild Wasteland Edition against Elric](research/nifskope_wwe_test.md),
[nv-rs as the FNV timeline recorder](research/nv_rs.md).
