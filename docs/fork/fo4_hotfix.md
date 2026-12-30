# Script hotfixes between builds

**Code:** `tools/release/fo4_hotfix.py`, `tools/release/hotfix_profiles.py` (the MO2 profiles check),
`fo4_import/pipeline/script_hotfix.py` (where a hotfix goes, manifest, install, clearing),
`fo4_import/pipeline/script_versions.py` (which plugins have their own version of a script).

A whole-map build and its DLC take about an hour (66 min on 2026-11-04: the base game 29, the DLC and packs 37).
A play test finds a bug in about 20 minutes, so most of the cycle was the build. Most fixes found in play are
Papyrus: the talk opening, the script packages, reputation, quest scripts. Those can reach the game without one.

## <a id="how-it-works"></a>How it works

```bash
py -3.14 -m tools.release.fo4_hotfix                      # New Vegas, in its MO2 mod folder
py -3.14 -m tools.release.fo4_hotfix --plugin "<MO2 mods>/F3NV - Fallout New Vegas Dead Money/DeadMoney.esm"
py -3.14 -m tools.release.fo4_hotfix --dry-run            # list what would ship
```

`--plugin` takes the built plugin, wherever it was built.

1. The plugin's build stamp names its export, data, script and master folders.
2. The FNV scripts are converted as the build converts them (`build_steps.convert_scripts`), helpers and their
   Fallout 4 overrides included.
   A mod's changed master scripts get the links its last build gave them
   ([changed scripts](fo4_plugin_layout.md#changed-scripts)).
3. Each converted script is compared with its copy in the script stage, the sources the plugin's last build
   compiled (`script.stage_dir`). A script that differs ships. So does a helper the stage lacks (a new
   `F3NV_` script a changed one uses). A converted FNV script the build never compiled does not: no record runs it.
4. They compile in a [scratch folder](#scratch-folder). The new sources come first on the import path, then FO4's and F4SE's
   headers, the masters' converted scripts, then the stage for everything unchanged.
5. The `.pex` files go to `Scripts\` in the plugin's [hotfix mod](#where), replacing that plugin's earlier hotfix.
   `F3NV_Hotfix.json` there lists each plugin's files and when they shipped.
6. Other plugins' [own versions](#own-versions) of those scripts are kept, and each MO2 [profile](#profiles) that
   needs a change is named.

Each hotfix compares against the last full build, so it carries every script change since that build, not
only the newest.

A hotfix takes the machine's build lock, so it waits for a running build instead of converting into the same
folder. It refuses while Fallout 4 runs.

## <a id="scratch-folder"></a>The scratch folder is on the project's drive

A plugin that replaces its master's scripts (Broken Steel, YUP, YUPDate) compiles with that master's scripts linked
into the scratch folder. Links only work within one drive: from another, thousands of scripts were copied and each copy
was slow to open the first time. So the folder is made in the project's `temp/`, not in the system's temporary folder.
103 Broken Steel scripts over Fallout3.esm's 14,460 took 61 to 101 s with it on the other drive, 5 s on this one
([#436](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/436)).

## <a id="where"></a>Which mod a hotfix goes into

| Plugin | Hotfix mod |
|---|---|
| New Vegas and its DLC and packs | `F3NV - Hotfix` |
| Fallout 3 and its DLC | `F3NV - Fallout 3 Hotfix` |
| A converted mod | The mod's own folder name and ` Hotfix`: `F3NV - YUPDate Hotfix` |

The rule (2026-12-28, [#419](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/419)): **a hotfix sits in a mod that is
on exactly where its plugin is.** A game and its DLC always load together, so they share one. A converted mod is on
in some profiles only, so it has its own.

Before, a mod's hotfix went into its game's shared mod. Both change the same scripts under the same names, so the
mod's copy replaced the game's, and a profile without the mod ran it.

**Why not loose in the converted mod's own folder,** which would need nothing turned on in MO2:

- The game's hotfix would have to move into the game's folder too, or it would still win over the mod's.
- Four things take a folder's loose scripts for the build's: the build and the scripts replay (an unchanged script's
  `.pex` counts as compiled, so a hotfix whose fix was undone would be packed), the faces stage and an archives replay
  (they pack the loose files, then delete them), and `fo4_deploy` (it deletes loose copies of packed files).
- A loose script in a master's folder answers "does a master ship this file" differently
  (`master_files._copy_moved`), so a game hotfix would make every mod shipping that script look out of date and be
  rebuilt.

<a id="per-game"></a>**One per source game (2026-11-17).** Both games ship scripts of the same names (`TES4Polyfill`,
the `F3NV_` helpers), so one shared mod put one game's copy into the other's profile, and clearing one game's hotfix
deleted files the other had listed.

**Setup, by hand in MO2.** Turn on the game's hotfix mod and give it a higher priority than the game's and DLC's
mods. A converted mod's hotfix mod appears the first time that mod needs one: turn it on in each profile that has the
mod, above the game's hotfix mod, in the mods' load order. MO2 gives a new mod the highest priority, turned off, so mostly
only the tick is missing. Once there it stays, empty between hotfixes, so this is done once. Loose files win over BA2
archives, where the builds pack their scripts since 2026-11-11 ([main archive](fo4_pipeline.md#main-archive)); between
two loose files the higher MO2 priority wins.

## <a id="own-versions"></a>Scripts other plugins have their own version of

Without a hotfix every copy is packed, and the last loaded plugin's archive wins. A loose copy wins over all of them,
so a hotfix would hide the version of a mod that was not hotfixed. A plugin has **its own version** of a converted
script when it ships it compiled from another source than the hotfixed plugin's last build did (the two script
stages). A stage this machine does not have counts as another source.

- **A converted mod's own version is kept:** its `.pex`, as its last build has it, goes loose into that mod's hotfix
  mod (manifest entry `as built`). The tool names each and says to hotfix that mod too, which updates it. Not for a
  mod the hotfixed plugin has as a master: that one loads before it and lost anyway. A kept copy is loose too, so
  it takes along a later mod's version that differs from it (YUPDate puts back the game's text of scripts YUP changed).
- **A DLC's own version means the game's does not ship.** The two always load together, so the DLC's runs either way.
  Between two DLC the last hotfix shipped wins; no two have different versions of one script.
- **The same source** (a mod ships a master's script unchanged, to compile against its own types) takes the fix.
- **Helpers** (`TES4Polyfill`, `F3NV_...`, `CRUI_...`) are never kept: they are one release's, and an old copy breaks
  newer calls.

Kept copies follow the hotfixes: `script_hotfix.settle` runs after each hotfix over every mod, and after each build
over the mod built, so its new version replaces the kept one. A copy no hotfix needs any more is deleted.

**Measured** on the installed builds (2026-12-27, 26 plugins with scripts), scripts shipped under a name another
plugin has:

| Plugin | Other copy | Same name | Own version |
|---|---|---|---|
| YUP | FalloutNV | 3,570 | 1,643 |
| Goodies | FalloutNV | 229 | 165 |
| YUPDate | FalloutNV | 141 | 79 |
| YUPDate | YUP | 180 | 179 |
| Better Brotherhood | FalloutNV | 44 | 3 |
| Agua Fria | FalloutNV | 4 | 4 |
| The Living Desert | FalloutNV | 2 | 1 |
| YUP | the DLC and packs | 355 | 281 |
| The Mod Configuration Menu | FalloutNV | 122, all helpers | 0 |
| Gun Runners' Arsenal | FalloutNV | 10 | 10 |
| Dead Money, Old World Blues, Honest Hearts | FalloutNV | 4, 2, 1 | 3, 2, 1 |
| Broken Steel | Fallout3 | 68 | 34 |

Of the 21,350 script names of New Vegas and its DLC, the ten converted mods ship 4,293, 2,097 of them as an own
version.

**Checked** on a copy of the installed mods' archives (2026-12-27): with thousands of scripts hotfixed at once (every
fifth of each game's, and samples of Dead Money, Broken Steel, YUP and Goodies), and the hotfix mods set as the
[check](#profiles) asks, every hotfixed script in all five profiles ran the version of the last loaded plugin that has
one (3,986 scripts in the profile with the mods). Not played.

## <a id="profiles"></a>The MO2 profiles check

A hotfix ends by reading each profile's `modlist.txt` and `plugins.txt` beside the mods folder
(`hotfix_profiles.profile_faults`). For each loose script the hotfix mod that wins must be the one of the last loaded
plugin with a loose version. Each hotfix mod to turn on, move or turn off gets a line:

```
MO2 profile FNV_VNV: turn on "F3NV - YUPDate Hotfix" above "F3NV - Hotfix" (9 scripts)
```

It changes nothing in MO2. MO2 writes `modlist.txt` when it likes, so a change made there a moment ago may not show.

## What it cannot carry

- **Records.** A fix that adds or changes a record (a package input, an alias, a new property's value) needs a
  build. A script whose new property the plugin does not fill yet sees None. Scripts that check their
  properties keep the old behavior until the build lands.
- <a id="needs-a-build"></a>**Refused: a property a record would fill (2026-11-17).** A changed script that adds
  an object property with no default, or changes such a property's type, would see None until a build fills it
  from the records: a quest fragment's every value empty looks like a converter bug and sends a test run chasing
  it. So `fo4_hotfix` refuses with exit 2 and names each such property ("needs a full build"). Value properties
  (`Int`, `Float`, `Bool`, `String`, `Var` and their arrays) are the converted scripts' variables, never filled by
  a record, so they ship, as do properties with a `=` default. A `Const` value with no default is filled by a
  record (a [topic's id](fo4_pipeline.md#topic-lookup)), so it is refused too.
  One retyping ships: a link whose type goes from its object's own script to plain `Actor` or `ObjectReference`
  ([plain types](../commentary/script_convert.md#plain-reference-types)), as the form the record holds still fits.
  A script left out because a DLC has [its own version](#own-versions) refuses nothing.
- **A changed function signature.** Unchanged callers keep the compiled call they had. Papyrus binds by name at
  run time, so a call with the wrong arguments fails until the build recompiles them. A kept or left-out version is
  such a script too: hotfix every plugin that has one.
- **Saves.** Scripts only: no FormID is involved, so a save made with a hotfix carries over to the build.

## <a id="clearing"></a>Clearing

A loose hotfix script would keep winning over the build that contains its fix, and over every later fix to the
same script. So a plugin's hotfix files are cleared (`script_hotfix.clear_built`) once a build of that plugin that
**began after the hotfix shipped** is in its MO2 mod. A build begun before it lacks the fix, so the hotfix stays.
Clearing compares when the build started with the manifest's `shipped` time. Three places call it:

- a finished build (`pipeline.run`), for the hotfix mods beside its own mod folder. A build made elsewhere finds no
  hotfix mod beside it and clears nothing;
- a finished scripts replay (`pipeline.part_replay`), the same way;
- `fo4_deploy`, for the builds it copies into MO2.

It looks in **every** mod with an `F3NV_Hotfix.json`, so it clears a mod's scripts from a game's shared hotfix mod
too, where releases up to 0.29 put them, and from a mod made by hand with the `--mod` option they had. Shipping a
hotfix does the same for its own plugin, and clears whatever an installed build already holds. When two plugins list
one file, it belongs to the one that shipped last, and goes with that one.

Until 2026-12-28 only `fo4_deploy` cleared. The build chain builds straight into the mod folders and never deploys,
so the round of 2026-12-27 left 116 older scripts (78 New Vegas, 38 Fallout 3) covering its new ones
([#444](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/444)).
