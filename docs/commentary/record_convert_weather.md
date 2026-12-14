# tes5_import/record_types/world.py - weather and climate

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `script_convert/converter.py`, `fo3fnv_export/record_types/world.py`, `tes5_import/record_types/world.py`, `tests/test_import.py`

## Sunless skies — the Oblivion realms must have no sun
<a id="sunless-skies-oblivion-realms-must"></a>

**Oblivion says "this sky has no sun" with the CLMT sun SPRITE alone.** The
realm climates set `FNAM=Sky\Void.dds` / `GNAM=Sky\VoidGlare.dds`, and
Oblivion's `Sun` class (vtable `0x00a571dc`) draws only that sprite, so voiding
it is sufficient there.

**It is not sufficient in Skyrim.** Skyrim's sun is three separate things:

| piece | fed by |
|---|---|
| the disc sprite | CLMT `FNAM` |
| a **directional light** that visibly tracks the sun | `WTHR` NAM0 **slot 4** (Sunlight) |
| a **glare/bloom pass** | `WTHR` NAM0 **slot 15** (Sun Glare) |

Passing the Void textures through therefore leaves a tracking light and a glare
burning over the Deadlands — the symptom reported in game as "the realms have a
sun and a day/night cycle."

### What substitution has to redirect

A vanilla weather is referenced, never copied, so the option is a **FormID
redirect at every referrer**, not a skip in Phase 2b. Four referrers exist:

1. `CLMT.WLST` — climate weather lists (`convert_CLMT`)
2. `REGN.RDWT` — region weather lists (`convert_REGN`), where Cyrodiil's actual
   variety lives
3. Script `Weather` properties — auto-bound **by EditorID**
   (`script_convert/converter.py`), so a substituted weather must resolve to
   the vanilla EditorID or the property silently fails to bind
4. `WTHR` itself — the record is not emitted, and **its four IMGS companions
   must not be minted**

Point 4 costs nothing in FormIDs: companion ids are
[hashed from the source weather](../../CLAUDE.md#formid-drift), so skipping a
weather's IMGS leaves every other record's id untouched. Toggling the option
still changes which records exist, so it remains a new-game-only setting,
exactly like enabling weather conversion itself.

## REGN weather — where Cyrodiil's weather variety actually lives
<a id="regn-weather-where-cyrodiils-weather"></a>

**TamrielClimate's WLST is a single Clear weather at 100%.** All the rain,
snow and fog variety in Oblivion comes from **59 region weather lists** (RDAT
type 3 + RDWT) layered over the climate — the identical mechanism Skyrim uses
for its own coasts and holds (`WeatherCoastFog`, `WeatherWinterhold`, ...).
Converting the climate chain without regions gives a permanently clear
Cyrodiil.

- `fo3fnv_export/record_types/world.py::export_REGN` walks subrecords **in
  order** (each RDWT belongs to the RDAT before it, each RPLD to its RPLI)
  and dumps areas as raw hex — the TES5 RPLD layout is byte-identical
  (x,y float pairs, world units unchanged).
- `tes5_import/record_types/world.py::convert_REGN` emits EDID, RCLR, WNAM,
  the RPLI/RPLD areas, and ONLY the weather RDAT entries; RDWT entries widen
  8 → 12 bytes with a trailing null Global FormID (same widening as CLMT's
  WLST). RDAT's Override/Priority bytes pass through (vanilla Skyrim weather
  regions use exactly this: Override=1 Priority=95 etc.).
- A region with no weather list, or no area polygon to apply it in, emits
  nothing (`convert_REGN` returns None; the generic dispatch skips falsy
  results). Object/grass/sound/map generators stay dropped.
- **The RPLD polygons alone do NOTHING at runtime — region weather reaches
  the sky through the CELL's XCLR region list.** Skyrim.esm puts
  WeatherWinterhold in 30 cells' XCLR and WeatherCoastFog in 51. Without
  XCLR every converted exterior fell back to the climate WLST (TamrielClimate
  = single Clear at 100%) and the sky never changed. `convert_CELL` now
  writes XCLR, filtered against the regions `convert_REGN` actually emitted
  (`_EMITTED_REGION_FIDS`, reset per import) and sorted (xEdit `wbArrayS`).
  Oblivion.esm: 8,501 exterior cells carry XCLR, 0 dangling refs.
  Known limit: a master-dependent ESP's cells only keep refs to its OWN
  emitted regions, not the master's.

## Scripted weather (ForceWeather / SetWeather / ReleaseWeatherOverride)
<a id="scripted-weather"></a>

The Oblivion-gate scripts (`MQ10/11/13/16`, `MS48/94`, the random gates) hold
`OblivionStormTamriel` over the sky while the player is near a gate, and SE
quests force their own skies. These were no-op stubs while the chain was
gated; now (`script_convert/converter.py`, signatures verified against
`references/skse64-master/scripts/vanilla/Weather.psc`):

| TES4 | Papyrus |
|---|---|
| `ForceWeather X [flag]` / `fw` | `X.ForceActive(False)` (instant switch) |
| `SetWeather X [flag]` / `sw` | `X.SetActive(False, False)` (natural transition) |
| `ReleaseWeatherOverride` | `Weather.ReleaseOverride()` |
| `GetIsCurrentWeather X` | `(Weather.GetCurrentWeather() == X)` |
| `GetCurrentWeatherPercent` | `Weather.GetCurrentWeatherTransition()` (both 0..1 — the old constant-50 stub assumed 0..100) |

**abOverride must be FALSE on both** (2026-08-09, confirmed in-game the hard
way).  Oblivion holds scripted weather by CONTINUOUS RE-APPLICATION — the
gate scripts re-force the storm every GameMode pass while the player is near
— not by an engine lock, and its scripts stop running when the ref unloads.
Skyrim's abOverride=True is a GLOBAL lock that survives the caller
unloading, so the first mapping (True) let a fast-travel away from an open
Oblivion gate strand `OblivionStormTamriel` over the whole world FOREVER:
the `ReleaseWeatherOverride` lives in the same script's update loop, which
stopped the moment the gate unloaded.  With False the converted loops keep
the storm applied while they run (same look near the gate) and the
region/climate system reclaims the sky on its next re-roll once they stop.
A save stuck this way is cleared from the console: `cf "Weather.ReleaseOverride"`.

The weather argument is registered as a `Weather` property and auto-binds to
the converted WTHR by EditorID (no Oblivion script references
`DefaultWeather`, the one renamed EditorID).

## The WTHR record, field by field — what the ENGINE DOES with each value (2026-08-24)
<a id="wthr-record-field-field-what"></a>

Written because repeated attempts to fix the sky by matching vanilla's numeric
*distributions* failed. Matching statistics is exactly what forces "reduce
everything toward the average", and it cannot tell you what a value MEANS. This
section records the CONSUMPTION MODEL instead: the real shader algorithm, and
what each field feeds.

**Sources.** Layout: `references/xEdit/Core/wbDefinitionsTES4.pas:3755`,
`wbDefinitionsTES5.pas:10623`, and the `wbWeather*` helpers in
`wbDefinitionsCommon.pas`. Structs: the decompiled `TESWeather`/`Sky`/`Clouds`
in TES-Reloaded `Framework/Game.h` — it carries a SEPARATE struct per game
(Oblivion at line 5809, Skyrim at 10219), so it is a direct A/B. Per-frame
math: TES-Reloaded `Core/ShaderManager.cpp`. **Pixel math: the actual sky
shader**, `doodlum/skyrim-community-shaders` `package/Shaders/Sky.hlsl`, plus
the constant-setup in `Nukem9/skyrimse-test` `BSShader/Shaders/BSSkyShader.cpp`.

### Field-by-field

Order is the WRITE ORDER from `wbDefinitionsTES5.pas:10623`.

| Field | Size | What the engine does with it |
|---|---|---|
| `EDID` | var | Editor ID. Not rendered. |
| `DNAM/CNAM/ANAM/BNAM` | var | LEGACY 4-layer cloud textures (FO3 era). 1 of 177 vanilla weathers. Superseded by `0TX`. |
| `<hex>0TX` | var | Cloud layer texture, layers 0-31. Sigs `\x30\x30TX`..`\x40\x30TX` for 0-16, then `A0TX`..`O0TX` for 17-31. Each binds to ONE named shape in `Meshes\Sky\Clouds.nif`. The texture MULTIPLIES the layer color. |
| `LNAM` | 4 | Max Cloud Layers. xEdit default 29; the dome has 29 layer shapes. Vanilla: 29 in 164 of 177, 4 in the 13 oldest (form ver <= 35). **A dome contract, not a per-weather style choice.** |
| `MNAM` | 4 | Precipitation type -> `SPGD` particle geometry. 0 = none. This is what actually spawns rain/snow. |
| `NNAM` | 4 | Visual effect -> `RFCT`. Nonzero in 2 of 177. |
| `ONAM` | 4 | Old cloud speeds (unused legacy, 1 of 177). |
| `RNAM` | 32 | Cloud **Y** speed per layer. Feeds `TexCoordOff` — it SCROLLS the layer's UVs. |
| `QNAM` | 32 | Cloud **X** speed per layer. Same. |
| `PNAM` | 512 | Cloud color per layer x 4 times -> `BlendColor[0]`. **This is what tints cloud sheets** (NOT NAM0 slots 10/11). |
| `JNAM` | 512 | Cloud ALPHA per layer x 4 times -> `BlendColor[0].w`, multiplied by texture alpha. Blended with the same `SunAmount` weights. |
| `NAM0` | 272 | The 17 x 4 color table (below). |
| `FNAM` | 32 | DayNear, DayFar, NightNear, NightFar, DayPower, NightPower, DayMax, NightMax. Near/Far are the fog ramp in world units; Power is the falloff exponent; Max caps fog opacity. |
| `DATA` | 19 | Packed bytes (below). |
| `NAM1` | 4 | Disabled-layer BITFIELD; bit N disables layer N. |
| `SNAM` | 8 | Sound FormID + type (0 Default, 1 Precipitation, 2 Wind, 3 Thunder). Repeatable. |
| `TNAM` | 4 | Sky STATIC -> `STAT`; the volumetric cloud OBJECTS on the dome. Repeatable. 150 of 177 vanilla weathers have them. |
| `IMSP` | 16 | 4 x `IMGS` (Sunrise/Day/Sunset/Night). **Where Skyrim keeps the HDR/tonemap that Oblivion kept in `WTHR.HNAM`.** |
| `HNAM` | 16 | **SSE only: 4 x `VOLI` volumetric lighting.** NOT HDR — the signature collides with TES4's meaning. 93 of 177 vanilla weathers (Update.esm/DLC, form ver >= 43). |
| `DALC` | 32 | Directional ambient cube x 4 times: 6 RGBA faces (X+ X- Y+ Y- Z+ Z-) + specular + fresnel. Lights OBJECTS, not the sky. |
| `NAM2/NAM3` | 16 | Legacy Sun/Moon Glare tables. Superseded by NAM0 15/16. |
| `MODL/MODT` | var | AURORA model. 59 of 177. |
| `GNAM` | 4 | Sun glare lens flare -> `LENS`. **Zero vanilla weathers use it.** |

## FO3/FNV NAM0: six times of day

**Code:** `tes5_import/record_types/weather_falloutnv.py`

FalloutNV authors NAM0 with **six** times of day; TES4 and TES5 use four.
xEdit's `wbWeatherTimeOfDay` (`Core/wbDefinitionsCommon.pas:7895`) makes this
explicit — `if wbIsFalloutNV` selects a struct of Sunrise, Day, Sunset, Night,
**High Noon, Midnight**, and a union decider picks the four-time struct when the
subrecord is 160 bytes. Ten slots x six times x RGBA = **240 bytes**.

Measured over `export/FalloutNV.esm/WTHR.txt` (63 records): **55 are 240 bytes,
8 are 160**. Oblivion is uniformly 160 across all 37.

### Slots are NOT remapped

FO3/FNV slot meanings already match TES5, and differ from TES4 at two indices:

| idx | TES4 | FO3/FNV | TES5 |
|---|---|---|---|
| 2 | Clouds-Lower | Unused | Unused |
| 9 | Clouds-Upper | Effect Lighting | Effect Lighting |

So only the time stride changes. An earlier draft routed FNV through the TES4
layout and dropped slots 2 and 9 — **wrong**: a census found **51 of 55**
records carry nonzero data in both, distinct from each other in 51.
