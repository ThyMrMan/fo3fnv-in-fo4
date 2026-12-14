# CreatureRuntime animation cache fragments

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

Skyrim registers every animation project in two global text databases,
`meshes\animationdatasinglefile.txt` and `meshes\animationsetdatasinglefile.txt`,
each parsed exactly once per process. A mod that adds projects cannot ship
those files without racing every other mod for the same path. Instead it ships
a **fragment**, and the `CreatureRuntime.dll` SKSE plugin composes
`vanilla base + every fragment` in memory at the moment the engine parses each
file. Any mod can emit a fragment; nothing here is specific to this converter.

## Schema (version 1)

```json
{
  "version": 1,
  "source": "Oblivion.esm",
  "animdata": [
    { "project": "tes4oblivion_ratproject.txt",
      "clip_block":   ["1", "3", "Behaviors\\...", "..."],
      "motion_block": ["0", "1.4", "1", "1.4 0 0 0", "1", "1.4 0 0 0 1", ""] }
  ],
  "animsetdata": [
    { "entry": "tes4oblivion_ratprojectData\\tes4oblivion_ratproject.txt",
      "block": ["1", "FullCharacter.txt", "V3", "0", "0", "0", "3", "..."] }
  ],
  "animdata_append": [
    { "project": "DefaultMale.txt",
      "clips":   ["<clip block lines>"],
      "motions": ["<motion block lines>"] }
  ],
  "animsetdata_append": [
    { "entry": "DefaultMaleData\\DefaultMale.txt",
      "set_file": "TES4Guns.txt",
      "block": ["V3", "4", "MagicWeap_ForceEquip", "...", "3", "iLeftHandType", "13", "13", "..."] }
  ]
}
```

Every block is a list of **already-formatted lines** in the singlefile's own
grammar (see the module docstring of `asset_convert/havok/animation_data.py`
for the line-exact grammar). The composer does no float formatting, no CRC and
no root-motion simplification; it only splices lines and rewrites counts.

| Key | Meaning |
|---|---|
| `version` | schema version; the DLL rejects fragments it does not understand |
| `source` | free text naming the contributor, for logs |
| `animdata[].project` | the project file name registered in the name list (`<x>project.txt`) |
| `animdata[].clip_block` | the project's animationdata block, WITHOUT its leading line count |
| `animdata[].motion_block` | the boundanims block, without its count; `null` when the project has no clip data (`HasMotionData == 0`), in which case no count+block pair is emitted |
| `animsetdata[].entry` | the `<Project>Data\<Project>.txt` name registered in the setdata name list |
| `animsetdata[].block` | the project's whole setdata section: set-file count, set-file names, then one V3 block per set file |
| `animdata_append[]` | clip blocks (and motion blocks) spliced INTO an existing project's block; the wrapper counts are rewritten. The FO3/FNV gun clips ride on `DefaultMale.txt` / `DefaultFemale.txt` this way, their animation indices being the positions the build appended to each character file's `animationNames` ([asset_convert_falloutnv.md#gun-graph](../commentary/asset_convert_falloutnv.md#gun-graph)) |
| `animsetdata_append[]` | one set file (name + V3 block) added to an existing project's section; its set-file count is rewritten |

## <a id="legacy-sidecar-paths"></a>Pre-split sidecar paths (deprecated, to be removed)

Users install new runtime DLLs over converted output of any age, so every
sidecar the runtime split moved is still read from where an older converter
wrote it. The current location always wins; each fallback that is used logs a
`DEPRECATED` line naming the file and what to rebuild. Remove these once no
supported release writes the old layout.

| Runtime | Current | Also read (deprecated) | Code |
|---|---|---|---|
| CreatureRuntime | `CreatureRuntime\animation\<plugin>.json` | `TESRuntime\animation\<plugin>.json`, when no current fragment has the same `source` | `creature/plugin.cpp` `AddLegacyFragments` |
| FalloutRuntime | `FalloutRuntime\<plugin>.guns.json` | `TESRuntime\<plugin>.guns.json`, when the current folder lacks that file | `fallout/guns.cpp`, `common/engine.cpp` `ForEachLegacySidecar` |
| FalloutRuntime | `FalloutRuntime\FalloutRuntime.ini` | `TESRuntime\TESRuntime.ini` (keys a player already set), when the current one is absent | `fallout/fire.cpp` `IniPath` |
| TESRuntime | `TESRuntime\<plugin>.apparatus.json` | `MorrowindRuntime\<plugin>\APPA.txt`, with that folder's `GMST.txt` and `NPC_.txt` for the settings and the player's Intelligence and Luck, when the plugin has no `apparatus.json` | `tes/alchemy_hooks.cpp` `LoadLegacySidecars` |
| TESRuntime | a patched journal movie's `_root.TESRT_Patched` / `_root.TESRT_Runtime` | `_root.MWRT_Patched` / `_root.MWRT_Runtime`, a movie patched before the split | `tes/journal_objectives.cpp` `InstallInto` |

Body parts (`bodyparts.json`) moved too, but limb severing is dormant, so no
fallback is read. The old journal co-save record (`MWJL` under `'MWRT'`) is not
carried over: journal history from before the split is lost.

Rebuilding a plugin removes its old copies: the import's
[sidecar sweep](../commentary/record_convert_pipeline.md#stale-runtime-sidecars)
deletes `TESRuntime\<plugin>.guns.json` and `MorrowindRuntime\<plugin>\APPA.txt`
once they are no longer written, and the creature stage deletes the old
fragment when it writes or drops the current one.
