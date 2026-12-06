# Weather and climate: Fallout 3 / New Vegas against Fallout 4

How the engine picks and blends weathers from a climate and from regions,
sun timing, weather classes, what weather does in play, the script commands,
FO4's rad storms, and what we convert. Water rads are in
[fallout_water.md](fallout_water.md); rads in general in
[fallout_chems_radiation.md](fallout_chems_radiation.md).

**Marks.** ✔ read in code or data. ◇ inferred (a decomp name, an xEdit field
name, a guess at what a field is). ▫ wiki only. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`; float setting names and defaults read from the
installed exe through `tools/disasm/fnv_names.py`), `Fallout4.exe` 1.11.240.
Settings are written **plugin value (exe default)**. Census: the installed
FalloutNV.esm, Fallout3.esm and DLC ESMs read raw (the text export reads
CLMT/REGN weather lists as 8-byte entries; they are 12), and the
`references/Fallout4.esm` dump.

## FNV / FO3

### Records

| Rule | Source | Mark |
|---|---|---|
| CLMT WLST and REGN RDWT entries are 12 bytes: weather, chance (s32), global | `tesweatherlist.cpp:29–58` | ✔ |
| CLMT TNAM is 6 bytes: sunrise begin, sunrise end, sunset begin, sunset end (each in 10-minute steps), **volatility**, moons byte (0x80 Masser, 0x40 Secunda, low 6 bits phase days) | `tesclimate.cpp:98–99`, `:113–159`; `tes.cpp:1518` (volatility = byte 4) | ✔ |
| Built-in default climate: 36/42/108/114 = 6:00–7:00 and 18:00–19:00, weather 0x15E at 100 | `tesclimate.cpp:22–46` | ✔ |
| WTHR DATA is 15 bytes (a 12-byte one gets 255 for the lightning color). Byte 3 transition delta, 6/7 precipitation fade in/out, 8/9 thunder fade in/out, 10 thunder frequency, **11 classification** | `tesweather.cpp:249–256`; byte reader `teswater.cpp:754–758` | ✔ |
| Classification bits: 1 pleasant, 2 cloudy, 4 rainy, 8 snow | `tesconditionfunctions.cpp:5424–5441` (1, 2), `teswater.cpp:760–764` (4); 8 ◇ (xEdit) | ✔ / ◇ |
| A DATA byte reads as `min + byte/255 × (max − min)` | `teswater.cpp:757` (the 1/255 constant ◇) | ✔ |

### Choosing the next weather

| Rule | Source | Mark |
|---|---|---|
| **Weighted roll**: total = sum of every entry's chance, **a global replaces the chance** (its value, truncated); roll `rand % total` and walk the list | `tesweatherlist.cpp:107–164` (FUN_005827d0) | ✔ |
| A roll happens when the sky has no queued weather, is told to (flag 1), or when **hours since the last change > 1 + (255 − volatility) × 22/255** and no transition is running. Volatility 0 = 23 h, 255 = 1 h | `sky.cpp:3178–3183` | ✔ (the "hours" field is misnamed m_fFogFarDistance in the decomp; its +24 wrap and FO4's twin 0x6c41b0 show it is the hour of day) |
| No weather from the climate: fall back to 0x15E | `sky.cpp:3184–3185` | ✔ |
| **At each roll every region rolls too**, from its own merged weather list | `sky.cpp:3186–3191`, `tesregion.cpp:388–398` | ✔ |
| The player's current region weather, when there is one, **wins over the climate's** (unless sky mode 2) | `sky.cpp:3197–3203` | ✔ code, ◇ what "player region" and mode 2 are |
| Regions merge: a disabled entry takes the other's list; an Override region keeps its list unless the other overrides with a higher priority; two non-override regions **append** lists and average priority | `tesregiondataweather.cpp:153–193` | ✔ |
| An override weather (script) replaces both | `sky.cpp:3193–3207` | ✔ |

### Transition

| Rule | Source | Mark |
|---|---|---|
| blend = hours since change ÷ (fWeatherTransMin + DATA[3]/255 × (fWeatherTransMax − fWeatherTransMin)), **0.25 h (0.25) at 255, 0.01 h at 0** | `sky.cpp:3239–3242`; settings 71/72 | ✔ |
| Accelerated (flag 8): blend = (blend − start) × (1 + fWeatherTransAccel **4 (4)**) + start | `sky.cpp:3244–3245` | ✔ |
| Settings are not overridden by FalloutNV.esm or Fallout3.esm (GMST export) | export | ✔ |
| Ending a transition clears the previous weather | `sky.cpp:3246–3251` | ✔ |

### What weather changes

| Rule | Source | Mark |
|---|---|---|
| Raining = rainy class and blend past the precipitation fade-in (or the old rainy weather before its fade-out) | `sky.h:18–25` | ✔ |
| GetIsPleasant / GetIsCloudy return the blended share of a pleasant/cloudy current and previous weather | `tesconditionfunctions.cpp:7395–7435` | ✔ |
| Thunder: rolled per update with `rand % (frequency × const) == 0`, then faded by DATA 8/9; fWeatherFlashDuration 0.25, fWeatherFlashAmbient 0.3 | `sky.cpp:1283–1305` | ✔ code, ◇ the constant |
| Weather sounds (SNAM: sound, type 0 default, 1 precip, 2 wind, 3 thunder) blend in and out with the weather | `sky.cpp:1283–1360` | ✔ code; ◇ type names (xEdit) |
| **No detection or combat term**: `src/fallout/ai/` calls the sky only to reset the weather on a teleport | grep `Sky::GetInstance`/`FUN_0046dd00` in `fallout/ai/` (`playercharacter.cpp:8917`) | ✔ |
| Fog, ambient and sky colors blend by the same blend value | `sky.cpp:1895–1924`, `:3037–3040` | ✔ |

### Commands

| Command | Behavior | Mark |
|---|---|---|
| ForceWeather `w` [1] | sets the current weather at once (no previous, no blend); with 1 it is the override and nothing re-rolls | `sky.cpp:941–960` ✔; ▫ name mapping (GECK wiki) |
| SetWeather `w` [1] | queues `w` to blend in | ▫ |
| ReleaseWeatherOverride | clears the override | ▫ |
| Vanilla use (all FO3/FNV exports): 11 ReleaseWeatherOverride, SetWeather HVDustStorm 1 ×6, ForceWeather with 1 ×2, ForceWeather/SetWeather without ×19 | export SCPT/INFO/QUST/PACK/TERM grep | ✔ |

### Census

| Data | FalloutNV.esm | Fallout3.esm |
|---|---|---|
| WTHR | 63: pleasant 45, cloudy 13, none 5; **no rainy, no snow**; transition 255 ×42, 0 ×19 | 27: pleasant 13, cloudy 11, none 3; no rainy/snow |
| CLMT | 31; **every volatility 0** (weather holds 23 h); one has two weathers (NVDefaultClimate, WastelandNV's: NVWastelandClearNight chance = global **VNight**, NVWastelandClear 100) | 18, volatility 0, none with a global |
| Sun timing | NVDefaultClimate 36/48/108/120 = 6:00–8:00, 18:00–20:00 (7 climates); Wasteland 30/54/96/120 (18) | 30/54/96/120 = 5:00–9:00, 16:00–20:00 (13) |
| REGN weather | 31 entries, 19 Override; 4 with two weathers; 3 with a global (VNight, Megaton normal/destroyed, Hoover battle) | 14 entries, 1 with globals (Megaton) |
| DLCs | Honest Hearts: the only rain (NVDLC02ZVRainWeather 5 %, Narrows rain 60 %), Zion climate volatility 175 (≈ 7.9 h); Broken Steel: one snow-flagged weather (DLC03AAFBWeatherCOMBAT) | |

`NightQuestScript` sets VNight 1 from 21:00 to 4:30, else 0 (SCPT export ✔),
so the night weather is weight 1 against 100: about 1 % of night rolls ✔.

## FO4

| Rule | Source | Mark |
|---|---|---|
| CLMT WLST (weather, chance, global) and TNAM 6 bytes: the same layout | xEdit `wbDefinitionsFO4.pas:6115–6126`; dump | ✔ |
| **The same weighted roll**, a global replacing the chance | 0x5700f0 | ✔ |
| **Duration = max(0.1, fWeatherDurationMin 1 + (255 − min(255, volatility × weather VNAM)) × (fWeatherDurationMax 23 − 1)/255) hours** | 0x6c4130 (climate byte +0x84, weather float +0xfb0) | ✔ code, ◇ +0xfb0 is VNAM "Volatility Mult" |
| Hours since change (24 h wrap), rolls from the climate at 0x5700f0 when over | 0x6c41b0, 0x6bc837–0x6bc869 | ✔ |
| **Region**: keeps the current weather if the region lists it, else rolls from the region list | 0x3ebae0 (region data type 3) | ✔ |
| Transition: the same formula with fWeatherTransMax **3 (1)**, fWeatherTransMin 0.01 (0.01), accel fWeatherTransAccel **16 (4)** | 0x6bca18–0x6bcaa8; GMST dump | ✔ |
| WTHR DATA 20 bytes: byte 3 transition, 11 flags (pleasant 1, cloudy 2, rainy 4, snow 8, aurora 16/32, rain occlusion 64, HUD rain 128), then visual effect, wind direction | xEdit `:13057–13087` | ◇ field names |
| UNAM magic: lightning strike spell + threshold, weather activate spell + threshold; VNAM volatility mult, WNAM visibility mult | xEdit `wbDefinitionsCommon.pas:9897–9910`, `FO4.pas:13101–13107` | ◇ names; data ✔ |
| Script: `Weather.ForceActive(abOverride)`, `SetActive(abOverride, abAccelerate)`, `ReleaseOverride()`, `GetCurrentWeather()`, `GetCurrentWeatherTransition()` | `script_convert.md#weather-holds-reapplication-vs-lock` (verified there against `Weather.psc`) | ◇ here |

### Vanilla FO4 data

| Data | Value | Mark |
|---|---|---|
| WTHR flags | 71 weathers: pleasant 36, cloudy 7, rainy 4, rainy + rain occlusion + HUD rain 4, snow 3, rad storm (24) 3, none 14 | ✔ |
| DefaultClimate | Clear 51, ClearestSkies 13, Overcast 11, Misty 6, Foggy 6, Rain 6, MistyRainy 5, **GSRadstorm 4**; TNAM 30/54/102/126 (5:00–9:00, 17:00–21:00), **volatility 175** | ✔ |
| Weather length | Clear (VNAM 1): 1 + 80 × 22/255 ≈ **7.9 h**; GSRadstorm (VNAM 4): 175 × 4 clamps to 255, **1 h** | ✔ from the formula |
| Regions | 27 RDWT; Downtown, Coastal, marsh, Blasted Forest each list GSRadstorm 2–10 %; Glowing Sea outer 50 % overcast, 50 % rad storm | ✔ |
| Transition of CommonwealthClear / GSRadstorm | DATA[3] 25: 0.01 + 25/255 × 2.99 ≈ **0.30 h** | ✔ |

### Rad storms

| Rule | Source | Mark |
|---|---|---|
| CommonwealthGSRadstorm: UNAM strike spell **RadStormSpell**, activate spell **GlowingSeaPlayerRadiationRadStorm**, thresholds 0; VNAM 4, WNAM 0.7 | WTHR dump | ✔ |
| RadStormSpell: Spell, fire and forget, self; RadiationStormEffectM (Value Modifier on Rads, resisted by RadResistExposure, hidden) **magnitude 5, duration 1**; only if not IsInInterior, current weather GSRadstorm, no ImmuneToRadiation perk, no RadiationHealing keyword | SPEL/MGEF dump | ✔ data |
| GlowingSeaPlayerRadiationRadStorm: Disease type, constant effect, self; Value Modifier on Rads **magnitude 6**; only in region AudioExtGlowingSeaOuter, under GSRadstorm. Overcast and Foggy have their own (6 each) | SPEL/MGEF dump | ✔ data |
| A Disease-type Value Modifier applies magnitude × frame time (0xba0020 → 0xb9fde0 spell type 1; 0xba0070): **6 rads a second** in the outer Glowing Sea under that storm | SPEL 0023EC91 (SPIT type 1, constant, magnitude 6) | ✔ |
| **Strike spell**: cast on the player at each lightning flash (thunder block 0x6be7ac–0x6be912, flash rolled `rand % (weather +0xa76 × global) == 0`, sky mode 2 or 3) when the flash intensity ≥ its threshold (0x56cf90, sole caller 0x6be8ef); RadStormSpell is **5 rads per flash** (duration 1); the activate threshold is never read | UNAM loader 0x56e162 (+0xda8/+0xdb0, +0xdb8/+0xdc0) | ✔ |
| **Activate spell**: every sky update (0x6c3090, from 0x6bc1f6) re-applies the current weather's spell to the player when missing and removes the outgoing weather's | 0xb8a650, 0xb89e90 | ✔ code; ◇ the update runs every frame |
| **Moons**: byte +0x85 (TNAM byte 5): bit 0x80 draws **Masser**, 0x40 **Secunda**, low 6 bits phase days, 8 phases (0x6bf98d, 0x6bfa6d, phase 0x6b5c20). FO4's Masser texture is a **red Mars-like planet**, its Secunda **Earth's Moon** (Textures BA2s, decoded); Fallout4.esm writes 0x44 on 4 climates, 0x03 (none) on 2, 0xC3 on 1 | climate dump | ✔ |
| **WNAM Visibility Mult scales NPC sight range only**: read only in 0x6ba820 (current and outgoing weather blended over the transition; 1.0 unless sky mode 3), whose only caller multiplies the detection visibility term (0xcc0a25 → +0x58, × the visual range at 0xcc1068); the sound range is untouched; no rendering or fog reader. 12 of 53 weathers below 1: rad storms 0.7, fog, mist and rain 0.8–0.9 | WTHR loader 0x56e2c7 | ✔ |

## Ours

| Rule | Ours | Mark |
|---|---|---|
| Climate | `weathers.climate`: a copy of DefaultClimate with FNV's WLST and **TNAM** (sun times, volatility, moons byte) | ✔ `weathers.py:79–91` |
| **Climate globals** | **dropped**: WLST written with global 0 (`weathers.py:86`). NVDefaultClimate's night weather becomes chance 100 against 100: **half of all climate rolls** instead of ≈ 1 % at night, 0 by day. Inside NewVegasRegion (Override, same list) the region's copy, which keeps VNight, decides | ✔ code |
| Weathers | a copy of CommonwealthClear with FNV's colors, fog, imagespaces, clouds; **DATA, SNAM, UNAM, VNAM, WNAM, precipitation are CommonwealthClear's** | ✔ `weathers.py:114–135` |
| Classification | every converted weather is **pleasant**; FNV's 13 cloudy weathers and Honest Hearts' rain lose their class (no rain falls; IsRaining false) | ✔ code |
| Transition | 0.30 h for all; FNV 0.25 h (42 weathers) or 0.01 h (19) | ✔ |
| Weather sounds | FNV SNAM (7 in FalloutNV.esm) dropped; the template's one sound plays | ✔ code |
| **Moon** | FNV's moons byte copied: 68 of 78 FO3/FNV climates write **0x83**, Masser, so **our nights show FO4's red Mars-like planet and no Moon** (FNV's own Masser art ◇ not opened) | ✔ code and textures |
| Visibility | WNAM is CommonwealthClear's 1.0: FNV fog and rain never cut NPC sight (FNV has no such field) | ✔ |
| Duration | volatility 0 × VNAM: 23 h, as FNV | ✔ |
| Regions | `regions.py`: RDAT flags and priority kept, weathers converted, **globals kept** when the build has the global (else 0) | ✔ `regions.py:119–126` |
| Region sounds | weather flags kept; 8 FNV entries play only in non-pleasant weather (flags 14), so they never play under converted weathers | ✔ |
| Emittance | `emittance.py`: a region's first weather's sunlight on a copy of FXLightRegionSunlightWhite | ✔ |
| Commands | ForceWeather/fw → `ForceActive(False)`, SetWeather/sw → `SetActive(False, False)`: **FNV's override flag 1 is dropped** (8 vanilla calls); ReleaseWeatherOverride → `Weather.ReleaseOverride()`; GetIsCurrentWeather, GetCurrentWeatherPercent mapped | ✔ `script_convert/command_rows.py:200–210`, `:323` |
| Rad storms | none converted (FNV has none) | ✔ |

## Summary for the run session

1. **Climate globals are dropped** (`weathers.py:86`): WastelandNV's
   NVDefaultClimate rolls its night-sky weather half the time instead of
   ≈ 1 % at night, wherever no weather region covers the player. Lever: write the global through `builder.globals`, as
   `regions._weathers` does.
2. **Every converted weather is pleasant and dry**: DATA comes from
   CommonwealthClear, so Honest Hearts' rain never falls and FNV's 13 cloudy
   weathers fail cloudy checks and region sounds. Lever: copy FNV DATA
   byte 11 (and fades) into DATA; base rainy weathers on CommonwealthRain
   for its precipitation.
3. **Transitions run 0.30 h** for every weather (FO4 plugin
   fWeatherTransMax 3); FNV runs 0.25 h at 255 and 36 s at 0. Lever: copy
   DATA[3] scaled by (0.25 − 0.01)/(3 − 0.01).
4. **Weather length matches**: FNV and FO4 share 1–23 h by volatility;
   FNV's volatility 0 gives 23 h in both. FO4 adds VNAM (rad storm × 4).
5. **Region pick differs**: FNV re-rolls every region at each climate roll;
   FO4 keeps the current weather if the region lists it. No lever needed.
6. **ForceWeather/SetWeather lose FNV's override flag** (8 vanilla calls,
   such as HVDustStorm); 11 ReleaseWeatherOverride calls then release
   nothing. The False is deliberate for Oblivion, whose scripts re-apply a
   weather every frame, where a lock stranded a storm after its script
   unloaded ([script_convert.md](../commentary/script_convert.md#weather-holds-reapplication-vs-lock));
   FNV's flag 1 is itself a lock that the scripts release. Lever: pass
   FNV's flag through in `command_rows.py:207–210` for FNV/FO3 only, after
   checking each of the 8 calls has a reachable release.
7. **FNV weather sounds (SNAM) are dropped** for the template's sound.
8. FO4 rad storms (4 % of DefaultClimate) give RadStormSpell (5 rads per
   lightning flash) outdoors and 6 rads a second in the outer Glowing Sea
   (read in the exe). FNV has no rad storm; nothing to convert.
9. **Our night sky shows a red planet, not the Moon**: FNV's moons byte
   0x83 sets FO4's Masser bit, and FO4's Masser texture is Mars-like; its
   Moon is Secunda (0x40). Lever: in `weathers.climate` write
   `(b & 0x3F) | (0x40 if b & 0xC0 else 0)` for TNAM byte 5 (0x83 → 0x43,
   FNV's 3-day phase).
