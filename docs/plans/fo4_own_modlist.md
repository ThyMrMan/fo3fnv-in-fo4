# Plan: a New Vegas modlist of our own (2026-12-28)

Status: **a first draft of the list, for the user to cut down.** Read only:
nothing was built or played for it.

**Goal.** A larger Viva New Vegas for the converted game: mods that carry over to
Fallout 4, and more of them than New Vegas's engine could hold. It may be
shared later. Then the list would name mods and versions; each player converts
their own downloads ([why](fo4_modlists.md)).

It draws on the two lists installed here: Viva New Vegas Extended (VNV) and
Nuclear Sunset (NS), 1,772 switched-on entries. Every entry, with its verdict,
reason and Nexus number, is in [fo4_own_modlist.tsv](fo4_own_modlist.tsv).

| | In | Maybe | Out |
|---|---:|---:|---:|
| VNV | 16 | 5 | 120 |
| NS | 151 | 489 | 991 |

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
memory only; *exported only* means its data was read out and no more; *not tried*
means none of these.

## <a id="in"></a>In: 75 mods

### Base: fixes and restored content (12)

| Mod | From | State | Why |
|---|---|---|---|
| Essential DLC Enhancements Merged | VNV, NS | built | the DLC tied better to the main game |
| Goodies | VNV, NS | built | cut content; its edits meet most other mods, so load order matters |
| YUP | VNV | built | the bug fix patch most other mods expect |
| YUPDate | VNV | built | newer fixes on top of YUP |
| Landscape Disposition Fix | VNV | exported only | ground and object height fixes |
| New Vegas Mesh Improvement Mod | VNV, NS | exported only | repaired models |
| Physics Sounds - Restored | NS | exported only | missing impact sounds |
| Placement Fixes | VNV | exported only | puts 2,000 floating or sunk objects right |
| Strip Lights Region Fix | VNV | exported only | the Strip seen from afar |
| Essential Vanilla Enhancements Merged | NS | not tried | the same for the main game; 40 cells and 23 records shared with Goodies |
| Home and Safehouse Tweaks | NS | not tried | crafting stations and storage in the player homes |
| Monorail Track Fix | NS | not tried | puts the monorail track right; 12 cells |

### Rules (7)

| Mod | From | State | Why |
|---|---|---|---|
| Agua Fria | VNV | built | the rebalance; JSawyer Ultimate changes the same 83 loot lists and 46 of 47 armors, so only one of the two |
| Mr. House Assassins | NS | trial passed | robots hunt you if you betray Mr. House |
| Essential Caravan Merchants | NS | not tried | one script, converts whole |
| Harder Strip Access | NS | not tried | getting into the Strip is harder |
| Novac Karma | NS | not tried | one script, converts whole |
| Primm Karma | NS | not tried | one script, converts whole |
| The Freepost Mojave Express Expansion | NS | not tried | send your goods from one Mojave Express box to another |

### Quests and people (16)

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
| 3DNPC bundle | NS | not tried | 73 voiced people, 1,936 lines; shares 14 cells with Killer |
| Party Banter 2.0 | NS | not tried | companions talk to each other: 1,729 lines |
| Race to the Bottom | NS | not tried | six named quests, 45 in all; no command the converter lacks |
| The Fiends Leave the Mojave | NS | not tried | a choice in the story now shows in the world |
| The Great Khans Stay in the Mojave | NS | not tried | a choice in the story now shows in the world |

### World and radio (10)

| Mod | From | State | Why |
|---|---|---|---|
| Sunshine On My Shoulders | VNV | built | weather and light through the day |
| The Living Desert | VNV, NS | built | travelers, patrols and changes that follow the story |
| A World of (Less) Pain | NS | trial passed | many new places to explore; no quests, 35,761 records |
| Conelrad Radio | NS | not tried | a new radio station |
| Cowboy Radio | NS | not tried | a new radio station |
| Faction Wasteland Presence | NS | not tried | patrols of the Khans, NCR, Legion, Brotherhood and Securitrons |
| Gun Runners Actually Run Guns | NS | not tried | Gun Runner caravans, workers and a new place; no command the converter lacks |
| Imperium Radio | NS | not tried | a new radio station |
| Mojave Merchants and Desert Dealers | NS | not tried | new shops with voiced people; no command the converter lacks |
| Mojave Wildlife | NS | not tried | 179 more places where the game's own creatures appear |

### Places redone (30)

| Mod | From | State | Why |
|---|---|---|---|
| Better Bases: Kings | NS | not tried | one place redone |
| Bunkers, Bases and Basements | NS | not tried | more to see and enter around the Mojave |
| Coherent Follower's Outpost | NS | not tried | one place redone |
| Cottonwood Cove: Sniper's Nest | NS | not tried | one place redone |
| Doctor's House | NS | not tried | one place redone |
| Freeside Facelift LITE | NS | not tried | Freeside; the two share 27 cells, and Nuclear Sunset runs both |
| Gun Runner's Arsenal Displayed | NS | not tried | DLC weapons on show at the Gun Runners |
| Hidden Valley Overhauled | NS | not tried | one place redone |
| Interiors Improved: Tops | NS | not tried | one place redone |
| Legion Fort Open | NS | not tried | one place redone |
| Less Empty Nellis | NS | not tried | Nellis; pick this or the other Nellis mod, they share 13 cells |
| Lime's Fort Overhaul | NS | not tried | one place redone |
| Lime's Old Mormon Fort Overhaul | NS | not tried | one place redone |
| Lived-In AIO | NS | not tried | more to see and enter around the Mojave |
| More Freeside Passages | NS | not tried | Freeside; the two share 27 cells, and Nuclear Sunset runs both |
| New Damnation (Hoover Dam) | NS | not tried | one place redone |
| New Vegas Suburban Overhaul | NS | not tried | more to see and enter around the Mojave |
| Reactive Primm | NS | not tried | one place redone |
| Simple Open Strip | NS | not tried | the Strip without its loading gates; moves 24 packages, so test it early |
| Sleep Under the Sign | NS | not tried | more to see and enter around the Mojave |
| Strip 2023 Lite | NS | not tried | a fuller Strip; needs Simple Open Strip |
| The Great DLC Interior Overhaul | NS | not tried | DLC interiors redone |
| The Mogul Mausoleum (Lucky 38) | NS | not tried | one place redone |
| The Platinum Vault | NS | not tried | one place redone |
| The Thorn - Overhauled | NS | not tried | one place redone |
| The Town of Vice (Gomorrah) | NS | not tried | one place redone |
| Van Graff Overhaul and Overcharged | NS | not tried | one place redone (Overcharged is an add-on to 1.4) |
| Vault 21 Improved | NS | not tried | one place redone |
| Vault 22 Flora Overhaul | NS | not tried | one place redone |
| Vikki and Vance Improvements | NS | not tried | one place redone |

### Looks (73 downloads)

Texture-only replacers, not tried: clothes and armor of the factions, robots, a few
creatures, vault, bunker and bathroom interiors, signs, posters and billboards.
A texture has no script or shape to go wrong, so these are the easy ones. Some
cover the same files; the check in step 3 finds those.

### Built already, in neither list

New Vegas Bounties II and III, Russell and NVWillow belong here: they are built, and
the first three use the same Someguy master.

## <a id="maybe"></a>Maybe

The ones that would change the list most:

| Mod | From | State | Why |
|---|---|---|---|
| 3DNPC - Interior Overhaul | NS | not tried | an add-on to the 3DNPC bundle |
| A Sterling Silver Reward | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| Better Mr. House Ending | NS | not tried | small story change; the list merged it into its own plugin, the original has one |
| Brave New World (BNW) | NS | not tried | new voices for 2,583 lines and 145 voice types; the last mod to change a line wins |
| Brave New World (BNW) - Hotfix | NS | not tried | new voices for 2,583 lines and 145 voice types; the last mod to change a line wins |
| Brave New World (BNW) - WAV Files | NS | not tried | new voices for 2,583 lines and 145 voice types; the last mod to change a line wins |
| Dead Money Tweaks (DMT) | NS | not tried | rebuilds Dead Money (21,774 records); changes 20 records Essential DLC Enhancements changes too |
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
| Nellis Air Force Base Lightweight Overhaul | NS | not tried | the other Nellis mod |
| Pipes - Improved Pipeline | NS | not tried | outdoor scenery |
| Point That Somewhere Else | NS | not tried | people react when you aim at them; it stops itself when the ShowOff plugin is missing |
| Sierra Madre Suite Windows | NS | not tried | glass you can see out of; many see-through layers |
| Strip - Lucky 38 - Exterior Remastered | NS | not tried | outdoor scenery |
| The Brotherhood Leaves the Mojave | NS | not tried | changes 15 records Better Brotherhood changes too: check the two together first |
| The Great Mojave Interior Overhaul (TGMIO) | NS | not tried | 74 interiors at once; repeats Vault 21 and part of the homes, so after the single places |
| Windows of the Mojave | NS | not tried | glass you can see out of; many see-through layers |
| Zion Landscape Enhanced | NS | not tried | Zion, 113 cells |

And in the table file:

- **83 rule changes:** perks, damage, loot, small scripts. Perk overhauls: at most one.
- **29 sound mods.**
- **354 looks:** 126 with new models, the gun models, single armor packs, and the
  large packs (NMC, Ojo Bueno, Luxor) of which one can be the base.

## <a id="choices"></a>Choices to make

1. **Agua Fria or JSawyer Ultimate, not both.** Both are built. All 83 loot lists
   and 46 of the 47 armors Agua Fria changes, JSawyer changes too. Agua Fria is
   in because VNV uses it.
2. **Nellis:** Less Empty Nellis or the Lightweight Overhaul.
3. **One base texture pack**, or none.
4. **The Living Desert, A World of Pain, 3DNPC and Lived-In together** make a much
   busier Mojave. Wanted?

## <a id="risks"></a>What to check as a group

- **Goodies meets almost everything.** It shares 143 cells with Functional Post Game
  Ending, 51 with Lived-In, 49 with A World of Pain and 45 with The Living Desert.
  Two mods that each place their own objects in a cell get along; two that move
  the same object, or change the same walking mesh, do not.
- **Simple Open Strip** moves people and doors that main quests use: test it early.
- The lists carry 195 entries that join two mods. Which are needed depends on the set.
- **Order of building:** what is built already first, then the ones whose trial
  passed, The Long 15 last (74,098 records).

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
| Built on its own menu wheel; the converted game already has companion orders | 7 |
| Another version or an engine-speed edit of a mod already here | 6 |
| Too much of its script has no Fallout 4 command (15% or more) | 5 |

## <a id="next"></a>Next

1. ~~Sort both lists.~~ This page.
2. The user cuts it down.
3. The chosen set is checked together: clashes, order, masters, commands with no
   conversion.
4. The user builds it in two or three batches.
5. Only what this list shows broken gets fixed.
