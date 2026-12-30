# record_convert/pipeline*.py — phase ordering and the finalize pass

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/pipeline.py`, `pipeline_records.py`, `pipeline_finalize.py`

The importer runs as ordered phases over one shared `ImportState`. The split is
by job: `pipeline.py` drives and builds the pre-scan indexes, `pipeline_records.py`
converts and groups records (phases 1-4), and `pipeline_finalize.py` emits phase 5,
the side files and the write.

The layer rules and the decision procedure are in
tes5_import_architecture.md.

## <a id="reserved-ids-and-preflight"></a>Phase 0 — reserved ids and the artifact preflight

**Stale stage artifacts fail NOW, not 15 phase-0 steps in.** Their consumers
(creature projects, the music manifest) sit deep in the run, so without the
preflight the user waits through the master load, fid maps, cross-ref graph and
script plans before being told to re-run a stage.

**The synthesized NPC-conversation head topics** (`converter.CONV_FAKE_FID_BASE`)
take ids from a FIXED high base rather than from `derive_formid`, so nothing else
knows about them. Without reserving that span, the header is written below them
and a derived id can hash straight onto one.

<a id="formid-claims"></a>**Claimed derived ids derive first** (`base/formid_claims.py`,
called at the start of phase 0). `derive_formid` gives a contested slot to
whichever key asks first. So a newer generator that runs early can take an
older record's id, and the older record rehashes and moves, breaking saves.
Merging upstream 0.673 did exactly that in FalloutNV.esm. The combat-approach
pool (phase 0) hashed `TES4CombatApproach13Melee` onto `019D4FA3`, the id of
the magic-effect clone `TES4IncreaseDamageResistanceConstantSelf`
(`MGEF_DELIVERY`, key `(0x1015170, 0, 0, 0)`), which is derived later, during
record conversion. The clone moved to `01A5F7CF`. `CLAIMS` lists such
older keys per plugin, and they derive before any generator. It is a
checked-in list, so ids stay identical on every machine; a local record of
past builds would not be. The preflight build audit (`--audit build`) reports
each new case as a moved or retyped id.

**AddTopic unlock globals** are created before the QUST pass so quest VMADs can
bind them as properties: gated topics get `GetGlobalValue` conditions and one
GLOB each, which revealer INFO/stage fragments set.

## <a id="phase-0-xref-mirrors-cli-scan"></a>Phase 0 — the cross-ref graph mirrors the CLI scan

INFO result scripts reference factions/quests/etc. as bare EditorID tokens.
`ScriptConverter` needs `xref.edid_to_formid` + `xref.record_type` to classify
them and register them as property refs; without it properties like
`FightersGuild` stay unbound (None at runtime).

An OVERRIDE plugin's own export holds only the records it authors, so the
EditorIDs it merely REFERENCES (a master's GLOBs, quests and refs) are absent.
The CLI scan (`load_from_export`) walks the masters' exports for exactly this
reason, and **this graph is hand-built rather than loaded**, so anything the CLI
scan collects must be mirrored here or the converter takes a DIFFERENT branch
inside the import than it did when the `.psc` was written — and the VMAD ends up
missing exactly the properties the compiled script reads. `AIPackage` lists and
`PKDT.Type` back the reconstruction of TES4's `GetCurrentAIPackage == <type>`
(`cross_ref.pack_type`).

The field-derived tables (`record_model`, `mgef_shaders`, `spell_effects`,
`global_types`, `global_values`, `enchanted_books`) are filled by ONE function,
`cross_ref.index_record_details`, which both the CLI scan and this graph call.
Until 2026-09-25 this graph skipped all six. `IsSpellTarget VampDisease` then
found no effects at import time and planned no property, while the scripts stage
declared `TES4FX_drfa`. The Vampire quest's keyword stayed unbound, and
`HasMagicEffectWithKeyword` rejected the None keyword every tick.

**A master record's id FIELDS must be re-keyed too**, not just the outer key.
The graph chains them: `record_scri[fid] -> script_formid_to_edid[scri]`,
`record_base[fid] -> the base's own entry`. Re-keying only the outer key would
leave those chains pointing at ids no key in the graph uses, so every
master-owned SCRI/base lookup would miss. `unique_placed_ref` is a live example —
it feeds `raw_hex` straight into `remap_formid`, so a master's actor would
rebind to whatever record our offset lands on. The correction applied is the
index-byte shift the record's own key already carries.

## <a id="the-esm-flag-comes-from-the-source-header"></a>The ESM flag comes from the source header, not the extension

`convert.py` `phase_import` sets `is_esm` from bit 0 of the `Flags=` line in the
export's `_HEADER.txt` (`core/plugin_masters.py:is_master_export`), never from
the file name. It used to test `.endswith('.esm')`, which cleared the flag on
`Morrowind-Morroblivion-Compatibility.esp` whenever the patch went through a
normal `-f` import. The patch now builds only through that normal import
(its export header carries `Flags=1`), so there is one place the flag comes
from. An ESM-flagged
`.esp` is legal and loads as a master (see `tools/esm/make_master.py`).

Each exporter writes the real flag:

- TES4/FO3/FNV: `export_header` copies the TES4 record flags.
- Morrowind: `write_header` takes the HEDR `type` field (0 = esp, 1 = esm;
  OpenMW `loadtes3.hpp`). Across the 32 plugins in a real Morrowind Data Files
  folder, every `.esm` is 1 and every `.esp` is 0. Before this change the
  exporter always wrote `Flags=1`, so any Morrowind `.esp` exported earlier must
  be re-exported to lose the flag.
- The compatibility patch always writes `Flags=1`.

## <a id="stale-runtime-sidecars"></a>Stale runtime sidecars are swept after the write, never cleared first

**Code:** `tes5_import/runtime_sidecars.py`; the creature fragment in
`asset_convert/havok/creature_pipeline.py` (`_remove_stale_fragment`).

A plugin's runtime sidecars are its `SKSE/Plugins/MorrowindRuntime/<plugin>/`
folder and its `<plugin>.<kind>.json` files under `TESRuntime/` and
`FalloutRuntime/`. Several writers skip a table they have no rows for (guns,
body parts, the sound table, copied dialogue), so a table an earlier build
wrote would otherwise outlive the data it came from and keep driving the
runtime.

`_open_import_run` notes when the import began; the end of
`run_finalize_phases` deletes every sidecar of that plugin older than that,
then any Morrowind folder left empty. Nothing is deleted up front, so an
import that fails partway leaves the previous build's sidecars whole. The
Morrowind restage tool
(`tools/dialog/mw_sidecar.py`) does not sweep: it leaves the journal and sound
tables alone by design.

The creature stage owns `CreatureRuntime/animation/<plugin>.json`; a full run
that registers nothing deletes it; a run limited to named creatures never does.
