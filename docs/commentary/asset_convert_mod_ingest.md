# asset_convert/sources/mod_ingest.py - mod archive ingest

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/sources/bsa_extract.py`, `asset_convert/sources/mod_ingest.py`, `asset_convert/sources/source_registry.py`, `fo3fnv_export/mods.py`

A `.zip`, `.7z` or `.rar` (or a folder) of loose `Meshes\` / `Textures\`, BSAs
and plugins is a source like any game's Data folder:
`py -3.14 -m fo3fnv_export --import-mod <archive|folder>`
([commands](../reference/pipeline.md#export)). FOMOD option dialogs are not
built: an archive carrying `fomod/ModuleConfig.xml` imports its whole payload
root, which is right for every mod that does not gate files behind installer
options.

## 0. Validated against three real mod archives
<a id="0-validated-against-three-real"></a>

Checked against the archives in the user's Downloads folder. They corrected
several assumptions — this is what mods actually look like:

| Archive | Structure | What it proves |
|---|---|---|
| **Elsweyr Anequina** (399 MB) | Loose `Meshes\`, `Textures\`, `DistantLOD\` at **root** + 3 BSAs + `.esp` at root + readme folders | Root layout, **no Data folder**; loose **and** BSA together; a top-level dir (`DistantLOD`) that is neither |
| **TWMP High Rock** (70 MB) | `TWMP_HighRock\Data\` containing `.bsa` + **two** `.esp` | **Nested** Data folder; multiple plugins |
| **TWMP Skyrim** (58 MB) | `TWMP_Skyrim\Data\` containing **two** `.esp`, no assets | Nested Data; plugin-only archive |

Three archives, three layouts, and **two of three ship multiple plugins**.
Layout detection and plugin selection are the core of this feature, not edge
cases. All three are `.rar`, which drives the dependency decision in §1.

---

## 1. Dependencies — nothing may be assumed present
<a id="1-dependencies-nothing-may-be"></a>

**Requirement: end users install nothing manually, and every new dependency is
documented in the README.** Nothing may depend on 7-Zip, WinRAR, or any tool
that happens to be on a developer's machine.

### Bundle 7-Zip — the existing pattern

**`.zip`, `.7z`, and `.rar` are all handled by one bundled `7za.exe`.** This
project already ships eight executables under `external/` — `ffmpeg.exe`,
`BSArch.exe`, `hkxcmd.exe`, the MOPP bridge: binaries
committed to the repo, where absence means an incomplete checkout, not a
missing user install.

7-Zip is open source (LGPL, with the unRAR decoder under its own
extraction-only licence), redistributable, and extracts all three formats.
`ffmpeg` is already bundled on the same LGPL basis, with its `COPYING.LGPLv2.1`
committed beside it ([external/ffmpeg/](../../external/ffmpeg/)) — so this adds no new
licensing question, just another entry beside it.

**Ship `7z.exe` + `7z.dll`, NOT `7za.exe`.** Measured against 7-Zip 26.02
(2026-06-25 build) and verified by listing a real `.rar`:

| Candidate | Size | RAR support |
|---|---|---|
| `7za.exe` (standalone, from `7zXXXX-extra.7z`) | 1.27 MB | **NO** — its format list is 7z/bzip2/gzip/zip only; fails with `Cannot open the file as archive` |
| **`7z.exe` + `7z.dll`** | **2.37 MB** (0.55 + 1.82) | **YES** — Rar, Rar5, and codecs Rar1/2/3/5 |

The standalone `7za.exe` looks like the obvious pick and is the wrong one: RAR
lives in `7z.dll`, so the pair is mandatory. The two files were copied to an
isolated directory and used to list `Skyrim esp-40005-0-1.rar` correctly, so the
pair genuinely is self-contained — no registry keys, no install, no `Codecs/`
subfolder.

```
external/7zip/
  7z.exe                  # 0.55 MB — console front end
  7z.dll                  # 1.82 MB — format/codec library, INCLUDING RAR + RAR5
  License.txt             # 7-Zip LGPL + unRAR extraction-only licence
  BUILD.md                # version + provenance, matching external/ffmpeg/
```

**2.37 MB total**, which is modest next to what the repo already commits:
`hkxcmd.exe` alone is 10.0 MB, `BSArch.exe` 1.86 MB, `ffmpeg.exe` 1.05 MB.

The `.rar` support this buys is why no Python RAR wrapper is needed. Every one
of them (`rarfile`, `unrar`, `libarchive-c`, `patool`) is a *shim* that loads a
DLL or shells out to a binary it does not ship — verified by inspecting the
wheels — so each would reintroduce the exact user-install requirement this rule
forbids. Bundling the binary ourselves removes the problem instead of relocating
it.

| Format | Handler | Needs |
|---|---|---|
| `.zip` | stdlib `zipfile` (fast path), `7z.exe` fallback | nothing |
| `.7z` | bundled `7z.exe` | nothing |
| `.rar` | bundled `7z.exe` | nothing |
| `.bsa` | existing `extract_bsa()` | nothing |

Stdlib `zipfile` stays the `.zip` path because it streams members natively and
needs no subprocess. `7z.exe` is invoked with `l -slt` to list and `x` to
extract, through the existing `subprocess_flags.POPEN_FLAGS` so no console
window appears under `pythonw`.

**One consequence to respect:** `7z.exe` extracts to a directory rather than
streaming member-by-member. Extraction targets a temp dir under `export/`,
then files are routed into place, so the layout rule and `_safe_join` still
apply to every path — the archive is never trusted to write where it likes.

---

## 3. Design
<a id="3-design"></a>

### 3.1 Layout rule

Per spec, exactly two shapes:

> **If a `Data` folder exists anywhere in the archive, the payload is that
> folder's contents (however deeply nested). Otherwise the payload is the
> archive root.**

Shallowest `Data` wins, so a mod shipping `Docs\Data\` beside a real `Data\`
resolves deterministically. Equal-depth ties are reported, never guessed —
unless every tied folder is an installer sub-package, which is the case below.
**A root that is already an installed mod wins over any `Data` below it:** a
plugin or `.bsa` at the top, or a top-level `meshes`, `textures`, `sound`,
`music` or `trees`. A mod manager's folder looks like that when the download
also carried options in `<option>/Data` folders; two of about 200 Fallout 3
downloads did, and the importer read an option instead of the installed files.
Everything outside the payload root is ignored — readmes, screenshots,
Elsweyr's `00 …ReadMe-Quests-Guide\`.

#### <a id="payload-roots"></a>BAIN sub-packages

A BAIN "complex" package has no folder named `Data` at all. It ships each
installable option in its own top-level folder, and the installer merges the
ones the user picks:

    00 Data Files\                  meshes, textures, icons, sound...
    01 Data Files - Normal Maps\    textures

**The numeric prefixes are cosmetic.** Wrye Bash never parses them — it sorts
sub-packages by name and nothing more. The real rule is structural, taken from
`Installer._reset_cache` in Wrye Bash's `Mopy/bash/bosh/bain.py`:

* **Type 1 (simple)** — a loose file of an installable type at the archive
  root, or a top-level folder that is itself a recognised data dir. The payload
  is the archive root and there are no sub-packages. This check WINS: one loose
  `.esp` at the root demotes the whole archive.
* **Type 2 (complex)** — otherwise, every top-level folder whose own second
  level is a recognised data dir, or which holds a top-level installable file.
  All of them are payload roots.

`DATA_DIRS` is Wrye Bash's `GameInfo.Bain.data_dirs`, the union of its Oblivion
and Morrowind sets, so this works for both games.

One deliberate divergence: Wrye Bash also accepts a docs-only folder as a
sub-package, because it skips the docs afterwards. We drop docs outright, so a
`ReadMe-Quests-Guide\` folder that qualified here would install as an empty
sub-package — `_is_subpackage` requires a real asset or plugin.

Because several roots can be active, `payload_root` is a LIST; a single `Data`
folder is the one-element case, `[]` means the archive root, and an ordinary
equal-depth `Data` tie is still reported as ambiguous rather than merged.

Measured on Tamriel Data (HD) (2.3 GB, 46,864 files): with the old exact-`Data`
rule no root matched and the whole tree landed in `misc/00 Data Files/…`, where
no asset stage could see it. Now it reads as 30,930 meshes, 9,246 textures,
1,565 sound, 5,122 misc.

#### <a id="several-downloads"></a>One mod in several downloads

A patch or cleaned plugin that installs over a main file is part of the same
mod, so all of them go into one import, in install order:

    py -3.14 -m fo3fnv_export --import-mod <main file> <patch> [<patch> ...]

`ingest_stack` unpacks each by its own layout, lays them over each other file by
file (a later one wins), and imports the result as one mod named for the first.
The entry's `stacked` lists the downloads; importing again reads them from there,
so they have to stay where they were. In a Fallout 3 collection of about 200
downloads, 30 plugins came in two or more downloads of which some held no
assets: importing those alone gives a mod without its meshes.

#### <a id="same-named-mods"></a>Two mods with one name

A mod's export folder is named for the mod. When that name is taken by a mod
with plugins and none of them is in the new one, the new one is called
`<name> (<first plugin>)` (`own_label`): the New Vegas mod Goodies
(`Goodies.esp`) and the Fallout 3 mod Goodies (`Goodies.esm`) would otherwise
write over each other's meshes. A mod sharing a plugin with the folder is an
update of it and keeps the name.

#### <a id="script-mods"></a>Mods with only script files

JIP LN runs every `NVSE\Plugins\Scripts\gr_*.txt`, `ln_*.txt` and `gl_*.txt`
it finds, so a New Vegas mod can be nothing but such files. In the Nuclear
Sunset modlist 227 of the 250 mods with loose scripts have no plugin. The
import gives such a mod one (`script_mods`): `<mod name>.esp` in its `_source/`,
a header with no records. The export, the script conversion and the build then
treat it as any other mod, and its scripts go into the
[ScriptRunner quest](../fork/nvse_script_language.md).

Its masters are `FalloutNV.esm` and each DLC whose own EditorIDs the scripts
name, read from the DLC's export, so the DLC have to be exported before the mod
is imported. Names shorter than four letters are not counted: Old World Blues has
a record called `1` and one called `z`. A DLC that is no master is not needed to
play the mod, and what the scripts call by the name of another mod stays out, as
it does for a mod with a plugin.

Of those 227 mods 217 get a plugin, and 2 are assets with functions for another
mod. The other 8 are right to be refused: four
are hidden in Mod Organizer (`nvse.mohidden`), and four hold only functions or
settings laid over another mod, with which they have to be imported
([one mod in several downloads](#several-downloads)). A plugin in the `optional`
folder of a Mod Organizer mod (its folder holds a `meta.ini`) is switched off
there, and the import passes it over: 7 of the 227 have one.

An add-on of only scripts that has the same name as an imported mod with a
plugin is called `<name> (scripts)`.

### 3.2 Nested archives

- **`.bsa` inside** — streamed to a temp file, run through the existing
  `extract_bsa()`. Elsweyr makes this mandatory: skipping it loses ~815 MB.
- **`.zip`/`.7z`/`.rar` inside** — recursively ingested into the same payload
  tree, **depth-capped (default 3)** with a cumulative uncompressed-size cap
  against zip bombs. Depth exceeded is a logged skip, never a crash. The layout
  rule recurses too, relative to the nested archive's own contents.
- **Loose beats BSA** — the engine's own rule. BSAs extract first, loose files
  overlay. Outer archive beats nested, matching mod-manager install order.

### 3.3 The retained archive — `export/<plugin>/_source/`

The imported archive is **copied into the export folder** and kept:

```
export/ElsweyrAnequina.esp/
  _source/
    ElsweyrAnequina.esp                  <- the plugin binary
    Elsweyr Anequina-…rar                <- the original archive, retained
    .mod_ingest_manifest.json
  meshes/  textures/  sound/  misc/      <- ingested payload
```

Retaining the archive is what makes re-running work forever (§4.3): the
original download can be deleted or moved and every step still re-runs. It also
makes re-ingest exact rather than approximate.

**Cost is real and must be surfaced**: Elsweyr adds 399 MB on top of ~980 MB
extracted. So the import dialog shows the archive size with a **"Keep a copy of
the archive (enables re-import later)"** checkbox, default **on**. Unchecked, the
registry records the original path and re-import falls back to it if still
present, warning when it is gone. `Manage Imported Mods…` shows the retained
size and offers "Free space (drop archive copy)".

### 3.4 Folder import — first class

`Plugins ▸ Import Mod Folder…` takes an already-extracted mod directory. Same
layout rule, same routing, no archive dependency at all. This is the
`.rar`-without-`unrar` answer and the manual-install answer, so it is a real
feature, not a fallback. `kind: "folder"` records the source path; there is no
archive to retain.

### 3.5 The source registry — `export/sources.json`

Relaxes A3 to a per-plugin override and records provenance.

```jsonc
{
  "version": 1,
  "sources": {
    "ElsweyrAnequina.esp": {
      "kind": "archive",                       // "archive" | "folder"
      "archive_original": "C:/Users/Bryant/Downloads/Elsweyr…rar",
      "archive_retained": "export/ElsweyrAnequina.esp/_source/Elsweyr…rar",
      "archive_sha1": "3f2a…",
      "archive_size": 418100265,
      "plugin_member": "ElsweyrAnequina.esp",
      "payload_root": "",                      // "" = archive root
      "plugin_path": "export/ElsweyrAnequina.esp/_source/ElsweyrAnequina.esp",
      "group_id": "elsweyr-anequina-3f2a",     // shared by all plugins in one import
      "group_plugins": ["ElsweyrAnequina.esp"],
      "fomod_choices": {"Textures": "2K"},     // replayed on re-import
      "bsas_ingested": ["ElsweyrAnequina - Meshes.bsa"],
      "ingested_utc": "2026-08-11T18:04:11Z",
      "counts": {"meshes": 812, "textures": 940, "sound": 12, "misc": 3}
    }
  }
}
```

Anything **not** listed keeps today's behaviour exactly. The file may be absent
entirely and nothing changes — that is the additive guarantee, and test 9
asserts it.

### 3.7 Ingest module

**`asset_convert/sources/mod_ingest.py`**

```python
def inspect(path, *, max_depth=3) -> ArchiveManifest   # read-only, fast
def ingest(path, export_dir, *, plugin_members, fomod_choices=None,
           keep_archive=True, force=False) -> IngestResult
def reingest(plugin, export_dir) -> IngestResult       # from retained archive
```

`inspect` lists members, applies the layout rule, finds plugins/BSAs/FOMOD, and
returns a manifest for the dialog. **Nothing is written until the user
confirms.**

`ingest` then: extract contained BSAs → overlay loose payload (category-routed,
loose wins) → recurse nested archives → copy plugin(s) to `_source/` → retain
the archive → write `sources.json` + `.mod_ingest_manifest.json`, keyed on
SHA-1 + size so a re-run is a cached no-op, mirroring
[bsa_extract.py:346-353](../../asset_convert/sources/bsa_extract.py#L346-L353).

**Path safety is mandatory.** Member names are attacker-controlled and these
files come off the internet. Every write goes through one `_safe_join`
rejecting `..`, absolute paths, drive letters, and link entries — a test per
case. `extractall` is never used.

### 3.8 Multiple plugins in one archive

TWMP ships two ESPs. The dialog lists every plugin found with checkboxes,
defaulting to all. The asset payload is ingested **once** and shared: each
selected plugin gets its own `export/<plugin>/` entry, with assets **hard-linked**
where the filesystem allows (same volume, NTFS) and copied otherwise, so a
400 MB mod is not duplicated per plugin. All plugins from one import share a
`group_id`, which drives the plugin-selector scoping in §4.

## BSA naming per game

**Code:** `get_bsa_files` and `_EXTRA_BSA_BASES` in
`asset_convert/sources/bsa_extract.py`

Archive discovery builds candidate filenames from the plugin stem, which holds
for Oblivion but not for every game:

| Plugin | Archives |
|---|---|
| `Oblivion.esm` | `Oblivion - Meshes/Textures - Compressed/Sounds/Misc.bsa` |
| `Knights.esp` | `Knights.bsa` (one archive, smaller DLCs) |
| `Nehrim.esm` | `N - Meshes/Textures1/Textures2/Sounds/Misc.bsa`, `L - Voices/Misc.bsa` |
| `FalloutNV.esm` | `Fallout - Meshes/Meshes2/Misc/Sound/Textures/Textures2/Voices1.bsa`, `Update.bsa` |
| `Fallout3.esm` | `Fallout - Meshes/Textures/Sound/Voices/Misc/MenuVoices.bsa` (a TTW copy in the New Vegas folder also has `Fallout3 - *.bsa`) |

**FO3/FNV name their archives after the GAME, not the plugin.** The stem
`FalloutNV` matches nothing, so discovery returned **0 of the 47 BSAs** in a
Tale of Two Wastelands install and every asset silently went missing --
`architecture\Strip\Lucky38.NIF` lives in `Fallout - Misc.bsa`, so
the Lucky 38 exterior had no mesh at all while all 314 of its interior pieces
converted normally.

`_EXTRA_BSA_BASES` is the fix for exactly this shape of problem: it maps a
plugin stem to the extra prefixes its archives really use, and FalloutNV
registers `Fallout` the way Nehrim registers `N` and `L`. Fallout3 registers
`Fallout` too: without it a real Fallout 3 GOTY install matched **0** archives
(its eight are all `Fallout - *` or `Anchorage - *`), and the only Fallout 3
assets ever extracted were Tale of Two Wastelands' `Fallout3 - *.bsa` from the
New Vegas folder, which leave out every file New Vegas already ships.

### <a id="bsa-formats"></a>One reader for every BSA version

**Code:** `read_bsa_directory` and `iter_bsa` in
`asset_convert/sources/bsa_extract.py`

`read_bsa_directory` is the only parser for v103 (Oblivion), v104 (FO3/FNV,
Skyrim LE) and v105 (Skyrim SE). Extraction, `read_bsa_files` and
`tools/misc/bsa_list_names.py` all go through it.

There used to be two copies. The extractor's copy only knew v103/104's 16-byte
folder records, while v105's are 24 bytes (64-bit offset) and compress with LZ4
rather than zlib. On an SSE-format archive it read garbage file counts and
walked off the end of the file (`struct.error: unpack_from requires a buffer…`),
reported for a user's `Tamriel_Data.bsa`. Entries are read by seeking, not by
loading the whole archive (that one was 1.5 GB).

### <a id="same-named-plugins"></a>Same-named plugins from different Data folders

**Code:** `home_directory`, `claim_home`, `directory_for`, `variant_folder`,
`copies` in `asset_convert/sources/source_registry.py`; `extracted_from` in `bsa_extract.py`

A plugin name is not unique across installs. Tale of Two Wastelands puts its
own `Fallout3.esm` in the New Vegas Data folder: 347 MB, HEDR 1.34, 792,785
records, against the real Fallout 3 GOTY file's 289 MB, HEDR 0.94, 808,699
records. They are different plugins that share a name.

- **Which copy converts** is the selected Data folder (`--data-dir`, else
  `tes4DataPath`). `core/game_dirs.py` exports it as `TESCONV_SOURCE_DIR` so every phase process and pool worker resolves the
  same copy. A master not in the selected folder resolves to its home.
- **The home** is the first folder a run read the plugin from, pinned in
  `sources.json` under `homes`. It keeps the plain `export/<plugin>/` and
  `output/<plugin>/` folders, so pinning never moves an existing tree.
- **Any other copy** gets `export/<plugin> (<install>)/` and the matching
  `output/` folder, through `asset_root_name`, so the export, extraction,
  caches and output of each copy stay apart. Dots are removed from the install
  label so the folder's `Path.stem` is still the plugin stem, which keeps the
  asset namespace the same for both copies.
- **Listing:** each run prints every plugin's Data folder and export folder;
  `--list-mods` lists each Data folder and every plugin found in more than one,
  with the folder each copy converts into.
- **Extraction** records each archive's full path in
  `.bsa_extract_manifest.json`, prints the folder it reads from, re-extracts an
  archive of the same name from a different folder, and warns when the target
  already holds files from another folder. It never deletes them; clearing the
  folder is left to the user.

A tool run on its own has no selected folder, so it resolves every
plugin to its home copy.

<a id="update-bsa"></a>**`Update.bsa` is FNV's official patch archive** and
the last entry of the game's `SArchiveList`; its 86 files override the base
archives. It holds `characters\_1stperson\1hpaim.kf`, the only
first-person pistol aim clip the game has (the base `Fallout - Meshes.bsa`
has none), so the first-person gun graph had no pose to build on until
`Update` joined the FalloutNV bases. Candidates are probed in base order and
a later archive overwrites, which matches the engine's load order.

Two pattern notes. FNV uses `Sound.bsa` (singular) where Oblivion and Nehrim
use `Sounds.bsa`, so both spellings are probed. And the base is deliberately
NOT extended to the DLC or Tale of Two Wastelands archives (`Anchorage -
Main.bsa`, `TaleOfTwoWastelands - Main.bsa`, `TTWInteriors_Core -
Meshes.bsa`, 41 in all): only FalloutNV.esm is being converted, so only its own
six archives are claimed.
