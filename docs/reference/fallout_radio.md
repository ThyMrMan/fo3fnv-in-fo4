# Radio stations: Fallout 3 / New Vegas against Fallout 4

Which stations reach the player, how static is computed, and what a station
plays, checked against our radio build
([fo4_radio.md](../fork/fo4_radio.md), which this page confirms and adds to).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`). XRDO counts read from the ESMs (the export
drops it). `Fallout3.exe` 1.7.0.4 has the same range types (0x5b2990),
signal ramp (0x8e7650), signal-found notice and radius-0 rule ✔.

## FNV / FO3

| Rule | Source | Mark |
|---|---|---|
| A station is a TACT flagged Radio Station (0x20000), optionally Non-Pipboy and Cont. Broadcast; each placed ref has XRDO: radius, range type (Radius, Everywhere, Worldspace + linked interiors, Linked interiors, Current cell), static %, position ref | xEdit `wbDefinitionsFNV.pas:4904, 7650` | ✔ |
| In range, per type: Radius by straight distance outdoors, **by path distance through doors from an interior**; Everywhere always; Worldspace its worldspace and interiors reaching it; the cell types by cell. A disabled station is skipped only while the player is in a worldspace | `FindRadioStations` 0x4ff1a0 (`bgstalkingactivator.cpp:38–163`) | ✔ |
| **Signal** (Radius only): s = 1 − static% ÷ 100, or 1 − `fRadioStaticAtOuterRadiusPct:Audio` (INI, default **0.1** in FO3's exe at 0x11148f4; neither game's `Fallout_default.ini` overrides it) **when static% is 0**, so the fade starts at 0.9 r; power = 100 − (d/r − s) ÷ (1 − s) × 100 past s | `UpdateRadioSignals` 0x833d00 (`falloutradio.cpp:598–627`) | ✔ |
| First found: `UIRadioSignalFound` sound and a message | | ✔ / ◇ text |
| Content: the station talks to itself; RadioHello ◇ (type 7) unless a topic is given; songs are INFO responses | 0x837060, 0x8372e0 | ✔ |

FNV 87 TACT, 39 radio (14 Non-Pipboy, 28 Cont. Broadcast), 19 placed (8
Pip-Boy); FO3 49 / 22 (2, 19), 24 placed (21 Pip-Boy) ✔.

## FO4

`RadioTransmitter` ACTI; XRDO on the ref: frequency, min and max weak
distance, Ignores Distance Checks; 70 vanilla refs ✔. Receivers and Diamond
City Radio as in [fo4_radio.md](../fork/fo4_radio.md).

## Ours

`radio.xrdo_data`: Radius → min weak r × (1 − static %), max r ✔ (the
engine's ramp when static % > 0); local types → their cell, 17,800 reach;
**any other type or radius ≤ 0 → Ignores Distance Checks** ✔ code.

| Gap | Note |
|---|---|
| **Static 0 % on a Radius station**: min = max = r, a hard cut | FO3 `MS16Vault101ExternalRadio` (25,000), `MS18RadioSignal` (7,000), FNV `RepconRadioStation`; the engine fades them by the INI setting |
| **`MuseumTech01Talker` (FO3, Radius, radius 0)** is heard everywhere | the engine never hears it (distance < 0) ◇ placed |
| Worldspace type → everywhere | 0 refs in either master; DLCs not censused |
| Interior distance | FNV paths through doors; **FO4 uses straight-line distance** to the listener (0x1644c60), muting at the max distance and feeding X3DAudio; no door pathing ✔, no occlusion setting found ◇: a radio is heard through walls at its straight-line distance |
| TACT Radio Template (INAM), Cont. Broadcast | not handled; no engine use of Cont. Broadcast found |

## Summary for the run session

1. **Radius stations with 0 % static cut off hard** (Vault 101 external
   radio, MS18 signal, Repcon). Lever: when static is 0, use a fixed ramp
   fading over the last 10 % of the radius (the INI default 0.1).
2. **FO3's MuseumTech01Talker (radius 0) plays everywhere**; FNV never
   hears it. Lever: radius ≤ 0 on a Radius station → not a broadcaster.
3. Worldspace stations would be heard in every worldspace (none in the
   masters today).
