# Plan: a New Vegas modlist of our own (2026-12-28)

Status: **the list is chosen and checked as a group ([below](#check)); building it
comes next.** Read and tried in scratch only: nothing was built or played for it.

**Goal.** A larger Viva New Vegas for the converted game: mods that carry over to
Fallout 4, and more of them than New Vegas's engine could hold. It may be
shared later. Then the list would name mods and versions; each player converts
their own downloads ([why](fo4_modlists.md)).

It draws on the two lists installed here: Viva New Vegas Extended (VNV) and
Nuclear Sunset (NS), 1,772 switched-on entries. Every entry, with its verdict,
reason and Nexus number, is in [fo4_own_modlist.tsv](fo4_own_modlist.tsv). The plugins in load order are in
[fo4_own_modlist_order.txt](fo4_own_modlist_order.txt).

| | In | Maybe | Out |
|---|---:|---:|---:|
| VNV | 16 | 5 | 120 |
| NS | 153 | 485 | 993 |

An entry is a folder in the list. Many mods have several (a file, its settings,
its fix), so the tables below count mods.

## <a id="rules"></a>How each was judged

- **Out:** needs Fallout 3 or Tale of Two Wastelands; a script extender DLL; menus
  and HUD; shaders; far scenery (ours is made in the build); New Vegas animations
  and bodies; the lists' own patches and merged plugins.
- **In:** works on New Vegas and its DLC alone, and adds something to play or see.
- **Maybe:** may work, but it clashes with another pick, leans on scripts nobody
  has checked, or is a matter of taste.

What the evidence was: each plugin's masters and records, the cells and records
two plugins both change, the file list inside each download, and how much of
each loose script converts. Many Nuclear Sunset folders are hollow, so its mods
have to come from their original downloads. All of those are kept.

**State** in the tables: *built* means it was converted here
and a finished build is installed; *trial passed* means its records and scripts were made and compiled in
memory only; *scripts tried* means its data was read out and its scripts,
if it has any, were converted; *exported only* means its data was read out and no more; *not tried*
means none of these.

## <a id="in"></a>In: 80 mods

### Base: fixes and restored content (12)

| Mod | From | State | Why |
|---|---|---|---|
| Essential DLC Enhancements Merged | VNV, NS | built | the DLC tied better to the main game |
| Goodies | VNV, NS | built | cut content; its edits meet most other mods, so load order matters |
| YUP | VNV | built | the bug fix patch most other mods expect |
| YUPDate | VNV | built | newer fixes on top of YUP |
| Essential Vanilla Enhancements Merged | NS | scripts tried | the same for the main game; 40 cells and 23 records shared with Goodies |
| Home and Safehouse Tweaks | NS | scripts tried | crafting stations and storage in the player homes |
| Monorail Track Fix | NS | scripts tried | puts the monorail track right; 12 cells |
| Strip Lights Region Fix | VNV | scripts tried | keeps the Strip lit from more of the Mojave; no effect in our build yet (#713) |
| Landscape Disposition Fix | VNV | exported only | ground and object height fixes |
| New Vegas Mesh Improvement Mod | VNV, NS | exported only | repaired models |
| Physics Sounds - Restored | NS | exported only | missing impact sounds |
| Placement Fixes | VNV | exported only | puts 2,000 floating or sunk objects right |

### Rules (6)

| Mod | From | State | Why |
|---|---|---|---|
| Agua Fria | VNV | built | the rebalance; JSawyer Ultimate changes the same 83 loot lists and 46 of 47 armors, so only one of the two |
| Mr. House Assassins | NS | trial passed | robots hunt you if you betray Mr. House |
| Essential Caravan Merchants | NS | scripts tried | one script, converts whole |
| Harder Strip Access | NS | scripts tried | getting into the Strip is harder |
| Novac Karma | NS | scripts tried | one script, converts whole |
| Primm Karma | NS | scripts tried | one script, converts whole |

### Quests and people (17)

| Mod | From | State | Why |
|---|---|---|---|
| Autumn Leaves | NS | built | a large mystery quest; the original, not the Uncreative Edition |
| Better Brotherhood | VNV, NS | built | joining the Brotherhood means something |
| Someguy Series (master) | NS | built | bounty quests by one author, sharing one master |
| New Vegas Bounties I LE | NS | older edition built | bounty quests by one author, sharing one master |
| Dry Wells | NS | trial passed | a new land with 31 Legion quests; two audio markers stay silent (#554) |
| Functional Post Game Ending | NS | trial passed | play on after Hoover Dam; shares 143 cells with Goodies |
| Into the Deep | NS | trial passed | a Vault 76 story with 23 quests |
| New Vegas Killer LE | NS | trial passed | bounty quests by one author, sharing one master |
| The Long 15 | NS | trial passed | NCR quests; by far the largest here (74,098 records), so in the last batch |
| Uncanny Valley Research Center | NS | trial passed | a research center in Big MT |
| Zion Trail (four parts) | NS | trial passed | new land beside Zion; its parts go together |
| 3DNPC bundle | NS | scripts tried | 73 voiced people, 1,936 lines; shares 14 cells with Killer |
| Brave New World | NS | scripts tried | new voices for 2,583 lines and 145 voice types; the last mod to change a line wins |
| Party Banter 2.0 | NS | scripts tried | companions talk to each other: 1,729 lines |
| Race to the Bottom | NS | scripts tried | six named quests, 45 in all; no command the converter lacks |
| The Fiends Leave the Mojave | NS | scripts tried | a choice in the story now shows in the world |
| The Great Khans Stay in the Mojave | NS | scripts tried | a choice in the story now shows in the world |

### World and radio (10)

| Mod | From | State | Why |
|---|---|---|---|
| Sunshine On My Shoulders | VNV | built | weather and light through the day |
| The Living Desert | VNV, NS | built | travelers, patrols and changes that follow the story |
| A World of (Less) Pain | NS | trial passed | many new places to explore; no quests, 35,761 records |
| Conelrad Radio | NS | scripts tried | a new radio station |
| Cowboy Radio | NS | scripts tried | a new radio station |
| Faction Wasteland Presence | NS | scripts tried | patrols of the Khans, NCR, Legion, Brotherhood and Securitrons |
| Gun Runners Actually Run Guns | NS | scripts tried | Gun Runner caravans, workers and a new place; no command the converter lacks |
| Imperium Radio | NS | scripts tried | a new radio station |
| Mojave Merchants and Desert Dealers | NS | scripts tried | new shops with voiced people; no command the converter lacks |
| Mojave Wildlife | NS | scripts tried | 179 more places where the game's own creatures appear |

### Places redone (31)

| Mod | From | State | Why |
|---|---|---|---|
| Better Bases: Kings | NS | scripts tried | one place redone |
| Bunkers, Bases and Basements | NS | scripts tried | more to see and enter around the Mojave |
| Coherent Follower's Outpost | NS | scripts tried | one place redone |
| Cottonwood Cove: Sniper's Nest | NS | scripts tried | one place redone |
| Doctor's House | NS | scripts tried | one place redone |
| Freeside Facelift LITE | NS | scripts tried | Freeside; the two share 27 cells, and Nuclear Sunset runs both |
| Gun Runner's Arsenal Displayed | NS | scripts tried | DLC weapons on show at the Gun Runners |
| Hidden Valley Overhauled | NS | scripts tried | one place redone |
| Interiors Improved: Tops | NS | scripts tried | one place redone |
| Legion Fort Open | NS | scripts tried | one place redone |
| Less Empty Nellis | NS | scripts tried | people, posters and structures for the Boomers; goes with the other Nellis mod |
| Lime's Fort Overhaul | NS | scripts tried | one place redone |
| Lime's Old Mormon Fort Overhaul | NS | scripts tried | one place redone |
| Lived-In AIO | NS | scripts tried | more to see and enter around the Mojave |
| More Freeside Passages | NS | scripts tried | Freeside; the two share 27 cells, and Nuclear Sunset runs both |
| Nellis Air Force Base Lightweight Overhaul | NS | scripts tried | the base itself redone; loads just before Less Empty Nellis |
| New Damnation (Hoover Dam) | NS | scripts tried | one place redone |
| New Vegas Suburban Overhaul | NS | scripts tried | more to see and enter around the Mojave |
| Reactive Primm | NS | scripts tried | one place redone |
| Simple Open Strip | NS | scripts tried | the Strip without its loading gates; moves 24 packages, so test it early |
| Sleep Under the Sign | NS | scripts tried | more to see and enter around the Mojave |
| Strip 2023 Lite | NS | scripts tried | a fuller Strip; needs Simple Open Strip |
| The Great DLC Interior Overhaul | NS | scripts tried | DLC interiors redone |
| The Mogul Mausoleum (Lucky 38) | NS | scripts tried | one place redone |
| The Platinum Vault | NS | scripts tried | one place redone |
| The Thorn - Overhauled | NS | scripts tried | one place redone |
| The Town of Vice (Gomorrah) | NS | scripts tried | one place redone |
| Van Graff Overhaul and Overcharged | NS | scripts tried | one place redone (Overcharged is an add-on to 1.4) |
| Vault 21 Improved | NS | scripts tried | one place redone |
| Vault 22 Flora Overhaul | NS | scripts tried | one place redone |
| Vikki and Vance Improvements | NS | scripts tried | one place redone |

### Looks (73 downloads)

Texture-only replacers, not tried: clothes and armor of the factions, robots, a few
creatures, vault, bunker and bathroom interiors, signs, posters and billboards.
A texture has no script or shape to go wrong, so these are the easy ones. Some
cover the same files, and then the last one installed wins.

### Built already, in neither list (4)

New Vegas Bounties II and III, Russell and NVWillow belong here: they are built, and
the first three use the same Someguy master.

## <a id="maybe"></a>Maybe

The ones that would change the list most:

| Mod | From | State | Why |
|---|---|---|---|
| 3DNPC - Interior Overhaul | NS | not tried | an add-on to the 3DNPC bundle |
| A Sterling Silver Reward | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| Better Mr. House Ending | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| Honest Hearts Ant Burrow Restored | NS | not tried | a cut cave; the list merged it, the original has its own plugin |
| House and Followers Truce | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| House and Kings Truce | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| House and NCR Truce | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| Landscape Texture Improvements | VNV, NS | not tried | repaints the ground in 1,358 cells |
| Lights of Vegas - Pollution | NS | not tried | outdoor scenery |
| Lucky 38 Lights Redone - Full Model | NS | not tried | outdoor scenery |
| Mojave Mountains | NS | not tried | mountains past the border; edits the region of 16,385 cells |
| Mojave Raiders | NS | not tried | changes 250 people, 32 of them also changed by YUPDate |
| Mojave Scenery Overhaul (MSO) | NS | not tried | trees, rocks and new ground in 1,905 cells and 1,269 walking meshes: meets every place mod outdoors |
| Mojave Skylines - Exteriors | NS | not tried | more buildings on the horizon; shares 15 cells with Essential Vanilla Enhancements |
| Pipes - Improved Pipeline | NS | not tried | outdoor scenery |
| Point That Somewhere Else | NS | not tried | people react when you aim at them; it stops itself when the ShowOff plugin is missing |
| Sierra Madre Suite Windows | NS | not tried | glass you can see out of; many see-through layers |
| Strip - Lucky 38 - Exterior Remastered | NS | not tried | outdoor scenery |
| The Brotherhood Leaves the Mojave | NS | not tried | changes 15 records Better Brotherhood changes too: check the two together first |
| The Great Mojave Interior Overhaul (TGMIO) | NS | not tried | 74 interiors at once; repeats Vault 21 and part of the homes, so after the single places |
| Windows of the Mojave | NS | not tried | glass you can see out of; many see-through layers |
| Zion Landscape Enhanced | NS | not tried | Zion, 113 cells |

And in the table file:

- **84 rule changes:** perks, damage, loot, small scripts. Perk overhauls: at most one.
- **29 sound mods.**
- **354 looks:** 126 with new models, the gun models, single armor packs, and the
  large packs, [compared below](#textures).

## <a id="choices"></a>What was chosen

- **Agua Fria**, not JSawyer Ultimate: all 83 loot lists and 46 of the 47 armors
  Agua Fria changes, JSawyer changes too.
- **The busier Mojave:** The Living Desert, A World of Pain, 3DNPC and Lived-In
  together.
- **New Vegas Bounties II and III, Russell and NVWillow** join.
- **Brave New World** is in, **Dead Money Tweaks** is out.
- **Both Nellis mods.** They change one object in common; the overhaul loads first, as
  Nuclear Sunset has it.
- **Strip Lights Region Fix** is in, directly below YUP, as its author asks.
- **Texture packs:** NVTUP, Ojo Bueno, Weapon Retexture Project, then the list's single
  packs ([compared below](#textures)).

## <a id="check"></a>The set checked as a group

109 plugins with the patches, the game's ten included. Read from the plugins and
tried in scratch; **nothing here was seen in game.**

### Order and masters

No master is missing or loads too late. Seven orders were compared by how many
edits a later mod undoes. The lists' own order is the best of them: 2,810, against
2,826 to 3,002. Most of those are intended (a place mod moving an object).

### Dropped by the check

- **The Freepost Mojave Express Expansion** moves to *maybe*: its boxes open through
  two commands we do not convert (#711).

### Clashes that can show in play

The later mod wins. What it undoes:

| What | Count | Mostly |
|---|---:|---|
| Walking meshes of a cell | 106 | Strip 2023 Lite over Simple Open Strip 9 (made for it), 3DNPC over Killer 9, Mojave Merchants over Lived-In 8, Fort Open over Lime's Fort 7 |
| Conditions and scripts of spoken lines | 261 | Brave New World over YUP 130, YUPDate over YUP 67 (intended) |
| Script text | 156 | YUPDate over YUP 75 (intended), Goodies over YUP 22 and over Essential Vanilla 10 |
| People, items and lists | 366 | Goodies over YUP 113, the Brave New World and YUP patch over YUPDate 34 |
| Switches on people | 38 | Vault 21's patch over Functional Post Game Ending 12, Goodies over Mojave Wildlife 10 |
| Quests | 17 | Goodies over YUP 6 |

- **Walking meshes** are the ones to watch: in such a cell people may walk through
  what the earlier mod added. The rest of both mods stays.
- **Brave New World changes 130 lines YUP changes too.** Its author recommends YUP and
  ships a patch for it, so its version is meant to win.
- **Strip Lights Region Fix** takes nothing from YUP: YUP changes the region list of 14
  of its cells, and it keeps every addition. Later mods win 1,445 of its 6,168 region
  lists, which New Vegas's hNVSE would merge. That does not matter here, as our build
  tests a region's outline and not the cells' lists. What does: our build does not
  yet let a mod widen where the game's own lights show, so it has no effect (#713).

### Which files to take

- **Brave New World:** the *Revoice Only* plugin. It gives 142 people their voice in
  their own record; the *Scripted* one does it in a script while playing.
- **Not Party Banter's Brave New World patch.** It is a full copy of the scripted
  plugin and would overwrite the rest.
- **Goodies and Essential DLC Enhancements:** Nuclear Sunset's newer editions. The
  finished builds here are of the older ones.
- **Patches, in this order,** after everything else: they are the last lines of the
  [order file](fo4_own_modlist_order.txt), from `Extra Goodies.esp` on.

### Scripts

Every plugin of the set that carries scripts and had not been tried before was
converted and compiled: 5,680 of 5,681 scripts compile. Party Banter aside, 700 of 116,437
lines (0.6%) are left out, most of them in Essential Vanilla
Enhancements and Goodies:

- **Party Banter 2.0: its conversations never start.** They live in an array another
  script fills, which does not convert (#710). Its reactions to events do. It stays
  in the list and needs that fix.
- **Essential Vanilla Enhancements:** 300 lines, 188 of them who repairs or sells what.
- **Goodies:** 253 lines: borrowed ownership, parts shown on creatures, weapon mods on
  people's guns. The items of the four pre-order packs are not handed out.
- **3DNPC:** the companions Hope and Vincent can die where the mod protects them (#712).
- **Van Graff Overhaul:** 28 lines: the wear of a few people's gear, a hair choice.

Most of the place mods have no script at all.

## <a id="textures"></a>Texture packs compared

Counted against New Vegas's own files: 5,874 color textures (faces, menus, water and
far scenery left out) and 3,677 normal maps, which give a surface its bumps. "Sharper" is per
side, from file sizes. Read from the downloads; none seen in game for this list.

| Pack | Have it | Color | Normal | Sharper | What it is |
|---|---|---:|---:|---:|---|
| Texture Upscale Project (NVTUP) 2.0 | installed | 5,864 | 0 | 4x | the game's own pictures, enlarged; 29 GB, of which we use what our plugins ship |
| NMC, three large parts | NS | 1,347 | 1,139 | 2x | the world repainted: 522 of 794 building and street textures, 388 of 629 interiors |
| Luxor's Fallout 3 overhaul | NS | 1,399 | 1,227 | 4x | made for Fallout 3; 18 GB; strongest in clutter and clothes |
| Ojo Bueno, Ultra | NS | 184 | 162 | 4x | made for the Mojave: ground, rocks, roads, buildings |
| Sandstone Desert | NS | 93 | 77 | 5.7x | ground and rocks; 46 shared with Ojo Bueno; brings models and a plugin |
| Weapon Retexture Project | installed | 112 | 102 | 1.7x | guns |
| The packs already in the list | NS | 902 | 540 | 2 to 8x | clothes, vaults, interiors, robots, signs |

**Chosen, lowest first** (on the app's [Texture packs](../fork/fo4_gui.md#texture-packs)
screen a lower row wins):

1. **NVTUP** as the base, so nothing is left blurry.
2. **Ojo Bueno** for the desert, which is most of what a player sees.
3. **Weapon Retexture Project.**
4. The list's single packs.

- **NMC** stays out: it adds bumps NVTUP lacks, but it is only 2x, has its own
  grittier look, and would hide NVTUP in 1,347 places.
- **Luxor** and **Sandstone Desert** stay out: the first adds only pictures made for another
  game, the second repeats Ojo Bueno.
- **Nothing more has to be downloaded.** The one gap left is sharper normal maps.
- **Cost:** NVTUP alone took up to 821 MB of video memory in the heaviest part of the
  Mojave ([measured earlier](../fork/fo4_texture_upscale_plan.md#packs)). A shared list
  should offer a lighter choice.
- Packs reach the textures of the game and its DLC. A mod's own textures stay as they are.

## <a id="batches"></a>Building it

1. **Base and what was built before:** YUP, YUPDate, Placement Fixes, Landscape
   Disposition Fix, Monorail Track Fix, Physics Sounds, New Vegas Mesh Improvement,
   Essential Vanilla and DLC Enhancements, Someguy Series, Agua Fria, Sunshine, The
   Living Desert, Better Brotherhood, Goodies, Autumn Leaves, Bounties II and III,
   Russell, NVWillow. Of these, the fixes, Essential Vanilla and the newer Goodies
   and DLC Enhancements have no build yet.
2. **Quests and people:** Functional Post Game Ending, Bounties I LE, Killer LE, Dry
   Wells, Zion Trail, Uncanny Valley, Into the Deep, Race to the Bottom, 3DNPC,
   Mr. House Assassins, Great Khans, Fiends, A World of Pain, Brave New World.
3. **Places, world, radio and the small rule mods,** then the patches, and **The Long 15 last** (74,098
   records). Play the Strip early here: Simple Open Strip moves people and doors
   that main quests use.

## <a id="out"></a>Out, by reason

| Reason | Entries |
|---|---:|
| About Fallout 3, or only works with Tale of Two Wastelands | 199 |
| Joins two mods: looked at again once the set is chosen | 195 |
| The list's own merged patch or settings | 149 |
| Menus and HUD: Fallout 4's are separate | 114 |
| A script extender plugin (DLL) for New Vegas | 97 |
| New Vegas animations: Fallout 4 people and guns use their own | 64 |
| A small fix for New Vegas's engine, menus or models; not looked at one by one | 56 |
| Far scenery: the converter makes its own | 43 |
| Hotkeys, menus, start options or settings | 36 |
| Shaders, screen effects or glow made for New Vegas's renderer | 28 |
| Bodies, faces or hands: ours come from Fallout 4 and the face stage | 23 |
| Brings New Vegas animations | 20 |
| Weather, view or animation change for New Vegas's engine | 13 |
| The list author's own rebalance, tied to the rest of that list | 12 |
| Aiming, recoil, jamming or needs: Fallout 4 or our own conversion already has its version | 11 |
| Aiming, moving, throwing or menus: Fallout 4 has its own | 10 |
| Works through the Base Object Swapper plugin (DLL) | 8 |
| Makes New Vegas run faster; no use in Fallout 4 | 7 |
| Another version or an engine-speed edit of a mod already here | 7 |
| Built on its own menu wheel; the converted game already has companion orders | 7 |
| Too much of its script has no Fallout 4 command (15% or more) | 5 |

## <a id="next"></a>Next

1. ~~Sort both lists.~~ This page.
2. ~~The user cuts it down.~~
3. ~~The chosen set is checked together.~~ [The result](#check).
4. The user builds it in two or three batches.
5. Only what this list shows broken gets fixed.
