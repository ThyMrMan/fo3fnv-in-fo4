# Changelog

What changed in each release of the app, newest first. Every release is an
alpha. Download the zip named `fo3fnv-in-fo4-<release>.zip` from the
[Releases page](https://github.com/ThyMrMan/fo3fnv-in-fo4/releases), not
"Source code".

## f3nv-0.29 (2026-12-23)

Built-in FOSE, xNVSE and JIP LN script extender support for converted mods, a
unified distant-land and distant-object LOD builder across your whole load
order, our own recipe crafting menu, and a large round of Fallout 3 and New
Vegas rule, radio, stability and combat fixes verified across automated test
runs. **Automated runs checked the changes below; most have not been played
by hand yet.**

**After upgrading:** your existing game exports carry over (no re-export
needed). Rebuild Fallout 3 or New Vegas, then its DLC and any converted
mods (the app asks for a full conversion after a new release), install the
new `F3NV.dll`, and run the app's new **LOD** stage to build `F3NV - LOD`
for your load order. Saves keep working.

### Built-in script extender support for mods (FOSE / xNVSE / JIP LN)
- **Self-contained extender runtime in `F3NV.dll`:** adds 120+ FOSE, xNVSE
  and JIP LN native functions (runtime form/GMST/weapon/armor/perk/faction
  APIs, string helpers, `AuxVar`/`RefMap` co-save serialization, and
  `Config\*.ini` readers), with no separate extender install needed.
- **Mod script conversion and bootstrapping:** converts JIP ScriptRunner
  bootstrappers (`NVSE\Plugins\Scripts\{gr,ln}_*.txt`), UDF event-host
  quests (`TES4Host_*`), inline lambdas, and mod `Config\*.ini` staging.
  Verified end-to-end in test runs with *The Living Desert*, *Essential DLC
  Enhancements*, *Goodies*, *YUPDate* and *Agua Fria* (plus Fallout 3
  extender checks).
- **Mod build fixes:** master-entry FormLists, masterless plugins (such as
  *The Mod Configuration Menu*), empty texture archives, and master/cyclic
  walk packages now convert cleanly.

### Distant land and objects (`F3NV - LOD`)
- **One load-order LOD bake (`F3NV - LOD.esp`):** the conversion app's new
  **LOD** stage builds distant terrain, billboard trees and distant objects
  across the base game, DLC and mods into a single mod folder, with
  **Vanilla**, **High** and **Ultra** quality presets. Future LOD changes
  only re-run the LOD stage without rebuilding plugins.
- **Terrain and DLC texture fixes:** distant land bakes directly from
  landscape data (including partial-LAND DLC worlds), all-water tiles keep
  land under the water (fixing crashes/freezes near water borders), dynamic
  `ToggleRefID` LOD toggling works in `F3NV.dll`, and missing DLC landscape
  textures (`Honest Hearts`, `Dead Money`, `Old World Blues`, `Broken
  Steel`) and `_d.dds` normal maps now resolve.

### Gameplay rules, crafting and combat
- **Crafting menu:** our own recipe menu handles cooking and crafting,
  checked in test runs for listing, crafting and closing.
- **Creature dismemberment and combat:** own-rig creatures lose limbs and
  explode by New Vegas's data; mine disarming pays XP; targetable V.A.T.S.
  objects, poison curves, weapon mod fixes, explosion knockdown, shared
  hit-bark cooldowns, deep-water holstering and NPC drowning, compass enemy
  range, and no-knockdown / unconscious-actor hooks are wired in `F3NV.dll`.
- **Stealth, locks, crime and companions:** light level and sneak skill feed
  detection; lockpicking, hacking and pickpocketing use FO3/FNV formulas;
  minor-crime weapons and non-player assaults no longer trigger false crime
  hostility; companion kill XP sharing, sneaking visibility, Aggressive
  behavior, and `SetPlayerTeammate` favors-off are in place.
- **Items, vendors and survival:** skill books show their message and count
  and refuse in combat; chem doses stack and chem addiction works in both
  games; shallow water irradiates by FO3/FNV's rules and resistance cuts
  rads; currency/chips are exempt from Barter scaling; vendors restock on
  their weekday schedule; occupied-bed sleeper selection and wait/travel
  offscreen schedule catch-up are hooked; and our item condition steps back
  when *Equipment Condition Classic* is loaded.

### Radio, dialogue, quests and stability
- **Radio:** stations fade at the edge of their range, every station
  reference acts as a transmitter, DLC overrides and receivers stay wired
  across saves, and frequencies stay unique across a game's plugins.
- **Dialogue and quests:** `Tab` no longer opens the Pip-Boy during a talk;
  scripted topics and second-load topic lookups stay intact; self-cast area
  spells convert as cloaks; NPCs whose routine has no valid target fall
  back instead of stalling; and `FalloutHelpers.ini` turns off background
  VMAD loading so new Fallout 3 games do not lose quest scripts.
- **Stability:** fixed crashes and freezes when opening custom menus
  (UI-thread movie calls, hiding the perk list during loads, Pip-Boy stats
  null guard) and near all-water map tiles.
- **App and repository:** removed the inherited Skyrim/Morrowind converter
  pipeline (`convert.py`, archived at tag `skyrim-pipeline-last`), wired
  unified LOD baking into the app and build chain, and taught `build_plan`
  to keep built DLC in step when a master rebuilds.

## f3nv-0.28 (2026-12-09)

**Fixes a crash in 0.27; everything else is 0.27's.** The game crashed when
a conversation ended, often within minutes: right after naming your
character in Fallout 3, and at character creation in New Vegas. Checked in
the test runs: the Fallout 3 opening now plays through naming and the
playpen without a crash, and the crime tests all pass.

**After upgrading:** convert Fallout 3 and New Vegas, and every DLC and mod,
again (the app asks for a full conversion after a new release). Saves keep
working.

## f3nv-0.27 (2026-12-09)

The game's rules now follow Fallout 3's and New Vegas's: crime, karma,
leveling, healing, damage, staggering, Speech checks, prices, vendors,
quests, radio, music and weather. Each fix comes from recording the original
games and comparing them with ours. Many were checked by the automated test
runs (noted below); **none has been played by hand yet.**

**After upgrading:** export Fallout 3 and New Vegas again (the export now
reads more of each record), then rebuild both games and every DLC and mod
("Rebuild what changed" on each). Records and scripts change everywhere, and
`F3NV.dll` and Cleanroom UI's DLLs are new ("Install the F4SE plugin").
Saves keep working. A game started before keeps Fallout 4's day length; a
new game gets the original's.

### Crime and karma
- **Crimes anger factions, by the original's rules.** Every NPC and creature
  now belongs to a crime faction; before, attacking someone angered no faction
  at all. Murdering a person (by you or a companion) turns every crime faction
  of the victim hostile, seen or not. An assault turns a faction hostile only
  when the victim or one of its members nearby saw it. Weapons the original
  marks as a minor crime (the Mesmetron) anger no one.
- **Faction alarms work as in New Vegas.** A script that raises an alarm (the
  NCR sniffers, for example) now picks who raises it as New Vegas does, and
  that person's factions turn hostile if they saw you.
- **Stealing costs karma** (−5, by the owner): checked in the test runs with
  Moira's whiskey.
- **Karma changes show their message and sound,** and stay within ±1000.
  New Vegas's reputation follows its own rules (silent sets, 1–5 steps).
- **Fallout 3 kills change karma** as Fallout 3 does. Contract Killer and
  Lawbringer work: checked in the test runs (an ear and a finger drop).

### Leveling and the player
- **Kill XP is the original's:** set by the victim's level (people 10–50,
  creatures 1–50), with no bonus from Intelligence.
- **Level cap:** Fallout 3 20 (30 with Broken Steel), New Vegas 30, plus 5
  for each story DLC installed. XP stops at the cap.
- **The level-up menu opens by itself** once no menu or conversation is
  open, as in New Vegas.
- **Stimpaks heal more with Medicine** (×3 at 100), in both games; in New
  Vegas food and drink (and Hardcore needs) scale with Survival.
- **Strength adds flat melee damage** (Strength ÷ 2), Endurance gives poison
  resistance, and in New Vegas heavy armor, medium armor and big guns slow
  you as they did.
- **Hardcore sleep** no longer heals you fully. **Well Rested** is no longer
  given twice.
- **Skill books, Educated, Hoarder** and other perks match: Fallout 3 books
  give 1 point, Educated gives 3 in Fallout 3. Activate perks and perks that
  add items on a kill now work.
- **Days are the original's length** (TimeScale 30), carry weight and falling
  damage use the original's numbers, and V.A.T.S. uses Fallout 4's own timing
  again.

### Combat
- **Hits no longer stagger.** Neither game staggers on an ordinary hit; ours
  did on almost every one. Creature bites checked in the test runs: no
  staggers.
- **In New Vegas, Damage Threshold comes before ammo and perk bonuses,** as
  in the original (so a bonus can't push a shot through armor it couldn't
  pass), and **blocking adds DT.**
- **Enemies no longer attack the moment you step inside their aggro
  radius;** they warn first, attacking only at half of it, as in the
  originals (no instant attack in the test runs).
- **Weapon enchantments** (the Legate's swords, Mean Sonofabitch) and
  scripted pushes have their original strength.
- **Guns lose no damage with distance,** explosions fall off from their
  center, and the Stealth Boy hides you fully.
- **Enemies flee by the original's rule:** each one runs at the original's
  point for its confidence, and a fleeing enemy that is hit, or that you close
  in on, gains confidence again, as in New Vegas (new `F3NV.dll`).
- **Fire geckos breathe fire** (checked in the test runs), and creatures
  that can't open doors or swim in the original can't in ours.
- **DLC scripts find their master's actors again,** so Point Lookout's and
  the Enclave radio's scripts stop failing over and over.
- **Leveled enemies scale as in the original:** "easy" and "hard" enemies get
  the original's level multipliers, encounter zones and chance-none lists are
  kept, and cells respawn after 3 days instead of 7.
- **NPCs have their original health by level,** their death items and their
  ammo. Detection uses Sneak, not Agility.

### Speech, prices and vendors
- **Fallout 3 Speech challenges can fail.** They roll the original's chance,
  show `[Speech]` and skill tags, give their XP and play the failure lines
  (checked in the test runs with Jericho).
- **Prices follow the original's Barter formula.**
- **Every vendor buys your guns and armor,** and sells only what it sold in
  the original.

### Quests, dialogue and the world
- **Quests fail when the original's do,** and finishing a quest no longer
  ticks off objectives you never saw (this had failed the NCR questline).
- **NPCs don't greet you while you sneak past.**
- **Radios play only while you can hear them,** and the Vault 101 PA no
  longer plays across the Wasteland. **Fallout 3 interiors have their
  music.**
- **Weather keeps the original's rain, thunder and moon** (no red planet).
- **Irradiated water** gives the original's rads (10 times less).
- **Map markers and message boxes** behave as in the original: ShowMap no
  longer makes every marker a fast-travel target, and messages show all
  their numbers.
- **Dad gives his speech before the G.O.A.T. exam again,** and no longer
  gets stuck walking out of the playpen (both checked in the test runs).
- **A crash in the dialogue menu is fixed,** and the player's choices no
  longer show empty.

Please test: picking fights in Megaton (who turns hostile, with and without
witnesses), enemies running away when hurt, stealing,
leveling up (the menu, XP from kills), stimpaks at low and high Medicine,
New Vegas melee and armor speed, and Fallout 3 Speech checks.

## f3nv-0.26 (2026-12-02)

Fallout 3's birthday party, people sitting and eating, smokers, and long
idles. **Not played yet.**

**After upgrading:** rebuild Fallout 3 and New Vegas, then every DLC and mod
("Rebuild what changed" on each). Records, scripts and animations all
change, and every animation longer than 8.5 seconds is made again. Saves
keep working.

### Sitting, eating and chatting
- **Guests stay in their seats.** Someone who chats from a seat (Butch in
  the diner booth at the party) now sits and talks there instead of
  standing up and walking around.
- **A chat that switches off its own condition still plays.** Butch's chats
  with Wally and Paul never played: they mark themselves started, and
  Fallout 4 dropped them before they talked. They now get 20 seconds, as
  the original does.
- **Butch asks for the sweetroll.** A line meant for an NPC's walk up to the
  player could be skipped once the talk had begun. 38 such lines in
  Fallout 3.
- **People who eat at a seat eat in that seat** (73 in Fallout 3, 19 in New
  Vegas) and don't wander off. Before, they took any nearby chair, often
  someone else's.
- **Chairs allow eating,** as Fallout 4's own do. The meal is Fallout 4's
  (a cup in hand), not the original's animation.

### Idles
- **Smokers smoke while leaning on a wall,** with a cigarette, as in the
  original (members of the smokers' faction: Fallout 3 and its DLC about
  400, New Vegas about 410).
- **Idles that loop forever** no longer jump back to their start every few
  seconds. Fallout 4 repeats a whole animation, intro and all, so these now
  play their loop for at least a minute before starting over.
- **Long animations no longer slip a frame every 8.5 seconds.** Every
  animation longer than that was read one frame off after each 8.5-second
  stretch.

Please test: the Vault 101 birthday party (who sits, who eats, Butch and the
sweetroll), anyone leaning on a wall who smokes, and NPCs in long idles.

## f3nv-0.25 (2026-12-01)

Fixes Mothership Zeta, whose build stopped in 0.24. **Not played yet.**

**After upgrading:** rebuild Mothership Zeta ("Rebuild what changed"). If you
built it with 0.24, don't play it until you do: the stopped build left its
folder half new. Everything else built with 0.24 can stay. Coming from 0.22
or older, follow 0.24's notes below. Saves keep working.

- **Mothership Zeta builds.** Its claw arm's animation names a prop without
  a model, which stopped the build.
- **Seven Zeta scripts that never compiled now do:** both space bridges'
  decompression (with their doors and switches) and the cryo freeze room.
  Bethesda's divider lines in the bridge scripts, typed with `:` instead of
  `;`, were copied as code.

Please test: both space walks' airlocks and the cryo lab's freeze room.

## f3nv-0.24 (2026-11-30)

How people hold guns, sit, lean, kneel and idle, and how creatures move, all
checked beside the original games in three new viewers. **None of it has been
played or built into a game yet**, so please test it and report what looks
wrong. It includes 0.23 below, which was never released on its own.

**After upgrading:** rebuild New Vegas and Fallout 3, then every DLC and mod
("Rebuild what changed" on each). Meshes, creatures, records and packing all
change, and every gun's animations are made again, so it takes longer than
usual. A DLC now leaves out files the game has, so don't mix a new DLC with
an older game build. No re-export and no new `F3NV.dll` if you are on 0.22;
from an older one, follow 0.22's notes first.

**Saves:** keep working. One exception: a Tesla-Beaton Prototype you already
hold loses three of its parts (receiver, grip and sights).

### Guns in third person
- **Every gun is held as New Vegas holds it.** Hands, fingers and the gun
  itself followed the wrong part of Fallout 4's animation, so the left hand
  floated off the gun and arms jumped between animations. Walking, sneaking
  and cover now match the standing pose.
- **Heavy guns sat about 35 degrees wrong** (flamers, incinerators, miniguns,
  the Plasma Caster, grenade machineguns). The left fist is now on the side
  handle.
- **Automatic guns fire in New Vegas's pose** standing. They used Fallout 4's.

### Guns in first person
- **Heavy guns keep the left hand on the gun** while sprinting, landing, with
  the gun lowered and spinning up; launchers no longer cover the view in a
  sprint.
- **Lowered guns** (26 in New Vegas, 6 in Fallout 3) keep the hand on the gun.
- **The Laser RCW's sights** line up, and so do those of guns built on the
  Hunting Rifle.
- **Tesla-Beaton Prototype:** held as the Tesla Cannon, no longer over the
  crosshair.

### Firing
- **Minigun barrels spin up, spin while firing and spin down**, as New
  Vegas's do.
- **Flamers fire with New Vegas's own animation.**

### Melee and unarmed
- **Blades, axe heads and hooks face forward.** Every converted one- and
  two-handed weapon was held backward.
- **Fist weapons show their own models** (power fists, gauntlets, knuckles).
  They all looked like Fallout 4's brass knuckles. Boxing gloves still use
  Fallout 4's.
- The Shishkebab's fuel tank no longer hangs from the hand.
- Dropped machetes, fire axes and 16 other melee weapons keep the collision
  type New Vegas gives them.

### People on furniture and in idles
New Vegas's and Fallout 3's own animations replace Fallout 4's on:
- **bars**: bartenders' hands rest on the bar instead of above it;
- **stools**: sitters were 4 to 5 units over the seat;
- **wall leans and floor sits**, and **captives**, who kneel with their hands
  bound in front;
- **62 kinds of special furniture** that played nothing, such as campfires,
  workbenches and railings, with their props. The Pitt's workers work;
- Honest Hearts' bench you sit on from behind, and Operation: Anchorage's
  picture pose.

Also:
- **Idles start where the actor stands**, and a walking one moves the actor:
  some started up to 95 units away, and Freeside's drunk snapped back after
  each step sequence. Idles that loop a set number of times each keep their
  own count.

### Creatures
- **The spore carrier, Tunneler and Raven** are no longer stretched, and the
  spore carrier no longer sinks into the ground.
- **Parts an animation doesn't move follow the idle** (the Think Tank's arms
  as it talks, ants' tails, the Creeper's ponytail). They snapped to a rest
  pose.
- **Fire ant attacks and some footsteps** have their sounds.
- **Hit reactions blend in and out** instead of popping.
- **Liberty Prime** plays Fallout 3's climb, stomp, scan and other scripted
  moves. His camera shakes are missing.

### Add-ons
- **Smaller:** they no longer pack the game's animations and materials again
  (about 4.3 of 11.1 GB over nine New Vegas add-ons, 0.9 of 3.7 GB over five
  for Fallout 3). Where two add-ons disagreed, the one that really changes an
  animation now wins.
- The Replacements screen no longer lists creatures' attack gear as weapons.

### New tools (from the source, no build needed)
- Viewers for gun holds, creatures and furniture or idles, ours beside the
  original: `py -3.14 -m fo4_import.app.hold`, `.creature`, `.furniture`.

### Please test
- Third person: pistols, rifles, lever guns, launchers and every heavy gun,
  standing, walking, sneaking, sprinting, reloading; NPCs with the same.
- First person: heavy guns and launchers in a sprint, with the gun lowered
  and firing; the Tesla-Beaton; minigun spin; flamers.
- Melee edges and fists, and drop a machete and a fire axe.
- A bar, stools, a slot machine, wall leans, floor sits, captives, a campfire,
  Freeside's drunk, The Pitt's workers.
- Cripple a securitron's arm and a cazador; fight ants, spore carriers,
  Tunnelers; talk to the Think Tank.
- Broken Steel's Liberty Prime.

### Not done
- New Vegas's own melee swings; smokers leaning on walls; drinking on stools
  and floors; Fallout 4's jump landings and sneaking turns stay on heavy guns
  in third person. Some long or tall weapons still cross the crosshair.

## f3nv-0.23 (2026-11-30, test builds only)

**Not played by hand yet.** An automated New Vegas opening ran to tags and
traits: no DLC box until the opening's end signal, then the first six came.

**After upgrading:** rebuild your converted games, then every DLC and mod
("Rebuild what changed"). Rebuild them all: the new DLC scripts call a
function that an older New Vegas or Fallout 3 build does not have. If you
skipped the re-export 0.22 asked for, do it first. Saves keep working: no
existing record moved. Saves made before this release get no delay.

- **DLCs and mods wait for the opening to end.** Their boxes, items, quests
  and radio started as the game did, up to 12 boxes during character
  creation. They now wait until Radio New Vegas switches on as you leave Doc
  Mitchell's, or Enclave Radio as you leave the Vault: the same signal
  Dead Money and most of the Fallout 3 DLCs already waited for. A mod script
  that takes part in the opening (an alternate start) is not held, nor is a
  `coc` from the main menu.
- **Small add-ons are read with their masters.** A plugin with no terminals,
  navmesh or other Fallout-only records (JSawyer Ultimate, Better
  Brotherhood, Agua Fria) was not taken for a Fallout plugin. Its copies of
  New Vegas scripts left quest flags and objectives that dialogue reads
  unchanged, ran dialogue results as a line ended instead of as it began,
  and polled some quests every 5 seconds instead of their own time.

## f3nv-0.22 (2026-11-30)

The largest change since 0.13: 16 groups of gaps between the originals and
their Fallout 4 build. **None of it has been played yet**, so expect rough
edges and please report what you find.

**After upgrading:** re-export and rebuild everything, the game first and
then its DLC and mods: the export, records, scripts, meshes, creatures,
sounds, music and packing. Replace `F3NV.dll` too (install the F4SE plugin
again). With the old one, the new scripts log an error every second.

**Saves:** eight items and the combat styles have new FormIDs. In an older
save, the Stimpaks, Med-X, Rad-X, blood packs, Cram, Pork n' Beans, Sugar
Bombs and Vault 21 suits you already hold stay Fallout 4's own. Start a new
game to be safe.

**Commonwealth saves:** the Stimpak, RadAway and Rad-X quick slots now use
New Vegas's items while the plugin is loaded.

### Shooting
- **Aiming, crouching and standing still tighten your shots again.** In New
  Vegas they steady the gun's sway, and the bullet follows it. Fallout 4
  has no such sway, so its cone of fire now stands for it: wider from the
  hip and on the move, narrower crouched or aimed, halved at skill 100, with
  the crosshair showing it. A missing Strength or skill requirement widens
  it.
- **Guns are as inaccurate as New Vegas's.** Every converted gun fired in
  half the cone it should have.
- **Scopes sway.** The view drifts as New Vegas's does, by stance and skill.
  On guns with their own first-person animations it never moved.
- **Attack speed and damage-threshold bonuses** from perks and weapons work,
  with Run 'n Gun, Long Haul, Miss Fortune, Stonewall, Hit the Deck and
  three unarmed moves.

### Enemies
- **Creatures fight as their own kind.** Every combat style started from
  Fallout 4's default, so a deathclaw never charged.
- **Cowards and creatures keep their routines in a fight** where New Vegas
  says so.
- **Cover:** New Vegas's and Fallout 3's own cover spots are Fallout 4 cover.
- **Staggers** for 9 of the 13 creature kinds on our own rigs.

### Sound and world
- **Lakes and rivers use their own water.** Lake Mead is clean; every cell
  had the Commonwealth's radioactive water. Radiation zones and water use
  New Vegas's rates.
- Terminals hum, interiors change their ambience by time of day, rooms echo
  with New Vegas's reverb, and music follows your standing with a faction.

### Looks
- Projectiles, explosions and their sounds, full helmets, and weapons and
  armor lying on the ground are New Vegas's where it has its own.
- 14 guns that had no third-person animation, and 8 laser guns' dead
  first-person ones, have them.

### Character and scripts
- **36 more challenges** count (damage, body parts, criticals, cripples,
  barter and healing), and companions speak up on more events.
- **Hardcore** is a settings switch with a notice at the ending, and companions
  are essential outside it.
- Package timers, `PlayMusic`, `GetCurrentAIPackage`, `ResetInventory`, the
  reputation box's descriptions, and xNVSE lambdas in mod scripts work.

### Not done
- Hip and iron-sight sway you can see; the companion wheel; weapon-out
  ambient idles; New Vegas's water colors; NPCs' own spread term.

## f3nv-0.21 (2026-11-29)

**After upgrading:** rebuild New Vegas and Fallout 3 ("Rebuild what
changed" on each). Both carry the same helper script, and New Vegas's
creatures, records and menus changed. Saves keep working: no existing
record moved.

### Fixed
- **V.A.T.S. can target a creature's limbs.** On geckos, mantises and every
  other creature on our own rigs, only the head showed a hit chance; every
  other part showed 0. Each body part now has its own piece of the body
  mesh, which V.A.T.S. needs to see it.
- **CND shows in the buy and sell menus again.** The movie that draws it
  there was never installed.
- **Recycling recipes no longer say they need Vigilant Recycler.** New
  Vegas hides "Recycling, Energy Cell" and three others once you take the
  perk. Fallout 4's workbench read that "doesn't have the perk" test as
  "Requires Vigilant Recycler", while crafting it without the perk worked.
- **NPCs who draw on you do.** A New Vegas script that puts an actor on
  alert (Ringo at the gas station, 34 places across both games) now also
  draws their weapon; Fallout 4's alert alone left it holstered.

### Changed
- **No Fallout 4 critical meter.** Criticals are New Vegas's random roll
  on every hit, so V.A.T.S. no longer fills or shows the CRIT bar.

## f3nv-0.20 (2026-11-29)

**After upgrading:** rebuild the scripts of both games ("Rebuild what
changed" on New Vegas and on Fallout 3), so both carry the same helper
script. The helper plugin (FalloutHelpers.esl) also changed; every build
rewrites it. Saves keep working: no existing record moved. The new combat
trace starts in a new game; an older save may not run it.

### Fixed
- **Sunny's well geckos really die now.** 0.18's fix never took effect:
  when Sunny or Cheyenne landed a killing blow, the game refilled the
  gecko to full health before our check ran, so only your own shots
  finished them. Now any hit the gecko's script doesn't heal lets the next
  killing blow kill it, as in New Vegas. The same rule covers the other
  five scripts that keep an actor alive until something happens (the
  settler at the third well, Doc Mitchell, Max, the Chauncey assassin, a
  child).

### Added
- **Queue several conversions at once.** On the Convert screen, Ctrl- or
  Shift-click more than one game, DLC or mod, then **Add N selected to
  queue**. Each one gets the stages the screen would tick for it.
- **The trace records where everyone stands** (only with the
  `F3NV - Trace` mod enabled). Each nearby actor's line now has its
  position and its distance to its target and to you, and while you're in
  combat the trace writes these every 2 seconds, so a fight no script
  started shows up too.

## f3nv-0.19 (2026-11-29)

**After upgrading:** rebuild every converted DLC ("Rebuild what changed").
The base games don't need a rebuild for this release. Saves keep working:
no existing record moved.

### Fixed
- **DLC builds no longer hide the game's newest helper plugin.** Older
  builds left a copy of `FalloutHelpers.esl` and `CleanroomUI.esl` in
  each DLC's mod folder. Mod Organizer loaded that old copy over the
  game's, so 0.18's additions were missing in game: the factions that
  keep friends out of a scripted attack on you, and scripted shots. It
  also made Lonesome Road's build fail its final check. A DLC build now
  removes these leftover copies from its own folder.

## f3nv-0.18 (2026-11-29)

**After upgrading:** rebuild your converted games and DLC ("Rebuild what
changed"). Records, scripts and the helper plugin (FalloutHelpers.esl)
changed. Saves keep working: no existing record moved.

### Fixed
- **Sunny's well geckos die when Sunny or Cheyenne kills them.** Once you
  joined the fight at the third well, only your own shots could finish a
  gecko. Anyone else's killing blow left it down for a moment, and then
  it got back up at full health. The settler there is again kept alive
  only until someone hits a gecko, as in New Vegas. The same fix lets the
  Chauncey assassin die once Chauncey is dead.
- **Doc Mitchell starts the psych test soon after you sit on the couch.**
  It could take a long time to start. Talking to him while waiting no
  longer plays his "leaving the house" lines on top of the test.
- **A character who is already talking isn't pulled into a second
  conversation.** A script asking them to talk waits instead of starting
  one over the first.
- **Your friends no longer side with a scripted attacker.** When a
  script turned someone against you, characters in the player's faction
  treated the attacker as an ally of yours (in Fallout 3, Andy and the
  Vault 101 family). The two sides now have factions of their own.
- **Hoover Dam's seven placed C4 charges are back.** They were left out
  of the conversion.
- **Creatures whose level follows yours fight as well as in New Vegas.**
  Their combat skill now includes the level bonus.

### Changed
- **Characters follow more of their New Vegas routines:**
  - Prospectors and bighorners search containers and plants.
  - Cachino sits down across from Big Sal.
  - Stacey runs off the way her quest sends her.
  - Fisto's routines recognize him.
  - Scripted shots fire: Nero, Sal and Cachino, Duke's men, and
    Archimedes.
- **Routine settings carry over:** a routine's own fighting style, and its
  "no idle animations", "pretend in combat" and "don't warn or attack"
  settings.

## f3nv-0.17 (2026-11-29)

**After upgrading:** rebuild your converted games and DLC ("Rebuild what
changed"), because outfits, creatures and the dialogue menu's DLL changed.
Saves keep working: no existing record moved.

### Changed
- **The world waits while you talk.** As in Fallout 3 and New Vegas,
  everyone outside the conversation stands still while the dialogue menu
  is open: guards stop closing in, and doors and other scenes wait. The
  conversation itself plays on normally. This replaces pausing the whole
  game while the choices were up, which could stall a character's lines
  or cut their voice off. Everyone moves again when
  the talk ends; a fight a line starts begins then, as in Fallout 3.

### Fixed
- **Collars sit around the neck again.** Jacket and coat collars (the
  Tunnel Snakes jacket) were stretched up to the jaw; they now stand
  around the base of the neck as in Fallout 3, and Fallout 4's neck no
  longer shows through them.
- **Collar linings stay inside.** Dark wedges of a collar's lining showed
  through the outside on some outfits (the Merc Charmer outfit).
- **Fewer torn seams in outfits** when the head turns or bends down.
- **Outfit and creature parts whose mesh carries a stray position** (the
  female combat armor's collar) sit where their skin puts them, not by an
  arm.

### Known issues
- With the head turned or bent down, a little of the neck can still show
  at some collars (the Wasteland Merchant outfit).

## f3nv-0.16 (2026-11-28)

**After upgrading:** rebuild your converted games and DLC ("Rebuild what
changed"), because outfits, collision, idle markers, items and scripts
changed. Rebuild the Fallout 3 DLC too: their archives carried older copies
of Fallout 3 meshes that hid mesh fixes (Megaton's stairs among them).
Saves keep working: no existing record moved.

### Fixed
- **Outfits fit Fallout 4's body around the neck.** Vault suits and other
  outfits no longer fold through themselves at the shoulders, and Fallout
  4's neck no longer shows through the collar's V. Each outfit point now
  moves with the Fallout 3/New Vegas body under it, and cloth is kept just
  outside Fallout 4's head.
- **Gloves follow Fallout 4's hands.** The Pip-Boy glove no longer draws a
  second bare left hand, nor floats beside the hand, and outfit gloves bend
  with the hand instead of staying with the forearm.
- **Non-Playable items stay out of loot and barter.** The Pip-Boy and
  Pip-Boy Glove, companions' outfits and weapons, slave collars and robot
  ammo were lootable; the source game's Non-Playable flag is now carried.
- **A scripted fight on the player ends.** When a script stops a fight
  (Fallout 3's Tunnel Snakes), the fighters and the actors who joined them
  stand down and the alarm stops, instead of fighting on and drawing in
  bystanders.
- **A line said when a package ends is no longer cut off** when you talk to
  the speaker (Amata's greeting at the vault door). A scripted line now
  waits up to 20 seconds for the speaker's current line, not 3.
- **NPCs at idle markers turn to face you to talk.** A shopkeeper sweeping,
  a bartender, or anyone drinking coffee or warming their hands talked with
  their back to you; they now leave the idle, as in the source game.
- **Stairs.** No more invisible stairs in mid-air (Megaton, by Lucas Simms'
  house). Stairs the source game marks as stairs can be climbed: Megaton's
  scrap-plate stairs, catwalk stairs, the Enclave's hall stairs.
- **Renaming or moving an output folder no longer redoes its sounds.** Every
  voice file was written again and the sound archives repacked, about 13
  minutes on Fallout 3.

### Known issues
- At the vault suit's V, a sliver of neck can still show when the head
  turns: the collar follows the chest's bones, not the neck's. Planned.

## f3nv-0.15 (2026-11-26)

**After upgrading:** a DLC whose faces failed in 0.14 gets them on its next
"Rebuild what changed".

### Fixed
- **A DLC's faces no longer fail when Mod Organizer's selected profile
  leaves its game off** (a New Vegas DLC converted with a Fallout 3 profile
  selected). The faces stage looked for the game's plugin only in that
  profile, so every head failed and the stage stopped looking for
  `FalloutNV.esm`. It now first looks in the game folder the build itself
  used.

## f3nv-0.14 (2026-11-26)

### Fixed
- **A DLC no longer fails with "Conversion did not finish" after its game
  moved to a new output folder.** A DLC last built against the game's old
  folder made "Rebuild what changed" go back to that old copy and stop
  (exit code 7) when an older release had built it. Such a DLC now converts
  in full against the game's current folder: Build is ticked, and Rebuild
  what changed says which copy it was built against.

## f3nv-0.13 (2026-11-26)

**After upgrading:** rebuild your converted games and DLC ("Rebuild what
changed"), because the creature, weapon, armor, crafting, effect and
idle-marker code changed. Saves keep working: no existing record moved.

### New
- **Creatures with no rule convert.** A creature folder nobody wrote a rule
  for (the Fallout 3 DLC's, and any mod's) now picks a route itself: the rule
  of a folder with the same skeleton, else a rig built from its own files,
  else a stand-in by creature type. Anchorage's chimera and spider mines and
  Point Lookout's swamp folk get rigs of their own; Broken Steel's
  Bonecrusher plays as a super mutant.
- **Weapons with no rule convert.** Each weapon takes the first route that
  works: its hand entry, a listed weapon with the same model, its own mesh
  (if it passes the muzzle and rifle-aim checks), the Fallout 4 gun's mesh,
  else a stand-in by animation type. Each build writes a
  `<plugin>.weapons.tsv` report of every weapon's route.
- **Semi-automatic guns fire at their own rate**, from the source's shots
  per second.
- **An unlisted projectile** takes a stand-in of its kind (bullet, missile,
  grenade, beam, flame).
- **Armor in any slot.** Gloves, backpacks, Pip-Boy items, hair pieces and
  face jewelry no rule covered now convert, on their own mesh or with no worn
  model, each in a slot of its own; never the player's Pip-Boy slot.
- **Mod crafting categories.** Recipes in a mod's own category, and the
  benches that open it, convert (Dead Money's vending machines: 49 recipes).
- **Mod consumable effects.** A new effect that changes a stat becomes Fallout
  4's effect on the same stat (New Vegas' Rebound now gives its 5 AP).
- **Mod explosions, debris, effect shaders and idle markers** route to the
  nearest listed one, or convert as themselves, instead of being left out.
- **Terrain LOD from the land itself** (off by default; set
  `F3NV_TERRAIN_FROM_LAND=1`): distant land built from each cell's heights,
  with tile edges that meet.

### Fixed
- **The Pitt's reference check.** Its trogs and the marker creatures built on
  them were skipped, leaving 10 references naming records never written.
- **Hardcore's last stage** of thirst, hunger and sleep loss kills, as in New
  Vegas; its damage was dropped.

### Known
- Not played in game yet. Automatic guns keep the Fallout 4 gun's fire rate.

## f3nv-0.12 (2026-11-26)

### New
- **Queue several conversions.** "Add <plugin> to queue", beside Convert,
  lines up the chosen game, DLC or mod with its ticked stages. Queued
  targets convert one after another once the running build ends, or when
  you click Run queue. A DLC queued behind its game builds once the game
  is done. A failure or Stop keeps the rest queued; the Finished screen
  lists every target's stages.

## f3nv-0.11 (2026-11-26)

**After upgrading:** "Rebuild what changed" rebuilds your converted games
once, because the dialogue and package code changed. Saves keep working: no
existing record moved.

### New
- **More packages run** (29 Fallout 3 packages that were left out):
  - NPCs sent to find another NPC go to one and stay near it: Leroy
    Walker's attack on the Temple of the Union (which also unlocks its
    gate), Andy fighting the radroaches in Vault 101, Janice Kaplinski and
    Anthony Ling around Rivet City, and the random encounters' dead-brahmin
    finds, Enclave eyebot, radscorpion hunter and arguing pilgrims.
  - The slaver encounter's slaver leads the slaves to his marker.
  - In Fallout 3 a "find" ended once the NPC was found; here the NPC stays
    near it until the package's own schedule or conditions end it.

### Fixed
- **Tenpenny Tower's intercom lets you back in.** The guard's replies to
  "Let me in" on a return visit were left out, so the gate stayed shut;
  lines that name the speaker by faction now play through a talking
  activator speaking as a member.

### Known
- Not played in game yet. Whether Fallout 4 lets these Follow and Escort
  packages act on an NPC they found, rather than a placed one, is untested.

## f3nv-0.10 (2026-11-26)

**After upgrading:** "Rebuild what changed" rebuilds your converted games
once, because the dialogue, package and script code changed. Saves keep
working: no existing record moved.

### New
- **Disposition.** Fallout 3's NPCs keep how they feel about you again.
  `ModDisposition` (40 calls, mostly in line results) moves a per-NPC value, built from the game's own settings and each NPC's
  Charisma. Lines that test it now play: Moriarty's, Moira's, MacCready's,
  Scribe Rothchild's, the generic friendly greetings and Lucas Simms' "friend"
  lines (30 lines).
- **Crime counts.** Murders, assaults, thefts, pickpocketing and trespassing
  are counted against each faction that tracks crime, so NPCs who react to
  your record do (52 Fallout 3 lines: Megaton, Rivet City security, Little
  Lamplight, Tenpenny Tower, Dukov).
- **Items get picked up.** Packages that send an NPC to fetch an item now do
  it: Dogmeat's fetching, Crowley's T-51b, the Evergreen Mills slaves.
- **More packages run:**
  - NPCs sit at furniture named by type or model (the Oasis morning rituals,
    Vault 101 chairs) and at terminals (Li at the door, Moira's entry).
  - Pets, brahmin, Regulators and Talon mercenaries from random encounters
    follow their leaders.
- **More lines play:**
  - Lines for NPCs that only a script spawns: Fallout 3's free-form
    encounters, 84 lines.
  - Lines that name a group of cells: Big Town, Little Lamplight, Tenpenny,
    Vault 101 (more than 1,100 lines).
  - Lines that check what an NPC is doing: the packages they test are made
    first (42 lines).
  - The Mesmetron slave lines.
  - Sarah Lyons' karma lines and the Chesterbrook paladin's.
  - Player grunts in combat use Fallout 4's player voice.
- **The target list names the release** that built each plugin ("with
  f3nv-0.9", or "a development build").

### Fixed
- **A force greeting plays once** even after a mod is added or removed:
  each one is numbered by its own record, not by build order.
- Anchorage scripts that failed to compile (a variable named like a
  built-in property, a comparison of two script types) now compile.
- Dead Mirelurks in Broken Steel lie in a natural pose.
- Face fitting no longer fails on a face that is the base texture.

## f3nv-0.9 (2026-11-25)

### Fixed
- **Reconverting a DLC no longer fails on a build made elsewhere.** "Rebuild
  what changed" now always reads the exports and scripts in this app's work
  folder. Before, it reused the folders recorded by the plugin's last build,
  so a plugin built by another release or from the command line failed to
  find its export (an Anchorage reconvert stopped looking for the world
  `Wasteland`).
- **A DLC asks for its game first.** Converting a DLC now needs its game
  converted with the same work folder, since the build reads the game's
  records too. The Convert screen says so instead of starting a build that
  cannot finish.

## f3nv-0.8 (2026-11-25)

**After upgrading:** "Rebuild what changed" rebuilds your converted games
once, because the challenge and script code changed.

### New
- **Explosive kills count for challenges.** A kill by a New Vegas grenade,
  missile launcher or other weapon whose shot explodes now counts for that weapon's
  challenges, as a direct hit already did.
- **Animations on linked objects play.** Scripts that animate an object they
  are linked to now play its animation and wait for its real length: the
  Hoover Dam turbines and screens in New Vegas, and every Fallout 3
  vertibird landing, take-off and flyover.
- **Stage times read in minutes and hours** on the Finished screen
  (`12m 34s`, `1h 05m 03s`).

### Fixed
- **Converting a DLC no longer fails after its game was built.** Exporting a
  DLC such as Anchorage made its game look out of date, and the rebuild the
  app then started died without a word, ending in "Conversion did not
  finish". The game now stays current, and a build started by the app writes
  its output and errors into the app's log.
- **Clearer endings.** The Finished screen names the stage that failed and
  its exit code, and says where the log is saved. "Rebuild what changed"
  says when every plugin is already up to date.
- **Doors read their state while they move** in scripts that wait on a
  door's animation (the Vault 11 gear door).

## f3nv-0.7 (2026-11-25)

**After upgrading:** the first build makes every face and distant-terrain
texture once more, because the texture compressor changed. Everything else
in your `F3NV Work` folder is reused.

### New
- **Fallout 3's intro movie plays** after character creation, before the
  birth scene.
- **Old faces keep Fallout 3's wrinkles.** Elders such as Tenpenny show the
  forehead furrows and cheek and neck lines their old race had, instead of
  smooth skin.
- **More old script commands work.** Commands with a Fallout 4 function of
  the same meaning now call it (combat styles, names, gold values, saving,
  the barber menu and more). Unconverted commands in the New Vegas scripts
  drop from 659 to 510.
- **No more Creation Kit tools during a build.** Mesh physics and faces are
  now made entirely by the converter, so the build no longer runs Elric or
  the Creation Kit's FaceGen. You still need the Creation Kit installed for
  its script sources.

### Fixed
- **Vault 101:** the Overseer's terminal is usable, the atrium door closes
  again, Butch waits for Amata, the Holdens run when they flee, Dad kneels
  at the bible properly, Jonas holds his camera, and doors marked
  Inaccessible stay shut.
- **Megaton:** stairs and ramps climb normally, no invisible ramp or
  glowing faces, Moriarty's radio starts on, and Stockholm stays on his
  perch.
- **Combat:** Fallout 3 armor no longer makes security officers nearly
  unkillable, and NPCs no longer drop melee weapons for their fists.
- **Weapons:** the BB gun has its own sounds, lever cycle, sights and
  reload; every converted gun gets its own shot sounds; Fallout 3's assault
  rifles and combat shotguns use their own meshes.
- **Picking up an item no longer runs its "dropped" script** (picking up a
  giant mantis leg killed the mantis).
- **Scripts:** one script that the fast compiler can't read no longer sends
  its whole folder to Fallout 4's slower compiler.
- **Dialogue choices sit above the subtitles**, where Fallout 4's own do.

### Improved
- **Faster, lighter builds.** Voice lines encode about twice as fast, face
  textures compress about 8 times faster, and each face worker starts with
  about 1 GB less memory, so smaller PCs run more faces at once. Weapon
  animation workers also use less memory.
- **Disk space is cleaned up.** Builds remove leftover archive staging and
  faces from older builds.
- **The README gives real disk sizes:** about 70 GB free per game you
  convert (about 140 GB for both), not counting the games themselves.

### Known
- Fallout 3 is experimental past Vault 101, and these Fallout 3 fixes are
  not played through yet.

## f3nv-0.6 (2026-11-24)

### New
- **Our own voice encoder.** Voice lines and sounds are compressed by an
  open-source encoder that ships in the zip. The launcher no longer asks
  you to download Microsoft's 600 MB DirectX SDK.
- **The Black Landscape Fix mod is no longer needed.**
- **The app shows when a quiet build is still working:** the Convert
  screen shows CPU use under the time estimate.

### Fixed
- Fallout 3's distant terrain around the Washington Monument was drawn in
  the wrong place.
- `invalid enum value` warnings in Fallout 3 builds.
- A voice stage crash when two lines share one recording.

### Improved
- Voice files are kept between builds, and recordings are decoded in
  batches.

### Known
- Dialogue: 22,182 of New Vegas's 23,247 lines are built; most of the rest
  are barks Fallout 4 has no slot for, test quests, or lines unused in New
  Vegas too.

## f3nv-0.5

### Fixed
- Helper scripts were missing from the zip, so script compiling was slow.
- Conversation menus shared by several NPCs keep their choices.

### Improved
- About 1 GB less memory during a build.
- A quieter log and a steadier time estimate.

## f3nv-0.4

- The `F3NV Work` folder now sits beside the app, so a new release reuses
  the old one's export and caches.
- Work from 0.3 carries over.
- "Rebuild what changed" works after an upgrade.

## f3nv-0.3

- Faces work on a fresh install: their calibration is measured on your PC.
- Every convert writes a log.
- DLC folders are named by game.

## f3nv-0.2

- A fresh download can convert.
- The app has a small download of its own instead of the whole repository.

## f3nv-0.1

- First alpha, source code only.
