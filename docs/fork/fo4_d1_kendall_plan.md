# Plan: why Officer Kendall still loses to three radroaches (PLAN 2026-12-05)

**Status:** PLAN. Nothing below is built. Row: [D1](fo4_found_differences.md#d1).

## <a id="known"></a>What is known

- TTW (3 runs): Kendall never loses, kills 2–3 roaches, fight 7–13 s.
- Ours (15 runs over 5 builds): he dies in 14, kills 0–3.
- Tried, each built and run 3 times, none changed the outcome:
  - health, bite pace, bite stagger and FO3's power-attack share;
  - FNV's attack rules (no start cone, no cooldown);
  - FNV's own swing clips (built and kept: chained hits now come 0.65 s apart instead of 1.6 s);
  - Defensive 0 (blocks and recoils gone, fewer starts).
- Ruled out from the logs: his combat lines, and the `equipped` trace (a logger snapshot, not a re-equip).
- The loss is in attack starts:
  - over the 12 runs with per-start data, 26 of 61 `initiateStart`s became a `weaponSwing`;
  - a swing that starts lands its `HitFrame` almost always (25 of 27 in the 9 earlier runs);
  - an unswung start ends in a block, recoil or stagger, or in `attackStop` with nothing before it.
- Bites cost 2.55 or 5.10 health per logged hit, so some bites go unlogged.
- TTW's timelines log Kendall's `onhit`, `ondeath` and AI procedure numbers, but no swings. So per-start comparison with FNV is not possible yet.

## <a id="order"></a>Order

Each step names what it needs: a run, a scripts build, or a full build. Builds and runs wait for the user's go-ahead.

### <a id="s1"></a>1. Classify the 35 unswung starts (no build)

From the 12 timelines already in `temp/fights/` (`fo4_pace`, `fo4_cone`, `fo4_clips`, `fo4_def0`), record for each start:

- a bite on him inside the start window, and how long before its end;
- his target at the start and at the end (the `nearby` trace's target and `to target` distance), and whether it changed or died;
- the last graph event before the window ends.

Each hypothesis in [step 4](#s4) predicts a different split of swung and unswung starts. The script goes in `temp/`.

**Result (2026-12-05, `temp/d1_starts.py` over the 12 runs).** Of 61 starts, 5 come after his death and don't count, leaving 26 swung and 30 unswung.

- **H1 (bites) is not supported.**
  - Bites land inside 22 of 26 swung starts and 23 of the unswung ones.
  - A bite within 300 ms of the end comes in 7 swung and 9 unswung starts.
  - Four swings began 0–35 ms after a bite.
- **H2 is not supported on distance.** Every unswung start whose end has a sample (19 of 30) ended with a living roach 30–127 units away, as close as in swung ones. Facing angle is not logged.
- **Only a few unswung starts end in something visible:**
  - 3 in a roach's death;
  - 8 in his own recoil (`attackRelease`, `recoilExit`, `recoilStop`; gone under Defensive 0, see D1);
  - 2 in a stagger.

  About 17 end in `attackStop` with nothing logged before it. H3 and H4 both fit these; step 3's logging tells them apart.
- **Even the starts that do swing are slow.** Leaving out each run's first start, which includes the weapon draw, it takes 0.42–2.0 s (median 0.82 s) from `initiateStart` to `weaponSwing`. FNV's clip swings 0.2 s in, so most of each attack passes before the clip plays. FNV has no such gap: TTW's hits come 0.31–0.42 s apart.
- **`attackStart`, `AttackState1`–`4`, `ReadyState` and `AttackEnd` never fire** for him, although `TraceAnimEvents` registers them. Every start shows `weaponDraw` with `initiateStart` (57 and 61).

So the next question is what happens between `initiateStart` and the clip, which step 3 logs.

### <a id="s2"></a>2. A vanilla control in the same hall (a run, no build)

Swap one piece at a time, three runs each, in `cg04_hall` through the story test's console:

| Fighter | Roaches | Tells us |
|---|---|---|
| A Fallout 4 settler with Fallout 4's police baton | Fallout 4's radroaches | Whether Fallout 4 itself loses this fight |
| Kendall | Fallout 4's radroaches | Whether our roaches are the problem |
| A Fallout 4 settler | Our roaches | Whether our human is the problem |

- If vanilla loses too, the gap is Fallout 4's design. The work then becomes finding the settings Fallout 4 offers for it, not a conversion bug.
- If vanilla wins, the swap that breaks it names the record to diff field by field. This is the "working case beside the broken one" source in [CLAUDE.md](../../CLAUDE.md#verifying-your-work).
- Needs: placing the actors and disabling the authored ones from the test case. Check that `.f4test` console lines can do it before writing the case.

**Result (2026-12-05).** The cases are in `tests/story/d1_controls/` and the timelines in `temp/fights/` (`fo4_ctl_baton_*`, `fo4_ctl_roaches_*`, `fo4_gomez_*`). `temp/d1_actor_fight.py` summarizes any traced actor. They ran on the build that still had Defensive 0 on every style, so the baseline is `fo4_def0_1–3`.

- **Fallout 4's Baton (08C14D) in Kendall's hands: he won all 3.** In the roach fight alone (first bite to the last roach's death) he still landed only 3 hits, as with ours (1–5). Each hit killed: 2, 1 and 0 hits per kill (a kill with no logged `HitFrame`), against about 2 with ours. The Baton does 11 damage against our baton's 4. In TTW he needs 7 hits for 3 kills, the same 2–3 per kill as ours, so our damage is right. The Baton wins on damage alone. The weapon record is not the cause. After the fight he turned on the player, which is where most of that run's other swings went.
- **Fallout 4's radroaches against Kendall: not isolated.**
  - Our ambush roaches stayed in the scripted fight through every way the console offers: a disable (children of an enable parent refuse it, and the parent comes back), a `moveto` to the stop box, and `setunconscious`.
  - Fallout 4's roaches did attack him (`EncRadRoach` bit him without any aggression change).
- **Both roaches against Officer Gomez (064914, in Kendall's cell, no scripted fight), 3 runs each.** In one run of each arm the roaches never engaged.

  | Roaches | Hits he landed | Bites he took | Result |
  |---|---|---|---|
  | Ours (`FNV_CG04RadroachAmbushA`, built 2A7D83) | 3–4 | 2–4 | Survived both, killing 2 each |
  | Fallout 4's | 3–4 | 7–15 | Survived one, died once at 13.3 s |

  Our roaches are not the harder ones. Gomez shows the same loss in starts as Kendall: 12 starts for 4 swings in one run.
- **So the low hit rate belongs to our human NPCs on Fallout 4's melee AI.** It holds with either weapon, either roach and either officer. Whether Fallout 4's own humans behave the same is still open: a vanilla NPC carries no traced script, so only its outcome could be seen. Step 3's logging is the next measure.
- The console names forms by the built plugin's IDs. A converted creature's base is a new record (`2A7D83`, not FO3's `02D4C7`).

### <a id="s3"></a>3. Log what ends a start (scripts build)

- Add the human graph's hit-reaction, stagger, recoil and block start events, and its attack-abort and idle events, to the events `TraceAnimEvents` registers in `TES4Polyfill.psc`. Read the exact names from `MeleeBehavior.hkx` and the root human graph with the graph readers in `fo4_import/havok/`; don't guess them.
- At each `initiateStart`, log his combat target, its distance and its angle off his facing.
- A `static_scripts` change: `--scripts-only` for every masterless plugin ([static scripts](../../CLAUDE.md#static-scripts-rebuild-all)), then three runs.
- On the TTW side, look in the `xNVSE` and `JIP-LN-NVSE` references for an animation-action event. With one, TTW's recorder could log FNV's swings too, giving a per-start comparison with the source game.

**Finding (2026-12-05, from Fallout 4's `MeleeBehavior.hkx`, read before building anything): a "start" is not an attack start.**

- `initiateStart`, `weaponDraw` and `attackStop` are the three events `MeleeReadyState` sends when it is entered. That state is the ready stance, so each "start" in steps 1 and 2 is Kendall raising his weapon, not beginning a swing.
- The swing begins only when the AI sends the graph's input event `meleeattackStart`. It moves `MeleeReadyState` to the attack state (id 50), whose clip sends `weaponSwing`.
- Papyrus hears only events a graph sends out. Input events the AI sends in never reach `OnAnimationEvent`, though `TraceAnimEvents` registers six of them: `meleeattackStart`, `attackStart`, `hitReactionStart`, `staggerStart`, `blockStart` and `recoil`. This is why they never appear in any run.
- So the 0.82 s median from `initiateStart` to `weaponSwing` (step 1) is time in the ready stance with no attack request. An "unswung start" is a stance the AI left without ever asking for a swing. Nothing in the graph cuts it short, so adding graph events, as first planned, would show nothing new.
- Whether to swing is the combat AI's choice: the melee attack chance `lerp(0.025, 1.0, Offensive × group term)` at 0x101c700 ([combat styles](fo4_pipeline.md#combat-styles); our DefaultCombatstyle Offensive is 0.49), plus ATKD recovery and the strike cone ([attack pace](fo4_combat_feel.md#attack-pace)).

**What was built instead (not yet run).** `TraceAnim` now adds `target`, `dist` and `angle` (`GetHeadingAngle`, in degrees off his facing) to `initiateStart`, `weaponSwing` and `attackStop` lines. These are the inputs the AI's choice reads:

- an unswung stance with the target in reach and inside the cone leaves only the attack chance (H4 and the levers above);
- a stance outside the cone supports H2;
- a target that changes between stances supports H3.

The TTW side was not looked at.

**Result (2026-12-05: 3 runs on a fresh build with the real Defensive values; `temp/fights/fo4_aim_1–3`, read by `temp/d1_starts.py`).** He died in all 3, at 11.4–13.7 s, after 13–14 bites. He killed 1–2 roaches with 2–4 swings, and every swing landed its `HitFrame`.

- **H2 is ruled out.** At every logged aim (12 stance entries, and 13 swings or stance ends), the target was 0–7° off his facing, well inside the 23.5° cone. Distance doesn't block him either: he swung from 86–155 units, and the stances he left unswung ended 69–109 units away.
- **H3 is ruled out.** His target never changed inside a stance.
- **Where the time goes**, read from his swing, stance, stagger and recoil events:
  - after a swing, 0.85–1.22 s pass before he is back in the ready stance;
  - from there to the next swing takes 0.28–2.05 s (the first one includes the draw);
  - each run has one stagger (about 2 s);
  - runs 2 and 3 have one and two recoils (the block-and-recoil cycle returns with Defensive 0.37);
  - twice he left the stance 0.12–0.15 s after entering it, with no event between.
  
  So with nothing interrupting him, one swing takes 1.5–3 s. One chained pair came 0.59 s apart (run 2).
- TTW lands 7 hits in a 7–13 s fight. Ours lands 2–4 in the 11–14 s before he dies.
- **What is left:**
  - the AI's wait in the ready stance before it asks for a swing (the attack chance, H4);
  - the time back to the stance after each swing;
  - the stagger and block interruptions.
  
  Step 5 trials Offensive 1.0 on his style first. That sets the attack chance to its maximum of 1.0 and separates the wait from the rest.

### <a id="s4"></a>4. Hypotheses and their signatures

| | Hypothesis | Signature in steps 1–3 | Lever if confirmed |
|---|---|---|---|
| H1 | Bites interrupt his attacks: a hit reaction or stagger on being hit cancels the approach or windup, where FNV lets him swing through | Unswung starts have a bite inside the window and swung ones don't; a hit-reaction event ends the window | How vanilla gates hit reactions on small damage (census of Fallout4.esm races and creature attack data), then match FNV |
| H2 | The roach is out of reach or out of the cone when the swing should begin, and Fallout 4 abandons the attack | At the end, the target is beyond reach or more than 23.5° off his facing | Reach, or the strike angle for small targets, from the authored weapon and race data |
| H3 | Target switching among three roaches resets the attack | The target changes inside the window | Fallout 4's target-switch settings against FNV's |
| H4 | The approach times out into the ready stance (the disassembly session's reading) | No bite, no target change, target in reach, window ends in `attackStop` | Read the approach timeout in Fallout4.exe; then the setting |

### <a id="s5"></a>5. Disassembly, then one lever

Only for the hypothesis steps 1–3 confirm: read the deciding function in Fallout4.exe. Then build the lever, run it 3 times, and keep it only if Kendall wins as TTW's does.

**Trial 1: Offensive 1.0 (2026-12-05, reverted; `temp/fights/fo4_off1_1–3`).** FNV's DefaultCombatstyle, which Kendall fights with (his NPC has no ZNAM), got Offensive 1.0, the most attack chance Fallout 4 allows. The built plugin carried it (`FNV_DefaultCombatstyle` 1.000, Defensive 0.374). The roaches have their own style (`3A382`) and were unchanged.

- **No change.** He died in all 3, at 9.7, 16.1 and 26.3 s, killing 1 roach each with 2–3 swings, all landed.
- **The wait in the ready stance didn't shrink.** It was 0.68–2.07 s before a later swing and 1.30–1.45 s before the first, against 0.28–2.05 s at Offensive 0.49.
- So the attack chance is not what holds him back. H4's chance roll is ruled out as the lever. What gates the swing request is something else the AI waits on: the ATKD recovery, an approach to its chosen range, or a fixed decision interval.
- Staggers (one or two a run) and a recoil (run 3) still cost about 2 s each.
- Run 2's case failed: stage 15 (all three roaches dead) never came, even after the case's fallback `kill player` lines. This is a case-side problem, not a D1 result.

### <a id="disasm"></a>What Fallout 4's melee AI does in this fight (Fallout4.exe 1.11.240, read 2026-12-05)

Three readings of the exe (Ghidra project at `D:/Tools/ghidra_projects`; decompiles and scripts in that session's scratchpad), with the key points checked again against the code and both plugins. ✔ means read in code or data; ◇ means inferred.

**1. For 1.5 s after an attack ends, a moving NPC picks no attack.** ✔
- The chooser 0xf7b5c0 returns nothing when `now − lastAttackEnd ≤ fCombatAttackAnimationDrivenDelayTime` (1.5) and the actor is pathing (0xc9c830) (decompile line `DAT_143300990 - fVar21 <= _DAT_142f10148`; the setting is named at 0x142f10140).
- The stamp is written when the attack state returns to 0 or 4, at `AttackWinStart` or `attackStop` (0xf7c8d0).
- On failure the tree waits `fCombatMeleeIdleTime` (0.25 s) and tries again.
- This fits the 0.3–2.07 s waits in the ready stance and why he never chains a second swing at `AttackWinStart`. Whether he is pathing at those moments is not logged ◇.
- What puts him on a path in range is the Close Movement tree (0xf2b9da): circle (lerp(0, 0.75, CSCR Circle)), fall back (lerp(0, 0.5, CSCR Fallback)), back off (fCombatBackoffChance 0.25) or idle 0.25 s.
- **Our converted DefaultCombatstyle falls back much more than Fallout 4's melee styles:**

  | Style | Circle | Fallback | Fallback chance |
  |---|---|---|---|
  | Ours (`FNV_DefaultCombatstyle`, from FNV's not-under-attack back dodges) | 0.279 | 0.319 | 16% |
  | csRaider01Melee | 0.35 | 0.05 | 2.5% |
  | csSynthGen1Melee, csSynthGen2Melee, CZ_MeleeOnly | 0.35 | 0.05 | 2.5% |
  | csCompHancockMelee, csSuperMutantBerserker | 0.15 | 0 | 0% |
  | `DefaultCombatStyle` | 0.2 | 0.2 | 10% |
- Not in this path: an attackers-per-target limit, an ally-in-the-way check, a minimum engage distance (fCombatMinEngageDistance has no reader).

**2. Few of his swings play FNV's clips.** ✔
- He fights from vanilla HumanRace's attack list (his NPC has no ATKD). Its 21 entries with chance 1 include 12 that `MeleeReadyState` accepts:
  - plain, left, right, forward, back and behind;
  - power, power left, right, back, forward and forward-short (ATKD flag 4).
- Each is picked with equal weight. Only `meleeattackStart` (cooldown 3.0 s) plays our FNV `AttackStandingA`/`B`, and only `meleeattackPowerStart` plays our `AttackStandingPower`.
- The rest play Fallout 4's clips: directional swings with `HitFrame` at 0.5 s and the next-attack window at 1.1 s, and power swings of 2.17 s. This is where the 0.85–1.22 s from swing to ready comes from.
- The earlier 31% power-share trial ran before FNV's clips were in.

**3. The `attackRelease` and `recoil*` events were misread.** ✔ (graph data)
- In `MeleeBehavior.hkx`, `attackRelease` is sent:
  - on exit from the five power-attack states (`AttackStandingPower`, `AttackForwardPower01`, and the three `PowerFromRunning` ones) and their `*_Blend` states, and from `AttackSprinting`;
  - on entry to `MeleeBlock_SM`, which also sends `attackStop`, `recoilExit` and `recoilStop`.
- So an `attackRelease` 0.6–1.2 s after `HitFrame` is a power swing ending, not an interruption. His "recoils" are his own blocks: about 4 in 6 runs, 0.57–0.67 s each.
- The engine's own `attackRelease` path (0xcdab40, through 0xcda470) runs only for Automatic weapons on equip, unequip and theft events.

**4. Bites never stagger him; his one 2 s "stagger" a run is a crippled leg.**
- Stagger is clamp(weapon stagger + ATKD Stagger Offset + attacker race Size − victim race Size, 0, 4) (0xe38100 → 0x6cbb50) ✔ code, ◇ that the race field is Size.
- The roach's bite (vanilla `UnarmedRadRoach`, Small 1; RadRoachRace Size 0) against HumanRace (Size 1) gives 0, so there is no stagger and no flinch from an NPC attacker ✔.
- When a hit takes a limb from above 0 to 0, 0xcd2ca0 performs ActionLimbCritical → `hitReactionStart`, which cuts any melee state. The leg hit reactions last 1.73–1.77 s and exit with `staggerStop` ✔ code and graph.
- Legs have 35% of his health in HumanBodyPartData. With 40 health and 2.55 per bite, about 6 leg bites cripple him. In all 6 runs a bite came 1.85–2.05 s before each `staggerStop` ◇ (from the logs).
- FNV's limb formula was not read, so whether TTW cripples him as fast is open.

**5. The return to ready is shorter than vanilla on our two standing swings, not longer.** ✔ graph, ◇ crop timing
- The `AttackStandA_Blend`/`B_Blend` states replay the attack clip cropped from 0.6667 s, vanilla's `attackBlendOut` time. Ours sends `attackBlendOut` at 0.39/0.43 s, so the blend jumps ahead and the swing ends about 0.27 s early.
- The same-time order of `preHitFrame`, `weaponSwing` and `HitFrame` in our clips is harmless. The written clip has `weaponSwing` at 0.196 s and `HitFrame` at 0.200 s. `HitFrame` before `weaponSwing` still applies the hit, and the state cannot stick.
- The order seen in the trace is Papyrus delivery, not graph order.

**6. Other rules, read and ruled out here:**
- the attack chance (0x101c700): Offensive 1.0 makes it 1.0;
- the cone: our Fallout3.esm sets `fCombatAttackStrikeAngleMult` 12, so it never fails;
- reach: 141 × 0.9078 = 128 units, no minimum distance;
- the pool, which is never empty.

**Levers, in order to try:**
1. `fCombatAttackAnimationDrivenDelayTime` 0 (a GMST beside the cone one in `spike/combat_feel.py`). This one run tests finding 1 directly.
2. CSCR Fallback on converted melee styles toward vanilla melee's 0.05 (the mapping from FNV's back dodges is in `spike/combat_styles.py`).
3. A converted copy of the NPC's attack list weighted toward the plain swing, so FNV's clips play.
4. The leg cripple: compare FNV's limb damage and Kendall's FO3 limb health first.

**Trial 2: `fCombatAttackAnimationDrivenDelayTime` 0 (2026-12-05, kept in code for now; `temp/fights/fo4_delay0_1–3`).** The setting was added to `START_CONE` in `spike/combat_feel.py`. The built plugin carries it (GMST 02183E63 = 0.0), with Offensive back at 0.487.

- **He survived one fight in three**, the first time on Fallout 4's AI with his own baton. That run had 6 swings and 2 kills. In the other two he died at 7.5 s (0 kills) and 10.7 s (1 kill). Before this: 0 wins in 12 runs.
- **His swings come much faster:**
  - he chains swings without going back to the ready stance, 0.53–1.13 s apart (run 1: 98.94 then 99.47; run 2: 106.53, 107.66, 108.76); before, every swing cycle took 1.5–3 s;
  - the median from the ready stance to a swing fell from 1.41 s to 0.67 s.

  This confirms finding 1: the 1.5 s gate while pathing held his attacks back.
- **Still costing him:** the crippled-leg reaction (a `staggerStop` in every run) and his own blocks. Both remaining in-code levers are still to try: fallback, and weighting the attack list toward FNV's swings.
- The case failed in runs 1 and 3, the same way as trial 1's run 2: stage 15 never came after the fallback kill lines. This happens only in some of the runs where he dies. The test case needs a look apart from D1.

**Trial 3: plus the attack list weighted toward the plain swing (2026-12-05, kept in code for now; `temp/fights/fo4_plain_1–3`).**
- **The change.** The paced HumanRace copy every converted NPC already attacks with (`F3NV_HumanRacePaced`, through ATKR, every recovery 0) now attacks as FNV NPCs do (`spike/attack_races.py`, `fnv_attacks`):
  - the five moving and behind plain swings get chance 0;
  - the plain swing `meleeattackStart` (FNV's left and right swings) is weighted against the ten power entries, so power attacks get FNV DefaultCombatstyle's 31% share: plain 22.26, power 1 each (`creature_attacks.weights`).
- **The share is the default style's, for every NPC on the copy.** That is exact for Kendall, who has no style of his own, and a simplification for NPCs with another style.
- **He survived 1 of 3 again, the cleanest win so far.** In run 2 he killed all three, taking only 4 bites. His FNV swings chained 0.33–0.50 s apart (97.38, 97.88, 98.28, 98.61), TTW's 0.31–0.42 s.
- **Runs 1 and 3 were lost to interruptions, not pacing.** He died at 10.3 s (1 kill) and 9.3 s (0 kills). Each run had:
  - two of his own blocks (`attackRelease` with `blockStop`);
  - one crippled-leg reaction (about 2 s);
  - then 2–3 s with no swing before his death.
- **What's left in D1:** his blocks (Defensive 0.37) and the leg cripple. The case failed in run 3 as before (stage 15).

### <a id="cripple"></a>The leg cripple: same rule in both games; TTW's armor threshold is the difference (read 2026-12-06)

✔ = read in code or data; ◇ = inferred.

- **The rule is the same in both games.** Each hit takes `damage / (max Health × part Health% × 0.01) × 100` off the limb's condition, which runs from 100 down to 0.
  - ✔ FNV: FalloutNV.exe 0x647A30, using damage after DT and DR.
  - ✔ FO4: 0x6cc660. The direct melee path uses neither BPND Damage Mult nor the to-hit chance.
- **The reaction fires once per limb in both games.** It plays only on the hit that takes a limb from above 0 to 0 or below.
  - ✔ FO4 sends ActionLimbCritical, which plays the 1.7–1.8 s HitLeg clip.
  - ✔ FNV plays a crippled-limb idle (`Actor::HitMe` 0x89A760).
- **A low attacker hits the legs in both games.**
  - ✔ FNV: a horizontal ray from the attacker's eye, weighted by To Hit (FNV's `HitData::SetTargetedLimb` 0x9B6620).
  - ✔ FO4: the victim body part nearest the attacker's attack node (0xe393c0). To-hit has no effect.
- **The numbers for Kendall.**
  - ✔ He has 40 HP in both games. `npc_health` follows FalloutNV.exe, including the −1 Endurance offset.
  - ✔ FO3's `DefaultBodyPartData` gives each leg 25%, so 10 HP cripples a leg.
  - ✔ FO4's `HumanBodyPartData` gives each leg 35%, so 14 HP.
  - A bite does 3 damage, or 2.64 after his FO3 DR of 12. So **FNV, with no DT, cripples a leg in 4 bites, and FO4 in 6.** The FO4 side is already the slower of the two.
- **FO4's crippled combat penalties don't reach him.**
  - ✔ `fCombatAttackChanceCrippledSingleMult` (0.25) is read at 0x101c815, and `fCombatDamageMeleeCrippledSingleMult` (0.67) at 0xe3a2bf.
  - Both apply only when the actor's race (Actor+0x418) has flag bit 19 at +0x1d8. Of Fallout4.esm's races, only Alien, Protectron, Assaultron, Cat and Mirelurk set it, and HumanRace does not.
  - ◇ This assumes +0x1d8 is the RACE DATA flags. FNV has neither penalty, only the 0.85 movement speed with one crippled leg.
- **Why TTW's Kendall never gets crippled:** ✔ `TaleOfTwoWastelands.esm` gives `ArmorVault101Security` **DT 3.0**. Fallout3.esm's armor has no DT.
  - A 3-point bite against DT 3 falls to FNV's floor of 20% (`fMinDamMultiplier`), or 0.6 damage.
  - That is about 17 bites to cripple a leg and about 67 to kill him.
  - TTW's roaches also have 10 HP, double FO3's 5.
- **TTW's DT is set by hand.** TTW overrides 56 of FO3's 237 armors. DR 12 becomes DT 3 on one armor and DT 8 on another, and DR 40 becomes DT 20. Script: `armor_census.py` in the session scratchpad.
- Our converter writes FO3 armor at DT 0 (`spike/equipment.py`: "FO3 armor has none").
- **So there's nothing faithful to change in the cripple itself.** Matching TTW means taking TTW's authored armor DT for FO3 armor, which is a decision about sources, not a fix to limb damage.
- **Decision (user, 2026-12-06): FO3 stays FO3.** FO3 armor keeps Fallout3.esm's values (DT 0). TTW stays a reference for how fights play, not a data source. FO3 fights won't copy TTW's exactly where TTW changed the records. **D1 is closed:** the remaining gap is TTW's armor DT, which we accept.

## <a id="done"></a>Done when

- Kendall wins at least 2 of 3 runs, killing 2–3, or
- step 2 shows Fallout 4's own settler losing the same fight, and the user decides whether to change Fallout 4's design.

Either way, record the result in [D1](fo4_found_differences.md#d1) and the [combat feel notes](fo4_combat_feel.md#attack-clips).
