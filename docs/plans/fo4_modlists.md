# Plan: converting a whole FO3/FNV modlist (2026-11-25)

Status: planned, nothing built. Builds on
[converting one mod against a built game](../fork/fo4_mod_builds.md), whose open
parts a modlist meets all at once, and on the
[load order plan](fo4_load_order.md) (mirroring the order, the conflict
report, the converter's merged patch, LOOT rules, light plugins), which this
plan uses as it stands.

**Goal.** A user points the app at the modlist they already play in New
Vegas or Fallout 3 and gets the same list in Fallout 4: each mod converted,
in the same order, switched on and off the way it was, with a clear report
of what could not come across and why. The user converts their own
installed list; nothing converted is shared, since converted mods carry
their authors' assets.

## Contents

- [What exists](#exists)
- [The input: an MO2 profile](#input)
- [Sorting mods into kinds](#kinds)
- [The output: a mirror of the source](#output)
- [Converting the list](#convert)
- [The main risk: overrides that do not stack](#stacking)
- [A large list surveyed: Nuclear Sunset](#nuclear-sunset)
- [Order](#order)
- [Open questions](#open)

## <a id="exists"></a>What exists

- **One mod folder at a time.** The app imports a mod folder
  (`fo3fnv_export --import-mod`), exports it and builds it as an add-on into
  its own `F3NV - <mod>` folder beside the game's output
  ([DLC and mods](../fork/fo4_gui.md#addons)). An asset-only mod is a pseudo-plugin
  and runs the asset stages alone.
- **MO2 profiles are read.** `core/mod_sources.py` reads an instance's
  `ModOrganizer.ini` and a profile's `modlist.txt` (`enabled_mods`: enabled,
  highest priority first). Today that serves only Fallout 4 side replacement
  lookups ([mod sources](../fork/fo4_gui.md#mod-sources)).
- **Ordering and resuming.** `build_plan --run` builds masters first and
  rebuilds only what changed ([rebuild](../fork/fo4_gui.md#rebuild)); a build stamp
  says whether each plugin finished. The developer chain's `others` step
  already rebuilds the 30 or so FNV mods in the developer's MO2 setup this
  way (`tools/release/fo4_chain.py`).
- **A queue of targets** (f3nv-0.12): the app converts several queued
  targets one after another ([queue](../fork/fo4_gui.md#queue)).
- **Light plugins** are a per-mod opt-in ([light](../fork/fo4_gui.md#light)).
- **Not built yet** ([mod builds order](../fork/fo4_mod_builds.md#order)): the census
  of overrides that only add, the master kit, the shared-file guard,
  Creation Kit steps without MO2, and mods that need other mods.

The first list to go through this is [our own](fo4_own_modlist.md), drawn from two
installed ones.

## <a id="input"></a>The input: an MO2 profile

Most FNV and FO3 lists, every Wabbajack list among them, are MO2 instances.
A profile already holds what a conversion needs:

- `modlist.txt`: which mods are on, and their priority, which settles
  loose-file conflicts;
- `plugins.txt` and `loadorder.txt`: the plugin load order;
- one folder per mod: each converts on its own.

So the entry point is **Import an MO2 profile**: pick the FNV or FO3
instance and profile; the app lists every enabled mod in priority order.

**Fallback for Vortex and hand installs:** the game's Data folder plus its
load order. That converts as one "everything else" mod: it works, but
single mods can no longer be switched off.

## <a id="kinds"></a>Sorting mods into kinds

A real list is maybe half things that cannot or should not be converted.
The first screen sorts each mod by what its folder holds and shows the
result before anything runs:

| Kind | Examples | What happens |
|---|---|---|
| Plugin mod | quest, item and NPC mods, YUP | Converted as an add-on (exists) |
| Asset replacer | texture and mesh packs | Asset-only conversion (exists) |
| Script extender plugin (DLL) | JIP LN, kNVSE, NVTF | Skipped: "needs a Fallout 4 equivalent" |
| UI mod | Vanilla UI Plus, MCM menus | Skipped: Fallout 4's interface is separate |
| Engine, ini or ENB | the 4GB patch, ENB presets | Skipped, listed |
| Merged or bashed patch | an FNVEdit merged patch, a Wrye Bash bashed patch | Skipped: the converter writes its own [merged patch](fo4_load_order.md#merged-patch) from the converted plugins |
| Body or animation replacer | body replacers, kNVSE animation packs | Later, with the [body plan](../fork/fo4_bodies_cbbe.md) |

A mod can be several kinds (a plugin with a DLL beside it): its parts are
handled each by its kind, and the report says which part was left out. The
skip report matters as much as the conversion.

## <a id="output"></a>The output: a mirror of the source

**One converted mod per source mod**, not one merged mod:

- each source mod becomes `F3NV - <mod name>`, in the same priority order,
  under an MO2 separator named after the list;
- the app writes the mods and plugins into a Fallout 4 MO2 profile in the
  source's order, as [mirroring the load order](fo4_load_order.md#mirror)
  plans (or FO4's own `plugins.txt` without MO2). This extends today's "Set
  up in MO2" (`app/mo2_setup.py`) from one target to the list.

What it buys: switching a mod off works as it did in FNV, an updated mod
rebuilds alone, and the user sees the layout they built. One merged mod
would be simpler to install, but every change would rebuild everything and
one broken mod could not be switched off.

## <a id="convert"></a>Converting the list

1. **Queue in load order.** The game and its DLC first (already required),
   then each plugin mod, masters before the mods that need them. A mod
   whose master is a mod the list turns off is reported, not built.
2. **Asset conflicts follow MO2 priority.** Each mod converts its own files,
   and the mirrored priority picks the same winner in Fallout 4 as in FNV.
   No conflict logic of our own.
3. **Resumable.** Each mod's build stamp says whether it finished, so a run
   that stops partway picks up where it left off, through `build_plan`.
4. **A per-mod report** on the Finished screen: converted, skipped and why,
   or failed with the log lines that say why.
5. **Plugin count.** Fallout 4 loads at most 254 full plugins; a large list
   plus the converted game can come close. The
   [light plugin policy](fo4_load_order.md#light) stands: full by default,
   a per-mod opt-in before the first build, plugins that only override
   light automatically. The list screen counts full plugins before
   anything runs and, near the limit, shows which mods fit as light so the
   user can opt them in.
6. **Run time.** Each mod build reads its masters' export index; many small
   builds in a row repeat that read. Measure on the reference list before
   deciding whether builds share one process.

## <a id="stacking"></a>The main risk: overrides that do not stack

In FNV many mods add to the same game record; in Fallout 4 the last one
loaded wins and the others' additions are lost. Form lists, perks,
conditions and DLC dialogue are already handled
([Part 2](../fork/fo4_mod_builds.md#stacking)). A full list meets every remaining
kind at once, so the census in Part 2 runs on a real list first: for each
kind of record the list's plugins override, how many plugins touch it and
whether they only add. Each "adds only" kind gets a mechanism like the
form-list adds. Leveled lists and the other kinds Wrye Flash merges go to
the converter's [merged patch](fo4_load_order.md#merged-patch); the
[conflict report](fo4_load_order.md#conflicts) shows what is left.

## <a id="nuclear-sunset"></a>A large list surveyed: Nuclear Sunset

A New Vegas Wabbajack list on Tale of Two Wastelands (TTW), read 2026-12-28 from
its first profile. Read only: nothing was imported, built or played.

**What it holds.** 1,663 mods switched on, 244 plugins:

| Group | Plugins | Can be converted |
|---|---:|---|
| New Vegas and its DLC alone | 139 | Now |
| Needs TTW or a mod built on it | 95 | After TTW converts ([#105](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/105)) |
| New Vegas and its DLC | 10 | Already converted |

- **872 of the 1,663 mod folders hold nothing the game reads:** the list packs
  almost every mesh, texture and voice into about 80 GB of shared archives. A
  quest mod's folder is its plugin alone (Dry Wells: 3 MB). So a list like this
  cannot be converted folder by folder. Import from the kept downloads, which
  are whole. Their plugins can differ from the list's patched ones.
- TTW, YUPTTW (its unofficial patch) and the game files are not in the list's folder and
  not in this profile's load order: the user installs them by hand.
- 250 mods carry loose script files, 227 of them without a plugin
  ([sorted below](#loose-scripts)).
- 63 of the 139 use no command the converter lacks.

**What to try first**, by how much of their scripts converts (own records;
missing: calls to commands the converter lacks, before
[#533](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/533)):

| Mod | Records | Quests | Lines | Missing calls |
|---|---:|---:|---:|---:|
| Race to the Bottom | 5,517 | 45 | 673 | 0 |
| New Vegas Killer | 3,136 | 4 | 247 | 0 |
| Dry Wells | 15,081 | 31 | 561 | 0 |
| Mr. House Assassins, MMDD, GRARG | 2,769 | 13 | 139 | 0 |
| Zion Trail | 50,179 | 32 | 464 | 0 |
| A World of Pain Revised | 35,761 | 0 | 0 | 0 |
| Uncanny Valley Research Center | 8,224 | 3 | 0 | 8 |
| Functional Post Game Ending | 5,568 | 9 | 29 | 6 |
| Into the Deep | 23,300 | 24 | 707 | 31 |
| The Long 15 | 74,098 | 185 | 6,717 | 319 |

**Trials** (2026-12-28). Each mod's records and scripts were made in memory
and every FormID they name was looked up. No plugin was written, no faces, LOD or
archives were made, nothing was played.

| Mod | References | Naming nothing | Scripts compiled |
|---|---:|---:|---:|
| A World of Pain Revised | 45,074 | 0 | 3 |
| Dry Wells Reloaded | 41,023 | 6, all on two audio markers ([#554](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/554)) | 474 |
| Functional Post Game Ending | 44,669 | 0 | 457 |
| Into the Deep | 49,153 | 0 | 635 |
| Mr. House Assassins | 973 | 0 | 14 |
| New Vegas Killer | 9,865 | 0 | 81 |
| The Long 15 | 264,111 | 1, a conversation the mod gives no lines | 3,619 |
| Uncanny Valley Research Center | 10,055 | 0 | 77 |
| Zion Trail | 103,360 | 0 | 354 |

What they turned up, each fixed in its own pull request: a mod's child world
lost its parent's map (#545), a master interior its location (#546), a mod's or
DLC's own people and factions the karma and crime rules (#550), an empty
collision shape stopped the build (#551), packages testing a race were left
out (#556), commands written by their second name did nothing (#569), a user
function lost a number it returned (#571), a script holding something in
place ran too slowly (#574), 13 script extender commands did nothing (#576), a
master's conversation named in other letter case was not found (#579), a door's
open and close scripts lost who used it (#583), collision scaled to nothing
(#585), a creature with a missing body file (#592), stray skin weights (#594), a
climate with no weather (#597), a texture swap with a missing normal map (#599),
a vendor chest with no model (#602), conditions asking whether a quest failed
(#604, needs the new `F3NV.dll`), and a conversation that another one starts
(#611). Left as leads: script-switched music (#554), a spell that only
paralyzes (#557), and two rarer extender commands (#573). Race to the Bottom's own archive is not in the downloads.

<a id="loose-scripts"></a>**Loose script files** (sorted 2026-12-28). JIP LN runs
the files in `NVSE/Plugins/Scripts` by their first letters (`gr_` as the game
starts, `ln_` on a load or a new game). A script can also take a function from a
file in `NVSE/user_defined_functions` with `CompileScript "x.gek"`. The list has
809 files: 351 of the first kind and 458 function files.

- *None uses xNVSE's newer C-like syntax.* xNVSE takes a script for it when its
  first word is `name` (`Hooks_Script.cpp`). No loose file has it, and none of the
  scripts in 811 plugins: this list's 416, 191 from three other installed lists and
  204 imported or built here. An earlier note of 73 files here was wrong, so a reader
  for that syntax is not worth writing yet.
- *We converted few of them when this was counted.* 227 of the 250 mods have no
  plugin (736 of the 809 files), and `CompileScript` had no conversion. Since
  then 217 of the 227 get a plugin made for them (#622) and `CompileScript`
  converts (#627), so the table below is from before both.

As a measure, all 809 went through the script converter as if from one plugin.
"Nothing left out" means the converted script has no note of a dropped
statement; nothing was compiled or played.

| What a file does | Files | Nothing left out |
|---|---:|---:|
| Menus, HUD, keys, settings pages | 314 | 3 |
| Models, sounds, animations, screen effects | 126 | 5 |
| Game rules, people, items, karma | 362 | 76 |
| Nothing (comments only) | 7 | 7 |

By mod: 85 touch menus and 61 only change how things look or sound beside that.
104 are game rules alone, and 31 of those convert with nothing left out. The
groups come from the words in the script, so a few files sit in the wrong one.
What the 104 miss most is `CompileScript` (102 of the 362 files), then timers
(`AuxTimerStart`), functions run every few frames (`SetGameMainLoopCallback`),
dialogue events (`SetOnDialogTopicEventHandler`) and `SetRace`.

**Not worth converting:** menu and HUD mods (Main And Pause Menus Overhaul,
JustAssortedMods, Vanilla UI Plus, Helmet Overlay) make most of the missing
calls, `SetUIFloat` and its kin. Fallout 4's interface is separate.

**Overrides that do not stack** ([the risk](#stacking)), all 234 plugins:
records changed by two or more plugins, and by three or more. Cells are left out
(9,908), as a plugin that places one object in a cell repeats its record.

| Record | Two or more | Three or more |
|---|---:|---:|
| Dialogue lines | 695 | 248 |
| Topics | 563 | 237 |
| People | 391 | 206 |
| Creatures | 301 | 175 |
| Weapons | 235 | 117 |
| Leveled item lists | 218 | 131 |
| Weapon mods | 115 | 78 |
| Recipes | 100 | 14 |

## <a id="order"></a>Order

| Step | What | Size |
|---|---|---|
| 1 | Census on a reference list (Viva New Vegas for FNV) | S |
| 2 | Read and classify a profile: a read-only screen of its mods, kinds and plan | S |
| 3 | Batch conversion through the add-on path, with the per-mod report | M |
| 4 | Write the Fallout 4 profile: mirrored folders and separator, with [load order step 1](fo4_load_order.md#order) | S |
| 5 | Fix what the census finds that only adds; the conflict report and merged patch ([load order](fo4_load_order.md#order) steps 2 and 3) | M, by its count |
| 6 | The master kit, body and animation mods | M each |

Step 2 is useful on its own: it tells a user what their list would become
before they spend hours converting it.

## <a id="open"></a>Open questions

- Which FO3 list or guide is the reference for Fallout 3?
- A shareable "recipe" (which mods, which options, no converted files) on
  top of converting one's own list: wanted, and when?
- Mods with installer options (FOMOD): MO2 already installed the chosen
  files, so the folder is what converts. Is anything lost by not reading
  the installer?
- When a source mod updates, does the app notice (the folder's files
  changed) and offer to rebuild just that mod?
