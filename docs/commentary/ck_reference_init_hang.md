# record_convert/base/writer.py - the CK reference-init hang

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/import_main.py`, `tes5_import/record_types/world.py`, `tes5_import/base/convert_worker.py`, `record_convert/navmesh/navi.py`

## Top-level group order — 1,852 references silently deleted (FIXED)
<a id="top-level-group-order-1852"></a>

Found by reading the CK warning log of the actual failing run
(`SkyrimVR\ckpe.log`, 2026-08-22 17:35), which nobody had looked at before:

```
[MASTERFILE] Missing/Invalid base object (0106035D) for reference (010A87E2)     ×1852
[MASTERFILE] Missing base object for ref '' (0105E279) in interior cell '…'.
             Ref will be deleted.                                               ×1850
```

Only **18 distinct base objects** account for all 1,852. All 18 exist in the
output — as **MSTT** records — and all 18 are Oblivion's skinned/havok statics:
`RootHavok01`–`07`, `ChainDoll01`/`02`, `ChainDollArena01`, `ArenaDummy1`,
`ArenaHeavyBag01`, `TargetHeavy01`, `ArenaColumn01`, `PrisonCellChains01`,
`NecroTapestrySkinned01`, `MDTapestrySkinned01`, `IronOutdoorLampHangingFake`,
`IronOutdoorLampHangingOff` — i.e. exactly the set `items.convert_STAT`
promotes from STAT to MSTT.

The records were fine; their **group was in the wrong place**. A REFR resolves
its `NAME` while the CELL group is being parsed, so a base-object type written
after CELL is not in the form map yet and the reference is dropped. Our
`Writer._group_order()` had no entry for `MSTT`, so it fell through to the
"append any groups not in the canonical order" tail and landed at index 65,
eleven groups past CELL. `PROJ` (#64) and `LTEX` (#67) were in the same tail —
`LTEX` matters because LAND names it in `ATXT`/`BTXT`.

Ground truth, measured from the real `Skyrim.esm` and `Dawnguard.esm` (they
agree): `…STAT SCOL MSTT PWAT GRAS TREE…`, `LTEX` right after `MGEF`/`SCPT`,
`PROJ` just before `HAZD`/`SLGM` — all comfortably before `CELL` — while
`WATR`, `FLST` and `MOVT` genuinely do come after it.

Fix: `MSTT`, `LTEX` and `PROJ` pinned at their vanilla slots in
`record_convert/base/writer.py`'s `_group_order()`; `WATR`, `FLST`, `MOVT` pinned too
so the layout no longer depends on the order groups happened to be added in.

Guard: `python tools/validate/esm_group_anchors.py <esm> --order-only` fails the build
on any signature vanilla places before `CELL` that we place after it. It
reproduced all three on the pre-fix output and passes on vanilla.

**This is not the hang** — CK logs these and keeps going — but it silently cost
1,852 placed objects in every build so far.

### <a id="group-slot-reasons"></a>Why each pinned slot sits where it does

- **IMGS before WTHR**: a weather's IMSP points at the imagespaces that carry
  its HDR tone mapping, and CLMT/REGN then point at WTHR.
- **CELL, WRLD, DIAL before QUST**: references that quests resolve must exist
  before QUST loads.
- **LCTN after CELL/WRLD** (vanilla: `… ECZN LCTN … DLBR DLVW` at the very
  end). The CK resolves each Location's LCEC worldspace and MNAM marker ref when
  the LCTN group loads. With LCTN first, every location logged "Could not find
  worldspace (0100003C) in load": 512 warnings and markers that could never be
  discovered.
- **WATR, FLST, PERK after CELL**: vanilla's order after CELL is
  `…ANIO WATR EFSH … IMAD FLST PERK … ECZN LCTN MESG…`. Nothing resolves them at
  parse time; pinning keeps the layout independent of the order groups were
  added in. PERK carries the generated `TES4NoFallDamagePerk`
  ([fall damage](script_convert.md#fall-damage-is-a-perk)) and FNV's perks.
- **MESG just after LCTN**: nothing in our MESGs is order-sensitive (they carry
  no conditions), but it keeps the canonical slot rather than appending after
  DLVW.
- **DOBJ between MESG and MUSC** (vanilla `…LCTN MESG RGDL DOBJ LGTM MUSC…`):
  ours overrides the master's default-object table to repoint BTMS at our
  Battle music, so the form it names must already be in the file.
- **MUSC/MUST after CELL**, measured on the real Skyrim.esm (CELL 57, WRLD 58,
  LCTN 86, MUSC 91, DLBR 97, MUST 98). A cell's XCMO is not resolved when the
  CELL group parses (vanilla's 701 XCMO cells load with the music groups 34
  slots later), so the base-object rule does not apply. MUSC precedes MUST even
  though MUSC.TNAM points at MUST, for the same reason.
- **MOVT, then CLFM** at the vanilla tail (`…MATO MOVT HAZD SNDR DUAL SNCT SOPM
  COLL CLFM REVB`). CLFM holds the generated hair colors (one per distinct
  authored Oblivion HCLR); nothing resolves it at parse time.

### <a id="lgtm-eczn-slots"></a>LGTM and ECZN sit after CELL

The FO3/FNV reference-only types take vanilla's own slots: `…MESG RGDL DOBJ
LGTM MUSC…` puts `LGTM` between `DOBJ` and `MUSC`, and `ECZN` immediately
precedes `LCTN`. Both are CELL targets (`LTMP`, `XEZN`) and both are legal
after `CELL` for the same reason `XCMO`/`MUSC` is: unlike a REFR's `NAME`,
neither is resolved while the CELL group parses — vanilla's own cells load
with these groups tens of slots later. Pinning them keeps the layout
independent of the order groups were added in.
