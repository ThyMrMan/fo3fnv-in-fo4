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
| **Signal** (Radius only): s = 1 − static% ÷ 100, or 1 − `fRadioStaticAtOuterRadiusPct:Audio` (INI, default **0.1** in both exes (FO3 0x11148f4, FNV 0x101e2bc); neither game's `Fallout_default.ini` overrides it) **when static% is 0**, so the fade starts at 0.9 r; power = 100 − (d/r − s) ÷ (1 − s) × 100 past s | `UpdateRadioSignals` 0x833d00 (`falloutradio.cpp:598–627`) | ✔ |
| First found: `UIRadioSignalFound` sound and a message | | ✔ / ◇ text |
| Content: the station talks to itself; RadioHello ◇ (type 7) unless a topic is given; songs are INFO responses | 0x837060, 0x8372e0 | ✔ |

FNV 87 TACT, 39 radio (14 Non-Pipboy, 28 Cont. Broadcast), 19 placed (8
Pip-Boy); FO3 49 / 22 (2, 19), 24 placed (21 Pip-Boy) ✔.

## FO4

`RadioTransmitter` ACTI; XRDO on the ref: frequency, min and max weak
distance, Ignores Distance Checks; 70 vanilla refs ✔. Receivers and Diamond
City Radio as in [fo4_radio.md](../fork/fo4_radio.md).

### <a id="fo4-signal"></a>The signal

0xbe6b30 (Ghidra) gives each receiver and transmitter a signal ✔:

- Ignores Distance Checks: 1, at any distance, in any worldspace.
- Same interior, or the same worldspace (a child worldspace counts as its
  parent): the straight distance d between them.
- Otherwise: d is the length of a path through doors (0xbe5c80 asks the path
  finder, one search a frame; 0xbe26e0 reads the result), so an interior
  hears a nearby outdoor station as in FNV, and a place no door leads to
  hears nothing.
- Signal = (d − max) ÷ (min − max), kept within 0 and 1; within max it is at
  least fRadioMinSignalLevel **0.05**. Past max it is not heard.

**Which transmitters count, and what the Pip-Boy picks** (Ghidra, 1.11.240) ✔:

- A reference with XRDO is a transmitter only while a running quest's
  alias holds it (0x14062bf70 alias fill, 0x1402abad0 quest start,
  0x140bdb9d0 unregisters at quest stop). An unaliased one is never heard.
- The picker (0x140bddb90) takes, among the transmitters in reach, the one
  whose frequency is nearest the dial within `fRadioStationFuzzyRange`
  **0.5**; `IsPlayerListening f` (0x1405addd0) is 1 when that pick is
  within **0.01** of f.
- A signal is rechecked every `fRadioRadiusCheckInterval` **0.5 s** when
  something moved (`fRadioStaleLocInterval` 1 s when nothing did). A path
  search through doors re-runs every `fRadioPathSearchInterval` **5 s**,
  ×`fRadioPathSearchFailTimeMult` **4** after a failure, and the old reach
  is kept meanwhile.
- A step plays only to receivers that hear the scene's speaker
  (0x140bdb190).

<a id="fo4-picker"></a>**One picker for the Pip-Boy and placed radios, with no
band** (Ghidra, 1.11.240) ✔:

- The picker (0x140bddb90) walks every listed transmitter and keeps one
  whose frequency is within `fRadioStationFuzzyRange` of the dial
  (|dial − f| ≤ fuzzy, so a station exactly 0.5 away still counts) and nearer
  than the best so far, if its signal (0xbe6b30) reaches. Nothing in it reads
  the band or any Pip-Boy flag; FO4's XRDO has none.
- It runs for the Pip-Boy (0x140be3870, after `Game.SetPlayerRadioFrequency`,
  0x140bdaa30 → 0x140be5fe0, which writes the dial unclamped) and for each
  placed receiver whose pick a change touches (0x140bd9f60). So the Pip-Boy
  tuned by script to a lounge's 8.5 in the casino picks what a speaker there
  picks: `IsPlayerListening` measures a Non-Pipboy station's reach too. Only
  the Pip-Boy's own tuning stays within the band, and its reach of an off-band
  transmitter lags after a teleport ([below](#fo4-off-band)).
- `IsPlayerListening f` (0x1405addd0 → 0x140bdad90) reads the Pip-Boy's pick
  (+0x48), not the dial; `GetPlayerRadioFrequency` (0x1405a8710) reads the dial.
- A transmitter counts its registrations (+0x3c). 0x140bd9f60 takes one away;
  at zero it unlists the transmitter and picks again for every receiver on
  it, so a station held by two quests' aliases stays listed until both stop.

<a id="fo4-off-band"></a>**The band only gates the Pip-Boy's refresh** (Ghidra, 1.11.240) ✔:

- Each listener keeps a reach per transmitter, read again only when its timer
  runs out: `fRadioRadiusCheckInterval` 0.5 s after a direct reading,
  `fRadioPathSearchInterval` 5 s after a path search, × 4 after a failed one
  (0xbe1100 counts the timers down, 0xbe6b30 and 0xbe26e0 set them).
- For the Pip-Boy only, and only for transmitters from
  `fPipboyRadioMinFrequency` to `fPipboyRadioMaxFrequency` (0x140828d40,
  0x140828d50: 80 to 110): every update (0xbdc730 → 0xbdd9a0) adds it to or
  drops it from the Pip-Boy's list (0xbe23c0, 0xbe5720), and after a load or
  cell change (0xbd97f0 → 0xbddf20) its timer is zeroed, so the reach is read
  again at once.
- An off-band transmitter is read for the Pip-Boy only by the picker, from
  that cache. After a teleport the Pip-Boy keeps the reach it had before until
  the timer ends: up to 20 s when it was a failed path search, longer while a
  search is still running.
- A receiver has no such refresh either, but stands still: its first reading
  is made where it plays.

Measured on the 2026-12-16 17:07 new-game run (`zz_nv_world/00_radio`): tuned
to 8.5 at WastelandNV (23, 9), then `coc FNV_ULCasino`, `IsPlayerListening 8.5`
stayed 0 for 20 s, while the lounge's program began 4.4 s after the casino
loaded (Heard through a speaker, the Pip-Boy not listening) and said its first
line for 4.1 s (an unheard station's line ends in about 17 ms). The case now
tunes to 8.5 inside the casino.

**Min and max must differ.** When they are equal the division gives −∞
within reach, so every listener gets the 0.05 minimum, even beside the
transmitter. No working vanilla reference has them equal: a sharp edge is
max − 1 (4999 / 5000, 512 / 513; census of Fallout4.esm's XRDO).

## <a id="ours"></a>Ours

`radio.xrdo_data`: Radius → min weak r × (1 − static %), 0.9 r without
static, max r ✔ (the engine's ramp); local types → their cell, 17,799 to
17,800; Worldspace → 999,999 to 1,000,000; Everywhere → Ignores Distance
Checks ✔ code. Until 2026-12-13 static 0 and the local types wrote equal
distances, so FO4 played them at its weakest signal throughout
([above](#fo4-signal)): 3 Radius stations (`MS16Vault101ExternalRadio`,
`MS18RadioSignal`, Repcon's outdoor one) and 7 local ones (FO3's two Vault
101 PA references, `MQ04RadioBroadcast`, two `HD00HouseRadio`; FNV's Repcon
and Ultra-Luxe). Not played.

| Gap | Note |
|---|---|
| A local station near a door | FNV keeps it to interiors; FO4 also follows doors, so it can reach outdoors within 17,800 of path |
| A radio's own sound | 0x1644c60 measures the straight line from a playing radio to the listener, so a radio is heard through walls ✔; this is the sound, not the signal |
| TACT Radio Template (INAM), Cont. Broadcast | not handled; no engine use of Cont. Broadcast found |

## Summary for the run session

1. **Stations without static, and local ones, played at FO4's weakest
   signal** (10 references). Fixed in code ([ours](#ours)).
2. `MuseumTech01Talker` (radius 0) is no gap: its talking activator is not
   flagged Radio Station, so it gets no transmitter.
3. The Pitt's `DLC01AshurSpeakers` (Worldspace) was heard in every
   worldspace. Fixed in code.
