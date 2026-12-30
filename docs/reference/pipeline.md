# The export: commands, folders and text format

How a FO3/FNV plugin gets from a game or a mod archive into `export/`, and the
shape of what lands there. The Fallout 4 build that reads it is
[fo4_pipeline.md](../fork/fo4_pipeline.md); the app that runs both is
[fo4_gui.md](../fork/fo4_gui.md). Per-tool command lines are in
[python_tools.md](python_tools.md).

## <a id="export"></a>The export command

**Code:** `fo3fnv_export/__main__.py`, `fo3fnv_export/mods.py`

```bash
py -3.14 -m fo3fnv_export -f FalloutNV.esm DeadMoney.esm   # records and archives, masters first
py -3.14 -m fo3fnv_export -f FalloutNV.esm --records-only
py -3.14 -m fo3fnv_export -f FalloutNV.esm --archives-only
py -3.14 -m fo3fnv_export -f Fallout3.esm --data-dir "<game>/Data"
py -3.14 -m fo3fnv_export --import-mod <archive|folder>    # register a mod; list its patches after it
py -3.14 -m fo3fnv_export --list-mods                      # names, and what each ships
py -3.14 -m fo3fnv_export --remove-mod <plugin>
```

The export is a pure dump: it changes nothing. It reads the plugin into one text
file per record type ([format](#text-export-format)) and unpacks the archives
beside it. Every run exports again; nothing skips it. An export waits for any
other heavy job on the machine
([queue](../commentary/performance.md#one-heavy-job-at-a-time)).

### <a id="export-record"></a>What an export was made from

**Code:** `fo4_import/pipeline/export_record.py`

An export of records ends with `_EXPORT.json` in the plugin's export folder:

- each plugin file it read, its own and its masters', by size, time and SHA-1 (over 64 MB by size and time alone);
- the identity of every function of the exporter ([code identity](../fork/fo4_plugin_layout.md#code-identity)), so an
  edited docstring is no change. `core/` is left out: it only decides how many processes run.

When one of those has changed since, the export is out of date:

- **The build plan says so,** in a line after its list, or before `--run` builds anything:
  `NewVegasBounties.esp: its export is out of date (NewVegasBounties.esp changed since); export it before its next
  build`. It changes no verdict and stops nothing: a new export with the same text needs no build, and one that differs
  only in a field the converter never reads would cost a build for nothing, so it waits for the next one.
- **The app ticks the export stage again** for that game or mod.

An export from before 2026-12-30 has no record, so nothing is said about it until it is exported again. That day the 43
exports behind the built plugins were made again in a scratch folder and compared (1 to 2 s for a DLC or mod, 6 s for a
game): 30 were the same and 13 differed, all in `ARMO.txt` alone, made before the exporter read an armor's flags right
([slotless armor](../fork/fo4_replacements.md#slotless-armor)). For ten of them only `BMDT.GeneralFlags` differed, which
the converter does not read.

A source plugin that is gone says nothing either. The build plan leaves the file out when it compares an export
folder's file names (`build_inputs.listing`), so writing it makes no built plugin stale.

### Asset-only mods are pseudo-plugins — they still take `-f`

A mod with no ESP/ESM (texture/mesh replacer, resource pack) is a legitimate
`-f` target. `--import-mod` registers it under its **mod name**, and it gets the
same `export/<name>/` layout. Only the records are skipped, as there is no plugin
to read them from (`source_paths.is_asset_only`). **Never conclude that an asset
has "no plugin to build" because no ESP references it:** check `--list-mods`
first.

### <a id="-f-takes-the-plugin"></a>🛑 A mod WITH a plugin takes the plugin, never the mod name

The mod-name form above is only for asset-only mods. A mod that ships a plugin is
exported by that plugin's filename: `-f TR_Mainland.esm`, never
`-f "Tamriel Rebuilt 25.08.12"`. A mod name used to be accepted and silently
build a plugin that does not exist. The command now refuses a name that matches
an imported mod's folder or label when the mod ships plugins, and names the
plugins to use (`source_registry.mod_plugins`).

### <a id="plugin-source-resolution"></a>Where a plugin's binary comes from

**Code:** `source_paths.resolve_plugin_path`, `fo3fnv_export/__main__.py:plugin_path`

`-f <plugin>` names a plugin, not a path. These are tried in order:

1. **An imported mod's retained binary**, `<mod folder>/_source/<plugin>`,
   written by `mod_ingest.py`.
2. **`--data-dir`**, if it holds the plugin.
3. **The plugin's home, then the first registered game folder that holds it.**
   `source_registry` records each source Data folder as `kind: "directory"`,
   and `directory_for()` maps a plugin name back to a folder. The home comes
   first so a second copy of the same name never wins by registration order;
   see [same-named plugins](../commentary/asset_convert_mod_ingest.md#same-named-plugins).
4. **The installed games' own Data folders** (`core/game_dirs.py`).

Step 2 comes before step 3 because plugin names are not unique across installs:
Tale of Two Wastelands puts its own `Fallout3.esm` (masters FalloutNV.esm and
the FNV DLCs) in the New Vegas Data folder. With the registry first, picking the
Fallout 3 folder still exported the TTW copy whenever New Vegas was registered
earlier.

<a id="game-data-path-detection"></a>
An installed game's folder comes from the Windows registry
(`source_paths.find_game_path`). A missing or broken registry never breaks an
export that names its folder.

### Which source the archives come from

An imported mod unpacks again from the archive copy kept under its `_source/`
(`mod_ingest.reingest`); anything else extracts the BSAs beside the plugin
(`bsa_extract.extract_assets_for_file`). Both fill the same
`meshes/`, `textures/`, `sound/`, `trees/` and `misc/` folders, so nothing later
knows which ran. The layout rule, nesting, precedence and path safety are in
[asset_convert_mod_ingest.md](../commentary/asset_convert_mod_ingest.md).

## Text export format

Records are delimited by `---RECORD_BEGIN---` / `---RECORD_END---`. Each line is
`KEY=VALUE`. Escapes: `\\`, `\"`, `\n`, `\r`, `\t`. `#` starts a comment.
FormIDs are 8-digit hex in load-order form. Arrays use indexed keys
(`Item[0].FormID`, `Item[0].Count`). `Signature=` carries the original TES4
record type; there are no derived or transformation fields.

```
---RECORD_BEGIN---
Signature=CREA
FormID=00000E35
EditorID=TestDeerDoe
RecordFlags=0
ParentCELL=00012345
ParentWRLD=0000003C
FULL=Deer
Model.MODL=Creatures\\Deer\\Skeleton.NIF
---RECORD_END---
```

## <a id="folder-layout"></a>Folders in `export/`

A plugin from a game's Data folder gets `export/<plugin>/`, which holds its
record dump and its assets. `output/` is laid out by
[fo4_plugin_layout.md](../fork/fo4_plugin_layout.md).

### Imported mods share ONE folder per MOD

A mod archive holding several plugins ships ONE set of meshes/textures/sound/
trees that all of them draw on. Giving each plugin its own `export/<plugin>/`
meant extracting that payload once per plugin (or hard-linking it, which is the
same bytes wearing a disguise), and left the pipeline unable to tell "these
three read the same assets" from "these three are unrelated".

So an imported mod gets one folder, named for the mod:

```
export/Tamriel Resource Pack Full 2.0/
  _source/              every plugin binary + the retained archive
  meshes/ textures/ sound/ trees/ misc/        <- SHARED payload
  TamRes.esm/           <- THIS plugin's .txt dump + per-plugin caches
  TamRes.esp/
  TamRes_LandscapeResource.esm/
```

**Three plugins in, three plugins out** — only the asset payload is shared.
Records and the converted plugin stay per plugin.

Never join a plugin name onto a root by hand. These resolvers own it:

| Need | Call |
|---|---|
| the shared assets | `source_registry.asset_root(export_dir, plugin)` |
| this plugin's records | `source_registry.record_dir(export_dir, plugin)` |
| this plugin's output | `output_layout.plugin_out_root(out_root, plugin, export_dir)` |

A plugin that is not an imported mod resolves to `<root>/<plugin>` from all
three, so the game-Data path is byte-for-byte unchanged.

#### <a id="master-resolution"></a>Masters resolve in one place

A master's export is found only through `core/plugin_masters.py`:
`masters_from_export_header` (names), `export_root`, `master_export_dir` /
`master_dir` (one master's record folder), `master_dirs` (direct masters that
exist) and `master_chain` (transitive). The script stage's own copy once joined
the master's name onto the dependent's PARENT. For `export/<Mod>/<plugin>/` that is the mod folder, so Oblivion.esm read as
absent, was skipped silently, and Morrowind_ob.esm imported as a mod lost 939
of 17,993 script compiles to `undefined identifier gold001` and similar.
`tests/test_plugin_path_resolution.py` now also flags `x.parent / name` and
`os.path.join(os.path.dirname(x), name)`.

**Removing one plugin must not delete the shared tree.** `mod_ingest.remove`
deletes the payload only when the plugin being removed is the last one
registered in its group.

#### <a id="master-index-maps"></a>A master's ids are stated in its own numbering

Each export keeps the FormIDs its plugin authored: the top byte counts through
that plugin's own master list, and its own records sit one past the end. A DLC
whose only master is the game writes its records as `01xxxxxx`; a mod that
lists the game and five DLCs names the same record `04xxxxxx`. Whoever merges
several masters' records must restate each master's ids in the dependent's
numbering first, or sibling masters overwrite each other.

`chain_index_maps(record_dir)` returns, for every transitive master, its folder
and the byte map (`master_index_map`). A master the dependent does not list
itself (a master's master) gets a slot past the dependent's own, so its records
stay distinct and the ids its lister names still resolve. Ids below `0x800`
in slot 0 are the engine's own forms and are never moved.

## <a id="run-logs"></a>Run logs

Every run the app starts writes its console output to its own file in `logs/`,
named `run-<timestamp>-<plugin>.log`, the timestamp first so a plain sort is
chronological. The newest are kept and the rest deleted. Lines are flushed as
they are written, so a run that was killed keeps its output and has no
`# Finished:` footer. `TESCONV_LOGS_DIR` moves the folder (the tests use it).
Logging never fails a conversion. See
[core_run_log.md](../commentary/core_run_log.md).

## Generated FormIDs

Every record the build *invents* gets its id from
`writer.derive_formid(site, key)`, which hashes the SOURCE record's authored
identity, so adding or removing generated records leaves every other id alone
and a save stays valid across a rebuild. Full contract:
[performance.md](../commentary/performance.md#formid-determinism--the-save-game-contract-rewritten-2026-08-17).
