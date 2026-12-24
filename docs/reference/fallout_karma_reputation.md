# Karma and reputation: Fallout 3 / New Vegas engine rules against ours

What the engine does with karma and FNV's faction reputation, checked
against our standings system ([standings](../fork/fo4_pipeline.md#standings)).
Fallout 4 has neither, so ours is all script. Kill karma, steal karma and
crime infamy are in
[fallout_crime_and_aggression.md](fallout_crime_and_aggression.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`). Setting defaults from the GECK's list
(`fo3fnv_export/falloutnv_engine_settings.json`); plugin overrides noted.
`Fallout3.exe` 1.7.0.4 has the same karma change (0x8c2b30: ±1000 clamp,
major message at ±250, sound even at the cap), alignment bands
(0x6e65b0), 3 × 30 titles (0x6e66e0) and disposition karma term
(0x57e5f0) ✔; FO3's kill karma is on
[crime](fallout_crime_and_aggression.md).

## Karma

| Rule | Source | Mark |
|---|---|---|
| Every change goes through one function: RewardKarma, kills, theft, locks, terminals. **Clamped to ±1000**; a HUD message (major above iKarmaChangeThreshold 250, else minor; "You've gained / lost Karma!") with its icon, and the UIKarmaUp / UIKarmaDown sound, even at the cap. | 0x94fd30 (`playercharacter.cpp:24640`) | ✔ |
| Labels: very evil ≤ −750, evil ≤ −250, very good ≥ 750, good ≥ 250, else neutral. | 0x47e040 (`tesactorbasedata.cpp:973`) | ✔ |
| Titles: three kinds (good, neutral, evil) by level − 1, capped at level 30. FalloutNV.esm sets 53 sKarmicTitle, Broken Steel 30. | `tesactorbasedata.cpp:726`; exe table | ✔ |
| **Karma's only engine effects**: the Pip-Boy, kill karma by alignment, the −5 for theft, locks and terminals (waived for evil owners), `GetIsAlignment`, and NPC **disposition** (+ 0.002 × karma × (Responsibility − 50) ◇ roles). Companions and NPC reactions are dialogue conditions (GetActorValue Karma: 269 FO3 INFO lines, 42 FNV) and scripts. | every caller of 0x47e040 | ✔ |

## Reputation (FNV)

| Rule | Source | Mark |
|---|---|---|
| Each REPU: a maximum, fame, infamy. Rank per kind by points ÷ maximum: 1 from 0.15, 2 from 0.5, 3 from 1.0; a 4 × 4 grid gives the title. | `tesreputation.cpp:421`; 0x616a90 | ✔ |
| **AddReputation / RemoveReputation take only 1–5** (bumps 1, 2, 4, 7, 12; any other value does nothing); Add caps at the maximum, Remove floors at 0; AddReputationExact caps, RemoveExact floors. Add and Remove show the HUD line and the title box on a rank change. | 0x615c90, 0x615fa0, 0x615730, 0x615a00 | ✔ |
| **SetReputation stores the value raw: no clamp, no message.** | 0x615580 ◇ name by elimination | ✔ |
| The engine only adds infamy for crimes (major 30, minor 2); never fame. Hostility at Vilified, hit squads: scripts (`VFreeformNCRCFScript`, `VFactionSquadMasterSCRIPT`). | `alarmpackage.cpp:221`, `tesfaction.cpp:666` | ✔ |
| Conditions: GetReputation (573) raw points, 1 = fame; GetReputationThreshold (575) the title axis; **GetReputationPct (574) a 0–1 fraction**. No GetKarma: GetActorValue Karma (AV 23) or GetIsAlignment (474). | `tesconditionfunctions.cpp:5072, 5101, 22007` | ✔ |

## Ours

Matches ✔: the 16 title cells (`TES4_Reputation.Title`), rank cut-offs,
bump amounts, the floor at 0, the karma page's thresholds and titles
(`F3NV_KarmaPage`), kill and theft karma clamped to ±1000 in
`F3NV_FalloutStandings.ModKarma`.

| Gap | Where |
|---|---|
| **RewardKarma is not clamped to ±1000** | `TES4Polyfill.ModKarma` (`overrides/TES4Polyfill.psc:494`) |
| **Karma changes show no message and play no sound** | no code mentions UIKarma, sKarmaMajor/Minor or iKarmaChangeThreshold |
| AddReputation with a value outside 1–5 adds it raw (FNV: nothing), e.g. `addreputation RepNVCaesarsLegion 1 10` in an FNV INFO | `TES4_Reputation.Bump` |
| Points are not capped at the maximum, so GetReputation and Pct can exceed it (ranks unaffected) | `TES4_Reputation.Set` |
| **SetReputation announces** (81 FalloutNV.esm result lines: disguises, Novac) where FNV is silent | maps to the announcing `Set` override |
| GetReputationPct returns × 100; the 2 Lonesome Road conditions (> 1.0, < 2.0) are not converted (only 573 and 575 are mapped) | `TES4_Reputation.Pct`; `conditions_falloutnv.py:94` |
| `ModAV`/`SetAV Karma` in scripts (verified in both exes: `actorvalue.cpp:83` and `f3blk_005a0000_o2.cpp:10109` register Karma with flag `0x4000`, so `ModAV`/`SetAV`/`ForceAV`/`DamageAV`/`RestoreAV` all refuse to modify Karma and never route through `RewardKarma`) | `script_convert/commands.py` `_karma_call` stays silent |
| Disposition has no karma term ◇ | `standings.DISPOSITION_SETTINGS` |

## Summary for the run session

1. **Karma changes are silent**: no "You've gained Karma!" line, icon or
   sound. Lever: in both ModKarma paths, show the major or minor message
   by |change| > 250 and play UIKarmaUp/Down.
2. **RewardKarma can push karma past ±1000** (`TES4Polyfill.ModKarma` has
   no clamp).
3. **SetReputation shows HUD lines FNV never shows** (81 result lines);
   it needs a silent store.
4. AddReputation outside 1–5 should do nothing; Add should cap at the
   maximum; Pct should return 0–1.
5. Changes to `script_convert/static_scripts/` rebuild `--scripts-only`
   for every masterless plugin.
