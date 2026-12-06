# Map markers, discovery, the compass and quest targets: Fallout 3 / New Vegas against Fallout 4

When a marker is discovered and what that gives, what the compass shows,
which quest targets appear, and what we write. Fast travel time and healing
are in [fallout_sleep_wait_travel.md](fallout_sleep_wait_travel.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are written
**plugin value (exe default)**.

## Discovery

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Radius | inside the marker's XRDS; without one iMapMarkerRevealDistance 1000 (`hudmainmenu.cpp:9063`, `tesobjectrefr.cpp:12780`) ✔ | the same, 1000 (0x5617db) ✔ |
| Gives | Discovered + Visible, HUD line and sound, a stat, **iXPRewardDiscoverMapMarker 10** XP ✔ | **20** ✔ |
| Types | 15 (FNV uses 13, FO3 14) | 66; `placement.MARKER_TYPES` maps each by kind ✔ |
| Flags | 0x01 visible, 0x02 can travel, 0x04 hidden from Show All; FNV ships all 189 with 0, FO3 38 visible, 5 visible + travel ✔ | the same bits, + 0x08 location name ✔ |
| **ShowMap** | **Visible always; can travel only with a nonzero second argument (default 0)**; "map marker added" message (0x5c8620) ✔ | `AddToMap(abAllowFastTravel = false)` |
| ShowAllMapMarkers | show, travel, skip-hidden (all default 1) (0x5b6d40) ✔ | — |

XRDS absent: 66 of 189 FNV and 119 of 206 FO3 markers ✔.

## Compass

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Markers | within iMapMarkerVisibleDistance 20000 ✔ | fHUDCompassLocationMaxDist 20000 ✔ |
| Actors | up to iHUDMaxCompassNPCTicks 10, enemies red; **1500 while sneaking, 3000 otherwise**; Chameleon / invisible hidden unless perk entry 69 (`hudmainmenu.cpp:9238–9289`) ✔. **FO3** (0x934740, decompiled): **1500 in an interior, 3000 outside** (fSneakMaxDistance × fSneakExteriorDistanceMult 2, by the player cell's interior bit), no sneak test and no perk-69 check ✔; reveal radius, discovery XP, ShowMap, ShowAllMapMarkers and the 20000 marker range match FNV ✔ | **Perception × 256 + 1576** (2856 at PER 5), no sneak term (0x9d0460) ✔; on difficulty 6 (Survival) it uses fSurvivalPerceptionCompassMult / Base instead (0x9d0490), both 0 in the exe and unset in Fallout4.esm, so **the range is 0 in Survival** ✔ (◇ that this hides every actor tick) (exe defaults 128 / 768; Fallout4.esm 256 / 1576) |
| Quest markers | only the **active** quest's targets, conditions checked ◇ (`playercharacter.cpp:31069`) ✔ | aliases |

## Quest targets

QSTA: FNV's one flag is 0x01 Compass Marker Ignores Locks; FO4 has the same
bit, + Hostile 0x02, Straight Line 0x04 ✔. Ours (`spike/quest.py`
`objectives`): each target reference becomes a forced alias with converted
conditions; `records.py:394` writes **flags 0** ✔. 105 of FNV's 1,469
targets set 0x01 ✔.

Fast travel refusals: as in the sleep page; FNV Hardcore does not block
fast travel, FO4 Survival does ✔ strings.

## Ours

| Rule | Ours |
|---|---|
| Markers | `spike/placement.py`: XMRK, FNAM, FULL, TNAM (type mapped), XRDS copied; played ([fo4_pipeline.md#ownership](../fork/fo4_pipeline.md#ownership)) |
| Discovery XP | FO4's 20; no override |
| **ShowMap** | `script_convert/command_rows.py:958` emits **`AddToMap(true)`** ✔: 127 of 129 ShowMap lines (some counted twice) have no second argument, so ours can fast travel at once; FNV only after walking there |
| Quest target flags | **0** (105 Ignores Locks lost) |
| Compass range | FO4's; nothing written |

## Summary for the run session

1. **ShowMap makes markers fast-travel targets at once**; FNV only shows
   them. Lever: emit `AddToMap({b1})` with 0 as the default
   (`command_rows.py:958`).
2. **QSTA "Compass Marker Ignores Locks" dropped** on 105 FNV targets; the
   bit is the same in FO4: copy it in `records.py:394`.
3. Discovery gives 20 XP, FNV 10 (`iXPRewardDiscoverMapMarker`, already in
   the inbox).
4. Compass enemy ticks reach 2856 by Perception and do not shrink while
   sneaking (FNV 3000 / 1500; FO3 3000 outside, 1500 in interiors).
