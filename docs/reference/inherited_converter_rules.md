# Rules for the inherited Skyrim converter

This repo was copied from a converter that turns Oblivion, Nehrim and
Morrowind into Skyrim. These are the working rules that apply only to that
code, moved here from [CLAUDE.md](../../CLAUDE.md), which holds the rules for
every change. Read this before you:

- change `tes5_import/`, `asset_convert/`, `script_convert/` or
  `tes_runtime/` for a Skyrim target;
- change navmesh code, which both targets use ([cache](#shared-navmesh-cache));
- send a fix upstream ([rule](#upstream)).

## Contents

- [The stages](#stages)
- [Merges and upstream](#upstream)
- [Game modes](#modes)
- [Which builds a change needs](#builds)
- [The Skyrim installs](#installs)
- [Sources for a Skyrim bug](#sources)
- [Assets](#assets)
- [The shared navmesh cache](#shared-navmesh-cache)

## <a id="stages"></a>The stages

| Stage | Package | Responsibility |
|---|---|---|
| Export | `tes4_export` | Reads the source binary, dumps every record to KEY=VALUE text. **Pure dump: no transformations.** |
| Import | `tes5_import` | Reads the text, writes a binary TES5 ESM/ESP. **All TES4→TES5 transformations live here.** |
| Assets | `asset_convert` | Meshes, textures, SpeedTree, collision, sound, LOD, BSA packing |
| Scripts | `script_convert` | Source script → Papyrus |

`convert.py` runs them all: `python convert.py -f Oblivion.esm`. Commands,
caching, skipped record types, the export text format and the directory
layout: [pipeline.md](pipeline.md).

`output/Oblivion.esm` is a folder; the plugin is
`output/Oblivion.esm/Oblivion.esm`. A write failure there means you are
overwriting a folder with a file, not that a file is locked.

When restructuring `script_convert/` (new modules, moving logic between
layers), run the decision procedure in
[script_convert_architecture.md](script_convert_architecture.md) §3 and score
it with `python -m tools.script.arch_fitness --fail-on-regression`. For
ordinary fixes the edit gate is enough.

## <a id="upstream"></a>Merges and upstream

- **Nothing merges in any more** (decided 2026-12-13). This repo converts only
  to Fallout 4, and the Skyrim-only code is coming out in steps
  ([#90](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/90)). Copy a single
  fix over from the Skyrim fork or upstream when it helps Fallout 4.
- 🛑 **No heuristics in an upstream PR.** Every value must come from a record
  field, mesh data or an engine table. A measured offset, a shape rule or a
  rule that only fits the tested cases does not qualify. A fix shared across
  games is checked on Oblivion and Morrowind data too. Upstream closed
  [PR #71](https://github.com/bryantmh/tes4skyrim/pull/71) over a fixed stool
  offset and shape-rule floor flips that would break `seisland` meshes. A
  heuristic fix stays fork-only; split the clean fixes into their own PR.
- Oblivion and Nehrim are only test files: we never know what plugin the
  converter runs on.

## <a id="modes"></a>Game modes

- **Masters.** Morrowind_ob and the ESPs depend on Oblivion.esm; Nehrim and
  Oblivion are standalone. See
  [master blindness](../../CLAUDE.md#master-blindness).
- **Morrowind has two modes, and both must be tested:** authored masters
  (Morrowind, Tribunal, Bloodmoon), and Morroblivion (Morrowind_ob.esm plus
  the Morroblivion-Morrowind compat patch).
  - 🛑 **Morrowind.esm is always exported in authored mode, never Morroblivion
    mode.** An export whose `_HEADER.txt` lists `Morrowind_ob.esm` or the
    compat patch as masters is wrong: flag it; it is not the user's setup.
  - Tamriel_Data and TR_Mainland are built in Morroblivion mode. Never convert
    Tribunal.esm or Bloodmoon.esm; a TR export that demands them means the
    wrong mode was picked.
- **Use the vendored OpenMW (`external/openmw`) instead of hand-rolling what
  it already does** (e.g. `ESM::InfoOrder` for dialogue order), so our
  behavior can't drift from OpenMW's. Hand-roll only when calling it would
  make the code more complex; vendor a missing header from OpenMW's source
  first.

## <a id="builds"></a>Which builds a change needs

The user starts every build ([no builds](../../CLAUDE.md#no-builds)). Name each
stage your change touches in the report:

| Changed | Run |
|---|---|
| `tes4_export/` | `python convert.py -f <plugin> --export-only` |
| `tes5_import/` (records, navmesh, packages, dialogue) | `--import-only` |
| `script_convert/` | `--scripts-only` (compiles .psc → .pex) |
| `asset_convert/nif/nif_converter.py`, collision, skin | `--meshes-only` |
| `asset_convert/havok/` (creature skeleton, behavior, ragdoll, mesh) | `--creatures-only --only <folder>...` (folders under `meshes/creatures/`; drop `--only` for a change every creature or FNV gun needs) |
| `spt_*` | `--speedtrees-only` |
| sound conversion | `--sounds-only` |
| LOD | `tools/release/create_lod.py --worldspaces <EDID>` |
| BSA packing | `--pack-only` |

Other flags: `--extract-only`, `--prune-textures-only`, `--pack-zip-only`.

- 🛑 <a id="static-scripts-rebuild-all"></a>**A change to
  `script_convert/static_scripts/` rebuilds `--scripts-only` for EVERY
  masterless plugin with an `output/` folder** (Oblivion.esm, Nehrim.esm,
  FalloutNV.esm). Each ships the same-named `TES4Polyfill.pex`; installed
  together, one game's copy overrides the other's, so a stale copy breaks
  every game's newer calls.
- 🛑 **`-f` takes the plugin's filename, never the mod or folder name:**
  `-f TR_Mainland.esm`, not `-f "Tamriel Rebuilt 25.08.12"`. A wrong name
  builds a phantom plugin whose sidecar breaks the real one in game
  ([pipeline.md](pipeline.md#-f-takes-the-plugin)). `--list-mods` shows each
  mod's plugins.
- An asset-only mod (no ESP/ESM) is the one exception and is still a `-f`
  target: `--import-mod` registers a pseudo-plugin, so its asset stages run
  normally (`python convert.py -f "Tamriel Landscape Pack"
  --speedtrees-only`); only record stages are skipped.
- **A `--*-only` flag is a stage, not a scope:** `--lod-only` bakes every
  qualifying worldspace, masters' included. Confirm the target from the first
  output lines. Scope with `--only <names>` where a stage honors it (today:
  `--creatures-only --only rat`); for a stage that doesn't, add the scope
  before running the whole stage for one unit.
- **LOD builds only via `create_lod.py --worldspaces <EDID>`, never
  `--lod-only`.** A worldspace bakes once from its owner plus every plugin as
  an overlay. Run `--dry-run` first; the plan names owner and overlays.
- **A full `--meshes-only` rebuild is expensive** (~20,000 meshes, many
  minutes at 100% CPU). Rebuild only the meshes the change affects; if it
  touches every mesh, say so in the report.
- **Build the mesh in the plugin the user named.** A Nehrim issue rebuilds
  under `Nehrim.esm` even if a same-named mesh exists under `Oblivion.esm`.
- Loose assets in a shared Data folder belong to the masterless plugin only:
  gate on `_is_masterless`, or every expansion re-copies and re-transcodes its
  master's tree.
- `--import-only` does not regenerate scripts, so a behavioral regression
  means reading `script_convert/` diffs and running `--scripts-only`.

## <a id="installs"></a>The Skyrim installs

**Stay out of the live, heavily modded SSE install** except for its sanctioned
use. It is full of other mods' assets, so it tells you nothing about this
converter. Never inspect it to check whether changes were deployed: trust the
user's deployment statements.

| Path | Use it for | Not for |
|---|---|---|
| `...\content\app_489830\depot_489833\` (unpacked exes) | exe decompilation | assets, deployment checks |
| Oblivion / Nehrim LE install | BSA files and NIFs | anything Skyrim-side |
| The modded SSE install | Papyrus logs, reading `Skyrim.esm`, and the vanilla `.psc` sources in `Data\Source\Scripts` | everything else, especially verifying deployment |

## <a id="sources"></a>Sources for a Skyrim bug

In the order of [verifying your work](../../CLAUDE.md#verifying-your-work),
which came from 46 Skyrim bugs. The Skyrim-only
references are in the Skyrim fork's `references\`
(`D:\Coding\tes4skyrim\tes4skyrim_main\references`), not this repo's. One
missing there too must be fetched again.

- **Code that has already done the work:**
  - `skse64-master`: engine class layouts and addresses.
  - `openmw`: how Morrowind behaves.
  - `xOBSE-master`: what an Oblivion or OBSE function really does.
  - `xEdit`: `Core/` has every record type's binary layout.
  - For meshes: `nif*.xml` and the NifSkope source.
  - For behavior graphs: Haviour, Pandora and
    `skyrim-behavior-modding-guide.txt`.
- **Disassembly:**
  - Unpacked Skyrim exes in
    `C:\Program Files (x86)\Steam\steamapps\content\app_489830\depot_489833`:
    `SkyrimSE.<version>.unpacked.exe` (1.5.97, 1.6.659, 1.6.1170, 1.7.104) and
    `SkyrimVR.exe.unpacked.exe` (1.4.15). All disassemble statically (a retail
    Steam copy is encrypted); crash logs map across via the Address Library.
    **Start with 1.6.1170, the build the user plays**; use the others to
    confirm. See
    [address_library_formats.md](address_library_formats.md#two-id-generations).
  - `Oblivion.exe` in the Nehrim install, for how the source game behaved.
  - <a id="ck-is-a-source"></a>`CreationKit.exe` (Steam): not DRM-packed, and
    the best source for why a record is rejected. Asserts carry file and line;
    it keeps 1,114 Bethesda source paths, 17k diagnostic strings, and 433
    record editor dialogs the game strips. Tools: `tools/disasm/ck_srcpaths.py`,
    `ck_strref.py`, `skyrim_disasm.py --exe <ck>`. Runtime behavior still comes
    from the game exe; the CK can disagree with the game
    ([ck_vs_game_missing_objects.md](../commentary/ck_vs_game_missing_objects.md)).
    Details: [ck_exe_disassembly.md](../commentary/ck_exe_disassembly.md).
  - The live Steam process disassembles (decrypted in memory) with RVAs
    matching the running build.
- **A vanilla census:** the `Skyrim.esm` dump, the real Skyrim.esm and the
  `Skyrim Meshes` folder. Verify binary layout against both the xEdit
  definition and a real Skyrim.esm dump.
- The Oblivion/Nehrim install (`Nehrim At Fate's Edge\Data`; its drive differs
  between machines).
- <a id="ck-wiki-offline"></a>**What a Papyrus native does:**
  `SkyrimCKWiki_210522/skyrim/<Func>_-_<Script>.html`. Grep it before
  describing one; never invent semantics. Oblivion: `cs_wiki/` (.txt). Then
  UESP via `python -m tools.misc.uesp_lookup`.
- **How vanilla scripts use it:** the game's own `.psc` sources, at
  `<SSE>\Data\Source\Scripts`, the directory `find_skyrim_source_scripts()`
  (`papyrus_compile.py`) resolves and the script stage compiles against. Other
  mods' sources sit beside vanilla's there, so check a file is Bethesda's
  before calling a pattern vanilla.

## <a id="assets"></a>Assets

- Vanilla Skyrim files come via `asset_convert/sources/skyrim_assets.py`
  (cache in `export/skyrim_assets/`, else auto-extracted from the SSE BSAs via
  the registry-detected install).
- **LE assets are SSE-compatible:** never dig through SSE-format assets. BSA
  meshes are SSE-format; read them with `asset_convert/nif/sse_nif.py`
  (`read_nif` converts BSTriShape to LE NiTriShape in memory; pyffi Patch 8
  supplies the SSE read layouts). Output is always written LE (uv2=83), which
  SSE loads natively.
- **Except `.hkx`: every hkx shipped for Skyrim is 64-bit.**
  `convert_hkx_to_amd64()` is the mandatory final step.
- Never blame a bug on LE-vs-SSE mesh format differences; verify engine
  theories externally first.
- Use `nif [version].xml` for valid Skyrim NIF behavior: newer and more correct
  than pyffi 2.2.3's bundled version. Use pyffi with the clock monkey patch
  when analyzing.
- Compare the `output/` mesh against the `export/` mesh and a few similar
  Skyrim meshes.

## <a id="shared-navmesh-cache"></a>The shared navmesh cache

Navmesh generation is the slowest import stage; per-cell results are cached and
published as a GitHub Release asset.

```bash
python tools/navmesh/navmesh_cache.py verify  --plugin Oblivion.esm   # publishable?
python tools/navmesh/navmesh_cache.py install --plugin Oblivion.esm   # get the cache
python tools/navmesh/navmesh_cache_hook.py --install                  # gate pushes
python tools/navmesh/navmesh_cache_hook.py --run                      # publish manually
```

- **Never ship `collision_cache.bin`:** it holds Bethesda's Havok triangles
  keyed by asset path. Only our own `navmesh_geom_cache` pickles go in.
- Never put mtime, absolute paths, or worker counts in a cache key: they're
  machine-local, so every downloader misses.
- **The cache tag is a SHA-1 over the bytes of every `tes5_import/navmesh/*.py`**
  (`navmesh/pool.py:navmesh_geom_cache`). The experimental `lattice/` package
  feeds only its own local `navmesh_geom_cache_lattice/` and never gates a
  push. Any edit to a top-level navmesh file, whitespace included, invalidates
  everyone's cache: republish when you touch it.
  `NAVMESH_PATHS`/`NAVMESH_FUNCS` in `navmesh_cache_hook.py` gate the push; a
  function added directly below a gated one reads as a navmesh change (git's
  `-U0` hunk header names the function above an insertion). Check with
  `navmesh_cache_hook.py --check`.

Rationale and contracts:
[tes5_import_navmesh.md](../commentary/tes5_import_navmesh.md#the-shared-navmesh-cache--design-rationale).
