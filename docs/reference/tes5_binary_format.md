# Skyrim SE (TES5/SSE) Binary File Format — Exact Layout

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

All information sourced from xEdit source code (`external/xEdit/Core/`).

---

## 1. Record Header (Main Record) — 24 bytes (SSE/TES5)

**Source**: `wbImplementation.pas` line 1022 (`TwbMainRecordStruct`), `wbDefinitionsTES5.pas` line 4446 (`wbSizeOfMainRecordStruct := 24`), `wbDefinitionsCommon.pas` line 1240 (`wbRecordHeader`)

```
Offset  Size  Type      Field                   Notes
------  ----  --------  ----------------------  ------------------------------------
0x00    4     char[4]   Signature               Record type: 'NPC_', 'STAT', etc.
0x04    4     uint32    DataSize                Byte size of record data AFTER header
0x08    4     uint32    Flags                   Record flags (see below)
0x0C    4     uint32    FormID                  Load-order FormID
0x10    4     uint32    VCS1                    Version Control Info 1 (timestamp)
0x14    2     uint16    FormVersion             43=Skyrim LE, 44=Skyrim SE
0x16    2     uint16    VCS2                    Version Control Info 2
------  ----  --------  ----------------------  
Total:  24 bytes (0x18)
```

**Note**: TES4 (Oblivion) records are 20 bytes — they lack the FormVersion and VCS2 fields (`wbSizeOfMainRecordStruct := 20` in `wbDefinitionsTES4.pas`). TES3 (Morrowind) is 16 bytes.

The packed record in Delphi (`TwbMainRecordStruct`):
```pascal
TwbMainRecordStruct = packed record
  mrsSignature : TwbSignature;    // 4 bytes (array[0..3] of AnsiChar)
  mrsDataSize  : Cardinal;        // 4 bytes
  _Flags       : TwbMainRecordStructFlags;  // 4 bytes (Cardinal)
  _FormID      : TwbFormID;       // 4 bytes (Cardinal)
  _VCS1        : Cardinal;        // 4 bytes
  _Version     : Word;            // 2 bytes (Form Version)
  _VCS2        : Word;            // 2 bytes
end;  // = 24 bytes
```

### Form Version Values (set at record creation)

| Game                   | FormVersion |
|------------------------|------------|
| Skyrim SE (gmSSE)      | **44**     |
| Skyrim LE (gmTES5)     | 43         |
| Fallout 4              | 131        |
| Fallout 76             | 184        |
| Starfield              | 555        |
| Fallout 3 / FNV        | 15         |

Source: `wbImplementation.pas` lines 9223–9230.

---

## 3. Subrecord Header — 6 bytes (TES4/TES5/SSE)

**Source**: `wbImplementation.pas` line 1418 (`TwbSubRecordHeaderStruct`)

```
Offset  Size  Type      Field        Notes
------  ----  --------  -----------  ----------------------------------
0x00    4     char[4]   Signature    Subrecord type: 'EDID', 'FULL', 'OBND', etc.
0x04    2     uint16    DataSize     Byte size of subrecord data following header
------  ----  --------  -----------
Total:  6 bytes
```

```pascal
TwbSubRecordHeaderStruct = packed record
  srsSignature : TwbSignature;        // 4 bytes
  // Variant: for TES3 = Cardinal (4B), for TES4+ = Word (2B)
  case Integer of
    0: (_DataSizeCardinal : Cardinal); // TES3
    1: (_DataSizeWord     : Word);     // TES4/TES5/SSE
end;
```

**SizeOf** (from `TwbSubRecordHeaderStruct.SizeOf`):
- TES3 (Morrowind): 4 + 4 = **8 bytes**  
- TES4+ (Oblivion/Skyrim/SSE): 4 + 2 = **6 bytes**

### XXXX Subrecord (Oversized Data)

When a subrecord's data exceeds 65535 bytes (max for uint16), xEdit uses the **XXXX** protocol:
1. Write a `XXXX` subrecord header (signature='XXXX', size=4)
2. Write the actual data size as a uint32 (4 bytes of data)
3. Write the real subrecord header with size=**0**
4. Write the actual data (length from XXXX's uint32)

On read: if a subrecord has `DataSize == 0`, check the previous subrecord. If it was `XXXX`, use its uint32 payload as the real data size.

---
