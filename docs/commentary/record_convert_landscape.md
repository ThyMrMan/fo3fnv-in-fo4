# tes5_import/record_types/region.py — REGN, LSCR and WATR

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `tes5_import/record_types/region.py`, `tes5_import/record_types/common.py`

Regions, water types and load screens are worldspace-scoped decoration rather
than placement geometry, which is why they live apart from the CELL/WRLD/REFR
converters in `world.py`.

REGN's own weather and music behaviour is documented where the rest of those
subsystems live:
[weather](record_convert_weather.md#regn-weather-where-cyrodiils-weather) and
exterior music.

## <a id="wrld-climate"></a>WRLD CNAM — the climate a worldspace resolves to

**Code:** `tes5_import/record_types/world.py::_world_climate`.

57 of 84 TES4 worldspaces author no CNAM at all — including Tamriel itself,
every Imperial City district and every walled city. Oblivion resolves those at
RUNTIME rather than at load: verified in Oblivion.exe (GOG/Steam 1.2.0.416),
the sky setup at `0x667688` calls the worldspace's get-climate (`0x4CAF90`)
and, when it returns null, falls through to `0x543200`, which does
`LookupForm(0x15F)` — the engine-created `DefaultClimate` form (bootstrap at
`0x44CCE9` pushes `0x15F` and names it from the string at `0xA37CA0`).

Skyrim has no such fallback, so TES4's DefaultClimate is written explicitly and
the worldspace keeps Cyrodiil's sun, moons and weather list. SNAM is omitted;
it references a TES4 record we skip.

## <a id="cell-water-and-music"></a>CELL water and music

**Code:** `_cell_pointers` in `tes5_import/record_types/world.py`

Every CELL subrecord naming another record is built here, in vanilla's own
order: `LTMP XCLW XNAM XCLR XCIM XLCN XEZN XCWT XCMO`. `XCIM` (imagespace) and
`XEZN` (encounter zone) exist only in FO3/FNV sources; see
[the reference-only types](fo3fnv_export_records.md#reference-only-types).

## OBND: authored bounds, and the int16 clamp

**Code:** `tes5_import/record_types/common.py` (`_resolve_obnd`),
`record_convert/base/writer.py` (`pack_obnd`)

OBND is six **signed 16-bit** ints. Two independent defects met here and
crashed the game.

### Authored bounds win

FO3/FNV write OBND natively; TES4 has no such field. Measured over the exports:

| | records | carry OBND | types |
|---|---:|---:|---:|
| FalloutNV.esm | 465,054 | **15,272** | 23 |
| Oblivion.esm | 1,167,016 | **0** | 0 |

`_resolve_obnd` consulted only the scanned mesh bounds, discarding the authored
value. It now prefers the record's own OBND, then mesh bounds, then the
per-type default. Oblivion authors none, so its fallback chain is untouched.

This also means FO3/FNV need no mesh-bounds scan to get correct OBND — the
plugin already carries the answer the CK computed.

### The int16 clamp

`pack_obnd` used `struct.pack('<6h', ...)` unguarded. A converted mesh larger
than 32,767 units raised `struct.error`, the record was **dropped entirely**,
and every reference to it then pointed at nothing:

```
ERROR converting ACTI 'NVStripLightsPollition': 'h' format requires -32768 <= number <= 32767
ERROR converting ACTI 'NVStripLightsPollitionDim': 'h' format requires -32768 <= number <= 32767
```

Exactly **2 of 1,143** FNV ACTIs were lost this way. The resulting crash:

```
EXCEPTION_ACCESS_VIOLATION   movzx eax, byte ptr [rcx+0x1A]
  rcx = 0x0000000000000000
  RSI: (BGSLocation*) "South Cistern"
  RSP+1A0: (QueuedPromoteLocationReferencesTask*)
```

`QueuedPromoteLocationReferencesTask` walked the location's references, hit a
REFR whose base object had been dropped, and dereferenced null. Both lost ACTIs
were `NVStripLightsPollition*`, referenced 8 times.

**This is a latent TES4 bug too** — nothing about the overflow is FO3/FNV
specific, so bounds are now clamped for every game rather than raising. All
15,272 authored FNV values are already inside int16, so the clamp only ever
catches our own computed bounds.

### Finding a dangling base

`temp`-style census: walk the output ESM, collect every record FormID, then
check each REFR/ACHR `NAME`. After these fixes only the FO3/FNV
engine-hardcoded ids remain unresolved (`0x20`, 851 refs; `0x17`, 71 refs),
which are not records in any plugin.
