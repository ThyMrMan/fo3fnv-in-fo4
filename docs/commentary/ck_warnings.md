# record_convert/ - what the CK complains about

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tools/creature/patch_body_slots.py`, `record_convert/base/constants.py`, `record_convert/dialogue/converter.py`, `tes5_import/dialogue/speak_as.py`

## Unable to find Leveled Object Form (00000000)
<a id="leveled-list-null-entries"></a>

**Code:** `tes5_import/record_types/items.py` `_convert_leveled_list`

A TES4 leveled list may carry an entry whose FormID is null — an unresolved or
deliberately blank slot. Written through to TES5 the CK rejects the record with
`Unable to find Leveled Object Form (00000000)`.

Null entries are therefore dropped, and `LLCT` (a U8 in TES5, against TES4's
count field) is derived from the entries that SURVIVE rather than from
`EntryCount`. Deriving it first and filtering after leaves a count that
overruns the LVLO array.

Negative TES4 entry counts carry restock semantics TES5 has no field for; they
are normalized to their magnitude, the same way inventory counts are.
