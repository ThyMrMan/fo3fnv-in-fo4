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
| Tier → threshold | Cowardly 1000, Cautious **0.375 (2)**, Average **0.1875 (1)**, Brave **0.0375 (0.5)**, Foolhardy 0 (0x47ed10, 0x47eeb0) ✔; FNV copies the five into globals once, at the first TESAIForm built (0x47ed10, never refreshed) ✔, so the values loaded by then apply (◇ FalloutNV.esm's, its GMST group loading before any NPC_) | ESM 0.375 / **0.15** / 0.0375 (exe 1000 / 2 / 1 / 0.5 / 0), **read through a pointer table** (0x2edba68, Cowardly … Foolhardy) by 0x30c400 (by tier) and 0x30c430 (interpolated, tier clamped 0–4) ✔; at combat start the Confidence AV is stored in the combat object (0xed7200), and 0xed96d0 (from 0xe9ec2e) flees when table(tier + the per-fight modifier, which Cowardly and Foolhardy skip) > the value at +0x70, so Cowardly always flees and Foolhardy never ✔ code (◇ +0x70 is a strength ratio; some early exits unread); the tier rises by 1 only while under 4 and its table value < 100 (0xed94c0), as FO3 ✔ |
| When | see [the FNV flee rule](#fnv-flee-rule): flees while ratio < threshold − m, ratio = its side's strength ÷ the enemy's, refreshed every fCombatThreatRatioUpdateTime **7.5 (5)** s and held at 100 unless hit in the last 120 s; m = random fCombatConfidenceModifierMin..Max **−0.25..1.0 (−0.5..0.5)** per fight ✔ (0x9a1380, 0x9a1060, 0x997600). FO3 (0x82d9d0, 0x835a00): flees while its combat rating < the tier's threshold − the per-fight random modifier, the same rule as FNV's ✔, refreshed on the exe's 5 s, which Fallout3.esm sets to 7.5 ✔ (◇ the rating is FNV's group strength ratio). An Aggression 0 actor compares its combat rating against Confidence (`highprocess.cpp:3236–3257`) ✔ | flee score fAIFleeConfBase 40 + n × −0.5 + lost health × 20 (0x6ca4d0) ✔ code, **dead**: no call, jump or pointer reaches it ✔; per-fight modifier drawn at combat start (0xed70ac) ✔ and **added to the tier** before the interpolated lookup: flees when table(tier + m) > ratio (0xed97db–0xed97f4: tier byte +0x6f, m +0x74, ratio +0x70, which starts at 100 like FNV's) ✔. Fallout4.esm: modifier −0.25..1.0, fCombatThreatRatioUpdateTime 5 ✔; the threat update 0xed9500 (every fCombatThreatRatioUpdateTime, 0xed74c2 / 0xed7697) sets +0x70 to 100 unless the actor was hit in the last 120 s (+0x5c, written by 0xed7780 from the hit paths), then to the combat group's strength ÷ its enemies' (+0x88 / +0x94), as FNV ✔ |
| Where to | an ally 1000–3000 (1536–4096) away no nearer the enemy (0x99ebe0) ✔; cover, door, normal distances 1000/2000, 1400, 1400 | settings only (no CSTY flee fields): ally 1536–4096, exterior / interior 5000 / 3000 ✔ |
| How long | waits fCombatFleeWaitTime **30 (60)** (0x97cdb0) ✔; safe after 30 s ✔; +1 tier (0x9a1280, only while tier < 4 and its threshold < 100) when hit while fleeing (0x99a6b0, from the hit handler 0x89a760), when a threat update finds an enemy within fCombatFleeBoostConfidenceTargetRadius 512 (0x9a1060), or on reaching a normal-distance flee point (`combatprocedureevade.cpp:545`) ✔; it fights again once the ratio ≥ the new tier's threshold − m ◇; "when healed" (wiki) not found ◇; FO3 raises the tier only while that tier's threshold is under 100, so a Cowardly actor never steps up (0x82c7d0) ✔ | fAIFleeSuccessTimeout 120, fFleeIsSafeTimer 30 ✔ names; +1 tier (0xed94c0, FNV's rule) only from the flee tree's two "Boost Confidence" nodes (built at 0xf5f6b0: after the hide, and in the flee selector) ✔; no step on a hit or a near enemy, no boost-radius setting ✔ |
| Dead | fAIFlee* and fAICombatFleeScoreThreshold have no reader ✔ | fAICombatFleeScoreThreshold, iAIFleeMaxHitCount, fCombatFleePanicChance: no reader ✔ |

CSTY "Flee Based on Personal Survival": 0 of 84 FNV, 0 of 48 FO3 styles ✔.

### <a id="fnv-flee-rule"></a>The FNV flee rule, read

All ✔ in `references/fnv_decomp` unless marked.

1. **At combat start** (combat state built at 0x997600): ratio = 100, m =
   RandomFloat(fCombatConfidenceModifierMin, Max), FalloutNV.esm and
   Fallout3.esm **−0.25 .. 1.0** (exe −0.5 .. 0.5), and the threat timer
   starts at a random 0 .. fCombatThreatRatioUpdateTime. The tier is set to
   the actor's Confidence actor value (0x997c30).
2. **Every fCombatThreatRatioUpdateTime, 7.5 s in both plugins (exe 5)**
   (0x998a50 → 0x9a1060): if hit in the last 120 s (the timestamp at +0xa0,
   reset by the hit handler 0x89a760 → 0x97f7f0 → 0x99a6b0) and not
   Frenzied (Aggression 3), ratio = the combat group's summed member strength
   (0x98cb30; the actor's own live value, other members' stored values, ◇
   fleeing members left out) ÷ the group's enemy strength (+0xc8, 0x9a1260 ◇).
   Otherwise the ratio stays as it was, 100 until first hit. One actor's
   strength is DPS × health ÷ (1 − armor term) (0x8acbe0).
3. **Flee test** (0x9a1380), polled by the combat move update (0x97e4b0,
   flee = action 5) and the planner's world state 15: flee while
   **ratio < T(tier) − m**, the subtraction only when T > 0. So Cowardly
   (1000) always flees, Foolhardy (0) never, and a positive m makes the actor
   braver by a flat amount: with m uniform in −0.25 .. 1.0, fleeing is possible
   at all in only **50 % of fights for Cautious, 35 % for Average, 23 % for
   Brave** (m < T), and then below a ratio of at most T + 0.25.
4. **Steps back up** one tier (0x9a1280: only while tier < 4 and T(tier) < 100,
   so never from Cowardly) when hit while fleeing, when an enemy is within
   fCombatFleeBoostConfidenceTargetRadius 512 at a threat update, or on
   reaching a normal-distance flee point. The controller then re-plans
   (0x97f200); with the new, lower T the test in 3 usually fails and it fights ◇.
5. An Aggression 0 actor that meets a hostile one avoids it when its own
   combat rating ÷ the other's < T(Confidence) (0x8ff350,
   `highprocess.cpp:2214`).

**FO4 differs in step 3**: it looks up table(tier + m) interpolated between
tiers (0x30c430), so m moves the actor along the tier scale instead of
subtracting from the threshold. An Average actor with m = 1 is Brave in FO4
(0.0375, can still flee) but cannot flee in FNV (0.1875 − 1 < 0).

## Helping allies

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| Who | Assistance 1 helps an Ally, 2 a Friend or Ally; teammates follow the player (`GetShouldHelp` 0x8b0970) ✔ | same enum ✔ |
| Range | whatever it detects, no distance setting ✔: in its detection pass (`HighProcess::ActorEntity` 0x8ff350, `highprocess.cpp:2150–2197`) an actor joins an ally's fight when it detects the ally above fSneakSeenMin **0**, the ally detects its own opponent, the ally's combat group is active and not its own, and 0x992530 passes: GetShouldHelp(ally), it would help none of the ally's group's targets, and it is hostile to none of the group's members. If the player is in the ally's group and the observer's is not, it also needs fewer than iCombatTargetPlayerSoftCap **15** (◇ actors on the player; the decomp names the left side the player's level) ✔ | the ally's attacker within fDetectionCheckShouldHelpTargetDistance **8192**; a dead ally seen in the last 5 s also triggers it (0xd2c9be, 0xd2ca47) ✔ |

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
| Flee settings | carried (`combat_feel.CARRIED`): the five fConfidence\* (Average 0.15 → 0.1875), fCombatThreatRatioUpdateTime 5 → 7.5, modifier −0.25..1.0 |
| Flee rule | F3NV.dll 6 (`flee.cpp`, [flee rule](../fork/fo4_combat_feel.md#flee-rule)), on once `F3NV_NewGame` calls `F3NV_Combat.SetFleeRules`: the Flee Link's lookup (0xed97ef) answers T(tier) − m, and a fleeing actor steps a tier up when hit or when its target is within fCombatFleeBoostConfidenceTargetRadius 512 at a threat update. In code, not built or played. A DLL dependency: without it FO4's rule plays on the carried settings |
| Gap | the radius is tested against the actor's own target, FNV's against every enemy of the group ◇; FO4's tree also steps up after a hide (its Boost Confidence nodes); FO4's first threat update runs at once, FNV's after a random 0..7.5 s |

## Summary for the run session

1. **Partial cover chances become always**: 6 FNV styles (10, 50, 65 %)
   take cover every time. FO4 has no chance field ✔: CSCV only sets the
   search distance (0x101bf40: lerp(CSCV, 128, 4096) when > 0, else no
   cover; × fCombatCoverSearchDistanceMult 1.5 at 0xfbffdd), and the wait,
   advance and blind-fire odds are game settings blended by the style's
   Defensive / Offensive mults (0x101b390). Scaling CSCV would shorten the
   search, not make cover a roll; no record lever exists.
2. **FO4 NPCs flee more often than FNV's**
   ([the FNV rule](#fnv-flee-rule)). Both start the ratio at 100, both draw
   a per-fight modifier of −0.25..1.0, but FNV subtracts it from the tier's
   threshold (an Average NPC can flee in only 35 % of fights) while FO4 adds
   it to the tier and interpolates (an Average NPC can flee in every fight,
   at worst on Brave's 0.0375). Carrying fConfidenceAverage 0.1875 and
   fCombatThreatRatioUpdateTime 7.5 makes the table and timing FNV's, not the
   rule. No setting reproduces the subtraction: modifier 0..0 removes it in
   both senses (FNV's braver fights and its more cowardly ones), and no table
   can be blended into T − m (at tier + m = 2.0 Cautious with m = 1 needs
   −0.625, Average with m = 0 needs 0.1875). **Now in code** (F3NV.dll 6,
   [flee rule](../fork/fo4_combat_feel.md#flee-rule)), with the settings
   carried; FO4 already holds the ratio at 100 until the actor is hit (read,
   0xed9500).
3. **FO4 allies join from up to 8192 units** against the attacker; FNV only
   what each one detects (above fSneakSeenMin), and only if it is hostile to
   none of the ally's group and would help none of its enemies. Expect larger
   fights.
4. FNV's flee distances (ally 1000–3000) and 30 s wait are not written;
   FO4's 1536–4096 apply.
