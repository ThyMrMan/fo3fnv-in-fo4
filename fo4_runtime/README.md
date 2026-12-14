# fo4_runtime: the game plugins

| Folder | Builds | For |
|---|---|---|
| `fo4_condition/` | `dist/F3NV.dll` | The F4SE plugin converted games need ([how it works](../docs/fork/fo4_condition.md)) |
| `fo4_test/` | the story-test sandbox and bridge | Driving a hidden Fallout 4 ([story tests](../docs/fork/fo4_story_tests.md)) |
| `source_test/` | `SourceRecorder.dll` | Recording the same cases in FO3 and FNV |
| `common/` | - | `msvc.bat` puts MSVC on the environment for every `build.bat`; `json.*` is the bridge's JSON reader |
| `dist/` | - | The committed builds the converter installs: `F3NV.dll` and Cleanroom UI's two DLLs |

Each folder's `build.bat` builds it alone. Compile `F3NV.dll` as in
[plugin build](../docs/fork/fo4_condition.md#plugin-build).
