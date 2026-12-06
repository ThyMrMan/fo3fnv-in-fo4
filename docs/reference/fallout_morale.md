# Fleeing, helping allies, cowering and cover: Fallout 3 / New Vegas against Fallout 4

When an NPC runs, who joins a fight, cowering and yielding, and cover, with
what we convert. Aggression and aggro radii are in
[fallout_crime_and_aggression.md](fallout_crime_and_aggression.md), firing in
[fallout_ranged_combat.md](fallout_ranged_combat.md), followers in
[fallout_followers.md](fallout_followers.md).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ GECK wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240. Settings are written **plugin value (exe default)**.
`Fallout3.exe` 1.7.0.4 (Ghidra) was read for the flee rules marked FO3.

## Confidence and fleeing

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Tier → threshold | Cowardly 1000, Cautious **0.375 (2)**, Average **0.1875 (1)**, Brave **0.0375 (0.5)**, Foolhardy 0 (0x47ed10, 0x47eeb0) ✔ | ESM 0.375 / **0.15** / 0.0375 (exe 1000 / 2 / 1 / 0.5 / 0), **read through a pointer table** (0x2edba68, Cowardly … Foolhardy) by 0x30c400 (by tier) and 0x30c430 (interpolated, tier clamped 0–4) ✔; at combat start the Confidence AV is stored in the combat object (0xed7200), and 0xed96d0 (from 0xe9ec2e) flees when table(tier + the per-fight modifier, which Cowardly and Foolhardy skip) > the value at +0x70, so Cowardly always flees and Foolhardy never ✔ code (◇ +0x70 is a strength ratio; some early exits unread); the tier rises by 1 only while under 4 and its table value < 100 (0xed94c0), as FO3 ✔ |
| When | flees when its side's (health × DPS) ÷ the enemy's falls below the threshold ▫; Cowardly always, Foolhardy never; checked every 5 s, not before it is hurt, with a random per-fight modifier ▫. FO3 (0x82d9d0, 0x835a00): flees while its combat rating < the tier's threshold − the per-fight random modifier, on a 5 s timer ✔ (◇ the rating is health × DPS). An Aggression 0 actor compares its combat rating against Confidence (`highprocess.cpp:3236–3257`) ✔ | flee score fAIFleeConfBase 40 + n × −0.5 + lost health × 20 (0x6ca4d0) ✔ code, **dead**: no call, jump or pointer reaches it ✔; per-fight modifier drawn at combat start (0xed70ac) ✔ |
| Where to | an ally 1000–3000 (1536–4096) away no nearer the enemy (0x99ebe0) ✔; cover, door, normal distances 1000/2000, 1400, 1400 | settings only (no CSTY flee fields): ally 1536–4096, exterior / interior 5000 / 3000 ✔ |
| How long | waits fCombatFleeWaitTime **30 (60)** (0x97cdb0) ✔; safe after 30 s ✔; returns with +1 tier when attacked, an enemy comes within 512, or healed ▫; FO3 raises the tier only while that tier's threshold is under 100, so a Cowardly actor never steps up (0x82c7d0) ✔ | fAIFleeSuccessTimeout 120, fFleeIsSafeTimer 30 ✔ names |
| Dead | fAIFlee* and fAICombatFleeScoreThreshold have no reader ✔ | fAICombatFleeScoreThreshold, iAIFleeMaxHitCount, fCombatFleePanicChance: no reader ✔ |

CSTY "Flee Based on Personal Survival": 0 of 84 FNV, 0 of 48 FO3 styles ✔.

## Helping allies

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Who | Assistance 1 helps an Ally, 2 a Friend or Ally; teammates follow the player (`GetShouldHelp` 0x8b0970) ✔ | same enum ✔ |
| Range | whatever it detects ◇ (no distance setting) | the ally's attacker within fDetectionCheckShouldHelpTargetDistance **8192**; a dead ally seen in the last 5 s also triggers it (0xd2c9be, 0xd2ca47) ✔ |

FalloutNV.esm Assistance 0 / 1 / 2: NPC_ 1,357 / 669 / 1,790, CREA 663 / 307
/ 608; Fallout3.esm NPC_ 572 / 341 / 734 ✔.

## Cowering and yielding

- FNV has no cower state; cowards flee. Cowering is authored: Flee Not
  Combat packages with no target, and cower idles ✔.
- fCombatYieldTime 10, RetryTime 600 and the Yield / AcceptYield topics
  exist in both games; FNV's reader not traced ◇, FO3 reads them in the
  player update (0x8c6520 → 0x8b10c0, retry 0x8c99a0) ✔, FO4 reads it
  (0xd6f48e) ✔.
- FO4 adds bleedout for essentials and intimidation scaled by Confidence.

## Cover

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Use | yes: reload-in-cover rules, range × 1.5 (`combatprocedurebeincover.cpp`, `combatstate.cpp:10064`) ✔ | full cover system (~100 settings) ✔ |
| Style | CSSD Cover Search Radius and **Take Cover Chance**: FNV 84 styles: 0 on 60, 100 on 18, 50 on 4, 65 and 10 one each ✔ | CSCV search mult: 128 + (4096 − 128) × mult; no chance ✔ |

## Ours

| Rule | Ours |
|---|---|
| Confidence, Aggression, Assistance | tier for tier: `actor_data.aidt` → `actors_falloutnv.aidt_tiers` / `assistance` |
| Cowering | `packages.cowers`: a targetless Flee Not Combat → HoldPosition with `F3NV_CowerPackage` (Confidence 0 while it runs); `packages.combat_list` for Cowardly patrollers |
| Cover | `combat_styles._ranged`: CSCV from the search radius; **0 when Take Cover Chance is 0, else full** ✔ code |
| Flee distances, wait | FO4's defaults; nothing written |

## Summary for the run session

1. **Partial cover chances become always**: 6 FNV styles (10, 50, 65 %)
   take cover every time. FO4 has no chance field ✔: CSCV only sets the
   search distance (0x101bf40: lerp(CSCV, 128, 4096) when > 0, else no
   cover; × fCombatCoverSearchDistanceMult 1.5 at 0xfbffdd), and the wait,
   advance and blind-fire odds are game settings blended by the style's
   Defensive / Offensive mults (0x101b390). Scaling CSCV would shorten the
   search, not make cover a roll; no record lever exists.
2. **Fleeing works like FNV's, on FO4's thresholds**: FO4 reads
   fConfidence\* through a pointer table and flees when the tier's value
   beats a combat-strength value (0xed96d0); Cowardly always, Foolhardy
   never. Fallout4.esm's Average is 0.15 against FNV's 0.1875, so Average
   NPCs flee a little later. (The earlier "never read" came from an xref
   tool that misses pointer-table reads.)
3. **FO4 allies join from up to 8192 units** against the attacker; FNV only
   what each one detects. Expect larger fights.
4. FNV's flee distances (ally 1000–3000) and 30 s wait are not written;
   FO4's 1536–4096 apply.
