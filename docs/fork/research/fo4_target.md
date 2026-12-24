# Fallout 4 as the target for FO3 and FNV

Started 2026-10-05. The question: should FO3 and FNV convert to Fallout 4
instead of Skyrim SE, so the Fallout systems the fork rebuilds by hand in
Skyrim come from FO4's engine instead? Under that split, Morrowind and
Oblivion would stay on Skyrim. This note holds findings only. The decision and
any plan come later, and status goes in [ROADMAP.md](../ROADMAP.md).

## Contents

- [Summary](#summary)
- [What is installed](#installed)
- [What FO4 gives natively](#native)
  - [Asset overlap](#asset-overlap)
- [What FO4 still lacks](#gaps)
- [What the move throws away](#lost)
- [Existing FO4 mods for the gaps](#mods)
- [AI rules in Fallout4.exe](#ai-rules)
- [Player collision in Fallout4.exe](#player-collision)
- [How the pipeline would split](#pipeline)
- [Target formats](#formats)
- [fnv-to-fo4](#fnv-to-fo4)
- [Decisions for the user](#decisions)

## <a id="summary"></a>Summary

- **Why move.** FO4 does natively what the fork has built or planned in
  Skyrim. That covers guns, VATS, crippled limbs, radiation, terminals,
  holotapes, the Pip-Boy, power armor, crafting, companions and combat styles.
  FO4 also ships vanilla versions of most FO3/FNV creatures: deathclaw,
  radroach, mirelurk, super mutant, ghoul, brahmin and the robots.
- **What it costs: a second back end.** The pipeline has no idea of a target.
  Every converter packs TES5 subrecords by hand. About 1,135 Skyrim.esm FormID
  literals sit in 67 files.
- **What carries over:**
  - export text, the script front end (lexer, parser, AST), the record
    framing, FormID hashing, the condition-remap generator, authored navmesh
    and textures;
  - plus knowledge of the source data, which is the larger part of the past
    work.
- **What is rewritten or dropped:**
  - Rewritten: NIF output, collision, Havok, dialogue layout, LOD and every
    runtime DLL.
  - Dropped: SKSE does not port to F4SE.
- **Biggest risk: dialogue, now narrower.** FO3 and FNV list their topics.
  Vanilla FO4 offers a voiced player exactly four choices, built from scenes.
  The Extended Dialogue Interface (XDI, [mods](#mods)) lifts that limit in
  the engine:
  - any number of options, each with its own conditions;
  - full text shown;
  - a silent player, with no pause and the camera kept on the NPC;
  - Say Once.

  F4NV, Capital Wasteland and Cascadia all build on it. What's left is a
  mapping question: how FO3/FNV topics, which any NPC can say when the
  conditions match, become FO4 scenes. Spike 1 settles that.
- **Second risk, now read: the package engine is Skyrim's.** The census
  says 58 of 115 bugs came from imitating FO3 engine rules in Skyrim's AI
  ([census](https://github.com/ThyMrMan/tes4skyrim/blob/standalone/docs/fork/research/fallout_rule_census.md)). `Fallout4.exe` decides package choice,
  `EvaluatePackage`, the dialogue pause, IgnoreCrime and the failsafe warp the
  way Skyrim does, function for function ([AI rules](#ai-rules)). So the
  phase A record work carries over as design, and the phase B runtime is
  still needed, rewritten for F4SE. Two things improve: radio is native, and
  a force greet probably lasts through the conversation.
- **Missing systems have FO4 mods, but most can't be used as code.** Karma
  can be a soft dependency through its API. Reputation is closed to new
  factions. The skills framework (LevelUpMenuEx) is maintained for 1.11.240.
  Weapon condition had to be built here ([existing mods](#mods)); it was, in our F4SE plugin
  ([fo4_condition.md](../fo4_condition.md)).

## <a id="installed"></a>What is installed

Paths are relative to `C:\Program Files (x86)\Steam\steamapps\common\Fallout 4`.

| Item | Version, notes |
|---|---|
| `Fallout4.exe` | 1.11.240.0, newer than the 2024 next-gen update (1.10.980). `Fallout4.exe.unpacked.exe` sits next to it |
| `CreationKit.exe` | 1.11.240.0. `Tools\LipGen\CreationKit32.exe` handles lip generation |
| F4SE | 0.7.9. Full source is in `src\f4se-0.7.9.tar.gz`; `PluginAPI.h` is the plugin interface |
| Address Library for F4SE | **Not installed** (as of 2026-10-05; since installed, [fo4_condition.md](../fo4_condition.md#fo4-pieces)). A native plugin on 1.11 needs the 1.11-format `Data\F4SE\Plugins\version-*.bin` |
| DLC | All six, plus the HD texture pack and nine Creation Club `.esl` files |
| Tools | Archive2 1.1.0.5, Elric (`Tools\Elric\Elrich.exe`), LipGen + LIPFuzer, xWMAEncode, MaterialEditor, the 3ds Max NIF exporter, Papyrus compiler 2.8.0.4 |
| Script sources | Zipped: `Data\Scripts\Source\Base\Base.zip` (7,874 entries, with `Institute_Papyrus_Flags.flg`) plus a DLC zip each. The F4SE `.psc` files sit loose in `Data\Scripts\Source\`, outside the CK's import paths |
| References | In `references\` (gitignored). Held here: the FO4 CK wiki, FO4Edit 4.1.5f, LevelUpMenuEx. Junctions to the shared Fallout references in `tes4skyrim_main\references` ([CLAUDE.md](../../../CLAUDE.md)). xEdit's `wbDefinitionsFO4.pas` is in `references\xEdit\Core`; NifSkope 2.0.dev11, with its FO4 `nif.xml`, is in `references\NifSkope` |

The runtime is very new (August 2026). Mods and CommonLibF4 lag behind new
runtimes, so a downgrade may be needed later, as Skyrim was taken back to
1.6.1170. That decision can wait until a native plugin is
actually needed.

## <a id="native"></a>What FO4 gives natively

| FO3/FNV system | Today in Skyrim | In FO4 |
|---|---|---|
| Guns: firing, magazines, reload, iron sights, ammo | FalloutRuntime about 2.4k C++ plus about 1.9k of Havok graph patching | Native. Weapon mods become OMODs |
| VATS, kill cams | Not started | Native. Crits use a charge meter instead of FNV's chance roll; matching FNV needs a perk entry point or Papyrus |
| Limb damage, severing | Severing built but has never worked | Native conditions and dismemberment |
| Radiation | None; 22 Fallout actor values read as inert | Native `Rads`, rad resistances and hazards. FO4 rads cut max HP; FNV's sickness tiers need MGEF + Papyrus |
| Terminals, holotapes | Paged message boxes, notes as books | Native TERM and NOTE. Menu result scripts become VMAD terminal fragments |
| Pip-Boy, HUD, radio | None; radio is phase B8, Large | Native. The UI is Scaleform; FNV's XML menus don't port |
| Condition functions | About 237 functions dropped | Most exist: VATS, limb, rads |
| SPECIAL | Written, not played (rules plugin) | Native actor values |
| Perks, XP | Written / played | Native ranked chart and `Experience`. FNV's "a perk every 2 levels" pacing needs Papyrus or a menu |
| Companions | Package choice only | Native affinity, command wheel, follower state |
| Hardcore needs | None | Survival mode's `HC_ManagerScript` covers hunger, thirst, sleep and sickness and could be adapted |
| Crafting | None (RCPE) | COBJ + CMPO; RCPE maps onto COBJ |
| Power armor | Worn armor | Frame + fusion cores, or plain ARMO behind a perk gate (see [decisions](#decisions)) |
| Combat styles | Exported empty | Skyrim-lineage CSTY records |
| Creatures | Converted skeletons and behaviors | Vanilla equivalents can be reused instead of converted |

### <a id="native-records"></a>More native features, mostly record mapping

Most of these are field translations in `fo4_import`, not runtime work.
"Checked" means read in `wbDefinitionsFO4.pas` or the vanilla dump
(2026-10-05); the rest is general knowledge, still to confirm.

**Use outright:**

| FO3/FNV | FO4 | Checked |
|---|---|---|
| Lock difficulty 0–100 | REFR `XLOC` levels on the same scale: Novice 1/25, Advanced 50, Expert 75, Master 100, plus Requires Key, Requires Terminal, Barred, Chained. The lockpick minigame is FO3's | Levels ✔ |
| Terminal hacking difficulty | The same tiers on the placed terminal, with the FO3/FNV word-guess minigame | Tiers ✔; that hacking reads the terminal ref's `XLOC` is likely, not confirmed |
| FO3 skill books (+skill) | BOOK `DNAM` flag Advance Actor Value, pointing at our skill AVIFs | ✔ |
| FNV skill magazines (timed buff) | BOOK `DNAM` Add Spell (or Add Perk); a timed spell gives the buff | ✔ |
| Chems, addiction, withdrawal | ALCH Addiction + Addiction Chance; vanilla `AddictionOdds*` effects | ✔ |
| Hardcore food, water, sleep (FNV) | Survival keywords: `HC_EffectType_Hunger/Thirst/Sleep/Disease`, `HC_SustenanceType_*`, `HC_IngestedRads`, disease-risk keywords. Tag FNV consumables and let the Survival manager run them | Keywords ✔; that the manager accepts tagged FNV items needs a test |
| Rads in food, water, weather | Rads on consumables, radioactive water, radiation storms | — |
| Workbench, reloading bench, campfire | FURN `WBDT` bench types (Weapons, Armor, Alchemy for chemistry and cooking, Power Armor, Robot) + COBJ keyed to bench keywords (`WorkbenchChemlab`, `WorkbenchCooking`); FNV recipe categories map onto them | ✔ |
| Weapon mods (FNV's 3 slots) | OMOD + attach points, a superset | ✔ (above) |
| Grenades, mines, thrown weapons | Native weapon types and the grenade hotkey | — |
| Damage types (energy, fire, poison…) | DMGT records | ✔ |
| Leveled lists, "use all", encounter zones | Same record lineage (LVLI/LVLN Use All) | ✔ |
| FO3 bobbleheads | `BobbleheadKeyword` + pickup perk | Keyword ✔ |
| Quest objectives and markers | QUST objectives with alias targets, Pip-Boy log, compass | — |
| Vendors, caps, barter | Vendor factions, merchant chests, caps | — |
| Projectiles, explosions, impacts, body parts | Same lineage | — |
| Weapon and creature animations | FO4's gun animation sets by weapon type; map FNV animation types onto them rather than convert | — |

**Use with adjustment:**

- **Damage Threshold vs Damage Resistance**: FNV subtracts flat DT; FO4
  uses a DR curve with physical, energy and radiation values. No exact
  match: convert DT to DR by formula, or adjust damage through perk entry
  points. A balance decision, not a port.
- **Speech and skill checks**: FO4's speech challenge is Charisma-based and
  random; FNV's are deterministic conditions, which we already convert. Keep
  ours; borrow FO4's challenge coloring at most.
- **Criticals**: see VATS above.
- **Implants, traits**: plain perks; the menu is LevelUpMenuEx.

### <a id="asset-overlap"></a>Asset overlap: FO4 models in place of converted ones

Measured 2026-10-05: FNV's distinct display names (export) against
Fallout4.esm's editor IDs (base game only; the dump's display names are
string ids). Matched by hand, so the counts are approximate.

| Category | FNV | Direct FO4 counterpart | Near (same role, other look) | Notes |
|---|---|---|---|---|
| Weapons | 203 names, about 150 real player weapons | ~43 (~30%): 10mm, .44, laser and plasma pistol/rifle, Gatling laser, minigun, Fat Man, missile launcher, flamer, Gauss rifle, alien blaster, hunting rifle, SMG, power fist, Ripper, Shishkebab, super sledge, sledgehammer, machete, switchblade, bat, lead pipe, pool cue, tire iron, rolling pin, boxing gloves, knuckles, nail board, cane, fire-hydrant bat, frag/plasma/pulse grenades and mines, bottlecap mine | ~6–8: combat/riot shotgun, double-barrel for the caravan/single/sawed-off, combat or assault rifle for the service rifle/assault carbine, lever-action (Far Harbor) | FNV-only: 9mm, 12.7mm, .357, varmint, cowboy repeater, trail carbine, brush gun, anti-materiel, sniper rifle, grenade launchers, Laser RCW, rechargers, Plasma Defender, Multiplas, Tesla cannon, most uniques |
| Creatures | ~33 families | ~19: radscorpion, bloatfly, brahmin, deathclaw, dogs, feral and glowing ghouls, mirelurk and king, mole rat, radroach, eyebot, Mr. Handy/Gutsy, protectron, robobrain (Automatron), sentry bot, turrets, super mutant, behemoth, yao guai, alien; Nightkin as super mutants | — | Missing: gecko, cazador, nightstalker, ants, mantis, giant rat, bighorner, coyote, Securitron, spore carrier, centaur, floater, trog |
| Consumables | 188 | ~65, ~80 with the "Irradiated" variants that share a model: the chems, Stimpak, RadAway, Rad-X, Stealth Boy, blood packs, Nuka-Cola and Quantum, the pre-war foods, liquors, most creature meats | — | Missing: FNV's desert plants and its own creatures' meat |
| Armor, clothing | 356 | ~30–40 (~10%): combat, leather and metal armor and helmets, T-45d and T-51b, vault jumpsuits, radiation suit (hazmat), gas mask, glasses, tuxedo and hat, baseball cap, hard hat, Pip-Boy | ~30: pre-war outfits, lab coats, hats, merc and wastelander outfits | None for faction gear (NCR, Legion, Khans, Boomers, Powder Gang, Kings, Remnants). FO4 armor is pieces worn over clothing, FNV's whole suits, so a swap changes the item's structure |
| Architecture, landscape | — | Low: FO4's ruin and vault kits suit FO3's DC more than the Mojave | — | Adobe, desert rock and the Strip are FNV's own |
| Textures alone | — | None: FO4 textures belong to FO4 meshes and BGSM materials | — | — |

**Plan: a substitution table**, FNV form → the FO4 vanilla asset it uses,
with FNV's stats kept and FO4's model (and, for guns, animations) taken.
FO4 assets are referenced by path, never redistributed.

- **Weapons first**: an FO4 gun mesh brings its first- and third-person
  animations, reloads and OMOD attach points, the hardest assets to convert;
  FNV's three mod slots map onto that gun's OMODs.
- **Creatures and power armor next**: skeletons and behaviors come free.
- **Consumables and clutter**: a cheap win but optional; converting them is
  easy anyway.
- **Not** landscape, architecture, faction gear, faces or uniques.
- It shrinks the conversion, it does not remove it: about 60% of the weapons
  and most of the world are FNV-only.
- FO4's 10mm or laser rifle does not look like FNV's: make it a per-category
  choice (FO4 look or FNV look), not fixed.

## <a id="gaps"></a>What FO4 still lacks

These need emulation on FO4 too. Unlike Skyrim, FO4 lets a plugin define its
own actor values, and F4SE adds about 248 Papyrus functions (58 of them on
`InstanceData`).

| System | How |
|---|---|
| 13 skills | Plugin AVIFs. WEAP DNAM has an actor-value "skill" field for damage scaling. Checks become conditions on the AVIFs. The menu can come from LevelUpMenuEx ([mods](#mods)) |
| Karma, fame/infamy, reputation | Globals or AVIFs plus Papyrus and a UI. FO4 has no REPU or CHAL records. Both built as our own (2026-10-14; [standings](../fo4_pipeline.md#standings)), shown on our Pip-Boy tabs ([fo4_pipboy_tabs.md](../fo4_pipboy_tabs.md)) |
| Weapon and armor condition | No item health in FO4. Needs F4SE `InstanceData` plus extra data, or a native plugin. Built as our own ([fo4_condition.md](../fo4_condition.md)) |
| Ammo effects (AMEF) | No ammo effects; approximate with OMODs or legendary effects |
| Topic-list dialogue | XDI ([mods](#mods)) gives any number of options and a silent player. What remains is mapping FO3/FNV topics onto scenes (spike 1). Since 2026-11-11 our own menu replaces XDI ([menu plan](../fo4_dialogue_menu_plan.md#converter)) |
| FNV extras | Caravan, casino and challenges, the same as on Skyrim today |

## <a id="mods"></a>Existing FO4 mods for the gaps

Read from the Nexus pages on 2026-10-05; nothing was downloaded. Every one of
them forbids re-uploading, so none can ship inside the converter's output.
The choice is between a dependency the player installs, as Fallout: London,
F4NV and Cascadia do with LevelUpMenuEx, or our own build.

| System | Mod | State | Permissions | Use |
|---|---|---|---|---|
| Karma | [KARMA](https://www.nexusmods.com/fallout4/mods/80425) (bp42s) | 3.4.0, updated 2026-08-30; ESL-flagged ESM, no vanilla edits; soft requirement PipboyTabs | Modify with credit. Assets free with credit, except the SWF icons and the sounds (their makers' permission). No re-upload, no conversion to other games | **Soft dependency.** Its `KARM:API` script is built for other mods to call. Converted FO3/FNV scripts would raise karma through it. Its FO4-specific events (bounty hunters, vanilla quest karma) would need switching off in its MCM. If it's missing, a fallback global keeps the value |
| Reputation | [REPUTATION](https://www.nexusmods.com/fallout4/mods/79394) (bp42s) | 2.1.1, updated 2026-09-24; needs Random Encounter Framework | Modify with credit, but **no new factions by patch**: factions sit at fixed indexes, and the author adds them on request only | **Closed for this use.** NCR, Legion, the Strip families and FO3's town standings are all new factions. Build our own fame/infamy store, using its features (hit squads, gift givers, prices) as a design reference |
| Skills, tag skills, traits | [Be Exceptional](https://www.nexusmods.com/fallout4/mods/28222) (Rcollpc) | 0.97d, unsupported since 2018 | Modify with credit; assets need permission | **Reference only.** Its approach is the one to follow: 16 skills as actor values, points on level-up, skills tuned by globals and form lists, SPECIAL feeding skills |
| Level-up menu | [LevelUpMenuEx](https://www.nexusmods.com/fallout4/mods/28822) (Neanka) | F4SE plugin, kept current: updated for 1.11.240 on 2026-09-06, every runtime since 1.10 | None stated | **Was a dependency; dropped 2026-11-12** for our own level-up menu ([plan](../fo4_level_up_plan.md), [dropped](../fo4_level_up_plan.md#dropped)). It added perks, skills, traits and tag-skill menus, including FNV's skill-point formula |
| Dialogue | [Extended Dialogue Interface](https://www.nexusmods.com/fallout4/mods/27216) (reg2k, Neanka) | Updated for 1.11.240 on 2026-09-01; about 1.3M users, used by 124 mods. F4SE plugin + `DialogueMenu.swf`; source on GitHub ([reg2k/xdi](https://github.com/reg2k/xdi), C++; [Neanka/DialogueMenu](https://github.com/Neanka/DialogueMenu), AS3), but with no license and nothing pushed since 2020 | Free to use. Link to the Nexus page, but **total conversions that need a new game may bundle it**, stating the version | **Dependency, and bundling is allowed.** Details below the table |
| Script and setup framework | [Hydra](https://www.nexusmods.com/fallout4/mods/104159) (SoleVaultBoy) | 1.0.2, released 2026-04-26, updated 2026-05-03; about 46k users; F4SE plugin, needs the Address Library; old-gen, next-gen and Anniversary | Nexus: no re-upload, changes need permission; source under GPL-3.0 with modding exceptions | **Development tool now; decide when the runtime is built.** Details below the table |
| Weapon and armor condition | [Armor and Weapon Condition](https://www.nexusmods.com/fallout4/mods/96830) (MarkReal) | 2.0.2, 2025-11; about 1.9k users; needs NV Ammo Crafting and Papyrus Common Library | Changes and asset use need permission | **Build our own.** Its notes confirm the method: FO4 WEAP has no health field, so the mod drives condition from keyword multipliers in Papyrus. We have FNV's per-weapon health and damage scaling in the export, and can carry them exactly |
| Challenges | [CHALLENGES – F4NV](https://www.nexusmods.com/fallout4/mods/76347) (bp42s) | 3.0.5, 2025-07; about 193k users; nearly every FNV challenge and most challenge perks, rewards as XP and perks, a Pip-Boy DATA tab; the author says the engine does most of the condition checks. Hard requirements: PipboyTabs, Baka Framework, Garden of Eden | No re-upload, no conversion. Author notes: "all of the scripts and records are fair game", except re-uploading an edited standalone version with different challenges; the `.swf` art needs its artists' permission | **Reference, not a dependency** (three extra F4SE plugins). Build our own from FNV's CHAL records in the export, borrowing its design and, with credit, its scripts and records |
| Pip-Boy pages | [PipboyTabs](https://www.nexusmods.com/fallout4/mods/29568) (Neanka) | Updated for 1.11.240 on 2026-09-06; F4SE plugin; custom Pip-Boy pages tracking any actor value or global. LevelUpMenuEx fills a skills tab in it automatically; KARMA lists it as a soft requirement | None stated | **Candidate dependency, behind our API with a fallback**: one UI for skills, karma, fame/infamy and challenges. Same single maintainer as LevelUpMenuEx |
| Papyrus extras | [Baka Framework](https://www.nexusmods.com/fallout4/mods/43627) (shad0wshayd3) | 5.0.0, 2026-09-22; small: editor IDs at runtime, `StringUtil`, Pip-Boy light and radiation events, a crafting Story Manager fix | Upload, modify and convert with credit; source GPLv3 | **Only if a piece is needed**; mostly overlaps Hydra. Liberal enough to bundle |
| Papyrus extras | [Garden of Eden PSE](https://www.nexusmods.com/fallout4/mods/74160) (LarannKiar) | 23.6, 2026-09-06; 1,150+ native functions | No re-upload; modifying needs permission; no conversion (legacy ≤19.7 is MIT) | **Avoid**: overlaps Hydra (about 2,800 functions) with the most restrictive terms of the set |

F4NV, the "Fallout 4: New Vegas" project CHALLENGES is part of, brings FNV
into FO4 by hand. Its challenge, karma and reputation choices are tested
answers to the same problems, worth checking before designing ours.

**How XDI works** (its modders' guide, Nexus article 552):

- A scene opts in by carrying the XDI keyword. A plugin can name its own
  keyword (1.2.0).
- Player options are written into the usual four response categories. The
  category no longer matters, and each category may hold any number of
  options.
- Every player line and NPC response keeps its conditions.
- A player line can have several NPC responses (a skill check's pass and
  fail). They pair by position, padded with empty options.
- Each response can link to its own scene phase or scene.
- Option cues: a question icon for lines that don't advance the
  conversation, a door icon for lines that end it.
- Vanilla FO4 dialogue is left alone.

For the converter, that means:

- FNV's `INFO` flags map almost directly: Say Once, Goodbye (the door icon),
  and info-only lines (the question icon).
- A topic list becomes one XDI player-dialogue action per phase.
- What still needs designing:
  - FO3/FNV topics belong to quests and can be spoken by any NPC whose
    conditions pass, while FO4 scenes are built around quest aliases;
  - Add Topic and the greeting that opens a talk;
  - looping back to the topic list after an answer.

**What Hydra offers** (its Nexus page, read 2026-10-05):

| Feature | Use to us |
|---|---|
| Editor IDs kept at runtime | Now: console and scripts can find plugin forms by name during play-tests |
| Papyrus linkage logging | Now: catches scripts and structs with broken links (spike 3) |
| Requirements Runner: a JSON file declares game version, F4SE version, plugins and DLLs; a mismatch warns on the main menu | Setup: names a missing or wrong-version dependency (XDI, LevelUpMenuEx) instead of failing silently |
| About 2,800 Papyrus functions: hash maps and sets, strings and regex, files and JSON, 64-bit numbers, form and engine accessors | Later: much of what converted FO3/FNV scripts and NVSE/JIP commands need, which vanilla Papyrus lacks |
| Script Object Runner: binds a script to a form at load, no dummy quest | Later: a home for the karma, reputation and item-condition logic |
| Menus and Misc Stats runners: load custom SWF menus; add Pip-Boy stats | Later: our own menus; Karma, Fame/Infamy and FNV's statistics on the stats page |
| Translations runner | Later: FO3/FNV text in other languages without editing STRINGS files |
| Engine patches: preload scripts; speed up native calls (experimental, off by default) | Neither needed. 1.0.2 already pulled part of the speed-up for changing script behavior |

**Against requiring it now:** it is one author's project, two weeks old at
1.0.2, and the speed-up patch has already changed behavior once. It keeps its
place in the `Spike` profile for logging, and disabling it is the first step
when a test result looks odd. Decided when the runtime is built (policy:
behind our API, with a fallback).

### <a id="dependency-policy"></a>Dependency or our own build

Proposed 2026-10-05; rows decided since say so. The split runs on what a mod's value
is:

- **Content mods** (Karma, Reputation, Weapon Condition) are mostly Papyrus
  and records. Their value is the design, and reading them gets that, so
  depending on them costs more than it saves.
- **Engine and UI frameworks** (XDI, LevelUpMenuEx) do their hard work in
  F4SE hooks and Scaleform movies. A design reference doesn't replace that.

**What a required dependency costs:**

1. **Setup without hand work.**
   Nexus files can't be fetched automatically for most users, and these
   authors forbid re-uploading. Each dependency is a manual download outside
   the converter, and the portable package can't be self-contained. XDI is
   the exception: total conversions may bundle it.
2. **The runtime gate.** An F4SE plugin is built for one exe version. After a
   game patch, players wait for the author. If the author stops, the
   converted games are pinned to an old runtime or need a rushed
   replacement. LevelUpMenuEx and XDI's menu both come from one person
   (Neanka).
3. **Control over behavior and bugs.**
   - We can't fix their code: LevelUpMenuEx states no permissions, and XDI's
     source has no license.
   - Our rules have to fit their extension points: FO3's perk every level
     against FNV's every two, different skill sets, and rules keyed on the
     character's starting world.
   - A fault inside their DLL is a black box to our disassembly and flight
     recorder.
4. **Saves.** Saves hold their forms and state. Uninstalling one, or a
   version that changes its data, can break a save, and the FormID-stability
   rules can't cover forms we don't own.
5. **Conflicts and support.** XDI replaces `DialogueMenu.swf` and
   LevelUpMenuEx the level-up menu, so other mods touching either conflict.
   Every report starts with "ours or theirs?".

**What building our own costs:**

- An F4SE plugin needs the 1.11 Address Library (not installed) and new
  addresses after each patch.
- Menus mean Scaleform/AS3 authoring, with no FO4 UI tooling here yet.
- We take on the per-patch update work the author does today.

F4SE itself is already accepted as a dependency, as SKSE and the Address
Library are for Skyrim. The question is how many more to add.

**The middle path: a dependency we can swap out.**

- Converted scripts call our own small API script, and only that script
  talks to the outside mod.
- When the mod is missing, the API falls back to something simple, such as
  the message-box level-up the Skyrim rules plugin uses.
- Replacing or dropping the dependency then touches one script, and the game
  still runs without it.

| Mod | Proposed | Why |
|---|---|---|
| XDI | Replaced 2026-11-11 by our own menu, now Cleanroom UI's ([converter switch](../fo4_dialogue_menu_plan.md#converter)); the install check flags XDI as a conflict | Was: engine-level; bundling allowed |
| LevelUpMenuEx | Replaced by our own menu ([dropped](../fo4_level_up_plan.md#dropped)) | Engine + UI work, but a single maintainer. Pacing can differ per character; the skill and perk lists can't ([read](#levelupmenuex)) |
| KARMA | Our own, borrowing its design | Papyrus-only, cheap to reproduce; its API would add a manual install for little gain |
| REPUTATION | Our own | Closed to new factions |
| Armor and Weapon Condition | Our own | Restrictive permissions; FNV's own per-weapon health is better data |
| Hydra | Development tool; decide when the runtime is built | Large Papyrus library and setup checks, but brand new with one maintainer ([above](#mods)) |
| CHALLENGES | Our own, from FNV's CHAL records, borrowing its design | Three extra F4SE plugins as hard requirements; its author allows reusing its scripts and records |
| PipboyTabs | Dropped 2026-10-23 | Our F4SE plugin draws the SKILLS, REPUTATION and KARMA tabs ([fo4_pipboy_tabs.md](../fo4_pipboy_tabs.md)) |
| Baka Framework | Only if one of its pieces is needed | Small and liberally licensed, but mostly covered by Hydra |
| Garden of Eden PSE | Yes (decision 7, 2026-10-07) | Proposed No (overlaps Hydra; restrictive terms), then taken for its natives |

### <a id="levelupmenuex"></a>LevelUpMenuEx, read

Read 2026-10-05 from the copy in
`references\LevelUpMenuEx` (`PRKF.dll`, built
2026-09-06, the 1.11.240 release), from its Papyrus source
`Scripts\Source\User\PRKF\PRKF.psc`, its INI and MCM files, and the DLL's
strings and INI loader. It finds the game's functions by signature scan, not
the Address Library.

**What it does:**

| Piece | How |
|---|---|
| Config | Every `Data\PRKF\*.ini` is read once at load: `disableVanillaPerks`, `overrideMaxSkillsValue` (last file wins), `PerksList` and `SkillsList` (each names a FormList), `PPPerLevel` and `SPPerLevel` (summed across files) |
| Perks | Entries of each `PerksList` FormList, checked to be PERKs and **copied into a fixed array at load**. The menu groups them by SPECIAL or "Non SPECIAL" and shows level and condition requirements. An "ineligible" filter shows or hides perks that fail their conditions (MCM default: show) |
| Skills | Entries of each `SkillsList` FormList, checked to be AVIFs and copied the same way. Spending skill points raises the actor value's base, up to `overrideMaxSkillsValue` |
| Points | Its own perk-point (PP) and skill-point (SP) counters, saved in the F4SE co-save. On each level-up it adds the INI's per-level amounts. It also hooks the game's own perk-point grant |
| Papyrus | `AddPP`, `AddSP`, `GetPP`, `GetSP`, `UpdateMenu`, `OpenMenu` |
| Traits | `OpenTraitsMenuFL(list, count, allowCloseWithoutSpending)`: pick N perks from a FormList, optionally none, as FNV's traits are |
| Tag skills | `OpenTagSkillsMenu(count, bonus, allowRetag)`, plus `AddTagSkillAV`, `RemoveTagSkillAV`, `IsTagSkillAV`. A tag adds the bonus to the skill's base value. Events `PRKF::TagSkills::Tagged`, `UnTagged` and `Finish` |
| Other | It replaces `Interface\LevelUpMenu.swf`. It takes a messaging interface for other F4SE plugins (`PRKFAddDataMessage`) |

**FO3 against FNV:**

- **Pacing works per character.** Set `PPPerLevel` and `SPPerLevel` to 0 and
  have our level-up script call `AddSP` with the character's world's
  formula: FO3's 10 + INT, or FNV's 10 + INT/2. FO3's perk every level and
  FNV's every two need `AddPP`. Not checked: whether `AddPP` takes a
  negative number, or whether the game's own point should be withheld in
  some other way.
- **Chargen works for both.** Tag three skills with a +15 bonus: call
  `OpenTagSkillsMenu(3, 15, false)` for both games. FNV traits: call
  `OpenTraitsMenuFL(traits, 2, true)`. For FO3, skip the traits call.
- **The lists can't differ per character.** They are fixed when the game
  loads, so a profile holding both FO3 and FNV shows the union of skills.
  FO3 has Small Guns and Big Guns; FNV has Guns and Survival. The other
  eleven are shared, so the union is 15.
  - Perks can still be gated on the character's world, through a perk
    condition on the starting-world global. They then fall under the
    "ineligible" filter, but are hidden only if the player turns
    "show ineligible" off.
  - Skills have no such filter.
- **Per-world FO4 profiles avoid the problem.** Each profile ships its own
  INI and lists through MO2. The all-Fallout profile has to accept the union,
  or share actor values (FO3's Small Guns as FNV's Guns, for example).
- **Not provided:** skill effects (damage, prices, lock and terminal levels,
  healing). Those stay ours, as perk entry points and conditions on the skill
  actor values, the way Be Exceptional does them.

**Checks before relying on it:**

1. Negative `AddPP`, or another way to skip a level's perk point.
2. Whether the menu can hide a skill.
3. That "hide ineligible" hides perks gated on the starting-world global.

None of these needs the converter. A small test plugin with
LevelUpMenuEx loaded would answer all three.

LevelUpMenuEx shipping a 1.11.240 build within a month of that runtime also
eases the downgrade question in [What is installed](#installed).

### <a id="awc"></a>Armor and Weapon Condition, read (2026-10-22)

Version 2.0.2, read for its method: its 21 scripts decompiled with
Champollion 1.3.2, and its plugin censused. Champollion's folder mode fails
on this build, so it is run once per file.

- **Per-item state:** the plugin overrides vanilla's weapons (77 WEAP) and
  armor (326 of 525 ARMO) only to add a script (VMAD). FO4 keeps a
  scripted item as its own reference, so every copy of a gun has its own
  script and its own variables. Condition is a float on that script
  (`wpnCnd`), with no engine health field.
- **Applying condition:** 101 object mods per kind
  (`AWC_WeaponConditionMod_000`…`_100`, `AWC_ArmorConditionMod_*`). Each
  time condition changes, the script attaches the mod for the rounded
  percentage to its own instance. The mod carries the damage or resistance
  change. The item's name shows it through instance naming rules. A
  condition perk added in ranks below 75 adds the rest, through perk
  entry points with conditions.
- **Wear:** the script registers for the holder's animation events.
  `weaponFire` wears guns (base 0.1 per shot, times type, action,
  automatic and ammo multipliers), `HitFrame` wears melee weapons (0.2),
  and `reloadStateEnter` adds reload wear. At 0 the weapon is unequipped
  and gets the broken mod. NPCs' guns start between per-faction bounds
  (raiders 15–75, BoS 50–100).
- **Jams and misfires:** chance rises in bands below 50 condition. A jam
  plays a hand-interrupt idle and the dry-fire sound, then forces a
  reload. It does that by reading the magazine count from the HUD
  (`UI.Get`) and setting the instance's capacity (`InstanceData.SetAmmoCapacity`),
  then restoring it on `reloadStateExit`. A hard jam attaches a defect
  mod (15 in `AWC_GunDefects`) and unequips the gun.
- **Repair:** repair kits, gun oil, lube and patch kits are potions. Their
  effect makes a manager quest send a custom event, and every scripted
  item the player holds is registered for it. The cap is
  set by FO4 perks (Gun Nut, Science, Nuclear Physicist, Blacksmith:
  40 to 100), higher at a workbench.
- **Dependencies:** F4SE (`UI.Get`, `InstanceData`, `GetAllMods`) and the
  NV Ammo Crafting plugin as a master (its gun oil and repair kits).

For us: the method fits, and every piece maps to FNV data we hold.
- Its per-category perk caps become FNV's Repair skill.
- Its invented wear rates become FNV's per-weapon health (WEAP
  health).
- Its repair kits become FNV's Weapon Repair Kit and repair from a
  same-type weapon (Jury Rigging).

Our build would add a script to converted weapons, not override vanilla's. It would still need F4SE for the instance and HUD calls, and neither call is in Hydra
([drift](../fo4_drift.md#candidates)).

### <a id="nv-ammo"></a>NV Ammo Crafting and Components, read (2026-10-22)

Its 7 scripts were decompiled the same way, and its ESM (1,351 records) was censused.

- **No new ammo:** its 16 AMMO records rename vanilla rounds and add a
  casing-chance keyword and a reuse keyword. There are no JHP, AP or hand
  loads.
- **Recipes:** 65 at the vanilla Chemistry Station (`WorkbenchChemlab`),
  under its own tabs for rounds, shotshells and breakdown, gated on Gun
  Nut. It adds 39 components; boxes, jars and powder packs open into their
  contents when picked up.
- **Breakdown:** a token item whose script asks how many (All, 10, 1),
  then gives a leveled list per round.
- **Casings after firing:** a player-alias script on `weaponFire` finds
  the fired ammo through F4SE's instance data, then the casing by index in
  two matched form lists. The chance is invented: fire mode × the ammo's
  keyword × indoors × light, halved by Hand Loader. A script on 34
  vanilla guns gives NPCs casings to loot.
- **Vendors and loot:** a start-up quest makes 216 `LeveledItem.AddForm`
  calls instead of editing vanilla lists, so it works across load orders.
- **Dependencies:** F4SE, Base Object Swapper and the four DLCs.

Ours, compared:
- Each FNV AMMO becomes an FO4 AMMO keeping name, model, value and weight
  (`consumables.py`). A gun loads its first ammo only (`equipment.py`).
- Recipes go to our own recipe menu on F4SE (`crafting.py`,
  `F3NV_RecipeMenu`), gated on FNV's skills and conditions, with a
  quantity; a multi-output recipe adds every output.

Gaps it shows:
- **Casings:** FNV authors the casing and its chance per round
  (AMMO DAT2: 52 of 92 name one, for example `Ammo10mm` gives `Case10mm`
  at 20%). Our export keeps only `DAT2.Projectile` and `ProjPerShot`, so
  that is lost. To carry it, the export would write the casing and
  chance, and a `weaponFire` alias would grant them from FNV's own
  numbers. That still needs a way to read the gun's loaded ammo (F4SE
  instance data).
- **Ammo subtypes:** FNV has 58 AMMO with 111 effect entries and 54 AMEF.
  Neither mod nor converter carries them, and JHP and AP rounds convert
  but no gun loads them.
- **Vendor stock:** runtime `AddForm` injection is a pattern to borrow if
  FNV's own vendor lists don't cover reloading supplies.

### <a id="ammo-switching"></a>Switching ammo in play: Loads of Ammo v2 and NVAS, read (2026-10-22)

**FNV:** the Ammo Type hotkey (the "up" hotkey on console) reloads with the
next round of the gun's list that the player carries. The HUD shows the
loaded type under the AP bar (strategy guide). Our build so far swaps ammo
only at the weapons workbench ([nv-ammo](../fo4_pipeline.md#nv-ammo)).

Both mods were read from their decompiled scripts (Champollion, per file,
pulled from their BA2s with `fo4_import.base.ba2`).

**Loads of Ammo v2** (2.1.3, Nexus 9057): object mods, vanilla Papyrus only.
- Each ammo type is an object mod on a hidden ammo slot. A script adds the
  slot to every weapon with one more object mod, `a0aLOADS_OMOD_Slots`.
- Switching calls `AttachModToInventoryItem(weapon, the ammo's mod)` on the
  equipped gun, then `EquipItem(the ammo)`. Both are vanilla natives, as
  is `Weapon.GetAmmo`.
- Cycling (`AmmoCyclePrimaryNext`) skips rounds the player has none of
  and wraps around, as FNV's hotkey does. It shows a message with no ammo.
- **Hotkeys need no F4SE:** they are aid items (`MGEF_Hotkey`) that the
  player puts on the Favorites wheel. Using one adds itself back and calls
  the manager's function. MCM key binds are an option on top.
- A gun's mods are re-applied when it is re-equipped (`OnItemEquipped`).
  Switching is refused while the player carries two of the same gun.
  `AttachModToInventoryItem` cannot pick which copy, so it shows
  `TooManyItems`.

**NVAS** (1.0, Nexus 73226): instance data, F4SE required.
- On the hotkey (MCM, so F4SE too) it reads the worn gun's instance with
  `InstanceData.GetAmmo` and sets the next round with
  `InstanceData.SetAmmo`.
- It then unequips and re-equips the gun.
- It needs no object mods, but its author warns that every swap is
  permanent: weapons have to be swapped back before uninstalling.
- Changing a gun that has no instance of its own edits the base weapon for
  every copy.

**For us:** Loads' method fits our build as it stands.
- The ammo session already gives each converted gun FNV's rounds as object
  mods on an attach point of our own ([nv-ammo](../fo4_pipeline.md#nv-ammo)).
  So switching in play is one script on top: `AttachModToInventoryItem`
  with the next carried round's mod, cycling the gun's FNV list in order.
- An Ammo Type hotkey as a Favorites aid item gives FNV's hotkey with no
  F4SE. The player can also bind it in MCM where MCM is installed.
- Choosing ammo in the Pip-Boy has no counterpart: Fallout 4 cannot equip
  ammo from the Pip-Boy, and neither mod offers it.
- The loaded type could show as a notification, since FO4's HUD has no slot
  for it.

## <a id="ai-rules"></a>AI rules in Fallout4.exe

Spike 4, read 2026-10-05 from `Fallout4.exe.unpacked.exe` (1.11.240, image
base `0x140000000`, RTTI intact). Addresses are RVAs. The rules and their FO3
and Skyrim readings are in [engine rules](https://github.com/ThyMrMan/tes4skyrim/blob/standalone/docs/fork/research/fallout_engine_rules.md) and
[Skyrim hooks](https://github.com/ThyMrMan/tes4skyrim/blob/standalone/docs/fork/research/skyrim_hooks.md). Functions were matched to Skyrim 1.6.1170's
by their shape and callers: the AI state clear is instruction for instruction
the same.

| Rule | FO4 | Same as |
|---|---|---|
| R1 package choice | Chooser `0xc57a20` asks, in order: the alias packages (Actor slot 91 `0xc69440` → extra `0x88`, `ExtraAliasInstanceArray`, the same type number as Skyrim), the base form's list, the template/default list (`0x654f80` → `0x65dbd0`), the AI default (`0xcf1770`), then a combat override (`0x653b50`) | **Skyrim.** Quest-gated packages on aliases still outrank the actor's own list (census R1-1), and the default list still replaces "keep the current package" |
| R1 keep the winner | `0xcf4810`, called twice by the low-process update `0xcf6620`: winner from `0xc57a20`, `cmp` with the AI's current package `[ai+0x20]`, return when equal. FO4 adds an override branch before the compare (actor `+0x2d0` bit 26, a distance test, `0xc6b8d0`) | All three |
| R2 Once Per Day | `ExtraRunOncePacks` present | Skyrim (not read further) |
| R3 periodic check | `fEvaluatePackageTimer` 15.0 | Skyrim's value (code not read) |
| R3 `EvaluatePackage` | Native `0x10f8b00` → `Actor::EvaluatePackage` `0xc695d0(actor, 0, abResetAI)`. FO4's Papyrus adds `abResetAI` (default false). The deferred call sets actor `+0x2d0` bit 16, plus bit 17 for a reset, and moves the AI's last-processed hour back one. The per-actor update `0xc63bc0` (at `0xc6427c`) then runs the immediate call. **Without a reset** it still calls `0xd39880`, the AI state clear (Skyrim's `0x713ce0`, 22 callers to Skyrim's 21), then a forced update (`0xcefe60`). Same guards as Skyrim: actor state 0, 3 or 7 (mask `0x89`) | **Skyrim.** An unchanged package restarts: the students-stand-up bug (census R3-5) carries over. The reset flag also clears the current package, so [ResetAI](../fo4_pipeline.md#reset-ai) uses it |
| R5 world pause | `DialogueMenu`'s constructor ORs `0x18800` into the menu flags (`+0x58`, F4SE `GameMenus.h`): allow saving, custom rendering, assign cursor. Not `kFlag_PausesGame` | **Skyrim**: no pause; FO4 talks happen in the world |
| R8 IgnoreCrime | Command table entry `0x2eed690`, handler `0x5d71b0` is `mov al, 1; ret` | **Skyrim**: a stub |
| R10 force greet end | `BGSProcedureForceGreet` (vtable `0x2510b00`), update slot 12 `0x72c970` → `0x719660`. Unlike Skyrim's greet step, a player greeting creates a conversation object (`proc+0x30`). The procedure is marked done (`0x757bc0`, Skyrim's `0x48f0c0` byte for byte) only when `0x718100` → `0x7183e0` reports it finished. That happens when either actor is gone, or when a timer runs out while the speaker has no dialogue extra (Actor slot 92 `0xc5c370`, extra `0x92`) | **Probably FO3**: the greet seems to last until the talk ends, not until the menu opens. **Not confirmed**; needs a play-test or a read of extra `0x92`'s writer |
| R13 player packages | `Game.SetPlayerAIDriven` present | Skyrim |
| R14 failsafe warp | `MovementPlannerAgentWarp` RTTI and the `FailSafe Warp` string (used at `0xdd5f05`); `bUseMovementBlockedPackage:General` defaults to 0 | **Skyrim**: actors still warp past a locked door (census R14-1) |
| Radio | `BGSSceneActionRadio`, `ExtraRadioData`, `ExtraRadioReceiver`, `ExtraRadioRepeater`, `PipboyRadioData`, `ForceRadioStationUpdate`, `fRadioStationFuzzyRange` | **Native**: FO3/FNV stations become FO4 radio activators and scenes, not runtime work (phase B8, Large, today) |

**What it means:**

- Moving to FO4 removes the radio work and maybe the force-greet fix (B2).
- The rest still needs a runtime, as F4SE code reading FO4's exe:
  - the R1 chooser redirect;
  - R3 not restarting an unchanged package;
  - the R8 crime drop;
  - the R14 warp refusal.

  That's phase B, with every Address Library ID found again for FO4.
- <a id="no-pause"></a>**R5 is kept as FO4 has it (decided 2026-10-05):** talks
  stay unpaused, with no DLL to freeze the world. What FNV's pause guarded is
  handled with records where it matters:
  - leaving: FNV's Tab becomes a `[Leave]` option (XDI's menu takes every key
    press, so Tab never reaches the game), and walking away ends the scene
    ([1b](../fo4_spikes.md#spike-1b));
  - combat breaking into a talk: FO4's normal behavior, accepted;
  - game time and script timers running during a talk: checked per script
    in spike 3, fixed with conditions or an "in dialogue" test where content
    counts time across a conversation.

  Since 2026-11-29 every actor outside a talk stands still while its menu
  is open (`bFreezeBystanders`, played); the talk itself runs on
  ([freeze](../fo4_talk_in_combat_plan.md#freeze)).
- The phase A record work keeps its design, because the engine rules it
  works around are the same:
  - package order;
  - hold in place;
  - shared-topic line order;
  - Once Per Day;
  - IgnoreCrime.
- **Not read:**
  - the line picker and greeting chooser (R9; FO4's `DIAL`/`INFO` follow
    Skyrim's layout, so it's likely the same);
  - nothing more of the package code: the re-pick `0xcf6620`, the periodic check
    (`0xd1b260`) and `abResetAI` are read in
    [package holds](../fo4_pipeline.md#package-holds) and below it.

## <a id="player-collision"></a>Player collision in Fallout4.exe

Read 2026-10-08 from `Fallout4.exe.unpacked.exe` (1.11.240; RVAs), to find
why FO4's player needs 141–145 units of headroom where FNV's fitted 139
([step map](../fo4_spikes.md#step-map)).

- **Who builds it.** The actor's controller setup (`0xc5f6b4`) gives the
  player a `bhkCharProxyController` (setup `bhkCharProxyControllerCinfo`,
  constructor `0x18b38e0`) and NPCs a `bhkCharRigidBodyController`. Both
  setups are filled by `0xcbfdb0(actor, setup, bUseCustomCCShapes)`.
- **Where the shape comes from.** `0x1892de0` walks the actor's loaded 3D
  (`0x189c560`): a node whose collision is on layer 30 (`0x1e`, the
  character controller layer) and is a capsule becomes the controller's
  shape (`bUseCustomCCShapes:Havok`, default 1). Vanilla `skeleton.nif`,
  `skeleton_facebones.nif` and `skeleton_female_facebones.nif` each have one:
  `CharacterBumper`'s `hknpCapsuleShape`, radius 0.1893, axis z
  0.1932–1.5785 Havok units, top 123.7 game units. Without one, the
  controller is sized from the 3D's `BSBound` (centre `+0x18`, half extents
  `+0x24`) or three constants, times the actor's scale.
- **Scaling.** The capsule is copied at the actor's scale (`0x188db20`) only
  when the actor has `ScaleCustomCharController_DO`'s keyword (`00249F53`;
  "Actors with this keyword will scale their custom character controller
  shape"); the scale is `0x4ff850`, the reference scale times the base's
  height. On `HumanRace` it does nothing for the player (played).
- **The headroom gap.** The capsule tops out at 123.7, the measured need is
  141–145: the controller needs about 17–21 more than its shape (step-up or
  contact margin; not read).
- **What it should mean.** The movement capsule is data: the skeleton's
  `CharacterBumper` capsule, shared by the player and every human NPC.
- **Played:** the three human skeletons with that capsule's top lowered 10
  units (123.7 to 113.7; loose files in an enabled mod, archive
  invalidation on, nothing in `overwrite`) still block the player at H130
  to H140. The skeleton's `BSBound` tops out at 128 (centre z 64, half
  extents 22, 14, 64). So either the capsule does not set the headroom, or
  the edited skeleton is not the one used. The capsule 60 shorter and 80
  taller changed nothing either: the player's controller does not use it.
- **The fallback.** Without a usable layer-30 capsule (the collector also
  needs the collision object's virtual `0xc8` to return something), the
  controller is a compound of three capsules (`0x189ee10` three times)
  built from the 3D's `BSBound` half extents times the actor's scale, or
  from the constants 23, 17.5, 64 (`0x25698f0`, `0x26b20b8`, `0x2929548`)
  without one, offset ±8 front and back (`0x26b20c0`, `0x29294cc`) and 1 down
  (`0x2929750`). The 3D is the actor's third-person 3D (`0x50dcc0`). The
  scale is pinned to 1.0 when the actor has default object 202's keyword
  (default object table `0x30e78e0`, entry `+0x670`) and its virtual
  `0x3f0` is false.
- **Played: the box sets the player's height.** The three human skeletons
  with only `BSBound` lowered 30 (centre z and half height 64 to 49, top 128
  to 98; two bytes per file) let the player through H130 and out of the
  mobile home in the step map and in Goodsprings. So the player's controller
  is the fallback compound, sized from the skeleton's `BSBound`, and FO4
  needs about 13–17 units of headroom over the box (128 + 13–17 = the
  measured 141–145).
- **FNV's box.** FNV's and FO3's `_male\skeleton.nif` `BBX`: centre z 66.22,
  half extents 23.10, 17.64, 66.22, top 132.44, taller than FO4's. FNV's
  player passes the home's 139 over the lip, so FNV's controller needs at
  most 6.6 over its box. A FO4 box topping out at 115 or less makes FO4's
  need (115 + 13–17 = 128–132) no more than FNV's box, so every opening
  FNV's player fits through fits FO4's.
- **Played: the box at 115** (centre z and half height 57.5) lets the
  player through H130 and out of the mobile homes. The cell spike writes
  it (`fo4_import/spike/skeleton.py`): the three skeletons read from the
  user's own `Fallout4 - Meshes.ba2`, only the box changed, so no Bethesda
  file ships. It applies to every human, FO4's own NPCs too. A runtime
  version is parked as its own mod idea:
  [dynamic collision](fo4_dynamic_collision.md).

## <a id="lost"></a>What the move throws away

- **Code that doesn't port:**
  - FalloutRuntime (guns), the Havok gun-graph patches, the Fallout half of
    the conversation director and the phase A/B package coercions;
  - plus about 10k lines of `*_falloutnv.py`, which target TES5 layouts.

  The phase A rules and census stay valid as knowledge. FO4 breaks the same
  rules Skyrim does ([AI rules](#ai-rules)), so the code that enforces them
  would be rewritten for F4SE, not dropped.
- **Cross-world play for Fallout.** An all-worlds profile could no longer hold
  Oblivion and FNV together. FO3 and FNV could still share one FO4 all-worlds
  profile. This changes the standing rule that every plan supports both
  profiles ([decisions](#decisions)).
- **Upstream mergeability for Fallout.** Upstream targets Skyrim only, so its
  Fallout fixes would stop landing in the FO4 path. The four open upstream PRs
  for FNV (#69 to #71) stay useful upstream either way.

## <a id="pipeline"></a>How the pipeline would split

Stages run `fo3fnv_export` → `record_convert` → `asset_convert` → `script_convert`.

| Layer | Fate under an FO4 target |
|---|---|
| `fo3fnv_export` (export text) | Shared unchanged. It is the only neutral layer |
| `record_convert/base/writer.py` record framing, `derive_formid` | Shared; FO4 uses form version 131, HEDR 1.0 |
| Record converters (`record_convert` about 64k lines) | A new sibling package, `fo4_import`, reading the same text. Many FO3/FNV records sit closer to FO4 than to TES5: TERM, NOTE, AMMO, PERK, LGTM, IMGS, IMAD, ECZN |
| Conditions | Regenerate `ctda_fnv_remap.py` against `wbDefinitionsFO4.pas` (generator: `tools/generators/gen_ctda_fnv_remap.py`) |
| Navmesh | FO3/FNV navmesh is authored and only repacked, so FO4 needs just a new NVNM serializer |
| NIF, materials | New writer: 20.2.0.7 / BSVER 130, BSTriShape, BSSkin, plus BGSM/BGEM per shape. pyffi can't write FO4 |
| Collision, Havok | Rewrite: hknp physics, Havok 2014. Elric can finish collision. `external/pynifly_hkx/anim_fo4.py` already reads and writes FO4 animations |
| Textures | Re-encode normal maps to BC5. FO4's `_s` is BC5 (R specular, G gloss); FNV keeps specular in the normal-map alpha |
| Archives | `BSArch -fo4` / `-fo4dds`, or Archive2 |
| Scripts | Keep the front end. Needs:<ul><li>a new emitter and row table</li><li>actor values passed as forms</li><li>VMAD for FO4</li><li>the FO4 compiler with Base.zip headers</li></ul>Compiler: FO4's own `PapyrusCompiler.exe`; the vendored `papyrus.exe` is Skyrim-only (fails on `Struct`), checked 2026-10-05 |
| FaceGen | Precomputed per NPC: run CK `-ExportFaceGenData` after the plugin is written |
| Precombines, previs | CK `-GeneratePreCombined`, `-GeneratePreVisData`, `-CompressPSG`, `-BuildCDX`. The first build can skip them and take the performance hit |
| LOD | New BTR/BTO output; FNV's prebuilt LOD can be renamed (see fnv-to-fo4) |
| Voice, lip | `.fuz` again, built with FO4's LipGen + LIPFuzer |

As built since, several rows took our own code instead of FO4's tools:
collision by our hknp writer, not Elric, and FaceGen by our own, not the
CK (both `b98daa56`); the source's `.lip` files converted
([lip format](lip_format.md)); BA2s by our own writer (`d9ad4c97`).

## <a id="formats"></a>Target formats

- **Plugin:**
  - Form version 131; HEDR 1.0 (DLC 0.95); flags ESM 0x1, localized 0x80,
    ESL 0x200. TES4 needs INCC.
  - Records FNV has that FO4 drops: ALOC, AMEF, CCRD, CDCK, CHAL, CHIP, CMNY,
    CREA, CSNO, DEHY, HAIR, HUNG, IMOD, LSCT, LVLC, MSET, PWAT, RADS, RCCT,
    RCPE, REPU, SLPD.
  - Mappings: CREA → NPC_ + RACE; LVLC → LVLN; HAIR/EYES → HDPT; IMOD → OMOD
    with attach points (weapon meshes must split into parts); RCPE → COBJ.
- **NPC_:** morph-key face data plus required FaceGen
  (`Meshes\Actors\Character\FaceGenData\FaceGeom\<plugin>\<FormID>.nif`).
- **Dialogue:** scenes with a Player Dialogue action, plus DLBR/DLVW. Quest,
  info and scene logic lives in Papyrus fragments.
- **Packages:** Skyrim-style procedure trees.
- **Papyrus:**
  - New in the language: structs, namespaces, `Var`, CustomEvent, remote
    events, Const.
  - Events: `OnUpdate` is replaced by timers; OnHit needs registration.
  - Compiled `.pex` is not compatible with Skyrim's.

## <a id="fnv-to-fo4"></a>fnv-to-fo4

[terry-haire/fnv-to-fo4](https://github.com/terry-haire/fnv-to-fo4) was
reviewed through the GitHub API, without cloning.

- **License and activity:** GPL-3, 64 stars, last push 2024-06-20, dormant.
  Issue #7 (converter hangs) is open.
- **Where the logic lives:** in two submodules.
  - A NifSkope fork (`src/spells/convert/convert.cpp`, 5.1k lines;
    BSD-style, with the additions unlicensed). It converts strips and shapes
    to BSTriShape, writes one JSON BGSM/BGEM per shape and maps Havok
    materials and layers.
  - An xEdit fork (`xEdit/Convert/*.pas`, MPL-2.0). It copies elements
    path → path, driven by CSVs (`Build/ElementConversions/`).
- **Pipeline:** BSA extract → NifSkope convert → Elric (with a loop that
  retries up to 100 times, deleting the mesh that crashed it) → Archive2 → an
  xEdit convert.
- **What it covers:**
  - Covered: meshes, worldspace, cells, landscape, placed objects, and FNV's
    prebuilt LOD renamed to BTR/BTO.
  - Not covered: actors, quests, scripts, dialogue, navmesh (deleted),
    equippable weapons/armor, texture conversion (specular dropped),
    precombines.
- **Bugs:**
  - Emittance colours are written R, B, G.
  - Specular colour is overwritten with white.
  - Landscape layers outside index -1..2 are deleted.
- **Worth taking as facts (clean-room, not code):**
  - the FO/FNV → FO4 Havok material and layer maps (`convert.cpp`
    lines 438-660);
  - the strip winding rule;
  - the shader-flag → BGSM key table (`c_material.cpp`);
  - the "alpha-blended lighting shape → effect shader unless it's a decal"
    rule;
  - LOD file naming and recentring (`lod.cpp`);
  - `__RecordConversions.csv` as a gap checklist.
- **Verdict:** reference only. The fork's own export text and record
  knowledge already go well beyond it.

## <a id="decisions"></a>Decisions for the user

1. **Profiles.** Accept that Oblivion/Morrowind and Fallout can no longer share
   one all-worlds profile, and that FO3 + FNV share an FO4 one instead.
2. **Where the work lives.** Decided 2026-10-05: a separate repo,
   [fo3fnv-in-fo4](https://github.com/ThyMrMan/fo3fnv-in-fo4) (private for
   now). It is a new repo, not a GitHub fork, carrying `standalone`'s history.
   Decided 2026-12-13: nothing merges in from the Skyrim fork or upstream any
   more, so the inherited Skyrim code comes out in steps.
3. **Freeze the Skyrim Fallout path?** What happens to Fallout work in Skyrim
   (FalloutRuntime, phase B, character rules for Fallout) while the FO4 spikes
   run. Upstream fixes already in flight (#69 to #71) are unaffected.
4. **Dependencies.** Accept or change the proposed split in
   [Dependency or our own build](#dependency-policy).
5. **Fidelity defaults.** Defaults to pick: power armor (FO4 frame vs worn),
   crits (charge vs chance), FNV's perk pacing, a voiced-player wheel vs a
   silent list UI. Decided 2026-10-07: drift toward FO4's mechanism is
   accepted and recorded ([fo4_drift.md](../fo4_drift.md)); topic dialogue
   is XDI's silent list.
6. **Character system.** Decided 2026-10-07: FNV's (and FO3's) own
   character system on LevelUpMenuEx (`PRKF`, installed with F4SE
   1.11.240), not FO4's perk chart. FNV's 13 skills stay plugin actor
   values, so the 956 FNV and 94 FO3 dialogue skill checks keep their
   meaning. LevelUpMenuEx reads `Data\PRKF\*.ini`: `SkillsList` and
   `PerksList` (form lists), `PPPerLevel`/`SPPerLevel` (whole numbers),
   `disableVanillaPerks`; its Papyrus (`PRKF:PRKF`) has `AddSP`/`AddPP`,
   `OpenTagSkillsMenu(3, 15, …)` and `OpenTraitsMenuFL(list, 2, …)`.
   FNV's 10 + Intelligence ÷ 2 skill points and a perk every 2 levels come
   from a level-up script adding the difference. Skills are spent in
   LevelUpMenuEx's menu and shown on our Pip-Boy SKILLS tab (since
   2026-10-23); the Pip-Boy keeps FO4's SPECIAL and perk pages.
7. **Garden of Eden.** Decided 2026-10-07: a dependency (F4SE plugin,
   about 1,160 Papyrus natives; headers copied into
   `references\GardenOfEden` for compiling). First use: FO3/FNV
   `SexChange` as the console's `sexchange` (`ExecuteConsoleCommandSilent`),
   which FO4 Papyrus cannot do. Taken where it removes a recorded drift or
   a polling loop, not by default: `RegisterForOnPerkPointIncrease` (a
   real level-up hook for the character rules), the native events
   (`OnActorValueChanged`, container changes, object loads, cell attach,
   hits) in place of 0.1 s GameMode polls, VATS critical charge and count
   for FNV's crit chance, current-topic and dialogue pause/stop for
   scripted lines, per-item instance data for later item conditions.
